"""Three-seed replay, frozen-V persistence and the reproducible bundle (plan T16)."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import BudgetExhaustedError
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus, VisualGateReport
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.contracts.scene import validate_scene
from scenelab.orchestration.leases import JobRepository
from scenelab.orchestration.replay import FINAL_SEEDS, ReplayCoordinator
from scenelab.policy import load_policy
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.workers.simulated import run_simulated

REPO = __import__("pathlib").Path(__file__).resolve().parents[2]


def _simulation_policy():  # type: ignore[no-untyped-def]
    policy = load_policy()
    return policy.model_copy(
        update={"security": policy.security.model_copy(update={"allow_simulated_evidence": True})}
    )


def _env(
    db_engine,
    run_repository,
    tmp_path,
    *,
    budget: BudgetLimits | None = None,
    store=None,
    callback_id: str | None = None,
):  # type: ignore[no-untyped-def]
    spec = validate_scene(
        json.loads((REPO / "fixtures" / "scenes" / "pipe20.json").read_text(encoding="utf-8"))
    )
    run = run_repository.create_run(
        RunRequest(
            prompt="replay test",
            benchmark_fixture="pipe20",
            condition="B",
            seed=11,
            budget=budget or BudgetLimits(),
            callback_id=callback_id,
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"replay-{uuid.uuid4().hex[:8]}",
    )
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, spec, None, "winner")
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    policy = _simulation_policy()
    jobs = JobRepository(db_engine, policy=policy)
    store = store or InMemoryArtifactStore()
    coordinator = ReplayCoordinator(
        db_engine,
        policy=policy,
        repository=run_repository,
        jobs=jobs,
        store=store,
        reader=StoreReader(store),
    )
    return spec, run, candidate, jobs, coordinator, store


def _visual_pass(manifest, *, complete: bool = True, status: str = "pass") -> VisualGateReport:
    return VisualGateReport(
        report_id=uuid.uuid4(),
        manifest_sha256=manifest.sha256(),
        rubric_sha256="a" * 64,
        calibration_sha256="b" * 64,
        complete=complete,
        exit_mid_ratio=6.0,
        near_mid_ratio=2.0,
        prompt_adherence=4,
        expected_view_robot_visibility=4,
        evidence_sufficiency="high",
        status=status,  # type: ignore[arg-type]
    )


def _commit_replay(
    tmp_path,
    spec,
    run,
    candidate,
    job: ExecutionJob,
    jobs: JobRepository,
    coordinator: ReplayCoordinator,
    store,
    *,
    visual_status: str = "pass",
):  # type: ignore[no-untyped-def]
    lease = jobs.claim_job(job.job_id, "unity-01", f"claim-{job.seed}")
    claimed = job.model_copy(
        update={
            "attempt": lease.attempt,
            "fencing_token": lease.fencing_token,
            "status": JobStatus.RUNNING,
        }
    )
    episode = make_episode_inputs(spec, EPISODE_V1, job.seed)
    manifest = run_simulated(
        claimed,
        spec,
        episode,
        tmp_path / f"replay-{job.seed}",
        store=store,
        template_sha256="c" * 64,
        runtime_lock_sha256="d" * 64,
    )
    jobs.commit_result(
        job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, StoreReader(store)
    )
    coordinator.record_visual_gate(
        _visual_pass(manifest, status=visual_status),
        run_id=run.run_id,
        candidate_id=candidate.candidate_id,
        job_id=job.job_id,
        seed=job.seed,
    )
    return manifest


def test_three_seed_replays_accept_and_reload_without_model_calls(
    db_engine, run_repository, tmp_path
):
    spec, run, candidate, jobs, coordinator, store = _env(db_engine, run_repository, tmp_path)
    created = coordinator.schedule_final_replay(run.run_id, candidate.candidate_id)
    assert [job.seed for job in created] == list(FINAL_SEEDS)
    assert {job.candidate_snapshot_sha256 for job in created} == {spec.sha256()}
    assert {job.kind for job in created} == {JobKind.FINAL_REPLAY}
    manifests = [
        _commit_replay(tmp_path, spec, run, candidate, job, jobs, coordinator, store)
        for job in created
    ]
    result = coordinator.finalize_result(run.run_id)
    assert result.accepted and result.status.value == "ACCEPTED"
    assert result.selected_candidate_id == candidate.candidate_id
    assert result.accepted_manifest_sha256
    verification = coordinator.verify_result(run.run_id, list(FINAL_SEEDS))
    assert verification.accepted
    assert all(verification.hard_gate_passed.values())
    assert all(verification.visual_gate_passed.values())
    assert {verification.manifest_sha256[seed] for seed in FINAL_SEEDS} == {
        manifest.sha256() for manifest in manifests
    }
    bundle = coordinator.load_bundle(run.run_id)
    assert bundle["winner_spec_sha256"] == spec.sha256()
    assert bundle["winner_spec"]["scene_id"] == "pipe20_reference"
    assert bundle["winner_spec"]["pipe"]["inner_radius_m"] == 1.0
    assert bundle["model_calls_used_to_reload"] == 0


def test_finalize_delivers_the_terminal_callback_once(
    db_engine, run_repository, tmp_path, monkeypatch
):
    """A run that names a callback is delivered exactly once when it reaches a terminal state."""
    spec, run, candidate, jobs, coordinator, store = _env(
        db_engine, run_repository, tmp_path, callback_id="n8n_terminal"
    )
    created = coordinator.schedule_final_replay(run.run_id, candidate.candidate_id)
    for job in created:
        _commit_replay(tmp_path, spec, run, candidate, job, jobs, coordinator, store)
    delivered: list[tuple[uuid.UUID, str, int]] = []
    monkeypatch.setattr(
        coordinator,
        "dispatch_terminal_callback",
        lambda run_id, callback_id, revision: delivered.append((run_id, callback_id, revision)),
    )
    monkeypatch.setenv("SCENELAB_API_BASE_URL", "http://127.0.0.1:8000")
    result = coordinator.finalize_result(run.run_id)
    assert result.accepted
    assert [(entry[0], entry[1]) for entry in delivered] == [(run.run_id, "n8n_terminal")]
    assert delivered[0][2] >= 1
    # Finalizing again is a no-op and never delivers a second time.
    again = coordinator.finalize_result(run.run_id)
    assert again == result
    assert len(delivered) == 1


def test_finalize_skips_delivery_without_an_api_base(
    monkeypatch, db_engine, run_repository, tmp_path
):
    spec, run, candidate, jobs, coordinator, store = _env(
        db_engine, run_repository, tmp_path, callback_id="n8n_terminal"
    )
    created = coordinator.schedule_final_replay(run.run_id, candidate.candidate_id)
    for job in created:
        _commit_replay(tmp_path, spec, run, candidate, job, jobs, coordinator, store)
    monkeypatch.delenv("SCENELAB_API_BASE_URL", raising=False)
    called: list[object] = []
    monkeypatch.setattr(
        coordinator,
        "dispatch_terminal_callback",
        lambda *args, **kwargs: called.append(args),
    )
    result = coordinator.finalize_result(run.run_id)
    assert result.accepted and called == []


def test_one_failed_replay_prevents_acceptance(db_engine, run_repository, tmp_path):
    spec, run, candidate, jobs, coordinator, store = _env(db_engine, run_repository, tmp_path)
    created = coordinator.schedule_final_replay(run.run_id, candidate.candidate_id)
    for job in created[:2]:
        _commit_replay(tmp_path, spec, run, candidate, job, jobs, coordinator, store)
    # The third seed is committed with a V report that is not complete: accepted is impossible.
    failed = _commit_replay(
        tmp_path,
        spec,
        run,
        candidate,
        created[2],
        jobs,
        coordinator,
        store,
        visual_status="abstain",
    )
    result = coordinator.finalize_result(run.run_id)
    assert not result.accepted and result.status.value == "FAILED"
    assert "seed 33" in (result.terminal_reason or "")
    verification = coordinator.verify_result(run.run_id, list(FINAL_SEEDS))
    assert not verification.visual_gate_passed[33]
    assert verification.manifest_sha256[33] == failed.sha256()


def test_missing_replay_reservation_prevents_false_acceptance(db_engine, run_repository, tmp_path):
    _spec, run, candidate, jobs, coordinator, _store = _env(db_engine, run_repository, tmp_path)
    with jobs.transaction() as tx:
        jobs.create_job(
            tx,
            ExecutionJob(
                job_id=uuid.uuid4(),
                run_id=run.run_id,
                candidate_id=candidate.candidate_id,
                candidate_snapshot_sha256=candidate.spec_sha256,
                kind=JobKind.FINAL_REPLAY,
                seed=11,
                attempt=1,
                status=JobStatus.READY,
                timeout_s=165,
            ),
        )
    result = coordinator.finalize_result(run.run_id)
    assert not result.accepted
    assert "missing replay reservations" in (result.terminal_reason or "")


def test_insufficient_worker_budget_blocks_scheduling(db_engine, run_repository, tmp_path):
    _spec, run, candidate, _jobs, coordinator, _store = _env(
        db_engine, run_repository, tmp_path, budget=BudgetLimits(unity_worker_s=60)
    )
    with pytest.raises(BudgetExhaustedError) as denied:
        coordinator.schedule_final_replay(run.run_id, candidate.candidate_id)
    assert denied.value.cap == "unity_worker_s"


def test_verify_result_command_validates_arguments(monkeypatch):
    from scenelab.cli import main

    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["verify-result", "--run-id", str(uuid.uuid4())]) == 2
    assert (
        main(
            [
                "verify-result",
                "--run-id",
                str(uuid.uuid4()),
                "--require-replay-seeds",
                "",
                "--database-url",
                "postgresql://unused",
            ]
        )
        == 2
    )
