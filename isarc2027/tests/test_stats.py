import pytest

from analysis.stats import cohen_kappa, exact_mcnemar, fisher_exact, krippendorff_alpha, wilson_interval

KRIPP = [  # Krippendorff (2011) 的标准算例：4 位观察者 × 12 个单位，含缺失
    [1, 2, 3, 3, 2, 1, 4, 1, 2, None, None, None],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, None, 3],
    [None, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, None],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, None],
]


def test_stats_values():
    assert wilson_interval(6, 11) == pytest.approx((0.2801, 0.7873), abs=1e-4)
    assert wilson_interval(0, 19) == pytest.approx((0.0, 0.1682), abs=1e-4)
    assert exact_mcnemar(5, 1) == pytest.approx(0.21875)
    assert exact_mcnemar(13, 0) == pytest.approx(0.000244140625)
    assert cohen_kappa(list("yynny"), list("ynnny")) == pytest.approx(0.6154, abs=1e-4)
    assert krippendorff_alpha(KRIPP, "nominal") == pytest.approx(0.743, abs=1e-3)
    assert krippendorff_alpha(KRIPP, "ordinal") == pytest.approx(0.815, abs=1e-3)


def test_exact_mcnemar_edges():
    assert exact_mcnemar(0, 0) == 1.0
    assert exact_mcnemar(3, 3) == 1.0  # the doubled tail is capped at 1
    assert exact_mcnemar(5, 1) == exact_mcnemar(1, 5)
    with pytest.raises(ValueError):
        exact_mcnemar(-1, 2)


def test_wilson_interval_rejects_bad_counts():
    with pytest.raises(ValueError):
        wilson_interval(0, 0)
    with pytest.raises(ValueError):
        wilson_interval(3, 2)


def test_fisher_exact_reference_values():
    assert fisher_exact(3, 1, 1, 3) == pytest.approx(0.4857142857)  # Fisher's tea tasting: 34/70
    assert fisher_exact(6, 3, 3, 6) == pytest.approx(0.3469354175)  # scipy.stats.fisher_exact
    assert fisher_exact(8, 1, 6, 3) == pytest.approx(0.5764705882)
    assert fisher_exact(1, 9, 11, 3) == pytest.approx(0.0027594562)


def test_fisher_exact_edges():
    assert fisher_exact(0, 0, 0, 0) == 1.0
    assert fisher_exact(6, 3, 3, 6) == fisher_exact(3, 6, 6, 3)  # columns swapped
    assert fisher_exact(8, 1, 6, 3) == fisher_exact(6, 3, 8, 1)  # rows swapped
    assert fisher_exact(4, 4, 4, 4) == 1.0
    assert fisher_exact(3, 0, 4, 0) == fisher_exact(0, 3, 0, 4) == fisher_exact(5, 0, 0, 0) == 1.0
    assert fisher_exact(0, 5, 3, 0) == pytest.approx(1 / 56)
    with pytest.raises(ValueError):
        fisher_exact(-1, 2, 3, 4)
