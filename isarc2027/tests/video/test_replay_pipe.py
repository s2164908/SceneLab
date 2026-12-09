"""replay_pipe: the stored hard gate H against the replay's (Review Focus 1), the read-only pilot
database query (R3), the candidate definitions, and the CLI's refusals.

The pure parts run in the video venv. The database tests need the pipe worktree's environment
(psycopg) and ``DATABASE_URL``:

    set -a; . ~/Dev/projects/SceneLab/.env; set +a
    uv run --project ~/Dev/projects/SceneLab-video/pipe python -m pytest tests/video/test_replay_pipe.py

They only read: every connection is opened read only, and the read-only test shows a write through
the same path fails.
"""

import copy
import json
import os
import shutil
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from video import preflight, replay_pipe
from video.replay_common import EXIT_REFUSED, Refused
from video.replay_pipe import (
    frame_args,
    h_matches,
    load_pilot_spec,
    main,
    select_candidate,
    stored_gate,
)

RUN_A = "b4ac7551-76f2-4ccb-983d-82cc23dcf2bf"  # block 2, condition A, FAILED (V), one candidate
RUN_D = "c73196cc-35a0-4df6-97d1-6a5a1f98dc2d"  # block 2, condition D, ACCEPTED, 12 candidates
A_FINAL = "954c4883-3a5f-4874-a844-57ca33759bb6"
D_WINNER = "18fb9f40-361a-470e-a2d9-f18f9690bb4d"
D_ROOT = "e7da9314-e5c2-4ff9-a238-1caa359c6add"
CHECK_IDS = (
    "compile_ok",
    "missing_script_count",
    "required_objects_present",
    "editmode_tests_passed",
    "playmode_tests_passed",
    "pipe_length_m",
    "robot_max_z_m",
    "goal_reached_time_s",
    "wall_contact_count",
    "max_wall_penetration_m",
    "min_envelope_clearance_m",
    "unhandled_exception_count",
    "fixed_timestep_s",
    "evidence_complete",
)


def gate(passed=True, **flipped):
    checks = {check: True for check in CHECK_IDS}
    checks.update(flipped)
    return {"passed": passed, "checks": checks}


# --- h_matches (Review Focus 1) -------------------------------------------------------------


def test_h_matches_detects_gate_change():
    stored = gate()
    assert h_matches(stored, copy.deepcopy(stored))
    assert not h_matches(stored, gate(passed=False))  # H passed, the replay failed it
    assert not h_matches(gate(passed=False), stored)  # and the other way round
    # The same overall verdict is not enough: every check's pass/fail must agree.
    assert not h_matches(stored, gate(wall_contact_count=False))
    failed_by_contact = gate(passed=False, wall_contact_count=False)
    failed_by_goal = gate(passed=False, goal_reached_time_s=False)
    assert h_matches(failed_by_contact, copy.deepcopy(failed_by_contact))
    assert not h_matches(failed_by_contact, failed_by_goal)
    missing = gate()
    del missing["checks"]["evidence_complete"]
    assert not h_matches(stored, missing)  # a check the replay did not evaluate
    extra = gate()
    extra["checks"]["frames_captured"] = True
    assert not h_matches(stored, extra)
    assert not h_matches(stored, {"passed": None, "checks": stored["checks"]})  # no verdict
    assert not h_matches(stored, {"passed": 1, "checks": stored["checks"]})  # not a bool
    assert not h_matches(stored, {"passed": True, "checks": None})  # no checks to compare
    # A record that holds only pass/fail is compared on pass/fail.
    assert h_matches({"passed": True, "checks": None}, stored)
    assert not h_matches({"passed": True, "checks": None}, gate(passed=False))
    assert not h_matches(None, stored)


# --- the stored H of a candidate and seed (from the record, never recomputed) ---------------


def spec_record(*, status="ACCEPTED", all_h=True, terminal=None, jobs=None, hard="pass"):
    return {
        "run": {
            "id": RUN_D,
            "status": status,
            "replay_json": {"all_h_passed": all_h, "seeds": [11, 22, 33]},
            "terminal_reason": terminal,
        },
        "candidate": {"id": D_WINNER, "hard_gate_status": hard},
        "jobs": jobs
        if jobs is not None
        else [
            job("reference", 33, "j-ref"),
            job("final_replay", 11, "j-11"),
            job("final_replay", 22, "j-22"),
            job("final_replay", 33, "j-33"),
        ],
    }


def job(kind, seed, job_id, status="SUCCEEDED", manifest=True):
    return {
        "id": job_id,
        "kind": kind,
        "seed": seed,
        "status": status,
        "manifest_sha256": "ab" * 32 if manifest else None,
        "manifest_json": {"seed": seed} if manifest else None,
    }


def test_stored_gate_prefers_the_final_replay_record_of_that_seed():
    record = stored_gate(spec_record(), 33)
    assert record["passed"] is True
    assert record["source"] == "final_replay" and record["job_id"] == "j-33"
    assert "all_h_passed" in record["basis"]
    assert record["checks"] is None  # filled from the stored evidence later, never from a replay
    failed = spec_record(all_h=False, terminal="seed 33: hard gates failed; seed 11: frozen V")
    assert stored_gate(failed, 33)["passed"] is False
    did_not_run = spec_record(
        all_h=False, jobs=[job("final_replay", 33, "j-33", status="FAILED", manifest=False)]
    )
    assert stored_gate(did_not_run, 33)["passed"] is False


def test_stored_gate_falls_back_to_the_reference_job_and_refuses_what_the_record_does_not_say():
    root = spec_record(jobs=[job("reference", 33, "j-ref")])
    record = stored_gate(root, 33)
    assert record["passed"] is True and record["source"] == "reference"
    assert "hard_gate_status" in record["basis"]
    assert (
        stored_gate(spec_record(jobs=[job("reference", 33, "j")], hard="fail"), 33)["passed"]
        is False
    )
    with pytest.raises(Refused, match="no stored H"):
        stored_gate(root, 11)  # this candidate never ran at seed 11
    with pytest.raises(Refused):
        stored_gate(spec_record(jobs=[job("reference", 33, "j")], hard="unknown"), 33)
    with pytest.raises(Refused):  # H not passed for all seeds, and the reason does not name 33
        stored_gate(spec_record(all_h=False, terminal="seed 11: hard gates failed"), 33)
    with pytest.raises(Refused):  # two records for one seed
        stored_gate(
            spec_record(jobs=[job("final_replay", 33, "a"), job("final_replay", 33, "b")]), 33
        )


# --- which candidate: final, winner, root (from the schema) ---------------------------------


def rows(*, status="ACCEPTED", winner=D_WINNER, finals=(D_WINNER,), selected=D_WINNER):
    candidates = [
        {"id": D_ROOT, "parent_id": None, "root_id": D_ROOT, "round": 0},
        {"id": D_WINNER, "parent_id": D_ROOT, "root_id": D_ROOT, "round": 1},
        {"id": "child", "parent_id": D_WINNER, "root_id": D_ROOT, "round": 2},
        {"id": "other", "parent_id": None, "root_id": "other", "round": 0},
    ]
    return {
        "run": {
            "id": RUN_D,
            "status": status,
            "winner_id": winner,
            "result_json": {"selected_candidate_id": selected} if selected else None,
        },
        "candidates": candidates,
        "final_replay_candidates": list(finals),
    }


def test_select_candidate_final_winner_root():
    final, lineage = select_candidate(rows(), "final")
    assert final == D_WINNER and lineage == [D_ROOT, D_WINNER]
    assert select_candidate(rows(), "winner") == (D_WINNER, [D_ROOT, D_WINNER])
    assert select_candidate(rows(), "root") == (D_ROOT, [D_ROOT])
    failed = rows(status="FAILED", selected=None)  # condition A: a best-effort final, no winner
    assert select_candidate(failed, "final")[0] == D_WINNER
    with pytest.raises(Refused, match="not ACCEPTED"):
        select_candidate(failed, "winner")
    with pytest.raises(Refused):
        select_candidate(rows(finals=()), "final")  # no final replay
    with pytest.raises(Refused):
        select_candidate(rows(finals=(D_WINNER, "child")), "final")  # two finals
    with pytest.raises(Refused):
        select_candidate(rows(winner="child"), "final")  # the record contradicts itself
    with pytest.raises(Refused):
        select_candidate(rows(), "best")


# --- frame arguments ------------------------------------------------------------------------


def test_frame_args_are_the_three_unity_flags_and_check_fps_and_size(tmp_path):
    assert frame_args(tmp_path / "chase", 25, (1280, 720)) == [
        "-sceneLabFramesDir",
        str(tmp_path / "chase"),
        "-sceneLabFramesFps",
        "25",
        "-sceneLabFramesSize",
        "1280x720",
    ]
    for fps in (0, 3, 7, 100):
        with pytest.raises(ValueError, match="divide 50"):
            frame_args(tmp_path, fps, (1280, 720))
    for size in ((1281, 720), (8, 8), (4000, 720)):
        with pytest.raises(ValueError):
            frame_args(tmp_path, 25, size)
    with pytest.raises(ValueError, match="absolute"):
        frame_args("relative/chase", 25, (1280, 720))
    with pytest.raises(ValueError, match="/data"):
        frame_args("/data/scenelab-tmp/chase", 25, (1280, 720))


# --- the CLI's refusals before any launch ---------------------------------------------------

TABLE = "| start | end | task | lane |\n|---|---|---|---|\n"


def window_row(start, end, lane):
    stamp = preflight.calendar_stamp
    return f"| {stamp(start)} | {stamp(end)} | counted run | {lane} |\n"


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "video"
    (r / "raw").mkdir(parents=True)
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(r))
    return r


@pytest.fixture
def calendar(tmp_path, monkeypatch):
    path = tmp_path / "worker-calendar.md"
    now = datetime.now().astimezone()
    path.write_text(
        TABLE + window_row(now - timedelta(hours=1), now + timedelta(hours=3), "video"), "utf-8"
    )
    monkeypatch.setattr(replay_pipe, "CALENDAR_PATH", str(path))
    return path


@pytest.fixture
def no_worker(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("the CLI must refuse before the database and the worker")

    for name in ("load_pilot_spec", "_worker_lock", "_run_executor", "_running_s31_units"):
        monkeypatch.setattr(replay_pipe, name, forbidden)


def cli(out, *extra, which="winner", seed=33, run=RUN_D):
    return main(["--run", run, "--which", which, "--seed", str(seed), "--out", str(out), *extra])


def test_cli_refuses_bad_output_paths_before_the_database(root, calendar, no_worker, tmp_path):
    assert cli(tmp_path / "elsewhere") == EXIT_REFUSED == 2
    assert cli("/data/scenelab-isarc27/video/raw/pipe") == 2
    assert cli(root / "clips" / "pipe") == 2  # raw frames go under raw/
    full = root / "raw" / "full"
    full.mkdir()
    (full / "replay.json").write_text("{}", encoding="utf-8")
    assert cli(full) == 2
    assert cli(root / "raw" / "x", "--frames-size", "960x540") == 2  # no --frames-size-reason


def test_cli_refuses_a_reserved_window_or_no_video_row(root, calendar, no_worker, capsys):
    now = datetime.now().astimezone()
    calendar.write_text(TABLE, encoding="utf-8")
    assert cli(root / "raw" / "x") == 2
    assert "no current video-lane row" in capsys.readouterr().err
    calendar.write_text(
        TABLE
        + window_row(now - timedelta(minutes=5), now + timedelta(hours=1), "video")
        + window_row(now + timedelta(minutes=3), now + timedelta(hours=2), "Lane E"),
        encoding="utf-8",
    )
    assert cli(root / "raw" / "x", "--lookahead-s", "600") == 2
    assert "overlaps" in capsys.readouterr().err
    assert not (root / "raw" / "x").exists()


@pytest.mark.parametrize("value", ["-1", "nan", "inf"])
def test_cli_refuses_a_negative_or_non_finite_lookahead(root, calendar, no_worker, value):
    with pytest.raises(SystemExit) as exited:
        cli(root / "raw" / "x", "--lookahead-s", value)
    assert exited.value.code == 2


def test_cli_refuses_a_bad_which_or_seed(root, calendar, no_worker):
    with pytest.raises(SystemExit) as exited:
        cli(root / "raw" / "x", which="best")
    assert exited.value.code == 2
    assert cli(root / "raw" / "x", run="not-a-uuid") == 2


# --- the pilot database (read only; needs the pipe env and DATABASE_URL) --------------------


def database_or_skip():
    psycopg = pytest.importorskip("psycopg")
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set (load ~/Dev/projects/SceneLab/.env for this test)")
    return psycopg


def test_load_pilot_spec_query_is_read_only():
    """The connection load_pilot_spec reads through cannot write: its session is read only, and a
    write attempted on that very connection is rejected by the server before load_pilot_spec runs
    its queries on it."""
    psycopg = database_or_skip()
    opened = []

    def spying_connect():
        connection = replay_pipe.pilot_connection()
        assert connection.read_only is True
        with connection.cursor() as cursor:
            cursor.execute("SHOW default_transaction_read_only")
            assert cursor.fetchone()[0] == "on"
        connection.rollback()
        for write in (
            # Both are harmless even if a server accepted them: no row matches, a temp table
            # disappears with the session.
            "UPDATE runs SET revision = revision WHERE false",
            "CREATE TEMP TABLE isarc27_video_read_only_probe (x int)",
        ):
            with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                connection.execute(write)
            connection.rollback()
        opened.append(connection)
        return connection

    spec = load_pilot_spec(RUN_D, "winner", connect=spying_connect)
    assert len(opened) == 1 and opened[0].closed
    assert spec["query"]["transaction_read_only"] == "on"
    assert spec["candidate"]["id"] == D_WINNER and spec["run"]["condition"] == "D"
    with (
        pytest.raises(psycopg.errors.ReadOnlySqlTransaction),  # the default path, too
        replay_pipe.pilot_connection() as connection,
    ):
        connection.execute("UPDATE runs SET revision = revision WHERE false")


def test_load_pilot_spec_finds_block_2s_candidates_and_their_stored_h():
    database_or_skip()
    winner = load_pilot_spec(RUN_D, "winner")
    assert winner["candidate"]["id"] == D_WINNER
    assert winner["lineage"] == [D_ROOT, D_WINNER]
    assert winner["run"]["status"] == "ACCEPTED" and winner["run"]["request_seed"] == 33
    assert winner["spec"]["schema_version"]  # the candidate's SceneSpec, as stored
    record = stored_gate(winner, 33)
    assert record["passed"] is True and record["source"] == "final_replay"
    root = load_pilot_spec(RUN_D, "root")
    assert root["candidate"]["id"] == D_ROOT and root["candidate"]["parent_id"] is None
    assert stored_gate(root, 33)["source"] == "reference"
    final = load_pilot_spec(RUN_A, "final")
    assert final["candidate"]["id"] == A_FINAL and final["run"]["status"] == "FAILED"
    assert stored_gate(final, 33)["passed"] is True  # H passed; V failed (quoted, not re-checked)
    assert {row["seed"]: row["status"] for row in final["visual_gates"]} == {
        11: "abstain",
        22: "abstain",
        33: "abstain",
    }
    with pytest.raises(Refused, match="not ACCEPTED"):
        load_pilot_spec(RUN_A, "winner")
    json.dumps(winner)  # JSON-safe: it goes into replay.json


# --- the replay itself, with the Unity launch faked (pipe env + database) -------------------


@contextmanager
def fake_lock(events):
    class Hold:
        rc = 0
        waited_s = 0.0

    hold = Hold()
    events.append("lock")
    yield hold
    events.append(("release", hold.rc))


PNG_1280x720 = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000500000002d0")
REAL_RUN_EXECUTOR = replay_pipe._run_executor
REAL_REPLAY_GATE_OF = replay_pipe.replay_gate_of
REAL_RUN_FRAME_TESTS_STAGE = replay_pipe._run_frame_tests_stage


def write_unity_output(playmode_args, out_dir, stored, state):
    """What the fake Unity writes: 750 frame headers where -sceneLabFramesDir says (unless
    ``state["frames"]`` is false), and the stored run's telemetry and PlayMode XML (or the
    state's replacements) in the evidence directory, as an identical replay would."""
    if state.get("frames", True):
        frames = playmode_args[playmode_args.index("-sceneLabFramesDir") + 1]
        os.makedirs(frames)
        for index in range(750):
            with open(os.path.join(frames, f"frame_{index:06d}.png"), "wb") as handle:
                handle.write(PNG_1280x720)
        with open(os.path.join(frames, "frames.json"), "w", encoding="utf-8") as handle:
            json.dump({"fps": 25, "count": 750, "width": 1280, "height": 720}, handle)
    out_dir.mkdir(parents=True)
    (out_dir / "telemetry.csv").write_bytes(state.get("telemetry") or stored["telemetry"])
    (out_dir / "playmode.xml").write_bytes(state.get("xml") or stored["playmode_xml"])


def fake_outcome(out_dir, state):
    from scenelab.workers.unity_executor import UnityExecutionOutcome

    return UnityExecutionOutcome(
        manifest=None,
        elapsed_s=1.0,
        capture_valid=True,
        stages=state.get("stages", []),
        output_dir=out_dir,
        error_code=state.get("error_code"),
    )


@pytest.fixture
def saved_environ():
    """The real launch seams scrub os.environ; give the next test its environment back."""
    saved = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(saved)


@pytest.fixture
def worker_faked(monkeypatch, tmp_path, saved_environ):  # _launch scrubs os.environ: restore it
    """The pilot database and scenelab are real; the worker lock, the unit query and Unity are not.

    ``state["gate"]`` is the replay's H (``"real"``: the real ``replay_gate_of``); ``state["raise"]``
    an exception the launch raises; ``frames``/``telemetry``/``xml``/``stages`` shape the fake output.
    """
    database_or_skip()
    pytest.importorskip("scenelab")
    events = []
    settings = replay_pipe.pipe_settings()
    settings["frames_staging_root"] = tmp_path / "var" / "frames"
    monkeypatch.setattr(replay_pipe, "pipe_settings", lambda: dict(settings))
    monkeypatch.setattr(replay_pipe, "_worker_lock", lambda purpose: fake_lock(events))
    monkeypatch.setattr(replay_pipe, "_running_s31_units", list)
    state = {"gate": None, "raise": None, "playmode_args": None}

    def fake_executor(settings, playmode_args, job, spec, episode, out_dir, store, stored):
        state["playmode_args"] = list(playmode_args)
        if state["raise"] is not None:
            raise state["raise"]
        write_unity_output(playmode_args, out_dir, stored, state)
        return fake_outcome(out_dir, state)

    def gate_of(*args, **kwargs):
        if state["gate"] == "real":
            return REAL_REPLAY_GATE_OF(*args, **kwargs)
        return state["gate"]

    monkeypatch.setattr(replay_pipe, "_run_executor", fake_executor)
    monkeypatch.setattr(replay_pipe, "replay_gate_of", gate_of)
    return events, state


def test_replay_exit_0_when_h_and_the_frames_match(root, calendar, worker_faked):
    events, state = worker_faked
    state["gate"] = gate()
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 0
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["exit_code"] == 0 and replay["h_matches"] is True
    assert replay["stored_gate"]["passed"] is True
    assert replay["stored_gate"]["source"] == "final_replay"
    # The stored checks come from the stored evidence, re-evaluated by the pilot's own code.
    assert set(replay["stored_gate"]["checks"]) == set(CHECK_IDS)
    assert replay["frames"]["ok"] and replay["frames"]["episodes"]["chase"]["files"] == 750
    assert replay["frames_capture"]["staging"]["verified"]
    assert replay["telemetry"]["identical_without_frame_ms"] is True
    assert replay["playmode_tests"]["same_as_counted"] is True
    assert events == ["lock", ("release", 0)]
    args = state["playmode_args"]
    assert args[args.index("-sceneLabFramesFps") + 1] == "25"
    assert args[args.index("-sceneLabFramesSize") + 1] == "1280x720"
    names = args[args.index("-testFilter") + 1].split(";")
    assert len(names) == 7 and all(n.startswith("^SceneLab\\.PlayModeTests\\.") for n in names)
    assert (out / "frames" / "chase" / "frame_000749.png").is_file()


def test_replay_exit_3_when_the_replay_changes_h(root, calendar, worker_faked):
    _events, state = worker_faked
    state["gate"] = gate(passed=False, wall_contact_count=False)
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 3
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["h_matches"] is False and replay["replay_gate"]["passed"] is False
    assert replay["mismatch_kind"] == "h_changed"  # frames complete, no capture failure


def test_replay_exit_4_and_replay_json_when_unity_times_out(root, calendar, worker_faked):
    from scenelab.contracts.errors import ErrorCode
    from scenelab.workers.unity_executor import UnityExecutionError

    _events, state = worker_faked
    state["raise"] = UnityExecutionError("a Unity stage exceeded", code=ErrorCode.UNITY_TIMEOUT)
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 4
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["replay_gate"] is None and "UNITY_TIMEOUT" in replay["infra_error"]


def test_replay_rechecks_the_calendar_after_taking_the_lock(
    root, calendar, worker_faked, monkeypatch
):
    events, _state = worker_faked
    now = datetime.now().astimezone()

    @contextmanager
    def lock_then_pm_registers(purpose):
        with calendar.open("a", encoding="utf-8") as handle:
            handle.write(window_row(now - timedelta(minutes=5), now + timedelta(hours=2), "Lane C"))
        with fake_lock(events) as hold:
            yield hold

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Unity must not start inside a reserved window")

    monkeypatch.setattr(replay_pipe, "_worker_lock", lock_then_pm_registers)
    monkeypatch.setattr(replay_pipe, "_run_executor", forbidden)
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 2
    assert events == ["lock", ("release", 2)]
    assert not (out / "replay.json").exists()


def test_dry_run_prints_the_job_without_the_worker(
    root, calendar, worker_faked, monkeypatch, capsys
):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("a dry run takes no lock and launches nothing")

    monkeypatch.setattr(replay_pipe, "_worker_lock", forbidden)
    monkeypatch.setattr(replay_pipe, "_run_executor", forbidden)
    out = root / "raw" / "pipe_a_vs_d" / "dry"
    assert cli(out, "--dry-run") == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["candidate"] == D_WINNER and printed["seed"] == 33
    assert printed["episode_matches_stored"] is True
    assert printed["spec_sha256"] == printed["stored_manifest_spec_sha256"]
    assert printed["stored_gate"]["passed"] is True
    assert not out.exists()


# --- fix round 1: the env scrub (R17), exit 4 after a launch, triage, warnings, frame tests --


def test_mismatch_kind_tells_an_h_change_from_a_stage_or_capture_failure():
    from video.replay_pipe import mismatch_kind

    passed = {"cases": [{"name": "A", "result": "Passed", "message": None, "stack_trace": None}]}
    capture = {
        "cases": [
            {
                "name": "SceneLab.PlayModeTests.EvidenceCaptureTests.CaptureNineFrames",
                "result": "Failed",
                "message": "System.IO.IOException : frame capture failed: disk full",
                "stack_trace": "at SceneLab.FrameSequenceCapture.AfterStep (System.Int32 step)",
            }
        ]
    }
    ok, bad = {"ok": True}, {"ok": False}
    no_manifest = {"passed": False, "checks": None}
    changed = gate(passed=False, wall_contact_count=False)
    assert mismatch_kind(True, changed, passed, ok) is None
    assert mismatch_kind(False, changed, passed, ok) == "h_changed"
    assert mismatch_kind(False, no_manifest, passed, ok) == "stage_failed_no_manifest"
    assert mismatch_kind(False, no_manifest, capture, bad) == "capture_failure"
    assert mismatch_kind(False, changed, capture, ok) == "capture_failure"
    assert mismatch_kind(False, changed, passed, bad) == "capture_failure"  # frames incomplete
    assert mismatch_kind(False, changed, None, ok) == "h_changed"


def snapshot():
    """The environment a child would inherit now: its names, DISPLAY and XAUTHORITY only (never
    the other values, so a failing assertion cannot print a secret)."""
    return set(os.environ), os.environ.get("DISPLAY"), os.environ.get("XAUTHORITY", "")


def test_the_unity_executor_never_sees_a_credential(
    root, calendar, worker_faked, monkeypatch, saved_environ, planted_secrets_but_the_database_url
):
    """R17: the real _run_executor seam scrubs the environment before the first launch (the
    executor's own runtime verification starts `Unity -version` in its constructor)."""
    from scenelab.workers import unity_executor

    names = set(planted_secrets_but_the_database_url)  # DATABASE_URL: the real one, still in env
    _events, state = worker_faked
    state["gate"] = gate()
    seen = {}

    class FakeExecutor:
        def __init__(self, runtime_lock_path, *, var_root, playmode_args):
            seen["constructed"] = snapshot()
            self.playmode_args = playmode_args

        def execute(self, job, spec, episode, out_dir, *, store, worker_id):
            seen["executed"] = snapshot()
            write_unity_output(list(self.playmode_args), out_dir, state["stored"], state)
            return fake_outcome(out_dir, state)

    real_prepare = replay_pipe.prepare

    def keep_stored(*args, **kwargs):
        plan = real_prepare(*args, **kwargs)
        state["stored"] = plan["stored"]
        return plan

    monkeypatch.setattr(replay_pipe, "prepare", keep_stored)
    monkeypatch.setattr(replay_pipe, "_run_executor", REAL_RUN_EXECUTOR)
    monkeypatch.setattr(unity_executor, "UnityExecutor", FakeExecutor)
    out = root / "raw" / "pipe_a_vs_d" / "scrub"
    assert cli(out) == 0
    for moment in ("constructed", "executed"):
        child, display, xauthority = seen[moment]
        leaked = sorted(names & child)
        assert not leaked, moment
        assert display == ":2" and xauthority.endswith("/.Xauthority")
        assert {"PATH", "HOME"} <= child
    dropped = json.loads((out / "replay.json").read_text())["executor"]["dropped_env"]
    assert names <= set(dropped)


def test_the_frame_tests_launch_never_sees_a_credential(
    monkeypatch, tmp_path, saved_environ, planted_secrets
):
    pytest.importorskip("scenelab")
    from scenelab.workers import unity_cli

    names = set(planted_secrets)
    seen = {}
    workspace = unity_cli.Workspace(
        root=tmp_path / "ws",
        spec_path=tmp_path / "ws" / "in" / "spec.json",
        episode_path=tmp_path / "ws" / "in" / "episode.json",
        out=tmp_path / "ws" / "out",
    )
    monkeypatch.setattr(unity_cli, "prepare_workspace", lambda *a, **k: workspace)

    def run_stage(lock, ws, stage, args, *, timeout_s, cancel_check=None):
        seen["launch"] = snapshot()
        return unity_cli.StageResult(stage=stage, exit_code=0, log_path=ws.out / "x.log")

    monkeypatch.setattr(unity_cli, "run_stage", run_stage)
    scene, episode = pipe20()
    stage = REAL_RUN_FRAME_TESTS_STAGE(replay_pipe.pipe_settings(), scene, episode)
    assert stage["exit_code"] == 0
    child, display, _xauthority = seen["launch"]
    leaked = sorted(names & child)
    assert not leaked
    assert display == ":2" and {"PATH", "HOME"} <= child
    assert names <= set(stage["dropped_env"])


def test_a_non_json_value_after_the_launch_is_exit_4_with_a_minimal_replay_json(
    root, calendar, worker_faked, capsys
):
    _events, state = worker_faked
    state["gate"] = gate()
    state["stages"] = [{"stage": "build", "exit_code": 0, "note": object()}]  # not JSON
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 4
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["exit_code"] == 4 and replay["minimal"] is True
    assert "TypeError" in replay["replay_json_error"]
    assert replay["h_matches"] is True  # what was known is kept
    assert "INCOMPLETE" in capsys.readouterr().err


def test_a_failing_replay_json_write_is_exit_4_not_refused(
    root, calendar, worker_faked, monkeypatch, capsys
):
    _events, state = worker_faked
    state["gate"] = gate()

    def failing_write(path, value):
        raise OSError("simulated: the HDD went away")

    monkeypatch.setattr(replay_pipe, "write_json", failing_write)
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 4
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["exit_code"] == 4 and "simulated" in replay["replay_json_error"]
    assert "refused" not in capsys.readouterr().err


def xml(cases):
    """A Unity Test Framework result file with these (name, result, message, stack) cases."""
    body = []
    for name, result, message, stack in cases:
        failure = ""
        if message is not None:
            failure = (
                f"<failure><message><![CDATA[{message}]]></message>"
                f"<stack-trace><![CDATA[{stack or ''}]]></stack-trace></failure>"
            )
        body.append(
            f'<test-case fullname="{name}" result="{result}" duration="0.1">{failure}</test-case>'
        )
    failed = sum(1 for _n, result, _m, _s in cases if result != "Passed")
    return (
        f'<?xml version="1.0" encoding="utf-8"?><test-run total="{len(cases)}" failed="{failed}" '
        f'skipped="0" result="{"Failed" if failed else "Passed"}">' + "".join(body) + "</test-run>"
    ).encode("utf-8")


COUNTED_TESTS = [
    "SceneLab.PlayModeTests.EvidenceCaptureTests.CaptureNineFrames",
    "SceneLab.PlayModeTests.RobotNavigationTests.ClearanceAtLeast5cm",
    "SceneLab.PlayModeTests.RobotNavigationTests.NoPipeWallContacts",
    "SceneLab.PlayModeTests.RobotNavigationTests.PenetrationAtMost1cm",
    "SceneLab.PlayModeTests.RobotNavigationTests.ReachesGoalWithin30s",
    "SceneLab.PlayModeTests.RobotNavigationTests.TelemetryHas1501Rows",
    "SceneLab.PlayModeTests.RuntimeSmokeTests.PlayMode_Smoke",
]


def test_a_capture_failure_without_a_manifest_is_exit_3_triaged_as_capture_failure(
    root, calendar, worker_faked
):
    """The real replay_gate_of's no-manifest branch, with the test messages and stage codes kept."""
    from scenelab.contracts.errors import ErrorCode

    _events, state = worker_faked
    state["gate"] = "real"
    state["frames"] = False  # the capture threw before frames.json
    state["error_code"] = ErrorCode.UNITY_TEST_FAILURE
    state["stages"] = [
        {"stage": "build", "exit_code": 0},
        {"stage": "editmode", "exit_code": 0},
        {"stage": "playmode", "exit_code": 2},
    ]
    message = "System.IO.IOException : frame capture failed: simulated"
    stack = "at SceneLab.FrameSequenceCapture.AfterStep (System.Int32 step) [0x00010]"
    state["xml"] = xml(
        [(COUNTED_TESTS[0], "Failed", message, stack)]
        + [(name, "Passed", None, None) for name in COUNTED_TESTS[1:]]
    )
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 3
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["replay_gate"]["passed"] is False and replay["replay_gate"]["checks"] is None
    assert replay["replay_gate"]["error_code"] == "UNITY_TEST_FAILURE"
    assert replay["h_matches"] is False and replay["mismatch_kind"] == "capture_failure"
    assert replay["executor"]["stage_exit_codes"] == {"build": 0, "editmode": 0, "playmode": 2}
    failed = [c for c in replay["playmode_tests"]["cases"] if c["result"] == "Failed"]
    assert failed[0]["message"] == message and "FrameSequenceCapture" in failed[0]["stack_trace"]


def test_a_stage_failure_without_a_manifest_is_triaged_apart(root, calendar, worker_faked):
    from scenelab.contracts.errors import ErrorCode

    _events, state = worker_faked
    state["gate"] = "real"
    state["error_code"] = ErrorCode.UNITY_COMPILE_ERROR
    state["stages"] = [{"stage": "build", "exit_code": 1}]
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 3
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["mismatch_kind"] == "stage_failed_no_manifest"
    assert replay["executor"]["stage_exit_codes"] == {"build": 1}


def test_a_telemetry_difference_is_a_warning_and_the_exit_stays_h_based(
    root, calendar, worker_faked, capsys
):
    _events, state = worker_faked
    state["gate"] = gate()
    state["telemetry"] = b"step,sim_time_s,robot_z,frame_ms\n0,0,1.0,0.01\n1,0.02,1.5,0.01\n"
    out = root / "raw" / "pipe_a_vs_d" / "test"
    assert cli(out) == 0
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    assert replay["telemetry"]["identical_without_frame_ms"] is False
    assert len(replay["warnings"]) == 1 and "telemetry" in replay["warnings"][0]
    assert "warning" in capsys.readouterr().err


# --- run_frame_tests: the exit mapping and the workspace (scenelab only, no database) --------


def pipe20():
    pytest.importorskip("scenelab")
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.scene import validate_scene
    from scenelab.paths import repo_root

    scene = validate_scene(
        json.loads((repo_root() / "fixtures" / "scenes" / "pipe20.json").read_text("utf-8"))
    )
    return scene, make_episode_inputs(scene, EPISODE_V1, 33)


FRAME_TEST_NAMES = list(replay_pipe.FRAME_TESTS)


@pytest.fixture
def frame_tests_faked(monkeypatch, tmp_path, root, calendar):
    pytest.importorskip("scenelab")
    events = []
    monkeypatch.setattr(replay_pipe, "_worker_lock", lambda purpose: fake_lock(events))
    monkeypatch.setattr(replay_pipe, "_running_s31_units", list)
    state = {"xml": None, "exit_code": 0, "error": None}
    workspace_root = tmp_path / "ws"

    def stage(settings, scene, episode):
        out = workspace_root / "out"
        out.mkdir(parents=True, exist_ok=True)
        if state["xml"] is not None:
            (out / "playmode.xml").write_bytes(state["xml"])
        return {
            "workspace": SimpleNamespace(root=workspace_root, out=out),
            "args": [],
            "exit_code": state["exit_code"],
            "error": state["error"],
            "seconds": 1.0,
            "editor": "fake",
            "dropped_env": [],
        }

    monkeypatch.setattr(replay_pipe, "_run_frame_tests_stage", stage)
    scene, _episode = pipe20()
    spec = {
        "run": {"id": RUN_D},
        "which": "winner",
        "candidate": {"id": D_WINNER},
        "spec": json.loads(scene.canonical_json()),
    }
    return spec, state, workspace_root, events


def run_frame_tests(spec, root):
    path = replay_pipe.run_frame_tests(spec, 33, root / "raw" / "pipe_frame_tests" / "t")
    return json.loads(path.read_text(encoding="utf-8"))


def test_run_frame_tests_exit_0_when_both_pass_and_the_workspace_goes(frame_tests_faked, root):
    spec, state, workspace_root, events = frame_tests_faked
    state["xml"] = xml([(name, "Passed", None, None) for name in FRAME_TEST_NAMES])
    report = run_frame_tests(spec, root)
    assert report["exit_code"] == 0 and report["output"]["verified"]
    assert not workspace_root.exists()
    assert events == ["lock", ("release", 0)]


def test_run_frame_tests_exit_1_when_a_test_fails_with_its_message(frame_tests_faked, root):
    spec, state, _workspace_root, _events = frame_tests_faked
    state["exit_code"] = 2
    state["xml"] = xml(
        [
            (FRAME_TEST_NAMES[0], "Failed", "Expected: 750 But was: 749", "at ..."),
            (FRAME_TEST_NAMES[1], "Passed", None, None),
        ]
    )
    report = run_frame_tests(spec, root)
    assert report["exit_code"] == 1
    assert report["tests"][0]["message"] == "Expected: 750 But was: 749"


def test_run_frame_tests_exit_4_without_a_result(frame_tests_faked, root):
    spec, state, _workspace_root, _events = frame_tests_faked
    state["exit_code"], state["error"] = None, "timeout: simulated"
    report = run_frame_tests(spec, root)
    assert report["exit_code"] == 4 and report["launch"]["error"] == "timeout: simulated"
    state["exit_code"], state["error"] = 0, None  # a result without one of the two tests
    state["xml"] = xml([(FRAME_TEST_NAMES[0], "Passed", None, None)])
    other = replay_pipe.run_frame_tests(spec, 33, root / "raw" / "pipe_frame_tests" / "u")
    assert json.loads(other.read_text(encoding="utf-8"))["exit_code"] == 4


def test_run_frame_tests_keeps_the_workspace_when_the_move_is_not_verified(
    frame_tests_faked, root, monkeypatch
):
    spec, state, workspace_root, _events = frame_tests_faked
    state["xml"] = xml([(name, "Passed", None, None) for name in FRAME_TEST_NAMES])

    def unverified(staging, dest, sums):  # a copy that arrived changed: the staging copy stays
        shutil.copytree(staging, dest)
        return {
            "staging_dir": str(staging),
            "verified": False,
            "staging_removed": False,
            "problems": ["simulated: a file arrived changed"],
        }

    monkeypatch.setattr(replay_pipe, "move_frames", unverified)
    report = run_frame_tests(spec, root)
    assert (workspace_root / "out").is_dir()  # the only intact copy is kept
    assert any("kept" in problem for problem in report["problems"])
    assert report["exit_code"] == 4
