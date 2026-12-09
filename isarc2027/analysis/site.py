"""Construction-site experiment results: per-task execution split and failure outcomes (Table site)."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import execution_split, official_records, tex

_SPLIT_KEYS: Final = ("first_pass", "after_evolution", "failed")


class SiteTableError(ValueError):
    """The site readout and records are inconsistent or incomplete; no table is rendered."""


# Capability of Stage 3.1 moved into a site shell -> display name, in table order.
SITE_TASKS: Final = {
    5: "Slab edge stop",
    8: "Haul road: vehicle yields to worker",
    2: "Laydown material handling",
}
PHRASINGS: Final = ("W1", "W2", "W3")
SEEDS: Final = (11, 22, 33)

# Outcome code -> abbreviation. Any SAFETY_VIOLATION_* is SV; other codes are shown verbatim.
_OUTCOME_ABBREVIATIONS: Final = {
    "MODEL_REFUSAL": "MR",
    "BUDGET_EXHAUSTED": "BE",
    "UNSUPPORTED_CAPABILITY": "UC",
}
_REPLAY_LOST: Final = "RF"  # a failed cell whose record still has a selection
# Compile-fidelity element id -> abbreviation (the site shells' stricter checks); any other element x
# is shown as F:x. A cell failing on several elements gets their labels joined by "+".
_FIDELITY_ABBREVIATIONS: Final = {"shell": "FS", "slab_drop": "FD"}
FIDELITY_SCHEMA: Final = "site-compile-fidelity/v1"
# Outcomes that say only that nothing passed: a fidelity failure explains them, so it replaces them.
_FIDELITY_REPLACES: Final = frozenset({"BUDGET_EXHAUSTED", None})
_NO_OUTCOME: Final = "ND"  # a failed cell without a derived outcome code
_NONE_TEXT: Final = "---"  # the Failure outcomes cell of a task without failures
# Capabilities whose verifier derives a stop gap (``derived_stop_gap_m``, R21) from the telemetry.
STOP_GAP_CAPABILITIES: Final = (5, 8)
_BUILD_FAILED: Final = "build failed"  # verification.error of an execution whose scene did not build
# Lane C's read-only recompute of the W1 cells (R22): schema, the cells it covers (capability,
# phrasing), and the execution fields that must equal the record's.
RECOMPUTE_SCHEMA: Final = "site-compile-fidelity-recompute/v1"
_RECOMPUTE_CELLS: Final = (2, "W1")
_RECOMPUTE_FIELDS: Final = ("candidate_id", "purpose")


def load_fidelity(path: Path) -> dict[str, list[list[str]]]:
    """``data/site/fidelity.json``: run_id -> per execution, the failing compile-fidelity elements.

    The run records keep only ``verification.compile_fidelity`` (a bool) per execution, and the readout
    only the name ``compile_fidelity``; which element failed (``shell``, ``slab_drop``, ...) is recomputed
    at export time with ``scenelab.verify_v3.truth.check_compile_fidelity`` from each execution's
    ``job.json`` (goal and scene) against the site task's truth. Format::

        {"schema": "site-compile-fidelity/v1",
         "runs": {"<run_id>": [["shell"], [], ...]}}   # one list per record execution, in order

    Runs whose executions all pass compile fidelity may be omitted. An execution whose verification has
    an ``error`` lists none and is not used for fidelity: the check may or may not have run (errors found
    before it, such as evidence integrity, return without it; errors found after it, such as physics
    settings or numeric obligations, keep its result), so its ``compile_fidelity`` is not attributed to
    an element.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != FIDELITY_SCHEMA:
        schema = data.get("schema") if isinstance(data, dict) else None
        raise SiteTableError(f"{path}: schema is {schema!r}, expected {FIDELITY_SCHEMA!r}")
    if not isinstance(data.get("runs"), dict):
        raise SiteTableError(f"{path}: runs must be an object")
    return data["runs"]


def _fidelity_failures(record: Mapping, fidelity: Mapping[str, Sequence[Sequence[str]]]) -> set[str]:
    """Elements on which any of the run's hazard executions failed compile fidelity; checks the sidecar
    against the record (an execution with a verifier error is not used: the check may or may not have
    run, see ``load_fidelity``)."""
    run = record["run_id"]
    try:
        executions = record["executions"]
        entries = fidelity.get(run)
        if entries is not None and (not isinstance(entries, list) or len(entries) != len(executions)):
            raise SiteTableError(
                f"run {run}: fidelity must list one entry per execution ({len(executions)} in the record)"
            )
        failed: set[str] = set()
        for index, execution in enumerate(executions):
            verification = execution["verification"]
            where = f"run {run} execution {index}"
            elements = entries[index] if entries is not None else []
            if not isinstance(elements, list) or any(not isinstance(e, str) or not e for e in elements):
                raise SiteTableError(f"{where}: fidelity entry must be a list of element names")
            if verification["compile_fidelity"] is True:
                if elements:
                    raise SiteTableError(f"{where}: passed compile fidelity but lists failures")
            elif verification["error"] is not None:
                if elements:
                    raise SiteTableError(f"{where}: has a verifier error (not used for fidelity) but lists failures")
            else:
                if not elements:
                    raise SiteTableError(
                        f"{where}: compile fidelity failed but the failing elements are not given "
                        "(data/site/fidelity.json)"
                    )
                if execution["purpose"] == "hazard":
                    failed.update(elements)
    except (KeyError, TypeError) as error:
        raise SiteTableError(f"run {run}: record lacks execution field {error}") from error
    return failed


def _fidelity_label(elements: set[str]) -> str:
    return "+".join(sorted(_FIDELITY_ABBREVIATIONS.get(e, f"F:{e}") for e in elements))


def _outcome_label(cell: Mapping, record: Mapping, fidelity_failed: set[str]) -> str:
    """Abbreviation of a failed cell's outcome: replay lost; else, for a cell that ran out of budget or
    has no outcome, the failing compile-fidelity elements; else the recorded outcome code (an SV, MR or
    other recorded outcome is never hidden behind a fidelity label)."""
    if record["selection"] is not None:
        return _REPLAY_LOST
    code = cell["outcome_code"]
    if fidelity_failed and code in _FIDELITY_REPLACES:
        return _fidelity_label(fidelity_failed)
    if code is None:
        return _NO_OUTCOME
    if code.startswith("SAFETY_VIOLATION_"):
        return "SV"
    return _OUTCOME_ABBREVIATIONS.get(code, code)


def _ordered(counts: Counter) -> dict[str, int]:
    """Counts by count descending, then label."""
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def outcomes_text(counts: Mapping[str, int]) -> str:
    if not counts:
        return _NONE_TEXT
    return ", ".join(f"{n} {tex(label)}" for label, n in counts.items())


def _check_cells(readout: Mapping) -> None:
    cells = readout["cells"]
    keys = [c["key"] for c in cells]
    if len(set(keys)) != len(keys):
        raise SiteTableError("duplicate cell key in readout")
    for cell in cells:
        if cell["capability"] not in SITE_TASKS:
            raise SiteTableError(f"cell {cell['key']}: capability {cell['capability']} is not a site task")
        if cell["task_kind"] not in PHRASINGS:
            raise SiteTableError(f"cell {cell['key']}: task kind {cell['task_kind']!r} is not a site phrasing")
        expected = f"c{cell['capability']:02d}/{cell['task_kind']}/{cell['seed']}"
        if cell["key"] != expected:
            raise SiteTableError(f"cell {cell['key']}: key disagrees with its fields ({expected})")
    wanted = {f"c{cap:02d}/{w}/{seed}" for cap in SITE_TASKS for w in PHRASINGS for seed in SEEDS}
    missing, extra = sorted(wanted - set(keys)), sorted(set(keys) - wanted)
    problems = []
    if missing:
        problems.append(f"readout is missing cells: {', '.join(missing)}")
    if extra:
        problems.append(f"readout has unexpected cells: {', '.join(extra)}")
    if problems:
        raise SiteTableError("; ".join(problems))


def _site_rows(
    readout: Mapping, records: Sequence[Mapping], fidelity: Mapping[str, Sequence[Sequence[str]]]
) -> tuple[dict[int, dict], dict, list[dict]]:
    """(per-task rows, per-phrasing pass counts, unreferenced records); raises rather than return
    inconsistent numbers."""
    _check_cells(readout)
    try:
        official, unreferenced = official_records(readout, records)
    except ValueError as error:
        raise SiteTableError(str(error)) from error
    cells = readout["cells"]
    unknown = sorted(set(fidelity) - {r["run_id"] for r in official})
    if unknown:
        raise SiteTableError(f"fidelity lists runs that are not readout cells: {', '.join(unknown)}")
    fidelity_failed = [_fidelity_failures(r, fidelity) for r in official]
    for cell, record in zip(cells, official):
        for field in ("task_id", "seed", "task_kind"):
            if field in cell and record.get(field) != cell[field]:
                raise SiteTableError(
                    f"cell {cell['key']}: record {record['run_id']} {field} {record.get(field)!r} differs "
                    f"from the cell's {cell[field]!r}"
                )
        if (cell["verdict"] == "pass") != (record["status"] == "passed"):
            raise SiteTableError(
                f"cell {cell['key']}: readout verdict {cell['verdict']!r} disagrees with record status "
                f"{record['status']!r}"
            )
    split = execution_split(official)
    rows = {}
    for cap, name in SITE_TASKS.items():
        mine = [(c, r, f) for c, r, f in zip(cells, official, fidelity_failed) if c["capability"] == cap]
        passed = sum(c["verdict"] == "pass" for c, _, _ in mine)
        s = split.get(cap, dict.fromkeys(_SPLIT_KEYS, 0))
        if passed != s["first_pass"] + s["after_evolution"] or len(mine) - passed != s["failed"]:
            raise SiteTableError(f"capability {cap}: readout passes {passed} disagree with records {s}")
        failed = [(c, r, f) for c, r, f in mine if c["verdict"] != "pass"]
        outcomes = Counter(_outcome_label(c, r, f) for c, r, f in failed)
        elements = Counter(e for c, r, f in failed if r["selection"] is None for e in f)
        rows[cap] = {
            "name": name,
            "pass": passed,
            "total": len(mine),
            **s,
            "failure_outcomes": _ordered(outcomes),
            "fidelity_elements": _ordered(elements),
        }
    by_phrasing = {
        w: {
            "pass": sum(c["verdict"] == "pass" for c in cells if c["task_kind"] == w),
            "total": sum(c["task_kind"] == w for c in cells),
        }
        for w in PHRASINGS
    }
    return rows, by_phrasing, unreferenced


def _total(rows: Mapping[int, Mapping]) -> dict:
    out = {k: sum(r[k] for r in rows.values()) for k in ("pass", "total", *_SPLIT_KEYS)}
    for key in ("failure_outcomes", "fidelity_elements"):
        out[key] = _ordered(sum((Counter(r[key]) for r in rows.values()), Counter()))
    return out


# Failure label -> its meaning in the table caption; only the labels the table shows are explained.
_LABEL_MEANINGS: Final = {
    "MR": "model refusal",
    "BE": "no candidate passed within the budget",
    "UC": "unsupported capability",
    "SV": "safety violation",
    _REPLAY_LOST: "replay lost its verdict",
    _NO_OUTCOME: "no derived outcome",
    "FS": "site shell",
    "FD": "slab drop",
}
_FIDELITY_NONE_TEXT: Final = "a compile-fidelity failure would be listed by element (FS site shell, FD slab drop)"
_FIDELITY_TEXT: Final = "compile-fidelity labels replace BE or ND, joined by + if several"


def failure_legend(outcomes: Mapping[str, int]) -> str:
    """The caption's key to the failure labels shown, in table order, then how fidelity labels work."""
    parts = [part for label in outcomes for part in label.split("+")]
    shown = list(dict.fromkeys(parts))
    entries = [f"{tex(x)} {_LABEL_MEANINGS[x]}" for x in shown if x in _LABEL_MEANINGS]
    if any(x.startswith("F:") for x in shown):
        entries.append("F:x other element x")
    fidelity = set(_FIDELITY_ABBREVIATIONS.values())
    has_fidelity = any(x in fidelity or x.startswith("F:") for x in shown)
    rule = _FIDELITY_TEXT if has_fidelity else _FIDELITY_NONE_TEXT
    return "; ".join([", ".join(entries), rule] if entries else [rule])


def _row(label: str, d: Mapping) -> str:
    cells = [f"{d['pass']}/{d['total']}", d["first_pass"], d["after_evolution"], d["failed"]]
    return f"{label} & " + " & ".join(str(c) for c in cells) + f" & {outcomes_text(d['failure_outcomes'])} \\\\"


def site_task_rows(
    readout: Mapping, records: Sequence[Mapping], fidelity: Mapping[str, Sequence[Sequence[str]]] | None = None
) -> tuple[dict[int, dict], dict]:
    """(per-task rows, total) of the site table, checked as for ``site_table_tex``."""
    rows, _, _ = _site_rows(readout, records, fidelity or {})
    return rows, _total(rows)


def site_table_tex(
    readout: Mapping, records: Sequence[Mapping], fidelity: Mapping[str, Sequence[Sequence[str]]] | None = None
) -> str:
    """The construction-site results table (``tab:site``), formatted like Table 3.1.

    ``readout`` is the JSON from ``scripts/stage31_gate_readout.py ... --matrix none --write-json``
    (``data/site/readout.json``; cell keys ``c{cap:02d}/{W1|W2|W3}/{seed}``, capabilities 5, 8, 2 only)
    ``records`` is ``load_records(data/site/records)`` and ``fidelity`` is
    ``load_fidelity(data/site/fidelity.json)``. The 27 cells (3 tasks x 3 phrasings x
    3 seeds) must all be present; a cell whose readout verdict disagrees with its record, a unit count
    that disagrees with the records, or an unknown capability, phrasing or duplicate cell raises
    ``SiteTableError`` (a ``ValueError``) instead of rendering; ``make_all.main`` reports it and
    writes nothing.

    No reviewed failure classification exists for the site runs, so failures are shown by the cells'
    recorded outcome codes (abbreviation x count), not by cause. A BE or ND cell (no selection) in which
    a hazard candidate failed compile fidelity is shown by the failing elements instead (FS site shell,
    FD slab drop, F:x other), so the site shells' stricter fidelity is not hidden under BE. ``fidelity``
    defaults to none, which is safe: any fidelity failure without its elements raises.

    The data come from ``analysis.export_site_runs``; ``make_all`` renders the ``table_site`` block of ``overleaf/main.tex``.
    """
    rows, total = site_task_rows(readout, records, fidelity)
    body = "\n".join(_row(tex(f"{cap} {r['name']}"), r) for cap, r in rows.items())
    return rf"""\begin{{table*}}[t]
\centering
\small
\caption{{Construction-site results per task ({len(PHRASINGS)} phrasings $\times$ {len(SEEDS)} seeds, Stage 3.1 physics, verdicts recomputed from raw evidence). First pass / after evolution: the passing candidate was the first executed / a later, evolved one. Failed cells by outcome code (not a reviewed cause classification): {failure_legend(total['failure_outcomes'])}.}}
\label{{tab:site}}
\begin{{tabular}}{{lrrrrl}}
\toprule
Capability & Passed & First pass & After evolution & Failed & Failure outcomes \\
\midrule
{body}
\midrule
{_row("Total", total)}
\bottomrule
\end{{tabular}}
\end{{table*}}
"""


def site_summary(
    readout: Mapping, records: Sequence[Mapping], fidelity: Mapping[str, Sequence[Sequence[str]]] | None = None
) -> dict:
    """All site numbers as plain data (``results`` in ``data/derived/site.json``). ``fidelity_elements``
    counts failed cells without a selection per failing compile-fidelity element id, whatever their
    table label (so a cell labelled FD+FS or SV counts here too)."""
    rows, by_phrasing, unreferenced = _site_rows(readout, records, fidelity or {})
    total = _total(rows)
    return {
        "totals": {
            "cells": total["total"],
            "pass": total["pass"],
            "fail": total["total"] - total["pass"],
            "first_pass": total["first_pass"],
            "after_evolution": total["after_evolution"],
            "failure_outcomes": total["failure_outcomes"],
            "fidelity_elements": total["fidelity_elements"],
        },
        "by_task": {str(cap): r for cap, r in rows.items()},
        "by_phrasing": by_phrasing,
        "unreferenced_records": [{"run_id": r["run_id"], "status": r["status"]} for r in unreferenced],
    }


def site_derived(
    design: Mapping, results: Mapping, details: Mapping, drops: Mapping, recompute: Mapping
) -> dict:
    """``data/derived/site.json``: the design keys (``site_design_summary``), the results
    (``site_summary``), ``n_pass``, ``runs_per_task`` (phrasings x seeds), the per-execution
    ``details`` (``site_details``, plus ``w1_fidelity_recompute`` from ``recompute_summary``)
    and the ``drops`` (``analysis.site_design.drop_conventions``); the design's run count must equal
    the readout's cells and every task must have ``runs_per_task``."""
    if design["n_runs"] != results["totals"]["cells"]:
        raise SiteTableError(
            f"design has {design['n_runs']} runs but the readout {results['totals']['cells']} cells"
        )
    per_task = design["n_phrasings"] * design["n_seeds"]
    uneven = {cap: row["total"] for cap, row in results["by_task"].items() if row["total"] != per_task}
    if uneven:
        raise SiteTableError(f"tasks without {per_task} cells: {uneven}")
    return {
        **design,
        "results": results,
        "n_pass": results["totals"]["pass"],
        "runs_per_task": per_task,
        "details": {**details, "w1_fidelity_recompute": dict(recompute)},
        "drops": dict(drops),
    }


def _selected_stop_gap(record: Mapping, key: str) -> float:
    try:
        execution = record["executions"][record["selection"]["execution_index"]]
        value = execution["verification"]["metrics"].get("derived_stop_gap_m")
    except (KeyError, TypeError, IndexError) as error:
        raise SiteTableError(
            f"cell {key}: record lacks the selected execution's metrics ({error!r})"
        ) from None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SiteTableError(f"cell {key}: selected execution has no verifier derived_stop_gap_m")
    return value


def fidelity_execution_counts(fidelity: Mapping[str, Sequence[Sequence[str]]]) -> dict:
    """Executions of ``fidelity.json`` attributed to a compile-fidelity element, and per element (the
    site shells' own elements, the keys of ``_FIDELITY_ABBREVIATIONS``, always listed)."""
    by_element = Counter({e: 0 for e in _FIDELITY_ABBREVIATIONS})
    attributed = 0
    for entries in fidelity.values():
        for elements in entries:
            attributed += bool(elements)
            by_element.update(elements)
    return {"attributed": attributed, "by_element": dict(sorted(by_element.items()))}


def site_details(
    readout: Mapping, records: Sequence[Mapping], fidelity: Mapping[str, Sequence[Sequence[str]]] | None = None
) -> dict:
    """Per-execution site numbers beyond the table (``details`` in ``data/derived/site.json``):

    * ``stop_gap_m``: per ``STOP_GAP_CAPABILITIES`` capability, min and max over its passing cells of the
      verifier's ``derived_stop_gap_m`` of the selected execution (R21: the verifier's value, not the
      runtime's own ``stop_gap_m``); every cell of these capabilities must pass;
    * ``build_failed_executions``: per capability and phrasing, executions with verifier error
      ``build failed`` (only nonzero entries; the records keep no exception text);
    * ``fidelity_executions``: executions attributed to a compile-fidelity element in ``fidelity.json``
      (``attributed``) and per element, with ``shell`` and ``slab_drop`` always present;
    * ``distinct_goals``: per capability and phrasing, distinct compiled goals (``goal_sha256``, null
      excluded) over its seeds, and their maximum ``max_per_phrasing``.

    The readout and records are checked as for the table first."""
    fidelity = fidelity or {}
    _site_rows(readout, records, fidelity)
    official, _ = official_records(readout, records)
    cells = list(zip(readout["cells"], official))
    stop_gaps = {}
    for cap in STOP_GAP_CAPABILITIES:
        mine = [(c, r) for c, r in cells if c["capability"] == cap]
        failed = sorted(c["key"] for c, _ in mine if c["verdict"] != "pass")
        if failed:
            raise SiteTableError(f"capability {cap}: stop gaps need every cell to pass, not {failed}")
        values = [_selected_stop_gap(r, c["key"]) for c, r in mine]
        stop_gaps[str(cap)] = {"min": min(values), "max": max(values), "cells": len(values)}
    build_failed: dict[str, dict[str, int]] = {}
    goals: dict[str, dict[str, set]] = {}
    for cell, record in cells:
        cap, kind = str(cell["capability"]), cell["task_kind"]
        n = sum(e["verification"]["error"] == _BUILD_FAILED for e in record["executions"])
        if n:
            per_cap = build_failed.setdefault(cap, {})
            per_cap[kind] = per_cap.get(kind, 0) + n
        found = goals.setdefault(cap, {}).setdefault(kind, set())
        if record["goal_sha256"] is not None:
            found.add(record["goal_sha256"])
    distinct = {cap: {k: len(v) for k, v in sorted(kinds.items())} for cap, kinds in sorted(goals.items())}
    return {
        "stop_gap_m": stop_gaps,
        "build_failed_executions": {cap: dict(sorted(k.items())) for cap, k in sorted(build_failed.items())},
        "fidelity_executions": fidelity_execution_counts(fidelity),
        "distinct_goals": {
            "by_phrasing": distinct,
            "max_per_phrasing": max(n for kinds in distinct.values() for n in kinds.values()),
        },
    }


def recompute_summary(recompute: Mapping, readout: Mapping, records: Sequence[Mapping]) -> dict:
    """Lane C's read-only compile-fidelity recompute of the W1 cells
    (``data/site/w1-fidelity-recompute.json``, R22) checked against the run: the readout's ledger,
    cells that are exactly the capability-2 W1 cells, every execution of their records once (same
    candidate, purpose, verifier error, recorded compile fidelity and goal), and a summary that counts
    its entries. Returns the executions, how many failed,
    and the failures by set of elements (``+``-joined, sorted)."""
    try:
        if recompute.get("schema") != RECOMPUTE_SCHEMA:
            schema = recompute.get("schema")
            raise SiteTableError(f"recompute: schema {schema!r}, expected {RECOMPUTE_SCHEMA!r}")
        provenance = recompute["provenance"]
        if provenance["ledger_sha256"] != readout["ledger_sha256"] or provenance["git_dirty_tracked"]:
            raise SiteTableError("recompute: not of this run's ledger, or made from a dirty tree")
        official, _ = official_records(readout, records)
        cells = zip(readout["cells"], official)
        w1 = {c["key"]: r for c, r in cells if (c["capability"], c["task_kind"]) == _RECOMPUTE_CELLS}
        entries = recompute["executions"]
        seen = sorted((e["cell"], e["execution_index"]) for e in entries)
        wanted = sorted((key, i) for key, r in w1.items() for i in range(len(r["executions"])))
        if seen != wanted:
            raise SiteTableError("recompute: entries are not each execution of the W1 cells once")
        sets: Counter = Counter()
        for entry in entries:
            record = w1[entry["cell"]]
            execution = record["executions"][entry["execution_index"]]
            where = f"recompute {entry['cell']} execution {entry['execution_index']}"
            if (entry["run_id"], entry["task_id"]) != (record["run_id"], record["task_id"]) or {
                entry["goal_sha256"],
                entry["record_goal_sha256"],
            } != {record["goal_sha256"]}:
                raise SiteTableError(f"{where}: run, task or goal differs from the record")
            if any(entry[f] != execution[f] for f in _RECOMPUTE_FIELDS) or (
                entry["verification_error"],
                entry["recorded_compile_fidelity"],
            ) != (execution["verification"]["error"], execution["verification"]["compile_fidelity"]):
                raise SiteTableError(f"{where}: differs from the record's execution")
            result = entry["recomputed"]
            if result["passed"] != (not result["failures"]):
                raise SiteTableError(f"{where}: passed disagrees with its failures")
            if result["failures"]:
                sets["+".join(sorted(result["failures"]))] += 1
        failed = sum(sets.values())
        summary = {"executions": len(entries), "failed": failed, "failures_by_set": _ordered(sets)}
        stated = recompute["summary"]
        if {k: stated[k] for k in summary} != summary or stated["passed"] != len(entries) - summary["failed"]:
            raise SiteTableError(f"recompute: summary {stated} disagrees with its entries {summary}")
    except SiteTableError:
        raise
    except (KeyError, TypeError, IndexError) as error:
        raise SiteTableError(f"recompute: malformed ({error!r})") from None
    except ValueError as error:  # official_records
        raise SiteTableError(str(error)) from error
    return summary
