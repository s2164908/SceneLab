#!/usr/bin/env python3
"""S-CAR1: derive the car's frozen a_cal and t_lat from the PlayMode measurement log.

``CarBrakingMeasurementTests.SCar1MeasuresDecelerationAndLatency`` prints one ``S-CAR1_DECEL`` line per
launch (3 speeds x 5 launches).  a_cal is the 5th-percentile mean deceleration over all launches
(``calibration.actor_deceleration``); t_lat is the largest time from the stop command to the first
measurable slowing, which is what the stopping-distance law ``v * t_lat + v^2 / (2 a_cal)`` needs.
The brake-limit probe lines (``label=probe``) are reported, not used.

    uv run --frozen python scripts/stage31_scar1.py artifacts/stage31-veh-scar1-r1/playmode-results.xml \
        --out artifacts/stage31-veh-scar1-r1/scar1.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from scenelab.stage31.calibration import actor_deceleration

LINE = re.compile(r"S-CAR1_DECEL (?P<fields>.+)")


def parse(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = LINE.search(line)
        if match is None:
            continue
        row: dict[str, Any] = {}
        for token in match.group("fields").split():
            key, _, value = token.partition("=")
            try:
                row[key] = float(value)
            except ValueError:
                row[key] = re.split(r"[\]<]", value)[0]
        rows.append(row)
    return rows


def derive(rows: list[dict[str, Any]], actor_id: str = "car_v1") -> dict[str, Any]:
    trials = [row for row in rows if row.get("label") == "scar1"]
    if len(trials) < 15:
        raise ValueError(f"S-CAR1 needs 15 launches (3 speeds x 5), found {len(trials)}")
    speeds = sorted({row["speed"] for row in trials})
    per_speed = {}
    for speed in speeds:
        group = [row for row in trials if row["speed"] == speed]
        per_speed[f"{speed:g}"] = {
            "launches": len(group),
            "mean_decel_min": min(row["mean_decel"] for row in group),
            "mean_decel_mean": sum(row["mean_decel"] for row in group) / len(group),
            "t_lat_max": max(row["t_lat"] for row in group),
            "stop_distance_mean": sum(row["stop_distance"] for row in group) / len(group),
            "stop_distance_spread": max(row["stop_distance"] for row in group)
            - min(row["stop_distance"] for row in group),
        }
    return {
        "schema": "stage31-scar1/v1",
        "actor_id": actor_id,
        "trials": len(trials),
        "a_cal_m_s2": actor_deceleration([row["mean_decel"] for row in trials]),
        "a_cal_rule": "5th percentile of the per-launch mean deceleration (nearest rank)",
        "t_lat_s": max(row["t_lat"] for row in trials),
        "t_lat_rule": "largest time from the stop command to a 0.1 m/s slowdown",
        "per_speed": per_speed,
        "probe": [row for row in rows if row.get("label") == "probe"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        result = derive(parse(args.log.read_text(encoding="utf-8", errors="replace")))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
