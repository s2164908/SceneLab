"""A2-001 cancellation wiring: real contained fake editors and disposable PostgreSQL."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.runs import Caller, CallerRole
from scenelab.eval.usage import TimedExecutor
from scenelab.orchestration import pipeline as pipeline_module
from scenelab.orchestration.pipeline import PipelineSummary, RunPipeline, simulated_executor
from scenelab.storage.models import JobRow, RunRow, SchedulerLeaseRow
from scenelab.workers.unity_executor import UnityExecutor
from tests.orchestration.test_pipeline import _create_run
from tests.orchestration.test_run_ownership import _pipeline
from tests.workers import support
from tests.workers.test_runner import _editor, _relock


def _database_fault() -> OperationalError:
    return OperationalError("SELECT runs", {}, OSError("temporary database disconnect"))


def _pool_fault() -> SQLAlchemyTimeoutError:
    return SQLAlchemyTimeoutError("temporary database connection pool exhaustion")


@pytest.mark.parametrize(
    "fault", [_database_fault, _pool_fault], ids=["disconnect", "pool-timeout"]
)
def test_execution_cancel_query_error_is_not_a_cancel_request(monkeypatch, fault):
    driver = object.__new__(RunPipeline)
    driver._owned = {}

    def unavailable(run_id):
        raise fault()

    monkeypatch.setattr(driver, "_run_row", unavailable)
    assert driver._execution_cancelled(uuid4()) is False


def test_cached_poll_observes_later_cancel_and_latches_it(monkeypatch):
    driver = object.__new__(RunPipeline)
    driver._owned = {}
    row = SimpleNamespace(
        cancel_requested=False,
        status="EXPLORING",
        deadline_at=datetime.now(UTC) + timedelta(days=1),
    )
    queries = 0
    clock = 0.0

    def read(run_id):
        nonlocal queries
        queries += 1
        return row

    monkeypatch.setattr(driver, "_run_row", read)
    monkeypatch.setattr(pipeline_module.time, "monotonic", lambda: clock)
    check = driver._execution_cancel_check(uuid4())
    assert not check()
    row.cancel_requested = True
    clock = 1.0
    assert not check()
    clock = 5.0
    assert check()
    observed = queries
    row.cancel_requested = False
    clock = 6.0
    assert check() and queries == observed


def test_cached_run_deadline_stops_even_when_database_poll_fails(monkeypatch):
    driver = object.__new__(RunPipeline)
    driver._owned = {}
    row = SimpleNamespace(
        cancel_requested=False,
        status="EXPLORING",
        deadline_at=datetime.now(UTC) + timedelta(milliseconds=150),
    )
    monkeypatch.setattr(driver, "_run_row", lambda run_id: row)
    check = driver._execution_cancel_check(uuid4())

    def unavailable(run_id):
        raise _database_fault()

    monkeypatch.setattr(driver, "_run_row", unavailable)
    assert not check()
    time.sleep(0.2)
    assert check(), "the known deadline must not wait for PostgreSQL to reconnect"


class _ObservedUnity(UnityExecutor):
    """A real UnityExecutor whose first process poll injects the reviewed failure/race."""

    def __call__(self, *args, **kwargs):
        original = self.cancel_check
        assert original is not None, "the driver did not connect Unity's cancellation predicate"
        self.polls = 0

        def poll():
            self.polls += 1
            if self.polls == 1:
                assert support.wait_for(self.marker.exists, timeout=5)
                self.on_started()
            return original()

        self.cancel_check = poll
        return super().__call__(*args, **kwargs)


def _executor(data, tmp_path, source, on_started):
    marker = tmp_path / "editor-started.json"
    editor = _editor(tmp_path, "observed editor", source.replace("__MARKER__", repr(str(marker))))
    executor = object.__new__(_ObservedUnity)
    executor.lock = _relock(data, editor)
    executor.var_root = tmp_path / "executor-var"
    executor.keep_workspace, executor.timeout_s = False, 8
    executor.marker, executor.on_started = marker, on_started
    return executor


_FINISHING_EDITOR = """
import json, os, pathlib, sys, time
pathlib.Path(sys.argv[sys.argv.index("-logFile") + 1]).write_text("retained editor log\\n")
print("editor started", flush=True)
pathlib.Path(__MARKER__).write_text(json.dumps({"parent": os.getpid()}))
time.sleep(0.7)
print("editor finished naturally", flush=True)
sys.exit(3)
"""

_LONG_EDITOR = """
import json, os, pathlib, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
pathlib.Path(sys.argv[sys.argv.index("-logFile") + 1]).write_text("retained editor log\\n")
print("editor started", flush=True)
pathlib.Path(__MARKER__).write_text(json.dumps({"parent": os.getpid(), "child": child.pid}))
time.sleep(300)
"""


def _execute_reference(driver, run_id):
    summary = PipelineSummary(run_id=run_id)
    driver._register_worker()
    driver._plan(run_id, summary)
    driver._generate(run_id, summary)
    driver.scheduler.apply_events(run_id)
    driver._ensure_jobs(run_id, summary)
    driver.scheduler.apply_events(run_id)
    driver._execute_jobs(run_id, summary)
    return summary


@pytest.mark.parametrize(
    "fault", [_database_fault, _pool_fault], ids=["disconnect", "pool-timeout"]
)
def test_driver_database_poll_fault_does_not_kill_editor_or_discard_logs(
    db_engine, run_repository, pinned_fixture, tmp_path, monkeypatch, fault
):
    data, _, _ = pinned_fixture
    run = _create_run(run_repository)
    queries = 0

    def on_started():
        original = driver._run_row

        def disconnect_once(run_id):
            nonlocal queries
            queries += 1
            if queries == 1:
                raise fault()
            return original(run_id)

        monkeypatch.setattr(driver, "_run_row", disconnect_once)

    executor = _executor(data, tmp_path, _FINISHING_EDITOR, on_started)
    driver = _pipeline(db_engine, tmp_path, executor)
    with driver.owning(run.run_id):
        _execute_reference(driver, run.run_id)
    assert queries == 1, "cancellation queries must be bounded, not one per process poll"
    with driver.sessions() as tx:
        job = tx.scalar(select(JobRow).where(JobRow.run_id == run.run_id))
        assert job is not None and job.error_code == ErrorCode.UNITY_COMPILE_ERROR
        assert job.error_json is not None and job.error_json["logs"]
        refs = job.error_json["logs"]
    logs = [driver.store.get(ref["storage_key"]) for ref in refs]
    assert any(b"editor finished naturally" in log for log in logs)
    assert any(b"retained editor log" in log for log in logs)
    assert not list((executor.var_root / "ws").iterdir())
    pids = json.loads(executor.marker.read_text())
    assert not support.pid_alive(pids["parent"])


def test_lost_run_ownership_stops_editor_tree_and_retains_unpublished_diagnostics(
    db_engine, run_repository, pinned_fixture, tmp_path
):
    data, _, _ = pinned_fixture
    run = _create_run(run_repository)

    def take_over():
        with db_engine.begin() as tx:
            tx.execute(
                update(SchedulerLeaseRow)
                .where(SchedulerLeaseRow.run_id == run.run_id)
                .values(
                    owner_id="successor-driver",
                    fencing_token=SchedulerLeaseRow.fencing_token + 1,
                    expires_at=datetime.now(UTC) + timedelta(seconds=60),
                )
            )

    executor = _executor(data, tmp_path, _LONG_EDITOR, take_over)
    driver = _pipeline(db_engine, tmp_path, executor)
    try:
        with driver.owning(run.run_id):
            started = time.monotonic()
            _execute_reference(driver, run.run_id)
        assert time.monotonic() - started < 7, "a lost driver must stop before the stage timeout"
        pids = json.loads(executor.marker.read_text())
        assert all(not support.pid_alive(pid) for pid in pids.values())
        retained = list(driver.workspace_root.rglob("build.process.log"))
        assert len(retained) == 1 and b"editor started" in retained[0].read_bytes()
        assert not list((executor.var_root / "ws").iterdir())
        with driver.sessions() as tx:
            job = tx.scalar(select(JobRow).where(JobRow.run_id == run.run_id))
            assert job is not None and job.status == "RUNNING"
            assert job.error_json is None and job.manifest_json is None
            row = tx.get(RunRow, run.run_id)
            assert row is not None and row.status == "EXPLORING" and not row.cancel_requested
    finally:
        if executor.marker.exists():
            for pid in json.loads(executor.marker.read_text()).values():
                support.force_kill(pid)


def test_operator_cancel_stops_the_editor_behind_the_commands_timing_wrapper(
    db_engine, run_repository, pinned_fixture, tmp_path
):
    """Every command that drives Unity (`run`, `reference`, `defect-repair`, `benchmark`) wraps the
    UnityExecutor in a TimedExecutor; the run's cancellation must still reach the running editor."""
    data, _, _ = pinned_fixture
    run = _create_run(run_repository)
    marker = tmp_path / "editor-started.json"
    editor = _editor(
        tmp_path, "timed editor", _LONG_EDITOR.replace("__MARKER__", repr(str(marker)))
    )
    unity = object.__new__(UnityExecutor)
    unity.lock = _relock(data, editor)
    unity.var_root = tmp_path / "executor-var"
    unity.keep_workspace, unity.timeout_s = False, 20
    driver = _pipeline(db_engine, tmp_path, TimedExecutor(unity))

    def cancel_once_the_editor_runs():
        if support.wait_for(marker.exists, timeout=20):
            run_repository.request_cancel(
                run.run_id,
                Caller(caller_id="operator-test", role=CallerRole.OPERATOR),
                "cancel-running-editor",
                "operator cancelled a running editor",
            )

    canceller = threading.Thread(target=cancel_once_the_editor_runs, daemon=True)
    canceller.start()
    try:
        started = time.monotonic()
        summary = driver.run_until_terminal(run.run_id, max_steps=2)
        elapsed = time.monotonic() - started
        canceller.join(timeout=5)
        assert elapsed < 15, "a cancelled run must stop its editor before the 20 s stage timeout"
        pids = json.loads(marker.read_text())
        assert not support.pid_alive(pids["parent"])
        assert support.wait_for(lambda: not support.pid_alive(pids["child"]), timeout=15)
        assert summary.status == "CANCELLED" and summary.terminal
        with driver.sessions() as tx:
            job = tx.scalar(select(JobRow).where(JobRow.run_id == run.run_id))
            assert job is not None and job.status == "CANCELLED"
            assert job.error_code == ErrorCode.CANCELLED and job.manifest_json is None
            assert job.error_json is not None and job.error_json["logs"]
            refs = job.error_json["logs"]
        logs = [driver.store.get(ref["storage_key"]) for ref in refs]
        assert any(b"editor started" in log for log in logs)
        assert not list((unity.var_root / "ws").iterdir())
    finally:
        if marker.exists():
            for pid in json.loads(marker.read_text()).values():
                support.force_kill(pid)


class _FinishingAfterCancellation(UnityExecutor):
    def __init__(self, engine):
        self.engine = engine
        self.predicate_results: list[bool] = []

    def __call__(self, job, spec, episode, out_dir, **kwargs):
        assert self.cancel_check is not None
        with self.engine.begin() as tx:
            tx.execute(update(RunRow).where(RunRow.id == job.run_id).values(cancel_requested=True))
        self.predicate_results.append(self.cancel_check())
        # A process can exit between polls: the driver's post-run path still cancels its job.
        return simulated_executor(job, spec, episode, out_dir, **kwargs)


def test_driver_post_run_cancellation_fails_job_and_finalizes_cancelled_result(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    executor = _FinishingAfterCancellation(db_engine)
    driver = _pipeline(db_engine, tmp_path, executor)
    summary = driver.run_until_terminal(run.run_id, max_steps=2)
    assert executor.predicate_results == [True]
    assert summary.status == "CANCELLED" and summary.terminal
    with driver.sessions() as tx:
        row = tx.get(RunRow, run.run_id)
        job = tx.scalar(select(JobRow).where(JobRow.run_id == run.run_id))
        assert (
            job is not None and job.status == "CANCELLED" and job.error_code == ErrorCode.CANCELLED
        )
        assert job.manifest_json is None
        assert row is not None and row.result_json is not None
        assert row.result_json["status"] == "CANCELLED"
