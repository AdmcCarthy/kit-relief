"""Cut a region's terrain onto a frame grid of a given cell, for consumers that work on a grid of their own.

  python scripts/terrain_on.py <region> --cell 800 --out PATH [--source hires|fine]

The grid is anchored at the region's extent (its west and north edges), ceil(width / cell) by ceil(height / cell) cells, the
rule build_hires.py merges by, so a consumer that lays its own grid the same way lines up cell for cell. Heights are averaged
from the finer source (`data/raw/<region>/hires.tif`, or `data/out/<region>/fine/elevation.tif`), never sampled up: a cell finer
than the source is refused. Writes a float32 GeoTIFF (sea negative) and a JSON beside it naming the source and its attribution.
Relief owns terrain processing; this is the one place a consumer's grid is cut from it (docs/print-layers.md).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

from regions import load

ROOT = Path(__file__).resolve().parents[1]


def source_path(region: str, source: str | None) -> Path:
    candidates = {"hires": ROOT / "data" / "raw" / region / "hires.tif", "fine": ROOT / "data" / "out" / region / "fine" / "elevation.tif"}
    if source:
        return candidates[source]
    for p in candidates.values():
        if p.exists():
            return p
    raise FileNotFoundError(f"{region}: no hires.tif or fine/elevation.tif; build the region first (build_hires.py)")


def grid_of(extent, cell: float) -> tuple[int, int, rasterio.Affine]:
    x0, y0, x1, y1 = extent
    w, h = math.ceil((x1 - x0) / cell - 1e-9), math.ceil((y1 - y0) / cell - 1e-9)
    return h, w, rasterio.Affine(cell, 0, x0, 0, -cell, y1)


def cut(region: str, cell: float, out: Path, source: str | None = None) -> dict:
    reg = {r["id"]: r for r in load()["regions"]}[region]
    src_path = source_path(region, source)
    h, w, tr = grid_of(reg["extent"], cell)
    dst = np.full((h, w), np.nan, np.float32)
    with rasterio.open(src_path) as s:
        if s.res[0] > cell * 1.001:
            raise ValueError(f"{src_path}: source cell {s.res[0]:g} m is coarser than {cell:g} m; terrain is never sampled up")
        reproject(rasterio.band(s, 1), dst, dst_transform=tr, dst_crs=reg["crs"]["code"], resampling=Resampling.average,
                  dst_nodata=np.nan)
        src_cell = s.res[0]
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", driver="GTiff", height=h, width=w, count=1, dtype="float32", crs=reg["crs"]["code"],
                       transform=tr, nodata=np.nan, compress="deflate") as d:
        d.write(dst, 1)
        d.set_band_description(1, f"Terrain of {region} averaged to {cell:g} m (m, sea negative)")
    meta_src = src_path.with_suffix(".json") if src_path.name == "hires.tif" else src_path.parent / "meta.json"
    attribution = json.loads(meta_src.read_text(encoding="utf-8")).get("attribution", []) if meta_src.exists() else []
    shown = src_path.relative_to(ROOT) if src_path.is_relative_to(ROOT) else src_path
    info = {"region": region, "cell": cell, "shape": [h, w], "transform": list(tr)[:6], "source": str(shown),
            "source_cell": src_cell, "resampling": "average", "attribution": attribution}
    out.with_suffix(".json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("region")
    p.add_argument("--cell", type=float, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", choices=["hires", "fine"])
    a = p.parse_args()
    info = cut(a.region, a.cell, a.out, a.source)
    print(f"{a.region} at {a.cell:g} m: {info['shape'][0]} x {info['shape'][1]} cells from {info['source']} ({info['source_cell']:g} m)")


if __name__ == "__main__":
    main()
