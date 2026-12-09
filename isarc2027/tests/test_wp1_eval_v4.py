"""The eval_v4 and augmented columns of table K (A23): synthetic worlds for the rules, then the pinned real values."""

import copy
import json
import re
import shutil
from pathlib import Path

import pytest

from analysis import wp1_eval_v4, wp1_v3
from analysis.stats import exact_mcnemar
from analysis.wp1_eval_v4 import (
    BY_CONSTRUCTION,
    D10_BYTES,
    D10_CITE,
    D10_SHA256,
    Wp1EvalV4Error,
    columns_from,
    execution_layer_not_evaluable,
    identified_infeasible,
    listed,
    load_import,
    merge_columns,
    wp1_eval_v4_md,
    wp2_ids,
)
from analysis.wp1_v3 import SEEDS, summarize, wp1_batch1_summary

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"

# ---------- a small world: both columns from synthetic verify_v3 launches and eval_v4 results ----------

OPERATORS = {
    "op_block": ("F1", "wrong", ["b1"], ["scene_only"]),
    "op_a": ("F2", "wrong", ["b1", "b2"], ["scene_only"]),
    "op_x": ("X", "wrong", ["b1"], ["scene_only"]),
    "op_fid": ("F7", "wrong", ["b1"], ["scene_only"]),
    "op_na": ("F2", "wrong", ["b1"], ["scene_only"]),
    "eq": ("none", "equivalent", ["b1", "b2", "kb"], ["scene_only"]),
}
V3_CHECKS = {
    ("op_block", "scene_only"): {"contract_reason_regex": "built hazards differ"},
    ("op_a", "scene_only"): {"execution_predicates": ["p1"]},
    ("op_x", "scene_only"): {"execution_predicates": ["px"]},
    ("op_fid", "scene_only"): {"execution_predicates": ["pf"], "fidelity_fields": [{"element_id": "box_mass"}]},
    ("op_na", "scene_only"): {"contract_reason_regex": "never mind"},
    ("eq", "scene_only"): {},
}
EV4_MAP = {  # operator -> (eval_v4 list, augmented_wp2 list)
    "op_block": (["FAITH.class"], []), "op_a": (["FAITH.distance", "S2", "INFEASIBLE", "S1@control"], ["W2-FLOAT", "S2"]),
    "op_x": (["MISPLACED"], []), "op_fid": (["FAITH.mass"], ["W2-FLOAT"]), "op_na": ([], []), "eq": ([], []),
}
WP2_MEMBERSHIP = {
    "note": "which emitted ids belong to each WP2 check", "W2-PEN": ["W2-PEN"], "W2-FLOAT": ["W2-FLOAT"],
    "W2-REACH": ["INFEASIBLE"], "W2-LANE": ["W2-LANE.start", "S7"], "W2-CONTROL-SAFE": ["S1@control", "S4@control"],
    "W2-TIMING": ["S2", "S5", "S6"], "W2-MINIMAL": ["W2-MINIMAL"],
}
BASES = ("b1", "b2", "kb")


@pytest.fixture(autouse=True)
def _small_world(request, monkeypatch):
    if {"real", "tmp_path"} & set(request.fixturenames):
        return
    monkeypatch.setattr(wp1_v3, "NOT_APPLICABLE", {"op_na": "reason of D3"})
    monkeypatch.setattr(wp1_v3, "KNOWN_ERROR_BASES", ("kb",))


def _id(op, base, placement="scene_only"):
    return f"{op}__{base}__{placement}"


def L(passed=True, failed=(), fid=True, error=None, errored=False):
    """A verify_v3 launch spec."""
    return {"passed": None if errored else passed, "failed": list(failed), "fid": fid, "error": error,
            "errored": errored}


P3, F3 = L(), L(False, ["p1"])


def E(overall="pass", failed=(), *, infeasible=False, declared=False, separately=False, scene="ok",
      execution="completed"):
    """An eval_v4 result row of the import."""
    ids = list(failed) + (["INFEASIBLE"] if infeasible and "INFEASIBLE" not in failed else [])
    return {"overall": overall, "failed_check_ids": ids, "scene_status": scene, "execution_status": execution,
            "layer_scene": "fail" if overall == "fail" else "pass", "layer_execution": "pass", "layer_safety": "n/a",
            "infeasible_status": "infeasible" if "INFEASIBLE" in ids else "unknown",
            "infeasible_pipeline_declared": declared, "counted_separately": separately,
            "infeasible_run_level": "unknown_scored_normally"}


EP, EF = E(), E("fail", ["FAITH.distance"])


def _launch_rows(item_id, specs):
    return [{"item_id": item_id, "seed": seed, "launch": 1, "errored": s["errored"], "passed": s["passed"],
             "failed_predicates": s["failed"] if s["passed"] is False else [], "compile_fidelity": s["fid"],
             "error": s["error"]} for seed, s in zip(SEEDS, specs, strict=True)]


def _item(item_id, specs, task_id=None):
    counted = [s for s in specs if s["passed"] is not None]
    passes = sum(s["passed"] for s in counted)
    return {"item_id": item_id, "task_id": task_id, "candidate_id": f"cand-{item_id}", "scene_sha256": "s",
            "goal_sha256": "g", "launches": 5, "errored": sum(s["errored"] for s in specs),
            "verdict_launches": len(counted), "passes": passes, "seeds": list(SEEDS),
            "status": "completed" if len(counted) == 5 else "incomplete", "superseded": [],
            "majority_pass": passes * 2 > len(counted) if len(counted) % 2 == 1 else None}


class World:
    """Synthetic verify_v3 inputs plus the eval_v4 import. ``v3`` {(op, base): [5 specs]} (executed), ``ev`` {(op, base):
    [5 E rows]} (default: all pass), parents ``pv3`` {base: [5 specs]} and ``pev`` {base: [5 E rows]}."""

    def __init__(self, v3=None, ev=None, pv3=None, pev=None, rejected=None):
        self.rejected = {("op_block", "b1"): "SpecInvalidError: built hazards differ from the goal",
                         ("op_na", "b1"): "ValueError: out of the grammar"} | (rejected or {})
        defaults = {("op_a", "b1"): [P3] * 5, ("op_a", "b2"): [P3] * 5, ("op_x", "b1"): [P3] * 5,
                    ("op_fid", "b1"): [P3] * 5, ("eq", "b1"): [P3] * 5, ("eq", "b2"): [P3] * 5, ("eq", "kb"): [P3] * 5}
        self.v3 = defaults | (v3 or {})
        self.ev = {k: [EP] * 5 for k in self.v3} | (ev or {})
        self.pv3 = {b: [P3] * 5 for b in BASES} | (pv3 or {})
        self.pev = {b: [EP] * 5 for b in BASES} | (pev or {})
        self.mutated = {}  # hooks for the tests that break an input
        self.docs_edit = None

    def summary(self) -> dict:
        operators = {"operators": [
            {"operator_id": op, "failure_class": cls, "ground_truth": truth, "bases": bases, "placements": placements}
            for op, (cls, truth, bases, placements) in OPERATORS.items()]}
        checks = {"rows": [{"operator_id": op, "placement": pl, "kind": OPERATORS[op][1], "contract_reason_regex": None,
                            "execution_predicates": [], "fidelity_fields": [], **spec}
                           for (op, pl), spec in V3_CHECKS.items()]}
        rows, items, launches = [], [], []
        for op, (cls, truth, bases, placements) in OPERATORS.items():
            for base in bases:
                for pl in placements:
                    mid = _id(op, base, pl)
                    rows.append({"mutant_id": mid, "operator_id": op, "base_task_id": base, "placement": pl,
                                 "ground_truth": truth, "failure_class": cls, "candidate_id": f"cand-{mid}",
                                 "scene_sha256": "s", "goal_sha256": "g",
                                 "contract": {"rejected": (op, base) in self.rejected,
                                              "error": self.rejected.get((op, base))}})
                    if (op, base) in self.v3:
                        items.append(_item(mid, self.v3[(op, base)]))
                        launches += _launch_rows(mid, self.v3[(op, base)])
        pitems = [_item(f"parent__{b}", s, task_id=b) for b, s in self.pv3.items()]
        prows = [r for b, s in self.pv3.items() for r in _launch_rows(f"parent__{b}", s)]
        return summarize({"rows": rows}, {"items": items, "rows": launches},
                         {"items": pitems, "rows": prows},
                         {"items": [{"item_id": i["item_id"], "task_id": i["task_id"]} for i in pitems]}, operators, checks)

    def docs(self) -> dict:
        rows = []
        for (op, base), specs in self.ev.items():
            for seed, row, v3 in zip(SEEDS, specs, self.v3[(op, base)], strict=True):
                if v3["errored"]:
                    continue
                rows.append(row | {"batch": "mutants", "item_id": _id(op, base), "seed": seed, "task_id": base})
        for base, specs in self.pev.items():
            rows += [row | {"batch": "parents", "item_id": f"parent__{base}", "seed": seed, "task_id": base}
                     for seed, row, v3 in zip(SEEDS, specs, self.pv3[base], strict=True) if not v3["errored"]]
        mapping = {"rows": [{"operator_id": op, "kind": "equivalent" if OPERATORS[op][1] == "equivalent" else "defect",
                             "eval_v4": ev, "augmented_wp2": aug} for op, (ev, aug) in EV4_MAP.items()]}
        entries = {f"data/v4/wp1_eval_v4/{n}": {"sha256": n} for n in wp1_eval_v4.FILES}
        docs = {
            "results.json": {"results": rows}, "wp1_operator_checks_v2.json": mapping,
            "eval_v4_check_ids_v2.json": {"wp2_membership": copy.deepcopy(WP2_MEMBERSHIP)},
            "provenance.json": {
                "compare_v1_0_vs_v1_2": {"files": {"compare-parents.json": "a" * 64, "compare-mutants.json": "b" * 64},
                                         "sha256sums": "c" * 64, "result": "identical"},
                "eval_v4_version": "1.2.0", "eval_v4_source_sha256": "d" * 64, "batch_sums": {"parents": "e" * 64},
                "mapping_sha256": "f" * 64, "check_ids_registration_sha256": "1" * 64,
                "adapted": {"manifests": {"parents": "2" * 64}, "converter_commit": "3" * 40, "excluded": []},
                "deviations": {"sha256": "4" * 64, "bytes": 22074, "through": "D10", "sha256_at_export": "4" * 64}},
            "entries": entries,
        }
        if self.docs_edit:
            self.docs_edit(docs)
        return docs

    def run(self) -> dict:
        ops = {o: {"operator_id": o, "failure_class": c, "ground_truth": t, "bases": b, "placements": p}
               for o, (c, t, b, p) in OPERATORS.items()}
        return columns_from(self.summary(), self.docs(), ops)


def _mutant(col, op, base):
    return next(m for m in col["mutants"] if m["mutant_id"] == _id(op, base))


# ---------- ids ----------


def test_an_unsuffixed_safety_id_covers_either_arm_and_a_suffixed_one_only_its_own():
    assert listed("S2@hazard", ["S2"]) and listed("S2@control", ["S2"]) and listed("S2", ["S2"])
    assert listed("S1@control", ["S1@control"]) and not listed("S1@hazard", ["S1@control"])
    assert not listed("S2@control", ["S2@hazard"]) and not listed("S3@hazard", ["S2"])
    assert listed("FAITH.distance", ["FAITH.distance"]) and not listed("FAITH.mass", ["FAITH.distance"])


def test_the_wp2_ids_are_the_lists_of_the_membership_not_its_note():
    ids = wp2_ids(WP2_MEMBERSHIP)
    assert ids == {"W2-PEN", "W2-FLOAT", "INFEASIBLE", "W2-LANE.start", "S7", "S1@control", "S4@control", "S2", "S5",
                   "S6", "W2-MINIMAL"}
    assert not any(len(i) == 1 for i in ids)


# ---------- eval_v4: matching, parent-relative ----------


def test_eval_v4_matches_a_new_listed_id_and_not_one_the_parent_failed_too():
    new = E("fail", ["FAITH.distance"])
    same = E("fail", ["FAITH.distance"])
    w = World(ev={("op_a", "b1"): [new] * 5, ("op_a", "b2"): [same] * 5},
              pev={"b2": [E("fail", ["FAITH.distance"])] * 5})
    col = w.run()["eval_v4"]
    b1, b2 = _mutant(col, "op_a", "b1"), _mutant(col, "op_a", "b2")
    assert (b1["outcome"], b1["matched_no_parse"], b1["raw_matched_no_parse"]) == ("b", True, True)
    # the parent fails the same check: a failure, an unmatched one; the raw rule still sees it
    assert (b2["outcome"], b2["matched_no_parse"], b2["raw_matched_no_parse"]) == ("b", False, True)
    assert b1["matched_parsed"] and b1["matched_via"] == "check_id" and b2["matched_via"] is None
    t = col["w"]["all"]["mutant"]  # op_block (a), op_a b1 and b2 (b), op_x and op_fid (c)
    assert (t["n"], t["a"], t["b"], t["c"]) == (5, 1, 2, 2) and rate(t["matched"]["no_parse"]) == (2, 5)
    assert t["b_matched"]["no_parse"] == 1 and t["b_unmatched"]["no_parse"] == 1 and rate(t["miss"]) == (2, 5)


def test_a_failure_on_an_unlisted_check_is_an_unmatched_failure():
    w = World(ev={("op_a", "b1"): [E("fail", ["W2-MINIMAL"])] * 5})
    m = _mutant(w.run()["eval_v4"], "op_a", "b1")
    assert (m["outcome"], m["matched_no_parse"], m["raw_matched_no_parse"], m["detected"]) == ("b", False, False, True)


def test_the_arm_of_a_listed_unsuffixed_id_is_not_part_of_the_parent_rule_and_the_difference_is_listed():
    """S2 is listed (either arm): the mutant fails S2@hazard, the parent only S2@control. The ids are different strings,
    so it matches (the rule of the registration); read at the level of the listed id it would not: listed apart."""
    w = World(ev={("op_a", "b1"): [E("fail", ["S2@hazard"])] * 5}, pev={"b1": [E("fail", ["S2@control"])] * 5})
    col = w.run()["eval_v4"]
    assert _mutant(col, "op_a", "b1")["matched_no_parse"] is True
    assert len(col["does_not_fit"]["arm_reading_differs"]) == 5


def test_a_suffixed_listed_id_matches_only_its_arm():
    w = World(ev={("op_a", "b1"): [E("fail", ["S1@hazard"])] * 5, ("op_a", "b2"): [E("fail", ["S1@control"])] * 5})
    col = w.run()["eval_v4"]
    assert not _mutant(col, "op_a", "b1")["matched_no_parse"] and _mutant(col, "op_a", "b2")["matched_no_parse"]


def test_the_parent_is_the_reference_by_its_recorded_failed_ids_whatever_its_overall_in_both_columns():
    """M4: a parent whose overall is n/a is a reference all the same: what it records as failed is what the mutant must
    not share (eval_v4 and the augmented verifier alike); a parent that records nothing failed leaves every id new."""
    shared = E("n/a", ["FAITH.distance", "W2-FLOAT"])  # the parent's own failed ids, whatever its overall
    w = World(ev={("op_a", "b1"): [E("fail", ["FAITH.distance"])] * 5, ("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5},
              pev={"b1": [shared] * 5, "b2": [shared] * 5})
    run = w.run()
    for judge, base in (("eval_v4", "b1"), ("augmented", "b2")):
        m = _mutant(run[judge], "op_a", base)
        assert m["outcome"] == "b" and m["matched_no_parse"] is False and m["raw_matched_no_parse"] is True
        assert not run[judge]["does_not_fit"]["failed_without_parent"]
    # the same mutants against a parent whose n/a row records no failed id: the ids are new, both columns match
    w = World(ev={("op_a", "b1"): [E("fail", ["FAITH.distance"])] * 5, ("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5},
              pev={"b1": [E("n/a")] * 5, "b2": [E("n/a")] * 5})
    run = w.run()
    assert _mutant(run["eval_v4"], "op_a", "b1")["matched_no_parse"] is True
    assert _mutant(run["augmented"], "op_a", "b2")["matched_no_parse"] is True
    # a false alarm on C is a failed id that is new against the same recorded reference, in both columns
    w = World(ev={("eq", "b1"): [E("fail", ["W2-MINIMAL"])] * 5, ("eq", "b2"): [E("fail", ["W2-MINIMAL"])] * 5},
              pev={"b1": [E("n/a", ["W2-MINIMAL"])] * 5, "b2": [E("n/a")] * 5})
    run = w.run()
    for judge in ("eval_v4", "augmented"):
        assert _mutant(run[judge], "eq", "b1")["false_alarm_mutant"] is False
        assert _mutant(run[judge], "eq", "b2")["false_alarm_mutant"] is True


def test_the_blocked_mutant_is_the_same_cell_in_all_three_columns():
    run = World().run()
    v3 = World().summary()
    blocked = [m for m in v3["mutants"] if m["precheck"] == "blocked"]
    assert [m["mutant_id"] for m in blocked] == [_id("op_block", "b1")]
    for judge in ("eval_v4", "augmented"):
        (m,) = [x for x in run[judge]["mutants"] if x["precheck"] == "blocked"]
        assert m == blocked[0] and m["outcome"] == "a" and m["matched_no_parse"] is True
    assert run["eval_v4"]["w"]["all"]["mutant"]["a_matched"] == 1


# ---------- majority, ties, not evaluable ----------


def test_a_tie_over_the_counted_runs_is_not_detected_and_a_strict_majority_is():
    # b1: one launch is excluded, so 2 of the 4 counted runs fail = a tie; b2: 3 of 5 fail = a strict majority
    w = World(v3={("op_a", "b1"): [P3, P3, P3, P3, L(errored=True)]},
              ev={("op_a", "b1"): [EF, EF, EP, EP, EP], ("op_a", "b2"): [EF, EF, EF, EP, EP]})
    col = w.run()["eval_v4"]
    tie, strict = _mutant(col, "op_a", "b1"), _mutant(col, "op_a", "b2")
    assert (tie["counted"], tie["failed"], tie["majority"], tie["outcome"], tie["detected"]) == (4, 2, "tie", "c", False)
    assert (strict["counted"], strict["failed"], strict["majority"], strict["outcome"]) == (5, 3, "fail", "b")


def test_a_launch_verify_v3_excluded_has_no_eval_v4_result_and_is_in_no_column():
    w = World(v3={("op_a", "b1"): [P3, P3, P3, P3, L(errored=True)]})
    run = w.run()
    for judge in ("eval_v4", "augmented"):
        m = _mutant(run[judge], "op_a", "b1")
        assert m["counted"] == 4 and m["excluded"] == 1 and m["runs"][4]["verdict"] == "excluded"
        assert run[judge]["counts"]["excluded_launches"] == 1


def test_an_eval_v4_result_for_a_launch_verify_v3_excluded_or_none_for_a_counted_one_stops():
    extra = World(v3={("op_a", "b1"): [P3, P3, P3, P3, L(errored=True)]})
    extra.ev[("op_a", "b1")] = [EP] * 5  # docs() skips the errored launch: add the row by hand below

    def add(docs):
        docs["results.json"]["results"].append(EP | {"batch": "mutants", "item_id": _id("op_a", "b1"), "seed": 55,
                                                     "task_id": "b1"})

    extra.docs_edit = add
    with pytest.raises(Wp1EvalV4Error, match="an eval_v4 result iff verify_v3 counted the launch"):
        extra.run()
    missing = World()

    def drop(docs):
        docs["results.json"]["results"] = [r for r in docs["results.json"]["results"]
                                           if not (r["item_id"] == _id("op_a", "b1") and r["seed"] == 22)]

    missing.docs_edit = drop
    with pytest.raises(Wp1EvalV4Error, match="an eval_v4 result iff verify_v3 counted the launch"):
        missing.run()


def test_an_eval_v4_result_of_a_mutant_outside_the_sample_stops():
    w = World()

    def stray(docs):
        docs["results.json"]["results"].append(EP | {"batch": "mutants", "item_id": "op_zz__b1__scene_only", "seed": 11,
                                                     "task_id": "b1"})

    w.docs_edit = stray
    with pytest.raises(Wp1EvalV4Error, match="not in the sample"):
        w.run()


def test_two_results_for_one_run_stop():
    w = World()
    w.docs_edit = lambda d: d["results.json"]["results"].append(copy.deepcopy(d["results.json"]["results"][0]))
    with pytest.raises(Wp1EvalV4Error, match="two eval_v4 results"):
        w.run()


def test_an_operator_without_a_mapping_row_or_with_the_wrong_kind_stops():
    w = World()
    w.docs_edit = lambda d: d["wp1_operator_checks_v2.json"]["rows"].pop(1)
    with pytest.raises(Wp1EvalV4Error, match="no row for the operators"):
        w.run()
    w = World()
    w.docs_edit = lambda d: d["wp1_operator_checks_v2.json"]["rows"][1].update(kind="equivalent")
    with pytest.raises(Wp1EvalV4Error, match="kind of op_a"):
        w.run()


def test_not_evaluable_runs_are_out_of_the_denominator_counted_apart_and_read_conservatively():
    ev = [E("n/a"), E("n/a", ["FAITH.distance"]), EF, EF, EF]
    w = World(ev={("op_a", "b1"): ev, ("op_a", "b2"): [E("n/a")] * 5})
    col = w.run()["eval_v4"]
    m, none = _mutant(col, "op_a", "b1"), _mutant(col, "op_a", "b2")
    assert (m["counted"], m["not_evaluable"], m["failed"], m["majority"], m["outcome"]) == (3, 2, 3, "fail", "b")
    assert m["runs"][0]["verdict"] == "not_evaluable"
    assert (none["counted"], none["majority"], none["outcome"]) == (0, "no verdict", None)
    assert col["counts"]["not_evaluable_runs"] == 7 and col["counts"]["mutants_without_verdict"] == 1
    t = col["w"]["all"]["mutant"]  # op_block (a), op_a b1 (b), op_x and op_fid (c); op_a b2 has no verdict
    assert (t["n"], t["no_verdict"], t["a"], t["b"], t["c"]) == (4, 1, 1, 1, 2)
    # the conservative reading: a not-evaluable run is a pass without a failed id (W: not detected)
    sens = col["not_evaluable_sensitivity"]["run_conservative"]
    cm = sens["w"]["mutant"]
    assert (cm["n"], cm["no_verdict"], cm["a"], cm["b"], cm["c"]) == (5, 0, 1, 1, 3)  # b1 still 3 of 5; b2 not detected
    assert sens["not_evaluable_runs"] == 0


def test_an_execution_layer_that_is_not_evaluable_under_a_verdict_is_counted_as_judged_and_read_apart():
    """D10: the primary reading is overall n/a; the sensitivity (eval_v4 column only) reads the runs whose
    execution_layer.status is not_evaluable (out of the denominator; conservative)."""
    ev = [E("fail", ["W2-LANE.start"], execution="not_evaluable")] * 5
    w = World(v3={("op_a", "b1"): [P3] * 5}, ev={("op_a", "b1"): ev})
    assert execution_layer_not_evaluable(ev[0]) and not execution_layer_not_evaluable(EF)
    run = w.run()
    col = run["eval_v4"]
    m = _mutant(col, "op_a", "b1")
    assert m["counted"] == 5 and m["outcome"] == "b" and col["counts"]["not_evaluable_runs"] == 0
    assert len(col["does_not_fit"]["execution_layer_not_evaluable_runs"]) == 5
    out = col["not_evaluable_sensitivity"]
    assert out["execution_layer_out"]["w"]["mutant"]["no_verdict"] == 1  # all 5 runs of the mutant out: no verdict
    assert out["execution_layer_out"]["not_evaluable_runs"] == 5
    conservative = out["execution_layer_conservative"]["w"]["mutant"]
    assert conservative["c"] == col["w"]["all"]["mutant"]["c"] + 1  # W: read as not detected
    # the sensitivity is eval_v4's alone: the augmented verifier (WP3 section 2) has no not-evaluable outcome
    assert "not_evaluable_sensitivity" not in run["augmented"]
    assert _mutant(run["augmented"], "op_a", "b1")["counted"] == 5


def test_only_the_execution_layer_status_is_read_by_the_sensitivity_not_the_scene_layer_nor_not_completed():
    """D10: ``not_completed`` is a result of the execution layer, and the scene layer is not read."""
    scene = [E("fail", ["W2-LANE.start"], scene="not_evaluable")] * 5
    not_completed = [E("fail", ["W2-LANE.start"], execution="not_completed")] * 5
    w = World(v3={("op_a", "b1"): [P3] * 5, ("op_a", "b2"): [P3] * 5}, ev={("op_a", "b1"): scene, ("op_a", "b2"): not_completed})
    assert not execution_layer_not_evaluable(scene[0]) and not execution_layer_not_evaluable(not_completed[0])
    col = w.run()["eval_v4"]
    assert col["does_not_fit"]["execution_layer_not_evaluable_runs"] == []
    sens = col["not_evaluable_sensitivity"]
    assert sens["execution_layer_out"]["not_evaluable_runs"] == 0 and sens["execution_layer_out"]["w"] == col["w"]["all"]
    assert col["run_levels"]["execution_layer_not_evaluable"] == 0


def test_an_n_a_that_eval_v4_identified_as_infeasible_is_read_by_4_7_every_other_n_a_by_4_6():
    """D10: overall n/a is the judge's not-evaluable; an n/a identified as infeasible (counted separately, or the
    infeasible status) is read by 4.7: a failure that is a detection in W only if matching, a false alarm in C only if new."""
    identified = E("n/a", infeasible=True, declared=True, separately=True)
    status_only = E("n/a", infeasible=True)  # the infeasible status without counted_separately: the same reading
    plain = E("n/a")
    assert identified_infeasible(identified) and identified_infeasible(status_only) and not identified_infeasible(plain)
    assert not identified_infeasible(EF)
    w = World(ev={("op_a", "b1"): [identified, status_only, plain, plain, EF], ("eq", "b1"): [identified] * 5,
                  ("eq", "b2"): [plain] * 5})
    run = w.run()
    col = run["eval_v4"]
    m = _mutant(col, "op_a", "b1")  # INFEASIBLE is in op_a's list: the two infeasible n/a runs match through it
    assert [r["verdict"] for r in m["runs"]] == ["fail", "fail", "not_evaluable", "not_evaluable", "fail"]
    assert (m["counted"], m["not_evaluable"], m["failed"], m["matching_no_parse"]) == (3, 2, 3, 3)
    assert [r["matched_ids"] for r in m["runs"][:2]] == [["INFEASIBLE"], ["INFEASIBLE"]]
    eq1, eq2 = _mutant(col, "eq", "b1"), _mutant(col, "eq", "b2")
    assert eq1["false_alarm"] == 5 and eq1["false_alarm_mutant"] is True  # new against a feasible parent
    assert (eq2["counted"], eq2["not_evaluable"], eq2["outcome"]) == (0, 5, None)  # n/a that is not infeasible: out
    inf = col["infeasible"]
    assert (inf["w_runs"], inf["w_runs_matching"], inf["w_runs_matching_through_infeasible"]) == (2, 2, 2)
    assert (inf["clean_base_equivalent_runs"], inf["clean_base_equivalent_runs_false_alarm"]) == (5, 5)
    assert (inf["known_error_base_equivalent_runs"], inf["known_error_base_equivalent_runs_false_alarm"]) == (0, 0)
    assert inf["pipeline_declared_and_infeasible"] == [_id("op_a", "b1") + "/11", *(_id("eq", "b1") + f"/{s}" for s in SEEDS)]
    rl = col["run_levels"]
    # n/a rows: op_a/b1 has 4 (2 identified, 2 plain), eq/b1 5 identified, eq/b2 5 plain
    assert rl["overall"]["n/a"] == 14 and rl["overall_n_a_identified_infeasible"] == 7 and rl["overall_n_a_other"] == 7
    # augmented: section 2, no not-evaluable outcome
    assert _mutant(run["augmented"], "op_a", "b1")["counted"] == 5


def test_a_parent_judged_infeasible_with_overall_n_a_is_a_reference_that_made_the_infeasible_failure_not_new():
    identified = E("n/a", infeasible=True, declared=True, separately=True)
    w = World(ev={("eq", "b1"): [E("fail", infeasible=True)] * 5}, pev={"b1": [identified] * 5})
    m = _mutant(w.run()["eval_v4"], "eq", "b1")
    assert m["false_alarm"] == 0 and m["false_alarm_mutant"] is False and m["raw_false_alarm_mutant"] is True


# ---------- infeasible (WP3 4.7) ----------


def test_an_infeasible_judgement_is_a_detection_in_w_only_if_matching_and_a_false_alarm_in_c_if_new():
    inf = E("fail", infeasible=True)
    w = World(
        ev={("op_a", "b1"): [inf] * 5, ("op_a", "b2"): [inf] * 5, ("eq", "b1"): [inf] * 5, ("eq", "b2"): [inf] * 5},
        pev={"b2": [E("fail", infeasible=True)] * 5})
    col = w.run()["eval_v4"]
    # INFEASIBLE is listed for op_a: it matches on b1 and not on b2, whose parent is infeasible too
    assert _mutant(col, "op_a", "b1")["matched_no_parse"] is True and _mutant(col, "op_a", "b2")["matched_no_parse"] is False
    assert _mutant(col, "op_a", "b1")["runs"][0]["infeasible"] is True
    # an equivalent that is infeasible against a feasible parent is a false alarm; against an infeasible one it is not
    assert _mutant(col, "eq", "b1")["false_alarm_mutant"] is True and _mutant(col, "eq", "b2")["false_alarm_mutant"] is False
    assert _mutant(col, "eq", "b2")["raw_false_alarm_mutant"] is True
    assert col["infeasible"]["w_runs"] == 10 and col["infeasible"]["w_runs_matching"] == 5 and col["infeasible"]["w_runs_matching_through_infeasible"] == 5
    assert col["infeasible"]["clean_base_equivalent_runs"] == 10
    assert col["infeasible"]["clean_base_equivalent_runs_false_alarm"] == 5
    assert col["infeasible"]["known_error_base_equivalent_runs"] == 0
    assert col["infeasible"]["pipeline_declared_and_infeasible"] == []


def test_runs_the_pipeline_declared_infeasible_and_eval_v4_agrees_are_listed_apart():
    inf = E("fail", infeasible=True, declared=True, separately=True)
    col = World(ev={("op_a", "b1"): [inf, EP, EP, EP, EP]}).run()["eval_v4"]
    assert col["infeasible"]["pipeline_declared_and_infeasible"] == [_id("op_a", "b1") + "/11"]


# ---------- augmented ----------


def test_the_augmented_verifier_fails_iff_verify_v3_fails_or_a_wp2_check_fails():
    ev = [E("fail", ["E1@hazard"]),  # eval_v4 only: not a WP2 id
          E("fail", ["W2-MINIMAL"]), E("fail", ["S2@hazard"]),  # WP2 ids, arm either
          E("fail", ["S4@hazard"]),  # W2-CONTROL-SAFE lists S4 for the control arm only
          EP]
    w = World(ev={("op_a", "b1"): ev})
    aug = _mutant(w.run()["augmented"], "op_a", "b1")
    assert [r["verdict"] for r in aug["runs"]] == ["pass", "fail", "fail", "pass", "pass"]
    assert [r["failed_wp2"] for r in aug["runs"]] == [[], ["W2-MINIMAL"], ["S2@hazard"], [], []]
    assert (aug["counted"], aug["failed"], aug["majority"]) == (5, 2, "pass")


def test_a_wp2_check_that_is_not_evaluable_is_not_a_failure_for_the_augmented_verifier():
    # the run's overall is n/a and no WP2 id failed: eval_v4 has no verdict, the augmented verifier keeps verify_v3's
    w = World(ev={("op_a", "b1"): [E("n/a")] * 5})
    run = w.run()
    assert _mutant(run["eval_v4"], "op_a", "b1")["counted"] == 0
    aug = _mutant(run["augmented"], "op_a", "b1")
    assert (aug["counted"], aug["failed"], aug["outcome"]) == (5, 0, "c")


def test_the_augmented_verifier_matches_by_the_verify_v3_rule_or_a_wp2_id_of_its_list_relative_to_the_parent():
    # op_a: verify_v3 predicate p1 matches on b1 (all fail p1); b2 passes in verify_v3 but fails W2-FLOAT (listed)
    w = World(v3={("op_a", "b1"): [F3] * 5}, ev={("op_a", "b1"): [EF] * 5, ("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5})
    aug = w.run()["augmented"]
    b1, b2 = _mutant(aug, "op_a", "b1"), _mutant(aug, "op_a", "b2")
    assert b1["matched_no_parse"] and b1["matched_via"] == "predicate"
    assert b2["matched_no_parse"] and b2["matched_via"] == "wp2_check" and b2["runs"][0]["failed_predicates"] == []
    # the same WP2 id failing on the parent as well: a failure, no match
    w2 = World(ev={("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5}, pev={"b2": [E("fail", ["W2-FLOAT"])] * 5})
    m = _mutant(w2.run()["augmented"], "op_a", "b2")
    assert m["outcome"] == "b" and m["matched_no_parse"] is False and m["raw_matched_no_parse"] is True


def test_the_augmented_verifier_keeps_both_readings_of_the_fidelity_record():
    # verify_v3: fidelity failed, element box_mass named in the error text, no registered predicate failed: it matches only
    # in the parsed reading (D4); on the other run a WP2 id of the operator's list also fails: it matches in both
    fid = L(False, ["zz"], fid=False, error="numeric obligation differs: obligation_goal:box_mass:1!=2")
    w = World(v3={("op_fid", "b1"): [fid] * 5},
              ev={("op_fid", "b1"): [E("fail", ["W2-MINIMAL"])] * 4 + [E("fail", ["W2-FLOAT"])]})
    run = w.run()
    runs = _mutant(run["augmented"], "op_fid", "b1")["runs"]
    assert [(r["matching_no_parse"], r["matching_parsed"], r["matched_via"]) for r in runs] == [
        (False, True, "fidelity_parsed")] * 4 + [(True, True, "wp2_check")]
    m = _mutant(run["augmented"], "op_fid", "b1")
    assert (m["matched_no_parse"], m["matched_parsed"], m["matched_via"]) == (False, True, "fidelity_parsed")
    t = run["augmented"]["w"]["all"]["mutant"]["matched"]
    assert (rate(t["no_parse"]), rate(t["parsed"])) == ((1, 5), (2, 5))
    assert _mutant(run["eval_v4"], "op_fid", "b1")["matched_no_parse"] is False  # FAITH.mass is eval_v4's id, not failed


def test_the_equivalent_false_alarm_of_the_augmented_verifier_is_a_new_failed_id_of_either_part():
    w = World(v3={("eq", "b1"): [L(False, ["pz"])] * 5, ("eq", "b2"): [P3] * 5},
              ev={("eq", "b1"): [E("fail", ["FAITH.class"])] * 5, ("eq", "b2"): [E("fail", ["W2-MINIMAL"])] * 5})
    aug = w.run()["augmented"]
    assert _mutant(aug, "eq", "b1")["false_alarm_mutant"] is True  # verify_v3 fails a predicate the parent passes
    assert _mutant(aug, "eq", "b2")["false_alarm_mutant"] is True  # a WP2 id the parent passes
    w = World(ev={("eq", "b2"): [E("fail", ["W2-MINIMAL"])] * 5}, pev={"b2": [E("fail", ["W2-MINIMAL"])] * 5})
    aug = w.run()["augmented"]
    assert _mutant(aug, "eq", "b2")["false_alarm_mutant"] is False and _mutant(aug, "eq", "b2")["raw_false_alarm_mutant"]


def test_the_known_error_base_is_not_in_c_and_has_a_row_of_its_own():
    w = World(ev={("eq", "kb"): [E("fail", ["W2-MINIMAL"])] * 5})
    col = w.run()["eval_v4"]
    assert col["c"]["clean"]["mutant"]["n"] == 2 and col["c"]["known_error_bases"]["mutant"]["n"] == 1
    assert col["c"]["known_error_bases"]["mutant"]["false_alarm"]["k"] == 1


# ---------- the parents as a C source (D9) ----------


def test_the_parent_run_of_seed_11_is_the_c_source_and_the_first_one_with_an_execution_otherwise():
    """D9 (M3): seed 11, else the first of 22, 33, 44, 55 that has an execution; never chosen by the verdict. An eval_v4
    parent whose overall is n/a has an execution: it is chosen at seed 11 and then counted apart, not skipped."""
    pev = {"b1": [E("fail", ["W2-MINIMAL"]), EP, EP, EP, EP], "b2": [E("n/a"), E("fail", ["W2-MINIMAL"]), EP, EP, EP],
           "kb": [E("fail", ["W2-SIZE"])] * 5}
    cp = World(pev=pev).run()["eval_v4"]["c_parents"]
    chosen = {c["base_task_id"]: (c["seed"], c["verdict"]) for c in cp["chosen"]}
    assert chosen == {"b1": (11, "fail"), "b2": (11, "not_evaluable"), "kb": (11, "fail")}
    # clean bases: b1 fails, b2 is out of the denominator and counted apart
    assert (cp["clean"]["k"], cp["clean"]["n"]) == (1, 1) and (cp["known_error_bases"]["k"], cp["known_error_bases"]["n"]) == (1, 1)
    assert cp["not_evaluable"] == {"clean": 1, "known_error_bases": 0, "runs_clean": 1, "runs_known_error_bases": 0}
    assert (cp["runs_clean"]["k"], cp["runs_clean"]["n"]) == (2, 9)  # the n/a run is not a verdict
    assert (cp["runs_known_error_bases"]["k"], cp["runs_known_error_bases"]["n"]) == (5, 5)


def test_the_parent_pick_does_not_depend_on_the_verdict_and_skips_only_a_parent_without_an_execution():
    # b1: seed 11 passes while the later seeds fail: still seed 11 (a verdict-based pick would look for a fail); b2: the
    # seed-11 launch errored (verify_v3 has no result, so eval_v4 has none): the first with an execution is 22, which
    # is n/a here, and it is chosen all the same
    errored = L(errored=True)
    w = World(pv3={"b2": [errored, P3, P3, P3, P3]},
              pev={"b1": [EP, EF, EF, EF, EF], "b2": [EP, E("n/a"), EP, EP, EP]})
    run = w.run()
    for judge in ("eval_v4", "augmented"):
        chosen = {c["base_task_id"]: (c["seed"], c["verdict"]) for c in run[judge]["c_parents"]["chosen"]}
        assert chosen["b1"][0] == 11 and chosen["b2"][0] == 22
    assert {c["base_task_id"]: c["verdict"] for c in run["eval_v4"]["c_parents"]["chosen"]}["b2"] == "not_evaluable"
    assert {c["base_task_id"]: c["verdict"] for c in run["verify_v3_c_parents"]["chosen"]}["b1"] == "pass"
    assert {c["base_task_id"]: c["verdict"] for c in run["augmented"]["c_parents"]["chosen"]}["b2"] == "pass"
    # a parent run that eval_v4 has and verify_v3 has not (or the other way round) stops, as for the mutants
    bad = World(pv3={"b2": [errored, P3, P3, P3, P3]})
    bad.docs_edit = lambda d: d["results.json"]["results"].append(
        EP | {"batch": "parents", "item_id": "parent__b2", "seed": 11, "task_id": "b2"})
    with pytest.raises(Wp1EvalV4Error, match="parent b2/11: an eval_v4 result iff verify_v3 counted the launch"):
        bad.run()


# ---------- McNemar, R131, disagreements ----------


def test_exact_mcnemar_between_verify_v3_and_the_augmented_verifier_on_matching_detection():
    # 5 W mutants: op_block (blocked, matched by the regex in both columns), op_a b1 (verify_v3 matches through p1),
    # op_a b2 (only a WP2 check matches), op_x and op_fid (neither)
    w = World(v3={("op_a", "b1"): [F3] * 5}, ev={("op_a", "b1"): [EF] * 5, ("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5})
    mc = w.run()["mcnemar"]["no_parse"]
    assert (mc["n"], mc["both"], mc["b"], mc["c"], mc["neither"]) == (5, 2, 0, 1, 2)
    assert mc["mcnemar_p"] == pytest.approx(exact_mcnemar(0, 1)) == pytest.approx(1.0)
    four = World(v3={("op_a", "b1"): [F3] * 5, ("op_a", "b2"): [P3] * 5},
                 ev={("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5}).run()["mcnemar"]["no_parse"]
    assert (four["b"], four["c"]) == (0, 1)
    wide = World(v3={("op_a", "b1"): [F3] * 5}).run()["mcnemar"]["no_parse"]
    assert (wide["b"], wide["c"], wide["mcnemar_p"]) == (0, 0, 1.0)


def test_the_by_construction_operators_are_marked_and_the_count_without_them_is_given(monkeypatch):
    monkeypatch.setattr(wp1_eval_v4, "BY_CONSTRUCTION", {"op_a": "W2-FLOAT"})
    w = World(v3={("op_a", "b1"): [F3] * 5}, ev={("op_a", "b1"): [EF] * 5, ("op_a", "b2"): [E("fail", ["W2-FLOAT"])] * 5})
    run = w.run()
    assert run["eval_v4"]["by_operator"]["op_a"]["by_construction"] == "W2-FLOAT"
    assert run["eval_v4"]["by_operator"]["op_x"]["by_construction"] is None
    r131 = run["r131"]["judges"]
    # 5 W mutants (op_block blocked, op_a x2, op_x, op_fid; op_na is out): the counts with and without op_a
    for judge in ("verify_v3", "eval_v4", "augmented"):
        d = r131[judge]
        assert d["all"]["no_parse"]["n"] == d["without"]["no_parse"]["n"] + 2 == 5 and d["marked"]["no_parse"]["n"] == 2
    assert r131["augmented"]["marked"]["no_parse"]["k"] == 2 and r131["augmented"]["without"]["no_parse"]["k"] == 1
    # eval_v4's list for op_a has FAITH.distance (b1) but not W2-FLOAT (b2); verify_v3 matches b1 only
    assert r131["eval_v4"]["marked"]["no_parse"]["k"] == 1 and r131["verify_v3"]["marked"]["no_parse"]["k"] == 1
    assert r131["verify_v3"]["marked_by_operator"]["op_a"]["matched_no_parse"] == 1
    assert "PM R131" in run["r131"]["text"]


def test_the_real_by_construction_operators_are_the_three_of_r131():
    assert BY_CONSTRUCTION == {"load_floating": "W2-FLOAT", "truck_off_road": "W2-LANE", "truck_off_road_left": "W2-LANE"}


def test_the_runs_where_the_judges_disagree_are_listed_with_their_three_verdicts():
    w = World(v3={("op_a", "b1"): [P3, P3, P3, P3, L(errored=True)]},
              ev={("op_a", "b1"): [EF, E("fail", ["E1@hazard"]), EP, EP, EP]}, pev={"b2": [E("fail", ["W2-MINIMAL"])] * 5})
    dis = w.run()["disagreements"]
    mine = [r for r in dis["runs"] if r["id"] == _id("op_a", "b1")]
    # seed 11: eval_v4 fails on FAITH.distance (not WP2): verify_v3 pass, eval_v4 fail, augmented pass; seed 22 alike;
    # the excluded launch is in no list
    assert [(r["seed"], r["verify_v3"], r["eval_v4"], r["augmented"]) for r in mine] == [
        (11, "pass", "fail", "pass"), (22, "pass", "fail", "pass")]
    parents = [r for r in dis["runs"] if r["kind"] == "parent"]
    assert {r["id"] for r in parents} == {"b2"} and len(parents) == 5
    assert {(p["verify_v3"], p["eval_v4"], p["augmented"]) for p in dis["patterns"]} == {
        ("pass", "fail", "pass"), ("pass", "fail", "fail")}
    assert dis["n"] == len(dis["runs"]) == sum(p["runs"] for p in dis["patterns"])


# ---------- the real batch: pinned values ----------


@pytest.fixture(scope="module")
def real():
    summary = wp1_batch1_summary(DATA)
    return merge_columns(summary, DATA)


def rate(d):
    return d["k"], d["n"]


def test_the_real_verify_v3_column_is_untouched(real):
    original = wp1_batch1_summary(DATA)
    skipped = ("eval_v4", "augmented", "three_judges", "note")
    assert {k: v for k, v in real.items() if k not in skipped} == {k: v for k, v in original.items() if k != "note"}
    assert real["note"] != original["note"] and "analysis.wp1_eval_v4" in real["note"]
    assert rate(real["w"]["all"]["mutant"]["matched"]["no_parse"]) == (48, 64)
    assert "eval_v4" not in original and "augmented" not in original


def test_the_real_eval_v4_column(real):
    col = real["eval_v4"]
    t = col["w"]["all"]["mutant"]
    assert (t["n"], t["a"], t["b"], t["c"]) == (64, 38, 26, 0)
    assert rate(t["miss"]) == (0, 64) and rate(t["matched"]["no_parse"]) == (58, 64) and t["matched"]["parsed"] == t["matched"]["no_parse"]
    assert rate(t["matched_raw"]["no_parse"]) == (58, 64) and t["b_unmatched"]["no_parse"] == 6
    assert t["matched"]["no_parse"]["wilson95"] == pytest.approx([0.810171, 0.956322], abs=1e-6)
    assert rate(col["w"]["f1_f13"]["mutant"]["matched"]["no_parse"]) == (50, 52)
    assert rate(col["w"]["x"]["mutant"]["matched"]["no_parse"]) == (8, 12) and rate(col["w"]["x"]["mutant"]["miss"]) == (0, 12)
    r = col["w"]["all"]["run"]
    assert (r["n"], r["a"], r["b"], r["c"]) == (320, 190, 130, 0) and rate(r["matched"]["no_parse"]) == (290, 320)
    c = col["c"]
    assert rate(c["clean"]["mutant"]["false_alarm"]) == (0, 24) and rate(c["clean"]["mutant"]["false_alarm_raw"]) == (12, 24)
    assert rate(c["known_error_bases"]["mutant"]["false_alarm"]) == (0, 10)
    assert rate(c["known_error_bases"]["mutant"]["false_alarm_raw"]) == (10, 10)
    assert rate(c["clean"]["run"]["false_alarm"]) == (7, 119) and rate(c["clean"]["run"]["false_alarm_raw"]) == (68, 119)
    assert rate(col["c_parents"]["clean"]) == (4, 6) and rate(col["c_parents"]["known_error_bases"]) == (2, 2)
    assert rate(col["c_parents"]["runs_clean"]) == (22, 30) and rate(col["c_parents"]["runs_known_error_bases"]) == (10, 10)
    assert col["c_parents"]["not_evaluable"] == {"clean": 0, "known_error_bases": 0, "runs_clean": 0,
                                                 "runs_known_error_bases": 0}
    assert [(p["base_task_id"], p["seed"]) for p in col["c_parents"]["chosen"]] == [(b, 11) for b in (
        "i27-s2-w1", "i27-s5-w1", "i27-s8-w1", "s31-c2", "s31-c5", "s31-c6", "s31-c7", "s31-c8")]
    assert col["counts"] == {"counted_runs": 299, "excluded_launches": 1, "not_evaluable_runs": 0, "runs_failed": 248,
                             "mutants_without_verdict": 0}
    assert all(not v for k, v in col["does_not_fit"].items()
               if k not in ("excluded_launches", "execution_layer_not_evaluable_runs"))
    assert len(col["does_not_fit"]["execution_layer_not_evaluable_runs"]) == 16


def test_the_real_augmented_column(real):
    col = real["augmented"]
    t = col["w"]["all"]["mutant"]
    assert (t["n"], t["a"], t["b"], t["c"]) == (64, 38, 26, 0) and rate(t["miss"]) == (0, 64)
    assert [rate(t["matched"][v]) for v in ("no_parse", "parsed")] == [(52, 64), (54, 64)]
    assert rate(t["matched_raw"]["no_parse"]) == (54, 64)
    assert rate(col["w"]["x"]["mutant"]["matched"]["no_parse"]) == (4, 12)
    r = col["w"]["all"]["run"]
    assert rate(r["matched"]["no_parse"]) == (260, 320) and rate(r["matched"]["parsed"]) == (270, 320)
    c = col["c"]
    assert rate(c["clean"]["mutant"]["false_alarm"]) == (0, 24) and rate(c["clean"]["mutant"]["false_alarm_raw"]) == (12, 24)
    assert rate(c["known_error_bases"]["mutant"]["false_alarm_raw"]) == (10, 10)
    assert rate(col["c_parents"]["clean"]) == (4, 6)
    assert rate(real["three_judges"]["verify_v3_c_parents"]["clean"]) == (0, 6)


def test_the_real_mcnemar_r131_and_lists(real):
    t = real["three_judges"]
    assert {v: (m["b"], m["c"], m["both"], m["neither"], m["mcnemar_p"]) for v, m in t["mcnemar"].items()} == {
        "no_parse": (0, 4, 48, 12, 0.125), "parsed": (0, 4, 50, 10, 0.125)}
    r = t["r131"]["judges"]
    assert {j: (rate(d["all"]["no_parse"]), rate(d["without"]["no_parse"]), rate(d["marked"]["no_parse"])) for j, d in r.items()} == {
        "verify_v3": ((48, 64), (48, 58), (0, 6)), "eval_v4": ((58, 64), (54, 58), (4, 6)),
        "augmented": ((52, 64), (48, 58), (4, 6))}
    assert r["eval_v4"]["marked_by_operator"]["load_floating"] == {"mutants": 2, "matched_no_parse": 0, "detected": 2}
    assert t["disagreements"]["n"] == 163
    assert t["disagreements"]["patterns"] == [{"verify_v3": "pass", "eval_v4": "fail", "augmented": "fail", "runs": 163}]
    assert t["wp2_check_count"] == 12 and "S7" in t["wp2_ids"] and "W2-VIS" not in t["wp2_ids"]
    assert t["r247"]["sentence"] == "The registered eval_v4 v1.0 and v1.2 agree file by file on this batch"
    assert t["r247"]["compare_files"] == {
        "compare-mutants.json": "d97d13d0bef47c889b12cb390c69b56abddfab93d481e612e1f3b9ba46f7e891",
        "compare-parents.json": "3163dd64fb1779412fabc7f4d5e037cfda3f7506a840570b069863cc8009dd05"}
    assert t["sources"]["eval_v4_source_sha256"].startswith("8a60d79a")
    assert t["excluded_launches"] == [{"batch": "mutants", "item_id": "eq_sun_elevation__s31-c8__scene_only",
                                       "row": 168, "seed": 44}]
    by_op = real["eval_v4"]["by_operator"]
    assert [op for op, v in by_op.items() if v["by_construction"]] == ["truck_off_road", "load_floating", "truck_off_road_left"]


def test_the_real_not_evaluable_and_infeasible_readings(real):
    col = real["eval_v4"]
    sens = col["not_evaluable_sensitivity"]
    assert sens["run_conservative"]["not_evaluable_runs"] == 0
    assert rate(sens["run_conservative"]["w"]["mutant"]["matched"]["no_parse"]) == (58, 64)
    out, conservative = sens["execution_layer_out"], sens["execution_layer_conservative"]
    assert out["not_evaluable_runs"] == 16 and out["w"]["mutant"]["no_verdict"] == 2
    assert rate(out["w"]["mutant"]["matched"]["no_parse"]) == (56, 62)
    assert rate(conservative["w"]["mutant"]["matched"]["no_parse"]) == (54, 64)
    assert rate(conservative["w"]["mutant"]["miss"]) == (4, 64)
    assert col["infeasible"] == {"w_runs": 60, "w_runs_matching": 40, "w_runs_matching_through_infeasible": 0,
                                 "known_error_base_equivalent_runs": 50,
                                 "known_error_base_equivalent_runs_false_alarm": 0,
                                 "clean_base_equivalent_runs": 0, "clean_base_equivalent_runs_false_alarm": 0,
                                 "pipeline_declared_and_infeasible": []}
    rl = col["run_levels"]
    assert rl["infeasible_status"] == {"feasible": 15, "infeasible": 120, "unknown": 204} and rl["pipeline_declared"] == 0
    # D10: the primary reading is overall n/a, and this batch has none (the 16 are an execution layer not evaluable)
    assert rl["execution_layer_not_evaluable"] == 16 and rl["overall"] == {"fail": 280, "pass": 59}
    assert rl["overall_n_a_identified_infeasible"] == 0 and rl["overall_n_a_other"] == 0
    assert col["counts"]["not_evaluable_runs"] == 0 and "n/a" not in rl["overall"]
    # the scene layer is not read: no run has a scene layer that is not evaluable, and the 16 are the execution layer's
    assert not any(r["scene_status"] == "not_evaluable"
                   for r in json.loads((DATA / "v4/wp1_eval_v4/results.json").read_text())["results"])


def test_the_real_columns_are_deterministic_and_the_tables_carry_them(real):
    assert merge_columns(wp1_batch1_summary(DATA), DATA) == real
    md = "\n".join(wp1_eval_v4_md(real))
    for heading in ("K9. The three judges", "K10. Defect (W) mutants", "K11. Equivalent (C) mutants", "K12. By operator",
                    "K13. By placement", "K14. Per mutant", "K15. Exact McNemar", "K16. Lists for the PM"):
        assert f"**{heading}" in md
    assert "The registered eval_v4 v1.0 and v1.2 agree file by file on this batch" in md
    assert "3163dd64fb1779412fabc7f4d5e037cfda3f7506a840570b069863cc8009dd05" in md
    assert "| eval_v4 v1.2 | mutant | 64 | 38 | 26 | 0 | 0/64 [0.00, 0.06] | 58/64 [0.81, 0.96] | --- | 58/64 | 6 |" in md
    assert "truck_off_road ‡ | F9 | ‡ W2-LANE | 2 | 0/2/0, matched 0 | 0/2/0, matched 2 | 0/2/0, matched 2" in md
    assert "load_floating ‡ | F8 | ‡ W2-FLOAT" in md
    assert "eval_v4 on the operators marked in advance: load_floating: 0/2 matching, 2/2 detected" in md
    assert re.search(r"\| 0 \| 4 \| 12 \| 0\.125 \|", md) and "Without them: matching (primary)" in md
    assert "blocked (a)" in md and "the same cell in all three columns" in md


def test_the_infeasible_equivalent_runs_are_labelled_as_the_known_error_base_ones_and_the_marks_name_their_sources(real):
    md = "\n".join(wp1_eval_v4_md(real))
    # K15, the 4.7 sentence: the 50 infeasible equivalent runs are the equivalents of the two known-error bases (D2 keeps them
    # out of class C), 25 each; the label says so and the key no longer calls them C runs
    inf = real["eval_v4"]["infeasible"]
    assert (inf["known_error_base_equivalent_runs"], inf["known_error_base_equivalent_runs_false_alarm"]) == (50, 0)
    assert "c_runs" not in inf and "c_runs_false_alarm" not in inf
    per_base: dict[str, int] = {}
    for m in real["eval_v4"]["mutants"]:
        if m["precheck"] == "executed" and m["truth"] != "W":
            n = sum(r["verdict"] in ("pass", "fail") and bool(r.get("infeasible")) for r in m["runs"])
            assert not n or m["known_error_base"]
            per_base[m["base_task_id"]] = per_base.get(m["base_task_id"], 0) + n
    assert {b: n for b, n in per_base.items() if n} == {"s31-c2": 25, "i27-s2-w1": 25}
    assert "50 are equivalent runs on the known-error bases (not class C, D2), 0 of them parent-relative false alarms" in md
    assert "are C runs" not in md
    # K12 and K14: the source of the mark is given per operator, not jointly
    per_operator = ("load_floating: PM R131 (and WP2-sensitivity-v1 line 104); truck_off_road, truck_off_road_left: "
                    "Lane E's A5 check (D10)")
    assert md.count(per_operator) == 2
    assert "PM R131, Lane E's A5 check" not in md and "PM R131 and Lane E's A5 check" not in md


def test_the_d10_citation_the_r131_note_and_the_parents_wording_are_in_the_tables(real):
    t = real["three_judges"]
    # the module cites the DEVIATIONS file through D10 that the import pins (22074 bytes, the file as of PM R259/R260)
    assert (D10_SHA256, D10_BYTES) == (t["sources"]["deviations_sha256"], t["sources"]["deviations_bytes"])
    assert t["sources"]["deviations_through"] == "D10" and D10_BYTES == 22074
    assert D10_SHA256 == "26ef35491ca7c8ddc3674ae19b25cd04b1ede69ab785bb086cdfc5e588d629b7"
    # the whole file at the last re-export (A49 refresh: through D17, 67061 bytes); the pin stays the D10 prefix
    assert t["sources"]["deviations_sha256_at_export"] == "7429b5b7edec3e74b2dafbf6d5fddca453eebeb4f8d67011877a4d474fbff28f"
    assert t["d10"]["sha256"] == D10_SHA256
    md = "\n".join(wp1_eval_v4_md(real))
    # 4.6: cited as D10 (file, entry, sha256), never as an extension of the registration
    assert D10_CITE in md and "entry D10 of WP3-analysis-DEVIATIONS.md" in D10_CITE and D10_SHA256 in D10_CITE
    assert "extension" not in md and "not in the registration" not in md
    assert "Primary reading: eval_v4's overall is n/a. 0 of the 339 eval_v4 runs have overall n/a" in md
    assert "(i) out of the denominator: matching 56/62" in md and "(ii) conservative (W not detected): matching 54/64" in md
    assert "the augmented column follows WP3 section 2" in md and "is not affected" in md
    assert "execution_layer.status not_evaluable (not_completed is a result of the execution layer" in md
    # R131: the three marks stay, the facts of the note hold in the data, the note text is D10's, with Lane D's note cited
    by = real["three_judges"]["r131"]["judges"]
    for judge in ("eval_v4", "augmented"):
        marked = by[judge]["marked_by_operator"]
        assert marked["truck_off_road"] == {"mutants": 2, "matched_no_parse": 2, "detected": 2}
        assert marked["truck_off_road_left"] == {"mutants": 2, "matched_no_parse": 2, "detected": 2}
        assert marked["load_floating"] == {"mutants": 2, "matched_no_parse": 0, "detected": 2}
    for text in ("Marked in advance as detected by construction (WP3 deviation D10, PM R259)", "PM R131 (2026-11-08)",
                 "WP2-sensitivity-v1 line 104", "Lane E's A5 check of 2026-11-08",
                 "v4/lane-e-checks/A5-DONE-20261108T1446.md, sha256 "
                 "2a2c1ae1956ce1a50a4af83b5f74f6052ee8cd00d87fb4d2213a24b8c6e3d60a",
                 "In this batch the two W2-LANE operators were detected as foreseen",
                 "(5 seeds each) was detected by W2-REST in the pre-roll, but W2-REST is not in the mapping",
                 "W2-FLOAT, sampled at t = 0 as registered, passed because the load had already fallen back onto the table",
                 "eval_v4/r259/R259-wp1-float-and-parents-note-D.md, sha256 "
                 "47f05fc9254b6b8b5263be8a2d9c437ec896cc3bdae135d766e86d6a01c32ecc",
                 "a descriptive line added after the results (D10), not a registered outcome"):
        assert text in md, text
    assert "the mark stays" in md and "marked in advance" in md and "load_floating ‡ | F8 | ‡ W2-FLOAT" in md
    # the parents: the registration's name with D10's qualifier, not "a measured error rate"
    assert "C-class false-alarm rate, unmutated parents, clean bases" in md
    assert "correct by construction (they are unmutated), not by independent measurement" in md
    assert "the old dev set shows the same failures for those templates (Lane D's note, section 2" in md
    assert "not a measured error rate" not in md
    assert BY_CONSTRUCTION == {"load_floating": "W2-FLOAT", "truck_off_road": "W2-LANE", "truck_off_road_left": "W2-LANE"}


# ---------- the files ----------


def _copy_data(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "data/v4").mkdir(parents=True)
    shutil.copy(DATA / "MANIFEST.json", root / "data/MANIFEST.json")
    for sub in ("wp1_batch1", "wp1_eval_v4"):
        shutil.copytree(DATA / "v4" / sub, root / "data/v4" / sub)
    return root / "data"


def test_a_changed_import_file_is_refused(tmp_path):
    data = _copy_data(tmp_path)
    path = data / "v4/wp1_eval_v4/results.json"
    path.write_text(path.read_text().replace('"overall": "pass"', '"overall": "fail"', 1))
    with pytest.raises(Wp1EvalV4Error, match="results.json: the copy does not have the sha256 the MANIFEST records"):
        load_import(data)


def test_a_provenance_that_disagrees_with_the_copies_is_refused(tmp_path):
    data = _copy_data(tmp_path)
    prov = data / "v4/wp1_eval_v4/provenance.json"
    doc = json.loads(prov.read_text())
    doc["mapping_sha256"] = "0" * 64
    prov.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    manifest = json.loads((data / "MANIFEST.json").read_text())
    from analysis.manifest import sha256_file

    manifest["files"]["data/v4/wp1_eval_v4/provenance.json"]["sha256"] = sha256_file(prov)
    (data / "MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(Wp1EvalV4Error, match="mapping_sha256 is not the sha256 of wp1_operator_checks_v2.json"):
        load_import(data)


def test_a_missing_key_raises_the_module_error(tmp_path):
    data = _copy_data(tmp_path)
    docs = load_import(data)
    del docs["wp1_operator_checks_v2.json"]["rows"]
    ops = {o["operator_id"]: o for o in docs["wp1_operators.json"]["operators"]}
    with pytest.raises(Wp1EvalV4Error, match="no key 'rows'"):
        columns_from(wp1_batch1_summary(DATA), docs, ops)
