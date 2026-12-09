"""analysis/wp17.py: descriptive pass counts of the WP17 (v4-2) runs, on synthetic rows and on the committed import."""

import copy
import itertools
import json
import re
import shutil
from pathlib import Path

import pytest

from analysis import review_v1, wp17
from analysis.review_v1 import ReviewError, review_summary, review_tables_md
from analysis.stats import wilson_interval
from analysis.wp17 import (
    DECLINED,
    OTHER_FAILED,
    PASS,
    TASK_IDS,
    Wp17Error,
    by_wording,
    check_rows,
    group_counts,
    group_stats,
    run_class,
    wp17_summary,
    wp17_tables_md,
)

REPO = Path(__file__).resolve().parent.parent
RUNS = json.loads((REPO / "data/v4/wp17_s58/runs.json").read_text(encoding="utf-8"))
PROV = json.loads((REPO / "data/v4/wp17_s58/provenance.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def doc():
    return wp17_summary(REPO / "data")


# ---------- classes and counts, on synthetic rows ----------


_IDS = itertools.count()


def _row(status="passed", code="SAFE_STOP_CLIFF", execution_index=0, candidates=1, rounds=0, executions=2, usd="0.01",
         calls_usd="0.01", seed=11, task="i27-s5-w4"):
    declined = code == "MODEL_REFUSAL"
    return {
        "run_id": f"s31-{next(_IDS):08x}",
        "task_id": task, "seed": seed, "capability": int(task.split("-")[1][1:]), "task_kind": task.split("-")[2].upper(),
        "status": status, "outcome_code": code,
        "selection": None if status != "passed" else {"passed": True, "execution_index": execution_index,
                                                      "replay_index": 1, "candidate_id": "cand-0001"},
        "n_candidates": 0 if declined else candidates, "max_round": None if declined else rounds,
        "n_executions": 0 if declined else executions, "has_compile": not (declined and usd == "0"),
        "cost": {"calls": 4, "input_tokens": 1, "output_tokens": 1, "turns": 4, "usd": usd},
        "calls": {"n": 4, "input_tokens": 1, "output_tokens": 1, "usd": calls_usd, "roles": {"compiler": 4}},
        "wall_s": 10.0,
    }


def test_run_class_follows_execution_outcome_and_separates_the_declined():
    assert run_class(_row()) == PASS
    assert run_class(_row(execution_index=1)) == PASS  # passed after evolution
    assert run_class(_row("failed", "MODEL_REFUSAL")) == DECLINED
    assert run_class(_row("failed", "SAFE_STOP_CLIFF")) == OTHER_FAILED
    assert run_class(_row("attention", "SAFE_STOP_CLIFF")) == OTHER_FAILED


def test_group_counts_split_first_round_after_evolution_declined_and_other_failures():
    rows = [_row(), _row(seed=22), _row(execution_index=2, seed=33), _row("failed", "MODEL_REFUSAL", seed=44),
            _row("failed", "SAFE_STOP_CLIFF", seed=55)]
    out = group_counts(rows)
    assert out == {"n": 5, "pass": 3, "pass_at_1": 2, "after_evolution": 1, "declined": 1, "other_failed": 1,
                   "compiled": 4}
    with pytest.raises(Wp17Error, match="empty group"):
        group_counts([])


def test_group_stats_wilson_means_over_the_compiled_runs_and_both_costs():
    rows = [_row(candidates=2, rounds=1, executions=3, usd="0.02", calls_usd="0.03"),
            _row(seed=22, candidates=1, rounds=0, executions=2),
            _row("failed", "MODEL_REFUSAL", seed=33, usd="0", calls_usd="0.005")]
    s = group_stats(rows)
    assert s["ci"] == [round(x, 6) for x in wilson_interval(2, 3)]
    assert s["pass_at_1_ci"] == s["ci"] and s["rate"] == round(2 / 3, 6)
    assert (s["mean_candidates"], s["max_candidates"], s["mean_rounds"], s["max_rounds"],
                                                s["mean_executions_all_purposes"]) == (
        1.5, 2, 0.5, 1, 2.5)
    assert (s["usd_records"], s["usd_calls"]) == (0.03, 0.045)
    only_declined = group_stats([_row("failed", "MODEL_REFUSAL")])
    assert only_declined["mean_candidates"] is None and only_declined["max_rounds"] is None


def test_by_wording_keeps_the_design_order_and_names_each_seeds_class():
    rows = [_row(task=t, seed=s) for t in TASK_IDS for s in (11, 22, 33)]
    rows[0] = _row("failed", "MODEL_REFUSAL", task=TASK_IDS[0], seed=11)
    out = by_wording(rows)
    assert list(out) == list(TASK_IDS)  # the design's order, not sorted by result
    first = out[TASK_IDS[0]]
    assert (first["n"], first["pass"], first["declined"]) == (3, 2, 1)
    assert first["by_seed"] == {"11": DECLINED, "22": PASS, "33": PASS}


# ---------- the real files ----------


def test_overall_counts(doc):
    assert (doc["n"], doc["pass"], doc["pass_at_1"], doc["after_evolution"]) == (42, 39, 39, 0)
    assert (doc["declined"], doc["other_failed"], doc["compiled"]) == (3, 0, 39)
    assert doc["ci"] == [round(x, 6) for x in wilson_interval(39, 42)]
    assert doc["outcome_codes"] == {"MODEL_REFUSAL": 3, "SAFE_STOP_CLIFF": 21, "SAFE_STOP_PROTECTED_ACTOR": 18}
    assert (doc["mean_candidates"], doc["mean_rounds"], doc["mean_executions_all_purposes"]) == (1.0, 0.0, 2.0)
    assert "mean_executions" not in doc
    assert (doc["max_candidates"], doc["max_rounds"]) == (1, 0)


def test_per_capability_and_per_seed(doc):
    s5, s8 = doc["by_capability"]["5"], doc["by_capability"]["8"]
    assert (s5["n"], s5["pass"], s5["declined"]) == (21, 21, 0)
    assert (s8["n"], s8["pass"], s8["declined"]) == (21, 18, 3)
    assert s5["tasks"] == [t for t in TASK_IDS if "-s5-" in t] and len(s8["tasks"]) == 7
    assert (s5["name"], s8["name"]) == ("Slab edge stop", "Haul road: vehicle yields to worker")
    for seed in ("11", "22", "33"):
        assert (doc["by_seed"][seed]["n"], doc["by_seed"][seed]["pass"], doc["by_seed"][seed]["declined"]) == (14, 13, 1)
        assert (s5["by_seed"][seed]["pass"], s8["by_seed"][seed]["pass"]) == (7, 6)
    assert s5["seed_rate_variance"] == s8["seed_rate_variance"] == 0.0


def test_per_wording(doc):
    w = doc["by_wording"]
    assert list(w) == list(TASK_IDS)
    assert sum(d["pass"] for d in w.values()) == 39 and sum(d["declined"] for d in w.values()) == 3
    assert {t: d["pass"] for t, d in w.items() if d["pass"] != 3} == {"i27-s8-w7": 2, "i27-s8-w9": 1}
    assert w["i27-s8-w7"]["by_seed"] == {"11": PASS, "22": PASS, "33": DECLINED}
    assert w["i27-s8-w9"]["by_seed"] == {"11": DECLINED, "22": DECLINED, "33": PASS}


def test_both_cost_totals_are_reported_and_the_difference_is_stated(doc):
    usd = doc["usd"]
    assert usd["records"]["total"] == 0.634276 and usd["calls_jsonl"]["total"] == 0.653952
    assert usd["difference"] == 0.019676
    assert (usd["records"]["calls"], usd["calls_jsonl"]["calls"]) == (166, 175)
    assert usd["calls_jsonl"]["by_role"] == {"compiler": 129, "planner": 46}
    assert usd["records"]["per_pass"] == round(0.634276 / 39, 6)
    differ = usd["runs_that_differ"]
    assert sorted((d["task_id"], d["seed"], d["class"]) for d in differ) == [
        ("i27-s8-w9", 11, DECLINED), ("i27-s8-w9", 22, DECLINED)]
    assert all(d["record_calls"] == 0 and d["record_usd"] == 0 for d in differ)
    assert round(sum(d["calls_jsonl_usd"] for d in differ), 6) == usd["difference"]
    assert usd["differing_runs_all_declined_without_compile_or_cost"] is True
    assert (usd["differing_runs_calls"], usd["declined_with_recorded_cost"]) == (9, 1)
    assert [d["has_compile"] for d in differ] == [False, False]
    assert doc["usd"]["records"]["total"] == round(sum(g["usd_records"] for g in doc["by_capability"].values()), 6)


def test_retries_and_driver_markers(doc):
    assert doc["retries"] == {"ledger_attempts": 42, "ledger_attempt_numbers": {"1": 42}, "records_with_retries": 1,
                              "record_retries": 1}
    assert doc["driver"]["done_marker"] is True and doc["driver"]["done_not_before_last_attempt"] is True
    assert doc["driver"]["error_markers"] == [{"name": "ERROR.2026-11-07T03-32", "text": "cell-001 unknown"}]


def test_sources_are_the_committed_files(doc):
    import hashlib

    src = doc["sources"]
    for key, name in (("runs_sha256", "runs.json"), ("provenance_sha256", "provenance.json")):
        assert src[key] == hashlib.sha256((REPO / "data/v4/wp17_s58" / name).read_bytes()).hexdigest()
    assert src["ledger_sha256"] == wp17.LEDGER_SHA256
    assert set(src["registration"]) == {"WP17-wordings-v2.md", "build_wp17.py", "site-wp17-v2.json"}
    assert src["wordings_sha256"] == src["registration"]["WP17-wordings-v2.md"]


def test_the_section_states_what_the_brief_requires(doc):
    assert "not part of WP3's confusion matrix" in doc["note"]
    assert "no comparison with W1-W3" in doc["note"] and "none between wordings" in doc["note"]
    assert "declined to compile" in doc["declined_note"] and "not a failure of the scene" in doc["declined_note"]
    assert doc["unit"].startswith("one independent compilation")
    assert doc["design"]["runs"] == 42 and doc["design"]["seeds"] == [11, 22, 33]


# ---------- table N ----------


def test_table_n_text(doc):
    text = "\n".join(wp17_tables_md(doc))
    assert "## N. WP17" in text
    assert "WP3's confusion matrix" in text and "declined to compile" in text
    assert "| All | 42 | 39 | 39/42 |" in text and "| 5 Slab edge stop | 21 | 21 | 21/21 |" in text
    assert "| i27-s8-w9 | 8 | 3 | 1/3 | 2 | declined | declined | pass |" in text
    assert "ERROR.2026-11-07T03-32" in text and "cell-001 unknown" in text
    # descriptive only: no test, no ranking, no comparison
    assert not re.search(r"Fisher|p-value|\bp =|rank|significan|better|worse", text, re.IGNORECASE)


def test_table_n_wilson_intervals_follow_the_site_tables(doc):
    """Section A: the overall row has Wilson for pass and for pass@1, a capability row for pass only."""
    rows = [ln for ln in "\n".join(wp17_tables_md(doc)).splitlines() if ln.startswith(("| All |", "| 5 ", "| 8 "))]
    assert len(rows) == 3
    assert [len(re.findall(r"\[\d\.\d\d, \d\.\d\d\]", ln)) for ln in rows] == [2, 1, 1]
    assert all(ln.count("| --- |") == 1 for ln in rows[1:])
    text = "\n".join(wp17_tables_md(doc))
    assert "for the overall pass and first-round counts and for the per-capability pass counts" in text
    assert "only for the overall and per-capability pass counts" not in text


def test_table_n_executions_are_labelled_as_all_purposes(doc):
    text = "\n".join(wp17_tables_md(doc))
    assert "Mean executions (all purposes)" in text and "| Mean executions |" not in text
    assert "not section A's mean of hazard executions" in text


def test_table_n_says_a_later_execution_and_how_many_compiled(doc):
    text = "\n".join(wp17_tables_md(doc))
    assert "after evolution: a later execution (selection.execution_index above 0)" in text
    assert "later candidate" not in text
    assert "39 of the 42 runs compiled; 39 of those 39 passed" in text
    assert "Declined: the pipeline declined to compile" in text


def test_table_n_cost_wording_is_generated_from_the_data(doc):
    text = "\n".join(wp17_tables_md(doc))
    assert ("Sum of the `calls.jsonl` files, complete (all 175 calls; Lane C's figure): US$0.653952 "
            "(129 compiler, 46 planner, US$0.0168 per pass)") in text
    assert "Sum of the records' `cost.usd`, as recorded (section A convention): US$0.634276 (166 calls, US$0.0163 per pass)" in text
    assert ("The records of 2 of the 3 declined runs (no compile object) record no cost; their 9 calls (US$0.019676) "
            "are in calls.jsonl; the other declined run's record carries its cost.") in text
    assert "is zero for a declined run" not in text
    changed = copy.deepcopy(doc)
    changed["usd"]["differing_runs_calls"] = 7
    changed["usd"]["declined_with_recorded_cost"] = 3
    text = "\n".join(wp17_tables_md(changed))
    assert "their 7 calls" in text and "the records of the other 3 declined runs carry their cost" in text
    changed["usd"]["declined_with_recorded_cost"] = 0
    text = "\n".join(wp17_tables_md(changed))
    assert "are in calls.jsonl." in text and "carries its cost" not in text
    changed["usd"]["differing_runs_all_declined_without_compile_or_cost"] = False
    assert "not explained by declined runs without a compile object" in "\n".join(wp17_tables_md(changed))


def test_table_n_does_not_raise_when_nothing_passed(doc):
    changed = copy.deepcopy(doc)
    for key in ("records", "calls_jsonl"):
        changed["usd"][key]["per_pass"] = None
    text = "\n".join(wp17_tables_md(changed))
    assert "US$--- per pass" in text


# ---------- refusals ----------


def _docs():
    return copy.deepcopy(RUNS), copy.deepcopy(PROV)


def test_check_rows_accepts_the_committed_files():
    assert len(check_rows(*_docs())) == 42


@pytest.mark.parametrize(
    "edit, message",
    [
        (lambda r, p: r.update(schema="other"), "unknown schema"),
        (lambda r, p: r.update(ledger_sha256="0" * 64), "ledger sha256 is not the pinned one"),
        (lambda r, p: r["runs"].pop(), "are not the 42 cells"),
        (lambda r, p: r["runs"][0].update(seed=99), "are not the 42 cells"),
        (lambda r, p: r["runs"][1].update(run_id=r["runs"][0]["run_id"]), "duplicate run id"),
        (lambda r, p: r["runs"][0].update(matrix="stage31"), "wrong matrix or capability"),
        (lambda r, p: r["runs"][0].update(capability=8), "wrong matrix or capability"),
        (lambda r, p: r["runs"][0].update(task_kind="W9"), "task id and task kind disagree"),
        (lambda r, p: r["runs"][0]["ledger_attempt"].update(attempt=2), "single\\) ledger attempt"),
        (lambda r, p: r["runs"][0]["ledger_attempt"].update(status="failed"), "single\\) ledger attempt"),
        (lambda r, p: r["runs"][0]["selection"].update(passed=False), "has no passing selection"),
        (lambda r, p: r["runs"][0].update(n_candidates=0), "has no candidate"),
        (lambda r, p: p["outcomes"].update(passed=40), "pass counts differ from provenance.json"),
        (lambda r, p: p["outcomes"]["by_outcome_code"].update(MODEL_REFUSAL=2), "outcome codes differ"),
        (lambda r, p: p["cost"].update(records_usd="0.5"), "cost totals differ"),
        (lambda r, p: p["ledger"].update(sha256="1" * 64), "ledger sha256 is not the pinned one"),
    ],
)
def test_check_rows_refuses_inconsistent_files(edit, message):
    runs_doc, prov = _docs()
    edit(runs_doc, prov)
    with pytest.raises(Wp17Error, match=message):
        check_rows(runs_doc, prov)


def test_a_declined_run_with_a_selection_is_refused():
    runs_doc, prov = _docs()
    declined = next(r for r in runs_doc["runs"] if r["status"] == "failed")
    declined["n_candidates"] = 1
    with pytest.raises(Wp17Error, match="declined run .* has a selection, candidates or executions"):
        check_rows(runs_doc, prov)


def test_the_runs_that_differ_must_be_the_ones_the_provenance_names():
    runs_doc, prov = _docs()
    prov["cost"]["calls_differ_from_record"] = prov["cost"]["calls_differ_from_record"][:1]
    with pytest.raises(Wp17Error, match="runs whose cost differs are not those of provenance.json"):
        wp17.cost_summary(check_rows(runs_doc, prov), prov)


def test_missing_files_and_malformed_files_raise(tmp_path):
    (tmp_path / "data").mkdir()
    with pytest.raises(Wp17Error, match="cannot read runs.json: FileNotFoundError"):
        wp17_summary(tmp_path / "data")
    shutil.copytree(REPO / "data/v4", tmp_path / "data/v4")
    (tmp_path / "data/v4/wp17_s58/provenance.json").write_text(
        json.dumps({"schema": wp17.PROVENANCE_SCHEMA}), encoding="utf-8")
    with pytest.raises(Wp17Error, match="malformed wp17_s58 files"):
        wp17_summary(tmp_path / "data")


# ---------- review_v1 wiring ----------


def test_the_section_is_in_review_json_and_the_committed_files_agree():
    review = review_summary(REPO)
    assert review["wp17_s58"]["pass"] == 39
    committed = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    assert committed["wp17_s58"] == json.loads(json.dumps(review["wp17_s58"]))
    assert (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8") == review_tables_md(review)


def test_review_turns_a_wp17_error_into_a_review_error(monkeypatch):
    def _raise(data):
        raise Wp17Error("the runs are wrong")

    monkeypatch.setattr(review_v1, "wp17_summary", _raise)
    with pytest.raises(ReviewError, match="wp17_s58: the runs are wrong"):
        review_v1._wp17(REPO / "data")


R258_DESCRIPTION = (
    "v4 new runs (WP17 s5, wordings W4-W10); reading not registered in advance (PM R248, R258); measure eval_v4 v1.2 "
    "safety.hazard.edge_gap_any_collider_m (minimum over the episode)"
)


# A24 (PM R258): the nine macros that give table N's run and pass counts (review key wp17_s58); nothing else of table N and
# nothing of table T has a macro
R258_RUNS = ("v4 new runs (WP17 s5, s8, wordings W4-W10); reading not registered in advance (PM R248, R258)")
WP17_REGISTRATION_MACROS = {"WpSeventeenRegistered"}  # A37 (PM R319, R326): the cut-count macro is retired
# A33 (PM R289, R290): table T's six macros (review key wp17_eval_v4), per scored run; exactly these names, nothing else of
# table T has a macro
TABLE_T_MACROS = {
    "WpSeventeenEvalFiveN", "WpSeventeenEvalFivePass", "WpSeventeenEvalEightN", "WpSeventeenEvalEightPass",
    "WpSeventeenEvalEightOffLane", "WpSeventeenEvalEightOffLaneVerifierPass",
}
TABLE_N_MACROS = {
    f"WpSeventeen{stem}{name}" for stem in ("", "SiteFive", "SiteEight") for name in ("Runs", "Pass", "Refusals")
}
# A35: table W's six run-level macros and (PM R319) three unit-level ones (review key wp17_s2, WP17 s2); exactly these names, each with the "not registered in
# advance" text of D4 and R258; nothing from table W's eval_v4 column, costs or margins
TABLE_W_MACROS = {
    "WpSeventeenSTwoRuns", "WpSeventeenSTwoInfeasible", "WpSeventeenSTwoEvidence", "WpSeventeenSTwoNoEvidence",
    "WpSeventeenSTwoRefusals", "WpSeventeenSTwoUnits",
    # PM R319: the unit-level counts
    "WpSeventeenSTwoUnitsAllStopped", "WpSeventeenSTwoUnitsTwoStoppedOneRefusal", "WpSeventeenSTwoUnitsAllEvidence",
}
# A37: table W's eval_v4 column (Lane D's eval_v4 v1.3), counts of runs; exactly these five names, each with the D4 text,
# naming eval_v4 v1.3 and never run level
TABLE_W_EVAL_MACROS = {
    "WpSeventeenSTwoEvalScored", "WpSeventeenSTwoEvalSceneInfeasible", "WpSeventeenSTwoEvalSceneOk",
    "WpSeventeenSTwoEvalExecFail", "WpSeventeenSTwoEvalConfirmed",
}


def test_no_macro_is_defined_for_the_held_wp17_section_except_the_runs_pass_and_refusal_counts():
    from analysis.paper_numbers import NUMBERS

    # Table T (review key wp17_eval_v4) has exactly the six macros of TABLE_T_MACROS (A33, PM R289, R290), per scored run, each
    # with the R258 text, and nothing else.  Table N (review key wp17_s58) has exactly the nine count macros of
    # TABLE_N_MACROS, each saying that the reading was not registered in advance (PM R258).  PM R258 also allows the WP17
    # numbers that the paper prints (A22: the slab-edge stop distance of the WP17 s5 runs, review key paper_setup), each
    # with the description above in its macro: every macro that names WP17 must say it.
    table_t = [n for n in NUMBERS if n.name in TABLE_T_MACROS]
    assert {n.name for n in table_t} == TABLE_T_MACROS and len(table_t) == len(TABLE_T_MACROS)
    assert not [n for n in NUMBERS if n.path[0] == "wp17_eval_v4" and n.name not in TABLE_T_MACROS]
    assert all(n.meaning.startswith(R258_RUNS) and n.fmt == "int" and "per scored run" in n.meaning for n in table_t)
    assert all(n.path[0] in ("wp17_eval_v4", "paper_batch2") for n in table_t)
    assert not [n for n in NUMBERS if n.name.startswith("WpSeventeenEval") and n.name not in TABLE_T_MACROS]
    table_n = [n for n in NUMBERS if n.path[0] == "wp17_s58"]
    assert {n.name for n in table_n} == TABLE_N_MACROS and len(table_n) == len(TABLE_N_MACROS)
    assert all(n.meaning.startswith(R258_RUNS) and n.fmt == "int" for n in table_n)
    assert {n.path[-1] for n in table_n} == {"n", "pass", "declined"}
    named = [n for n in NUMBERS if "wp17" in n.meaning.lower() or n.name.startswith("WpSeventeen")]
    # A27 (PM R258): the two registration counts of WP17-wordings DEVIATIONS D3, by exact name; they read no result
    registration = [n for n in named if n.name in WP17_REGISTRATION_MACROS]
    assert {n.name for n in registration} == WP17_REGISTRATION_MACROS
    assert all(n.path[:2] == ("paper_batch2", "wp17_registered") and "DEVIATIONS D3" in n.meaning
               and "PM R258" in n.meaning for n in registration)
    # A35 (table W, review key wp17_s2): exactly the nine names of TABLE_W_MACROS, each saying the reading was
    # not registered in advance (D4, R258) and that s2 is not pooled with s5, s8
    table_w_eval = [n for n in NUMBERS if n.path[:3] == ("wp17_s2", "numbers", "eval_v4")]
    assert {n.name for n in table_w_eval} == TABLE_W_EVAL_MACROS and len(table_w_eval) == len(TABLE_W_EVAL_MACROS)
    assert all(n.fmt == "int" and "eval_v4 v1.3 (tag eval-v4-v1.3" in n.meaning and "counts runs (not wording units)"
               in n.meaning and "reading not registered in advance (WP17-wordings DEVIATIONS D4; PM R248, R258)"
               in n.meaning and "not pooled with s5, s8" in n.meaning and "run level, table W" not in n.meaning
               and "changes no run-level result" in n.meaning and "scene layer reads" not in n.meaning
               for n in table_w_eval)
    assert "whose scene status is infeasible_for_robot" in next(
        n.meaning for n in table_w_eval if n.name == "WpSeventeenSTwoEvalSceneInfeasible")  # fix round 1, M-3
    table_w = [n for n in NUMBERS if n.path[0] == "wp17_s2" and n not in table_w_eval]
    assert {n.name for n in table_w} == TABLE_W_MACROS and len(table_w) == len(TABLE_W_MACROS)
    assert all(n.path[:2] == ("wp17_s2", "numbers") and n.fmt == "int" for n in table_w)
    assert all("reading not registered in advance (WP17-wordings DEVIATIONS D4; PM R248, R258)" in n.meaning
               and "not pooled with s5, s8" in n.meaning for n in table_w)
    # A35 round 2: the counts of wording units say unit level, the others run level
    assert all(("unit level (wording units, never runs), table W" in n.meaning)
               == (n.name.startswith("WpSeventeenSTwoUnits")) for n in table_w)
    assert all(("run level, table W" in n.meaning) != n.name.startswith("WpSeventeenSTwoUnits") for n in table_w)
    assert not [n for n in table_w if n.path[-1] in ("cost_usd", "worst_margin_m") or "eval_v4 v1" in n.meaning]
    assert not [n for n in NUMBERS if n.name.startswith("WpSeventeenSTwo")
                and n.name not in TABLE_W_MACROS | TABLE_W_EVAL_MACROS]
    assert not [n for n in table_w_eval if n.path[-1] in ("cost_usd", "worst_margin_m")]
    assert named and all(
        (R258_DESCRIPTION in n.meaning and n.path[0] == "paper_setup") or n in table_n or n in registration
        or n in table_t or n in table_w or n in table_w_eval
        for n in named
    )
    assert "wp17_s58" not in (REPO / "overleaf/main.tex").read_text(encoding="utf-8")
