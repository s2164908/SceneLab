"""The Stage 3.1 spend pool: one US$100 across 2026-10-01 .. 2026-11-10 (the operator, 28 Oct).

``MonthlySpendGuard`` (DEC-43) resets on 1 November and would then allow another US$100, so by itself
it cannot enforce a single pool.  ``PooledSpendGuard`` is the Stage 3.1 path's guard: it reserves
exactly like the monthly guard (same ledger, same month-tagged lines, same worst case, same flock), and
in the same locked section also refuses a request whose worst case would take the pool total, counted
from the ledger lines' own timestamps, past the pool cap.  The monthly guard is unchanged, so v2 and
stage 3 behave as before; both numbers are in ``summary``.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Final

from scenelab.models.monthly_budget import (
    MonthlyBudgetExhausted,
    MonthlySpendGuard,
    _usd,
)

POOL_START: Final = date(2026, 10, 1)
POOL_END: Final = date(2026, 11, 10)
POOL_CAP_USD: Final = Decimal("100")
POOL_ENV: Final = "SCENELAB_POOL_BUDGET_USD"


def _day(line: dict[str, Any]) -> date | None:
    raw = line.get("t")
    if not isinstance(raw, str):
        return None
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return stamp.astimezone(UTC).date() if stamp.tzinfo else stamp.date()


def pool_total(
    lines: list[dict[str, Any]], *, start: date = POOL_START, end: date = POOL_END
) -> Decimal:
    """Spend inside the window: a reservation counts at its settlement (else its worst case) when its
    own line is dated inside the window; external lines by their own date."""
    open_: dict[str, Decimal] = {}
    settled: dict[str, Decimal] = {}
    external = Decimal(0)
    for line in lines:
        kind = line.get("kind")
        if kind == "settle":
            settled[line["id"]] = Decimal(line["usd"])
            continue
        day = _day(line)
        if day is None or not start <= day <= end:
            continue
        if kind == "reserve":
            open_[line["id"]] = Decimal(line["usd"])
        elif kind == "external":
            external += Decimal(line["usd"])
    return sum((settled.get(k, v) for k, v in open_.items()), external)


class PooledSpendGuard(MonthlySpendGuard):
    pool_cap_usd: Decimal = POOL_CAP_USD
    pool_start: date = POOL_START
    pool_end: date = POOL_END

    @classmethod
    def from_env(cls) -> PooledSpendGuard:
        base = MonthlySpendGuard.from_env()
        guard = cls(path=base.path, cap_usd=base.cap_usd)
        cap = os.environ.get(POOL_ENV)
        if cap:
            guard.pool_cap_usd = _usd(cap)
        return guard

    def pool_to_date(self) -> Decimal:
        if not self.path.exists():
            return Decimal(0)
        with self._locked() as fh:
            return pool_total(self._read(fh), start=self.pool_start, end=self.pool_end)

    def reserve(self, worst_case_usd: Decimal, *, source: str) -> tuple[str, str]:
        amount = _usd(worst_case_usd)
        now = self.clock().astimezone(UTC)
        month = self._month()
        with self._locked() as fh:
            lines = self._read(fh)
            month_total = self._total(lines, month)
            if month_total + amount > self.cap_usd:
                raise MonthlyBudgetExhausted(
                    f"monthly API budget: {month} has US${month_total} spent or reserved; this "
                    f"request's worst case US${amount} would pass the US${self.cap_usd} cap",
                    cap="monthly_usd",
                    observed=float(month_total + amount),
                    limit=float(self.cap_usd),
                )
            if self.pool_start <= now.date() <= self.pool_end:
                spent = pool_total(lines, start=self.pool_start, end=self.pool_end)
                if spent + amount > self.pool_cap_usd:
                    raise MonthlyBudgetExhausted(
                        f"Stage 3.1 spend pool {self.pool_start}..{self.pool_end}: US${spent} spent "
                        f"or reserved; this request's worst case US${amount} would pass the "
                        f"US${self.pool_cap_usd} pool",
                        cap="pool_usd",
                        observed=float(spent + amount),
                        limit=float(self.pool_cap_usd),
                    )
            rid = uuid.uuid4().hex
            self._append(
                fh,
                {
                    "kind": "reserve",
                    "id": rid,
                    "month": month,
                    "usd": str(amount),
                    "source": source[:120],
                    "t": now.isoformat(timespec="seconds"),
                },
            )
        return rid, month

    def summary(self, month: str | None = None) -> dict[str, Any]:
        out = super().summary(month)
        pool = self.pool_to_date()
        out["pool"] = {
            "window": f"{self.pool_start}..{self.pool_end}",
            "cap_usd": str(self.pool_cap_usd),
            "spent_or_reserved_usd": str(pool),
            "remaining_usd": str(max(Decimal(0), self.pool_cap_usd - pool)),
        }
        return out

    def by_source(self, *, day: date | None = None) -> dict[str, str]:
        """Spend by ledger ``source`` prefix (text before the second colon), optionally one UTC day."""
        if not self.path.exists():
            return {}
        totals: dict[str, Decimal] = {}
        with self._locked() as fh:
            lines = self._read(fh)
        settled = {
            line["id"]: Decimal(line["usd"]) for line in lines if line.get("kind") == "settle"
        }
        for line in lines:
            if line.get("kind") not in {"reserve", "external"}:
                continue
            if day is not None and _day(line) != day:
                continue
            value = (
                settled.get(line["id"], Decimal(line["usd"]))
                if line["kind"] == "reserve"
                else Decimal(line["usd"])
            )
            key = ":".join(str(line.get("source", "?")).split(":")[:2])
            totals[key] = totals.get(key, Decimal(0)) + value
        return {k: str(v) for k, v in sorted(totals.items())}


__all__ = ["POOL_CAP_USD", "POOL_END", "POOL_START", "PooledSpendGuard", "pool_total"]
