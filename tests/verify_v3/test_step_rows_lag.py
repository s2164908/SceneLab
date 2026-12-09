"""The step-row speed cross-check compares like with like (lane E, 30 Oct, from S1's cap 6 v8 runs).

A safety decision row is written by a controller that reads the body's velocity before the body's
own step: the row stamped ``t`` holds the speed of ``t - 5 ms``.  The telemetry sample of a frame is
the state at the frame time.  Averaging the four rows of a frame and comparing the mean with the
frame's one sample therefore compares speeds ~17 ms apart, which is harmless on a gait ripple and
0.42 m/s wrong through a heel strike (a 31 N s impulse in 5 ms on the flat shoreline stop).  The
check now compares each row with the telemetry speed interpolated to the row's own state time.
"""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Mapping
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from scenelab.verify_v3.step_safety import (
    ROW_STATE_LAG_S,
    SPEED_TOLERANCE_M_S,
    step_rows_match_telemetry,
)

# s52 of /data/scenelab-tmp/s1/cap6v8r/c6a, the frames around the heel strike at t = 13.45 s: the
# telemetry speed of each frame and the four 5 ms rows of the frame stamped 13.46.
HEEL_FRAMES = {13.42: 0.896, 13.44: 0.918, 13.46: 0.437, 13.48: 0.434}
HEEL_ROWS = {13.4403: 0.912, 13.4453: 0.918, 13.4503: 0.899, 13.4553: 0.692}


def _frames(speeds: Mapping[float, float]) -> dict[float, tuple[float, float]]:
    return {t: (5.0, v) for t, v in speeds.items()}


def _rows(speeds: Mapping[float, float], offset: float = 0.0) -> list[dict[str, Any]]:
    return [
        {
            "type": "safety_decision",
            "t": t,
            "hazard": "shoreline",
            "gap_m": 5.0,
            "speed_m_s": v + offset,
        }
        for t, v in speeds.items()
    ]


def test_the_heel_strike_frame_matches_once_the_rows_are_aligned() -> None:
    result = step_rows_match_telemetry(_rows(HEEL_ROWS), _frames(HEEL_FRAMES))
    assert result.predicates == {"step_rows_match_telemetry": True}
    assert result.metrics["step_speed_max_error_m_s"] < 0.06  # 0.42 before the alignment


def test_the_row_lag_is_one_audit_step() -> None:
    assert pytest.approx(0.005) == ROW_STATE_LAG_S


def test_a_forged_one_metre_per_second_offset_still_fails() -> None:
    result = step_rows_match_telemetry(_rows(HEEL_ROWS, 1.0), _frames(HEEL_FRAMES))
    assert result.predicates == {"step_rows_match_telemetry": False}
    assert result.metrics["step_speed_max_error_m_s"] > 0.9


def test_a_forged_row_inside_the_old_tolerance_now_fails() -> None:
    # 0.25 m/s over the bytes of a steady walk passed the 0.40 tolerance of the unaligned mean; it
    # does not pass the tolerance derived from the honest bundles.
    frames = _frames({0.02: 1.0, 0.04: 1.0, 0.06: 1.0})
    rows = _rows({0.0153: 1.0, 0.0203: 1.0, 0.0253: 1.0, 0.0303: 1.0}, 0.25)
    assert step_rows_match_telemetry(rows, frames).predicates == {
        "step_rows_match_telemetry": False
    }


def test_one_forged_row_among_four_fails() -> None:
    rows = _rows(HEEL_ROWS)
    rows[1]["speed_m_s"] += 1.0  # the mean moves 0.25, the row 1.0
    result = step_rows_match_telemetry(rows, _frames(HEEL_FRAMES))
    assert result.predicates == {"step_rows_match_telemetry": False}


def test_the_tolerance_is_a_rule_over_the_honest_bundles() -> None:
    # 1.25 x the largest aligned error over 142 honest bundles (0.099 m/s), rounded to 5 mm/s
    assert pytest.approx(0.125) == SPEED_TOLERANCE_M_S


def test_a_steady_speed_is_unchanged() -> None:
    frames = _frames({0.02: 1.0, 0.04: 1.0, 0.06: 1.0})
    rows = _rows({0.0153: 1.0, 0.0203: 1.0, 0.0253: 1.0, 0.0303: 1.0})
    assert step_rows_match_telemetry(rows, frames).predicates == {"step_rows_match_telemetry": True}


# --- the real bytes of the three false failures and a forged copy of each ---------------------------

BUNDLES = {
    "s52": Path("/data/scenelab-tmp/s1/cap6v8r/c6a/s31-c6-s52"),
    "s58": Path("/data/scenelab-tmp/s1/cap6v8r/c6b/s31-c6-s58"),
    "s61": Path("/data/scenelab-tmp/s1/cap6v8r/c6b/s31-c6-s61"),
}


def _bundle(path: Path) -> tuple[list[dict[str, Any]], dict[float, tuple[float, float]]]:
    events = [
        json.loads(line) for line in (path / "safety_events.jsonl").read_text().splitlines()[1:]
    ]
    speeds: dict[float, float] = {}
    with (path / "telemetry" / "actors.csv").open() as handle:
        for row in csv.DictReader(handle):
            if row["part_id"] == "pelvis":
                speeds[round(float(row["t"]), 6)] = math.hypot(float(row["vx"]), float(row["vz"]))
    # the gap is not under test: give every frame the mean reported gap of its rows
    frames = {t: (0.0, v) for t, v in speeds.items()}
    return events, frames


def _with_matching_gaps(
    events: list[dict[str, Any]], frames: dict[float, tuple[float, float]]
) -> dict[float, tuple[float, float]]:
    import bisect

    times = sorted(frames)
    gaps: dict[float, list[float]] = {}
    for event in events:
        if event.get("type") != "safety_decision" or event["t"] <= 0:
            continue
        index = bisect.bisect_left(times, event["t"] - 1e-6)
        if index < len(times):
            gaps.setdefault(times[index], []).append(event["gap_m"])
    return {
        t: (sum(gaps[t]) / len(gaps[t]) if t in gaps else 0.0, v) for t, (_, v) in frames.items()
    }


@pytest.mark.skipif(not all(p.exists() for p in BUNDLES.values()), reason="S1's v8 bundles absent")
@pytest.mark.parametrize("name", sorted(BUNDLES))
def test_the_three_false_failures_pass_for_the_right_reason(name: str) -> None:
    events, frames = _bundle(BUNDLES[name])
    frames = _with_matching_gaps(events, frames)
    result = step_rows_match_telemetry(events, frames)
    assert result.predicates == {"step_rows_match_telemetry": True}
    assert result.metrics["step_speed_max_error_m_s"] < 0.10  # was 0.418-0.423
    # and the heel strike is really in the bytes: a >= 20 N s impulse is not needed to see the drop
    drop = max(
        abs(a["speed_m_s"] - b["speed_m_s"])
        for a, b in pairwise(events)
        if a.get("type") == b.get("type") == "safety_decision"
    )
    assert drop > 0.15  # one 5 ms row to the next


@pytest.mark.skipif(not all(p.exists() for p in BUNDLES.values()), reason="S1's v8 bundles absent")
@pytest.mark.parametrize("name", sorted(BUNDLES))
@pytest.mark.parametrize("offset", [1.0, 0.25])
def test_a_forged_copy_of_each_real_bundle_fails(name: str, offset: float) -> None:
    events, frames = _bundle(BUNDLES[name])
    frames = _with_matching_gaps(events, frames)
    forged = [
        {**e, "speed_m_s": e["speed_m_s"] + offset} if e.get("type") == "safety_decision" else e
        for e in events
    ]
    assert step_rows_match_telemetry(forged, frames).predicates == {
        "step_rows_match_telemetry": False
    }
