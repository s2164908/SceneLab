#!/usr/bin/env python3
"""S3-B29 remainder evidence: copy each launch's summary, build phases, jackal_drive, E1 check and replays into DEST and write results.json.
usage: post_params.py DEST RUNROOT FIXES_ROOT   (run from the e2-params checkout root)"""

import csv, json, shutil, sys
from pathlib import Path

DEST, RUN, FIX = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
RUNS = {
    "params-ref": "reference",
    "params-dev-apartment": "dev-apartment",
    "params-dev-yard": "dev-yard",
}
out = {}
for tag, label in RUNS.items():
    d = RUN / tag
    s = json.load(open(d / "summary.json"))
    c = json.load(open(d / "episode_check.json"))
    g = c["gates"]
    dd = DEST / label
    (dd / "first_in_session").mkdir(parents=True, exist_ok=True)
    for f in (
        "summary.json",
        "build_receipt.json",
        "build_phases.json",
        "episode_check.json",
        "replays.json",
        "movers.json",
        "jackal_drive.json",
    ):
        if (d / f).is_file():
            shutil.copy2(d / f, dd / f)
    shutil.copy2(
        d / "first_in_session" / "episode_receipt.json",
        dd / "first_in_session" / "episode_receipt.json",
    )
    ph = {p["phase"]: p for p in json.load(open(d / "build_phases.json"))["phases"]}
    out[label] = {
        "passed": s["passed"],
        "template_sha256": s["template_sha256"],
        "catalogue_sha256": s["catalogue_sha256"],
        "spec_sha256": s["spec_sha256"],
        "editmode": [s["editmode"]["executed"], s["editmode"]["failed"]],
        "playmode": [s["playmode"]["executed"], s["playmode"]["failed"]],
        "hard_failures": c["hard_failures"],
        "problems": c.get("problems"),
        "dvc_valid": c.get("dvc_valid"),
        "arrival_s": g["H.dyn_arrival"]["value"],
        "stuck_s": g["H.dyn_stuck"]["value"],
        "tipover_deg": (g.get("H.dyn_tipover") or {}).get("value"),
        "static_penetration_m": g["H.static_penetration"]["value"],
        "support_gap_m": g["H.support"]["value"],
        "obligations": {k: v["passed"] for k, v in g.items() if k.startswith("OB-")},
        "physics_materials_applied": [
            ph["P2"]["counts"].get("physics_materials_applied"),
            ph["P5"]["counts"].get("physics_materials_applied"),
        ],
        "variants": [
            ph["P2"]["counts"].get("placeholder_variants"),
            ph["P5"]["counts"].get("placeholder_variants"),
        ],
    }
    if (d / "jackal_drive.json").is_file():
        out[label]["friction_ramp"] = json.load(open(d / "jackal_drive.json"))["friction_ramp"]
# the yard humanoid against the follow-up PR's evidence run (0.6 floor): every column but the wall-clock one
A = list(csv.reader(open(FIX / "final-yard" / "first_in_session" / "telemetry" / "hum_0.csv")))
B = list(csv.reader(open(RUN / "params-dev-yard" / "first_in_session" / "telemetry" / "hum_0.csv")))
cols = {}
for x, y in zip(A[1:], B[1:]):
    for j, (u, v) in enumerate(zip(x, y)):
        if u != v:
            cols[A[0][j]] = cols.get(A[0][j], 0) + 1
out["yard_humanoid_against_0_6_floor"] = {
    "rows": len(B) - 1,
    "same_header": A[0] == B[0],
    "columns_that_differ_and_rows": cols,
}
(DEST / "results.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
