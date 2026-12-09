"""Lane C first-launch r1/r2: where a job's first PlayMode launch spends its extra capture wall, and whether a seeded shader cache
removes it with identical output. Usage: python first_report.py <run worktree> <json out>"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(episode: Path) -> dict:
    f = json.loads((episode / "capture" / "frames.json").read_text())
    return {
        "wall_seconds": f["wall_seconds"],
        "wall_seconds_by_part": f["wall_seconds_by_part"],
        "first_seconds_by_part": f["first_seconds_by_part"],
        "problems": f["problems"],
    }


def images(episode: Path) -> dict[str, str]:
    cap = episode / "capture"
    return {str(p.relative_to(cap)): digest(p) for p in sorted(cap.rglob("*")) if p.suffix in (".png", ".exr")}


def telemetry_columns_differing(a: Path, b: Path) -> dict[str, list[str]]:
    out = {}
    for f in sorted((a / "telemetry").glob("*.csv")):
        ra = list(csv.DictReader(open(f)))
        rb = list(csv.DictReader(open(b / "telemetry" / f.name)))
        out[f.name] = sorted({k for x, y in zip(ra, rb) for k in x if x[k] != y.get(k)})
    return out


def cache_files_after(workspace_library: Path, since_iso: str) -> list[str]:
    import datetime as dt

    since = dt.datetime.fromisoformat(since_iso).timestamp()
    return sorted(
        str(p.relative_to(workspace_library))
        for p in (workspace_library / "ShaderCache").rglob("*")
        if p.is_file() and p.stat().st_mtime >= since
    )


if __name__ == "__main__":
    tree, dest = Path(sys.argv[1]), Path(sys.argv[2])
    r1 = tree / "var/unity-v2/lanec-first-r1/diag-x3"
    r2 = tree / "var/unity-v2/lanec-first-r2/seeded-x1"
    report: dict = {"r1": {}, "r2": {}}
    for name, run in (("r1", r1), ("r2", r2)):
        s = json.loads((run / "summary.json").read_text())
        report[name]["suite"] = {
            "build_success": s["build_success"],
            "passed": s["passed"],
            "editmode": {k: s["editmode"].get(k) for k in ("executed", "failed", "passed")},
            "stages": s["stages"],
            "library_seeded": s.get("library_seeded"),
            "workspace": s["workspace"],
        }
        for seed in sorted(p.name for p in run.glob("seed_*")):
            report[name][seed] = capture(run / seed / "first_in_session")
    a, b = r1 / "seed_11/first_in_session", r2 / "seed_11/first_in_session"
    ia, ib = images(a), images(b)
    report["identity_r1_first_vs_r2_seeded"] = {
        "images": len(ia),
        "same_names": sorted(ia) == sorted(ib),
        "byte_identical": sum(1 for k in ia if ib.get(k) == ia[k]),
        "differing": sorted(k for k in ia if ib.get(k) != ia[k])[:20],
        "telemetry_columns_differing": telemetry_columns_differing(a, b),
    }
    dest.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1, sort_keys=True))
