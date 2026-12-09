"""Invocation ledger: the reserve -> send -> settle protocol every model call goes through.

States are ``RESERVED -> SENT -> SUCCEEDED | FAILED``; a process lost after ``SENT`` without a stored
response becomes ``INDETERMINATE`` (plan §2.3).  ``spent`` is never refunded merely because the
output was unusable, and an uncertain external call is never resent automatically.

``InMemoryInvocationLedger`` serves tests and single-process demos.  The PostgreSQL-backed
implementation (T06) implements the same protocol inside the run-row-locked transaction that checks
``spent + reserved + proposed <= limit``.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable
from uuid import UUID, uuid4

from scenelab.contracts.agents import AgentRole, InvocationContext, ModelQuote, ModelResponse
from scenelab.contracts.errors import BudgetExhaustedError, SceneLabError
from scenelab.contracts.runs import InvocationStatus
from scenelab.models.registry import usd

TERMINAL = frozenset(
    {InvocationStatus.SUCCEEDED, InvocationStatus.FAILED, InvocationStatus.INDETERMINATE}
)


@dataclass(frozen=True)
class InvocationRecord:
    invocation_id: UUID
    run_id: UUID
    candidate_id: UUID | None
    role: AgentRole
    input_hash: str
    idempotency_key: str
    model_id: str
    prompt_hash: str
    status: InvocationStatus
    reserved_usd: Decimal
    actual_usd: Decimal | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    response: dict | None = None  # ModelResponse JSON, stored so a duplicate key is never re-sent
    error_code: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None


@runtime_checkable
class InvocationLedger(Protocol):
    def lookup(self, run_id: UUID, idempotency_key: str) -> InvocationRecord | None: ...

    def reserve(
        self, context: InvocationContext, quote: ModelQuote, *, input_hash: str, prompt_hash: str
    ) -> InvocationRecord:
        """Reserve ``quote.cost_upper_bound_usd`` or raise :class:`BudgetExhaustedError`.

        Idempotent on ``(run_id, idempotency_key)``: an existing record is returned unchanged.
        """

    def mark_sent(self, invocation_id: UUID) -> InvocationRecord: ...

    def record_success(
        self, invocation_id: UUID, response: ModelResponse, spent_usd: Decimal
    ) -> InvocationRecord: ...

    def record_failure(
        self,
        invocation_id: UUID,
        *,
        error_code: str,
        spent_usd: Decimal,
        indeterminate: bool = False,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> InvocationRecord: ...


class InMemoryInvocationLedger:
    """Thread-safe budget ledger with a single inference-USD cap (the run's ``inference_usd``)."""

    def __init__(self, limit_usd: float | Decimal | str = 10, *, clock=None) -> None:
        self.limit = usd(limit_usd)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._records: dict[UUID, InvocationRecord] = {}
        self._by_key: dict[tuple[UUID, str], UUID] = {}
        self.spent = Decimal(0)
        self.reserved = Decimal(0)

    # --- queries ---------------------------------------------------------------------------
    def lookup(self, run_id: UUID, idempotency_key: str) -> InvocationRecord | None:
        with self._lock:
            found = self._by_key.get((run_id, idempotency_key))
            return self._records[found] if found else None

    def get(self, invocation_id: UUID) -> InvocationRecord:
        with self._lock:
            return self._records[invocation_id]

    def records(self) -> list[InvocationRecord]:
        with self._lock:
            return list(self._records.values())

    @property
    def remaining(self) -> Decimal:
        with self._lock:
            return self.limit - self.spent - self.reserved

    # --- protocol --------------------------------------------------------------------------
    def reserve(
        self, context: InvocationContext, quote: ModelQuote, *, input_hash: str, prompt_hash: str
    ) -> InvocationRecord:
        proposed = usd(quote.cost_upper_bound_usd)
        with self._lock:
            key = (context.run_id, context.idempotency_key)
            if key in self._by_key:
                return self._records[self._by_key[key]]
            if self.spent + self.reserved + proposed > self.limit:
                raise BudgetExhaustedError(
                    f"inference budget exhausted: spent {self.spent} + reserved {self.reserved} "
                    f"+ proposed {proposed} > limit {self.limit}",
                    cap="inference_usd",
                    run_id=context.run_id,
                    observed=float(self.spent + self.reserved + proposed),
                    limit=float(self.limit),
                )
            record = InvocationRecord(
                invocation_id=uuid4(),
                run_id=context.run_id,
                candidate_id=context.candidate_id,
                role=context.agent_role,
                input_hash=input_hash,
                idempotency_key=context.idempotency_key,
                model_id=quote.model_id,
                prompt_hash=prompt_hash,
                status=InvocationStatus.RESERVED,
                reserved_usd=proposed,
                started_at=self._clock(),
            )
            self._records[record.invocation_id] = record
            self._by_key[key] = record.invocation_id
            self.reserved += proposed
            return record

    def _settle(self, invocation_id: UUID, **changes: object) -> InvocationRecord:
        record = self._records[invocation_id]
        if record.status in TERMINAL:
            raise SceneLabError(
                f"invocation {invocation_id} is already {record.status.value}",
                code="INTERNAL_ERROR",
            )
        spent = changes["actual_usd"]
        assert isinstance(spent, Decimal)
        self.reserved -= record.reserved_usd
        # spend can exceed the reservation only by a bug; never let the ledger under-count
        self.spent += spent
        updated = replace(record, ended_at=self._clock(), **changes)  # type: ignore[arg-type]
        self._records[invocation_id] = updated
        return updated

    def mark_sent(self, invocation_id: UUID) -> InvocationRecord:
        with self._lock:
            record = self._records[invocation_id]
            if record.status != InvocationStatus.RESERVED:
                raise SceneLabError(
                    f"invocation {invocation_id} cannot be sent from {record.status.value}",
                    code="INTERNAL_ERROR",
                )
            updated = replace(record, status=InvocationStatus.SENT)
            self._records[invocation_id] = updated
            return updated

    def record_success(
        self, invocation_id: UUID, response: ModelResponse, spent_usd: Decimal
    ) -> InvocationRecord:
        with self._lock:
            return self._settle(
                invocation_id,
                status=InvocationStatus.SUCCEEDED,
                actual_usd=usd(spent_usd),
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                response=response.model_dump(mode="json"),
            )

    def record_failure(
        self,
        invocation_id: UUID,
        *,
        error_code: str,
        spent_usd: Decimal,
        indeterminate: bool = False,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> InvocationRecord:
        with self._lock:
            return self._settle(
                invocation_id,
                status=InvocationStatus.INDETERMINATE if indeterminate else InvocationStatus.FAILED,
                actual_usd=usd(spent_usd),
                error_code=error_code,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
