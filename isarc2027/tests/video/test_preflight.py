"""Preflight: output-path guard (R10), reserved worker windows (R2), can_record (R1).

Stdlib only, so no importorskip is needed here (R9 applies to third-party deps).
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import video.preflight as preflight
from video.preflight import (
    VIDEO_ROOT,
    can_record,
    check_output_path,
    reserved_windows,
)

SYDNEY = timezone(timedelta(hours=11))  # the calendar's +11:00 (AEDT)


# --- check_output_path ---------------------------------------------------------------------


def test_check_output_path_refuses_data_dir():
    with pytest.raises(ValueError):
        check_output_path("/data/scenelab-isarc27/video/raw/x")
    check_output_path("/mnt/cold/scenelab-isarc27/video/raw/x")


def test_video_root_value():
    assert VIDEO_ROOT == "/mnt/cold/scenelab-isarc27/video"


@pytest.fixture
def root(tmp_path, monkeypatch):
    """Point VIDEO_ROOT at a tmp dir (R10); the module must read it at call time."""
    r = tmp_path / "video"
    r.mkdir()
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(r))
    return r


def test_check_output_path_reads_video_root_at_call_time(root, tmp_path):
    check_output_path(root / "raw" / "x")  # not existing yet: parent resolution
    check_output_path(str(root))  # the root itself is allowed
    with pytest.raises(ValueError):
        check_output_path(tmp_path / "elsewhere" / "x")
    with pytest.raises(ValueError):
        check_output_path("/mnt/cold/scenelab-isarc27/video/raw/x")  # real root no longer ok


def test_check_output_path_refuses_prefix_sibling(root):
    sibling = root.parent / "video-evil"  # shares the string prefix, is not below the root
    sibling.mkdir()
    with pytest.raises(ValueError):
        check_output_path(sibling / "x")
    with pytest.raises(ValueError):
        check_output_path(str(root) + "-evil/x")  # same, path does not exist


def test_check_output_path_refuses_dotdot_escape(root):
    with pytest.raises(ValueError):
        check_output_path(str(root) + "/raw/../../escape")
    with pytest.raises(ValueError):
        check_output_path(str(root) + "/not-yet/../../escape")  # nonexistent middle part
    check_output_path(str(root) + "/raw/../clips/x")  # stays inside: fine


def test_check_output_path_refuses_symlink_escape(root, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    with pytest.raises(ValueError):
        check_output_path(root / "link" / "x")
    (root / "dangling").symlink_to(tmp_path / "nowhere")  # target does not exist
    with pytest.raises(ValueError):
        check_output_path(root / "dangling")
    (root / "inner").mkdir()
    (root / "ok").symlink_to(root / "inner")
    check_output_path(root / "ok" / "x")


# --- reserved_windows (R2) -----------------------------------------------------------------

# Rows copied from /mnt/cold/scenelab-isarc27/worker-calendar.md (annotated start cells), plus
# synthetic video-lane rows.
CALENDAR = """\
# worker-calendar — ISARC 2027

规则：
- 每次计数运行开始前登记一行 | start | end | task | lane | (not a table row)

| start | end | task | lane |
|---|---|---|---|
| 2026-11-02T12:42+11:00 | 2026-11-02T13:49+11:00 | pilot-rerun run 8/18 (Task 9) | Lane E |
| 2026-11-02T13:09+11:00 (queued; worker from 13:49) | 2026-11-02T13:58+11:00 | site dev run, 3 cells, Haiku, memory off (Task 8 Step 7) | Lane C |
| 2026-11-02T19:15+11:00 (queued from 18:32; two turns: 19:15-19:18 failed on a test name, 20:09-20:31 final) | 2026-11-02T20:31+11:00 | Task 17 Unity: EditMode + runtime lock re-pin | Lane C |
| 2026-11-03T09:00+11:00 | 2026-11-03T10:00+11:00 | video batch 1 | video |
| 2026-11-03T10:00+11:00 | 2026-11-03T11:00+11:00 | video batch 2 | Video |
| 2026-11-03T11:00+11:00 | 2026-11-03T12:00+11:00 | video batch 3 |  video  |
| 2026-11-03T12:00+11:00 | 2026-11-03T13:00+11:00 | video batch 4 | video |

## 记录

- 2026-11-02T15:20+11:00 site references pushed at 62541416 (isarc27/site-tasks; Lane C, Task 8 Step 9)
- 2026-11-02T18:45+11:00 outline v1 pushed at 8693d86
"""


def dt(day, hh, mm, month=11):
    return datetime(2026, month, day, hh, mm, tzinfo=SYDNEY)


def test_reserved_windows_takes_first_timestamp_and_ignores_annotations():
    ws = reserved_windows(CALENDAR)
    assert ws == [
        (dt(2, 12, 42), dt(2, 13, 49)),
        (dt(2, 13, 9), dt(2, 13, 58)),  # "(queued; worker from 13:49)" ignored
        (dt(2, 19, 15), dt(2, 20, 31)),  # "(queued from 18:32; two turns: ...)" ignored
    ]
    for start, end in ws:
        assert start.utcoffset() == timedelta(hours=11)
        assert end.utcoffset() == timedelta(hours=11)


def test_reserved_windows_excludes_video_lane_any_case_and_padding():
    ws = reserved_windows(CALENDAR)
    video_starts = [dt(3, 9, 0), dt(3, 10, 0), dt(3, 11, 0), dt(3, 12, 0)]
    assert not [w for w in ws if w[0] in video_starts]


def test_reserved_windows_ignores_everything_outside_the_table():
    # The 记录 section has timestamps, but they are bullet lines, not table rows.
    assert len(reserved_windows(CALENDAR)) == 3


def test_reserved_windows_empty_table_is_empty_list():
    text = "| start | end | task | lane |\n|---|---|---|---|\n"
    assert reserved_windows(text) == []


def test_reserved_windows_handles_offset_other_than_plus_11():
    text = (
        "| start | end | task | lane |\n|---|---|---|---|\n"
        "| 2026-11-02T00:00Z | 2026-11-02T01:00+00:00 | utc row | Lane A |\n"
    )
    [(start, end)] = reserved_windows(text)
    assert start == datetime(2026, 11, 2, 0, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 11, 2, 1, 0, tzinfo=timezone.utc)


TABLE = "| start | end | task | lane |\n|---|---|---|---|\n"


def test_reserved_windows_offsetless_timestamp_is_sydney_local_time():
    text = TABLE + "| 2026-11-02T10:00 | 2026-11-02T11:30 | no offsets | Lane A |\n"
    [(start, end)] = reserved_windows(text)
    assert start == datetime(2026, 11, 2, 10, 0, tzinfo=ZoneInfo("Australia/Sydney"))
    assert end == datetime(2026, 11, 2, 11, 30, tzinfo=ZoneInfo("Australia/Sydney"))
    assert start.utcoffset() == timedelta(hours=11)  # aware, and equal to the +11:00 spelling
    assert start == dt(2, 10, 0) and end == dt(2, 11, 30)


def test_reserved_windows_offsetless_uses_the_zone_not_a_fixed_offset():
    text = TABLE + "| 2026-07-01T10:00 | 2026-07-01T11:00 | winter row | Lane A |\n"
    [(start, _)] = reserved_windows(text)
    assert start.utcoffset() == timedelta(hours=10)  # AEST in July


def test_reserved_windows_offset_on_one_side_only_is_fine():
    text = (
        TABLE
        + "| 2026-11-02T10:00+11:00 | 2026-11-02T11:00 | end without offset | Lane A |\n"
        + "| 2026-11-02T12:00 (queued; worker from 12:30) | 2026-11-02T13:00+11:00 | start without offset | Lane C |\n"
    )
    assert reserved_windows(text) == [(dt(2, 10, 0), dt(2, 11, 0)), (dt(2, 12, 0), dt(2, 13, 0))]


def test_offsetless_window_blocks_recording_in_sydney_time():
    [w] = reserved_windows(TABLE + "| 2026-11-12T19:00 | 2026-11-13T07:00 | no offsets | Lane E |\n")
    assert not can_record(datetime(2026, 11, 12, 23), [w], lock_held=False)
    assert not can_record(datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc), [w], lock_held=False)
    assert can_record(datetime(2026, 11, 13, 10), [w], lock_held=False)


@pytest.mark.parametrize(
    "row, why",
    [
        ("| 2026-11-02T00:00+11:00 | (running) | open row | Lane A |", "end"),
        ("| 2026-11-02T00:00+11:00 | | empty end | Lane A |", "end"),
        ("| TBD | 2026-11-02T01:00+11:00 | unknown start | Lane A |", "start"),
        ("| | 2026-11-02T01:00+11:00 | empty start | Lane A |", "start"),
        ("| TBD | TBD | placeholder row | Lane X |", "start"),
        ("| 2026-13-45T00:00 | 2026-11-02T01:00 | impossible date | Lane A |", "start"),
        ("| 13:09 | 13:58 | clock times only | Lane A |", "start"),
        ("| | | | |", "start"),  # not mistaken for the separator line
        ("| | | | | |", "start"),
    ],
)
def test_reserved_windows_raises_on_unparseable_timestamp_naming_the_row(row, why):
    # Never skip a non-video row silently: a dropped row could let us record over a PM run.
    good = "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | fine | Lane E |\n"
    with pytest.raises(ValueError, match=why) as exc:
        reserved_windows(TABLE + good + row + "\n")
    assert row.strip() in str(exc.value) or repr(row.strip()) in str(exc.value)


def test_reserved_windows_raises_on_row_with_too_few_cells():
    with pytest.raises(ValueError, match="fewer than 4 cells"):
        reserved_windows(TABLE + "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | no lane |\n")


def test_reserved_windows_video_lane_row_may_have_no_timestamps():
    text = TABLE + "| TBD | TBD | video batch, not scheduled yet | video |\n"
    assert reserved_windows(text) == []


def test_reserved_windows_only_a_separator_line_directly_under_the_header_is_skipped():
    # No separator: the first line under the header is a data row and is parsed.
    text = "| start | end | task | lane |\n| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | t | Lane E |\n"
    assert reserved_windows(text) == [(dt(2, 8, 0), dt(2, 9, 0))]
    # A separator-like line further down is not special: it has no timestamps, so it raises.
    with pytest.raises(ValueError):
        reserved_windows(TABLE + "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | t | Lane E |\n|---|---|---|---|\n")
    # An all-empty row directly under the header is a row, not a separator: it raises.
    with pytest.raises(ValueError):
        reserved_windows("| start | end | task | lane |\n| | | | |\n")
    # Alignment colons in the separator are fine.
    assert reserved_windows("| start | end | task | lane |\n|:---|---:|:---:|---|\n") == []


COUNTED_RUN = "| 2026-11-12T19:00+11:00 | 2026-11-13T07:00+11:00 | counted run | Lane E |"


def test_reserved_windows_reads_a_row_appended_after_the_notes():
    # `flock ... sh -c 'echo "| ... |" >> worker-calendar.md'` lands after the 记录 notes.
    for tail in ("\n", "", "\n\n"):  # with and without a trailing newline in the appended row
        ws = reserved_windows(CALENDAR + COUNTED_RUN + tail)
        assert ws[-1] == (dt(12, 19, 0), dt(13, 7, 0))
        assert len(ws) == 4
    ws = reserved_windows(CALENDAR + COUNTED_RUN + "\n")
    assert not can_record(datetime(2026, 11, 12, 23), ws, lock_held=False)
    assert can_record(datetime(2026, 11, 13, 10), ws, lock_held=False)


def test_reserved_windows_reads_a_row_far_below_a_long_notes_section():
    notes = "".join(f"- 2026-11-02T15:{i % 60:02d}+11:00 note number {i}\n" for i in range(500))
    ws = reserved_windows(CALENDAR + notes + COUNTED_RUN + "\n")
    assert len(ws) == 4 and ws[-1] == (dt(12, 19, 0), dt(13, 7, 0))


def test_reserved_windows_appended_row_is_checked_like_any_other():
    with pytest.raises(ValueError, match="TBD"):
        reserved_windows(CALENDAR + "| TBD | TBD | appended, no times | Lane E |\n")
    with pytest.raises(ValueError, match="backwards"):
        reserved_windows(
            CALENDAR + "| 2026-11-13T07:00+11:00 | 2026-11-12T19:00+11:00 | backwards | Lane E |\n"
        )
    assert reserved_windows(CALENDAR + "| TBD | TBD | video batch | video |\n") == reserved_windows(CALENDAR)


def test_reserved_windows_reads_a_row_after_a_blank_line_inside_the_table():
    text = (
        TABLE
        + "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | before the gap | Lane E |\n"
        + "\n"
        + "| 2026-11-02T10:00+11:00 | 2026-11-02T11:00+11:00 | after the gap | Lane E |\n"
        + "   \n\n"
        + "| 2026-11-02T12:00+11:00 | 2026-11-02T13:00+11:00 | after more gaps | Lane C |\n"
    )
    assert reserved_windows(text) == [
        (dt(2, 8, 0), dt(2, 9, 0)),
        (dt(2, 10, 0), dt(2, 11, 0)),
        (dt(2, 12, 0), dt(2, 13, 0)),
    ]


def test_reserved_windows_tolerates_blank_lines_between_header_and_separator():
    row = "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | t | Lane E |\n"
    for gap in ("\n", "\n\n", "  \n"):
        text = "| start | end | task | lane |\n" + gap + "|---|---|---|---|\n" + row
        assert reserved_windows(text) == [(dt(2, 8, 0), dt(2, 9, 0))]  # not []
        assert reserved_windows(text.replace(row, "")) == []
    # No separator at all, blank line under the header: the first row is still a row.
    assert reserved_windows("| start | end | task | lane |\n\n" + row) == [(dt(2, 8, 0), dt(2, 9, 0))]


def test_reserved_windows_separator_is_only_skipped_directly_under_the_header():
    row = "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | t | Lane E |\n"
    # A text line between header and separator: the separator no longer counts as one.
    with pytest.raises(ValueError):
        reserved_windows("| start | end | task | lane |\nnote\n|---|---|---|---|\n" + row)
    # A second separator-like line after a blank line is not special either.
    with pytest.raises(ValueError):
        reserved_windows(TABLE + row + "\n|---|---|---|---|\n")


def test_reserved_windows_notes_without_pipes_stay_ignored_after_the_table():
    # Bullets with timestamps (also between table rows) are not rows.
    text = (
        TABLE
        + "| 2026-11-02T08:00+11:00 | 2026-11-02T09:00+11:00 | t | Lane E |\n"
        + "- 2026-11-02T09:30+11:00 site references pushed at 62541416\n"
        + "| 2026-11-02T10:00+11:00 | 2026-11-02T11:00+11:00 | u | Lane E |\n"
    )
    assert reserved_windows(text) == [(dt(2, 8, 0), dt(2, 9, 0)), (dt(2, 10, 0), dt(2, 11, 0))]


def test_reserved_windows_fails_closed_on_inverted_row():
    text = TABLE + "| 2026-11-02T10:00+11:00 | 2026-11-02T09:00+11:00 | backwards | Lane A |\n"
    with pytest.raises(ValueError, match="backwards"):
        reserved_windows(text)


def test_reserved_windows_without_table_raises():
    # No header = the file format changed; "no windows" would be a silent all-clear.
    with pytest.raises(ValueError):
        reserved_windows("# worker-calendar\n\n- nothing here\n")


# --- can_record (R1) -----------------------------------------------------------------------


def test_can_record_false_in_reserved_window():
    w = [(datetime(2026, 11, 12, 19), datetime(2026, 11, 13, 7))]
    assert not can_record(datetime(2026, 11, 12, 23), w, lock_held=False)
    assert can_record(datetime(2026, 11, 13, 10), w, lock_held=False)


def test_can_record_window_is_half_open():
    w = [(datetime(2026, 11, 12, 19), datetime(2026, 11, 13, 7))]
    assert not can_record(datetime(2026, 11, 12, 19), w, lock_held=False)  # start inclusive
    assert can_record(datetime(2026, 11, 13, 7), w, lock_held=False)  # end exclusive
    assert can_record(datetime(2026, 11, 12, 18, 59), w, lock_held=False)


def test_can_record_false_when_lock_held_even_outside_windows():
    assert not can_record(datetime(2026, 11, 13, 10), [], lock_held=True)
    assert can_record(datetime(2026, 11, 13, 10), [], lock_held=False)


def test_can_record_checks_every_window():
    w = [
        (datetime(2026, 11, 12, 19), datetime(2026, 11, 12, 20)),
        (datetime(2026, 11, 13, 1), datetime(2026, 11, 13, 2)),
    ]
    assert not can_record(datetime(2026, 11, 13, 1, 30), w, lock_held=False)
    assert can_record(datetime(2026, 11, 13, 0, 30), w, lock_held=False)


def test_can_record_naive_now_is_sydney_local_against_aware_windows():
    w = [(dt(12, 19, 0), dt(13, 7, 0))]  # +11:00 aware, as reserved_windows returns
    assert not can_record(datetime(2026, 11, 12, 23), w, lock_held=False)
    assert can_record(datetime(2026, 11, 12, 18), w, lock_held=False)
    assert can_record(datetime(2026, 11, 13, 10), w, lock_held=False)


def test_can_record_aware_now_against_naive_windows():
    naive = [(datetime(2026, 11, 12, 19), datetime(2026, 11, 13, 7))]  # read as Sydney local
    utc_in = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)  # 23:00 in Sydney
    utc_out = datetime(2026, 11, 12, 7, 0, tzinfo=timezone.utc)  # 18:00 in Sydney
    assert not can_record(utc_in, naive, lock_held=False)
    assert can_record(utc_out, naive, lock_held=False)


def test_can_record_aware_now_against_aware_windows_other_offset():
    w = [(dt(12, 19, 0), dt(13, 7, 0))]
    in_utc = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)  # == 23:00+11:00
    assert not can_record(in_utc, w, lock_held=False)
