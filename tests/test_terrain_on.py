import numpy as np
import pytest
import rasterio

import terrain_on


def test_grid_is_anchored_at_the_extent_and_rounds_part_cells_up():
    h, w, tr = terrain_on.grid_of([-150000, 5810000, 1050000, 7000000], 800.0)
    assert (h, w) == (1488, 1500) and tr.c == -150000 and tr.f == 7000000      # 1,190 km / 800 m = 1,487.5 -> 1,488


def test_cut_averages_down_and_refuses_to_sample_up(tmp_path, monkeypatch):
    src = tmp_path / "hires.tif"
    z = np.arange(16, dtype="float32").reshape(4, 4)
    with rasterio.open(src, "w", driver="GTiff", height=4, width=4, count=1, dtype="float32", crs="EPSG:25831",
                       transform=rasterio.Affine(100, 0, 0, 0, -100, 400)) as d:
        d.write(z, 1)
    monkeypatch.setattr(terrain_on, "load", lambda: {"regions": [{"id": "t", "extent": [0, 0, 400, 400], "crs": {"code": "EPSG:25831"}}]})
    monkeypatch.setattr(terrain_on, "source_path", lambda region, source: src)
    info = terrain_on.cut("t", 200.0, tmp_path / "out.tif")
    with rasterio.open(tmp_path / "out.tif") as r:
        got = r.read(1)
    assert info["shape"] == [2, 2] and np.allclose(got, [[2.5, 4.5], [10.5, 12.5]])
    with pytest.raises(ValueError):
        terrain_on.cut("t", 50.0, tmp_path / "up.tif")
