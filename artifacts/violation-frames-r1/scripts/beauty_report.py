"""Summarise lane C's beauty_a runs against the main-code baseline captures (reval-run r3). Usage:
python beauty_report.py <out dir with apt-ref, yard-ref> <baseline root> <json out>"""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import uuid
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from scenelab.runs_v2.unity_exec import RunEvidence


def size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def capture_facts(capture: Path) -> dict:
    frames = json.loads((capture / "frames.json").read_text())
    kinds = Counter(s["kind"] for s in frames["samples"])
    beauty = capture / "beauty_a"
    return {
        "kinds": dict(sorted(kinds.items())),
        "problems": frames["problems"],
        "wall_seconds": frames["wall_seconds"],
        "capture_bytes": size(capture),
        "beauty_a_bytes": size(beauty) if beauty.is_dir() else 0,
        "probe_a_bytes": size(capture / "probe_a"),
    }


def run_facts(run: Path) -> dict:
    summary = json.loads((run / "summary.json").read_text())
    capture = run / "first_in_session" / "capture"
    facts = {
        "build_success": summary["build_success"],
        "passed": summary["passed"],
        "editmode": {k: summary["editmode"].get(k) for k in ("executed", "failed", "missing", "passed")},
        "playmode": {k: summary["playmode"].get(k) for k in ("executed", "failed", "missing", "passed", "names")}
        if isinstance(summary.get("playmode"), dict)
        else summary.get("playmode"),
        "stages": summary["stages"],
        "job_bytes": size(run),
        "capture_profile_sha256": summary.get("capture_profile_sha256"),
        **capture_facts(capture),
    }
    # the served frames on real data
    with tempfile.TemporaryDirectory() as tmp:
        cid = uuid.uuid4()
        (Path(tmp) / str(cid)).mkdir()
        (Path(tmp) / str(cid) / "job").symlink_to(run.resolve())
        ev = RunEvidence(Path(tmp))
        served = {}
        for t in (6.2, 9.8, 13.84, 31.0):
            frames = ev.frames(cid, None, [t])
            served[str(t)] = [[label, meta] for label, _, meta in frames]
        facts["served"] = served
        # a beauty frame is a view, not a probe: same instant as the canonical chase frame at 10 s, downscaled
        canon = Image.open(capture / "canonical" / "chase_t10.png").convert("RGB").resize((640, 360), Image.BILINEAR)
        beauty = Image.open(capture / "beauty_a" / "0500.png").convert("RGB")
        a, b = np.asarray(canon, dtype=float), np.asarray(beauty, dtype=float)
        facts["beauty_vs_canonical_t10"] = {
            "size": list(beauty.size),
            "mean_abs_diff_levels": round(float(np.abs(a - b).mean()), 3),
            "beauty_distinct_colours": len(set(map(tuple, np.asarray(beauty).reshape(-1, 3)[::97]))),
        }
        probe = np.asarray(Image.open(capture / "probe_a" / "0500.png").convert("RGB"), dtype=float)
        facts["probe_vs_beauty_t10_mean_abs_diff_levels"] = round(float(np.abs(probe - b).mean()), 3)
    return facts


def baseline(root: Path) -> dict:
    out = {}
    for family in ("apt-val-r3", "yard-val-r2"):
        walls, sizes = [], []
        for capture in sorted((root / family).glob("*/seed_*/first_in_session/capture")):
            frames = json.loads((capture / "frames.json").read_text())
            walls.append(frames["wall_seconds"])
            sizes.append(size(capture))
        if walls:
            out[family] = {
                "captures": len(walls),
                "wall_seconds_median": statistics.median(walls),
                "wall_seconds_range": [min(walls), max(walls)],
                "capture_bytes_median": statistics.median(sizes),
            }
    return out


if __name__ == "__main__":
    out_dir, base_root, dest = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    report = {name: run_facts(out_dir / name) for name in ("apt-ref", "yard-ref") if (out_dir / name).is_dir()}
    report["baseline_main_code"] = baseline(base_root)
    dest.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1, sort_keys=True)[:6000])
