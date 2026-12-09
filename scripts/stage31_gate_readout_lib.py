"""The gate-week readout: one pass over a run directory, every cell re-verified from raw bytes.

``rc1_plan.md`` 4.1 asks the rehearsal for a readout: each cell re-verified from raw bytes, a table by capability, and
each failure classed honest, infrastructure or defect.  The official run needs the same.  This module builds it and
``scripts/stage31_gate_readout.py`` is its one command.

What it reads:

* a benchmark run directory (``ledger.jsonl`` plus the ``stage31-run/v1`` records it points at, ``run_record`` in the
  matrix ledger and ``record`` in the reference ledger), or
* bare evidence directories (``job.json`` + ``summary.json``), the RC0 re-count layout.

What it does with them:

* re-runs the V3 verifier over every execution's immutable job and evidence bytes under the code and lock now checked
  out (the same call ``scenelab verify-stage31`` makes) and compares the result with the stored verdict;
* decides each cell's verdict with the gate's own selection rule (``verify_stage31._selection_ok``), on the
  *recomputed* verdicts;
* classes every failing cell.  The rules are mechanical; the class is a first reading, and E reads each cell:
  **infrastructure** when the cell's reason names a retryable reason of ``stage31_infra_policy_v1``; **defect** when the
  cell needs the attention of the operator (``harness_defect``, status ``attention``), when a stored verdict does not
  survive re-verification, when the verifier raised or reported an error, or when the evidence failed its integrity
  check; **honest** otherwise (the agent's candidate really failed a predicate, or no candidate was found);
* counts the infrastructure retries from the logs (the ledger's ``infra_failed`` rows and each record's ``retries``);
* flags a cell that ran twice to a verdict (the official run allows no functional re-run).

It never writes a gate record and never signs anything.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, cast

from scenelab.commands.verify_stage31 import (
    _selection_ok,
    _verdict_payload,
    _verification_ok,
)
from scenelab.contracts.common import loads_strict
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.matrix import Matrix, official_matrix, rehearsal_matrix
from scenelab.verify_v3.strictness import strictness_problems

SCHEMA: Final = "stage31-gate-readout/v1"
PUBLIC_TASK_SETS: Final = ("C", "D", "D-fail", "MEV-dev", "MEV")
TASK_ORDER: Final = {
    "C": 0,
    "R1": 1,
    "R2": 2,
    "O1": 3,
    "O2": 4,
    "W1": 5,
    "W2": 6,
    "W3": 7,
    "WD": 8,
    "W4": 9,
    "W5": 10,
    "W6": 11,
    "W7": 12,
    "W8": 13,
    "W9": 14,
    "W10": 15,
}
UNLISTED_TASK_RANK: Final = len(TASK_ORDER)
CLASSES: Final = ("honest", "infrastructure", "defect")
_BUNDLE_SEED = re.compile(r"-s(\d+)$")


class ReadoutRefused(ValueError):
    """The readout would be built on a verifier that is lenient: it must not stand in for a gate input."""


@dataclass(frozen=True)
class ExecutionRef:
    evidence_dir: str
    purpose: str
    candidate_id: str | None
    stored: Mapping[str, Any] | None


@dataclass(frozen=True)
class Cell:
    key: str
    capability: int
    task_kind: str
    seed: int | None
    attempt: int | None
    task_id: str
    status: str
    outcome_code: str | None
    reason: str
    record_path: str | None
    record: Mapping[str, Any] | None
    executions: tuple[ExecutionRef, ...]
    mode: str = "counted"


@dataclass
class Loaded:
    cells: list[Cell]
    infra_rows: list[dict[str, Any]] = field(default_factory=list)
    attention_rows: list[dict[str, Any]] = field(default_factory=list)
    header: dict[str, Any] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    source: str = ""
    layout: str = "records"
    ledger_sha256: str | None = None


@dataclass(frozen=True)
class ExecutionJob:
    cell: str
    task_id: str
    evidence_dir: str
    purpose: str
    mode: str
    stored: Mapping[str, Any] | None


@dataclass(frozen=True)
class Reverified:
    payload: Mapping[str, Any] | None
    exception: str | None = None


Reverifier = Callable[[ExecutionJob], Reverified]


# ---------------------------------------------------------------------------------------------------------------
# loading


def _sha256_file(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell_key(capability: int, task: str, seed: int | None) -> str:
    return f"c{capability:02d}/{task}/{seed if seed is not None else '?'}"


def _int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _resolve(path_value: Any, out: Path) -> Path | None:
    if not isinstance(path_value, str) or not path_value:
        return None
    path = Path(path_value)
    return path if path.is_absolute() else out / path


def load_run_directory(out: Path) -> Loaded:
    """Read ``out/ledger.jsonl`` and every run record it names."""
    ledger = out / "ledger.jsonl"
    loaded = Loaded(cells=[], source=str(out), layout="records")
    if not ledger.is_file():
        loaded.problems.append(f"{ledger} is missing")
        return loaded
    loaded.ledger_sha256 = _sha256_file(ledger)
    for number, raw in enumerate(ledger.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            row = loads_strict(raw)
        except ValueError as exc:
            loaded.problems.append(f"ledger line {number}: {exc}")
            continue
        if not isinstance(row, dict):
            loaded.problems.append(f"ledger line {number}: not an object")
            continue
        kind = row.get("type")
        if kind == "header":
            loaded.header = row
        elif kind == "attention":
            loaded.attention_rows.append(row)
        elif kind == "attempt":
            if row.get("status") == "infra_failed":
                loaded.infra_rows.append(row)
                continue
            if row.get("kind") not in (None, "seed_evaluation"):
                continue  # a reference document row, not an evaluation
            path = _resolve(row.get("run_record") or row.get("record"), out)
            if path is None:
                continue
            cell = _cell_from_row(row, path, loaded)
            if cell is not None:
                loaded.cells.append(cell)
    return loaded


def _cell_from_row(row: Mapping[str, Any], path: Path, loaded: Loaded) -> Cell | None:
    try:
        record = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        loaded.problems.append(f"{path}: unreadable run record ({exc})")
        return None
    if not isinstance(record, dict) or record.get("schema_version") != "stage31-run/v1":
        loaded.problems.append(f"{path}: not a stage31-run/v1 record")
        return None
    capability = _int_or_none(record.get("capability"))
    if capability is None:
        loaded.problems.append(f"{path}: the record has no capability")
        return None
    task = str(record.get("task_kind") or "?")
    seed = _int_or_none(record.get("seed"))
    key = row["cell"] if isinstance(row.get("cell"), str) else _cell_key(capability, task, seed)
    executions = tuple(
        ExecutionRef(
            evidence_dir=str(execution.get("evidence_dir") or ""),
            purpose=str(execution.get("purpose") or "hazard"),
            candidate_id=execution.get("candidate_id"),
            stored=execution.get("verification")
            if isinstance(execution.get("verification"), dict)
            else None,
        )
        for execution in record.get("executions") or []
        if isinstance(execution, dict)
    )
    return Cell(
        key=key,
        capability=capability,
        task_kind=task,
        seed=seed,
        attempt=_int_or_none(row.get("attempt")),
        task_id=str(record.get("task_id") or ""),
        status=str(record.get("status") or ""),
        outcome_code=record.get("outcome_code"),
        reason=str(record.get("reason") or ""),
        record_path=str(path),
        record=record,
        executions=executions,
    )


def load_evidence_directories(paths: Iterable[Path], *, retained: bool) -> Loaded:
    """Bare evidence directories: each holds ``job.json`` and ``summary.json`` and is one cell."""
    loaded = Loaded(cells=[], source="evidence directories", layout="evidence")
    for path in sorted(paths):
        try:
            job = loads_strict((path / "job.json").read_bytes())
        except (OSError, ValueError) as exc:
            loaded.problems.append(f"{path}: job.json unreadable ({exc})")
            continue
        capability = _int_or_none(job.get("capability")) if isinstance(job, dict) else None
        if capability is None:
            loaded.problems.append(f"{path}: job.json has no capability")
            continue
        found = _BUNDLE_SEED.search(path.name)
        seed = int(found.group(1)) if found else None
        loaded.cells.append(
            Cell(
                key=_cell_key(capability, "C", seed),
                capability=capability,
                task_kind="C",
                seed=seed,
                attempt=None,
                task_id=str(job.get("task_id") or ""),
                status="bundle",
                outcome_code=None,
                reason="",
                record_path=None,
                record=None,
                executions=(ExecutionRef(str(path), "hazard", job.get("candidate_id"), None),),
                mode="retained" if retained else "counted",
            )
        )
    return loaded


# ---------------------------------------------------------------------------------------------------------------
# re-verification


class RealReverifier:
    """Re-run the V3 verifier on one execution's bytes (picklable, so it runs in worker processes)."""

    def __init__(self, task_paths: Sequence[Path]) -> None:
        self.task_paths = tuple(str(path) for path in task_paths)
        self._tasks: dict[str, Any] | None = None

    def __getstate__(self) -> dict[str, Any]:
        return {"task_paths": self.task_paths, "_tasks": None}

    def tasks(self) -> dict[str, Any]:
        if self._tasks is None:
            from scenelab.stage31.task_sets import load_task_set

            self._tasks = {
                spec.task_id: spec.to_task()
                for path in self.task_paths
                for spec in load_task_set(Path(path), validate_truth=True).tasks
            }
        return self._tasks

    def __call__(self, job: ExecutionJob) -> Reverified:
        from scenelab.stage31.core import Candidate
        from scenelab.verify_v3.api import verify_episode

        task = self.tasks().get(job.task_id)
        if task is None:
            return Reverified(None, f"task {job.task_id!r} was not supplied")
        evidence = Path(job.evidence_dir)
        if not evidence.is_absolute():
            evidence = Path.cwd() / evidence
        try:
            job_doc = loads_strict((evidence / "job.json").read_bytes())
            summary = loads_strict((evidence / "summary.json").read_bytes())
            if not isinstance(job_doc, dict) or not isinstance(summary, dict):
                raise ValueError("job or summary is not an object")
            scene = job_doc.get("scene")
            candidate_id = job_doc.get("candidate_id")
            if not isinstance(scene, dict) or not isinstance(candidate_id, str):
                raise ValueError("job lacks a candidate scene")
            goal = job_doc.get("goal")
            verification = verify_episode(
                task=task,
                candidate=Candidate(candidate_id, scene),
                goal=goal if isinstance(goal, dict) else None,
                purpose=cast(Any, job.purpose),
                evidence_dir=evidence,
                summary=summary,
                require_capability_files=(job.mode == "counted"),
            )
        except Exception as exc:  # the readout reports every failure to re-verify; none stops it
            return Reverified(None, f"{type(exc).__name__}: {exc}"[:300])
        return Reverified(
            {
                "predicates": dict(verification.predicates),
                "compile_fidelity": verification.compile_fidelity,
                "safety_violation": verification.safety_violation,
                "control_passed": verification.control_passed,
                "metrics": dict(verification.metrics),
                "outcome_code": verification.outcome_code,
                "control_outcome_code": verification.control_outcome_code,
                "error": verification.error,
            }
        )


def _run_all(jobs_list: list[ExecutionJob], reverify: Reverifier, workers: int) -> list[Reverified]:
    if workers <= 1 or len(jobs_list) <= 1:
        return [reverify(job) for job in jobs_list]
    from multiprocessing import get_context

    with get_context("fork").Pool(workers, maxtasksperchild=25) as pool:
        return list(pool.imap(reverify, jobs_list, chunksize=1))


# ---------------------------------------------------------------------------------------------------------------
# classing


def failed_names(payload: Mapping[str, Any]) -> list[str]:
    """What is wrong with one recomputed verdict, by name."""
    names = [name for name, value in (payload.get("predicates") or {}).items() if value is not True]
    if payload.get("compile_fidelity") is not True:
        names.append("compile_fidelity")
    if payload.get("safety_violation") is not None:
        names.append(f"safety_violation={payload['safety_violation']}")
    if payload.get("control_passed") is False:
        names.append("control_passed")
    if payload.get("error") is not None:
        names.append(f"error={payload['error']}")
    return sorted(names)


def _metrics_for(names: Sequence[str], metrics: Mapping[str, Any]) -> dict[str, Any]:
    """The metrics that share a leading word with a failed predicate (a heuristic pointer, not the predicate's inputs)."""
    prefixes = {name.split("=")[0].split("_")[0] for name in names}
    prefixes = {p for p in prefixes if len(p) >= 4}
    picked = {
        key: value
        for key, value in sorted(metrics.items())
        if any(key == p or key.startswith(p + "_") for p in prefixes)
    }
    return dict(list(picked.items())[:16])


def _differing_fields(stored: Mapping[str, Any], recomputed: Mapping[str, Any]) -> list[str]:
    """The fields of two verdict payloads that differ, down to each predicate and metric."""
    a, b = _verdict_payload(stored), _verdict_payload(recomputed)
    fields: list[str] = []
    for key in sorted(set(a) | set(b)):
        if a.get(key) == b.get(key):
            continue
        if key in {"predicates", "metrics"}:
            left, right = a.get(key) or {}, b.get(key) or {}
            fields += [
                f"{key}.{name}"
                for name in sorted(set(left) | set(right))
                if left.get(name) != right.get(name)
            ]
        else:
            fields.append(key)
    return fields


def _reason_code(reason: str) -> str:
    return reason.split(":", 1)[0].strip()


def _classify(
    cell: Cell,
    results: Sequence[Reverified],
    policy: InfraPolicy,
    *,
    metrics_drift_allowed: bool = False,
) -> dict[str, Any]:
    """One cell's verdict, failure class and the evidence for both."""
    payloads = [result.payload for result in results]
    exceptions = [
        f"{ref.purpose} {ref.evidence_dir}: {result.exception}"
        for ref, result in zip(cell.executions, results, strict=True)
        if result.exception is not None
    ]
    differing: dict[str, list[str]] = {}
    for ref, result in zip(cell.executions, results, strict=True):
        if result.payload is not None and ref.stored is not None:
            fields = _differing_fields(ref.stored, result.payload)
            if fields:
                differing[ref.evidence_dir] = fields
    drift_only = {
        path
        for path, fields in differing.items()
        if all(field.startswith("metrics.") for field in fields)
    }
    tolerated = drift_only if metrics_drift_allowed else set()
    mismatched = [path for path in differing if path not in tolerated]
    mismatch_fields = sorted({f for fields in differing.values() for f in fields})
    metrics_only = bool(mismatched) and all(path in drift_only for path in mismatched)
    integrity = [
        ref.evidence_dir
        for ref, result in zip(cell.executions, results, strict=True)
        if result.payload is not None
        and (result.payload.get("predicates") or {}).get("evidence_integrity") is False
    ]
    errors = [
        f"{ref.purpose}: {result.payload['error']}"
        for ref, result in zip(cell.executions, results, strict=True)
        if result.payload is not None and result.payload.get("error") is not None
    ]

    ok_by_execution = [
        payload is not None and _verification_ok(_verdict_payload(payload), cell.capability)
        for payload in payloads
    ]
    if cell.record is not None:
        patched = dict(cell.record)
        patched["executions"] = [
            {**dict(execution), "verification": _verdict_payload(payload)}
            if payload is not None
            else {**dict(execution), "verification": {}}
            for execution, payload in zip(
                cell.record.get("executions") or [], payloads, strict=True
            )
        ]
        recomputed_ok = _selection_ok(patched)
        stored_passed = cell.status == "passed"
    else:
        recomputed_ok = bool(ok_by_execution) and all(ok_by_execution)
        stored_passed = None  # a bare bundle has no stored verdict to contradict

    code = _reason_code(cell.reason)
    contradiction = stored_passed is True and not recomputed_ok

    failure_class: str | None = None
    why = ""
    if cell.status == "attention" or code in policy.attention_reasons:
        failure_class, why = "defect", f"the harness asked for attention ({cell.reason})"
    elif exceptions:
        failure_class, why = "defect", "re-verification raised: " + "; ".join(exceptions)
    elif integrity:
        failure_class, why = "defect", "evidence_integrity failed on " + ", ".join(integrity)
    elif errors:
        failure_class, why = "defect", "the verifier reported an error: " + "; ".join(errors)
    elif mismatched:
        failure_class, why = (
            "defect",
            f"the stored verdict does not match re-verification on {len(mismatched)} execution(s)"
            + (" (metrics only)" if metrics_only else "")
            + ": "
            + ", ".join(mismatch_fields[:6])
            + (" …" if len(mismatch_fields) > 6 else ""),
        )
    elif contradiction:
        failure_class, why = "defect", "the stored pass does not survive re-verification"
    elif not recomputed_ok or cell.status in {"failed", "attention"}:
        if code in policy.retryable_reasons:
            failure_class, why = "infrastructure", f"the cell ended on {code}"
        else:
            failure_class, why = "honest", cell.reason or "no candidate passed"

    verdict = "pass" if failure_class is None and recomputed_ok else "fail"
    if verdict == "pass" and stored_passed is False:
        failure_class, why, verdict = (
            "defect",
            "the stored status is not passed but re-verification passes",
            "fail",
        )

    failed_by_purpose: dict[str, list[str]] = {}
    for ref, payload, ok in zip(cell.executions, payloads, ok_by_execution, strict=True):
        if payload is None or ok:
            continue
        names = failed_names(payload)
        failed_by_purpose.setdefault(ref.purpose, [])
        failed_by_purpose[ref.purpose] = sorted(set(failed_by_purpose[ref.purpose]) | set(names))
    evidence: list[str] = []
    if verdict == "fail":
        failing = [
            ref.evidence_dir
            for ref, ok in zip(cell.executions, ok_by_execution, strict=True)
            if not ok
        ]
        evidence = failing or [ref.evidence_dir for ref in cell.executions]
    detail: list[dict[str, Any]] = []
    hints: list[str] = []
    if verdict == "fail":
        for ref, payload, ok in zip(cell.executions, payloads, ok_by_execution, strict=True):
            if payload is None or ok:
                continue
            names = failed_names(payload)
            detail.append(
                {
                    "purpose": ref.purpose,
                    "evidence_dir": ref.evidence_dir,
                    "outcome_code": payload.get("outcome_code"),
                    "control_outcome_code": payload.get("control_outcome_code"),
                    "safety_violation": payload.get("safety_violation"),
                    "error": payload.get("error"),
                    "failed": names,
                    "metrics_for_failed": _metrics_for(names, payload.get("metrics") or {}),
                }
            )
        if cell.capability == 6 and any(
            "FELL" in (d["outcome_code"], d["control_outcome_code"]) for d in detail
        ):
            hints.append(
                "capability 6 with a FELL outcome: the DEC-120 far-shore crest roll is suspected;"
                " confirm from the telemetry (position at the fall) before it counts as that defect"
            )
    return {
        "detail": detail,
        "hints": hints,
        "key": cell.key,
        "capability": cell.capability,
        "task_kind": cell.task_kind,
        "seed": cell.seed,
        "attempt": cell.attempt,
        "task_id": cell.task_id,
        "stored_status": cell.status,
        "outcome_code": cell.outcome_code
        if cell.record is not None
        else next((p.get("outcome_code") for p in payloads if p is not None), None),
        "recomputed_outcomes": sorted(
            {str(p.get("outcome_code")) for p in payloads if p is not None}
        ),
        "reason": cell.reason,
        "verdict": verdict,
        "failure_class": failure_class,
        "why": why,
        "failed_predicates": failed_by_purpose,
        "mismatched_executions": len(mismatched),
        "mismatch_fields": mismatch_fields,
        "metrics_drift": bool(tolerated),
        "executions": len(cell.executions),
        "evidence": evidence,
        "record": cell.record_path,
    }


# ---------------------------------------------------------------------------------------------------------------
# infrastructure


def _infrastructure(
    loaded: Loaded, cells: Sequence[Cell], policy: InfraPolicy, *, flag_reruns: bool
) -> dict[str, Any]:
    ledger_reasons = Counter(str(row.get("reason")) for row in loaded.infra_rows)
    per_cell: Counter[str] = Counter()
    ledger_per_cell: Counter[str] = Counter()
    for row in loaded.infra_rows:
        key = str(row.get("cell"))
        per_cell[key] += 1
        ledger_per_cell[key] += 1
    record_reasons: Counter[str] = Counter()
    record_steps: Counter[str] = Counter()
    over_two: list[str] = sorted(
        key for key, n in ledger_per_cell.items() if n > policy.max_retries
    )
    for cell in loaded.cells:
        retries = [r for r in (cell.record or {}).get("retries") or [] if isinstance(r, dict)]
        for retry in retries:
            record_reasons[str(retry.get("reason"))] += 1
            record_steps[str(retry.get("step"))] += 1
        if retries:
            per_cell[cell.key] += len(retries)
        if len(retries) > policy.max_retries:
            over_two.append(cell.key)
    not_in_policy = sorted(
        {r for r in [*ledger_reasons, *record_reasons] if r not in policy.retryable_reasons}
    )
    seen = Counter(c.key for c in loaded.cells)
    reruns = sorted(key for key, n in seen.items() if n > 1)
    return {
        "ledger_infra_failed_rows": len(loaded.infra_rows),
        "ledger_by_reason": dict(sorted(ledger_reasons.items())),
        "record_retries": sum(record_reasons.values()),
        "record_by_reason": dict(sorted(record_reasons.items())),
        "record_by_step": dict(sorted(record_steps.items())),
        "cells_with_retries": dict(sorted(per_cell.items())),
        "attention_rows": len(loaded.attention_rows),
        "over_two_in_one_evaluation": sorted(set(over_two)),
        "not_in_frozen_policy": not_in_policy,
        "policy_ok": not over_two and not not_in_policy,
        "functional_reruns": reruns,
        "functional_reruns_flagged": flag_reruns,
        "retries_total": sum(per_cell.values()),
    }


# ---------------------------------------------------------------------------------------------------------------
# the readout


def detect_matrix(keys: Iterable[str]) -> Matrix | None:
    tasks = {key.split("/")[1] for key in keys if key.count("/") == 2}
    if tasks & {"O1", "O2"}:
        return official_matrix()
    if tasks & {"R1", "R2"}:
        return rehearsal_matrix()
    return None


def _kind_rank(task_kind: str) -> int:
    return TASK_ORDER.get(task_kind, UNLISTED_TASK_RANK)


def _sort_key(cell: Cell) -> tuple[int, int, int, int]:
    return (cell.capability, _kind_rank(cell.task_kind), cell.seed or 0, cell.attempt or 0)


def build_readout(
    loaded: Loaded,
    *,
    reverify: Reverifier,
    matrix: Matrix | None,
    jobs: int = 2,
    policy: InfraPolicy | None = None,
    metrics_drift_allowed: bool = False,
) -> dict[str, Any]:
    policy = policy or InfraPolicy.load()
    problems = list(loaded.problems)
    cells = sorted(loaded.cells, key=_sort_key)
    reruns_present = len({c.key for c in cells}) != len(cells)
    expected_keys: set[str] | None = None
    if matrix is not None:
        expected_keys = {cell.key for cell in matrix.cells}
        outside = sorted({c.key for c in cells if c.key not in expected_keys})
        problems += [f"{key}: not a cell of the {matrix.name} matrix" for key in outside]
        cells = [c for c in cells if c.key in expected_keys]
        # a cell that ran to a verdict twice is a functional re-run: only the last attempt counts
        runs = Counter(c.key for c in cells)
        problems += [
            f"{key}: ran to a verdict {n} times (a functional re-run)"
            for key, n in sorted(runs.items())
            if n > 1
        ]
        cells = sorted({c.key: c for c in cells}.values(), key=_sort_key)

    job_list: list[ExecutionJob] = []
    spans: list[tuple[int, int]] = []
    for cell in cells:
        start = len(job_list)
        job_list += [
            ExecutionJob(
                cell=cell.key,
                task_id=cell.task_id,
                evidence_dir=ref.evidence_dir,
                purpose=ref.purpose,
                mode=cell.mode,
                stored=ref.stored,
            )
            for ref in cell.executions
        ]
        spans.append((start, len(job_list)))
    results = _run_all(job_list, reverify, jobs)

    readouts = [
        _classify(cell, results[start:stop], policy, metrics_drift_allowed=metrics_drift_allowed)
        for cell, (start, stop) in zip(cells, spans, strict=True)
    ]

    by_capability: dict[str, dict[str, Any]] = {}
    capabilities = sorted(
        {c.capability for c in cells}
        | ({cell.capability for cell in matrix.cells} if matrix else set())
    )
    for capability in capabilities:
        mine = [r for r in readouts if r["capability"] == capability]
        expected = (
            sum(1 for cell in matrix.cells if cell.capability == capability)
            if matrix
            else len(mine)
        )
        outcomes = Counter(str(r["outcome_code"]) for r in mine)
        by_capability[str(capability)] = {
            "expected": expected,
            "complete": len(mine),
            "pending": expected - len(mine),
            "pass": sum(r["verdict"] == "pass" for r in mine),
            "fail": sum(r["verdict"] == "fail" for r in mine),
            **{name: sum(r["failure_class"] == name for r in mine) for name in CLASSES},
            "outcomes": dict(sorted(outcomes.items())),
        }

    pending = sorted(expected_keys - {r["key"] for r in readouts}) if expected_keys else []
    infrastructure = _infrastructure(loaded, loaded.cells, policy, flag_reruns=matrix is not None)
    if not infrastructure["policy_ok"]:
        problems.append("the infrastructure retries break the frozen policy")
    totals = {
        "cells": len(readouts),
        "pass": sum(r["verdict"] == "pass" for r in readouts),
        "fail": sum(r["verdict"] == "fail" for r in readouts),
        **{name: sum(r["failure_class"] == name for r in readouts) for name in CLASSES},
        "metrics_drift": sum(bool(r["metrics_drift"]) for r in readouts),
    }
    return {
        "schema": SCHEMA,
        "source": loaded.source,
        "layout": loaded.layout,
        "matrix": matrix.name if matrix else None,
        "ledger_sha256": loaded.ledger_sha256,
        "expected_cells": len(matrix.cells) if matrix else None,
        "pending_cells": len(pending),
        "pending": pending,
        "totals": totals,
        "by_capability": by_capability,
        "cells": readouts,
        "infrastructure": infrastructure,
        "functional_reruns_present": reruns_present,
        "problems": problems,
    }


def dumps(document: Mapping[str, Any]) -> str:
    return json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------------------------------------------
# provenance and the strictness gate


def check_strictness(*, allow_lenient: bool) -> list[str]:
    """The lenient switches now; refuse unless the caller says this is a stand-in run."""
    problems = strictness_problems()
    if problems and not allow_lenient:
        raise ReadoutRefused(
            "the verifier is not strict, so this readout cannot stand in for a gate input: "
            + "; ".join(problems)
            + " (--allow-lenient marks it a stand-in)"
        )
    return problems


def provenance(root: Path) -> dict[str, Any]:
    def git(*args: str) -> str | None:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
        return done.stdout.strip() if done.returncode == 0 else None

    lock = root / "config" / "stage31.lock.json"
    return {
        "lock_sha256": _sha256_file(lock) if lock.is_file() else None,
        "code_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain")),
    }


# ---------------------------------------------------------------------------------------------------------------
# Markdown

_SYMBOL = {None: "P", "honest": "H", "infrastructure": "I", "defect": "D"}


def _grid(readout: Mapping[str, Any]) -> list[str]:
    cells = readout["cells"]
    kinds = sorted({c["task_kind"] for c in cells}, key=_kind_rank)
    seeds = sorted({c["seed"] for c in cells if c["seed"] is not None})
    columns = [(kind, seed) for kind in kinds for seed in seeds]
    lines = [
        "| Cap | " + " | ".join(f"{kind}/{seed}" for kind, seed in columns) + " |",
        "|---|" + "---|" * len(columns),
    ]
    index = {(c["capability"], c["task_kind"], c["seed"]): c for c in cells}
    for capability in sorted(int(c) for c in readout["by_capability"]):
        marks = []
        for kind, seed in columns:
            cell = index.get((capability, kind, seed))
            marks.append("·" if cell is None else _SYMBOL[cell["failure_class"]])
        lines.append(f"| {capability} | " + " | ".join(marks) + " |")
    return lines


def _cell_text(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def render_markdown(readout: Mapping[str, Any]) -> str:
    totals = readout["totals"]
    lines = [
        "# Stage 3.1 gate readout",
        "",
        f"Source: `{readout['source']}` ({readout['layout']}); matrix: {readout['matrix'] or 'none (as found)'}.",
    ]
    prov = readout.get("provenance") or {}
    if prov:
        lines.append(
            f"Code `{(prov.get('code_commit') or '?')[:12]}`"
            f"{' (dirty)' if prov.get('git_dirty') else ''}; lock `{(prov.get('lock_sha256') or '?')[:12]}`;"
            f" strictness problems: {len(prov.get('strictness_problems') or [])}"
            f"{' (STAND-IN: lenient verifier)' if prov.get('strictness_problems') else ''}."
        )
    expected = readout["expected_cells"]
    lines += [
        "",
        f"**{totals['cells']} cells read"
        + (f" of {expected}" if expected is not None else "")
        + f"; pass {totals['pass']}, fail {totals['fail']} "
        f"(honest {totals['honest']}, infrastructure {totals['infrastructure']}, defect {totals['defect']}); "
        f"pending {readout['pending_cells']}.**"
        + (
            f" {totals['metrics_drift']} cell(s) differ from the stored metrics only (older stored code, tolerated)."
            if totals["metrics_drift"]
            else ""
        ),
        "",
        "## By capability",
        "",
        "| Cap | Expected | Complete | Pass | Fail | Honest | Infra | Defect | Pending | Outcomes |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for capability in sorted(int(c) for c in readout["by_capability"]):
        row = readout["by_capability"][str(capability)]
        outcomes = ", ".join(f"{k} {v}" for k, v in row["outcomes"].items())
        lines.append(
            f"| {capability} | {row['expected']} | {row['complete']} | {row['pass']} | {row['fail']} |"
            f" {row['honest']} | {row['infrastructure']} | {row['defect']} | {row['pending']} |"
            f" {_cell_text(outcomes)} |"
        )
    lines += [
        "",
        "## Cells",
        "",
        "P pass, H honest failure, I infrastructure failure, D defect, · not yet run.",
        "",
        *_grid(readout),
        "",
        "## Failures",
        "",
    ]
    failures = [c for c in readout["cells"] if c["verdict"] == "fail"]
    if failures:
        lines += [
            "| Cell | Class | Outcome | Failed predicates | Why | Evidence |",
            "|---|---|---|---|---|---|",
        ]
        for cell in failures:
            predicates = "; ".join(
                f"{purpose}: {', '.join(names) or '—'}"
                for purpose, names in sorted(cell["failed_predicates"].items())
            )
            evidence = (
                "<br>".join(f"`{path}`" for path in cell["evidence"][:4]) or f"`{cell['record']}`"
            )
            lines.append(
                f"| {cell['key']} | {cell['failure_class']} | {cell['outcome_code']} |"
                f" {_cell_text(predicates) or '—'} | {_cell_text(cell['why'])} | {evidence} |"
            )
    else:
        lines.append("None.")
    infra = readout["infrastructure"]
    lines += [
        "",
        "## Infrastructure retries",
        "",
        f"- Ledger `infra_failed` rows: {infra['ledger_infra_failed_rows']} {infra['ledger_by_reason'] or ''}",
        f"- Step retries in records: {infra['record_retries']} {infra['record_by_reason'] or ''}"
        f" by step {infra['record_by_step'] or ''}",
        f"- Cells with a retry: {len(infra['cells_with_retries'])} {infra['cells_with_retries'] or ''}",
        f"- Attention rows: {infra['attention_rows']}",
        f"- Frozen policy kept: {'yes' if infra['policy_ok'] else 'NO'}"
        + (
            f" (outside policy: {infra['not_in_frozen_policy']})"
            if infra["not_in_frozen_policy"]
            else ""
        )
        + (
            f" (over two in one evaluation: {infra['over_two_in_one_evaluation']})"
            if infra["over_two_in_one_evaluation"]
            else ""
        ),
        f"- Cells that ran to a verdict more than once: {infra['functional_reruns'] or 'none'}",
        "",
        "## Problems",
        "",
    ]
    lines += [f"- {problem}" for problem in readout["problems"]] or ["None."]
    lines += [
        "",
        "The classes are a mechanical first reading (`gate_readout.md`); E reads each failing cell before the report.",
        "",
    ]
    return "\n".join(lines)


def render_draft_classification(readout: Mapping[str, Any]) -> str:
    """A draft class and the predicate evidence for each failing cell, for E to confirm (rc1_plan 4.1)."""
    failures = [c for c in readout["cells"] if c["verdict"] == "fail"]
    lines = [
        "# Draft classification of the failing cells",
        "",
        "Mechanical first reading by `stage31_gate_readout.py`; E confirms or changes each class before the readout is sent.",
        "Defect = needs the manager's decision (the amendment trigger); honest = the agent's candidate failed; infrastructure = retries/watchdog.",
        "",
    ]
    if not failures:
        return "\n".join([*lines, "No failing cell.", ""])
    for cell in failures:
        lines += [
            f"### {cell['key']}" + (f" (attempt {cell['attempt']})" if cell["attempt"] else ""),
            "",
            f"- Draft class: **{cell['failure_class']}** — {cell['why']}",
            f"- Stored: status `{cell['stored_status']}`, outcome `{cell['outcome_code']}`; reason: {cell['reason'] or '—'}",
        ]
        lines += [f"- Hint: {hint}" for hint in cell["hints"]]
        lines += [f"- Record: `{cell['record']}`"] if cell["record"] else []
        for item in cell["detail"]:
            lines += [
                f"- {item['purpose']} (`{item['evidence_dir']}`): outcome `{item['outcome_code']}`,"
                f" control outcome `{item['control_outcome_code']}`, safety `{item['safety_violation']}`,"
                f" error `{item['error']}`",
                f"  - failed: {', '.join(item['failed']) or '—'}",
            ]
            lines += [
                f"  - metric `{key}` = {value}" for key, value in item["metrics_for_failed"].items()
            ]
        if not cell["detail"]:
            lines.append(f"- Evidence: {', '.join(f'`{p}`' for p in cell['evidence']) or '—'}")
        lines.append("")
    return "\n".join(lines)


__all__ = [
    "Cell",
    "ExecutionJob",
    "Loaded",
    "ReadoutRefused",
    "RealReverifier",
    "Reverified",
    "build_readout",
    "check_strictness",
    "detect_matrix",
    "dumps",
    "load_evidence_directories",
    "load_run_directory",
    "provenance",
    "render_draft_classification",
    "render_markdown",
]
