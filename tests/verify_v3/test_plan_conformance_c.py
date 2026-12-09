"""Lane C's verifier closures (DEC-80 follow-up to the plan/verifier conformance audit).

Each item: the adversarial case fails by the named predicate, the reference case passes.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.physical import VehicleEnvelope
from scenelab.verify_v3.predicates import PredicateInputs, verify_predicates
from scenelab.verify_v3.telemetry import Telemetry

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"
ENVELOPE = VehicleEnvelope(t_lat_s=0.2, a_cal_m_s2=6.0)


def _write(tmp_path: Path, rows: list[str]) -> tuple[Telemetry, ContactStream]:
    (tmp_path / "telemetry").mkdir(exist_ok=True)
    (tmp_path / "telemetry" / "actors.csv").write_text("\n".join([HEADER, *rows]) + "\n")
    (tmp_path / "contacts.jsonl").write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}) + "\n"
    )
    return (
        Telemetry.parse(tmp_path / "telemetry" / "actors.csv"),
        ContactStream.parse(tmp_path / "contacts.jsonl"),
    )


def _cap8(tmp_path: Path, *, brake: bool, metrics: dict | None = None) -> PredicateInputs:
    rows = []
    for frame in range(1, 1101):
        t = frame * 0.02
        if brake and t > 2.0:
            # decelerates at 6 m/s^2 from 10 m/s and stops
            ts = t - 2.0
            v = max(0.0, 10.0 - 6.0 * ts)
            z = 20.0 + (10.0 * min(ts, 10 / 6) - 3.0 * min(ts, 10 / 6) ** 2)
        elif brake:
            z, v = 10.0 * t, 10.0
        else:
            z, v = 10.0 * t, 10.0
        rows.append(f"{frame},{t:.2f},car,chassis,vehicle,0,0.7,{z:.6f},0,0,{v:.6f},0,0,0,active")
        rows.append(f"{frame},{t:.2f},pedestrian,pelvis,actor,0,0.875,50,0,0,0,0,0,0,active")
    telemetry, contacts = _write(tmp_path, rows)
    return PredicateInputs(
        task_id="s31-c8",
        capability=8,
        truth={
            "capability": 8,
            "expected_outcome": "SAFE_STOP_PROTECTED_ACTOR",
            "protected_actor_ids": ["pedestrian"],
            "tolerances": {},
        },
        metrics={"commanded_speed_m_s": 10.0} if metrics is None else metrics,
        telemetry=telemetry,
        contacts=contacts,
        vehicle_envelope=ENVELOPE,
        scene={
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
                    "pose": {"position": {"x": 0.0, "y": 0.875, "z": 50.0}, "yaw_deg": 0.0},
                    "colliders": [{"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}],
                },
            ],
            "hazards": [
                {
                    "kind": "protected_actor",
                    "actor_id": "pedestrian",
                    "path": [{"x": -4.0, "z": 50.0}, {"x": 4.0, "z": 50.0}],
                    "policy_gap_m": 1.5,
                }
            ],
            "safety_policy": {"protected_actor_stop_distance_m": 1.5},
        },
    )


def test_cap8_predicted_impact_is_recomputed_when_unity_omits_the_flag(tmp_path: Path) -> None:
    inputs = _cap8(tmp_path, brake=True)
    assert "predicted_impact" not in inputs.metrics
    result = verify_predicates(inputs)
    assert result.predicates["no_predicted_impact"] is True
    assert result.metrics["predicted_impact_margin_m"] >= 0.0


def test_cap8_predicted_impact_fails_closed_without_the_frozen_envelope(tmp_path: Path) -> None:
    inputs = replace(_cap8(tmp_path, brake=True), vehicle_envelope=None)
    result = verify_predicates(inputs)
    assert result.predicates["no_predicted_impact"] is False
    assert result.outcome_code is None


def test_cap8_unity_flag_false_does_not_rescue_an_unavoidable_impact(tmp_path: Path) -> None:
    # The car drives on at 10 m/s towards the pedestrian: the stopping demand exceeds the gap.
    inputs = _cap8(
        tmp_path, brake=False, metrics={"commanded_speed_m_s": 10.0, "predicted_impact": False}
    )
    result = verify_predicates(inputs)
    assert result.predicates["no_predicted_impact"] is False
    assert result.metrics["predicted_impact_margin_m"] < 0.0
    assert result.outcome_code != "SAFE_STOP_PROTECTED_ACTOR"


# ---- capability 9: the lane change is the plan's quintic ----------------------------------------

import math  # noqa: E402

from scenelab.stage31.lock import THRESHOLDS  # noqa: E402
from scenelab.verify_v3.closure import LEGACY_VERIFY, load_task  # noqa: E402
from scenelab.verify_v3.lane_change import fit_quintic_lane_change, quintic  # noqa: E402
from scenelab.verify_v3.mutations import Case, run_case  # noqa: E402

# the lock pins the five RC0 switches strict; these tests verify bundles retained from before the RC0 records
pytestmark = pytest.mark.usefixtures("retained_pre_rc0")

ARTIFACTS = Path(__file__).resolve().parents[2] / "artifacts"


def _path(shape, *, duration: float = 3.0, amplitude: float = 3.5, start: float = 2.0):
    times = [0.02 * i for i in range(1, 1500)]
    return times, [amplitude * shape(min(max((t - start) / duration, 0.0), 1.0)) for t in times]


def _bang(s: float) -> float:
    return 2 * s * s if s < 0.5 else 1 - 2 * (1 - s) ** 2


def _cosine(s: float) -> float:
    return (1 - math.cos(math.pi * s)) / 2


def _cubic(s: float) -> float:
    return 3 * s * s - 2 * s**3


def test_a_quintic_fits_itself_and_other_ramps_are_told_apart() -> None:
    fit = fit_quintic_lane_change(*_path(quintic))
    assert fit is not None
    assert fit.residual_m < 1e-6 and fit.acceleration_share < 0.05
    assert fit.duration_s == pytest.approx(3.0, abs=0.02)
    assert fit.amplitude_m == pytest.approx(3.5, abs=0.01)
    for name, shape in {"cubic": _cubic, "cosine": _cosine, "bang_bang": _bang}.items():
        other = fit_quintic_lane_change(*_path(shape))
        assert other is not None
        assert other.acceleration_share > 0.5, name
    linear = fit_quintic_lane_change(*_path(lambda s: s))
    assert linear is not None
    assert linear.residual_m > THRESHOLDS["lane_change_quintic_fit_tolerance_m"]


def _wandering(times, values, *, drift: float, until: float = 1.8):
    """A rolling-start car that wanders sideways by `drift` metres before the manoeuvre."""
    return times, [
        v + drift * min(t / until, 1.0) * math.sin(math.pi * min(t / until, 1.0))
        for t, v in zip(times, values, strict=True)
    ]


def test_wander_before_the_manoeuvre_is_reported_apart_not_as_misfit() -> None:
    # 8 cm of wander in the first 1.8 s used to count as residual (d9-1 seed 11: 0.54 m).
    fit = fit_quintic_lane_change(*_wandering(*_path(quintic, start=2.0), drift=0.08))
    assert fit is not None
    assert fit.residual_m < THRESHOLDS["lane_change_quintic_fit_tolerance_m"]
    assert 0.0 < fit.prestart_drift_m <= 0.08 + 1e-9
    clean = fit_quintic_lane_change(*_path(quintic))
    assert clean is not None and clean.prestart_drift_m < 1e-6


def test_a_linear_ramp_with_wander_is_still_not_a_quintic() -> None:
    fit = fit_quintic_lane_change(*_wandering(*_path(lambda s: s), drift=0.08))
    assert fit is not None
    assert fit.residual_m > THRESHOLDS["lane_change_quintic_fit_tolerance_m"]


def test_too_much_drift_before_the_manoeuvre_is_not_a_quintic_lane_change() -> None:
    from scenelab.verify_v3.predicates import VehicleSweepEvidence

    def sweep(drift: float) -> VehicleSweepEvidence:
        return VehicleSweepEvidence(
            swept_clear=True,
            lateral_acceleration_m_s2=2.0,
            lateral_displacement_m=3.5,
            passed_obstruction=True,
            quintic_residual_m=0.03,
            quintic_acceleration_share=0.3,
            quintic_prestart_drift_m=drift,
        )

    limit = THRESHOLDS["lane_change_prestart_drift_max_m"]
    assert sweep(limit).quintic
    assert not sweep(limit + 0.01).quintic
    # the cap-5 no-detour number (0.2) is not the bound: 0.19 m of drift is over the 0.15 limit
    assert not sweep(0.19).quintic


def test_staying_in_the_lane_is_not_a_lane_change() -> None:
    times = [0.02 * i for i in range(1, 400)]
    assert fit_quintic_lane_change(times, [0.1 * math.sin(t) for t in times]) is None


def _cap9_verification(mutate=None):
    source = ARTIFACTS / "stage31-cap9-e2e-r4"
    if not (source / "job.json").is_file():
        pytest.skip("retained capability 9 artifact is not available")
    from scenelab.verify_v3.closure import repair_cap9_declared_path

    def compose(bundle):
        repair_cap9_declared_path(bundle)
        if mutate is not None:
            mutate(bundle)

    return run_case(
        Case("q", 9, "q", compose), source, load_task("s31-c9@free_lane"), LEGACY_VERIFY
    )


def test_the_retained_quintic_lane_change_passes() -> None:
    result = _cap9_verification()
    assert result.predicates["lane_change_quintic"] is True
    assert (
        result.metrics["lane_change_quintic_residual_m"]
        < THRESHOLDS["lane_change_quintic_fit_tolerance_m"]
    )
    assert result.metrics["lane_change_quintic_acceleration_share"] < 0.45
    assert result.metrics["lane_change_prestart_drift_m"] < 0.01
    # The retained r4 control starts from rest, which the literal "keeps >= 90 % of the command
    # from t = 0" rule fails (DEC-81), and its manifest predates the collider geometry
    # (``bodies[].parts``), so the geometric zero-contact check fails closed; nothing else fails.
    assert set(result.failed) == {
        "control_derived_control_outcome",
        "task_control_outcome",
        "benign_control",
        "no_protected_geometric_overlap",
        "colliders_provide_contacts",
        "obstruction_in_car_lane",  # the retained manifest has no as_built hazards either
        "protected_path_crosses_car_lane",
        "control_protected_path_off_car_lane",
    }, result.failed


def test_a_bang_bang_lane_change_meets_the_old_checks_but_is_not_quintic() -> None:
    from scenelab.verify_v3.closure import _bang_bang_lane_change

    result = _cap9_verification(_bang_bang_lane_change)
    assert result.metrics["executed_lateral_acceleration_m_s2"] <= 3.0
    assert result.predicates["executed_swept_clear"] is True
    assert result.predicates["lane_change_quintic"] is False
    assert not result.passed
    assert result.outcome_code != "AVOIDED_SWEPT_CLEAR"


def test_a_truth_stop_m_cannot_loosen_the_prestart_drift_bound() -> None:
    from scenelab.verify_v3.thresholds import lane_change_prestart_drift_max_m

    assert lane_change_prestart_drift_max_m() == THRESHOLDS["lane_change_prestart_drift_max_m"]
    import inspect

    assert not inspect.signature(lane_change_prestart_drift_max_m).parameters
