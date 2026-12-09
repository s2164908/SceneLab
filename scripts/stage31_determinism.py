#!/usr/bin/env python3
"""S-DET: five fresh launches per canonical job, the byte comparison and the frozen tau script.

``run`` launches ``unity_v3_suite.py`` once per (job, repeat), resumably, repeat-major so a partial
batch still covers every shell.  ``analyze`` compares the launches: sha256 of every evidence file,
per-metric spread, and tau(metric) = max(2 x spread, floor) with the floors in
``scenelab.verify_v3.determinism``.  Floors never come from rehearsal data.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.playmode_results import episode_verdict
from scenelab.verify_v3.determinism import (
    EpisodeExclusion,
    check_exclusion_limits,
    derive_tau,
    evidence_hashes,
    floor_for,
    launch_scalars,
    tau_launches_share_one_draw,
)

SHELL_OF = {
    "capability-1": "test_pad",
    "capability-2": "apartment",
    "capability-3": "yard",
    "capability-4": "apartment",
    "capability-5": "cliff",
    "capability-6": "lakeside",
    "capability-7": "lakeside",
    "capability-8": "street",
    "capability-9": "street",
}
EPISODE_FILTER = "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RunsTheDocumentedEpisode"


def _launch_dir(out: Path, job: str, repeat: int) -> Path:
    return out / job / f"fresh-{repeat}"


def run(args: argparse.Namespace) -> int:
    jobs = args.jobs.resolve()
    out = args.out.resolve()
    names = [name for name in args.job_names if (jobs / f"{name}.json").is_file()]
    for repeat in range(1, args.repeats + 1):
        for name in names:
            target = _launch_dir(out, name, repeat)
            summary = target / "summary.json"
            if summary.is_file():
                verdict = episode_verdict(target)
                if verdict.passed:
                    continue
                if verdict.status == "refused":
                    print("REFUSED", verdict.message(target), file=sys.stderr, flush=True)
            command = [
                sys.executable,
                str(repo_root() / "scripts" / "unity_v3_suite.py"),
                "--job",
                str(jobs / f"{name}.json"),
                "--out",
                str(target),
                "--purpose",
                f"s-det-{name}-{repeat}",
                "--playmode-filter",
                EPISODE_FILTER,
            ]
            print("launch", name, repeat, flush=True)
            code = subprocess.run(command, check=False).returncode
            print("done", name, repeat, "rc", code, flush=True)
    return 0


def parse_exclusion(text: str) -> EpisodeExclusion:
    """``JOB/LAUNCH/EPISODE=REASON`` (DEC-131), for example ``capability-6/fresh-3/control=crest fall``."""
    spec, separator, reason = text.partition("=")
    parts = spec.split("/")
    if not separator or len(parts) != 3:
        raise ValueError(f"--exclude-episode needs JOB/LAUNCH/EPISODE=REASON, got {text!r}")
    return EpisodeExclusion(job=parts[0], launch=parts[1], episode=parts[2], reason=reason)


def analyze(args: argparse.Namespace) -> int:
    out = args.out.resolve()
    exclusions: list[EpisodeExclusion] = list(getattr(args, "exclude_episode", None) or [])
    check_exclusion_limits(exclusions)
    seen_jobs: set[str] = set()
    report: dict[str, object] = {"schema_version": "stage31-sdet/v1", "jobs": {}}
    all_identical = True
    for job_dir in sorted(p for p in out.iterdir() if p.is_dir()):
        launches = sorted(
            p for p in job_dir.iterdir() if p.is_dir() and (p / "summary.json").is_file()
        )
        seen_jobs.add(job_dir.name)
        job_exclusions = [e for e in exclusions if e.job == job_dir.name]
        for exclusion in job_exclusions:
            if exclusion.launch not in {p.name for p in launches}:
                raise ValueError(
                    f"exclusion {exclusion.to_dict()}: {job_dir.name} has no {exclusion.launch}"
                )
        verdicts = {p: episode_verdict(p) for p in launches}
        ok = [p for p, verdict in verdicts.items() if verdict.passed]
        refused = {p.name: v.detail for p, v in verdicts.items() if v.status == "refused"}
        for p, verdict in verdicts.items():
            if verdict.status == "refused":
                print("REFUSED", verdict.message(p), file=sys.stderr, flush=True)
        entry: dict[str, object] = {
            "shell": SHELL_OF.get(job_dir.name, "?"),
            "launches": len(launches),
            "completed": len(ok),
        }
        if refused:
            entry["refused_launches"] = refused
        not_passed = {
            p.name: f"{v.status}: {v.detail}"
            for p, v in verdicts.items()
            if not v.passed and v.status != "refused"
        }
        if not_passed:
            entry["not_completed"] = not_passed
        if len(ok) >= 2:
            hashes = [evidence_hashes(p) for p in ok]
            files = sorted(set().union(*hashes))
            differing = [f for f in files if len({h.get(f) for h in hashes}) > 1]
            scalars = [launch_scalars(p) for p in ok]
            names = sorted(set.intersection(*(set(s) for s in scalars)))
            spreads = {n: max(s[n] for s in scalars) - min(s[n] for s in scalars) for n in names}
            entry["one_draw"] = tau_launches_share_one_draw(ok)[0]
            entry.update(
                identical=not differing,
                differing_files=differing,
                max_spread_by_metric={n: v for n, v in spreads.items() if v > 0},
            )
            if len(ok) == 5:
                skipped = [
                    frozenset(e.episode for e in job_exclusions if e.launch == p.name) for p in ok
                ]
                tau = derive_tau(scalars, floors={n: floor_for(n) for n in names}, excluded=skipped)
                entry["tau"] = tau
                if job_exclusions:
                    entry["excluded_episodes"] = [e.to_dict() for e in job_exclusions]
                entry["tau_sha256"] = hash_json(tau)
            all_identical = all_identical and not differing
            if not entry["one_draw"]:
                entry["warning"] = "launches did not share one perturbation draw (or none recorded)"
        else:
            all_identical = False
        report["jobs"][job_dir.name] = entry  # type: ignore[index]
    unmatched = [e.to_dict() for e in exclusions if e.job not in seen_jobs]
    if unmatched:
        raise ValueError(f"exclusions name a job with no launches: {unmatched}")
    report["all_identical"] = all_identical
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.write:
        args.write.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    runner = sub.add_parser("run")
    runner.add_argument("--jobs", type=Path, required=True)
    runner.add_argument("--out", type=Path, required=True)
    runner.add_argument("--repeats", type=int, default=5)
    runner.add_argument("job_names", nargs="+")
    runner.set_defaults(func=run)
    analyzer = sub.add_parser("analyze")
    analyzer.add_argument("--out", type=Path, required=True)
    analyzer.add_argument("--write", type=Path, default=None)
    analyzer.add_argument(
        "--exclude-episode",
        action="append",
        default=[],
        type=parse_exclusion,
        metavar="JOB/LAUNCH/EPISODE=REASON",
        help=(
            "leave one launch's hazard or control episode out of tau's spread (DEC-131), recorded in the report;"
            " at most one launch per episode, never silently"
        ),
    )
    analyzer.set_defaults(func=analyze)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
