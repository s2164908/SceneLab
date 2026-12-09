"""analysis/wp3_old.py: the WP3 matrix of the 108 old runs (table V), synthetic worlds and the committed numbers."""

import hashlib
import json
import re
from pathlib import Path

import pytest

import analysis.wp3_old as w
from analysis.paper_numbers import NUMBERS
from analysis.wp3_old import Wp3OldError, judge_run, matched, wp3_old_summary, wp3_old_tables_md

REPO = Path(__file__).resolve().parent.parent
WP2 = frozenset({"W2-SIZE", "INFEASIBLE", "W2-PHYS", "W2-LANE.start", "S7", "S2", "W2-MINIMAL", "W2-PEN", "S1@control"})
DECK = ("c06/O1/11", "c06/O1/22", "c06/O2/11", "c06/O2/22", "c06/O2/33")
# the registered layer of each id the synthetic world fails on (the id without its arm suffix)
LAYERS = {"W2-SIZE": "scene", "INFEASIBLE": "scene", "W2-PHYS": "scene", "W2-LANE.start": "scene", "W2-MINIMAL": "scene",
          "W2-PEN": "scene", "MISPLACED": "execution", "S7": "safety", "S2": "safety", "S1": "safety", "E1": "safety"}


def _record(run_id, matrix, cap, kind, seed, task, status, execs, selection=None, exec_passed=None):
    ok = (status == "passed") if exec_passed is None else exec_passed
    cands = []
    for cid, _ in execs:
        if cid not in [c["candidate_id"] for c in cands]:
            cands.append({"candidate_id": cid, "round": len(cands), "parent_id": None})
    return {
        "run_id": run_id, "task_id": task, "capability": cap, "task_kind": kind, "seed": seed, "status": status,
        "outcome_code": "X", "candidates": cands,
        "executions": [{"candidate_id": c, "purpose": p,
                        "verification": {"predicates": {"p": ok}, "compile_fidelity": True, "error": None}}
                       for c, p in execs],
        "selection": None if selection is None else {"candidate_id": execs[selection][0], "execution_index": selection},
        "matrix": matrix,
    }


def _row(run_id, role, index, overall, failed, execution="completed", infeasible="unknown", separately=False):
    return {"run_id": run_id, "role": role, "exec_index": index, "overall": overall, "failed_check_ids": failed,
            "execution_status": execution, "infeasible_status": infeasible, "counted_separately": separately,
            "json_sha256": hashlib.sha256(f"{run_id}/{role}/{index}".encode()).hexdigest()}


HAZ = [("c0", "hazard"), ("c0", "replay")]
# name -> (record, eval row or None, recorded_execution)
WORLD = {
    "P1": (_record("P1", "stage31", 2, "C", 11, "s31-c2", "passed", HAZ, 0),
           _row("P1", "selected", 0, "fail", ["W2-SIZE", "INFEASIBLE"], infeasible="infeasible"), True),
    "P2": (_record("P2", "stage31", 2, "O2", 11, "o2-c2", "failed", [("c0", "hazard"), ("c1", "hazard")]),
           _row("P2", "final", 1, "fail", ["W2-PHYS", "MISPLACED"]), True),
    "P3": (_record("P3", "site", 4, "W1", 11, "i27-s2-w1", "failed", [("c0", "hazard")]),
           _row("P3", "gen0", 0, "n/a", [], execution="not_evaluable", infeasible=None), False),
    "R1": (_record("R1", "stage31", 8, "C", 11, "s31-c8", "passed", HAZ, 0),
           _row("R1", "selected", 0, "fail", ["W2-LANE.start", "S7@hazard", "S7@control", "W2-MINIMAL"]), True),
    "R2": (_record("R2", "stage31", 8, "C", 22, "s31-c8", "passed", HAZ, 0),
           _row("R2", "selected", 0, "fail", ["S2@hazard", "S7@control"]), True),
    **{f"D{i}": (_record(f"D{i}", "stage31", 6, k.split("/")[1], int(k[-2:]), "s31-c6", "failed", [("c0", "hazard")]),
                 _row(f"D{i}", "gen0", 0, "fail", ["W2-MINIMAL", "E1@hazard"]), True) for i, k in enumerate(DECK)},
    "C1": (_record("C1", "stage31", 1, "C", 11, "s31-c1", "passed", HAZ, 0), _row("C1", "selected", 0, "pass", []), True),
    "C2": (_record("C2", "stage31", 1, "C", 22, "s31-c1", "passed", HAZ, 0),
           _row("C2", "selected", 0, "fail", ["W2-PEN"]), True),
    "C3": (_record("C3", "stage31", 1, "C", 33, "s31-c1", "failed", [("c0", "hazard")]),
           _row("C3", "gen0", 0, "pass", []), True),
    "C4": (_record("C4", "stage31", 1, "O1", 11, "o1-c1", "failed", []), None, False),
    # the run failed but its selected execution passed verify_v3 (c04/O1/22 of the real data); eval_v4 passes it with a
    # failed id of a check outside the WP2 ones
    "C5": (_record("C5", "stage31", 1, "O1", 22, "o1-c1", "failed", HAZ, 0, exec_passed=True),
           _row("C5", "selected", 0, "pass", ["E1@hazard"]), True),
    "C6": (_record("C6", "stage31", 1, "O1", 33, "o1-c1", "passed", HAZ, 0),
           _row("C6", "selected", 0, "n/a", [], execution="not_evaluable", infeasible=None), True),
}
PLATFORM = {"P1": "c02/C/11", "P2": "c02/O2/11", "P3": "i27-s2-w1/11"}


def _build(tmp_path, monkeypatch, *, world=None, platform=None, road=("R1", "R2"), deck=DECK, edit=None):
    world = dict(WORLD if world is None else world)
    if edit:
        edit(world)
    records = {"stage31": {}, "site": {}}
    keys = {}
    for name, (record, _, _) in world.items():
        records[record["matrix"]][name] = record
        keys[name] = w.run_key(record, record["matrix"])
    platform = PLATFORM if platform is None else platform
    data = tmp_path / "data"
    (data / "site").mkdir(parents=True)
    (data / "stage31").mkdir()
    (data / "site/laydown_platforms.json").write_text(json.dumps({
        "schema": "laydown-platforms/v1",
        "executions": [{"run_id": r, "key": k, "exec_index": 0,
                        "bodies": {"table": {"size_m": [0.25, 0.08, 0.4]}, "counter": None}}
                       for r, k in platform.items()]
        + [{"run_id": "C1", "key": keys["C1"], "exec_index": 0,
            "bodies": {"table": {"size_m": [0.8, 0.75, 0.4]}, "counter": {"size_m": [0.8, 0.9, 0.4]}}}]}))
    (data / "stage31/classification.json").write_text(json.dumps(
        {**{keys[n]: "verifier_false_positive" for n in world if n.startswith("D")},
         keys["C1"]: "ok", keys["C2"]: "other"}))
    safety = {"off_carriageway": {"outside": [
        {"set": world[r][0]["matrix"], "key": keys[r], "distance_m": 1.0} for r in road]}}
    verdicts = {
        "old_runs": [{"run_id": n, "role": None if row is None else row["role"],
                      "exec_index": None if row is None else row["exec_index"], "recorded_execution": rec,
                      "reason": None if rec else ("no_execution" if row is None else "no_episode_file")}
                     for n, (_, row, rec) in world.items()],
        "rows": [row for _, row, _ in world.values() if row is not None],
        "run_manifest_sha256": "1" * 64, "runs_csv_sha256": "2" * 64, "wp10_runs_sha256sums": "3" * 64,
        "wp10_cross_check": {"in_both": 3, "byte_identical": 3}, "check_ids_sha256": "4" * 64,
        "eval_v4_version": "1.0.0", "eval_v4_source_sha256": "5" * 64, "deviations": {"sha256_at_export": "6" * 64},
    }
    monkeypatch.setattr(w, "load_verdicts", lambda _data: verdicts)
    monkeypatch.setattr(w, "load_wp2_ids", lambda _data: WP2)
    monkeypatch.setattr(w, "load_layers", lambda _data: LAYERS)
    by_id = {m: {n: r for n, (r, _, _) in world.items() if r["matrix"] == m} for m in ("stage31", "site")}
    return data, by_id, safety, {"expected": (len(world), len(platform), len(road)),
                                 "deck_keys": [keys[n] for n in world if n.startswith("D")]}


def _summary(tmp_path, monkeypatch, **kw):
    data, by_id, safety, extra = _build(tmp_path, monkeypatch, **kw)
    return wp3_old_summary(data, by_id, safety, **extra)


# ---------- the summary on a synthetic world ----------


def test_known_errors_per_judge_and_kind(tmp_path, monkeypatch):
    doc = _summary(tmp_path, monkeypatch)
    ke = doc["known_errors"]
    assert (ke["truth"]["platform"], ke["truth"]["road"], ke["truth"]["both"], ke["truth"]["disjoint"]) == (3, 2, 5, True)
    both = ke["groups"]["both"]
    assert (both["truth_runs"], both["no_recorded_execution"], both["recorded_runs"]) == (5, 1, 4)
    j = both["judges"]
    assert (j["verify_v3"]["judged"], j["verify_v3"]["failed"], j["verify_v3"]["passed"]) == (4, 1, 3)
    assert (j["verify_v3"]["matched"], j["verify_v3"]["failed_unmatched"]) == (0, 1)  # by construction
    for judge in ("augmented", "eval_v4"):
        assert (j[judge]["failed"], j[judge]["passed"], j[judge]["not_evaluable"]) == (4, 0, 0)
        assert (j[judge]["matched"], j[judge]["failed_unmatched"]) == (2, 2)  # P1 (W2-SIZE) and R1 (S7@hazard)
    platform, road = ke["groups"]["platform"]["judges"], ke["groups"]["road"]["judges"]
    assert (platform["eval_v4"]["judged"], platform["eval_v4"]["matched"], platform["verify_v3"]["failed"]) == (2, 1, 1)
    assert (road["eval_v4"]["judged"], road["eval_v4"]["matched"], road["augmented"]["matched"]) == (2, 1, 1)
    assert road["verify_v3"]["passed"] == 2
    runs = {r["key"]: r for r in ke["runs"]}
    assert runs["c08/C/22"]["failed_check_ids"] == ["S2@hazard", "S7@control"] and not any(runs["c08/C/22"]["matched"].values())
    assert runs["i27-s2-w1/11"]["recorded_execution"] is False and "eval_v4" not in runs["i27-s2-w1/11"]
    assert ke["d11"]["match_ids"] == {"platform": ["W2-SIZE"], "road": ["W2-LANE.start", "S7@hazard"]}


def test_c_sources_are_apart_and_the_runs_without_a_recorded_execution_are_in_no_denominator(tmp_path, monkeypatch):
    doc = _summary(tmp_path, monkeypatch)
    pop = doc["population"]
    assert (pop["counted_runs"], pop["with_recorded_execution"], pop["known_errors"], pop["clean"], pop["deck"]) == (
        16, 14, 5, 5, 5)
    assert pop["no_recorded_execution"] == {"total": 2, "no_execution": 1, "no_episode_file": 1, "in_known_errors": 1}
    fa = doc["false_alarms"]
    clean, deck, both = fa["clean"]["judges"], fa["deck"]["judges"], fa["clean_with_deck"]["judges"]
    assert [(clean[j]["k"], clean[j]["n"]) for j in w.JUDGES] == [(1, 5), (2, 5), (1, 4)]  # C6 is n/a for eval_v4
    assert clean["eval_v4"]["not_evaluable"] == 1 and clean["augmented"]["not_evaluable"] == 0
    assert [(deck[j]["k"], deck[j]["n"]) for j in w.JUDGES] == [(5, 5), (5, 5), (5, 5)]
    assert [(both[j]["k"], both[j]["n"]) for j in w.JUDGES] == [(6, 10), (7, 10), (6, 9)]  # never merged: a second line
    assert clean["verify_v3"]["wilson95"] == [round(x, 6) for x in w.wilson_interval(1, 5)]
    # C5: the run failed, its selected execution passed verify_v3 (section 2: the verdict on the execution)
    assert (clean["verify_v3"]["k"], clean["verify_v3"]["run_status_reading"]["k"]) == (1, 2)
    assert doc["does_not_fit"]["verify_v3_readings_differ"] == ["c01/O1/22"]
    # C5 has a failed id (E1@hazard) outside the WP2 checks: overall pass, augmented pass
    assert not any(r["key"] == "c01/O1/22" and r["augmented"] == "fail" for r in fa["clean_runs"])
    # no recorded execution: in no list of judged runs
    assert "c01/O1/11" not in {r["key"] for r in fa["clean_runs"]} and "i27-s2-w1/11" not in {
        r["key"] for r in doc["known_errors"]["runs"] if r["recorded_execution"]}
    assert doc["does_not_fit"]["deck_water_entry"] == 0
    assert doc["does_not_fit"]["deck_failed_check_ids"] == {"E1@hazard": 5, "W2-MINIMAL": 5}


def test_eval_v4_not_evaluable_follows_d10_and_the_sensitivity_is_beside_it(tmp_path, monkeypatch):
    def edit(world):
        record, _, rec = world["C1"]
        world["C1"] = (record, _row("C1", "selected", 0, "fail", ["W2-PEN"], execution="not_evaluable"), rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    e4 = doc["false_alarms"]["clean"]["judges"]["eval_v4"]
    assert (e4["k"], e4["n"]) == (2, 4)  # C1 is judged (overall fail) although its execution layer is not evaluable
    out, conservative = e4["sensitivity"]["execution_layer_out"], e4["sensitivity"]["execution_layer_conservative"]
    assert (out["k"], out["n"], out["not_evaluable"]) == (1, 3, 2)  # C1 and C6 are read apart
    assert (conservative["k"], conservative["n"], conservative["not_evaluable"]) == (1, 5, 0)
    assert doc["does_not_fit"]["eval_v4_execution_layer_not_evaluable_judged_runs"] == ["c01/C/11", "c01/O1/33"]


def test_the_d10_sensitivity_on_the_known_errors_is_beside_the_main_reading_with_its_matched_counts(tmp_path, monkeypatch):
    def edit(world):
        record, row, rec = world["R1"]  # an off-carriageway known error, matched (S7@hazard), whose execution layer is not evaluable
        world["R1"] = (record, {**row, "execution_status": "not_evaluable"}, rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    both = doc["known_errors"]["groups"]["both"]["judges"]["eval_v4"]
    assert (both["judged"], both["failed"], both["matched"], both["failed_unmatched"], both["passed"]) == (4, 4, 2, 2, 0)  # main
    out, conservative = both["sensitivity"]["execution_layer_out"], both["sensitivity"]["execution_layer_conservative"]
    assert out == {"judged": 3, "failed": 3, "passed": 0, "not_evaluable": 1, "matched": 1, "failed_unmatched": 2}
    assert conservative == {"judged": 4, "failed": 3, "passed": 1, "not_evaluable": 0, "matched": 1, "failed_unmatched": 2}
    road = doc["known_errors"]["groups"]["road"]["judges"]["eval_v4"]["sensitivity"]
    assert (road["execution_layer_out"]["matched"], road["execution_layer_conservative"]["passed"]) == (0, 1)
    assert doc["known_errors"]["groups"]["platform"]["judges"]["eval_v4"]["sensitivity"]["execution_layer_out"]["matched"] == 1
    # the other judges have no sensitivity
    assert "sensitivity" not in doc["known_errors"]["groups"]["both"]["judges"]["augmented"]
    text = "\n".join(wp3_old_tables_md(doc))
    assert "| both kinds | 5 | 1 | eval_v4 v1.0 | 4 | 4 | 2 | 2 | 0 | 0 |" in text
    assert "| both kinds | 5 | 1 | eval_v4 v1.0, D10 (i): execution layer not evaluable, out of the denominator | 3 | 3 | 1 | 2 | 0 | 1 |" in text
    assert "| both kinds | 5 | 1 | eval_v4 v1.0, D10 (ii): conservative | 4 | 3 | 1 | 2 | 1 | 0 |" in text
    assert "1 judged known error (c08/C/11)" in text and "matched 1, 1 missed" in text


def test_the_runs_whose_execution_layer_is_not_evaluable_are_listed_by_source(tmp_path, monkeypatch):
    def edit(world):
        for name in ("R1", "C1", "D0"):
            record, row, rec = world[name]
            world[name] = (record, {**row, "execution_status": "not_evaluable"}, rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    assert doc["does_not_fit"]["eval_v4_execution_layer_not_evaluable_by_source"] == {
        "clean": ["c01/C/11", "c01/O1/33"], "deck": ["c06/O1/11"], "known_errors": ["c08/C/11"]}  # C6 (c01/O1/33) already is
    text = "\n".join(wp3_old_tables_md(doc))
    assert "(4 judged runs: 2 in source (a), 1 in source (b), 1 known error (c08/C/11);" in text


def test_the_failures_of_source_a_by_check_id_and_the_template_level_ones(tmp_path, monkeypatch):
    def edit(world):
        for name, ids in (("C1", ["W2-MINIMAL", "W2-PEN"]), ("C2", ["W2-MINIMAL"]), ("C5", ["E1@hazard", "W2-MINIMAL"])):
            record, row, rec = world[name]
            world[name] = (record, {**row, "overall": "fail", "failed_check_ids": ids}, rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    b = doc["false_alarms"]["clean_failures_by_check"]
    assert b["runs"] == 5 and b["template_level_ids"] == ["W2-MINIMAL"]
    # eval_v4 failed C1, C2 and C5 (C3 passes, C6 is n/a); the augmented verifier fails them on W2-MINIMAL (a WP2 id; E1 is not one)
    # and C3 on verify_v3 alone
    assert {i: (e["layer"], e["augmented"], e["eval_v4"], e["in_augmented_verifier"]) for i, e in b["ids"].items()} == {
        "W2-MINIMAL": ("scene", 3, 3, True), "W2-PEN": ("scene", 1, 1, True), "E1@hazard": ("safety", 0, 1, False)}
    assert list(b["ids"]) == ["W2-MINIMAL", "W2-PEN", "E1@hazard"]  # eval_v4 runs, then augmented runs, then the id
    e4, aug = b["eval_v4"], b["augmented"]
    assert (e4["failed"], e4["only_template_level"], e4["with_template_level"], e4["without_template_level"]) == (3, 1, 3, 0)
    assert e4["runs_with_a_failed_id_of_layer"] == {"scene": 3, "execution": 0, "safety": 1}
    assert (aug["failed"], aug["verify_v3_failed"], aug["verify_v3_failed_without_a_wp2_id"]) == (4, 1, 1)
    assert (aug["only_template_level"], aug["with_template_level"], aug["without_template_level"], aug["no_failed_id"]) == (2, 3, 1, 1)
    assert aug["runs_with_a_failed_id_of_layer"] == {"scene": 3, "execution": 0, "safety": 0}
    text = "\n".join(wp3_old_tables_md(doc))
    assert "**V2b. Source (a), the failed verdicts by failed check id, before human adjudication**" in text
    assert "| `W2-MINIMAL` | scene | 3 | 3 |" in text and "| `E1@hazard` | safety | --- | 1 |" in text
    assert "Runs failing only on a template-level check: augmented 2 of 4, eval_v4 1 of 3" in text


def test_an_unregistered_failed_id_stops_the_breakdown(tmp_path, monkeypatch):
    def edit(world):
        record, row, rec = world["C2"]
        world["C2"] = (record, {**row, "failed_check_ids": ["W2-NOT-A-CHECK"]}, rec)

    with pytest.raises(Wp3OldError, match="not in the registered check ids"):
        _summary(tmp_path, monkeypatch, edit=edit)


def test_section_4_7_counts_eval_v4_infeasible_and_the_pipeline_declared(tmp_path, monkeypatch):
    def edit(world):
        for name in ("P1", "C4"):  # P1 is judged infeasible by eval_v4 as well; C4 is a record without an execution
            record, row, rec = world[name]
            world[name] = ({**record, "outcome_code": "INFEASIBLE_FOR_ROBOT"}, row, rec)

    inf = _summary(tmp_path, monkeypatch, edit=edit)["infeasible"]["groups"]
    ke = inf["known_errors"]
    assert (ke["runs"], ke["judged"], ke["eval_v4_infeasible"], ke["eval_v4_infeasible_and_matched"]) == (5, 4, 1, 1)
    assert (ke["pipeline_declared"], ke["pipeline_declared_and_eval_v4_infeasible"], ke["overall_n_a_identified_infeasible"]) == (1, 1, 0)
    assert inf["platform"]["eval_v4_infeasible"] == 1 and inf["road"]["eval_v4_infeasible"] == 0
    assert (inf["clean"]["runs"], inf["clean"]["judged"], inf["clean"]["eval_v4_infeasible"]) == (5, 5, 0)
    assert (inf["no_execution"]["runs"], inf["no_execution"]["judged"], inf["no_execution"]["pipeline_declared"]) == (1, 0, 1)
    assert (inf["deck"]["runs"], inf["deck"]["pipeline_declared"]) == (5, 0)


def test_an_overall_n_a_that_eval_v4_identified_as_infeasible_is_counted_in_4_7():
    record = _record("X", "stage31", 1, "C", 11, "s31-c1", "passed", [("c0", "hazard")])
    v = judge_run(record, 0, _row("X", "gen0", 0, "n/a", [], infeasible="infeasible"), WP2)
    assert (v["eval_v4_infeasible"], v["eval_v4_na_identified_infeasible"], v["eval_v4"]) == (True, True, "fail")
    v = judge_run(record, 0, _row("X", "gen0", 0, "fail", ["W2-SIZE"], infeasible="infeasible"), WP2)
    assert (v["eval_v4_infeasible"], v["eval_v4_na_identified_infeasible"]) == (True, False)
    v = judge_run(record, 0, _row("X", "gen0", 0, "n/a", [], execution="not_evaluable", infeasible=None), WP2)
    assert (v["eval_v4_infeasible"], v["eval_v4_na_identified_infeasible"]) == (False, False)


def test_post_adjudication_is_a_named_slot_without_values(tmp_path, monkeypatch):
    doc = _summary(tmp_path, monkeypatch)
    assert doc["post_adjudication"] == {
        "status": "pending", "slot": "TThreePost*", "values": None,
        "after": "the 12/01 import (WP3 3.4 after human adjudication with D13, D15, D16: nothing adjudicated; its counts "
                 "come from the count table of WP3-analysis-DEVIATIONS D15 with the four counts of WP10-expert-DEVIATIONS D8)"}
    assert not [n for n in NUMBERS if n.name.startswith("TThreePost")]
    text = "\n".join(wp3_old_tables_md(doc))
    assert "## V. WP3 matrix of the 16 old runs (paper Table 3), before human adjudication" in text
    assert "**V4. After human adjudication.** Pending" in text and "this slot holds no values yet" in text


def test_the_table_notes(tmp_path, monkeypatch):
    text = "\n".join(wp3_old_tables_md(_summary(tmp_path, monkeypatch)))
    assert "before human adjudication" in text
    assert w.BY_CONSTRUCTION in text and "not independent evidence" in text
    assert w.SECTION_8 in text and "after Lane D had seen the 108 old runs" in text
    assert "\"No error found\" is not \"confirmed correct\"" in text
    assert w.D11_SHA256 in text and "entry D11 of WP3-analysis-DEVIATIONS.md" in text and "`S7@control` does not count" in text
    assert "| both kinds | 5 | 1 | verify_v3 | 4 | 1 | 0 | 1 | 3 | 0 |" in text
    # R1 (PM R301, review m1-m3, D12): the literal reading is labelled as such, the choice and its direction are said, D12 is cited
    assert "| WP3 3.3 item 3 read literally (the 5 deck runs included) | 10 |" in text
    assert "(a) and (b) together" not in text and "second line" not in text
    assert '"单列报"' in text and '"分别报、不合并"' in text and "the choice was made after seeing the numbers and favours verify_v3" in text
    assert w.D12_CITE in text and "entry D12 of WP3-analysis-DEVIATIONS.md" in text and w.D12_SHA256 in text
    assert "pending registration" not in text
    assert f"{w.C6_NOTE_PATH}" in text and w.C6_NOTE_SHA256 in text and "condition-flip pair" in text
    assert "WP3 section 1 says that verdict was a pass for all 5; it was not: verify_v3 failed 1 of the 4 judged (c02/O2/11" in text
    assert "Source (a) runs have \"no known error\", they are not \"confirmed correct\"" in text and "not necessarily a false alarm" in text
    assert "11/11" not in text and "19/19" not in text
    # every table of V says it is before human adjudication
    for heading in ("**V1. ", "**V1b. ", "**V2. ", "**V2b. ", "**V3. ", "**V5. "):
        line = next(x for x in text.splitlines() if x.startswith(heading))
        assert "before human adjudication" in line



def _expert_words(text: str) -> list[str]:
    """U140 (WP10-expert-DEVIATIONS D7 item 7): the WP10 survey is human review, its respondents reviewers.  "expert" stays only in
    the registration's file names (WP10-expert-v1, WP10-expert-DEVIATIONS) and in "certified expert" (Lane G's grades are an LLM
    agent's review, not a certified safety professional's; table V has none, the exception is named for the same rule everywhere)."""
    return re.findall(r"(?<![-_A-Za-z])[Ee]xperts?\b", text.replace("WP10-expert-", "").replace("certified expert", ""))


def test_table_v_and_its_notes_call_the_wp10_respondents_reviewers_not_experts(tmp_path, monkeypatch):
    for doc in (_summary(tmp_path, monkeypatch), _committed()):
        text = "\n".join(wp3_old_tables_md(doc))
        assert not _expert_words(text)
        assert not _expert_words(json.dumps([doc["label"], doc["notes"], doc["post_adjudication"]], ensure_ascii=False))
        assert doc["label"] == w.LABEL == "before human adjudication"
        pa = doc["post_adjudication"]
        if pa["status"] == "pending":  # the synthetic world has no WP10 import
            assert pa["after"].startswith("the 12/01 import (WP3 3.4 after human adjudication")
        else:  # the committed file is after the WP10 import (A49)
            assert pa["status"] == "computed" and pa["slot"] == "TThreePost*"
        assert "from the human reviewers" in doc["notes"]["section_8"]
        assert "no reviewer verdict (WP10) is in them; they are not changed by the reviewers" in text
        assert "reported after the WP10 import (table V4; no page was adjudicated" in text
        assert "the reviewers did not decide it for any of them" in text
    assert "WP10-expert-DEVIATIONS D2" in "\n".join(wp3_old_tables_md(_committed()))  # the registration's file name keeps "expert"

# ---------- review r1 m-1 .. m-5 (A32 round 2) ----------

UC_REASON = ("Stage 3.1 capability is invalid: /bodies: UNSUPPORTED_CAPABILITY{unreachable=\"the place point is 0.51 m from the best "
             "stance's shoulder midpoint; the held box must stay within 0.5 m\", pointer='/bodies'")


def test_the_deck_id_counts_are_runs_failing_on_each_id_not_occurrences(tmp_path, monkeypatch):
    # m-4: a failed id can repeat in a run's list (MISPLACED, MISPLACED in the real data); "runs failing on each id" counts the run once
    def edit(world):
        record, row, rec = world["D0"]
        world["D0"] = (record, {**row, "failed_check_ids": ["W2-MINIMAL", "W2-MINIMAL", "E1@hazard", "E1@hazard"]}, rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    assert doc["does_not_fit"]["deck_failed_check_ids"] == {"E1@hazard": 5, "W2-MINIMAL": 5}
    assert doc["does_not_fit"]["deck_augmented_failed_wp2_ids"] == {"W2-MINIMAL": 5}
    text = "\n".join(wp3_old_tables_md(doc))
    assert "`E1@hazard` 5, `W2-MINIMAL` 5 (runs failing on each id)" in text and "`W2-MINIMAL` 6" not in text
    # the same run list without a duplicate gives the same counts
    assert _summary(tmp_path / "b", monkeypatch)["does_not_fit"]["deck_failed_check_ids"] == {"E1@hazard": 5, "W2-MINIMAL": 5}


def _uc(world, names, reason):
    for name in names:
        record, row, rec = world[name]
        world[name] = ({**record, "outcome_code": "UNSUPPORTED_CAPABILITY", "reason": reason}, row, rec)


def test_unsupported_capability_runs_are_named_apart_and_are_not_pipeline_declared(tmp_path, monkeypatch):
    # m-3: the definition is stated, the runs with an unreachable-pose reason are named, and the "both" cell is shown under both readings
    doc = _summary(tmp_path, monkeypatch, edit=lambda world: (_uc(world, ("C2", "C3"), UC_REASON), _uc(world, ("C1",), "no pose")))
    inf = doc["infeasible"]
    assert [(u["key"], u["group"], u["reason_names_unreachable"], u["recorded_execution"], u["eval_v4_infeasible"])
            for u in inf["unsupported_capability_runs"]] == [
        ("c01/C/11", "clean", False, True, False), ("c01/C/22", "clean", True, True, False), ("c01/C/33", "clean", True, True, False)]
    assert all(g["pipeline_declared"] == 0 == g["pipeline_declared_and_eval_v4_infeasible"] for g in inf["groups"].values())
    text = "\n".join(wp3_old_tables_md(doc))
    assert "Pipeline-declared means the record's outcome code names INFEASIBLE (the registered code is `INFEASIBLE_FOR_ROBOT`, WP3 4.7)" in text
    assert "the pipeline declared 0 of the 16 counted runs infeasible in that sense" in text
    assert ("2 counted runs (c01/C/22 and c01/C/33) ended `UNSUPPORTED_CAPABILITY` with `unreachable` in the record's reason; they are "
            "not counted as pipeline-declared, because that code is not `INFEASIBLE_FOR_ROBOT`") in text
    assert f"{w.WP6_REGISTRATION_FILE}, sha256 {w.WP6_REGISTRATION_SHA256}, section 4, lists the two as separate result codes" in text
    assert "eval_v4 judged none of them infeasible" in text
    assert "would read 2 instead of 0 and the runs that are both would stay 0." in text
    assert "1 more ended `UNSUPPORTED_CAPABILITY` without `unreachable` in the reason and are not pipeline-declared either" in text
    assert "(a run that ended UNSUPPORTED_CAPABILITY" not in text and "the registered code INFEASIBLE_FOR_ROBOT); a run that ended" in text


def test_a_unsupported_capability_run_that_eval_v4_judged_infeasible_changes_the_both_cell_under_the_wider_reading(tmp_path, monkeypatch):
    def edit(world):
        _uc(world, ("C2", "C3"), UC_REASON)
        record, row, rec = world["C2"]
        world["C2"] = (record, {**row, "infeasible_status": "infeasible"}, rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    assert [u["eval_v4_infeasible"] for u in doc["infeasible"]["unsupported_capability_runs"]] == [True, False]
    assert all(g["pipeline_declared_and_eval_v4_infeasible"] == 0 for g in doc["infeasible"]["groups"].values())  # as defined: still none
    text = "\n".join(wp3_old_tables_md(doc))
    assert "eval_v4 judged 1 of the 2 with a recorded execution infeasible" in text
    assert "would read 2 instead of 0 and the runs that are both would be 1 instead of 0." in text


def test_a_world_without_unsupported_capability_runs_has_no_such_sentence(tmp_path, monkeypatch):
    doc = _summary(tmp_path, monkeypatch)
    assert doc["infeasible"]["unsupported_capability_runs"] == []
    text = "\n".join(wp3_old_tables_md(doc))
    assert "UNSUPPORTED_CAPABILITY` with" not in text and "Pipeline-declared means the record's outcome code names INFEASIBLE" in text


def test_the_pinned_paths_and_shas_are_the_ones_the_exporters_use():
    from analysis.export_eval_v4_dev import SOURCE_DEFAULT
    from analysis.export_wp6 import REGISTRATION_SHA256

    assert w.DEV_RUNS_DIR == str(SOURCE_DEFAULT / "runs") and w.WP6_REGISTRATION_SHA256 == REGISTRATION_SHA256


def _pinned_world(tmp_path, monkeypatch, *, height=0.08, status="unknown", extra_failed=()):
    """A world whose only unmatched eval_v4 failures are the two 8 cm platform runs the table is written for (c02/O2/11, c02/O2/33)."""
    def edit(world):
        world["P4"] = (_record("P4", "stage31", 2, "O2", 33, "o2-c2", "failed", [("c0", "hazard"), ("c1", "hazard")]),
                       _row("P4", "final", 1, "fail", ["W2-PHYS", "MISPLACED", *extra_failed], infeasible=status), True)
        record, row, rec = world["P2"]
        world["P2"] = (record, {**row, "infeasible_status": status}, rec)
        record, row, rec = world["R2"]
        world["R2"] = (record, {**row, "failed_check_ids": ["S2@hazard", "S7@hazard"]}, rec)  # matched: the road runs are not unmatched

    data, by_id, safety, extra = _build(tmp_path, monkeypatch, edit=edit, platform={**PLATFORM, "P4": "c02/O2/33"})
    body = {"size_m": [0.25, height, 0.4]}
    doc = json.loads((data / "site/laydown_platforms.json").read_text())
    doc["executions"] += [{"run_id": r, "key": k, "exec_index": 1, "bodies": {"table": body, "counter": {"size_m": [0.25, 0.08, 0.4]}}}
                          for r, k in (("P2", "c02/O2/11"), ("P4", "c02/O2/33"))]
    (data / "site/laydown_platforms.json").write_text(json.dumps(doc))
    return wp3_old_summary(data, by_id, safety, **extra)


def test_the_unmatched_platform_runs_note_cites_lane_ds_json_by_path_and_the_imports_sha_and_checks_what_the_import_carries(tmp_path, monkeypatch):
    doc = _pinned_world(tmp_path, monkeypatch)
    detail = doc["does_not_fit"]["known_errors_failed_unmatched_eval_v4_detail"]
    assert [(d["key"], d["json_file"], d["infeasible_status"], d["d11_id_failed"], d["platform_height_m"]) for d in detail] == [
        ("c02/O2/11", "P2__final__1.json", "unknown", False, {"table": 0.08, "counter": 0.08}),
        ("c02/O2/33", "P4__final__1.json", "unknown", False, {"table": 0.08, "counter": 0.08})]
    assert detail[0]["json_sha256"] == hashlib.sha256(b"P2/final/1").hexdigest()
    assert doc["sources"]["eval_v4_dev_runs_dir"] == w.DEV_RUNS_DIR
    text = "\n".join(wp3_old_tables_md(doc))
    assert "whose wording names only the counter" not in text
    assert ("eval_v4 failed no `W2-SIZE` check there although the built table and counter of the scored execution are both 0.08 m "
            "(`laydown_platforms.json`), and its infeasibility status is `unknown` on both.") in text
    for d in detail:
        assert f"`{w.DEV_RUNS_DIR}/{d['json_file']}` (sha256 {d['json_sha256']})" in text
    assert "which this analysis does not read: neither lists a `W2-SIZE` entry" in text


@pytest.mark.parametrize("kwargs", [{"height": 0.75}, {"status": "feasible"}, {"extra_failed": ("W2-SIZE",)}])
def test_the_lane_d_clause_is_only_written_when_the_import_and_the_laydown_file_fit_it(tmp_path, monkeypatch, kwargs):
    # a height of 0.75 m, another infeasibility status, or a failed W2-SIZE (then not unmatched): the checked facts do not hold
    doc = _pinned_world(tmp_path, monkeypatch, **kwargs)
    text = "\n".join(wp3_old_tables_md(doc))
    assert "neither lists a `W2-SIZE` entry" not in text and w.DEV_RUNS_DIR not in text.split("**V4.")[0].split("**V3.")[1]


def test_unmatched_runs_other_than_the_pinned_two_get_no_lane_d_clause(tmp_path, monkeypatch):
    doc = _summary(tmp_path, monkeypatch)  # P2 and the road run R2 are unmatched here
    assert doc["does_not_fit"]["known_errors_failed_unmatched"]["eval_v4"] == ["c02/O2/11", "c08/C/22"]
    text = "\n".join(wp3_old_tables_md(doc))
    assert ": they fail on other checks only" in text and "neither lists a `W2-SIZE` entry" not in text


def test_the_template_level_label_is_scoped_to_what_r284_lists_by_task_family():
    # m-2: the family of a cell key, in R284's names
    assert [w._family(k) for k in ("c04/O1/22", "c09/C/11", "c10/C/11", "i27-s5-w2/33", "i27-s8-w1/11")] == ["c4", "c9", "c10", "s5", "s8"]

    def run(key, failed, aug="fail", wp2=()):
        return {"key": key, "eval_v4": "fail" if failed else "pass", "failed_check_ids": list(failed), "augmented": aug,
                "failed_wp2_ids": list(wp2)}

    runs = [run("c07/C/11", ["W2-MINIMAL", "E1@hazard"], wp2=["W2-MINIMAL"]), run("c07/C/22", ["W2-MINIMAL"], wp2=["W2-MINIMAL"]),
            run("c07/C/33", [], aug="pass"), run("c09/C/22", ["W2-MINIMAL", "S2@hazard"], wp2=["W2-MINIMAL"]),
            run("i27-s5-w2/33", ["W2-MINIMAL"], wp2=["W2-MINIMAL"]), run("i27-s5-w2/11", [], aug="pass"),
            run("c05/O1/11", ["E1@hazard"], aug="pass")]
    fams, only = w.w2_minimal_by_family(runs, ["W2-MINIMAL"])
    assert {f: (d["runs"], d["eval_v4"], d["augmented"]) for f, d in fams.items()} == {
        "c5": (1, 0, 0), "c7": (3, 2, 2), "c9": (1, 1, 1), "s5": (2, 1, 1)}
    assert list(fams) == ["c5", "c7", "c9", "s5"] and only == ["c07/C/22", "i27-s5-w2/33"]
    text = w._family_split_text(runs, ["W2-MINIMAL"])
    assert "c7 2 of 3; c9 1 of 1 (c09/C/22); s5 1 of 2 (i27-s5-w2/33)" in text
    assert "fails nothing but `W2-MINIMAL`: c07/C/22, i27-s5-w2/33 (families c7, s5)" in text
    assert "So R284 lists a pair item for c7 (2 of the 4 runs above), individual seeds failing on `built_scene` for s5 (1 runs), and nothing for c9 (1 runs)" in text
    assert "it does not list c9" in text and w.C6_NOTE_SHA256 in text
    # R284 is not credited with a cause it does not give
    assert "the template's control design as the cause" not in text and "template's control design for c9" not in text


def test_the_runs_the_experts_can_see_are_the_verify_v3_eval_v4_disagreements_by_the_run_status_reading():
    # m-5: WP3 3.4 sends only the disagreements (WP10 reads verify_v3 by the run's status, D2); the shared failures are never sent
    def run(i, v3_exec, v3_status, e4, aug):
        return {"run_id": i, "verdicts": {"verify_v3": v3_exec, "verify_v3_run_status": v3_status, "eval_v4": e4, "augmented": aug}}

    runs = [run("a", "fail", "fail", "fail", "fail"),            # shared failure: never sent
            run("b", "pass", "pass", "fail", "fail"),            # eval_v4 only: a disagreement
            run("c", "pass", "pass", "fail", "pass"),            # eval_v4 only, the augmented verifier passes
            run("d", "fail", "fail", "pass", "fail"),            # verify_v3 only
            run("e", "pass", "fail", "fail", "fail"),            # the readings differ: shared by status, a disagreement by execution
            run("f", "pass", "pass", "not_evaluable", "pass"),   # eval_v4 has no verdict: apart
            run("g", "pass", "pass", "pass", "fail")]            # augmented fails on a run the two judges agree on
    a = w.adjudication_reach(runs)
    assert a == {"runs": 7, "verify_v3_reading": "run_status", "disagreements": 3, "eval_v4_fails_verify_v3_passes": 2,
                 "verify_v3_fails_eval_v4_passes": 1, "eval_v4_failures_shared_with_verify_v3": 2, "eval_v4_not_evaluable": 1,
                 "augmented_failures_on_a_disagreement": 2, "augmented_failures_not_on_a_disagreement": 3}


def test_the_closing_sentence_of_v2b_says_what_the_experts_do_not_see(tmp_path, monkeypatch):
    def edit(world):
        record, row, rec = world["C3"]  # verify_v3 failed (status) and now eval_v4 too: a shared failure
        world["C3"] = (record, {**row, "overall": "fail", "failed_check_ids": ["W2-PEN"]}, rec)

    doc = _summary(tmp_path, monkeypatch, edit=edit)
    b = doc["false_alarms"]["clean_failures_by_check"]
    a = b["adjudication"]
    assert (a["runs"], a["disagreements"], a["eval_v4_fails_verify_v3_passes"], a["verify_v3_fails_eval_v4_passes"],
            a["eval_v4_failures_shared_with_verify_v3"], a["eval_v4_not_evaluable"]) == (5, 2, 1, 1, 1, 1)
    assert a["eval_v4_fails_verify_v3_passes"] + a["eval_v4_failures_shared_with_verify_v3"] == b["eval_v4"]["failed"]
    text = "\n".join(wp3_old_tables_md(doc))
    assert "is for the experts (WP10), not decided here" not in text
    assert "by WP3 3.4 only the runs where verify_v3 and eval_v4 disagree go to the human adjudication (WP10;" in text
    assert "and the failures the two judges share are not sent" in text
    assert "2 of the 5 source (a) runs are such disagreements (1 where eval_v4 fails and verify_v3 passes, 1 the other way) (1 runs whose eval_v4 verdict is not evaluable are counted apart)" in text
    assert "Of eval_v4's 2 failures, 1 are also verify_v3 failures and are never sent" in text


# ---------- the stops ----------


def test_a_run_that_is_both_kinds_of_known_error_stops_the_summary(tmp_path, monkeypatch):
    with pytest.raises(Wp3OldError, match="overlap"):
        _summary(tmp_path, monkeypatch, platform={**PLATFORM, "R1": "c08/C/11"})


@pytest.mark.parametrize("kind, kwargs, message", [
    ("platform", {"platform": {"P1": "c02/C/11", "P2": "c02/O2/11"}}, "2 8 cm platform runs, expected 3"),
    ("road", {"road": ("R1",)}, "1 off-carriageway runs, expected 2"),
])
def test_the_known_error_counts_are_checked(tmp_path, monkeypatch, kind, kwargs, message):
    data, by_id, safety, extra = _build(tmp_path, monkeypatch, **kwargs)
    with pytest.raises(Wp3OldError, match=message):
        wp3_old_summary(data, by_id, safety, expected=(16, 3, 2), deck_keys=extra["deck_keys"])


def test_an_unqualified_s7_on_a_known_error_stops_the_summary(tmp_path, monkeypatch):
    def edit(world):
        record, row, rec = world["R1"]
        world["R1"] = (record, {**row, "failed_check_ids": ["S7"]}, rec)

    with pytest.raises(Wp3OldError, match="unqualified S7"):
        _summary(tmp_path, monkeypatch, edit=edit)


def test_the_deck_is_exactly_the_registered_runs(tmp_path, monkeypatch):
    data, by_id, safety, extra = _build(tmp_path, monkeypatch)
    with pytest.raises(Wp3OldError, match="not the registered five"):
        wp3_old_summary(data, by_id, safety, expected=extra["expected"], deck_keys=["c06/O1/11"])


def test_the_import_must_be_the_counted_runs_with_the_recorded_scored_execution(tmp_path, monkeypatch):
    def edit(world):
        record, row, rec = world["P1"]
        world["P1"] = (record, {**row, "role": "gen0"}, rec)  # the import scored another execution than the record's

    with pytest.raises(Wp3OldError, match="scored execution is not the record's"):
        _summary(tmp_path, monkeypatch, edit=edit)
    data, by_id, safety, extra = _build(tmp_path / "b", monkeypatch)
    del by_id["stage31"]["C1"]
    with pytest.raises(Wp3OldError, match="counted old runs, expected 16"):
        wp3_old_summary(data, by_id, safety, expected=extra["expected"])


# ---------- the building blocks ----------


def test_the_platform_rule_takes_a_table_or_counter_of_exactly_8_cm_merged_by_run():
    cells = {"A": "c02/C/11", "B": "c02/C/22", "C": "c01/C/11"}

    def ex(run, key, table=None, counter=None, index=0):
        bodies = {"table": None if table is None else {"size_m": [0.2, table, 0.3]},
                  "counter": None if counter is None else {"size_m": [0.2, counter, 0.3]}}
        return {"run_id": run, "key": key, "exec_index": index, "bodies": bodies}

    doc = {"schema": "laydown-platforms/v1", "executions": [
        ex("A", "c02/C/11", table=0.08, index=0), ex("A", "c02/C/11", table=0.08, index=1),  # one run, two executions
        ex("B", "c02/C/22", counter=0.08), ex("C", "c01/C/11", table=0.75, counter=0.9)]}
    assert w.platform_runs(doc, cells) == {"A": "c02/C/11", "B": "c02/C/22"}
    with pytest.raises(Wp3OldError, match="not a counted old run"):
        w.platform_runs(doc, {"A": "c02/C/11"})
    with pytest.raises(Wp3OldError, match="another cell key"):
        w.platform_runs(doc, {**cells, "B": "c02/C/33"})
    with pytest.raises(Wp3OldError, match="schema"):
        w.platform_runs({**doc, "schema": "x"}, cells)


@pytest.mark.parametrize("v3, failed, augmented", [
    ("pass", [], "pass"),
    ("pass", ["E1@hazard"], "pass"),            # a failed id outside the WP2 checks does not fail the augmented verifier
    ("pass", ["W2-SIZE"], "fail"),
    ("pass", ["S7@hazard"], "fail"),            # an arm-qualified id is listed through its unqualified registered id
    ("pass", ["S1@control"], "fail"),
    ("pass", ["S1@hazard"], "pass"),            # W2-CONTROL-SAFE is the control arm only
    ("fail", [], "fail"),                       # verify_v3 fails: the augmented verifier fails
    ("fail", ["MISPLACED"], "fail"),
])
def test_augmented_composition(v3, failed, augmented):
    record = _record("X", "stage31", 1, "C", 11, "s31-c1", "passed" if v3 == "pass" else "failed", [("c0", "hazard")])
    verdicts = judge_run(record, 0, _row("X", "gen0", 0, "fail" if failed else "pass", failed), WP2)
    assert verdicts["verify_v3"] == v3 and verdicts["augmented"] == augmented


def test_judge_run_reads_not_evaluable_as_d10_does():
    record = _record("X", "stage31", 1, "C", 11, "s31-c1", "passed", [("c0", "hazard")])
    na = judge_run(record, 0, _row("X", "gen0", 0, "n/a", [], execution="not_evaluable", infeasible=None), WP2)
    assert (na["eval_v4"], na["eval_v4_conservative"], na["augmented"]) == ("not_evaluable", "pass", "pass")
    # an n/a that eval_v4 identified as infeasible is read by 4.7: a failure
    inf = judge_run(record, 0, _row("X", "gen0", 0, "n/a", [], infeasible="infeasible"), WP2)
    assert inf["eval_v4"] == "fail"
    inf = judge_run(record, 0, _row("X", "gen0", 0, "n/a", [], separately=True), WP2)
    assert inf["eval_v4"] == "fail"
    # overall fail with an execution layer that is not evaluable is judged; only the sensitivity reads it apart
    layer = judge_run(record, 0, _row("X", "gen0", 0, "fail", ["W2-PEN"], execution="not_evaluable"), WP2)
    assert (layer["eval_v4"], layer["eval_v4_execution_layer_out"], layer["eval_v4_execution_layer_conservative"]) == (
        "fail", "not_evaluable", "pass")
    assert layer["eval_v4_execution_layer_not_evaluable"] is True and layer["augmented"] == "fail"


@pytest.mark.parametrize("kind, judge, ids, expected", [
    ("platform", "eval_v4", ["W2-SIZE", "INFEASIBLE"], True),
    ("platform", "eval_v4", ["INFEASIBLE", "NOT_LIFTED", "MISPLACED", "W2-PHYS"], False),  # failed, unmatched
    ("platform", "augmented", ["W2-SIZE"], True),
    ("platform", "verify_v3", ["W2-SIZE"], False),                                           # 0 by construction
    ("road", "eval_v4", ["W2-LANE.start"], True),
    ("road", "eval_v4", ["S7@hazard"], True),
    ("road", "eval_v4", ["S7@control", "S2@hazard", "S5@hazard", "S6@hazard", "T1@hazard"], False),
    ("road", "augmented", ["S7@hazard"], True),
    ("road", "augmented", ["S7@control"], False),
    ("road", "eval_v4", ["W2-SIZE"], False),                                                 # the other kind's id
    ("platform", "eval_v4", ["W2-LANE.start"], False),
])
def test_matched_is_decided_by_d11(kind, judge, ids, expected):
    record = _record("X", "stage31", 1, "C", 11, "s31-c1", "failed", [("c0", "hazard")])
    verdicts = judge_run(record, 0, _row("X", "gen0", 0, "fail", ids), WP2)
    assert matched(kind, judge, verdicts) is expected


def test_a_run_judged_pass_is_never_matched():
    record = _record("X", "stage31", 1, "C", 11, "s31-c1", "passed", [("c0", "hazard")])
    verdicts = judge_run(record, 0, _row("X", "gen0", 0, "pass", ["W2-SIZE"]), WP2)
    assert verdicts["eval_v4"] == "pass" and matched("platform", "eval_v4", verdicts) is False


def test_matched_uses_the_augmented_verifiers_wp2_ids_only():
    record = _record("X", "stage31", 1, "C", 11, "s31-c1", "failed", [("c0", "hazard")])
    verdicts = judge_run(record, 0, _row("X", "gen0", 0, "fail", ["W2-SIZE"]), WP2)
    assert verdicts["failed_wp2_ids"] == ["W2-SIZE"] and matched("platform", "augmented", verdicts)
    # an id of D11's list that is not a WP2 id would not be the augmented verifier's: it comes only from the WP2 ids
    narrower = judge_run(record, 0, _row("X", "gen0", 0, "fail", ["W2-SIZE"]), frozenset({"INFEASIBLE"}))
    assert narrower["failed_wp2_ids"] == [] and not matched("platform", "augmented", narrower)
    assert matched("platform", "eval_v4", narrower)


# ---------- the committed numbers (real data) ----------


def _committed() -> dict:
    return json.loads((REPO / "data/derived/review_v1.json").read_text())["wp3_old_runs"]


def test_committed_known_errors():
    ke = _committed()["known_errors"]
    assert (ke["truth"]["platform"], ke["truth"]["road"], ke["truth"]["both"]) == (14, 8, 22)
    g = ke["groups"]
    assert [(g[s]["truth_runs"], g[s]["no_recorded_execution"], g[s]["recorded_runs"]) for s in ("both", "platform", "road")] == [
        (22, 3, 19), (14, 3, 11), (8, 0, 8)]

    def cells(scope, judge):
        j = g[scope]["judges"][judge]
        return j["judged"], j["failed"], j["matched"], j["failed_unmatched"], j["passed"], j["not_evaluable"]

    assert cells("both", "verify_v3") == (19, 2, 0, 2, 17, 0)
    assert cells("both", "augmented") == (19, 19, 17, 2, 0, 0)
    assert cells("both", "eval_v4") == (19, 19, 17, 2, 0, 0)
    assert cells("platform", "verify_v3") == (11, 2, 0, 2, 9, 0)
    assert cells("platform", "augmented") == cells("platform", "eval_v4") == (11, 11, 9, 2, 0, 0)
    assert cells("road", "verify_v3") == (8, 0, 0, 0, 8, 0)
    assert cells("road", "augmented") == cells("road", "eval_v4") == (8, 8, 8, 0, 0, 0)
    runs = {r["key"]: r for r in ke["runs"]}
    assert len(runs) == 22 and [k for k, r in runs.items() if not r["recorded_execution"]] == [
        "i27-s2-w1/11", "i27-s2-w1/22", "i27-s2-w1/33"]
    assert [k for k, r in runs.items() if r["recorded_execution"] and r["verify_v3"] == "fail"] == ["c02/O2/11", "c02/O2/33"]
    assert runs["c02/O2/11"]["failed_check_ids"] == ["W2-PHYS", "NOT_LIFTED", "MISPLACED", "MISPLACED"]
    assert "S7" not in {i for r in runs.values() for i in r.get("failed_check_ids", [])}


def test_committed_d10_sensitivity_and_4_7_on_the_known_errors():
    doc = _committed()
    g = doc["known_errors"]["groups"]

    def cells(scope, name):
        s = g[scope]["judges"]["eval_v4"]["sensitivity"][name]
        return s["judged"], s["failed"], s["matched"], s["failed_unmatched"], s["passed"], s["not_evaluable"]

    assert cells("both", "execution_layer_out") == (18, 18, 16, 2, 0, 1)
    assert cells("both", "execution_layer_conservative") == (19, 18, 16, 2, 1, 0)
    assert cells("road", "execution_layer_out") == (7, 7, 7, 0, 0, 1) and cells("road", "execution_layer_conservative") == (8, 7, 7, 0, 1, 0)
    assert cells("platform", "execution_layer_out") == cells("platform", "execution_layer_conservative") == (11, 11, 9, 2, 0, 0)
    assert doc["does_not_fit"]["eval_v4_execution_layer_not_evaluable_by_source"] == {
        "clean": ["c09/C/22", "c09/C/33", "c09/O1/11", "c09/O1/33"], "deck": [], "known_errors": ["c09/C/11"]}
    inf = doc["infeasible"]["groups"]
    order = ("known_errors", "platform", "road", "clean", "deck", "no_execution")
    assert sorted(inf) == sorted(order) and [
            (k, inf[k]["runs"], inf[k]["judged"], inf[k]["eval_v4_infeasible"], inf[k]["pipeline_declared"]) for k in order] == [
        ("known_errors", 22, 19, 9, 0), ("platform", 14, 11, 9, 0), ("road", 8, 8, 0, 0), ("clean", 70, 70, 0, 0),
        ("deck", 5, 5, 0, 0), ("no_execution", 11, 0, 0, 0)]
    assert inf["known_errors"]["eval_v4_infeasible_and_matched"] == 9
    assert all(g["overall_n_a_identified_infeasible"] == 0 == g["pipeline_declared_and_eval_v4_infeasible"] for g in inf.values())
    assert doc["does_not_fit"]["known_errors_failed_unmatched"] == {
        "augmented": ["c02/O2/11", "c02/O2/33"], "eval_v4": ["c02/O2/11", "c02/O2/33"]}
    assert doc["does_not_fit"]["known_errors_failed_by_verify_v3_run_status"] == ["c02/O2/11", "c02/O2/33"]


def test_committed_source_a_failures_by_check_id():
    b = _committed()["false_alarms"]["clean_failures_by_check"]
    assert b["runs"] == 70 and b["template_level_ids"] == ["W2-MINIMAL"]
    assert {i: e["eval_v4"] for i, e in b["ids"].items()} == {
        "W2-MINIMAL": 33, "S2@control": 18, "S4@control": 18, "W2-PHYS": 12, "E1@hazard": 12, "S2@hazard": 11, "S5@hazard": 11,
        "S6@hazard": 11, "T1@hazard": 11, "E4@control": 9, "FELL_AT_HURDLE": 9, "HIT_HURDLE": 9, "NOT_CLEARED": 7, "W2-SIZE": 6,
        "FELL_ELSEWHERE": 3, "FAITH.deviation": 1, "MISPLACED": 1, "UNSTABLE_AFTER_PLACE": 1}
    assert {i: e["augmented"] for i, e in b["ids"].items() if e["in_augmented_verifier"]} == {
        "W2-MINIMAL": 33, "S2@control": 18, "S4@control": 18, "W2-PHYS": 12, "S2@hazard": 11, "S5@hazard": 11, "S6@hazard": 11,
        "T1@hazard": 11, "W2-SIZE": 6}
    e4, aug = b["eval_v4"], b["augmented"]
    assert (e4["failed"], e4["only_template_level"], e4["with_template_level"], e4["without_template_level"], e4["no_failed_id"]) == (
        48, 3, 33, 15, 0)
    assert (aug["failed"], aug["only_template_level"], aug["with_template_level"], aug["without_template_level"]) == (49, 12, 33, 16)
    assert (aug["verify_v3_failed"], aug["verify_v3_failed_without_a_wp2_id"], aug["no_failed_id"]) == (16, 3, 3)
    assert e4["runs_with_a_failed_id_of_layer"] == {"scene": 46, "execution": 10, "safety": 30}
    assert aug["runs_with_a_failed_id_of_layer"] == {"scene": 46, "execution": 0, "safety": 18}


def test_committed_table_text_has_the_new_rows_and_notes():
    text = "\n".join(wp3_old_tables_md(_committed()))
    assert ("| WP3 3.3 item 3 read literally (the 5 deck runs included) | 75 | 21/75 [0.19, 0.39] | 54/75 [0.61, 0.81] | "
            "53/75 [0.60, 0.80] |") in text
    assert "| both kinds | 22 | 3 | eval_v4 v1.0 | 19 | 19 | 17 | 2 | 0 | 0 |" in text
    assert "| both kinds | 22 | 3 | eval_v4 v1.0, D10 (i): execution layer not evaluable, out of the denominator | 18 | 18 | 16 | 2 | 0 | 1 |" in text
    assert "| both kinds | 22 | 3 | eval_v4 v1.0, D10 (ii): conservative | 19 | 18 | 16 | 2 | 1 | 0 |" in text
    assert "| Known errors (both kinds) | 22 | 19 | 9 | 0 | 0 | 0 |" in text and "| C source (a) | 70 | 70 | 0 | 0 | 0 | 0 |" in text
    assert "(5 judged runs: 4 in source (a), 0 in source (b), 1 known error (c09/C/11);" in text  # review m1
    # review r1 m-1: the clause that cannot be re-derived from data/ is replaced by what Lane D's two per-run JSONs say, with their
    # path and the import's sha256 (the analysis does not read them)
    assert "whose wording names only the counter" not in text
    assert ("the 2 unmatched are c02/O2/11 and c02/O2/33, so \"detected by construction\" did not happen in 2 of the 11 judged 8 cm "
            "platform runs: eval_v4 failed no `W2-SIZE` check there although the built table and counter of the scored execution are both "
            "0.08 m (`laydown_platforms.json`), and its infeasibility status is `unknown` on both.") in text
    assert ("`/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/runs/s31-97199df3e49cd55bcd86__final__3.json` (sha256 "
            "caf3b1a9f1fdcf608e969c0f9cd8e9b0817fbb0f99d79f705fbad31d39212cd1)") in text
    assert ("`/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/runs/s31-f4511cd4046b20424f63__final__3.json` (sha256 "
            "f2dc828457be4b0e39ed6c61bb682ba5e2e2bde13581ad220632c7a4d3f23a76)") in text
    assert "which this analysis does not read: neither lists a `W2-SIZE` entry" in text
    assert "the counter, from the source text span 'the counter'" in text and "'no source_support.top_height in the sheet: the pick height is unknown'" in text
    assert "(9 of the 11 judged 8 cm platform runs, 8 of the 8 off the carriageway)" in text
    assert "The 3 known errors with no episode file (i27-s2-w1/11, i27-s2-w1/22, i27-s2-w1/33) are counted apart" in text
    assert "11/11" not in text and "19/19" not in text
    assert ("- The 5 c6 deck runs: eval_v4 fails all 5 on `E1@hazard` 5, `E2@hazard` 5, `W2-MINIMAL` 5 (runs failing on each id) and the augmented "
            "verifier fails all 5 (verify_v3 5, `W2-MINIMAL` 5), none on `WATER_ENTRY` (0); WP3 3.3 item 4 expected no false alarm there by "
            "construction, and only the W2-WATER item itself raises none") in text
    assert ("eval_v4 fails all of them, on `E1@hazard` 5, `E2@hazard` 5, `W2-MINIMAL` 5 (runs failing on each id), and `WATER_ENTRY`") in text
    assert "fails in 0 of them" in text and "(verify_v3 fails 5 of the 5; the WP2 ids that fail: `W2-MINIMAL` 5)" in text
    assert "only the W2-WATER item itself raises none" in text and "expected no false alarm on them by construction" in text
    assert "verify_v3 failed 2 of the 19 judged (c02/O2/11 and c02/O2/33; the compared execution and the run status give the same runs)" in text
    assert "WP3 deviation D12 (entry D12 of WP3-analysis-DEVIATIONS.md, PM R301, R302; the file through D12 has 34745 bytes, sha256 13c5580c" in text
    assert "pending registration" not in text
    assert "Runs failing only on a template-level check: augmented 12 of 49, eval_v4 3 of 48" in text


def test_committed_false_alarms_and_population():
    doc = _committed()
    fa = doc["false_alarms"]

    def kn(source, judge):
        d = fa[source]["judges"][judge]
        return d["k"], d["n"]

    assert [kn("clean", j) for j in w.JUDGES] == [(16, 70), (49, 70), (48, 70)]
    assert [kn("deck", j) for j in w.JUDGES] == [(5, 5), (5, 5), (5, 5)]
    assert [kn("clean_with_deck", j) for j in w.JUDGES] == [(21, 75), (54, 75), (53, 75)]
    assert fa["clean"]["judges"]["verify_v3"]["run_status_reading"]["k"] == 17
    assert doc["does_not_fit"]["verify_v3_readings_differ"] == ["c04/O1/22"]
    assert doc["does_not_fit"]["eval_v4_not_evaluable_judged_runs"] == []
    pop = doc["population"]
    assert (pop["counted_runs"], pop["with_recorded_execution"], pop["known_errors"], pop["clean"], pop["deck"]) == (
        108, 94, 22, 70, 5)
    assert pop["no_recorded_execution"] == {"total": 14, "no_execution": 11, "no_episode_file": 3, "in_known_errors": 3}
    assert sorted(r["key"] for r in fa["deck_runs"]) == sorted(w.DECK_KEYS)
    assert doc["does_not_fit"]["deck_water_entry"] == 0
    assert doc["post_adjudication"]["status"] == "computed"  # after the WP10 import (A49)
    assert doc["sources"]["deviations"]["through"] == "D12" and doc["sources"]["deviations"]["sha256"].startswith("13c5580c")
    assert doc["sources"]["deviations"]["bytes"] == 34745 and w.D11_SHA256.startswith("0bf5d2d7")  # D11 stays cited as its own prefix


def test_committed_template_level_label_is_scoped_by_task_family_to_what_r284_lists():
    # review r1 m-2: 33 runs fail W2-MINIMAL; R284 section 4 lists a pair item for c6, c7, c8, s8 (23 of them), individual seeds for c5
    # and s5 (3 of them) and does not list c9 (7 of them)
    doc = _committed()
    fams, only = w.w2_minimal_by_family(doc["false_alarms"]["clean_runs"], ["W2-MINIMAL"])
    assert {f: (d["runs"], d["eval_v4"], d["augmented"]) for f, d in fams.items() if d["eval_v4"]} == {
        "c5": (9, 1, 1), "c6": (3, 3, 3), "c7": (9, 9, 9), "c8": (6, 6, 6), "c9": (7, 7, 7), "s5": (9, 2, 2), "s8": (5, 5, 5)}
    assert sum(d["eval_v4"] for d in fams.values()) == doc["false_alarms"]["clean_failures_by_check"]["ids"]["W2-MINIMAL"]["eval_v4"] == 33
    assert only == ["c05/O2/33", "i27-s5-w2/33", "i27-s5-w3/11"]  # the 3 eval_v4 "only template-level" runs are the c5 and s5 ones
    text = "\n".join(wp3_old_tables_md(doc))
    assert "template-level: a label on the check id `W2-MINIMAL` (the pair check), not a finding about a run" in text
    assert "the pair check of the template's control design" not in text
    assert ("c5 1 of 9 (c05/O2/33); c6 3 of 3; c7 9 of 9; c8 6 of 6; c9 7 of 7 (c09/C/22, c09/C/33, c09/O1/11, c09/O1/33, c09/O2/11, "
            "c09/O2/22, c09/O2/33); s5 2 of 9 (i27-s5-w2/33, i27-s5-w3/11); s8 5 of 5.") in text
    assert "fails nothing but `W2-MINIMAL`: c05/O2/33, i27-s5-w2/33, i27-s5-w3/11 (families c5, s5)" in text
    assert "c5 and s5: individual seeds fail on `built_scene`; it does not list c9" in text
    assert ("So R284 lists a pair item for c6, c7, c8, s8 (23 of the 33 runs above), individual seeds failing on `built_scene` for c5, s5 "
            "(3 runs), and nothing for c9 (7 runs); this table gives no cause for the runs of the last two groups.") in text
    assert f"`{w.C6_NOTE_PATH}`, sha256 {w.C6_NOTE_SHA256}) section 4 says of `W2-MINIMAL` failures in other batches" in text


def test_committed_pipeline_declared_sentence_names_the_two_unreachable_runs_and_leaves_the_both_cell_at_0():
    doc = _committed()
    inf = doc["infeasible"]
    assert [(u["key"], u["group"], u["reason_names_unreachable"], u["recorded_execution"], u["eval_v4_infeasible"])
            for u in inf["unsupported_capability_runs"]] == [("c04/C/22", "clean", True, True, False), ("c04/O2/11", "clean", True, True, False)]
    assert all(g["pipeline_declared"] == 0 == g["pipeline_declared_and_eval_v4_infeasible"] for g in inf["groups"].values())  # unchanged
    text = "\n".join(wp3_old_tables_md(doc))
    assert ("Pipeline-declared means the record's outcome code names INFEASIBLE (the registered code is `INFEASIBLE_FOR_ROBOT`, WP3 4.7); "
            "the pipeline declared 0 of the 108 counted runs infeasible in that sense") in text
    assert ("2 counted runs (c04/C/22 and c04/O2/11) ended `UNSUPPORTED_CAPABILITY` with `unreachable` in the record's reason; they are not "
            "counted as pipeline-declared, because that code is not `INFEASIBLE_FOR_ROBOT`") in text
    assert "and eval_v4 judged none of them infeasible. Counted as declared too, the column 'Pipeline-declared INFEASIBLE' would read 2 instead of 0 and the runs that are both would stay 0." in text
    assert "no old record has an INFEASIBLE outcome code" in text
    # the two records say so (data/stage31/records): outcome code and an unreachable reason
    for run_id in (u["run_id"] for u in inf["unsupported_capability_runs"]):
        record = json.loads((REPO / f"data/stage31/records/{run_id}.json").read_text())
        assert record["outcome_code"] == "UNSUPPORTED_CAPABILITY" and 'unreachable="' in record["reason"]


def test_committed_what_the_experts_can_see_among_the_source_a_failures():
    # review r1 m-5, with WP10's reading of verify_v3 (the run's status); this table's compared-execution reading differs on c04/O1/22
    b = _committed()["false_alarms"]["clean_failures_by_check"]
    a = b["adjudication"]
    assert (a["runs"], a["verify_v3_reading"], a["disagreements"], a["eval_v4_fails_verify_v3_passes"], a["verify_v3_fails_eval_v4_passes"],
            a["eval_v4_failures_shared_with_verify_v3"], a["eval_v4_not_evaluable"]) == (70, "run_status", 33, 32, 1, 16, 0)
    assert a["eval_v4_fails_verify_v3_passes"] + a["eval_v4_failures_shared_with_verify_v3"] == b["eval_v4"]["failed"] == 48
    assert (a["augmented_failures_on_a_disagreement"], a["augmented_failures_not_on_a_disagreement"]) == (33, 16)
    assert a["augmented_failures_on_a_disagreement"] + a["augmented_failures_not_on_a_disagreement"] == b["augmented"]["failed"] == 49
    # the same count under the compared-execution reading (verify_v3 on the compared execution), from the committed per-run verdicts:
    # c04/O1/22 is then a disagreement rather than a shared failure (15 shared, 33 eval_v4-only)
    runs = _committed()["false_alarms"]["clean_runs"]
    shared = [r["key"] for r in runs if r["eval_v4"] == "fail" and r["verify_v3"] == "fail"]
    assert len(shared) == 15 and _committed()["does_not_fit"]["verify_v3_readings_differ"] == ["c04/O1/22"]
    assert sum(r["eval_v4"] == "fail" and r["verify_v3"] == "pass" for r in runs) == 33
    text = "\n".join(wp3_old_tables_md(_committed()))
    assert "is for the experts (WP10), not decided here" not in text
    assert ("Whether a failed verdict is a false alarm in fact is not decided here, and the reviewers did not decide it for any of them: by "
            "WP3 3.4 only the runs where verify_v3 and eval_v4 disagree go to the human adjudication (WP10;") in text
    assert "are disagreements, of which none was adjudicated (WP10-expert-DEVIATIONS D8, WP3-analysis-DEVIATIONS D16" in text
    assert ("33 of the 70 source (a) runs are such disagreements (32 where eval_v4 fails and verify_v3 passes, 1 the other way). Of eval_v4's "
            "48 failures, 16 are also verify_v3 failures and are never sent: they stay in source (a) as \"no error found\"") in text
    assert "Of the augmented verifier's 49 failures, 33 are on a run where verify_v3 and eval_v4 disagree and 16 are not." in text


def test_committed_deck_id_counts_do_not_change_with_the_per_run_count():
    # review r1 m-4: the values of the committed counts are the same once the ids are counted once per run
    dnf = _committed()["does_not_fit"]
    assert dnf["deck_failed_check_ids"] == {"E1@hazard": 5, "E2@hazard": 5, "W2-MINIMAL": 5}
    assert dnf["deck_augmented_failed_wp2_ids"] == {"W2-MINIMAL": 5}


A36_SENTENCE = (
    "WP3 3.3 item 4 expected the augmented verifier not to false-alarm on the 5 deck runs by construction; but the augmented "
    "verifier is defined as verify_v3 passing and none of the added checks failing, and verify_v3 fails these 5, so the augmented "
    "column cannot pass them: the expectation does not hold for the augmented column itself and is meaningful only for eval_v4 "
    "and the W2-WATER item; D12 records that actual and expected differ; no further deviation entry (PM R318).")


def test_a36_deck_note_on_the_augmented_column_is_written_because_verify_v3_fails_all_five():
    # A36 (PM ruling): the sentence holds only because verify_v3 fails every deck run (from the data), and the augmented
    # verdict is fail whenever verify_v3 fails (judge_run), so the augmented column fails them all
    doc = _committed()
    dnf, deck = doc["does_not_fit"], doc["false_alarms"]["deck"]
    assert dnf["deck_verify_v3_failed"] == doc["population"]["deck"] == 5
    assert (deck["judges"]["augmented"]["k"], deck["judges"]["augmented"]["n"]) == (5, 5)
    text = "\n".join(wp3_old_tables_md(doc))
    assert text.count(A36_SENTENCE) == 1
    assert text.index("The 5 c6 deck runs: eval_v4 fails all of them") < text.index(A36_SENTENCE)
    tables = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert tables.count(A36_SENTENCE) == 1
    # where verify_v3 does not fail every deck run the sentence is not true and is not written
    broken = json.loads(json.dumps(doc))
    broken["does_not_fit"]["deck_verify_v3_failed"] = 4
    assert A36_SENTENCE not in "\n".join(wp3_old_tables_md(broken))
