"""North-up preview maps of the Petrel export frames, each in its own ED50 CRS, warped from the grids on disk.

Drawn for the sign-off of docs/plan-petrel-frames.md (docs/img/frame_*.jpg); a preview, not an export grid.

  uv run python scripts/petrel_frame_maps.py <out dir>
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject

sys.path.insert(0, "scripts")
from petrel_surfaces import elevation_rgb  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
SRC = ["world", "atlantic", "europe_s2s", "norwegian_sea", "barents_sea", "ne_europe", "north_sea"]
REG = {r["id"]: r for r in json.load(open("regions/regions.json"))["regions"]}
try: F = ImageFont.truetype("arial.ttf", 22); FS = ImageFont.truetype("arial.ttf", 15); FB = ImageFont.truetype("arialbd.ttf", 26)
except Exception: F = FS = FB = ImageFont.load_default()

def grid(crs, ext, cell):
    x0, y0, x1, y1 = ext; w, h = int((x1 - x0) / cell), int((y1 - y0) / cell)
    tr = from_origin(x0, y1, cell, cell); z = np.full((h, w), np.nan, np.float32)
    for s in SRC:
        with rasterio.open(f"data/raw/{s}/hires.tif") as d:
            t = np.full((h, w), np.nan, np.float32)
            reproject(rasterio.band(d, 1), t, dst_transform=tr, dst_crs=crs, src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
            z = np.where(np.isfinite(t), t, z)
    return z, tr

def shade(z, cell):
    zz = np.nan_to_num(z, nan=0.0); gy, gx = np.gradient(zz * 4, cell)
    az, alt = np.radians(315), np.radians(45); slope = np.arctan(np.hypot(gx, gy)); asp = np.arctan2(-gx, gy)
    return np.clip(np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - asp), 0, 1)

def render(name, title, crs, frame, cell, boxes, notes, pad=0.05):
    x0, y0, x1, y1 = frame; px_, py_ = (x1 - x0) * pad, (y1 - y0) * pad
    ext = [x0 - px_, y0 - py_, x1 + px_, y1 + py_]
    z, tr = grid(crs, ext, cell)
    rgb = elevation_rgb(z, None).astype(np.float32)
    rgb = rgb * (0.55 + 0.45 * shade(z, cell))[..., None] / 0.86
    rgb[~np.isfinite(z)] = 200
    h, w = z.shape
    inv = ~tr
    def P(x, y):
        c, r = inv * (x, y); return (c, r)
    a, b = P(x0, y1), P(x1, y0)
    mask = np.ones((h, w), bool); mask[int(a[1]):int(b[1]), int(a[0]):int(b[0])] = False
    rgb[mask] = rgb[mask] * 0.45 + 255 * 0.55
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    g = Transformer.from_crs(4326, crs, always_xy=True)
    # borders
    for f in json.load(open("data/raw/natural_earth/ne_10m_admin_0_countries.geojson", encoding="utf-8"))["features"]:
        gm = f["geometry"]; polys = gm["coordinates"] if gm["type"] == "MultiPolygon" else [gm["coordinates"]]
        for p in polys:
            r = np.array(p[0])
            if r[:, 1].max() < 33: continue
            xs, ys = g.transform(r[:, 0], r[:, 1]); d.line([P(u, v) for u, v in zip(xs, ys)], fill=(95, 85, 75), width=1)
    # graticule every 5 degrees, labelled along the frame's south and west edges
    for lon in range(-60, 101, 5):
        la = np.linspace(30, 86 if lon % 10 == 0 else 76, 300); xs, ys = g.transform(np.full(300, lon), la)
        d.line([P(u, v) for u, v in zip(xs, ys)], fill=(255, 255, 255), width=2 if lon % 10 == 0 else 1)
    for lat in range(35, 90, 5):
        lo = np.linspace(-80, 110, 500); xs, ys = g.transform(lo, np.full(500, lat))
        d.line([P(u, v) for u, v in zip(xs, ys)], fill=(255, 255, 255), width=2 if lat % 10 == 0 else 1)
    # other frames as boxes, drawn in this CRS
    for label, bcrs, bext, col in boxes:
        t = Transformer.from_crs(bcrs, crs, always_xy=True); bx0, by0, bx1, by1 = bext; k = 120
        xs = np.r_[np.linspace(bx0, bx1, k), np.full(k, bx1), np.linspace(bx1, bx0, k), np.full(k, bx0)]
        ys = np.r_[np.full(k, by0), np.linspace(by0, by1, k), np.full(k, by1), np.linspace(by1, by0, k)]
        u, v = t.transform(xs, ys); pts = [P(p, q) for p, q in zip(u, v)]
        d.line(pts + [pts[0]], fill=col, width=3)
        inside = [p for p in pts if 0 < p[0] < w - 220 and 0 < p[1] < h - 30] or pts
        top = min(inside, key=lambda p: p[0] + p[1]); bb = d.textbbox((top[0] + 10, top[1] + 8), label, font=F); d.rectangle([bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3], fill=(255, 255, 255)); d.text((top[0] + 10, top[1] + 8), label, fill=col, font=F)
    # the frame itself
    d.rectangle([a, b], outline=(178, 40, 30), width=5)
    for (cx, cy), anc in [((x0, y1), "la"), ((x1, y1), "ra"), ((x0, y0), "ld"), ((x1, y0), "rd")]:
        q = P(cx, cy); off = (0, -8 if anc[1] == "a" else 8)
        d.text((q[0] + off[0], q[1] + off[1]), f"{cx:,.0f} E\n{cy:,.0f} N", fill=(178, 40, 30), font=FS, anchor=anc[0] + ("d" if anc[1] == "a" else "a"), align="left" if anc[0] == "l" else "right")
    # header and footer
    full = Image.new("RGB", (w, h + 160), (255, 255, 255)); full.paste(im, (0, 70)); d2 = ImageDraw.Draw(full)
    d2.text((16, 14), title, fill=(30, 30, 30), font=FB)
    y = h + 80
    for n in notes: d2.text((16, y), n, fill=(60, 60, 60), font=FS); y += 20
    full.save(OUT / f"{name}.png", optimize=True); print(name, full.size)

A = [-530000, 5150000, 1400000, 7000000]; B = [-1490000, 5060000, 2130000, 9230000]
src = "Preview only, from Relief grids on disk (Copernicus GLO-90, EMODnet 2024, NOAA NCEI ETOPO 2022), warped by averaging; not the export grid. Borders: Natural Earth 10 m."
render("frame_a_ed50_utm31", "Frame A  ·  ED50 / UTM 31N (EPSG:23031)  ·  1,930 × 1,850 km", "EPSG:23031", A, 1500,
       [("central_graben", REG["central_graben"]["crs"]["proj4"], REG["central_graben"]["extent"], (20, 20, 20)),
        ("ne_europe (old Petrel source)", REG["ne_europe"]["crs"]["proj4"], REG["ne_europe"]["extent"], (40, 90, 170))],
       ["Red box: the export frame, axis-aligned in ED50 / UTM 31N; grid north = true north on 3 E. White lines: 5° graticule.",
        "Grid convergence −11° (Irish margin) to +11° (Baltic). Scale error at most 1.1 %.", src])
render("frame_b_ed50_utm33", "Frame B  ·  ED50 / UTM 33N (EPSG:23033)  ·  3,620 × 4,170 km", "EPSG:23033", B, 3000,
       [("Frame A", "EPSG:23031", A, (20, 20, 20)),
        ("barents_sea (Relief frame)", REG["barents_sea"]["crs"]["proj4"], REG["barents_sea"]["extent"], (40, 90, 170))],
       ["Red box: the export frame, axis-aligned in ED50 / UTM 33N; grid north = true north on 15 E. White lines: 5° graticule.",
        "Grid convergence −21° (Ireland) to +49° (Novaya Zemlya). Scale error to 5 % at the Irish margin, under 1 % in the North Sea. Frame A (black) lies wholly inside.", src])
