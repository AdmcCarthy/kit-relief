"""Smoothed land and sea-floor surfaces for Petrel, in ED50 / UTM 31N (EPSG:23031), the Petrel project CRS.

The smoothing is Relief's own generalisation by scale (scripts/build.py): the merged grid is averaged to the level of
detail's cell, then Gaussian-smoothed by that level's sigma in cells (regional 2,000 m and sigma 1.0, detail 800 m and
sigma 0.8). The surface is built in ETRS89 / UTM 31N (EPSG:25831, the working CRS), then resampled onto a grid in
EPSG:23031 of the same cell size. Each node is moved into ETRS89 with the same ED50 transformation as
kit-surfaces/scripts/crs.py, so the Petrel grid sits where the Volve ED50 data sits.

Four surfaces per level of detail, each as an Irap classic ASCII grid (Petrel: Import > Irap classic grid, Z positive
down). Names start with the present-day age (000) and end with _ADMC (kit_petrel_common.naming). Each topic goes to its
own folder:

  000_NE_Europe_land_and_sea_<level>_<cell>m_ED50_UTM31N_ADMC        relief_surfaces: every cell, land and sea floor
  000_NE_Europe_norway_land_and_sea_<level>_<cell>m_ED50_UTM31N_ADMC  relief_surfaces: sea floor everywhere, land only in Norway
  000_NE_Europe_bathymetry_<level>_<cell>m_ED50_UTM31N_ADMC           bathymetry_surfaces: sea floor only; land is null
  000_NE_Europe_topography_<level>_<cell>m_ED50_UTM31N_ADMC           topography_surfaces: land only; sea is null

Bathymetry and topography are the land-and-sea surface split at sea level, so they match it cell for cell.

  uv run python scripts/petrel_surfaces.py ne_europe [--lods regional,detail] [--force] [--dry-run]

Reads data/raw/<region>/hires.tif (or merged.tif) and Natural Earth countries, and writes to the Petrel root
(config/local_paths.toml). A second run on the same inputs stops with "unchanged" (MANIFEST.json in each folder).
"""

from __future__ import annotations

import argparse
import functools
import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from areas import AREAS
from build import LOD_RULES
from kit_petrel_common import naming
from kit_petrel_common.paths import petrel_root
from kit_petrel_common.registry import Export, register, run_all
from pyproj import Transformer
from pyproj.aoi import AreaOfInterest
from pyproj.transformer import TransformerGroup
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.warp import reproject, transform_bounds
from scipy.ndimage import binary_dilation, gaussian_filter, map_coordinates
from shapely.geometry import shape
from shapely.ops import transform as shp_transform
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
NE_COUNTRIES = ROOT / "data" / "raw" / "natural_earth" / "ne_10m_admin_0_countries.geojson"
NODATA_IRAP = 9999900.0
ETRS_UTM31 = "EPSG:25831"  # working CRS: ETRS89 / UTM zone 31N
PETREL_CRS = "EPSG:23031"  # Petrel project CRS: ED50 / UTM zone 31N
CRS_NAME = "ED50_UTM31N"  # names allow letters, digits and underscore only
PRESENT_AGE_MA = 0.0  # relief surfaces are present-day: age prefix 000
VARIANT_KIND = {
    "land_and_sea": "relief_surfaces",
    "norway_land_and_sea": "relief_surfaces",
    "bathymetry": "bathymetry_surfaces",
    "topography": "topography_surfaces",
}
VOLVE_AOI = AreaOfInterest(2.0, 58.0, 3.0, 59.0)  # lon/lat box around the field, as in kit-surfaces/scripts/crs.py
PAD = 1000.0  # metres of extra grid around the frame before cropping; the ED50 shift is about 250 m
PREFIX = {"ne_europe": "NE_Europe"}
ATTRIBUTION = [
    "Copernicus DEM GLO-90: © DLR e.V. 2010-2014 and © Airbus 2014-2018, provided under COPERNICUS by the European Union and ESA.",
    "EMODnet Bathymetry Consortium (2024): EMODnet Digital Bathymetry (DTM).",
    "NOAA NCEI (2022) ETOPO 2022 15 Arc-Second Global Relief Model.",
    "Contains OS data © Crown copyright and database right 2026. © Kartverket.",
    "Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com",
]
ATTRIBUTION_FILE = naming.stem("ATTRIBUTION") + ".txt"


def raw_source(region: str) -> Path:
    """The frame's source grid: hires.tif when present, otherwise merged.tif."""
    raw = ROOT / "data" / "raw" / region
    return raw / "hires.tif" if (raw / "hires.tif").exists() else raw / "merged.tif"


def smoothed(region: str, lod: str) -> tuple[np.ndarray, rasterio.Affine, dict]:
    """Relief's smoothing for one level of detail, on the EPSG:25831 grid.

    The merged grid is warped once, by averaging, onto a grid that covers the frame, and smoothed there (never smoothed
    and warped again). Cells the frame does not reach are null; the smoothing is normalised so the edge of the data does
    not pull heights towards zero.
    """
    a = AREAS[region]
    cell = a["lods"][lod]["cell"]
    sigma = LOD_RULES[lod]["sigma"]
    src_path = raw_source(region)
    x0, y0, x1, y1 = transform_bounds(a["crs"], ETRS_UTM31, *a["extent"], densify_pts=41)
    x0, y0 = np.floor(x0 / cell) * cell, np.floor(y0 / cell) * cell
    w, h = int(np.ceil((x1 - x0) / cell)), int(np.ceil((y1 - y0) / cell))
    tr = rasterio.Affine(cell, 0, x0, 0, -cell, y0 + h * cell)
    z = np.full((h, w), np.nan, dtype="float32")
    with rasterio.open(src_path) as src:
        res_m = src.res[0] if src.crs.is_projected else src.res[1] * 111_000
        reproject(rasterio.band(src, 1), z, dst_transform=tr, dst_crs=ETRS_UTM31, dst_nodata=np.nan, tolerance=0.0,
                  resampling=Resampling.average if cell >= res_m else Resampling.bilinear)
    m = (~np.isnan(z)).astype("float32")
    num = gaussian_filter(np.nan_to_num(z, nan=0.0) * m, sigma)
    den = gaussian_filter(m, sigma)
    zs = np.where(m > 0, num / np.maximum(den, 1e-6), np.nan).astype("float32")
    return zs, tr, {"cell_m": cell, "sigma_cells": sigma}


def country_masks(region: str, shape_hw: tuple[int, int], tr: rasterio.Affine) -> tuple[np.ndarray, np.ndarray]:
    """Boolean grids on the EPSG:25831 surface grid: inside Norway, and inside any country (land), from Natural Earth 10 m."""
    to_crs = Transformer.from_crs("EPSG:4326", ETRS_UTM31, always_xy=True).transform
    feats = json.loads(NE_COUNTRIES.read_text(encoding="utf-8"))["features"]
    w0, s0, e0, n0 = AREAS[region]["box"]
    keep = []
    for f in feats:
        g = shape(f["geometry"])
        if g.bounds[2] < w0 or g.bounds[0] > e0 or g.bounds[3] < s0 or g.bounds[1] > n0:
            continue
        keep.append((f["properties"].get("ADMIN") or f["properties"].get("NAME"), shp_transform(to_crs, g)))
    nor = [g for n, g in keep if n == "Norway"]
    if not nor:
        raise SystemExit("Natural Earth has no Norway polygon in the frame")
    all_land = unary_union([g for _, g in keep])
    norway = unary_union(nor)
    r = lambda g: rasterize([(g, 1)], out_shape=shape_hw, transform=tr, fill=0, dtype="uint8").astype(bool)
    return r(norway), r(all_land)


def petrel_transformer():
    """ED50 / UTM 31N to ETRS89 / UTM 31N: the best available operation for the Volve area, as kit-surfaces/scripts/crs.py.

    Fails if the best operation needs grids that are not installed, rather than falling back to a coarser one.
    """
    group = TransformerGroup(PETREL_CRS, ETRS_UTM31, area_of_interest=VOLVE_AOI, always_xy=True)
    if not group.best_available or not group.transformers:
        missing = [str(o.name) for o in group.unavailable_operations]
        raise SystemExit(f"best transformation {PETREL_CRS} -> {ETRS_UTM31} needs grids that are not available: {missing}")
    return group.transformers[0]


def to_petrel(z: np.ndarray, tr: rasterio.Affine) -> tuple[np.ndarray, rasterio.Affine]:
    """Resample a surface on the EPSG:25831 grid onto an EPSG:23031 grid of the same cell size.

    Each EPSG:23031 node is moved into EPSG:25831 and the surface is read there, bilinear and null unless all four
    neighbours have values. Nodes outside the source are null.
    """
    h, w = z.shape
    cell = tr.a
    x0 = np.floor((tr.c - PAD) / cell) * cell
    y0 = np.floor((tr.f + tr.e * h - PAD) / cell) * cell
    w2 = int(np.ceil((tr.c + cell * w + PAD - x0) / cell))
    h2 = int(np.ceil((tr.f + PAD - y0) / cell))
    tr2 = rasterio.Affine(cell, 0, x0, 0, -cell, y0 + h2 * cell)
    xs = x0 + (np.arange(w2) + 0.5) * cell
    ys = tr2.f - (np.arange(h2) + 0.5) * cell
    X, Y = np.meshgrid(xs, ys)
    E, N = petrel_transformer().transform(X, Y)
    row = (N - tr.f) / tr.e - 0.5
    col = (E - tr.c) / tr.a - 0.5
    inside = (row >= 0) & (row <= h - 1) & (col >= 0) & (col <= w - 1)
    coords = np.array([np.clip(row, 0, h - 1), np.clip(col, 0, w - 1)])
    valid = (~np.isnan(z)).astype("float32")
    vals = map_coordinates(np.nan_to_num(z, nan=0.0).astype("float32"), coords, order=1)
    cov = map_coordinates(valid, coords, order=1)
    return np.where(inside & (cov > 0.999), vals, np.nan).astype("float32"), tr2


def window(z: np.ndarray) -> tuple[slice, slice]:
    """Rows and columns that hold any value."""
    fin = np.isfinite(z)
    rows, cols = np.flatnonzero(fin.any(axis=1)), np.flatnonzero(fin.any(axis=0))
    return slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)


def windowed(tr: rasterio.Affine, sl: tuple[slice, slice]) -> rasterio.Affine:
    return rasterio.Affine(tr.a, 0, tr.c + sl[1].start * tr.a, 0, tr.e, tr.f + sl[0].start * tr.e)


# ---------------------------------------------------------------- writers

def sea_land_split(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Sea floor (below zero) and land (zero and above) parts of a surface; the other part is null."""
    return np.where(z < 0, z, np.nan).astype("float32"), np.where(z >= 0, z, np.nan).astype("float32")


def write_irap(path: Path, z_down: np.ndarray, tr: rasterio.Affine) -> None:
    """Irap classic ASCII: nodes at the cell centres, x fastest, rows south to north, five values per line, 9999900 undefined.
    The value order was checked against xtgeo 4.28 (see tests/test_petrel_surfaces.py)."""
    h, w = z_down.shape
    cell = tr.a
    xmin, ymin = tr.c + cell / 2, tr.f + tr.e * h + cell / 2
    xmax, ymax = xmin + (w - 1) * cell, ymin + (h - 1) * cell
    vals = np.where(np.isnan(z_down), NODATA_IRAP, z_down)[::-1].ravel()
    pad = (-len(vals)) % 5
    vals = np.concatenate([vals, np.full(pad, NODATA_IRAP)]) if pad else vals
    lines = vals.reshape(-1, 5)
    with path.open("w", newline="\n") as f:
        f.write(f"-996 {h} {cell:.6f} {cell:.6f}\n{xmin:.6f} {xmax:.6f} {ymin:.6f} {ymax:.6f}\n{w} 0.000000 {xmin:.6f} {ymin:.6f}\n")
        f.write("0  0  0  0  0  0  0\n")
        for i in range(0, len(lines), 20000):
            f.write("\n".join(" ".join(f"{v:.2f}" for v in row) for row in lines[i : i + 20000]) + "\n")


# ---------------------------------------------------------------- build

@functools.lru_cache(maxsize=2)
def level_grids(region: str, lod: str) -> tuple[dict[str, np.ndarray], rasterio.Affine, float]:
    """The four ED50 variants for one level of detail, with their EPSG:23031 transform and cell size.

    Cached per process so the three topic exports share one smoothing pass.
    """
    t0 = time.time()
    zs, tr, cfg = smoothed(region, lod)
    cell = cfg["cell_m"]
    norway, land = country_masks(region, zs.shape, tr)
    zz = np.nan_to_num(zs, nan=0.0)
    # smoothing lifts narrow fjord floors above 0 and the coast polygon is coarser than the cell: keep a one-cell margin round Norway
    near_norway = binary_dilation(norway, iterations=1)
    nor = zs.copy()
    nor[~near_norway & ((zz >= 0) | land)] = np.nan
    full23, tr23 = to_petrel(zs, tr)
    sl = window(full23)
    full23, tr23 = full23[sl], windowed(tr23, sl)
    nor23 = to_petrel(nor, tr)[0][sl]
    bathy, topo = sea_land_split(full23)
    print(f"{lod}: {full23.shape[1]}x{full23.shape[0]} at {cell:.0f} m, {time.time() - t0:.0f} s")
    grids = {"land_and_sea": full23, "norway_land_and_sea": nor23, "bathymetry": bathy, "topography": topo}
    return grids, tr23, cell


def surface_stem(region: str, variant: str, lod: str, cell: float) -> str:
    """Name of one surface, e.g. 000_NE_Europe_bathymetry_regional_2000m_ED50_UTM31N_ADMC."""
    return naming.age_stem(PRESENT_AGE_MA, f"{PREFIX[region]}_{variant}_{lod}_{cell:.0f}m_{CRS_NAME}")


def build_variants(region: str, lods: list[str], variants: list[str]):
    """Build function for the shared runner: writes the given variants for each level, then the attribution."""

    def build(folder: Path) -> list[str]:
        files = []
        for lod in lods:
            grids, tr23, cell = level_grids(region, lod)
            for variant in variants:
                stem = surface_stem(region, variant, lod, cell)
                write_irap(folder / f"{stem}.irap", -grids[variant], tr23)
                files.append(f"{stem}.irap")
        (folder / ATTRIBUTION_FILE).write_text("\n".join(ATTRIBUTION) + "\n", encoding="utf-8")
        return [*files, ATTRIBUTION_FILE]

    return build


def make_exports(region: str, lods: list[str]) -> list[Export]:
    """One Export per topic folder. Each re-runs only when its own inputs, settings or code change."""
    inputs = (raw_source(region), NE_COUNTRIES)
    settings = {
        "region": region,
        "lods": {lod: {**LOD_RULES[lod], "cell_m": AREAS[region]["lods"][lod]["cell"]} for lod in lods},
        "crs": PETREL_CRS,
        "pad_m": PAD,
        "nodata": NODATA_IRAP,
    }
    by_kind: dict[str, list[str]] = {}
    for variant, kind in VARIANT_KIND.items():
        by_kind.setdefault(kind, []).append(variant)
    return [
        Export(
            kind=kind,
            inputs=inputs,
            settings={**settings, "variants": variants},
            build=build_variants(region, lods, variants),
        )
        for kind, variants in by_kind.items()
    ]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("region", nargs="?", default="ne_europe")
    p.add_argument("--lods", default="regional,detail")
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    for export in make_exports(a.region, a.lods.split(",")):
        register(export)
    verdicts = run_all(root=petrel_root(), force=a.force, dry_run=a.dry_run)
    for kind, verdict in verdicts.items():
        print(f"{kind}: {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
