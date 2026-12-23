"""INFERNO ENGINE: a physics-informed probabilistic cellular automaton.

Each ten-minute step, every burning cell gets one chance to ignite each of its eight neighbours with probability

    p = p0 * fuel * density * damping(moisture)^2 * exp(c V max(cos theta, 0)) * exp(a * slope) * diagonal

The slope factor follows Alexandridis et al. (2008). The wind factor uses their directional coefficient (0.131 per m/s) but
only speeds spread downwind: their full form lets strong wind shut down flank spread, which made fires in this grid smaller
as wind rose. The moisture damping polynomial follows Rothermel (1972) and is squared (MOISTURE_POWER) to sharpen the
response; fine dead fuel moisture uses Simard's (1968) equilibrium equations. tests/test_simulation.py checks that hotter,
drier and windier weather burns more and that fires stretch downwind.

p0 and the per-vegetation factors are illustrative and have NOT been calibrated against observed fires. Spread is capped at
one cell per step, which is 0.6 km/h, so fast grass fires are underestimated. Educational and research use only.

Common random numbers: the uniform draw for (seed, step, direction, cell) is the same whatever the strategy, so two
runs with the same seed differ only because of the intervention, not because of luck.
"""

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from app.simulation.landscape import (
    BURN_STEPS,
    CELL_HA,
    CELL_M,
    EXTINCTION,
    GRID,
    MOISTURE_OFFSET,
    SPREAD,
    LandscapeGrid,
)

ENGINE_VERSION = "1.0.0"
STEP_MINUTES = 10
# (row step, col step): N NE E SE S SW W NW
DIRS = np.array([(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)])
BEARING = np.arange(8) * 45.0
UNBURNED, BURNING, BURNED, EXTINGUISHED, FIRELINE, NONBURNABLE = range(6)
WIND, SLOPE_A = 0.131, 0.078
MOISTURE_POWER = 2.0  # sharpens the drop in spread as fine fuel gets wetter


@dataclass(frozen=True)
class Weather:
    temperature: float = 32.0  # deg C
    relative_humidity: float = 25.0  # %
    wind_speed: float = 18.0  # km/h
    wind_direction: float = 315.0  # degrees the wind blows FROM
    rainfall: float = 0.0  # mm in the last 24 h


def fine_fuel_moisture(temperature, relative_humidity, rainfall=0.0):
    """Fine dead fuel moisture (%) from air temperature (C) and relative humidity (%), plus a simple rain term."""
    t = np.asarray(temperature, float) * 9 / 5 + 32
    h = np.clip(np.asarray(relative_humidity, float), 1, 100)
    m = np.where(
        h < 10,
        0.03229 + 0.281073 * h - 0.000578 * h * t,
        np.where(
            h <= 50, 2.22749 + 0.160107 * h - 0.01478 * t, 21.0606 + 0.005565 * h**2 - 0.00035 * h * t - 0.483199 * h
        ),
    )
    return np.clip(m, 1, 35) + 12 * (1 - np.exp(-np.asarray(rainfall, float) / 4))


def shift(a: np.ndarray, dr: int, dc: int, fill=0):
    """Value each cell receives from the neighbour that lies (dr, dc) behind it."""
    out = np.full_like(a, fill)
    h, w = a.shape
    out[max(dr, 0) : h + min(dr, 0), max(dc, 0) : w + min(dc, 0)] = a[
        max(-dr, 0) : h + min(-dr, 0), max(-dc, 0) : w + min(-dc, 0)
    ]
    return out


class Suppressor(Protocol):
    def act(self, t: int, state: np.ndarray, engine: "Engine") -> tuple[np.ndarray, np.ndarray]:
        """Return boolean masks (burning cells extinguished, unburned cells turned into fireline)."""


@dataclass
class Result:
    ignited: np.ndarray  # step each cell caught fire, -1 = never
    ended: np.ndarray  # step burning stopped, -1 = never burned or still burning
    extinguished: np.ndarray  # 1 where burning was stopped by a resource
    fireline: np.ndarray  # step the cell was treated, -1 = never
    steps_run: int
    out_at: int | None  # step at which nothing was burning any more
    burning_series: list[int] = field(default_factory=list)
    burned_series: list[int] = field(default_factory=list)

    @property
    def burned_cells(self) -> int:
        return int((self.ignited >= 0).sum())

    @property
    def burned_area_ha(self) -> float:
        return self.burned_cells * CELL_HA

    def state_at(self, t: int) -> np.ndarray:
        s = np.full(self.ignited.shape, UNBURNED, np.uint8)
        s[(self.fireline >= 0) & (self.fireline <= t)] = FIRELINE
        lit = (self.ignited >= 0) & (self.ignited <= t)
        s[lit] = BURNING
        over = lit & (self.ended >= 0) & (self.ended <= t)
        s[over] = np.where(self.extinguished[over] == 1, EXTINGUISHED, BURNED)
        return s


class Engine:
    def __init__(self, land: LandscapeGrid, weather: Weather, base_probability: float = 0.30):
        if land.elevation.shape != (GRID, GRID):
            raise ValueError(f"Landscape must be {GRID} x {GRID}")
        if not 0 < base_probability <= 1:
            raise ValueError("base_probability must be in (0, 1]")
        self.land, self.weather, self.p0 = land, weather, base_probability
        veg = land.vegetation.astype(int)
        lapse = -6.5 * (land.elevation - land.elevation.mean()) / 1000
        self.fuel_moisture = (
            fine_fuel_moisture(weather.temperature + lapse, weather.relative_humidity, weather.rainfall)
            + MOISTURE_OFFSET[veg]
        )
        r = np.clip(self.fuel_moisture / EXTINCTION[veg], 0, 1)
        damping = np.clip(1 - 2.59 * r + 5.11 * r**2 - 3.52 * r**3, 0, 1)
        self.burn_steps = BURN_STEPS[veg].astype(int)
        self.burnable = (veg > 0) & (land.vegetation_density > 0)
        receive = (
            base_probability
            * SPREAD[veg]
            * (0.5 + 0.5 * land.vegetation_density)
            * damping**MOISTURE_POWER
            * self.burnable
        )
        v = weather.wind_speed / 3.6
        towards = (weather.wind_direction + 180) % 360
        self.p = np.empty((8, GRID, GRID))
        for d, (dr, dc) in enumerate(DIRS):
            dist = CELL_M * np.hypot(dr, dc)
            wind = np.exp(WIND * v * max(np.cos(np.radians(BEARING[d] - towards)), 0))
            rise = land.elevation - shift(land.elevation, dr, dc, fill=np.nan)
            angle = np.clip(np.degrees(np.arctan(rise / dist)), -25, 25)
            self.p[d] = receive * wind * np.exp(SLOPE_A * np.nan_to_num(angle)) * CELL_M / dist
        np.clip(self.p, 0, 0.95, out=self.p)

    def exposure(self, burning: np.ndarray, open_cells: np.ndarray) -> np.ndarray:
        """Probability that each open cell ignites in the next step, given the cells burning now."""
        stay = np.ones((GRID, GRID))
        for d, (dr, dc) in enumerate(DIRS):
            stay *= 1 - self.p[d] * shift(burning, dr, dc)
        return (1 - stay) * open_cells

    def run(
        self, ignitions: list[tuple[int, int]], seed: int, max_steps: int = 72, suppressor: Suppressor | None = None
    ) -> Result:
        ignited, ended, fireline = (np.full((GRID, GRID), -1, np.int16) for _ in range(3))
        extinguished = np.zeros((GRID, GRID), np.uint8)
        for r, c in ignitions:
            if not (0 <= r < GRID and 0 <= c < GRID):
                raise ValueError(f"Ignition ({r}, {c}) is outside the grid")
            if not self.burnable[r, c]:
                raise ValueError(f"Ignition ({r}, {c}) is on a cell with nothing to burn")
            ignited[r, c] = 0
        res = Result(ignited, ended, extinguished, fireline, 0, None)
        t = 0
        while True:
            burning = (ignited >= 0) & (ended < 0)
            res.burning_series.append(int(burning.sum()))
            res.burned_series.append(int((ignited >= 0).sum()))
            res.steps_run = t
            if not burning.any():
                res.out_at = t
                break
            if t == max_steps:
                break
            t += 1
            if suppressor is not None:
                out, line = suppressor.act(t, res.state_at(t - 1), self)
                out &= burning
                line &= (ignited < 0) & (fireline < 0) & self.burnable
                ended[out], extinguished[out], fireline[line] = t, 1, t
                burning &= ~out
            draws = np.random.default_rng([seed, t]).random((8, GRID, GRID))
            open_cells = self.burnable & (ignited < 0) & (fireline < 0)
            caught = np.zeros((GRID, GRID), bool)
            for d, (dr, dc) in enumerate(DIRS):
                caught |= shift(burning, dr, dc) & (draws[d] < self.p[d])
            burnt_out = burning & (t - ignited >= self.burn_steps)
            ended[burnt_out] = t
            ignited[caught & open_cells] = t
        return res
