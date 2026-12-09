#!/usr/bin/env python3
"""Run the DEC-82 calibration jobs (classes A and B) one after the other, as one detached unit.

Writes ``artifacts/stage31-contact-calib-<run>/<family>-s<seed>/`` (the usual suite output: contacts.jsonl
with the life quantities, telemetry, receipts). Resumable: a finished job (summary.json with exit_code 0)
is skipped. Usage: stage31_run_calibration.py RUN_ID [--seeds 1..10] [--families jackal,humanoid]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from scenelab.paths import repo_root


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--seeds", default="1..10")
    parser.add_argument("--families", default="jackal,humanoid")
    args = parser.parse_args()
    first, _, last = args.seeds.partition("..")
    seeds = range(int(first), int(last or first) + 1)
    root = repo_root()
    out_root = root / "artifacts" / f"stage31-contact-calib-{args.run_id}"
    jobs_dir = out_root / "jobs"
    subprocess.run(
        [
            sys.executable,
            str(root / "scripts" / "stage31_calibration_jobs.py"),
            str(jobs_dir),
            "--seeds",
            args.seeds,
        ],
        check=True,
        cwd=root,
    )

    # The run record pins what the numbers were measured on (DEC-82: the per-step impulses depend on the solver
    # iterations, the contact modifier and the logger of the runtime they ran on).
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
                    "contains_modifier_thread_fix": subprocess.run(
                        ["git", "merge-base", "--is-ancestor", "174f40f9", "HEAD"],
                        check=False,
                        cwd=root,
                    ).returncode
                    == 0,
                    "unity_project_tree_sha": _git("rev-parse", "HEAD:UnityProjectV3"),
                    "seeds": args.seeds,
                    "families": args.families,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
    failures = 0
    for family in args.families.split(","):
        for seed in seeds:
            out = out_root / f"{family}-s{seed}"
            summary = out / "summary.json"
            if summary.is_file() and json.loads(summary.read_text()).get("exit_code") == 0:
                continue
            code = subprocess.run(
                [
                    sys.executable,
                    str(root / "scripts" / "unity_v3_suite.py"),
                    "--job",
                    str(jobs_dir / f"{family}-s{seed}.json"),
                    "--out",
                    str(out),
                    "--purpose",
                    f"calibration-{family}-s{seed}",
                    "--library-cache",
                    "off",
                    "--skip-editmode",
                    "--playmode-filter",
                    "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RunsTheDocumentedEpisode",
                ],
                cwd=root,
            ).returncode
            failures += code != 0
            print(f"{family} seed {seed}: exit {code}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
