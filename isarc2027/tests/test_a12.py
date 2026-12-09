"""A12 (PM ruling R418 and the paper lane's names): the defect mutants by placement, the parents over all five seeds,
the equivalent mutants by parent, the per-operator results file (analysis/sample_checks.py) and their macros (add-only);
Table 2's "Failed (checker)" head and known-fault qualifier, Table 1's checker groups defined in the note."""

import copy
import csv
import io
import json
import re
from pathlib import Path

import pytest

from analysis.paper_numbers import A12_NUMBERS, NUMBERS, numbers_tex
from analysis.review_v1 import ReviewError
from analysis.rq1_detection import table_rq1_tex
from analysis.sample_checks import (OPERATOR_COLUMNS, OPERATOR_RESULTS, load_sample_inputs, operator_results_csv,
                                    sample_checks)
from analysis.taxonomy import GROUP_WORDS, groups_tex, table_coverage_tex

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def inputs():
    return load_sample_inputs(REPO)


@pytest.fixture(scope="module")
def checks(review):
    return review["sample_checks"]


@pytest.fixture(scope="module")
def macros(review):
    tex = numbers_tex({"review_v1.json": review}, A12_NUMBERS)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


A12_MACROS = {
    "ModeSceneOnlyN": "30", "ModeSceneOnlyMatchedK": "24", "ModeSceneOnlyMissK": "0",
    "ModeGoalSceneN": "22", "ModeGoalSceneMatchedK": "20", "ModeGoalSceneMissK": "0",
    "ModeSceneOnlyXN": "10", "ModeSceneOnlyXMatchedK": "2", "ModeSceneOnlyXMissK": "2",
    "ModeGoalSceneXN": "2", "ModeGoalSceneXMatchedK": "2", "ModeGoalSceneXMissK": "0",
    "ParentsAllSeedsLaunches": "40", "ParentsAllSeedsExcluded": "0", "ParentsAllSeedsRuns": "40",
    "ParentsAllSeedsFailK": "0", "ParentsAllSeedsNoKnownFaultRuns": "30", "ParentsAllSeedsNoKnownFaultFailK": "0",
    "ParentsAllSeedsKnownFaultRuns": "10", "ParentsAllSeedsKnownFaultFailK": "0",
    "EquivParentsHumanoid": "2", "EquivMutantsOnHumanoidK": "12", "EquivParentRuns": "119",
    "EquivRunsOnHumanoidK": "60", "EquivParentRunsStableK": "119", "EquivParentRunsStableHumanoidK": "60",
}
# the names the paper lane uses (brief A12, "Additions"): every one must exist
PAPER_NAMES = ("ModeSceneOnlyMatchedK", "ModeSceneOnlyN", "ModeGoalSceneMatchedK", "ModeGoalSceneN",
               "ParentsAllSeedsRuns", "ParentsAllSeedsFailK", "EquivParentsHumanoid", "EquivParentRunsStableK",
               "EquivParentRuns")


def test_the_a12_macros_are_pinned_registered_once_and_add_only(macros):
    names = [n.name for n in A12_NUMBERS]
    assert len(names) == len(set(names)) and set(names) == set(A12_MACROS)
    assert macros == A12_MACROS
    assert set(PAPER_NAMES) <= set(names)
    every = [n.name for n in NUMBERS]
    assert len(every) == len(set(every))
    older = {(n.source, n.path) for n in NUMBERS if n.name not in set(names)}
    assert not [n.name for n in A12_NUMBERS if (n.source, n.path) in older]  # no older macro read anew
    assert all(n.meaning and n.source == "review_v1.json" and n.path[0] == "sample_checks" for n in A12_NUMBERS)


def test_the_macros_are_in_macros_tsv():
    tsv = dict(line.split("\t")[:2] for line in (REPO / "data/derived/macros.tsv").read_text().splitlines())
    assert {k: tsv[k] for k in A12_MACROS} == A12_MACROS
    # the values the new names restate (aliases by value): Table 2's rows and EquivRuns
    assert tsv["EquivParentRuns"] == tsv["EquivRuns"] == "119" and tsv["EquivRunFailCheckerK"] == "0"
    assert int(tsv["ModeSceneOnlyN"]) + int(tsv["ModeGoalSceneN"]) == int(tsv["WpOneVThreeMatchedNoParseFN"])
    assert int(tsv["ModeSceneOnlyMatchedK"]) + int(tsv["ModeGoalSceneMatchedK"]) == int(
        tsv["WpOneVThreeMatchedNoParseFK"])
    assert int(tsv["ModeSceneOnlyXN"]) + int(tsv["ModeGoalSceneXN"]) == int(tsv["WpOneVThreeMatchedNoParseXN"])
    assert int(tsv["ModeSceneOnlyXMatchedK"]) + int(tsv["ModeGoalSceneXMatchedK"]) == int(
        tsv["WpOneVThreeMatchedNoParseXK"])
    assert tsv["EquivParentsHumanoid"] == "2" and tsv["SampleEquivParentsWith"] == "4"


def test_the_committed_json_note_and_csv_are_what_the_functions_compute(review, inputs, checks):
    assert sample_checks(review, inputs) == checks
    assert (REPO / OPERATOR_RESULTS).read_text(encoding="utf-8") == operator_results_csv(checks)


# ---------- the identities ----------

def test_the_placements_add_up_to_table_2(checks, review):
    bp = checks["by_placement"]
    rows = review["rq1_detection"]["rows"]
    for row in ("F", "X"):
        judge = rows[row]["judges"]["verify_v3"]
        assert sum(bp[p][row]["n"] for p in ("scene_only", "goal_and_scene")) == rows[row]["n"]
        assert sum(bp[p][row]["matched"] for p in ("scene_only", "goal_and_scene")) == judge["matched"]["k"]
        assert sum(bp[p][row]["missed"] for p in ("scene_only", "goal_and_scene")) == judge["missed"]
        for p in ("scene_only", "goal_and_scene"):
            t = bp[p][row]
            assert t["n"] == t["blocked"] + t["executed"] and t["executed"] == t["failed"] + t["missed"]
    # the registered secondary outcome as wp1_batch1 stores it
    stored = review["wp1_batch1"]["by_placement"]
    assert bp["scene_only"]["X"]["missed"] == stored["scene_only"]["x"]["mutant"]["c"] == 2


def test_a_placement_that_does_not_add_up_is_refused(review, inputs):
    bad = copy.deepcopy(review)
    bad["wp1_batch1"]["by_placement"]["scene_only"]["f1_f13"]["mutant"]["c"] = 1
    with pytest.raises(ReviewError, match="by_placement"):
        sample_checks(bad, inputs)
    bad = copy.deepcopy(review)
    bad["rq1_detection"]["rows"]["X"]["n"] = 13
    with pytest.raises(ReviewError, match="Table 2's row"):
        sample_checks(bad, inputs)


def test_forty_parent_launches_none_failed(checks):
    ps = checks["parents_all_seeds"]
    assert ps["all"] == {"launches": 40, "excluded": 0, "runs": 40, "failed": 0}
    assert ps["no_known_fault"] == {"launches": 30, "excluded": 0, "runs": 30, "failed": 0}
    assert ps["known_fault"] == {"launches": 10, "excluded": 0, "runs": 10, "failed": 0}
    assert ps["seeds"] == [11, 22, 33, 44, 55]


def test_a_parent_verdict_unlike_its_launch_row_is_refused(review, inputs):
    bad = copy.deepcopy(review)
    bad["wp1_batch1"]["parents"][0]["verdicts"][2] = "fail"
    with pytest.raises(ReviewError, match="the launch row gives pass"):
        sample_checks(bad, inputs)
    rows = copy.deepcopy(inputs)
    rows["batch_rows"]["parents"][0]["passed"] = False  # a failed launch the summary does not have
    with pytest.raises(ReviewError, match="the summary pass"):
        sample_checks(review, rows)


def test_the_119_equivalent_runs_by_parent(checks, review):
    ep = checks["equivalent_parents"]
    assert ep["runs"] == review["rq1_detection"]["equivalent_runs"]["n"] == 119
    assert sum(p["runs"] for p in ep["parents"]) == 119 and sum(p["mutants"] for p in ep["parents"]) == 24
    assert [(p["parent"], p["robot"]) for p in ep["parents"]] == [
        ("i27-s5-w1", "humanoid"), ("i27-s8-w1", "vehicle"), ("s31-c5", "humanoid"), ("s31-c8", "vehicle")]
    assert (ep["humanoid_parents"], ep["humanoid_mutants"], ep["humanoid_runs"]) == (2, 12, 60)
    assert ep["stable"] == 119 and ep["humanoid_stable"] == 60 and ep["checker_failed_relative"] == 0
    assert ep["excluded"] == [{"mutant": "eq_sun_elevation__s31-c8__scene_only", "seed": 44}]
    assert sorted(p["parent"] for p in ep["parents"]) == checks["composition"]["equivalent"][
        "parents_no_known_fault_with_equivalents"]


def test_an_equivalent_run_unlike_its_parent_is_not_stable(review, inputs):
    bad = copy.deepcopy(review)
    (m,) = [m for m in bad["wp1_batch1"]["mutants"] if m["mutant_id"] == "eq_sun_dimmer__s31-c5__scene_only"]
    m["runs"][0]["verdict"] = "fail"
    out = sample_checks(bad, inputs)["equivalent_parents"]
    assert out["stable"] == 118 and out["humanoid_stable"] == 59


def test_the_note_has_the_a12_section(checks):
    note = (REPO / "data/derived/sample_checks.md").read_text(encoding="utf-8")
    section = note.split("## 6. ")[1]
    for text in ("scene only: F matched 24/30, missed 0", "X matched 2/10, missed 2", "goal and scene: F matched 20/22",
                 "40 launches, 40 counted, 0 excluded; the checker failed 0 of 40 (no known fault 0/30, known fault "
                 "0/10)", "2 of them are humanoid (i27-s5-w1, s31-c5): 12 of the 24 equivalent mutants and 60 of the "
                 "119 counted runs", "equals the same-seed parent run's in 119 of 119 runs",
                 "slab: walk towards an unprotected edge", "data/derived/operator_results.csv"):
        assert text in section, text


# ---------- the per-operator results file ----------

def _csv_rows():
    return list(csv.DictReader(io.StringIO((REPO / OPERATOR_RESULTS).read_text(encoding="utf-8"))))


def test_the_operator_file_has_every_operator_and_adds_up(review):
    rows = _csv_rows()
    assert tuple(rows[0]) == OPERATOR_COLUMNS
    wp1 = review["wp1_batch1"]
    assert len({r["operator"] for r in rows}) == 34 == len(wp1["by_operator"]) + len(wp1["d3"]["operators"])
    assert {r["kind"] for r in rows} == {"defect", "equivalent", "not applicable"}
    t2 = review["rq1_detection"]["rows"]
    for row, sel in (("F", [r for r in rows if r["kind"] == "defect" and r["class"] != "X"]),
                     ("X", [r for r in rows if r["kind"] == "defect" and r["class"] == "X"])):
        assert sum(int(r["mutants"]) for r in sel) == t2[row]["n"]
        assert sum(int(r["blocked"]) for r in sel) == t2[row]["blocked"]
        assert sum(int(r["missed"]) for r in sel) == t2[row]["judges"]["verify_v3"]["missed"]
        assert sum(int(r["matched"]) for r in sel) == t2[row]["judges"]["verify_v3"]["matched"]["k"]
    eq = [r for r in rows if r["kind"] == "equivalent"]
    assert sum(int(r["mutants"]) for r in eq) == t2["equivalent"]["n"] and {r["class"] for r in eq} == {"F13"}
    # Table 1's letters
    letters = {"blocked": "B", "all": "M", "some": "S", "none": "N"}
    marks = {op: letters[o] for o, op in ((o, op) for r in review["taxonomy"]["rows"].values()
                                         for op, o in r["operator_outcomes"].items())}
    assert {r["operator"]: r["outcome"] for r in rows if r["kind"] == "defect"} == marks
    assert all(r["outcome"] == "" for r in rows if r["kind"] != "defect")


def test_the_operator_file_holds_no_internal_names():
    text = (REPO / OPERATOR_RESULTS).read_text(encoding="utf-8")
    assert text.isascii()
    for word in ("verify_v3", "eval_v4", "SceneLab", "/mnt", "Lane", "PM", "WP"):
        assert word not in text, word


# ---------- the table blocks ----------

def test_table_2_head_names_the_checker_and_the_known_fault(review):
    table = table_rq1_tex(review["rq1_detection"])
    assert "Executed & \\begin{tabular}[b]{@{}c@{}}Failed\\\\(checker)\\end{tabular} & " in table
    assert "(known-fault parents: an unseeded fault, the template's table height)" in table
    assert "\\raggedright Known-fault parents & 2 & 0 & 2 & 0 & 0/2 [0.00, 0.66] \\\\" in table  # the row unchanged


def test_table_1_defines_the_checker_groups_it_shows(review):
    cov = review["taxonomy"]
    shown = {e["id"] for r in cov["rows"].values() for e in r["checker"]}
    assert shown == {"fidelity", "build", "setup", "contact", "hazard", "outcome"}
    fidelity, groups = groups_tex(cov)
    assert fidelity == "fidelity, the built scene against the hidden task-truth record"
    assert [g.split(",")[0] for g in groups.split("; ")] == ["build", "setup", "contact", "hazard", "outcome"]
    assert f"compile fidelity ({fidelity}) and predicate groups (our grouping: {groups});" in table_coverage_tex(cov)
    checker = cov["checks"]["checker"]
    shorts = {g["id"]: g["short"] for g in checker["predicate_groups"]} | {"fidelity": checker["fidelity"]["short"]}
    assert all(cue in shorts[g] for g, (_, cue) in GROUP_WORDS.items())  # the words come from checks.json


def test_a_group_without_words_or_with_another_definition_is_refused(review):
    cov = copy.deepcopy(review["taxonomy"])
    (setup,) = [g for g in cov["checks"]["checker"]["predicate_groups"] if g["id"] == "setup"]
    setup["short"] = "something else"
    with pytest.raises(ReviewError, match="setup"):
        groups_tex(cov)
