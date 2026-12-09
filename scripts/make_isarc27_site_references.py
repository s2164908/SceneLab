#!/usr/bin/env python3
"""Generate the hand-written ISARC 2027 site reference pairs (GoalSpecV3 + SceneSpecV3).

One reference per site task: the W1 task of capabilities 2, 5 and 8 in ``benchmarks/isarc27/site.json``.
``reference_factory.build_reference`` builds them exactly as it builds the Stage 3.1 references; the
truth's site shell becomes the GoalSpec ``shell_id`` (the Unity builder dresses it over the base shell's
geometry) and the cap-5 truth's 3.5 m slab drop is realised in the scene.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Final

from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set

DEFAULT_OUTPUT: Final = Path("benchmarks") / "isarc27" / "references" / "site.json"
TASK_SET: Final = Path("benchmarks") / "isarc27" / "site.json"
REFERENCE_TASKS: Final = ("i27-s2-w1", "i27-s5-w1", "i27-s8-w1")


def build_document() -> dict[str, Any]:
    task_set = load_task_set(repo_root() / TASK_SET, validate_truth=True)
    by_id = {spec.task_id: spec for spec in task_set.tasks}
    return {
        "schema_version": "stage31-references/v1",
        "set_id": task_set.set_id,
        "references": [build_reference(by_id[task_id].to_task()) for task_id in REFERENCE_TASKS],
    }


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=repo_root() / DEFAULT_OUTPUT)
    parser.add_argument(
        "--check", action="store_true", help="fail if the committed file differs from the generator"
    )
    args = parser.parse_args(argv)
    output = args.out.resolve()
    data = render(build_document())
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
