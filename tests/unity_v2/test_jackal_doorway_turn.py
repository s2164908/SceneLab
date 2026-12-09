"""S3-B25 / S3-B33 observation: the doorway-turn grid's table (``scripts/stage3_jackal_doorway_turn.py``) on synthetic launches whose answers are known."""

from __future__ import annotations

import json
import runpy
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "stage3_jackal_doorway_turn.py"


def _cell(
    height: float, distance: float, flipped: bool, min_up: float, rear_steps: int
) -> dict[str, Any]:
    return {
        "threshold_height_m": height,
        "corner_distance_past_the_far_edge_m": distance,
        "rotation_start_distance_from_the_far_edge_m": distance + 0.02,
        "steps": 300,
        "arrived": not flipped,
        "min_up_y": min_up,
        "min_up_y_at_s": 5.0,
        "tilted_past_45_degrees_for_more_than_0_5_s": flipped,
        "flipped": flipped,
        "steps_below_45_degrees": 40 if flipped else 0,
        "min_grounded_wheels": 2 if rear_steps else 4,
        "steps_with_an_airborne_wheel": rear_steps,
        "steps_with_a_rear_wheel_airborne": rear_steps,
        "rotating_steps": 100,
        "rotation_first_s": 4.0,
        "rotation_end_s": 6.0,
        "max_yaw_rate_deg_per_s": 40.0,
    }


def test_the_table_counts_flips_per_cell_over_the_launches_and_keeps_the_worst_values(
    tmp_path: Path,
) -> None:
    module = runpy.run_path(str(SCRIPT))
    dirs = []
    for launch in range(3):
        cells = []
        for height in (0.0, 0.03):
            for distance in (0.1, 0.4):
                bad = height > 0 and distance == 0.1
                # the 3 cm threshold with the corner 0.1 m past it flips in two of the three launches
                flipped = bad and launch < 2
                cells.append(
                    _cell(
                        height,
                        distance,
                        flipped,
                        -0.4 if flipped else (0.8 if bad else 1.0),
                        60 if bad else 0,
                    )
                )
        directory = tmp_path / f"L{launch}"
        directory.mkdir()
        (directory / "jackal_doorway_turn.json").write_text(
            json.dumps({"cells": cells}), encoding="utf-8"
        )
        dirs.append(directory)
    rows = module["summarise"]([module["load_launch"](d) for d in dirs])
    by_key = {
        (r["threshold_height_m"], r["corner_distance_past_the_far_edge_m"]): r
        for r in rows
        if r["floor"] == "box"
    }
    hot = by_key[(0.03, 0.1)]
    assert (
        hot["flipped_launches"] == 2 and hot["min_up_y"] == -0.4 and hot["min_grounded_wheels"] == 2
    )
    assert hot["longest_rear_wheel_airborne_s"] == 1.2 and hot["rotation_duration_s"] == 2.0
    for key in ((0.0, 0.1), (0.0, 0.4), (0.03, 0.4)):
        assert by_key[key]["flipped_launches"] == 0 and by_key[key]["min_up_y"] == 1.0
    table = module["markdown"](rows)
    assert "none (bare floor)" in table and "3.0 cm" in table and table.count("\n") == len(rows) + 2
    out = tmp_path / "table.json"
    args = ["--out", str(out), "--markdown", str(tmp_path / "table.md")]
    for d in dirs:
        args += ["--launch", str(d)]
    assert module["main"](args) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["cells"][0]["launches"] == 3
