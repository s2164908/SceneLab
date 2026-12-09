#!/usr/bin/env python3
"""Write the ``site-compile-fidelity/v1`` sidecar for a site run directory.

Run records keep only ``executions[i].verification.compile_fidelity`` (a bool), so the failing
element ids are recomputed here from the same inputs the verifier used: the task truth from the task
set (loaded with ``load_task_set``, as the benchmark does), and the goal and scene in each execution's
``job.json``.

The task set is bound to the run: the ledger header's frozen ``task_set_sha256`` must equal the digest
of the ``--tasks`` file(s) (repeat ``--tasks`` as ``scenelab stage31 site`` does, in the same order),
and every job's ``truth_sha256`` must equal the loaded task's truth digest.  Use the task set the run
was frozen with: ``raw-r2`` needs ``benchmarks/isarc27/site-dev.json``; the counted set does not match a
dev run and exits 1.

    {"schema": "site-compile-fidelity/v1", "runs": {"<run_id>": [[element ids, sorted], [], ...]}}

* The key is the run record's ``run_id`` field; the list holds one entry per ``executions[i]`` in
  record order.  An entry is the sorted ``failures`` of ``check_compile_fidelity``.
* ``executions[i].evidence_dir`` names the evidence directory (``evidence/execution-N`` for the hazard
  and control executions, ``evidence/replay`` for the replay).  Records keep the absolute path of the
  machine that ran them, so the part after the last ``evidence`` component is re-rooted under
  ``<out>/runs/<run>/evidence``.  That directory's ``job.json`` carries the goal and scene.
* An execution whose verification has an ``error`` never ran the check: its entry is ``[]``.
* The ledger's final verdict per cell is used: the last ``attempt`` row with a ``run_record`` and a
  ``passed`` or ``failed`` status.  Superseded (``infra_failed``) attempts are skipped.  The record is
  validated as a ``RunRecord`` and checked against its ledger row (``run_record_sha256``, status,
  outcome code).
* Runs whose entries are all empty are omitted.
* For every execution without an error, ``failures`` must be non-empty exactly when the record says
  ``compile_fidelity`` is false; otherwise the script exits non-zero and writes nothing.
* The output file is written once (atomically, fsynced): an existing file is only accepted when its
  bytes are identical.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.runs_v2.record import write_once as atomic_write_once
from scenelab.stage31.core import Task
from scenelab.stage31.records import RunRecord
from scenelab.stage31.task_sets import TaskSet, load_task_set
from scenelab.verify_v3.truth import check_compile_fidelity

SCHEMA: Final = "site-compile-fidelity/v1"
FINAL_STATUSES: Final = ("passed", "failed")


class SidecarError(Exception):
    """The run directory and the recomputation disagree, or an input is missing."""


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SidecarError(f"{path}: cannot read JSON: {error}") from error


def load_task_sets(paths: list[Path]) -> tuple[list[TaskSet], dict[str, Task]]:
    """The task sets as ``scenelab stage31 site`` loads them, and their tasks by id."""
    task_sets: list[TaskSet] = []
    tasks: dict[str, Task] = {}
    for path in paths:
        try:
            task_set = load_task_set(path)
        except (OSError, ValueError) as error:
            raise SidecarError(f"{path}: cannot load task set: {error}") from error
        task_sets.append(task_set)
        for spec in task_set.tasks:
            if spec.task_id in tasks:
                raise SidecarError(f"{path}: duplicate task id {spec.task_id}")
            tasks[spec.task_id] = spec.to_task()
    return task_sets, tasks


def read_ledger(out: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    ledger = out / "ledger.jsonl"
    try:
        lines = ledger.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise SidecarError(f"{ledger}: cannot read: {error}") from error
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as error:
            raise SidecarError(f"{ledger}:{number}: not JSON: {error}") from error
        if not isinstance(row, dict):
            raise SidecarError(f"{ledger}:{number}: not a JSON object")
        rows.append(row)
    if not rows or rows[0].get("type") != "header":
        raise SidecarError(f"{ledger}: first row is not a header")
    return rows[0], rows[1:]


def check_task_set_binding(header: dict[str, Any], task_sets: list[TaskSet], out: Path) -> None:
    frozen = header.get("frozen")
    frozen_digest = frozen.get("task_set_sha256") if isinstance(frozen, dict) else None
    digest = hash_json([task_set.sha256() for task_set in task_sets])
    if frozen_digest != digest:
        raise SidecarError(
            f"{out / 'ledger.jsonl'}: the run was frozen with task set {frozen_digest!r}, but "
            f"--tasks digests to {digest!r}"
        )


def final_rows(rows: list[dict[str, Any]], out: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Record paths and ledger rows of the final verdict per cell, in order of first appearance."""
    final: dict[str, tuple[Path, dict[str, Any]]] = {}
    for row in rows:
        if (
            row.get("type") != "attempt"
            or not row.get("run_record")
            or row.get("status") not in FINAL_STATUSES
        ):
            continue
        # The ledger stores the absolute path of the machine that ran it; re-root on the run dir.
        final[str(row.get("cell"))] = (
            out / "runs" / Path(str(row["run_record"])).parent.name / "record.json",
            row,
        )
    return list(final.values())


def load_record(record_path: Path, row: dict[str, Any]) -> RunRecord:
    try:
        record = RunRecord.model_validate(loads_strict(record_path.read_bytes()))
    except (OSError, ValueError) as error:
        raise SidecarError(f"{record_path}: not a valid run record: {error}") from error
    if record.sha256() != row.get("run_record_sha256"):
        raise SidecarError(
            f"{record_path}: record digest {record.sha256()} differs from the ledger's "
            f"run_record_sha256 {row.get('run_record_sha256')!r}"
        )
    if record.status != row.get("status") or record.outcome_code != row.get("outcome_code"):
        raise SidecarError(
            f"{record_path}: record says {record.status}/{record.outcome_code}, the ledger says "
            f"{row.get('status')}/{row.get('outcome_code')}"
        )
    return record


def evidence_path(run_dir: Path, evidence_dir: str) -> Path:
    parts = Path(evidence_dir).parts
    if "evidence" not in parts:
        raise SidecarError(f"{run_dir}: evidence_dir {evidence_dir!r} has no 'evidence' component")
    index = len(parts) - 1 - parts[::-1].index("evidence")
    return run_dir.joinpath("evidence", *parts[index + 1 :])


def run_entries(
    record_path: Path, row: dict[str, Any], tasks: dict[str, Task]
) -> tuple[str, list[list[str]]]:
    record = load_record(record_path, row)
    task = tasks.get(record.task_id)
    if task is None:
        raise SidecarError(f"{record_path}: task {record.task_id!r} is not in the task set")
    entries: list[list[str]] = []
    for index, execution in enumerate(record.executions):
        verification = execution.verification
        if verification.error is not None:
            entries.append([])  # the check never ran; the consumer ignores this entry
            continue
        job_path = evidence_path(record_path.parent, execution.evidence_dir) / "job.json"
        job = _load_json(job_path)
        if not isinstance(job, dict):
            raise SidecarError(f"{job_path}: not a JSON object")
        if job.get("task_id") != task.task_id or job.get("candidate_id") != execution.candidate_id:
            raise SidecarError(
                f"{job_path}: job is for task {job.get('task_id')!r}/candidate "
                f"{job.get('candidate_id')!r}, record execution {index} is "
                f"{task.task_id!r}/{execution.candidate_id!r}"
            )
        if job.get("truth_sha256") != task.truth_sha256:
            raise SidecarError(
                f"{job_path}: job truth_sha256 {job.get('truth_sha256')!r} differs from the task "
                f"set's truth {task.truth_sha256!r}"
            )
        scene = job.get("scene")
        goal = job.get("goal")
        if not isinstance(scene, dict) or not (goal is None or isinstance(goal, dict)):
            raise SidecarError(f"{job_path}: missing scene or goal object")
        failures = sorted(check_compile_fidelity(truth=task.truth, goal=goal, scene=scene).failures)
        if bool(failures) != (not verification.compile_fidelity):
            raise SidecarError(
                f"{record_path}: execution {index} disagrees: record "
                f"compile_fidelity={verification.compile_fidelity!r}, recomputed failures={failures}"
            )
        entries.append(failures)
    selection = record.selection
    if selection is not None and selection.passed:
        for position in (selection.execution_index, selection.replay_index):
            if not 0 <= position < len(entries) or entries[position]:
                raise SidecarError(
                    f"{record_path}: the passed selection names execution {position}, which "
                    f"is missing or has fidelity failures"
                )
    return record.run_id, entries


def build_sidecar(out: Path, tasks: list[Path]) -> dict[str, Any]:
    task_sets, by_id = load_task_sets(tasks)
    header, rows = read_ledger(out)
    check_task_set_binding(header, task_sets, out)
    runs: dict[str, list[list[str]]] = {}
    for record_path, row in final_rows(rows, out):
        run_id, entries = run_entries(record_path, row, by_id)
        if run_id in runs:
            raise SidecarError(f"duplicate run id {run_id}")
        if any(entries):
            runs[run_id] = entries
    return {"schema": SCHEMA, "runs": runs}


def render(document: dict[str, Any]) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_once(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() != data:
            raise SidecarError(f"{path}: exists with different contents; refusing to overwrite")
        return
    try:
        atomic_write_once(path, data)
    except FileExistsError as error:  # lost a race with another writer
        raise SidecarError(f"{path}: exists; refusing to overwrite") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="site run directory")
    parser.add_argument(
        "--tasks",
        type=Path,
        action="append",
        required=True,
        help="task set JSON the run was frozen with (repeat, in the run's order, for several sets)",
    )
    parser.add_argument("--write", type=Path, required=True, help="sidecar path (written once)")
    args = parser.parse_args(argv)
    try:
        data = render(build_sidecar(args.out, args.tasks))
        write_once(args.write, data)
    except SidecarError as error:
        print(f"isarc27_fidelity_sidecar: {error}", file=sys.stderr)
        return 1
    print(args.write)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
