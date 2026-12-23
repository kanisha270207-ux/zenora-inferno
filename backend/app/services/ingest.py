"""Dataset intake: detect, validate, clean, engineer, store. The raw file is written once and never changed."""

import gzip
import hashlib
import json
import re
import zipfile
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from app.core.config import ROOT, get_settings
from app.ml.features import LABEL
from app.models.tables import Dataset, EnvironmentalRecord, FireRecord

FORMATS = {
    ".csv": "CSV",
    ".gz": "CSV (gzip)",
    ".tsv": "TSV",
    ".json": "JSON",
    ".geojson": "GeoJSON",
    ".xlsx": "Excel",
    ".tif": "GeoTIFF",
    ".tiff": "GeoTIFF",
    ".zip": "Shapefile (zip)",
}
ALIASES = {
    "latitude": ["lat", "y_lat"],
    "longitude": ["lon", "long", "lng", "x_long"],
    "date": ["acq_date", "discovery_date", "alarm_date", "date_time", "datetime", "time", "observed_on"],
    "temperature": ["temp", "t2m", "temperature_2m", "temperature_2m_max", "air_temperature"],
    "relative_humidity": ["rh", "humidity", "relative_humidity_2m", "relative_humidity_2m_min"],
    "wind_speed": ["ws", "wind", "windspeed", "wind_speed_10m", "wind_speed_10m_max"],
    "wind_direction": ["wd", "wind_dir", "wind_direction_10m", "wind_direction_10m_dominant"],
    "rainfall": ["rain", "precipitation", "precipitation_sum", "tp"],
    "vegetation_density": ["ndvi", "canopy_density"],
    "vegetation_type": ["landcover", "land_cover", "vegetation"],
    "elevation": ["dem", "altitude", "elevation_m"],
    "slope": ["slope_deg"],
    "fuel_moisture": ["ffm", "fuel_moisture_content"],
    "size_acres": ["fire_size", "gis_acres", "acres"],
    "size_ha": ["hectares", "area_ha"],
    LABEL: ["fire_occurrence", "is_fire", "ignition", "label", "class", "classes"],
}
RANGES = {
    "temperature": (-60, 60),
    "relative_humidity": (0, 100),
    "wind_speed": (0, 250),
    "wind_direction": (0, 360),
    "rainfall": (0, 2000),
    "vegetation_density": (-0.2, 1),
    "elevation": (-450, 8900),
    "slope": (0, 90),
    "fuel_moisture": (0, 300),
    "size_acres": (0, 1e8),
    "size_ha": (0, 1e8),
}
WEATHER = ["temperature", "relative_humidity", "wind_speed", "wind_direction", "rainfall"]


class DatasetError(ValueError):
    """The file cannot be used. The message is written for the person who uploaded it."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def safe_name(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name.replace("\\", "/")).name).strip("._")
    return base[-120:] or "upload"


def detect_format(path: Path) -> str:
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt:
        raise DatasetError(
            f"{path.suffix or 'This file type'} is not supported. Use CSV, TSV, JSON, GeoJSON, Excel, GeoTIFF or a zipped shapefile."
        )
    head = path.open("rb").read(8)
    magic = {"Excel": b"PK", "Shapefile (zip)": b"PK", "CSV (gzip)": b"\x1f\x8b"}
    if (fmt in magic and not head.startswith(magic[fmt])) or (
        fmt == "GeoTIFF" and head[:4] not in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+")
    ):
        raise DatasetError(f"The file is named like {fmt}, but its contents are not.")
    if fmt in ("CSV", "TSV", "JSON", "GeoJSON") and b"\0" in head:
        raise DatasetError(f"The file is named like {fmt}, but it is not text.")
    return fmt


def read_table(path: Path, fmt: str) -> pd.DataFrame:
    limit = get_settings().max_dataset_rows
    try:
        if fmt.startswith("CSV"):
            # spreadsheets in much of Europe save CSV with semicolons and decimal commas
            with (gzip.open if fmt.endswith("(gzip)") else open)(path, "rt", encoding="utf-8", errors="replace") as f:
                head = f.readline()
            style = {"sep": ";", "decimal": ","} if head.count(";") > head.count(",") else {}
            df = pd.read_csv(path, nrows=limit + 1, low_memory=False, **style)
        elif fmt == "TSV":
            df = pd.read_csv(path, sep="\t", nrows=limit + 1, low_memory=False)
        elif fmt == "Excel":
            df = pd.read_excel(path, nrows=limit + 1)
        elif fmt == "JSON":
            df = pd.DataFrame(json.loads(path.read_text("utf-8")))
        else:
            import geopandas as gpd

            if fmt.startswith("Shapefile"):
                with zipfile.ZipFile(path) as z:
                    if sum(i.file_size for i in z.infolist()) > 10 * get_settings().max_upload_mb * 1_000_000:
                        raise DatasetError("The zip expands to more data than this server accepts.")
                g = gpd.read_file(f"zip://{path}")
            else:
                g = gpd.read_file(path)
            if g.crs is None:
                raise DatasetError("The file has no coordinate system, so its points cannot be placed on the map.")
            c = g.to_crs(4326).geometry.representative_point()
            df = pd.DataFrame(g.drop(columns=g.geometry.name))
            df = df.drop(columns=[k for k in df if k.lower() in ("latitude", "longitude", "lat", "lon")]).assign(
                latitude=c.y, longitude=c.x
            )
    except DatasetError:
        raise
    except Exception as exc:
        raise DatasetError(
            f"The {fmt} file could not be read ({type(exc).__name__}). Check that it opens in another program."
        ) from exc
    if len(df) > limit:
        raise DatasetError(f"The file has more than {limit:,} rows. Split it or filter it first.")
    if df.empty:
        raise DatasetError("The file has no rows.")
    return df


def standardise(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = df.copy()
    df.columns = [re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_") for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()]
    renamed = {}
    for target, names in ALIASES.items():
        if target not in df:
            hit = next((n for n in names if n in df), None)
            if hit:
                renamed[hit] = target
    return df.rename(columns=renamed), renamed


def _label(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return s.where(s.isin([0, 1])).astype(float)
    t = s.astype(str).str.strip().str.lower()
    return t.map(
        {
            "1": 1.0,
            "true": 1.0,
            "yes": 1.0,
            "fire": 1.0,
            "0": 0.0,
            "false": 0.0,
            "no": 0.0,
            "not fire": 0.0,
            "no fire": 0.0,
        }
    )


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rows_in, issues = len(df), []
    note = lambda check, n, action: issues.append({"check": check, "rows": int(n), "action": action}) if n else None
    dup = df.duplicated()
    note("Exact duplicate rows", dup.sum(), "Removed")
    df = df[~dup].copy()
    if {"latitude", "longitude"} <= set(df):
        for c in ("latitude", "longitude"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
        bad = ~(df.latitude.between(-90, 90) & df.longitude.between(-180, 180)) | (
            (df.latitude == 0) & (df.longitude == 0)
        )
        note("Missing or impossible coordinates", bad.sum(), "Removed")
        df = df[~bad]
    if "date" in df:
        d = pd.to_datetime(df.date, errors="coerce", utc=True, format="mixed")
        note("Unreadable dates", (d.isna() & df.date.notna()).sum(), "Set to missing")
        future = d > pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)
        note("Dates in the future", future.sum(), "Set to missing")
        df["date"] = d.where(~future).dt.date
    for c, (lo, hi) in RANGES.items():
        if c in df:
            v = pd.to_numeric(df[c], errors="coerce")
            note(f"{c}: not a number", (v.isna() & df[c].notna()).sum(), "Set to missing")
            out = v.notna() & ~v.between(lo, hi)
            note(f"{c}: outside {lo} to {hi}", out.sum(), "Set to missing")
            df[c] = v.where(~out)
    if LABEL in df:
        y = _label(df[LABEL])
        note("Fire label not recognised", y.isna().sum(), "Kept, but not used for training")
        df[LABEL] = y
    if df.empty:
        raise DatasetError("No usable rows were left after cleaning. Check the coordinate columns.")
    missing = {c: round(float(df[c].isna().mean()), 4) for c in df if df[c].isna().any()}
    kept = len(df) / rows_in
    worst = max([v for c, v in missing.items() if c in RANGES or c in ("date", LABEL)], default=0)
    status = "Good" if kept > 0.98 and worst < 0.05 else "Usable with gaps" if kept > 0.8 and worst < 0.5 else "Poor"
    return df.reset_index(drop=True), {
        "rows_in": rows_in,
        "rows_out": len(df),
        "issues": issues,
        "missing_share": missing,
        "status": status,
        "missing_policy": "Missing values are left missing here. The model fills them with training-period medians, so nothing leaks from the test period.",
    }


def classify(df: pd.DataFrame) -> str:
    if LABEL in df and df[LABEL].notna().any() and df[LABEL].nunique() == 2:
        return "labelled"
    if not {"latitude", "longitude"} <= set(df):
        raise DatasetError(
            "No latitude and longitude columns were found, so the rows cannot be placed. Name them latitude and longitude."
        )
    return "environmental" if any(c in df for c in WEATHER) else "fire_points"


def inspect(df: pd.DataFrame) -> list[dict]:
    out = []
    for c in df.columns:
        s, entry = df[c], {"name": c, "missing_share": round(float(df[c].isna().mean()), 4)}
        if pd.api.types.is_numeric_dtype(s) and s.notna().any():
            entry |= {
                "type": "number",
                "min": round(float(s.min()), 4),
                "max": round(float(s.max()), 4),
                "mean": round(float(s.mean()), 4),
            }
        else:
            entry |= {
                "type": "date" if c == "date" else "text",
                "examples": [str(v)[:40] for v in s.dropna().unique()[:3]],
            }
        out.append(entry)
    return out


def store(db: Session, ds: Dataset, df: pd.DataFrame) -> dict:
    """Writes the processed file and loads queryable records."""
    path = get_settings().data_dir / "processed" / f"{ds.id}.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as z:
        z.write(df.to_csv(index=False).encode())  # no name or time inside, so equal data gives an equal checksum
    ds.processed_path, ds.processed_sha256 = rel(path), sha256(path)
    ds.row_count, ds.variables = len(df), inspect(df)
    if {"latitude", "longitude"} <= set(df):
        ds.bounds = [
            round(float(v), 4) for v in (df.latitude.min(), df.longitude.min(), df.latitude.max(), df.longitude.max())
        ]
    if "date" in df and df.date.notna().any():
        ds.start_date, ds.end_date = df.date.dropna().min(), df.date.dropna().max()
    db.execute(delete(FireRecord).where(FireRecord.dataset_id == ds.id))
    db.execute(delete(EnvironmentalRecord).where(EnvironmentalRecord.dataset_id == ds.id))
    g = lambda c: df[c] if c in df else pd.Series([None] * len(df), index=df.index)
    val = lambda s: s.astype(object).where(s.notna(), None).tolist()
    loaded = {}
    if ds.kind == "fire_points":
        ha = g("size_ha") if "size_ha" in df else g("size_acres").astype(float) * 0.404686
        extra = [
            c for c in df if c in ("fire_name", "cause", "confidence", "frp", "brightness", "satellite", "bright_ti4")
        ]
        attrs = (
            json.loads(df[extra].astype(object).where(df[extra].notna(), None).to_json(orient="records"))
            if extra
            else [{}] * len(df)
        )
        rows = [
            dict(dataset_id=ds.id, latitude=a, longitude=b, occurred_on=d, size_ha=h, attributes=x)
            for a, b, d, h, x in zip(df.latitude.tolist(), df.longitude.tolist(), val(g("date")), val(ha), attrs)
        ]
        table, loaded["fire_records"] = FireRecord, len(rows)
    elif any(c in df for c in WEATHER) and {"latitude", "longitude"} <= set(df):
        cols = [*WEATHER, "vegetation_density", "vegetation_type", "elevation", "slope", "fuel_moisture"]
        data = {c: val(g(c)) for c in cols}
        base = zip(df.latitude.tolist(), df.longitude.tolist(), val(g("date")))
        rows = [
            dict(dataset_id=ds.id, latitude=a, longitude=b, observed_on=d, **{c: data[c][i] for c in cols})
            for i, (a, b, d) in enumerate(base)
        ]
        table, loaded["environmental_records"] = EnvironmentalRecord, len(rows)
    else:
        return loaded
    for i in range(0, len(rows), 5000):
        db.execute(insert(table), rows[i : i + 5000])
    return loaded


def load_processed(ds: Dataset) -> pd.DataFrame:
    if ds.status != "ready" or not ds.processed_path:
        raise DatasetError("This dataset has not been processed successfully yet.")
    path = resolve(ds.processed_path)
    if sha256(path) != ds.processed_sha256:
        raise DatasetError("The processed file has changed since it was recorded. Process the dataset again.")
    df = pd.read_csv(path, low_memory=False)
    if "date" in df:
        df["date"] = pd.to_datetime(df.date).dt.date
    return df


def inspect_raster(path: Path) -> dict:
    import rasterio
    from rasterio.warp import transform_bounds

    try:
        with rasterio.open(path) as src:
            if src.crs is None:
                raise DatasetError("The GeoTIFF has no coordinate system.")
            w, s, e, n = transform_bounds(src.crs, 4326, *src.bounds)
            step = max(src.width // 512, src.height // 512, 1)
            band = src.read(1, masked=True, out_shape=(src.height // step or 1, src.width // step or 1))
            if not band.count():
                raise DatasetError("The first band of the GeoTIFF is empty.")
            return {
                "bounds": [round(v, 4) for v in (s, w, n, e)],
                "rows": src.width * src.height,
                "crs": str(src.crs),
                "bands": src.count,
                "size": [src.width, src.height],
                "variables": [
                    {
                        "name": "band 1",
                        "type": "number",
                        "min": float(band.min()),
                        "max": float(band.max()),
                        "mean": round(float(band.mean()), 3),
                        "missing_share": round(1 - band.count() / band.size, 4),
                    }
                ],
            }
    except rasterio.errors.RasterioError as exc:
        raise DatasetError("The GeoTIFF could not be read.") from exc
