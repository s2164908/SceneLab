"""The API spend guard (DEC-43): every live model call together stays within a billing-cycle cap.

The operator capped all API spend at US$100 per BILLING CYCLE (2026-10-21; corrected 2026-10-29: the
account renews on the 17th of each month, so a cycle runs from the 17th to the 16th, not over a calendar
month).  The cycle's start day is ``SCENELAB_BILLING_CYCLE_DAY`` (default 17).  Per-run budgets
(``--budget-usd``, the stage 3 lock's caps) bound one run; this guard bounds the sum of every run,
canary, probe and service call on the machine.  Before a live request the caller reserves the
request's worst case here; afterwards it settles the reservation with what the request actually
cost.  A reservation that would take the month over the cap is refused, so no request is sent.

The record is an append-only JSON-lines file (``~/.local/state/scenelab/api-spend.jsonl``, or
``SCENELAB_SPEND_LEDGER``), shared by every process through an exclusive ``flock``.  A month's
total counts each settled reservation at its actual cost and each open one at its worst case, so a
process that dies mid-request keeps its reservation charged (conservative, as the per-run ledgers
are).  A period is a UTC billing cycle, named by its start date (``2026-10-17`` is 17 Oct to 16 Nov); a
ledger line belongs to the cycle of its own timestamp ``t`` (legacy lines tagged ``YYYY-MM`` carry ``t`` too),
and a settlement belongs to the cycle of the reservation it settles.  ``external`` lines record spend made outside the guard
(for example the held-out pilot's last DeepSeek block, which runs pinned code).
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import ROUND_UP, Decimal
from pathlib import Path
from typing import Any, Final, TextIO

from scenelab.contracts.errors import BudgetExhaustedError
from scenelab.contracts.runs import InvocationStatus

CAP_ENV: Final = "SCENELAB_MONTHLY_BUDGET_USD"
CYCLE_DAY_ENV: Final = "SCENELAB_BILLING_CYCLE_DAY"
DEFAULT_CYCLE_DAY: Final = 17
LEDGER_ENV: Final = "SCENELAB_SPEND_LEDGER"
DEFAULT_CAP_USD: Final = Decimal("100")
DEFAULT_LEDGER: Final = Path.home() / ".local" / "state" / "scenelab" / "api-spend.jsonl"
MICRO: Final = Decimal("0.000001")


class MonthlyBudgetExhausted(BudgetExhaustedError):
    """The request's worst case would take this month's API spend over the cap; nothing was sent."""


def _lock(fh: TextIO, *, exclusive: bool) -> None:
    """Take (or release) the ledger's process-wide lock: ``flock`` on the Linux worker, a lock on the
    first byte on Windows (stage 1's worker)."""
    if sys.platform == "win32":
        import msvcrt

        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK if exclusive else msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fh.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_UN)


def _valid_cycle_day(day: int) -> int:
    if not 1 <= day <= 28:
        raise ValueError(f"the billing cycle's start day must be 1-28 (got {day})")
    return day


def cycle_start(moment: datetime | date, day: int = DEFAULT_CYCLE_DAY) -> date:
    """First day of the billing cycle containing ``moment`` (UTC): the ``day`` of its month, or of the
    previous month before that day."""
    _valid_cycle_day(day)
    when = moment.astimezone(UTC).date() if isinstance(moment, datetime) else moment
    if when.day >= day:
        return date(when.year, when.month, day)
    year, month = (when.year, when.month - 1) if when.month > 1 else (when.year - 1, 12)
    return date(year, month, day)


def cycle_end(start: date) -> date:
    """The first day of the next cycle (the cycle is [start, end))."""
    year, month = (start.year, start.month + 1) if start.month < 12 else (start.year + 1, 1)
    return date(year, month, start.day)


def cycle_key(moment: datetime | date, day: int = DEFAULT_CYCLE_DAY) -> str:
    """The period name of the cycle containing ``moment``: its start date, ``YYYY-MM-DD``."""
    return cycle_start(moment, day).isoformat()


def normalise_period(value: str, day: int = DEFAULT_CYCLE_DAY) -> str:
    """A period named by the caller: ``YYYY-MM-DD`` (any date: its cycle) or the legacy ``YYYY-MM`` (the
    cycle that starts on ``day`` of that month)."""
    if len(value) == 7:
        year, month = (int(part) for part in value.split("-"))
        return cycle_key(date(year, month, day), day)
    return cycle_key(date.fromisoformat(value), day)


def period_of_line(line: dict[str, Any], day: int = DEFAULT_CYCLE_DAY) -> str:
    """The cycle a reserve or external ledger line belongs to: its own timestamp's, else its tag's."""
    raw = line.get("t")
    if isinstance(raw, str):
        try:
            stamp = datetime.fromisoformat(raw)
        except ValueError:
            stamp = None
        if stamp is not None:
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
            return cycle_key(stamp, day)
    return normalise_period(str(line.get("month")), day)


def _usd(value: Decimal | float | str) -> Decimal:
    return Decimal(str(value)).quantize(MICRO, rounding=ROUND_UP)


@dataclass
class MonthlySpendGuard:
    path: Path = DEFAULT_LEDGER
    cap_usd: Decimal = DEFAULT_CAP_USD
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    cycle_day: int = DEFAULT_CYCLE_DAY

    @classmethod
    def from_env(cls) -> MonthlySpendGuard:
        cap = os.environ.get(CAP_ENV)
        path = os.environ.get(LEDGER_ENV)
        day = os.environ.get(CYCLE_DAY_ENV)
        return cls(
            path=Path(path) if path else DEFAULT_LEDGER,
            cap_usd=_usd(cap) if cap else DEFAULT_CAP_USD,
            cycle_day=_valid_cycle_day(int(day)) if day else DEFAULT_CYCLE_DAY,
        )

    def _month(self) -> str:
        """The current period: the billing cycle's start date (the name is kept from the calendar-month
        guard; the gate, the pool guard and the callers still say "month")."""
        return cycle_key(self.clock(), self.cycle_day)

    def _period(self, value: str | None) -> str:
        return normalise_period(value, self.cycle_day) if value else self._month()

    @contextmanager
    def _locked(self) -> Iterator[TextIO]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+", encoding="utf-8") as fh:
            _lock(fh, exclusive=True)
            try:
                fh.seek(0)
                yield fh
            finally:
                _lock(fh, exclusive=False)

    def _external_period(self, line: dict[str, Any]) -> str:
        """An external line is charged to the period its tag names, else the one of its timestamp."""
        tag = line.get("month")
        if isinstance(tag, str):
            try:
                return normalise_period(tag, self.cycle_day)
            except ValueError:
                pass
        return period_of_line(line, self.cycle_day)

    def _total(self, lines: list[dict[str, Any]], period: str) -> Decimal:
        """The period's spend.  A reservation (and its settlement) belongs to the cycle of the
        reservation line's own timestamp; an external line to the cycle of its tag when it names one
        (``record_external(month=...)``), else of its timestamp."""
        open_: dict[str, Decimal] = {}
        settled: dict[str, Decimal] = {}
        external = Decimal(0)
        for line in lines:
            kind = line.get("kind")
            if kind == "reserve":
                if period_of_line(line, self.cycle_day) == period:
                    open_[line["id"]] = Decimal(line["usd"])
            elif kind == "settle":
                settled[line["id"]] = Decimal(line["usd"])
            elif kind == "external" and self._external_period(line) == period:
                external += Decimal(line["usd"])
        return sum((settled.get(k, v) for k, v in open_.items()), external)

    @staticmethod
    def _read(fh: TextIO) -> list[dict[str, Any]]:
        return [json.loads(raw) for raw in fh.read().splitlines() if raw.strip()]

    def _append(self, fh: TextIO, line: dict[str, Any]) -> None:
        fh.seek(0, os.SEEK_END)
        fh.write(json.dumps(line, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())  # a spend record must not be lost with the host

    def month_to_date(self, month: str | None = None) -> Decimal:
        """This month's spend: settled reservations at cost, open ones at their worst case."""
        if not self.path.exists():
            return Decimal(0)
        with self._locked() as fh:
            return self._total(self._read(fh), self._period(month))

    def reserve(self, worst_case_usd: Decimal, *, source: str) -> tuple[str, str]:
        """Reserve a request's worst case; returns the reservation's (id, month).  Raises
        :class:`MonthlyBudgetExhausted` when the month would go over the cap."""
        amount = _usd(worst_case_usd)
        month = self._month()
        with self._locked() as fh:
            total = self._total(self._read(fh), month)
            if total + amount > self.cap_usd:
                raise MonthlyBudgetExhausted(
                    f"monthly API budget: {month} has US${total} spent or reserved; this request's "
                    f"worst case US${amount} would pass the US${self.cap_usd} cap "
                    f"({CAP_ENV}, DEC-43)",
                    cap="monthly_usd",
                    observed=float(total + amount),
                    limit=float(self.cap_usd),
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
                    "t": self.clock().isoformat(timespec="seconds"),
                },
            )
        return rid, month

    def settle(self, reservation: tuple[str, str], actual_usd: Decimal) -> None:
        """Replace a reservation's worst case with what the request cost."""
        rid, month = reservation
        with self._locked() as fh:
            self._append(
                fh,
                {
                    "kind": "settle",
                    "id": rid,
                    "month": month,
                    "usd": str(_usd(actual_usd)),
                    "t": self.clock().isoformat(timespec="seconds"),
                },
            )

    def record_external(self, usd: Decimal, *, note: str, month: str | None = None) -> None:
        """Spend made outside the guard (charged to ``month``, default this month)."""
        with self._locked() as fh:
            self._append(
                fh,
                {
                    "kind": "external",
                    "id": uuid.uuid4().hex,
                    "month": self._period(month),
                    "usd": str(_usd(usd)),
                    "source": note[:200],
                    "t": self.clock().isoformat(timespec="seconds"),
                },
            )

    def summary(self, month: str | None = None) -> dict[str, Any]:
        """The cycle's spend (``month`` is a cycle: any date in it, or the legacy ``YYYY-MM``)."""
        period = self._period(month)
        spent = self.month_to_date(period)
        start = date.fromisoformat(period)
        return {
            "cycle": period,
            "cycle_start": start.isoformat(),
            "cycle_end_exclusive": cycle_end(start).isoformat(),
            "month": period,  # kept for callers written against the calendar-month guard
            "cap_usd": str(self.cap_usd),
            "spent_or_reserved_usd": str(spent),
            "remaining_usd": str(max(Decimal(0), self.cap_usd - spent)),
            "ledger": str(self.path),
        }


class MonthlyGuardedLedger:
    """An :class:`~scenelab.models.ledger.InvocationLedger` that mirrors every reservation and
    settlement into the monthly guard: the gateway's own worst case (both attempts) is reserved
    against the month before the run's ledger reserves it, and the settled spend replaces it.

    ``build_gateway(live=True)`` wraps the run's ledger in this, so every live pipeline call (the
    API service, ``run``, ``benchmark``, ``plan``, the canaries) passes the guard."""

    def __init__(self, inner: Any, guard: MonthlySpendGuard) -> None:
        self.inner = inner
        self.guard = guard
        self._held: dict[Any, tuple[str, str]] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def lookup(self, run_id: Any, idempotency_key: str) -> Any:
        return self.inner.lookup(run_id, idempotency_key)

    def reserve(self, context: Any, quote: Any, *, input_hash: str, prompt_hash: str) -> Any:
        held = self.guard.reserve(
            Decimal(str(quote.cost_upper_bound_usd)),
            source=f"gateway:{getattr(context.agent_role, 'value', context.agent_role)}",
        )
        try:
            record = self.inner.reserve(
                context, quote, input_hash=input_hash, prompt_hash=prompt_hash
            )
        except BaseException:
            self.guard.settle(held, Decimal(0))
            raise
        if record.invocation_id in self._held or record.status != InvocationStatus.RESERVED:
            self.guard.settle(held, Decimal(0))  # an existing record: nothing new will be sent
        else:
            self._held[record.invocation_id] = held
        return record

    def mark_sent(self, invocation_id: Any) -> Any:
        return self.inner.mark_sent(invocation_id)

    def _settle(self, invocation_id: Any, spent_usd: Decimal) -> None:
        held = self._held.pop(invocation_id, None)
        if held is not None:
            self.guard.settle(held, spent_usd)

    def record_success(self, invocation_id: Any, response: Any, spent_usd: Decimal) -> Any:
        record = self.inner.record_success(invocation_id, response, spent_usd)
        self._settle(invocation_id, spent_usd)
        return record

    def record_failure(self, invocation_id: Any, *, spent_usd: Decimal, **kw: Any) -> Any:
        record = self.inner.record_failure(invocation_id, spent_usd=spent_usd, **kw)
        self._settle(invocation_id, spent_usd)
        return record
