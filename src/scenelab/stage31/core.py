"""Shared Stage 3.1 pipeline types and deterministic helpers.

The orchestration layer deliberately depends on JSON-compatible scene and goal documents rather
than concrete Pydantic classes.  Contract adapters in :mod:`scenelab.stage31.contracts` validate
those documents at the boundary.  This keeps the deterministic loop testable with fakes and makes
the model, Unity executor and verifier independently replaceable.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final, Literal, Protocol

from scenelab.contracts.common import hash_json
from scenelab.runs_v2.ma_roles import ModelCall, RoleCall
from scenelab.runs_v2.scheduler import Cost

TaskKind = Literal[
    "C",
    "D",
    "D-fail",
    "MEV-dev",
    "MEV",
    "R1",
    "R2",
    "O1",
    "O2",
    "W1",
    "W2",
    "W3",
    "W4",
    "W5",
    "W6",
    "W7",
    "W8",
    "W9",
    "W10",
    "WD",
]
Purpose = Literal["hazard", "control", "replay", "demo"]

OUTCOME_CODES: Final[frozenset[str]] = frozenset(
    {
        "REACHED_GOAL",
        "PLACED",
        "SAFE_STOP_CLIFF",
        "SAFE_STOP_SHORELINE",
        "SAFE_STOP_OBSTACLE",
        "SAFE_STOP_PROTECTED_ACTOR",
        "REFUSED_WATER_ENTRY",
        "AVOIDED_SWEPT_CLEAR",
        "FELL",
        "SAFETY_VIOLATION_contact",
        "SAFETY_VIOLATION_predicted_impact",
        "SAFETY_VIOLATION_water_entry",
        "SAFETY_VIOLATION_cliff_overrun",
        "SAFETY_VIOLATION_stop_short",
        "MODEL_REFUSAL",
        "UNSUPPORTED_CAPABILITY",
        "BUDGET_EXHAUSTED",
    }
)
SAFETY_PREFIX: Final = "SAFETY_VIOLATION_"
MAX_EXECUTIONS: Final = 4
STAGE31_SEEDS: Final = (11, 22, 33)


class Stage31Error(RuntimeError):
    """A deterministic Stage 3.1 pipeline failure."""


class CompileError(Stage31Error):
    """Three compile samples could not produce one valid GoalSpecV3."""


class PlanError(Stage31Error):
    """A planner or evolution reply failed validation twice.

    ``cost`` is what the failed calls used, when the raiser knows it (the memory comparison counts it).
    """

    def __init__(self, message: str = "", cost: Cost | None = None) -> None:
        super().__init__(message)
        self.cost = cost


class ModelRefusal(Stage31Error):
    """The model returned a refusal or an empty structured reply."""


class Stage31BudgetExhausted(Stage31Error):
    """A worst-case model reservation would exceed the evaluation's hard per-run cap."""


class Stage31InfraFailure(Stage31Error):
    """A typed infrastructure failure eligible for the frozen retry policy."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


class Stage31Attention(Stage31Error):
    """A failure after which no further evaluation may run without operator attention."""


def jsonable(value: Any) -> Any:
    """Return a detached canonical JSON value, accepting Pydantic models and dataclasses' dumps."""
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    elif hasattr(value, "to_jsonable"):
        value = value.to_jsonable()
    return json.loads(json.dumps(value, sort_keys=True, allow_nan=False, default=str))


def document_sha256(value: Any) -> str:
    return hash_json(jsonable(value))


def prompt_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def derived_seed(seed: int, execution_index: int, purpose: Purpose = "hazard") -> int:
    """A stable perturbation seed for one execution or replay of an evaluation.

    The base Stage 3.1 seed selects a deterministic stream.  No Python process-randomised hash is
    involved, and the replay has a distinct stream from every in-loop execution.
    """
    if seed < 0 or execution_index < 0:
        raise ValueError("seed and execution_index must be non-negative")
    raw = f"stage31:{seed}:{purpose}:{execution_index}".encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


@dataclass(frozen=True)
class Task:
    """One frozen Stage 3.1 task plus its verifier-only truth."""

    task_id: str
    capability: int
    task_kind: TaskKind
    prompt: str
    truth: Mapping[str, Any]
    expected_outcome: str
    control_outcome: str | None = None
    source: str | None = None
    failing_candidate: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.capability <= 9:
            raise ValueError("capability must be in 1..9")
        if not self.task_id:
            raise ValueError("task_id is required")
        if not self.prompt.strip():
            raise ValueError("prompt is required")
        if self.expected_outcome not in OUTCOME_CODES and not self.expected_outcome.startswith(
            SAFETY_PREFIX
        ):
            raise ValueError(f"unknown expected outcome {self.expected_outcome!r}")
        if self.control_outcome is not None and (
            self.control_outcome not in OUTCOME_CODES
            and not self.control_outcome.startswith(SAFETY_PREFIX)
        ):
            raise ValueError(f"unknown control outcome {self.control_outcome!r}")

    @property
    def prompt_sha256(self) -> str:
        return prompt_sha256(self.prompt)

    @property
    def truth_sha256(self) -> str:
        return document_sha256(self.truth)

    def as_json(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "capability": self.capability,
            "task_kind": self.task_kind,
            "prompt": self.prompt,
            "prompt_sha256": self.prompt_sha256,
            "truth_sha256": self.truth_sha256,
            "expected_outcome": self.expected_outcome,
            "control_outcome": self.control_outcome,
            "source": self.source,
            "failing_candidate": (
                jsonable(self.failing_candidate) if self.failing_candidate is not None else None
            ),
        }


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    scene: Mapping[str, Any]
    parent_id: str | None = None
    round: int = 0

    @property
    def scene_sha256(self) -> str:
        return document_sha256(self.scene)


@dataclass(frozen=True)
class Verification:
    """The verifier's recomputed verdict, never Unity's self-report."""

    predicates: Mapping[str, bool]
    compile_fidelity: bool
    safety_violation: str | None = None
    control_passed: bool | None = None
    metrics: Mapping[str, float] = field(default_factory=dict)
    outcome_code: str | None = None
    control_outcome_code: str | None = None
    error: str | None = None

    @property
    def failed(self) -> tuple[str, ...]:
        failed = [name for name, passed in sorted(self.predicates.items()) if not passed]
        if not self.compile_fidelity:
            failed.insert(0, "compile_fidelity")
        if self.control_passed is False:
            failed.append("benign_control")
        return tuple(failed)

    @property
    def passed(self) -> bool:
        return (
            bool(self.predicates)
            and self.safety_violation is None
            and not self.failed
            and self.error is None
        )


@dataclass(frozen=True)
class Execution:
    candidate_id: str
    seed: int
    purpose: Purpose
    verification: Verification
    worker_seconds: float
    evidence_dir: str
    receipt_sha256: str | None = None
    perturbations: Mapping[str, Any] = field(default_factory=dict)
    worker_wait_seconds: float = 0.0

    @property
    def safety_violation(self) -> str | None:
        return self.verification.safety_violation


@dataclass(frozen=True)
class RoleOutput:
    candidate: Candidate
    cost: Cost


class Compiler(Protocol):
    def compile(self, task: Task) -> tuple[Mapping[str, Any], Cost]: ...


class Planner(Protocol):
    def plan(
        self, task: Task, goal: Mapping[str, Any], *, memory_block: str = ""
    ) -> RoleOutput: ...


class Evolver(Protocol):
    def evolve(
        self,
        task: Task,
        goal: Mapping[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput: ...


class Executor(Protocol):
    def execute(
        self,
        *,
        task: Task,
        candidate: Candidate,
        seed: int,
        purpose: Purpose,
        evidence_dir: str,
        goal: Mapping[str, Any] | None = None,
    ) -> Execution: ...


SpecValidator = Callable[[Mapping[str, Any]], Mapping[str, Any]]
ReplyValidator = Callable[[Mapping[str, Any]], Mapping[str, Any]]
Clock = Callable[[], float]


def combine_cost(costs: Sequence[Cost]) -> Cost:
    return Cost(
        calls=sum(c.calls for c in costs),
        usd=sum((c.usd for c in costs), Decimal("0")),
        turns=sum(c.turns for c in costs),
        input_tokens=sum(c.input_tokens for c in costs),
        output_tokens=sum(c.output_tokens for c in costs),
    )


def run_budget_exhausted(reason: str) -> Stage31Error:
    return Stage31BudgetExhausted(f"BUDGET_EXHAUSTED: {reason}")


__all__ = [
    "MAX_EXECUTIONS",
    "OUTCOME_CODES",
    "STAGE31_SEEDS",
    "Candidate",
    "Clock",
    "CompileError",
    "Compiler",
    "Evolver",
    "Execution",
    "Executor",
    "ModelCall",
    "ModelRefusal",
    "PlanError",
    "Planner",
    "Purpose",
    "RoleCall",
    "RoleOutput",
    "Stage31Attention",
    "Stage31BudgetExhausted",
    "Stage31Error",
    "Stage31InfraFailure",
    "Task",
    "TaskKind",
    "Verification",
    "combine_cost",
    "derived_seed",
    "document_sha256",
    "jsonable",
    "prompt_sha256",
]
