"""Colour bars for the Petrel surfaces, one table per palette and variant, so Petrel can recreate Relief's palettes.

Each palette is one of the styles in scripts/base_tint.py (Terracotta, Sea floor first, Night chart, Shell and slate,
Mountain air). For each style the colours come from base_tint.style_tint, the same function that draws the terrain, so
the bars match the maps. Variants:

  topography                  land heights, 0 m up to the top land stop
  bathymetry                  sea floor, 0 m down to the deepest sea stop
  topography_and_bathymetry   one bar through sea level, matching the land_and_sea surface
  topography_arid             Terracotta only: the arid land ramp (where the climate is arid)

Each table is a Petrel .alut: 256 plain R,G,B,A rows (0-255, alpha 255), the layout of the owner's working .alut tables.
Row 1 is the lowest Petrel value and row 256 the highest. Petrel stretches the rows over the colour bar range, which
colour_index_ADMC.csv gives for each file (petrel_value_min to petrel_value_max). The Petrel value is -z_m, because the Irap surfaces
are Z positive down, where z_m is height above sea level (+) or depth (-), as Relief draws it. Each row is the colour
style_tint gives at that height, so stepped styles (Terracotta) show as steps and linear styles as gradients.

  uv run python scripts/petrel_colour_bars.py [--force] [--dry-run]

Writes to the colour_tables folder under the Petrel root (config/local_paths.toml). Names end with _ADMC. A second run on
the same inputs stops with "unchanged".
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from base_tint import STYLES, style_tint
from kit_petrel_common import naming
from kit_petrel_common.paths import petrel_root
from kit_petrel_common.registry import Export, register, run

STEP = 10.0  # metres between sample heights when finding the bar's breaks
ALUT_ENTRIES = 256  # rows in a Petrel .alut
LAND_TOP_MIN = 2000.0  # a bar runs to at least 2,000 m (the land scale of base.land_scale), so a flat land colour still has a range
VARIANTS = ("topography", "bathymetry", "topography_and_bathymetry")
INDEX_STEM = naming.stem("colour_index")


def sample_heights(style: str, variant: str) -> np.ndarray:
    """Metres above sea level (+) and depth (-) at which the bar has a row, sorted."""
    st = STYLES[style]
    kind = "topography" if variant.startswith("topography") and variant != "topography_and_bathymetry" else variant
    land_top = max(max(s[0] for s in st["land"]), LAND_TOP_MIN)
    sea_top = max(s[0] for s in st["sea"])
    lo = -sea_top if kind in ("bathymetry", "topography_and_bathymetry") else 0.0
    hi = land_top if kind in ("topography", "topography_and_bathymetry") else 0.0
    breaks = [s[0] for s in st["land"]] + [-s[0] for s in st["sea"]]
    grid = np.arange(lo, hi + STEP / 2, STEP)
    z = np.union1d(grid, np.array([b for b in breaks if lo <= b <= hi], dtype=np.float64))
    if kind == "topography":
        return z[z >= 0]
    if kind == "bathymetry":
        return z[z <= 0]
    return z


def bar_range(style: str, variant: str) -> tuple[float, float]:
    """Lowest and highest height of the bar, in metres (z, as Relief draws it)."""
    z = sample_heights(style, variant)
    return float(z.min()), float(z.max())


def alut_rows(style: str, variant: str) -> list[tuple[int, int, int]]:
    """The 256 colours of the .alut: row 0 at the lowest Petrel value (the highest z), row 255 at the highest."""
    lo, hi = bar_range(style, variant)
    z = np.linspace(hi, lo, ALUT_ENTRIES)
    arid = np.ones_like(z) if variant == "topography_arid" else None
    col = np.rint(style_tint(z, style, arid)).astype(int)
    return [(int(c[0]), int(c[1]), int(c[2])) for c in col]


def write_alut(path: Path, rgbs: list[tuple[int, int, int]]) -> None:
    path.write_text("\n".join(f"{r},{g},{b},255" for r, g, b in rgbs) + "\n", encoding="ascii", newline="\n")


def bars() -> list[tuple[str, str, str]]:
    """(style, variant, file stem) for every table."""
    out = []
    for style in STYLES:
        for variant in VARIANTS:
            out.append((style, variant, f"{style}_{variant}"))
    out.append(("terracotta", "topography_arid", "terracotta_topography_arid"))
    return out


def build_tables(folder: Path) -> list[str]:
    """Writes every .alut and the index; returns the file names written."""
    index = []
    files = []
    for style, variant, stem in bars():
        lo, hi = bar_range(style, variant)
        name = naming.stem(stem) + ".alut"
        write_alut(folder / name, alut_rows(style, variant))
        files.append(name)
        mode = "stepped" if STYLES[style]["stepped"] else "linear"
        index.append([name, STYLES[style]["name"], variant, mode, f"{0.0 - hi:g}", f"{0.0 - lo:g}", ALUT_ENTRIES])
    index_name = INDEX_STEM + ".csv"
    with (folder / index_name).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "palette", "variant", "mode", "petrel_value_min", "petrel_value_max", "entries"])
        w.writerows(index)
    return [*files, index_name]


def make_export() -> Export:
    return Export(
        kind="colour_tables",
        inputs=(Path(__file__).with_name("base_tint.py"),),
        settings={"step": STEP, "entries": ALUT_ENTRIES, "land_top_min": LAND_TOP_MIN, "variants": list(VARIANTS),
                  "styles": sorted(STYLES)},
        build=build_tables,
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    register(make_export())
    print(f"colour_tables: {run('colour_tables', root=petrel_root(), force=a.force, dry_run=a.dry_run)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
