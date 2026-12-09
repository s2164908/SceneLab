"""F-only critic ensemble and bounded meta-review (plan T14, offline fakes)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scenelab.agents.meta_review import (
    MetaReviewer,
    blocking_functional_findings,
    critic_ensemble,
    deterministic_action,
    median_scores,
    score_ranges,
    unresolved_disagreements,
)
from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    Finding,
    InvocationContext,
    PairwiseJudgement,
)
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.runs import BudgetUsage, CapUsage
from tests.fakes.critics import FakeCriticPort
from tests.fakes.models import FakeModelPort

REPO = Path(__file__).resolve().parents[2]
REAL_CAPTURE = REPO / "artifacts" / "execution-reference-r3"
NOW = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)
RUN_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
CANDIDATE_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")


class _Evidence:
    candidate_id = CANDIDATE_ID

    @staticmethod
    def sha256() -> str:
        return "e" * 64


class _Goal:
    pass


def _context(key: str = "meta") -> InvocationContext:
    return InvocationContext(
        run_id=RUN_ID,
        agent_role=AgentRole.META_REVIEW,
        idempotency_key=key,
        policy_version="policy_v1",
        max_output_tokens=2048,
        deadline_at=NOW + timedelta(minutes=5),
    )


def _budget(*, candidates: float = 9.0, inference: float = 5.0) -> BudgetUsage:
    def cap(cap_value: float, remaining: float) -> CapUsage:
        return CapUsage(cap=cap_value, reserved=0.0, spent=cap_value - remaining)

    return BudgetUsage(
        candidates=cap(12, candidates),
        inference_usd=cap(10, inference),
        unity_worker_s=cap(2700, 2700),
        wall_time_s=cap(3600, 3600),
        exploration_rounds=cap(3, 3),
    )


def _visual_critique(score: int, critic_id: str, *, decision: str = "pass") -> Critique:
    return Critique(
        critic_id=critic_id,
        candidate_id=CANDIDATE_ID,
        evidence_manifest_sha256="e" * 64,
        prompt_template_sha256=sha256_hex("vision"),
        scores={
            "prompt_adherence": score,
            "expected_view_robot_visibility": score,
            "composition": score,
            "material_plausibility": score,
        },
        evidence_sufficiency="high",
        decision=decision,  # type: ignore[arg-type]
    )


def _functional_critique(*, blocking: bool = False) -> Critique:
    findings = (
        [
            Finding(
                finding_id="f-wall-contact",
                severity="blocking",
                claim="the wall contact count is non-zero",
                evidence_refs=["metric:wall_contact_count"],
                metric="wall_contact_count",
                observed=1,
                expected=0,
                confidence="high",
            )
        ]
        if blocking
        else []
    )
    return Critique(
        critic_id="functional-1",
        candidate_id=CANDIDATE_ID,
        evidence_manifest_sha256="e" * 64,
        prompt_template_sha256=sha256_hex("functional"),
        findings=findings,
        scores={},
        evidence_sufficiency="high",
        decision="fail" if blocking else "pass",
    )


def test_ensemble_runs_three_trajectories_and_one_functional_critic():
    vision = FakeCriticPort("vision")
    vision.script(
        CANDIDATE_ID,
        lambda evidence, context: _visual_critique(
            3 + int(context.idempotency_key.rsplit("-", 1)[-1]), context.idempotency_key
        ),
    )
    functional = FakeCriticPort("functional")
    functional.script(CANDIDATE_ID, _functional_critique())
    critiques = critic_ensemble(vision, functional, _Goal(), _Evidence(), _context())
    assert len(critiques) == 4
    assert len(vision.calls) == 3
    assert len(functional.calls) == 1
    keys = [call[2].idempotency_key for call in vision.calls]
    assert len(set(keys)) == 3
    assert all(call[1] is not None for call in vision.calls)  # same evidence object
    medians = median_scores(critiques)
    assert medians["prompt_adherence"] in {3.0, 4.0}
    ranges = score_ranges(critiques)
    assert ranges["prompt_adherence"] >= 1


def test_blocking_functional_failure_blocks_despite_three_positive_visuals():
    visuals = [_visual_critique(5, f"vision-{index}") for index in range(3)]
    functional = _functional_critique(blocking=True)
    critiques = [*visuals, functional]
    assert blocking_functional_findings(critiques) == ["finding:f-wall-contact"]
    assert (
        deterministic_action(
            blocking=blocking_functional_findings(critiques),
            disagreements=unresolved_disagreements(critiques),
            round_scores=(),
            budget=_budget(),
        )
        == "redirect"
    )


def test_visual_dissent_is_recorded_and_blocks_acceptance():
    critiques = [
        _visual_critique(5, "vision-a"),
        _visual_critique(3, "vision-b"),
        _visual_critique(5, "vision-c"),
    ]
    disagreements = unresolved_disagreements(critiques)
    assert any("score_range:prompt_adherence=2" in item for item in disagreements)
    assert (
        deterministic_action(
            blocking=(),
            disagreements=disagreements,
            round_scores=(),
            budget=_budget(),
        )
        == "continue"
    )
    abstaining = [_visual_critique(4, "vision-abstain", decision="abstain")]
    assert any("abstain" in item for item in unresolved_disagreements(abstaining))


def test_deliberately_conflicting_critiques_on_a_real_recorded_bundle():
    """The T14 canary: dissent handling bound to a real capture's manifest and frame ids.

    Deliberately conflicting critiques (a pass, a fail with a cited finding and an abstention) are
    attached to the committed real capture, so the ensemble's dissent detection runs against real
    evidence identity rather than a synthetic hash.  The critiques are constructed on purpose: a
    live model cannot be asked to disagree reliably, so the deterministic half is what is exercised.
    """
    from scenelab.contracts.evidence import EvidenceManifest

    manifest = EvidenceManifest.model_validate(
        json.loads((REAL_CAPTURE / "manifest.json").read_text(encoding="utf-8"))
    )
    real_frames = {frame.frame_id for frame in manifest.frames}
    assert {"chase@t0", "exterior_fixed@t20"} <= real_frames
    for name in ("chase_t0.png", "exterior_fixed_t20.png"):
        assert (REAL_CAPTURE / "frames" / name).is_file()
    manifest_sha256 = manifest.sha256()
    passing = _visual_critique(5, "vision-pass").model_copy(
        update={"evidence_manifest_sha256": manifest_sha256}
    )
    failing = _visual_critique(2, "vision-fail", decision="fail").model_copy(
        update={
            "evidence_manifest_sha256": manifest_sha256,
            "findings": [
                Finding(
                    finding_id="f-real-crop",
                    severity="major",
                    claim="the exterior frame crops the pipe mouth against the bottom edge",
                    evidence_refs=["frame:exterior_fixed@t20"],
                    metric="composition",
                    observed=2,
                    expected=">= 3",
                    confidence="high",
                )
            ],
        }
    )
    abstaining = _visual_critique(4, "vision-abstain", decision="abstain").model_copy(
        update={"evidence_manifest_sha256": manifest_sha256}
    )
    critiques = [passing, failing, abstaining]
    assert {critique.evidence_manifest_sha256 for critique in critiques} == {manifest_sha256}
    disagreements = unresolved_disagreements(critiques)
    assert any("score_range:prompt_adherence=3" in item for item in disagreements)
    assert any("vision-fail:fail" in item for item in disagreements)
    assert any("vision-abstain:abstain" in item for item in disagreements)
    assert (
        deterministic_action(
            blocking=blocking_functional_findings(critiques),
            disagreements=disagreements,
            round_scores=(),
            budget=_budget(),
        )
        == "continue"
    )


def test_stall_and_budget_policy():
    assert (
        deterministic_action(
            blocking=(), disagreements=(), round_scores=(0.5, 0.501, 0.502), budget=_budget()
        )
        == "replay"
    )
    assert (
        deterministic_action(
            blocking=(), disagreements=(), round_scores=(), budget=_budget(candidates=0)
        )
        == "stop"
    )
    assert (
        deterministic_action(
            blocking=(), disagreements=(), round_scores=(), budget=_budget(inference=0)
        )
        == "stop"
    )


def test_meta_reviewer_clamps_model_actions_and_records_dissent():
    model = FakeModelPort()
    model.always(
        AgentRole.META_REVIEW,
        {"run_id": str(RUN_ID), "round": 2, "action": "continue", "reason": "looks fine"},
    )
    reviewer = MetaReviewer(model)
    critiques = [_visual_critique(5, "vision-a"), _visual_critique(3, "vision-b")]
    overridden = reviewer.review(
        run_id=RUN_ID,
        round=2,
        goal=_Goal(),
        critiques=critiques,
        rankings=[],
        budget=_budget(),
        context=_context(),
        round_scores=(0.5, 0.501, 0.502),
    )
    assert overridden.action == "replay"  # policy override of a stalled run
    assert "policy override" in overridden.reason
    assert overridden.unresolved_disagreements

    model_stop = FakeModelPort()
    model_stop.always(
        AgentRole.META_REVIEW,
        {"run_id": str(RUN_ID), "round": 1, "action": "stop", "reason": "give up"},
    )
    kept = MetaReviewer(model_stop).review(
        run_id=RUN_ID,
        round=1,
        goal=_Goal(),
        critiques=[_visual_critique(5, "vision-a")],
        rankings=[],
        budget=_budget(),
        context=_context(),
        round_scores=(),
    )
    assert kept.action == "stop"  # a stricter model action is never relaxed


def test_meta_reviewer_falls_back_when_the_model_output_is_invalid():
    model = FakeModelPort()
    model.always(AgentRole.META_REVIEW, {"not": "a decision"})
    decision = MetaReviewer(model).review(
        run_id=RUN_ID,
        round=0,
        goal=_Goal(),
        critiques=[_functional_critique(blocking=True)],
        rankings=[],
        budget=_budget(),
        context=_context(),
    )
    assert decision.action == "redirect"
    assert "deterministic fallback" in decision.reason


_ = PairwiseJudgement
