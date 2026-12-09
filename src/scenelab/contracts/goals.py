"""Goal contracts and the single table of global hard gates (plan §2.1, "Hard gates")."""

from __future__ import annotations

import re
import uuid
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Final, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SchemaVersion,
    ShortId,
    loads_strict,
    sha256_hex,
)
from scenelab.contracts.errors import ErrorCode, FieldError, SceneLabError, SpecInvalidError
from scenelab.contracts.scene import CAMERA_IDS, CameraId
from scenelab.paths import repo_root


class HardGateMetric(StrEnum):
    """Allowed constraint metrics: the global hard gates, never executable expressions."""

    COMPILE_OK = "compile_ok"
    MISSING_SCRIPT_COUNT = "missing_script_count"
    REQUIRED_OBJECTS_PRESENT = "required_objects_present"
    EDITMODE_TESTS_PASSED = "editmode_tests_passed"
    PLAYMODE_TESTS_PASSED = "playmode_tests_passed"
    PIPE_LENGTH_M = "pipe_length_m"
    ROBOT_MAX_Z_M = "robot_max_z_m"
    GOAL_REACHED_TIME_S = "goal_reached_time_s"
    WALL_CONTACT_COUNT = "wall_contact_count"
    MAX_WALL_PENETRATION_M = "max_wall_penetration_m"
    MIN_ENVELOPE_CLEARANCE_M = "min_envelope_clearance_m"
    UNHANDLED_EXCEPTION_COUNT = "unhandled_exception_count"
    FIXED_TIMESTEP_S = "fixed_timestep_s"
    EVIDENCE_COMPLETE = "evidence_complete"


Operator = Literal["eq", "gte", "lte", "approx"]


class GateSpec(ContractModel):
    metric: HardGateMetric
    operator: Operator
    target: float
    tolerance: float
    unit: str


# Engineering acceptance thresholds from plan "Global Constraints" (not results from the papers).
HARD_GATES: Final[dict[HardGateMetric, GateSpec]] = {
    g.metric: g
    for g in (
        GateSpec(
            metric=HardGateMetric.COMPILE_OK, operator="eq", target=1, tolerance=0, unit="bool"
        ),
        GateSpec(
            metric=HardGateMetric.MISSING_SCRIPT_COUNT,
            operator="eq",
            target=0,
            tolerance=0,
            unit="count",
        ),
        GateSpec(
            metric=HardGateMetric.REQUIRED_OBJECTS_PRESENT,
            operator="eq",
            target=1,
            tolerance=0,
            unit="bool",
        ),
        GateSpec(
            metric=HardGateMetric.EDITMODE_TESTS_PASSED,
            operator="eq",
            target=1,
            tolerance=0,
            unit="bool",
        ),
        GateSpec(
            metric=HardGateMetric.PLAYMODE_TESTS_PASSED,
            operator="eq",
            target=1,
            tolerance=0,
            unit="bool",
        ),
        GateSpec(
            metric=HardGateMetric.PIPE_LENGTH_M,
            operator="approx",
            target=20.0,
            tolerance=0.05,
            unit="m",
        ),
        GateSpec(
            metric=HardGateMetric.ROBOT_MAX_Z_M, operator="gte", target=20.5, tolerance=0, unit="m"
        ),
        GateSpec(
            metric=HardGateMetric.GOAL_REACHED_TIME_S,
            operator="lte",
            target=30.0,
            tolerance=0,
            unit="s",
        ),
        GateSpec(
            metric=HardGateMetric.WALL_CONTACT_COUNT,
            operator="eq",
            target=0,
            tolerance=0,
            unit="count",
        ),
        GateSpec(
            metric=HardGateMetric.MAX_WALL_PENETRATION_M,
            operator="lte",
            target=0.01,
            tolerance=0,
            unit="m",
        ),
        GateSpec(
            metric=HardGateMetric.MIN_ENVELOPE_CLEARANCE_M,
            operator="gte",
            target=0.05,
            tolerance=0,
            unit="m",
        ),
        GateSpec(
            metric=HardGateMetric.UNHANDLED_EXCEPTION_COUNT,
            operator="eq",
            target=0,
            tolerance=0,
            unit="count",
        ),
        GateSpec(
            metric=HardGateMetric.FIXED_TIMESTEP_S,
            operator="approx",
            target=0.02,
            # Unity stores Time.fixedDeltaTime as a float32, so a real measurement round-trips as
            # 0.019999992102384567; a 1e-9 tolerance made the gate impossible to pass. 1e-6 s is
            # still far below any physics-relevant difference (T04/H2a, 2026-10-05).
            tolerance=1e-6,
            unit="s",
        ),
        GateSpec(
            metric=HardGateMetric.EVIDENCE_COMPLETE,
            operator="eq",
            target=1,
            tolerance=0,
            unit="bool",
        ),
    )
}


def gate_satisfied(spec: GateSpec, observed: float | None) -> bool:
    """Evaluate one gate; a missing or non-finite observation never passes."""
    if observed is None or observed != observed or observed in (float("inf"), float("-inf")):
        return False
    if spec.operator == "eq":
        return observed == spec.target
    if spec.operator == "gte":
        return observed >= spec.target
    if spec.operator == "lte":
        return observed <= spec.target
    return abs(observed - spec.target) <= spec.tolerance + 1e-12


class SoftMetric(StrEnum):
    """Dimensions of the fixed rank score Q (plan T13)."""

    PROMPT_ADHERENCE = "prompt_adherence"
    LIGHTING_CONTRAST = "lighting_contrast"
    EXPECTED_VIEW_ROBOT_VISIBILITY = "expected_view_robot_visibility"
    COMPOSITION = "composition"
    MATERIAL_PLAUSIBILITY = "material_plausibility"


# Q weights are fixed by policy; weights supplied by an agent are never trusted.
RANK_WEIGHTS: Final[dict[SoftMetric, float]] = {
    SoftMetric.PROMPT_ADHERENCE: 0.35,
    SoftMetric.LIGHTING_CONTRAST: 0.25,
    SoftMetric.EXPECTED_VIEW_ROBOT_VISIBILITY: 0.20,
    SoftMetric.COMPOSITION: 0.10,
    SoftMetric.MATERIAL_PLAUSIBILITY: 0.10,
}


class SourceSpan(ContractModel):
    """Half-open ``[start, end)`` character offsets into the original prompt."""

    start: Annotated[int, Field(strict=True, ge=0, le=100_000)]
    end: Annotated[int, Field(strict=True, ge=0, le=100_000)]

    @model_validator(mode="after")
    def _ordered(self) -> SourceSpan:
        if self.end < self.start:
            raise ValueError("source span end precedes start")
        return self


class Constraint(ContractModel):
    constraint_id: ShortId
    metric: HardGateMetric
    operator: Operator
    target: FiniteFloat
    tolerance: Annotated[FiniteFloat, Field(ge=0)]
    unit: Annotated[str, StringConstraints(min_length=1, max_length=16)]
    source_span: SourceSpan

    @model_validator(mode="after")
    def _matches_global_gate(self) -> Constraint:
        gate = HARD_GATES[self.metric]
        if (self.operator, self.target, self.tolerance, self.unit) != (
            gate.operator,
            gate.target,
            gate.tolerance,
            gate.unit,
        ):
            raise ValueError(
                f"constraint on {self.metric.value} must equal the global hard gate "
                f"({gate.operator} {gate.target} ±{gate.tolerance} {gate.unit})"
            )
        return self


class Preference(ContractModel):
    preference_id: ShortId
    description: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    metric: SoftMetric
    target: Annotated[FiniteFloat, Field(ge=0, le=1)]
    weight: Annotated[FiniteFloat, Field(ge=0, le=1)]
    source_span: SourceSpan


class Question(ContractModel):
    question_id: ShortId
    text: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    kind: Literal["clarification", "deferred_scope", "assumption"] = "clarification"
    source_span: SourceSpan | None = None


REQUIRED_VIEWS: Final[tuple[str, ...]] = CAMERA_IDS


class GoalSpec(ContractModel):
    goal_id: uuid.UUID
    schema_version: SchemaVersion = "1.0"
    prompt_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    hard_constraints: Annotated[list[Constraint], Field(min_length=1, max_length=32)]
    soft_preferences: Annotated[list[Preference], Field(max_length=16)] = Field(
        default_factory=list
    )
    uncertainties: Annotated[list[Question], Field(max_length=32)] = Field(default_factory=list)
    test_profile: Literal["pipe_v1"] = "pipe_v1"
    required_views: list[CameraId] = Field(
        default_factory=lambda: list(REQUIRED_VIEWS)  # type: ignore[arg-type]
    )
    approval_policy_id: ShortId

    @field_validator("required_views")
    @classmethod
    def _three_views(cls, v: list[str]) -> list[str]:
        if list(v) != list(REQUIRED_VIEWS):
            raise ValueError(f"required_views must be exactly {list(REQUIRED_VIEWS)}")
        return v

    @model_validator(mode="after")
    def _unique_ids(self) -> GoalSpec:
        for label, ids in (
            ("constraint_id", [c.constraint_id for c in self.hard_constraints]),
            ("preference_id", [p.preference_id for p in self.soft_preferences]),
            ("question_id", [q.question_id for q in self.uncertainties]),
        ):
            if len(set(ids)) != len(ids):
                raise ValueError(f"duplicate {label}")
        return self

    def constraint(self, metric: HardGateMetric) -> Constraint | None:
        return next((c for c in self.hard_constraints if c.metric == metric), None)


# --- deterministic fixture mapper --------------------------------------------------------------
_GOAL_NAMESPACE = uuid.UUID("5ce9e1ab-0000-4000-8000-00000000a001")


def goal_fixture_path(fixture_id: str) -> Path:
    return repo_root() / "fixtures" / "goals" / f"{fixture_id}.json"


def load_goal_fixture(fixture_id: str) -> dict[str, Any]:
    if not fixture_id.replace("_", "").isalnum():
        raise SceneLabError(
            f"unsafe fixture id {fixture_id!r}",
            code=ErrorCode.POLICY_DENIED,
            field="benchmark_fixture",
        )
    path = goal_fixture_path(fixture_id)
    if not path.is_file():
        raise SpecInvalidError(
            [
                FieldError(
                    field="benchmark_fixture",
                    pointer="/benchmark_fixture",
                    code="unknown_fixture",
                    message=f"no goal fixture named {fixture_id!r}",
                    observed=fixture_id,
                )
            ],
            what="goal request",
        )
    data = loads_strict(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SceneLabError(
            f"goal fixture {fixture_id!r} is not an object", code=ErrorCode.INTERNAL_ERROR
        )
    return data


def _span_for(prompt: str, phrase: str | None) -> tuple[SourceSpan, bool]:
    """Locate ``phrase`` in the prompt; fall back to the whole prompt and report it."""
    if phrase:
        at = prompt.find(phrase)
        if at >= 0:
            return SourceSpan(start=at, end=at + len(phrase)), True
    return SourceSpan(start=0, end=len(prompt)), False


def compile_goal_contract(prompt: str, fixture_id: str | None) -> GoalSpec:
    """Deterministic fixture mapper (the model-backed GoalCompiler lands in T07).

    Operators/targets/tolerances always come from :data:`HARD_GATES`; the fixture only supplies
    which constraints apply and the prompt phrases they were derived from.  A phrase that is not
    present in the supplied prompt falls back to a whole-prompt span and is recorded as an
    ``assumption`` uncertainty rather than silently pretending the prompt asked for it.
    """
    if not isinstance(prompt, str) or not (1 <= len(prompt) <= 8000):
        raise SpecInvalidError(
            [
                FieldError(
                    field="prompt",
                    pointer="/prompt",
                    code="length",
                    message="prompt must be 1..8000 characters",
                    observed=len(prompt) if isinstance(prompt, str) else None,
                    limit=8000,
                )
            ],
            what="goal request",
        )
    if fixture_id is None:
        raise SceneLabError(
            "no deterministic goal mapping without a benchmark_fixture; use the GoalCompiler agent",
            code=ErrorCode.POLICY_DENIED,
            field="benchmark_fixture",
        )
    fixture = load_goal_fixture(fixture_id)
    prompt_sha = sha256_hex(prompt)
    uncertainties: list[Question] = []

    constraints: list[Constraint] = []
    unstated: list[str] = []
    for item in fixture["hard_constraints"]:
        metric = HardGateMetric(item["metric"])
        gate = HARD_GATES[metric]
        span, found = _span_for(prompt, item.get("phrase"))
        if not found and item.get("phrase"):
            unstated.append(metric.value)
        constraints.append(
            Constraint(
                constraint_id=item["constraint_id"],
                metric=metric,
                operator=gate.operator,
                target=gate.target,
                tolerance=gate.tolerance,
                unit=gate.unit,
                source_span=span,
            )
        )
    if unstated:
        uncertainties.append(
            Question(
                question_id="q_assumed_hard_gates",
                text="The prompt does not explicitly state: "
                + ", ".join(unstated)
                + ". The global hard gates are applied as assumptions.",
                kind="assumption",
            )
        )
    preferences = []
    for item in fixture.get("soft_preferences", []):
        span, found = _span_for(prompt, item.get("phrase"))
        preferences.append(
            Preference(
                preference_id=item["preference_id"],
                description=item["description"],
                metric=SoftMetric(item["metric"]),
                target=item["target"],
                weight=RANK_WEIGHTS[SoftMetric(item["metric"])],
                source_span=span,
            )
        )
    for item in fixture.get("deferred_scope", []):
        match = re.search(item["pattern"], prompt, flags=re.IGNORECASE)
        if match:
            uncertainties.append(
                Question(
                    question_id=item["question_id"],
                    text=item["text"],
                    kind="deferred_scope",
                    source_span=SourceSpan(start=match.start(), end=match.end()),
                )
            )
    return GoalSpec(
        goal_id=uuid.uuid5(_GOAL_NAMESPACE, f"{fixture_id}:{prompt_sha}"),
        prompt_sha256=prompt_sha,
        hard_constraints=constraints,
        soft_preferences=preferences,
        uncertainties=uncertainties,
        test_profile=fixture.get("test_profile", "pipe_v1"),
        required_views=list(REQUIRED_VIEWS),
        approval_policy_id=fixture["approval_policy_id"],
    )


def fixture_prompt(fixture_id: str) -> str:
    return str(load_goal_fixture(fixture_id)["prompt"])


__all__ = [
    "HARD_GATES",
    "RANK_WEIGHTS",
    "REQUIRED_VIEWS",
    "Constraint",
    "GateSpec",
    "GoalSpec",
    "HardGateMetric",
    "Preference",
    "Question",
    "SoftMetric",
    "SourceSpan",
    "compile_goal_contract",
    "fixture_prompt",
    "gate_satisfied",
]
