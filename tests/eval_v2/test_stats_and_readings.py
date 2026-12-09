"""S3-B20 (statistics core): the plan's published numbers regenerate from this code (06 §6.1 and §6.2,
spine v2 S10.4), and the confirmatory readings follow the 06 §5.3 table."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.eval_v2.confirmatory import BlockOutcomes, contrast, evaluate
from scenelab.eval_v2.stats import (
    Paired,
    bayes_p_positive,
    bootstrap_delta,
    cliffs_delta,
    cohens_kappa,
    detectable_split,
    holm,
    newcombe,
    paired,
    power_holm,
    power_single,
    sign_p,
    wilson,
)


def test_detectable_splits_match_06_6_1() -> None:
    step1 = [f"{detectable_split(b, 0.025)}:{b}" for b in range(8)]
    step2 = [f"{detectable_split(b, 0.05)}:{b}" for b in range(8)]
    assert step1 == ["7:0", "9:1", "11:2", "13:3", "15:4", "17:5", "18:6", "20:7"]
    assert step2 == ["6:0", "8:1", "10:2", "12:3", "13:4", "15:5", "17:6", "18:7"]


@pytest.mark.parametrize(
    ("n1", "n2", "expected"),
    [((32), (48), (0.73, 0.81)), ((40), (56), (0.85, 0.88)), ((24), (40), (0.53, 0.69))],
)
def test_holm_power_matches_06_6_2(n1: int, n2: int, expected: tuple[float, float]) -> None:
    got = power_holm(n1, 0.30, n2, 0.25, 0.05)
    assert tuple(round(x, 2) for x in got) == expected


def test_c2_alone_power_matches_06_6_2() -> None:
    assert round(power_single(48, 0.25, 0.05, 0.05), 2) == 0.84
    assert round(power_single(48, 0.25, 0.10, 0.05), 2) == 0.70


@pytest.mark.parametrize(
    ("n", "pd", "half"),
    [
        (40, 0.2, 0.129),
        (40, 0.3, 0.159),
        (48, 0.2, 0.114),
        (48, 0.3, 0.150),
        (56, 0.2, 0.110),
        (56, 0.3, 0.138),
    ],
)
def test_newcombe_half_widths_match_06_6_2(n: int, pd: float, half: float) -> None:
    b, c = round(n * (pd / 2 + 0.05)), round(n * (pd / 2 - 0.05))
    a = round((n - b - c) * 0.5)
    d = n - a - b - c
    lo, hi = newcombe(Paired(a, b, c, d))
    assert round((hi - lo) / 2, 3) == half


def test_sign_test_and_holm() -> None:
    assert sign_p(0, 0) == 1.0 and sign_p(3, 3) == 1.0
    assert sign_p(7, 0) == pytest.approx(2 / 128)
    assert holm({"C1": 0.02, "C2": 0.04}) == {"C1": True, "C2": True}
    assert holm({"C1": 0.03, "C2": 0.04}) == {"C1": False, "C2": False}
    assert holm({"C1": 0.001, "C2": 0.06}) == {"C1": True, "C2": False}


def test_wilson_and_small_stats() -> None:
    lo, hi = wilson(9, 18)
    assert lo < 0.5 < hi and round(hi - lo, 2) == 0.42  # about +/-0.2 at n = 18 (06 §5.2)
    assert wilson(0, 0) == (0.0, 1.0)
    assert cliffs_delta([3, 4], [1, 2]) == 1.0 and cliffs_delta([1], [1]) == 0.0
    assert cohens_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == 1.0
    assert cohens_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]) == 0.0


def test_bayes_and_bootstrap_are_seeded() -> None:
    p = Paired(10, 8, 1, 5)
    assert bayes_p_positive(p) == bayes_p_positive(p) > 0.95
    a = {f"b{i}": 1 for i in range(10)}
    b = {f"b{i}": int(i < 4) for i in range(10)}
    lo, hi = bootstrap_delta(a, b)
    assert (lo, hi) == bootstrap_delta(a, b) and 0 < lo <= 0.6 <= hi


def test_pairing_is_by_block() -> None:
    p = paired({"x": 1, "y": 0, "z": 1}, {"x": 0, "y": 0, "w": 1})
    assert (p.both, p.a_only, p.b_only, p.neither) == (0, 1, 0, 1)
    with pytest.raises(ValueError):
        paired({"x": 2}, {"x": 0})
    with pytest.raises(ValueError):  # not truncated to 0
        paired({"x": 0.9}, {"x": 0})  # type: ignore[dict-item]


# --- readings ----------------------------------------------------------------------------------------
GATES: dict[str, Any] = {
    "c2_status": "confirmatory",
    "open_family2_on_c2_alone": True,
    "open_family2_on_c1_alone": True,
}  # no defaults: every caller passes C2's status and the family-2 flags


def outcomes(
    ma_g: list[int], static_g: list[int], ma_r: list[int], struct_g: list[int], struct_r: list[int]
) -> BlockOutcomes:
    g = [f"G{i:02d}" for i in range(len(ma_g))]
    r = [f"R{i:02d}" for i in range(len(ma_r))]
    dvc = {
        "MA": {**dict(zip(g, ma_g, strict=True)), **dict(zip(r, ma_r, strict=True))},
        "MA-static": dict(zip(g, static_g, strict=True)),
        "S*-struct": {**dict(zip(g, struct_g, strict=True)), **dict(zip(r, struct_r, strict=True))},
        "MA-verdict": dict(zip(r, struct_r, strict=True)),
        "S*": {**dict(zip(g, struct_g, strict=True)), **dict(zip(r, struct_r, strict=True))},
    }
    track = {**dict.fromkeys(g, "G"), **dict.fromkeys(r, "R")}
    # 06 §5.4: H-T runs on the 14 non-VIS-0 Track R blocks, so two of the 16 are VIS-0.
    lint = {b: ("VIS-0" if i >= len(r) - 2 else "VIS-1") for i, b in enumerate(r)}
    return BlockOutcomes(dvc=dvc, track=track, lint_class=lint)  # type: ignore[arg-type]


def test_both_reject_and_family_2_opens() -> None:
    o = outcomes([1] * 32, [0] * 10 + [1] * 22, [1] * 16, [0] * 10 + [1] * 22, [0] * 6 + [1] * 10)
    res = evaluate(
        o, **GATES, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.rejected == {"C1": True, "C2": True}
    assert res.readings[0].startswith("C1: motion-time evidence is needed")
    assert res.readings[1].startswith("C2: context separation adds delta")
    assert res.family2_opened


def test_tracks_that_disagree_block_the_c2_claim() -> None:
    # MA ahead on all of Track G, behind on Track R.
    o = outcomes([1] * 32, [1] * 32, [0] * 4 + [1] * 12, [0] * 20 + [1] * 12, [1] * 16)
    res = evaluate(
        o, **GATES, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.c2_by_track["G"].delta > 0 > res.c2_by_track["R"].delta
    assert not res.family2_opened
    assert any("tracks disagree" in r or "inconclusive" in r for r in res.readings)


def test_null_readings() -> None:
    same = outcomes(
        [1] * 16 + [0] * 16,
        [1] * 16 + [0] * 16,
        [1] * 8 + [0] * 8,
        [1] * 16 + [0] * 16,
        [1] * 8 + [0] * 8,
    )
    res = evaluate(
        same, **GATES, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.readings[0].startswith(
        "C1 null, check passed, PC-R positive: static evidence suffices"
    )
    assert res.readings[1].startswith("C2: no organisational effect of 15 pp")
    res = evaluate(
        same, **GATES, c1_status="confirmatory", manipulation_check_passed=False, pcr_positive=True
    )
    assert res.readings[0] == "C1 null, manipulation check failed: inconclusive"
    res = evaluate(
        same, **GATES, c1_status="estimation", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.readings[0].startswith("C1 demoted before the data")


def test_coordination_tax() -> None:
    o = outcomes([0] * 12 + [1] * 20, [0] * 12 + [1] * 20, [0] * 6 + [1] * 10, [1] * 32, [1] * 16)
    res = evaluate(
        o, **GATES, c1_status="estimation", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.rejected["C2"] and res.c2.delta < 0
    assert res.readings[1].startswith("C2: S*-struct ahead (coordination tax)")


# --- review hardening: gates, missing data and degenerate inputs -----------------------------------
def test_family_2_stays_closed_on_a_wrong_direction_c1_rejection() -> None:
    """C1 rejecting with MA-static ahead is "no evidence claim" (06 §5.3), not a confirmed
    hypothesis, so it cannot open the second family."""
    o = outcomes(
        [0] * 8 + [1] * 24,  # MA 24/32 on Track G
        [1] * 32,  # MA-static 32/32: the two-sided C1 rejects with MA-static ahead
        [1] * 16,
        [0] * 12 + [1] * 20,  # S*-struct far behind MA on both tracks
        [0] * 8 + [1] * 8,
    )
    res = evaluate(
        o, **GATES, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.rejected["C1"] and res.c1.delta < 0 and res.rejected["C2"] and res.c2.delta > 0
    assert not res.family2_opened and not any(res.family2_rejected.values())
    assert res.readings[0].startswith("C1 rejects with MA-static ahead")


def test_a_c1_rejection_with_a_failed_manipulation_check_is_inconclusive_and_closed() -> None:
    o = outcomes([1] * 32, [0] * 10 + [1] * 22, [1] * 16, [0] * 10 + [1] * 22, [0] * 6 + [1] * 10)
    res = evaluate(
        o, **GATES, c1_status="confirmatory", manipulation_check_passed=False, pcr_positive=True
    )
    assert res.rejected["C1"] and not res.family2_opened
    assert res.readings[0].startswith("C1 rejects with MA ahead but the manipulation check failed")
    assert "null" not in res.readings[0]


def test_an_unrun_pcr_is_neither_a_pass_nor_a_defect() -> None:
    same = outcomes([1] * 16 + [0] * 16, [1] * 16 + [0] * 16, [1] * 16, [1] * 32, [1] * 16)
    res = evaluate(
        same, **GATES, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=None
    )
    assert res.readings[0].startswith("C1 null, check passed, PC-R not run")
    assert "defect" in res.readings[0] and "suffices" in res.readings[0]
    assert "harness or agent defect, investigated" not in res.readings[0]


def test_htest_uses_the_14_non_vis0_blocks() -> None:
    o = outcomes([1] * 32, [1] * 32, [1] * 16, [1] * 32, [1] * 16)
    res = evaluate(
        o, **GATES, c1_status="confirmatory", manipulation_check_passed=True, pcr_positive=True
    )
    assert res.family2["H-T"].paired.n == 14


def test_a_block_without_an_outcome_is_an_error_not_a_smaller_n() -> None:
    o = outcomes([1] * 32, [1] * 32, [1] * 16, [1] * 32, [1] * 16)
    short = {**o.dvc, "MA-static": {k: v for k, v in o.dvc["MA-static"].items() if k != "G00"}}
    broken = BlockOutcomes(dvc=short, track=o.track, lint_class=o.lint_class)
    with pytest.raises(ValueError, match=r"MA-static has no DVC for blocks .*G00"):
        evaluate(
            broken,
            **GATES,
            c1_status="confirmatory",
            manipulation_check_passed=True,
            pcr_positive=True,
        )
    with pytest.raises(ValueError, match="no DVC"):
        contrast("C1", broken, "MA", "MA-static", broken.blocks("G"))


def test_unlabelled_track_r_blocks_cannot_pass_the_vis0_exclusion() -> None:
    o = outcomes([1] * 32, [1] * 32, [1] * 16, [1] * 32, [1] * 16)
    bare = BlockOutcomes(dvc=o.dvc, track=o.track)
    assert len(bare.blocks("R")) == 16  # no exclusion asked: no labels needed
    with pytest.raises(ValueError, match="without a lintability class"):
        bare.blocks("R", exclude_lint=("VIS-0",))


def test_degenerate_inputs_do_not_return_numbers() -> None:
    with pytest.raises(ValueError):
        bootstrap_delta({"a": 1}, {"b": 0})
    with pytest.raises(ValueError):
        cliffs_delta([], [1.0])
    import math

    assert math.isnan(cohens_kappa(["a", "a"], ["a", "a"]))  # one shared category: undefined
