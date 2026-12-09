"""Scheduler lease, duplicate-delivery, recovery and cap tests (plan T06)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import fakeredis
import pytest
from sqlalchemy import select, text, update

from scenelab.contracts.agents import AgentRole, InvocationContext, ModelQuote, ModelResponse
from scenelab.contracts.errors import BudgetExhaustedError, ErrorCode, SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.runs import (
    BudgetLimits,
    Caller,
    CallerRole,
    InvocationStatus,
    RunRequest,
    RunStatus,
)
from scenelab.contracts.scene import ScenePatch, validate_scene
from scenelab.models.ledger_postgres import PostgresInvocationLedger
from scenelab.orchestration.budgets import reserve_execution
from scenelab.orchestration.scheduler import Scheduler
from scenelab.storage.models import CandidateRow, RunRow
from tests.trace_support import trace_dir

REPO = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)


def _spec():  # type: ignore[no-untyped-def]
    return validate_scene(
        json.loads((REPO / "fixtures" / "scenes" / "pipe20.json").read_text(encoding="utf-8"))
    )


def _run(run_repository, *, budget: BudgetLimits | None = None):  # type: ignore[no-untyped-def]
    return run_repository.create_run(
        RunRequest(
            prompt="scheduler test",
            benchmark_fixture="pipe20",
            condition="B",
            seed=11,
            budget=budget or BudgetLimits(),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"key-{uuid.uuid4().hex[:8]}",
    )


def _mutate(run_id: UUID, parent_id: UUID, kind: str = "refine"):  # type: ignore[no-untyped-def]
    from scenelab.contracts.agents import MutationProposal

    return MutationProposal(
        parent_candidate_id=parent_id,
        kind=kind,
        hypothesis="the entry proxy is too bright for the interior contrast",
        predicted_metric="pipe_length_m",
        before_value=800.0,
        target_value=0.0,
        patches=[
            ScenePatch(op="replace", json_pointer="/lighting/entry_proxy_intensity", value=0.0)
        ],
        reason="scheduler test mutation",
    )


def _append_child_event(run_repository, run_id: UUID, parent_id: UUID, kind: str = "refine"):  # type: ignore[no-untyped-def]
    run = run_repository.get_run(run_id)
    mutation = _mutate(run_id, parent_id, kind)
    with run_repository.transaction() as tx:
        return run_repository.append_event(
            tx,
            run_id,
            run.revision,
            EventType.CHILD_REQUESTED,
            {"parent_id": str(parent_id), "mutation": mutation.model_dump(mode="json")},
        )


def _candidate_ids(engine, run_id: UUID) -> list[UUID]:
    with engine.connect() as connection:
        return list(
            connection.scalars(
                select(CandidateRow.id)
                .where(CandidateRow.run_id == run_id)
                .order_by(CandidateRow.created_at, CandidateRow.id)
            )
        )


def test_duplicate_delivery_and_redis_reset_preserve_graph(db_engine, run_repository):
    run = _run(run_repository)
    spec = _spec()
    with run_repository.transaction() as tx:
        parent = run_repository.create_candidate(tx, run.run_id, None, spec, None, "parent-1")
    event = _append_child_event(run_repository, run.run_id, parent.candidate_id)
    redis = fakeredis.FakeRedis()
    scheduler = Scheduler(db_engine, redis=redis, clock=lambda: NOW)
    assert scheduler.apply_events(run.run_id) >= 1
    assert scheduler.apply_events(run.run_id) == 0  # duplicate transport delivery
    assert scheduler.apply_events(run.run_id) == 0
    first_ids = _candidate_ids(db_engine, run.run_id)
    assert len(first_ids) == 2
    # Restart the scheduler, lose Redis, rebuild the transport from PostgreSQL.
    restarted = Scheduler(db_engine, redis=fakeredis.FakeRedis(), clock=lambda: NOW)
    restarted.redis.flushall()
    summary = restarted.tick(datetime.now(UTC))
    assert summary.events_applied == 0
    restarted.rebuild_transport(run.run_id)
    assert _candidate_ids(db_engine, run.run_id) == first_ids
    assert not restarted.consumer.pending(Scheduler.consumer_id, run_id=run.run_id)

    # A persisted provider response is reused; the provider call happens exactly once.
    calls: list[str] = []

    def provider_call(key: str) -> None:
        existing = ledger.lookup(run.run_id, key)
        if existing is not None:
            assert existing.status is InvocationStatus.SUCCEEDED
            return
        calls.append(key)
        record = ledger.reserve(
            context(key, run.run_id), quote(), input_hash="i" * 64, prompt_hash="p" * 64
        )
        ledger.mark_sent(record.invocation_id)
        ledger.record_success(record.invocation_id, response(), Decimal("0.10"))

    ledger = PostgresInvocationLedger(db_engine, clock=lambda: NOW)
    provider_call("planner-1")
    provider_call("planner-1")
    assert calls == ["planner-1"]
    _ = event


def context(key: str, run_id: UUID | None = None) -> InvocationContext:
    return InvocationContext(
        run_id=run_id or UUID("22222222-2222-4222-8222-222222222222"),
        agent_role=AgentRole.PLANNER,
        idempotency_key=key,
        policy_version="policy_v1",
        max_output_tokens=512,
        deadline_at=NOW + timedelta(minutes=5),
    )


def quote() -> ModelQuote:
    return ModelQuote(
        model_id="mock-model-v1",
        input_tokens_upper_bound=1000,
        max_output_tokens=512,
        repair_attempts=1,
        cost_upper_bound_usd=Decimal("1.00"),
        price_table_sha256="a" * 64,
        expires_at=NOW + timedelta(minutes=5),
    )


def response() -> ModelResponse:
    return ModelResponse(
        output={"ok": True},
        model_id="mock-model-v1",
        input_tokens=10,
        output_tokens=5,
        actual_cost_usd=0.10,
        provider_request_id="req-1",
        latency_ms=5,
    )


def test_crash_after_send_becomes_indeterminate_without_resend(db_engine, run_repository):
    run = _run(run_repository)
    ledger = PostgresInvocationLedger(db_engine, clock=lambda: NOW)
    ctx = context("crash-1", run.run_id)
    record = ledger.reserve(ctx, quote(), input_hash="i" * 64, prompt_hash="p" * 64)
    ledger.mark_sent(record.invocation_id)
    recovered = ledger.recover_stale_sent(NOW + timedelta(seconds=1))
    assert recovered == 1
    stored = ledger.lookup(run.run_id, "crash-1")
    assert stored is not None and stored.status is InvocationStatus.INDETERMINATE
    spent, reserved = ledger.usage(run.run_id)
    assert spent == Decimal("1.00") and reserved == 0
    again = ledger.reserve(ctx, quote(), input_hash="i" * 64, prompt_hash="p" * 64)
    assert again.invocation_id == record.invocation_id
    assert len(ledger.records(run.run_id)) == 1


def test_candidate_debug_and_round_caps_reject_child_events(db_engine, run_repository):
    run = _run(run_repository)
    spec = _spec()
    with run_repository.transaction() as tx:
        root = run_repository.create_candidate(tx, run.run_id, None, spec, None, "root-1")
    scheduler = Scheduler(db_engine, clock=lambda: NOW)
    # Two debug children are allowed, the third is denied and stays pending.
    parents = [root.candidate_id]
    for _index in range(2):
        _append_child_event(run_repository, run.run_id, parents[-1], kind="debug")
        assert scheduler.apply_events(run.run_id) >= 1
        parents.append(_candidate_ids(db_engine, run.run_id)[-1])
    _append_child_event(run_repository, run.run_id, parents[-1], kind="debug")
    with pytest.raises(SceneLabError) as denied:
        scheduler.apply_events(run.run_id)
    assert denied.value.code == ErrorCode.BUDGET_EXHAUSTED
    assert scheduler.consumer.pending(Scheduler.consumer_id, run_id=run.run_id)


def test_fourth_exploration_round_and_candidate_cap(db_engine, run_repository):
    run = _run(run_repository)
    spec = _spec()
    with run_repository.transaction() as tx:
        parent = run_repository.create_candidate(tx, run.run_id, None, spec, None, "round-root")
    scheduler = Scheduler(db_engine, clock=lambda: NOW)
    current = parent.candidate_id
    for _round in range(3):
        _append_child_event(run_repository, run.run_id, current)
        assert scheduler.apply_events(run.run_id) >= 1
        current = _candidate_ids(db_engine, run.run_id)[-1]
    _append_child_event(run_repository, run.run_id, current)
    with pytest.raises(SceneLabError) as denied:
        scheduler.apply_events(run.run_id)
    assert denied.value.code == ErrorCode.BUDGET_EXHAUSTED

    capped = _run(run_repository)
    for index in range(12):
        with run_repository.transaction() as tx:
            run_repository.create_candidate(tx, capped.run_id, None, spec, None, f"cap-{index}")
    with run_repository.transaction() as tx:
        parent2 = run_repository.list_candidates(capped.run_id)[0]
    _append_child_event(run_repository, capped.run_id, parent2.candidate_id)
    with pytest.raises(SceneLabError) as denied_cap:
        Scheduler(db_engine, clock=lambda: NOW).apply_events(capped.run_id)
    assert denied_cap.value.code == ErrorCode.BUDGET_EXHAUSTED


def test_replay_reserve_is_preserved_for_exploration(db_engine, run_repository):
    run = _run(run_repository)
    spec = _spec()
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, spec, None, "wr-1")
    replay_each = 180
    with db_engine.begin() as connection:
        for _index in range(12):
            connection.execute(
                text(
                    "INSERT INTO jobs (id, run_id, candidate_id, candidate_snapshot_sha256, "
                    "kind, seed, required_capture_profile, timeout_s, attempt, status, "
                    "fencing_token) VALUES (:id, :run_id, :candidate_id, :hash, 'candidate', "
                    ":seed, 'nine_frame_v1', 180, 1, 'READY', 0)"
                ),
                {
                    "id": uuid.uuid4(),
                    "run_id": run.run_id,
                    "candidate_id": candidate.candidate_id,
                    "hash": spec.sha256(),
                    "seed": 100 + _index,
                },
            )
    with run_repository.transaction() as tx:
        with pytest.raises(BudgetExhaustedError) as denied:
            reserve_execution(
                tx,
                run.run_id,
                worker_seconds=180,
                purpose="candidate",
                replay_reserved_worker_s=3 * replay_each,
            )
        assert denied.value.cap == "unity_worker_s"
        permit = reserve_execution(
            tx,
            run.run_id,
            worker_seconds=180,
            purpose="final_replay",
            replay_reserved_worker_s=3 * replay_each,
        )
        assert permit.remaining_worker_seconds == 2700 - 12 * 180 - 180


def test_cancellation_and_deadline_stop_new_work(db_engine, run_repository):
    run = _run(run_repository)
    run_repository.request_cancel(
        run.run_id,
        Caller(caller_id="operator-test", role=CallerRole.OPERATOR),
        "cancel-1",
        "operator cancelled",
    )
    summary = Scheduler(db_engine, clock=lambda: NOW).tick(datetime.now(UTC))
    assert summary.cancelled == 1
    assert run_repository.get_run(run.run_id).status is RunStatus.CANCELLED
    with pytest.raises(SceneLabError), run_repository.transaction() as tx:
        run_repository.create_candidate(tx, run.run_id, None, _spec(), None, "after-cancel")

    deadline_run = _run(run_repository)
    with db_engine.begin() as connection:
        connection.execute(
            update(RunRow)
            .where(RunRow.id == deadline_run.run_id)
            .values(deadline_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    stopped = Scheduler(db_engine, clock=lambda: NOW).tick(datetime.now(UTC))
    assert stopped.stopped_budget == 1
    assert run_repository.get_run(deadline_run.run_id).status is RunStatus.STOPPED_BUDGET


def test_record_scheduler_evidence(db_engine, run_repository, tmp_path):
    """Write the restart/budget trace the plan requires under artifacts/scheduler/."""
    run = _run(run_repository)
    with run_repository.transaction() as tx:
        parent = run_repository.create_candidate(
            tx, run.run_id, None, _spec(), None, "evidence-parent"
        )
    _append_child_event(run_repository, run.run_id, parent.candidate_id)
    run_view = run_repository.get_run(run.run_id)
    with run_repository.transaction() as tx:
        run_repository.append_event(
            tx,
            run.run_id,
            run_view.revision,
            EventType.JOB_CREATED,
            {
                "job_id": str(uuid.uuid4()),
                "candidate_id": str(parent.candidate_id),
                "candidate_snapshot_sha256": _spec().sha256(),
                "kind": "reference",
                "seed": 11,
            },
        )
    scheduler = Scheduler(db_engine, redis=fakeredis.FakeRedis(), clock=lambda: NOW)
    first = scheduler.tick(datetime.now(UTC))
    duplicate = scheduler.tick(datetime.now(UTC))
    restarted = Scheduler(db_engine, redis=fakeredis.FakeRedis(), clock=lambda: NOW)
    restarted.redis.flushall()
    rebuilt = restarted.tick(datetime.now(UTC))
    hints = restarted.rebuild_transport(run.run_id)

    ledger = PostgresInvocationLedger(db_engine, clock=lambda: NOW)
    crashed = ledger.reserve(
        context("evidence-crash", run.run_id), quote(), input_hash="i" * 64, prompt_hash="p" * 64
    )
    ledger.mark_sent(crashed.invocation_id)
    recovered = ledger.recover_stale_sent(NOW + timedelta(seconds=1))
    spent, reserved = ledger.usage(run.run_id)
    payload = {
        "schema_version": "1.0",
        "first_tick": first.as_dict(),
        "duplicate_tick": duplicate.as_dict(),
        "after_redis_reset_tick": rebuilt.as_dict(),
        "hints_rebuilt": hints,
        "candidate_ids": [str(candidate) for candidate in _candidate_ids(db_engine, run.run_id)],
        "crash_after_send": {
            "recovered": recovered,
            "status": ledger.lookup(run.run_id, "evidence-crash").status.value,
            "spent_usd": str(spent),
            "reserved_usd": str(reserved),
        },
    }
    out = trace_dir("scheduler", tmp_path)
    (out / "restart-trace.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    assert len(payload["candidate_ids"]) == 2
    assert payload["crash_after_send"]["status"] == "INDETERMINATE"
