"""Restart, Redis-loss, worker-loss and model-timeout recovery (plan T17, single worker)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import fakeredis
from sqlalchemy import select, text, update

from scenelab.contracts.agents import AgentRole, InvocationContext, ModelQuote
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.orchestration.scheduler import Scheduler
from scenelab.storage.models import JobRow
from tests.orchestration.test_scheduler import (
    _append_child_event,
    _candidate_ids,
    _run,
)
from tests.trace_support import trace_dir

REPO = Path(__file__).resolve().parents[2]


def _parent(run_repository, run):  # type: ignore[no-untyped-def]
    from tests.agents.critic_support import clean_spec

    spec = clean_spec()
    with run_repository.transaction() as tx:
        return run_repository.create_candidate(tx, run.run_id, None, spec, None, "chaos-parent")


def test_scheduler_restart_and_redis_loss_never_duplicate_events(db_engine, run_repository):
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    _append_child_event(run_repository, run.run_id, parent.candidate_id)
    # The event is committed to PostgreSQL but nothing has consumed it yet: this is the state a
    # crash between the database commit and the Redis publish leaves behind.
    before = _candidate_ids(db_engine, run.run_id)
    first = Scheduler(db_engine, redis=fakeredis.FakeRedis(), clock=lambda: datetime.now(UTC))
    summary = first.tick(datetime.now(UTC))
    assert summary.events_applied >= 1
    after_first = _candidate_ids(db_engine, run.run_id)
    assert len(after_first) == len(before) + 1
    # Restart with an empty Redis and rebuild from the database: no second child appears.
    restarted = Scheduler(db_engine, redis=fakeredis.FakeRedis(), clock=lambda: datetime.now(UTC))
    restarted.redis.flushall()
    again = restarted.tick(datetime.now(UTC))
    assert again.events_applied == 0
    restarted.rebuild_transport(run.run_id)
    assert _candidate_ids(db_engine, run.run_id) == after_first
    pending = restarted.consumer.pending(Scheduler.consumer_id, run_id=run.run_id)
    assert pending == []


def test_redis_loss_rebuilds_hints_without_duplicating_graph(db_engine, run_repository):
    from scenelab.contracts.events import EventType

    run = _run(run_repository)
    parent = _parent(run_repository, run)
    view = run_repository.get_run(run.run_id)
    with run_repository.transaction() as tx:
        run_repository.append_event(
            tx,
            run.run_id,
            view.revision,
            EventType.JOB_CREATED,
            {
                "job_id": str(uuid.uuid4()),
                "candidate_id": str(parent.candidate_id),
                "candidate_snapshot_sha256": parent.spec_sha256,
                "kind": "reference",
                "seed": 11,
            },
        )
    redis = fakeredis.FakeRedis()
    scheduler = Scheduler(db_engine, redis=redis, clock=lambda: datetime.now(UTC))
    scheduler.tick(datetime.now(UTC))
    with db_engine.connect() as connection:
        jobs_before = len(list(connection.execute(select(JobRow)).scalars()))
    redis.flushall()
    hints = scheduler.rebuild_transport(run.run_id)
    assert hints >= 1 and redis.llen(f"scenelab:hints:{run.run_id}") >= 1
    scheduler.tick(datetime.now(UTC))
    with db_engine.connect() as connection:
        jobs_after = len(list(connection.execute(select(JobRow)).scalars()))
    assert jobs_after == jobs_before


def test_worker_termination_recovers_once_then_fails(db_engine, run_repository):
    from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
    from scenelab.orchestration.leases import JobRepository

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
    job = ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=run.run_id,
        candidate_id=parent.candidate_id,
        candidate_snapshot_sha256=parent.spec_sha256,
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    with jobs.transaction() as tx:
        jobs.create_job(tx, job)
    jobs.claim_job(job.job_id, "unity-01", "claim-1")
    with db_engine.begin() as connection:
        connection.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    manager = RecoveryManager(db_engine, jobs=jobs)
    first = manager.recover_run(run.run_id)
    assert first.jobs_reaped == 1
    resumed = jobs.get_job(job.job_id)
    assert resumed.status.value == "READY" and resumed.attempt == 2
    jobs.claim_job(job.job_id, "unity-01", "claim-2")
    with db_engine.begin() as connection:
        connection.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    manager.recover_run(run.run_id)
    failed = jobs.get_job(job.job_id)
    assert failed.status.value == "FAILED" and failed.error_code == "WORKER_LOST"


# The process dies in ``commit_result``: after the executor uploaded its evidence, before the commit.
_LOST_BEFORE_COMMIT = """
import os, sys
from scenelab.orchestration.leases import JobRepository
def lost_before_commit(*args, **kwargs):
    os._exit(137)
JobRepository.commit_result = lost_before_commit
from scenelab import cli
sys.exit(cli.main(sys.argv[1:]))
"""


def test_a_driver_lost_after_upload_resumes_to_one_current_attempt_commit(
    db_engine, tmp_path, monkeypatch, capsys
):
    """The offline rehearsal of the T05 real step (WS2 item 8), through the operator's commands.

    ``scenelab run`` dies after its first job's evidence reached the store and before the commit;
    ``recover-run`` then ``run --resume`` must end with one committed result, the current attempt's.
    """
    import subprocess
    import sys

    from scenelab import cli
    from scenelab.storage.models import RunRow, SchedulerLeaseRow

    out = tmp_path / "restart-before-commit"
    url = db_engine.test_database_url
    command = ["run", "--database-url", url, "--condition", "B", "--out", str(out)]
    lost = subprocess.run(
        [sys.executable, "-c", _LOST_BEFORE_COMMIT, *command], capture_output=True, timeout=600
    )
    assert lost.returncode == 137, lost.stderr[-2000:]
    with db_engine.begin() as connection:
        run_id = connection.scalar(select(RunRow.id))
        [job] = connection.execute(select(JobRow)).all()
        assert (job.kind, job.status) == ("reference", "RUNNING")
        assert (job.attempt, job.fencing_token, job.manifest_json) == (1, 1, None)
        uploaded = {path for path in (out / "store").rglob("*") if path.is_file()}
        assert uploaded, "the lost attempt's evidence reached the store before the commit"
        # Both leases lapse unrenewed, as they do 30 s after a real loss.
        lapsed = datetime.now(UTC) - timedelta(seconds=1)
        connection.execute(update(JobRow).values(lease_expires_at=lapsed))
        connection.execute(update(SchedulerLeaseRow).values(expires_at=lapsed))
    monkeypatch.setenv("DATABASE_URL", url)
    assert cli.main(["recover-run", "--run-id", str(run_id)]) == cli.EXIT_OK
    report = json.loads(capsys.readouterr().out)
    assert report["jobs_reaped"] == 1
    assert [(j["status"], j["attempt"]) for j in report["jobs_after"]] == [("READY", 2)]
    cli.main(["run", "--resume", str(run_id), "--out", str(out)])
    with db_engine.begin() as connection:
        rows = connection.execute(select(JobRow).where(JobRow.kind == "reference")).all()
    [reference] = rows
    assert (reference.status, reference.attempt, reference.fencing_token) == ("SUCCEEDED", 2, 3)
    assert reference.manifest_json["attempt"] == 2
    assert reference.manifest_json["fencing_token"] == 3
    attempts = sorted(
        path.name for path in (out / "workspaces" / str(run_id)).glob(f"{reference.id}-a*")
    )
    assert attempts == [f"{reference.id}-a1", f"{reference.id}-a2"]


def test_model_timeout_recovers_to_indeterminate_without_resend(db_engine, run_repository):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine, clock=lambda: datetime.now(UTC))
    context = InvocationContext(
        run_id=run.run_id,
        agent_role=AgentRole.PLANNER,
        idempotency_key="chaos-invocation",
        policy_version="policy_v1",
        max_output_tokens=512,
        deadline_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    quote = ModelQuote(
        model_id="mock-model-v1",
        input_tokens_upper_bound=1000,
        max_output_tokens=512,
        repair_attempts=1,
        cost_upper_bound_usd=1.0,
        price_table_sha256="a" * 64,
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    record = scheduler.ledger.reserve(context, quote, input_hash="i" * 64, prompt_hash="p" * 64)
    scheduler.ledger.mark_sent(record.invocation_id)
    manager = RecoveryManager(db_engine, scheduler=scheduler)
    summary = manager.recover_run(run.run_id, now=datetime.now(UTC) + timedelta(minutes=10))
    assert summary.invocations_recovered == 1
    stored = scheduler.ledger.lookup(run.run_id, "chaos-invocation")
    assert stored is not None and stored.status.value == "INDETERMINATE"
    spent, reserved = scheduler.ledger.usage(run.run_id)
    assert float(spent) == 1.0 and float(reserved) == 0.0


def test_worker_capabilities_and_single_worker_isolation(db_engine, run_repository):
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{\"gpu\": \"RTX 3060\"}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    manager = RecoveryManager(db_engine)
    capabilities = manager.worker_capabilities("unity-01")
    assert capabilities.enabled and capabilities.concurrent_worker_allowance == 1
    report = manager.check_worker_isolation(["unity-01"])
    assert report.incomplete and not report.parallel_execution_eligible
    assert "second" in report.reason
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-02', '{}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    eligible = manager.check_worker_isolation(["unity-01", "unity-02"])
    assert not eligible.parallel_execution_eligible and eligible.incomplete


def test_record_recovery_and_isolation_evidence(db_engine, run_repository, tmp_path):
    """Write the sanitized recovery/isolation trace the plan requires under artifacts/recovery/."""
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    _append_child_event(run_repository, run.run_id, parent.candidate_id)
    # The child event is committed but unconsumed: the state a crash between the database commit
    # and the Redis publish leaves behind. Recovery must apply it exactly once.
    restarted = Scheduler(db_engine, redis=fakeredis.FakeRedis(), clock=lambda: datetime.now(UTC))
    manager = RecoveryManager(db_engine, scheduler=restarted)
    branch = manager.recover_run(run.run_id)
    assert branch.events_applied >= 1
    before = len(_candidate_ids(db_engine, run.run_id))
    manager.recover_run(run.run_id)
    assert len(_candidate_ids(db_engine, run.run_id)) == before
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{\"gpu\": \"RTX 3060 Laptop\"}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    capabilities = manager.worker_capabilities("unity-01")
    isolation = manager.check_worker_isolation(["unity-01"])
    out = trace_dir("recovery", tmp_path)
    (out / "chaos-trace.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "run_id": str(run.run_id),
                "recover_after_restart": {
                    "events_applied": branch.events_applied,
                    "hints_published": branch.hints_published,
                    "jobs_reaped": branch.jobs_reaped,
                    "status": branch.status,
                    "terminal": branch.terminal,
                },
                "graph_candidate_count": len(_candidate_ids(db_engine, run.run_id)),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        newline="\n",
        encoding="utf-8",
    )
    (out / "isolation-report.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "capabilities": capabilities.model_dump(mode="json"),
                "isolation": isolation.model_dump(mode="json"),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        newline="\n",
        encoding="utf-8",
    )
    assert branch.terminal is False
    assert isolation.incomplete and not isolation.parallel_execution_eligible
