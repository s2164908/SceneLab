"""Persistent dependency work must fence retries and never resend an uncertain provider call."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.runs import TaskStatus, TaskView
from scenelab.orchestration.scheduler import Scheduler, task_invocation_key
from scenelab.storage.models import EventRow, InvocationRow, OutboxRow, RunRow, TaskRow
from tests.orchestration.test_scheduler import _run


def _task(scheduler, run_id, key="parent", dependencies=()):
    with scheduler.sessions.begin() as tx:
        return scheduler.create_task(tx, run_id, AgentRole.PLANNER, list(dependencies), key)


def _expire(db_engine, task_id):
    with db_engine.begin() as tx:
        tx.execute(
            update(TaskRow)
            .where(TaskRow.id == task_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )


def test_dependency_graph_survives_restart_and_only_completed_parents_unlock_claims(
    db_engine, run_repository
):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine)
    parent = _task(scheduler, run.run_id)
    child = _task(scheduler, run.run_id, "child", [parent.task_id])
    assert _task(scheduler, run.run_id).task_id == parent.task_id
    restarted = Scheduler(db_engine)
    with pytest.raises(SceneLabError):
        restarted.claim_task(child.task_id, "worker-b")
    lease = restarted.claim_task(parent.task_id, "worker-a")
    renewed = restarted.heartbeat_task(parent.task_id, "worker-a", lease.fencing_token)
    assert renewed.lease_expires_at >= lease.lease_expires_at
    with pytest.raises(SceneLabError):
        restarted.complete_task(parent.task_id, lease.fencing_token + 1, "cas/output")
    assert (
        restarted.complete_task(parent.task_id, lease.fencing_token, "cas/output").status
        == "SUCCEEDED"
    )
    assert (
        restarted.complete_task(parent.task_id, lease.fencing_token, "cas/output").status
        == "SUCCEEDED"
    )
    assert Scheduler(db_engine).claim_task(child.task_id, "worker-b").status == "LEASED"
    with Session(db_engine) as tx:
        events = list(
            tx.scalars(
                select(EventRow).where(EventRow.type.like("TASK_%")).order_by(EventRow.revision)
            )
        )
        assert [event.type for event in events] == [
            "TASK_CREATED",
            "TASK_CREATED",
            "TASK_COMPLETED",
        ]
        assert set(tx.scalars(select(OutboxRow.event_id))) >= {event.id for event in events}


def test_task_creation_rejects_cross_run_dependencies_conflicting_keys_and_terminal_runs(
    db_engine, run_repository
):
    one, two = _run(run_repository), _run(run_repository)
    scheduler = Scheduler(db_engine)
    parent = _task(scheduler, one.run_id)
    with pytest.raises(SceneLabError):
        _task(scheduler, two.run_id, dependencies=[parent.task_id])
    with pytest.raises(SceneLabError):
        _task(scheduler, one.run_id, dependencies=[parent.task_id])
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == one.run_id).values(status="CANCELLED"))
    with pytest.raises(SceneLabError):
        _task(scheduler, one.run_id, "late")


def test_expired_task_can_retry_once_and_old_completion_is_fenced(db_engine, run_repository):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine)
    task = _task(scheduler, run.run_id)
    first = scheduler.claim_task(task.task_id, "worker-a")
    _expire(db_engine, task.task_id)
    second = Scheduler(db_engine).claim_task(task.task_id, "worker-b")
    assert second.attempt == 2 and second.fencing_token > first.fencing_token
    with pytest.raises(SceneLabError):
        scheduler.complete_task(task.task_id, first.fencing_token, "stale")
    _expire(db_engine, task.task_id)
    failed = Scheduler(db_engine).claim_task(task.task_id, "worker-c")
    assert failed.status == "FAILED" and failed.error_code == "WORKER_LOST"
    with Session(db_engine) as tx:
        assert (
            tx.scalar(
                select(EventRow.type).where(
                    EventRow.aggregate_id == task.task_id, EventRow.type == "TASK_FAILED"
                )
            )
            == "TASK_FAILED"
        )


@pytest.mark.parametrize("invocation_status", ["SENT", "INDETERMINATE", "SUCCEEDED"])
def test_task_recovery_reuses_response_or_refuses_an_uncertain_resend(
    db_engine, run_repository, invocation_status
):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine)
    task = _task(scheduler, run.run_id)
    scheduler.claim_task(task.task_id, "worker-a")
    invocation_id = uuid4()
    with Session(db_engine) as tx:
        tx.add(
            InvocationRow(
                id=invocation_id,
                run_id=run.run_id,
                role=AgentRole.PLANNER.value,
                input_hash="a" * 64,
                idempotency_key=task_invocation_key(task.task_id),
                model_id="test",
                prompt_hash="b" * 64,
                status=invocation_status,
                reserved_usd=1,
                actual_usd=0,
                output_json={"response": "saved"} if invocation_status == "SUCCEEDED" else None,
            )
        )
        tx.commit()
    _expire(db_engine, task.task_id)
    recovered = Scheduler(db_engine).claim_task(task.task_id, "worker-b")
    if invocation_status == "SUCCEEDED":
        assert (
            recovered.status == "SUCCEEDED"
            and recovered.output_ref == f"invocation:{invocation_id}"
        )
    else:
        assert recovered.status == "FAILED" and recovered.error_code == "MODEL_PROVIDER_ERROR"
        with db_engine.connect() as tx:
            assert tx.scalar(select(InvocationRow.status)) == "INDETERMINATE"
            assert tx.scalar(select(InvocationRow.reserved_usd)) == 1
            assert tx.scalar(select(InvocationRow.actual_usd)) == 1
        spent, reserved = scheduler.ledger.usage(run.run_id)
        assert spent == 1 and reserved == 0

    again = Scheduler(db_engine).claim_task(task.task_id, "worker-c")
    assert again == recovered
    with Session(db_engine) as tx:
        events = list(
            tx.scalars(
                select(EventRow)
                .where(EventRow.aggregate_id == task.task_id)
                .order_by(EventRow.revision)
            )
        )
        assert [event.type for event in events] == [
            "TASK_CREATED",
            "TASK_COMPLETED" if invocation_status == "SUCCEEDED" else "TASK_FAILED",
        ]
        assert set(tx.scalars(select(OutboxRow.event_id))) >= {event.id for event in events}


def test_task_result_rolls_back_when_its_atomic_event_cannot_be_saved(
    db_engine, run_repository, monkeypatch
):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine)
    task = _task(scheduler, run.run_id)
    lease = scheduler.claim_task(task.task_id, "worker-a")
    before = run_repository.get_run(run.run_id).revision
    monkeypatch.setattr(
        scheduler.repository,
        "append_event",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("event unavailable")),
    )
    with pytest.raises(RuntimeError, match="event unavailable"):
        scheduler.complete_task(task.task_id, lease.fencing_token, "cas/output")
    with Session(db_engine) as tx:
        row = tx.get(TaskRow, task.task_id)
        assert row.status == "LEASED" and row.output_ref is None
        assert tx.get(RunRow, run.run_id).revision == before


def test_task_methods_return_the_frozen_task_view_contract(db_engine, run_repository):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine)
    parent = _task(scheduler, run.run_id)
    child = _task(scheduler, run.run_id, "child", [parent.task_id])
    lease = scheduler.claim_task(parent.task_id, "worker-a")
    renewed = scheduler.heartbeat_task(parent.task_id, "worker-a", lease.fencing_token)
    done = scheduler.complete_task(parent.task_id, lease.fencing_token, "cas/output")
    for view in (parent, child, lease, renewed, done):
        assert type(view) is TaskView
        assert TaskView.model_validate(view.model_dump(mode="json")) == view
    assert (parent.status, parent.attempt, parent.owner_id) == (TaskStatus.PENDING, 1, None)
    assert parent.role == AgentRole.PLANNER.value and parent.kind == "agent"
    assert child.dependencies == [parent.task_id]
    assert (lease.status, lease.attempt, lease.owner_id) == (TaskStatus.LEASED, 1, "worker-a")
    assert (done.status, done.owner_id, done.output_ref) == (
        TaskStatus.SUCCEEDED,
        None,
        "cas/output",
    )


def test_a_task_with_more_dependencies_than_the_contract_allows_is_refused(
    db_engine, run_repository
):
    run = _run(run_repository)
    scheduler = Scheduler(db_engine)
    parents = [_task(scheduler, run.run_id, f"parent-{index}").task_id for index in range(33)]
    assert _task(scheduler, run.run_id, "fits", parents[:32]).dependencies == sorted(
        parents[:32], key=str
    )
    with pytest.raises(SceneLabError) as caught:
        _task(scheduler, run.run_id, "too-many", parents)
    assert caught.value.code == "POLICY_DENIED"
