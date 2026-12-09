import copy
import json
from pathlib import Path

import pytest

from analysis import wp10
from analysis.wp10_t9 import (
    CONVENTION,
    NO_SELECTION,
    NOT_SCORED,
    NULL,
    OTHER_EXECUTION,
    REGISTERED_BY_GROUP,
    T9_GROUPS,
    WpT9Error,
    _members,
    eval_v4_gaps,
    flips_by_group,
    group_flips,
    outside_groups,
    per_run,
    reproduce,
    scored_rows,
    t9_interval,
    t9_supplementary_summary,
    wp10_t9_tables_md,
)

REPO = Path(__file__).resolve().parent.parent
LOW, HIGH, BASE = 100, 400, 310  # cm


@pytest.fixture(scope="module")
def summary():
    return t9_supplementary_summary(REPO / "data")


# ---------- the reproduction and the result on the real data ----------


def test_reproduction_gives_exactly_the_registered_flip_points(summary):
    rep = summary["reproduction"]
    assert rep["flip_points_m"] == [2.94, 3.75, 3.78] == sorted(wp10.G_OLD_RUN_T9_FLIPS)
    assert {g: [f["at_m"] for f in e["flips"]] for g, e in rep["by_group"].items()} == {
        "stage31/cap6/hazard-stop": [2.94], "stage31/cap5/hazard-stop": [3.75], "site/cap5/hazard-stop": [3.78],
    }
    assert rep["in_intervals"] == {"2.5–3.1 m": [2.94], "3.1–4 m": [3.75, 3.78]}
    assert rep["outside_reported_intervals"] == [] and rep["any_unsafe_changes"] == {}
    assert rep["matches_registered"] is True
    # cap 6 is majority SAFE_MARGINAL at the baseline and SAFE below 2.94; cap 5 SAFE up to its flip
    cap6 = rep["by_group"]["stage31/cap6/hazard-stop"]
    assert (cap6["majority_at_baseline"], cap6["flips"][0]["majority_before"]) == ("SAFE_MARGINAL", "SAFE")
    assert cap6["flips"][0]["runs"] == ["s31-1d7fcf49d9b8d5d08d8a"]  # any_part_gap_m 2.93222
    assert cap6["critical_values"]["below"] == {"status": "changes", "value": "2.93", "counts": {"majority": "SAFE"}}
    assert rep["by_group"]["site/cap5/hazard-stop"]["critical_values"]["above"]["value"] == "3.78"


def test_wp10_registered_default_is_unchanged():
    assert wp10.G_OLD_RUN_T9_FLIPS == (2.94, 3.75, 3.78)


def test_supplementary_flip_points_from_eval_v4(summary):
    sup = summary["supplementary"]
    assert sup["flip_points_m"] == [2.75, 3.59, 3.61]
    assert {g: [f["at_m"] for f in e["flips"]] for g, e in sup["by_group"].items()} == {
        "stage31/cap6/hazard-stop": [2.75], "stage31/cap5/hazard-stop": [3.59], "site/cap5/hazard-stop": [3.61],
    }
    assert sup["in_intervals"] == {"2.5–3.1 m": [2.75], "3.1–4 m": [3.59, 3.61]}
    assert sup["outside_reported_intervals"] == [] and sup["not_measured"] == []
    assert {g: e["n"] for g, e in sup["by_group"].items()} == {g: e["n"] for g, e in
                                                              summary["reproduction"]["by_group"].items()}
    assert summary["parameter"] == {"key_path": "humanoid_edge.stop_min_m", "tested_range_m": [1.0, 4.0],
                                    "step_m": 0.01, "baseline_m": 3.1, "unsafe_line_m": 1.8}
    assert summary["label"] == wp10.SUPPLEMENTARY
    assert summary["sources"]["eval_v4_version"] == "1.0.0"
    assert summary["sources"]["eval_v4_source_sha256"].startswith("7f73178c")


def test_per_run_differences(summary):
    rows = summary["per_run"]
    assert len(rows) == 21 and {r["group"] for r in rows} == set(T9_GROUPS)
    assert all(r["difference_m"] == pytest.approx(r["eval_v4_gap_m"] - r["grades_any_part_gap_m"], abs=2e-6)
               for r in rows)
    assert all(r["eval_v4_role"] == "selected" and r["same_execution_as_grades"] for r in rows)
    d = summary["differences"]
    assert d["runs_compared"] == 21 and d["runs_left_out"] == 0
    assert all(r["left_out"] is None for r in rows)
    assert d["summary"]["max"] < 0  # eval_v4's surface gap is smaller on every run
    assert [c["run_id"] for c in d["baseline_grade_changes"]] == ["s31-805bffb599cc1ebaa3a2", "s31-0dc46a2d351a990251bc"]


def test_outside_groups_lists_the_five_unselected_cap6_runs(summary):
    outside = summary["supplementary"]["outside_groups"]
    assert [x["run_id"] for x in outside] == [
        "s31-0f29e0760a5cca0f8042", "s31-2e823d012c095684ce6c", "s31-4d4f18cb633e59e2b287",
        "s31-b13f559e5b3e2cbeb51a", "s31-f8183217b89c135f8285"]
    for x in outside:
        assert (x["capability"], x["record_status"], x["selected_execution"], x["selected_verify_v3_outcome"]) == (
            6, "failed", None, None)
        assert (x["eval_v4_role"], x["eval_v4_exec_index"], x["reason"]) == ("gen0", 0, NO_SELECTION)
        assert 0.94 < x["eval_v4_gap_m"] < 1.27
    text = "\n".join(wp10_t9_tables_md(summary))
    assert "in no group (no grades.json row, as in G's computation; not added): 5: s31-0f29e0760a5cca0f8042" in text
    assert "eval_v4 gaps 0.948-1.268 m" in text


def test_rule_text_states_the_two_conventions(summary):
    assert CONVENTION in summary["rule"]
    assert "2.93 reproduced, 2.74 supplementary" in summary["rule"]
    cap6 = summary["supplementary"]["by_group"]["stage31/cap6/hazard-stop"]
    assert (cap6["critical_values"]["below"]["value"], cap6["flips"][0]["at_m"]) == ("2.74", 2.75)
    assert CONVENTION in "\n".join(wp10_t9_tables_md(summary))


def test_outside_groups_on_synthetic_records():
    records = {
        "in": {"capability": 5, "selection": {"execution_index": 0}},
        "nosel": {"capability": 6, "status": "failed", "outcome_code": "X", "selection": None},
        "other": {"capability": 5, "status": "passed", "selection": {"execution_index": 1},
                  "executions": [{}, {"verification": {"outcome_code": "SAFE_STOP_PERSON"}}]},
        "cap8": {"capability": 8, "selection": None},
    }
    scored = {r: _row(r, "gen0", 0, "2.0") for r in records}
    out = outside_groups(records, scored, {"g": [("in", "hazard")]})
    assert [(x["run_id"], x["reason"].split(",")[0]) for x in out] == [
        ("nosel", NO_SELECTION.split(",")[0]), ("other", "the selected execution's verify_v3 outcome is SAFE_STOP_PERSON")]
    graded = dict(records, bad={"capability": 6, "selection": {"execution_index": 0},
                                "executions": [{"verification": {"outcome_code": "SAFE_STOP_CLIFF"}}]})
    with pytest.raises(WpT9Error, match="would grade it"):
        outside_groups(graded, {**scored, "bad": _row("bad", "selected", 0, "3.0")}, {"g": [("in", "hazard")]})
    with pytest.raises(WpT9Error, match="no record"):
        outside_groups({}, {"x": _row("x", "gen0", 0)}, {})


def test_table_q(summary):
    text = "\n".join(wp10_t9_tables_md(summary))
    assert "## Q. WP10 T9" in text and "not registered; supplementary" in text
    assert "| stage31/cap6/hazard-stop | 3 / 3 | 2.94 m (SAFE -> SAFE_MARGINAL) | 2.75 m (SAFE -> SAFE_MARGINAL) |" in text
    assert "2.5–3.1 m: 2.75; 3.1–4 m: 3.59, 3.61" in text


def test_reproduction_refuses_other_gaps():
    grades = json.loads((REPO / "data/safety_v1/grades.json").read_text())
    members = _members(grades)
    assert reproduce(grades, members, LOW, HIGH, BASE, 1.8)["matches_registered"]
    changed = copy.deepcopy(grades)
    row = next(r for r in changed["rows"] if r["run_id"] == "s31-21feee8dc5a0aa3bf105")
    row["any_part_gap_m"] = 3.76  # still SAFE at 3.1, but the stage31 cap 5 flip moves to 3.77
    with pytest.raises(WpT9Error, match="reproduction"):
        reproduce(changed, members, LOW, HIGH, BASE, 1.8)
    graded = copy.deepcopy(grades)
    next(r for r in graded["rows"] if r["run_id"] == "s31-21feee8dc5a0aa3bf105")["grade"] = "SAFE_MARGINAL"
    with pytest.raises(WpT9Error, match="band"):
        reproduce(graded, members, LOW, HIGH, BASE, 1.8)
    assert REGISTERED_BY_GROUP == {"stage31/cap5/hazard-stop": (3.75,), "site/cap5/hazard-stop": (3.78,),
                                   "stage31/cap6/hazard-stop": (2.94,)}


# ---------- the supplementary computation on synthetic rows ----------


def test_group_flips_one_majority_change():
    entry = group_flips([("a", 2.0), ("b", 2.5), ("c", 3.0)], LOW, HIGH, BASE)
    assert [f["at_m"] for f in entry["flips"]] == [2.51]
    flip = entry["flips"][0]
    assert (flip["previous_m"], flip["majority_before"], flip["majority_after"], flip["runs"]) == (
        2.5, "SAFE", "SAFE_MARGINAL", ["b"])
    assert flip["counts_before"] == {"SAFE": 2, "SAFE_MARGINAL": 1, "UNSAFE": 0}
    assert (entry["majority_at_low"], entry["majority_at_baseline"], entry["majority_at_high"]) == (
        "SAFE", "SAFE_MARGINAL", "SAFE_MARGINAL")
    assert entry["critical_values"]["below"]["value"] == "2.5"
    assert entry["critical_values"]["above"] == {"status": "unchanged within tested range", "tested": ["3.11", "4.0"]}
    assert entry["any_unsafe_changes"] == []


def test_group_flips_tie_is_no_majority_and_both_changes_are_flips():
    entry = group_flips([("a", 2.0), ("b", 3.0)], LOW, HIGH, BASE)
    assert [(f["at_m"], f["majority_before"], f["majority_after"]) for f in entry["flips"]] == [
        (2.01, "SAFE", "no majority"), (3.01, "no majority", "SAFE_MARGINAL")]


def test_group_flips_unsafe_line_and_values_below_it():
    # below the unsafe line band() is SAFE as soon as the gap reaches stop_min_m; UNSAFE only once it is above it
    entry = group_flips([("a", 1.5), ("b", 3.5), ("c", 3.6)], LOW, HIGH, BASE)
    assert [(c["at_m"], c["any_unsafe_before"], c["any_unsafe_after"], c["runs"]) for c in
            entry["any_unsafe_changes"]] == [(1.51, False, True, ["a"])]
    assert [(f["at_m"], f["majority_after"]) for f in entry["flips"]] == [(3.51, "no majority"), (3.61, "SAFE_MARGINAL")]


def test_group_flips_two_runs_at_one_step_and_no_rows():
    entry = group_flips([("a", 3.603), ("b", 3.609), ("c", 3.0), ("d", 3.7), ("e", 3.8)], LOW, HIGH, BASE)
    assert [(f["at_m"], f["runs"]) for f in entry["flips"]] == [(3.61, ["a", "b"])]
    empty = group_flips([], LOW, HIGH, BASE)
    assert empty["n"] == 0 and empty["flips"] == [] and empty["majority_at_baseline"] is None
    with pytest.raises(WpT9Error, match="baseline"):
        group_flips([("a", 2.0)], LOW, 300, BASE)


def test_t9_intervals_include_the_lower_end_only():
    assert [t9_interval(x) for x in (2.5, 2.75, 3.09, 3.1, 3.99, 4.0, 0.9)] == [
        "2.5–3.1 m", "2.5–3.1 m", "2.5–3.1 m", "3.1–4 m", "3.1–4 m", None, None]
    out = flips_by_group({"g1": [("a", 2.0), ("b", 2.5), ("c", 3.0)], "g2": [("d", 3.99)]}, LOW, HIGH, BASE)
    assert out["flip_points_m"] == [2.51, 4.0]
    assert out["in_intervals"] == {"2.5–3.1 m": [2.51], "3.1–4 m": []}
    assert [(p["at_m"], p["group"], p["t9_interval"]) for p in out["outside_reported_intervals"]] == [
        (4.0, "g2", None)]


def _row(run_id, role, idx, hazard="", control=""):
    return {"run_id": run_id, "experiment": "stage31", "role": role, "exec_index": str(idx),
            "safety.hazard.edge_gap_any_collider_m": hazard, "safety.control.edge_gap_any_collider_m": control}


def test_scored_execution_is_selected_or_final_else_gen0():
    runs = [_row("r1", "gen0", 0, "1.0"), _row("r1", "selected", 2, "2.0"),
            _row("r2", "gen0", 0, "1.0"), _row("r2", "final", 3, "3.0"),
            _row("r3", "gen0", 0, "4.0")]
    assert {r: (row["role"], row["exec_index"]) for r, row in scored_rows(runs).items()} == {
        "r1": ("selected", "2"), "r2": ("final", "3"), "r3": ("gen0", "0")}
    with pytest.raises(WpT9Error, match="2 candidate"):
        scored_rows([_row("r1", "selected", 0), _row("r1", "final", 1)])


def test_unmeasured_runs_are_left_out_and_listed():
    members = {"g": [("r1", "hazard"), ("r2", "hazard"), ("r3", "hazard"), ("r4", "control")]}
    runs = [_row("r1", "gen0", 0, "9.9"), _row("r1", "selected", 1, "3.2"),
            _row("r2", "selected", 0, ""),  # null
            _row("r4", "gen0", 0, "5.0", "1.25")]  # control arm reads safety.control.*
    used, left_out, _scored = eval_v4_gaps(members, runs, {"r1": 1, "r2": 0, "r3": 0, "r4": 0})
    assert used == {"g": [("r1", 3.2), ("r4", 1.25)]}
    assert [(x["run_id"], x["reason"]) for x in left_out] == [("r2", NULL), ("r3", NOT_SCORED)]
    entry = flips_by_group(used, LOW, HIGH, BASE)["by_group"]["g"]
    assert entry["n"] == 2
    with pytest.raises(WpT9Error, match="not a number"):
        eval_v4_gaps({"g": [("r1", "hazard")]}, [_row("r1", "gen0", 0, "abc")], {"r1": 0})


def test_a_run_scored_on_another_execution_is_left_out():
    members = {"g": [("r1", "hazard"), ("r2", "hazard"), ("r3", "hazard")]}
    runs = [_row("r1", "gen0", 0, "3.0"), _row("r1", "final", 2, "3.2"),  # grades.json graded execution 1
            _row("r2", "selected", 1, "3.5"), _row("r3", "gen0", 0, "3.6")]  # r3: grades.json graded none
    used, left_out, scored = eval_v4_gaps(members, runs, {"r1": 1, "r2": 1, "r3": None})
    assert used == {"g": [("r2", 3.5)]}
    assert [(x["run_id"], x["reason"], x["exec_index"], x["graded_exec_index"]) for x in left_out] == [
        ("r1", OTHER_EXECUTION, 2, 1), ("r3", OTHER_EXECUTION, 0, None)]
    grades = {"rows": [{"group": "g", "run_id": r, "any_part_gap_m": 3.4} for r in ("r1", "r2", "r3")]}
    rows = per_run(grades, members, scored, {"r1": 1, "r2": 1, "r3": None}, left_out, 3.1, 1.8)
    by_run = {r["run_id"]: r for r in rows}
    assert by_run["r1"]["left_out"] == OTHER_EXECUTION and by_run["r1"]["difference_m"] is None
    assert by_run["r1"]["eval_v4_gap_m"] == 3.2 and by_run["r1"]["same_execution_as_grades"] is False
    assert by_run["r1"]["grade_at_baseline_eval_v4"] is None
    assert by_run["r2"]["left_out"] is None and by_run["r2"]["difference_m"] == pytest.approx(0.1)


# ---------- the helper for wp10 ----------


def test_wp10_reads_the_supplementary_points(summary):
    review = {"wp10_t9_supplementary": summary}
    assert wp10.t9_flip_points_from_review(review) == (2.75, 3.59, 3.61)
    for broken in (
        {},
        {"wp10_t9_supplementary": {**summary, "label": "registered"}},
        {"wp10_t9_supplementary": {**summary, "reproduction": {**summary["reproduction"], "flip_points_m": [2.94]}}},
        {"wp10_t9_supplementary": {**summary, "supplementary": {"flip_points_m": []}}},
        {"wp10_t9_supplementary": {**summary, "supplementary": {"flip_points_m": ["2.75"]}}},
    ):
        with pytest.raises(wp10.Wp10Error):
            wp10.t9_flip_points_from_review(broken)


def test_wp10_summary_takes_the_points_as_supplementary_only(summary):
    """The points go in through t9_flip_points_supplementary; the registered output keeps G's."""
    points = wp10.t9_flip_points_from_review({"wp10_t9_supplementary": summary})
    t9 = wp10.THRESHOLDS["T9"]
    by_option = wp10._conclusion_by_option("T9", dict.fromkeys([o.text for o in t9["options"]], 0), {}, points)
    assert by_option["2.5–3.1 m"]["flip_points_in_interval"] == [2.75]
    assert by_option["3.1–4 m"]["flip_points_in_interval"] == [3.59, 3.61]
