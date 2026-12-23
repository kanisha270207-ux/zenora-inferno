"""Containment with the six supplied units, planned against many possible fires instead of one best guess.

Assumptions, because resources.csv gives numbers but no rules of engagement:
  * a dispatch is: travel in a straight line to a target, treat up to capacity_cells cells there, then cool down
  * a treated cell can no longer ignite. Treatment does nothing to cells already affected when the unit arrives
  * a unit then stays at its target. It can leave again once travel and cooldown are over
Movement, capacity and cooldown come from the file unchanged.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from app.blazewatch.data import CELLS, N, cell_id, cell_index, table, terrain, wind
from app.blazewatch.inference import NB, Posterior, spread_rates
from app.blazewatch.jit import njit

HORIZON = 12  # steps: a plan must hold until the next checkpoint
STEP_MIN = 10
STRATEGIES = {"nearest": "Nearest fire", "risk": "Highest risk", "optimised": "Uncertainty-aware"}


@dataclass
class Unit:
    name: str
    cell: int
    speed: float  # m per minute
    capacity: int
    cooldown: float  # minutes
    ready: float = 0  # simulation minute


@lru_cache
def _rows():
    r = table("resources")
    return [
        (u, c, float(s), int(k), float(d))
        for u, c, s, k, d in zip(
            r.unit_id, cell_index(r.start_cell), r.speed_m_per_min, r.capacity_cells, r.cooldown_min
        )
    ]


def units() -> list[Unit]:
    return [Unit(*r) for r in _rows()]


def distance(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return 100.0 * np.hypot(a // N - b // N, a % N - b % N)


@njit(cache=True, nogil=True)
def _futures(T, D, rate, nb, burnable, K, H, U, blocked):
    """New cells affected after K for each stored draw. The same U gives the same luck whatever the plan."""
    out = np.zeros((T.shape[0], H + 1), np.int64)
    when = np.full(T.shape, 10**6)
    for m in range(T.shape[0]):
        Tm, Dm = T[m].copy(), D[m]
        S = np.zeros(T.shape[1])
        for t in range(K, K + H):
            S[:] = 0
            for i in range(Tm.size):
                if Tm[i] <= t < Tm[i] + Dm[i]:
                    for q in range(8):
                        j = nb[i, q]
                        if j >= 0:
                            S[j] += rate[t, i, q]
            for j in range(Tm.size):
                if S[j] > 0 and Tm[j] > t and burnable[j] and blocked[j] > t + 1 and U[m, t - K, j] < 1 - np.exp(-S[j]):
                    Tm[j] = t + 1
                    when[m, j] = t + 1
                    out[m, t - K + 1] += 1
        for h in range(H):
            out[m, h + 1] += out[m, h]
    return out, when


class Futures:
    """A bundle of possible fires with fixed luck, so plans can be compared fairly."""

    def __init__(self, T, D, rate, K, count, seed):
        rng = np.random.default_rng(seed)
        pick = rng.choice(len(T), count, replace=len(T) < count)
        self.T, self.D, self.rate, self.K = (
            np.where(T[pick] <= K, T[pick], 10**6).astype(np.int64),
            D[pick].astype(np.int64),
            rate,
            K,
        )
        self.U = rng.random((count, HORIZON, CELLS), dtype=np.float32)
        self.free = np.full(CELLS, 10**6)
        self.base, self.when = self.run(self.free)

    def run(self, blocked):
        return _futures(self.T, self.D, self.rate, NB, terrain().burnable, self.K, HORIZON, self.U, blocked)

    def loss(self, blocked) -> np.ndarray:
        return self.run(blocked)[0][:, HORIZON]


def long_rates(scenario: str, cutoff: int) -> np.ndarray:
    return spread_rates(terrain(), wind(scenario, cutoff, cutoff + HORIZON)[0])


def _arrive(u: Unit, cell, K) -> np.ndarray:
    """First step at which treatment holds."""
    start = max(u.ready, K * STEP_MIN)
    return np.ceil((start + distance(u.cell, cell) / u.speed) / STEP_MIN - 1e-9).astype(int)


def _patch(target: int, capacity: int, worth: np.ndarray) -> np.ndarray:
    """The most worthwhile cells within 300 m of the target."""
    r, c = divmod(target, N)
    near = [
        rr * N + cc
        for rr in range(max(r - 3, 0), min(r + 4, N))
        for cc in range(max(c - 3, 0), min(c + 4, N))
        if np.hypot(rr - r, cc - c) <= 3
    ]
    near = np.array([i for i in near if worth[i] > 0])
    return near[np.argsort(-worth[near], kind="stable")][:capacity] if len(near) else near


def _worth(f: Futures, arrive: int) -> np.ndarray:
    """Chance a cell ignites after the unit arrives and before the horizon."""
    return ((f.when > arrive) & (f.when <= f.K + HORIZON)).mean(0)


def plan(
    f: Futures, fleet: list[Unit], strategy: str, burning: np.ndarray, new6: np.ndarray, trials: int = 60
) -> list[dict]:
    K, taken, blocked = f.K, np.zeros(CELLS, bool), f.free.copy()
    current = f.loss(blocked).mean()
    dispatches, left = [], list(range(len(fleet)))
    all_cells = np.arange(CELLS)

    def option(k, target):
        a = int(_arrive(fleet[k], target, K))
        if a >= K + HORIZON:
            return None
        w = np.where(taken, 0, _worth(f, a))
        patch = _patch(target, fleet[k].capacity, w)
        return (a, patch) if len(patch) else None

    def commit(k, target, a, patch, gain, others):
        u = fleet[k]
        taken[patch] = True
        blocked[patch] = np.minimum(blocked[patch], a)
        dispatches.append(
            dict(
                unit=u.name,
                unit_index=k,
                from_cell=cell_id(u.cell),
                target=cell_id(int(target)),
                target_index=int(target),
                cells=[cell_id(int(i)) for i in patch],
                cell_index=[int(i) for i in patch],
                distance_km=round(float(distance(u.cell, target)) / 1000, 2),
                departs_minute=max(u.ready, K * STEP_MIN),
                arrives_step=a,
                arrives_minute=a * STEP_MIN,
                ready_again_minute=round(
                    max(u.ready, K * STEP_MIN) + float(distance(u.cell, target)) / u.speed + u.cooldown, 1
                ),
                capacity=u.capacity,
                speed=u.speed,
                cooldown=u.cooldown,
                still_unaffected=round(float((f.when[:, patch] > a).mean()), 3),
                burn_chance=round(float(_worth(f, a)[patch].mean()), 3),
                gain=gain,
                alternatives=others,
            )
        )

    if strategy != "optimised":
        for k in left:
            if strategy == "nearest":
                hot = np.flatnonzero(burning > 0.5)
                hot = hot if len(hot) else np.argsort(-burning)[:1]
                target = hot[np.argmin(distance(fleet[k].cell, hot))]
            else:
                target = int(np.argmax(np.where(taken, 0, new6)))
            o = option(k, target)
            if o:
                commit(k, target, *o, None, [])
        return dispatches

    while left:  # greedy over units: commit the single dispatch that saves the most, then look again
        scores = []
        for k in left:
            a = _arrive(fleet[k], all_cells, K)
            quick = np.zeros(CELLS)
            for s in np.unique(a[a < K + HORIZON]):
                w = np.where(taken, 0, _worth(f, int(s)))
                m = a == s
                quick[m] = w[m] * (w[m] < 0.98)
            pool = np.argsort(-quick, kind="stable")
            pool = pool[quick[pool] > 0.03]
            if not len(pool):
                continue
            sel = pool[np.unique(np.linspace(0, 1, trials // 2) ** 1.5 * (len(pool) - 1)).astype(int)]
            spaced = []  # well-separated high-value targets as well
            for c in pool:
                if all(distance(c, s) > 400 for s in spaced):
                    spaced.append(c)
                if len(spaced) == trials // 2:
                    break
            for target in {int(x) for x in (*sel, *spaced)}:
                o = option(k, target)
                if o:
                    b = blocked.copy()
                    b[o[1]] = np.minimum(b[o[1]], o[0])
                    gain = current - f.loss(b).mean()
                    scores.append((gain, k, target, o))
        if not scores:
            break
        scores.sort(key=lambda x: (-x[0], x[1], x[2]))
        gain, k, target, o = scores[0]
        if gain <= 0:
            break
        others = []
        for g, kk, t2, o2 in scores[1:]:
            if kk == k and distance(t2, target) > 500 and all(distance(t2, x["i"]) > 500 for x in others):
                others.append(dict(i=t2, target=cell_id(t2), gain=round(g, 1), arrives_minute=o2[0] * STEP_MIN))
            if len(others) == 3:
                break
        commit(k, target, *o, round(gain, 1), others)
        left.remove(k)
        current = f.loss(blocked).mean()
    return dispatches


def blocked_by(dispatches) -> np.ndarray:
    b = np.full(CELLS, 10**6)
    for m in dispatches:
        b[m["cell_index"]] = np.minimum(b[m["cell_index"]], m["arrives_step"])
    return b


def advance(fleet: list[Unit], dispatches: list[dict]) -> list[Unit]:
    out = [Unit(**vars(u)) for u in fleet]
    for m in dispatches:
        u = out[m["unit_index"]]
        u.cell, u.ready = m["target_index"], m["ready_again_minute"]
    return out


def score(f: Futures, dispatches) -> dict:
    after, _ = f.run(blocked_by(dispatches))
    out = {}
    for h in (3, 6, 12):
        d = f.base[:, h] - after[:, h]
        se = d.std(ddof=1) / np.sqrt(len(d))
        out[str(h * STEP_MIN)] = dict(
            without=round(float(f.base[:, h].mean()), 1),
            with_plan=round(float(after[:, h].mean()), 1),
            saved=round(float(d.mean()), 1),
            saved_low=round(float(d.mean() - 1.96 * se), 1),
            saved_high=round(float(d.mean() + 1.96 * se), 1),
            worse_in=round(float((d < 0).mean()), 3),
        )
    return out


def decide(p: Posterior, fleets: dict[str, list[Unit]], seed=99, planning=48, testing=400) -> dict[str, dict]:
    """Plans every strategy on one set of possible fires and scores it on another it has not seen."""
    rate = long_rates(p.scenario, p.cutoff)
    f = Futures(p.T, p.D, rate, p.cutoff, planning, [seed, p.cutoff])
    g = Futures(p.T, p.D, rate, p.cutoff, testing, [seed + 1, p.cutoff])
    out = {}
    for s in STRATEGIES:
        m = plan(f, fleets[s], s, p.prob["burning_now"], p.prob["new_affected_6"])
        waiting = [u.name for i, u in enumerate(fleets[s]) if i not in {x["unit_index"] for x in m}]
        out[s] = dict(dispatches=m, waiting=waiting, score=score(g, m), ready={u.name: u.ready for u in fleets[s]})
        fleets[s] = advance(fleets[s], m)
    return out
