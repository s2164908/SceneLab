#!/usr/bin/env python3
"""Per-metric tau for the Stage 3.1 lock, from S-DET's five fresh launches (DEC-69, DEC-96).

    python3 scripts/stage31_tau.py merge --report sdet-report.json [--report more.json] --write tau.json
    python3 scripts/stage31_tau.py check --out /data/scenelab-stage31/sdet-r1 --tau tau.json

``merge`` reads the ``stage31_determinism.py analyze`` report(s): every capability job must have its five
completed launches and a tau (tau(metric) = max(2 x spread over the five launches, the unit floor); DEC-131: an
episode that analyze left out of the spread, with its reason, is carried into the file as ``exclusions``). The
lock holds ONE flat map, so a metric name that several capabilities measure takes the largest tau
(conservative: a replay is judged against the loosest spread seen for that name). The output is the file
``scripts/stage31_lock.py --tau`` takes at RC1, with the provenance of every value.

``check`` is the acceptance of DEC-96 on the retained launches: for every job, (1) every pair of the five
fresh launches differs by at most tau on every scalar they share, and (2) the verdict is invariant: the
verifier recomputes the same pass/fail and outcome code on every launch (plan section 10 asks for
verdict invariance on top of tau). With the ``exclusions`` of the tau file (DEC-131) the excluded episode of the
excluded launch is left out of the pair test, and a verdict flip AT that launch is listed as accepted with its reason
(the honest failure rate, DEC-120); a flip anywhere else still fails. Exact replay within one launch is the gate's own
clean-replay check, which compares verdicts as well as scalars.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.verify_v3.determinism import (
    check_exclusion_limits,
    episode_of,
    exclusion_from_mapping,
    is_control_predicate,
)

SCHEMA = "stage31-tau/v1"
LAUNCHES = 5


def parse_excluded_job(text: str) -> tuple[str, str]:
    """``JOB=REASON`` (DEC-136), for example ``capability-3=falls on every launch``."""
    job, separator, reason = text.partition("=")
    if not separator or not job or not reason.strip():
        raise ValueError(f"--exclude-job needs JOB=REASON, got {text!r}")
    return job, reason


def merge_taus(
    reports: Sequence[Mapping[str, Any]], *, excluded_jobs: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """The lock's flat tau map (max over jobs) with provenance and the problems found.

    ``excluded_jobs`` (DEC-136) names jobs left out of the map with the reason: a job whose launches all fall (cap 3, DEC-90)
    has a flailing spread, not a tolerance, and under "largest tau wins" it would make every shared metric vacuous."""
    tau: dict[str, float] = {}
    source: dict[str, str] = {}
    problems: list[str] = []
    exclusions: list[dict[str, str]] = []
    jobs: dict[str, dict[str, Any]] = {}
    excluded_jobs = dict(excluded_jobs or {})
    seen_excluded: set[str] = set()
    for job, reason in excluded_jobs.items():
        if not str(reason).strip():
            problems.append(f"excluded job {job}: no reason recorded")
    for index, report in enumerate(reports):
        for name, entry in sorted((report.get("jobs") or {}).items()):
            label = f"{index}:{name}"
            if name in excluded_jobs:
                seen_excluded.add(name)
                continue
            if entry.get("completed") != LAUNCHES or not isinstance(entry.get("tau"), Mapping):
                problems.append(f"{label}: needs {LAUNCHES} completed launches and a tau")
                continue
            if entry.get("one_draw") is not True:
                problems.append(f"{label}: launches did not share one perturbation draw")
            jobs[label] = {"metrics": len(entry["tau"]), "tau_sha256": entry.get("tau_sha256")}
            exclusions.extend(dict(record) for record in entry.get("excluded_episodes") or [])
            for metric, value in entry["tau"].items():
                value = float(value)
                if not value >= 0 or value != value:
                    problems.append(
                        f"{label}:{metric}: tau {value} is not a finite non-negative number"
                    )
                    continue
                if metric not in tau or value > tau[metric]:
                    tau[metric] = value
                    source[metric] = label
    problems.extend(
        f"excluded job {job} is in no report" for job in sorted(set(excluded_jobs) - seen_excluded)
    )
    document: dict[str, Any] = {
        "schema": SCHEMA,
        "tau": dict(sorted(tau.items())),
        "tau_sha256": hash_json(dict(sorted(tau.items()))),
        "source_job_of_largest": dict(sorted(source.items())),
        "jobs": jobs,
        "problems": problems,
    }
    if (
        exclusions
    ):  # DEC-131: only when something was left out, so a plain run's file keeps its shape
        document["exclusions"] = exclusions
    if excluded_jobs:  # DEC-136: the same, for a whole job
        document["excluded_jobs"] = [
            {"job": job, "reason": reason} for job, reason in sorted(excluded_jobs.items())
        ]
    return document


def pair_failures(
    launches: Sequence[Mapping[str, float]],
    tau: Mapping[str, float],
    *,
    excluded: Sequence[Collection[str]] | None = None,
) -> list[str]:
    """Metric/launch-pair combinations whose difference exceeds tau (or has no tau).

    ``excluded[i]`` names the episodes of launch ``i`` that are not compared (DEC-131): a pair that involves an excluded
    episode of either launch skips that episode's metrics; the other episode of the same launch is still compared."""
    failures: list[str] = []
    for (i, a), (j, b) in itertools.combinations(enumerate(launches), 2):
        for metric in sorted(set(a) & set(b)):
            if excluded is not None and (
                episode_of(metric) in excluded[i] or episode_of(metric) in excluded[j]
            ):
                continue
            if metric not in tau:
                failures.append(f"{metric}:{i}-{j}:no_tau")
            elif abs(a[metric] - b[metric]) > tau[metric]:
                failures.append(
                    f"{metric}:{i}-{j}:{abs(a[metric] - b[metric]):.3g}>{tau[metric]:.3g}"
                )
    return failures


def verdict_flips(verdicts: Sequence[tuple[bool, str | None]], reference: int = 0) -> list[str]:
    """Launches whose (passed, outcome) differs from the reference launch (launch 0 unless told otherwise)."""
    base = verdicts[reference]
    return [f"launch {i}: {v} != {base}" for i, v in enumerate(verdicts) if v != base]


def split_accepted_flips(
    flips: Sequence[str], *, accepted_launches: Mapping[int, str]
) -> tuple[list[dict[str, str]], list[str]]:
    """(accepted, failed): a flip at a launch with a recorded exclusion is accepted with its reason (DEC-131)."""
    accepted: list[dict[str, str]] = []
    failed: list[str] = []
    for flip in flips:
        index = int(flip.split(":", 1)[0].removeprefix("launch "))
        if index in accepted_launches:
            accepted.append({"flip": flip, "reason": accepted_launches[index]})
        else:
            failed.append(flip)
    return accepted, failed


def _key(record: Mapping[str, str]) -> tuple[str, str, str, str]:
    return (
        str(record.get("job")),
        str(record.get("launch")),
        str(record.get("episode")),
        str(record.get("reason")),
    )


def exclusion_mismatch(
    exclusions: Sequence[Mapping[str, str]], report_exclusions: Sequence[Mapping[str, str]] | None
) -> list[str]:
    """The tau file's exclusions must be exactly those of the S-DET report it was merged from (DEC-131).

    A hand-edited tau file cannot add, drop or reword an exclusion: ``check`` is given the report (``--report``) and
    compares.  A tau file that carries exclusions without a report to confirm them is refused."""
    if report_exclusions is None:
        return (
            ["the tau file carries exclusions: pass the S-DET report (--report) that recorded them"]
            if exclusions
            else []
        )
    in_file = sorted(_key(e) for e in exclusions)
    in_report = sorted(_key(e) for e in report_exclusions)
    if in_file == in_report:
        return []
    return [f"the tau file's exclusions {in_file} differ from the S-DET report's {in_report}"]


def _verify_launch(
    directory: Path, tasks: Mapping[str, Any]
) -> tuple[bool, str | None, dict[str, Any]]:
    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.core import Candidate
    from scenelab.verify_v3.api import verify_episode

    job = loads_strict((directory / "job.json").read_bytes())
    result = verify_episode(
        task=tasks[job["task_id"]],
        candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        evidence_dir=directory,
        summary=loads_strict((directory / "summary.json").read_bytes()),
        goal=job["goal"],
    )
    detail = {
        "failed": list(result.failed),
        "safety_violation": result.safety_violation,
        # the control episode's own safety event (verify_v3/api.py merges it as control_safety_event_violation)
        "control_safety": result.metrics.get("control_safety_event_violation") == 1.0,
    }
    return bool(result.passed), result.outcome_code, detail


def excluded_episode_only(detail: Mapping[str, Any], excluded: Collection[str]) -> bool:
    """True when every reason this launch's verdict differs lies in an excluded CONTROL episode (DEC-131).

    Only the control episode is attributable: its predicates are named (``is_control_predicate``) and its safety event
    is the ``control_safety_event_violation`` metric.  A hazard-episode failure, a compile or evidence failure, or any
    other predicate keeps the flip a failure; an exclusion of the hazard episode never accepts a flip."""
    if "control" not in excluded:
        return False
    if not all(is_control_predicate(name) for name in detail.get("failed", [])):
        return False
    return detail.get("safety_violation") is None or bool(detail.get("control_safety"))


def _tasks() -> dict[str, Any]:
    from scenelab.paths import repo_root
    from scenelab.stage31.task_sets import load_task_set

    tasks: dict[str, Any] = {}
    for path in sorted((repo_root() / "benchmarks" / "stage31").glob("*.json")):
        try:
            for spec in load_task_set(path, validate_truth=True).tasks:
                tasks[spec.task_id] = spec.to_task()
        except Exception:  # sealed or unrelated JSON in the folder
            continue
    return tasks


def check(
    out: Path,
    tau: Mapping[str, float],
    exclusions: Sequence[Mapping[str, str]] = (),
    report_exclusions: Sequence[Mapping[str, str]] | None = None,
    excluded_jobs: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    from scenelab.verify_v3.determinism import launch_scalars

    excluded_jobs = dict(excluded_jobs or {})

    problems: list[str] = []
    problems.extend(exclusion_mismatch(exclusions, report_exclusions))
    parsed = []
    for record in exclusions:  # the tau file is data: validate it like analyze does (DEC-131)
        try:
            parsed.append(exclusion_from_mapping(record))
        except ValueError as error:
            problems.append(f"exclusion refused: {error}")
    try:
        check_exclusion_limits(parsed)
    except ValueError as error:
        problems.append(f"exclusion refused: {error}")
    job_dirs = sorted(p for p in out.iterdir() if p.is_dir())
    present = {p.name for p in job_dirs}
    problems.extend(
        f"exclusion names a job with no launches: {e.job}" for e in parsed if e.job not in present
    )
    tasks = _tasks()
    jobs: dict[str, Any] = {}
    for job_dir in job_dirs:
        launches = sorted(p for p in job_dir.iterdir() if (p / "summary.json").is_file())
        entry: dict[str, Any] = {"launches": len(launches)}
        job_exclusions = [e for e in parsed if e.job == job_dir.name]
        names = [p.name for p in launches]
        missing = [e.launch for e in job_exclusions if e.launch not in names]
        if job_exclusions:
            entry["exclusions"] = [e.to_dict() for e in job_exclusions]
        if len(launches) != LAUNCHES:
            entry["problem"] = f"{len(launches)} launches, {LAUNCHES} needed"
        elif missing or problems:
            entry["problem"] = (
                f"exclusions name launches that are not there: {missing}"
                if missing
                else "the exclusions of the tau file were refused"
            )
        else:
            skipped = [
                frozenset(e.episode for e in job_exclusions if e.launch == name) for name in names
            ]
            scalars = [launch_scalars(p) for p in launches]
            if (
                job_dir.name in excluded_jobs
            ):  # DEC-136: its spread is not a tolerance; its verdicts are still compared
                entry["tau_failures"] = []
                entry["tau_excluded"] = excluded_jobs[job_dir.name]
            else:
                entry["tau_failures"] = pair_failures(scalars, tau, excluded=skipped)
            try:
                results = [_verify_launch(p, tasks) for p in launches]
                verdicts = [(passed, outcome) for passed, outcome, _ in results]
                reference = next(i for i, names_ in enumerate(skipped) if not names_)
                reasons = {
                    index: "; ".join(e.reason for e in job_exclusions if e.launch == name)
                    for index, name in enumerate(names)
                    if skipped[index]
                    and results[index][1]
                    == results[reference][1]  # outcome equality is never relaxed
                    and excluded_episode_only(results[index][2], skipped[index])
                }
                flips = verdict_flips(verdicts, reference=reference)
                accepted, failed = split_accepted_flips(flips, accepted_launches=reasons)
                if accepted:
                    entry["accepted_verdict_flips"] = accepted
                entry["verdict_flips"] = failed
            except Exception as error:  # a launch the verifier cannot read is a failure, not a skip
                entry["verdict_flips"] = [f"unreadable: {type(error).__name__}: {error}"]
        entry["passed"] = (
            "problem" not in entry and not entry["tau_failures"] and not entry["verdict_flips"]
        )
        jobs[job_dir.name] = entry
    result: dict[str, Any] = {
        "schema": "stage31-tau-check/v1",
        "passed": bool(jobs) and not problems and all(job["passed"] for job in jobs.values()),
        "jobs": jobs,
    }
    if problems:
        result["problems"] = problems
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    merge = sub.add_parser("merge")
    merge.add_argument("--report", type=Path, action="append", required=True)
    merge.add_argument(
        "--exclude-job",
        action="append",
        default=[],
        type=parse_excluded_job,
        metavar="JOB=REASON",
        help="leave a whole job out of the merged tau (DEC-136), recorded in the document",
    )
    merge.add_argument("--write", type=Path, default=None)
    verify = sub.add_parser("check")
    verify.add_argument("--out", type=Path, required=True)
    verify.add_argument("--tau", type=Path, required=True)
    verify.add_argument(
        "--report",
        type=Path,
        default=None,
        help="the stage31_determinism.py analyze report the tau file was merged from; its excluded_episodes must equal"
        " the tau file's exclusions",
    )
    verify.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "merge":
        result = merge_taus(
            [json.loads(path.read_text()) for path in args.report],
            excluded_jobs=dict(args.exclude_job),
        )
        ok = not result["problems"]
    else:
        tau_document = json.loads(args.tau.read_text())
        report_exclusions = None
        if args.report is not None:
            report = json.loads(args.report.read_text())
            report_exclusions = [
                record
                for name, job in sorted((report.get("jobs") or {}).items())
                for record in job.get("excluded_episodes") or []
            ]
        result = check(
            args.out,
            tau_document.get("tau", tau_document),
            tau_document.get("exclusions") or [],
            report_exclusions=report_exclusions,
            excluded_jobs={
                str(record["job"]): str(record["reason"])
                for record in tau_document.get("excluded_jobs") or []
            },
        )
        ok = result["passed"]
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.write is not None:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(text, encoding="utf-8")
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
