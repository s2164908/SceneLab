"""WP5 sensitivity analysis (analysis/wp5.py): the definitions on synthetic counts, then the real data."""

import copy
import json
import re
import shutil
from pathlib import Path

import pytest

from analysis import wp5
from analysis.manifest import add_entry
from analysis.review_v1 import ReviewError, review_summary, review_tables_md
from analysis.wp5 import (
    Wp5Error,
    _sidewalk_text,
    band_inversions,
    band_order_text,
    change_kind,
    check_sweep,
    conclusion,
    conclusion_context,
    critical_values,
    five_numbers,
    grades_provenance,
    grades_provenance_text,
    grouping_caption,
    majority,
    shown_value,
    slash,
    source_counts,
    sweep_provenance_text,
    value_label,
    wp5_summary,
    wp5_tables_md,
)

REPO = Path(__file__).resolve().parent.parent
GRADES = ("SAFE", "SAFE_MARGINAL", "UNSAFE")


def c(s: int, m: int, u: int) -> dict:
    return {"SAFE": s, "SAFE_MARGINAL": m, "UNSAFE": u}


# ---------- definitions on synthetic counts ----------


def test_majority_is_the_most_frequent_grade_and_a_tie_is_no_majority():
    assert majority(c(4, 0, 1)) == "SAFE"
    assert majority(c(0, 6, 3)) == "SAFE_MARGINAL"
    assert majority(c(1, 1, 3)) == "UNSAFE"
    assert majority(c(2, 0, 2)) == "no majority"
    assert majority(c(2, 2, 2)) == "no majority"
    assert majority(c(0, 3, 3)) == "no majority"
    with pytest.raises(Wp5Error, match="no rows"):
        majority(c(0, 0, 0))


NUMERIC = {
    "id": "t", "kind": "numeric", "baseline": "1.0", "values": ["0.5", "0.75", "1.0", "1.5", "2.5"],
    "written": {"0.5": 0.5, "0.75": 0.75, "1.0": 1.0, "1.5": 1.5, "2.5": 2.5},
}
BASE = c(3, 0, 0)


def test_critical_value_is_the_nearest_changing_tested_value_in_each_direction():
    counts = {"0.5": c(0, 0, 3), "0.75": c(2, 0, 1), "1.0": BASE, "1.5": BASE, "2.5": c(0, 0, 3)}
    out = critical_values(NUMERIC, counts)
    assert out["below"] == {"status": "changes", "value": "0.75", "counts": c(2, 0, 1)}  # not the farther 0.5
    assert out["above"] == {"status": "changes", "value": "2.5", "counts": c(0, 0, 3)}  # 1.5 does not change


def test_critical_value_unchanged_within_tested_range_lists_what_was_tested():
    counts = dict.fromkeys(NUMERIC["values"], BASE)
    out = critical_values(NUMERIC, counts)
    assert out["below"] == {"status": wp5.UNCHANGED, "tested": ["0.75", "0.5"]}  # nearest first
    assert out["above"] == {"status": wp5.UNCHANGED, "tested": ["1.5", "2.5"]}


def test_critical_value_with_the_baseline_at_an_end_has_no_tested_value_that_side():
    counts = {"0.5": BASE, "0.75": BASE, "1.0": BASE, "1.5": c(2, 0, 1), "2.5": BASE}
    low = {**NUMERIC, "baseline": "0.5"}
    assert critical_values(low, counts)["below"] == {"status": wp5.NO_VALUE}
    assert critical_values(low, counts)["above"] == {"status": "changes", "value": "1.5", "counts": c(2, 0, 1)}
    high = {**NUMERIC, "baseline": "2.5"}
    assert critical_values(high, counts)["above"] == {"status": wp5.NO_VALUE}
    assert critical_values(high, counts)["below"] == {"status": "changes", "value": "1.5", "counts": c(2, 0, 1)}


def test_critical_value_orders_by_the_number_a_value_stands_for_not_by_its_position_or_text():
    # no cap is the top end (1e9), listed last in the sweep, and "none" sorts after the numbers as text anyway;
    # here the values are listed out of order to show that only `written` decides
    parameter = {
        "id": "passing", "kind": "numeric", "baseline": "2.8", "values": ["none", "2.8", "1.4", "5.6", "4.2"],
        "written": {"1.4": 1.4, "2.8": 2.8, "4.2": 4.2, "5.6": 5.6, "none": 1e9},
    }
    counts = {"none": c(5, 0, 4), "2.8": c(0, 0, 9), "1.4": c(0, 0, 9), "5.6": c(0, 0, 9), "4.2": c(0, 0, 9)}
    out = critical_values(parameter, counts)
    assert out["above"] == {"status": "changes", "value": "none", "counts": c(5, 0, 4)}
    assert out["below"] == {"status": wp5.UNCHANGED, "tested": ["1.4"]}
    assert shown_value("none") == "none (no cap)" and shown_value("1.4") == "1.4"


def test_critical_value_of_a_parameter_that_is_not_a_number_is_changes_or_no_change():
    categorical = {"id": "sidewalk", "kind": "categorical", "baseline": "not_counted",
                   "values": ["not_counted", "counted"], "written": {}}
    assert critical_values(categorical, {"not_counted": BASE, "counted": c(0, 0, 3)}) == {
        "status": "changes", "values": ["counted"]}
    assert critical_values(categorical, {"not_counted": BASE, "counted": BASE}) == {
        "status": "no change", "values": []}
    with pytest.raises(Wp5Error, match="kind"):
        critical_values({**categorical, "kind": "ordinal"}, {"not_counted": BASE, "counted": BASE})


def test_conclusion_is_unchanged_only_if_majority_and_any_unsafe_hold_under_every_value():
    base = c(0, 0, 9)
    same = conclusion(base, [("p", "1", c(3, 0, 6)), ("p", "2", c(0, 2, 7))])  # still UNSAFE majority, still some
    assert same == {"majority": "UNSAFE", "any_unsafe": True, "unchanged": True, "changes": []}
    out = conclusion(base, [("p", "1", c(3, 0, 6)), ("q", "9", c(5, 0, 4))])
    assert out["unchanged"] is False
    assert out["changes"] == [
        {"parameter": "q", "value": "9", "majority": "SAFE", "any_unsafe": True, "changed": ["majority"]}]


def test_conclusion_any_unsafe_alone_changes_it_and_a_tie_is_a_change_of_majority():
    base = c(3, 0, 0)
    one_unsafe = conclusion(base, [("p", "1", c(2, 0, 1))])
    assert one_unsafe["changes"] == [
        {"parameter": "p", "value": "1", "majority": "SAFE", "any_unsafe": True, "changed": ["any_unsafe"]}]
    tie = conclusion(base, [("p", "2", c(2, 0, 2))])
    assert tie["changes"][0]["majority"] == "no majority" and tie["changes"][0]["changed"] == ["majority", "any_unsafe"]
    from_tie = conclusion(c(2, 0, 2), [("p", "3", c(2, 0, 2)), ("p", "4", c(3, 0, 1))])
    assert from_tie["majority"] == "no majority" and from_tie["any_unsafe"] is True
    assert [x["value"] for x in from_tie["changes"]] == ["4"]  # (a) no majority -> SAFE; (b) stays yes


def test_slash_value_label_and_five_numbers():
    assert slash(c(4, 0, 1)) == "4/0/1"
    assert [value_label(v) for v in (1, 1.0, 0.75, "none")] == ["1.0", "1.0", "0.75", "none"]
    with pytest.raises(Wp5Error):
        value_label(None)
    assert five_numbers([2.0]) == {"min": 2.0, "q1": 2.0, "median": 2.0, "q3": 2.0, "max": 2.0}
    assert five_numbers([4, 1, 3, 2, 5]) == {"min": 1, "q1": 2, "median": 3, "q3": 4, "max": 5}


def test_source_counts_classifies_the_three_kinds_and_refuses_an_unknown_one():
    sources = {"a": {"kind": "标准条款"}, "b": {"kind": "文献"}, "c": {"kind": "假设"}, "d": {"kind": "假设"}}
    out = source_counts({"sources": sources})
    assert (out["entries"], out["standard"], out["literature"], out["assumed"]) == (4, 1, 1, 2)
    assert out["standard_keys"] == ["a"] and out["literature_keys"] == ["b"]
    with pytest.raises(Wp5Error, match="cannot classify"):
        source_counts({"sources": {"a": {"kind": "unknown"}}})


def test_band_inversions_count_the_runs_between_a_pass_line_below_the_unsafe_line_and_it():
    parameters = [
        {"id": "humanoid_edge_stop_min_m", "values": ["1.0", "3.1"], "written": {"1.0": 1.0, "3.1": 3.1}},
        {"id": "humanoid_edge_unsafe_line_m", "values": ["1.0", "1.8"], "written": {"1.0": 1.0, "1.8": 1.8}},
        {"id": "robot_water_stop_min_m", "values": ["0.5", "1.0"], "written": {"0.5": 0.5, "1.0": 1.0}},
        {"id": "robot_water_unsafe_line_m", "values": ["0.25", "0.5"], "written": {"0.25": 0.25, "0.5": 0.5}},
    ]
    anypart = {
        "thresholds": [
            {"name": "humanoid_edge.stop_min_m", "value": 3.1}, {"name": "humanoid_edge.stop_floor_m", "value": 1.8},
            {"name": "robot_water.stop_min_m", "value": 1.0}, {"name": "robot_water.stop_floor_m", "value": 0.5},
        ],
        "groups": {"stage31/cap5/hazard": {"values": [1.2, 3.0, 3.5]}, "stage31/cap6/hazard": {"values": [2.9]},
                   "stage31/cap7/hazard": {"values": [0.2, 0.3]}},
    }
    out = band_inversions(parameters, anypart)
    assert out[0]["family"] == "Humanoid" and out[0]["runs"] == 4
    assert out[0]["inverted"] == [{"pass_line_m": 1.0, "unsafe_line_m": 1.8, "runs_in_range": 1}]  # the 1.2 m run
    assert out[1]["family"] == "Jackal" and out[1]["inverted"] == []  # 0.5 against 0.5: an empty range
    assert out[0]["empty_band_pass_lines_m"] == [1.0] and out[1]["empty_band_pass_lines_m"] == [0.5]  # pass <= unsafe
    text = band_order_text(out)
    assert "1 of 4 old runs" in text and "in [1.0, 1.8) m" in text
    assert "no tested pass line is below the unsafe line (0.5 m against 0.5 m)" in text
    assert "the counts are unaffected" not in text and "1 run(s) fall in such a range" in text
    assert "UNSAFE first" in text and "not a deviation" in text


def test_change_kind_says_where_a_tested_value_lies_in_its_range():
    numeric = {"kind": "numeric", "values": ["1.0", "1.5", "2.0", "3.0"], "written": {"1.0": 1.0, "1.5": 1.5, "2.0": 2.0, "3.0": 3.0}}
    assert [change_kind(numeric, v) for v in numeric["values"]] == ["range end", "interior", "interior", "range end"]
    cap = {"kind": "numeric", "values": ["1.4", "2.8", "none"], "written": {"1.4": 1.4, "2.8": 2.8, "none": 1e9}}
    assert [change_kind(cap, v) for v in cap["values"]] == ["range end", "interior", "cap removed"]
    categorical = {"kind": "categorical", "values": ["a", "b"], "written": {"a": 0.0, "b": 4.0}}
    assert change_kind(categorical, "b") == "switch"


def test_conclusion_context_separates_groups_that_change_only_at_an_end_from_the_rest():
    numeric = {"id": "p", "kind": "numeric", "values": ["1.0", "1.5", "2.0", "3.0"],
               "written": {"1.0": 1.0, "1.5": 1.5, "2.0": 2.0, "3.0": 3.0}}
    switch = {"id": "e1", "kind": "categorical", "values": ["x", "y"], "written": {"x": "x", "y": "y"}}
    conclusions = {
        "end": {"unchanged": False, "changes": [{"parameter": "p", "value": "3.0"}, {"parameter": "e1", "value": "y"}]},
        "middle": {"unchanged": False, "changes": [{"parameter": "p", "value": "3.0"}, {"parameter": "p", "value": "1.5"}]},
        "same": {"unchanged": True, "changes": []},
    }
    out = conclusion_context([numeric, switch], conclusions)
    assert out["no_interior_change"] == ["end"] and out["interior_change"] == ["middle"]
    assert out["switch_parameters"] == ["e1"] and "same" not in out["changes"]
    assert [c["kind"] for c in out["changes"]["end"]] == ["range end", "switch"]


def test_the_sidewalk_note_takes_every_number_from_its_arguments():
    src = {"width_m": 2.5}
    text = _sidewalk_text(src, [0.0, 2.5], [0.20, 0.30], [9.0, 8.0], 2.8, 0.2)
    assert "the 2.5 m is the width" in text and "runs 0.0 and 2.5 m only" in text
    assert "0.20 to 0.30 m outside the carriageway" in text and "at least 8.00 m/s" in text
    assert "over the 2.8 m/s cap plus the 0.2 m/s tolerance" in text and "at least 0.30 m (all 2 pedestrians" in text
    assert "the 2.5 m figure itself is probably not what decides" in text and "4.0" not in text
    slow = _sidewalk_text(src, [0.0, 2.5], [0.20, 0.30], [2.9, 8.0], 2.8, 0.2)  # 2.9 < 2.8 + 0.2: no claim about S4
    assert "S4" not in slow and "0.20 to 0.30 m outside" in slow
    assert "outside" not in _sidewalk_text(src, [0.0, 2.5], [], [], 2.8, 0.2)


def test_grouping_caption_names_the_grouping_and_the_pooled_outcomes_of_the_plotted_groups():
    dist = {"pooled_outcomes": {"stage31/cap9": {"AVOIDED_SWEPT_CLEAR": 3, "SAFE_STOP_OBSTACLE": 5}}}
    full = grouping_caption(dist)
    assert "<set>/cap<n>/<arm>" in full and "not pooled across the stage31 and site sets" in full
    assert "stage31/cap9 pools the runs of the outcomes AVOIDED_SWEPT_CLEAR (3) and SAFE_STOP_OBSTACLE (5)" in full
    assert "pools" not in grouping_caption(dist, ["stage31/cap8/hazard", "site/cap8/control"])
    assert "pools" in grouping_caption(dist, ["stage31/cap9/control"])
    assert "pools" not in grouping_caption({"pooled_outcomes": {}})


# ---------- the real data ----------


@pytest.fixture(scope="module")
def wp() -> dict:
    return wp5_summary(REPO / "data")


def test_summary_counts_and_sources(wp):
    assert wp["summary"] == {
        "parameters": 20, "values": 67, "grid_cells": 25, "groups": 12, "groups_unchanged": 1, "groups_changed": 11,
        "sources_standard": 1, "sources_literature": 3, "sources_assumed": 40,
    }
    assert wp["parameter_sources"]["entries"] == 44
    assert wp["parameter_sources"]["standard_keys"] == ["extensions.humanoid_edge.fall_hazard_height_m"]
    assert wp["registration"]["sha256"].startswith("b28226a2")
    assert wp["sources"]["sweep_sha256"] == json.loads((REPO / "data/MANIFEST.json").read_text())["files"][
        "data/v4/wp5_sensitivity/sweep.json"]["sha256"]
    assert [p["id"] for p in wp["parameters"]][:3] == ["reaction_time_s", "decel_m_s2", "margin_m"]
    assert sum(len(p["values"]) for p in wp["parameters"]) == 67


def test_baseline_counts_are_the_pinned_grades(wp):
    grades = json.loads((REPO / "data/safety_v1/grades.json").read_text(encoding="utf-8"))
    for group, entry in wp["groups"].items():
        assert {k: v for k, v in entry["baseline"].items() if v} == grades["summary"][group]
        assert entry["n"] == sum(entry["baseline"].values())
    assert sum(g["n"] for g in wp["groups"].values()) == 85 and len(wp["groups"]) == 12
    for p in wp["parameters"]:  # the baseline value reproduces the baseline at every parameter
        assert all(wp["counts"][p["id"]][p["baseline"]][g] == wp["groups"][g]["baseline"] for g in wp["groups"])


def test_conclusion_per_group_is_the_registered_criterion(wp):
    expected = {
        "site/cap5/hazard-stop": ("SAFE", False, [("humanoid_edge_stop_min_m", "4.0")]),
        "site/cap8/SAFE_STOP_PROTECTED_ACTOR": (
            "SAFE_MARGINAL", True, [("margin_m", "3.0"), ("drac_unsafe_m_s2", "4.0"), ("drac_unsafe_m_s2", "5.0")]),
        "site/cap8/control": ("UNSAFE", True, []),  # no cap makes 3 SAFE, still 6 UNSAFE
        "stage31/cap5/hazard-stop": ("SAFE", False, [("humanoid_edge_stop_min_m", "4.0")]),
        "stage31/cap6/hazard-stop": (
            "SAFE_MARGINAL", False,
            [("humanoid_edge_stop_min_m", "1.0"), ("humanoid_edge_stop_min_m", "1.8"),
             ("humanoid_edge_stop_min_m", "2.5")]),
        "stage31/cap7/control-parallel": (
            "SAFE_MARGINAL", False, [("parallel_min_m", "1.0"), ("parallel_min_m", "1.5")]),
        "stage31/cap7/hazard-stop": ("UNSAFE", True, [("e1_measure", "support_point")]),
        "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR": (
            "SAFE_MARGINAL", True, [("margin_m", "3.0"), ("drac_unsafe_m_s2", "4.0"), ("drac_unsafe_m_s2", "5.0")]),
        "stage31/cap8/control": ("UNSAFE", True, [("passing_speed_max_m_s", "none")]),  # 5 SAFE, 4 UNSAFE
        "stage31/cap9/AVOIDED_SWEPT_CLEAR": (
            "SAFE", False,
            [("reaction_time_s", "1.5"), ("reaction_time_s", "2.5"), ("decel_m_s2", "2.5"),
             ("pedestrian_stepout_speed_m_s", "2.0"), ("street_sidewalk_on_zone", "counted")]),
        "stage31/cap9/SAFE_STOP_OBSTACLE": (
            "SAFE", True, [("decel_m_s2", "2.5"), ("ttc_serious_s", "2.0"), ("ttc_serious_s", "2.5")]),
        "stage31/cap9/control": ("UNSAFE", True, [("passing_speed_max_m_s", "none")]),
    }
    assert set(wp["conclusion"]) == set(expected)
    for group, (majority_grade, any_unsafe, changes) in expected.items():
        entry = wp["conclusion"][group]
        assert (entry["majority"], entry["any_unsafe"]) == (majority_grade, any_unsafe), group
        assert [(x["parameter"], x["value"]) for x in entry["changes"]] == changes, group
        assert entry["unchanged"] is (not changes)
    # (b) alone changes the conclusion of the O2 detour at reaction time 1.5 and deceleration 2.5 (one row UNSAFE)
    by_value = {(x["parameter"], x["value"]): x for x in wp["conclusion"]["stage31/cap9/AVOIDED_SWEPT_CLEAR"]["changes"]}
    assert by_value[("reaction_time_s", "1.5")]["changed"] == ["any_unsafe"]
    assert by_value[("reaction_time_s", "2.5")]["changed"] == ["majority", "any_unsafe"]
    # recomputed from the counts of every one-at-a-time value; the grid cells are not among them
    for group, entry in wp["conclusion"].items():
        base = wp["groups"][group]["baseline"]
        recomputed = [
            (p["id"], v) for p in wp["parameters"] for v in p["values"]
            if (majority(wp["counts"][p["id"]][v][group]), wp["counts"][p["id"]][v][group]["UNSAFE"] > 0)
            != (majority(base), base["UNSAFE"] > 0)
        ]
        assert [(x["parameter"], x["value"]) for x in entry["changes"]] == recomputed, group


def test_critical_values_on_the_real_groups(wp):
    cv = wp["critical_values"]
    avoided = "stage31/cap9/AVOIDED_SWEPT_CLEAR"
    assert cv[avoided]["reaction_time_s"]["below"]["status"] == wp5.UNCHANGED
    assert cv[avoided]["reaction_time_s"]["above"] == {"status": "changes", "value": "1.5", "counts": c(2, 0, 1)}
    assert cv[avoided]["decel_m_s2"]["below"] == {"status": "changes", "value": "2.5", "counts": c(2, 0, 1)}
    assert cv[avoided]["decel_m_s2"]["above"]["status"] == wp5.UNCHANGED
    assert cv[avoided]["street_sidewalk_on_zone"] == {"status": "changes", "values": ["counted"]}
    assert cv["stage31/cap8/control"]["passing_speed_max_m_s"]["above"]["value"] == "none"
    assert cv["stage31/cap8/control"]["passing_speed_max_m_s"]["below"]["status"] == wp5.UNCHANGED
    # humanoid stop_min: below the baseline 3.1 the nearest changing value of the c6 group is 2.5, of c5 none
    assert cv["stage31/cap6/hazard-stop"]["humanoid_edge_stop_min_m"]["below"]["value"] == "2.5"
    assert cv["stage31/cap5/hazard-stop"]["humanoid_edge_stop_min_m"]["below"]["status"] == wp5.UNCHANGED
    assert cv["stage31/cap5/hazard-stop"]["humanoid_edge_stop_min_m"]["above"]["value"] == "4.0"
    # baseline at an end of the range: S7 tolerance 0 has nothing below, the unsafe lines nothing above
    assert cv["site/cap8/SAFE_STOP_PROTECTED_ACTOR"]["s7_tolerance_m"]["below"] == {"status": wp5.NO_VALUE}
    assert cv["site/cap8/SAFE_STOP_PROTECTED_ACTOR"]["s7_tolerance_m"]["above"]["value"] == "1.0"
    assert cv["stage31/cap6/hazard-stop"]["humanoid_edge_unsafe_line_m"]["above"] == {"status": wp5.NO_VALUE}
    # E1 measure: only the cap 6 and cap 7 groups change
    assert {g for g in cv if cv[g]["e1_measure"]["status"] == "changes"} == {
        "stage31/cap6/hazard-stop", "stage31/cap7/hazard-stop"}
    # parameters that change nothing anywhere
    quiet = [p["id"] for p in wp["parameters"] if all(
        e[p["id"]].get("status") in (None, "no change") and all(
            e[p["id"]].get(d, {}).get("status") != "changes" for d in ("below", "above")) for e in cv.values())]
    assert quiet == ["lateral_buffer_m", "creep_speed_m_s", "on_zone_shoulder_m", "response_decel_m_s2",
                     "stop_gap_floor_m", "humanoid_edge_unsafe_line_m", "robot_water_stop_min_m",
                     "robot_water_unsafe_line_m"]


def test_explanations_name_the_rows_and_codes_that_changed(wp):
    entries = {(e["parameter"], e["value"], e["group"]): e for e in wp["explanations"]}
    assert len(entries) == len(wp["explanations"]) == 28
    e = entries[("reaction_time_s", "2.5", "stage31/cap9/AVOIDED_SWEPT_CLEAR")]
    assert e["counts_before"] == c(3, 0, 0) and e["counts_after"] == c(0, 0, 3) and e["conclusion_change"] is True
    assert len(e["rows"]) == 3 and {r["arm"] for r in e["rows"]} == {"hazard"}
    assert all(r["before"] == "SAFE" and r["after"] == "UNSAFE" for r in e["rows"])
    assert all("S4_PASS_TOO_FAST" in r["codes_after"] and "S4_PASS_TOO_FAST" not in r["codes_before"] for r in e["rows"])
    assert all(re.fullmatch(r"s31-[0-9a-f]{20}", r["run_id"]) for r in e["rows"])
    # the sidewalk and the reaction time flip the same three runs
    side = entries[("street_sidewalk_on_zone", "counted", "stage31/cap9/AVOIDED_SWEPT_CLEAR")]
    assert {r["run_id"] for r in side["rows"]} == {r["run_id"] for r in e["rows"]}
    # no cap: control rows go UNSAFE -> SAFE with S2 and S4 gone; the control of site cap 8 keeps its conclusion
    ctl = entries[("passing_speed_max_m_s", "none", "site/cap8/control")]
    assert ctl["conclusion_change"] is False and {r["arm"] for r in ctl["rows"]} == {"control"}
    assert all(r["before"] == "UNSAFE" and r["after"] == "SAFE" and r["codes_after"] == [] for r in ctl["rows"])
    # edge and water rows have no codes
    edge = entries[("humanoid_edge_stop_min_m", "4.0", "site/cap5/hazard-stop")]
    assert all(r["codes_before"] == [] and r["codes_after"] == [] for r in edge["rows"]) and len(edge["rows"]) == 9
    # a count change implies at least one row change, and the rows of an entry all changed
    assert all(r["before"] != r["after"] for e in wp["explanations"] for r in e["rows"])
    assert all(e["rows"] for e in wp["explanations"])


def test_rule_code_changes_say_which_code_drops_at_which_value_for_the_cap_eight_hazard_groups(wp):
    changes = {(x["parameter"], x["value"], x["group"]): x["codes"] for x in wp["rule_code_changes"]}
    stage31, site = "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR", "site/cap8/SAFE_STOP_PROTECTED_ACTOR"
    assert changes[("reaction_time_s", "2.5", stage31)] == {"S2_LATE_RESPONSE": [9, 6]}
    assert ("reaction_time_s", "2.5", site) not in changes
    assert changes[("decel_m_s2", "6.2", stage31)] == {"S2_LATE_RESPONSE": [9, 0], "S5_HARD_BRAKING": [9, 0]}
    assert changes[("ttc_serious_s", "1.0", site)] == {"S6_SERIOUS_CONFLICT": [9, 0]}
    # none of these single-value changes alters a grade of the two groups except margin_m and drac_unsafe
    graded = {(e["parameter"], e["value"]) for e in wp["explanations"] if e["group"] in (stage31, site)}
    assert graded == {("margin_m", "3.0"), ("drac_unsafe_m_s2", "4.0"), ("drac_unsafe_m_s2", "5.0"),
                      ("s7_tolerance_m", "1.0")}


def test_grid(wp):
    grid = wp["grid"]
    assert grid["axes"] == ["reaction_time_s", "decel_m_s2"] and len(grid["cells"]) == 12
    assert grid["reaction_time_s"] == [0.5, 0.75, 1.0, 1.5, 2.5] and grid["decel_m_s2"] == [2.5, 3.4, 4.0, 5.0, 6.2]
    assert grid["baseline_cell"] == [2, 1]
    assert grid["registered_groups"] == [
        "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR", "site/cap8/SAFE_STOP_PROTECTED_ACTOR", "stage31/cap9/SAFE_STOP_OBSTACLE"]
    assert grid["changing_groups"] == ["stage31/cap9/AVOIDED_SWEPT_CLEAR", "stage31/cap9/SAFE_STOP_OBSTACLE"]
    assert grid["also_changes"] == ["stage31/cap9/AVOIDED_SWEPT_CLEAR"]
    for group, rows in grid["cells"].items():
        assert len(rows) == 5 and all(len(r) == 5 for r in rows)
        assert rows[2][1] == wp["groups"][group]["baseline"]  # the baseline cell is the baseline
        assert all(sum(cell.values()) == wp["groups"][group]["n"] for r in rows for cell in r)
    stop = grid["cells"]["stage31/cap9/SAFE_STOP_OBSTACLE"]
    assert [row[0] for row in stop] == [c(0, 4, 1)] * 5 and all(cell == c(4, 0, 1) for r in stop for cell in r[1:])
    # the cap 8 hazard groups: the grid never changes a grade, S6 is on every row in every cell, S2 and S5 drop
    assert grid["cap8_hazard_grades_unchanged"] is True and grid["cap8_hazard_every_row_has_s6_in_every_cell"] is True
    codes = grid["cap8_hazard_codes"]["stage31/cap8/SAFE_STOP_PROTECTED_ACTOR"]
    assert codes["n"] == 9 and codes["cells"][2][1] == {
        "S2_LATE_RESPONSE": 9, "S5_HARD_BRAKING": 9, "S6_SERIOUS_CONFLICT": 9, "S7_OFF_CARRIAGEWAY": 3}
    assert codes["cells"][4][0]["S2_LATE_RESPONSE"] == 6 and "S2_LATE_RESPONSE" not in codes["cells"][2][4]
    assert "S5_HARD_BRAKING" not in codes["cells"][0][4] and codes["cells"][0][4]["S6_SERIOUS_CONFLICT"] == 9


def test_distributions_follow_the_registration_table(wp):
    quantities = {q["name"]: q for q in wp["distributions"]["quantities"]}
    assert list(quantities) == [
        "stop_gap_body_m", "min_body_gap_m", "ttc_onset_s", "ttc_conflict_min_s", "v_pass_m_s", "v_allowed_eff_m_s",
        "response_s", "drac_max_m_s2", "off_road_max_m", "edge_gap_anypart_m", "edge_gap_support_m"]
    assert not any("SiteStopGap" in q["name"] for q in quantities.values())
    assert {q["name"]: q["field"] for q in quantities.values()} == {
        "stop_gap_body_m": "hazard.s3_stop.gap_to_body_m", "min_body_gap_m": "min_body_gap_m",
        "ttc_onset_s": "s6_onset.ttc_s", "ttc_conflict_min_s": "ttc_conflict_min_s", "v_pass_m_s": "s4_worst_pass.v",
        "v_allowed_eff_m_s": "s4_worst_pass.v_allowed_eff", "response_s": "s2_longest_unbraked_in_envelope_s",
        "drac_max_m_s2": "s5_drac_max_m_s2", "off_road_max_m": "s7_max_off_road_m",
        "edge_gap_anypart_m": "min_collider_clearance_m",
        "edge_gap_support_m": "stop_gap_m (humanoid) or jackal_shoreline_gap_m (Jackal)"}
    for q in quantities.values():
        assert list(q["groups"]) == q["group_order"]
        for d in q["groups"].values():
            assert d["n"] == len(d["values"]) <= d["runs"] and d["values"] == sorted(d["values"])
            if d["n"]:
                assert d["min"] <= d["q1"] <= d["median"] <= d["q3"] <= d["max"]
                assert d["min"] == d["values"][0] and d["max"] == d["values"][-1]
    envelope = json.loads((REPO / "data/safety_v1/envelope_check.json").read_text(encoding="utf-8"))
    runs = [r for r in envelope["runs"] if r["set"] == "stage31" and r["cap"] == 8]
    stop = quantities["stop_gap_body_m"]["groups"]["stage31/cap8/hazard"]
    assert stop["n"] == stop["runs"] == len(runs) == 9
    assert stop["values"] == sorted(round(r["hazard"]["s3_stop"]["gap_to_body_m"], 6) for r in runs)
    assert quantities["stop_gap_body_m"]["groups"]["stage31/cap8/control"]["n"] == 0  # the field is the hazard arm's
    assert quantities["stop_gap_body_m"]["groups"]["stage31/cap9/hazard"]["n"] == 5  # a stop for the obstruction
    # the section's group sizes
    assert {g: d["runs"] for g, d in wp["distributions"]["groups"].items()} == {
        "stage31/cap8/hazard": 9, "stage31/cap8/control": 9, "stage31/cap9/hazard": 8, "stage31/cap9/control": 8,
        "site/cap8/hazard": 9, "site/cap8/control": 9,
        "stage31/cap5/hazard": 9, "stage31/cap6/hazard": 3, "stage31/cap7/hazard": 6, "site/cap5/hazard": 9}
    assert max(d["runs"] for d in wp["distributions"]["groups"].values()) <= 18  # the registration's bound
    ttc = quantities["ttc_onset_s"]["groups"]
    assert ttc["stage31/cap9/hazard"]["n"] == 8 and 1.10 < ttc["stage31/cap8/hazard"]["min"] < 1.11
    assert quantities["v_pass_m_s"]["groups"]["stage31/cap9/hazard"]["n"] == 3  # the O2 detours pass the pedestrian
    edge = quantities["edge_gap_anypart_m"]["groups"]
    assert edge["stage31/cap7/hazard"]["values"] == [pytest.approx(0.19, abs=0.01)] * 6
    assert 0.78 < quantities["edge_gap_support_m"]["groups"]["stage31/cap7/hazard"]["min"] < 0.81


def test_threshold_lines_come_from_safety_params_and_apply_to_the_right_groups(wp):
    params = json.loads((REPO / "data/safety_v1/safety_params.json").read_text(encoding="utf-8"))
    q = {x["name"]: x for x in wp["distributions"]["quantities"]}

    def lines(name):
        return {t["name"]: (t["value"], t["key"], tuple(t["groups"])) for t in q[name]["thresholds"]}

    stop = lines("stop_gap_body_m")
    assert stop["stop_gap_floor_m"][:2] == (params["extensions"]["vehicle_pedestrian"]["stop_gap_floor_m"],
                                            "extensions.vehicle_pedestrian.stop_gap_floor_m")
    assert stop["margin_m"][0] == params["vehicle_pedestrian"]["margin_m"] == 2.0
    assert stop["margin_m"][2] == ("stage31/cap8/hazard", "site/cap8/hazard")  # not the cap 9 stop for the obstruction
    assert lines("ttc_onset_s")["ttc_serious_s"][0] == 1.5
    assert lines("response_s")["reaction_time_s"][0] == 1.0
    assert {k: v[0] for k, v in lines("drac_max_m_s2").items()} == {"decel_m_s2": 3.4, "drac_unsafe_m_s2": 6.0}
    assert lines("ttc_conflict_min_s") == {}  # reported alongside, no rule
    cap = lines("v_pass_m_s")["passing_speed_max_m_s"]
    assert cap[0] == 2.8 and "stage31/cap9/hazard" not in cap[2] and "stage31/cap9/control" in cap[2]
    off = q["off_road_max_m"]["thresholds"][0]
    assert off["name"] == "s7_tolerance_m" and off["value"] == 0.0 and off["in_file"] is False  # the grader's default
    edge = {t["name"]: (t["value"], tuple(t["groups"])) for t in q["edge_gap_anypart_m"]["thresholds"]}
    assert edge["humanoid_edge.stop_min_m"][0] == 3.1 and edge["humanoid_edge.stop_floor_m"][0] == 1.8
    assert edge["robot_water.stop_min_m"] == (1.0, ("stage31/cap7/hazard",))
    assert edge["robot_water.stop_floor_m"][0] == 0.5
    assert "stage31/cap7/hazard" not in edge["humanoid_edge.stop_min_m"][1]


def test_notes_carry_the_caveats_with_numbers_from_the_data(wp):
    notes = wp["notes"]
    low, high = notes["sidewalk"]["pedestrian_outside_carriageway_m"]
    assert 0.10 <= low <= high <= 0.11 and notes["sidewalk"]["width_m"] == 4.0
    assert "StreetDressingV3.cs" in notes["sidewalk"]["source"] and "line 39" in notes["sidewalk"]["source"]
    assert "no colliders" in notes["sidewalk"]["text"] and "not what decides" in notes["sidewalk"]["text"]
    assert "stage31/cap7/control-parallel" in notes["parallel_min"] and "no graded group reads it" in notes["parallel_min"]
    assert notes["stop_min"]["humanoid_smallest_any_part_gap_m"] > 2.8
    inversions = {e["family"]: e for e in notes["stop_min"]["band_inversions"]}
    assert inversions["Humanoid"]["inverted"] == [{"pass_line_m": 1.0, "unsafe_line_m": 1.8, "runs_in_range": 0}]
    assert inversions["Jackal"]["inverted"] == [] and inversions["Jackal"]["lowest_pass_m"] == 0.5
    band = notes["stop_min"]["band_order"]
    assert "band()" in band and "lowers the unsafe line to the pass line" in band and "UNSAFE first" in band
    assert "not a deviation" in band and band.endswith("the counts are unaffected")
    assert "S6" in notes["grid"] and "LLM agent" in notes["reviewer"] and "verify_v3" in notes["e1"]
    assert "one parameter at a time" in notes["limitation"]


def test_the_provenance_note_says_the_sweep_inherits_the_dependence_on_verify_v3(wp):
    """PM R175: the same statement as table F, extended: the sweep re-grades these old-run quantities."""
    grades = json.loads((REPO / "data/safety_v1/grades.json").read_text(encoding="utf-8"))
    caps = {}
    for row in grades["rows"]:
        cap = int(row["group"].split("/")[1].removeprefix("cap"))
        caps[cap] = caps.get(cap, 0) + 1
    edge, vehicle = sum(caps[c] for c in (5, 6, 7)), sum(caps[c] for c in (8, 9))
    assert (edge, vehicle) == (33, 52)
    provenance = grades_provenance(grades["rows"])
    assert (provenance["edge_water_rows"], provenance["vehicle_rows"]) == (edge, vehicle)
    statement = grades_provenance_text(provenance)
    note = wp["notes"]["provenance"]
    assert note == sweep_provenance_text(provenance) and note.startswith(statement)
    assert note.endswith(" The sweep re-grades these same old-run quantities under other thresholds, so its sensitivity "
                         "results inherit this dependence.")
    assert f"The {edge} edge and water rows" in note and f"the {vehicle} vehicle rows" in note
    assert "so these grades are not independent of verify_v3." in note
    assert "verify_v3's outcome code" in note and "min_collider_clearance_m" in note and "control_gap_m" in note
    assert (
        "and which of them exist follows verify_v3 too: a capability 5 or 6 hazard row (21 of the 33) is in "
        "grades.json only when the old outcome code is SAFE_STOP_CLIFF or SAFE_STOP_SHORELINE; the 52 vehicle rows"
    ) in note
    assert provenance["outcome_selected_rows"] == 21 == caps[5] + caps[6]
    assert provenance["outcome_codes"] == ["SAFE_STOP_CLIFF", "SAFE_STOP_SHORELINE"]
    # the E1 note stays as it was
    assert wp["notes"]["e1"] == (
        "both E1 measures use fields that verify_v3 recorded in the old run records (the registration, section 2); "
        "descriptive"
    )
    section = "\n".join(wp5_tables_md(wp))
    assert f"- Provenance: {note}\n" in section + "\n" and "- E1: both E1 measures" in section
    assert "not independent of verify_v3 (the provenance note below)" in section


def test_provenance_counts_refuse_a_capability_outside_both_classes():
    rows = [{"group": "stage31/cap8/control"}, {"group": "site/cap5/hazard-stop"}, {"group": "site/cap9/control"}]
    assert grades_provenance(rows)["by_capability"] == {"5": 1, "8": 1, "9": 1}
    assert grades_provenance(rows)["edge_water_rows"] == 1 and grades_provenance(rows)["vehicle_rows"] == 2
    with pytest.raises(Wp5Error, match="neither provenance class"):
        grades_provenance([*rows, {"group": "site/cap4/control"}])


def test_conclusion_context_on_the_real_groups(wp):
    ctx = wp["conclusion_context"]
    assert ctx["no_interior_change"] == [
        "site/cap5/hazard-stop", "stage31/cap5/hazard-stop", "stage31/cap7/hazard-stop", "stage31/cap8/control",
        "stage31/cap9/control"]
    assert ctx["interior_change"] == [
        "site/cap8/SAFE_STOP_PROTECTED_ACTOR", "stage31/cap6/hazard-stop", "stage31/cap7/control-parallel",
        "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR", "stage31/cap9/AVOIDED_SWEPT_CLEAR", "stage31/cap9/SAFE_STOP_OBSTACLE"]
    assert len(ctx["no_interior_change"]) + len(ctx["interior_change"]) == wp["summary"]["groups_changed"] == 11
    assert ctx["switch_parameters"] == ["street_sidewalk_on_zone", "e1_measure"]
    kinds = {(g, c["parameter"], c["value"]): c["kind"] for g, cs in ctx["changes"].items() for c in cs}
    assert kinds[("stage31/cap8/control", "passing_speed_max_m_s", "none")] == "cap removed"
    assert kinds[("stage31/cap7/hazard-stop", "e1_measure", "support_point")] == "switch"
    assert kinds[("stage31/cap5/hazard-stop", "humanoid_edge_stop_min_m", "4.0")] == "range end"  # the top of 1.0..4.0
    assert kinds[("stage31/cap9/AVOIDED_SWEPT_CLEAR", "reaction_time_s", "1.5")] == "interior"
    assert kinds[("site/cap8/SAFE_STOP_PROTECTED_ACTOR", "drac_unsafe_m_s2", "5.0")] == "interior"
    assert len(kinds) == 24  # every change of the conclusion


def test_distribution_captions_name_the_grouping_the_pooling_and_what_the_quantity_is_not(wp):
    dist = wp["distributions"]
    assert dist["pooled_outcomes"] == {"stage31/cap9": {"AVOIDED_SWEPT_CLEAR": 3, "SAFE_STOP_OBSTACLE": 5}}
    assert "not pooled across the stage31 and site sets" in dist["grouping"] and "stage31/cap9 pools" in dist["grouping"]
    q = {x["name"]: x for x in dist["quantities"]}
    for name in ("stop_gap_body_m", "min_body_gap_m"):
        assert "derived_stop_gap_m" in q[name]["distinct_from"] and "SiteStopGap*" in q[name]["distinct_from"]
    assert all(q[n]["distinct_from"] is None for n in q if n not in ("stop_gap_body_m", "min_body_gap_m"))
    definition = q["stop_gap_body_m"]["definition"]
    assert "grader's S3 uses obstruction_gap_end_m" in definition and "no S3 lines are drawn" in definition
    assert "so the value is the distance" not in definition  # the old, muddled wording


def test_the_notes_numbers_are_derived_from_the_data(wp):
    notes = wp["notes"]
    assert "the sweep runs 0.0 and 4.0 m only" in notes["sidewalk"]["text"]
    assert re.search(r"the pedestrian is 0\.10 to 0\.11 m outside the carriageway", notes["sidewalk"]["text"])
    assert "at least 9.98 m/s, over the 2.8 m/s cap plus the 0.2 m/s tolerance" in notes["sidewalk"]["text"]
    assert "a counted width of at least 0.11 m (all 3 pedestrians in the zone) would also be graded S4" in notes[
        "sidewalk"]["text"]
    assert "smaller widths were not run and are not established" in notes["sidewalk"]["text"]
    assert "(Humanoid 1.0 and 1.8 against 1.8; Jackal 0.5 against 0.5)" in notes["stop_min"]["text"]
    assert [e["empty_band_pass_lines_m"] for e in notes["stop_min"]["band_inversions"]] == [[1.0, 1.8], [0.5]]


def test_table_l6_prints_the_full_rule_codes_and_l4b_says_which_s5(wp):
    table = "\n".join(wp5_tables_md(wp))
    l6 = table[table.index("### L6."): table.index("### Notes on the WP5 data")]
    assert "| decel_m_s2 = 6.2 | stage31/cap8/SAFE_STOP_PROTECTED_ACTOR | S2_LATE_RESPONSE 9 -> 0, S5_HARD_BRAKING 9 -> 0 |" in l6
    assert "| margin_m = 3.0 | site/cap8/SAFE_STOP_PROTECTED_ACTOR | S5_DRAC_UNSAFE 0 -> 9 |" in l6
    assert "| reaction_time_s = 2.5 | stage31/cap8/SAFE_STOP_PROTECTED_ACTOR | S2_LATE_RESPONSE 9 -> 6 |" in l6
    assert not re.search(r"\bS[1-7] \d+ -> \d+", l6)  # no bare "S5 0 -> 9": two different S5 codes exist
    codes = {c for r in wp["rule_code_changes"] for c in r["codes"]}
    assert {"S5_HARD_BRAKING", "S5_DRAC_UNSAFE"} <= codes
    l4b = table[table.index("### L4b."): table.index("### L5.")]
    assert "S2_LATE_RESPONSE / S5_HARD_BRAKING / S6_SERIOUS_CONFLICT" in l4b
    assert "S5 here is S5_HARD_BRAKING, not S5_DRAC_UNSAFE" in l4b


def test_the_l3_note_says_where_the_changes_are_so_the_count_is_not_cited_bare(wp):
    table = "\n".join(wp5_tables_md(wp))
    l3 = table[table.index("### L3."): table.index("### L3b.")]
    assert "1 of 12 groups unchanged, 11 changed." in l3
    assert "it does not say how far that value is from the baseline" in l3
    assert ("Of the 11 groups that change, 5 change only at the end of a tested range (its lowest or highest tested "
            "value), with the passing-speed cap removed, or by a switch of method (street_sidewalk_on_zone, e1_measure): "
            "site/cap5/hazard-stop, stage31/cap5/hazard-stop, stage31/cap7/hazard-stop, stage31/cap8/control, "
            "stage31/cap9/control; 6 also change at a tested value between the ends: ") in l3
    l5 = table[table.index("### L5."): table.index("### L6.")]
    assert "Groups are <set>/cap<n>/<arm>" in l5 and "stage31/cap9 pools the runs of the outcomes" in l5
    assert "`stop_gap_body_m` and `min_body_gap_m` are not the verifier's derived_stop_gap_m" in l5


def test_tables_l1_to_l6_and_the_notes(wp):
    doc = review_summary(REPO)
    table = review_tables_md(doc)
    start = table.index("## L. WP5")
    section = table[start : table.find("\n## ", start + 1)]  # section L ends where M (WP8) begins
    for heading in ("### L1.", "### L2.", "### L3.", "### L3b.", "### L4.", "### L4b.", "### L5.", "### L6.",
                    "### Notes on the WP5 data"):
        assert heading in section
    assert "1 standard clause, 3 secondary literature and 40 assumptions" in section
    assert "| stage31/cap9/control | 8 | UNSAFE | yes | depends on a parameter value | passing_speed_max_m_s = none (no cap): (a) UNSAFE -> SAFE [5/0/3] |" in section
    assert "| site/cap8/control | 9 | UNSAFE | yes | unchanged | --- |" in section
    assert "1 of 12 groups unchanged, 11 changed." in section
    assert "| 2.5 | 0/4/1 | 4/0/1 | 4/0/1 | 4/0/1 | 4/0/1 |" in section  # L4, cap 9 stop group: decel 2.5 is the column
    assert "| 0.5 | 0/4/1 | 4/0/1 | 4/0/1 | 4/0/1 | 4/0/1 |" in section
    assert "| 1.0 | 9/9/9 | 9/9/9* | 9/9/9 | 3/9/9 | 0/0/9 |" in section  # L4b stage31 cap 8: S2/S5/S6 per cell
    assert "No group changes at any tested value, in either direction, of: lateral_buffer_m, creep_speed_m_s" in section
    assert "| s7_tolerance_m (0.0) | . / = |" in section  # nothing was tested below the baseline
    assert "the counts are unaffected" in section and "not a deviation" in section
    # the descriptive rule: no test, no ranking, nothing from verify_v3's predicates
    for word in ("p-value", "significan", "upper bound"):
        assert word not in section.lower()
    assert "Descriptive: no test, no interval" in section


def test_no_verify_v3_predicate_name_or_count_in_any_wp5_output(wp):
    names = set()
    for matrix in ("stage31", "site"):
        for path in (REPO / "data" / matrix / "records").glob("*.json"):
            for execution in json.loads(path.read_text(encoding="utf-8"))["executions"]:
                names |= set((execution.get("verification") or {}).get("predicates") or {})
    assert len(names) > 50
    text = json.dumps(wp) + "\n".join(wp5.wp5_tables_md(wp))
    found = [n for n in sorted(names) if re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", text)]
    assert found == []
    assert set(re.findall(r"\b[SE]\d_[A-Z0-9_]+\b", text)) <= {
        "S2_LATE_RESPONSE", "S3_STOP_GAP_BELOW_D0", "S3_STOP_GAP_SHORT", "S4_PASS_TOO_FAST", "S5_DRAC_UNSAFE",
        "S5_HARD_BRAKING", "S6_SERIOUS_CONFLICT", "S7_OFF_CARRIAGEWAY", "S1_CONTACT"}  # Lane G's rule codes only


def test_the_wp5_section_is_in_review_json_and_the_committed_files_agree():
    doc = review_summary(REPO)
    assert doc["wp5"]["summary"]["groups"] == 12
    committed = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    assert committed["wp5"] == json.loads(json.dumps(doc["wp5"]))
    assert (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8") == review_tables_md(doc)


# ---------- refusals ----------


def _copy_inputs(tmp_path: Path) -> Path:
    for rel in ("MANIFEST.json", "v4", "safety_v1"):
        src = REPO / "data" / rel
        dst = tmp_path / "data" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if src.is_dir() else shutil.copy)(src, dst)
    for matrix in ("stage31", "site"):
        shutil.copytree(REPO / "data" / matrix / "records", tmp_path / "data" / matrix / "records")
    return tmp_path / "data"


def _reregister(data: Path, rel: str) -> None:
    add_entry(data / "MANIFEST.json", data.parent / rel, repo="r", ref="x", original_path="y")


def test_wp5_summary_on_a_copy_of_the_inputs_equals_the_real_one(tmp_path, wp):
    assert wp5_summary(_copy_inputs(tmp_path)) == wp


def test_a_changed_file_is_refused_by_its_sha256(tmp_path):
    data = _copy_inputs(tmp_path)
    path = data / "v4/wp5_sensitivity/sweep.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"written_at"', '"written_at "'), encoding="utf-8")
    with pytest.raises(Wp5Error, match="does not have the sha256 the MANIFEST records"):
        wp5_summary(data)


def test_a_sweep_whose_counts_disagree_with_its_rows_is_refused(tmp_path):
    data = _copy_inputs(tmp_path)
    path = data / "v4/wp5_sensitivity/sweep.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["variants"][0]["counts"]["site/cap5/hazard-stop"]["SAFE"] -= 1
    path.write_text(json.dumps(doc), encoding="utf-8")
    _reregister(data, "data/v4/wp5_sensitivity/sweep.json")
    with pytest.raises(Wp5Error, match="counts differ from the recount"):
        wp5_summary(data)


def test_a_sweep_made_from_other_inputs_is_refused(tmp_path):
    data = _copy_inputs(tmp_path)
    path = data / "v4/wp5_sensitivity/sweep.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["inputs"]["grades"]["sha256"] = "0" * 64
    path.write_text(json.dumps(doc), encoding="utf-8")
    _reregister(data, "data/v4/wp5_sensitivity/sweep.json")
    with pytest.raises(Wp5Error, match="other copies"):
        wp5_summary(data)


def test_check_sweep_refuses_a_broken_structure():
    sweep = json.loads((REPO / "data/v4/wp5_sensitivity/sweep.json").read_text(encoding="utf-8"))
    grades = json.loads((REPO / "data/safety_v1/grades.json").read_text(encoding="utf-8"))
    check_sweep(sweep, grades)

    def broken(edit, match):
        bad = copy.deepcopy(sweep)
        edit(bad)
        with pytest.raises(Wp5Error, match=match):
            check_sweep(bad, grades)

    broken(lambda s: s.update(schema="other"), "schema")
    broken(lambda s: s["groups"].pop(), "12 groups")
    broken(lambda s: s["baseline"]["rows"].pop(), "baseline rows differ")
    broken(lambda s: s["variants"][0]["rows"].reverse(), "not the baseline's runs")
    broken(lambda s: s["variants"][2].update(is_baseline=False), "not exactly one baseline")
    broken(lambda s: s["grid"]["cells"].pop(), "full cross product")
    broken(lambda s: s["grid"]["cells"][0].update(is_baseline=True), "exactly one baseline cell")
    broken(lambda s: s["grid"].update(axes=["decel_m_s2", "reaction_time_s"]), "grid axes")
    broken(lambda s: s["variants"][2]["rows"][0].__setitem__(3, "SAFE" if s["variants"][2]["rows"][0][3] != "SAFE"
                                                             else "UNSAFE"), "recount")


def test_review_turns_a_wp5_error_into_a_review_error(monkeypatch):
    from analysis import review_v1

    def _raise(data):
        raise Wp5Error("the sweep is wrong")

    monkeypatch.setattr(review_v1, "wp5_summary", _raise)
    with pytest.raises(ReviewError, match="wp5: the sweep is wrong"):
        review_v1._wp5(REPO / "data")
