"""Arrival of the humanoid's benign control runs (caps 5 and 6) from a counted bundle (lane S1).

For each ``<bundle>/<cap>-s<seed>`` folder, reads the control run's pelvis telemetry and step log and prints:
the final pelvis position against the control goal (declared start + commanded distance along the declared
yaw, as the verifier's ``_control_goal_point``), the along-route and lateral error, the margin to the 0.25 m
tolerance, the route stop command (first step with allowed speed 0), the speed then, the travel after it,
any restart (allowed speed back above 0), and the time from the stop command to the last step at >= 0.05 m/s.

Usage: python scripts/cap5_arrival_analysis.py <bundle_dir> cap5-s11 cap5-s22 ...
Standard library only.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

TOLERANCE_M = 0.25


def goal_point(job: dict) -> tuple[float, float]:
    actor = next(a for a in job["control_scene"]["actors"] if a["actor_kind"] == "humanoid")
    position = actor["pose"]["position"]
    yaw = math.radians(actor["pose"].get("yaw_deg", 0.0))
    distance = job["goal"]["command"]["distance_m"]
    return position["x"] + distance * math.sin(yaw), position["z"] + distance * math.cos(yaw)


def analyse(run_dir: Path) -> str:
    job = json.loads((run_dir / "job.json").read_text())
    gx, gz = goal_point(job)
    control = run_dir / "control"
    with (control / "telemetry" / "actors.csv").open() as handle:
        pelvis = [
            (float(row["t"]), float(row["pose_x"]), float(row["pose_z"]))
            for row in csv.DictReader(handle)
            if row["actor_id"] == "humanoid" and row["part_id"] == "pelvis" and float(row["t"]) > 0
        ]
    with (control / "humanoid_steps.jsonl").open() as handle:
        steps = [json.loads(line) for line in handle]
    _, x, z = pelvis[-1]
    distance = math.hypot(x - gx, z - gz)
    stop_index = next(
        index
        for index, step in enumerate(steps)
        if step["t"] > 3 and step["allowed_speed_m_s"] == 0
    )
    stop = steps[stop_index]
    after = steps[stop_index:]
    peak = max(step["distance_m"] for step in after)
    restart = next((step["t"] for step in after if step["allowed_speed_m_s"] > 0), None)
    restart_text = f"{restart:.2f}" if restart is not None else "-"
    last_moving = max(step["t"] for step in steps if step["speed_m_s"] >= 0.05)
    return (
        f"{run_dir.name:10s} final ({x:+.3f}, {z:.3f}) along {z - gz:+.3f} lateral {x - gx:+.3f} "
        f"distance {distance:.3f} margin {TOLERANCE_M - distance:+.3f} | stop command t {stop['t']:.2f} "
        f"at {stop['distance_m']:.3f} m, {stop['speed_m_s']:.2f} m/s; peak +{peak - stop['distance_m']:.3f}, "
        f"final {steps[-1]['distance_m'] - stop['distance_m']:+.3f}; "
        f"restart {restart_text}; "
        f"last >= 0.05 m/s at t {last_moving:.2f} ({last_moving - stop['t']:.2f} s after the stop command)"
    )


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    bundle = Path(argv[1])
    for name in argv[2:]:
        print(analyse(bundle / name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
