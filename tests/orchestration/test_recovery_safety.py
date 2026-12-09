"""Recovery must respect scheduler ownership, run scope and lifecycle."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
from scenelab.orchestration.leases import JobRepository
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.orchestration.scheduler import Scheduler
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.storage.models import ArtifactRow, JobRow, RunRow, SchedulerLeaseRow
from tests.orchestration.test_chaos import _parent
from tests.orchestration.test_scheduler import _append_child_event, _candidate_ids, _run


def test_recovery_refuses_other_scheduler_before_applying_events(db_engine, run_repository):
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    _append_child_event(run_repository, run.run_id, parent.candidate_id)
    now = datetime.now(UTC)
    owner = Scheduler(db_engine, owner_id="running-scheduler")
    assert owner._acquire_lease(run.run_id, now)
    held = _lease(db_engine, run.run_id)
    before = _candidate_ids(db_engine, run.run_id)
    manager = RecoveryManager(db_engine, scheduler=Scheduler(db_engine, owner_id="recovery"))
    with pytest.raises(SceneLabError) as caught:
        manager.recover_run(run.run_id, now=now)
    assert caught.value.code == "STALE_LEASE"
    assert _candidate_ids(db_engine, run.run_id) == before
    assert held.owner_id == "running-scheduler"
    assert _lease(db_engine, run.run_id) == held, "another owner's lease was renewed or released"


def test_default_recovery_identity_cannot_impersonate_live_default_scheduler(
    db_engine, run_repository
):
    run = _run(run_repository)
    now = datetime.now(UTC)
    live = Scheduler(db_engine)
    assert live._acquire_lease(run.run_id, now)
    first, second = RecoveryManager(db_engine), RecoveryManager(db_engine)
    assert first.scheduler.owner_id != second.scheduler.owner_id
    for manager in (first, second):
        with pytest.raises(SceneLabError) as caught:
            manager.recover_run(run.run_id, now=now)
        assert caught.value.code == "STALE_LEASE"


def _lease(db_engine, run_id):
    with db_engine.connect() as connection:
        return connection.execute(
            select(SchedulerLeaseRow).where(SchedulerLeaseRow.run_id == run_id)
        ).one()


def test_a_recovery_pass_leaves_the_run_free_for_a_fresh_owner(db_engine, run_repository):
    """The watchdog and the HTTP route keep one manager; ``run --resume`` builds a fresh one."""
    run = _run(run_repository)
    RecoveryManager(db_engine).recover_run(run.run_id)
    assert _lease(db_engine, run.run_id).expires_at <= datetime.now(UTC)
    assert RecoveryManager(db_engine).recover_run(run.run_id).run_id == run.run_id


def test_released_leases_keep_the_fencing_token_monotonic(db_engine, run_repository):
    run = _run(run_repository)
    first, second, third = (RecoveryManager(db_engine) for _ in range(3))
    tokens = []
    for manager in (first, second, first, third):
        manager.recover_run(run.run_id)
        lease = _lease(db_engine, run.run_id)
        assert lease.owner_id == manager.scheduler.owner_id
        tokens.append(lease.fencing_token)
    assert tokens == sorted(set(tokens)), "a fencing token was reused or went backwards"


@pytest.mark.parametrize("offset", [timedelta(minutes=10), -timedelta(days=2)])
def test_a_released_lease_is_free_whatever_clock_the_pass_used(db_engine, run_repository, offset):
    """A pass may run on an injected clock; the next owner may use the same clock or the wall."""
    run = _run(run_repository)
    clock = datetime.now(UTC) + offset
    RecoveryManager(db_engine).recover_run(run.run_id, now=clock)
    RecoveryManager(db_engine).recover_run(run.run_id, now=clock)
    assert RecoveryManager(db_engine).recover_run(run.run_id).run_id == run.run_id


def test_a_pass_never_releases_a_lease_another_owner_took_over(
    db_engine, run_repository, monkeypatch
):
    """A pass that outlives its lease loses the run; its release must not end the new lease."""
    run = _run(run_repository)
    manager = RecoveryManager(db_engine)
    successor = Scheduler(db_engine, owner_id="successor")
    apply_events = manager.scheduler.apply_events

    def overtaken(run_id):
        lapsed = datetime.now(UTC) + timedelta(seconds=manager.scheduler.lease_seconds + 1)
        assert successor._acquire_lease(run_id, lapsed)
        return apply_events(run_id)

    monkeypatch.setattr(manager.scheduler, "apply_events", overtaken)
    with pytest.raises(SceneLabError) as caught:
        manager.recover_run(run.run_id)
    assert caught.value.code == "STALE_LEASE"
    lease = _lease(db_engine, run.run_id)
    assert lease.owner_id == "successor" and lease.expires_at > datetime.now(UTC)


def test_a_failed_pass_still_releases_its_lease(db_engine, run_repository, monkeypatch):
    run = _run(run_repository)
    manager = RecoveryManager(db_engine)

    def lost(*args, **kwargs):
        raise RuntimeError("connection lost mid-pass")

    monkeypatch.setattr(manager.jobs, "reap_expired", lost)
    with pytest.raises(RuntimeError, match="mid-pass"):
        manager.recover_run(run.run_id)
    assert RecoveryManager(db_engine).recover_run(run.run_id).run_id == run.run_id


def test_a_pass_reports_a_lease_it_could_not_release(db_engine, run_repository, monkeypatch):
    run = _run(run_repository)
    manager = RecoveryManager(db_engine)

    def unavailable(run_id, now):
        raise RuntimeError("release failed")

    monkeypatch.setattr(manager.scheduler, "_release_lease", unavailable)
    with pytest.raises(RuntimeError, match="release failed"):
        manager.recover_run(run.run_id)


def test_a_failed_pass_keeps_its_own_error_when_the_release_also_fails(
    db_engine, run_repository, monkeypatch
):
    run = _run(run_repository)
    manager = RecoveryManager(db_engine)

    def lost(*args, **kwargs):
        raise ValueError("the pass failed")

    def unavailable(run_id, now):
        raise RuntimeError("release failed")

    monkeypatch.setattr(manager.jobs, "reap_expired", lost)
    monkeypatch.setattr(manager.scheduler, "_release_lease", unavailable)
    with pytest.raises(ValueError, match="the pass failed"):
        manager.recover_run(run.run_id)


def test_one_manager_runs_one_pass_at_a_time_and_holds_the_run_throughout(
    db_engine, run_repository, monkeypatch
):
    """The HTTP route shares one manager across request threads."""
    import threading

    run = _run(run_repository)
    manager = RecoveryManager(db_engine)
    entered, proceed = threading.Event(), threading.Event()
    passes, errors = [], []
    apply_events = manager.scheduler.apply_events

    def held(run_id):
        passes.append(run_id)
        entered.set()
        assert proceed.wait(30), "the test never let the pass continue"
        return apply_events(run_id)

    def recover():
        try:
            manager.recover_run(run.run_id)
        except Exception as exc:  # reported below
            errors.append(exc)

    monkeypatch.setattr(manager.scheduler, "apply_events", held)
    workers = [threading.Thread(target=recover, daemon=True) for _ in range(2)]
    try:
        workers[0].start()
        assert entered.wait(30)
        workers[1].start()
        # While a pass runs, the run stays leased: a fresh owner is refused ...
        with pytest.raises(SceneLabError) as caught:
            RecoveryManager(db_engine).recover_run(run.run_id)
        assert caught.value.code == "STALE_LEASE"
        # ... and a second pass on the same manager waits instead of overlapping it.
        workers[1].join(0.5)
        assert passes == [run.run_id]
    finally:
        proceed.set()
    for worker in workers:
        worker.join(30)
    assert errors == [] and passes == [run.run_id, run.run_id]
    assert RecoveryManager(db_engine).recover_run(run.run_id).run_id == run.run_id


def test_recovery_missing_run_is_not_found(db_engine):
    with pytest.raises(SceneLabError) as caught:
        RecoveryManager(db_engine).recover_run(uuid4())
    assert caught.value.code == "NOT_FOUND"


@pytest.mark.parametrize("cancel", [True, False])
def test_recovery_reports_post_lifecycle_terminal_state(db_engine, run_repository, cancel):
    run = _run(run_repository)
    with db_engine.begin() as connection:
        connection.execute(
            update(RunRow)
            .where(RunRow.id == run.run_id)
            .values(
                cancel_requested=cancel,
                deadline_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        )
    summary = RecoveryManager(db_engine).recover_run(run.run_id)
    assert summary.terminal
    assert summary.status == ("CANCELLED" if cancel else "STOPPED_BUDGET")


def test_cancelled_recovery_does_not_apply_pending_scene_mutations(db_engine, run_repository):
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    _append_child_event(run_repository, run.run_id, parent.candidate_id)
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(cancel_requested=True))
    before = _candidate_ids(db_engine, run.run_id)
    summary = RecoveryManager(db_engine).recover_run(run.run_id)
    assert summary.terminal and summary.status == "CANCELLED"
    assert _candidate_ids(db_engine, run.run_id) == before


def test_recovery_reconciles_finished_jobs(db_engine, run_repository):
    from scenelab.storage.models import CandidateRow

    run, job = _expired_job(db_engine, run_repository)
    with db_engine.begin() as tx:
        tx.execute(update(JobRow).where(JobRow.id == job.job_id).values(status="FAILED"))
        tx.execute(
            update(CandidateRow)
            .where(CandidateRow.id == job.candidate_id)
            .values(status="EXECUTING")
        )
    summary = RecoveryManager(db_engine).recover_run(run.run_id)
    assert summary.jobs_reconciled == 1
    with run_repository.sessions() as tx:
        assert tx.get(CandidateRow, job.candidate_id).status == "INELIGIBLE"


def test_isolation_does_not_certify_two_registrations_or_duplicates(db_engine):
    from sqlalchemy import text

    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('one', '{}'::jsonb, true, '{}'::jsonb), "
                "('two', '{}'::jsonb, true, '{}'::jsonb)"
            )
        )
    manager = RecoveryManager(db_engine)
    for ids in (["one", "one"], ["one", "two"]):
        report = manager.check_worker_isolation(ids)
        assert report.incomplete and not report.parallel_execution_eligible
        assert report.concurrent_worker_allowance == 1
        assert len(report.workers) == len(set(ids))


def _expired_job(db_engine, run_repository):
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    job = ExecutionJob(
        job_id=uuid4(),
        run_id=run.run_id,
        candidate_id=parent.candidate_id,
        candidate_snapshot_sha256=parent.spec_sha256,
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    jobs = JobRepository(db_engine)
    with jobs.transaction() as tx:
        jobs.create_job(tx, job)
    with db_engine.begin() as tx:
        tx.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(status="RUNNING", lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    return run, job


def test_recovering_one_run_does_not_reap_another_runs_job(db_engine, run_repository):
    first, first_job = _expired_job(db_engine, run_repository)
    _second, second_job = _expired_job(db_engine, run_repository)
    summary = RecoveryManager(db_engine).recover_run(first.run_id)
    assert summary.jobs_reaped == 1
    jobs = JobRepository(db_engine)
    assert jobs.get_job(first_job.job_id).attempt == 2
    assert jobs.get_job(second_job.job_id).attempt == 1
    assert jobs.get_job(second_job.job_id).status == JobStatus.RUNNING


def _artifact(tx, run_id, key, *, days=30):
    tx.add(
        ArtifactRow(
            run_id=run_id,
            candidate_id=None,
            job_id=None,
            attempt=None,
            content_hash="a" * 64,
            storage_key=key,
            size=4,
            kind="rgb",
            logical_name="frame",
            mime_type="application/octet-stream",
            created_at=datetime.now(UTC) - timedelta(days=days),
        )
    )


def test_raw_retention_preserves_content_shared_by_an_accepted_run(db_engine, run_repository):
    failed, accepted = _run(run_repository), _run(run_repository)
    with run_repository.sessions.begin() as tx:
        tx.get(RunRow, failed.run_id).status = "FAILED"
        tx.get(RunRow, accepted.run_id).status = "ACCEPTED"
        _artifact(tx, failed.run_id, "shared")
        _artifact(tx, failed.run_id, "unshared")
        _artifact(tx, accepted.run_id, "shared")
    store = InMemoryArtifactStore()
    store.put("shared", b"keep")
    store.put("unshared", b"expire")
    # Both of the failed run's rows go; only the bytes nobody else references go with them.
    assert RecoveryManager(db_engine).cleanup_raw_evidence(store=store) == 2
    assert store.get("shared") == b"keep"
    assert not store.exists("unshared")


def test_raw_retention_never_expires_the_index_rows_of_an_active_run(db_engine, run_repository):
    run = _run(run_repository)  # CREATED: a live driver may still reference these bytes
    with run_repository.sessions.begin() as tx:
        _artifact(tx, run.run_id, "in-use")
    store = InMemoryArtifactStore()
    store.put("in-use", b"keep")
    assert RecoveryManager(db_engine).cleanup_raw_evidence(store=store) == 0
    assert store.get("in-use") == b"keep"


def test_retention_failure_is_observable_and_keeps_database_row(db_engine, run_repository):
    run = _run(run_repository)
    with run_repository.sessions.begin() as tx:
        tx.get(RunRow, run.run_id).status = "FAILED"
        _artifact(tx, run.run_id, "unavailable")

    class FailedStore:
        def delete(self, key):
            raise RuntimeError("credential=do-not-log")

    with pytest.raises(SceneLabError) as caught:
        RecoveryManager(db_engine).cleanup_raw_evidence(store=FailedStore())
    assert caught.value.code == "ARTIFACT_STORE_UNAVAILABLE"
    assert "credential" not in str(caught.value)
    with run_repository.sessions() as tx:
        assert tx.scalar(select(ArtifactRow.id).where(ArtifactRow.run_id == run.run_id)) is not None
