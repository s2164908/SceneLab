"""Agent-facing contracts and the ``ModelPort`` protocol (plan §2.1, T08 signatures).

Two layers per agent: the *stored record* (e.g. :class:`Critique`, with system-controlled fields such
as ``critic_id``/``model_id``/``prompt_template_sha256``) and, where they differ, the narrower
*draft* the model is asked to emit (e.g. :class:`CritiqueDraft`).  A model is never asked for
fields only the system can know, but it does echo ``candidate_id`` and the evidence hash so a
critique that was produced against the wrong evidence can be refused.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any, Final, Literal, Protocol, runtime_checkable
from uuid import UUID

from pydantic import Field, StringConstraints, ValidationError, field_validator, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SchemaVersion,
    Sha256Hex,
    ShortId,
    StrictInt,
    UtcDatetime,
)
from scenelab.contracts.errors import (
    ModelSchemaInvalidError,
    field_errors_from_validation_error,
)
from scenelab.contracts.evidence import FRAME_IDS, EvidenceSufficiency, GateStatus
from scenelab.contracts.goals import Constraint, HardGateMetric, Preference, Question, SoftMetric
from scenelab.contracts.scene import ExtensionRef, ScenePatch, SceneSpec, validate_scene


class AgentRole(StrEnum):
    GOAL_COMPILER = "goal_compiler"
    PLANNER = "planner"
    IMPLEMENTATION = "implementation"
    FUNCTIONAL_CRITIC = "functional_critic"
    VISION_CRITIC = "vision_critic"
    SEARCH = "search"
    EVOLUTION = "evolution"
    RANKER = "ranker"
    META_REVIEW = "meta_review"


# Role-specific output limits (plan T08).  The DEC-3 live calibration on DeepSeek (2026-10-05) gave
# the goal compiler, planner, evolution and vision critic 8192, the implementation and functional
# critic 4096, meta-review 2048, and search and ranking 1024 (the pinned models_v1 lock keeps them).
# DEC-43 (2026-10-21) moved every role to Claude Haiku 5.5, whose adaptive thinking counts toward the
# cap (live calls on 2026-10-21: the goal compiler used 4.6k to 5.8k output tokens, the planner 3.4k to
# 7.5k), so every role gets 16384, as the live lock (models_v2) records.
MAX_OUTPUT_TOKENS: Final[dict[AgentRole, int]] = {role: 16384 for role in AgentRole}

# References are typed strings the system can resolve: frame:<manifest8>:<frame_id>, metric:<name>,
# artifact:<uuid>, finding:<id>, gate:<check_id>, search:<citation_id>, log:<artifact_uuid>.
EvidenceRef = Annotated[
    str,
    StringConstraints(
        pattern=r"^(frame|metric|artifact|finding|gate|search|log):[A-Za-z0-9_.:@\-]{1,150}$",
        max_length=170,
    ),
]
Text1000 = Annotated[str, StringConstraints(min_length=1, max_length=1000)]
Text2000 = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class InvocationContext(ContractModel):
    run_id: UUID
    candidate_id: UUID | None = None
    agent_role: AgentRole
    idempotency_key: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    input_hashes: dict[Annotated[str, StringConstraints(max_length=100)], Sha256Hex] = Field(
        default_factory=dict, max_length=32
    )
    policy_version: ShortId
    max_output_tokens: Annotated[StrictInt, Field(ge=1, le=16384)]
    deadline_at: UtcDatetime


# --- implementation --------------------------------------------------------------------------------
MAX_EXTENSION_LINES: Final = 200
MAX_EXTENSION_BYTES: Final = 10_000


def check_extension_source_limits(source: str) -> str:
    if len(source.encode("utf-8")) > MAX_EXTENSION_BYTES:
        raise ValueError(f"extension source exceeds {MAX_EXTENSION_BYTES} UTF-8 bytes")
    if len(source.splitlines()) > MAX_EXTENSION_LINES:
        raise ValueError(f"extension source exceeds {MAX_EXTENSION_LINES} lines")
    return source


class ImplementationPlan(ContractModel):
    """Output of the ImplementationAgent: a plan, never arbitrary file patches."""

    proposal_id: UUID
    scene_spec_sha256: Sha256Hex
    builder_version: ShortId
    extension_source: str | None = None
    extension_ref: ExtensionRef | None = None
    rationale: Text2000
    evidence_ids: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)

    @field_validator("extension_source")
    @classmethod
    def _limits(cls, v: str | None) -> str | None:
        return None if v is None else check_extension_source_limits(v)


class ImplementationDraft(ContractModel):
    rationale: Text2000
    extension_source: str | None = None
    evidence_ids: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)

    @field_validator("extension_source")
    @classmethod
    def _limits(cls, v: str | None) -> str | None:
        return None if v is None else check_extension_source_limits(v)


# --- evolution --------------------------------------------------------------------------------------
MAX_PATCHES_PER_PROPOSAL: Final = 16
_PREDICTABLE_METRICS: Final[frozenset[str]] = frozenset(
    {m.value for m in HardGateMetric} | {m.value for m in SoftMetric}
)


class MutationProposal(ContractModel):
    parent_candidate_id: UUID
    kind: Literal["debug", "refine", "explore"]
    hypothesis: Text1000
    predicted_metric: str
    before_value: FiniteFloat | None = None
    target_value: FiniteFloat | None = None
    patches: Annotated[list[ScenePatch], Field(max_length=MAX_PATCHES_PER_PROPOSAL)] = Field(
        default_factory=list
    )
    extension_artifact_id: UUID | None = None
    evidence_ids: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)
    search_result_ids: Annotated[list[ShortId], Field(max_length=3)] = Field(default_factory=list)
    reason: Text1000

    @field_validator("predicted_metric")
    @classmethod
    def _known_metric(cls, v: str) -> str:
        if v not in _PREDICTABLE_METRICS:
            raise ValueError(f"predicted_metric must be a known metric, got {v!r}")
        return v

    @model_validator(mode="after")
    def _changes_something(self) -> MutationProposal:
        if not self.patches and self.extension_artifact_id is None:
            raise ValueError("a mutation proposal must carry patches or an extension artifact")
        return self


# --- critiques ----------------------------------------------------------------------------------------
class Finding(ContractModel):
    finding_id: ShortId
    severity: Literal["blocking", "major", "minor"]
    claim: Text1000
    evidence_refs: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)
    metric: str | None = None
    observed: float | int | bool | str | None = None
    expected: float | int | bool | str | None = None
    confidence: Literal["low", "medium", "high"]


VISUAL_SCORE_KEYS: Final[frozenset[str]] = frozenset(
    {"prompt_adherence", "expected_view_robot_visibility", "composition", "material_plausibility"}
)
Ordinal5 = Annotated[StrictInt, Field(ge=1, le=5)]
Hint = Annotated[str, StringConstraints(min_length=1, max_length=500)]


def _check_scores(scores: dict[str, int]) -> dict[str, int]:
    unknown = set(scores) - VISUAL_SCORE_KEYS
    if unknown:
        raise ValueError(
            f"unknown score keys {sorted(unknown)}; allowed {sorted(VISUAL_SCORE_KEYS)}"
        )
    return scores


def demote_evidence_free_findings(findings: list[Finding]) -> tuple[list[Finding], list[str]]:
    """Evidence-free claims become uncertainty, never hard failures (plan, Finding)."""
    kept: list[Finding] = []
    uncertain: list[str] = []
    for f in findings:
        if f.severity in ("blocking", "major") and not f.evidence_refs:
            uncertain.append(f"unsupported {f.severity} claim ({f.finding_id}): {f.claim}"[:500])
        else:
            kept.append(f)
    return kept, uncertain


class Critique(ContractModel):
    schema_version: SchemaVersion = "1.0"
    critic_id: ShortId
    candidate_id: UUID
    evidence_manifest_sha256: Sha256Hex
    model_id: str | None = None
    prompt_template_sha256: Sha256Hex
    findings: Annotated[list[Finding], Field(max_length=32)] = Field(default_factory=list)
    scores: dict[str, Ordinal5] = Field(default_factory=dict)
    evidence_sufficiency: EvidenceSufficiency
    decision: GateStatus
    uncertainties: Annotated[list[Hint], Field(max_length=16)] = Field(default_factory=list)
    recommended_mutations: Annotated[list[Hint], Field(max_length=8)] = Field(default_factory=list)

    @field_validator("scores")
    @classmethod
    def _scores_ok(cls, v: dict[str, int]) -> dict[str, int]:
        return _check_scores(v)


class CritiqueDraft(ContractModel):
    candidate_id: UUID
    evidence_manifest_sha256: Sha256Hex
    findings: Annotated[list[Finding], Field(max_length=32)] = Field(default_factory=list)
    scores: dict[str, Ordinal5] = Field(default_factory=dict)
    evidence_sufficiency: EvidenceSufficiency
    decision: GateStatus
    uncertainties: Annotated[list[Hint], Field(max_length=16)] = Field(default_factory=list)
    recommended_mutations: Annotated[list[Hint], Field(max_length=8)] = Field(default_factory=list)

    @field_validator("scores")
    @classmethod
    def _scores_ok(cls, v: dict[str, int]) -> dict[str, int]:
        return _check_scores(v)


# --- search ---------------------------------------------------------------------------------------------
class SearchQuery(ContractModel):
    question_id: ShortId
    query: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    allowed_domains: Annotated[
        list[Annotated[str, StringConstraints(pattern=r"^[a-z0-9.\-]{3,100}$")]],
        Field(min_length=1, max_length=16),
    ]
    max_results: Annotated[StrictInt, Field(ge=1, le=3)] = 3


class SearchResult(ContractModel):
    question_id: ShortId
    url: Annotated[str, StringConstraints(min_length=8, max_length=500)]
    title: Annotated[str, StringConstraints(max_length=300)]
    retrieved_at: UtcDatetime
    content_sha256: Sha256Hex
    excerpt: Annotated[str, StringConstraints(max_length=2000)]
    publisher: Annotated[str, StringConstraints(max_length=200)]
    citation_id: ShortId


class SearchOutput(ContractModel):
    results: Annotated[list[SearchResult], Field(max_length=3)]


# --- ranking ----------------------------------------------------------------------------------------------
class PairwiseJudgement(ContractModel):
    """What the pairwise judge emits; the system builds the terminal :class:`ComparisonRecord`."""

    winner: Literal["left", "right", "tie", "abstain"]
    reason: Text1000
    cited_frame_ids: Annotated[list[str], Field(max_length=18)] = Field(default_factory=list)


class ComparisonRecord(ContractModel):
    comparison_id: UUID
    left_id: UUID
    right_id: UUID
    left_manifest_sha256: Sha256Hex
    right_manifest_sha256: Sha256Hex
    presentation_order: Literal["left_first", "right_first"]
    status: Literal["decided", "tie", "abstain", "error"]
    winner_id: UUID | None = None
    reason: Annotated[str, StringConstraints(max_length=1000)]
    cited_frame_ids: Annotated[list[str], Field(max_length=18)] = Field(default_factory=list)
    invocation_id: UUID

    @model_validator(mode="after")
    def _winner_rules(self) -> ComparisonRecord:
        if self.left_id == self.right_id:
            raise ValueError("a candidate cannot be compared with itself")
        if self.status == "decided":
            if self.winner_id not in (self.left_id, self.right_id):
                raise ValueError(
                    "a decided comparison needs winner_id equal to left_id or right_id"
                )
        elif self.winner_id is not None:
            raise ValueError(f"a {self.status} comparison must not name a winner")
        return self


class RankingDecision(ContractModel):
    round: Annotated[StrictInt, Field(ge=0, le=16)]
    eligible_candidate_ids: list[UUID]
    hard_gate_report_ids: list[UUID]
    numeric_scores: dict[str, FiniteFloat]
    pairwise_comparisons: Annotated[list[ComparisonRecord], Field(max_length=18)] = Field(
        default_factory=list
    )
    ordered_candidate_ids: list[UUID]
    winner_id: UUID | None = None
    uncertainties: Annotated[list[Hint], Field(max_length=16)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _only_eligible(self) -> RankingDecision:
        eligible = set(self.eligible_candidate_ids)
        if len(eligible) != len(self.eligible_candidate_ids):
            raise ValueError("duplicate eligible candidate id")
        ordered = self.ordered_candidate_ids
        if len(set(ordered)) != len(ordered):
            raise ValueError("duplicate candidate in ordering")
        if not set(ordered) <= eligible:
            raise ValueError("ineligible candidate ids cannot appear in the ordering")
        for comp in self.pairwise_comparisons:
            if comp.left_id not in eligible or comp.right_id not in eligible:
                raise ValueError("pairwise comparisons may reference only eligible candidates")
        if self.winner_id is not None and (not ordered or ordered[0] != self.winner_id):
            raise ValueError("winner_id must be the first entry of ordered_candidate_ids")
        if self.winner_id is None and ordered:
            raise ValueError("a non-empty ordering needs a winner_id")
        return self


class MetaReviewDecision(ContractModel):
    run_id: UUID
    round: Annotated[StrictInt, Field(ge=0, le=16)]
    action: Literal["continue", "redirect", "stop", "replay"]
    reason: Text1000
    evidence_ids: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)
    unresolved_disagreements: Annotated[list[Hint], Field(max_length=16)] = Field(
        default_factory=list
    )
    next_focus: Annotated[str, StringConstraints(max_length=500)] | None = None


class GoalDraft(ContractModel):
    hard_constraints: Annotated[list[Constraint], Field(min_length=1, max_length=32)]
    soft_preferences: Annotated[list[Preference], Field(max_length=16)] = Field(
        default_factory=list
    )
    uncertainties: Annotated[list[Question], Field(max_length=32)] = Field(default_factory=list)


class AgentFailure(ContractModel):
    """Structured failure returned instead of raising from an agent invocation."""

    role: AgentRole
    code: str
    message: Annotated[str, StringConstraints(max_length=1000)]
    invocation_id: UUID | None = None
    retryable: bool = False


AgentOutput = (
    SceneSpec
    | GoalDraft
    | ImplementationDraft
    | CritiqueDraft
    | SearchQuery
    | MutationProposal
    | PairwiseJudgement
    | MetaReviewDecision
)

AGENT_OUTPUT_MODELS: Final[dict[AgentRole, type[ContractModel]]] = {
    AgentRole.GOAL_COMPILER: GoalDraft,
    AgentRole.PLANNER: SceneSpec,
    AgentRole.IMPLEMENTATION: ImplementationDraft,
    AgentRole.FUNCTIONAL_CRITIC: CritiqueDraft,
    AgentRole.VISION_CRITIC: CritiqueDraft,
    AgentRole.SEARCH: SearchQuery,
    AgentRole.EVOLUTION: MutationProposal,
    AgentRole.RANKER: PairwiseJudgement,
    AgentRole.META_REVIEW: MetaReviewDecision,
}


def validate_agent_output(role: AgentRole, data: dict[str, Any]) -> AgentOutput:
    """Validate a model's JSON output against the role's contract.

    Scene specs fail with ``SPEC_INVALID`` (exact field errors); every other role fails with
    ``MODEL_SCHEMA_INVALID``.
    """
    role = AgentRole(role)
    if role is AgentRole.PLANNER:
        return validate_scene(data)
    model = AGENT_OUTPUT_MODELS[role]
    try:
        return model.model_validate(data)  # type: ignore[return-value]
    except ValidationError as exc:
        errors = field_errors_from_validation_error(exc)
        first = errors[0]
        raise ModelSchemaInvalidError(
            f"{role.value} output is invalid: {first.field}: {first.message}",
            errors,
            field=first.field,
            observed=first.observed,
            limit=first.limit,
        ) from None


# --- model port ------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class VerifiedFrame:
    """A frame whose RGB bytes were hash-verified against its manifest entry."""

    frame_id: str
    camera_id: str
    sim_time_s: float
    rgb_png: bytes
    rgb_sha256: str

    def __post_init__(self) -> None:
        if self.frame_id not in FRAME_IDS:
            raise ValueError(f"unknown frame id {self.frame_id!r}")
        if hashlib.sha256(self.rgb_png).hexdigest() != self.rgb_sha256:
            raise ValueError(f"frame {self.frame_id} bytes do not match their recorded hash")


class ModelQuote(ContractModel):
    model_id: str
    input_tokens_upper_bound: Annotated[StrictInt, Field(ge=0)]
    max_output_tokens: Annotated[StrictInt, Field(ge=1)]
    repair_attempts: Annotated[StrictInt, Field(ge=0, le=1)] = 1
    cost_upper_bound_usd: Annotated[FiniteFloat, Field(ge=0)]
    price_table_sha256: Sha256Hex
    expires_at: UtcDatetime


class ModelResponse(ContractModel):
    output: dict[str, Any]
    model_id: str
    input_tokens: Annotated[StrictInt, Field(ge=0)] | None = None
    output_tokens: Annotated[StrictInt, Field(ge=0)] | None = None
    actual_cost_usd: Annotated[FiniteFloat, Field(ge=0)] | None = None
    provider_request_id: str | None = None
    latency_ms: Annotated[FiniteFloat, Field(ge=0)] = 0.0


@runtime_checkable
class ModelPort(Protocol):
    """Typed model access.  Earlier agent tests use ``tests.fakes.models.FakeModelPort``."""

    def generate_text(
        self, role: AgentRole, payload: dict[str, Any], context: InvocationContext
    ) -> ModelResponse: ...

    def generate_vision(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        frames: list[VerifiedFrame],
        context: InvocationContext,
    ) -> ModelResponse: ...

    def quote_call(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        context: InvocationContext,
        frames: list[VerifiedFrame] | None = None,
    ) -> ModelQuote: ...
