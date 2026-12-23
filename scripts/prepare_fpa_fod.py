"""Derive the two real-data files that ship with ZENORA INFERNO from the FPA FOD.

Source: Short, K.C. (2017), Spatial wildfire occurrence data for the United States,
1992-2015 [FPA_FOD], USDA Forest Service Research Data Archive. Public domain.
Mirror used: https://github.com/BuzzFeedNews/2018-07-wildfire-trends (data/us_fires/*.csv)

Usage: python scripts/prepare_fpa_fod.py <folder with us_fires_*.csv> <output folder>

Outputs
  fpa_fod_california_100ac.csv     one row per reported fire of 100 acres or more
  california_cell_weeks.csv.gz     one row per 0.5 degree cell and week, 2004-2015. Label = 1 when at
                                   least one fire of 10 acres or more was discovered in that cell-week.
                                   Every feature uses only information from before the week begins.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

MIN_ACRES = 10
CELL = 0.5
FIRST_YEAR = 2004  # 1992-2003 is kept back as history for the climatology feature


def main(src: str, out: str) -> None:
    cols = ["fpa_id", "fire_name", "discovery_date", "stat_cause_descr", "fire_size", "latitude", "longitude", "state"]
    parts = [pd.read_csv(p, usecols=cols, low_memory=False) for p in sorted(Path(src).glob("us_fires_*.csv"))]
    df = pd.concat(parts)
    # fod_id is rounded in this CSV export (about half the values collide), so fpa_id is the only safe key
    df = df[df.state == "CA"].drop_duplicates("fpa_id").copy()
    df["date"] = pd.to_datetime(df.discovery_date)
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)

    big = df[df.fire_size >= 100].sort_values("date")
    big.assign(date=big.date.dt.date)[
        ["fpa_id", "fire_name", "date", "latitude", "longitude", "fire_size", "stat_cause_descr"]
    ].rename(columns={"fire_size": "size_acres", "stat_cause_descr": "cause"}).to_csv(
        out_dir / "fpa_fod_california_100ac.csv", index=False
    )

    f = df[df.fire_size >= MIN_ACRES].copy()
    f["ci"] = np.floor(f.latitude / CELL).astype(int)
    f["cj"] = np.floor(f.longitude / CELL).astype(int)
    epoch = pd.Timestamp("1992-01-01")
    f["w"] = (f.date - epoch).dt.days // 7
    n_weeks = (pd.Timestamp("2015-12-31") - epoch).days // 7
    cells = sorted(set(zip(f.ci, f.cj)))
    index = {c: i for i, c in enumerate(cells)}
    counts = np.zeros((len(cells), n_weeks))
    for ci, cj, w in zip(f.ci, f.cj, f.w):
        if w < n_weeks:
            counts[index[(ci, cj)], w] += 1
    cum = np.concatenate([np.zeros((len(cells), 1)), counts.cumsum(1)], axis=1)  # cum[:, w] = fires before week w
    rows = []
    for w in range((pd.Timestamp(f"{FIRST_YEAR}-01-01") - epoch).days // 7 + 1, n_weeks):
        start = epoch + pd.Timedelta(days=7 * w)
        # same season (+/- 3 weeks) in every earlier year on record
        seasonal = np.zeros(len(cells))
        years = 0
        c = w - 52
        while c - 3 >= 0:
            seasonal += cum[:, c + 4] - cum[:, c - 3]
            years += 1
            c -= 52
        rows.append(
            pd.DataFrame(
                {
                    "date": start.date(),
                    "latitude": [(a + 0.5) * CELL for a, _ in cells],
                    "longitude": [(b + 0.5) * CELL for _, b in cells],
                    "fires_prev_4w": cum[:, w] - cum[:, w - 4],
                    "fires_prev_52w": cum[:, w] - cum[:, w - 52],
                    "seasonal_rate": np.round(seasonal / years, 4),
                    "statewide_prev_4w": (cum[:, w] - cum[:, w - 4]).sum(),
                    "fire": (counts[:, w] > 0).astype(int),
                }
            )
        )
    table = pd.concat(rows)
    table.to_csv(out_dir / "california_cell_weeks.csv.gz", index=False)
    print(
        len(big),
        "fires >= 100 acres;",
        len(table),
        "cell-weeks;",
        round(table.fire.mean(), 4),
        "positive rate;",
        len(cells),
        "cells",
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
