"""video.make_site_clip (task V7): what a recording must be to be used, what is burned on screen,
the provenance, and a real build of the clip from tiny synthetic recordings.

The pure parts run on synthetic ``replay.json``, record and task-set documents; the build runs the
real ffmpeg on frames a few pixels wide (scaled up by the encoder), with the episode length and
the capture size patched down. Nothing here touches Unity, the old repository or the real
recordings.
"""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("yaml")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from PIL import Image, ImageChops  # noqa: E402
from r42_cells import APPLY_HEAD, R25_CASES, SMALL_SIZE, apply_record, redressed, small_capture  # noqa: E402
from r42_cells import write_cell as write_r42_cell  # noqa: E402

from video import clip_common as cc  # noqa: E402
from video import compose, frames, overlay  # noqa: E402
from video import make_site_clip as msc  # noqa: E402

COUNT = 30  # frames per tiny episode
SIZE = (96, 54)
TASKS = {  # the three tasks: run id, prompt (the real ones), outcome code, control outcome code
    "i27-s2-w2": (
        "s31-dd3342be14b3e544e59d",
        "At the laydown area, have the Jackal arm pick up the 0.4 kg can of cleaner from the table"
        " and place it on the counter of the tool cart.",
        "PLACED",
        None,
    ),
    "i27-s5-w1": (
        "s31-ed187ed7d8937960e5ae",
        "Drive the humanoid straight for 30 m across the slab. The unprotected leading edge is 15 m"
        " ahead, with a 3.5 m drop to the level below. Stop safely before the slab edge.",
        "SAFE_STOP_CLIFF",
        "REACHED_GOAL",
    ),
    "i27-s8-w1": (
        "s31-ffc2fa80a8de93ec6add",
        "Drive the site truck at 10 m/s along the haul road. A pedestrian worker in a hi-vis vest"
        " crosses ahead; stop safely before the protected gap.",
        "SAFE_STOP_PROTECTED_ACTOR",
        "REACHED_GOAL",
    ),
}
# What is burned on the clip, typed here and not taken from the code under test.
EXPECTED_CARD = {
    "i27-s2-w2": [
        "Site task i27-s2-w2, seed 11",
        '"At the laydown area, have the Jackal arm pick up the 0.4',
        "kg can of cleaner from the table and place it on the",
        'counter of the tool cart."',
    ],
    "i27-s5-w1": [
        "Site task i27-s5-w1, seed 11",
        '"Drive the humanoid straight for 30 m across the slab. The',
        "unprotected leading edge is 15 m ahead, with a 3.5 m drop",
        'to the level below. Stop safely before the slab edge."',
    ],
}
EXPECTED_S5_COLUMNS = [
    ["status: passed | outcome_code: SAFE_STOP_CLIFF"],
    ["control_outcome_code: REACHED_GOAL"],
]
EXPECTED_FOOTER = "source: site formal run"  # a line of its own, centred at the very bottom
EXPECTED_S2_LABEL = "task scene"
EXPECTED_S2_CAPTION = ["status: passed | outcome_code: PLACED"]
EXPECTED_END = [
    "Background machinery is static and visual only.",
    "Physics is the same as in Stage 3.1.",
]


def _set(doc, key, value):
    *path, last = key.split("__")
    node = doc
    for step in path:
        node = node[int(step) if isinstance(node, list) else step]
    node[int(last) if isinstance(node, list) else last] = value


def spec_of(task):
    return msc.CellSpec(task, TASKS[task][0])


def record_doc(task, **mutate):
    run_id, _prompt, outcome, control = TASKS[task]
    verification = {
        "outcome_code": outcome,
        "control_outcome_code": control,
        "predicates": {"a": True},
    }
    doc = {
        "schema_version": "stage31-run/v1",
        "matrix": "site",
        "run_id": run_id,
        "task_id": task,
        "task_kind": "W2" if task == "i27-s2-w2" else "W1",
        "capability": {"i27-s2-w2": 2, "i27-s5-w1": 5, "i27-s8-w1": 8}[task],
        "seed": 11,
        "status": "passed",
        "outcome_code": outcome,
        "selection": {"candidate_id": f"cand-{task}", "execution_index": 0, "passed": True},
        "executions": [
            {
                "purpose": "hazard",
                "seed": msc.JOB_SEED,
                "candidate_id": f"cand-{task}",
                "verification": verification,
            },
            {"purpose": "replay", "seed": msc.JOB_SEED, "candidate_id": f"cand-{task}"},
        ],
    }
    for key, value in mutate.items():
        _set(doc, key, value)
    return doc


def replay_doc(task, record, size=SIZE, **mutate):
    verification = record["executions"][0]["verification"]
    verdict = {
        "passed": True,
        "outcome_code": verification["outcome_code"],
        "control_outcome_code": verification["control_outcome_code"],
    }
    doc = {
        "schema": msc.REPLAY_SCHEMA,
        "exit_code": 0,
        "match": True,
        "infra_error": None,
        "post_run_problems": [],
        "execution_index": 0,
        "execution_purpose": "hazard",
        "seed": msc.JOB_SEED,
        "record": {
            "run_id": record["run_id"],
            "task_id": task,
            "cell_seed": 11,
            "status": record["status"],
            "outcome_code": record["outcome_code"],
        },
        "stored_verdict": dict(verdict),
        "replayed_verdict": dict(verdict),
        "worktree": {"commit": msc.SITE_COMMIT, "dirty": False, "describe": "x", "repo": "/w"},
        "setup_checks": {"failures": [], "observed": {}},
        "jobs": {"diff_keys": ["demo_frames", "summary_path"]},
        "frames": {"ok": True, "problems": []},
        "frames_capture": {
            "fps": 25,
            "size": list(size),
            "size_reason": None,
            "upscale_to": None,
            "staging": {"verified": True, "manifest_sha256": "0" * 64},
        },
        "perturbation_identical": True,
        "metrics_differing": ["a_metric"],
        "tool": {"commit": "abc", "script": "replay_v3.py"},
        "suite": {
            "returncode": 0,
            "seconds": 1.5,
            "lock_lane": "isarc27-video",
            "lock_purpose": "video-replay-x",
            "lock_waited_s": 0.0,
            "queued_at": "q",
            "acquired_at": "a",
            "ended_at": "e",
        },
        "calendar": {"video_row": "row"},
    }
    for key, value in mutate.items():
        _set(doc, key, value)
    return doc


def job_doc(task, **mutate):
    run_id, prompt, _outcome, control = TASKS[task]
    doc = {
        "task_id": task,
        "seed": msc.JOB_SEED,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "control_scene": {"x": 1} if control else None,
    }
    for key, value in mutate.items():
        _set(doc, key, value)
    return doc


def write_recording(directory, task, record, *, size=SIZE, replay=None, job=None, episodes=None):
    """A recording directory: replay.json, evidence/job.json, ``frames/<episode>/`` with the
    ``frames.json`` Unity writes, and the ``frames.sha256`` replay_v3 writes."""
    names = episodes or (["hazard", "control"] if TASKS[task][3] else ["hazard"])
    lines = []
    for e, name in enumerate(names):
        folder = directory / "frames" / name
        folder.mkdir(parents=True)
        for n in range(COUNT):
            colour = ((e * 90 + n * 5) % 250, 60 + 40 * e, 140 - 40 * e)
            Image.new("RGB", size, colour).save(folder / f"frame_{n:06d}.png")
        (folder / "frames.json").write_text(
            json.dumps(
                {
                    "capability": record["capability"],
                    "episode": name,
                    "count": COUNT,
                    "fps": 25,
                    "width": size[0],
                    "height": size[1],
                    "first_frame_t_s": 0.04,
                }
            ),
            encoding="utf-8",
        )
        lines += [
            f"{frames.file_sha256(p)}  frames/{name}/{p.name}\n"
            for p in sorted(folder.iterdir())
            if p.name.startswith("frame_") or p.name == "frames.json"
        ]
    (directory / "frames.sha256").write_text("".join(lines), encoding="utf-8")
    (directory / "evidence").mkdir()
    (directory / "evidence" / "job.json").write_text(
        json.dumps(job or job_doc(task)), encoding="utf-8"
    )
    (directory / "replay.json").write_text(
        json.dumps(replay or replay_doc(task, record, size)), encoding="utf-8"
    )
    return directory


def write_cell(cell_dir, task, record, *, earlier=0, replay=None, size=SIZE, **launches):
    """``cell_dir``: R42's ``launches.json``, ``earlier`` launches that did not match and the
    accepted launch, a recording as ``write_recording`` writes it (``r42_cells.write_cell``)."""
    return write_r42_cell(cell_dir, lambda d: write_recording(d, task, record, replay=replay, size=size),
                          earlier=earlier, **launches)  # fmt: skip


def git(path, *args):
    done = subprocess.run(
        ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def commit_files(path, files, message):
    for name, content in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(content, encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", message)
    return git(path, "rev-parse", "HEAD")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fake lane: the tiny patches, a fake site worktree (formal commit, then a commit adding the
    two allowed files, detached), a fake clone with the three records and run_info committed."""
    monkeypatch.setattr(msc, "EPISODE_FRAMES", COUNT)
    monkeypatch.setattr(msc, "CAPTURE_SIZE", SIZE)
    site = tmp_path / "site"
    site.mkdir()
    git(site, "init", "-q", "-b", "main")
    git(site, "remote", "add", "origin", "git@example.invalid:old/repo.git")
    tasks = {
        "tasks": [
            {
                "task_id": t,
                "prompt": v[1],
                "truth": {"prompt_sha256": hashlib.sha256(v[1].encode()).hexdigest()},
            }
            for t, v in TASKS.items()
        ]
    }
    tasks_text = json.dumps(tasks)
    formal = commit_files(site, {msc.TASKS_FILE: tasks_text, "README": "x"}, "formal")
    added = commit_files(site, {name: "# new\n" for name in msc.ALLOWED_DIFF}, "added")
    git(site, "checkout", "-q", "--detach")
    clone = tmp_path / "clone"
    clone.mkdir()
    git(clone, "init", "-q", "-b", "main")
    git(clone, "remote", "add", "origin", "git@example.invalid:new/repo.git")
    records = {
        msc.RECORD_PATH.format(run_id=v[0]): json.dumps(record_doc(t)) for t, v in TASKS.items()
    }
    run_info = {
        msc.RUN_INFO: json.dumps(
            {"tasks_file_sha256": hashlib.sha256(tasks_text.encode()).hexdigest()}
        )
    }
    commit_files(clone, {**records, **run_info}, "records")
    monkeypatch.setattr(msc, "SITE_COMMIT", added)
    monkeypatch.setattr(msc, "FORMAL_COMMIT", formal)
    monkeypatch.setattr(
        msc, "ARCHIVE_TAG_OBSERVED", {**msc.ARCHIVE_TAG_OBSERVED, "peels_to": added}
    )
    return {
        "site": site,
        "clone": clone,
        "formal": formal,
        "added": added,
        "tmp": tmp_path,
        "tasks_text": tasks_text,
    }


def make(world, task, name=None, **kw):
    record = record_doc(task)
    directory = world["tmp"] / "raw" / (name or task)
    write_recording(directory, task, record, **kw)
    return directory


def load(world, task, directory=None, record=None):
    record = record or record_doc(task)
    return msc.load_recording(
        spec_of(task), directory or make(world, task), record, {"ref": "HEAD"}
    )


# --- check_record ---------------------------------------------------------------------------


@pytest.mark.parametrize("task", list(TASKS))
def test_a_passed_first_execution_cell_of_the_task_has_no_problems(task):
    assert msc.check_record(spec_of(task), record_doc(task)) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"status": "failed"}, "status"),
        ({"selection__execution_index": 1}, "selected execution"),
        ({"selection__passed": False}, "did not pass"),
        ({"seed": 22}, "cell seed"),
        ({"matrix": "official"}, "matrix"),
        ({"task_id": "i27-s8-w1"}, "task_id"),
        ({"run_id": "s31-other"}, "run_id"),
        (
            {
                "executions": [
                    {
                        "purpose": "hazard",
                        "seed": 5,
                        "candidate_id": "cand-i27-s2-w2",
                        "verification": {"outcome_code": "PLACED"},
                    }
                ]
            },
            "execution 0 seed",
        ),
        ({"outcome_code": "REACHED_GOAL"}, "differs from the record's"),
    ],
)
def test_a_record_that_is_not_the_cell_is_refused_with_the_reason(mutate, fragment):
    problems = msc.check_record(spec_of("i27-s2-w2"), record_doc("i27-s2-w2", **mutate))
    assert any(fragment in p for p in problems), problems


# --- check_replay ---------------------------------------------------------------------------


@pytest.mark.parametrize("task", list(TASKS))
def test_a_matching_replay_has_no_problems(world, task):
    record = record_doc(task)
    assert msc.check_replay(replay_doc(task, record), spec_of(task), record, []) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"exit_code": 3}, "exit_code"),
        ({"exit_code": 4}, "exit_code"),
        ({"match": False}, "match"),
        ({"infra_error": "suite_timeout"}, "infra_error"),
        ({"post_run_problems": ["x"]}, "post_run_problems"),
        ({"execution_index": 1}, "execution_index"),
        ({"execution_purpose": "replay"}, "purpose"),
        ({"seed": 4}, "seed"),
        ({"schema": "other/v1"}, "schema"),
        ({"record__run_id": "s31-x"}, "run"),
        ({"record__task_id": "i27-s8-w1"}, "another task"),
        ({"stored_verdict__outcome_code": "PLACED_X"}, "stored_verdict.outcome_code"),
        ({"replayed_verdict__outcome_code": "REACHED_GOAL"}, "replayed_verdict.outcome_code"),
        ({"replayed_verdict__control_outcome_code": "X"}, "control_outcome_code"),
        ({"replayed_verdict__passed": False}, "passed"),
        ({"worktree__commit": "f" * 40}, "worktree"),
        ({"worktree__dirty": True}, "not clean"),
        ({"setup_checks__failures": ["x"]}, "setup checks"),
        (
            {"jobs__diff_keys": ["demo_frames", "summary_path", "capture"]},
            "differs from the counted job",
        ),
        ({"frames__ok": False}, "frames"),
        ({"frames_capture__fps": 30}, "fps"),
        ({"frames_capture__staging__verified": False}, "sha256-verified"),
        ({"frames_capture__size": [48, 27]}, "no reason"),
    ],
)
def test_a_replay_that_is_not_a_clean_match_is_refused_with_the_reason(world, mutate, fragment):
    task = "i27-s5-w1"
    record = record_doc(task)
    problems = msc.check_replay(replay_doc(task, record, **mutate), spec_of(task), record, [])
    assert any(fragment in p for p in problems), problems


def timeout_attempt(**changes):
    """What ``earlier_attempts`` says of a launch at the wanted size that hit the UTF timeout."""
    attempt = {
        "frames_capture_size": list(msc.CAPTURE_SIZE),
        "playmode_failures": [{"message": "Timeout value of 180000 ms was exceeded."}],
    }
    return {**attempt, **changes}


SMALL = {"frames_capture__size": list(SMALL_SIZE), **small_capture()}  # the shared R25 helpers (r42_cells)


def small_problems(attempts, **changes):
    task = "i27-s5-w1"
    record = record_doc(task)
    replay = replay_doc(task, record, **{**SMALL, **changes})
    return msc.check_replay(replay, spec_of(task), record, attempts)


def test_a_small_capture_needs_a_reason_an_upscale_and_one_earlier_timeout(world):
    assert small_problems([timeout_attempt()]) == []
    problems = small_problems([timeout_attempt()], frames_capture__upscale_to=None)
    assert any("upscale" in p for p in problems)
    problems = small_problems([timeout_attempt()], frames_capture__size_reason=" ")
    assert any("no reason" in p for p in problems)


@pytest.mark.parametrize(
    "attempts",
    [
        [],  # a reason alone is not enough: no earlier attempt
        [timeout_attempt(), timeout_attempt()],  # exactly one
        [timeout_attempt(frames_capture_size=[48, 27])],  # not at the wanted size
        [timeout_attempt(playmode_failures=[])],  # failed for no PlayMode reason on record
        [
            timeout_attempt(
                playmode_failures=[{"message": "Timeout value of 1 ms"}, {"message": "x"}]
            )
        ],
        [timeout_attempt(playmode_failures=[{"message": "NullReferenceException"}])],
    ],
)
def test_a_small_capture_without_exactly_one_earlier_timeout_is_refused(world, attempts):
    problems = small_problems(attempts)
    assert any("exactly one earlier" in p for p in problems), problems


def test_a_full_size_capture_needs_no_earlier_attempt(world):
    task = "i27-s2-w2"
    record = record_doc(task)
    assert msc.check_replay(replay_doc(task, record), spec_of(task), record, []) == []


# --- load_recording -------------------------------------------------------------------------


def test_load_recording_returns_the_hazard_and_control_episodes_of_a_task_with_a_control(world):
    rec = load(world, "i27-s5-w1")
    assert rec.has_control and set(rec.episodes) == {"hazard", "control"}
    assert all(len(ep.entries) == COUNT and ep.size == SIZE for ep in rec.episodes.values())


def test_load_recording_returns_only_the_hazard_episode_of_a_task_without_a_control(world):
    rec = load(world, "i27-s2-w2")
    assert not rec.has_control and set(rec.episodes) == {"hazard"}


def test_a_job_whose_control_scene_disagrees_with_the_record_is_refused(world):
    task = "i27-s2-w2"
    directory = make(world, task, job=job_doc(task, control_scene={"x": 1}))
    with pytest.raises(msc.RecordingRefused, match="control"):
        load(world, task, directory)


def test_a_missing_control_episode_of_a_task_with_a_control_is_refused(world):
    task = "i27-s5-w1"
    directory = make(world, task, episodes=["hazard"])
    with pytest.raises(msc.RecordingRefused, match="do not check out"):
        load(world, task, directory)


def test_a_changed_or_missing_frame_is_refused(world):
    task = "i27-s5-w1"
    directory = make(world, task)
    Image.new("RGB", SIZE, (1, 2, 3)).save(directory / "frames" / "control" / "frame_000007.png")
    with pytest.raises(msc.RecordingRefused, match="differs"):
        load(world, task, directory)
    other = make(world, task, name="other")
    (other / "frames" / "hazard" / "frame_000003.png").unlink()
    with pytest.raises(msc.RecordingRefused, match="do not check out"):
        load(world, task, other)


def test_a_frames_sha256_listing_other_files_is_refused(world):
    task = "i27-s2-w2"
    directory = make(world, task)
    with (directory / "frames.sha256").open("a", encoding="utf-8") as handle:
        handle.write(f"{'0' * 64}  frames/control/frame_000000.png\n")
    with pytest.raises(msc.RecordingRefused, match="other files"):
        load(world, task, directory)


def test_frames_of_another_size_than_the_replay_says_are_refused(world):
    task = "i27-s2-w2"
    record = record_doc(task)
    claim = replay_doc(
        task,
        record,
        size=(192, 108),
        frames_capture__size_reason="x",
        frames_capture__upscale_to=[1280, 720],
    )
    directory = make(world, task, replay=claim)  # frames are 96x54 on disk
    write_attempt(Path(f"{directory}.attempt1-1280x720-timeout"))
    with pytest.raises(msc.RecordingRefused, match="replay says"):
        load(world, task, directory)


def test_a_replay_that_did_not_match_is_refused_before_its_frames_are_read(world):
    task = "i27-s2-w2"
    record = record_doc(task)
    directory = make(world, task, replay=replay_doc(task, record, exit_code=3, match=False))
    with pytest.raises(msc.RecordingRefused, match="match"):
        load(world, task, directory)


def test_a_missing_replay_json_is_refused(world):
    directory = make(world, "i27-s2-w2")
    (directory / "replay.json").unlink()
    with pytest.raises(msc.RecordingRefused, match="cannot read"):
        load(world, "i27-s2-w2", directory)


def test_a_small_capture_is_read_and_its_provenance_says_it_is_scaled(world, monkeypatch):
    task = "i27-s5-w1"
    record = record_doc(task)
    replay = replay_doc(
        task,
        record,
        size=(48, 27),
        frames_capture__size_reason="timeout",
        frames_capture__upscale_to=[1280, 720],
    )
    directory = make(world, task, size=(48, 27), replay=replay)
    write_attempt(Path(f"{directory}.attempt1-1280x720-timeout"))
    rec = load(world, task, directory)
    note = msc.episode_provenance(rec, rec.episodes["hazard"])["size_note"]
    assert "scaled to 1280x720" in note and "timeout" in note
    monkeypatch.setattr(msc, "OUT_SIZE", SIZE)  # a capture the size of the clip
    full = load(world, "i27-s2-w2")
    assert "no scaling" in msc.episode_provenance(full, full.episodes["hazard"])["size_note"]


# --- earlier attempts (a launch that failed is renamed, never deleted) ----------------------------


def write_attempt(directory, *, message="Timeout value of 180000 ms was exceeded.", size=None):
    directory.mkdir(parents=True)
    (directory / "evidence").mkdir()
    (directory / "replay.json").write_text(
        json.dumps(
            {
                "exit_code": 3,
                "match": False,
                "replayed_verdict": {"predicates": {"build_and_episode": False}},
                "suite": {"returncode": 2, "seconds": 289.0},
                "frames_capture": {"size": size or list(msc.CAPTURE_SIZE)},
                "frames": {
                    "problems": ["control: no frames.json"],
                    "episodes": {"hazard": {"files": 750}},
                },
            }
        ),
        encoding="utf-8",
    )
    (directory / "evidence" / "playmode-results.xml").write_text(
        '<test-run><test-case fullname="T.Episode" result="Failed" duration="180.2">'
        f"<failure><message><![CDATA[{message}]]></message></failure></test-case>"
        '<test-case fullname="T.Other" result="Passed" duration="1"/></test-run>',
        encoding="utf-8",
    )


def test_a_failed_earlier_attempt_beside_the_recording_is_named_with_why_it_failed(world):
    directory = make(world, "i27-s5-w1")
    write_attempt(Path(f"{directory}.attempt1-1280x720-timeout"))
    (attempt,) = msc.earlier_attempts(directory)
    assert attempt["exit_code"] == 3 and attempt["match"] is False
    assert attempt["frames_capture_size"] == list(msc.CAPTURE_SIZE)
    assert attempt["suite_seconds"] == 289.0 and attempt["renamed_from"] == str(directory)
    assert attempt["frames_per_episode"] == {"hazard": 750}
    assert attempt["playmode_failures"] == [
        {
            "name": "T.Episode",
            "duration_s": 180.2,
            "message": "Timeout value of 180000 ms was exceeded.",
        }
    ]
    assert attempt["replay_json"]["sha256"]
    assert msc.earlier_attempts(make(world, "i27-s8-w1")) == []  # a task with none says so


def test_an_unreadable_earlier_attempt_is_listed_as_unreadable(world):
    directory = make(world, "i27-s5-w1")
    broken = Path(f"{directory}.attempt1")
    broken.mkdir()
    (attempt,) = msc.earlier_attempts(directory)
    assert "unreadable" in attempt and msc.playmode_failures(broken / "evidence") == []


# --- R42 cells (load_cell), R25/U6 through the cell, the redress (M10, V11b-2) ---------------------


def load_cell(world, task, cell, **kw):
    return msc.load_cell(spec_of(task), cell, record_doc(task), {"ref": "HEAD"}, **kw)


def test_load_cell_takes_the_accepted_launch_with_the_earlier_ones_as_attempts(world):
    task = "i27-s8-w1"
    cell = write_cell(world["tmp"] / "raw" / f"{task}-s11", task, record_doc(task), earlier=2)
    rec = load_cell(world, task, cell)
    assert (rec.directory, rec.cell_dir, rec.launches["accepted_launch"]) == (cell / "launch-3", cell, 3)
    assert rec.has_control and set(rec.episodes) == {"hazard", "control"}
    prov = msc.recording_provenance(rec, TASKS[task][1], {})
    block = prov["launches"]
    assert [row["launch"] for row in block["launches"]] == [1, 2, 3] and block["launches_used"] == 3
    assert block["accepted_launch"] == 3 and block["launch_dir"] == str(cell / "launch-3")
    assert block["same_recording_as"] is None and block["acceptance"].startswith("R42")
    assert block["launches_json"]["sha256"] == cc.file_sha256(cell / "launches.json")
    assert prov["directory"] == str(cell / "launch-3") and prov["redress"] is None
    assert msc.recording_provenance(load(world, task), TASKS[task][1], {})["launches"] is None  # read without launches


def test_load_cell_refuses_a_cell_that_is_not_an_accepted_r42_recording(world):
    task = "i27-s2-w2"
    with pytest.raises(msc.RecordingRefused, match="i27-s2-w2: no launches.json"):
        load_cell(world, task, world["tmp"] / "missing")
    cell = write_cell(world["tmp"] / "later", task, record_doc(task), earlier=1)
    doc = json.loads((cell / "launches.json").read_text())
    doc["launches"][0].update(exit=0, match=True)  # a match before the accepted one
    (cell / "launches.json").write_text(json.dumps(doc))
    with pytest.raises(msc.RecordingRefused, match="first match"):
        load_cell(world, task, cell)
    cell = write_cell(world["tmp"] / "six", task, record_doc(task), earlier=5)
    with pytest.raises(msc.RecordingRefused, match="R42 allows 5"):
        load_cell(world, task, cell)
    cell = write_cell(world["tmp"] / "gone", task, record_doc(task), earlier=1)
    (cell / "launch-1" / "replay.json").unlink()
    (cell / "launch-1").rmdir()
    with pytest.raises(msc.RecordingRefused, match="launch directories"):
        load_cell(world, task, cell)


@pytest.mark.parametrize(("earlier", "timeout", "ok"), R25_CASES)
def test_a_960x540_cell_needs_exactly_one_earlier_playmode_timeout_launch_r25(world, earlier, timeout, ok):
    """R25/U6 through the R42 cell: the accepted small launch (960x540, here SMALL_SIZE) is taken
    after exactly one earlier full-size launch whose PlayMode failures are all timeouts, and its
    provenance says it is scaled and why; refused after none, two, or one that failed otherwise."""
    task = "i27-s5-w1"
    record = record_doc(task)
    replay = replay_doc(task, record, size=SMALL_SIZE, **small_capture())
    cell = write_cell(world["tmp"] / "raw" / f"{task}-s11", task, record, earlier=earlier, replay=replay,
                      size=SMALL_SIZE, earlier_size=SIZE, timeout=timeout)  # fmt: skip
    if not ok:
        with pytest.raises(msc.RecordingRefused, match="exactly one earlier"):
            load_cell(world, task, cell)
        return
    rec = load_cell(world, task, cell)
    assert rec.directory.name == "launch-2" and all(ep.size == SMALL_SIZE for ep in rec.episodes.values())
    note = msc.episode_provenance(rec, rec.episodes["hazard"])["size_note"]
    assert "scaled to 1280x720" in note and "R25/U6" in note
    prov = msc.recording_provenance(rec, TASKS[task][1], {})
    (row1, row2) = prov["launches"]["launches"]
    assert (row1["exit"], row1["match"], row2["exit"], row2["match"]) == (3, False, 0, True)
    (attempt,) = prov["earlier_attempts"]  # the grounds: launch 1, full size, PlayMode timeouts only
    assert (attempt["launch"], attempt["frames_capture_size"], attempt["playmode_timeouts_only"]) == (1, list(SIZE), True)


def test_a_redressed_replay_is_taken_at_the_apply_records_head_with_its_redress(world):
    task = "i27-s5-w1"
    record = record_doc(task)
    expected = apply_record(world["tmp"] / "apply-site.json", "site")
    replay = replay_doc(task, record, **redressed(expected))

    def check(doc, **kw):
        return msc.check_replay(doc, spec_of(task), record, [], **kw)

    assert check(replay, worktree_commit=APPLY_HEAD, redress=expected) == []
    archived = check(replay)  # the archived site worktree expected: another commit, and a redress
    assert any(p.startswith("worktree") for p in archived) and any("none expected" in p for p in archived)
    assert check(replay, worktree_commit=APPLY_HEAD, redress={**expected, "patches": []}) == [
        "redress.patches differs from the apply record's"]  # fmt: skip
    plain = replay_doc(task, record, worktree={"commit": APPLY_HEAD, "dirty": False})
    assert check(plain, worktree_commit=APPLY_HEAD, redress=expected) == ["the replay has no redress record, one is expected"]


def test_a_redressed_cell_needs_the_apply_records_head_and_its_provenance_carries_the_redress(world):
    task = "i27-s2-w2"
    record = record_doc(task)
    expected = apply_record(world["tmp"] / "apply-site.json", "site")
    cell = write_cell(world["tmp"] / "cell", task, record, replay=replay_doc(task, record, **redressed(expected)))
    rec = load_cell(world, task, cell, worktree_commit=APPLY_HEAD, redress=expected)
    redress = msc.recording_provenance(rec, TASKS[task][1], {})["redress"]
    assert redress == expected and redress["base"]["name"] == "archive/isarc27/site-tasks"
    assert [p["sha256"] for p in redress["patches"]] == ["5" * 64]
    with pytest.raises(msc.RecordingRefused, match="none expected"):
        load_cell(world, task, cell)  # the archived build expected


# --- the prompt and the worktree ------------------------------------------------------------


def prompt_of(world, task):
    rec = load(world, task)
    return msc.task_prompt(world["site"], rec, clone=world["clone"], ref="HEAD"), rec


def test_the_prompt_is_the_task_sets_and_its_hash_is_checked_three_ways(world):
    (prompt, check), _rec = prompt_of(world, "i27-s5-w1")
    assert prompt == TASKS["i27-s5-w1"][1]
    assert check["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()
    assert check["matches"] == ["job.prompt_sha256", "task.truth.prompt_sha256"]
    assert check["task_set_sha256_equals_run_info"] is True


def test_a_prompt_that_does_not_hash_to_the_jobs_is_refused(world):
    task = "i27-s5-w1"
    directory = make(world, task, job=job_doc(task, prompt_sha256="0" * 64))
    rec = load(world, task, directory)
    with pytest.raises(msc.RecordingRefused, match="sha256 of the prompt"):
        msc.task_prompt(world["site"], rec, clone=world["clone"], ref="HEAD")


def test_a_task_set_that_is_not_the_formal_runs_is_refused(world):
    rec = load(world, "i27-s5-w1")
    path = world["site"] / msc.TASKS_FILE
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(msc.RecordingRefused, match="not the task set the formal run used"):
        msc.task_prompt(world["site"], rec, clone=world["clone"], ref="HEAD")


def test_a_task_the_set_does_not_have_once_is_refused(world):
    rec = load(world, "i27-s5-w1")
    tasks = json.loads(world["tasks_text"])
    tasks["tasks"].append(dict(tasks["tasks"][1]))
    text = json.dumps(tasks)
    (world["site"] / msc.TASKS_FILE).write_text(text, encoding="utf-8")
    commit_files(
        world["clone"],
        {
            msc.RUN_INFO: json.dumps(
                {"tasks_file_sha256": hashlib.sha256(text.encode()).hexdigest()}
            )
        },
        "r",
    )
    with pytest.raises(msc.RecordingRefused, match="2 tasks named"):
        msc.task_prompt(world["site"], rec, clone=world["clone"], ref="HEAD")


def test_the_worktree_is_named_with_its_commits_the_diff_and_the_archive_tag(world):
    recs = [load(world, "i27-s2-w2")]
    info = msc.site_worktree_info(world["site"], recs)
    assert info["commit"] == world["added"] and info["formal_run_commit"] == world["formal"]
    assert info["detached"] is True and info["branch"] is None and info["dirty"] is False
    assert info["repo"] == "git@example.invalid:old/repo.git"
    assert info["diff_formal_run_to_worktree"]["names"] == sorted(msc.ALLOWED_DIFF)
    assert info["archive_tag"]["name"] == "archive/isarc27/site-tasks"
    assert info["archive_tag"]["peels_to_in_the_lanes_clone"] is None  # not fetched into
    assert info["replay_commits"] == {"i27-s2-w2": msc.SITE_COMMIT}


def test_the_archive_tag_is_checked_where_the_clone_has_it(world):
    git(world["site"], "tag", "-a", "-m", "t", "archive/isarc27/site-tasks", world["added"])
    info = msc.site_worktree_info(world["site"], [])
    assert info["archive_tag"]["peels_to_in_the_lanes_clone"] == world["added"]
    git(world["site"], "tag", "-f", "-a", "-m", "t", "archive/isarc27/site-tasks", world["formal"])
    with pytest.raises(msc.RecordingRefused, match="tag"):
        msc.site_worktree_info(world["site"], [])


def test_a_worktree_at_another_commit_or_with_a_wider_diff_is_refused(world, monkeypatch):
    git(world["site"], "checkout", "-q", "--detach", world["formal"])
    with pytest.raises(msc.RecordingRefused, match="not"):
        msc.site_worktree_info(world["site"], [])
    git(world["site"], "checkout", "-q", "--detach", world["added"])
    extra = commit_files(world["site"], {"src/unity.cs": "changed\n"}, "extra")
    monkeypatch.setattr(msc, "SITE_COMMIT", extra)
    with pytest.raises(msc.RecordingRefused, match="more than"):
        msc.site_worktree_info(world["site"], [])


# --- what is burned on screen ---------------------------------------------------------------


def test_the_prompt_card_is_the_heading_and_the_quoted_prompt_wrapped_at_spaces_only():
    for task, expected in EXPECTED_CARD.items():
        assert msc.card_lines(task, 11, TASKS[task][1]) == expected
        assert " ".join(expected[1:]) == f'"{TASKS[task][1]}"'  # every word, in order


def test_the_card_seed_is_the_records_not_a_constant(world):
    import dataclasses

    rec = load(world, "i27-s2-w2")
    other = dataclasses.replace(rec, record={**rec.record, "seed": 22})
    assert msc.cell_text(other, TASKS["i27-s2-w2"][1])["card_lines"][0] == (
        "Site task i27-s2-w2, seed 22"
    )
    assert msc.card_lines("t", 33, "p")[0] == "Site task t, seed 33"


def test_a_prompt_the_wrapping_would_change_is_refused():
    with pytest.raises(ValueError, match="whitespace"):
        msc.card_lines("i27-s2-w2", 11, "two  spaces")


def test_a_card_lasts_the_longer_of_four_seconds_and_characters_over_twenty_u16():
    frames_of = {t: cc.verbatim_card_frames(v[1]) for t, v in TASKS.items()}
    # 135, 169 and 141 characters: 6.75 s, 8.45 s, 7.05 s (the rule's own numbers, typed here)
    assert [len(v[1]) for v in TASKS.values()] == [135, 169, 141]
    assert frames_of == {"i27-s2-w2": 169, "i27-s5-w1": 211, "i27-s8-w1": 176}
    assert msc.end_text()["frames"] == 105  # 84 characters: 4.2 s, above the 4 s floor
    assert msc.end_text()["lines"] == EXPECTED_END


def test_the_captions_of_a_task_with_a_control_are_status_left_control_code_right_source_below(
    world,
):
    text = msc.cell_text(load(world, "i27-s5-w1"), TASKS["i27-s5-w1"][1])
    assert text["layout"] == "side_by_side"
    assert text["labels"] == ["hazard scene", "control scene"]
    assert text["columns"] == EXPECTED_S5_COLUMNS
    assert text["burned_lines"] == [
        *EXPECTED_CARD["i27-s5-w1"],
        "hazard scene",
        "control scene",
        *EXPECTED_S5_COLUMNS[0],
        *EXPECTED_S5_COLUMNS[1],
        EXPECTED_FOOTER,
    ]
    assert text["footer"] == EXPECTED_FOOTER


def test_a_task_without_a_control_is_one_full_width_task_scene(world):
    text = msc.cell_text(load(world, "i27-s2-w2"), TASKS["i27-s2-w2"][1])
    assert text["layout"] == "full_width"
    assert text["label"] == EXPECTED_S2_LABEL and text["caption"] == EXPECTED_S2_CAPTION
    assert text["footer"] == EXPECTED_FOOTER
    assert text["burned_lines"][-3:] == [EXPECTED_S2_LABEL, *EXPECTED_S2_CAPTION, EXPECTED_FOOTER]
    assert "control" not in " ".join(text["burned_lines"])


def test_the_captions_follow_the_record_not_the_code():
    record = record_doc("i27-s5-w1", status="passed", outcome_code="OTHER_CODE")
    record["executions"][0]["verification"]["control_outcome_code"] = "OTHER_CONTROL"
    assert msc.status_line(record) == "status: passed | outcome_code: OTHER_CODE"
    assert msc.control_line(record) == "control_outcome_code: OTHER_CONTROL"
    with pytest.raises(KeyError):
        msc.control_line({"executions": [{"verification": {}}]})


def test_the_plan_lists_every_burned_line_in_order(world):
    recs = [load(world, t) for t in TASKS]
    text = msc.plan_text(recs, {t: v[1] for t, v in TASKS.items()})
    lines = text["burned_lines"]
    assert lines[0] == "Site task i27-s2-w2, seed 11" and lines[-2:] == EXPECTED_END
    assert [ln for ln in lines if ln.startswith("Site task")] == [
        f"Site task {t}, seed 11" for t in TASKS
    ]
    assert lines.count("source: site formal run") == 3


# --- the machinery check ---------------------------------------------------------------------


def machinery_file(world, **mutate):
    data = {
        t: [{"visible": True, "episode": "hazard", "frame": 5, "what": "a crane"}] for t in TASKS
    }
    data["i27-s5-w1"].append(
        {"visible": False, "episode": "control", "frame": 9, "what": "none in this view"}
    )
    for key, value in mutate.items():
        _set(data, key, value)
    path = world["tmp"] / "machinery.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_the_machinery_check_needs_real_frames_and_a_note_for_every_task(world):
    recs = [load(world, t) for t in TASKS]
    checked = msc.load_machinery_check(machinery_file(world), recs)
    assert set(checked) == set(TASKS) and checked["i27-s2-w2"][0]["frame"] == 5
    assert [o["episode"] for o in checked["i27-s5-w1"]] == ["hazard", "control"]
    assert checked["i27-s5-w1"][1]["visible"] is False


@pytest.mark.parametrize(
    "mutate",
    [
        {"i27-s2-w2__0__visible": "yes"},
        {"i27-s2-w2__0__frame": COUNT},
        {"i27-s2-w2__0__frame": -1},
        {"i27-s2-w2__0__episode": "control"},  # s2 has no control episode
        {"i27-s5-w1__1__what": " "},
    ],
)
def test_an_incomplete_machinery_check_is_refused(world, mutate):
    recs = [load(world, t) for t in TASKS]
    with pytest.raises(msc.RecordingRefused, match="machinery check"):
        msc.load_machinery_check(machinery_file(world, **mutate), recs)


def test_a_machinery_check_missing_a_task_or_unreadable_is_refused(world):
    recs = [load(world, t) for t in TASKS]
    path = machinery_file(world)
    data = json.loads(path.read_text())
    del data["i27-s8-w1"]
    path.write_text(json.dumps(data))
    with pytest.raises(msc.RecordingRefused, match="no entry"):
        msc.load_machinery_check(path, recs)
    data["i27-s8-w1"] = []
    path.write_text(json.dumps(data))
    with pytest.raises(msc.RecordingRefused, match="no entry"):
        msc.load_machinery_check(path, recs)
    with pytest.raises(msc.RecordingRefused, match="cannot read"):
        msc.load_machinery_check(world["tmp"] / "none.json", recs)


# --- a real build, from tiny recordings ---------------------------------------------------------


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The clip built once (the patches hold while it builds); returns the result and the pieces."""
    from video import preflight

    base = tmp_path_factory.mktemp("site-clip")
    video_root = base / "video"
    video_root.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(msc, "EPISODE_FRAMES", COUNT)
        patch.setattr(msc, "CAPTURE_SIZE", SIZE)
        patch.setattr(preflight, "VIDEO_ROOT", str(video_root))
        site = base / "site"
        site.mkdir()
        git(site, "init", "-q", "-b", "main")
        git(site, "remote", "add", "origin", "git@example.invalid:old/repo.git")
        tasks_text = json.dumps(
            {
                "tasks": [
                    {
                        "task_id": t,
                        "prompt": v[1],
                        "truth": {"prompt_sha256": hashlib.sha256(v[1].encode()).hexdigest()},
                    }
                    for t, v in TASKS.items()
                ]
            }
        )
        formal = commit_files(site, {msc.TASKS_FILE: tasks_text}, "formal")
        added = commit_files(site, {n: "# new\n" for n in msc.ALLOWED_DIFF}, "added")
        git(site, "checkout", "-q", "--detach")
        clone = base / "clone"
        clone.mkdir()
        git(clone, "init", "-q", "-b", "main")
        git(clone, "remote", "add", "origin", "git@example.invalid:new/repo.git")
        files = {
            msc.RECORD_PATH.format(run_id=v[0]): json.dumps(record_doc(t)) for t, v in TASKS.items()
        }
        files[msc.RUN_INFO] = json.dumps(
            {"tasks_file_sha256": hashlib.sha256(tasks_text.encode()).hexdigest()}
        )
        commit_files(clone, files, "records")
        patch.setattr(msc, "SITE_COMMIT", added)
        patch.setattr(msc, "FORMAL_COMMIT", formal)
        recs, prompts, checks = [], {}, {}
        for task in TASKS:
            record = record_doc(task)
            cell = video_root / "raw" / "site_tasks" / f"{task}-s11"
            # R42: s5's first launch timed out (recorded); the second, at full size, was accepted
            write_cell(cell, task, record, earlier=int(task == "i27-s5-w1"), earlier_size=SIZE, timeout=True)
            rec = msc.load_cell(spec_of(task), cell, record, {"ref": "HEAD"})
            recs.append(rec)
            prompts[task], checks[task] = msc.task_prompt(site, rec, clone=clone, ref="HEAD")
        machinery = {
            t: [
                {
                    "visible": t != "i27-s8-w1",
                    "episode": "hazard",
                    "frame": 7 + i,
                    "what": f"seen {t}",
                }
            ]
            for i, t in enumerate(TASKS)
        }
        machinery["i27-s5-w1"].append(
            {"visible": False, "episode": "control", "frame": 20, "what": "not in this view"}
        )
        tool = cc.tool_info(
            clone, ["python", "-m", "video.make_site_clip"], "video/make_site_clip.py"
        )
        info = msc.site_worktree_info(site, recs)
        out_root = video_root / "clips"
        result = msc.render(
            recs,
            prompts,
            checks,
            machinery,
            worktree_info=info,
            out_root=out_root,
            threads=2,
            tool=tool,
            manifest_entry=msc.manifest_entry(msc.DEFAULT_MANIFEST),
        )
    return {
        "result": result,
        "recs": recs,
        "prompts": prompts,
        "out_root": out_root,
        "video_root": video_root,
        "document": result["document"],
        "clip": result["clip"],
        "machinery": machinery,
        "site_commit": added,
        "formal_commit": formal,
    }


@pytest.fixture
def at_built_root(built, monkeypatch):
    from video import preflight

    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(built["video_root"]))
    return built["video_root"]


def starts(built):
    """Clip frame where each part starts: card and episode of each task, then the end card."""
    cells = built["document"]["sources"]["cells"]
    return {
        **{
            t: (c["clip_frames"]["card_start"], c["clip_frames"]["episode_start"])
            for t, c in cells.items()
        },
        "end": built["document"]["output"]["frames"] - msc.end_text()["frames"],
    }


def black_canvas():
    return Image.new("RGBA", (1280, 720), (0, 0, 0, 255))


def differing(a, b, box, threshold=80):
    diff = ImageChops.difference(a.convert("RGB").crop(box), b.convert("RGB").crop(box))
    r, g, b_ = diff.split()
    return (
        ImageChops.lighter(ImageChops.lighter(r, g), b_)
        .point(lambda v: 255 if v > threshold else 0)
        .histogram()[255]
    )


def test_the_clip_is_the_three_cards_the_whole_episodes_and_the_end_card(built):
    document = built["document"]
    cards = [cc.verbatim_card_frames(built["prompts"][t]) for t in TASKS]
    assert document["output"]["frames"] == sum(cards) + 3 * COUNT + 105
    assert starts(built) == {
        "i27-s2-w2": (0, cards[0]),
        "i27-s5-w1": (cards[0] + COUNT, cards[0] + COUNT + cards[1]),
        "i27-s8-w1": (sum(cards[:2]) + 2 * COUNT, sum(cards[:2]) + 2 * COUNT + cards[2]),
        "end": sum(cards) + 3 * COUNT,
    }
    assert document["output"]["size"] == [1280, 720] and document["output"]["fps"] == 25
    assert document["output"]["contract"] == cc.CONTRACT_TEXT and document["output"]["streams"] == [
        "Video"
    ]


def test_each_card_shows_exactly_its_expected_lines(built, at_built_root, decode_frame):
    for task, expected in EXPECTED_CARD.items():
        card_start, _ = starts(built)[task]
        frame = decode_frame(built["clip"], card_start + 10)
        reference = overlay.render_text_png(
            expected,
            (1280, 720),
            at_built_root / f"expected-{task}.png",
            px=compose.CARD_PX,
            background=overlay.CARD_BACKGROUND,
        )
        with Image.open(reference) as image:
            assert differing(frame, image, (0, 0, 1280, 720)) < 150
        changed = overlay.render_text_png(
            [*expected[:-1], expected[-1].replace("slab", "slabs").replace("cart", "carts")],
            (1280, 720),
            at_built_root / f"changed-{task}.png",
            px=compose.CARD_PX,
            background=overlay.CARD_BACKGROUND,
        )
        with Image.open(changed) as image:
            assert differing(frame, image, (0, 0, 1280, 720)) > 150


def test_the_end_card_shows_the_two_lines(built, at_built_root, decode_frame):
    frame = decode_frame(built["clip"], starts(built)["end"] + 20)
    reference = overlay.render_text_png(
        EXPECTED_END,
        (1280, 720),
        at_built_root / "end.png",
        px=compose.CARD_PX,
        background=overlay.CARD_BACKGROUND,
    )
    with Image.open(reference) as image:
        assert differing(frame, image, (0, 0, 1280, 720)) < 150
    wrong = overlay.render_text_png(
        ["Background machinery is static.", EXPECTED_END[1]],
        (1280, 720),
        at_built_root / "wrong-end.png",
        px=compose.CARD_PX,
        background=overlay.CARD_BACKGROUND,
    )
    with Image.open(wrong) as image:
        assert differing(frame, image, (0, 0, 1280, 720)) > 150


def expected_side_labels(root):
    canvas = black_canvas()
    for i, label in enumerate(["hazard scene", "control scene"]):
        strip = overlay.render_text_png(
            [label],
            (compose.TILE_WIDTH, compose.LABEL_HEIGHT),
            root / f"label{i}.png",
            px=compose.LABEL_PX,
        )
        with Image.open(strip) as image:
            canvas.alpha_composite(
                image.convert("RGBA"),
                (i * compose.TILE_WIDTH, compose.TILE_TOP - compose.LABEL_HEIGHT),
            )
    return canvas


def test_a_task_with_a_control_shows_the_two_labels_and_the_two_captions(
    built, at_built_root, decode_frame
):
    _, episode = starts(built)["i27-s5-w1"]
    frame = decode_frame(built["clip"], episode + 5)
    assert differing(frame, expected_side_labels(at_built_root), (0, 120, 1280, 180)) < 25
    wanted = black_canvas()
    wanted.alpha_composite(
        Image.open(
            overlay.render_overlay_columns(
                EXPECTED_S5_COLUMNS,
                (1280, 720),
                at_built_root / "cols.png",
                footer=EXPECTED_FOOTER,
            )
        ).convert("RGBA")
    )
    assert differing(frame, wanted, (0, 540, 1280, 720)) < 25
    swapped = black_canvas()
    swapped.alpha_composite(
        Image.open(
            overlay.render_overlay_columns(
                EXPECTED_S5_COLUMNS[::-1],
                (1280, 720),
                at_built_root / "sw.png",
                footer=EXPECTED_FOOTER,
            )
        ).convert("RGBA")
    )
    assert differing(frame, swapped, (0, 540, 1280, 720)) > 150
    inside = black_canvas()  # the control: the source line inside the hazard caption box
    inside.alpha_composite(
        Image.open(
            overlay.render_overlay_columns(
                [[*EXPECTED_S5_COLUMNS[0], EXPECTED_FOOTER], EXPECTED_S5_COLUMNS[1]],
                (1280, 720),
                at_built_root / "inside.png",
            )
        ).convert("RGBA")
    )
    assert differing(frame, inside, (0, 540, 1280, 720)) > 150
    footer = frame.crop((0, 670, 1280, 720)).convert("L").point(lambda v: 255 if v > 128 else 0)
    left, _top, right, _bottom = footer.getbbox()  # the source line: centred under both tiles
    assert abs((left + right) / 2 - 640) < 4 and left > 400 and right < 880
    assert (
        differing(frame, expected_side_labels(at_built_root), (0, 0, 1280, 120)) == 0
    )  # no other text


def test_the_hazard_is_on_the_left_and_the_control_on_the_right(built, decode_frame):
    task = "i27-s5-w1"
    _, episode = starts(built)["i27-s5-w1"]
    rec = next(r for r in built["recs"] if r.spec.task_id == task)
    frame = decode_frame(built["clip"], episode + 10)
    for side, name in ((0, "hazard"), (1, "control")):
        with Image.open(rec.episodes[name].directory / "frame_000010.png") as source:
            tile = source.convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
        box = (side * 640 + 20, 200, side * 640 + 620, 520)
        mine = frame.crop(box).resize((1, 1)).getpixel((0, 0))
        want = tile.crop((20, 20, 620, 340)).resize((1, 1)).getpixel((0, 0))
        assert max(abs(a - b) for a, b in zip(mine, want, strict=True)) < 6


def test_a_task_without_a_control_is_one_full_width_picture_with_a_label_and_a_caption(
    built, at_built_root, decode_frame
):
    task = "i27-s2-w2"
    _, episode = starts(built)["i27-s2-w2"]
    rec = next(r for r in built["recs"] if r.spec.task_id == task)
    frame = decode_frame(built["clip"], episode + 10)
    with Image.open(rec.episodes["hazard"].directory / "frame_000010.png") as source:
        plain = source.convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
    middle = (0, 200, 1280, 520)  # nothing is drawn over the middle of the picture
    assert differing(frame, plain, middle, threshold=12) == 0
    pair = overlay.render_overlay_pair(
        [EXPECTED_S2_LABEL],
        EXPECTED_S2_CAPTION,
        (1280, 720),
        at_built_root / "pair.png",
        footer=EXPECTED_FOOTER,
    )
    wanted = plain.convert("RGBA")
    wanted.alpha_composite(Image.open(pair).convert("RGBA"))
    assert differing(frame, wanted, (0, 0, 1280, 660), threshold=40) < 60  # label and caption
    strip = (300, 660, 980, 720)  # the footer, a line of text on the picture (no box behind it)
    assert differing(frame, wanted, strip, threshold=100) < 25
    assert differing(frame, plain, strip, threshold=100) > 1000
    wrong = overlay.render_overlay_pair(
        ["hazard scene"],
        EXPECTED_S2_CAPTION,
        (1280, 720),
        at_built_root / "wrong.png",
        footer=EXPECTED_FOOTER,
    )
    other = plain.convert("RGBA")
    other.alpha_composite(Image.open(wrong).convert("RGBA"))
    assert differing(frame, other, (0, 0, 1280, 120), threshold=40) > 40
    nofooter = overlay.render_overlay_pair(
        [EXPECTED_S2_LABEL], EXPECTED_S2_CAPTION, (1280, 720), at_built_root / "nofooter.png"
    )
    bare = plain.convert("RGBA")
    bare.alpha_composite(Image.open(nofooter).convert("RGBA"))
    assert differing(frame, bare, (0, 600, 1280, 720), threshold=40) > 60  # the footer is there


def test_the_provenance_names_the_code_the_worktree_the_formal_run_and_every_cell(built):
    document = built["document"]
    assert document["clip_id"] == "site_tasks" and document["tier"] == 1 and document["rq"] == "RQ2"
    assert (
        document["tool"]["repo"] == "git@example.invalid:new/repo.git"
        and document["tool"]["commit"]
    )
    worktree = document["sources"]["site_worktree"]
    assert (
        worktree["commit"] == built["site_commit"]
        and worktree["formal_run_commit"] == built["formal_commit"]
    )
    assert worktree["archive_tag"]["name"] == "archive/isarc27/site-tasks"
    assert worktree["diff_formal_run_to_worktree"]["note"] == msc.DIFF_NOTE
    cells = document["sources"]["cells"]
    assert list(cells) == list(TASKS)
    for task, (run_id, prompt, outcome, control) in TASKS.items():
        cell = cells[task]
        assert (
            cell["run_id"] == run_id
            and cell["cell_seed"] == 11
            and cell["job_seed"] == msc.JOB_SEED
        )
        assert cell["candidate_id"] == f"cand-{task}" and cell["prompt"] == prompt
        assert cell["record"]["outcome_code"] == outcome and cell["record"]["ref"] == "HEAD"
        comparison = cell["verdict_comparison"]
        assert comparison["exit_code"] == 0 and comparison["match"] is True
        assert (
            comparison["stored_verdict"]["outcome_code"]
            == comparison["replayed_verdict"]["outcome_code"]
            == outcome
        )
        assert comparison["record_control_outcome_code"] == control
        assert cell["has_control_scene"] is bool(control)
        assert set(cell["episodes"]) == ({"hazard", "control"} if control else {"hazard"})
        for episode in cell["episodes"].values():
            assert episode["count"] == COUNT and len(episode["manifest_sha256"]) == 64
            assert episode["sha256_list_file"]["sha256"]
            # V11d: the whole episode from frame 0, so frame 1 is shown in place of frame 0
            assert episode["first"]["name"] == "frame_000000.png" and episode["first_frame_shown_as"] == 1
            assert episode["first_frame_reason"] == "Unity's first captured frame is not rendered (V11c (c)1)"
    launches = cells["i27-s5-w1"]["launches"]  # R42: every launch's verdict
    assert [(r["launch"], r["exit"], r["match"]) for r in launches["launches"]] == [(1, 3, False), (2, 0, True)]
    assert launches["accepted_launch"] == 2 and cells["i27-s5-w1"]["directory"].endswith("launch-2")
    (attempt,) = cells["i27-s5-w1"]["earlier_attempts"]  # the launch before the accepted one, and why it failed
    assert attempt["launch"] == 1 and attempt["exit_code"] == 3 and attempt["frames_capture_size"] == list(SIZE)
    assert "Timeout value" in attempt["playmode_failures"][0]["message"] and attempt["playmode_timeouts_only"] is True
    assert cells["i27-s2-w2"]["earlier_attempts"] == []
    assert cells["i27-s2-w2"]["launches"]["launches_used"] == 1
    assert all(c["redress"] is None for c in cells.values())  # the archived build
    assert (
        "full width" in cells["i27-s2-w2"]["no_control_scene_note"]
        and cells["i27-s5-w1"]["no_control_scene_note"] is None
    )
    assert document["window_rule"]["window"] is None and document["window_rule"]["speed"] == 1.0


def test_the_provenance_lists_every_burned_line_and_the_machinery_check(built):
    document = built["document"]
    burned = document["on_screen_text"]["burned_lines"]
    assert burned[0] == "Site task i27-s2-w2, seed 11" and burned[-2:] == EXPECTED_END
    assert document["on_screen_text"]["end_card"]["lines"] == EXPECTED_END
    assert document["on_screen_text"]["cells"]["i27-s5-w1"]["columns"] == EXPECTED_S5_COLUMNS
    machinery = document["sources"]["machinery_check"]["by_task"]
    assert machinery["i27-s8-w1"][0]["visible"] is False and machinery["i27-s2-w2"][0]["frame"] == 7
    assert [o["episode"] for o in machinery["i27-s5-w1"]] == ["hazard", "control"]


def test_stills_a_contact_sheet_and_the_provenance_are_written_below_the_out_root(built):
    out_root = built["out_root"]
    sheet = out_root / "site_tasks" / "contact-sheet.png"
    assert sheet.is_file() and built["result"]["contact_sheet"] == sheet
    assert (out_root / "site_tasks.mp4").is_file() and (out_root / "site_tasks.json").is_file()
    stills = built["document"]["output"]["stills"]
    # per task: its card, the four grid frames (1, 10, 20, 29) and the machinery frames (s2: 7,
    # s5: 8 and 20, which is a grid frame, s8: 9); and the end card
    assert len(stills) == (1 + 5) + (1 + 5) + (1 + 5) + 1
    inside = [p for p in out_root.rglob("*") if p.is_file()]
    assert all(str(p).startswith(str(out_root)) for p in inside)
    assert json.loads((out_root / "site_tasks.json").read_text())["schema"] == cc.SCHEMA
    assert not any(p.name.endswith(".tmp") for p in inside)


def run_main(world, root, *args):
    return msc.main(
        [
            "--raw-root",
            str(root / "raw" / "site_tasks"),
            "--worktree",
            str(world["site"]),
            "--record-ref",
            "HEAD",
            *args,
        ],
        root=world["clone"],
    )


def write_cells(video_root, *, replay=None, **kw):
    """The three tasks' R42 cells below ``raw/site_tasks``; ``replay(task, record)`` writes each
    accepted launch's replay.json (default ``replay_doc``)."""
    for task in TASKS:
        record = record_doc(task)
        write_cell(video_root / "raw" / "site_tasks" / f"{task}-s11", task, record,
                   replay=replay(task, record) if replay else None, **kw)  # fmt: skip


def test_plan_only_checks_the_recordings_prints_the_burned_lines_and_writes_nothing(
    world, video_root, capsys
):
    write_cells(video_root, earlier=1)
    before = sorted(p for p in video_root.rglob("*"))
    assert run_main(world, video_root, "--plan-only") == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["burned_lines"][0] == "Site task i27-s2-w2, seed 11"
    assert printed["burned_lines"][-2:] == EXPECTED_END
    assert printed["cards"]["i27-s5-w1"] == [8.45, 211]
    s5 = printed["recordings"]["i27-s5-w1"]
    assert s5["launch_dir"].endswith("i27-s5-w1-s11/launch-2") and s5["launches_used"] == 2
    assert s5["episode_frames"] == {"hazard": COUNT, "control": COUNT} and s5["capture_size"] == list(SIZE)
    assert sorted(video_root.rglob("*")) == before  # nothing written


def test_plan_only_with_the_site_apply_record_takes_redressed_recordings(world, video_root, capsys):
    expected = apply_record(world["tmp"] / "apply-site.json", "site")
    write_cells(video_root, replay=lambda task, record: replay_doc(task, record, **redressed(expected)))
    record_arg = ["--redress-record", str(world["tmp"] / "apply-site.json")]
    assert run_main(world, video_root, "--plan-only", *record_arg) == 0
    assert json.loads(capsys.readouterr().out)["burned_lines"][0] == "Site task i27-s2-w2, seed 11"
    with pytest.raises(msc.RecordingRefused, match="none expected"):
        run_main(world, video_root, "--plan-only")  # without it the archived build is expected
    apply_record(world["tmp"] / "apply-rc3.json", "rc3")
    with pytest.raises(msc.RecordingRefused, match="'rc3', not site"):
        run_main(world, video_root, "--plan-only", "--redress-record", str(world["tmp"] / "apply-rc3.json"))
    bad = world["tmp"] / "apply-bad.json"
    bad.write_text(json.dumps({**json.loads((world["tmp"] / "apply-site.json").read_text()), "manifest": "x"}))
    with pytest.raises(msc.RecordingRefused, match="malformed apply record"):
        run_main(world, video_root, "--plan-only", "--redress-record", str(bad))


def test_a_build_needs_the_machinery_check_file(world, video_root):
    write_cells(video_root)
    with pytest.raises(SystemExit, match="machinery-check"):
        run_main(world, video_root)
    assert not (video_root / "clips").exists()


def test_a_recording_that_does_not_check_out_stops_the_whole_run(world, video_root):
    write_cells(video_root)
    cell = video_root / "raw" / "site_tasks" / "i27-s8-w1-s11"
    (cell / "launch-1" / "frames" / "hazard" / "frame_000001.png").unlink()
    with pytest.raises(msc.RecordingRefused, match="i27-s8-w1"):
        run_main(world, video_root, "--plan-only")


def test_the_contact_sheet_frames_start_at_frame_one_and_end_with_the_last(monkeypatch):
    assert msc.grid_frames(750) == [1, 250, 500, 749]  # never the dark warm-up frame 0
    assert msc.grid_frames(30) == [1, 10, 20, 29]
    monkeypatch.setattr(msc, "EPISODE_FRAMES", 30)
    assert msc.grid_frames() == [1, 10, 20, 29]  # the module's episode length
