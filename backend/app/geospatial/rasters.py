"""Builds a 64 x 64 landscape from real rasters by resampling onto a local 100 m grid."""

import math

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.env import Env
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

from app.geospatial.sources import SourceError
from app.simulation.landscape import CELL_M, GRID

# ESA WorldCover class -> simulator vegetation code, typical density
WORLDCOVER = {
    10: (3, 0.85),
    20: (2, 0.65),
    30: (1, 0.6),
    40: (5, 0.6),
    50: (0, 0),
    60: (0, 0),
    70: (0, 0),
    80: (0, 0),
    90: (1, 0.5),
    95: (4, 0.9),
    100: (1, 0.3),
}


def sample(path: str, lat: float, lon: float, resampling=Resampling.bilinear) -> np.ndarray:
    half = GRID * CELL_M / 2
    crs = f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m"
    try:
        with (
            Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="30", GDAL_HTTP_MAX_RETRY="2"),
            rasterio.open(path) as src,
        ):
            if src.crs is None:
                raise SourceError("The raster has no coordinate system, so it cannot be placed on the map.")
            with WarpedVRT(
                src,
                crs=crs,
                transform=from_origin(-half, half, CELL_M, CELL_M),
                width=GRID,
                height=GRID,
                resampling=resampling,
                nodata=src.nodata,
                add_alpha=src.nodata is None,
            ) as vrt:
                band = np.ma.array(
                    vrt.read(1), mask=(vrt.read(vrt.count) == 0) if src.nodata is None else vrt.read_masks(1) == 0
                )
    except rasterio.errors.RasterioError as exc:
        raise SourceError(f"The raster could not be read ({type(exc).__name__}).") from None
    if band.mask.all():
        raise SourceError("The raster does not cover this location.")
    if band.mask.mean() > 0.05:
        raise SourceError(f"The raster covers only {100 * (1 - band.mask.mean()):.0f}% of this 6.4 km square.")
    return band.filled(float(band.mean())) if resampling != Resampling.mode else band.filled(80)


def copernicus_dem_url(lat: float, lon: float) -> str:
    a, b = math.floor(lat), math.floor(lon)
    name = f"Copernicus_DSM_COG_10_{'N' if a >= 0 else 'S'}{abs(a):02d}_00_{'E' if b >= 0 else 'W'}{abs(b):03d}_00_DEM"
    return f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"


def worldcover_url(lat: float, lon: float) -> str:
    a, b = math.floor(lat / 3) * 3, math.floor(lon / 3) * 3
    tile = f"{'N' if a >= 0 else 'S'}{abs(a):02d}{'E' if b >= 0 else 'W'}{abs(b):03d}"
    return f"/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"


def vegetation_from_worldcover(classes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    veg, density = np.zeros(classes.shape, np.uint8), np.zeros(classes.shape)
    for code, (v, d) in WORLDCOVER.items():
        m = classes == code
        veg[m], density[m] = v, d
    return veg, density
