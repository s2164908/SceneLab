"""Frozen quality score, bounded pairwise tournament and child selection (plan T13).

Only candidates whose independently recomputed hard gates passed are ever ranked; an attractive
scene with a wall collision can never enter the ordering because it is not in the eligible input.
Unmeasurable inputs stay flagged and score zero for refinement prioritization.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from scenelab.contracts.agents import (
    ComparisonRecord,
    Critique,
    MutationProposal,
    PairwiseJudgement,
    RankingDecision,
)
from scenelab.contracts.evidence import NumericMetrics
from scenelab.contracts.ports import EligibleCandidate
from scenelab.contracts.runs import BudgetUsage

Q_WEIGHTS = {
    "prompt_adherence": 0.35,
    "lighting_contrast": 0.25,
    "expected_view_robot_visibility": 0.20,
    "composition": 0.10,
    "material_plausibility": 0.10,
}
PAIRWISE_PER_ROUND = 6
PAIRWISE_PER_RUN = 18
MIN_IMPROVEMENT = 0.02
STALL_ROUNDS = 2
MAX_CHILDREN_PER_ROUND = 3


@dataclass
class QualityBreakdown:
    total: float = 0.0
    components: dict[str, float] = field(default_factory=dict)
    unmeasurable: list[str] = field(default_factory=list)


def _ordinal(score: int) -> float:
    return (score - 1) / 4.0


def median_score(critiques: Iterable[Critique], key: str) -> float | None:
    values = [critique.scores[key] for critique in critiques if key in critique.scores]
    return float(statistics.median(values)) if values else None


def lighting_contrast(metrics: NumericMetrics) -> float | None:
    luminance = metrics.luminance
    if (
        luminance is None
        or not luminance.measurable
        or luminance.exit_mid_ratio is None
        or luminance.near_mid_ratio is None
    ):
        return None
    return 0.5 * (
        min(1.0, luminance.exit_mid_ratio / 4.0) + min(1.0, luminance.near_mid_ratio / 1.5)
    )


def quality_breakdown(metrics: NumericMetrics, critiques: Sequence[Critique]) -> QualityBreakdown:
    breakdown = QualityBreakdown()
    for key in Q_WEIGHTS:
        if key == "lighting_contrast":
            value = lighting_contrast(metrics)
        else:
            median = median_score(critiques, key)
            value = None if median is None else _ordinal(round(median))
            if median is None:
                value = None
            else:
                # Keep the fractional median rather than rounding to an integer bucket.
                value = (median - 1) / 4.0
        if value is None:
            breakdown.unmeasurable.append(key)
            value = 0.0
        breakdown.components[key] = value
        breakdown.total += Q_WEIGHTS[key] * value
    return breakdown


def numeric_score(
    candidate: object, metrics: NumericMetrics, critiques: Sequence[Critique]
) -> float:
    """Frozen Q for one eligible candidate (the candidate parameter keeps the plan signature)."""
    del candidate
    return quality_breakdown(metrics, critiques).total


def diagnostics(metrics: NumericMetrics) -> dict[str, float | None]:
    """Stability diagnostics reported separately; never folded into Q."""
    return {
        "moving_velocity_std_m_s": metrics.moving_velocity_std_m_s,
        "moving_clearance_std_m": metrics.moving_clearance_std_m,
        "frame_ms_mean": metrics.frame_ms_mean,
        "frame_ms_p95": metrics.frame_ms_p95,
    }


def plan_pairwise(
    candidates: Sequence[EligibleCandidate],
    *,
    round_index: int,
    prior_comparisons: int = 0,
    per_round: int = PAIRWISE_PER_ROUND,
    per_run: int = PAIRWISE_PER_RUN,
) -> list[tuple[UUID, UUID, bool]]:
    """Deterministic bounded schedule: (left, right, reversed_order) triples.

    One repeated pair per round is shown in reverse order so order sensitivity is observable. The
    number of comparisons is bounded by both the per-round and the remaining per-run budget.
    """
    remaining_run = max(0, per_run - prior_comparisons)
    if remaining_run == 0 or per_round <= 0 or len(candidates) < 2:
        return []
    ordered = sorted(candidates, key=lambda item: str(item.candidate_id))
    pairs = [
        (ordered[first], ordered[second])
        for first in range(len(ordered))
        for second in range(first + 1, len(ordered))
    ]
    budget = min(per_round, remaining_run, len(pairs) + 1)
    schedule = [(left.candidate_id, right.candidate_id, False) for left, right in pairs[:budget]]
    if len(schedule) == len(pairs) and len(schedule) < budget:
        # One repeated pair per round is presented in reverse order to expose order sensitivity.
        left, right = pairs[0]
        schedule.append((left.candidate_id, right.candidate_id, True))
    return schedule


def build_comparison(
    judgement: PairwiseJudgement,
    *,
    left: EligibleCandidate,
    right: EligibleCandidate,
    reversed_order: bool,
    invocation_id: UUID | None = None,
) -> ComparisonRecord:
    presentation = "right_first" if reversed_order else "left_first"
    first, second = (right, left) if reversed_order else (left, right)
    if judgement.winner == "left":
        winner = first.candidate_id
        status = "decided"
    elif judgement.winner == "right":
        winner = second.candidate_id
        status = "decided"
    else:
        winner = None
        status = "tie" if judgement.winner == "tie" else "abstain"
    return ComparisonRecord(
        comparison_id=uuid4(),
        left_id=left.candidate_id,
        right_id=right.candidate_id,
        left_manifest_sha256=left.manifest_sha256,
        right_manifest_sha256=right.manifest_sha256,
        presentation_order=presentation,
        status=status,
        winner_id=winner,
        reason=judgement.reason,
        cited_frame_ids=judgement.cited_frame_ids,
        invocation_id=invocation_id or uuid4(),
    )


def wins_for(records: Iterable[ComparisonRecord], candidate_id: UUID) -> float:
    wins = 0.0
    for record in records:
        if record.status == "decided":
            if record.winner_id == candidate_id:
                wins += 1.0
        elif record.status == "tie" and candidate_id in (record.left_id, record.right_id):
            wins += 0.5
    return wins


def order_candidates(
    candidates: Sequence[EligibleCandidate],
    records: Sequence[ComparisonRecord],
) -> list[UUID]:
    """Wins, then Q, then candidate id: deterministic and independent of arrival order."""
    return [
        candidate.candidate_id
        for candidate in sorted(
            candidates,
            key=lambda item: (
                -wins_for(records, item.candidate_id),
                -item.numeric_score,
                str(item.candidate_id),
            ),
        )
    ]


def rank_round(
    candidates: Sequence[EligibleCandidate],
    round_index: int,
    judge: Callable[[EligibleCandidate, EligibleCandidate, bool], PairwiseJudgement],
    *,
    prior_comparisons: int = 0,
    per_round: int = PAIRWISE_PER_ROUND,
    per_run: int = PAIRWISE_PER_RUN,
) -> RankingDecision:
    """Run the bounded tournament and build a terminal RankingDecision.

    ``judge`` receives the left/right candidates plus the presentation flag; ties and abstains are
    terminal records and never trigger repeat-until-winner calls.
    """
    by_id = {candidate.candidate_id: candidate for candidate in candidates}
    schedule = plan_pairwise(
        candidates,
        round_index=round_index,
        prior_comparisons=prior_comparisons,
        per_round=per_round,
        per_run=per_run,
    )
    records: list[ComparisonRecord] = []
    for left_id, right_id, reversed_order in schedule:
        left, right = by_id[left_id], by_id[right_id]
        judgement = judge(left, right, reversed_order)
        records.append(
            build_comparison(judgement, left=left, right=right, reversed_order=reversed_order)
        )
    ordering = order_candidates(candidates, records)
    return RankingDecision(
        round=round_index,
        eligible_candidate_ids=[candidate.candidate_id for candidate in candidates],
        hard_gate_report_ids=[candidate.hard_gate_report_id for candidate in candidates],
        numeric_scores={
            str(candidate.candidate_id): candidate.numeric_score for candidate in candidates
        },
        pairwise_comparisons=records,
        ordered_candidate_ids=ordering,
        winner_id=ordering[0] if ordering else None,
        uncertainties=[f"{len(records)} pairwise comparisons ran; ties and abstains are terminal"]
        if any(record.status in {"tie", "abstain", "error"} for record in records)
        else [],
    )


def select_children(
    decision: RankingDecision,
    proposals: Sequence[MutationProposal],
    remaining: BudgetUsage,
    *,
    max_children: int = MAX_CHILDREN_PER_ROUND,
) -> list[MutationProposal]:
    """Take up to ``max_children`` proposals whose parents are eligible, under the candidate cap."""
    eligible = set(decision.eligible_candidate_ids)
    candidates: list[MutationProposal] = []
    for proposal in proposals:
        if proposal.parent_candidate_id not in eligible:
            continue  # an ineligible (for example colliding) parent is never refined
        candidates.append(proposal)
    limit = min(max_children, int(max(0.0, remaining.candidates.remaining)))
    return candidates[:limit]


def stalled(round_scores: Sequence[float], *, threshold: float = MIN_IMPROVEMENT) -> bool:
    """True when two completed rounds improved by less than the threshold (select replay)."""
    if len(round_scores) < STALL_ROUNDS + 1:
        return False
    recent = round_scores[-(STALL_ROUNDS + 1) :]
    return all(recent[index + 1] - recent[index] < threshold for index in range(len(recent) - 1))
