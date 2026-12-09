"""WP17 (v4-2: site tasks s5 and s8, wordings W4-W10) scored by eval_v4 v1.2 (A21, PM R248; not registered):
``review_v1.json`` key ``wp17_eval_v4``, table T.

The import is ``data/v4/wp17_eval_v4/`` (``analysis/export_wp17_eval_v4.py``: Lane D's per-run results through a field
whitelist; the wordings are sealed). The runs and their verify_v3 verdicts are table N's (``data/v4/wp17_s58``, read
through ``analysis.wp17.check_rows``). The definitions below were written into the Lane A ledger at
``DEFINITIONS_FIXED_AT``, before anyone in Lane A looked at a per-run eval_v4 WP17 result, approved by PM R248, and
are applied as written:

1. **Unit**: the run (one seed's compile, R2-7), as in table N. A run's eval_v4 verdict = the ``overall`` of its role
   ``selected`` row; with no selected row, the last hazard execution row (eval_v4's role ``final``); with neither, the
   run is "unscored", reported apart. The unscored runs must be exactly table N's 3 ``MODEL_REFUSAL`` runs, else
   ``Wp17EvalV4Error`` (PM R248 item 3: no table).
2. **Counts**: k = runs with overall ``pass``; n = runs with overall ``pass`` or ``fail``; every other value counted
   per value, not in n. Overall, per capability, per wording (task id), per seed. Wilson intervals only for overall
   and per capability (table N's convention and helper).
3. **Agreement with verify_v3**: rows = the run's verify_v3 verdict as table N reads it (``analysis.wp17.run_class``:
   pass = the run passed), which must equal eval_v4's ``v3_run_status`` of the row (``passed`` / ``failed``), else
   ``Wp17EvalV4Error``; columns = eval_v4 ``overall``. One matrix overall and one per capability; beside it eval_v4's
   own ``adjudication.status`` counts of the same rows.
4. **Where eval_v4 fails**: for the rows of item 1, the counts of the layer verdicts (``layers.*``) and of the scene /
   execution statuses, the execution outcome code and the safety grade, and the failed check ids and failed safety
   rule ids (ids only: occurrences and runs), per capability.
5. **gen0** (the first executed candidate): a descriptive side column only, the same k/n, labelled "first
   candidate", beside table N's first-round passes; no test between gen0 and selected.
6. No comparison with W1-W3 or between wordings; no tests, no ranking (U63). WP17 is not part of WP3's confusion
   matrix. No paper macros. The s2 note and the "not registered" note cite WP17-wordings DEVIATIONS D3 (PM R251,
   U95: s2 W4-W10 not run; the registration fixes no reading for WP17), pinned by prefix in the import.

Lists for the PM (not decided here): the runs where eval_v4 and verify_v3 disagree, per capability, with the failed
layers, check ids and rule ids; any ``overall`` value outside pass / fail; anything that does not fit the definitions
(``not_fitting``: e.g. a selected row whose execution index is not table N's selection, a gen0 row whose index is not
0). The edge-gap numbers the import carries (controller addition) are used by nothing here.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.site import SEEDS, SITE_TASKS
from analysis.wp17 import CAPABILITIES, DECLINED, PASS, TASK_IDS, Wp17Error, _ci, check_rows, run_class
from analysis.wp17 import PROVENANCE_FILE as A7_PROVENANCE
from analysis.wp17 import RUNS_FILE as A7_RUNS

LABEL: Final = "not registered"
APPROVAL: Final = "PM R248"
DEFINITIONS_FIXED_AT: Final = "2026-11-15 06:58 +1100"
IMPORT_DIR: Final = "data/v4/wp17_eval_v4"
RESULTS_SCHEMA: Final = "isarc27-wp17-eval-v4-results/v1"
PROVENANCE_SCHEMA: Final = "isarc27-wp17-eval-v4-provenance/v1"
EVAL_V4_VERSION: Final = "1.2.0"
EVAL_V4_SOURCE_SHA256: Final = "8a60d79aae766f42b185e4b7aa2c96bce2b5d295cfc1ca071d5da1d66ac2daba"
SECTION: Final = "T"  # S is A20's (not on this base; S is free here, T is used as the brief says)
VERDICT_ROLES: Final = ("selected", "final")  # in this order (definition 1)
GEN0: Final = "gen0"
PASS_VALUE, FAIL_VALUE = "pass", "fail"
V3_NAMES: Final = {"passed": "PASS", "failed": "FAIL"}
V3_ROWS: Final = ("PASS", "FAIL")
OVERALL_COLUMNS: Final = (PASS_VALUE, FAIL_VALUE)
LAYERS: Final = ("scene", "execution", "safety")
UNSCORED: Final = "unscored"
# what Lane A had seen before writing the definitions (PM R248 item 1); checked against the import's counts
SEEN_COUNTS: Final = {"results": 78, "overall": {"fail": 38, "pass": 40}, "scene": {"fail": 38, "ok": 40},
                      "adjudication": {"confirmed": 40, "contradicted": 38}}
DEVIATIONS_SHA256: Final = "b3119b02140a52a3117f70f0e133a8c697b3b4db49840a9bd4fa86f0f0da7f87"  # prefix through D3
DEVIATIONS_REF: Final = "WP17-wordings DEVIATIONS D3"
SEEN_NOTE: Final = (
    f"This reading is not registered (the registration fixes no reading for WP17, {DEVIATIONS_REF}); it was written on 2026-11-15 before any per-run result was looked at; before "
    "writing it Lane A had seen only run_manifest.json's aggregate `counts` (of 78 results: overall pass 40 / fail "
    "38, scene ok 40 / fail 38, adjudication confirmed 40 / contradicted 38), the run file name form, the 3 unscored "
    "run ids with their reason, and one run JSON's key names")
# A37 fix round 1 (M-7): D4 withdrew D3's cut and the 21 runs were run (table W); this table's DEVIATIONS pin stays D3's
S2_NOTE: Final = (f"WP17 s2 (wordings W4-W10, 21 registered runs) was cut by D3 ({DEVIATIONS_REF}), then run after D4 "
                  "withdrew the cut (table W; not in this table).")
SHEETS_NOTE: Final = ("the v1.2 constraint sheets of the 14 WP17 task ids (drafted by Lane D, derivation checked by "
                      "Lane G, text and spans checked by Lane H)")
SCOPE_NOTE: Final = ("descriptive counts only: no comparison with W1-W3 or between wordings, no tests, no ranking "
                     "(U63); WP17 is not part of WP3's confusion matrix")


class Wp17EvalV4Error(ValueError):
    """The import does not fit the fixed definitions, or it disagrees with table N."""


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Wp17EvalV4Error(f"cannot read {path.name}: {type(error).__name__}") from None


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------- definition 1: the row of a run ----------


def verdict_row(rows: Sequence[Mapping]) -> Mapping | None:
    """The row whose ``overall`` is the run's eval_v4 verdict: its ``selected`` row, else its ``final`` row (the last
    hazard execution), else None (unscored). Two rows of the chosen role are refused."""
    for role in VERDICT_ROLES:
        mine = [r for r in rows if r["role"] == role]
        if len(mine) > 1:
            raise Wp17EvalV4Error(f"run {rows[0]['run_id']}: {len(mine)} {role} rows")
        if mine:
            return mine[0]
    return None


def gen0_row(rows: Sequence[Mapping]) -> Mapping | None:
    mine = [r for r in rows if r["role"] == GEN0]
    if len(mine) > 1:
        raise Wp17EvalV4Error(f"run {rows[0]['run_id']}: {len(mine)} gen0 rows")
    return mine[0] if mine else None


# ---------- definition 2: counts ----------


def kn(values: Sequence[str]) -> dict:
    """k (``pass``), n (``pass`` or ``fail``) and every other value counted apart (sorted)."""
    return {"k": sum(v == PASS_VALUE for v in values), "n": sum(v in OVERALL_COLUMNS for v in values),
            "others": dict(sorted(Counter(v for v in values if v not in OVERALL_COLUMNS).items()))}


def _group(runs: Sequence[Mapping], *, wilson: bool) -> dict:
    """Counts of a group of runs (each with ``verdict``, ``gen0``, ``table_n``)."""
    scored = [r for r in runs if r["verdict"] is not None]
    out = {
        "runs": len(runs), "scored": len(scored), "unscored": len(runs) - len(scored),
        "eval_v4": kn([r["verdict"]["overall"] for r in scored]),
        "first_candidate": kn([r["gen0"]["overall"] for r in runs if r["gen0"] is not None]),
        "table_n": {"pass": sum(r["table_n"] == PASS for r in runs),
                    "first_round": sum(r["first_round"] for r in runs), "n": len(runs)},
    }
    if wilson:
        k, n = out["eval_v4"]["k"], out["eval_v4"]["n"]
        out["eval_v4"]["ci"] = _ci(k, n) if n else None
    return out


# ---------- definition 3: agreement ----------


def matrix(pairs: Sequence[tuple[str, str]], rows: Sequence[str], columns: Sequence[str]) -> dict:
    """Cells counting (row, column) pairs; values outside ``rows`` / ``columns`` are added after them, sorted."""
    row_names = list(rows) + sorted({r for r, _ in pairs} - set(rows))
    col_names = list(columns) + sorted({c for _, c in pairs} - set(columns))
    count = Counter(pairs)
    return {"rows": row_names, "columns": col_names,
            "cells": [[count[(r, c)] for c in col_names] for r in row_names], "total": len(pairs)}


def _v3(run: Mapping) -> str:
    """verify_v3's verdict as table N reads it, checked against eval_v4's ``v3_run_status`` of each row read."""
    ours = "PASS" if run["table_n"] == PASS else "FAIL"
    for row in (run["verdict"], run["gen0"]):
        if row is not None and V3_NAMES.get(row["v3_run_status"]) != ours:
            raise Wp17EvalV4Error(f"run {run['run_id']} ({row['role']}): eval_v4's v3_run_status does not match "
                                  "table N's verdict (definition 3: stop)")
    return ours


def _agreement(runs: Sequence[Mapping]) -> dict:
    scored = [r for r in runs if r["verdict"] is not None]
    return {
        "matrix": matrix([(_v3(r), r["verdict"]["overall"]) for r in scored], V3_ROWS, OVERALL_COLUMNS),
        "adjudication": dict(sorted(Counter(r["verdict"]["adjudication_status"] for r in scored).items())),
    }


# ---------- definition 4: where eval_v4 fails ----------


def _histogram(rows: Sequence[Mapping], key: str) -> dict:
    occurrences = Counter(i for r in rows for i in r[key])
    runs = Counter(i for r in rows for i in set(r[key]))
    return {i: {"occurrences": occurrences[i], "runs": runs[i]} for i in sorted(occurrences)}


def _count(rows: Sequence[Mapping], key: str) -> dict:
    return dict(sorted(Counter("none" if r[key] is None else str(r[key]) for r in rows).items()))


def _where(runs: Sequence[Mapping]) -> dict:
    rows = [r["verdict"] for r in runs if r["verdict"] is not None]
    return {
        "rows": len(rows),
        "layers": {k: _count(rows, f"layer_{k}") for k in LAYERS},
        "scene_status": _count(rows, "scene_status"),
        "execution_status": _count(rows, "execution_status"),
        "execution_outcome_code": _count(rows, "execution_outcome_code"),
        "safety_grade": _count(rows, "safety_grade"),
        "failed_check_ids": _histogram(rows, "failed_check_ids"),
        "failed_rule_ids": _histogram(rows, "safety_failed_rule_ids"),
    }


# ---------- the section ----------


def _check_import(results: Mapping, provenance: Mapping, a7_runs_sha: str) -> list[dict]:
    if results.get("schema") != RESULTS_SCHEMA or provenance.get("schema") != PROVENANCE_SCHEMA:
        raise Wp17EvalV4Error("wp17_eval_v4 files: unknown schema")
    if (provenance["eval_v4_version"], provenance["eval_v4_source_sha256"]) != (EVAL_V4_VERSION,
                                                                                EVAL_V4_SOURCE_SHA256):
        raise Wp17EvalV4Error("wp17_eval_v4: not eval_v4 1.2.0 with the pinned source sha256")
    dev = provenance["deviations"]
    if (dev["sha256"], dev["through"]) != (DEVIATIONS_SHA256, "D3"):
        raise Wp17EvalV4Error("wp17_eval_v4: WP17-wordings-DEVIATIONS.md is not pinned through D3")
    if provenance["wp17_s58_runs_sha256"] != a7_runs_sha:
        raise Wp17EvalV4Error("wp17_eval_v4: imported against another data/v4/wp17_s58/runs.json")
    c = provenance["counts"]
    seen = {"results": c["files"], **{k: c[k] for k in ("overall", "scene", "adjudication")}}
    if seen != SEEN_COUNTS:
        raise Wp17EvalV4Error("wp17_eval_v4: the counts are not the ones PM R248 item 1 says Lane A had seen")
    rows = list(results["results"])
    if len(rows) != c["files"] or len({(r["run_id"], r["role"]) for r in rows}) != len(rows):
        raise Wp17EvalV4Error("wp17_eval_v4: rows are not one per (run_id, role)")
    return rows


def wp17_eval_v4_summary(data: Path) -> dict:
    """``review_v1.json`` key ``wp17_eval_v4`` from the import and table N's files under ``data``."""
    root = data.parent
    results = _read_json(root / IMPORT_DIR / "results.json")
    provenance = _read_json(root / IMPORT_DIR / "provenance.json")
    a7_runs, a7_prov = _read_json(root / A7_RUNS), _read_json(root / A7_PROVENANCE)
    try:
        return summarise(results, provenance, a7_runs, a7_prov, _sha256_file(root / A7_RUNS),
                         sources={"results_sha256": _sha256_file(root / IMPORT_DIR / "results.json"),
                                  "provenance_sha256": _sha256_file(root / IMPORT_DIR / "provenance.json")})
    except Wp17Error as error:
        raise Wp17EvalV4Error(f"table N's files: {error}") from None
    except (KeyError, TypeError, IndexError) as error:
        raise Wp17EvalV4Error(f"malformed wp17_eval_v4 files ({type(error).__name__}: {error})") from None


def summarise(results: Mapping, provenance: Mapping, a7_runs: Mapping, a7_prov: Mapping, a7_runs_sha: str,
              sources: Mapping[str, str]) -> dict:
    rows = _check_import(results, provenance, a7_runs_sha)
    table_n = sorted(check_rows(a7_runs, a7_prov), key=lambda r: (TASK_IDS.index(r["task_id"]), r["seed"]))
    by_run: dict[str, list[Mapping]] = {}
    for r in rows:
        by_run.setdefault(r["run_id"], []).append(r)
    known = {r["run_id"] for r in table_n}
    if set(by_run) - known:
        raise Wp17EvalV4Error(f"wp17_eval_v4: {len(set(by_run) - known)} runs that are not table N's")
    runs, not_fitting = [], []
    for t in table_n:
        mine = by_run.get(t["run_id"], [])
        if any(r["task_id"] != t["task_id"] for r in mine):
            raise Wp17EvalV4Error(f"run {t['run_id']}: task_id differs from table N's")
        verdict, gen0 = (verdict_row(mine), gen0_row(mine)) if mine else (None, None)
        sel = t["selection"]
        run = {"run_id": t["run_id"], "task_id": t["task_id"], "capability": t["capability"], "seed": t["seed"],
               "table_n": run_class(t), "first_round": sel is not None and sel["execution_index"] == 0
               and run_class(t) == PASS, "verdict": verdict, "gen0": gen0}
        if verdict is not None and verdict["role"] == "selected" and (sel is None or verdict["exec_index"]
                                                                       != sel["execution_index"]):
            not_fitting.append({"run_id": t["run_id"], "what": "selected row index is not table N's selection"})
        if verdict is not None and verdict["role"] != "selected":
            not_fitting.append({"run_id": t["run_id"], "what": f"no selected row; the {verdict['role']} row is used"})
        if gen0 is not None and gen0["exec_index"] != 0:
            not_fitting.append({"run_id": t["run_id"], "what": "gen0 row index is not 0"})
        if verdict is not None and gen0 is None:
            not_fitting.append({"run_id": t["run_id"], "what": "no gen0 row"})
        runs.append(run)

    unscored = sorted(r["run_id"] for r in runs if r["verdict"] is None)
    declined = sorted(r["run_id"] for r in runs if r["table_n"] == DECLINED)
    if unscored != declined:
        raise Wp17EvalV4Error("the unscored runs are not exactly table N's MODEL_REFUSAL runs (PM R248 item 3: stop, "
                              "no table)")
    if unscored != sorted(u["run_id"] for u in provenance["unscored"]):
        raise Wp17EvalV4Error("the unscored runs are not the import's unscored list")
    caps = {str(c): [r for r in runs if r["capability"] == c] for c in CAPABILITIES}

    disagree = {}
    for cap, mine in caps.items():
        disagree[cap] = [
            {"run_id": r["run_id"], "task_id": r["task_id"], "seed": r["seed"], "verify_v3": _v3(r),
             "eval_v4": r["verdict"]["overall"],
             "failed_layers": [k for k in LAYERS if r["verdict"][f"layer_{k}"] == FAIL_VALUE],
             "failed_check_ids": sorted(set(r["verdict"]["failed_check_ids"])),
             "failed_rule_ids": sorted(set(r["verdict"]["safety_failed_rule_ids"]))}
            for r in mine if r["verdict"] is not None
            and {"PASS": PASS_VALUE, "FAIL": FAIL_VALUE}[_v3(r)] != r["verdict"]["overall"]]
    other_overall = [{"run_id": row["run_id"], "role": row["role"], "overall": row["overall"]}
                     for row in sorted(rows, key=lambda r: (r["run_id"], r["role"]))
                     if row["overall"] not in OVERALL_COLUMNS]
    same_execution = sum(r["verdict"] is not None and r["gen0"] is not None
                         and r["verdict"]["exec_index"] == r["gen0"]["exec_index"] for r in runs)
    return {
        "label": LABEL,
        "approval": APPROVAL,
        "definitions_fixed_at": DEFINITIONS_FIXED_AT,
        "seen_note": SEEN_NOTE,
        "s2_note": S2_NOTE,
        "scope_note": SCOPE_NOTE,
        "sheets_note": SHEETS_NOTE,
        "table": SECTION,
        "scoring": {"eval_v4_version": provenance["eval_v4_version"],
                    "eval_v4_source_sha256": provenance["eval_v4_source_sha256"],
                    "constraint_sheets": dict(provenance["constraint_sheets"])},
        "unscored_runs": [{"run_id": u["run_id"], "reason": u["reason"],
                      "table_n_outcome": next(t["outcome_code"] for t in table_n if t["run_id"] == u["run_id"])}
                     for u in provenance["unscored"]],
        "verdict_roles": dict(sorted(Counter(r["verdict"]["role"] for r in runs if r["verdict"]).items())),
        "selected_is_gen0_execution": same_execution,
        **_group(runs, wilson=True),
        "by_capability": {c: {"name": SITE_TASKS[int(c)], **_group(mine, wilson=True)} for c, mine in caps.items()},
        "by_wording": {
            task: {"capability": int(task.split("-")[1][1:]),
                   **_group([r for r in runs if r["task_id"] == task], wilson=False),
                   "by_seed": {str(r["seed"]): UNSCORED if r["verdict"] is None else r["verdict"]["overall"]
                               for r in runs if r["task_id"] == task}}
            for task in TASK_IDS},
        "by_seed": {str(s): {**_group([r for r in runs if r["seed"] == s], wilson=False),
                             "by_capability": {c: kn([r["verdict"]["overall"] for r in mine
                                                      if r["seed"] == s and r["verdict"] is not None])
                                               for c, mine in caps.items()}}
                    for s in SEEDS},
        "agreement": {"all": _agreement(runs), **{c: _agreement(mine) for c, mine in caps.items()}},
        "where_eval_v4_fails": {c: _where(mine) for c, mine in caps.items()},
        "pm_lists": {"disagreements": disagree, "other_overall_values": other_overall, "not_fitting": not_fitting},
        "sources": {**sources, "wp17_s58_runs_sha256": a7_runs_sha,
                    "runs_sha256sums": provenance["pins"]["runs_sha256sums"],
                    "run_manifest_sha256": provenance["pins"]["run_manifest"],
                    "deviations": dict(provenance["deviations"])},
    }


# ---------- Markdown (table T) ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _kn(d: Mapping) -> str:
    return f"{d['k']}/{d['n']}"


def _others(d: Mapping) -> str:
    return ", ".join(f"{k} {v}" for k, v in d["others"].items()) or "---"


def _ci_text(d: Mapping) -> str:
    ci = d.get("ci")
    return "---" if not ci else f"[{ci[0]:.2f}, {ci[1]:.2f}]"


def _counts(d: Mapping) -> str:
    return ", ".join(f"{k} {v}" for k, v in d.items()) or "---"


def _matrix_md(m: Mapping) -> list[str]:
    return _md(["verify_v3 (table N) \\ eval_v4 overall", *m["columns"], "Total"],
               [[r, *cells, sum(cells)] for r, cells in zip(m["rows"], m["cells"])]
               + [["Total", *(sum(col) for col in zip(*m["cells"])), m["total"]]])


def _list(items: Sequence[str]) -> str:
    return ", ".join(items) or "none"


def wp17_eval_v4_tables_md(doc: Mapping) -> list[str]:
    """Section T: WP17 scored by eval_v4 v1.2 (not registered)."""
    sc = doc["scoring"]
    caps = doc["by_capability"]
    unscored = "; ".join(f"{u['run_id']} ({u['reason']}; table N {u['table_n_outcome']})" for u in doc["unscored_runs"])
    out = ["", f"## {doc['table']}. WP17 (s5, s8; wordings W4-W10) scored by eval_v4 v1.2 ({doc['label']})", "",
           f"{doc['seen_note']}. The definitions were fixed in the Lane A ledger at {doc['definitions_fixed_at']} and "
           f"approved by {doc['approval']}. Scoring: eval_v4 v{sc['eval_v4_version']} (source sha256 "
           f"{sc['eval_v4_source_sha256'][:8]}...) with {doc['sheets_note']}; eval_v4 read the raw records directly "
           "(no SCORING-CONTRACT). Unit: the run (one seed's compile), as in table N. A run's eval_v4 verdict is the "
           "`overall` of its `selected` row (no selected row: the last hazard execution row; neither: unscored, "
           "reported apart). k = runs with overall `pass`, n = runs with `pass` or `fail`; other values are counted "
           "apart, not in n. Wilson intervals (95%) only overall and per capability, as in table N. First candidate: "
           "the `overall` of the gen0 row (the first executed candidate), a descriptive side column with table N's "
           f"first-round passes beside it; no test between the two. {doc['scope_note'][0].upper()}"
           f"{doc['scope_note'][1:]}. {doc['s2_note']}", "",
           f"Unscored ({len(doc['unscored_runs'])}): "
           f"{unscored}. Rows used: {_counts(doc['verdict_roles'])}; in {doc['selected_is_gen0_execution']} of the "
           f"{doc['scored']} scored runs the selected row is the same execution as the gen0 row.", ""]
    groups = [("All", doc), *((f"{c} {d['name']}", d) for c, d in caps.items())]
    out += _md(["Group", "Runs", "Scored", "Unscored", "eval_v4 pass k/n", "Wilson", "Other values",
                "First candidate k/n", "Table N: pass", "Table N: first round"],
               [[name, d["runs"], d["scored"], d["unscored"], _kn(d["eval_v4"]), _ci_text(d["eval_v4"]),
                 _others(d["eval_v4"]), _kn(d["first_candidate"]), f"{d['table_n']['pass']}/{d['table_n']['n']}",
                 f"{d['table_n']['first_round']}/{d['table_n']['n']}"] for name, d in groups])
    out += ["", "Per wording (design order; no comparison between wordings):", ""]
    seeds = [str(s) for s in SEEDS]
    out += _md(["Task id", "Capability", "Runs", "Scored", "eval_v4 pass k/n", "Other values",
                "First candidate k/n", *(f"Seed {s}" for s in seeds)],
               [[t, d["capability"], d["runs"], d["scored"], _kn(d["eval_v4"]), _others(d["eval_v4"]),
                 _kn(d["first_candidate"]), *(d["by_seed"].get(s, "---") for s in seeds)]
                for t, d in doc["by_wording"].items()])
    out += ["", "Per seed:", ""]
    out += _md(["Seed", "Runs", "Scored", "eval_v4 pass k/n", "Other values", *(f"{c}: k/n" for c in caps),
                "First candidate k/n"],
               [[s, d["runs"], d["scored"], _kn(d["eval_v4"]), _others(d["eval_v4"]),
                 *(_kn(d["by_capability"][c]) for c in caps), _kn(d["first_candidate"])]
                for s, d in doc["by_seed"].items()])
    out += ["", "Agreement with verify_v3, scored runs: rows = the run's verify_v3 verdict as table N reads it (the "
            "run passed = PASS), equal to eval_v4's `v3_run_status` of the row; columns = eval_v4 `overall`; cells = "
            "runs. Beside it eval_v4's own `adjudication.status` of the same rows.", ""]
    for key, name in (("all", "All"), *((c, f"{c} {d['name']}") for c, d in caps.items())):
        a = doc["agreement"][key]
        out += [f"{name}:", ""] + _matrix_md(a["matrix"]) + ["", f"adjudication.status: {_counts(a['adjudication'])}.",
                                                              ""]
    out += ["Where eval_v4 fails, per capability (the rows of the verdict, all scored runs): the layer verdicts, the "
            "scene and execution statuses, the execution outcome code and the safety grade.", ""]
    where = doc["where_eval_v4_fails"]
    fields = [*((f"layers.{k}", lambda w, k=k: w["layers"][k]) for k in LAYERS),
              ("scene.status", lambda w: w["scene_status"]), ("execution_layer.status", lambda w: w["execution_status"]),
              ("execution_layer.outcome_code", lambda w: w["execution_outcome_code"]),
              ("safety.grade", lambda w: w["safety_grade"])]
    out += _md(["Field", *(f"{c} {caps[c]['name']}" for c in where)],
               [[name, *(_counts(get(w)) for w in where.values())] for name, get in fields])
    for key, title in (("failed_check_ids", "Failed check ids (`failed_checks`)"),
                       ("failed_rule_ids", "Failed safety rule ids (`safety.failed_rules`)")):
        ids = sorted({i for w in where.values() for i in w[key]})
        out += ["", f"{title}, per capability: occurrences / runs (ids only).", ""]
        out += _md(["Id", *(f"{c}" for c in where)],
                   [[i, *(f"{w[key][i]['occurrences']} / {w[key][i]['runs']}" if i in w[key] else "---"
                          for w in where.values())] for i in ids] or [["none", *("---" for _ in where)]])
    pm = doc["pm_lists"]
    out += ["", "Lists for the PM (not decided here):", ""]
    for cap, items in pm["disagreements"].items():
        out += [f"- eval_v4 and verify_v3 disagree, {cap} {caps[cap]['name']} ({len(items)}): "
                + ("; ".join(f"{d['run_id']} ({d['task_id']}, seed {d['seed']}): verify_v3 {d['verify_v3']}, "
                             f"eval_v4 {d['eval_v4']}, failed layers {_list(d['failed_layers'])}, check ids "
                             f"{_list(d['failed_check_ids'])}, rule ids {_list(d['failed_rule_ids'])}" for d in items)
                   or "none") + "."]
    out += ["- `overall` values outside pass / fail: " + (
        "; ".join(f"{o['run_id']} {o['role']} {o['overall']}" for o in pm["other_overall_values"]) or "none") + ".",
            "- Not fitting the definitions: " + (
        "; ".join(f"{n['run_id']}: {n['what']}" for n in pm["not_fitting"]) or "none") + ".", ""]
    src = doc["sources"]
    out += ["Sources (sha256):", "", f"- `{IMPORT_DIR}/results.json`: {src['results_sha256']}",
            f"- `{IMPORT_DIR}/provenance.json`: {src['provenance_sha256']}",
            f"- `{A7_RUNS}` (table N): {src['wp17_s58_runs_sha256']}",
            f"- Lane D's RUNS.SHA256SUMS: {src['runs_sha256sums']}; run_manifest.json: {src['run_manifest_sha256']}",
            f"- `{src['deviations']['file']}` (registered, append-only): pinned by prefix through "
            f"{src['deviations']['through']} ({src['deviations']['bytes']} bytes, {src['deviations']['sha256']}); "
            f"whole file at export {src['deviations']['sha256_at_export']}"]
    return out
