"""Temporary PostgreSQL clusters of the test suite: who owns them, and clearing the ones nobody does.

``tests/fixtures_infra.py`` starts one throw-away cluster per pytest run under ``/tmp/scenelab-pg-*``.
A run killed by SIGKILL (or a session that hits its usage limit) never reaches its finalizer: the
postmaster it started keeps running, with its data directory, until someone stops it. On the worker
``/tmp`` is a 7.5 GB tmpfs shared by every session, so a few dozen of those clusters were enough to
make two concurrent suites fail with "Disk quota exceeded" (16 Oct 2026).

Every cluster directory now carries ``owner.json``: the pid of the pytest process that made it and that
process's start time. ``reap`` clears a directory only when it is old enough (30 minutes) and nothing
that owns it is alive:

* the **owner is alive**: the run is still using it, whatever its age (a full suite takes about
  20 minutes and a slow one longer): never touched;
* the owner is **dead and a postmaster still runs** from the directory (an *orphan*, the leak itself):
  the postmaster is stopped with ``pg_ctl stop -m fast`` and the directory removed;
* **no process** of the directory is alive (a killed run before its postmaster started, a reboot): the
  directory is removed;
* a directory with **no owner file** (made before this existed) is judged by its postmaster alone: a live
  one is left, a dead or missing one is removed;
* a postmaster pid that **cannot be tied to the directory** (no process table to read its command line from,
  as on macOS) is neither signalled nor is its directory removed: it is left, reported as unverifiable.

A pid is only trusted when it is the process the file says: the owner's start time must match, and the
postmaster's command line must name this directory, so a recycled pid is never mistaken for either and
no unrelated process is ever signalled.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Any, Literal

PREFIX = "scenelab-pg-"
OWNER_FILE = "owner.json"
BASE_ENV = "SCENELAB_TEST_PG_BASE"
STALE_AFTER_S = 30 * 60
PROC = Path("/proc")  # the process table the checks read; tests point it elsewhere

State = Literal["young", "live", "orphan", "dead", "unverifiable"]
PostmasterState = Literal["alive", "dead", "unverifiable"]
Stopper = Callable[[Path], bool]


def base_dir() -> Path:
    """Where the clusters live: ``SCENELAB_TEST_PG_BASE`` if set (a disk path, not tmpfs), else the temp dir."""
    override = os.environ.get(BASE_ENV)
    return Path(override).expanduser() if override else Path(tempfile.gettempdir())


def process_start(pid: int) -> str | None:
    """The start time of a process in clock ticks since boot (Linux ``/proc``), or ``None`` elsewhere."""
    try:
        text = (PROC / str(pid) / "stat").read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        # After the command name (in parentheses, which may itself hold spaces) field 22 is the start time.
        return text.rsplit(")", 1)[1].split()[19]
    except IndexError:
        return None


def _zombie(pid: int) -> bool:
    try:
        text = (PROC / str(pid) / "stat").read_text(encoding="utf-8")
        return text.rsplit(")", 1)[1].split()[0] == "Z"
    except (OSError, IndexError):
        return False


def pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        return True  # os.kill(pid, 0) terminates a process on Windows; never judge a cluster dead there
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return not _zombie(pid)


def write_owner(root: Path) -> None:
    """Record that this process owns ``root``; the reaper never clears a directory whose owner lives."""
    owner = {
        "pid": os.getpid(),
        "start": process_start(os.getpid()),
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    (root / OWNER_FILE).write_text(json.dumps(owner, sort_keys=True) + "\n", encoding="utf-8")


def owner_alive(root: Path) -> bool | None:
    """Whether the process that made ``root`` is alive; ``None`` if the directory has no owner record."""
    try:
        record = json.loads((root / OWNER_FILE).read_text(encoding="utf-8"))
        pid = int(record["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not pid_alive(pid):
        return False
    recorded = record.get("start")
    return recorded is None or process_start(pid) in (None, recorded)


def postmaster_pid(root: Path) -> int | None:
    try:
        return int((root / "data" / "postmaster.pid").read_text(encoding="utf-8").splitlines()[0])
    except (OSError, ValueError, IndexError):
        return None


def postmaster_state(root: Path) -> PostmasterState:
    """Whether a postmaster runs from ``root/data``: ``alive``, ``dead``, or ``unverifiable``.

    A pid from the pid file is trusted only when its command line names this directory. Where that cannot
    be read (no process table at all, as on macOS or Windows, or an entry that exists but is unreadable)
    the pid cannot be tied to the cluster, so it is ``unverifiable``: it is neither signalled nor is its
    directory removed. A pid that is gone, or whose process names another directory, is ``dead``.
    """
    pid = postmaster_pid(root)
    if pid is None or not pid_alive(pid):
        return "dead"
    try:
        command = (
            (PROC / str(pid) / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        )
    except OSError:
        gone = PROC.is_dir() and not (PROC / str(pid)).exists()
        return "dead" if gone else "unverifiable"
    return "alive" if str(root / "data") in command else "dead"


def postmaster_alive(root: Path) -> bool:
    """Whether a postmaster verifiably runs from ``root/data``."""
    return postmaster_state(root) == "alive"


def age_s(root: Path, now: float) -> float:
    newest = root.stat().st_mtime
    with contextlib.suppress(OSError):
        newest = max(newest, (root / OWNER_FILE).stat().st_mtime)
    return now - newest


def classify(root: Path, *, now: float, stale_after_s: float = STALE_AFTER_S) -> State:
    if age_s(root, now) < stale_after_s:
        return "young"
    owner = owner_alive(root)
    if owner:
        return "live"
    postmaster = postmaster_state(root)
    if postmaster == "unverifiable":
        return "unverifiable"  # never signal, never remove, what cannot be tied to this directory
    if owner is None:
        return (
            "live" if postmaster == "alive" else "dead"
        )  # no record: judged by its postmaster alone
    return "orphan" if postmaster == "alive" else "dead"


def stop_postmaster(root: Path) -> bool:
    """Stop the postmaster of ``root``: ``pg_ctl stop -m fast``, then the same SIGINT if it is verified alive.

    A pid that cannot be tied to the directory (``unverifiable``) gets pg_ctl only, never a signal.
    True once the postmaster is verifiably gone.
    """
    pid = postmaster_pid(root)
    if pid is None or postmaster_state(root) == "dead":
        return True
    try:
        from pgserver._commands import POSTGRES_BIN_PATH

        pg_ctl = POSTGRES_BIN_PATH / "pg_ctl"
    except ImportError:
        pg_ctl = Path("/nonexistent/pg_ctl")
    if pg_ctl.is_file():
        subprocess.run(  # a fixed argument list, never a shell
            [str(pg_ctl), "-D", str(root / "data"), "-m", "fast", "-w", "-t", "30", "stop"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
    if postmaster_state(root) == "alive":  # pg_ctl missing, or it refused (another server version)
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGINT)  # what a fast shutdown is
        deadline = time.monotonic() + 30
        while postmaster_state(root) == "alive" and time.monotonic() < deadline:
            time.sleep(0.2)
    return postmaster_state(root) == "dead"


def reap(
    base: Path,
    *,
    now: float | None = None,
    stale_after_s: float = STALE_AFTER_S,
    stop: Stopper = stop_postmaster,
) -> list[dict[str, str]]:
    """Clear stale clusters under ``base``; return what was done, one entry per directory looked at.

    Only real directories named ``scenelab-pg-*`` that belong to this user are considered.
    """
    moment = time.time() if now is None else now
    done: list[dict[str, str]] = []
    try:
        candidates = sorted(base.glob(f"{PREFIX}*"))
    except OSError:
        return done
    for root in candidates:
        try:
            if root.is_symlink() or not root.is_dir():
                continue
            if sys.platform != "win32" and root.stat().st_uid != os.getuid():
                continue
            state = classify(root, now=moment, stale_after_s=stale_after_s)
            if state in ("young", "live"):
                done.append({"path": str(root), "state": state, "action": "left"})
                continue
            if state == "unverifiable":
                done.append({"path": str(root), "state": state, "action": "left: unverifiable"})
                continue
            if state == "orphan" and not stop(root):
                done.append({"path": str(root), "state": state, "action": "left: would not stop"})
                continue
            shutil.rmtree(root, ignore_errors=True)
            done.append({"path": str(root), "state": state, "action": "removed"})
        except OSError as exc:  # a directory that vanishes under us, or one we cannot read
            done.append({"path": str(root), "state": "error", "action": f"left: {exc}"})
    return done


class OwnedCluster:
    """The cluster of one pytest run: stopped and removed exactly once, by whichever exit path runs first."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.server: Any = None
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        try:
            if self.server is not None:
                self.server.cleanup()
        finally:
            shutil.rmtree(self.root, ignore_errors=True)

    def final(self) -> None:
        """The last thing at interpreter exit: release if nothing did, then sweep once more.

        pgserver's own ``atexit`` hook runs after the finalizer and opens the lock file again, which
        re-creates the directory this cluster just removed; registered before pgserver's, this runs after it.
        """
        self.release()
        shutil.rmtree(self.root, ignore_errors=True)


def install_sigterm_cleanup(cluster: OwnedCluster) -> Callable[[], None]:
    """On SIGTERM release the cluster, then die of SIGTERM as before; return a function that undoes it.

    Python's default SIGTERM ends the process without running pytest's finalizers or ``atexit``, which is
    how a ``timeout`` or a stopped unit used to leave a postmaster behind. Only the main thread can
    install a handler; anywhere else this does nothing.
    """

    def handler(signum: int, frame: FrameType | None) -> None:
        del frame
        try:
            cluster.release()
        finally:
            signal.signal(signum, signal.SIG_DFL)
            os.kill(os.getpid(), signum)

    try:
        previous = signal.signal(signal.SIGTERM, handler)
    except ValueError:  # not the main thread
        return lambda: None

    def restore() -> None:
        with contextlib.suppress(ValueError, TypeError):
            signal.signal(signal.SIGTERM, previous)

    return restore
