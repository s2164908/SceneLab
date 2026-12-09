"""Abandoned-workspace cleanup and the recovery/isolation CLI (plan T17)."""

from __future__ import annotations

import json
import os
import time
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from scenelab import cli
from scenelab.orchestration.recovery import RecoveryManager
from tests.orchestration.test_scheduler import _append_child_event, _candidate_ids, _run
from tests.trace_support import trace_dir, trace_file

REPO = Path(__file__).resolve().parents[2]


def test_abandoned_workspace_cleanup_removes_only_stale_directories(tmp_path):
    root = tmp_path / "ws"
    stale = root / "0aaae475"
    fresh = root / "958a6071"
    stale.mkdir(parents=True)
    fresh.mkdir(parents=True)
    (stale / "out").mkdir()
    payload = b"x" * 2048
    (stale / "out" / "rgb.png").write_bytes(payload)
    (fresh / "ProjectSettings").mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    # Symlinks need Developer Mode; the resolved-parent rule is still exercised on Windows.
    with suppress(OSError):
        os.symlink(root, root / "junction", target_is_directory=True)
    old = time.time() - 30 * 3600
    os.utime(stale, (old, old))
    (stale / ".scenelab-workspace.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "owner": "scenelab",
                "workspace_id": stale.name,
                "state": "finished",
                "pid": os.getpid(),
                "job_id": None,
                "updated_at": (datetime.now(UTC) - timedelta(hours=30)).isoformat(),
            }
        ),
        encoding="utf-8",
    )

    report = RecoveryManager(None).cleanup_workspaces(workspaces_root=root, retention_hours=24)

    assert report.scanned in {2, 3}
    assert report.removed == ["0aaae475"]
    assert report.removed_bytes >= len(payload)
    assert "958a6071" in report.retained
    assert report.failed == []
    assert not stale.exists() and fresh.is_dir()
    assert outside.read_text(encoding="utf-8") == "keep"


def test_cleanup_workspaces_is_a_noop_when_the_root_is_absent(tmp_path):
    report = RecoveryManager(None).cleanup_workspaces(workspaces_root=tmp_path / "missing")
    assert report.scanned == 0 and report.removed == []


def test_isolation_check_cli_records_the_single_worker_state(
    db_engine, capsys, monkeypatch, tmp_path
):
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{\"gpu\": \"RTX 3060\"}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    out = trace_dir("isolation", tmp_path)
    monkeypatch.setenv("DATABASE_URL", db_engine.test_database_url)
    code = cli.main(
        [
            "isolation-check",
            "--workers",
            "unity-01,unity-02",
            "--out",
            str(out),
        ]
    )
    assert code == cli.EXIT_OK
    captured = json.loads(capsys.readouterr().out)
    assert captured["isolation"]["incomplete"] is True
    assert captured["isolation"]["parallel_execution_eligible"] is False
    assert captured["isolation"]["concurrent_worker_allowance"] == 1
    assert [row["worker_id"] for row in captured["worker_capabilities"]] == [
        "unity-01",
        "unity-02",
    ]
    assert captured["worker_capabilities"][0]["enabled"] is True
    assert captured["worker_capabilities"][1]["enabled"] is False
    written = json.loads((out / "isolation-report.json").read_text(encoding="utf-8"))
    assert written["isolation"] == captured["isolation"]


def test_recover_run_cli_applies_unreceipted_events_once(
    db_engine, run_repository, capsys, monkeypatch, tmp_path
):
    run = _run(run_repository)
    from tests.orchestration.test_chaos import _parent

    parent = _parent(run_repository, run)
    _append_child_event(run_repository, run.run_id, parent.candidate_id)
    before = len(_candidate_ids(db_engine, run.run_id))
    out = trace_file("recovery/cli-recovery-summary.json", tmp_path)
    monkeypatch.setenv("DATABASE_URL", db_engine.test_database_url)
    code = cli.main(
        [
            "recover-run",
            "--run-id",
            str(run.run_id),
            "--out",
            str(out),
        ]
    )
    assert code == cli.EXIT_OK
    summary = json.loads(capsys.readouterr().out)
    assert summary["run_id"] == str(run.run_id)
    assert summary["terminal"] is False
    assert summary["events_applied"] >= 1
    assert summary["jobs_reconciled"] == 0
    assert len(_candidate_ids(db_engine, run.run_id)) == before + 1
    again = cli.main(["recover-run", "--run-id", str(run.run_id)])
    assert again == cli.EXIT_OK
    second = json.loads(capsys.readouterr().out)
    assert second["events_applied"] == 0
    assert len(_candidate_ids(db_engine, run.run_id)) == before + 1
    stored = json.loads(out.read_text(encoding="utf-8"))
    assert stored["events_applied"] == summary["events_applied"]


def test_recover_run_cli_records_each_job_before_and_after_the_pass(
    db_engine, run_repository, capsys, monkeypatch, tmp_path
):
    """The report is the worker-loss evidence (WS2 item 9): the lost job's attempt, token and lease
    before recovery and after it are recorded by the tool, not written up by hand."""
    import uuid

    from sqlalchemy import update

    from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
    from scenelab.orchestration.leases import JobRepository
    from scenelab.storage.models import JobRow
    from tests.orchestration.test_chaos import _parent

    run = _run(run_repository)
    parent = _parent(run_repository, run)
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    jobs = JobRepository(db_engine)
    job_id = uuid.uuid4()
    with jobs.transaction() as tx:
        jobs.create_job(
            tx,
            ExecutionJob(
                job_id=job_id,
                run_id=run.run_id,
                candidate_id=parent.candidate_id,
                candidate_snapshot_sha256=parent.spec_sha256,
                kind=JobKind.REFERENCE,
                seed=11,
                attempt=1,
                status=JobStatus.READY,
            ),
        )
    jobs.claim_job(job_id, "unity-01", "claim-1")
    with db_engine.begin() as connection:  # the worker died: its lease lapses unrenewed
        connection.execute(
            update(JobRow)
            .where(JobRow.id == job_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    out = tmp_path / "recovered.json"
    monkeypatch.setenv("DATABASE_URL", db_engine.test_database_url)
    assert cli.main(["recover-run", "--run-id", str(run.run_id), "--out", str(out)]) == cli.EXIT_OK
    assert json.loads(capsys.readouterr().out) == json.loads(out.read_text(encoding="utf-8"))
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["jobs_reaped"] == 1
    [before] = report["jobs_before"]
    [after] = report["jobs_after"]
    assert before["job_id"] == after["job_id"] == str(job_id)
    assert (before["kind"], before["seed"]) == ("reference", 11)
    assert (before["status"], before["attempt"], before["fencing_token"]) == ("RUNNING", 1, 1)
    assert before["lease_owner"] == "unity-01" and before["lease_expires_at"] is not None
    assert (after["status"], after["attempt"], after["fencing_token"]) == ("READY", 2, 2)
    assert after["lease_owner"] is None and after["lease_expires_at"] is None
    assert after["error_code"] is None and after["manifest_sha256"] is None


def test_recover_run_cli_fails_when_it_cannot_read_the_jobs_after_the_pass(
    db_engine, run_repository, capsys, monkeypatch, tmp_path
):
    """A pass that committed but whose after-snapshot failed must not report an empty job list as
    evidence with exit 0 (review of A2-007): the report says the after-state is missing and the
    command fails, with one JSON object on stdout."""
    from scenelab.commands import recover_run as command

    run = _run(run_repository)
    real = command._job_snapshots
    calls: list[int] = []

    def flaky(engine, run_id):
        calls.append(1)
        if len(calls) == 2:
            raise ConnectionError("TEST: the database went away after the pass")
        return real(engine, run_id)

    monkeypatch.setattr(command, "_job_snapshots", flaky)
    monkeypatch.setenv("DATABASE_URL", db_engine.test_database_url)
    out = tmp_path / "recovered.json"
    code = cli.main(["recover-run", "--run-id", str(run.run_id), "--out", str(out)])
    assert code == cli.EXIT_FAILURE
    report = json.loads(capsys.readouterr().out)  # one JSON document, not an error plus a report
    assert report == json.loads(out.read_text(encoding="utf-8"))
    assert report["jobs_after"] is None and report["jobs_after_error"] == "INTERNAL_ERROR"
    assert report["run_id"] == str(run.run_id) and len(calls) == 2


@pytest.mark.parametrize("redis_configured", [False, True])
def test_cli_recovery_cannot_impersonate_live_default_scheduler(
    db_engine, run_repository, monkeypatch, capsys, redis_configured
):
    import fakeredis
    import redis

    from scenelab.orchestration.scheduler import Scheduler

    run = _run(run_repository)
    live = Scheduler(db_engine)
    assert live._acquire_lease(run.run_id, datetime.now(UTC))
    monkeypatch.setenv("DATABASE_URL", db_engine.test_database_url)
    if redis_configured:
        monkeypatch.setenv("REDIS_URL", "redis://fake-only")
        monkeypatch.setattr(redis.Redis, "from_url", lambda *a, **k: fakeredis.FakeRedis())
    else:
        monkeypatch.delenv("REDIS_URL", raising=False)
    assert cli.main(["recover-run", "--run-id", str(run.run_id)]) == cli.EXIT_FAILURE
    assert "STALE_LEASE" in capsys.readouterr().out


@pytest.mark.parametrize("failure", ["pass", "lease_release"])
def test_cli_recovery_failure_still_closes_owned_resources(monkeypatch, capsys, failure):
    """The manager raises when the pass fails or when it cannot release the run's lease."""
    from types import SimpleNamespace
    from uuid import uuid4

    import redis

    from scenelab.contracts.errors import SceneLabError
    from scenelab.orchestration import recovery
    from scenelab.storage import database

    closed = []
    engine = SimpleNamespace(dispose=lambda: closed.append("engine"))
    transport = SimpleNamespace(close=lambda: closed.append("redis"))

    def rejected(*args, **kwargs):
        if failure == "pass":
            raise SceneLabError("store unavailable", code="ARTIFACT_STORE_UNAVAILABLE")
        raise RuntimeError("credential=never-print-this")

    manager = SimpleNamespace(recover_run=rejected)
    monkeypatch.setattr(database, "create_database_engine", lambda *a, **k: engine)
    monkeypatch.setattr(recovery, "RecoveryManager", lambda *a, **k: manager)
    monkeypatch.setattr(redis.Redis, "from_url", lambda *a, **k: transport)
    monkeypatch.setenv("DATABASE_URL", "postgresql://fake-only")
    monkeypatch.setenv("REDIS_URL", "redis://fake-only")
    assert cli.main(["recover-run", "--run-id", str(uuid4())]) == cli.EXIT_FAILURE
    output = capsys.readouterr()
    assert closed == ["redis", "engine"]
    assert "credential" not in output.out + output.err


def test_recover_run_cli_rejects_a_missing_database_url(capsys):
    code = cli.main(["recover-run", "--run-id", "00000000-0000-0000-0000-000000000000"])
    assert code == cli.EXIT_INVALID
    assert "DATABASE_URL" in capsys.readouterr().out
