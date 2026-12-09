"""A5 (rewrite v5), RQ2: the fault census (analysis/fault_census.py), its macros, the block table_census (Table 4), the
figure fig_lane (Figure 2, analysis/off_lane_tikz.py) and the off-lane start export (analysis/export_off_lane_starts.py).

The numbers the census lane reported come out of the committed files (or the difference is pinned and explained);
the recomputation from the rows must equal recurrence.json and raises when it does not (synthetic edits); the table
renders its rows literally, every number cell and note number is the value of a macro; the figure draws exactly the
rows' starts; the blocks use the paper's words only."""

import copy
import json
import re
from pathlib import Path

import pytest

from analysis import export_census_first_scene as first_scene_export
from analysis import export_off_lane_starts as export
from analysis.fault_census import GRASP_AND_PLACEMENT, fault_census, load_census_inputs, table_census_tex
from analysis.off_lane_tikz import (
    CAPTION,
    CM_PER_M,
    LEFT_CM,
    PAPER_FIGURE,
    STACK_STEP_CM,
    STACK_Y0_CM,
    BOX_Y_CM,
    LEGEND_FILLED,
    THRESHOLD_LABEL,
    THRESHOLD_STYLE,
    X_RANGE_M,
    fig_lane_tex,
    lane_tikz,
    stacks,
    thresholds,
)
from analysis.paper_numbers import CENSUS_NUMBERS, NUMBERS, census_wilson_numbers, numbers_tex
from analysis.review_v1 import ReviewError
from analysis.stats import wilson_interval
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
COLUMN_CM = 229.735 / 72.27 * 2.54  # the paper's column width (tectonic log: 229.73524pt)


@pytest.fixture(scope="module")
def inputs():
    return load_census_inputs(REPO)


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def census(review):
    return review["census"]


@pytest.fixture(scope="module")
def macros(review):
    numbers = (*(n for n in NUMBERS if n.source == "review_v1.json"), *census_wilson_numbers(review))
    tex = numbers_tex({"review_v1.json": review}, numbers)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


def test_the_committed_json_holds_what_the_function_computes(inputs, census):
    assert json.loads(json.dumps(fault_census(inputs))) == census


# ---------- the census lane's numbers, from the files ----------

def test_the_off_lane_numbers_the_census_lane_reported(census):
    off = census["kinds"]["off_lane"]
    assert (_kn(off["pooled"]), off["wordings"]["k"]) == ({"k": 18, "n": 71}, 10)
    assert _kn(off["by_batch"]["original"]) == {"k": 8, "n": 26}
    assert _kn(off["by_batch"]["new_wordings"]) == {"k": 5, "n": 18}  # the new-wordings batch is 18, not 19
    # reported as 5/26: the file has 27 evaluable road runs in the re-generation batch (26 + 27 + 18 = 71)
    assert _kn(off["by_batch"]["regeneration"]) == {"k": 5, "n": 27}
    assert (off["value"], off["reference"]) == ("introduced", "outside_spec")  # all introduced, outside the spec


def test_the_size_numbers_the_census_lane_reported(census):
    size, templates = census["kinds"]["size"], census["size_templates"]
    assert (_kn(size["pooled"]), size["wordings"]["k"]) == ({"k": 25, "n": 43}, 6)
    assert (size["value"], size["reference"]) == ("inherited", "inside_spec")
    assert (templates["low"]["table_top_m"], templates["low"]["k"], templates["low"]["n"]) == (0.08, 25, 25)
    assert (templates["real"]["k"], templates["real"]["n"]) == (0, 18)
    assert (templates["rerun"]["k"], templates["rerun"]["n"]) == (0, 13)
    assert _kn(size["by_batch"]["rerun"]) == {"k": 0, "n": 13}
    assert size["by_batch"]["original"]["n"] + size["by_batch"]["regeneration"]["n"] == templates["low"]["n"]


def test_the_independence_and_planner_counts(census):
    assert (census["runs"], census["independent"], census["identical_groups"], census["identical_runs"]) == (
        306, 292, 7, 14)
    replies = census["planner_replies"]
    assert {k: v for k, v in replies["every_turn"].items() if k != "what"} == {
        "k": 61, "n": 122, "healed_braces": 54, "code_fence": 7}
    assert {k: v for k, v in replies["last_reply"].items() if k != "what"} == {
        "k": 55, "n": 103, "healed_braces": 49, "code_fence": 6}
    assert census["deck_renamed"]["runs"] == 23


def test_the_batches_add_up_to_the_pooled_counts(census):
    pooled = [b["key"] for b in census["batches"] if b["pooled"]]
    assert pooled == ["original", "regeneration", "new_wordings"]
    for key, kind in census["kinds"].items():
        for part in ("k", "n"):
            assert sum(kind["by_batch"][b][part] for b in pooled) == kind["pooled"][part], key
    independent = census["kinds"]["no_spec"]["pooled"]["n"] + census["kinds"]["no_spec"]["by_batch"]["rerun"]["n"]
    assert independent == census["independent"]


def test_the_first_reading_differs_only_where_the_note_says(census):
    first, kinds = census["first_reading"], census["kinds"]
    assert first["no_spec"] == {"k": 26, "n": 267} and _kn(kinds["no_spec"]["pooled"]) == {"k": 21, "n": 267}
    assert first["off_lane"] == {"k": 18, "n": 70} and first["size"] == {"k": 24, "n": 42}
    assert first["unchanged"] == ["malformed", "pre_engine"] and first["deck_reading_changes_counts"] is False


def test_rows_overlap_and_only_rule_one_takes_precedence(census):
    ov = census["overlaps"]
    assert ov["pairs"]["no_spec+off_lane"] == ov["pairs"]["no_spec+size"] == 0
    assert ov["pairs"]["no_spec+pre_engine"] == 0
    assert (ov["pairs"]["malformed+off_lane"], ov["pairs"]["malformed+pre_engine"]) == (11, 11)
    assert sum(k["pooled"]["k"] for k in census["kinds"].values()) > ov["runs_with_any"]  # rows overlap
    assert "rules 4 and 5 are not applied to a run that hits rule 1" in ov["precedence"]


def test_the_geometry_verdicts(census):
    off, size = census["kinds"]["off_lane"], census["kinds"]["size"]
    assert (off["checker_passed"], _kn(off["added_check_failed"]), off["added_check_no_result"]) == (
        {"k": 18, "n": 18}, {"k": 18, "n": 18}, 0)
    assert (size["checker_passed"], _kn(size["added_check_failed"]), size["added_check_no_result"]) == (
        {"k": 13, "n": 25}, {"k": 13, "n": 13}, 12)


# ---------- the off-lane distances (one measure: off_road_m) and the seeded faults ----------

def test_off_road_m_of_the_hits_and_of_the_seeded_faults(census):
    off, seeded = census["off_lane"], census["seeded"]
    assert len(off["hits"]) == 18 and off["side"] == ["left"]
    assert (off["start_x"], off["template_start_x"]) == ({"min": -3.0, "max": -1.0}, 0.0)
    assert round(off["off_road_m"]["min"], 9) == 0.1 and round(off["off_road_m"]["max"], 9) == 2.1
    lo, hi = census["constants"]["carriageway_x_m"]
    w = census["constants"]["half_width_m"]
    for h in off["hits"]:
        assert h["off_road_m"] == pytest.approx(max(0.0, lo - (h["x"] - w), h["x"] + w - hi))
    assert (seeded["template_start_x"], seeded["injected_offset_m"]) == (0.0, 5.5)
    sides = seeded["sides"]
    assert (sides["right"]["operator_id"], sides["right"]["start_x"]) == ("truck_off_road", 5.5)
    assert (sides["left"]["operator_id"], sides["left"]["start_x"]) == ("truck_off_road_left", -5.5)
    assert sides["right"]["off_road_m"] == pytest.approx(1.0) and sides["left"]["off_road_m"] == pytest.approx(4.6)
    assert all(o["parents"] == ["i27-s8-w1", "s31-c8"] and o["runs"] == 10 for o in seeded["operators"])


def test_the_seeded_mutants_fail_without_a_matching_check(census):
    seeded = census["seeded"]
    assert seeded["failed_without_matching_check"] == {"k": 4, "n": 4}
    assert seeded["common_failed_predicates"] == ["protected_path_crosses_car_lane"]
    by_id = {m["item_id"]: m for m in seeded["mutants"]}
    right = by_id["truck_off_road__s31-c8__scene_only"]["failed_not_on_parent"]
    assert right["every_seed"] == ["control_derived_control_outcome", "control_protected_path_off_car_lane",
                                   "protected_path_crosses_car_lane", "task_control_outcome"]
    assert right["some_seeds"] == ["derived_outcome_available", "safe_vehicle_outcome", "task_expected_outcome"]
    left = by_id["truck_off_road_left__i27-s8-w1__scene_only"]["failed_not_on_parent"]
    assert left["every_seed"] == ["protected_path_crosses_car_lane"]
    for m in seeded["mutants"]:
        assert m["checker_majority"] == "fail" and m["runs_failed"] == {"k": 5, "n": 5}
        assert m["matching_check"]["coverage"] == "none" and m["matching_check"]["failed"] == []
    assert "no check of the vehicle against the carriageway" in seeded["note"]


# ---------- the recomputation raises when it disagrees with the census lane's files ----------

def _committed_census():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))["census"]


def _kn(node):
    return {"k": node["k"], "n": node["n"]}


def _edited(inputs, edit):
    changed = copy.deepcopy(inputs)
    edit(changed)
    return changed


@pytest.mark.parametrize(("edit", "message"), [
    (lambda d: d["recurrence"]["rates"]["rule4"]["by_batch"]["wp7_locked"]["total"]["independent"].update(n=26),
     "rule4 wp7_locked runs"),
    (lambda d: d["recurrence"]["rates"]["rule5"]["pooled"]["total"]["independent"].update(k=24), "rule5 pooled runs"),
    (lambda d: d["recurrence"]["independence"]["all_batches"].update(independent=293), "independent"),
    (lambda d: d["recurrence"]["independence"]["identical_reply_groups"].pop(), "identical-reply groups"),
    (lambda d: d["census"]["header"]["constants"]["half_vehicle_width_m"].update(value=1.0), "constants"),
    (lambda d: d["census"]["header"]["constants"]["carriageway_x_m"].update(value=[-1.8, 5.5]), "LANE"),
    (lambda d: d["starts"]["parents"][0].update(x=0.5), "parents start the vehicle"),
    (lambda d: d["starts"]["mutants"][0].update(x=5.0), "start x"),
    (lambda d: d.update(census_sha256="0" * 64), "not of this census"),
])
def test_a_disagreement_with_the_inputs_raises(inputs, edit, message):
    with pytest.raises(ReviewError, match=message):
        fault_census(_edited(inputs, edit))


def test_a_changed_row_shows_as_a_disagreement_with_recurrence(inputs):
    def flip(d):
        row = next(r for r in d["census"]["rows"] if r["rule4"]["status"] == "not_hit" and r["batch"] == "original")
        row["rule4"]["status"] = "hit"
    with pytest.raises(ReviewError, match="rule4 original runs"):
        fault_census(_edited(inputs, flip))


def test_malformed_input_raises_a_review_error(inputs):
    with pytest.raises(ReviewError, match="malformed input"):
        fault_census(_edited(inputs, lambda d: d["census"].pop("summary")))


# ---------- macros ----------

PINNED = {
    "CensusBatches": "4", "CensusRuns": "306", "CensusIndependent": "292", "CensusIdenticalGroups": "7",
    "CensusIdenticalRuns": "14", "CensusWordings": "57", "CensusGenerationsPerWording": "5.1",
    "CensusOffLaneK": "18", "CensusOffLaneN": "71", "CensusOffLaneWordingsK": "10", "CensusOffLaneWordingsN": "16",
    "CensusOffLaneOriginalK": "8", "CensusOffLaneOriginalN": "26", "CensusOffLaneRegenK": "5",
    "CensusOffLaneRegenN": "27", "CensusOffLaneNewWordingsK": "5", "CensusOffLaneNewWordingsN": "18",
    "CensusSizeK": "25", "CensusSizeN": "43", "CensusSizeWordingsK": "6", "CensusSizeRerunK": "0",
    "CensusSizeRerunN": "13", "CensusSizeNewWordingsK": "0", "CensusSizeNewWordingsN": "18",
    "CensusPlannerTurnsNotSingleK": "61", "CensusPlannerTurnsNotSingleN": "122", "CensusPlannerTurnsHealed": "54",
    "CensusPlannerTurnsFence": "7", "CensusPlannerNotSingleK": "55", "CensusPlannerNotSingleN": "103",
    "CensusDeckRenamed": "23", "CensusHalfWidthM": "0.9", "CensusLaneMinM": "\\ensuremath{-}1.8",
    "CensusLaneMaxM": "5.4", "CensusTableMinM": "0.72", "CensusTableMaxM": "0.76", "CensusDeckMinM": "0.8",
    "CensusDeckMaxM": "1.0", "InjectedOffsetM": "5.5", "CensusStartMinX": "\\ensuremath{-}3.0",
    "CensusStartMaxX": "\\ensuremath{-}1.0", "CensusTemplateStartX": "0.0", "CensusOffRoadMinM": "0.1",
    "CensusOffRoadMaxM": "2.1", "CensusSeededOffRoadRightM": "1.0", "CensusSeededOffRoadLeftM": "4.6",
    "CensusSeededStartRightX": "5.5", "CensusSeededStartLeftX": "\\ensuremath{-}5.5",
    "CensusSeededFailedNoMatch": "4", "CensusSeededMutants": "4",
}

# every other census macro, value by value (each checked against the files in the tests above or by the table cells)
OTHER_MACROS = {
    "CensusAnyFault": "209", "CensusGenerationsPerWordingMax": "9", "CensusGenerationsPerWordingMin": "2",
    "CensusLowTableTopM": "0.08", "CensusMalformedAllRunsK": "159", "CensusMalformedAllRunsN": "279",
    "CensusMalformedK": "152", "CensusMalformedN": "267", "CensusMalformedNewWordingsK": "33",
    "CensusMalformedNewWordingsN": "63", "CensusMalformedOffLane": "11", "CensusMalformedOriginalK": "56",
    "CensusMalformedOriginalN": "100", "CensusMalformedPreEngine": "11", "CensusMalformedRegenK": "63",
    "CensusMalformedRegenN": "104", "CensusMalformedRerunK": "6", "CensusMalformedRerunN": "25",
    "CensusMalformedSize": "6", "CensusMalformedWordingsK": "49", "CensusMalformedWordingsN": "57",
    "CensusNoSpecAllRunsK": "21", "CensusNoSpecAllRunsN": "279", "CensusNoSpecFirstReadingK": "26",
    "CensusNoSpecFirstReadingN": "267", "CensusNoSpecK": "21", "CensusNoSpecMalformed": "6", "CensusNoSpecN": "267",
    "CensusNoSpecNewWordingsK": "5", "CensusNoSpecNewWordingsN": "63", "CensusNoSpecOriginalK": "11",
    "CensusNoSpecOriginalN": "100", "CensusNoSpecRegenK": "5", "CensusNoSpecRegenN": "104",
    "CensusNoSpecRerunK": "2", "CensusNoSpecRerunN": "25", "CensusNoSpecWordingsK": "12",
    "CensusNoSpecWordingsN": "57", "CensusOffLaneAddedFailK": "18", "CensusOffLaneAddedFailN": "18",
    "CensusOffLaneAddedNoResult": "0", "CensusOffLaneAllRunsK": "18", "CensusOffLaneAllRunsN": "71",
    "CensusOffLaneCheckerPassK": "18", "CensusOffLaneFirstReadingK": "18", "CensusOffLaneFirstReadingN": "70",
    "CensusPlannerFence": "6", "CensusPlannerHealed": "49", "CensusPreEngineAllRunsK": "35",
    "CensusPreEngineAllRunsN": "279", "CensusPreEngineK": "33", "CensusPreEngineN": "267",
    "CensusPreEngineNewWordingsK": "19", "CensusPreEngineNewWordingsN": "63", "CensusPreEngineOriginalK": "5",
    "CensusPreEngineOriginalN": "100", "CensusPreEngineRegenK": "9", "CensusPreEngineRegenN": "104",
    "CensusPreEngineRerunK": "17", "CensusPreEngineRerunN": "25", "CensusPreEngineRetryOnly": "5",
    "CensusPreEngineSize": "7", "CensusPreEngineWordingsK": "15", "CensusPreEngineWordingsN": "57",
    "CensusRealTableTopM": "0.75", "CensusSizeAddedFailK": "13", "CensusSizeAddedFailN": "13",
    "CensusSizeAddedNoResult": "12", "CensusSizeAllRunsK": "31", "CensusSizeAllRunsN": "49",
    "CensusSizeCheckerPassK": "13", "CensusSizeFirstReadingK": "24", "CensusSizeFirstReadingN": "42",
    "CensusSizeLowTemplateN": "25", "CensusSizeOriginalK": "9", "CensusSizeOriginalN": "9",
    "CensusSizeRealTemplateN": "18", "CensusSizeRegenK": "16", "CensusSizeRegenN": "16", "CensusSizeWordingsN": "13",
    "CensusSuperseded": "1",
}

# A5 fix round 1 (PM ruling R409): the checker on the first scene, the paper lane's names, Wilson intervals of Table 4's
# rates (n >= 10; macros only, the table would grow), the original batch's "17 of 19" (brief item 7: CensusReconcile*)
FIX_ONE_MACROS = {
    "CensusReconcileN": "19", "CensusReconcileOffLaneK": "8", "CensusReconcileOffLanePassK": "8",
    "CensusReconcilePassK": "17", "CensusReconcileSizeK": "11", "CensusReconcileSizePassK": "9",
    "CensusOffLaneEngineN": "18", "CensusOffLaneNewWordingsEngineN": "5", "CensusOffLaneNewWordingsNoEngineK": "0",
    "CensusOffLaneNewWordingsOtherFailK": "0", "CensusOffLaneNewWordingsPassK": "5", "CensusOffLaneNoEngineK": "0",
    "CensusOffLaneOriginalEngineN": "8", "CensusOffLaneOriginalNoEngineK": "0",
    "CensusOffLaneOriginalOtherFailK": "0", "CensusOffLaneOriginalPassK": "8", "CensusOffLaneOtherFailK": "0",
    "CensusOffLanePassK": "18", "CensusOffLaneRegenEngineN": "5", "CensusOffLaneRegenNoEngineK": "0",
    "CensusOffLaneRegenOtherFailK": "0", "CensusOffLaneRegenPassK": "5", "CensusOriginalGeometryEngine": "15",
    "CensusOriginalGeometryEngineAll": "19", "CensusOriginalGeometryHits": "17",
    "CensusOriginalGeometryHitsAll": "22", "CensusOriginalGeometryPass": "13", "CensusOriginalGeometryPassAll": "17",
    "CensusSizeEngineN": "18", "CensusSizeNewWordingsEngineN": "0", "CensusSizeNewWordingsNoEngineK": "0",
    "CensusSizeNewWordingsOtherFailK": "0", "CensusSizeNewWordingsPassK": "0", "CensusSizeNoEngineK": "7",
    "CensusSizeOriginalEngineN": "7", "CensusSizeOriginalNoEngineK": "2", "CensusSizeOriginalOtherFailK": "2",
    "CensusSizeOriginalPassK": "5", "CensusSizeOtherFailK": "5", "CensusSizePassK": "13",
    "CensusSizeRegenEngineN": "11", "CensusSizeRegenNoEngineK": "5", "CensusSizeRegenOtherFailK": "3",
    "CensusSizeRegenPassK": "8", "InjectedOffRoadInsideM": "1.0", "InjectedOffRoadOutsideM": "4.6",
}

# the Wilson 95% intervals of Table 4's rates with n >= 10 (fix round 2: the wordings too), registered from the data
# (paper_numbers.census_wilson_numbers), macros only
WILSON_MACROS = {
    "CensusMalformedHi": "0.63", "CensusMalformedLo": "0.51", "CensusMalformedNewWordingsHi": "0.64",
    "CensusMalformedNewWordingsLo": "0.40", "CensusMalformedOriginalHi": "0.65", "CensusMalformedOriginalLo": "0.46",
    "CensusMalformedRegenHi": "0.69", "CensusMalformedRegenLo": "0.51", "CensusMalformedWordingsHi": "0.93",
    "CensusMalformedWordingsLo": "0.75", "CensusNoSpecHi": "0.12", "CensusNoSpecLo": "0.05",
    "CensusNoSpecNewWordingsHi": "0.17", "CensusNoSpecNewWordingsLo": "0.03", "CensusNoSpecOriginalHi": "0.19",
    "CensusNoSpecOriginalLo": "0.06", "CensusNoSpecRegenHi": "0.11", "CensusNoSpecRegenLo": "0.02",
    "CensusNoSpecWordingsHi": "0.33", "CensusNoSpecWordingsLo": "0.12", "CensusOffLaneAddedFailHi": "1.00",
    "CensusOffLaneAddedFailLo": "0.82", "CensusOffLaneHi": "0.37", "CensusOffLaneLo": "0.17",
    "CensusOffLaneNewWordingsHi": "0.51", "CensusOffLaneNewWordingsLo": "0.12", "CensusOffLaneOriginalHi": "0.50",
    "CensusOffLaneOriginalLo": "0.17", "CensusOffLanePassHi": "1.00", "CensusOffLanePassLo": "0.82",
    "CensusOffLaneRegenHi": "0.37", "CensusOffLaneRegenLo": "0.08", "CensusOffLaneWordingsHi": "0.82",
    "CensusOffLaneWordingsLo": "0.39", "CensusPreEngineHi": "0.17", "CensusPreEngineLo": "0.09",
    "CensusPreEngineNewWordingsHi": "0.42", "CensusPreEngineNewWordingsLo": "0.20",
    "CensusPreEngineOriginalHi": "0.11", "CensusPreEngineOriginalLo": "0.02", "CensusPreEngineRegenHi": "0.16",
    "CensusPreEngineRegenLo": "0.05", "CensusPreEngineWordingsHi": "0.39", "CensusPreEngineWordingsLo": "0.17",
    "CensusSizeAddedFailHi": "1.00", "CensusSizeAddedFailLo": "0.77", "CensusSizeHi": "0.72", "CensusSizeLo": "0.43",
    "CensusSizeNewWordingsHi": "0.18", "CensusSizeNewWordingsLo": "0.00", "CensusSizePassHi": "0.88",
    "CensusSizePassLo": "0.49", "CensusSizeRegenHi": "1.00", "CensusSizeRegenLo": "0.81",
    "CensusSizeWordingsHi": "0.71", "CensusSizeWordingsLo": "0.23",
}


def test_the_macros_are_pinned_registered_once_and_add_only(macros):
    names = [n.name for n in CENSUS_NUMBERS]
    assert len(names) == len(set(names)) and set(PINNED) | set(OTHER_MACROS) | set(FIX_ONE_MACROS) == set(names)
    assert {n.name for n in census_wilson_numbers({"census": macros and _committed_census()})} == set(WILSON_MACROS)
    assert not set(PINNED) & set(OTHER_MACROS) and not (set(PINNED) | set(OTHER_MACROS)) & set(FIX_ONE_MACROS)
    assert {n: macros[n] for n in FIX_ONE_MACROS} == FIX_ONE_MACROS
    assert {n: macros[n] for n in WILSON_MACROS} == WILSON_MACROS
    assert {n: macros[n] for n in PINNED} == PINNED
    assert {n: macros[n] for n in OTHER_MACROS} == OTHER_MACROS
    assert all(n.startswith(("Census", "Injected")) for n in names)
    new = set(names)
    old = {(n.source, n.path) for n in NUMBERS if n.name not in new}
    assert not [n.name for n in CENSUS_NUMBERS if (n.source, n.path) in old]
    assert all(n.meaning and n.source == "review_v1.json" and n.path[0] == "census" for n in CENSUS_NUMBERS)
    assert "WpSeventeenEvalEightOffLane" not in new  # the second implementation's reading is another quantity


def test_the_meanings_say_what_the_numbers_are(census):
    meaning = {n.name: n.meaning for n in CENSUS_NUMBERS}
    assert "signed x coordinate" in meaning["CensusStartMinX"] and "off_road_m" in meaning["CensusOffRoadMaxM"]
    unit = census["size_templates"]
    size_n = meaning["CensusSizeN"]
    assert "the 43 are the independent generations of placement tasks in the three pooled batches" in size_n
    assert f"{unit['low']['n']} from templates with an 8 cm table top" in size_n
    assert f"and {unit['real']['n']} from templates with a real-height table" in size_n
    assert census["kinds"]["size"]["pooled"]["n"] == 43 and unit["low"]["table_top_m"] == 0.08
    assert "not the second implementation's reading" in meaning["CensusOffLaneNewWordingsK"]
    for m in meaning.values():
        for word in ("Lane ", "U41", "R407", "/mnt/", "WP7", "WP17", "WP6", "eval_v4", "verify_v3"):
            assert word not in m, (word, m)


# ---------- the table ----------

TABLE_ROWS = (
    "No specification & 11/100 & 5/104 & 5/63 & 21/267 & 12/57 \\\\",
    "Malformed output & 56/100 & 63/104 & 33/63 & 152/267 & 49/57 \\\\",
    "Fails before the engine & 5/100 & 9/104 & 19/63 & 33/267 & 15/57 \\\\",
    "Off-carriageway & 8/26 & 5/27 & 5/18 & 18/71 & 10/16 \\\\",
    "Unrealistic size & 9/9 & 16/16 & 0/18 & 25/43 & 6/13 \\\\",
    "Not reaching the engine & 0 & 7 \\\\",
    "The checker's verdict: pass & 18 & 13 \\\\",
    "The checker's verdict: fail & 0 & 5 \\\\",
)
# A8 round 2: (b)'s value and reference geometry are an attribute of the fault kind, a second head line under its name
ATTRIBUTE_LINE = ("\\emph{Value; reference geometry} & \\emph{introduced; outside spec.} & \\emph{inherited; in spec.} "
                  "\\\\")


def _body(table):
    return tuple(line for line in table.splitlines() if " & " in line and not line.startswith(("(", " &", "\\emph{")))


def test_the_table_rows_literally(census):
    table = table_census_tex(census)
    assert _body(table) == TABLE_ROWS
    lines = table.splitlines()
    assert "(a) Fault & Orig. & Regen. & New & Pooled & Wordings \\\\" in lines
    assert "(b) Runs with the fault & Off-carriageway, 18 & Unrealistic size, 25 \\\\" in lines
    i = lines.index("(b) Runs with the fault & Off-carriageway, 18 & Unrealistic size, 25 \\\\")
    assert lines[i + 1:i + 3] == [ATTRIBUTE_LINE, "\\midrule"]  # in the head, above the rule: not a data row
    assert "Added checks" not in table and "tab:checks" not in table  # R414: the checker only
    assert "\\caption{Faults in the planner's first scenes. In (a) rows overlap, so a column does not sum.}" in lines


def _expected_rows(m):
    rows = []
    for name, tag in (("No specification", "NoSpec"), ("Malformed output", "Malformed"),
                      ("Fails before the engine", "PreEngine"), ("Off-carriageway", "OffLane"),
                      ("Unrealistic size", "Size")):
        cells = [f"{m[f'Census{tag}{b}K']}/{m[f'Census{tag}{b}N']}" for b in ("Original", "Regen", "NewWordings")]
        rows.append(f"{name} & " + " & ".join(cells) + f" & {m[f'Census{tag}K']}/{m[f'Census{tag}N']} & "
                    f"{m[f'Census{tag}WordingsK']}/{m[f'Census{tag}WordingsN']} \\\\")
    rows += [
        f"Not reaching the engine & {m['CensusOffLaneNoEngineK']} & {m['CensusSizeNoEngineK']} \\\\",
        f"The checker's verdict: pass & {m['CensusOffLanePassK']} & {m['CensusSizePassK']} \\\\",
        f"The checker's verdict: fail & {m['CensusOffLaneOtherFailK']} & {m['CensusSizeOtherFailK']} \\\\",
    ]
    return tuple(rows)


def test_the_b_header_counts_are_macro_values(census, macros):
    lines = table_census_tex(census).splitlines()
    assert (f"(b) Runs with the fault & Off-carriageway, {macros['CensusOffLaneK']} & Unrealistic size, "
            f"{macros['CensusSizeK']} \\\\") in lines


def test_every_table_cell_is_the_value_of_a_macro(census, macros):
    assert _body(table_census_tex(census)) == _expected_rows(macros)


def test_the_note_numbers_are_macro_values(census, macros):
    m = macros
    note = table_census_tex(census).split("\\end{tabular*}")[-1]
    # A12 (page budget, PM): independent generations and the byte-identical runs are Section 4's; the note points there
    assert "(a) Independent generations (Section~\\ref{sec:method});" in note and "byte-identical" not in note
    # A11 (second cold review, section 6): the retry-only runs defined in one clause; the rerun's n in the note
    assert (f"Before the engine: {m['CensusPreEngineRetryOnly']} runs not counted whose only reason was a retried "
            "infrastructure failure.") in note
    assert f"the real-height rerun ({m['CensusRerunN']} runs) is not shown." in note
    assert m["CensusRerunN"] == m["CensusNoSpecRerunN"] == m["CensusMalformedRerunN"] == m["CensusPreEngineRerunN"]
    assert (f"Size: all {m['CensusSizeLowTemplateN']} runs from {m['CensusLowTableTopM']}\\,m table-top templates, "
            f"none of {m['CensusSizeRealTemplateN']} from {m['CensusRealTableTopM']}\\,m.") in note
    assert "SIZE" not in note and "Added" not in note  # A8 round 2 (R414): the added checks left the table
    assert int(m["CensusSizeAddedNoResult"]) == int(m["CensusSizeNoEngineK"]) + int(m["CensusSizeOtherFailK"])
    numbers = re.findall(r"(?<![\w.])\d+(?:\.\d+)?", note)
    assert set(numbers) <= set(macros.values())


def test_the_committed_table_block_is_the_generator_s(census):
    assert generated_block(REPO, "table_census") == table_census_tex(census)


def test_the_table_block_is_a_column_float_with_two_tabulars_and_a_note_below(census):
    table = table_census_tex(census)
    assert table.startswith("\\begin{table}[t]") and table.endswith("\\end{table}\n")
    assert table.count("\\label{tab:census}") == 1 and table.count("\\caption{") == 1
    assert table.count("\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}") == 2
    assert "table*" not in table and "\\multicolumn" not in table
    note = table.split("\\end{tabular*}")[-1]
    assert note.startswith("\n\\par\\smallskip\n{\\scriptsize\\raggedright (a) Independent generations (")
    assert "Rows overlap" not in note  # in the caption since A8 round 2
    assert "Geometry faults are sought only with a specification." in note
    assert "Verdicts: on the first scene, which every passed run used." in note
    assert ("Fail: each run failed the same 8 grasp, placement, contact and outcome predicates, none on height."
            in note)
    # A4 Part 5: the Wordings column and n defined exactly
    assert "Wordings (of the row's tasks): with the fault in a run / all." in note
    assert ("$n$: runs of the batch, or of its road tasks (off-carriageway) or placement tasks (size).") in note
    # A12 (page budget, PM): value (introduced, inherited) and reference geometry (outside, in the specification) are
    # Section 4's census definitions; the note points there
    assert "(b) Value and reference geometry as in Section~\\ref{sec:method}." in note
    assert "inherited from the template" not in note
    # A11 (second cold review, section 5): the paper text defines the four batches; the note keeps only what is
    # needed to read the table
    assert "Batches:" not in note and "same wordings and seeds" not in note
    assert "the real-height rerun (25 runs) is not shown." in note


def _assert_paper_words(text):
    text = re.sub(r"\\[A-Za-z]+", "", text)  # macro names are identifiers, not words (\\CensusOffLaneK)
    for word in ("v3", "v4", "eval_v4", "verify_v3", "contract", "WP", "Lane", "frozen", "SceneLab", "/mnt",
                 "Verifier", "candidate", "s31-", "i27-", "wp6", "wp7", "wp17", "locked", "rule 4", "A2", "A3",
                 "truck_off_road", "R407"):
        assert word not in text, word
    assert text.isascii()


def test_the_blocks_use_the_paper_s_words_only(census):
    _assert_paper_words(table_census_tex(census))
    _assert_paper_words(fig_lane_tex(lane_tikz(census), census))
    for word in ("checker", "specification", "wording", "regen."):
        assert word in table_census_tex(census).lower(), word


@pytest.mark.parametrize("block", ["table_census", "fig_lane"])
def test_the_block_markers_appear_once(block):
    # where the block sits is not asserted: the paper lane moves whole blocks into the body
    text = (REPO / "overleaf/main.tex").read_text(encoding="utf-8")
    assert text.count(f"% >>> generated by analysis/make_all.py: {block} -- do not edit\n") == 1
    assert text.count(f"% <<< generated: {block}\n") == 1


# ---------- the figure ----------

_MARK = re.compile(r"^\\draw\[draw=black, line width=0\.35pt, fill=(black|white)\] (.*);$", re.M)
_POINT = re.compile(r"\(([-\d.]+),([-\d.]+)\)")


def _markers(picture):
    """(x in m, y in cm, filled, shape) of every data marker (the legend's row excluded)."""
    out = []
    for fill, body in _MARK.findall(picture):
        points = [(float(x), float(y)) for x, y in _POINT.findall(body)]
        shape = "circle" if "circle" in body else "square" if "rectangle" in body else "triangle"
        cx = points[0][0] if shape != "square" else (points[0][0] + points[1][0]) / 2
        cy = points[0][1] if shape == "circle" else (points[0][1] + points[1][1]) / 2 if shape == "square" else None
        if points[0][1] < 0:
            continue  # the legend, below the axis
        out.append((round((cx - LEFT_CM) / CM_PER_M + X_RANGE_M[0], 6), cy, fill == "black", shape))
    return out


def test_the_committed_figure_is_the_generator_s(census):
    picture = lane_tikz(census)
    assert (REPO / PAPER_FIGURE).read_text(encoding="utf-8") == picture
    assert generated_block(REPO, "fig_lane") == fig_lane_tex(picture)


def test_the_figure_draws_every_off_carriageway_start_at_its_x(census):
    marks = _markers(lane_tikz(census))
    hits = census["off_lane"]["hits"]
    assert sorted(m[0] for m in marks) == sorted(h["x"] for h in hits)
    shape = {"original": "circle", "regeneration": "square", "new_wordings": "triangle"}
    assert sorted((m[0], m[3]) for m in marks) == sorted((h["x"], shape[h["batch"]]) for h in hits)
    assert all(m[2] == (h["checker"] == "pass") for m, (_, _, h) in zip(marks, stacks(census)))
    for x, level, _ in stacks(census):  # stacked where equal, one level per start
        assert level < sum(1 for h in hits if h["x"] == x)
    squares = [m for m in marks if m[3] == "square"]
    assert all(m[1] == pytest.approx(STACK_Y0_CM + STACK_STEP_CM * round((m[1] - STACK_Y0_CM) / STACK_STEP_CM))
               for m in squares)


def test_the_figure_draws_the_carriageway_the_template_and_the_seeded_faults_to_scale(census):
    picture = lane_tikz(census)
    lo, hi = census["constants"]["carriageway_x_m"]
    w = census["constants"]["half_width_m"]

    def cm(m):
        return f"{LEFT_CM + (m - X_RANGE_M[0]) * CM_PER_M:.3f}"

    assert f"\\fill[laneBand] ({cm(lo)},0.000) rectangle ({cm(hi)}," in picture
    for x in (census["off_lane"]["template_start_x"], *(o["start_x"] for o in census["seeded"]["operators"])):
        assert f"({cm(x - w)},{BOX_Y_CM[0]:.3f}) rectangle ({cm(x + w)},{BOX_Y_CM[1]:.3f})" in picture
    assert picture.count("{seeded fault}") == 2 and picture.count("{template}") == 1
    assert picture.count("dash pattern=on 1.4pt off 0.9pt") == 2
    xs = [float(x) for x, _ in _POINT.findall(picture)]
    assert min(xs) >= 0 and max(xs) + 0.6 < COLUMN_CM  # the axis label "x (m)" starts at the last point


def test_the_figure_float_and_its_caption(census, macros):
    block = fig_lane_tex(lane_tikz(census), census)
    assert block.startswith("\\begin{figure}[t]\n\\centering\n\\linespread{1}\\selectfont\n\\begin{tikzpicture}")
    assert block.endswith("\\label{fig:lane}\n\\end{figure}\n") and "figure*" not in block
    assert "%" not in block
    used = re.findall(r"\\([A-Z][A-Za-z]+)", CAPTION)
    assert used and set(used) <= set(macros)
    assert not re.search(r"\d", re.sub(r"\\[A-Za-z]+", "", CAPTION))  # every number in the caption is a macro
    # A8 round 2: what the vertical position means, that x is not rounded (and on which grid), the site shell's road
    # A11 (second cold review, section 5): "x as generated (all multiples of ...)"
    assert CAPTION == ("Vehicle centres (markers) of the \\CensusOffLaneK{} off-carriageway starts, top view: $x$ as "
                       "generated (all multiples of \\CensusOffLaneStartGridM{}\\,m); the vertical position only "
                       "stacks markers. Grey: the shell's carriageway.")  # A12 (page budget): the rest is Section 4's
    # A11 (the same review: the figure had the smallest labels in the paper): 7 pt type, as the tables
    assert "font=\\fontsize{7}{8.4}\\selectfont" in lane_tikz(census)
    assert macros["CensusOffLaneStartGridM"] == "0.5" and census["off_lane"]["x_grid_m"] == 0.5
    assert THRESHOLD_LABEL == ("dotted: beyond it the body ($\\pm$\\CensusHalfWidthM\\,m) leaves the carriageway")
    assert f"{{{THRESHOLD_LABEL}}}" in lane_tikz(census) and "CensusHalfWidthM" in macros
    assert LEGEND_FILLED == "all markers filled: the checker passed all"
    assert f"{{{LEGEND_FILLED}}}" in lane_tikz(census) and "open" not in lane_tikz(census)
    assert "fill=white" not in lane_tikz(census)  # no open marker


def test_the_figure_claims_are_checked(census):
    """x is the census row's value (the specification's, not rounded); the caption's grid and the legend's "all
    filled" raise when the data stop holding them."""
    xs = sorted(h["x"] for h in census["off_lane"]["hits"])
    assert all((2 * x).is_integer() for x in xs) and not all(x.is_integer() for x in xs)  # 0.5, not 1
    off = copy.deepcopy(census)
    off["off_lane"]["hits"][0]["x"] = -2.3
    with pytest.raises(ReviewError, match="multiple of 0.5"):
        fig_lane_tex(lane_tikz(census), off)
    off = copy.deepcopy(census)
    off["off_lane"]["hits"][0]["checker"] = "fail"
    with pytest.raises(ReviewError, match="passed every start"):
        lane_tikz(off)


# ---------- the export of the seeded faults' starts ----------

def test_the_export_is_registered_and_measures_the_census_way():
    doc = json.loads((REPO / export.OUTPUT).read_text(encoding="utf-8"))
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][export.OUTPUT]
    assert entry["exporter"] == export.EXPORTER
    assert (len(doc["mutants"]), len(doc["parents"])) == (20, 10)
    assert {r["x"] for r in doc["parents"]} == {0.0} and {abs(r["x"]) for r in doc["mutants"]} == {5.5}
    assert all(r["hit"] and r["x"] == r["actor_x"] for r in doc["mutants"]) and not any(r["hit"] for r in doc["parents"])
    assert "/mnt/" not in json.dumps(doc) and "/home/" not in json.dumps(doc)


@pytest.mark.skipif(not (export.STORE_DEFAULT / export.STORE_DIR).is_dir(), reason="evidence store not mounted")
def test_the_export_check_passes_against_the_store():
    assert export.main(["--check"]) == 0


# ---------- A5 fix round 1 (PM ruling R409) ----------

def test_the_checker_on_the_first_scene_per_batch(census):
    off, size = census["kinds"]["off_lane"]["first_scene"], census["kinds"]["size"]["first_scene"]
    pick = ("hits", "engine", "passed", "failed", "no_engine")
    assert {b: tuple(off[b][f] for f in pick) for b in off} == {
        "original": (8, 8, 8, 0, 0), "regeneration": (5, 5, 5, 0, 0), "new_wordings": (5, 5, 5, 0, 0),
        "pooled": (18, 18, 18, 0, 0)}
    assert {b: tuple(size[b][f] for f in pick) for b in size} == {
        "original": (9, 7, 5, 2, 2), "regeneration": (16, 11, 8, 3, 5), "new_wordings": (0, 0, 0, 0, 0),
        "pooled": (25, 18, 13, 5, 7)}
    assert size["pooled"]["no_engine_why"] == ["build failed"]
    assert size["pooled"]["failed_checks"] == dict.fromkeys(GRASP_AND_PLACEMENT, 5)
    assert census["kinds"]["size"]["no_result_are_the_checker_failed"] is True
    assert census["kinds"]["size"]["checker_passed"]["k"] == size["pooled"]["passed"]


def test_the_old_matrix_s_17_of_19_comes_out_over_every_run_of_the_original_batch(census):
    rec = census["reconciliation"]
    assert rec["all_runs"] == {"hits": 22, "engine": 19, "passed": 17,
                               "off_lane": {"hits": 8, "engine": 8, "passed": 8},
                               "size": {"hits": 14, "engine": 11, "passed": 9}}
    assert rec["independent"] == {"hits": 17, "engine": 15, "passed": 13,
                                  "off_lane": {"hits": 8, "engine": 8, "passed": 8},
                                  "size": {"hits": 9, "engine": 7, "passed": 5}}


def test_the_reconciling_sentence_s_macros(macros):
    m = macros
    assert {n: m[n] for n in ("CensusReconcileOffLaneK", "CensusReconcileSizeK", "CensusReconcileN",
                              "CensusReconcilePassK", "CensusReconcileOffLanePassK", "CensusReconcileSizePassK")} == {
        "CensusReconcileOffLaneK": "8", "CensusReconcileSizeK": "11", "CensusReconcileN": "19",
        "CensusReconcilePassK": "17", "CensusReconcileOffLanePassK": "8", "CensusReconcileSizePassK": "9"}
    assert int(m["CensusReconcileOffLaneK"]) + int(m["CensusReconcileSizeK"]) == int(m["CensusReconcileN"])
    assert int(m["CensusReconcileOffLanePassK"]) + int(m["CensusReconcileSizePassK"]) == int(m["CensusReconcilePassK"])


def test_wilson_intervals_of_table_4_s_rates(census, macros):
    off = census["kinds"]["off_lane"]
    assert off["pooled"]["wilson95"] == pytest.approx(list(wilson_interval(18, 71)))
    assert (macros["CensusOffLaneLo"], macros["CensusOffLaneHi"]) == ("0.17", "0.37")
    assert "wilson95" not in census["kinds"]["size"]["by_batch"]["original"]  # n = 9 < 10
    nodes = [node for kind in census["kinds"].values()
             for node in (*(kind["by_batch"][b] for b in ("original", "regeneration", "new_wordings")),
                          kind["pooled"], kind["wordings"])]
    for node in nodes:
        assert ("wilson95" in node) == (node["n"] >= 10)  # decided by n, in one place (WILSON_MIN_N)
    assert len(census_wilson_numbers({"census": census})) == 2 * sum("wilson95" in node for node in nodes) + 8
    for tag, k, n in (("NoSpec", 12, 57), ("Malformed", 49, 57), ("PreEngine", 15, 57), ("OffLane", 10, 16),
                      ("Size", 6, 13)):  # fix round 2: the Wordings column's rates
        lo, hi = wilson_interval(k, n)
        assert (macros[f"Census{tag}WordingsLo"], macros[f"Census{tag}WordingsHi"]) == (f"{lo:.2f}", f"{hi:.2f}")
    # no Wilson macro for a rate with n < 10, whatever its name
    assert "CensusSizeOriginalLo" not in macros and census_wilson_numbers({}) == ()
    bare = copy.deepcopy(census)
    bare["kinds"]["off_lane"]["pooled"].pop("wilson95")
    assert "CensusOffLaneLo" not in {n.name for n in census_wilson_numbers({"census": bare})}


FS = "first_scene"


@pytest.mark.parametrize(("edit", "message"), [
    (lambda d: d[FS]["runs"]["original/s31-537436e3e41aee069bdf"].update(round0_selected=False),
     "not on its round-0 scene"),
    (lambda d: d[FS]["runs"]["original/s31-97199df3e49cd55bcd86"].update(failed_checks=[]),
     "neither an error nor a failed predicate"),
    (lambda d: d[FS]["runs"]["original/s31-2b57df4fb9cd441cdcd2"].update(status="failed"), "record status"),
    (lambda d: d[FS]["runs"].pop("wp7_locked/s31-180fc209f85d1d87049b"), "no first-scene record"),
    (lambda d: d[FS]["sources"].update({"data/v4/census/census.json": "0" * 64}), "first-scene export"),
])
def test_the_first_scene_verdict_raises_when_the_export_disagrees(inputs, edit, message):
    with pytest.raises(ReviewError, match=message):
        fault_census(_edited(inputs, edit))


def _record(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


@pytest.mark.parametrize(("rel", "status", "edit", "message"), [
    ("data/stage31/records/s31-537436e3e41aee069bdf.json", "passed",
     lambda r: r["selection"].update(candidate_id="cand-other"), "not on its round-0 scene"),
    ("data/stage31/records/s31-97199df3e49cd55bcd86.json", "failed",
     lambda r: [e["verification"].update(predicates={}) for e in r["executions"]], "neither an error"),
    ("data/site/records/s31-2b57df4fb9cd441cdcd2.json", "failed", lambda r: None, "record status"),
    ("data/stage31/records/s31-537436e3e41aee069bdf.json", "passed",
     lambda r: r["candidates"].append({"candidate_id": "x", "round": 0}), "2 round-0 candidates"),
])
def test_the_first_scene_export_refuses_records_that_do_not_support_the_verdict(rel, status, edit, message):
    record = copy.deepcopy(_record(rel))
    edit(record)
    with pytest.raises(first_scene_export.ExportError, match=message):
        first_scene_export.from_record("k", status, record)


def test_the_first_scene_export_refuses_a_run_index_row_beyond_round_0():
    (row,) = [r for r in _record("data/v4/wp17_s58/runs.json")["runs"] if r["run_id"] == "s31-4b74334a74ec69675452"]
    first_scene_export.from_index("k", "passed", row)  # as committed
    with pytest.raises(first_scene_export.ExportError, match="not on its round-0 scene"):
        first_scene_export.from_index("k", "passed", {**row, "max_round": 1})
    with pytest.raises(first_scene_export.ExportError, match="without the checker's predicates"):
        first_scene_export.from_index("k", "failed", {**row, "status": "failed"})


def test_the_first_scene_export_is_registered_and_current():
    assert first_scene_export.main(["--check"]) == 0
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][first_scene_export.OUTPUT]
    assert entry["exporter"] == first_scene_export.EXPORTER
    doc = json.loads((REPO / first_scene_export.OUTPUT).read_text(encoding="utf-8"))
    assert len(doc["runs"]) == 49 and "/mnt/" not in json.dumps(doc)


def test_the_paper_lane_s_names_and_their_meanings(macros):
    assert {n: macros[n] for n in ("CensusOffLanePassK", "CensusSizeEngineN", "CensusSizePassK",
                                   "CensusSizeNoEngineK", "CensusSizeOtherFailK", "InjectedOffRoadInsideM",
                                   "InjectedOffRoadOutsideM", "CensusOffRoadMinM", "CensusOffRoadMaxM",
                                   "CensusOffLaneRegenK", "CensusOffLaneRegenN")} == {
        "CensusOffLanePassK": "18", "CensusSizeEngineN": "18", "CensusSizePassK": "13", "CensusSizeNoEngineK": "7",
        "CensusSizeOtherFailK": "5", "InjectedOffRoadInsideM": "1.0", "InjectedOffRoadOutsideM": "4.6",
        "CensusOffRoadMinM": "0.1", "CensusOffRoadMaxM": "2.1", "CensusOffLaneRegenK": "5", "CensusOffLaneRegenN": "27"}
    meaning = {n.name: n.meaning for n in CENSUS_NUMBERS}
    assert all(name in meaning["CensusSizeOtherFailK"] for name in GRASP_AND_PLACEMENT)
    assert "truck_off_road (start x +5.5 m" in meaning["InjectedOffRoadInsideM"]
    assert "truck_off_road_left (start x -5.5 m" in meaning["InjectedOffRoadOutsideM"]
    assert "the old matrix's 17" in meaning["CensusOriginalGeometryPassAll"]


def test_the_planner_kinds_are_mutually_exclusive_and_the_descriptions_say_so(census):
    """A reply both in a code fence and with braces healed is counted once, as healed (the census checks healed braces
    first); the descriptions of the four kind counts and of the two totals say so."""
    from analysis import census as census_module

    fenced = '```json\n{"a": {"b": 1}}\n```'
    assert census_module.not_single_object_kind(fenced, None) == "code_fence"
    assert census_module.not_single_object_kind(fenced, {"reply_healed_braces": 1}) == "healed_braces"
    assert census_module.NOT_SINGLE_OBJECT_KINDS[0] == "healed_braces"
    for node in census["planner_replies"].values():
        assert node["healed_braces"] + node["code_fence"] == node["k"]
    meaning = {n.name: n.meaning for n in CENSUS_NUMBERS}
    for name in ("CensusPlannerHealed", "CensusPlannerFence", "CensusPlannerTurnsHealed", "CensusPlannerTurnsFence"):
        assert ("mutually exclusive reading: a reply both in a code fence and with braces healed counts once, as "
                "healed") in meaning[name], name
    assert "the sum of CensusPlannerHealed and CensusPlannerFence, which are mutually exclusive" in (
        meaning["CensusPlannerNotSingleK"])
    assert "the sum of CensusPlannerTurnsHealed and CensusPlannerTurnsFence" in meaning["CensusPlannerTurnsNotSingleK"]
    assert (census["planner_replies"]["last_reply"]["healed_braces"], census["planner_replies"]["last_reply"][
        "code_fence"], census["planner_replies"]["every_turn"]["healed_braces"],
            census["planner_replies"]["every_turn"]["code_fence"]) == (49, 6, 54, 7)


def test_the_size_runs_without_an_added_check_result_are_still_checked(census, macros):
    """The added checks left Table 4 (A8 round 2, R414); the identities their macro descriptions state still raise."""
    k = census["kinds"]["size"]
    assert k["added_check_no_result"] == 12 == k["first_scene"]["pooled"]["no_engine"] + k["first_scene"]["pooled"][
        "failed"]
    note = table_census_tex(census).split("\\end{tabular*}")[-1]
    assert "SIZE" not in note and "without a result" not in note
    meaning = {n.name: n.meaning for n in CENSUS_NUMBERS}
    assert "for which that added check was not computed" in meaning["CensusSizeAddedNoResult"]
    assert "not passed (not reaching the engine, or fail)" in meaning["CensusSizeAddedNoResult"]
    assert "not passed" not in meaning["CensusOffLaneAddedNoResult"]
    off = copy.deepcopy(census)
    off["kinds"]["size"]["added_check_no_result"] = 11
    with pytest.raises(ReviewError, match="not computed for the runs not passed"):
        table_census_tex(off)


def test_the_note_names_the_size_failures_by_what_the_predicates_test(census):
    """Fail: each of the 5 failed size runs failed all 8 predicates of CensusSizeOtherFailK's description (grasp:
    held_object_tracks_gripper, joint_created_on_two_pads, joint_removed_at_release; placement: placement_holds,
    stable_after_release; contact: no_unintended_contact; outcome: derived_outcome_available, task_expected_outcome)."""
    pooled = census["kinds"]["size"]["first_scene"]["pooled"]
    assert pooled["failed"] == 5 and pooled["failed_checks"] == dict.fromkeys(GRASP_AND_PLACEMENT, 5)
    off = copy.deepcopy(census)
    off["kinds"]["size"]["first_scene"]["pooled"]["failed_checks"]["placement_holds"] = 4
    with pytest.raises(ReviewError, match="failed the same 8"):
        table_census_tex(off)


def test_the_figure_marks_where_a_centre_puts_the_body_off_the_carriageway(census):
    picture = lane_tikz(census)
    lo, hi = census["constants"]["carriageway_x_m"]
    w = census["constants"]["half_width_m"]
    assert thresholds(census) == pytest.approx([lo + w, hi - w])
    lines = [line for line in picture.splitlines() if THRESHOLD_STYLE in line]
    assert len(lines) == 3  # the two lines and the legend's sample (their meaning and the half-width in the legend)
    left, right = thresholds(census)
    assert all(h["x"] < left or h["x"] > right for h in census["off_lane"]["hits"])
    # the bodies are unfilled and drawn before the carriageway's edges (the overhang over an edge stays visible)
    order = picture.splitlines()
    boxes = [i for i, line in enumerate(order) if " rectangle " in line and "line width=0.35pt" not in line
             and "laneBand" not in line]
    edges = [i for i, line in enumerate(order) if line.startswith("\\draw[line width=0.5pt]")]
    assert len(boxes) == 3 and len(edges) == 2 and max(boxes) < min(edges)
    assert all("fill" not in order[i] for i in boxes)
    assert "Vehicle centres (markers)" in CAPTION and "the shell's carriageway" in CAPTION


def test_the_figure_words_and_labels_of_fix_round_2(census):
    picture = lane_tikz(census)
    labels = [line for line in picture.splitlines() if line.endswith("{seeded fault};")]
    assert len(labels) == 2 and not any("fill" in line for line in labels)  # nothing of an edge is hidden
    hi = census["constants"]["carriageway_x_m"][1]
    edge_cm = LEFT_CM + (hi - X_RANGE_M[0]) * CM_PER_M
    right = [line for line in labels if "anchor=south west" in line]
    assert len(right) == 1 and float(_POINT.findall(right[0])[0][0]) > edge_cm  # beside the 5.4 m edge, not on it


def test_stacked_markers_do_not_touch():
    # A4 fix round 1: the stack step is larger than any marker (circle 2r, square 1.8r, triangle 1.65 * 1.15r)
    from analysis.off_lane_tikz import MARK_CM

    assert STACK_STEP_CM > 2 * MARK_CM + 0.03
