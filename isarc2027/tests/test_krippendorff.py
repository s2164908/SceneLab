"""analysis.krippendorff.nominal_alpha against Krippendorff's own worked examples, hand computations,
an independent brute-force (pairs of value instances) computation, and analysis.stats."""

import itertools
import random
from fractions import Fraction

import pytest

from analysis.krippendorff import (
    NOTE_NO_EXPECTED_DISAGREEMENT,
    NOTE_NO_PAIRABLE,
    NOTE_NO_VARIANCE,
    coincidences,
    nominal_alpha,
)
from analysis.stats import krippendorff_alpha as stats_alpha

_ = None


def brute_force_alpha(data) -> Fraction | None:
    """alpha = 1 - D_o / D_e without a coincidence matrix.

    D_o: over pairable units, every ordered pair of two different raters' values, weighted
    1 / (m_u - 1), averaged over the n pairable values.  D_e: over every ordered pair of two different
    pairable value *instances* anywhere in the data, the share that disagree.
    """
    units = list(zip(*data))
    pairable = [[v for v in col if v is not None] for col in units]
    pairable = [col for col in pairable if len(col) >= 2]
    instances = [v for col in pairable for v in col]
    n = len(instances)
    if n < 2:
        return None
    d_o = Fraction(0)
    for col in pairable:
        m = len(col)
        for i, j in itertools.permutations(range(m), 2):
            d_o += Fraction(int(col[i] != col[j]), m - 1)
    d_o /= n
    disagree = sum(1 for i, j in itertools.permutations(range(n), 2) if instances[i] != instances[j])
    d_e = Fraction(disagree, n * (n - 1))
    if d_e == 0:
        return None
    return 1 - d_o / d_e


# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability", section A: binary data, two
# observers, no missing data.  Published alpha = 0.095; by hand: n = 20, n_0 = 14, n_1 = 6, four
# disagreeing units give o_01 = 4, so alpha = 1 - (n - 1) o_01 / (n_0 n_1) = 1 - 76/84 = 2/21.
K_BINARY = [
    [0, 1, 0, 0, 0, 0, 0, 0, 1, 0],
    [1, 1, 1, 0, 0, 1, 0, 0, 0, 0],
]

# Section B: nominal data, two observers, no missing data.  Published alpha = 0.692.
K_NOMINAL_2 = [
    list("aabbdcccedda"),
    list("babbbccceddd"),
]

# Section C: nominal data, four observers, missing data (the 12-unit "reliability data matrix").
# Published nominal alpha = 0.743.
K_NOMINAL_4 = [
    [1, 2, 3, 3, 2, 1, 4, 1, 2, _, _, _],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, _, 3],
    [_, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, _],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, _],
]


def test_krippendorff_binary_example():
    a = nominal_alpha(K_BINARY)
    assert a.exact == Fraction(2, 21)
    assert round(a.value, 3) == 0.095
    assert a.n_pairable_values == 20 and a.n_pairable_units == 10


def test_krippendorff_nominal_two_observer_example():
    a = nominal_alpha(K_NOMINAL_2)
    assert round(a.value, 3) == 0.692
    # by hand: n = 24 with n_a, n_b, n_c, n_d, n_e = 4, 6, 6, 6, 2; three disagreeing units, so
    # D_o = 6/24 and D_e = (24^2 - 128) / (24 * 23) = 448/552: alpha = 1 - (1/4)(552/448) = 155/224
    assert a.exact == Fraction(155, 224)
    assert a.exact == brute_force_alpha(K_NOMINAL_2)


def test_krippendorff_nominal_missing_data_example():
    a = nominal_alpha(K_NOMINAL_4)
    assert round(a.value, 3) == 0.743
    # unit 12 holds a single value and is not pairable: 40 pairable values in 11 units
    assert a.n_pairable_values == 40 and a.n_pairable_units == 11
    assert a.exact == brute_force_alpha(K_NOMINAL_4)
    # the coincidence matrix of section C, cell by cell as printed in the paper
    o = coincidences(K_NOMINAL_4)
    assert o[(1, 1)] == 7 and o[(2, 2)] == 10 and o[(3, 3)] == 8 and o[(4, 4)] == 4 and o[(5, 5)] == 3
    assert o[(1, 2)] == Fraction(4, 3) and o[(1, 3)] == Fraction(1, 3) and o[(1, 4)] == Fraction(1, 3)
    assert o[(2, 3)] == Fraction(4, 3) and o[(2, 4)] == Fraction(1, 3) and o[(3, 4)] == Fraction(1, 3)
    assert sum(o.values()) == 40
    # marginals n_c = 9, 13, 10, 5, 3 and alpha = 1 - (n - 1) * (n - sum o_cc) / (n^2 - sum n_c^2)
    #             = 1 - 39 * 8 / (1600 - 384) = 1 - 312/1216 = 113/152
    assert a.exact == Fraction(113, 152)


def test_hand_computed_yes_no_example():
    # u1: Y Y Y; u2: Y N -; u3: N N N.  n = 8, n_Y = n_N = 4, o_YN = o_NY = 1.
    # D_o = 2/8, D_e = 2 * 4 * 4 / (8 * 7) = 4/7, alpha = 1 - (1/4)/(4/7) = 9/16.
    data = [["Y", "Y", "N"], ["Y", "N", "N"], ["Y", _, "N"]]
    a = nominal_alpha(data)
    assert a.exact == Fraction(9, 16) and a.value == 0.5625


def test_perfect_agreement_is_one_and_systematic_disagreement_is_negative():
    assert nominal_alpha([["Y", "N", "Y"], ["Y", "N", "Y"]]).exact == 1
    # two raters always disagreeing on a balanced binary set: D_o = 1, D_e = 2*4*4/(8*7) = 4/7
    a = nominal_alpha([["Y", "N", "Y", "N"], ["N", "Y", "N", "Y"]])
    assert a.exact == brute_force_alpha([["Y", "N", "Y", "N"], ["N", "Y", "N", "Y"]])
    assert a.exact == Fraction(-3, 4)


def test_no_variance_is_undefined_not_zero_or_one():
    a = nominal_alpha([["Y", "Y", _], ["Y", _, "Y"], ["Y", "Y", "Y"]])
    assert a.value is None and a.exact is None and a.note == NOTE_NO_VARIANCE


def test_variance_only_in_non_pairable_units_is_undefined():
    # unit 1: Y Y (pairable); unit 2: N alone (not pairable) -> pairable values are all Y, D_e = 0
    a = nominal_alpha([["Y", "N"], ["Y", _]])
    assert a.value is None and a.note == NOTE_NO_EXPECTED_DISAGREEMENT
    assert brute_force_alpha([["Y", "N"], ["Y", _]]) is None


def test_no_pairable_values():
    assert nominal_alpha([[_, _], [_, _]]).note == NOTE_NO_PAIRABLE
    assert nominal_alpha([["Y", _], [_, "N"]]).note == NOTE_NO_PAIRABLE
    # a single definite value in total is "no variance"
    assert nominal_alpha([["Y", _], [_, _]]).note == NOTE_NO_VARIANCE


def test_ragged_matrix_is_refused():
    with pytest.raises(ValueError):
        nominal_alpha([["Y", "N"], ["Y"]])
    with pytest.raises(ValueError):
        nominal_alpha([])


@pytest.mark.parametrize("seed", range(300))
def test_random_matrices_match_brute_force_and_stats(seed):
    rng = random.Random(seed)
    raters = rng.randint(2, 6)
    units = rng.randint(1, 10)
    categories = rng.choice([("Y", "N"), ("a", "b", "c")])
    p_missing = rng.choice([0.0, 0.2, 0.5])
    data = [
        [None if rng.random() < p_missing else rng.choice(categories) for _u in range(units)]
        for _r in range(raters)
    ]
    a = nominal_alpha(data)
    brute = brute_force_alpha(data)
    if brute is None:
        assert a.value is None and a.note is not None
    else:
        assert a.exact == brute
        # Lane D's float implementation in analysis.stats agrees on the codes 0, 1, 2
        code = {c: i for i, c in enumerate(categories)}
        coded = [[None if v is None else code[v] for v in row] for row in data]
        assert stats_alpha(coded, "nominal") == pytest.approx(float(brute), abs=1e-12)
