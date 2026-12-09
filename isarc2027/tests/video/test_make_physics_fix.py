"""video.make_physics_fix (task V8a): what the record and the recordings must be, what is burned on
screen (Q24), the provenance, and a real build of the clip from tiny synthetic recordings.

The pure parts run on synthetic records and ``replay.json`` documents; the build runs the real ffmpeg
on frames a few pixels wide (scaled up by the encoder). Nothing here touches Unity, the old
repository or the real recordings.
"""

import dataclasses
import json
import os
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
from video import compose, overlay  # noqa: E402
from video import make_physics_fix as mpf  # noqa: E402

COUNT = 30  # frames per tiny episode
SIZE = (96, 54)
TRUE_PREDICATES = ["built_matches_declared", "compile_ok", "within_budget"]
# What is burned on the clip, typed here and not taken from the code under test (Q24).
EXPECTED_CARD_PARAGRAPHS = [
    "Passed after evolution: Capability 4 - Humanoid shelf-to-table placement (c04/C/11)",
    "Executions 0 to 2 failed the verifier. With telemetry-fed evolution between executions,"
    " execution 3 was the first to pass and was selected.",
    "Shown: execution 0 and execution 3, same cell, seed 11.",
]
EXPECTED_LABELS = ["execution 0", "execution 3 (selected)"]
EXPECTED_COLUMNS = [
    [
        "verify_v3: failed | failed predicates:",
        "derived_outcome_available, final_pose, no_unintended_contact, stable_after_release,"
        " task_expected_outcome",
    ],
    ["verify_v3: passed | outcome_code: PLACED"],
]
EXPECTED_FOOTER = "source: Stage 3.1 formal run (c04/C/11)"


def predicates(*false):
    doc = {name: True for name in TRUE_PREDICATES}
    doc.update({name: False for name in false})
    return dict(sorted(doc.items()))


def record_doc(**mutate):
    """The record of c04/C/11 as the real one is shaped (the predicate ids are the real ones)."""
    failed = {
        0: list(mpf.LEFT_FAILED_PREDICATES),
        1: ["derived_outcome_available", "final_pose", "stable_after_release"],
        2: ["no_unintended_contact", "task_expected_outcome"],
    }
    seeds = {0: mpf.LEFT.job_seed, 1: 1474173356, 2: 685805681, 3: mpf.RIGHT.job_seed}
    cands = {0: mpf.LEFT.candidate_id, 1: "cand-1", 2: "cand-2", 3: mpf.RIGHT.candidate_id}
    executions = []
    for i in range(4):
        executions.append(
            {
                "candidate_id": cands[i],
                "evidence_dir": f"/data/runs/execution-{i}",
                "purpose": "hazard",
                "seed": seeds[i],
                "verification": {
                    "compile_fidelity": True,
                    "control_outcome_code": None,
                    "control_passed": None,
                    "error": None,
                    "outcome_code": "PLACED" if i == 3 else None,
                    "predicates": predicates(*failed.get(i, [])),
                    "safety_violation": None,
                },
            }
        )
    executions.append({**executions[3], "purpose": "replay"})
    doc = {
        "schema_version": "stage31-run/v1",
        "matrix": "official",
        "run_id": mpf.RUN_ID,
        "task_id": "s31-c4",
        "task_kind": "C",
        "capability": 4,
        "seed": 11,
        "status": "passed",
        "outcome_code": "PLACED",
        "selection": {
            "candidate_id": mpf.RIGHT.candidate_id,
            "execution_index": 3,
            "passed": True,
        },
        "executions": executions,
    }
    for key, value in mutate.items():
        *path, last = key.split("__")
        node = doc
        for step in path:
            node = node[int(step) if isinstance(node, list) else step]
        node[int(last) if isinstance(node, list) else last] = value
    return doc


# --- the verdict is derived from the predicates -----------------------------------------------


def test_false_predicates_are_listed_in_the_records_order():
    verification = record_doc()["executions"][0]["verification"]
    assert mpf.false_predicates(verification) == list(mpf.LEFT_FAILED_PREDICATES)
    assert mpf.derived_verdict(verification) == "failed"


def test_a_verification_with_no_false_predicate_is_passed():
    verification = record_doc()["executions"][3]["verification"]
    assert (
        mpf.false_predicates(verification) == [] and mpf.derived_verdict(verification) == "passed"
    )


@pytest.mark.parametrize("bad", [None, {}, {"a": 1}, {"a": None}, []])
def test_a_verdict_is_not_derived_from_a_missing_or_incomplete_predicate_map(bad):
    with pytest.raises(ValueError):
        mpf.false_predicates({"predicates": bad})
    with pytest.raises(ValueError):
        mpf.derived_verdict({})


# --- check_record -----------------------------------------------------------------------------


def test_the_real_shaped_record_has_no_problems():
    assert mpf.check_record(record_doc()) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"status": "failed"}, "status"),
        ({"seed": 22}, "cell seed"),
        ({"task_id": "s31-c5"}, "task_id"),
        ({"task_kind": "O1"}, "task_kind"),
        ({"capability": 5}, "capability"),
        ({"matrix": "site"}, "matrix"),
        ({"run_id": "s31-other"}, "run_id"),
        ({"outcome_code": "REACHED_GOAL"}, "outcome_code"),
        ({"selection__execution_index": 2}, "selected execution"),
        ({"selection__execution_index": 0}, "selected execution"),
        ({"selection__passed": False}, "did not pass"),
        ({"selection__candidate_id": "cand-x"}, "selected candidate"),
        ({"executions__0__seed": 5}, "execution 0 seed"),
        ({"executions__3__seed": 5}, "execution 3 seed"),
        ({"executions__3__candidate_id": "cand-x"}, "execution 3 candidate"),
        ({"executions__0__purpose": "replay"}, "execution 0 purpose"),
        ({"executions__3__verification__outcome_code": "REACHED_GOAL"}, "execution 3 outcome"),
    ],
)
def test_a_record_that_is_not_the_cell_is_refused_with_the_reason(mutate, fragment):
    problems = mpf.check_record(record_doc(**mutate))
    assert any(fragment in p for p in problems), problems


@pytest.mark.parametrize("index", [0, 1, 2])
def test_every_execution_before_the_selected_one_must_have_a_false_predicate(index):
    record = record_doc()
    record["executions"][index]["verification"]["predicates"] = predicates()
    problems = mpf.check_record(record)
    assert any(f"execution {index} has no false predicate" in p for p in problems), problems


def test_the_selected_execution_must_have_no_false_predicate():
    record = record_doc()
    record["executions"][3]["verification"]["predicates"] = predicates("compile_ok")
    assert any("execution 3 has false predicates" in p for p in mpf.check_record(record))


def test_execution_0_must_fail_exactly_the_five_predicates_of_the_decision():
    record = record_doc()
    record["executions"][0]["verification"]["predicates"] = predicates("final_pose")
    assert any("execution 0 fails" in p for p in mpf.check_record(record))
    record["executions"][0]["verification"]["predicates"] = predicates(
        *mpf.LEFT_FAILED_PREDICATES, "compile_ok"
    )
    assert any("execution 0 fails" in p for p in mpf.check_record(record))


def test_a_record_with_too_few_executions_or_malformed_predicates_is_refused_not_raised():
    record = record_doc()
    record["executions"] = record["executions"][:2]
    assert any("only 2 executions" in p for p in mpf.check_record(record))
    record = record_doc()
    record["executions"][1]["verification"]["predicates"] = {"a": "yes"}
    assert any("execution 1:" in p for p in mpf.check_record(record))


# --- check_replay -----------------------------------------------------------------------------


def verdict_of(record, side, **mutate):
    stored = record["executions"][side.index]["verification"]
    doc = {
        "compile_fidelity": True,
        "control_outcome_code": None,
        "control_passed": None,
        "error_present": False,
        "outcome_code": stored["outcome_code"],
        "passed": side.verdict == "passed",
        "predicates": dict(stored["predicates"]),
        "safety_violation": None,
    }
    doc.update(mutate)
    return doc


def replay_doc(side, record, size=SIZE, **mutate):
    verdict = verdict_of(record, side)
    doc = {
        "schema": cc.REPLAY_SCHEMA,
        "exit_code": 0,
        "match": True,
        "infra_error": None,
        "post_run_problems": [],
        "execution_index": side.index,
        "execution_purpose": "hazard",
        "seed": side.job_seed,
        "record": {
            "run_id": record["run_id"],
            "task_id": record["task_id"],
            "cell_seed": 11,
            "status": record["status"],
            "outcome_code": record["outcome_code"],
        },
        "stored_verdict": dict(verdict),
        "replayed_verdict": dict(verdict),
        "worktree": {"commit": mpf.RC3_COMMIT, "dirty": False, "describe": "stage31-rc3"},
        "setup_checks": {"failures": [], "observed": {}},
        "jobs": {"diff_keys": ["demo_frames", "summary_path"]},
        "frames": {"ok": True, "problems": []},
        "frames_capture": {
            "fps": 25,
            "size": list(size),
            "size_reason": None,
            "upscale_to": None,
            "staging": {"verified": True},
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
        *path, last = key.split("__")
        node = doc
        for step in path:
            node = node[step]
        node[last] = value
    return doc


@pytest.mark.parametrize("side", mpf.SIDES)
def test_a_matching_replay_of_each_side_has_no_problems(side):
    record = record_doc()
    assert mpf.check_replay(replay_doc(side, record), side, record, [], wanted_size=SIZE) == []


@pytest.mark.parametrize(
    ("side", "mutate", "fragment"),
    [
        (mpf.LEFT, {"execution_index": 3}, "execution_index"),
        (mpf.RIGHT, {"execution_index": 0}, "execution_index"),
        (mpf.LEFT, {"seed": mpf.RIGHT.job_seed}, "own job seed"),
        (mpf.RIGHT, {"seed": mpf.LEFT.job_seed}, "own job seed"),
        (mpf.LEFT, {"execution_purpose": "replay"}, "purpose"),
        (mpf.LEFT, {"record__run_id": "s31-other"}, "run"),
        (mpf.LEFT, {"record__task_id": "s31-c5"}, "another task"),
        (mpf.LEFT, {"record__cell_seed": 22}, "cell seed"),
        (mpf.LEFT, {"record__status": "failed"}, "record status"),
        (mpf.LEFT, {"record__outcome_code": "X"}, "record outcome_code"),
        (mpf.LEFT, {"exit_code": 3}, "exit_code"),
        (mpf.LEFT, {"match": False}, "match"),
        (mpf.LEFT, {"worktree__commit": "b" * 40}, "worktree"),
        (mpf.LEFT, {"frames__ok": False}, "frames"),
    ],
)
def test_a_replay_that_is_not_this_sides_clean_match_is_refused(side, mutate, fragment):
    record = record_doc()
    problems = mpf.check_replay(
        replay_doc(side, record, **mutate), side, record, [], wanted_size=SIZE
    )
    assert any(fragment in p for p in problems), problems


@pytest.mark.parametrize("name", ["stored_verdict", "replayed_verdict"])
def test_a_verdict_that_differs_from_the_records_is_refused(name):
    record = record_doc()
    left = replay_doc(mpf.LEFT, record)
    left[name]["passed"] = True  # a left side that passed
    assert any(
        ".passed" in p for p in mpf.check_replay(left, mpf.LEFT, record, [], wanted_size=SIZE)
    )
    right = replay_doc(mpf.RIGHT, record)
    right[name]["passed"] = False
    assert any(
        ".passed" in p for p in mpf.check_replay(right, mpf.RIGHT, record, [], wanted_size=SIZE)
    )
    fewer = replay_doc(mpf.LEFT, record)
    fewer[name]["predicates"]["final_pose"] = True
    assert any(
        "predicates differ" in p
        for p in mpf.check_replay(fewer, mpf.LEFT, record, [], wanted_size=SIZE)
    )
    code = replay_doc(mpf.RIGHT, record)
    code[name]["outcome_code"] = "REACHED_GOAL"
    assert any(
        "outcome_code" in p for p in mpf.check_replay(code, mpf.RIGHT, record, [], wanted_size=SIZE)
    )
    error = replay_doc(mpf.LEFT, record)
    error[name]["error_present"] = True
    assert any(
        "error" in p for p in mpf.check_replay(error, mpf.LEFT, record, [], wanted_size=SIZE)
    )


def test_a_small_capture_is_allowed_after_exactly_one_timed_out_earlier_attempt():
    record = record_doc()
    small = replay_doc(
        mpf.LEFT,
        record,
        size=(48, 27),
        frames_capture={
            "fps": 25,
            "size": [48, 27],
            "size_reason": "timed out",
            "upscale_to": [1280, 720],
            "staging": {"verified": True},
        },
    )
    attempt = {
        "frames_capture_size": list(SIZE),
        "playmode_failures": [{"message": "Timeout value of 180000 ms was exceeded."}],
    }
    assert mpf.check_replay(small, mpf.LEFT, record, [attempt], wanted_size=SIZE) == []
    problems = mpf.check_replay(small, mpf.LEFT, record, [], wanted_size=SIZE)
    assert any("exactly one earlier" in p for p in problems)


# --- the recordings ---------------------------------------------------------------------------


def write_recording(directory, side, record, *, size=SIZE, count=COUNT, replay=None, job=None):
    """A recording directory: replay.json, evidence/job.json, ``frames/hazard/`` with the
    ``frames.json`` Unity writes, and the ``frames.sha256`` replay_v3 writes."""
    folder = directory / "frames" / "hazard"
    folder.mkdir(parents=True)
    for n in range(count):
        colour = ((side.index * 70 + n * 5) % 250, 60 + 40 * (side.index == 3), 140)
        Image.new("RGB", size, colour).save(folder / f"frame_{n:06d}.png")
    (folder / "frames.json").write_text(
        json.dumps(
            {
                "capability": 4,
                "episode": "hazard",
                "count": count,
                "fps": 25,
                "width": size[0],
                "height": size[1],
                "first_frame_t_s": 0.04,
            }
        ),
        encoding="utf-8",
    )
    lines = [
        f"{cc.file_sha256(p)}  frames/hazard/{p.name}\n"
        for p in sorted(folder.iterdir())
        if p.name.startswith("frame_") or p.name == "frames.json"
    ]
    (directory / "frames.sha256").write_text("".join(lines), encoding="utf-8")
    (directory / "evidence").mkdir()
    (directory / "evidence" / "job.json").write_text(
        json.dumps(job or {"task_id": "s31-c4", "seed": side.job_seed, "control_scene": None}),
        encoding="utf-8",
    )
    (directory / "replay.json").write_text(
        json.dumps(replay or replay_doc(side, record, size)), encoding="utf-8"
    )
    return directory


def load(tmp_path, side, **kw):
    record = kw.pop("record", None) or record_doc()
    directory = write_recording(tmp_path / f"exec{side.index}", side, record, **kw)
    return mpf.load_recording(side, directory, record, wanted_size=SIZE)


@pytest.mark.parametrize("side", mpf.SIDES)
def test_load_recording_returns_the_verified_hazard_episode(tmp_path, side):
    rec = load(tmp_path, side)
    assert rec.side == side and rec.episode.size == SIZE and len(rec.episode.entries) == COUNT
    assert rec.replay["seed"] == side.job_seed and rec.job["seed"] == side.job_seed


def test_the_episode_length_is_the_recordings_own(tmp_path):
    assert len(load(tmp_path, mpf.LEFT, count=20).episode.entries) == 20


def test_a_changed_or_missing_frame_is_refused(tmp_path):
    record = record_doc()
    directory = write_recording(tmp_path / "a", mpf.LEFT, record)
    Image.new("RGB", SIZE, (1, 2, 3)).save(directory / "frames" / "hazard" / "frame_000003.png")
    with pytest.raises(mpf.RecordingRefused, match="frame_000003.png"):
        mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)
    directory = write_recording(tmp_path / "b", mpf.LEFT, record)
    (directory / "frames" / "hazard" / "frame_000002.png").unlink()
    with pytest.raises(mpf.RecordingRefused, match="do not check out"):
        mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)


def test_a_sha256_list_with_other_files_is_refused(tmp_path):
    record = record_doc()
    directory = write_recording(tmp_path / "a", mpf.LEFT, record)
    with (directory / "frames.sha256").open("a", encoding="utf-8") as handle:
        handle.write(f"{'0' * 64}  frames/control/frame_000000.png\n")
    with pytest.raises(mpf.RecordingRefused, match="other files"):
        mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)


def test_frames_of_another_size_than_the_replay_says_are_refused(tmp_path):
    record = record_doc()
    replay = replay_doc(mpf.LEFT, record, size=(128, 72), frames_capture__size=[128, 72])
    replay["frames_capture"]["size_reason"] = "x"
    replay["frames_capture"]["upscale_to"] = [1280, 720]
    directory = write_recording(tmp_path / "a", mpf.LEFT, record, replay=replay)
    with pytest.raises(mpf.RecordingRefused, match="do not check out|attempt"):
        mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)


def test_a_replay_that_did_not_match_is_refused_before_its_frames_are_read(tmp_path):
    record = record_doc()
    replay = replay_doc(mpf.LEFT, record, match=False, exit_code=3)
    directory = write_recording(tmp_path / "a", mpf.LEFT, record, replay=replay)
    for frame in (directory / "frames" / "hazard").glob("frame_*.png"):
        frame.unlink()
    with pytest.raises(mpf.RecordingRefused, match="match"):
        mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)


def test_a_missing_replay_json_or_a_job_of_another_task_or_with_a_control_is_refused(tmp_path):
    record = record_doc()
    directory = write_recording(tmp_path / "a", mpf.LEFT, record)
    (directory / "replay.json").unlink()
    with pytest.raises(mpf.RecordingRefused, match="cannot read"):
        mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)
    for job in (
        {"task_id": "s31-c5", "seed": mpf.LEFT.job_seed, "control_scene": None},
        {"task_id": "s31-c4", "seed": 1, "control_scene": None},
        {"task_id": "s31-c4", "seed": mpf.LEFT.job_seed, "control_scene": {"x": 1}},
    ):
        directory = write_recording(
            tmp_path / f"j{job['seed']}{job['task_id']}", mpf.LEFT, record, job=job
        )
        with pytest.raises(mpf.RecordingRefused):
            mpf.load_recording(mpf.LEFT, directory, record, wanted_size=SIZE)


def test_the_two_recordings_must_share_the_capture_size(tmp_path):
    left, right = load(tmp_path, mpf.LEFT), load(tmp_path, mpf.RIGHT)
    assert mpf.check_pair([left, right]) == []
    wide = dataclasses.replace(right, episode=dataclasses.replace(right.episode, size=(128, 72)))
    assert any("capture sizes differ" in p for p in mpf.check_pair([left, wide]))
    other = dataclasses.replace(right, job={**right.job, "task_id": "s31-c5"})
    assert any("different tasks" in p for p in mpf.check_pair([left, other]))


# --- R42 cells, the redress (M10) and a cell shared with the montage (R-V55) --------------------

def write_cell(cell_dir, side, record, *, earlier=0, replay=None, size=SIZE, count=COUNT, **launches):
    """``cell_dir``: R42's ``launches.json``, ``earlier`` launches that did not match and the
    accepted launch, a recording as ``write_recording`` writes it (``r42_cells.write_cell``)."""
    return write_r42_cell(cell_dir, lambda d: write_recording(d, side, record, replay=replay, size=size, count=count),
                          earlier=earlier, **launches)  # fmt: skip


def test_a_redressed_replay_is_taken_at_the_apply_records_head_with_its_redress(tmp_path):
    record = record_doc()
    expected = apply_record(tmp_path / "apply-rc3.json")
    replay = replay_doc(mpf.RIGHT, record, **redressed(expected))

    def check(doc, **kw):
        return mpf.check_replay(doc, mpf.RIGHT, record, [], wanted_size=SIZE, **kw)

    assert check(replay, worktree_commit=APPLY_HEAD, redress=expected) == []
    archived = check(replay)  # the archived rc3 expected: another worktree, and a redress
    assert any(p.startswith("worktree") for p in archived) and any("none expected" in p for p in archived)
    other = {**expected, "patches": []}
    assert check(replay, worktree_commit=APPLY_HEAD, redress=other) == ["redress.patches differs from the apply record's"]
    plain = replay_doc(mpf.RIGHT, record, worktree={"commit": APPLY_HEAD, "dirty": False})
    assert check(plain, worktree_commit=APPLY_HEAD, redress=expected) == ["the replay has no redress record, one is expected"]


def test_load_cell_takes_the_accepted_launch_with_the_earlier_ones_as_attempts(tmp_path):
    record = record_doc()
    cell = write_cell(tmp_path / "cell", mpf.LEFT, record, earlier=2)
    rec = mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE)
    assert (rec.directory, rec.cell_dir, rec.launches["accepted_launch"]) == (cell / "launch-3", cell, 3)
    block = mpf.launches_block(rec)
    assert block["same_recording_as"] is None and block["rule"] is None
    assert [row["launch"] for row in block["launches"]] == [1, 2, 3] and block["launch_dir"] == str(cell / "launch-3")
    assert mpf.launches_block(load(tmp_path, mpf.LEFT)) is None  # read without launches


def test_load_cell_refuses_a_cell_that_is_not_an_accepted_r42_recording(tmp_path):
    record = record_doc()
    with pytest.raises(mpf.RecordingRefused, match="no launches.json"):
        mpf.load_cell(mpf.LEFT, tmp_path / "missing", record, wanted_size=SIZE)
    cell = write_cell(tmp_path / "later", mpf.LEFT, record, earlier=1)
    doc = json.loads((cell / "launches.json").read_text())
    doc["launches"][0].update(exit=0, match=True)  # a match before the accepted one
    (cell / "launches.json").write_text(json.dumps(doc))
    with pytest.raises(mpf.RecordingRefused, match="first match"):
        mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE)
    cell = write_cell(tmp_path / "gone", mpf.LEFT, record, earlier=1)
    (cell / "launch-1" / "replay.json").unlink()
    (cell / "launch-1").rmdir()
    with pytest.raises(mpf.RecordingRefused, match="launch directories"):
        mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE)


def test_a_cell_shared_with_the_montage_is_read_through_a_link_and_named_r_v55(tmp_path):
    record = record_doc()
    montage = write_cell(tmp_path / "physics_montage" / "c4", mpf.RIGHT, record)
    link = mpf.recording_dir(tmp_path / "physics_fix", mpf.RIGHT)
    link.parent.mkdir()
    link.symlink_to(Path("..") / "physics_montage" / "c4")
    rec = mpf.load_cell(mpf.RIGHT, link, record, wanted_size=SIZE)
    assert rec.directory == link / "launch-1"
    block = mpf.recording_provenance(rec, record)["launches"]
    assert block["cell_dir"] == str(link) and block["same_recording_as"] == os.path.realpath(montage)
    assert "R-V55" in block["rule"] and block["launches_json"]["sha256"] == cc.file_sha256(montage / "launches.json")


@pytest.mark.parametrize(("earlier", "timeout", "ok"), R25_CASES)
def test_a_small_capture_through_load_cell_needs_exactly_one_earlier_timed_out_launch_r25(tmp_path, earlier, timeout, ok):
    """R25/U6 through the R42 cell: the accepted 960x540 launch (here SMALL_SIZE) is taken after
    exactly one earlier full-size launch whose PlayMode failures are all timeouts, and refused after
    none, two, or one that failed otherwise. The provenance records those grounds."""
    record = record_doc()
    replay = replay_doc(mpf.LEFT, record, size=SMALL_SIZE, **small_capture())
    cell = write_cell(tmp_path / "cell", mpf.LEFT, record, earlier=earlier, replay=replay, size=SMALL_SIZE,
                      earlier_size=SIZE, timeout=timeout)  # fmt: skip
    if ok:
        rec = mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE)
        assert rec.episode.size == SMALL_SIZE and rec.directory == cell / "launch-2"
        prov = mpf.recording_provenance(rec, record)
        assert "R25/U6" in prov["episode"]["size_note"]
        (attempt,) = prov["earlier_attempts"]  # the grounds: launch 1, full size, PlayMode timeouts only
        assert (attempt["launch"], attempt["directory"]) == (1, str(cell / "launch-1"))
        assert attempt["frames_capture_size"] == list(SIZE) and attempt["playmode_timeouts_only"] is True
        assert "Timeout value" in attempt["playmode_failures"][0]["message"]
    else:
        with pytest.raises(mpf.RecordingRefused, match="exactly one earlier"):
            mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE)


def test_a_redressed_cell_needs_the_apply_records_head_and_redress(tmp_path):
    record = record_doc()
    expected = apply_record(tmp_path / "apply-rc3.json")
    cell = write_cell(tmp_path / "cell", mpf.LEFT, record, replay=replay_doc(mpf.LEFT, record, **redressed(expected)))
    rec = mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE, worktree_commit=APPLY_HEAD, redress=expected)
    assert mpf.recording_provenance(rec, record)["redress"] == expected
    with pytest.raises(mpf.RecordingRefused, match="none expected"):
        mpf.load_cell(mpf.LEFT, cell, record, wanted_size=SIZE)


# --- the capability title and the worktree ---------------------------------------------------


def git(path, *args):
    done = subprocess.run(
        ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def fake_worktree(tmp_path, title="Humanoid shelf-to-table placement", tag="stage31-rc3"):
    wt = tmp_path / "rc3"
    (wt / "artifacts" / "stage31-demo-r1").mkdir(parents=True)
    git(wt, "init", "-q", "-b", "main")
    git(wt, "remote", "add", "origin", "git@example.invalid:old/repo.git")
    report = {
        "items": [
            {"capability": 3, "title": "Another"},
            {"capability": 4, "title": title},
        ]
    }
    (wt / mpf.DEMO_REPORT).write_text(json.dumps(report), encoding="utf-8")
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "-m", "rc3")
    commit = git(wt, "rev-parse", "HEAD")
    git(wt, "tag", tag)
    return wt, commit


def test_the_capability_title_is_the_demo_reports(tmp_path):
    wt, _ = fake_worktree(tmp_path)
    title, source = mpf.capability_title(wt)
    assert title == "Humanoid shelf-to-table placement" and source["sha256"]


def test_another_title_or_a_missing_report_is_refused(tmp_path):
    wt, _ = fake_worktree(tmp_path, title="Humanoid shelf placement")
    with pytest.raises(mpf.RecordingRefused, match="title"):
        mpf.capability_title(wt)
    with pytest.raises(mpf.RecordingRefused, match="cannot read"):
        mpf.capability_title(tmp_path / "nowhere")


def test_the_worktree_is_named_with_its_commit_and_tag(tmp_path, monkeypatch):
    wt, commit = fake_worktree(tmp_path)
    monkeypatch.setattr(mpf, "RC3_COMMIT", commit)
    info = mpf.rc3_worktree_info(wt, [])
    assert info["commit"] == commit and info["tag"] == {"name": "stage31-rc3", "peels_to": commit}
    assert info["dirty"] is False and info["repo"] == "git@example.invalid:old/repo.git"


def test_a_worktree_at_another_commit_with_changes_or_without_the_tag_is_refused(
    tmp_path, monkeypatch
):
    wt, commit = fake_worktree(tmp_path)
    with pytest.raises(mpf.RecordingRefused, match="not " + mpf.RC3_COMMIT):
        mpf.rc3_worktree_info(wt, [])
    monkeypatch.setattr(mpf, "RC3_COMMIT", commit)
    (wt / "stray.txt").write_text("x", encoding="utf-8")
    with pytest.raises(mpf.RecordingRefused, match="uncommitted"):
        mpf.rc3_worktree_info(wt, [])
    (wt / "stray.txt").unlink()
    git(wt, "tag", "-d", "stage31-rc3")
    with pytest.raises(mpf.RecordingRefused, match="tag stage31-rc3"):
        mpf.rc3_worktree_info(wt, [])


# --- what is burned on screen -----------------------------------------------------------------


def test_the_card_paragraphs_are_the_approved_draft_word_for_word():
    paragraphs = mpf.card_paragraphs("Humanoid shelf-to-table placement", record_doc())
    assert paragraphs == EXPECTED_CARD_PARAGRAPHS


def test_the_card_numbers_follow_the_record_not_the_code():
    record = record_doc(selection__execution_index=5, capability=7, task_kind="O1", seed=33)
    first, second, third = mpf.card_paragraphs("T", record)
    assert first == "Passed after evolution: Capability 7 - T (c07/O1/33)"
    assert "execution 5 was the first to pass" in second and third.endswith("seed 33.")


def test_the_card_lines_wrap_at_spaces_with_a_blank_line_between_paragraphs():
    lines = mpf.card_lines(EXPECTED_CARD_PARAGRAPHS)
    assert lines.count("") == 2 and all(len(line) < 70 for line in lines)
    parts, current = [], []
    for line in lines:
        if line == "":
            parts.append(" ".join(current))
            current = []
        else:
            current.append(line)
    parts.append(" ".join(current))
    assert parts == EXPECTED_CARD_PARAGRAPHS  # every word, in order


def test_the_captions_are_derived_from_the_records_predicates():
    record = record_doc()
    assert mpf.left_caption(record) == EXPECTED_COLUMNS[0]
    assert mpf.right_caption(record) == EXPECTED_COLUMNS[1]
    record["executions"][0]["verification"]["predicates"]["final_pose"] = True
    assert "final_pose" not in mpf.left_caption(record)[1]  # the record decides, not a list
    record = record_doc()
    record["executions"][3]["verification"]["predicates"]["compile_ok"] = False
    assert mpf.right_caption(record)[0].startswith("verify_v3: failed")


def test_the_plan_lists_every_burned_line_in_order():
    text = mpf.plan_text("Humanoid shelf-to-table placement", record_doc())
    assert text["labels"] == EXPECTED_LABELS and text["footer"] == EXPECTED_FOOTER
    assert text["columns"] == EXPECTED_COLUMNS
    assert text["burned_lines"] == [
        *EXPECTED_CARD_PARAGRAPHS,
        *EXPECTED_LABELS,
        *EXPECTED_COLUMNS[0],
        *EXPECTED_COLUMNS[1],
        EXPECTED_FOOTER,
    ]


def test_the_card_lasts_the_longer_of_four_seconds_and_characters_over_twenty_u16():
    text = mpf.plan_text("Humanoid shelf-to-table placement", record_doc())
    joined = "\n".join(EXPECTED_CARD_PARAGRAPHS)
    assert text["card_seconds"] == len(joined) / 20 and len(joined) / 20 > 4
    assert text["card_frames"] == cc.verbatim_card_frames(joined)


def test_the_real_captions_fit_under_the_tiles(video_root):
    png = cc.render_columns_caption(
        EXPECTED_COLUMNS, video_root / "c.png", footer=EXPECTED_FOOTER, px=mpf.CAPTION_PX
    )  # raises when the text does not fit
    with Image.open(png) as image:
        alpha = image.getchannel("A")
        assert alpha.crop((0, 0, 1280, 540)).getbbox() is None  # never over the pictures
        assert alpha.crop((0, 670, 1280, 720)).getbbox()  # the footer
    # at the default size the same text would reach up over the tiles: that is why the size is set
    big = cc.render_columns_caption(
        EXPECTED_COLUMNS, video_root / "big.png", footer=EXPECTED_FOOTER
    )
    with Image.open(big) as image:
        assert image.getchannel("A").crop((0, 0, 1280, 540)).getbbox() is not None


# --- a real build, from tiny recordings ----------------------------------------------------------


def build(base, *, right_count=COUNT, out_name="clips", threads=2):
    from video import preflight

    video_root = base / "video"
    video_root.mkdir(exist_ok=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(preflight, "VIDEO_ROOT", str(video_root))
        record = record_doc()
        recs = []
        for side, count in zip(mpf.SIDES, (COUNT, right_count), strict=True):
            directory = video_root / "raw" / "physics_fix" / f"exec{side.index}"
            if not directory.exists():
                write_recording(directory, side, record, count=count)
            recs.append(mpf.load_recording(side, directory, record, wanted_size=SIZE))
        wt, commit = fake_worktree(base / f"wt-{out_name}")
        patch.setattr(mpf, "RC3_COMMIT", commit)
        info = mpf.rc3_worktree_info(wt, recs)
        title, source = mpf.capability_title(wt)
        clone = base / "clone"
        if not clone.exists():
            clone.mkdir()
            git(clone, "init", "-q", "-b", "main")
            git(clone, "remote", "add", "origin", "git@example.invalid:new/repo.git")
            (clone / "f").write_text("x", encoding="utf-8")
            git(clone, "add", "-A")
            git(clone, "commit", "-q", "-m", "c")
        out_root = video_root / out_name
        result = mpf.render(
            recs,
            record,
            {"ref": "origin/main", "commit": "c" * 40, "path": mpf.RECORD_PATH, "sha256": "d" * 64},
            title,
            source,
            worktree_info=info,
            out_root=out_root,
            threads=threads,
            tool=cc.tool_info(
                clone, ["python", "-m", "video.make_physics_fix"], "video/make_physics_fix.py"
            ),
            manifest_entry=mpf.manifest_entry(mpf.DEFAULT_MANIFEST),
        )
    return {"result": result, "document": result["document"], "video_root": video_root}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build(tmp_path_factory.mktemp("physics-fix"))


def card_frames():
    return cc.verbatim_card_frames("\n".join(EXPECTED_CARD_PARAGRAPHS))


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


def test_the_clip_is_the_card_then_the_whole_episode_side_by_side(built):
    document = built["document"]
    assert document["output"]["frames"] == card_frames() + COUNT
    assert document["output"]["size"] == [1280, 720] and document["output"]["fps"] == 25
    assert document["output"]["contract"] == cc.CONTRACT_TEXT
    assert document["output"]["streams"] == ["Video"]
    assert document["clip_frames"] == {
        "card_start": 0,
        "episode_start": card_frames(),
        "episode_frames": COUNT,
    }
    assert [s["part"] for s in document["segments"]] == [
        "opening card",
        "execution 0 and execution 3 side by side",
    ]


def test_the_card_shows_the_approved_text(built, decode_frame):
    video_root = built["video_root"]
    from video import preflight

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(preflight, "VIDEO_ROOT", str(video_root))
        frame = decode_frame(built["result"]["clip"], 10)
        reference = overlay.render_text_png(
            mpf.card_lines(EXPECTED_CARD_PARAGRAPHS),
            (1280, 720),
            video_root / "expected-card.png",
            px=compose.CARD_PX,
            background=overlay.CARD_BACKGROUND,
        )
        changed = overlay.render_text_png(
            mpf.card_lines([p.replace("failed", "passed") for p in EXPECTED_CARD_PARAGRAPHS]),
            (1280, 720),
            video_root / "changed-card.png",
            px=compose.CARD_PX,
            background=overlay.CARD_BACKGROUND,
        )
    with Image.open(reference) as image:
        assert differing(frame, image, (0, 0, 1280, 720)) < 150
    with Image.open(changed) as image:
        assert differing(frame, image, (0, 0, 1280, 720)) > 150


def test_the_episode_has_both_labels_the_two_captions_and_the_footer(built, decode_frame):
    video_root = built["video_root"]
    from video import preflight

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(preflight, "VIDEO_ROOT", str(video_root))
        frame = decode_frame(built["result"]["clip"], card_frames() + 5)
        canvas = black_canvas()
        for i, label in enumerate(EXPECTED_LABELS):
            strip = overlay.render_text_png(
                [label],
                (compose.TILE_WIDTH, compose.LABEL_HEIGHT),
                video_root / f"label{i}.png",
                px=compose.LABEL_PX,
            )
            with Image.open(strip) as image:
                canvas.alpha_composite(
                    image.convert("RGBA"),
                    (i * compose.TILE_WIDTH, compose.TILE_TOP - compose.LABEL_HEIGHT),
                )
        caption = cc.render_columns_caption(
            EXPECTED_COLUMNS,
            video_root / "expected-caption.png",
            footer=EXPECTED_FOOTER,
            px=mpf.CAPTION_PX,
        )
        wrong = cc.render_columns_caption(
            [EXPECTED_COLUMNS[0], ["verify_v3: failed | outcome_code: PLACED"]],
            video_root / "wrong-caption.png",
            footer=EXPECTED_FOOTER,
            px=mpf.CAPTION_PX,
        )
    assert differing(frame, canvas, (0, 120, 1280, 180)) < 25  # the labels above the tiles
    with Image.open(caption) as image:
        below = frame.convert("RGBA").crop((0, 540, 1280, 720))
        expected = Image.new("RGBA", (1280, 720), (0, 0, 0, 255))
        expected.alpha_composite(image.convert("RGBA"))
        assert differing(below, expected.crop((0, 540, 1280, 720)), (0, 0, 1280, 180)) < 150
    with Image.open(wrong) as image:
        expected = Image.new("RGBA", (1280, 720), (0, 0, 0, 255))
        expected.alpha_composite(image.convert("RGBA"))
        assert differing(below, expected.crop((0, 540, 1280, 720)), (0, 0, 1280, 180)) > 150


def test_the_left_tile_is_execution_0_and_the_right_tile_execution_3(built, decode_frame):
    frame = decode_frame(built["result"]["clip"], card_frames() + 3)
    left, right = frame.getpixel((300, 360)), frame.getpixel((940, 360))
    # execution 0's frames are redder (colour r = 15 at frame 3); execution 3's are greener
    assert left[1] < right[1] - 20


def test_the_provenance_records_decision_u20_and_lists_every_burned_line(built):
    document = built["document"]
    assert document["decision"]["id"] == "U20" and "approval" not in document
    text = document["on_screen_text"]
    assert text["burned_lines"] == [
        *EXPECTED_CARD_PARAGRAPHS,
        *EXPECTED_LABELS,
        *EXPECTED_COLUMNS[0],
        *EXPECTED_COLUMNS[1],
        EXPECTED_FOOTER,
    ]
    assert text["card_frames"] == card_frames() and text["footer"] == EXPECTED_FOOTER
    assert document["clip_id"] == "physics_fix" and document["tier"] == 2
    assert document["rq"] == "RQ2" and document["window_rule"]["window"] is None


def test_the_provenance_names_the_record_the_worktree_and_both_recordings(built):
    sources = built["document"]["sources"]
    record = sources["record"]
    assert record["run_id"] == mpf.RUN_ID and record["selection"]["execution_index"] == 3
    assert record["executions_failed_before_the_selected"]["0"] == list(mpf.LEFT_FAILED_PREDICATES)
    assert set(record["executions_failed_before_the_selected"]) == {"0", "1", "2"}
    assert sources["rc3_worktree"]["tag"]["name"] == "stage31-rc3"
    assert sources["capability_title"]["title"] == "Humanoid shelf-to-table placement"
    left, right = (sources["recordings"][s.label] for s in mpf.SIDES)
    assert (left["execution_index"], left["job_seed"]) == (0, mpf.LEFT.job_seed)
    assert (right["execution_index"], right["job_seed"]) == (3, mpf.RIGHT.job_seed)
    assert left["candidate_id"] == mpf.LEFT.candidate_id
    assert left["stored_verdict"]["derived"] == "failed"
    assert left["stored_verdict"]["false_predicates"] == list(mpf.LEFT_FAILED_PREDICATES)
    assert right["stored_verdict"]["derived"] == "passed"
    assert right["stored_verdict"]["outcome_code"] == "PLACED"
    for side in (left, right):
        assert side["verdict_comparison"]["match"] is True
        assert side["verdict_comparison"]["exit_code"] == 0
        assert side["episode"]["count"] == COUNT and side["earlier_attempts"] == []
        assert side["episode"]["first_frame_shown_as"] == 1  # V11d: the whole episode from frame 0
        assert "not rendered" in side["episode"]["first_frame_reason"]
        assert (
            "no scaling" in side["episode"]["size_note"] or "scaled" in side["episode"]["size_note"]
        )
    assert "own job seed" in sources["same_seed_note"]


def test_stills_a_contact_sheet_and_the_provenance_are_written_below_the_out_root(built):
    out_root = built["video_root"] / "clips"
    assert (out_root / "physics_fix.mp4").is_file() and (out_root / "physics_fix.json").is_file()
    assert (out_root / "physics_fix" / "contact-sheet.png").is_file()
    assert (out_root / "physics_fix" / "work" / "caption.png").is_file()
    stills = built["document"]["output"]["stills"]
    assert len(stills) >= 4 and all(Path(p).is_file() for p in stills)
    assert json.loads((out_root / "physics_fix.json").read_text(encoding="utf-8"))["decision"]


def test_the_same_inputs_render_the_same_file(built, tmp_path_factory):
    again = build(built["video_root"].parent, out_name="clips-again")
    assert again["document"]["output"]["sha256"] == built["document"]["output"]["sha256"], (
        "a second render of the same recordings differs"
    )


def test_episodes_of_different_length_hold_the_shorter_ones_last_frame(tmp_path):
    built_short = build(tmp_path, right_count=20)
    document = built_short["document"]
    assert document["output"]["frames"] == card_frames() + COUNT
    segment = document["segments"][1]
    assert "shorter side holds its last frame" in segment["length_ruling"]
    assert segment["right_clip"]["frames"] == 20 and segment["left_clip"]["frames"] == COUNT
    assert document["window_rule"]["frames_per_episode"] == [COUNT, 20]


# --- command line -----------------------------------------------------------------------------


def run_main(clone, root, worktree, *args):
    return mpf.main(
        [
            "--raw-root",
            str(root / "raw" / "physics_fix"),
            "--worktree",
            str(worktree),
            "--record-ref",
            "HEAD",
            *args,
        ],
        root=clone,
    )


def cli_cells(root, *, replay=None):
    """Both sides' R42 cells below ``root/raw/physics_fix`` (``replay(side)``: their replay.json)."""
    for side in mpf.SIDES:
        write_cell(
            mpf.recording_dir(root / "raw" / "physics_fix", side),
            side,
            record_doc(),
            earlier=1 if side is mpf.LEFT else 0,
            replay=None if replay is None else replay(side),
        )


@pytest.fixture
def cli_world(tmp_path, video_root, monkeypatch):
    clone = tmp_path / "clone"
    clone.mkdir()
    git(clone, "init", "-q", "-b", "main")
    git(clone, "remote", "add", "origin", "git@example.invalid:new/repo.git")
    path = clone / mpf.RECORD_PATH
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(record_doc()), encoding="utf-8")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "records")
    wt, commit = fake_worktree(tmp_path)
    monkeypatch.setattr(mpf, "RC3_COMMIT", commit)
    monkeypatch.setattr(cc, "CAPTURE_SIZE", SIZE)  # tiny recordings
    return {"clone": clone, "worktree": wt, "root": video_root}


@pytest.fixture
def cli_cells_world(cli_world):
    cli_cells(cli_world["root"])
    return cli_world


def test_plan_only_checks_everything_prints_the_burned_lines_and_writes_nothing(cli_cells_world, capsys):
    cli_world = cli_cells_world
    root = cli_world["root"]
    before = sorted(root.rglob("*"))
    assert run_main(cli_world["clone"], root, cli_world["worktree"], "--plan-only") == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["burned_lines"][:3] == EXPECTED_CARD_PARAGRAPHS
    assert printed["burned_lines"][-1] == EXPECTED_FOOTER
    assert printed["episode_frames"] == [COUNT, COUNT]
    assert sorted(root.rglob("*")) == before  # nothing written


def test_plan_only_takes_recordings_made_with_the_apply_record_m10(cli_world, capsys):
    root = cli_world["root"]
    path = root / "raw" / "redress" / "v1" / "apply-rc3.json"
    expected = apply_record(path)
    cli_cells(root, replay=lambda side: replay_doc(side, record_doc(), **redressed(expected)))
    args = ("--redress-record", str(path), "--plan-only")
    assert run_main(cli_world["clone"], root, cli_world["worktree"], *args) == 0
    assert json.loads(capsys.readouterr().out)["episode_frames"] == [COUNT, COUNT]
    with pytest.raises(mpf.RecordingRefused, match="none expected"):  # the archived rc3 expected
        run_main(cli_world["clone"], root, cli_world["worktree"], "--plan-only")
    apply_record(path, target="site")
    with pytest.raises(mpf.RecordingRefused, match="'site', not rc3"):
        run_main(cli_world["clone"], root, cli_world["worktree"], *args)
    for field, bad in (("manifest", "x"), ("patches", ["x"])):  # V12b-2 N1: a refusal, not a traceback
        doc = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**doc, "target": "rc3", field: bad}), encoding="utf-8")
        with pytest.raises(mpf.RecordingRefused, match="malformed apply record"):
            run_main(cli_world["clone"], root, cli_world["worktree"], *args)


def test_a_record_that_is_not_the_cell_stops_the_whole_run(cli_cells_world):
    cli_world = cli_cells_world
    path = cli_world["clone"] / mpf.RECORD_PATH
    path.write_text(json.dumps(record_doc(selection__execution_index=2)), encoding="utf-8")
    git(cli_world["clone"], "commit", "-q", "-am", "other selection")
    with pytest.raises(mpf.RecordingRefused, match="selected execution"):
        run_main(cli_world["clone"], cli_world["root"], cli_world["worktree"], "--plan-only")


def test_a_recording_that_does_not_check_out_stops_the_whole_run(cli_cells_world):
    cli_world = cli_cells_world
    root = cli_world["root"]
    frame = root / "raw" / "physics_fix" / f"c4-{mpf.RUN_ID}-exec3" / "launch-1" / "frames" / "hazard"
    (frame / "frame_000001.png").unlink()
    with pytest.raises(mpf.RecordingRefused, match="execution 3"):
        run_main(cli_world["clone"], root, cli_world["worktree"], "--plan-only")


def test_the_contact_sheet_frames_start_at_frame_one_and_end_with_the_last():
    assert mpf.grid_frames(750) == [1, 151, 300, 450, 599, 749]  # never the dark warm-up frame 0
    assert mpf.grid_frames(30) == [1, 7, 12, 18, 23, 29]


# --- the burn guard (U20, V8b): only the approved text reaches the screen ------------------------


def test_the_approved_constant_is_the_u20_text():
    assert list(mpf.APPROVED_LINES) == [
        *EXPECTED_CARD_PARAGRAPHS,
        *EXPECTED_LABELS,
        *EXPECTED_COLUMNS[0],
        *EXPECTED_COLUMNS[1],
        EXPECTED_FOOTER,
    ]


def test_plan_text_refuses_a_changed_template(monkeypatch):
    monkeypatch.setattr(mpf, "SOURCE_LINE", "source: Stage 3.1 formal run (c04/C/11), replayed")
    with pytest.raises(cc.UnapprovedText, match="U20"):
        mpf.plan_text("Humanoid shelf-to-table placement", record_doc())


def test_plan_text_refuses_text_composed_from_another_record():
    record = record_doc()
    record["executions"][0]["verification"]["predicates"]["final_pose"] = True
    with pytest.raises(cc.UnapprovedText, match="line 6"):
        mpf.plan_text("Humanoid shelf-to-table placement", record)
    with pytest.raises(cc.UnapprovedText):
        mpf.plan_text("Humanoid shelf to table placement", record_doc())
