"""Observed resource usage for one run: model spend, tokens and Unity worker time (plan section 6).

The compute-efficiency outcome must show what a run really consumed, failed and repair attempts
included, so both sources are read from what actually happened: settled invocation rows for the
models, and the wall time of every execution attempt for the worker.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from scenelab.contracts.evidence import ExecutionJob
from scenelab.models.ledger_postgres import SPENT_STATUSES
from scenelab.orchestration.pipeline import ExecutionPort
from scenelab.storage.models import InvocationRow


@dataclass(frozen=True)
class ModelUsage:
    usd: float
    input_tokens: int
    output_tokens: int
    invocations: int


def model_usage(engine: Any, run_id: UUID) -> ModelUsage:
    """Settled spend for a run, counting failed and indeterminate calls (they consume budget)."""
    with Session(engine) as session:
        rows = list(session.scalars(select(InvocationRow).where(InvocationRow.run_id == run_id)))
    spent = [row for row in rows if row.status in SPENT_STATUSES]
    return ModelUsage(
        usd=float(sum(float(row.actual_usd or 0) for row in spent)),
        input_tokens=sum(int(row.input_tokens or 0) for row in spent),
        output_tokens=sum(int(row.output_tokens or 0) for row in spent),
        invocations=len(spent),
    )


class TimedExecutor:
    """An execution port that records the wall time of every attempt, failures included.

    A real Unity attempt that dies still occupied the worker, so its seconds count; an executor that
    raises is timed in a ``finally`` and the error propagates unchanged.
    """

    def __init__(self, inner: ExecutionPort) -> None:
        self._inner = inner
        self.seconds: dict[UUID, float] = {}
        self.attempts: dict[UUID, int] = {}

    @property
    def inner(self) -> ExecutionPort:
        """The wrapped port, so the driver can hand a UnityExecutor its cancellation predicate."""
        return self._inner

    def __call__(
        self,
        job: ExecutionJob,
        spec: Any,
        episode: Any,
        out_dir: Path,
        **kwargs: Any,
    ) -> Any:
        started = time.perf_counter()
        try:
            return self._inner(job, spec, episode, out_dir, **kwargs)
        finally:
            elapsed = time.perf_counter() - started
            self.seconds[job.run_id] = self.seconds.get(job.run_id, 0.0) + elapsed
            self.attempts[job.run_id] = self.attempts.get(job.run_id, 0) + 1
