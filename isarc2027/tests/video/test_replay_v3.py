"""replay_v3: the replay job (R5), the verdict comparison (Review Focus 1) and the CLI preflight (R1).

``verdicts_match`` and the CLI's refusals are pure Python and run in the video venv. Building a job
uses the old repository's own helpers (``scenelab`` from the rc3 or site worktree), so those tests
skip here and run under ``uv run --project ~/Dev/projects/SceneLab-video/rc3 --frozen python -m pytest``.
"""

import argparse
import copy
import json
import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from video import preflight, replay_v3
from video.replay_v3 import (
    EXIT_REFUSED,
    build_replay_job,
    diff_keys,
    load_stored_job,
    main,
    verdicts_match,
)

CLONE = Path(__file__).resolve().parents[2]
# The first passing C cell of capability 7 in the official matrix order (c07/C/11, R7).
RECORD_PATH = CLONE / "data" / "stage31" / "records" / "s31-d6e72dbdceb187eece8a.json"
JOB_SEED = 1547519201  # executions[0].seed == the stored job's seed (R6)
# A site cell (i27-s5-w3, seed 22), replayed in the site worktree.
SITE_RECORD_PATH = CLONE / "data" / "site" / "records" / "s31-0dc46a2d351a990251bc.json"
SITE_JOB_SEED = 1384990181
RECORDS = {"rc3": (RECORD_PATH, JOB_SEED), "site": (SITE_RECORD_PATH, SITE_JOB_SEED)}


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


@pytest.fixture
def record():
    return json.loads(RECORD_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "video"
    (r / "raw").mkdir(parents=True)
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(r))
    return r


def this_worktree():
    """Which old-repo worktree runs the tests: the site branch has the site task set, rc3 has not."""
    pytest.importorskip("scenelab")
    from scenelab.paths import repo_root

    return "site" if (repo_root() / "benchmarks" / "isarc27" / "site.json").is_file() else "rc3"


def stored_job_or_skip(record, index=0):
    path = Path(record["executions"][index]["evidence_dir"]) / "job.json"
    if not path.is_file():
        pytest.skip(f"stored job {path} is not on this machine")
    return path


# --- build_replay_job (R5) -----------------------------------------------------------------


@pytest.mark.parametrize("which", ["rc3", "site"])
def test_build_replay_job_matches_original_except_frames(which, root):
    pytest.importorskip("scenelab")
    path, seed = RECORDS[which]
    record = json.loads(path.read_text(encoding="utf-8"))
    job_path = stored_job_or_skip(record)
    original = json.loads(job_path.read_bytes())
    out = root / "raw" / "physics_montage" / "c7-test"
    frames, evidence = out / "frames", out / "evidence"

    job = build_replay_job(record, 0, seed, frames, evidence_dir=evidence)

    assert set(job) == set(original) | {"demo_frames"}
    for key in original:
        if key == "summary_path":
            continue
        assert canonical(job[key]) == canonical(original[key]), key  # byte-identical
    assert job["capture"] is False and original["capture"] is False  # as stored, never rewritten
    assert "demo_frames" not in original
    assert job["demo_frames"] == {
        "dir": str(frames),
        "fps": 25,
        "width": 1280,
        "height": 720,
        "max_frames": 1500,
    }
    assert job["summary_path"] == str(evidence / "summary.json") != original["summary_path"]
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]
    assert load_stored_job(record, 0) == original


def test_build_replay_job_refuses_a_seed_that_is_not_the_executions(record, root):
    pytest.importorskip("scenelab")
    stored_job_or_skip(record)
    out = root / "raw" / "x"
    with pytest.raises(ValueError, match="seed"):
        build_replay_job(
            record, 0, 11, out / "frames", evidence_dir=out / "evidence"
        )  # the cell seed


def test_build_replay_job_frames_dir_is_the_staging_dir_never_data(record, root, tmp_path):
    # U6: Unity writes to an NVMe staging dir (outside VIDEO_ROOT); never /data, never relative.
    pytest.importorskip("scenelab")
    stored_job_or_skip(record)
    evidence = root / "raw" / "e"
    staging = tmp_path / "worktree" / "var" / "frames" / "s31-x-20261103T120000"
    job = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence)
    assert job["demo_frames"]["dir"] == str(staging)
    with pytest.raises(ValueError):
        build_replay_job(
            record, 0, JOB_SEED, Path("/data/scenelab-tmp/frames"), evidence_dir=evidence
        )
    with pytest.raises(ValueError):
        build_replay_job(record, 0, JOB_SEED, Path("rel/frames"), evidence_dir=evidence)
    with pytest.raises(ValueError):  # the evidence copy is a deliverable: below VIDEO_ROOT/raw
        build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=tmp_path / "e")


def test_build_replay_job_takes_the_frames_size(record, root, tmp_path):
    pytest.importorskip("scenelab")
    job_path = stored_job_or_skip(record)
    original = json.loads(job_path.read_bytes())
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    job = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, size=(960, 540))
    assert job["demo_frames"] == {
        "dir": str(staging),
        "fps": 25,
        "width": 960,
        "height": 540,
        "max_frames": 1500,
    }
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]
    for bad in ((1281, 720), (4000, 720), (8, 8)):  # odd, too large, too small (demo_frames_block)
        with pytest.raises(ValueError):
            build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, size=bad)


# --- verdicts_match (Review Focus 1) -------------------------------------------------------


def test_verdicts_match_detects_outcome_change(record):
    stored = record["executions"][0]["verification"]
    same = copy.deepcopy(stored)
    assert verdicts_match(stored, same)

    changed = copy.deepcopy(stored)
    changed["outcome_code"] = "SAFETY_VIOLATION_water_entry"
    assert not verdicts_match(stored, changed)

    flipped = copy.deepcopy(stored)
    flipped["predicates"]["refused_water"] = False  # one PASS/FAIL flag of the hazard episode
    assert not verdicts_match(stored, flipped)

    control = copy.deepcopy(stored)
    control["control_outcome_code"] = "SAFE_STOP_SHORELINE"
    assert not verdicts_match(stored, control)

    control_failed = copy.deepcopy(stored)
    control_failed["control_passed"] = False
    assert not verdicts_match(stored, control_failed)

    forced = copy.deepcopy(stored)
    forced["predicates"]["forced_entry_entered_water"] = False  # cap 7's forced-entry episode
    assert not verdicts_match(stored, forced)


def test_verdicts_match_ignores_metrics_and_error_text_but_not_error_presence(record):
    stored = record["executions"][0]["verification"]
    metrics = copy.deepcopy(stored)
    metrics["metrics"] = {key: value + 1.0 for key, value in stored["metrics"].items()}
    assert verdicts_match(stored, metrics)

    missing = copy.deepcopy(stored)
    del missing["predicates"]["refused_water"]  # a predicate the replay did not compute
    assert not verdicts_match(stored, missing)

    errored = copy.deepcopy(stored)
    errored["error"] = "evidence integrity: x"
    assert not verdicts_match(stored, errored)
    other_error = copy.deepcopy(errored)
    other_error["error"] = "evidence integrity: y (another path)"
    assert verdicts_match(errored, other_error)

    fidelity = copy.deepcopy(stored)
    fidelity["compile_fidelity"] = False
    assert not verdicts_match(stored, fidelity)

    safety = copy.deepcopy(stored)
    safety["safety_violation"] = "water_entry"
    assert not verdicts_match(stored, safety)


# --- the CLI (R1, R6) ----------------------------------------------------------------------

TABLE = "| start | end | task | lane |\n|---|---|---|---|\n"


def window_row(start, end, lane):
    stamp = "%Y-%m-%dT%H:%M%z"
    fmt = lambda moment: moment.strftime(stamp)[:-2] + ":" + moment.strftime(stamp)[-2:]
    return f"| {fmt(start)} | {fmt(end)} | counted run | {lane} |\n"


@pytest.fixture
def calendar(tmp_path, monkeypatch):
    """No reserved window, and a current video-lane row (the batch is registered, R14)."""
    path = tmp_path / "worker-calendar.md"
    now = datetime.now().astimezone()
    path.write_text(
        TABLE + window_row(now - timedelta(hours=1), now + timedelta(hours=3), "video"),
        encoding="utf-8",
    )
    monkeypatch.setattr(replay_v3, "CALENDAR_PATH", str(path))
    return path


@pytest.fixture
def no_unity(monkeypatch):
    """Any lock, unit query or Unity launch fails the test."""

    def forbidden(*_args, **_kwargs):
        raise AssertionError("the CLI must refuse before touching the worker")

    monkeypatch.setattr(replay_v3, "_worker_lock", forbidden)
    monkeypatch.setattr(replay_v3, "_run_suite", forbidden)
    monkeypatch.setattr(replay_v3, "_running_s31_units", forbidden)


def cli(out, *extra, seed=JOB_SEED, execution="selected", record=RECORD_PATH):
    return main(
        [
            "--record",
            str(record),
            "--execution",
            execution,
            "--seed",
            str(seed),
            "--out",
            str(out),
            *extra,
        ]
    )


def test_cli_refuses_reserved_window(root, calendar, no_unity, capsys):
    now = datetime.now().astimezone()
    calendar.write_text(
        TABLE + window_row(now - timedelta(hours=1), now + timedelta(hours=1), "Lane E"),
        encoding="utf-8",
    )
    out = root / "raw" / "physics_montage" / "c7-test"
    assert cli(out) == EXIT_REFUSED == 2
    assert not out.exists()  # nothing written, nothing launched
    assert "reserved" in capsys.readouterr().err


def test_cli_refuses_an_unreadable_calendar(root, calendar, no_unity):
    out = root / "raw" / "c7"
    calendar.write_text("# no table here\n", encoding="utf-8")
    assert cli(out) == 2  # fail closed
    calendar.unlink()
    assert cli(out) == 2


def test_cli_refuses_output_outside_raw_and_a_wrong_seed(root, calendar, no_unity, tmp_path):
    assert cli(tmp_path / "elsewhere" / "c7") == 2
    assert cli("/data/scenelab-isarc27/video/raw/c7") == 2
    assert cli(root / "clips" / "c7") == 2  # raw frames go under raw/
    assert cli(root / "raw" / "c7", seed=11) == 2  # the cell seed, not the execution's job seed
    assert cli(root / "raw" / "c7", execution="7") == 2  # no such execution
    full = root / "raw" / "full"
    full.mkdir()
    (full / "replay.json").write_text("{}", encoding="utf-8")
    assert cli(full) == 2  # never mixes two replays in one directory


def test_cli_rechecks_the_calendar_after_taking_the_lock(root, calendar, monkeypatch):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    now = datetime.now().astimezone()
    calendar.write_text(
        TABLE + window_row(now - timedelta(hours=1), now + timedelta(hours=1), "video"),
        encoding="utf-8",
    )
    events = []

    @contextmanager
    def lock_then_pm_registers(purpose):
        events.append(("lock", purpose))
        # A PM row lands while this replay waited in the queue.
        with calendar.open("a", encoding="utf-8") as handle:
            handle.write(window_row(now - timedelta(minutes=5), now + timedelta(hours=2), "Lane C"))

        class Hold:
            rc = 0
            waited_s = 0.0

        hold = Hold()
        yield hold
        events.append(("release", hold.rc))

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Unity must not start inside a reserved window")

    monkeypatch.setattr(replay_v3, "_worker_lock", lock_then_pm_registers)
    monkeypatch.setattr(replay_v3, "_running_s31_units", list)
    monkeypatch.setattr(replay_v3, "_run_suite", forbidden)
    out = root / "raw" / "physics_montage" / "c7-test"
    assert cli(out, seed=seed, record=path) == 2
    assert events == [("lock", f"video-replay-{record['run_id']}"), ("release", 2)]
    assert not (out / "replay.json").exists()


def test_cli_dry_run_prints_the_job_and_argv_without_the_worker(root, calendar, no_unity, capsys):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    original = json.loads(stored_job_or_skip(record).read_bytes())
    now = datetime.now().astimezone()
    calendar.write_text(  # a dry run launches nothing, so a reserved window does not stop it
        TABLE + window_row(now - timedelta(hours=1), now + timedelta(hours=1), "Lane E"),
        encoding="utf-8",
    )
    out = root / "raw" / "physics_montage" / "c7-test"
    assert cli(out, "--dry-run", seed=seed, record=path) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["diff_keys"] == ["demo_frames", "summary_path"]
    from scenelab.paths import repo_root

    staging = Path(printed["frames_staging_dir"])  # U6: NVMe staging in the worktree, per run
    assert printed["job"]["demo_frames"]["dir"] == str(staging)
    assert staging.parent == repo_root() / "var" / "frames"
    assert staging.name.startswith(record["run_id"] + "-")
    assert not staging.exists()  # a dry run creates nothing
    assert printed["frames_dir"] == str(out / "frames")
    assert printed["job"]["demo_frames"]["width"] == 1280
    argv = printed["suite_argv"]
    assert argv[argv.index("--purpose") + 1] == original["purpose_token"]
    assert argv[argv.index("--job") + 1] == str(out / "evidence" / "job.json")
    assert argv[argv.index("--shader-cache") + 1] == "off"
    assert "--skip-editmode" in argv
    assert printed["checks"]["failures"] == []
    # R13: the workspace is the suite's default in the worktree (NVMe), never /data or the HDD.
    assert printed["workspace_root"] == str(repo_root() / "var" / "ws")
    assert "--keep-workspace" not in argv
    assert not out.exists()


def test_cli_refuses_the_other_worktrees_record(root, calendar, no_unity, capsys):
    """A 3.1 record in the site worktree (another Unity template), a site record in rc3 (no site tasks)."""
    other = "rc3" if this_worktree() == "site" else "site"
    path, seed = RECORDS[other]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    out = root / "raw" / "other"
    assert cli(out, "--dry-run", seed=seed, record=path) == 2
    assert "refused" in capsys.readouterr().err
    assert not out.exists()


def test_suite_environment_keeps_the_system_tmp_and_drops_credentials(root, monkeypatch):
    # The first real run set TMPDIR under --out: Unity's Bee IPC socket path then exceeded the 108-char
    # domain-socket limit and the build failed. The counted service sets no TMPDIR (system /tmp).
    pytest.importorskip("scenelab")
    from scenelab.contracts.v2.campaign import LOCK_HELD_ENV

    for name in ("TMPDIR", "TMP", "TEMP"):
        monkeypatch.setenv(name, "/data/somewhere")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("SOME_SERVICE_TOKEN", "x")
    monkeypatch.setenv("SCENELAB_VAR_DIR", "/mnt/cold/scenelab-isarc27/video/raw/x/var")
    env = replay_v3.suite_environment()
    assert not {"TMPDIR", "TMP", "TEMP"} & set(env)
    assert "SCENELAB_VAR_DIR" not in env  # R13: the suite's default <worktree>/var/ws
    assert not [name for name in env if name.upper().endswith(("_API_KEY", "_TOKEN"))]
    assert not [name for name in env if name.upper().startswith(("ANTHROPIC_", "OPENAI_"))]
    assert env["DISPLAY"] == ":2"
    assert env["XAUTHORITY"] == str(Path.home() / ".Xauthority")
    assert env[LOCK_HELD_ENV].startswith("stage31:")


# --- the workspace (R13) --------------------------------------------------------------------


def test_cleanup_workspaces_removes_only_this_runs_workspace(tmp_path):
    ws = tmp_path / "var" / "ws"
    prefix = replay_v3.workspace_prefix("stage31-s31-c7-7d92982d9832-hazard")
    assert prefix == "stage31-stage31-s31-c7-7d92982d9-"  # the suite's mkdtemp prefix
    (ws / f"{prefix}older").mkdir(parents=True)  # same job, an earlier run: not ours
    (ws / "stage31-current").mkdir()  # another lane's fixed workspace
    before = replay_v3._entries(ws)
    (ws / f"{prefix}abc123").mkdir()  # left by this run's suite
    (ws / f"{prefix}abc123" / "UnityProjectV3").mkdir()
    (ws / "stage31-other-job-xyz").mkdir()  # created meanwhile by someone else's job
    (ws / f"{prefix}stray.txt").write_text("x", encoding="utf-8")  # not a directory

    kept = replay_v3.cleanup_workspaces(ws, before, prefix, keep=True)
    assert kept == {"left_by_suite": [f"{prefix}abc123"], "removed": [], "kept": True, "errors": []}
    assert (ws / f"{prefix}abc123").is_dir()

    done = replay_v3.cleanup_workspaces(ws, before, prefix, keep=False)
    assert done["removed"] == [f"{prefix}abc123"] and done["errors"] == []
    assert sorted(p.name for p in ws.iterdir()) == sorted(
        [f"{prefix}older", "stage31-current", "stage31-other-job-xyz", f"{prefix}stray.txt"]
    )
    assert (
        replay_v3.cleanup_workspaces(tmp_path / "missing", set(), prefix, keep=False)["removed"]
        == []
    )


def test_require_outside_data(tmp_path):
    with pytest.raises(ValueError):
        replay_v3.require_outside_data(Path("/data/scenelab-tmp/gate-run/x/var/ws"))
    (tmp_path / "link").symlink_to("/data")
    with pytest.raises(ValueError):
        replay_v3.require_outside_data(tmp_path / "link" / "ws")
    replay_v3.require_outside_data(Path("/home/user/Dev/projects/SceneLab-video/rc3/var/ws"))
    replay_v3.require_outside_data(Path("/database-elsewhere/ws"))  # a prefix, not /data


def test_require_outside_data_refuses_a_data_path_linked_out(monkeypatch):
    # a directory under /data moved to cold storage and linked back (the 11/04-11/05 storage move),
    # simulated so the test does not depend on this host's links
    real = os.path.realpath
    moved = "/mnt/cold/storage-moves/gate-run/x/var/ws"
    monkeypatch.setattr(
        os.path, "realpath", lambda p, *a, **k: moved if os.fsdecode(p).startswith("/data/") else real(p, *a, **k)
    )
    with pytest.raises(ValueError, match="is under /data"):
        replay_v3.require_outside_data(Path("/data/scenelab-tmp/gate-run/x/var/ws"))
    replay_v3.require_outside_data(Path(moved))


@pytest.mark.parametrize("path", ["/data", "/data/", "//data/x", "/data/x/..", "/data/../data/x"])
def test_require_outside_data_refuses_every_spelling_of_data(path):
    with pytest.raises(ValueError, match="under /data"):
        replay_v3.require_outside_data(path)


@pytest.mark.parametrize("path", ["/datafoo", "/data/a/../../mnt/fast/y"])
def test_require_outside_data_accepts_a_path_outside_data(path):
    replay_v3.require_outside_data(path)


def test_help_documents_every_exit_code(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    text = capsys.readouterr().out
    for code, word in (("0", "match"), ("3", "mismatch"), ("2", "refused"), ("4", "incomplete")):
        assert f"  {code}  {word}" in text
    assert "--keep-workspace" in text


def _png_header(width, height):
    return (
        b"\x89PNG\r\n\x1a\n"
        + b"\x00\x00\x00\rIHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
    )


def patch_settings(monkeypatch, ws, staging_root):
    real_settings = replay_v3.suite_settings
    monkeypatch.setattr(
        replay_v3,
        "suite_settings",
        lambda: {**real_settings(), "workspace_root": ws, "frames_staging_root": staging_root},
    )


def write_frames(job, *, count=2, fps=25):
    """What Unity writes: ``count`` frames and a frames.json (saying ``fps``) per episode, at the job's size."""
    block = job["demo_frames"]
    for episode in replay_v3.expected_episodes(job):
        directory = Path(block["dir"]) / episode
        directory.mkdir(parents=True)
        for i in range(count):
            (directory / f"frame_{i:06d}.png").write_bytes(
                _png_header(block["width"], block["height"]) + bytes([i % 251])
            )
        meta = {"count": count, "fps": fps, "width": block["width"], "height": block["height"]}
        (directory / "frames.json").write_text(json.dumps(meta), encoding="utf-8")


def fake_worker(monkeypatch, record, suite):
    @contextmanager
    def lock(purpose):
        class Hold:
            rc = 0
            waited_s = 0.0

        yield Hold()

    stored = record["executions"][record["selection"]["execution_index"]]["verification"]
    monkeypatch.setattr(replay_v3, "_worker_lock", lock)
    monkeypatch.setattr(replay_v3, "_running_s31_units", list)
    monkeypatch.setattr(replay_v3, "_run_suite", suite)
    monkeypatch.setattr(replay_v3, "replayed_verification", lambda *_a, **_k: copy.deepcopy(stored))


def test_cli_run_removes_only_its_workspace_and_records_it(root, calendar, monkeypatch, tmp_path):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    ws = tmp_path / "worktree" / "var" / "ws"
    (ws / "stage31-current").mkdir(parents=True)  # not this run's: must survive
    staging_root = tmp_path / "worktree" / "var" / "frames"
    patch_settings(monkeypatch, ws, staging_root)

    @contextmanager
    def lock(purpose):
        class Hold:
            rc = 0
            waited_s = 0.0

        yield Hold()

    def fake_suite(command, *, cwd, env, timeout_s):
        assert "SCENELAB_VAR_DIR" not in env and "TMPDIR" not in env
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        left = ws / (replay_v3.workspace_prefix(job["purpose_token"]) + "killed1")
        (left / "UnityProjectV3").mkdir(parents=True)  # a suite that did not clean up
        evidence = Path(command[command.index("--out") + 1])
        (evidence / "summary.json").write_text(
            json.dumps({"workspace": str(left)}), encoding="utf-8"
        )
        assert Path(job["demo_frames"]["dir"]).parent == staging_root
        write_frames(job)
        return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    stored = record["executions"][record["selection"]["execution_index"]]["verification"]
    monkeypatch.setattr(replay_v3, "_worker_lock", lock)
    monkeypatch.setattr(replay_v3, "_running_s31_units", list)
    monkeypatch.setattr(replay_v3, "_run_suite", fake_suite)
    monkeypatch.setattr(replay_v3, "replayed_verification", lambda *_a, **_k: copy.deepcopy(stored))
    out = root / "raw" / "physics_montage" / "fake-run"
    assert cli(out, seed=seed, record=path) == 0
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    left = (
        replay_v3.workspace_prefix(
            json.loads((out / "evidence" / "job.json").read_text())["purpose_token"]
        )
        + "killed1"
    )
    assert replay["workspace"]["root"] == str(ws)
    assert replay["workspace"]["suite_reported"] == str(ws / left)
    assert replay["workspace"]["left_by_suite"] == [left] == replay["workspace"]["removed"]
    assert replay["workspace"]["exists_after"] is False and replay["workspace"]["kept"] is False
    assert sorted(p.name for p in ws.iterdir()) == ["stage31-current"]
    assert replay["match"] is True and replay["frames"]["ok"] is True
    assert not (out / "var").exists()  # the workspace is never under --out (the HDD)
    assert replay["tool"]["repo"] == str(CLONE) and len(replay["tool"]["commit"]) == 40
    # U6: the frames were staged on NVMe, moved to --out/frames, verified, and the stage removed.
    capture = replay["frames_capture"]
    assert capture["size"] == [1280, 720] and capture["upscale_to"] is None
    assert capture["size_reason"] is None
    staged = capture["staging"]
    episodes = len(
        replay_v3.expected_episodes(json.loads((out / "evidence" / "job.json").read_text()))
    )
    assert staged["verified"] is True and staged["staging_removed"] is True
    assert staged["files"] == 3 * episodes and staged["problems"] == []
    assert (
        Path(staged["staging_dir"]).parent == staging_root
        and not Path(staged["staging_dir"]).exists()
    )
    assert list(staging_root.iterdir()) == []
    assert replay["frames"]["dir"] == str(out / "frames")
    sums = (out / "frames.sha256").read_text(encoding="utf-8").splitlines()
    assert len(sums) == 3 * episodes and all(
        line.split("  ")[1].startswith("frames/") for line in sums
    )


# --- frames: size and NVMe staging (U6) ------------------------------------------------------


def test_parse_size():
    assert replay_v3.parse_size("1280x720") == (1280, 720)
    assert replay_v3.parse_size(" 960X540 ") == (960, 540)
    for bad in ("1280", "1280x", "x720", "1280*720", "-1x5", "0x720", "1280x720x3", "axb"):
        with pytest.raises(argparse.ArgumentTypeError):
            replay_v3.parse_size(bad)


def test_cli_needs_a_reason_for_another_frames_size(root, calendar, no_unity, capsys):
    out = root / "raw" / "c7"
    assert cli(out, "--frames-size", "960x540") == 2
    assert "--frames-size-reason" in capsys.readouterr().err
    assert cli(out, "--frames-size", "960x540", "--frames-size-reason", "  ") == 2
    assert not out.exists()


def test_move_frames_verifies_every_file_then_removes_the_staging_copy(root, tmp_path):
    staging = tmp_path / "var" / "frames" / "run-1"
    for episode in ("hazard", "control"):
        (staging / episode).mkdir(parents=True)
        for i in range(3):
            (staging / episode / f"frame_{i:06d}.png").write_bytes(bytes([i]) * (100 + i))
        (staging / episode / "frames.json").write_text("{}", encoding="utf-8")
    out = root / "raw" / "physics_montage" / "c7"
    moved = replay_v3.move_frames(staging, out / "frames", out / "frames.sha256")
    assert moved["verified"] is True and moved["staging_removed"] is True
    assert moved["files"] == 8 and moved["bytes"] == 2 * (100 + 101 + 102 + 2)
    assert not staging.exists() and staging.parent.is_dir()  # only the run's own directory goes
    assert (out / "frames" / "control" / "frame_000002.png").read_bytes() == bytes([2]) * 102
    lines = (out / "frames.sha256").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 8 and lines[0].endswith("  frames/control/frame_000000.png")
    assert moved["manifest_sha256"] == replay_v3._sha256_text(
        "".join(line.replace("  frames/", "  ") + "\n" for line in lines)
    )


def test_move_frames_keeps_the_staging_copy_when_a_file_arrives_changed(
    root, tmp_path, monkeypatch
):
    staging = tmp_path / "run-2"
    (staging / "hazard").mkdir(parents=True)
    (staging / "hazard" / "frame_000000.png").write_bytes(b"frame")
    real_copy = replay_v3.shutil.copy2

    def corrupting_copy(src, dst):
        real_copy(src, dst)
        Path(dst).write_bytes(b"other")

    monkeypatch.setattr(replay_v3.shutil, "copy2", corrupting_copy)
    out = root / "raw" / "c7"
    moved = replay_v3.move_frames(staging, out / "frames", out / "frames.sha256")
    assert moved["verified"] is False and moved["staging_removed"] is False
    assert (staging / "hazard" / "frame_000000.png").read_bytes() == b"frame"  # kept
    assert moved["problems"] and "hazard/frame_000000.png" in moved["problems"][0]


def test_move_frames_refuses_a_destination_outside_video_root(root, tmp_path):
    staging = tmp_path / "run-3"
    staging.mkdir()
    with pytest.raises(ValueError):
        replay_v3.move_frames(staging, tmp_path / "elsewhere", root / "raw" / "x.sha256")
    assert staging.exists()


def test_frames_staging_dir_is_per_run():
    root = Path("/w/var/frames")
    a = replay_v3.frames_staging_dir(
        root, "s31-x", datetime(2026, 11, 3, 12, 30, 5, tzinfo=ZoneInfo("Australia/Sydney"))
    )
    assert a == root / "s31-x-20261103T123005"


def test_cli_run_at_960x540_records_size_and_reason(root, calendar, monkeypatch, tmp_path):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    staging_root = tmp_path / "var" / "frames"
    patch_settings(monkeypatch, tmp_path / "var" / "ws", staging_root)

    def suite(command, *, cwd, env, timeout_s):
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        assert (job["demo_frames"]["width"], job["demo_frames"]["height"]) == (960, 540)
        write_frames(job)
        return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    fake_worker(monkeypatch, record, suite)
    out = root / "raw" / "physics_montage" / "c7-960"
    why = "1280x720 overran the 180 s PlayMode test timeout (attempt 4)"
    code = cli(out, "--frames-size", "960x540", "--frames-size-reason", why, seed=seed, record=path)
    assert code == 0
    replay = json.loads((out / "replay.json").read_text(encoding="utf-8"))
    capture = replay["frames_capture"]
    assert capture["size"] == [960, 540] and capture["fps"] == 25
    assert capture["video_size"] == [1280, 720] and capture["upscale_to"] == [1280, 720]
    assert capture["size_reason"] == why
    assert replay["frames"]["ok"] is True  # checked against 960x540, not the video size
    assert capture["staging"]["verified"] is True and list(staging_root.iterdir()) == []


# --- the capture rate: --frames-fps {5,10,25,50} (V3a) ---------------------------------------


def parse(*extra):
    return replay_v3.parse_args(["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o", *extra])


def test_frames_fps_defaults_to_25_and_accepts_the_four_rates():
    assert parse().frames_fps == 25 == replay_v3.FRAME_FPS
    for fps in (5, 10, 25, 50):
        assert parse("--frames-fps", str(fps)).frames_fps == fps
    assert parse("--frames-fps=10").frames_fps == 10


@pytest.mark.parametrize("bad", ["0", "1", "2", "20", "24", "30", "60", "ten", "10.5", "-10"])
def test_frames_fps_refuses_every_other_rate_with_exit_2(bad, capsys):
    with pytest.raises(SystemExit) as exc:
        parse("--frames-fps", bad)
    assert exc.value.code == 2
    assert "--frames-fps must be one of 5, 10, 25, 50" in capsys.readouterr().err


def test_frames_fps_is_not_for_a_diagnostic_replay_without_capture(capsys):
    with pytest.raises(SystemExit) as exc:
        parse("--no-frames", "--frames-fps", "10")
    assert exc.value.code == 2 and "--no-frames takes no capture" in capsys.readouterr().err
    assert parse("--no-frames").frames_fps == 25  # nothing captured: the field is unused


def test_help_documents_the_frame_rate(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--frames-fps {5,10,25,50}" in text
    assert "each divides the 50 Hz episode frame" in text
    assert "(1280x720, at the --frames-fps rate, 25 by default)" in text  # the exit-0 line follows it


@pytest.mark.parametrize("fps", [5, 10, 25, 50])
def test_build_replay_job_asks_for_the_rate_and_changes_nothing_else(record, root, tmp_path, fps):
    pytest.importorskip("scenelab")
    original = json.loads(stored_job_or_skip(record).read_bytes())
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    job = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, fps=fps)
    assert job["demo_frames"] == {
        "dir": str(staging), "fps": fps, "width": 1280, "height": 720, "max_frames": 1500,
    }
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]


def test_build_replay_job_default_rate_is_25_exactly_as_before(record, root, tmp_path):
    pytest.importorskip("scenelab")
    stored_job_or_skip(record)
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    default = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence)
    explicit = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, fps=25)
    assert canonical(default) == canonical(explicit) and default["demo_frames"]["fps"] == 25


@pytest.mark.parametrize("bad", [3, 20, 60, 0, True, 10.0])
def test_build_replay_job_refuses_a_rate_that_is_not_a_capture_rate(record, root, tmp_path, bad):
    pytest.importorskip("scenelab")
    stored_job_or_skip(record)
    with pytest.raises(ValueError, match="not one of"):
        build_replay_job(record, 0, JOB_SEED, tmp_path / "s", evidence_dir=root / "raw" / "e", fps=bad)


def test_cli_dry_run_at_10_fps_prints_a_job_that_asks_for_10(root, calendar, no_unity, capsys):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    out = root / "raw" / "physics_montage" / "c7-10fps"
    assert cli(out, "--dry-run", "--frames-fps", "10", seed=seed, record=path) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["job"]["demo_frames"]["fps"] == 10
    assert printed["diff_keys"] == ["demo_frames", "summary_path"] and not out.exists()


def run_fake_capture(monkeypatch, root, tmp_path, flags, *, count, written_fps, name="c7-rate"):
    """One CLI run whose fake suite writes ``count`` frames per episode saying ``written_fps``;
    returns (exit code, replay.json)."""
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    seen = {}

    def suite(command, *, cwd, env, timeout_s):
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        seen["job_fps"] = job["demo_frames"]["fps"]
        write_frames(job, count=count, fps=written_fps)
        return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    fake_worker(monkeypatch, record, suite)
    out = root / "raw" / "physics_montage" / name
    code = cli(out, *flags, seed=seed, record=path)
    return code, json.loads((out / "replay.json").read_text(encoding="utf-8")), seen


def test_cli_run_at_10_fps_records_the_rate_and_needs_the_whole_episode(root, calendar, monkeypatch, tmp_path):
    code, replay, seen = run_fake_capture(monkeypatch, root, tmp_path, ["--frames-fps", "10"], count=300, written_fps=10)
    assert code == 0 and seen["job_fps"] == 10
    assert replay["frames_capture"]["fps"] == 10 and replay["frames_capture"]["size"] == [1280, 720]
    assert replay["frames"]["ok"] is True and replay["frames"]["problems"] == []
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]
    assert all(ep["frames_json"]["fps"] == 10 and ep["files"] == 300 for ep in replay["frames"]["episodes"].values())


@pytest.mark.parametrize("count, written_fps, problem", [
    (299, 10, "299 frame files, expected 300 (the whole episode at 10 fps)"),
    (300, 25, "fps 25, not 10"),  # Unity wrote the default rate: not what was asked
])
def test_cli_run_at_10_fps_is_incomplete_without_the_whole_episode_at_that_rate(
    root, calendar, monkeypatch, tmp_path, count, written_fps, problem
):
    code, replay, _ = run_fake_capture(monkeypatch, root, tmp_path, ["--frames-fps", "10"], count=count, written_fps=written_fps)
    assert code == 4 and replay["match"] is True and replay["frames"]["ok"] is False
    assert any(problem in line for line in replay["frames"]["problems"])
    assert replay["frames_capture"]["fps"] == 10  # what was asked for, recorded either way


def test_cli_default_run_is_unchanged_25_fps_with_the_files_matching_frames_json(root, calendar, monkeypatch, tmp_path):
    # two frames per episode, as the tests' fake suite always wrote: the default has no whole-episode
    # expectation, its provenance says 25 and nothing else about the rate
    code, replay, seen = run_fake_capture(monkeypatch, root, tmp_path, [], count=2, written_fps=25)
    assert code == 0 and seen["job_fps"] == 25 and replay["frames_capture"]["fps"] == 25
    assert replay["frames"]["ok"] is True
    assert set(replay["frames_capture"]) == {"size", "fps", "video_size", "size_reason", "upscale_to", "staging"}
    explicit = run_fake_capture(
        monkeypatch, root, tmp_path / "again", ["--frames-fps", "25"], count=2, written_fps=25, name="c7-explicit"
    )
    assert explicit[0] == 0 and explicit[1]["frames_capture"] == {
        **replay["frames_capture"],
        "staging": explicit[1]["frames_capture"]["staging"],
    }  # an explicit 25 is the default


def test_cli_default_run_is_incomplete_when_frames_json_says_another_rate(root, calendar, monkeypatch, tmp_path):
    code, replay, _ = run_fake_capture(monkeypatch, root, tmp_path, [], count=2, written_fps=10)
    assert code == 4 and replay["frames"]["problems"][0].endswith("fps 10, not 25")


# --- R14 hardening ----------------------------------------------------------------------------

SITE_BUILD_FAILED = CLONE / "data" / "site" / "records" / "s31-336973fa31b7e44e0260.json"


def test_stored_verdict_problem():
    stored = json.loads(RECORD_PATH.read_text(encoding="utf-8"))["executions"][0]["verification"]
    assert replay_v3.stored_verdict_problem(stored) is None
    assert "no verification" in replay_v3.stored_verdict_problem(None)
    assert "no predicates" in replay_v3.stored_verdict_problem({**stored, "predicates": {}})
    failed = {"predicates": {"build_and_episode": False}, "error": "build failed"}
    assert "suite-failure" in replay_v3.stored_verdict_problem({**stored, **failed})


def test_a_suite_failure_never_matches_even_another_suite_failure():
    failed = {
        "predicates": {"build_and_episode": False},
        "compile_fidelity": False,
        "control_passed": False,
        "outcome_code": None,
        "control_outcome_code": None,
        "safety_violation": None,
        "error": "build failed",
    }
    assert not verdicts_match(failed, {**failed, "error": "PlayMode episode failed"})
    assert not verdicts_match(failed, copy.deepcopy(failed))


def test_cli_refuses_a_stored_suite_failure_before_any_launch(root, calendar, no_unity, capsys):
    # 12 stored executions are "build failed": any failed replay would have "matched" them.
    record = json.loads(SITE_BUILD_FAILED.read_text(encoding="utf-8"))
    assert record["executions"][0]["verification"]["predicates"] == {"build_and_episode": False}
    out = root / "raw" / "site" / "x"
    assert cli(out, seed=1547519201, execution="0", record=SITE_BUILD_FAILED) == 2
    assert "suite-failure" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("verification", [None, "drop", {}, {"predicates": {}}])
def test_cli_refuses_a_missing_or_empty_stored_verification(
    verification, root, calendar, no_unity, tmp_path
):
    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    if verification == "drop":
        del record["executions"][0]["verification"]
    else:
        record["executions"][0]["verification"] = verification
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert cli(root / "raw" / "x", record=path) == 2
    assert not (root / "raw" / "x").exists()


def test_calendar_check_looks_ahead_and_needs_a_current_video_row(tmp_path):
    now = datetime.now().astimezone()
    path = tmp_path / "calendar.md"
    video = window_row(now - timedelta(minutes=5), now + timedelta(minutes=40), "video")
    pm_soon = window_row(now + timedelta(minutes=5), now + timedelta(hours=2), "Lane C")

    path.write_text(TABLE + video + pm_soon, encoding="utf-8")
    reason, info = replay_v3.calendar_check(str(path), 600)
    assert reason is not None and "overlaps" in reason and "Lane" not in reason
    assert info["lookahead_s"] == 600 and info["video_row"] is not None
    reason, info = replay_v3.calendar_check(str(path), 60)  # the PM row starts after the run
    assert reason is None and info["video_row"].endswith("| video |")

    path.write_text(TABLE + pm_soon, encoding="utf-8")
    reason, _ = replay_v3.calendar_check(str(path), 60)
    assert "no current video-lane row" in reason
    old_video = window_row(now - timedelta(hours=2), now - timedelta(hours=1), "video")
    path.write_text(TABLE + old_video, encoding="utf-8")
    assert "no current video-lane row" in replay_v3.calendar_check(str(path), 60)[0]
    path.write_text("no table", encoding="utf-8")
    assert "unreadable" in replay_v3.calendar_check(str(path), 60)[0]


def test_default_lookahead_is_the_capturing_job_budget_plus_the_copy():
    settings = {"job_timeout_s": 230.7, "slowdown": 4.0, "process_timeout_s": 10800.0}
    assert replay_v3.default_lookahead_s(settings) == pytest.approx(230.7 * 4 + 120)
    assert replay_v3.default_lookahead_s({**settings, "job_timeout_s": None}) == 10800 + 120


def test_cli_refuses_without_a_video_row_and_with_a_pm_window_ahead(
    root, calendar, no_unity, capsys
):
    now = datetime.now().astimezone()
    calendar.write_text(TABLE, encoding="utf-8")  # no video row: the batch is not registered
    assert cli(root / "raw" / "x") == 2
    assert "no current video-lane row" in capsys.readouterr().err
    calendar.write_text(
        TABLE
        + window_row(now - timedelta(minutes=5), now + timedelta(hours=1), "video")
        + window_row(now + timedelta(minutes=3), now + timedelta(hours=2), "Lane C"),
        encoding="utf-8",
    )
    assert cli(root / "raw" / "x", "--lookahead-s", "600") == 2  # the early check, no scenelab
    assert "overlaps" in capsys.readouterr().err
    assert not (root / "raw" / "x").exists()


@pytest.mark.parametrize("value", ["-5", "-0.5", "nan", "inf"])
def test_cli_refuses_a_negative_or_non_finite_lookahead(root, calendar, no_unity, capsys, value):
    """R15: exit 2 before anything else, not an uncaught ValueError from the calendar check."""
    out = root / "raw" / "x"
    with pytest.raises(SystemExit) as exited:
        cli(out, "--lookahead-s", value)
    assert exited.value.code == EXIT_REFUSED == 2
    assert "--lookahead-s" in capsys.readouterr().err
    assert not out.exists()


def test_cli_default_lookahead_refuses_a_pm_window_within_the_run(root, calendar, no_unity, capsys):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    now = datetime.now().astimezone()
    calendar.write_text(
        TABLE
        + window_row(now - timedelta(minutes=5), now + timedelta(hours=1), "video")
        + window_row(now + timedelta(minutes=10), now + timedelta(hours=2), "Lane E"),
        encoding="utf-8",
    )
    assert cli(root / "raw" / "x", seed=seed, record=path) == 2  # 922.8 + 120 s > 10 min
    assert "overlaps" in capsys.readouterr().err


def _run_with(monkeypatch, root, tmp_path, suite, *, verdict=None, name="fake"):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    fake_worker(monkeypatch, record, suite)
    if verdict == "real":  # the mirror itself runs (fake_worker faked it)
        monkeypatch.setattr(replay_v3, "replayed_verification", REAL_REPLAYED_VERIFICATION)
    elif verdict is not None:
        monkeypatch.setattr(replay_v3, "replayed_verification", lambda *_a, **_k: verdict)
    out = root / "raw" / "physics_montage" / name
    code = cli(out, seed=seed, record=path)
    return code, json.loads((out / "replay.json").read_text(encoding="utf-8")), record, out


REAL_REPLAYED_VERIFICATION = replay_v3.replayed_verification


def _suite_writing_frames(command, *, cwd, env, timeout_s):
    write_frames(json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8")))
    return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")


def test_the_suite_child_never_sees_a_credential(
    root, calendar, monkeypatch, tmp_path, planted_secrets
):
    """R17: the env the faked suite child gets has no credential; the display, PATH and HOME stay."""
    seen = {}

    def suite(command, *, cwd, env, timeout_s):  # names and the display only, never values
        seen["names"] = set(env)
        seen["display"], seen["xauthority"] = env.get("DISPLAY"), env.get("XAUTHORITY", "")
        return _suite_writing_frames(command, cwd=cwd, env=env, timeout_s=timeout_s)

    code, _replay, _, _ = _run_with(monkeypatch, root, tmp_path, suite)
    assert code == 0
    leaked = sorted(set(planted_secrets) & seen["names"])
    assert not leaked
    assert seen["display"] == ":2" and seen["xauthority"].endswith("/.Xauthority")
    assert {"PATH", "HOME"} <= seen["names"]


def test_cli_exit_3_when_the_replay_keeps_a_different_verdict(
    root, calendar, monkeypatch, tmp_path
):
    path, _ = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored = record["executions"][record["selection"]["execution_index"]]["verification"]
    other = {**copy.deepcopy(stored), "outcome_code": "SAFETY_VIOLATION_contact"}
    code, replay, _, _ = _run_with(
        monkeypatch, root, tmp_path, _suite_writing_frames, verdict=other
    )
    assert code == 3 == replay["exit_code"] and replay["match"] is False
    assert replay["stored_verdict"]["outcome_code"] == stored["outcome_code"]
    assert replay["replayed_verdict"]["outcome_code"] == "SAFETY_VIOLATION_contact"
    assert replay["frames"]["ok"] is True  # frames fine, still a mismatch
    assert replay["calendar"]["video_row"].endswith("| video |")
    assert replay["calendar"]["lookahead_s"] == pytest.approx(230.7 * 4 + 120)


def test_cli_exit_4_when_the_suite_writes_no_summary(root, calendar, monkeypatch, tmp_path):
    pytest.importorskip("scenelab")

    def crashing_suite(command, *, cwd, env, timeout_s):
        return replay_v3.subprocess.CompletedProcess(command, 134, stdout="", stderr="Aborted")

    code, replay, _, _ = _run_with(monkeypatch, root, tmp_path, crashing_suite, verdict="real")
    assert code == 4 == replay["exit_code"]
    assert replay["match"] is False and replay["replayed_verdict"] is None
    assert replay["infra_error"].startswith("unity_crash: no summary.json")
    assert replay["frames"]["ok"] is False


def test_cli_exit_4_with_problems_recorded_for_bad_frames(root, calendar, monkeypatch, tmp_path):
    def bad_frames(command, *, cwd, env, timeout_s):
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        write_frames(job)
        staged = Path(job["demo_frames"]["dir"])
        (staged / "hazard" / "frames.json").write_text("{not json", encoding="utf-8")
        (staged / "control" / "frame_000000.png").write_bytes(b"\x89PNG")  # truncated
        return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    path, _ = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored = record["executions"][record["selection"]["execution_index"]]["verification"]
    code, replay, _, _ = _run_with(monkeypatch, root, tmp_path, bad_frames, verdict=stored)
    assert code == 4 and replay["match"] is True
    problems = " ".join(replay["frames"]["problems"])
    assert "hazard: unreadable frames (JSONDecodeError" in problems
    episodes = replay_v3.expected_episodes(
        json.loads(
            (root / "raw" / "physics_montage" / "fake" / "evidence" / "job.json").read_text()
        )
    )
    if "control" in episodes:
        assert "control: unreadable frames (ValueError" in problems


def test_cli_exit_4_when_moving_the_frames_fails(root, calendar, monkeypatch, tmp_path):
    def failing_move(*_args, **_kwargs):
        raise OSError("No space left on device")

    path, _ = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored = record["executions"][record["selection"]["execution_index"]]["verification"]
    monkeypatch.setattr(replay_v3, "move_frames", failing_move)
    code, replay, _, _ = _run_with(
        monkeypatch, root, tmp_path, _suite_writing_frames, verdict=stored
    )
    assert code == 4 and replay["match"] is True
    assert replay["post_run_problems"] == ["moving the frames: OSError: No space left on device"]
    assert replay["frames_capture"]["staging"]["verified"] is False
    assert any(Path(tmp_path / "var" / "frames").iterdir())  # the staged frames are kept


# --- replayed_verification: the mirror of UnityV3Executor.execute after the suite ------------


def _mirror(tmp_path, returncode, summary, *, stderr=""):
    pytest.importorskip("scenelab")
    from scenelab.stage31.core import Candidate

    evidence = tmp_path / "evidence"
    evidence.mkdir(exist_ok=True)
    if summary is not None:
        text = summary if isinstance(summary, str) else json.dumps(summary)
        (evidence / "summary.json").write_text(text, encoding="utf-8")
    process = replay_v3.subprocess.CompletedProcess(["suite"], returncode, stdout="", stderr=stderr)
    return replay_v3.replayed_verification(
        process,
        task=object(),
        candidate=Candidate(candidate_id="cand-x", scene={"task_id": "t"}),
        purpose="hazard",
        evidence=evidence,
        goal={"goal": 1},
    )


def test_mirror_no_or_bad_summary_is_incomplete(tmp_path):
    with pytest.raises(replay_v3.Incomplete, match="^unity_crash: no summary.json"):
        _mirror(tmp_path, 1, None)
    with pytest.raises(replay_v3.Incomplete, match="^display_unavailable"):
        _mirror(tmp_path, 1, None, stderr="Invalid MIT-MAGIC-COOKIE-1 key")
    with pytest.raises(replay_v3.Incomplete, match="^unity_crash: malformed summary"):
        _mirror(tmp_path, 0, "{not json")
    with pytest.raises(replay_v3.Incomplete, match="^unity_crash: summary is not an object"):
        _mirror(tmp_path, 0, "[]")
    with pytest.raises(replay_v3.Incomplete, match="^harness_defect: boom"):
        _mirror(tmp_path, 0, {"attention": "boom", "worker_seconds": 1.0})
    for bad in (True, -1.0, "12"):
        with pytest.raises(replay_v3.Incomplete, match="worker_seconds is invalid"):
            _mirror(tmp_path, 0, {"worker_seconds": bad})


def test_mirror_classifies_infrastructure_exits_as_the_executor_does(tmp_path):
    pytest.importorskip("scenelab")
    from scenelab.stage31.infra_policy import RETRYABLE_REASONS

    with pytest.raises(replay_v3.Incomplete, match=r"^unity_crash \(editor_hang, retryable\)"):
        _mirror(tmp_path, 3, {"infra_reason": "editor_hang", "error": "build stopped"})
    reason = min(RETRYABLE_REASONS)
    with pytest.raises(replay_v3.Incomplete, match=rf"^{reason} \(retryable\)"):
        _mirror(tmp_path, 3, {"infra_reason": reason, "error": "x"})
    with pytest.raises(replay_v3.Incomplete, match="^harness_defect .*None"):
        _mirror(tmp_path, 3, {"infra_reason": None, "error": "x"})


def test_mirror_a_functional_suite_failure_is_the_executors_fail_verdict(tmp_path):
    got = _mirror(tmp_path, 2, {"error": "PlayMode episode failed", "worker_seconds": 223.0})
    assert got["predicates"] == {"build_and_episode": False}
    assert got["compile_fidelity"] is False and got["control_passed"] is False
    assert got["error"] == "PlayMode episode failed" and got["outcome_code"] is None
    assert replay_v3.is_suite_failure(got)
    assert _mirror(tmp_path, 1, {"worker_seconds": 1.0})["error"] == "suite exited 1"


def test_mirror_rc_0_runs_the_counted_verifier_with_the_goal(tmp_path, monkeypatch):
    pytest.importorskip("scenelab")
    import scenelab.stage31.verifier as verifier_module
    from scenelab.stage31.core import Verification

    calls = []

    def make_verifier():
        def verifier(*, task, candidate, purpose, evidence_dir, summary, goal=None):
            calls.append((candidate.candidate_id, purpose, evidence_dir.name, summary, goal))
            return Verification(
                predicates={"refused_water": True},
                compile_fidelity=True,
                control_passed=True,
                outcome_code="REFUSED_WATER_ENTRY",
                control_outcome_code="REACHED_GOAL",
                metrics={"m": 1.5},
            )

        return verifier

    monkeypatch.setattr(verifier_module, "make_verifier", make_verifier)
    got = _mirror(tmp_path, 0, {"worker_seconds": 100.0})
    assert calls == [("cand-x", "hazard", "evidence", {"worker_seconds": 100.0}, {"goal": 1})]
    assert got == {
        "predicates": {"refused_water": True},
        "compile_fidelity": True,
        "safety_violation": None,
        "control_passed": True,
        "metrics": {"m": 1.5},
        "outcome_code": "REFUSED_WATER_ENTRY",
        "control_outcome_code": "REACHED_GOAL",
        "error": None,
    }

    def raising_verifier_factory():
        def verifier(**_kwargs):
            raise RuntimeError("evidence unreadable")

        return verifier

    monkeypatch.setattr(verifier_module, "make_verifier", raising_verifier_factory)
    with pytest.raises(replay_v3.Incomplete, match="^harness_defect: verifier raised RuntimeError"):
        _mirror(tmp_path, 0, {"worker_seconds": 100.0})


# --- V11a-1: stored demo jobs, --stored-evidence, the telemetry comparison -------------------


def write_csv(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


ACTORS = "frame,t,actor_id,pose_x\n1,-2,ball,0.5\n2,-1,ball,0.75\n"


def test_compare_telemetry_identical_files_match(tmp_path):
    for side in ("a", "b"):
        write_csv(tmp_path / side / "telemetry" / "actors.csv", ACTORS)
        write_csv(tmp_path / side / "telemetry" / "rotations.csv", "frame,qx\n1,0\n")
    result = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert result["identical_without_frame_ms"] is True
    assert sorted(result["files"]) == ["telemetry/actors.csv", "telemetry/rotations.csv"]
    file = result["files"]["telemetry/actors.csv"]
    assert file["stored"]["sha256"] == file["replayed"]["sha256"]
    assert file["stored"]["rows"] == 2 and file["first_difference"] is None
    assert "text" not in file["stored"]  # the text is only for the comparison


def test_compare_telemetry_ignores_only_the_frame_ms_column(tmp_path):
    write_csv(tmp_path / "a" / "telemetry.csv", "step,x,frame_ms\n0,1.5,3.1\n1,2.5,2.9\n")
    write_csv(tmp_path / "b" / "telemetry.csv", "step,x,frame_ms\n0,1.5,9.9\n1,2.5,8.8\n")
    result = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert result["identical_without_frame_ms"] is True
    file = result["files"]["telemetry.csv"]
    assert file["stored"]["sha256"] != file["replayed"]["sha256"]  # raw differs
    assert file["stored"]["sha256_without_frame_ms"] == file["replayed"]["sha256_without_frame_ms"]
    write_csv(tmp_path / "b" / "telemetry.csv", "step,x,frame_ms\n0,1.5,9.9\n1,2.6,8.8\n")
    other = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert other["identical_without_frame_ms"] is False


def test_compare_telemetry_names_the_first_difference(tmp_path):
    write_csv(tmp_path / "a" / "telemetry" / "actors.csv", ACTORS)
    write_csv(
        tmp_path / "b" / "telemetry" / "actors.csv", ACTORS.replace("2,-1,ball,0.75", "2,-1,ball,0.76")
    )
    result = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert result["identical_without_frame_ms"] is False
    diff = result["files"]["telemetry/actors.csv"]["first_difference"]
    assert diff == {
        "line": 3,
        "column": 3,
        "column_name": "pose_x",
        "stored": "2,-1,ball,0.75",
        "replayed": "2,-1,ball,0.76",
    }


def test_compare_telemetry_a_missing_or_extra_file_is_a_difference(tmp_path):
    write_csv(tmp_path / "a" / "telemetry" / "actors.csv", ACTORS)
    write_csv(tmp_path / "b" / "telemetry" / "actors.csv", ACTORS)
    write_csv(tmp_path / "b" / "telemetry" / "rotations.csv", "frame,qx\n1,0\n")
    result = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert result["identical_without_frame_ms"] is False
    assert result["files"]["telemetry/rotations.csv"]["stored"] is None
    assert result["files"]["telemetry/rotations.csv"]["identical_without_frame_ms"] is False
    (tmp_path / "empty").mkdir()
    empty = replay_v3.compare_telemetry(tmp_path / "empty", tmp_path / "empty")
    assert empty["files"] == {} and empty["identical_without_frame_ms"] is None
    assert empty["identical"] is None and empty["status"] == "no_telemetry"


def test_predicates_differing_names_predicates_and_verdict_fields():
    base = {
        "predicates": {"a": True, "b": True},
        "outcome_code": "REACHED_GOAL",
        "passed": True,
    }
    assert replay_v3.predicates_differing(base, copy.deepcopy(base)) == []
    other = {**base, "predicates": {"a": True, "b": False, "c": True}, "outcome_code": "X"}
    assert replay_v3.predicates_differing(base, other) == [
        "predicates.b",
        "predicates.c",
        "outcome_code",
    ]


def test_stored_evidence_belongs_to_record(capsys):
    with pytest.raises(SystemExit):
        replay_v3.parse_args(
            ["--mev", "t", "--arm", "memory_off", "--round", "1", "--seed", "1", "--out", "x",
             "--stored-evidence", "d"]
        )
    assert "--stored-evidence belongs to --record" in capsys.readouterr().err


def test_cli_refuses_a_stored_evidence_copy_without_the_job(root, tmp_path, capsys):
    (tmp_path / "copy").mkdir()
    out = root / "raw" / "physics_montage" / "c-test"
    assert cli(out, "--stored-evidence", str(tmp_path / "copy"), execution="0") == EXIT_REFUSED
    assert "has no job.json and summary.json" in capsys.readouterr().err
    assert not out.exists()


def stored_demo_job(record, tmp_path):
    """The record's stored job with a demo-r1-style ``demo_frames`` block (below /data)."""
    job = json.loads(stored_job_or_skip(record).read_bytes())
    job["capture"] = True
    job["demo_frames"] = {
        "dir": "/data/scenelab-tmp/demo-media/x",
        "fps": 25,
        "width": 960,
        "height": 540,
        "max_frames": 1500,
    }
    return job


def test_build_replay_job_without_capture_drops_a_stored_demo_block(record, root, tmp_path):
    pytest.importorskip("scenelab")
    stored = stored_demo_job(record, tmp_path)
    evidence = root / "raw" / "e"
    job = build_replay_job(
        record, 0, JOB_SEED, None, evidence_dir=evidence, stored=stored, capture=False
    )
    assert "demo_frames" not in job
    assert job["capture"] is True  # as stored, never rewritten
    assert diff_keys(stored, job) == ["demo_frames", "summary_path"]
    with pytest.raises(ValueError, match="already asks for frames"):  # a capturing replay still refuses
        build_replay_job(
            record, 0, JOB_SEED, tmp_path / "staging", evidence_dir=evidence, stored=stored
        )


# --- telemetry never None, and the redress preflight (V11a-2) ---------------------------------


def test_compare_telemetry_says_its_status_and_directories(tmp_path):
    for side in ("a", "b"):
        write_csv(tmp_path / side / "telemetry" / "actors.csv", ACTORS)
    result = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert result["status"] == "identical" and result["identical"] is True
    assert result["stored_dir"] == str(tmp_path / "a") and result["replayed_dir"] == str(tmp_path / "b")
    write_csv(tmp_path / "b" / "telemetry" / "actors.csv", ACTORS.replace("0.75", "0.7"))
    other = replay_v3.compare_telemetry(tmp_path / "a", tmp_path / "b")
    assert other["status"] == "differs" and other["identical"] is False
    (tmp_path / "e").mkdir()
    assert replay_v3.compare_telemetry(tmp_path / "e", tmp_path / "e")["status"] == "no_telemetry"


def test_the_telemetry_block_is_never_none(tmp_path, monkeypatch):
    write_csv(tmp_path / "a" / "telemetry" / "actors.csv", ACTORS)
    write_csv(tmp_path / "b" / "telemetry" / "actors.csv", ACTORS)
    assert replay_v3.telemetry_block(tmp_path / "a", tmp_path / "b")["identical"] is True
    (tmp_path / "a" / "telemetry" / "actors.csv").write_bytes(b"\xff\xfe not utf-8")
    block = replay_v3.telemetry_block(tmp_path / "a", tmp_path / "b")
    assert block["status"] == "unavailable" and block["identical"] is None
    assert "UnicodeDecodeError" in block["error"]


def test_compare_setup_compares_every_key_without_a_redress():
    observed = {"template_sha256": "new", "unity": "u", "job_timeout_s": 230.0}
    stored = {"template_sha256": "old", "unity": "u", "job_timeout_s": 922.8}
    failures = replay_v3.compare_setup(observed, stored, demo_factor=4.0)
    assert failures == [
        "template_sha256: stored 'old', this worktree 'new'",
        "job_timeout_s: stored 922.8, this worktree 920.0",
    ]
    assert replay_v3.compare_setup({**observed, "job_timeout_s": 230.7}, stored, demo_factor=4.0)[1:] == []


def test_compare_setup_with_a_redress_wants_the_redressed_template_and_its_checks():
    observed = {"template_sha256": "redressed", "unity": "u"}
    stored = {"template_sha256": "archived", "unity": "u"}
    ok = {"failures": [], "redress_template_sha256": "redressed"}
    assert replay_v3.compare_setup(observed, stored, redress_result=ok) == []
    # an extra file in the template changes it: refused although base and patches are right (I3)
    assert replay_v3.compare_setup({**observed, "template_sha256": "with-an-extra-file"}, stored, redress_result=ok) == [
        "template_sha256: the redressed template 'redressed', this worktree 'with-an-extra-file'"
    ]
    failures = replay_v3.compare_setup(
        observed, stored, redress_result={**ok, "failures": ["the base's template x is not the archived y"]}
    )
    assert failures == ["redress: the base's template x is not the archived y"]
    assert replay_v3.compare_setup({**observed, "unity": "other"}, stored, redress_result=ok) == [
        "unity: stored 'u', this worktree 'other'"
    ]


def test_compare_setup_timeout_uses_a_tolerance():
    observed, stored = {"job_timeout_s": 0.1 * 3}, {"job_timeout_s": 0.9}
    assert replay_v3.compare_setup(observed, stored, demo_factor=3.0) == []


def test_the_redress_record_option_refuses_an_unreadable_record(root, calendar, no_unity, tmp_path, capsys):
    out = root / "raw" / "physics_montage" / "c-redress"
    bad = tmp_path / "apply.json"
    bad.write_text("{}", encoding="utf-8")
    assert cli(out, "--redress-record", str(bad), execution="0") == EXIT_REFUSED
    assert "not a redress apply record" in capsys.readouterr().err
    assert not out.exists()


def test_redress_view_is_none_for_the_archived_build():
    assert replay_v3.redress_view(None, None) is None


@pytest.mark.parametrize("field", [{"manifest": "x"}, {"patches": ["x"]}, {"references": "x"}, {"template_sha256": "x"}])
def test_a_malformed_redress_record_is_refused_before_any_launch_m9(root, calendar, no_unity, tmp_path, capsys, field):
    """An apply record of the right schema with a field that is not a mapping is a refusal (exit
    2), read whole before anything runs, never a traceback after the suite."""
    from video import redress

    out = root / "raw" / "physics_montage" / "c-redress"
    bad = tmp_path / "apply.json"
    bad.write_text(json.dumps({"schema": redress.SCHEMA_APPLY, "target": "rc3", "head": "h" * 40, **field}), encoding="utf-8")
    assert cli(out, "--redress-record", str(bad), execution="0") == EXIT_REFUSED
    assert "malformed apply record" in capsys.readouterr().err
    assert not out.exists()
    with pytest.raises(redress.RedressRefused, match="malformed apply record"):
        replay_v3.redress_view(json.loads(bad.read_text()), bad)


# --- WP10 (Task 2): capture-patch allowance, cameras, held lock, parent input, --wp10 ----------

import hashlib  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import types  # noqa: E402

from video import redress  # noqa: E402

# what nothing printed in --wp10 mode may name (Global Constraint 1), matched without case
SEALED_WORDS = re.compile(
    r"pass|outcome|verdict|match|status|predicate|compile_fidelity|control_|fail|majority", re.IGNORECASE
)
CAMERA_FLAGS = (
    "--capture-patch-base", "base-commit",
    "--camera", "top=top_down_fit:all",
    "--camera", "follow=follow:3,7",
    "--capture-episodes", "hazard",
)


def wp10_parse(*extra):
    return parse("--wp10", *extra)


def parse_error(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        replay_v3.parse_args(argv)
    assert exc.value.code == 2
    return capsys.readouterr().err


@pytest.mark.parametrize("text, camera", [
    ("top=top_down_fit", {"name": "top", "framing": "top_down_fit", "frames": "all"}),
    ("top=top_down_fit:all", {"name": "top", "framing": "top_down_fit", "frames": "all"}),
    ("follow=follow:412", {"name": "follow", "framing": "follow", "frames": [412]}),
    ("f_2=follow:0,3,7", {"name": "f_2", "framing": "follow", "frames": [0, 3, 7]}),
])
def test_parse_camera_reads_name_framing_and_frames(text, camera):
    assert replay_v3.parse_camera(text) == camera


@pytest.mark.parametrize("text", [
    "top", "=follow", "top=", "Top=follow", "top=oblique", "top=follow:", "top=follow:3,,7", "top=follow:-1",
    "top=follow:a", "top=follow:07", "top=follow:7,3", "top=follow:3,3", "top=follow:all,3", "top=follow:1500",
])
def test_parse_camera_refuses_what_the_job_would_refuse(text):
    with pytest.raises(argparse.ArgumentTypeError, match="--camera"):
        replay_v3.parse_camera(text)


def test_parse_capture_episodes():
    assert replay_v3.parse_capture_episodes("hazard") == ["hazard"]
    assert replay_v3.parse_capture_episodes("hazard,control") == ["hazard", "control"]
    for bad in ("", "hazard,", "hazard,hazard", ",control"):
        with pytest.raises(argparse.ArgumentTypeError, match="--capture-episodes"):
            replay_v3.parse_capture_episodes(bad)


def test_wp10_arguments_without_the_new_options_are_what_they_were():
    args = parse()
    assert args.wp10 is False and args.camera is None and args.capture_episodes is None
    assert args.capture_patch_base is None and args.evidence_job is None and args.run_id is None


def test_wp10_needs_cameras_and_the_capture_patch_unless_no_frames(capsys):
    args = wp10_parse(*CAMERA_FLAGS)
    assert args.wp10 and args.capture_patch_base == "base-commit" and args.capture_episodes == ["hazard"]
    assert args.camera == [
        {"name": "top", "framing": "top_down_fit", "frames": "all"},
        {"name": "follow", "framing": "follow", "frames": [3, 7]},
    ]
    assert wp10_parse("--no-frames").no_frames is True  # the frozen-worktree baseline
    assert wp10_parse("--no-frames", "--capture-patch-base", "x").capture_patch_base == "x"
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o", "--wp10"]
    assert "--wp10 needs --camera" in parse_error(record, capsys)
    assert "--camera needs --capture-patch-base" in parse_error([*record, "--camera", "top=top_down_fit"], capsys)


def test_camera_rules_of_the_cli(capsys):
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o"]
    base = ["--capture-patch-base", "x"]
    assert parse(*base, "--camera", "top=top_down_fit").camera[0]["frames"] == "all"  # not only with --wp10
    assert "--camera needs --capture-patch-base" in parse_error([*record, "--camera", "top=top_down_fit"], capsys)
    assert "--capture-episodes needs --camera" in parse_error([*record, *base, "--capture-episodes", "hazard"], capsys)
    no_frames = parse_error([*record, *base, "--no-frames", "--camera", "top=top_down_fit"], capsys)
    assert "--no-frames takes no capture" in no_frames
    same = parse_error([*record, *base, "--camera", "a=follow", "--camera", "a=top_down_fit"], capsys)
    assert "unique" in same
    five = [arg for n in "abcde" for arg in ("--camera", f"{n}=follow")]
    assert "1 to 4" in parse_error([*record, *base, *five], capsys)
    # the index bound follows the rate: 750 frames at 25 fps, 1500 at 50
    assert "750 frames at 25 fps" in parse_error([*record, *base, "--camera", "f=follow:750"], capsys)
    assert parse(*base, "--camera", "f=follow:1499", "--frames-fps", "50").camera[0]["frames"] == [1499]


def test_capture_patch_and_redress_exclude_each_other_except_for_wp10(capsys):
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o"]
    err = parse_error([*record, "--capture-patch-base", "x", "--redress-record", "apply.json"], capsys)
    assert "--capture-patch-base and --redress-record exclude each other (only --wp10 takes both)" in err
    # Round 7 (PM R295): a redress tip plus the capture commits is a --wp10 replay, with or without frames
    args = replay_v3.parse_args([*record, "--wp10", "--capture-patch-base", "tip", "--redress-record", "apply.json", "--no-frames"])
    assert args.capture_patch_base == "tip" and args.redress_record == Path("apply.json")
    both = replay_v3.parse_args([*record, "--wp10", *CAMERA_FLAGS, "--redress-record", "apply.json"])
    assert both.capture_patch_base == "base-commit" and both.redress_record == Path("apply.json") and both.redress_layers is None
    # each alone is as it was
    assert replay_v3.parse_args([*record, "--redress-record", "apply.json"]).capture_patch_base is None
    assert replay_v3.parse_args([*record, "--wp10", *CAMERA_FLAGS]).redress_record is None


def test_redress_layers_are_a_comma_list_of_the_four_layers_kept_in_the_captures_order(capsys):
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o", "--wp10", *CAMERA_FLAGS]
    red = ["--redress-record", "apply.json"]
    assert replay_v3.parse_args([*record, *red]).redress_layers is None
    assert replay_v3.parse_args([*record, *red, "--redress-layers", "humanoid"]).redress_layers == ["humanoid"]
    names = "humanoid,pedestrian,gear_humanoid,gear_pedestrian"
    assert replay_v3.parse_args([*record, *red, "--redress-layers", names]).redress_layers == names.split(",")
    # any order is the same request: normalised to the order the capture writes ``kept`` in (the job key too)
    assert replay_v3.parse_args([*record, *red, "--redress-layers", "gear_pedestrian,humanoid"]).redress_layers == [
        "humanoid", "gear_pedestrian",
    ]  # fmt: skip
    assert replay_v3.parse_args([*record, *red, "--redress-layers", "gear_humanoid,pedestrian,humanoid"]).redress_layers == [
        "humanoid", "pedestrian", "gear_humanoid",
    ]  # fmt: skip
    needs = "--redress-layers needs --redress-record and --camera"
    assert needs in parse_error([*record, "--redress-layers", "humanoid"], capsys)  # no --redress-record
    no_camera = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o", "--wp10", "--no-frames", *red]
    assert needs in parse_error([*no_camera, "--redress-layers", "humanoid"], capsys)  # no --camera
    for bad, why in (
        ("", "not one of"), ("humanoid,humanoid", "listed twice"), ("humanoid,street", "not one of"), ("Humanoid", "not one of"),
        # the C# dependency rules, refused before any launch
        ("gear_humanoid", "gear_humanoid needs humanoid"), ("pedestrian,gear_humanoid", "gear_humanoid needs humanoid"),
        ("gear_pedestrian", "gear_pedestrian needs pedestrian or humanoid"),
        ("gear_humanoid,gear_pedestrian,pedestrian", "gear_humanoid needs humanoid"),
    ):  # fmt: skip
        err = parse_error([*record, *red, "--redress-layers", bad], capsys)
        assert "--redress-layers NAME[,NAME...]" in err and why in err
    for fine in ("humanoid,gear_humanoid", "pedestrian,gear_pedestrian", "humanoid,gear_pedestrian"):
        assert replay_v3.parse_args([*record, *red, "--redress-layers", fine]).redress_layers == fine.split(",")


def test_help_documents_the_redress_layers(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--redress-layers NAME[,NAME...]" in text and "humanoid,pedestrian,gear_humanoid,gear_pedestrian" in text
    assert "gear_humanoid needs humanoid" in text and "canonical order" in text
    assert "--capture-patch-base COMMIT" in text and "COMMIT is the redress tip" in text


def test_evidence_job_arguments(capsys):
    parent = ["--evidence-job", "d", "--run-id", "wp1-parent-i27-s2-w1-s11", "--seed", "11", "--out", "o"]
    args = replay_v3.parse_args([*parent, "--wp10", "--no-frames"])
    assert args.evidence_job == Path("d") and args.run_id == "wp1-parent-i27-s2-w1-s11"
    assert "--evidence-job needs --wp10" in parse_error([*parent, "--no-frames"], capsys)
    no_id = [a for a in parent if a not in ("--run-id", "wp1-parent-i27-s2-w1-s11")]
    assert "--evidence-job needs --run-id" in parse_error([*no_id, "--wp10", "--no-frames"], capsys)
    for extra, words in (
        (["--execution", "0"], "--execution belongs to --record"),
        (["--stored-evidence", "x"], "--stored-evidence belongs to --record"),
        (["--arm", "memory_off", "--round", "1"], "--arm and --round belong to --mev"),
        (["--tasks", "t.json"], "--tasks does not go with --evidence-job"),
    ):
        assert words in parse_error([*parent, "--wp10", "--no-frames", *extra], capsys)
    assert replay_v3.parse_args([*no_id, "--run-id", "w" * 63, "--wp10", "--no-frames"]).run_id == "w" * 63
    for bad in ("a/b", "", "-x", "x y", "." * 3, "w" * 64):
        argv = [*no_id, "--run-id", bad, "--wp10", "--no-frames"]
        assert "--run-id" in parse_error(argv, capsys)
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o"]
    assert "--run-id belongs to --evidence-job" in parse_error([*record, "--run-id", "x"], capsys)
    mev = ["--mev", "t", "--arm", "memory_off", "--round", "1", "--seed", "1", "--out", "o"]
    assert "--wp10 does not take --mev" in parse_error([*mev, "--wp10", "--no-frames"], capsys)


def test_help_documents_the_wp10_exit_rule(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    for flag in ("--wp10", "--capture-patch-base", "--camera NAME=FRAMING[:FRAMES]", "--capture-episodes",
                 "--evidence-job", "--run-id"):
        assert flag in text
    assert "With --wp10 the exit code never encodes the verdict comparison" in text


# --- (a) the capture-patch allowance ----------------------------------------------------------


def git(repo, *args):
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True, capture_output=True, text=True,
    )
    return done.stdout.strip()


def write(repo, path, text):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@pytest.fixture
def patched(tmp_path):
    """An old-repo stand-in: a base commit with the template, then two commits changing only the
    three capture-patch files (as Task 1's commits do)."""
    repo = tmp_path / "wt"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    for path in replay_v3.CAPTURE_PATCH_PATHS:
        write(repo, path, f"// {path} at the base\n")
    write(repo, "UnityProjectV3/Assets/SceneLabV3/Runtime/Other.cs", "// other\n")
    write(repo, "UnityProjectV3/Packages/manifest.json", "{}\n")
    write(repo, "UnityProjectV3/ProjectSettings/ProjectSettings.asset", "x: 1\n")
    write(repo, "scripts/tool.py", "print(1)\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    write(repo, replay_v3.CAPTURE_PATCH_PATHS[0], "// two cameras\n")
    git(repo, "commit", "-q", "-am", "feat: two cameras")
    for path in replay_v3.CAPTURE_PATCH_PATHS[1:]:
        write(repo, path, f"// {path} tests\n")
    git(repo, "commit", "-q", "-am", "test: two cameras")
    return {"repo": repo, "base": base, "archived": redress.template_sha256_at(repo, base)}


def capture_check(world, *, base=None, stored=None, observed=None):
    repo = world["repo"]
    return replay_v3.check_capture_patch(
        repo,
        world["base"] if base is None else base,
        stored_template_sha256=world["archived"] if stored is None else stored,
        observed_template_sha256=(
            redress.template_sha256_dir(repo / "UnityProjectV3") if observed is None else observed
        ),
    )


def test_the_capture_patch_paths_are_task_1s_three_files_the_timeout_the_playback_runner_and_its_guard_test():
    assert replay_v3.CAPTURE_PATCH_PATHS == (
        "UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/DemoFrameCaptureV3.cs",
        "UnityProjectV3/Assets/SceneLabV3/Tests/EditMode/DemoFrameCaptureV3Tests.cs",
        "UnityProjectV3/Assets/SceneLabV3/Tests/PlayMode/DemoFrameCapturePlayModeV3Tests.cs",
        "UnityProjectV3/Assets/SceneLabV3/Tests/PlayMode/ManualEpisodeTests.cs",  # Task 4's [Timeout]
        "UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/EpisodeRunnerV3.cs",  # Task 7's playback branch
        "UnityProjectV3/Assets/SceneLabV3/Tests/EditMode/HumanoidGateCoverageV3Tests.cs",  # Task 7: allowlist entry
    )


def test_capture_patch_accepts_the_base_plus_the_three_files(patched):
    result = capture_check(patched)
    repo = patched["repo"]
    head = git(repo, "rev-parse", "HEAD")
    assert result["failures"] == []
    assert result["base"] == patched["base"] and result["head"] == head and result["base_ref"] == patched["base"]
    assert result["base_template_sha256"] == patched["archived"] == result["stored_template_sha256"]
    assert result["head_template_sha256"] == redress.template_sha256_at(repo, head) != patched["archived"]
    assert result["head_template_sha256"] == result["observed_template_sha256"]
    assert [c["paths"] for c in result["commits"]] == [
        [replay_v3.CAPTURE_PATCH_PATHS[0]], sorted(replay_v3.CAPTURE_PATCH_PATHS[1:])
    ]
    changed = {c["path"]: c for c in result["changed"]}
    assert sorted(changed) == sorted(replay_v3.CAPTURE_PATCH_PATHS)
    first = changed[replay_v3.CAPTURE_PATCH_PATHS[0]]
    assert first["head_blob"] == git(repo, "rev-parse", f"HEAD:{replay_v3.CAPTURE_PATCH_PATHS[0]}")
    assert first["base_blob"] == git(repo, "rev-parse", f"{patched['base']}:{replay_v3.CAPTURE_PATCH_PATHS[0]}")
    assert first["head_sha256"] == hashlib.sha256(b"// two cameras\n").hexdigest()
    assert first["mode"] == "100644"
    # a short base name is resolved to the full commit
    assert capture_check(patched, base=patched["base"][:10])["failures"] == []


def test_capture_patch_for_cameras_needs_the_capture_file_changed(patched):
    repo = patched["repo"]
    observed = redress.template_sha256_dir(repo / "UnityProjectV3")
    check = lambda: replay_v3.check_capture_patch(  # noqa: E731
        repo, patched["base"], stored_template_sha256=patched["archived"],
        observed_template_sha256=redress.template_sha256_dir(repo / "UnityProjectV3"), require_capture_change=True,
    )
    assert observed and check()["failures"] == []
    git(repo, "reset", "-q", "--hard", patched["base"])  # the frozen tree: --camera would be ignored by Unity
    want = [f"{replay_v3.CAPTURE_PATCH_PATHS[0]} is the same at the base and HEAD: --camera needs the capture "
            "patch (the frozen code ignores demo_frames.cameras)"]
    assert check()["failures"] == want
    write(repo, replay_v3.CAPTURE_PATCH_PATHS[1], "// only a test file\n")
    git(repo, "commit", "-q", "-am", "tests only")
    assert check()["failures"] == want


def test_capture_patch_with_no_commits_since_the_base_is_the_frozen_tree(patched):
    repo = patched["repo"]
    git(repo, "reset", "-q", "--hard", patched["base"])
    result = capture_check(patched)
    assert result["failures"] == [] and result["changed"] == [] and result["commits"] == []
    assert result["head_template_sha256"] == patched["archived"]


@pytest.mark.parametrize("change, words", [
    (lambda repo: write(repo, "UnityProjectV3/Assets/SceneLabV3/Runtime/Other.cs", "// changed\n"),
     "changes UnityProjectV3/Assets/SceneLabV3/Runtime/Other.cs, not a capture-patch path"),
    (lambda repo: write(repo, "scripts/tool.py", "print(2)\n"), "changes scripts/tool.py, not a capture-patch path"),
    (lambda repo: write(repo, replay_v3.CAPTURE_PATCH_PATHS[0] + ".meta", "guid: 1\n"),
     "changes UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/DemoFrameCaptureV3.cs.meta, not a capture-patch path"),
    (lambda repo: (repo / replay_v3.CAPTURE_PATCH_PATHS[2]).unlink(), "PlayMode/DemoFrameCapturePlayModeV3Tests.cs is D"),
])
def test_capture_patch_refuses_a_commit_that_changes_anything_else(patched, change, words):
    repo = patched["repo"]
    change(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "more")
    result = capture_check(patched)
    assert any(words in failure for failure in result["failures"]), result["failures"]


def test_capture_patch_refuses_a_file_added_and_later_removed(patched):
    # the tree at HEAD would be fine, but a commit since the base added a file
    repo = patched["repo"]
    write(repo, "UnityProjectV3/Assets/SceneLabV3/Runtime/Extra.cs", "// x\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "add")
    (repo / "UnityProjectV3/Assets/SceneLabV3/Runtime/Extra.cs").unlink()
    git(repo, "commit", "-q", "-am", "remove")
    failures = capture_check(patched)["failures"]
    assert len(failures) == 2 and all("Extra.cs" in f for f in failures)


def test_capture_patch_refuses_an_archived_template_that_is_not_the_bases(patched):
    failures = capture_check(patched, stored="0" * 64)["failures"]
    assert failures == [
        f"the base's template {patched['archived']} (git objects) is not the archived run's {'0' * 64}"
    ]


def test_capture_patch_refuses_a_worktree_that_is_not_head(patched):
    repo = patched["repo"]
    write(repo, "UnityProjectV3/Assets/SceneLabV3/Runtime/Untracked.cs", "// not committed\n")
    failures = capture_check(patched)["failures"]
    assert len(failures) == 1 and failures[0].startswith("the worktree's template ")
    assert "is not the template at HEAD" in failures[0]
    (repo / "UnityProjectV3/Assets/SceneLabV3/Runtime/Untracked.cs").unlink()
    write(repo, replay_v3.CAPTURE_PATCH_PATHS[0], "// edited, not committed\n")
    failures = capture_check(patched)["failures"]
    assert "the worktree has uncommitted changes to tracked files" in failures


def test_capture_patch_refuses_a_base_that_is_not_an_ancestor_or_unknown(patched):
    repo = patched["repo"]
    git(repo, "checkout", "-q", "-b", "side", patched["base"])
    write(repo, "scripts/tool.py", "print(3)\n")
    git(repo, "commit", "-q", "-am", "side")
    side = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    failures = capture_check(patched, base=side)["failures"]
    assert f"{side} is not an ancestor of HEAD" in failures[0]
    unknown = capture_check(patched, base="no-such-ref")["failures"]
    assert len(unknown) == 1 and "no-such-ref" in unknown[0]


def test_capture_patch_refuses_a_merge_commit_since_the_base(patched):
    repo = patched["repo"]
    git(repo, "checkout", "-q", "-b", "side", patched["base"])
    write(repo, replay_v3.CAPTURE_PATCH_PATHS[1], "// side\n")
    git(repo, "commit", "-q", "-am", "side")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "-s", "ours", "--no-edit", "side")
    failures = capture_check(patched)["failures"]
    assert any("is a merge" in f for f in failures)


def test_compare_setup_with_the_capture_patch_wants_heads_template_and_its_checks():
    observed = {"template_sha256": "patched", "unity": "u"}
    stored = {"template_sha256": "archived", "unity": "u"}
    ok = {"failures": [], "head_template_sha256": "patched", "base_template_sha256": "archived"}
    assert replay_v3.compare_setup(observed, stored, capture_patch_result=ok) == []
    assert replay_v3.compare_setup({**observed, "template_sha256": "x"}, stored, capture_patch_result=ok) == [
        "template_sha256: the capture-patched template (HEAD) 'patched', this worktree 'x'"
    ]
    failures = replay_v3.compare_setup(observed, stored, capture_patch_result={**ok, "failures": ["a merge"]})
    assert failures == ["capture_patch: a merge"]
    assert replay_v3.compare_setup({**observed, "unity": "v"}, stored, capture_patch_result=ok) == [
        "unity: stored 'u', this worktree 'v'"
    ]
    # Round 7: a redress tip plus the capture commits is one replay with both checks; the template at HEAD is the one compared
    redress_ok = {"failures": [], "redress_template_sha256": "the-redress-template"}
    assert replay_v3.compare_setup(observed, stored, capture_patch_result=ok, redress_result=redress_ok) == []
    assert replay_v3.compare_setup({**observed, "template_sha256": "x"}, stored, capture_patch_result=ok, redress_result=redress_ok) == [
        "template_sha256: the capture-patched template (HEAD) 'patched', this worktree 'x'"
    ]  # not "the redressed template ...": the redress tip's template is not the worktree's
    both = replay_v3.compare_setup(
        observed, stored, capture_patch_result={**ok, "failures": ["a merge"]},
        redress_result={**redress_ok, "failures": ["the base's template x is not the archived y"]},
    )  # fmt: skip
    assert both == ["redress: the base's template x is not the archived y", "capture_patch: a merge"]
    # the redress alone is as it was
    assert replay_v3.compare_setup({**observed, "template_sha256": "x"}, stored, redress_result=redress_ok) == [
        "template_sha256: the redressed template 'the-redress-template', this worktree 'x'"
    ]


# --- (c) the held worker lock -------------------------------------------------------------------


@pytest.fixture
def fake_lock_modules(monkeypatch):
    """scenelab.ops.worker_lock as replay_v3 imports it, recording which lock is taken."""
    calls = []

    class WorkerLockNotHeld(RuntimeError):
        pass

    def lock(kind):
        @contextmanager
        def take(lane, purpose):
            calls.append((kind, lane, purpose))
            if kind == "held" and calls_state.get("nobody_holds"):
                raise WorkerLockNotHeld("SCENELAB_WORKER_LOCK_HELD=x, but nobody holds the worker lock")
            yield types.SimpleNamespace(rc=0, waited_s=0.0)

        return take

    calls_state = {}
    module = types.ModuleType("scenelab.ops.worker_lock")
    module.held_worker_lock, module.fair_worker_lock = lock("held"), lock("fair")
    module.WorkerLockNotHeld = WorkerLockNotHeld
    for name in ("scenelab", "scenelab.ops"):
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "scenelab.ops.worker_lock", module)
    return calls, calls_state


def test_the_lock_held_variable_is_the_old_repos():
    assert replay_v3.LOCK_HELD_ENV == "SCENELAB_WORKER_LOCK_HELD"
    pytest.importorskip("scenelab")
    from scenelab.contracts.v2.campaign import LOCK_HELD_ENV

    assert replay_v3.LOCK_HELD_ENV == LOCK_HELD_ENV


def test_the_worker_lock_is_the_fair_turn_unless_a_holder_says_it_holds_it(fake_lock_modules, monkeypatch):
    calls, _ = fake_lock_modules
    monkeypatch.delenv(replay_v3.LOCK_HELD_ENV, raising=False)
    with replay_v3._worker_lock("video-replay-x") as hold:
        assert hold.rc == 0
    monkeypatch.setenv(replay_v3.LOCK_HELD_ENV, "isarc27-video:video-wp10-x-a1")
    with replay_v3._worker_lock("video-replay-x"):
        pass
    monkeypatch.setenv(replay_v3.LOCK_HELD_ENV, "")  # empty: nobody said so (as the suite reads it)
    with replay_v3._worker_lock("video-replay-x"):
        pass
    assert calls == [
        ("fair", "isarc27-video", "video-replay-x"),
        ("held", "isarc27-video", "video-replay-x"),
        ("fair", "isarc27-video", "video-replay-x"),
    ]


def test_a_held_lock_nobody_holds_is_a_refusal(fake_lock_modules, monkeypatch):
    _, state = fake_lock_modules
    state["nobody_holds"] = True
    monkeypatch.setenv(replay_v3.LOCK_HELD_ENV, "isarc27-video:video-wp10-x-a1")
    with pytest.raises(replay_v3.Refused, match="nobody holds the worker lock"):
        with replay_v3._worker_lock("video-replay-x"):
            raise AssertionError("the block must not run")


def test_the_suite_keeps_the_holders_variable_and_drops_credentials(monkeypatch, planted_secrets):
    monkeypatch.setenv(replay_v3.LOCK_HELD_ENV, "isarc27-video:video-wp10-x-a1")
    monkeypatch.setenv("TMPDIR", "/mnt/fast/x")
    env = replay_v3.suite_environment()
    assert env[replay_v3.LOCK_HELD_ENV] == "isarc27-video:video-wp10-x-a1"  # the suite takes its held path
    assert not set(planted_secrets) & set(env) and "TMPDIR" not in env
    assert env["DISPLAY"] == ":2"


# --- (d) a run without a record (a WP1 parent) --------------------------------------------------


def parent_dir(tmp_path, job=None, *, summary=True):
    directory = tmp_path / "parent__i27-s2-w1" / "s11-l1"
    directory.mkdir(parents=True)
    job = job if job is not None else {
        "candidate_id": "cand-85b6799ea73b395186b8", "capability": 2, "purpose": "hazard", "seed": 11,
        "task_id": "i27-s2-w1", "scene": {}, "goal": {},
    }
    (directory / "job.json").write_text(json.dumps(job), encoding="utf-8")
    if summary:
        (directory / "summary.json").write_text("{}", encoding="utf-8")
    return directory


def test_evidence_job_record_is_a_record_view_of_the_job_without_a_verdict(tmp_path):
    directory = parent_dir(tmp_path)
    record = replay_v3.evidence_job_record(directory, "wp1-parent-i27-s2-w1-s11")
    assert record["run_id"] == "wp1-parent-i27-s2-w1-s11" and record["task_id"] == "i27-s2-w1"
    assert record["executions"] == [{
        "candidate_id": "cand-85b6799ea73b395186b8", "purpose": "hazard", "seed": 11,
        "evidence_dir": str(directory), "verification": None,
    }]
    assert record["candidates"][0]["candidate_id"] == "cand-85b6799ea73b395186b8"
    assert set(record["unrecorded"]) == {"capability", "candidate_scene_sha256", "goal_sha256"}
    assert record["status"] is None and record["outcome_code"] is None


@pytest.mark.parametrize("job, words", [
    ([1], "not a JSON object"),
    ({"seed": "11", "task_id": "t", "candidate_id": "c", "purpose": "hazard"}, "seed"),
    ({"seed": True, "task_id": "t", "candidate_id": "c", "purpose": "hazard"}, "seed"),
    ({"seed": 11, "candidate_id": "c", "purpose": "hazard"}, "task_id"),
])
def test_evidence_job_record_refuses_a_job_it_cannot_read(tmp_path, job, words):
    with pytest.raises(ValueError, match=words):
        replay_v3.evidence_job_record(parent_dir(tmp_path, job), "wp1-parent-x")


def test_evidence_job_record_needs_job_and_summary(tmp_path):
    with pytest.raises(ValueError, match="no job.json and summary.json"):
        replay_v3.evidence_job_record(parent_dir(tmp_path, summary=False), "wp1-parent-x")
    with pytest.raises(ValueError, match="no job.json and summary.json"):
        replay_v3.evidence_job_record(tmp_path / "missing", "wp1-parent-x")


def test_evidence_presence_wants_what_the_stored_evidence_has(tmp_path):
    stored, replayed = tmp_path / "stored", tmp_path / "replayed"
    for name in ("summary.json", "episode_receipt.json", "contacts.jsonl", "telemetry/actors.csv",
                 "telemetry/rotations.csv", "safety_events.jsonl"):
        write(stored, name, "x")
    for name in ("summary.json", "episode_receipt.json", "telemetry/actors.csv"):
        write(replayed, name, "x")
    got = replay_v3.evidence_presence(stored, replayed)
    assert got["checked"] == ["contacts.jsonl", "episode_receipt.json", "summary.json",
                              "telemetry/actors.csv", "telemetry/rotations.csv"]
    assert got["missing"] == ["contacts.jsonl", "telemetry/rotations.csv"]  # never safety_events.jsonl
    write(replayed, "contacts.jsonl", "")
    write(replayed, "telemetry/rotations.csv", "")
    assert replay_v3.evidence_presence(stored, replayed)["missing"] == []


# --- the WP10 CLI run (old repository's environment) --------------------------------------------


def fake_capture_patch(root, base, *, stored_template_sha256, observed_template_sha256, require_capture_change=False):
    return {
        "base_ref": base, "base": "b" * 40, "head": "h" * 40, "commits": [], "changed": [],
        "base_template_sha256": stored_template_sha256, "head_template_sha256": observed_template_sha256,
        "stored_template_sha256": stored_template_sha256, "observed_template_sha256": observed_template_sha256,
        "allowed_paths": list(replay_v3.CAPTURE_PATCH_PATHS), "failures": [],
    }


def copy_evidence(stored_dir, evidence):
    """What a completed suite leaves that the WP10 checks look for, copied from the stored run."""
    for name in replay_v3.evidence_presence(stored_dir, stored_dir)["checked"]:
        (evidence / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(stored_dir / name, evidence / name)


def f32(value):
    import struct

    return struct.unpack("<f", struct.pack("<f", value))[0]


def drawn(surface):
    """What Task 10's capture writes into frames.json ``visual_overlays`` for one job surface: the polygon and y as
    float32, the fixed material, shader and colour, the triangle count, no collider, not in the telemetry."""
    return {
        "hazard_id": surface["hazard_id"], "source": surface["source"],
        "polygon": [[f32(x), f32(z)] for x, z in surface["polygon"]], "y": f32(surface["y"]),
        "material": "wp10_water_surface_v1", "shader": "Universal Render Pipeline/Lit",
        "color": [f32(0.18), f32(0.40), f32(0.62), 1.0], "triangles": len(surface["polygon"]) - 2,
        "collider": False, "in_telemetry": False,
    }  # fmt: skip


def camera_suite(*, returncode=0, drop=None, after=None, playback=None, overlays=None, redress=None, stray_redress=None):
    """A fake suite: the evidence of the stored run (``suite.stored_dir``, set by the caller) and
    Task 1's camera layout for the job's cameras; ``drop`` removes one staged file and ``after``
    gets the evidence directory to change. A job with ``demo_frames.playback`` also gets Task 7's
    ``<episode>/playback.json`` for the telemetry files it names (``playback=False``: none; a dict:
    fields to change). A job with ``demo_frames.water_surfaces`` gets ``visual_overlays`` in every camera's
    frames.json as Task 10 writes them (``overlays=False``: no key; a function of (camera name, the entries):
    other entries). A job with ``demo_frames.redress_layers`` gets ``redress_layers`` there as Task 18 writes it
    (``redress=False``: no key; a function of (camera name, the record): another record); ``stray_redress`` is a record
    written into every camera's frames.json although the job asked for no layers."""

    def suite(command, *, cwd, env, timeout_s):
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        evidence = Path(command[command.index("--out") + 1])
        copy_evidence(Path(suite.stored_dir), evidence)
        block = job["demo_frames"]
        episodes = block.get("episodes") or replay_v3.expected_episodes(job)
        for episode in episodes:
            for camera in block["cameras"]:
                directory = Path(block["dir"]) / episode / camera["name"]
                directory.mkdir(parents=True)
                indices = replay_v3.camera_indices(camera, block["fps"])
                for k in indices:
                    (directory / f"frame_{k:06d}.png").write_bytes(_png_header(block["width"], block["height"]))
                meta = {
                    "schema_version": replay_v3.CAMERA_FRAMES_SCHEMA, "episode": episode, "camera": camera["name"],
                    "framing": camera["framing"], "capability": job["capability"], "fps": block["fps"],
                    "stride_frames": 50 // block["fps"], "width": block["width"], "height": block["height"],
                    "count": len(indices), "indices": indices, "first_frame_t_s": 0.04, "warmup_renders": 1,
                }
                if camera["framing"] == "top_down_fit":  # Task 4: the box fitted, its source, the image's lie
                    box = camera.get("bounds") or {"center": [0.0, 0.5, 1.0], "size": [6.0, 1.0, 3.0]}
                    orientation = replay_v3.top_orientation(box["size"])
                    right, up = replay_v3.TOP_ORIENTATIONS[orientation]
                    meta.update(bounds_source="explicit" if "bounds" in camera else "scene_entities",
                                bounds_center=box["center"], bounds_size=box["size"], orientation=orientation,
                                image_right_axis=right, image_up_axis=up)
                if "water_surfaces" in block and overlays is not False:
                    entries = [drawn(surface) for surface in block["water_surfaces"]]
                    meta["visual_overlays"] = entries if overlays is None else overlays(camera["name"], entries)
                if "redress_layers" in block and redress is not False:
                    record = {"kept": list(block["redress_layers"]), "deactivated_objects": 31, "reenabled_renderers": 4,
                              "humanoid_avatars": 1, "pedestrian_avatars": 0, "gear_humanoid": 2, "gear_pedestrian": 0}  # fmt: skip
                    meta["redress_layers"] = record if redress is None else redress(camera["name"], record)
                elif "redress_layers" not in block and stray_redress is not None:
                    meta["redress_layers"] = stray_redress
                (directory / "frames.json").write_text(json.dumps(meta), encoding="utf-8")
            if "playback" in block and playback is not False:
                named = {
                    key: {"path": path, "sha256": replay_v3._file_sha256(Path(path))} for key, path in block["playback"].items()
                }
                doc = {
                    "schema_version": "video-wp10-playback/v1", "episode": episode, "rendering": "kinematic_playback",
                    "telemetry": named, "frames_played": 1688, "episode_frames_played": 1501, "parts_driven": [],
                    "parts_following_parent": ["ground"], "telemetry_parts_not_in_scene": [], "missing_samples": [],
                    **(playback or {}),
                }  # fmt: skip
                (Path(block["dir"]) / episode / "playback.json").write_text(json.dumps(doc), encoding="utf-8")
        if drop:
            (Path(block["dir"]) / drop).unlink()
        if after:
            after(evidence)
        return replay_v3.subprocess.CompletedProcess(command, returncode, stdout="", stderr="")

    return suite


def run_wp10(
    monkeypatch, root, tmp_path, capsys, flags, *, suite, verdict="other", name="s31-x", change=None, wp10=True,
    capture_patch=None,
):
    """One CLI run (``--wp10`` unless ``wp10=False``) with a fake suite; returns (exit code,
    replay.json, what was printed). ``verdict``: "other" (a mismatch), None (the stored verdict) or
    a function standing in for ``replayed_verification``; ``change`` edits the stored execution of a
    copy of the record, which the run then reads."""
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    index = record["selection"]["execution_index"]
    stored = record["executions"][index]["verification"]
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", capture_patch or fake_capture_patch)
    suite.stored_dir = record["executions"][index]["evidence_dir"]
    fake_worker(monkeypatch, record, suite)
    if verdict == "other":  # the replay keeps another verdict than the stored one: a mismatch
        other = {**copy.deepcopy(stored), "outcome_code": "SAFETY_VIOLATION_contact"}
        monkeypatch.setattr(replay_v3, "replayed_verification", lambda *_a, **_k: other)
    elif callable(verdict):
        monkeypatch.setattr(replay_v3, "replayed_verification", verdict)
    if change is not None:
        changed = copy.deepcopy(record)
        change(changed["executions"][index])
        path = tmp_path / "changed-record.json"
        path.write_text(json.dumps(changed), encoding="utf-8")
    capsys.readouterr()
    out = root / "raw" / "wp10" / name / "a1"
    code = cli(out, *(["--wp10"] if wp10 else []), *flags, seed=seed, record=path)
    printed = capsys.readouterr()
    text = (printed.out + printed.err).replace(str(tmp_path), "<tmp>")
    return code, json.loads((out / "replay.json").read_text(encoding="utf-8")), text


def test_wp10_a_mismatch_exits_0_and_prints_no_verdict(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite())
    assert code == 0 == replay["exit_code"]
    assert replay["match"] is False  # replay.json keeps the comparison
    assert replay["replayed_verdict"]["outcome_code"] == "SAFETY_VIOLATION_contact"
    assert replay["acceptance"] == "wp10_r199_first_complete"
    assert replay["wp10"] == {
        "complete": True, "problems": [], "notes": [], "evidence": replay["wp10"]["evidence"],
        "telemetry_extent": replay["wp10"]["telemetry_extent"],
    }
    assert replay["wp10"]["telemetry_extent"]["cut_short"] == [] and replay["wp10"]["telemetry_extent"]["files"]
    assert replay["wp10"]["evidence"]["missing"] == []
    assert printed.strip() == "replay_v3: wp10 complete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed)
    # the cameras went into the job; the camera report replaced frames_report
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    assert job["demo_frames"]["cameras"] == [
        {"name": "top", "framing": "top_down_fit", "frames": "all"},
        {"name": "follow", "framing": "follow", "frames": [3, 7]},
    ]
    assert job["demo_frames"]["episodes"] == ["hazard"]
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]
    frames_block = replay["frames"]
    assert frames_block["layout"] == "cameras" and frames_block["ok"] is True
    assert frames_block["episodes"]["hazard"]["top"]["files"] == 750
    assert replay["frames_capture"]["cameras"] == job["demo_frames"]["cameras"]
    assert replay["frames_capture"]["episodes"] == ["hazard"]
    assert replay["frames_capture"]["staging"]["verified"] is True
    sums = (root / "raw" / "wp10" / "s31-x" / "a1" / "frames.sha256").read_text().splitlines()
    assert len(sums) == 750 + 1 + 2 + 1 and sums[0].endswith("  frames/hazard/follow/frame_000003.png")
    assert replay["capture_patch"]["failures"] == [] and replay["setup_checks"]["capture_patch"]["base_ref"] == "base-commit"
    assert replay["telemetry"]["status"] == "identical"


def test_wp10_a_match_exits_0_the_same_way(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(), verdict=None)
    assert code == 0 and replay["match"] is True and not SEALED_WORDS.search(printed)


@pytest.mark.parametrize("suite, problem", [
    (camera_suite(drop="hazard/follow/frame_000007.png"), "frames"),
    (camera_suite(returncode=-9), "the suite was killed by signal 9"),
])
def test_wp10_incomplete_frames_or_suite_exit_4_and_print_no_verdict(
    root, calendar, monkeypatch, tmp_path, capsys, suite, problem
):
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=suite)
    assert code == 4 == replay["exit_code"] and replay["wp10"]["complete"] is False
    assert any(p.startswith(problem) for p in replay["wp10"]["problems"]), replay["wp10"]["problems"]
    assert printed.strip() == "replay_v3: wp10 incomplete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed)


def test_wp10_missing_evidence_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    suite = camera_suite(after=lambda evidence: shutil.rmtree(evidence / "telemetry"))
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=suite)
    assert code == 4 and replay["wp10"]["complete"] is False
    missing = replay["wp10"]["evidence"]["missing"]
    assert missing and all(name.startswith("telemetry/") for name in missing)
    assert replay["wp10"]["problems"] == [f"evidence: missing {missing}"]
    assert not SEALED_WORDS.search(printed)


def test_wp10_no_frames_baseline_needs_no_patch_and_ignores_the_comparison(root, calendar, monkeypatch, tmp_path, capsys):
    def suite(command, *, cwd, env, timeout_s):
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        assert "demo_frames" not in job
        copy_evidence(Path(suite.stored_dir), Path(command[command.index("--out") + 1]))
        return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, ["--no-frames"], suite=suite)
    assert code == 0 and replay["match"] is False and replay["capture"] == "none"
    assert "capture_patch" not in replay and replay["acceptance"] == "wp10_r199_first_complete"
    assert not SEALED_WORDS.search(printed)


def test_wp10_dry_run_prints_the_camera_job_and_no_verdict(root, calendar, no_unity, monkeypatch, capsys):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    out = root / "raw" / "wp10" / "dry"
    assert cli(out, "--wp10", "--dry-run", *CAMERA_FLAGS, seed=seed, record=path) == 0
    text = capsys.readouterr().out
    printed = json.loads(text)
    assert printed["job"]["demo_frames"]["cameras"][1] == {"name": "follow", "framing": "follow", "frames": [3, 7]}
    assert printed["job"]["demo_frames"]["episodes"] == ["hazard"]
    assert printed["diff_keys"] == ["demo_frames", "summary_path"]
    assert printed["checks"]["capture_patch"]["failures"] == [] and printed["checks"]["failures"] == []
    assert not re.search(r"outcome|verdict|passed|predicate", text) and not out.exists()
    assert printed["job"]["goal"]["withheld_in_wp10_mode"] is True  # the task's expected outcomes
    assert len(printed["job"]["goal"]["sha256"]) == 64


def test_wp10_refuses_capture_episodes_the_job_does_not_run(root, calendar, no_unity, monkeypatch, capsys):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    flags = [*CAMERA_FLAGS[:-1], "hazard,flood"]
    assert cli(root / "raw" / "wp10" / "x", "--wp10", *flags, seed=seed, record=path) == 2
    assert "not an episode of this job" in capsys.readouterr().err


def test_wp10_a_failed_capture_patch_check_is_a_refusal(root, calendar, no_unity, monkeypatch, capsys):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    monkeypatch.setattr(
        replay_v3, "check_capture_patch",
        lambda *a, **k: {**fake_capture_patch(*a, **k), "failures": ["commit 1234 changes x, not a capture-patch path"]},
    )
    out = root / "raw" / "wp10" / "x"
    assert cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path) == 2
    assert "capture_patch: commit 1234 changes x" in capsys.readouterr().err and not out.exists()


SUITE_FAILURE = {"predicates": {"build_and_episode": False}, "compile_fidelity": False, "control_passed": False,
                 "outcome_code": None, "control_outcome_code": None, "safety_violation": None, "error": "build failed"}


@pytest.mark.parametrize("change", [
    lambda e: e.update(verification=None),
    lambda e: e.pop("verification"),
    lambda e: e.update(verification={**e["verification"], "predicates": {}}),
    lambda e: e.update(verification=dict(SUITE_FAILURE)),
], ids=["none", "absent", "no-predicates", "suite-failure"])
def test_ruling_a_wp10_goes_on_over_a_stored_verdict_it_cannot_compare(root, calendar, monkeypatch, tmp_path, capsys, change):
    """No WP10 replay is picked or refused by a verdict: the problem is recorded, the comparison skipped."""
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(), verdict=None, change=change
    )
    assert code == 0 == replay["exit_code"] and replay["wp10"]["complete"] is True
    assert replay["frames"]["ok"] is True and replay["frames"]["episodes"]["hazard"]["top"]["files"] == 750
    assert replay["stored_verdict_problem"] and replay["match"] is None
    assert replay["metrics_differing"] is None and replay["predicates_differing"] is None
    assert replay["replayed_verdict"] is not None  # the replay's own verdict is still recorded
    assert printed.strip() == "replay_v3: wp10 complete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed)


def test_ruling_a_outside_wp10_the_stored_verdict_still_refuses(root, calendar, no_unity, tmp_path, capsys):
    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    record["executions"][0]["verification"] = dict(SUITE_FAILURE)
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert cli(root / "raw" / "x", record=path) == 2 and "suite-failure" in capsys.readouterr().err


def raising_verifier(*_args, **_kwargs):
    raise replay_v3.Incomplete("harness_defect: verifier raised RuntimeError: outcome_code missing")


def test_ruling_b_wp10_a_verifier_that_raises_is_recorded_not_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(), verdict=raising_verifier
    )
    assert code == 0 and replay["wp10"]["complete"] is True and replay["wp10"]["problems"] == []
    assert replay["infra_error"].startswith("harness_defect: verifier raised")
    assert replay["wp10"]["notes"] == [replay["infra_error"]]
    assert replay["replayed_verdict"] is None and replay["frames"]["ok"] is True
    assert printed.strip().startswith("replay_v3: wp10 complete:") and not SEALED_WORDS.search(printed)


@pytest.mark.parametrize("step, label", [("_metrics_differing", "comparing metrics"), ("predicates_differing", "comparing predicates")])
def test_ruling_b_wp10_a_failed_comparison_is_recorded_not_incomplete(
    root, calendar, monkeypatch, tmp_path, capsys, step, label
):
    def broken(*_args, **_kwargs):
        raise RuntimeError("outcome_code")

    monkeypatch.setattr(replay_v3, step, broken)
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite())
    assert code == 0 and replay["wp10"]["complete"] is True
    assert replay["post_run_problems"] == [f"{label}: RuntimeError: outcome_code"] == replay["wp10"]["notes"]
    assert not SEALED_WORDS.search(printed)


def test_ruling_b_outside_wp10_a_verifier_or_comparison_failure_is_still_incomplete(
    root, calendar, monkeypatch, tmp_path, capsys
):
    def write(command, *, cwd, env, timeout_s):
        return _suite_writing_frames(command, cwd=cwd, env=env, timeout_s=timeout_s)

    write.stored_dir = None
    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, [], suite=write, verdict=raising_verifier, wp10=False)
    assert code == 4 and "wp10" not in replay
    monkeypatch.setattr(replay_v3, "_metrics_differing", lambda *_a: 1 / 0)
    code, replay, _ = run_wp10(
        monkeypatch, root, tmp_path / "again", capsys, [], suite=write, verdict=None, wp10=False, name="again"
    )
    assert code == 4 and replay["post_run_problems"][0].startswith("comparing metrics: ZeroDivisionError")


def test_wp10_an_unexpected_error_before_the_launch_is_a_refusal(root, calendar, monkeypatch, tmp_path, capsys):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    fake_worker(monkeypatch, record, camera_suite())

    def broken(*_args, **_kwargs):
        raise RuntimeError("outcome_code")

    monkeypatch.setattr(replay_v3, "suite_command", broken)  # after the checks, before the lock
    out = root / "raw" / "wp10" / "pre" / "a1"
    assert cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path) == 2
    err = capsys.readouterr().err.replace(str(tmp_path), "<tmp>")
    assert err.strip() == (
        "replay_v3: refused: internal error before any launch (RuntimeError); traceback in "
        "<tmp>/video/raw/wp10/pre/a1/replay_v3.traceback.txt"
    )
    assert "outcome_code" in (out / "replay_v3.traceback.txt").read_text()
    assert not SEALED_WORDS.search(err)


def test_a_lock_purpose_longer_than_the_lock_token_is_refused_before_the_lock(root, calendar, no_unity, tmp_path, capsys):
    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    record["run_id"] = "s31-" + "x" * 64  # video-replay-<id> is 81 characters
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    out = root / "raw" / "x"
    assert cli(out, "--dry-run", record=path) == 2
    assert "is not a lock token" in capsys.readouterr().err and not out.exists()


def test_the_lock_token_and_the_run_id_fit_the_old_repos_lock():
    assert replay_v3.RUN_ID.fullmatch("w" * 63) and not replay_v3.RUN_ID.fullmatch("w" * 64)
    assert replay_v3.LOCK_TOKEN.fullmatch("video-diagnostic-" + "w" * 63)
    assert not replay_v3.LOCK_TOKEN.fullmatch("video-diagnostic-" + "w" * 64)
    pytest.importorskip("scenelab")
    from scenelab.ops import worker_lock

    assert worker_lock._TOKEN.pattern == f"^{replay_v3.LOCK_TOKEN.pattern}$"


def test_wp10_an_unexpected_error_is_sealed_and_kept_under_out(root, calendar, monkeypatch, tmp_path, capsys):
    def suite(command, *, cwd, env, timeout_s):
        raise KeyError("outcome_code")

    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    fake_worker(monkeypatch, record, suite)
    out = root / "raw" / "wp10" / "err" / "a1"
    assert cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path) == 4
    err = capsys.readouterr().err.replace(str(tmp_path), "<tmp>")
    assert err.strip() == "replay_v3: wp10 incomplete: <tmp>/video/raw/wp10/err/a1/replay_v3.traceback.txt"
    assert STATUS_LINE.fullmatch(err.strip().replace("<tmp>", str(tmp_path)))
    trace = (out / "replay_v3.traceback.txt").read_text()
    assert "KeyError" in trace and "outcome_code" in trace


def test_wp10_a_held_lock_nobody_holds_is_refused(root, calendar, monkeypatch, tmp_path, capsys):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    fake_worker(monkeypatch, record, camera_suite())

    @contextmanager
    def not_held(purpose):
        raise replay_v3.Refused("held worker lock: nobody holds the worker lock")
        yield  # pragma: no cover

    monkeypatch.setattr(replay_v3, "_worker_lock", not_held)
    out = root / "raw" / "wp10" / "held"
    assert cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path) == 2
    assert "nobody holds the worker lock" in capsys.readouterr().err
    assert not (out / "replay.json").exists()


def test_wp10_records_the_held_lock(root, calendar, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv(replay_v3.LOCK_HELD_ENV, "isarc27-video:video-wp10-s31-x-a1")
    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite())
    assert code == 0
    assert replay["suite"]["lock_mode"] == "held"
    assert replay["suite"]["lock_holder"] == "isarc27-video:video-wp10-s31-x-a1"


def test_a_default_run_records_no_wp10_fields(root, calendar, monkeypatch, tmp_path):
    code, replay, _, _ = _run_with(monkeypatch, root, tmp_path, _suite_writing_frames)
    assert code == 0
    for key in ("acceptance", "wp10", "capture_patch", "verification", "evidence_job"):
        assert key not in replay
    assert "lock_mode" not in replay["suite"] and "capture_patch" not in replay["setup_checks"]


# --- (d) the parent input, end to end (old repository's environment) ---------------------------


def stored_as_parent(record, tmp_path):
    """The stored execution's evidence copied as a record-less run (WP1 parent layout)."""
    index = record["selection"]["execution_index"]
    source = Path(record["executions"][index]["evidence_dir"])
    directory = tmp_path / "raw-parents" / "parent__x" / "s11-l1"
    directory.mkdir(parents=True)
    names = ["job.json", *replay_v3.evidence_presence(source, source)["checked"]]
    for name in names:
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, directory / name)
    return directory


def run_parent(monkeypatch, root, tmp_path, capsys, flags, *, seed=None, suite=None):
    path, job_seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    directory = stored_as_parent(record, tmp_path)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    suite = suite or camera_suite()
    suite.stored_dir = directory
    fake_worker(monkeypatch, record, suite)

    def no_verifier(*_a, **_k):
        raise AssertionError("no verdict is recomputed for a run without a record")

    monkeypatch.setattr(replay_v3, "replayed_verification", no_verifier)
    capsys.readouterr()
    out = root / "raw" / "wp10" / "wp1-parent-x-s11" / "a1"
    code = main([
        "--evidence-job", str(directory), "--run-id", "wp1-parent-x-s11", "--seed", str(seed or job_seed),
        "--out", str(out), "--wp10", *flags,
    ])
    printed = capsys.readouterr()
    replay = json.loads((out / "replay.json").read_text()) if (out / "replay.json").is_file() else None
    return code, replay, (printed.out + printed.err).replace(str(tmp_path), "<tmp>"), directory


def test_parent_replay_reads_the_evidence_job_and_computes_no_verdict(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed, directory = run_parent(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS)
    assert code == 0 == replay["exit_code"] and replay["wp10"]["complete"] is True
    assert replay["verification"] == {"status": "not_computed", "reason": "no run record (WP1 parent)"}
    assert replay["record"] is None and replay["execution_index"] is None
    assert replay["stored_verdict"] is None and replay["replayed_verdict"] is None and replay["match"] is None
    assert replay["predicates_differing"] is None and replay["metrics_differing"] is None
    assert replay["evidence_job"]["dir"] == str(directory) and replay["evidence_job"]["run_id"] == "wp1-parent-x-s11"
    assert replay["evidence_job"]["job"]["path"] == str(directory / "job.json")
    assert replay["jobs"]["original"]["path"] == str(directory / "job.json")
    assert replay["setup_checks"]["failures"] == []
    assert replay["setup_checks"]["stored"]["template_sha256"] == json.loads((directory / "summary.json").read_text())["template_sha256"]
    assert replay["telemetry"]["stored_dir"] == str(directory) and replay["telemetry"]["status"] == "identical"
    assert replay["suite"]["lock_purpose"] == "video-replay-wp1-parent-x-s11"
    assert not SEALED_WORDS.search(printed)


def test_parent_replay_checks_the_seed_against_the_evidence_job(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed, directory = run_parent(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, seed=11)
    assert code == 2 and replay is None
    assert "--seed 11 is not the job seed" in printed and str(directory / "job.json").replace(str(tmp_path), "<tmp>") in printed


def test_parent_replay_without_a_suite_summary_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    suite = camera_suite(after=lambda evidence: (evidence / "summary.json").unlink())
    code, replay, printed, _ = run_parent(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=suite)
    assert code == 4 and replay["wp10"]["complete"] is False
    assert replay["infra_error"].startswith("harness_defect: no summary.json")  # exit 0, no summary
    assert replay["wp10"]["problems"] == [f"summary: {replay['infra_error']}", "evidence: missing ['summary.json']"]
    assert replay["wp10"]["notes"] == []  # counted, not repeated as a note
    assert not SEALED_WORDS.search(printed)


def test_parent_replay_with_a_functional_suite_exit_and_complete_artefacts_is_complete(
    root, calendar, monkeypatch, tmp_path, capsys
):
    code, replay, printed, _ = run_parent(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(returncode=2)
    )
    assert code == 0 and replay["wp10"]["complete"] is True and replay["wp10"]["problems"] == []
    assert replay["wp10"]["notes"] == ["the suite exited 2 (its artefacts are complete)"]
    assert replay["infra_error"] is None and replay["verification"]["status"] == "not_computed"
    assert not SEALED_WORDS.search(printed)


def test_build_replay_job_adds_only_the_camera_keys_it_is_given_never_a_null(record, root, tmp_path):
    pytest.importorskip("scenelab")
    original = json.loads(stored_job_or_skip(record).read_bytes())
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    cameras = [{"name": "top", "framing": "top_down_fit", "frames": "all"}]
    job = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, cameras=cameras)
    assert job["demo_frames"]["cameras"] == cameras and "episodes" not in job["demo_frames"]  # absent, not null
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]
    both = build_replay_job(
        record, 0, JOB_SEED, staging, evidence_dir=evidence, cameras=cameras, capture_episodes=["hazard"]
    )
    assert both["demo_frames"]["episodes"] == ["hazard"]
    plain = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence)
    assert set(plain["demo_frames"]) == {"dir", "fps", "width", "height", "max_frames"}
    for bad in ({"cameras": [{**cameras[0], "extra": 1}]}, {"cameras": [], "capture_episodes": None}):
        with pytest.raises(ValueError):
            build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, **bad)
    with pytest.raises(ValueError, match="need a capturing job"):
        build_replay_job(record, 0, JOB_SEED, None, evidence_dir=evidence, capture=False, cameras=cameras)



# --- Task 5: --camera-bounds, artefact-based completeness, --expect-evidence-dir, status line -------

# The one status line a --wp10 launch ends with (the driver parses it): stderr, the last line.
STATUS_LINE = re.compile(r"replay_v3: wp10 (complete|incomplete): (/\S.*)")
BOUNDS_FLAGS = (*CAMERA_FLAGS, "--camera-bounds", "top=0.5,0,26,5.3,1.75,52.5")


def test_parse_camera_bounds_reads_a_box():
    assert replay_v3.parse_camera_bounds("top=0.5,0,26,5.3,1.75,52.5") == (
        "top", {"center": [0.5, 0.0, 26.0], "size": [5.3, 1.75, 52.5]}
    )
    assert replay_v3.parse_camera_bounds("t2=-1e2,0,1,2,0,2")[1] == {"center": [-100.0, 0.0, 1.0], "size": [2.0, 0.0, 2.0]}


@pytest.mark.parametrize("text", [
    "top", "top=", "=0,0,0,1,1,1", "Top=0,0,0,1,1,1", "top=0,0,0,1,1", "top=0,0,0,1,1,1,1", "top=0,0,0,1,1,x",
    "top=nan,0,0,1,1,1", "top=0,0,0,inf,1,1", "top=0,0,0,0,1,1", "top=0,0,0,1,-1,1", "top=0,0,0,1,1,0", "top=0,,0,1,1,1",
    "top=1e39,0,0,1,1,1",  # finite in float64, infinite as the C# float Unity parses it into
    "top=0,0,0,1e-46,1,1",  # > 0 in float64, 0 as a float32
])
def test_parse_camera_bounds_refuses_what_task_4_refuses(text):
    with pytest.raises(argparse.ArgumentTypeError, match="--camera-bounds"):
        replay_v3.parse_camera_bounds(text)


def test_camera_bounds_go_into_their_top_down_fit_camera(capsys):
    args = parse(*CAMERA_FLAGS[:6], "--camera-bounds", "top=0.5,0,26,5.3,1.75,52.5")
    assert args.camera == [
        {"name": "top", "framing": "top_down_fit", "frames": "all",
         "bounds": {"center": [0.5, 0.0, 26.0], "size": [5.3, 1.75, 52.5]}},
        {"name": "follow", "framing": "follow", "frames": [3, 7]},
    ]
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o", *CAMERA_FLAGS[:6]]
    box = "0,0,0,1,1,1"
    assert "bounds go only on a top_down_fit camera" in parse_error([*record, "--camera-bounds", f"follow={box}"], capsys)
    assert "no such --camera" in parse_error([*record, "--camera-bounds", f"side={box}"], capsys)
    twice = ["--camera-bounds", f"top={box}", "--camera-bounds", f"top={box}"]
    assert "--camera-bounds names top twice" in parse_error([*record, *twice], capsys)
    plain = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o"]
    assert "--camera-bounds needs --camera" in parse_error([*plain, "--camera-bounds", f"top={box}"], capsys)
    assert "--camera-bounds needs --camera" in parse_error([*plain, "--no-frames", "--camera-bounds", f"top={box}"], capsys)


def test_expect_evidence_dir_belongs_to_record(capsys):
    assert parse("--expect-evidence-dir", "/x").expect_evidence_dir == Path("/x")
    assert parse().expect_evidence_dir is None
    mev = ["--mev", "t", "--arm", "memory_off", "--round", "1", "--seed", "1", "--out", "o"]
    assert "--expect-evidence-dir belongs to --record" in parse_error([*mev, "--expect-evidence-dir", "/x"], capsys)
    parent = ["--evidence-job", "d", "--run-id", "wp1-x", "--seed", "1", "--out", "o", "--wp10", "--no-frames"]
    assert "--expect-evidence-dir belongs to --record" in parse_error([*parent, "--expect-evidence-dir", "/x"], capsys)


def test_expect_evidence_dir_refuses_another_directory_before_anything_runs(root, calendar, no_unity, tmp_path, capsys):
    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    recorded = record["executions"][record["selection"]["execution_index"]]["evidence_dir"]
    out = root / "raw" / "x"
    other = str(Path(recorded).parent / "execution-9")
    assert cli(out, "--dry-run", "--expect-evidence-dir", other) == 2
    err = capsys.readouterr().err
    assert f"--expect-evidence-dir {other}: execution 0 of {record['run_id']} has evidence_dir {recorded}" in err
    assert not out.exists()


def test_expect_evidence_dir_accepts_the_same_directory_by_another_spelling(root, calendar, no_unity, tmp_path, capsys):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    recorded = Path(record["executions"][record["selection"]["execution_index"]]["evidence_dir"])
    link = tmp_path / "link"
    link.symlink_to(recorded.parent)
    for spelling in (str(recorded), str(recorded) + "/", str(link / recorded.name), str(recorded / ".." / recorded.name)):
        assert cli(root / "raw" / "x", "--dry-run", "--expect-evidence-dir", spelling, seed=seed, record=path) == 0
    capsys.readouterr()


def test_verdict_never_raises_on_malformed_stored_predicates():
    for predicates in ("abc", 7, [1, 2], None, [["a", True]]):
        view = replay_v3.verdict({"predicates": predicates, "compile_fidelity": True})
        assert view["predicates"] == {} and view["passed"] is False
    assert replay_v3.verdict({"predicates": {"a": 1}, "compile_fidelity": True})["predicates"] == {"a": True}


def write_telemetry(directory, name, last_t, *, header="frame,t,actor_id,pose_x"):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    times = [-2, 0, 15, last_t] if last_t is not None else []
    path.write_text(header + "\n" + "".join(f"{i},{t},ball,0.5\n" for i, t in enumerate(times)), encoding="utf-8")
    return path


def test_telemetry_extent_finds_a_replay_cut_short(tmp_path):
    stored, replayed = tmp_path / "stored", tmp_path / "replayed"
    for side, last in ((stored, 30), (replayed, 30)):
        write_telemetry(side, "telemetry/actors.csv", last)
        write_telemetry(side, "telemetry/rotations.csv", last)
    extent = replay_v3.telemetry_extent(stored, replayed)
    assert extent["cut_short"] == [] and extent["unreadable"] == [] and extent["unchecked"] == []
    assert extent["files"]["telemetry/actors.csv"] == {"stored_last_t": 30.0, "replayed_last_t": 30.0}
    write_telemetry(replayed, "telemetry/actors.csv", 29.48)
    (replayed / "telemetry/actors.csv").write_text(
        (replayed / "telemetry/actors.csv").read_text() + "5,29.5,ba", encoding="utf-8"
    )  # a last line cut mid-row by a killed writer: its time still counts when it parses
    extent = replay_v3.telemetry_extent(stored, replayed)
    assert extent["cut_short"] == ["telemetry/actors.csv"]
    assert extent["files"]["telemetry/actors.csv"] == {"stored_last_t": 30.0, "replayed_last_t": 29.5}


def test_telemetry_extent_unreadable_and_unchecked_files(tmp_path):
    stored, replayed = tmp_path / "stored", tmp_path / "replayed"
    write_telemetry(stored, "telemetry/actors.csv", 30)
    write_telemetry(stored, "telemetry/rotations.csv", 30)
    write_telemetry(stored, "telemetry/joints.csv", 30, header="frame,time,joint")  # no t column: not checked
    write_telemetry(replayed, "telemetry/actors.csv", None)  # a header only
    write_telemetry(replayed, "telemetry/joints.csv", 30, header="frame,time,joint")
    extent = replay_v3.telemetry_extent(stored, replayed)
    assert extent["unreadable"] == ["telemetry/actors.csv"]  # no episode time in it
    assert extent["unchecked"] == ["telemetry/joints.csv"]  # the stored file has no t column
    assert "telemetry/rotations.csv" not in extent["files"]  # missing: evidence_presence's to report
    (replayed / "telemetry/actors.csv").write_bytes(b"\xff\xfe")
    assert replay_v3.telemetry_extent(stored, replayed)["unreadable"] == ["telemetry/actors.csv"]


def test_the_wp10_completeness_rule():
    ok = {
        "timed_out": False, "timeout_s": 922.8, "returncode": 0, "summary_problem": None,
        "presence": {"missing": []}, "extent": {"cut_short": [], "unreadable": [], "files": {}},
        "frames_info": {"ok": True, "problems": []},
    }
    assert replay_v3.wp10_problems(**ok) == []
    assert replay_v3.wp10_problems(**{**ok, "returncode": 2}) == []  # a functional exit decides nothing
    assert replay_v3.wp10_problems(**{**ok, "returncode": 1}) == []
    cases = [
        ({"timed_out": True, "returncode": -1}, ["suite_timeout: no result within 922.8 s"]),
        ({"returncode": -9}, ["the suite was killed by signal 9"]),
        ({"summary_problem": "unity_crash: malformed summary (x)"}, ["summary: unity_crash: malformed summary (x)"]),
        ({"presence": {"missing": ["contacts.jsonl"]}}, ["evidence: missing ['contacts.jsonl']"]),
        ({"presence": {"missing": None}}, ["evidence: the check did not complete"]),
        ({"extent": {"cut_short": ["telemetry/actors.csv"], "unreadable": [],
                     "files": {"telemetry/actors.csv": {"stored_last_t": 30.0, "replayed_last_t": 29.5}}}},
         ["telemetry: telemetry/actors.csv ends at t=29.5, the stored run at t=30.0"]),
        ({"extent": {"cut_short": [], "unreadable": ["telemetry/actors.csv"], "files": {}}},
         ["telemetry: telemetry/actors.csv has no episode time"]),
        ({"extent": None}, ["telemetry: the check did not complete"]),
        ({"frames_info": {"ok": False, "problems": ["a", "b"]}}, ["frames: 2 problem(s)"]),
        ({"frames_info": {"ok": False, "problems": []}}, ["frames: the check did not complete"]),
    ]
    for change, problems in cases:
        assert replay_v3.wp10_problems(**{**ok, **change}) == problems, change


def test_wp10_a_functional_suite_exit_after_complete_artefacts_is_complete_even_over_a_suite_failure_verdict(
    root, calendar, monkeypatch, tmp_path, capsys
):
    """Final review I1: a faithful replay of a stored suite-failure exits non-zero again; its
    artefacts decide, never the exit code, so render_failed never follows a verdict class."""
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(returncode=2), verdict=None,
        change=lambda e: e.update(verification=dict(SUITE_FAILURE)),
    )
    assert code == 0 and replay["wp10"]["complete"] is True and replay["wp10"]["problems"] == []
    assert replay["suite"]["returncode"] == 2 and "the suite exited 2 (its artefacts are complete)" in replay["wp10"]["notes"]
    assert printed.strip() == "replay_v3: wp10 complete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed)


def cut_actors(evidence, last_t=29.48):
    """A hazard episode cut short: the replayed actors.csv loses every row after ``last_t``."""
    path = evidence / "telemetry" / "actors.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    t = lines[0].split(",").index("t")
    path.write_text("\n".join([lines[0], *(l for l in lines[1:] if float(l.split(",")[t]) <= last_t)]) + "\n")


@pytest.mark.parametrize("returncode", [0, 2])
def test_wp10_a_hazard_episode_cut_short_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys, returncode):
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(returncode=returncode, after=cut_actors)
    )
    assert code == 4 and replay["wp10"]["complete"] is False
    assert replay["wp10"]["problems"] == ["telemetry: telemetry/actors.csv ends at t=29.48, the stored run at t=30.0"]
    assert replay["wp10"]["telemetry_extent"]["cut_short"] == ["telemetry/actors.csv"]
    assert printed.strip() == "replay_v3: wp10 incomplete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed)


def test_wp10_no_frames_baseline_cut_short_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    def suite(command, *, cwd, env, timeout_s):
        evidence = Path(command[command.index("--out") + 1])
        copy_evidence(Path(suite.stored_dir), evidence)
        cut_actors(evidence, 12.0)
        return replay_v3.subprocess.CompletedProcess(command, 2, stdout="", stderr="")

    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, ["--no-frames"], suite=suite)
    assert code == 4 and replay["wp10"]["problems"] == [
        "telemetry: telemetry/actors.csv ends at t=12.0, the stored run at t=30.0"
    ]
    assert not SEALED_WORDS.search(printed)


@pytest.mark.parametrize("summary_change, returncode, words", [
    ({"attention": "the harness asks for a look"}, 0, "summary: harness_defect: the harness asks for a look"),
    ({"infra_reason": "editor_hang", "error": "x"}, 3, "summary: unity_crash (editor_hang, retryable)"),
    ({"worker_seconds": -1}, 0, "summary: harness_defect: summary worker_seconds is invalid"),
])
def test_wp10_a_summary_that_reports_an_infrastructure_stop_is_incomplete(
    root, calendar, monkeypatch, tmp_path, capsys, summary_change, returncode, words
):
    def change(evidence):
        path = evidence / "summary.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **summary_change}), encoding="utf-8")

    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(returncode=returncode, after=change)
    )
    assert code == 4 and replay["wp10"]["problems"][0].startswith(words), replay["wp10"]["problems"]
    assert not SEALED_WORDS.search(printed)


def test_wp10_an_unreadable_summary_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    suite = camera_suite(after=lambda evidence: (evidence / "summary.json").write_text("{not json"))
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=suite)
    assert code == 4 and replay["wp10"]["problems"][0].startswith("summary: unity_crash: malformed summary")
    assert not SEALED_WORDS.search(printed)


def test_wp10_a_timeout_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    complete = camera_suite()

    def slow(command, *, cwd, env, timeout_s):  # everything written, then the clock ran out
        complete.stored_dir = slow.stored_dir
        complete(command, cwd=cwd, env=env, timeout_s=timeout_s)
        raise replay_v3.subprocess.TimeoutExpired(command, timeout_s)

    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=slow)
    assert code == 4 and replay["wp10"]["problems"][0].startswith("suite_timeout: no result within")
    assert replay["wp10"]["notes"] == []  # the timeout is counted once, not repeated as a note
    assert not SEALED_WORDS.search(printed)


def test_wp10_malformed_stored_predicates_never_decide(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite(), verdict=None,
        change=lambda e: e["verification"].update(predicates="abc"),
    )
    assert code == 0 and replay["wp10"]["complete"] is True and replay["stored_verdict_problem"]
    assert replay["stored_verdict"]["predicates"] == {} and replay["match"] is None
    assert not SEALED_WORDS.search(printed)


def test_wp10_explicit_bounds_reach_the_job_and_the_report(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, BOUNDS_FLAGS, suite=camera_suite())
    assert code == 0 and replay["frames"]["ok"] is True
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    top = job["demo_frames"]["cameras"][0]
    assert top["bounds"] == {"center": [0.5, 0.0, 26.0], "size": [5.3, 1.75, 52.5]}
    assert "bounds" not in job["demo_frames"]["cameras"][1]
    assert replay["frames_capture"]["cameras"][0]["bounds"] == top["bounds"]
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]


def test_wp10_a_box_other_than_the_requested_one_is_incomplete(root, calendar, monkeypatch, tmp_path, capsys):
    complete = camera_suite()

    def scene_box(command, *, cwd, env, timeout_s):  # Unity fitted the scene's entities instead
        complete.stored_dir = scene_box.stored_dir
        done = complete(command, cwd=cwd, env=env, timeout_s=timeout_s)
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        path = Path(job["demo_frames"]["dir"]) / "hazard" / "top" / "frames.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "bounds_source": "scene_entities"}))
        return done

    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, BOUNDS_FLAGS, suite=scene_box)
    assert code == 4 and "hazard/top: bounds_source 'scene_entities', not 'explicit'" in replay["frames"]["problems"]
    assert not SEALED_WORDS.search(printed)


def test_wp10_every_launch_ends_with_exactly_one_status_line(root, calendar, monkeypatch, tmp_path, capsys):
    for name, suite in (("ok", camera_suite()), ("bad", camera_suite(drop="hazard/top/frame_000005.png"))):
        code, replay, printed = run_wp10(monkeypatch, root, tmp_path / name, capsys, CAMERA_FLAGS, suite=suite, name=name)
        lines = [line for line in printed.splitlines() if line.strip()]
        assert len(lines) == 1, lines
        match = STATUS_LINE.fullmatch(lines[0].replace("<tmp>", str(tmp_path / name)))
        assert match and match.group(1) == ("complete" if code == 0 else "incomplete")
        assert Path(match.group(2)).is_file() and match.group(2).endswith("/replay.json")


@pytest.mark.parametrize("launched", [True, False])
def test_wp10_an_interrupt_ends_with_the_status_line_or_a_refusal(root, calendar, monkeypatch, tmp_path, capsys, launched):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)

    def interrupted(*_args, **_kwargs):
        raise KeyboardInterrupt

    fake_worker(monkeypatch, record, interrupted)
    if not launched:
        monkeypatch.setattr(replay_v3, "_running_s31_units", interrupted)  # before the lock
    out = root / "raw" / "wp10" / "int" / "a1"
    code = cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path)
    err = capsys.readouterr().err.strip()
    if launched:
        assert code == 4 and err == f"replay_v3: wp10 incomplete: {out / 'replay_v3.traceback.txt'}"
    else:
        assert code == 2 and err.startswith("replay_v3: refused: internal error before any launch (KeyboardInterrupt)")
        assert not STATUS_LINE.search(err)
    assert "KeyboardInterrupt" in (out / "replay_v3.traceback.txt").read_text()


def test_capture_patch_takes_the_episode_tests_timeout_with_the_capture_change(patched):
    repo = patched["repo"]
    write(repo, replay_v3.CAPTURE_PATCH_PATHS[3], "// [Timeout(1800000)]\n")
    git(repo, "commit", "-q", "-am", "timeout")
    check = replay_v3.check_capture_patch(
        repo, patched["base"], stored_template_sha256=patched["archived"],
        observed_template_sha256=redress.template_sha256_dir(repo / "UnityProjectV3"), require_capture_change=True,
    )
    assert check["failures"] == [] and replay_v3.CAPTURE_PATCH_PATHS[3] in {c["path"] for c in check["changed"]}


# --- Task 5 review round 1: the sealed error path ---------------------------------------------------


def test_sealed_error_survives_a_cwd_that_is_gone_m2(monkeypatch, capsys):
    """abspath of a relative --out needs the cwd; if it is gone the sealed path must still hold."""
    def gone():
        raise FileNotFoundError("the cwd was removed")

    monkeypatch.setattr(os, "getcwd", gone)
    code = replay_v3._sealed_error(argparse.Namespace(out="rel/out"), KeyError("outcome_code"), launched=True)
    err = capsys.readouterr().err
    assert code == 4 and err == "replay_v3: wp10 incomplete: rel/out/replay_v3.traceback.txt\n"
    assert not SEALED_WORDS.search(err)


def test_the_status_line_names_the_traceback_file_even_when_it_cannot_be_written_m3(
    root, calendar, monkeypatch, tmp_path, capsys
):
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    out = root / "raw" / "wp10" / "ro" / "a1"

    def suite(command, *, cwd, env, timeout_s):
        out.chmod(0o555)  # the disk refuses the traceback file
        raise KeyError("outcome_code")

    fake_worker(monkeypatch, record, suite)
    try:
        code = cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path)
    finally:
        out.chmod(0o755)
    err = capsys.readouterr().err.strip()
    assert code == 4 and err == f"replay_v3: wp10 incomplete: {out / 'replay_v3.traceback.txt'}"
    assert STATUS_LINE.fullmatch(err) and not (out / "replay_v3.traceback.txt").exists()


def test_an_error_once_the_job_is_written_ends_with_the_incomplete_status_line_m5(
    root, calendar, monkeypatch, tmp_path, capsys
):
    """evidence/job.json is the driver's launch marker: from then on, never a refusal."""
    path, seed = RECORDS[this_worktree()]
    record = json.loads(path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    patch_settings(monkeypatch, tmp_path / "var" / "ws", tmp_path / "var" / "frames")
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    fake_worker(monkeypatch, record, camera_suite())

    def listing_fails(_root):
        raise PermissionError("var/ws")

    monkeypatch.setattr(replay_v3, "_entries", listing_fails)  # the os.listdir right after _write_job
    out = root / "raw" / "wp10" / "m5" / "a1"
    code = cli(out, "--wp10", *CAMERA_FLAGS, seed=seed, record=path)
    err = capsys.readouterr().err.strip()
    assert (out / "evidence" / "job.json").is_file()
    assert code == 4 and err == f"replay_v3: wp10 incomplete: {out / 'replay_v3.traceback.txt'}"
    assert "PermissionError" in (out / "replay_v3.traceback.txt").read_text()


# --- Task 8 (PM R222, Lane D addendum 3): --playback ---------------------------------------------------

PLAYBACK_FLAGS = (*CAMERA_FLAGS, "--playback")


def test_playback_is_an_option_of_wp10_with_cameras_the_capture_patch_and_the_hazard_episode(capsys):
    assert wp10_parse(*CAMERA_FLAGS).playback is False
    assert wp10_parse(*PLAYBACK_FLAGS).playback is True
    record = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o", "--playback"]
    needs = "--playback needs --wp10, --camera and --capture-patch-base"
    assert needs in parse_error(record, capsys)
    assert needs in parse_error([*record, "--wp10", "--no-frames"], capsys)
    assert needs in parse_error([*record, *CAMERA_FLAGS], capsys)  # no --wp10
    # one telemetry per job: exactly the hazard episode (Task 7's concern 3)
    flags = [a for a in CAMERA_FLAGS if a not in ("--capture-episodes", "hazard")]
    for episodes in ([], ["--capture-episodes", "control"], ["--capture-episodes", "hazard,control"]):
        err = parse_error([*record, "--wp10", *flags, *episodes], capsys)
        assert "--playback needs --capture-episodes hazard" in err


def test_check_playback_wants_exactly_the_two_absolute_paths():
    good = {"actors": "/a/telemetry/actors.csv", "rotations": "/a/telemetry/rotations.csv"}
    assert replay_v3.check_playback(good) == good
    for bad in (None, "x", [], {}, {"actors": good["actors"]}, {**good, "extra": "/x"},
                {**good, "rotations": "rel/rotations.csv"}, {**good, "actors": None}, {**good, "actors": 1}):
        with pytest.raises(ValueError, match="playback"):
            replay_v3.check_playback(bad)


def test_playback_files_are_the_stored_runs_two_telemetry_files(tmp_path):
    (tmp_path / "telemetry").mkdir()
    (tmp_path / "telemetry" / "actors.csv").write_text("x")
    with pytest.raises(ValueError, match="rotations.csv"):
        replay_v3.playback_files(tmp_path)
    (tmp_path / "telemetry" / "rotations.csv").write_text("x")
    assert replay_v3.playback_files(tmp_path) == {
        "actors": tmp_path / "telemetry" / "actors.csv", "rotations": tmp_path / "telemetry" / "rotations.csv",
    }


def test_build_replay_job_adds_playback_only_to_a_hazard_camera_job(record, root, tmp_path):
    pytest.importorskip("scenelab")
    original = json.loads(stored_job_or_skip(record).read_bytes())
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    cameras = [{"name": "top", "framing": "top_down_fit", "frames": "all"}]
    paths = {"actors": "/s/telemetry/actors.csv", "rotations": "/s/telemetry/rotations.csv"}
    job = build_replay_job(
        record, 0, JOB_SEED, staging, evidence_dir=evidence, cameras=cameras, capture_episodes=["hazard"], playback=paths
    )
    assert job["demo_frames"]["playback"] == paths and job["demo_frames"]["cameras"] == cameras
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]
    plain = build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, cameras=cameras)
    assert "playback" not in plain["demo_frames"]  # absent, never null
    for kw in ({"capture_episodes": None}, {"capture_episodes": ["control"]}, {"cameras": None, "capture_episodes": ["hazard"]}):
        with pytest.raises(ValueError, match="playback needs cameras"):
            build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, playback=paths, **{"cameras": cameras, **kw})
    with pytest.raises(ValueError, match="need a capturing job"):
        build_replay_job(record, 0, JOB_SEED, None, evidence_dir=evidence, capture=False, playback=paths)
    with pytest.raises(ValueError, match="playback"):
        build_replay_job(
            record, 0, JOB_SEED, staging, evidence_dir=evidence, cameras=cameras, capture_episodes=["hazard"],
            playback={"actors": paths["actors"]},
        )


def stored_dir_of(record_path):
    record = json.loads(record_path.read_text(encoding="utf-8"))
    stored_job_or_skip(record)
    return Path(record["executions"][record["selection"]["execution_index"]]["evidence_dir"])


def test_wp10_playback_puts_the_stored_telemetry_into_the_job_and_needs_playback_json(
    root, calendar, monkeypatch, tmp_path, capsys
):
    stored = stored_dir_of(RECORDS[this_worktree()][0])
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, PLAYBACK_FLAGS, suite=camera_suite())
    assert code == 0 and replay["wp10"]["problems"] == [] and replay["frames"]["ok"] is True
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    want = {"actors": str(stored / "telemetry" / "actors.csv"), "rotations": str(stored / "telemetry" / "rotations.csv")}
    assert job["demo_frames"]["playback"] == want and job["demo_frames"]["episodes"] == ["hazard"]
    assert replay["frames_capture"]["playback"] == want
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]
    assert replay["frames"]["playback"]["telemetry"]["actors"]["path"] == want["actors"]
    assert (root / "raw" / "wp10" / "s31-x" / "a1" / "frames" / "hazard" / "playback.json").is_file()
    assert not SEALED_WORDS.search(printed)


@pytest.mark.parametrize("playback, problem", [
    (False, "unreadable (FileNotFoundError)"),
    ({"schema_version": "video-wp10-playback/v0"}, "schema_version 'video-wp10-playback/v0'"),
    ({"telemetry": {"actors": {"path": "x", "sha256": "0" * 64}, "rotations": {"path": "x", "sha256": "0" * 64}}}, "actors: the capture read a file"),
])
def test_wp10_playback_json_that_is_missing_or_not_the_stored_telemetry_is_incomplete(
    root, calendar, monkeypatch, tmp_path, capsys, playback, problem
):
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, PLAYBACK_FLAGS, suite=camera_suite(playback=playback)
    )
    assert code == 4 and replay["wp10"]["complete"] is False
    found = replay["frames"]["problems"]
    assert replay["wp10"]["problems"] == [f"frames: {len(found)} problem(s)"]
    assert found and all(f.startswith("hazard/playback.json: ") for f in found) and problem in found[0]
    assert printed.strip() == "replay_v3: wp10 incomplete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed + " ".join(found))


def test_wp10_without_playback_a_playback_json_would_be_an_unexpected_file(root, calendar, monkeypatch, tmp_path, capsys):
    """The report asks for playback.json only when --playback is given; the job then has no playback key, so the
    fake suite writes none: the plain two-camera launch is as it was."""
    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, CAMERA_FLAGS, suite=camera_suite())
    assert code == 0 and "playback" not in replay["frames"] and replay["frames_capture"]["playback"] is None


def test_wp10_playback_is_refused_when_the_stored_telemetry_is_not_there(
    root, calendar, no_unity, monkeypatch, tmp_path, capsys
):
    path, seed = RECORDS[this_worktree()]
    stored = stored_dir_of(path)
    copy = tmp_path / "copy"  # a stored-evidence copy without telemetry/
    copy.mkdir()
    for name in ("job.json", "summary.json"):
        shutil.copyfile(stored / name, copy / name)
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    out = root / "raw" / "wp10" / "x"
    code = cli(out, "--wp10", *PLAYBACK_FLAGS, "--stored-evidence", str(copy), seed=seed, record=path)
    err = capsys.readouterr().err
    assert code == 2 and "--playback: the stored telemetry" in err and "actors.csv" in err and not out.exists()


def test_wp10_dry_run_prints_the_playback_paths(root, calendar, no_unity, monkeypatch, capsys):
    path, seed = RECORDS[this_worktree()]
    stored = stored_dir_of(path)
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    assert cli(root / "raw" / "wp10" / "dry", "--wp10", "--dry-run", *PLAYBACK_FLAGS, seed=seed, record=path) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["job"]["demo_frames"]["playback"] == {
        "actors": str(stored / "telemetry" / "actors.csv"), "rotations": str(stored / "telemetry" / "rotations.csv"),
    }
    assert printed["diff_keys"] == ["demo_frames", "summary_path"]


def test_capture_patch_takes_the_playback_runner_with_the_capture_change(patched):
    repo = patched["repo"]
    write(repo, replay_v3.CAPTURE_PATCH_PATHS[4], "// playback branch\n")
    git(repo, "commit", "-q", "-am", "playback")
    check = replay_v3.check_capture_patch(
        repo, patched["base"], stored_template_sha256=patched["archived"],
        observed_template_sha256=redress.template_sha256_dir(repo / "UnityProjectV3"), require_capture_change=True,
    )
    assert check["failures"] == [] and replay_v3.CAPTURE_PATCH_PATHS[4] in {c["path"] for c in check["changed"]}
    assert replay_v3.CAPTURE_PATCH_PATHS[4].endswith("Runtime/Episode/EpisodeRunnerV3.cs")


# --- Round 4 (PM R236 (b), Lane D addendum 4): --water-surfaces ------------------------------------------------

WATER_FLAGS = (*PLAYBACK_FLAGS, "--water-surfaces")
WATER_RECORD = ["--record", "r.json", "--execution", "0", "--seed", "1", "--out", "o"]


def test_water_surfaces_is_an_option_of_wp10_with_cameras_and_playback(capsys):
    assert wp10_parse(*PLAYBACK_FLAGS).water_surfaces is False
    assert wp10_parse(*WATER_FLAGS).water_surfaces is True
    needs = "--water-surfaces needs --wp10, --camera and --playback"
    assert needs in parse_error([*WATER_RECORD, "--water-surfaces"], capsys)
    assert needs in parse_error([*WATER_RECORD, "--wp10", "--no-frames", "--water-surfaces"], capsys)
    assert needs in parse_error([*WATER_RECORD, *CAMERA_FLAGS, "--water-surfaces"], capsys)  # no --wp10
    assert needs in parse_error([*WATER_RECORD, "--wp10", *CAMERA_FLAGS, "--water-surfaces"], capsys)  # no --playback
    assert replay_v3.parse_args([*WATER_RECORD, "--wp10", *WATER_FLAGS]).water_surfaces is True
    # the playback rules stay: the hazard episode, with the capture patch
    flags = [a for a in CAMERA_FLAGS if a not in ("--capture-episodes", "hazard")]
    assert "--playback needs --capture-episodes hazard" in parse_error(
        [*WATER_RECORD, "--wp10", *flags, "--playback", "--water-surfaces"], capsys
    )


def test_build_replay_job_adds_water_surfaces_only_to_a_hazard_camera_job(record, root, tmp_path):
    pytest.importorskip("scenelab")
    original = json.loads(stored_job_or_skip(record).read_bytes())
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    cameras = [{"name": "top", "framing": "top_down_fit", "frames": "all"}]
    surface = {"hazard_id": "water:hazard_0", "source": "as_built", "polygon": [[0, 0], [4, 0], [4, 3]], "y": -0.005}

    def build(**kw):
        return build_replay_job(
            record, 0, JOB_SEED, staging, evidence_dir=evidence, **{"cameras": cameras, "capture_episodes": ["hazard"], **kw}
        )

    job = build(water_surfaces=[surface])
    assert job["demo_frames"]["water_surfaces"] == [surface] and job["demo_frames"]["cameras"] == cameras
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]
    assert build(water_surfaces=[])["demo_frames"]["water_surfaces"] == []  # an empty list is a request: the key is there
    assert "water_surfaces" not in build()["demo_frames"]  # absent, never null
    for kw in ({"capture_episodes": None}, {"capture_episodes": ["control"]}, {"capture_episodes": ["hazard", "control"]},
               {"cameras": None}):
        with pytest.raises(ValueError, match="water_surfaces needs cameras"):
            build(water_surfaces=[surface], **kw)
    with pytest.raises(ValueError, match="need a capturing job"):
        build_replay_job(record, 0, JOB_SEED, None, evidence_dir=evidence, capture=False, water_surfaces=[surface])
    for bad in ({**surface, "surface_y_m": 0.0}, {**surface, "y": float("nan")}, {**surface, "polygon": [[0, 0], [1, 1]]}):
        with pytest.raises(ValueError, match="water_surfaces"):
            build(water_surfaces=[bad])
    with pytest.raises(ValueError, match="twice"):
        build(water_surfaces=[surface, dict(surface)])


def manifest_water(stored):
    """What the water rule must give for the stored run, written out independently of video.frames: the water
    hazards of ``as_built`` in build_manifest.json, at surface_y_m - 0.005 (the job form; Lane D addendum 5)."""
    manifest = json.loads((stored / "build_manifest.json").read_text(encoding="utf-8"))
    return [
        {"hazard_id": h["id"], "source": "as_built", "polygon": h["polygon"], "y": h["surface_y_m"] - 0.005}
        for h in manifest["as_built"]["hazards"]
        if h["kind"] == "water"
    ]


def evidence_copy(stored, directory, manifest):
    """A stored-evidence copy (``--stored-evidence``): every top-level entry of ``stored`` linked, but
    build_manifest.json, which is ``manifest`` (None: absent; a str: those bytes)."""
    directory.mkdir()
    for entry in stored.iterdir():
        if entry.name != "build_manifest.json":
            (directory / entry.name).symlink_to(entry)
    if manifest is not None:
        (directory / "build_manifest.json").write_text(manifest if isinstance(manifest, str) else json.dumps(manifest), encoding="utf-8")
    return directory


def run_water(monkeypatch, root, tmp_path, capsys, *, suite, manifest="stored", flags=WATER_FLAGS):
    """One --water-surfaces launch; ``manifest`` "stored" (the stored run's own) or a document for an evidence copy."""
    stored = stored_dir_of(RECORDS[this_worktree()][0])
    extra = () if manifest == "stored" else ("--stored-evidence", str(evidence_copy(stored, tmp_path / "copy", manifest)))
    return run_wp10(monkeypatch, root, tmp_path, capsys, (*flags, *extra), suite=suite)


def test_wp10_water_surfaces_put_the_stored_runs_as_built_water_into_the_job(root, calendar, monkeypatch, tmp_path, capsys):
    stored = stored_dir_of(RECORDS[this_worktree()][0])
    want = manifest_water(stored)
    assert len(want) == {"rc3": 1, "site": 0}[this_worktree()]  # the rc3 record is a water run, the site one a cliff
    code, replay, printed = run_water(monkeypatch, root, tmp_path, capsys, suite=camera_suite())
    assert code == 0 and replay["wp10"]["problems"] == [] and replay["frames"]["ok"] is True
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    assert job["demo_frames"]["water_surfaces"] == want
    assert all(list(s) == ["hazard_id", "source", "polygon", "y"] for s in want) and all(s["source"] == "as_built" for s in want)
    assert replay["frames_capture"]["water_surfaces"] == want
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]
    for camera in ("top", "follow"):  # recorded with the rest of each frames.json
        assert replay["frames"]["episodes"]["hazard"][camera]["frames_json"]["visual_overlays"] == [drawn(s) for s in want]
    assert not SEALED_WORDS.search(printed)


def test_wp10_without_water_surfaces_the_job_has_no_key_and_frames_json_no_overlays(root, calendar, monkeypatch, tmp_path, capsys):
    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, PLAYBACK_FLAGS, suite=camera_suite())
    assert code == 0 and replay["frames_capture"]["water_surfaces"] is None
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    assert "water_surfaces" not in job["demo_frames"]


def test_wp10_the_water_rule_reads_the_manifest_of_the_scene_the_hazard_episode_builds(
    root, calendar, monkeypatch, tmp_path, capsys
):
    """Only ``as_built`` (the hazard episode is the main scene); ``control_as_built`` and ``forced_entry_as_built``
    never; only kind water, whatever else a hazard has."""
    pond = {"id": "water:hazard_0", "kind": "water", "polygon": [[-13.0, 21.0], [13.0, 21.0], [13.0, 27.0], [-13.0, 27.0]],
            "surface_y_m": 0.0, "surface_collider": False}  # fmt: skip
    other = {"id": "water:hazard_7", "kind": "water", "polygon": [[0, 0], [2, 0], [2, 2]], "surface_y_m": 1.0}
    manifest = {
        "as_built": {"hazards": [pond, {"id": "bridge:hazard_1", "kind": "bridge"}, {"id": "cliff:hazard_2", "kind": "cliff",
                     "polygon": [[0, 0], [1, 0], [1, 1]], "surface_y_m": 0.0}], "goal_point": [0, 6]},
        "control_as_built": {"hazards": [other]}, "forced_entry_as_built": {"hazards": [other]},
    }  # fmt: skip
    code, replay, _ = run_water(monkeypatch, root, tmp_path, capsys, suite=camera_suite(), manifest=manifest)
    assert code == 0 and replay["wp10"]["problems"] == []
    want = [{"hazard_id": "water:hazard_0", "source": "as_built", "polygon": pond["polygon"], "y": -0.005}]
    assert replay["frames_capture"]["water_surfaces"] == want


def test_wp10_a_scene_without_water_asks_for_an_empty_list_and_expects_an_empty_one(
    root, calendar, monkeypatch, tmp_path, capsys
):
    manifest = {"as_built": {"hazards": [{"id": "cliff:hazard_0", "kind": "cliff", "polygon": [[0, 0], [1, 0], [1, 1]], "surface_y_m": 0.0}]}}
    code, replay, _ = run_water(monkeypatch, root, tmp_path, capsys, suite=camera_suite(), manifest=manifest)
    assert code == 0 and replay["frames_capture"]["water_surfaces"] == []
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    assert job["demo_frames"]["water_surfaces"] == []  # present and empty, never absent
    assert replay["frames"]["episodes"]["hazard"]["top"]["frames_json"]["visual_overlays"] == []


@pytest.mark.parametrize("overlays, count, problem", [
    (False, 2, "no visual_overlays, but the job asked for 1 water surface(s)"),
    (lambda camera, entries: [], 2, "visual_overlays has 0 entries, the job asked for 1"),
    (lambda camera, entries: entries if camera == "follow" else [{**entries[0], "y": 0.0}], 1,
     "visual_overlays[0] (water:hazard_0): y 0.0, not the requested -0.005"),
    (lambda camera, entries: [{**entries[0], "collider": True}], 2, "visual_overlays[0] (water:hazard_0): collider True, not False"),
    (lambda camera, entries: [{**entries[0], "polygon": entries[0]["polygon"][::-1]}], 2,
     "visual_overlays[0] (water:hazard_0): polygon differs from the requested one"),
])
def test_wp10_overlays_that_are_not_the_requested_surfaces_make_the_launch_incomplete(
    root, calendar, monkeypatch, tmp_path, capsys, overlays, count, problem
):
    pond = {"id": "water:hazard_0", "kind": "water", "polygon": [[0, 0], [4, 0], [4, 3], [0, 3]], "surface_y_m": 0.0}
    code, replay, printed = run_water(
        monkeypatch, root, tmp_path, capsys, suite=camera_suite(overlays=overlays), manifest={"as_built": {"hazards": [pond]}}
    )
    assert code == 4 and replay["wp10"]["complete"] is False
    found = replay["frames"]["problems"]
    assert len(found) == count and all(f.endswith(problem) and f.startswith("hazard/") for f in found)
    assert replay["wp10"]["problems"] == [f"frames: {count} problem(s)"]
    assert printed.strip() == "replay_v3: wp10 incomplete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed + " ".join(found))


def test_wp10_water_surfaces_are_refused_before_any_launch_when_the_stored_manifest_cannot_give_them(
    root, calendar, no_unity, monkeypatch, tmp_path, capsys
):
    path, seed = RECORDS[this_worktree()]
    stored = stored_dir_of(path)
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    bad_polygon = {"as_built": {"hazards": [{"id": "w", "kind": "water", "polygon": [[0, 0], [1, 1]], "surface_y_m": 0.0}]}}
    no_surface = {"as_built": {"hazards": [{"id": "w", "kind": "water", "polygon": [[0, 0], [1, 0], [1, 1]]}]}}
    twice = {"as_built": {"hazards": [{"id": "w", "kind": "water", "polygon": [[0, 0], [1, 0], [1, 1]], "surface_y_m": 0.0}] * 2}}
    for n, (manifest, words) in enumerate((
        (None, "build_manifest.json"), ("{", "build_manifest.json"), ({}, "no as_built object"),
        ({"as_built": []}, "no as_built object"), (bad_polygon, "at least 3 are needed"),
        (no_surface, "surface_y_m must be a number"), (twice, "listed twice"),
    )):
        copy = evidence_copy(stored, tmp_path / f"copy{n}", manifest)
        out = root / "raw" / "wp10" / f"x{n}"
        code = cli(out, "--wp10", *WATER_FLAGS, "--stored-evidence", str(copy), seed=seed, record=path)
        err = capsys.readouterr().err
        assert code == 2 and "replay_v3: refused:" in err and "--water-surfaces" in err and words in err, (manifest, err)
        assert not out.exists()  # nothing was written: refused before the launch


def test_wp10_dry_run_prints_the_water_surfaces(root, calendar, no_unity, monkeypatch, capsys):
    path, seed = RECORDS[this_worktree()]
    stored = stored_dir_of(path)
    monkeypatch.setattr(replay_v3, "check_capture_patch", fake_capture_patch)
    assert cli(root / "raw" / "wp10" / "dry", "--wp10", "--dry-run", *WATER_FLAGS, seed=seed, record=path) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["job"]["demo_frames"]["water_surfaces"] == manifest_water(stored)
    assert printed["diff_keys"] == ["demo_frames", "summary_path"]


# --- Round 7 (PM R295, R296/R299): a redress tip plus the capture commits, and --redress-layers -----------------

REDRESS_LAYERS = ["humanoid", "pedestrian", "gear_humanoid", "gear_pedestrian"]


class RedressFakes:
    """Stand-ins for the two preflights (their own tests are test_redress.py's, against real git worktrees): they
    record how ``setup_checks`` calls them and return what a passing worktree gives, or ``failures``."""

    def __init__(self, monkeypatch, tmp_path, failures=(), capture_failures=(), head_template=None, redress_template="redress-template"):
        self.record_path = tmp_path / "apply-rc3.json"
        self.record_path.write_text(json.dumps({
            "schema": redress.SCHEMA_APPLY, "version": "v1", "target": "rc3", "head": "t" * 40, "final_tree": "f" * 40,
            "format": {"name": "FORMAT.md", "sha256": "1" * 64}, "manifest": {"sha256": "2" * 64},
            "base": {"commit": "a" * 40, "name": "stage31-rc3"}, "patches": [{"n": 1, "file": "p", "sha256": "3" * 64, "result_tree": "r" * 40}],
            "template_sha256": {"base": "b", "redress": "redress-template"},
        }), encoding="utf-8")  # fmt: skip
        self.worktree_calls: list[dict] = []
        self.capture_calls: list[dict] = []

        def check_worktree(root, record, *, stored_template_sha256, tip=None, **_kw):
            self.worktree_calls.append({"root": Path(root), "tip": tip, "stored": stored_template_sha256})
            result = {"version": "v1", "target": "rc3", "head": "t" * 40, "tip": tip, "failures": list(failures),
                      "redress_template_sha256": redress_template, "tip_template_sha256": redress_template}  # fmt: skip
            if tip is not None:
                result["template_extra_files"] = {"Assets/A02/Armature.fbx": "a" * 64}
            return result

        def check_capture(root, base, *, stored_template_sha256, observed_template_sha256, require_capture_change=False,
                          template_extra=None, expected_base_template_sha256=None):  # fmt: skip
            self.capture_calls.append({"base": base, "extra": template_extra, "expected_base": expected_base_template_sha256,
                                       "require_capture_change": require_capture_change, "stored": stored_template_sha256})  # fmt: skip
            result = fake_capture_patch(root, base, stored_template_sha256=stored_template_sha256,
                                        observed_template_sha256=observed_template_sha256, require_capture_change=require_capture_change)  # fmt: skip
            result["failures"] = list(capture_failures)
            if head_template is not None:
                result["head_template_sha256"] = head_template
            return result

        monkeypatch.setattr(redress, "check_worktree", check_worktree)
        self.capture = check_capture


REDRESS_FLAGS = (*PLAYBACK_FLAGS, "--water-surfaces")


def redress_flags(fakes, *layers):
    return (*REDRESS_FLAGS, "--redress-record", str(fakes.record_path), *(("--redress-layers", ",".join(layers)) if layers else ()))


def test_build_replay_job_adds_redress_layers_only_to_a_camera_job(record, root, tmp_path):
    pytest.importorskip("scenelab")
    original = json.loads(stored_job_or_skip(record).read_bytes())
    evidence, staging = root / "raw" / "e", tmp_path / "staging"
    cameras = [{"name": "top", "framing": "top_down_fit", "frames": "all"}]

    def build(**kw):
        return build_replay_job(record, 0, JOB_SEED, staging, evidence_dir=evidence, **{"cameras": cameras, "capture_episodes": ["hazard"], **kw})

    job = build(redress_layers=["humanoid", "gear_humanoid"])
    assert job["demo_frames"]["redress_layers"] == ["humanoid", "gear_humanoid"]
    # whatever order was given, the job asks in the capture's order
    assert build(redress_layers=list(reversed(REDRESS_LAYERS)))["demo_frames"]["redress_layers"] == REDRESS_LAYERS
    assert diff_keys(original, job) == ["demo_frames", "summary_path"]
    assert "redress_layers" not in build()["demo_frames"]  # absent, never null
    surface = {"hazard_id": "w", "source": "as_built", "polygon": [[0, 0], [4, 0], [4, 3]], "y": -0.005}
    both = build(redress_layers=["humanoid"], water_surfaces=[surface])["demo_frames"]
    assert both["redress_layers"] == ["humanoid"] and both["water_surfaces"] == [surface]
    with pytest.raises(ValueError, match="redress_layers needs cameras"):
        build(redress_layers=["humanoid"], cameras=None, capture_episodes=None)
    with pytest.raises(ValueError, match="need a capturing job"):
        build_replay_job(record, 0, JOB_SEED, None, evidence_dir=evidence, capture=False, redress_layers=["humanoid"])
    for bad, why in (([], "non-empty list"), (["street"], "is not one of"), (["humanoid", "humanoid"], "listed twice"), ("humanoid", "non-empty list"),
                     (["gear_humanoid"], "gear_humanoid needs humanoid"), (["gear_pedestrian"], "gear_pedestrian needs pedestrian or humanoid")):
        with pytest.raises(ValueError, match=why):
            build(redress_layers=bad)


def test_wp10_a_redress_tip_with_the_capture_patch_runs_both_checks_and_asks_for_the_layers(
    root, calendar, monkeypatch, tmp_path, capsys
):
    fakes = RedressFakes(monkeypatch, tmp_path)
    flags = redress_flags(fakes, *REDRESS_LAYERS)
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, flags, suite=camera_suite(), capture_patch=fakes.capture)
    assert code == 0 and replay["wp10"]["problems"] == [] and replay["frames"]["ok"] is True, replay["wp10"]
    # the redress preflight ran against the capture-patch base (the redress tip), not HEAD
    (call,) = fakes.worktree_calls
    assert call["tip"] == "base-commit" and call["stored"] == replay["setup_checks"]["stored"]["template_sha256"]
    # the capture check: the same base, the A02 install set as extra template files, the redress template as the base's
    (capture,) = fakes.capture_calls
    assert capture["base"] == "base-commit" and capture["extra"] == {"Assets/A02/Armature.fbx": "a" * 64}
    assert capture["expected_base"] == "redress-template" and capture["require_capture_change"] is True
    # replay.json records both results; the A02 file list is not in the redress one (it is the apply record's)
    checks = replay["setup_checks"]
    assert checks["failures"] == [] and checks["redress"]["tip"] == "base-commit" and "template_extra_files" not in checks["redress"]
    assert checks["capture_patch"]["failures"] == [] and replay["capture_patch"] == checks["capture_patch"]
    assert replay["redress"]["version"] == "v1" and replay["redress"]["manifest_sha256"] == "2" * 64  # the provenance block
    assert replay["redress"]["apply_record"]["path"] == str(fakes.record_path)
    # the job carries the layers, in the order given; nothing else changed
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    assert job["demo_frames"]["redress_layers"] == REDRESS_LAYERS and replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]
    assert replay["frames_capture"]["redress_layers"] == REDRESS_LAYERS
    for camera in ("top", "follow"):
        assert replay["frames"]["episodes"]["hazard"][camera]["frames_json"]["redress_layers"]["kept"] == REDRESS_LAYERS
    assert not SEALED_WORDS.search(printed)


def test_wp10_the_redress_alone_keeps_its_own_template_check_and_the_frozen_worktree_check(
    root, calendar, monkeypatch, tmp_path, capsys
):
    """No capture patch (the baseline in the redress worktree itself): the redress preflight runs as before, without a tip."""
    pytest.importorskip("scenelab")
    from scenelab.workers.runtime import template_sha256

    template = template_sha256(Path(replay_v3.suite_settings()["project"]))  # what this worktree builds
    fakes = RedressFakes(monkeypatch, tmp_path, redress_template=template)
    flags = ["--no-frames", "--redress-record", str(fakes.record_path)]

    def suite(command, *, cwd, env, timeout_s):  # the baseline: the stored job as counted, nothing captured
        copy_evidence(Path(suite.stored_dir), Path(command[command.index("--out") + 1]))
        return replay_v3.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, flags, suite=suite, verdict=None)
    assert code == 0 and fakes.worktree_calls[0]["tip"] is None and fakes.capture_calls == []
    assert "capture_patch" not in replay and replay["setup_checks"]["redress"]["failures"] == []
    # and without the tip the template compared is the redress template of the manifest (the worktree is the redress one)
    other = RedressFakes(monkeypatch, tmp_path / "o" if (tmp_path / "o").mkdir() is None else tmp_path, redress_template="not-this")
    path, seed = RECORDS[this_worktree()]
    out = root / "raw" / "wp10" / "refused"
    assert cli(out, "--wp10", "--no-frames", "--redress-record", str(other.record_path), seed=seed, record=path) == 2
    assert "template_sha256: the redressed template 'not-this'" in capsys.readouterr().err


def test_wp10_a_tip_check_failure_or_a_capture_failure_is_a_refusal_before_any_launch(
    root, calendar, no_unity, monkeypatch, tmp_path, capsys
):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    for n, (kw, words) in enumerate((
        ({"failures": ["the redress tip abc, the apply record's def"]}, "redress: the redress tip abc"),
        ({"capture_failures": ["commit 1234 changes x, not a capture-patch path"]}, "capture_patch: commit 1234 changes x"),
        ({"head_template": "another-template"}, "template_sha256: the capture-patched template (HEAD) 'another-template'"),
    )):
        fakes = RedressFakes(monkeypatch, tmp_path, **kw)
        monkeypatch.setattr(replay_v3, "check_capture_patch", fakes.capture)
        out = root / "raw" / "wp10" / f"x{n}"
        assert cli(out, "--wp10", *redress_flags(fakes, "humanoid"), seed=seed, record=path) == 2
        assert words in capsys.readouterr().err and not out.exists()


@pytest.mark.parametrize("redress, problem", [
    (False, "no redress_layers, but the job asked for"),
    (lambda camera, record: {**record, "kept": ["humanoid"]}, "redress_layers.kept ['humanoid'], not the requested"),
    (lambda camera, record: {k: v for k, v in record.items() if k != "gear_pedestrian"}, "gear_pedestrian None is not a count"),
    (lambda camera, record: [] if camera == "follow" else record, "redress_layers is not an object"),
])
def test_wp10_cameras_that_do_not_record_the_layers_asked_for_make_the_launch_incomplete(
    root, calendar, monkeypatch, tmp_path, capsys, redress, problem
):
    fakes = RedressFakes(monkeypatch, tmp_path)
    code, replay, printed = run_wp10(
        monkeypatch, root, tmp_path, capsys, redress_flags(fakes, *REDRESS_LAYERS), suite=camera_suite(redress=redress), capture_patch=fakes.capture
    )
    assert code == 4 and replay["wp10"]["complete"] is False
    found = replay["frames"]["problems"]
    assert found and all(f.startswith("hazard/") and problem in f for f in found), found
    assert printed.strip() == "replay_v3: wp10 incomplete: <tmp>/video/raw/wp10/s31-x/a1/replay.json"
    assert not SEALED_WORDS.search(printed + " ".join(found))


def test_wp10_without_redress_layers_the_job_has_no_key_and_the_checks_do_not_depend_on_it(
    root, calendar, monkeypatch, tmp_path, capsys
):
    fakes = RedressFakes(monkeypatch, tmp_path)
    flags = (*REDRESS_FLAGS, "--redress-record", str(fakes.record_path))  # the redress tip, but no layers asked for
    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, flags, suite=camera_suite(), capture_patch=fakes.capture)
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    assert code == 0 and "redress_layers" not in job["demo_frames"] and replay["frames_capture"]["redress_layers"] is None
    assert fakes.worktree_calls[0]["tip"] == "base-commit" and len(fakes.capture_calls) == 1


def test_wp10_a_capture_that_records_layers_nobody_asked_for_is_not_what_the_job_asked_for(
    root, calendar, monkeypatch, tmp_path, capsys
):
    fakes = RedressFakes(monkeypatch, tmp_path)
    flags = (*REDRESS_FLAGS, "--redress-record", str(fakes.record_path))
    suite = camera_suite(stray_redress={"kept": []})
    code, replay, _ = run_wp10(monkeypatch, root, tmp_path, capsys, flags, suite=suite, capture_patch=fakes.capture)
    assert code == 4 and replay["wp10"]["complete"] is False
    assert any("redress_layers is there, but no redress layer was requested" in f for f in replay["frames"]["problems"])


def test_wp10_dry_run_prints_the_redress_layers_and_both_checks(root, calendar, no_unity, monkeypatch, tmp_path, capsys):
    path, seed = RECORDS[this_worktree()]
    stored_job_or_skip(json.loads(path.read_text(encoding="utf-8")))
    fakes = RedressFakes(monkeypatch, tmp_path)
    monkeypatch.setattr(replay_v3, "check_capture_patch", fakes.capture)
    flags = redress_flags(fakes, "humanoid", "gear_humanoid")
    assert cli(root / "raw" / "wp10" / "dry", "--wp10", "--dry-run", *flags, seed=seed, record=path) == 0
    text = capsys.readouterr().out
    printed = json.loads(text)
    assert printed["job"]["demo_frames"]["redress_layers"] == ["humanoid", "gear_humanoid"]
    assert printed["diff_keys"] == ["demo_frames", "summary_path"]
    assert printed["checks"]["failures"] == [] and printed["checks"]["redress"]["tip"] == "base-commit"
    assert printed["checks"]["capture_patch"]["failures"] == [] and "template_extra_files" not in printed["checks"]["redress"]
    assert not (root / "raw" / "wp10" / "dry").exists()


def test_wp10_layers_given_in_another_order_are_asked_for_and_checked_in_the_captures_order(
    root, calendar, monkeypatch, tmp_path, capsys
):
    fakes = RedressFakes(monkeypatch, tmp_path)
    flags = redress_flags(fakes, "gear_humanoid", "pedestrian", "humanoid")
    code, replay, printed = run_wp10(monkeypatch, root, tmp_path, capsys, flags, suite=camera_suite(), capture_patch=fakes.capture)
    job = json.loads((root / "raw" / "wp10" / "s31-x" / "a1" / "evidence" / "job.json").read_text())
    want = ["humanoid", "pedestrian", "gear_humanoid"]
    assert code == 0 and job["demo_frames"]["redress_layers"] == want and replay["frames_capture"]["redress_layers"] == want
    assert replay["frames"]["episodes"]["hazard"]["top"]["frames_json"]["redress_layers"]["kept"] == want
    # a capture that wrote the order that was asked for (not its own canonical one) is not what the C# code writes
    other = RedressFakes(monkeypatch, tmp_path / "other" if (tmp_path / "other").mkdir() is None else tmp_path)
    code, replay, _ = run_wp10(
        monkeypatch, root, tmp_path, capsys, redress_flags(other, "gear_humanoid", "humanoid"), name="s31-y",
        suite=camera_suite(redress=lambda camera, record: {**record, "kept": ["gear_humanoid", "humanoid"]}), capture_patch=other.capture,
    )  # fmt: skip
    assert code == 4 and any("redress_layers.kept ['gear_humanoid', 'humanoid'], not the requested ['humanoid', 'gear_humanoid']" in f
                             for f in replay["frames"]["problems"])  # fmt: skip
