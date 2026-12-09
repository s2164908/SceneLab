from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from scenelab.models.monthly_budget import MonthlyBudgetExhausted, MonthlySpendGuard
from scenelab.stage31.pool_guard import PooledSpendGuard, pool_total


def _guard(
    tmp_path: Path, day: str, *, pool: str = "100", month_cap: str = "100"
) -> PooledSpendGuard:
    stamp = datetime.fromisoformat(day).replace(tzinfo=UTC)
    guard = PooledSpendGuard(
        path=tmp_path / "ledger.jsonl", cap_usd=Decimal(month_cap), clock=lambda: stamp
    )
    guard.pool_cap_usd = Decimal(pool)
    return guard


def test_the_pool_spans_two_calendar_months(tmp_path: Path) -> None:
    """The pool (1 Oct-10 Nov) and the 17th-to-16th billing cycle now both span the turn of the month."""
    october = _guard(tmp_path, "2026-10-30T12:00:00", pool="100", month_cap="500")
    october.record_external(Decimal("60"), note="october")
    # 2 November is still the billing cycle of 17 October: nothing resets; the pool counts it too
    november = _guard(tmp_path, "2026-11-02T01:00:00", pool="100", month_cap="500")
    assert november.month_to_date() == Decimal("60")
    november.settle(november.reserve(Decimal("39"), source="stage31:test"), Decimal("39"))
    with pytest.raises(MonthlyBudgetExhausted) as excinfo:
        november.reserve(Decimal("2"), source="stage31:test")
    assert excinfo.value.cap == "pool_usd"
    assert november.pool_to_date() == Decimal("99")
    plain = MonthlySpendGuard(
        path=tmp_path / "ledger.jsonl", cap_usd=Decimal("500"), clock=november.clock
    )
    plain.reserve(Decimal("2"), source="v2:unchanged")  # the monthly guard itself is untouched


def test_the_monthly_cap_still_applies_inside_the_pool(tmp_path: Path) -> None:
    guard = _guard(tmp_path, "2026-10-30T12:00:00", pool="500", month_cap="10")
    with pytest.raises(MonthlyBudgetExhausted) as excinfo:
        guard.reserve(Decimal("11"), source="stage31:test")
    assert excinfo.value.cap == "monthly_usd"


def test_a_settled_reservation_counts_at_cost_and_an_open_one_at_its_worst_case(
    tmp_path: Path,
) -> None:
    guard = _guard(tmp_path, "2026-10-30T12:00:00")
    held = guard.reserve(Decimal("5"), source="stage31:a")
    assert guard.pool_to_date() == Decimal("5")
    guard.settle(held, Decimal("0.25"))
    assert guard.pool_to_date() == Decimal("0.25")


def test_spend_outside_the_window_is_not_in_the_pool() -> None:
    lines = [
        {"kind": "external", "id": "a", "usd": "7", "t": "2026-09-30T23:59:59+00:00"},
        {"kind": "external", "id": "b", "usd": "3", "t": "2026-10-01T00:00:00+00:00"},
        {"kind": "external", "id": "c", "usd": "1", "t": "2026-11-10T23:00:00+00:00"},
        {"kind": "external", "id": "d", "usd": "9", "t": "2026-11-11T00:00:00+00:00"},
        {"kind": "reserve", "id": "r", "usd": "4", "t": "2026-11-10T01:00:00+00:00"},
        {"kind": "settle", "id": "r", "usd": "2", "t": "2026-11-11T01:00:00+00:00"},
    ]
    assert pool_total(lines, start=date(2026, 10, 1), end=date(2026, 11, 10)) == Decimal("6")


def test_summary_shows_both_numbers(tmp_path: Path) -> None:
    guard = _guard(tmp_path, "2026-10-30T12:00:00")
    guard.record_external(Decimal("12.5"), note="x")
    summary = guard.summary()
    assert Decimal(summary["spent_or_reserved_usd"]) == Decimal("12.5")
    assert Decimal(summary["pool"]["spent_or_reserved_usd"]) == Decimal("12.5")
    assert Decimal(summary["pool"]["remaining_usd"]) == Decimal("87.5")
    json.dumps(summary)
