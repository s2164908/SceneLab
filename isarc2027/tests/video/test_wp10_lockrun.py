"""video.wp10_lockrun: the Video lane's copy of Lane C's lockrun (WP10).

The module imports ``scenelab.ops.worker_lock`` (old repository) inside its functions, so these tests
stand in a fake of that module and run in every environment. Nothing here touches the real worker
calendar, its lock, the real worker lock or ``worker-usage.log``: the calendar paths are monkeypatched to
tmp files and the lock module, the s31 units check, the disk-space check and ``time.sleep`` are fakes.
No Unity, no model calls; the children are ``python -c`` one-liners.
"""

import re
import signal
import sys
import types
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from video import preflight, replay_common, wp10_lockrun

SYDNEY = timezone(timedelta(hours=11))
GIB = 1024**3
PURPOSE = "video-wp10-test"
TASK = "video WP10 expert-review frames (test)"

HEADER = """\
# worker-calendar — ISARC 2027

| start | end | task | lane |
|---|---|---|---|
"""
NOTES = """
## 记录

- 2026-11-02T15:20+11:00 site references pushed at 62541416
"""

_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+-]{0,79}$")


def stamp(moment):
    return moment.isoformat(timespec="minutes")


def row(lane, *, start_min=-10, end_min=60, task="some task", end_cell=None):
    """A calendar row whose window is [now + start_min, now + end_min] minutes."""
    now = datetime.now().astimezone()
    end = end_cell if end_cell is not None else stamp(now + timedelta(minutes=end_min))
    return f"| {stamp(now + timedelta(minutes=start_min))} | {end} | {task} | {lane} |"


def calendar(*rows):
    return HEADER + "".join(r + "\n" for r in rows) + NOTES


class FakeLock:
    """``scenelab.ops.worker_lock`` as wp10_lockrun imports it, with everything it writes kept in memory."""

    def __init__(self, state):
        self.state = state
        self.usage = []  # what would be in worker-usage.log
        self.queued_lanes = []  # the lane argument of each queued_elsewhere call
        self.queued = []  # what queued_elsewhere returns
        self.taken = []  # (lane, purpose, kwargs) of each worker_lock call
        self.events = []  # "enter" / ("exit", rc), in order
        self.module = module = types.ModuleType("scenelab.ops.worker_lock")
        module.LOCK_NAME = "worker.lock"
        module.WorkerBusy = type("WorkerBusy", (Exception,), {})
        module.state_dir = lambda: self.state
        module.usage_line = self.usage_line
        module.queue_line = self.queue_line
        module.append_usage = lambda root, line: self.usage.append(line)
        module.queued_elsewhere = self.queued_elsewhere
        module.worker_lock = self.worker_lock

    def usage_line(self, event, lane, purpose, rc=None):
        for token in (lane, purpose):
            if not _TOKEN.match(token):
                raise ValueError(f"lane and purpose must be single tokens, got {token!r}")
        line = f"2026-11-12T10:00:00+11:00 {event} {lane} {purpose}"
        return line if rc is None else f"{line} rc={rc}"

    def queue_line(self, lane, purpose):
        return f"{self.usage_line('QUEUE', lane, purpose)} (waiting for the worker lock) pid=1:2"

    def queued_elsewhere(self, lane, root=None):
        self.queued_lanes.append(lane)
        return list(self.queued)

    @contextmanager
    def worker_lock(self, lane, purpose, **kwargs):
        self.taken.append((lane, purpose, kwargs))
        self.events.append("enter")
        self.usage.append(self.usage_line("START", lane, purpose))
        hold = types.SimpleNamespace(rc=0, waited_s=0.0)
        try:
            yield hold
        finally:
            self.events.append(("exit", hold.rc))
            self.usage.append(self.usage_line("END", lane, purpose, hold.rc))


class Env:
    """The fakes the tests share: ``lock``, ``sleeps``, ``on_sleep`` (a hook run by each sleep), ``free``."""

    def __init__(self):
        self.sleeps = []
        self.on_sleep = None
        self.free = {"/": 500 * GIB, "/tmp": 50 * GIB}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Calendar paths in tmp_path, a fake lock module, no systemd, plenty of disk, sleeps recorded not slept."""
    e = Env()
    e.cal = tmp_path / "worker-calendar.md"
    e.cal_lock = tmp_path / ".worker-calendar.lock"
    e.lock = FakeLock(tmp_path / "state")
    monkeypatch.setattr(wp10_lockrun, "CAL", e.cal)
    monkeypatch.setattr(wp10_lockrun, "CAL_LOCK", e.cal_lock)
    monkeypatch.setattr(wp10_lockrun, "s31_blocking", lambda: [])
    for name in ("scenelab", "scenelab.ops"):
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "scenelab.ops.worker_lock", e.lock.module)

    def disk_usage(path):
        return types.SimpleNamespace(free=e.free[str(path)])

    def sleep(seconds):
        e.sleeps.append(seconds)
        assert len(e.sleeps) <= 20, "the wait never ended"  # a broken copy fails here instead of hanging the suite
        if e.on_sleep is not None:
            e.on_sleep(seconds)

    monkeypatch.setattr(wp10_lockrun, "shutil", types.SimpleNamespace(disk_usage=disk_usage))
    monkeypatch.setattr(wp10_lockrun, "time", types.SimpleNamespace(sleep=sleep, monotonic=wp10_lockrun.time.monotonic))
    return e


@pytest.fixture
def keep_signal_handlers():
    """main() installs SIGTERM/SIGINT handlers that stay installed after it returns; put the test's back."""
    saved = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    yield
    for sig, handler in saved.items():
        signal.signal(sig, handler)


def run_main(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["wp10_lockrun.py", "--purpose", PURPOSE, "--task", TASK, *args])
    return wp10_lockrun.main()


def child(out, cal, rc):
    """A command that records the lock-held variable and the calendar as it sees them, then exits ``rc``."""
    code = (
        "import os, pathlib, sys\n"
        "seen = os.environ.get('SCENELAB_WORKER_LOCK_HELD', '<unset>')\n"
        "pathlib.Path(sys.argv[1]).write_text(seen + '\\n---\\n' + pathlib.Path(sys.argv[2]).read_text(encoding='utf-8'), encoding='utf-8')\n"
        "sys.exit(int(sys.argv[3]))\n"
    )
    return [sys.executable, "-c", code, str(out), str(cal), str(rc)]


# --- the constants ------------------------------------------------------------------------------


def test_the_worker_lock_lane_and_the_calendar_lane_cell_are_two_constants():
    assert wp10_lockrun.LANE == "isarc27-video" == replay_common.LANE  # worker-usage.log, QUEUE/CANCEL, env
    assert wp10_lockrun.CAL_LANE == "video" == preflight.VIDEO_LANE  # the calendar's lane cell
    assert wp10_lockrun.LANE != wp10_lockrun.CAL_LANE


def test_the_paths_and_limits_are_the_sources():
    assert wp10_lockrun.CAL == Path("/mnt/cold/scenelab-isarc27/worker-calendar.md")
    assert wp10_lockrun.CAL_LOCK == Path("/mnt/cold/scenelab-isarc27/.worker-calendar.lock")
    assert wp10_lockrun.MIN_TMP == int(1.5 * GIB)
    assert wp10_lockrun.MIN_ROOT == 30 * GIB
    assert wp10_lockrun.EXIT_TMP_LOW == 97
    assert wp10_lockrun.FREE_TWICE_S == 67.0
    assert (wp10_lockrun.QUEUE_AFTER_S, wp10_lockrun.QUEUED_POLL_S, wp10_lockrun.MIN_POLL_S) == (1800.0, 23.0, 60.0)


def test_nothing_of_lane_c_is_left_in_the_copy():
    text = Path(wp10_lockrun.__file__).read_text(encoding="utf-8")
    assert "lane-c" not in text
    assert "isarc27-lane" not in text


# --- the calendar: own rows do not block, other lanes' rows do ----------------------------------


def test_an_in_progress_video_row_does_not_block(env):
    env.cal.write_text(calendar(row("video", task="video earlier unit")), encoding="utf-8")
    assert wp10_lockrun.calendar_in_progress() == []
    assert wp10_lockrun.blockers() == []


def test_another_lanes_in_progress_row_blocks(env):
    env.cal.write_text(calendar(row("video"), row("Lane C", task="site formal run")), encoding="utf-8")
    rows = wp10_lockrun.calendar_in_progress()
    assert len(rows) == 1 and rows[0].startswith("Lane C: ") and "site formal run" in rows[0]
    reasons = wp10_lockrun.blockers()
    assert len(reasons) == 1 and reasons[0].startswith("calendar row in progress: Lane C: ")


def test_a_row_with_the_worker_lock_token_in_the_lane_cell_is_not_an_own_row(env):
    # the calendar lane cell is `video`; the worker-lock token `isarc27-video` is another lane's spelling here
    env.cal.write_text(calendar(row("isarc27-video"), row("isarc27-lane-c-c0")), encoding="utf-8")
    assert [r.split(":")[0] for r in wp10_lockrun.calendar_in_progress()] == ["isarc27-video", "isarc27-lane-c-c0"]


def test_finished_future_and_header_rows_do_not_block_and_an_open_end_counts_six_hours(env):
    rows = [
        row("Lane C", start_min=-120, end_min=-60),  # ended
        row("Lane C", start_min=30, end_min=90),  # not started
        row("Lane E", start_min=-60, end_cell="(open)"),  # no readable end: 6 h from its start
        row("Lane F", start_min=-7 * 60, end_cell="(open)"),  # ... which has passed
    ]
    env.cal.write_text(calendar(*rows), encoding="utf-8")
    found = wp10_lockrun.calendar_in_progress()
    assert [r.split(":")[0] for r in found] == ["Lane E"]


def test_rows_after_the_notes_header_are_not_read(env):
    env.cal.write_text(calendar() + row("Lane C") + "\n", encoding="utf-8")
    assert wp10_lockrun.calendar_in_progress() == []


def test_queued_elsewhere_is_asked_with_the_worker_lock_lane_not_the_calendar_cell(env):
    env.cal.write_text(calendar(), encoding="utf-8")
    assert wp10_lockrun.blockers() == []
    assert env.lock.queued_lanes == ["isarc27-video"]
    env.lock.queued = ["2026-11-12T09:00:00+11:00 QUEUE isarc27-lane-a x (waiting for the worker lock)"]
    reasons = wp10_lockrun.blockers()
    assert len(reasons) == 1 and reasons[0].startswith("1 other lane(s) queued: ")


# --- the row written ----------------------------------------------------------------------------


def test_the_row_written_has_the_video_lane_cell_and_is_closed_by_its_own_text(env):
    env.cal.write_text(calendar(row("Lane C", start_min=-300, end_min=-200)), encoding="utf-8")
    before = env.cal.read_text(encoding="utf-8")
    start = datetime(2026, 11, 12, 10, 0, tzinfo=SYDNEY)
    written = wp10_lockrun.calendar_add(start, start + timedelta(minutes=15), TASK)
    assert written == f"| 2026-11-12T10:00+11:00 | 2026-11-12T10:15+11:00 | {TASK} | video |"
    lines = env.cal.read_text(encoding="utf-8").split("\n")
    assert lines.count(written) == 1
    last_old_row = [i for i, line in enumerate(before.split("\n")) if line.startswith("| ")][-1]
    assert lines[last_old_row + 1] == written  # appended to the table, above the notes
    assert "\n".join(lines[: last_old_row + 1] + lines[last_old_row + 2 :]) == before  # nothing else changed

    wp10_lockrun.calendar_set_end(written, datetime(2026, 11, 12, 10, 7, tzinfo=SYDNEY))
    closed = f"| 2026-11-12T10:00+11:00 | 2026-11-12T10:07+11:00 | {TASK} | video |"
    after = env.cal.read_text(encoding="utf-8").split("\n")
    assert after.count(closed) == 1 and written not in after

    # the video lane's own preflight reads the row as its own, not as a reservation by another lane
    assert len(preflight.reserved_windows(env.cal.read_text(encoding="utf-8"))) == 1  # Lane C's row only


# --- the queue lines ----------------------------------------------------------------------------


def test_queue_and_cancel_lines_name_the_worker_lock_lane(env):
    queue = wp10_lockrun.Queue(PURPOSE)
    queue.enter(1800.0)
    assert len(env.lock.usage) == 1 and f" QUEUE isarc27-video {PURPOSE} " in env.lock.usage[0]
    queue.cancel("test")
    assert env.lock.usage[1].endswith(f" CANCEL isarc27-video {PURPOSE}")
    queue.cancel("again")  # nothing open: no second line
    assert len(env.lock.usage) == 2


# --- main(): the child, the lock, the exit codes ------------------------------------------------


@pytest.mark.parametrize("rc", [0, 7])
def test_main_runs_the_child_under_the_lock_with_the_held_variable_and_returns_its_exit_code(
    env, monkeypatch, tmp_path, keep_signal_handlers, capsys, rc
):
    env.cal.write_text(calendar(row("Lane C", start_min=-300, end_min=-200)), encoding="utf-8")
    out = tmp_path / "child-saw.txt"

    got = run_main(monkeypatch, "--expect-min", "5", "--", *child(out, env.cal, rc))

    assert got == rc
    # the worker-lock lane, the purpose and the immediate-or-busy call (not queued)
    assert env.lock.taken == [("isarc27-video", PURPOSE, {"timeout_s": 0, "queued": False})]
    assert env.lock.events == ["enter", ("exit", rc)]  # the child's exit code is the END line's rc
    assert env.lock.usage == [
        f"2026-11-12T10:00:00+11:00 START isarc27-video {PURPOSE}",
        f"2026-11-12T10:00:00+11:00 END isarc27-video {PURPOSE} rc={rc}",
    ]
    # the child's environment, and the calendar it saw while it ran: a `video` row, task text, no other writes
    seen, _, calendar_seen = out.read_text(encoding="utf-8").partition("\n---\n")
    assert seen == f"isarc27-video:{PURPOSE}"
    own_rows = [line for line in calendar_seen.split("\n") if line.endswith(f" | {TASK} | video |")]
    assert len(own_rows) == 1
    # after the child: the same row, its end set to the actual end (earlier than the 5 min expected)
    final = [line for line in env.cal.read_text(encoding="utf-8").split("\n") if f"| {TASK} |" in line]
    assert len(final) == 1 and final[0].endswith(f" | {TASK} | video |")
    assert final[0].split(" | ")[0] == own_rows[0].split(" | ")[0]  # same start
    assert final[0].split(" | ")[1] < own_rows[0].split(" | ")[1]  # the end is now the actual end, before the 5 min
    assert "isarc27" not in final[0]
    assert env.sleeps == [wp10_lockrun.FREE_TWICE_S]  # free, then free again 67 s later, then go
    assert "lockrun lock held after" in capsys.readouterr().out


def test_main_waits_for_another_lanes_row_and_looks_twice_but_ignores_its_own_row(
    env, monkeypatch, tmp_path, keep_signal_handlers, capsys
):
    other = row("Lane C", task="site formal run")
    env.cal.write_text(calendar(row("video", task="video earlier unit"), other), encoding="utf-8")

    def end_the_other_lanes_row(seconds):
        if seconds != wp10_lockrun.FREE_TWICE_S:
            env.cal.write_text(calendar(row("video", task="video earlier unit")), encoding="utf-8")

    env.on_sleep = end_the_other_lanes_row
    out = tmp_path / "child-saw.txt"

    got = run_main(monkeypatch, "--", *child(out, env.cal, 0))

    assert got == 0
    assert env.sleeps == [187.0, wp10_lockrun.FREE_TWICE_S]  # one poll for Lane C's row, then the free-twice look
    log = capsys.readouterr().out
    waiting = [line for line in log.split("\n") if " waiting (re-check every 187 s): " in line]
    assert len(waiting) == 1
    assert "calendar row in progress: Lane C: " in waiting[0] and "site formal run" in waiting[0]
    assert "video earlier unit" not in waiting[0]
    assert len(env.lock.taken) == 1


def test_main_with_tmp_low_exits_97_without_taking_the_lock(env, monkeypatch, keep_signal_handlers, capsys):
    env.cal.write_text(calendar(), encoding="utf-8")
    env.free["/tmp"] = 1 * GIB
    got = run_main(monkeypatch, "--", sys.executable, "-c", "raise SystemExit(1)")
    assert got == wp10_lockrun.EXIT_TMP_LOW == 97
    assert env.lock.taken == [] and env.lock.usage == []
    assert "stopping without the lock (exit 97)" in capsys.readouterr().out
    assert env.cal.read_text(encoding="utf-8") == calendar()  # no row written


def test_main_with_low_root_space_waits_and_does_not_start(env, monkeypatch, keep_signal_handlers, capsys):
    env.cal.write_text(calendar(), encoding="utf-8")
    env.free["/"] = 10 * GIB

    def stop(seconds):
        raise KeyboardInterrupt  # end the wait; the first sleep is the poll for the blocker

    env.on_sleep = stop
    with pytest.raises(KeyboardInterrupt):
        run_main(monkeypatch, "--", sys.executable, "-c", "pass")
    assert env.lock.taken == [] and env.lock.usage == []
    assert "/ free 10 GiB < 30 GiB" in capsys.readouterr().out


def test_main_queues_as_the_worker_lock_lane_after_the_threshold_and_takes_the_lock_queued(
    env, monkeypatch, tmp_path, keep_signal_handlers
):
    env.cal.write_text(calendar(), encoding="utf-8")
    held = {"now": True}
    monkeypatch.setattr(wp10_lockrun, "lock_held_procfs", lambda: held["now"])

    def release(seconds):
        held["now"] = False

    env.on_sleep = release
    out = tmp_path / "child-saw.txt"

    got = run_main(monkeypatch, "--queue-after-s", "0", "--", *child(out, env.cal, 0))

    assert got == 0
    assert env.sleeps == [wp10_lockrun.QUEUED_POLL_S]  # queued: re-check every 23 s, no second "free" look
    assert len(env.lock.usage) == 3
    assert f" QUEUE isarc27-video {PURPOSE} " in env.lock.usage[0]
    assert env.lock.usage[1].endswith(f" START isarc27-video {PURPOSE}")  # the START answers the QUEUE line
    assert env.lock.taken == [("isarc27-video", PURPOSE, {"timeout_s": 0, "queued": True})]
    assert out.read_text(encoding="utf-8").startswith(f"isarc27-video:{PURPOSE}\n")


def test_main_refuses_a_missing_command_and_a_bad_purpose_token(env, monkeypatch, keep_signal_handlers):
    with pytest.raises(SystemExit) as no_command:
        run_main(monkeypatch)
    assert no_command.value.code == 2
    monkeypatch.setattr(sys, "argv", ["wp10_lockrun.py", "--purpose", "bad purpose", "--task", TASK, "--", "true"])
    with pytest.raises(ValueError, match="single tokens"):
        wp10_lockrun.main()
    assert env.lock.taken == [] and env.lock.usage == []
