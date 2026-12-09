#!/usr/bin/env python3
"""Per public prompt: how often its three compile samples disagree, and on which fields (DEC-109).

A replay of recorded compiler replies (``model-io-cache.jsonl``; no provider call) through the current
parser, normalisation, validator and the three-sample/one-repair loop.  For each compile with three valid
samples it records the fields on which the samples differ and whether any field has no strict majority
(the vote's failure).  ``--prompt-hash`` keeps only the records made under one compiler prompt (the
lock's ``prompt_hashes.compiler``), ``--since`` only caches modified after a local time.  Public task sets
only (C, D, D-fail, MEV-dev).

    uv run --frozen python scripts/stage31_compile_open_values.py artifacts /data/scenelab-tmp/lane-e \\
        [--since 2026-10-29T14:03] [--prompt-hash <sha256>] [--json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.models.reply_parse import parse_first_object
from scenelab.stage31.compile import COMPILE_SAMPLES, REPAIR_TURNS, normalise_goal
from scenelab.stage31.contracts import validate_goal_with_grammar
from scenelab.stage31.core import Task
from scenelab.stage31.task_sets import load_task_set

PUBLIC_SETS = ("C", "D", "D-fail", "MEV-dev")
TASK_ID = re.compile(r"s31-[a-z]+\d*(?:-\d+)?")
_MISSING = object()


@dataclass(frozen=True)
class TripleStats:
    paths: list[str] = field(default_factory=list)  # fields on which the samples differ
    no_majority_paths: list[str] = field(default_factory=list)  # fields with no strict majority

    @property
    def no_majority(self) -> bool:
        return bool(self.no_majority_paths)


def _leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    """Dictionaries recurse; scalars and lists are one value each, as in the compile vote."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            out.update(_leaves(item, f"{prefix}/{key}"))
        return out
    return {prefix: value}


def _identity(value: Any) -> bytes:
    return b"<missing>" if value is _MISSING else canonical_json_bytes(value)


def triple_stats(goals: list[dict[str, Any]]) -> TripleStats:
    """The differing fields of the samples and the fields with no strict majority."""
    leaves = [_leaves(goal) for goal in goals]
    paths = sorted({path for row in leaves for path in row})
    differing: list[str] = []
    no_majority: list[str] = []
    for path in paths:
        counts = Counter(_identity(row.get(path, _MISSING)) for row in leaves)
        if len(counts) > 1:
            differing.append(path)
            if counts.most_common(1)[0][1] * 2 <= len(goals):
                no_majority.append(path)
    return TripleStats(differing, no_majority)


def compile_key(task_id: str, raws: list[str]) -> str:
    """One compile, wherever its cache was copied (the memory runs replay one compile many times)."""
    digest = hashlib.sha256(json.dumps([task_id, raws]).encode()).hexdigest()
    return digest


def _tasks() -> dict[str, Task]:
    tasks: dict[str, Task] = {}
    for name in PUBLIC_SETS:
        path = Path("benchmarks/stage31") / f"{name}.json"
        if path.is_file():
            for task in load_task_set(path, validate_truth=False).tasks:
                tasks.setdefault(task.task_id, task.to_task())
    return tasks


def _valid_goals(task: Task, raws: list[str]) -> tuple[list[dict[str, Any]], bool]:
    replies = iter(raws)
    goals: list[dict[str, Any]] = []
    for _sample in range(COMPILE_SAMPLES):
        for _attempt in range(REPAIR_TURNS + 1):
            raw = next(replies, None)
            if raw is None:
                return goals, False
            if not raw.strip():
                break
            try:
                reply = parse_first_object(raw).obj
                reply["goal_id"] = task.task_id
                reply["prompt_sha256"] = task.prompt_sha256
                reply["source_wordings"] = {"task": task.prompt}
                normalise_goal(reply)
                goals.append(dict(validate_goal_with_grammar(reply)))
            except CapabilityRejection:
                continue
            except Exception:
                continue
            break
    return goals, True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--since", default=None)
    parser.add_argument("--prompt-hash", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    since = datetime.fromisoformat(args.since).timestamp() if args.since else 0.0
    tasks = _tasks()
    per: dict[str, Counter[str]] = defaultdict(Counter)
    seen: set[str] = set()
    paths: dict[str, Counter[str]] = defaultdict(Counter)
    for root in args.roots:
        for directory, _dirs, files in os.walk(root):
            if "model-io-cache.jsonl" not in files:
                continue
            cache = Path(directory) / "model-io-cache.jsonl"
            if cache.stat().st_mtime < since:
                continue
            try:
                entries = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
            except ValueError:
                continue
            compiler = [e for e in entries if e.get("role") == "compiler"]
            if not compiler or entries[0].get("role") != "compiler":
                continue
            if args.prompt_hash and any(
                e.get("prompt_sha256") != args.prompt_hash for e in compiler
            ):
                continue
            task_id = next((c for c in reversed(TASK_ID.findall(directory)) if c in tasks), None)
            if task_id is None or len(compiler) < COMPILE_SAMPLES:
                continue
            raws = [str(e["raw"]) for e in compiler]
            key = compile_key(task_id, raws)
            if key in seen:
                continue
            seen.add(key)
            goals, aligned = _valid_goals(tasks[task_id], raws)
            if not aligned:
                continue
            row = per[task_id]
            row["compiles"] += 1
            if len(goals) != COMPILE_SAMPLES:
                row["not_three_valid"] += 1
                continue
            stats = triple_stats(goals)
            if stats.paths:
                row["disagreeing"] += 1
                paths[task_id].update(stats.paths)
            if stats.no_majority:
                row["no_majority"] += 1
    rows = {
        task: {**dict(counter), "top_fields": dict(paths[task].most_common(4))}
        for task, counter in sorted(per.items())
    }
    if args.json:
        print(json.dumps(rows, indent=1, sort_keys=True))
        return 0
    print(f"{'task':12} {'n':>4} {'disagree':>9} {'no-majority':>12}  top disagreeing fields")
    for task, row in rows.items():
        print(
            f"{task:12} {row['compiles']:>4} {row.get('disagreeing', 0):>9} "
            f"{row.get('no_majority', 0):>12}  {row['top_fields']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
