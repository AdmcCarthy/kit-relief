"""The colour ramps of Relief as data, for kit-colour, which turns them into colour bars and colour tables (Petrel .alut).

A ramp here is one bar of stops (metres, colour) with no climate modification: the five styles by height (`base_tint.STYLES`)
give their land ramp and their sea ramp; Detuned gives the temperate land ramp (`land_stops("temperate", "light")`, the land
of `colourbar_elevation`) and the two sea ramps of `depth_ramp.py` (shelf to 1,300 m and ocean to 7,000 m). Light theme only.

The climate alterations are carried beside the pure ramp, never inside it: a land ramp's `climate` lists the ramp of each
other climate zone on the same breaks (Terracotta's arid ramp, which `style_tint` cross-blends by the arid weight; Detuned's
boreal, tundra and arid ramps, which `linear_land` blends with the temperate ramp by the zone weights). Relief blends by
mixing the colours the ramps give, in sRGB, weighted by zone; `blend_checks` are colours its own functions give for a few
mixed weights, so that kit-colour can test that it blends the same way.

kit-colour reads this file (a file hand-off: Relief imports nothing from kit-colour, and kit-colour no Python from Relief).

Each ramp says how Relief runs a value along it (`space`): `oklab` between the stops (the styles, `style_ramp`) or `srgb`
(Detuned, `linear_ramp`), and whether Relief draws it in steps (`stepped`: the class of the lower stop, Terracotta). A consumer
may draw either way; the file says which is Relief's own. `checks` holds colours that Relief's own functions give at a few
values, so that a consumer can test that it runs the ramps the same way without importing this repo.

    uv run python scripts/colour_ramps.py          # writes preview/colour_ramps.json
    uv run python scripts/colour_ramps.py --check  # exit 1 when the file is not what the stops give

tests/test_colour_ramps.py keeps the file in step with base_tint.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from base_tint import (
    DETUNED_OCEAN,
    DETUNED_SEA,
    LB,
    LMAX,
    OCEAN_MAX,
    OCEAN_SB,
    SB,
    SMAX,
    STYLES,
    ZONES,
    land_stops,
    linear_land,
    linear_ramp,
    style_ramp,
    style_tint,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "preview" / "colour_ramps.json"
CHECK_FRACTIONS = (0.0, 0.13, 0.37, 0.5, 0.71, 0.94, 1.0)  # where along each ramp the check colours are taken


def _hex(c) -> str:
    return "#" + "".join(f"{round(float(v)):02x}" for v in c)


def _relief_colour(ramp: dict, v: np.ndarray) -> np.ndarray:
    """Relief's own colour of `v` (metres) on a ramp: style_ramp for the styles, linear_ramp for Detuned."""
    if ramp["space"] == "oklab":
        return style_ramp(v, ramp["stops"], ramp["stepped"])
    xs = [s[0] for s in ramp["stops"]]
    top = xs[-1]
    return linear_ramp(v / top, xs[:-1], [s[1] for s in ramp["stops"]], top)


def ramps() -> list[dict]:
    out = []
    for key, st in STYLES.items():
        for part, what, unit in (("land", "topography", "m above sea level"), ("sea", "bathymetry", "m below sea level (water depth)")):
            out.append({"id": f"{key}_{what}", "style": key, "name": f"{st['name']}, {what}", "part": part, "unit": unit,
                        "space": "oklab", "stepped": bool(st["stepped"]), "stops": [[float(m), c] for m, c in st[part]],
                        "source": f"base_tint.STYLES[{key!r}][{part!r}]"})
    out.append({"id": "detuned_topography", "style": "detuned", "name": "Detuned, topography (temperate ramp)", "part": "land", "unit": "m above sea level",
                "space": "srgb", "stepped": False, "stops": [[float(m), c] for m, c in zip([*LB, LMAX][: len(land_stops("temperate", "light"))], land_stops("temperate", "light"), strict=True)],
                "source": "base_tint.land_stops('temperate', 'light') at LB (the land of colourbar_elevation; no blend by climate zone)"})
    out.append({"id": "detuned_bathymetry_shelf", "style": "detuned", "name": "Detuned, bathymetry, shelf scale", "part": "sea", "unit": "m below sea level (water depth)",
                "space": "srgb", "stepped": False, "stops": [[float(m), c] for m, c in zip([*SB, SMAX], DETUNED_SEA["light"], strict=True)],
                "source": "base_tint.DETUNED_SEA['light'] at SB and SMAX (depth_ramp.py SHELF_LIGHT)"})
    out.append({"id": "detuned_bathymetry_ocean", "style": "detuned", "name": "Detuned, bathymetry, ocean scale", "part": "sea", "unit": "m below sea level (water depth)",
                "space": "srgb", "stepped": False, "stops": [[float(m), c] for m, c in zip(OCEAN_SB, DETUNED_OCEAN["light"], strict=True)],
                "source": "base_tint.DETUNED_OCEAN['light'] at OCEAN_SB (OCEAN_MAX " + f"{OCEAN_MAX})"})
    for r in out:
        r["checks"] = _checks(r)
    # the climate alterations: the other zones' land ramps on the same breaks, with Relief's own colours as checks
    t = next(r for r in out if r["id"] == "terracotta_topography")
    t["climate"] = [{"zone": "arid", "stops": [[float(m), c] for m, c in STYLES["terracotta"]["arid"]], "source": "base_tint.STYLES['terracotta']['arid']"}]
    v = _check_values(t)
    t["climate"][0]["checks"] = [[float(x), _hex(c)] for x, c in zip(v, style_tint(v, "terracotta", np.ones_like(v)), strict=True)]
    d = next(r for r in out if r["id"] == "detuned_topography")
    d["climate"] = []
    for zone in ZONES[1:]:
        z = {"zone": zone, "stops": [[s[0], c] for s, c in zip(d["stops"], land_stops(zone, "light"), strict=True)], "source": f"base_tint.land_stops({zone!r}, 'light') at LB"}
        z["checks"] = _checks({**d, "stops": z["stops"]})
        d["climate"].append(z)
    return out


def _check_values(r: dict) -> np.ndarray:
    lo, hi = r["stops"][0][0], r["stops"][-1][0]
    return np.array([lo + f * (hi - lo) for f in CHECK_FRACTIONS])


def _checks(r: dict) -> list:
    v = _check_values(r)
    return [[float(x), _hex(c)] for x, c in zip(v, _relief_colour(r, v), strict=True)]


BLEND_WEIGHTS = {"terracotta_topography": {"arid": 0.5}, "detuned_topography": {"boreal": 0.3, "tundra": 0.1, "arid": 0.2}}


def blend_checks(rs: list[dict]) -> list[dict]:
    """Colours Relief's own blend gives for a few mixed weights: the pure ramp takes what the other zones leave (1 - their sum)."""
    out = []
    for rid, w in BLEND_WEIGHTS.items():
        r = next(x for x in rs if x["id"] == rid)
        v = _check_values(r)
        if r["style"] == "detuned":
            weights = np.zeros(v.shape + (len(ZONES),), dtype=np.float32)
            weights[..., 0] = 1 - sum(w.values())
            for zone, x in w.items():
                weights[..., ZONES.index(zone)] = x
            got = linear_land(v.astype(np.float32), weights, "light")
        else:
            got = style_tint(v, r["style"], np.full_like(v, w["arid"]))
        out.append({"ramp": rid, "weights": w, "checks": [[float(x), _hex(c)] for x, c in zip(v, got, strict=True)]})
    return out


def document() -> dict:
    return {
        "schema": 1,
        "about": "Relief's colour ramps with no climate modification, light theme: stops in metres (land: height above sea level; sea: water depth, positive). "
                 "space says how Relief interpolates (oklab or srgb); stepped says whether Relief draws the ramp in classes (the class of the lower stop). "
                 "checks are colours Relief's own functions give at those values. A land ramp's climate lists the other climate zones' ramps on the same breaks; "
                 "Relief blends zones by mixing the colours the ramps give, in sRGB, by zone weight (blend_checks). "
                 "Written by scripts/colour_ramps.py from scripts/base_tint.py; do not edit by hand. Read by kit-colour.",
        "blend": "colour = sum over zones of weight x the zone ramp's colour, in sRGB 0 to 255; the pure ramp's weight is 1 minus the others' (base_tint.style_tint, linear_land)",
        "ramps": (rs := ramps()),
        "blend_checks": blend_checks(rs),
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true", help="exit 1 when the file is not what the stops give; write nothing")
    a = p.parse_args()
    text = json.dumps(document(), indent=1, ensure_ascii=False) + "\n"
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else None
    if a.check:
        print("colour_ramps.json: " + ("in step" if old == text else "out of step: run scripts/colour_ramps.py"))
        return 0 if old == text else 1
    if old == text:
        print("colour_ramps.json: unchanged")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"colour_ramps.json: written, {len(document()['ramps'])} ramps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
