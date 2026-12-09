import json
import math
import shutil
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from wp7_synthetic import build_source, deviation, lock_row, make_record

from analysis.execution import CAPABILITY_NAMES, TASK_SETS, run_key
from analysis.export_wp7_locked import SPECS, v1_cells
from analysis.export_wp7_locked import main as export_main
from analysis.make_all import main as make_all
from analysis.review_v1 import _passed, review_summary, set_summary
from analysis.site import PHRASINGS, SEEDS, SITE_TASKS
from analysis.stats import exact_mcnemar, wilson_interval
from analysis.tex_blocks import MAIN_TEX, read_blocks, replace_blocks
from analysis.wp7_locked import (
    LIMITATIONS,
    LOCK_FAMILIES,
    Wp7Error,
    candidate_after_revert,
    deviation_family,
    deviation_summary,
    load_locked,
    model_refusal,
    pair_class,
    paired_table,
    segment_summary,
    step_info,
    wp7_locked_summary,
    wp7_tables_md,
)

REPO = Path(__file__).resolve().parent.parent
GROUPS = {1: "One", 2: "Two"}
KINDS = ("C", "O1")


def _cell(i: int) -> tuple[str, int]:
    return (f"t{i}", 11)


# ---------- deviation families, steps, refusals ----------


@pytest.mark.parametrize("path, family", [
    ("/materials/rubber/friction", "materials"),
    ("/materials/rubber", "materials"),
    ("/material_pairs/rubber+wood/restitution", "material_pairs"),
    ("/material_pairs/rubber+wood", "material_pairs"),
    ("/part_materials/table/top/material_id", "part_materials"),
    ("/part_collisions/table/top/detection", "part_collisions"),
    ("/bodies/box/mass_kg", "bodies[].mass_kg"),
    ("/stepping/solver", "stepping"),
    ("/stepping", "stepping"),
    ("/buoyancy/density", "buoyancy"),
    ("/stabiliser/bound_nm", "stabiliser"),
    ("/stabiliser", "stabiliser"),
    ("/base_scene/robots/jackal/payload/mass_kg", "base_scene/robots/*/payload/mass_kg"),
])
def test_every_section_5_1_family_has_a_path_rule(path, family):
    assert deviation_family(path) == family
    assert family in LOCK_FAMILIES


@pytest.mark.parametrize("path", [
    "/actors/0/pose/position/z",  # free to evolve, so never in the log
    "/bodies/box/colliders/0/size_m/1",
    "/bodies/box",
    "/base_scene/robots/jackal/payload",
    "/part_collisions/table",
    "materials/rubber",
    "",
])
def test_a_path_no_family_rule_matches_raises(path):
    with pytest.raises(Wp7Error, match="no rule gives the family"):
        deviation_family(path)


def test_the_families_are_the_nine_locked_fields_in_the_registered_order():
    assert LOCK_FAMILIES == (
        "materials", "material_pairs", "part_materials", "part_collisions", "bodies[].mass_kg", "stepping",
        "buoyancy", "stabiliser", "base_scene/robots/*/payload/mass_kg",
    )


def test_a_step_with_two_families_is_in_both_and_logged_only_actions_are_not_deviations():
    cell = _cell(1)
    row = lock_row(cell, 1, [
        deviation("/stabiliser/bound_nm"), deviation("/stabiliser/gain"),
        deviation("/part_collisions/table/top/detection", "restored_part_entry"),
        deviation("/materials/new", "kept_new_material"),
    ])
    info = step_info(row)
    assert info["families"] == ["part_collisions", "stabiliser"]  # registered order, each once
    assert info["changed"] and info["logged_only"] == ["kept_new_material"] and not info["refused"]


def test_a_step_with_only_logged_actions_or_none_did_not_try_to_change_a_locked_field():
    assert not step_info(lock_row(_cell(1), 1, []))["changed"]
    only = step_info(lock_row(_cell(1), 1, [deviation("/materials/x", "kept_new_material"),
                                            deviation("/part_materials/b/p", "parent_entry_for_missing_part"),
                                            deviation("/part_collisions/b/p", "kept_new_part_entry")]))
    assert not only["changed"] and only["families"] == [] and len(only["logged_only"]) == 3


def test_an_unknown_action_schema_or_a_refusal_without_deviation_raises():
    with pytest.raises(Wp7Error, match="unknown action"):
        step_info(lock_row(_cell(1), 1, [deviation("/stabiliser/x", "mystery")]))
    row = lock_row(_cell(1), 1, [])
    row["schema_version"] = "isarc27-v4-physics-lock/v0"
    with pytest.raises(Wp7Error, match="schema"):
        step_info(row)
    with pytest.raises(Wp7Error, match="refused step without"):
        step_info(lock_row(_cell(1), 1, [deviation("/materials/x", "kept_new_material")], refused=True))


def test_the_candidate_after_a_revert_is_refused_passed_failed_or_never_run():
    a = _cell(1)
    passed = make_record(a, 1, "C", passed=True, generations=2)
    failed = make_record(a, 1, "C", passed=False, generations=2)
    short = make_record(a, 1, "C", passed=False, generations=1)
    info = step_info(lock_row(a, 1, [deviation("/stabiliser/x")]))
    assert candidate_after_revert(passed, info) == "passed"  # revert, then pass
    assert candidate_after_revert(failed, info) == "executed_not_passed"
    assert candidate_after_revert(short, info) == "not_executed"
    refused = step_info(lock_row(a, 1, [deviation("/stabiliser/x")], refused=True))
    assert candidate_after_revert(short, refused) == "refused"
    # a passed run whose selected candidate is an earlier one: the reverted step's candidate did not pass
    earlier = make_record(a, 1, "C", passed=True, generations=2)
    earlier["selection"]["candidate_id"] = earlier["executions"][0]["candidate_id"]
    assert candidate_after_revert(earlier, info) == "executed_not_passed"


def test_a_physics_lock_refusal_is_counted_apart_from_an_ordinary_one():
    def mr(reason):
        return make_record(_cell(1), 1, "C", passed=False, generations=0, outcome="MODEL_REFUSAL", reason=reason)

    assert model_refusal(mr("physics_lock: the scene with its physics put back is invalid: ValueError")) == "physics_lock"
    assert model_refusal(mr("planner reply was invalid twice: ValueError")) == "ordinary"
    assert model_refusal(mr("evolution failed; physics_lock: later in the text")) == "ordinary"  # a prefix, not a substring
    assert model_refusal(mr("")) == "ordinary"
    assert model_refusal(make_record(_cell(1), 1, "C", passed=False, outcome="BUDGET_EXHAUSTED",
                                     reason="physics_lock: not a refusal")) is None
    assert model_refusal(make_record(_cell(1), 1, "C", passed=True)) is None


def _runs():
    """Seven locked runs with known deviations (see the expectations in the tests)."""
    a, b, c, d, e, f, g = (_cell(i) for i in range(1, 8))
    records = {
        a: make_record(a, 1, "C", passed=True, generations=2),
        b: make_record(b, 1, "C", passed=False, generations=2),
        c: make_record(c, 1, "C", passed=False, generations=1, outcome="MODEL_REFUSAL",
                       reason="physics_lock: the scene with its physics put back is invalid"),
        d: make_record(d, 1, "C", passed=True, generations=3),
        e: make_record(e, 1, "C", passed=False, generations=0, outcome="MODEL_REFUSAL", reason="planner reply invalid"),
        f: make_record(f, 1, "C", passed=False, generations=1),
        g: make_record(g, 1, "C", passed=True),
    }
    rows = {
        records[a]["run_id"]: [lock_row(a, 1, [deviation("/stabiliser/bound_nm"),
                                               deviation("/part_collisions/table/top/detection"),
                                               deviation("/materials/new", "kept_new_material")],
                                        run_id=records[a]["run_id"])],
        records[b]["run_id"]: [lock_row(b, 1, [deviation("/buoyancy/density")], run_id=records[b]["run_id"])],
        records[c]["run_id"]: [lock_row(c, 1, [deviation("/material_pairs/a+b/restitution")], refused=True,
                                        run_id=records[c]["run_id"])],
        records[d]["run_id"]: [lock_row(d, 1, [], run_id=records[d]["run_id"]),
                               lock_row(d, 2, [deviation("/materials/new", "kept_new_material")],
                                        run_id=records[d]["run_id"])],
        records[f]["run_id"]: [lock_row(f, 1, [deviation("/stepping/solver"), deviation("/stabiliser/bound_nm")],
                                        run_id=records[f]["run_id"])],
    }
    return records, rows


def test_deviation_counts_families_after_revert_and_refusals():
    records, rows = _runs()
    got = deviation_summary(records, rows, "stage31")
    assert got["runs_with_evolution_log"] == 5 and got["steps"] == 6
    assert got["steps_with_deviation"] == 4 and got["runs_with_deviation"] == 4
    per_family = {f: n for f, n in got["steps_per_family"].items() if n}
    assert per_family == {"part_collisions": 1, "stabiliser": 2, "buoyancy": 1, "material_pairs": 1, "stepping": 1}
    assert {f: n for f, n in got["runs_per_family"].items() if n} == per_family  # one step per run here
    assert sum(per_family.values()) == 6 > got["steps_with_deviation"]  # a step in two families counts in both
    assert got["after_revert"] == {"passed": 1, "executed_not_passed": 1, "not_executed": 1, "refused": 1}
    assert sum(got["after_revert"].values()) == got["steps_with_deviation"]
    assert got["logged_only_steps"] == {"kept_new_material": 2, "kept_new_part_entry": 0,
                                        "parent_entry_for_missing_part": 0}
    assert got["refused_steps"] == 1
    assert got["model_refusal"] == {"runs": 2, "physics_lock": 1, "ordinary": 1,
                                    "refused_step_runs_end_as_physics_lock_refusal": True}
    assert [r["key"] for r in got["runs"]] == ["c01/C/11"] * 4
    assert got["runs"][0]["steps"] == [{"round": 1, "families": ["part_collisions", "stabiliser"], "after_revert": "passed"}]


def test_logged_only_actions_are_counted_both_as_steps_and_as_actions():
    cell = _cell(1)
    record = make_record(cell, 1, "C", passed=True, generations=3)
    rows = [
        lock_row(cell, 1, [deviation("/part_collisions/b/foot_l/detection", "kept_new_part_entry"),
                           deviation("/part_materials/b/foot_l/material_id", "kept_new_part_entry")],
                 run_id=record["run_id"]),
        lock_row(cell, 2, [deviation("/materials/new", "kept_new_material")], run_id=record["run_id"]),
    ]
    got = deviation_summary({cell: record}, {record["run_id"]: rows}, "stage31")
    assert got["steps_with_deviation"] == 0  # nothing was put back
    assert got["logged_only_steps"] == {"kept_new_material": 1, "kept_new_part_entry": 1,
                                        "parent_entry_for_missing_part": 0}  # steps
    assert got["logged_only_actions"] == {"kept_new_material": 1, "kept_new_part_entry": 2,
                                          "parent_entry_for_missing_part": 0}  # actions: one step logged two


def test_a_run_with_two_steps_in_one_family_counts_one_run_but_two_steps():
    cell = _cell(1)
    record = make_record(cell, 1, "C", passed=True, generations=3)
    rows = [lock_row(cell, 1, [deviation("/stabiliser/x")], run_id=record["run_id"]),
            lock_row(cell, 2, [deviation("/stabiliser/y"), deviation("/buoyancy/z")], run_id=record["run_id"])]
    got = deviation_summary({cell: record}, {record["run_id"]: rows}, "stage31")
    assert got["steps_per_family"]["stabiliser"] == 2 and got["runs_per_family"]["stabiliser"] == 1
    assert got["steps_per_family"]["buoyancy"] == 1 and got["steps_with_deviation"] == 2
    assert got["after_revert"] == {"passed": 1, "executed_not_passed": 1, "not_executed": 0, "refused": 0}


def test_the_refusal_consistency_flag_turns_false_when_a_refused_run_has_no_physics_lock_reason():
    records, rows = _runs()
    c = _cell(3)
    records[c]["reason"] = "something else"
    assert not deviation_summary(records, rows, "stage31")["model_refusal"]["refused_step_runs_end_as_physics_lock_refusal"]


def test_no_evolution_log_at_all_gives_zero_counts():
    cell = _cell(1)
    got = deviation_summary({cell: make_record(cell, 1, "C", passed=True)}, {}, "stage31")
    assert got["steps"] == got["steps_with_deviation"] == got["runs_with_evolution_log"] == 0
    assert got["after_revert"] == dict.fromkeys(("passed", "executed_not_passed", "not_executed", "refused"), 0)
    assert got["model_refusal"]["refused_step_runs_end_as_physics_lock_refusal"] is True


# ---------- pairing and McNemar ----------


def _arms(original, locked):
    """cell -> record; original/locked are lists of pass flags for cells t1.."""
    o = {_cell(i): make_record(_cell(i), 1, "C", passed=p) for i, p in enumerate(original, 1) if p is not None}
    l = {_cell(i): make_record(_cell(i), 1, "C", passed=p) for i, p in enumerate(locked, 1) if p is not None}
    return o, l


def test_pair_classes():
    assert [pair_class(o, l) for o, l in ((1, 1), (1, 0), (0, 1), (0, 0))] == [
        "both", "only_original", "only_locked", "neither"]


def test_the_paired_table_counts_the_four_classes_and_the_exact_mcnemar():
    o, l = _arms([1, 1, 1, 1, 0, 0, 0, 1], [1, 0, 0, 0, 1, 0, 0, 1])
    got = paired_table(o, l, "stage31")
    assert got["counts"] == {"both": 2, "only_original": 3, "only_locked": 1, "neither": 2}
    assert (got["b"], got["c"], got["n_paired"]) == (3, 1, 8)
    assert got["mcnemar_p"] == round(exact_mcnemar(3, 1), 6) == 0.625  # 2 * (1 + 4) / 16
    assert got["by_capability"]["1"] == {"both": 2, "only_original": 3, "only_locked": 1, "neither": 2, "n": 8, "b": 3, "c": 1}
    assert [c["class"] for c in got["cells"]][:3] == ["both", "only_original", "only_original"]
    assert got["unpaired"] == {"original_only": [], "locked_only": []}


def test_a_cell_in_only_one_arm_is_listed_and_left_out_of_the_table():
    o, l = _arms([1, 1, 0, None], [1, 0, None, 1])
    got = paired_table(o, l, "stage31")
    assert got["n_paired"] == 2 and got["counts"] == {"both": 1, "only_original": 1, "only_locked": 0, "neither": 0}
    assert got["unpaired"] == {"original_only": ["c01/C/11"], "locked_only": ["c01/C/11"]}
    assert sum(got["counts"].values()) == len(got["cells"]) == 2


def test_mcnemar_edge_cases():
    o, l = _arms([1, 0, 1, 0], [1, 0, 1, 0])  # b + c = 0
    got = paired_table(o, l, "stage31")
    assert (got["b"], got["c"], got["mcnemar_p"]) == (0, 0, 1.0)
    o, l = _arms([1] * 5, [0] * 5)  # all discordant one way
    got = paired_table(o, l, "stage31")
    assert (got["b"], got["c"], got["mcnemar_p"]) == (5, 0, 0.0625)
    o, l = _arms([1, 0], [0, 1])  # b == c: p is 1
    assert paired_table(o, l, "stage31")["mcnemar_p"] == 1.0
    o, l = _arms([1] * 12 + [0] * 3, [0] * 12 + [1] * 3)
    assert paired_table(o, l, "stage31")["mcnemar_p"] == round(exact_mcnemar(12, 3), 6)
    assert math.isclose(exact_mcnemar(12, 3), 2 * sum(math.comb(15, i) for i in range(4)) / 2**15)


def test_paired_by_task_and_seed_not_by_run_id():
    # the rerun's run ids can be the original's (the id is a function of the cell) or not: the cell decides
    cell = ("t1", 11)
    original = {cell: make_record(cell, 1, "C", passed=True)}
    locked = {cell: {**make_record(cell, 1, "C", passed=False), "run_id": "s31-other"}}
    assert paired_table(original, locked, "stage31")["counts"]["only_original"] == 1


# ---------- a whole segment: the definitions are v1's ----------


def _grid_records(passes, *, generations=None, usd=None, matrix="official"):
    """Records for 2 capabilities x C/O1 x seeds 11/22/33 (12 cells), passed as listed."""
    cells = [(cap, kind, seed) for cap in GROUPS for kind in KINDS for seed in SEEDS]
    out = {}
    for i, (cap, kind, seed) in enumerate(cells):
        cell = (f"t{cap}-{kind}", seed)
        gens = (generations or {}).get(i, 1)
        out[cell] = make_record(cell, cap, kind, passed=passes[i], generations=gens, matrix=matrix,
                                usd=(usd or {}).get(i, "0.010000"))
    return out


def _calls(records, usd):
    return {r["run_id"]: {"calls": 2, "input_tokens": 200, "output_tokens": 40, "usd": usd} for r in records.values()}


def _models(records):
    return {r["run_id"]: {"calls": 2, "calls_by_served_model": {"model-a": 2}, "calls_without_served_model": 0,
                          "served_models": ["model-a"], "model_ids": ["alias"]} for r in records.values()}


def test_a_segment_reports_v1s_figures_for_both_arms_with_the_reruns_cost_from_calls():
    original = _grid_records([1, 1, 0, 1, 1, 1, 0, 0, 0, 1, 0, 1], generations={1: 3, 3: 2})
    locked = _grid_records([1, 0, 0, 1, 1, 0, 1, 0, 0, 1, 1, 1], generations={0: 2, 4: 3, 6: 2}, usd=dict.fromkeys(range(12), "9.000000"))
    got = segment_summary(original, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS,
                          calls_cost=_calls(locked, "0.250000"), models=_models(locked), lock_rows={})
    # the original arm is exactly review_v1.set_summary on the original records
    v1 = set_summary(list(original.values()), "stage31", GROUPS, KINDS, ())
    cmp_ = got["comparison"]
    for field in ("n", "pass", "pass_at_1", "after_evolution", "fail", "rate", "ci", "mean_hazard_executions"):
        assert cmp_["original"]["total"][field] == v1[field], field
    assert cmp_["original"]["total"]["mean_usd_per_run"] == v1["usd"]["mean_per_run"] == 0.01
    assert cmp_["original"]["by_capability"]["1"]["pass_at_1"] == v1["by_capability"]["1"]["pass_at_1"]
    # the rerun: same definitions (pass, pass@1, after evolution, mean hazard executions, cost as recorded)
    assert cmp_["locked"]["total"]["pass"] == 7 and cmp_["locked"]["total"]["n"] == 12
    assert cmp_["locked"]["total"]["pass_at_1"] == 4 and cmp_["locked"]["total"]["after_evolution"] == 3
    assert cmp_["locked"]["total"]["mean_hazard_executions"] == round((12 + 1 + 2 + 1) / 12, 6)
    # cost, O4: both arms as recorded (the records' cost.usd); the rerun's calls.jsonl sum is a separate column
    assert cmp_["locked"]["total"]["mean_usd_per_run"] == 9.0 and cmp_["locked"]["total"]["usd_total"] == 108.0
    assert cmp_["locked"]["by_capability"]["1"]["mean_usd_per_run"] == 9.0
    assert cmp_["locked_calls_jsonl"]["total"] == {"mean_usd_per_run": 0.25, "usd_total": 3.0}
    assert cmp_["locked_calls_jsonl"]["by_capability"]["2"] == {"mean_usd_per_run": 0.25}
    assert not any("ratio" in k or "saving" in k or "difference" in k for k in cmp_)  # no derived comparison of the measures
    assert got["cost"]["usd_calls_sum"] == 3.0 and got["cost"]["usd_as_recorded"] == 108.0
    assert got["cost"]["usd_as_recorded_mean_per_run"] == 9.0
    assert got["cost"]["calls"] == 24 and got["cost"]["input_tokens"] == 2400
    assert cmp_["locked_hazard_executions_histogram"] == {"1": 9, "2": 2, "3": 1}


def test_the_primary_outcome_is_the_reruns_pass_count_by_capability_with_wilson_intervals():
    locked = _grid_records([1, 1, 1, 0, 0, 0, 1, 0, 1, 1, 1, 1])
    original = _grid_records([0] * 12)
    got = segment_summary(original, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS,
                          calls_cost=_calls(locked, "0.1"), models=_models(locked), lock_rows={})["primary"]
    assert (got["pass"], got["n"]) == (8, 12)
    assert got["ci"] == [round(x, 6) for x in wilson_interval(8, 12)]
    assert (got["by_capability"]["1"]["pass"], got["by_capability"]["1"]["n"]) == (3, 6)
    assert (got["by_capability"]["2"]["pass"], got["by_capability"]["2"]["n"]) == (5, 6)
    assert got["by_capability"]["1"]["ci"] == [round(x, 6) for x in wilson_interval(3, 6)]
    assert got["by_task_set"] == {"C": {"pass": 5, "n": 6}, "O1": {"pass": 3, "n": 6}}
    assert got["by_seed"]["11"] == {"pass": 3, "n": 4}


def test_a_segment_without_a_cost_for_a_run_or_a_model_raises():
    locked = _grid_records([1] * 12)
    with pytest.raises(Wp7Error, match="calls_cost.json has no run"):
        segment_summary(locked, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS, calls_cost={},
                        models=_models(locked), lock_rows={})
    with pytest.raises(Wp7Error, match="models.json has no .complete. entry for run"):
        segment_summary(locked, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS,
                        calls_cost=_calls(locked, "0.1"), models={}, lock_rows={})


def test_the_served_model_is_counted_per_call_and_the_per_run_summary_follows_from_it():
    locked = _grid_records([1] * 12)
    models = _models(locked)
    first, second, third = list(models)[:3]
    models[first] = {"calls": 3, "calls_by_served_model": {"model-a": 2, "model-b": 1}, "calls_without_served_model": 0,
                     "served_models": ["model-a", "model-b"], "model_ids": ["alias", "alias-2"]}
    models[second] = {"calls": 2, "calls_by_served_model": {"model-a": 1}, "calls_without_served_model": 1,
                      "served_models": ["model-a"], "model_ids": ["alias"]}
    models[third] = {"calls": 2, "calls_by_served_model": {}, "calls_without_served_model": 2,
                     "served_models": [], "model_ids": []}
    calls = _calls(locked, "0.1")
    calls[first]["calls"] = 3
    got = segment_summary(locked, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS, calls_cost=calls,
                          models=models, lock_rows={})["models"]
    assert got["calls"] == 3 + 2 + 2 + 9 * 2
    assert got["calls_by_served_model"] == {"model-a": 2 + 1 + 18, "model-b": 1}
    assert got["calls_without_served_model"] == 3
    assert got["served_models"] == ["model-a", "model-b"] and got["model_ids"] == ["alias", "alias-2"]
    # the runs with an empty call are named, with the segment's own run keys
    by_id = {r["run_id"]: r for r in locked.values()}
    assert got["runs_with_empty_served_model"] == sorted(
        ({"key": run_key(by_id[i], "stage31"), "run_id": i, "calls_without_served_model": n}
         for i, n in ((second, 1), (third, 2))), key=lambda e: e["key"])
    # the per-run summary is derived from the per-call data: a run with an empty call is shown as such
    assert got["runs_by_served_models"] == {
        "(none) + 2 call(s) with an empty served_model": 1,
        "model-a": 9,
        "model-a + 1 call(s) with an empty served_model": 1,
        "model-a|model-b": 1,
    }
    per_run = {v["label"]: v for v in got["per_run"].values()}
    assert per_run["model-a + 1 call(s) with an empty served_model"]["calls_by_served_model"] == {"model-a": 1}
    assert len(got["per_run"]) == 12 and "original" in got


def test_counts_that_do_not_add_up_or_disagree_with_the_cost_file_raise():
    locked = _grid_records([1] * 12)
    models = _models(locked)
    models[next(iter(models))]["calls"] = 5  # 2 served + 0 empty != 5
    with pytest.raises(Wp7Error, match="do not add up"):
        segment_summary(locked, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS,
                        calls_cost=_calls(locked, "0.1"), models=models, lock_rows={})
    models = _models(locked)
    calls = _calls(locked, "0.1")
    calls[next(iter(calls))]["calls"] = 3
    with pytest.raises(Wp7Error, match="in models.json"):
        segment_summary(locked, locked, matrix="stage31", groups=GROUPS, task_sets=KINDS, calls_cost=calls,
                        models=models, lock_rows={})


# ---------- loading the exported files ----------


def test_the_last_attempt_of_a_cell_is_its_record_and_the_ledger_digest_is_rechecked(tmp_path):
    from analysis.export_wp7_locked import SegmentSpec, collect_segment

    spec = SegmentSpec(name="stage31", ledger_matrix="official", runtime_lock_sha256="a" * 64,
                       run_info_head="b" * 40, later_head="c" * 40, later_branch="b", order_sha256="d" * 64, task_set_sha256="e" * 64,
                       model_lock_sha256="f" * 64, capabilities=(1,), task_kinds=("C",), seeds=(11,), cells=1)
    cell = ("t1", 11)
    first, second = make_record(cell, 1, "C", passed=False, attempt=1), make_record(cell, 1, "C", passed=True, attempt=2)
    source = tmp_path / "cold"
    build_source(source, spec, [(first, None, 1), (second, None, 2)])
    collected = collect_segment(source, spec, {cell: (1, "C")})
    directory = tmp_path / "out"
    for rel, (data, _) in collected.files.items():
        (directory / rel).parent.mkdir(parents=True, exist_ok=True)
        (directory / rel).write_bytes(data)
    loaded = load_locked(directory)
    assert loaded["official"][cell]["run_id"] == second["run_id"] and _passed(loaded["official"][cell])
    assert loaded["retries"] == {"t1/11": [first["run_id"], second["run_id"]]}
    assert loaded["rows"] == {} and set(loaded["calls_cost"]) == {first["run_id"], second["run_id"]}
    path = directory / f"records/{second['run_id']}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["wall_s"] = 5.0
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(Wp7Error, match="does not match its ledger attempt"):
        load_locked(directory)


# ---------- end to end on synthetic data: export, make_all, the section ----------


def _tmp_root(path: Path) -> Path:
    """A copy of the repository's inputs without the committed export of the real rerun (its files and manifest
    entries), so the synthetic rerun of a test stands alone."""
    shutil.copytree(REPO / "data", path / "data", ignore=shutil.ignore_patterns("derived", "wp7_locked"))
    manifest = path / "data/MANIFEST.json"
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    doc["files"] = {k: v for k, v in doc["files"].items() if not k.startswith("data/v4/wp7_locked/")}
    manifest.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (path / "study/out").mkdir(parents=True)
    shutil.copy(REPO / "study/out/items.csv", path / "study/out/items.csv")
    text = (REPO / MAIN_TEX).read_text(encoding="utf-8")
    (path / MAIN_TEX).parent.mkdir()
    (path / MAIN_TEX).write_text(replace_blocks(text, dict.fromkeys(read_blocks(text), "% stale\n")), encoding="utf-8")
    return path


def _synthetic_rerun(root: Path, name: str):
    """Made-up locked records for v1's cells of ``name``, and the expectations they were built to give."""
    spec = SPECS[name]
    cells = sorted(v1_cells(root, spec).items())
    original = {r["run_id"]: r for r in map(lambda p: json.loads(p.read_text(encoding="utf-8")),
                                            (root / "data" / name / "records").glob("*.json"))}
    by_cell = {(r["task_id"], r["seed"]): r for r in original.values()}
    runs, expect = [], Counter()
    for i, ((task, seed), (cap, kind)) in enumerate(cells):
        cell = (task, seed)
        passed = i % 3 != 0
        gens = 3 if i % 7 == 0 and passed else 1
        record_kwargs = {}
        rows = None
        if i % 11 == 5:  # a physics_lock refusal after the first execution
            passed, gens = False, 1
            record_kwargs = {"outcome": "MODEL_REFUSAL", "reason": "physics_lock: invalid"}
        elif i % 13 == 6:  # an ordinary refusal before any execution
            passed, gens = False, 0
            record_kwargs = {"outcome": "MODEL_REFUSAL", "reason": "planner reply was invalid twice"}
        record = make_record(cell, cap, kind, passed=passed, generations=gens, usd="5.000000", matrix=spec.ledger_matrix,
                             **record_kwargs)
        if gens == 3:
            rows = [lock_row(cell, 1, [], run_id=record["run_id"]),  # the last step is the one reverted, then it passed
                    lock_row(cell, 2, [deviation("/stabiliser/bound_nm"), deviation("/part_collisions/a/b/detection")],
                             run_id=record["run_id"])]
            expect["deviating_steps"] += 1
            expect["stabiliser"] += 1
            expect["part_collisions"] += 1
            expect["after_passed"] += 1
        elif record_kwargs.get("reason", "").startswith("physics_lock"):
            rows = [lock_row(cell, 1, [deviation("/buoyancy/density")], refused=True, run_id=record["run_id"])]
            expect["deviating_steps"] += 1
            expect["buoyancy"] += 1
            expect["after_refused"] += 1
            expect["mr_physics_lock"] += 1
        elif record_kwargs:
            expect["mr_ordinary"] += 1
        runs.append((record, rows))
        expect["pass"] += passed
        expect["n"] += 1
        o_pass = _passed(by_cell[cell])
        expect["b"] += o_pass and not passed
        expect["c"] += passed and not o_pass
        expect["both"] += o_pass and passed
    return runs, expect


def _without_wp7(doc):
    """Everything but the WP7 section and table U (A30), which reads the WP7 import cell by cell (and exists only with
    it); U's comparison with a synthetic WP7 import differs by construction."""
    return {k: v for k, v in doc.items() if k not in ("wp7_locked", "wp6")}


def test_the_section_appears_only_after_the_final_export_and_changes_nothing_else(tmp_path):
    root = _tmp_root(tmp_path / "root")
    assert wp7_locked_summary(root / "data") is None
    assert "wp7_locked" not in review_summary(root)
    source = tmp_path / "cold"
    expectations = {}
    for name in ("stage31", "site"):
        runs, expectations[name] = _synthetic_rerun(root, name)
        build_source(source, SPECS[name], runs, served=("model-a",), usd_calls=("0.001500", "0.002500"))
    # a partial export (one segment) leaves the section off
    assert export_main(["--source", str(source), "--root", str(root), "--segment", "stage31"]) == 0
    assert wp7_locked_summary(root / "data") is None and "wp7_locked" not in review_summary(root)
    # the final export
    assert export_main(["--source", str(source), "--root", str(root), "--segment", "both"]) == 0
    assert make_all(["--root", str(root)]) == 0
    derived = root / "data/derived"
    after = {p.relative_to(root).as_posix(): p.read_bytes() for p in list(derived.rglob("*")) + [root / MAIN_TEX] if p.is_file()}
    committed = {p.relative_to(REPO).as_posix(): p.read_bytes() for p in list((REPO / "data/derived").rglob("*")) if p.is_file()}
    doc = json.loads(after["data/derived/review_v1.json"])
    assert doc["wp7_locked"]["status"] == "final"
    # additive only: every other key and value is what the committed file says
    assert _without_wp7(doc) == _without_wp7(json.loads(committed["data/derived/review_v1.json"]))
    for rel, data in committed.items():
        if rel not in ("data/derived/review_v1.json", "data/derived/review_v1_tables.md", "data/derived/macros.tsv"):
            assert after[rel] == data, rel
    old_tables = committed["data/derived/review_v1_tables.md"].decode()
    tables = after["data/derived/review_v1_tables.md"].decode()
    assert tables.count("## O. WP7") == old_tables.count("## O. WP7") == 1
    section = lambda text: text[text.index("\n## O. WP7"):text.index("Constants (not data):")]  # noqa: E731
    assert tables.replace(section(tables), "") == old_tables.replace(section(old_tables), "")  # the rest is unchanged
    macro_lines = lambda raw: [ln for ln in raw.decode().splitlines() if "WpSevenLocked" not in ln]  # noqa: E731
    assert macro_lines(after[MAIN_TEX]) == macro_lines((REPO / MAIN_TEX).read_bytes())  # no other macro changed
    tsv = "data/derived/macros.tsv"  # A6b: the macros' values and meanings, one row per macro
    assert macro_lines(after[tsv]) == macro_lines(committed[tsv])  # no other row changed
    assert make_all(["--root", str(root)]) == 0  # idempotent
    assert {p.relative_to(root).as_posix(): p.read_bytes() for p in list(derived.rglob("*")) + [root / MAIN_TEX] if p.is_file()} == after

    wp7 = json.loads(after["data/derived/review_v1.json"])["wp7_locked"]
    for name, expect in expectations.items():
        seg = wp7["segments"][name]
        assert seg["primary"]["pass"] == expect["pass"] and seg["primary"]["n"] == expect["n"] == SPECS[name].cells
        pair = seg["paired"]
        assert (pair["b"], pair["c"], pair["counts"]["both"]) == (expect["b"], expect["c"], expect["both"])
        assert pair["n_paired"] == SPECS[name].cells and pair["mcnemar_p"] == round(exact_mcnemar(expect["b"], expect["c"]), 6)
        dev = seg["deviations"]
        assert dev["steps_with_deviation"] == expect["deviating_steps"]
        assert dev["steps_per_family"]["stabiliser"] == expect["stabiliser"]
        assert dev["steps_per_family"]["part_collisions"] == expect["part_collisions"]
        assert dev["steps_per_family"]["buoyancy"] == expect["buoyancy"]
        assert dev["after_revert"]["passed"] == expect["after_passed"] and dev["after_revert"]["refused"] == expect["after_refused"]
        assert dev["model_refusal"]["physics_lock"] == expect["mr_physics_lock"]
        assert dev["model_refusal"]["ordinary"] == expect["mr_ordinary"]
        assert seg["cost"]["usd_calls_sum"] == round(0.004 * SPECS[name].cells, 6)
        assert seg["cost"]["usd_as_recorded"] == 5.0 * SPECS[name].cells
        assert seg["comparison"]["locked"]["total"]["mean_usd_per_run"] == 5.0  # as recorded, like v1's column
        assert seg["comparison"]["locked_calls_jsonl"]["total"]["mean_usd_per_run"] == 0.004
        assert seg["models"]["served_models"] == ["model-a"]
    assert [sorted(wp7["segments"][n]["primary"]["by_capability"]) for n in ("stage31", "site")] == [
        sorted(str(c) for c in CAPABILITY_NAMES), sorted(str(c) for c in SITE_TASKS)]  # the file is key-sorted
    assert tuple(wp7["segments"]["site"]["primary"]["by_task_set"]) == PHRASINGS
    assert tuple(wp7["segments"]["stage31"]["primary"]["by_task_set"]) == TASK_SETS
    assert wp7["limitations"] == list(LIMITATIONS)
    md = "\n".join(wp7_tables_md(wp7))
    # O4: both arms as recorded in the like-for-like columns, the calls.jsonl spend in a column of its own
    header = next(ln for ln in md.splitlines() if ln.startswith("|  | Pass (v1, original run)"))
    assert header.count("US$/run as recorded") == 2 and header.endswith("| US$/run, rerun, calls.jsonl (complete) |")
    for name in ("stage31", "site"):
        row = next(ln for ln in md.splitlines() if ln.startswith("| All | ") and f"| {expectations[name]['pass']}/" in ln
                   and "| 5.0000 |" in ln)
        assert row.rstrip().endswith("| 5.0000 | 0.0040 |")  # rerun as recorded, then the rerun's calls.jsonl mean
    assert "like-for-like comparison" in md and "no difference or ratio is computed" in md
    assert "saving" not in md.lower() and "reduction" not in md.lower()
    # the cells ran on the branch of EXECUTION-NOTE-C-2.md; run_info's branch only as what it recorded
    site_part = md[md.index("### Construction site"):]
    assert "head 96462b1618208e657b75a4ab3eb7ac1855d6a91e (branch isarc27/v4-wp7-site-run, as EXECUTION-NOTE-C-2.md names it" in site_part
    assert "Recorded in run_info.json (superseded by C-2): head 9e8e340e459a730421a5b2dba45beba78e7043b0, branch run-info-branch-site" in site_part
    assert "(branch run-info-branch" not in md
    assert wp7["guard"] is None and "Guard difference" not in md  # this synthetic store has no EXECUTION-NOTE-C-4.md
    assert wp7["segments"]["site"]["models"]["served_models"] == ["model-a"]
    for name in ("stage31", "site"):  # per call: two calls per run, all served by model-a, none empty
        models = wp7["segments"][name]["models"]
        assert models["calls"] == 2 * SPECS[name].cells == wp7["segments"][name]["cost"]["calls"]
        assert models["calls_by_served_model"] == {"model-a": models["calls"]}
        assert models["calls_without_served_model"] == 0 and models["runs_with_empty_served_model"] == []
        assert models["runs_by_served_models"] == {"model-a": SPECS[name].cells}
    assert wp7["model_version"]["source"] == "Lane E DESIGN §4.3, PM R155" and wp7["model_version"]["segments"] == 1
    assert "Model version (Lane E DESIGN §4.3, PM R155):" in md
    assert "a new segment begins only when the PM declares one after an update announcement; segments are not merged" in md
    assert "No update was announced during the locked rerun, so the rerun is one segment" in md
    assert "Served model per call (calls.jsonl, segment site): 54 calls; calls per served_model: model-a 54; with an empty or missing served_model: 0." in md
    # the pairing lists no cell as unpaired and the section's tables render
    for needle in ("## O. WP7", "O1. Primary outcome", "O2. Paired by cell", "O3. Deviations", "O4. The figures of v1's tables",
                   "v1, original run", "locked-physics rerun", "Exact McNemar", "Limitations"):
        assert needle in md, needle
    assert md.count("### ") == 2


def test_the_section_refuses_arms_that_do_not_hold_the_same_cells(tmp_path):
    root = _tmp_root(tmp_path / "root")
    source = tmp_path / "cold"
    for name in ("stage31", "site"):
        runs, _ = _synthetic_rerun(root, name)
        build_source(source, SPECS[name], runs)
    assert export_main(["--source", str(source), "--root", str(root)]) == 0
    # drop one original record: the arms differ
    readout = root / "data/site/readout.json"
    doc = json.loads(readout.read_text(encoding="utf-8"))
    doc["cells"].pop()
    readout.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(Wp7Error, match="do not hold the same cells"):
        wp7_locked_summary(root / "data")


def test_the_guard_line_is_only_written_for_the_note_it_quotes(tmp_path):
    root = _tmp_root(tmp_path / "root")
    source = tmp_path / "cold"
    for name in ("stage31", "site"):
        runs, _ = _synthetic_rerun(root, name)
        build_source(source, SPECS[name], runs)
    (source / "EXECUTION-NOTE-C-4.md").write_text("another note\n", encoding="utf-8")
    assert export_main(["--source", str(source), "--root", str(root)]) == 0
    with pytest.raises(Wp7Error, match="not the note the guard line quotes"):
        wp7_locked_summary(root / "data")


def test_the_registration_and_the_record_digests_are_checked_when_the_section_is_built(tmp_path):
    root = _tmp_root(tmp_path / "root")
    source = tmp_path / "cold"
    for name in ("stage31", "site"):
        runs, _ = _synthetic_rerun(root, name)
        build_source(source, SPECS[name], runs)
    assert export_main(["--source", str(source), "--root", str(root)]) == 0
    provenance = root / "data/v4/wp7_locked/provenance.json"
    doc = json.loads(provenance.read_text(encoding="utf-8"))
    doc["registration"]["sha256"] = "0" * 64
    provenance.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(Wp7Error, match="another registration"):
        wp7_locked_summary(root / "data")


# ---------- the committed export of the real rerun: Lane C's check values (v4-1 DONE report) ----------

COMMITTED = REPO / "data/v4/wp7_locked"
LANE_C = {
    # segment: (cells, ledger sha256 prefix, passed, failures by outcome code, calls.jsonl usd, calls)
    "stage31": (81, "8c2d1392", 53,
                {"BUDGET_EXHAUSTED": 15, "SAFETY_VIOLATION_water_entry": 5, "MODEL_REFUSAL": 4,
                 "UNSUPPORTED_CAPABILITY": 2, "SAFETY_VIOLATION_predicted_impact": 2}, "1.848930", 402),
    "site": (27, "035bcc9a", 20, {"BUDGET_EXHAUSTED": 6, "MODEL_REFUSAL": 1}, "0.661555", 133),
}


@pytest.mark.parametrize("segment", sorted(LANE_C))
def test_the_committed_export_matches_lane_cs_check_values(segment):
    import hashlib

    cells, ledger_prefix, passed, failures, usd, calls = LANE_C[segment]
    directory = COMMITTED / segment
    assert hashlib.sha256((directory / "ledger.jsonl").read_bytes()).hexdigest().startswith(ledger_prefix)
    loaded = load_locked(directory)
    official = loaded["official"]
    assert len(official) == len(list((directory / "records").glob("*.json"))) == cells  # every cell has a record
    assert loaded["retries"] == {}
    assert sum(_passed(r) for r in official.values()) == passed
    assert dict(Counter(r["outcome_code"] for r in official.values() if not _passed(r))) == failures
    assert sum(Decimal(c["usd"]) for c in loaded["calls_cost"].values()) == Decimal(usd)
    assert sum(c["calls"] for c in loaded["calls_cost"].values()) == calls


def test_the_committed_provenance_and_derived_section_agree():
    provenance = json.loads((COMMITTED / "provenance.json").read_text(encoding="utf-8"))
    assert provenance["final"] is True
    assert provenance["execution_notes"]["EXECUTION-NOTE-C-3.md"].startswith("fbe74690")
    assert len(provenance["execution_notes"]["EXECUTION-NOTE-C-3.md"]) == 64
    assert provenance["execution_notes"]["EXECUTION-NOTE-C-4.md"].startswith("4dc2c890")  # spend and runtime lock
    heads = {s: provenance["segments"][s]["code_head_cells_ran_on"][:8] for s in SPECS}
    assert heads == {"stage31": "d08475c6", "site": "96462b16"}  # rc3 for Stage 3.1; the site run's branch
    assert sorted(provenance["markers"]) == ["ERROR.2026-11-06T17-24", "ERROR.2026-11-07T03-40"]
    assert all(not provenance["segments"][s]["partial"] for s in SPECS)
    manifest = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    entry = manifest["data/v4/wp7_locked/stage31/run_info.json"]
    assert entry["execution_note_sha256"]["EXECUTION-NOTE-C-3.md"] == provenance["execution_notes"]["EXECUTION-NOTE-C-3.md"]
    assert entry["code_head_cells_ran_on"][:8] == "d08475c6" and entry["code_head_run_info"][:8] == "b312e27d"
    section = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))["wp7_locked"]
    for segment, (cells, _, passed, _, usd, calls) in LANE_C.items():
        seg = section["segments"][segment]
        assert (seg["primary"]["pass"], seg["primary"]["n"], seg["paired"]["n_paired"]) == (passed, cells, cells)
        assert seg["cost"]["calls"] == calls and seg["cost"]["usd_calls_sum"] == float(usd)
        assert seg["deviations"]["model_refusal"]["physics_lock"] == 0 and seg["deviations"]["refused_steps"] == 0
    assert section["cost"] == {"calls": 535, "usd_calls_sum_all_attempts": 2.510485}
    # per-call served_model counts from calls.jsonl, as computed from the data (Lane E's figures agree)
    models = {n: section["segments"][n]["models"] for n in ("stage31", "site")}
    assert (models["stage31"]["calls"], models["site"]["calls"]) == (402, 133)
    assert models["stage31"]["calls_by_served_model"] == {"claude-haiku-5-5": 401}
    assert models["site"]["calls_by_served_model"] == {"claude-haiku-5-5": 133}
    assert (models["stage31"]["calls_without_served_model"], models["site"]["calls_without_served_model"]) == (1, 0)
    assert models["stage31"]["runs_with_empty_served_model"] == [
        {"key": "c02/O2/22", "run_id": "s31-0933bfd951d381a34a9d", "calls_without_served_model": 1}]
    assert models["site"]["runs_with_empty_served_model"] == []
    assert models["stage31"]["runs_by_served_models"] == {
        "claude-haiku-5-5": 80, "claude-haiku-5-5 + 1 call(s) with an empty served_model": 1}
    assert sum(m["calls"] for m in models.values()) == 535
    assert sum(m["calls_by_served_model"].get("claude-haiku-5-5", 0) for m in models.values()) == 534
    assert section["model_version"]["source"] == "Lane E DESIGN §4.3, PM R155"
    assert section["limitations"] == list(LIMITATIONS)  # unchanged: drift between v1 and the rerun cannot be excluded
    assert "cannot be excluded" in section["limitations"][1]
    guard = section["guard"]  # EXECUTION-NOTE-C-4.md: the guard's settled sum is the WP7 spend plus WP17 v4-2's
    assert guard["sha256"] == provenance["execution_notes"]["EXECUTION-NOTE-C-4.md"] and guard["reserves"] == 710
    assert Decimal(guard["wp7_usd"]) + Decimal(guard["wp17_v4_2_usd"]) == Decimal(guard["settled_usd"])
    assert Decimal(guard["wp7_usd"]) == Decimal("2.510485")
    tables = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert "Guard difference (EXECUTION-NOTE-C-4.md, WP7-v1 5.6)" in tables and "3.164437" in tables
    stage31 = tables[tables.index("### Stage 3.1 (81 cells)"):tables.index("### Construction site")]
    site = tables[tables.index("### Construction site"):tables.index("**Limitations**")]
    assert "head d08475c6ca79b2e9ac4058dc999d9a1679647800 (branch isarc27/v4-frozen-rc3, as EXECUTION-NOTE-C-2.md names it" in stage31
    assert "head 96462b1618208e657b75a4ab3eb7ac1855d6a91e (branch isarc27/v4-wp7-site-run, as EXECUTION-NOTE-C-2.md names it" in site
    assert "(branch detached" not in tables  # run_info's stale branch is only what run_info recorded
    assert "Recorded in run_info.json (superseded by C-2): head 9e8e340e" in site
    assert "steps / actions" in tables and "kept_new_part_entry 1 / 2" in stage31
    assert "Model version (Lane E DESIGN §4.3, PM R155)" in tables
    assert ("Served model per call (calls.jsonl, segment stage31): 402 calls; calls per served_model: claude-haiku-5-5 401; "
            "with an empty or missing served_model: 1 (run c02/O2/22, s31-0933bfd951d381a34a9d: 1 call(s)).") in stage31
    assert ("Served model per call (calls.jsonl, segment site): 133 calls; calls per served_model: claude-haiku-5-5 133; "
            "with an empty or missing served_model: 0.") in site
    for part in (stage31, site):  # O4: both arms as recorded, the rerun's calls.jsonl apart; no derived comparison
        assert part.count("US$/run as recorded") == 2 and "US$/run, rerun, calls.jsonl (complete)" in part
        assert "no difference or ratio is computed" in part
    sections = section["segments"]
    for name in ("stage31", "site"):  # the as-recorded cost of the rerun is the records' figure
        cmp_ = sections[name]["comparison"]
        assert cmp_["locked"]["total"]["usd_total"] == sections[name]["cost"]["usd_as_recorded"]
        assert cmp_["locked_calls_jsonl"]["total"]["usd_total"] == sections[name]["cost"]["usd_calls_sum"]
