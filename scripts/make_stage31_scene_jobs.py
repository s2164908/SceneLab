#!/usr/bin/env python3
"""Emit one deterministic Unity V3 job per capability for scene-build smoke tests."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.controls import derive_control_scene
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set

DEFAULT_OUTPUT: Final = Path("fixtures") / "stage31" / "capability-jobs"


def build_jobs() -> dict[str, dict[str, Any]]:
    jobs: dict[str, dict[str, Any]] = {}
    task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json")
    for task_spec in task_set.tasks:
        task = task_spec.to_task()
        reference = build_reference(task)
        capability = task.capability
        task_id = task.task_id
        purpose = f"capability-{capability}-smoke"
        job = {
            "schema_version": "3.0",
            "task_id": task_id,
            "capability": capability,
            "prompt_sha256": task.prompt_sha256,
            "truth_sha256": task.truth_sha256,
            "candidate_id": candidate_id(reference["scene"]),
            "scene_sha256": hash_json(reference["scene"]),
            "seed": 11,
            "purpose": purpose,
            "purpose_token": purpose,
            "goal": reference["goal"],
            "scene": reference["scene"],
        }
        if capability >= 5:
            job["control_scene"] = derive_control_scene(reference["scene"], capability)
        jobs[f"capability-{capability}.json"] = job
    return jobs


def write_jobs(output: Path, *, check: bool) -> list[Path]:
    jobs = build_jobs()
    stale: list[str] = []
    paths: list[Path] = []
    for name, job in jobs.items():
        path = output / name
        paths.append(path)
        data = json.dumps(job, indent=2, sort_keys=True) + "\n"
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != data:
                stale.append(name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.is_file() or path.read_text(encoding="utf-8") != data:
                path.write_text(data, encoding="utf-8", newline="\n")
    if stale:
        raise SystemExit(f"stale Stage 3.1 scene jobs: {', '.join(stale)}")
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=repo_root() / DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    for path in write_jobs(args.out.resolve(), check=args.check):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
