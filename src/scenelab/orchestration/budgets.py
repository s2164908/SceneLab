"""Budget permits and the worker-second feasibility rule (plan T06 / §3)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scenelab.contracts.errors import BudgetExhaustedError, SceneLabError
from scenelab.contracts.runs import (
    BudgetLimits,
    CandidateKind,
    CandidatePermit,
    ExecutionPermit,
    InvocationPermit,
)
from scenelab.models.ledger_postgres import RESERVED_STATUSES, SPENT_STATUSES
from scenelab.models.registry import usd
from scenelab.storage.models import CandidateRow, InvocationRow, JobRow, RunRow

BudgetCap = Literal[
    "candidate_cap",
    "debug_descendants_per_root",
    "exploration_rounds",
    "unity_worker_s",
    "inference_usd",
    "wall_time_s",
]


def worker_second_feasibility(
    limits: BudgetLimits,
    *,
    job_timeout_s: int,
    termination_grace_s: int,
    replay_reserved_worker_s_each: int,
) -> tuple[bool, BudgetCap | None, str]:
    """Check that the default caps are jointly satisfiable by reserved worker-seconds.

    Every candidate job reserves ``job_timeout_s + termination_grace_s``; the three final replays
    are reserved together before exploration can consume the rest. When the reservation does not
    fit, the worker-second cap is the binding one and must be named.
    """
    per_job = job_timeout_s + termination_grace_s
    needed = (limits.candidate_cap + 3) * per_job
    if needed <= limits.unity_worker_s:
        return True, None, f"{needed}s reserved of {limits.unity_worker_s}s"
    max_candidates = (limits.unity_worker_s - 3 * per_job) // per_job
    return (
        False,
        "unity_worker_s",
        f"reserving {needed}s exceeds the unity_worker_s cap {limits.unity_worker_s}s "
        f"(at most {max_candidates} candidate jobs fit while keeping the replay reserve; "
        f"replay reserve {replay_reserved_worker_s_each}s each is not silently reduced)",
    )


def reserve_candidate(
    tx: Session,
    run_id: UUID,
    *,
    parent_id: UUID | None,
    kind: CandidateKind,
    creation_key: str,
) -> CandidatePermit:
    """Allocate one candidate slot under the run-row lock, including the debug-descendant cap."""
    run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
    if run is None:
        raise SceneLabError("run not found", code="INTERNAL_ERROR")
    limits = BudgetLimits.model_validate(run.budget_json)
    total = tx.scalar(
        select(func.count()).select_from(CandidateRow).where(CandidateRow.run_id == run_id)
    )
    if total is not None and total >= limits.candidate_cap:
        raise BudgetExhaustedError(
            f"candidate cap reached: {total} >= {limits.candidate_cap}",
            cap="candidate_cap",
            run_id=run_id,
            observed=total,
            limit=limits.candidate_cap,
        )
    if kind is CandidateKind.DEBUG and parent_id is not None:
        root_id = tx.scalar(select(CandidateRow.root_id).where(CandidateRow.id == parent_id))
        if root_id is not None:
            debug_count = tx.scalar(
                select(func.count())
                .select_from(CandidateRow)
                .where(
                    CandidateRow.run_id == run_id,
                    CandidateRow.root_id == root_id,
                    CandidateRow.kind == "debug",
                )
            )
            if debug_count is not None and debug_count >= limits.debug_descendants_per_root:
                raise BudgetExhaustedError(
                    f"debug descendant cap reached: {debug_count} >= "
                    f"{limits.debug_descendants_per_root}",
                    cap="debug_descendants_per_root",
                    run_id=run_id,
                    observed=debug_count,
                    limit=limits.debug_descendants_per_root,
                )
    return CandidatePermit(
        permit_id=uuid4(),
        run_id=run_id,
        parent_id=parent_id,
        kind=kind,
        creation_key=creation_key,
        remaining=max(0, limits.candidate_cap - (total or 0) - 1),
    )


def reserve_invocation(
    tx: Session,
    run_id: UUID,
    *,
    proposed_usd: Decimal,
) -> InvocationPermit:
    """Check inference budget under the same run-row lock the ledger uses."""
    run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
    if run is None:
        raise SceneLabError("run not found", code="INTERNAL_ERROR")
    limit = usd(run.budget_json.get("inference_usd", 0))
    rows = tx.scalars(select(InvocationRow).where(InvocationRow.run_id == run_id)).all()
    spent = sum((usd(row.actual_usd) for row in rows if row.status in SPENT_STATUSES), Decimal(0))
    reserved = sum(
        (usd(row.reserved_usd) for row in rows if row.status in RESERVED_STATUSES), Decimal(0)
    )
    proposed = usd(proposed_usd)
    if spent + reserved + proposed > limit:
        raise BudgetExhaustedError(
            f"inference budget exhausted: {spent} + {reserved} + {proposed} > {limit}",
            cap="inference_usd",
            run_id=run_id,
            observed=float(spent + reserved + proposed),
            limit=float(limit),
        )
    return InvocationPermit(
        permit_id=uuid4(),
        run_id=run_id,
        proposed_usd=proposed,
        spent_usd=spent,
        reserved_usd=reserved,
        remaining_usd=limit - spent - reserved - proposed,
    )


def reserve_execution(
    tx: Session,
    run_id: UUID,
    *,
    worker_seconds: int,
    purpose: str,
    replay_reserved_worker_s: int = 0,
) -> ExecutionPermit:
    """Reserve worker-seconds; the replay reserve is never consumed by exploration jobs."""
    run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
    if run is None:
        raise SceneLabError("run not found", code="INTERNAL_ERROR")
    limits = BudgetLimits.model_validate(run.budget_json)
    candidate_committed = int(
        tx.scalar(
            select(func.coalesce(func.sum(JobRow.timeout_s), 0)).where(
                JobRow.run_id == run_id,
                JobRow.kind != "final_replay",
            )
        )
        or 0
    )
    replay_committed = int(
        tx.scalar(
            select(func.coalesce(func.sum(JobRow.timeout_s), 0)).where(
                JobRow.run_id == run_id,
                JobRow.kind == "final_replay",
            )
        )
        or 0
    )
    if purpose == "final_replay":
        used = candidate_committed + replay_committed
        reserve_check = used + worker_seconds
    else:
        used = candidate_committed
        reserve_check = used + worker_seconds + replay_reserved_worker_s
    if reserve_check > limits.unity_worker_s:
        binding = "replay reserve" if purpose != "final_replay" else "worker cap"
        raise BudgetExhaustedError(
            f"unity worker-second cap reached ({binding}): {reserve_check} > "
            f"{limits.unity_worker_s}",
            cap="unity_worker_s",
            run_id=run_id,
            observed=reserve_check,
            limit=limits.unity_worker_s,
        )
    return ExecutionPermit(
        permit_id=uuid4(),
        run_id=run_id,
        purpose=purpose,
        worker_seconds=worker_seconds,
        remaining_worker_seconds=limits.unity_worker_s - reserve_check,
    )
