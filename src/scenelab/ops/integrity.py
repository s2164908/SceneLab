"""The daily integrity report and morning summary (S3-B06; plan 07 §5.2 G1b, 06 §7 blinding).

``integrity_report_<date>.json`` covers a window (by default the 24 hours before it is written) and holds
only what the plan lets anyone see during a campaign: pooled completeness, crash and cap-bound rates and
per-condition job times, never an outcome. Ledger rows are read through a whitelist of fields
(``LEDGER_FIELDS``); acceptance, repair and scores are never parsed.

Each G1b soak criterion gets a verdict, ``pass``, ``fail`` or ``unchecked`` with the reason:

* no OS sleep or restart in the window (``journalctl``: boots and sleep entries);
* the X11 session answered and its server was already running when the window opened;
* no orphaned Unity process (checked only while holding the worker lock, so a live job is never counted);
* the runtime lock still verifies (``verify_runtime``, which runs ``Unity -version``, also under the lock);
* at most 5% of GPU samples throttled for thermal or hardware-slowdown reasons (the ``nvidia-smi`` log);
* p90 per-job time drift at most 10% between the first and last third of the window's runs;
* every succeeded job's evidence re-hashes to its manifest (``--verify-evidence``); a campaign-v2 attempt's evidence
  is its run record, which must re-hash to the sha256 its ledger row recorded (path and hash only, never its content);
* the daemon's chunks all ended (none interrupted) and its duty factor.

The morning summary (``morning_summary_<date>.md``) is the same content in a few lines for the on-call
reader.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from scenelab.ops.daemon import Campaign, Daemon, Journal
from scenelab.ops.worker_lock import WorkerBusy, fair_worker_lock

# The only ledger fields the report reads: never "accepted", "repaired", "winner_score" or values.
LEDGER_FIELDS = (
    "condition",
    "error",
    "jobs",
    "run_id",
    "simulated",
    "status",
    "wall_seconds",
    "worker_seconds",
)
CAP_BOUND = "STOPPED_BUDGET"
# A campaign-v2 ledger's attempt fields the report reads (``runs_v2.campaign.ROW_FIELDS`` without the record): never an
# outcome.
V2_FIELDS = (
    "slot",
    "attempt",
    "run_id",
    "status",
    "reason",
    "detail",
    "ended_at",
    "worker_seconds",
    "job_seconds",
)
EDITOR_HANG = (
    "editor_hang"  # runs_v2.unity_exec.EDITOR_HANG: the detail of a hang before the editor loaded
)
# nvidia-smi clocks_event_reasons: HW slowdown 0x8, SW thermal 0x20, HW thermal 0x40, HW power brake 0x80.
THERMAL_MASK = 0x08 | 0x20 | 0x40 | 0x80
THROTTLE_LIMIT = 0.05
DRIFT_LIMIT = 0.10
THERMAL_QUERY = "timestamp,temperature.gpu,clocks.sm,power.draw,clocks_event_reasons.active"

Runner = Callable[[Sequence[str]], tuple[int, str]]


def run_command(argv: Sequence[str], timeout: float = 120.0) -> tuple[int, str]:
    """Run a read-only probe; a missing tool or a timeout is an exit code, not an exception."""
    try:
        done = subprocess.run(  # a fixed argument list, never a shell
            list(argv),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, f"{type(exc).__name__}: {exc}"
    return done.returncode, done.stdout + done.stderr


def verdict(ok: bool | None, reason: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {"verdict": "unchecked" if ok is None else "pass" if ok else "fail"}
    if reason:
        out["reason"] = reason
    return out


def percentile(values: Sequence[float], q: float) -> float | None:
    """Nearest-rank percentile, as the harness's admission rule computes it."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q * len(ordered)))
    return ordered[rank - 1]


# --- host probes --------------------------------------------------------------------------------- #
def host_events(since: datetime, until: datetime, run: Runner = run_command) -> dict[str, Any]:
    """Boots that started inside the window and kernel sleep entries, from the journal."""
    rc, text = run(["journalctl", "--list-boots", "--no-pager", "-o", "json"])
    boots: list[str] = []
    if rc == 0:
        try:
            for boot in json.loads(text):
                first = datetime.fromtimestamp(int(boot["first_entry"]) / 1e6).astimezone()
                if since <= first <= until:
                    boots.append(first.isoformat(timespec="seconds"))
        except (ValueError, KeyError, TypeError):
            rc = 1
    fmt = "%Y-%m-%d %H:%M:%S"
    rc2, sleeps = run(
        [
            "journalctl",
            "--no-pager",
            "-q",
            "-k",
            "--since",
            since.strftime(fmt),
            "--until",
            until.strftime(fmt),
            "-g",
            "PM: suspend entry|PM: hibernation entry|PM: suspend-to-idle",
        ]
    )
    sleep_lines = [line for line in sleeps.splitlines() if line.strip()] if rc2 == 0 else []
    if rc2 == 1 and not sleeps.strip():
        rc2 = 0  # journalctl -g exits 1 when nothing matched
    checked = rc == 0 and rc2 == 0
    return {
        "boots_in_window": boots,
        "sleep_entries": sleep_lines[:20],
        **verdict(
            None if not checked else not boots and not sleep_lines,
            "" if checked else "journalctl could not be read",
        ),
    }


def x11_session(display: str, since: datetime, run: Runner = run_command) -> dict[str, Any]:
    """Whether the display answers and its X server has run since before the window opened."""
    rc, _ = run(["xdpyinfo", "-display", display])
    number = display.lstrip(":").split(".")[0]
    rc2, ps = run(["ps", "-eo", "pid=,lstart=,args="])
    started: str | None = None
    if rc2 == 0:
        for line in ps.splitlines():
            parts = line.split(None, 6)
            if len(parts) == 7 and (
                parts[6].startswith(("/usr/bin/Xtigervnc", "Xtigervnc", "/usr/bin/Xvnc"))
                and f":{number} " in f"{parts[6]} "
            ):
                try:
                    when = datetime.strptime(" ".join(parts[1:6]), "%a %b %d %H:%M:%S %Y")
                    started = when.astimezone().isoformat(timespec="seconds")
                except ValueError:
                    started = None
    answers = rc == 0
    survived = started is not None and datetime.fromisoformat(started) <= since
    return {
        "display": display,
        "answers": answers,
        "server_started": started,
        **verdict(answers and survived, "" if answers else "the display did not answer"),
    }


def x11_auth(
    display: str,
    run: Runner = run_command,
    *,
    home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The user manager's ``XAUTHORITY`` against ``~/.Xauthority``, the cookie file of the ``:2`` server.

    Every user unit inherits the user manager's environment. After the 18 Oct 2026 reboot that held
    the GNOME session's Xwayland cookie, which ``:2`` refuses (``Invalid MIT-MAGIC-COOKIE-1 key``), so a unit
    that reaches ``:2`` must set ``XAUTHORITY`` itself (the repository's do). This line is information, not a
    criterion: it shows when the two differ, and which cookie this report's own probe used.
    """
    rc, text = run(["systemctl", "--user", "show-environment"])
    manager: str | None = None
    if rc == 0:
        for line in text.splitlines():
            if line.startswith("XAUTHORITY="):
                manager = line.partition("=")[2]
    cookie = (home or Path.home()) / ".Xauthority"
    used = (environ if environ is not None else os.environ).get("XAUTHORITY")
    return {
        "display": display,
        "user_manager_xauthority": manager,
        "home_xauthority": str(cookie),
        "home_xauthority_exists": cookie.is_file(),
        "units_inherit_a_different_cookie": manager is not None and Path(manager) != cookie,
        "this_probe_used": used,
        "this_probe_used_home_cookie": used is not None and Path(used) == cookie,
    }


def host_versions(run: Runner = run_command) -> dict[str, Any]:
    """The kernel and the GPU driver as observed now, so a later change (an update) is visible."""
    rc, text = run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"])
    driver = text.strip().splitlines()[0].strip() if rc == 0 and text.strip() else None
    return {"kernel": platform.release(), "gpu_driver": driver}


def unity_processes(editor_path: str, run: Runner = run_command) -> list[str]:
    rc, ps = run(["ps", "-eo", "pid=,args="])
    if rc != 0:
        return []
    return [line.strip()[:200] for line in ps.splitlines() if editor_path in line]


def thermal(log: Path, since: datetime, until: datetime) -> dict[str, Any]:
    """Share of GPU samples with a thermal or hardware-slowdown reason, from the nvidia-smi CSV."""
    if not log.is_file():
        return {"samples": 0, **verdict(None, f"no thermal log at {log}")}
    samples = throttled = 0
    max_temp: float | None = None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5 or parts[0].startswith("timestamp"):
            continue
        try:
            when = datetime.strptime(parts[0], "%Y/%m/%d %H:%M:%S.%f").astimezone()
            temp = float(parts[1].split()[0])
            reasons = int(parts[4], 16)
        except ValueError:
            continue
        if not since <= when <= until:
            continue
        samples += 1
        max_temp = temp if max_temp is None else max(max_temp, temp)
        if reasons & THERMAL_MASK:
            throttled += 1
    share = throttled / samples if samples else None
    return {
        "samples": samples,
        "throttled": throttled,
        "share": share,
        "max_temp_c": max_temp,
        **verdict(
            None if share is None else share <= THROTTLE_LIMIT,
            "" if samples else "no samples in the window",
        ),
    }


def disk(paths: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path in paths:
        try:
            usage = shutil.disk_usage(path)
        except OSError:
            continue
        out[path] = {
            "free_gb": round(usage.free / 1e9, 1),
            "used_pct": round(100 * usage.used / usage.total, 1),
        }
    return out


# --- campaigns (outcome-blind) ------------------------------------------------------------------- #
def ledger_rows(path: Path) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """The header and each slot row reduced to ``LEDGER_FIELDS`` plus ``recorded_at``."""
    header: dict[str, Any] | None = None
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return None, rows
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("type") == "header":
            header = {
                k: record.get(k) for k in ("suite", "conditions", "replicates", "live", "executor")
            }
        elif record.get("type") == "slot":
            result = record.get("result") or {}
            row = {k: result.get(k) for k in LEDGER_FIELDS}
            row["recorded_at"] = record.get("recorded_at")
            rows.append(row)
    return header, rows


def per_job_seconds(row: Mapping[str, Any]) -> float | None:
    worker, jobs = row.get("worker_seconds"), row.get("jobs")
    if isinstance(worker, int | float) and isinstance(jobs, int) and jobs > 0:
        return float(worker) / jobs
    return None


def drift(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """p90 per-job time of the last third of the window's runs against the first third."""
    times = [t for t in (per_job_seconds(r) for r in rows) if t is not None]
    if len(times) < 6:
        return {"runs": len(times), **verdict(None, "fewer than 6 runs with jobs in the window")}
    third = len(times) // 3
    first, last = percentile(times[:third], 0.9), percentile(times[-third:], 0.9)
    assert first is not None and last is not None
    value = (last - first) / first if first else None
    return {
        "runs": len(times),
        "p90_first_s": round(first, 1),
        "p90_last_s": round(last, 1),
        "drift": None if value is None else round(value, 4),
        **verdict(None if value is None else abs(value) <= DRIFT_LIMIT),
    }


def v2_campaign_section(campaign: Campaign, since: datetime, until: datetime) -> dict[str, Any]:
    """A campaign-v2 ledger's attempts ended in the window: completion, infrastructure failures by reason, the editor
    hangs before load (each attempt named; 23 Oct, the manager's book-keeping for the hang rule), attention, job times
    and drift. Outcome-free, through ``V2_FIELDS``."""
    path = campaign.out_dir / "ledger.jsonl"
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("type") == "attempt":
            rows.append({k: record.get(k) for k in V2_FIELDS})
    window = [
        r
        for r in rows
        if r.get("ended_at") and since <= datetime.fromisoformat(r["ended_at"]) <= until
    ]
    failed = [r for r in window if r.get("status") == "infra_failed"]
    hangs = [
        {"slot": r["slot"], "attempt": r["attempt"], "run_id": r["run_id"]}
        for r in failed
        if r.get("reason") == "unity_crash" and str(r.get("detail") or "").startswith(EDITOR_HANG)
    ]
    done = [r for r in window if r.get("status") == "completed"]
    jobs = [float(s) for r in done for s in (r.get("job_seconds") or [])]
    per_run = [
        {"worker_seconds": r.get("worker_seconds"), "jobs": len(r.get("job_seconds") or [])}
        for r in done
    ]
    n = len(window)
    return {
        "campaign_id": campaign.campaign_id,
        "harness": "v2",
        "rows_total": len(rows),
        "rows_in_window": n,
        "completed": len(done),
        "infra_failed_by_reason": dict(
            sorted(Counter(str(r.get("reason")) for r in failed).items())
        ),
        "crash_rate": None if not n else round(len(failed) / n, 4),
        "editor_hangs": len(hangs),
        "editor_hang_attempts": hangs,
        "attention": sum(1 for r in window if r.get("status") == "attention"),
        "job_seconds": {
            "jobs": len(jobs),
            "p50": round(percentile(jobs, 0.5) or 0.0, 1),
            "p90": round(percentile(jobs, 0.9) or 0.0, 1),
        },
        "p90_drift": drift(per_run),
        "run_ids_in_window": [],  # a v2 campaign's evidence is its raw directory, not the stage 2 database
    }


def v2_record_evidence(campaign: Campaign, since: datetime, until: datetime) -> dict[str, Any]:
    """A campaign-v2 ledger's completed attempts in the window: each run record re-hashes to the sha256 its row
    recorded (the record's path and hash only; the record itself, an outcome, is never parsed)."""
    path = campaign.out_dir / "ledger.jsonl"
    checked = 0
    failures: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("type") != "attempt" or row.get("status") != "completed":
            continue
        if not row.get("ended_at") or not since <= datetime.fromisoformat(row["ended_at"]) <= until:
            continue
        record = row.get("record") or {}
        checked += 1
        target = campaign.out_dir / str(record.get("path", ""))
        if not record.get("path") or not target.is_file():
            failures.append({"slot": str(row.get("slot")), "error": "record missing"})
        elif hashlib.sha256(target.read_bytes()).hexdigest() != record.get("sha256"):
            failures.append({"slot": str(row.get("slot")), "error": "sha256 mismatch"})
    return {
        "campaign_id": campaign.campaign_id,
        "records": checked,
        "failures": failures[:50],
        **verdict(
            not failures if checked else None,
            "" if checked else "no completed attempt in the window",
        ),
    }


def campaign_section(campaign: Campaign, since: datetime, until: datetime) -> dict[str, Any]:
    if campaign.harness == "v2":
        return v2_campaign_section(campaign, since, until)
    header, rows = ledger_rows(campaign.out_dir / "ledger.jsonl")
    window = [
        r
        for r in rows
        if r.get("recorded_at") and since <= datetime.fromisoformat(r["recorded_at"]) <= until
    ]
    by_condition: dict[str, list[float]] = {}
    for row in window:
        seconds = per_job_seconds(row)
        if seconds is not None:
            by_condition.setdefault(str(row.get("condition")), []).append(seconds)
    n = len(window)
    crashes = sum(1 for r in window if r.get("error"))
    capped = sum(1 for r in window if r.get("status") == CAP_BOUND)
    return {
        "campaign_id": campaign.campaign_id,
        "suite": None if header is None else header.get("suite"),
        "rows_total": len(rows),
        "rows_in_window": n,
        "crash_rate": None if not n else round(crashes / n, 4),
        "cap_bound_rate": None if not n else round(capped / n, 4),
        "job_seconds_by_condition": {
            cond: {
                "runs": len(values),
                "p50": round(percentile(values, 0.5) or 0.0, 1),
                "p90": round(percentile(values, 0.9) or 0.0, 1),
            }
            for cond, values in sorted(by_condition.items())
        },
        "p90_drift": drift(window),
        "run_ids_in_window": [r["run_id"] for r in window if r.get("run_id")],
    }


def daemon_section(journal: Journal, since: datetime, until: datetime) -> dict[str, Any]:
    """Chunks in the window, interruptions, boot recoveries and the duty factor (busy share)."""
    starts: dict[str, datetime] = {}
    busy = 0.0
    ended = interrupted = recoveries = 0
    lock_wait = 0.0
    for record in journal.read():
        at = datetime.fromisoformat(record["at"])
        event = record.get("event")
        if event == "chunk_start":
            starts[record["chunk_id"]] = at
            if since <= at <= until:
                lock_wait += float(record.get("lock_wait_s") or 0.0)
        elif event in ("chunk_end", "chunk_interrupted") and record.get("chunk_id") in starts:
            begin = max(starts.pop(record["chunk_id"]), since)
            end = min(at, until)
            if end > begin:
                busy += (end - begin).total_seconds()
            if since <= at <= until:
                if event == "chunk_end":
                    ended += 1
                else:
                    interrupted += 1
        elif event == "boot_recovery" and since <= at <= until:
            recoveries += 1
    for begin in starts.values():  # still running at the end of the window
        if begin < until:
            busy += (until - max(begin, since)).total_seconds()
    span = (until - since).total_seconds()
    return {
        "chunks_ended": ended,
        "chunks_interrupted": interrupted,
        "boot_recoveries": recoveries,
        "lock_wait_s": round(lock_wait, 1),
        "duty_factor": round(busy / span, 4) if span > 0 else None,
        **verdict(
            interrupted == 0, "" if interrupted == 0 else f"{interrupted} chunk(s) interrupted"
        ),
    }


# --- evidence (outcome-blind) -------------------------------------------------------------------- #
def verify_job_evidence(database_url: str, run_ids: Sequence[str]) -> dict[str, Any]:
    """Re-hash every artifact each succeeded job's manifest names, from the run's own store."""
    from uuid import UUID

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from scenelab.commands.wiring import run_artifact_store
    from scenelab.storage.database import create_database_engine
    from scenelab.storage.models import JobRow

    engine = create_database_engine(database_url)
    checked = 0
    stuck: list[str] = []
    failures: list[dict[str, str]] = []
    try:
        for run_id in run_ids:
            store = run_artifact_store(engine, UUID(run_id), None)
            with Session(engine) as session:
                jobs = session.scalars(select(JobRow).where(JobRow.run_id == UUID(run_id))).all()
            for job in jobs:
                if job.status in ("RUNNING", "LEASED", "READY"):
                    stuck.append(f"{run_id}:{job.id}:{job.status}")
                    continue
                if job.status != "SUCCEEDED" or not job.manifest_json:
                    continue
                checked += 1
                for ref in _artifact_refs(job.manifest_json):
                    key, digest = ref.get("storage_key"), ref.get("content_sha256")
                    if not key or not digest:
                        continue
                    try:
                        data = store.get(key)
                    except Exception as exc:  # a missing or unreadable key is a failure to record
                        failures.append(
                            {"job": str(job.id), "key": key, "error": type(exc).__name__}
                        )
                        continue
                    if hashlib.sha256(data).hexdigest() != digest:
                        failures.append(
                            {"job": str(job.id), "key": key, "error": "sha256 mismatch"}
                        )
    finally:
        engine.dispose()
    return {
        "runs": len(run_ids),
        "jobs_checked": checked,
        "jobs_not_terminal": stuck,
        "failures": failures[:50],
        **verdict(not failures and not stuck),
    }


def _artifact_refs(manifest: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    def walk(node: Any) -> Iterable[Mapping[str, Any]]:
        if isinstance(node, Mapping):
            if "storage_key" in node and "content_sha256" in node:
                yield node
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    return walk(manifest)


# --- the report ---------------------------------------------------------------------------------- #
@dataclass
class IntegrityOptions:
    since: datetime
    until: datetime
    display: str = ":2"
    lane: str = "s3-ops"
    thermal_log: Path | None = None
    runtime_lock: Path | None = None
    editor_path: str | None = None
    check_worker: bool = True
    lock_timeout_s: float = 300.0
    lock_root: Path | None = None
    database_url: str | None = None
    verify_evidence: bool = False
    disks: tuple[str, ...] = ("/", "/data")
    vnc_log: Path | None = None
    run: Runner = field(default=run_command)


def _worker_checks(options: IntegrityOptions) -> dict[str, Any]:
    """Runtime lock and orphan checks, made while holding the worker lock so no live job counts."""
    if not options.check_worker or options.runtime_lock is None:
        skipped = verdict(None, "worker checks not requested")
        return {"runtime_lock": dict(skipped), "orphans": dict(skipped)}
    try:
        # a fair turn (the lanes queued earlier go first), given up after lock_timeout_s with a CANCEL line, so an
        # abandoned wait never leaves a QUEUE line that stalls every other lane's yield (23 Oct)
        with fair_worker_lock(
            options.lane,
            "integrity-report",
            timeout_s=options.lock_timeout_s,
            root=options.lock_root,
        ) as hold:
            from scenelab.workers.runtime import load_runtime_lock, verify_runtime

            lock = load_runtime_lock(options.runtime_lock)
            editor = options.editor_path or str(lock.editor_path)
            before = unity_processes(editor, options.run)
            report = verify_runtime(lock)
            failed = [c.name for c in report.checks if not c.passed]
            hold.rc = 0 if report.valid else 1
            return {
                "runtime_lock": {
                    "lock": str(options.runtime_lock),
                    "valid": report.valid,
                    "failed_checks": failed,
                    **verdict(report.valid),
                },
                "orphans": {
                    "unity_processes": before,
                    **verdict(not before, "" if not before else "Unity running with the lock free"),
                },
            }
    except WorkerBusy as exc:
        busy = verdict(None, f"worker busy: {exc}")
        return {"runtime_lock": dict(busy), "orphans": dict(busy)}


def build_integrity_report(
    options: IntegrityOptions, daemon: Daemon, campaigns: Sequence[Campaign] | None = None
) -> dict[str, Any]:
    chosen = list(campaigns) if campaigns is not None else daemon.campaigns()[0]
    sections = [campaign_section(c, options.since, options.until) for c in chosen]
    rows = sum(s["rows_in_window"] for s in sections)
    host = host_events(options.since, options.until, options.run)
    x11 = x11_session(options.display, options.since, options.run)
    auth = x11_auth(options.display, options.run)
    if x11["verdict"] == "fail" and not x11["answers"] and not auth["this_probe_used_home_cookie"]:
        # the probe may have been refused for its cookie, not because the display is down
        x11["hint"] = "this probe's XAUTHORITY is not the home cookie file the :2 server writes"
    versions = host_versions(options.run)
    worker = _worker_checks(options)
    gpu = (
        thermal(options.thermal_log, options.since, options.until)
        if options.thermal_log
        else verdict(None, "no thermal log configured")
    )
    runs = [r for s in sections for r in s["run_ids_in_window"]]
    if options.verify_evidence and options.database_url:
        evidence = verify_job_evidence(options.database_url, runs)
    else:
        evidence = {"runs": len(runs), **verdict(None, "evidence check not requested")}
    v2 = [c for c in chosen if c.harness == "v2"]
    if options.verify_evidence and v2:
        records = [v2_record_evidence(c, options.since, options.until) for c in v2]
        evidence["v2_records"] = records
        if not runs:  # a v2-only window: its run records are the evidence (an empty stage 2 check passes vacuously)
            judged = [r for r in records if r["verdict"] != "unchecked"]
            evidence.update(
                verdict(None, "no completed v2 attempt in the window")
                if not judged
                else verdict(all(r["verdict"] == "pass" for r in judged))
            )
        elif any(r["verdict"] == "fail" for r in records):
            evidence.update(verdict(False, "a v2 run record does not re-hash to its ledger row"))
    daemon_part = daemon_section(daemon.journal, options.since, options.until)
    drifts = [s["p90_drift"] for s in sections if s["p90_drift"]["verdict"] != "unchecked"]
    drift_verdict = (
        verdict(None, "no campaign had 6 runs in the window")
        if not drifts
        else verdict(all(d["verdict"] == "pass" for d in drifts))
    )
    criteria = {
        "no_sleep_or_restart": host["verdict"],
        "x11_survived": x11["verdict"],
        "no_orphaned_unity": worker["orphans"]["verdict"],
        "runtime_lock_matches": worker["runtime_lock"]["verdict"],
        "thermal_throttle_le_5pct": gpu["verdict"],
        "p90_drift_le_10pct": drift_verdict["verdict"],
        "evidence_verifies": evidence["verdict"],
        "no_interrupted_chunk": daemon_part["verdict"],
    }
    vnc = options.vnc_log
    return {
        "schema_version": "1.0",
        "report": "integrity",
        "written_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "window": {
            "since": options.since.isoformat(timespec="seconds"),
            "until": options.until.isoformat(timespec="seconds"),
        },
        "blinding": "pooled rates and per-condition job times only; no outcome is read",
        "criteria": criteria,
        "all_pass": all(v == "pass" for v in criteria.values()),
        "host": host,
        "x11": x11,
        "x11_auth": auth,
        "runtime_lock": {**worker["runtime_lock"], **versions},
        "orphans": worker["orphans"],
        "thermal": gpu,
        "disk": disk(options.disks),
        "vnc_log_bytes": vnc.stat().st_size if vnc is not None and vnc.is_file() else None,
        "daemon": daemon_part,
        "campaigns": [{k: v for k, v in s.items() if k != "run_ids_in_window"} for s in sections],
        "rows_in_window": rows,
        "evidence": evidence,
    }


def morning_summary(report: Mapping[str, Any]) -> str:
    lines = [
        f"# Morning summary {report['window']['until'][:10]}",
        "",
        f"Window {report['window']['since']} to {report['window']['until']}: "
        f"{report['rows_in_window']} runs recorded; duty factor "
        f"{report['daemon'].get('duty_factor')}; all criteria pass: {report['all_pass']}.",
        "",
        "| Criterion | Verdict |",
        "|---|---|",
    ]
    lines += [f"| {name} | {value} |" for name, value in report["criteria"].items()]
    lock = report["runtime_lock"]
    lines += [
        "",
        f"Runtime lock: {lock['verdict']}; kernel {lock.get('kernel')}; "
        f"GPU driver {lock.get('gpu_driver')}.",
    ]
    auth = report.get("x11_auth")
    if auth:
        if auth["units_inherit_a_different_cookie"]:
            lines.append(
                f"X11 cookie: the user manager's XAUTHORITY is {auth['user_manager_xauthority']}, "
                f"not {auth['home_xauthority']}; units that reach {auth['display']} must set "
                "XAUTHORITY themselves."
            )
        else:
            lines.append(
                f"X11 cookie: units reach {auth['display']} with {auth['home_xauthority']}."
            )
    for campaign in report["campaigns"]:
        lines.append("")
        if (
            campaign.get("harness") == "v2"
        ):  # a v2 section has no cap-bound rate: its outcome stays in the records
            lines.append(
                f"- {campaign['campaign_id']} (v2): {campaign['rows_in_window']} attempts in the window "
                f"({campaign['rows_total']} in all), {campaign.get('completed')} completed, infrastructure "
                f"failures {campaign.get('infra_failed_by_reason')}, editor hangs "
                f"{campaign.get('editor_hangs')}, attention {campaign.get('attention')}"
            )
            continue
        lines.append(
            f"- {campaign['campaign_id']}: {campaign['rows_in_window']} runs in the window "
            f"({campaign['rows_total']} in all), crash rate {campaign['crash_rate']}, "
            f"cap-bound rate {campaign['cap_bound_rate']}"
        )
    free = ", ".join(f"{k} {v['free_gb']} GB free" for k, v in report["disk"].items())
    lines += ["", f"Disk: {free}. VNC log bytes: {report['vnc_log_bytes']}.", ""]
    return "\n".join(lines)


def write_reports(report: Mapping[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    day = str(report["window"]["until"])[:10]
    json_path = out_dir / f"integrity_report_{day}.json"
    md_path = out_dir / f"morning_summary_{day}.md"
    json_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    md_path.write_text(morning_summary(report), encoding="utf-8", newline="\n")
    return json_path, md_path


def default_window(now: datetime | None = None, hours: float = 24.0) -> tuple[datetime, datetime]:
    until = now or datetime.now().astimezone()
    return until - timedelta(hours=hours), until


def database_url_from_env() -> str | None:
    return os.environ.get("DATABASE_URL")
