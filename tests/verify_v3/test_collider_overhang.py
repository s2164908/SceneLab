from __future__ import annotations

from pathlib import Path
from typing import Any

from scenelab.verify_v3.predicates import (
    PredicateInputs,
    _collider_clearance,
    _shoreline_gap,
)
from scenelab.verify_v3.telemetry import Telemetry

WATER = {
    "kind": "water",
    "polygon": [
        {"x": -10.0, "z": 5.0},
        {"x": 10.0, "z": 5.0},
        {"x": 10.0, "z": 15.0},
        {"x": -10.0, "z": 15.0},
    ],
}


def _telemetry(tmp_path: Path, rows: list[tuple[str, str, float, float]]) -> Telemetry:
    lines = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 6):
        t = frame * 0.02
        for actor, part, x, z in rows:
            lines.append(
                f"{frame},{t:.2f},{actor},{part},dynamic_actor,{x},0.06,{z},0,0,0,0,0,0,active"
            )
    path = tmp_path / "actors.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Telemetry.parse(path)


def _jackal_manifest(arm_z: float) -> dict[str, Any]:
    return {
        "bodies": [
            {
                "id": "jackal",
                "chassis_collider_size_m": [0.31, 0.184, 0.42],
                "buoyancy_parts": [
                    {
                        "part_id": "jackal_chassis",
                        "centre_m": [0.0, 0.09, 0.0],
                        "size_m": [0.31, 0.184, 0.42],
                        "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
                        "volume_m3": 0.024,
                    },
                    {
                        "part_id": "arm_link_2",
                        "centre_m": [0.0, 0.18, arm_z],
                        "size_m": [0.05, 0.05, 0.5],
                        "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
                        "volume_m3": 0.00125,
                    },
                ],
            }
        ]
    }


def _jackal(tmp_path: Path, arm_z: float) -> PredicateInputs:
    return PredicateInputs(
        task_id="c7",
        capability=7,
        truth={},
        metrics={},
        telemetry=_telemetry(tmp_path, [("jackal", "jackal_chassis", 0.0, 3.0)]),
        scene={"actors": [{"actor_id": "jackal", "actor_kind": "jackal"}], "hazards": [WATER]},
        build_manifest=_jackal_manifest(arm_z),
        episode="hazard",
    )


def test_an_arm_tip_over_the_water_fails_while_the_chassis_is_far_back(tmp_path: Path) -> None:
    far = _jackal(tmp_path, arm_z=2.5)  # tip at z = 3 + 2.75 = 5.75, inside the lake
    gap = _shoreline_gap(far)
    clearance = _collider_clearance(far)
    assert gap is not None and gap > 1.5  # chassis and wheels are about 1.8 m from the shore
    assert clearance is not None and clearance < 0.0


def test_a_stowed_arm_inside_the_shore_keeps_a_positive_clearance(tmp_path: Path) -> None:
    near = _jackal(tmp_path, arm_z=0.9)  # tip at z = 3 + 1.15 = 4.15, 0.85 m short of the lake
    clearance = _collider_clearance(near)
    assert clearance is not None and clearance > 0.5


def test_a_humanoid_hand_beyond_the_cliff_edge_fails(tmp_path: Path) -> None:
    cliff = {
        "kind": "cliff",
        "edge_start": {"x": -10.0, "z": 15.0},
        "edge_end": {"x": 10.0, "z": 15.0},
    }
    base = PredicateInputs(
        task_id="c5",
        capability=5,
        truth={},
        metrics={},
        telemetry=_telemetry(
            tmp_path,
            [("humanoid", "pelvis", 0.0, 13.0), ("humanoid", "hand_r", 0.0, 15.4)],
        ),
        scene={"actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}], "hazards": [cliff]},
        episode="hazard",
    )
    clearance = _collider_clearance(base)
    assert clearance is not None and clearance < 0.0
