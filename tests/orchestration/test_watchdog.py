"""Bounded standalone recovery watchdog; all cleanup targets are scratch paths."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import update
from sqlalchemy.orm import sessionmaker

from scenelab import cli
from scenelab.contracts.errors import SceneLabError
from scenelab.orchestration.recovery import RecoverySummary
from scenelab.storage.models import RunRow
from tests.orchestration.test_scheduler import _run


def _watchdog_types():
    from scenelab.orchestration.watchdog import Watchdog, WatchdogConfig

    return Watchdog, WatchdogConfig


class FakeRecovery:
    def __init__(self, engine):
        self.scheduler = SimpleNamespace(sessions=sessionmaker(engine))
        self.attempted = []
        self.failures = {}
        self.workspace_calls = []
        self.artifact_calls = []
        self.workspace_failure = None
        self.artifact_failure = None

    def recover_run(self, run_id):
        self.attempted.append(run_id)
        if run_id in self.failures:
            raise self.failures[run_id]
        return RecoverySummary(
            run_id=run_id, status="EXPLORING", events_applied=2, jobs_reconciled=1
        )

    def cleanup_workspaces(self, **kwargs):
        self.workspace_calls.append(kwargs)
        if self.workspace_failure:
            raise self.workspace_failure
        return SimpleNamespace(scanned=3, removed=["private-workspace"], retained=[], failed=[])

    def cleanup_raw_evidence(self, **kwargs):
        self.artifact_calls.append(kwargs)
        if self.artifact_failure:
            raise self.artifact_failure
        return 2

    def cursors(self):
        return {}

    def restore_cursors(self, saved):
        self.restored = saved


def test_cycle_is_bounded_fair_and_skips_terminal_runs(db_engine, run_repository, tmp_path):
    Watchdog, WatchdogConfig = _watchdog_types()
    runs = [_run(run_repository).run_id for _ in range(4)]
    terminal = _run(run_repository).run_id
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == terminal).values(status="CANCELLED"))
    manager = FakeRecovery(db_engine)
    manager.failures[min(runs)] = SceneLabError("secret-url", code="STALE_LEASE")
    watchdog = Watchdog(
        manager,
        store=object(),
        workspaces_root=tmp_path / "workspaces",
        diagnostics_root=tmp_path / "diagnostics",
        config=WatchdogConfig(max_runs=2, max_workspaces=3, max_artifacts=4),
    )

    first = watchdog.cycle()
    second = watchdog.cycle()
    assert manager.attempted == sorted(runs)
    assert len(first.runs) == 1 and len(second.runs) == 2
    # A run another owner holds (a live driver) is skipped; that is not an error.
    assert first.errors == [] and "secret-url" not in json.dumps(first.as_dict())
    assert first.runs_skipped == [{"run_id": str(min(runs)), "code": "STALE_LEASE"}]
    assert first.runs[0]["events_applied"] == 2
    assert first.runs[0]["jobs_reconciled"] == 1
    assert manager.workspace_calls[0]["max_items"] == 3
    assert manager.workspace_calls[0]["retention_hours"] == 24
    assert manager.workspace_calls[0]["diagnostics_root"] == tmp_path / "diagnostics"
    assert manager.artifact_calls[0]["max_items"] == 4
    assert manager.artifact_calls[0]["retention_days"] == 14
    watchdog.cycle()
    assert manager.attempted[-2:] == sorted(runs)[:2]
    assert terminal not in manager.attempted


def test_cycle_continues_after_failures_without_exposing_exception_or_paths(
    db_engine, run_repository, tmp_path
):
    Watchdog, WatchdogConfig = _watchdog_types()
    run_id = _run(run_repository).run_id
    manager = FakeRecovery(db_engine)
    manager.failures[run_id] = RuntimeError("postgresql://password@private-host")
    manager.workspace_failure = OSError("private-workspace")
    watchdog = Watchdog(
        manager,
        store=object(),
        workspaces_root=tmp_path / "private-workspace",
        diagnostics_root=tmp_path / "private-diagnostics",
        config=WatchdogConfig(),
    )

    result = watchdog.cycle()
    payload = json.dumps(result.as_dict())
    assert result.artifacts_deleted == 2
    assert [error["scope"] for error in result.errors] == ["run", "workspaces"]
    assert {error["code"] for error in result.errors} == {"INTERNAL_ERROR"}
    assert "password" not in payload and "private-" not in payload
    assert len(manager.artifact_calls) == 1


def test_selection_failure_does_not_halt_retention_stages(tmp_path):
    Watchdog, WatchdogConfig = _watchdog_types()
    manager = FakeRecovery(None)

    def unavailable_session():
        raise RuntimeError("postgresql://password@private-host")

    manager.scheduler.sessions = unavailable_session
    watchdog = Watchdog(
        manager,
        store=object(),
        workspaces_root=tmp_path / "workspaces",
        diagnostics_root=tmp_path / "diagnostics",
        config=WatchdogConfig(),
    )
    result = watchdog.cycle()
    assert result.runs_scanned == 0
    assert result.errors == [{"scope": "runs", "code": "INTERNAL_ERROR"}]
    assert result.workspaces_removed == 1 and result.artifacts_deleted == 2
    assert "private" not in json.dumps(result.as_dict())


def test_artifact_outage_is_observable_and_does_not_halt_next_cycle(db_engine, tmp_path):
    Watchdog, WatchdogConfig = _watchdog_types()
    manager = FakeRecovery(db_engine)
    manager.artifact_failure = SceneLabError("private-bucket", code="ARTIFACT_STORE_UNAVAILABLE")
    watchdog = Watchdog(
        manager,
        store=object(),
        workspaces_root=tmp_path / "workspaces",
        diagnostics_root=tmp_path / "diagnostics",
        config=WatchdogConfig(),
    )
    result = watchdog.cycle()
    assert result.errors == [{"scope": "artifacts", "code": "ARTIFACT_STORE_UNAVAILABLE"}]
    assert result.artifacts_deleted == 0 and result.workspaces_removed == 1
    manager.artifact_failure = None
    assert watchdog.cycle().artifacts_deleted == 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_runs": 0},
        {"max_workspaces": -1},
        {"max_artifacts": 0},
        {"max_runs": 1.5},
        {"max_workspaces": True},
        {"retention_days": 0},
        {"retention_hours": -1},
        {"interval_seconds": 0},
        {"interval_seconds": float("inf")},
        {"interval_seconds": float("nan")},
    ],
)
def test_configuration_rejects_invalid_bounds(kwargs):
    _, WatchdogConfig = _watchdog_types()
    with pytest.raises(ValueError):
        WatchdogConfig(**kwargs)


def test_watchdog_command_once_uses_scratch_targets_and_disposable_database(
    db_engine, run_repository, tmp_path, monkeypatch, capsys
):
    from scenelab.commands import watchdog as command

    run_id = _run(run_repository).run_id
    manager = FakeRecovery(db_engine)
    monkeypatch.setattr(command, "RecoveryManager", lambda *args, **kwargs: manager)
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path))
    code = cli.main(["watchdog", "--once", "--database-url", db_engine.test_database_url])
    result = json.loads(capsys.readouterr().out)
    assert code == cli.EXIT_OK
    assert result["runs"][0]["run_id"] == str(run_id)
    assert result["artifacts_deleted"] == 2
    assert manager.workspace_calls[0]["workspaces_root"] == tmp_path / "ws"
    assert manager.workspace_calls[0]["diagnostics_root"] == tmp_path / "diagnostics" / "workspaces"
    assert "private-workspace" not in json.dumps(result)


def test_watchdog_command_once_integrates_empty_disposable_database_and_scratch_paths(
    db_engine, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path))
    code = cli.main(["watchdog", "--once", "--database-url", db_engine.test_database_url])
    result = json.loads(capsys.readouterr().out)
    assert code == cli.EXIT_OK
    assert result["runs_scanned"] == 0 and result["runs"] == []
    assert result["workspaces_scanned"] == 0 and result["artifacts_deleted"] == 0
    assert result["errors"] == []


def test_watchdog_command_interrupt_disposes_engine_and_reports_clean_stop(monkeypatch, capsys):
    from scenelab.commands import watchdog as command

    disposed = []
    engine = SimpleNamespace(dispose=lambda: disposed.append(True))
    monkeypatch.setattr(command, "create_database_engine", lambda url: engine)
    monkeypatch.setattr(command, "Scheduler", lambda *args, **kwargs: object())
    monkeypatch.setattr(command, "RecoveryManager", lambda *args, **kwargs: object())
    monkeypatch.setattr(command, "LocalArtifactStore", lambda path: object())
    result = SimpleNamespace(errors=[], as_dict=lambda: {"runs": [], "errors": []})
    monkeypatch.setattr(
        command, "Watchdog", lambda *args, **kwargs: SimpleNamespace(cycle=lambda: result)
    )

    def interrupted_sleep(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(command, "sleep", interrupted_sleep)
    emitted = []
    monkeypatch.setattr(command, "emit", emitted.append)
    code = cli.main(["watchdog", "--database-url", "postgresql://test-only"])
    assert code == cli.EXIT_OK
    assert disposed == [True]
    assert emitted == [{"runs": [], "errors": []}, {"stopped": True}]


def test_watchdog_command_rejects_missing_database_url(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert cli.main(["watchdog", "--once"]) == cli.EXIT_INVALID
    assert "DATABASE_URL" in capsys.readouterr().out


def test_watchdog_command_sanitizes_setup_errors(capsys):
    assert (
        cli.main(["watchdog", "--once", "--database-url", "private-password"]) == cli.EXIT_FAILURE
    )
    result = json.loads(capsys.readouterr().out)
    assert result == {"errors": [{"scope": "watchdog", "code": "INTERNAL_ERROR"}]}


def test_watchdog_command_validates_limits_before_connecting(capsys):
    assert (
        cli.main(["watchdog", "--once", "--database-url", "private-password", "--max-runs", "0"])
        == cli.EXIT_INVALID
    )
    assert json.loads(capsys.readouterr().out) == {"error": "max_runs must be a positive integer"}


def test_repeated_once_invocations_rotate_through_the_runs(
    db_engine, run_repository, tmp_path, monkeypatch, capsys
):
    """Each ``--once`` is a new process, so the batch position has to outlive it."""
    runs = sorted(_run(run_repository).run_id for _ in range(3))
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path))
    args = ["watchdog", "--once", "--max-runs", "2", "--database-url", db_engine.test_database_url]
    seen = []
    for _ in range(3):
        assert cli.main(args) == cli.EXIT_OK
        seen.append([entry["run_id"] for entry in json.loads(capsys.readouterr().out)["runs"]])
    expected = [str(run_id) for run_id in runs]
    assert seen == [expected[:2], expected[2:], expected[:2]]


def test_an_unreadable_state_file_starts_over_and_is_rewritten(
    db_engine, run_repository, tmp_path, monkeypatch, capsys
):
    run_id = _run(run_repository).run_id
    state = tmp_path / "state.json"
    state.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path))
    args = ["watchdog", "--once", "--state", str(state)]
    assert cli.main([*args, "--database-url", db_engine.test_database_url]) == cli.EXIT_OK
    assert json.loads(capsys.readouterr().out)["runs"][0]["run_id"] == str(run_id)
    assert json.loads(state.read_text(encoding="utf-8"))["runs"] == str(run_id)


def test_recovery_cursors_round_trip_and_malformed_ones_start_over(db_engine, tmp_path):
    from scenelab.orchestration.recovery import RecoveryManager

    root = tmp_path / "ws"
    for name in ("aaaaaaaa", "bbbbbbbb"):
        (root / name).mkdir(parents=True)
    manager = RecoveryManager(db_engine)
    manager.cleanup_workspaces(workspaces_root=root, diagnostics_root=tmp_path / "d", max_items=1)
    saved = manager.cursors()
    assert saved["workspaces"] == {str(root.resolve()): "aaaaaaaa"}
    restored = RecoveryManager(db_engine)
    restored.restore_cursors(json.loads(json.dumps(saved)))
    assert restored.cursors() == saved
    restored.restore_cursors({"artifacts": "not-a-uuid", "manifests": [1], "workspaces": {"x": 3}})
    assert restored.cursors() == {"artifacts": None, "manifests": None, "workspaces": {}}


def test_back_to_back_cycles_leave_every_run_free_for_a_fresh_owner(
    db_engine, run_repository, tmp_path
):
    """Cycles closer together than the 30 s lease (an interval under 30 s) must not hold runs."""
    from scenelab.orchestration.recovery import RecoveryManager
    from scenelab.storage.artifacts import InMemoryArtifactStore

    Watchdog, WatchdogConfig = _watchdog_types()
    runs = [_run(run_repository).run_id for _ in range(3)]
    watchdog = Watchdog(
        RecoveryManager(db_engine),
        store=InMemoryArtifactStore(),
        workspaces_root=tmp_path / "ws",
        diagnostics_root=tmp_path / "diagnostics",
        config=WatchdogConfig(),
    )
    for _ in range(2):
        assert watchdog.cycle().errors == []
    for run_id in runs:  # what `scenelab run --resume` does first, with a fresh owner
        assert RecoveryManager(db_engine).recover_run(run_id).run_id == run_id


def test_run_resume_succeeds_right_after_a_watchdog_cycle(db_engine, tmp_path, monkeypatch, capsys):
    """The audit's reproduction: ``scenelab watchdog --once``, then ``scenelab run --resume``."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from scenelab.eval.prompt_run import default_prompt, run_prompt_case
    from scenelab.storage.artifacts import LocalArtifactStore
    from tests.eval.test_prompt_run import _VisionCrash

    out = tmp_path / "out"
    with pytest.raises(RuntimeError, match="host went away"):
        run_prompt_case(
            db_engine,
            _VisionCrash(),
            prompt=default_prompt(),
            condition="D",
            workspace_root=out / "workspaces",
            store=LocalArtifactStore(out / "store"),
        )
    with Session(db_engine) as session:
        run_id = session.scalars(select(RunRow.id).order_by(RunRow.created_at.desc())).first()
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path / "var"))
    url = db_engine.test_database_url
    store = ["--store", str(out / "store")]
    assert cli.main(["watchdog", "--once", "--database-url", url, *store]) == cli.EXIT_OK
    cycle = json.loads(capsys.readouterr().out)
    assert [entry["run_id"] for entry in cycle["runs"]] == [str(run_id)]
    code = cli.main(["run", "--resume", str(run_id), "--out", str(out), "--database-url", url])
    report = json.loads(capsys.readouterr().out)
    assert code == cli.EXIT_OK, report
    assert report["resumed"] is True and report["accepted"] is True


@pytest.mark.parametrize("via_environment", [False, True])
def test_watchdog_rebuilds_configured_redis_hints_and_closes_client(
    db_engine, run_repository, tmp_path, monkeypatch, capsys, via_environment
):
    import fakeredis
    import redis

    from tests.orchestration.test_recovery_safety import _expired_job

    run, job = _expired_job(db_engine, run_repository)
    transport = fakeredis.FakeRedis()
    urls, closed = [], []

    def configured(url, **kwargs):
        urls.append(url)
        return transport

    monkeypatch.setattr(redis.Redis, "from_url", configured)
    monkeypatch.setattr(transport, "close", lambda: closed.append(True))
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path))
    args = ["watchdog", "--once", "--database-url", db_engine.test_database_url]
    if via_environment:
        monkeypatch.setenv("REDIS_URL", "redis://fake-only")
    else:
        monkeypatch.delenv("REDIS_URL", raising=False)
        args.extend(["--redis-url", "redis://fake-only"])
    assert cli.main(args) == cli.EXIT_OK
    result = json.loads(capsys.readouterr().out)
    assert urls == ["redis://fake-only"] and closed == [True]
    assert result["runs"][0]["hints_published"] >= 1
    hints = transport.lrange(f"scenelab:hints:{run.run_id}", 0, -1)
    assert any(str(job.job_id) in hint.decode() for hint in hints)
