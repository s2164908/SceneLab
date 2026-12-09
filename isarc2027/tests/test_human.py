import pytest

from analysis.human import (
    NO,
    YES,
    Rating,
    agreement,
    consensus,
    item_titles,
    unblind,
    v_vs_human,
)
from analysis.stats import wilson_interval
from study.sample import Bundle


def _bundle(i: int) -> Bundle:
    return Bundle(f"run{i}", "A", f"case{i}", i, 11, "pass", {})


KEY = {f"i{i}": _bundle(i) for i in (1, 2, 3)}


def _row(position: int, a: int, v: int, enough: str, accept: str) -> dict[str, str]:
    t = item_titles(position)
    return {
        t["adherence"]: str(a),
        t["visibility"]: str(v),
        t["enough"]: enough,
        t["accept"]: accept,
    }


def _form(rows_by_position: list[tuple[int, int, str, str]]) -> dict[str, str]:
    row = {"Timestamp": "2026/11/20 10:00:00", "Background: field": "Engineer"}
    for k, (a, v, e, c) in enumerate(rows_by_position, start=1):
        row.update(_row(k, a, v, e, c))
    return row


def test_consensus_rules():
    assert consensus([True] * 6 + [False] * 4) == "accept"
    assert consensus([True] * 5 + [False] * 5) == "tie"
    assert consensus([True] * 4 + [False] * 6) == "reject"


def test_consensus_empty_is_an_error():
    with pytest.raises(ValueError):
        consensus([])


def test_item_titles_convention():
    assert item_titles(3) == {
        "adherence": "Scene 03 - Q1 Prompt adherence (1-5)",
        "visibility": "Scene 03 - Q2 Robot visibility in the expected views (1-5)",
        "enough": "Scene 03 - Q3 Enough to judge?",
        "accept": "Scene 03 - Q4 Accept overall?",
    }
    assert item_titles(12)["accept"].startswith("Scene 12 - ")
    assert (YES, NO) == ("Yes", "No")


def test_unblind_respects_form_version():
    version = ["i3", "i1", "i2"]
    # position 1 -> i3, 2 -> i1, 3 -> i2; give every position distinct answers
    rows = [
        _form([(5, 4, YES, YES), (3, 2, YES, NO), (1, 1, NO, NO)]),
        _form([(4, 5, YES, YES), (2, 3, NO, NO), (2, 2, YES, NO)]),
    ]
    got = unblind(rows, version, KEY)
    assert len(got) == 6
    by = {(r.rater, r.item_id): r for r in got}
    assert by[("r01", "i3")] == Rating("i3", "run3", "r01", 5, 4, True, True)
    assert by[("r01", "i1")] == Rating("i1", "run1", "r01", 3, 2, True, False)
    assert by[("r01", "i2")] == Rating("i2", "run2", "r01", 1, 1, False, False)
    assert by[("r02", "i3")].adherence == 4 and by[("r02", "i3")].visibility == 5
    assert by[("r02", "i1")].enough is False
    assert {r.rater for r in got} == {"r01", "r02"}


def test_unblind_rater_prefix():
    rows = [_form([(1, 1, YES, YES)] * 3)]
    got = unblind(rows, ["i1", "i2", "i3"], KEY, rater_prefix="v1-")
    assert {r.rater for r in got} == {"v1-01"}


@pytest.mark.parametrize(
    "mutate, column_part",
    [
        (lambda t, row: row.update({t["adherence"]: "6"}), "Q1"),
        (lambda t, row: row.update({t["visibility"]: ""}), "Q2"),
        (lambda t, row: row.update({t["enough"]: "Maybe"}), "Q3"),
        (lambda t, row: row.pop(t["accept"]), "Q4"),
    ],
)
def test_unblind_rejects_bad_answers(mutate, column_part):
    row = _form([(3, 3, YES, YES)] * 3)
    mutate(item_titles(2), row)
    with pytest.raises(ValueError, match=f"Scene 02 - {column_part}"):
        unblind([row], ["i1", "i2", "i3"], KEY)


def test_unblind_rejects_unknown_item():
    row = _form([(3, 3, YES, YES)] * 3)
    with pytest.raises(ValueError, match="i9"):
        unblind([row], ["i1", "i2", "i9"], KEY)


def _r(item: str, rater: str, a: int = 3, v: int = 3, enough: bool = True, accept: bool = True):
    return Rating(item, "run-" + item, rater, a, v, enough, accept)


def test_agreement_perfect_is_one():
    ratings = [
        _r(f"i{k}", rater, a=k, v=6 - k, enough=k % 2 == 0, accept=k > 2)
        for k in range(1, 5)
        for rater in ("r01", "r02", "r03")
    ]
    assert agreement(ratings) == {
        "adherence": 1.0,
        "visibility": 1.0,
        "enough": 1.0,
        "accept": 1.0,
    }


def test_agreement_degenerate_is_none():
    ratings = [_r(f"i{k}", rater) for k in range(1, 4) for rater in ("r01", "r02")]
    assert agreement(ratings) == {
        "adherence": None,
        "visibility": None,
        "enough": None,
        "accept": None,
    }


def test_agreement_disagreement_lowers_alpha_and_missing_cells_are_ok():
    ratings = [_r(f"i{k}", rater, a=k) for k in range(1, 5) for rater in ("r01", "r02")]
    ratings[1] = _r("i1", "r02", a=5)  # r02 disagrees on item 1
    del ratings[-1]  # r02 did not rate i4
    result = agreement(ratings)
    assert result["adherence"] is not None and result["adherence"] < 1.0


def test_agreement_duplicate_rating_raises():
    ratings = [_r("i1", "r01"), _r("i1", "r01"), _r("i2", "r01")]
    with pytest.raises(ValueError, match="duplicate"):
        agreement(ratings)


# --- v_vs_human: 4 raters per item.  accept votes per item below.
_VOTES = {"i1": 3, "i2": 1, "i3": 0, "i4": 4, "i5": 1, "i6": 2}
_VERDICTS = {"i1": "pass", "i2": "pass", "i3": "fail", "i4": "fail", "i5": "abstain", "i6": "pass"}
_KEY6 = {
    item: Bundle(f"run-{item}", "A", "c", 0, 11, verdict, {}) for item, verdict in _VERDICTS.items()
}
_RATINGS6 = [
    _r(item, f"r{j:02d}", accept=j < votes)
    for item, votes in _VOTES.items()
    for j in range(4)
]
# consensus: i1 accept, i2 reject, i3 reject, i4 accept, i5 reject, i6 tie


def test_v_vs_human_default_abstain_as_reject():
    out = v_vs_human(_RATINGS6, _KEY6)
    assert (out["n_items"], out["n_ties"], out["n_compared"]) == (6, 1, 5)
    assert out["abstain_as"] == "reject"
    assert out["agreement_rate"] == pytest.approx(3 / 5)
    # V: A A R R R vs human: A R R A R -> po = 3/5, pe = .4*.4 + .6*.6 = .52, kappa = .08/.48
    assert out["kappa"] == pytest.approx(1 / 6)
    strata = out["strata"]
    assert strata["pass"] == {
        "n": 3,
        "ties": 1,
        "accepted": 1,
        "proportion": 0.5,
        "ci": list(wilson_interval(1, 2)),
    }
    assert strata["fail"] == {
        "n": 2,
        "ties": 0,
        "accepted": 1,
        "proportion": 0.5,
        "ci": list(wilson_interval(1, 2)),
    }
    assert strata["abstain"] == {
        "n": 1,
        "ties": 0,
        "accepted": 0,
        "proportion": 0.0,
        "ci": list(wilson_interval(0, 1)),
    }


def test_v_vs_human_abstain_excluded_keeps_stratum_proportion():
    out = v_vs_human(_RATINGS6, _KEY6, abstain_as="exclude")
    assert (out["n_items"], out["n_ties"], out["n_compared"]) == (6, 1, 4)
    assert out["abstain_as"] == "exclude"
    assert out["agreement_rate"] == pytest.approx(2 / 4)
    # V: A A R R vs human: A R R A -> po = .5, pe = .5*.5 + .5*.5 = .5, kappa = 0
    assert out["kappa"] == pytest.approx(0.0)
    assert out["strata"]["abstain"]["n"] == 1
    assert out["strata"]["abstain"]["proportion"] == 0.0


def test_v_vs_human_all_ties_gives_none():
    key = {"i1": Bundle("run-i1", "A", "c", 0, 11, "pass", {})}
    ratings = [_r("i1", f"r{j:02d}", accept=j < 2) for j in range(4)]
    out = v_vs_human(ratings, key)
    assert out["n_compared"] == 0 and out["agreement_rate"] is None
    assert out["strata"]["pass"]["proportion"] is None and out["strata"]["pass"]["ci"] is None
    assert out["strata"]["fail"]["n"] == 0 and out["strata"]["fail"]["ci"] is None


def test_v_vs_human_item_missing_from_key_raises():
    with pytest.raises(ValueError, match="i9"):
        v_vs_human([_r("i9", "r01")], _KEY6)


def test_v_vs_human_unknown_verdict_raises_value_error():
    key = {"i1": Bundle("run-i1", "A", "c", 0, 11, "maybe", {})}
    with pytest.raises(ValueError, match="i1"):
        v_vs_human([_r("i1", "r01")], key)
