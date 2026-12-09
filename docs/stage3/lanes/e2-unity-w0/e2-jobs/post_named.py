#!/usr/bin/env python3
"""S3-B31 evidence: per launch run E1's episode check with the PlayMode mirrors' verdicts (--unity-gates), copy the records into DEST, write results.json.
usage: post_named.py DEST RUNROOT   (run from the e2-named checkout root; RUNROOT = var/unity-v2; launches named-ref, named-dev-apartment, named-dev-yard)"""

import json, shutil, subprocess, sys
from pathlib import Path

DEST, RUN = Path(sys.argv[1]), Path(sys.argv[2])
CASES = {
    "named2-ref": (
        "reference",
        "catalogue/apartment_v1/reference/scene.json",
        "catalogue/apartment_v1/catalogue.json",
        "catalogue/apartment_v1/reference/goal.json",
    ),
    "named2-dev-apartment": (
        "dev-apartment",
        "fixtures/v2/scenes/apartment_canonical.json",
        "fixtures/v2/catalogues/apartment_dev.json",
        "fixtures/v2/goals/apartment_canonical.json",
    ),
    "named2-dev-yard": (
        "dev-yard",
        "fixtures/v2/scenes/street_yard_canonical.json",
        "fixtures/v2/catalogues/street_yard_dev.json",
        "fixtures/v2/goals/street_yard_canonical.json",
    ),
}
out = {}
for tag, (label, scene, cat, goal) in CASES.items():
    d = RUN / tag
    if not (d / "summary.json").is_file():
        out[label] = {"missing": True}
        continue
    s = json.load(open(d / "summary.json"))
    ug = d / "unity_gates.json"
    cmd = [
        "uv",
        "run",
        "--frozen",
        "python",
        "scripts/unity_v2_episode_check.py",
        "--episode",
        str(d / "first_in_session"),
        "--spec",
        scene,
        "--goal",
        goal,
        "--catalogue",
        cat,
        "--out",
        str(d / "episode_check.json"),
        "--suite-summary",
        str(d / "summary.json"),
    ]
    if ug.is_file():
        cmd += ["--unity-gates", str(ug)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    dd = DEST / label
    (dd / "first_in_session").mkdir(parents=True, exist_ok=True)
    for f in (
        "summary.json",
        "build_receipt.json",
        "build_phases.json",
        "episode_check.json",
        "unity_gates.json",
        "replays.json",
        "editmode.xml",
        "playmode.xml",
    ):
        if (d / f).is_file():
            shutil.copy2(d / f, dd / f)
    if (d / "first_in_session" / "episode_receipt.json").is_file():
        shutil.copy2(
            d / "first_in_session" / "episode_receipt.json",
            dd / "first_in_session" / "episode_receipt.json",
        )
    c = json.load(open(d / "episode_check.json")) if (d / "episode_check.json").is_file() else {}
    out[label] = {
        "passed": s.get("passed"),
        "template_sha256": s.get("template_sha256"),
        "editmode": [s["editmode"].get("executed"), s["editmode"].get("failed")],
        "playmode": [s["playmode"].get("executed"), s["playmode"].get("failed")],
        "episode_check_rc": r.returncode,
        "hard_failures": c.get("hard_failures"),
        "problems": c.get("problems"),
        "unity_gates": c.get("unity_gates"),
    }
(DEST / "results.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
print(json.dumps(out, indent=1, sort_keys=True)[:6000])
