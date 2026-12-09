"""Frozen Q, the bounded tournament and child selection (plan T13, offline fakes)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    InvocationContext,
    MutationProposal,
    PairwiseJudgement,
    RankingDecision,
)
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.evidence import LuminanceMetrics, NumericMetrics
from scenelab.contracts.ports import EligibleCandidate
from scenelab.contracts.runs import BudgetUsage, CapUsage
from scenelab.contracts.scene import ScenePatch
from scenelab.orchestration.ranking import (
    PAIRWISE_PER_ROUND,
    PAIRWISE_PER_RUN,
    build_comparison,
    numeric_score,
    order_candidates,
    plan_pairwise,
    quality_breakdown,
    rank_round,
    select_children,
    stalled,
)

NOW = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)


def _context() -> InvocationContext:
    return InvocationContext(
        run_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
        agent_role=AgentRole.RANKER,
        idempotency_key="rank",
        policy_version="policy_v1",
        max_output_tokens=1024,
        deadline_at=NOW + timedelta(minutes=5),
    )


def _metrics(*, exit_ratio: float | None = 4.0, near_ratio: float | None = 1.5):
    luminance = (
        LuminanceMetrics(
            measurable=True,
            mid_median=0.05,
            opening_median=0.1,
            exit_median=0.2,
            exit_mid_ratio=exit_ratio,
            near_mid_ratio=near_ratio,
            mid_pixels=1000,
            opening_pixels=1000,
            exit_pixels=1000,
        )
        if exit_ratio is not None
        else None
    )
    return NumericMetrics(
        manifest_sha256="a" * 64,
        telemetry_rows=1501,
        telemetry_finite=True,
        pipe_length_m=20.0,
        robot_max_z_m=21.0,
        goal_reached_time_s=19.5,
        wall_contact_count=0,
        max_wall_penetration_m=0.0,
        min_envelope_clearance_m=0.75,
        moving_velocity_std_m_s=0.01,
        moving_clearance_std_m=0.02,
        frame_ms_mean=1.0,
        frame_ms_p95=2.0,
        luminance=luminance,
    )


def _critique(*, scores: dict[str, int] | None = None, decision: str = "pass") -> Critique:
    return Critique(
        critic_id="critic-1",
        candidate_id=uuid.uuid4(),
        evidence_manifest_sha256="e" * 64,
        prompt_template_sha256=sha256_hex("prompt"),
        scores=scores
        or {
            "prompt_adherence": 5,
            "expected_view_robot_visibility": 3,
            "composition": 4,
            "material_plausibility": 5,
        },
        evidence_sufficiency="high",
        decision=decision,  # type: ignore[arg-type]
    )


def _eligible(score: float, candidate_id=None):  # type: ignore[no-untyped-def]
    return EligibleCandidate(
        candidate_id=candidate_id or uuid.uuid4(),
        manifest_sha256="a" * 64,
        hard_gate_report_id=uuid.uuid4(),
        numeric_score=score,
    )


def _proposal(parent_id, index: int):  # type: ignore[no-untyped-def]
    return MutationProposal(
        parent_candidate_id=parent_id,
        kind="refine",
        hypothesis=f"child {index}",
        predicted_metric="pipe_length_m",
        patches=[
            ScenePatch(op="replace", json_pointer="/lighting/entry_proxy_intensity", value=100.0)
        ],
        reason="test",
    )


def test_numeric_score_worked_example_and_unmeasurable_zero():
    critique = _critique()
    assert numeric_score(None, _metrics(), [critique]) == pytest.approx(0.875)
    breakdown = quality_breakdown(_metrics(exit_ratio=None), [critique])
    assert "lighting_contrast" in breakdown.unmeasurable
    assert breakdown.components["lighting_contrast"] == 0.0
    assert breakdown.total == pytest.approx(0.625)


def test_wall_colliding_candidate_can_never_enter_the_ordering():
    eligible = _eligible(0.9)
    with pytest.raises(ValidationError):
        RankingDecision(
            round=0,
            eligible_candidate_ids=[eligible.candidate_id],
            hard_gate_report_ids=[eligible.hard_gate_report_id],
            numeric_scores={str(eligible.candidate_id): 0.9},
            pairwise_comparisons=[],
            ordered_candidate_ids=[uuid.uuid4()],  # a colliding candidate that is not eligible
        )
    decision = rank_round(
        [eligible],
        0,
        lambda left, right, reversed_order: PairwiseJudgement(winner="tie", reason="equal"),
    )
    assert decision.ordered_candidate_ids == [eligible.candidate_id]
    proposal = _proposal(uuid.uuid4(), 0)
    budget = _budget()
    assert select_children(decision, [proposal], budget) == []


def _budget(candidates_remaining: float = 9.0) -> BudgetUsage:
    def cap(cap_value: float, remaining: float) -> CapUsage:
        return CapUsage(cap=cap_value, reserved=0.0, spent=cap_value - remaining)

    return BudgetUsage(
        candidates=cap(12, candidates_remaining),
        inference_usd=cap(10, 10),
        unity_worker_s=cap(2700, 2700),
        wall_time_s=cap(3600, 3600),
        exploration_rounds=cap(3, 3),
    )


def test_pairwise_schedule_is_bounded_and_reverses_one_pair():
    candidates = [_eligible(0.9), _eligible(0.8), _eligible(0.7)]
    schedule = plan_pairwise(candidates, round_index=0)
    assert len(schedule) == 4  # three pairs plus one reversed repeat
    assert any(reversed_order for _, _, reversed_order in schedule)
    assert len(plan_pairwise(candidates, round_index=1, prior_comparisons=15)) == 3
    assert plan_pairwise(candidates, round_index=2, prior_comparisons=PAIRWISE_PER_RUN) == []
    judged: list[tuple[uuid.UUID, uuid.UUID]] = []

    def judge(left: EligibleCandidate, right: EligibleCandidate, reversed_order: bool):
        judged.append((left.candidate_id, right.candidate_id))
        return PairwiseJudgement(winner="left", reason="closer")

    decision = rank_round(candidates, 0, judge)
    shown = {candidate.candidate_id for candidate in candidates}
    assert len(decision.pairwise_comparisons) <= PAIRWISE_PER_ROUND
    for record in decision.pairwise_comparisons:
        assert record.left_id in shown and record.right_id in shown
        assert record.winner_id in {record.left_id, record.right_id}
    assert len(judged) == len(decision.pairwise_comparisons)


def test_ties_are_terminal_and_ordering_is_deterministic():
    first = _eligible(0.5, uuid.UUID("00000000-0000-4000-8000-000000000001"))
    second = _eligible(0.5, uuid.UUID("00000000-0000-4000-8000-000000000002"))
    records = [
        build_comparison(
            PairwiseJudgement(winner="tie", reason="equal"),
            left=first,
            right=second,
            reversed_order=False,
        )
    ]
    assert records[0].status == "tie" and records[0].winner_id is None
    assert order_candidates([second, first], records) == [
        first.candidate_id,
        second.candidate_id,
    ]
    abstained = build_comparison(
        PairwiseJudgement(winner="abstain", reason="insufficient"),
        left=first,
        right=second,
        reversed_order=True,
    )
    assert abstained.status == "abstain" and abstained.winner_id is None
    assert abstained.presentation_order == "right_first"


def test_select_children_respects_caps_and_eligible_parents():
    parent = _eligible(0.9)
    decision = rank_round([parent], 0, lambda left, right, reversed_order: None)  # type: ignore[arg-type,return-value]
    proposals = [_proposal(parent.candidate_id, index) for index in range(5)]
    selected = select_children(decision, proposals, _budget(), max_children=3)
    assert len(selected) == 3
    assert select_children(decision, proposals, _budget(candidates_remaining=0)) == []


def test_stalled_rounds_select_replay():
    assert not stalled([0.5, 0.505])
    assert stalled([0.5, 0.505, 0.507])
    assert not stalled([0.5, 0.6, 0.7])


def test_ranker_agent_only_shows_the_presented_pair():
    from scenelab.agents.ranker import RankerAgent
    from tests.fakes.models import FakeModelPort

    model = FakeModelPort()
    model.always(
        AgentRole.RANKER,
        lambda payload, context: {  # type: ignore[no-untyped-def]
            "winner": "left",
            "reason": "same preference",
            "cited_frame_ids": ["chase@t0"],
        },
    )
    ranker = RankerAgent(model)
    candidates = [
        _eligible(0.9, uuid.UUID("00000000-0000-4000-8000-000000000001")),
        _eligible(0.8, uuid.UUID("00000000-0000-4000-8000-000000000002")),
        _eligible(0.7, uuid.UUID("00000000-0000-4000-8000-000000000003")),
    ]
    decision = ranker.rank_round(candidates, 0, _context())
    assert decision.winner_id is not None
    calls = model.calls_for(AgentRole.RANKER)
    assert len(calls) == len(decision.pairwise_comparisons) >= 1
    shown = {str(candidate.candidate_id) for candidate in candidates}
    for call in calls:
        for side in ("left", "right"):
            assert call.payload["input"][side]["candidate_id"] in shown
    keys = [call.context.idempotency_key for call in calls]
    assert len(set(keys)) == len(keys)


def test_siblings_share_the_parent_and_have_distinct_hashes():
    import json
    from pathlib import Path

    from scenelab.contracts.scene import apply_scene_patch, validate_scene

    repo = Path(__file__).resolve().parents[2]
    spec = validate_scene(
        json.loads((repo / "fixtures" / "scenes" / "pipe20.json").read_text(encoding="utf-8"))
    )
    parent_hash = spec.sha256()
    first = apply_scene_patch(
        spec,
        [ScenePatch(op="replace", json_pointer="/lighting/entry_proxy_intensity", value=100.0)],
    )
    second = apply_scene_patch(
        spec,
        [ScenePatch(op="replace", json_pointer="/lighting/entry_proxy_intensity", value=200.0)],
    )
    assert spec.sha256() == parent_hash
    assert first.sha256() != second.sha256()


def test_policy_caps_match_the_frozen_ranking_limits():
    from scenelab.policy import load_policy

    policy = load_policy()
    assert policy.exploration.initial_candidates == {"A": 1, "B": 1, "C": 1, "D": 3, "E": 3, "F": 3}
    assert policy.exploration.max_children_per_round == 3
    assert policy.exploration.pairwise_per_round == PAIRWISE_PER_ROUND
    assert policy.exploration.pairwise_per_run == PAIRWISE_PER_RUN
    assert policy.exploration.min_improvement == 0.02


def test_a_reversed_repeat_really_swaps_the_sides_so_a_consistent_judge_stays_consistent():
    """The repeat exists to expose order sensitivity; it must not manufacture it."""
    from scenelab.agents.ranker import RankerAgent
    from tests.fakes.models import FakeModelPort

    def judge(payload, context):  # type: ignore[no-untyped-def]
        del context
        left, right = payload["input"]["left"], payload["input"]["right"]
        winner = "left" if left["numeric_score"] >= right["numeric_score"] else "right"
        return {"winner": winner, "reason": "the higher score wins", "cited_frame_ids": []}

    model = FakeModelPort()
    model.always(AgentRole.RANKER, judge)
    strong = _eligible(0.9, uuid.UUID("00000000-0000-4000-8000-0000000000a1"))
    weak = _eligible(0.4, uuid.UUID("00000000-0000-4000-8000-0000000000a2"))
    decision = RankerAgent(model).rank_round([strong, weak], 0, _context())
    assert len(decision.pairwise_comparisons) == 2, "one pair and its reversed repeat"
    straight, repeated = decision.pairwise_comparisons
    assert straight.presentation_order == "left_first"
    assert repeated.presentation_order == "right_first"
    assert straight.winner_id == repeated.winner_id == strong.candidate_id
    shown_left = [
        c.payload["input"]["left"]["candidate_id"] for c in model.calls_for(AgentRole.RANKER)
    ]
    assert shown_left[0] != shown_left[1], "the repeat shows the other candidate on the left"
