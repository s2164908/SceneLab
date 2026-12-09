"""Event vocabulary for the append-only per-run event stream (plan §2.3, ``events``)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import Field

from scenelab.contracts.common import ContractModel, Sha256Hex, StrictInt, UtcDatetime


class EventType(StrEnum):
    RUN_CREATED = "RUN_CREATED"
    RUN_STATUS_CHANGED = "RUN_STATUS_CHANGED"
    RUN_CANCEL_REQUESTED = "RUN_CANCEL_REQUESTED"
    CANDIDATE_CREATED = "CANDIDATE_CREATED"
    CANDIDATE_STATUS_CHANGED = "CANDIDATE_STATUS_CHANGED"
    JOB_CREATED = "JOB_CREATED"
    JOB_CLAIMED = "JOB_CLAIMED"
    JOB_COMPLETED = "JOB_COMPLETED"
    JOB_FAILED = "JOB_FAILED"
    JOB_LEASE_EXPIRED = "JOB_LEASE_EXPIRED"
    JOB_RETRY_SCHEDULED = "JOB_RETRY_SCHEDULED"
    JOB_CANCELLED = "JOB_CANCELLED"
    EVIDENCE_COMMITTED = "EVIDENCE_COMMITTED"
    TASK_CREATED = "TASK_CREATED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_FAILED = "TASK_FAILED"
    INVOCATION_RESERVED = "INVOCATION_RESERVED"
    INVOCATION_SENT = "INVOCATION_SENT"
    INVOCATION_SUCCEEDED = "INVOCATION_SUCCEEDED"
    INVOCATION_FAILED = "INVOCATION_FAILED"
    INVOCATION_INDETERMINATE = "INVOCATION_INDETERMINATE"
    CRITIQUE_RECORDED = "CRITIQUE_RECORDED"
    RANKING_RECORDED = "RANKING_RECORDED"
    BUDGET_RESERVED = "BUDGET_RESERVED"
    REPLAY_SCHEDULED = "REPLAY_SCHEDULED"
    # T06: an agent/planner requests a validated child candidate; the scheduler applies it once.
    CHILD_REQUESTED = "CHILD_REQUESTED"
    RESULT_FINALIZED = "RESULT_FINALIZED"
    CALLBACK_SCHEDULED = "CALLBACK_SCHEDULED"
    CALLBACK_DELIVERED = "CALLBACK_DELIVERED"
    CALLBACK_FAILED = "CALLBACK_FAILED"


class EventView(ContractModel):
    event_id: UUID
    run_id: UUID
    revision: Annotated[StrictInt, Field(ge=1)]
    type: EventType
    aggregate_id: UUID | None = None
    payload_hash: Sha256Hex
    payload: dict[str, Any]
    created_at: UtcDatetime
