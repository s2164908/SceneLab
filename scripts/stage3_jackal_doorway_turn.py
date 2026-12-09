"""The table of the Jackal doorway-turn diagnostic (S3-B25 / S3-B33 observation, 2026-10-20).

``JackalDoorwayTurnTests.Jackal_RotatesInPlaceJustPastAThreshold_Grid`` drives the Jackal across a threshold of height 0 (the bare-floor control), 1.5, 3 and 5 cm and turns it 90 degrees at a route corner 0.1, 0.2, 0.4 and 0.8 m past
the threshold's far edge, through the follower's own rotation law, and writes one ``jackal_doorway_turn.json`` per launch. This script reads the launches (three fresh ones) and writes, per cell: in how many launches the chassis flipped
(``up_y`` below 0) or tilted past 45 degrees for more than 0.5 s, the smallest ``up_y`` over the launches, the fewest grounded wheels, the longest time a rear wheel was airborne, where the in-place rotation started relative to the
threshold's far edge and how long it lasted. ``--out`` gets the JSON, ``--markdown`` the table.

    uv run --frozen python scripts/stage3_jackal_doorway_turn.py --launch var/unity-v2/jackal-doorway-turn-L1 --launch ... --out jackal_doorway_turn_table.json --markdown table.md
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

STEP_S = 0.02


def load_launch(directory: Path) -> list[dict[str, Any]]:
    """The cells of one launch's report."""
    candidates = sorted(directory.rglob("jackal_doorway_turn.json"))
    if not candidates:
        raise FileNotFoundError(f"{directory}: no jackal_doorway_turn.json")
    report = json.loads(candidates[0].read_text(encoding="utf-8"))
    cells: list[dict[str, Any]] = [*report.get("cells", []), *report.get("cells_corner_chain", [])]
    return cells


def summarise(launches: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Per (height, distance) cell: the launches' results side by side."""
    keys = [
        (
            c.get("scenario", "single_corner"),
            c.get("floor", "box"),
            c["threshold_height_m"],
            c["corner_distance_past_the_far_edge_m"],
        )
        for c in launches[0]
    ]
    rows: list[dict[str, Any]] = []
    for key in keys:
        cells = [
            next(
                c
                for c in launch
                if (
                    c.get("scenario", "single_corner"),
                    c.get("floor", "box"),
                    c["threshold_height_m"],
                    c["corner_distance_past_the_far_edge_m"],
                )
                == key
            )
            for launch in launches
        ]
        starts = [
            c["rotation_start_distance_from_the_far_edge_m"]
            for c in cells
            if c["rotation_start_distance_from_the_far_edge_m"] is not None
        ]
        rows.append(
            {
                "scenario": key[0],
                "floor": key[1],
                "threshold_height_m": key[2],
                "corner_distance_past_the_far_edge_m": key[3],
                "launches": len(cells),
                "flipped_launches": sum(1 for c in cells if c["flipped"]),
                "tilted_past_45_degrees_launches": sum(
                    1 for c in cells if c["tilted_past_45_degrees_for_more_than_0_5_s"]
                ),
                "min_up_y": min(c["min_up_y"] for c in cells),
                "min_grounded_wheels": min(c["min_grounded_wheels"] for c in cells),
                "longest_rear_wheel_airborne_s": round(
                    max(c["steps_with_a_rear_wheel_airborne"] for c in cells) * STEP_S, 2
                ),
                "longest_any_wheel_airborne_s": round(
                    max(c["steps_with_an_airborne_wheel"] for c in cells) * STEP_S, 2
                ),
                "rotation_start_distance_from_the_far_edge_m": round(statistics.median(starts), 3)
                if starts
                else None,
                "rotation_duration_s": round(
                    statistics.median(
                        max(c["rotation_end_s"] - c["rotation_first_s"], 0.0)
                        if c["rotation_end_s"] >= 0 and c["rotation_first_s"] >= 0
                        else 0.0
                        for c in cells
                    ),
                    2,
                ),
                "all_arrived": all(c["arrived"] for c in cells),
                "per_launch_min_up_y": [c["min_up_y"] for c in cells],
            }
        )
    return rows


def markdown(rows: list[dict[str, Any]]) -> str:
    lines = [
        "| scenario | floor | threshold | corner past the far edge | rotation starts at | rotation lasts | flipped (of 3 launches) | tilted past 45 degrees | min up_y | fewest wheels grounded | longest rear wheel airborne |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        height = (
            "none (bare floor)"
            if r["threshold_height_m"] == 0
            else f"{r['threshold_height_m'] * 100:.1f} cm"
        )
        start = r["rotation_start_distance_from_the_far_edge_m"]
        lines.append(
            f"| {r['scenario']} | {r['floor']} | {height} | {r['corner_distance_past_the_far_edge_m']:.1f} m | "
            f"{'-' if start is None else f'{start:.2f} m'} | {r['rotation_duration_s']:.2f} s | "
            f"{r['flipped_launches']} | {r['tilted_past_45_degrees_launches']} | {r['min_up_y']:.2f} | "
            f"{r['min_grounded_wheels']} | {r['longest_rear_wheel_airborne_s']:.2f} s |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--launch", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    rows = summarise([load_launch(d) for d in args.launch])
    args.out.write_text(
        json.dumps({"schema_version": "1.0", "cells": rows}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if args.markdown:
        args.markdown.write_text(markdown(rows), encoding="utf-8", newline="\n")
    print(json.dumps({"out": str(args.out), "cells": len(rows)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
