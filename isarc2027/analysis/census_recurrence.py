"""Recurrence rates and the independence check of the fault census (task D-2; ``data/v4/census/RULES.md`` section 4
and amendment A1), written to ``data/v4/census/recurrence.json``.

Inputs:

* ``data/v4/census/census.json`` (the D-1 census): its ``rows`` (the classification of every run, read through each
  rule's own ``hit`` / ``status`` / ``reasons`` fields) and its ``independence_inputs`` (per run: the planner entry's
  ``seq``, the sha256 of its reply, its ``calls.jsonl`` line and provider ``request_id``, the sha256 of the
  ``model-io-cache.jsonl`` entry with that ``seq``);
* per run, the hashes of *every* planner-role line of ``evidence/pipeline/{io,calls,model-io-cache}.jsonl``
  (``run_inputs``), because section 4 (i) and (iii) compare a run's planner entry with every planner cache entry and
  every planner call of the other runs, not only with their planner entries; and a small audit of every cache entry
  (any role). These are read once from the run directories (read-only; the directories are found exactly as the
  census exporter finds them) and stored, as hashes only, in ``recurrence.json`` ``independence.inputs``, so the rest
  of the computation can be repeated without the run directories (``--from-committed-inputs``, and the tests).

Everything below ``run_inputs`` is a pure function of (census.json, those inputs).  Superseded rows are in the
comparison pool of the independence check ("another run" is any run directory) but never in a rate.

    uv run python -m analysis.census_recurrence [--root DIR] [--<root name> DIR ...] [--check]
                                                [--from-committed-inputs]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

SCHEMA: Final = "isarc27-v4-census-recurrence/v1"
OUTPUT: Final = "data/v4/census/recurrence.json"
CENSUS_FILE: Final = "data/v4/census/census.json"
RULES_FILE: Final = "data/v4/census/RULES.md"

# RULES.md section 4: the batches rates are reported for, and the pooled set (wp6 on its own, not pooled)
GROUPS: Final = {"original": ("original",), "wp7_locked": ("wp7_locked",), "wp17": ("wp17_s58", "wp17_s2"),
                 "wp6": ("wp6",)}
POOLED: Final = ("original", "wp7_locked", "wp17")
EVALUABLE: Final = frozenset({"hit", "not_hit"})
RULE3_REASONS: Final = ("a_retries", "b_verification_error", "c_candidate_not_executed", "d_no_executions")

Row = Mapping[str, Any]


class RecurrenceError(ValueError):
    pass


# ---- the classes ----------------------------------------------------------------------------------------

def _all_runs(row: Row) -> bool:
    return True


def _evaluable(rule: str) -> Callable[[Row], bool]:
    return lambda row: (row.get(rule) or {}).get("status") in EVALUABLE


def _status_hit(rule: str) -> Callable[[Row], bool]:
    return lambda row: (row.get(rule) or {}).get("status") == "hit"


def _field(rule: str, key: str) -> Callable[[Row], bool]:
    return lambda row: bool((row.get(rule) or {}).get(key))


def _reason(reason: str) -> Callable[[Row], bool]:
    return lambda row: reason in ((row.get("rule3") or {}).get("reasons") or ())


N_ALL: Final = "all runs of the wording (not superseded)"
N_EVAL: Final = "runs of the wording with a spec on which the rule is evaluable (census status hit or not_hit)"

# class name -> (what is counted, n definition, in-n predicate, hit predicate); read from the census row fields only
CLASSES: Final[dict[str, tuple[str, str, Callable[[Row], bool], Callable[[Row], bool]]]] = {
    "rule1": ("rule 1 (no spec): rule1.hit", N_ALL, _all_runs, _field("rule1", "hit")),
    "rule2_any_role": ("rule 2 (malformed output), any role: rule2.hit", N_ALL, _all_runs, _field("rule2", "hit")),
    "rule2_planner": ("rule 2, a hit on the planner role: rule2.planner_hit", N_ALL, _all_runs,
                      _field("rule2", "planner_hit")),
    "rule3": ("rule 3 (rejected before the engine, or build failed): rule3.hit", N_ALL, _all_runs,
              _field("rule3", "hit")),
    **{f"rule3_{r}": (f"rule 3 sub-reason ({r[0]}): '{r}' in rule3.reasons", N_ALL, _all_runs, _reason(r))
       for r in RULE3_REASONS},
    "rule3_only_a_retries": ("rule 3 hit whose only sub-reason is (a) an infrastructure retry: rule3.only_a",
                             N_ALL, _all_runs, _field("rule3", "only_a")),
    "rule3_not_only_a_retries": ("rule 3 hit with a sub-reason other than (a): rule3.hit and not rule3.only_a",
                                 N_ALL, _all_runs,
                                 lambda row: bool(row["rule3"].get("hit")) and not row["rule3"].get("only_a")),
    "rule4": ("rule 4 (vehicle off the carriageway, road tasks): rule4.status == hit", N_EVAL, _evaluable("rule4"),
              _status_hit("rule4")),
    "rule5": ("rule 5 (dimension not realistic, placement tasks): rule5.status == hit", N_EVAL,
              _evaluable("rule5"), _status_hit("rule5")),
}


def group_of(batch: str) -> str:
    for group, batches in GROUPS.items():
        if batch in batches:
            return group
    raise RecurrenceError(f"batch {batch!r} is in no reporting group")


def template_table_key(row: Row) -> str:
    """A1: the template's table top height (the value rule 6 compares with), as census.json records it."""
    value = (row.get("template") or {}).get("table_top_m")
    return "no_template_value" if value is None else f"{value:.6f}"


# ---- reading the run directories (the only impure part besides main) ----------------------------------------

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_inputs(io_lines: Sequence[Mapping], calls_lines: Sequence[Mapping], cache_lines: Sequence[Mapping]) -> dict:
    """Hashes of every planner-role line of the three pipeline files, and an audit of every cache entry."""
    def text_sha(value):
        return _sha(value) if isinstance(value, str) else None

    calls_seqs = {c.get("seq") for c in calls_lines}
    cache_seqs = {c.get("seq") for c in cache_lines}
    io_by_seq = {line.get("seq"): line for line in io_lines}
    return {
        "planner_cache": [{"seq": c.get("seq"), "raw_sha256": text_sha(c.get("raw")),
                           "request_sha256": c.get("request_sha256")}
                          for c in cache_lines if c.get("role") == "planner"],
        # the provider request id is kept only as its sha256 (never the raw id)
        "planner_calls": [{"seq": c.get("seq"), "request_id_sha256": text_sha(c.get("request_id")),
                           "request_sha256": c.get("request_sha256")}
                          for c in calls_lines if c.get("role") == "planner"],
        "planner_io": [{"seq": line.get("seq"), "output_sha256": text_sha(line.get("output")),
                        "request_sha256": line.get("request_sha256")}
                       for line in io_lines if line.get("role") == "planner"],
        "cache_audit": {
            "entries": len(cache_lines),
            "entry_keys": sorted({k for c in cache_lines for k in c}),
            "roles": dict(sorted(_count(str(c.get("role")) for c in cache_lines).items())),
            "entries_without_calls_line": [[c.get("seq"), c.get("role")] for c in cache_lines
                                           if c.get("seq") not in calls_seqs],
            "calls_lines_without_cache_entry": [[c.get("seq"), c.get("role")] for c in calls_lines
                                                if c.get("seq") not in cache_seqs],
            "raw_differs_from_io_output": [[c.get("seq"), c.get("role")] for c in cache_lines
                                           if io_by_seq.get(c.get("seq"), {}).get("output") != c.get("raw")],
            "cost_calls_not_1": [[c.get("seq"), c.get("role")] for c in cache_lines
                                 if (c.get("cost") or {}).get("calls") != 1],
        },
    }


def _jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_inputs(root: Path, roots: Mapping[str, Path]) -> list[dict]:
    """``run_inputs`` of every run directory of the census, found as ``analysis.export_census`` finds them."""
    from analysis import export_census as E

    out = []
    for ref in E.all_runs(root, roots):
        pipe = ref.directory / "evidence/pipeline"
        out.append({"batch": ref.batch, "run_id": ref.run_id,
                    **run_inputs(_jsonl(pipe / "io.jsonl"), _jsonl(pipe / "calls.jsonl"),
                                 _jsonl(pipe / "model-io-cache.jsonl"))})
    order = {b: i for i, b in enumerate(b for g in GROUPS.values() for b in g)}
    out.sort(key=lambda r: (order.get(r["batch"], len(order)), r["batch"], r["run_id"]))
    return out


# ---- pure part ------------------------------------------------------------------------------------------

def _count(items: Iterable[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return out


def _key(item: Mapping) -> tuple[str, str]:
    return item["batch"], item["run_id"]


def _ref(key: tuple[str, str]) -> str:
    return f"{key[0]}/{key[1]}"


def check_inputs(census: Mapping, inputs: Sequence[Mapping]) -> None:
    """The run inputs name exactly the census's runs and agree with its ``independence_inputs`` block."""
    rows = {_key(r) for r in census["rows"]}
    got = {_key(r) for r in inputs}
    if rows != got:
        raise RecurrenceError(f"run inputs and census rows differ: only in census {sorted(rows - got)[:5]}, "
                              f"only in inputs {sorted(got - rows)[:5]}")
    by_key = {_key(r): r for r in inputs}
    for ci in census["independence_inputs"]["rows"]:
        if not ci.get("planner_entry"):
            continue
        run = by_key[_key(ci)]
        seq = ci["seq"]
        io = [p for p in run["planner_io"] if p["seq"] == seq]
        if not io or io[-1]["output_sha256"] != ci["reply_sha256"]:
            raise RecurrenceError(f"{_ref(_key(ci))}: planner reply sha256 differs from census.json")
        calls = [p for p in run["planner_calls"] if p["seq"] == seq]
        if ci.get("calls_role") == "planner" and (not calls
                                                  or calls[-1]["request_id_sha256"] != request_id_sha256(ci)):
            raise RecurrenceError(f"{_ref(_key(ci))}: planner request_id sha256 differs from census.json")
        cache = [p for p in run["planner_cache"] if p["seq"] == seq]
        if ci.get("cache_role") == "planner" and (not cache or cache[-1]["raw_sha256"] != ci["cache_raw_sha256"]):
            raise RecurrenceError(f"{_ref(_key(ci))}: planner cache raw sha256 differs from census.json")


def request_id_sha256(ci: Mapping) -> str | None:
    """The planner call's provider request id as census.json gives it: ``request_id_sha256``, or (an older census
    that stored the raw id) the sha256 of ``request_id``."""
    if ci.get("request_id_sha256") is not None:
        return ci["request_id_sha256"]
    rid = ci.get("request_id")
    return _sha(rid) if isinstance(rid, str) else None


def _index(inputs: Sequence[Mapping], part: str, field: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for run in inputs:
        for item in run[part]:
            if item.get(field) is not None:
                out.setdefault(item[field], []).append({"batch": run["batch"], "run_id": run["run_id"], **item})
    return out


def independence_check(census: Mapping, inputs: Sequence[Mapping]) -> dict[tuple[str, str], dict]:
    """RULES.md section 4 (i), (ii), (iii) for every run (superseded ones too). Returns key -> result."""
    rows = {_key(r): r for r in census["rows"]}
    ind = {_key(r): r for r in census["independence_inputs"]["rows"]}
    by_inputs = {_key(r): r for r in inputs}
    cache_by_raw = _index(inputs, "planner_cache", "raw_sha256")
    calls_by_id = _index(inputs, "planner_calls", "request_id_sha256")
    io_by_output = _index(inputs, "planner_io", "output_sha256")
    entry_by_reply: dict[str, list[tuple[str, str]]] = {}
    for key, ci in ind.items():
        if ci.get("planner_entry") and ci.get("reply_sha256"):
            entry_by_reply.setdefault(ci["reply_sha256"], []).append(key)

    def first_request(key):
        lines = sorted(by_inputs[key]["planner_io"], key=lambda p: p["seq"])
        return lines[0]["request_sha256"] if lines else None

    def entry_request(key):
        ci = ind[key]
        lines = [p for p in by_inputs[key]["planner_io"] if p["seq"] == ci.get("seq")]
        return lines[-1]["request_sha256"] if lines else None

    out = {}
    for key, row in rows.items():
        ci = ind.get(key)
        res: dict[str, Any] = {"batch": key[0], "run_id": key[1], "task_id": row.get("task_id"),
                               "seed": row.get("seed"), "superseded": bool(row.get("superseded"))}
        if ci is None or not ci.get("planner_entry"):
            res.update(planner_entry=False, fails=[], independent=True,
                       note="no planner entry: no planner reply to test (rules (i)-(iii) do not apply)")
            out[key] = res
            continue
        seq = ci["seq"]
        res.update(planner_entry=True, seq=seq, request_sha256=entry_request(key))
        # (i) same sha256(raw) as a planner cache entry of another run, or no calls.jsonl line with the same seq
        i_matches = [] if ci.get("cache_raw_sha256") is None else [
            {"batch": m["batch"], "run_id": m["run_id"], "seq": m["seq"], "raw_sha256": m["raw_sha256"],
             "request_sha256_io": next((p["request_sha256"] for p in by_inputs[_key(m)]["planner_io"]
                                        if p["seq"] == m["seq"]), None),
             "is_its_planner_entry": ind.get(_key(m), {}).get("seq") == m["seq"]}
            for m in cache_by_raw.get(ci["cache_raw_sha256"], []) if _key(m) != key]
        i_no_call = not ci.get("calls_line_same_seq")
        res["i"] = {"fails": bool(i_matches) or i_no_call, "cache_entry": bool(ci.get("cache_entry")),
                    "cache_raw_sha256": ci.get("cache_raw_sha256"), "same_raw_in_other_runs": i_matches,
                    "no_calls_line_same_seq": i_no_call}
        # (ii) planner reply byte-identical (sha256) to the planner reply of another run
        ii_matches = [{"batch": k[0], "run_id": k[1], "seq": ind[k]["seq"], "reply_sha256": ci["reply_sha256"],
                       "request_sha256_io": entry_request(k)}
                      for k in entry_by_reply.get(ci["reply_sha256"], []) if k != key]
        # information only: equal to any planner io line (not only the planner entry) of another run
        ii_any = [{"batch": m["batch"], "run_id": m["run_id"], "seq": m["seq"]}
                  for m in io_by_output.get(ci["reply_sha256"], []) if _key(m) != key]
        res["ii"] = {"fails": bool(ii_matches), "reply_sha256": ci["reply_sha256"],
                     "same_reply_in_other_runs": ii_matches,
                     "information_same_as_any_planner_line_of_other_runs": ii_any}
        # (iii) provider request_id equal to that of a planner call in another run
        rid = request_id_sha256(ci)
        iii_matches = [] if rid is None else [{"batch": m["batch"], "run_id": m["run_id"], "seq": m["seq"]}
                                              for m in calls_by_id.get(rid, []) if _key(m) != key]
        res["iii"] = {"fails": bool(iii_matches), "request_id_sha256": rid,
                      "same_request_id_in_other_runs": iii_matches}
        res["fails"] = [c for c in ("i", "ii", "iii") if res[c]["fails"]]
        res["independent"] = not res["fails"]
        res["first_planner_request_sha256"] = first_request(key)
        out[key] = res
    return out


def _kn(rows: Sequence[Row], in_n: Callable, hit: Callable) -> dict:
    sel = [r for r in rows if in_n(r)]
    return {"k": sum(1 for r in sel if hit(r)), "n": len(sel)}


def rate_block(rows: Sequence[Row], independent: Mapping[tuple[str, str], bool], in_n: Callable,
               hit: Callable) -> dict:
    """Per wording (task_id) k/n over all runs and over independent runs; totals; wordings with k >= 1."""
    wordings: dict[str, dict] = {}
    for task_id in sorted({str(r["task_id"]) for r in rows}):
        runs = [r for r in rows if str(r["task_id"]) == task_id]
        alln = _kn(runs, in_n, hit)
        if alln["n"] == 0:
            continue
        wordings[task_id] = {"all": alln,
                             "independent": _kn([r for r in runs if independent[_key(r)]], in_n, hit)}
    return {
        "wordings": wordings,
        "total": {"all": _kn(rows, in_n, hit), "independent": _kn([r for r in rows if independent[_key(r)]],
                                                                    in_n, hit)},
        "wordings_with_n_ge_1": {"all": len(wordings),
                                 "independent": sum(w["independent"]["n"] >= 1 for w in wordings.values())},
        "wordings_with_k_ge_1": {"all": sum(w["all"]["k"] >= 1 for w in wordings.values()),
                                 "independent": sum(w["independent"]["k"] >= 1 for w in wordings.values())},
    }


def live_rows_by_group(census: Mapping) -> dict[str, list[Row]]:
    """Non-superseded rows per reporting group, and ``pooled`` (original + wp7_locked + wp17)."""
    out: dict[str, list[Row]] = {g: [] for g in GROUPS}
    for row in census["rows"]:
        if row.get("superseded"):
            continue
        out[group_of(row["batch"])].append(row)
    out["pooled"] = [r for g in POOLED for r in out[g]]
    return out


def rates(census: Mapping, independent: Mapping[tuple[str, str], bool]) -> dict:
    groups = live_rows_by_group(census)
    out = {}
    for name, (what, n_def, in_n, hit) in CLASSES.items():
        out[name] = {"counts": what, "n": n_def,
                     "by_batch": {g: rate_block(groups[g], independent, in_n, hit) for g in GROUPS},
                     "pooled": rate_block(groups["pooled"], independent, in_n, hit)}
    # Amendment A1: rule 5 also split by the template's table top height
    _, _, in_n, hit = CLASSES["rule5"]
    split = {}
    for g in (*GROUPS, "pooled"):
        heights = sorted({template_table_key(r) for r in groups[g] if in_n(r)})
        split[g] = {h: rate_block([r for r in groups[g] if template_table_key(r) == h], independent, in_n, hit)
                    for h in heights}
    out["rule5"]["by_template_table_top_m"] = {
        "key": "template.table_top_m of the census row (the template value rule 6 records), 6 decimals; "
               "no_template_value when the run has no template or its template has no table",
        "by_batch": {g: split[g] for g in GROUPS}, "pooled": split["pooled"]}
    return out


def request_hashes(census: Mapping, results: Mapping[tuple[str, str], dict]) -> dict:
    """Information: within one wording, do the runs' first planner requests have one request hash, and how many
    distinct planner replies are there."""
    groups = live_rows_by_group(census)

    def block(rows):
        per = {}
        for task_id in sorted({str(r["task_id"]) for r in rows}):
            res = [results[_key(r)] for r in rows if str(r["task_id"]) == task_id
                   and results[_key(r)]["planner_entry"]]
            if not res:
                continue
            per[task_id] = {"runs_with_planner_entry": len(res),
                            "distinct_first_planner_request_sha256": len({x["first_planner_request_sha256"]
                                                                          for x in res}),
                            "distinct_planner_reply_sha256": len({x["ii"]["reply_sha256"] for x in res})}
        multi = {t: v for t, v in per.items() if v["runs_with_planner_entry"] >= 2}
        return {"wordings": per,
                "wordings_with_2_or_more_runs": len(multi),
                "of_which_one_first_request_hash": sum(v["distinct_first_planner_request_sha256"] == 1
                                                       for v in multi.values()),
                "of_which_all_replies_distinct": sum(v["distinct_planner_reply_sha256"]
                                                     == v["runs_with_planner_entry"] for v in multi.values()),
                "wordings_with_more_than_one_first_request_hash": sorted(
                    t for t, v in multi.items() if v["distinct_first_planner_request_sha256"] > 1)}

    return {"what": "per wording (task_id), over the non-superseded runs with a planner entry: the number of distinct "
                    "request_sha256 of the run's first planner request (io.jsonl, the lowest-seq planner line; the "
                    "repair turns' requests differ by construction) and of distinct planner replies (planner entry)",
            "by_batch": {g: block(groups[g]) for g in GROUPS}, "pooled": block(groups["pooled"])}


def cache_audit(inputs: Sequence[Mapping]) -> dict:
    """Information: what a cache entry contains, and whether any entry was served without a provider call."""
    keys: dict[str, int] = {}
    roles: dict[str, int] = {}
    anomalies: dict[str, list] = {k: [] for k in ("entries_without_calls_line", "calls_lines_without_cache_entry",
                                                   "raw_differs_from_io_output", "cost_calls_not_1")}
    for run in inputs:
        a = run["cache_audit"]
        sig = ",".join(a["entry_keys"])
        keys[sig] = keys.get(sig, 0) + 1
        for role, n in a["roles"].items():
            roles[role] = roles.get(role, 0) + n
        for name in anomalies:
            for seq, role in a[name]:
                anomalies[name].append({"batch": run["batch"], "run_id": run["run_id"], "seq": seq, "role": role})
    return {"runs": len(inputs), "entries": sum(r["cache_audit"]["entries"] for r in inputs),
            "entries_by_role": dict(sorted(roles.items())), "runs_by_entry_key_set": dict(sorted(keys.items())),
            **{name: items for name, items in anomalies.items()}}


def _summary(results: Mapping[tuple[str, str], dict], batches: Iterable[str]) -> dict:
    out = {}
    for batch in batches:
        res = [r for k, r in results.items() if k[0] == batch and not r["superseded"]]
        tested = [r for r in res if r["planner_entry"]]
        out[batch] = {"runs": len(res), "runs_with_planner_entry": len(tested),
                      "runs_without_planner_entry": len(res) - len(tested),
                      "fail_i": sum("i" in r["fails"] for r in tested),
                      "fail_i_same_raw": sum(bool(r["i"]["same_raw_in_other_runs"]) for r in tested),
                      "fail_i_no_calls_line": sum(r["i"]["no_calls_line_same_seq"] for r in tested),
                      "fail_ii": sum("ii" in r["fails"] for r in tested),
                      "fail_iii": sum("iii" in r["fails"] for r in tested),
                      "fail_any": sum(bool(r["fails"]) for r in tested),
                      "independent": sum(r["independent"] for r in res)}
    return out


def _conclusion(by_batch: Mapping, failing: Sequence[Mapping], audit: Mapping, reqs: Mapping,
                no_entry_rule1: int) -> str:
    tested = sum(v["runs_with_planner_entry"] for v in by_batch.values())
    no_entry = sum(v["runs_without_planner_entry"] for v in by_batch.values())
    no_call = sum(v["fail_i_no_calls_line"] for v in by_batch.values())
    iii = sum(v["fail_iii"] for v in by_batch.values())
    live_fail = [f for f in failing if not f["superseded"]]
    only_i = [f for f in live_fail if f["fails"] == ["i"]]
    groups = _identical_groups(failing)
    cross = sum(1 for g in groups if len({m.split("/")[0] for m in g}) > 1)
    matches = [(f, m) for f in failing for m in f["ii"]["same_reply_in_other_runs"]]
    same_req = sum(1 for f, m in matches if f["request_sha256"] == m["request_sha256_io"])
    pooled = reqs["pooled"]
    served = len(audit["entries_without_calls_line"])
    keys = "; ".join(audit["runs_by_entry_key_set"])
    return (
        f"Tested: {tested} non-superseded runs with a planner entry ({no_entry} further runs have no planner entry, "
        f"{no_entry_rule1} of them hit rule 1, and have no planner reply to test). Runs whose planner entry has no "
        f"calls.jsonl line with its seq: {no_call}. Runs whose planner call shares a provider request_id with a "
        f"planner call of another run (check iii): {iii}. In all {audit['entries']} model-io-cache entries of the "
        f"{audit['runs']} run directories (every role), entries without a calls.jsonl line of the same seq: "
        f"{served}; entries recording other than one provider call (cost.calls != 1): "
        f"{len(audit['cost_calls_not_1'])}; fields held: {keys}, none of which names another run. So no run was "
        f"served another run's cached reply: every planner reply came from its own provider call. But "
        f"{len(live_fail)} non-superseded runs, in {len(groups)} groups of byte-identical replies ({cross} of the "
        f"groups spanning two batches), fail checks (i) and (ii): the planner reply has the same sha256 as another "
        f"run's planner reply (and planner cache entry), although the two came from separate provider calls with "
        f"different request_ids; in {same_req} of the {len(matches)} matches the two planner requests had the "
        f"same request hash (the others pair a first planner turn with a repair turn). {len(only_i)} runs fail "
        f"(i) alone. 'Independent generations' therefore holds for {by_batch_total(by_batch, 'independent')} of "
        f"the {by_batch_total(by_batch, 'runs')} non-superseded runs and does not hold for these {len(live_fail)}: "
        f"under RULES.md section 4 they are not counted as independent samples and the headline (independent-only) "
        f"rates leave them out; both runs of an identical pair are left out, since each fails the check. For "
        f"information: within one wording the first planner request has a single request hash in "
        f"{pooled['of_which_one_first_request_hash']} of the {pooled['wordings_with_2_or_more_runs']} pooled "
        f"wordings with two or more runs, and the planner replies are all distinct in "
        f"{pooled['of_which_all_replies_distinct']} of them.")


def by_batch_total(by_batch: Mapping, key: str) -> int:
    return sum(v[key] for v in by_batch.values())


def _identical_groups(failing: Sequence[Mapping]) -> list[list[str]]:
    """Connected groups of runs linked by a (i) or (ii) match."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in failing:
        me = f"{f['batch']}/{f['run_id']}"
        find(me)
        for m in f["i"]["same_raw_in_other_runs"] + f["ii"]["same_reply_in_other_runs"]:
            parent[find(me)] = find(f"{m['batch']}/{m['run_id']}")
    groups: dict[str, list[str]] = {}
    for x in parent:
        groups.setdefault(find(x), []).append(x)
    return sorted(sorted(g) for g in groups.values() if len(g) > 1)


def build(census: Mapping, inputs: Sequence[Mapping], *, census_sha256: str, rules_sha256: str) -> dict:
    """recurrence.json from census.json (parsed) and the per-run planner hashes."""
    check_inputs(census, inputs)
    results = independence_check(census, inputs)
    rows_by_key = {_key(r): r for r in census["rows"]}
    independent = {k: r["independent"] for k, r in results.items()}
    batches = [b for g in GROUPS.values() for b in g]
    by_batch = _summary(results, batches)
    failing = [r for r in results.values() if r["fails"]]
    audit = cache_audit(inputs)
    reqs = request_hashes(census, results)
    independence = {
        "rules": "RULES.md section 4 (i) the planner entry's model-io-cache entry has the same sha256(raw) as a "
                 "planner-role cache entry of another run, or has no calls.jsonl line with the same seq; (ii) the "
                 "planner reply (io.jsonl output of the planner entry) has the same sha256 as the planner reply of "
                 "another run; (iii) the provider request_id of the planner call (calls.jsonl, planner entry's seq) "
                 "equals that of a planner-role calls.jsonl line of another run (compared as sha256 of the id; raw ids are not "
                 "stored). 'Another run' is any other run "
                 "directory of the five batches (superseded ones included); a run is keyed by (batch, run_id).",
        "by_batch": by_batch,
        "all_batches": {k: sum(v[k] for v in by_batch.values()) for k in next(iter(by_batch.values()))},
        "identical_reply_groups": _identical_groups(failing),
        "failing_runs": sorted(failing, key=lambda r: (batches.index(r["batch"]), r["run_id"])),
        "conclusion": None,
        "request_hashes_within_wording": reqs,
        "cache_audit": audit,
        "inputs": {"what": "per run directory, the hashes of every planner-role line of evidence/pipeline/"
                           "{io,calls,model-io-cache}.jsonl and an audit of every cache entry (any role), read "
                           "read-only from the run directories; the rest of this file is recomputed from these and "
                           "census.json",
                   "rows": list(inputs)},
    }
    no_entry_rule1 = sum(1 for k, r in results.items() if not r["superseded"] and not r["planner_entry"]
                         and (rows_by_key[k].get("rule1") or {}).get("hit"))
    independence["conclusion"] = _conclusion(by_batch, failing, audit, reqs, no_entry_rule1)
    return {
        "schema": SCHEMA,
        "header": {
            "rules": {"file": RULES_FILE, "sha256": rules_sha256},
            "census": {"file": CENSUS_FILE, "sha256": census_sha256, "schema": census.get("schema")},
            "groups": {g: list(b) for g, b in GROUPS.items()},
            "pooled": list(POOLED),
            "notes": [
                "rates: superseded rows are left out; k/n is given over all such runs ('all') and over the runs "
                "that pass the independence check ('independent', the headline)",
                "wp6 is reported on its own and is not in 'pooled' (RULES.md section 4)",
                "wp17 = wp17_s58 + wp17_s2",
                "a run without a planner entry has no planner reply to test; it fails none of (i)-(iii) and is "
                "counted as independent",
                "a wording appears under a class only when n >= 1 for it in that batch",
                "rule4 / rule5 hit and evaluable are read from the census row's status (hit, not_hit); rules 1-3 "
                "from the row's own hit, planner_hit, reasons and only_a fields",
            ],
        },
        "independence": independence,
        "rates": rates(census, independent),
    }


# ---- output ---------------------------------------------------------------------------------------------

def dumps(doc: object) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n").encode("utf-8")


FORBIDDEN: Final = ("/mnt/", "/data/", "/home/", "scenelab")


# a raw provider request id (only its sha256 may be written)
RAW_REQUEST_ID: Final = re.compile(r"req_[0-9A-Za-z]{8,}")


def check_clean(raw: bytes) -> list[str]:
    text = raw.decode("utf-8")
    found = [term for term in FORBIDDEN if term in text.lower()]
    return found + (["raw request id"] if RAW_REQUEST_ID.search(text) else [])


def compute(root: Path, inputs: Sequence[Mapping]) -> bytes:
    census_raw = (root / CENSUS_FILE).read_bytes()
    rules_raw = (root / RULES_FILE).read_bytes()
    doc = build(json.loads(census_raw), inputs, census_sha256=hashlib.sha256(census_raw).hexdigest(),
                rules_sha256=hashlib.sha256(rules_raw).hexdigest())
    raw = dumps(doc)
    leaks = check_clean(raw)
    if leaks:
        raise RecurrenceError(f"forbidden terms in the output: {leaks}")
    return raw


def committed_inputs(root: Path) -> list[dict]:
    return json.loads((root / OUTPUT).read_bytes())["independence"]["inputs"]["rows"]


def register(root: Path, doc: Mapping) -> None:
    """Register recurrence.json in ``data/MANIFEST.json`` (``analysis.manifest.add_entry``), like export_census."""
    from analysis.export_pilot_design import REPO_SLUG
    from analysis.manifest import add_entry

    header = doc["header"]
    census_sha = header["census"]["sha256"]
    add_entry(root / "data" / "MANIFEST.json", root / OUTPUT, repo=REPO_SLUG,
              ref=("Lane D task D-2 recurrence rates and independence check, analysis/census_recurrence.py from "
                   f"data/v4/census/census.json sha256 {census_sha}"),
              original_path=("made by analysis/census_recurrence.py from data/v4/census/census.json and per-run "
                             "planner hashes of the census run directories"),
              extra={"exporter": "analysis/census_recurrence.py", "census_sha256": census_sha,
                     "rules_sha256": header["rules"]["sha256"]})


def main(argv: list[str] | None = None) -> int:
    from analysis import export_census as E

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=E.REPO_ROOT)
    for key, default in E.ROOTS_DEFAULT.items():
        parser.add_argument(f"--{key.replace('_', '-')}", dest=key, type=Path, default=default)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    parser.add_argument("--from-committed-inputs", action="store_true",
                        help="take the per-run planner hashes from the committed recurrence.json instead of the "
                             "run directories")
    args = parser.parse_args(argv)
    roots = {k: getattr(args, k) for k in E.ROOTS_DEFAULT}
    try:
        inputs = committed_inputs(args.root) if args.from_committed_inputs else read_inputs(args.root, roots)
        raw = compute(args.root, inputs)
    except (RecurrenceError, OSError, ValueError, KeyError) as error:
        print(f"census_recurrence: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT
    if args.check:
        try:
            committed = out.read_bytes()
        except OSError as error:
            print(f"census_recurrence: {error}", file=sys.stderr)
            return 1
        if committed != raw:
            print("census_recurrence: --check: the recomputed file differs from the committed one", file=sys.stderr)
            return 1
        print("census_recurrence: --check: 0 differences")
        return 0
    out.write_bytes(raw)
    doc = json.loads(raw)
    register(args.root, doc)
    ind = doc["independence"]
    print("independence:", json.dumps(ind["all_batches"]))
    for name in ("rule1", "rule2_any_role", "rule2_planner", "rule3", "rule4", "rule5"):
        p = doc["rates"][name]["pooled"]
        print(f"{name}: pooled {p['total']['independent']} (all {p['total']['all']}), wordings k>=1 "
              f"{p['wordings_with_k_ge_1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
