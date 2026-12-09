"""``ScenePlanner``: propose one typed ``SceneSpec`` for a compiled goal (plan T07).

The model answers with a ``SceneSpec`` that is validated with the existing ``validate_scene``: a
hallucinated asset id, an unknown component (``extra="forbid"``) or an out-of-bounds or non-finite
value is ``SPEC_INVALID`` naming the exact field.  A planner proposal may not carry an ``extension``
(extensions are staged only after validation by a later step), and ROS or any other unsupported
scope has no field to live in, so it can neither be expressed nor executed.

Retries: the gateway repairs a malformed reply once inside its reservation and, when that fails,
raises ``MODEL_SCHEMA_INVALID`` carrying the offending fields.  This agent makes exactly one
``generate_text`` call, adds no second loop, and reports a field-bearing gateway failure as
``SPEC_INVALID`` with the same exact fields (the invocation ledger keeps the gateway's code and the
usage it charged).  A reply that is not even a JSON object stays ``MODEL_SCHEMA_INVALID``.

``goal`` and ``evidence`` are untrusted-derived data: they travel only inside ``payload["input"]``.
Evidence is a list of typed references (``frame:``, ``metric:``, ``gate:``, ``search:`` ...); the
planner passes the references on as labels and cannot read what they point to.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pydantic import TypeAdapter, ValidationError

from scenelab.agents.prompts import SCENE_PLANNER_TEMPLATE, PromptTemplate, load_prompt_template
from scenelab.agents.provenance import AgentProvenance, ModelCallProvenance
from scenelab.agents.reference import FALLBACK_CODES, validate_fixture_id
from scenelab.contracts.agents import (
    AgentRole,
    EvidenceRef,
    InvocationContext,
    ModelPort,
    validate_agent_output,
)
from scenelab.contracts.common import loads_strict, sha256_hex
from scenelab.contracts.errors import (
    FieldError,
    ModelSchemaInvalidError,
    PolicyDeniedError,
    SceneLabError,
    SpecInvalidError,
)
from scenelab.contracts.goals import GoalSpec, fixture_prompt
from scenelab.contracts.scene import (
    CAMERA_IDS,
    GROUND_MATERIAL_IDS,
    MATERIAL_IDS,
    OWNED_ASSET_IDS,
    SceneSpec,
    validate_scene,
)
from scenelab.paths import fixtures_dir

MAX_EVIDENCE_REFS: Final = 16  # ImplementationPlan.evidence_ids bound
_EVIDENCE_REF: Final = TypeAdapter(EvidenceRef)


@dataclass(frozen=True)
class ProposedScene:
    """A scene together with what produced it."""

    scene: SceneSpec
    provenance: AgentProvenance


def reference_scene_path(fixture_id: str) -> Path:
    return fixtures_dir() / "scenes" / f"{validate_fixture_id(fixture_id)}.json"


def load_reference_scene(fixture_id: str) -> SceneSpec:
    """The canonical reference scene of a benchmark fixture, validated like any proposal."""
    path = reference_scene_path(fixture_id)
    if not path.is_file():
        raise SpecInvalidError(
            [
                FieldError(
                    field="benchmark_fixture",
                    pointer="/benchmark_fixture",
                    code="unknown_fixture",
                    message=f"no reference scene for fixture {fixture_id!r}",
                    observed=fixture_id,
                )
            ],
            what="scene request",
        )
    return validate_scene(loads_strict(path.read_text(encoding="utf-8")))


def _check_context(context: InvocationContext) -> None:
    if context.agent_role != AgentRole.PLANNER:
        raise PolicyDeniedError(
            f"context is for role {context.agent_role.value}, the planner needs "
            f"{AgentRole.PLANNER.value}",
            field="context.agent_role",
        )


def _check_evidence(evidence: Sequence[str]) -> list[str]:
    errors: list[FieldError] = []
    if len(evidence) > MAX_EVIDENCE_REFS:
        errors.append(
            FieldError(
                field="evidence",
                pointer="/evidence",
                code="too_many",
                message=f"at most {MAX_EVIDENCE_REFS} evidence references are allowed",
                observed=len(evidence),
                limit=MAX_EVIDENCE_REFS,
            )
        )
    for index, ref in enumerate(evidence):
        try:
            _EVIDENCE_REF.validate_python(ref, strict=True)
        except ValidationError:
            errors.append(
                FieldError(
                    field=f"evidence[{index}]",
                    pointer=f"/evidence/{index}",
                    code="bad_evidence_ref",
                    message="evidence must be a typed reference such as 'metric:pipe_length_m'",
                    observed=ref if isinstance(ref, str) and len(ref) <= 200 else None,
                )
            )
    if errors:
        raise SpecInvalidError(errors, what="planner request")
    return list(evidence)


def _goal_view(goal: GoalSpec) -> dict[str, Any]:
    """The goal as the planner sees it: typed gates, preferences and uncertainties, no spans."""
    return {
        "test_profile": goal.test_profile,
        "required_views": list(goal.required_views),
        "hard_constraints": [
            {
                "constraint_id": c.constraint_id,
                "metric": c.metric.value,
                "operator": c.operator,
                "target": c.target,
                "tolerance": c.tolerance,
                "unit": c.unit,
            }
            for c in goal.hard_constraints
        ],
        "soft_preferences": [
            {
                "preference_id": p.preference_id,
                "metric": p.metric.value,
                "description": p.description,
                "target": p.target,
            }
            for p in goal.soft_preferences
        ],
        "uncertainties": [
            {"question_id": q.question_id, "kind": q.kind, "text": q.text}
            for q in goal.uncertainties
        ],
    }


class ScenePlanner:
    """``propose(goal, evidence, context) -> SceneSpec`` through any :class:`ModelPort`."""

    def __init__(self, model: ModelPort, *, template: PromptTemplate | None = None) -> None:
        self._model = model
        self._template = template or load_prompt_template(SCENE_PLANNER_TEMPLATE)

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def propose(
        self,
        goal: GoalSpec,
        evidence: list[EvidenceRef],
        context: InvocationContext,
        *,
        variant: tuple[int, int] | None = None,
    ) -> SceneSpec:
        return self.propose_with_provenance(goal, evidence, context, variant=variant).scene

    def propose_with_provenance(
        self,
        goal: GoalSpec,
        evidence: list[EvidenceRef],
        context: InvocationContext,
        *,
        variant: tuple[int, int] | None = None,
    ) -> ProposedScene:
        _check_context(context)
        refs = _check_evidence(evidence)
        try:
            response = self._model.generate_text(
                AgentRole.PLANNER, self._payload(goal, refs, variant), context
            )
        except ModelSchemaInvalidError as exc:
            if exc.field_errors:  # the gateway already repaired once; keep its exact fields
                raise SpecInvalidError(exc.field_errors, what="planned scene") from exc
            raise
        scene = validate_agent_output(AgentRole.PLANNER, response.output)
        assert isinstance(scene, SceneSpec)
        if scene.extension is not None:
            raise SpecInvalidError(
                [
                    FieldError(
                        field="extension",
                        pointer="/extension",
                        code="extension_not_allowed",
                        message="a planner proposal cannot attach an extension; extensions are "
                        "staged only after validation by a later step",
                        observed="<extension reference>",
                    )
                ],
                what="planned scene",
            )
        provenance = AgentProvenance(
            role=AgentRole.PLANNER,
            idempotency_key=context.idempotency_key,
            output_sha256=scene.sha256(),
            fallback=False,
            prompt_template_sha256=self._template.sha256,
            model=ModelCallProvenance.from_response(response),
        )
        return ProposedScene(scene, provenance)

    def propose_or_reference(
        self,
        goal: GoalSpec,
        evidence: list[EvidenceRef],
        context: InvocationContext,
        *,
        fixture_id: str,
        variant: tuple[int, int] | None = None,
    ) -> ProposedScene:
        """Try the model; if it did not deliver a usable scene, use the reference scene and say so.

        Only "the model failed" codes fall back.  Budget exhaustion, policy denial and invalid
        input propagate.  The reference scene is never an interpretation of ``goal``.
        """
        _check_context(context)
        _check_evidence(evidence)
        validate_fixture_id(fixture_id)
        try:
            return self.propose_with_provenance(goal, evidence, context, variant=variant)
        except SceneLabError as exc:
            if str(exc.code) not in FALLBACK_CODES:
                raise
            return reference_scene(
                goal,
                fixture_id,
                reason=f"{exc.code}: {exc.message}",
                idempotency_key=context.idempotency_key,
            )

    def _payload(
        self, goal: GoalSpec, evidence: list[str], variant: tuple[int, int] | None = None
    ) -> dict[str, Any]:
        model_input: dict[str, Any] = {
            "task": "propose_scene",
            "goal": _goal_view(goal),
            "evidence_refs": evidence,
            "catalogues": {
                "material_ids": list(MATERIAL_IDS),
                "ground_material_ids": list(GROUND_MATERIAL_IDS),
                "owned_asset_ids": list(OWNED_ASSET_IDS),
                "camera_ids": list(CAMERA_IDS),
            },
        }
        if variant is not None:
            # One of several initial candidates: the others are produced independently, so make this
            # one's lighting and camera choices differ clearly from a typical start.
            model_input["variant"] = {"index": variant[0], "of": variant[1]}
        return {"system": self._template.text, "input": model_input}


def reference_scene(
    goal: GoalSpec,
    fixture_id: str,
    *,
    reason: str,
    idempotency_key: str = "reference-fallback",
) -> ProposedScene:
    """The reference scene as an explicit, recorded fallback.

    It does not interpret ``goal``.  The provenance warns when the goal was not derived from the
    reference prompt and names every deferred scope the reference does not implement.
    """
    if not reason or not reason.strip():
        raise ValueError("a fallback must record why it was used")
    scene = load_reference_scene(fixture_id)
    warnings: list[str] = []
    if goal.prompt_sha256 != sha256_hex(fixture_prompt(fixture_id)):
        warnings.append(
            f"the goal was not derived from the reference prompt of fixture {fixture_id!r}; the "
            "reference scene is not an interpretation of it"
        )
    warnings.extend(
        f"deferred scope {q.question_id} is not implemented by the reference scene"
        for q in goal.uncertainties
        if q.kind == "deferred_scope"
    )
    provenance = AgentProvenance(
        role=AgentRole.PLANNER,
        idempotency_key=idempotency_key,
        output_sha256=scene.sha256(),
        fallback=True,
        fallback_reason=reason[:1000],
        reference_fixture=fixture_id,
        warnings=warnings,
    )
    return ProposedScene(scene, provenance)
