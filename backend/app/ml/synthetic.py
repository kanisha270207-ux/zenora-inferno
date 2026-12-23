"""Synthetic ignition dataset for testing and demonstration. Never describe it as observed data."""

import numpy as np
import pandas as pd

from app.simulation.engine import fine_fuel_moisture
from app.simulation.landscape import VEG_NAMES


def generate(n: int = 12_000, seed: int = 7, south=11.0, west=76.0, north=13.0, east=78.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    day = rng.integers(0, 365 * 6, n)
    dates = pd.Timestamp("2019-01-01") + pd.to_timedelta(day, "D")
    doy = dates.day_of_year.to_numpy()
    dry = np.cos(2 * np.pi * (doy - 85) / 365)  # peaks in late March
    lat, lon = rng.uniform(south, north, n), rng.uniform(west, east, n)
    elevation = np.clip(700 + 500 * np.sin(lat * 6) * np.cos(lon * 5) + rng.normal(0, 150, n), 50, 2400)
    slope = np.clip(rng.gamma(2.2, 5, n), 0, 50)
    temp = 27 + 5 * dry - 6.5 * (elevation - 700) / 1000 + rng.normal(0, 2.5, n)
    rh = np.clip(62 - 24 * dry + rng.normal(0, 10, n), 8, 99)
    wind = np.clip(rng.gamma(3, 3.6, n), 0, 60)
    rain = np.where(rng.random(n) < 0.35 - 0.28 * dry, rng.exponential(9, n), 0)
    veg = rng.choice([1, 2, 3, 4, 5], n, p=[0.18, 0.2, 0.34, 0.18, 0.1])
    density = np.clip(rng.beta(4, 2, n), 0.05, 1)
    moisture = fine_fuel_moisture(temp, rh, rain)
    logit = (
        -2.6
        - 0.24 * (moisture - 9)
        + 0.045 * (wind - 10)
        + 0.02 * (slope - 10)
        + 1.2 * (density - 0.6)
        + np.array([0, 0.5, 0.35, 0.3, -0.9, -0.2])[veg]
    )
    fire = rng.random(n) < 1 / (1 + np.exp(-logit + rng.normal(0, 0.6, n)))
    df = pd.DataFrame(
        {
            "date": dates.date,
            "latitude": lat.round(4),
            "longitude": lon.round(4),
            "temperature": temp.round(1),
            "relative_humidity": rh.round(1),
            "wind_speed": wind.round(1),
            "wind_direction": rng.integers(0, 360, n),
            "rainfall": rain.round(1),
            "vegetation_density": density.round(3),
            "vegetation_type": [VEG_NAMES[v] for v in veg],
            "elevation": elevation.round(0),
            "slope": slope.round(1),
            "fire": fire.astype(int),
        }
    )
    return df.sort_values("date").reset_index(drop=True)
