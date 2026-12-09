#!/usr/bin/env python3
"""S3-B28 slice 2: for each evidence run compare the Unity build's static gates with Python's (scripts/unity_v2_static_gates_check.py) and copy the evidence into DEST.
usage: post_gates.py DEST   (run from the e2-gates checkout root)"""

import json, shutil, subprocess, sys
from pathlib import Path

DEST = Path(sys.argv[1])
RUNS = Path("var/unity-v2")
APT, YARD = (
    "fixtures/v2/catalogues/apartment_dev.json",
    "fixtures/v2/catalogues/street_yard_dev.json",
)
CASES = {
    "gates-ref-1p0": (
        "catalogue/apartment_v1/reference/scene.json",
        "catalogue/apartment_v1/catalogue.json",
    ),
    "gates-ref-1p3": ("var/ref-door-1p3/scene.json", "var/ref-door-1p3/catalogue.json"),
    "gates-dev-apartment": ("fixtures/v2/scenes/apartment_canonical.json", APT),
    "gates-dev-yard": ("fixtures/v2/scenes/street_yard_canonical.json", YARD),
    "gates-seed-cal2": ("fixtures/v2/defects/dev-cal2-apartment/seeded_root.json", APT),
    "gates-seed-cal3": ("fixtures/v2/defects/dev-cal3-apartment/seeded_root.json", APT),
    "gates-seed-d15": ("fixtures/v2/defects/dev-d15-apartment/seeded_root.json", APT),
}
out = {}
for tag, (spec, cat) in CASES.items():
    d = RUNS / tag
    s = json.load(open(d / "summary.json"))
    dd = DEST / tag
    dd.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        [
            "uv",
            "run",
            "--frozen",
            "python",
            "scripts/unity_v2_static_gates_check.py",
            "--run",
            str(d),
            "--spec",
            spec,
            "--catalogue",
            cat,
            "--out",
            str(dd / "static_gates.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    rep = (
        json.load(open(dd / "static_gates.json"))
        if (dd / "static_gates.json").is_file()
        else {"error": r.stderr[-400:]}
    )
    for f in ("summary.json", "build_receipt.json", "build_phases.json"):
        if (d / f).is_file():
            shutil.copy2(d / f, dd / f)
    out[tag] = {
        "passed": s["passed"],
        "build_success": s["build_success"],
        "editmode": [s["editmode"]["executed"], s["editmode"]["failed"]],
        "template_sha256": s["template_sha256"],
        "agree": rep.get("agree"),
        "bodies": rep.get("bodies_checked"),
        "mismatches": rep.get("builder_placement_mismatches"),
        "unity_findings": rep.get("unity_findings"),
        "python_findings": rep.get("python_findings"),
        "error": rep.get("error"),
    }
(DEST / "results.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
for tag, v in out.items():
    print(
        tag,
        "passed" if v["passed"] else "FAILED",
        "edit",
        v["editmode"],
        "agree",
        v["agree"],
        "bodies",
        v["bodies"],
        "mismatches",
        v["mismatches"],
        "findings",
        len(v["unity_findings"] or []),
        v["error"] or "",
    )
