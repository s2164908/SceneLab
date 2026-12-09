"""X4: a benign control reaches its goal only within 0.25 m of the goal POSITION (caps 5-7)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.verify_v3.predicates import PredicateInputs, derive_control_outcome
from scenelab.verify_v3.telemetry import Telemetry

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"


def _walk(tmp: Path, *, end_x: float, end_z: float, steps: int = 100) -> Telemetry:
    lines = [HEADER]
    for k in range(1, steps + 1):
        f = k / steps
        x, z = end_x * f, end_z * f
        lines.append(
            f"{k},{k * 0.02:.2f},humanoid,pelvis,dynamic_actor,{x},0.9,{z},"
            f"{end_x / (steps * 0.02)},0,{end_z / (steps * 0.02)},0,0,0,active"
        )
    path = tmp / "actors.csv"
    path.write_text("\n".join(lines) + "\n")
    return Telemetry.parse(path)


def _inputs(tmp: Path, capability: int, telemetry: Telemetry, **metrics) -> PredicateInputs:
    return PredicateInputs(
        task_id="t",
        capability=capability,
        truth={},
        metrics=metrics,
        telemetry=telemetry,
        goal={"command": {"kind": "straight", "distance_m": 30.0, "speed_m_s": 1.2}},
        scene={
            "actors": [
                {
                    "actor_id": "humanoid",
                    "actor_kind": "humanoid",
                    "pose": {"position": {"x": 0.0, "y": 0.9, "z": 0.0}, "yaw_deg": 0.0},
                }
            ]
        },
    )


@pytest.mark.parametrize("capability", [5, 6])
def test_reaching_the_goal_point_is_reached_goal(tmp_path: Path, capability: int) -> None:
    inputs = _inputs(tmp_path, capability, _walk(tmp_path, end_x=0.0, end_z=29.9))
    assert derive_control_outcome(inputs) == "REACHED_GOAL"


def test_displacement_in_another_direction_is_not_the_goal(tmp_path: Path) -> None:
    sideways = _walk(tmp_path, end_x=30.0, end_z=0.0)
    inputs = _inputs(tmp_path, 5, sideways, control_goal_distance_m=0.0, control_completed=True)
    assert derive_control_outcome(inputs) is None


def test_stopping_short_of_the_radius_is_not_the_goal(tmp_path: Path) -> None:
    short = _walk(tmp_path, end_x=0.0, end_z=29.6)  # 0.4 m short
    assert derive_control_outcome(_inputs(tmp_path, 6, short)) is None


def test_unity_flags_and_speed_do_not_reach_the_goal(tmp_path: Path) -> None:
    short = _walk(tmp_path, end_x=0.0, end_z=20.0)
    inputs = _inputs(
        tmp_path,
        5,
        short,
        control_goal_distance_m=0.0,
        control_completed=True,
        control_speed_m_s=1.2,
        commanded_speed_m_s=1.2,
    )
    assert derive_control_outcome(inputs) is None


def test_without_a_goal_or_telemetry_the_control_is_undecided(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path, 5, _walk(tmp_path, end_x=0.0, end_z=30.0))
    assert derive_control_outcome(PredicateInputs(**{**inputs.__dict__, "goal": None})) is None
    assert derive_control_outcome(PredicateInputs(**{**inputs.__dict__, "telemetry": None})) is None
