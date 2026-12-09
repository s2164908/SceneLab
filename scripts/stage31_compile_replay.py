#!/usr/bin/env python3
"""Replay recorded 3-sample compiles through the production GoalCompiler, from the model-IO cache only.

Every run directory that holds a ``model-io-cache.jsonl`` whose first call is the compiler (the compile
smoke, the live runs, the memory runs) is replayed against the CURRENT compile guide and vote rule: no
provider is reachable (a call raises), so a directory recorded under another guide or prompt shows as a
``replay_mismatch`` instead of being re-asked.  Prints the outcome counts, the field-wise disagreement
profile of the compiles that merged (``/hazards`` and so on, per task), and the compiles that failed.

    uv run --frozen python scripts/stage31_compile_replay.py artifacts /data/scenelab-tmp/lane-e
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.stage31.compile import GoalCompiler
from scenelab.stage31.contracts import goal_model
from scenelab.stage31.core import CompileError, ModelRefusal, Task
from scenelab.stage31.factory import _reply_schema
from scenelab.stage31.model_io import CachedModelCall, ModelCacheMismatch
from scenelab.stage31.model_lock import load_model_lock
from scenelab.stage31.task_sets import load_task_set

TASK_SETS = ("C", "D", "D-fail", "MEV", "MEV-dev")
TASK_ID = re.compile(r"s31-[a-z]+\d*(?:-\d+)?")


def _agreement_of(goals: list[dict[str, Any]]) -> list[str]:
    """The disagreeing field paths, by the compile smoke's own measure."""
    path = Path(__file__).with_name("stage31_compile_smoke.py")
    spec = importlib.util.spec_from_file_location("stage31_compile_smoke", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [str(p) for p in module._agreement(goals)["disagreeing"]]


def _tasks() -> dict[str, Task]:
    tasks: dict[str, Task] = {}
    for name in TASK_SETS:
        path = Path("benchmarks/stage31") / f"{name}.json"
        if path.is_file():
            for task in load_task_set(path, validate_truth=False).tasks:
                tasks.setdefault(task.task_id, task.to_task())
    return tasks


def _provider_unreachable(_call: object) -> tuple[str, object]:
    raise RuntimeError("provider call during replay")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    args = parser.parse_args(argv)
    tasks = _tasks()
    configuration = load_model_lock().require_operator_verified("haiku-benchmark-v1")
    schema = _reply_schema(
        goal_model(), system_fields=("goal_id", "prompt_sha256", "source_wordings")
    )
    outcomes: Counter[str] = Counter()
    per_task: dict[str, Counter[str]] = defaultdict(Counter)
    disagreeing_paths: Counter[str] = Counter()
    failures: list[tuple[str, str, str]] = []
    for root in args.roots:
        for directory, _dirs, files in os.walk(root):
            cache_path = Path(directory) / "model-io-cache.jsonl"
            if "model-io-cache.jsonl" not in files:
                continue
            with cache_path.open(encoding="utf-8") as handle:
                if '"role":"compiler"' not in handle.readline():
                    continue
            task_id = next((c for c in reversed(TASK_ID.findall(directory)) if c in tasks), None)
            if task_id is None:
                outcomes["unknown_task"] += 1
                continue
            compiler = GoalCompiler(
                call=CachedModelCall(_provider_unreachable, cache_path),  # type: ignore[arg-type]
                reply_schema=schema,
                effort=configuration.roles["compiler"].effort,
                max_output_tokens=configuration.roles["compiler"].max_output_tokens,
            )
            try:
                result = compiler.compile(tasks[task_id])
            except CapabilityRejection as exc:
                key = "unsupported_capability"
                failures.append((directory, task_id, f"{key}: {str(exc)[:110]}"))
            except CompileError as exc:
                key = "compile_error"
                failures.append((directory, task_id, str(exc)[:120]))
            except ModelRefusal:
                key = "refusal"
            except (ModelCacheMismatch, RuntimeError, ValueError, KeyError):
                key = "replay_mismatch"  # recorded under another guide, prompt or vote rule
            else:
                key = "compiled"
                per_task[task_id]["triples"] += 1
                paths = _agreement_of([dict(s.goal) for s in result.samples if s.goal is not None])
                if paths:
                    per_task[task_id]["with_disagreement"] += 1
                    disagreeing_paths.update(paths)
            outcomes[key] += 1
            per_task[task_id][key] += 1
    print(json.dumps(dict(outcomes)))
    print(json.dumps({"disagreeing_paths": dict(disagreeing_paths.most_common())}))
    print(json.dumps({t: dict(c) for t, c in sorted(per_task.items())}, indent=0))
    for failure in failures:
        print(failure)
    return 0


if __name__ == "__main__":
    sys.exit(main())
