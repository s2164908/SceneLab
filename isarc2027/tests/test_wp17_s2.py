"""analysis.wp17_s2 (A35, A37): table W from data/v4/wp17_s2 (WP17-wordings DEVIATIONS D4; not registered in advance)
with Lane D's eval_v4 v1.3 column (data/v4/wp17_s2/eval_v4.json)."""

import copy
import json
from pathlib import Path

import pytest

from analysis import wp17_s2 as w
from analysis.export_wp17_s2 import NO_EVIDENCE, WITH_EVIDENCE

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"


@pytest.fixture(scope="module")
def doc():
    return w.wp17_s2_summary(DATA)


def test_numbers_on_the_real_data(doc):
    n = doc["numbers"]
    assert {k: n[k] for k in ("runs", "units", "seeds_per_unit", "infeasible", "evidence", "no_evidence", "refusals",
                              "executions", "errored", "infra_retries", "evidence_launch_tries")} == {
        "runs": 21, "units": 7, "seeds_per_unit": 3, "infeasible": 19, "evidence": 6, "no_evidence": 13, "refusals": 2,
        "executions": 0, "errored": 0, "infra_retries": 0, "evidence_launch_tries": 3}
    assert n["evidence"] + n["no_evidence"] == n["infeasible"] and n["infeasible"] + n["refusals"] == n["runs"]
    assert n["cost_usd"] == {"rows": "0.376916", "smoke": "0.012892", "batch": "0.389808"}
    assert round(n["worst_margin_m"]["max"], 4) == round(n["worst_margin_m"]["min"], 4) == -0.7887


def test_macros_are_the_six_run_level_counts(doc):
    from analysis.paper_numbers import NUMBERS

    review = json.loads((DATA / "derived/review_v1.json").read_text(encoding="utf-8"))
    mine = {n.name: n for n in NUMBERS if n.path[0] == "wp17_s2"}
    assert {name: review["wp17_s2"]["numbers"][n.path[-1]] for name, n in mine.items()
            if "unit_level" not in n.path and "eval_v4" not in n.path} == {
        "WpSeventeenSTwoRuns": 21, "WpSeventeenSTwoUnits": 7, "WpSeventeenSTwoInfeasible": 19,
        "WpSeventeenSTwoEvidence": 6, "WpSeventeenSTwoNoEvidence": 13, "WpSeventeenSTwoRefusals": 2}
    # PM R319: the unit-level counts (the PM counted 5, 2 and 1)
    unit = {name: review["wp17_s2"]["numbers"]["unit_level"][n.path[-2]]["n"] for name, n in mine.items()
            if "unit_level" in n.path}
    assert unit == {"WpSeventeenSTwoUnitsAllStopped": 5, "WpSeventeenSTwoUnitsTwoStoppedOneRefusal": 2,
                    "WpSeventeenSTwoUnitsAllEvidence": 1}
    # A37: the eval_v4 v1.3 counts of runs (table W's eval_v4 column)
    evals = {name: review["wp17_s2"]["numbers"]["eval_v4"][n.path[-1]] for name, n in mine.items() if "eval_v4" in n.path}
    assert evals == {"WpSeventeenSTwoEvalScored": 6, "WpSeventeenSTwoEvalSceneInfeasible": 6,
                     "WpSeventeenSTwoEvalSceneOk": 0, "WpSeventeenSTwoEvalExecFail": 6,
                     "WpSeventeenSTwoEvalConfirmed": 6}
    n = review["wp17_s2"]["numbers"]
    assert n["eval_v4"]["scored"] == n["evidence"]
    assert n["eval_v4"]["scored"] + n["no_evidence"] + n["refusals"] == n["runs"]
    tex = (REPO / "overleaf/main.tex").read_text(encoding="utf-8")  # the generated block (make_all)
    for name, value in (("Runs", 21), ("Units", 7), ("Infeasible", 19), ("Evidence", 6), ("NoEvidence", 13),
                        ("Refusals", 2), ("UnitsAllStopped", 5), ("UnitsTwoStoppedOneRefusal", 2),
                        ("UnitsAllEvidence", 1), ("EvalScored", 6), ("EvalSceneInfeasible", 6), ("EvalSceneOk", 0),
                        ("EvalExecFail", 6), ("EvalConfirmed", 6)):
        assert f"\\newcommand{{\\WpSeventeenSTwo{name}}}{{{value}}}" in tex


def test_rows_marks_and_eval_v4_column(doc):
    rows = {r["cell"]: r for r in doc["rows"]}
    assert [c for c, r in rows.items() if r["no_evidence"]] == [c for c in rows if c in NO_EVIDENCE]
    assert [c for c, r in rows.items() if r["evidence_launch"]] == list(WITH_EVIDENCE)
    assert {r["eval_v4"] for c, r in rows.items() if c in WITH_EVIDENCE} == {
        "n/a (scene infeasible_for_robot; failed: INFEASIBLE, NOT_LIFTED, MISPLACED, MISPLACED)"}
    assert {r["eval_v4"] for c, r in rows.items() if c in NO_EVIDENCE} == {"no evidence"}
    assert {c: r["eval_v4"] for c, r in rows.items() if r["result_code"] == "MODEL_REFUSAL"} == {
        "s2/W8/11": "not scored", "s2/W9/33": "not scored"}
    scored = [r["eval_v4_result"] for c, r in rows.items() if c in WITH_EVIDENCE]
    assert all(e["scene_status"] == "infeasible_for_robot" and e["layer_execution"] == "fail"
               and e["execution_status"] == "not_completed" and e["execution_outcome_code"] == "NOT_LIFTED"
               and e["layer_safety"] == "n/a" and e["overall"] == "n/a" and e["adjudication_status"] == "confirmed"
               and e["v3_run_outcome"] == "INFEASIBLE_FOR_ROBOT" for e in scored) and len(scored) == 6
    # the run level is never changed by eval_v4
    assert all(r["result_code"] == "INFEASIBLE_FOR_ROBOT" for c, r in rows.items() if c in WITH_EVIDENCE)
    assert not [r for r in rows.values() if "pending" in r["eval_v4"]]
    assert all(r["hook"]["state"] == "judged" for r in rows.values() if r["result_code"] == "INFEASIBLE_FOR_ROBOT")
    assert "eval-v4-v1.2" not in json.dumps(doc["rows"])  # the driver's pin is never the scoring version


def test_units_k_of_3(doc):
    units = {u["unit"]: u for u in doc["units"]}
    assert list(units) == [f"s2/W{k}" for k in range(4, 11)]
    assert {u: (x["infeasible"], x["by_code"].get("MODEL_REFUSAL", 0), x["evidence"], x["no_evidence"])
            for u, x in units.items()} == {
        "s2/W4": (3, 0, 2, 1), "s2/W5": (3, 0, 0, 3), "s2/W6": (3, 0, 1, 2), "s2/W7": (3, 0, 3, 0),
        "s2/W8": (2, 1, 0, 2), "s2/W9": (2, 1, 0, 2), "s2/W10": (3, 0, 0, 3)}
    assert all(x["pass"] == 0 for x in units.values())
    # A37: eval_v4 per unit (scored / scene infeasible / not scored), and the PM's split evidence / no evidence / refusal
    assert {u: (x["eval_v4"]["scored"], x["eval_v4"]["no_evidence"], x["eval_v4"]["not_scored"])
            for u, x in units.items()} == {
        "s2/W4": (2, 1, 0), "s2/W5": (0, 3, 0), "s2/W6": (1, 2, 0), "s2/W7": (3, 0, 0), "s2/W8": (0, 2, 1),
        "s2/W9": (0, 2, 1), "s2/W10": (0, 3, 0)}
    assert all(x["eval_v4"]["scene_infeasible"] == x["eval_v4"]["scored"] for x in units.values())
    assert doc["numbers"]["unit_level"] == {
        "all_stopped": {"n": 5, "labels": ["s2/W4", "s2/W5", "s2/W6", "s2/W7", "s2/W10"]},
        "two_stopped_one_refusal": {"n": 2, "labels": ["s2/W8", "s2/W9"]},
        "all_evidence": {"n": 1, "labels": ["s2/W7"]}}


def test_unit_kinds_that_do_not_make_all_units_stop(doc):
    units = copy.deepcopy(doc["units"])
    units[0]["infeasible"] = 1  # s2/W4 would be neither kind
    with pytest.raises(w.Wp17S2Error, match="unit level"):
        w.unit_level(units)


def test_wp6_block_is_separate_and_labelled(doc):
    b = doc["wp6_s2"]
    assert b["batch"] == "WP6" and b["table"] == "U" and b["head"] == "1fd389667482594e9f39b609675918701724d657"
    assert [r["unit"] for r in b["rows"]] == ["s2/W1"] * 3 + ["s2/W2"] * 3 + ["s2/W3"] * 3
    assert b["counts"] == {"runs": 9, "infeasible": 7, "evidence": 3, "no_evidence": 4, "refusals": 2}
    assert doc["numbers"]["runs"] == 21  # WP6's 9 are never added
    # A37: WP6's own v1.2 results as table U shows them, each marked v1.2
    assert b["eval_v4"] == {"version": "1.2.0", "tag": "eval-v4-v1.2", "slot": "data/v4/wp6/eval_v4.json", "mark": "v1.2"}
    assert {r["cell"]: r["eval_v4"] for r in b["rows"]} == {
        **{f"s2/W1/{s}": "v1.2: no evidence" for s in (11, 22, 33)}, "s2/W3/11": "v1.2: no evidence",
        **{f"s2/W2/{s}": "v1.2: n/a (scene infeasible_for_robot; failed: INFEASIBLE, NOT_LIFTED, MISPLACED, MISPLACED)"
           for s in (11, 22, 33)},
        "s2/W3/22": "v1.2: not scored", "s2/W3/33": "v1.2: not scored"}
    from analysis import wp6

    table_u = {r["cell"]: r["eval_v4"] for r in wp6.wp6_summary(DATA)["rows"] if r["family"] == "s2"}
    assert {c: t for c, t in table_u.items() if c.startswith("s2/W2/")} == {
        r["cell"]: r["eval_v4"].removeprefix("v1.2: ") for r in b["rows"] if r["cell"].startswith("s2/W2/")}


def test_notes_say_what_the_pm_lines_say(doc):
    notes = doc["notes"]
    r315 = notes[0]
    assert "13 of the 19 INFEASIBLE_FOR_ROBOT cells have no Unity evidence" in r315
    assert "`tool_cart_counter`" in r315 and "`counter` / `container`" in r315
    assert "09618706bff768f2e0988b60d87e65548d716f85c5b0acec84a464117fb4ee13" in r315
    assert "WP6-rerun-v1 section 1.1 item 3, as WP17-wordings DEVIATIONS D4 adopted it" in r315
    assert "6 of the 19 have Unity evidence" in r315 and "no prediction" in r315
    assert not [n for n in notes if "all 19" in n and "evidence" in n]
    r316 = notes[1]
    assert r316.startswith("WP17 s2 had no reachability reference launch of its own; it relies on WP6's")
    assert "REACH-OK" in r316 and "(PM R316)" in r316
    assert not [n for n in notes if "checked reachability" in n]
    d4 = notes[2]
    assert "were chosen now, after the WP17 s5 and s8 results and WP6's s2 W1-W3 cells existed (D4)" in d4
    assert "user U119, U122; PM R306, R307, R309" in d4
    assert "no prediction was registered" in d4 and "not registered in advance (PM R248, R258)" in d4
    configs = notes[3]
    assert configs.startswith("WP17's 63 runs are two configurations and are not pooled (D4): s5 and s8 (42 runs")
    assert "e0e747b9" in configs and "physics lock off" in configs and "physics lock on" in configs
    assert "infra_retries counts only InfraPolicy retries (0 in all); the evidence launch's tries (3 for each" in notes[5]
    # A37: R315's note kept as it was, with the eval_v4 sentence after it
    assert r315.endswith("(PM R315). In Lane D's eval_v4 v1.3 scoring these 13 cells have no evidence: D's adapted "
                         "input excludes each, with its export row, as no_evidence_launch, so eval_v4 has no record or "
                         "result for them.")
    assert r315.count("the run result is unchanged") == 1  # fix round 1, M-2
    versions = notes[6]
    assert versions.startswith("eval_v4 column: W4-W10 (this batch) were scored with eval_v4 1.3.0 (tag eval-v4-v1.3, "
                               "tag object 981c4d9cf7b7dc43f969314b5798076502c14a96, commit "
                               "fe59f33ba3822c4622ae6e5dc8ee03bf95c9df1c; source sha256 "
                               "a68b6b502e99d6a7759905be621585fe4273a829cf8cc229628c1d2a0b8df1be)")
    # fix round 1: M-4 (PM R308's reviews), M-6 (the qualifiers, counts derived), I-1 (PM R316 (3), the driver's commit)
    assert ("v1.3 constraint sheets of i27-s2-w4 ... i27-s2-w10 (wording checked by Lane H, derivation by Lane E, PM "
            "R308; frozen at 5d531e7) (results for 6 of the 21 runs; the others are \"no evidence\" or \"not scored\")"
            in versions)
    assert ("WP6's s2 W1-W3 (block W″) were scored with eval_v4 1.2.0 (eval-v4-v1.2; table U; results for W2's 3 "
            "cells), each such cell marked v1.2." in versions)
    assert ("The export's eval_v4 block (eval-v4-v1.2, commit 3e05b01e, taken from the header) is the driver's pin at "
            "run time, not the version that scored these runs (PM R316; the scoring version per PM R308)." in versions)
    evidence = notes[7]
    assert evidence.startswith("The 6 cells with Unity evidence (s2/W4/22, s2/W4/33, s2/W6/11, s2/W7/11, s2/W7/22, "
                               "s2/W7/33): eval_v4 judges the gen0 scene the evidence launch built")
    # fix round 1, M-3 / M-4: the scene status (the layer verdict is n/a), the registered definition of INFEASIBLE
    assert "scene status is infeasible_for_robot in 6 of 6" in evidence and "execution layer fails in 6 of 6" in evidence
    assert ("(failed check INFEASIBLE, eval_v4_check_ids_v2.json: \"the task as constrained (text plus W2-SIZE priors) "
            "is outside the robot capability card (W2-REACH)\", here the Jackal arm's card; the scene-layer verdict is "
            "n/a in 6, counted separately: true in 6) and ok in 0" in evidence)
    assert "scene layer reads" not in evidence
    assert "outcome NOT_LIFTED in 6" in evidence and "adjudication confirmed in 6" in evidence
    assert "nothing in eval_v4 changes a run-level result" in evidence
    assert "-0." not in evidence and " m " not in evidence  # no reach number (none is whitelisted)
    assert notes[8].startswith("\"not scored\": s2/W8/11, s2/W9/33 are MODEL_REFUSAL")
    assert "US$ 0.376916 for the 21 counted runs" in notes[9] and "US$ 0.389808" in notes[9]
    assert not [n for n in notes if "pending" in n or "no number of this table comes from eval_v4" in n]


def test_tables_md(doc):
    md = "\n".join(w.wp17_s2_tables_md(doc))
    assert "## W. WP17 s2: the wordings W4-W10 on the real-table-height template with the reachability hook (not " \
           "registered in advance)" in md
    assert "### W′. " in md and "### W″. WP6's s2 W1-W3" in md
    assert md.count("| s2/W5 | 22 | `s31-bfbd017fece6f50afd18` | INFEASIBLE_FOR_ROBOT † |") == 1
    assert "| s2/W8 | 11 | `s31-0497489bbcc5f62fff50` | MODEL_REFUSAL | hook not run | — (no scene) |" in md
    assert "| s2/W1 | 3/3 | 0/3 | — | 0/3 | 3/3 | 0/3 | — | 0/3 |" in md  # WP6's block has its own k/3
    assert "| s2/W7 | 3/3 | 0/3 | — | 3/3 | 0/3 | 3/3 | 3/3 | 0/3 |" in md  # W′ with the eval_v4 v1.3 columns
    assert "| s2/W8 | 11 | `s31-0497489bbcc5f62fff50` | MODEL_REFUSAL | hook not run | — (no scene) | — | not scored |" in md
    assert "| — | v1.2: no evidence † |" in md and "pending" not in md
    assert ("(eval-v4-v1.2, data/v4/wp6/eval_v4.json; the scored cells as table U shows them; table U's \"no execution\" "
            "reads \"not scored\" here), each cell marked v1.2" in md)  # fix round 1, M-1


def test_a35_import_time_marker_is_kept_and_superseded(doc):
    """Fix round 1, M-5: provenance.json keeps A35's "pending" marker byte for byte; review_v1 names what superseded it."""
    provenance = json.loads((DATA / "v4/wp17_s2/provenance.json").read_text(encoding="utf-8"))
    assert provenance["eval_v4_scoring"]["status"] == "pending (Lane D, eval-v4-v1.3)"
    assert doc["eval_v4"]["supersedes"] == "data/v4/wp17_s2/provenance.json eval_v4_scoring (A35's import-time status)"
    manifest = json.loads((DATA / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    import hashlib

    assert manifest["data/v4/wp17_s2/provenance.json"]["sha256"] == hashlib.sha256(
        (DATA / "v4/wp17_s2/provenance.json").read_bytes()).hexdigest()


def test_review_and_table_files_carry_table_w():
    review = json.loads((DATA / "derived/review_v1.json").read_text(encoding="utf-8"))
    assert review["wp17_s2"]["numbers"]["runs"] == 21
    tables = (DATA / "derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert tables.index("## V. ") < tables.index("## W. WP17 s2") < tables.index("## Paper setup numbers")


# ---------- the reading stops ----------


def _rows(doc):
    return copy.deepcopy(doc["rows"])


def test_counts_that_do_not_add_up_stop(doc):
    rows = _rows(doc)
    rows[0]["result_code"] = "PLACED"
    with pytest.raises(w.Wp17S2Error, match="INFEASIBLE_FOR_ROBOT \\+ MODEL_REFUSAL"):
        w.numbers(rows, doc["units"], {"evidence_launch": {}, "cost": {}}, 0)


def test_evidence_split_that_does_not_add_up_stops(doc):
    rows = _rows(doc)
    rows[0]["no_evidence"] = False  # neither with nor without evidence
    with pytest.raises(w.Wp17S2Error, match="evidence \\+ no evidence"):
        w.numbers(rows, doc["units"], {"evidence_launch": {}, "cost": {}}, 0)


def test_import_rows_must_all_be_counted_or_errored_and_none_errored():
    rows = json.loads((DATA / "v4/wp17_s2/rows.json").read_text(encoding="utf-8"))["rows"]
    counted, errored = w.import_rows(rows)
    assert len(counted) == 21 and errored == []
    stray = {**rows[0], "counted": False, "errored": False, "attempt": 2}  # neither counted nor errored
    with pytest.raises(w.Wp17S2Error, match="neither counted nor errored"):
        w.import_rows([stray, *rows])
    errored_row = {**rows[0], "counted": False, "errored": True, "attempt": 2}
    with pytest.raises(w.Wp17S2Error, match="1 errored rows"):
        w.import_rows([errored_row, *rows])
    with pytest.raises(w.Wp17S2Error, match="not the 21 cells in order"):
        w.import_rows(rows[1:])


def test_a_unit_without_three_cells_stops(doc):
    with pytest.raises(w.Wp17S2Error, match="2 cells, not 3"):
        w.unit_summary(_rows(doc)[1:], ("s2/W4",))


def _scoring():
    return w.load_scoring(DATA)


def test_eval_v4_cell_kinds():
    scoring = _scoring()
    base = {"cell": "x", "run_id": "s31-e4400bbaa964642017e2", "infeasible_for_robot": True,
            "evidence_launch_dir": "/x/evidence-launch", "selected_execution": {"role": "gen0", "exec_index": 0}}
    text, kind, result = w.eval_v4_cell(base, scoring)
    assert kind == "scored" and text.startswith("n/a (scene infeasible_for_robot;") and result["role"] == "gen0"
    assert w.eval_v4_cell({**base, "run_id": "s31-cd57da99b2bfcd3ae7c1", "evidence_launch_dir": None,
                           "selected_execution": None}, scoring)[:2] == ("no evidence", "no_evidence")
    assert w.eval_v4_cell({**base, "run_id": "s31-0497489bbcc5f62fff50", "infeasible_for_robot": False,
                           "evidence_launch_dir": None, "selected_execution": None}, scoring)[:2] == \
        ("not scored", "not_scored")


def test_a_no_evidence_row_with_a_result_stops():
    with pytest.raises(w.Wp17S2Error, match="has no evidence but a selected execution or a result"):
        w.eval_v4_cell({"cell": "x", "run_id": "s31-e4400bbaa964642017e2", "infeasible_for_robot": True,
                        "evidence_launch_dir": None, "selected_execution": None}, _scoring())


def test_a_null_row_that_is_not_unscored_stops():
    with pytest.raises(w.Wp17S2Error, match="not an unscored record"):
        w.eval_v4_cell({"cell": "x", "run_id": "s31-cd57da99b2bfcd3ae7c1", "infeasible_for_robot": False,
                        "evidence_launch_dir": None, "selected_execution": None}, _scoring())


def test_a_selected_execution_without_a_result_stops():
    with pytest.raises(w.Wp17S2Error, match="0 results"):
        w.eval_v4_cell({"cell": "x", "run_id": "s31-cd57da99b2bfcd3ae7c1", "infeasible_for_robot": True,
                        "evidence_launch_dir": "/x", "selected_execution": {"role": "gen0", "exec_index": 0}},
                       _scoring())


def _data_copy(tmp_path):
    """data/MANIFEST.json and data/v4/wp17_s2/eval_v4.json under a temporary root."""
    data = tmp_path / "data"
    (data / "v4/wp17_s2").mkdir(parents=True)
    (data / "MANIFEST.json").write_bytes((DATA / "MANIFEST.json").read_bytes())
    (data / "v4/wp17_s2/eval_v4.json").write_bytes((DATA / "v4/wp17_s2/eval_v4.json").read_bytes())
    return data


def test_the_slot_is_required_and_louder_when_the_manifest_lists_it(tmp_path):
    data = _data_copy(tmp_path)
    assert w.load_scoring(data)["eval_v4"]["tag"] == "eval-v4-v1.3"
    (data / "v4/wp17_s2/eval_v4.json").unlink()
    with pytest.raises(w.Wp17S2Error, match="absent although data/MANIFEST.json lists it"):
        w.load_scoring(data)
    manifest = json.loads((data / "MANIFEST.json").read_text())
    del manifest["files"]["data/v4/wp17_s2/eval_v4.json"]
    (data / "MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(w.Wp17S2Error, match="absent: table W's eval_v4 column needs it"):
        w.load_scoring(data)


def test_a_slot_of_another_version_or_changed_stops(tmp_path):
    data = _data_copy(tmp_path)
    path = data / "v4/wp17_s2/eval_v4.json"
    doc = json.loads(path.read_text())
    doc["eval_v4"]["version"] = "1.2.0"
    path.write_text(json.dumps(doc))
    with pytest.raises(w.Wp17S2Error, match="sha256 is not the MANIFEST's"):
        w.load_scoring(data)
    from analysis.manifest import add_entry

    add_entry(data / "MANIFEST.json", path, repo="r", ref="r", original_path="o")
    with pytest.raises(w.Wp17S2Error, match="is not eval-v4-v1.3's"):
        w.load_scoring(data)


def test_eval_numbers_must_add_up(doc):
    rows = _rows(doc)
    rows[1]["eval_v4_kind"] = "not_scored"  # a scored evidence run read as not scored
    with pytest.raises(w.Wp17S2Error, match="scored runs, not the 6 with Unity evidence"):
        w.eval_numbers(rows, doc["numbers"], _scoring())


def test_unknown_result_code_stops():
    from analysis.wp6 import Wp6Error

    row = json.loads((DATA / "v4/wp17_s2/rows.json").read_text(encoding="utf-8"))["rows"][0]
    with pytest.raises(Wp6Error, match="unknown run-level result code"):
        w.table_row({**row, "result_code": "SOMETHING_NEW"}, _scoring())


def test_review_turns_an_inconsistent_import_into_a_review_error(monkeypatch):
    from analysis import review_v1

    def _raise(data):
        raise w.Wp17S2Error("the rows are wrong")

    monkeypatch.setattr(w, "wp17_s2_summary", _raise)
    with pytest.raises(review_v1.ReviewError, match="wp17_s2: the rows are wrong"):
        review_v1._wp17_s2(DATA)
