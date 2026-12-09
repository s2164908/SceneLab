#!/usr/bin/env python3
"""RC1 planner output-cap sampling: planner calls only (a compile per prompt to get its goal), no Unity.

The Haiku planner was found CENSORED in the pre-freeze dry run: one reply stopped at the lock's 18,432 cap, so
the largest observed planner reply is a lower bound.  This script makes about 150 planner calls under a RAISED
development cap (the evolution role's 32,768) over the C and D prompts and one D-fail prompt per capability, so
``stage31_derive_output_caps.py`` can report the uncensored maximum, the p99.9 and the DEC-99 cap.

    uv run --frozen --env-file .env python scripts/stage31_planner_sampling.py \
        --out artifacts/stage31-planner-caps-r1 --total-calls 150 --budget-usd 2.0

One run directory per task (its own ``calls.jsonl`` + ``cap-state.json``), so the output-cap script reads them.
Nothing is cached (every call is a fresh sample) and nothing is written to a lock.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.paths import repo_root
from scenelab.runs_v2.provider import ProviderModelCall, adapter_for, jsonl_io_sink, jsonl_sink
from scenelab.stage31.compile import GoalCompiler
from scenelab.stage31.contracts import goal_model, scene_model
from scenelab.stage31.core import CompileError, ModelRefusal, Task
from scenelab.stage31.factory import _reply_schema, scene_template_catalogue
from scenelab.stage31.model_io import ProviderOutcomeCall
from scenelab.stage31.model_lock import HardCapModelCall, check_model_lock, load_model_lock
from scenelab.stage31.plan import ScenePlanner
from scenelab.stage31.pool_guard import PooledSpendGuard
from scenelab.stage31.task_sets import load_task_set

PER_TASK_CAP_USD = 0.25
DEVELOPMENT_PLANNER_CAP = 32768


def select_tasks() -> list[Task]:
    """Every C and D prompt and the first D-fail prompt of each capability."""
    root = repo_root() / "benchmarks" / "stage31"
    tasks = [t.to_task() for name in ("C", "D") for t in load_task_set(root / f"{name}.json").tasks]
    seen: set[int] = set()
    for spec in load_task_set(root / "D-fail.json").tasks:
        if spec.capability not in seen:
            seen.add(spec.capability)
            tasks.append(spec.to_task())
    return tasks


def call_shares(tasks: int, total_calls: int) -> list[int]:
    """Planner calls per task: even, the remainder on the first tasks."""
    base, extra = divmod(total_calls, tasks)
    return [base + (1 if index < extra else 0) for index in range(tasks)]


def with_planner_cap(configuration: Any, cap: int) -> Any:
    """A copy of the configuration whose planner role may ask for ``cap`` output tokens (a development run)."""
    roles = dict(configuration.roles)
    roles["planner"] = roles["planner"].model_copy(update={"max_output_tokens": cap})
    return configuration.model_copy(update={"roles": roles})


def _sample_task(
    task: Task, run_dir: Path, configuration: Any, calls: int, budget: float, spent_before: float
) -> dict[str, Any]:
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
        cap_usd=PER_TASK_CAP_USD,
    )
    row: dict[str, Any] = {
        "task_id": task.task_id,
        "capability": task.capability,
        "planner_calls_asked": calls,
    }
    compiler = GoalCompiler(
        call=hard_cap,
        reply_schema=_reply_schema(
            goal_model(), system_fields=("goal_id", "prompt_sha256", "source_wordings")
        ),
        effort=configuration.roles["compiler"].effort,
        max_output_tokens=configuration.roles["compiler"].max_output_tokens,
    )
    try:
        goal = dict(compiler.compile(task).goal)
    except (ModelRefusal, CapabilityRejection, CompileError) as exc:
        row.update(outcome="NO_GOAL", detail=f"{type(exc).__name__}: {str(exc)[:200]}")
        row["spent_usd"] = str(hard_cap.spent_usd)
        return row
    planner = ScenePlanner(
        call=hard_cap,
        catalogue=scene_template_catalogue,
        reply_schema=_reply_schema(scene_model(), system_fields=()),
        effort=configuration.roles["planner"].effort,
        max_output_tokens=configuration.roles["planner"].max_output_tokens,
    )
    planned = failed = 0
    for _ in range(calls):
        if spent_before + float(hard_cap.spent_usd) >= budget:
            row["stopped"] = "total budget reached"
            break
        try:
            planner.plan(task, goal)
            planned += 1
        except (
            Exception
        ) as exc:  # a malformed or truncated reply is data here, not a failure of the run
            failed += 1
            row.setdefault("errors", []).append(f"{type(exc).__name__}: {str(exc)[:160]}")
    row.update(outcome="SAMPLED", planned=planned, failed=failed, spent_usd=str(hard_cap.spent_usd))
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--total-calls", type=int, default=150)
    parser.add_argument(
        "--budget-usd", type=float, default=2.0, help="stop when the total spend reaches this"
    )
    parser.add_argument("--planner-cap", type=int, default=DEVELOPMENT_PLANNER_CAP)
    parser.add_argument("--workers", type=int, default=6, help="tasks sampled in parallel")
    parser.add_argument("--config", default="haiku-benchmark-v1")
    args = parser.parse_args(argv)
    problems = check_model_lock()
    if problems:
        print("model lock problems:", "; ".join(problems), file=sys.stderr)
        return 2
    configuration = with_planner_cap(
        load_model_lock().require_operator_verified(args.config), args.planner_cap
    )
    tasks = select_tasks()
    shares = call_shares(len(tasks), args.total_calls)
    args.out.mkdir(parents=True, exist_ok=True)
    summary_path = args.out / "summary.json"
    rows: list[dict[str, Any]] = (
        json.loads(summary_path.read_text())["rows"] if summary_path.is_file() else []
    )
    done = {row["task_id"] for row in rows}
    lock = threading.Lock()
    spent = [sum(float(row["spent_usd"]) for row in rows)]

    def one(item: tuple[Task, int]) -> None:
        task, share = item
        with lock:
            if spent[0] >= args.budget_usd:
                return
            before = spent[0]
        row = _sample_task(
            task, args.out / task.task_id, configuration, share, args.budget_usd, before
        )
        with lock:
            rows.append(row)
            spent[0] += float(row["spent_usd"])
            print(
                f"{task.task_id}: {row['outcome']} planned={row.get('planned')} failed={row.get('failed')} "
                f"spent=${row['spent_usd']} total=${spent[0]:.4f}",
                flush=True,
            )
            summary_path.write_text(json.dumps({"rows": rows}, indent=2, sort_keys=True) + "\n")

    pending = [
        (task, share) for task, share in zip(tasks, shares, strict=True) if task.task_id not in done
    ]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, pending))
    print(f"done: total spent ${spent[0]:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
