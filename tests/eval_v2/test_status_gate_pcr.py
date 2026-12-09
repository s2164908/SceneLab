"""C2's status under a shortfall (07 §9.2), the family-2 gate's flags (06 §5.4; no defaults) and PC-R as 01 defines it
(``confirmatory.evaluate``, ``status_thresholds``, ``positive_control``; the review's N8, D3 and N7)."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.eval_v2.confirmatory import (
    BlockOutcomes,
    evaluate,
    positive_control,
    status_thresholds,
)
from tests.eval_v2.test_analyze import GATES, LINT, NO_CHECK, c1, campaign
from tests.eval_v2.test_stats_and_readings import outcomes

FLAGS = {"open_family2_on_c2_alone": True, "open_family2_on_c1_alone": True}


def run(o: BlockOutcomes, c1_status: str, c2_status: str, **kw: Any) -> Any:
    args: dict[str, Any] = {
        "c1_status": c1_status,
        "c2_status": c2_status,
        "manipulation_check_passed": True,
        "pcr_positive": True,
        **FLAGS,
    }
    return evaluate(o, **(args | kw))


# C1 6:0 (p = 2/64 = 0.031: rejects at 0.05, not at Holm's 0.025); C2 on its own a null.
C1_ONLY = outcomes([1] * 6 + [0] * 26, [0] * 32, [1] * 16, [1] * 6 + [0] * 26, [1] * 16)
# Both far ahead for MA, same sign in both tracks.
BOTH = outcomes([1] * 32, [0] * 10 + [1] * 22, [1] * 16, [0] * 10 + [1] * 22, [0] * 6 + [1] * 10)


def test_a_demoted_c2_leaves_c1_alone_at_005_where_holm_would_not_reject() -> None:
    assert run(C1_ONLY, "confirmatory", "confirmatory").rejected == {"C1": False, "C2": False}
    res = run(C1_ONLY, "confirmatory", "estimation")
    assert res.c1.p_value == pytest.approx(2 / 64) and res.rejected == {"C1": True, "C2": False}
    assert res.c2_status == "estimation"
    assert res.readings[1] == (
        "C2 demoted under a shortfall (07 §9.2): estimate and 95% CI only; C1 tested alone at alpha 0.05"
    )
    # a demoted C2 never reads as equivalence, a tax or a claim, whatever its interval
    assert not any(r.startswith("C2:") for r in res.readings)


def test_both_demoted_test_nothing_and_close_family_2() -> None:
    res = run(BOTH, "estimation", "estimation")
    assert res.rejected == {"C1": False, "C2": False} and not res.family2_opened
    assert res.readings[0] == "C1 demoted before the data: estimate and 95% CI only"
    assert res.readings[1] == "C2 demoted under a shortfall (07 §9.2): estimate and 95% CI only"


def test_the_family_2_flags_decide_the_gate_after_either_demotion() -> None:
    # C1 demoted, C2 confirmed
    assert run(BOTH, "estimation", "confirmatory").family2_opened
    closed = run(BOTH, "estimation", "confirmatory", open_family2_on_c2_alone=False)
    assert not closed.family2_opened and not any(closed.family2_rejected.values())
    # C2 demoted, C1 confirmed
    assert run(BOTH, "confirmatory", "estimation").family2_opened
    assert not run(
        BOTH, "confirmatory", "estimation", open_family2_on_c1_alone=False
    ).family2_opened
    # with both confirmatory the flags play no part
    both = run(BOTH, "confirmatory", "confirmatory", **dict.fromkeys(FLAGS, False))
    assert both.family2_opened and both.family2_gate["open_family2_on_c2_alone"] is False
    assert both.family2_gate["h_t_outcome"] == "DVC"


def test_the_statuses_and_flags_have_no_defaults() -> None:
    with pytest.raises(TypeError):
        evaluate(  # type: ignore[call-arg]
            BOTH, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=True
        )


def test_the_block_minimums_are_reported_beside_the_statuses() -> None:
    out = status_thresholds(BOTH)
    assert out["C1"] == {"track_g_blocks": 32, "minimum": 24, "met": True}
    assert out["C2"] == {"study1_blocks": 48, "minimum": 40, "met": True}
    small = status_thresholds(outcomes([1] * 20, [0] * 20, [1] * 16, [1] * 20, [1] * 16))
    assert small["C1"]["met"] is False and small["C2"]["met"] is False


# --- PC-R ---------------------------------------------------------------------------------------------------------
CLASSES = ["EMERGENT"] * 6 + ["LINT-geom"] * 5 + ["LINT-spec"] * 3 + ["VIS-0"] * 2


def track_r(ma: list[int], static: list[int]) -> BlockOutcomes:
    blocks = [f"R{i:02d}" for i in range(16)]
    return BlockOutcomes(
        dvc={
            "MA": dict(zip(blocks, ma, strict=True)),
            "MA-static": dict(zip(blocks, static, strict=True)),
        },
        track=dict.fromkeys(blocks, "R"),  # type: ignore[arg-type]
        lint_class=dict(zip(blocks, CLASSES, strict=True)),
    )


def test_pcr_is_positive_when_ma_leads_on_lint_and_emergent_and_vis0_is_descriptive() -> None:
    # 7 of the 14 LINT and EMERGENT blocks favour MA, none MA-static: 7:0, p = 2/128
    out = positive_control(track_r([1] * 16, [0] * 7 + [1] * 9), outcome="DVC")
    assert (
        out["positive"] is True and out["expected"]["sign"] == "7:0" and out["expected"]["n"] == 14
    )
    assert out["by_class"]["EMERGENT"]["method"] == "k/n per cell and the sign count"
    assert out["by_class"]["LINT-spec"]["method"] == "descriptive"
    assert out["by_class"]["VIS-0"] == {
        "n": 2,
        "ma_k": 2,
        "ma_static_k": 2,
        "sign": "0:0",
        "method": "descriptive",
    }
    assert out["vis0"]["disagreeing"] == []


def test_pcr_fails_without_a_difference_and_a_vis0_disagreement_is_listed_not_decided() -> None:
    weak = positive_control(track_r([1] * 16, [0] * 3 + [1] * 13), outcome="DVC")  # 3:0
    assert weak.get("positive") is False and weak["decision"].startswith("fails")
    flagged = positive_control(track_r([1] * 15 + [0], [0] * 7 + [1] * 9), outcome="DVC")
    assert flagged["positive"] is True and flagged["vis0"]["disagreeing"] == ["R15"]
    reversed_ = positive_control(track_r([0] * 7 + [1] * 9, [1] * 16), outcome="DVC")
    assert reversed_["positive"] is False  # MA-static ahead is not a positive control


def test_pcr_with_four_or_fewer_expected_blocks_is_undecided_and_without_track_r_not_run() -> None:
    blocks = ["R0", "R1", "R2", "R3", "R4"]
    small = BlockOutcomes(
        dvc={"MA": dict.fromkeys(blocks, 1), "MA-static": dict.fromkeys(blocks, 0)},
        track=dict.fromkeys(blocks, "R"),  # type: ignore[arg-type]
        lint_class=dict(zip(blocks, ["EMERGENT"] * 4 + ["VIS-0"], strict=True)),
    )
    assert positive_control(small, outcome="DVC")["positive"] is None
    no_r = BlockOutcomes(dvc={"MA": {"G0": 1}, "MA-static": {"G0": 0}}, track={"G0": "G"})
    assert positive_control(no_r, outcome="DVC")["decision"].startswith("not run")
    unlabelled = BlockOutcomes(dvc=small.dvc, track=small.track)
    with pytest.raises(ValueError, match="without a lintability class"):
        positive_control(unlabelled, outcome="DVC")


def test_the_analysis_computes_pcr_records_the_gate_and_the_statuses() -> None:
    from scenelab.eval_v2.analyze import analyze_stage3

    runs = campaign()  # MA-static runs on Track G only here: PC-R is not run
    out = analyze_stage3(
        runs,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        derived=c1(runs),
        **(GATES | {"c2_status": "estimation", "open_family2_on_c1_alone": False}),
        **NO_CHECK,
    )
    conf = out["confirmatory"]
    assert conf["c2_status"] == "estimation" and conf["c2"]["holm_p"] is None
    assert conf["c1"]["holm_p"] == conf["c1"]["p_value"]  # alone at 0.05: no adjustment
    assert conf["family2_gate"]["open_family2_on_c1_alone"] is False and not conf["family2_opened"]
    assert conf["pc_r"]["positive"] is None and conf["status_thresholds"]["C2"]["met"] is False
    rows = {r["cell"]: r for r in out["table1"]}
    assert (
        rows["MA-static"]["holm_p"] == conf["c1"]["p_value"] and rows["S*-struct"]["holm_p"] is None
    )


def test_a_campaign_without_track_g_is_refused_clearly_not_a_key_error() -> None:
    """The dry run on smoke 2 (Track R only) crashed with ``KeyError: 'MA-static'``: a cell with no outcome at all
    and no block to compare is now an empty contrast, and the confirmatory tests refuse a missing track by name."""
    from scenelab.eval_v2.confirmatory import contrast

    r_only = BlockOutcomes(
        dvc={"MA": {"R0": 1}, "S*-struct": {"R0": 0}},
        track={"R0": "R"},
        lint_class={"R0": "EMERGENT"},
    )
    assert contrast("C1", r_only, "MA", "MA-static", r_only.blocks("G")).paired.n == 0
    with pytest.raises(ValueError, match="C1: no Track G block to test"):
        run(r_only, "confirmatory", "confirmatory")
