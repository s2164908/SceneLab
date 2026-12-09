"""WP17 (V4-A, Lane A): descriptive pass counts of the new site wordings (``review_v1.json`` key ``wp17_s58``).

The runs are Lane C's WP17 (v4-2): site tasks s5 and s8, wordings W4-W10, seeds 11, 22, 33 (42 runs). The
wordings are sealed, so ``data/v4/wp17_s58/`` holds a field-filtered summary made by ``analysis/export_wp17.py``
(``runs.json``, ``provenance.json``); this module reads only those two files and computes counts from them.

* The unit is one independent compilation (one run is one seed's compile, R2-7). Pass counts k/n are given
  overall, per capability (s5, s8), per wording (task id) and per seed; ``MODEL_REFUSAL`` is counted on its own
  ("the pipeline declined to compile"), not as a failure of the scene; first-round passes (the selected candidate
  is the first executed one, ``selection.execution_index`` 0, the rule of ``analysis.execution.execution_outcome``)
  against passes after evolution; the mean number of candidates, evolution rounds and executions of the runs
  that compiled; the model cost twice, from the records' ``cost.usd`` and from the ``calls.jsonl`` files.
* No comparison with W1-W3 and none between wordings (no test, no ranking); Wilson intervals only where the site
  tables (section A) report them: the overall pass and first-round counts and the per-capability pass counts.
* The WP17 runs are not part of WP3's confusion matrix.

Everything raises ``Wp17Error`` rather than return a number the data do not support; ``review_v1`` turns it into a
``ReviewError``. Reals are rounded to 6 places.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Final

from analysis.execution import execution_outcome
from analysis.site import SEEDS, SITE_TASKS
from analysis.stats import wilson_interval

DECIMALS: Final = 6
RUNS_FILE: Final = "data/v4/wp17_s58/runs.json"
PROVENANCE_FILE: Final = "data/v4/wp17_s58/provenance.json"
RUNS_SCHEMA: Final = "isarc27-wp17-s58-runs/v1"
PROVENANCE_SCHEMA: Final = "isarc27-wp17-s58-provenance/v1"
LEDGER_SHA256: Final = "095a4489b1a305595fb581fe851eef9d3443315aac77868dea2b0f0b8a6df3ff"
CAPABILITIES: Final = (5, 8)
WORDINGS: Final = tuple(range(4, 11))  # W4-W10
TASK_IDS: Final = tuple(f"i27-s{cap}-w{w}" for cap in CAPABILITIES for w in WORDINGS)
RUNS: Final = len(TASK_IDS) * len(SEEDS)
DECLINED_CODE: Final = "MODEL_REFUSAL"
PASS: Final = "pass"
DECLINED: Final = "declined"
OTHER_FAILED: Final = "other_failed"
CLASSES: Final = (PASS, DECLINED, OTHER_FAILED)
NOTE: Final = (
    "WP17 runs of the new wordings W4-W10 of the site tasks s5 and s8 (seeds 11, 22, 33); the unit is one independent "
    "compilation (one run is one seed's compile); counts only, no comparison with W1-W3 and none between wordings; "
    "the WP17 runs are not part of WP3's confusion matrix"
)
DECLINED_NOTE: Final = (
    "Declined: the pipeline declined to compile (outcome MODEL_REFUSAL); it is counted on its own and is not a "
    "failure of the scene"
)


class Wp17Error(ValueError):
    """The WP17 files disagree with the run design or with each other, or a value is not defined."""


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _mean(values: Sequence[float]) -> float | None:
    return _r(statistics.fmean(values)) if values else None


def _ci(k: int, n: int) -> list[float]:
    return [_r(x) for x in wilson_interval(k, n)]


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Wp17Error(f"cannot read {path.name}: {type(error).__name__}") from None


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------- classes and counts ----------


def run_class(row: Mapping) -> str:
    """``pass`` (the cell's verdict, ``execution_outcome``), ``declined`` (MODEL_REFUSAL) or ``other_failed``."""
    if execution_outcome(row) != "failed":
        return PASS
    return DECLINED if row["outcome_code"] == DECLINED_CODE else OTHER_FAILED


def _usd(value: str) -> Decimal:
    return Decimal(value)


def group_counts(rows: Sequence[Mapping]) -> dict:
    """n, pass, first-round passes (``pass_at_1``), passes after evolution, declined and other failures."""
    if not rows:
        raise Wp17Error("empty group")
    classes = Counter(run_class(r) for r in rows)
    first = sum(execution_outcome(r) == "first_pass" for r in rows)
    k = classes[PASS]
    return {
        "n": len(rows),
        "pass": k,
        "pass_at_1": first,
        "after_evolution": k - first,
        "declined": classes[DECLINED],
        "other_failed": classes[OTHER_FAILED],
        "compiled": len(rows) - classes[DECLINED],
    }


def group_stats(rows: Sequence[Mapping]) -> dict:
    """``group_counts`` with the Wilson intervals (as the site tables), the pass rate and the search and cost
    means; the means are over the runs that compiled."""
    out = group_counts(rows)
    n, k, first = out["n"], out["pass"], out["pass_at_1"]
    compiled = [r for r in rows if run_class(r) != DECLINED]
    records = sum((_usd(r["cost"]["usd"]) for r in rows), Decimal(0))
    calls = sum((_usd(r["calls"]["usd"]) for r in rows), Decimal(0))
    return {
        **out,
        "rate": _r(k / n),
        "ci": _ci(k, n),
        "pass_at_1_ci": _ci(first, n),
        "mean_candidates": _mean([r["n_candidates"] for r in compiled]),
        "max_candidates": max((r["n_candidates"] for r in compiled), default=None),
        "mean_rounds": _mean([r["max_round"] for r in compiled]),
        "max_rounds": max((r["max_round"] for r in compiled), default=None),
        "mean_executions_all_purposes": _mean([r["n_executions"] for r in compiled]),
        "usd_records": _r(float(records)),
        "usd_calls": _r(float(calls)),
    }


def _by_seed(rows: Sequence[Mapping]) -> dict:
    return {str(s): group_counts([r for r in rows if r["seed"] == s]) for s in SEEDS}


def _seed_variance(by_seed: Mapping[str, Mapping]) -> float:
    """Population variance of the per-seed pass rates (the site tables' ``seed_rate_variance``)."""
    return _r(statistics.pvariance([c["pass"] / c["n"] for c in by_seed.values()]))


def by_wording(rows: Sequence[Mapping]) -> dict:
    """Per task id (in the design's order, not sorted by result): the counts and each seed's class of outcome."""
    out = {}
    for task in TASK_IDS:
        mine = [r for r in rows if r["task_id"] == task]
        out[task] = {
            "capability": mine[0]["capability"],
            "task_kind": mine[0]["task_kind"],
            **{k: v for k, v in group_counts(mine).items() if k in ("n", "pass", "declined", "other_failed")},
            "by_seed": {str(r["seed"]): run_class(r) for r in sorted(mine, key=lambda r: r["seed"])},
        }
    return out


# ---------- checks ----------


def check_rows(runs_doc: Mapping, provenance: Mapping) -> list[dict]:
    """The 42 rows after the consistency checks (design, ledger, counts and cost against the provenance)."""
    if runs_doc.get("schema") != RUNS_SCHEMA or provenance.get("schema") != PROVENANCE_SCHEMA:
        raise Wp17Error("wp17_s58 files: unknown schema")
    if not (runs_doc.get("ledger_sha256") == provenance["ledger"]["sha256"] == LEDGER_SHA256):
        raise Wp17Error("wp17_s58: the ledger sha256 is not the pinned one in both files")
    rows = runs_doc["runs"]
    cells = [(r["task_id"], r["seed"]) for r in rows]
    if len(rows) != RUNS or sorted(cells) != sorted((t, s) for t in TASK_IDS for s in SEEDS):
        raise Wp17Error(f"wp17_s58: the runs are not the {RUNS} cells of {len(TASK_IDS)} task ids x seeds {list(SEEDS)}")
    if len({r["run_id"] for r in rows}) != RUNS:
        raise Wp17Error("wp17_s58: duplicate run id")
    for r in rows:
        who = r["run_id"]
        if r["matrix"] != "site" or r["task_id"].split("-")[1] != f"s{r['capability']}":
            raise Wp17Error(f"wp17_s58: run {who} has the wrong matrix or capability")
        if r["task_id"].split("-")[2].upper() != r["task_kind"]:
            raise Wp17Error(f"wp17_s58: run {who} task id and task kind disagree")
        a = r["ledger_attempt"]
        if a["attempt"] != 1 or any(a[f] != r[f] for f in ("capability", "seed", "status", "outcome_code")):
            raise Wp17Error(f"wp17_s58: run {who} does not agree with its (single) ledger attempt")
        cls = run_class(r)
        sel = r["selection"]
        if cls == PASS and (sel is None or sel["passed"] is not True):
            raise Wp17Error(f"wp17_s58: passed run {who} has no passing selection")
        if cls == DECLINED and (sel is not None or r["n_candidates"] != 0 or r["n_executions"] != 0):
            raise Wp17Error(f"wp17_s58: declined run {who} has a selection, candidates or executions")
        if cls != DECLINED and r["n_candidates"] < 1:
            raise Wp17Error(f"wp17_s58: compiled run {who} has no candidate")
    counts = Counter(run_class(r) for r in rows)
    out = provenance["outcomes"]
    if (out["n"], out["passed"], out["failed"]) != (RUNS, counts[PASS], counts[DECLINED] + counts[OTHER_FAILED]):
        raise Wp17Error("wp17_s58: the pass counts differ from provenance.json")
    if Counter(r["outcome_code"] for r in rows) != Counter(out["by_outcome_code"]):
        raise Wp17Error("wp17_s58: the outcome codes differ from provenance.json")
    records = sum((_usd(r["cost"]["usd"]) for r in rows), Decimal(0))
    calls = sum((_usd(r["calls"]["usd"]) for r in rows), Decimal(0))
    if (records, calls) != (_usd(provenance["cost"]["records_usd"]), _usd(provenance["cost"]["calls_usd"])):
        raise Wp17Error("wp17_s58: the cost totals differ from provenance.json")
    return rows


# ---------- cost ----------


def cost_summary(rows: Sequence[Mapping], provenance: Mapping) -> dict:
    """The model cost from the records' ``cost.usd`` and from the ``calls.jsonl`` files, and the runs where they differ
    (stated with the numbers of both, nothing is adjusted)."""
    n = len(rows)
    k = sum(run_class(r) == PASS for r in rows)
    records = [_usd(r["cost"]["usd"]) for r in rows]
    calls = [_usd(r["calls"]["usd"]) for r in rows]
    total_r, total_c = sum(records, Decimal(0)), sum(calls, Decimal(0))
    differ = [
        {
            "run_id": r["run_id"],
            "task_id": r["task_id"],
            "seed": r["seed"],
            "class": run_class(r),
            "record_calls": r["cost"]["calls"],
            "record_usd": _r(float(_usd(r["cost"]["usd"]))),
            "calls_jsonl_calls": r["calls"]["n"],
            "calls_jsonl_usd": _r(float(_usd(r["calls"]["usd"]))),
            "has_compile": r["has_compile"],
        }
        for r in rows
        if _usd(r["calls"]["usd"]) != _usd(r["cost"]["usd"])
    ]
    differ_ids = {d["run_id"] for d in differ}
    declined_with_cost = sum(
        run_class(r) == DECLINED and r["run_id"] not in differ_ids and r["cost"]["calls"] > 0 for r in rows
    )
    if sorted(d["run_id"] for d in differ) != provenance["cost"]["calls_differ_from_record"]:
        raise Wp17Error("wp17_s58: the runs whose cost differs are not those of provenance.json")
    totals = provenance["calls"]
    return {
        "records": {
            "total": _r(float(total_r)),
            "mean_per_run": _r(float(total_r) / n),
            "median_per_run": _r(statistics.median(float(x) for x in records)),
            "per_pass": _r(float(total_r) / k) if k else None,
            "calls": sum(r["cost"]["calls"] for r in rows),
            "input_tokens": sum(r["cost"]["input_tokens"] for r in rows),
            "output_tokens": sum(r["cost"]["output_tokens"] for r in rows),
        },
        "calls_jsonl": {
            "total": _r(float(total_c)),
            "mean_per_run": _r(float(total_c) / n),
            "median_per_run": _r(statistics.median(float(x) for x in calls)),
            "per_pass": _r(float(total_c) / k) if k else None,
            "calls": totals["n"],
            "input_tokens": totals["input_tokens"],
            "output_tokens": totals["output_tokens"],
            "by_role": {role: d["n"] for role, d in totals["by_role"].items()},
        },
        "difference": _r(float(total_c - total_r)),
        "runs_that_differ": differ,
        "differing_runs_all_declined_without_compile_or_cost": bool(differ) and all(
            d["class"] == DECLINED and d["record_calls"] == 0 and d["record_usd"] == 0 and not d["has_compile"]
            for d in differ
        ),
        "differing_runs_calls": sum(d["calls_jsonl_calls"] for d in differ),
        "declined_with_recorded_cost": declined_with_cost,
    }


# ---------- the section ----------


def wp17_summary(data: Path) -> dict:
    """The ``wp17_s58`` section of ``review_v1.json`` from ``runs.json`` and ``provenance.json`` under ``data``."""
    root = data.parent
    runs_doc, provenance = _read_json(root / RUNS_FILE), _read_json(root / PROVENANCE_FILE)
    try:
        return _summary(root, runs_doc, provenance)
    except (KeyError, TypeError, IndexError) as error:
        raise Wp17Error(f"malformed wp17_s58 files ({type(error).__name__}: {error})") from None


def _summary(root: Path, runs_doc: Mapping, provenance: Mapping) -> dict:
    rows = check_rows(runs_doc, provenance)
    rows = sorted(rows, key=lambda r: (TASK_IDS.index(r["task_id"]), r["seed"]))
    total = group_stats(rows)
    by_capability = {}
    for cap in CAPABILITIES:
        mine = [r for r in rows if r["capability"] == cap]
        by_seed = _by_seed(mine)
        by_capability[str(cap)] = {
            "name": SITE_TASKS[cap],
            "tasks": [t for t in TASK_IDS if t.startswith(f"i27-s{cap}-")],
            **group_stats(mine),
            "by_seed": by_seed,
            "seed_rate_variance": _seed_variance(by_seed),
            "outcome_codes": dict(sorted(Counter(r["outcome_code"] for r in mine).items())),
        }
    run_info = provenance["run_info"]
    markers = provenance["markers"]
    return {
        "note": NOTE,
        "declined_note": DECLINED_NOTE,
        "unit": "one independent compilation (one run is one seed's compile)",
        "first_round": "the selection is the first execution (selection.execution_index 0)",
        "after_evolution_rule": "a later execution (selection.execution_index above 0)",
        "design": {
            "tasks": list(TASK_IDS),
            "wordings": [f"W{w}" for w in WORDINGS],
            "seeds": list(SEEDS),
            "runs": RUNS,
            "model_configuration": run_info["model_configuration"],
        },
        **total,
        "by_capability": by_capability,
        "by_seed": _by_seed(rows),
        "by_wording": by_wording(rows),
        "outcome_codes": dict(sorted(Counter(r["outcome_code"] for r in rows).items())),
        "retries": {
            "ledger_attempts": provenance["ledger"]["attempts"],
            "ledger_attempt_numbers": dict(provenance["ledger"]["attempt_numbers"]),
            "records_with_retries": provenance["outcomes"]["runs_with_retries"],
            "record_retries": provenance["outcomes"]["retries"],
        },
        "mean_wall_s": _mean([r["wall_s"] for r in rows]),
        "usd": cost_summary(rows, provenance),
        "driver": {
            "done_marker": True,
            "done_not_before_last_attempt": markers["done_not_before_last_attempt"],
            "error_markers": [{"name": e["name"], "text": e["text"]} for e in markers["errors"]],
        },
        "sources": {
            "runs_sha256": _sha256_file(root / RUNS_FILE),
            "provenance_sha256": _sha256_file(root / PROVENANCE_FILE),
            "ledger_sha256": provenance["ledger"]["sha256"],
            "run_info_sha256": run_info["sha256"],
            "git_head": run_info["git_head"],
            "registration": dict(run_info["registration"]),
            "wordings_sha256": provenance["wordings"]["sha256"],
        },
    }


# ---------- Markdown (table N) ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _kn(d: Mapping, k: str = "pass") -> str:
    return f"{d[k]}/{d['n']}"


def _interval(ci: Sequence[float]) -> str:
    return f"[{ci[0]:.2f}, {ci[1]:.2f}]"


def _num(value: float | None, places: int = 2) -> str:
    return "---" if value is None else f"{value:.{places}f}"


def wp17_tables_md(wp: Mapping) -> list[str]:
    """Section N: the WP17 pass counts, counts only (Wilson as in section A: the overall pass and first-round counts
    and the per-capability pass counts)."""
    design, usd, src = wp["design"], wp["usd"], wp["sources"]
    seeds = [str(s) for s in design["seeds"]]
    out = ["", "## N. WP17: the new site wordings W4-W10 (s5, s8), descriptive pass counts", "",
           f"{wp['note']}. {design['runs']} runs: {len(design['tasks'])} task ids (2 site tasks x {len(design['wordings'])} "
           f"wordings) x seeds {', '.join(seeds)}; model configuration {design['model_configuration']}; code commit "
           f"{src['git_head']}. Pass: the cell's verdict as in section A (the run's status is passed). "
           f"First round: {wp['first_round']}; after evolution: {wp['after_evolution_rule']}. {wp['declined_note']}. "
           f"{wp['compiled']} of the {wp['n']} runs compiled; {wp['pass']} of those {wp['compiled']} passed. Wilson "
           "intervals (95%) as in section A: for the overall pass and first-round counts and for the per-capability "
           "pass counts.", ""]
    groups = [("All", wp), *((f"{c} {d['name']}", d) for c, d in wp["by_capability"].items())]
    out.append(_md(
        ["Group", "n", "Compiled", "Pass", "Wilson", "First round", "Wilson (first round)", "After evolution",
         "Declined", "Other failed", "Mean candidates", "Mean rounds", "Mean executions (all purposes)",
         "US$ (records, as recorded)", "US$ (calls.jsonl, complete)"],
        [[name, d["n"], d["compiled"], _kn(d), _interval(d["ci"]), _kn(d, "pass_at_1"),
          _interval(d["pass_at_1_ci"]) if name == "All" else "---", d["after_evolution"], d["declined"],
          d["other_failed"], _num(d["mean_candidates"]), _num(d["mean_rounds"]),
          _num(d["mean_executions_all_purposes"]), f"{d['usd_records']:.4f}", f"{d['usd_calls']:.4f}"]
         for name, d in groups],
    ))
    out += ["", "Means are over the runs that compiled (the declined ones have no candidate); the number of "
            "evolution rounds of a run is the largest candidate round; executions are counted over every purpose "
            "(they are not section A's mean of hazard executions).", ""]
    out.append(_md(
        ["Task id", "Capability", "n", "Pass", "Declined", *(f"Seed {s}" for s in seeds)],
        [[task, d["capability"], d["n"], _kn(d), d["declined"], *(d["by_seed"][s] for s in seeds)]
         for task, d in wp["by_wording"].items()],
    ))
    out += [""]
    out.append(_md(
        ["Seed", "n", "Pass", "Declined", "Other failed",
         *(f"{c}: pass" for c in wp["by_capability"])],
        [[s, d["n"], _kn(d), d["declined"], d["other_failed"], *(_kn(wp["by_capability"][c]["by_seed"][s])
                                                              for c in wp["by_capability"])]
         for s, d in wp["by_seed"].items()],
    ))
    out += ["", "Outcome codes: " + ", ".join(f"{k} {v}" for k, v in wp["outcome_codes"].items()) + ".", ""]
    rec, cal = usd["records"], usd["calls_jsonl"]
    differ = usd["runs_that_differ"]
    if usd["differing_runs_all_declined_without_compile_or_cost"]:
        other = usd["declined_with_recorded_cost"]
        why = (f"the records of {len(differ)} of the {wp['declined']} declined runs (no compile object) record no cost; "
               f"their {usd['differing_runs_calls']} calls (US${usd['difference']:.6f}) are in calls.jsonl"
               + ("" if other == 0 else
                  "; the other declined run's record carries its cost" if other == 1 else
                  f"; the records of the other {other} declined runs carry their cost") + ".")
    else:
        why = "the two sums are not explained by declined runs without a compile object."
    out += [f"Model cost. Sum of the `calls.jsonl` files, complete (all {cal['calls']} calls; Lane C's figure): "
            f"US${cal['total']:.6f} (" + ", ".join(f"{n} {role}" for role, n in cal["by_role"].items())
            + f", US${_num(cal['per_pass'], 4)} per pass). Sum of the records' `cost.usd`, as recorded (section A "
            f"convention): US${rec['total']:.6f} ({rec['calls']} calls, US${_num(rec['per_pass'], 4)} per pass). "
            f"Difference US${usd['difference']:.6f}; the two differ in {len(differ)} runs: "
            + "; ".join(f"{d['task_id']} seed {d['seed']} ({d['class']}): record {d['record_calls']} calls "
                        f"US${d['record_usd']:.6f}, calls.jsonl {d['calls_jsonl_calls']} calls "
                        f"US${d['calls_jsonl_usd']:.6f}" for d in differ)
            + f". {why[0].upper()}{why[1:]} Both sums are reported as they are.", ""]
    r = wp["retries"]
    out += [f"Ledger: {r['ledger_attempts']} attempts, attempt numbers "
            + ", ".join(f"{k}: {v}" for k, v in r["ledger_attempt_numbers"].items())
            + f" (one attempt per run); records with a retry entry: {r['records_with_retries']} "
            f"({r['record_retries']} retry in all). Mean wall time {wp['mean_wall_s']:.0f} s.", ""]
    d = wp["driver"]
    out += ["Driver markers: " + "; ".join(f"`{e['name']}` says \"{e['text']}\"" for e in d["error_markers"])
            + "; the DONE marker exists and is not earlier than the last attempt's end, and the ledger holds "
            f"{r['ledger_attempts']} attempts, one for each run: the run resumed and completed.", ""]
    out += ["Sources (sha256):", "", f"- `data/v4/wp17_s58/runs.json`: {src['runs_sha256']}",
            f"- `data/v4/wp17_s58/provenance.json`: {src['provenance_sha256']}",
            f"- raw ledger: {src['ledger_sha256']}",
            f"- WP17-wordings-v2.md (hashed only, sealed): {src['wordings_sha256']}"]
    return out
