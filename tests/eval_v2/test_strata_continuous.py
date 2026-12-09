"""06 §6.1's methods by stratum size and its continuous-metric statistics (``eval_v2.strata``; the review's N2 and N3),
the exact Wilcoxon signed-rank test (``stats.wilcoxon_signed_rank``) and the paired Bayesian P(delta > 0) on the
secondary binary contrasts (the review's N1)."""

from __future__ import annotations

import pytest

from scenelab.eval_v2.stats import wilcoxon_signed_rank
from scenelab.eval_v2.strata import stratum
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import G, R, campaign
from tests.eval_v2.test_sensitivities import analysis
from tests.runs_v2.test_record import edit


def test_wilcoxon_is_exact_with_zeros_dropped_and_ties_at_midranks() -> None:
    assert wilcoxon_signed_rank([1, 2, 3, 4, 5])["p_value"] == pytest.approx(2 / 32)
    # n = 8, W- = 2: P(W <= 2) = 3/256 each side
    out = wilcoxon_signed_rank([1, -2, 3, 4, 5, 6, 7, 8])
    assert out["w_plus"] == 34 and out["p_value"] == pytest.approx(6 / 256)
    # |d| = 1, 1, 1, 1, 2 at midranks 2.5 x 4 and 5; the zero is dropped; 10 of 32 sign flips are as extreme
    ties = wilcoxon_signed_rank([1, 1, 1, -1, 2, 0])
    assert ties == {"n": 5, "zeros": 1, "w_plus": 12.5, "p_value": pytest.approx(10 / 32)}
    assert wilcoxon_signed_rank([0, 0])["p_value"] == 1.0
    assert wilcoxon_signed_rank([-1, -2, -3, -4, -5]) == wilcoxon_signed_rank([1, 2, 3, 4, 5]) | {
        "w_plus": 0.0
    }


def test_the_stratum_method_follows_its_size() -> None:
    def blocks(k: int, n: int) -> tuple[dict[str, int], dict[str, int]]:
        return {f"b{i}": int(i < k) for i in range(n)}, dict.fromkeys(
            (f"b{i}" for i in range(n)), 0
        )

    big = stratum(*blocks(6, 9))
    assert big["method"].startswith("whole-block bootstrap") and big["sign"] == "6:0"
    assert big["ci90_bootstrap"][0] <= big["delta"] <= big["ci90_bootstrap"][1]
    mid = stratum(*blocks(3, 6))
    assert mid["method"] == "k/n per cell and the sign count" and "delta" not in mid
    small = stratum(*blocks(2, 4))
    assert small["method"] == "descriptive" and small["blocks"]["b0"] == [1, 0]


def test_the_strata_section_by_family_track_robot_and_lintability() -> None:
    out = analysis(campaign())["strata"]
    c1 = out["c1_family_robot"]["apartment_v1/G/jackal"]
    assert c1["n"] == len(G) and c1["method"] == "k/n per cell and the sign count"
    assert c1["sign_vs_pooled"] == "same"
    c2 = out["c2_family_track_robot"]
    assert set(c2) == {"apartment_v1/G/jackal", "apartment_v1/R/jackal"}
    assert c2["apartment_v1/R/jackal"]["method"] == "descriptive"  # four Track R blocks
    assert out["c2_track_r_lintability"]["EMERGENT"]["n"] == len(R)
    assert out["h_t_lintability"]["EMERGENT"]["k_a"] == len(R)


def _tokens(rec: RunRecordV2, tokens: int) -> RunRecordV2:
    calls = [{"seq": i, "input_tokens": tokens, "output_tokens": 0, "usd": "0"} for i in range(2)]
    return edit(rec, calls=calls)


def test_continuous_metrics_pair_each_cell_with_ma() -> None:
    runs = [
        _tokens(r, 500 if r.cell == "MA" else 100 * (1 + G.index(r.task_id)))
        if r.track == "G" and r.cell in ("MA", "MA-static")
        else r
        for r in campaign()
    ]
    out = analysis(runs)["continuous_metrics"]
    tokens = out["ma_vs_cell"]["MA-static"]["tokens"]
    # MA 1,000 tokens per block; MA-static 200 to 1,200: differences 800, 600, 400, 200, 0, -200
    assert tokens["n"] == len(G) and tokens["median_ma_minus_cell"] == 300
    assert tokens["wilcoxon"]["zeros"] == 1 and tokens["wilcoxon"]["n"] == 5
    assert tokens["cliffs_delta"] == pytest.approx(
        (24 - 6) / 36
    )  # 4 wins, 1 tie, 1 loss for each MA value
    same = out["ma_vs_cell"]["S*-struct"]["worker_minutes"]
    assert same["wilcoxon"]["p_value"] == 1.0 and same["cliffs_delta"] == 0.0
    assert out["ma_vs_cell"]["MA-static"]["t_first_s"] == {"n": 0}  # no dynamic violation anywhere
    assert "descriptive" in out["reading"]


def test_the_secondary_binary_contrasts_carry_the_paired_bayesian_estimate() -> None:
    out = analysis(campaign())
    h_w = out["secondary"]["h_w"][
        "pooled"
    ]  # S*-struct and S* fail alike everywhere: nothing discordant
    assert (
        0.4 < h_w["p_delta_positive"] < 0.6 and "Dirichlet(1, 1, 1, 1)" in out["secondary"]["bayes"]
    )
    hs = out["secondary"]["h_s"]["final_ma_minus_b3"]
    assert hs["n"] == 0 and hs["p_delta_positive"] is None  # no B3 run in this campaign
