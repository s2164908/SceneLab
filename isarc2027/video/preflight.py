"""Preflight checks before any recording or file write.

* ``check_output_path``: every output stays under ``VIDEO_ROOT`` (never ``/data``).
* ``reserved_windows`` / ``can_record`` / ``can_record_during``: no recording inside, or running
  into, the PM's counted-run windows in ``/mnt/cold/scenelab-isarc27/worker-calendar.md``, nor
  while the worker lock is held.
* ``insert_video_row`` / ``close_video_row`` / ``current_video_row``: the video lane's own calendar
  rows, written under ``flock`` on ``CALENDAR_LOCK`` (the lock ``flock(1)`` takes in the lanes'
  runbook), touching no other row. A write is crash-atomic: the new calendar goes to a temporary
  file in the same directory, which then replaces the calendar (``os.replace``), so a reader or a
  crash never sees a half-written file; every other line keeps its bytes. Command line:
  ``python -m video.preflight insert-row|close-row``. It takes the calendar flock itself, so never
  wrap it in ``flock <CALENDAR_LOCK> ...``: the outer ``flock(1)`` holds the lock while the command
  waits for it, a deadlock.

Standard library only.
"""

import argparse
import fcntl
import os
import re
import stat
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

VIDEO_ROOT: Final = "/mnt/cold/scenelab-isarc27/video"
CALENDAR_PATH: Final = "/mnt/cold/scenelab-isarc27/worker-calendar.md"
CALENDAR_LOCK: Final = "/mnt/cold/scenelab-isarc27/.worker-calendar.lock"
VIDEO_LANE: Final = "video"

# The worker calendar is written in Sydney time (+11:00 in November). A naive datetime (also a
# calendar timestamp without an offset) is read as local time in this zone; timezone-aware ones
# are compared as they are.
CALENDAR_TZ: Final = "Australia/Sydney"

# Minutes precision (seconds tolerated); the offset is optional (no offset = Sydney local time).
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?")
_HEADER = ["start", "end", "task", "lane"]
_SEPARATOR_CELL = re.compile(r":?-+:?")  # one cell of the |---|---| line under the header


def check_output_path(path: "str | os.PathLike[str]") -> None:
    """Raise ValueError unless ``path`` is ``VIDEO_ROOT`` itself or below it.

    Symlinks are resolved (a path that does not exist yet is resolved through its nearest
    existing parent), so ``..`` and symlink escapes are caught. ``VIDEO_ROOT`` is read at
    call time so tests can point it at a tmp dir.
    """
    root = os.path.realpath(os.fspath(VIDEO_ROOT))
    resolved = os.path.realpath(os.fspath(path))
    if os.path.commonpath([root, resolved]) != root:
        raise ValueError(
            f"output path {os.fspath(path)!r} resolves to {resolved!r}, outside {root!r}"
        )


def _aware(moment: datetime) -> datetime:
    """Naive datetimes are Sydney local time (R1); aware ones are returned unchanged."""
    if moment.utcoffset() is None:
        return moment.replace(tzinfo=ZoneInfo(CALENDAR_TZ))
    return moment


def can_record(
    now: datetime,
    windows: "list[tuple[datetime, datetime]]",
    lock_held: bool,
) -> bool:
    """False inside any reserved window ``[start, end)`` or while the worker lock is held."""
    if lock_held:
        return False
    moment = _aware(now)
    return not any(_aware(start) <= moment < _aware(end) for start, end in windows)


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(line: str) -> bool:
    return line.lstrip().startswith("|") and all(_SEPARATOR_CELL.fullmatch(c) for c in _cells(line))


def _first_timestamp(cell: str) -> "datetime | None":
    """The first ISO-8601 timestamp in ``cell`` (aware; no offset = Sydney), else None."""
    found = _TIMESTAMP.search(cell)
    if found is None:
        return None
    try:
        return _aware(datetime.fromisoformat(found.group()))
    except ValueError:  # looks like a timestamp but is not a valid date or time
        return None


def _header_index(lines: "list[str]") -> int:
    header = next(
        (
            i
            for i, line in enumerate(lines)
            if line.lstrip().startswith("|") and [c.lower() for c in _cells(line)] == _HEADER
        ),
        None,
    )
    if header is None:
        raise ValueError("worker calendar: table '| start | end | task | lane |' not found")
    return header


def _table_rows(lines: "list[str]") -> "Iterator[tuple[int, str, list[str]]]":
    """``(index, line, cells)`` of every table row (see ``reserved_windows`` for what a row is)."""
    header = _header_index(lines)
    directly_under_header = True
    for index in range(header + 1, len(lines)):
        line = lines[index]
        if not line.strip():
            continue  # blank lines never end the table
        under_header, directly_under_header = directly_under_header, False
        if not line.lstrip().startswith("|"):
            continue  # notes and other text
        if under_header and _is_separator(line):
            continue
        yield index, line, _cells(line)


def reserved_windows(calendar_text: str) -> "list[tuple[datetime, datetime]]":
    """Windows of every calendar row whose lane is not ``video``.

    The table is headed ``| start | end | task | lane |``. Every line below the header, to the
    end of the file, that starts with ``|`` is a row: blank lines inside the table, and rows
    appended after the notes section (``>>``), count too. Lines that do not start with ``|``
    (notes, blank lines) are ignored. The only ``|`` line skipped, apart from video-lane rows, is
    the ``|---|`` separator as the first non-blank line under the header. In the start and end
    cells the first ISO-8601 timestamp counts (an offset such as ``+11:00`` is used when
    present, otherwise the time is Sydney local time); annotations such as ``(queued; worker
    from 13:49)`` are ignored. The parser fails closed (ValueError naming the row) because a
    dropped row could let a recording run over a PM run: a missing table, a non-video row with
    fewer than four cells, whose start or end has no parseable timestamp, or whose end is
    before its start. Any other table below the header therefore raises too.
    """
    windows = []
    for _index, line, cells in _table_rows(calendar_text.splitlines()):
        row = line.strip()
        if len(cells) < 4:
            raise ValueError(f"worker calendar row has fewer than 4 cells: {row!r}")
        if cells[-1].lower() == VIDEO_LANE:
            continue
        start, end = _first_timestamp(cells[0]), _first_timestamp(cells[1])
        if start is None:
            raise ValueError(f"worker calendar row has no parseable start timestamp: {row!r}")
        if end is None:
            raise ValueError(f"worker calendar row has no parseable end timestamp: {row!r}")
        if end < start:
            raise ValueError(f"worker calendar row ends before it starts: {row!r}")
        windows.append((start, end))
    return windows


def can_record_during(
    start: datetime,
    end: datetime,
    windows: "list[tuple[datetime, datetime]]",
    lock_held: bool,
) -> bool:
    """False when any reserved window ``[s, e)`` overlaps ``[start, end)`` or the lock is held.

    ``can_record`` checks one moment; a recording that starts just before a PM window would run into
    it, so a run checks its whole expected duration.
    """
    if lock_held:
        return False
    first, last = _aware(start), _aware(end)
    if last < first:
        raise ValueError(f"the checked span ends before it starts: {start} .. {end}")
    if last == first:
        return can_record(first, windows, lock_held)
    return not any(_aware(s) < last and first < _aware(e) for s, e in windows)


# --- the video lane's own calendar rows --------------------------------------------------------


def calendar_stamp(moment: datetime) -> str:
    """The calendar's spelling: minutes and the Sydney offset, e.g. ``2026-11-03T12:27+11:00``."""
    return _aware(moment).astimezone(ZoneInfo(CALENDAR_TZ)).isoformat(timespec="minutes")


def _video_rows(lines: "list[str]") -> "list[tuple[int, list[str]]]":
    return [
        (index, cells)
        for index, _line, cells in _table_rows(lines)
        if len(cells) >= 4 and cells[-1].lower() == VIDEO_LANE
    ]


def current_video_row(calendar_text: str, now: datetime) -> "str | None":
    """The first video-lane row whose ``[start, end)`` holds ``now`` (its text), else None.

    A video row without parseable timestamps never counts as current.
    """
    lines = calendar_text.splitlines()
    for index, cells in _video_rows(lines):
        start, end = _first_timestamp(cells[0]), _first_timestamp(cells[1])
        if start is not None and end is not None and start <= _aware(now) < end:
            return lines[index].strip()
    return None


@contextmanager
def _locked(lock_path: "str | os.PathLike[str]") -> "Iterator[None]":
    """``flock`` on the calendar's lock file, the lock ``flock(1)`` takes (blocks until free)."""
    with open(lock_path, "a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _read_lines(path: Path) -> "list[str]":
    """The calendar's lines, split on ``\\n`` only: a ``\\r`` or trailing blank stays in its line."""
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read().split("\n")


def _replace_atomically(path: Path, lines: "list[str]") -> None:
    """Write ``lines`` to a temporary file next to ``path`` (same mode), then ``os.replace`` it.

    Called under the calendar lock. A failure before the rename leaves ``path`` untouched and
    removes the temporary file.
    """
    mode = stat.S_IMODE(os.stat(path).st_mode)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write("\n".join(lines))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)  # the rename itself survives a crash
    finally:
        os.close(directory)


def _check_task(task: str) -> str:
    task = task.strip()
    if not task or "|" in task or "\n" in task:
        raise ValueError(f"a calendar task must be one line without '|': {task!r}")
    return task


def insert_video_row(
    task: str,
    start: datetime,
    end: datetime,
    *,
    calendar: "str | os.PathLike[str] | None" = None,
    lock: "str | os.PathLike[str] | None" = None,
) -> str:
    """Add ``| start | end | task | video |`` after the table's last row, under the lock.

    No other line changes (each keeps its bytes); the write is crash-atomic (``os.replace`` of a
    temporary file, under the lock). Refuses (ValueError) an end before the start or a video row
    with the same task (``close_video_row`` finds a row by its task). ``calendar`` / ``lock``
    default to ``CALENDAR_PATH`` / ``CALENDAR_LOCK``, read at call time.
    """
    task = _check_task(task)
    if _aware(end) < _aware(start):
        raise ValueError(f"the row ends before it starts: {start} .. {end}")
    row = f"| {calendar_stamp(start)} | {calendar_stamp(end)} | {task} | {VIDEO_LANE} |"
    with _locked(lock or CALENDAR_LOCK):
        path = Path(calendar or CALENDAR_PATH)
        lines = _read_lines(path)
        if any(cells[2] == task for _index, cells in _video_rows(lines)):
            raise ValueError(f"a video row with task {task!r} already exists")
        last = max([index for index, _line, _cells_ in _table_rows(lines)], default=None)
        if last is None:  # an empty table: under the separator, else under the header
            header = _header_index(lines)
            following = [i for i in range(header + 1, len(lines)) if lines[i].strip()]
            last = following[0] if following and _is_separator(lines[following[0]]) else header
        lines.insert(last + 1, row)
        _replace_atomically(path, lines)
    return row


def close_video_row(
    task: str,
    end: datetime,
    *,
    calendar: "str | os.PathLike[str] | None" = None,
    lock: "str | os.PathLike[str] | None" = None,
) -> str:
    """Set the end of the one video row with this task to ``end`` (the actual end), under the lock.

    Only that row's end cell changes (a ``\\r`` ending the row is kept); the write is crash-atomic
    as in ``insert_video_row``. Refuses (ValueError) when no row or more than one row has the task,
    or when ``end`` is before the row's start.
    """
    task = _check_task(task)
    with _locked(lock or CALENDAR_LOCK):
        path = Path(calendar or CALENDAR_PATH)
        lines = _read_lines(path)
        hits = [(index, cells) for index, cells in _video_rows(lines) if cells[2] == task]
        if len(hits) != 1:
            raise ValueError(f"{len(hits)} video rows have task {task!r}")
        index, cells = hits[0]
        start = _first_timestamp(cells[0])
        if start is not None and _aware(end) < start:
            raise ValueError(f"the actual end {end} is before the row's start {cells[0]}")
        cells[1] = calendar_stamp(end)
        row = "| " + " | ".join(cells) + " |"
        lines[index] = row + ("\r" if lines[index].endswith("\r") else "")
        _replace_atomically(path, lines)
        return row


CLI_EPILOG: Final = (
    "It takes the calendar flock itself (fcntl on .worker-calendar.lock, the lock flock(1) takes), "
    "so never wrap it in `flock /mnt/cold/scenelab-isarc27/.worker-calendar.lock ...`: the outer "
    "flock(1) would hold the lock while this command waits for it, a deadlock."
)


def main(argv: "list[str] | None" = None) -> int:
    """``insert-row --task T --minutes N`` (from now) or ``close-row --task T`` (end = now)."""
    parser = argparse.ArgumentParser(
        prog="python -m video.preflight", description=main.__doc__, epilog=CLI_EPILOG
    )
    sub = parser.add_subparsers(dest="action", required=True)
    insert = sub.add_parser("insert-row", help="register a video batch (start now)")
    insert.add_argument("--task", required=True)
    insert.add_argument("--minutes", type=float, required=True, help="the expected duration")
    close = sub.add_parser("close-row", help="set the batch's end to the actual end (now)")
    close.add_argument("--task", required=True)
    args = parser.parse_args(argv)
    now = datetime.now().astimezone()
    try:
        if args.action == "insert-row":
            row = insert_video_row(args.task, now, now + timedelta(minutes=args.minutes))
        else:
            row = close_video_row(args.task, now)
    except (OSError, ValueError) as exc:
        print(f"preflight: {exc}", file=sys.stderr)
        return 2
    print(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
