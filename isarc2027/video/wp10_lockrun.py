"""Run ONE command on the worker as lane isarc27-video, under the shared worker lock, politely.

WP10 copy (Video lane, 2026-11-12) of Lane C's /mnt/cold/scenelab-isarc27/v4/c0/tools/lockrun.py, read only,
sha256 73fee1f6ee6fbae6381117f0ff25ed88ce5f8cb04b0d5e60cee293a07549532d.  Changes from that copy, and only these:
* the worker-lock lane token is LANE = "isarc27-video" (replay_common.LANE, the token the Video lane has always
  used in worker-usage.log).  It is used for everything that goes through scenelab.ops.worker_lock: the
  worker_lock(...) call, queued_elsewhere, the QUEUE and CANCEL lines, and the child's SCENELAB_WORKER_LOCK_HELD;
* the calendar lane cell is CAL_LANE = "video" (lane-rules 7c; video.preflight.VIDEO_LANE).  It is used for the
  row calendar_add writes and for recognising this lane's own rows in calendar_in_progress (an in-progress `video`
  row does not block, another lane's does).  The source used its one LANE token for both;
* the lane names (and the script name in Usage) in this docstring.
Behaviour is otherwise as in the source: the blockers, the free-twice check, QUEUE/CANCEL, the /tmp and / free-space
checks, the child's environment and the exit codes.  It imports scenelab.ops.worker_lock (old repository), so it
runs under an old-repo worktree venv.

R129 (Lane E, 2026-11-08; v2 after an independent review the same day): a waiter that has waited 30 min in total
writes a QUEUE line.  Before R129 this lockrun never queued, and it polls every 187 s and needs the worker free twice
67 s apart; a lane whose driver leaves only about a minute between its units (v4-2 on 11/08: wp7-locked cell-058
waited from 07:30) took the lock back every time.  Changes from the WP4 copy (sha256 1808c082...):
* after --queue-after-s (default 1800 s) of cumulative waiting, and only while the worker lock is held by someone,
  one QUEUE line is appended to worker-usage.log with scenelab.ops.worker_lock.queue_line / append_usage (it ends
  with pid=<pid>:<start>, so a killed waiter's line is stale at once for queued_elsewhere).  Lanes that honour
  queued_elsewhere (every lockrun copy, the daemon's yield_to_queued) then let this one go first; the START line
  written when the lock is taken answers it;
* the line is kept only while it helps: when the lock is free and only a calendar row, an s31 unit or the disk check
  blocks us, CANCEL is written (other lanes must not stand still for a reservation row of a third lane), and the
  line is written again at once when the lock is next seen held;
* once queued, only QUEUE lines EARLIER than this one block it (as the daemon's fair_worker_lock, only_earlier):
  two queued lockruns would otherwise each wait for the other for ever.  Equal timestamps: the smaller lane name
  goes first.  A line without a UTC offset is read in local time;
* once queued it re-checks every 23 s and skips the second "free twice" look (the other lanes are yielding to us),
  so it takes a free lock well inside the daemon's 120-s stall rule (QUEUE_STALL_S), even with two 15-s reaper
  re-checks;
* WorkerBusy from worker_lock(queued=True) writes CANCEL (worker_lock does); the line is written again at once,
  so the place is kept apart from the new timestamp;
* a QUEUE line is ignored by queued_elsewhere after 6 h (QUEUE_ABANDONED_S), so after 5 h it is renewed (CANCEL,
  then a fresh QUEUE; lanes that queued in between then go first);
* every way out without the lock writes CANCEL for an open line: /tmp low (exit 97), an exception, SIGTERM or
  SIGINT while waiting (after the CANCEL the signal is re-raised with its default action, so the unit ends by the
  signal as before).  Once the lock is held the original handlers are back until the child starts.
  A signal inside worker_lock's own wait can leave a second CANCEL line: harmless, the (lane, purpose) key has no
  open QUEUE left either way.
Nothing else changed: the blockers, the free-twice check while not queued, the calendar row, the child and its
exit code.

WP4 copy (Lane E, R97, 2026-11-06) of investigation-nondet/tools/lockrun.py v2; changes: the lane token, the
default poll 187 s and the free-twice gap 67 s (PM R97: no retry interval that is a multiple of 120 s, which
kept meeting s31-mgr-reap-vbcs, a 1-s unit every 2 minutes).

v2 (nondet #2, 2026-11-05; v1 is tools/lockrun.v1.py). Changes, per the PM's brief: shorter waits (the s31*
check no longer costs 10 minutes when it only caught the 60-ms reaper); other lanes' calendar rows in progress
also block; while waiting the lock is watched through /proc/locks (no flock probe that could make another lane's
LOCK_NB attempt fail); /tmp below 1.5 GiB stops the run (exit 97) instead of waiting.

Usage (rc3 worktree venv):  wp10_lockrun.py --purpose P --task "calendar text" [--expect-min N] [--queue-after-s S] -- CMD

* Waits, re-checking every --poll-s (default 187 s, never less than 60 s; 73 s once queued), while any of these holds:
  - the worker lock is held (a FLOCK on ~/.local/state/scenelab/worker.lock in /proc/locks);
  - another lane has an unanswered QUEUE line (scenelab.ops.worker_lock.queued_elsewhere: that lane goes first;
    once this lockrun is queued, only lines earlier than its own);
  - a row of another lane (lane cell other than `video`) in /mnt/cold/scenelab-isarc27/worker-calendar.md is in progress (start <= now <= end;
    a row without a readable end counts for 6 h from its start);
  - an s31* systemd user unit other than s31-mgr-reap-vbcs is running (the reaper alone: re-checked after 15 s);
  - / has < 30 GiB free.
  The worker must also be seen free twice, 67 s apart, so a lane between two launches of its batch takes the lock
  back first.  After --queue-after-s of waiting this lane writes its QUEUE line (R129, above).
* /tmp below 1.5 GiB free when the worker is otherwise free: exit 97 without taking the lock.
* Then takes scenelab.ops.worker_lock.worker_lock("isarc27-video", P, timeout_s=0) (START/END lines in
  ~/.local/state/scenelab/worker-usage.log, written by that code only); WorkerBusy -> back to waiting.
* Holding it: adds a row to /mnt/cold/scenelab-isarc27/worker-calendar.md under
  flock /mnt/cold/scenelab-isarc27/.worker-calendar.lock (expected end; lane cell `video`), runs CMD with
  SCENELAB_WORKER_LOCK_HELD=isarc27-video:P (so unity_v3_suite.py uses held_worker_lock), sets the row's end
  to the actual end, releases the lock.  Exit code = CMD's.
"""
from __future__ import annotations

import argparse
import fcntl
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

LANE = "isarc27-video"  # the worker-lock lane token (worker-usage.log, QUEUE/CANCEL, SCENELAB_WORKER_LOCK_HELD)
CAL_LANE = "video"  # the calendar row's lane cell (rows written here; own rows recognised)
CAL = Path("/mnt/cold/scenelab-isarc27/worker-calendar.md")
CAL_LOCK = Path("/mnt/cold/scenelab-isarc27/.worker-calendar.lock")
MIN_TMP = int(1.5 * 1024**3)
MIN_ROOT = 30 * 1024**3
REAPER = "s31-mgr-reap-vbcs"
ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?[+-]\d{2}:\d{2}")
EXIT_TMP_LOW = 97
FREE_TWICE_S = 67.0
QUEUE_AFTER_S = 1800.0  # R129: cumulative wait before this lane writes its QUEUE line
QUEUED_POLL_S = 23.0  # R129: re-check interval once queued (well under the daemon's 120-s QUEUE_STALL_S)
QUEUE_RENEW_S = 5 * 3600.0  # R129: renew before queued_elsewhere drops a line (QUEUE_ABANDONED_S = 6 h)
MIN_POLL_S = 60.0


def now() -> datetime:
    return datetime.now().astimezone()


def cal_stamp(t: datetime) -> str:
    return t.isoformat(timespec="minutes")


def log(msg: str) -> None:
    print(f"{now().isoformat(timespec='seconds')} lockrun {msg}", flush=True)


def s31_units() -> list[str]:
    out = subprocess.run(
        ["systemctl", "--user", "list-units", "s31*", "--state=running", "--no-legend", "--plain"],
        capture_output=True, text=True, check=False,
    ).stdout
    return [line.split()[0] for line in out.splitlines() if line.strip()]


def s31_blocking() -> list[str]:
    """Running s31* units other than the reaper; the reaper alone is re-checked once after 15 s."""
    units = s31_units()
    if units and all(u.startswith(REAPER) for u in units):
        time.sleep(15)
        units = s31_units()
        if units and all(u.startswith(REAPER) for u in units):
            return [f"{REAPER} still running after 15 s"]
    return [u for u in units if not u.startswith(REAPER)]


def lock_held_procfs() -> bool:
    """Whether some process holds a FLOCK on the worker lock file, read from /proc/locks (no probe)."""
    from scenelab.ops.worker_lock import LOCK_NAME, state_dir

    path = state_dir() / LOCK_NAME
    try:
        st = path.stat()
    except FileNotFoundError:
        return False
    want = (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)
    for line in Path("/proc/locks").read_text().splitlines():
        if "->" in line or " FLOCK " not in f" {line} ":
            continue
        for field in line.split():
            parts = field.split(":")
            if len(parts) == 3:
                try:
                    dev = (int(parts[0], 16), int(parts[1], 16), int(parts[2]))
                except ValueError:
                    continue
                if dev == want:
                    return True
    return False


def calendar_in_progress() -> list[str]:
    rows = []
    t = now()
    try:
        lines = CAL.read_text(encoding="utf-8").split("\n")
    except OSError:
        return rows
    for line in lines:
        if line.startswith("## 记录"):
            break
        if not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or cells[-1] in (CAL_LANE, "lane", "Lane") or cells[-1].startswith("-"):
            continue
        start = ISO.search(cells[0])
        end = ISO.search(cells[1])
        if not start:
            continue
        s = datetime.fromisoformat(start.group(0))
        e = datetime.fromisoformat(end.group(0)) if end else s + timedelta(hours=6)
        if s <= t <= e:
            rows.append(f"{cells[-1]}: {cells[0]} -> {cells[1]}: {cells[2][:80]}")
    return rows


def queue_key(line: str) -> tuple[datetime, str]:
    """Order of two QUEUE lines: their time, then the lane name (token 2)."""
    tokens = line.split()
    try:
        t = datetime.fromisoformat(tokens[0])
        if t.tzinfo is None:
            t = t.astimezone()
    except (ValueError, IndexError, OverflowError):
        t = datetime.max.replace(tzinfo=now().tzinfo)
    return t, tokens[2] if len(tokens) > 2 else ""


def blockers(own_queue: str | None = None) -> list[str]:
    from scenelab.ops.worker_lock import queued_elsewhere

    reasons = []
    units = s31_blocking()
    if units:
        reasons.append("s31* unit running: " + ",".join(units))
    if lock_held_procfs():
        reasons.append("worker lock held")
    queued = queued_elsewhere(LANE)
    if own_queue is not None:  # R129: once queued, only the lanes queued before this one go first
        mine = queue_key(own_queue)
        queued = [line for line in queued if queue_key(line) < mine]
    if queued:
        reasons.append(f"{len(queued)} other lane(s) queued: {queued[-1][:120]}")
    rows = calendar_in_progress()
    if rows:
        reasons.append("calendar row in progress: " + " || ".join(rows))
    if shutil.disk_usage("/").free < MIN_ROOT:
        reasons.append(f"/ free {shutil.disk_usage('/').free // 2**30} GiB < 30 GiB")
    return reasons


def calendar_edit(edit) -> None:
    CAL_LOCK.touch(exist_ok=True)
    with CAL_LOCK.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            lines = CAL.read_text(encoding="utf-8").split("\n")
            lines = edit(lines)
            fd, tmp = tempfile.mkstemp(prefix=".worker-calendar.", dir=str(CAL.parent))
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
                out.write("\n".join(lines))
            os.chmod(tmp, 0o664)
            os.replace(tmp, CAL)
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def calendar_add(start: datetime, end: datetime, task: str) -> str:
    row = f"| {cal_stamp(start)} | {cal_stamp(end)} | {task} | {CAL_LANE} |"

    def edit(lines):
        header = next(i for i, line in enumerate(lines) if line.startswith("## 记录"))
        last = max(i for i in range(header) if lines[i].startswith("| "))
        lines.insert(last + 1, row)
        return lines

    calendar_edit(edit)
    return row


def calendar_set_end(row: str, end: datetime) -> None:
    cells = row.split(" | ")
    new = " | ".join([cells[0], cal_stamp(end), *cells[2:]])

    def edit(lines):
        return [new if line == row else line for line in lines]

    calendar_edit(edit)


class Queue:
    """This lockrun's own QUEUE line (R129): written once, answered by START, withdrawn by CANCEL."""

    def __init__(self, purpose: str) -> None:
        self.purpose = purpose
        self.line: str | None = None
        self.since = 0.0

    def enter(self, waited_s: float) -> None:
        from scenelab.ops.worker_lock import append_usage, queue_line, state_dir

        self.line = queue_line(LANE, self.purpose)
        self.since = time.monotonic()
        append_usage(state_dir(), self.line)
        log(f"waited {waited_s:.0f} s in total: QUEUE line written: {self.line}")

    def cancel(self, why: str) -> None:
        from scenelab.ops.worker_lock import append_usage, state_dir, usage_line

        if self.line is None:
            return
        append_usage(state_dir(), usage_line("CANCEL", LANE, self.purpose))
        log(f"CANCEL written for the QUEUE line ({why})")
        self.line = None

    def forget(self, why: str) -> None:
        """The line was answered (START) or withdrawn by worker_lock itself (its CANCEL on WorkerBusy)."""
        if self.line is not None:
            log(f"QUEUE line closed ({why})")
        self.line = None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--purpose", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--expect-min", type=float, default=10.0)
    parser.add_argument("--poll-s", type=float, default=187.0)
    parser.add_argument("--queue-after-s", type=float, default=QUEUE_AFTER_S)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not command:
        parser.error("no command")
    poll = max(MIN_POLL_S, args.poll_s)
    from scenelab.ops.worker_lock import WorkerBusy, usage_line, worker_lock

    usage_line("QUEUE", LANE, args.purpose)  # validate the purpose token before waiting
    queue = Queue(args.purpose)
    t0 = time.monotonic()
    original = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    caught: list[int] = []

    def interrupted(signum, frame):
        caught.append(signum)
        raise SystemExit(128 + signum)

    def restore_handlers() -> None:
        for sig, handler in original.items():
            signal.signal(sig, handler)

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    last = None
    try:
        while True:
            reasons = blockers(queue.line)
            if not reasons and queue.line is None:
                log(f"worker looks free; checking again in {int(FREE_TWICE_S)} s")
                time.sleep(FREE_TWICE_S)
                reasons = blockers(queue.line)
            if reasons:
                waited = time.monotonic() - t0
                held = "worker lock held" in reasons
                if queue.line is None and held and waited >= args.queue_after_s:
                    queue.enter(waited)
                elif queue.line is not None and not held and not any("queued" in r for r in reasons):
                    queue.cancel("lock free; only " + "; ".join(reasons)[:120] + " blocks")
                elif queue.line is not None and time.monotonic() - queue.since >= QUEUE_RENEW_S:
                    queue.cancel("renewing before the 6-h limit")
                    queue.enter(waited)
                interval = QUEUED_POLL_S if queue.line is not None else poll
                text = "; ".join(reasons)
                if text != last:
                    log("waiting (re-check every " + str(int(interval)) + " s): " + text)
                    last = text
                if queue.line is None and waited < args.queue_after_s:  # wake at the threshold
                    interval = min(interval, max(1.0, args.queue_after_s - waited))
                time.sleep(interval)
                continue
            free_tmp = shutil.disk_usage("/tmp").free
            if free_tmp < MIN_TMP:
                queue.cancel("/tmp low")
                log(f"/tmp free {free_tmp // 2**20} MiB < 1.5 GiB: stopping without the lock (exit {EXIT_TMP_LOW})")
                return EXIT_TMP_LOW
            was_queued = queue.line is not None
            try:
                with worker_lock(LANE, args.purpose, timeout_s=0, queued=was_queued) as hold:
                    queue.forget("START written")
                    restore_handlers()
                    started = now()
                    row = calendar_add(started, started + timedelta(minutes=args.expect_min), args.task)
                    log(f"lock held after {time.monotonic() - t0:.0f} s; /tmp free {free_tmp // 2**20} MiB; "
                        f"calendar row added; running: {' '.join(command)}")
                    env = dict(os.environ)
                    env["SCENELAB_WORKER_LOCK_HELD"] = f"{LANE}:{args.purpose}"
                    child = subprocess.Popen(command, env=env, start_new_session=True)

                    def stop(signum, frame):
                        try:
                            os.killpg(child.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            pass

                    signal.signal(signal.SIGTERM, stop)
                    signal.signal(signal.SIGINT, stop)
                    rc = child.wait()
                    hold.rc = rc
                    calendar_set_end(row, now())
                    log(f"command rc={rc}; calendar end set; releasing the lock")
                    return rc
            except WorkerBusy:
                queue.forget("worker_lock wrote CANCEL on WorkerBusy")
                if was_queued:
                    queue.enter(time.monotonic() - t0)
                    log(f"lock taken meanwhile; queued again; waiting {int(QUEUED_POLL_S)} s")
                    time.sleep(QUEUED_POLL_S)
                else:
                    log("lock taken meanwhile; waiting " + str(int(poll)) + " s")
                    time.sleep(poll)
    except BaseException as exc:
        queue.cancel(f"leaving without the lock: {type(exc).__name__}")
        if caught:  # end by the signal, as before R129
            signal.signal(caught[0], signal.SIG_DFL)
            os.kill(os.getpid(), caught[0])
        raise


if __name__ == "__main__":
    sys.exit(main())
