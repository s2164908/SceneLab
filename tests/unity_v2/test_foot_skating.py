"""S3-B26 T9: the foot-skating analysis (``scripts/stage3_foot_skating.py``) on synthetic gaits whose ratio is known.

The diagnostic ``FootSkating_OnAStraightWalk`` writes one line per step with the positions a definition could need; the script computes DM4a (the share of steps with a foot's horizontal speed above 0.5 m/s while its
height above its resting height is below 0.05 m) for every reading of the definition. These traces are built so that each reading's answer is known: a foot that is planted while the body moves and
travels only while it is lifted does not skate; a foot that slides while low skates in every step; a resting height read at a lifted first step counts everything as contact.
"""

from __future__ import annotations

import csv
import json
import runpy
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "stage3_foot_skating.py"
STEP = 0.02
FOOT_COLUMNS = [
    "cap_mid_x",
    "cap_mid_z",
    "sole_y",
    "ankle_x",
    "ankle_y",
    "ankle_z",
    "toe_x",
    "toe_y",
    "toe_z",
]
HEADER = ["step", "agent_speed_m_s", "agent_x", "agent_z"] + [
    f"{s}_{c}" for s in ("l", "r") for c in FOOT_COLUMNS
]
LOW, HIGH = 0.01, 0.12


def _foot(x: float, y: float, with_toe: bool = True) -> list[Any]:
    toe = [x, y, 0.0] if with_toe else ["", "", ""]
    return [x, 0.0, y, x, y, 0.0, *toe]


def _write(
    path: Path, feet: list[list[tuple[float, float]]], agent_speed: float, with_toe: bool = True
) -> Path:
    """feet[side][step] = (x, height); the agent walks along z at agent_speed."""
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(HEADER)
        for i in range(len(feet[0])):
            writer.writerow(
                [
                    i,
                    agent_speed,
                    0.0,
                    i * STEP * agent_speed,
                    *_foot(*feet[0][i], with_toe),
                    *_foot(*feet[1][i], with_toe),
                ]
            )
    return path


def _gait(steps: int, planted_world: bool) -> list[tuple[float, float]]:
    """One foot: planted for 20 steps (world speed 0 when planted_world, else sliding at 1 m/s), lifted and carried forward for 10 steps at HIGH, then lowered."""
    x, out = 0.0, []
    for i in range(steps):
        phase = i % 32
        if phase < 20:
            if not planted_world:
                x += 1.0 * STEP
            out.append((x, LOW))
        elif phase == 20:
            out.append((x, HIGH))  # lifted without moving
        elif phase < 31:
            x += 0.05  # 2.5 m/s while lifted
            out.append((x, HIGH))
        else:
            out.append((x, LOW))  # lowered without moving
    return out


def _run(trace: Path, tmp_path: Path) -> dict[str, Any]:
    out = tmp_path / "foot_skating.json"
    main = runpy.run_path(str(SCRIPT))["main"]
    assert main(["--trace", str(trace), "--out", str(out)]) == 0
    result: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return result["traces"][0]


def test_a_planted_foot_that_travels_only_while_lifted_does_not_skate(tmp_path: Path) -> None:
    feet = [_gait(320, True), _gait(320, True)]
    analysis = _run(_write(tmp_path / "ideal.csv", feet, 1.0), tmp_path)
    assert analysis["drive_speed_m_s"] == 1.0
    assert analysis["primary_ratio"] == 0.0 and analysis["primary_below_t9_limit"] is True
    for key in (
        "capsule_middle_sole|lowest_height|moving_steps",
        "ankle_bone|lowest_height|steady_steps",
    ):
        assert analysis["readings"][key]["ratio"] == 0.0, key


def test_a_foot_that_slides_while_low_skates_in_every_step(tmp_path: Path) -> None:
    feet = [_gait(320, False), _gait(320, False)]
    analysis = _run(_write(tmp_path / "slide.csv", feet, 1.0), tmp_path)
    # Sliding at 1 m/s (above 0.5) while low: the 20 planted steps of a 32-step cycle skate, the lifted ones are above the contact height.
    ratio = analysis["primary_ratio"]
    assert 0.55 < ratio < 0.70 and analysis["primary_below_t9_limit"] is False
    grid = analysis["threshold_grid_for_the_primary_reading"]
    assert (
        grid["speed_1.0_height_0.05"] < grid["speed_0.25_height_0.05"]
        or grid["speed_1.0_height_0.05"] == grid["speed_0.25_height_0.05"]
    )
    assert analysis["readings"]["toe_bone|lowest_height|moving_steps"]["left_foot_steps"] > 0


def test_a_resting_height_read_at_a_lifted_first_step_counts_everything_as_contact(
    tmp_path: Path,
) -> None:
    gait = _gait(320, True)
    lifted_first = [(0.0, HIGH), *gait[1:]]
    analysis = _run(_write(tmp_path / "lifted.csv", [lifted_first, lifted_first], 1.0), tmp_path)
    planted = analysis["readings"]["toe_bone|lowest_height|steady_steps"]["ratio"]
    first = analysis["readings"]["toe_bone|first_step|steady_steps"]["ratio"]
    assert planted == 0.0
    assert (
        first is not None and first > 0.2
    )  # the swing phases now count as contact and travel at 2.5 m/s


def test_a_trace_without_a_toe_bone_still_gives_the_other_readings(tmp_path: Path) -> None:
    feet = [_gait(320, True), _gait(320, True)]
    analysis = _run(_write(tmp_path / "notoe.csv", feet, 1.0, with_toe=False), tmp_path)
    assert not any(key.startswith("toe_bone") for key in analysis["readings"])
    assert analysis["primary_ratio"] is None
    assert analysis["readings"]["capsule_middle_sole|lowest_height|steady_steps"]["ratio"] == 0.0


FEET_HEADER = [
    "step",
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
]


def _write_feet(
    path: Path,
    feet: list[list[tuple[float, float]]],
    speed: float,
    floor: float = 0.0,
    pre_roll: int = 20,
    no_floor_from: int | None = None,
    still_steps: int = 0,
) -> Path:
    """An episode's feet side file: ``pre_roll`` rows before t = 0 with the robot still, then the gait; the toe bones are ``floor`` + the gait's height."""
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(FEET_HEADER)
        for k in range(pre_roll):
            writer.writerow(
                [k, round((k - pre_roll) * STEP, 6), 0.0]
                + [0.0, floor + LOW, 0.0] * 2
                + [floor, floor]
            )
        for i in range(len(feet[0])):
            k = pre_roll + i
            floor_cells = (
                ["", ""] if no_floor_from is not None and i >= no_floor_from else [floor, floor]
            )
            writer.writerow(
                [
                    k,
                    round(i * STEP, 6),
                    0.0 if i < still_steps else speed,
                    feet[0][i][0],
                    floor + feet[0][i][1],
                    0.0,
                    feet[1][i][0],
                    floor + feet[1][i][1],
                    0.0,
                    *floor_cells,
                ]
            )
    return path


def _episode(path: Path, tmp_path: Path) -> dict[str, Any]:
    out = tmp_path / "dm4a_episodes.json"
    main = runpy.run_path(str(SCRIPT))["main"]
    assert main(["--feet", str(path), "--out", str(out)]) == 0
    result: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return result["episodes"][0]


def test_an_episodes_planted_feet_do_not_skate_and_sliding_feet_do_on_a_floor_that_is_not_at_zero(
    tmp_path: Path,
) -> None:
    ideal = _episode(
        _write_feet(tmp_path / "ideal.csv", [_gait(320, True), _gait(320, True)], 1.0, floor=0.4),
        tmp_path,
    )
    assert ideal["ratio"] == 0.0 and ideal["drive_speed_m_s"] == 1.0
    assert ideal["resting_height_above_floor_m"] == [
        LOW,
        LOW,
    ]  # heights are above the floor under the foot
    slide = _episode(
        _write_feet(tmp_path / "slide.csv", [_gait(320, False), _gait(320, False)], 1.0, floor=0.4),
        tmp_path,
    )
    assert 0.55 < slide["ratio"] < 0.70
    assert (
        slide["steps"] == 320 - 1 or slide["steps"] == 320
    )  # only the episode rows (t >= 0), not the pre-roll
    assert slide["skating_steps"] > 0 and slide["left_foot_steps"] > 0


def test_the_whole_walk_reading_is_the_t9_primary_reading_and_the_adopted_one_is_the_default(
    tmp_path: Path,
) -> None:
    """The episode function reads the steady-steps minimum by default (the operator's definition, DEC-42) and returns the whole-walk minimum next to it; the whole-walk one reproduces the T9 primary ratio of a straight-walk trace exactly."""
    module = runpy.run_path(str(SCRIPT))
    feet = [_gait(320, False), _gait(320, False)]
    trace = _write(tmp_path / "walk.csv", feet, 1.0)
    analysis = module["analyse"](trace, STEP)
    episode = module["episode_dm4a_of_trace"](module["load_trace"](trace), STEP)
    assert episode["rest_over"] == "steady" and episode["alternative"]["rest_over"] == "episode"
    assert episode["alternative"]["ratio"] == analysis["primary_ratio"]
    assert analysis["adopted"]["ratio"] == episode["ratio"]
    assert analysis["adopted"]["below_t9_limit"] is (episode["ratio"] < 0.10)


def test_a_resting_height_reached_only_before_the_steady_steps_makes_the_two_readings_differ(
    tmp_path: Path,
) -> None:
    """A foot that is lower at the walk's start (the robot still) than at any steady step: the adopted rest is the planted height, the whole-walk rest is that low height, and the adopted reading counts more steps."""
    gait = [(0.0, 0.0)] * 5 + _gait(
        315, False
    )  # the toe starts lower than ever again, while the robot is still
    path = _write_feet(tmp_path / "start.csv", [gait, gait], 1.0, still_steps=5)
    episode = _episode(path, tmp_path)
    assert episode["rest_over"] == "steady"
    assert episode["resting_height_above_floor_m"] == [LOW, LOW]
    assert episode["alternative"]["resting_height_above_floor_m"] == [0.0, 0.0]
    assert episode["ratio"] >= episode["alternative"]["ratio"]


def test_an_episode_without_toe_columns_or_without_floor_readings_gives_no_ratio_not_zero(
    tmp_path: Path,
) -> None:
    path = _write_feet(
        tmp_path / "nofloor.csv", [_gait(64, True), _gait(64, True)], 1.0, no_floor_from=0
    )
    assert _episode(path, tmp_path)["ratio"] is None
    module = runpy.run_path(str(SCRIPT))
    result = module["episode_dm4a"]({"t": [0.0], "speed_m_s": [1.0]}, STEP)
    assert result["ratio"] is None and "lacks" in result["reason"]
