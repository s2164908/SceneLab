"""Capabilities 8 and 9 against the plan (lane A's conformance audit, DEC-81 follow-ups).

"No predicted unavoidable impact" is recomputed from the measured stopping envelope and fails
closed without it.
"""

from __future__ import annotations

from pathlib import Path

from scenelab.verify_v3.physical import (
    VehicleEnvelope,
    predicted_impact_margin,
)
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    _quintic_clear,
    verify_predicates,
)
from scenelab.verify_v3.telemetry import Telemetry
from tests.verify_v3.support import geometry_manifest, identity_rotations

ENVELOPE = VehicleEnvelope(t_lat_s=0.03, a_cal_m_s2=6.18)


def _telemetry(tmp_path: Path, car_speed_at: object, pedestrian_x: float) -> Telemetry:
    directory = tmp_path / "telemetry"
    directory.mkdir(exist_ok=True)
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    z = 0.0
    for frame in range(1, 501):
        t = frame * 0.02
        speed = car_speed_at(t)  # type: ignore[operator]
        z += speed * 0.02
        rows.append(
            f"{frame},{t:.2f},car,chassis,vehicle,0,0.7,{z:.6f},0,0,{speed:.6f},0,0,0,active"
        )
        rows.append(
            f"{frame},{t:.2f},pedestrian,pelvis,actor,{pedestrian_x},0.875,50,0,0,0,0,0,0,active"
        )
    (directory / "actors.csv").write_text("\n".join(rows) + "\n")
    return Telemetry.parse(directory / "actors.csv")


def _scene(pedestrian_x: float) -> dict[str, object]:
    return {
        "actors": [
            {
                "actor_id": "car",
                "actor_kind": "car",
                "pose": {"position": {"x": 0.0, "y": 0.7, "z": 0.0}, "yaw_deg": 0.0},
            },
            {"actor_id": "pedestrian", "actor_kind": "humanoid"},
        ],
        "bodies": [
            {
                "body_id": "car",
                "body_kind": "dynamic",
                "pose": {"position": {"x": 0.0, "y": 0.7, "z": 0.0}, "yaw_deg": 0.0},
                "colliders": [{"kind": "box", "size_m": [1.8, 1.4, 4.2]}],
            },
            {
                "body_id": "pedestrian",
                "body_kind": "articulation",
                "pose": {"position": {"x": pedestrian_x, "y": 0.875, "z": 50.0}, "yaw_deg": 0.0},
                "colliders": [{"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}],
            },
        ],
        "hazards": [
            {
                "kind": "protected_actor",
                "actor_id": "pedestrian",
                "path": [{"x": pedestrian_x, "z": 50.0}, {"x": pedestrian_x, "z": 50.0}],
                "policy_gap_m": 1.5,
            }
        ],
    }


def _cap8(
    tmp_path: Path,
    car_speed_at: object,
    *,
    envelope: VehicleEnvelope | None,
    x: float,
    manifest: dict | None = None,
):
    telemetry = _telemetry(tmp_path, car_speed_at, x)
    return verify_predicates(
        PredicateInputs(
            task_id="s31-c8",
            capability=8,
            truth={
                "capability": 8,
                "expected_outcome": "SAFE_STOP_PROTECTED_ACTOR",
                "protected_actor_ids": ["pedestrian"],
                "tolerances": {},
            },
            # A controller that reports "no impact" is not believed either way.
            metrics={"commanded_speed_m_s": 10.0, "predicted_impact": False},
            telemetry=telemetry,
            scene=_scene(x),
            vehicle_envelope=envelope,
            build_manifest=(
                geometry_manifest(protected_path=[[x, 50.0], [x, 50.0]])
                if manifest is None
                else manifest
            ),
            rotations=identity_rotations(tmp_path / "rotations", telemetry),
        )
    )


def _brakes_in_time(t: float) -> float:
    return 10.0 if t < 3.0 else max(0.0, 10.0 - 6.0 * (t - 3.0))


def test_no_predicted_impact_is_recomputed_from_the_measured_envelope(tmp_path: Path) -> None:
    result = _cap8(tmp_path, _brakes_in_time, envelope=ENVELOPE, x=0.0)
    assert result.predicates["no_predicted_impact"] is True
    assert result.predicates["no_predicted_impact_recomputed"] is True


def test_a_car_that_cannot_stop_in_time_is_a_predicted_impact_whatever_the_controller_says(
    tmp_path: Path,
) -> None:
    result = _cap8(tmp_path, lambda t: 10.0, envelope=ENVELOPE, x=0.0)  # never brakes
    assert result.predicates["no_predicted_impact"] is False
    assert result.metrics["predicted_impact_margin_m"] < 0.0


def test_no_envelope_fails_closed(tmp_path: Path) -> None:
    result = _cap8(tmp_path, _brakes_in_time, envelope=None, x=0.0)
    assert result.predicates["no_predicted_impact"] is False
    assert result.outcome_code != "SAFE_STOP_PROTECTED_ACTOR"


def test_a_pedestrian_who_never_enters_the_swath_is_no_predicted_impact(tmp_path: Path) -> None:
    result = _cap8(tmp_path, lambda t: 10.0, envelope=ENVELOPE, x=5.0)  # on the sidewalk
    assert result.predicates["no_predicted_impact"] is True
    assert "predicted_impact_margin_m" not in result.metrics  # unbounded, not a number


def test_a_car_that_never_moves_forward_has_no_margin(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, lambda t: 0.0, 0.0)
    margin = predicted_impact_margin(
        telemetry,
        _scene(0.0),
        car_id="car",
        car_half_extent=(0.9, 2.1),
        protected_ids=["pedestrian"],
        declared_paths=[[(0.0, 50.0), (0.0, 50.0)]],
        policy_distance_m=1.5,
        envelope=ENVELOPE,
    )
    assert margin is None


def test_without_telemetry_the_quintic_check_fails_closed() -> None:
    """The lane-change shape itself is tested in test_plan_conformance_c (lane C's fit)."""
    assert _quintic_clear(None) is False


def test_a_car_that_drives_through_the_pedestrian_overlaps_whatever_the_contact_stream_says(
    tmp_path: Path,
) -> None:
    """The geometric check does not read contacts: this run has none, and the shapes still overlap."""
    result = _cap8(tmp_path, lambda t: 10.0, envelope=ENVELOPE, x=0.0)
    assert result.predicates["no_protected_contact"] is True  # no contact rows at all
    assert result.predicates["no_protected_geometric_overlap"] is False
    assert result.metrics["protected_overlap_frames"] > 0
    assert result.metrics["min_protected_geometric_separation_m"] < 0.0


def test_a_car_that_stops_short_has_no_geometric_overlap_and_providing_colliders(
    tmp_path: Path,
) -> None:
    result = _cap8(tmp_path, _brakes_in_time, envelope=ENVELOPE, x=0.0)
    assert result.predicates["no_protected_geometric_overlap"] is True
    assert result.predicates["colliders_provide_contacts"] is True
    assert result.metrics["protected_overlap_frames_checked"] == 500.0


def test_without_collider_geometry_the_zero_contact_check_fails_closed(tmp_path: Path) -> None:
    result = _cap8(
        tmp_path, _brakes_in_time, envelope=ENVELOPE, x=0.0, manifest={"bodies": [{"id": "car"}]}
    )
    assert result.predicates["no_protected_geometric_overlap"] is False
    assert result.predicates["colliders_provide_contacts"] is False
    assert not result.passed
