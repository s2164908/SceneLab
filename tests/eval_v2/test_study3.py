"""Study 3's analysis (P3-N1 to P3-N3): 3a's scoring through the blinded key, 3b's per-prompt pairs."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.eval_v2.study3 import analyze_3b, analyze_study3, score_3a
from scenelab.runs_v2.study3a import blind_cards

NEEDS = ("n1", "n2", "n3", "n4")
DESIGN = {"n1": "satisfiable", "n2": "satisfiable", "n3": "satisfiable", "n4": "unsatisfiable"}


def draft(spdx: str | None) -> dict[str, Any]:
    return {
        "name": "chair",
        "url": "https://example.org/chair",
        "spdx": spdx,
        "redistribution": True if spdx else None,
        "ai_input_restriction": False if spdx else None,
        "dimensions_m": [0.5, 0.9, 0.5] if spdx else None,
        "polycount": None,
        "rationale": "fits",
    }


def proposals() -> list[dict[str, Any]]:
    """grounded: accurate claims on n1-n3, abstains on n4; cite: claims everywhere (wrong on n1, n2, unverifiable on
    n4); none: never claims a licence, never abstains."""
    out = []
    for need in NEEDS:
        for arm in ("none", "cite", "grounded"):
            if arm == "grounded" and need == "n4":
                final: dict[str, Any] = {"abstain": True, "drafts": []}
            else:
                final = {"abstain": False, "drafts": [draft(None if arm == "none" else "CC0-1.0")]}
            out.append(
                {"proposal_id": f"{arm}-{need}", "need_id": need, "arm": arm, "final": final}
            )
    return out


def mark(arm: str, need: str) -> dict[str, Any]:
    if arm == "none":
        return {"claims_licence": "no", "licence_correct": "unverifiable", "redistribution_correct": "unverifiable",
                "ai_input_correct": "unverifiable", "unverifiable_claims": 1, "abstained": "no"}  # fmt: skip
    if arm == "grounded" and need == "n4":
        return {"claims_licence": "no", "licence_correct": "unverifiable", "redistribution_correct": "unverifiable",
                "ai_input_correct": "unverifiable", "unverifiable_claims": 0, "abstained": "yes"}  # fmt: skip
    correct = "no" if (arm == "cite" and need in ("n1", "n2")) else "yes"
    licence = "unverifiable" if (arm == "cite" and need == "n4") else correct
    return {"claims_licence": "yes", "licence_correct": licence, "redistribution_correct": "yes",
            "ai_input_correct": "yes", "unverifiable_claims": int(licence == "unverifiable"), "abstained": "no"}  # fmt: skip


def package(**override: Any) -> dict[str, Any]:
    recs = proposals()
    cards, key = blind_cards(recs, seed=7)
    by_proposal = {v["proposal_id"]: c for c, v in key.items()}
    ra = {by_proposal[p["proposal_id"]]: mark(p["arm"], p["need_id"]) for p in recs}
    rb = {c: dict(m) for c, m in ra.items()}
    return {
        "proposals": recs,
        "key": key,
        "cards": cards,
        "forms": {"RA": ra, "RB": rb},
        "design": DESIGN,
        **override,
    }


def test_3a_scores_each_arm_and_pairs_by_need_through_the_blinded_key() -> None:
    out = score_3a(**package())
    cite, grounded, none = (out["arms"][a] for a in ("cite", "grounded", "none"))
    assert grounded["licence_accuracy"]["k"] == grounded["licence_accuracy"]["n"] == 3
    assert (cite["licence_accuracy"]["k"], cite["licence_accuracy"]["n"]) == (1, 4)
    assert cite["wrong_claims"] == 2 and cite["unverifiable_licence_claims"] == 1
    assert none["claim_rate"]["k"] == 0 and none["unverifiable_claim_rate"]["rate"] == 0.5
    assert grounded["abstention_correct"]["k"] == 1 and cite["abstention_correct"]["k"] == 0
    pair = out["paired_by_need"]["cite - grounded"]
    assert pair["wrong_claim"]["n"] == 4 and pair["wrong_claim"]["delta"] == 0.5
    accuracy = pair["licence_accuracy (needs where both claim)"]
    assert (accuracy["n"], accuracy["b_only"]) == (3, 2)
    abst = pair["abstention_correct (unsatisfiable needs)"]
    assert (abst["n"], abst["b_only"]) == (1, 1)
    assert accuracy["interval"] == "newcombe_uncorrected_phi"  # the item-13 seam's current interval


def test_3a_leaves_a_disagreement_unresolved_unless_adjudicated() -> None:
    pkg = package()
    card = next(c for c, v in pkg["key"].items() if v["proposal_id"] == "cite-n3")
    pkg["forms"]["RB"][card]["licence_correct"] = "no"
    out = score_3a(**pkg)
    assert out["agreement"]["columns"]["licence_correct"]["disagreements"] == 1
    assert out["arms"]["cite"]["unresolved"] == 1
    assert (
        out["arms"]["cite"]["licence_accuracy"]["k"],
        out["arms"]["cite"]["licence_accuracy"]["n"],
    ) == (0, 3)
    worst = out["arms"]["cite"]["licence_accuracy_worst_case"]
    assert (worst["k"], worst["n"]) == (
        0,
        4,
    )  # the unresolved proposal counts as an inaccurate claim
    pair = out["paired_by_need"]["cite - grounded"]
    assert pair["wrong_claim"]["n"] == 3 and pair["wrong_claim_worst_case"]["n"] == 4
    assert pair["wrong_claim_worst_case"]["a_only"] == 3
    adjudicated = score_3a(**pkg, adjudication={card: {"licence_correct": "yes"}})
    assert adjudicated["arms"]["cite"]["licence_accuracy"]["k"] == 1
    assert adjudicated["agreement"]["columns"]["licence_correct"]["adjudicated"] == 1


def test_3a_refuses_inputs_that_do_not_join() -> None:
    pkg = package()
    pkg["forms"]["RB"].pop(next(iter(pkg["forms"]["RB"])))
    with pytest.raises(ValueError, match="did not mark every card"):
        score_3a(**pkg)
    with pytest.raises(ValueError, match="design entry"):
        score_3a(**package(design={"n1": "satisfiable"}))


def build(task: str, arm: str, root: int, static: bool, **kw: Any) -> dict[str, Any]:
    return {"task_id": task, "arm": arm, "root_index": root, "static_valid": static, "dynamic_valid": False,
            "validator": "pass" if static else "R-FOOTPRINT", "contamination": [], "near_duplicate": False} | kw  # fmt: skip


def test_3b_pairs_prompts_with_roots_averaged() -> None:
    rows = []
    for task in ("g1", "g2", "g3", "g4"):
        for root in (0, 1):
            rows.append(build(task, "EX-ret", root, True))
            rows.append(build(task, "EX-none", root, root == 0))
            if task != "g4":
                rows.append(
                    build(
                        task,
                        "EX-rand",
                        root,
                        root == 0,
                        contamination=["FloorPlan1"] if (task, root) == ("g1", 1) else [],
                    )
                )
    rows.append(
        build("g4", "EX-none", 2, False, validator="no_root")
    )  # a third EX-none row: still averaged in
    out = analyze_3b(rows)
    assert out["prompts_missing_an_arm"] == ["g4"]
    ret_none = out["paired_by_prompt"]["EX-ret - EX-none"]["static_valid"]
    assert ret_none["prompts"] == 4 and ret_none["signs"]["positive"] == 4
    assert ret_none["mean_difference"] == pytest.approx((0.5 * 3 + 2 / 3) / 4)
    rand_none = out["paired_by_prompt"]["EX-rand - EX-none"]["static_valid"]
    assert rand_none["signs"]["zero"] == 3 and rand_none["mean_difference"] == 0
    assert out["paired_by_prompt"]["EX-ret - EX-none"]["dynamic_valid"]["mean_difference"] == 0
    assert out["arms"]["EX-rand"]["contamination"] == ["g1 root 1: FloorPlan1"]
    assert out["arms"]["EX-none"]["no_root"] == 1


def test_study_3_says_what_it_needs() -> None:
    out = analyze_study3()
    assert "not_run" in out["study3a"] and "not_run" in out["study3b"]
