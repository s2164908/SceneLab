"""WP16: the verdict-dependence table and the stratified human-check estimates (analysis/wp16.py)."""

import copy
import json
from collections import Counter
from pathlib import Path
from statistics import NormalDist

import pytest

from analysis.human import human_outputs, load_key, v_vs_human
from analysis.stats import wilson_interval
from analysis.wp16 import (
    POPULATION,
    Z_BONFERRONI,
    Wp16Error,
    _check_against_human_json,
    _load_raters,
    mechanism_phrases,
    population_from_meta,
    stratified_estimates,
    table_section,
    wp16_summary,
)

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"
MECHANISMS = json.loads((DATA / "pilot_v1/mechanisms.json").read_text(encoding="utf-8"))
SIX_TEXTS = {
    "A": "1 candidate",
    "B": "+ rich feedback",
    "C": "+ 1 vision trajectory",
    "D": "3 initial candidates + tournament",
    "E": "+ targeted search",
    "F": "+ ensemble and 3 vision trajectories",
}


@pytest.fixture(scope="module")
def rq1() -> dict:
    return json.loads((DATA / "derived/review_v1.json").read_text(encoding="utf-8"))["rq1"]


@pytest.fixture(scope="module")
def human() -> dict:
    return human_outputs(DATA / "human")


@pytest.fixture(scope="module")
def wp(rq1, human) -> dict:
    return wp16_summary(DATA, rq1, human)


# ---------- mechanism texts ----------


def test_mechanism_texts_are_the_six_registered_ones():
    assert mechanism_phrases(MECHANISMS["mechanisms"]) == SIX_TEXTS


def _mechanisms() -> dict:
    return copy.deepcopy(MECHANISMS["mechanisms"])


def test_mechanism_texts_follow_the_fields():
    m = _mechanisms()
    m["B"]["rich_feedback"] = False
    for c in "BCDEF":
        m[c]["ensemble"] = True  # B now adds an ensemble and nothing else
    assert mechanism_phrases(m)["B"] == "+ ensemble"
    m = _mechanisms()
    m["B"]["initial_candidates"] = m["C"]["initial_candidates"] = 2
    phrases = mechanism_phrases(m)
    assert phrases["B"] == "2 initial candidates + rich feedback" and phrases["C"] == "+ 1 vision trajectory"
    m = _mechanisms()
    m["F"]["vision_trajectories"] = 2
    assert mechanism_phrases(m)["F"] == "+ ensemble and 2 vision trajectories"


def test_mechanism_texts_refuse_what_the_table_cannot_read():
    m = _mechanisms()
    m["A"]["tournament"] = True  # the baseline has a mechanism on
    with pytest.raises(Wp16Error, match="baseline"):
        mechanism_phrases(m)
    m = _mechanisms()
    m["D"]["rich_feedback"] = False  # a later condition drops a mechanism
    with pytest.raises(Wp16Error, match="drops rich_feedback"):
        mechanism_phrases(m)
    m = _mechanisms()
    m["E"]["vision_trajectories"] = 0
    with pytest.raises(Wp16Error, match="fewer"):
        mechanism_phrases(m)
    m = _mechanisms()
    m["B"]["rich_feedback"] = False  # B adds nothing to A
    with pytest.raises(Wp16Error, match="adds nothing"):
        mechanism_phrases(m)
    m = _mechanisms()
    del m["F"]
    with pytest.raises(Wp16Error, match="expected"):
        mechanism_phrases(m)
    m = _mechanisms()
    m["C"]["condition"] = "D"
    with pytest.raises(Wp16Error, match="says condition"):
        mechanism_phrases(m)


# ---------- part 1: the table, with the registration's check values ----------

# cond: (n, accepted, h_pass, reached, (H fail, H none), (V pass, V fail, V abstain, V none))
CHECK = {
    "A": (30, 6, 29, 30, (1, 0), (6, 4, 20, 0)),
    "B": (30, 5, 30, 30, (0, 0), (5, 5, 20, 0)),
    "C": (30, 14, 27, 27, (0, 3), (14, 4, 9, 3)),
    "D": (30, 23, 29, 30, (1, 0), (23, 2, 5, 0)),
    "E": (30, 23, 29, 30, (1, 0), (23, 3, 4, 0)),
    "F": (30, 16, 22, 27, (8, 0), (16, 1, 10, 3)),
}


def test_table_matches_the_registered_check_values(wp):
    table = wp["table"]
    got = {
        c: (d["n"], d["accepted"], d["h_pass"], d["reached_final_replay"], (d["h"]["fail"], d["h"]["none"]),
            tuple(d["v"][x] for x in ("pass", "fail", "abstain", "none")))
        for c, d in table["conditions"].items()
    }
    assert got == CHECK
    assert table["h_only_range"] == [22, 30] and table["accepted_range"] == [5, 23]
    assert {c: d["mechanism"] for c, d in table["conditions"].items()} == SIX_TEXTS


def test_table_reports_counts_only(wp):
    """Registration section 5: no per-condition interval, test or ranking in the table."""
    for d in wp["table"]["conditions"].values():
        assert set(d) == {"mechanism", "n", "accepted", "h_pass", "reached_final_replay", "h", "v"}
    assert set(wp["table"]) == {"rule", "conditions", "h_only_range", "accepted_range"}


def test_table_refuses_inconsistent_classes(rq1):
    mech = MECHANISMS
    assert table_section(rq1, mech)["h_only_range"] == [22, 30]
    bad = copy.deepcopy(rq1)
    bad["pilot"]["A"]["all"]["n"] = 29
    with pytest.raises(Wp16Error, match="registration says 30"):
        table_section(bad, mech)
    bad = copy.deepcopy(rq1)
    bad["pilot"]["C"]["all"]["h"]["none"] = 2
    with pytest.raises(Wp16Error, match="do not add up"):
        table_section(bad, mech)
    bad = copy.deepcopy(rq1)
    bad["pilot"]["F"]["all"]["accepted"] = 23  # more accepted runs than runs that passed H
    with pytest.raises(Wp16Error, match="not nested"):
        table_section(bad, mech)


# ---------- part 2: the weights and the intervals on synthetic strata ----------

STRATA_SYNTHETIC = {
    "pass": {"accepted": 8, "n": 10, "ties": 0},
    "fail": {"accepted": 3, "n": 10, "ties": 0},
    "abstain": {"accepted": 6, "n": 10, "ties": 2},  # 8 decided, 6 accepted
}
POPULATION_SYNTHETIC = {"pass": 50, "fail": 30, "abstain": 20}


def test_z_is_the_bonferroni_quantile():
    assert Z_BONFERRONI == NormalDist().inv_cdf(1 - 0.05 / 6)
    assert round(Z_BONFERRONI, 3) == 2.394


def test_stratified_estimates_on_synthetic_strata():
    out = stratified_estimates(STRATA_SYNTHETIC, POPULATION_SYNTHETIC)
    rows = out["strata"]
    # ties are out of the decided count and the proportion
    assert (rows["abstain"]["decided"], rows["abstain"]["ties"], rows["abstain"]["proportion"]) == (8, 2, 0.75)
    assert [rows[s]["weight"] for s in ("pass", "fail", "abstain")] == [0.5, 0.3, 0.2]
    # p = 0.8, 0.3, 0.75; a = p, 1 - p, 1 - p
    assert [rows[s]["agreement"] for s in ("pass", "fail", "abstain")] == [0.8, 0.7, 0.25]
    assert out["weighted_acceptance"]["estimate"] == pytest.approx(0.5 * 0.8 + 0.3 * 0.3 + 0.2 * 0.75)
    assert out["weighted_agreement"]["estimate"] == pytest.approx(0.5 * 0.8 + 0.3 * 0.7 + 0.2 * 0.25)
    assert [rows[s]["overturned"] for s in ("pass", "fail", "abstain")] == [2, 3, 6]  # pass: rejected; else accepted


def test_conservative_interval_flips_fail_and_abstain_agreement():
    out = stratified_estimates(STRATA_SYNTHETIC, POPULATION_SYNTHETIC)
    lp, up = wilson_interval(8, 10, Z_BONFERRONI)
    lf, uf = wilson_interval(3, 10, Z_BONFERRONI)
    la, ua = wilson_interval(6, 8, Z_BONFERRONI)
    accept = out["weighted_acceptance"]["conservative95"]
    assert accept == pytest.approx([0.5 * lp + 0.3 * lf + 0.2 * la, 0.5 * up + 0.3 * uf + 0.2 * ua], abs=1e-6)
    # agreement: pass as it is; fail and abstain 1 - accepted share, so [1 - U, 1 - L]
    agree = out["weighted_agreement"]["conservative95"]
    assert agree == pytest.approx(
        [0.5 * lp + 0.3 * (1 - uf) + 0.2 * (1 - ua), 0.5 * up + 0.3 * (1 - lf) + 0.2 * (1 - la)], abs=1e-6
    )
    rows = out["strata"]
    assert rows["fail"]["agreement_wilson_bonferroni"] == pytest.approx([1 - uf, 1 - lf], abs=1e-6)
    assert rows["abstain"]["agreement_wilson95"] == pytest.approx(
        [1 - wilson_interval(6, 8)[1], 1 - wilson_interval(6, 8)[0]], abs=1e-6
    )
    assert rows["pass"]["agreement_wilson_bonferroni"] == rows["pass"]["wilson_bonferroni"]
    # both versions of the interval contain the estimate; the Bonferroni one is the wider
    for name in ("weighted_acceptance", "weighted_agreement"):
        lo, hi = out[name]["conservative95"]
        assert lo <= out[name]["estimate"] <= hi
    for s in rows.values():
        assert s["wilson_bonferroni"][0] <= s["wilson95"][0] and s["wilson95"][1] <= s["wilson_bonferroni"][1]


def test_conservative_interval_is_wider_than_the_naive_sum_of_95_percent_ends():
    out = stratified_estimates(STRATA_SYNTHETIC, POPULATION_SYNTHETIC)
    rows = out["strata"]
    naive_lo = sum(rows[s]["weight"] * rows[s]["wilson95"][0] for s in rows)
    naive_hi = sum(rows[s]["weight"] * rows[s]["wilson95"][1] for s in rows)
    lo, hi = out["weighted_acceptance"]["conservative95"]
    assert lo < naive_lo and naive_hi < hi


@pytest.mark.parametrize(
    ("strata", "population", "message"),
    [
        ({**STRATA_SYNTHETIC, "pass": {"accepted": 0, "n": 4, "ties": 4}}, POPULATION_SYNTHETIC, "0 accepted of 0"),
        ({**STRATA_SYNTHETIC, "fail": {"accepted": 11, "n": 10, "ties": 0}}, POPULATION_SYNTHETIC, "11 accepted of 10"),
        ({k: v for k, v in STRATA_SYNTHETIC.items() if k != "fail"}, POPULATION_SYNTHETIC, "must both be"),
        (STRATA_SYNTHETIC, {"pass": 50, "fail": 30}, "must both be"),
        (STRATA_SYNTHETIC, {"pass": 50, "fail": 0, "abstain": 20}, "must be positive"),
    ],
)
def test_stratified_estimates_refuse_what_is_not_defined(strata, population, message):
    with pytest.raises(Wp16Error, match=message):
        stratified_estimates(strata, population)


def test_the_population_is_summed_and_refused_unless_it_is_501():
    meta = json.loads((DATA / "human/key.json").read_text(encoding="utf-8"))["meta"]
    assert population_from_meta(meta) == POPULATION == {"pass": 324, "fail": 24, "abstain": 153}
    assert sum(POPULATION.values()) == 501
    bad = copy.deepcopy(meta)
    bad["verdict_counts"]["F"]["pass"] += 1  # 502
    with pytest.raises(Wp16Error, match="registered"):
        population_from_meta(bad)
    bad = copy.deepcopy(meta)
    bad["verdict_counts"]["F"]["pass"] -= 1
    bad["verdict_counts"]["F"]["fail"] += 1  # still 501, but the strata differ
    with pytest.raises(Wp16Error, match="registered"):
        population_from_meta(bad)
    bad = copy.deepcopy(meta)
    del bad["verdict_counts"]["A"]["abstain"]
    with pytest.raises(Wp16Error, match="verdicts"):
        population_from_meta(bad)


# ---------- part 2 on the real ratings ----------


def test_eleven_raters_match_the_registered_check_values(wp):
    v = wp["human"]["raters_11"]
    assert v["raters"] == 11
    rows = v["strata"]
    assert [round(rows[s]["weight"], 3) for s in ("pass", "fail", "abstain")] == [0.647, 0.048, 0.305]
    assert [(rows[s]["accepted"], rows[s]["decided"]) for s in ("pass", "fail", "abstain")] == [(10, 10), (9, 10), (8, 10)]
    assert [rows[s]["agreement"] for s in ("pass", "fail", "abstain")] == [1.0, 0.1, 0.2]
    agree, accept = v["weighted_agreement"], v["weighted_acceptance"]
    assert round(agree["estimate"], 3) == 0.713 and [round(x, 3) for x in agree["conservative95"]] == [0.425, 0.845]
    assert round(accept["estimate"], 3) == 0.934 and [round(x, 3) for x in accept["conservative95"]] == [0.566, 0.986]
    u = v["unweighted"]
    assert (u["n_agree"], u["n_compared"], round(u["agreement"], 3), round(u["kappa"], 3)) == (13, 30, 0.433, 0.105)
    assert u["ties"] == 0
    assert [rows[s]["overturned"] for s in ("pass", "fail", "abstain")] == [0, 9, 8]
    assert wp["human"]["population"] == {"pass": 324, "fail": 24, "abstain": 153, "total": 501}


def test_eleven_raters_reproduce_human_json_strata(wp):
    on_disk = json.loads((DATA / "derived/human.json").read_text(encoding="utf-8"))["v_vs_human"]["strata"]
    ours = wp["human"]["raters_11"]["strata"]
    for s in ("pass", "fail", "abstain"):
        assert {f: ours[s][f] for f in ("accepted", "n", "ties")} == {f: on_disk[s][f] for f in ("accepted", "n", "ties")}
        assert ours[s]["wilson95"] == [round(x, 6) for x in on_disk[s]["ci"]]


def test_thirteen_rater_version_keeps_the_two_same_answer_responses(wp):
    """13 received responses: only the author's test response is dropped. The two same-answer responses add votes
    but no item's majority changes, so the estimates are those of the 11 analysed raters."""
    _, _, analysed, received, record = _load_raters(DATA / "human")
    assert (len({r.rater for r in analysed}), len({r.rater for r in received})) == (11, 13)
    assert (len(analysed), len(received)) == (330, 390)
    assert [Counter(r.rater[:2] for r in rs) for rs in (analysed, received)] == [
        Counter({"v1": 120, "v2": 120, "v3": 90}), Counter({"v1": 150, "v2": 150, "v3": 90}),
    ]
    assert [t["reason"][:13] for t in record["test_responses"]] == ["test response"]
    v = wp["human"]["raters_13"]
    assert v["raters"] == 13
    rows = v["strata"]
    assert [(rows[s]["accepted"], rows[s]["n"], rows[s]["ties"]) for s in ("pass", "fail", "abstain")] == [
        (10, 10, 0), (9, 10, 0), (8, 10, 0),
    ]
    assert v["weighted_agreement"] == wp["human"]["raters_11"]["weighted_agreement"]
    assert v["weighted_acceptance"] == wp["human"]["raters_11"]["weighted_acceptance"]
    assert (v["unweighted"]["n_agree"], v["unweighted"]["n_compared"]) == (13, 30)
    assert round(v["unweighted"]["agreement"], 3) == 0.433 and round(v["unweighted"]["kappa"], 2) == 0.11


def test_the_other_human_figures(wp, human):
    assert round(wp["human"]["alpha_q4"], 3) == 0.157 and wp["human"]["alpha_q4"] == human["agreement"]["accept"]
    assert wp["human"]["background"] == {"Yes": 9, "No": 2}
    # "9 of the 11 raters": Yes + No is the 11 analysed raters, the denominator macro HumanRaterCount (human.json)
    assert sum(wp["human"]["background"].values()) == wp["human"]["raters_11"]["raters"] == human["raters"]["total"] == 11
    assert set(wp["sources"]) == {
        "data/human/key.json", "data/human/ratings_v1.csv", "data/human/ratings_v2.csv", "data/human/ratings_v3.csv",
        "data/human/excluded_responses.csv", "data/pilot_v1/ledger.jsonl", "data/pilot_v1/mechanisms.json",
    }
    assert wp["sources"]["data/human/key.json"].startswith("fccb4412")
    assert wp["registration"] == {
        "id": "WP16-table-v1", "sha256": "53abab952cfc96b75279cf0a69a74cb9fb6f868e6e23db4178830bc571336fb7",
    }
    assert "Bonferroni over 3 strata" in wp["human"]["method"]


def test_eleven_rater_version_is_refused_if_it_differs_from_human_json(human):
    _, _, analysed, _, _ = _load_raters(DATA / "human")
    key, _, _ = load_key(DATA / "human/key.json")
    v = v_vs_human(analysed, key, abstain_as="reject")
    _check_against_human_json(v, 11, human)  # the same analysis: fine
    bad = copy.deepcopy(human)
    bad["v_vs_human"]["strata"]["fail"]["accepted"] -= 1
    with pytest.raises(Wp16Error, match="stratum fail"):
        _check_against_human_json(v, 11, bad)
    bad = copy.deepcopy(human)
    bad["v_vs_human"]["kappa"] = 0.5
    with pytest.raises(Wp16Error, match="kappa"):
        _check_against_human_json(v, 11, bad)
    with pytest.raises(Wp16Error, match="raters"):
        _check_against_human_json(v, 12, human)


# ---------- what the section must not carry ----------


def test_the_section_carries_no_verify_v3_detail_and_no_per_condition_interval(wp):
    text = json.dumps(wp).lower()
    for word in ("verify_v3", "predicate", "ci\":"):
        assert word not in text
    assert "wilson" not in json.dumps(wp["table"]).lower()
