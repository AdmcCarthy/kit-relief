"""preview/colour_ramps.json is what base_tint.py gives: pure ramps with no climate blend, the climate zones beside them, and check
colours that are Relief's own."""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import base_tint as bt
import colour_ramps as cr


def test_the_file_is_in_step_with_the_stops():
    on_disk = json.loads(cr.OUT.read_text(encoding="utf-8"))
    assert on_disk == json.loads(json.dumps(cr.document(), ensure_ascii=False)), "run scripts/colour_ramps.py"


def test_no_ramp_carries_a_climate_blend():
    ramps = {r["id"]: r for r in cr.ramps()}
    # the arid ramp is the climate modification of Terracotta's land: its lowland colours must not appear
    assert ramps["terracotta_topography"]["stops"][0][1] == bt.STYLES["terracotta"]["land"][0][1] != bt.STYLES["terracotta"]["arid"][0][1]
    assert not any("arid" in r["id"] or "boreal" in r["id"] or "tundra" in r["id"] for r in ramps.values())
    assert [s[1] for s in ramps["detuned_topography"]["stops"]] == bt.land_stops("temperate", "light")


def test_the_check_colours_are_style_tint_without_arid_weights():
    for r in cr.ramps():
        if r["space"] != "oklab":
            continue
        v = np.array([c[0] for c in r["checks"]])
        z = v if r["part"] == "land" else -np.maximum(v, 1e-9)
        got = bt.style_tint(z, r["style"])  # no arid weight: the pure ramp
        assert [cr._hex(c) for c in got] == [c[1] for c in r["checks"]], r["id"]


def test_the_climate_zones_sit_beside_the_pure_ramp_with_relief_own_colours():
    ramps = {r["id"]: r for r in cr.ramps()}
    t = ramps["terracotta_topography"]["climate"]
    assert [z["zone"] for z in t] == ["arid"] and [s[1] for s in t[0]["stops"]] == [s[1] for s in bt.STYLES["terracotta"]["arid"]]
    v = np.array([c[0] for c in t[0]["checks"]])
    assert [cr._hex(c) for c in bt.style_tint(v, "terracotta", np.ones_like(v))] == [c[1] for c in t[0]["checks"]]
    d = ramps["detuned_topography"]["climate"]
    assert [z["zone"] for z in d] == ["boreal", "tundra", "arid"]
    for z in d:
        assert [s[1] for s in z["stops"]] == bt.land_stops(z["zone"], "light")
        assert [s[0] for s in z["stops"]] == [s[0] for s in ramps["detuned_topography"]["stops"]]


def test_blend_checks_are_relief_own_blend():
    doc = cr.document()
    for b in doc["blend_checks"]:
        assert 0 < sum(b["weights"].values()) < 1 and len(b["checks"]) == len(cr.CHECK_FRACTIONS)
    t = next(b for b in doc["blend_checks"] if b["ramp"] == "terracotta_topography")
    v = np.array([c[0] for c in t["checks"]])
    assert [cr._hex(c) for c in bt.style_tint(v, "terracotta", np.full_like(v, 0.5))] == [c[1] for c in t["checks"]]
