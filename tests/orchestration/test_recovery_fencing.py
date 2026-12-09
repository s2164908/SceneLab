"""A standalone recovery pass must stop authoritative writes after losing its run lease.

These races use the disposable PostgreSQL fixture and real recovery operations. The synchronization
wrapper only pauses immediately before an operation; after takeover it invokes the real method.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from scenelab.contracts.agents import AgentRole, InvocationContext, ModelQuote
from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.orchestration.scheduler import Scheduler
from scenelab.storage.models import (
    CandidateRow,
    ConsumerReceiptRow,
    EventRow,
    InvocationRow,
    JobRow,
    OutboxRow,
    RunRow,
    SchedulerLeaseRow,
    WorkerRow,
)
from tests.orchestration.test_chaos import _parent
from tests.orchestration.test_scheduler import _append_child_event, _run


def _persisted_state(engine: Any, run_id: UUID) -> dict[str, Any]:
    """State a superseded recovery must not mutate, including event application receipts."""
    with Session(engine) as tx:
        run = tx.get(RunRow, run_id)
        assert run is not None
        return {
            "run": (run.status, run.revision, run.terminal_reason, run.cancel_requested),
            "invocations": list(
                tx.execute(
                    select(
                        InvocationRow.id,
                        InvocationRow.status,
                        InvocationRow.actual_usd,
                        InvocationRow.output_json,
                        InvocationRow.ended_at,
                    )
                    .where(InvocationRow.run_id == run_id)
                    .order_by(InvocationRow.id)
                )
            ),
            "jobs": list(
                tx.execute(
                    select(
                        JobRow.id,
                        JobRow.status,
                        JobRow.attempt,
                        JobRow.fencing_token,
                        JobRow.lease_owner,
                        JobRow.lease_expires_at,
                        JobRow.error_code,
                        JobRow.error_json,
                    )
                    .where(JobRow.run_id == run_id)
                    .order_by(JobRow.id)
                )
            ),
            "candidates": list(
                tx.execute(
                    select(
                        CandidateRow.id,
                        CandidateRow.parent_id,
                        CandidateRow.status,
                    )
                    .where(CandidateRow.run_id == run_id)
                    .order_by(CandidateRow.id)
                )
            ),
            "events": list(
                tx.execute(
                    select(
                        EventRow.id,
                        EventRow.revision,
                        EventRow.type,
                        EventRow.payload_hash,
                    )
                    .where(EventRow.run_id == run_id)
                    .order_by(EventRow.revision)
                )
            ),
            "outbox": list(
                tx.execute(
                    select(
                        OutboxRow.event_id,
                        OutboxRow.attempts,
                        OutboxRow.published_at,
                    )
                    .join(EventRow, EventRow.id == OutboxRow.event_id)
                    .where(EventRow.run_id == run_id)
                    .order_by(OutboxRow.event_id)
                )
            ),
            "receipts": list(
                tx.execute(
                    select(
                        ConsumerReceiptRow.consumer_id,
                        ConsumerReceiptRow.event_id,
                    )
                    .join(EventRow, EventRow.id == ConsumerReceiptRow.event_id)
                    .where(EventRow.run_id == run_id)
                    .order_by(ConsumerReceiptRow.consumer_id, ConsumerReceiptRow.event_id)
                )
            ),
        }


def _seed_stale_invocation(manager: RecoveryManager, run_id: UUID) -> None:
    now = datetime.now(UTC)
    ledger = manager.scheduler.ledger
    record = ledger.reserve(
        InvocationContext(
            run_id=run_id,
            agent_role=AgentRole.PLANNER,
            idempotency_key="recovery-fencing-sent",
            policy_version="policy_v1",
            max_output_tokens=512,
            deadline_at=now + timedelta(minutes=5),
        ),
        ModelQuote(
            model_id="offline-fencing-fixture",
            input_tokens_upper_bound=1000,
            max_output_tokens=512,
            repair_attempts=0,
            cost_upper_bound_usd=Decimal("1.00"),
            price_table_sha256="a" * 64,
            expires_at=now + timedelta(minutes=5),
        ),
        input_hash="a" * 64,
        prompt_hash="b" * 64,
    )
    ledger.mark_sent(record.invocation_id)
    with Session(manager.engine) as tx, tx.begin():
        tx.execute(
            update(InvocationRow)
            .where(InvocationRow.id == record.invocation_id)
            .values(started_at=now - timedelta(minutes=10))
        )


def _seed_expired_job(manager: RecoveryManager, run_id: UUID, parent: Any) -> None:
    worker_id = f"recovery-fencing-{uuid4().hex[:12]}"
    with Session(manager.engine) as tx, tx.begin():
        tx.add(WorkerRow(id=worker_id, hardware_profile={}, enabled=True, capabilities={}))
    job = ExecutionJob(
        job_id=uuid4(),
        run_id=run_id,
        candidate_id=parent.candidate_id,
        candidate_snapshot_sha256=parent.spec_sha256,
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.READY,
        fencing_token=0,
    )
    with manager.jobs.transaction() as tx:
        manager.jobs.create_job(tx, job)
    manager.jobs.claim_job(job.job_id, worker_id, "fencing-claim")
    with Session(manager.engine) as tx, tx.begin():
        tx.execute(
            update(JobRow)
            .where(JobRow.id == job.job_id)
            .values(
                status="RUNNING",
                lease_expires_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        )


@pytest.mark.parametrize(
    ("operation", "successor_reuses_owner"),
    [
        pytest.param("ledger", False, id="ledger"),
        pytest.param("jobs", False, id="jobs"),
        pytest.param("lifecycle", False, id="lifecycle"),
        pytest.param("events", False, id="events"),
        pytest.param("lifecycle", True, id="lifecycle-same-owner-new-token"),
    ],
)
def test_standalone_recovery_refuses_writes_after_lease_expiry_and_takeover(
    db_engine, run_repository, monkeypatch, operation, successor_reuses_owner
):  # type: ignore[no-untyped-def]
    """Reject stale invocation settlement, job reap, cancellation or child/receipt creation."""
    run = _run(run_repository)
    parent = _parent(run_repository, run)
    manager = RecoveryManager(db_engine)
    if operation == "ledger":
        _seed_stale_invocation(manager, run.run_id)
        target, name = manager.scheduler.ledger, "recover_stale_sent"
    elif operation == "jobs":
        _seed_expired_job(manager, run.run_id, parent)
        target, name = manager.jobs, "reap_expired"
    elif operation == "lifecycle":
        with Session(db_engine) as tx, tx.begin():
            tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(cancel_requested=True))
        target, name = manager.scheduler, "_lifecycle"
    else:
        _append_child_event(run_repository, run.run_id, parent.candidate_id)
        target, name = manager.scheduler, "apply_events"

    entered, proceed = threading.Event(), threading.Event()
    real_operation = getattr(target, name)
    errors: list[BaseException] = []

    def pause_before_real_operation(*args: Any, **kwargs: Any) -> Any:
        entered.set()
        assert proceed.wait(30), "test did not release the paused recovery operation"
        return real_operation(*args, **kwargs)

    def recover() -> None:
        try:
            manager.recover_run(run.run_id)
        except BaseException as exc:
            errors.append(exc)

    monkeypatch.setattr(target, name, pause_before_real_operation)
    thread = threading.Thread(target=recover, daemon=True)
    successor = Scheduler(
        db_engine,
        owner_id=manager.scheduler.owner_id if successor_reuses_owner else "successor-driver",
    )
    try:
        thread.start()
        assert entered.wait(30), "recovery did not reach the guarded operation"
        before = _persisted_state(db_engine, run.run_id)
        with Session(db_engine) as tx, tx.begin():
            lease = tx.get(SchedulerLeaseRow, run.run_id, with_for_update=True)
            assert lease is not None and lease.owner_id == manager.scheduler.owner_id
            old_token = lease.fencing_token
            lease.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        taken = successor.acquire_run_lease(run.run_id, datetime.now(UTC))
        assert taken is not None and taken.fencing_token > old_token
    finally:
        proceed.set()
        thread.join(30)
    assert not thread.is_alive(), "stale recovery did not return after takeover"
    assert _persisted_state(db_engine, run.run_id) == before, operation
    assert len(errors) == 1 and isinstance(errors[0], SceneLabError), errors
    assert errors[0].code == "STALE_LEASE"
    with Session(db_engine) as tx:
        lease = tx.get(SchedulerLeaseRow, run.run_id)
        assert lease is not None
        assert (lease.owner_id, lease.fencing_token) == (taken.owner_id, taken.fencing_token)
        assert lease.expires_at > datetime.now(UTC), "stale recovery released its successor's lease"
