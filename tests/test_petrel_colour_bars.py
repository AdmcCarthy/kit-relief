import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from base_tint import STYLES  # noqa: E402
from petrel_colour_bars import ALUT_ENTRIES, alut_rows, bar_range  # noqa: E402


def _runs(rows):
    return [rows[0]] + [b for a, b in zip(rows, rows[1:]) if a != b]


def test_stepped_alut_has_one_run_per_class():
    rows = alut_rows("terracotta", "topography")
    assert len(rows) == ALUT_ENTRIES
    assert len(_runs(rows)) == len(STYLES["terracotta"]["land"])


def test_flat_land_colour_covers_the_whole_bar_to_2000m():
    assert bar_range("seabed", "topography") == (0.0, 2000.0)
    assert len(set(alut_rows("seabed", "topography"))) == 1
