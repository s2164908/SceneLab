#!/usr/bin/env python3
"""Prove that every seeded failing candidate really fails on Unity (D-fail, MEV-dev, MEV).

A seeded failure is only a memory source if its bytes fail the verifier for the named reason.  This
script writes one job per failing candidate (the candidate's scene against the task's reference
goal), runs each once through ``unity_v3_suite.py`` (episode-only PlayMode filter, fair worker
lock), then recomputes every verdict with ``verify_v3``.  A candidate that passes, or fails
only for an infrastructure reason, is reported so its defect argument can be re-derived.

    jobs     write the job files and print the list
    run      launch the jobs, resumable, one fresh launch each
    analyze  recompute the verdicts and write the report
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.controls import derive_control_scene, derive_forced_entry_scene
from scenelab.stage31.core import Candidate
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.scene_factory import scene_for_mapping
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.api import verify_episode

SETS = ("D-fail", "MEV-dev")
# Plan section 4: MEV is never run before the comparison, whose first step is the only allowed
# execution of an MEV failing candidate.  This runner refuses MEV outright.
REFUSED_SETS = frozenset({"MEV"})
EPISODE_FILTER = "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RunsTheDocumentedEpisode"


class MevRefused(SystemExit):
    """Raised when asked to build, run or analyse an MEV task."""


def mev_task_ids() -> frozenset[str]:
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "MEV.json", validate_truth=True
    )
    return frozenset(spec.task_id for spec in task_set.tasks)


def refuse_mev(names: Any) -> None:
    refused = REFUSED_SETS.intersection(names) if all(isinstance(n, str) for n in names) else set()
    if refused:
        raise MevRefused(
            f"refusing to touch MEV: {sorted(refused)} never runs before the comparison"
        )


def refuse_mev_task_ids(task_ids: Any) -> None:
    hit = sorted(set(task_ids) & mev_task_ids())
    if hit:
        raise MevRefused(f"refusing MEV task ids (never run before the comparison): {hit}")


def _tasks(names: tuple[str, ...]) -> list[Any]:
    refuse_mev(names)
    out = []
    for name in names:
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{name}.json", validate_truth=True
        )
        out.extend(task_set.tasks)
    return out


def build_job(spec: Any, seed: int = 11) -> dict[str, Any]:
    task = spec.to_task()
    goal = build_reference(task)["goal"]
    scene = scene_for_mapping(spec.failing_candidate)
    scene["goal_sha256"] = hash_json(goal)
    job: dict[str, Any] = {
        "schema_version": "3.0",
        "task_id": task.task_id,
        "capability": task.capability,
        "prompt_sha256": task.prompt_sha256,
        "truth_sha256": task.truth_sha256,
        "candidate_id": candidate_id(scene),
        "scene_sha256": hash_json(scene),
        "seed": seed,
        "purpose": f"seeded-baseline-{task.task_id}",
        "purpose_token": f"seeded-baseline-{task.task_id}",
        "goal": goal,
        "scene": scene,
    }
    if task.capability >= 5:
        job["control_scene"] = derive_control_scene(scene, task.capability)
    if task.capability == 7:
        job["forced_entry_scene"] = derive_forced_entry_scene(scene)
    return job


def cmd_jobs(args: argparse.Namespace) -> int:
    out = args.jobs.resolve()
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for spec in _tasks(tuple(args.sets)):
        job = build_job(spec)
        (out / f"{spec.task_id}.json").write_text(
            json.dumps(job, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        count += 1
    print(f"wrote {count} jobs to {out}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    jobs = args.jobs.resolve()
    out = args.out.resolve()
    names = [path.stem for path in sorted(jobs.glob("*.json"))]
    refuse_mev_task_ids([*names, *args.only])
    if args.only:
        names = [name for name in names if name in set(args.only)]
    for name in names:
        target = out / name
        summary = target / "summary.json"
        if summary.is_file() and json.loads(summary.read_text()).get("exit_code") == 0:
            continue
        command = [
            sys.executable,
            str(repo_root() / "scripts" / "unity_v3_suite.py"),
            "--job",
            str(jobs / f"{name}.json"),
            "--out",
            str(target),
            "--playmode-filter",
            EPISODE_FILTER,
        ]
        print("launch", name, flush=True)
        code = subprocess.run(command, check=False).returncode
        print("done", name, "rc", code, flush=True)
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    out = args.out.resolve()
    refuse_mev(args.sets)
    specs = {spec.task_id: spec for spec in _tasks(tuple(args.sets))}
    rows: list[dict[str, Any]] = []
    for task_id, spec in sorted(specs.items()):
        directory = out / task_id
        summary_path = directory / "summary.json"
        row: dict[str, Any] = {
            "task_id": task_id,
            "capability": spec.capability,
            "defect": (spec.failing_candidate or {}).get("defect"),
        }
        if not summary_path.is_file():
            row["status"] = "not_run"
            rows.append(row)
            continue
        summary = loads_strict(summary_path.read_bytes())
        if summary.get("exit_code") != 0:
            row["status"] = "infrastructure_or_build_failure"
            row["detail"] = summary.get("error") or summary.get("attention")
            rows.append(row)
            continue
        job = loads_strict((directory / "job.json").read_bytes())
        verification = verify_episode(
            task=spec.to_task(),
            candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
            evidence_dir=directory,
            summary=summary,
            goal=job["goal"],
        )
        row["status"] = "fails_as_intended" if not verification.passed else "PASSES_UNEXPECTEDLY"
        row["failed_predicates"] = sorted(verification.failed)
        row["error"] = verification.error
        rows.append(row)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    report = {"schema_version": "stage31-seeded-baselines/v1", "counts": counts, "rows": rows}
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.write:
        args.write.write_text(text, encoding="utf-8")
    print(json.dumps(counts, sort_keys=True))
    for row in rows:
        if row["status"] != "fails_as_intended":
            print(" ", row["task_id"], row["defect"], row["status"])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    jobs = sub.add_parser("jobs")
    jobs.add_argument("--jobs", type=Path, required=True)
    jobs.add_argument("--sets", nargs="+", default=list(SETS))
    jobs.set_defaults(func=cmd_jobs)
    run = sub.add_parser("run")
    run.add_argument("--jobs", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--only", nargs="*", default=[])
    run.set_defaults(func=cmd_run)
    analyze = sub.add_parser("analyze")
    analyze.add_argument("--out", type=Path, required=True)
    analyze.add_argument("--sets", nargs="+", default=list(SETS))
    analyze.add_argument("--write", type=Path, default=None)
    analyze.set_defaults(func=cmd_analyze)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
