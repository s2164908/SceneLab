"""Typed loader for ``config/policy.yaml`` (operator policy, immutable at runtime)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import Field

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    ShortId,
    StrictBool,
    StrictInt,
    canonical_json_bytes,
    sha256_hex,
)
from scenelab.contracts.runs import BudgetLimits
from scenelab.paths import config_dir

Pos = Annotated[StrictInt, Field(gt=0)]
NonNeg = Annotated[StrictInt, Field(ge=0)]


class Leases(ContractModel):
    job_lease_s: Pos
    heartbeat_s: Pos
    task_lease_s: Pos
    scheduler_lease_s: Pos
    scheduler_renew_s: Pos
    reap_interval_s: Pos
    scheduler_tick_s: Pos


class ExecutionPolicy(ContractModel):
    job_timeout_s: Pos
    termination_grace_s: NonNeg
    file_prep_timeout_s: Pos
    infra_retries: NonNeg
    upload_limit_bytes: Pos
    concurrent_unity_jobs: Pos
    replay_reserved_worker_s_each: Pos


class ExplorationPolicy(ContractModel):
    initial_candidates: dict[str, Pos]
    max_children_per_round: Pos
    min_improvement: Annotated[FiniteFloat, Field(ge=0)]
    stall_rounds: Pos
    pairwise_per_round: NonNeg
    pairwise_per_run: NonNeg
    low_confidence_reassessments_per_bundle: NonNeg


class ReplayPolicy(ContractModel):
    seeds: Annotated[list[Annotated[int, Field(ge=0)]], Field(min_length=1, max_length=8)]


class SecurityPolicy(ContractModel):
    extensions_enabled: StrictBool
    allow_simulated_evidence: StrictBool
    search_domains_file: str


class RetentionPolicy(ContractModel):
    raw_evidence_days: Pos


class CallbackPolicy(ContractModel):
    retry_delays_s: Annotated[list[Pos], Field(min_length=1, max_length=8)]


class ApprovalPolicy(ContractModel):
    description: str
    human_gate_on: list[str]


class Policy(ContractModel):
    policy_version: ShortId
    budget_defaults: BudgetLimits
    budget_ceiling: BudgetLimits
    leases: Leases
    execution: ExecutionPolicy
    exploration: ExplorationPolicy
    replay: ReplayPolicy
    security: SecurityPolicy
    retention: RetentionPolicy
    callbacks: CallbackPolicy
    approval_policies: dict[str, ApprovalPolicy]

    @property
    def policy_sha256(self) -> str:
        return sha256_hex(canonical_json_bytes(self))


def policy_path() -> Path:
    return config_dir() / "policy.yaml"


def load_policy(path: Path | None = None) -> Policy:
    raw: Any = yaml.safe_load((path or policy_path()).read_text(encoding="utf-8"))
    return Policy.model_validate(raw)
