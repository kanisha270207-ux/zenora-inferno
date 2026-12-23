"""Source catalogue and download connectors. Hosts are fixed here; users never supply a URL to fetch."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import httpx
import numpy as np
import pandas as pd

from app.core.config import get_settings

SOURCES = [
    dict(
        key="fpa_fod",
        name="Spatial wildfire occurrence data for the United States, 1992-2015 (FPA FOD)",
        provider="USDA Forest Service",
        url="https://doi.org/10.2737/RDS-2013-0009.4",
        licence="US Government work, public domain. Citation requested: Short, K.C. (2017).",
        access="Open download, no account. A California extract ships with this project.",
        coverage="United States, 1992-2015",
        update_frequency="New editions every few years",
        variables=["location", "discovery date", "fire size", "cause"],
        acquisition="bundled",
    ),
    dict(
        key="firms",
        name="FIRMS active fire detections (MODIS and VIIRS)",
        provider="NASA LANCE FIRMS",
        url="https://firms.modaps.eosdis.nasa.gov/api/",
        licence="NASA open data policy. Acknowledge NASA LANCE FIRMS.",
        access="Needs a free MAP_KEY, set as FIRMS_MAP_KEY. Requests are limited per 10 minutes. Large archives are requested by email and uploaded by hand.",
        coverage="Global. MODIS from November 2000, VIIRS S-NPP from January 2012",
        update_frequency="Within about 3 hours of each satellite pass",
        variables=["location", "date", "brightness", "fire radiative power", "confidence"],
        acquisition="download",
    ),
    dict(
        key="era5",
        name="ERA5 daily weather through the Open-Meteo archive",
        provider="ECMWF / Copernicus, served by Open-Meteo",
        url="https://open-meteo.com/en/docs/historical-weather-api",
        licence="ERA5: Copernicus licence. Open-Meteo: CC BY 4.0, free tier for non-commercial use only.",
        access="No key on the free tier; daily call limits apply. Direct ERA5 from the Climate Data Store needs a free account; upload the resulting table.",
        coverage="Global, 1940 to about 5 days ago",
        update_frequency="Daily",
        variables=["temperature", "relative humidity", "wind speed", "wind direction", "rainfall"],
        acquisition="download",
    ),
    dict(
        key="copernicus_dem",
        name="Copernicus DEM GLO-30",
        provider="ESA / Copernicus, hosted on AWS Open Data",
        url="https://registry.opendata.aws/copernicus-dem/",
        licence="Free of charge under the Copernicus DEM licence, with attribution.",
        access="Open, no account. Read by the landscape builder.",
        coverage="Global land, 30 m",
        update_frequency="Static",
        variables=["elevation", "slope (calculated)"],
        acquisition="download",
    ),
    dict(
        key="worldcover",
        name="ESA WorldCover 2021 v200",
        provider="ESA",
        url="https://esa-worldcover.org/",
        licence="CC BY 4.0",
        access="Open, no account. Read by the landscape builder.",
        coverage="Global land, 10 m, for 2021",
        update_frequency="2020 and 2021 editions",
        variables=["land-cover class"],
        acquisition="download",
    ),
    dict(
        key="fsi",
        name="Forest fire and forest cover data",
        provider="Forest Survey of India",
        url="https://fsi.nic.in/",
        licence="Check the terms on the portal for each product before redistributing.",
        access="No public bulk API was confirmed. Obtain files from the portal or by request, then use the upload form.",
        coverage="India",
        update_frequency="Forest cover: about every two years. Fire alerts: seasonal",
        variables=["fire points", "forest cover"],
        acquisition="upload",
    ),
    dict(
        key="modis_vi",
        name="MODIS vegetation indices (MOD13)",
        provider="NASA LP DAAC",
        url="https://lpdaac.usgs.gov/products/mod13q1v061/",
        licence="NASA open data policy",
        access="Needs a free Earthdata account. Export a GeoTIFF or table, then use the upload form.",
        coverage="Global, from 2000, 250 m",
        update_frequency="Every 16 days",
        variables=["NDVI", "EVI"],
        acquisition="upload",
    ),
    dict(
        key="synthetic",
        name="Synthetic demonstration data",
        provider="ZENORA INFERNO",
        url="",
        licence="Same as this project",
        access="Generated locally with a recorded seed.",
        coverage="Not a real place record",
        update_frequency="On demand",
        variables=["weather", "vegetation", "terrain", "fire label"],
        acquisition="bundled",
    ),
]

TIMEOUT = httpx.Timeout(60, connect=10)


class SourceError(RuntimeError):
    """A download failed for a reason worth showing to the person."""


def fetch_firms(
    bbox: tuple[float, float, float, float], product: str, start: date, days: int, client: httpx.Client | None = None
) -> bytes:
    key = get_settings().firms_map_key
    if not key:
        raise SourceError(
            "FIRMS needs a free key. Request one at firms.modaps.eosdis.nasa.gov/api/map_key, set FIRMS_MAP_KEY in .env and restart. You can also upload a FIRMS CSV by hand."
        )
    area = ",".join(f"{v:.4f}" for v in bbox)
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{product}/{area}/{days}/{start.isoformat()}"
    try:
        with client or httpx.Client(timeout=TIMEOUT) as c:
            r = c.get(url)
    except httpx.HTTPError as exc:  # do not echo the URL: it contains the key
        raise SourceError(f"FIRMS could not be reached ({type(exc).__name__}).") from None
    if r.status_code != 200 or not r.text.lower().startswith(("latitude", "country_id")):
        raise SourceError(
            f"FIRMS did not return fire data (status {r.status_code}). Check the key, the area and the dates."
        )
    return r.content


DAILY = "temperature_2m_max,relative_humidity_2m_min,wind_speed_10m_max,wind_direction_10m_dominant,precipitation_sum"


def fetch_weather(points: pd.DataFrame, client: httpx.Client | None = None) -> pd.DataFrame:
    """Adds ERA5 daily weather to rows holding latitude, longitude and date."""
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT)

    def one(row):
        r = client.get(
            "https://archive-api.open-meteo.com/v1/archive",
            params=dict(
                latitude=row.latitude,
                longitude=row.longitude,
                start_date=str(row.date),
                end_date=str(row.date),
                daily=DAILY,
                timezone="UTC",
            ),
        )
        r.raise_for_status()
        body = r.json()
        d = body["daily"]
        return dict(
            temperature=d["temperature_2m_max"][0],
            relative_humidity=d["relative_humidity_2m_min"][0],
            wind_speed=d["wind_speed_10m_max"][0],
            wind_direction=d["wind_direction_10m_dominant"][0],
            rainfall=d["precipitation_sum"][0],
            elevation=body.get("elevation"),
        )

    try:
        with ThreadPoolExecutor(6) as pool:
            rows = list(pool.map(one, points.itertuples()))
    except (httpx.HTTPError, KeyError, IndexError) as exc:
        raise SourceError(
            f"The weather archive could not be read ({type(exc).__name__}). Its daily limit may have been reached; try fewer points."
        ) from None
    finally:
        if own:
            client.close()
    return pd.concat([points.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def sample_with_absences(fires: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    """n recorded fires plus n pseudo-absences: random days and nearby places with no recorded fire within 0.1 degrees and 3 days."""
    rng = np.random.default_rng(seed)
    f = fires.dropna(subset=["date"]).reset_index(drop=True)
    pos = f.sample(min(n, len(f)), random_state=seed)[["latitude", "longitude", "date"]].assign(fire=1)
    days = (pd.to_datetime(f.date) - pd.Timestamp("1970-01-01")).dt.days.to_numpy()
    lat, lon = f.latitude.to_numpy(), f.longitude.to_numpy()
    rows = []
    for _ in range(len(pos) * 50):
        if len(rows) == len(pos):
            break
        k = rng.integers(len(f))
        a, b, d = (
            lat[k] + rng.uniform(-0.3, 0.3),
            lon[k] + rng.uniform(-0.3, 0.3),
            int(rng.integers(days.min(), days.max() + 1)),
        )
        if not ((abs(lat - a) < 0.1) & (abs(lon - b) < 0.1) & (abs(days - d) <= 3)).any():
            rows.append((round(a, 4), round(b, 4), date(1970, 1, 1) + timedelta(days=d), 0))
    return pd.concat([pos, pd.DataFrame(rows, columns=["latitude", "longitude", "date", "fire"])]).reset_index(
        drop=True
    )
