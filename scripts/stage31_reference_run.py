#!/usr/bin/env python3
"""Run the hand-written reference scene of public tasks through the production Unity executor.

For each (task, seed) it builds the task's reference candidate (``reference_factory.build_reference``),
executes the hazard episode (with the same-launch benign control and, for capability 7, the
forced-entry episode) through ``UnityV3Executor`` and verifies it with ``verify_v3`` from the raw bytes,
including the frozen vehicle envelope when ``--envelope`` is given.  It is the K1 evidence runner:
"hand-written references pass seeds 11/22/33".  No model is called.  The seed is the evaluation seed;
the executor derives the episode's perturbation seed from it, as in a real evaluation.

    uv run --frozen python scripts/stage31_reference_run.py --task-id s31-c8 --task-id s31-d8-1 \
        --seed 11 --seed 22 --seed 33 --out artifacts/stage31-ref-veh-r1 --envelope 0.03,6.182
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate, Task
from scenelab.stage31.execute import InfraExecutionError, UnityV3Executor
from scenelab.stage31.factory import EPISODE_PLAYMODE_FILTER
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.physical import VehicleEnvelope

PUBLIC = ("C", "D", "D-fail", "MEV-dev", "MEV")
# The ISARC 2027 site task sets (branch isarc27/site-tasks), searched after the Stage 3.1 sets.
SITE = ("site", "site-dev")
# Infrastructure reasons that get one automatic re-run of the same (task, seed) here, as the pipeline does
# (it allows two): a Unity editor that hangs while re-opening the project is ~0.2 % of launches.
RETRY_ONCE = ("suite_timeout", "unity_crash")


def set_aside_stale_evidence(evidence: Path) -> Path | None:
    """Move a leftover evidence directory of an earlier run out of the way before this run writes there.

    The executor writes into the directory it is given and leaves files it does not rewrite, so a run
    into a reused ``--out`` would otherwise mix this run's files with another run's (29 Oct: c9 seed 33
    of a new r4 held yesterday's receipt next to today's job.json).  The old directory is kept as
    ``<dir>-stale-<its mtime>``, never deleted.  Returns where it went, or None when there was none."""
    if not evidence.exists() or not any(evidence.iterdir()):
        return None
    stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(evidence.stat().st_mtime))
    target = evidence.with_name(f"{evidence.name}-stale-{stamp}")
    suffix = 1
    while target.exists():
        suffix += 1
        target = evidence.with_name(f"{evidence.name}-stale-{stamp}-{suffix}")
    evidence.rename(target)
    return target


def execute_with_one_retry(executor: Any, **kwargs: Any) -> tuple[Any, list[str]]:
    """``executor.execute(**kwargs)``, re-run once after a retryable infrastructure failure.

    The failed attempt's evidence is kept beside the retry (``<dir>-attempt1-<reason>``), never deleted. A
    second failure, or any other reason, propagates. Returns the execution and the failures that were retried."""
    retried: list[str] = []
    evidence = Path(kwargs["evidence_dir"])
    for attempt in (1, 2):
        try:
            return executor.execute(**kwargs), retried
        except InfraExecutionError as exc:
            if attempt == 2 or exc.reason not in RETRY_ONCE:
                raise
            retried.append(f"{exc.reason}: {str(exc)[:300]}")
            if evidence.exists():
                evidence.rename(
                    evidence.with_name(f"{evidence.name}-attempt{attempt}-{exc.reason}")
                )
    raise AssertionError("unreachable")


def find_task(task_id: str) -> Task:
    paths = [repo_root() / "benchmarks" / "stage31" / f"{name}.json" for name in PUBLIC]
    paths += [repo_root() / "benchmarks" / "isarc27" / f"{name}.json" for name in SITE]
    for path in paths:
        if not path.is_file():
            continue
        task_set = load_task_set(path)
        for spec in task_set.tasks:
            if spec.task_id == task_id:
                return spec.to_task()
    raise SystemExit(f"no public task has id {task_id}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--task-id", action="append", required=True)
    parser.add_argument("--seed", type=int, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--envelope", default=None, help="t_lat_s,a_cal_m_s2 (the frozen vehicle envelope)"
    )
    parser.add_argument("--profile", choices=("episode", "full"), default="episode")
    parser.add_argument(
        "--production-verifier",
        action="store_true",
        help="verify with scenelab.stage31.verifier.make_verifier (the committed envelopes), "
        "as a counted evaluation does; --envelope is then refused",
    )
    parser.add_argument(
        "--shader-cache",
        choices=("off", "auto", "locked"),
        default="off",
        help="the suite's --shader-cache; off (default) is the counted gate path (DEC-104), so the "
        "re-count neither seeds from nor publishes to the shader store",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="keep the rows of an earlier run in --out/summary.json and skip their (task, seed)",
    )
    parser.add_argument(
        "--capture-media",
        type=Path,
        default=None,
        metavar="DIR",
        help="opt-in: capture the episode frames (DEFAULT_FRAME_REQUEST) and build the playable files under "
        "DIR/<task>/<purpose>-<candidate>/, as a capturing demo executor does; the executor then scales "
        "its job and suite timeouts by DEMO_CAPTURE_TIMEOUT_FACTOR.  Off by default.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="build every reference scene and print the plan; launch no Unity",
    )
    args = parser.parse_args(argv)
    if args.production_verifier and args.envelope:
        parser.error("--production-verifier takes the committed envelopes; drop --envelope")
    if args.validate_only:
        plan = []
        for task_id in args.task_id:
            task = find_task(task_id)
            reference = build_reference(task)
            plan.append(
                {
                    "task_id": task_id,
                    "capability": task.capability,
                    "scene": bool(reference["scene"]),
                }
            )
        print(json.dumps({"tasks": plan, "seeds": args.seed, "out": str(args.out)}, sort_keys=True))
        return 0
    envelope = None
    if args.envelope:
        t_lat, a_cal = (float(v) for v in args.envelope.split(","))
        envelope = VehicleEnvelope(t_lat_s=t_lat, a_cal_m_s2=a_cal)

    # The executor passes ``goal`` only to a verifier that names it, so the parameters are explicit.
    def explicit_verifier(
        *,
        task: Task,
        candidate: Candidate,
        purpose: Any,
        evidence_dir: Path,
        summary: Any,
        goal: Any = None,
    ) -> Any:
        return verify_episode(
            task=task,
            candidate=candidate,
            purpose=purpose,
            evidence_dir=evidence_dir,
            summary=summary,
            goal=goal,
            vehicle_envelope=envelope,
        )

    if args.production_verifier:
        from scenelab.stage31.verifier import make_verifier

        verifier: Any = make_verifier()
    else:
        verifier = explicit_verifier
    watchdog = InfraPolicy.load().watchdog
    # Frame capture is opt-in; without --capture-media the executor is built exactly as before.
    capture: dict[str, Any] = (
        {"capture": True, "demo_media_dir": args.capture_media.resolve()}
        if args.capture_media is not None
        else {}
    )
    executor = UnityV3Executor(
        verifier=verifier,
        lock_mode="auto",
        shader_cache=args.shader_cache,
        load_watchdog_s=watchdog.effective_load_s,
        job_timeout_s=watchdog.effective_job_timeout_s,
        suite_timeout_s=watchdog.effective_suite_timeout_s,
        playmode_filter=EPISODE_PLAYMODE_FILTER if args.profile == "episode" else None,
        skip_editmode=args.profile == "episode",
        **capture,
    )
    rows: list[dict[str, Any]] = []
    summary_path = args.out / "summary.json"
    if args.resume and summary_path.is_file():
        rows = json.loads(summary_path.read_text(encoding="utf-8"))
    finished = {(row["task_id"], row["seed"]) for row in rows}
    for task_id in args.task_id:
        task = find_task(task_id)
        reference = build_reference(task)
        scene = reference["scene"]
        candidate = Candidate(candidate_id=candidate_id(scene), scene=scene)
        for seed in args.seed:
            if (task_id, seed) in finished:
                print(
                    f"resume: {task_id} seed {seed} already has a row", file=sys.stderr, flush=True
                )
                continue
            evidence = args.out / f"{task_id}-s{seed}"
            moved = set_aside_stale_evidence(evidence)
            if moved is not None:
                print(f"set aside an earlier run's evidence: {moved}", file=sys.stderr, flush=True)
            started = time.monotonic()
            execution, retried = execute_with_one_retry(
                executor,
                task=task,
                candidate=candidate,
                seed=seed,
                purpose="hazard",
                evidence_dir=str(evidence),
                goal=reference["goal"],
            )
            v = execution.verification
            failed = sorted(k for k, ok in v.predicates.items() if not ok)
            row = {
                "task_id": task_id,
                "seed": seed,
                "outcome": v.outcome_code,
                "control_outcome": v.control_outcome_code,
                "control_passed": v.control_passed,
                "compile_fidelity": v.compile_fidelity,
                "safety_violation": v.safety_violation,
                "error": v.error,
                "failed_predicates": failed,
                "min_impact_clearance_m": v.metrics.get("min_impact_clearance_m"),
                "approach_speed_m_s": v.metrics.get("vehicle_approach_speed_m_s"),
                "stop_gap_m": v.metrics.get("derived_stop_gap_m"),
                "worker_s": round(execution.worker_seconds, 1),
                "wall_s": round(time.monotonic() - started, 1),
                "evidence": str(evidence),
                "attempts": 1 + len(retried),
                "infra_retries": retried,
            }
            row["pass"] = (
                not failed
                and v.safety_violation is None
                and v.error is None
                and (v.control_passed in (True, None))
                and v.compile_fidelity
            )
            rows.append(row)
            print(json.dumps(row, sort_keys=True), flush=True)
            args.out.mkdir(parents=True, exist_ok=True)
            summary_path.write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n")
    return 0 if all(r["pass"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
