"""The run driver makes every agent call as a persistent, fenced dependency task (plan T06)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.orchestration.pipeline import AGENT_TASK_PREFIX, pipeline_for_tests
from scenelab.orchestration.scheduler import Scheduler, task_invocation_key
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.storage.models import EventRow, InvocationRow, RunRow, TaskRow
from tests.agents.critic_support import defect_spec
from tests.fakes.models import FakeModelPort
from tests.orchestration.test_pipeline import (
    _create_run,
    _functional_with_failed_checks,
    _passing_visual,
    _payload,
    _ReferenceGoal,
    _repair_proposal,
)


class _RecordingGoal(_ReferenceGoal):
    """The reference goal, remembering the invocation key each call was given."""

    def __init__(self) -> None:
        self.keys: list[str] = []

    def compile_or_reference(self, prompt: str, context: Any, *, fixture_id: str) -> Any:
        self.keys.append(context.idempotency_key)
        return super().compile_or_reference(prompt, context, fixture_id=fixture_id)


def _agent_tasks(db_engine: Any, run_id: UUID) -> list[TaskRow]:
    with Session(db_engine) as tx:
        return list(
            tx.scalars(
                select(TaskRow)
                .where(TaskRow.run_id == run_id, TaskRow.kind == "agent")
                .order_by(TaskRow.created_at)
            )
        )


def _goal_task(db_engine: Any, run_id: UUID) -> TaskRow:
    key = f"{AGENT_TASK_PREFIX}goal:{run_id}"
    return next(task for task in _agent_tasks(db_engine, run_id) if task.idempotency_key == key)


def _pipeline(db_engine: Any, tmp_path: Any, goal: Any, model: Any = None) -> Any:
    if model is None:
        model = FakeModelPort().always(AgentRole.PLANNER, _payload())
    return pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=goal,
        workspace_root=tmp_path / "ws",
    )


def _goal_task_held_by_a_dead_driver(db_engine: Any, run_id: UUID, *, claims: int = 1) -> UUID:
    """The goal task as a driver that stopped mid-call leaves it: leased, then lapsed."""
    scheduler = Scheduler(db_engine)
    with scheduler.sessions.begin() as tx:
        task = scheduler.create_task(
            tx, run_id, AgentRole.GOAL_COMPILER, [], f"{AGENT_TASK_PREFIX}goal:{run_id}"
        )
    for _ in range(claims):
        scheduler.claim_task(task.task_id, "driver-dead")
        _lapse(db_engine, task.task_id)
    return task.task_id


def _lapse(db_engine: Any, task_id: UUID, *, seconds: float = -1.0) -> None:
    with db_engine.begin() as tx:
        tx.execute(
            update(TaskRow)
            .where(TaskRow.id == task_id)
            .values(lease_expires_at=datetime.now(UTC) + timedelta(seconds=seconds))
        )


def _invocation(db_engine: Any, run_id: UUID, key: str, status: str) -> UUID:
    invocation_id = uuid4()
    with Session(db_engine) as tx:
        tx.add(
            InvocationRow(
                id=invocation_id,
                run_id=run_id,
                role=AgentRole.GOAL_COMPILER.value,
                input_hash="a" * 64,
                idempotency_key=key,
                model_id="test",
                prompt_hash="b" * 64,
                status=status,
                reserved_usd=1,
                actual_usd=0,
                output_json={"response": "saved"} if status == "SUCCEEDED" else None,
            )
        )
        tx.commit()
    return invocation_id


def test_a_repaired_run_records_each_agent_call_as_a_completed_dependency_task(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository, condition="B")
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, defect_spec("geometry_short_pipe").to_jsonable())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.EVOLUTION, _repair_proposal)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    pipeline = _pipeline(db_engine, tmp_path, _ReferenceGoal(), model)
    summary = pipeline.run_until_terminal(run.run_id, max_steps=10)
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)

    tasks = _agent_tasks(db_engine, run.run_id)
    by_key = {task.idempotency_key: task for task in tasks}
    roles = {task.role for task in tasks}
    assert roles == {"goal_compiler", "planner", "functional_critic", "evolution", "vision_critic"}
    assert all(task.status == "SUCCEEDED" for task in tasks)
    assert all(
        (task.attempt, task.fencing_token, task.lease_owner) == (1, 1, None) for task in tasks
    )
    goal = by_key[f"{AGENT_TASK_PREFIX}goal:{run.run_id}"]
    planner = by_key[f"{AGENT_TASK_PREFIX}scene:{run.run_id}:0"]
    assert planner.dependency_ids == [goal.id]
    debug = next(task for task in tasks if task.role == "evolution")
    functional = by_key[f"{AGENT_TASK_PREFIX}functional:{debug.candidate_id}"]
    assert debug.dependency_ids == [functional.id] and functional.candidate_id is not None
    # Every model call went out under its task's key, so a restart finds its stored response.
    keys = {task_invocation_key(task.id) for task in tasks}
    assert model.calls and all(call.context.idempotency_key in keys for call in model.calls)
    # The goal came from the reference mapping, so no invocation backs that task's output.
    assert goal.output_ref == f"inline:{AGENT_TASK_PREFIX}goal:{run.run_id}"
    with Session(db_engine) as tx:
        types = list(
            tx.scalars(
                select(EventRow.type).where(
                    EventRow.run_id == run.run_id, EventRow.type.like("TASK_%")
                )
            )
        )
    assert types.count("TASK_CREATED") == len(tasks) == types.count("TASK_COMPLETED")


def test_a_restarted_driver_reuses_the_stored_response_of_a_lapsed_task(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    task_id = _goal_task_held_by_a_dead_driver(db_engine, run.run_id)
    invocation_id = _invocation(db_engine, run.run_id, task_invocation_key(task_id), "SUCCEEDED")
    goal = _RecordingGoal()
    _pipeline(db_engine, tmp_path, goal).step(run.run_id)
    assert goal.keys == [task_invocation_key(task_id)]
    task = _goal_task(db_engine, run.run_id)
    assert (task.status, task.output_ref) == ("SUCCEEDED", f"invocation:{invocation_id}")
    assert (task.attempt, task.fencing_token) == (1, 1)  # reused, not claimed again
    with Session(db_engine) as tx:
        assert tx.get(RunRow, run.run_id).status != "CREATED"


@pytest.mark.parametrize("status", ["SENT", "INDETERMINATE"])
def test_a_restarted_driver_never_resends_an_uncertain_call(
    db_engine, run_repository, tmp_path, status
):
    run = _create_run(run_repository)
    task_id = _goal_task_held_by_a_dead_driver(db_engine, run.run_id)
    _invocation(db_engine, run.run_id, task_invocation_key(task_id), status)
    goal = _RecordingGoal()
    _pipeline(db_engine, tmp_path, goal).step(run.run_id)
    # The call is handed the same key, so the ledger replays the recorded failure.
    assert goal.keys == [task_invocation_key(task_id)]
    task = _goal_task(db_engine, run.run_id)
    assert (task.status, task.error_code) == ("FAILED", ErrorCode.MODEL_PROVIDER_ERROR.value)
    with Session(db_engine) as tx:
        invocations = list(
            tx.scalars(select(InvocationRow).where(InvocationRow.run_id == run.run_id))
        )
    assert [row.status for row in invocations] == ["INDETERMINATE"]


def test_a_task_lost_twice_without_a_sent_call_is_not_tried_a_third_time(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    task_id = _goal_task_held_by_a_dead_driver(db_engine, run.run_id, claims=2)
    goal = _RecordingGoal()
    with pytest.raises(SceneLabError) as caught:
        _pipeline(db_engine, tmp_path, goal).step(run.run_id)
    assert caught.value.code == ErrorCode.WORKER_LOST
    assert goal.keys == []
    with Session(db_engine) as tx:
        task = tx.get(TaskRow, task_id)
        assert (task.status, task.attempt) == ("FAILED", 2)
        assert tx.get(RunRow, run.run_id).status == "CREATED"


def test_the_driver_waits_out_a_live_lease_of_a_stopped_driver_then_retries_once(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    task_id = _goal_task_held_by_a_dead_driver(db_engine, run.run_id)
    _lapse(db_engine, task_id, seconds=1.0)  # the dead driver's lease has a second left
    goal = _RecordingGoal()
    _pipeline(db_engine, tmp_path, goal).step(run.run_id)
    assert goal.keys == [task_invocation_key(task_id)]
    task = _goal_task(db_engine, run.run_id)
    assert (task.status, task.attempt, task.fencing_token) == ("SUCCEEDED", 2, 2)


def test_a_failed_call_fails_its_task(db_engine, run_repository, tmp_path):
    class _Broken(_ReferenceGoal):
        def compile_or_reference(self, prompt: str, context: Any, *, fixture_id: str) -> Any:
            raise SceneLabError("compiler refused", code=ErrorCode.POLICY_DENIED)

    run = _create_run(run_repository)
    with pytest.raises(SceneLabError):
        _pipeline(db_engine, tmp_path, _Broken()).step(run.run_id)
    task = _goal_task(db_engine, run.run_id)
    assert (task.status, task.error_code, task.lease_owner) == ("FAILED", "POLICY_DENIED", None)


def test_a_run_whose_calls_predate_the_task_graph_keeps_its_invocation_keys(
    db_engine, run_repository, tmp_path
):
    run = _create_run(run_repository)
    _invocation(db_engine, run.run_id, f"goal:{run.run_id}", "SUCCEEDED")
    goal = _RecordingGoal()
    _pipeline(db_engine, tmp_path, goal).step(run.run_id)
    assert goal.keys == [f"goal:{run.run_id}"]
    assert _agent_tasks(db_engine, run.run_id) == []
