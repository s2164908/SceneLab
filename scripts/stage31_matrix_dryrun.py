#!/usr/bin/env python3
"""Dry run of the Stage 3.1 matrix runner on fakes: no model, no Unity, no worker lock.

It runs the real ``BenchmarkRunner`` over the real 81-cell official matrix with a fake evaluator
whose stages sleep for scaled durations, and reports what the gate week depends on:

* at most two evaluations in flight, and the two overlap;
* the worker lock taken once for the whole matrix;
* the ledger rows in the frozen interleaved order, under a frozen header;
* a resume after an interruption skips the finished cells.

``--minutes-per-second`` scales time (default 600: one simulated minute is 0.1 ms of sleep). The timing
projection compares the runner's batch-of-two submission with a rolling window of two over the same
stage durations (``--model-min``, ``--unity-min``, ``--unity-jobs``).

    uv run --frozen python scripts/stage31_matrix_dryrun.py --out artifacts/stage31-matrix-dryrun-r1
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.benchmark import BenchmarkRunner, Stage31Ledger
from scenelab.stage31.core import Task
from scenelab.stage31.infra_policy import InfraPolicy, WatchdogCalibration
from scenelab.stage31.loop import EvaluationResult
from scenelab.stage31.matrix import MatrixCell, official_matrix


def policy() -> InfraPolicy:
    return InfraPolicy(
        retryable_reasons=frozenset(
            {
                "unity_crash",
                "suite_timeout",
                "worker_fault",
                "display_unavailable",
                "provider_outage",
            }
        ),
        attention_reasons=frozenset({"harness_defect"}),
        functional_policy="everything_else_is_functional_and_final",
        max_retries=2,
        resume_from_last_completed_step=True,
        watchdog=WatchdogCalibration("frozen", "p99.9 x 1.5", 10.0, 20.0, 30.0, ("fake",)),
        canonical={},
    )


def project_batch_and_rolling(
    cells: int, model_min: float, unity_min: float, unity_jobs: int, depth: int = 2
) -> dict[str, float]:
    """Wall minutes for ``cells`` evaluations: batches of ``depth`` against a rolling window.

    Each evaluation is a model phase (any number in parallel) followed by ``unity_jobs`` Unity jobs
    that share one Unity mutex. Exact for identical evaluations.
    """
    unity = unity_min * unity_jobs
    # batch: the batch's evaluations overlap their model phases; Unity then serialises; the next batch
    # starts only when the last evaluation of this one is done.
    batch = (cells // depth) * (model_min + depth * unity) + (cells % depth) * 0.0
    if cells % depth:
        batch += model_min + (cells % depth) * unity
    # rolling: the Unity mutex is the bottleneck whenever model_min <= (depth - 1) * unity
    if model_min <= (depth - 1) * unity:
        rolling = model_min + cells * unity
    else:
        rolling = cells * (model_min + unity) / depth + unity
    return {
        "batch_min": round(batch, 1),
        "rolling_min": round(rolling, 1),
        "saved_min": round(batch - rolling, 1),
        "saved_pct": round(100 * (batch - rolling) / batch, 1),
    }


def run(
    out: Path, minutes_per_s: float, model_min: float, unity_min: float, unity_jobs: int
) -> dict[str, Any]:
    matrix = official_matrix()
    out.mkdir(parents=True, exist_ok=True)
    state = {"in_flight": 0, "max_in_flight": 0, "unity_overlap": 0, "max_unity": 0, "locks": 0}
    guard = threading.Lock()
    unity_mutex = threading.Lock()
    starts: list[str] = []

    def sleep_min(minutes: float) -> None:
        time.sleep(minutes * 60 / minutes_per_s / 60)

    def evaluator(task: Task, seed: int, evidence_root: str) -> EvaluationResult:
        with guard:
            state["in_flight"] += 1
            state["max_in_flight"] = max(state["max_in_flight"], state["in_flight"])
            starts.append(f"{task.capability}/{task.task_kind}/{seed}")
        try:
            sleep_min(model_min)
            for _ in range(unity_jobs):
                with unity_mutex:
                    with guard:
                        state["unity_overlap"] += 1
                        state["max_unity"] = max(state["max_unity"], state["unity_overlap"])
                    sleep_min(unity_min)
                    with guard:
                        state["unity_overlap"] -= 1
            return EvaluationResult(
                task=task,
                seed=seed,
                status="passed",
                outcome_code="REACHED_GOAL",
                reason="fake",
                cost=Cost(),
                wall_s=0.0,
            )
        finally:
            with guard:
                state["in_flight"] -= 1

    def resolver(cell: MatrixCell) -> Task:
        return Task(
            task_id=f"fake-{cell.capability}-{cell.task}",
            capability=cell.capability,
            task_kind=cell.task,
            prompt=f"fake {cell.key}",
            truth={"capability": cell.capability},
            expected_outcome="REACHED_GOAL",
        )

    @contextmanager
    def lock(_lane: str, _purpose: str):
        with guard:
            state["locks"] += 1
        yield

    def make() -> BenchmarkRunner:
        return BenchmarkRunner(
            matrix=matrix,
            resolver=resolver,
            evaluator=evaluator,
            model_configuration="haiku-benchmark-v1",
            ledger_path=out / "ledger.jsonl",
            runs_dir=out / "runs",
            model_lock_sha256="dry-run",
            task_set_sha256="dry-run",
            prompt_hashes={"compiler": "x", "planner": "y", "evolution": "z"},
            policy=policy(),
            lock_factory=lock,
        )

    started = time.monotonic()
    first = make().run(max_evaluations=40)
    interrupted_at = first.completed
    second = make().run()
    wall = time.monotonic() - started
    runner = make()
    ledger = Stage31Ledger.open(out / "ledger.jsonl", runner._header())
    cells = [row["cell"] for row in ledger.records if row.get("type") == "attempt"]
    header = json.loads((out / "ledger.jsonl").read_text().splitlines()[0])
    checks = {
        "cells": len(matrix.order),
        "ledger_attempt_rows": len(cells),
        "ledger_cells_unique": len(set(cells)) == len(cells),
        "ledger_in_frozen_order": cells == [c.key for c in matrix.order],
        "max_evaluations_in_flight": state["max_in_flight"],
        "max_concurrent_unity_jobs": state["max_unity"],
        "worker_lock_acquisitions": state["locks"],
        "worker_lock_acquisitions_expected": 2,
        "resumed_after": interrupted_at,
        "resume_completed_total": second.completed,
        "pending_at_end": second.pending,
        "header_keys": sorted(k for k in header if k != "type"),
    }
    checks["pass"] = bool(
        checks["ledger_cells_unique"]
        and checks["ledger_in_frozen_order"]
        and checks["max_evaluations_in_flight"] == 2
        and checks["max_concurrent_unity_jobs"] == 1
        and checks["worker_lock_acquisitions"] == 2
        and second.pending == 0
        and second.completed == len(matrix.order)
    )
    return {
        "schema": "stage31-matrix-dryrun/v1",
        "what": "real BenchmarkRunner, real official matrix, fake evaluator; no model, Unity or lock",
        "scale_min_per_s": minutes_per_s,
        "real_wall_s": round(wall, 2),
        "checks": checks,
        "projection": project_batch_and_rolling(
            len(matrix.order), model_min, unity_min, unity_jobs
        ),
        "projection_inputs": {
            "model_min": model_min,
            "unity_min": unity_min,
            "unity_jobs": unity_jobs,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--minutes-per-second", type=float, default=600.0)
    parser.add_argument("--model-min", type=float, default=2.8)
    parser.add_argument("--unity-min", type=float, default=2.5)
    parser.add_argument("--unity-jobs", type=int, default=2)
    args = parser.parse_args(argv)
    report = run(args.out, args.minutes_per_second, args.model_min, args.unity_min, args.unity_jobs)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    (args.out / "report.json").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["checks"]["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
