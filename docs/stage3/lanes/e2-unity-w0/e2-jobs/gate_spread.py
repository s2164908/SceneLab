#!/usr/bin/env python3
"""Run E1's verify_episode (scripts/unity_v2_episode_check.py) on each launch's first episode and report the spread of every gate value.
usage: gate_spread.py <out.json> <label>=<run dir> ...   (run from the repo root)"""

import json, subprocess, sys, tempfile
from pathlib import Path

out = Path(sys.argv[1])
runs = dict(a.split("=", 1) for a in sys.argv[2:])
gates = {}
hard = {}
valid = {}
for label, run in runs.items():
    with tempfile.TemporaryDirectory() as tmp:
        res = Path(tmp) / "c.json"
        r = subprocess.run(
            [
                "uv",
                "run",
                "--frozen",
                "python",
                "scripts/unity_v2_episode_check.py",
                "--episode",
                str(Path(run) / "first_in_session"),
                "--spec",
                "fixtures/v2/scenes/apartment_canonical.json",
                "--goal",
                "fixtures/v2/goals/apartment_canonical.json",
                "--catalogue",
                "fixtures/v2/catalogues/apartment_dev.json",
                "--out",
                str(res),
            ],
            capture_output=True,
            text=True,
        )
        c = json.load(open(res))
    hard[label] = c["hard_failures"]
    valid[label] = c.get("dvc_valid")
    for g, v in c["gates"].items():
        gates.setdefault(g, {})[label] = {
            "value": v.get("value"),
            "passed": v.get("passed"),
            "t_first_s": v.get("t_first_s"),
            "hard": v.get("hard"),
        }
summary = {}
for g, per in gates.items():
    vals = [p["value"] for p in per.values() if isinstance(p["value"], (int, float))]
    passed = {p["passed"] for p in per.values()}
    summary[g] = {
        "min": min(vals) if vals else None,
        "max": max(vals) if vals else None,
        "spread": (max(vals) - min(vals)) if vals else None,
        "outcome_flips": len(passed) > 1,
        "passed_values": sorted(str(x) for x in passed),
    }
res = {
    "launches": list(runs),
    "hard_failures": hard,
    "dvc_valid": valid,
    "gates": summary,
    "per_launch": gates,
}
out.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
print(
    "launches",
    len(runs),
    "outcome flips:",
    [g for g, s in summary.items() if s["outcome_flips"]],
    "hard:",
    {k: v for k, v in hard.items() if v},
)
for g, s in summary.items():
    if s["spread"]:
        print(f"  {g}: {s['min']} .. {s['max']} (spread {s['spread']:.4g})")
