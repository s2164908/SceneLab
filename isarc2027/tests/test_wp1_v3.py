import copy
import json
import re
import shutil
from pathlib import Path

import pytest

from analysis import wp1_v3
from analysis.stats import wilson_interval
from analysis.wp1_v3 import (
    KNOWN_ERROR_BASES,
    NOT_APPLICABLE,
    SEEDS,
    Wp1Error,
    fidelity_elements,
    judge_equivalent_run,
    judge_failed_run,
    parse_run,
    summarize,
    wp1_batch1_summary,
)

REPO = Path(__file__).resolve().parent.parent

# ---------- a small world: summarize() on synthetic inputs ----------

OPERATORS = {
    "op_block": ("F1", "wrong", ["b1"], ["scene_only", "goal_and_scene"]),
    "op_run": ("F2", "wrong", ["b1", "b2"], ["scene_only"]),
    "op_x": ("X", "wrong", ["b1"], ["scene_only"]),
    "op_fid": ("F7", "wrong", ["b1"], ["goal_and_scene"]),
    "op_na": ("F2", "wrong", ["b1"], ["scene_only"]),
    "eq": ("none", "equivalent", ["b1", "b2", "kb"], ["scene_only"]),
}
CHECKS = {
    ("op_block", "scene_only"): {"contract_reason_regex": r"built hazards differ.*required=\['cliff'\]"},
    ("op_block", "goal_and_scene"): {"contract_reason_regex": None},
    ("op_run", "scene_only"): {"execution_predicates": ["p1", "p2"]},
    ("op_x", "scene_only"): {"execution_predicates": ["px"]},
    ("op_fid", "goal_and_scene"): {
        "execution_predicates": ["pf"], "fidelity_fields": [{"element_id": "box_mass", "pointer": "/x"}],
    },
    ("op_na", "scene_only"): {"contract_reason_regex": "never mind"},
    ("eq", "scene_only"): {},
}
PARENT_BASES = ("b1", "b2", "kb")


def _id(op, base, placement):
    return f"{op}__{base}__{placement}"


def R(passed=True, failed=(), fid=True, error=None, errored=False, incomplete=False):
    """A launch spec: passed / failed predicates / compile_fidelity / error text / errored / no verdict."""
    return {"passed": None if (errored or incomplete) else passed, "failed": list(failed), "fid": fid,
            "error": error, "errored": errored}


P = R()
F1 = R(False, ["p1"])  # fails a registered predicate of op_run
OTHER = R(False, ["zz"])  # fails a predicate nobody registered
FID = R(False, ["pf"], fid=False, error="numeric obligation differs from the build: obligation_goal:box_mass:0.04!=0.4")
UNKNOWN_FID = R(False, [], fid=False)


def _launch_rows(item_id, specs):
    return [{
        "item_id": item_id, "seed": seed, "launch": 1, "errored": s["errored"], "passed": s["passed"],
        "failed_predicates": s["failed"] if s["passed"] is False else [], "compile_fidelity": s["fid"],
        "error": s["error"],
    } for seed, s in zip(SEEDS, specs, strict=True)]


def _parsed(spec):
    """One launch spec as parse_run() gives it."""
    return parse_run(_launch_rows("m", [spec] * len(SEEDS))[0], "w")


def _item(item_id, specs, task_id=None, **extra):
    counted = [s for s in specs if s["passed"] is not None]
    passes = sum(s["passed"] for s in counted)
    item = {
        "item_id": item_id, "task_id": task_id, "candidate_id": f"cand-{item_id}", "scene_sha256": "s", "goal_sha256": "g",
        "launches": 5, "errored": sum(s["errored"] for s in specs), "verdict_launches": len(counted), "passes": passes,
        "seeds": list(SEEDS), "status": "completed" if len(counted) == 5 else "incomplete", "superseded": [],
        "majority_pass": passes * 2 > len(counted) if len(counted) % 2 == 1 else None,
    }
    return item | extra


def world(mutants=None, parents=None, errors=None, rejected=None):
    """Inputs of summarize(): ``mutants`` {(op, base, placement): [5 specs]} (executed), ``parents`` {base: [5
    specs]} (all pass unless given), ``rejected`` {(op, base, placement): error text} (blocked)."""
    mutants, rejected = dict(mutants or {}), dict(rejected or {})
    parents = {b: [P] * 5 for b in PARENT_BASES} | dict(parents or {})
    operators = {"operators": [
        {"operator_id": op, "failure_class": cls, "ground_truth": truth, "bases": bases, "placements": placements}
        for op, (cls, truth, bases, placements) in OPERATORS.items()
    ]}
    checks = {"rows": [
        {"operator_id": op, "placement": placement, "kind": OPERATORS[op][1], "contract_reason_regex": None,
         "execution_predicates": [], "fidelity_fields": [], **spec}
        for (op, placement), spec in CHECKS.items()
    ]}
    rows, items, launch_rows = [], [], []
    for op, (cls, truth, bases, placements) in OPERATORS.items():
        for base in bases:
            for placement in placements:
                key = (op, base, placement)
                mutant = _id(*key)
                rows.append({
                    "mutant_id": mutant, "operator_id": op, "base_task_id": base, "placement": placement,
                    "ground_truth": truth, "failure_class": cls, "candidate_id": f"cand-{mutant}",
                    "scene_sha256": "s", "goal_sha256": "g",
                    "contract": {"rejected": key in rejected, "error": rejected.get(key)},
                })
                if key in mutants:
                    items.append(_item(mutant, mutants[key]))
                    launch_rows += _launch_rows(mutant, mutants[key])
    parent_items = [_item(f"parent__{b}", specs, task_id=b) for b, specs in parents.items()]
    parent_rows = [r for b, specs in parents.items() for r in _launch_rows(f"parent__{b}", specs)]
    parents_items = {"items": [{"item_id": i["item_id"], "task_id": i["task_id"]} for i in parent_items]}
    return {
        "manifest": {"rows": rows}, "mutants": {"items": items, "rows": launch_rows},
        "parents": {"items": parent_items, "rows": parent_rows}, "parents_items": parents_items,
        "operators": operators, "checks": checks,
    }


def run(w):
    return summarize(w["manifest"], w["mutants"], w["parents"], w["parents_items"], w["operators"], w["checks"])


@pytest.fixture(autouse=True)
def _small_world(request, monkeypatch):
    """The synthetic tests use a world with one not-applicable operator and one known-error base; the tests of the
    real data (``real``, or copies under ``tmp_path``) use the registered ones."""
    if {"real", "tmp_path"} & set(request.fixturenames):
        return
    monkeypatch.setattr(wp1_v3, "NOT_APPLICABLE", {"op_na": "reason of D3"})
    monkeypatch.setattr(wp1_v3, "KNOWN_ERROR_BASES", ("kb",))


def _blocked_all(extra=None):
    """Every combination of op_block and op_na blocked; the matching text for op_block scene_only."""
    return {
        ("op_block", "b1", "scene_only"): "SpecInvalidError: built hazards differ from the goal: built=[], "
        "required=['cliff']",
        ("op_block", "b1", "goal_and_scene"): "CapabilityRejection: anything",
        ("op_na", "b1", "scene_only"): "ValueError: out of the grammar",
    } | (extra or {})


def _executed_default():
    """Everything else executed: op_run passes everywhere, op_x and op_fid too, the equivalents too."""
    return {
        ("op_run", "b1", "scene_only"): [F1] * 5, ("op_run", "b2", "scene_only"): [P] * 5,
        ("op_x", "b1", "scene_only"): [P] * 5, ("op_fid", "b1", "goal_and_scene"): [FID] * 5,
        ("eq", "b1", "scene_only"): [P] * 5, ("eq", "b2", "scene_only"): [P] * 5, ("eq", "kb", "scene_only"): [P] * 5,
    }


def _summary(mutants=None, parents=None, rejected=None):
    return run(world(_executed_default() | (mutants or {}), parents, rejected=_blocked_all(rejected)))


def _mutant(summary, op, base, placement):
    return next(m for m in summary["mutants"] if m["mutant_id"] == _id(op, base, placement))


# ---------- not_applicable (D3) ----------


def test_not_applicable_operators_are_out_of_every_count_and_get_a_row():
    s = _summary()
    assert s["counts"]["not_applicable_combos"] == 1 and s["counts"]["combos"] == 10
    assert all(m["operator_id"] != "op_na" for m in s["mutants"])
    assert "op_na" not in s["by_operator"] and s["counts"]["w_in_sample"] == 6
    # 2 blocked (op_block) + 4 executed W (op_run x2, op_x, op_fid); the op_na combination is not among them
    assert (s["w"]["all"]["mutant"]["n"], s["w"]["all"]["mutant"]["a"]) == (6, 2)
    (row,) = s["d3"]["operators"]
    assert row == {
        "operator_id": "op_na", "failure_class": "F2", "placements": ["scene_only"], "bases": ["b1"], "combos": 1,
        "blocked": 1, "executed": 0, "rejected_by": ["ValueError"], "reason": "reason of D3",
    }
    assert s["does_not_fit"]["not_applicable_executed"] == []


def test_an_executed_not_applicable_combination_is_listed_and_still_excluded():
    blocked = _blocked_all()
    del blocked[("op_na", "b1", "scene_only")]
    s = run(world(_executed_default() | {("op_na", "b1", "scene_only"): [F1] * 5}, rejected=blocked))
    assert s["does_not_fit"]["not_applicable_executed"] == [_id("op_na", "b1", "scene_only")]
    # the executed op_na combination is not among the runs: only op_run b1 and op_fid b1 fail, 5 runs each
    assert s["w"]["all"]["mutant"]["n"] == 6 and s["w"]["all"]["run"]["b"] == 10


def test_the_real_not_applicable_operators_are_the_eight_of_d3():
    assert set(NOT_APPLICABLE) == {
        "truck_scripted", "sensor_blinded", "humanoid_pushed", "stabiliser_boosted", "road_supergrip",
        "drop_reduced", "slab_supergrip", "speed_exceeded",
    }
    assert all(NOT_APPLICABLE.values())


# ---------- truth class, X reported apart ----------


def test_x_class_is_reported_apart_from_f1_f13_and_together():
    s = _summary()
    f, x, both = (s["w"][g]["mutant"] for g in ("f1_f13", "x", "all"))
    assert (f["n"], x["n"], both["n"]) == (5, 1, 6)
    assert (f["c"], x["c"], both["c"]) == (1, 1, 2)  # op_run b2 passes, op_x passes
    assert both["miss"]["k"] == f["miss"]["k"] + x["miss"]["k"] == 2
    assert [m["x_class"] for m in s["mutants"] if m["operator_id"] == "op_x"] == [True]
    assert s["by_failure_class"]["X"]["mutant"]["n"] == 1 and list(s["by_failure_class"]) == ["F1", "F2", "F7", "X"]
    assert s["by_operator"]["op_x"]["x_class"] is True and s["by_operator"]["op_run"]["x_class"] is False
    assert s["c"]["clean"]["mutant"]["n"] == 2 and s["w"]["all"]["mutant"]["n"] == 6


# ---------- contract pre-check rejection: outcome (a) ----------


def test_a_rejection_is_a_detection_and_matches_iff_its_text_matches_the_regex():
    s = _summary()
    first = _mutant(s, "op_block", "b1", "scene_only")
    assert (first["outcome"], first["detected"], first["matched_no_parse"], first["blocked_match"]) == ("a", True, True, "regex")
    second = _mutant(s, "op_block", "b1", "goal_and_scene")  # no regex registered for this placement
    assert (second["outcome"], second["detected"], second["matched_no_parse"], second["blocked_match"]) == (
        "a", True, False, "no_regex")
    assert s["does_not_fit"]["blocked_no_regex"] == [second["mutant_id"]]
    s = _summary(rejected={("op_block", "b1", "scene_only"): "SpecInvalidError: built hazards differ: built=[]"})
    third = _mutant(s, "op_block", "b1", "scene_only")
    assert (third["detected"], third["matched_no_parse"], third["blocked_match"]) == (True, False, "no_match")
    assert s["does_not_fit"]["blocked_regex_no_match"] == [third["mutant_id"]]
    assert s["w"]["all"]["mutant"]["a"] == 2 and s["w"]["all"]["mutant"]["a_matched"] == 0
    assert s["w"]["all"]["run"]["a_unmatched"] == 10 and s["w"]["all"]["run"]["matched"]["no_parse"]["k"] == 5 + 5  # + op_fid, op_run


def test_the_regex_is_searched_with_python_re_search():
    """Anywhere in the text, case sensitive, ``.`` does not cross a newline."""
    text = "ValueError: x\nbuilt hazards differ from the goal: built=[],\nrequired=['cliff']"
    s = _summary(rejected={("op_block", "b1", "scene_only"): text})
    assert _mutant(s, "op_block", "b1", "scene_only")["matched_no_parse"] is False
    s = _summary(rejected={("op_block", "b1", "scene_only"): "prefix BUILT hazards differ ... required=['cliff']"})
    assert _mutant(s, "op_block", "b1", "scene_only")["matched_no_parse"] is False


def test_a_blocked_mutant_is_five_runs_at_run_level():
    s = _summary()
    run_level, mutant_level = s["w"]["all"]["run"], s["w"]["all"]["mutant"]
    assert run_level["a"] == 5 * mutant_level["a"] == 10
    assert run_level["n"] == run_level["a"] + run_level["b"] + run_level["c"]
    # op_block scene_only blocked and matched (5 runs); op_run b1 and op_fid b1 5 matching failures each
    assert run_level["matched"]["no_parse"]["k"] == 5 + 5 + 5
    assert run_level["detected"]["k"] == run_level["a"] + run_level["b"]


# ---------- counted launches, excluded launches ----------


def test_errored_and_incomplete_launches_are_excluded_and_counted_per_item():
    errored = R(errored=True)
    incomplete = R(incomplete=True)
    s = _summary({("op_run", "b1", "scene_only"): [F1, F1, F1, errored, incomplete]})
    m = _mutant(s, "op_run", "b1", "scene_only")
    assert (m["counted"], m["excluded"], m["failed"], m["majority"]) == (3, 2, 3, "fail")
    assert [r["verdict"] for r in m["runs"]] == ["fail", "fail", "fail", "excluded", "excluded"]
    assert [r.get("exclusion") for r in m["runs"]][3:] == ["errored", "incomplete"]
    assert s["counts"]["excluded_launches"] == 2 and s["counts"]["counted_launches"] == 35 - 2
    assert s["w"]["all"]["run"]["excluded_launches"] == 2
    assert [e["kind"] for e in s["does_not_fit"]["excluded_launches"]] == ["errored", "incomplete"]
    # runs: a (2 x 5) + op_run b1 (3 counted) + b2 + op_x + op_fid (5 each); failed: op_run b1 (3) + op_fid (5)
    assert s["w"]["all"]["run"]["b"] == 3 + 5 and s["w"]["all"]["run"]["n"] == 2 * 5 + 3 + 5 + 5 + 5


def test_a_mutant_with_no_counted_run_has_no_verdict_and_is_not_in_the_denominator():
    s = _summary({("op_run", "b2", "scene_only"): [R(errored=True)] * 5})
    m = _mutant(s, "op_run", "b2", "scene_only")
    assert (m["outcome"], m["majority"]) == (None, "no verdict")
    assert s["w"]["all"]["mutant"]["no_verdict"] == 1 and s["w"]["all"]["mutant"]["n"] == 5
    assert s["does_not_fit"]["mutants_without_verdict"] == [m["mutant_id"]]


def test_the_items_own_counters_must_equal_the_launch_rows():
    w = world(_executed_default(), rejected=_blocked_all())
    w["mutants"]["items"][0]["passes"] += 1
    with pytest.raises(Wp1Error, match="passes is"):
        run(w)
    w = world(_executed_default(), rejected=_blocked_all())
    w["mutants"]["items"][0]["superseded"] = ["x"]
    with pytest.raises(Wp1Error, match="superseded"):
        run(w)
    w = world(_executed_default(), rejected=_blocked_all())
    w["mutants"]["items"][0]["majority_pass"] = not w["mutants"]["items"][0]["majority_pass"]
    with pytest.raises(Wp1Error, match="majority_pass"):
        run(w)


# ---------- mutant level: strictly more than half, ties ----------


@pytest.mark.parametrize(
    ("specs", "outcome", "majority"),
    [
        ([F1, F1, F1, P, P], "b", "fail"),
        ([F1, F1, P, P, P], "c", "pass"),
        ([F1, F1, P, P, R(errored=True)], "c", "tie"),  # 2 of 4: a tie is not detected
        ([F1, F1, F1, P, R(errored=True)], "b", "fail"),  # 3 of 4
        ([F1, P, P, R(errored=True), R(errored=True)], "c", "pass"),
        ([F1, F1, R(errored=True), R(errored=True), R(errored=True)], "b", "fail"),  # 2 of 2
        ([F1, P, R(errored=True), R(errored=True), R(errored=True)], "c", "tie"),  # 1 of 2
    ],
)
def test_detected_iff_strictly_more_than_half_of_the_counted_runs_failed(specs, outcome, majority):
    m = _mutant(_summary({("op_run", "b1", "scene_only"): specs}), "op_run", "b1", "scene_only")
    assert (m["outcome"], m["majority"], m["detected"]) == (outcome, majority, outcome == "b")


def test_matched_iff_strictly_more_than_half_of_the_counted_runs_are_matching_failures():
    # 5 failed runs but only 2 on a registered predicate: detected, not matched
    specs = [F1, F1, OTHER, OTHER, OTHER]
    s = _summary({("op_run", "b1", "scene_only"): specs})
    m = _mutant(s, "op_run", "b1", "scene_only")
    assert (m["detected"], m["matched_no_parse"], m["matching_no_parse"], m["failed"]) == (True, False, 2, 5)
    assert s["w"]["all"]["mutant"]["b_unmatched"]["no_parse"] == 1 and s["w"]["all"]["run"]["unmatched_failures"]["no_parse"] == 3
    # 3 of 5 matching: matched
    m = _mutant(_summary({("op_run", "b1", "scene_only"): [F1, F1, F1, OTHER, P]}), "op_run", "b1", "scene_only")
    assert (m["detected"], m["matched_no_parse"]) == (True, True)
    # 2 of 4 counted matching: a tie, not matched, even though 4 of 4 failed
    specs = [F1, F1, OTHER, OTHER, R(errored=True)]
    m = _mutant(_summary({("op_run", "b1", "scene_only"): specs}), "op_run", "b1", "scene_only")
    assert (m["detected"], m["matched_no_parse"], m["matching_no_parse"], m["counted"]) == (True, False, 2, 4)


def test_rates_carry_their_wilson_intervals():
    s = _summary()
    for unit in ("mutant", "run"):
        t = s["w"]["all"][unit]
        rates = [t["miss"], t["detected"], *t["matched"].values(), *t["matched_raw"].values()]
        assert set(t["matched"]) == set(t["matched_raw"]) == {"no_parse", "parsed"}
        for rate in rates:
            k, n = rate["k"], rate["n"]
            assert rate["wilson95"] == pytest.approx(list(wilson_interval(k, n)), abs=1e-6)
            assert rate["rate"] == pytest.approx(k / n)
    assert wp1_v3._rate(0, 0) == {"k": 0, "n": 0, "rate": None, "wilson95": None}
    assert s["w"]["all"]["mutant"]["miss"]["k"] + s["w"]["all"]["mutant"]["detected"]["k"] == 6


# ---------- matching execution failure, parent-relative (D2) ----------


def test_a_failed_predicate_that_also_fails_on_the_same_seed_parent_does_not_match():
    parent = [P, R(False, ["p1"]), P, P, P]  # the parent of b1 fails p1 on seed 22
    s = _summary({("op_run", "b1", "scene_only"): [F1] * 5}, parents={"b1": parent})
    m = _mutant(s, "op_run", "b1", "scene_only")
    assert [r["matching_no_parse"] for r in m["runs"]] == [True, False, True, True, True]
    assert [r["raw_matching_no_parse"] for r in m["runs"]] == [True] * 5
    assert (m["matching_no_parse"], m["raw_matching_no_parse"], m["matched_no_parse"], m["raw_matched_no_parse"]) == (4, 5, True, True)
    assert s["w"]["all"]["run"]["unmatched_failures"]["no_parse"] == 1
    assert s["w"]["all"]["run"]["matched"]["no_parse"]["k"] == 5 + 4 + 5  # blocked op_block, op_run b1, op_fid b1
    # a parent failure on another seed does not mask: the masking is per seed
    assert _mutant(s, "op_run", "b2", "scene_only")["matching_no_parse"] == 0


def test_a_second_registered_predicate_that_the_parent_passes_still_matches():
    parent = [R(False, ["p1"])] * 5
    s = _summary({("op_run", "b1", "scene_only"): [R(False, ["p1", "p2"])] * 5}, parents={"b1": parent})
    m = _mutant(s, "op_run", "b1", "scene_only")
    assert m["matching_no_parse"] == 5 and m["matched_no_parse"] is True
    s = _summary({("op_run", "b1", "scene_only"): [F1] * 5}, parents={"b1": parent})
    assert _mutant(s, "op_run", "b1", "scene_only")["matching_no_parse"] == 0
    assert _mutant(s, "op_run", "b1", "scene_only")["raw_matching_no_parse"] == 5
    assert s["w"]["all"]["mutant"]["matched"]["no_parse"]["k"] < s["w"]["all"]["mutant"]["matched_raw"]["no_parse"]["k"]


def test_a_failure_on_an_unregistered_predicate_is_an_unmatched_failure():
    s = _summary({("op_run", "b1", "scene_only"): [OTHER] * 5})
    m = _mutant(s, "op_run", "b1", "scene_only")
    assert (m["detected"], m["matched_no_parse"], m["matching_no_parse"], m["raw_matching_no_parse"]) == (True, False, 0, 0)
    assert s["w"]["all"]["run"]["unmatched_failures"]["no_parse"] == 5


def test_a_failure_with_no_registered_predicate_at_all_is_unmatched():
    s = _summary({("op_x", "b1", "scene_only"): [R(False, ["px"])] * 4 + [OTHER]})
    assert _mutant(s, "op_x", "b1", "scene_only")["matching_no_parse"] == 4
    check = {"execution_predicates": [], "fidelity_fields": []}
    judged = judge_failed_run(_parsed(OTHER), check, _parsed(P))
    assert judged["matching_no_parse"] is False and judged["raw_matching_no_parse"] is False


# ---------- the fidelity route ----------


def test_fidelity_elements_are_those_the_error_text_names():
    text = "numeric obligation differs: obligation_goal:box_mass:0.04!=0.4, obligation_as_built:box_mass:0.0400!=0.4"
    assert fidelity_elements(text) == {"box_mass"}
    assert fidelity_elements("obligation_scene:shoreline:5.0!=18.0, obligation_goal:a_b:1") == {"shoreline", "a_b"}
    for none in (None, "", "PlayMode episode failed", "unintended contact at start: at_start_undeclared:a/b"):
        assert fidelity_elements(none) == frozenset()


def test_a_listed_fidelity_element_that_failed_matches_in_the_parsed_reading_only():
    named = R(False, ["other"], fid=False, error="obligation_goal:box_mass:0.04!=0.4")
    s = _summary({("op_fid", "b1", "goal_and_scene"): [named] * 5})
    m = _mutant(s, "op_fid", "b1", "goal_and_scene")
    assert (m["matching_no_parse"], m["matching_parsed"]) == (0, 5)
    assert (m["raw_matching_no_parse"], m["raw_matching_parsed"]) == (0, 5)
    assert (m["matched_no_parse"], m["matched_parsed"], m["matched_via"]) == (False, True, "fidelity_parsed")
    assert [r["matched_via"] for r in m["runs"]] == ["fidelity_parsed"] * 5
    assert [r["fidelity_elements"] for r in m["runs"]] == [["box_mass"]] * 5
    assert [r["compile_fidelity"] for r in m["runs"]] == [False] * 5
    assert s["does_not_fit"]["fidelity_element_unknown"] == []
    # both readings in every tally; the difference is this mutant, its 5 runs
    mutant, run_level = s["w"]["all"]["mutant"], s["w"]["all"]["run"]
    assert mutant["matched"]["parsed"]["k"] - mutant["matched"]["no_parse"]["k"] == 1
    assert run_level["matched"]["parsed"]["k"] - run_level["matched"]["no_parse"]["k"] == 5
    assert run_level["matched_only_by_parse"] == 5
    assert (mutant["b_unmatched"]["no_parse"] - mutant["b_unmatched"]["parsed"], mutant["b_matched"]["parsed"]) == (1, 2)
    assert run_level["unmatched_failures"]["no_parse"] - run_level["unmatched_failures"]["parsed"] == 5
    assert s["fidelity_parse"] == {
        "label": "WP3-analysis-DEVIATIONS D4 (PM R139): sensitivity only",
        "mutants_matched_only_by_parse": [m["mutant_id"]], "runs_matched_only_by_parse": 5,
        "elements_parsed": ["box_mass"], "element_unknown_runs": 0,
    }
    assert set(s["variants"]) == {"no_parse", "parsed"} and s["variants"]["no_parse"]["role"] == "primary outcome"
    assert s["variants"]["parsed"]["role"] == "sensitivity" and "WP3 deviation D4" in s["variants"]["parsed"]["text"]


def test_matched_via_names_the_route():
    s = _summary({("op_run", "b1", "scene_only"): [F1] * 5})
    assert _mutant(s, "op_run", "b1", "scene_only")["matched_via"] == "predicate"
    assert {r["matched_via"] for r in _mutant(s, "op_run", "b1", "scene_only")["runs"]} == {"predicate"}
    assert _mutant(s, "op_block", "b1", "scene_only")["matched_via"] == "contract_regex"
    assert _mutant(s, "op_block", "b1", "goal_and_scene")["matched_via"] is None  # no regex registered
    # a registered predicate and a listed element together: the predicate is the route, both readings agree
    both = R(False, ["pf"], fid=False, error="obligation_goal:box_mass:0.04!=0.4")
    m = _mutant(_summary({("op_fid", "b1", "goal_and_scene"): [both] * 5}), "op_fid", "b1", "goal_and_scene")
    assert (m["matched_via"], m["matching_no_parse"], m["matching_parsed"]) == ("predicate", 5, 5)
    # a failure that matches nowhere
    m = _mutant(_summary({("op_run", "b1", "scene_only"): [OTHER] * 5}), "op_run", "b1", "scene_only")
    assert m["matched_via"] is None and {r["matched_via"] for r in m["runs"]} == {None}
    # a passing run carries no judgement, only its fidelity record
    passing = _mutant(_summary(), "op_run", "b2", "scene_only")["runs"][0]
    assert passing == {"seed": 11, "verdict": "pass", "failed_predicates": [], "compile_fidelity": True,
                       "fidelity_elements": []}


def test_an_element_that_is_not_listed_does_not_match():
    other = R(False, ["other"], fid=False, error="obligation_goal:shoreline:5.0!=18.0")
    s = _summary({("op_fid", "b1", "goal_and_scene"): [other] * 5})
    m = _mutant(s, "op_fid", "b1", "goal_and_scene")
    assert (m["matching_no_parse"], m["matching_parsed"], m["detected"]) == (0, 0, True)
    assert [r["fidelity_elements"] for r in m["runs"]] == [["shoreline"]] * 5
    # no listed element is named in the text, so the listed one is unknown (the text names another)
    assert len(s["does_not_fit"]["fidelity_element_unknown"]) == 5


def test_a_failed_fidelity_with_no_element_named_is_counted_apart_and_not_taken_as_a_match():
    s = _summary({("op_fid", "b1", "goal_and_scene"): [UNKNOWN_FID] * 5})
    m = _mutant(s, "op_fid", "b1", "goal_and_scene")
    assert (m["matching_no_parse"], m["matched_no_parse"], m["detected"]) == (0, False, True)
    assert (m["matching_parsed"], m["matched_parsed"]) == (0, False)  # nothing to parse: both readings agree
    run_level = s["w"]["all"]["run"]
    assert (run_level["fidelity_element_unknown"], run_level["fidelity_element_unknown_unresolved"]) == (5, 5)
    assert len(s["does_not_fit"]["fidelity_element_unknown"]) == 5
    assert s["does_not_fit"]["fidelity_element_unknown_unresolved"] == s["does_not_fit"]["fidelity_element_unknown"]


def test_an_unknown_fidelity_element_with_a_matching_predicate_is_resolved():
    run_with_predicate = R(False, ["pf"], fid=False)
    s = _summary({("op_fid", "b1", "goal_and_scene"): [run_with_predicate] * 5})
    run_level = s["w"]["all"]["run"]
    assert (run_level["fidelity_element_unknown"], run_level["fidelity_element_unknown_unresolved"]) == (5, 0)
    m = _mutant(s, "op_fid", "b1", "goal_and_scene")
    assert (m["matched_no_parse"], m["matched_parsed"], m["matched_via"]) == (True, True, "predicate")


def test_a_failed_fidelity_where_no_element_is_listed_is_counted_apart():
    s = _summary({("op_run", "b1", "scene_only"): [R(False, ["zz"], fid=False)] * 5})
    assert len(s["does_not_fit"]["fidelity_failed_no_fields"]) == 5
    assert _mutant(s, "op_run", "b1", "scene_only")["matching_no_parse"] == 0


def test_the_parents_failed_fidelity_element_masks_the_run():
    run_fid = _parsed(FID)
    check = {"execution_predicates": [], "fidelity_fields": [{"element_id": "box_mass"}]}
    masked_parent = _parsed(FID) | {"failed": frozenset()}
    masked = judge_failed_run(run_fid, check, masked_parent)
    assert (masked["matching_no_parse"], masked["matching_parsed"]) == (False, False)
    assert (masked["raw_matching_no_parse"], masked["raw_matching_parsed"]) == (False, True)
    clean = judge_failed_run(run_fid, check, _parsed(P))
    assert (clean["matching_no_parse"], clean["matching_parsed"], clean["matched_via"]) == (False, True, "fidelity_parsed")
    unknown_parent = _parsed(UNKNOWN_FID)
    with pytest.raises(Wp1Error, match="parent's fidelity failed with no element named"):
        judge_failed_run(run_fid, check, unknown_parent)


def test_a_failed_run_without_a_counted_parent_is_flagged_and_never_matching():
    s = _summary({("op_run", "b1", "scene_only"): [F1] * 5}, parents={"b1": [R(errored=True)] + [P] * 4})
    m = _mutant(s, "op_run", "b1", "scene_only")
    assert [r["matching_no_parse"] for r in m["runs"]] == [False, True, True, True, True]
    assert [r["raw_matching_no_parse"] for r in m["runs"]] == [True] * 5
    # op_fid's mutant is on the same base
    assert s["does_not_fit"]["failed_without_parent"] == [f"{m['mutant_id']}/11", f"{_id('op_fid', 'b1', 'goal_and_scene')}/11"]


def test_a_failed_run_with_no_failed_predicate_is_listed():
    s = _summary({("op_run", "b1", "scene_only"): [R(False, [])] * 5})
    assert len(s["does_not_fit"]["failed_without_predicate"]) == 5
    assert _mutant(s, "op_run", "b1", "scene_only")["matching_no_parse"] == 0


# ---------- equivalents (C), known-error bases ----------


def test_an_equivalent_failure_is_a_false_alarm_iff_a_predicate_did_not_fail_on_the_parent():
    parent = [R(False, ["q1"])] * 5
    fail_q1, fail_q2 = R(False, ["q1"]), R(False, ["q1", "q2"])
    s = _summary({("eq", "b1", "scene_only"): [fail_q1] * 5, ("eq", "b2", "scene_only"): [fail_q2] * 5},
                 parents={"b1": parent, "b2": parent})
    first, second = _mutant(s, "eq", "b1", "scene_only"), _mutant(s, "eq", "b2", "scene_only")
    assert (first["false_alarm"], first["false_alarm_mutant"], first["raw_false_alarm_mutant"]) == (0, False, True)
    assert (second["false_alarm"], second["false_alarm_mutant"]) == (5, True)
    clean = s["c"]["clean"]
    assert (clean["mutant"]["n"], clean["mutant"]["false_alarm"]["k"], clean["mutant"]["false_alarm_raw"]["k"]) == (2, 1, 2)
    assert (clean["run"]["n"], clean["run"]["false_alarm"]["k"], clean["run"]["false_alarm_raw"]["k"]) == (10, 5, 10)
    assert clean["run"]["false_alarm"]["wilson95"] == pytest.approx(list(wilson_interval(5, 10)), abs=1e-6)


def test_equivalents_on_a_known_error_base_are_not_in_c_and_have_a_row_of_their_own():
    s = _summary({("eq", "kb", "scene_only"): [R(False, ["zz"])] * 5})
    assert s["counts"]["c_clean"] == 2 and s["counts"]["equivalents_known_error_bases"] == 1
    assert s["counts"]["equivalents"] == 3 and "c_in_sample" not in s["counts"]
    assert s["c"]["clean"]["mutant"]["false_alarm"]["k"] == 0 and s["c"]["clean"]["run"]["n"] == 10
    known = s["c"]["known_error_bases"]
    assert (known["mutant"]["n"], known["mutant"]["false_alarm"]["k"], known["run"]["false_alarm"]["k"]) == (1, 1, 5)
    assert s["known_error_bases"] == ["kb"]
    assert _mutant(s, "eq", "kb", "scene_only")["known_error_base"] is True
    assert [p["known_error_base"] for p in s["parents"]] == [False, False, True]


def test_the_real_known_error_bases_are_those_of_d2():
    assert KNOWN_ERROR_BASES == ("i27-s2-w1", "s31-c2")


def test_judge_equivalent_run_without_a_parent_and_without_a_predicate():
    failed = _parsed(OTHER)
    assert judge_equivalent_run(failed, None) == {"false_alarm": False, "no_parent": True, "no_predicate": False}
    no_predicate = _parsed(R(False, []))
    assert judge_equivalent_run(no_predicate, _parsed(P))["false_alarm"] is False


def test_an_equivalent_mutant_with_a_tie_is_not_a_false_alarm():
    specs = [OTHER, OTHER, P, P, R(errored=True)]
    m = _mutant(_summary({("eq", "b1", "scene_only"): specs}), "eq", "b1", "scene_only")
    assert (m["false_alarm"], m["false_alarm_mutant"], m["raw_false_alarm_mutant"]) == (2, False, False)


# ---------- parents, breakdowns, placeholders ----------


def test_parents_report_their_verdicts_and_failed_predicates():
    s = _summary(parents={"b2": [P, R(False, ["a", "b"]), P, P, P]})
    row = next(p for p in s["parents"] if p["base_task_id"] == "b2")
    assert row["verdicts"] == ["pass", "fail", "pass", "pass", "pass"]
    assert row["failed_predicates"] == [[], ["a", "b"], [], [], []]
    assert row["compile_fidelity"] == [True] * 5 and s["counts"]["parent_failed_launches"] == 1
    assert s["counts"]["parents"] == 3 and s["counts"]["parent_launches"] == 15


def test_breakdowns_by_operator_placement_and_failure_class():
    s = _summary()
    assert list(s["by_operator"]) == ["op_block", "op_run", "op_x", "op_fid", "eq"]
    assert s["by_operator"]["op_block"]["tally"]["mutant"]["a"] == 2
    # an equivalent operator has its clean bases and its known-error bases apart (D2): eq is on b1, b2 and kb
    eq = s["by_operator"]["eq"]
    assert eq["truth"] == "C" and set(eq["tally"]) == {"clean", "known_error_bases"}
    assert (eq["tally"]["clean"]["mutant"]["n"], eq["tally"]["known_error_bases"]["mutant"]["n"]) == (2, 1)
    assert "false_alarm" in eq["tally"]["clean"]["mutant"]
    assert list(s["by_placement"]) == ["scene_only", "goal_and_scene"]
    scene_only, goal = s["by_placement"]["scene_only"]["all"]["mutant"], s["by_placement"]["goal_and_scene"]["all"]["mutant"]
    assert scene_only["n"] + goal["n"] == s["w"]["all"]["mutant"]["n"]
    assert s["by_placement"]["scene_only"]["x"]["mutant"]["n"] == 1
    assert sum(t["mutant"]["n"] for t in s["by_failure_class"].values()) == s["w"]["all"]["mutant"]["n"]


def test_the_summary_is_the_verify_v3_column_only():
    """The eval_v4 and augmented columns are analysis.wp1_eval_v4's (A23); this module has no placeholder for them."""
    s = _summary()
    assert "eval_v4" not in s and "augmented" not in s and s["judge"] == "verify_v3"
    assert "analysis.wp1_eval_v4" in s["note"]


def test_the_2x2_matrix_of_wp3_5_1():
    s = _summary({("op_run", "b2", "scene_only"): [F1, F1, F1, P, P], ("eq", "b1", "scene_only"): [OTHER] * 5,
                  ("eq", "kb", "scene_only"): [OTHER, OTHER, P, P, P]})
    m = s["matrix"]["mutant"]
    # W: op_block x2 blocked (a); op_run b1 (F1 x5) and b2 (3/5) failed (b); op_x passes (c); op_fid fails (b)
    assert m["W"]["all"] == {"pass": 1, "fail": 3, "blocked": 2, "total": 6}
    assert m["W"]["f1_f13"] == {"pass": 0, "fail": 3, "blocked": 2, "total": 5}
    assert m["W"]["x"] == {"pass": 1, "fail": 0, "blocked": 0, "total": 1}
    # C: the clean eq b1 fails by majority (whatever the parent did), b2 passes; the kb one passes (2 of 5)
    assert m["C"] == {"pass": 1, "fail": 1, "blocked": 0, "total": 2}
    assert m["equivalents_known_error_bases"] == {"pass": 1, "fail": 0, "blocked": 0, "total": 1}
    r = s["matrix"]["run"]
    assert r["W"]["all"] == {"pass": 5 + 2, "fail": 5 + 3 + 5, "blocked": 10, "total": 5 + 2 + 13 + 10 - 5 + 5}
    assert r["C"] == {"pass": 5, "fail": 5, "blocked": 0, "total": 10}
    assert r["equivalents_known_error_bases"] == {"pass": 3, "fail": 2, "blocked": 0, "total": 5}
    for unit in ("mutant", "run"):
        for cell in (*s["matrix"][unit]["W"].values(), s["matrix"][unit]["C"]):
            assert cell["pass"] + cell["fail"] + cell["blocked"] == cell["total"]


def test_an_equivalent_mutant_blocked_at_the_contract_layer_is_listed_and_not_tallied():
    executed = _executed_default()
    del executed[("eq", "b1", "scene_only")]
    s = run(world(executed, rejected=_blocked_all({("eq", "b1", "scene_only"): "ValueError: x"})))
    assert s["does_not_fit"]["equivalent_blocked"] == [_id("eq", "b1", "scene_only")]
    assert s["c"]["clean"]["mutant"] == {**s["c"]["clean"]["mutant"], "n": 1, "no_verdict": 1}


def test_a_defect_mutant_has_no_false_alarm_fields_and_an_equivalent_no_detection_fields():
    s = _summary()
    for m in s["mutants"]:
        if m["truth"] == "W":
            assert not {"false_alarm", "false_alarm_mutant", "raw_false_alarm_mutant"} & set(m)
            assert {"detected", "matched_no_parse", "matched_parsed", "matched_via"} <= set(m)
        else:
            assert {"false_alarm", "false_alarm_mutant", "raw_false_alarm_mutant"} <= set(m)
            assert not {"detected", "matched_no_parse", "matched_parsed", "matched_via", "matching_no_parse"} & set(m)


def test_the_rulings_follow_the_briefs_rules_one_to_eight_and_d4_is_a_line_of_its_own():
    s = _summary()
    assert s["rulings_label"] == "Lane A rulings (brief A5)" and len(s["rulings"]) == 8
    heads = ["not_applicable (D3)", "truth class", "contract pre-check rejection", "counted launch",
             "matching failure (parent-relative, D2)", "equivalents (C)", "mutant level", "parents"]
    assert [r.startswith(h) for r, h in zip(s["rulings"], heads, strict=True)] == [True] * 8
    assert not any("error text" in r or "obligation_" in r for r in s["rulings"])  # the parse is not a Lane A ruling
    assert s["d4"]["label"] == "WP3-analysis-DEVIATIONS D4 (PM R139): sensitivity only"
    assert "obligation_goal|scene|as_built:<element>" in s["d4"]["text"] and "primary outcome" in s["d4"]["text"]
    assert "pending" not in s["d4"]["label"]


def test_the_summary_is_plain_json():
    s = _summary()
    assert json.loads(json.dumps(s, allow_nan=False)) == s


# ---------- strictness ----------


def test_a_passed_launch_with_failed_predicates_is_refused():
    row = _launch_rows("m", [P] * 5)[0] | {"failed_predicates": ["p1"]}
    with pytest.raises(Wp1Error, match="passed launch has failed predicates"):
        parse_run(row, "w")
    for field, value in (("errored", "no"), ("passed", "yes"), ("compile_fidelity", None), ("failed_predicates", "p1")):
        with pytest.raises(Wp1Error):
            parse_run(_launch_rows("m", [P] * 5)[0] | {field: value}, "w")


def test_files_that_do_not_agree_are_refused():
    base = world(_executed_default(), rejected=_blocked_all())

    def broken(edit):
        w = copy.deepcopy(base)
        edit(w)
        return w

    cases = {
        "item 'ghost' is not a manifest row": lambda w: (w["mutants"]["items"].append(_item("ghost", [P] * 5)),
                                    w["mutants"]["rows"].extend(_launch_rows("ghost", [P] * 5))),
        "not the same set": lambda w: w["mutants"]["rows"].__delitem__(slice(-5, None)),
        "does not have one launch": lambda w: w["mutants"]["rows"].pop(),
        "passed the pre-check and was not executed": lambda w: (
            w["mutants"]["items"].pop(0), w["mutants"]["rows"].__delitem__(slice(0, 5))),
        "has two launches": lambda w: w["mutants"]["rows"].append(dict(w["mutants"]["rows"][0])),
        "does not have one launch for each": lambda w: w["mutants"]["items"][0].update(seeds=[11, 22]),
        "launch 2, not 1": lambda w: w["mutants"]["rows"][0].update(launch=2),
        "no parent for the bases": lambda w: (w["parents"]["items"].pop(), w["parents"]["rows"].__delitem__(slice(-5, None)),
                                              w["parents_items"]["items"].pop()),
        "do not list the same parents": lambda w: w["parents_items"]["items"].pop(),
        "name different tasks": lambda w: w["parents"]["items"][0].update(task_id="other"),
        "is not the manifest row's candidate": lambda w: w["mutants"]["items"][0].update(candidate_id="x"),
        "listed twice": lambda w: w["manifest"]["rows"].append(dict(w["manifest"]["rows"][0])),
        "is not the operator's": lambda w: w["manifest"]["rows"][0].update(failure_class="F13"),
        "not registered": lambda w: w["manifest"]["rows"][0].update(operator_id="ghost"),
        "combinations": lambda w: w["operators"]["operators"][1].update(bases=["b1", "b2", "b3"]),
        "check row's kind": lambda w: w["checks"]["rows"][2].update(kind="equivalent"),
        "not_applicable operators \\['op_na'\\] are not listed": lambda w: w["operators"]["operators"].pop(4),
    }
    run(copy.deepcopy(base))  # the base world is fine
    for message, edit in cases.items():
        with pytest.raises(Wp1Error, match=message):
            run(broken(edit))


def test_a_missing_key_raises_wp1_error_naming_the_input():
    w = world(_executed_default(), rejected=_blocked_all())
    del w["mutants"]["rows"][0]["seed"]
    with pytest.raises(Wp1Error, match="wp1 batch 1 inputs: no key 'seed'"):
        run(w)
    w = world(_executed_default(), rejected=_blocked_all())
    w["manifest"]["rows"] = None
    with pytest.raises(Wp1Error, match="wp1 batch 1 inputs: malformed input"):
        run(w)


# ---------- the files under data/ ----------


def _copy_data(tmp_path):
    shutil.copytree(REPO / "data/v4/wp1_batch1", tmp_path / "data/v4/wp1_batch1")
    shutil.copy(REPO / "data/MANIFEST.json", tmp_path / "data/MANIFEST.json")
    return tmp_path / "data"


def _rewrite(data, name, edit, register=True):
    """Edit a copy's JSON; with ``register`` the MANIFEST records the changed copy."""
    from analysis.manifest import add_entry

    path = data / "v4/wp1_batch1" / name
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")
    if register:
        add_entry(data / "MANIFEST.json", path, repo="r", ref="f", original_path="/o")


def test_a_changed_copy_is_refused(tmp_path):
    data = _copy_data(tmp_path)
    path = data / "v4/wp1_batch1/mutants_results.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(Wp1Error, match="the copy does not have the sha256 the MANIFEST records"):
        wp1_batch1_summary(data)


def test_launch_records_from_another_commit_are_refused(tmp_path):
    data = _copy_data(tmp_path)
    _rewrite(data, "parents_results.json", lambda d: d["provenance"].update(git_head="0" * 40))
    with pytest.raises(Wp1Error, match="parents_results.json: provenance.git_head"):
        wp1_batch1_summary(data)


def test_a_manifest_made_from_another_operators_file_is_refused(tmp_path):
    data = _copy_data(tmp_path)
    _rewrite(data, "mutants_manifest.json", lambda d: d["source"].update(operators_sha256="0" * 64))
    with pytest.raises(Wp1Error, match="source.operators_sha256"):
        wp1_batch1_summary(data)
    data = _copy_data(tmp_path / "again")
    _rewrite(data, "wp1_operator_checks_v3.json", lambda d: d["operators_file"].update(sha256="0" * 64))
    with pytest.raises(Wp1Error, match="operators_file.sha256"):
        wp1_batch1_summary(data)


def test_a_missing_file_is_refused(tmp_path):
    data = _copy_data(tmp_path)
    (data / "v4/wp1_batch1/parents_items.json").unlink()
    with pytest.raises((Wp1Error, OSError)):
        wp1_batch1_summary(data)


# ---------- the real data ----------


@pytest.fixture(scope="module")
def real() -> dict:
    return wp1_batch1_summary(REPO / "data")


def test_the_real_totals_are_what_the_data_defines(real):
    c = real["counts"]
    assert (c["combos"], c["executed"], c["launches"]) == (116, 60, 300)
    assert (c["parents"], c["parent_launches"], c["parent_counted_launches"]) == (8, 40, 40)
    assert c["blocked_all"] == 56 and c["blocked_all"] + c["executed"] == c["combos"]
    assert c["not_applicable_operators"] == 8 and c["not_applicable_combos"] == 18
    assert c["blocked"] == 38 and c["blocked"] + c["not_applicable_combos"] == c["blocked_all"]
    assert c["mutants_in_sample"] == 98 == c["w_in_sample"] + c["equivalents"]
    assert (c["w_in_sample"], c["equivalents"], c["c_clean"], c["equivalents_known_error_bases"]) == (64, 34, 24, 10)
    assert c["c_clean"] + c["equivalents_known_error_bases"] == c["equivalents"] and "c_in_sample" not in c
    assert c["counted_launches"] + c["excluded_launches"] == c["launches"] and c["excluded_launches"] == 1
    assert real["seeds"] == [11, 22, 33, 44, 55]
    assert real["does_not_fit"]["not_applicable_executed"] == []
    assert real["does_not_fit"]["blocked_regex_no_match"] == [] and real["does_not_fit"]["blocked_no_regex"] == []


def test_the_d3_table_has_the_eight_operators_all_blocked(real):
    rows = real["d3"]["operators"]
    assert [r["operator_id"] for r in rows] == list(NOT_APPLICABLE)
    assert sum(r["combos"] for r in rows) == 18 and all(r["executed"] == 0 for r in rows)
    assert all(r["blocked"] == r["combos"] and r["reason"] and r["rejected_by"] for r in rows)
    assert real["d3"]["source"].startswith("WP3-analysis-DEVIATIONS.md D3")


def test_the_real_parents(real):
    assert [p["base_task_id"] for p in real["parents"]] == sorted(p["base_task_id"] for p in real["parents"])
    assert len(real["parents"]) == 8 and all(len(p["verdicts"]) == 5 for p in real["parents"])
    assert [p["base_task_id"] for p in real["parents"] if p["known_error_base"]] == ["i27-s2-w1", "s31-c2"]
    # the data defines these: no parent launch failed any predicate (the parent-relative rule masks nothing here)
    assert all(v == "pass" for p in real["parents"] for v in p["verdicts"])
    assert all(not names for p in real["parents"] for names in p["failed_predicates"])
    for t in real["w"].values():
        assert t["mutant"]["matched"] == t["mutant"]["matched_raw"] and t["run"]["matched"] == t["run"]["matched_raw"]


def test_the_real_w_totals_are_consistent(real):
    both, f, x = (real["w"][g] for g in ("all", "f1_f13", "x"))
    for key in ("n", "a", "b", "c"):
        assert both["mutant"][key] == f["mutant"][key] + x["mutant"][key]
        assert both["run"][key] == f["run"][key] + x["run"][key]
    m, r = both["mutant"], both["run"]
    assert m["n"] == m["a"] + m["b"] + m["c"] == 64 and m["a"] == 38 and m["miss"]["k"] == m["c"]
    assert r["a"] == 5 * m["a"] and r["b"] + r["c"] == 5 * 26 - 0  # 26 executed defect mutants, none excluded
    assert r["n"] == r["a"] + r["b"] + r["c"]
    assert m["a_matched"] + m["a_unmatched"] == m["a"]
    for v in ("no_parse", "parsed"):
        assert m["b_matched"][v] + m["b_unmatched"][v] == m["b"]
        assert m["matched"][v]["k"] == m["a_matched"] + m["b_matched"][v]
        assert r["matched"][v]["k"] - 5 * m["a_matched"] + r["unmatched_failures"][v] == r["b"]
    # every one of the 56 rejection texts matches the regex registered for its (operator, placement)
    assert m["a_unmatched"] == 0
    for table in (real["by_placement"], ):
        assert sum(t["all"]["mutant"]["n"] for t in table.values()) == m["n"]
    assert sum(v["tally"]["mutant"]["n"] for v in real["by_operator"].values() if v["truth"] == "W") == m["n"]
    equivalents = [v["tally"] for v in real["by_operator"].values() if v["truth"] == "C"]
    assert sum(t["clean"]["mutant"]["n"] for t in equivalents) == 24
    assert sum(t["known_error_bases"]["mutant"]["n"] for t in equivalents) == 10
    assert sum(t["mutant"]["n"] for t in real["by_failure_class"].values()) == m["n"]
    assert set(real["by_failure_class"]) == {"F1", "F2", "F7", "F8", "F9", "X"}


def test_the_real_matching_readings_are_those_of_d4(real):
    """WP3-analysis-DEVIATIONS D4 (PM R139): no parse is the primary outcome, parsed the sensitivity analysis; the
    difference is 2 mutants (shoreline_moved_closer goal_and_scene on s31-c6 and s31-c7)."""
    def k(group, unit, v):
        t = real["w"][group][unit]["matched"][v]
        return t["k"], t["n"]

    assert [k("all", "mutant", v) for v in ("no_parse", "parsed")] == [(48, 64), (50, 64)]
    assert [k("f1_f13", "mutant", v) for v in ("no_parse", "parsed")] == [(44, 52), (46, 52)]
    assert [k("x", "mutant", v) for v in ("no_parse", "parsed")] == [(4, 12), (4, 12)]
    assert [k("all", "run", v) for v in ("no_parse", "parsed")] == [(240, 320), (250, 320)]
    assert real["fidelity_parse"]["mutants_matched_only_by_parse"] == [
        "shoreline_moved_closer__s31-c6__goal_and_scene", "shoreline_moved_closer__s31-c7__goal_and_scene"]
    assert real["fidelity_parse"]["runs_matched_only_by_parse"] == 10
    assert real["fidelity_parse"]["elements_parsed"] == ["box_mass", "shoreline"]
    assert real["fidelity_parse"]["element_unknown_runs"] == 10
    assert real["variants"]["no_parse"]["role"] == "primary outcome" and real["variants"]["parsed"]["role"] == "sensitivity"
    via = {m["mutant_id"]: m["matched_via"] for m in real["mutants"] if m["truth"] == "W"}
    assert sorted(via.values(), key=str).count("fidelity_parsed") == 2
    assert [v for v in via.values() if v == "contract_regex"] == ["contract_regex"] * 38
    # the miss rate (any failure is a detection) does not depend on the reading
    assert real["w"]["all"]["mutant"]["miss"]["k"] == 2
    runs = {(m["mutant_id"], r["seed"]): r for m in real["mutants"] if m["precheck"] == "executed" for r in m["runs"]}
    support = [r for (mid, _), r in runs.items() if mid.startswith("support_removed")]
    assert len(support) == 10 and {r["matched_via"] for r in support} == {"predicate"}
    assert all(r["compile_fidelity"] is False and r["fidelity_elements"] == [] for r in support)
    shore = [r for (mid, _), r in runs.items() if mid.startswith("shoreline_moved_closer__s31-c")]
    assert len(shore) == 10 and {r["matched_via"] for r in shore} == {"fidelity_parsed"}
    assert {tuple(r["fidelity_elements"]) for r in shore} == {("shoreline",)}


def test_the_real_c_rows(real):
    clean, known = real["c"]["clean"], real["c"]["known_error_bases"]
    assert (clean["mutant"]["n"], known["mutant"]["n"]) == (24, 10)
    assert clean["run"]["n"] + clean["run"]["excluded_launches"] == 24 * 5
    assert known["run"]["n"] == 50 and known["run"]["excluded_launches"] == 0


def test_the_real_per_mutant_rows(real):
    mutants = real["mutants"]
    assert len(mutants) == 98 and len({m["mutant_id"] for m in mutants}) == 98
    assert all(m["operator_id"] not in NOT_APPLICABLE for m in mutants)
    executed = [m for m in mutants if m["precheck"] == "executed"]
    assert len(executed) == 60 and all(len(m["runs"]) == 5 for m in executed)
    assert sum(m["counted"] + m["excluded"] for m in executed) == 300
    blocked = [m for m in mutants if m["precheck"] == "blocked"]
    assert len(blocked) == 38 and {m["truth"] for m in blocked} == {"W"} and all(m["matched_no_parse"] for m in blocked)


def test_the_real_sources(real):
    sources = real["sources"]
    assert sources["mutants_results_sha256"] == "39e77d32dae60d16748bba9e094b70b3715a51855de4d49cf2a662f214a27c77"
    assert sources["wp1_operators_sha256"] == "ff6cb795057d88a7c09dad1ece9e35169f60db946a8f0ab8f2162cf772b73cf2"
    assert sources["wp1_operator_checks_v3_sha256"] == "960c07159f3de5f14cc51bd542c404a091e5dc098048b324f43d0745554e0a55"
    assert sources["execution_note_sha256"] == "70ff59d61323dbddb1bb9a463e8fa35d3e49467d35090bd412130ed22e367082"
    assert re.fullmatch(r"[0-9a-f]{64}", sources["wp3_deviations_sha256"])
    assert sources["git_head"].startswith("ad5085f5")


def test_the_real_rulings(real):
    assert "eval_v4" not in real and "augmented" not in real
    assert len(real["rulings"]) == 8 and "not_applicable (D3)" in real["rulings"][0]
    # Lane C's majority_pass equals ours where C gives one (checked while summarizing); the incomplete item is the
    # one equivalent mutant with an errored launch
    (excluded,) = real["does_not_fit"]["excluded_launches"]
    assert excluded == {"run": "eq_sun_elevation__s31-c8__scene_only/44", "kind": "errored"}


def test_the_summary_is_deterministic(real):
    assert wp1_batch1_summary(REPO / "data") == real
