"""DEC-43: the monthly API spend guard and the live gateway's guarded ledger."""

from __future__ import annotations

import json
import multiprocessing
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import BudgetExhaustedError
from scenelab.models.adapters import MockAdapter
from scenelab.models.gateway import ModelGateway, build_gateway
from scenelab.models.ledger import InMemoryInvocationLedger
from scenelab.models.monthly_budget import (
    MonthlyBudgetExhausted,
    MonthlyGuardedLedger,
    MonthlySpendGuard,
    cycle_key,
)
from scenelab.models.registry import load_models_lock
from tests.agents.conftest import NOW, critique_json, make_context

D = Decimal


def guard(tmp_path: Path, cap: str = "1", when: datetime | None = None) -> MonthlySpendGuard:
    moment = when or datetime(2026, 10, 21, 3, 0, tzinfo=UTC)
    return MonthlySpendGuard(tmp_path / "spend.jsonl", D(cap), clock=lambda: moment)


def test_a_settled_reservation_counts_at_its_cost_and_an_open_one_at_its_worst_case(
    tmp_path: Path,
) -> None:
    g = guard(tmp_path)
    first = g.reserve(D("0.40"), source="test")
    g.settle(first, D("0.05"))
    g.reserve(D("0.30"), source="test")  # never settled: the process died mid-request
    assert g.month_to_date() == D("0.35")


def test_a_reservation_that_would_pass_the_cap_is_refused_and_leaves_no_trace(
    tmp_path: Path,
) -> None:
    g = guard(tmp_path)
    g.settle(g.reserve(D("0.90"), source="test"), D("0.90"))
    with pytest.raises(MonthlyBudgetExhausted) as exc:
        g.reserve(D("0.11"), source="test")
    assert isinstance(exc.value, BudgetExhaustedError) and exc.value.cap == "monthly_usd"
    assert "US$1" in exc.value.message and g.month_to_date() == D("0.90")
    g.reserve(D("0.10"), source="test")  # exactly up to the cap is allowed
    assert g.month_to_date() == D("1.00")


def test_a_billing_cycle_runs_from_the_17th_to_the_16th(tmp_path: Path) -> None:
    """31 Oct and 1 Nov are the same cycle; 16 Nov and 17 Nov are different ones (operator, 2026-10-29)."""
    october = guard(tmp_path, when=datetime(2026, 10, 31, 23, 59, tzinfo=UTC))
    october.settle(october.reserve(D("0.80"), source="test"), D("0.80"))
    november = guard(tmp_path, when=datetime(2026, 11, 1, 0, 0, tzinfo=UTC))
    assert november.month_to_date() == D("0.80")  # 1 November is not a fresh cap
    with pytest.raises(MonthlyBudgetExhausted):
        november.reserve(D("0.30"), source="test")
    last_day = guard(tmp_path, when=datetime(2026, 11, 16, 23, 59, tzinfo=UTC))
    assert last_day.month_to_date() == D("0.80")
    first_day = guard(tmp_path, when=datetime(2026, 11, 17, 0, 0, tzinfo=UTC))
    assert first_day.month_to_date() == 0
    first_day.reserve(D("0.90"), source="test")  # a new cycle has the whole cap again
    october.record_external(D("0.15"), note="the pilot's last DeepSeek block")
    assert october.month_to_date() == D("0.95")
    assert first_day.summary()["remaining_usd"] == "0.100000"


def test_the_summary_names_the_cycle(tmp_path: Path) -> None:
    summary = guard(tmp_path, when=datetime(2026, 10, 29, 9, 0, tzinfo=UTC)).summary()
    assert summary["cycle"] == summary["month"] == "2026-10-17"
    assert summary["cycle_start"] == "2026-10-17" and summary["cycle_end_exclusive"] == "2026-11-17"
    january = guard(tmp_path, when=datetime(2027, 1, 5, tzinfo=UTC)).summary()
    assert january["cycle_start"] == "2026-12-17" and january["cycle_end_exclusive"] == "2027-01-17"


def test_a_ledger_line_belongs_to_the_cycle_of_its_own_timestamp(tmp_path: Path) -> None:
    """Legacy lines are tagged with a calendar month; their timestamp decides the cycle."""
    path = tmp_path / "spend.jsonl"
    rows = [
        {
            "kind": "reserve",
            "id": "a",
            "month": "2026-10",
            "usd": "2.0",
            "t": "2026-10-05T01:00:00+00:00",
        },
        {
            "kind": "settle",
            "id": "a",
            "month": "2026-10",
            "usd": "1.5",
            "t": "2026-10-05T01:00:03+00:00",
        },
        {
            "kind": "reserve",
            "id": "b",
            "month": "2026-10",
            "usd": "4.0",
            "t": "2026-10-21T01:00:00+00:00",
        },
        {
            "kind": "settle",
            "id": "b",
            "month": "2026-10",
            "usd": "3.0",
            "t": "2026-10-21T01:00:03+00:00",
        },
        {
            "kind": "external",
            "id": "c",
            "month": "2026-10",
            "usd": "5.0",
            "t": "2026-10-21T06:00:00+00:00",
        },
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    now = datetime(2026, 10, 29, tzinfo=UTC)
    current = MonthlySpendGuard(path, D("100"), clock=lambda: now)
    assert current.month_to_date() == D(
        "8.0"
    )  # 3.0 settled + 5.0 external; the 5 Oct line is not in it
    assert current.month_to_date("2026-09-17") == D("1.5")
    assert current.month_to_date("2026-10") == D(
        "8.0"
    )  # the legacy name: the cycle starting 17 Oct


def test_a_settlement_follows_its_reservations_cycle(tmp_path: Path) -> None:
    before = guard(tmp_path, when=datetime(2026, 11, 16, 23, 59, 59, tzinfo=UTC))
    held = before.reserve(D("0.50"), source="test")
    after = guard(tmp_path, when=datetime(2026, 11, 17, 0, 0, 2, tzinfo=UTC))
    after.settle(held, D("0.10"))  # settled in the next cycle, still the old cycle's request
    assert before.month_to_date() == D("0.10")
    assert after.month_to_date() == 0


def test_the_cycle_start_day_is_configurable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCENELAB_SPEND_LEDGER", str(tmp_path / "spend.jsonl"))
    monkeypatch.setenv("SCENELAB_BILLING_CYCLE_DAY", "1")
    calendar = MonthlySpendGuard.from_env()
    assert calendar.cycle_day == 1
    assert cycle_key(datetime(2026, 10, 31, tzinfo=UTC), 1) != cycle_key(
        datetime(2026, 11, 1, tzinfo=UTC), 1
    )
    monkeypatch.setenv("SCENELAB_BILLING_CYCLE_DAY", "29")
    with pytest.raises(ValueError, match="1-28"):
        MonthlySpendGuard.from_env()
    monkeypatch.delenv("SCENELAB_BILLING_CYCLE_DAY")
    assert MonthlySpendGuard.from_env().cycle_day == 17


def test_the_spend_script_reports_the_cycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts.monthly_spend import main

    monkeypatch.setenv("SCENELAB_SPEND_LEDGER", str(tmp_path / "spend.jsonl"))
    assert main(["--cycle", "2026-10-17"]) == 0
    assert json.loads(capsys.readouterr().out)["cycle_start"] == "2026-10-17"
    assert main(["--month", "2026-10"]) == 0
    assert json.loads(capsys.readouterr().out)["cycle"] == "2026-10-17"


def test_the_cap_and_ledger_come_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCENELAB_SPEND_LEDGER", str(tmp_path / "x.jsonl"))
    monkeypatch.setenv("SCENELAB_MONTHLY_BUDGET_USD", "100")
    g = MonthlySpendGuard.from_env()
    assert g.cap_usd == D("100") and g.path == tmp_path / "x.jsonl"
    monkeypatch.delenv("SCENELAB_MONTHLY_BUDGET_USD")
    assert MonthlySpendGuard.from_env().cap_usd == D("100")  # DEC-43's default


def _reserve_many(path: str, n: int) -> None:
    g = MonthlySpendGuard(Path(path), D("100"))
    for _ in range(n):
        g.settle(g.reserve(D("0.01"), source="proc"), D("0.01"))


def test_concurrent_processes_never_lose_a_record(tmp_path: Path) -> None:
    path = tmp_path / "spend.jsonl"
    ctx = multiprocessing.get_context("fork")
    procs = [ctx.Process(target=_reserve_many, args=(str(path), 25)) for _ in range(4)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
    assert all(p.exitcode == 0 for p in procs)
    assert MonthlySpendGuard(path, D("100")).month_to_date() == D("1.00")
    assert len(path.read_text().splitlines()) == 200


# --- the live gateway -----------------------------------------------------------------------------
ROLE = AgentRole.VISION_CRITIC
PAYLOAD = {"system": "You are a critic.", "input": {"task": "inspect"}}


def guarded(mock_lock, g: MonthlySpendGuard, adapter: MockAdapter):
    inner = InMemoryInvocationLedger("10", clock=lambda: NOW)
    gw = ModelGateway(
        mock_lock, MonthlyGuardedLedger(inner, g), {"mock": adapter}, clock=lambda: NOW
    )
    return gw, inner


def test_the_guarded_ledger_mirrors_the_gateways_reservation_and_spend(
    mock_lock, tmp_path: Path
) -> None:
    g = guard(tmp_path, cap="10")
    adapter = MockAdapter().script(MockAdapter.ok(critique_json(uuid4())))
    gw, inner = guarded(mock_lock, g, adapter)
    resp = gw.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    assert g.month_to_date() == D(str(resp.actual_cost_usd)) == inner.spent > 0


def test_a_month_without_room_stops_the_gateway_before_the_run_ledger_reserves(
    mock_lock, tmp_path: Path
) -> None:
    g = guard(tmp_path, cap="0.000001")
    adapter = MockAdapter().default(MockAdapter.ok(critique_json(uuid4())))
    gw, inner = guarded(mock_lock, g, adapter)
    with pytest.raises(MonthlyBudgetExhausted):
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    assert adapter.requests == [] and inner.records() == [] and g.month_to_date() == 0


def test_a_live_gateway_always_wraps_its_ledger(tmp_path: Path) -> None:
    g = guard(tmp_path)
    inner = InMemoryInvocationLedger("10")
    gw = build_gateway(load_models_lock(), inner, live=True, spend_guard=g)
    assert isinstance(gw.ledger, MonthlyGuardedLedger) and gw.ledger.guard is g
    assert gw.ledger.inner is inner and "anthropic" in gw.adapters
    assert build_gateway(load_models_lock(), inner).ledger is inner  # offline: no guard
