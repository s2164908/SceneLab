"""Budget permits, the durable ledger and worker-second feasibility (plan T06)."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from scenelab.contracts.agents import AgentRole, InvocationContext, ModelQuote, ModelResponse
from scenelab.contracts.errors import BudgetExhaustedError
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, InvocationStatus, RunRequest
from scenelab.models.ledger_postgres import PostgresInvocationLedger
from scenelab.orchestration.budgets import worker_second_feasibility
from scenelab.policy import load_policy

NOW = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)


def _run(run_repository, *, inference_usd: float = 10.0):  # type: ignore[no-untyped-def]
    return run_repository.create_run(
        RunRequest(
            prompt="budget test",
            benchmark_fixture="pipe20",
            condition="B",
            seed=11,
            budget=BudgetLimits(inference_usd=inference_usd),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"key-{uuid.uuid4().hex[:8]}",
    )


def _context(run_id, key: str) -> InvocationContext:  # type: ignore[no-untyped-def]
    return InvocationContext(
        run_id=run_id,
        agent_role=AgentRole.PLANNER,
        idempotency_key=key,
        policy_version="policy_v1",
        max_output_tokens=512,
        deadline_at=NOW + timedelta(minutes=5),
    )


def _quote(usd: str) -> ModelQuote:
    return ModelQuote(
        model_id="mock-model-v1",
        input_tokens_upper_bound=1000,
        max_output_tokens=512,
        repair_attempts=1,
        cost_upper_bound_usd=Decimal(usd),
        price_table_sha256="a" * 64,
        expires_at=NOW + timedelta(minutes=5),
    )


def _response() -> ModelResponse:
    return ModelResponse(
        output={"ok": True},
        model_id="mock-model-v1",
        input_tokens=100,
        output_tokens=50,
        actual_cost_usd=0.25,
        provider_request_id="req-1",
        latency_ms=12,
    )


def test_postgres_ledger_reserve_duplicate_and_settle(db_engine, run_repository):
    run = _run(run_repository)
    ledger = PostgresInvocationLedger(db_engine, clock=lambda: NOW)
    context = _context(run.run_id, "k1")
    first = ledger.reserve(context, _quote("1.00"), input_hash="i" * 64, prompt_hash="p" * 64)
    duplicate = ledger.reserve(context, _quote("9.99"), input_hash="i" * 64, prompt_hash="p" * 64)
    assert duplicate.invocation_id == first.invocation_id
    spent, reserved = ledger.usage(run.run_id)
    assert spent == 0 and reserved == Decimal("1.00")
    ledger.mark_sent(first.invocation_id)
    settled = ledger.record_success(first.invocation_id, _response(), Decimal("0.25"))
    assert settled.status is InvocationStatus.SUCCEEDED
    assert settled.response is not None
    spent, reserved = ledger.usage(run.run_id)
    assert spent == Decimal("0.25") and reserved == 0
    assert ledger.lookup(run.run_id, "k1").status is InvocationStatus.SUCCEEDED


def test_postgres_ledger_indeterminate_is_never_refunded(db_engine, run_repository):
    run = _run(run_repository)
    ledger = PostgresInvocationLedger(db_engine, clock=lambda: NOW)
    record = ledger.reserve(
        _context(run.run_id, "k2"), _quote("2.00"), input_hash="i" * 64, prompt_hash="p" * 64
    )
    ledger.mark_sent(record.invocation_id)
    failed = ledger.record_failure(
        record.invocation_id,
        error_code="MODEL_PROVIDER_ERROR",
        spent_usd=Decimal("2.00"),
        indeterminate=True,
    )
    assert failed.status is InvocationStatus.INDETERMINATE
    assert failed.error_code == "MODEL_PROVIDER_ERROR"
    spent, reserved = ledger.usage(run.run_id)
    assert spent == Decimal("2.00") and reserved == 0
    # The stored record is returned for the same key, so an uncertain call is never re-sent.
    assert ledger.lookup(run.run_id, "k2").status is InvocationStatus.INDETERMINATE


def test_postgres_ledger_budget_denial_and_race(db_engine, run_repository):
    small = _run(run_repository, inference_usd=0.5)
    ledger = PostgresInvocationLedger(db_engine, clock=lambda: NOW)
    with pytest.raises(BudgetExhaustedError) as denied:
        ledger.reserve(
            _context(small.run_id, "k3"),
            _quote("1.00"),
            input_hash="i" * 64,
            prompt_hash="p" * 64,
        )
    assert denied.value.cap == "inference_usd"

    racing = _run(run_repository, inference_usd=10.0)
    ledger_race = PostgresInvocationLedger(db_engine, clock=lambda: NOW)

    def attempt(key: str) -> str:
        try:
            ledger_race.reserve(
                _context(racing.run_id, key),
                _quote("6.00"),
                input_hash="i" * 64,
                prompt_hash="p" * 64,
            )
            return "reserved"
        except BudgetExhaustedError:
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, ("race-a", "race-b")))
    assert sorted(outcomes) == ["denied", "reserved"]


def test_worker_second_feasibility_matches_the_configured_policy():
    policy = load_policy()
    timeout = policy.execution.job_timeout_s
    grace = policy.execution.termination_grace_s
    replay = policy.execution.replay_reserved_worker_s_each
    assert replay == timeout + grace
    ok, binding, message = worker_second_feasibility(
        BudgetLimits(),
        job_timeout_s=timeout,
        termination_grace_s=grace,
        replay_reserved_worker_s_each=replay,
    )
    assert ok and binding is None
    assert "2700s reserved of 2700s" in message
    tight, binding, message = worker_second_feasibility(
        BudgetLimits(unity_worker_s=1000),
        job_timeout_s=timeout,
        termination_grace_s=grace,
        replay_reserved_worker_s_each=replay,
    )
    assert not tight and binding == "unity_worker_s"
    assert "unity_worker_s" in message
