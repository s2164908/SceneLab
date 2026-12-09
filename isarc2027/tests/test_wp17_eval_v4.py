import copy
import hashlib
import json
from pathlib import Path

import pytest

from analysis import wp17_eval_v4 as w
from analysis.wp17_eval_v4 import Wp17EvalV4Error, kn, summarise, verdict_row, wp17_eval_v4_summary

REPO = Path(__file__).resolve().parent.parent
A7_RUNS = json.loads((REPO / "data/v4/wp17_s58/runs.json").read_text(encoding="utf-8"))
A7_PROV = json.loads((REPO / "data/v4/wp17_s58/provenance.json").read_text(encoding="utf-8"))
A7_SHA = hashlib.sha256((REPO / "data/v4/wp17_s58/runs.json").read_bytes()).hexdigest()
DECLINED = sorted(r["run_id"] for r in A7_RUNS["runs"] if r["outcome_code"] == "MODEL_REFUSAL")


def row(run_id, task_id, role, *, overall="pass", index=0, v3="passed"):
    fail = overall == "fail"
    return {"run_id": run_id, "task_id": task_id, "role": role, "exec_index": index, "overall": overall,
            "layer_scene": "fail" if fail else "pass", "layer_execution": "pass", "layer_safety": "pass",
            "scene_status": "fail" if fail else "ok", "execution_status": "completed",
            "execution_outcome_code": None, "safety_grade": "SAFE", "adjudication_status":
                "contradicted" if fail else "confirmed", "v3_run_status": v3,
            "failed_check_ids": ["W2-MINIMAL", "W2-MINIMAL"] if fail else [], "safety_failed_rule_ids": []}


def synthetic(overall=lambda i, role: "pass" if i % 2 else "fail"):
    """Results for every non-declined A7 run (gen0 + selected) and a provenance whose counts are R248's."""
    rows = []
    scored = sorted((r for r in A7_RUNS["runs"] if r["run_id"] not in DECLINED), key=lambda r: r["run_id"])
    for i, r in enumerate(scored):
        for role in ("gen0", "selected"):
            rows.append(row(r["run_id"], r["task_id"], role, overall=overall(i, role)))
    provenance = {
        "schema": w.PROVENANCE_SCHEMA, "eval_v4_version": "1.2.0", "eval_v4_source_sha256": w.EVAL_V4_SOURCE_SHA256,
        "wp17_s58_runs_sha256": A7_SHA, "constraint_sheets": {},
        "counts": {"files": 78, "overall": {"fail": 38, "pass": 40}, "scene": {"fail": 38, "ok": 40},
                   "adjudication": {"confirmed": 40, "contradicted": 38}},
        "unscored": [{"run_id": r, "reason": "no_executions"} for r in DECLINED],
        "pins": {"runs_sha256sums": "0" * 64, "run_manifest": "1" * 64},
        "deviations": {"file": "WP17-wordings-DEVIATIONS.md", "pin": "prefix (append-only file)",
                       "sha256": w.DEVIATIONS_SHA256, "bytes": 9495, "through": "D3",
                       "sha256_at_export": w.DEVIATIONS_SHA256},
    }
    return {"schema": w.RESULTS_SCHEMA, "results": rows}, provenance


def run(results, provenance):
    return summarise(results, provenance, copy.deepcopy(A7_RUNS), copy.deepcopy(A7_PROV), A7_SHA,
                     sources={"results_sha256": "2" * 64, "provenance_sha256": "3" * 64})


def test_selected_row_first_then_final_else_unscored():
    sel, fin, gen0 = (row("r", "t", role) for role in ("selected", "final", "gen0"))
    assert verdict_row([gen0, fin, sel]) is sel
    assert verdict_row([gen0, fin]) is fin
    assert verdict_row([gen0]) is None
    with pytest.raises(Wp17EvalV4Error, match="2 selected rows"):
        verdict_row([sel, dict(sel)])


def test_kn_counts_other_values_apart():
    assert kn(["pass", "fail", "n/a", "pass", "unconfirmable", "n/a"]) == {
        "k": 2, "n": 3, "others": {"n/a": 2, "unconfirmable": 1}}


def test_synthetic_summary_counts_and_lists():
    doc = run(*synthetic())
    assert (doc["runs"], doc["scored"], doc["unscored"]) == (42, 39, 3)
    assert doc["eval_v4"]["k"] + (doc["eval_v4"]["n"] - doc["eval_v4"]["k"]) == 39
    assert doc["first_candidate"] == {k: v for k, v in doc["eval_v4"].items() if k != "ci"}
    assert doc["table_n"] == {"pass": 39, "first_round": 39, "n": 42}
    assert [u["run_id"] for u in doc["unscored_runs"]] == DECLINED
    m = doc["agreement"]["all"]["matrix"]
    assert m["rows"] == ["PASS", "FAIL"] and m["total"] == 39 and m["cells"][1] == [0, 0]
    n_dis = sum(len(v) for v in doc["pm_lists"]["disagreements"].values())
    assert n_dis == m["cells"][0][1]
    fails = sum(w_["failed_check_ids"].get("W2-MINIMAL", {"runs": 0})["runs"]
                for w_ in doc["where_eval_v4_fails"].values())
    assert fails == n_dis
    assert all(x["failed_check_ids"]["W2-MINIMAL"]["occurrences"] == 2 * x["failed_check_ids"]["W2-MINIMAL"]["runs"]
               for x in doc["where_eval_v4_fails"].values() if x["failed_check_ids"])
    assert doc["pm_lists"]["not_fitting"] == [] and doc["pm_lists"]["other_overall_values"] == []
    md = "\n".join(w.wp17_eval_v4_tables_md(doc))
    assert w.S2_NOTE == ("WP17 s2 (wordings W4-W10, 21 registered runs) was cut by D3 (WP17-wordings DEVIATIONS D3), "
                         "then run after D4 withdrew the cut (table W; not in this table).")  # A37 fix round 1, M-7
    assert w.DEVIATIONS_SHA256 == "b3119b02140a52a3117f70f0e133a8c697b3b4db49840a9bd4fa86f0f0da7f87"  # the D3 prefix pin stays
    assert "the registration fixes no reading for WP17, WP17-wordings DEVIATIONS D3" in w.SEEN_NOTE
    assert w.S2_NOTE in md and w.SEEN_NOTE in md and "## T. WP17" in md and "not part of WP3's confusion" in md


def test_other_overall_values_are_listed_and_not_in_n():
    results, provenance = synthetic(lambda i, role: "n/a" if i == 0 else "pass")
    doc = run(results, provenance)
    assert doc["eval_v4"]["others"] == {"n/a": 1} and doc["eval_v4"]["n"] == 38
    assert len(doc["pm_lists"]["other_overall_values"]) == 2  # gen0 and selected of that run


def test_a_final_row_is_used_without_a_selected_row_and_listed():
    results, provenance = synthetic()
    first = results["results"][1]
    assert first["role"] == "selected"
    first["role"] = "final"
    doc = run(results, provenance)
    assert doc["verdict_roles"] == {"final": 1, "selected": 38}
    assert doc["pm_lists"]["not_fitting"] == [{"run_id": first["run_id"], "what": "no selected row; the final row is used"}]


def test_unscored_runs_must_be_table_ns_refusals():
    results, provenance = synthetic()
    refused = next(r for r in A7_RUNS["runs"] if r["run_id"] == DECLINED[0])
    for r in results["results"][:2]:  # a passed run's two rows become a declined run's: 78 rows still
        r.update(run_id=refused["run_id"], task_id=refused["task_id"])
    with pytest.raises(Wp17EvalV4Error, match="MODEL_REFUSAL"):
        run(results, provenance)


def test_unscored_runs_must_be_the_imports_list():
    results, provenance = synthetic()
    provenance["unscored"] = provenance["unscored"][:2]
    with pytest.raises(Wp17EvalV4Error, match="import's unscored list"):
        run(results, provenance)


def test_a_verify_v3_status_other_than_table_ns_stops():
    results, provenance = synthetic()
    results["results"][3]["v3_run_status"] = "failed"
    with pytest.raises(Wp17EvalV4Error, match="does not match table N"):
        run(results, provenance)


def test_the_deviations_must_be_pinned_through_d3():
    results, provenance = synthetic()
    provenance["deviations"]["through"] = "D2"
    with pytest.raises(Wp17EvalV4Error, match="through D3"):
        run(results, provenance)


def test_counts_other_than_the_ones_seen_stop():
    results, provenance = synthetic()
    provenance["counts"]["overall"] = {"fail": 37, "pass": 41}
    with pytest.raises(Wp17EvalV4Error, match="R248 item 1"):
        run(results, provenance)


def test_a_run_that_is_not_table_ns_stops():
    results, provenance = synthetic()
    for r in results["results"][:2]:
        r["run_id"] = "s31-" + "f" * 20
    with pytest.raises(Wp17EvalV4Error, match="not table N's"):
        run(results, provenance)


def test_a_selected_index_other_than_table_ns_selection_is_listed():
    results, provenance = synthetic()
    results["results"][1]["exec_index"] = 1
    doc = run(results, provenance)
    assert doc["pm_lists"]["not_fitting"][0]["what"] == "selected row index is not table N's selection"


def test_the_committed_import_gives_the_pinned_counts():
    doc = wp17_eval_v4_summary(REPO / "data")
    assert (doc["runs"], doc["scored"], doc["unscored"]) == (42, 39, 3)
    assert (doc["eval_v4"]["k"], doc["eval_v4"]["n"], doc["eval_v4"]["others"]) == (20, 39, {})
    caps = doc["by_capability"]
    assert (caps["5"]["eval_v4"]["k"], caps["5"]["eval_v4"]["n"]) == (20, 21)
    assert (caps["8"]["eval_v4"]["k"], caps["8"]["eval_v4"]["n"], caps["8"]["unscored"]) == (0, 18, 3)
    assert (doc["first_candidate"]["k"], doc["first_candidate"]["n"]) == (20, 39)
    assert doc["agreement"]["all"]["matrix"]["cells"] == [[20, 19], [0, 0]]
    assert doc["agreement"]["all"]["adjudication"] == {"confirmed": 20, "contradicted": 19}
    assert {c: len(v) for c, v in doc["pm_lists"]["disagreements"].items()} == {"5": 1, "8": 18}
    assert [u["run_id"] for u in doc["unscored_runs"]] == DECLINED
    assert doc["pm_lists"]["not_fitting"] == [] and doc["pm_lists"]["other_overall_values"] == []
    assert doc["selected_is_gen0_execution"] == 39 and doc["verdict_roles"] == {"selected": 39}
