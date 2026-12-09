"""Track G task features and the easy-block flags from each frozen GoalSpec, before any run (05 §8.3; 06 §6.3).

The rule is ``eval_v2.task_features``' (PROPOSED, operator decision at G3, gap 6); the output names it with its hash, so
Prereg-1 hashes the file with the task set and ``analyze_stage3(task_features=...)`` reads it for H-C and H-K.

    uv run --frozen python scripts/task_features.py --task-set TASKSET.json --out reports/task_features.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.contracts.v2.campaign import TaskSet
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.eval_v2.task_features import task_features
from scenelab.paths import repo_root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--task-set", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    root = repo_root()
    tasks = {
        t.task_id: (GoalSpec.model_validate_json((root / t.goal).read_bytes()), t.family, t.robot)
        for t in TaskSet.model_validate_json(args.task_set.read_bytes()).tasks
        if t.track == "G" and not t.dev
    }
    out = task_features(tasks)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    easy = sorted(k for k, v in out["tasks"].items() if v["easy"])
    print(
        json.dumps(
            {"tasks": len(out["tasks"]), "easy": len(easy), "rule_sha256": out["rule"]["sha256"]}
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
