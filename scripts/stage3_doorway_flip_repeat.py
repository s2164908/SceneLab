"""Repeats of the apartment's store_route control and its one-feature variants: did the Jackal flip, where, why, and from which first-step state (S3-B25 / S3-B33 doorway observation, 2026-10-20).

Each run directory is one ``scripts/unity_v2_suite.py --seeds 11,22,33`` run (Build, EditMode and three fresh PlayMode launches). For every launch this reads the first episode of the session and records the first-step state
(the first telemetry row's ``robot_z``), whether the chassis flipped (``up_y`` below 0) or tilted past 45 degrees (``up_y`` below 0.7071 for more than 0.5 s), when it first dropped below 45 degrees and where, the
largest ``contact_count`` and robot penetration in the 2 s before it, the closest object footprint to the robot at that moment (from ``objects.jsonl`` at t = 0: the boxes and furniture do not move), which wheels were off the
floor, and the t = 0 planned corners. ``--label`` names a group of runs (``control`` or ``variant``).

    uv run --frozen python scripts/stage3_doorway_flip_repeat.py --run control=var/unity-v2/flip-c1 --run variant=var/unity-v2/flip-v1 ... --out table.json --markdown table.md
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

SEEDS = (11, 22, 33)
BELOW_45 = 0.7071
# the living-room doorway of the store_route route (the threshold at x = 3.0, z = 2.0, 1.0 m wide): the robot's first crossing, 4 s from its entry into the box
DOORWAY = (2.9, 3.8, 1.7, 2.6)
CROSSING_S = 4.0


def _footprints(trace_dir: Path) -> list[dict[str, Any]]:
    out = []
    for line in (trace_dir / "objects.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if abs(d["t"]) < 1e-9:
            out.append(d)
    return out


def _distance(point: tuple[float, float], obj: dict[str, Any]) -> float:
    c, h = obj["center"], obj["half_extents"]
    dx = max(abs(point[0] - c["x"]) - h["x"], 0.0)
    dz = max(abs(point[1] - c["z"]) - h["z"], 0.0)
    return math.hypot(dx, dz)


def run_label(run: Path) -> str:
    """The run's directory name; a suite's per-scenario directory (``var-store_route``) is named after its parent."""
    return f"{run.parent.name}/{run.name}" if run.name.startswith("var-") else run.name


def doorway_crossing(ep: list[dict[str, str]]) -> dict[str, Any] | None:
    """The robot's first crossing of the living-room doorway: when it enters the box, how fast, the smallest ``up_y``, how long a rear or a front wheel was off the floor, and how high the root rose."""
    x0, x1, z0, z1 = DOORWAY
    inside = [r for r in ep if x0 <= float(r["robot_x"]) <= x1 and z0 <= float(r["robot_z"]) <= z1]
    if not inside:
        return None
    t_in = float(inside[0]["t"])
    window = [r for r in inside if float(r["t"]) <= t_in + CROSSING_S]

    def airborne(*columns: str) -> float:
        return round(sum(1 for r in window if any(r[c] == "0" for c in columns)) * 0.02, 2)

    return {
        "enters_at_s": t_in,
        "speed_on_entry_m_s": round(float(window[0]["speed_m_s"]), 3),
        "min_up_y": round(min(float(r["up_y"]) for r in window), 3),
        "rear_wheel_airborne_s": airborne("wheel_grounded_rl", "wheel_grounded_rr"),
        "front_wheel_airborne_s": airborne("wheel_grounded_fl", "wheel_grounded_fr"),
        "root_rose_m": round(
            max(float(r["robot_y"]) for r in window) - float(window[0]["robot_y"]), 3
        ),
    }


def analyse_launch(run: Path, seed: int) -> dict[str, Any]:
    episode = run / f"seed_{seed}" / "first_in_session"
    rows = list(csv.DictReader((episode / "telemetry" / "jackal_0.csv").open(encoding="utf-8")))
    ep = [r for r in rows if float(r["t"]) >= -1e-9]
    ups = [float(r["up_y"]) for r in ep]
    below = [i for i, u in enumerate(ups) if u < BELOW_45]
    result: dict[str, Any] = {
        "seed": seed,
        "first_step_robot_z": float(rows[0]["robot_z"]),
        "min_up_y": round(min(ups), 4),
        "flipped": min(ups) < 0,
        "steps_below_45_degrees": len(below),
        "tilted_past_45_degrees": len(below) > 25,
        "arrived": None,
    }
    corners: list[list[float]] = []
    for line in (episode / "trace" / "navtrace.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if abs(d["t"]) < 1e-9:
            corners = [[round(c["x"], 3), round(c["z"], 3)] for c in d["corners"]]
            break
    result["planned_corners_at_t0"] = corners
    result["doorway_crossing"] = doorway_crossing(ep)
    if below:
        first = below[0]
        r = ep[first]
        point = (float(r["robot_x"]), float(r["robot_z"]))
        window = [x for x in ep[max(0, first - 100) : first + 1]]
        nearest = min(
            _footprints(episode / "trace"), key=lambda o: _distance(point, o), default=None
        )
        result.update(
            {
                "first_below_45_at_s": float(r["t"]),
                "first_below_45_at_xz": [round(point[0], 3), round(point[1], 3)],
                "max_contact_count_2s_before": max(int(float(x["contact_count"])) for x in window),
                "max_robot_penetration_m_2s_before": max(
                    float(x["robot_max_pen_m"] or 0.0) for x in window
                ),
                "wheels_grounded_at_that_step_fl_fr_rl_rr": [
                    int(float(r[k]))
                    for k in (
                        "wheel_grounded_fl",
                        "wheel_grounded_fr",
                        "wheel_grounded_rl",
                        "wheel_grounded_rr",
                    )
                ],
                "nearest_object_then": None
                if nearest is None
                else {
                    "id": nearest["id"],
                    "distance_m": round(_distance(point, nearest), 3),
                },
            }
        )
    return result


def summarise(groups: dict[str, list[Path]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, runs in groups.items():
        entries: list[dict[str, Any]] = []
        for run in runs:
            launches = [analyse_launch(run, s) for s in SEEDS]
            entries.append({"run": run_label(run), "launches": launches})
        flat = [launch for e in entries for launch in e["launches"]]
        out[label] = {
            "runs": entries,
            "launches": len(flat),
            "flipped_launches": sum(1 for x in flat if x["flipped"]),
            "distinct_first_step_states": len({x["first_step_robot_z"] for x in flat}),
            "runs_with_a_flip": sum(1 for e in entries if any(x["flipped"] for x in e["launches"])),
        }
    return out


def markdown(summary: dict[str, Any]) -> str:
    lines = [
        "| group | run | first-step state (robot_z of row 0) | living doorway: min up_y | rear wheel off the floor | root rose | flipped (of 3 launches) | first below 45 degrees | where | contacts in the 2 s before | wheels grounded fl fr rl rr | nearest object |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, group in summary.items():
        for e in group["runs"]:
            first = e["launches"][0]
            states = sorted({x["first_step_robot_z"] for x in e["launches"]})
            flips = sum(1 for x in e["launches"] if x["flipped"])
            where = (
                f"{first['first_below_45_at_s']:.2f} s" if "first_below_45_at_s" in first else "-"
            )
            xz = first.get("first_below_45_at_xz")
            near = first.get("nearest_object_then")
            door = first.get("doorway_crossing")
            lines.append(
                f"| {label} | `{e['run']}` | {', '.join(str(s) for s in states)} | "
                f"{'-' if door is None else door['min_up_y']} | "
                f"{'-' if door is None else f'{door["rear_wheel_airborne_s"]:.2f} s'} | "
                f"{'-' if door is None else f'{door["root_rose_m"] * 100:.1f} cm'} | {flips} | {where} | "
                f"{'-' if xz is None else f'({xz[0]:.2f}, {xz[1]:.2f})'} | "
                f"{first.get('max_contact_count_2s_before', '-')} (penetration {first.get('max_robot_penetration_m_2s_before', 0.0):.4f} m) | "
                f"{first.get('wheels_grounded_at_that_step_fl_fr_rl_rr', '-')} | "
                f"{'-' if near is None else f'{near["id"]} at {near["distance_m"]:.3f} m'} |"
            )
    lines.append("")
    for label, group in summary.items():
        lines.append(
            f"{label}: {group['flipped_launches']} of {group['launches']} launches flipped, in {group['runs_with_a_flip']} of {len(group['runs'])} runs; {group['distinct_first_step_states']} distinct first-step states."
        )
    return "\n".join(lines) + "\n"


CROSSING_COLUMNS = (
    "t",
    "robot_x",
    "robot_y",
    "robot_z",
    "robot_yaw_deg",
    "up_y",
    "speed_m_s",
    "wheel_grounded_fl",
    "wheel_grounded_fr",
    "wheel_grounded_rl",
    "wheel_grounded_rr",
)


def crossing_csv(groups: dict[str, list[Path]], path: Path) -> int:
    """The first episode of seed 11 of every run, 0.3 s before the robot enters the doorway box to 2.5 s after, every 0.04 s: the evidence behind the crossing numbers."""
    lines = ["group,run," + ",".join(CROSSING_COLUMNS)]
    count = 0
    for label, runs in groups.items():
        for run in runs:
            tel = run / "seed_11" / "first_in_session" / "telemetry" / "jackal_0.csv"
            rows = [r for r in csv.DictReader(tel.open(encoding="utf-8")) if float(r["t"]) >= -1e-9]
            crossing = doorway_crossing(rows)
            if crossing is None:
                continue
            t0 = crossing["enters_at_s"]
            for i, r in enumerate(rows):
                if t0 - 0.3 <= float(r["t"]) <= t0 + 2.5 and i % 2 == 0:
                    lines.append(
                        f"{label},{run_label(run)},{','.join(r[c] for c in CROSSING_COLUMNS)}"
                    )
                    count += 1
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", action="append", required=True, help="LABEL=run directory")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--crossing-csv", type=Path)
    args = parser.parse_args(argv)
    groups: dict[str, list[Path]] = {}
    for item in args.run:
        label, _, path = item.partition("=")
        groups.setdefault(label, []).append(Path(path))
    summary = summarise(groups)
    args.out.write_text(
        json.dumps({"schema_version": "1.0", "groups": summary}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if args.markdown:
        args.markdown.write_text(markdown(summary), encoding="utf-8", newline="\n")
    if args.crossing_csv:
        crossing_csv(groups, args.crossing_csv)
    print(json.dumps({"out": str(args.out), "groups": list(summary)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
