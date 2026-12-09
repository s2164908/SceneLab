"""A13 (rewrite v5): the author check as numbers (analysis/author_check_numbers.py) and its AuthorCheck* macros.

The values are the census lane's file's (pinned); the identities between its fields raise on synthetic breaks; the
macros are in the numbers block and macros.tsv with these values; the agreement's percentage and Wilson interval are
there only when the data give them (n > 0, n >= 10); question 3 has no rate."""

import copy
import json
import re
from pathlib import Path

import pytest

import analysis.author_check_numbers as acn
from analysis.author_check_numbers import AUTHOR_CHECK, author_check_numbers, load_author_check_inputs
from analysis.manifest import sha256_file
from analysis.paper_numbers import (
    AUTHOR_CHECK_NUMBERS,
    AUTHOR_CHECK_RATER,
    MACROS_TSV,
    NUMBERS,
    author_check_rate_numbers,
    numbers_tex,
)
from analysis.review_v1 import ReviewError
from analysis.stats import wilson_interval
from analysis.tex_blocks import generated_block
from study.author_check.sample import PER_STRATUM

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def inputs():
    return load_author_check_inputs(REPO)


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def check(review):
    return review["author_check"]


def _macros(review) -> dict[str, str]:
    numbers = (*AUTHOR_CHECK_NUMBERS, *author_check_rate_numbers(review))
    tex = numbers_tex({"review_v1.json": review}, numbers)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


def test_the_input_is_the_pinned_file(inputs):
    assert sha256_file(REPO / AUTHOR_CHECK).startswith("40ce3e8c")
    assert inputs["author_check_sha256"] == sha256_file(REPO / AUTHOR_CHECK)


def test_the_committed_json_holds_what_the_function_computes(inputs, check):
    assert json.loads(json.dumps(author_check_numbers(inputs))) == check


def test_the_values_the_census_lane_reported(check):
    assert (check["pages"], check["scenes"]) == (30, 30)
    assert check["per_stratum"] == PER_STRATUM == 10
    assert check["sample"] == {"lane": {"frame": 18, "drawn": 10, "shortfall": 0},
                               "size": {"frame": 31, "drawn": 10, "shortfall": 0},
                               "neither": {"frame": 230, "drawn": 10, "shortfall": 0}}
    q1, q2 = check["q1"], check["q2"]
    assert {k: q1[k] for k in ("compared", "agree", "disagree", "not_applicable", "cannot_tell", "yes", "no")} == {
        "compared": 13, "agree": 13, "disagree": 0, "not_applicable": 17, "cannot_tell": 0, "yes": 3, "no": 10}
    assert {k: q2[k] for k in ("compared", "agree", "disagree", "not_applicable", "cannot_tell", "yes", "no")} == {
        "compared": 11, "agree": 11, "disagree": 0, "not_applicable": 19, "cannot_tell": 0, "yes": 1, "no": 10}
    assert (q1["agreement"], q2["agreement"]) == (1.0, 1.0)
    assert q1["wilson95"] == list(wilson_interval(13, 13)) and q2["wilson95"] == list(wilson_interval(11, 11))
    for q in (q1, q2):
        assert q["mismatch"] == {"not_applicable_rule_has_result": 0, "yes_no_rule_has_no_result": 0}
    assert check["q3"] == {"scored": False, "yes": 15, "no": 15, "cannot_tell": 0, "notes": 15, "observations": 14,
                           "verdicts": {"holds": 12, "artefact": 1, "not_checkable": 1, "not_checked": 0}}
    assert (check["raters"], check["seed"], check["pack_versions"]) == (1, 20261124, 2)
    assert check["rater"] == "one of the paper's authors, not an independent expert"


def test_the_macros_and_their_values(review):
    m = _macros(review)
    assert all(name.startswith("AuthorCheck") for name in m)
    assert {k: m[k] for k in ("AuthorCheckPages", "AuthorCheckScenes", "AuthorCheckPerStratum", "AuthorCheckRaters",
                              "AuthorCheckSeed", "AuthorCheckPackVersions")} == {
        "AuthorCheckPages": "30", "AuthorCheckScenes": "30", "AuthorCheckPerStratum": "10",
        "AuthorCheckRaters": "1", "AuthorCheckSeed": "20261124", "AuthorCheckPackVersions": "2"}
    for tag, frame in (("Lane", "18"), ("Size", "31"), ("Neither", "230")):
        assert (m[f"AuthorCheck{tag}Frame"], m[f"AuthorCheck{tag}Drawn"], m[f"AuthorCheck{tag}Shortfall"]) == (
            frame, "10", "0")
    for tag, (n, na, yes, no) in (("QOne", ("13", "17", "3", "10")), ("QTwo", ("11", "19", "1", "10"))):
        assert {k.removeprefix(f"AuthorCheck{tag}"): v for k, v in m.items() if k.startswith(f"AuthorCheck{tag}")} == {
            "Compared": n, "Agree": n, "Disagree": "0", "NotApplicable": na, "CannotTell": "0", "Yes": yes, "No": no,
            "RuleNoResult": na, "RuleHit": no, "RuleNotHit": yes, "MismatchNotApplicable": "0", "MismatchYesNo": "0",
            "AgreementPct": "100\\%",
            "AgreeLo": {"QOne": "0.77", "QTwo": "0.74"}[tag], "AgreeHi": "1.00"}
    assert {k: v for k, v in m.items() if k.startswith("AuthorCheckQThree")} == {
        "AuthorCheckQThreeYes": "15", "AuthorCheckQThreeNo": "15", "AuthorCheckQThreeCannotTell": "0",
        "AuthorCheckQThreeNotes": "15", "AuthorCheckQThreeObservations": "14", "AuthorCheckQThreeHolds": "12",
        "AuthorCheckQThreeArtefact": "1", "AuthorCheckQThreeNotCheckable": "1", "AuthorCheckQThreeNotChecked": "0"}


def test_question_three_has_no_rate(review):
    names = set(_macros(review))
    assert not {n for n in names if n.startswith("AuthorCheckQThree") and n.endswith(("Pct", "Lo", "Hi"))}
    assert "wilson95" not in review["author_check"]["q3"] and "agreement" not in review["author_check"]["q3"]


def test_the_macros_are_in_main_tex_and_macros_tsv(review):
    m = _macros(review)
    block = generated_block(REPO, "numbers")
    tsv = {row.split("\t")[0]: row.split("\t")[1] for row in (REPO / MACROS_TSV).read_text().splitlines()[1:]}
    for name, value in m.items():
        assert f"\\newcommand{{\\{name}}}{{{value}}}" in block
        assert tsv[name] == value
    assert len(m) == 54


def test_the_per_stratum_macro_is_the_configured_sample_size(review):
    """AuthorCheckPerStratum is the other lane's PER_STRATUM (read, not copied); the shortfall meanings say the same."""
    assert _macros(review)["AuthorCheckPerStratum"] == str(PER_STRATUM)
    assert review["author_check"]["per_stratum"] == PER_STRATUM
    tsv = {row.split("\t")[0]: row.split("\t")[2] for row in (REPO / MACROS_TSV).read_text().splitlines()[1:]}
    for tag in ("Lane", "Size", "Neither"):
        assert f"pages short of the {PER_STRATUM} per stratum" in tsv[f"AuthorCheck{tag}Shortfall"]
    assert "PER_STRATUM" in tsv["AuthorCheckPerStratum"]


def test_the_meanings_name_the_rater_the_data_name(inputs, review):
    """Every AuthorCheck* meaning starts with the rater's words (``AUTHOR_CHECK_RATER``), which the file's rater.who
    must say (the check raises otherwise); the file's words today."""
    tsv = {row.split("\t")[0]: row.split("\t")[2] for row in (REPO / MACROS_TSV).read_text().splitlines()[1:]}
    names = [n for n in tsv if n.startswith("AuthorCheck")]
    assert len(names) == 54
    for name in names:
        assert tsv[name].startswith(f"Author check of the census classification ({AUTHOR_CHECK_RATER}, a single rater,")
    assert inputs["author_check"]["rater"]["who"].startswith(AUTHOR_CHECK_RATER)
    assert "not an independent" in inputs["author_check"]["rater"]["who"]
    assert review["author_check"]["rater"] == inputs["author_check"]["rater"]["who"]


def test_the_static_macros_are_registered(review):
    assert set(AUTHOR_CHECK_NUMBERS) <= set(NUMBERS)
    assert "AuthorCheckScenes" in {n.name for n in AUTHOR_CHECK_NUMBERS}


# ---------- identities raise on synthetic breaks ----------

def _broken(inputs, edit):
    out = copy.deepcopy(inputs)
    edit(out["author_check"])
    return out


@pytest.mark.parametrize("edit, message", [
    (lambda d: d["q1_vs_rule4"].update(agree=12), "agree 12 \\+ disagree 0 is not compared 13"),
    (lambda d: d["q2_vs_rule5_table"].update(disagree=1), "agree 11 \\+ disagree 1 is not compared 11"),
    (lambda d: d["q1_vs_rule4"].update(cannot_tell=1), "is not the pages 30"),
    (lambda d: d["q2_vs_rule5_table"].update(not_applicable_answered=18), "is not the pages 30"),
    (lambda d: d["q1_vs_rule4"]["answers"].update(no=11), "do not sum to the pages"),
    (lambda d: d["q1_vs_rule4"].update(agreement=0.9), "agreement 0.9 is not 13/13"),
    (lambda d: d["pages"][0]["q1"].update(outcome="disagree"), "per-page outcomes"),
    (lambda d: d["sample"]["lane"].update(drawn=9), "strata drawn"),
    (lambda d: d["pages"][0].update(stratum="size"), "pages per stratum"),
    (lambda d: d["q3"]["answers"].update(yes=16), "q3: the answers"),
    (lambda d: d["q3"]["observations"][0].update(verdict="something else"), "verdicts"),
    (lambda d: d["q3"]["observations"].append({**d["q3"]["observations"][0], "id": "O99", "per_page": {}}),
     "without a single verdict"),
    (lambda d: d["not_applicable_mismatch"]["q2"]["author_yes_no_rule_has_no_result"].append({"page": 1}),
     "yes / no where the rule has no result"),
    (lambda d: d["not_applicable_mismatch"]["q1"]["author_not_applicable_rule_has_result"].append({"page": 1}),
     "not applicable where the rule has a result"),
    (lambda d: d["inputs"].update(census_sha256="0" * 64), "not of this data/v4/census/census.json"),
    (lambda d: d.update(schema="other"), "schema"),
    (lambda d: d["rater"].update(raters=2), "raters"),
    (lambda d: d.pop("q3"), "malformed input"),
])
def test_a_broken_identity_raises(inputs, edit, message):
    with pytest.raises(ReviewError, match=message):
        author_check_numbers(_broken(inputs, edit))


def _move_a_lane_page_to_neither(d):
    """One page of the lane stratum becomes a page of the neither stratum, the strata's drawn counts following it: the
    old identities (drawn sum to the pages, pages per stratum = drawn, drawn <= frame) all still hold."""
    page = next(p for p in d["pages"] if p["stratum"] == "lane")
    page["stratum"] = "neither"
    d["sample"]["lane"]["drawn"] -= 1
    d["sample"]["neither"]["drawn"] += 1


@pytest.mark.parametrize("edit, message", [
    # a stratum drew other than min(per stratum, frame) with every older identity intact
    (_move_a_lane_page_to_neither, f"stratum lane: drew 9, not min\\({PER_STRATUM} per stratum, frame 18\\)"),
    # a shortfall where the frame (10) just fills the stratum (older identity: a shortfall needs a whole frame drawn,
    # which holds); the sample size leaves none
    (lambda d: d["sample"]["lane"].update(frame=10, shortfall=1),
     f"stratum lane: shortfall 1 is not max\\(0, {PER_STRATUM} per stratum - frame 10\\)"),
])
def test_the_sample_is_the_configured_size_per_stratum(inputs, edit, message):
    with pytest.raises(ReviewError, match=message):
        author_check_numbers(_broken(inputs, edit))


@pytest.mark.parametrize("size", [9, 12, 30])
def test_a_file_drawn_at_another_size_than_per_stratum_raises(inputs, monkeypatch, size):
    """PER_STRATUM is the other lane's constant: if it moves, the file (and its meanings' "10 per stratum") is stale."""
    monkeypatch.setattr(acn, "PER_STRATUM", size)
    with pytest.raises(ReviewError, match=f"stratum lane: drew 10, not min\\({size} per stratum, frame 18\\)"):
        author_check_numbers(inputs)


@pytest.mark.parametrize("sample, ok", [
    # a stratum with fewer runs than the size is drawn whole and the rest is its shortfall
    ({"lane": {"frame": 7, "drawn": 7, "shortfall": 3}, "size": {"frame": 10, "drawn": 10, "shortfall": 0},
      "neither": {"frame": 230, "drawn": 10, "shortfall": 0}}, True),
    ({"lane": {"frame": 0, "drawn": 0, "shortfall": 10}}, True),
    ({"lane": {"frame": 18, "drawn": 10, "shortfall": 0}}, True),
    ({"lane": {"frame": 18, "drawn": 11, "shortfall": 0}}, False),  # more than the size drawn
    ({"lane": {"frame": 18, "drawn": 9, "shortfall": 0}}, False),  # fewer, with frame left over
    ({"lane": {"frame": 7, "drawn": 7, "shortfall": 0}}, False),  # a shortfall not counted
    ({"lane": {"frame": 7, "drawn": 7, "shortfall": 2}}, False),  # miscounted
    ({"lane": {"frame": 18, "drawn": 10, "shortfall": 1}}, False),  # a shortfall with frame left over
])
def test_the_sample_size_helper(sample, ok):
    if ok:
        acn._sample_size(sample)
    else:
        with pytest.raises(ReviewError, match="stratum lane: (drew|shortfall)"):
            acn._sample_size(sample)


@pytest.mark.parametrize("who", [
    "an independent expert",
    "one of the authors, not an independent expert",  # not "one of the paper's authors"
    "one of the paper's authors",  # no longer says it is not independent
    "a hired rater, one of the paper's authors, not an independent expert",  # starts otherwise
    "",
    None,
])
def test_a_rater_who_is_not_one_of_the_papers_authors_raises(inputs, who):
    with pytest.raises(ReviewError, match="rater.who"):
        author_check_numbers(_broken(inputs, lambda d: d["rater"].update(who=who)))


def test_the_rater_wording_may_continue_after_the_authors_words(inputs):
    out = author_check_numbers(_broken(inputs, lambda d: d["rater"].update(
        who="one of the paper's authors, not an independent expert (the first author)")))
    assert out["rater"].startswith(AUTHOR_CHECK_RATER)


def test_the_verdict_counts_must_sum_to_the_observations(inputs):
    """A verdict outside the report's four is refused, so the four counts always sum to the observations."""
    out = author_check_numbers(inputs)
    assert sum(out["q3"]["verdicts"].values()) == out["q3"]["observations"]


# ---------- the percentage and the Wilson interval are the data's ----------

def _to_cannot_tell(inputs, n_pages):
    """Question 2's first ``n_pages`` compared pages answered cannot tell instead, every count kept consistent."""
    def edit(d):
        s = d["q2_vs_rule5_table"]
        for p in [p for p in d["pages"] if p["q2"]["outcome"] == "agree"][:n_pages]:
            s["answers"][p["q2"]["answer"]] -= 1
            p["q2"].update(answer="cannot_tell", outcome="cannot_tell")
        s["answers"] = {k: v for k, v in s["answers"].items() if v}
        if n_pages:
            s["answers"]["cannot_tell"] = n_pages
        s.update(compared=s["compared"] - n_pages, agree=s["agree"] - n_pages, cannot_tell=n_pages)
        s["agreement"] = None if s["compared"] == 0 else 1.0
    return _broken(inputs, edit)


@pytest.mark.parametrize("moved, pct, wilson", [(0, True, True), (1, True, True), (2, True, False), (11, False, False)])
def test_the_rate_macros_follow_the_data(inputs, moved, pct, wilson):
    check = json.loads(json.dumps(author_check_numbers(_to_cannot_tell(inputs, moved))))
    assert check["q2"]["compared"] == 11 - moved
    names = {n.name for n in author_check_rate_numbers({"author_check": check})}
    assert ("AuthorCheckQTwoAgreementPct" in names) is pct
    assert ({"AuthorCheckQTwoAgreeLo", "AuthorCheckQTwoAgreeHi"} <= names) is wilson
    assert not names & {"AuthorCheckQTwoAgreeLo", "AuthorCheckQTwoAgreeHi"} or wilson
    assert {"AuthorCheckQOneAgreementPct", "AuthorCheckQOneAgreeLo", "AuthorCheckQOneAgreeHi"} <= names
    numbers_tex({"review_v1.json": {"author_check": check}},
                (*AUTHOR_CHECK_NUMBERS, *author_check_rate_numbers({"author_check": check})))  # renders, no null


def test_no_rate_macros_without_the_author_check():
    assert author_check_rate_numbers({}) == () and author_check_rate_numbers(None) == ()


def test_the_rule_status_counts(check):
    """RuleHit / RuleNotHit count the pages by the rule's own per-page status, whatever the answer: q1 hit on the 10
    off-carriageway pages, not hit on 3 road pages of the neither stratum; q2 hit on the 10 size pages, not hit on 1
    placement page.  They equal No / Yes here only because every compared page agrees and no page with a rule result
    was answered cannot tell or not applicable."""
    q1, q2 = check["q1"], check["q2"]
    assert (q1["rule_hit"], q1["rule_not_hit"], q2["rule_hit"], q2["rule_not_hit"]) == (10, 3, 10, 1)
    for q in (q1, q2):
        assert q["rule_hit"] + q["rule_not_hit"] + q["rule_no_result_pages"] == check["pages"]


def _page(d, key, status):
    return next(p for p in d["pages"] if p[key]["rule_status"] == status)


def _flip(d, key, status, outcome):
    """A page of ``key`` with rule ``status``: its answer is flipped (yes <-> no) and its outcome set to ``outcome``,
    the summary's agree / disagree following, so every count identity still holds and only the per-page rule decides."""
    page = _page(d, key, status)
    q = page[key]
    q["answer"] = {"yes": "no", "no": "yes"}[q["answer"]]
    s = d[{"q1": "q1_vs_rule4", "q2": "q2_vs_rule5_table"}[key]]
    for a in ("yes", "no"):
        s["answers"][a] = sum(p[key]["answer"] == a for p in d["pages"])
    q["outcome"] = outcome
    agree = sum(p[key]["outcome"] == "agree" for p in d["pages"])
    disagree = sum(p[key]["outcome"] == "disagree" for p in d["pages"])
    s.update(agree=agree, disagree=disagree, agreement=agree / s["compared"],
             disagreements=[{"page": p["page"]} for p in d["pages"] if p[key]["outcome"] == "disagree"])
    return page


@pytest.mark.parametrize("key, status", [("q1", "hit"), ("q1", "not_hit"), ("q2", "not_hit")])
def test_an_outcome_against_the_deciding_rule_status_raises(inputs, key, status):
    """Where the status decides (q1 both sides, q2 not hit): a flipped answer must be a disagreement."""
    ok = copy.deepcopy(inputs)
    _flip(ok["author_check"], key, status, "disagree")
    got = author_check_numbers(ok)
    # the counts follow the rule's status, not the answers
    assert (got[key]["rule_hit"], got[key]["rule_not_hit"]) == {"q1": (10, 3), "q2": (10, 1)}[key]
    assert got[key]["yes" if status == "hit" else "no"] == {"q1": (4, 11), "q2": (2, 11)}[key][status == "not_hit"]
    bad = copy.deepcopy(inputs)
    page = _flip(bad["author_check"], key, status, "agree")
    answer = page[key]["answer"]
    with pytest.raises(ReviewError, match=f"{key} page {page['page']}: answer {answer} with rule {status} is agree, "
                       "not disagree"):
        author_check_numbers(bad)


def test_q2_hit_does_not_decide_the_outcome(inputs):
    """q2's "hit" is rule 5's (the table or the deck out of range) while q2 compares the table only, so a yes on a
    hit page may agree (a deck-only hit, study/author_check/score.py): accepted either way."""
    for outcome in ("agree", "disagree"):
        d = copy.deepcopy(inputs)
        _flip(d["author_check"], "q2", "hit", outcome)
        assert author_check_numbers(d)["q2"]["rule_hit"] == 10
