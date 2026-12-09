#!/usr/bin/env python3
"""Count the compiles that end with fewer than three valid samples, from the recorded compiler replies.

An era-agnostic replay: every recorded compiler reply (``model-io-cache.jsonl``) is fed, in order, through
the CURRENT parser, normalisation, validator and the three-sample/one-repair loop, whatever guide it was
recorded under (``stage31_compile_replay.py`` is the exact replay that needs the recorded request hashes).
A compile whose replay needs more replies than were recorded is ``unaligned`` (the validator of its era
asked for a different number of repair turns).  For a compile with exactly two valid samples it reports
whether the two goals agree on EVERY field (the cases a "two agreeing samples win" rule would rescue) and
which TaskTruth goal-side fidelity checks the would-be goal fails beyond the always-failing goal-only ones.
No provider call.  DEC-103 rejected that rule; the count is the evidence.

    uv run --frozen python scripts/stage31_compile_lone_invalid.py artifacts /data/scenelab-tmp/lane-e \\
        [--since 2026-10-29T14:03]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.models.reply_parse import parse_first_object
from scenelab.stage31.compile import (
    COMPILE_SAMPLES,
    REPAIR_TURNS,
    normalise_goal,
)
from scenelab.stage31.contracts import validate_goal_with_grammar
from scenelab.stage31.core import Task
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.truth import check_compile_fidelity

TASK_SETS = ("C", "D", "D-fail", "MEV", "MEV-dev")
# goal-only fidelity checks that fail for every compile, because they need a scene
ALWAYS_FAILING = frozenset({"material_pair", "scene_goal_task", "goal_scene_task"})
TASK_ID = re.compile(r"s31-[a-z]+\d*(?:-\d+)?")


def _tasks() -> dict[str, Task]:
    tasks: dict[str, Task] = {}
    for name in TASK_SETS:
        path = Path("benchmarks/stage31") / f"{name}.json"
        if path.is_file():
            for task in load_task_set(path, validate_truth=False).tasks:
                tasks.setdefault(task.task_id, task.to_task())
    return tasks


def _replay(task: Task, raws: list[str]) -> tuple[list[dict[str, Any]], bool]:
    """The valid goals of the compile and whether the recorded replies covered the whole loop."""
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
    parser.add_argument("--since", default=None, help="only caches modified after this local time")
    args = parser.parse_args(argv)
    since = datetime.fromisoformat(args.since).timestamp() if args.since else 0.0
    tasks = _tasks()
    counts: Counter[str] = Counter()
    cases: list[str] = []
    for root in args.roots:
        for directory, _dirs, files in os.walk(root):
            if "model-io-cache.jsonl" not in files:
                continue
            cache = Path(directory) / "model-io-cache.jsonl"
            if cache.stat().st_mtime < since:
                continue
            try:
                entries = [
                    json.loads(line) for line in cache.read_text().splitlines() if line.strip()
                ]
            except ValueError:
                continue
            if not entries or entries[0].get("role") != "compiler":
                continue
            raws = [str(e["raw"]) for e in entries if e.get("role") == "compiler"]
            task_id = next((c for c in reversed(TASK_ID.findall(directory)) if c in tasks), None)
            if task_id is None or len(raws) < COMPILE_SAMPLES:
                counts["skipped"] += 1
                continue
            goals, aligned = _replay(tasks[task_id], raws)
            if not aligned:
                counts["unaligned"] += 1
                continue
            counts["compiles"] += 1
            counts[f"valid_samples={len(goals)}"] += 1
            if len(goals) == 2:
                agree = json.dumps(goals[0], sort_keys=True) == json.dumps(goals[1], sort_keys=True)
                counts["two_valid_agree_on_every_field" if agree else "two_valid_disagree"] += 1
                extra: list[str] | str = "-"
                if agree:
                    fidelity = check_compile_fidelity(
                        truth=tasks[task_id].truth, goal=goals[0], scene={}
                    )
                    extra = sorted(set(fidelity.failures) - ALWAYS_FAILING)
                cases.append(
                    f"{task_id} {'agree' if agree else 'DISAGREE'} fidelity+={extra} {directory}"
                )
    print(json.dumps(dict(counts), sort_keys=True))
    for case in cases:
        print(case)
    return 0


if __name__ == "__main__":
    sys.exit(main())
