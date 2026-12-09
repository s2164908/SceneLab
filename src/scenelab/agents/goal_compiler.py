"""``GoalCompiler``: turn a natural-language scene request into a typed ``GoalSpec`` (plan T07).

The model is asked for a ``GoalDraft`` (which hard gates the prompt states and where, soft
preferences, uncertainties).  It is never trusted with anything the system owns:

* constraint operators, targets, tolerances and units are always the global hard gates
  (``HARD_GATES``); a draft that differs is refused, and every constraint is rebuilt from the table;
* every global gate always applies, so a gate the model left out is added with a whole-prompt span and
  recorded as an ``assumption`` uncertainty, exactly as the deterministic mapper does;
* preference weights are the fixed rank policy, not what an agent supplies;
* source spans must index the prompt, otherwise the draft is ``SPEC_INVALID`` naming the field;
* a request outside the six-week commitment (ROS, HDRP, third-party assets, YAML edits) is retained
  as a ``deferred_scope`` uncertainty even if the model forgot it, and is never executed.

The user prompt is untrusted data: it travels only inside ``payload["input"]``; the instruction
channel is the static template in ``prompts/goal_compiler.md``.

Retries: the gateway owns the single malformed-output repair inside its reservation.  This agent
makes exactly one ``generate_text`` call and adds no second loop.  A deterministic fallback to the
reference mapping exists only as the explicit :meth:`GoalCompiler.compile_or_reference` and
:func:`reference_goal`, and both return provenance that says ``fallback=True`` with the reason.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any, Final

from pydantic import ValidationError

from scenelab.agents.prompts import GOAL_COMPILER_TEMPLATE, PromptTemplate, load_prompt_template
from scenelab.agents.provenance import AgentProvenance, ModelCallProvenance
from scenelab.agents.reference import FALLBACK_CODES, validate_fixture_id
from scenelab.contracts.agents import (
    AgentRole,
    GoalDraft,
    InvocationContext,
    ModelPort,
    validate_agent_output,
)
from scenelab.contracts.common import hash_json, sha256_hex
from scenelab.contracts.errors import (
    FieldError,
    PolicyDeniedError,
    SceneLabError,
    SpecInvalidError,
    field_errors_from_validation_error,
)
from scenelab.contracts.goals import (
    HARD_GATES,
    RANK_WEIGHTS,
    REQUIRED_VIEWS,
    Constraint,
    GoalSpec,
    HardGateMetric,
    Preference,
    Question,
    SourceSpan,
    compile_goal_contract,
    fixture_prompt,
)
from scenelab.policy import Policy

DEFAULT_APPROVAL_POLICY_ID: Final = "approval_v1"
MAX_PROMPT_CHARS: Final = 8000  # RunRequest.prompt bound
# Compiled goals use their own namespace; ``...a001`` belongs to the deterministic fixture mapper.
_GOAL_NAMESPACE: Final = uuid.UUID("5ce9e1ab-0000-4000-8000-00000000a002")

MAX_SEGMENTS: Final = 64
_MIN_SEGMENT_CHARS: Final = 12


# --- requests outside the six-week commitment (plan, Global Constraints) ---------------------------
@dataclass(frozen=True)
class DeferredScopeRule:
    question_id: str
    label: str
    pattern: re.Pattern[str]
    text: str

    def search(self, prompt: str) -> re.Match[str] | None:
        return self.pattern.search(prompt)

    def matches(self, prompt: str) -> bool:
        return self.search(prompt) is not None


DEFERRED_SCOPE_RULES: Final[tuple[DeferredScopeRule, ...]] = (
    DeferredScopeRule(
        "q_ros_deferred",
        "ROS or ROS 2 integration",
        re.compile(r"\bROS ?2?\b|\brobot operating system\b", re.IGNORECASE),
        "ROS integration is outside the six-week commitment and is retained as deferred scope; "
        "it is not implemented or executed.",
    ),
    DeferredScopeRule(
        "q_hdrp_deferred",
        "HDRP (the High Definition Render Pipeline)",
        re.compile(r"\bHDRP\b|\bhigh definition render pipeline\b", re.IGNORECASE),
        "HDRP is outside the six-week commitment; the scene is built with URP.",
    ),
    DeferredScopeRule(
        "q_third_party_assets",
        "third-party assets, packages, models or the Asset Store",
        re.compile(
            r"third[- ]party\s+(?:assets?|packages?|models?|plugins?|prefabs?)|\basset store\b",
            re.IGNORECASE,
        ),
        "Arbitrary third-party assets are outside the six-week commitment; only owned primitives "
        "and the fixed catalogue are used.",
    ),
    DeferredScopeRule(
        "q_scene_yaml_edit",
        "direct editing of .unity scene YAML",
        re.compile(r"\.unity\b[^.]{0,60}\byaml\b|\byaml\b[^.]{0,60}\.unity\b", re.IGNORECASE),
        "Direct modification of .unity YAML is outside the six-week commitment; scenes are built "
        "only from the typed SceneSpec by the deterministic builder.",
    ),
)


@dataclass(frozen=True)
class CompiledGoal:
    """A goal together with what produced it."""

    goal: GoalSpec
    provenance: AgentProvenance


# --- prompt helpers ----------------------------------------------------------------------------------
_CLAUSE_BREAK = re.compile(r"(?<=[.!?;,:])\s+|\n+")
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")


def _segments(prompt: str, breaker: re.Pattern[str]) -> list[tuple[int, int]]:
    raw: list[tuple[int, int]] = []
    start = 0
    for found in [*breaker.finditer(prompt), None]:
        stop = found.start() if found is not None else len(prompt)
        lo, hi = start, stop
        while lo < hi and prompt[lo].isspace():
            lo += 1
        while hi > lo and prompt[hi - 1].isspace():
            hi -= 1
        if hi > lo:
            raw.append((lo, hi))
        if found is not None:
            start = found.end()
    merged: list[tuple[int, int]] = []
    carry: int | None = None
    for lo, hi in raw:
        if carry is not None:
            lo = carry
            carry = None
        if hi - lo < _MIN_SEGMENT_CHARS:
            carry = lo  # a tiny fragment is joined to the next one
            continue
        merged.append((lo, hi))
    if carry is not None:
        merged.append((carry, raw[-1][1]))
    return merged


def prompt_segments(prompt: str) -> list[dict[str, Any]]:
    """Clause-level segments with exact offsets, so a model can copy ``start``/``end`` instead of
    counting characters.  Spans are still validated against the prompt, whatever the model uses."""
    spans = _segments(prompt, _CLAUSE_BREAK)
    if len(spans) > MAX_SEGMENTS:
        spans = _segments(prompt, _SENTENCE_BREAK)
    return [{"start": lo, "end": hi, "text": prompt[lo:hi]} for lo, hi in spans[:MAX_SEGMENTS]]


def _check_prompt(prompt: object) -> str:
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_CHARS:
        raise SpecInvalidError(
            [
                FieldError(
                    field="prompt",
                    pointer="/prompt",
                    code="length",
                    message=f"prompt must be 1..{MAX_PROMPT_CHARS} characters and not blank",
                    observed=len(prompt) if isinstance(prompt, str) else None,
                    limit=MAX_PROMPT_CHARS,
                )
            ],
            what="goal request",
        )
    return prompt


def _check_context(context: InvocationContext) -> None:
    if context.agent_role != AgentRole.GOAL_COMPILER:
        raise PolicyDeniedError(
            f"context is for role {context.agent_role.value}, the goal compiler needs "
            f"{AgentRole.GOAL_COMPILER.value}",
            field="context.agent_role",
        )


def _gate_constraint(metric: HardGateMetric, constraint_id: str, span: SourceSpan) -> Constraint:
    """The one place a constraint is created: values come from the global gate table only."""
    gate = HARD_GATES[metric]
    return Constraint(
        constraint_id=constraint_id,
        metric=metric,
        operator=gate.operator,
        target=gate.target,
        tolerance=gate.tolerance,
        unit=gate.unit,
        source_span=span,
    )


def _unique(base: str, taken: set[str]) -> str:
    candidate, n = base, 2
    while candidate in taken:
        candidate = f"{base}_{n}"
        n += 1
    taken.add(candidate)
    return candidate


def _span_errors(prompt: str, draft: GoalDraft) -> list[FieldError]:
    """Every source span must index a non-blank part of the prompt."""
    n = len(prompt)
    items: list[tuple[str, SourceSpan | None]] = []
    items.extend(
        (f"hard_constraints[{i}].source_span", c.source_span)
        for i, c in enumerate(draft.hard_constraints)
    )
    items.extend(
        (f"soft_preferences[{i}].source_span", p.source_span)
        for i, p in enumerate(draft.soft_preferences)
    )
    items.extend(
        (f"uncertainties[{i}].source_span", q.source_span)
        for i, q in enumerate(draft.uncertainties)
    )
    errors: list[FieldError] = []
    for field, span in items:
        if span is None:
            continue
        inside = 0 <= span.start < span.end <= n
        if not inside or not prompt[span.start : span.end].strip():
            pointer = "/" + field.replace("[", "/").replace("]", "").replace(".", "/")
            errors.append(
                FieldError(
                    field=field,
                    pointer=pointer,
                    code="span_outside_prompt" if not inside else "span_blank",
                    message=(
                        f"source span [{span.start}, {span.end}) does not index a non-blank part "
                        f"of the {n}-character prompt"
                    ),
                    observed={"start": span.start, "end": span.end},
                    limit=n,
                )
            )
    return errors


def _covered(rule: DeferredScopeRule, match: re.Match[str], questions: list[Question]) -> bool:
    for q in questions:
        if q.kind != "deferred_scope":
            continue
        if (
            q.source_span is not None
            and q.source_span.start < match.end()
            and (match.start() < q.source_span.end)
        ):
            return True
        if rule.matches(q.text):
            return True
    return False


def _finalise(prompt: str, draft: GoalDraft, approval_policy_id: str) -> tuple[GoalSpec, list[str]]:
    errors = _span_errors(prompt, draft)
    if errors:
        raise SpecInvalidError(errors, what="goal draft")
    adjustments: list[str] = []
    whole = SourceSpan(start=0, end=len(prompt))
    taken: set[str] = {
        *(c.constraint_id for c in draft.hard_constraints),
        *(p.preference_id for p in draft.soft_preferences),
        *(q.question_id for q in draft.uncertainties),
    }

    constraints = [
        _gate_constraint(c.metric, c.constraint_id, c.source_span) for c in draft.hard_constraints
    ]
    present = {c.metric for c in constraints}
    missing = [m for m in HardGateMetric if m not in present]
    for metric in missing:
        constraints.append(
            _gate_constraint(metric, _unique(f"hc_assumed_{metric.value}", taken), whole)
        )

    preferences: list[Preference] = []
    for pref in draft.soft_preferences:
        fixed = RANK_WEIGHTS[pref.metric]
        if pref.weight != fixed:
            adjustments.append(
                f"preference_weight: {pref.preference_id} {pref.weight} -> {fixed} (fixed rank policy)"
            )
            pref = pref.model_copy(update={"weight": fixed})
        preferences.append(pref)

    questions = list(draft.uncertainties)
    for rule in DEFERRED_SCOPE_RULES:
        match = rule.search(prompt)
        if match is None or _covered(rule, match, questions):
            continue
        question_id = _unique(rule.question_id, taken)
        questions.append(
            Question(
                question_id=question_id,
                text=rule.text,
                kind="deferred_scope",
                source_span=SourceSpan(start=match.start(), end=match.end()),
            )
        )
        adjustments.append(f"added_deferred_scope: {question_id} ({rule.label}) was not retained")
    if missing:
        names = ", ".join(m.value for m in missing)
        text = (
            f"The prompt does not explicitly state: {names}. The global hard gates are applied "
            "as assumptions."
        )
        questions.append(
            Question(
                question_id=_unique("q_assumed_hard_gates", taken),
                text=text if len(text) <= 500 else text[:497] + "...",
                kind="assumption",
            )
        )
        adjustments.append(f"completed_hard_gates: {names} (every global gate always applies)")

    prompt_sha = sha256_hex(prompt)
    try:
        goal = GoalSpec(
            goal_id=uuid.uuid5(_GOAL_NAMESPACE, f"{prompt_sha}:{hash_json(draft)}"),
            prompt_sha256=prompt_sha,
            hard_constraints=constraints,
            soft_preferences=preferences,
            uncertainties=questions,
            approval_policy_id=approval_policy_id,
        )
    except ValidationError as exc:
        raise SpecInvalidError(field_errors_from_validation_error(exc), what="goal") from None
    return goal, adjustments


# --- the agent -----------------------------------------------------------------------------------------
class GoalCompiler:
    """``compile(prompt, context) -> GoalSpec`` through any :class:`ModelPort`."""

    def __init__(
        self,
        model: ModelPort,
        *,
        policy: Policy | None = None,
        approval_policy_id: str = DEFAULT_APPROVAL_POLICY_ID,
        template: PromptTemplate | None = None,
    ) -> None:
        if policy is not None and approval_policy_id not in policy.approval_policies:
            raise PolicyDeniedError(
                f"approval policy {approval_policy_id!r} is not registered in the operator policy",
                field="approval_policy_id",
            )
        self._model = model
        self._approval_policy_id = approval_policy_id
        self._template = template or load_prompt_template(GOAL_COMPILER_TEMPLATE)

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def compile(self, prompt: str, context: InvocationContext) -> GoalSpec:
        return self.compile_with_provenance(prompt, context).goal

    def compile_with_provenance(self, prompt: str, context: InvocationContext) -> CompiledGoal:
        _check_prompt(prompt)
        _check_context(context)
        response = self._model.generate_text(
            AgentRole.GOAL_COMPILER, self._payload(prompt), context
        )
        draft = validate_agent_output(AgentRole.GOAL_COMPILER, response.output)
        assert isinstance(draft, GoalDraft)
        goal, adjustments = _finalise(prompt, draft, self._approval_policy_id)
        provenance = AgentProvenance(
            role=AgentRole.GOAL_COMPILER,
            idempotency_key=context.idempotency_key,
            output_sha256=goal.sha256(),
            fallback=False,
            prompt_template_sha256=self._template.sha256,
            model=ModelCallProvenance.from_response(response),
            system_adjustments=adjustments,
        )
        return CompiledGoal(goal, provenance)

    def compile_or_reference(
        self, prompt: str, context: InvocationContext, *, fixture_id: str
    ) -> CompiledGoal:
        """Try the model; if it did not deliver a usable goal, use the reference mapping and say so.

        Only "the model failed" codes (``MODEL_SCHEMA_INVALID``, ``MODEL_PROVIDER_ERROR``,
        ``SPEC_INVALID``) fall back.  Budget exhaustion, policy denial and invalid input propagate.
        """
        _check_prompt(prompt)
        _check_context(context)
        validate_fixture_id(fixture_id)
        try:
            return self.compile_with_provenance(prompt, context)
        except SceneLabError as exc:
            if str(exc.code) not in FALLBACK_CODES:
                raise
            return reference_goal(
                prompt,
                fixture_id,
                reason=f"{exc.code}: {exc.message}",
                idempotency_key=context.idempotency_key,
            )

    def _payload(self, prompt: str) -> dict[str, Any]:
        return {
            "system": self._template.text,
            "input": {
                "task": "compile_goal",
                "user_prompt": {
                    "text": prompt,
                    "length_chars": len(prompt),
                    "segments": prompt_segments(prompt),
                },
                "global_hard_gates": [
                    {
                        "metric": gate.metric.value,
                        "operator": gate.operator,
                        "target": gate.target,
                        "tolerance": gate.tolerance,
                        "unit": gate.unit,
                    }
                    for gate in HARD_GATES.values()
                ],
                "soft_metrics": [
                    {"metric": metric.value, "fixed_weight": weight}
                    for metric, weight in RANK_WEIGHTS.items()
                ],
                "required_views": list(REQUIRED_VIEWS),
                "unsupported_scope_categories": [rule.label for rule in DEFERRED_SCOPE_RULES],
            },
        }


# --- the explicit, recorded fallback --------------------------------------------------------------------
def reference_goal(
    prompt: str,
    fixture_id: str,
    *,
    reason: str,
    idempotency_key: str = "reference-fallback",
) -> CompiledGoal:
    """The deterministic reference mapping, labelled as a fallback in goal and provenance.

    It is **not** an interpretation of ``prompt``: gates are the global hard gates and phrases are
    matched literally.  A prompt that differs from the reference prompt is flagged, because
    anything the reference does not implement stays unimplemented and unverified.
    """
    _check_prompt(prompt)
    validate_fixture_id(fixture_id)
    if not reason or not reason.strip():
        raise ValueError("a fallback must record why it was used")
    base = compile_goal_contract(prompt, fixture_id)
    same = prompt == fixture_prompt(fixture_id)
    warnings: list[str] = []
    text = (
        f"Deterministic fallback: the prompt was not interpreted by a model; the reference goal "
        f"of fixture {fixture_id!r} is applied (the reason is in the provenance)."
    )
    if not same:
        warnings.append(
            f"the prompt differs from the reference prompt of fixture {fixture_id!r}; requirements "
            "the reference does not implement are not implemented and stay unverified"
        )
        text += (
            " The prompt differs from the reference prompt: any requirement the reference does not "
            "implement is not implemented and remains unverified."
        )
    marker = Question(question_id="q_reference_fallback", text=text[:500], kind="assumption")
    goal = GoalSpec.model_validate(
        {
            **base.model_dump(mode="json"),
            "uncertainties": [
                *(q.model_dump(mode="json") for q in base.uncertainties),
                marker.model_dump(mode="json"),
            ],
        }
    )
    provenance = AgentProvenance(
        role=AgentRole.GOAL_COMPILER,
        idempotency_key=idempotency_key,
        output_sha256=goal.sha256(),
        fallback=True,
        fallback_reason=reason[:1000],
        reference_fixture=fixture_id,
        warnings=warnings,
    )
    return CompiledGoal(goal, provenance)
