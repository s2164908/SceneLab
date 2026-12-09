"""Raw retention must use the production job manifests, even with no artifact index rows."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update

from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import ArtifactKind, ExecutionJob, JobStatus
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.storage.models import ArtifactRow, JobRow, RunRow
from tests.orchestration.test_chaos import _parent
from tests.orchestration.test_recovery_safety import _artifact
from tests.orchestration.test_scheduler import _run
from tests.workers import test_leases

job_env = test_leases.job_env


def _committed(job_env, tmp_path):
    spec, run, job, jobs = job_env
    lease = jobs.claim_job(job.job_id, "unity-01", "claim-retention")
    store = InMemoryArtifactStore()
    manifest = test_leases._manifest(tmp_path, spec, job, lease, store)
    jobs.commit_result(
        job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, StoreReader(store)
    )
    return run, job, jobs, store, manifest


def test_real_committed_manifest_evidence_expires_without_artifact_rows(
    job_env, db_engine, tmp_path
):
    run, job, _jobs, store, manifest = _committed(job_env, tmp_path)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
        assert tx.scalar(select(func.count()).select_from(ArtifactRow)) == 0
    count = RecoveryManager(db_engine).cleanup_raw_evidence(
        store=store, now=datetime.now(UTC) + timedelta(days=30)
    )
    assert count == len({ref.storage_key for ref in manifest.artifacts})
    assert store.keys() == []
    with db_engine.connect() as tx:
        assert (
            tx.scalar(select(JobRow.manifest_json).where(JobRow.id == job.job_id))
            == manifest.to_jsonable()
        )


def _month_later():
    """The collector's clock: the real rows are then 30 days old, past the 14-day window."""
    return datetime.now(UTC) + timedelta(days=30)


def _error_only(db_engine, job_id, manifest):
    document = {
        "logs": [
            ref.to_jsonable()
            for ref in manifest.artifacts
            if ref.kind in {ArtifactKind.LOG, ArtifactKind.EDITOR_LOG}
        ],
        "test_xml_refs": [
            ref.to_jsonable()
            for ref in manifest.artifacts
            if ref.kind in {ArtifactKind.EDITMODE_XML, ArtifactKind.PLAYMODE_XML}
        ],
    }
    with db_engine.begin() as tx:
        tx.execute(
            update(JobRow)
            .where(JobRow.id == job_id)
            .values(
                manifest_json=None,
                error_json=document,
                status="FAILED",
            )
        )
    return {ref["storage_key"] for refs in document.values() for ref in refs}


def test_retention_expires_error_logs_and_test_xml_without_manifest_or_index(
    job_env, db_engine, tmp_path
):
    run, job, _jobs, store, manifest = _committed(job_env, tmp_path)
    keys = _error_only(db_engine, job.job_id, manifest)
    assert keys, "the scenario must include failure diagnostic bytes"
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    manager = RecoveryManager(db_engine)
    assert manager.cleanup_raw_evidence(store=store) == 0
    assert manager.cleanup_raw_evidence(store=store, now=_month_later()) == len(keys)
    assert not any(store.exists(key) for key in keys)


@pytest.mark.parametrize("protection", ["accepted", "active", "recent", "none"])
def test_error_references_protect_shared_manifest_bytes_until_their_own_expiry(
    job_env, db_engine, run_repository, tmp_path, protection
):
    run, _job, jobs, store, manifest = _committed(job_env, tmp_path)
    now = _month_later()
    shared = _shared_manifest_run(
        db_engine,
        run_repository,
        jobs,
        manifest,
        status={
            "accepted": "ACCEPTED",
            "active": "EXPLORING",
            "recent": "FAILED",
            "none": "FAILED",
        }[protection],
    )
    keys = _error_only(db_engine, shared.job_id, shared)
    if protection == "recent":
        with db_engine.begin() as tx:
            error = tx.scalar(select(JobRow.error_json).where(JobRow.id == shared.job_id))
            for refs in error.values():
                for ref in refs:
                    ref["created_at"] = (now - timedelta(days=1)).isoformat()
            tx.execute(update(JobRow).where(JobRow.id == shared.job_id).values(error_json=error))
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    removed = RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=now)
    if protection == "none":
        assert removed == len({ref.storage_key for ref in manifest.artifacts})
        assert store.keys() == []
    else:
        unshared = {ref.storage_key for ref in manifest.artifacts} - keys
        assert removed == len(unshared)
        assert all(store.exists(key) for key in keys)
        assert not any(store.exists(key) for key in unshared)


def _shared_manifest_run(
    db_engine, run_repository, jobs, manifest, *, status="ACCEPTED", edit=None
):
    """A second run whose committed manifest lists the same content-addressed keys.

    ``edit`` may change the stored manifest document (the run's artifact list or finish time).
    """
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    job = ExecutionJob(
        job_id=uuid4(),
        run_id=run.run_id,
        candidate_id=parent.candidate_id,
        candidate_snapshot_sha256=parent.spec_sha256,
        kind="reference",
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    with jobs.transaction() as tx:
        jobs.create_job(tx, job)
    shared = manifest.model_copy(
        update={
            "job_id": job.job_id,
            "run_id": run.run_id,
            "candidate_id": parent.candidate_id,
            "manifest_id": uuid4(),
        }
    )
    document = shared.to_jsonable()
    if edit is not None:
        edit(document)
    with db_engine.begin() as tx:
        tx.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(
                status="SUCCEEDED",
                manifest_json=document,
                manifest_sha256=shared.sha256(),
                manifest_id=shared.manifest_id,
            )
        )
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status=status))
    return shared


def test_accepted_manifest_protects_shared_cas_without_artifact_rows(
    job_env, db_engine, run_repository, tmp_path
):
    run, _job, jobs, store, manifest = _committed(job_env, tmp_path)
    _shared_manifest_run(db_engine, run_repository, jobs, manifest)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    assert (
        RecoveryManager(db_engine).cleanup_raw_evidence(
            store=store, now=datetime.now(UTC) + timedelta(days=30)
        )
        == 0
    )
    assert all(store.exists(ref.storage_key) for ref in manifest.artifacts)


def _keep_only_rgb(document):
    document["artifacts"] = [ref for ref in document["artifacts"] if ref["kind"] == "rgb"]


def test_one_pass_expires_unshared_failed_bytes_and_keeps_those_an_accepted_run_shares(
    job_env, db_engine, run_repository, tmp_path
):
    run, _job, jobs, store, manifest = _committed(job_env, tmp_path)
    _shared_manifest_run(db_engine, run_repository, jobs, manifest, edit=_keep_only_rgb)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    shared = {ref.storage_key for ref in manifest.artifacts if ref.kind is ArtifactKind.RGB}
    unshared = {ref.storage_key for ref in manifest.artifacts} - shared
    assert shared and unshared, "the scenario must mix shared and unshared keys"
    deleted = RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=_month_later())
    assert deleted == len(unshared)
    assert not any(store.exists(key) for key in unshared)
    assert all(store.exists(key) for key in shared)


@pytest.mark.parametrize("protection", ["accepted", "active", "recent", "unknown_finish", "none"])
def test_shared_bytes_survive_exactly_while_one_protection_applies(
    job_env, db_engine, run_repository, tmp_path, protection
):
    """Each case leaves one protection as the only reason to keep the bytes; ``none`` leaves none.

    The other run's job either belongs to an ACCEPTED run, to a run still in progress, finished
    inside the window, or has no recorded finish time; no case satisfies two of these.
    """
    run, _job, jobs, store, manifest = _committed(job_env, tmp_path)
    now = _month_later()

    def finished_yesterday(document):
        document["finished_at"] = (now - timedelta(days=1)).isoformat()

    def finish_unknown(document):
        del document["finished_at"]

    status, edit = {
        "accepted": ("ACCEPTED", None),
        "active": ("EXPLORING", None),
        "recent": ("FAILED", finished_yesterday),
        "unknown_finish": ("FAILED", finish_unknown),
        "none": ("FAILED", None),
    }[protection]
    _shared_manifest_run(db_engine, run_repository, jobs, manifest, status=status, edit=edit)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    keys = {ref.storage_key for ref in manifest.artifacts}
    deleted = RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=now)
    if protection == "none":
        assert deleted == len(keys) and store.keys() == []
    else:
        assert deleted == 0 and all(store.exists(key) for key in keys)


def test_a_restarted_collector_moves_past_the_references_it_keeps(
    job_env, db_engine, run_repository, tmp_path
):
    """Each ``watchdog --once`` builds a new manager; kept references must not starve the rest."""
    run, _job, jobs, store, manifest = _committed(job_env, tmp_path)
    keys = {ref.storage_key for ref in manifest.artifacts}
    first = min(keys)

    def share_first(document):
        document["artifacts"] = [
            ref for ref in document["artifacts"] if ref["storage_key"] == first
        ]

    _shared_manifest_run(db_engine, run_repository, jobs, manifest, edit=share_first)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    now = _month_later()
    saved = {}
    for _ in range(2):  # two restarts, each examining one reference
        collector = RecoveryManager(db_engine)
        collector.restore_cursors(saved)
        collector.cleanup_raw_evidence(store=store, now=now, max_items=1)
        saved = collector.cursors()
    assert store.exists(first)
    assert len(store.keys()) == len(keys) - 1, "the second restart examined the kept key again"


def test_manifest_stage_leaves_a_key_that_an_index_row_still_lists(
    job_env, db_engine, run_repository, tmp_path
):
    """An accepted run known only from legacy index rows keeps the bytes an old manifest shares."""
    run, _job, _jobs, store, manifest = _committed(job_env, tmp_path)
    accepted = _run(run_repository)
    kept = manifest.artifacts[0].storage_key
    with run_repository.sessions.begin() as tx:
        tx.get(RunRow, run.run_id).status = "FAILED"
        tx.get(RunRow, accepted.run_id).status = "ACCEPTED"
        _artifact(tx, accepted.run_id, kept)
    others = {ref.storage_key for ref in manifest.artifacts} - {kept}
    deleted = RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=_month_later())
    assert store.exists(kept)
    assert deleted == len(others) and not any(store.exists(key) for key in others)


def test_failed_diagnostic_manifest_is_also_retained_until_expiry(job_env, db_engine, tmp_path):
    run, job, _jobs, store, _manifest = _committed(job_env, tmp_path)
    with db_engine.begin() as tx:
        tx.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(status="FAILED", error_code="UNITY_IMPORT_ERROR")
        )
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    manager = RecoveryManager(db_engine)
    assert manager.cleanup_raw_evidence(store=store) == 0
    assert manager.cleanup_raw_evidence(store=store, now=datetime.now(UTC) + timedelta(days=30)) > 0


def test_unexpired_upload_lease_defers_cas_deletion(job_env, db_engine, run_repository, tmp_path):
    run, _job, jobs, store, manifest = _committed(job_env, tmp_path)
    upload_run = _run(run_repository)
    parent = _parent(run_repository, upload_run)
    upload = ExecutionJob(
        job_id=uuid4(),
        run_id=upload_run.run_id,
        candidate_id=parent.candidate_id,
        candidate_snapshot_sha256=parent.spec_sha256,
        kind="reference",
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    with jobs.transaction() as tx:
        jobs.create_job(tx, upload)
    jobs.claim_job(upload.job_id, "unity-01", "claim-upload")
    now = datetime.now(UTC) + timedelta(days=30)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
        tx.execute(
            update(JobRow)
            .where(JobRow.id == upload.job_id)
            .values(lease_expires_at=now + timedelta(minutes=5))
        )
    assert RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=now) == 0
    assert all(store.exists(ref.storage_key) for ref in manifest.artifacts)


@pytest.mark.parametrize("run_terminated", [False, True])
def test_atomic_diagnostic_failure_keeps_uploaded_shared_bytes(
    job_env, db_engine, run_repository, tmp_path, run_terminated
):
    old_run, old_job, jobs, store, manifest = _committed(job_env, tmp_path)
    pending_run = _run(run_repository)
    parent = _parent(run_repository, pending_run)
    pending = ExecutionJob(
        job_id=uuid4(),
        run_id=pending_run.run_id,
        candidate_id=parent.candidate_id,
        candidate_snapshot_sha256=parent.spec_sha256,
        kind="reference",
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    with jobs.transaction() as tx:
        jobs.create_job(tx, pending)
    lease = jobs.claim_job(pending.job_id, "unity-01", "claim-delayed-diagnostic")
    now = datetime.now(UTC)
    old_manifest = manifest.model_copy(
        update={
            "started_at": now - timedelta(days=30),
            "finished_at": now - timedelta(days=30) + timedelta(minutes=3),
        }
    )
    diagnostic = manifest.model_copy(
        update={
            "job_id": pending.job_id,
            "run_id": pending_run.run_id,
            "candidate_id": parent.candidate_id,
            "spec_sha256": parent.spec_sha256,
            "manifest_id": uuid4(),
            "attempt": lease.attempt,
            "fencing_token": lease.fencing_token,
        }
    )
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == old_run.run_id).values(status="FAILED"))
        tx.execute(
            update(JobRow)
            .where(JobRow.id == old_job.job_id)
            .values(
                manifest_json=old_manifest.to_jsonable(),
                manifest_sha256=old_manifest.sha256(),
            )
        )
        if run_terminated:
            tx.execute(
                update(RunRow).where(RunRow.id == pending_run.run_id).values(status="CANCELLED")
            )
    jobs.fail_job(
        pending.job_id,
        "unity-01",
        lease.attempt,
        lease.fencing_token,
        error_code=ErrorCode.UNITY_TEST_FAILURE,
        diagnostic_manifest=diagnostic,
    )
    with db_engine.connect() as tx:
        row = tx.execute(
            select(
                JobRow.status,
                JobRow.lease_owner,
                JobRow.lease_expires_at,
                JobRow.manifest_json,
                JobRow.manifest_sha256,
            ).where(JobRow.id == pending.job_id)
        ).one()
        assert row.status == "FAILED" and row.lease_owner is None and row.lease_expires_at is None
        assert row.manifest_json == diagnostic.to_jsonable()
        assert row.manifest_sha256 == diagnostic.sha256()
    # Immediately after fail_job returns, cleanup sees the diagnostic refs even for cancellation.
    # The old manifest is historical evidence; no job age is used as a failure-time proxy.
    assert RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=now) == 0
    assert all(store.exists(ref.storage_key) for ref in diagnostic.artifacts)


@pytest.mark.parametrize(
    "damage", ["expired", "worker", "attempt", "fence", "job", "run", "candidate", "spec", "seed"]
)
def test_diagnostic_failure_rejects_expired_or_mismatched_publication(
    job_env, db_engine, tmp_path, damage
):
    spec, _run, job, jobs = job_env
    lease = jobs.claim_job(job.job_id, "unity-01", "claim-diagnostic")
    manifest = test_leases._manifest(tmp_path, spec, job, lease, InMemoryArtifactStore())
    updates = {
        "worker": {"worker_id": "unity-wrong"},
        "attempt": {"attempt": lease.attempt + 1},
        "fence": {"fencing_token": lease.fencing_token + 1},
        "job": {"job_id": uuid4()},
        "run": {"run_id": uuid4()},
        "candidate": {"candidate_id": uuid4()},
        "spec": {"spec_sha256": "0" * 64},
        "seed": {"seed": job.seed + 1},
    }
    if damage == "expired":
        with db_engine.begin() as tx:
            tx.execute(
                update(JobRow)
                .where(JobRow.id == job.job_id)
                .values(
                    lease_expires_at=datetime.now(UTC) - timedelta(seconds=1),
                )
            )
    else:
        manifest = manifest.model_copy(update=updates[damage])
    with pytest.raises(SceneLabError):
        jobs.fail_job(
            job.job_id,
            "unity-01",
            lease.attempt,
            lease.fencing_token,
            error_code=ErrorCode.UNITY_TEST_FAILURE,
            diagnostic_manifest=manifest,
        )
    with db_engine.connect() as tx:
        row = tx.execute(
            select(JobRow.status, JobRow.lease_owner, JobRow.manifest_json).where(
                JobRow.id == job.job_id
            )
        ).one()
        assert (
            row.status == "RUNNING" and row.lease_owner == "unity-01" and row.manifest_json is None
        )


def test_pipeline_publishes_failed_reference_before_releasing_lease(
    job_env, db_engine, tmp_path, monkeypatch
):
    from scenelab.evidence.manifest import build_manifest, hardware_profile
    from scenelab.orchestration.pipeline import PipelineSummary, pipeline_for_tests
    from tests.evidence.support import write_capture

    _spec, run, _job, jobs = job_env
    store = InMemoryArtifactStore()

    def failed_reference(job, spec, episode, out_dir, **kwargs):
        now = datetime.now(UTC)
        return build_manifest(
            write_capture(out_dir, seed=job.seed, playmode_result="Failed"),
            spec=spec,
            episode=episode,
            job=job,
            worker_id=kwargs["worker_id"],
            template_sha256="c" * 64,
            runtime_lock_sha256=test_leases._lock().sha256(),
            hardware=hardware_profile(test_leases._lock(), graphics_api="Direct3D11"),
            started_at=now,
            finished_at=now + timedelta(minutes=3),
            store=store,
        )

    original_fail = jobs.fail_job
    published = []

    def fail_and_check(*args, **kwargs):
        result = original_fail(*args, **kwargs)
        manifest = kwargs.get("diagnostic_manifest")
        assert manifest is not None, "pipeline must publish in the failure transaction"
        with db_engine.begin() as tx:
            assert (
                tx.scalar(select(JobRow.manifest_json).where(JobRow.id == args[0]))
                == manifest.to_jsonable()
            )
            tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="CANCELLED"))
        assert RecoveryManager(db_engine).cleanup_raw_evidence(store=store) == 0
        assert all(store.exists(ref.storage_key) for ref in manifest.artifacts)
        published.append(manifest)
        return result

    monkeypatch.setattr(jobs, "fail_job", fail_and_check)
    pipeline = pipeline_for_tests(
        db_engine,
        None,
        jobs=jobs,
        executor=failed_reference,
        store=store,
        workspace_root=tmp_path / "pipeline",
    )
    pipeline.worker_id = "unity-01"
    summary = PipelineSummary(run_id=run.run_id)
    pipeline._execute_jobs(run.run_id, summary)
    assert len(published) == 1
    assert summary.steps == ["execute-diagnostic:reference"]


def test_expired_diagnostic_fails_current_job_without_publishing_stale_bytes(
    job_env, db_engine, tmp_path
):
    from scenelab.evidence.manifest import build_manifest, hardware_profile
    from scenelab.orchestration.pipeline import PipelineSummary, pipeline_for_tests
    from tests.evidence.support import write_capture

    _spec, run, pending, jobs = job_env
    store = InMemoryArtifactStore()

    def expired_reference(job, spec, episode, out_dir, **kwargs):
        now = datetime.now(UTC)
        manifest = build_manifest(
            write_capture(out_dir, seed=job.seed, playmode_result="Failed"),
            spec=spec,
            episode=episode,
            job=job,
            worker_id=kwargs["worker_id"],
            template_sha256="c" * 64,
            runtime_lock_sha256=test_leases._lock().sha256(),
            hardware=hardware_profile(test_leases._lock(), graphics_api="Direct3D11"),
            started_at=now,
            finished_at=now + timedelta(minutes=3),
            store=store,
        )
        with db_engine.begin() as tx:
            tx.execute(
                update(JobRow)
                .where(JobRow.id == job.job_id)
                .values(lease_expires_at=now - timedelta(seconds=1))
            )
        return manifest

    pipeline = pipeline_for_tests(
        db_engine,
        None,
        jobs=jobs,
        executor=expired_reference,
        store=store,
        workspace_root=tmp_path / "pipeline",
    )
    pipeline.worker_id = "unity-01"
    summary = PipelineSummary(run_id=run.run_id)
    pipeline._execute_jobs(run.run_id, summary)
    with db_engine.connect() as tx:
        row = tx.execute(
            select(
                JobRow.status, JobRow.error_code, JobRow.manifest_json, JobRow.lease_owner
            ).where(JobRow.id == pending.job_id)
        ).one()
    assert row.status == "FAILED", "an expired diagnostic must not leave the job RUNNING"
    assert row.error_code == "UNITY_TEST_FAILURE"
    assert row.manifest_json is None and row.lease_owner is None
    assert summary.steps[0].startswith("execute-failed:reference:STALE_LEASE:")
