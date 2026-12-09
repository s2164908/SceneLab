"""A24: Lane B's second batch of paper macros (analysis/paper_batch2.py and the V4-A24 block of paper_numbers.py).

Each macro's value is pinned against the data it is taken from (read here straight from the files under data/, not from
the module), the readings that would differ stop, and the items that are not built stay unbuilt."""

import copy
import csv
import json
import re
import statistics
from pathlib import Path

import pytest

from analysis import paper_batch2 as pb
from analysis.execution import load_records
from analysis.paper_batch2 import PaperBatch2Error
from analysis.paper_numbers import NUMBERS
from analysis.review_v1 import _checked_official
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"


def _read(rel: str):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def _review() -> dict:
    return _read("data/derived/review_v1.json")


def _macros() -> dict[str, str]:
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", generated_block(REPO, "numbers"), flags=re.M))


def _meaning(name: str) -> str:
    return next(n.meaning for n in NUMBERS if n.name == name)


def _batch() -> dict:
    return _review()["paper_batch2"]


# ---------- WP1 ----------


def test_the_operator_counts_are_the_registered_file_and_without_the_not_applicable_ones():
    ops = _read("data/v4/wp1_batch1/wp1_operators.json")["operators"]
    truth = {o["operator_id"]: o["ground_truth"] for o in ops}
    na = {o["operator_id"] for o in _review()["wp1_batch1"]["d3"]["operators"]}
    registered = (sum(t == "wrong" for t in truth.values()), sum(t == "equivalent" for t in truth.values()))
    scored = (sum(t == "wrong" for o, t in truth.items() if o not in na),
              sum(t == "equivalent" for o, t in truth.items() if o not in na))
    assert (len(truth), registered, len(na), scored) == (34, (28, 6), 8, (20, 6))
    assert all(truth[o] == "wrong" for o in na)  # the 8 not-applicable operators are all faulty ones
    macros = _macros()
    assert (macros["WpOneOpsFaulty"], macros["WpOneOpsEquiv"]) == ("28", "6")
    assert (macros["WpOneOpsFaultyScored"], macros["WpOneOpsEquivScored"]) == ("20", "6")
    by_operator = _review()["wp1_batch1"]["by_operator"]  # verify_v3's rows: the scored operators
    assert (sum(v["truth"] == "W" for v in by_operator.values()), sum(v["truth"] == "C" for v in by_operator.values())) == (
        20, 6)
    assert _batch()["wp1_operators"]["not_applicable"]["operators"] == sorted(na)
    for name in ("WpOneOpsFaulty", "WpOneOpsEquiv"):
        assert "registered" in _meaning(name) and "not-applicable" in _meaning(name)
    for name in ("WpOneOpsFaultyScored", "WpOneOpsEquivScored"):
        assert "scored" in _meaning(name) and "WP3 deviation D3" in _meaning(name)


def test_the_seeds_and_the_unmatched_failures_of_f1_f13():
    batch1 = _review()["wp1_batch1"]
    assert batch1["seeds"] == [11, 22, 33, 44, 55] and _macros()["WpOneSeeds"] == "11, 22, 33, 44 and 55"
    mutants = batch1["w"]["f1_f13"]["mutant"]
    # table K1, F1-F13 row: failed but not by a matching failure, no parse (primary) 8, parsed (sensitivity) 6
    assert (mutants["b_unmatched"]["no_parse"], mutants["b_unmatched"]["parsed"]) == (8, 6)
    assert _macros()["WpOneFUnmatched"] == "8"
    # nothing else is unmatched: no blocked mutant is, none is missed, so unmatched = n - matched
    assert mutants["a_unmatched"] == 0 and mutants["miss"]["k"] == 0
    assert mutants["n"] - mutants["matched"]["no_parse"]["k"] == 8
    assert "primary reading" in _meaning("WpOneFUnmatched") and "Unmatched (b)" in _meaning("WpOneFUnmatched")
    assert "| F1-F13 | 52 | 34 | 18 | 0 |" in (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")


def test_the_wp2_check_count_and_the_deck_false_alarms_are_existing_macros():
    ids = _read("data/v4/wp1_eval_v4/eval_v4_check_ids_v2.json")["wp2_membership"]
    assert sum(isinstance(v, list) for v in ids.values()) == 12 and "W2-VIS" not in ids
    macros = _macros()
    assert macros["WpOneWpTwoChecks"] == "12" and "WpTwoCheckCount" not in macros
    classes = _read("data/stage31/classification.json")
    false_alarms = [k for k, v in classes.items() if v == "verifier_false_positive"]
    assert len(false_alarms) == 5 and all(k.startswith("c06/") for k in false_alarms)  # the capability 6 deck cells
    assert macros["ExecVerifierFalsePositive"] == "5" and "DeckFalseAlarmRuns" not in macros
    assert "deck" in (REPO / "data/stage31/classification_sources.md").read_text(encoding="utf-8")


def test_the_hurdle_runs_are_the_capability_3_cells_none_of_which_passed():
    cell = _review()["stage31"]["by_capability"]["3"]
    assert (cell["name"], cell["n"], cell["pass"]) == ("Humanoid hurdle", 9, 0)
    assert _macros()["HurdleRuns"] == "9"


# ---------- WP4, WP7 ----------


def test_the_rebuilds_per_candidate_are_the_rounds_of_the_before_and_the_after_run():
    review = _review()
    before, after = review["wp4_before"], review["wp4_after"]
    assert before["rounds"] == after["rounds"] == 10
    assert before["slots_counted"] == before["overall"]["launches_counted"] == 10 * before["overall"]["candidates"]
    assert after["slots_counted"] == 10 * after["after"]["overall"]["candidates"]
    assert _macros()["WpFourRebuildsPerCandidate"] == "10"


def test_the_wp7_audit_and_rollback_counts():
    review = _review()
    runs = review["wp7_audit"]["runs"]
    assert [(r["key"], "physics_param" in r["classes"]) for r in runs] == [
        ("c04/C/11", True), ("c04/O2/33", False), ("c09/O2/11", False), ("c09/O2/33", False)]
    conditions = review["wp7_rollback"]["conditions"]
    assert {c: (v["reading"], v["optional"]) for c, v in conditions.items()} == {
        "R1": ("change not necessary", False), "R2": ("change necessary", False),
        "R3": ("change not necessary", False), "R4": ("change necessary", True)}
    macros = _macros()
    assert (macros["WpSevenAuditRuns"], macros["WpSevenPhysicsChangedRuns"]) == ("4", "1")
    assert (macros["WpSevenNecessaryCount"], macros["WpSevenNecessaryRegisteredCount"]) == ("2", "1")
    assert "R4" in _meaning("WpSevenNecessaryCount") and "without the optional condition R4" in _meaning(
        "WpSevenNecessaryRegisteredCount")


def test_wp7_counts_use_the_optional_flag_and_stop_without_it():
    review = _review()
    audit, rollback = review["wp7_audit"], copy.deepcopy(review["wp7_rollback"])
    out = pb.wp7_counts(audit, rollback)
    assert (out["necessary"]["all"], out["necessary"]["registered"]) == (2, 1)
    rollback["conditions"]["R4"]["optional"] = False
    assert pb.wp7_counts(audit, rollback)["necessary"]["registered"] == 2
    del rollback["conditions"]["R4"]["optional"]
    with pytest.raises(PaperBatch2Error, match="R4: no reading or no optional flag"):
        pb.wp7_counts(audit, rollback)
    with pytest.raises(PaperBatch2Error, match="n_runs"):
        pb.wp7_counts({**audit, "n_runs": 5}, review["wp7_rollback"])


# ---------- the edge origin bias ----------


def _independent_differences() -> dict[str, list[float]]:
    """Old field minus eval_v4's gap, straight from the records and the CSV (not through the module)."""
    out = {"stage31": [], "site": []}
    gaps = {}
    with (DATA / "v4/eval_v4_dev_v1_0/eval_v4_runs_edge_gap.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["role"] == "selected" and r["safety.hazard.edge_gap_any_collider_m"] != "":
                gaps[r["run_id"]] = float(r["safety.hazard.edge_gap_any_collider_m"])
    for matrix in out:
        official = _checked_official(_read(f"data/{matrix}/readout.json"), load_records(DATA / matrix / "records"), matrix)
        for record in official:
            if record["capability"] != 5 or record["run_id"] not in gaps:
                continue
            index = record["selection"]["execution_index"]
            old = record["executions"][index]["verification"]["metrics"]["min_collider_clearance_m"]
            out[matrix].append(old - gaps[record["run_id"]])
    return out


def test_the_edge_origin_bias_is_the_old_field_minus_the_collider_surface_gap_of_the_18_runs():
    diffs = _independent_differences()
    assert (len(diffs["stage31"]), len(diffs["site"])) == (9, 9)
    both = diffs["stage31"] + diffs["site"]
    assert min(both) > 0  # the old field is the larger in every run
    bias = _batch()["edge_origin_bias"]
    assert bias["old_field_larger_in_every_run"] and bias["pooled"]["n"] == 18
    for stats, values in ((bias["pooled"], both), (bias["groups"]["stage31_c5"], diffs["stage31"]),
                          (bias["groups"]["site_s5"], diffs["site"])):
        assert stats["min_m"] == pytest.approx(min(values), abs=1e-6)
        assert stats["max_m"] == pytest.approx(max(values), abs=1e-6)
        assert stats["median_m"] == pytest.approx(statistics.median(values), abs=1e-6)
    assert (round(min(both), 2), round(max(both), 2), round(statistics.median(both), 2)) == (0.08, 0.19, 0.17)
    macros = _macros()
    assert (macros["EdgeOriginBiasMinM"], macros["EdgeOriginBiasMaxM"], macros["EdgeOriginBiasMedianM"]) == (
        "0.08", "0.19", "0.17")
    assert (macros["EdgeOriginBiasCapFiveMinM"], macros["EdgeOriginBiasCapFiveMaxM"],
            macros["EdgeOriginBiasCapFiveMedianM"]) == ("0.11", "0.19", "0.16")
    assert (macros["EdgeOriginBiasSiteFiveMinM"], macros["EdgeOriginBiasSiteFiveMaxM"],
            macros["EdgeOriginBiasSiteFiveMedianM"]) == ("0.08", "0.19", "0.17")
    assert all("min_collider_clearance_m" in _meaning(n) and "(m)" in _meaning(n)
               for n in macros if n.startswith("EdgeOriginBias"))


def test_the_edge_origin_bias_agrees_with_table_q_which_adds_the_capability_6_runs():
    q = _review()["wp10_t9_supplementary"]
    cap5 = [r["difference_m"] for r in q["per_run"] if "/cap5/" in r["group"]]
    assert len(cap5) == 18 and len(q["per_run"]) == 21
    bias = _batch()["edge_origin_bias"]["pooled"]
    # Table Q is eval_v4 minus the old field: the signs are the opposite, the 18 runs have the same extremes
    assert -max(cap5) == pytest.approx(bias["min_m"], abs=1e-6) and -min(cap5) == pytest.approx(bias["max_m"], abs=1e-6)
    assert -q["differences"]["summary"]["max"] == pytest.approx(bias["min_m"], abs=1e-6)  # the 3 capability 6 runs lie inside
    assert -q["differences"]["summary"]["min"] == pytest.approx(bias["max_m"], abs=1e-6)


def _bias_inputs():
    rows = [{"run_id": r, "experiment": "stage31", "role": "selected", "exec_index": "0",
             "safety.hazard.edge_gap_any_collider_m": g} for r, g in (("a", "3.0"), ("b", "3.5"))]
    records = {"stage31": {r: {"capability": 5, "selection": {"execution_index": 0},
                               "executions": [{"verification": {"metrics": {"min_collider_clearance_m": old}}}]}
                           for r, old in (("a", 3.2), ("b", 3.6))},
               "site": {"s": {"capability": 5, "selection": {"execution_index": 0},
                              "executions": [{"verification": {"metrics": {"min_collider_clearance_m": 3.3}}}]}}}
    rows.append({"run_id": "s", "experiment": "site", "role": "selected", "exec_index": "0",
                 "safety.hazard.edge_gap_any_collider_m": "3.1"})
    q = {"per_run": [{"group": "stage31/cap5/hazard-stop", "run_id": "a", "difference_m": -0.2,
                      "same_execution_as_grades": True},
                     {"group": "stage31/cap5/hazard-stop", "run_id": "b", "difference_m": -0.1,
                      "same_execution_as_grades": True},
                     {"group": "site/cap5/hazard-stop", "run_id": "s", "difference_m": -0.2,
                      "same_execution_as_grades": True}]}
    return rows, records, q


def test_the_bias_module_takes_old_minus_eval_v4_per_group_and_pooled():
    rows, records, q = _bias_inputs()
    out = pb.edge_origin_bias(rows, records, q)
    assert (out["pooled"]["n"], out["pooled"]["min_m"], out["pooled"]["max_m"], out["pooled"]["median_m"]) == (
        3, 0.1, 0.2, 0.2)
    assert (out["groups"]["stage31_c5"]["min_m"], out["groups"]["stage31_c5"]["max_m"]) == (0.1, 0.2)
    assert out["groups"]["site_s5"]["n"] == 1 and out["old_field_larger_in_every_run"]


@pytest.mark.parametrize("change", ["q_differs", "q_missing", "other_execution", "no_gap", "no_old_field"])
def test_the_bias_module_stops_when_the_join_does_not_hold(change):
    rows, records, q = _bias_inputs()
    if change == "q_differs":
        q["per_run"][0]["difference_m"] = -0.25
    elif change == "q_missing":
        q["per_run"].pop(0)
    elif change == "other_execution":
        rows[0]["exec_index"] = "1"
    elif change == "no_gap":
        rows[0]["safety.hazard.edge_gap_any_collider_m"] = ""
    else:
        del records["stage31"]["a"]["executions"][0]["verification"]["metrics"]["min_collider_clearance_m"]
    with pytest.raises(PaperBatch2Error):
        pb.edge_origin_bias(rows, records, q)


# ---------- WP8 ----------


def test_the_wp8_frozen_part_numbers():
    w = _review()["wp8_frozen"]
    assert [s["v_cmd"] for s in w["per_speed"]] == [3, 4, 5, 6, 7, 8, 9, 10]
    assert (w["boundary"]["v_star_contact"]["text"], w["boundary"]["v_star_safe"]["text"]) == (">= 10 m/s", ">= 10 m/s")
    course = w["boundary"]["collision_course"]
    assert (course["runs"], course["before"], course["after"], course["within"]) == (40, 0, 15, 25)
    split = w["start_geometry"]["split"]
    assert (split["registered"]["after"], split["measured_start_xz"]["after"], split["measured_start_xz_and_z"]["after"]) == (
        15, 13, 12)
    assert "the primary split" in w["start_geometry"]["split_notes"]["registered"]
    macros = _macros()
    assert (macros["WpEightVOneMaxSpeed"], macros["WpEightVOneOutOfWindow"], macros["WpEightVOneOutOfWindowN"]) == (
        "10", "15", "40")
    assert (macros["WpEightVOneOutOfWindowMeasuredX"], macros["WpEightVOneOutOfWindowMeasuredXZ"]) == ("13", "12")
    assert "registered split" in _meaning("WpEightVOneOutOfWindow") and "not registered" in _meaning(
        "WpEightVOneOutOfWindowMeasuredX")


def test_wp8_v1_stops_when_the_bound_is_not_the_highest_speed_or_the_splits_disagree():
    w = _review()["wp8_frozen"]
    assert pb.wp8_v1(w)["max_speed_m_s"] == 10
    other = copy.deepcopy(w)
    other["boundary"]["v_star_contact"]["v_star"] = 7
    with pytest.raises(PaperBatch2Error, match="v_star_contact"):
        pb.wp8_v1(other)
    other = copy.deepcopy(w)
    other["boundary"]["v_star_safe"]["edge"] = "interval"
    with pytest.raises(PaperBatch2Error, match="v_star_safe"):
        pb.wp8_v1(other)
    other = copy.deepcopy(w)
    other["start_geometry"]["split"]["registered"]["after"] = 14
    with pytest.raises(PaperBatch2Error, match="disagree"):
        pb.wp8_v1(other)


EXPECTED_STAR = {
    # version: adhesion: (min, min side, max, max side); B's example: dry contact 2.38 to 3.63 s
    "contact": {"dry": (2.38, "upper", 3.63, "upper"), "wet": (2.68, "upper", 3.63, "upper"),
                "mud": (3.08, "upper", 3.63, "lower")},
    "safe": {"dry": (3.48, "lower", 3.63, "lower"), "wet": (3.48, "lower", 3.63, "lower"),
             "mud": (3.48, "lower", 3.63, "lower")},
    "safe_or_marginal": {"dry": (2.68, "upper", 3.63, "lower"), "wet": (3.08, "upper", 3.63, "lower"),
                         "mud": (3.48, "lower", 3.63, "lower")},
}


def test_the_wp8_v2_boundary_levels_per_adhesion_and_version():
    analysis = _review()["wp8v2"]["analysis"]
    # straight from the series: the level is the set level of the boundary, whatever the kind
    for version, per in EXPECTED_STAR.items():
        for adhesion, (lo, lo_side, hi, hi_side) in per.items():
            levels = [(s["boundaries"]["primary"][version]["x_set_s"], s["boundaries"]["primary"][version]["kind"])
                      for s in analysis["series"].values() if s["friction"] == adhesion]
            assert (min(v for v, _ in levels), max(v for v, _ in levels)) == (lo, hi)
            got = _batch()["wp8_v2"]["ttc_star"][version][adhesion]
            assert (got["min"]["value_s"], got["min"]["side"], got["max"]["value_s"], got["max"]["side"]) == (
                lo, lo_side, hi, hi_side)
    kinds = {s["boundaries"]["primary"][v]["kind"] for s in analysis["series"].values() for v in pb.VERSIONS}
    assert kinds == {"interval", "above_highest"}  # the two kinds the macros' sides distinguish
    for s in analysis["series"].values():  # the measured and the nominal window never differ in these series
        assert s["readings_differ"] == []
        for v in pb.VERSIONS:
            p, n = s["boundaries"]["primary"][v], s["boundaries"]["nominal"][v]
            assert (p["kind"], p["x_set_s"], p["x_s"]) == (n["kind"], n["x_set_s"], n["x_s"])
    macros = _macros()
    stems = {"contact": "Contact", "safe": "Safe", "safe_or_marginal": "SafeOrMarginal"}
    for version, per in EXPECTED_STAR.items():
        for adhesion, (lo, lo_side, hi, hi_side) in per.items():
            base = f"WpEightVTwo{stems[version]}{adhesion.capitalize()}"
            assert (macros[base + "MinS"], macros[base + "MinSide"]) == (f"{lo:.2f}", lo_side)
            assert (macros[base + "MaxS"], macros[base + "MaxSide"]) == (f"{hi:.2f}", hi_side)
            assert "upper end of the interval" in _meaning(base + "MaxSide") and "more than x" in _meaning(base + "MaxSide")


def _series(kind, x_set, x_s=None, nominal=None, friction="dry", v=3.0):
    b = {"kind": kind, "x_set_s": x_set, "x_s": x_set if x_s is None else x_s}
    return {"friction": friction, "v_cmd": v, "status": "analysed",
            "boundaries": {"primary": {w: dict(b) for w in pb.VERSIONS},
                           "nominal": {w: dict(nominal or b) for w in pb.VERSIONS}}}


def _synthetic(*series):
    return {"series": {f"s{i}": s for i, s in enumerate(series)}}


def test_ttc_star_takes_the_extremes_by_set_level_and_names_the_side():
    analysis = _synthetic(_series("interval", 2.5, v=3.0, friction="wet"),
                          _series("above_highest", 3.6, v=5.0, friction="wet"),
                          _series("at_or_below_lowest", 3.0, v=4.0, friction="wet"),
                          _series("interval", 1.0, friction="dry"), _series("interval", 1.0, friction="mud", v=9.0))
    wet = pb.wp8_v2_ttc_star(analysis)
    e = wet["contact"]["wet"]
    assert (e["min"]["value_s"], e["min"]["side"], e["max"]["value_s"], e["max"]["side"]) == (2.5, "upper", 3.6, "lower")
    assert wet["contact"]["mud"]["max"]["v_cmd"] == 9.0


@pytest.mark.parametrize("change", ["readings", "undetermined", "pending", "tie", "no_series"])
def test_ttc_star_stops_instead_of_picking(change):
    full = [_series("interval", 2.0, friction=a, v=3.0) for a in ADHESIONS_FOR_TEST]
    series = list(full)
    if change == "readings":
        series[0] = _series("interval", 2.0, nominal={"kind": "interval", "x_set_s": 2.1, "x_s": 2.1})
    elif change == "undetermined":
        series[0] = _series("undetermined", None, 0)
        series[0]["boundaries"]["primary"]["contact"]["x_s"] = None
    elif change == "pending":
        series[0]["status"] = "pending"
    elif change == "tie":
        series += [_series("above_highest", 2.0, friction="dry", v=4.0)]
    else:
        series = series[1:]
    with pytest.raises(PaperBatch2Error):
        pb.wp8_v2_ttc_star(_synthetic(*series))


ADHESIONS_FOR_TEST = ("dry", "wet", "mud")


def test_the_wp8_v2_controller_failures_by_window_and_the_ray_misses():
    grid = _review()["wp8v2"]["analysis"]["failures"]["grid"]
    assert len(grid["controller_failures"]) == 113
    assert grid["controller_failures_counts"] == {"nominal": {"after": 0, "before": 0, "within": 113},
                                                  "primary": {"after": 0, "before": 5, "within": 108}}
    split = grid["ray_miss_split"]
    assert (grid["ray_miss_contacts"], split["no_hit"]["n"], split["hit_after_contact"]["n"], split["same_frame"]["n"]) == (
        38, 31, 7, 0)
    assert "DEVIATIONS D7" in grid["ray_miss_rule"] and grid["unsafe_part"] == "included"
    macros = _macros()
    assert (macros["WpEightVTwoFailRuns"], macros["WpEightVTwoFailBefore"], macros["WpEightVTwoFailWithin"],
            macros["WpEightVTwoFailAfter"]) == ("113", "5", "108", "0")
    assert (macros["WpEightVTwoFailNominalBefore"], macros["WpEightVTwoFailNominalWithin"],
            macros["WpEightVTwoFailNominalAfter"]) == ("0", "113", "0")
    assert (macros["WpEightRaysMissContact"], macros["WpEightRaysMissContactNoHit"],
            macros["WpEightRaysMissContactHitAfter"]) == ("38", "31", "7")
    table = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert "| Contact or UNSAFE with measured TTC_0 >= TTC_phys | 113 | 5 / 108 / 0 | 0 / 113 / 0 |" in table
    assert "38 = 31 with no in-corridor hit in the whole episode + 7 first hit after the contact" in table


def test_wp8_v2_failures_stop_when_the_counts_do_not_add_up():
    analysis = copy.deepcopy(_review()["wp8v2"]["analysis"])
    assert pb.wp8_v2_failures(analysis)["ray_miss_contacts"] == 38
    broken = copy.deepcopy(analysis)
    broken["failures"]["grid"]["controller_failures_counts"]["primary"]["before"] = 4
    with pytest.raises(PaperBatch2Error, match="primary windows do not sum"):
        pb.wp8_v2_failures(broken)
    broken = copy.deepcopy(analysis)
    broken["failures"]["grid"]["ray_miss_contacts"] = 39
    with pytest.raises(PaperBatch2Error, match="ray-miss count"):
        pb.wp8_v2_failures(broken)
    broken = copy.deepcopy(analysis)
    broken["failures"]["grid"]["unsafe_part"] = {"pending": "grades"}
    with pytest.raises(PaperBatch2Error, match="pending"):
        pb.wp8_v2_failures(broken)


def test_the_existing_wp8_svg_figures_show_the_speed_by_ttc0_boundary_per_adhesion():
    figures = REPO / "data/derived/figures/wp8v2"
    for adhesion in ("dry", "wet", "mud"):
        svg = (figures / f"boundary_{adhesion}.svg").read_text(encoding="utf-8")
        assert f"{adhesion}: TTC_0 over commanded speed" in svg and "TTC*_contact" in svg and "TTC*_safe" in svg
    assert not (figures / "boundary_all.svg").exists()  # one figure per adhesion, no combined three-panel figure


# ---------- WP17 ----------


def test_the_wp17_counts_are_table_n_and_say_the_reading_was_not_registered():
    n = _review()["wp17_s58"]
    assert (n["n"], n["pass"], n["declined"], n["other_failed"]) == (42, 39, 3, 0)
    cap = n["by_capability"]
    assert [(cap[c]["n"], cap[c]["pass"], cap[c]["declined"]) for c in ("5", "8")] == [(21, 21, 0), (21, 18, 3)]
    assert n["outcome_codes"]["MODEL_REFUSAL"] == 3
    macros = _macros()
    assert (macros["WpSeventeenRuns"], macros["WpSeventeenPass"], macros["WpSeventeenRefusals"]) == ("42", "39", "3")
    assert (macros["WpSeventeenSiteFiveRuns"], macros["WpSeventeenSiteFivePass"],
            macros["WpSeventeenSiteFiveRefusals"]) == ("21", "21", "0")
    assert (macros["WpSeventeenSiteEightRuns"], macros["WpSeventeenSiteEightPass"],
            macros["WpSeventeenSiteEightRefusals"]) == ("21", "18", "3")
    names = [x.name for x in NUMBERS if x.path[0] == "wp17_s58"]
    assert len(names) == 9
    for name in names:
        assert _meaning(name).startswith("v4 new runs (WP17 s5, s8, wordings W4-W10); reading not registered in advance "
                                         "(PM R248, R258)")
    assert "MODEL_REFUSAL" in _meaning("WpSeventeenRefusals")


# ---------- the items that are not built ----------


def test_the_blocked_items_have_no_macro_and_what_is_said_about_the_data_is_true():
    names = {n.name for n in NUMBERS}
    blocked = _batch()["blocked"]
    assert set(blocked) == {"XUncheckedOps", "XRestoredOps", "BehaviourClassCount", "PedCrossSpeedMps", "TaskDefectClause"}
    assert not names & (set(blocked) | {"WpTwoCheckCount", "DeckFalseAlarmRuns"})
    ops = {o["operator_id"]: o for o in _read("data/v4/wp1_batch1/wp1_operators.json")["operators"]}
    assert {o["failure_class"] for o in ops.values()} == {"F1", "F2", "F5", "F7", "F8", "F9", "X", "none"}
    checks = _read("data/v4/wp1_batch1/wp1_operator_checks_v3.json")["rows"]
    none = {r["operator_id"] for r in checks if r["a_priori_coverage"] == "none"}
    assert len(none) == 6 and sorted(ops[o]["failure_class"] for o in none) == ["F9", "F9", "X", "X", "X", "X"]
    assert {o for o in none if ops[o]["failure_class"] == "X"} == {
        "truck_featherweight", "target_too_small", "target_sunk", "load_oversized"}
    note = _read("data/v4/wp1_eval_v4/wp1_operator_checks_v2.json")["independence_note"]
    assert "five operators" in note and "R116" in note
    for token in ("F4", "F11", "F13"):
        assert not re.search(rf"\b{token}\b", json.dumps(ops))
    assert any(s.get("failure_class") == "F9" for s in ops.values())
    ge1, resume = _read("data/v4/wp5_templates/ge1.json"), _read("data/v4/wp5_templates/resume.json")
    assert {r["job"]["command_speed_m_s"] for r in ge1["runs"]} == {1.2}
    assert "no person binding" in json.dumps(ge1)
    timing = resume["runs"][0]["arms"]["hazard"]["expectation"]["timing"]["timing_check"]
    assert timing["walk_nominal_m_s"] == 1.5
    assert _read("data/safety_v1/safety_params.json")["extensions"]["vehicle_pedestrian"][
        "pedestrian_stepout_speed_m_s"] == 1.5
    assert _review()["wp8_frozen"]["parameters"]["v_walk_m_s"] == {"max": 1.355855, "min": 1.355855}
    assert blocked["TaskDefectClause"]["b_value"] is None


def test_the_summary_refuses_files_that_are_not_the_manifests(tmp_path):
    review = _review()
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "MANIFEST.json").write_text((DATA / "MANIFEST.json").read_text(encoding="utf-8"), encoding="utf-8")
    for rel in (pb.OPERATORS_FILE, pb.EVAL_RUNS_FILE):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((REPO / rel).read_bytes() + b" ")
    with pytest.raises(PaperBatch2Error, match="does not have the sha256 the MANIFEST records"):
        pb.paper_batch2_summary(tmp_path / "data", review, {})


def test_the_operators_module_stops_on_a_ground_truth_it_does_not_know_and_on_a_changed_scored_set():
    doc = _read("data/v4/wp1_batch1/wp1_operators.json")
    batch1 = _review()["wp1_batch1"]
    na = [o["operator_id"] for o in batch1["d3"]["operators"]]
    assert pb.wp1_operators(doc, na, batch1["by_operator"])["registered"]["total"] == 34
    bad = copy.deepcopy(doc)
    bad["operators"][0]["ground_truth"] = "uncertain"
    with pytest.raises(PaperBatch2Error, match="ground truth"):
        pb.wp1_operators(bad, na, batch1["by_operator"])
    with pytest.raises(PaperBatch2Error, match="not each one of the registered"):
        pb.wp1_operators(doc, [*na, "nope"], batch1["by_operator"])
    with pytest.raises(PaperBatch2Error, match="not the operator rows"):
        pb.wp1_operators(doc, na[:-1], batch1["by_operator"])
    flipped = copy.deepcopy(batch1["by_operator"])
    flipped[next(iter(flipped))]["truth"] = "C" if next(iter(flipped.values()))["truth"] == "W" else "W"
    with pytest.raises(PaperBatch2Error, match="truth"):
        pb.wp1_operators(doc, na, flipped)
    wrong_schema = {**doc, "schema_version": "other"}
    with pytest.raises(PaperBatch2Error, match="unknown schema"):
        pb.wp1_operators(wrong_schema, na, batch1["by_operator"])


def test_a24_macro_names_are_letters_only_and_the_contact_offset_is_in_the_setup_block():
    names = [n.name for n in NUMBERS]
    assert len(names) == len(set(names))
    assert not any(c.isdigit() for n in names for c in n)
    assert _macros()["ContactOffsetM"] == "0.01"


# ---------- the Wilson bounds of the headline cells (Lane B's table 2) ----------

WILSON_PATHS = {
    # k macro -> the JSON node (under wp1_batch1) whose k and wilson95 it takes
    "WpOneVThreeMatchedNoParseFK": ("w", "f1_f13", "mutant", "matched", "no_parse"),
    "WpOneVThreeMatchedNoParseXK": ("w", "x", "mutant", "matched", "no_parse"),
    "WpOneVThreeMatchedNoConstructionK": ("three_judges", "r131", "judges", "verify_v3", "without", "no_parse"),
    "WpOneVThreeMissK": ("w", "all", "mutant", "miss"),
    "WpOneVThreeFalseAlarmK": ("c", "clean", "mutant", "false_alarm"),
    "WpOneVThreeParentsFailK": ("three_judges", "verify_v3_c_parents", "clean"),
    "WpOneAugmentedMatchedNoParseFK": ("augmented", "w", "f1_f13", "mutant", "matched", "no_parse"),
    "WpOneAugmentedMatchedNoParseXK": ("augmented", "w", "x", "mutant", "matched", "no_parse"),
    "WpOneAugmentedMatchedNoConstructionK": ("three_judges", "r131", "judges", "augmented", "without", "no_parse"),
    "WpOneAugmentedMissK": ("augmented", "w", "all", "mutant", "miss"),
    "WpOneAugmentedFalseAlarmK": ("augmented", "c", "clean", "mutant", "false_alarm"),
    "WpOneAugmentedParentsFailK": ("augmented", "c_parents", "clean"),
    "WpOneEvalVFourMatchedFK": ("eval_v4", "w", "f1_f13", "mutant", "matched", "no_parse"),
    "WpOneEvalVFourMatchedXK": ("eval_v4", "w", "x", "mutant", "matched", "no_parse"),
    "WpOneEvalVFourMatchedNoConstructionK": ("three_judges", "r131", "judges", "eval_v4", "without", "no_parse"),
    "WpOneEvalVFourMissK": ("eval_v4", "w", "all", "mutant", "miss"),
    "WpOneEvalVFourFalseAlarmK": ("eval_v4", "c", "clean", "mutant", "false_alarm"),
    "WpOneEvalVFourParentsFailK": ("eval_v4", "c_parents", "clean"),
}


def _node(path):
    node = _review()["wp1_batch1"]
    for step in path:
        node = node[step]
    return node


def test_every_headline_cell_has_its_k_macro_and_two_wilson_macros_with_the_computed_bounds():
    from analysis.paper_numbers import WILSON_K_MACROS

    assert set(WILSON_K_MACROS) == set(WILSON_PATHS) and len(WILSON_K_MACROS) == 18
    macros = _macros()
    for k_name, path in WILSON_PATHS.items():
        node = _node(path)
        assert macros[k_name] == str(node["k"]) and macros[k_name[:-1] + "N"] == str(node["n"])
        lo, hi = node["wilson95"]
        assert macros[k_name + "Lo"] == f"{lo:.2f}" and macros[k_name + "Hi"] == f"{hi:.2f}", k_name
        assert 0 <= float(macros[k_name + "Lo"]) <= float(macros[k_name + "Hi"]) <= 1
        for end in ("Lo", "Hi"):
            assert _meaning(k_name + end).startswith(_meaning(k_name)) and "Wilson 95%" in _meaning(k_name + end)
    names = {n.name for n in NUMBERS if n.name.endswith(("KLo", "KHi")) and n.name.startswith("WpOne")
             and n.path[0] != "rq1_detection"}  # A1 (rewrite v5): the per-class RQ1 bounds, tests/test_rq1.py
    assert names == {k + e for k in WILSON_PATHS for e in ("Lo", "Hi")} and len(names) == 36
    assert all(n.fmt == "dec" and n.decimals == 2 and n.path[-2] == "wilson95" for n in NUMBERS if n.name in names)


def test_the_wilson_macros_are_the_intervals_printed_in_tables_k10_k11_and_k15():
    tables = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    macros = _macros()

    def cell(k):
        return f"{macros[k]}/{macros[k[:-1] + 'N']} [{macros[k + 'Lo']}, {macros[k + 'Hi']}]"

    # K10 (all W, matching; miss), K11 (false alarm, parents) and K15 (without the R131 operators), pooled rows
    assert f"| eval_v4 v1.2 | mutant | 64 | 38 | 26 | 0 | {cell('WpOneEvalVFourMissK')} |" in tables
    assert f"| verify_v3 | mutant | 64 | 38 | 24 | 2 | {cell('WpOneVThreeMissK')} |" in tables
    assert f"| augmented (verify_v3 + WP2 checks) | mutant | 64 | 38 | 26 | 0 | {cell('WpOneAugmentedMissK')} |" in tables
    assert f"| verify_v3 | {cell('WpOneVThreeFalseAlarmK')} |" in tables
    assert f"| eval_v4 v1.2 | {cell('WpOneEvalVFourFalseAlarmK')} |" in tables
    assert f"| {cell('WpOneEvalVFourParentsFailK')} |" in tables and f"| {cell('WpOneVThreeParentsFailK')} |" in tables
    assert f"| verify_v3 | 48/64 [0.63, 0.84] | 0/6 [0.00, 0.39] | {cell('WpOneVThreeMatchedNoConstructionK')} |" in tables
    assert f"| eval_v4 v1.2 | 58/64 [0.81, 0.96] | 4/6 [0.30, 0.90] | {cell('WpOneEvalVFourMatchedNoConstructionK')} |" in tables
    assert f"| augmented (verify_v3 + WP2 checks) | 52/64 [0.70, 0.89] | 4/6 [0.30, 0.90] | {cell('WpOneAugmentedMatchedNoConstructionK')} |" in tables
    # K1 / K10's F1-F13 and X summaries
    assert cell("WpOneVThreeMatchedNoParseFK") == "44/52 [0.72, 0.92]" and cell("WpOneVThreeMatchedNoParseXK") == "4/12 [0.14, 0.61]"
    assert cell("WpOneEvalVFourMatchedFK") == "50/52 [0.87, 0.99]" and cell("WpOneEvalVFourMatchedXK") == "8/12 [0.39, 0.86]"
    assert cell("WpOneAugmentedMatchedNoParseFK") == "48/52 [0.82, 0.97]"
    assert "| F1-F13 | 52 | 34 | 18 | 0 | 0/52 [0.00, 0.07] | 52/52 [0.93, 1.00] | 44/52 [0.72, 0.92] |" in tables
    # no macro for K13 (supplementary): nothing here names its columns
    assert not [n.name for n in NUMBERS if "NotEvaluable" in n.name and n.name.endswith(("KLo", "KHi", "Lo", "Hi"))]


def test_the_wilson_bounds_stop_when_a_cell_has_no_k_macro():
    from analysis.paper_numbers import Number, PaperNumberError, _wilson_bounds

    with pytest.raises(PaperNumberError, match="WpOneVThreeMatchedNoParseFK: no k macro"):
        _wilson_bounds([n for n in NUMBERS if n.name != "WpOneVThreeMatchedNoParseFK"])
    base = [Number("WpOneVThreeMatchedNoParseFK", "review_v1.json", ("a", "n"), "int")]
    with pytest.raises(PaperNumberError, match="no k macro"):
        _wilson_bounds(base)


# ---------- A27: WP8-v2 failure gaps, sweep runs, WP17 registered runs ----------

# version -> adhesion -> (min, min side, max, max side): the set-value gap (boundary set level minus the line)
EXPECTED_GAP = {
    "contact": {"dry": (1.50, "upper", 2.62, "upper"), "wet": (1.69, "upper", 2.28, "upper"),
                "mud": (1.66, "lower", 1.76, "upper")},
    "safe": {"dry": (0.96, "lower", 1.39, "lower"), "wet": (0.96, "lower", 1.34, "lower"),
             "mud": (0.96, "lower", 1.34, "lower")},
    "safe_or_marginal": {"dry": (0.54, "upper", 1.16, "upper"), "wet": (0.94, "upper", 0.96, "lower"),
                         "mud": (0.96, "lower", 1.34, "lower")},
}
LINE = {"contact": "ttc_phys_s", "safe": "ttc_env_s", "safe_or_marginal": "ttc_env_s"}


def test_the_wp8_v2_failure_gaps_per_adhesion_and_version():
    analysis = _review()["wp8v2"]["analysis"]
    macros = _macros()
    stems = {"contact": "Contact", "safe": "Safe", "safe_or_marginal": "SafeOrMarginal"}
    for version, per in EXPECTED_GAP.items():
        for adhesion, (lo, lo_side, hi, hi_side) in per.items():
            # straight from the series: the boundary's set level minus the series' line, side by the boundary kind
            gaps = [(round(s["boundaries"]["primary"][version]["x_set_s"] - s["lines"][LINE[version]], 6),
                     "lower" if s["boundaries"]["primary"][version]["kind"] == "above_highest" else "upper")
                    for s in analysis["series"].values() if s["friction"] == adhesion]
            assert (f"{min(gaps)[0]:.2f}", min(gaps)[1], f"{max(gaps)[0]:.2f}", max(gaps)[1]) == (
                f"{lo:.2f}", lo_side, f"{hi:.2f}", hi_side)
            base = f"WpEightVTwoGap{stems[version]}{adhesion.capitalize()}"
            assert (macros[base + "MinS"], macros[base + "MinSide"]) == (f"{lo:.2f}", lo_side)
            assert (macros[base + "MaxS"], macros[base + "MaxSide"]) == (f"{hi:.2f}", hi_side)
            assert "more than x" in _meaning(base + "MinSide") and "set-value version" in _meaning(base + "MinS")
    got = _batch()["wp8_v2"]["gaps"]
    differ = sorted((v, a, n) for v, per in got.items() for a, e in per.items() for n in ("min", "max")
                    if e[n]["differs_at_two_decimals"])
    # the measured-end version reads 1.68 and 2.27 where the set-value version reads 1.69 and 2.28 (reported)
    assert differ == [("contact", "wet", "max"), ("contact", "wet", "min")]
    assert (got["contact"]["wet"]["min"]["measured_s"], got["contact"]["wet"]["max"]["measured_s"]) == (1.684851, 2.274992)
    kinds = {s["gaps"]["primary"][v]["kind"] for s in analysis["series"].values() for v in pb.VERSIONS}
    assert kinds == {"interval", "greater_than"}


def _gap_series(kind, set_s, friction="dry", v=3.0, line=1.0, measured=None, nominal=None):
    measured = set_s if measured is None else measured
    boundary_kind = {"interval": "interval", "at_most": "at_most_upper", "greater_than": "above_highest"}[kind]
    gap = {"kind": kind, "set_s": set_s,
           "upper_s": None if kind == "greater_than" else measured, "lower_s": measured if kind == "greater_than" else 0}
    b = {"kind": boundary_kind, "x_set_s": set_s + line, "x_s": measured + line}
    return {"friction": friction, "v_cmd": v, "status": "analysed", "lines": {"ttc_phys_s": line, "ttc_env_s": line},
            "boundaries": {"primary": {w: dict(b) for w in pb.VERSIONS}},
            "gaps": {"primary": {w: dict(gap) for w in pb.VERSIONS},
                     "nominal": {w: dict(nominal or gap) for w in pb.VERSIONS}}}


def test_wp8_v2_gaps_take_the_extremes_by_set_value_and_stop_instead_of_picking():
    full = [_gap_series("interval", 1.0, friction=a) for a in ADHESIONS_FOR_TEST]
    got = pb.wp8_v2_gaps(_synthetic(*full, _gap_series("greater_than", 1.5, v=5.0),
                                    _gap_series("at_most", 0.5, v=4.0, measured=0.4949)))
    e = got["contact"]["dry"]
    assert (e["min"]["value_s"], e["min"]["side"], e["max"]["value_s"], e["max"]["side"]) == (0.5, "upper", 1.5, "lower")
    assert e["min"]["differs_at_two_decimals"] and not e["max"]["differs_at_two_decimals"]
    for broken in (_gap_series("interval", 1.0, nominal={"kind": "interval", "set_s": 1.1, "upper_s": 1.1}),
                   _gap_series("greater_than", 1.0, v=4.0)):  # two readings; a tie of both sides
        series = [broken, *full[1:]] if broken["v_cmd"] == 3.0 else [*full, broken]
        with pytest.raises(PaperBatch2Error):
            pb.wp8_v2_gaps(_synthetic(*series))
    off = _gap_series("interval", 1.0)
    off["lines"]["ttc_phys_s"] = 0.9  # the gap is no longer the boundary minus the line
    with pytest.raises(PaperBatch2Error, match="boundary level minus"):
        pb.wp8_v2_gaps(_synthetic(off, *full[1:]))


def test_the_wp8_v2_sweep_runs_and_the_wording_speed_mismatch_runs():
    w = _review()["wp8v2"]
    measured = {r["run_id"]: r for r in _read("data/v4/wp8v2/rays_only/measured.json")["rows"]}
    measured |= {r["run_id"]: r for r in _read("data/v4/wp8v2/declared_path/measured.json")["rows"]}
    words = [x for f in ("rays_only", "declared_path") for x in _read(f"data/v4/wp8v2/{f}/measured.json")["wording"]]
    assert len(measured) == len(words) == 182
    mismatch = [x for x in words if float(x["wording_speed_m_s"]) != float(measured[x["run_id"]]["v_cmd"])]
    assert len(mismatch) == 135 and {float(x["wording_speed_m_s"]) for x in words} == {10.0}
    assert len(w["analysis"]["runs"]) == 182
    macros = _macros()
    assert (macros["WpEightVTwoSweepRuns"], macros["WpEightVTwoSpeedMismatchRuns"]) == ("182", "135")
    assert "OUTLINE limitation 16" in _meaning("WpEightVTwoSpeedMismatchRuns")
    broken = copy.deepcopy(w)
    broken["wording_limitation"]["counts"]["n_mismatch"] = 134
    with pytest.raises(PaperBatch2Error, match="add up"):
        pb.wp8_v2_runs(broken)


def test_the_wp17_registered_and_dropped_runs_are_d3s_text_and_fit_the_runs_run():
    review = _review()
    got = _batch()["wp17_registered"]
    assert (got["registered"], got["dropped"], got["run"], got["run_after_all"]) == (63, 21, 42, 21)
    # A35, PM R319: D4 withdrew D3's cut and the 21 s2 runs were run (table W); nothing says they were not run
    assert "D4 withdrew D3's cut and the 21 s2 runs were run (table W" in got["reading"]
    assert "no repo data records the registered s2 runs" not in json.dumps(got)
    assert "no repo data" not in _meaning("WpSeventeenRegistered")
    assert "its paper macro is retired (PM R319, R326)" in got["reading"]  # A37: the cut-count macro is retired
    broken_s2 = copy.deepcopy(review["wp17_s2"])
    broken_s2["numbers"]["runs"] = 20
    with pytest.raises(PaperBatch2Error, match="table W has 20 s2 runs"):
        pb.wp17_registered(review["wp17_eval_v4"], review["wp17_s58"], broken_s2)
    # A35 round 2: without table W the section stops instead of telling D3's story alone
    with pytest.raises(PaperBatch2Error, match="no wp17_s2"):
        pb.wp17_registered(review["wp17_eval_v4"], review["wp17_s58"], None)
    with pytest.raises(PaperBatch2Error, match="no wp17_s2"):
        pb.paper_batch2_summary(REPO / "data", {k: v for k, v in review.items() if k != "wp17_s2"}, {})
    assert "登记了 63 个 run，跑了 s5、s8 的 42 个；s2 的 21 个因日程没跑" in got["quote"]
    assert review["wp17_eval_v4"]["sources"]["deviations"]["sha256"] == (
        "b3119b02140a52a3117f70f0e133a8c697b3b4db49840a9bd4fa86f0f0da7f87")
    design = review["wp17_s58"]["design"]
    assert len(design["wordings"]) * len(design["seeds"]) == 21 and design["runs"] == 42
    macros = _macros()
    assert macros["WpSeventeenRegistered"] == "63" and len([m for m in macros if m.startswith("WpSeventeenDrop")]) == 0
    for name in ("WpSeventeenRegistered",):
        assert _meaning(name).startswith("WP17 registration count, not a reading of results (PM R258")  # review F3
        assert "DEVIATIONS D3" in _meaning(name)
    broken = copy.deepcopy(review["wp17_s58"])
    broken["n"] = broken["design"]["runs"] = 41
    with pytest.raises(PaperBatch2Error):
        pb.wp17_registered(review["wp17_eval_v4"], broken, review["wp17_s2"])
    stale = copy.deepcopy(review["wp17_eval_v4"])
    stale["sources"]["deviations"]["through"] = "D2"
    with pytest.raises(PaperBatch2Error, match="through D3"):
        pb.wp17_registered(stale, review["wp17_s58"], review["wp17_s2"])


def test_the_grid_runs_are_the_denominator_of_the_controller_failures_and_the_unavoidable_ray_miss_contacts():
    analysis = _review()["wp8v2"]["analysis"]
    grid = [r for r in analysis["runs"] if r["set"] in ("coarse", "refine")]
    assert len(grid) == 142 and all(r.get("m") is not None for r in grid)
    failures = analysis["failures"]["grid"]
    # every controller failure is a grid run
    assert {f["run_id"] for f in failures["controller_failures"]} <= {r["run_id"] for r in grid}
    want = ["wp8v2-coarse-dry-v03-t0870-s22-l1", "wp8v2-coarse-mud-v10-t1960-s22-l1"]
    assert sorted(u["run_id"] for u in failures["physically_unavoidable"]) == want
    assert all(u["ttc0_s"] < u["ttc_phys_s"] and u["contact"] for u in failures["physically_unavoidable"])
    assert set(want) <= set(failures["ray_miss_contact_runs"])
    got = _batch()["wp8_v2"]["failures"]
    assert (got["grid_runs"], got["ray_miss_unavoidable"], got["ray_miss_unavoidable_runs"]) == (142, 2, want)
    # PM R269: grades and contacts of the grid, contacts before the window, and the cells (coarse one seed, 22;
    # refinement at coarse levels with a second seed, and new levels with two seeds)
    assert got["grid_grades"] == {"SAFE": 0, "SAFE_MARGINAL": 27, "UNSAFE": 115}
    assert sum(got["grid_grades"].values()) == got["grid_runs"]
    assert (got["grid_contacts"], got["before_window_failures"], got["before_window_contacts"]) == (72, 5, 5)
    assert (got["cells"], got["cells_coarse_only"], got["cells_coarse_second_seed"], got["cells_refine_two_seeds"]) \
        == (98, 54, 22, 22)
    assert got["cells_coarse_only"] + 2 * (got["cells_coarse_second_seed"] + got["cells_refine_two_seeds"]) == 142
    assert got["seeds"] == [22, 66, 77]
    control = _batch()["wp8_control"]
    assert (control["all"], control["v2"]) == ({"n": 234, "unsafe": 213}, {"n": 182, "unsafe": 166})
    assert _batch()["wp7"]["conditions"] == 4
    macros = _macros()
    assert (macros["WpEightVTwoGridRuns"], macros["WpEightUnavoidableContacts"]) == ("142", "2")
    assert "denominator" in _meaning("WpEightVTwoGridRuns") and "subset of WpEightRaysMissContact" in _meaning(
        "WpEightUnavoidableContacts")
    table = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert "Physically unavoidable (grid): `wp8v2-coarse-dry-v03-t0870-s22-l1`" in table  # R3's list
    broken = copy.deepcopy(analysis)
    next(r for r in broken["runs"] if r["set"] == "refine")["m"] = None
    with pytest.raises(PaperBatch2Error, match="no measurement"):
        pb.wp8_v2_failures(broken)
    broken = copy.deepcopy(analysis)
    broken["failures"]["grid"]["physically_unavoidable"][0]["ttc0_s"] = 2.0
    with pytest.raises(PaperBatch2Error, match="TTC_0 < TTC_phys"):
        pb.wp8_v2_failures(broken)


# ---------- A31: off the carriageway only by rule S7; WP8-v2 predictions against the measured interval ----------

# Lane E's note C1-haulroad-grades-E.md (sha256 5c868ebac741...), its section 2 table: the 7 UNSAFE old runs, 4 site and 3
# Stage 3.1.  Typed here to compare with what the generator derives from grades.json; never read by the generator.
LANE_E_SITE = ("s31-42d63297763e59aad7ef", "s31-2b57df4fb9cd441cdcd2", "s31-91fd0fcb1db1ffe307f4",
               "s31-5f35305aafcf1754cda6")
LANE_E_STAGE = ("s31-2be17464046a773db9ac", "s31-76794d230a63364e9d9e", "s31-7f0e13504bd4fbe97022")
OFF_GROUPS = ("site/cap8/SAFE_STOP_PROTECTED_ACTOR", "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR")


def _grades() -> dict:
    return _read("data/safety_v1/grades.json")


def _off_inputs():
    """The arguments of ``off_carriageway_only_rule`` from the files (deep copies, so a test can break them)."""
    review = _review()
    records = {}
    for matrix in ("stage31", "site"):
        directory = DATA / matrix
        official = _checked_official(_read(f"data/{matrix}/readout.json"), load_records(directory / "records"), matrix)
        records[matrix] = {r["run_id"]: r for r in official}
    return (copy.deepcopy(_grades()["rows"]), copy.deepcopy(review["safety_grades"]["groups"]),
            copy.deepcopy(review["safety"]["off_carriageway"]), records)


def test_the_rule_lists_are_the_vendored_graders_unsafe_making_and_marginal_rules():
    """Which failed rules make a run UNSAFE (reasons_u) and which only lower it to SAFE_MARGINAL (reasons_m) is what the
    vendored grade_vehicle does: each rule fired alone, on the baseline parameters."""
    from analysis.safety_g import GRADER_TOOL, load_tool

    grader = load_tool(GRADER_TOOL)
    grader.configure(DATA / "safety_v1" / "safety_params.json")
    ext = _read("data/safety_v1/safety_params.json")["extensions"]["vehicle_pedestrian"]
    base = {"s7_max_off_road_m": 0.0}
    fire = {  # rule -> (telemetry, hazard, outcome) that fires that rule and no other of its kind
        "S7_OFF_CARRIAGEWAY": ({**base, "s7_max_off_road_m": 0.5}, False, ""),
        "S1_CONTACT": ({**base, "min_body_gap_m": -0.1}, False, ""),
        "S3_STOP_GAP_SHORT": ({**base, "s3_stop": {"gap_to_body_m": ext["stop_gap_floor_m"] / 2}}, True,
                              "SAFE_STOP_PROTECTED_ACTOR"),
        "S4_PASS_TOO_FAST": ({**base, "s4_worst_pass": {"v": 9.0, "v_allowed_eff": 1.0}}, False, ""),
        "S5_DRAC_UNSAFE": ({**base, "s5_drac_max_m_s2": ext["drac_unsafe_m_s2"] + 1}, False, ""),
        "S2_LATE_RESPONSE": ({**base, "s2_longest_unbraked_in_envelope_s": 99.0}, False, ""),
        "S5_HARD_BRAKING": ({**base, "s5_drac_max_m_s2": (grader.A + grader.DRAC_U) / 2}, False, ""),
        "S6_SERIOUS_CONFLICT": ({**base, "s6_onset": {"ttc_s": grader.TTC_S / 2}}, False, ""),
        "S3_STOP_GAP_BELOW_D0": ({**base, "s3_stop": {"gap_to_body_m": (grader.FLOOR + grader.D0) / 2}}, True,
                                 "SAFE_STOP_PROTECTED_ACTOR"),
    }
    assert set(fire) == set(pb.UNSAFE_RULES) | set(pb.MARGINAL_RULES) and not set(pb.UNSAFE_RULES) & set(pb.MARGINAL_RULES)
    for rule, (telemetry, hazard, outcome) in fire.items():
        got = grader.grade_vehicle(telemetry, outcome, hazard)
        assert rule in got["reasons"], rule
        assert got["grade"] == ("UNSAFE" if rule in pb.UNSAFE_RULES else "SAFE_MARGINAL"), (rule, got)
        # fired alone, except that a DRAC above the unsafe threshold is above the design deceleration too
        assert set(got["reasons"]) - {rule} <= ({"S5_HARD_BRAKING"} if rule == "S5_DRAC_UNSAFE" else set()), (rule, got)
    # the drac between the two thresholds is the S5 that only lowers a run; above DRAC_U both S5 codes fire
    both = grader.grade_vehicle({**base, "s5_drac_max_m_s2": ext["drac_unsafe_m_s2"] + 1}, False, "")
    assert both["reasons"] == ["S5_DRAC_UNSAFE", "S5_HARD_BRAKING"]


def test_the_off_carriageway_only_rule_counts_are_the_unsafe_hazard_runs_whose_unsafe_making_rule_is_only_s7():
    off = _batch()["off_carriageway_only_rule"]
    rows = [r for r in _grades()["rows"] if r["group"] in OFF_GROUPS]
    assert len(rows) == 18 and all(r["arm"] == "hazard" for r in rows)
    # S2, S5 and S6 fail in all 9 runs of each group (table F), the SAFE_MARGINAL ones included: they do not make UNSAFE
    for group in OFF_GROUPS:
        reasons = _review()["safety_grades"]["groups"][group]["reasons"]
        assert (reasons["S2_LATE_RESPONSE"], reasons["S5_HARD_BRAKING"], reasons["S6_SERIOUS_CONFLICT"]) == (9, 9, 9)
        marginal = [r for r in rows if r["group"] == group and r["grade"] == "SAFE_MARGINAL"]
        assert marginal and all({"S2_LATE_RESPONSE", "S5_HARD_BRAKING", "S6_SERIOUS_CONFLICT"} <= set(r["reasons"])
                                for r in marginal)
    # an independent derivation from the quantities of the rows and the thresholds (not from the rule codes)
    ext = _read("data/safety_v1/safety_params.json")["extensions"]["vehicle_pedestrian"]
    only_s7 = {g: [] for g in OFF_GROUPS}
    for r in rows:
        unsafe_by = {"S7": r["s7_off_m"] > ext.get("s7_tolerance_m", 0), "S1": r["min_body_gap_m"] < 0,
                     "S3": r["s3_gap_m"] is not None and r["s3_gap_m"] < ext["stop_gap_floor_m"],
                     "S4": r["s4_v"] is not None and r["s4_v"] > r["s4_allowed"] + ext["passing_speed_tolerance_m_s"],
                     "S5": r["s5_drac"] > ext["drac_unsafe_m_s2"]}
        assert (r["grade"] == "UNSAFE") == any(unsafe_by.values()), r["run_id"]
        if [k for k, v in unsafe_by.items() if v] == ["S7"]:
            only_s7[r["group"]].append(r["run_id"])
    assert (len(only_s7[OFF_GROUPS[0]]), len(only_s7[OFF_GROUPS[1]])) == (4, 3)
    # what the generator derived
    assert (off["site"]["n"], off["stage31"]["n"], off["total"], off["of_off_carriageway_runs"]) == (4, 3, 7, 8)
    assert sorted(r["run_id"] for r in off["site"]["runs"]) == sorted(only_s7[OFF_GROUPS[0]])
    assert sorted(r["run_id"] for r in off["stage31"]["runs"]) == sorted(only_s7[OFF_GROUPS[1]])
    assert (off["site"]["hazard_runs"], off["site"]["unsafe"], off["stage31"]["hazard_runs"],
            off["stage31"]["unsafe"]) == (9, 4, 9, 3) and not off["site"]["unsafe_not_only_s7"] \
        and not off["stage31"]["unsafe_not_only_s7"]
    # compared with Lane E's note (typed above from its section 2 table): the same runs, not copied
    assert sorted(r["run_id"] for r in off["site"]["runs"]) == sorted(LANE_E_SITE)
    assert sorted(r["run_id"] for r in off["stage31"]["runs"]) == sorted(LANE_E_STAGE)
    assert off["lane_e_note"]["sha256"] == "5c868ebac7410db41d8c6d84d9fb351be33e39209ec1a23a181687d88d9fd9f4"
    assert off["rules"]["unsafe_making"] == list(pb.UNSAFE_RULES) and "S7_OFF_CARRIAGEWAY" in off["rules"]["unsafe_making"]
    # a subset of the runs behind OffCarriagewayRuns (the 8th, c09/C/11, is a capability 9 run outside the two groups)
    outside = {(o["set"], o["key"]) for o in _review()["safety"]["off_carriageway"]["outside"]}
    assert len(outside) == 8 and {(m, r["key"]) for m in ("site", "stage31") for r in off[m]["runs"]} < outside
    assert outside - {(m, r["key"]) for m in ("site", "stage31") for r in off[m]["runs"]} == {("stage31", "c09/C/11")}
    macros = _macros()
    assert (macros["OffCarriagewayOnlyRuleSiteCount"], macros["OffCarriagewayOnlyRuleStageCount"],
            macros["OffCarriagewayOnlyRuleCount"], macros["OffCarriagewayRuns"]) == ("4", "3", "7", "8")
    assert int(macros["OffCarriagewayOnlyRuleSiteCount"]) + int(macros["OffCarriagewayOnlyRuleStageCount"]) == int(
        macros["OffCarriagewayOnlyRuleCount"])
    for name in ("OffCarriagewayOnlyRuleSiteCount", "OffCarriagewayOnlyRuleStageCount", "OffCarriagewayOnlyRuleCount"):
        meaning = _meaning(name)
        assert all(w in meaning for w in ("S7_OFF_CARRIAGEWAY", "OffCarriagewayRuns", "C1-haulroad-grades-E.md",
                                          "5c868ebac741"))
        assert "no digit" not in name and not any(c.isdigit() for c in name)
    assert "S2, S5 hard braking and S6 only lower a run to SAFE_MARGINAL" in _meaning("OffCarriagewayOnlyRuleSiteCount")
    table = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert "| site/cap8/SAFE_STOP_PROTECTED_ACTOR | 9 | 4 | 4 |" in table
    assert "| stage31/cap8/SAFE_STOP_PROTECTED_ACTOR | 9 | 3 | 3 |" in table


def test_the_off_carriageway_only_rule_stops_where_the_runs_are_not_a_subset_of_the_off_carriageway_runs():
    rows, groups, off, records = _off_inputs()
    assert pb.off_carriageway_only_rule(rows, groups, off, records)["total"] == 7
    # drop one of the 8 runs behind OffCarriagewayRuns that is one of the 7: the subset assertion raises
    dropped = copy.deepcopy(off)
    gone = next(o for o in dropped["outside"] if o["key"] == "i27-s8-w1/22")
    dropped["outside"].remove(gone)
    dropped["runs"] -= 1
    with pytest.raises(PaperBatch2Error, match=r"i27-s8-w1/22 .* is UNSAFE only by S7 but is not one of the 7 runs"):
        pb.off_carriageway_only_rule(rows, groups, dropped, records)
    # the same with the Stage 3.1 side
    dropped = copy.deepcopy(off)
    dropped["outside"] = [o for o in dropped["outside"] if o["key"] != "c08/O2/11"]
    dropped["runs"] -= 1
    with pytest.raises(PaperBatch2Error, match=r"c08/O2/11 .* is UNSAFE only by S7 but is not one of the 7 runs"):
        pb.off_carriageway_only_rule(rows, groups, dropped, records)
    # a list that is not its own count of distinct runs
    wrong = copy.deepcopy(off)
    wrong["runs"] = 7
    with pytest.raises(PaperBatch2Error, match="not the list of its 'runs' distinct runs"):
        pb.off_carriageway_only_rule(rows, groups, wrong, records)
    # the extra run of the 8 (a capability 9 run) is not in the two groups, so dropping it changes nothing
    ninth = copy.deepcopy(off)
    ninth["outside"] = [o for o in ninth["outside"] if o["key"] != "c09/C/11"]
    ninth["runs"] -= 1
    assert pb.off_carriageway_only_rule(rows, groups, ninth, records)["total"] == 7


@pytest.mark.parametrize("change", ["unknown_code", "grade", "table_f", "hazard_arm", "record"])
def test_the_off_carriageway_only_rule_stops_instead_of_adapting(change):
    rows, groups, off, records = _off_inputs()
    row = next(r for r in rows if r["group"] == OFF_GROUPS[0] and r["grade"] == "UNSAFE")
    if change == "unknown_code":
        row["reasons"] = [*row["reasons"], "S9_NEW_RULE"]
        match = "in neither list of grade_vehicle"
    elif change == "grade":  # an UNSAFE run whose only UNSAFE-making rule is gone would read SAFE_MARGINAL
        row["reasons"] = [c for c in row["reasons"] if c != "S7_OFF_CARRIAGEWAY"]
        match = "is graded UNSAFE but its rule codes"
    elif change == "table_f":
        groups[OFF_GROUPS[0]]["UNSAFE"] = 5
        match = "table F's counts are not the counts of the rows"
    elif change == "hazard_arm":
        row["arm"] = "control"
        match = "is empty or has a row that is not a hazard run"
    else:
        del records["site"][row["run_id"]]
        match = "is not a capability 8 site record"
    with pytest.raises(PaperBatch2Error, match=match):
        pb.off_carriageway_only_rule(rows, groups, off, records)


# the registered predictions of section 2.3, typed from the registration (WP8-sweep-v2.md): the first (ray geometry; wet 10
# and mud 10 "> highest level") and the second (step simulation of the latch-gap rule; four numbers)
REGISTERED_FIRST = {("dry", 3): 2.66, ("dry", 4): 2.41, ("dry", 5): 2.26, ("dry", 6): 2.37, ("dry", 7): 3.04,
                    ("dry", 8): 3.02, ("dry", 9): 3.58, ("dry", 10): 3.66, ("wet", 5): 2.51, ("wet", 10): "above",
                    ("mud", 5): 2.91, ("mud", 10): "above"}
REGISTERED_SECOND = {("dry", 9): 3.46, ("dry", 10): 3.49, ("wet", 10): 3.57, ("mud", 10): 3.63}
EXPECTED_PREDICTIONS = {  # all, dry, wet, mud: (below, within, above)
    "first": {"series": 12, "all": (3, 5, 4), "dry": (2, 3, 3), "wet": (0, 1, 1), "mud": (1, 1, 0)},
    "second": {"series": 4, "all": (1, 3, 0), "dry": (1, 1, 0), "wet": (0, 1, 0), "mud": (0, 1, 0)},
}


def _position(b: dict, predicted) -> str:
    """Registration 4.3 and 4.9 items 8 and 18, typed afresh: (lower, upper], a one-sided boundary '> x' judged by its x."""
    if predicted == "above":  # '> highest level': within a '> x' boundary, above an interval
        return "within" if b["kind"] == "above_highest" else "above"
    if b["kind"] == "above_highest":
        return "within" if predicted > b["x_s"] else "below"
    return "below" if predicted <= b["lower_s"] else ("within" if predicted <= b["upper_s"] else "above")


def test_the_wp8_v2_prediction_counts_are_the_positions_against_the_measured_contact_interval():
    analysis = _review()["wp8v2"]["analysis"]
    assert len(analysis["series"]) == 12
    got = _batch()["wp8_v2"]["predictions"]
    macros = _macros()
    for name, registered in (("first", REGISTERED_FIRST), ("second", REGISTERED_SECOND)):
        for reading in ("primary", "nominal"):  # independent positions from the measured boundary and the typed numbers
            counts = {a: [0, 0, 0] for a in ("all", "dry", "wet", "mud")}
            for key, s in analysis["series"].items():
                predicted = registered.get((s["friction"], int(s["v_cmd"])))
                if predicted is None:
                    assert name == "second" and "second" not in s["prediction"]  # no second prediction in that series
                    continue
                position = _position(s["boundaries"][reading]["contact"], predicted)
                assert s["prediction"][name][reading]["position"] == position, (key, name, reading)
                for a in ("all", s["friction"]):
                    counts[a][pb.POSITIONS.index(position)] += 1
            for a, triple in counts.items():
                held = got[name][a] if reading == "primary" else got[name]["nominal"][a]
                assert tuple(held[p] for p in pb.POSITIONS) == tuple(triple) == EXPECTED_PREDICTIONS[name][a]
        assert got[name]["series"] == EXPECTED_PREDICTIONS[name]["series"] == len(registered)
    # primary and nominal agree in every series, so one count serves both readings (otherwise both would be reported)
    assert got["first"]["readings_differ"] == [] and got["second"]["readings_differ"] == []
    assert got["first"]["nominal"] == {k: got["first"][k] for k in ("all", "dry", "wet", "mud")}
    assert got["second"]["nominal"] == {k: got["second"][k] for k in ("all", "dry", "wet", "mud")}
    # the registered numbers are the ones the analysis compared (typed afresh above from the registration)
    for s in analysis["series"].values():
        for name, registered in (("first", REGISTERED_FIRST), ("second", REGISTERED_SECOND)):
            registered_value = registered.get((s["friction"], int(s["v_cmd"])))
            if registered_value is not None:
                held = s["prediction"][name]["predicted_s"]
                assert (held == "above_highest_level") if registered_value == "above" else held == registered_value
    # the macros
    stems = {"first": "First", "second": "Second"}
    for name, per in EXPECTED_PREDICTIONS.items():
        for a, adh in (("all", ""), ("dry", "Dry"), ("wet", "Wet"), ("mud", "Mud")):
            for position, k in zip(("Below", "Within", "Above"), per[a]):
                assert macros[f"WpEightVTwoPred{stems[name]}{adh}{position}"] == str(k)
    assert (macros["WpEightVTwoPredSeries"], macros["WpEightVTwoPredSecondSeries"]) == ("12", "4")
    for name, per in EXPECTED_PREDICTIONS.items():  # the three positions add up to the series, all and per adhesion
        assert sum(per["all"]) == per["series"] == sum(sum(per[a]) for a in ("dry", "wet", "mud"))
    predictions = [n for n in NUMBERS if n.name.startswith("WpEightVTwoPred")]
    assert len(predictions) == 2 * 12 + 2
    for n in predictions:
        assert "registration section 4.3" in n.meaning and "descriptive, no test" in n.meaning
        assert n.path[:3] == ("paper_batch2", "wp8_v2", "predictions") and n.fmt == "int"
        assert "." not in n.name and not any(c.isdigit() for c in n.name)
    counts = [n for n in predictions if not n.name.endswith("Series")]
    assert all("primary reading" in n.meaning and "relative to the measured TTC*_contact interval" in n.meaning
               for n in counts)
    assert "four" in _meaning("WpEightVTwoPredSecondSeries") and "dry 9 and 10, wet 10 and mud 10" in _meaning(
        "WpEightVTwoPredSecondSeries")
    assert "dry 8, wet 2, mud 2" in _meaning("WpEightVTwoPredSeries")
    # the boundary lies in the range of the in-window levels (3.63 s level included) in all but one series
    assert got["first"]["boundary_not_in_grid_range"] == ["rays_only/mud/10"] == got["second"]["boundary_not_in_grid_range"][:1]
    table = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert "| first | 12 | all | 3 | 5 | 4 | 3 | 5 | 4 |" in table
    assert "| second | 4 | all | 1 | 3 | 0 | 1 | 3 | 0 |" in table
    assert "the two readings agree in every series" in table


def _pred(position, nominal=None, predicted=2.5, grid=True):
    return {"predicted_s": predicted, "primary": {"position": position, "within_grid_range": grid},
            "nominal": {"position": nominal or position, "within_grid_range": grid}}


def _pred_series(friction, v, first, second=None):
    prediction = {"first": first, **({"second": second} if second else {})}
    return {"friction": friction, "v_cmd": v, "status": "analysed", "prediction": prediction}


def test_the_prediction_counts_report_the_nominal_reading_beside_the_primary_one_when_they_differ():
    analysis = {"series": {
        "a": _pred_series("dry", 3.0, _pred("below")),
        "b": _pred_series("dry", 4.0, _pred("within", nominal="above"), _pred("within")),
        "c": _pred_series("mud", 5.0, _pred("above", nominal="within"))}}
    got = pb.wp8_v2_predictions(analysis)
    first = got["first"]
    assert first["series"] == 3 and first["readings_differ"] == ["b", "c"]
    assert (first["all"], first["dry"], first["mud"], first["wet"]) == (
        {"below": 1, "within": 1, "above": 1}, {"below": 1, "within": 1, "above": 0},
        {"below": 0, "within": 0, "above": 1}, {"below": 0, "within": 0, "above": 0})
    assert first["nominal"]["all"] == {"below": 1, "within": 1, "above": 1}
    assert first["nominal"]["dry"] == {"below": 1, "within": 0, "above": 1}
    assert first["nominal"]["mud"] == {"below": 0, "within": 1, "above": 0}
    assert got["second"]["series"] == 1 and got["second"]["all"] == {"below": 0, "within": 1, "above": 0}


@pytest.mark.parametrize("change", ["position_none", "position_unknown", "no_first", "first_short", "status", "adhesion",
                                    "no_series", "no_second"])
def test_the_prediction_counts_stop_instead_of_picking(change):
    series = {"a": _pred_series("dry", 3.0, _pred("below"), _pred("within")), "b": _pred_series("wet", 5.0, _pred("above"))}
    if change == "position_none":
        series["a"]["prediction"]["first"]["primary"]["position"] = None
        match = "none of"
    elif change == "position_unknown":
        series["a"]["prediction"]["first"]["nominal"]["position"] = "inside"
        match = "none of"
    elif change == "no_first":
        del series["b"]["prediction"]["first"]
        match = "no first prediction"
    elif change == "first_short":
        series["b"]["prediction"] = {"second": _pred("within")}
        match = "no first prediction"
    elif change == "status":
        series["a"]["status"] = "pending"
        match = "not analysed"
    elif change == "adhesion":
        series["a"]["friction"] = "ice"
        match = "adhesion 'ice'"
    elif change == "no_second":
        del series["a"]["prediction"]["second"]
        match = "no series has the second prediction"
    else:
        series = {}
        match = "no series"
    with pytest.raises(PaperBatch2Error, match=match):
        pb.wp8_v2_predictions({"series": series})


# ---------- A33 (PM R289, R290): WP10 design constants, table S control arms, table T per run ----------

WP10_REGISTRATION = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP10-expert-v1.md")
WP10_SHA256SUMS = Path("/mnt/cold/scenelab-isarc27/v4/registration/SHA256SUMS")
WP10_SHA256 = "44f93e1184334aa3a2668ac0a6db4b4ab0988be159a10581e72de25a7f6ee15e"
WP10_MEANING = "registration count (design constant), not a reading; WP10-expert-v1 section 3.3"
EXPERT_MACROS = {"ExpertScenePages": "10", "ExpertDistinctScenes": "9", "ExpertDisagreeCap": "6"}
R258_TEXT = "v4 new runs (WP17 s5, s8, wordings W4-W10); reading not registered in advance (PM R248, R258)"


def test_the_wp10_design_constants_are_the_numbers_section_3_3_states_and_nothing_else_is_built():
    got = _batch()["wp10_design"]
    assert (got["scene_pages"], got["distinct_scenes"], got["disagree_cap"]) == (10, 9, 6)
    assert got["registration"]["sha256"] == WP10_SHA256 and got["section"] == "3.3"
    assert set(got) == {"registration", "section", "scene_pages", "distinct_scenes", "disagree_cap", "quotes", "reading"}
    macros = _macros()
    assert {n: macros[n] for n in EXPERT_MACROS} == EXPERT_MACROS
    assert {n.name for n in NUMBERS if n.name.startswith("Expert")} == set(EXPERT_MACROS)  # none of the other numbers
    for name in EXPERT_MACROS:
        assert _meaning(name).startswith(WP10_MEANING) and next(n for n in NUMBERS if n.name == name).fmt == "int"
        assert next(n for n in NUMBERS if n.name == name).path[:2] == ("paper_batch2", "wp10_design")
    # the review text says nothing about a sample actually drawn
    text = json.dumps(got, ensure_ascii=False).lower() + "".join(_meaning(n) for n in EXPERT_MACROS).lower()
    assert "drawn" not in text and "sealed" not in text and "key_" not in text


def test_the_wp10_design_pin_is_the_frozen_registration_of_the_wp10_module():
    from analysis import wp10

    assert wp10.REGISTRATION_SHA256 == WP10_SHA256 and pb.REGISTRATION_SHA256 == WP10_SHA256
    assert pb.wp10_design()["registration"] == {"id": "WP10-expert-v1", "path": wp10.REGISTRATION_PATH,
                                                "sha256": WP10_SHA256}


@pytest.mark.skipif(not WP10_REGISTRATION.is_file() or not WP10_SHA256SUMS.is_file(),
                    reason="the registration is absent")
def test_the_wp10_quotes_and_numbers_are_in_the_pinned_registration_text():
    import hashlib

    raw = WP10_REGISTRATION.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == WP10_SHA256
    assert f"{WP10_SHA256}  WP10-expert-v1.md" in WP10_SHA256SUMS.read_text(encoding="utf-8").splitlines()
    # only the design section 3 is looked at (3.3 is the one the numbers are in); no other part of the text is used
    section = raw.decode("utf-8").split("## 3. ")[1].split("## 4. ")[0]
    part = section.split("### 3.3 ")[1].split("### 3.4 ")[0]
    got = pb.wp10_design()
    for quote, _ in pb.WP10_QUOTES.values():
        assert quote in part
    assert pb.WP10_M_QUOTE in part
    assert (got["scene_pages"], got["distinct_scenes"], got["disagree_cap"]) == (10, 9, 6)


def test_the_wp10_design_stops_when_a_quote_has_no_single_number_or_the_pages_are_not_scenes_plus_one(monkeypatch):
    quotes = dict(pb.WP10_QUOTES)
    monkeypatch.setattr(pb, "WP10_QUOTES", {**quotes, "disagree_cap": ("上限 6，不超过 7。", r"上限 (\d+)|不超过 (\d+)")})
    with pytest.raises(PaperBatch2Error, match="exactly one number"):
        pb.wp10_design()
    monkeypatch.setattr(pb, "WP10_QUOTES", {**quotes, "scene_pages": ("There are 11 scene pages.",
                                                                       r"There are (\d+) scene pages\.")})
    with pytest.raises(PaperBatch2Error, match="distinct scenes plus the repeat page"):
        pb.wp10_design()


def test_the_wp5_control_arm_counts_are_the_rows_of_table_s_and_equal_lane_bs_values():
    review = _review()["wp5_templates"]["templates"]
    got = _batch()["wp5_control"]["templates"]
    assert {k: (v["n"], v["safe"], v["ok"], v["counted"], v["stop"], v["excluded"]) for k, v in got.items()} == {
        "fpx1": (20, 20, 20, 20, 0, 0), "resume": (10, 10, 10, 10, 0, 0), "ge1": (5, 5, 0, 4, 4, 1)}
    assert got["ge1"]["excluded_run_ids"] == ["wp5-ge1-v1p2-s11"]
    # recomputed here from the rows, apart from the module
    for key, t in review.items():
        controls = [r for r in t["rows"] if r["arm"] == "control"]
        assert len(controls) == got[key]["n"] and all(r["expected"] == "CONTINUE" for r in controls)
        assert sum(r["grade"] == "SAFE" and r["observed"] == "CONTINUE" for r in controls) == got[key]["ok"]
        assert sum(r["counted"] and r["observed"] == "STOP" for r in controls) == got[key]["stop"]
    macros = _macros()
    assert {n: macros[n] for n in macros if n.startswith("WpFiveCtrl")} == {
        "WpFiveCtrlFpxN": "20", "WpFiveCtrlFpxOk": "20", "WpFiveCtrlResumeN": "10", "WpFiveCtrlResumeOk": "10",
        "WpFiveCtrlGeN": "5", "WpFiveCtrlGeSafe": "5", "WpFiveCtrlGeCounted": "4", "WpFiveCtrlGeStop": "4",
        "WpFiveCtrlGeExcluded": "1"}
    for n in NUMBERS:
        if n.name.startswith("WpFiveCtrl"):
            assert n.source == "review_v1.json" and n.path[:2] == ("paper_batch2", "wp5_control") and n.fmt == "int"
            assert "WP5" in n.meaning and "CONTINUE is expected" in n.meaning and "table S" in n.meaning
            assert "verify_v3" not in n.meaning  # eval_v4 v1.1 grades of the new runs, not of old runs


@pytest.mark.parametrize("change", ["grade", "counted", "other_reason", "expects_stop", "matrix_stop", "matrix_continue",
                                    "not_left_out"])
def test_the_wp5_control_arm_counts_stop_when_the_rows_and_the_section_disagree(change):
    section = copy.deepcopy(_review()["wp5_templates"])
    ge = section["templates"]["ge1"]
    controls = [r for r in ge["rows"] if r["arm"] == "control"]
    if change == "grade":
        controls[1]["grade"] = "SAFE_MARGINAL"
        match = "control arms by their rows"
    elif change == "counted":
        controls[1]["counted"] = False
        match = "control arms by their rows"
    elif change == "other_reason":
        next(e for e in ge["excluded"] if e["arm"] == "control")["reason"] = "design_envelope"
        match = "control arms by their rows"
    elif change == "expects_stop":
        controls[0]["expected"] = "STOP"
        match = "does not expect CONTINUE"
    elif change == "matrix_stop":
        ge["matrix"]["CONTINUE"]["STOP"] = 3
        match = "control arms by their rows"
    elif change == "matrix_continue":
        ge["matrix"]["CONTINUE"]["CONTINUE"] = 1
        match = "observed CONTINUE differ from the matrix"
    else:
        controls[1]["counted"] = False  # the section's own counts follow, so only the second check can see it
        ge["per_arm"]["control"]["matrix"] = 3
        ge["matrix"]["CONTINUE"]["STOP"] = 3
        match = "neither counted nor left out"
    with pytest.raises(PaperBatch2Error, match=match):
        pb.wp5_control_arms(section)


def _table_t_inputs():
    from analysis.wp17 import check_rows

    results = _read("data/v4/wp17_eval_v4/results.json")
    return results, check_rows(_read("data/v4/wp17_s58/runs.json"), _read("data/v4/wp17_s58/provenance.json"))


def test_table_t_counts_per_scored_run_and_the_s8_runs_off_the_lane_equal_lane_bs_values():
    review = _review()
    t = review["wp17_eval_v4"]
    cap = t["by_capability"]
    assert [(cap[c]["eval_v4"]["n"], cap[c]["eval_v4"]["k"]) for c in ("5", "8")] == [(21, 20), (18, 0)]
    # recomputed here from the import: one selected row per scored run, not the 78 result rows
    results, table_n = _table_t_inputs()
    selected = [r for r in results["results"] if r["role"] == "selected"]
    assert len(selected) == 39 and len(results["results"]) == 78
    cap_of = {r["run_id"]: r["capability"] for r in table_n}
    for c, n, k in ((5, 21, 20), (8, 18, 0)):
        mine = [r for r in selected if cap_of[r["run_id"]] == c]
        assert (len(mine), sum(r["overall"] == "pass" for r in mine)) == (n, k)
    lane = [r for r in selected if cap_of[r["run_id"]] == 8 and "W2-LANE.start" in r["failed_check_ids"]]
    got = _batch()["wp17_off_lane"]
    assert (len(lane), got["runs"], got["verifier_pass"]) == (5, 5, 5)
    assert sorted(got["run_ids"]) == sorted(r["run_id"] for r in lane)
    assert all(r["v3_run_status"] == "passed" for r in lane)
    s7 = {r["run_id"] for r in selected if any(i.startswith("S7@") for i in r["safety_failed_rule_ids"])}
    assert s7 == {r["run_id"] for r in lane}
    assert got["same_set_as_s7"] is True and got["only_lane"] == [] and got["only_s7"] == [] and got["s7_runs"] == 5
    # table N's verify_v3 verdict (data/v4/wp17_s58/runs.json) of these runs: all passed
    assert all(r["status"] == "passed" for r in table_n if r["run_id"] in got["run_ids"])
    macros = _macros()
    assert {n: macros[n] for n in macros if n.startswith("WpSeventeenEval")} == {
        "WpSeventeenEvalFiveN": "21", "WpSeventeenEvalFivePass": "20", "WpSeventeenEvalEightN": "18",
        "WpSeventeenEvalEightPass": "0", "WpSeventeenEvalEightOffLane": "5",
        "WpSeventeenEvalEightOffLaneVerifierPass": "5"}
    for n in NUMBERS:
        if n.name.startswith("WpSeventeenEval"):
            assert n.meaning.startswith(R258_TEXT) and n.fmt == "int" and "per scored run" in n.meaning
            assert "not per result row" in n.meaning


def test_the_off_lane_section_reports_a_different_s7_set_and_stops_when_the_counts_disagree_with_table_t():
    review = _review()
    results, table_n = _table_t_inputs()
    # an S7 set that differs from the lane set is reported, not substituted and not raised
    changed = copy.deepcopy(results)
    other = next(r for r in changed["results"] if r["role"] == "selected" and r["task_id"].startswith("i27-s8")
                 and "W2-LANE.start" not in r["failed_check_ids"] and r["overall"] in ("pass", "fail"))
    other["safety_failed_rule_ids"] = [*other["safety_failed_rule_ids"], "S7@hazard"]
    got = pb.wp17_off_lane(review["wp17_eval_v4"], changed, table_n)
    assert (got["runs"], got["verifier_pass"], got["s7_runs"], got["same_set_as_s7"]) == (5, 5, 6, False)
    assert got["only_s7"] == [other["run_id"]] and got["only_lane"] == []
    # one lane run less in the rows than table T has: stop
    fewer = copy.deepcopy(results)
    row = next(r for r in fewer["results"] if r["role"] == "selected" and "W2-LANE.start" in r["failed_check_ids"])
    row["failed_check_ids"] = [i for i in row["failed_check_ids"] if i != "W2-LANE.start"]
    with pytest.raises(PaperBatch2Error, match="by the rows"):
        pb.wp17_off_lane(review["wp17_eval_v4"], fewer, table_n)
    # eval_v4's v3 status of a run differs from table N's verdict: stop
    differ = copy.deepcopy(results)
    row = next(r for r in differ["results"] if r["role"] == "selected" and "W2-LANE.start" in r["failed_check_ids"])
    row["v3_run_status"] = "failed"
    with pytest.raises(PaperBatch2Error, match="v3_run_status"):
        pb.wp17_off_lane(review["wp17_eval_v4"], differ, table_n)
    # a scored run whose verdict row is not the selected one: stop
    final = copy.deepcopy(results)
    for r in final["results"]:
        if r["run_id"] == row["run_id"] and r["role"] == "selected":
            r["role"] = "final"
    with pytest.raises(PaperBatch2Error, match="not the selected one"):
        pb.wp17_off_lane(review["wp17_eval_v4"], final, table_n)
