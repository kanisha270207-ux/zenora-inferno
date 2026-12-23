# Data

## Included

**Fire Program Analysis fire-occurrence database (FPA FOD), 1992-2015.** Karen C. Short, USDA Forest Service, 2017. US Government work in the public domain. Taken from the copy published at github.com/BuzzFeedNews/2018-07-wildfire-trends.

`scripts/prepare_fpa_fod.py` makes two California files from it:

| File | Contents |
|---|---|
| `fpa_fod_california_100ac.csv` | 4,474 fires of 100 acres or more |
| `california_cell_weeks.csv.gz` | 122,500 cell-weeks, 2004-2015, with a fire label and history features |

In that copy, about half the `fod_id` values are duplicated by rounding. The script uses `fpa_id` instead. Using `fod_id` silently drops most recent fires.

**Also included, from the same source:** `us_large_fires_1992_2015.csv.gz` (3,379 fires of 5,000 acres or more outside California) and weekly tables for Oregon (80,625 rows) and Florida (51,875 rows), made with the same method. On those two states the Random Forest is no better than logistic regression, and the app shows it.

**Simulated files** are named so and labelled Synthetic everywhere.

**Built-in outline map:** Natural Earth (public domain) through the world-atlas package, and US Census state lines through us-atlas.

**Why California?** It was the largest open, labelled fire record reachable while building. No Indian fire data is included. The Western Ghats landscape is synthetic terrain placed at a real location.

## Connectors

| Source | Set-up | Status |
|---|---|---|
| NASA FIRMS (MODIS, VIIRS) | Free key in `FIRMS_MAP_KEY` | Tested against simulated replies |
| ERA5 weather, through Open-Meteo | None. Free tier is non-commercial | Tested against simulated replies |
| Copernicus DEM, ESA WorldCover | None | Raster code tested on local files |
| Forest Survey of India, MODIS vegetation | Download by hand, then upload | Upload tested |

**The four connectors have never contacted the live services,** because the build environment blocked them. Try each one before a demonstration.

Licence and access notes were written from memory and appear in Dataset Explorer, Sources. Check them at the source.

## Uploading your own

CSV, TSV, JSON, GeoJSON, Excel, GeoTIFF or a zipped shapefile. Common column names are recognised (`lat`, `acq_date`, `rh`, `t2m`). For training, include a date and a `fire` column of 1/0 or yes/no.

To use Indian data, upload a FIRMS or Forest Survey of India file of fire points, then use **Join weather to fires**.

## Provenance labels

Every dataset and figure is marked Observed, Processed from observations, Synthetic, Simulated or Model prediction. A model trained on synthetic data is labelled Synthetic, and its limitations say what that means.
