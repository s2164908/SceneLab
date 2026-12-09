#!/usr/bin/env python3
"""Run the DEC-82 class-D jobs (stage31_class_d_jobs.py) one after the other, as one detached unit.

Writes ``artifacts/stage31-class-d-<run>/<family>-s<seed>-l<launch>/`` (the usual suite output plus the job's
``plan.json``) and a ``run_record.json`` pinning the head, int and Unity tree. Resumable: a finished job (summary.json
with exit_code 0) is skipped. Usage: stage31_run_class_d.py RUN_ID [--seeds 1..10] [--families jackal,humanoid]
[--theta THETA.json]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

from scenelab.paths import repo_root
from scenelab.stage31.infra_policy import InfraPolicy


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--seeds", default="1..10")
    parser.add_argument("--families", default="jackal,humanoid")
    parser.add_argument("--theta", default=None)
    parser.add_argument("--classes", default=None, help="only these classes, e.g. humanoid.head")
    args = parser.parse_args()
    root = repo_root()
    out_root = root / "artifacts" / f"stage31-class-d-{args.run_id}"
    jobs_dir = out_root / "jobs"
    command = [
        sys.executable,
        str(root / "scripts" / "stage31_class_d_jobs.py"),
        str(jobs_dir),
        "--seeds",
        args.seeds,
        "--families",
        args.families,
    ]
    if args.theta:
        command += ["--theta", args.theta]
    if args.classes:
        command += ["--classes", args.classes]
    subprocess.run(command, check=True, cwd=root)

    def _git(*git_args: str) -> str:
        return subprocess.run(
            ["git", *git_args], check=False, capture_output=True, text=True, cwd=root
        ).stdout.strip()

    record = out_root / "run_record.json"
    if not record.is_file():
        record.write_text(
            json.dumps(
                {
                    "run_id": args.run_id,
                    "head_sha": _git("rev-parse", "HEAD"),
                    "head_subject": _git("log", "-1", "--format=%s"),
                    "int_sha": _git("rev-parse", "origin/int/stage31"),
                    "unity_project_tree_sha": _git("rev-parse", "HEAD:UnityProjectV3"),
                    "seeds": args.seeds,
                    "families": args.families,
                    "classes": args.classes,
                    "theta": json.loads((jobs_dir / "theta.json").read_text()),
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
    failures = 0
    watchdog = InfraPolicy.load().watchdog
    for job in sorted(jobs_dir.glob("*-s*-l*.json")):
        if job.name.endswith(".plan.json"):
            continue
        out = out_root / job.stem
        summary = out / "summary.json"
        if summary.is_file() and json.loads(summary.read_text()).get("exit_code") == 0:
            continue
        # A Unity editor that hangs while re-opening the project (the infrastructure flake the reference runner also
        # retries once) is stopped by the load watchdog and the job runs once more; the failed attempt's bundle is kept.
        for attempt in (1, 2):
            code = subprocess.run(
                [
                    sys.executable,
                    str(root / "scripts" / "unity_v3_suite.py"),
                    "--job",
                    str(job),
                    "--out",
                    str(out),
                    "--purpose",
                    f"class-d-{job.stem}",
                    "--library-cache",
                    "off",
                    "--skip-editmode",
                    "--playmode-filter",
                    "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RunsTheDocumentedEpisode",
                    "--load-watchdog-s",
                    str(watchdog.effective_load_s),
                    "--job-timeout-s",
                    str(watchdog.effective_job_timeout_s),
                ],
                cwd=root,
            ).returncode
            if code == 0 or attempt == 2:
                break
            if out.exists():
                out.rename(out.with_name(f"{out.name}-attempt1"))
            print(f"{job.stem}: exit {code}, retrying once", flush=True)
        plan = jobs_dir / f"{job.stem}.plan.json"
        if out.is_dir() and plan.is_file():
            shutil.copyfile(plan, out / "plan.json")
        failures += code != 0
        print(f"{job.stem}: exit {code}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
