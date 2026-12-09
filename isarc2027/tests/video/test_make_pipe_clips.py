"""video.make_pipe_clips (task V6): what a recording must be to be used, what the record says (and so
what goes on screen), the provenance, and a real build of both clips from tiny synthetic recordings.

The pure parts run on synthetic ``replay.json`` documents; the build runs the real ffmpeg on frames
a few pixels wide (scaled up by the encoder), with the episode length and the frame size patched
down. Nothing here touches Unity, the database or the real recordings.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("yaml")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from PIL import Image, ImageChops

from video import clip_common as cc
from video import compose, frames, overlay, replay_common
from video import make_pipe_clips as mpc

RUN_A = "b4ac7551-76f2-4ccb-983d-82cc23dcf2bf"
RUN_D = "c73196cc-35a0-4df6-97d1-6a5a1f98dc2d"
ROOT = "e7da9314-e5c2-4ff9-a238-1caa359c6add"
WINNER = "18fb9f40-361a-470e-a2d9-f18f9690bb4d"
FINAL_A = "954c4883-3a5f-4874-a844-57ca33759bb6"
REASON = (
    "Vision-1 found the robot barely legible from interior_fixed at t10/t20"
    " (metric:framing.robot_pixels) and recommended raising the robot headlight or emissive"
    " intensity. Increasing headlight intensity is a bounded visual refinement that should raise"
    " robot pixel visibility in those views while keeping all hard gates unchanged."
)
CHECKS = {"compile_ok": True, "goal_reached_time_s": True, "wall_contact_count": True}
COUNT = 30  # frames per tiny episode
SIZE = (96, 54)
STILL_SIZE = (160, 90)  # the tiny evidence stills
# What is burned on the clips, typed here and not taken from the code under test (the lines were
# checked by eye on the contact sheets of the first delivery).
EXPECTED_CARD_LINES = [
    "mutation reason",
    "",
    "Vision-1 found the robot barely legible from interior_fixed",
    "at t10/t20 (metric:framing.robot_pixels) and recommended",
    "raising the robot headlight or emissive intensity. Increasing",
    "headlight intensity is a bounded visual refinement that",
    "should raise robot pixel visibility in those views while",
    "keeping all hard gates unchanged.",
]
EXPECTED_AVD_COLUMNS = [
    ["condition: A", "H: pass", "V: abstain"],
    ["condition: D", "H: pass", "V: pass"],
]
EXPECTED_STILL_CAPTIONS = {
    0: "interior_fixed, t = 0 s",
    10: "interior_fixed, t = 10 s",
    20: "interior_fixed, t = 20 s",
}


def _row(seed, status, job):
    return {"seed": seed, "status": status, "complete": status == "pass", "job_id": job}


def replay_doc(role, **override):
    """A replay.json as replay_pipe writes it (the fields the clips read), for ``role``."""
    which = {"a_final": "final", "d_winner": "winner", "d_root": "root"}[role]
    run_id, condition = (RUN_A, "A") if role == "a_final" else (RUN_D, "D")
    candidate_id = {"a_final": FINAL_A, "d_winner": WINNER, "d_root": ROOT}[role]
    job = f"job-{role}"
    if role == "d_root":
        lineage, parent, mutation, kind, rnd = [ROOT], None, None, "initial", 0
        source, rows = "reference", []
    elif role == "d_winner":
        lineage, parent, kind, rnd = [ROOT, WINNER], ROOT, "refine", 1
        mutation = {"reason": REASON, "hypothesis": "h", "kind": "refine", "patches": []}
        source, rows = (
            "final_replay",
            [_row(11, "pass", "j11"), _row(22, "pass", "j22"), _row(33, "pass", job)],
        )
    else:
        lineage, parent, mutation, kind, rnd = [FINAL_A], None, None, "initial", 0
        source = "final_replay"
        rows = [_row(11, "abstain", "j11"), _row(22, "abstain", "j22"), _row(33, "abstain", job)]
    doc = {
        "schema": "isarc27-video-replay-pipe/v1",
        "exit_code": 0,
        "h_matches": True,
        "mismatch_kind": None,
        "infra_error": None,
        "post_run_problems": [],
        "warnings": [],
        "seed": 33,
        "spec_sha256": "s" * 64,
        "episode_matches_stored": True,
        "job": {"candidate_id": candidate_id, "job_id": "replay-" + job},
        "record": {
            "which": which,
            "run": {
                "id": run_id,
                "condition": condition,
                "status": "FAILED" if role == "a_final" else "ACCEPTED",
                "terminal_reason": "seed 11: frozen V did not pass" if role == "a_final" else None,
                "winner_id": candidate_id if role != "d_root" else WINNER,
            },
            "candidate": {
                "id": candidate_id,
                "kind": kind,
                "round": rnd,
                "parent_id": parent,
                "root_id": ROOT if run_id == RUN_D else candidate_id,
                "mutation_json": mutation,
            },
            "lineage": lineage,
            "query": {"transaction_read_only": "on"},
            "visual_gates": rows,
        },
        "frames": {"ok": True, "problems": []},
        "frames_capture": {
            "expected_frames": mpc.EPISODE_FRAMES,
            "fps": 25,
            "camera": "chase",
            "size": list(mpc.FRAME_SIZE),
            "upscale_to": None,
            "staging": {"verified": True, "manifest_sha256": "m" * 64},
        },
        "stored_gate": {
            "passed": True,
            "source": source,
            "basis": "the record",
            "job_id": job,
            "job_status": "SUCCEEDED",
            "manifest_sha256": "a" * 64,
            "reference_hard_gate_status": "pass",
            "checks": dict(CHECKS),
        },
        "replay_gate": {
            "passed": True,
            "valid": True,
            "verified": True,
            "manifest_sha256": "b" * 64,
            "checks": dict(CHECKS),
            "observed": {"goal_reached_time_s": 19.52},
        },
        "playmode_tests": {"same_as_counted": True, "results": {"T": "Passed"}},
        "telemetry": {
            "identical_without_frame_ms": True,
            "replayed": {"sha256_without_frame_ms": "t" * 64, "frame_ms_mean": 0.0148},
            "stored": {"sha256_without_frame_ms": "t" * 64, "frame_ms_mean": 0.0079},
        },
        "template": {
            "sha256": "542c",
            "runtime_lock_sha256": "0187",
            "stored_manifest_template_sha256": "057f",
            "stored_manifest_runtime_lock_sha256": "dc3a",
            "changes_since_pilot_v1": ["config/runtime.lock.json"],
        },
        "executor": {
            "error_code": None,
            "capture_valid": True,
            "stages": [{"exit_code": 0, "stage": "build"}, {"exit_code": 0, "stage": "playmode"}],
            "queued_at": "q",
            "acquired_at": "a",
            "ended_at": "e",
            "lock_lane": "isarc27-video",
            "lock_purpose": "video-pipe-x-s33",
            "lock_waited_s": 0.0,
            "seconds": 150.0,
        },
        "calendar": {"video_row": "| t0 | t1 | video V6 | video |"},
        "tool": {"commit": "c" * 40, "dirty": False},
        "worktree": {"commit": "w" * 40, "dirty": False},
        "visual_gate": "not re-checked (V is quoted from visual_gate_reports)",
    }
    for key, value in override.items():
        node = doc
        *path, last = key.split("__")
        for step in path:
            node = node[step]
        node[last] = value
    return doc


def _tiny(monkeypatch):
    """The episode shrunk to ``COUNT`` frames of ``SIZE`` pixels, so a build takes seconds."""
    monkeypatch.setattr(mpc, "EPISODE_FRAMES", COUNT)
    monkeypatch.setattr(mpc, "FRAME_SIZE", SIZE)


@pytest.fixture
def tiny(monkeypatch):
    _tiny(monkeypatch)


def still_image(role, camera, t):
    """The tiny evidence still of ``role``'s ``camera`` at ``t`` s: a gradient that differs by role,
    camera and time, so a swapped side or time shows, and a tone change would."""
    shade = {"a_final": 0, "d_winner": 70, "d_root": 140}[role] + 11 * len(camera)
    image = Image.new("RGB", STILL_SIZE)
    image.putdata(
        [
            ((x * 255 // 159 + shade) % 256, y * 255 // 89, 40 + 4 * int(t))
            for y in range(STILL_SIZE[1])
            for x in range(STILL_SIZE[0])
        ]
    )
    return image


def write_evidence(directory, role, *, camera="interior_fixed", **mutate):
    """``evidence/frames`` of a recording: nine stills and the ``frames.json`` Unity writes."""
    folder = directory / "evidence" / "frames"
    folder.mkdir(parents=True)
    entries = []
    for cam in ("chase", "exterior_fixed", camera):
        for t in (0, 10, 20):
            name = f"{cam}_t{t}.png"
            still_image(role, cam, t).save(folder / name)
            entries.append(
                {
                    "camera_id": cam,
                    "sim_time_s": float(t),
                    "rgb": name,
                    "width": STILL_SIZE[0],
                    "height": STILL_SIZE[1],
                    "fixed_exposure_ev": -0.75,
                }
            )
    document = {"schema_version": "1.0", "frames": entries, **mutate}
    (folder / "frames.json").write_text(json.dumps(document), encoding="utf-8")
    return folder


def write_recording(directory, role, **override):
    """A recording directory (replay.json, frames, the frames.sha256 replay_pipe writes, the
    evidence stills), under the ``tiny`` patch; returns the directory."""
    write_evidence(directory, role)
    episode = directory / "frames" / "chase"
    episode.mkdir(parents=True)
    for n in range(COUNT):
        rgb = (n * 7 % 250, 90, 30 * (role == "d_root") + 100)
        Image.new("RGB", SIZE, rgb).save(episode / f"frame_{n:06d}.png")
    (episode / "frames.json").write_text(
        json.dumps(
            {"camera": "chase", "fps": 25, "count": COUNT, "width": SIZE[0], "height": SIZE[1]}
        ),
        encoding="utf-8",
    )
    sums = "".join(
        f"{frames.file_sha256(p)}  frames/chase/{p.name}\n"
        for p in sorted(episode.iterdir())
        if p.name.startswith("frame_") or p.name == "frames.json"
    )
    (directory / "frames.sha256").write_text(sums, encoding="utf-8")
    (directory / "replay.json").write_text(
        json.dumps(replay_doc(role, **override)), encoding="utf-8"
    )
    return directory


def git_repo(path, remote):
    """A one-commit git repository on branch main with ``origin`` = ``remote`` (never contacted)."""
    path.mkdir(parents=True)

    def git(*args):
        subprocess.run(
            [
                "git",
                "-C",
                str(path),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.invalid",
                *args,
            ],
            check=True,
            capture_output=True,
        )

    git("init", "-q", "-b", "main")
    (path / "a.txt").write_text("one\n", encoding="utf-8")
    git("add", "a.txt")
    git("commit", "-q", "-m", "first")
    git("remote", "add", "origin", remote)
    return path


@pytest.fixture
def make_recording(tmp_path, tiny):
    """Factory: ``make(role, directory=None, **override)`` writes a recording, returns its path."""

    def make(role, directory=None, **override):
        return write_recording(directory or tmp_path / "raw" / role, role, **override)

    return make


def load(role, directory):
    run = {"a_final": RUN_A}.get(role, RUN_D)
    which = {"a_final": "final", "d_winner": "winner", "d_root": "root"}[role]
    return mpc.load_recording(role, directory, run_id=run, which=which)


# --- check_replay: which recordings may be used --------------------------------------------


def test_a_matching_replay_has_no_problems(tiny):
    assert mpc.check_replay(replay_doc("a_final"), run_id=RUN_A, which="final") == []
    assert mpc.check_replay(replay_doc("d_winner"), run_id=RUN_D, which="winner") == []


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"exit_code": 3}, "exit_code"),
        ({"exit_code": 4}, "exit_code"),
        ({"h_matches": False}, "h_matches"),
        ({"mismatch_kind": "h_changed"}, "mismatch_kind"),
        ({"infra_error": "boom"}, "infra_error"),
        ({"post_run_problems": ["frames"]}, "post_run_problems"),
        ({"schema": "other/v1"}, "schema"),
        ({"seed": 11}, "seed"),
        ({"record__which": "root"}, "--which"),
        ({"record__run__id": RUN_D}, "run"),
        ({"job__candidate_id": "x"}, "candidate"),
        ({"record__lineage": ["x"]}, "lineage"),
        ({"record__query__transaction_read_only": "off"}, "read-only"),
        ({"frames__ok": False}, "frames"),
        ({"frames_capture__expected_frames": 749}, "expected_frames"),
        ({"frames_capture__size": [960, 540]}, "size"),
        ({"frames_capture__upscale_to": [1280, 720]}, "upscale_to"),
        ({"frames_capture__camera": "interior"}, "camera"),
        ({"frames_capture__staging": {"verified": False}}, "verified"),
        ({"replay_gate__passed": False}, "differs"),
        ({"replay_gate__checks": {"compile_ok": True}}, "per-check"),
        ({"stored_gate__checks": {}, "replay_gate__checks": {}}, "per-check"),
        ({"replay_gate__valid": False}, "not valid"),
        ({"playmode_tests__same_as_counted": False}, "PlayMode"),
        ({"episode_matches_stored": False}, "episode"),
        ({"executor__error_code": "UNITY_TIMEOUT"}, "executor error"),
        ({"executor__capture_valid": False}, "capture"),
        ({"executor__stages": [{"exit_code": 1, "stage": "build"}]}, "stages"),
    ],
)
def test_a_replay_that_is_not_a_clean_match_is_refused_with_the_reason(tiny, override, fragment):
    problems = mpc.check_replay(replay_doc("a_final", **override), run_id=RUN_A, which="final")
    assert any(fragment in p for p in problems), problems


def test_a_replay_of_another_run_or_selection_is_refused(tiny):
    assert mpc.check_replay(replay_doc("a_final"), run_id=RUN_D, which="final")
    assert mpc.check_replay(replay_doc("a_final"), run_id=RUN_A, which="winner")


def test_warnings_do_not_stop_a_build_but_are_listed(tiny):
    doc = replay_doc("d_winner", warnings=["telemetry differs from the counted run"])
    assert mpc.check_replay(doc, run_id=RUN_D, which="winner") == []
    assert mpc.warnings_of(doc) == ["telemetry differs from the counted run"]
    assert mpc.warnings_of(replay_doc("d_winner")) == []


# --- R20's premises are checks, not prose (the recordings used together) ---------------------


def _pair(make_recording, **second):
    a = load("a_final", make_recording("a_final"))
    d = load("d_winner", make_recording("d_winner", **second))
    return [a, d]


def test_recordings_made_with_the_same_template_lock_and_worktree_may_be_used_together(
    make_recording,
):
    mpc.check_recordings_together(_pair(make_recording))


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"template__sha256": "other"}, "template sha256"),
        ({"template__runtime_lock_sha256": "other"}, "runtime lock sha256"),
        ({"template__stored_manifest_template_sha256": "other"}, "counted"),
        ({"template__stored_manifest_runtime_lock_sha256": "other"}, "counted"),
        ({"worktree__commit": "z" * 40}, "worktree commit"),
        ({"template__runtime_lock_sha256": None}, "runtime lock sha256"),
        ({"template__sha256": ""}, "template sha256"),
    ],
)
def test_recordings_from_another_template_lock_or_worktree_are_refused_together(
    make_recording, override, fragment
):
    with pytest.raises(mpc.ReplayRefused, match=fragment):
        mpc.check_recordings_together(_pair(make_recording, **override))


def test_the_reused_recording_must_have_the_telemetry_of_the_counted_run(make_recording):
    # R20's premise: the smoke recording's telemetry (without frame_ms) is the counted run's
    pair = _pair(make_recording)
    mpc.check_recordings_together(pair)
    pair[1].replay["telemetry"]["identical_without_frame_ms"] = False
    with pytest.raises(mpc.ReplayRefused, match="R20"):
        mpc.check_recordings_together(pair)
    del pair[1].replay["telemetry"]["identical_without_frame_ms"]  # not recorded at all
    with pytest.raises(mpc.ReplayRefused, match="R20"):
        mpc.check_recordings_together(pair)


def test_a_telemetry_difference_is_a_warning_even_without_a_warnings_key(make_recording):
    doc = replay_doc("a_final", telemetry__identical_without_frame_ms=False)
    del doc["warnings"]  # V3's smoke run has no such key: the flag must still be checked
    warnings = mpc.warnings_of(doc)
    assert len(warnings) == 1 and "telemetry" in warnings[0]
    # a replay.json that already warned about it is not warned about twice
    doc["warnings"] = ["telemetry without frame_ms differs from the counted run"]
    assert mpc.warnings_of(doc) == doc["warnings"]
    assert mpc.warnings_of(replay_doc("a_final")) == []
    pair = _pair(make_recording, warnings=[])
    # a fresh (not reused) recording with a different telemetry builds, with the warning
    other = replay_doc("a_final", telemetry__identical_without_frame_ms=False)
    pair[0] = mpc.Recording(
        "a_final",
        pair[0].directory,
        other,
        pair[0].frames_dir,
        pair[0].frame_entries,
        pair[0].frames_meta,
    )
    mpc.check_recordings_together(pair)
    assert any("telemetry" in w for w in mpc.warnings_of(other))


# --- load_recording: the frames on disk are the ones the list names ------------------------


def test_load_recording_returns_the_verified_frames(make_recording):
    rec = load("a_final", make_recording("a_final"))
    assert len(rec.frame_entries) == COUNT and rec.frame_entries[0][0] == "frame_000000.png"
    assert rec.frames_dir.name == "chase" and rec.replay["record"]["run"]["condition"] == "A"


def test_load_recording_refuses_a_changed_frame(make_recording, tmp_path):
    directory = make_recording("a_final")
    Image.new("RGB", SIZE, (1, 2, 3)).save(directory / "frames/chase/frame_000007.png")
    with pytest.raises(mpc.ReplayRefused, match="frame_000007.png"):
        load("a_final", directory)


def test_load_recording_refuses_a_missing_frame_and_a_wrong_count(make_recording):
    directory = make_recording("a_final")
    (directory / "frames/chase/frame_000029.png").unlink()
    with pytest.raises(mpc.ReplayRefused, match="frames"):
        load("a_final", directory)


def test_load_recording_refuses_a_list_with_other_files(make_recording):
    directory = make_recording("a_final")
    sums = directory / "frames.sha256"
    sums.write_text(sums.read_text() + f"{'0' * 64}  frames/chase/extra.png\n", encoding="utf-8")
    with pytest.raises(mpc.ReplayRefused, match="other files"):
        load("a_final", directory)


def test_load_recording_refuses_a_replay_that_did_not_match(make_recording):
    directory = make_recording("a_final", exit_code=3, h_matches=False)
    with pytest.raises(mpc.ReplayRefused, match="exit_code 3"):
        load("a_final", directory)


def test_load_recording_refuses_a_missing_or_broken_replay_json(make_recording, tmp_path):
    with pytest.raises(mpc.ReplayRefused, match="cannot read"):
        load("a_final", tmp_path / "nowhere")
    directory = make_recording("a_final")
    (directory / "replay.json").write_text("[]", encoding="utf-8")
    with pytest.raises(mpc.ReplayRefused, match="not a JSON object"):
        load("a_final", directory)


def test_load_recording_refuses_frames_of_another_size(make_recording, write_frames):
    directory = make_recording("a_final")
    write_frames(directory / "frames" / "chase", COUNT, size=(64, 36))  # overwrites every frame
    with pytest.raises(mpc.ReplayRefused, match="frames"):
        load("a_final", directory)


# --- the record's words, as they go on screen ----------------------------------------------


def test_the_lines_under_a_tile_are_the_records_condition_h_and_the_seed_33_v_row(tiny):
    a, d = replay_doc("a_final"), replay_doc("d_winner")
    assert mpc.side_lines(a) == ["condition: A", "H: pass", "V: abstain"]
    assert mpc.side_lines(d) == ["condition: D", "H: pass", "V: pass"]


def test_h_is_the_stored_gate_not_the_replays(tiny):
    doc = replay_doc(
        "a_final", stored_gate__passed=False, stored_gate__reference_hard_gate_status="fail"
    )
    assert mpc.stored_h_word(doc) == "fail"
    contradicting = replay_doc(
        "a_final", stored_gate__passed=False
    )  # the record says pass elsewhere
    with pytest.raises(mpc.ReplayRefused, match="contradicts"):
        mpc.stored_h_word(contradicting)
    no_reference = replay_doc("a_final")
    del no_reference["stored_gate"]["reference_hard_gate_status"]
    assert mpc.stored_h_word(no_reference) == "pass"


def test_v_is_the_status_of_the_row_at_the_replays_seed_only(tiny):
    doc = replay_doc("d_winner")
    doc["record"]["visual_gates"][0]["status"] = "fail"  # seed 11: not the clip's seed
    assert mpc.visual_row(doc)["status"] == "pass"
    assert mpc.visual_row(doc)["seed"] == 33


@pytest.mark.parametrize("rows", [[], "twice", "other seeds"])
def test_v_needs_exactly_one_row_at_the_seed(tiny, rows):
    doc = replay_doc("d_winner")
    if rows == "twice":
        doc["record"]["visual_gates"].append(dict(doc["record"]["visual_gates"][-1]))
    elif rows == "other seeds":
        doc["record"]["visual_gates"] = doc["record"]["visual_gates"][:2]
    else:
        doc["record"]["visual_gates"] = []
    with pytest.raises(mpc.ReplayRefused, match="rows at seed 33"):
        mpc.visual_row(doc)


def test_v_refuses_a_blank_status_and_a_row_from_another_job(tiny):
    blank = replay_doc("d_winner")
    blank["record"]["visual_gates"][-1]["status"] = " "
    with pytest.raises(mpc.ReplayRefused, match="no status"):
        mpc.visual_row(blank)
    other = replay_doc("d_winner")
    other["record"]["visual_gates"][-1]["job_id"] = "someone-else"
    with pytest.raises(mpc.ReplayRefused, match="different jobs"):
        mpc.visual_row(other)


def test_a_vs_d_text_lists_every_burned_line(make_recording):
    a = load("a_final", make_recording("a_final"))
    d = load("d_winner", make_recording("d_winner"))
    text = mpc.a_vs_d_text(a, d)
    assert text["labels"] == ["A", "D"]
    assert text["columns"] == [
        ["condition: A", "H: pass", "V: abstain"],
        ["condition: D", "H: pass", "V: pass"],
    ]
    assert text["burned_lines"] == [
        "A",
        "D",
        "condition: A",
        "H: pass",
        "V: abstain",
        "condition: D",
        "H: pass",
        "V: pass",
    ]


def test_the_mutation_reason_is_the_stored_text_word_for_word(tiny):
    assert mpc.mutation_reason(replay_doc("d_winner")) == REASON
    with pytest.raises(mpc.ReplayRefused, match="reason"):
        mpc.mutation_reason(replay_doc("d_root"))  # an initial candidate has no mutation
    blank = replay_doc("d_winner")
    blank["record"]["candidate"]["mutation_json"]["reason"] = "  "
    with pytest.raises(mpc.ReplayRefused, match="reason"):
        mpc.mutation_reason(blank)
    missing = replay_doc("d_winner")
    del missing["record"]["candidate"]["mutation_json"]["reason"]
    with pytest.raises(mpc.ReplayRefused, match="reason"):
        mpc.mutation_reason(missing)


def test_the_card_keeps_every_word_of_the_reason_in_order(tiny):
    lines = mpc.card_lines(REASON)
    assert lines[:2] == ["mutation reason", ""]
    assert " ".join(lines[2:]) == REASON
    assert len(lines) <= 12  # fits the card's height


def test_a_reason_the_wrapping_would_change_is_refused(tiny):
    with pytest.raises(ValueError, match="whitespace"):
        mpc.card_lines("two  spaces")


def test_lineage_text_is_the_labels_the_card_and_a_caption_line_per_interior_still(
    make_recording,
):
    root = load("d_root", make_recording("d_root"))
    winner = load("d_winner", make_recording("d_winner"))
    text = mpc.lineage_text(root, winner)
    assert text["labels"] == ["root", "descendant"]
    assert text["reason"] == REASON
    assert text["card_lines"] == EXPECTED_CARD_LINES
    assert text["still_captions"] == [
        {"t_s": 0, "left": "interior_fixed, t = 0 s", "right": "interior_fixed, t = 0 s"},
        {"t_s": 10, "left": "interior_fixed, t = 10 s", "right": "interior_fixed, t = 10 s"},
        {"t_s": 20, "left": "interior_fixed, t = 20 s", "right": "interior_fixed, t = 20 s"},
    ]
    assert text["burned_lines"] == [
        "root",
        "descendant",
        *[line for line in EXPECTED_CARD_LINES if line],
        *["interior_fixed, t = 0 s"] * 2,
        *["interior_fixed, t = 10 s"] * 2,
        *["interior_fixed, t = 20 s"] * 2,
    ]


def test_a_verbatim_card_lasts_the_longer_of_four_seconds_and_characters_over_twenty_u16(
    make_recording,
):
    root = load("d_root", make_recording("d_root"))
    winner = load("d_winner", make_recording("d_winner"))
    long = mpc.lineage_text(root, winner)
    assert len(REASON) == 325
    assert long["card_seconds"] == pytest.approx(16.25) and long["card_frames"] == 406
    assert long["card_frames"] == cc.verbatim_card_frames(REASON)
    short = replay_doc("d_winner")
    short["record"]["candidate"]["mutation_json"]["reason"] = "A short reason."
    brief = mpc.Recording(
        winner.role,
        winner.directory,
        short,
        winner.frames_dir,
        winner.frame_entries,
        winner.frames_meta,
    )
    text = mpc.lineage_text(root, brief)
    assert text["card_seconds"] == 4.0 and text["card_frames"] == 100  # the four-second minimum


# --- the interior stills of the lineage clip (U15): each recording's own evidence ----------


def test_the_interior_stills_are_the_recordings_own_evidence_at_t0_t10_and_t20(make_recording):
    root_dir = make_recording("d_root")
    root = load("d_root", root_dir)
    stills = mpc.interior_stills(root)
    assert [still.t_s for still in stills] == [0, 10, 20]  # U18: t0 first, then t10 and t20
    for still, t in zip(stills, (0, 10, 20), strict=True):
        assert still.path == root_dir / "evidence" / "frames" / f"interior_fixed_t{t}.png"
        assert still.camera == "interior_fixed"
        assert still.caption == f"interior_fixed, t = {t} s"
        assert still.file["sha256"] == frames.file_sha256(still.path)
        assert still.frames_json["sha256"] == frames.file_sha256(
            root_dir / "evidence" / "frames" / "frames.json"
        )


def test_a_caption_never_rounds_the_time(make_recording):
    directory = make_recording("d_root")
    index = directory / "evidence" / "frames" / "frames.json"
    document = json.loads(index.read_text(encoding="utf-8"))
    for entry in document["frames"]:
        if entry["camera_id"] == "interior_fixed" and entry["sim_time_s"] == 10.0:
            entry["sim_time_s"] = 10.5
    index.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(mpc.ReplayRefused, match="t = 10"):  # there is no frame at t = 10 s now
        mpc.interior_stills(load("d_root", directory))


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ("no frames.json", "frames.json"),
        ("no entry", "interior_fixed"),
        ("two entries", "2 entries"),
        ("png missing", "interior_fixed_t10.png"),
        ("wrong size in frames.json", "size"),
        ("not a json object", "frames.json"),
    ],
)
def test_the_interior_stills_are_refused_when_the_evidence_does_not_say_what_they_are(
    make_recording, change, fragment
):
    directory = make_recording("d_root")
    folder = directory / "evidence" / "frames"
    document = json.loads((folder / "frames.json").read_text(encoding="utf-8"))
    interior10 = next(
        e
        for e in document["frames"]
        if e["camera_id"] == "interior_fixed" and e["sim_time_s"] == 10
    )
    if change == "no frames.json":
        (folder / "frames.json").unlink()
    elif change == "no entry":
        document["frames"].remove(interior10)
    elif change == "two entries":
        document["frames"].append(dict(interior10))
    elif change == "png missing":
        (folder / "interior_fixed_t10.png").unlink()
    elif change == "wrong size in frames.json":
        interior10["width"] = 1280
    elif change == "not a json object":
        document = []
    if change != "no frames.json":
        (folder / "frames.json").write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(mpc.ReplayRefused, match=fragment):
        mpc.interior_stills(load("d_root", directory))


def test_the_lineage_must_run_from_the_root_to_the_accepted_descendant(make_recording):
    root = load("d_root", make_recording("d_root"))
    winner = load("d_winner", make_recording("d_winner"))
    mpc.check_lineage(root, winner)
    for override, fragment in [
        ({"record__lineage": [ROOT, "x", WINNER]}, "lineage"),
        ({"record__candidate__parent_id": "x"}, "parent"),
        ({"record__run__winner_id": "x"}, "winner"),
        ({"record__run__status": "FAILED"}, "ACCEPTED"),
    ]:
        broken = mpc.Recording(
            winner.role,
            winner.directory,
            replay_doc("d_winner", **override),
            winner.frames_dir,
            winner.frame_entries,
            winner.frames_meta,
        )
        with pytest.raises(mpc.ReplayRefused, match=fragment):
            mpc.check_lineage(root, broken)
    other_run = mpc.Recording(
        root.role,
        root.directory,
        replay_doc("d_root", record__run__id=RUN_A),
        root.frames_dir,
        root.frame_entries,
        root.frames_meta,
    )
    with pytest.raises(mpc.ReplayRefused, match="different runs"):
        mpc.check_lineage(other_run, winner)
    with pytest.raises(mpc.ReplayRefused, match="lineage"):
        mpc.check_lineage(winner, winner)  # a refined candidate is not a root


# --- the manifest and the helpers ----------------------------------------------------------


def test_the_run_ids_come_from_clips_yaml(tiny):
    entries = mpc.manifest_entries(mpc.DEFAULT_MANIFEST)
    assert set(entries) == {"pipe_a_vs_d", "pipe_d_lineage"}
    assert mpc.manifest_run_ids(entries) == {"a": RUN_A, "d": RUN_D}
    assert entries["pipe_a_vs_d"]["source"]["seed"] == 33
    assert entries["pipe_a_vs_d"]["layout"]["camera"] == "chase"


def test_the_lineage_clip_must_be_from_the_d_run_of_the_other(tiny):
    entries = mpc.manifest_entries(mpc.DEFAULT_MANIFEST)
    entries["pipe_d_lineage"]["source"]["run_id"] = RUN_A
    with pytest.raises(ValueError, match="D run"):
        mpc.manifest_run_ids(entries)


def test_still_frames_are_evenly_spaced_and_include_the_first_and_last():
    assert mpc.still_frames(750) == [0, 107, 214, 321, 428, 535, 642, 749]
    assert mpc.still_frames(30) == [0, 4, 8, 12, 17, 21, 25, 29]
    assert mpc.still_frames(3) == [0, 1, 2]  # fewer frames than stills: no duplicates


def test_the_pilot_worktree_is_named_with_its_remote_branch_and_whether_it_moved(
    tmp_path, make_recording
):
    repo = git_repo(tmp_path / "pipe", "git@example.invalid:old/repo.git")
    commit = replay_common.run_git(repo, "rev-parse", "HEAD")
    rec = load("a_final", make_recording("a_final", worktree__commit=commit))
    info = mpc.pilot_worktree_info(repo, [rec])
    assert info["repo"] == "git@example.invalid:old/repo.git" and info["branch"] == "main"
    assert info["commit"] == commit and info["same_commit_as_every_replay"] is True
    assert info["replay_commits"] == {"a_final": commit}
    moved = load("d_winner", make_recording("d_winner"))  # recorded at another commit
    assert mpc.pilot_worktree_info(repo, [rec, moved])["same_commit_as_every_replay"] is False


def test_the_pilot_worktree_without_a_commit_fails_closed(tmp_path, make_recording):
    rec = load("a_final", make_recording("a_final"))
    nowhere = tmp_path / "plain"
    nowhere.mkdir()
    with pytest.raises(replay_common.GitError, match="git gave no commit"):
        mpc.pilot_worktree_info(nowhere, [rec])


def test_the_pilot_worktree_without_a_remote_url_is_refused(tmp_path, make_recording):
    repo = tmp_path / "pipe"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@e.invalid",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "x",
        ],
        check=True,
    )
    with pytest.raises(replay_common.GitError, match="remote"):
        mpc.pilot_worktree_info(repo, [load("a_final", make_recording("a_final"))])


def test_provenance_of_a_recording_names_candidate_seed_verdicts_v_rows_and_frames(make_recording):
    rec = load("d_winner", make_recording("d_winner", warnings=["telemetry differs"]))
    doc = mpc.recording_provenance(rec, reuse_note="R20")
    assert doc["run_id"] == RUN_D and doc["which"] == "winner" and doc["condition"] == "D"
    assert doc["candidate"]["id"] == WINNER and doc["candidate"]["lineage"] == [ROOT, WINNER]
    assert doc["candidate"]["mutation_json"]["reason"] == REASON
    assert doc["seed"] == 33 and doc["reuse_note"] == "R20"
    verdict = doc["verdict_comparison"]
    assert verdict["h_matches"] is True and verdict["mismatch_kind"] is None
    assert verdict["warnings"] == ["telemetry differs"] and verdict["exit_code"] == 0
    assert verdict["not_recorded_in_replay_json"] == []  # both fields are in the document
    assert verdict["stored_h"]["passed"] is True and verdict["replay_h"]["passed"] is True
    assert verdict["checks_compared"] == 3 and verdict["checks_equal"] is True
    assert verdict["telemetry"]["identical_without_frame_ms"] is True
    assert [r["status"] for r in doc["v_rows_quoted"]] == ["pass", "pass", "pass"]
    assert doc["template"]["replay_template_sha256"] == "542c"
    assert doc["template"]["counted_template_sha256"] == "057f"
    frames_block = doc["frames"]
    assert frames_block["count"] == COUNT and frames_block["first"]["name"] == "frame_000000.png"
    assert frames_block["manifest_sha256"] == frames.manifest_sha256(rec.frame_entries)
    assert frames_block["sha256_list_file"]["sha256"] == frames.file_sha256(
        rec.directory / "frames.sha256"
    )
    assert frames_block["replay_manifest_sha256"] == "m" * 64
    assert doc["replay_tool"]["commit"] == "c" * 40 and doc["replay_worktree"]["commit"] == "w" * 40


def test_a_replay_json_from_before_warnings_and_mismatch_kind_existed_says_so(make_recording):
    directory = make_recording("d_winner")
    document = json.loads((directory / "replay.json").read_text(encoding="utf-8"))
    del document["warnings"], document["mismatch_kind"]  # V3's smoke run (tool eb132ed) has neither
    (directory / "replay.json").write_text(json.dumps(document), encoding="utf-8")
    verdict = mpc.recording_provenance(load("d_winner", directory))["verdict_comparison"]
    assert verdict["not_recorded_in_replay_json"] == ["warnings", "mismatch_kind"]
    assert verdict["warnings"] == [] and verdict["mismatch_kind"] is None  # nothing was recorded


# --- a real build from tiny recordings -----------------------------------------------------


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Both clips built once from tiny recordings (the ``tiny`` patch and a stand-in ``VIDEO_ROOT``
    hold while it builds); returns the results and the pieces. Tests that build or render more
    use ``at_built_root``, which makes the same patches hold again."""
    from video import preflight

    base = tmp_path_factory.mktemp("pipe-clips")
    video_root = base / "video"
    video_root.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        _tiny(patch)
        patch.setattr(preflight, "VIDEO_ROOT", str(video_root))
        pipe = git_repo(base / "pipe", "git@example.invalid:old/repo.git")
        patch.setattr(mpc, "PIPE_WORKTREE", pipe)
        pipe_commit = replay_common.run_git(pipe, "rev-parse", "HEAD")
        recs = {
            role: load(
                role,
                write_recording(video_root / "raw" / role, role, worktree__commit=pipe_commit),
            )
            for role in ("a_final", "d_winner", "d_root")
        }
        clone = git_repo(base / "clone", "git@example.invalid:new/repo.git")
        tool = cc.tool_info(
            clone, ["python", "-m", "video.make_pipe_clips"], "video/make_pipe_clips.py"
        )
        entries = mpc.manifest_entries(mpc.DEFAULT_MANIFEST)
        out_root = video_root / "clips"
        avd = mpc.render_a_vs_d(
            recs["a_final"],
            recs["d_winner"],
            out_root=out_root,
            tool=tool,
            manifest_entry=entries["pipe_a_vs_d"],
        )
        lineage = mpc.render_lineage(
            recs["d_root"],
            recs["d_winner"],
            out_root=out_root,
            tool=tool,
            manifest_entry=entries["pipe_d_lineage"],
        )
    return {
        "avd": avd,
        "lineage": lineage,
        "recs": recs,
        "tool": tool,
        "out_root": out_root,
        "clone": clone,
        "video_root": video_root,
    }


@pytest.fixture
def at_built_root(built, tiny, monkeypatch):
    """The patches of the module's build, active again for a test that builds something more."""
    from video import preflight

    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(built["video_root"]))
    return built["video_root"]


def test_the_a_vs_d_clip_is_the_whole_episode_in_the_output_contract(built, ffmpeg_info):
    clip = built["avd"]["clip"]
    assert clip == built["out_root"] / "pipe_a_vs_d.mp4"
    facts = built["avd"]["document"]["output"]
    assert facts["frames"] == COUNT and facts["duration_s"] == COUNT / 25
    assert facts["size"] == [1280, 720] and facts["fps"] == 25 and facts["codec"] == "h264"
    assert facts["streams"] == ["Video"] and facts["contract"] == cc.CONTRACT_TEXT
    assert "Audio" not in ffmpeg_info(clip)


def lineage_parts(built):
    """Where each part of the lineage clip starts: card, chase side-by-side, the three stills."""
    card = built["lineage"]["document"]["on_screen_text"]["card"]["frames"]
    still = built["lineage"]["document"]["on_screen_text"]["interior_stills"]["frames_each"]
    return {
        "card": card,
        "chase": card,
        "t0": card + COUNT,
        "t10": card + COUNT + still,
        "t20": card + COUNT + 2 * still,
        "still_frames": still,
        "total": card + COUNT + 3 * still,
    }


def test_the_lineage_clip_is_the_card_the_chase_episode_and_the_three_interior_stills(built):
    document = built["lineage"]["document"]
    parts = lineage_parts(built)
    assert parts["card"] == cc.verbatim_card_frames(REASON) == 406  # U16: 325 characters / 20 s
    assert parts["still_frames"] == 75  # U15: 3 s each
    assert document["output"]["frames"] == parts["total"] == 406 + COUNT + 225
    assert document["window_rule"]["parts"] == {
        "title_card_frames": 406,
        "side_by_side_frames": COUNT,
        "interior_still_frames_each": 75,
    }
    assert [seg.get("part") for seg in document["segments"] if "part" in seg] == [
        "title card",
        "interior_fixed t = 0 s",
        "interior_fixed t = 10 s",
        "interior_fixed t = 20 s",
    ]


# --- what is burned in, compared with the expected text rendered independently (pixels) -------


def black_canvas():
    return Image.new("RGBA", (1280, 720), (0, 0, 0, 255))


def differing(a, b, box, threshold=80):
    """How many pixels in ``box`` differ by more than ``threshold`` levels in any channel."""
    diff = ImageChops.difference(a.convert("RGB").crop(box), b.convert("RGB").crop(box))
    r, g, b_ = diff.split()
    biggest = ImageChops.lighter(ImageChops.lighter(r, g), b_)
    return biggest.point(lambda v: 255 if v > threshold else 0).histogram()[255]


def mean_difference(a, b, box):
    from PIL import ImageStat

    diff = ImageChops.difference(a.convert("RGB").crop(box), b.convert("RGB").crop(box))
    return sum(ImageStat.Stat(diff).mean) / 3


def expected_labels(root, labels):
    """The label strips of ``side_by_side`` for the typed ``labels``, laid on black where it puts them."""
    canvas = black_canvas()
    for i, label in enumerate(labels):
        strip = overlay.render_text_png(
            [label],
            (compose.TILE_WIDTH, compose.LABEL_HEIGHT),
            root / f"expected-label{i}.png",
            px=compose.LABEL_PX,
        )
        with Image.open(strip) as image:
            canvas.alpha_composite(
                image.convert("RGBA"),
                (i * compose.TILE_WIDTH, compose.TILE_TOP - compose.LABEL_HEIGHT),
            )
    return canvas


def expected_captions(root, columns, name="expected-captions.png"):
    path = overlay.render_overlay_columns(columns, (1280, 720), root / name)
    with Image.open(path) as image:
        return image.convert("RGBA")


LABEL_BOX = (0, 120, 1280, 180)  # the strips above the tiles
CAPTION_BOX = (0, 540, 1280, 720)  # under the tiles


def test_the_a_vs_d_labels_and_captions_are_exactly_the_expected_lines(
    built, at_built_root, decode_frame
):
    frame = decode_frame(built["avd"]["clip"], 5)
    # the caption PNG that was burned in is the expected overlay (typed lines, rendered afresh)
    burned = built["video_root"] / "clips" / "pipe_a_vs_d" / "work" / "captions.png"
    expected = expected_captions(at_built_root, EXPECTED_AVD_COLUMNS)
    with Image.open(burned) as image:
        assert ImageChops.difference(image.convert("RGBA"), expected).getbbox() is None
    # and the decoded clip shows it: the labels over the tiles, the captions under them
    labels = expected_labels(at_built_root, ["A", "D"])
    assert differing(frame, labels, LABEL_BOX) < 25
    on_black = black_canvas()
    on_black.alpha_composite(expected)
    assert differing(frame, on_black, CAPTION_BOX) < 25
    # the control: the same check against swapped columns, labels or a changed word must fail
    swapped = black_canvas()
    swapped.alpha_composite(expected_captions(at_built_root, EXPECTED_AVD_COLUMNS[::-1], "sw.png"))
    assert differing(frame, swapped, CAPTION_BOX) > 150
    assert differing(frame, expected_labels(at_built_root, ["D", "A"]), LABEL_BOX) > 25
    changed = [["condition: A", "H: pass", "V: pass"], EXPECTED_AVD_COLUMNS[1]]
    wrong = black_canvas()
    wrong.alpha_composite(expected_captions(at_built_root, changed, "wr.png"))
    assert differing(frame, wrong, CAPTION_BOX) > 60
    assert differing(frame, labels, (0, 0, 1280, 120)) == 0  # nothing at the very top


def test_the_card_shows_exactly_the_expected_lines_and_the_chase_part_only_the_labels(
    built, at_built_root, decode_frame
):
    clip, parts = built["lineage"]["clip"], lineage_parts(built)
    card = decode_frame(clip, 10)
    expected = overlay.render_text_png(
        EXPECTED_CARD_LINES,
        (1280, 720),
        at_built_root / "expected-card.png",
        px=compose.CARD_PX,
        background=overlay.CARD_BACKGROUND,
    )
    with Image.open(expected) as image:
        assert differing(card, image, (0, 0, 1280, 720)) < 150
        assert mean_difference(card, image, (0, 0, 1280, 720)) < 2.0
    # the control: one changed word is seen
    changed = overlay.render_text_png(
        [*EXPECTED_CARD_LINES[:-1], "keeping all soft gates unchanged."],
        (1280, 720),
        at_built_root / "changed-card.png",
        px=compose.CARD_PX,
        background=overlay.CARD_BACKGROUND,
    )
    with Image.open(changed) as image:
        assert differing(card, image, (0, 0, 1280, 720)) > 150
    # the chase part: the labels root and descendant, and nothing under the tiles or at the top
    side = decode_frame(clip, parts["chase"] + 5)
    assert differing(side, expected_labels(at_built_root, ["root", "descendant"]), LABEL_BOX) < 25
    assert differing(side, black_canvas(), CAPTION_BOX) == 0
    assert differing(side, black_canvas(), (0, 0, 1280, 120)) == 0


def tile(path, side):
    """The source still as a 640x360 tile at the left or right of the canvas."""
    with Image.open(path) as image:
        scaled = image.convert("RGB").resize(
            (compose.TILE_WIDTH, compose.TILE_HEIGHT), Image.Resampling.LANCZOS
        )
    canvas = black_canvas()
    canvas.paste(scaled, (side * compose.TILE_WIDTH, compose.TILE_TOP))
    return canvas


def test_the_interior_stills_are_shown_as_they_are_root_left_descendant_right_with_their_captions(
    built, at_built_root, decode_frame
):
    clip, parts = built["lineage"]["clip"], lineage_parts(built)
    root_dir = built["recs"]["d_root"].directory / "evidence" / "frames"
    winner_dir = built["recs"]["d_winner"].directory / "evidence" / "frames"
    for t in (0, 10, 20):
        for offset in (3, parts["still_frames"] - 3):  # near both ends of the 3 s
            frame = decode_frame(clip, parts[f"t{t}"] + offset)
            left_box, right_box = (0, 180, 640, 540), (640, 180, 1280, 540)
            left = tile(root_dir / f"interior_fixed_t{t}.png", 0)
            right = tile(winner_dir / f"interior_fixed_t{t}.png", 1)
            # as they are: only the encoder's rounding separates the tile from the source still
            assert mean_difference(frame, left, left_box) < 2.5
            assert mean_difference(frame, right, right_box) < 2.5
            # the control: the other recording's still, or the other time, is far off
            assert (
                mean_difference(frame, tile(winner_dir / f"interior_fixed_t{t}.png", 0), left_box)
                > 6
            )
            other = {0: 10, 10: 20, 20: 0}[t]  # a different time of the same recording
            assert (
                mean_difference(frame, tile(root_dir / f"interior_fixed_t{other}.png", 0), left_box)
                > 2.5
            )
            # the labels and the caption line under each tile
            assert (
                differing(frame, expected_labels(at_built_root, ["root", "descendant"]), LABEL_BOX)
                < 25
            )
            columns = [[EXPECTED_STILL_CAPTIONS[t]], [EXPECTED_STILL_CAPTIONS[t]]]
            expected = black_canvas()
            expected.alpha_composite(expected_captions(at_built_root, columns, f"still{t}.png"))
            assert differing(frame, expected, CAPTION_BOX) < 25
            wrong = black_canvas()
            wrong_columns = [[EXPECTED_STILL_CAPTIONS[other]], [EXPECTED_STILL_CAPTIONS[other]]]
            wrong.alpha_composite(expected_captions(at_built_root, wrong_columns, f"wrong{t}.png"))
            assert differing(frame, wrong, CAPTION_BOX) > 25


def test_the_a_vs_d_provenance_names_repo_branch_commit_runs_candidates_seed_frames_and_verdicts(
    built,
):
    document = json.loads(built["avd"]["provenance"].read_text(encoding="utf-8"))
    assert document["schema"] == "isarc27-video-clip/v1"
    assert (
        document["clip_id"] == "pipe_a_vs_d" and document["tier"] == 1 and document["rq"] == "RQ1"
    )
    tool = document["tool"]
    assert tool["repo"] == "git@example.invalid:new/repo.git" and tool["branch"] == "main"
    assert tool["commit"] == replay_common.run_git(built["clone"], "rev-parse", "HEAD")
    assert tool["dirty"] is False and tool["script"] == "video/make_pipe_clips.py"
    sources = document["sources"]
    assert sources["pilot_worktree"]["repo"] == "git@example.invalid:old/repo.git"
    assert sources["pilot_worktree"]["same_commit_as_every_replay"] is True
    assert sources["manifest_entry"]["source"]["seed"] == 33
    recordings = sources["recordings"]
    assert set(recordings) == {"a_final", "d_winner"}
    assert recordings["a_final"]["run_id"] == RUN_A and recordings["d_winner"]["run_id"] == RUN_D
    assert recordings["a_final"]["candidate"]["id"] == FINAL_A
    assert recordings["d_winner"]["candidate"]["id"] == WINNER
    assert (
        recordings["d_winner"]["reuse_note"] == mpc.R20_NOTE
        and "reuse_note" not in recordings["a_final"]
    )
    for rec in recordings.values():
        assert rec["seed"] == 33
        assert rec["verdict_comparison"]["h_matches"] is True
        assert rec["frames"]["manifest_sha256"] and rec["frames"]["count"] == COUNT
    assert recordings["a_final"]["verdict_comparison"]["stored_h"]["passed"] is True
    assert [r["status"] for r in recordings["a_final"]["v_rows_quoted"]] == ["abstain"] * 3
    text = document["on_screen_text"]
    assert text["burned_lines"] == [
        "A",
        "D",
        "condition: A",
        "H: pass",
        "V: abstain",
        "condition: D",
        "H: pass",
        "V: pass",
    ]
    assert document["window_rule"]["window"] is None and document["window_rule"]["speed"] == 1.0
    assert document["sources"]["runtime_premises"]["checked"] is True  # R20 in code


def test_the_lineage_provenance_quotes_the_reason_the_card_length_and_hashes_the_stills(built):
    document = json.loads(built["lineage"]["provenance"].read_text(encoding="utf-8"))
    text = document["on_screen_text"]
    card = text["card"]
    assert card["mutation_json_key"] == "reason" and card["verbatim_reason"] == REASON
    assert " ".join(card["lines"][2:]) == REASON
    assert card["frames"] == 406 and card["seconds"] == pytest.approx(406 / 25)
    assert card["length_rule"] == "U16: the longer of 4 s and characters / 20 s"
    assert card["characters"] == 325
    assert set(document["sources"]["recordings"]) == {"d_root", "d_winner"}
    assert document["sources"]["recordings"]["d_root"]["candidate"]["id"] == ROOT
    assert text["burned_lines"][:2] == ["root", "descendant"]
    assert (
        text["burned_lines"][-6:]
        == ["interior_fixed, t = 0 s"] * 2
        + ["interior_fixed, t = 10 s"] * 2
        + ["interior_fixed, t = 20 s"] * 2
    )
    stills = text["interior_stills"]
    assert stills["seconds_each"] == 3.0 and stills["frames_each"] == 75
    assert "no brightness, contrast or tone change" in stills["treatment"]
    assert [item["t_s"] for item in stills["items"]] == [0, 10, 20]
    recs = built["recs"]
    for item in stills["items"]:
        t = item["t_s"]
        for side, role in (("left", "d_root"), ("right", "d_winner")):
            entry = item[side]
            path = recs[role].directory / "evidence" / "frames" / f"interior_fixed_t{t}.png"
            assert entry["role"] == role and entry["caption"] == f"interior_fixed, t = {t} s"
            assert entry["file"]["path"] == str(path)
            assert entry["file"]["sha256"] == frames.file_sha256(path)
            assert entry["frames_json"]["sha256"] == frames.file_sha256(
                path.with_name("frames.json")
            )
            assert entry["camera"] == "interior_fixed" and entry["sim_time_s"] == float(t)


def test_stills_and_a_contact_sheet_are_written_for_each_clip(built):
    for key, extra in (("avd", 0), ("lineage", 4)):  # the lineage also has the card and 3 stills
        sheet = built[key]["contact_sheet"]
        assert sheet.name == "contact-sheet.png" and sheet.is_file()
        stills = built[key]["document"]["output"]["stills"]
        assert len(stills) == mpc.STILL_COUNT + extra
        with Image.open(sheet) as image:
            assert image.width == 1280
        with Image.open(stills[0]) as still:
            assert still.size == (1280, 720)


def test_every_output_and_every_intermediate_is_below_the_out_root(built):
    out_root = built["out_root"]
    for key, clip_id in (("avd", "pipe_a_vs_d"), ("lineage", "pipe_d_lineage")):
        for path in (built[key]["clip"], built[key]["provenance"], built[key]["contact_sheet"]):
            assert out_root in path.parents
        work = out_root / clip_id / "work"
        assert (work / "side-by-side.mp4").is_file()
        for seg in built[key]["document"]["segments"]:
            clip = seg.get("clip", seg.get("side_by_side"))
            assert out_root in Path(clip["path"]).parents  # the provenance points under out_root
    assert (out_root / "pipe_a_vs_d" / "work" / "captions.png").is_file()
    assert (out_root / "pipe_d_lineage" / "work" / "card.mp4").is_file()
    assert not (
        built["video_root"] / "raw" / "pipe_a_vs_d" / "work"
    ).exists()  # not in raw/ any more
    assert not (built["video_root"] / "raw" / "pipe_d_lineage" / "work").exists()


def test_a_rebuild_elsewhere_leaves_the_delivered_intermediates_alone(built, at_built_root):
    delivered = built["out_root"] / "pipe_a_vs_d" / "work" / "side-by-side.mp4"
    before = frames.file_sha256(delivered)
    scratch = at_built_root / "scratch"
    mpc.render_a_vs_d(
        built["recs"]["a_final"],
        built["recs"]["d_winner"],
        out_root=scratch,
        tool=built["tool"],
        manifest_entry={},
    )
    assert (scratch / "pipe_a_vs_d" / "work" / "side-by-side.mp4").is_file()
    assert frames.file_sha256(delivered) == before


def test_a_rebuild_reproduces_the_same_decoded_frames(built, at_built_root):
    first = built["avd"]["clip"]
    rebuilt = mpc.render_a_vs_d(
        built["recs"]["a_final"],
        built["recs"]["d_winner"],
        out_root=at_built_root / "rebuild",
        tool=built["tool"],
        manifest_entry={},
    )["clip"]
    result = cc.compare_videos(first, rebuilt)
    assert result["comparable"] is True and result["max_abs_diff"] == 0
    again = mpc.render_lineage(
        built["recs"]["d_root"],
        built["recs"]["d_winner"],
        out_root=at_built_root / "rebuild",
        tool=built["tool"],
        manifest_entry={},
    )["clip"]
    assert cc.compare_videos(built["lineage"]["clip"], again)["max_abs_diff"] == 0


def test_text_that_does_not_fit_stops_the_build_before_any_encode(built, at_built_root):
    a, d = built["recs"]["a_final"], built["recs"]["d_winner"]
    long_condition = replay_doc("a_final", record__run__condition="A" * 200)
    broken = mpc.Recording(
        a.role, a.directory, long_condition, a.frames_dir, a.frame_entries, a.frames_meta
    )
    out_root = at_built_root / "never"
    with pytest.raises(ValueError):
        mpc.render_a_vs_d(broken, d, out_root=out_root, tool=built["tool"], manifest_entry={})
    assert not (out_root / "pipe_a_vs_d.mp4").exists()
    assert not (out_root / "pipe_a_vs_d" / "work").exists()  # nothing was encoded either


# --- command line --------------------------------------------------------------------------


def test_plan_only_prints_the_burned_lines_and_writes_nothing(make_recording, video_root, capsys):
    dirs = {role: make_recording(role) for role in ("a_final", "d_winner", "d_root")}
    code = mpc.main(
        [
            "--plan-only",
            "--a-dir",
            str(dirs["a_final"]),
            "--d-winner-dir",
            str(dirs["d_winner"]),
            "--d-root-dir",
            str(dirs["d_root"]),
        ]
    )
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["pipe_a_vs_d"]["labels"] == ["A", "D"]
    assert printed["pipe_d_lineage"]["reason"] == REASON
    assert not (video_root / "clips").exists()


def test_a_single_clip_needs_only_its_own_recordings(make_recording, capsys):
    a, d = make_recording("a_final"), make_recording("d_winner")
    code = mpc.main(
        ["--plan-only", "--clip", "pipe_a_vs_d", "--a-dir", str(a), "--d-winner-dir", str(d)]
    )
    assert code == 0 and list(json.loads(capsys.readouterr().out)) == ["pipe_a_vs_d"]


def test_main_refuses_a_recording_that_did_not_match_and_builds_nothing(make_recording, video_root):
    bad = make_recording(
        "a_final", directory=video_root / "raw" / "bad", exit_code=3, h_matches=False
    )
    d = make_recording("d_winner", directory=video_root / "raw" / "dd")
    with pytest.raises(mpc.ReplayRefused, match="exit_code 3"):
        mpc.main(["--clip", "pipe_a_vs_d", "--a-dir", str(bad), "--d-winner-dir", str(d)])
    assert not (video_root / "clips").exists()


def test_main_refuses_an_out_root_outside_video_root_before_writing_anything(
    make_recording, video_root, tmp_path
):
    a, d = make_recording("a_final"), make_recording("d_winner")
    elsewhere = tmp_path / "elsewhere"
    with pytest.raises(ValueError, match="outside"):
        mpc.main(
            [
                "--clip",
                "pipe_a_vs_d",
                "--a-dir",
                str(a),
                "--d-winner-dir",
                str(d),
                "--out-root",
                str(elsewhere),
            ]
        )
    assert not elsewhere.exists()
    assert list(video_root.iterdir()) == []  # nothing under VIDEO_ROOT either
    with pytest.raises(ValueError, match="outside"):  # a ../ escape is the same
        mpc.main(
            [
                "--clip",
                "pipe_a_vs_d",
                "--a-dir",
                str(a),
                "--d-winner-dir",
                str(d),
                "--out-root",
                str(video_root / ".." / "escape"),
            ]
        )
    assert not (tmp_path / "escape").exists()


def test_main_builds_with_the_clones_own_commit_in_the_provenance(
    make_recording, video_root, tmp_path, monkeypatch
):
    pipe = git_repo(tmp_path / "pipe", "git@example.invalid:old/repo.git")
    monkeypatch.setattr(mpc, "PIPE_WORKTREE", pipe)
    commit = replay_common.run_git(pipe, "rev-parse", "HEAD")
    a = make_recording("a_final", directory=video_root / "raw" / "a", worktree__commit=commit)
    d = make_recording("d_winner", directory=video_root / "raw" / "d", worktree__commit=commit)
    assert mpc.main(["--clip", "pipe_a_vs_d", "--a-dir", str(a), "--d-winner-dir", str(d)]) == 0
    document = json.loads((video_root / "clips" / "pipe_a_vs_d.json").read_text(encoding="utf-8"))
    head = replay_common.run_git(Path(mpc.__file__).resolve().parents[1], "rev-parse", "HEAD")
    assert document["tool"]["commit"] == head
    assert document["tool"]["script"] == "video/make_pipe_clips.py"


def test_the_script_runs_as_a_module_and_says_what_it_is():
    done = subprocess.run(
        [sys.executable, "-m", "video.make_pipe_clips", "--help"],
        capture_output=True,
        text=True,
        check=False,
        cwd=Path(mpc.__file__).resolve().parents[1],
    )
    assert done.returncode == 0 and "--plan-only" in done.stdout
