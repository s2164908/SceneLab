"""``FakeRankingPort``: deterministic ordering (score desc, then candidate id) of eligible candidates."""

from __future__ import annotations

from scenelab.contracts.agents import ComparisonRecord, InvocationContext, RankingDecision
from scenelab.contracts.ports import EligibleCandidate


class FakeRankingPort:
    def __init__(self, comparisons: list[ComparisonRecord] | None = None) -> None:
        self.calls: list[tuple[list[EligibleCandidate], int]] = []
        self.comparisons = comparisons or []

    def rank_round(
        self, candidates: list[EligibleCandidate], round: int, context: InvocationContext
    ) -> RankingDecision:
        self.calls.append((list(candidates), round))
        ordered = sorted(candidates, key=lambda c: (-c.numeric_score, str(c.candidate_id)))
        ids = [c.candidate_id for c in ordered]
        return RankingDecision(
            round=round,
            eligible_candidate_ids=[c.candidate_id for c in candidates],
            hard_gate_report_ids=[c.hard_gate_report_id for c in candidates],
            numeric_scores={str(c.candidate_id): c.numeric_score for c in candidates},
            pairwise_comparisons=[
                comp for comp in self.comparisons if comp.left_id in ids and comp.right_id in ids
            ],
            ordered_candidate_ids=ids,
            winner_id=ids[0] if ids else None,
        )
