"""Pairwise ranker on any ModelPort (plan T13).

The model only judges one presented pair at a time; the bounded schedule, the terminal record and
the deterministic ordering live in ``orchestration/ranking.py``, so a judge can never see (or
admit) an ineligible candidate.
"""

from __future__ import annotations

from typing import Any

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    AgentRole,
    InvocationContext,
    ModelPort,
    PairwiseJudgement,
    RankingDecision,
    validate_agent_output,
)
from scenelab.contracts.ports import EligibleCandidate
from scenelab.orchestration.ranking import (
    PAIRWISE_PER_ROUND,
    PAIRWISE_PER_RUN,
    rank_round,
)

RANKER_TEMPLATE = "ranker"


class RankerAgent:
    """``RankingPort`` implementation: bounded tournament with a model judge."""

    def __init__(self, model: ModelPort, *, template: PromptTemplate | None = None) -> None:
        self._model = model
        self._template = template or load_prompt_template(RANKER_TEMPLATE)

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def _judge(
        self,
        left: EligibleCandidate,
        right: EligibleCandidate,
        reversed_order: bool,
        context: InvocationContext,
    ) -> PairwiseJudgement:
        # The judge's "left" is the side shown first (build_comparison maps it the same way), so a
        # reversed repeat must really swap what the judge sees; otherwise an order-insensitive judge
        # would be recorded as contradicting itself.
        first, second = (right, left) if reversed_order else (left, right)
        payload: dict[str, Any] = {
            "system": self._template.text,
            "input": {
                "presentation_order": "right_first" if reversed_order else "left_first",
                "left": self._side(first),
                "right": self._side(second),
            },
        }
        pair_key = (
            f"{context.idempotency_key}:{left.candidate_id}:{right.candidate_id}:"
            f"{int(reversed_order)}"
        )
        response = self._model.generate_text(
            AgentRole.RANKER,
            payload,
            context.model_copy(update={"idempotency_key": pair_key}),
        )
        output = validate_agent_output(AgentRole.RANKER, response.output)
        assert isinstance(output, PairwiseJudgement)
        return output

    @staticmethod
    def _side(candidate: EligibleCandidate) -> dict[str, Any]:
        return {
            "candidate_id": str(candidate.candidate_id),
            "manifest_sha256": candidate.manifest_sha256,
            "numeric_score": candidate.numeric_score,
            "critics": [
                {
                    "critic_id": critique.critic_id,
                    "decision": critique.decision,
                    "scores": critique.scores,
                }
                for critique in candidate.critiques
            ],
        }

    def rank_round(
        self,
        candidates: list[EligibleCandidate],
        round: int,
        context: InvocationContext,
        *,
        prior_comparisons: int = 0,
        per_round: int = PAIRWISE_PER_ROUND,
        per_run: int = PAIRWISE_PER_RUN,
    ) -> RankingDecision:
        return rank_round(
            candidates,
            round,
            lambda left, right, reversed_order: self._judge(left, right, reversed_order, context),
            prior_comparisons=prior_comparisons,
            per_round=per_round,
            per_run=per_run,
        )
