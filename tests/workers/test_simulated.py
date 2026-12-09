"""Spec-aware simulated executor tests (plan T04/B1). Production policy rejects its evidence."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.evidence import (
    EXPECTED_ROBOT_VISIBLE,
    ExecutionJob,
    JobKind,
    JobStatus,
    MaskLabel,
)
from scenelab.contracts.scene import ScenePatch, apply_scene_patch, validate_scene
from scenelab.evidence.capture import verify_capture_outputs
from scenelab.evidence.metrics import calculate_metrics
from scenelab.evidence.verify import evaluate_hard_gates, verify_manifest
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.storage.database import create_database_engine  # noqa: F401 - type reference
from scenelab.workers.simulated import run_simulated

REPO = Path(__file__).resolve().parents[2]


def _spec(name: str = "pipe20"):  # type: ignore[no-untyped-def]
    return validate_scene(
        json.loads((REPO / "fixtures" / "scenes" / f"{name}.json").read_text(encoding="utf-8"))
    )


def _defect(name: str):  # type: ignore[no-untyped-def]
    payload = json.loads(
        (REPO / "fixtures" / "defects" / f"{name}.json").read_text(encoding="utf-8")
    )
    patches = [ScenePatch.model_validate(patch) for patch in payload["patches"]]
    return apply_scene_patch(_spec(payload.get("base_fixture", "pipe20")), patches)


def _job(spec):  # type: ignore[no-untyped-def]
    return ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        candidate_id=uuid.uuid4(),
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.RUNNING,
        fencing_token=1,
    )


def _run(tmp_path, spec):  # type: ignore[no-untyped-def]
    episode = make_episode_inputs(spec, EPISODE_V1, 11)
    job = _job(spec)
    store = InMemoryArtifactStore()
    manifest = run_simulated(job, spec, episode, tmp_path / "out", store=store)
    return job, manifest, store


def test_simulated_reference_passes_shape_and_gates_but_is_rejected_by_policy(tmp_path):
    spec = _spec()
    job, manifest, store = _run(tmp_path, spec)
    assert manifest.hardware_profile.simulated is True
    capture = verify_capture_outputs(tmp_path / "out")
    assert capture.valid, capture.issues
    assert capture.frames == 9 and capture.telemetry_rows == 1501
    reader = StoreReader(store)
    production = verify_manifest(manifest, job, reader)
    assert not production.ok
    assert "simulated_evidence_rejected" in {issue.code for issue in production.failures}
    allowed = verify_manifest(manifest, job, reader, allow_simulated=True)
    assert allowed.ok, allowed.failures
    gates = evaluate_hard_gates(manifest, reader)
    assert gates.valid, [check for check in gates.checks if not check.passed]
    metrics = calculate_metrics(manifest, reader)
    assert metrics.luminance is not None and metrics.luminance.exit_mid_ratio > 4.0


def test_simulated_geometry_defect_fails_the_named_length_gate(tmp_path):
    spec = _defect("geometry_short_pipe")
    _job_obj, manifest, store = _run(tmp_path, spec)
    reader = StoreReader(store)
    gates = evaluate_hard_gates(manifest, reader)
    failed = {check.check_id.value for check in gates.checks if not check.passed}
    assert "pipe_length_m" in failed
    xml = (tmp_path / "out" / "editmode.xml").read_text(encoding="utf-8")
    assert 'result="Failed"' in xml and "CentrelineLength_Is20m_Within5cm" in xml


def test_simulated_motion_defect_fails_the_named_arrival_gate(tmp_path):
    spec = _defect("motion_short_route")
    _job_obj, manifest, store = _run(tmp_path, spec)
    reader = StoreReader(store)
    gates = evaluate_hard_gates(manifest, reader)
    failed = {check.check_id.value for check in gates.checks if not check.passed}
    assert "robot_max_z_m" in failed and "goal_reached_time_s" in failed
    xml = (tmp_path / "out" / "playmode.xml").read_text(encoding="utf-8")
    assert "ReachesGoalWithin30s" in xml and 'result="Failed"' in xml


def test_simulated_lighting_defect_keeps_physics_and_darkens_the_opening(tmp_path):
    spec = _defect("lighting_no_entry")
    _job_obj, manifest, store = _run(tmp_path, spec)
    reader = StoreReader(store)
    gates = evaluate_hard_gates(manifest, reader)
    assert gates.valid, [check for check in gates.checks if not check.passed]
    metrics = calculate_metrics(manifest, reader)
    assert metrics.luminance is not None
    assert metrics.luminance.exit_mid_ratio < 4.0  # a V-level lighting failure, not H


def test_simulated_reference_frames_the_robot_and_the_mouth(tmp_path):
    """The simulator's masks follow the spec's camera pose, so framing is measurable offline."""
    _job_obj, manifest, store = _run(tmp_path, _spec())
    metrics = calculate_metrics(manifest, StoreReader(store))
    framing = metrics.framing
    assert framing is not None and framing.measurable and framing.clean
    assert set(framing.robot_pixels) == set(EXPECTED_ROBOT_VISIBLE)
    assert all(count > 0 for count in framing.robot_pixels.values())
    assert all(count == 0 for count in framing.robot_border_pixels.values())
    assert framing.opening_pixels["exterior_fixed@t20"] > 0
    assert framing.opening_border_pixels["exterior_fixed@t20"] == 0


def test_simulated_framing_defect_crops_the_mouth_and_the_robot(tmp_path):
    """A V-level framing failure: hard gates stay valid, the measured framing is not clean."""
    _job_obj, manifest, store = _run(tmp_path, _defect("camera_framed_out"))
    reader = StoreReader(store)
    gates = evaluate_hard_gates(manifest, reader)
    assert gates.valid, [check for check in gates.checks if not check.passed]
    metrics = calculate_metrics(manifest, reader)
    framing = metrics.framing
    assert framing is not None and framing.measurable and not framing.clean
    assert framing.opening_border_pixels["exterior_fixed@t20"] > 0
    assert framing.robot_border_pixels["exterior_fixed@t20"] > 0
    # The raised, upward-tilted camera cuts the mouth off at the bottom edge only.
    opening = _mask(tmp_path, "exterior_fixed_t20") == int(MaskLabel.PIPE_OPENING)
    assert opening[-1].any() and not opening[0].any()
    assert not opening[:, 0].any() and not opening[:, -1].any()


def _exterior_moved(**pose: float):  # type: ignore[no-untyped-def]
    patches = [
        ScenePatch(op="replace", json_pointer=f"/cameras/2/pose/{field}", value=value)
        for field, value in pose.items()
    ]
    return apply_scene_patch(_spec(), patches)


def _mask(tmp_path: Path, stem: str) -> np.ndarray:
    with Image.open(tmp_path / "out" / "frames" / f"{stem}_mask.png") as image:
        return np.asarray(image)


def test_simulated_mouth_is_drawn_where_the_camera_sees_it(tmp_path):
    """WS1 #4: the mouth was a full-width band, wherever the camera pointed sideways."""
    _run(tmp_path, _spec())
    opening = _mask(tmp_path, "exterior_fixed_t20") == int(MaskLabel.PIPE_OPENING)
    columns = np.flatnonzero(opening.any(axis=0))
    # The reference camera stands 0.5 m off the axis and looks 4.5 degrees past the mouth, so the
    # 1 m mouth three metres away appears a little right of centre, about 400 pixels across.
    assert columns.min() > 400 and columns.max() < 950
    assert 300 < columns.max() - columns.min() < 500


@pytest.mark.parametrize(("x", "edge"), [(-3.0, "left"), (3.0, "right")])
def test_a_camera_moved_sideways_cuts_the_mouth_off_at_that_side(tmp_path, x, edge):
    _job_obj, manifest, store = _run(tmp_path, _exterior_moved(x=x))
    opening = _mask(tmp_path, "exterior_fixed_t20") == int(MaskLabel.PIPE_OPENING)
    assert bool(opening[:, 0].any()) is (edge == "left")
    assert bool(opening[:, -1].any()) is (edge == "right")
    framing = calculate_metrics(manifest, StoreReader(store)).framing
    assert framing is not None and framing.measurable and not framing.clean
    assert framing.opening_border_pixels["exterior_fixed@t20"] > 0


def test_a_camera_beside_the_mouth_does_not_see_it(tmp_path):
    _job_obj, manifest, store = _run(tmp_path, _exterior_moved(x=5.0))
    framing = calculate_metrics(manifest, StoreReader(store)).framing
    assert framing is not None and framing.measurable and not framing.clean
    assert framing.opening_pixels["exterior_fixed@t20"] == 0


def test_simulated_evidence_is_never_accepted_through_a_lease(db_engine, run_repository, tmp_path):
    from sqlalchemy import text

    from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
    from scenelab.orchestration.leases import JobRepository

    spec = _spec()
    run = run_repository.create_run(
        RunRequest(
            prompt="simulated lease",
            benchmark_fixture="pipe20",
            condition="B",
            seed=11,
            budget=BudgetLimits(),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        "sim-lease",
    )
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, spec, None, "sim-c")
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    jobs = JobRepository(db_engine)
    job = ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=run.run_id,
        candidate_id=candidate.candidate_id,
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    with jobs.transaction() as tx:
        jobs.create_job(tx, job)
    episode = make_episode_inputs(spec, EPISODE_V1, job.seed)
    store = InMemoryArtifactStore()
    manifest = run_simulated(job, spec, episode, tmp_path / "lease-out", store=store)
    lease = jobs.claim_job(job.job_id, "unity-01", "sim-claim")
    manifest = manifest.model_copy(
        update={"attempt": lease.attempt, "fencing_token": lease.fencing_token}
    )
    with pytest.raises(Exception) as rejected:
        jobs.commit_result(
            job.job_id,
            "unity-01",
            lease.attempt,
            lease.fencing_token,
            manifest,
            StoreReader(store),
        )
    assert rejected.value.code == ErrorCode.ARTIFACT_INVALID
