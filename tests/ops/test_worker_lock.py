"""The worker lock: one holder at a time, and a START and an END line in the runbook's format."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

from scenelab.ops.worker_lock import (
    USAGE_LOG,
    WorkerBusy,
    fair_worker_lock,
    lock_is_free,
    queued_elsewhere,
    worker_lock,
    yield_to_queued,
)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the worker lock is flock (Linux)")

LINE = re.compile(
    r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d (START|END) (\S+) (\S+)( rc=-?\d+)?$"
)


def _lines(root: Path) -> list[str]:
    return (root / USAGE_LOG).read_text(encoding="utf-8").splitlines()


def test_a_hold_writes_start_and_end_with_the_outcome(tmp_path: Path) -> None:
    with worker_lock("s3-ops", "unit-test", root=tmp_path) as hold:
        assert not lock_is_free(tmp_path)
        hold.rc = 3
    assert lock_is_free(tmp_path)
    lines = _lines(tmp_path)
    assert [LINE.match(line).group(1) for line in lines] == ["START", "END"]  # type: ignore[union-attr]
    assert lines[0].endswith(" START s3-ops unit-test")
    assert lines[1].endswith(" END s3-ops unit-test rc=3")


def test_a_second_holder_waits_and_then_gives_up(tmp_path: Path) -> None:
    with (
        worker_lock("s3-carryover", "pilot-chunk", root=tmp_path),
        pytest.raises(WorkerBusy),
        worker_lock("s3-ops", "probe", root=tmp_path, timeout_s=0.2, poll_s=0.05),
    ):
        pass  # pragma: no cover - never reached
    # The refused holder queued once, never started, and closed its line when it gave up: nobody yields to it.
    assert [line.split()[1:3] for line in _lines(tmp_path)] == [
        ["START", "s3-carryover"],
        ["QUEUE", "s3-ops"],
        ["CANCEL", "s3-ops"],
        ["END", "s3-carryover"],
    ]
    assert " QUEUE s3-ops probe (waiting for the worker lock) pid=" in _lines(tmp_path)[1]
    assert queued_elsewhere("s3-other", tmp_path) == []


def test_a_waiting_holder_queues_then_starts_under_the_same_lane_and_purpose(
    tmp_path: Path,
) -> None:
    import threading

    first = worker_lock("s3-carryover", "pilot-chunk", root=tmp_path)
    first.__enter__()
    released = threading.Timer(0.3, lambda: first.__exit__(None, None, None))
    released.start()
    with worker_lock("s3-ops", "daemon-soak", root=tmp_path, timeout_s=5, poll_s=0.05):
        pass
    released.join()
    events = [line.split()[1:4] for line in _lines(tmp_path)]
    assert events == [
        ["START", "s3-carryover", "pilot-chunk"],
        ["QUEUE", "s3-ops", "daemon-soak"],
        ["END", "s3-carryover", "pilot-chunk"],
        ["START", "s3-ops", "daemon-soak"],
        ["END", "s3-ops", "daemon-soak"],
    ]


def test_an_exception_inside_the_hold_records_rc_1_and_releases(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError), worker_lock("s3-ops", "boom", root=tmp_path):
        raise RuntimeError("editor crashed")
    assert _lines(tmp_path)[-1].endswith(" END s3-ops boom rc=1")
    assert lock_is_free(tmp_path)


@pytest.mark.parametrize("bad", ["two words", "", "new\nline"])
def test_lane_and_purpose_must_be_single_tokens(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError), worker_lock("s3-ops", bad, root=tmp_path):
        pass  # pragma: no cover
    assert not (tmp_path / USAGE_LOG).exists()


def _log(root: Path, *lines: str) -> None:
    (root / USAGE_LOG).write_text("".join(line + "\n" for line in lines), encoding="utf-8")


def _now(offset_s: float = 0.0) -> str:
    from datetime import datetime, timedelta

    return (datetime.now().astimezone() + timedelta(seconds=offset_s)).isoformat(timespec="seconds")


def test_queued_elsewhere_lists_other_lanes_unstarted_queue_lines(tmp_path: Path) -> None:
    _log(
        tmp_path,
        f"{_now(-60)} QUEUE s3-dev candidate-1 (waiting for the worker lock)",
        f"{_now(-50)} QUEUE s3-val-r7 ref (waiting for the worker lock)",  # this lane's own
        f"{_now(-40)} QUEUE s3-ops probe (waiting for the worker lock)",
        f"{_now(-30)} START s3-ops probe",
        f"{_now(-20)} QUEUE s3-val-r6 stopped (waiting for the worker lock)",
        f"{_now(-10)} CANCEL s3-val-r6 stopped",  # a waiter that gave up
        f"{_now(-8 * 3600)} QUEUE s3-e2 abandoned (waiting for the worker lock)",  # older than 6 h
    )
    waiting = queued_elsewhere("s3-val-r7", tmp_path)
    assert [line.split()[2:4] for line in waiting] == [["s3-dev", "candidate-1"]]


def test_yield_waits_while_the_lock_is_held_and_returns_once_the_queued_lane_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queued = f"{_now(-5)} QUEUE s3-dev candidate-1 (waiting for the worker lock)"
    _log(tmp_path, queued)
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 3:  # the queued lane gets the lock
            _log(tmp_path, queued, f"{_now()} START s3-dev candidate-1")

    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: False)
    yielded = yield_to_queued("s3-val-r7", root=tmp_path, sleep=sleep, clock=lambda: 0.0)
    assert yielded == [queued] and len(sleeps) == 3


def test_yield_treats_a_queue_line_as_stale_once_the_lock_sat_free_long_enough(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _log(tmp_path, f"{_now(-5)} QUEUE s3-dev gave-up (waiting for the worker lock)")
    ticks = iter([0.0, 0.0, 60.0, 121.0, 121.0])
    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: True)
    yielded = yield_to_queued(
        "s3-val-r7", root=tmp_path, sleep=lambda s: None, clock=lambda: next(ticks)
    )
    assert len(yielded) == 1  # it waited for the line, then gave up on it after the stall time


def test_yield_to_earlier_lines_only_lets_a_third_lane_join_the_queue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two lanes alternate on the lock, each queueing while the other runs: the default yield would wait for
    ever; ``only_earlier`` waits for the line queued on arrival only, then returns so the caller queues."""
    first = f"{_now(-5)} QUEUE s3-b35 job-1 (waiting for the worker lock)"
    _log(tmp_path, first)
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:  # s3-b35 starts; s3-b30rest queues behind it at once
            _log(
                tmp_path,
                first,
                f"{_now()} START s3-b35 job-1",
                f"{_now()} QUEUE s3-b30rest job-2 (waiting for the worker lock)",
            )

    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: False)
    yielded = yield_to_queued(
        "s3-b37", root=tmp_path, sleep=sleep, clock=lambda: 0.0, only_earlier=True
    )
    assert yielded == [first] and len(sleeps) == 2


def test_yield_returns_at_once_when_nobody_is_queued(tmp_path: Path) -> None:
    assert yield_to_queued("s3-val-r7", root=tmp_path, sleep=lambda s: None) == []


# --- a fair turn (QUEUE, yield to the lanes queued earlier, then the lock): the executor's since 23 Oct -------------
def _append(root: Path, *lines: str) -> None:
    with (root / USAGE_LOG).open("a", encoding="utf-8") as fh:
        fh.write("".join(line + "\n" for line in lines))


def _events(root: Path) -> list[tuple[str, str, str]]:
    return [tuple(line.split()[1:4]) for line in _lines(root)]  # type: ignore[misc]


def test_a_fair_turn_queues_then_waits_for_an_earlier_lane_then_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _log(tmp_path, f"{_now(-30)} QUEUE s3-ops chunk-1 (waiting for the worker lock)")
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:  # the earlier lane gets the lock, runs and ends
            _append(tmp_path, f"{_now()} START s3-ops chunk-1", f"{_now()} END s3-ops chunk-1 rc=0")

    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: False)
    with fair_worker_lock("s3-dev", "candidate-1", root=tmp_path, sleep=sleep, clock=lambda: 0.0):
        pass
    assert len(sleeps) == 2
    assert _events(tmp_path) == [
        ("QUEUE", "s3-ops", "chunk-1"),
        ("QUEUE", "s3-dev", "candidate-1"),  # its own line, once: the lock does not write a second
        ("START", "s3-ops", "chunk-1"),
        ("END", "s3-ops", "chunk-1"),
        ("START", "s3-dev", "candidate-1"),
        ("END", "s3-dev", "candidate-1"),
    ]


def test_a_lane_queued_after_the_turn_began_does_not_hold_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _log(tmp_path, f"{_now(-30)} QUEUE s3-ops chunk-1 (waiting for the worker lock)")
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)  # the earlier lane starts; a later one queues behind this turn
        _append(
            tmp_path,
            f"{_now()} START s3-ops chunk-1",
            f"{_now()} END s3-ops chunk-1 rc=0",
            f"{_now()} QUEUE s3-yard later (waiting for the worker lock)",
        )

    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: False)
    with fair_worker_lock("s3-dev", "replay-1", root=tmp_path, sleep=sleep, clock=lambda: 0.0):
        pass
    assert len(sleeps) == 1
    assert _events(tmp_path)[-2:] == [
        ("START", "s3-dev", "replay-1"),
        ("END", "s3-dev", "replay-1"),
    ]
    assert [line.split()[2] for line in queued_elsewhere("s3-dev", tmp_path)] == ["s3-yard"]


def test_stale_and_abandoned_queue_lines_do_not_hold_a_fair_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _log(tmp_path, f"{_now(-8 * 3600)} QUEUE s3-e2 abandoned (waiting for the worker lock)")
    with fair_worker_lock(
        "s3-dev", "candidate-1", root=tmp_path, sleep=lambda s: pytest.fail("waited")
    ):
        pass  # older than six hours: no wait at all
    _log(tmp_path, f"{_now(-5)} QUEUE s3-ops gave-up (waiting for the worker lock)")
    ticks = iter([0.0, 0.0, 60.0, 121.0, 121.0])
    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: True)
    with fair_worker_lock(
        "s3-dev", "candidate-2", root=tmp_path, sleep=lambda s: None, clock=lambda: next(ticks)
    ):
        pass  # the lock sat free past the stall time: the line is stale
    assert _events(tmp_path)[-2:] == [
        ("START", "s3-dev", "candidate-2"),
        ("END", "s3-dev", "candidate-2"),
    ]


def test_a_fair_turn_stopped_while_it_waits_cancels_its_queue_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _log(tmp_path, f"{_now(-30)} QUEUE s3-ops chunk-1 (waiting for the worker lock)")

    def sleep(seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: False)
    with (
        pytest.raises(KeyboardInterrupt),
        fair_worker_lock("s3-dev", "candidate-1", root=tmp_path, sleep=sleep),
    ):
        pytest.fail("the turn started")
    assert _events(tmp_path)[-1] == ("CANCEL", "s3-dev", "candidate-1")
    assert [line.split()[2] for line in queued_elsewhere("s3-ops", tmp_path)] == []


@pytest.mark.parametrize(("flag", "only_earlier"), [([], False), (["--only-earlier"], True)])
def test_the_yield_script_passes_only_earlier(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    flag: list[str],
    only_earlier: bool,
) -> None:
    """``scripts/worker_yield.py --only-earlier`` is ``yield_to_queued(only_earlier=True)`` (the job pattern's default,
    HANDOFF §4); without the flag the plain mode stays."""
    from scripts import worker_yield

    calls: list[tuple[str, bool]] = []

    def fake(lane: str, *, only_earlier: bool = False) -> list[str]:
        calls.append((lane, only_earlier))
        return ["2026-10-22T21:51:41+11:00 QUEUE s3-ops chunk (waiting for the worker lock)"]

    monkeypatch.setattr(worker_yield, "yield_to_queued", fake)
    assert worker_yield.main(["--lane", "s3-lanec", *flag]) == 0
    assert calls == [("s3-lanec", only_earlier)]
    out = json.loads(capsys.readouterr().out)
    assert out["only_earlier"] is only_earlier and len(out["yielded_to"]) == 1


def test_a_fair_turn_with_a_timeout_gives_up_and_cancels_in_either_phase(tmp_path: Path) -> None:
    """The integrity report's 300 s turn (23 Oct): its wait, whether behind an earlier lane's QUEUE line or for the
    lock itself, ends with WorkerBusy and a CANCEL line, so no other lane's yield stalls on it."""
    with worker_lock("s3-carryover", "pilot-chunk", root=tmp_path):
        # phase 1: another lane queued earlier and the lock is held, so the yield never ends on its own
        (tmp_path / USAGE_LOG).open("a").write("2099-01-01T00:00:00+11:00 QUEUE s3-b job\n")
        with (
            pytest.raises(WorkerBusy, match="waiting for the lanes queued before"),
            fair_worker_lock(
                "s3-ops", "integrity-report", root=tmp_path, timeout_s=0.3, yield_poll_s=0.05
            ),
        ):
            pass  # pragma: no cover - never reached
        (tmp_path / USAGE_LOG).open("a").write("2099-01-01T00:00:01+11:00 CANCEL s3-b job\n")
        # phase 2: nobody queued before it, but the lock stays held
        with (
            pytest.raises(WorkerBusy, match="still held"),
            fair_worker_lock(
                "s3-ops", "integrity-report", root=tmp_path, timeout_s=0.3, poll_s=0.05
            ),
        ):
            pass  # pragma: no cover - never reached
    ops = [line.split()[1] for line in _lines(tmp_path) if " s3-ops " in line]
    assert ops == ["QUEUE", "CANCEL", "QUEUE", "CANCEL"]
    assert queued_elsewhere("s3-b", tmp_path) == []


def test_the_integrity_reports_worker_checks_cancel_their_turn_when_the_worker_stays_busy(
    tmp_path: Path,
) -> None:
    from datetime import datetime

    from scenelab.ops.integrity import IntegrityOptions, _worker_checks

    now = datetime.now().astimezone()
    options = IntegrityOptions(
        since=now,
        until=now,
        runtime_lock=tmp_path / "runtime.lock.json",
        lock_timeout_s=0.3,
        lock_root=tmp_path,
    )
    with worker_lock("s3-campaign", "slot-1", root=tmp_path):
        checks = _worker_checks(options)
    assert checks["runtime_lock"]["verdict"] == "unchecked"
    assert checks["runtime_lock"]["reason"].startswith("worker busy")
    assert [line.split()[1] for line in _lines(tmp_path) if " s3-ops " in line] == [
        "QUEUE",
        "CANCEL",
    ]


def test_a_queue_line_whose_waiter_is_gone_is_stale_at_once(tmp_path: Path) -> None:
    """The pid leg (23 Oct): a QUEUE line names its waiter (pid and start time); once that exact process is gone, or
    its pid belongs to a process that started at another time, the line holds nobody, even while the lock is held. A
    line without the token (a bash job script's) keeps the other rules."""
    import subprocess

    from scenelab.ops.worker_lock import owner_gone, process_start, process_token, queue_line

    child = subprocess.Popen(["sleep", "30"])
    dead_token = process_token(child.pid)
    child.kill()
    child.wait()
    live_token = process_token()
    assert dead_token is not None and live_token is not None
    reused = f"pid={os.getpid()}:{int(process_start(os.getpid()) or 0) + 1}"
    stamp = "2099-01-01T00:00:00+11:00"
    lines = {
        "live": f"{stamp} QUEUE s3-live job (waiting for the worker lock) {live_token}",
        "dead": f"{stamp} QUEUE s3-dead job (waiting for the worker lock) {dead_token}",
        "reused": f"{stamp} QUEUE s3-reused job (waiting for the worker lock) {reused}",
        "bash": f"{stamp} QUEUE s3-bash job (waiting for the worker lock)",
    }
    (tmp_path / USAGE_LOG).write_text("\n".join(lines.values()) + "\n", encoding="utf-8")
    with worker_lock(
        "s3-holder", "chunk", root=tmp_path
    ):  # the lock is held: the stall rule cannot apply
        pending = queued_elsewhere("s3-me", tmp_path)
    assert sorted(line.split()[2] for line in pending) == ["s3-bash", "s3-live"]
    assert [owner_gone(lines[k]) for k in ("live", "dead", "reused", "bash")] == [
        False,
        True,
        True,
        False,
    ]
    assert queue_line("s3-ops", "probe").endswith(f" (waiting for the worker lock) {live_token}")
    assert queue_line("s3-ops", "probe").split()[1:4] == [
        "QUEUE",
        "s3-ops",
        "probe",
    ]  # readers' tokens unchanged


def test_a_bash_jobs_queue_line_carries_its_shells_token_and_goes_stale_when_the_shell_exits(
    tmp_path: Path,
) -> None:
    """HANDOFF §4's job pattern: the script's shell (``$$``, the process that waits on ``flock``) writes its token with
    ``python -m scenelab.ops.queue_token $$``; the line parses as the Python writers' do and goes stale once the shell
    is gone."""
    import signal
    import subprocess

    from scenelab.ops.worker_lock import owner_gone

    log = tmp_path / USAGE_LOG
    script = (
        f'echo "$(date -Is) QUEUE s3-job run (waiting for the worker lock) '
        f'$({sys.executable} -m scenelab.ops.queue_token $$)" >> {log}; sleep 30'
    )
    shell = subprocess.Popen(["bash", "-c", script], start_new_session=True)
    try:
        for _ in range(200):  # the line appears once the helper has run
            if log.is_file() and log.read_text(encoding="utf-8").endswith("\n"):
                break
            time.sleep(0.05)
        line = log.read_text(encoding="utf-8").strip()
        assert line.split()[1:4] == ["QUEUE", "s3-job", "run"]
        assert line.endswith(f" pid={shell.pid}:{line.rsplit(':', 1)[1]}") and not owner_gone(line)
        with worker_lock("s3-holder", "chunk", root=tmp_path):
            assert [entry.split()[2] for entry in queued_elsewhere("s3-me", tmp_path)] == ["s3-job"]
    finally:
        os.killpg(shell.pid, signal.SIGKILL)  # killed outright: no CANCEL is written
        shell.wait()
    assert owner_gone(line)
    with worker_lock("s3-holder", "chunk", root=tmp_path):
        assert queued_elsewhere("s3-me", tmp_path) == []


def test_the_token_helper_prints_nothing_without_a_process_and_refuses_bad_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from scenelab.ops.queue_token import main

    assert main([str(os.getpid())]) == 0 and capsys.readouterr().out.startswith(
        f"pid={os.getpid()}:"
    )
    assert main(["4194304999"]) == 0 and capsys.readouterr().out == ""  # no such process
    assert main([]) == 2 and main(["abc"]) == 2
