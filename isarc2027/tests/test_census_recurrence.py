"""Tests of the census recurrence rates and independence check (analysis/census_recurrence.py; RULES.md section 4,
amendment A1).

Synthetic census documents only, except the last tests, which recompute the committed recurrence.json from the
committed census.json and the per-run hashes stored in recurrence.json (no run directory is needed)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from analysis import census_recurrence as R

REPO = Path(__file__).resolve().parent.parent


# ---- synthetic census -----------------------------------------------------------------------------------

def row(batch, run_id, task_id="t1", *, seed=11, superseded=False, r1=False, r2=False, r2_planner=None,
        r3=(), r4="not_applicable", r5="not_applicable", table=None):
    reasons = list(r3)
    return {"batch": batch, "run_id": run_id, "task_id": task_id, "seed": seed, "superseded": superseded,
            "rule1": {"hit": r1}, "rule2": {"hit": r2, "planner_hit": r2 if r2_planner is None else r2_planner},
            "rule3": {"hit": bool(reasons), "reasons": reasons, "only_a": reasons == ["a_retries"]},
            "rule4": {"status": r4, "hit": {"hit": True, "not_hit": False}.get(r4)},
            "rule5": {"status": r5, "hit": {"hit": True, "not_hit": False}.get(r5)},
            "template": {"table_top_m": table}}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def build_doc(rows, replies=None, *, extra_cache=None, request_ids=None, no_call=(), no_entry=()):
    """A census document and matching run inputs. ``replies`` maps run key -> planner reply text (default: unique);
    ``extra_cache`` maps key -> [(seq, raw)] extra planner cache entries (non-final planner turns)."""
    replies = replies or {}
    extra_cache = extra_cache or {}
    request_ids = request_ids or {}
    ind, inputs = [], []
    for r in rows:
        key = (r["batch"], r["run_id"])
        if key in no_entry:
            ind.append({"batch": key[0], "run_id": key[1], "planner_entry": False})
            inputs.append({"batch": key[0], "run_id": key[1], "planner_cache": [], "planner_calls": [],
                           "planner_io": [], "cache_audit": audit()})
            continue
        reply = replies.get(key, f"reply of {key}")
        rid = request_ids.get(key, f"req_{key[0]}_{key[1]}")
        seq = 5
        ind.append({"batch": key[0], "run_id": key[1], "planner_entry": True, "seq": seq,
                    "reply_sha256": sha(reply), "calls_line_same_seq": key not in no_call,
                    "calls_role": "planner" if key not in no_call else None,
                    "request_id_sha256": sha(rid) if key not in no_call else None, "cache_entry": True, "cache_role": "planner",
                    "cache_raw_sha256": sha(reply), "cache_raw_equals_reply": True})
        extra = extra_cache.get(key, [])
        inputs.append({
            "batch": key[0], "run_id": key[1],
            "planner_cache": [{"seq": s, "raw_sha256": sha(t), "request_sha256": "q0"} for s, t in extra]
            + [{"seq": seq, "raw_sha256": sha(reply), "request_sha256": "q"}],
            "planner_calls": ([] if key in no_call else [{"seq": seq, "request_id_sha256": sha(rid),
                                                           "request_sha256": "Q"}]),
            "planner_io": [{"seq": s, "output_sha256": sha(t), "request_sha256": "Q0"} for s, t in extra]
            + [{"seq": seq, "output_sha256": sha(reply), "request_sha256": f"Q-{r['task_id']}"}],
            "cache_audit": audit()})
    census = {"schema": "synthetic", "rows": rows, "independence_inputs": {"rows": ind}}
    return census, inputs


def audit(**over):
    base = {"entries": 1, "entry_keys": ["cost", "raw", "role", "seq"], "roles": {"planner": 1},
            "entries_without_calls_line": [], "calls_lines_without_cache_entry": [],
            "raw_differs_from_io_output": [], "cost_calls_not_1": []}
    return {**base, **over}


def run(census, inputs):
    return R.build(census, inputs, census_sha256="c" * 64, rules_sha256="r" * 64)


def kn(block, task_id, which="independent"):
    w = block["wordings"][task_id][which]
    return w["k"], w["n"]


# ---- pooling and batches --------------------------------------------------------------------------------

def test_pooling_over_original_wp7_and_wp17_and_wp6_apart():
    rows = [row("original", "a", "t1", r4="hit"), row("wp7_locked", "a", "t1", r4="not_hit"),
            row("wp17_s58", "b", "t1", r4="hit"), row("wp17_s2", "c", "t1", r4="not_hit"),
            row("wp6", "d", "t1", r4="hit"), row("wp6", "e", "t1", r4="hit")]
    doc = run(*build_doc(rows))
    r4 = doc["rates"]["rule4"]
    assert kn(r4["pooled"], "t1") == (2, 4)
    assert kn(r4["by_batch"]["wp17"], "t1") == (1, 2)  # wp17 = wp17_s58 + wp17_s2
    assert kn(r4["by_batch"]["original"], "t1") == (1, 1)
    assert kn(r4["by_batch"]["wp7_locked"], "t1") == (0, 1)
    assert kn(r4["by_batch"]["wp6"], "t1") == (2, 2)  # reported on its own ...
    assert r4["pooled"]["total"]["all"] == {"k": 2, "n": 4}  # ... and not pooled
    assert set(r4["by_batch"]) == {"original", "wp7_locked", "wp17", "wp6"}
    assert doc["header"]["pooled"] == ["original", "wp7_locked", "wp17"]


def test_unknown_batch_is_refused():
    with pytest.raises(R.RecurrenceError):
        run(*build_doc([row("wp99", "a")]))


def test_wordings_with_k_at_least_1():
    rows = [row("original", "a", "t1", r1=True), row("original", "b", "t1"), row("original", "c", "t2"),
            row("original", "d", "t3", r1=True)]
    block = run(*build_doc(rows))["rates"]["rule1"]["by_batch"]["original"]
    assert block["wordings_with_k_ge_1"] == {"all": 2, "independent": 2}
    assert block["wordings_with_n_ge_1"] == {"all": 3, "independent": 3}


# ---- n definitions --------------------------------------------------------------------------------------

def test_n_for_rules_1_to_3_is_every_run_and_for_4_5_the_evaluable_ones():
    rows = [row("original", "a", "t1", r1=True, r4="not_applied"),
            row("original", "b", "t1", r2=True, r2_planner=False, r4="not_evaluable"),
            row("original", "c", "t1", r3=["a_retries"], r4="hit"),
            row("original", "d", "t1", r3=["a_retries", "c_candidate_not_executed"], r4="not_hit")]
    rates = run(*build_doc(rows))["rates"]
    o = {name: kn(rates[name]["by_batch"]["original"], "t1") for name in rates if name != "rule5"}
    assert o["rule1"] == (1, 4)
    assert o["rule2_any_role"] == (1, 4) and o["rule2_planner"] == (0, 4)
    assert o["rule3"] == (2, 4)
    assert o["rule3_a_retries"] == (2, 4) and o["rule3_c_candidate_not_executed"] == (1, 4)
    assert o["rule3_only_a_retries"] == (1, 4) and o["rule3_not_only_a_retries"] == (1, 4)
    assert o["rule4"] == (1, 2)  # not_applied / not_evaluable are not in n
    assert "t1" not in rates["rule5"]["by_batch"]["original"]["wordings"]  # n = 0: not listed


def test_rule_flags_are_read_from_the_rows_not_recomputed():
    # a row with a refusal outcome but rule1.hit False (amendment A2's refusal_after_spec) is not a rule-1 hit
    r = row("original", "a", "t1", r5="hit", table=0.08)
    r["outcome_code"] = "MODEL_REFUSAL"
    r["refusal_after_spec"] = True
    rates = run(*build_doc([r]))["rates"]
    assert kn(rates["rule1"]["by_batch"]["original"], "t1") == (0, 1)
    assert kn(rates["rule5"]["by_batch"]["original"], "t1") == (1, 1)


# ---- superseded ---------------------------------------------------------------------------------------

def test_superseded_rows_are_left_out_of_the_rates_but_compared_against():
    rows = [row("original", "a", "t1", r4="hit"), row("original", "a-old", "t1", r4="hit", superseded=True),
            row("original", "b", "t1", r4="not_hit")]
    census, inputs = build_doc(rows, replies={("original", "a-old"): "same", ("original", "b"): "same"})
    doc = run(census, inputs)
    r4 = doc["rates"]["rule4"]["by_batch"]["original"]
    assert kn(r4, "t1", "all") == (1, 2)
    # b's reply equals the superseded attempt's: b fails (ii) and is not an independent sample
    assert kn(r4, "t1") == (1, 1)
    failing = {(f["batch"], f["run_id"]): f for f in doc["independence"]["failing_runs"]}
    assert set(failing) == {("original", "a-old"), ("original", "b")}
    assert failing[("original", "a-old")]["superseded"] is True
    assert doc["independence"]["by_batch"]["original"]["fail_any"] == 1  # counts are over non-superseded runs


# ---- independence ---------------------------------------------------------------------------------------

def test_identical_replies_fail_ii_and_i_and_leave_the_headline():
    rows = [row("original", "a", "t1", r5="hit", table=0.08), row("wp7_locked", "a", "t1", r5="hit", table=0.08),
            row("wp7_locked", "b", "t1", r5="not_hit", table=0.08)]
    census, inputs = build_doc(rows, replies={("original", "a"): "X", ("wp7_locked", "a"): "X"})
    doc = run(census, inputs)
    fails = {(f["batch"], f["run_id"]): f["fails"] for f in doc["independence"]["failing_runs"]}
    assert fails == {("original", "a"): ["i", "ii"], ("wp7_locked", "a"): ["i", "ii"]}
    ev = doc["independence"]["failing_runs"][0]
    assert ev["ii"]["same_reply_in_other_runs"][0]["run_id"] == "a"
    assert ev["ii"]["same_reply_in_other_runs"][0]["batch"] == "wp7_locked"
    assert ev["i"]["same_raw_in_other_runs"][0]["raw_sha256"] == sha("X")
    pooled = doc["rates"]["rule5"]["pooled"]
    assert kn(pooled, "t1", "all") == (2, 3)
    assert kn(pooled, "t1") == (0, 1)  # both runs of the identical pair are out of the headline
    assert doc["independence"]["identical_reply_groups"] == [["original/a", "wp7_locked/a"]]


def test_i_matches_a_non_final_planner_cache_entry_of_another_run():
    rows = [row("original", "a"), row("original", "b")]
    census, inputs = build_doc(rows, replies={("original", "a"): "final a"},
                               extra_cache={("original", "b"): [(3, "final a")]})
    doc = run(census, inputs)
    fails = {f["run_id"]: f for f in doc["independence"]["failing_runs"]}
    assert set(fails) == {"a"}  # b's planner entry ("reply of b") matches nothing
    assert fails["a"]["fails"] == ["i"]
    m = fails["a"]["i"]["same_raw_in_other_runs"][0]
    assert (m["run_id"], m["seq"], m["is_its_planner_entry"]) == ("b", 3, False)
    assert fails["a"]["ii"]["information_same_as_any_planner_line_of_other_runs"][0]["seq"] == 3


def test_i_served_without_a_provider_call():
    rows = [row("original", "a"), row("original", "b")]
    doc = run(*build_doc(rows, no_call={("original", "a")}))
    (f,) = doc["independence"]["failing_runs"]
    assert f["run_id"] == "a" and f["fails"] == ["i"] and f["i"]["no_calls_line_same_seq"] is True
    assert doc["independence"]["by_batch"]["original"]["fail_i_no_calls_line"] == 1


def test_iii_shared_request_id():
    rows = [row("original", "a"), row("wp6", "a")]
    doc = run(*build_doc(rows, request_ids={("original", "a"): "req_1", ("wp6", "a"): "req_1"}))
    fails = {(f["batch"], f["run_id"]): f["fails"] for f in doc["independence"]["failing_runs"]}
    assert fails == {("original", "a"): ["iii"], ("wp6", "a"): ["iii"]}
    assert doc["independence"]["failing_runs"][0]["iii"]["request_id_sha256"] == sha("req_1")
    assert "req_1" not in R.dumps(doc).decode()  # the raw provider id is never written


def test_older_census_with_raw_request_id_is_hashed():
    assert R.request_id_sha256({"request_id": "req_9"}) == sha("req_9")
    assert R.request_id_sha256({"request_id_sha256": "h", "request_id": "req_9"}) == "h"
    assert R.request_id_sha256({}) is None


def test_a_run_is_not_compared_with_itself_and_same_run_id_in_two_batches_is_two_runs():
    rows = [row("original", "a"), row("wp7_locked", "a")]
    census, inputs = build_doc(rows, extra_cache={("original", "a"): [(3, "reply of ('original', 'a')")]})
    doc = run(census, inputs)
    assert doc["independence"]["failing_runs"] == []
    assert doc["independence"]["all_batches"]["independent"] == 2


def test_run_without_planner_entry_is_counted_independent():
    rows = [row("original", "a", r1=True), row("original", "b")]
    doc = run(*build_doc(rows, no_entry={("original", "a")}))
    assert kn(doc["rates"]["rule1"]["by_batch"]["original"], "t1") == (1, 2)
    assert doc["independence"]["by_batch"]["original"]["runs_without_planner_entry"] == 1


def test_inputs_must_agree_with_the_census():
    rows = [row("original", "a"), row("original", "b")]
    census, inputs = build_doc(rows)
    with pytest.raises(R.RecurrenceError):
        run(census, inputs[:1])
    inputs[0]["planner_io"][-1]["output_sha256"] = "0" * 64
    with pytest.raises(R.RecurrenceError):
        run(census, inputs)


def test_request_hashes_within_wording():
    rows = [row("original", "a", "t1"), row("original", "b", "t1"), row("original", "c", "t2")]
    doc = run(*build_doc(rows))
    block = doc["independence"]["request_hashes_within_wording"]["by_batch"]["original"]
    assert block["wordings"]["t1"] == {"runs_with_planner_entry": 2, "distinct_first_planner_request_sha256": 1,
                                       "distinct_planner_reply_sha256": 2}
    assert block["wordings_with_2_or_more_runs"] == 1 and block["of_which_one_first_request_hash"] == 1


# ---- A1 ----------------------------------------------------------------------------------------------

def test_a1_rule5_split_by_template_table_height():
    rows = [row("original", "a", "t1", r5="hit", table=0.08), row("original", "b", "t1", r5="hit", table=0.08),
            row("wp17_s2", "c", "t1", r5="not_hit", table=0.75), row("wp17_s2", "d", "t1", r5="hit", table=0.75),
            row("wp17_s2", "e", "t1", r5="not_evaluable", table=None)]
    split = run(*build_doc(rows))["rates"]["rule5"]["by_template_table_top_m"]
    assert set(split["pooled"]) == {"0.080000", "0.750000"}  # the not-evaluable run is in no cell
    assert kn(split["pooled"]["0.080000"], "t1") == (2, 2)
    assert kn(split["pooled"]["0.750000"], "t1") == (1, 2)
    assert set(split["by_batch"]["original"]) == {"0.080000"}
    rows.append(row("wp7_locked", "f", "t1", r5="not_hit", table=None))
    split = run(*build_doc(rows))["rates"]["rule5"]["by_template_table_top_m"]
    assert kn(split["by_batch"]["wp7_locked"]["no_template_value"], "t1") == (0, 1)


# ---- inputs from the pipeline lines -----------------------------------------------------------------

def test_run_inputs_and_cache_audit():
    io = [{"role": "compiler", "seq": 0, "output": "c", "request_sha256": "rc"},
          {"role": "planner", "seq": 1, "output": "p1", "request_sha256": "r1"},
          {"role": "planner", "seq": 2, "output": "p2", "request_sha256": "r2"}]
    calls = [{"role": "compiler", "seq": 0, "request_id": "q0"}, {"role": "planner", "seq": 1, "request_id": "q1"},
             {"role": "evolution", "seq": 9, "request_id": "q9"}]
    cache = [{"role": "compiler", "seq": 0, "raw": "c", "cost": {"calls": 1}},
             {"role": "planner", "seq": 1, "raw": "p1", "cost": {"calls": 1}, "request_sha256": "k1"},
             {"role": "planner", "seq": 2, "raw": "other", "cost": {"calls": 0}, "request_sha256": "k2"}]
    got = R.run_inputs(io, calls, cache)
    assert got["planner_cache"] == [{"seq": 1, "raw_sha256": sha("p1"), "request_sha256": "k1"},
                                    {"seq": 2, "raw_sha256": sha("other"), "request_sha256": "k2"}]
    assert got["planner_calls"] == [{"seq": 1, "request_id_sha256": sha("q1"), "request_sha256": None}]
    assert [p["request_sha256"] for p in got["planner_io"]] == ["r1", "r2"]
    a = got["cache_audit"]
    assert a["entries_without_calls_line"] == [[2, "planner"]]
    assert a["calls_lines_without_cache_entry"] == [[9, "evolution"]]
    assert a["raw_differs_from_io_output"] == [[2, "planner"]]
    assert a["cost_calls_not_1"] == [[2, "planner"]]


def test_output_has_no_paths_or_system_name():
    assert R.check_clean(b'{"a": "/mnt/x"}') == ["/mnt/"]
    assert R.check_clean(b'{"a": "SceneLab"}') == ["scenelab"]
    assert R.check_clean(b'{"a": "req_011CgbDKdmxYc2maUVDakSV9"}') == ["raw request id"]
    assert R.check_clean(R.dumps(run(*build_doc([row("original", "a")])))) == []


# ---- the committed file -------------------------------------------------------------------------------

def test_committed_recurrence_matches_recomputation_from_the_committed_census():
    committed = (REPO / R.OUTPUT).read_bytes()
    doc = json.loads(committed)
    census_raw = (REPO / R.CENSUS_FILE).read_bytes()
    assert doc["header"]["census"]["sha256"] == hashlib.sha256(census_raw).hexdigest(), \
        "recurrence.json was computed from another census.json: re-run python -m analysis.census_recurrence"
    assert doc["header"]["rules"]["sha256"] == hashlib.sha256((REPO / R.RULES_FILE).read_bytes()).hexdigest()
    assert R.compute(REPO, R.committed_inputs(REPO)) == committed
    assert R.check_clean(committed) == []
