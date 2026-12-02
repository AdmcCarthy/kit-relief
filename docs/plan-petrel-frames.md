# Two frames that face north for Petrel

Written 2026-12-01 at the owner's request and revised the same day: both frames on ED50 (owner's decision), frame A in UTM 31N, frame B in the ED50 zone that suits the Barents Sea best.

**Signed off 2026-12-01.** Both frames as below, registered in `regions/regions.json` with `"role": "export"` (`petrel_nw_europe`, `petrel_nw_europe_barents`). Cell goals (owner): frame A at 200, 400 and 800 m, to test which serves; frame B at 400 and 800 m. Frame A is merged once at 200 m and frame B at 400 m (`build_hires.py run <id> --cell 200|400`); every Petrel grid is averaged from that one merged grid. Nodes sit on the round coordinates (item 4 below, as proposed); the smoothing is the existing level rule (sigma 1.2, 1.0 and 0.8 cells at overview, regional and detail) until a test shows it should change. The ED50 frames carry `towgs84` −87, −98, −121 (EPSG:1133, ED50 to WGS 84 (1)) in their `proj4` string, because a PROJ string otherwise drops the datum shift; GDAL and pyproj warp by the EPSG code.

Relief's Petrel surfaces (docs/petrel-surfaces.md) are cut from `ne_europe`, a frame in EPSG:3035. Written in UTM 31N, that frame becomes a rotated rectangle with 18 % of its cells null. The two frames below remove the problem at the source: each is a rectangle drawn in the Petrel project's own projected CRS, so the exported grid is axis-aligned, has round node coordinates and needs no rotation or warp in Petrel. They are export frames, not display frames: the 2.5 : 1 screen rule does not apply, and they would be registered with `"role": "export"` beside the existing `"analysis"` role.

North up means grid north. Grid north equals true north only on the zone's central meridian; elsewhere the meridians lean by the convergence angle given below. A north-up grid over 70 degrees of longitude at high latitude cannot avoid this: it is the price of one simple grid.

## Frame A: NW Europe to the top of the North Sea

![Frame A in ED50 / UTM 31N](img/frame_a_ed50_utm31.jpg)

| | Proposal |
|---|---|
| `id` | `petrel_nw_europe` |
| CRS | ED50 / UTM zone 31N, EPSG:23031 |
| Extent | x −530,000 to 1,400,000; y 5,150,000 to 7,000,000 |
| Size | 1,930 × 1,850 km |
| Designed from | west of Ireland (11 W), the Hebrides, Faroe–Shetland to 62.3 N (6.5 W), the Norwegian coast to 62.3 N, Oslofjord, the Polish coast at 16 E, the Alpine foreland at 47.5 N, Paris Basin and Brittany at 47 N; 50 km margin, rounded outwards to 10 km |
| Corners | SW 10.2 W 45.7 N; SE 14.6 E 45.9 N; NW 16.7 W 61.7 N; NE 20.4 E 62.0 N |
| Convergence | −11.2° to +10.6° over the design points (corners −17.5° to +15.4°) |
| Scale | 1.000 to 1.011 over the design points |
| Nodes | 1,000 m: 1,931 × 1,851 (3.6 million, Irap about 36 MB); 500 m: 3,861 × 3,701 (14.3 million, about 145 MB) |

The whole Sodir North Sea area, the UK, Danish, Dutch and German sectors, the Faroe–Shetland Basin, the Irish margin and onshore Britain, Benelux, northern France, Germany and southern Scandinavia lie inside. The Norwegian Sea north of 62.3 N does not. The map shows `central_graben` nested inside and the old `ne_europe` frame as it falls in this CRS.

## Frame B: NW Europe to the Barents Sea

![Frame B in ED50 / UTM 33N](img/frame_b_ed50_utm33.jpg)

| | Proposal |
|---|---|
| `id` | `petrel_nw_europe_barents` |
| CRS | ED50 / UTM zone 33N, EPSG:23033 |
| Extent | x −1,490,000 to 2,130,000; y 5,060,000 to 9,230,000 |
| Size | 3,620 × 4,170 km |
| Designed from | the points of frame A, the Norwegian Sea margin and Lofoten, Svalbard to 80.9 N, Franz Josef Land at 81 N, Novaya Zemlya to its north cape (65 E, 77 N), the Kara Gate (60 E, 70 N), the Pechora Sea, Kola and the White Sea, the Baltic and Gulf of Bothnia; 50 km margin; then widened west and south so the whole of frame A lies inside with 20 km to spare; rounded outwards to 10 km |
| Corners | SW 9.4 W 43.0 N; SE 35.3 E 43.9 N; NW 54.2 W 71.2 N; NE 80.1 E 74.0 N |
| Convergence | −21.5° (Ireland) to +49.3° (Novaya Zemlya) over the design points |
| Scale | under 1.01 in the North Sea, Norwegian Sea and western Barents Sea; 1.02 at Novaya Zemlya, 1.03 at the Kara Gate; 1.04 at the Irish margin, 1.05 on the frame's west edge |
| Nodes | 2,000 m: 1,811 × 2,086 (3.8 million, about 38 MB); 1,000 m: 3,621 × 4,171 (15.1 million, about 150 MB) |

**Why UTM 33N.** ED50 is the datum of Norwegian offshore petroleum work in the Barents Sea as in the North Sea, so frame B stays on ED50. Among the ED50 zones, 33N (central meridian 15 E) keeps the North Sea and the Barents Sea both under about 4 % scale error and is the zone in which Norway's national maps are drawn. Zones further east suit the Barents Sea a little better and the North Sea and Irish margin worse:

| ED50 zone | Size (first design) | Convergence | Worst scale | Note |
|---|---|---|---|---|
| **33N, EPSG:23033 (proposed)** | 3,480 × 4,010 km | −21.5° to +49.3° | 1.039 | balanced; Norway's national zone |
| 34N, EPSG:23034 | 3,700 × 3,910 km | −26.8° to +43.3° | 1.060 | |
| 35N, EPSG:23035 | 3,910 × 3,780 km | −32.3° to +37.3° | 1.083 | the zone of many Barents projects; the North Sea leans 30° |

The sizes in this table are for the design points alone, before the widening that keeps frame A inside.

The first draft of B (x −1,350,000 to 2,130,000; y 5,220,000 to 9,230,000) cut off frame A's south-west corner, Brittany and the Western Approaches, because the two zones are 12° apart and frame A turns by about 9° in UTM 33N. The widened frame holds all of A, so any grid exported from A has matching terrain in B.

A north-up rectangle around a band from Ireland to Novaya Zemlya carries ground the brief does not ask for: Iceland, east Greenland and its ice sheet in the north-west, the Baltic states, Belarus, Ukraine and the Crimea in the south-east, the Kara Sea and Yamal in the north-east. They are filled with data, not cut, so the grid stays a full rectangle.

## ED50 in practice

ED50 and ETRS89 differ here by about 90 m east and 210 m north (60 to 90 m and 200 to 250 m in the Barents Sea), computed with pyproj's default ED50 to WGS 84 transformation. The rounded extents are the same on either datum; what changes is that the merged grid is warped once into the ED50 zone, so every node is an ED50 coordinate. The transformation used is recorded with the products, because Petrel projects differ in which ED50 transformation they apply (for example the North Sea or the Norway offshore variant) and the choice moves positions by a few metres.

## Sources

The sources are those of every other frame (docs/sources.md): Copernicus DEM GLO-90 on land, EMODnet Bathymetry 2024 at sea, NOAA NCEI ETOPO 2022 where EMODnet ends (east of 43 E, so the Kara Sea, and in B's Greenland corner west of about 36 W). No new licence is needed.

Grids already on disk cover the frames as follows (10 km sample of each frame, first draft of B):

| | Any existing grid | Grids at 400 m or finer |
|---|---|---|
| A | 100 % (`europe_s2s`, 1,600 m) | 76 % (`ne_europe` 400 m, `north_sea` 150 m, `norwegian_sea` 250 m, `central_graben` 125 m) |
| B | 93 % | 57 % (adding `barents_sea` 400 m) |

The maps above were warped from those grids, with `world` and `atlantic` filling the rest, by `scripts/petrel_frame_maps.py`; they are previews, not the export grid. Faint stripes off east Greenland come from the `atlantic` grid. Stitching grids of different cells and smoothing would leave seams in a Petrel surface, so the proposal is a fresh boxed fetch per frame through `build_hires.py` (plan first, at about 250 m for A and 500 m for B), merged once in the frame's own CRS, and the Petrel products of `petrel_surfaces.py` cut from that grid without a second warp. The fetch waits for the owner's word.

## To sign off

1. **The two extents** above, or changes to the design points (for instance A further north to include Møre).
2. **Frame B's zone**: UTM 33N as proposed, or 35N if the Barents projects live there and the North Sea can lean.
3. **Grid cells**: A at 500 m and 1,000 m; B at 1,000 m and 2,000 m.
4. **Node positions.** Relief writes nodes at cell centres (A at 1,000 m would start at −529,500). For Petrel, nodes on the round values (−530,000 and every 1,000 m) are proposed, one more node each way; the Irap header and the GeoTIFF would both say so.
5. **Smoothing.** The `ne_europe` surfaces are averaged to the cell and Gaussian-smoothed (sigma 1.0 at 2,000 m, 0.8 at 800 m). For an export frame, averaging without the extra smoothing is an option; it keeps narrow fjords open.
6. **Products**: the `full` surface (land and sea) as now; whether a sea-only or Norway-only surface (`*_norway_*`) and the Köppen surface are wanted in these frames.

Once signed off: register both in `regions/regions.json` with pinned `points` corners (as `central_graben`), `regions.py sync`, a test that keeps export frames axis-aligned in their declared CRS and frame A inside frame B, then `build_hires.py plan` for each. Confidence: Derived (extents and distortion computed with pyproj from the design points; coverage sampled every 10 km).

## Built, 2026-12-02

Fetched (GLO-90, EMODnet 2024, IBCAO 5.2 for B, ETOPO for A; ETOPO for B failed with NOAA's 503 and was not needed) and merged once: A at 200 m (9,650 × 9,250, 200 s, no null cells, EMODnet 97.8 % of the sea floor), B at 400 m (9,050 × 10,425, 297 s, no null cells, EMODnet 86 % and IBCAO 13 %). The first background merge was stopped for low memory; the feather of the blend is now computed in row strips (`build_hires.feather_weight`, identical to one transform, tested) and both merges ran in the foreground.

Petrel grids (`data/out/<id>/petrel/`, not committed; Irap RMS binary `.gri`, GeoTIFF and preview each):

| Frame | Cell | Nodes | First node (x, y) | `.gri` |
|---|---|---|---|---|
| A | 800 m | 2,413 × 2,313 | −529,600, 5,150,400 | 22 MB |
| A | 400 m | 4,826 × 4,626 | −530,000, 5,150,000 | 89 MB |
| A | 200 m | 9,651 × 9,251 | −530,000, 5,150,000 | 357 MB |
| B | 800 m | 4,525 × 5,213 | −1,489,600, 5,060,000 | 94 MB |
| B | 400 m | 9,051 × 10,426 | −1,490,000, 5,060,000 | 378 MB |

Nodes sit on whole multiples of the cell inside the frame, so every 800 m node is also a 400 m and a 200 m node; A at 800 m and B at 800 m start 400 m inside the frame edge because neither frame is a whole number of 800 m cells. Each `.gri` was read back with xtgeo 4.28 and matches its GeoTIFF node for node, nulls included. Not yet checked: a Petrel import, and Petrel's reading of the binary undefined value (1e30) on a `_norway_` grid.

Colour GeoTIFFs added 2026-12-02 at the owner's request: every level of both frames as an RGB GeoTIFF in each colour scheme (Terracotta, Sea floor first, Night chart, Shell and slate, Mountain air, Detuned), on the grid nodes, with world files and `colour_schemes.csv` (docs/petrel-surfaces.md). Frame A at 200 m runs 33 to 49 MB per scheme.
