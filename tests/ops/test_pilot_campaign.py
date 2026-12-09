"""The carry-over pilot's campaign script (deploy/carryover/pilot-campaign.py): its yield and its display.

The script runs as the unit ``s3-co-pilot`` from a copy outside the repository; the repository keeps the
reviewed copy. It is loaded by path and never run: ``main`` is not called, and the usage log is a made-up
file in a temporary directory.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the pilot runs on the Linux worker"
)


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "pilot_campaign", REPO / "deploy" / "carryover" / "pilot-campaign.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def pilot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = _script()
    monkeypatch.setattr(module, "USAGE", tmp_path / "worker-usage.log")
    monkeypatch.setattr(module, "_stale_queues", set())
    return module


def _line(
    pilot: ModuleType, age: timedelta, kind: str, lane: str, purpose: str, tail: str = ""
) -> str:
    at = (datetime.now(pilot.TZ) - age).isoformat(timespec="seconds")
    return f"{at} {kind} {lane} {purpose}{tail}"


def _log(pilot: ModuleType, *lines: str) -> None:
    pilot.USAGE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_a_queue_line_older_than_six_hours_was_abandoned(pilot: ModuleType) -> None:
    """On 18 Oct the pilot yielded for 35 min to three QUEUE lines of 15 Oct whose jobs never started."""
    assert pilot.QUEUE_ABANDONED_S == 6 * 3600
    stale = _line(
        pilot, timedelta(days=3), "QUEUE", "s3-e2b", "S-STEP-r3", " (waiting for the worker lock)"
    )
    just_inside = _line(pilot, timedelta(hours=5, minutes=59), "QUEUE", "s3-e2c", "A03-turns-r1")
    just_outside = _line(pilot, timedelta(hours=6, minutes=1), "QUEUE", "s3-e2d", "old-job")
    fresh = _line(
        pilot, timedelta(minutes=1), "QUEUE", "s3-ops", "tp1-r1", " (waiting for the worker lock)"
    )
    _log(pilot, stale, just_outside, just_inside, fresh)

    waiting, busy = pilot._worker_queue()

    assert waiting == [just_inside, fresh]
    assert busy is False


def test_the_rest_of_the_queue_logic_is_unchanged(pilot: ModuleType) -> None:
    own = _line(
        pilot, timedelta(minutes=2), "QUEUE", pilot.LANE, "pilot-chunk"
    )  # the pilot's own line
    started = _line(
        pilot, timedelta(minutes=3), "QUEUE", "s3-e2b", "job-1"
    )  # then it started and ended
    started_start = _line(pilot, timedelta(minutes=2), "START", "s3-e2b", "job-1")
    started_end = _line(pilot, timedelta(minutes=1), "END", "s3-e2b", "job-1", " rc=0")
    running_queue = _line(pilot, timedelta(minutes=5), "QUEUE", "s3-e2c", "job-2")
    running_start = _line(
        pilot, timedelta(minutes=4), "START", "s3-e2c", "job-2"
    )  # holds the lock now
    waiting_line = _line(pilot, timedelta(minutes=1), "QUEUE", "s3-ops", "job-3")
    _log(
        pilot, own, started, started_start, started_end, running_queue, running_start, waiting_line
    )

    waiting, busy = pilot._worker_queue()

    assert waiting == [waiting_line]  # not its own, not the ones that started
    assert busy is True  # s3-e2c holds the lock

    pilot._stale_queues.add(waiting_line)  # a waiter that gave up stays ignored
    assert pilot._worker_queue()[0] == []


def test_an_unreadable_timestamp_counts_as_age_zero(pilot: ModuleType) -> None:
    assert pilot._queue_age_s("not-a-time QUEUE s3-x job") == 0.0
    assert pilot._queue_age_s("") == 0.0
    assert pilot._queue_age_s(
        _line(pilot, timedelta(hours=2), "QUEUE", "s3-x", "j")
    ) == pytest.approx(7200, abs=5)
    # An unreadable QUEUE line is kept, as before: it is not mistaken for an abandoned one.
    _log(pilot, "garbage QUEUE s3-x job-9")
    assert pilot._worker_queue()[0] == ["garbage QUEUE s3-x job-9"]


def test_a_timestamp_with_no_utc_offset_is_age_zero_and_does_not_crash_the_yield(
    pilot: ModuleType,
) -> None:
    """A naive datetime minus an aware one raises TypeError; that must not end the pilot's yield loop."""
    naive = (datetime.now() - timedelta(days=3)).isoformat(
        timespec="seconds"
    ) + " QUEUE s3-x job-naive"
    assert "+" not in naive.split()[0] and "Z" not in naive.split()[0]
    assert pilot._queue_age_s(naive) == 0.0
    fresh = _line(pilot, timedelta(minutes=1), "QUEUE", "s3-ops", "job-aware")
    _log(pilot, naive, fresh)
    waiting, busy = (
        pilot._worker_queue()
    )  # no exception; the naive line is kept as pending, like any unreadable one
    assert waiting == [naive, fresh] and busy is False


def test_display_2_gets_its_own_cookie_not_the_gnome_sessions(
    pilot: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".Xauthority").write_text("cookie", encoding="utf-8")
    monkeypatch.setattr(pilot.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("XAUTHORITY", "/run/user/1000/.mutter-Xwaylandauth.V8OAX3")

    pilot.set_display_environment()

    assert os.environ["DISPLAY"] == ":2"
    assert os.environ["XAUTHORITY"] == str(tmp_path / ".Xauthority")


def test_another_display_and_a_missing_cookie_file_change_nothing(
    pilot: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".Xauthority").write_text("cookie", encoding="utf-8")
    monkeypatch.setattr(pilot.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("XAUTHORITY", "/inherited")
    monkeypatch.setenv("DISPLAY", ":0")
    pilot.set_display_environment()
    assert os.environ["DISPLAY"] == ":0" and os.environ["XAUTHORITY"] == "/inherited"

    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(pilot.Path, "home", classmethod(lambda cls: empty))
    monkeypatch.setenv("DISPLAY", ":2")
    pilot.set_display_environment()
    assert os.environ["XAUTHORITY"] == "/inherited"
