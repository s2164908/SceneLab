"""PostgreSQL-backed InvocationLedger (plan T06).

The run row is locked for every reservation, so two concurrent calls can never reserve the same
last dollar. ``spent`` counts settled calls (including conservatively-consumed failures and
indeterminate outcomes); ``reserved`` counts RESERVED/SENT calls. A stored response is returned for
a duplicate idempotency key, so an already-answered call is never re-sent.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from scenelab.contracts.agents import AgentRole, InvocationContext, ModelQuote, ModelResponse
from scenelab.contracts.errors import BudgetExhaustedError, SceneLabError
from scenelab.contracts.runs import InvocationStatus
from scenelab.models.ledger import TERMINAL, InvocationRecord
from scenelab.models.registry import usd
from scenelab.storage.models import InvocationRow, RunRow

SPENT_STATUSES = frozenset(
    {
        InvocationStatus.SUCCEEDED.value,
        InvocationStatus.FAILED.value,
        InvocationStatus.INDETERMINATE.value,
    }
)
RESERVED_STATUSES = frozenset({InvocationStatus.RESERVED.value, InvocationStatus.SENT.value})


def invocation_usage(tx: Session, run_id: UUID) -> tuple[Decimal, Decimal]:
    """A run's settled and held inference spend, read from ``agent_invocations``.

    The ledger is the only record of spend: the run row's ``inference_spent_usd`` and
    ``inference_reserved_usd`` columns are never written, so every reader comes here.
    """
    rows = tx.scalars(select(InvocationRow).where(InvocationRow.run_id == run_id)).all()
    spent = sum((usd(row.actual_usd) for row in rows if row.status in SPENT_STATUSES), Decimal(0))
    reserved = sum(
        (usd(row.reserved_usd) for row in rows if row.status in RESERVED_STATUSES), Decimal(0)
    )
    return spent, reserved


class PostgresInvocationLedger:
    """``InvocationLedger`` over ``agent_invocations`` with the run-row budget check."""

    def __init__(self, engine: Engine, *, clock: Any = None) -> None:
        self.engine = engine
        self.sessions = sessionmaker(engine, expire_on_commit=False)
        self.write_guard: Callable[[Session, UUID], None] | None = None
        self._clock = clock or (lambda: datetime.now(UTC))

    # --- queries ------------------------------------------------------------------------------ #
    def lookup(self, run_id: UUID, idempotency_key: str) -> InvocationRecord | None:
        with self.sessions() as tx:
            row = self._find(tx, run_id, idempotency_key)
        return None if row is None else self._record(row)

    def get(self, invocation_id: UUID) -> InvocationRecord:
        with self.sessions() as tx:
            row = tx.get(InvocationRow, invocation_id)
        if row is None:
            raise SceneLabError("invocation not found", code="INTERNAL_ERROR")
        return self._record(row)

    def records(self, run_id: UUID | None = None) -> list[InvocationRecord]:
        with self.sessions() as tx:
            query = select(InvocationRow).order_by(InvocationRow.started_at, InvocationRow.id)
            if run_id is not None:
                query = query.where(InvocationRow.run_id == run_id)
            return [self._record(row) for row in tx.scalars(query)]

    def usage(self, run_id: UUID) -> tuple[Decimal, Decimal]:
        with self.sessions() as tx:
            return invocation_usage(tx, run_id)

    def recover_stale_sent(self, older_than: datetime, *, run_id: UUID | None = None) -> int:
        """A SENT call whose process died is INDETERMINATE: conservatively consumed, never re-sent."""
        recovered = 0
        with self.sessions.begin() as tx:
            if self.write_guard is not None:
                run_ids = (
                    [run_id]
                    if run_id is not None
                    else sorted(set(tx.scalars(select(InvocationRow.run_id))), key=str)
                )
                for current_run in run_ids:
                    self.write_guard(tx, current_run)
            query = select(InvocationRow).where(
                InvocationRow.status == InvocationStatus.SENT.value,
                InvocationRow.started_at.is_not(None),
                InvocationRow.started_at <= older_than,
            )
            if run_id is not None:
                query = query.where(InvocationRow.run_id == run_id)
            for row in tx.scalars(query.with_for_update()):
                row.status = InvocationStatus.INDETERMINATE.value
                row.actual_usd = usd(row.reserved_usd)
                row.output_json = {
                    "error_code": "MODEL_PROVIDER_ERROR",
                    "indeterminate": True,
                }
                row.ended_at = self._clock()
                recovered += 1
            tx.flush()
        return recovered

    # --- protocol ----------------------------------------------------------------------------- #
    def reserve(
        self, context: InvocationContext, quote: ModelQuote, *, input_hash: str, prompt_hash: str
    ) -> InvocationRecord:
        proposed = usd(quote.cost_upper_bound_usd)
        with self.sessions.begin() as tx:
            run = tx.scalar(select(RunRow).where(RunRow.id == context.run_id).with_for_update())
            if run is None:
                raise SceneLabError("run not found", code="INTERNAL_ERROR")
            existing = self._find(tx, context.run_id, context.idempotency_key)
            if existing is not None:
                return self._record(existing)
            limit = usd(run.budget_json.get("inference_usd", 0))
            spent, reserved = self._usage_in(tx, context.run_id)
            if spent + reserved + proposed > limit:
                raise BudgetExhaustedError(
                    f"inference budget exhausted: spent {spent} + reserved {reserved} "
                    f"+ proposed {proposed} > limit {limit}",
                    cap="inference_usd",
                    run_id=context.run_id,
                    observed=float(spent + reserved + proposed),
                    limit=float(limit),
                )
            row = InvocationRow(
                id=uuid4(),
                run_id=context.run_id,
                candidate_id=context.candidate_id,
                role=context.agent_role.value,
                input_hash=input_hash,
                idempotency_key=context.idempotency_key,
                model_id=quote.model_id,
                prompt_hash=prompt_hash,
                status=InvocationStatus.RESERVED.value,
                reserved_usd=proposed,
                actual_usd=Decimal(0),
                started_at=self._clock(),
            )
            tx.add(row)
            tx.flush()
            return self._record(row)

    def mark_sent(self, invocation_id: UUID) -> InvocationRecord:
        with self.sessions.begin() as tx:
            row = tx.get(InvocationRow, invocation_id)
            if row is None or row.status != InvocationStatus.RESERVED.value:
                raise SceneLabError(
                    f"invocation {invocation_id} cannot be sent from "
                    f"{row.status if row else 'missing'}",
                    code="INTERNAL_ERROR",
                )
            row.status = InvocationStatus.SENT.value
            tx.flush()
            return self._record(row)

    def record_success(
        self, invocation_id: UUID, response: ModelResponse, spent_usd: Decimal
    ) -> InvocationRecord:
        return self._settle(
            invocation_id,
            status=InvocationStatus.SUCCEEDED.value,
            actual_usd=usd(spent_usd),
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            output_json=response.model_dump(mode="json"),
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
        return self._settle(
            invocation_id,
            status=(
                InvocationStatus.INDETERMINATE.value
                if indeterminate
                else InvocationStatus.FAILED.value
            ),
            actual_usd=usd(spent_usd),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            output_json={"error_code": error_code, "indeterminate": indeterminate},
        )

    # --- helpers ------------------------------------------------------------------------------ #
    def _settle(self, invocation_id: UUID, **changes: Any) -> InvocationRecord:
        with self.sessions.begin() as tx:
            row = tx.get(InvocationRow, invocation_id)
            if row is None:
                raise SceneLabError("invocation not found", code="INTERNAL_ERROR")
            if InvocationStatus(row.status) in TERMINAL:
                raise SceneLabError(
                    f"invocation {invocation_id} is already {row.status}", code="INTERNAL_ERROR"
                )
            for key, value in changes.items():
                setattr(row, key, value)
            row.ended_at = self._clock()
            tx.flush()
            return self._record(row)

    @staticmethod
    def _find(tx: Session, run_id: UUID, idempotency_key: str) -> InvocationRow | None:
        return tx.scalar(
            select(InvocationRow).where(
                InvocationRow.run_id == run_id,
                InvocationRow.idempotency_key == idempotency_key,
            )
        )

    @staticmethod
    def _usage_in(tx: Session, run_id: UUID) -> tuple[Decimal, Decimal]:
        return invocation_usage(tx, run_id)

    @staticmethod
    def _record(row: InvocationRow) -> InvocationRecord:
        payload = row.output_json or {}
        error_code = payload.get("error_code") if "error_code" in payload else None
        return InvocationRecord(
            invocation_id=row.id,
            run_id=row.run_id,
            candidate_id=row.candidate_id,
            role=AgentRole(row.role),
            input_hash=row.input_hash,
            idempotency_key=row.idempotency_key,
            model_id=row.model_id,
            prompt_hash=row.prompt_hash,
            status=InvocationStatus(row.status),
            reserved_usd=usd(row.reserved_usd),
            actual_usd=usd(row.actual_usd) if row.actual_usd is not None else None,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            response=None if error_code is not None else (row.output_json or None),
            error_code=error_code,
            started_at=row.started_at,
            ended_at=row.ended_at,
        )
