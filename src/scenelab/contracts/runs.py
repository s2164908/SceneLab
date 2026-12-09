"""Run/candidate/job contracts, state vocabularies and the API views (plan §2.1, §3)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SchemaVersion,
    Seed,
    Sha256Hex,
    ShortId,
    StrictBool,
    StrictInt,
    UtcDatetime,
)
from scenelab.contracts.episode import EpisodeInputs
from scenelab.contracts.evidence import (
    JOB_TIMEOUT_S,
    UPLOAD_LIMIT_BYTES,
    ArtifactKind,
    ArtifactRef,
    JobKind,
    JobStatus,
)
from scenelab.contracts.scene import SceneSpec

Condition = Literal["A", "B", "C", "D", "E", "F"]
CONDITIONS: Final[tuple[str, ...]] = ("A", "B", "C", "D", "E", "F")


# --- callers ----------------------------------------------------------------------------------
class CallerRole(StrEnum):
    N8N = "n8n"
    OPERATOR = "operator"
    WORKER = "worker"
    SCHEDULER = "scheduler"


class Caller(ContractModel):
    caller_id: ShortId
    role: CallerRole


# --- budgets -----------------------------------------------------------------------------------
class BudgetLimits(ContractModel):
    """Per-run caps.  Callers may lower limits; raising them needs operator policy."""

    candidate_cap: Annotated[StrictInt, Field(ge=1, le=64)] = 12
    debug_descendants_per_root: Annotated[StrictInt, Field(ge=0, le=16)] = 2
    exploration_rounds: Annotated[StrictInt, Field(ge=0, le=16)] = 3
    wall_time_s: Annotated[StrictInt, Field(ge=60, le=86_400)] = 3600
    inference_usd: Annotated[FiniteFloat, Field(gt=0, le=1000)] = 10.00
    unity_worker_s: Annotated[StrictInt, Field(ge=0, le=86_400)] = 2700
    model_concurrency: Annotated[StrictInt, Field(ge=1, le=8)] = 2

    def exceeded_by(self, ceiling: BudgetLimits) -> list[str]:
        """Names of the caps in ``self`` that are above ``ceiling`` (empty when all are lowered)."""
        return [
            name for name in type(self).model_fields if getattr(self, name) > getattr(ceiling, name)
        ]


class RunRequest(ContractModel):
    prompt: Annotated[str, StringConstraints(min_length=1, max_length=8000)]
    benchmark_fixture: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,64}$")] | None = None
    condition: Condition
    seed: Seed
    budget: BudgetLimits = Field(default_factory=BudgetLimits)
    # A reference to a callback registered with the operator; never an arbitrary URL.
    callback_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_\-]{1,64}$")] | None = None


# --- state vocabularies -------------------------------------------------------------------------
class RunStatus(StrEnum):
    CREATED = "CREATED"
    PLANNING = "PLANNING"
    EXPLORING = "EXPLORING"
    REPLAYING = "REPLAYING"
    ACCEPTED = "ACCEPTED"
    FAILED = "FAILED"
    STOPPED_BUDGET = "STOPPED_BUDGET"
    CANCELLED = "CANCELLED"
    NEEDS_OPERATOR = "NEEDS_OPERATOR"


TERMINAL_RUN_STATUSES: Final[frozenset[RunStatus]] = frozenset(
    {
        RunStatus.ACCEPTED,
        RunStatus.FAILED,
        RunStatus.STOPPED_BUDGET,
        RunStatus.CANCELLED,
        RunStatus.NEEDS_OPERATOR,
    }
)
_ABORTS = frozenset(
    {RunStatus.FAILED, RunStatus.STOPPED_BUDGET, RunStatus.CANCELLED, RunStatus.NEEDS_OPERATOR}
)
RUN_TRANSITIONS: Final[dict[RunStatus, frozenset[RunStatus]]] = {
    RunStatus.CREATED: frozenset({RunStatus.PLANNING}) | _ABORTS,
    RunStatus.PLANNING: frozenset({RunStatus.EXPLORING}) | _ABORTS,
    RunStatus.EXPLORING: frozenset({RunStatus.REPLAYING}) | _ABORTS,
    RunStatus.REPLAYING: frozenset({RunStatus.ACCEPTED}) | _ABORTS,
    **{s: frozenset() for s in TERMINAL_RUN_STATUSES},
}


class CandidateKind(StrEnum):
    INITIAL = "initial"
    DEBUG = "debug"
    REFINE = "refine"
    EXPLORE = "explore"


class CandidateStatus(StrEnum):
    PROPOSED = "PROPOSED"
    VALIDATED = "VALIDATED"
    QUEUED = "QUEUED"
    EXECUTING = "EXECUTING"
    EVIDENCE_READY = "EVIDENCE_READY"
    CRITIQUED = "CRITIQUED"
    ELIGIBLE = "ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"
    RANKED = "RANKED"
    SELECTED = "SELECTED"
    DISCARDED = "DISCARDED"


_CS = CandidateStatus
CANDIDATE_TRANSITIONS: Final[dict[CandidateStatus, frozenset[CandidateStatus]]] = {
    _CS.PROPOSED: frozenset({_CS.VALIDATED, _CS.INELIGIBLE, _CS.DISCARDED}),
    _CS.VALIDATED: frozenset({_CS.QUEUED, _CS.INELIGIBLE, _CS.DISCARDED}),
    _CS.QUEUED: frozenset({_CS.EXECUTING, _CS.INELIGIBLE, _CS.DISCARDED}),
    _CS.EXECUTING: frozenset({_CS.EVIDENCE_READY, _CS.INELIGIBLE, _CS.DISCARDED}),
    _CS.EVIDENCE_READY: frozenset({_CS.CRITIQUED, _CS.ELIGIBLE, _CS.INELIGIBLE, _CS.DISCARDED}),
    _CS.CRITIQUED: frozenset({_CS.ELIGIBLE, _CS.INELIGIBLE, _CS.DISCARDED}),
    _CS.ELIGIBLE: frozenset({_CS.RANKED, _CS.SELECTED, _CS.DISCARDED}),
    _CS.INELIGIBLE: frozenset({_CS.DISCARDED}),
    _CS.RANKED: frozenset({_CS.SELECTED, _CS.DISCARDED}),
    _CS.SELECTED: frozenset({_CS.DISCARDED}),
    _CS.DISCARDED: frozenset(),
}

_JS = JobStatus
JOB_TRANSITIONS: Final[dict[JobStatus, frozenset[JobStatus]]] = {
    _JS.READY: frozenset({_JS.LEASED, _JS.CANCELLED}),
    _JS.LEASED: frozenset({_JS.RUNNING, _JS.SUCCEEDED, _JS.FAILED, _JS.TIMED_OUT, _JS.CANCELLED}),
    _JS.RUNNING: frozenset({_JS.SUCCEEDED, _JS.FAILED, _JS.TIMED_OUT, _JS.CANCELLED}),
    _JS.SUCCEEDED: frozenset(),
    _JS.FAILED: frozenset(),
    _JS.TIMED_OUT: frozenset(),
    _JS.CANCELLED: frozenset(),
}


class InvocationStatus(StrEnum):
    RESERVED = "RESERVED"
    SENT = "SENT"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    INDETERMINATE = "INDETERMINATE"


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    READY = "READY"
    LEASED = "LEASED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


# --- permits and tasks (plan T06 interfaces) ------------------------------------------------------
class CandidatePermit(ContractModel):
    schema_version: SchemaVersion = "1.0"
    permit_id: UUID
    run_id: UUID
    parent_id: UUID | None = None
    kind: CandidateKind
    creation_key: ShortId
    remaining: Annotated[StrictInt, Field(ge=0)]


class InvocationPermit(ContractModel):
    schema_version: SchemaVersion = "1.0"
    permit_id: UUID
    run_id: UUID
    proposed_usd: Annotated[FiniteFloat, Field(ge=0)]
    spent_usd: Annotated[FiniteFloat, Field(ge=0)]
    reserved_usd: Annotated[FiniteFloat, Field(ge=0)]
    remaining_usd: FiniteFloat


class ExecutionPermit(ContractModel):
    schema_version: SchemaVersion = "1.0"
    permit_id: UUID
    run_id: UUID
    purpose: ShortId
    worker_seconds: Annotated[StrictInt, Field(ge=0)]
    remaining_worker_seconds: Annotated[StrictInt, Field(ge=0)]


class TaskView(ContractModel):
    schema_version: SchemaVersion = "1.0"
    task_id: UUID
    run_id: UUID
    candidate_id: UUID | None = None
    role: ShortId
    kind: ShortId
    status: TaskStatus
    dependencies: list[UUID] = Field(default_factory=list, max_length=32)
    attempt: Annotated[StrictInt, Field(ge=1)] = 1
    fencing_token: Annotated[StrictInt, Field(ge=0)] = 0
    owner_id: str | None = None
    lease_expires_at: UtcDatetime | None = None
    output_ref: str | None = None
    error_code: str | None = None


# --- usage and views -----------------------------------------------------------------------------
class CapUsage(ContractModel):
    cap: FiniteFloat
    reserved: Annotated[FiniteFloat, Field(ge=0)] = 0.0
    spent: Annotated[FiniteFloat, Field(ge=0)] = 0.0

    @property
    def remaining(self) -> float:
        return self.cap - self.reserved - self.spent


class BudgetUsage(ContractModel):
    candidates: CapUsage
    inference_usd: CapUsage
    unity_worker_s: CapUsage
    wall_time_s: CapUsage
    exploration_rounds: CapUsage
    binding_cap: str | None = None


class ReplaySummary(ContractModel):
    status: Literal["not_started", "reserved", "running", "passed", "failed"] = "not_started"
    seeds: list[Seed] = Field(default_factory=list, max_length=8)
    jobs_total: Annotated[StrictInt, Field(ge=0)] = 0
    jobs_succeeded: Annotated[StrictInt, Field(ge=0)] = 0
    jobs_failed: Annotated[StrictInt, Field(ge=0)] = 0
    all_h_passed: StrictBool | None = None
    all_v_passed: StrictBool | None = None


class RunView(ContractModel):
    run_id: UUID
    status: RunStatus
    revision: Annotated[StrictInt, Field(ge=0)]
    created_at: UtcDatetime
    deadline_at: UtcDatetime
    budget_usage: BudgetUsage
    candidate_count: Annotated[StrictInt, Field(ge=0)]
    active_job_count: Annotated[StrictInt, Field(ge=0)]
    winner_id: UUID | None = None
    replay_summary: ReplaySummary = Field(default_factory=ReplaySummary)
    terminal_reason: str | None = None
    manifest_links: list[str] = Field(default_factory=list, max_length=64)
    condition: Condition | None = None
    cancel_requested: StrictBool = False


class CandidateView(ContractModel):
    candidate_id: UUID
    run_id: UUID
    parent_id: UUID | None = None
    root_id: UUID
    kind: CandidateKind
    round: Annotated[StrictInt, Field(ge=0)]
    status: CandidateStatus
    spec_sha256: Sha256Hex
    hard_gate_status: Literal["unknown", "pass", "fail"] = "unknown"
    rank_score: FiniteFloat | None = None
    created_at: UtcDatetime


# --- worker-facing job contracts -----------------------------------------------------------------
class JobSnapshot(ContractModel):
    """Everything a worker needs to execute one attempt; the snapshot hash is immutable."""

    candidate_id: UUID
    kind: JobKind
    seed: Seed
    spec: SceneSpec
    spec_sha256: Sha256Hex
    extension_source: str | None = None
    extension_sha256: Sha256Hex | None = None
    episode_inputs: EpisodeInputs
    capture_profile: Literal["nine_frame_v1"] = "nine_frame_v1"
    timeout_s: Annotated[StrictInt, Field(ge=1, le=JOB_TIMEOUT_S)] = JOB_TIMEOUT_S

    @model_validator(mode="after")
    def _hash_matches(self) -> JobSnapshot:
        if self.spec.sha256() != self.spec_sha256:
            raise ValueError("spec_sha256 does not match the snapshot spec")
        return self


class UploadPolicy(ContractModel):
    max_total_bytes: Annotated[StrictInt, Field(gt=0, le=UPLOAD_LIMIT_BYTES)] = UPLOAD_LIMIT_BYTES
    max_files: Annotated[StrictInt, Field(gt=0, le=500)] = 200
    allowed_kinds: list[ArtifactKind] = Field(default_factory=lambda: list(ArtifactKind))
    permit_ttl_s: Annotated[StrictInt, Field(gt=0, le=3600)] = 300


class JobLease(ContractModel):
    job_id: UUID
    attempt: Annotated[StrictInt, Field(ge=1)]
    fencing_token: Annotated[StrictInt, Field(ge=1)]
    lease_expires_at: UtcDatetime
    workspace_id: ShortId
    snapshot: JobSnapshot
    upload_policy: UploadPolicy = Field(default_factory=UploadPolicy)


class JobView(ContractModel):
    job_id: UUID
    run_id: UUID
    candidate_id: UUID
    kind: JobKind
    seed: Seed
    attempt: Annotated[StrictInt, Field(ge=1)]
    status: JobStatus
    fencing_token: Annotated[StrictInt, Field(ge=0)] = 0
    lease_expires_at: UtcDatetime | None = None
    manifest_id: UUID | None = None
    manifest_sha256: Sha256Hex | None = None
    error_code: str | None = None


class UploadRequest(ContractModel):
    kind: ArtifactKind
    logical_name: Annotated[
        str,
        StringConstraints(
            pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*(/[A-Za-z0-9_][A-Za-z0-9_.\-]*){0,7}$",
            max_length=200,
        ),
    ]
    size_bytes: Annotated[StrictInt, Field(ge=0, le=UPLOAD_LIMIT_BYTES)]
    content_sha256: Sha256Hex
    mime_type: Annotated[str, StringConstraints(min_length=3, max_length=100)]


class UploadPermit(ContractModel):
    artifact_id: UUID
    logical_name: str
    storage_key: str
    upload_url: str | None = None
    method: Literal["PUT"] = "PUT"
    headers: dict[str, str] = Field(default_factory=dict, max_length=16)
    max_bytes: Annotated[StrictInt, Field(ge=0, le=UPLOAD_LIMIT_BYTES)]
    expires_at: UtcDatetime


class RunResult(ContractModel):
    """``accepted=true`` only for ACCEPTED; diagnostics can never masquerade as an accepted bundle."""

    schema_version: SchemaVersion = "1.0"
    run_id: UUID
    status: RunStatus
    accepted: StrictBool
    selected_candidate_id: UUID | None = None
    best_effort_candidate_id: UUID | None = None
    accepted_manifest_sha256: Sha256Hex | None = None
    diagnostic_artifact_refs: list[ArtifactRef] = Field(default_factory=list, max_length=500)
    budget_usage: BudgetUsage
    terminal_reason: str | None = None
    limitations: list[Annotated[str, StringConstraints(max_length=500)]] = Field(
        default_factory=list, max_length=32
    )

    @model_validator(mode="after")
    def _accepted_rules(self) -> RunResult:
        if self.accepted != (self.status == RunStatus.ACCEPTED):
            raise ValueError("accepted must be true exactly when status is ACCEPTED")
        if self.accepted and not (self.selected_candidate_id and self.accepted_manifest_sha256):
            raise ValueError(
                "an accepted result needs selected_candidate_id and accepted_manifest_sha256"
            )
        if not self.accepted and self.accepted_manifest_sha256 is not None:
            raise ValueError("a non-accepted result must not carry accepted_manifest_sha256")
        return self
