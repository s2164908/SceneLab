"""Fenced lease and verified-commit tests against a disposable PostgreSQL (plan T05)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, text, update

from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.evidence import EvidenceManifest, ExecutionJob, JobKind, JobStatus
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.contracts.scene import validate_scene
from scenelab.evidence.manifest import build_manifest, hardware_profile
from scenelab.orchestration.leases import JobRepository
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.storage.models import JobRow, WorkerRow
from scenelab.workers.runtime import RuntimeLock
from tests.evidence.support import write_capture


def _lock() -> RuntimeLock:
    return RuntimeLock(
        editor_version="6000.3.999f1",
        editor_path=Path("C:/test/Unity.exe"),
        editor_sha256="a" * 64,
        host_os="Windows",
        gpu_name="TEST GPU",
        gpu_driver_version="1.2.3",
        urp_version="99.8.7",
        test_framework_version="99.8.6",
        packages_lock_sha256="b" * 64,
        template_path=Path("C:/test/template"),
        template_sha256="c" * 64,
        render_mode="gpu",
        licence_mode="personal",
        concurrent_worker_allowance=1,
    )


@pytest.fixture
def job_env(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    spec = validate_scene(
        json.loads(
            (Path(__file__).resolve().parents[2] / "fixtures" / "scenes" / "pipe20.json").read_text(
                encoding="utf-8"
            )
        )
    )
    request = RunRequest(
        prompt="lease test",
        benchmark_fixture="pipe20",
        condition="B",
        seed=11,
        budget=BudgetLimits(),
    )
    run = run_repository.create_run(request, Caller(caller_id="n8n", role=CallerRole.N8N), "k1")
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, spec, None, "c1")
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
    return spec, run, job, jobs


def _manifest(tmp_path, spec, job, lease, store):  # type: ignore[no-untyped-def]
    capture = write_capture(tmp_path / "capture", seed=job.seed)
    now = datetime.now(UTC)
    current = job.model_copy(
        update={
            "attempt": lease.attempt,
            "fencing_token": lease.fencing_token,
            "status": JobStatus.RUNNING,
        }
    )
    return build_manifest(
        capture,
        spec=spec,
        episode=lease.snapshot.episode_inputs,
        job=current,
        worker_id="unity-01",
        template_sha256="c" * 64,
        runtime_lock_sha256=_lock().sha256(),
        hardware=hardware_profile(_lock(), graphics_api="Direct3D11"),
        started_at=now,
        finished_at=now + timedelta(minutes=3),
        store=store,
    )


def test_claim_heartbeat_and_verified_commit(job_env, tmp_path):
    spec, _run, job, jobs = job_env
    lease = jobs.claim_job(job.job_id, "unity-01", "claim-1")
    assert lease.attempt == 1 and lease.fencing_token == 1
    heartbeat = jobs.heartbeat_job(job.job_id, "unity-01", lease.attempt, lease.fencing_token)
    assert heartbeat.lease_expires_at >= lease.lease_expires_at
    store = InMemoryArtifactStore()
    manifest = _manifest(tmp_path, spec, job, lease, store)
    view = jobs.commit_result(
        job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, StoreReader(store)
    )
    assert view.status is JobStatus.SUCCEEDED
    assert view.manifest_sha256 == manifest.sha256()
    with pytest.raises(Exception) as excinfo:
        jobs.commit_result(
            job.job_id,
            "unity-01",
            lease.attempt,
            lease.fencing_token,
            manifest,
            StoreReader(store),
        )
    assert excinfo.value.code in {ErrorCode.STALE_LEASE, ErrorCode.RESULT_CONFLICT}


def test_late_result_cannot_commit_after_reclaim(job_env, db_engine, tmp_path):
    spec, _run, job, jobs = job_env
    first = jobs.claim_job(job.job_id, "unity-01", "claim-1")
    with db_engine.begin() as connection:
        connection.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    second = jobs.claim_job(job.job_id, "unity-01", "claim-2")
    assert second.fencing_token == first.fencing_token + 1
    assert second.attempt == first.attempt + 1
    store = InMemoryArtifactStore()
    late = _manifest(tmp_path, spec, job, first, store)
    with pytest.raises(Exception) as stale:
        jobs.commit_result(
            job.job_id, "unity-01", first.attempt, first.fencing_token, late, StoreReader(store)
        )
    assert stale.value.code == ErrorCode.STALE_LEASE
    current = _manifest(tmp_path / "second", spec, job, second, store)
    view = jobs.commit_result(
        job.job_id, "unity-01", second.attempt, second.fencing_token, current, StoreReader(store)
    )
    assert view.status is JobStatus.SUCCEEDED
    assert view.manifest_sha256 == current.sha256()


def test_store_outage_does_not_commit(job_env, db_engine, tmp_path):
    spec, _run, job, jobs = job_env
    lease = jobs.claim_job(job.job_id, "unity-01", "claim-1")
    store = InMemoryArtifactStore()
    manifest = _manifest(tmp_path, spec, job, lease, store)

    class BrokenReader:
        def read(self, ref):  # type: ignore[no-untyped-def]
            raise OSError("store is down")

    with pytest.raises(Exception) as excinfo:
        jobs.commit_result(
            job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, BrokenReader()
        )
    assert excinfo.value.code == ErrorCode.ARTIFACT_INVALID
    with db_engine.begin() as connection:
        row = connection.execute(select(JobRow).where(JobRow.id == job.job_id)).one()
    assert row.status == JobStatus.RUNNING.value
    assert row.manifest_id is None


def test_worker_restart_after_upload_before_commit(job_env, db_engine, tmp_path):
    spec, _run, job, jobs = job_env
    lease = jobs.claim_job(job.job_id, "unity-01", "claim-1")
    store = InMemoryArtifactStore()
    manifest = _manifest(tmp_path, spec, job, lease, store)
    restarted = JobRepository(db_engine)
    view = restarted.commit_result(
        job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, StoreReader(store)
    )
    assert view.status is JobStatus.SUCCEEDED


def test_expired_lease_reaps_then_fails_without_retry(job_env, db_engine):
    _spec, _run, job, jobs = job_env
    jobs.claim_job(job.job_id, "unity-01", "claim-1")
    with db_engine.begin() as connection:
        connection.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    reaped = jobs.reap_expired()
    assert job.job_id in reaped
    view = jobs.get_job(job.job_id)
    assert view.status is JobStatus.READY and view.attempt == 2
    jobs.claim_job(job.job_id, "unity-01", "claim-2")
    with db_engine.begin() as connection:
        connection.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    jobs.reap_expired()
    failed = jobs.get_job(job.job_id)
    assert failed.status is JobStatus.FAILED
    assert failed.error_code == "WORKER_LOST"


def test_disabled_worker_cannot_claim(job_env, db_engine):
    _spec, _run, job, jobs = job_env
    with db_engine.begin() as connection:
        connection.execute(
            update(WorkerRow).where(WorkerRow.id == "unity-01").values(enabled=False)
        )
    with pytest.raises(Exception) as excinfo:
        jobs.claim_job(job.job_id, "unity-01", "claim-1")
    assert excinfo.value.code == ErrorCode.POLICY_DENIED


_ = (EvidenceManifest,)
