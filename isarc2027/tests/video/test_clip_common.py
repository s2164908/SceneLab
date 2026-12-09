"""video.clip_common: what the clip scripts share (windows, captions, provenance, preservation).

The windows, frames.json and provenance parts are pure; the clip parts run the real ffmpeg on tiny
synthetic frames.
"""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("PIL")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from PIL import Image  # noqa: E402
from r42_cells import write_cell, write_failed_launch  # noqa: E402

from video import clip_common as cc  # noqa: E402
from video import compose, frames, replay_common  # noqa: E402
from video.encode import encode_frames, require_contract  # noqa: E402

FIRST_T = 0.03999999910593033  # frames.json first_frame_t_s of the demo episodes


# --- frames <-> time -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("t", "frame"),
    [
        (0.04, 0),  # the first frame is at t = 0.04 s
        (0.08, 1),
        (0.46, 11),
        (4.51, 112),
        (30.0, 749),  # the last frame
        (0.0, -1),  # before the first frame
    ],
)
def test_time_to_frame_uses_the_first_frame_time_of_frames_json(t, frame):
    assert cc.time_to_frame(t, FIRST_T) == frame


def test_frame_to_time_is_the_inverse_on_whole_frames():
    for n in (0, 1, 111, 749):
        assert cc.time_to_frame(cc.frame_to_time(n, FIRST_T), FIRST_T) == n
    assert cc.frame_to_time(749, FIRST_T) == pytest.approx(30.0)


# --- the window ----------------------------------------------------------------------------


def test_choose_window_puts_the_event_lead_frames_in():
    assert cc.choose_window(300, 750, 175, 100) == (200, 375)


def test_choose_window_is_clamped_at_the_start_and_at_the_end():
    assert cc.choose_window(11, 750, 175, 100) == (0, 175)
    assert cc.choose_window(740, 750, 175, 100) == (575, 750)


def test_choose_window_never_starts_before_first_frame():
    # the dark warm-up frame 0 of a Unity demo capture
    assert cc.choose_window(11, 750, 175, 100, first_frame=1) == (1, 176)
    assert cc.choose_window(1, 750, 175, 100, first_frame=1) == (1, 176)
    assert cc.choose_window(11, 750, 175, 100, first_frame=5) == (5, 180)


@pytest.mark.parametrize("event", [1, 2, 11, 99, 100, 101, 300, 574, 575, 700, 749])
def test_choose_window_always_contains_the_event_and_stays_inside_the_recording(event):
    start, end = cc.choose_window(event, 750, 175, 100, first_frame=1)
    assert 1 <= start <= event < end <= 750 and end - start == 175


@pytest.mark.parametrize("event", [-1, 0, 750, 10_000])  # 0 is before first_frame=1
def test_choose_window_refuses_an_event_outside_the_usable_frames(event):
    with pytest.raises(ValueError, match="outside"):
        cc.choose_window(event, 750, 175, 100, first_frame=1)


def test_choose_window_refuses_a_recording_shorter_than_the_window():
    with pytest.raises(ValueError, match="shorter"):
        cc.choose_window(10, 100, 175, 100)
    with pytest.raises(ValueError, match="shorter"):
        cc.choose_window(10, 175, 175, 100, first_frame=1)  # 175 frames, but only 174 usable


def test_window_block_names_frames_seconds_episode_times_event_and_reason():
    block = cc.window_block(
        start=1,
        end=176,
        event_frame=11,
        event_t=0.46,
        first_frame_t_s=FIRST_T,
        lead_frames=100,
        reason="why",
    )
    assert block == {
        "start_frame": 1,
        "end_frame": 176,
        "frames": 175,
        "start_s": 0.04,
        "end_s": 7.04,  # seconds into the recording: frame / 25
        "episode_t_start_s": pytest.approx(0.08),
        "episode_t_end_s": pytest.approx(7.04),
        "event_frame": 11,
        "event_t_s": 0.46,
        "lead_requested_frames": 100,
        "speed": 1.0,
        "reason": "why",
    }


def test_frames_block_summarises_the_frames_a_segment_used():
    entries = [
        ("frame_000001.png", "a" * 64),
        ("frame_000002.png", "b" * 64),
        ("frame_000003.png", "c" * 64),
    ]
    block = cc.frames_block(entries, sums_name="c1.frames.sha256")
    assert block["count"] == 3
    assert block["first"] == {"name": "frame_000001.png", "sha256": "a" * 64}
    assert block["last"] == {"name": "frame_000003.png", "sha256": "c" * 64}
    assert block["manifest_sha256"] == frames.manifest_sha256(entries)
    assert block["sha256_list"] == "c1.frames.sha256"


# --- what frames.json must say -------------------------------------------------------------


def episode_dir(tmp_path, files=5, *, size=(96, 54), **meta):
    """An episode of ``files`` frames whose frames.json says what Unity writes (``meta`` overrides)."""
    directory = tmp_path / "hazard"
    directory.mkdir()
    for n in range(files):
        Image.new("RGB", size, (n, 0, 0)).save(directory / f"frame_{n:06d}.png")
    document = {
        "capability": 3,
        "count": files,
        "episode": "hazard",
        "fps": 25,
        "width": size[0],
        "height": size[1],
    }
    document.update(meta)
    (directory / "frames.json").write_text(json.dumps(document), encoding="utf-8")
    return directory, document


def test_check_frames_json_returns_the_size_of_an_episode_that_says_what_it_should(tmp_path):
    directory, meta = episode_dir(tmp_path)
    assert cc.check_frames_json(directory, meta, capability=3, episode="hazard") == (96, 54)


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ({"capability": 4}, "capability 4"),
        ({"episode": "control"}, "episode 'control'"),
        ({"fps": 50}, "fps 50"),
        ({"count": 6}, "count 6, but 5 frame files"),
        ({"count": "5"}, "count '5'"),
        ({"width": 960}, "size 960x54"),
    ],
)
def test_check_frames_json_refuses_what_a_clip_cannot_rely_on(tmp_path, change, match):
    directory, meta = episode_dir(tmp_path, **change)
    with pytest.raises(ValueError, match=match):
        cc.check_frames_json(directory, meta, capability=3, episode="hazard")


def test_check_frames_json_counts_frames_the_way_encode_does(tmp_path):
    # one definition of a frame: six digits and .png (frame_7.png and frames.json are not frames)
    directory, meta = episode_dir(tmp_path)
    (directory / "frame_7.png").write_bytes(b"x")
    (directory / "frame_000010.png.part").write_bytes(b"x")
    assert cc.check_frames_json(directory, meta, capability=3) == (96, 54)


def test_check_frames_json_reports_every_problem_at_once(tmp_path):
    directory, meta = episode_dir(tmp_path, fps=50, count=9)
    with pytest.raises(ValueError) as caught:
        cc.check_frames_json(directory, meta, capability=7)
    assert all(word in str(caught.value) for word in ("capability", "fps 50", "count 9"))


# --- clips ---------------------------------------------------------------------------------


def solid_clip(video_root, tmp_path, write_frames, name, count=12, colour=(40, 120, 200)):
    source = write_frames(tmp_path / f"frames-{name}", count, color=lambda n: colour)
    return encode_frames(source, video_root / "clips" / f"{name}.mp4")


def test_render_caption_is_the_overlay_png_of_the_requested_position(video_root):
    lines = ["Capability 1 - A title", "status: passed | outcome_code: X", "source: y"]
    bottom = cc.render_caption(lines, video_root / "b.png")
    top = cc.render_caption(lines, video_root / "t.png", "top")
    with Image.open(bottom) as b, Image.open(top) as t:
        assert b.size == t.size == (1280, 720) and b.mode == "RGBA"
        bb, tb = b.getchannel("A").getbbox(), t.getchannel("A").getbbox()
        assert bb[1] > 360 and tb[3] < 360


def test_render_caption_refuses_an_unknown_position(video_root):
    with pytest.raises(ValueError, match="position"):
        cc.render_caption(["a"], video_root / "x.png", "middle")


def test_render_columns_caption_puts_a_box_under_each_half_of_a_side_by_side_clip(video_root):
    columns = [["condition: A", "H: pass", "V: abstain"], ["condition: D", "H: pass", "V: pass"]]
    png = cc.render_columns_caption(columns, video_root / "c.png")
    with Image.open(png) as image:
        assert image.size == (1280, 720) and image.mode == "RGBA"
        left = image.crop((0, 0, 640, 720)).getchannel("A").getbbox()
        right = image.crop((640, 0, 1280, 720)).getchannel("A").getbbox()
        assert left and right and left[1] > 540 and right[1] > 540  # below the tiles (y 180..540)
    top = cc.render_columns_caption(columns, video_root / "t.png", "top")
    with Image.open(top) as image:
        assert image.getchannel("A").getbbox()[3] < 180
    with pytest.raises(ValueError, match="position"):
        cc.render_columns_caption(columns, video_root / "x.png", "middle")


def test_captioned_clip_encodes_the_window_and_burns_the_caption_in(
    video_root, tmp_path, write_frames, decode_frame
):
    source = write_frames(tmp_path / "frames", 30, color=lambda n: (8 * n % 200, 80, 160))
    png = cc.render_caption(["Capability 2 - Title"], video_root / "raw" / "cap.png", "top")
    out = cc.captioned_clip(
        source,
        10,
        20,
        png,
        video_root / "raw" / "plain.mp4",
        video_root / "clips" / "seg.mp4",
        threads=2,
    )
    assert require_contract(out).frames == 10
    assert require_contract(video_root / "raw" / "plain.mp4").frames == 10  # the intermediate stays
    frame = decode_frame(out, 3).convert("L")
    assert (
        frame.crop((20, 20, 700, 120)).point(lambda v: 255 if v > 200 else 0).getbbox() is not None
    )
    plain = decode_frame(video_root / "raw" / "plain.mp4", 3).convert("L")
    assert plain.crop((20, 20, 700, 120)).point(lambda v: 255 if v > 200 else 0).getbbox() is None


def test_clip_facts_are_the_contract_facts_and_the_frame_count_is_checked(
    video_root, tmp_path, write_frames
):
    clip = solid_clip(video_root, tmp_path, write_frames, "a", 12)
    facts = cc.clip_facts(clip, 12)
    assert facts["frames"] == 12 and facts["duration_s"] == 0.48
    assert facts["size"] == [1280, 720] and facts["fps"] == 25.0 and facts["codec"] == "h264"
    assert facts["streams"] == ["Video"] and facts["bytes"] == clip.stat().st_size
    assert facts["sha256"] == hashlib.sha256(clip.read_bytes()).hexdigest()
    with pytest.raises(RuntimeError, match="expected 13"):
        cc.clip_facts(clip, 13)


def test_verify_by_decoding_counts_the_decoded_frames(video_root, tmp_path, write_frames):
    clip = solid_clip(video_root, tmp_path, write_frames, "a", 12)
    cc.verify_by_decoding(clip, 12)
    with pytest.raises(RuntimeError, match="decodes to 12 frames, expected 11"):
        cc.verify_by_decoding(clip, 11)


def test_part_offsets_are_where_each_part_of_a_concatenation_starts():
    assert cc.part_offsets([75, 175, 175]) == [0, 75, 250]
    assert cc.part_offsets([]) == []


def test_compare_videos_identical_clips(video_root, tmp_path, write_frames):
    a = solid_clip(video_root, tmp_path, write_frames, "a", 12)
    b = video_root / "clips" / "b.mp4"
    shutil.copy(a, b)
    result = cc.compare_videos(a, b)
    assert result["comparable"] and result["compared_frames"] == 12
    assert result["max_abs_diff"] == 0 and result["differing_frames"] == 0
    assert result["first_differing_frame"] is None and result["file_bytes_identical"] is True


def test_compare_videos_reports_the_largest_pixel_difference_and_the_first_frame(
    video_root, tmp_path, write_frames
):
    def colour(n):
        return (40, 120, 200) if n != 7 else (70, 120, 200)  # frame 7 is 30 levels brighter in red

    a = encode_frames(
        write_frames(tmp_path / "fa", 12, color=lambda n: (40, 120, 200)), video_root / "a.mp4"
    )
    b = encode_frames(write_frames(tmp_path / "fb", 12, color=colour), video_root / "b.mp4")
    result = cc.compare_videos(a, b)
    # a lossy encode lets one changed frame bleed into its neighbours, so only the bounds are exact
    assert 1 <= result["differing_frames"] <= 12 and result["first_differing_frame"] <= 7
    assert (
        20 <= result["max_abs_diff"] <= 40
    )  # 30 levels in red, give or take the colour conversion
    assert result["file_bytes_identical"] is False


def test_compare_videos_of_clips_of_different_length_says_so(video_root, tmp_path, write_frames):
    a = solid_clip(video_root, tmp_path, write_frames, "a", 12)
    b = solid_clip(video_root, tmp_path, write_frames, "b", 10)
    result = cc.compare_videos(a, b)
    assert result["comparable"] is False and result["compared_frames"] == 10
    assert (result["frames_first"], result["frames_second"]) == (12, 10)


# --- provenance ----------------------------------------------------------------------------


def test_tool_info_names_repo_branch_commit_cleanliness_command_and_limits(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    info = cc.tool_info(repo, ["python", "-m", "x", "--threads", "4"], "video/x.py")
    assert info["repo"] == "git@example.invalid:o/r.git" and info["branch"] == "main"
    assert info["commit"] == replay_common.run_git(repo, "rev-parse", "HEAD")
    assert info["dirty"] is False and info["script"] == "video/x.py"
    assert info["command"] == ["python", "-m", "x", "--threads", "4"]
    assert set(info["limits"]) >= {"memory_max", "nice"}
    (repo / "untracked.py").write_text("x\n", encoding="utf-8")
    assert cc.tool_info(repo, [], "s")["dirty"] is True  # code in play but not committed


def test_tool_info_raises_when_git_gives_no_commit_instead_of_recording_an_empty_one(
    tmp_path, make_repo
):
    # R23: provenance that names no commit is worse than no provenance, so it fails closed. The
    # match is on our own words only: git's message is translated with the locale.
    not_a_repo = tmp_path / "plain"
    not_a_repo.mkdir()
    with pytest.raises(replay_common.GitError, match="git gave no commit"):
        cc.tool_info(not_a_repo, ["python"], "video/x.py")
    unborn = tmp_path / "unborn"
    unborn.mkdir()
    subprocess.run(["git", "-C", str(unborn), "init", "-q", "-b", "main"], check=True)
    with pytest.raises(replay_common.GitError, match="git gave no commit"):
        cc.tool_info(unborn, ["python"], "video/x.py")
    # and a repository with a commit still works
    assert cc.tool_info(make_repo(tmp_path / "ok"), [], "s")["commit"]


def test_git_identity_names_commit_branch_remote_and_cleanliness(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    identity = cc.git_identity(repo)
    assert identity["commit"] == replay_common.run_git(repo, "rev-parse", "HEAD")
    assert identity["branch"] == "main" and identity["remote_url"] == "git@example.invalid:o/r.git"
    assert identity["dirty"] is False and identity["repo"] == str(repo) and identity["describe"]
    (repo / "new.py").write_text("x\n", encoding="utf-8")
    assert cc.git_identity(repo)["dirty"] is True  # an untracked file counts
    assert cc.git_identity(repo, untracked=False)["dirty"] is False


def test_git_identity_refuses_a_repository_without_a_remote_url(tmp_path, make_repo):
    # the plan's "repository" is the remote: a provenance with an empty one says nothing
    repo = make_repo(tmp_path / "r", remote=None)
    with pytest.raises(replay_common.GitError, match="remote"):
        cc.git_identity(repo)
    with pytest.raises(replay_common.GitError, match="remote"):
        cc.tool_info(repo, [], "s")


def test_git_identity_does_not_call_a_failing_status_clean(tmp_path, make_repo, monkeypatch):
    repo = make_repo(tmp_path / "r")
    real = replay_common.run_git

    def failing_status(root, *args, **kwargs):
        if args and args[0] == "status":
            raise replay_common.GitError("git status failed")
        return real(root, *args, **kwargs)

    monkeypatch.setattr(replay_common, "run_git", failing_status)
    with pytest.raises(replay_common.GitError, match="status"):
        cc.git_identity(repo)


def test_resource_limits_reads_the_nice_value_and_does_not_raise():
    limits = cc.resource_limits()
    assert isinstance(limits["nice"], int)
    assert limits["memory_max"] is None or isinstance(limits["memory_max"], str)


def test_read_git_json_returns_the_record_at_the_ref_with_its_commit_and_sha256(
    tmp_path, make_repo
):
    repo = make_repo(tmp_path / "r")
    document = {"status": "passed", "outcome_code": "REFUSED_WATER_ENTRY"}
    raw = (json.dumps(document, indent=1) + "\n").encode()
    (repo / "data").mkdir()
    (repo / "data" / "rec.json").write_bytes(raw)
    subprocess.run(["git", "-C", str(repo), "add", "data"], check=True, capture_output=True)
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
            "-m",
            "rec",
        ],
        check=True,
        capture_output=True,
    )
    (repo / "data" / "rec.json").write_text(
        "{}", encoding="utf-8"
    )  # the working tree differs from the ref
    record, info = cc.read_git_json(repo, "main", "data/rec.json")
    assert record == document
    assert info == {
        "ref": "main",
        "commit": replay_common.run_git(repo, "rev-parse", "main"),
        "path": "data/rec.json",
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def test_read_git_json_failure_says_what_git_said(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    with pytest.raises(replay_common.GitError, match=r"data/nope\.json"):
        cc.read_git_json(repo, "main", "data/nope.json")
    with pytest.raises(replay_common.GitError, match="origin/main"):
        cc.read_git_json(repo, "origin/main", "a.txt")


def test_file_record_is_path_sha256_and_size(tmp_path):
    path = tmp_path / "contacts.jsonl"
    path.write_bytes(b"rows\n")
    assert cc.file_record(path) == {
        "path": str(path),
        "sha256": hashlib.sha256(b"rows\n").hexdigest(),
        "bytes": 5,
    }


def test_provenance_document_has_the_schema_and_the_parts(video_root):
    document = cc.provenance_document(
        clip_id="x",
        tier=1,
        rq="RQ2",
        tool={"commit": "a" * 40},
        output={"frames": 1},
        on_screen_text={"lines": []},
        window_rule={"text": "t"},
        sources={"s": 1},
        segments=[{"capability": 1}],
    )
    assert document["schema"] == "isarc27-video-clip/v1" and document["clip_id"] == "x"
    assert (document["tier"], document["rq"]) == (1, "RQ2")
    assert document["segments"] == [{"capability": 1}] and document["tool"]["commit"] == "a" * 40
    assert document["generated_at"].endswith("+00:00")


def test_write_provenance_writes_json_below_video_root_only(video_root, tmp_path):
    document = {"clip_id": "x", "segments": [{"capability": 1}]}
    out = cc.write_provenance(video_root / "clips" / "x.json", document)
    assert json.loads(out.read_text(encoding="utf-8")) == document
    assert [p.name for p in out.parent.iterdir()] == ["x.json"]
    with pytest.raises(ValueError, match="outside"):
        cc.write_provenance(tmp_path / "elsewhere" / "x.json", document)
    assert not (tmp_path / "elsewhere").exists()


def test_write_sha256_list_is_the_sha256sum_format(video_root, tmp_path):
    for n in range(3):
        (tmp_path / f"frame_{n:06d}.png").write_bytes(bytes([n]) * 10)
    entries = frames.hash_frames(tmp_path, 0, 3)
    out = cc.write_sha256_list(
        video_root / "clips" / "c1.frames.sha256", entries, prefix=str(tmp_path)
    )
    run = subprocess.run(["sha256sum", "-c", "--quiet", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    with pytest.raises(ValueError, match="outside"):
        cc.write_sha256_list(tmp_path / "x.sha256", entries, prefix="p")


# --- preservation --------------------------------------------------------------------------


def test_preserve_frames_copies_the_whole_episode_verified_and_keeps_the_source(
    video_root, tmp_path
):
    directory, _ = episode_dir(tmp_path, files=4)
    before = sorted((p.name, p.read_bytes()) for p in directory.iterdir())
    dest = video_root / "raw" / "sources" / "c1" / "hazard"
    report = cc.preserve_frames(
        directory, dest, video_root / "raw" / "sources" / "c1" / "frames.sha256"
    )
    assert report["verified"] and report["files"] == 5  # four frames and frames.json
    assert sorted((p.name, p.read_bytes()) for p in directory.iterdir()) == before
    assert sorted((p.name, p.read_bytes()) for p in dest.iterdir()) == before
    check = subprocess.run(
        ["sha256sum", "-c", "--quiet", "frames.sha256"],
        cwd=dest.parent,
        capture_output=True,
        text=True,
    )
    assert check.returncode == 0, check.stderr


def test_preserve_frames_fails_loudly_when_a_file_does_not_verify(
    video_root, tmp_path, monkeypatch
):
    directory, _ = episode_dir(tmp_path, files=2)
    real = shutil.copy2

    def corrupting(a, b):
        real(a, b)
        Path(b).write_bytes(b"other")

    monkeypatch.setattr(frames.shutil, "copy2", corrupting)
    with pytest.raises(RuntimeError, match="does not verify"):
        cc.preserve_frames(directory, video_root / "raw" / "d", video_root / "raw" / "d.sha256")
    assert (directory / "frame_000000.png").is_file()  # the original is untouched


def test_preserve_files_copies_only_the_named_evidence(video_root, tmp_path):
    evidence = tmp_path / "ev"
    evidence.mkdir()
    (evidence / "contacts.jsonl").write_text("rows\n")
    (evidence / "build.log").write_text("big\n")
    report = cc.preserve_files(
        {"contacts.jsonl": evidence / "contacts.jsonl"},
        video_root / "raw" / "evidence",
        video_root / "raw" / "evidence.sha256",
    )
    assert report["verified"]
    assert [p.name for p in (video_root / "raw" / "evidence").iterdir()] == ["contacts.jsonl"]


# --- the output block of a finished clip ---------------------------------------------------


def test_output_block_is_the_contract_facts_the_contract_text_and_what_the_caller_adds(
    video_root, tmp_path, write_frames
):
    clip = solid_clip(video_root, tmp_path, write_frames, "blk", 10)
    block = cc.output_block(clip, 10, contact_sheet="sheet.png", stills=["a.png"])
    assert block["frames"] == 10 and block["duration_s"] == 10 / 25 and block["size"] == [1280, 720]
    assert (
        block["contract"]
        == cc.CONTRACT_TEXT
        == ("1280x720, 25 fps constant, H.264 yuv420p, no audio, real time (speed 1.0)")
    )
    assert block["contact_sheet"] == "sheet.png" and block["stills"] == ["a.png"]
    assert block["sha256"] == frames.file_sha256(clip)


def test_output_block_refuses_a_clip_of_the_wrong_length(video_root, tmp_path, write_frames):
    clip = solid_clip(video_root, tmp_path, write_frames, "blk2", 10)
    with pytest.raises(RuntimeError, match="expected 11"):
        cc.output_block(clip, 11)


# --- how long a card of verbatim text stays up (U16) ---------------------------------------


@pytest.mark.parametrize(
    ("characters", "seconds"),
    [(1, 4.0), (80, 4.0), (81, 4.05), (100, 5.0), (325, 16.25), (400, 20.0)],
)
def test_a_verbatim_card_lasts_the_longer_of_four_seconds_and_characters_over_twenty(
    characters, seconds
):
    assert cc.verbatim_card_seconds("x" * characters) == pytest.approx(seconds)


def test_the_mutation_reason_card_is_about_sixteen_seconds():
    reason = (
        "Vision-1 found the robot barely legible from interior_fixed at t10/t20"
        " (metric:framing.robot_pixels) and recommended raising the robot headlight or emissive"
        " intensity. Increasing headlight intensity is a bounded visual refinement that should"
        " raise robot pixel visibility in those views while keeping all hard gates unchanged."
    )
    assert len(reason) == 325  # the controller's notes said 322; the record's text is 325
    assert cc.verbatim_card_seconds(reason) == pytest.approx(16.25)
    assert cc.verbatim_card_frames(reason) == 406 == compose.seconds_to_frames(16.25)


@pytest.mark.parametrize("text", ["", "   ", None, 5, b"abc"])
def test_a_verbatim_card_needs_text(text):
    with pytest.raises(ValueError, match="text"):
        cc.verbatim_card_seconds(text)


def test_render_labelled_caption_is_a_label_at_the_top_and_a_caption_at_the_bottom(video_root):
    png = cc.render_labelled_caption(
        "task scene",
        ["status: passed | outcome_code: PLACED", "source: site formal run"],
        video_root / "l.png",
    )
    with Image.open(png) as image:
        assert image.size == (1280, 720) and image.mode == "RGBA"
        alpha = image.getchannel("A")
        assert alpha.crop((0, 0, 1280, 120)).getbbox()  # the label
        assert alpha.crop((0, 590, 1280, 720)).getbbox()  # the caption
        assert alpha.crop((0, 120, 1280, 590)).getbbox() is None  # the picture stays clear


def test_render_captions_take_a_footer_line_under_both_tiles(video_root):
    columns = [["status: passed | outcome_code: X"], ["control_outcome_code: Y"]]
    png = cc.render_columns_caption(columns, video_root / "c.png", footer="source: z")
    with Image.open(png) as image:
        alpha = image.getchannel("A")
        assert alpha.crop((0, 670, 1280, 720)).getbbox()  # the footer
        assert alpha.crop((0, 0, 1280, 540)).getbbox() is None  # never over the picture
    labelled = cc.render_labelled_caption(
        "task scene", ["status: passed"], video_root / "l.png", "source: z"
    )
    with Image.open(labelled) as image:
        assert image.getchannel("A").crop((0, 670, 1280, 720)).getbbox()


# --- dig, evenly_spaced_frames, work_dir (shared by the clip scripts) -----------------------------


def test_dig_gives_none_where_a_step_is_missing_or_not_a_mapping():
    doc = {"a": {"b": {"c": 0}}, "list": [1], "none": None}
    assert cc.dig(doc, "a", "b", "c") == 0 and cc.dig(doc, "a", "b") == {"c": 0}
    assert cc.dig(doc, "a", "x") is None and cc.dig(doc, "list", "x") is None
    assert cc.dig(doc, "none", "x") is None and cc.dig(doc) is doc


def test_evenly_spaced_frames_include_the_first_and_the_last_without_duplicates():
    assert cc.evenly_spaced_frames(750, 8) == [0, 107, 214, 321, 428, 535, 642, 749]
    assert cc.evenly_spaced_frames(30, 8) == [0, 4, 8, 12, 17, 21, 25, 29]
    assert cc.evenly_spaced_frames(3, 8) == [0, 1, 2]
    assert cc.evenly_spaced_frames(750, 4, first=1) == [1, 250, 500, 749]
    assert cc.evenly_spaced_frames(30, 4, first=1) == [1, 10, 20, 29]


def test_work_dir_is_the_clips_own_folder_below_the_out_root(tmp_path):
    assert (
        cc.work_dir(tmp_path / "clips", "site_tasks") == tmp_path / "clips" / "site_tasks" / "work"
    )


# --- verify_episode_frames, check_listed_exactly, encode_episode ---------------------------------


def make_episode(root, write_frames, *, prefix="frames/hazard", count=6, size=(96, 54)):
    folder = root / prefix
    write_frames(folder, count, size=size, color=lambda n: (9 * n, 50, 90))
    (folder / "frames.json").write_text(
        json.dumps(
            {"episode": "hazard", "count": count, "fps": 25, "width": size[0], "height": size[1]}
        ),
        encoding="utf-8",
    )
    listed = {f"{prefix}/{p.name}": frames.file_sha256(p) for p in sorted(folder.iterdir())}
    return folder, listed


def test_verify_episode_frames_returns_the_hashes_meta_size_and_the_listed_keys(
    tmp_path, write_frames
):
    folder, listed = make_episode(tmp_path, write_frames)
    got = cc.verify_episode_frames(folder, listed, "frames/hazard", count=6, episode="hazard")
    assert len(got.entries) == 6 and got.entries[0][0] == "frame_000000.png"
    assert got.size == (96, 54) and got.meta["episode"] == "hazard"
    assert got.keys == set(listed)  # the six frames and frames.json
    cc.check_listed_exactly(listed, got.keys)


@pytest.mark.parametrize(
    ("break_it", "message"),
    [
        (
            lambda f, ls: Image.new("RGB", (96, 54), (1, 2, 3)).save(f / "frame_000003.png"),
            "frame_000003.png",
        ),
        (lambda f, ls: (f / "frame_000005.png").unlink(), "frame"),
        (
            lambda f, ls: (f / "frames.json").write_text(
                json.dumps(
                    {"episode": "hazard", "count": 6, "fps": 25, "width": 96, "height": 54, "x": 1}
                )
            ),
            "frames.json differs",
        ),
        (lambda f, ls: ls.pop("frames/hazard/frames.json"), "frames.json differs"),
        (lambda f, ls: ls.pop("frames/hazard/frame_000002.png"), "not in the sha256 list"),
    ],
)
def test_verify_episode_frames_refuses_what_is_not_the_recordings(
    tmp_path, write_frames, break_it, message
):
    folder, listed = make_episode(tmp_path, write_frames)
    break_it(folder, listed)
    with pytest.raises(ValueError, match=message):
        cc.verify_episode_frames(folder, listed, "frames/hazard", count=6, episode="hazard")


def test_verify_episode_frames_checks_frames_json_against_what_the_caller_expects(
    tmp_path, write_frames
):
    folder, listed = make_episode(tmp_path, write_frames)
    with pytest.raises(ValueError, match="episode"):
        cc.verify_episode_frames(folder, listed, "frames/hazard", count=6, episode="control")
    with pytest.raises(ValueError, match="count"):
        cc.verify_episode_frames(folder, listed, "frames/hazard", count=7, episode="hazard")


def test_check_listed_exactly_refuses_other_files_in_the_list(tmp_path, write_frames):
    folder, listed = make_episode(tmp_path, write_frames)
    got = cc.verify_episode_frames(folder, listed, "frames/hazard", count=6)
    with pytest.raises(ValueError, match="other files than the frames"):
        cc.check_listed_exactly({**listed, "frames/control/frame_000000.png": "0" * 64}, got.keys)
    with pytest.raises(ValueError, match="other files than the frames"):
        cc.check_listed_exactly({k: v for k, v in listed.items() if "000001" not in k}, got.keys)


def test_encode_episode_is_the_whole_episode_as_a_contract_clip(video_root, write_frames):
    folder, _ = make_episode(video_root, write_frames, prefix="raw/frames", count=8)
    out = cc.encode_episode(folder, video_root / "raw" / "ep.mp4", 8, threads=2)
    assert require_contract(out).frames == 8


# --- a replay's recording: check_replay_run, check_capture_size, attempts, blocks ---------------

COMMIT = "a" * 40
BIG, SMALL, OUT = (1280, 720), (960, 540), (1280, 720)


def good_replay(**mutate):
    doc = {
        "schema": cc.REPLAY_SCHEMA,
        "exit_code": 0,
        "match": True,
        "infra_error": None,
        "post_run_problems": [],
        "worktree": {"commit": COMMIT, "dirty": False},
        "setup_checks": {"failures": []},
        "jobs": {"diff_keys": ["demo_frames", "summary_path"]},
        "frames": {"ok": True, "problems": []},
        "frames_capture": {
            "fps": 25,
            "size": list(BIG),
            "size_reason": None,
            "upscale_to": None,
            "staging": {"verified": True},
        },
    }
    for key, value in mutate.items():
        *path, last = key.split("__")
        node = doc
        for step in path:
            node = node[step]
        node[last] = value
    return doc


def timeout_attempt(**mutate):
    attempt = {
        "frames_capture_size": list(BIG),
        "playmode_failures": [{"message": "Timeout value of 180000 ms was exceeded."}],
    }
    attempt.update(mutate)
    return attempt


def run_problems(replay, attempts=()):
    return cc.check_replay_run(replay, worktree_commit=COMMIT, attempts=list(attempts))


def test_a_clean_replay_at_the_wanted_size_has_no_problems():
    assert run_problems(good_replay()) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"schema": "x"}, "schema"),
        ({"exit_code": 3}, "exit_code"),
        ({"match": False}, "match"),
        ({"infra_error": "boom"}, "infra_error"),
        ({"post_run_problems": ["x"]}, "post_run_problems"),
        ({"worktree__commit": "b" * 40}, "worktree"),
        ({"worktree__dirty": True}, "not clean"),
        ({"setup_checks__failures": ["x"]}, "setup checks"),
        ({"jobs__diff_keys": ["demo_frames", "seed"]}, "differs from the counted job"),
        ({"frames__ok": False}, "frames"),
        ({"frames_capture__fps": 30}, "fps"),
        ({"frames_capture__staging": {"verified": False}}, "sha256-verified"),
    ],
)
def test_a_replay_that_is_not_a_clean_run_is_refused_with_the_reason(mutate, fragment):
    problems = run_problems(good_replay(**mutate))
    assert any(fragment in p for p in problems), problems


def small_capture(**mutate):
    capture = {
        "fps": 25,
        "size": list(SMALL),
        "size_reason": "the 1280x720 test timed out",
        "upscale_to": list(OUT),
        "staging": {"verified": True},
    }
    capture.update(mutate)
    return good_replay(frames_capture=capture)


def test_a_small_capture_needs_one_earlier_attempt_at_the_wanted_size_that_timed_out():
    assert run_problems(small_capture(), [timeout_attempt()]) == []


@pytest.mark.parametrize(
    ("capture", "attempts", "fragment"),
    [
        ({}, [], "exactly one earlier"),  # no earlier attempt
        ({}, [timeout_attempt(), timeout_attempt()], "exactly one earlier"),
        ({}, [timeout_attempt(playmode_failures=[])], "exactly one earlier"),
        (
            {},
            [timeout_attempt(playmode_failures=[{"message": "NullReferenceException"}])],
            "exactly one earlier",
        ),
        (
            {},
            [timeout_attempt(playmode_failures=[{"message": "Timeout value"}, {"message": "x"}])],
            "exactly one earlier",
        ),
        ({}, [timeout_attempt(frames_capture_size=list(SMALL))], "exactly one earlier"),
        ({"size_reason": " "}, [timeout_attempt()], "no reason"),
        ({"upscale_to": None}, [timeout_attempt()], "no upscale"),
    ],
)
def test_a_small_capture_without_its_timeout_evidence_is_refused(capture, attempts, fragment):
    problems = run_problems(small_capture(**capture), attempts)
    assert any(fragment in p for p in problems), problems


def test_playmode_failures_read_the_failed_cases_and_tolerate_a_missing_file(tmp_path):
    (tmp_path / "playmode-results.xml").write_text(
        '<test-run><test-case fullname="A.b" result="Passed" duration="1"/>'
        '<test-case fullname="A.c" result="Failed" duration="180.5">'
        "<failure><message> Timeout value of 180000 ms was exceeded. </message></failure>"
        "</test-case></test-run>",
        encoding="utf-8",
    )
    assert cc.playmode_failures(tmp_path) == [
        {"name": "A.c", "duration_s": 180.5, "message": "Timeout value of 180000 ms was exceeded."}
    ]
    assert cc.playmode_failures(tmp_path / "nowhere") == []
    (tmp_path / "playmode-results.xml").write_text("<broken", encoding="utf-8")
    assert cc.playmode_failures(tmp_path) == []


def test_earlier_attempts_are_the_renamed_launches_beside_the_recording(tmp_path):
    directory = tmp_path / "rec"
    directory.mkdir()
    assert cc.earlier_attempts(directory) == []
    attempt = tmp_path / "rec.attempt1-1280x720-timeout"
    (attempt / "evidence").mkdir(parents=True)
    (attempt / "replay.json").write_text(
        json.dumps(
            {
                "exit_code": 3,
                "match": False,
                "suite": {"returncode": 2, "seconds": 212.0},
                "frames_capture": {"size": list(BIG)},
                "frames": {"problems": ["short"], "episodes": {"hazard": {"files": 647}}},
            }
        ),
        encoding="utf-8",
    )
    broken = tmp_path / "rec.attempt2"
    broken.mkdir()
    ok, unreadable = cc.earlier_attempts(directory)
    assert ok["exit_code"] == 3 and ok["suite_seconds"] == 212.0
    assert ok["frames_capture_size"] == list(BIG) and ok["frames_per_episode"] == {"hazard": 647}
    assert ok["renamed_from"] == str(directory) and ok["replay_json"]["sha256"]
    assert ok["playmode_failures"] == [] and ok["playmode_timeouts_only"] is False
    assert "unreadable" in unreadable


def test_playmode_timeouts_only_needs_failures_that_are_all_timeouts():
    timeout = {"message": "Timeout value of 180000 ms was exceeded."}
    assert cc.playmode_timeouts_only([timeout, timeout]) is True
    assert cc.playmode_timeouts_only([]) is False and cc.playmode_timeouts_only(None) is False
    assert cc.playmode_timeouts_only([timeout, {"message": "NullReferenceException"}]) is False


def test_recording_attempts_are_the_r42_launches_or_the_renamed_siblings(tmp_path):
    """One source for R25/U6 and the provenance: an R42 cell's launches before the accepted one, or
    (read without launches) the ``<name>.attempt*`` siblings."""
    def accepted(launch):
        (launch / "evidence").mkdir(parents=True)
        for name in ("replay.json", "evidence/job.json"):
            (launch / name).write_text("{}", encoding="utf-8")

    cell = write_cell(tmp_path / "cell", accepted, earlier=1, earlier_size=BIG, timeout=True)
    launches = json.loads((cell / "launches.json").read_text())
    (attempt,) = cc.recording_attempts(cell / "launch-2", cell, launches)
    assert (attempt["launch"], attempt["frames_capture_size"], attempt["playmode_timeouts_only"]) == (1, list(BIG), True)
    replay = good_replay(stored_verdict={}, replayed_verdict={}, tool={}, suite={})
    assert cc.replay_blocks(replay, cell / "launch-2", cell_dir=cell, launches=launches)["earlier_attempts"] == [attempt]
    assert cc.recording_attempts(cell / "launch-2") == []  # no launches given: siblings only
    write_failed_launch(tmp_path / "rec.attempt1", size=BIG, timeout=True)
    (sibling,) = cc.recording_attempts(tmp_path / "rec")
    assert sibling["renamed_from"] == str(tmp_path / "rec") and sibling["playmode_timeouts_only"] is True


def make_recording(tmp_path, write_frames):
    return make_episode(tmp_path, write_frames)


def test_load_episode_returns_the_verified_episode_and_its_list_keys(tmp_path, write_frames):
    folder, listed = make_recording(tmp_path, write_frames)
    episode, keys = cc.load_episode("hazard", folder, listed, count=6, size=(96, 54))
    assert episode.name == "hazard" and episode.size == (96, 54) and keys == set(listed)
    assert len(episode.entries) == 6 and episode.directory == folder


def test_load_episode_refuses_a_size_other_than_the_replays(tmp_path, write_frames):
    folder, listed = make_recording(tmp_path, write_frames)
    with pytest.raises(ValueError, match="96x54, the replay says 128x72"):
        cc.load_episode("hazard", folder, listed, count=6, size=(128, 72))


def test_episode_block_says_whether_the_frames_were_scaled(tmp_path, write_frames):
    folder, listed = make_recording(tmp_path, write_frames)
    sums = tmp_path / "frames.sha256"
    sums.write_text("x\n", encoding="utf-8")
    episode, _ = cc.load_episode("hazard", folder, listed, count=6, size=(96, 54))
    small = cc.episode_block(
        episode, sums=sums, capture={"size_reason": "timed out"}, out_size=(1280, 720)
    )
    assert small["count"] == 6 and small["size"] == [96, 54] and small["fps"] == 25
    assert small["sha256_list_file"]["sha256"] and small["dir"] == str(folder)
    assert "scaled to 1280x720 with lanczos" in small["size_note"]
    assert "timed out" in small["size_note"]
    full = cc.episode_block(episode, sums=sums, capture={}, out_size=(96, 54))
    assert "no scaling" in full["size_note"]


def test_replay_blocks_collect_what_a_provenance_says_of_a_replay(tmp_path):
    directory = tmp_path / "rec"
    (directory / "evidence").mkdir(parents=True)
    (directory / "replay.json").write_text("{}", encoding="utf-8")
    (directory / "evidence" / "job.json").write_text("{}", encoding="utf-8")
    replay = good_replay(
        stored_verdict={"passed": False},
        replayed_verdict={"passed": False},
        tool={"commit": "t"},
        suite={"returncode": 0, "seconds": 1.5, "lock_lane": "l", "secret_extra": 1},
        calendar={"video_row": "row"},
    )
    blocks = cc.replay_blocks(replay, directory)
    assert blocks["verdict_comparison"]["match"] is True
    assert blocks["verdict_comparison"]["diff_keys"] == ["demo_frames", "summary_path"]
    assert blocks["verdict_comparison"]["stored_verdict"] == {"passed": False}
    assert blocks["suite"]["seconds"] == 1.5 and "secret_extra" not in blocks["suite"]
    assert blocks["suite"]["queued_at"] is None
    assert blocks["replay_tool"] == {"commit": "t"} and blocks["calendar"] == {"video_row": "row"}
    assert blocks["earlier_attempts"] == [] and blocks["job_json"]["sha256"]
    assert blocks["frames_capture"]["fps"] == 25


def test_card_paragraphs_are_wrapped_at_spaces_and_keep_every_word():
    paragraphs = [
        "Passed after evolution: Capability 4 - Humanoid shelf-to-table placement (c04/C/11)",
        "Shown: execution 0 and execution 3, same cell, seed 11.",
    ]
    lines = cc.wrap_card_paragraphs(paragraphs)
    assert len(lines) >= 3 and lines[-1].endswith("seed 11.")
    assert " ".join(lines) == " ".join(paragraphs)
    assert lines[0].startswith("Passed after evolution:")
    assert cc.wrap_card_paragraphs(["short"]) == ["short"]


def test_card_paragraphs_refuse_whitespace_that_wrapping_would_change():
    with pytest.raises(ValueError, match="whitespace"):
        cc.wrap_card_paragraphs(["two  spaces"])


# --- the burn guard (require_approved_lines) -----------------------------------------------------

APPROVED = ("Opening line.", "left label", "right label")


def test_require_approved_lines_passes_the_exact_text():
    assert cc.require_approved_lines(list(APPROVED), APPROVED, "U99") == list(APPROVED)


@pytest.mark.parametrize(
    "lines, match",
    [
        (["Opening line", "left label", "right label"], "line 0"),  # one character
        (["Opening line.", "right label", "left label"], "line 1"),  # order
        (["Opening line.", "left label"], "2 lines, 3 approved"),  # a line missing
        ([*APPROVED, "source: x"], "4 lines, 3 approved"),  # a line added
        (["Opening line. ", "left label", "right label"], "line 0"),  # trailing space
    ],
)
def test_require_approved_lines_refuses_any_difference(lines, match):
    with pytest.raises(cc.UnapprovedText, match=match) as caught:
        cc.require_approved_lines(lines, APPROVED, "U99")
    assert "U99" in str(caught.value)
    assert isinstance(caught.value, ValueError)


def test_require_approved_lines_needs_an_approved_text():
    with pytest.raises(cc.UnapprovedText, match="no approved text"):
        cc.require_approved_lines([], [], "U99")


def test_spaced_card_lines_put_a_blank_line_between_wrapped_paragraphs():
    long = " ".join(["word"] * 60)
    lines = cc.spaced_card_lines(["First.", long, "Last."])
    assert lines[0] == "First." and lines[1] == ""
    assert lines[-2] == "" and lines[-1] == "Last."
    assert " ".join(lines[2:-2]) == long and len(lines[2:-2]) > 1
    assert cc.spaced_card_lines(["only"]) == ["only"]


# --- a diagnostic (no-capture) replay is never a clip's source ----------------------------------


def _clean_replay():
    return {
        "schema": cc.REPLAY_SCHEMA,
        "exit_code": 0,
        "match": True,
        "infra_error": None,
        "post_run_problems": [],
        "worktree": {"commit": "a" * 40, "dirty": False},
        "setup_checks": {"failures": []},
        "jobs": {"diff_keys": ["demo_frames", "summary_path"]},
        "frames": {"ok": True, "problems": []},
        "frames_capture": {"fps": 25, "size": [1280, 720], "staging": {"verified": True}},
    }


def test_check_replay_run_accepts_a_clean_capturing_run():
    assert cc.check_replay_run(_clean_replay(), worktree_commit="a" * 40, attempts=[]) == []


@pytest.mark.parametrize(
    "change",
    [{"capture": "none"}, {"purpose": "diagnostic"}, {"capture": "none", "purpose": "diagnostic"}],
)
def test_check_replay_run_refuses_a_diagnostic_no_capture_recording(change):
    replay = {**_clean_replay(), **change}
    problems = cc.check_replay_run(replay, worktree_commit="a" * 40, attempts=[])
    assert any("diagnostic" in p for p in problems), problems


def test_refuse_diagnostic_flags_no_capture_and_the_diagnostic_purpose():
    assert cc.refuse_diagnostic({}) == [] and cc.refuse_diagnostic({"capture": "frames"}) == []
    assert cc.refuse_diagnostic({"purpose": "video"}) == []
    for change in ({"capture": "none"}, {"purpose": "diagnostic"}):
        (problem,) = cc.refuse_diagnostic(change)
        assert "diagnostic" in problem


# --- redress_expectation: a malformed apply record is a refusal (V12b-2 N1) -------------------------


def _apply_doc(**over):
    from video import redress

    return {"schema": redress.SCHEMA_APPLY, "version": "v1", "target": "rc3", "base": {"commit": "b"},
            "patches": [{"n": 1, "file": "p", "sha256": "s", "result_tree": "t"}], "head": "h" * 40, **over}  # fmt: skip


def test_redress_expectation_reads_a_good_apply_record(tmp_path):
    path = tmp_path / "apply-rc3.json"
    path.write_text(json.dumps(_apply_doc()))
    block, head = cc.redress_expectation(path, "rc3")
    assert head == "h" * 40 and block["patches"] == [{"n": 1, "file": "p", "sha256": "s", "result_tree": "t"}]
    assert cc.redress_expectation(None, "rc3") == (None, None)


@pytest.mark.parametrize(("over", "match"), [
    ({"manifest": "x"}, "malformed apply record"),
    ({"patches": ["x"]}, "malformed apply record"),
    ({"patches": 3}, "malformed apply record"),
    ({"template_sha256": "x"}, "malformed apply record"),
    ({"a02_install": "x"}, "malformed apply record"),
    ({"references": "x"}, "malformed apply record"),
    ({"head": 7}, "names no head"),
    ({"target": "site"}, "'site', not rc3"),
])  # fmt: skip
def test_redress_expectation_refuses_a_malformed_apply_record(tmp_path, over, match):
    from video import redress

    path = tmp_path / "apply-rc3.json"
    path.write_text(json.dumps(_apply_doc(**over)))
    with pytest.raises(redress.RedressRefused, match=match):
        cc.redress_expectation(path, "rc3")


# --- R-V55: a cell shared through a link, and one launches block (V11b-2 m2, m4) --------------------


def test_shared_recording_is_the_cell_being_a_link_not_a_linked_parent_m2(tmp_path):
    real = tmp_path / "physics_montage" / "c4"
    real.mkdir(parents=True)
    (tmp_path / "physics_fix").mkdir()
    link = tmp_path / "physics_fix" / "c4-exec3"
    link.symlink_to(Path("..") / "physics_montage" / "c4")
    shared = cc.shared_recording(link)
    assert shared["same_recording_as"] == str(real.resolve()) and "R-V55" in shared["rule"]
    # a raw root reached through a link: the cell below it is its own recording
    (tmp_path / "raw-link").symlink_to(tmp_path / "physics_montage")
    own = cc.shared_recording(tmp_path / "raw-link" / "c4")
    assert own["same_recording_as"] is None and own["rule"] is None
    assert own["realpath"] == str(real.resolve()) and own["cell_dir"] == str(tmp_path / "raw-link" / "c4")


def test_launches_block_is_every_launch_the_accepted_one_and_where_the_cell_is(tmp_path):
    cell = tmp_path / "cell"
    cell.mkdir()
    rows = [{"launch": 1, "exit": 3, "match": False}, {"launch": 2, "exit": 0, "match": True}]
    launches = {"launches": rows, "launches_used": 2, "accepted_launch": 2}
    (cell / "launches.json").write_text(json.dumps(launches))
    block = cc.launches_block(cell, launches, cell / "launch-2")
    assert block["launches"] == rows and (block["launches_used"], block["accepted_launch"]) == (2, 2)
    assert block["launch_dir"] == str(cell / "launch-2") and block["acceptance"] == cc.LAUNCHES_ACCEPTANCE
    assert block["launches_json"]["sha256"] == cc.file_sha256(cell / "launches.json")
    assert block["cell_dir"] == str(cell) and block["same_recording_as"] is None


# --- launches.json rows with and without started_at / ended_at (V3a) ---------------------------


def _accepted_launch(directory):
    directory.mkdir(parents=True)
    (directory / "replay.json").write_text(json.dumps({"exit_code": 0, "match": True}), encoding="utf-8")


def _set_row_times(cell, times):
    """Add ``{launch: {field: value}}`` to the rows of the cell's launches.json."""
    path = cell / "launches.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    for row in summary["launches"]:
        row.update(times.get(row["launch"], {}))
    path.write_text(json.dumps(summary), encoding="utf-8")


def test_read_launches_accepts_the_rows_of_an_older_cell_which_have_no_times(tmp_path):
    cell = write_cell(tmp_path / "cell", _accepted_launch, earlier=1)
    summary, accepted_dir = cc.read_launches(cell)
    assert accepted_dir == cell / "launch-2" and summary["accepted_launch"] == 2
    assert all("started_at" not in row and "ended_at" not in row for row in summary["launches"])
    block = cc.launches_block(cell, summary, accepted_dir)
    assert block["launches"] == summary["launches"] and block["accepted_launch"] == 2


def test_read_launches_accepts_rows_with_times_and_the_block_carries_them(tmp_path):
    cell = write_cell(tmp_path / "cell", _accepted_launch, earlier=1)
    times = {
        1: {"started_at": "2026-11-05T14:00:00+11:00", "ended_at": "2026-11-05T14:02:49+11:00"},
        2: {"started_at": "2026-11-05T14:03:00+11:00", "ended_at": "2026-11-05T14:05:41+11:00"},
    }
    _set_row_times(cell, times)
    summary, accepted_dir = cc.read_launches(cell)
    assert [(r["started_at"], r["ended_at"]) for r in summary["launches"]] == [
        (times[k]["started_at"], times[k]["ended_at"]) for k in (1, 2)
    ]
    block = cc.launches_block(cell, summary, accepted_dir)
    assert block["launches"][1]["started_at"] == "2026-11-05T14:03:00+11:00"


def test_read_launches_accepts_a_cell_resumed_from_an_older_one_rows_with_and_without(tmp_path):
    cell = write_cell(tmp_path / "cell", _accepted_launch, earlier=2)
    _set_row_times(cell, {3: {"started_at": "2026-11-05T14:00:00+11:00", "ended_at": "2026-11-05T14:01:00+11:00"}})
    summary, _ = cc.read_launches(cell)
    assert ["started_at" in row for row in summary["launches"]] == [False, False, True]


@pytest.mark.parametrize("times, match", [
    ({"started_at": "yesterday"}, "started_at 'yesterday' is not an ISO 8601 time with an offset"),
    ({"started_at": "2026-11-05T14:00:00"}, "started_at '2026-11-05T14:00:00' is not an ISO 8601 time with an offset"),
    ({"ended_at": 12}, "ended_at 12 is not an ISO 8601 time"),
    ({"started_at": None}, "started_at None is not an ISO 8601 time"),
    ({"ended_at": "2026-11-05 25:61:00+11:00"}, "ended_at '2026-11-05 25:61:00+11:00' is not an ISO 8601 time"),
])  # fmt: skip
def test_read_launches_refuses_a_time_field_that_is_there_and_wrong(tmp_path, times, match):
    cell = write_cell(tmp_path / "cell", _accepted_launch)
    _set_row_times(cell, {1: times})
    with pytest.raises(ValueError, match=re.escape(match)):
        cc.read_launches(cell)


def test_one_time_field_alone_is_fine_and_the_same_instant_in_another_offset_compares_by_instant(tmp_path):
    cell = write_cell(tmp_path / "cell", _accepted_launch)
    _set_row_times(cell, {1: {"started_at": "2026-11-05T14:00:00+11:00"}})
    cc.read_launches(cell)
    _set_row_times(cell, {1: {"ended_at": "2026-11-05T03:00:01+00:00"}})  # 14:00:01 in +11:00
    summary, accepted_dir = cc.read_launches(cell)
    assert "launch_time_warnings" not in cc.launches_block(cell, summary, accepted_dir)


BACKWARDS = {"started_at": "2026-11-05T14:05:00+11:00", "ended_at": "2026-11-05T14:00:00+11:00"}


def test_an_ended_at_before_the_started_at_is_a_warning_in_the_block_not_a_refusal(tmp_path):
    # a wall clock stepped back during a launch: the cell stays readable by every clip builder
    cell = write_cell(tmp_path / "cell", _accepted_launch, earlier=1)
    _set_row_times(cell, {1: {"started_at": "2026-11-05T13:00:00+11:00", "ended_at": "2026-11-05T13:04:00+11:00"}, 2: BACKWARDS})
    summary, accepted_dir = cc.read_launches(cell)  # no ValueError
    assert accepted_dir == cell / "launch-2" and cc.check_launches(summary) == []
    block = cc.launches_block(cell, summary, accepted_dir)
    assert block["launch_time_warnings"] == [
        "launch 2: ended_at 2026-11-05T14:00:00+11:00 is before started_at 2026-11-05T14:05:00+11:00"
    ]
    assert block["launches"] == summary["launches"] and block["accepted_launch"] == 2  # the rest of the block as ever
    # the same instant in another offset is not backwards: 03:00:01Z is 14:00:01+11:00
    _set_row_times(cell, {2: {"started_at": "2026-11-05T14:00:00+11:00", "ended_at": "2026-11-05T03:00:01+00:00"}})
    assert cc.launch_time_warnings(cc.read_launches(cell)[0]["launches"][1]) == []


def test_the_block_of_a_cell_without_backwards_times_has_no_warnings_key_so_older_provenance_is_unchanged(tmp_path):
    plain = write_cell(tmp_path / "plain", _accepted_launch, earlier=1)  # an older cell: no times at all
    summary, accepted_dir = cc.read_launches(plain)
    block = cc.launches_block(plain, summary, accepted_dir)
    assert "launch_time_warnings" not in block
    assert set(block) == {"cell_dir", "realpath", "same_recording_as", "rule", "launches_json", "launches",
                          "launches_used", "accepted_launch", "acceptance", "launch_dir"}  # fmt: skip
    timed = write_cell(tmp_path / "timed", _accepted_launch)
    _set_row_times(timed, {1: {"started_at": "2026-11-05T14:00:00+11:00", "ended_at": "2026-11-05T14:05:00+11:00"}})
    summary, accepted_dir = cc.read_launches(timed)
    assert "launch_time_warnings" not in cc.launches_block(timed, summary, accepted_dir)


def test_launch_time_warnings_only_for_two_parseable_times_in_the_wrong_order():
    assert cc.launch_time_warnings({"launch": 1}) == []
    assert cc.launch_time_warnings({"launch": 1, "started_at": "x", "ended_at": "2026-11-05T14:00:00+11:00"}) == []
    assert cc.launch_time_problems({"launch": 1, "started_at": "x"})  # a malformed one is still a problem
    assert cc.launch_time_problems({"launch": 1, **BACKWARDS}) == []  # and a backwards pair is not


# --- a recording captured at another rate is no clip's source (V3a) ----------------------------


@pytest.mark.parametrize("fps", [5, 10, 50])
def test_check_replay_run_refuses_a_recording_that_is_not_25_fps_unless_the_rate_is_asked_for(fps):
    replay = good_replay(frames_capture__fps=fps)
    assert run_problems(replay) == [f"capture fps {fps}"]  # every clip builder calls it like this
    assert cc.check_replay_run(replay, worktree_commit=COMMIT, attempts=[], fps=fps) == []
    assert cc.check_replay_run(good_replay(), worktree_commit=COMMIT, attempts=[], fps=fps) == ["capture fps 25"]
