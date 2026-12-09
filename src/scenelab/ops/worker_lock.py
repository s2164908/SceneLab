"""The worker lock: one Unity launch or GPU job at a time on the one worker.

Every lane takes the same ``flock`` on ``<state>/worker.lock`` and writes a ``START`` and an ``END`` line
to ``<state>/worker-usage.log`` (``<ISO time> START <lane> <purpose>``, ``... END <lane> <purpose> rc=N``),
the format of the lanes' runbook, so the log reads the same whoever wrote it. Here ``START`` is written
once the lock is held, so the time between the two lines is time on the worker. A holder that has to
wait first writes ``... QUEUE <lane> <purpose> (waiting for the worker lock)``: ``flock`` serves waiters in
no order, and the pilot's campaign lets a lane whose ``QUEUE`` line has no ``START`` yet go before its next
chunk (it treats such a line as stale once the lock has sat free for two minutes, so a waiter that
gives up blocks nobody).

``<state>`` is ``SCENELAB_OPS_STATE``, by default ``~/.local/state/scenelab``.

A ``QUEUE`` line this module writes ends with its waiter's process, ``pid=<pid>:<start time>`` (the start time in
clock ticks from ``/proc/<pid>/stat``, so a reused pid is told apart; Linux only, and only after the existing text,
so a reader of tokens 0 to 3 sees no change).  A line whose process is gone is stale at once: a waiter killed outright
(SIGKILL, the OOM killer, a unit stopped hard) writes no ``CANCEL``.  Lines without the token, from the bash job
scripts, keep the other rules.
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

LOCK_NAME = "worker.lock"
USAGE_LOG = "worker-usage.log"
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+-]{0,79}$")


class WorkerBusy(Exception):
    """The lock was not free within the timeout."""


class YieldStopped(Exception):
    """The caller's stop condition came true while it waited for queued lanes (``yield_to_queued``'s ``stop``)."""


def state_dir() -> Path:
    override = os.environ.get("SCENELAB_OPS_STATE")
    return Path(override) if override else Path.home() / ".local" / "state" / "scenelab"


def stamp(now: datetime | None = None) -> str:
    """``date -Is``: local time with its offset, to the second."""
    return (now or datetime.now().astimezone()).isoformat(timespec="seconds")


def usage_line(event: str, lane: str, purpose: str, rc: int | None = None) -> str:
    for token in (lane, purpose):
        if not _TOKEN.match(token):
            raise ValueError(f"lane and purpose must be single tokens, got {token!r}")
    line = f"{stamp()} {event} {lane} {purpose}"
    return line if rc is None else f"{line} rc={rc}"


def process_start(pid: int) -> str | None:
    """A process's start time in clock ticks (field 22 of ``/proc/<pid>/stat``), or None when it is gone or there
    is no ``/proc``.  The command name (field 2) may hold spaces and parentheses, so fields are read after its last
    closing parenthesis."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    fields = stat[stat.rindex(")") + 2 :].split()
    return fields[19] if len(fields) > 19 else None


def process_token(pid: int | None = None) -> str | None:
    """``pid=<pid>:<start time>`` for a waiter's ``QUEUE`` line, or None without ``/proc``."""
    pid = os.getpid() if pid is None else pid
    start = process_start(pid)
    return None if start is None else f"pid={pid}:{start}"


_OWNER = re.compile(r" pid=(\d+):(\d+)$")


def owner_gone(line: str) -> bool:
    """Whether a ``QUEUE`` line names its waiter and that exact process no longer runs (gone, or its pid reused by
    a process that started at another time).  A line without the token is never judged here."""
    match = _OWNER.search(line.rstrip())
    if match is None:
        return False
    return process_start(int(match.group(1))) != match.group(2)


def queue_line(lane: str, purpose: str) -> str:
    """``<time> QUEUE <lane> <purpose> (waiting for the worker lock) pid=<pid>:<start>``: the line other lanes yield
    to, naming its waiter where ``/proc`` exists."""
    line = f"{usage_line('QUEUE', lane, purpose)} (waiting for the worker lock)"
    token = process_token()
    return f"{line} {token}" if token else line


def append_usage(root: Path, line: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    with (root / USAGE_LOG).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


@dataclass
class LockHold:
    lane: str
    purpose: str
    waited_s: float
    rc: int = 0


@contextmanager
def worker_lock(
    lane: str,
    purpose: str,
    *,
    timeout_s: float | None = None,
    poll_s: float = 5.0,
    root: Path | None = None,
    queued: bool = False,
) -> Iterator[LockHold]:
    """Hold the worker lock for the block; ``WorkerBusy`` if it is not free within ``timeout_s``.

    Set ``hold.rc`` inside the block to record the outcome on the ``END`` line; an exception records
    ``rc=1`` unless the block set another.  ``queued``: the caller wrote this lane's ``QUEUE`` line itself
    before yielding (the daemon's fair turn), so none is written again while it waits.  A wait that ends without the
    lock (``WorkerBusy``, an interrupt) writes ``CANCEL`` for the ``QUEUE`` line it or its caller wrote, so the line
    holds no lane that yields to it (23 Oct: the integrity report's two dangling lines stalled every yield for an
    hour).
    """
    usage_line("START", lane, purpose)  # validate before touching anything
    base = root or state_dir()
    base.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        raise OSError("the worker lock needs flock (the worker is a Linux host)")
    else:
        import fcntl

        handle = (base / LOCK_NAME).open("a+")
        started = time.monotonic()
        try:
            try:
                while True:
                    try:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if not queued:
                            # Lanes that yield (yield_to_queued) let a lane with an unstarted QUEUE line go first.
                            append_usage(base, queue_line(lane, purpose))
                            queued = True
                        waited = time.monotonic() - started
                        if timeout_s is not None and waited >= timeout_s:
                            raise WorkerBusy(
                                f"worker lock {base / LOCK_NAME} still held after {waited:.0f} s"
                            ) from None
                        # never past the timeout: a give-up writes its CANCEL when it is due
                        time.sleep(
                            poll_s
                            if timeout_s is None
                            else min(poll_s, max(0.0, timeout_s - waited))
                        )
            except BaseException:
                if queued:  # the wait ended without the lock: its QUEUE line must hold nobody
                    append_usage(base, usage_line("CANCEL", lane, purpose))
                raise
            hold = LockHold(lane, purpose, waited_s=time.monotonic() - started)
            append_usage(base, usage_line("START", lane, purpose))
            try:
                yield hold
            except BaseException:
                if hold.rc == 0:
                    hold.rc = 1
                raise
            finally:
                append_usage(base, usage_line("END", lane, purpose, hold.rc))
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


class WorkerLockNotHeld(RuntimeError):
    """A held-lock run was asked for, but no holder said so or nobody holds the lock."""


@contextmanager
def held_worker_lock(lane: str, purpose: str, *, root: Path | None = None) -> Iterator[LockHold]:
    """For a campaign chunk's child: the daemon (or the harness run by hand) holds the worker lock for the whole slot
    and says so in ``SCENELAB_WORKER_LOCK_HELD`` (``contracts.v2.campaign.LOCK_HELD_ENV``), so each job runs without
    taking it again. It refuses without that token, and when nobody holds the lock: never a silent no-op."""
    from scenelab.contracts.v2.campaign import LOCK_HELD_ENV

    usage_line("START", lane, purpose)  # validate the tokens as worker_lock does
    holder = os.environ.get(LOCK_HELD_ENV)
    if not holder:
        raise WorkerLockNotHeld(
            f"{lane} {purpose}: a held-lock job needs {LOCK_HELD_ENV} from the lock's holder; refusing to run without the worker lock"
        )
    if lock_is_free(root):
        raise WorkerLockNotHeld(f"{LOCK_HELD_ENV}={holder}, but nobody holds the worker lock")
    yield LockHold(lane, purpose, waited_s=0.0)


def lock_is_free(root: Path | None = None) -> bool:
    """Whether nobody holds the lock right now (a snapshot; take the lock to act on it)."""
    base = root or state_dir()
    if sys.platform == "win32":
        return True
    else:
        import fcntl

        path = base / LOCK_NAME
        if not path.exists():
            return True
        with path.open("a+") as handle:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            return True


# --- yielding to queued lanes ---------------------------------------------------------------------------------
QUEUE_STALL_S = 120.0  # an unstarted QUEUE line while the lock sits free this long is stale (its waiter gave up)
QUEUE_ABANDONED_S = 6 * 3600.0  # a QUEUE line this old with no START was abandoned


def _age_s(line: str, now: datetime) -> float:
    try:
        return (now - datetime.fromisoformat(line.split()[0])).total_seconds()
    except (ValueError, TypeError, IndexError):
        return 0.0


def queued_elsewhere(lane: str, root: Path | None = None) -> list[str]:
    """Other lanes' ``QUEUE`` lines that no later ``START`` or ``CANCEL`` of the same lane and purpose answers, less
    those whose waiter is gone (``owner_gone``)."""
    path = (root or state_dir()) / USAGE_LOG
    if not path.is_file():
        return []
    now = datetime.now().astimezone()
    pending: dict[tuple[str, str], str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        tokens = line.split()
        if len(tokens) < 4:
            continue
        key = (tokens[2], tokens[3])
        if tokens[1] == "QUEUE" and tokens[2] != lane and _age_s(line, now) < QUEUE_ABANDONED_S:
            pending[key] = line
        elif tokens[1] in (
            "START",
            "CANCEL",
        ):  # CANCEL <lane> <purpose>: a waiter that gave up says so
            pending.pop(key, None)
    return [line for line in pending.values() if not owner_gone(line)]


def yield_to_queued(
    lane: str,
    *,
    root: Path | None = None,
    stall_s: float = QUEUE_STALL_S,
    poll_s: float = 2.0,
    clock: object = time.monotonic,
    sleep: object = time.sleep,
    only_earlier: bool = False,
    stop: Callable[[], bool] | None = None,
) -> list[str]:
    """Wait while another lane has an unstarted ``QUEUE`` line, before taking the lock again.

    ``flock`` serves waiters in no order and :func:`worker_lock` polls, so a job that takes the lock run after run
    starves a polling lane unless it lets queued lanes go first (the pilot campaign's rule). It waits indefinitely
    while the lock is held (the queued job is next) and at most ``stall_s`` while the lock sits free, after which
    the remaining lines are stale. Returns the lines it yielded to.

    With ``only_earlier`` it yields only to the lines queued when it was called, then returns so the caller can
    queue itself (:func:`worker_lock` writes its ``QUEUE`` line while it waits).  Without it, two lanes that
    alternate on the lock (each queueing while the other runs) keep a third job yielding for ever, because a
    yielding job writes no ``QUEUE`` line of its own and the other lanes never see it.

    ``stop`` is asked while it waits (never when nobody is queued): once it is true the wait ends with
    ``YieldStopped``, so a caller that is asked to stop, or paused, does not take the lock after waiting.
    """
    assert callable(clock) and callable(sleep)
    stale: set[str] = set()
    yielded: list[str] = []
    free_since: float | None = None
    first = set(queued_elsewhere(lane, root)) if only_earlier else None
    while True:
        waiting = [
            line
            for line in queued_elsewhere(lane, root)
            if line not in stale and (first is None or line in first)
        ]
        if not waiting:
            return yielded
        yielded.extend(line for line in waiting if line not in yielded)
        if stop is not None and stop():
            raise YieldStopped(f"stopped while waiting for {len(waiting)} queued lane(s)")
        if lock_is_free(root):
            free_since = clock() if free_since is None else free_since
            if clock() - free_since >= stall_s:
                stale.update(waiting)
                continue
        else:
            free_since = None
        sleep(poll_s)


@contextmanager
def fair_worker_lock(
    lane: str,
    purpose: str,
    *,
    root: Path | None = None,
    poll_s: float = 5.0,
    yield_poll_s: float = 2.0,
    stall_s: float = QUEUE_STALL_S,
    clock: object = time.monotonic,
    sleep: object = time.sleep,
    timeout_s: float | None = None,
) -> Iterator[LockHold]:
    """A fair turn on the worker, the daemon's since PR #118: this lane's ``QUEUE`` line, then every lane queued
    before it goes first (``yield_to_queued(only_earlier=True)``: stale once the lock has sat free ``stall_s``,
    abandoned after six hours), then the lock without a second ``QUEUE`` line.  A job that takes the lock again and
    again (a dev run's executions and replays) takes it this way, or a polling lane queued meanwhile loses every
    release to it.  A wait that ends in an exception writes ``CANCEL`` so its ``QUEUE`` line holds nobody.

    ``timeout_s`` bounds the whole turn, the yield and the lock wait together: past it the turn gives up with
    ``WorkerBusy`` after writing ``CANCEL`` (the integrity report's 300 s)."""
    assert callable(clock)
    base = root or state_dir()
    deadline = None if timeout_s is None else clock() + timeout_s
    append_usage(base, queue_line(lane, purpose))
    try:
        yield_to_queued(
            lane,
            root=root,
            stall_s=stall_s,
            poll_s=yield_poll_s,
            clock=clock,
            sleep=sleep,
            only_earlier=True,
            stop=None if deadline is None else lambda: clock() >= deadline,
        )
    except YieldStopped as exc:
        append_usage(base, usage_line("CANCEL", lane, purpose))
        raise WorkerBusy(
            f"gave up after {timeout_s:.0f} s waiting for the lanes queued before {lane}"
        ) from exc
    except BaseException:
        append_usage(base, usage_line("CANCEL", lane, purpose))
        raise
    remaining = None if deadline is None else max(0.0, deadline - clock())
    # worker_lock writes the CANCEL if this wait ends without the lock
    with worker_lock(
        lane, purpose, root=root, poll_s=poll_s, queued=True, timeout_s=remaining
    ) as hold:
        yield hold
