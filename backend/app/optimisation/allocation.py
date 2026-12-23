"""ZENORA OPTIMISE: resource agents and the three allocation strategies.

Agents are abstract. "Capacity" is cells treated per ten-minute step; nothing here models real crews, tactics or safety.

Every few steps, free agents are matched to 8 x 8-cell zones:
  baseline          every agent goes to its nearest burning zone, with no coordination
  risk_priority     zones are ranked by expected loss; the nearest free agent goes to each in turn
  constraint_aware  maximises (expected loss prevented, discounted by arrival time) - travel cost, solved exactly
                    as a linear assignment problem with diminishing returns per zone

The assignment is optimal only for that one-shot surrogate objective. It is NOT a proof of least burned area: the fire is
random, the surrogate looks one step ahead, and later re-planning is not anticipated. Measure it; do not assume it.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.simulation.engine import BURNING, DIRS, STEP_MINUTES, UNBURNED, Engine, Result, shift
from app.simulation.landscape import CELL_M, GRID, LandscapeGrid

ZONE = 8
ZONES = GRID // ZONE
STRATEGIES = ("none", "baseline", "risk_priority", "constraint_aware")
REPLAN_EVERY = 3
ARRIVAL_DISCOUNT = 0.8  # value kept per step of travel
TRAVEL_WEIGHT = 0.02  # surrogate cost per cell travelled
MEAN_SUCCESS = 0.65  # average chance that attacking a burning cell works
COST_PER_KM = 1.0  # abstract travel cost unit

# kind: (cells per step, cells travelled per step, chance a treated burning cell goes out, share of effort on fireline)
KINDS = {
    "crew": (3, 4.0, 0.70, 0.7),
    "engine": (4, 8.0, 0.80, 0.3),
    "dozer": (5, 3.0, 0.50, 0.9),
    "aircraft": (6, 30.0, 0.60, 0.4),
}


@dataclass
class Agent:
    name: str
    kind: str
    row: float
    col: float
    capacity: int
    speed: float
    available: bool = True
    zone: int | None = None
    status: str = "idle"  # unavailable | idle | travelling | working
    travelled: float = 0.0
    worked_steps: int = 0
    treated: int = 0


def zone_centre(z: int) -> tuple[float, float]:
    return (z // ZONES) * ZONE + (ZONE - 1) / 2, (z % ZONES) * ZONE + (ZONE - 1) / 2


def zone_label(z: int) -> str:
    return f"{'ABCDEFGH'[z // ZONES]}{z % ZONES + 1}"


def by_zone(a: np.ndarray, fn=np.sum) -> np.ndarray:
    return fn(a.reshape(ZONES, ZONE, ZONES, ZONE), axis=(1, 3)).ravel()


def cell_value(land: LandscapeGrid, risk: np.ndarray | None = None) -> np.ndarray:
    """What is lost if a cell burns: 1 for any burnable cell, +10 for assets, up to +2 for predicted ignition risk."""
    v = (land.vegetation > 0).astype(float) + 10.0 * land.assets
    return v if risk is None else v + 2.0 * np.clip(risk, 0, 1)


@dataclass
class Controller:
    """Implements the engine's Suppressor protocol for one strategy."""

    strategy: str
    agents: list[Agent]
    value: np.ndarray
    seed: int
    response_delay: int = 9  # steps between ignition and the first dispatch (detection and mobilisation)
    decisions: list[dict] = field(default_factory=list)
    tracks: list[list] = field(default_factory=list)
    threatened: set[int] = field(default_factory=set)
    covered: set[int] = field(default_factory=set)
    working_series: list[int] = field(default_factory=lambda: [0])

    def __post_init__(self):
        if self.strategy not in STRATEGIES[1:]:
            raise ValueError(f"Unknown strategy {self.strategy}")
        for a in self.agents:
            a.status = "idle" if a.available else "unavailable"
        self.tracks.append(self._snapshot())

    def _snapshot(self):
        return [[round(a.row, 1), round(a.col, 1), a.status] for a in self.agents]

    # ---- one simulation step -------------------------------------------------
    def act(self, t: int, state: np.ndarray, engine: Engine):
        burning = state == BURNING
        exposure = engine.exposure(burning, (state == UNBURNED) & engine.burnable)
        fire_zones = by_zone(burning)
        self.threatened |= set(np.flatnonzero((fire_zones > 0) | (by_zone(exposure) > 0.05)).tolist())
        if t > self.response_delay and (t - 1 - self.response_delay) % REPLAN_EVERY == 0:
            self._plan(t, burning, exposure, fire_zones)
        out, line = np.zeros_like(burning), np.zeros_like(burning)
        for i, a in enumerate(self.agents):
            if a.zone is None or a.status == "unavailable":
                continue
            zr, zc = zone_centre(a.zone)
            gap = np.hypot(zr - a.row, zc - a.col)
            if gap > ZONE / 2:
                move = min(a.speed, gap)
                a.row += (zr - a.row) * move / gap
                a.col += (zc - a.col) * move / gap
                a.travelled += move
                a.status = "travelling"
                if gap - move > ZONE / 2:
                    continue
            self._treat(i, a, t, burning & ~out, exposure * ~line, engine, out, line)
        self.tracks.append(self._snapshot())
        self.working_series.append(sum(a.status == "working" for a in self.agents))
        return out, line

    def _treat(self, i, a: Agent, t, burning, exposure, engine: Engine, out, line):
        r0, c0 = (a.zone // ZONES) * ZONE, (a.zone % ZONES) * ZONE
        box = np.zeros_like(burning)
        box[max(r0 - 1, 0) : r0 + ZONE + 1, max(c0 - 1, 0) : c0 + ZONE + 1] = True
        _, _, success, line_share = KINDS[a.kind]
        score = exposure * self.value * box
        front = np.flatnonzero(score > 0)
        front = front[np.argsort(-score.flat[front], kind="stable")][: round(a.capacity * line_share)]
        # attack the burning cells that threaten the most value next
        push = self._push(exposure)
        lit = np.flatnonzero(burning & box)
        lit = lit[np.argsort(-push.flat[lit], kind="stable")][: a.capacity - len(front)]
        if not len(front) and not len(lit):
            a.status, a.zone = "idle", None
            return
        luck = np.random.default_rng([self.seed, t, 1000 + i]).random(len(lit))
        out.flat[lit[luck < success]] = True
        line.flat[front] = True
        a.status = "working"
        a.worked_steps += 1
        a.treated += len(front) + len(lit)
        self.covered.add(a.zone)

    def _push(self, exposure):
        """Threatened value next to each cell: how much a burning cell there endangers."""
        v = exposure * self.value
        return sum(shift(v, dr, dc) for dr, dc in DIRS)

    # ---- planning ------------------------------------------------------------
    def _plan(self, t, burning, exposure, fire_zones):
        loss = by_zone(exposure * self.value)
        demand = by_zone(exposure > 0.02) + fire_zones
        targets = np.flatnonzero((fire_zones > 0) | (loss > 0.05))
        free = [a for a in self.agents if a.available and a.status != "travelling"]
        if not len(targets) or not free:
            return
        centres = np.array([zone_centre(z) for z in targets])
        dist = np.array([np.hypot(centres[:, 0] - a.row, centres[:, 1] - a.col) for a in free])
        travel = np.maximum(dist - ZONE / 2, 0)
        arrive = np.ceil(travel / np.array([[a.speed] for a in free]))
        # worth of treating each single cell now, best cells first, as cumulative sums per zone
        ranked = np.sort(
            (exposure * self.value + self._push(exposure) * burning * MEAN_SUCCESS)
            .reshape(ZONES, ZONE, ZONES, ZONE)
            .transpose(0, 2, 1, 3)
            .reshape(ZONES * ZONES, -1)[targets],
            axis=1,
        )[:, ::-1]
        prevented = np.concatenate([np.zeros((len(targets), 1)), ranked.cumsum(1)], axis=1)
        value = np.array([prevented[:, a.capacity] for a in free])
        score = value * ARRIVAL_DISCOUNT**arrive - TRAVEL_WEIGHT * travel
        pick: dict[int, int] = {}
        if self.strategy == "baseline":
            hot = np.flatnonzero(fire_zones[targets] > 0)
            for i in range(len(free)):
                pick[i] = int(hot[np.argmin(dist[i, hot])])
        elif self.strategy == "risk_priority":
            order = np.argsort(-loss[targets], kind="stable")
            left = list(range(len(free)))
            k = 0
            while left:
                j = int(order[k % len(order)])
                i = min(left, key=lambda n: dist[n, j])
                pick[i] = j
                left.remove(i)
                k += 1
        else:
            pick = self._assign(free, targets, demand, prevented, arrive, travel)
        rank = {int(targets[j]): n + 1 for n, j in enumerate(np.argsort(-loss[targets], kind="stable"))}
        for i, j in pick.items():
            a, z = free[i], int(targets[j])
            if a.zone != z:
                self._explain(t, a, z, i, j, targets, loss, fire_zones, dist, arrive, score, rank, len(free))
            a.zone = z

    @staticmethod
    def _assign(free, targets, demand, prevented, arrive, travel):
        cap = np.array([a.capacity for a in free])
        mean_cap = cap.mean()
        cols, gain = [], []
        for j, z in enumerate(targets):
            slots = min(len(free), int(np.ceil(demand[z] / mean_cap)) or 1)
            for k in range(slots):
                done = min(round(k * mean_cap), ZONE * ZONE)  # cells already taken by the k agents before this one
                extra = prevented[j, np.minimum(done + cap, ZONE * ZONE)] - prevented[j, done]
                cols.append(j)
                gain.append(extra * ARRIVAL_DISCOUNT ** arrive[:, j] - TRAVEL_WEIGHT * travel[:, j])
        # one zero-gain dummy per agent: staying put is allowed when nothing is worth the trip
        g = np.column_stack(gain + [np.zeros(len(free))] * len(free))
        rows, picked = linear_sum_assignment(g, maximize=True)
        return {int(i): cols[c] for i, c in zip(rows, picked) if c < len(cols)}

    def _explain(self, t, a, z, i, j, targets, loss, fire_zones, dist, arrive, score, rank, n_free):
        name = zone_label(z)
        eta = int(arrive[i, j])
        why = {
            "baseline": f"{name} was the nearest burning zone to {a.name}.",
            "risk_priority": f"{name} ranked {rank[z]} of {len(targets)} zones by expected loss, and {a.name} was the closest resource still free when its turn came.",
            "constraint_aware": f"Sending {a.name} to {name} was part of the assignment with the highest total of loss prevented minus travel cost across {n_free} free resources and {len(targets)} zones.",
        }[self.strategy]
        others = [n for n in np.argsort(-score[i]) if n != j][:3]
        self.decisions.append(
            {
                "step": t,
                "agent": a.name,
                "kind": a.kind,
                "zone": z,
                "zone_label": name,
                "why": why,
                "expected_loss": round(float(loss[z]), 2),
                "loss_rank": rank[z],
                "burning_cells": int(fire_zones[z]),
                "distance_km": round(float(dist[i, j]) * CELL_M / 1000, 2),
                "arrival_minutes": eta * STEP_MINUTES,
                "constraints": [
                    f"Travels {a.speed * CELL_M / 1000 * 6:.0f} km/h, so arrives after about {eta * STEP_MINUTES} minutes",
                    f"Treats at most {a.capacity} cells per step",
                    "Resources already travelling were not redirected",
                ],
                "considered": f"{n_free} free resources and {len(targets)} active zones",
                "alternatives": [
                    {
                        "zone_label": zone_label(int(targets[n])),
                        "expected_loss": round(float(loss[targets[n]]), 2),
                        "score": round(float(score[i, n]), 2),
                        "arrival_minutes": int(arrive[i, n]) * STEP_MINUTES,
                    }
                    for n in others
                ],
                "score": round(float(score[i, j]), 2),
                "uncertainty": "Expected loss looks one 10-minute step ahead using uncalibrated spread probabilities. The fire is random, so the realised outcome can differ.",
            }
        )


def metrics(
    result: Result, controller: Controller | None, land: LandscapeGrid, reference_ha: float | None = None
) -> dict:
    asset_cells = land.assets > 0
    lost = int(((result.ignited >= 0) & asset_cells).sum())
    m = {
        "burned_area_ha": result.burned_area_ha,
        "burned_cells": result.burned_cells,
        "contained": result.out_at is not None,
        "containment_minutes": result.out_at * STEP_MINUTES if result.out_at is not None else None,
        "simulated_minutes": result.steps_run * STEP_MINUTES,
        "peak_burning_cells": max(result.burning_series),
        "fireline_cells": int((result.fireline >= 0).sum()),
        "extinguished_cells": int(result.extinguished.sum()),
        "asset_cells": int(asset_cells.sum()),
        "asset_cells_burned": lost,
        "resources_used": 0,
        "resources_available": 0,
        "resource_utilisation": None,
        "priority_coverage": None,
        "travel_km": 0.0,
        "travel_cost": 0.0,
        "resource_hours": 0.0,
        "area_avoided_ha": None,
        "allocation_efficiency": None,
    }
    if controller:
        ready = [a for a in controller.agents if a.available]
        worked = sum(a.worked_steps for a in ready)
        km = sum(a.travelled for a in ready) * CELL_M / 1000
        m |= {
            "resources_used": sum(a.worked_steps > 0 for a in ready),
            "resources_available": len(ready),
            "resource_utilisation": round(worked / (len(ready) * result.steps_run), 4)
            if ready and result.steps_run
            else None,
            "priority_coverage": priority_coverage(controller, land),
            "travel_km": round(km, 2),
            "travel_cost": round(km * COST_PER_KM, 2),
            "resource_hours": round(worked * STEP_MINUTES / 60, 2),
        }
        if reference_ha is not None:
            m["area_avoided_ha"] = round(reference_ha - result.burned_area_ha, 1)
            if m["resource_hours"]:
                m["allocation_efficiency"] = round(m["area_avoided_ha"] / m["resource_hours"], 3)
    return m


def priority_zones(value: np.ndarray) -> set[int]:
    """The quarter of zones holding the most value."""
    return set(np.argsort(-by_zone(value), kind="stable")[: ZONES * ZONES // 4].tolist())


def priority_coverage(c: Controller, land: LandscapeGrid) -> float | None:
    """Share of priority zones reached by fire that also received a working resource. None if fire reached none."""
    hit = priority_zones(c.value) & c.threatened
    return round(len(hit & c.covered) / len(hit), 4) if hit else None


def simulate(
    engine: Engine,
    ignitions,
    seed: int,
    max_steps: int,
    strategy: str,
    resources: list[dict],
    risk: np.ndarray | None = None,
    response_delay: int = 9,
) -> tuple[Result, Controller | None]:
    if strategy == "none":
        return engine.run(ignitions, seed, max_steps), None
    controller = Controller(
        strategy, [Agent(**r) for r in resources], cell_value(engine.land, risk), seed, response_delay
    )
    return engine.run(ignitions, seed, max_steps, controller), controller
