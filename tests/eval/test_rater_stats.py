"""Agreement statistics for stage 3's rater sessions (06 sections 9 and 12)."""

from __future__ import annotations

import math

import pytest

from scenelab.eval.rater_stats import (
    CellPair,
    Judgement,
    alpha_band,
    bradley_terry,
    cell_permutation_test,
    cohen_kappa,
    consensus,
    gate_acceptance,
    krippendorff_alpha,
    wilson_interval,
)


def test_wilson_interval_matches_the_textbook_value() -> None:
    low, high = wilson_interval(5, 10)
    assert (round(low, 4), round(high, 4)) == (0.2366, 0.7634)
    assert wilson_interval(0, 5)[0] == 0.0 and wilson_interval(5, 5)[1] == 1.0


def test_cohen_kappa_and_its_undefined_case() -> None:
    assert cohen_kappa([1, 1, 0, 0], [1, 0, 0, 0]) == pytest.approx(0.5)
    assert cohen_kappa(["a", "a"], ["a", "a"]) is None


def test_consensus_uses_rc_only_on_a_split_and_unsure_never_counts() -> None:
    assert consensus("yes", "yes") and not consensus("no", "unsure")
    assert consensus("yes", "no", "yes") and not consensus("yes", "no", "unsure")
    assert not consensus("yes", "no")


def _flags(violating: int, detected: int, clean: int, false_alarms: int = 0):  # type: ignore[no-untyped-def]
    metric, raters = {}, {}
    for i in range(violating):
        metric[f"v{i}"], raters[f"v{i}"] = True, i < detected
    for i in range(clean):
        metric[f"c{i}"], raters[f"c{i}"] = False, i < false_alarms
    return metric, raters


def test_a_gate_is_kept_demoted_or_not_tested_by_the_session1_rule() -> None:
    kept = gate_acceptance("DM2a", *_flags(6, 5, 6))
    assert kept.status == "kept" and kept.recall == pytest.approx(5 / 6)
    assert kept.kappa == pytest.approx((11 / 12 - 0.5) / 0.5)
    assert gate_acceptance("DM3", *_flags(6, 3, 6)).status == "demoted"
    assert gate_acceptance("DM5", *_flags(6, 6, 6, false_alarms=4)).status == "demoted"  # kappa
    assert gate_acceptance("DM4b", *_flags(4, 4, 6)).status == "acceptance not tested"


# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability", the worked example: four
# observers, twelve units, values 1 to 5, missing values as None.
RELIABILITY_DATA = [
    [1, 2, 3, 3, 2, 1, 4, 1, 2, None, None, None],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, None, 3],
    [None, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, None],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, None],
]


@pytest.mark.parametrize(
    ("level", "expected"), [("nominal", 0.743), ("ordinal", 0.815), ("interval", 0.849)]
)
def test_krippendorff_alpha_reproduces_the_published_example(level: str, expected: float) -> None:
    alpha = krippendorff_alpha(RELIABILITY_DATA, level)  # type: ignore[arg-type]
    assert alpha is not None and round(alpha, 3) == expected


def test_alpha_bands_follow_the_plan() -> None:
    assert [alpha_band(a) for a in (0.85, 0.7, 0.5, None)] == [
        "reliable",
        "tentative",
        "unreliable",
        "undefined",
    ]
    assert krippendorff_alpha([[1, 1], [1, 1]]) is None


def test_bradley_terry_gives_the_closed_form_for_two_items_and_ties_count_half() -> None:
    wins = [Judgement("A", "B", "A")] * 3 + [Judgement("A", "B", "B")]
    strengths = bradley_terry(wins)
    assert strengths["A"] - strengths["B"] == pytest.approx(math.log(3), abs=1e-6)
    tied = [Judgement("A", "B", "A"), Judgement("A", "B", None)]
    assert bradley_terry(tied)["A"] - bradley_terry(tied)["B"] == pytest.approx(
        math.log(3), abs=1e-6
    )


def test_the_within_pair_permutation_test_separates_an_effect_from_none() -> None:
    strong = [CellPair(f"s{i}", "MA", f"t{i}", "S*-struct", f"s{i}") for i in range(14)]
    strong += [
        CellPair("x", "MA", "y", "S*-struct", "y"),
        CellPair("u", "MA", "v", "S*-struct", "v"),
    ]
    diff, p = cell_permutation_test(strong, "MA", "S*-struct", permutations=400)
    assert diff > 0 and p < 0.01
    even = [
        CellPair(f"s{i}", "MA", f"t{i}", "S*-struct", f"s{i}" if i % 2 else f"t{i}")
        for i in range(16)
    ]
    diff, p = cell_permutation_test(even, "MA", "S*-struct", permutations=400)
    assert abs(diff) < 1e-6 and p > 0.5
