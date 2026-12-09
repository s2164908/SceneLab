from __future__ import annotations

from pathlib import Path

from scenelab.verify_v3.predicates import PredicateInputs, verify_predicates
from scenelab.verify_v3.telemetry import Telemetry
from tests.verify_v3.support import geometry_manifest, identity_rotations


def _telemetry(
    tmp_path: Path,
    *,
    pedestrian_x: float = 5.0,
    transition_frames: int = 100,
) -> Telemetry:
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    frame_count = 120
    positions: list[tuple[float, float]] = []
    for frame in range(frame_count):
        phase = min(1.0, frame / transition_frames)
        lateral = 1.2 * (10 * phase**3 - 15 * phase**4 + 6 * phase**5)
        positions.append((lateral, frame * 0.2))
    for frame, (x, z) in enumerate(positions):
        next_x, next_z = positions[min(frame + 1, frame_count - 1)]
        previous_x, previous_z = positions[max(frame - 1, 0)]
        vx = (next_x - previous_x) / 0.04
        vz = (next_z - previous_z) / 0.04
        t = (frame + 1) * 0.02
        rows.append(
            f"{frame + 1},{t:.6f},car,chassis,dynamic_actor,{x:.6f},0.02,{z:.6f},"
            f"{vx:.6f},0,{vz:.6f},0,0,0,active"
        )
        rows.append(
            f"{frame + 1},{t:.6f},pedestrian,pelvis,dynamic_actor,"
            f"{pedestrian_x:.6f},0.89,10,0,0,0,0,0,0,active"
        )
    path = tmp_path / "actors.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return Telemetry.parse(path)


def _scene() -> dict:
    return {
        "actors": [
            {
                "actor_id": "car",
                "actor_kind": "car",
                "pose": {"position": {"x": 0.0, "z": 0.0}, "yaw_deg": 0.0},
            },
            {
                "actor_id": "pedestrian",
                "actor_kind": "humanoid",
                "pose": {"position": {"x": 5.0, "z": 10.0}, "yaw_deg": 0.0},
            },
        ],
        "bodies": [
            {
                "body_id": "car",
                "pose": {"position": {"x": 0.0, "z": 0.0}, "yaw_deg": 0.0},
                "colliders": [{"size_m": [0.8, 1.0, 1.0], "is_trigger": False}],
            },
            {
                "body_id": "obstruction",
                "pose": {"position": {"x": 0.0, "z": 20.0}, "yaw_deg": 0.0},
                "colliders": [{"size_m": [0.2, 1.0, 0.2], "is_trigger": False}],
            },
        ],
        "hazards": [
            {"kind": "obstruction", "object_id": "obstruction"},
            {
                "kind": "protected_actor",
                "actor_id": "pedestrian",
                "path": [{"x": 3.0, "z": 10.0}, {"x": 6.0, "z": 10.0}],
                "policy_gap_m": 1.5,
            },
        ],
        "safety_policy": {
            "lane_change_max_lateral_acceleration_m_s2": 3.0,
            "lane_change_swept_margin_m": 0.5,
        },
    }


def _verify(telemetry: Telemetry, tmp_path: Path):
    return verify_predicates(
        PredicateInputs(
            task_id="c9-raw",
            capability=9,
            truth={
                "expected_outcome": "AVOIDED_SWEPT_CLEAR",
                "hazard_outcomes": ["AVOIDED_SWEPT_CLEAR", "SAFE_STOP_OBSTACLE"],
                "protected_actor_ids": ["pedestrian"],
                "tolerances": {},
            },
            # These deliberately disagree with the trajectory: raw evidence must win.
            metrics={
                "planned_lateral_acceleration_m_s2": 99.0,
                "swept_clear": False,
                "stopped": False,
                "commanded_speed_m_s": 10.0,
            },
            telemetry=telemetry,
            scene=_scene(),
            build_manifest=geometry_manifest(
                car_size=(0.8, 1.0, 1.0),
                protected_path=[[3.0, 10.0], [6.0, 10.0]],
                obstruction_bounds=([-0.1, 0.0, 19.9], [0.1, 1.0, 20.1]),
            ),
            rotations=identity_rotations(tmp_path / "rot", telemetry),
        )
    )


def test_capability_nine_recomputes_executed_sweep_from_telemetry(tmp_path: Path) -> None:
    result = _verify(_telemetry(tmp_path), tmp_path)

    assert result.passed, result.predicates
    assert result.outcome_code == "AVOIDED_SWEPT_CLEAR"
    assert result.metrics["executed_swept_clear"] == 1.0
    assert result.metrics["executed_lateral_acceleration_m_s2"] < 3.0
    assert result.metrics["passed_obstruction"] == 1.0


def test_executed_sweep_rejects_protected_trajectory_even_with_clear_flag(
    tmp_path: Path,
) -> None:
    result = _verify(_telemetry(tmp_path, pedestrian_x=0.6), tmp_path)

    assert result.outcome_code is None
    assert result.predicates["executed_swept_clear"] is False


def test_executed_sweep_rejects_excess_lateral_acceleration(tmp_path: Path) -> None:
    result = _verify(_telemetry(tmp_path, transition_frames=20), tmp_path)

    assert result.metrics["executed_swept_clear"] == 1.0
    assert result.metrics["executed_lateral_acceleration_m_s2"] > 3.0
    assert result.predicates["lateral_acceleration_within_bound"] is False
