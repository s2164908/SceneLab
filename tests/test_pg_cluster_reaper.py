"""The reaper of stale temporary PostgreSQL clusters (tests/pg_cluster_reaper.py).

Every test uses made-up directories and ordinary short-lived processes standing in for postmasters, so
nothing here starts PostgreSQL. The rule the tests hold the module to: a cluster whose process is alive is
never reaped, and a pid is never signalled unless its command line names the cluster.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import make_url

from tests import pg_cluster_reaper as r

LONG_AGO = 3 * 3600  # seconds; the cut-off is 30 minutes
REAL_PROC = Path("/proc")  # the stand-ins' own process table (tests may point ``r.PROC`` elsewhere)

pytestmark = pytest.mark.skipif(
    sys.platform == "win32",
    reason="liveness is judged with os.kill(pid, 0), which kills a process on Windows",
)


def _dead_pid() -> int:
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    return done.pid


def _sleeper(*marker: str) -> subprocess.Popen[bytes]:
    """A process that waits until it is stopped; the marker arguments land in its command line.

    It returns once ``/proc/<pid>/cmdline`` shows them.  ``Popen`` returns when the child's exec has closed
    its error pipe, which the kernel does before it sets up the new image's arguments, so for a moment the
    command line reads empty (most reads made at once, measured 23 Oct) and the reaper would judge the
    stand-in dead and remove its cluster: the load-dependent failure of
    ``test_an_orphan_that_will_not_stop_is_left_with_its_directory``.  A real postmaster is never that young
    when the reaper looks (a cluster younger than 30 minutes is never reaped), so the reaper is unchanged.

    It also waits until the stand-in catches SIGINT (bit 2 of ``SigCgt`` in ``/proc/<pid>/status``), the fast
    shutdown the reaper sends.  A parent that ignores SIGINT (a background run) passes the ignore on through exec,
    so until the stand-in's own ``signal.signal`` line runs a SIGINT is dropped and the stand-in sleeps on: sent at
    once after the command line showed, 50 of 50 were lost (23 Oct).  ``stop_postmaster`` normally spends the
    interpreter's start-up in ``pg_ctl``; under load it does not, the flake of
    ``test_stop_postmaster_stops_a_postmaster_it_names_even_when_pg_ctl_refuses`` in lane A's full run.
    """
    code = "import signal, time; signal.signal(signal.SIGINT, signal.default_int_handler); time.sleep(120)"
    process = subprocess.Popen([sys.executable, "-c", code, *marker])
    if marker and REAL_PROC.is_dir():
        want = b"\0".join(m.encode() for m in marker)
        deadline = time.monotonic() + 10.0
        while want not in _cmdline(process.pid):
            if time.monotonic() > deadline:
                process.kill()
                process.wait()
                raise AssertionError(
                    f"the stand-in {process.pid} did not show its command line in 10 s"
                )
            time.sleep(0.005)
        while not _catches_sigint(process.pid):
            if time.monotonic() > deadline:
                process.kill()
                process.wait()
                raise AssertionError(f"the stand-in {process.pid} did not catch SIGINT in 10 s")
            time.sleep(0.005)
    return process


def _catches_sigint(pid: int) -> bool:
    try:
        status = (REAL_PROC / str(pid) / "status").read_text(encoding="utf-8")
    except OSError:
        return False
    caught = next(
        (line.split()[1] for line in status.splitlines() if line.startswith("SigCgt:")), "0"
    )
    return bool(int(caught, 16) & (1 << (signal.SIGINT - 1)))


def _cmdline(pid: int) -> bytes:
    try:
        return (REAL_PROC / str(pid) / "cmdline").read_bytes()
    except OSError:
        return b""


@pytest.fixture()
def sleepers() -> Iterator[list[subprocess.Popen[bytes]]]:
    started: list[subprocess.Popen[bytes]] = []
    yield started
    for process in started:
        process.kill()
        process.wait()


def _cluster(
    base: Path,
    name: str,
    *,
    age: float = LONG_AGO,
    owner: dict[str, object] | None = None,
    postmaster: int | None = None,
) -> Path:
    root = base / f"{r.PREFIX}{name}"
    (root / "data").mkdir(parents=True)
    (root / ".lock").write_text("", encoding="utf-8")
    if postmaster is not None:
        (root / "data" / "postmaster.pid").write_text(
            f"{postmaster}\n{root}/data\n", encoding="utf-8"
        )
    if owner is not None:
        (root / r.OWNER_FILE).write_text(json.dumps(owner), encoding="utf-8")
    then = time.time() - age
    for path in (root / r.OWNER_FILE, root):
        if path.exists():
            os.utime(path, (then, then))
    return root


def _no_stop(root: Path) -> bool:  # pragma: no cover - must not be reached
    raise AssertionError(f"stop was called for {root}")


def test_a_cluster_younger_than_thirty_minutes_is_left_whatever_its_state(tmp_path: Path) -> None:
    root = _cluster(tmp_path, "young", age=60, owner={"pid": _dead_pid(), "start": "1"})
    done = r.reap(tmp_path, stop=_no_stop)
    assert done == [{"path": str(root), "state": "young", "action": "left"}]
    assert root.is_dir()


def test_an_old_cluster_with_nothing_alive_is_removed(tmp_path: Path) -> None:
    no_pid = _cluster(tmp_path, "nopid")
    dead_pid = _cluster(tmp_path, "deadpid", postmaster=_dead_pid())
    dead_owner = _cluster(tmp_path, "deadowner", owner={"pid": _dead_pid(), "start": None})
    done = r.reap(tmp_path, stop=_no_stop)
    assert {d["state"] for d in done} == {"dead"} and {d["action"] for d in done} == {"removed"}
    assert not any(p.exists() for p in (no_pid, dead_pid, dead_owner))


def test_a_cluster_whose_owner_is_alive_is_never_reaped_however_old(
    tmp_path: Path, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    root = _cluster(
        tmp_path, "mine", owner={"pid": os.getpid(), "start": r.process_start(os.getpid())}
    )
    postmaster = _sleeper("-D", str(root / "data"))
    sleepers.append(postmaster)
    (root / "data" / "postmaster.pid").write_text(f"{postmaster.pid}\n", encoding="utf-8")
    done = r.reap(tmp_path, stop=_no_stop)
    assert done[0]["state"] == "live" and done[0]["action"] == "left"
    assert root.is_dir() and postmaster.poll() is None


def test_an_owner_pid_that_was_recycled_is_not_the_owner(tmp_path: Path) -> None:
    if r.process_start(os.getpid()) is None:
        pytest.skip("start times are read from /proc")
    root = _cluster(
        tmp_path, "recycled", owner={"pid": os.getpid(), "start": "1"}
    )  # same pid, other start
    assert r.owner_alive(root) is False
    assert r.reap(tmp_path, stop=_no_stop)[0]["action"] == "removed"


def test_a_cluster_without_an_owner_record_is_judged_by_its_postmaster_alone(
    tmp_path: Path, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    live = _cluster(tmp_path, "legacy-live")
    postmaster = _sleeper("-D", str(live / "data"))
    sleepers.append(postmaster)
    (live / "data" / "postmaster.pid").write_text(f"{postmaster.pid}\n", encoding="utf-8")
    gone = _cluster(tmp_path, "legacy-gone", postmaster=_dead_pid())
    done = {Path(d["path"]).name: d for d in r.reap(tmp_path, stop=_no_stop)}
    assert done["scenelab-pg-legacy-live"]["action"] == "left" and live.is_dir()
    assert done["scenelab-pg-legacy-gone"]["action"] == "removed" and not gone.exists()
    assert postmaster.poll() is None


def test_a_recycled_postmaster_pid_is_never_signalled(
    tmp_path: Path, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    """A pid file naming a live process whose command line does not name the cluster is a dead cluster."""
    stranger = _sleeper("unrelated")
    sleepers.append(stranger)
    root = _cluster(
        tmp_path, "reused", owner={"pid": _dead_pid(), "start": None}, postmaster=stranger.pid
    )
    assert r.postmaster_alive(root) is False
    done = r.reap(tmp_path, stop=_no_stop)  # a dead cluster needs no stop
    assert done[0]["state"] == "dead" and not root.exists()
    assert stranger.poll() is None  # untouched


def test_an_orphan_is_stopped_then_removed(
    tmp_path: Path, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    root = _cluster(tmp_path, "orphan", owner={"pid": _dead_pid(), "start": None})
    postmaster = _sleeper("-D", str(root / "data"))
    sleepers.append(postmaster)
    (root / "data" / "postmaster.pid").write_text(f"{postmaster.pid}\n", encoding="utf-8")
    assert r.classify(root, now=time.time()) == "orphan"
    stopped: list[Path] = []

    def stop(path: Path) -> bool:
        stopped.append(path)
        postmaster.terminate()
        postmaster.wait()
        return True

    done = r.reap(tmp_path, stop=stop)
    assert stopped == [root] and done[0]["state"] == "orphan" and done[0]["action"] == "removed"
    assert not root.exists()


def test_an_orphan_that_will_not_stop_is_left_with_its_directory(
    tmp_path: Path, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    root = _cluster(tmp_path, "stubborn", owner={"pid": _dead_pid(), "start": None})
    postmaster = _sleeper("-D", str(root / "data"))
    sleepers.append(postmaster)
    (root / "data" / "postmaster.pid").write_text(f"{postmaster.pid}\n", encoding="utf-8")
    done = r.reap(tmp_path, stop=lambda path: False)
    assert done[0]["action"] == "left: would not stop" and root.is_dir()


def test_stop_postmaster_stops_a_postmaster_it_names_even_when_pg_ctl_refuses(
    tmp_path: Path, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    """pg_ctl is run on a made-up data directory and fails; the same fast shutdown (SIGINT) then lands."""
    root = _cluster(tmp_path, "real-stop", owner={"pid": _dead_pid(), "start": None})
    postmaster = _sleeper("-D", str(root / "data"))
    sleepers.append(postmaster)
    (root / "data" / "postmaster.pid").write_text(f"{postmaster.pid}\n", encoding="utf-8")
    assert r.stop_postmaster(root) is True
    postmaster.wait(timeout=10)
    assert postmaster.returncode is not None
    assert r.stop_postmaster(root) is True  # already gone: nothing to do


def test_only_real_directories_with_the_prefix_are_considered(tmp_path: Path) -> None:
    (tmp_path / "other-dir").mkdir()
    (tmp_path / f"{r.PREFIX}file").write_text("x", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tmp_path / f"{r.PREFIX}link").symlink_to(elsewhere, target_is_directory=True)
    os.utime(elsewhere, (time.time() - LONG_AGO,) * 2)
    assert r.reap(tmp_path, stop=_no_stop) == []
    assert (tmp_path / "other-dir").is_dir() and elsewhere.is_dir()
    assert r.reap(tmp_path / "missing", stop=_no_stop) == []


def test_the_base_directory_follows_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(r.BASE_ENV, raising=False)
    assert r.base_dir() == Path(__import__("tempfile").gettempdir())
    monkeypatch.setenv(r.BASE_ENV, str(tmp_path / "disk"))
    assert r.base_dir() == tmp_path / "disk"


def test_a_cluster_is_stopped_and_removed_once_whichever_exit_comes_first(tmp_path: Path) -> None:
    class Server:
        calls = 0

        def cleanup(self) -> None:
            type(self).calls += 1
            raise RuntimeError("the server was already gone")

    root = _cluster(tmp_path, "release")
    cluster = r.OwnedCluster(root)
    cluster.server = Server()
    with pytest.raises(RuntimeError):
        cluster.release()
    assert not root.exists()  # removed even though stopping it raised
    cluster.release()  # the later exit paths (finalizer, atexit) do nothing
    assert Server.calls == 1


def test_the_exit_hook_removes_a_directory_that_pgserver_re_creates_after_the_release(
    tmp_path: Path,
) -> None:
    root = _cluster(tmp_path, "recreated")
    cluster = r.OwnedCluster(root)
    cluster.release()
    assert not root.exists()
    (root / "data").mkdir(
        parents=True
    )  # pgserver's atexit hook opens its lock file in the old place
    (root / ".lock").write_text("", encoding="utf-8")
    cluster.final()
    assert not root.exists()
    cluster.final()  # and a second call is harmless


def test_sigterm_releases_the_cluster_and_then_terminates_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = signal.getsignal(signal.SIGTERM)
    root = _cluster(tmp_path, "sigterm")
    cluster = r.OwnedCluster(root)
    killed: list[tuple[int, int]] = []
    monkeypatch.setattr(r.os, "kill", lambda pid, sig: killed.append((pid, sig)))
    restore = r.install_sigterm_cleanup(cluster)
    try:
        handler = signal.getsignal(signal.SIGTERM)
        assert callable(handler) and handler is not original
        handler(signal.SIGTERM, None)
        assert not root.exists() and killed == [(os.getpid(), signal.SIGTERM)]
        assert (
            signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
        )  # the second SIGTERM is the default
    finally:
        restore()
        signal.signal(signal.SIGTERM, original)


def test_the_run_records_its_owner_in_its_own_cluster(test_database_url: str) -> None:
    if os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("an explicit TEST_DATABASE_URL has no cluster of this run")
    host = make_url(test_database_url).query["host"]
    root = Path(str(host)).parent
    assert root.name.startswith(r.PREFIX)
    record = json.loads((root / r.OWNER_FILE).read_text(encoding="utf-8"))
    assert record["pid"] == os.getpid() and r.owner_alive(root) is True
    assert (
        r.classify(root, now=time.time() + 10 * r.STALE_AFTER_S) == "live"
    )  # old, but its run lives


# --- a platform without a process table (macOS), or an entry that cannot be read --------------------


def test_without_a_process_table_a_pid_is_unverifiable_and_never_signalled_or_reaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    """A live pid that merely sits in the pid file could be an unrelated process of this user."""
    stranger = _sleeper("unrelated")  # stands for the unrelated process that recycled the pid
    sleepers.append(stranger)
    clusters = tmp_path / "clusters"
    clusters.mkdir()
    dead_owner = _cluster(
        clusters, "dead-owner", owner={"pid": _dead_pid(), "start": None}, postmaster=stranger.pid
    )
    no_owner = _cluster(clusters, "no-owner", postmaster=stranger.pid)
    monkeypatch.setattr(r, "PROC", tmp_path / "no-proc")  # there is no process table to read

    assert r.postmaster_state(dead_owner) == "unverifiable"
    assert r.classify(dead_owner, now=time.time()) == "unverifiable"
    done = r.reap(clusters, stop=_no_stop)  # it must not even try to stop them
    assert {d["action"] for d in done} == {"left: unverifiable"}
    assert {d["state"] for d in done} == {"unverifiable"}
    assert dead_owner.is_dir() and no_owner.is_dir()
    assert stranger.poll() is None


def test_stop_postmaster_never_signals_a_pid_it_cannot_tie_to_the_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    stranger = _sleeper("unrelated")
    sleepers.append(stranger)
    root = _cluster(
        tmp_path,
        "unverifiable-stop",
        owner={"pid": _dead_pid(), "start": None},
        postmaster=stranger.pid,
    )
    monkeypatch.setattr(r, "PROC", tmp_path / "no-proc")
    # pg_ctl is the only route: it fails on this made-up directory, and no SIGINT follows.
    assert r.stop_postmaster(root) is False
    assert stranger.poll() is None and root.is_dir()


def test_a_dead_pid_stays_dead_without_a_process_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(r, "PROC", tmp_path / "no-proc")
    root = _cluster(
        tmp_path, "gone", owner={"pid": _dead_pid(), "start": None}, postmaster=_dead_pid()
    )
    assert r.postmaster_state(root) == "dead"
    assert r.reap(tmp_path, stop=_no_stop)[0]["action"] == "removed" and not root.exists()


def test_an_entry_that_cannot_be_read_is_unverifiable_and_a_missing_entry_is_dead(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleepers: list[subprocess.Popen[bytes]]
) -> None:
    stranger = _sleeper("unrelated")
    sleepers.append(stranger)
    table = tmp_path / "proc"
    table.mkdir()
    monkeypatch.setattr(r, "PROC", table)
    root = _cluster(
        tmp_path, "entry", owner={"pid": _dead_pid(), "start": None}, postmaster=stranger.pid
    )
    assert (
        r.postmaster_state(root) == "dead"
    )  # a process table without that pid: the process is gone
    (table / str(stranger.pid)).mkdir()  # the entry exists but has no readable command line
    assert r.postmaster_state(root) == "unverifiable"
    (table / str(stranger.pid) / "cmdline").write_bytes(f"postgres\0-D\0{root}/data\0".encode())
    assert r.postmaster_state(root) == "alive"
    (table / str(stranger.pid) / "cmdline").write_bytes(b"python\0unrelated\0")
    assert r.postmaster_state(root) == "dead"
