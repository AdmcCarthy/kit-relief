"""Package the built regions as GitHub Release assets, so the git repository holds code and small files only.

Tiles, textures and vector layers are generated, already compressed and re-made whenever the sources improve; committing
them would add a full copy to history on every rebuild. Instead each region becomes one tarball plus a manifest.json
(sha256, sizes, sources, attribution) attached to a release tagged data-YYYY-MM-DD. The Pages workflow and anyone who
wants the tiles call scripts/fetch_data.py, which verifies and unpacks the latest data release into data/out/.

  python scripts/publish_data.py build [region ...]            # data/out/<region>/ -> dist/relief-data-<region>.tar.gz + manifest.json
  python scripts/publish_data.py release --tag data-2026-11-08 # gh release create with everything in dist/ (needs the gh CLI)

Vestland stays in git (small, and the tests use it), so it is not packaged by default.

A second, separate series carries the merged grids behind those layers (the slow fetch and merge stage), tagged grids-YYYY-MM-DD:

  python scripts/publish_data.py grids-build [region ...]          # data/raw/<region>/hires.* -> dist/grids/relief-grids-<region>.tar.gz
                                                                   # (and the fine windows -> relief-windows.tar.gz, listed under "windows")
  python scripts/publish_data.py grids-release --tag grids-2026-11-10

A third series carries the Petrel exports of the export frames (regions with "role": "export"), tagged petrel-YYYY-MM-DD:
one asset per frame and level (Irap binary, elevation and colour GeoTIFFs, previews, with the frame's colour bars and
legends in each) and the frame's merged grid, so no asset nears GitHub's 2 GiB limit (docs/petrel-surfaces.md).

  python scripts/publish_data.py petrel-build [frame ...]          # data/out/<frame>/petrel + data/raw/<frame>/hires.* -> dist/petrel/
  python scripts/publish_data.py petrel-release --tag petrel-2026-12-02 --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tarfile
from datetime import date
from pathlib import Path

from contract import CONTRACT

ROOT = Path(__file__).resolve().parents[1]
IN_GIT = {"vestland"}  # regions whose outputs are committed
KOPPEN = "Beck et al. (2023) Köppen-Geiger climate classification 1991–2020, CC BY 4.0 (climate-zone textures)"
LICENCE_NOTE = ("Derived from open data under the licences listed per region (CC BY 4.0, Open Government Licence v3, "
                "Copernicus, public domain). Keep the attribution with any use. Not for navigation.")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def regions_to_pack(out_root: Path, wanted: list[str] | None) -> list[str]:
    found = sorted(p.name for p in out_root.iterdir() if p.is_dir() and (p / "demo" / "meta.json").exists())
    ids = wanted or [r for r in found if r not in IN_GIT]
    missing = [r for r in ids if r not in found]
    if missing:
        raise SystemExit(f"no built data in {out_root} for: {', '.join(missing)}")
    return ids


def pack_region(out_root: Path, rid: str, dist: Path) -> dict:
    """data/out/<rid>/ -> dist/relief-data-<rid>.tar.gz (members are '<rid>/...'); returns the manifest entry."""
    archive = dist / f"relief-data-{rid}.tar.gz"
    files = sorted(p for p in (out_root / rid).rglob("*") if p.is_file() and not p.name.startswith("."))
    with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
        for p in files:
            tar.add(p, arcname=f"{rid}/{p.relative_to(out_root / rid).as_posix()}", recursive=False)
    meta = json.loads((out_root / rid / "demo" / "meta.json").read_text(encoding="utf-8"))
    tiles = out_root / rid / "tiles" / "tiles.json"
    td = json.loads(tiles.read_text(encoding="utf-8")) if tiles.exists() else None
    return {
        "file": archive.name, "sha256": sha256(archive), "bytes": archive.stat().st_size, "files": len(files),
        "unpacked_bytes": sum(p.stat().st_size for p in files),
        "finest_cell_m": td["levels"][-1]["cell"] if td else meta["cell"], "tiles": bool(td),
        "built": (td or meta).get("built"), "sources": [s["id"] for s in meta.get("data", {}).get("sources", [])],
        "attribution": meta.get("data", {}).get("attribution", []),
    }


def build(out_root: Path, dist: Path, wanted: list[str] | None = None, tag: str | None = None) -> dict:
    dist.mkdir(parents=True, exist_ok=True)
    for old in dist.glob("relief-data-*.tar.gz"):
        old.unlink()
    manifest = {"schema": 1, "contract": CONTRACT, "tag": tag, "created": date.today().isoformat(), "licence": LICENCE_NOTE, "regions": {}}
    for rid in regions_to_pack(out_root, wanted):
        manifest["regions"][rid] = pack_region(out_root, rid, dist)
        e = manifest["regions"][rid]
        print(f"  {rid:14s} {e['bytes'] / 1e6:7.1f} MB packed ({e['unpacked_bytes'] / 1e6:.0f} MB, {e['files']} files, finest {e['finest_cell_m']:.0f} m)")
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


def release_notes(manifest: dict) -> str:
    lines = [f"Processed elevation layers for the Relief regions, built {manifest['created']}.", "",
             "Fetch and verify with `uv run python scripts/fetch_data.py`; rebuild from the sources with `scripts/build_hires.py`.", "",
             "| Region | Packed | Finest cell | Tiles |", "|---|---|---|---|"]
    for rid, e in manifest["regions"].items():
        lines.append(f"| {rid} | {e['bytes'] / 1e6:.0f} MB | {e['finest_cell_m']:.0f} m | {'yes' if e['tiles'] else 'no'} |")
    attrib = sorted({a for e in manifest["regions"].values() for a in e["attribution"]} | {KOPPEN})
    lines += ["", "**Attribution**", ""] + [f"- {a}" for a in attrib] + ["", manifest["licence"]]
    return "\n".join(lines)


def release(dist: Path, tag: str, repo: str | None, dry_run: bool) -> None:
    manifest = json.loads((dist / "manifest.json").read_text(encoding="utf-8"))
    manifest["tag"] = tag
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    notes = dist / "release-notes.md"
    notes.write_text(release_notes(manifest), encoding="utf-8")
    assets = sorted(dist.glob("relief-data-*.tar.gz")) + [dist / "manifest.json"]
    cmd = ["gh", "release", "create", tag, *map(str, assets), "--title", f"Relief data {manifest['created']}", "--notes-file", str(notes)]
    if repo:
        cmd += ["--repo", repo]
    print(" ".join(cmd[:4]), f"... ({len(assets)} assets)")
    if not dry_run:
        subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- merged grids (a second release series, grids-YYYY-MM-DD)
# The slow stage is fetching and merging the sources into data/raw/<region>/hires.tif. The grids are packed per region so a
# new machine can skip that stage: scripts/fetch_data.py --grids restores them into data/raw/.
GRID_FILES = ("hires.tif", "hires.json", "hires_sources.png", "merged.tif", "merged.json")  # merged.* feeds render_region.py


def grid_regions(raw_root: Path, wanted: list[str] | None) -> list[str]:
    found = sorted(p.name for p in raw_root.iterdir() if p.is_dir() and (p / "hires.tif").exists() and (p / "hires.json").exists())
    ids = wanted or found
    missing = [r for r in ids if r not in found]
    if missing:
        raise SystemExit(f"no merged grid (hires.tif and hires.json) in {raw_root} for: {', '.join(missing)}")
    return ids


def refuse_restricted(rid: str, meta: dict, plan: dict) -> None:
    """A grid is a derived copy of its sources: refuse one built from a source that is not redistributable."""
    used = [*meta.get("land_sources", []), *meta.get("sea_sources", [])]
    bad = [s for s in used if plan["sources"].get(s, {}).get("redistributable") is False]
    if bad:
        raise SystemExit(f"{rid}: grid includes sources that are not redistributable ({', '.join(bad)}); rebuild without them")


def pack_grid(raw_root: Path, rid: str, dist: Path, plan: dict) -> dict:
    """data/raw/<rid>/{hires.tif, ...} -> dist/relief-grids-<rid>.tar.gz (members '<rid>/<file>'); returns the manifest entry."""
    meta = json.loads((raw_root / rid / "hires.json").read_text(encoding="utf-8"))
    refuse_restricted(rid, meta, plan)
    files = [raw_root / rid / n for n in GRID_FILES if (raw_root / rid / n).exists()]
    archive = dist / f"relief-grids-{rid}.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
        for p in files:
            tar.add(p, arcname=f"{rid}/{p.name}", recursive=False)
    return {
        "file": archive.name, "sha256": sha256(archive), "bytes": archive.stat().st_size, "files": len(files),
        "unpacked_bytes": sum(p.stat().st_size for p in files), "cell_m": meta["cell_m"], "size": meta["size"], "built": meta.get("built"),
        "land_sources": meta.get("land_sources", []), "sea_sources": meta.get("sea_sources", []), "attribution": meta.get("attribution", []),
    }


def build_grids(raw_root: Path, dist: Path, plan: dict, wanted: list[str] | None = None) -> dict:
    dist.mkdir(parents=True, exist_ok=True)
    for old in dist.glob("relief-grids-*.tar.gz"):
        old.unlink()
    manifest = {"schema": 1, "contract": CONTRACT, "kind": "grids", "tag": None, "created": date.today().isoformat(), "licence": LICENCE_NOTE, "regions": {}}
    for rid in grid_regions(raw_root, wanted):
        e = manifest["regions"][rid] = pack_grid(raw_root, rid, dist, plan)
        print(f"  {rid:14s} {e['bytes'] / 1e6:7.1f} MB packed ({e['unpacked_bytes'] / 1e6:.0f} MB, {e['files']} files, {e['cell_m']:.0f} m cell)")
    win = pack_windows(raw_root, dist)
    if win:
        manifest["windows"] = win
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


def pack_windows(raw_root: Path, dist: Path) -> dict | None:
    """The fine windows of regions/windows.json (scripts/window.py) -> dist/relief-windows.tar.gz, members '<frame>/windows/<name>.tif|json'
    plus 'windows.json'; None when none is built. Returns the manifest entry (listed under "windows", not under "regions")."""
    wins = json.loads((ROOT / "regions" / "windows.json").read_text(encoding="utf-8"))["windows"]
    built = [w for w in wins if (raw_root / w["frame"] / "windows" / f"{w['name']}.tif").exists()]
    archive = dist / "relief-windows.tar.gz"
    archive.unlink(missing_ok=True)
    if not built:
        return None
    attrib, cells = set(), set()
    with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
        for w in built:
            base = raw_root / w["frame"] / "windows" / w["name"]
            prov = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
            attrib.add(prov["attribution"])
            cells.add(prov["cell_m"])
            for ext in (".tif", ".json"):
                tar.add(base.with_suffix(ext), arcname=f"{w['frame']}/windows/{base.name}{ext}", recursive=False)
        tar.add(ROOT / "regions" / "windows.json", arcname="windows.json", recursive=False)
    e = {"file": archive.name, "sha256": sha256(archive), "bytes": archive.stat().st_size, "names": [w["name"] for w in built],
         "cell_m": min(cells), "attribution": sorted(attrib)}
    print(f"  windows        {e['bytes'] / 1e6:7.1f} MB packed ({len(built)} windows, {e['cell_m']:g} m cell)")
    return e


def grid_notes(manifest: dict) -> str:
    lines = [f"Merged elevation grids for the Relief regions, built {manifest['created']}: the output of the slow fetch and merge stage.", "",
             "Restore them with `uv run python scripts/fetch_data.py --grids`, then render and tile without refetching the sources. "
             "They are the products of `scripts/build_hires.py`; the cached source pieces are not included.", "",
             "| Region | Packed | Cell | Grid |", "|---|---|---|---|"]
    for rid, e in manifest["regions"].items():
        lines.append(f"| {rid} | {e['bytes'] / 1e6:.0f} MB | {e['cell_m']:.0f} m | {e['size'][0]} x {e['size'][1]} |")
    attrib = sorted({a for e in manifest["regions"].values() for a in e["attribution"]})
    win = manifest.get("windows")
    if win:
        lines += ["", f"**Fine windows.** `{win['file']}` ({win['bytes'] / 1e6:.0f} MB): {', '.join(win['names'])} at {win['cell_m']:g} m, as GeoTIFFs with "
                  "provenance JSON. Restore them with `uv run python scripts/fetch_data.py --windows`."]
        attrib = sorted(set(attrib) | set(win["attribution"]))
    return "\n".join(lines + ["", "**Attribution**", ""] + [f"- {a}" for a in attrib] + ["", manifest["licence"]])


def release_grids(dist: Path, tag: str, repo: str | None, dry_run: bool) -> None:
    manifest = json.loads((dist / "manifest.json").read_text(encoding="utf-8"))
    manifest["tag"] = tag
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    notes = dist / "release-notes.md"
    notes.write_text(grid_notes(manifest), encoding="utf-8")
    assets = sorted(dist.glob("relief-grids-*.tar.gz")) + sorted(dist.glob("relief-windows.tar.gz")) + [dist / "manifest.json"]
    cmd = ["gh", "release", "create", tag, *map(str, assets), "--title", f"Relief merged grids {manifest['created']}", "--notes-file", str(notes)]
    if repo:
        cmd += ["--repo", repo]
    print(" ".join(cmd[:4]), f"... ({len(assets)} assets)")
    if not dry_run:
        subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- Petrel exports (a third series, petrel-YYYY-MM-DD)
ASSET_LIMIT = 2 * 1024**3  # GitHub refuses release assets of 2 GiB or more


def export_frames(wanted: list[str] | None) -> dict[str, dict]:
    regions = {r["id"]: r for r in json.loads((ROOT / "regions" / "regions.json").read_text(encoding="utf-8"))["regions"]}
    ids = wanted or [rid for rid, r in regions.items() if r.get("role") == "export"]
    bad = [rid for rid in ids if regions.get(rid, {}).get("role") != "export"]
    if bad:
        raise SystemExit(f"not an export frame: {', '.join(bad)}")
    return {rid: regions[rid] for rid in ids}


def pack_files(archive: Path, members: list[tuple[Path, str]]) -> dict:
    with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
        for p, name in members:
            tar.add(p, arcname=name, recursive=False)
    size = archive.stat().st_size
    if size >= ASSET_LIMIT:
        raise SystemExit(f"{archive.name} is {size / 1e9:.2f} GB, over GitHub's 2 GiB asset limit: split it")
    return {"file": archive.name, "sha256": sha256(archive), "bytes": size, "files": len(members),
            "unpacked_bytes": sum(p.stat().st_size for p, _ in members)}


def pack_petrel(out_root: Path, raw_root: Path, rid: str, region: dict, dist: Path, plan: dict, merged: bool) -> dict:
    """One archive per level (members '<rid>/petrel/<file>', the frame's shared colour bars and legends in each) and,
    with `merged`, the merged grid (members '<rid>/<file>', as a grids release has them)."""
    src = out_root / rid / "petrel"
    runs = src / "runs.json"
    if not runs.exists():
        raise SystemExit(f"{rid}: no Petrel exports in {src}; run scripts/petrel_surfaces.py {rid} first")
    files = sorted(p for p in src.iterdir() if p.is_file() and not p.name.startswith("."))
    shared = [p for p in files if not p.name.startswith(f"{rid}_")]
    entry = {"crs": region["crs"]["code"], "extent": region["extent"], "built": json.loads(runs.read_text(encoding="utf-8"))["built"], "levels": {}}
    for lod, spec in region["lods"].items():
        own = [p for p in files if p.name.startswith(f"{rid}_{lod}_")]
        if not own:
            continue
        e = pack_files(dist / f"relief-petrel-{rid}-{spec['cell']}m.tar.gz", [(p, f"{rid}/petrel/{p.name}") for p in own + shared])
        entry["levels"][lod] = {**e, "cell_m": spec["cell"]}
        print(f"  {e['file']:48s} {e['bytes'] / 1e6:7.1f} MB packed ({e['unpacked_bytes'] / 1e6:.0f} MB, {e['files']} files)")
    if merged:
        meta = json.loads((raw_root / rid / "hires.json").read_text(encoding="utf-8"))
        refuse_restricted(rid, meta, plan)
        grid = [raw_root / rid / n for n in GRID_FILES if (raw_root / rid / n).exists()]
        e = pack_files(dist / f"relief-petrel-{rid}-merged.tar.gz", [(p, f"{rid}/{p.name}") for p in grid])
        entry["merged"] = {**e, "cell_m": meta["cell_m"], "size": meta["size"], "attribution": meta.get("attribution", [])}
        print(f"  {e['file']:48s} {e['bytes'] / 1e6:7.1f} MB packed ({e['unpacked_bytes'] / 1e6:.0f} MB, {e['files']} files)")
    attribution = src / "ATTRIBUTION.txt"
    entry["attribution"] = attribution.read_text(encoding="utf-8").splitlines() if attribution.exists() else []
    return entry


def build_petrel(out_root: Path, raw_root: Path, dist: Path, plan: dict, wanted: list[str] | None = None, merged: bool = True) -> dict:
    dist.mkdir(parents=True, exist_ok=True)
    for old in dist.glob("relief-petrel-*.tar.gz"):
        old.unlink()
    manifest = {"schema": 1, "contract": CONTRACT, "kind": "petrel", "tag": None, "created": date.today().isoformat(), "licence": LICENCE_NOTE, "frames": {}}
    for rid, region in export_frames(wanted).items():
        manifest["frames"][rid] = pack_petrel(out_root, raw_root, rid, region, dist, plan, merged)
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest


def petrel_notes(manifest: dict) -> str:
    lines = [f"Petrel exports of the Relief export frames, built {manifest['created']}: north-up grids in ED50, nodes on whole multiples "
             "of the cell, as Irap RMS binary (`.gri`, Z positive down), elevation GeoTIFFs and a colour GeoTIFF per colour scheme "
             "with world files. See docs/petrel-surfaces.md and docs/plan-petrel-frames.md.", "",
             "| Asset | Frame | CRS | Cell | Packed |", "|---|---|---|---|---|"]
    attrib: set[str] = set()
    for rid, f in manifest["frames"].items():
        for e in f["levels"].values():
            lines.append(f"| `{e['file']}` | {rid} | {f['crs']} | {e['cell_m']:g} m | {e['bytes'] / 1e6:.0f} MB |")
        if "merged" in f:
            e = f["merged"]
            lines.append(f"| `{e['file']}` | {rid} (merged grid) | {f['crs']} | {e['cell_m']:g} m | {e['bytes'] / 1e6:.0f} MB |")
            attrib |= set(e["attribution"])
        attrib |= set(f["attribution"])
    named = {"Copernicus DEM GLO-90: " + a if a.startswith("© DLR") else a for a in attrib}  # as petrel_surfaces.attribution_for names it
    once = {a.rstrip("."): a for a in sorted(named)}  # the same line with and without a closing full stop is one line
    return "\n".join(lines + ["", "**Attribution**", ""] + [f"- {a}" for a in sorted(once.values())] + ["", manifest["licence"]])


def release_petrel(dist: Path, tag: str, repo: str | None, dry_run: bool) -> list[Path]:
    manifest = json.loads((dist / "manifest.json").read_text(encoding="utf-8"))
    manifest["tag"] = tag
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    notes = dist / "release-notes.md"
    notes.write_text(petrel_notes(manifest), encoding="utf-8")
    assets = sorted(dist.glob("relief-petrel-*.tar.gz")) + [dist / "manifest.json"]
    # --latest=false: the grids release stays the repository's Latest; fetch_data.py picks releases by tag prefix anyway
    cmd = ["gh", "release", "create", tag, *map(str, assets), "--title", f"Relief Petrel exports {manifest['created']}",
           "--notes-file", str(notes), "--latest=false"]
    if repo:
        cmd += ["--repo", repo]
    print(" ".join(cmd[:4]), f"... ({len(assets)} assets, {sum(a.stat().st_size for a in assets) / 1e9:.2f} GB)")
    for a in assets:
        print(f"  {a.name:48s} {a.stat().st_size / 1e6:8.1f} MB")
    if not dry_run:
        subprocess.run(cmd, check=True)
    return assets


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    gb = sub.add_parser("grids-build")
    gb.add_argument("regions", nargs="*")
    gb.add_argument("--raw", default=str(ROOT / "data" / "raw"))
    gb.add_argument("--dist", default=str(ROOT / "dist" / "grids"))
    gr = sub.add_parser("grids-release")
    gr.add_argument("--tag", default=f"grids-{date.today().isoformat()}")
    gr.add_argument("--dist", default=str(ROOT / "dist" / "grids"))
    gr.add_argument("--repo")
    gr.add_argument("--dry-run", action="store_true")
    b = sub.add_parser("build")
    b.add_argument("regions", nargs="*")
    b.add_argument("--out", default=str(ROOT / "data" / "out"))
    b.add_argument("--dist", default=str(ROOT / "dist"))
    r = sub.add_parser("release")
    r.add_argument("--tag", default=f"data-{date.today().isoformat()}")
    r.add_argument("--dist", default=str(ROOT / "dist"))
    r.add_argument("--repo")
    r.add_argument("--dry-run", action="store_true")
    pb = sub.add_parser("petrel-build")
    pb.add_argument("frames", nargs="*")
    pb.add_argument("--out", default=str(ROOT / "data" / "out"))
    pb.add_argument("--raw", default=str(ROOT / "data" / "raw"))
    pb.add_argument("--dist", default=str(ROOT / "dist" / "petrel"))
    pb.add_argument("--no-merged", action="store_true", help="leave the merged grids out")
    pr = sub.add_parser("petrel-release")
    pr.add_argument("--tag", default=f"petrel-{date.today().isoformat()}")
    pr.add_argument("--dist", default=str(ROOT / "dist" / "petrel"))
    pr.add_argument("--repo")
    pr.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "petrel-build":
        build_petrel(Path(a.out), Path(a.raw), Path(a.dist), json.loads((ROOT / "regions" / "sources.json").read_text(encoding="utf-8")), a.frames or None, not a.no_merged)
    elif a.cmd == "petrel-release":
        release_petrel(Path(a.dist), a.tag, a.repo, a.dry_run)
    elif a.cmd == "build":
        build(Path(a.out), Path(a.dist), a.regions or None)
    elif a.cmd == "grids-build":
        build_grids(Path(a.raw), Path(a.dist), json.loads((ROOT / "regions" / "sources.json").read_text(encoding="utf-8")), a.regions or None)
    elif a.cmd == "grids-release":
        release_grids(Path(a.dist), a.tag, a.repo, a.dry_run)
    else:
        release(Path(a.dist), a.tag, a.repo, a.dry_run)
