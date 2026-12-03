# Petrel surfaces

Smoothed elevation and bathymetry grids for Petrel, cut from a frame's merged grid by `scripts/petrel_surfaces.py`. The surface is Relief's own generalisation by scale: the merged grid is averaged to the level's cell, then Gaussian-smoothed by that level's sigma in cells (regional 2,000 m and 1.0; detail 800 m and 0.8). Nothing else resamples the terrain.

```
uv run python scripts/petrel_surfaces.py ne_europe [--lods regional,detail] [--force] [--dry-run]
```

Output is `data/out/ne_europe/petrel/` (not committed). A second run on the same inputs, settings and code stops with "unchanged".

## Export frames

The frames registered with `"role": "export"` (docs/plan-petrel-frames.md) are drawn in the Petrel project's own CRS, ED50 / UTM 31N and 33N, so their surfaces are written without the rotation and nulls described below:

```
uv run python scripts/petrel_surfaces.py petrel_nw_europe --lods overview,regional,detail          # 800, 400, 200 m
uv run python scripts/petrel_surfaces.py petrel_nw_europe_barents --lods regional,detail           # 800, 400 m
```

Their grids are written as **Irap RMS binary** (`*_zdown.gri`; Petrel: Import > IRAP RMS grid (binary)), owner's choice 2026-12-01, at about half the size of the ASCII files: big-endian float32 in Fortran records, one record per row, Z positive down, undefined 1e30. The layout is xtgeo 4.28's `export_irap_binary`, and a test grid written here is byte-identical to xtgeo's own export of it; xtgeo reads it back equal to the ASCII grid. Petrel's handling of the 1e30 undefined value (rather than ASCII's 9999900) is unchecked until a Petrel session reads a `_norway_` grid, the only product with large null areas. Their nodes sit on the round coordinates of the frame (x0, x0 + cell, ... x1: one more node each way than cells), averaged from the merged grid onto cells centred on those nodes. Surfaces wider than 3,000 cells are previewed, and their climate weights computed, on a block-averaged copy; the Irap and GeoTIFF keep every node.

### Colour GeoTIFFs

Each level of an export frame also comes as a coloured image per colour scheme, `<id>_<level>_full_colour_<scheme>.tif` (RGB, 8 bit, deflate, tiled, BigTIFF when needed) with a `.tfw` world file, in the frame's ED50 CRS and on the surface's own nodes (pixel centre on node), for draping on the surface in Petrel. The schemes are Relief's five styles, each with its sky shade at its own strength (`terracotta`, `seabed`, `night`, `shell`, `air`; `base_tint.STYLES`), and `detuned`, the colours of `colourbar_elevation*` with the Detuned shade strengths (land 0.35, sea 0.9). The shade is computed at the level's own cell, in row strips padded by the sky-view search radius, so it is the same as one pass over the grid; climate weights (the arid ramp, the zone blend) come from the preview grid and are interpolated. `colour_schemes.csv` lists every scheme's stops within the frame's heights and depths, for a legend. `--colour none` leaves them out; `--colour terracotta,detuned` picks schemes. Time on this laptop for six schemes: 26 s at 800 m, 2 min at 400 m and 7.5 min at 200 m for frame A.

## Products

| Product | Content |
|---|---|
| `*_full_*` | every cell: land heights and sea-floor depths |
| `*_norway_*` | sea floor everywhere; land only in Norway, with a one-cell margin; land of every other country is null |
| `*_koppen.*` | Köppen-Geiger class code (1 to 30) on land, null at sea; regional level only |

Each surface comes as `.irap` (Irap classic ASCII, Z positive down, 9999900 undefined; Petrel imports it as a surface), `.tif` (float32, elevation with sea negative, nodata NaN) and a `_preview.png`. Grid nodes sit at cell centres; the CRS is EPSG:3035 (ETRS89 / LAEA Europe), so the Petrel project needs that CRS or a transform. With `--crs EPSG:25831` the same products are written in ETRS89 / UTM zone 31N, named `ne_europe_utm31_*`: the merged grid is warped once by averaging and smoothed there, not smoothed and warped again. The frame is a rotated rectangle in UTM, because the east of it lies 24° from the zone's central meridian; cells outside the source are null (18 % of the grid), and distances and areas east of about 9 E are distorted. Heights at test points match the 3035 surface to within 1 m. The Irap value order was checked against xtgeo 4.28 and the GeoTIFFs; no Petrel session has read the files yet.

## Colour bars

- `colourbar_elevation.{svg,png}` and the colour tables `colourbar_elevation_stops.csv` and `colourbar_elevation_256.csv`: one bar, sea floor on the shelf ramp to 1,300 m (deeper is the same colour), land on the temperate ramp to 2,000 m.
- `colourbar_elevation_by_climate.{svg,png}` and `colourbar_land_by_climate_zone.csv`: the sea bar and one land bar per climate zone. The base maps blend these by zone, so height and zone together decide a land colour and no single bar can show both.
- `colourbar_koppen.{svg,png}` and `koppen_legend.csv`: the classes present, for the `koppen` surface. Hues are indicative.

A Petrel surface takes one colour table. Climate is therefore carried as its own surface (`koppen`) with its own table, beside the elevation surface, rather than inside one bar.

## Limits

Vertical datums differ: Copernicus heights are on EGM2008 and EMODnet depths on chart datum, so the step at the coast is not unified. Smoothing closes narrow fjords and raises their floors; use the 800 m level where that matters. The `ne_europe` frame stops at 62 N, the Sodir North Sea boundary, so Norway is cut there. Confidence: Derived.

## Ramps for other programs

`scripts/colour_ramps.py` writes `preview/colour_ramps.json`: every ramp of the five styles (land as topography, sea as bathymetry) and of Detuned (the temperate land ramp, the shelf and the ocean scales), as stops in metres with no climate modification. The climate alterations sit beside the pure ramp, not in it: Terracotta's arid ramp and Detuned's boreal, tundra and arid ramps, on the same breaks, with `blend_checks` for a few mixed weights (Relief mixes the zones' colours in sRGB by weight). Each ramp says how Relief interpolates it (`oklab` or `srgb`), whether Relief draws it in steps, and carries colours Relief's own functions give at a few values. kit-colour reads the file (a file hand-off; Relief imports nothing from kit-colour) and writes the Petrel `.alut` tables, pure and climate variants, stepped and linear (`kcol alut`; `kpx colours` calls it). The older `scripts/petrel_colour_bars.py` is retired (2026-12-03). `tests/test_colour_ramps.py` keeps the file in step with `base_tint.py`; run the script after a change of stops.
