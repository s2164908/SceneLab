#!/usr/bin/env python3
"""The follow-up PR's evidence at its final head: copy each launch's first-episode Jackal telemetry and summary into DEST, compute every pair's statistics
(all pairs of the apartment launches), and run E1's verify_episode over them (gate spread).
usage: final_tau.py DEST RUNROOT   (run from the repo root; RUNROOT is e2-fixes/var/unity-v2; launches final-r1..r5-apartment, final-headlamp, final-yard)"""

import csv, itertools, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path

DEST, RUNROOT = Path(sys.argv[1]), Path(sys.argv[2])
APT = [f"final-r{i}-apartment" for i in range(1, 6)]
OTHER = ["final-headlamp", "final-yard"]
NUM = [
    "robot_x",
    "robot_y",
    "robot_z",
    "robot_yaw_deg",
    "up_y",
    "support_tilt_deg",
    "v_long",
    "v_lat",
    "remaining_distance_m",
    "speed_m_s",
]


def robot_files(tag):
    d = RUNROOT / tag / "first_in_session" / "telemetry"
    return sorted(d.glob("*.csv"))


for tag in APT + OTHER:
    src = RUNROOT / tag
    if not (src / "summary.json").is_file():
        if tag in APT:
            sys.exit(f"{tag}: no summary.json")
        print(f"{tag}: no summary.json yet, skipped")
        continue
    d = DEST / "runs" / tag
    (d / "first_in_session").mkdir(parents=True, exist_ok=True)
    for f in ("summary.json", "replays.json", "movers.json", "episode_check.json"):
        if (src / f).is_file():
            shutil.copy2(src / f, d / f)
    shutil.copy2(
        src / "first_in_session" / "episode_receipt.json",
        d / "first_in_session" / "episode_receipt.json",
    )
    if tag in APT:
        (d / "first_in_session" / "telemetry").mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            src / "first_in_session" / "telemetry" / "jackal_0.csv",
            d / "first_in_session" / "telemetry" / "jackal_0.csv",
        )


def load(tag):
    return list(
        csv.DictReader(
            open(DEST / "runs" / tag / "first_in_session" / "telemetry" / "jackal_0.csv")
        )
    )


def arrival(rows):
    return next(
        (
            float(r["t"])
            for r in rows
            if r["remaining_distance_m"] and float(r["remaining_distance_m"]) == 0.0
        ),
        None,
    )


def pair(a, b):
    A, B = load(a), load(b)
    dp = dy = pre = 0.0
    col = {c: 0.0 for c in NUM}
    first = None
    for x, y in zip(A, B):
        d = math.hypot(
            float(x["robot_x"]) - float(y["robot_x"]), float(x["robot_z"]) - float(y["robot_z"])
        )
        dp = max(dp, d)
        if int(x["step"]) < 0:
            pre = max(pre, d)
        t = abs(float(x["robot_yaw_deg"]) - float(y["robot_yaw_deg"])) % 360
        dy = max(dy, min(t, 360 - t))
        for c in NUM:
            if x[c] != "" and y[c] != "":
                col[c] = max(col[c], abs(float(x[c]) - float(y[c])))
        if first is None:
            for c in x:
                if c != "metric_us" and x[c] != y[c]:
                    first = [int(x["step"]), c]
                    break
    return {
        "a": a,
        "b": b,
        "max_planar_difference_m": round(dp, 6),
        "max_planar_difference_in_pre_roll_m": round(pre, 6),
        "max_yaw_difference_deg": round(dy, 4),
        "arrival_s": [arrival(A), arrival(B)],
        "first_divergent_step_and_column": first,
        "max_abs_difference_per_column": {c: round(v, 6) for c, v in col.items()},
        "telemetry_identical": first is None,
    }


pairs = [pair(a, b) for a, b in itertools.combinations(APT, 2)]
row0 = {t: float(load(t)[0]["robot_x"]) for t in APT}
# E1 gate spread over the five launches
gates, hard = {}, {}
for tag in APT:
    with tempfile.TemporaryDirectory() as tmp:
        res = Path(tmp) / "c.json"
        subprocess.run(
            [
                "uv",
                "run",
                "--frozen",
                "python",
                "scripts/unity_v2_episode_check.py",
                "--episode",
                str(RUNROOT / tag / "first_in_session"),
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
            check=False,
        )
        c = json.load(open(res))
    hard[tag] = c["hard_failures"]
    for g, v in c["gates"].items():
        gates.setdefault(g, {})[tag] = {"value": v.get("value"), "passed": v.get("passed")}
spread = {}
for g, per in gates.items():
    vals = [p["value"] for p in per.values() if isinstance(p["value"], (int, float))]
    spread[g] = {
        "min": min(vals) if vals else None,
        "max": max(vals) if vals else None,
        "spread": (max(vals) - min(vals)) if vals else None,
        "outcome_flips": len({p["passed"] for p in per.values()}) > 1,
    }
out = {
    "launches": APT,
    "row_0_robot_x": row0,
    "pairs": pairs,
    "worst_planar_difference_m": max(p["max_planar_difference_m"] for p in pairs),
    "worst_pre_roll_difference_m": max(p["max_planar_difference_in_pre_roll_m"] for p in pairs),
    "worst_yaw_difference_deg": max(p["max_yaw_difference_deg"] for p in pairs),
    "identical_pairs": [[p["a"], p["b"]] for p in pairs if p["telemetry_identical"]],
    "distinct_row_0_states": len({round(v, 7) for v in row0.values()}),
    "hard_failures": hard,
    "gate_spread": spread,
}
(DEST / "tau.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
(DEST / "gate_spread.json").write_text(
    json.dumps(
        {"hard_failures": hard, "gates": spread, "per_launch": gates}, indent=1, sort_keys=True
    )
    + "\n"
)
print(
    "pairs",
    len(pairs),
    "worst planar",
    out["worst_planar_difference_m"],
    "pre-roll",
    out["worst_pre_roll_difference_m"],
    "yaw",
    out["worst_yaw_difference_deg"],
    "identical",
    out["identical_pairs"],
    "states",
    out["distinct_row_0_states"],
)
print("hard failures:", {k: v for k, v in hard.items() if v})
print("outcome flips:", [g for g, s in spread.items() if s["outcome_flips"]])
