"""One feature definition shared by training and prediction, so the two can never drift apart."""

import numpy as np
import pandas as pd

from app.simulation.engine import fine_fuel_moisture
from app.simulation.landscape import VEG_NAMES

LABEL = "fire"
ENVIRONMENT = [
    "temperature",
    "relative_humidity",
    "wind_speed",
    "rainfall",
    "vegetation_density",
    "elevation",
    "slope",
    "fuel_moisture",
]
HISTORY = ["fires_prev_4w", "fires_prev_52w", "seasonal_rate", "statewide_prev_4w"]
SEASON = ["season_sin", "season_cos"]
VEG = [f"vegetation: {n}" for n in VEG_NAMES.values()]
LABELS = {
    "temperature": "Temperature",
    "relative_humidity": "Relative humidity",
    "wind_speed": "Wind speed",
    "rainfall": "Rainfall",
    "vegetation_density": "Vegetation density",
    "elevation": "Elevation",
    "slope": "Slope",
    "fuel_moisture": "Fuel moisture",
    "fires_prev_4w": "Fires here, last 4 weeks",
    "fires_prev_52w": "Fires here, last 52 weeks",
    "seasonal_rate": "Usual fires this season",
    "statewide_prev_4w": "Fires statewide, last 4 weeks",
    "season_sin": "Time of year (sine)",
    "season_cos": "Time of year (cosine)",
}


def engineer(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Adds derived columns. Returns the table and notes on what was derived."""
    df, notes = df.copy(), []
    if "date" in df and df.date.notna().any():
        angle = 2 * np.pi * pd.to_datetime(df.date).dt.day_of_year / 365.25
        df["season_sin"], df["season_cos"] = np.sin(angle).round(5), np.cos(angle).round(5)
        notes.append("Time of year encoded as sine and cosine of the day of year")
    if "fuel_moisture" not in df and {"temperature", "relative_humidity"} <= set(df):
        rain = df.rainfall.fillna(0) if "rainfall" in df else 0
        m = fine_fuel_moisture(df.temperature, df.relative_humidity, rain)
        df["fuel_moisture"] = np.where(df.temperature.isna() | df.relative_humidity.isna(), np.nan, m).round(2)
        notes.append(
            "Fuel moisture calculated from temperature, humidity and rain (Simard equations); it was not measured"
        )
    return df, notes


def usable_features(df: pd.DataFrame) -> list[str]:
    names = [
        c for c in ENVIRONMENT + HISTORY + SEASON if c in df and df[c].notna().mean() > 0.5 and df[c].nunique() > 1
    ]
    if "vegetation_type" in df and df.vegetation_type.notna().any():
        present = set(df.vegetation_type.dropna().str.lower())
        names += [f"vegetation: {n}" for n in VEG_NAMES.values() if n.lower() in present]
    return names


def matrix(df: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    veg = df.vegetation_type.fillna("").str.lower() if "vegetation_type" in df else None
    out = {}
    for f in features:
        if f.startswith("vegetation: "):
            if veg is None:
                raise KeyError("vegetation_type")
            out[f] = (veg == f.removeprefix("vegetation: ").lower()).astype(float)
        else:
            out[f] = df[f].astype(float)  # KeyError names the missing column
    return pd.DataFrame(out, index=df.index)


def label(name: str) -> str:
    return LABELS.get(name, name[:1].upper() + name[1:])
