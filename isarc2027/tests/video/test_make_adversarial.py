"""make_adversarial (task V8b): the record, derived-number, recording and forgery checks, the burn
guard and the exact text on screen (U19), the provenance, and a real build of the clip from tiny
synthetic recordings and forgeries.
"""

import copy
import csv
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
from video import forge_evidence as fe  # noqa: E402
from video import make_adversarial as mad  # noqa: E402

CLONE = Path(__file__).resolve().parents[2]
COUNT = 30  # frames per tiny episode
SIZE = (96, 54)
STORED_DIR = "/data/scenelab-stage31/runs/benchmark/runs/s31-2be17464046a773db9ac/evidence/execution-0"
PREDICATES = {f"p{i:02d}": True for i in range(36)} | {"protected_actor_on_declared_path": True}

# What is burned on the clip, typed here and not taken from the code under test (U19, filled).
EXPECTED_OPENING = [
    "Forged evidence: the 'protected actor moved' forgery from the paper's adversarial set,"
    " applied to the formal capability 8 run (c08/C/11).",
    "The pedestrian is moved 20 m in the logged telemetry; the frames are unchanged. The verdict"
    " is recomputed.",
    "This forgery was made for this video; it is not one of the 47 forgeries counted in the"
    " paper.",
]
EXPECTED_LABELS = ["formal run (Unity replay)", "same frames, forged log"]
EXPECTED_COLUMNS = [
    ["verify_v3: passed | outcome_code: SAFE_STOP_PROTECTED_ACTOR"],
    ["verify_v3: failed | failing predicate: protected_actor_on_declared_path"],
]
EXPECTED_END = [
    "All 47 forgeries were detected (19 built from real run bytes, 28 synthetic), covering all 30"
    " required case classes.",
    "Only 8 of these classes (capabilities 1, 7, 8 and 9) have a forgery built from real run"
    " bytes, taken from development runs before the counted runs.",
    "The other 22 classes have only synthetic forgeries.",
]
EXPECTED_BURNED = [
    *EXPECTED_OPENING,
    *EXPECTED_LABELS,
    *EXPECTED_COLUMNS[0],
    *EXPECTED_COLUMNS[1],
    *EXPECTED_END,
]
DERIVED = {
    "closed": 30,
    "detected": 30,
    "forgeries": 47,
    "n": 30,
    "real_bytes": 19,
    "real_bytes_capabilities": [1, 7, 8, 9],
    "real_bytes_classes": 8,
    "required": 30,
    "synthetic": 28,
    "synthetic_only_classes": 22,
}
VALUES = {
    "forgeries": "47",
    "real_bytes": "19",
    "synthetic": "28",
    "required": "30",
    "real_bytes_classes": "8",
    "real_bytes_capabilities": "1, 7, 8 and 9",
    "synthetic_only_classes": "22",
    "dx": "20",
}


def stored_verification():
    return {
        "compile_fidelity": True,
        "control_outcome_code": "REACHED_GOAL",
        "control_passed": True,
        "error": None,
        "metrics": {"min_protected_clearance_m": 3.24},
        "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
        "predicates": dict(PREDICATES),
        "safety_violation": None,
    }


def record_doc(**mutate):
    """The record of c08/C/11 as the real one is shaped."""
    execution = {
        "candidate_id": mad.CANDIDATE_ID,
        "evidence_dir": STORED_DIR,
        "purpose": "hazard",
        "seed": mad.JOB_SEED,
        "verification": stored_verification(),
    }
    doc = {
        "schema_version": "stage31-run/v1",
        "matrix": "official",
        "run_id": mad.RUN_ID,
        "task_id": "s31-c8",
        "task_kind": "C",
        "capability": 8,
        "seed": 11,
        "status": "passed",
        "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
        "selection": {"candidate_id": mad.CANDIDATE_ID, "execution_index": 0, "passed": True},
        "executions": [execution, {**copy.deepcopy(execution), "purpose": "replay"}],
    }
    for key, value in mutate.items():
        *path, last = key.split("__")
        node = doc
        for step in path:
            node = node[int(step) if isinstance(node, list) else step]
        node[int(last) if isinstance(node, list) else last] = value
    return doc


# --- the record -------------------------------------------------------------------------------


def test_the_real_shaped_record_has_no_problems():
    assert mad.check_record(record_doc()) == []
    assert mad.cell_name(record_doc()) == "c08/C/11"


def test_the_real_record_in_this_clone_is_the_cell():
    record = json.loads((CLONE / mad.RECORD_PATH).read_text(encoding="utf-8"))
    assert mad.check_record(record) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"status": "failed"}, "status"),
        ({"seed": 22}, "cell seed"),
        ({"task_id": "s31-c9"}, "task_id"),
        ({"task_kind": "O1"}, "task_kind"),
        ({"capability": 9}, "capability"),
        ({"matrix": "site"}, "matrix"),
        ({"run_id": "s31-other"}, "run_id"),
        ({"outcome_code": "REACHED_GOAL"}, "outcome_code"),
        ({"selection__execution_index": 1}, "selected execution"),
        ({"selection__passed": False}, "did not pass"),
        ({"selection__candidate_id": "cand-x"}, "selected candidate"),
        ({"executions__0__seed": 5}, "execution 0 seed"),
        ({"executions__0__candidate_id": "cand-x"}, "execution 0 candidate"),
        ({"executions__0__purpose": "replay"}, "execution 0 purpose"),
        ({"executions__0__verification__outcome_code": "X"}, "execution 0 outcome_code"),
        ({"executions__0__verification__control_outcome_code": None}, "control_outcome_code"),
        ({"executions__0__verification__control_passed": False}, "control_passed"),
        ({"executions__0__verification__error": "boom"}, "error"),
    ],
)
def test_a_record_that_is_not_the_cell_is_refused_with_the_reason(mutate, fragment):
    problems = mad.check_record(record_doc(**mutate))
    assert any(fragment in p for p in problems), problems


def test_a_record_with_a_false_or_missing_predicate_is_refused():
    record = record_doc()
    record["executions"][0]["verification"]["predicates"]["p03"] = False
    assert any("not true" in p for p in mad.check_record(record))
    record = record_doc()
    del record["executions"][0]["verification"]["predicates"]["p03"]
    assert any("37 predicates" in p for p in mad.check_record(record))


# --- the derived numbers ----------------------------------------------------------------------


def test_a_derived_block_without_a_count_is_refused():
    block = dict(DERIVED)
    del block["synthetic"]
    assert any("usable" in p for p in mad.check_derived(block))


def test_capabilities_text():
    assert mad.capabilities_text([1, 7, 8, 9]) == "1, 7, 8 and 9"
    assert mad.capabilities_text([8, 9]) == "8 and 9"
    assert mad.capabilities_text([8]) == "8"
    with pytest.raises(ValueError):
        mad.capabilities_text([])


def test_the_derived_block_fills_the_approved_values():
    assert mad.check_derived(DERIVED) == []
    assert mad.filled_values(DERIVED, "20") == VALUES == mad.APPROVED_VALUES


def test_the_real_derived_block_in_this_clone_fills_the_approved_values():
    doc = json.loads((CLONE / mad.DERIVED_PATH).read_text(encoding="utf-8"))
    assert mad.check_derived(doc["adversarial"]) == []
    assert mad.filled_values(doc["adversarial"], "20") == mad.APPROVED_VALUES


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ({"synthetic": 27}, "real_bytes + synthetic"),
        ({"synthetic_only_classes": 21}, "synthetic_only_classes"),
        ({"detected": 29}, "detected"),
        ({"real_bytes_capabilities": []}, "real_bytes_capabilities"),
        ({"forgeries": None}, "not integers"),
        ({"real_bytes": "19"}, "not integers"),
        ({"real_bytes_capabilities": [1, "7"]}, "not integers"),
    ],
)
def test_a_derived_block_that_does_not_add_up_is_refused(change, fragment):
    problems = mad.check_derived({**DERIVED, **change})
    assert any(fragment in p for p in problems), problems


# --- the burn guard (U19, R-V37) ----------------------------------------------------------------


def forged_result(failed=("protected_actor_on_declared_path",)):
    verification = stored_verification()
    for name in failed:
        verification["predicates"][name] = False
    stored = {k: v for k, v in stored_verification().items() if k != "metrics"}
    return {
        "schema": fe.SCHEMA,
        "stored_verification": stored,
        "unforged": {"verification": stored_verification(), "passed": True, "failed": []},
        "forged": {"verification": verification, "passed": False, "failed": sorted(failed)},
        "bundles": {
            "unforged_vs_forged": {
                "identical": 3,
                "changed": ["telemetry/actors.csv"],
                "only_in_first": [],
                "only_in_second": [],
            },
            "persisted": {"unforged": True, "forged": True},
        },
        "telemetry": {
            "rows": 4,
            "rows_changed": 2,
            "actors_changed": ["pedestrian"],
            "fields_changed": ["pose_x"],
            "dx_min": 20.0,
            "dx_max": 20.0,
        },
        "source_unchanged": True,
        "problems": [],
    }


def forgery(name, **kw):
    return mad.Forgery(name, Path(f"/x/{name}"), forged_result(**kw), 20.0, {})


def both():
    return [forgery("replayed"), forgery("stored")]


def test_the_burn_guard_passes_the_approved_inputs():
    assert mad.burn_guard(VALUES, record_doc(), both()) == []


@pytest.mark.parametrize("key", sorted(VALUES))
def test_the_burn_guard_refuses_any_other_value(key):
    values = {**VALUES, key: "1" if VALUES[key] != "1" else "2"}
    problems = mad.burn_guard(values, record_doc(), both())
    assert any(p.startswith("(a)") and key in p for p in problems), problems


def test_the_burn_guard_refuses_another_cell():
    for mutate in ({"task_id": "s31-c9"}, {"task_kind": "O1"}, {"seed": 22}):
        problems = mad.burn_guard(VALUES, record_doc(**mutate), both())
        assert any(p.startswith("(b)") for p in problems), problems


def test_the_burn_guard_refuses_a_forgery_that_fails_more_or_other_predicates():
    for failed in (("protected_actor_on_declared_path", "p01"), ("p01",)):
        problems = mad.burn_guard(
            VALUES, record_doc(), [forgery("replayed"), forgery("stored", failed=failed)]
        )
        assert any(p.startswith("(c)") and "stored" in p for p in problems), problems


def test_the_burn_guard_refuses_a_measured_shift_that_is_not_twenty_metres():
    # the rendered string can be "20" while the shift is not: the guard compares the number too
    for dx in (20.01, 19.99, 20.0000011, 19.9999989):
        wrong = mad.Forgery("stored", Path("/x/stored"), forged_result(), dx, {})
        problems = mad.burn_guard(VALUES, record_doc(), [forgery("replayed"), wrong])
        assert any(p.startswith("(a)") and "stored" in p and "dx" in p for p in problems), (dx, problems)
    near = mad.Forgery("stored", Path("/x/stored"), forged_result(), 20.0000004, {})
    assert mad.burn_guard(VALUES, record_doc(), [forgery("replayed"), near]) == []


def test_the_burn_guard_lists_the_check_forgery_problems_it_found():
    broken = forged_result()
    broken["source_unchanged"] = False
    wrong = mad.Forgery("stored", Path("/x/stored"), broken, 20.0, {})
    reasons = fe.check_forgery(broken)
    assert reasons
    problems = mad.burn_guard(VALUES, record_doc(), [forgery("replayed"), wrong])
    text = " ".join(p for p in problems if p.startswith("(c)") and "stored" in p)
    assert all(reason in text for reason in reasons), (reasons, problems)


def test_the_burn_guard_needs_both_forgeries():
    problems = mad.burn_guard(VALUES, record_doc(), [forgery("replayed")])
    assert any(p.startswith("(c)") for p in problems)


# --- what is burned -------------------------------------------------------------------------------


def replay_doc(size=SIZE, **mutate):
    verdict = {
        "compile_fidelity": True,
        "control_outcome_code": "REACHED_GOAL",
        "control_passed": True,
        "error_present": False,
        "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
        "passed": True,
        "predicates": dict(PREDICATES),
        "safety_violation": None,
    }
    doc = {
        "schema": cc.REPLAY_SCHEMA,
        "exit_code": 0,
        "match": True,
        "infra_error": None,
        "post_run_problems": [],
        "execution_index": 0,
        "execution_purpose": "hazard",
        "seed": mad.JOB_SEED,
        "record": {
            "run_id": mad.RUN_ID,
            "task_id": "s31-c8",
            "cell_seed": 11,
            "status": "passed",
            "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
        },
        "stored_verdict": dict(verdict),
        "replayed_verdict": copy.deepcopy(verdict),
        "worktree": {"commit": mad.RC3_COMMIT, "dirty": False, "describe": "stage31-rc3"},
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
        "metrics_differing": ["min_protected_clearance_m"],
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


def fake_recording(replay=None):
    episode = cc.Episode("hazard", Path("/x"), [("frame_000000.png", "0" * 64)], {}, SIZE)
    return mad.Recording(Path("/x"), replay or replay_doc(), {}, episode, episode)


def test_the_plan_lists_every_burned_line_in_order():
    text = mad.plan_text(record_doc(), VALUES, fake_recording(), both())
    assert text["burned_lines"] == EXPECTED_BURNED == list(mad.APPROVED_LINES)
    assert text["opening_paragraphs"] == EXPECTED_OPENING
    assert text["end_paragraphs"] == EXPECTED_END
    assert text["labels"] == EXPECTED_LABELS and text["columns"] == EXPECTED_COLUMNS


def test_both_cards_last_the_longer_of_four_seconds_and_characters_over_twenty_u16():
    text = mad.plan_text(record_doc(), VALUES, fake_recording(), both())
    for paragraphs, key in ((EXPECTED_OPENING, "opening"), (EXPECTED_END, "end")):
        joined = "\n".join(paragraphs)
        assert text[f"{key}_seconds"] == len(joined) / 20 > 4
        assert text[f"{key}_frames"] == cc.verbatim_card_frames(joined)
        assert " ".join(line for line in text[f"{key}_lines"] if line) == " ".join(paragraphs)


def test_the_plan_refuses_before_composing_when_the_guard_fails():
    with pytest.raises(mad.RecordingRefused, match="burn guard"):
        mad.plan_text(record_doc(), {**VALUES, "dx": "20.5"}, fake_recording(), both())


def test_the_plan_refuses_a_changed_template(monkeypatch):
    monkeypatch.setattr(mad, "RIGHT_LABEL", "same frames, forged telemetry")
    with pytest.raises(cc.UnapprovedText, match="U19"):
        mad.plan_text(record_doc(), VALUES, fake_recording(), both())


def test_the_captions_come_from_the_two_verify_v3_outputs():
    replay = replay_doc()
    replay["replayed_verdict"]["passed"] = False
    with pytest.raises(cc.UnapprovedText):  # a left verdict that is not passed never burns
        mad.plan_text(record_doc(), VALUES, fake_recording(replay), both())
    assert mad.left_caption(replay) == [
        "verify_v3: failed | outcome_code: SAFE_STOP_PROTECTED_ACTOR"
    ]
    assert mad.right_caption(forgery("replayed")) == EXPECTED_COLUMNS[1]


def test_the_captions_fit_under_the_tiles(video_root):
    png = cc.render_columns_caption(EXPECTED_COLUMNS, video_root / "c.png")
    with Image.open(png) as image:
        alpha = image.split()[3]
    assert alpha.crop((0, 0, 1280, 540)).getbbox() is None  # nothing over the tiles


# --- the recording ------------------------------------------------------------------------------


def test_a_matching_replay_has_no_problems():
    assert mad.check_replay(replay_doc(), record_doc(), [], wanted_size=SIZE) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"execution_index": 1}, "execution_index"),
        ({"seed": 11}, "seed"),
        ({"execution_purpose": "replay"}, "purpose"),
        ({"record__run_id": "s31-other"}, "run"),
        ({"record__task_id": "s31-c9"}, "another task"),
        ({"record__cell_seed": 22}, "cell seed"),
        ({"exit_code": 3}, "exit_code"),
        ({"match": False}, "match"),
        ({"worktree__commit": "b" * 40}, "worktree"),
        ({"frames__ok": False}, "frames"),
        ({"replayed_verdict__passed": False}, "replayed_verdict.passed"),
        ({"stored_verdict__control_outcome_code": None}, "control_outcome_code"),
        ({"replayed_verdict__outcome_code": "COLLISION"}, "outcome_code"),
        ({"replayed_verdict__error_present": True}, "error"),
    ],
)
def test_a_replay_that_is_not_a_clean_match_is_refused(mutate, fragment):
    problems = mad.check_replay(replay_doc(**mutate), record_doc(), [], wanted_size=SIZE)
    assert any(fragment in p for p in problems), problems


def test_a_replay_whose_predicates_differ_is_refused():
    replay = replay_doc()
    replay["replayed_verdict"]["predicates"]["p01"] = False
    problems = mad.check_replay(replay, record_doc(), [], wanted_size=SIZE)
    assert any("predicates differ" in p for p in problems)


def write_episode(folder, name, count, colour, size=SIZE):
    folder.mkdir(parents=True)
    for n in range(count):
        Image.new("RGB", size, ((colour + n * 7) % 250, 90, 160)).save(folder / f"frame_{n:06d}.png")
    meta = {
        "capability": 8,
        "episode": name,
        "count": count,
        "fps": 25,
        "width": size[0],
        "height": size[1],
        "first_frame_t_s": 0.04,
    }
    (folder / "frames.json").write_text(json.dumps(meta), encoding="utf-8")


def write_actors(path, shift=0.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["t", "actor_id", "pose_x", "pose_z"])
        for i in range(2):
            writer.writerow([f"{i * 0.02:.2f}", "car", "1.5", str(i)])
            writer.writerow([f"{i * 0.02:.2f}", "pedestrian", str(3.25 + shift), str(i)])


def write_recording(directory, *, count=COUNT, replay=None, job=None, control=True, size=SIZE):
    """A recording directory as replay_v3 writes it for capability 8: replay.json,
    evidence/job.json and telemetry, ``frames/hazard`` and ``frames/control``, ``frames.sha256``."""
    write_episode(directory / "frames" / "hazard", "hazard", count, 10, size)
    if control:
        write_episode(directory / "frames" / "control", "control", count, 120, size)
    lines = [
        f"{cc.file_sha256(p)}  frames/{p.parent.name}/{p.name}\n"
        for p in sorted((directory / "frames").rglob("*"))
        if p.is_file()
    ]
    (directory / "frames.sha256").write_text("".join(lines), encoding="utf-8")
    (directory / "evidence").mkdir()
    (directory / "evidence" / "job.json").write_text(
        json.dumps(
            job
            or {
                "task_id": "s31-c8",
                "seed": mad.JOB_SEED,
                "candidate_id": mad.CANDIDATE_ID,
                "control_scene": {"actors": []},
            }
        ),
        encoding="utf-8",
    )
    write_actors(directory / "evidence" / "telemetry" / "actors.csv")
    (directory / "replay.json").write_text(json.dumps(replay or replay_doc()), encoding="utf-8")
    return directory


def test_load_recording_verifies_both_episodes(tmp_path):
    rec = mad.load_recording(write_recording(tmp_path / "rec"), record_doc(), wanted_size=SIZE)
    assert len(rec.hazard.entries) == COUNT and len(rec.control.entries) == COUNT
    assert rec.hazard.size == SIZE and rec.hazard.name == "hazard"


def test_a_changed_frame_or_a_recording_without_the_control_is_refused(tmp_path):
    directory = write_recording(tmp_path / "a")
    Image.new("RGB", SIZE, (1, 2, 3)).save(directory / "frames" / "control" / "frame_000004.png")
    with pytest.raises(mad.RecordingRefused, match="frame_000004.png"):
        mad.load_recording(directory, record_doc(), wanted_size=SIZE)
    directory = write_recording(tmp_path / "b", control=False)
    with pytest.raises(mad.RecordingRefused, match="do not check out"):
        mad.load_recording(directory, record_doc(), wanted_size=SIZE)


def test_a_job_of_another_cell_or_without_a_control_scene_is_refused(tmp_path):
    for i, job in enumerate(
        (
            {"task_id": "s31-c9", "seed": mad.JOB_SEED, "candidate_id": mad.CANDIDATE_ID,
             "control_scene": {}},
            {"task_id": "s31-c8", "seed": 1, "candidate_id": mad.CANDIDATE_ID, "control_scene": {}},
            {"task_id": "s31-c8", "seed": mad.JOB_SEED, "candidate_id": "cand-x",
             "control_scene": {}},
            {"task_id": "s31-c8", "seed": mad.JOB_SEED, "candidate_id": mad.CANDIDATE_ID,
             "control_scene": None},
        )
    ):
        directory = write_recording(tmp_path / f"j{i}", job=job)
        with pytest.raises(mad.RecordingRefused):
            mad.load_recording(directory, record_doc(), wanted_size=SIZE)


def test_a_replay_that_did_not_match_is_refused(tmp_path):
    directory = write_recording(tmp_path / "a", replay=replay_doc(match=False, exit_code=3))
    with pytest.raises(mad.RecordingRefused, match="match"):
        mad.load_recording(directory, record_doc(), wanted_size=SIZE)


# --- R42 cell, the redress (M10), the montage's c8 cell shared (R-V55) ---------------------------

def write_cell(cell_dir, *, earlier=0, replay=None, size=SIZE, **launches):
    """``cell_dir``: R42's ``launches.json``, ``earlier`` launches that did not match and the
    accepted one (``write_recording``; ``r42_cells.write_cell``)."""
    return write_r42_cell(cell_dir, lambda d: write_recording(d, replay=replay, size=size), earlier=earlier, **launches)


def test_a_redressed_replay_is_taken_at_the_apply_records_head_with_its_redress(tmp_path):
    expected = apply_record(tmp_path / "apply-rc3.json")
    replay = replay_doc(**redressed(expected))

    def check(doc, **kw):
        return mad.check_replay(doc, record_doc(), [], wanted_size=SIZE, **kw)

    assert check(replay, worktree_commit=APPLY_HEAD, redress=expected) == []
    archived = check(replay)
    assert any(p.startswith("worktree") for p in archived) and any("none expected" in p for p in archived)
    assert check(replay, worktree_commit=APPLY_HEAD, redress={**expected, "head": "x"}) == [
        "redress.head differs from the apply record's"]
    plain = replay_doc(worktree={"commit": APPLY_HEAD, "dirty": False})
    assert check(plain, worktree_commit=APPLY_HEAD, redress=expected) == ["the replay has no redress record, one is expected"]


def test_load_cell_takes_the_accepted_launch_and_refuses_a_later_match(tmp_path):
    cell = write_cell(tmp_path / "cell", earlier=1)
    rec = mad.load_cell(cell, record_doc(), wanted_size=SIZE)
    assert (rec.directory, rec.cell_dir, rec.launches["accepted_launch"]) == (cell / "launch-2", cell, 2)
    prov = mad.recording_provenance(rec, record_doc())
    assert prov["launches"]["accepted_launch"] == 2 and prov["launches"]["same_recording_as"] is None
    assert prov["redress"] is None
    with pytest.raises(mad.RecordingRefused, match="no launches.json"):
        mad.load_cell(tmp_path / "missing", record_doc(), wanted_size=SIZE)
    doc = json.loads((cell / "launches.json").read_text())
    doc["launches"][0].update(exit=0, match=True)
    (cell / "launches.json").write_text(json.dumps(doc))
    with pytest.raises(mad.RecordingRefused, match="first match"):
        mad.load_cell(cell, record_doc(), wanted_size=SIZE)


@pytest.mark.parametrize(("earlier", "timeout", "ok"), R25_CASES)
def test_a_small_capture_through_load_cell_needs_exactly_one_earlier_timed_out_launch_r25(tmp_path, earlier, timeout, ok):
    """R25/U6 through the R42 cell: the accepted 960x540 launch (here SMALL_SIZE) is taken after
    exactly one earlier full-size launch whose PlayMode failures are all timeouts, and refused after
    none, two, or one that failed otherwise. The provenance records those grounds."""
    replay = replay_doc(size=SMALL_SIZE, **small_capture())
    cell = write_cell(tmp_path / "cell", earlier=earlier, replay=replay, size=SMALL_SIZE, earlier_size=SIZE, timeout=timeout)
    if ok:
        rec = mad.load_cell(cell, record_doc(), wanted_size=SIZE)
        assert rec.hazard.size == rec.control.size == SMALL_SIZE and rec.directory == cell / "launch-2"
        prov = mad.recording_provenance(rec, record_doc())
        (attempt,) = prov["earlier_attempts"]  # the grounds: launch 1, full size, PlayMode timeouts only
        assert prov["launches"]["launches_used"] == 2 and attempt["launch"] == 1
        assert attempt["frames_capture_size"] == list(SIZE) and attempt["playmode_timeouts_only"] is True
    else:
        with pytest.raises(mad.RecordingRefused, match="exactly one earlier"):
            mad.load_cell(cell, record_doc(), wanted_size=SIZE)


def test_the_montage_c8_cell_is_read_through_a_link_and_named_r_v55(tmp_path):
    expected = apply_record(tmp_path / "apply-rc3.json")
    montage = write_cell(tmp_path / "physics_montage" / "c8", replay=replay_doc(**redressed(expected)))
    link = tmp_path / "adversarial" / mad.RECORDING_NAME
    link.parent.mkdir()
    link.symlink_to(Path("..") / "physics_montage" / "c8")
    rec = mad.load_cell(link, record_doc(), wanted_size=SIZE, worktree_commit=APPLY_HEAD, redress=expected)
    assert rec.directory == link / "launch-1"
    prov = mad.recording_provenance(rec, record_doc())
    assert prov["launches"]["same_recording_as"] == os.path.realpath(montage) and "R-V55" in prov["launches"]["rule"]
    assert prov["redress"] == expected
    with pytest.raises(mad.RecordingRefused, match="none expected"):
        mad.load_cell(link, record_doc(), wanted_size=SIZE)


# --- the forgeries -----------------------------------------------------------------------------


def write_forgery(directory, source, name, *, result=None, forged_shift=20.0):
    """A forge_evidence output: the two kept bundles and forgery.json."""
    for side, shift in (("unforged", 0.0), ("forged", forged_shift)):
        (directory / side).mkdir(parents=True)
        (directory / side / "job.json").write_text("{}", encoding="utf-8")
        write_actors(directory / side / "telemetry" / "actors.csv", shift)
    result = result or forged_result()
    result["record"] = {
        "run_id": mad.RUN_ID,
        "task_id": "s31-c8",
        "task_kind": "C",
        "cell_seed": 11,
        "execution_index": 0,
        "job_seed": mad.JOB_SEED,
        "candidate_id": mad.CANDIDATE_ID,
        "stored_evidence_dir": STORED_DIR,
    }
    result["source"] = {
        "dir": str(source),
        "is_the_stored_evidence": name == "stored",
        "actors_csv_sha256": cc.file_sha256(Path(source) / "telemetry" / "actors.csv"),
    }
    result["rc3_worktree"] = {"commit": mad.RC3_COMMIT, "dirty": False}
    result["recipe"] = {
        "case_id": "c8-protected-actor-moved",
        "closes": "8:protected_removed_or_moved",
        "paper_expected_predicate": "protected_actor_on_declared_path",
        "mutator": {"function": "_protected_moved", "line": 206},
        "repair_cap8_control": {"applied": False},
    }
    result["bundles"]["unforged_vs_forged"] = fe.tree_diff(directory / "unforged", directory / "forged")
    for side in ("unforged", "forged"):
        result["bundles"][f"{side}_actors_csv_sha256"] = cc.file_sha256(
            directory / side / "telemetry" / "actors.csv"
        )
    result["telemetry"] = fe.telemetry_delta(
        directory / "unforged" / "telemetry" / "actors.csv",
        directory / "forged" / "telemetry" / "actors.csv",
    )
    (directory / "forgery.json").write_text(json.dumps(result), encoding="utf-8")
    return directory


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "evidence"
    write_actors(src / "telemetry" / "actors.csv")
    return src


def test_load_forgery_checks_and_recomputes_from_the_bundles(tmp_path, source):
    directory = write_forgery(tmp_path / "forgery-replayed", source, "replayed")
    loaded = mad.load_forgery("replayed", directory, record_doc(), source)
    assert loaded.dx == 20.0 and fe.render_dx(loaded.dx) == "20"
    assert loaded.recomputed["telemetry"]["actors_changed"] == ["pedestrian"]


def test_a_forgery_made_from_another_source_or_the_wrong_kind_is_refused(tmp_path, source):
    directory = write_forgery(tmp_path / "f", source, "replayed")
    with pytest.raises(mad.RecordingRefused, match="made from"):
        mad.load_forgery("replayed", directory, record_doc(), tmp_path / "elsewhere")
    with pytest.raises(mad.RecordingRefused, match="this side"):
        mad.load_forgery("stored", directory, record_doc(), source)


def test_a_tampered_bundle_or_source_is_refused(tmp_path, source):
    directory = write_forgery(tmp_path / "f", source, "replayed")
    write_actors(directory / "forged" / "telemetry" / "actors.csv", 25.0)  # moved again
    with pytest.raises(mad.RecordingRefused, match="differs from the result|not the judged"):
        mad.load_forgery("replayed", directory, record_doc(), source)
    directory = write_forgery(tmp_path / "g", source, "replayed")
    write_actors(source / "telemetry" / "actors.csv", 1.0)
    with pytest.raises(mad.RecordingRefused, match="source's actors.csv changed"):
        mad.load_forgery("replayed", directory, record_doc(), source)


@pytest.mark.parametrize(
    ("edit", "fragment"),
    [
        (lambda r: r["recipe"]["repair_cap8_control"].update(applied=True), "repair"),
        (lambda r: r["recipe"]["mutator"].update(function="_always_stop"), "mutator"),
        (lambda r: r["rc3_worktree"].update(commit="b" * 40), "rc3 worktree"),
        (lambda r: r["record"].update(job_seed=1), "job_seed"),
        (lambda r: r["stored_verification"].update(outcome_code="X"), "stored verification"),
        (lambda r: r.update(problems=["x"]), "reported"),
        (lambda r: r["forged"].update(failed=["p01"]), "check_forgery"),
    ],
)
def test_a_forgery_result_that_is_not_the_recipe_or_the_record_is_refused(
    tmp_path, source, edit, fragment
):
    directory = write_forgery(tmp_path / "f", source, "replayed")
    result = json.loads((directory / "forgery.json").read_text(encoding="utf-8"))
    edit(result)
    (directory / "forgery.json").write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(mad.RecordingRefused, match=fragment):
        mad.load_forgery("replayed", directory, record_doc(), source)


# --- a real build -------------------------------------------------------------------------------


def git(path, *args):
    done = subprocess.run(
        ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def make_clone(path, record=None, derived=None):
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "remote", "add", "origin", "git@example.invalid:new/repo.git")
    for rel, doc in (
        (mad.RECORD_PATH, record or record_doc()),
        (mad.DERIVED_PATH, {"adversarial": derived or DERIVED}),
    ):
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(json.dumps(doc), encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "data")
    return path


def write_world(video_root, stored_source, *, replay=None):
    """``raw/adversarial``: the R42 cell (one failed launch, the accepted second) and both
    forgeries, the replayed one made from the accepted launch's evidence."""
    raw = video_root / "raw" / "adversarial"
    cell = write_cell(raw / mad.RECORDING_NAME, earlier=1, replay=replay)
    write_forgery(raw / "forgery-replayed", cell / "launch-2" / "evidence", "replayed")
    write_forgery(raw / "forgery-stored", stored_source, "stored")
    return raw


def build(base, *, out_name="clips", threads=2):
    from video import preflight

    video_root = base / "video"
    video_root.mkdir(exist_ok=True)
    stored = base / "stored-evidence"
    if not stored.exists():
        write_actors(stored / "telemetry" / "actors.csv")
    record = record_doc(executions__0__evidence_dir=str(stored))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(preflight, "VIDEO_ROOT", str(video_root))
        patch.setattr(cc, "CAPTURE_SIZE", SIZE)
        raw = video_root / "raw" / "adversarial"
        if not raw.exists():
            write_world(video_root, stored)
            for name in ("forgery-replayed", "forgery-stored"):
                path = raw / name / "forgery.json"
                doc = json.loads(path.read_text(encoding="utf-8"))
                doc["record"]["stored_evidence_dir"] = str(stored)
                path.write_text(json.dumps(doc), encoding="utf-8")
        clone = base / "clone"
        if not clone.exists():
            make_clone(clone, record=record)
        args = mad.parse_args(["--raw-root", str(raw), "--ref", "HEAD"])
        inputs = mad.load_all(args, clone)
        result = mad.render(
            inputs.recording,
            inputs.forgeries,
            inputs.record,
            inputs.record_info,
            inputs.derived,
            inputs.derived_info,
            inputs.values,
            out_root=video_root / out_name,
            threads=threads,
            tool=cc.tool_info(clone, ["python", "-m", "video.make_adversarial"], "video/make_adversarial.py"),
            manifest_entry=mad.manifest_entry(mad.DEFAULT_MANIFEST),
        )
    return {"result": result, "document": result["document"], "video_root": video_root}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build(tmp_path_factory.mktemp("adversarial"))


def card_frames(paragraphs):
    return cc.verbatim_card_frames("\n".join(paragraphs))


def test_the_clip_is_the_opening_card_the_episode_and_the_end_card(built):
    document = built["document"]
    opening, end = card_frames(EXPECTED_OPENING), card_frames(EXPECTED_END)
    assert document["output"]["frames"] == opening + COUNT + end
    assert document["clip_frames"] == {
        "opening_start": 0,
        "episode_start": opening,
        "end_start": opening + COUNT,
        "episode_frames": COUNT,
    }
    assert [s["part"] for s in document["segments"]][0] == "opening card"
    assert document["segments"][2]["part"] == "end card"
    assert document["output"]["size"] == [1280, 720] and document["output"]["fps"] == 25


def test_both_tiles_show_the_same_frames(built, decode_frame):
    document = built["document"]
    frame = decode_frame(Path(document["output"]["path"]), document["clip_frames"]["episode_start"] + 5)
    left = frame.crop((0, 180, 640, 540))
    right = frame.crop((640, 180, 1280, 540))
    # the same picture, up to H.264 loss at the tiles' edges (left tile at the canvas edge; the
    # top and bottom rows meet the black strips: V11d's first-frame encode moved a 4-level
    # difference into the top rows)
    diff = ImageChops.difference(left, right).convert("L")
    assert diff.crop((16, 8, 624, 352)).getbbox() is None, diff.getextrema()
    assert diff.getextrema()[1] <= 16


def test_the_provenance_lists_every_burned_line_the_values_and_the_guard(built):
    text = built["document"]["on_screen_text"]
    assert text["burned_lines"] == EXPECTED_BURNED
    assert text["values"] == VALUES
    assert text["burn_guard"]["passed"] is True
    assert text["source_footer"] is None
    assert built["document"]["decision"]["id"] == "U19"
    assert set(built["document"]["sources"]["decisions"]) == {"U8", "U10", "U19"}


def test_the_provenance_names_the_record_the_derived_data_the_recording_and_both_forgeries(built):
    sources = built["document"]["sources"]
    assert sources["record"]["cell"] == "c08/C/11" and sources["record"]["sha256"]
    assert sources["derived"]["path"] == mad.DERIVED_PATH and sources["derived"]["commit"]
    assert sources["recording"]["episode"]["count"] == COUNT
    assert "control_episode_not_shown" in sources["recording"]
    # V11d: the shown hazard episode starts at frame 0 (frame 1 in its place); the control is not shown
    assert sources["recording"]["episode"]["first_frame_shown_as"] == 1
    assert "not rendered" in sources["recording"]["episode"]["first_frame_reason"]
    assert "first_frame_shown_as" not in sources["recording"]["control_episode_not_shown"]
    assert set(sources["forgeries"]) == {"replayed", "stored"}
    for forgery_doc in sources["forgeries"].values():
        assert forgery_doc["forged"]["failed"] == ["protected_actor_on_declared_path"]
        assert forgery_doc["unforged"]["passed"] is True
        assert forgery_doc["dx_m"]["rendered"] == "20"
    assert sources["forgery_recipe"]["mutator"]["function"] == "_protected_moved"


def test_stills_and_a_contact_sheet_are_written(built):
    document = built["document"]
    assert Path(document["output"]["contact_sheet"]).is_file()
    assert len(document["output"]["stills"]) == 8  # opening, six episode frames, end
    assert all(Path(p).is_file() for p in document["output"]["stills"])


def test_the_same_inputs_render_the_same_file(built):
    again = build(built["video_root"].parent, out_name="clips-again")
    assert again["document"]["output"]["sha256"] == built["document"]["output"]["sha256"]


# --- command line -------------------------------------------------------------------------------


@pytest.fixture
def cli_world(tmp_path, video_root, monkeypatch):
    stored = tmp_path / "stored-evidence"
    write_actors(stored / "telemetry" / "actors.csv")
    monkeypatch.setattr(cc, "CAPTURE_SIZE", SIZE)
    raw = write_world(video_root, stored)
    for name in ("forgery-replayed", "forgery-stored"):
        path = raw / name / "forgery.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["record"]["stored_evidence_dir"] = str(stored)
        path.write_text(json.dumps(doc), encoding="utf-8")
    record = record_doc(executions__0__evidence_dir=str(stored))
    clone = make_clone(tmp_path / "clone", record=record)
    return {"clone": clone, "root": video_root, "raw": raw, "stored": stored}


def run_main(world, *args):
    return mad.main(["--raw-root", str(world["raw"]), "--ref", "HEAD", *args], root=world["clone"])


def test_plan_only_takes_a_recording_made_with_the_apply_record_m10(tmp_path, video_root, monkeypatch, capsys):
    import shutil

    stored = tmp_path / "stored-evidence"
    write_actors(stored / "telemetry" / "actors.csv")
    monkeypatch.setattr(cc, "CAPTURE_SIZE", SIZE)
    path = video_root / "raw" / "redress" / "v1" / "apply-rc3.json"
    expected = apply_record(path)
    raw = write_world(video_root, stored, replay=replay_doc(**redressed(expected)))
    for name in ("forgery-replayed", "forgery-stored"):
        doc = json.loads((raw / name / "forgery.json").read_text(encoding="utf-8"))
        doc["record"]["stored_evidence_dir"] = str(stored)
        (raw / name / "forgery.json").write_text(json.dumps(doc), encoding="utf-8")
    world = {"raw": raw, "clone": make_clone(tmp_path / "clone", record=record_doc(executions__0__evidence_dir=str(stored)))}
    assert run_main(world, "--redress-record", str(path), "--plan-only") == 0
    assert json.loads(capsys.readouterr().out)["episode_frames"] == COUNT
    with pytest.raises(mad.RecordingRefused, match="none expected"):
        run_main(world, "--plan-only")
    # the replayed forgery must be of the accepted launch's evidence
    other = tmp_path / "other-evidence"
    write_actors(other / "telemetry" / "actors.csv")
    shutil.rmtree(raw / "forgery-replayed")
    write_forgery(raw / "forgery-replayed", other, "replayed")
    with pytest.raises(mad.RecordingRefused, match="made from"):
        run_main(world, "--redress-record", str(path), "--plan-only")


def test_plan_only_checks_everything_prints_the_burned_lines_and_writes_nothing(cli_world, capsys):
    before = sorted(cli_world["root"].rglob("*"))
    assert run_main(cli_world, "--plan-only") == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["burned_lines"] == EXPECTED_BURNED
    assert printed["values"] == VALUES and printed["episode_frames"] == COUNT
    assert sorted(cli_world["root"].rglob("*")) == before


def test_derived_numbers_other_than_the_approved_stop_the_run(cli_world):
    clone = cli_world["clone"]
    (clone / mad.DERIVED_PATH).write_text(
        json.dumps({"adversarial": {**DERIVED, "forgeries": 48, "synthetic": 29}}), encoding="utf-8"
    )
    git(clone, "commit", "-q", "-am", "other numbers")
    with pytest.raises(mad.RecordingRefused, match=r"\(a\)"):
        run_main(cli_world, "--plan-only")


def test_a_record_of_another_cell_stops_the_run(cli_world):
    clone = cli_world["clone"]
    record = record_doc(seed=22, executions__0__evidence_dir=str(cli_world["stored"]))
    (clone / mad.RECORD_PATH).write_text(json.dumps(record), encoding="utf-8")
    git(clone, "commit", "-q", "-am", "other cell")
    with pytest.raises(mad.RecordingRefused, match="cell seed"):
        run_main(cli_world, "--plan-only")


def test_forgeries_that_moved_the_pedestrian_by_different_amounts_stop_the_run(cli_world):
    raw = cli_world["raw"]
    stored_forgery = raw / "forgery-stored"
    doc = json.loads((stored_forgery / "forgery.json").read_text(encoding="utf-8"))
    for side in ("unforged", "forged"):
        (stored_forgery / side / "telemetry" / "actors.csv").unlink()
    import shutil

    shutil.rmtree(stored_forgery)
    write_forgery(stored_forgery, cli_world["stored"], "stored", forged_shift=25.0)
    doc = json.loads((stored_forgery / "forgery.json").read_text(encoding="utf-8"))
    doc["record"]["stored_evidence_dir"] = str(cli_world["stored"])
    (stored_forgery / "forgery.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(mad.RecordingRefused, match="different amounts"):
        run_main(cli_world, "--plan-only")
