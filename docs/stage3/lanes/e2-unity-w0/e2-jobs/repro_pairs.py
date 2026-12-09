#!/usr/bin/env python3
"""Copy launches' Jackal evidence into artifacts/jackal-reproducibility-r1 and (re)compute reproducibility.json with per-column maxima.
usage: repro_pairs.py   (edit RUNS and PAIRS below)"""

import csv, json, math, shutil
from pathlib import Path

R = Path("/home/user/Dev/projects/SceneLab-runs")
D = Path("artifacts/jackal-reproducibility-r1")
RUNS = json.loads(Path(".claude/jobs/repro_runs.json").read_text())
for k, v in RUNS.items():
    p = R / v["dir"]
    if not (D / k / "first_in_session" / "telemetry" / "jackal_0.csv").is_file():
        d = D / k
        (d / "first_in_session" / "telemetry").mkdir(parents=True, exist_ok=True)
        shutil.copy2(p / "summary.json", d / "summary.json")
        if (p / "replays.json").is_file():
            shutil.copy2(p / "replays.json", d / "replays.json")
        shutil.copy2(
            p / "first_in_session" / "episode_receipt.json",
            d / "first_in_session" / "episode_receipt.json",
        )
        shutil.copy2(
            p / "first_in_session" / "telemetry" / "jackal_0.csv",
            d / "first_in_session" / "telemetry" / "jackal_0.csv",
        )


def load(k):
    return list(csv.DictReader(open(D / k / "first_in_session" / "telemetry" / "jackal_0.csv")))


def arrival(rows):
    return next(
        (
            float(r["t"])
            for r in rows
            if r["remaining_distance_m"] and float(r["remaining_distance_m"]) == 0.0
        ),
        None,
    )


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


def pair(a, b):
    A, B = load(a), load(b)
    dp = dy = pre = 0.0
    col = {c: [0.0, None] for c in NUM}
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
                v = abs(float(x[c]) - float(y[c]))
                if v > col[c][0]:
                    col[c][0] = v
        for c in x:
            if c != "metric_us" and x[c] != y[c] and col.get("_first") is None:
                col["_first"] = [int(x["step"]), c]
    first = col.pop("_first", None)
    return {
        "a": a,
        "b": b,
        "robot_x_at_row_0": [float(A[0]["robot_x"]), float(B[0]["robot_x"])],
        "max_planar_difference_m": round(dp, 6),
        "max_planar_difference_in_pre_roll_m": round(pre, 6),
        "max_yaw_difference_deg": round(dy, 4),
        "arrival_s": [arrival(A), arrival(B)],
        "first_divergent_step_and_column": first,
        "max_abs_difference_per_column": {c: round(v[0], 6) for c, v in col.items()},
        "telemetry_identical": first is None,
    }


pairs = json.loads(Path(".claude/jobs/repro_pairs.json").read_text())
out = {
    "description": "Fresh launches' first episodes of the apartment, the Jackal's telemetry (1,601 rows, metric_us aside); pairs and, for the sample, all pairs",
    "runs": {k: v["note"] for k, v in RUNS.items()},
    "pairs": [dict(pair(a, b), note=n) for a, b, n in pairs],
    "row_0_robot_x": {k: float(load(k)[0]["robot_x"]) for k in RUNS},
}
(D / "reproducibility.json").write_text(json.dumps(out, indent=2) + "\n")
for p in out["pairs"]:
    print(
        p["a"],
        p["b"],
        p["max_planar_difference_m"],
        p["max_planar_difference_in_pre_roll_m"],
        p["max_yaw_difference_deg"],
        p["arrival_s"],
        p["first_divergent_step_and_column"],
    )
