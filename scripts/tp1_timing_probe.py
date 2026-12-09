#!/usr/bin/env python3
"""TP1 timing probe (S3-B03): warm pipe jobs with ``-timestamps`` on the Linux worker.

Runs ``--warmup`` discarded jobs and then ``--jobs`` measured jobs of the pipe reference scene through the
same executor a pilot run uses (``UnityExecutor.execute``), one after another under one hold of the
worker lock, each with ``-timestamps`` on every launch and a phase recorder around every step. Writes
``<out>/job-NN/timing.json`` per job (committed evidence) and ``<out>/summary.json``; the raw evidence of
every job (editor logs, frames, the content-addressed store) goes to ``--raw`` (the second disk, never
committed). The memo is written from ``summary.json`` by hand.

    systemd-run --user --unit=s3-ops-tp1-r1 --collect --same-dir --setenv=DISPLAY=:2 \\
        --setenv=XAUTHORITY=$HOME/.Xauthority \\
        -p StandardOutput=append:<log> -p StandardError=append:<log> \\
        .venv/bin/python scripts/tp1_timing_probe.py --out artifacts/tp1-pipe-jobs-r1 \\
        --raw /data/scenelab-evidence/tp1-pipe-r1

No model is called and nothing is spent. ``--dry-run`` checks the arguments and the fixture and exits.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
from scenelab.contracts.scene import validate_scene
from scenelab.ops import tp1
from scenelab.ops.worker_lock import worker_lock
from scenelab.storage.artifacts import LocalArtifactStore
from scenelab.workers.phases import PhaseRecorder, tree_size
from scenelab.workers.unity_executor import UnityExecutionError, UnityExecutor

NAMESPACE = uuid.UUID("7a1c0d0e-3e55-4b3f-9d0b-0f5c1e2a7b11")


def _args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--out", type=Path, required=True, help="committed evidence directory")
    parser.add_argument(
        "--raw", type=Path, required=True, help="raw evidence directory (second disk)"
    )
    parser.add_argument("--jobs", type=int, default=10, help="measured jobs (the plan's ten)")
    parser.add_argument("--warmup", type=int, default=1, help="discarded warm-up jobs before them")
    parser.add_argument(
        "--max-failures", type=int, default=2, help="extra attempts after failed jobs"
    )
    parser.add_argument("--spec", type=Path, default=Path("fixtures/scenes/pipe20.json"))
    parser.add_argument("--seeds", default="11,22,33", help="episode seeds, used in rotation")
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=300.0)
    parser.add_argument("--lane", default="s3-ops")
    parser.add_argument("--purpose", default="tp1-r1", help="single token for the usage log lines")
    parser.add_argument("--lock-timeout-s", type=float, default=None)
    parser.add_argument("--no-timestamps", action="store_true", help="omit -timestamps (a control)")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def _job(name: str, spec: Any, seed: int) -> ExecutionJob:
    return ExecutionJob(
        job_id=uuid.uuid5(NAMESPACE, f"job:{name}"),
        run_id=uuid.uuid5(NAMESPACE, "run:tp1"),
        candidate_id=uuid.uuid5(NAMESPACE, f"candidate:{name}"),
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=seed,
        attempt=1,
        status=JobStatus.RUNNING,
        lease_owner="tp1-probe",
        fencing_token=1,
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def _run_one(
    executor: UnityExecutor,
    *,
    index: int,
    role: str,
    name: str,
    spec: Any,
    seed: int,
    args: argparse.Namespace,
) -> dict[str, Any]:
    episode = make_episode_inputs(spec, EPISODE_V1, seed)
    job = _job(name, spec, seed)
    raw = args.raw / name
    out_dir = raw / "out"
    store_dir = raw / "store"
    store = LocalArtifactStore(store_dir)
    recorder = PhaseRecorder()
    executor.phases = recorder
    gpu_before = tp1.gpu_state()
    load_before = tp1.loadavg()
    started_at = datetime.now(UTC)
    clock = time.perf_counter()
    error: str | None = None
    outcome = None
    try:
        outcome = executor.execute(job, spec, episode, out_dir, store=store, worker_id="tp1-probe")
    except UnityExecutionError as exc:
        error = f"{exc.code}: {exc.message[:240]}"
    except Exception as exc:  # a failed job is a data point, not the end of the probe
        error = f"{type(exc).__name__}: {str(exc)[:240]}"
    wall = time.perf_counter() - clock
    # Everything below runs after the job's wall has been taken: it reads what the job left.
    store_bytes, store_files = tree_size(store_dir)
    out_bytes, out_files = tree_size(out_dir)
    logs = {
        path.name: path.stat().st_size for path in sorted(out_dir.glob("*.log")) if path.is_file()
    }
    stages = [] if outcome is None else outcome.stages
    launch_details: dict[str, Any] = {}
    for launch in recorder.notes.get("launches", []):
        log = out_dir / tp1.STAGE_LOG[launch["stage"]]
        if log.is_file():
            launch_details[launch["stage"]] = tp1.launch_segments(
                log.read_text(encoding="utf-8", errors="replace"),
                tp1.parse_iso(launch["started_at"]),
                float(launch["seconds"]),
            )
    timing: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "tp1_job_timing",
        "name": name,
        "index": index,
        "role": role,
        "spec": args.spec.as_posix(),
        "spec_sha256": spec.sha256(),
        "episode_seed": seed,
        "runtime_lock_sha256": executor.lock.sha256(),
        "template_sha256": executor.lock.template_sha256,
        "editor_version": executor.lock.editor_version,
        "timestamps_flag": executor.timestamps,
        "started_at": started_at.isoformat(timespec="microseconds"),
        "ok": error is None and outcome is not None and outcome.manifest is not None,
        "error": error,
        "wall_seconds": round(wall, 4),
        "phases": tp1.phase_table(recorder),
        "phase_seconds": tp1.seconds_by_name(recorder),
        "explained_coarse": tp1.coarse_explained(recorder, wall),
        "explained_fine": tp1.fine_explained(recorder, wall, list(launch_details.values())),
        "launch_details": launch_details,
        "stages": stages,
        "capture_valid": None if outcome is None else outcome.capture_valid,
        "bytes": {
            "evidence_out": {"bytes": out_bytes, "files": out_files},
            "store_added": {"bytes": store_bytes, "files": store_files},
            "logs": logs,
            **recorder.notes,
        },
        "gpu_before": gpu_before,
        "loadavg_before": load_before,
    }
    return timing


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    spec = validate_scene(json.loads(args.spec.read_text(encoding="utf-8")))
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]
    if args.dry_run:
        print(json.dumps({"spec_sha256": spec.sha256(), "seeds": seeds, "jobs": args.jobs}))
        return 0
    if args.out.exists() and any(args.out.iterdir()):
        print(f"{args.out} is not empty; evidence is never overwritten", file=sys.stderr)
        return 2
    if args.raw.exists() and any(args.raw.iterdir()):
        print(f"{args.raw} is not empty; evidence is never overwritten", file=sys.stderr)
        return 2
    executor = UnityExecutor(args.runtime_lock, timeout_s=args.timeout_s)
    executor.timestamps = not args.no_timestamps
    results: list[dict[str, Any]] = []
    measured_ok = 0
    failures = 0
    attempt = 0
    plan = [("warmup", i) for i in range(1, args.warmup + 1)]
    with worker_lock(args.lane, args.purpose, timeout_s=args.lock_timeout_s) as hold:
        batch_started = datetime.now(UTC)
        for role, number in plan:
            name = f"{role}-{number:02d}"
            timing = _run_one(
                executor,
                index=number,
                role=role,
                name=name,
                spec=spec,
                seed=seeds[(number - 1) % len(seeds)],
                args=args,
            )
            _write_json(args.out / name / "timing.json", timing)
            results.append(timing)
            print(f"{name}: wall {timing['wall_seconds']} s ok={timing['ok']}", flush=True)
        while measured_ok < args.jobs and failures <= args.max_failures:
            attempt += 1
            name = f"job-{attempt:02d}"
            timing = _run_one(
                executor,
                index=attempt,
                role="measured",
                name=name,
                spec=spec,
                seed=seeds[(attempt - 1) % len(seeds)],
                args=args,
            )
            _write_json(args.out / name / "timing.json", timing)
            results.append(timing)
            print(f"{name}: wall {timing['wall_seconds']} s ok={timing['ok']}", flush=True)
            if timing["ok"]:
                measured_ok += 1
            else:
                failures += 1
        hold.rc = 0 if measured_ok == args.jobs else 1
    summary = tp1.batch_summary(results, batch_started=batch_started, lock_waited_s=hold.waited_s)
    _write_json(args.out / "summary.json", summary)
    print(json.dumps(summary["acceptance"], sort_keys=True), flush=True)
    return 0 if measured_ok == args.jobs else 1


if __name__ == "__main__":
    sys.exit(main())
