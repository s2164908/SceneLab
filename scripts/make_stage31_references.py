#!/usr/bin/env python3
"""Generate the canonical hand-written Stage 3.1 GoalSpecV3 + SceneSpecV3 reference pairs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set

DEFAULT_OUTPUT = Path("benchmarks") / "stage31" / "references" / "C.json"


def build_document() -> dict[str, object]:
    root = repo_root()
    task_set = load_task_set(root / "benchmarks" / "stage31" / "C.json", validate_truth=True)
    references = [build_reference(task.to_task()) for task in task_set.tasks]
    return {
        "schema_version": "stage31-references/v1",
        "set_id": "C",
        "references": references,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=repo_root() / DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    output = args.out.resolve()
    data = json.dumps(build_document(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != data:
            raise SystemExit(f"{output}: stale or missing")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        if not output.is_file() or output.read_text(encoding="utf-8") != data:
            output.write_text(data, encoding="utf-8", newline="\n")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
