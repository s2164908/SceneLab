"""F-only critic ensemble and bounded meta-review (plan T14).

Three visual trajectories run in separate inference contexts against the same evidence and rubric;
the functional critic is deterministic. The ensemble retains the median and the score range, and
the meta-review may never raise a budget or approve prohibited C#; when the model's decision cannot
be validated the deterministic policy decision is used and labelled as a fallback.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Any

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    VISUAL_SCORE_KEYS,
    AgentRole,
    Critique,
    InvocationContext,
    MetaReviewDecision,
    ModelPort,
    RankingDecision,
    validate_agent_output,
)
from scenelab.contracts.ports import CriticPort
from scenelab.contracts.runs import BudgetUsage
from scenelab.orchestration.ranking import MIN_IMPROVEMENT, stalled

META_REVIEW_TEMPLATE = "meta_review"
TRAJECTORIES = 3


def critic_ensemble(
    vision: CriticPort,
    functional: CriticPort,
    goal: Any,
    evidence: Any,
    context: InvocationContext,
) -> list[Critique]:
    """Three independent visual critiques plus one deterministic functional critique."""
    critiques: list[Critique] = []
    for index in range(TRAJECTORIES):
        critiques.append(
            vision.inspect(
                goal,
                evidence,
                context.model_copy(
                    update={"idempotency_key": f"{context.idempotency_key}:trajectory-{index}"}
                ),
            )
        )
    critiques.append(
        functional.inspect(
            goal,
            evidence,
            context.model_copy(update={"idempotency_key": f"{context.idempotency_key}:functional"}),
        )
    )
    return critiques


def median_scores(critiques: Sequence[Critique]) -> dict[str, float]:
    medians: dict[str, float] = {}
    for key in VISUAL_SCORE_KEYS:
        values = [critique.scores[key] for critique in critiques if key in critique.scores]
        if values:
            medians[key] = float(statistics.median(values))
    return medians


def score_ranges(critiques: Sequence[Critique]) -> dict[str, int]:
    ranges: dict[str, int] = {}
    for key in VISUAL_SCORE_KEYS:
        values = [critique.scores[key] for critique in critiques if key in critique.scores]
        if values:
            ranges[key] = max(values) - min(values)
    return ranges


def blocking_functional_findings(critiques: Sequence[Critique]) -> list[str]:
    blocking: list[str] = []
    for critique in critiques:
        for finding in critique.findings:
            if finding.severity == "blocking":
                blocking.append(f"finding:{finding.finding_id}")
    return blocking


def unresolved_disagreements(critiques: Sequence[Critique]) -> list[str]:
    """Score spreads of two or more points, abstentions and not-applicable critics cannot pass V."""
    disagreements = [
        f"score_range:{key}={spread}"
        for key, spread in score_ranges(critiques).items()
        if spread >= 2
    ]
    disagreements.extend(
        f"critic:{critique.critic_id}:{critique.decision}"
        for critique in critiques
        if critique.decision in {"abstain", "fail"}
    )
    return disagreements


def deterministic_action(
    *,
    blocking: Sequence[str],
    disagreements: Sequence[str],
    round_scores: Sequence[float],
    budget: BudgetUsage,
) -> str:
    if budget.candidates.remaining <= 0 or budget.inference_usd.remaining <= 0:
        return "stop"
    if stalled(round_scores):
        return "replay"
    if blocking:
        return "redirect"  # repair the verified functional failure
    if disagreements:
        return "continue"  # a further round may resolve the visual disagreement
    return "continue"


class MetaReviewer:
    """``MetaReviewDecision`` through the model, clamped by the deterministic policy."""

    def __init__(self, model: ModelPort, *, template: PromptTemplate | None = None) -> None:
        self._model = model
        self._template = template or load_prompt_template(META_REVIEW_TEMPLATE)

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def review(
        self,
        *,
        run_id: Any,
        round: int,
        goal: Any,
        critiques: Sequence[Critique],
        rankings: Sequence[RankingDecision],
        budget: BudgetUsage,
        context: InvocationContext,
        round_scores: Sequence[float] = (),
    ) -> MetaReviewDecision:
        blocking = blocking_functional_findings(critiques)
        disagreements = unresolved_disagreements(critiques)
        fallback = deterministic_action(
            blocking=blocking,
            disagreements=disagreements,
            round_scores=round_scores,
            budget=budget,
        )
        payload: dict[str, Any] = {
            "system": self._template.text,
            "input": {
                "run_id": str(run_id),
                "round": round,
                "median_scores": median_scores(critiques),
                "score_ranges": score_ranges(critiques),
                "blocking_findings": blocking,
                "unresolved_disagreements": disagreements,
                "stalled": stalled(round_scores, threshold=MIN_IMPROVEMENT),
                "remaining_candidates": budget.candidates.remaining,
                "remaining_inference_usd": budget.inference_usd.remaining,
                "fallback_action": fallback,
                "rankings": [str(decision.winner_id) for decision in rankings],
            },
        }
        try:
            response = self._model.generate_text(AgentRole.META_REVIEW, payload, context)
            decision = validate_agent_output(AgentRole.META_REVIEW, response.output)
            assert isinstance(decision, MetaReviewDecision)
            if decision.action == fallback and not decision.unresolved_disagreements:
                return decision.model_copy(update={"unresolved_disagreements": disagreements})
            if decision.action != fallback:
                # The deterministic policy wins whenever it is stricter than the model.
                stricter = {"stop": 3, "replay": 2, "redirect": 1, "continue": 0}
                if stricter[fallback] >= stricter[decision.action]:
                    return decision.model_copy(
                        update={
                            "action": fallback,
                            "reason": (
                                f"policy override: {fallback} (model proposed "
                                f"{decision.action}); {decision.reason}"
                            )[:1000],
                            "unresolved_disagreements": disagreements,
                        }
                    )
            return decision.model_copy(update={"unresolved_disagreements": disagreements})
        except Exception as exc:  # schema/provider failure falls back to the deterministic rule
            return MetaReviewDecision(
                run_id=run_id,
                round=round,
                action=fallback,
                reason=f"deterministic fallback ({type(exc).__name__}): {fallback}",
                unresolved_disagreements=disagreements,
            )
