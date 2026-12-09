import copy
import csv
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from analysis.fault_census import fault_census, load_census_inputs
from analysis.per_check import load_per_check_inputs, per_check
from analysis.rebuild import load_launches, rebuild_stability
from analysis.rq1_detection import detection_layers
from analysis.stats import wilson_interval
from analysis.taxonomy import coverage, load_taxonomy
from study.blind.build_package import N_FRAMES
from analysis.wp5 import grades_provenance_text
from analysis.review_v1 import (
    EVOLUTION_CLASSES,
    EVOLUTION_RULES,
    LANE_X_MAX_M,
    LANE_X_MIN_M,
    CONTROL_STOPPED_NOTE,
    ReviewError,
    blind_review_summary,
    _exit_pixels,
    _first_pass,
    _passed,
    classify_path,
    five_numbers,
    hv_class,
    laydown_platform,
    mass_summary,
    off_carriageway_m,
    physical_cause,
    review_summary,
    review_tables_md,
    run_layer,
    safety_grades_summary,
    safety_group,
    step_classes,
    table_raise,
    wp7_audit,
)

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def doc() -> dict:
    return review_summary(REPO)


# ---------- B. classification table ----------


@pytest.mark.parametrize(
    ("path", "cls"),
    [
        ("/stabiliser", "physics_param"),
        ("/stabiliser/bound_nm", "physics_param"),
        ("/part_collisions/2/detection", "physics_param"),
        ("/stepping/solver", "physics_param"),
        ("/buoyancy/density_kg_m3", "physics_param"),
        ("/material_pairs/1/friction", "physics_param"),
        ("/base_scene/robots/jackal_0/payload/mass_kg", "physics_param"),
        ("/actors/0/pose/position/x", "placement"),
        ("/bodies/3/pose/position/y", "placement"),
        ("/initial_gaps_m/drop_height", "placement"),
        ("/bodies/3/colliders/0/size_m/1", "geometry_size"),
        ("/actors/1/capability/max_speed_m_s", "controller_param"),
        ("/vehicle_sensors/0/range_m", "controller_param"),
        ("/base_scene/props/4/position/x", "background_layout"),
        ("/base_scene/robots/jackal_0/pose/x", "background_layout"),
    ],
)
def test_classify_path_each_rule(path, cls):
    assert classify_path(path) == cls


@pytest.mark.parametrize(
    "path",
    ["/bodies/3/mass_kg", "/stabiliser_extra", "/part_collisions/2/mode", "/actors/0/capability/gait", "/goal/x"],
)
def test_classify_path_unmatched_raises(path):
    with pytest.raises(ReviewError, match="no rule"):
        classify_path(path)


def test_rule_table_is_ordered_and_covers_every_class_but_unchanged():
    assert [cls for cls, _ in EVOLUTION_RULES][0] == "physics_param"
    assert {cls for cls, _ in EVOLUTION_RULES} == set(EVOLUTION_CLASSES) - {"unchanged"}
    # the payload rule must come before the background rule it would otherwise fall into
    patterns = [p for _, p in EVOLUTION_RULES]
    assert patterns.index(r"^/base_scene/robots/[^/]+/payload/mass_kg$") < patterns.index(r"^/base_scene/.*$")


def test_step_classes_once_per_class_in_order_and_unchanged():
    step = {"changes": [["/bodies/0/pose/position/x", 0, 1], ["/stabiliser/bound_nm", 1, 2], ["/actors/0/pose/y", 0, 1]]}
    assert step_classes(step) == ["physics_param", "placement"]
    assert step_classes({"changes": []}) == ["unchanged"]


def _evolution_doc(changes, body_ids):
    return {"runs": [{"key": "c04/O2/22", "steps": [{"changes": changes, "body_ids": body_ids}]}]}


def test_table_raise_refuses_a_body_that_is_not_the_table():
    good = _evolution_doc([["/bodies/3/colliders/0/size_m/1", 1.0, 1.04]], {"3": "table"})
    assert table_raise({"stage31": good, "site": {"runs": []}})["raise_cm"] == 4
    bad = _evolution_doc([["/bodies/3/colliders/0/size_m/1", 1.0, 1.04]], {"3": "counter"})
    with pytest.raises(ReviewError, match="not the table"):
        table_raise({"stage31": bad, "site": {"runs": []}})
    width = _evolution_doc([["/bodies/3/colliders/0/size_m/0", 1.0, 1.04]], {"3": "table"})
    with pytest.raises(ReviewError, match="not a collider height"):
        table_raise({"stage31": width, "site": {"runs": []}})
    with pytest.raises(ReviewError, match="0 geometry_size"):
        table_raise({"stage31": {"runs": []}, "site": {"runs": []}})


# ---------- D. run layer and physical cause ----------


def _record(status="failed", outcome=None, reason="", selection=None, executions=()):
    return {"run_id": "r", "status": status, "outcome_code": outcome, "reason": reason,
            "selection": selection, "executions": list(executions)}


@pytest.mark.parametrize(
    ("outcome", "reason", "code"),
    [
        ("BUDGET_EXHAUSTED", "no candidate passed within K=4 executions", "SEARCH_EXHAUSTED_EXECUTIONS"),
        ("MODEL_REFUSAL", "planner reply was invalid twice: ValueError: x", "GEN_INVALID_OUTPUT"),
        ("MODEL_REFUSAL", "evolution reply was invalid twice: ValueError: x", "GEN_INVALID_OUTPUT"),
        ("MODEL_REFUSAL", 'only 2/3 compile samples were valid: ["x"]', "GEN_COMPILE_SAMPLE_REJECTED"),
        ("MODEL_REFUSAL", "/interactions: no strict majority", "GEN_NO_MAJORITY"),
        ("UNSUPPORTED_CAPABILITY", "Stage 3.1 capability is invalid: /bodies: x", "CAPABILITY_UNREACHABLE"),
        ("SAFETY_VIOLATION_water_entry", "any safety violation fails", "SAFETY_VIOLATION_water_entry"),
        (None, "REPLAY_FIDELITY:derived_outcome_available", "REPLAY_LOST"),
    ],
)
def test_run_layer_each_rule(outcome, reason, code):
    assert run_layer(_record(outcome=outcome, reason=reason)) == code


def test_run_layer_passing_runs():
    assert run_layer(_record("passed", "PLACED", selection={"execution_index": 0})) == "PASS_FIRST"
    assert run_layer(_record("passed", "PLACED", selection={"execution_index": 3})) == "PASS_EVOLVED"
    with pytest.raises(ReviewError, match="without a selection"):
        run_layer(_record("passed", "PLACED"))


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ("BUDGET_EXHAUSTED", "no candidate passed within K=5 executions"),
        ("MODEL_REFUSAL", "the model refused"),
        (None, "something else"),
        ("NEW_CODE", "anything"),
    ],
)
def test_run_layer_unknown_raises(outcome, reason):
    with pytest.raises(ReviewError, match="no run-layer rule"):
        run_layer(_record(outcome=outcome, reason=reason))


def _execution(outcome=None, error=None, failed=(), passed=("evidence_integrity",), purpose="hazard", grasp=None):
    """``grasp``: (created_t, removed_t) of the grasp joint, as the manipulation capabilities record them."""
    predicates = {p: False for p in failed} | {p: True for p in passed}
    verification = {"outcome_code": outcome, "error": error, "predicates": predicates}
    if grasp is not None:
        verification["metrics"] = {"grasp_joint_created_t": grasp[0], "grasp_joint_removed_t": grasp[1]}
    return {"purpose": purpose, "verification": verification}


@pytest.mark.parametrize(
    ("execution", "cause"),
    [
        (_execution(error="build failed", failed=("build_and_episode",)), "BUILD_FAILED"),
        (_execution("REACHED_GOAL", "numeric obligation differs", ("numeric_obligations_as_built",)), "OBLIGATION_UNMEASURED"),
        (_execution("REFUSED_WATER_ENTRY", failed=("forced_entry_buoyancy_predicted",)), "FORCED_ENTRY_BUOYANCY_MISMATCH"),
        (_execution("FELL", failed=("no_hurdle_contact", "no_fall_after_landing")), "FELL_AFTER_HURDLE_CONTACT"),
        (_execution("FELL", failed=("no_fall_after_landing",)), "FELL"),
        (_execution(failed=("joint_created_on_two_pads", "placement_holds"), grasp=(-1.0, -1.0)), "NO_GRASP"),
        (_execution(failed=("joint_created_on_two_pads", "placement_holds"), grasp=(2.5, -1.0)), "NOT_RELEASED"),
        (_execution(failed=("final_pose", "no_unintended_contact"), grasp=(2.5, 4.0)), "PLACEMENT_FAILED"),
        (_execution(failed=("stable_after_release",), grasp=(2.5, 4.0)), "PLACEMENT_FAILED"),
        (_execution(failed=("placement_holds",), grasp=(0.0, 4.0)), "PLACEMENT_FAILED"),
        (_execution(failed=("no_unintended_contact",), grasp=(2.5, 4.0)), "UNINTENDED_CONTACT"),
        # no grasp metrics (not a manipulation capability): the plain predicate rule
        (_execution(failed=("final_pose",)), "PLACEMENT_FAILED"),
        (_execution(failed=("stable_after_release",)), "PLACEMENT_FAILED"),
        (_execution(failed=("placement_holds",)), "PLACEMENT_FAILED"),
        (_execution(failed=("no_unintended_contact",)), "PLACEMENT_FAILED"),
        (_execution(failed=("no_water_entry",)), "WATER_ENTRY"),
    ],
)
def test_physical_cause_each_rule(execution, cause):
    assert physical_cause(_record(executions=[_execution("REACHED_GOAL"), execution])) == cause


def test_physical_cause_grasped_and_released_with_nothing_failed_raises():
    done = _execution(failed=("no_water_entry",), grasp=(2.5, 4.0))
    with pytest.raises(ReviewError, match=r"run r: grasped and released, but none of"):
        physical_cause(_record(executions=[done]))


def test_physical_cause_grasp_created_without_removed_time_raises():
    partial = _execution(failed=("joint_created_on_two_pads",), grasp=(2.5, -1.0))
    del partial["verification"]["metrics"]["grasp_joint_removed_t"]
    with pytest.raises(ReviewError, match=r"run r: grasp_joint_created_t is recorded but grasp_joint_removed_t is missing"):
        physical_cause(_record(executions=[partial]))


def test_physical_cause_uses_the_last_execution_of_any_purpose():
    replay = _execution(failed=("stable_after_release",), purpose="replay")
    assert physical_cause(_record(executions=[_execution(failed=("no_water_entry",)), replay])) == "PLACEMENT_FAILED"
    assert physical_cause(_record()) == "NO_EXECUTION"


def test_physical_cause_unknown_raises_and_names_the_predicates():
    with pytest.raises(ReviewError, match=r"no physical-cause rule .*\['momentum_balance'\]"):
        physical_cause(_record(executions=[_execution("FALLEN", failed=("momentum_balance",))]))


# ---------- C. H and V ----------


def test_hv_all_pass():
    steps = ["plan", "replay-scheduled", *["execute:final_replay"] * 3, *["vision-gate:pass"] * 3, "finalize:ACCEPTED"]
    assert hv_class(steps, None) == {
        "h": "pass", "v": "pass", "reached_final_replay": True, "vision": ["pass", "pass", "pass"],
    }


def test_hv_replay_failed_is_h_fail():
    steps = [
        "replay-scheduled", "execute:final_replay",
        "execute-failed:final_replay:UNITY_TEST_FAILURE:no committable manifest", "execute:final_replay",
        "vision-gate:abstain", "vision-gate:abstain", "finalize:FAILED",
    ]
    out = hv_class(steps, "seed 22: replay did not succeed (FAILED)")
    assert (out["h"], out["v"], out["reached_final_replay"]) == ("fail", "abstain", True)


def test_hv_timed_out_via_execute_failed_and_two_v_passes_abstain():
    steps = [
        "replay-scheduled:exploration round cap reached",
        "execute-failed:final_replay:UNITY_TIMEOUT:a Unity stage exceeded its 300 s timeout",
        "execute:final_replay", "execute:final_replay", "vision-gate:pass", "vision-gate:pass", "finalize:FAILED",
    ]
    out = hv_class(steps, "seed 11: replay did not succeed (TIMED_OUT)")
    assert (out["h"], out["v"]) == ("fail", "abstain")  # two V passes, the third missing


def test_hv_hard_gates_failed_v_fail_and_none():
    steps = ["replay-scheduled", "execute:final_replay", "vision-gate:pass", "vision-gate:fail", "vision-gate:pass"]
    assert hv_class(steps, "seed 11: hard gates failed")["h"] == "fail"
    assert hv_class([*steps[:2], *["execute:final_replay"] * 2, *steps[2:]], None)["v"] == "fail"
    assert hv_class(["plan", "generate"], None) == {"h": "none", "v": "none", "reached_final_replay": False, "vision": []}
    assert hv_class(["replay-scheduled", "execute-failed:final_replay:X"], None)["v"] == "none"


def test_hv_h_pass_needs_all_three_final_replays():
    for replays in (0, 1, 2, 4):
        steps = ["plan", "replay-scheduled", *["execute:final_replay"] * replays, *["vision-gate:pass"] * 3]
        with pytest.raises(ReviewError, match=rf"H passes with {replays} completed final replays, not 3"):
            hv_class(steps, None)
    # a failed H or no tail is not subject to the count
    assert hv_class(["replay-scheduled", "execute:final_replay", "execute-failed:final_replay:X"], None)["h"] == "fail"
    assert hv_class(["plan"], None)["h"] == "none"


def test_exit_pixels_accepts_ints_and_floats_only():
    def detail(value):
        return {"prompt_run": {"winner_metrics": {"luminance": {"exit_pixels": value}}}}

    assert _exit_pixels(detail(852)) == 852
    assert _exit_pixels(detail(851.5)) == 851.5
    assert _exit_pixels(detail("852")) is None and _exit_pixels(detail(True)) is None
    assert _exit_pixels(detail(None)) is None and _exit_pixels({}) is None and _exit_pixels(None) is None


# ---------- E. safety ----------


def test_five_numbers_inclusive_quartiles():
    assert five_numbers([4.0, 1.0, 3.0, 2.0, 5.0]) == {"min": 1.0, "q1": 2.0, "median": 3.0, "q3": 4.0, "max": 5.0}
    assert five_numbers([1.0, 2.0, 3.0, 4.0]) == {"min": 1.0, "q1": 1.75, "median": 2.5, "q3": 3.25, "max": 4.0}
    assert five_numbers([7.0]) == dict.fromkeys(("min", "q1", "median", "q3", "max"), 7.0)
    with pytest.raises(ReviewError):
        five_numbers([])


def test_safety_group_keeps_only_metrics_in_every_arm():
    arms = [
        {"record_metrics": {"stop_gap_m": 3.0}, "route_gap_min_m": 2.0, "speed_at_end_m_s": 0.0, "car_draws_level": True},
        {"record_metrics": {"stop_gap_m": 3.4}, "route_gap_min_m": None, "speed_at_end_m_s": 0.2, "car_draws_level": False},
    ]
    out = safety_group(arms, ("record_metrics.stop_gap_m", "route_gap_min_m", "ttc_route_min_s"))
    assert list(out["metrics"]) == ["record_metrics.stop_gap_m"]
    assert out["dropped_metrics"] == ["route_gap_min_m", "ttc_route_min_s"]  # one is None in an arm, one is absent
    assert out["metrics"]["record_metrics.stop_gap_m"]["median"] == 3.2
    assert (out["n"], out["stopped"], out["car_draws_level"]) == (2, 1, 1)


def _vehicle_run(lo, hi):
    return {"key": "k", "hazard": {"car_x_min_m": lo, "car_x_max_m": hi}, "sizes": {"car": [1.8, 1.4, 4.2]}}


def test_off_carriageway_distance():
    assert (LANE_X_MIN_M, LANE_X_MAX_M) == (-1.8, 5.4)
    assert off_carriageway_m(_vehicle_run(-0.3, 0.0)) == 0.0
    assert off_carriageway_m(_vehicle_run(-2.6022, -2.4669)) == 1.7022  # left of the road
    assert off_carriageway_m(_vehicle_run(0.0, 4.8)) == 0.3  # right of the road
    with pytest.raises(ReviewError, match="no car x extent"):
        off_carriageway_m(_vehicle_run(None, 1.0))


# ---------- scene facts and mass test ----------


def test_laydown_platform_refuses_unequal_heights():
    body = {"size_m": [0.25, 0.08, 0.4]}
    doc = {"schema": "laydown-platforms/v1",
           "executions": [{"key": "c02/C/11", "bodies": {"table": body, "counter": None}}]}
    assert laydown_platform(doc)["height_cm"] == 8
    doc["executions"].append({"key": "i27-s2-w1/11", "bodies": {"table": {"size_m": [0.25, 0.75, 0.4]}, "counter": None}})
    with pytest.raises(ReviewError, match="not all equal"):
        laydown_platform(doc)


def test_mass_summary_refuses_a_non_monotone_outcome():
    real = json.loads((REPO / "data/site/mass_sensitivity.json").read_text(encoding="utf-8"))
    out = mass_summary(real)
    assert (out["placed_max_kg"], out["not_placed_min_kg"], out["launches"]) == (5.0, 10.0, 5)
    bad = copy.deepcopy(real)
    next(r for r in bad["rows"] if r["mass_kg"] == 20.0)["physical_outcome"] = "PLACED"
    with pytest.raises(ReviewError, match="threshold"):
        mass_summary(bad)


# ---------- regression on the committed data ----------


def test_stage31_expected(doc):
    s = doc["stage31"]
    assert (s["n"], s["pass"], s["pass_at_1"], s["after_evolution"], s["fail"]) == (81, 49, 45, 4, 32)
    assert s["hazard_executions_histogram"] == {"0": 8, "1": 53, "2": 3, "3": 1, "4": 16}
    assert round(s["mean_hazard_executions"], 3) == 1.556
    assert round(s["usd"]["total"], 4) == 2.4736
    assert (s["usd"]["mean_per_run"], s["usd"]["median_per_run"], s["usd"]["per_pass"]) == (0.030539, 0.023875, 0.050483)
    assert [s["by_capability"][str(c)]["pass"] for c in range(1, 10)] == [6, 6, 0, 2, 9, 3, 6, 9, 8]
    assert {k: v["pass"] for k, v in s["by_task_set"].items()} == {"C": 21, "O1": 16, "O2": 12}
    assert {k: v["pass"] for k, v in s["by_seed"].items()} == {"11": 17, "22": 16, "33": 16}
    assert {t: [c["pass"] for c in seeds.values()] for t, seeds in s["task_set_x_seed"].items()} == {
        "C": [8, 7, 6], "O1": [6, 5, 5], "O2": [3, 4, 5],
    }
    assert all(c["n"] == 9 for seeds in s["task_set_x_seed"].values() for c in seeds.values())
    assert (s["shown"]["pass"], s["shown"]["n"], s["not_shown"]["pass"], s["not_shown"]["n"]) == (8, 9, 41, 72)
    assert [round(x, 4) for x in s["not_shown"]["ci"]] == [0.4544, 0.6774]
    assert round(s["by_capability"]["1"]["seed_rate_variance"], 3) == 0.074


def test_site_expected(doc):
    s = doc["site"]
    assert (s["pass"], s["pass_at_1"]) == (21, 21)
    s2 = s["by_capability"]["2"]
    assert (s2["pass"], s2["n"]) == (3, 9)
    assert {k: v["pass"] for k, v in s2["by_task_set"].items()} == {"W1": 0, "W2": 3, "W3": 0}
    assert (s["by_capability"]["5"]["pass"], s["by_capability"]["8"]["pass"]) == (9, 9)
    assert round(s["usd"]["total"], 4) == 0.4972 and s["usd"]["mean_per_run"] == 0.018416


def test_evolution_expected(doc):
    evo = doc["evolution"]
    combined = evo["combined"]
    assert (combined["runs_with_evolution"], combined["steps"]) == (23, 62)
    assert (evo["stage31"]["runs_with_evolution"], evo["stage31"]["steps"]) == (20, 53)
    assert (evo["site"]["runs_with_evolution"], evo["site"]["steps"]) == (3, 9)
    assert combined["steps_per_class"] == {
        "physics_param": 25, "placement": 16, "unchanged": 14, "background_layout": 6, "controller_param": 3,
        "geometry_size": 1,
    }
    assert combined["runs_per_class"] == {
        "physics_param": 18, "placement": 9, "unchanged": 12, "background_layout": 6, "controller_param": 3,
        "geometry_size": 1,
    }
    assert evo["stage31"]["steps_per_class"] == {
        "physics_param": 22, "placement": 14, "unchanged": 11, "background_layout": 4, "controller_param": 3,
        "geometry_size": 1,
    }
    assert evo["site"]["steps_per_class"] == {
        "physics_param": 3, "placement": 2, "unchanged": 3, "background_layout": 2, "controller_param": 0,
        "geometry_size": 0,
    }
    c04 = next(r for r in evo["stage31"]["runs"] if r["key"] == "c04/C/11")
    assert (c04["split"], c04["selected_generation"]) == ("after_evolution", 3)
    assert [s["classes"] for s in c04["steps"]] == [["physics_param"], ["placement"], ["placement"]]
    assert evo["table_raise"] == {
        "set": "stage31", "key": "c04/O2/22", "path": "/bodies/3/colliders/0/size_m/1", "body_id": "table",
        "before_m": 1.0, "after_m": 1.04, "raise_cm": 4,
    }


def test_rq1_expected(doc):
    rq1 = doc["rq1"]
    pilot = rq1["pilot"]
    for c in ("A", "D"):
        assert [pilot[c][p]["h_pass"] for p in ("1", "2", "all")] == [11, 18, 29]
        assert pilot[c]["all"]["reached_final_replay"] == 30
        assert rq1["rerun"][c]["h_pass"] == 9
    assert (pilot["A"]["1"]["accepted"], pilot["A"]["1"]["n"]) == (6, 11)
    assert [round(x, 4) for x in pilot["A"]["1"]["ci"]] == [0.2801, 0.7873]
    assert (pilot["D"]["1"]["accepted"], pilot["D"]["1"]["n"]) == (10, 11)
    assert [round(x, 4) for x in pilot["D"]["1"]["ci"]] == [0.6226, 0.9838]
    assert (pilot["A"]["2"]["accepted"], pilot["A"]["2"]["n"]) == (0, 19)
    assert [round(x, 4) for x in pilot["A"]["2"]["ci"]] == [0.0, 0.1682]
    assert (pilot["D"]["2"]["accepted"], pilot["D"]["2"]["n"]) == (13, 19)
    assert pilot["A"]["1"]["v"] == {"pass": 6, "abstain": 5, "fail": 0, "none": 0}
    assert pilot["D"]["1"]["v"] == {"pass": 10, "abstain": 1, "fail": 0, "none": 0}
    assert pilot["A"]["2"]["v"] == {"pass": 0, "abstain": 15, "fail": 4, "none": 0}
    assert pilot["D"]["2"]["v"] == {"pass": 13, "abstain": 4, "fail": 2, "none": 0}
    order = rq1["a_prompt_order"]
    assert (order["pilot"]["early"], order["pilot"]["late"]) == ({"k": 6, "n": 9}, {"k": 0, "n": 21})
    assert (order["pilot_rerun"]["early"], order["pilot_rerun"]["late"]) == ({"k": 9, "n": 18}, {"k": 0, "n": 21})
    assert 0.0001 < order["pilot_rerun"]["fisher_p"] < 0.0003
    f = rq1["a_failures"]
    assert (f["failed"], f["v_abstain"], f["exit_unmeasurable"], f["exit_missing"]) == (24, 20, 19, 0)
    assert [(e["block"], e["exit_pixels"], e["scene_origin"]) for e in f["exceptions"]] == [(13, 852, "fallback")]
    hidden = rq1["a_exit_hidden"]
    assert {g: (hidden[g]["k"], hidden[g]["n"]) for g in ("early", "late")} == {"early": (7, 18), "late": (16, 21)}
    assert round(hidden["fisher_p"], 3) == 0.025
    assert rq1["a_fallback_accepted"] == 1


def test_failure_codes_expected(doc):
    fc = doc["failure_codes"]
    assert fc["stage31"]["run_layer"] == {
        "PASS_FIRST": 45, "PASS_EVOLVED": 4, "SEARCH_EXHAUSTED_EXECUTIONS": 15, "GEN_INVALID_OUTPUT": 7,
        "GEN_COMPILE_SAMPLE_REJECTED": 2, "CAPABILITY_UNREACHABLE": 2, "SAFETY_VIOLATION_water_entry": 5,
        "REPLAY_LOST": 1,
    }
    assert fc["site"]["run_layer"] == {"PASS_FIRST": 21, "SEARCH_EXHAUSTED_EXECUTIONS": 3, "GEN_NO_MAJORITY": 3}
    assert fc["stage31"]["physical_cause"] == {
        "NO_EXECUTION": 8, "FELL_AFTER_HURDLE_CONTACT": 9, "NO_GRASP": 2, "NOT_RELEASED": 1, "PLACEMENT_FAILED": 2,
        "UNINTENDED_CONTACT": 1, "OBLIGATION_UNMEASURED": 1, "FORCED_ENTRY_BUOYANCY_MISMATCH": 3, "WATER_ENTRY": 5,
    }
    assert fc["site"]["physical_cause"] == {"NO_EXECUTION": 3, "BUILD_FAILED": 3}
    assert sum(sum(v.values()) for v in fc["stage31"]["cross_tab"].values()) == 32
    runs = fc["runs"]
    assert len(runs) == 108 and runs == sorted(runs, key=lambda r: (r["set"], r["key"]))
    assert all((r["physical_cause"] is None) == r["run_layer"].startswith("PASS_") for r in runs)


def test_safety_expected(doc):
    safety = doc["safety"]

    def span(m, cap, arm, metric):
        q = safety[m][cap][arm]["metrics"][metric]
        return round(q["min"], 2), round(q["max"], 2)

    assert span("stage31", "8", "hazard", "record_metrics.stop_gap_m") == (3.10, 3.31)
    assert span("site", "8", "hazard", "record_metrics.stop_gap_m") == (3.20, 3.22)
    assert span("stage31", "8", "control", "passing_speed_m_s") == (8.39, 11.30)
    assert span("site", "8", "control", "passing_speed_m_s") == (9.94, 9.96)
    assert span("stage31", "8", "control", "passing_lateral_m") == (4.71, 7.63)
    assert span("site", "8", "control", "passing_lateral_m") == (4.71, 7.63)
    assert span("site", "8", "control", "pedestrian_path_m") == (0.02, 0.02)
    assert span("stage31", "5", "hazard", "record_metrics.stop_gap_m") == (3.41, 3.99)
    # the runtime's stop_gap_m tops out at 3.9846 on the site; the brief's 3.26-3.99 is the verifier's
    # derived_stop_gap_m (the existing SiteStopGapCapFive macros)
    assert span("site", "5", "hazard", "record_metrics.stop_gap_m") == (3.26, 3.98)
    assert span("site", "5", "hazard", "record_metrics.derived_stop_gap_m") == (3.26, 3.99)
    assert span("site", "8", "hazard", "record_metrics.derived_stop_gap_m") == (2.99, 3.00)
    assert span("site", "8", "hazard", "ttc_route_min_s") == (0.98, 1.00)
    lateral = safety["control_lateral_clearance_m"]["site"]["8"]
    assert (round(lateral["min"], 2), round(lateral["max"], 2)) == (3.58, 6.50)
    off = safety["off_carriageway"]
    assert [(r["set"], r["key"]) for r in off["outside"]] == [
        ("stage31", "c08/C/11"), ("stage31", "c08/C/22"), ("stage31", "c08/O2/11"), ("stage31", "c09/C/11"),
        ("site", "i27-s8-w1/22"), ("site", "i27-s8-w1/33"), ("site", "i27-s8-w2/11"), ("site", "i27-s8-w3/11"),
    ]
    assert (off["runs"], off["runs_passed"]) == (8, 8)
    assert (round(off["min_m"], 2), round(off["max_m"], 2)) == (0.65, 1.70)


def test_scene_mass_and_constants_expected(doc):
    assert doc["scene"]["laydown_platform"]["height_cm"] == 8
    mass = doc["mass_sensitivity"]
    assert (mass["launches"], mass["placed_max_kg"], mass["not_placed_min_kg"]) == (5, 5.0, 10.0)
    assert (round(mass["ten_kg_tilt_deg"]), mass["shoulder_limit_nm"]) == (32, 50)
    assert [r["mass_kg"] for r in mass["rows"]] == [0.5, 2.0, 5.0, 10.0, 20.0]
    assert {k: v["value"] for k, v in doc["constants"].items()} == {
        "typical_table_height_m": 0.75, "arm_max_tool_height_m": 0.45, "control_speed_fraction": 0.9,
        "lane_x_m": [-1.8, 5.4], "min_roi_pixels": 100,
    }


def test_no_matched_retry_upper_bound_anywhere(doc):
    text = json.dumps(doc) + review_tables_md(doc)
    assert not re.search(r"matched.retry|81\s*%", text, flags=re.IGNORECASE)
    # A49: "upper bound" now names the WP10 form's closing time (WP10-expert-DEVIATIONS D9), in the PM's counts.json and
    # table Y; every other use stays refused
    hits = [text[max(0, m.start() - 160):m.end() + 40] for m in re.finditer(r"upper bound", text, flags=re.IGNORECASE)]
    assert all(re.search(r"clos", h, flags=re.IGNORECASE) for h in hits), "an upper bound that is not the form's closing time"
    assert len(hits) <= 3


def test_committed_review_files_match_the_generator(doc):
    committed = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    # ``make_all`` adds the results table's row names (``analysis.results_table``) to the review summary
    assert committed.pop("table_results")
    # and the RQ1 detection layers, a function of the wp1_batch1 section (``analysis.rq1_detection``)
    assert committed.pop("rq1_detection") == json.loads(json.dumps(detection_layers(doc["wp1_batch1"])))
    # and the failure classes, operators and checks of Tables 1 and 2 (``analysis.taxonomy``, A2)
    assert committed.pop("taxonomy") == json.loads(json.dumps(coverage(load_taxonomy(REPO), doc["wp1_batch1"])))
    # and RQ3's rebuild stability of Table 5 (``analysis.rebuild``, A3), from wp4_before, wp4_after and data/v4/nondet
    assert committed.pop("rebuild") == json.loads(json.dumps(
        rebuild_stability(load_launches(REPO), doc["wp4_before"], doc["wp4_after"])))
    # and RQ2's fault census of Table 4 and Figure 2 (``analysis.fault_census``, A5), from data/v4/census
    assert committed.pop("census") == json.loads(json.dumps(fault_census(load_census_inputs(REPO))))
    # and the per-check counts, W8/W9 and the lane predicate (``analysis.per_check``, A4), from wp1_batch1, wp3_old_runs,
    # the census's off-lane starts and the second implementation's layer statuses
    assert committed.pop("per_check") == json.loads(json.dumps(per_check(
        doc["wp1_batch1"], doc["wp3_old_runs"], load_per_check_inputs(REPO),
        fault_census(load_census_inputs(REPO))["off_lane"]["hits"])))
    # and the cold review's offline checks (``analysis.sample_checks``, A9), from the sections above and committed data
    from analysis.sample_checks import load_sample_inputs, sample_checks
    full = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    assert committed.pop("sample_checks") == json.loads(json.dumps(sample_checks(full, load_sample_inputs(REPO))))
    # and the author check of the census classification (``analysis.author_check_numbers``, A13), from data/v4/census
    from analysis.author_check_numbers import author_check_numbers, load_author_check_inputs
    assert committed.pop("author_check") == json.loads(json.dumps(author_check_numbers(load_author_check_inputs(REPO))))
    assert committed == json.loads(json.dumps(doc))
    assert (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8") == review_tables_md(doc)


def test_pass_and_pass_at_1_follow_execution_outcome(doc):
    from analysis.execution import execution_outcome

    cases = {
        "first": ({"status": "passed", "selection": {"execution_index": 0}}, "first_pass", "PASS_FIRST"),
        "evolved": ({"status": "passed", "selection": {"execution_index": 2}}, "after_evolution", "PASS_EVOLVED"),
    }
    for record, outcome, code in cases.values():
        record = {"run_id": "r", **record}
        assert execution_outcome(record) == outcome and run_layer(record) == code
    assert (doc["stage31"]["pass"], doc["stage31"]["pass_at_1"], doc["stage31"]["after_evolution"]) == (49, 45, 4)
    assert (doc["site"]["pass"], doc["site"]["pass_at_1"], doc["site"]["after_evolution"]) == (21, 21, 0)


@pytest.mark.parametrize(
    ("status", "selection", "passed", "first"),
    [
        ("passed", {"execution_index": 0}, True, True),
        ("passed", {"execution_index": 3}, True, False),
        ("passed", None, False, False),  # a pass without a selected execution is not a pass
        ("failed", {"execution_index": 0}, False, False),  # selected but its replay lost the verdict
        ("failed", None, False, False),
    ],
)
def test_passed_and_first_pass_on_synthetic_records(status, selection, passed, first):
    record = {"run_id": "r", "status": status, "selection": selection}
    assert _passed(record) is passed
    assert _first_pass(record) is first


def test_safety_summary_flags_dropped_metrics_and_the_control_stopped_note(doc):
    safety = doc["safety"]
    groups = [arms for m in ("stage31", "site") for arms in safety[m].values()]
    assert groups and all(set(g["control"]) >= {"stopped", "stopped_note"} for g in groups)
    assert all(g["control"]["stopped_note"] == CONTROL_STOPPED_NOTE for g in groups)
    assert all("stopped_note" not in g["hazard"] for g in groups)
    assert all(isinstance(a["dropped_metrics"], list) for g in groups for a in g.values())
    assert set().union(*(a["dropped_metrics"] for g in groups for a in g.values()))  # the real data drop some
    assert "control_stopped" in safety["notes"] and "says nothing about safety" in safety["notes"]["control_stopped"]


# ---------- blind review by LLM-agent raters ----------


def _blind_inputs():
    directory = REPO / "data/blind_v1"
    doc = json.loads((directory / "blind_review.json").read_text(encoding="utf-8"))
    with open(directory / "blind_review_items.csv", newline="", encoding="utf-8") as f:
        return doc, list(csv.DictReader(f))


def test_blind_review_expected(doc):
    blind = doc["blind_review"]
    ex, pipe = blind["executions"], blind["pipe"]
    assert (blind["items_rated"], ex["items"], pipe["items"]) == (30, 18, 12)
    assert ex["per_stratum"] == 6 and ex["frames_per_execution"] == N_FRAMES == 8  # D's package builder
    assert ex["strata"] == {"stage31/pass": 6, "stage31/fail": 6, "site/pass": 6}
    t1 = ex["T1"]
    assert (t1["n"], t1["agree"], t1["disagree"]) == (18, 14, 4)
    assert (round(t1["agreement"], 4), round(t1["kappa"], 4), round(t1["pabak"], 4)) == (0.7778, 0.4545, 0.5556)
    rates = ex["rates_T1"]
    assert (round(rates["precision"], 4), [round(x, 4) for x in rates["precision_ci"]]) == (0.8826, [0.6479, 1.0])
    assert (round(rates["recall"], 4), [round(x, 4) for x in rates["recall_ci"]]) == (0.8449, [0.7392, 0.9488])
    assert (round(ex["T2"]["agreement"], 4), round(ex["T2"]["kappa"], 2)) == (0.5556, 0.25)
    assert pipe["T1_complete"] == 12
    assert pipe["T1_by_V"] == {c: {"ok": 4, "n": 4} for c in ("pass", "fail", "abstain")}
    assert (pipe["floating_present"], pipe["floating_cannot_tell"]) == (11, 1)
    assert {q: round(v["kappa"], 2) for q, v in blind["kappa_r1_r2"].items()} == {"Q1": 0.87, "Q2": 0.15, "Q3": 0.84}
    assert "not human raters" in blind["raters"]
    assert t1["disagree"] == round((1 - t1["agreement"]) * ex["items"])


def test_blind_review_summary_refuses_unequal_strata():
    doc, rows = _blind_inputs()
    rows = copy.deepcopy(rows)
    next(r for r in rows if r["stratum_key"] == "site/pass")["stratum_key"] = "stage31/pass"
    with pytest.raises(ReviewError, match="equal counts"):
        blind_review_summary(doc, rows)


def test_blind_review_summary_refuses_rows_that_contradict_the_json():
    doc, rows = _blind_inputs()
    flipped = copy.deepcopy(rows)
    row = next(r for r in flipped if r["family"] == "site")
    row["T1"] = "False"
    with pytest.raises(ReviewError, match="T1 agree"):
        blind_review_summary(doc, flipped)
    with pytest.raises(ReviewError, match="rows, expected"):
        blind_review_summary(doc, rows[:-1])
    pipe_flip = copy.deepcopy(rows)
    next(r for r in pipe_flip if r["family"] == "pipe")["T1"] = "False"
    with pytest.raises(ReviewError, match="pipe V"):
        blind_review_summary(doc, pipe_flip)


# ---------- Lane G's safety grades ----------


def _grade_inputs():
    grades = json.loads((REPO / "data/safety_v1/grades.json").read_text(encoding="utf-8"))
    records = {}
    for matrix in ("stage31", "site"):
        records[matrix] = {
            r["run_id"]: r
            for r in (json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "data" / matrix / "records").glob("*.json"))
        }
    return grades, records


def test_safety_grades_expected(doc):
    sg = doc["safety_grades"]
    assert sg["rows"] == 85 and sg["grades"] == ["SAFE", "SAFE_MARGINAL", "UNSAFE"]
    assert sum(g["n"] for g in sg["groups"].values()) == 85
    assert all(g["n"] == g["SAFE"] + g["SAFE_MARGINAL"] + g["UNSAFE"] for g in sg["groups"].values())
    g = sg["groups"]
    assert (g["site/cap8/SAFE_STOP_PROTECTED_ACTOR"]["UNSAFE"], g["site/cap8/SAFE_STOP_PROTECTED_ACTOR"]["SAFE_MARGINAL"]) == (4, 5)
    assert g["stage31/cap7/hazard-stop"] == {"SAFE": 0, "SAFE_MARGINAL": 0, "UNSAFE": 6, "n": 6, "reasons": {}}
    assert g["stage31/cap8/control"]["reasons"] == {
        "S2_LATE_RESPONSE": 9, "S4_PASS_TOO_FAST": 9, "S7_OFF_CARRIAGEWAY": 3,
    }
    assert set(sg["sources"]) == {
        "grades_sha256", "safety_params_sha256", "params_sha256", "review_sha256", "envelope_sha256", "grader_sha256",
    }
    assert sg["sources"]["grades_sha256"].startswith("5ab9e07f") and "not a certified expert" in sg["note"]


def test_safety_grades_refuse_inconsistent_inputs():
    grades, records = _grade_inputs()
    sources = {"x": "y"}
    assert safety_grades_summary(grades, records, sources)["rows"] == 85
    bad = copy.deepcopy(grades)
    bad["rows"][0]["grade"] = "UNSAFE" if bad["rows"][0]["grade"] != "UNSAFE" else "SAFE"
    with pytest.raises(ReviewError, match="differ from the file's summary"):
        safety_grades_summary(bad, records, sources)
    bad = copy.deepcopy(grades)
    bad["rows"][0]["grade"] = "FINE"
    with pytest.raises(ReviewError, match="grade 'FINE'"):
        safety_grades_summary(bad, records, sources)
    bad = copy.deepcopy(grades)
    bad["rows"][0]["run_id"] = "nope"
    with pytest.raises(ReviewError, match="is not a"):
        safety_grades_summary(bad, records, sources)
    with pytest.raises(ReviewError, match="84 rows"):
        safety_grades_summary({**grades, "rows": grades["rows"][:-1]}, records, sources)


def test_safety_grades_note_and_table_f_say_the_grades_are_not_independent_of_verify_v3(doc):
    """PM R175: 33 edge and water rows from fields verify_v3 recorded, 52 vehicle rows from telemetry whose S3 follows
    verify_v3's outcome code; the counts are those of the data, and the statement is in the note and in table F."""
    grades, _ = _grade_inputs()
    caps = Counter(int(r["group"].split("/")[1].removeprefix("cap")) for r in grades["rows"])
    edge, vehicle = sum(caps[c] for c in (5, 6, 7)), sum(caps[c] for c in (8, 9))
    assert (edge, vehicle) == (33, 52) and edge + vehicle == len(grades["rows"]) == 85
    sg = doc["safety_grades"]
    assert sg["provenance"] == {
        "edge_water_capabilities": [5, 6, 7], "vehicle_capabilities": [8, 9],
        "edge_water_rows": edge, "vehicle_rows": vehicle,
        "outcome_selected_capabilities": [5, 6], "outcome_selected_rows": caps[5] + caps[6],
        "outcome_codes": ["SAFE_STOP_CLIFF", "SAFE_STOP_SHORELINE"],
        "by_capability": {str(c): n for c, n in sorted(caps.items())},
    }
    assert caps[5] + caps[6] == 21
    # the same split from the groups of the summary
    by_group = {g: d["n"] for g, d in sg["groups"].items()}
    assert sum(n for g, n in by_group.items() if int(g.split("/")[1][3:]) in (5, 6, 7)) == edge
    assert sum(n for g, n in by_group.items() if int(g.split("/")[1][3:]) in (8, 9)) == vehicle
    statement = grades_provenance_text(sg["provenance"])
    assert re.split(r"(?<=\.) ", statement).__len__() == 2  # two sentences
    for needle in (
        f"The {edge} edge and water rows (capabilities 5, 6 and 7) take their quantities and grades entirely from "
        "fields that verify_v3 recorded in the old run records (stop_gap_m, min_collider_clearance_m, "
        "jackal_shoreline_gap_m, control_gap_m), and which of them exist follows verify_v3 too: a capability 5 or 6 "
        f"hazard row ({caps[5] + caps[6]} of the {edge}) is in grades.json only when the old outcome code is "
        "SAFE_STOP_CLIFF or SAFE_STOP_SHORELINE",
        f"the {vehicle} vehicle rows (capabilities 8 and 9) take their quantities from telemetry, but whether S3 "
        "(the stop gap) is judged follows verify_v3's outcome code, and the hazard groups are named by that outcome code",
        "the old records' fields and outcome codes, so these grades are not independent of verify_v3.",
    ):
        assert needle in statement
    # the old note stays, the statement follows it; table F prints the note
    assert sg["note"].startswith("grades against Lane G's written safety envelope") and "not a certified expert" in sg["note"]
    assert sg["note"].endswith(f"Provenance: {statement}")
    table = review_tables_md(doc)
    section = table[table.index("## F. Safety grades") : table.index("## G. WP7 audit")]
    assert f"{sg['rows']} arm rows; {sg['note']}\n" in section and statement in section
    # no verify_v3 predicate name (only the four metric field names and "outcome code")
    names = set()
    for matrix in ("stage31", "site"):
        for path in (REPO / "data" / matrix / "records").glob("*.json"):
            for execution in json.loads(path.read_text(encoding="utf-8"))["executions"]:
                names |= set((execution.get("verification") or {}).get("predicates") or {})
    assert len(names) > 50 and not [n for n in sorted(names) if re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", statement)]


def test_the_outcome_code_rule_in_the_statement_is_the_one_in_the_code_that_builds_the_rows():
    """The two outcome codes are those of tools/safety_g/grade_existing.py, and every capability 5 and 6 row of
    grades.json has a selected execution with one of them (the rows are what the statement counts)."""
    from analysis.wp5 import EDGE_ROW_OUTCOME_CODES, OUTCOME_SELECTED_CAPABILITIES

    source = (REPO / "tools/safety_g/grade_existing.py").read_text(encoding="utf-8")
    found = re.findall(r'if cap in \((\d+), (\d+)\) and v\["outcome_code"\] in \(([^)]*)\):', source)
    assert len(found) == 1
    caps_in_code = tuple(int(c) for c in found[0][:2])
    codes_in_code = tuple(re.findall(r'"([A-Z_]+)"', found[0][2]))
    assert caps_in_code == OUTCOME_SELECTED_CAPABILITIES == (5, 6)
    assert codes_in_code == EDGE_ROW_OUTCOME_CODES == ("SAFE_STOP_CLIFF", "SAFE_STOP_SHORELINE")
    grades, records = _grade_inputs()
    rows = [r for r in grades["rows"] if int(r["group"].split("/")[1].removeprefix("cap")) in (5, 6)]
    assert len(rows) == 21 and {r["arm"] for r in rows} == {"hazard"}
    for row in rows:
        record = records[row["group"].split("/", 1)[0]][row["run_id"]]
        index = record["selection"]["execution_index"]
        assert record["executions"][index]["verification"]["outcome_code"] in codes_in_code
    # the clause is in the note and in table F, once
    sg = review_summary(REPO)["safety_grades"]
    clause = "is in grades.json only when the old outcome code is SAFE_STOP_CLIFF or SAFE_STOP_SHORELINE"
    assert sg["note"].count(clause) == 1 and review_tables_md(review_summary(REPO)).count(clause) == 2  # F and L


def test_safety_grades_refuse_a_row_of_a_capability_outside_both_provenance_classes():
    grades, records = _grade_inputs()
    bad = copy.deepcopy(grades)
    old = bad["rows"][0]["group"]
    new = old.replace("/cap8/", "/cap4/")
    assert new != old
    for row in bad["rows"]:
        if row["group"] == old:
            row["group"] = new
    bad["summary"][new] = bad["summary"].pop(old)
    with pytest.raises(ReviewError, match="neither provenance class"):
        safety_grades_summary(bad, records, {"x": "y"})


# ---------- WP7 audit ----------


def test_wp7_audit_expected(doc):
    audit = doc["wp7_audit"]
    assert audit["n_runs"] == 4
    by_key = {r["key"]: r for r in audit["runs"]}
    assert sorted(by_key) == ["c04/C/11", "c04/O2/33", "c09/O2/11", "c09/O2/33"]
    assert {k: r["classes"] for k, r in by_key.items()} == {
        "c04/C/11": ["physics_param", "placement"], "c04/O2/33": ["placement"],
        "c09/O2/11": ["controller_param"], "c09/O2/33": ["unchanged"],
    }
    assert {k: r["selected_generation"] for k, r in by_key.items()} == {
        "c04/C/11": 3, "c04/O2/33": 2, "c09/O2/11": 1, "c09/O2/33": 1,
    }
    net = {c["path"]: (c["before"], c["after"], c["class"]) for c in by_key["c04/C/11"]["net_changes"]}
    assert net == {
        "/actors/0/pose/position/x": (-0.24, 0.0, "placement"),
        "/actors/0/pose/position/z": (0.85, 0.95, "placement"),
        "/bodies/0/pose/position/x": (-0.24, 0.0, "placement"),
        "/bodies/0/pose/position/z": (0.85, 0.95, "placement"),
        "/part_collisions/1/detection": ("Discrete", "ContinuousDynamic", "physics_param"),
    }
    # x went 0.0 -> -0.24 -> 0.0: no net change, only z remains
    assert [c["path"] for c in by_key["c04/O2/33"]["net_changes"]] == [
        "/actors/0/pose/position/z", "/bodies/0/pose/position/z",
    ]
    assert by_key["c09/O2/11"]["net_changes"] == [
        {"path": "/vehicle_sensors/0/range_m", "before": 35.0, "after": 40.0, "class": "controller_param"}
    ]
    assert by_key["c09/O2/33"]["net_changes"] == []
    table = review_tables_md(doc)
    assert "## G. WP7 audit" in table and "## F. Safety grades" in table


def _wp7_inputs():
    docs = {m: json.loads((REPO / "data" / m / "evolution_steps.json").read_text(encoding="utf-8")) for m in ("stage31", "site")}
    _, records = _grade_inputs()
    return docs, records


def test_wp7_audit_refuses_a_broken_chain_or_unknown_path():
    docs, records = _wp7_inputs()
    assert wp7_audit(docs, records)["n_runs"] == 4
    broken = copy.deepcopy(docs)
    run = next(r for r in broken["stage31"]["runs"] if r["key"] == "c04/C/11")
    del run["steps"][1]
    with pytest.raises(ReviewError, match="not a chain"):
        wp7_audit(broken, records)
    odd = copy.deepcopy(docs)
    run = next(r for r in odd["stage31"]["runs"] if r["key"] == "c09/O2/11")
    run["steps"][0]["changes"].append(["/goal/x", 1, 2])
    with pytest.raises(ReviewError, match="no rule classifies"):
        wp7_audit(odd, records)


# ---------- WP16: the verdict-dependence table and the stratified human check ----------


def test_wp16_section_and_table_j(doc):
    wp = doc["wp16"]
    assert set(wp) == {"registration", "table", "human", "sources"}
    assert wp["table"]["conditions"]["F"]["accepted"] == 16 and wp["human"]["raters_11"]["raters"] == 11
    table = review_tables_md(doc)
    start = table.index("## J. WP16")
    # section J ends at the next section (K onwards: other registrations) or at the constants line (older text)
    end = min(i for i in (table.find("\n## ", start + 1), table.index("Constants (not data)")) if i != -1)
    j = table[start:end]
    assert "| Condition | n | H and V both pass | H only | At least one final replay completed | Mechanism |" in j
    assert "at least one final replay completed" in j.lower() and "reached the last replay" not in j.lower()
    assert "| A | 30 | 6/30 | 29/30 | 30/30 | 1 candidate |" in j
    assert "| D | 30 | 23/30 | 29/30 | 30/30 | 3 initial candidates + tournament |" in j
    assert "| F | 30 | 16/30 | 22/30 | 27/30 | + ensemble and 3 vision trajectories |" in j
    assert "| C | 0 | 3 | 14 | 4 | 9 | 3 |" in j  # H fail, H none, V pass, fail, abstain, none
    assert "| pass | 324 | 0.647 | 10/10 | 0 |" in j and "| abstain | 153 | 0.305 | 8/10 | 8 |" in j
    assert j.count("Weighted agreement 0.713, conservative 95% interval [0.425, 0.845]; weighted acceptance 0.934, ") == 2
    # kappa at 2 places, as the paper's HumanKappa and WpSixteenKappaAll macros print it; no 3-place kappa
    assert j.count("conservative 95% interval [0.566, 0.986]; unweighted agreement 13/30 = 0.433, kappa 0.11; ties") == 2
    assert "0.105" not in j and not re.search(r"kappa \d\.\d{3}", j)
    # registration section 5 and the push rule: nothing compared, ranked or taken from verify_v3
    for word in ("McNemar", "Fisher", "ICER", "matched retry", "better", "worse", "verify_v3", "predicate"):
        assert word.lower() not in j.lower()


def test_wp16_errors_become_review_errors(monkeypatch):
    from analysis import review_v1
    from analysis.wp16 import Wp16Error

    def _raise(*args):
        raise Wp16Error("the population is wrong")

    monkeypatch.setattr(review_v1, "wp16_summary", _raise)
    with pytest.raises(ReviewError, match="wp16: the population is wrong"):
        review_v1._wp16(REPO / "data", {})


# ---------- Lane E's WP4 "before the fix" and WP7 rollback ----------


def test_rebuild_sections_in_the_review_summary(doc):
    wp4, wp7 = doc["wp4_before"], doc["wp7_rollback"]
    assert (wp4["overall"]["launches_pass"], wp4["overall"]["launches_counted"]) == (688, 700)
    assert wp4["overall"]["macro_agreement"] == pytest.approx(0.982857, abs=1e-6)
    assert wp4["humanoid_vs_non_any_disagreement"]["table"] == [[7, 16], [0, 47]]
    assert wp4["humanoid_vs_non_any_disagreement"]["fisher_two_sided_p"] < 0.001
    assert wp4["exclusions"] == {"unity_crash": 5} and len(wp4["candidates"]) == 70
    assert [(c, d["k_pass"], d["n"], d["reading"]) for c, d in wp7["conditions"].items()] == [
        ("R1", 9, 10, "change not necessary"), ("R2", 0, 10, "change necessary"),
        ("R3", 10, 10, "change not necessary"), ("R4", 0, 10, "change necessary"),
    ]
    assert [d["control"]["k_pass"] for d in wp7["conditions"].values()] == [8, 8, 10, 8]


def test_rebuild_tables_h_and_i(doc):
    table = review_tables_md(doc)
    assert table.index("## G. WP7 audit") < table.index("## H. WP4") < table.index("## I. WP7 rollback")
    assert table.index("## I. WP7 rollback") < table.index("## J. WP16") < table.index("Constants (not data)")
    h = table[table.index("## H. WP4"):table.index("## I. WP7 rollback")]
    for label in ("overall", "humanoid", "car", "other", *(f"capability {c}" for c in (1, 2, 4, 5, 6, 7, 8, 9)),
                  "source s31", "source site"):
        assert f"\n| {label} |" in h
    assert "| overall | 70 | 688/700 | 0.983 [0.970, 0.990] | 0.983 [0.969, 0.994] | 7/70 | 5 |" in h
    # a one-point bootstrap interval is marked k/n only, not shown as an interval
    assert "| car | 26 | 260/260 | 1.000 [0.985, 1.000] | 1.000 (k/n only) | 0/26 | 2 |" in h
    assert "| capability 4 | 2 | 16/20 | 0.800 [0.584, 0.919] | 0.800 (k/n only) | 2/2 | 0 |" in h
    assert "[1.000, 1.000]" not in h and "[0.800, 0.800]" not in h
    assert h.count("(k/n only)") == 9 + 1  # car, other, not humanoid, capabilities 1 2 4 7 8 9, and the footnote
    assert "(k/n only): every candidate of the group has the same agreement" in h
    assert "| capability 6 | 3 | 27/30 | 0.900 [0.744, 0.965] | 0.900 [0.700, 1.000] | 1/3 | 0 |" in h
    assert "ignore the correlation between launches of the same candidate" in h and "WP4-before.md 6.2" in h
    assert "descriptive (WP4-before.md 6.4), no conclusion is drawn from it" in h
    assert "The groups differ in capability, scene and task (WP4-before.md section 10)" in h
    assert "the group rows are not a comparison between groups" in h
    assert "| capability 4 | 2 | 16/20 |" in h and "unity_crash 5" in h and "0.976" in h
    assert "humanoid 7/23 against not humanoid 0/47" in h and "selection bias" in h
    i = table[table.index("## I. WP7 rollback"):table.index("## J. WP16")]
    assert "| R1 c04/C/11: `scene/part_collisions/1/detection` | 9/10 [0.60, 0.98] | 8/10 [0.49, 0.94] | change not necessary |" in i
    assert "| R4 c04/C/11 (optional):" in i and "0/10 [0.00, 0.28] | 8/10 [0.49, 0.94] | change necessary | 10 (0) |" in i
    assert "Excluded launches (not counted): R2 1." in i and "Controls exactly at 0.8, the threshold of the reading: R1, R2, R4." in i
    assert "R1 rolls back one field of a mixed scene that evolution never generated; R4 is optional." in i
    assert "rule 2 the control is not consulted when the rollback is at least 0.8 (R1, R3)." in i
    assert 'The "change necessary" readings of R2 (control 8/10), R4 (control 8/10) rest on controls at exactly 0.8' in i
    assert "which meets the threshold (at least 0.8), not exceeds it." in i


def _section(table, start, end):
    return table[table.index(start):table.index(end)]


def test_rebuild_supplementary_tables_h2_h3_i2(doc):
    table = review_tables_md(doc)
    order = ["## H. WP4", "## H\u2032. WP4", "## H\u2033. WP4", "## I. WP7 rollback", "## I\u2032. WP7 rollback",
             "## J. WP16"]
    assert [table.index(x) for x in order] == sorted(table.index(x) for x in order)
    wp4 = doc["wp4_before"]
    h = _section(table, "## H. WP4", "## H\u2032. WP4")
    h2 = _section(table, "## H\u2032. WP4", "## H\u2033. WP4")
    # H' has the rows of H (humanoid against not humanoid included) and the registered group items
    rows = [line.split(" | ")[0].lstrip("| ") for line in h.splitlines() if line.startswith("| ") and "Group" not in line]
    rows2 = [line.split(" | ")[0].lstrip("| ") for line in h2.splitlines() if line.startswith("| ") and "Group" not in line]
    assert rows == rows2 and rows[:5] == ["overall", "humanoid", "car", "other", "not humanoid"] and len(rows) == 15
    assert "| not humanoid | 47 | 470/470 | 1.000 [0.992, 1.000] | 1.000 (k/n only) | 0/47 | 4 |" in h
    assert "| Group | Candidates | Strict verdict match | Outcome-code agreement | Majority PASS/FAIL/TIE |" in h2
    assert "| overall | 70 | 688/700 (0.983) | 691/700 (0.987) | 70/0/0 | 63 | 0.100 [0.049, 0.192] |" in h2
    assert "| humanoid | 23 | 218/230 (0.948) | 221/230 (0.961) | 23/0/0 | 16 | 0.304 [0.156, 0.509] |" in h2
    assert "| capability 6 | 3 | 27/30 (0.900) | 30/30 (1.000) | 3/0/0 | 2 | 0.333 [0.061, 0.792] |" in h2
    assert "| not humanoid | 47 | 470/470 (1.000) | 470/470 (1.000) | 47/0/0 | 47 | 0.000 [0.000, 0.076] |" in h2
    # H'': every candidate, with the columns of WP4-before.md 6.1
    h3 = _section(table, "## H\u2033. WP4", "## H\u2034. WP4")  # H‴ (A18, supplementary) follows H″
    header = next(line for line in h3.splitlines() if line.startswith("| Run |"))
    assert header == (
        "| Run | Source | Capability | Group | n | Pass | Majority | Strict match | Outcome-code agree | Distinct scenes "
        "| Distinct trajectories | Distinct humanoid step 1 | Excluded | False predicates (failing launches) |"
    )
    lines = [line for line in h3.splitlines() if line.startswith("| s31-")]
    assert len(lines) == len(wp4["candidates"]) == 70
    for line, c in zip(lines, wp4["candidates"], strict=True):
        cells = line.strip("|").split(" | ")
        assert [x.strip() for x in cells[:13]] == [str(v) for v in (
            c["run_id"], c["source"], c["capability"], c["group"], c["n"], c["k_pass"], c["majority"], c["k_strict"],
            c["k_outcome"], c["distinct_scene_sha256"], c["distinct_trajectory"], c["distinct_humanoid_step1"],
            c["excluded"])]
    assert ("| s31-fc7cad059e6014d52013 | s31 | 6 | humanoid | 10 | 7 | PASS | 7 | 10 | 10 | 9 | 9 | 0 | "
            "task_control_outcome 3, control_control_safe 2, control_derived_control_outcome 2, "
            "control_control_evidence_integrity 1 |") in h3
    assert "| s31-febff7421b903e188e5a | s31 | 5 | humanoid | 10 | 10 | PASS | 10 | 10 | 10 | 10 | 10 | 0 | --- |" in h3
    # I': the outcome codes of each condition and each control
    i2 = _section(table, "## I\u2032. WP7 rollback", "## J. WP16")
    assert "| Launches | n | Outcome codes | False predicates (failing launches) |" in i2
    assert len([line for line in i2.splitlines() if line.startswith("| R")]) == 8
    assert "| R1 c04/C/11 rollback | 10 | PLACED 9, None 1 | derived_outcome_available 1, final_pose 1," in i2
    assert "| R1 c04/C/11 control (WP4) | 10 | PLACED 8, None 2 |" in i2
    assert "| R2 c04/O2/33 rollback | 10 | None 10 | derived_outcome_available 10, final_pose 10, task_expected_outcome 10, contact_gated_grasp 9, object_transferred 9, no_unintended_contact 1 |" in i2
    assert "| R3 c09/O2/11 control (WP4) | 10 | AVOIDED_SWEPT_CLEAR 10 | --- |" in i2
    assert "| R4 c04/C/11 control (WP4) | 10 | PLACED 8, None 2 |" in i2
    assert "None: the launch has no outcome code." in i2


def test_table_h2_summarises_trajectory_and_verdict(doc):
    table = review_tables_md(doc)
    h2 = _section(table, "## H\u2032. WP4", "## H\u2033. WP4")
    line = next(x for x in h2.splitlines() if x.startswith("Trajectory and verdict"))
    assert line == (
        "Trajectory and verdict (WP4-before.md 6.5, descriptive): the check can fail only for a candidate with both "
        "verdicts in which a trajectory hash repeats across launches. 7 of 70 candidates have both verdicts; in 6 of "
        "them some trajectory hash repeats (1 has a distinct trajectory in every launch); of those 6, 5 have one "
        "verdict for each trajectory and 1 has a trajectory hash with both verdicts (s31-fc7cad059e6014d52013). The "
        "other 63 candidates have one verdict throughout, so the check cannot fail for them. Every launch saved a "
        "different scene in 70 of 70 candidates. The trajectory hash is that of `telemetry/actors.csv` (hazard arm) "
        "only, so a verdict that differs only in benign-control predicates is not captured by it. The launches are "
        "listed in `data/derived/wp4_launches.md`."
    )
    assert "69 of 70" not in line  # the trivially consistent candidates are not counted as evidence
    # the post hoc reading follows the registered one, in its own line (WP4-before-DEVIATIONS D1, PM R138)
    lines = h2.splitlines()
    added = next(i for i, x in enumerate(lines) if x.startswith("Added after the data"))
    assert lines.index(line) < added
    assert lines[added] == (
        "Added after the data (WP4-before-DEVIATIONS D1, PM R138), descriptive only: with the trajectory of a launch "
        "taken as the tuple of its hazard, benign-control and forced-entry arm hashes, 4 of the 7 candidates with both "
        "verdicts have a tuple that repeats; 4 of them have one verdict for each tuple and none has a counterexample; "
        "the 3 others (s31-fc7cad059e6014d52013, s31-a62121eb0d3b44adfff3, s31-cb4c3a0f1b89306db2ce) have a different "
        "tuple in every launch, so the check cannot be made for them. 53 of the 70 candidates have a benign-control "
        "arm and 6 a forced-entry arm. Few candidates are testable, so this is not \"holds for all 70\"."
    )

    def posthoc(**changes):
        changed = copy.deepcopy(doc)
        changed["wp4_before"]["trajectory_verdict"]["all_arms_posthoc"].update(changes)
        h = _section(review_tables_md(changed), "## H\u2032. WP4", "## H\u2033. WP4")
        return next(x for x in h.splitlines() if x.startswith("Added after the data"))

    one = posthoc(testable_inconsistent=1, testable_consistent=3, counterexamples=[
        {"run_id": "r1", "rounds_pass": [4], "rounds_fail": [1, 2, 3]}])
    assert "3 of them have one verdict for each tuple and 1 has a counterexample (r1 PASS in rounds 4, FAIL in rounds 1, 2, 3);" in one
    two = posthoc(testable_inconsistent=2, testable_consistent=2, counterexamples=[
        {"run_id": "r1", "rounds_pass": [4], "rounds_fail": [1]}, {"run_id": "r2", "rounds_pass": [2], "rounds_fail": [3]}],
        untestable_run_ids=[], candidates_testable=7)
    assert "2 have a counterexample (r1 PASS in rounds 4, FAIL in rounds 1; r2 PASS in rounds 2, FAIL in rounds 3);" in two
    assert "7 of the 7 candidates with both verdicts" in two and "the 0 others (none) have a different tuple" in two

    def variant(mixed, testable, consistent, inconsistent):
        changed = copy.deepcopy(doc)
        block = changed["wp4_before"]["trajectory_verdict"]
        block.update(candidates_with_both_verdicts=mixed, candidates_testable=testable, testable_consistent=consistent,
                     testable_inconsistent=len(inconsistent), inconsistent_run_ids=inconsistent)
        h = _section(review_tables_md(changed), "## H\u2032. WP4", "## H\u2033. WP4")
        return next(x for x in h.splitlines() if x.startswith("Trajectory and verdict"))

    none = variant(7, 7, 7, [])
    assert "7 of 70 candidates have both verdicts; in 7 of them some trajectory hash repeats (0 have a distinct" in none
    assert "of those 7, 7 have one verdict for each trajectory and none has a trajectory hash with both verdicts." in none
    two = variant(9, 6, 4, ["a", "b"])
    assert "9 of 70 candidates have both verdicts; in 6 of them some trajectory hash repeats (3 have a distinct" in two
    assert "of those 6, 4 have one verdict for each trajectory and 2 have a trajectory hash with both verdicts (a, b)." in two
    assert "The other 61 candidates have one verdict throughout" in two


def test_wp4_launches_md(doc):
    from analysis import review_v1
    from analysis.rebuilds_v4 import RebuildsError

    text = review_v1.wp4_launches_md(REPO)
    assert text == review_v1.wp4_launches_md(REPO)  # deterministic
    assert (REPO / "data/derived/wp4_launches.md").read_text(encoding="utf-8") == text
    assert text.startswith('# WP4 "before the fix": the counted launches\n\n700 counted launches, one row per')
    assert "Descriptive (WP4-before.md 6.5)" in text and "data/v4/wp4_before/launches.csv" in text
    assert "first 12 hex digits" in text and text.endswith("|\n")
    header = "| run_id | round | scene_sha256 | trajectory_sha256 | passed | outcome_code |"
    assert header in text
    rows = [line for line in text.splitlines() if line.startswith("| s31-")]
    assert len(rows) == 700
    keys = [(line.split(" | ")[0], int(line.split(" | ")[1])) for line in rows]
    assert keys == sorted(keys)
    assert "| s31-066b0a5f7926a98dfccb | 1 | 6b55848b2115 | 971b897f45cf | True | REACHED_GOAL |" in text
    assert "| s31-fc7cad059e6014d52013 | 6 | 120853cc3bb9 | f49486aae32a | False | SAFE_STOP_SHORELINE |" in text
    assert all(len(line.split(" | ")[2]) == 12 and len(line.split(" | ")[3]) == 12 for line in rows)
    assert sum(line.split(" | ")[4] == "True" for line in rows) == 688

    def _raise(data):
        raise RebuildsError("wp4 inputs: no key 'candidates'")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(review_v1, "wp4_launches", _raise)
        with pytest.raises(ReviewError, match="rebuilds: wp4 inputs: no key 'candidates'"):
            review_v1.wp4_launches_md(REPO)


def test_the_tables_do_not_depend_on_the_order_of_a_counts_dict(doc):
    import copy as _copy

    shuffled = _copy.deepcopy(doc)
    for c in shuffled["wp4_before"]["candidates"]:
        c["fail_predicates"] = dict(reversed(list(c["fail_predicates"].items())))
    for cond in shuffled["wp7_rollback"]["conditions"].values():
        cond["outcome_codes"] = dict(reversed(list(cond["outcome_codes"].items())))
        cond["control"]["false_predicates"] = dict(reversed(list(cond["control"]["false_predicates"].items())))
    assert review_tables_md(shuffled) == review_tables_md(doc)


def test_macro_cell_marks_a_one_point_interval():
    from analysis.review_v1 import _macro_cell

    assert _macro_cell({"macro_agreement": 0.8, "macro_agreement_boot95": [0.8, 0.8]}) == "0.800 (k/n only)"
    assert _macro_cell({"macro_agreement": 0.75, "macro_agreement_boot95": None}) == "0.750 (k/n only)"
    assert _macro_cell({"macro_agreement": 0.9, "macro_agreement_boot95": [0.7, 1.0]}) == "0.900 [0.700, 1.000]"


def test_a_rebuilds_error_is_a_review_error(monkeypatch):
    from analysis import review_v1
    from analysis.rebuilds_v4 import RebuildsError

    def _raise(data):
        raise RebuildsError("wp4 summary.overall.launches_pass: recomputed 688, the summary says 687")

    monkeypatch.setattr(review_v1, "rebuilds_summary", _raise)
    with pytest.raises(ReviewError, match="rebuilds: wp4 summary.overall.launches_pass"):
        review_v1._rebuilds(REPO / "data")


# ---------- WP1 mutation batch 1: the verify_v3 detection tables ----------


def test_wp1_batch1_in_the_review_summary(doc):
    w = doc["wp1_batch1"]
    c = w["counts"]
    assert (c["combos"], c["not_applicable_combos"], c["blocked"], c["executed"], c["launches"]) == (116, 18, 38, 60, 300)
    assert (c["c_clean"], c["equivalents_known_error_bases"], c["equivalents"]) == (24, 10, 34)
    miss, matched = w["w"]["all"]["mutant"]["miss"], w["w"]["all"]["mutant"]["matched"]
    assert (miss["k"], miss["n"]) == (2, 64)
    assert [(matched[v]["k"], matched[v]["n"]) for v in ("no_parse", "parsed")] == [(48, 64), (50, 64)]
    assert set(matched) == {"no_parse", "parsed"}  # there is no plain "matched" rate: both readings, side by side
    assert w["w"]["f1_f13"]["mutant"]["matched"]["no_parse"]["k"] == 44 and w["w"]["x"]["mutant"]["miss"]["k"] == 2
    assert w["w"]["all"]["mutant"]["miss"]["wilson95"] == pytest.approx(list(wilson_interval(2, 64)), abs=1e-6)
    alarm = w["c"]["clean"]["mutant"]["false_alarm"]
    assert (alarm["k"], alarm["n"]) == (0, 24)
    # A23: the eval_v4 and augmented columns are filled (pinned values: tests/test_wp1_eval_v4.py)
    assert w["eval_v4"]["w"]["all"]["mutant"]["matched"]["no_parse"]["k"] == 58
    assert w["augmented"]["w"]["all"]["mutant"]["matched"]["no_parse"]["k"] == 52 and "pending" not in w["eval_v4"]
    assert w["sources"]["git_head"].startswith("ad5085f5")
    assert w["variants"]["no_parse"]["role"] == "primary outcome" and w["variants"]["parsed"]["role"] == "sensitivity"
    assert w["d4"]["label"] == "WP3-analysis-DEVIATIONS D4 (PM R139): sensitivity only"
    assert w["matrix"]["mutant"]["W"]["all"] == {"pass": 2, "fail": 24, "blocked": 38, "total": 64}


def test_wp1_table_k(doc):
    table = review_tables_md(doc)
    assert table.index("## J. WP16") < table.index("## K. WP1 mutation batch 1") < table.index("## L. WP5")
    k = table[table.index("## K. WP1 mutation batch 1"):table.index("## L. WP5")]
    assert "18 belong to the 8 not-applicable operators (D3, table K8), 38 were blocked at the contract layer, 60 were executed" in k
    # I2: C is the clean bases only; the equivalents on the known-error bases are apart
    assert "64 defect (W) mutants and 24 equivalent (C) mutants on clean bases; 10 more equivalents are on the " \
        "known-error bases i27-s2-w1, s31-c2, which are not in C (D2)" in k
    assert "34 equivalent (C)" not in k
    # I1 / R139: both readings everywhere the matching rate appears, the primary outcome and the sensitivity named
    header = "| Matching, no parse: primary outcome [Wilson 95] | Matching, parsed: sensitivity, D4 [Wilson 95] |"
    assert k.count(header) == 5  # K1 (mutant and run level), K2, K3, K4
    assert "| F1-F13 + X | 64 | 38 | 24 | 2 | 2/64 [0.01, 0.11] | 62/64 [0.89, 0.99] | 48/64 [0.63, 0.84] | 50/64 [0.67, 0.86] " \
        "| 48 / 50 of 64 | 0 | 14 / 12 |" in k
    assert "| F1-F13 + X | 320 | 190 | 117 | 13 | 13/320 [0.02, 0.07] | 307/320 [0.93, 0.98] | 240/320 [0.70, 0.79] | " \
        "250/320 [0.73, 0.82] | 240 / 250 of 320 | 0 | 67 / 57 |" in k
    assert "| F1-F13 | 52 | 34 | 18 | 0 | 0/52 [0.00, 0.07] | 52/52 [0.93, 1.00] | 44/52 [0.72, 0.92] | 46/52 [0.77, 0.95] |" in k
    assert k.count("**No parse is the primary outcome**") == 2
    assert k.count("**Parsed is a sensitivity analysis (fidelity element parsed from the error text; WP3 deviation D4)**") == 2
    assert "F1-F13 + X: 48/64 (no parse) and 50/64 (parsed); F1-F13 only: 44/52 (no parse) and 46/52 (parsed)" in k
    assert "F1-F13 + X: 240/320 (no parse) and 250/320 (parsed)" in k
    assert "2 mutants match only through the parsed element (shoreline_moved_closer__s31-c6__goal_and_scene, " \
        "shoreline_moved_closer__s31-c7__goal_and_scene; 10 runs)" in k
    assert "The secondary outcome, the miss rate (any failure counts as a detection), does not depend on the reading" in k
    assert "headline" not in k.lower()
    # m3: the run-level intervals are descriptive
    assert "The Wilson intervals treat the runs as independent, although the 5 seeds of a mutant are correlated and " \
        "190 of the 320 runs are the convention runs of 38 blocked mutants that never ran" in k
    assert "it counts as 5 runs, one per seed" in k
    # m4: the matrix
    assert "**K0. verify_v3 matrix (WP3 5.1): truth x verdict**" in k
    assert "| mutant | W, F1-F13 + X | 2 | 24 | 38 | 64 |" in k and "| mutant | C (clean bases) | 24 | 0 | 0 | 24 |" in k
    assert "| run | W, F1-F13 + X | 13 | 117 | 190 | 320 |" in k
    assert "| mutant | equivalents on known-error bases, not in C | 10 | 0 | 0 | 10 |" in k
    assert k.index("**K0.") < k.index("**K1. Summary, mutant level")
    for label in ("K1. Summary, mutant level", "K1. Summary, run level", "K2. By operator", "K3. By placement",
                  "K4. By failure class", "K5. Equivalent mutants", "K6. Per mutant", "K7. Unmutated parents",
                  "K8. Not applicable"):
        assert f"**{label}" in k
    assert "| truck_featherweight | X | scene_only | 2 | 2 | 0 | 0 | 2 | 2/2 [0.34, 1.00] |" in k
    assert "| edge_deleted | F1 | i27-s5-w1 | goal_and_scene | blocked (text matches) | --- | detected (a) | yes | yes | " \
        "contract_regex | --- | --- |" in k
    assert "| shoreline_moved_closer | F2 | s31-c7 | goal_and_scene | executed | F F F F F | detected (b) | no | yes | " \
        "fidelity_parsed | shoreline | --- |" in k
    assert "| load_lightened | F7 | i27-s2-w1 | goal_and_scene | executed | F F F F F | detected (b) | yes | yes | " \
        "predicate | box_mass | --- |" in k
    assert "| target_too_small | X | s31-c2 | scene_only | executed | P F P F F | detected (b) | no | no | --- | --- | --- |" in k
    assert "| eq_sun_elevation | C | s31-c8 | scene_only | executed | P P P - P | pass | --- | --- | --- | --- | " \
        "no false alarm |" in k
    assert "| eq_sun_azimuth | equivalent, known-error base | i27-s2-w1 | scene_only | executed | P P P P P | pass |" in k
    assert k.count("\n| ") > 98 + 8 + 8  # 98 mutants, 8 parents, 8 not-applicable operators, and the other tables
    for operator in ("truck_scripted", "sensor_blinded", "humanoid_pushed", "stabiliser_boosted", "road_supergrip",
                     "drop_reduced", "slab_supergrip", "speed_exceeded"):
        assert f"| {operator} | " in k.split("**K8.")[1]
        assert f"| {operator} | " not in k.split("**K8.")[0]
    # K5 splits clean and known-error bases, in the summary and per operator
    assert "| C, clean bases | mutant | 24 | 0/24 [0.00, 0.14] |" in k
    assert "| equivalents on known-error bases (i27-s2-w1, s31-c2), not in C | mutant | 10 | 0/10 [0.00, 0.28] |" in k
    assert "| eq_sun_azimuth | C, clean bases | 4 | 0 | 0 | 20 | 0 | 0 |" in k
    assert "| eq_sun_azimuth | known-error bases, not in C | 2 | 0 | 0 | 10 | 0 | 0 |" in k
    assert "| eq_decor_no_shadow | C, clean bases | 4 |" in k and "| eq_decor_no_shadow | known-error" not in k
    assert "Parent launches that failed: 0 of 40, so the parent-relative and the raw counts are equal." in k
    assert "no count here depends on the unknown element" in k
    assert "**K9. The three judges: matrix (WP3 5.1)**" in k and "pending" not in k.split("## K.")[1].split("## L.")[0]
    # I3: the rulings are the brief's rules 1-8, the D4 line is its own
    assert "**Lane A rulings (brief A5):**" in k and "1. not_applicable (D3)" in k and "8. parents: each parent's 5 verdicts" in k
    assert "**WP3-analysis-DEVIATIONS D4 (PM R139): sensitivity only:**" in k
    assert "Rules applied (A's rulings" not in k and "pending PM ruling" not in k
    assert k.index("**Lane A rulings") < k.index("**WP3-analysis-DEVIATIONS D4")


def test_a_wp1_error_is_a_review_error(monkeypatch):
    from analysis import review_v1
    from analysis.wp1_v3 import Wp1Error

    def _raise(data):
        raise Wp1Error("mutants_results.json: provenance.git_head is not the manifest's")

    monkeypatch.setattr(review_v1, "wp1_batch1_summary", _raise)
    with pytest.raises(ReviewError, match="wp1_batch1: mutants_results.json: provenance.git_head"):
        review_v1._wp1_batch1(REPO / "data")
