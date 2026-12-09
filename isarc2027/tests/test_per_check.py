"""A4 (rewrite v5): per-check counts (analysis/per_check.py), the table_percheck block (tab:percheck), the W8/W9
breakdown of the clean parents' and the old runs' failures, the lane predicate (Part 7,
analysis/export_lane_predicate.py) and the A4 macros (R406's PreEngine* and EquivRun*, WpOnePerCheck*, OldRuns*, Lane*).

The plan's expected numbers come out of the committed review_v1.json; the identities with the judges' own totals raise
when broken; the table body is pinned literally and every cell is the value of a macro."""

import copy
import json
import re
from pathlib import Path

import pytest

from analysis import per_check as pc
from analysis.export_lane_predicate import COLD_RUNS, OUTPUT, collect, dump
from analysis.paper_numbers import A4_NUMBERS, NUMBERS, numbers_tex, percheck_rate_numbers
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def inputs():
    return pc.load_per_check_inputs(REPO)


@pytest.fixture(scope="module")
def result(review, inputs):
    return pc.per_check(review["wp1_batch1"], review["wp3_old_runs"], inputs, review["census"]["off_lane"]["hits"])


@pytest.fixture(scope="module")
def macros(review):
    numbers = (*(n for n in NUMBERS if n.source == "review_v1.json"), *percheck_rate_numbers(review))
    tex = numbers_tex({"review_v1.json": review}, numbers)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


def test_the_committed_json_holds_what_the_function_computes(review, result):
    assert review["per_check"] == json.loads(json.dumps(result))


# ---------- the plan's expected numbers (W8, W9) ----------

def test_w9_old_runs_by_check(result):
    """Augmented fails 49 old runs: 33 with the control-design check, 12 only because of it; the second implementation
    fails 48: 3 only because of it (by triggered ids), and 18 trigger a safety rule of the added checks."""
    w9 = result["w9"]
    assert (w9["runs"], w9["checker_failed"]) == (70, 16)
    a, s = w9["augmented"], w9["second"]
    assert (a["failed"], a["control_design"], a["only_control_design"], a["without_control_design"]) == (49, 33, 12, 16)
    assert (a["added_safety"], a["checker_failed"], a["checker_failed_without_added"]) == (18, 16, 3)
    assert (a["added_safety_with_control_design"], s["added_safety_with_control_design"]) == (18, 18)
    assert (s["failed"], s["control_design"], s["only_control_design"], s["without_control_design"]) == (48, 33, 3, 15)
    assert (s["added_safety"], s["safety"], s["edge_only_safety"], s["safety_with_control_design"]) == (18, 30, 12, 30)
    # triggered kept apart from failed: with the ids whose layer failed, 6 fail only because of the control design
    assert (s["only_control_design_failed_layer"], s["safety_failed_layer"]) == (6, 27)
    assert s["layer"] == {"scene": 46, "execution": 10, "safety": 30}
    # by the layer's status: the execution layer failed on 21 runs, 10 with an execution id listed and 11 with none (all
    # 11 list NO_RESUME); the scene and the safety layer fail only where an id is listed
    assert s["layer_failed"] == {"scene": 46, "execution": 21, "safety": 27}
    assert (s["execution_failed_no_id"], s["execution_failed_no_id_no_resume"]) == (11, 11)


def test_w8_clean_parents_by_check(result):
    w8, parents = result["w8"], result["parents"]
    assert w8["augmented"] == {"failed": 4, "control_design": 4, "only_control_design": 2, "added_safety": 2,
                               "added_safety_with_control_design": 2}
    assert w8["second"] == {"failed": 4, "control_design": 4, "only_control_design": 0,
                            "only_control_design_failed_layer": 1, "added_safety": 2,
                            "added_safety_with_control_design": 2, "edge": 2}
    failed = {b for b, p in parents.items() if p["augmented"]["failed"]}
    assert failed == {b for b, p in parents.items() if p["second"]["failed"]} == {"i27-s8-w1", "s31-c6", "s31-c7",
                                                                                   "s31-c8"}
    assert not any(p["checker"]["failed"] for p in parents.values())
    assert parents["s31-c6"]["augmented"]["ids"] == ["W2-MINIMAL"]
    assert parents["s31-c6"]["second"] == {"failed": True, "triggered": ["E1@hazard", "E4@control", "W2-MINIMAL"],
                                           "failed_ids": ["W2-MINIMAL"], "layers_failed": ["scene"]}
    assert parents["s31-c7"]["second"]["layers_failed"] == ["safety", "scene"]
    assert parents["i27-s5-w1"]["second"] == {"failed": False, "triggered": ["E1@hazard"], "failed_ids": [],
                                              "layers_failed": []}


# ---------- per check: identities ----------

def test_the_rows_are_whole_added_checks_and_the_dagger_rows_partition_the_rest(result, inputs):
    """Fix round 1: one row per added check as Table 2 defines it (every id its membership lists; rows overlap), the
    second implementation's own ids split once between E1, E4 and Other."""
    rows, ids = result["rows"], result["ids"]["second"]
    membership = inputs["wp2_membership"]
    for key in pc.ADDED_ROWS:
        check = rows[key]["check"]
        assert rows[key]["ids"] == [i for i in sorted(ids) if pc.listed(i, membership[check])], key
    assert rows["control_safe"]["ids"] == ["S2@control", "S4@control", "S5@control", "S6@control", "S7@control"]
    assert rows["timing"]["ids"] == ["S2@control", "S2@hazard", "S5@control", "S5@hazard", "S6@control", "S6@hazard"]
    assert rows["lane"]["ids"] == ["S7@control", "S7@hazard", "W2-LANE.start"]
    assert rows["resume"]["ids"] == ["T1@hazard"] and rows["pen"]["ids"] == rows["water"]["ids"] == []
    assert result["overlaps"] == {"S2@control": ["control_safe", "timing"], "S5@control": ["control_safe", "timing"],
                                  "S6@control": ["control_safe", "timing"], "S7@control": ["lane", "control_safe"]}
    own = [i for k in pc.OWN_ROWS for i in rows[k]["ids"]]
    assert sorted(own) == sorted(i for i, node in ids.items() if not node["added_checks"]) and len(own) == len(set(own))
    assert len(rows["checker"]["ids"]) == 25


def test_whole_checks_caught_defects_the_subsets_hid(result):
    """The reviewer's point: per whole check, CONTROL-SAFE has 20 new defect runs of 40 and TIMING 10 of 40."""
    rows = result["rows"]
    assert (rows["control_safe"]["defect"]["new"], rows["control_safe"]["defect"]["triggered"]) == (20, 40)
    assert (rows["timing"]["defect"]["new"], rows["timing"]["defect"]["triggered"]) == (10, 40)
    assert (rows["control_safe"]["precision"]["k"], rows["control_safe"]["precision"]["n"]) == (20, 30)


def test_single_id_rows_are_their_id_and_counts_never_exceed_their_universe(result):
    rows, ids, runs = result["rows"], result["ids"], result["runs"]
    for key in ("minimal", "edge_hazard", "edge_control", "phys", "float", "rest", "size", "reach", "resume"):
        (only,) = rows[key]["ids"]
        assert {k: v for k, v in rows[key].items() if k not in ("label", "namespace", "ids", "check")} == {
            k: v for k, v in ids["second"][only].items() if k not in ("layer", "added_checks")}, key
    for node in (*rows.values(), *ids["checker"].values(), *ids["second"].values()):
        d, e, p = node["defect"], node["equivalent"], node["parents"]
        assert d["new"] <= d["triggered"] <= runs["defect"] and d["failed"] <= d["triggered"]
        assert e["new"] <= e["triggered"] <= runs["equivalent"] and p["triggered"] <= runs["parent"]
        assert d["new_mutants"] <= d["mutants"] == runs["defect_mutants"]
        # precision: equivalent runs relative to the same-seed parent (as Table 3), clean parents raw
        assert node["precision"]["n"] == d["new"] + e["new"] + p["triggered"]


def test_the_judges_totals(result, review):
    """The per-run counts give back each judge's own totals: equivalent runs failed relative to the parent (Table 3,
    R406 item 3), the checker's failed defect runs, the clean parents' failures."""
    assert {j: v["equivalent_new_runs"] for j, v in result["judges"].items()} == {
        "verify_v3": 0, "eval_v4": 7, "augmented": 7}
    assert result["judges"]["eval_v4"]["equivalent_new_runs_passed"] == 5  # E1 listed, safety layer passed
    assert result["runs"] == {"defect": 130, "equivalent": 119, "parent": 30, "old": 70, "defect_mutants": 26,
                              "equivalent_mutants": 24, "parents": 6}
    assert result["rows"]["checker"]["defect"]["triggered"] == sum(
        r["verdict"] == "fail" for m in review["wp1_batch1"]["mutants"] if m["truth"] == "W" for r in m["runs"])


def test_a_broken_identity_raises(review, inputs):
    wp3 = copy.deepcopy(review["wp3_old_runs"])
    wp3["false_alarms"]["clean"]["judges"]["augmented"]["k"] += 1
    with pytest.raises(ReviewError, match="old runs: failures"):
        pc.per_check(review["wp1_batch1"], wp3, inputs, review["census"]["off_lane"]["hits"])
    wp1 = copy.deepcopy(review["wp1_batch1"])
    run = next(r for m in wp1["augmented"]["mutants"] for r in m["runs"] if r.get("failed_wp2"))
    run["failed_wp2"] = []
    with pytest.raises(ReviewError, match="augmented checker's added-check ids"):
        pc.per_check(wp1, review["wp3_old_runs"], inputs, review["census"]["off_lane"]["hits"])


def test_the_co_occurrence_the_descriptions_state_is_checked(review, inputs):
    """The added safety rules co-occur with MINIMAL on every old run and failed parent (the macro descriptions say
    so); a run with an added safety rule and no MINIMAL raises."""
    wp3 = copy.deepcopy(review["wp3_old_runs"])
    run = next(r for r in wp3["false_alarms"]["clean_runs"] if "S2@control" in r["failed_check_ids"])
    run["failed_check_ids"] = [i for i in run["failed_check_ids"] if i != "W2-MINIMAL"]
    run["failed_wp2_ids"] = [i for i in run["failed_wp2_ids"] if i != "W2-MINIMAL"]
    with pytest.raises(ReviewError, match="an added safety rule triggered without MINIMAL"):
        pc.per_check(review["wp1_batch1"], wp3, inputs, review["census"]["off_lane"]["hits"])


def test_the_layer_counts_the_descriptions_state_are_checked(review, inputs):
    """The scene and execution ids are listed only on a failed layer, the execution layer failed on the runs with an id
    and on those with none (all list NO_RESUME): a layer status that breaks one of them raises."""
    def old_layers(edit):
        edited = copy.deepcopy(inputs)
        edit(edited["old_layers"], edited)
        return pc.per_check(review["wp1_batch1"], review["wp3_old_runs"], edited, review["census"]["off_lane"]["hits"])

    ids = pc._Ids(inputs)
    listed = next((r["run_id"], r["role"], r["exec_index"]) for r in review["wp3_old_runs"]["false_alarms"]["clean_runs"]
                  if r["eval_v4"] == "fail" and any(ids.layer(i) == "execution" for i in r["failed_check_ids"]))
    with pytest.raises(ReviewError, match="listed on a layer that did not fail"):
        old_layers(lambda layers, _: layers[listed].update(execution="pass"))
    with pytest.raises(ReviewError, match="no NO_RESUME listed"):
        old_layers(lambda _, edited: edited["safety_code_of_id"].update(T1="TIMEOUT"))
    assert ids.no_resume("T1@hazard") and not ids.no_resume("S2@control")


def test_the_descriptions_say_listed_or_failed_and_do_not_say_separate_causes():
    meaning = {n.name: n.meaning for n in A4_NUMBERS}
    for layer in ("scene", "execution", "safety"):
        article = "an" if layer == "execution" else "a"
        assert f"with {article} {layer}-layer check id listed" in meaning[f"OldRunsLayer{layer.capitalize()}SecondK"]
    failed = meaning["OldRunsLayerExecutionFailedSecondK"]
    assert "whose execution layer failed" in failed and "NO_RESUME" in failed
    assert "OldRunsLayerExecutionSecondK runs with an execution-layer check id listed plus the " \
           "OldRunsLayerExecutionNoIdSecondK runs with none listed" in failed
    assert "no execution-layer check id listed; every one lists NO_RESUME" in meaning["OldRunsLayerExecutionNoIdSecondK"]
    every = {n.name: n.meaning for n in NUMBERS}
    assert not [name for name, m in every.items() if "separate causes" in m and "not counted as separate causes" not in m]
    assert sorted(name for name, m in every.items() if "not counted as separate causes" in m) == [
        "OldRunsAddedSafetyAugK", "OldRunsAddedSafetySecondK", "OldRunsAddedSafetyWithMinimalSecondK",
        "OldRunsSafetyFailedWithMinimalSecondK", "OldRunsSafetyWithMinimalSecondK",
        "WpOnePerCheckParentsAddedSafetyAugK", "WpOnePerCheckParentsAddedSafetySecondK"]
    assert not [name for name, m in every.items() if "runs runs" in m]
    assert "old runs where it triggered" in every["WpOnePerCheckEdgeHazardOldFailed"]
    assert "old runs where it triggered" in every["WpOnePerCheckEdgeControlOldFailed"]


def test_triggered_and_failed_differ_only_for_the_edge_rules(result):
    rows = result["rows"]
    for key in result["row_order"]:
        r = rows[key]
        same = all(r[w]["failed"] == r[w]["triggered"] for w in ("defect", "equivalent", "parents"))
        assert same == (key not in pc.EDGE_ROWS), key
    assert [rows["edge_hazard"][w]["failed"] for w in ("defect", "equivalent", "parents", "old_runs")] == [5, 0, 5, 9]
    assert [rows["edge_control"][w]["failed"] for w in ("defect", "equivalent", "parents", "old_runs")] == [5, 0, 5, 6]


# ---------- Part 7: the lane predicate ----------

def test_the_lane_predicate_as_read(result):
    lp = result["lane_predicate"]
    obs = lp["observed"]
    assert (obs["runs"], obs["checker_passed"]) == (18, 18)
    assert obs["values"] == {
        "protected_path_crosses_car_lane": {"true": 18, "false": 0, "absent": 0},
        "control_protected_path_crosses_car_lane": {"true": 0, "false": 0, "absent": 18},
        "control_protected_path_off_car_lane": {"true": 18, "false": 0, "absent": 0},
    }
    f9 = lp["f9"]
    assert (f9["mutants"], f9["runs"]) == (4, 20)
    assert f9["values"]["protected_path_crosses_car_lane"] == {"false": 20, "not_failed": 0}
    assert f9["values"]["control_protected_path_off_car_lane"] == {"false": 10, "not_failed": 10}
    assert f9["mutants_false_every_run"]["protected_path_crosses_car_lane"] == 4


def test_the_lane_export_reads_every_off_carriageway_start_from_its_judged_execution():
    doc = json.loads((REPO / OUTPUT).read_text(encoding="utf-8"))
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][OUTPUT]
    assert entry["exporter"] == "analysis/export_lane_predicate.py"
    runs = doc["runs"].values()
    assert len(runs) == 18 and {r["batch"] for r in runs} == {"original", "regeneration", "new_wordings"}
    for r in runs:
        src = r["source"]
        assert ("sha256" in src) != ("record_digest" in src)  # committed record, or a cold one pinned by the index
        if "record_digest" in src:
            assert src["pinned_by"] == "data/v4/wp17_s58/runs.json"


@pytest.mark.skipif(not Path(COLD_RUNS).is_dir(), reason="the cold store is not here")
def test_the_lane_export_is_reproducible():
    assert dump(collect(REPO)) == (REPO / OUTPUT).read_text(encoding="utf-8")


# ---------- the table ----------

TABLE_BODY = (
    "The checker's predicates & 117/117 & 0/0 & 0 & -- & 117/117 \\\\",
    "FLOAT & 10/10 & 0/0 & 0 & 0 & 10/10 \\\\",
    "REST & 20/20 & 0/0 & 0 & 0 & 20/20 \\\\",
    "SIZE & 0/55 & 0/0 & 0 & 6 & -- \\\\",
    "REACH & 0/60 & 0/0 & 0 & 0 & -- \\\\",
    "PHYS & 0/0 & 0/0 & 0 & 12 & -- \\\\",
    "LANE & 20/20 & 0/0 & 0 & 0 & 20/20 \\\\",
    "CONTROL-SAFE & 20/40 & 0/59 & 10 & 18 & 20/30 \\\\",
    "TIMING & 10/40 & 0/59 & 10 & 18 & 10/20 \\\\",
    "RESUME & 0/14 & 0/59 & 10 & 11 & 0/10 \\\\",
    "MINIMAL (control design) & 0/70 & 7/68 & 22 & 33 & 0/29 \\\\",
    "Edge gap E1$^\\dagger$ & 0/10 & 6/15 & 13 & 14 & 0/19 \\\\",
    "Edge gap E4$^\\dagger$ & 0/15 & 0/0 & 10 & 9 & 0/10 \\\\",
    "Other$^\\dagger$ & 110/110 & 0/0 & 0 & 11 & 110/110 \\\\",
)
TAGS = {key: tag for key, tag, _ in __import__("analysis.paper_numbers", fromlist=["_PC_ROWS"])._PC_ROWS}


def _body(table: str) -> tuple[str, ...]:
    return tuple(line for line in table.splitlines() if line.count(" & ") == 5 and not line.startswith(
        ("Check &", " & Defect")))


def test_the_table_body_literally(review):
    table = pc.table_percheck_tex(review["per_check"])
    assert _body(table) == TABLE_BODY
    assert " & Defect & \\multicolumn{3}{c}{No seeded or known fault} & \\\\" in table
    assert "Check & new/all & Equiv.\\ new/all & Parents & Old & Precision \\\\" in table


def test_every_table_cell_is_the_value_of_a_macro(review, macros):
    rows = review["per_check"]["rows"]
    drawn = [k for k in review["per_check"]["row_order"] if k not in ("pen", "water")]  # the two never triggered
    for key, line in zip(drawn, _body(pc.table_percheck_tex(review["per_check"])), strict=True):
        t = TAGS[key]
        cells = line.removesuffix(" \\\\").split(" & ")[1:]
        old = "--" if key == "checker" else macros[f"WpOnePerCheck{t}OldTriggered"]
        pk, pn = macros[f"WpOnePerCheck{t}PrecisionK"], macros[f"WpOnePerCheck{t}PrecisionN"]
        assert cells == [f"{macros[f'WpOnePerCheck{t}DefectNew']}/{macros[f'WpOnePerCheck{t}DefectTriggered']}",
                         f"{macros[f'WpOnePerCheck{t}EquivNew']}/{macros[f'WpOnePerCheck{t}EquivTriggered']}",
                         macros[f"WpOnePerCheck{t}ParentsTriggered"], old,
                         "--" if pn == "0" else f"{pk}/{pn}"], key
        assert rows[key]["label"] == line.split(" & ")[0]
    for key in ("pen", "water"):
        assert all(macros[f"WpOnePerCheck{TAGS[key]}{c}"] == "0" for c in ("DefectTriggered", "EquivTriggered",
                                                                           "ParentsTriggered", "OldTriggered"))


def test_the_note(review, macros):
    table = pc.table_percheck_tex(review["per_check"])
    note = table.split("\\end{tabular*}")[1]
    for text in ("Runs where a check triggered (a row counts a run once); new: not on the same-seed parent run.",
                 "Defect: 130 runs of 26 executed defect mutants;", "Equiv.: 119 runs of the equivalent mutants;",
                 "Parents: 30 runs of the 6 parents with no known fault;", "Old: 70 earlier runs with no known fault "
                 "(the checker's predicates not recorded).", "Precision: new defect runs over those plus new Equiv.\\ "
                 "runs (as in Table~\\ref{tab:rq1}) and Parents runs (raw).", "Added checks whole "
                 "(Table~\\ref{tab:checks}); rows overlap (the second implementation's rule ids): S2, S5, S6 (control "
                 "episode) in CONTROL-SAFE and TIMING; "
                 "S7 (control episode) in LANE and CONTROL-SAFE; PEN and WATER never triggered.",
                 "Other: in the batch, new defect runs only.",
                 "(failed: E1 5, 0, 5, 9; E4 5, 0, 5, 6)."):
        assert text in note, text
    numbers = re.findall(r"(?<![\w.])\d+(?:\.\d+)?", re.sub(r"(Table~\\ref\{tab:\w+\}|[STE]\d)", "", note))
    assert set(numbers) <= set(macros.values())


def test_the_block_is_a_float_with_its_label_and_plain_words(review):
    table = pc.table_percheck_tex(review["per_check"])
    assert table.startswith("\\begin{table}[t]") and table.endswith("\\end{table}\n") and "table*" not in table
    assert table.count("\\label{tab:percheck}") == 1 and table.count("\\caption{") == 1
    assert "%" not in table and table.isascii()
    for word in ("v3", "v4", "eval_v4", "verify_v3", "contract", "WP", "Lane", "frozen", "W2-", "@hazard", "@control",
                 "/mnt"):
        assert word not in table, word
    for word in ("the checker", "Added checks", "second implementation", "Equiv.", "Parents", "Precision"):
        assert word in table, word


def test_the_committed_block_is_the_generator_s(review):
    assert generated_block(REPO, "table_percheck") == pc.table_percheck_tex(review["per_check"])


def test_the_block_is_in_main_tex_once():
    text = (REPO / "overleaf/main.tex").read_text(encoding="utf-8")
    assert text.count("% >>> generated by analysis/make_all.py: table_percheck -- do not edit\n") == 1
    assert text.count("% <<< generated: table_percheck\n") == 1


def test_the_note_s_claims_are_checked(review):
    doc = copy.deepcopy(review["per_check"])
    doc["rows"]["other_second"]["equivalent"]["triggered"] = 1
    with pytest.raises(ReviewError, match="triggers only on defect mutants"):
        pc.table_percheck_tex(doc)
    doc = copy.deepcopy(review["per_check"])
    doc["rows"]["minimal"]["parents"]["failed"] -= 1
    with pytest.raises(ReviewError, match="only E1 and E4"):
        pc.table_percheck_tex(doc)


# ---------- the macros ----------

A4_MACROS = {
    # R406 (the paper lane's placeholders)
    "PreEngineObligationK": "16", "PreEngineCapabilityK": "12", "PreEngineHazardMismatchK": "6",
    "PreEngineObligationXK": "0", "PreEngineCapabilityXK": "2", "PreEngineHazardMismatchXK": "2",
    "EquivRuns": "119", "EquivRunFailCheckerK": "0", "EquivRunFailAugK": "7", "EquivRunFailSecondK": "7",
    "EquivRunFailAugMutants": "6", "EquivRunFailSecondMutants": "6", "EquivRunFailCheckerMutants": "0",
    "EquivRunFailAugMaxPerMutant": "2", "EquivRunFailSecondMaxPerMutant": "2", "EquivRunFailCheckerMaxPerMutant": "0",
    # W8
    "WpOnePerCheckParentsMinimalAugK": "4", "WpOnePerCheckParentsMinimalSecondK": "4",
    "WpOnePerCheckParentsOnlyMinimalAugK": "2", "WpOnePerCheckParentsOnlyMinimalSecondK": "0",
    "WpOnePerCheckParentsOnlyMinimalSecondLayerK": "1", "WpOnePerCheckParentsAddedSafetyAugK": "2",
    "WpOnePerCheckParentsAddedSafetySecondK": "2", "WpOnePerCheckParentsEdgeSecondK": "2",
    # W9
    "OldRunsMinimalAugK": "33", "OldRunsMinimalSecondK": "33", "OldRunsOnlyMinimalAugK": "12",
    "OldRunsOnlyMinimalSecondK": "3", "OldRunsOnlyMinimalSecondLayerK": "6", "OldRunsWithoutMinimalAugK": "16",
    "OldRunsWithoutMinimalSecondK": "15", "OldRunsAddedSafetyAugK": "18", "OldRunsAddedSafetySecondK": "18",
    "OldRunsSafetySecondK": "30", "OldRunsSafetyFailedSecondK": "27", "OldRunsEdgeOnlySafetySecondK": "12",
    "OldRunsSafetyWithMinimalSecondK": "30", "OldRunsCheckerFailAugK": "16", "OldRunsCheckerOnlyAugK": "3",
    "OldRunsSafetyFailedWithMinimalSecondK": "27", "OldRunsAddedSafetyWithMinimalSecondK": "18",
    "OldRunsLayerSceneSecondK": "46", "OldRunsLayerExecutionSecondK": "10", "OldRunsLayerSafetySecondK": "30",
    "OldRunsLayerExecutionFailedSecondK": "21", "OldRunsLayerExecutionNoIdSecondK": "11",
    # Part 7
    "LaneObservedRuns": "18", "LaneObservedCrossesTrueK": "18", "LaneObservedCrossesFalseK": "0",
    "LaneObservedCrossesAbsentK": "0", "LaneObservedControlCrossesTrueK": "0", "LaneObservedControlCrossesFalseK": "0",
    "LaneObservedControlCrossesAbsentK": "18", "LaneObservedControlOffTrueK": "18", "LaneObservedControlOffFalseK": "0",
    "LaneObservedControlOffAbsentK": "0", "LaneFNineRuns": "20", "LaneFNineCrossesFalseK": "20",
    "LaneFNineCrossesNotFailedK": "0", "LaneFNineCrossesFalseMutants": "4", "LaneFNineControlCrossesFalseK": "0",
    "LaneFNineControlCrossesNotFailedK": "20", "LaneFNineControlOffFalseK": "10", "LaneFNineControlOffNotFailedK": "10",
    # the table's totals, the edge rows' failed counts and the precision rates (n >= 10)
    "WpOnePerCheckDefectRuns": "130", "WpOnePerCheckDefectMutants": "26", "WpOnePerCheckEquivRuns": "119",
    "WpOnePerCheckParentRuns": "30", "WpOnePerCheckParents": "6", "WpOnePerCheckOldRuns": "70",
    "WpOnePerCheckEdgeHazardDefectFailed": "5", "WpOnePerCheckEdgeHazardEquivFailed": "0",
    "WpOnePerCheckEdgeHazardParentsFailed": "5", "WpOnePerCheckEdgeHazardOldFailed": "9",
    "WpOnePerCheckEdgeControlDefectFailed": "5", "WpOnePerCheckEdgeControlEquivFailed": "0",
    "WpOnePerCheckEdgeControlParentsFailed": "5", "WpOnePerCheckEdgeControlOldFailed": "6",
    "WpOnePerCheckMinimalPrecisionN": "29", "WpOnePerCheckMinimalPrecisionHi": "0.12",
    "WpOnePerCheckEdgeHazardPrecisionN": "19", "WpOnePerCheckCheckerPrecisionLo": "0.97",
    "WpOnePerCheckMinimalParentsSeedElevenTriggered": "4", "WpOnePerCheckCheckerDefectNewMutants": "24",
    "WpOnePerCheckControlSafeDefectNew": "20", "WpOnePerCheckControlSafeDefectTriggered": "40",
    "WpOnePerCheckControlSafePrecisionK": "20", "WpOnePerCheckControlSafePrecisionN": "30",
    "WpOnePerCheckTimingDefectNew": "10", "WpOnePerCheckTimingDefectTriggered": "40",
    "WpOnePerCheckLaneDefectNew": "20", "WpOnePerCheckPenDefectTriggered": "0", "WpOnePerCheckWaterOldTriggered": "0",
}


def test_the_a4_macro_values(macros):
    assert {name: macros[name] for name in A4_MACROS} == A4_MACROS


def test_the_a4_macros_are_registered_once_with_descriptions(review, macros):
    rates = percheck_rate_numbers(review)
    names = [n.name for n in (*A4_NUMBERS, *rates)]
    assert len(names) == len(set(names)) and set(names) <= set(macros)
    assert all(n.meaning and n.source == "review_v1.json" for n in (*A4_NUMBERS, *rates))
    assert all(n.path[0] in ("rq1_detection", "per_check") for n in (*A4_NUMBERS, *rates))
    # the precision rates exist exactly for the rows with n >= 10
    with_rate = {n.name.removeprefix("WpOnePerCheck").removesuffix("Precision") for n in rates
                 if n.name.endswith("Precision")}
    assert with_rate == {TAGS[k] for k, r in review["per_check"]["rows"].items() if r["precision"]["n"] >= 10}
    # A8 round 2 (PM ruling R414, superseding R406 item 2): the equivalent mutants' wording in the descriptions
    eq = next(n for n in A4_NUMBERS if n.name == "EquivRuns")
    assert ("change only lighting and shadow fields that the runtime does not read, so the scene is built from the "
            "same values as the parent's") in eq.meaning
    assert not [n.name for n in A4_NUMBERS if "affect rendering" in n.meaning or "file bytes" in n.meaning]


# ---------- A8 round 2: the macros for the text (R414) ----------

A8B_MACROS = {
    # W9: the second implementation's 15 failed old runs without MINIMAL, by the layers that failed
    "OldRunsWithoutMinimalExecutionSecondK": "10", "OldRunsWithoutMinimalSceneAndExecutionSecondK": "8",
    "OldRunsWithoutMinimalExecutionOnlySecondK": "2", "OldRunsWithoutMinimalSceneOnlySecondK": "5",
    "OldRunsWithoutMinimalSafetySecondK": "0", "OldRunsWithoutMinimalSizeSecondK": "6",
    "OldRunsWithoutMinimalPhysSecondK": "9",
    # three summary counts of table_percheck
    "WpOnePerCheckAddedNewDefectChecks": "5", "WpOnePerCheckAddedNoFaultChecks": "6",
    "WpOnePerCheckAddedNeverChecks": "2",
    # Table 5's split of rebuild-deterministic, the Fisher table's other row, Figure 2's grid
    "WpFourSameSceneFileBefore": "0", "WpFourSameSceneFileAfter": "70", "WpFourSameTrajectoryBefore": "6",
    "WpFourSameTrajectoryAfter": "65", "WpFourNonHumanoidCandidates": "47", "WpFourNonHumanoidAnyDisagree": "0",
    "CensusOffLaneStartGridM": "0.5",
}


def test_the_a8b_macros_are_pinned_registered_once_and_add_only(review):
    from analysis.paper_numbers import A8B_NUMBERS

    tex = numbers_tex({"review_v1.json": review}, tuple(n for n in NUMBERS if n.source == "review_v1.json"))
    macros = dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))
    names = [n.name for n in A8B_NUMBERS]
    assert len(names) == len(set(names)) and set(names) == set(A8B_MACROS)
    assert {n: macros[n] for n in A8B_MACROS} == A8B_MACROS
    assert [n.name for n in NUMBERS].count("EquivRuns") == 1 and all(n.meaning for n in A8B_NUMBERS)
    old = {(n.source, n.path) for n in NUMBERS if n.name not in set(names)}
    assert not [n.name for n in A8B_NUMBERS if (n.source, n.path) in old]  # no new macro reads an old macro's value
    # the split adds up to OldRunsWithoutMinimalSecondK (15) and the scene-only runs all list SIZE
    m = {k: int(v) for k, v in A8B_MACROS.items() if k.startswith("OldRuns")}
    assert m["OldRunsWithoutMinimalExecutionSecondK"] + m["OldRunsWithoutMinimalSceneOnlySecondK"] == int(
        macros["OldRunsWithoutMinimalSecondK"]) == 15
    summary = review["per_check"]["summary"]
    assert summary["added_new_defect"] == ["W2-FLOAT", "W2-REST", "W2-LANE", "W2-CONTROL-SAFE", "W2-TIMING"]
    assert summary["added_no_fault"] == ["W2-SIZE", "W2-PHYS", "W2-CONTROL-SAFE", "W2-TIMING", "W2-RESUME",
                                         "W2-MINIMAL"]
    assert summary["added_never"] == ["W2-PEN", "W2-WATER"]
    meaning = {n.name: n.meaning for n in A8B_NUMBERS}
    for name, key in (("WpOnePerCheckAddedNewDefectChecks", "added_new_defect"),
                      ("WpOnePerCheckAddedNoFaultChecks", "added_no_fault"), ("WpOnePerCheckAddedNeverChecks",
                                                                              "added_never")):
        assert meaning[name].endswith(", ".join(c.removeprefix("W2-") for c in summary[key])), name


def test_the_w9_split_without_minimal_is_checked(review, inputs):
    """A run without MINIMAL whose safety layer failed (or a scene-only one without SIZE) breaks the stated split."""
    wp3 = copy.deepcopy(review["wp3_old_runs"])
    run = next(r for r in wp3["false_alarms"]["clean_runs"] if r["eval_v4"] == "fail"
               and "W2-MINIMAL" not in r["failed_check_ids"] and r["failed_check_ids"] == ["W2-SIZE"])
    run["failed_check_ids"] = ["W2-PHYS"]
    run["failed_wp2_ids"] = ["W2-PHYS"]
    with pytest.raises(ReviewError, match="scene only with SIZE"):
        pc.per_check(review["wp1_batch1"], wp3, inputs, review["census"]["off_lane"]["hits"])
