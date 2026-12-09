"""Lane C shader-cache r1 and store r1: per run the suite, the capture timers and what the job compiled (files in the kept
workspace's Library/ShaderCache that its seed did not hold), and byte identity of the yard humanoid seeded against unseeded.
Usage: python cache_report.py <lanec-cache tree> <lanec-store tree> <store root> <json out>"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} if root.is_dir() else set()


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_facts(run: Path, seed_cache: Path | None) -> dict:
    s = json.loads((run / "summary.json").read_text())
    ws = Path(s["workspace"]) / "Library" / "ShaderCache"
    have = files(ws)
    seeded = files(seed_cache) if seed_cache is not None else set()
    new = sorted(have - seeded - {"EditorEncounteredVariants"})
    shaders = Counter(n.split("/")[1] for n in new if n.count("/") >= 2)
    t = json.loads((run / "seed_11/first_in_session/capture/frames.json").read_text())
    return {
        "suite": {
            "build_success": s["build_success"],
            "passed": s["passed"],
            "editmode": {k: s["editmode"].get(k) for k in ("executed", "failed", "passed")},
            "stages": s["stages"],
            "library_seeded": s.get("library_seeded"),
            "shader_cache": s.get("shader_cache"),
        },
        "capture": {
            "wall_seconds": t["wall_seconds"],
            "warm_up": t["wall_seconds_by_part"]["warm_up"],
            "first_mask": t["first_seconds_by_part"]["canonical_mask"],
            "problems": t["problems"],
        },
        "cache_files_after_job": len(have),
        "seed_files": len(seeded),
        "compiled_in_job": len(new),
        "compiled_by_shader": dict(sorted(shaders.items())),
    }


def identity(a: Path, b: Path) -> dict:
    ca, cb = a / "capture", b / "capture"
    ia = {p.relative_to(ca).as_posix(): digest(p) for p in ca.rglob("*") if p.suffix in (".png", ".exr")}
    ib = {p.relative_to(cb).as_posix(): digest(p) for p in cb.rglob("*") if p.suffix in (".png", ".exr")}
    cols = {}
    for f in sorted((a / "telemetry").glob("*.csv")):
        ra, rb = list(csv.DictReader(open(f))), list(csv.DictReader(open(b / "telemetry" / f.name)))
        cols[f.name] = sorted({k for x, y in zip(ra, rb) for k in x if x[k] != y.get(k)})
    return {
        "images": len(ia),
        "same_names": sorted(ia) == sorted(ib),
        "byte_identical": sum(1 for k in ia if ib.get(k) == ia[k]),
        "differing": sorted(k for k in ia if ib.get(k) != ia[k])[:20],
        "telemetry_columns_differing": cols,
    }


if __name__ == "__main__":
    cache_tree, store_tree, store_root, dest = (Path(a) for a in sys.argv[1:5])
    r = cache_tree / "var/unity-v2/lanec-cache-r1"
    report: dict = {"cross_scene_r1": {}, "store_r1": {}}
    plan = {
        "A-yard-ref": None,
        "B-yard-d16": cache_tree / "var/seed-yard-ref/ShaderCache",
        "C-apt-d6": cache_tree / "var/seed-apt-ref/ShaderCache",
        "E-yard-hum-unseeded": None,
        "D-yard-hum-seeded": cache_tree / "var/seed-yard-ref/ShaderCache",
    }
    for name, seed in plan.items():
        if (r / name / "summary.json").is_file():
            report["cross_scene_r1"][name] = run_facts(r / name, seed)
    d, e = r / "D-yard-hum-seeded/seed_11/first_in_session", r / "E-yard-hum-unseeded/seed_11/first_in_session"
    if d.is_dir() and e.is_dir():
        report["cross_scene_r1"]["identity_D_seeded_vs_E_unseeded"] = identity(d, e)
    s = store_tree / "var/unity-v2/lanec-store-r1"
    s1 = s / "S1-apt-ref/summary.json"
    if s1.is_file():
        key_id = json.loads(s1.read_text())["shader_cache"].get("key_id")
        entry = store_root / key_id if key_id else None
        report["store_r1"]["S1-apt-ref"] = run_facts(s / "S1-apt-ref", None)
        if (s / "S2-apt-d4/summary.json").is_file():
            report["store_r1"]["S2-apt-d4"] = run_facts(s / "S2-apt-d4", entry / "ShaderCache" if entry else None)
        if entry and (entry / "entry.json").is_file():
            e_json = json.loads((entry / "entry.json").read_text())
            report["store_r1"]["entry"] = {k: e_json[k] for k in ("key", "key_id", "cache_sha256", "built_from", "built_at")}
            report["store_r1"]["entry"]["files"] = len(e_json["manifest"])
    dest.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1, sort_keys=True)[:12000])
