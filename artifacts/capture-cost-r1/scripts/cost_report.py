"""Lane C capture-cost r1: capture wall before (6915abe) and after (241aad2) skipping the linear re-upload for beauty-only
shots, and the beauty_a PNGs' identity, with each launch pair's telemetry as the control for the Jackal's launch-to-launch
state (identical telemetry means an identical scene, so a frame difference could only be the code). Usage:
python cost_report.py <before tree> <after tree> <r1 out dir> <json out>"""

from __future__ import annotations

import hashlib
import json
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = "var/unity-v2/lanec-cost-r1"


def captures(run: Path) -> dict[str, Path]:
    """seed -> its episode dir (first_in_session); a full-assembly run has one, keyed 'nominal'."""
    if (run / "first_in_session").is_dir():
        return {"nominal": run / "first_in_session"}
    return {p.name: p / "first_in_session" for p in sorted(run.glob("seed_*")) if (p / "first_in_session").is_dir()}


def wall(episode: Path) -> float:
    return float(json.loads((episode / "capture" / "frames.json").read_text())["wall_seconds"])


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def telemetry_identical(a: Path, b: Path) -> bool:
    fa = sorted((a / "telemetry").glob("*.csv"))
    fb = sorted((b / "telemetry").glob("*.csv"))
    return [f.name for f in fa] == [f.name for f in fb] and all(digest(x) == digest(y) for x, y in zip(fa, fb))


def compare_kind(a: Path, b: Path, kind: str) -> dict:
    fa = json.loads((a / "capture" / "frames.json").read_text())["samples"]
    files = [s["file"] for s in fa if s["kind"] == kind]
    same_bytes = same_levels = 0
    max_diff = 0
    differing_px: list[float] = []
    for f in files:
        x, y = a / "capture" / f, b / "capture" / f
        if digest(x) == digest(y):
            same_bytes += 1
            same_levels += 1
            continue
        u = np.asarray(Image.open(x).convert("RGBA"), dtype=int)
        v = np.asarray(Image.open(y).convert("RGBA"), dtype=int)
        d = np.abs(u - v)
        if d.max() == 0:
            same_levels += 1
            continue
        max_diff = max(max_diff, int(d.max()))
        differing_px.append(float((d.max(axis=2) > 0).mean()))
    return {
        "frames": len(files),
        "byte_identical": same_bytes,
        "level_identical": same_levels,
        "max_level_diff": max_diff,
        "differing_pixel_share_median": statistics.median(differing_px) if differing_px else 0.0,
    }


def pair(a: Path, b: Path) -> dict:
    return {
        "telemetry_identical": telemetry_identical(a, b),
        **{kind: compare_kind(a, b, kind) for kind in ("beauty_a", "canonical", "probe_a")},
    }


def suite(run: Path) -> dict:
    s = json.loads((run / "summary.json").read_text())
    pm = s.get("playmode") if isinstance(s.get("playmode"), dict) else {}
    return {
        "build_success": s["build_success"],
        "passed": s["passed"],
        "editmode": {k: s["editmode"].get(k) for k in ("executed", "failed", "missing", "passed")},
        "playmode": {k: pm.get(k) for k in ("executed", "failed", "missing", "passed", "seeds")},
        "stages": s["stages"],
    }


if __name__ == "__main__":
    before_tree, after_tree, r1, dest = (Path(a) for a in sys.argv[1:5])
    report: dict = {}
    for fam, r1_name in (("apt", "apt-ref"), ("yard", "yard-ref")):
        before = before_tree / OUT / f"{fam}-before-x3"
        after = after_tree / OUT / f"{fam}-after-x3"
        full = after_tree / OUT / f"{fam}-after-full"
        cb, ca = captures(before), captures(after)
        wb = [wall(e) for e in cb.values()]
        wa = [wall(e) for e in ca.values()]
        entry = {
            "before_x3": {"suite": suite(before), "wall_s": wb},
            "after_x3": {"suite": suite(after), "wall_s": wa},
            "wall_saving_s": {
                "median": round(statistics.median(wb) - statistics.median(wa), 3),
                "mean": round(statistics.mean(wb) - statistics.mean(wa), 3),
            },
            "pairs_x3": {seed: pair(cb[seed], ca[seed]) for seed in sorted(cb) if seed in ca},
        }
        if full.is_dir():
            cf = captures(full)
            entry["after_full"] = {"suite": suite(full), "wall_s": [wall(e) for e in cf.values()]}
            r1e = captures(r1 / r1_name)
            entry["r1_full_before"] = {"wall_s": [wall(e) for e in r1e.values()]}
            entry["pair_full_vs_r1"] = pair(r1e["nominal"], cf["nominal"])
        report[fam] = entry
    # r2: the canonical yard with the kinematic A02 humanoid, one launch per commit (identity on a reproducible scene)
    canon_before = before_tree / "var/unity-v2/lanec-cost-r2/canon-before/seed_11/first_in_session"
    canon_after = after_tree / "var/unity-v2/lanec-cost-r2/canon-after/seed_11/first_in_session"
    if canon_before.is_dir() and canon_after.is_dir():
        report["r2_canonical_yard_a02"] = {
            "before_suite": suite(canon_before.parent.parent),
            "after_suite": suite(canon_after.parent.parent),
            "wall_s": {"before": wall(canon_before), "after": wall(canon_after)},
            "pair": pair(canon_before, canon_after),
        }
    dest.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1, sort_keys=True))
