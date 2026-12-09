"""The video lane's calendar rows and the look-ahead check (R14, findings 3 and 4).

Stdlib only (``fcntl``), so these run in every environment.
"""

import fcntl
import os
import stat
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from video import preflight
from video.preflight import (
    calendar_stamp,
    can_record,
    can_record_during,
    close_video_row,
    current_video_row,
    insert_video_row,
    reserved_windows,
)

SYDNEY = timezone(timedelta(hours=11))
CALENDAR = """\
# worker-calendar — ISARC 2027

| start | end | task | lane |
|---|---|---|---|
| 2026-11-02T08:39+11:00 | 2026-11-02T08:54+11:00 | pilot-rerun run 1/18 (Task 9) | Lane E |
| 2026-11-02T22:44+11:00 | 2026-11-03T00:11+11:00 | site formal run, 27 cells | Lane C |

## 记录

- 2026-11-02T15:20+11:00 site references pushed at 62541416
"""


def dt(day, hh, mm):
    return datetime(2026, 11, day, hh, mm, tzinfo=SYDNEY)


@pytest.fixture
def files(tmp_path, monkeypatch):
    calendar, lock = tmp_path / "worker-calendar.md", tmp_path / ".worker-calendar.lock"
    calendar.write_text(CALENDAR, encoding="utf-8")
    lock.touch()
    monkeypatch.setattr(preflight, "CALENDAR_PATH", str(calendar))
    monkeypatch.setattr(preflight, "CALENDAR_LOCK", str(lock))
    return calendar, lock


# --- can_record_during (finding 3) ----------------------------------------------------------

PM = [(dt(12, 19, 0), dt(13, 7, 0))]


def test_can_record_during_refuses_a_window_that_starts_within_the_span():
    assert can_record(dt(12, 18, 55), PM, lock_held=False)  # the moment alone is free
    assert not can_record_during(dt(12, 18, 55), dt(12, 19, 10), PM, lock_held=False)
    assert not can_record_during(dt(12, 18, 0), dt(13, 8, 0), PM, lock_held=False)  # spans it
    assert not can_record_during(dt(12, 23, 0), dt(12, 23, 30), PM, lock_held=False)  # inside


def test_can_record_during_is_half_open_like_can_record():
    assert can_record_during(dt(12, 18, 0), dt(12, 19, 0), PM, lock_held=False)  # ends at start
    assert can_record_during(dt(13, 7, 0), dt(13, 8, 0), PM, lock_held=False)  # starts at end
    assert can_record_during(dt(12, 19, 0), dt(12, 19, 0), [], lock_held=False)
    assert not can_record_during(dt(12, 19, 0), dt(12, 19, 0), PM, lock_held=False)  # a moment
    assert not can_record_during(dt(13, 10, 0), dt(13, 11, 0), [], lock_held=True)


def test_can_record_during_reads_naive_times_as_sydney_and_refuses_a_backwards_span():
    assert not can_record_during(
        datetime(2026, 11, 12, 18, 55),  # noqa: DTZ001 (naive on purpose)
        datetime(2026, 11, 12, 19, 5),  # noqa: DTZ001 (naive on purpose)
        PM,
        lock_held=False,
    )
    with pytest.raises(ValueError):
        can_record_during(dt(12, 19, 0), dt(12, 18, 0), [], lock_held=False)


# --- the video rows (finding 4) -------------------------------------------------------------


def test_calendar_stamp_is_minutes_with_the_sydney_offset():
    assert calendar_stamp(dt(3, 12, 27)) == "2026-11-03T12:27+11:00"
    assert calendar_stamp(datetime(2026, 11, 3, 1, 27, 59, tzinfo=timezone.utc)) == (
        "2026-11-03T12:27+11:00"
    )


def test_insert_video_row_adds_one_line_after_the_last_table_row(files):
    calendar, _ = files
    row = insert_video_row("video replay s31-x (V5)", dt(3, 12, 27), dt(3, 12, 57))
    assert (
        row
        == "| 2026-11-03T12:27+11:00 | 2026-11-03T12:57+11:00 | video replay s31-x (V5) | video |"
    )
    before, after = CALENDAR.split("\n"), calendar.read_text(encoding="utf-8").split("\n")
    assert len(after) == len(before) + 1
    at = after.index(row)
    assert after[at - 1].endswith("| Lane C |")  # after the last row, before the notes
    assert after[:at] + after[at + 1 :] == before  # nothing else changed, the trailing newline too
    assert reserved_windows("\n".join(after)) == reserved_windows(
        CALENDAR
    )  # a video row: no window
    assert current_video_row("\n".join(after), dt(3, 12, 30)) == row
    assert current_video_row("\n".join(after), dt(3, 12, 57)) is None  # half-open
    assert current_video_row("\n".join(after), dt(3, 12, 26)) is None


def test_insert_video_row_refuses_a_duplicate_task_a_backwards_row_and_a_pipe(files):
    calendar, _ = files
    insert_video_row("video batch 1", dt(3, 12, 0), dt(3, 12, 30))
    text = calendar.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="already exists"):
        insert_video_row("video batch 1", dt(3, 13, 0), dt(3, 13, 30))
    with pytest.raises(ValueError, match="before"):
        insert_video_row("video batch 2", dt(3, 13, 0), dt(3, 12, 30))
    with pytest.raises(ValueError):
        insert_video_row("video | batch", dt(3, 13, 0), dt(3, 13, 30))
    assert calendar.read_text(encoding="utf-8") == text


def test_insert_video_row_into_an_empty_table_goes_under_the_separator(files):
    calendar, _ = files
    calendar.write_text(
        "# c\n\n| start | end | task | lane |\n|---|---|---|---|\n\nnotes\n", "utf-8"
    )
    row = insert_video_row("video batch", dt(3, 12, 0), dt(3, 12, 30))
    assert calendar.read_text(encoding="utf-8").split("\n")[4] == row
    assert reserved_windows(calendar.read_text(encoding="utf-8")) == []


def test_close_video_row_changes_only_that_rows_end(files):
    calendar, _ = files
    insert_video_row("video batch A", dt(3, 12, 0), dt(3, 12, 30))
    insert_video_row("video batch B", dt(3, 12, 40), dt(3, 13, 30))
    before = calendar.read_text(encoding="utf-8").split("\n")
    row = close_video_row("video batch A", dt(3, 12, 19))
    assert row == "| 2026-11-03T12:00+11:00 | 2026-11-03T12:19+11:00 | video batch A | video |"
    after = calendar.read_text(encoding="utf-8").split("\n")
    changed = [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]
    assert len(changed) == 1 and after[changed[0]] == row


def test_close_video_row_refuses_no_row_two_rows_and_an_end_before_the_start(files):
    calendar, _ = files
    with pytest.raises(ValueError, match="0 video rows"):
        close_video_row("video batch A", dt(3, 12, 19))
    with pytest.raises(ValueError, match="0 video rows"):  # never another lane's row
        close_video_row("pilot-rerun run 1/18 (Task 9)", dt(3, 12, 19))
    insert_video_row("video batch A", dt(3, 12, 0), dt(3, 12, 30))
    calendar.write_text(
        calendar.read_text(encoding="utf-8").replace(
            "| video batch A | video |",
            "| video batch A | video |\n| 2026-11-03T13:00+11:00 | "
            "2026-11-03T13:30+11:00 | video batch A | video |",
            1,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="2 video rows"):
        close_video_row("video batch A", dt(3, 12, 19))
    calendar.write_text(CALENDAR, encoding="utf-8")
    insert_video_row("video batch C", dt(3, 12, 0), dt(3, 12, 30))
    with pytest.raises(ValueError, match="before"):
        close_video_row("video batch C", dt(3, 11, 0))


def test_rows_are_written_under_the_calendar_lock(files):
    calendar, lock = files
    done = threading.Event()
    with open(lock, "a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)  # another lane holds `flock <lock> ...`
        worker = threading.Thread(
            target=lambda: (
                insert_video_row("video batch", dt(3, 12, 0), dt(3, 12, 30)),
                done.set(),
            )
        )
        worker.start()
        time.sleep(0.3)
        assert not done.is_set()
        assert "video batch" not in calendar.read_text(encoding="utf-8")
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    worker.join(timeout=5)
    assert done.is_set() and "| video batch | video |" in calendar.read_text(encoding="utf-8")


def test_command_line_inserts_and_closes_a_row(files, capsys):
    calendar, _ = files
    assert preflight.main(["insert-row", "--task", "video batch cli", "--minutes", "30"]) == 0
    row = capsys.readouterr().out.strip()
    assert row.endswith("| video batch cli | video |") and row in calendar.read_text("utf-8")
    assert current_video_row(calendar.read_text("utf-8"), datetime.now().astimezone()) == row
    assert preflight.main(["insert-row", "--task", "video batch cli", "--minutes", "5"]) == 2
    assert preflight.main(["close-row", "--task", "video batch cli"]) == 0
    assert (
        current_video_row(
            calendar.read_text("utf-8"), datetime.now().astimezone() + timedelta(minutes=2)
        )
        is None
    )
    assert preflight.main(["close-row", "--task", "no such batch"]) == 2


# --- R15: crash-atomic writes, every other line's bytes kept, the flock warning -------------


def test_calendar_writes_are_crash_atomic(files, monkeypatch):
    """A crash before the rename leaves the calendar as it was and no temporary file behind."""
    calendar, _ = files
    real_replace = os.replace
    crash = {"on": True}

    def replace(src, dst):
        if crash["on"]:
            raise OSError("simulated crash before the rename")
        return real_replace(src, dst)

    monkeypatch.setattr(preflight.os, "replace", replace)
    before = calendar.read_bytes()
    with pytest.raises(OSError, match="simulated crash"):
        insert_video_row("video batch", dt(3, 12, 0), dt(3, 12, 30))
    assert calendar.read_bytes() == before
    assert sorted(path.name for path in calendar.parent.iterdir()) == [
        ".worker-calendar.lock",
        "worker-calendar.md",
    ]
    crash["on"] = False
    insert_video_row("video batch", dt(3, 12, 0), dt(3, 12, 30))
    crash["on"] = True
    before = calendar.read_bytes()
    with pytest.raises(OSError, match="simulated crash"):
        close_video_row("video batch", dt(3, 12, 19))
    assert calendar.read_bytes() == before
    assert len(list(calendar.parent.iterdir())) == 2


def test_calendar_writes_keep_every_other_lines_bytes_and_the_file_mode(files):
    calendar, _ = files
    # CRLF in the notes, trailing blanks, and no newline at the end of the file.
    original = CALENDAR.replace("## 记录\n", "## 记录  \r\n").rstrip("\n").encode("utf-8")
    calendar.write_bytes(original)
    calendar.chmod(0o664)
    row = insert_video_row("video batch", dt(3, 12, 0), dt(3, 12, 30))
    lines = calendar.read_bytes().split(b"\n")
    assert row.encode("utf-8") in lines
    assert [line for line in lines if line != row.encode("utf-8")] == original.split(b"\n")
    assert stat.S_IMODE(calendar.stat().st_mode) == 0o664
    before = calendar.read_bytes().split(b"\n")
    closed = close_video_row("video batch", dt(3, 12, 19))
    after = calendar.read_bytes().split(b"\n")
    changed = [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]
    assert len(changed) == 1 and after[changed[0]] == closed.encode("utf-8")
    assert stat.S_IMODE(calendar.stat().st_mode) == 0o664


def test_command_line_help_says_never_to_wrap_it_in_flock(capsys):
    with pytest.raises(SystemExit) as exited:
        preflight.main(["--help"])
    assert exited.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "takes the calendar flock itself" in text
    assert "never wrap it in `flock" in text and "deadlock" in text
    assert "deadlock" in " ".join((preflight.__doc__ or "").split())
