#!/usr/bin/env python3
"""S3-B28 evidence at the merged head: E1's verify_episode and the motif parity check on the reference apartment runs (apt-r2: door 1.0 m, apt-door13-r2: 1.3 m),
then copy the evidence into DEST (artifacts/apartment-reference-r1) with the dev-fixture regression runs' summaries.
usage: post_apt.py DEST RUNROOT   (run from the e2-apt2 checkout root; RUNROOT = var/unity-v2; DEST an absolute path in the worktree)"""

import json, shutil, subprocess, sys
from pathlib import Path

DEST, RUN = Path(sys.argv[1]), Path(sys.argv[2])
CASES = {
    "apt-r2": (
        "catalogue/apartment_v1/reference/scene.json",
        "catalogue/apartment_v1/catalogue.json",
        "door_1p0",
    ),
    "apt-door13-r2": ("var/ref-door-1p3/scene.json", "var/ref-door-1p3/catalogue.json", "door_1p3"),
}
GOAL = "catalogue/apartment_v1/reference/goal.json"
out = {}
for tag, (scene, cat, label) in CASES.items():
    d = RUN / tag
    s = json.load(open(d / "summary.json"))
    assert s["passed"], f"{tag} did not pass"
    subprocess.run(
        [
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
            GOAL,
            "--catalogue",
            cat,
            "--out",
            str(d / "episode_check.json"),
        ],
        capture_output=True,
        check=False,
    )
    m = subprocess.run(
        [
            "uv",
            "run",
            "--frozen",
            "python",
            "scripts/stage3_motif_check.py",
            "--scene",
            scene,
            "--catalogue",
            cat,
            "--hierarchy",
            str(d / "hierarchy.json"),
            "--out",
            str(d / "motifs.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    c = json.load(open(d / "episode_check.json"))
    mo = json.load(open(d / "motifs.json"))
    dd = DEST / label
    dd.mkdir(parents=True, exist_ok=True)
    for f in (
        "summary.json",
        "build_receipt.json",
        "build_phases.json",
        "hierarchy.json",
        "episode_check.json",
        "motifs.json",
        "replays.json",
        "movers.json",
    ):
        if (d / f).is_file():
            shutil.copy2(d / f, dd / f)
    (dd / "first_in_session").mkdir(exist_ok=True)
    shutil.copy2(
        d / "first_in_session" / "episode_receipt.json",
        dd / "first_in_session" / "episode_receipt.json",
    )
    gates = c["gates"]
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
        "arrival_s": gates["H.dyn_arrival"]["value"],
        "stuck_s": gates["H.dyn_stuck"]["value"],
        "tipover_deg": gates["H.dyn_tipover"]["value"],
        "static_penetration_m": gates["H.static_penetration"]["value"],
        "support_gap_m": gates["H.support"]["value"],
        "obligations": {k: v["passed"] for k, v in gates.items() if k.startswith("OB-")},
        "motif_parity": mo["parity"],
        "motif_hashes": {k: v["sha256"] for k, v in mo["motifs"].items()},
        "all_members_sha256": mo["all_members_sha256"],
    }
for tag in ("dev-apartment-r2", "dev-yard-r2"):
    s = json.load(open(RUN / tag / "summary.json"))
    dd = DEST / tag
    dd.mkdir(parents=True, exist_ok=True)
    shutil.copy2(RUN / tag / "summary.json", dd / "summary.json")
    out[tag] = {
        "passed": s["passed"],
        "template_sha256": s["template_sha256"],
        "editmode": [s["editmode"].get("executed"), s["editmode"].get("failed")],
        "playmode": [s["playmode"].get("executed"), s["playmode"].get("failed")],
    }
(DEST / "results.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
print(
    json.dumps(
        {
            k: {
                kk: vv
                for kk, vv in v.items()
                if kk
                in ("passed", "editmode", "playmode", "hard_failures", "arrival_s", "tipover_deg")
            }
            for k, v in out.items()
        },
        indent=1,
    )
)
