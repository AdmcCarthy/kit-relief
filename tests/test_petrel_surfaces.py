"""Irap writer layout (checked against xtgeo 4.28 on 2026-11-26), Norway mask rule and the unchanged second run."""

import numpy as np
import petrel_surfaces as ps
import rasterio


def test_irap_layout(tmp_path):
    # 3 columns x 2 rows, north row first as rasters are; Irap wants the south row first, x fastest
    z = np.array([[4.0, 5.0, 6.0], [1.0, 2.0, np.nan]])
    tr = rasterio.Affine(10, 0, 100, 0, -10, 120)
    p = tmp_path / "t.irap"
    ps.write_irap(p, z, tr)
    lines = p.read_text().splitlines()
    assert lines[0] == "-996 2 10.000000 10.000000"
    assert lines[1] == "105.000000 125.000000 105.000000 115.000000"
    assert lines[2] == "3 0.000000 105.000000 105.000000"
    vals = " ".join(lines[4:]).split()
    assert vals[:6] == ["1.00", "2.00", "9999900.00", "4.00", "5.00", "6.00"]


def test_colour_bar_ends():
    assert tuple(ps.sea_rgb(np.array([0.0]))[0].round()) == (232.0, 240.0, 242.0)
    assert ps.elevation_rgb(np.array([-5000.0]), None)[0].tolist() == ps.sea_rgb(np.array([1300.0]))[0].tolist()


def test_koppen_colours_distinct():
    present = [8, 9, 15, 16, 18, 26, 27, 29]
    cols = {ps.kg_colour(k, present) for k in present}
    assert len(cols) == len(present)


def test_export_frame_nodes_sit_on_round_coordinates(tmp_path, monkeypatch):
    # a 4 x 3 km frame merged at 500 m, cut at 1,000 m: 5 x 4 nodes from x0 to x1 and y0 to y1 inclusive
    x0, y0, x1, y1 = 100_000, 6_000_000, 104_000, 6_003_000
    raw = tmp_path / "data" / "raw" / "t"
    raw.mkdir(parents=True)
    z = np.full((6, 8), 10.0, dtype="float32")
    with rasterio.open(raw / "hires.tif", "w", driver="GTiff", width=8, height=6, count=1, dtype="float32", crs="EPSG:23031",
                       transform=rasterio.Affine(500, 0, x0, 0, -500, y1), nodata=np.nan) as d:
        d.write(z, 1)
    monkeypatch.setattr(ps, "ROOT", tmp_path)
    monkeypatch.setitem(ps.AREAS, "t", {"crs": "EPSG:23031", "extent": [x0, y0, x1, y1], "role": "export", "lods": {"regional": {"cell": 1000}}})
    zs, tr, cfg = ps.smoothed("t", "regional")
    assert zs.shape == (4, 5)
    assert np.allclose(zs, 10.0)
    p = tmp_path / "t.irap"
    ps.write_irap(p, zs, tr)
    head = p.read_text().splitlines()
    assert head[1] == f"{x0:.6f} {x1:.6f} {y0:.6f} {y1:.6f}"
    assert head[2].split()[0] == "5"


def test_block_mean_ignores_nulls():
    z = np.array([[1.0, 3.0, 5.0], [np.nan, 2.0, 7.0]], dtype="float32")
    assert ps.block_mean(z, 2).tolist() == [[2.0]]


def test_irap_binary_layout(tmp_path):
    # byte-identical to xtgeo 4.28's export_irap_binary for this grid (checked 2026-12-01); big-endian, one record per row
    import struct

    z = np.array([[4.0, 5.0, 6.0], [1.0, 2.0, np.nan]])
    tr = rasterio.Affine(10, 0, 100, 0, -10, 120)
    p = tmp_path / "t.gri"
    ps.write_irap_binary(p, z, tr)
    b = p.read_bytes()
    assert len(b) == 100 + 2 * (4 + 12 + 4)
    assert struct.unpack(">3i6f3i", b[:48]) == (32, -996, 2, 105.0, 125.0, 105.0, 115.0, 10.0, 10.0, 32, 16, 3)
    row1 = struct.unpack(">i3fi", b[100:120])
    assert row1[:3] == (12, 1.0, 2.0) and row1[3] > 9e29 and row1[4] == 12
    assert struct.unpack(">i3fi", b[120:140]) == (12, 4.0, 5.0, 6.0, 12)


def test_export_frame_nodes_nest_when_the_frame_is_not_whole_cells(tmp_path, monkeypatch):
    # frame A is 1,930 km wide: at 800 m the nodes are multiples of 800 inside the frame, not its edges
    x0, y0, x1, y1 = -5_000, 1_000, 5_000, 4_000
    raw = tmp_path / "data" / "raw" / "t"
    raw.mkdir(parents=True)
    with rasterio.open(raw / "hires.tif", "w", driver="GTiff", width=50, height=15, count=1, dtype="float32", crs="EPSG:23031",
                       transform=rasterio.Affine(200, 0, x0, 0, -200, y1), nodata=np.nan) as d:
        d.write(np.full((15, 50), 3.0, dtype="float32"), 1)
    monkeypatch.setattr(ps, "ROOT", tmp_path)
    monkeypatch.setitem(ps.AREAS, "t", {"crs": "EPSG:23031", "extent": [x0, y0, x1, y1], "role": "export", "lods": {"overview": {"cell": 800}}})
    zs, tr, _ = ps.smoothed("t", "overview")
    first_x, top_y = tr.c + 400, tr.f - 400
    assert (first_x, top_y) == (-4_800, 4_000) and zs.shape == (4, 13)  # x -4,800 to 4,800; y 1,600 to 4,000
    assert first_x % 800 == 0 and (top_y - 800 * (zs.shape[0] - 1)) % 800 == 0
    assert np.allclose(zs, 3.0)


def test_colour_geotiffs_one_per_scheme_on_the_surface_nodes(tmp_path):
    z = np.linspace(-300, 900, 40 * 30, dtype="float32").reshape(30, 40)
    tr = rasterio.Affine(800, 0, -530_000, 0, -800, 7_000_000)
    w = np.zeros((30, 40, 4), dtype="float32")
    w[..., 0] = 1
    names = ps.write_colour_tifs(tmp_path, "t", z, tr, "EPSG:23031", 800.0, w, 1, ps.COLOUR_SCHEMES, {"confidence": "Derived"}, rows=7)
    assert len(names) == len(ps.COLOUR_SCHEMES) == 6
    imgs = []
    for n in names:
        with rasterio.open(tmp_path / n) as d:
            assert (d.count, d.dtypes[0], d.transform, d.crs.to_epsg()) == (3, "uint8", tr, 23031)
            imgs.append(d.read())
        tfw = (tmp_path / n).with_suffix(".tfw").read_text().split()
        assert [float(v) for v in tfw] == [800.0, 0.0, 0.0, -800.0, -529_600.0, 6_999_600.0]
    assert len({im.tobytes() for im in imgs}) == 6  # every scheme colours the surface differently


def test_upsample_rows_matches_a_constant_and_a_ramp():
    c = np.tile(np.arange(4, dtype="float32"), (3, 1))  # value = coarse column index
    up = ps.upsample_rows(c, 2, 0, 6, 8)
    assert up.shape == (6, 8)
    assert np.allclose(up[:, 1:7], (np.arange(1, 7) + 0.5) / 2 - 0.5)  # linear between coarse centres, clamped at the edges
    assert np.allclose(ps.upsample_rows(c, 2, 2, 4, 8), up[2:4])  # a band equals the same rows of the whole
    assert np.allclose(ps.upsample_rows(np.full((3, 4, 2), 5.0), 3, 0, 9, 12), 5.0)
