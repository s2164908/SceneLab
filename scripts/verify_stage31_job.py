#!/usr/bin/env python3
"""Verify one retained Stage 3.1 job/evidence directory from raw bytes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scenelab.contracts.common import loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.api import verify_episode

PUBLIC_TASKS = ("C", "D", "D-fail", "MEV-dev", "MEV")


def _task(task_id: str):
    for name in PUBLIC_TASKS:
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{name}.json",
            validate_truth=True,
        )
        for task_spec in task_set.tasks:
            if task_spec.task_id == task_id:
                return task_spec.to_task()
    raise ValueError(f"no public task has id {task_id}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--write", type=Path, default=None)
    parser.add_argument(
        "--retained",
        action="store_true",
        help=(
            "a bundle retained from before the counted-evidence rules (no perturbation block, no pair"
            " table): verify it as such, not as a counted bundle"
        ),
    )
    args = parser.parse_args(argv)
    job = loads_strict(args.job.read_bytes())
    if not isinstance(job, dict):
        raise ValueError("job is not an object")
    scene = job.get("scene")
    if not isinstance(scene, dict):
        raise ValueError("job has no scene")
    candidate = Candidate(
        candidate_id=str(job.get("candidate_id") or ""),
        scene=scene,
    )
    summary = loads_strict((args.evidence / "summary.json").read_bytes())
    if not isinstance(summary, dict):
        raise ValueError("summary is not an object")
    goal = job.get("goal") if isinstance(job.get("goal"), dict) else None
    verification = verify_episode(
        task=_task(str(job.get("task_id") or "")),
        candidate=candidate,
        evidence_dir=args.evidence.resolve(),
        summary=summary,
        goal=goal,
        require_capability_files=not args.retained,
    )
    payload = {
        "schema_version": "stage31-job-verification/v1",
        "task_id": job.get("task_id"),
        "candidate_id": candidate.candidate_id,
        "scene_sha256": candidate.scene_sha256,
        "passed": verification.passed,
        "compile_fidelity": verification.compile_fidelity,
        "predicates": dict(verification.predicates),
        "metrics": dict(verification.metrics),
        "outcome_code": verification.outcome_code,
        "control_passed": verification.control_passed,
        "control_outcome_code": verification.control_outcome_code,
        "safety_violation": verification.safety_violation,
        "error": verification.error,
    }
    data = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.write is not None:
        if args.write.exists() and args.write.read_text(encoding="utf-8") != data:
            raise ValueError(f"{args.write} already exists with different bytes")
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(data, encoding="utf-8", newline="\n")
    print(data, end="")
    return 0 if verification.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
