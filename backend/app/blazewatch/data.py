"""Loading and cleaning of the Blazewatch files. Row 0 of the grid is the SOUTHERN edge here (y grows northwards)."""

from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd

from app.core.config import ROOT

FOLDER = ROOT / "data" / "raw" / "blazewatch"
N = 64
CELLS = N * N
SOURCES = ["DRONE_A", "DRONE_B", "GROUND_A", "SAT_A"]
REASONS = ["duplicate packet", "missing reading", "error code (-999)", "outside the physical range 0 to 1"]


def cell_index(ids: pd.Series) -> np.ndarray:
    return ids.str[1:].astype(int).to_numpy()


def cell_id(i: int) -> str:
    return f"C{i:04d}"


@lru_cache
def table(name: str) -> pd.DataFrame:
    return pd.read_csv(FOLDER / f"{name}.csv")


@dataclass
class Terrain:
    elevation: np.ndarray
    fuel: np.ndarray
    moisture: np.ndarray
    cover: np.ndarray
    burnable: np.ndarray
    issues: dict


@lru_cache
def terrain() -> Terrain:
    raw = table("terrain")
    t = raw.drop_duplicates("cell_id").copy()
    t["i"] = cell_index(t.cell_id)
    t = t.set_index("i").sort_index()
    if len(t) != CELLS or not ((t.y_m // 100 * N + t.x_m // 100) == t.index).all():
        raise ValueError("terrain.csv does not describe the 64 x 64 grid")
    feet = t.elevation_unit == "ft"
    fuel = t.fuel_density.where(t.fuel_density.between(0, 1))
    moist = t.fuel_moisture.where(t.fuel_moisture.between(0, 1))
    # neighbouring cells are uncorrelated in these files (r = 0.00 and 0.01), so interpolation would add nothing
    fill = lambda s: s.fillna(s.groupby(t.land_cover).transform("median")).to_numpy()
    issues = {
        "Duplicate rows removed": int(len(raw) - len(t)),
        "Elevations converted from feet": int(feet.sum()),
        "Fuel densities filled": int(fuel.isna().sum()),
        "Fuel moistures filled": int(moist.isna().sum()),
    }
    return Terrain(
        np.where(feet, t.elevation * 0.3048, t.elevation),
        fill(fuel),
        fill(moist),
        t.land_cover.to_numpy(),
        (t.land_cover != "rock").to_numpy(),
        issues,
    )


@dataclass
class Observations:
    cell: np.ndarray
    step: np.ndarray
    source: np.ndarray
    value: np.ndarray
    issues: dict = field(default_factory=dict)
    received: int = 0


def thermal(scenario: str, cutoff: int) -> Observations:
    """Readings that had ARRIVED by the cutoff. Everything later is dropped before anything else is looked at."""
    d = table("thermal_packets")
    d = d[(d.scenario_id == scenario) & (d.available_step <= cutoff)]
    if (d.event_step > d.available_step).any():
        raise ValueError("A packet arrived before it was measured")
    received = len(d)
    u = d.drop_duplicates("packet_id")
    v = u.thermal_value.where(u.thermal_unit != "pct", u.thermal_value / 100)
    missing, code = u.thermal_value.isna(), u.thermal_value == -999
    outside = ~missing & ~code & ~v.between(0, 1)
    ok = ~(missing | code | outside)
    u, v = u[ok], v[ok]
    return Observations(
        cell_index(u.cell_id),
        u.event_step.to_numpy(),
        pd.Categorical(u.source_id, SOURCES).codes.astype(int),
        v.to_numpy(float),
        dict(zip(REASONS, (received - len(ok), int(missing.sum()), int(code.sum()), int(outside.sum())))),
        received,
    )


def wind(scenario: str, cutoff: int, last_step: int) -> tuple[np.ndarray, dict]:
    """Wind towards east and north (m/s) for steps 0..last_step, using only packets that had arrived by the cutoff.

    A robust kernel over event time (geometric median) shrugs off bad stations and still follows a sudden swing.
    After the last report the wind is assumed to persist: the swings differ by scenario and cannot be foreseen.
    """
    d = table("weather_packets")
    d = d[(d.scenario_id == scenario) & (d.available_step <= cutoff)]
    u = d.drop_duplicates("packet_id")
    speed = u.wind_speed.where(u.speed_unit != "km/h", u.wind_speed / 3.6)
    ok = speed.between(0, 40) & u.wind_from_deg.between(0, 360)
    issues = {
        "received": len(d),
        "duplicate packet": len(d) - len(u),
        "unusable wind reading": int((~ok).sum()),
        "humidity outside 0 to 100": int((u.humidity_pct.notna() & ~u.humidity_pct.between(0, 100)).sum()),
    }
    a = np.radians(u.wind_from_deg[ok].to_numpy())
    xy = np.c_[-np.sin(a), -np.cos(a)] * speed[ok].to_numpy()[:, None]
    t = u.event_step[ok].to_numpy()
    out = np.zeros((last_step + 1, 2))
    for s in range(last_step + 1):
        s0 = min(s, cutoff)
        width = 0.7
        while (w := np.exp(-0.5 * ((t - s0) / width) ** 2)).sum() < 8 and width < 6:  # widen where reports are thin
            width *= 1.3
        m = np.average(xy, axis=0, weights=w)
        for _ in range(25):
            r = w / np.maximum(np.hypot(*(xy - m).T), 0.05)
            m = (xy * r[:, None]).sum(0) / r.sum()
        out[s] = m
    return out, issues
