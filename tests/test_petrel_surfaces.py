import sys
from pathlib import Path

import numpy as np
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from petrel_surfaces import NODATA_IRAP, petrel_transformer, sea_land_split, surface_stem, to_petrel, write_irap  # noqa: E402


def test_surface_name_is_age_prefixed_and_admc_suffixed():
    name = surface_stem("ne_europe", "bathymetry", "regional", 2000.0)
    assert name == "000_NE_Europe_bathymetry_regional_2000m_ED50_UTM31N_ADMC"
    assert "zdown" not in name and "-" not in name


def test_irap_layout(tmp_path):
    z = np.array([[1.0, 2.0, 3.0], [4.0, np.nan, 6.0]], dtype="float32")
    tr = rasterio.Affine(100, 0, 1000, 0, -100, 2000)
    out = tmp_path / "s.irap"
    write_irap(out, z, tr)
    lines = out.read_text().splitlines()
    assert lines[0].split()[:2] == ["-996", "2"]
    assert lines[2].split()[0] == "3"
    values = [float(v) for v in " ".join(lines[4:]).split()]
    # rows are written south to north, so the first values are the southern row
    assert values[:3] == [4.0, NODATA_IRAP, 6.0]
    assert values[3:6] == [1.0, 2.0, 3.0]


def test_sea_land_split_covers_surface():
    z = np.array([-10.0, 0.0, 25.0, np.nan], dtype="float32")
    sea, land = sea_land_split(z)
    assert sea[0] == -10.0 and np.isnan(sea[1:]).all()
    assert land[1] == 0.0 and land[2] == 25.0 and np.isnan(land[0]) and np.isnan(land[3])


def test_petrel_grid_matches_ed50_transform():
    # easting ramp on the EPSG:25831 grid: each value is the easting of its own node
    cell, w, h = 500.0, 60, 60
    tr = rasterio.Affine(cell, 0, 480000.0, 0, -cell, 6520000.0)
    xs = tr.c + (np.arange(w) + 0.5) * cell
    z = np.tile(xs, (h, 1)).astype("float64")
    out, tr2 = to_petrel(z, tr)
    t = petrel_transformer()
    ys = tr2.f - (np.arange(out.shape[0]) + 0.5) * cell
    xs2 = tr2.c + (np.arange(out.shape[1]) + 0.5) * cell
    X, Y = np.meshgrid(xs2, ys)
    E, _ = t.transform(X, Y)
    ok = np.isfinite(out)
    assert ok.sum() > 0
    assert np.allclose(out[ok], E[ok], atol=1.0)
    # the ED50 shift at this location is about -90 m easting, so the grid must not be a plain copy
    assert np.nanmean(np.abs(out - xs2[None, :])) > 50
