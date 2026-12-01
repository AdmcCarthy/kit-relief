# Petrel surfaces

Smoothed elevation and bathymetry grids for Petrel, cut from a frame's merged grid by `scripts/petrel_surfaces.py`. Surfaces only: no images or previews. The colour bars are separate tables (see Colour bars). The surface is Relief's own generalisation by scale: the merged grid is averaged to the level's cell, then Gaussian-smoothed by that level's sigma in cells (regional 2,000 m and 1.0; detail 800 m and 0.8).

```
uv run python scripts/petrel_surfaces.py ne_europe [--lods regional,detail] [--force] [--dry-run]
```

Output is one folder per topic under the Petrel root (`config/local_paths.toml`): `relief_surfaces`, `bathymetry_surfaces`, `topography_surfaces`, and `colour_tables`. Each folder is registered with `kit_petrel_common`, so a second run on the same inputs, settings and code stops with "unchanged", and `--force` rebuilds it.

## CRS

The Petrel project CRS is ED50 / UTM zone 31N (EPSG:23031). Relief works in ETRS89 / UTM zone 31N (EPSG:25831), the house canonical CRS, and the surface is resampled onto a 23031 grid of the same cell size at the edge. Each 23031 node is moved to 25831 with the same ED50 operation as `kit-surfaces/scripts/crs.py` (ED50 to WGS 84 then WGS 84 to ETRS89, 2 m accuracy in the Volve area, which needs the installed grids). The run fails rather than fall back to a coarser operation. Do not use pyproj's default reverse 25831 to 23031 transform here: it is not the operation this run uses.
## Products

| Variant | Content |
|---|---|
| `land_and_sea` | every cell: land heights and sea-floor depths |
| `norway_land_and_sea` | sea floor everywhere; land only in Norway, with a one-cell margin; land of every other country is null |
| `bathymetry` | sea floor only (depths below zero); land is null |
| `topography` | land only (heights zero and above); sea is null |

`bathymetry` and `topography` split the `land_and_sea` surface at sea level, so together they match it cell for cell.

Names follow `000_NE_Europe_<variant>_<level>_<cell>m_ED50_UTM31N_ADMC`, for example `000_NE_Europe_bathymetry_regional_2000m_ED50_UTM31N_ADMC`. The 000 is the present-day age prefix (`kit_petrel_common.naming`); the name has no hyphen, no `zdown` or `up`, and ends with `_ADMC`. The CRS token is `ED50_UTM31N` because the name validator allows only letters, digits and underscores.

Each variant comes as an `.irap` (Irap classic ASCII, Z positive down, 9999900 undefined).

Grid nodes sit at cell centres. `ATTRIBUTION_ADMC.txt` holds the source credits and is written alongside the surfaces. The Irap value order was checked against xtgeo 4.28. No Petrel session has read the files yet.

## Colour bars

`scripts/petrel_colour_bars.py` writes one Petrel `.alut` per palette and variant to the `colour_tables` folder, plus `colour_index_ADMC.csv`. The palettes are the styles in `scripts/base_tint.py` (Terracotta, Sea floor first, Night chart, Shell and slate, Mountain air), coloured by the same function that draws the terrain. Variants: `topography`, `bathymetry`, `topography_and_bathymetry`, and `terracotta_topography_arid`. The colour tables are not tied to a region.

Each `.alut` is 256 plain `R,G,B,A` rows (alpha 255), the layout of the owner's working `.alut` tables. Row 1 is the lowest Petrel value and row 256 the highest. Petrel stretches the rows over the colour bar range, which the index gives for each file (`petrel_value_min` to `petrel_value_max`). The Petrel value is `-z_m` (height above sea level, or depth, as Relief draws it), to match the Irap surfaces. Stepped palettes (Terracotta) show as steps, with each step about 9 m wide on a 2,400 m bar. Linear palettes show as gradients. Land bars run to at least 2,000 m.

## Limits

Vertical datums differ: Copernicus heights are on EGM2008 and EMODnet depths on chart datum, so the step at the coast is not unified. Smoothing closes narrow fjords and raises their floors; use the detail level where that matters. The `ne_europe` frame stops at 62 N, the Sodir North Sea boundary, so Norway is cut there. About 18 % of the 23031 grid is null: it lies outside the source rotated frame. Confidence: Derived.
