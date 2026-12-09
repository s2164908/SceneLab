#!/usr/bin/env python3
"""Live compile smoke: the three-sample GoalSpecV3 compile for every task of one Stage 3.1 set.

Compile only: no planner, no Unity.  It uses the production ``GoalCompiler`` through the same
provider -> hard per-evaluation cap -> resume cache chain as ``build_pipeline``, with one run
directory per task so each task has its own ``--budget-usd`` cap.  It writes ``summary.json`` and
prints one line per task.  Refusals (empty reply), typed rejections and invalid compiles are
recorded, never retried here.

    uv run --frozen --env-file .env python scripts/stage31_compile_smoke.py \
        --tasks benchmarks/stage31/C.json --out artifacts/stage31-compile-smoke-r1 --budget-usd 0.25
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.runs_v2.provider import ProviderModelCall, adapter_for, jsonl_io_sink, jsonl_sink
from scenelab.stage31.compile import GoalCompiler
from scenelab.stage31.contracts import goal_model
from scenelab.stage31.core import CompileError, ModelRefusal
from scenelab.stage31.factory import _reply_schema
from scenelab.stage31.model_io import CachedModelCall, ProviderOutcomeCall
from scenelab.stage31.model_lock import (
    HardCapModelCall,
    check_model_lock,
    load_model_lock,
    write_model_lock,
)
from scenelab.stage31.pool_guard import PooledSpendGuard
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.truth import check_compile_fidelity


def _flatten(value: Any, prefix: str = "") -> dict[str, str]:
    if isinstance(value, dict):
        out: dict[str, str] = {}
        for key, child in value.items():
            out.update(_flatten(child, f"{prefix}/{key}"))
        return out
    return {prefix or "/": json.dumps(value, sort_keys=True)}


def _agreement(goals: list[dict[str, Any]]) -> dict[str, Any]:
    """Field-level agreement of the three valid samples (leaf paths of the nested objects)."""
    flats = [_flatten(goal) for goal in goals]
    paths = sorted({path for flat in flats for path in flat})
    disagree = [path for path in paths if len({flat.get(path, "<missing>") for flat in flats}) > 1]
    return {
        "fields": len(paths),
        "unanimous": len(paths) - len(disagree),
        "disagreeing": disagree,
    }


def _run_task(task: Any, run_dir: Path, configuration: Any, budget: float) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    provider = ProviderModelCall(
        adapter_for(configuration.model),
        configuration.model,
        sink=jsonl_sink(run_dir / "calls.jsonl"),
        guard=PooledSpendGuard.from_env(),
        io_sink=jsonl_io_sink(run_dir / "io.jsonl"),
        record_trailing_text=True,
    )
    hard_cap = HardCapModelCall(
        ProviderOutcomeCall(provider),
        configuration,
        state_path=run_dir / "cap-state.json",
        cap_usd=budget,
    )
    cache = CachedModelCall(hard_cap, run_dir / "model-io-cache.jsonl")
    compiler = GoalCompiler(
        call=cache,
        reply_schema=_reply_schema(
            goal_model(), system_fields=("goal_id", "prompt_sha256", "source_wordings")
        ),
        effort=configuration.roles["compiler"].effort,
        max_output_tokens=configuration.roles["compiler"].max_output_tokens,
    )
    row: dict[str, Any] = {
        "task_id": task.task_id,
        "capability": task.capability,
        "prompt_sha256": task.prompt_sha256,
    }
    try:
        result = compiler.compile(task)
    except ModelRefusal as exc:
        row.update(outcome="MODEL_REFUSAL", detail=str(exc))
    except CapabilityRejection as exc:
        row.update(outcome="UNSUPPORTED_CAPABILITY", detail=str(exc)[:400])
    except CompileError as exc:
        row.update(outcome="COMPILE_ERROR", detail=str(exc)[:600])
    else:
        goals = [dict(sample.goal) for sample in result.samples if sample.goal is not None]
        fidelity = check_compile_fidelity(truth=task.truth, goal=result.goal, scene={})
        row.update(
            outcome="COMPILED",
            goal_sha256=hash_json(result.goal),
            samples=[sample.as_json() for sample in result.samples],
            agreement=_agreement(goals),
            identical_samples=len({hash_json(goal) for goal in goals}) == 1,
            fidelity_failures_goal_only=list(fidelity.failures),
            fidelity_checked=list(fidelity.checked),
            expected_outcome_matches=result.goal.get("expected_outcome")
            == task.truth.get("expected_outcome"),
        )
        row["cost"] = result.as_json()["cost"]
    row["spent_usd"] = str(hard_cap.spent_usd)
    row["reserved_usd"] = str(hard_cap.reserved_usd)
    row["calls"] = hard_cap.calls
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget-usd", type=float, required=True, help="hard cap PER TASK")
    parser.add_argument("--config", default="haiku-benchmark-v1")
    parser.add_argument("--capability", type=int, action="append", default=[])
    parser.add_argument(
        "--scratch-lock",
        type=Path,
        default=None,
        help="write the model lock for the current prompts here and use it, leaving the committed one alone",
    )
    args = parser.parse_args(argv)

    lock_path = args.scratch_lock
    if lock_path is not None:
        write_model_lock(lock_path)
    problems = check_model_lock(lock_path)
    if problems:
        print("model lock problems:", "; ".join(problems), file=sys.stderr)
        return 2
    lock = load_model_lock(lock_path)
    configuration = lock.require_operator_verified(args.config)
    tasks = [t.to_task() for t in load_task_set(args.tasks).tasks]
    if args.capability:
        tasks = [t for t in tasks if t.capability in set(args.capability)]
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for task in tasks:
        row = _run_task(task, args.out / task.task_id, configuration, args.budget_usd)
        rows.append(row)
        print(
            f"cap {row['capability']} {row['task_id']}: {row['outcome']} "
            f"calls={row['calls']} spent=${row['spent_usd']}",
            flush=True,
        )
        (args.out / "summary.json").write_text(
            json.dumps({"config": args.config, "rows": rows}, indent=2, sort_keys=True) + "\n"
        )
    total = sum(float(r["spent_usd"]) for r in rows)
    print(f"total spent ${total:.4f} over {len(rows)} tasks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
