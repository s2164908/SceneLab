"""Synthetic stand-ins for the WP7 locked-rerun cold store and for run records (tests only).

Everything here is made up: the outcomes, costs, models and deviations are fixtures chosen by the tests, never
copied from any real result. The cold-store layout and the key names follow the real files, so the exporter and the
analysis are tested on the same shapes they will read.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from analysis.export_wp7_locked import (
    LOCK_ROW_SCHEMA,
    LOCKED_FIELDS,
    MARKER_SCHEMA,
    NOTE_2_FILE,
    NOTE_3_FILE,
    NOTE_FILE,
    REGISTRATION_FILE,
    REGISTRATION_SHA256,
    RUN_INFO_SCHEMA,
    SegmentSpec,
)

Cell = tuple[str, int]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_id_for(cell: Cell, attempt: int = 1) -> str:
    return "s31-" + sha(f"{cell[0]}/{cell[1]}/{attempt}")[:20]


def cand(cell: Cell, generation: int) -> str:
    return "cand-" + sha(f"{cell[0]}/{cell[1]}/{generation}")[:20]


def deviation(path: str, action: str = "reverted") -> dict:
    return {"path": path, "child_value": 1.0, "locked_value": 2.0, "action": action}


def lock_row(cell: Cell, generation: int, deviations: Sequence[Mapping] = (), *, refused: bool = False,
             run_id: str | None = None) -> dict:
    """The row of the step that made generation ``generation`` (>= 1) from the one before."""
    return {
        "schema_version": LOCK_ROW_SCHEMA,
        "run_label": run_id or run_id_for(cell),
        "parent_id": cand(cell, generation - 1),
        "child_id_before": cand(cell, generation) + "-before",
        "child_id_after": None if refused else cand(cell, generation),
        "round": generation,
        "locked_fields": list(LOCKED_FIELDS),
        "deviations": [dict(d) for d in deviations],
        "refused": refused,
    }


def make_record(
    cell: Cell,
    capability: int,
    kind: str,
    *,
    passed: bool,
    generations: int = 1,
    matrix: str = "official",
    outcome: str | None = None,
    reason: str = "",
    usd: str = "0.010000",
    attempt: int = 1,
    wall_s: float = 100.0,
) -> dict:
    """A run record with ``generations`` hazard executions (candidate 0 .. generations-1). A passed run is selected
    on its last one; ``generations`` 0 is a run that ended before any execution (a model refusal)."""
    task_id, seed = cell
    executions = [
        {"candidate_id": cand(cell, g), "purpose": "hazard", "verification": {}} for g in range(generations)
    ]
    if passed:
        executions.append({"candidate_id": cand(cell, generations - 1), "purpose": "replay", "verification": {}})
    selection = (
        {"candidate_id": cand(cell, generations - 1), "execution_index": generations - 1, "failure": None,
         "passed": True, "replay_index": generations, "replay_shares_selection_draw": True}
        if passed else None
    )
    return {
        "run_id": run_id_for(cell, attempt),
        "task_id": task_id,
        "seed": seed,
        "capability": capability,
        "task_kind": kind,
        "matrix": matrix,
        "model_configuration": "haiku-benchmark-v1",
        "status": "passed" if passed else "failed",
        "outcome_code": outcome or ("REACHED_GOAL" if passed else "BUDGET_EXHAUSTED"),
        "reason": reason,
        "candidates": [{"candidate_id": cand(cell, g), "round": g, "parent_id": None if g == 0 else cand(cell, g - 1)}
                       for g in range(generations)],
        "executions": executions,
        "selection": selection,
        "retries": [],
        "cost": {"calls": 3, "input_tokens": 10, "output_tokens": 5, "turns": 0, "usd": usd},
        "wall_s": wall_s,
        "worker_wait_s": 0.0,
        "schema_version": "stage31-run/v1",
    }


def _digest(record: Mapping) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _dump(doc: object) -> str:
    return json.dumps(doc, indent=1) + "\n"  # not the canonical form: the exporter must copy bytes, not re-encode


def write_v1(root: Path, name: str, records: Sequence[Mapping]) -> None:
    """``data/<name>/{readout.json,records/}`` of a stand-in v1 run: every record is an official cell."""
    directory = root / "data" / name
    (directory / "records").mkdir(parents=True, exist_ok=True)
    cells = []
    for record in records:
        (directory / "records" / f"{record['run_id']}.json").write_text(_dump(record), encoding="utf-8")
        cells.append({
            "key": f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}",
            "capability": record["capability"], "seed": record["seed"], "task_id": record["task_id"],
            "task_kind": record["task_kind"], "verdict": "pass" if record["status"] == "passed" else "fail",
            "record": f"/v1/runs/{record['run_id']}/record.json",
        })
    (directory / "readout.json").write_text(_dump({"cells": cells}), encoding="utf-8")


def build_source(
    source: Path,
    spec: SegmentSpec,
    runs: Sequence[tuple],
    *,
    finished: bool = True,
    notes: bool = True,
    served: Sequence[str] = ("model-a",),
    usd_calls: Sequence[str] = ("0.001500", "0.002500"),
) -> None:
    """The cold-store tree for one segment: ``runs`` are (record, lock rows or None[, attempt number]) in ledger
    order. The notes are shared, the driver log and the heads in the second note are appended per segment."""
    segment = source / spec.name
    raw = segment / "raw"
    (raw / "runs").mkdir(parents=True, exist_ok=True)
    if notes:
        (source / NOTE_FILE).write_text("execution note\n", encoding="utf-8")
        existing = (source / NOTE_2_FILE).read_text(encoding="utf-8") if (source / NOTE_2_FILE).exists() else ""
        (source / NOTE_2_FILE).write_text(existing + f"- {spec.name}: branch {spec.later_branch} = {spec.later_head} (was {spec.run_info_head[:8]})\n", encoding="utf-8")
        (source / NOTE_3_FILE).write_text("driver versions\n", encoding="utf-8")
        (source / "ERROR.2026-01-01T00-00").write_text("cell-001 rc=241\n", encoding="utf-8")
    if finished:
        (source / "logs").mkdir(exist_ok=True)
        with (source / "logs/driver.log").open("a", encoding="utf-8") as log:
            log.write(f"2026-11-08T14:59:03+11:00 driver: {spec.name} matrix complete\n")
    run_info = {
        "schema": RUN_INFO_SCHEMA,
        "branch": f"run-info-branch-{spec.name}",
        "git_head": spec.run_info_head,
        "runtime_lock_sha256": spec.runtime_lock_sha256,
        "model_lock_sha256": spec.model_lock_sha256,
        "task_set_sha256": spec.task_set_sha256,
        "order_sha256": spec.order_sha256,
        "physics_lock": True,
        "model_configuration": "haiku-benchmark-v1",
        "memory": "off",
        "budget_usd_per_run": "2",
        "registration": {"file": REGISTRATION_FILE, "sha256": REGISTRATION_SHA256},
    }
    (raw / "physics_lock.json").write_text(
        _dump({"schema_version": MARKER_SCHEMA, "physics_lock": True, "locked_fields": list(LOCKED_FIELDS),
               "written_at": "2026-11-06T17:20:39+11:00"}), encoding="utf-8")
    header = {
        "type": "header", "schema_version": "stage31-ledger/v1", "at": "x", "created_at": "x",
        "frozen": {"matrix": spec.ledger_matrix, "matrix_order_sha256": spec.order_sha256,
                   "task_set_sha256": spec.task_set_sha256, "model_lock_sha256": spec.model_lock_sha256,
                   "model_configuration": "haiku-benchmark-v1", "memory_enabled": False},
    }
    lines = [json.dumps(header, sort_keys=True)]
    for item in runs:
        record, rows, attempt_no = item if len(item) == 3 else (*item, 1)
        run_dir = raw / "runs" / record["run_id"]
        (run_dir / "evidence/pipeline").mkdir(parents=True, exist_ok=True)
        (run_dir / "record.json").write_text(_dump(record), encoding="utf-8")
        calls = [
            {"usd": usd, "input_tokens": 100, "output_tokens": 20, "served_model": served[i % len(served)],
             "model_id": "alias", "role": "planner", "seq": i}
            for i, usd in enumerate(usd_calls)
        ]
        (run_dir / "evidence/pipeline/calls.jsonl").write_text(
            "".join(json.dumps(c) + "\n" for c in calls), encoding="utf-8")
        if rows is not None:
            (run_dir / "evidence/pipeline/physics_lock.jsonl").write_text(
                "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
        lines.append(json.dumps({
            "type": "attempt", "attempt": attempt_no, "cell": f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}",
            "capability": record["capability"], "seed": record["seed"], "task": record["task_kind"],
            "status": record["status"], "outcome_code": record["outcome_code"], "reason": record["reason"],
            "started_at": "2026-11-07T00:00:00+11:00", "ended_at": "2026-11-07T00:10:00+11:00",
            "run_record": str(run_dir / "record.json"), "run_record_sha256": _digest(record),
        }, sort_keys=True))
    (raw / "ledger.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    note = (source / NOTE_FILE).read_bytes()
    run_info["execution_note"] = {"file": NOTE_FILE, "sha256": hashlib.sha256(note).hexdigest()}
    (segment / "run_info.json").write_text(_dump(run_info), encoding="utf-8")
