#!/usr/bin/env python3
"""S3-B29: the dev apartment's Jackal on the 0.8 floor (params-dev-apartment) against the five launches on the 0.6 floor (e2-fixes final-r1..r5-apartment): arrival, max planar and yaw difference, pre-roll difference.
usage: params_vs_before.py PARAMS_RUN FIXES_ROOT -> JSON on stdout"""

import csv, json, math, sys
from pathlib import Path

P, F = Path(sys.argv[1]), Path(sys.argv[2])


def load(p):
    return list(csv.DictReader(open(p / "first_in_session" / "telemetry" / "jackal_0.csv")))


def arrival(rows):
    return next(
        (
            float(r["t"])
            for r in rows
            if r["remaining_distance_m"] and float(r["remaining_distance_m"]) == 0.0
        ),
        None,
    )


def stats(A, B):
    dp = dy = pre = 0.0
    for x, y in zip(A, B):
        d = math.hypot(
            float(x["robot_x"]) - float(y["robot_x"]), float(x["robot_z"]) - float(y["robot_z"])
        )
        yaw = abs((float(x["robot_yaw_deg"]) - float(y["robot_yaw_deg"]) + 180) % 360 - 180)
        dp, dy = max(dp, d), max(dy, yaw)
        if float(x["t"]) <= 0.0:
            pre = max(pre, d)
    return {
        "max_planar_mm": round(dp * 1000, 1),
        "max_yaw_deg": round(dy, 2),
        "preroll_max_mm": round(pre * 1000, 3),
    }


new = load(P)
out = {"params_arrival_s": arrival(new), "rows": len(new), "against_0_6_floor": {}}
old = {}
for i in range(1, 6):
    tag = f"final-r{i}-apartment"
    old[tag] = load(F / tag)
    out["against_0_6_floor"][tag] = {"before_arrival_s": arrival(old[tag]), **stats(new, old[tag])}
tags = sorted(old)
worst = {"max_planar_mm": 0.0, "max_yaw_deg": 0.0}
for i, a in enumerate(tags):
    for b in tags[i + 1 :]:
        s = stats(old[a], old[b])
        worst = {k: max(worst[k], s[k]) for k in worst}
out["worst_pair_among_the_five_0_6_launches"] = worst
print(json.dumps(out, indent=1))
