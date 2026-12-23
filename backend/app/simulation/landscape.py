"""Terrain and vegetation for a 64 x 64 area of 100 m cells. Row 0 is the northern edge."""

import io
from dataclasses import dataclass, fields

import numpy as np
from scipy.ndimage import gaussian_filter, zoom

GRID = 64
CELL_M = 100.0
CELL_HA = CELL_M * CELL_M / 10_000  # 1 hectare

# code: (name, relative spread, burn duration in 10-minute steps, moisture of extinction %, canopy moisture offset %)
VEGETATION = {
    0: ("Bare or water", 0.0, 0, 1, 0.0),
    1: ("Grassland", 1.35, 2, 20, 0.0),
    2: ("Shrubland", 1.15, 4, 25, 1.0),
    3: ("Dry forest", 0.85, 7, 28, 1.5),
    4: ("Moist forest", 0.50, 9, 30, 4.0),
    5: ("Cropland", 0.70, 2, 20, 2.0),
}
VEG_NAMES = {k: v[0] for k, v in VEGETATION.items()}
SPREAD, BURN_STEPS, EXTINCTION, MOISTURE_OFFSET = (
    np.array([VEGETATION[k][i] for k in VEGETATION], float) for i in (1, 2, 3, 4)
)


@dataclass
class LandscapeGrid:
    elevation: np.ndarray  # metres
    vegetation: np.ndarray  # code, see VEGETATION
    vegetation_density: np.ndarray  # 0..1
    assets: np.ndarray  # 0/1 cells holding settlements or infrastructure

    @property
    def slope(self) -> np.ndarray:
        gy, gx = np.gradient(self.elevation, CELL_M)
        return np.degrees(np.arctan(np.hypot(gx, gy)))

    def to_bytes(self) -> bytes:
        return pack({f.name: getattr(self, f.name) for f in fields(self)})

    @classmethod
    def from_bytes(cls, raw: bytes) -> "LandscapeGrid":
        return cls(**unpack(raw))


def pack(arrays: dict[str, np.ndarray]) -> bytes:
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    return buf.getvalue()


def unpack(raw: bytes) -> dict[str, np.ndarray]:
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def _noise(rng: np.random.Generator, octaves=((4, 1.0), (8, 0.5), (16, 0.25), (32, 0.12))) -> np.ndarray:
    out = np.zeros((GRID, GRID))
    for n, amp in octaves:
        out += (
            amp
            * zoom(rng.normal(size=(n + 1, n + 1)), GRID / (n + 1), order=3, mode="nearest", grid_mode=True)[
                :GRID, :GRID
            ]
        )
    out -= out.min()
    return out / out.max()


def synthetic_assets(rng: np.random.Generator, vegetation: np.ndarray, slope: np.ndarray, count: int = 4) -> np.ndarray:
    assets = np.zeros((GRID, GRID), np.uint8)
    ok = np.argwhere((vegetation > 0) & (slope < np.percentile(slope, 45)))
    ok = ok[(ok.min(1) > 6) & (ok.max(1) < GRID - 7)]
    chosen: list[np.ndarray] = []
    for p in rng.permutation(ok):
        if all(np.hypot(*(p - q)) > 16 for q in chosen):
            chosen.append(p)
            r, c = p
            assets[r - 1 : r + 2, c - 1 : c + 2] = 1
            if len(chosen) == count:
                break
    return assets


def generate(seed: int, base_elevation: float = 600, relief: float = 700) -> LandscapeGrid:
    """Reproducible synthetic landscape: fractal terrain, a stream, elevation- and noise-driven vegetation."""
    rng = np.random.default_rng(seed)
    elevation = base_elevation + relief * gaussian_filter(_noise(rng), 1.2)
    slope = LandscapeGrid(elevation, *(np.zeros((GRID, GRID)),) * 3).slope
    wet = _noise(rng)
    height = (elevation - elevation.min()) / np.ptp(elevation)
    veg = np.full((GRID, GRID), 3, np.uint8)
    veg[wet > 0.62] = 4
    veg[(wet < 0.42)] = 2
    veg[(wet < 0.28) | (height > 0.88)] = 1
    veg[(height < 0.22) & (slope < 8) & (wet < 0.6)] = 5
    # stream: walk downhill across the grid, following the lowest neighbour column
    c = int(np.argmin(elevation[0, 8:-8])) + 8
    for r in range(GRID):
        lo = max(c - 1, 0)
        c = lo + int(np.argmin(elevation[r, lo : c + 2]))
        veg[r, c] = 0
    density = np.clip(0.35 + 0.6 * _noise(rng) + np.where(veg == 4, 0.1, 0), 0.2, 1.0)
    density[veg == 0] = 0
    return LandscapeGrid(elevation, veg, density, synthetic_assets(rng, veg, slope))


def cell_to_latlon(lat: float, lon: float, row, col):
    """Centre of a cell for a grid centred on lat, lon (local flat-earth approximation, fine at 6.4 km)."""
    north = (GRID / 2 - 0.5 - np.asarray(row)) * CELL_M
    east = (np.asarray(col) - GRID / 2 + 0.5) * CELL_M
    return lat + north / 111_320, lon + east / (111_320 * np.cos(np.radians(lat)))


def bounds(lat: float, lon: float) -> list[float]:
    half = GRID * CELL_M / 2
    dlat, dlon = half / 111_320, half / (111_320 * np.cos(np.radians(lat)))
    return [lat - dlat, lon - dlon, lat + dlat, lon + dlon]
