from __future__ import annotations

from pathlib import Path

from scenelab.verify_v3.predicates import PredicateInputs, _flight_metrics
from scenelab.verify_v3.telemetry import Telemetry


def _inputs(tmp_path: Path, airborne_frames: set[int]) -> PredicateInputs:
    lines = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 101):
        t = round(frame * 0.02 - 0.5, 2)
        lift = 0.1 if frame in airborne_frames else 0.0
        for part in ("foot_l", "foot_r"):
            lines.append(
                f"{frame},{t},humanoid,{part},dynamic_actor,0,{0.05 + lift},{t},0,0,3,0,0,0,active"
            )
    path = tmp_path / "actors.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return PredicateInputs(
        task_id="c3",
        capability=3,
        truth={},
        metrics={},
        telemetry=Telemetry.parse(path),
        scene={"actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}]},
    )


def test_flight_time_is_reported_from_both_feet_leaving_the_ground(tmp_path: Path) -> None:
    metrics = _flight_metrics(_inputs(tmp_path, {60, 61, 62, 63, 64}))
    assert metrics is not None
    assert metrics["flight_time_s"] == 0.1
    assert metrics["flight_longest_s"] == 0.1


def test_a_run_that_never_leaves_the_ground_has_no_flight(tmp_path: Path) -> None:
    assert _flight_metrics(_inputs(tmp_path, set())) == {
        "flight_time_s": 0.0,
        "flight_longest_s": 0.0,
    }
