#!/usr/bin/env python3
"""S3-B42 (d): run the admitted held-out pilot schedule in resumable chunks, unattended.

Runs inside the systemd user unit `s3-co-pilot`. Each chunk takes the worker lock, checks the runtime
lock against the worker (RK21), runs `scenelab benchmark --max-runs N` from the detached `pilot-v1`
checkout and releases the lock, so other lanes get the worker between chunks. Rules (S3-B42, 00 s4):

* before Mon 26 Oct 00:00 (Sydney) any hour of the carry-over window; from W0 only nights 19:00-07:00,
  never a night listed in blocked-nights.txt (the G1b soak, E2 capture nights), and never after the
  night of Thu 26 Nov; a chunk is sized so it ends before its night does (1.25 h per run, worst case);
* stops and writes ATTENTION when cumulative pilot spend reaches the US$60 tripwire, when
  infrastructure failures repeat, when the runtime lock no longer matches the worker, when the run path
  refuses (exit 2), or when /data runs short of space;
* reads from the ledger only the spend and the count of ERROR rows, never an outcome.

Stop it gracefully: `touch <control>/STOP` (it exits before the next chunk). Resume: remove STOP and
ATTENTION (after deciding the cause) and start the unit again; the ledger skips finished slots.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Australia/Sydney")
RUN = Path("/home/user/Dev/projects/SceneLab-runs/pilot-v1")
OUT = Path("/data/scenelab-evidence/pilot-v1/raw")
ADMISSION = Path("/data/scenelab-evidence/pilot-v1/admission.json")
CONTROL = Path("/home/user/Dev/projects/SceneLab-runs/pilot-control")
ENV_FILE = "/home/user/Dev/projects/SceneLab-runs/pilot-control/pilot.env"  # DEC-43: the DeepSeek key lives only here until DONE
STATE = Path("/home/user/.local/state/scenelab")
LOCK = STATE / "worker.lock"
USAGE = STATE / "worker-usage.log"

W0_START = datetime(2026, 10, 26, 0, 0, tzinfo=TZ)
FIRST_NIGHT = date(2026, 10, 25)  # Sun 25 Oct 19:00 -> Mon 26 Oct 07:00 closes the window
LAST_NIGHT = date(2026, 11, 26)  # Thu 26 Nov 19:00 -> Fri 27 Nov 07:00 (07 s5, W4 row)
CHUNK_RUNS = 3  # about 1 to 2 h per chunk at the observed run times
HOURS_PER_RUN_WORST = 1.25
SPEND_TRIPWIRE_USD = 60.0
MIN_FREE_GB = 50.0
GAP_BETWEEN_CHUNKS_S = 90  # lets a lane waiting on the worker lock take it

COMMAND = [
    "uv", "run", "--frozen", "--env-file", ENV_FILE, "scenelab", "benchmark",
    "--suite", "benchmarks/heldout_v1.jsonl", "--conditions", "A,B,C,D,E,F", "--replicates", "3",
    "--executor", "unity", "--live", "--search", "--budget-usd", "10.0",
    "--pilot-admission", str(ADMISSION), "--out", str(OUT),
]  # fmt: skip


def now() -> datetime:
    return datetime.now(TZ)


def log(message: str) -> None:
    line = f"{now().isoformat(timespec='seconds')} {message}"
    print(line, flush=True)
    with (CONTROL / "campaign.log").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def attention(reason: str) -> None:
    (CONTROL / "ATTENTION").write_text(f"{now().isoformat(timespec='seconds')} {reason}\n")
    log(f"ATTENTION {reason}; the campaign stops until the operator or the lane decides")


def blocked_nights() -> set[date]:
    path = CONTROL / "blocked-nights.txt"
    nights: set[date] = set()
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            token = raw.split("#", 1)[0].strip().split(" ", 1)[0]
            if token:
                nights.add(date.fromisoformat(token))
    return nights


def allowed_until(moment: datetime) -> datetime | None:
    """The end of the allowed period containing ``moment``, or None when it is not allowed."""
    blocked = blocked_nights()
    if moment < W0_START:
        return datetime.combine(
            FIRST_NIGHT + timedelta(days=1), datetime.min.time(), TZ
        ) + timedelta(hours=7)
    night = (moment - timedelta(hours=7)).date()  # a night is named by the date it starts on
    start = datetime.combine(night, datetime.min.time(), TZ) + timedelta(hours=19)
    end = start + timedelta(hours=12)
    if night < FIRST_NIGHT or night > LAST_NIGHT or night in blocked or not start <= moment < end:
        return None
    return end


def next_start(moment: datetime) -> datetime | None:
    """The start of the next allowed period after ``moment``, or None when the spillover is over."""
    blocked = blocked_nights()
    night = moment.date()
    while night <= LAST_NIGHT:
        start = datetime.combine(night, datetime.min.time(), TZ) + timedelta(hours=19)
        if start > moment and night >= FIRST_NIGHT and night not in blocked:
            return start
        night += timedelta(days=1)
    return None


def ledger_counts() -> tuple[int, float, int]:
    """Slot rows, cumulative spend and ERROR rows; nothing else is read."""
    ledger = OUT / "ledger.jsonl"
    rows, spend, errors = 0, 0.0, 0
    if not ledger.exists():
        return rows, spend, errors
    for line in ledger.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a torn final line; the ledger drops it on resume
        if record.get("type") != "slot":
            continue
        rows += 1
        spend += float(record["result"].get("inference_usd") or 0.0)
        errors += int(record["result"].get("status") == "ERROR")
    return rows, spend, errors


QUEUE_STALL_S = 120  # a QUEUE line still unstarted this long while the lock sits free is stale
QUEUE_ABANDONED_S = (
    6 * 3600
)  # a QUEUE line this old without a START was abandoned (no job waits that long)
LANE = "s3-carryover"
_stale_queues: set[str] = set()


def _usage_events() -> list[tuple[str, str, str, str]]:
    """(line, kind, lane, purpose id) for each QUEUE, START and END line of the usage log."""
    events = []
    if not USAGE.exists():
        return events
    for line in USAGE.read_text(encoding="utf-8", errors="replace").splitlines():
        tokens = line.split()
        if len(tokens) >= 4 and tokens[1] in {"QUEUE", "START", "END"}:
            events.append((line, tokens[1], tokens[2], tokens[3]))
    return events


def _queue_age_s(line: str) -> float:
    """Seconds since a usage-log line was written; 0 when its timestamp cannot be read."""
    try:
        return (datetime.now(TZ) - datetime.fromisoformat(line.split()[0])).total_seconds()
    except (
        ValueError,
        TypeError,
        IndexError,
    ):  # TypeError: a timestamp with no UTC offset is naive
        return 0.0


def _worker_queue() -> tuple[list[str], bool]:
    """Other lanes' QUEUE lines with no later START, and whether another lane holds the lock now."""
    pending: dict[tuple[str, str], str] = {}
    held: dict[tuple[str, str], int] = {}
    for line, kind, lane, purpose in _usage_events():
        key = (lane, purpose)
        if kind == "QUEUE" and lane != LANE:
            if _queue_age_s(line) < QUEUE_ABANDONED_S:
                pending[key] = line
        elif kind == "START":
            pending.pop(key, None)
            held[key] = held.get(key, 0) + 1
        elif kind == "END" and held.get(key):
            held[key] -= 1
    waiting = [line for line in pending.values() if line not in _stale_queues]
    busy = any(count > 0 for (lane, _), count in held.items() if lane != LANE)
    return waiting, busy


def yield_to_queued_lanes() -> None:
    """Let lanes queued on the worker lock go first (flock does not serve waiters in order).

    While another lane's QUEUE line has no START yet, wait: indefinitely while some other lane
    holds the lock (the queued job is next), and at most QUEUE_STALL_S while the lock sits free,
    after which that QUEUE line is treated as stale (its waiter gave up).
    """
    free_since: float | None = None
    announced = False
    while True:
        waiting, busy = _worker_queue()
        if not waiting:
            return
        if not announced:
            log(f"yielding the worker to {len(waiting)} queued job(s) before the next chunk")
            announced = True
        if busy:
            free_since = None
        else:
            free_since = free_since or time.monotonic()
            if time.monotonic() - free_since >= QUEUE_STALL_S:
                _stale_queues.update(waiting)
                log(f"treating {len(waiting)} unstarted QUEUE line(s) as stale: {waiting}")
                return
        time.sleep(5)


def run_chunk() -> tuple[int, int]:
    """One chunk under the worker lock: size it, check the runtime lock, run the benchmark.

    The lock is taken first and the chunk sized afterwards, so time spent waiting for another lane's
    job never pushes a chunk past the end of its night. Returns (exit code, runs asked for); code 91
    means the period had too little time left once the lock was free.
    """
    with LOCK.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            moment = now()
            until = allowed_until(moment)
            hours_left = 0.0 if until is None else (until - moment).total_seconds() / 3600.0
            max_runs = min(CHUNK_RUNS, math.floor(hours_left / HOURS_PER_RUN_WORST))
            if max_runs < 1:
                return 91, 0
            with USAGE.open("a", encoding="utf-8") as usage:
                usage.write(
                    f"{now().isoformat(timespec='seconds')} START s3-carryover pilot-chunk max-runs={max_runs}\n"
                )
            code = 90
            verify = subprocess.run(
                ["uv", "run", "--frozen", "python", "scripts/verify_runtime.py", "--lock",
                 "config/runtime.lock.json"],
                cwd=RUN, capture_output=True, text=True, check=False,
            )  # fmt: skip
            (CONTROL / "verify-runtime.json").write_text(verify.stdout, encoding="utf-8")
            try:
                valid = bool(json.loads(verify.stdout).get("valid"))
            except json.JSONDecodeError:
                valid = False
            if valid:
                with (OUT / "benchmark.log").open("a", encoding="utf-8") as out:
                    code = subprocess.run(
                        [*COMMAND, "--max-runs", str(max_runs)], cwd=RUN, stdout=out,
                        stderr=subprocess.STDOUT, check=False,
                    ).returncode  # fmt: skip
            with USAGE.open("a", encoding="utf-8") as usage:
                usage.write(
                    f"{now().isoformat(timespec='seconds')} END s3-carryover pilot-chunk max-runs={max_runs} rc={code}\n"
                )
            return code, max_runs
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def freeze_check(label: str) -> bool:
    result = subprocess.run(
        ["uv", "run", "--frozen", "python", "scripts/freeze_heldout.py", "--check"],
        cwd=RUN,
        capture_output=True,
        text=True,
        check=False,
    )
    log(f"freeze_heldout --check ({label}): rc={result.returncode} {result.stdout.strip()}")
    return result.returncode == 0


def main() -> int:
    CONTROL.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    if (CONTROL / "ATTENTION").exists():
        log("ATTENTION is set; remove it once its cause is decided")
        return 3
    if not ADMISSION.exists():
        log(f"no admission record at {ADMISSION}")
        return 3
    if not freeze_check("campaign start"):
        attention("freeze_heldout --check failed at the campaign start")
        return 3
    infra_streak = 0
    while True:
        if (CONTROL / "STOP").exists():
            log("STOP file present; exiting before the next chunk")
            return 0
        rows, spend, errors = ledger_counts()
        if spend >= SPEND_TRIPWIRE_USD:
            attention(
                f"cumulative pilot spend US${spend:.2f} reached the US${SPEND_TRIPWIRE_USD:g} tripwire"
            )
            return 3
        free_gb = shutil.disk_usage(OUT).free / 1e9
        if free_gb < MIN_FREE_GB:
            attention(f"/data has {free_gb:.0f} GB free, below {MIN_FREE_GB:g} GB")
            return 3
        moment = now()
        until = allowed_until(moment)
        if until is None:
            start = next_start(moment)
            if start is None:
                log(
                    "the spillover nights are over (last: Thu 26 Nov); remaining runs wait until after G7"
                )
                return 0
            log(f"outside the booked hours; sleeping until {start.isoformat(timespec='minutes')}")
            while now() < start and not (CONTROL / "STOP").exists():
                time.sleep(min(600.0, max(1.0, (start - now()).total_seconds())))
            continue
        log(
            f"chunk start: {rows} rows recorded, spend US${spend:.4f}, {errors} ERROR rows, "
            f"period ends {until.isoformat(timespec='minutes')}, /data free {free_gb:.0f} GB"
        )
        yield_to_queued_lanes()
        code, max_runs = run_chunk()
        if code == 91:
            log("too little time left in this period for a run once the worker was free; waiting")
            end = allowed_until(now())
            time.sleep(60.0 if end is None else max(60.0, (end - now()).total_seconds() + 60.0))
            continue
        after_rows, after_spend, after_errors = ledger_counts()
        new_errors = after_errors - errors
        log(
            f"chunk end: rc={code}, +{after_rows - rows} rows, spend US${after_spend:.4f}, +{new_errors} ERROR rows"
        )
        if code == 0:
            ok = freeze_check("campaign end")
            log(
                "the admitted schedule is complete"
                + ("" if ok else "; the end-of-campaign check FAILED")
            )
            (CONTROL / "DONE").write_text(now().isoformat(timespec="seconds") + "\n")
            if not ok:
                attention("freeze_heldout --check failed at the campaign end")
            return 0
        if code == 90:
            attention(
                "the runtime lock no longer matches the worker (RK21); see verify-runtime.json"
            )
            return 3
        if code == 2:
            attention("the run path refused the chunk (exit 2); see benchmark.log")
            return 3
        infra = code != 1 or new_errors > 0 or after_rows == rows
        infra_streak = infra_streak + 1 if infra else 0
        if new_errors >= 2 or infra_streak >= 2:
            attention(
                f"infrastructure failures repeat (rc={code}, +{new_errors} ERROR rows, streak {infra_streak})"
            )
            return 3
        time.sleep(GAP_BETWEEN_CHUNKS_S)


def set_display_environment() -> None:
    """DISPLAY defaults to the worker's TigerVNC desktop; for ``:2`` XAUTHORITY is that server's cookie file.

    A user unit inherits the GNOME session's XAUTHORITY from the user manager (an Xwayland cookie), which
    the ``:2`` server refuses ("Invalid MIT-MAGIC-COOKIE-1 key"; seen after the 18 Oct 2026 reboot), so for
    ``:2`` it is set to ``~/.Xauthority`` whatever was inherited, as ``scenelab.ops.daemon`` does.
    """
    os.environ.setdefault("DISPLAY", ":2")
    cookie = Path.home() / ".Xauthority"
    if os.environ["DISPLAY"] == ":2" and cookie.is_file():
        os.environ["XAUTHORITY"] = str(cookie)


if __name__ == "__main__":
    set_display_environment()
    sys.exit(main())
