"""replay_launches: up to N launches per execution, the first matching verdict accepted (R42)."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from video import preflight, replay_launches
from video.replay_launches import run_cell


@pytest.fixture
def cell(tmp_path, monkeypatch):
    root = tmp_path / "video"
    (root / "raw").mkdir(parents=True)
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(root))
    return root / "raw" / "physics_montage" / "c9"


def fake_run(script):
    """A stand-in for subprocess.run: ``script`` is a list of (exit, replay-or-None) per call."""
    calls = []

    def run(argv, check=False):
        out = Path(argv[argv.index("--out") + 1])
        rc, replay = script[len(calls)]
        calls.append(argv)
        if replay is not None:
            out.mkdir(parents=True)
            (out / "replay.json").write_text(json.dumps(replay), encoding="utf-8")
        return SimpleNamespace(returncode=rc)

    run.calls = calls
    return run


def replay(match, exit_code=None, identical=True):
    verdict = {"passed": match, "outcome_code": "PLACED" if match else None, "control_outcome_code": None}
    return {
        "exit_code": (0 if match else 3) if exit_code is None else exit_code,
        "match": match,
        "stored_verdict": {"passed": True, "outcome_code": "PLACED", "control_outcome_code": None},
        "replayed_verdict": verdict,
        "predicates_differing": [] if match else ["predicates.x"],
        "telemetry": {
            "identical_without_frame_ms": identical,
            "files": {"telemetry/actors.csv": {"stored": {"sha256": "a"}, "replayed": {"sha256": "b"}}},
        },
        "metrics_differing": ["m"] if not identical else [],
        "suite": {"seconds": 110.0},
    }


def test_the_first_matching_launch_is_accepted_and_stops(cell):
    run = fake_run([(3, replay(False)), (0, replay(True, identical=False)), (0, replay(True))])
    code, summary = run_cell(["replay", "--seed", "1"], cell, run=run, sleep=lambda _s: None)
    assert code == 0 and len(run.calls) == 2  # launch 3 never started
    assert summary["accepted_launch"] == 2 and summary["launches_used"] == 2
    assert [row["exit"] for row in summary["launches"]] == [3, 0]
    assert summary["launches"][0]["predicates_differing"] == ["predicates.x"]
    assert summary["launches"][1]["telemetry_identical"] is False  # recorded, not a condition
    assert (cell / "launch-1" / "replay.json").is_file() and (cell / "launch-2" / "replay.json").is_file()
    assert json.loads((cell / "launches.json").read_text())["accepted_launch"] == 2
    assert run.calls[1][-2:] == ["--out", str(cell / "launch-2")]


def test_five_mismatching_launches_stop_with_exit_3(cell):
    run = fake_run([(3, replay(False))] * 7)
    code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None)
    assert code == 3 and len(run.calls) == 5
    assert summary["accepted_launch"] is None and summary["launches_used"] == 5


def test_a_refusal_before_a_launch_is_not_a_launch(cell):
    sleeps = []
    run = fake_run([(2, None), (2, None), (0, replay(True))])
    code, summary = run_cell(["replay"], cell, run=run, wait_s=600, sleep=sleeps.append)
    assert code == 0 and sleeps == [600, 600]
    assert summary["launches_used"] == 1 and summary["accepted_launch"] == 1
    assert summary["waits_for_the_worker"] == 2
    assert all(call[-1] == str(cell / "launch-1") for call in run.calls)  # same launch number


def test_refused_for_max_waits_in_a_row_exits_2(cell):
    run = fake_run([(2, None)] * 5)
    code, summary = run_cell(["replay"], cell, max_waits=2, run=run, sleep=lambda _s: None)
    assert code == 2 and summary["launches_used"] == 0 and summary["accepted_launch"] is None


def test_an_incomplete_launch_counts_but_is_not_accepted(cell):
    run = fake_run([(4, replay(False, exit_code=4)), (0, replay(True))])
    code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None)
    assert code == 0 and summary["launches_used"] == 2


def test_all_launches_incomplete_or_mixed_exit_4(cell):
    run = fake_run([(3, replay(False)), (4, replay(False, exit_code=4))])
    code, summary = run_cell(["replay"], cell, max_launches=2, run=run, sleep=lambda _s: None)
    assert code == 4 and summary["launches_used"] == 2


def test_main_requires_a_command_without_out(cell, capsys):
    for out in (["--out", "x"], ["--out=x"]):
        with pytest.raises(SystemExit):
            replay_launches.main(["--cell-out", str(cell), "--", "replay", *out])
    with pytest.raises(SystemExit):
        replay_launches.main(["--cell-out", str(cell)])


@pytest.mark.parametrize("n", [0, 6, 8])
def test_max_launches_is_capped_at_five(cell, n):
    with pytest.raises(SystemExit):
        replay_launches.main(["--cell-out", str(cell), "--max-launches", str(n), "--", "replay"])
    with pytest.raises(replay_launches.LaunchesRefused, match="1..5"):
        run_cell(["replay"], cell, max_launches=n, run=fake_run([]), sleep=lambda _s: None)
    assert replay_launches.MAX_LAUNCHES == 5


def test_a_rerun_into_a_cell_with_launches_is_refused_and_keeps_the_record(cell):
    run_cell(["replay"], cell, run=fake_run([(3, replay(False)), (0, replay(True))]), sleep=lambda _s: None)
    before = (cell / "launches.json").read_text()
    with pytest.raises(replay_launches.LaunchesRefused, match="--resume"):
        run_cell(["replay"], cell, run=fake_run([(2, None)] * 5), sleep=lambda _s: None)
    assert (cell / "launches.json").read_text() == before


def test_a_stale_replay_json_is_never_judged(cell):
    # the review's probe: an old accepted launch-2 must not make a refused re-run look accepted
    run_cell(["replay"], cell, run=fake_run([(3, replay(False)), (0, replay(True))]), sleep=lambda _s: None)
    with pytest.raises(replay_launches.LaunchesRefused):
        run_cell(["replay"], cell, resume=True, run=fake_run([(2, None)] * 5), sleep=lambda _s: None)


def test_resume_continues_the_numbering_and_only_appends(cell):
    code, first = run_cell(["replay"], cell, max_launches=2, run=fake_run([(3, replay(False))] * 2), sleep=lambda _s: None)
    assert code == 3 and first["launches_used"] == 2
    run = fake_run([(3, replay(False)), (0, replay(True))])
    code, summary = run_cell(["replay"], cell, resume=True, run=run, sleep=lambda _s: None)
    assert code == 0 and summary["accepted_launch"] == 4 and summary["launches_used"] == 4
    assert summary["launches"][:2] == first["launches"] and summary["resumed_after"] == 2
    assert run.calls[0][-1] == str(cell / "launch-3")


def test_resume_never_goes_past_five_launches(cell):
    run_cell(["replay"], cell, run=fake_run([(3, replay(False))] * 5), sleep=lambda _s: None)
    run = fake_run([(0, replay(True))])
    code, summary = run_cell(["replay"], cell, resume=True, run=run, sleep=lambda _s: None)
    assert run.calls == [] and summary["launches_used"] == 5 and summary["accepted_launch"] is None


def test_acceptance_needs_this_launchs_own_exit_zero(cell):
    # replay.json says match, but the process exited 4 (e.g. frames missing after the verdict)
    run = fake_run([(4, replay(True)), (0, replay(True))])
    code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None)
    assert code == 0 and summary["accepted_launch"] == 2 and summary["launches"][0]["exit"] == 4


def test_a_refusal_that_wrote_a_replay_json_is_an_error(cell):
    run = fake_run([(2, replay(True))])
    code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None)
    assert code == 4 and summary["accepted_launch"] is None and "error" in summary["launches"][0]


def test_launches_json_is_written_after_every_launch(cell):
    seen = []

    def run(argv, check=False):
        path = cell / "launches.json"
        seen.append(len(json.loads(path.read_text())["launches"]) if path.is_file() else 0)
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True)
        (out / "replay.json").write_text(json.dumps(replay(False)), encoding="utf-8")
        return SimpleNamespace(returncode=3)

    run_cell(["replay"], cell, max_launches=3, run=run, sleep=lambda _s: None)
    assert seen == [0, 1, 2]


def test_a_write_that_would_drop_a_row_is_refused(cell):
    run_cell(["replay"], cell, max_launches=1, run=fake_run([(3, replay(False))]), sleep=lambda _s: None)
    with pytest.raises(replay_launches.LaunchesRefused, match="drop"):
        replay_launches.write_summary(cell, {"launches": []})


# --- the capture rate: --frames-fps {5,10,25,50} passed through, acceptance follows it (V3a) ---


def capture(replay, fps, size=(1280, 720)):
    """``replay`` as replay_v3 records a capturing run at ``fps``."""
    return {**replay, "frames_capture": {"fps": fps, "size": list(size)}}


def test_frames_fps_is_passed_to_every_launch_and_recorded_in_the_command(cell):
    run = fake_run([(3, capture(replay(False), 10)), (0, capture(replay(True), 10))])
    code, summary = run_cell(["replay", "--seed", "1"], cell, run=run, sleep=lambda _s: None, frames_fps=10)
    assert code == 0 and summary["accepted_launch"] == 2
    assert all(call[:-2] == ["replay", "--seed", "1", "--frames-fps", "10"] for call in run.calls)
    assert summary["command"] == ["replay", "--seed", "1", "--frames-fps", "10"]
    assert json.loads((cell / "launches.json").read_text())["command"] == summary["command"]


@pytest.mark.parametrize("given", [["--frames-fps", "10"], ["--frames-fps=10"]])
def test_a_frames_fps_already_in_the_command_sets_the_rate_and_is_not_added_again(cell, given):
    run = fake_run([(0, capture(replay(True), 10))])
    command = ["replay", *given]
    code, summary = run_cell(command, cell, run=run, sleep=lambda _s: None)
    assert code == 0 and summary["command"] == command and run.calls[0][:-2] == command
    # the same value on both sides is fine, and is still passed once
    cell2 = cell.parent / "c10"
    run2 = fake_run([(0, capture(replay(True), 10))])
    _code, summary2 = run_cell(command, cell2, run=run2, sleep=lambda _s: None, frames_fps=10)
    assert summary2["command"] == command


def test_the_default_is_untouched_no_flag_added_and_25_accepted(cell):
    run = fake_run([(0, capture(replay(True), 25))])
    code, summary = run_cell(["replay", "--seed", "1"], cell, run=run, sleep=lambda _s: None)
    assert code == 0 and summary["command"] == ["replay", "--seed", "1"]
    assert run.calls[0] == ["replay", "--seed", "1", "--out", str(cell / "launch-1")]


@pytest.mark.parametrize("recorded", [None, "absent"])
def test_a_replay_that_states_no_capture_rate_has_none_to_contradict(cell, recorded):
    # --no-frames records fps null; the older fixtures have no frames_capture at all
    body = replay(True) if recorded == "absent" else {**replay(True), "frames_capture": {"fps": None}}
    code, summary = run_cell(["replay", "--no-frames"], cell, run=fake_run([(0, body)]), sleep=lambda _s: None)
    assert code == 0 and summary["accepted_launch"] == 1
    assert replay_launches.accepted(0, body) and replay_launches.accepted(0, body, 10)


@pytest.mark.parametrize("flag, command", [
    (10, ["replay", "--frames-fps", "25"]),
    (25, ["replay", "--frames-fps=10"]),
])  # fmt: skip
def test_two_rates_that_differ_are_refused_before_any_launch(cell, flag, command):
    run = fake_run([(0, replay(True))])
    with pytest.raises(replay_launches.LaunchesRefused, match="disagree"):
        run_cell(command, cell, run=run, sleep=lambda _s: None, frames_fps=flag)
    assert run.calls == [] and not (cell / "launches.json").exists()


@pytest.mark.parametrize("command, match", [
    (["replay", "--frames-fps", "3"], r"not one of \[5, 10, 25, 50\]"),
    (["replay", "--frames-fps=ten"], "not one of"),
    (["replay", "--frames-fps"], "has no value"),
    (["replay", "--frames-fps", "10", "--frames-fps=10"], "2 times"),
    (["replay", "--no-frames", "--frames-fps", "10"], "--no-frames"),
])  # fmt: skip
def test_a_bad_rate_in_the_command_is_refused_before_any_launch(cell, command, match):
    run = fake_run([(0, replay(True))])
    with pytest.raises(replay_launches.LaunchesRefused, match=match):
        run_cell(command, cell, run=run, sleep=lambda _s: None)
    assert run.calls == []


def test_the_flag_is_not_for_a_no_frames_command(cell):
    with pytest.raises(replay_launches.LaunchesRefused, match="--no-frames"):
        run_cell(["replay", "--no-frames"], cell, run=fake_run([]), sleep=lambda _s: None, frames_fps=10)


def test_a_rate_that_is_not_a_capture_rate_is_refused(cell):
    with pytest.raises(ValueError, match="not one of"):
        run_cell(["replay"], cell, run=fake_run([]), sleep=lambda _s: None, frames_fps=20)


@pytest.mark.parametrize("cell_rate, recorded", [(10, 25), (25, 10), (10, 50)])
def test_a_launch_captured_at_another_rate_is_not_accepted_and_stops_the_cell(cell, cell_rate, recorded):
    # exit 0 and a matching verdict, but the capture is not at the cell's rate: acceptance follows the rate
    run = fake_run([(0, capture(replay(True), recorded)), (0, capture(replay(True), cell_rate))])
    command = ["replay"] if cell_rate == 25 else ["replay", "--frames-fps", str(cell_rate)]
    code, summary = run_cell(command, cell, run=run, sleep=lambda _s: None)
    assert code == 4 and len(run.calls) == 1 and summary["accepted_launch"] is None
    assert f"records a capture at {recorded} fps, the cell's rate is {cell_rate}" in summary["launches"][0]["error"]
    assert not replay_launches.accepted(0, capture(replay(True), recorded), cell_rate)
    assert replay_launches.accepted(0, capture(replay(True), cell_rate), cell_rate)


def test_a_mismatching_launch_at_another_rate_also_stops_the_cell(cell):
    run = fake_run([(3, capture(replay(False), 25)), (0, capture(replay(True), 10))])
    code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None, frames_fps=10)
    assert code == 4 and len(run.calls) == 1 and "capture at 25 fps" in summary["launches"][0]["error"]


def test_resume_keeps_the_rate_of_the_launches_it_continues(cell):
    first = fake_run([(3, capture(replay(False), 10))] * 2)
    run_cell(["replay"], cell, max_launches=2, run=first, sleep=lambda _s: None, frames_fps=10)
    again = fake_run([(0, capture(replay(True), 25))])
    with pytest.raises(replay_launches.LaunchesRefused, match="captured at 10 fps, not 25"):
        run_cell(["replay"], cell, resume=True, run=again, sleep=lambda _s: None)
    assert again.calls == []
    run = fake_run([(0, capture(replay(True), 10))])
    code, summary = run_cell(["replay"], cell, resume=True, run=run, sleep=lambda _s: None, frames_fps=10)
    assert code == 0 and summary["accepted_launch"] == 3
    assert run.calls[0][-4:] == ["--frames-fps", "10", "--out", str(cell / "launch-3")]


def test_resume_of_a_cell_made_without_the_flag_is_a_25_fps_cell(cell):
    run_cell(["replay"], cell, max_launches=1, run=fake_run([(3, replay(False))]), sleep=lambda _s: None)
    with pytest.raises(replay_launches.LaunchesRefused, match="captured at 25 fps, not 10"):
        run_cell(["replay"], cell, resume=True, run=fake_run([]), sleep=lambda _s: None, frames_fps=10)


def test_main_passes_the_flag_through_and_refuses_other_rates(cell, monkeypatch, capsys):
    seen = {}

    def fake_run_cell(command, cell_out, **kwargs):
        seen.update(command=command, **kwargs)
        return 0, {"launches_used": 1, "accepted_launch": 1}

    monkeypatch.setattr(replay_launches, "run_cell", fake_run_cell)
    assert replay_launches.main(["--cell-out", str(cell), "--frames-fps", "10", "--", "replay", "--seed", "1"]) == 0
    assert seen["frames_fps"] == 10 and seen["command"] == ["replay", "--seed", "1"]
    assert replay_launches.main(["--cell-out", str(cell), "--", "replay"]) == 0
    assert seen["frames_fps"] is None  # the default: the command is passed as it is
    for bad in ("3", "20", "60"):
        with pytest.raises(SystemExit) as exc:
            replay_launches.main(["--cell-out", str(cell), "--frames-fps", bad, "--", "replay"])
        assert exc.value.code == 2
    assert "--frames-fps must be one of 5, 10, 25, 50" in capsys.readouterr().err


def test_main_returns_2_for_a_conflicting_rate(cell, capsys):
    code = replay_launches.main(["--cell-out", str(cell), "--frames-fps", "10", "--", "replay", "--frames-fps", "25"])
    assert code == 2 and "disagree" in capsys.readouterr().err


def test_help_documents_the_rate_and_every_exit_code(capsys):
    with pytest.raises(SystemExit):
        replay_launches.main(["--help"])
    text = capsys.readouterr().out
    assert "--frames-fps {5,10,25,50}" in text and "Exit codes:" in text
    for code in ("  0  accepted", "  3  every launch mismatched", "  4  the launches ended", "  2  refused"):
        assert code in text


# --- launch times: started_at / ended_at on every row (V3a) ------------------------------------

SYDNEY = timezone(timedelta(hours=11))


def stepping_clock(start):
    """A wall clock that moves 90 s on every reading."""
    moment = [start - timedelta(seconds=90)]

    def now():
        moment[0] += timedelta(seconds=90)
        return moment[0]

    return now


def test_every_row_has_started_at_and_ended_at_in_local_time_with_an_offset(cell):
    run = fake_run([(3, replay(False)), (0, replay(True))])
    clock = stepping_clock(datetime(2026, 11, 5, 14, 0, 0, tzinfo=SYDNEY))
    _code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None, wall_clock=clock)
    rows = json.loads((cell / "launches.json").read_text())["launches"]
    assert rows == summary["launches"]
    assert [(r["started_at"], r["ended_at"]) for r in rows] == [
        ("2026-11-05T14:00:00+11:00", "2026-11-05T14:01:30+11:00"),
        ("2026-11-05T14:03:00+11:00", "2026-11-05T14:04:30+11:00"),
    ]


def test_the_real_clock_gives_an_iso_time_with_the_local_offset(cell):
    before = datetime.now().astimezone().replace(microsecond=0)
    _code, summary = run_cell(["replay"], cell, run=fake_run([(0, replay(True))]), sleep=lambda _s: None)
    after = datetime.now().astimezone()
    row = summary["launches"][0]
    started, ended = datetime.fromisoformat(row["started_at"]), datetime.fromisoformat(row["ended_at"])
    assert started.utcoffset() == before.utcoffset() and before <= started <= ended <= after


def test_a_wait_for_the_worker_is_not_a_launch_and_the_row_times_the_launch_that_ran(cell):
    clock = stepping_clock(datetime(2026, 11, 5, 14, 0, 0, tzinfo=SYDNEY))
    run = fake_run([(2, None), (0, replay(True))])
    _code, summary = run_cell(["replay"], cell, run=run, sleep=lambda _s: None, wall_clock=clock)
    # the refused attempt read the clock twice (14:00:00, 14:01:30); the launch that ran, 14:03:00 / 14:04:30
    assert [(r["started_at"], r["ended_at"]) for r in summary["launches"]] == [
        ("2026-11-05T14:03:00+11:00", "2026-11-05T14:04:30+11:00")
    ]


def test_resume_appends_rows_with_times_and_leaves_an_older_cells_rows_as_they_are(cell):
    run_cell(["replay"], cell, max_launches=2, run=fake_run([(3, replay(False))] * 2), sleep=lambda _s: None)
    path = cell / "launches.json"
    old = json.loads(path.read_text())
    for row in old["launches"]:  # a cell recorded before V3a: no time fields
        del row["started_at"], row["ended_at"]
    path.write_text(json.dumps(old))
    code, summary = run_cell(["replay"], cell, resume=True, run=fake_run([(0, replay(True))]), sleep=lambda _s: None)
    assert code == 0 and summary["launches"][:2] == old["launches"]
    assert all("started_at" not in r for r in summary["launches"][:2])
    assert {"started_at", "ended_at"} <= set(summary["launches"][2])


def test_launch_summary_adds_the_times_only_when_given():
    bare = replay_launches.launch_summary(1, 0, replay(True), 12.34)
    assert "started_at" not in bare and "ended_at" not in bare
    timed = replay_launches.launch_summary(1, 0, replay(True), 12.34, started_at="a", ended_at="b")
    assert {k: v for k, v in timed.items() if k not in ("started_at", "ended_at")} == bare
    assert (timed["started_at"], timed["ended_at"]) == ("a", "b")
