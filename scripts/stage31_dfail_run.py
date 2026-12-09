#!/usr/bin/env python3
"""Run D-fail tasks through the live Haiku loop: seeded failing scene first, then evolution.

For each (task, seed) the evaluation starts from the task's frozen ``failing_candidate`` scene
(``EvaluationRunner.seed_failing_candidate``): the compiler still reads the prompt, the failing scene
is executed in Unity and verified from raw bytes, and the evolution role repairs it, up to K = 4
executions and the fresh-launch replay.  Each evaluation directory holds ``record.json``
(``stage31-run/v1``, matrix ``development``) and ``checkpoint.json`` (candidates, executions with
their verification blocks), which is what ``memory.ingest.stage31_repair_records`` reads (lane E).
``--clean-start`` runs the development set D the same way without the seeded failure.
Development spend only: always ``--budget-usd``; the pool guard applies.  Resumable: finished
evaluation directories (a ``record.json`` present) are skipped.

    uv run --frozen --env-file .env python scripts/stage31_dfail_run.py --tasks benchmarks/stage31/D-fail.json \
        --task-id s31-df8-1 --seed 11 --out artifacts/stage31-dfail-r1 --budget-usd 0.5
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from scenelab.stage31.factory import build_pipeline
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.model_lock import check_model_lock
from scenelab.stage31.pool_guard import PooledSpendGuard
from scenelab.stage31.records import run_record, write_once
from scenelab.stage31.task_sets import load_task_set
from scenelab.stage31.verifier import make_verifier


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tasks", type=Path, default=Path("benchmarks/stage31/D-fail.json"))
    parser.add_argument("--task-id", action="append", default=[])
    parser.add_argument("--capability", type=int, action="append", default=[])
    parser.add_argument("--seed", type=int, action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget-usd", type=float, required=True, help="hard cap PER EVALUATION")
    parser.add_argument("--config", default="haiku-benchmark-v1")
    parser.add_argument("--max-evaluations", type=int, default=None)
    parser.add_argument(
        "--clean-start",
        action="store_true",
        help="development runs on D (no seeded failing candidate): the compiler's own candidate first",
    )
    args = parser.parse_args(argv)
    problems = check_model_lock()
    if problems:
        print("model lock problems:", "; ".join(problems), file=sys.stderr)
        return 2
    task_set = load_task_set(args.tasks)
    wanted = set(args.task_id)
    tasks = [
        t.to_task()
        for t in task_set.tasks
        if (not wanted or t.task_id in wanted)
        and (not args.capability or t.capability in set(args.capability))
    ]
    seeds = args.seed or [11]
    policy = InfraPolicy.load()
    guard = PooledSpendGuard.from_env()
    rows: list[dict[str, Any]] = []
    done = 0
    for task in tasks:
        for seed in seeds:
            if args.max_evaluations is not None and done >= args.max_evaluations:
                break
            evidence = args.out / f"{task.task_id}-s{seed}"
            record_path = evidence / "record.json"
            if record_path.is_file():
                continue
            bundle = build_pipeline(
                run_dir=evidence / "pipeline",
                verifier=make_verifier(),
                configuration_id=args.config,
                budget_usd=args.budget_usd,
                policy=policy,
                monthly_guard=guard,
                seed_failing_candidate=not args.clean_start,
            )
            run_id = f"{'dev' if args.clean_start else 'dfail'}-{task.task_id}-s{seed}"
            started = time.monotonic()
            result = bundle.runner.evaluate(task, seed, evidence_root=str(evidence), run_id=run_id)
            record = run_record(
                result,
                run_id=run_id,
                matrix="development",
                model_configuration=args.config,
                memory_enabled=False,
            )
            write_once(record_path, record)
            done += 1
            row = {
                "task_id": task.task_id,
                "seed": seed,
                "status": result.status,
                "outcome": result.outcome_code,
                "candidates": len(result.candidates),
                "executions": len(result.executions),
                "cost_usd": str(result.cost.usd),
                "wall_s": round(time.monotonic() - started, 1),
                "reason": str(result.reason)[:200],
            }
            rows.append(row)
            print(json.dumps(row, sort_keys=True), flush=True)
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "summary.json").write_text(
                json.dumps(rows, indent=2, sort_keys=True) + "\n"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
