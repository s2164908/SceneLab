#!/usr/bin/env python3
"""Live end-to-end smoke: one Stage 3.1 evaluation per selected capability on one set, one seed.

compile (3 samples) -> plan -> Unity (the worker) -> verify_v3 -> selection -> replay, through the
production ``build_pipeline``.  It is a development driver, not a benchmark run: it writes no
``stage31-run/v1`` record, counts toward no matrix and says so in its summary.  The ``stage31``
subcommands refuse to start until the watchdog is derived and frozen at K2 (it is ``provisional`` until then); this driver runs
with only the provisional load watchdog (no job timeout), so start it under an outer ``timeout`` (see ``--help`` in the runbook).

    uv run --frozen --env-file .env python scripts/stage31_smoke_run.py \
        --tasks benchmarks/stage31/C.json --capability 1 --capability 7 \
        --out artifacts/stage31-smoke-r1 --budget-usd 0.5
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from scenelab.stage31.core import jsonable
from scenelab.stage31.factory import build_pipeline
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.model_lock import check_model_lock
from scenelab.stage31.pool_guard import PooledSpendGuard
from scenelab.stage31.task_sets import load_task_set
from scenelab.stage31.verifier import make_verifier


def _row(task: Any, result: Any, wall_s: float, bundle: Any) -> dict[str, Any]:
    executions = []
    for execution in result.executions:
        executions.append(
            {
                "purpose": getattr(execution, "purpose", None),
                "candidate_id": getattr(execution, "candidate_id", None),
                "wall_s": getattr(execution, "wall_s", None),
                "worker_wait_s": getattr(execution, "worker_wait_s", None),
            }
        )
    return {
        "task_id": task.task_id,
        "capability": task.capability,
        "seed": result.seed,
        "status": result.status,
        "outcome_code": result.outcome_code,
        "reason": result.reason,
        "candidates": len(result.candidates),
        "executions": executions,
        "selected": result.selected_candidate_id,
        "retries": len(result.retries),
        "cost": jsonable(
            {
                "calls": result.cost.calls,
                "usd": str(result.cost.usd),
                "input_tokens": result.cost.input_tokens,
                "output_tokens": result.cost.output_tokens,
            }
        ),
        "cap_spent_usd": str(bundle.hard_cap.spent_usd),
        # DEC-98: replies whose root object closed one "}" early and were healed by the parser
        "reply_heals": sum(1 for r in bundle.provider.records if r.reply_healed_braces),
        "model_replies": len(bundle.provider.records),
        "wall_s": round(wall_s, 1),
        "result_wall_s": result.wall_s,
        "worker_wait_s": result.worker_wait_s,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=Path, action="append", required=True)
    parser.add_argument("--capability", type=int, action="append", required=True)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget-usd", type=float, required=True, help="hard cap PER EVALUATION")
    parser.add_argument("--config", default="haiku-benchmark-v1")
    parser.add_argument(
        "--profile",
        choices=("episode", "full"),
        default="episode",
        help="episode: only the episode PlayMode tests, no EditMode suite (the benchmark profile); full: both whole suites",
    )
    parser.add_argument(
        "--library-cache",
        choices=("off", "auto", "locked"),
        default="off",
        help="warm Unity Library (docs/stage31/operations.md); counted runs stay off until RC0",
    )
    args = parser.parse_args(argv)

    problems = check_model_lock()
    if problems:
        print("model lock problems:", "; ".join(problems), file=sys.stderr)
        return 2
    policy = InfraPolicy.load()
    wanted = set(args.capability)
    tasks = [
        t.to_task()
        for path in args.tasks
        for t in load_task_set(path).tasks
        if t.capability in wanted
    ]
    tasks.sort(key=lambda t: args.capability.index(t.capability))
    guard = PooledSpendGuard.from_env()
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for task in tasks:
        run_id = f"smoke-{task.task_id}-s{args.seed}"
        evidence = args.out / task.task_id
        bundle = build_pipeline(
            run_dir=evidence / "pipeline",
            verifier=make_verifier(),
            configuration_id=args.config,
            budget_usd=args.budget_usd,
            policy=policy,
            monthly_guard=guard,
            profile=args.profile,
            library_cache=args.library_cache,
        )
        started = time.monotonic()
        result = bundle.runner.evaluate(task, args.seed, evidence_root=str(evidence), run_id=run_id)
        row = _row(task, result, time.monotonic() - started, bundle)
        rows.append(row)
        print(
            f"cap {row['capability']} {row['task_id']}: {row['status']} {row['outcome_code']} "
            f"exec={len(row['executions'])} cost=${row['cost']['usd']} wall={row['wall_s']}s "
            f"reason={str(row['reason'])[:160]}",
            flush=True,
        )
        (args.out / "summary.json").write_text(
            json.dumps(
                {
                    "kind": "development smoke, not a benchmark run: no record, no matrix",
                    "config": args.config,
                    "rows": rows,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
    return 0 if all(row["status"] == "passed" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
