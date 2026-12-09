"""The live driver owns its run (roadmap WS2 item 1, exit criterion X4, T17 item 3).

``scenelab run`` drives a run through ``RunPipeline.run_until_terminal``. While it does, the run's
scheduler lease is the driver's: recovery, the watchdog and any second driver are refused, the lease
is renewed while a Unity job or a model call outlasts it, a driver whose run was taken over stops
before its next write, and the lease is released when the driver stops, however it stops. Each probe
below runs inside the executor, that is while a job of the driven run is in flight.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select

from scenelab import cli
from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import SceneLabError
from scenelab.orchestration.pipeline import pipeline_for_tests, simulated_executor
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.orchestration.scheduler import Scheduler
from scenelab.orchestration.watchdog import Watchdog
from scenelab.policy import Policy, load_policy
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.storage.models import SchedulerLeaseRow
from tests.fakes.models import FakeModelPort
from tests.orchestration.test_pipeline import (
    _create_run,
    _functional_with_failed_checks,
    _passing_visual,
    _payload,
    _ReferenceGoal,
)


def _model() -> FakeModelPort:
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, _payload())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    return model


def _short_leases() -> Policy:
    """A 3 s run lease renewed every second, so a test can outlast it in a few seconds."""
    policy = load_policy()
    leases = policy.leases.model_copy(update={"scheduler_lease_s": 3, "scheduler_renew_s": 1})
    return policy.model_copy(update={"leases": leases})


def _pipeline(db_engine, root: Path, executor=None, *, model=None, policy=None):  # type: ignore[no-untyped-def]
    return pipeline_for_tests(
        db_engine,
        model or _model(),
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=root / "ws",
        executor=executor,
        policy=policy,
    )


class _DuringJob:
    """Runs ``probe(job)`` once, while the first job is in flight, and keeps what it returned or
    raised; the job itself then runs on the simulated executor."""

    def __init__(self, probe) -> None:  # type: ignore[no-untyped-def]
        self.probe = probe
        self.calls = 0
        self.outcome: Any = None

    def __call__(self, job, spec, episode, out_dir, **kwargs):  # type: ignore[no-untyped-def]
        self.calls += 1
        if self.calls == 1:
            try:
                self.outcome = self.probe(job)
            except Exception as exc:  # inspected by the test once the driver has finished
                self.outcome = exc
        return simulated_executor(job, spec, episode, out_dir, **kwargs)


def _refused(outcome: Any) -> bool:
    return isinstance(outcome, SceneLabError) and outcome.code == "STALE_LEASE"


def _lease(db_engine, run_id: UUID):  # type: ignore[no-untyped-def]
    with db_engine.connect() as connection:
        return connection.execute(
            select(SchedulerLeaseRow).where(SchedulerLeaseRow.run_id == run_id)
        ).one()


def test_recovery_is_refused_while_the_driver_runs_a_job(db_engine, run_repository, tmp_path):
    run = _create_run(run_repository)
    probe = _DuringJob(lambda job: RecoveryManager(db_engine).recover_run(job.run_id))
    summary = _pipeline(db_engine, tmp_path, probe).run_until_terminal(run.run_id, max_steps=8)
    assert _refused(probe.outcome), probe.outcome
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


def test_a_watchdog_cycle_skips_the_driven_run_without_reporting_an_error(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)

    def cycle(job):  # type: ignore[no-untyped-def]
        return Watchdog(
            RecoveryManager(db_engine),
            store=InMemoryArtifactStore(),
            workspaces_root=tmp_path / "var" / "ws",
            diagnostics_root=tmp_path / "var" / "diagnostics",
        ).cycle()

    probe = _DuringJob(cycle)
    summary = _pipeline(db_engine, tmp_path, probe).run_until_terminal(run.run_id, max_steps=8)
    result = probe.outcome
    assert not isinstance(result, Exception), result
    assert result.runs == [] and result.errors == []
    assert result.runs_skipped == [{"run_id": str(run.run_id), "code": "STALE_LEASE"}]
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


def test_the_recover_run_command_refuses_the_driven_run(
    db_engine, run_repository, tmp_path, capsys
):
    run = _create_run(run_repository)
    url = db_engine.test_database_url

    def command(job):  # type: ignore[no-untyped-def]
        code = cli.main(["recover-run", "--run-id", str(job.run_id), "--database-url", url])
        return code, capsys.readouterr().out

    probe = _DuringJob(command)
    summary = _pipeline(db_engine, tmp_path, probe).run_until_terminal(run.run_id, max_steps=8)
    code, out = probe.outcome
    assert code == cli.EXIT_FAILURE
    assert json.loads(out) == {"error": "STALE_LEASE"}
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


def test_the_watchdog_command_skips_the_driven_run_and_exits_cleanly(
    db_engine, run_repository, tmp_path, monkeypatch, capsys
):
    run = _create_run(run_repository)
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path / "var"))
    args = ["watchdog", "--once", "--database-url", db_engine.test_database_url]

    def command(job):  # type: ignore[no-untyped-def]
        code = cli.main([*args, "--store", str(tmp_path / "store")])
        return code, capsys.readouterr().out

    probe = _DuringJob(command)
    _pipeline(db_engine, tmp_path, probe).run_until_terminal(run.run_id, max_steps=8)
    code, out = probe.outcome
    cycle = json.loads(out)
    assert code == cli.EXIT_OK, cycle
    assert cycle["runs"] == [] and cycle["errors"] == []
    assert cycle["runs_skipped"] == [{"run_id": str(run.run_id), "code": "STALE_LEASE"}]


def test_a_second_driver_is_refused_while_the_first_drives(db_engine, run_repository, tmp_path):
    run = _create_run(run_repository)
    second = _pipeline(db_engine, tmp_path / "second", policy=_short_leases())
    probe = _DuringJob(lambda job: second.run_until_terminal(job.run_id, max_steps=1))
    summary = _pipeline(db_engine, tmp_path / "first", probe).run_until_terminal(
        run.run_id, max_steps=8
    )
    assert _refused(probe.outcome), probe.outcome
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


def test_run_resume_is_refused_while_another_driver_drives(
    db_engine, run_repository, tmp_path, capsys
):
    run = _create_run(run_repository)
    out = tmp_path / "resume"
    url = db_engine.test_database_url

    def resume(job):  # type: ignore[no-untyped-def]
        code = cli.main(
            ["run", "--resume", str(job.run_id), "--out", str(out), "--database-url", url]
        )
        return code, capsys.readouterr().out

    probe = _DuringJob(resume)
    summary = _pipeline(db_engine, tmp_path, probe).run_until_terminal(run.run_id, max_steps=8)
    code, printed = probe.outcome
    report = json.loads(printed)
    assert code == cli.EXIT_FAILURE, report
    assert report["code"] == "STALE_LEASE", report
    assert not (out / "run.json").exists()
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


def test_the_run_lease_is_renewed_while_a_job_outlasts_it(db_engine, run_repository, tmp_path):
    run = _create_run(run_repository)

    def outlast(job):  # type: ignore[no-untyped-def]
        taken = _lease(db_engine, job.run_id).expires_at
        deadline = time.monotonic() + 15
        # A renewal moves the expiry to its own wall time plus the lease, so it can land only a
        # moment past `taken` when `check()` renewed just before the job began and the periodic
        # renewer fires soon after.  Waiting for a full second past `taken` (one renewal interval)
        # leaves recovery's clock below the live lease however the two renewals interleave.
        while _lease(db_engine, job.run_id).expires_at <= taken + timedelta(seconds=1):
            assert time.monotonic() < deadline, "the driver did not renew its lease during a job"
            time.sleep(0.1)
        # Recovery on a clock past the lease the driver held when the job started is refused.
        return RecoveryManager(db_engine).recover_run(
            job.run_id, now=taken + timedelta(milliseconds=500)
        )

    probe = _DuringJob(outlast)
    summary = _pipeline(db_engine, tmp_path, probe, policy=_short_leases()).run_until_terminal(
        run.run_id, max_steps=8
    )
    assert _refused(probe.outcome), probe.outcome
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)


@pytest.mark.parametrize("execution_failure", [False, True])
def test_a_driver_that_lost_its_run_stops_before_its_next_write(
    db_engine, run_repository, tmp_path, execution_failure
):
    """Another owner may take the run once the driver's lease has lapsed (a suspended host)."""
    run = _create_run(run_repository)
    successor = Scheduler(db_engine, owner_id="successor")

    def take_over(job):  # type: ignore[no-untyped-def]
        lapsed = datetime.now(UTC) + timedelta(seconds=successor.lease_seconds + 1)
        assert successor._acquire_lease(job.run_id, lapsed)

    probe = _DuringJob(take_over)

    def execute(*args, **kwargs):
        manifest = probe(*args, **kwargs)
        if execution_failure:
            raise SceneLabError("executor failed after takeover", code="INTERNAL_ERROR")
        return manifest

    with pytest.raises(SceneLabError) as caught:
        _pipeline(db_engine, tmp_path, execute).run_until_terminal(run.run_id, max_steps=8)
    assert caught.value.code == "STALE_LEASE"
    assert probe.outcome is None, probe.outcome
    assert probe.calls == 1, "the driver started another job on a run it no longer owned"
    assert run_repository.get_run(run.run_id).status == "EXPLORING"
    from scenelab.storage.models import JobRow

    with db_engine.connect() as tx:
        job = tx.execute(
            select(JobRow.status, JobRow.manifest_json, JobRow.error_json).where(
                JobRow.run_id == run.run_id
            )
        ).one()
        assert job.status == "RUNNING" and job.manifest_json is None and job.error_json is None
    lease = _lease(db_engine, run.run_id)
    assert lease.owner_id == "successor" and lease.expires_at > datetime.now(UTC)


class _Crash(Exception):
    pass


@pytest.mark.parametrize("ending", ["terminal", "out-of-steps", "crash"])
def test_the_driver_releases_its_run_however_it_stops(db_engine, run_repository, tmp_path, ending):
    run = _create_run(run_repository)
    model = _model()
    if ending == "crash":
        model.always(AgentRole.VISION_CRITIC, _Crash("the host went away"))
    pipeline = _pipeline(db_engine, tmp_path, model=model)
    if ending == "crash":
        with pytest.raises(_Crash):
            pipeline.run_until_terminal(run.run_id, max_steps=8)
    else:
        steps = 8 if ending == "terminal" else 1
        summary = pipeline.run_until_terminal(run.run_id, max_steps=steps)
        assert summary.terminal == (ending == "terminal"), "\n".join(summary.steps)
    lease = _lease(db_engine, run.run_id)
    assert lease.owner_id == pipeline.scheduler.owner_id
    assert lease.expires_at <= datetime.now(UTC), "the driver kept its run after it stopped"
    if ending != "terminal":  # what `scenelab run --resume` does first, with a fresh owner
        assert RecoveryManager(db_engine).recover_run(run.run_id).run_id == run.run_id


def test_a_single_step_is_owned_too(db_engine, run_repository, tmp_path):
    run = _create_run(run_repository)
    other = Scheduler(db_engine, owner_id="other")
    assert other._acquire_lease(run.run_id, datetime.now(UTC))
    pipeline = _pipeline(db_engine, tmp_path, policy=_short_leases())
    with pytest.raises(SceneLabError) as caught:
        pipeline.step(run.run_id)
    assert caught.value.code == "STALE_LEASE"
    assert run_repository.get_run(run.run_id).status == "CREATED", "a refused step did work"
    assert other._release_lease(run.run_id, datetime.now(UTC))
    assert pipeline.step(run.run_id).steps[:1] == ["plan"]
    assert _lease(db_engine, run.run_id).expires_at <= datetime.now(UTC)


def test_driving_an_unknown_run_reports_it_without_leasing_anything(db_engine, tmp_path):
    from uuid import uuid4

    from sqlalchemy import func

    pipeline = _pipeline(db_engine, tmp_path)
    with pytest.raises(SceneLabError, match="run not found"):
        pipeline.run_until_terminal(uuid4(), max_steps=1)
    with db_engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(SchedulerLeaseRow)) == 0


def test_every_driver_has_its_own_identity(db_engine, tmp_path):
    first, second = (_pipeline(db_engine, tmp_path / name) for name in ("a", "b"))
    owners = {first.scheduler.owner_id, second.scheduler.owner_id}
    assert len(owners) == 2 and "scheduler-1" not in owners


@pytest.mark.parametrize("blocked_role", ["compiler", "critic", "replay", "ranker"])
def test_driver_cannot_publish_after_a_blocked_model_call_loses_ownership(
    db_engine, run_repository, tmp_path, monkeypatch, blocked_role
):
    from sqlalchemy import func, update

    from scenelab.storage.models import (
        CandidateRow,
        CritiqueRow,
        RankingRow,
        RunRow,
        VisualGateReportRow,
    )
    from tests.orchestration.test_exploration import _model as exploration_model

    run = _create_run(run_repository, condition="D" if blocked_role == "ranker" else "B")
    driver = _pipeline(
        db_engine, tmp_path, model=exploration_model() if blocked_role == "ranker" else None
    )
    entered, release = threading.Event(), threading.Event()
    subject, name = {
        "compiler": (driver.goal_compiler, "compile_or_reference"),
        "critic": (driver.functional, "inspect"),
        "replay": (driver.replay, "record_visual_gate"),
        "ranker": (driver.ranker, "rank_round"),
    }[blocked_role]
    original = getattr(subject, name)

    def blocked(*args, **kwargs):
        entered.set()
        assert release.wait(30), "takeover test must release the old model call"
        return original(*args, **kwargs)

    monkeypatch.setattr(subject, name, blocked)
    outcomes = []

    def drive():
        try:
            driver.run_until_terminal(run.run_id, max_steps=8)
        except Exception as exc:
            outcomes.append(exc)

    thread = threading.Thread(target=drive, daemon=True)
    thread.start()
    try:
        assert entered.wait(30)
        monkeypatch.setattr(driver.scheduler, "renew_run_lease", lambda *args: False)
        with db_engine.begin() as tx:
            tx.execute(
                update(SchedulerLeaseRow)
                .where(SchedulerLeaseRow.run_id == run.run_id)
                .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
            )
        successor = Scheduler(db_engine, owner_id="successor")
        assert successor.acquire_run_lease(run.run_id, datetime.now(UTC)) is not None

        def snapshot():
            with db_engine.connect() as tx:
                return (
                    tx.execute(
                        select(RunRow.status, RunRow.goal_json, RunRow.revision).where(
                            RunRow.id == run.run_id
                        )
                    ).one(),
                    list(
                        tx.execute(
                            select(CandidateRow.status, CandidateRow.hard_gate_status).order_by(
                                CandidateRow.id
                            )
                        )
                    ),
                    tx.scalar(select(func.count()).select_from(CritiqueRow)),
                    tx.scalar(select(func.count()).select_from(RankingRow)),
                    tx.scalar(select(func.count()).select_from(VisualGateReportRow)),
                )

        before = snapshot()
        calls_before = len(driver.model.calls)
        release.set()
        thread.join(30)
        assert not thread.is_alive()
        assert snapshot() == before, (
            "the stale driver's completed call published authoritative state"
        )
        assert len(outcomes) == 1 and _refused(outcomes[0])
        if blocked_role == "ranker":
            assert len(driver.model.calls) == calls_before, (
                "stale tournament started another model call"
            )
    finally:
        release.set()
        thread.join(30)


def test_two_first_acquisitions_meet_at_the_row_lock(db_engine, run_repository):
    """A driver and a watchdog pass may lease a new run at once; the later one is refused, and
    neither fails on inserting the run's first lease row."""
    from sqlalchemy import insert

    run = _create_run(run_repository)
    now = datetime.now(UTC)
    second = Scheduler(db_engine, owner_id="second")
    outcome: list[Any] = []

    def acquire() -> None:
        try:
            outcome.append(second._acquire_lease(run.run_id, now))
        except Exception as exc:  # reported below
            outcome.append(exc)

    with db_engine.connect() as connection:
        first = connection.begin()
        connection.execute(
            insert(SchedulerLeaseRow).values(
                run_id=run.run_id,
                owner_id="first",
                fencing_token=1,
                expires_at=now + timedelta(seconds=30),
            )
        )
        racer = threading.Thread(target=acquire, daemon=True)
        racer.start()
        racer.join(0.5)
        assert racer.is_alive(), "the second acquisition did not wait for the first insert"
        first.commit()
    racer.join(30)
    assert outcome == [False], outcome
    assert _lease(db_engine, run.run_id).owner_id == "first"


@pytest.mark.parametrize("method", ["apply_events", "reconcile_jobs", "_lifecycle"])
def test_delegated_scheduler_write_transaction_refuses_a_stale_driver(
    db_engine, run_repository, tmp_path, monkeypatch, method
):
    from sqlalchemy import func, update

    from scenelab.storage.models import ConsumerReceiptRow, RunRow

    run = _create_run(run_repository)
    driver = _pipeline(db_engine, tmp_path)
    with driver.owning(run.run_id):
        monkeypatch.setattr(driver.scheduler, "renew_run_lease", lambda *args: False)
        with db_engine.begin() as tx:
            tx.execute(
                update(SchedulerLeaseRow)
                .where(SchedulerLeaseRow.run_id == run.run_id)
                .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
            )
            tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(cancel_requested=True))
        successor = Scheduler(db_engine, owner_id="successor")
        assert successor.acquire_run_lease(run.run_id, datetime.now(UTC)) is not None
        before = run_repository.get_run(run.run_id)
        with pytest.raises(SceneLabError) as caught:
            args = (run.run_id, datetime.now(UTC)) if method == "_lifecycle" else (run.run_id,)
            getattr(driver.scheduler, method)(*args)
        assert caught.value.code == "STALE_LEASE"
        after = run_repository.get_run(run.run_id)
        assert (after.status, after.revision, after.cancel_requested) == (
            before.status,
            before.revision,
            before.cancel_requested,
        )
        with db_engine.connect() as tx:
            assert tx.scalar(select(func.count()).select_from(ConsumerReceiptRow)) == 0


def test_standalone_tick_refuses_publication_after_its_run_is_taken_over(
    db_engine, run_repository, monkeypatch
):
    from sqlalchemy import func, update

    from scenelab.storage.models import ConsumerReceiptRow, RunRow

    run = _create_run(run_repository)
    scheduler = Scheduler(db_engine, owner_id="standalone")
    original = scheduler._lifecycle
    successor = Scheduler(db_engine, owner_id="successor")

    def overtaken(run_id, now):
        with db_engine.begin() as tx:
            tx.execute(
                update(SchedulerLeaseRow)
                .where(SchedulerLeaseRow.run_id == run_id)
                .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
            )
        assert successor.acquire_run_lease(run_id, datetime.now(UTC)) is not None
        return original(run_id, now)

    monkeypatch.setattr(scheduler, "_lifecycle", overtaken)
    with pytest.raises(SceneLabError) as caught:
        scheduler.tick()
    assert caught.value.code == "STALE_LEASE"
    with db_engine.connect() as tx:
        assert tx.scalar(select(RunRow.status).where(RunRow.id == run.run_id)) == "CREATED"
        assert tx.scalar(select(func.count()).select_from(ConsumerReceiptRow)) == 0
        assert (
            tx.scalar(
                select(SchedulerLeaseRow.owner_id).where(SchedulerLeaseRow.run_id == run.run_id)
            )
            == "successor"
        )


def test_one_pipeline_serializes_cross_thread_ownership_but_allows_nested_steps(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    driver = _pipeline(db_engine, tmp_path)
    entered, release = threading.Event(), threading.Event()
    outcomes = []

    def own():
        try:
            with driver.owning(run.run_id):
                entered.set()
                assert release.wait(30)
        except Exception as exc:
            outcomes.append(exc)

    thread = threading.Thread(target=own, daemon=True)
    try:
        with driver.owning(run.run_id):
            thread.start()
            assert not entered.wait(0.3), "another thread shared the live driver's ownership token"
            assert driver.step(run.run_id).status == "REPLAYING"
        assert entered.wait(30)
    finally:
        release.set()
        thread.join(30)
    assert not thread.is_alive() and outcomes == []


def test_driver_can_reuse_a_scheduler_after_its_native_lease_was_released(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    scheduler = Scheduler(db_engine, owner_id="reused-scheduler")
    assert scheduler._acquire_lease(run.run_id, datetime.now(UTC))
    assert scheduler._release_lease(run.run_id, datetime.now(UTC))
    driver = pipeline_for_tests(
        db_engine,
        _model(),
        scheduler=scheduler,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
    )
    summary = driver.run_until_terminal(run.run_id, max_steps=8)
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
