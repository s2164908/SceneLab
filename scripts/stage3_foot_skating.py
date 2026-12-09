#!/usr/bin/env python3
"""Foot-skating ratio (DM4a, T9) from the per-step foot traces that the diagnostic ``FootSkating_OnAStraightWalk`` writes (S3-B26).

DM4a (05 section 10): the share of steps in which a foot moves horizontally faster than 0.5 m/s while its height above its resting height is below 0.05 m; T9 asks for less than 10 percent on a
straight walk. The trace has, for each foot and step, the middle of its capsule and the capsule's lowest point (the sole: the same rule as the telemetry's ``foot_l_y``), the ankle bone and the toe bone,
and the agent's speed and position. This script computes the ratio for every reading of the definition the trace allows, so that the answer does not rest on one choice:

* the foot's point: the capsule's middle with the sole's height, the toe bone with its own height (the plan's "toe height"), the ankle bone with its own height;
* the resting height: the lowest height of that foot over the walk (a planted foot), or its height at the first step (the plan's "at t = 0", which is only meaningful when the clip's first frame has the foot down);
* the steps counted: every step in which the agent moves (above 0.1 m/s), or the steady steps (90 percent of the drive speed or more);
* a grid of thresholds around the plan's (speed 0.25, 0.5, 1.0 m/s; height 0.03, 0.05, 0.08 m) for the reading it calls primary.

The primary reading is the toe bone, the lowest height as rest, the steady steps: it is the GMD definition the plan cites (the foot joint's height and speed) with the rest height read where the foot is down.

The same script computes DM4a of an EPISODE from the validation's feet side file (``seed_<n>/validation_feet/<robot>.csv``, written by ``ValidationHooks.cs`` in the PlayMode test project; the column names are
the ones the telemetry contract is to get: toe_l_x, toe_l_y, toe_l_z, toe_r_x, ..., with the telemetry's floor_l_y, floor_r_y, speed_m_s, step, t). ``episode_dm4a`` is DM4a in the definition the operator adopted on 20 Oct
(DEC-42): the toe BONE (not the capsule's sole that foot_l_y and foot_r_y carry), the foot's height above the floor under it, its resting height the lowest of that height over the steady steps (the agent at 90 percent of its
drive speed or more), contact below 0.05 m, horizontal speed above 0.5 m/s; the reading T9 was first accepted under (the resting height the lowest over the whole walk) is returned next to it. Every T9 trace (``--trace``) is
read with the same function too (``adopted`` in its result, ``episode_dm4a_of_trace``), so that a straight walk and an episode are measured alike: A02's ``Walk_N`` is 14.13 percent under the adopted definition and 8.48
percent under the whole-walk minimum.

    uv run python scripts/stage3_foot_skating.py --trace a02_skating_Walk_N.csv [--trace ...] --out foot_skating.json [--step 0.02]
    uv run python scripts/stage3_foot_skating.py --feet seed_11/validation_feet/hum_0.csv [--feet ...] --out dm4a_episodes.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

SPEED_THRESHOLD_M_S = 0.5
CONTACT_HEIGHT_M = 0.05
T9_LIMIT = 0.10
MOVING_M_S = 0.1
STEADY_FRACTION = 0.9
POINTS = {
    "capsule_middle_sole": ("cap_mid_x", "cap_mid_z", "sole_y"),
    "toe_bone": ("toe_x", "toe_z", "toe_y"),
    "ankle_bone": ("ankle_x", "ankle_z", "ankle_y"),
}
PRIMARY = ("toe_bone", "lowest_height", "steady_steps")


def load_trace(path: Path) -> dict[str, list[float | None]]:
    """The trace's columns as lists (empty cells, a missing toe bone, as None)."""
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"{path}: no rows")
    columns: dict[str, list[float | None]] = {name: [] for name in rows[0]}
    for row in rows:
        for name, cell in row.items():
            columns[name].append(float(cell) if cell not in ("", None) else None)
    return columns


def drive_speed(agent: list[float | None]) -> float:
    """The speed the agent walked at: the median over the middle half of the steps in which it moved."""
    moving = sorted(v for v in agent if v is not None and v > MOVING_M_S)
    if not moving:
        return 0.0
    middle = moving[len(moving) // 4 : max(len(moving) * 3 // 4, len(moving) // 4 + 1)]
    return float(statistics.median(middle))


def share(
    columns: dict[str, list[float | None]],
    point: str,
    rest: str,
    counted: str,
    step_s: float,
    drive: float,
    speed_threshold: float = SPEED_THRESHOLD_M_S,
    height_threshold: float = CONTACT_HEIGHT_M,
) -> dict[str, Any] | None:
    """One reading: the share of counted steps in which a foot skates, per foot and in all; None when the trace lacks the bone."""
    xs, zs, ys = POINTS[point]
    agent = columns["agent_speed_m_s"]
    rows = len(agent)
    feet = []
    for side in ("l", "r"):
        x, z, y = (columns.get(f"{side}_{c}") for c in (xs, zs, ys))
        if x is None or z is None or y is None or any(v is None for v in x + z + y):
            return None
        feet.append((x, z, y))
    resting = [min(y) if rest == "lowest_height" else y[0] for _, _, y in feet]  # type: ignore[type-var]
    steps = 0
    skating = 0
    per_foot = [0, 0]
    for i in range(1, rows):
        speed = agent[i]
        assert speed is not None
        if counted == "moving_steps" and not speed > MOVING_M_S:
            continue
        if counted == "steady_steps" and not speed >= STEADY_FRACTION * drive:
            continue
        steps += 1
        hit = False
        for f, (x, z, y) in enumerate(feet):
            horizontal = math.hypot(x[i] - x[i - 1], z[i] - z[i - 1]) / step_s  # type: ignore[operator]
            if horizontal > speed_threshold and y[i] - resting[f] < height_threshold:  # type: ignore[operator]
                per_foot[f] += 1
                hit = True
        skating += 1 if hit else 0
    return {
        "ratio": round(skating / steps, 4) if steps else None,
        "steps": steps,
        "skating_steps": skating,
        "left_foot_steps": per_foot[0],
        "right_foot_steps": per_foot[1],
        "resting_height_m": [round(r, 5) for r in resting],
    }


def adopted_reading(columns: dict[str, list[float | None]], step_s: float) -> dict[str, Any]:
    """DM4a of a straight-walk trace in the adopted definition (steady steps; DEC-42), with the whole-walk minimum next to it and the T9 limit."""
    result = episode_dm4a_of_trace(columns, step_s)
    if result.get("ratio") is not None:
        result["below_t9_limit"] = result["ratio"] < T9_LIMIT
    return result


def analyse(path: Path, step_s: float) -> dict[str, Any]:
    columns = load_trace(path)
    drive = drive_speed(columns["agent_speed_m_s"])
    readings: dict[str, Any] = {}
    for point in POINTS:
        for rest in ("lowest_height", "first_step"):
            for counted in ("moving_steps", "steady_steps"):
                result = share(columns, point, rest, counted, step_s, drive)
                if result is not None:
                    readings[f"{point}|{rest}|{counted}"] = result
    primary = readings.get("|".join(PRIMARY))
    grid: dict[str, Any] = {}
    if primary is not None:
        for speed in (0.25, 0.5, 1.0):
            for height in (0.03, 0.05, 0.08):
                result = share(
                    columns, PRIMARY[0], PRIMARY[1], PRIMARY[2], step_s, drive, speed, height
                )
                assert result is not None
                grid[f"speed_{speed}_height_{height}"] = result["ratio"]
    return {
        "trace": path.name,
        "rows": len(columns["agent_speed_m_s"]),
        "step_s": step_s,
        "drive_speed_m_s": round(drive, 4),
        "primary_reading": "|".join(PRIMARY),
        "primary_ratio": primary["ratio"] if primary else None,
        "primary_below_t9_limit": (primary["ratio"] < T9_LIMIT)
        if primary and primary["ratio"] is not None
        else None,
        "adopted": adopted_reading(columns, step_s),
        "readings": readings,
        "threshold_grid_for_the_primary_reading": grid,
    }


FEET_FLOOR_FALLBACK_M = 0.0


def load_feet(path: Path) -> dict[str, list[float | None]]:
    """The feet side file's columns as lists (an empty cell as None)."""
    return load_trace(path)


def feet_of_trace(
    columns: dict[str, list[float | None]], step_s: float
) -> dict[str, list[float | None]]:
    """A T9 trace in the side file's layout: the toe bones, the floor at height 0 (the diagnostic's floor is flat), the agent's speed, t = step x step_s."""
    rows = len(columns["agent_speed_m_s"])
    return {
        "step": [float(i) for i in range(rows)],
        "t": [round(i * step_s, 6) for i in range(rows)],
        "speed_m_s": columns["agent_speed_m_s"],
        "toe_l_x": columns["l_toe_x"],
        "toe_l_y": columns["l_toe_y"],
        "toe_l_z": columns["l_toe_z"],
        "toe_r_x": columns["r_toe_x"],
        "toe_r_y": columns["r_toe_y"],
        "toe_r_z": columns["r_toe_z"],
        "floor_l_y": [FEET_FLOOR_FALLBACK_M] * rows,
        "floor_r_y": [FEET_FLOOR_FALLBACK_M] * rows,
    }


def episode_dm4a(
    feet: dict[str, list[float | None]],
    step_s: float,
    speed_threshold: float = SPEED_THRESHOLD_M_S,
    height_threshold: float = CONTACT_HEIGHT_M,
    rest_over: str = "steady",
    _alternative: bool = True,
) -> dict[str, Any]:
    """DM4a of an episode, in the definition the operator adopted on 20 Oct (DEC-42): the share of STEADY steps in which a toe bone moves horizontally faster than ``speed_threshold`` while its height above the floor
    under it is less than ``height_threshold`` above its resting height, **the lowest height above the floor that the toe reaches over the steady steps**. Only episode rows (t >= 0) count; steady is an agent speed of
    90 percent of the drive speed or more, the drive speed being the median speed of the middle half of the moving steps. A step needs the previous row for the horizontal speed, and a row without a floor reading
    (no support under the foot) is skipped for that foot.

    ``rest_over`` is the other reading's switch: ``"steady"`` (the adopted one) or ``"episode"`` (the lowest height over every episode row, the reading T9 was first accepted under, 8.48 percent on A02's straight walk
    against 14.13 percent under the adopted one: the right foot's lowest toe is in the walk's first frames, before the steady steps). The result carries the chosen reading and, under ``alternative``, the other one, so that
    both are in every table. The ratio is None when there are no steady steps or the file has no toe columns."""
    needed = (
        "t",
        "speed_m_s",
        "toe_l_x",
        "toe_l_y",
        "toe_l_z",
        "toe_r_x",
        "toe_r_y",
        "toe_r_z",
        "floor_l_y",
        "floor_r_y",
    )
    if any(name not in feet for name in needed):
        return {"ratio": None, "reason": "the file lacks toe or floor columns", "steps": 0}
    t, speed = feet["t"], feet["speed_m_s"]
    episode = [i for i in range(len(t)) if t[i] is not None and t[i] >= -1e-9]  # type: ignore[operator]
    rows = [i for i in episode if i >= 1]
    drive = drive_speed([speed[i] for i in rows])
    steady = [
        i
        for i in rows
        if (v := speed[i]) is not None and drive > 0 and v >= STEADY_FRACTION * drive
    ]
    rest_rows = steady if rest_over == "steady" else episode
    sides = []
    for side in ("l", "r"):
        x, y, z, floor = (
            feet[f"toe_{side}_x"],
            feet[f"toe_{side}_y"],
            feet[f"toe_{side}_z"],
            feet[f"floor_{side}_y"],
        )
        height: list[float | None] = [
            None if y[i] is None or floor[i] is None else y[i] - floor[i]  # type: ignore[operator]
            for i in range(len(t))
        ]
        known = [height[i] for i in rest_rows if height[i] is not None]
        sides.append((x, z, height, min(known) if known else None))  # type: ignore[type-var]
    if not steady or any(rest is None for *_, rest in sides):
        return {
            "ratio": None,
            "reason": "no steady steps or no floor readings",
            "steps": len(steady),
            "drive_speed_m_s": round(drive, 4),
        }
    skating = 0
    per_foot = [0, 0]
    for i in steady:
        hit = False
        for f, (x, z, height, rest) in enumerate(sides):
            if (
                x[i] is None
                or x[i - 1] is None
                or z[i] is None
                or z[i - 1] is None
                or height[i] is None
            ):
                continue
            horizontal = math.hypot(x[i] - x[i - 1], z[i] - z[i - 1]) / step_s  # type: ignore[operator]
            if horizontal > speed_threshold and height[i] - rest < height_threshold:  # type: ignore[operator]
                per_foot[f] += 1
                hit = True
        skating += 1 if hit else 0
    result: dict[str, Any] = {
        "ratio": round(skating / len(steady), 4),
        "steps": len(steady),
        "skating_steps": skating,
        "left_foot_steps": per_foot[0],
        "right_foot_steps": per_foot[1],
        "resting_height_above_floor_m": [round(rest, 5) for *_, rest in sides],  # type: ignore[arg-type]
        "drive_speed_m_s": round(drive, 4),
        "reading": f"toe bone, height above the floor under it, rest = the lowest over the {'steady steps' if rest_over == 'steady' else 'episode rows'}, steady = 90% of the drive speed",
        "rest_over": rest_over,
        "speed_threshold_m_s": speed_threshold,
        "height_threshold_m": height_threshold,
    }
    if _alternative:
        other = "steady" if rest_over == "episode" else "episode"
        result["alternative"] = episode_dm4a(
            feet, step_s, speed_threshold, height_threshold, other, _alternative=False
        )
    return result


def episode_dm4a_of_trace(columns: dict[str, list[float | None]], step_s: float) -> dict[str, Any]:
    """A T9 straight-walk trace read the way an episode is (``episode_dm4a``)."""
    return episode_dm4a(feet_of_trace(columns, step_s), step_s)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--trace", type=Path, action="append", default=[])
    parser.add_argument(
        "--feet",
        type=Path,
        action="append",
        default=[],
        help="a validation feet side file (an episode's toe bones)",
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--step", type=float, default=0.02, help="seconds per step")
    args = parser.parse_args(argv)
    if not args.trace and not args.feet:
        parser.error("give at least one --trace or --feet")
    result: dict[str, Any] = {
        "schema_version": "1.0",
        "definition": "DM4a: share of steps with a foot's horizontal speed > 0.5 m/s while its height above its resting height is < 0.05 m (05 section 10); T9 limit 0.10",
        "traces": [analyse(path, args.step) for path in args.trace],
        "episodes": [
            {"file": str(path), **episode_dm4a(load_feet(path), args.step)} for path in args.feet
        ],
    }
    args.out.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "out": str(args.out),
                "traces": len(result["traces"]),
                "episodes": len(result["episodes"]),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
