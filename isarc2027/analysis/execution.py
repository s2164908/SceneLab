"""Stage 3.1 official results: per-capability execution split, failure classes, MEV summary (Table 3.1)."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final, Literal

from analysis.manifest import sha256_file

FailureClass = Literal["honest", "verifier_false_positive", "unwinnable"]

CLASSES: Final = ("honest", "verifier_false_positive", "unwinnable")
TASK_SETS: Final = ("C", "O1", "O2")
CAPABILITY_NAMES: Final = {
    1: "Material rebound",
    2: "Apartment manipulation",
    3: "Humanoid hurdle",
    4: "Humanoid manipulation",
    5: "Cliff safety",
    6: "Lake safety",
    7: "Robot water entry",
    8: "Vehicle–human safety",
    9: "Vehicle constrained stop",
}
_SPLIT_KEYS: Final = ("first_pass", "after_evolution", "failed")
# The Stage 3.1 adversarial record (copied to data/stage31/adversarial.json by export_adversarial) and
# the schema its checks are written for.
ADVERSARIAL_SOURCE: Final = "/data/scenelab-tmp/lane-e/final-step-real/adversarial.json"
ADVERSARIAL_SCHEMA: Final = "stage31-adversarial/v2"
# The keys of a result of each evidence kind in that schema (closure.py's run_closure).
_REAL_BYTES_KEYS: Final = frozenset({"artifact", "case_id", "detected", "failed_predicates", "predicate", "row"})
_SYNTHETIC_KEYS: Final = frozenset({"case_id", "detail", "detected", "kind"})
# data/stage31/design_<part>.json, one per old-repo source module.
_DESIGN_PARTS: Final = ("core", "compile", "memory")

_TEX_ESCAPES: Final = {
    "\\": "\\textbackslash{}",
    "_": "\\_",
    "&": "\\&",
    "%": "\\%",
    "#": "\\#",
    "$": "\\$",
    "{": "\\{",
    "}": "\\}",
    "~": "\\textasciitilde{}",
    "^": "\\textasciicircum{}",
    "–": "--",
}


def tex(text: object) -> str:
    """Escape LaTeX's special characters in data (single pass, so replacements are not re-escaped)."""
    return "".join(_TEX_ESCAPES.get(ch, ch) for ch in str(text))


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_records(directory: Path) -> list[dict]:
    """Every record JSON in ``directory``, sorted by filename."""
    return [_read_json(p) for p in sorted(directory.glob("*.json"))]


def _run_id_of(cell: Mapping) -> str:
    # A cell's record is a disk path .../runs/<run_id>/record.json.
    return Path(cell["record"]).parent.name


def official_records(readout: Mapping, records: Sequence[dict]) -> tuple[list[dict], list[dict]]:
    """(records referenced by the readout's cells in cell order, the unreferenced rest by run_id)."""
    by_id = {r["run_id"]: r for r in records}
    if len(by_id) != len(records):
        raise ValueError("duplicate run_id among records")
    keys = [c["key"] for c in readout["cells"]]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate cell key in readout")
    official = []
    for cell in readout["cells"]:
        run_id = _run_id_of(cell)
        if run_id not in by_id:
            raise ValueError(f"cell {cell['key']}: record {run_id} not found")
        record = by_id[run_id]
        if record["capability"] != cell["capability"]:
            raise ValueError(f"cell {cell['key']}: record {run_id} has another capability")
        official.append(record)
    referenced = {r["run_id"] for r in official}
    unreferenced = sorted((r for r in records if r["run_id"] not in referenced), key=lambda r: r["run_id"])
    return official, unreferenced


def execution_outcome(record: Mapping) -> str:
    """One record's key in ``_SPLIT_KEYS``: ``first_pass``, ``after_evolution`` or ``failed`` (the rule of
    ``execution_split``)."""
    selection = record["selection"]
    if record["status"] != "passed" or selection is None:
        return "failed"
    return "first_pass" if selection["execution_index"] == 0 else "after_evolution"


def run_key(record: Mapping, matrix: str) -> str:
    """``c<cap>/<set>/<seed>`` of a Stage 3.1 cell, ``<task>/<seed>`` of a site run."""
    if matrix == "site":
        return f"{record['task_id']}/{record['seed']}"
    return f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}"


def cell_runs(readout: Mapping, records: Sequence[dict]) -> list[tuple[Mapping, dict]]:
    """(cell, its official record) in cell order; a cell whose verdict disagrees with its record's
    ``execution_outcome`` raises ``ValueError``."""
    official, _ = official_records(readout, records)
    pairs = list(zip(readout["cells"], official, strict=True))
    for cell, record in pairs:
        if (cell["verdict"] == "pass") != (execution_outcome(record) != "failed"):
            raise ValueError(f"cell {cell['key']}: verdict {cell['verdict']!r} disagrees with its record")
    return pairs


def execution_split(records: Sequence[dict]) -> dict[int, dict[str, int]]:
    """Per capability: passed on the first executed candidate, passed after evolution, or failed.

    A record counts as passed only if ``status == "passed"``; passed records split on
    ``selection.execution_index`` (0: first pass, > 0: after evolution); everything else is
    failed. This is stricter than the plan's literal definition (``selection is None`` means
    failed), because a selected candidate can still fail the cell: in c04/O1/22 execution 0
    was selected but its replay lost the verdict, so the official verdict is fail.
    """
    split: dict[int, dict[str, int]] = {}
    for record in records:
        counts = split.setdefault(record["capability"], dict.fromkeys(_SPLIT_KEYS, 0))
        counts[execution_outcome(record)] += 1
    return dict(sorted(split.items()))


def _per_capability(
    readout: Mapping, records: Sequence[dict], classification: Mapping[str, str]
) -> dict[int, dict]:
    """Checked per-capability counts; raises rather than return inconsistent numbers."""
    cells = readout["cells"]
    failing = {c["key"] for c in cells if c["verdict"] != "pass"}
    if set(classification) != failing:
        diff = sorted(set(classification) ^ failing)
        raise ValueError(f"classification does not match the failing cells: {', '.join(diff)}")
    bad = sorted(k for k, v in classification.items() if v not in CLASSES)
    if bad:
        raise ValueError(f"unknown failure class for: {', '.join(bad)}")
    official, _ = official_records(readout, records)
    split = execution_split(official)
    rows = {}
    for cap in CAPABILITY_NAMES:
        mine = [c for c in cells if c["capability"] == cap]
        passed = sum(c["verdict"] == "pass" for c in mine)
        s = split.get(cap, dict.fromkeys(_SPLIT_KEYS, 0))
        if passed != s["first_pass"] + s["after_evolution"] or len(mine) - passed != s["failed"]:
            raise ValueError(f"capability {cap}: readout passes {passed} disagree with records {s}")
        classes = Counter(classification[c["key"]] for c in mine if c["verdict"] != "pass")
        rows[cap] = {
            "name": CAPABILITY_NAMES[cap],
            "pass": passed,
            "total": len(mine),
            **s,
            "classes": {k: classes[k] for k in CLASSES},
        }
    return rows


def _row(label: str, d: Mapping) -> str:
    cells = [f"{d['pass']}/{d['total']}", d["first_pass"], d["after_evolution"]]
    cells += [d["classes"][k] for k in CLASSES]
    return f"{label} & " + " & ".join(str(c) for c in cells) + " \\\\"


def _total(rows: Mapping[int, Mapping]) -> dict:
    keys = ("pass", "total", *_SPLIT_KEYS)
    out = {k: sum(r[k] for r in rows.values()) for k in keys}
    out["classes"] = {k: sum(r["classes"][k] for r in rows.values()) for k in CLASSES}
    return out


def capability_rows(
    readout: Mapping, records: Sequence[dict], classification: Mapping[str, FailureClass]
) -> tuple[dict[int, dict], dict]:
    """(per-capability rows, total) of Table 3.1, checked as for ``capability_table_tex``."""
    rows = _per_capability(readout, records, classification)
    return rows, _total(rows)


def capability_table_tex(
    readout: dict, records: Sequence[dict], classification: Mapping[str, FailureClass]
) -> str:
    rows, total = capability_rows(readout, records, classification)
    body = "\n".join(_row(tex(f"{cap} {r['name']}"), r) for cap, r in rows.items())
    return rf"""\begin{{table*}}[t]
\centering
\small
\caption{{Stage 3.1 results per capability (task sets C, O1, O2 $\times$ 3 seeds, verdicts recomputed from raw evidence). First pass / after evolution: the passing candidate was the first executed / a later, evolved one. Failed cells by cause: honest, verifier false positive (a safety violation the run did not commit), unwinnable.}}
\label{{tab:stage31}}
\begin{{tabular}}{{lrrrrrr}}
\toprule
 & & & & \multicolumn{{3}}{{c}}{{Failed}} \\
\cmidrule(lr){{5-7}}
Capability & Passed & First pass & After evolution & Honest & Verifier false pos. & Unwinnable \\
\midrule
{body}
\midrule
{_row("Total", total)}
\bottomrule
\end{{tabular}}
\end{{table*}}
"""


def _pair_class(on: bool, off: bool) -> str:
    if on and off:
        return "both"
    if on:
        return "on_only"
    if off:
        return "off_only"
    return "neither"


def mev_summary(comparison: dict) -> dict[str, object]:
    """Raw MEV numbers (memory on vs. off), checked against each pair's ``discordant`` label.

    ``safety_regressions_on``: pairs whose memory-on arm recorded at least one safety violation and
    whose memory-off arm none (checked against the length of the comparison's own
    ``safety_regressions`` list); ``safety_regressions_off``: the reverse. ``safety_violation_tasks_on``
    / ``_off`` (raw) count the pairs whose memory-on / memory-off arm recorded any safety violation.
    """
    pairs = comparison["comparison"]["pairs"]
    classes = Counter()
    for pair in pairs:
        cls = _pair_class(pair["on"]["repaired"], pair["off"]["repaired"])
        if cls != pair["discordant"]:
            raise ValueError(f"pair {pair['task_id']}: discordant {pair['discordant']!r}, expected {cls!r}")
        classes[cls] += 1
    tokens_on = sum(p["on"]["total_tokens"] for p in pairs)
    tokens_off = sum(p["off"]["total_tokens"] for p in pairs)
    ratio = tokens_on / tokens_off
    violated = [(bool(p["on"]["safety_violations"]), bool(p["off"]["safety_violations"])) for p in pairs]
    regressions_on = sum(on and not off for on, off in violated)
    regressions_off = sum(off and not on for on, off in violated)
    listed = len(comparison["comparison"]["safety_regressions"])
    if regressions_on != listed:
        raise ValueError(
            f"{regressions_on} pairs regress in safety with memory on, but safety_regressions lists {listed}"
        )
    return {
        "pairs": len(pairs),
        "repaired_on": sum(p["on"]["repaired"] for p in pairs),
        "repaired_off": sum(p["off"]["repaired"] for p in pairs),
        "both": classes["both"],
        "neither": classes["neither"],
        "on_only": classes["on_only"],
        "off_only": classes["off_only"],
        "tokens_on": tokens_on,
        "tokens_off": tokens_off,
        "token_ratio_on_over_off": round(ratio, 6),
        "token_increase_pct": round(100 * (ratio - 1), 6),
        "safety_regressions_on": regressions_on,
        "safety_regressions_off": regressions_off,
        "safety_violation_tasks_on": sum(bool(p["on"]["safety_violations"]) for p in pairs),
        "safety_violation_tasks_off": sum(bool(p["off"]["safety_violations"]) for p in pairs),
    }


def load_stage31(directory: Path) -> dict:
    """All Stage 3.1 inputs from ``data/stage31/``."""
    return {
        "readout": _read_json(directory / "readout.json"),
        "records": load_records(directory / "records"),
        "classification": _read_json(directory / "classification.json"),
        "comparison": _read_json(directory / "mev_comparison.json"),
        "gate": _read_json(directory / "gate_record.json"),
        "adversarial": _read_json(directory / "adversarial.json"),
        "closure": _read_json(directory / "adversarial_closure.json"),
        "gate_sha256": sha256_file(directory / "gate_record.json"),
        **{f"design_{part}": _read_json(directory / f"design_{part}.json") for part in _DESIGN_PARTS},
    }


def _design(inputs: Mapping) -> dict:
    """Stage 3.1 code constants (exported from the old repo by ``analysis.export_pilot_design``)."""
    core = inputs["design_core"]["constants"]
    return {
        "max_executions": core["MAX_EXECUTIONS"],
        "compile_samples": inputs["design_compile"]["constants"]["COMPILE_SAMPLES"],
        "mev_evolution_rounds": inputs["design_memory"]["constants"]["MEMORY_ROUNDS"],
        "stage31_seeds": list(core["STAGE31_SEEDS"]),
    }


def _hash_json(value: object) -> str:
    """sha256 of the canonical JSON of ``value`` (the old repo's ``scenelab.contracts.common.hash_json``)."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _refuse(message: str) -> ValueError:
    return ValueError(f"adversarial record: {message}")


def adversarial_summary(gate: Mapping, record: Mapping, closure: Mapping) -> dict:
    """The gate's adversarial check and the Stage 3.1 adversarial record behind it.

    The gate check must be closed: every required case detected, none failed, check passed.
    ``n`` is the number of required cases (``detail.required``), ``detected`` those the verifier
    caught (``detail.closed``); ``closed`` / ``required`` keep the gate record's own names. The record
    (``stage31-adversarial/v2``) must be self-consistent (both hashes recompute, every forgery of exactly
    one evidence kind and detected, counts as stated) and agree with the gate and with the case lists
    exported from the old repo's ``closure.py`` (``closure``): its real-bytes cases and synthetic cases
    are those lists, and together their required classes are exactly the closed ones. Counts the forgeries
    by evidence kind and the required classes by the kind of forgery that closes them.
    """
    checks = [c for c in gate["checks"] if c["check_id"] == "adversarial"]
    if len(checks) != 1:
        raise ValueError(f"gate record has {len(checks)} adversarial checks, expected 1")
    check = checks[0]
    detail = check["detail"]
    closed, required, failures = detail["closed"], detail["required"], detail["failures"]
    if not check["passed"] or closed != required or failures != 0:
        raise ValueError(
            f"adversarial check not closed: passed={check['passed']!r}, closed {closed} of {required}, "
            f"failures {failures}"
        )
    if detail["source"] != ADVERSARIAL_SOURCE:
        raise _refuse(f"gate source {detail['source']!r}, expected {ADVERSARIAL_SOURCE}")
    if record["schema_version"] != ADVERSARIAL_SCHEMA:
        raise _refuse(f"schema_version {record['schema_version']!r}, expected {ADVERSARIAL_SCHEMA}")
    if record["required_cases_sha256"] != _hash_json(record["required_cases"]):
        raise _refuse("required_cases_sha256 does not recompute")
    if record["report_sha256"] != _hash_json({k: v for k, v in record.items() if k != "report_sha256"}):
        raise _refuse("report_sha256 does not recompute")
    results = record["results"]
    real = [r for r in results if set(r) == _REAL_BYTES_KEYS]
    synthetic = [r for r in results if set(r) == _SYNTHETIC_KEYS and r["kind"] == "synthetic"]
    if len(real) + len(synthetic) != len(results):
        raise _refuse(
            f"a result is neither real-bytes (keys {sorted(_REAL_BYTES_KEYS)}) nor synthetic "
            f"(keys {sorted(_SYNTHETIC_KEYS)}, kind synthetic)"
        )
    ids = [r["case_id"] for r in results]
    if len(set(ids)) != len(ids):
        raise _refuse(f"duplicate case ids {sorted(i for i, n in Counter(ids).items() if n > 1)}")
    kinds = record["evidence_kinds"]
    if kinds != {"real_bytes": len(real), "synthetic": len(synthetic)}:
        raise _refuse(f"evidence_kinds {kinds} != {len(real)} real-bytes and {len(synthetic)} synthetic")
    if not all(r["detected"] is True for r in results):
        raise _refuse("a forgery was not detected")
    if record["failures"] != [] or record["pending"] != [] or record["passed"] is not True:
        raise _refuse("failures, pending or passed: the record is not closed")
    if record["unsupported_prompts"]["passed"] is not True:
        raise _refuse("unsupported_prompts did not pass")
    record_closed, record_required = record["closed"], record["required_cases"]
    if len(set(record_closed)) != len(record_closed) or len(set(record_required)) != len(record_required):
        raise _refuse("duplicates in closed or required_cases")
    if set(record_closed) != set(record_required):
        raise _refuse("closed != required_cases")
    if not len(record_closed) == required == closed:
        raise _refuse(f"{len(record_closed)} closed cases, the gate has {closed} of {required}")
    if list(closure["required_cases"]) != record_required:
        raise _refuse("required_cases differ from the exported closure.py REQUIRED_CASES")
    real_cases = {(r["case_id"], r["row"], r["artifact"]) for r in real}
    exported = {(c["case_id"], c["row"], c["artifact"]) for c in closure["cases"]}
    if real_cases != exported or len(real_cases) != len(real):
        raise _refuse("real-bytes cases differ from the exported closure.py CASES")
    if [r["case_id"] for r in synthetic] != [c["case_id"] for c in closure["synthetic_cases"]]:
        raise _refuse("synthetic cases differ from the exported closure.py SYNTHETIC_CASES")
    real_classes = {closure["closes"][r["case_id"]] for r in real if r["case_id"] in closure["closes"]}
    synthetic_classes = {c["class"] for c in closure["synthetic_cases"]}
    if real_classes & synthetic_classes:
        raise _refuse(f"classes closed by both kinds: {sorted(real_classes & synthetic_classes)}")
    if real_classes | synthetic_classes != set(record_closed):
        raise _refuse("real-bytes and synthetic classes together are not the closed classes")
    rows = sorted({r["row"] for r in real})
    if rows != sorted({int(cls.split(":")[0]) for cls in real_classes}):
        raise _refuse(f"real-bytes rows {rows} differ from the rows of the classes they close")
    return {
        "closed": closed,
        "required": required,
        "n": required,
        "detected": closed,
        "forgeries": len(results),
        "real_bytes": len(real),
        "synthetic": len(synthetic),
        "real_bytes_capabilities": rows,
        "real_bytes_classes": len(real_classes),
        "synthetic_only_classes": len(set(record_closed) - real_classes),
    }


# Run outcome codes counted in stage31.json (the typed rejections), keyed as in the records.
COUNTED_OUTCOMES: Final = ("MODEL_REFUSAL", "UNSUPPORTED_CAPABILITY")


def _gate_check(gate: Mapping, check_id: str) -> Mapping:
    checks = [c for c in gate["checks"] if c["check_id"] == check_id]
    if len(checks) != 1:
        raise ValueError(f"gate record has {len(checks)} {check_id} checks, expected 1")
    return checks[0]


def _episodes(gate: Mapping, official: Sequence[Mapping]) -> dict[str, int]:
    """Executed episodes of the official runs, those passing compile fidelity, and evidence-replay
    mismatches (verdicts recomputed from the raw evidence that differ from the stored ones); the
    records and the gate's compile_fidelity and evidence_replay checks must agree."""
    executions = [e for r in official for e in r["executions"]]
    fidelity_pass = sum(e["verification"]["compile_fidelity"] is True for e in executions)
    fidelity, replay = _gate_check(gate, "compile_fidelity"), _gate_check(gate, "evidence_replay")
    if fidelity["detail"]["episodes"] != len(executions):
        raise ValueError(
            f"gate compile_fidelity covers {fidelity['detail']['episodes']} episodes, "
            f"the records {len(executions)}"
        )
    if fidelity["passed"] != (fidelity_pass == len(executions)):
        raise ValueError(
            f"gate compile_fidelity passed={fidelity['passed']!r}, records {fidelity_pass}/{len(executions)}"
        )
    detail = replay["detail"]
    mismatches = len(detail["mismatches"]) + len(detail["missing_or_unreadable"])
    if detail["checked_executions"] != len(executions):
        raise ValueError(
            f"gate evidence_replay checked {detail['checked_executions']} executions, "
            f"the records have {len(executions)}"
        )
    if replay["passed"] != (mismatches == 0):
        raise ValueError(f"gate evidence_replay passed={replay['passed']!r} with {mismatches} mismatches")
    return {
        "total": len(executions),
        "compile_fidelity_pass": fidelity_pass,
        "evidence_replay_mismatches": mismatches,
    }


def stage31_summary(inputs: Mapping) -> dict:
    """All Stage 3.1 numbers as plain data for stage31.json."""
    readout, records = inputs["readout"], inputs["records"]
    rows = _per_capability(readout, records, inputs["classification"])
    total = _total(rows)
    official, unreferenced = official_records(readout, records)
    gate = inputs["gate"]
    outcomes = Counter(r["outcome_code"] for r in official if r["status"] != "passed")
    by_set = {}
    for kind in TASK_SETS:
        mine = [c for c in readout["cells"] if c["task_kind"] == kind]
        by_set[kind] = {"pass": sum(c["verdict"] == "pass" for c in mine), "total": len(mine)}
    design = _design(inputs)
    seeds = sorted({c["seed"] for c in readout["cells"]})
    if seeds != design["stage31_seeds"]:
        raise ValueError(f"readout seeds {seeds} != STAGE31_SEEDS {design['stage31_seeds']} (core.py)")
    return {
        "totals": {
            "cells": total["total"],
            "pass": total["pass"],
            "fail": total["total"] - total["pass"],
            "first_pass": total["first_pass"],
            "after_evolution": total["after_evolution"],
            "first_fail": total["total"] - total["first_pass"],
            "classes": total["classes"],
        },
        "failed_outcomes": {code: outcomes[code] for code in COUNTED_OUTCOMES},
        "episodes": _episodes(gate, official),
        "by_capability": {str(cap): r for cap, r in rows.items()},
        "by_task_set": by_set,
        "mev": mev_summary(inputs["comparison"]),
        "unreferenced_records": [{"run_id": r["run_id"], "status": r["status"]} for r in unreferenced],
        "gate_record": {
            "gate_id": gate["gate_id"],
            "complete": gate["complete"],
            "signed": gate["signed"],
            "sha256": inputs["gate_sha256"],
        },
        "n_capabilities": len({c["capability"] for c in readout["cells"]}),
        "seeds": seeds,
        "adversarial": adversarial_summary(gate, inputs["adversarial"], inputs["closure"]),
        "design": design,
    }
