#!/usr/bin/env python3
"""Recompute compile fidelity for every execution of chosen cells, including executions that errored.

The ``site-compile-fidelity/v1`` sidecar (``isarc27_fidelity_sidecar.py``) leaves an execution
whose verification has an ``error`` (for example ``build failed``) as ``[]``, because the verifier
never ran the check there.  This script runs ``check_compile_fidelity`` on those executions too, from
the same inputs: the task truth from the task set the run was frozen with, and the goal and scene in
each execution's ``job.json``.  It reuses the sidecar's loaders and bindings (task-set digest against
the ledger header, record against its ledger row, job against task and candidate, job truth digest
against the task's).  It reads only; it calls no model and starts no Unity.

    {"schema": "site-compile-fidelity-recompute/v1",
     "provenance": {git_head, git_dirty_tracked, command, tasks, frozen_task_set_sha256,
                    ledger_sha256, truth_source},
     "executions": [{cell, run_id, task_id, execution_index, candidate_id, purpose,
                     goal_sha256, record_goal_sha256, scene_sha256, verification_error,
                     recorded_compile_fidelity,
                     recomputed: {passed, failures}}, ...],
     "summary": {executions, passed, failed, failures_by_set}}

* ``--cell`` (repeatable) names the cells, as the ledger writes them (``c02/W1/11``); the final
  verdict row of each is used, as in the sidecar.  A cell without one exits 1.
* ``goal_sha256`` is ``hash_json`` of the job's goal (the digest the pipeline writes), ``null``
  when the job has no goal.  ``record_goal_sha256`` is the digest the run record stored
  (``compile.goal_sha256``, else ``goal_sha256``); they are listed side by side, not enforced.
* ``--cell`` naming a cell twice exits 1.
* For an execution without an error, the recomputation must agree with the recorded
  ``compile_fidelity``; otherwise the script exits 1 and writes nothing.
* The output file is written once (atomically, fsynced): an existing file is only accepted when its
  bytes are identical.

    uv run --frozen python scripts/isarc27_fidelity_recompute.py \\
      --out /mnt/cold/scenelab-isarc27/site/raw --tasks benchmarks/isarc27/site.json \\
      --cell c02/W1/11 --cell c02/W1/22 --cell c02/W1/33 \\
      --write /mnt/cold/scenelab-isarc27/site/w1-fidelity-recompute.json
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json
from scenelab.verify_v3.truth import check_compile_fidelity

SCHEMA: Final = "site-compile-fidelity-recompute/v1"
SCRIPTS: Final = Path(__file__).resolve().parent


def _sidecar() -> Any:
    spec = importlib.util.spec_from_file_location(
        "isarc27_fidelity_sidecar", SCRIPTS / "isarc27_fidelity_sidecar.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


sidecar = _sidecar()
RecomputeError = sidecar.SidecarError


def _file_sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        raise RecomputeError(f"{path}: cannot read: {error}") from error


def _git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(SCRIPTS.parent), *args], capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise RecomputeError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout


def git_provenance() -> dict[str, Any]:
    status = _git("status", "--porcelain=v1", "--untracked-files=no")
    return {
        "git_head": _git("rev-parse", "HEAD").strip(),
        "git_dirty_tracked": [line for line in status.split("\n") if line],
    }


def execution_entries(
    cell: str, record_path: Path, row: dict[str, Any], tasks: dict[str, Any]
) -> list[dict[str, Any]]:
    record = sidecar.load_record(record_path, row)
    task = tasks.get(record.task_id)
    if task is None:
        raise RecomputeError(f"{record_path}: task {record.task_id!r} is not in the task set")
    # The digest the pipeline stored for the compiled goal, shown next to the job's for comparison.
    record_goal = record.compile.goal_sha256 if record.compile is not None else record.goal_sha256
    entries: list[dict[str, Any]] = []
    for index, execution in enumerate(record.executions):
        verification = execution.verification
        job_path = sidecar.evidence_path(record_path.parent, execution.evidence_dir) / "job.json"
        job = sidecar._load_json(job_path)
        if not isinstance(job, dict):
            raise RecomputeError(f"{job_path}: not a JSON object")
        if job.get("task_id") != task.task_id or job.get("candidate_id") != execution.candidate_id:
            raise RecomputeError(
                f"{job_path}: job is for task {job.get('task_id')!r}/candidate "
                f"{job.get('candidate_id')!r}, record execution {index} is "
                f"{task.task_id!r}/{execution.candidate_id!r}"
            )
        if job.get("truth_sha256") != task.truth_sha256:
            raise RecomputeError(
                f"{job_path}: job truth_sha256 {job.get('truth_sha256')!r} differs from the task "
                f"set's truth {task.truth_sha256!r}"
            )
        scene = job.get("scene")
        goal = job.get("goal")
        if not isinstance(scene, dict) or not (goal is None or isinstance(goal, dict)):
            raise RecomputeError(f"{job_path}: missing scene or goal object")
        failures = sorted(check_compile_fidelity(truth=task.truth, goal=goal, scene=scene).failures)
        if verification.error is None and bool(failures) != (not verification.compile_fidelity):
            raise RecomputeError(
                f"{record_path}: execution {index} disagrees: record "
                f"compile_fidelity={verification.compile_fidelity!r}, recomputed failures={failures}"
            )
        entries.append(
            {
                "cell": cell,
                "run_id": record.run_id,
                "task_id": record.task_id,
                "execution_index": index,
                "candidate_id": execution.candidate_id,
                "purpose": execution.purpose,
                "goal_sha256": hash_json(goal) if goal is not None else None,
                "record_goal_sha256": record_goal,
                "scene_sha256": job.get("scene_sha256"),
                "verification_error": verification.error,
                "recorded_compile_fidelity": verification.compile_fidelity,
                "recomputed": {"passed": not failures, "failures": failures},
            }
        )
    return entries


def build(out: Path, tasks: list[Path], cells: list[str], command: list[str]) -> dict[str, Any]:
    task_sets, by_id = sidecar.load_task_sets(tasks)
    header, rows = sidecar.read_ledger(out)
    sidecar.check_task_set_binding(header, task_sets, out)
    final = {str(row.get("cell")): (path, row) for path, row in sidecar.final_rows(rows, out)}
    if len(set(cells)) != len(cells):
        raise RecomputeError(f"--cell names a cell more than once: {cells}")
    executions: list[dict[str, Any]] = []
    for cell in cells:
        if cell not in final:
            raise RecomputeError(f"{out / 'ledger.jsonl'}: no final verdict row for cell {cell!r}")
        record_path, row = final[cell]
        executions.extend(execution_entries(cell, record_path, row, by_id))
    task_ids = sorted({entry["task_id"] for entry in executions})
    failure_sets = Counter(
        "+".join(entry["recomputed"]["failures"])
        for entry in executions
        if not entry["recomputed"]["passed"]
    )
    return {
        "schema": SCHEMA,
        "provenance": {
            **git_provenance(),
            "command": command,
            "tasks": [
                {
                    "path": str(path),
                    "file_sha256": _file_sha256(path),
                    "task_set_sha256": ts.sha256(),
                }
                for path, ts in zip(tasks, task_sets, strict=True)
            ],
            "frozen_task_set_sha256": header["frozen"]["task_set_sha256"],
            "ledger_sha256": _file_sha256(out / "ledger.jsonl"),
            "truth_source": [
                {
                    "task_id": task_id,
                    "truth_sha256": by_id[task_id].truth_sha256,
                    "from": "truth of this task in --tasks (load_task_set), checked against "
                    "each job.json truth_sha256",
                }
                for task_id in task_ids
            ],
        },
        "executions": executions,
        "summary": {
            "executions": len(executions),
            "passed": sum(1 for entry in executions if entry["recomputed"]["passed"]),
            "failed": sum(1 for entry in executions if not entry["recomputed"]["passed"]),
            "failures_by_set": dict(sorted(failure_sets.items())),
        },
    }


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
    parser.add_argument(
        "--cell", action="append", required=True, help="cell as the ledger writes it (repeat)"
    )
    parser.add_argument("--write", type=Path, required=True, help="output path (written once)")
    args = parser.parse_args(argv)
    command = [Path(sys.argv[0]).name, *(sys.argv[1:] if argv is None else argv)]
    try:
        data = sidecar.render(build(args.out, args.tasks, args.cell, command))
        sidecar.write_once(args.write, data)
    except RecomputeError as error:
        print(f"isarc27_fidelity_recompute: {error}", file=sys.stderr)
        return 1
    print(args.write)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
