"""Narrow ports that later tasks implement and early tasks fake (plan "Dependency and preparation rule").

Each protocol mirrors the signature declared in the owning task's *Interfaces* block so a test fake
(``tests/fakes``) and the production implementation are interchangeable.  ``ModelPort`` lives in
``contracts/agents.py`` as the plan requires.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated, Literal, Protocol, runtime_checkable
from uuid import UUID

from pydantic import Field

from scenelab.contracts.agents import Critique, InvocationContext, RankingDecision
from scenelab.contracts.common import ContractModel, Sha256Hex, StrictInt
from scenelab.contracts.evidence import ErrorEvidence, EvidenceManifest
from scenelab.contracts.goals import GoalSpec
from scenelab.contracts.runs import JobLease, JobView, RunResult


@dataclass(frozen=True)
class ExecutionResult:
    """What a Unity worker (real or simulated) hands back for one leased attempt."""

    manifest: EvidenceManifest | None
    error: ErrorEvidence | None
    artifacts: dict[UUID, bytes] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (self.manifest is None) == (self.error is None):
            raise ValueError(
                "an execution result carries exactly one of manifest or error evidence"
            )


@runtime_checkable
class UnityRunnerPort(Protocol):
    def run(self, lease: JobLease) -> ExecutionResult: ...


@runtime_checkable
class JobRepositoryPort(Protocol):
    """T05: transactional lease fencing and verified commit."""

    def claim_job(self, job_id: UUID, worker_id: str, claim_id: str) -> JobLease: ...

    def heartbeat_job(self, job_id: UUID, attempt: int, fencing_token: int) -> JobLease: ...

    def commit_result(
        self, job_id: UUID, attempt: int, fencing_token: int, manifest: EvidenceManifest
    ) -> JobView: ...


@dataclass(frozen=True)
class EligibleCandidate:
    """A candidate whose independently recomputed hard gates passed (the only rankable kind)."""

    candidate_id: UUID
    manifest_sha256: str
    hard_gate_report_id: UUID
    numeric_score: float
    critiques: tuple[Critique, ...] = ()


@runtime_checkable
class CriticPort(Protocol):
    def inspect(
        self, goal: GoalSpec, evidence: EvidenceManifest, context: InvocationContext
    ) -> Critique: ...


@runtime_checkable
class RankingPort(Protocol):
    def rank_round(
        self, candidates: list[EligibleCandidate], round: int, context: InvocationContext
    ) -> RankingDecision: ...


class DeliveryReceipt(ContractModel):
    delivery_id: UUID
    run_id: UUID
    callback_id: Annotated[str, Field(min_length=1, max_length=64)]
    terminal_revision: Annotated[StrictInt, Field(ge=1)]
    status: Literal["delivered", "failed", "pending"]
    attempts: Annotated[StrictInt, Field(ge=0)]
    result_sha256: Sha256Hex | None = None


@runtime_checkable
class ResultPort(Protocol):
    def finalize_result(self, run_id: UUID) -> RunResult: ...

    def dispatch_terminal_callback(
        self, run_id: UUID, callback_id: str, revision: int
    ) -> DeliveryReceipt: ...
