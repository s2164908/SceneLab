"""video.frames: frame files, sha256 lists, and the verified copy / move (stdlib only, no ffmpeg)."""

import hashlib
import json
import re
import shutil
from decimal import Decimal
from pathlib import Path

import pytest

from video import frames


@pytest.fixture
def root(tmp_path, monkeypatch):
    """A tmp dir standing in for ``VIDEO_ROOT``."""
    import video.preflight as preflight

    root = tmp_path / "video"
    root.mkdir()
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(root))
    return root


def episode(directory: Path, count=3, *, extra=True):
    directory.mkdir(parents=True)
    for i in range(count):
        (directory / f"frame_{i:06d}.png").write_bytes(bytes([i + 1]) * (50 + i))
    if extra:
        (directory / "frames.json").write_text('{"count": %d}' % count, encoding="utf-8")
    return directory


# --- what is a frame -----------------------------------------------------------------------


def test_frame_numbers_are_the_six_digit_png_names_in_order(tmp_path):
    directory = episode(tmp_path / "e", 3)
    (directory / "frame_7.png").write_bytes(b"x")  # not six digits
    (directory / "frame_000010.PNG").write_bytes(b"x")
    (directory / "frame_000011.png.part").write_bytes(b"x")
    (directory / "notes.txt").write_text("x")
    (directory / "frame_000100.png").write_bytes(b"x")
    assert frames.frame_numbers(directory) == [0, 1, 2, 100]


def test_frame_numbers_refuses_what_is_not_a_directory(tmp_path):
    with pytest.raises(ValueError, match="not a directory"):
        frames.frame_numbers(tmp_path / "missing")


# --- sha256 lists: one format -------------------------------------------------------------

ENTRIES = [("frame_000001.png", "a" * 64), ("frame_000000.png", "b" * 64)]


def test_hash_frames_hash_exactly_the_window(tmp_path):
    for n in range(10):
        (tmp_path / f"frame_{n:06d}.png").write_bytes(f"frame {n}".encode())
    got = frames.hash_frames(tmp_path, 3, 6)
    assert [name for name, _ in got] == ["frame_000003.png", "frame_000004.png", "frame_000005.png"]
    assert got[0][1] == hashlib.sha256(b"frame 3").hexdigest()


def test_hash_frames_refuses_a_missing_frame(tmp_path):
    (tmp_path / "frame_000003.png").write_bytes(b"x")
    with pytest.raises(ValueError, match="frame_000004"):
        frames.hash_frames(tmp_path, 3, 5)


def test_sha256sum_text_and_manifest_sha256_are_the_sha256sum_format():
    text = frames.sha256sum_text(ENTRIES, prefix="frames/hazard")
    assert (
        text
        == f"{'b' * 64}  frames/hazard/frame_000000.png\n{'a' * 64}  frames/hazard/frame_000001.png\n"
    )
    manifest = frames.manifest_sha256(ENTRIES)
    assert (
        manifest
        == hashlib.sha256(
            f"{'b' * 64}  frame_000000.png\n{'a' * 64}  frame_000001.png\n".encode()
        ).hexdigest()
    )
    assert frames.manifest_sha256(list(reversed(ENTRIES))) == manifest  # order does not matter


def test_parse_sha256sum_reads_what_sha256sum_text_writes():
    assert frames.parse_sha256sum(frames.sha256sum_text(ENTRIES, prefix="p")) == {
        "p/frame_000000.png": "b" * 64,
        "p/frame_000001.png": "a" * 64,
    }


def test_check_against_sha_list_accepts_a_match_and_refuses_a_difference():
    listed = {"frames/hazard/frame_000000.png": "b" * 64}
    frames.check_against_sha_list([("frame_000000.png", "b" * 64)], listed, prefix="frames/hazard")
    with pytest.raises(ValueError, match="frame_000000"):
        frames.check_against_sha_list(
            [("frame_000000.png", "c" * 64)], listed, prefix="frames/hazard"
        )
    with pytest.raises(ValueError, match="frame_000001"):
        frames.check_against_sha_list(
            [("frame_000001.png", "c" * 64)], listed, prefix="frames/hazard"
        )


def test_move_frames_writes_the_one_format_of_the_helpers(root, tmp_path):
    # move_frames's list and manifest hash are the helpers' format, not a second copy of it
    staging = episode(tmp_path / "staging" / "hazard", 3)
    out = root / "raw" / "x"
    moved = frames.move_frames(staging.parent, out / "frames", out / "frames.sha256")
    arrived = [
        (f"hazard/{p.name}", frames.file_sha256(p))
        for p in sorted((out / "frames" / "hazard").iterdir())
    ]
    assert (out / "frames.sha256").read_text(encoding="utf-8") == frames.sha256sum_text(
        arrived, prefix="frames"
    )
    assert moved["manifest_sha256"] == frames.manifest_sha256(arrived)


# --- copy_frames: a verified copy that never touches the source ----------------------------


def test_copy_frames_copies_the_whole_tree_verifies_it_and_keeps_the_source(root, tmp_path):
    src = episode(tmp_path / "data" / "hazard", 4)
    before = {p.name: p.read_bytes() for p in src.iterdir()}
    out = root / "raw" / "sources"
    report = frames.copy_frames(src, out / "c1" / "hazard", out / "c1.frames.sha256")
    assert report["verified"] is True and report["problems"] == []
    assert report["files"] == 5 and report["copied"] == 5 and report["reused"] == 0
    assert report["source_kept"] is True
    assert {p.name: p.read_bytes() for p in src.iterdir()} == before  # nothing removed or changed
    for name, content in before.items():
        assert (out / "c1" / "hazard" / name).read_bytes() == content
    lines = (out / "c1.frames.sha256").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 5 and lines[0].endswith("  c1/hazard/frame_000000.png")
    assert report["manifest_sha256"] == frames.manifest_sha256(
        [(p.name, frames.file_sha256(p)) for p in src.iterdir()]
    )


def test_copy_frames_keeps_the_source_when_a_file_arrives_changed(root, tmp_path, monkeypatch):
    src = episode(tmp_path / "data" / "hazard", 2, extra=False)
    real_copy = shutil.copy2

    def corrupting_copy(a, b):
        real_copy(a, b)
        Path(b).write_bytes(b"other")

    monkeypatch.setattr(frames.shutil, "copy2", corrupting_copy)
    report = frames.copy_frames(src, root / "raw" / "d", root / "raw" / "d.sha256")
    assert report["verified"] is False
    assert report["problems"] and "frame_000000.png" in report["problems"][0]
    assert (src / "frame_000000.png").read_bytes() == bytes([1]) * 50  # the original is untouched


def test_copy_frames_again_reuses_identical_files_and_replaces_changed_ones(
    root, tmp_path, monkeypatch
):
    src = episode(tmp_path / "data" / "hazard", 3)
    dest, sums = root / "raw" / "d", root / "raw" / "d.sha256"
    frames.copy_frames(src, dest, sums)

    calls = []
    real_copy = shutil.copy2
    monkeypatch.setattr(
        frames.shutil, "copy2", lambda a, b: (calls.append(Path(b).name), real_copy(a, b))
    )
    again = frames.copy_frames(src, dest, sums)
    assert calls == [] and again["copied"] == 0 and again["reused"] == 4 and again["verified"]

    (dest / "frame_000001.png").write_bytes(b"damaged")
    fixed = frames.copy_frames(src, dest, sums)
    assert calls == ["frame_000001.png"] and fixed["copied"] == 1 and fixed["verified"]
    assert (dest / "frame_000001.png").read_bytes() == (src / "frame_000001.png").read_bytes()


def test_copy_frames_reports_a_stray_file_in_the_destination(root, tmp_path):
    src = episode(tmp_path / "data" / "hazard", 2)
    dest = root / "raw" / "d"
    dest.mkdir(parents=True)
    (dest / "stray.png").write_bytes(b"x")
    report = frames.copy_frames(src, dest, root / "raw" / "d.sha256")
    assert report["verified"] is False and "stray.png" in report["problems"][0]


def test_copy_frames_refuses_a_destination_outside_video_root_and_changes_nothing(root, tmp_path):
    src = episode(tmp_path / "data" / "hazard", 2)
    with pytest.raises(ValueError, match="outside"):
        frames.copy_frames(src, tmp_path / "elsewhere", root / "raw" / "x.sha256")
    assert not (tmp_path / "elsewhere").exists()
    assert (src / "frame_000000.png").is_file()


def test_copy_frames_refuses_a_destination_inside_the_source(root):
    src = episode(root / "raw" / "d", 2)
    with pytest.raises(ValueError, match="inside"):
        frames.copy_frames(src, src / "again", root / "raw" / "x.sha256")


def test_copy_frames_of_a_missing_source_is_an_error_not_an_empty_copy(root, tmp_path):
    with pytest.raises(ValueError, match="not a directory"):
        frames.copy_frames(tmp_path / "missing", root / "raw" / "d", root / "raw" / "d.sha256")
    assert not (root / "raw" / "d").exists()


def test_copy_files_copies_named_files_only(root, tmp_path):
    a = tmp_path / "ev" / "contacts.jsonl"
    b = tmp_path / "ev" / "build.log"
    a.parent.mkdir()
    a.write_text("rows\n")
    b.write_text("big log\n")
    report = frames.copy_files(
        {"contacts.jsonl": a}, root / "raw" / "evidence", root / "raw" / "evidence.sha256"
    )
    assert report["verified"] and report["files"] == 1
    assert sorted(p.name for p in (root / "raw" / "evidence").iterdir()) == ["contacts.jsonl"]
    assert a.read_text() == "rows\n"


# --- the capture rate (V3a): --frames-fps 5/10/25/50 -----------------------------------------


def png_header(width, height):
    """The first 24 bytes of a PNG: all ``png_size`` reads (the frames below are not full images)."""
    return (
        b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + width.to_bytes(4, "big") + height.to_bytes(4, "big")
    )


def capture_tree(frames_dir, name, count, *, fps, size=(1280, 720), json_count=None, json_fps=None):
    """One episode as Unity writes it: ``count`` frame files and a ``frames.json`` (its ``stride_frames``
    and ``first_frame_t_s`` as Unity derives them from the rate)."""
    directory = frames_dir / name
    directory.mkdir(parents=True)
    for n in range(count):
        (directory / f"frame_{n:06d}.png").write_bytes(png_header(*size) + bytes([n % 251]))
    meta = {
        "count": count if json_count is None else json_count,
        "fps": fps if json_fps is None else json_fps,
        "width": size[0],
        "height": size[1],
        "stride_frames": 50 // fps,
        "first_frame_t_s": (50 // fps) * 0.02,
    }
    (directory / "frames.json").write_text(json.dumps(meta), encoding="utf-8")
    return directory


def test_the_capture_rates_are_the_four_that_divide_the_episode_frame():
    assert frames.FRAME_FPS_CHOICES == (5, 10, 25, 50)
    assert frames.FRAME_FPS == 25 and frames.FRAME_FPS in frames.FRAME_FPS_CHOICES
    assert all(frames.EPISODE_HZ % fps == 0 for fps in frames.FRAME_FPS_CHOICES)


@pytest.mark.parametrize("text, fps", [("5", 5), ("10", 10), ("25", 25), ("50", 50), (" 10 ", 10)])
def test_frame_fps_accepts_the_four_rates(text, fps):
    assert frames.frame_fps(text) == fps


@pytest.mark.parametrize("text", ["0", "1", "2", "3", "20", "30", "60", "100", "-10", "10.0", "ten", ""])
def test_frame_fps_refuses_every_other_rate_even_one_that_divides_50(text):
    import argparse

    with pytest.raises(argparse.ArgumentTypeError, match="5, 10, 25, 50"):
        frames.frame_fps(text)  # 1 and 2 divide 50 but the lane records at four rates only


def test_check_frame_fps_refuses_a_bool_and_a_float():
    for bad in (True, 10.0, "10", None):
        with pytest.raises(ValueError, match="not one of"):
            frames.check_frame_fps(bad)


@pytest.mark.parametrize("fps, stride, count", [(5, 10, 150), (10, 5, 300), (25, 2, 750), (50, 1, 1500)])
def test_the_whole_episode_is_1500_steps_over_the_stride(fps, stride, count):
    assert frames.stride_frames(fps) == stride
    assert frames.expected_frame_count(fps) == count == 30 * fps  # 30 s at the rate
    assert frames.expected_frame_count(fps, episode_steps=500) == 500 // stride


def test_frames_report_at_10_fps_wants_frames_json_fps_10_and_300_frames(tmp_path):
    capture_tree(tmp_path, "hazard", 300, fps=10)
    report = frames.frames_report(tmp_path, ["hazard"], fps=10, expected_count=frames.expected_frame_count(10))
    assert report["ok"] is True and report["problems"] == []
    assert report["episodes"]["hazard"]["files"] == 300 and report["episodes"]["hazard"]["sizes"] == [[1280, 720]]
    # the same recording is not a 25 fps one: the rate every check follows is the one asked for
    at_default = frames.frames_report(tmp_path, ["hazard"])
    assert at_default["ok"] is False and at_default["problems"] == ["hazard: fps 10, not 25"]


def test_frames_report_refuses_frames_json_with_another_rate_than_asked(tmp_path):
    capture_tree(tmp_path, "hazard", 300, fps=10, json_fps=25)  # asked for 10, Unity wrote 25
    report = frames.frames_report(tmp_path, ["hazard"], fps=10)
    assert report["ok"] is False and report["problems"] == ["hazard: fps 25, not 10"]


@pytest.mark.parametrize("files", [299, 301, 150])
def test_frames_report_wants_the_whole_episode_when_asked(tmp_path, files):
    capture_tree(tmp_path, "hazard", files, fps=10)  # frames.json count agrees with the files
    report = frames.frames_report(tmp_path, ["hazard"], fps=10, expected_count=300)
    assert report["ok"] is False
    assert report["problems"] == [f"hazard: {files} frame files, expected 300 (the whole episode at 10 fps)"]
    assert frames.frames_report(tmp_path, ["hazard"], fps=10)["ok"] is True  # no expectation, as at 25


def test_frames_report_still_sees_frames_json_count_disagreeing_with_the_files(tmp_path):
    capture_tree(tmp_path, "hazard", 300, fps=10, json_count=299)
    report = frames.frames_report(tmp_path, ["hazard"], fps=10, expected_count=300)
    assert report["problems"] == ["hazard: 300 frame files, frames.json count 299"]


def test_frames_report_at_the_default_is_what_it_always_was(tmp_path):
    # 25 fps, a short fake episode: no whole-episode expectation unless one is passed (the default
    # keeps its pre-V3a behaviour; all 39 recorded episodes are 750 frames)
    capture_tree(tmp_path, "hazard", 3, fps=25)
    capture_tree(tmp_path, "control", 3, fps=25)
    report = frames.frames_report(tmp_path, ["hazard", "control"], (1280, 720))
    assert report["ok"] is True and set(report) == {"dir", "episodes", "problems", "ok"}
    capture_tree(tmp_path, "forced_entry", 3, fps=10)
    assert frames.frames_report(tmp_path, ["forced_entry"])["problems"] == ["forced_entry: fps 10, not 25"]
    assert frames.frames_report(tmp_path, ["forced_entry"], fps=10)["ok"] is True


def test_frames_report_refuses_a_rate_that_is_not_a_capture_rate(tmp_path):
    capture_tree(tmp_path, "hazard", 3, fps=25)
    with pytest.raises(ValueError, match="not one of"):
        frames.frames_report(tmp_path, ["hazard"], fps=3)


@pytest.mark.parametrize("fps, count", [(10, 300), (25, 750)])
def test_a_synthetic_recording_of_the_whole_episode_meets_the_expectation_at_10_and_25_fps(tmp_path, fps, count):
    assert frames.expected_frame_count(fps) == count
    capture_tree(tmp_path / "whole", "hazard", count, fps=fps)
    capture_tree(tmp_path / "short", "hazard", count - 1, fps=fps)
    ok = frames.frames_report(tmp_path / "whole", ["hazard"], fps=fps, expected_count=frames.expected_frame_count(fps))
    short = frames.frames_report(tmp_path / "short", ["hazard"], fps=fps, expected_count=frames.expected_frame_count(fps))
    assert ok["ok"] is True
    assert short["problems"] == [f"hazard: {count - 1} frame files, expected {count} (the whole episode at {fps} fps)"]


# --- WP10 cameras: the job keys (Task 1's rules) and the camera frames report -----------------

TOP = {"name": "top", "framing": "top_down_fit", "frames": "all"}
FOLLOW = {"name": "follow", "framing": "follow", "frames": [3, 7]}


def png(width, height, tail=b""):
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + tail
    )


def camera_tree(root, episode, camera, framing, written, *, size=(1280, 720), fps=25, changes=None):
    """What Task 1's Unity code writes for one camera of one episode: frame_<k:D6>.png for every
    index of ``written`` and a frames.json (video-wp10-camera-frames/v1), with ``changes`` applied."""
    directory = root / episode / camera
    directory.mkdir(parents=True)
    for k in written:
        (directory / f"frame_{k:06d}.png").write_bytes(png(*size, bytes([k % 251])))
    meta = {
        "schema_version": "video-wp10-camera-frames/v1",
        "episode": episode,
        "camera": camera,
        "framing": framing,
        "capability": 5,
        "fps": fps,
        "stride_frames": 50 // fps,
        "width": size[0],
        "height": size[1],
        "count": len(written),
        "indices": list(written),
        "first_frame_t_s": (50 // fps) * 0.02,
        "warmup_renders": 1,
    }
    if framing == "top_down_fit":  # Task 4: the box's source and the image's lie on the ground
        meta.update(bounds_source="scene_entities", orientation="x_right", image_right_axis="+x", image_up_axis="+z")
    elif framing == "static_fit_no_subject":
        meta.update(bounds_source="scene_entities")
    meta.update(changes or {})
    (directory / "frames.json").write_text(json.dumps(meta), encoding="utf-8")
    return directory


def full_capture(root, *, episodes=("hazard",), fps=25):
    for episode in episodes:
        camera_tree(root, episode, "top", "top_down_fit", range(frames.expected_frame_count(fps)), fps=fps)
        camera_tree(root, episode, "follow", "follow", [3, 7], fps=fps)


def report(root, *, episodes=("hazard", "control"), captured=("hazard",), cameras=(TOP, FOLLOW), fps=25):
    return frames.camera_frames_report(root, list(episodes), list(captured), list(cameras), (1280, 720), fps)


@pytest.mark.parametrize("cameras", [
    [TOP],
    [TOP, FOLLOW],
    [{"name": "a", "framing": "follow", "frames": [0]}, {"name": "b_2", "framing": "follow", "frames": "all"},
     {"name": "c", "framing": "top_down_fit", "frames": [0, 1, 749]}, {"name": "abcdefghijklmnop", "framing": "follow", "frames": "all"}],
])
def test_check_cameras_accepts_task_1s_cameras(cameras):
    assert frames.check_cameras(cameras, 25) == cameras


@pytest.mark.parametrize("cameras, words", [
    ([], "1 to 4"),
    ([TOP, FOLLOW, {**TOP, "name": "t2"}, {**TOP, "name": "t3"}, {**TOP, "name": "t4"}], "1 to 4"),
    ("top", "a list"),
    ([TOP, {**FOLLOW, "name": "top"}], "unique"),
    ([{**TOP, "name": "Top"}], "name"),
    ([{**TOP, "name": "1top"}], "name"),
    ([{**TOP, "name": "abcdefghijklmnopq"}], "name"),  # 17 characters
    ([{**TOP, "name": ""}], "name"),
    ([{**TOP, "framing": "oblique"}], "framing"),
    ([{**TOP, "frames": "some"}], "frames"),
    ([{**TOP, "frames": []}], "frames"),
    ([{**TOP, "frames": [3, 3]}], "strictly ascending"),
    ([{**TOP, "frames": [7, 3]}], "strictly ascending"),
    ([{**TOP, "frames": [-1]}], "frames"),
    ([{**TOP, "frames": [True]}], "frames"),
    ([{**TOP, "frames": [1.0]}], "frames"),
    ([{**TOP, "frames": [750]}], "750 frames"),  # a 30 s episode at 25 fps has indices 0..749
    ([{**TOP, "extra": 1}], "keys"),  # the C# refuses any key but name, framing, frames
    ([{"name": "top", "framing": "follow"}], "keys"),
    (["top"], "object"),
    ([None], "object"),
    (None, "a list"),  # an explicit JSON null: the C# refuses it (the key is absent or an array)
    ({"name": "top"}, "a list"),
    ([{**TOP, "name": 7}], "name"),
    ([{**TOP, "framing": ["follow"]}], "framing"),  # not hashable: still a refusal, not a TypeError
    ([{**TOP, "framing": None}], "framing"),
    ([{**TOP, "frames": "All"}], "frames"),
    ([{**TOP, "frames": None}], "frames"),
    ([{**TOP, "frames": {"0": 1}}], "frames"),
])
def test_check_cameras_refuses_what_task_1_refuses(cameras, words):
    with pytest.raises(ValueError, match=words):
        frames.check_cameras(cameras, 25)


def test_check_cameras_bounds_the_indices_by_the_whole_episode_at_the_rate():
    assert frames.check_cameras([{**TOP, "frames": [149]}], 5)
    with pytest.raises(ValueError, match="150 frames"):
        frames.check_cameras([{**TOP, "frames": [150]}], 5)
    assert frames.camera_indices(TOP, 10) == list(range(300))
    assert frames.camera_indices(FOLLOW, 10) == [3, 7]


@pytest.mark.parametrize("episodes", [["hazard"], ["hazard", "control"], ["forced_entry"]])
def test_check_capture_episodes_accepts_unique_names(episodes):
    assert frames.check_capture_episodes(episodes) == episodes


@pytest.mark.parametrize("episodes", [[], ["hazard", "hazard"], [""], "hazard", [1], None, ["hazard", None]])
def test_check_capture_episodes_refuses_what_task_1_refuses(episodes):
    with pytest.raises(ValueError, match="episodes"):
        frames.check_capture_episodes(episodes)


def test_camera_frames_report_accepts_exactly_the_requested_files(tmp_path):
    full_capture(tmp_path)
    got = report(tmp_path)
    assert got["ok"] is True and got["problems"] == []
    assert got["layout"] == "cameras" and got["not_captured"] == ["control"]
    top, follow = got["episodes"]["hazard"]["top"], got["episodes"]["hazard"]["follow"]
    assert top["files"] == 750 and top["requested"] == 750 and top["sizes"] == [[1280, 720]]
    assert follow["files"] == 2 and follow["requested"] == 2
    assert "indices" not in top["frames_json"] and top["frames_json"]["count"] == 750  # 750 numbers stay out


def test_camera_frames_report_lets_follow_be_the_static_fit_without_a_subject(tmp_path):
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750))
    camera_tree(tmp_path, "hazard", "follow", "static_fit_no_subject", [3, 7])
    assert report(tmp_path)["ok"] is True
    (tmp_path / "hazard" / "top" / "frames.json").write_text(
        json.dumps({**json.loads((tmp_path / "hazard" / "top" / "frames.json").read_text()), "framing": "static_fit_no_subject"})
    )
    assert report(tmp_path)["problems"] == [
        "hazard/top: framing 'static_fit_no_subject', not one of ['top_down_fit']"
    ]


@pytest.mark.parametrize("change, problem", [
    ({"schema_version": "x/v1"}, "hazard/follow: schema_version 'x/v1', not 'video-wp10-camera-frames/v1'"),
    ({"camera": "top"}, "hazard/follow: camera 'top', not 'follow'"),
    ({"episode": "control"}, "hazard/follow: episode 'control', not 'hazard'"),
    ({"framing": "top_down_fit"}, "hazard/follow: framing 'top_down_fit', not one of ['follow', 'static_fit_no_subject']"),
    ({"fps": 10}, "hazard/follow: fps 10, not 25"),
    ({"stride_frames": 5}, "hazard/follow: stride_frames 5, not 2"),
    ({"width": 960}, "hazard/follow: frames.json size 960x720, not 1280x720"),
    ({"count": 3}, "hazard/follow: frames.json count 3, 2 files"),
    ({"indices": [3, 8]}, "hazard/follow: frames.json indices are not the requested ones"),
])
def test_camera_frames_report_checks_every_frames_json_field(tmp_path, change, problem):
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750))
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7], changes=change)
    got = report(tmp_path)
    assert got["ok"] is False and got["problems"] == [problem]


def test_camera_frames_report_wants_exactly_the_requested_indices(tmp_path):
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(749))  # "all" is the whole episode
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7, 8], changes={"indices": [3, 7], "count": 2})
    problems = report(tmp_path)["problems"]
    assert "hazard/top: 1 requested frame(s) missing: ['frame_000749.png']" in problems
    assert "hazard/follow: unexpected file hazard/follow/frame_000008.png" in problems


def test_camera_frames_report_wants_every_png_at_the_size(tmp_path):
    full_capture(tmp_path)
    (tmp_path / "hazard" / "follow" / "frame_000007.png").write_bytes(png(960, 540))
    (tmp_path / "hazard" / "top" / "frame_000010.png").write_bytes(b"\x89PNG")  # truncated
    problems = report(tmp_path)["problems"]
    assert "hazard/follow: frame sizes [(960, 540), (1280, 720)], not 1280x720" in problems
    assert any(p.startswith("hazard/top: unreadable frames (ValueError") for p in problems)


def test_camera_frames_report_an_episode_not_captured_has_no_directory_and_nothing_else_is_there(tmp_path):
    full_capture(tmp_path)
    (tmp_path / "control").mkdir()
    (tmp_path / "hazard" / "frames.json").write_text("{}")  # the legacy single camera's index
    (tmp_path / "hazard" / "side").mkdir()  # a camera nobody asked for
    (tmp_path / "hazard" / "top" / "notes.txt").write_text("x")
    problems = report(tmp_path)["problems"]
    assert problems == [
        "control: not captured, but has a directory",
        "hazard: unexpected file hazard/frames.json",
        "hazard: unexpected directory hazard/side",
        "hazard/top: unexpected file hazard/top/notes.txt",
    ]


def test_camera_frames_report_names_a_missing_camera_episode_or_directory(tmp_path):
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750))
    assert report(tmp_path)["problems"] == ["hazard/follow: no frames.json"]
    assert report(tmp_path, captured=("hazard", "control"))["problems"] == [
        "hazard/follow: no frames.json", "control/top: no frames.json", "control/follow: no frames.json",
    ]
    missing = report(tmp_path / "nothing")
    assert missing["ok"] is False and missing["problems"][0] == f"no frames directory {tmp_path / 'nothing'}"


def test_camera_frames_report_never_raises_on_a_bad_frames_json(tmp_path):
    full_capture(tmp_path)
    (tmp_path / "hazard" / "top" / "frames.json").write_text("{not json")
    (tmp_path / "hazard" / "follow" / "frames.json").write_text("[1, 2]")
    problems = report(tmp_path)["problems"]
    assert problems[0].startswith("hazard/top: unreadable frames (JSONDecodeError")
    assert problems[1] == "hazard/follow: unreadable frames (ValueError: frames.json is not an object)"


def test_move_frames_moves_the_nested_camera_layout(root, tmp_path):
    staging = tmp_path / "var" / "frames" / "wp1-parent-x-20261112T120000"
    full_capture(staging, fps=5)
    out = root / "raw" / "wp10" / "x" / "a1"
    moved = frames.move_frames(staging, out / "frames", out / "frames.sha256")
    assert moved["verified"] is True and moved["staging_removed"] is True
    assert moved["files"] == 150 + 1 + 2 + 1
    lines = (out / "frames.sha256").read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith("  frames/hazard/follow/frame_000003.png")
    assert lines[-1].endswith("  frames/hazard/top/frames.json")
    assert report(out / "frames", fps=5, episodes=("hazard",))["ok"] is True


# --- Task 5: explicit top-camera bounds (Task 4's C# key) -----------------------------------------

BOX = {"center": [0.5, 0.0, 26.0], "size": [5.3, 1.75, 52.5]}


@pytest.mark.parametrize("bounds", [
    BOX,
    {"center": [0, 0, 0], "size": [1, 0, 1]},  # size y may be 0 (a flat box); ints are numbers
    {"center": [-1e3, 2.5, 1e-3], "size": [0.01, 0.0, 300]},
])
def test_check_cameras_accepts_bounds_on_a_top_down_fit_camera(bounds):
    camera = {**TOP, "bounds": bounds}
    assert frames.check_cameras([camera, FOLLOW], 25) == [camera, FOLLOW]
    checked = frames.check_cameras([camera], 25)[0]["bounds"]
    assert checked == bounds and checked is not bounds and checked["center"] is not bounds["center"]  # a copy


@pytest.mark.parametrize("bounds, words", [
    (None, "bounds"),  # an explicit null: refused (the key is absent or a box)
    ([0, 0, 0, 1, 1, 1], "bounds"),
    ({"center": [0, 0, 0]}, "keys"),
    ({"center": [0, 0, 0], "size": [1, 1, 1], "pad": 1}, "keys"),
    ({"centre": [0, 0, 0], "size": [1, 1, 1]}, "keys"),
    ({"center": [0, 0], "size": [1, 1, 1]}, "three"),
    ({"center": [0, 0, 0, 0], "size": [1, 1, 1]}, "three"),
    ({"center": (0, 0, 0), "size": [1, 1, 1]}, "three"),
    ({"center": [0, 0, "0"], "size": [1, 1, 1]}, "finite"),
    ({"center": [0, 0, True], "size": [1, 1, 1]}, "finite"),
    ({"center": [0, 0, None], "size": [1, 1, 1]}, "finite"),
    ({"center": [0, float("nan"), 0], "size": [1, 1, 1]}, "finite"),
    ({"center": [0, 0, 0], "size": [1, float("inf"), 1]}, "finite"),
    ({"center": [0, 0, 0], "size": [0, 1, 1]}, "size x and z"),
    ({"center": [0, 0, 0], "size": [1, 1, -2]}, "size x and z"),
    ({"center": [0, 0, 0], "size": [1, -0.1, 1]}, "size y"),
])
def test_check_cameras_refuses_bounds_task_4_refuses(bounds, words):
    with pytest.raises(ValueError, match=words):
        frames.check_cameras([{**TOP, "bounds": bounds}], 25)


def test_check_cameras_refuses_bounds_on_a_follow_camera():
    with pytest.raises(ValueError, match="bounds go only on a top_down_fit camera"):
        frames.check_cameras([{**FOLLOW, "bounds": BOX}], 25)


def test_camera_frames_report_wants_the_explicit_box_used(tmp_path):
    explicit = {"bounds_source": "explicit", "bounds_center": [0.5, 0.0, 26.0], "bounds_size": [5.3, 1.75, 52.5],
                "orientation": "z_right", "image_right_axis": "+z", "image_up_axis": "-x"}  # longer in z
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750), changes=explicit)
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7])
    top = {**TOP, "bounds": BOX}
    assert report(tmp_path, cameras=(top, FOLLOW))["ok"] is True
    # float32 in Unity: a recorded 0.100000001 is the requested 0.1
    near = {**BOX, "center": [0.1, 0.0, 26.0]}
    path = tmp_path / "hazard" / "top" / "frames.json"
    meta = json.loads(path.read_text())
    path.write_text(json.dumps({**meta, "bounds_center": [0.100000001490116, 0.0, 26.0]}))
    assert report(tmp_path, cameras=({**TOP, "bounds": near}, FOLLOW))["ok"] is True
    for change, problem in (
        ({"bounds_source": "scene_entities"}, "hazard/top: bounds_source 'scene_entities', not 'explicit'"),
        ({"bounds_size": [5.3, 1.75, 50.0]}, "hazard/top: bounds_size [5.3, 1.75, 50.0], not the requested [5.3, 1.75, 52.5]"),
        ({"bounds_center": None}, "hazard/top: bounds_center None, not the requested [0.5, 0.0, 26.0]"),
    ):
        path.write_text(json.dumps({**meta, **change}))
        assert report(tmp_path, cameras=(top, FOLLOW))["problems"] == [problem]
    # without requested bounds the box is the scene's, whatever its size and orientation
    path.write_text(json.dumps({**meta, "bounds_source": "scene_entities"}))
    assert report(tmp_path)["ok"] is True
    path.write_text(json.dumps(meta))  # says explicit, but no box was asked for
    assert report(tmp_path)["problems"] == ["hazard/top: bounds_source 'explicit', not 'scene_entities'"]


def test_camera_frames_report_checks_the_top_cameras_orientation(tmp_path):
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750))
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7])
    path = tmp_path / "hazard" / "top" / "frames.json"
    meta = json.loads(path.read_text())
    for change in ({"orientation": "z_right", "image_right_axis": "+z", "image_up_axis": "-x"}, {}):
        path.write_text(json.dumps({**meta, **change}))
        assert report(tmp_path)["ok"] is True  # either orientation for the scene's box
    for change in ({"orientation": "z_right"}, {"image_up_axis": "-z"}, {"orientation": None}):
        path.write_text(json.dumps({**meta, **change}))
        problems = report(tmp_path)["problems"]
        assert len(problems) == 1 and problems[0].startswith("hazard/top: orientation ")
    bare = {k: v for k, v in meta.items() if k not in ("orientation", "image_right_axis", "image_up_axis", "bounds_source")}
    path.write_text(json.dumps(bare))  # Task 1's frames.json without Task 4's keys
    assert len(report(tmp_path)["problems"]) == 2
    # with an explicit box the orientation is the box's: x_right for one longer in x (ties too)
    for size, orientation in (([10, 1, 4], "x_right"), ([4, 1, 4], "x_right"), ([4, 1, 10], "z_right")):
        box = {"center": [0, 0, 0], "size": size}
        axes = {"x_right": ("+x", "+z"), "z_right": ("+z", "-x")}[orientation]
        good = {**meta, "bounds_source": "explicit", "bounds_center": [0.0, 0.0, 0.0], "bounds_size": [float(v) for v in size],
                "orientation": orientation, "image_right_axis": axes[0], "image_up_axis": axes[1]}
        path.write_text(json.dumps(good))
        assert report(tmp_path, cameras=({**TOP, "bounds": box}, FOLLOW))["ok"] is True
        other = "z_right" if orientation == "x_right" else "x_right"
        flipped = dict(zip(("image_right_axis", "image_up_axis"), {"x_right": ("+x", "+z"), "z_right": ("+z", "-x")}[other], strict=True))
        path.write_text(json.dumps({**good, "orientation": other, **flipped}))
        assert report(tmp_path, cameras=({**TOP, "bounds": box}, FOLLOW))["problems"] == [
            f"hazard/top: orientation {other!r}, not the requested box's {orientation!r}"
        ]


@pytest.mark.parametrize("bounds, ok", [
    ({"center": [0, 0, 0], "size": [3e38, 1, 1]}, True),  # inside float32's range
    ({"center": [1e39, 0, 0], "size": [1, 1, 1]}, False),  # finite in float64, infinite as a C# float
    ({"center": [0, 0, 0], "size": [1, 1, -1e39]}, False),
    ({"center": [0, 0, 0], "size": [1e-46, 1, 1]}, False),  # > 0 in float64, 0 as a float32
    ({"center": [0, 0, 0], "size": [1, -1e-50, 1]}, True),  # -0.0 as a float32: >= 0, as in Unity
    ({"center": [0, 0, 10 ** 400], "size": [1, 1, 1]}, False),  # an int beyond float64
])
def test_check_bounds_takes_the_numbers_as_csharp_floats(bounds, ok):
    if ok:
        assert frames.check_bounds(bounds) == bounds
    else:
        with pytest.raises(ValueError):
            frames.check_bounds(bounds)


def test_float32_is_the_csharp_cast():
    assert frames.float32(0.1) == 0.10000000149011612 and frames.float32(3) == 3.0
    assert frames.float32(1e39) == float("inf") and frames.float32(-1e39) == float("-inf")
    assert frames.float32(1e-46) == 0.0


def test_float32_and_check_bounds_refuse_an_int_beyond_float32_without_crashing():
    """Task 5 review m1: int -> double -> float, as C#'s (float)AsDouble: +-inf, a refusal, never struct.error."""
    assert frames.float32(10 ** 39) == float("inf") and frames.float32(-(10 ** 39)) == float("-inf")
    assert frames.float32(10 ** 400) == float("inf") and frames.float32(-(10 ** 400)) == float("-inf")
    assert frames.float32(2 ** 100) == float(2 ** 100)  # within float32's range: exact here
    for bounds in ({"center": [10 ** 39, 0, 0], "size": [1, 1, 1]}, {"center": [0, 0, 0], "size": [1, 1, -(10 ** 39)]}):
        with pytest.raises(ValueError, match="finite as float32"):
            frames.check_bounds(bounds)


def test_camera_frames_report_never_raises_on_a_huge_int_in_the_recorded_box(tmp_path):
    box = {"center": [0, 0, 0], "size": [4, 1, 10]}
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750), changes={
        "bounds_source": "explicit", "bounds_center": [10 ** 39, 0, 0], "bounds_size": [4.0, 1.0, 10.0],
        "orientation": "z_right", "image_right_axis": "+z", "image_up_axis": "-x",
    })
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7])
    problems = report(tmp_path, cameras=({**TOP, "bounds": box}, FOLLOW))["problems"]
    assert len(problems) == 1 and problems[0].startswith("hazard/top: bounds_center [")


# --- Task 8 (PM R222): hazard/playback.json, the capture's record of the kinematic playback -----------------


def stored_telemetry(directory):
    """A stored execution's telemetry/actors.csv and rotations.csv; returns {"actors": path, "rotations": path}."""
    (directory / "telemetry").mkdir(parents=True)
    files = {}
    for key, name in frames.PLAYBACK_TELEMETRY.items():
        files[key] = directory / name
        files[key].write_text(f"{key} of the stored run\n", encoding="utf-8")
    return files


def write_playback(root, stored, *, changes=None, episode="hazard"):
    """playback.json as Task 7 writes it, for the stored files in ``stored``."""
    doc = {
        "schema_version": frames.PLAYBACK_SCHEMA, "episode": episode, "rendering": "kinematic_playback",
        "telemetry": {k: {"path": str(p), "sha256": frames.file_sha256(p)} for k, p in stored.items()},
        "frames_played": 1688, "episode_frames_played": 1501,
        "parts_driven": [{"actor_id": "a", "part_id": "b"}], "parts_following_parent": ["a/wheel"],
        "telemetry_parts_not_in_scene": [], "missing_samples": [],
    }  # fmt: skip
    doc.update(changes or {})
    (root / episode / frames.PLAYBACK_FILE).write_text(json.dumps(doc), encoding="utf-8")


def playback_report(root, stored, *, captured=("hazard",)):
    return frames.camera_frames_report(
        root, ["hazard", "control"], list(captured), [TOP, FOLLOW], (1280, 720), 25, playback=stored
    )


def test_playback_keys_and_files_are_named_once():
    assert frames.PLAYBACK_SCHEMA == "video-wp10-playback/v1" and frames.PLAYBACK_FILE == "playback.json"
    assert frames.PLAYBACK_TELEMETRY == {"actors": "telemetry/actors.csv", "rotations": "telemetry/rotations.csv"}
    assert frames.PLAYBACK_KEYS == {
        "telemetry": "telemetry", "frames": "frames_played", "driven": "parts_driven",
        "following": "parts_following_parent", "not_drawn": "telemetry_parts_not_in_scene",
        "missing": "missing_samples",
    }  # fmt: skip


def capture_and_stored(tmp_path, **kw):
    """(the frames directory with a full capture, the stored telemetry next to it)."""
    root = tmp_path / "frames"
    root.mkdir()
    full_capture(root, **kw)
    return root, stored_telemetry(tmp_path / "stored")


def test_the_camera_frames_report_wants_playback_json_when_playback_is_asked_for(tmp_path):
    tmp_path, stored = capture_and_stored(tmp_path)
    assert playback_report(tmp_path, stored)["problems"] == ["hazard/playback.json: unreadable (FileNotFoundError)"]
    write_playback(tmp_path, stored)
    got = playback_report(tmp_path, stored)
    assert got["ok"] is True and got["problems"] == []
    assert got["playback"]["sha256"] == frames.file_sha256(tmp_path / "hazard" / "playback.json")
    assert got["playback"]["telemetry"]["actors"]["sha256"] == frames.file_sha256(stored["actors"])
    # without the option the same file is an unexpected one: no playback was asked for
    plain = report(tmp_path)
    assert plain["problems"] == ["hazard: unexpected file hazard/playback.json"] and "playback" not in plain


@pytest.mark.parametrize("changes, problem", [
    ({"schema_version": "video-wp10-playback/v2"}, "schema_version 'video-wp10-playback/v2'"),
    ({"telemetry": None}, "actors: the capture read a file with sha256 None"),
    ({"telemetry": {"actors": {"path": "x"}}}, "actors: the capture read a file with sha256 None"),
    ({"telemetry": {"actors": {"sha256": "0" * 64}}}, "actors: the capture read a file with sha256 '" + "0" * 64),
])
def test_playback_json_is_checked_against_the_stored_files(tmp_path, changes, problem):
    tmp_path, stored = capture_and_stored(tmp_path)
    write_playback(tmp_path, stored, changes=changes)
    got = playback_report(tmp_path, stored)
    assert got["ok"] is False and any(problem in p and p.startswith("hazard/playback.json: ") for p in got["problems"])
    assert not any("match" in p or "pass" in p for p in got["problems"])  # neutral words only


def test_playback_json_of_another_telemetry_is_refused_and_an_unreadable_one_never_raises(tmp_path):
    tmp_path, stored = capture_and_stored(tmp_path)
    write_playback(tmp_path, stored)
    stored["rotations"].write_text("changed after the capture\n", encoding="utf-8")
    got = playback_report(tmp_path, stored)
    assert [p.split(":")[1].strip() for p in got["problems"]] == ["rotations"]
    for text in ("{", "[]", "null"):
        (tmp_path / "hazard" / "playback.json").write_text(text)
        assert playback_report(tmp_path, stored)["ok"] is False
    stored["actors"].unlink()
    (tmp_path / "hazard" / "playback.json").write_text("{}")
    assert any("the stored actors file is unreadable (FileNotFoundError)" in p for p in playback_report(tmp_path, stored)["problems"])


def test_playback_needs_the_hazard_episode_captured(tmp_path):
    tmp_path, stored = capture_and_stored(tmp_path, episodes=("control",))
    got = playback_report(tmp_path, stored, captured=("control",))
    assert "playback needs the hazard episode captured" in got["problems"] and got["playback"] is None


# --- Round 4 (PM R236 (b), Lane D addendum 4): water surfaces ----------------------------------------------

SQUARE = [[-13.0, 21.0], [13.0, 21.0], [13.0, 27.0], [-13.0, 27.0]]


def water(polygon=SQUARE, *, hazard_id="water:hazard_0", surface=0.0, **extra):
    return {"id": hazard_id, "kind": "water", "polygon": polygon, "surface_y_m": surface,
            "depth_m": 4.5, "surface_collider": False, **extra}  # fmt: skip


def test_the_top_cameras_bounds_sources_are_named_once():
    assert frames.BOUNDS_EXPLICIT == "explicit" and frames.BOUNDS_SCENE == "scene_entities"
    assert not hasattr(frames, "BOUNDS_SOURCES")  # the unused tuple is gone (final review 2 m5)


def test_the_water_constants_are_named_once():
    # Lane D addendum 5 (PM R253): the water is drawn 0.005 m BELOW surface_y_m (addendum 4's +0.005 hid the bridge decks)
    assert frames.WATER_OFFSET_M == -0.005 and abs(frames.WATER_OFFSET_M) <= 0.01
    assert not hasattr(frames, "WATER_LIFT_M")  # renamed: the value is an offset, not a lift
    assert frames.WATER_KEY == "water_surfaces" and frames.OVERLAYS_KEY == "visual_overlays"
    assert frames.WATER_MATERIAL == "wp10_water_surface_v1" and frames.WATER_SHADER == "Universal Render Pipeline/Lit"
    assert frames.WATER_COLOR == (0.18, 0.40, 0.62, 1.0)
    assert frames.WATER_SURFACE_KEYS == ("hazard_id", "source", "polygon", "y")
    assert frames.WATER_AS_BUILT == {"hazard": "as_built"}  # the hazard episode builds the main scene


def test_the_water_rule_takes_every_water_hazard_and_nothing_else():
    as_built = {"hazards": [
        water(),
        {"id": "bridge:hazard_1", "kind": "bridge", "deck_bounds_min": [-1.3, -0.1, 21.0], "deck_bounds_max": [1.3, 0.0, 27.0]},
        {"id": "cliff:hazard_2", "kind": "cliff", "polygon": [[0, 0], [1, 0], [1, 1]], "surface_y_m": 0.0},
        {"id": "hurdle:hazard_3", "kind": "hurdle"},
        water([[0, 0], [4, 0], [4, 3]], hazard_id="water:hazard_4", surface=-0.25),
    ], "goal_point": [0, 6]}
    got = frames.water_surfaces(as_built, "as_built")
    assert [s["hazard_id"] for s in got] == ["water:hazard_0", "water:hazard_4"]  # manifest order, no other kind
    assert got[0] == {"hazard_id": "water:hazard_0", "source": "as_built", "polygon": SQUARE, "surface_y_m": 0.0, "y": -0.005}
    assert got[1]["polygon"] == [[0, 0], [4, 0], [4, 3]] and got[1]["surface_y_m"] == -0.25
    assert got[1]["y"] == pytest.approx(-0.255) and got[1]["y"] == float(Decimal("-0.25") + Decimal("-0.005"))
    assert all(set(s) == {"hazard_id", "source", "polygon", "surface_y_m", "y"} for s in got)


def test_the_water_rule_never_returns_another_kind_even_with_a_water_like_name():
    as_built = {"hazards": [
        {"id": "water:hazard_0", "kind": "cliff", "polygon": SQUARE, "surface_y_m": 0.0},
        {"id": "x", "kind": "Water", "polygon": SQUARE, "surface_y_m": 0.0},
        {"id": "y", "kind": "water_hazard", "polygon": SQUARE, "surface_y_m": 0.0},
        {"id": "z", "polygon": SQUARE, "surface_y_m": 0.0},
    ]}
    assert frames.water_surfaces(as_built, "as_built") == []


@pytest.mark.parametrize("as_built", [{}, {"hazards": None}, {"hazards": []}, {"goal_point": [0, 0]}])
def test_a_scene_without_hazards_has_no_water(as_built):
    assert frames.water_surfaces(as_built, "as_built") == []


def test_the_water_rule_keeps_the_polygon_exactly_and_adds_the_offset_without_float_noise():
    odd = [[0.1, 0.2], [3, 0.30000000000000004], [1e-7, 5]]
    got = frames.water_surfaces({"hazards": [water(odd, surface=0.1)]}, "as_built")[0]
    assert got["polygon"] == odd and [type(v) for v in got["polygon"][1]] == [int, float]
    assert got["y"] == 0.095  # 0.1 - 0.005 in decimal arithmetic: exactly the float 0.095, 0.005 m below the surface
    assert got["y"] == float(Decimal("0.1") - Decimal("0.005")) and got["y"] < got["surface_y_m"]
    assert frames.water_surfaces({"hazards": [water(surface=2)]}, "as_built")[0]["y"] == 1.995  # an int surface
    # where the plain float sum shows noise (1.1 - 0.005 is 1.0950000000000002), the decimal sum does not
    assert 1.1 + frames.WATER_OFFSET_M != 1.095
    assert frames.water_surfaces({"hazards": [water(surface=1.1)]}, "as_built")[0]["y"] == 1.095
    odd[0][0] = 9.0
    assert got["polygon"][0][0] == 0.1  # a copy, the manifest is not aliased


@pytest.mark.parametrize("hazard, words", [
    (water([[0, 0], [1, 0]]), "at least 3"),
    (water([]), "at least 3"),
    (water(None), "polygon must be a list of at least 3"),
    (water("abc"), "polygon must be a list of at least 3"),
    (water([[0, 0], [1, 0], [1]]), "polygon[2] is not an [x, z] pair"),
    (water([[0, 0], [1, 0], [1, 2, 3]]), "polygon[2] is not an [x, z] pair"),
    (water([[0, 0], [1, 0], "ab"]), "polygon[2] is not an [x, z] pair"),
    (water([[0, 0], [1, 0], [1, float("nan")]]), "polygon[2] [1, nan] is not finite as float32"),
    (water([[0, 0], [1, 0], [float("inf"), 1]]), "polygon[2] [inf, 1] is not finite as float32"),
    (water([[0, 0], [1, 0], [1e39, 1]]), "polygon[2] [1e+39, 1] is not finite as float32"),
    (water([[0, 0], [1, 0], [True, 1]]), "polygon[2] is not an [x, z] pair"),
    (water([[0, 0], [1, 0], ["1", 1]]), "polygon[2] is not an [x, z] pair"),
    (water([[0, 0], [1, 0], [None, 1]]), "polygon[2] is not an [x, z] pair"),
    ({k: v for k, v in water().items() if k != "surface_y_m"}, "surface_y_m must be a number"),
    (water(surface=None), "surface_y_m must be a number"),
    (water(surface="0.0"), "surface_y_m must be a number"),
    (water(surface=True), "surface_y_m must be a number"),
    (water(surface=float("nan")), "surface_y_m must be a number"),
    (water(surface=float("inf")), "surface_y_m must be a number"),
    (water(surface=1e39), "surface_y_m must be a number finite as float32"),  # beyond float32's range
    ({k: v for k, v in water().items() if k != "polygon"}, "polygon must be a list of at least 3"),
    ({k: v for k, v in water().items() if k != "id"}, "a water hazard needs an id"),
    (water(hazard_id=""), "a water hazard needs an id"),
    (water(hazard_id=7), "a water hazard needs an id"),
    ("not a hazard", "as_built.hazards[0] is not an object"),
])
def test_a_malformed_water_hazard_is_a_value_error(hazard, words):
    with pytest.raises(ValueError, match=re.escape(words)):
        frames.water_surfaces({"hazards": [hazard]}, "as_built")


# Task 11 m1 (final review fix wave): the polygon the C# triangulator (DemoPolygonV3.Triangulate: CheckSimple, then the
# zero-area test, on the float32 vertices) would refuse is refused here, so the plan flags it instead of five launches
# failing in Begin.
BOWTIE = [[0, 0], [2, 2], [2, 0], [0, 2]]  # edges 0 and 2 cross
CELLS = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]]


@pytest.mark.parametrize("polygon, words", [
    (BOWTIE, "the polygon intersects itself (edges 0, 2)"),
    ([[0, 0], [1, 0], [1, 0], [1, 1]], "vertex 1 repeats the next vertex"),  # a repeated consecutive vertex
    ([[0, 0], [1, 0], [1, 1], [0, 0]], "vertex 3 repeats the next vertex"),  # the last equals the first
    ([[2, 2], [2, 2], [2, 2]], "repeats the next vertex"),
    ([[0, 0], [1, 0], [1, 1], [0, 0], [-1, 0], [-1, -1]], "the polygon intersects itself"),  # a vertex used twice
    ([[0, 0], [4, 0], [4, 4], [2, 0], [0, 4]], "the polygon intersects itself"),  # a vertex on another edge
    ([[0, 0], [1, 0], [0, 0], [0, 1]], "the polygon folds back at vertex 1"),  # an edge folding back over its neighbour
    ([[0, 0], [1, 0], [2, 0]], "the polygon folds back"),  # zero area: all in line
    ([[0, 0], [1, 0], [2, 0], [3, 0]], "the polygon folds back"),
    # distinct as float64, equal as float32 (the C# test runs on the float32 vertices): 1.00000001 -> 1.0
    ([[0, 0], [1, 0], [1.00000001, 0], [1, 1]], "vertex 1 repeats the next vertex"),
])
def test_the_water_rule_refuses_a_polygon_the_csharp_triangulator_refuses(polygon, words):
    with pytest.raises(ValueError, match=re.escape(words)):
        frames.water_surfaces({"hazards": [water(polygon)]}, "as_built")
    surface = {"hazard_id": "w", "source": "as_built", "polygon": polygon, "y": 0.0}
    with pytest.raises(ValueError, match=re.escape(words)):  # the job's own check (replay_v3) is the same rule
        frames.check_water_surfaces([surface])


@pytest.mark.parametrize("polygon", [
    SQUARE, SQUARE[::-1], CELLS, [[0, 0], [4, 0], [4, 3]], [[0, 0], [4, 3], [4, 0]],
    [[0, 0], [4, 0], [4, 4], [2, 2], [0, 4]],  # concave (an arrowhead)
    [[0, 0], [2, 0], [4, 0], [4, 4], [0, 4]],  # a vertex in line with its neighbours is fine (the C# drops it)
    [[0.1, 0.2], [3, 0.30000000000000004], [1e-7, 5]],
    [[1e8, 1e8], [1e8 + 64, 1e8], [1e8 + 64, 1e8 + 64], [1e8, 1e8 + 64]],  # large coordinates (float32 steps of 8)
])
def test_the_water_rule_accepts_the_simple_polygons_in_either_winding(polygon):
    (got,) = frames.water_surfaces({"hazards": [water(polygon)]}, "as_built")
    assert got["polygon"] == polygon  # exactly as given
    assert frames.check_water_surfaces(frames.water_job([got]))[0]["polygon"] == polygon


def test_a_polygon_with_zero_area_is_refused_after_the_simple_test(monkeypatch):
    # the area is computed as the C# does, in float64 from the float32 vertices: twice the signed area
    assert frames._signed_area2([(0.0, 0.0), (4.0, 0.0), (4.0, 3.0)]) == 12.0
    assert frames._signed_area2([(0.0, 0.0), (4.0, 3.0), (4.0, 0.0)]) == -12.0
    assert frames._signed_area2([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)]) == 0.0
    monkeypatch.setattr(frames, "_signed_area2", lambda vertices: 0.0)
    with pytest.raises(ValueError, match="the polygon has zero area"):
        frames.water_surfaces({"hazards": [water()]}, "as_built")


def test_the_refusal_names_the_hazard_and_never_a_verdict_word():
    with pytest.raises(ValueError) as caught:
        frames.water_surfaces({"hazards": [{"id": "x"}, water(BOWTIE, hazard_id="water:hazard_3")]}, "as_built")
    assert "as_built.hazards[1] (water:hazard_3): the polygon intersects itself" in str(caught.value)
    assert not re.search("pass|outcome|verdict|match|status|predicate|compile_fidelity|control_|majority", str(caught.value), re.I)


def test_two_water_hazards_with_one_id_are_refused_but_another_kind_may_share_it():
    with pytest.raises(ValueError, match="twice"):
        frames.water_surfaces({"hazards": [water(), water(SQUARE[:3])]}, "as_built")
    both = {"hazards": [water(), {"id": "water:hazard_0", "kind": "bridge"}]}
    assert len(frames.water_surfaces(both, "as_built")) == 1  # not a water duplicate


@pytest.mark.parametrize("as_built", [None, [], "x", {"hazards": {}}, {"hazards": "x"}, {"hazards": 3}])
def test_an_as_built_that_is_not_an_object_with_a_hazard_list_is_refused(as_built):
    with pytest.raises(ValueError):
        frames.water_surfaces(as_built, "as_built")


def write_manifest(directory, manifest):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "build_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


def test_the_manifest_rule_reads_the_as_built_of_the_scene_the_episode_builds(tmp_path):
    manifest = {
        "as_built": {"hazards": [water()]},
        "control_as_built": {"hazards": [water(SQUARE[:3], hazard_id="water:hazard_9")]},  # another scene: never used
        "forced_entry_as_built": None,
    }
    write_manifest(tmp_path, manifest)
    got = frames.manifest_water_surfaces(tmp_path, "hazard")
    assert [(s["hazard_id"], s["source"], len(s["polygon"])) for s in got] == [("water:hazard_0", "as_built", 4)]


@pytest.mark.parametrize("episode", ["control", "forced_entry", "", "Hazard", None, "hazard,control"])
def test_an_episode_without_a_known_as_built_is_refused_never_guessed(tmp_path, episode):
    write_manifest(tmp_path, {"as_built": {"hazards": [water()]}, "control_as_built": {"hazards": []}})
    with pytest.raises(ValueError, match="no as_built"):
        frames.manifest_water_surfaces(tmp_path, episode)


def test_the_manifest_rule_refuses_a_missing_unreadable_or_odd_manifest(tmp_path):
    with pytest.raises(OSError):
        frames.manifest_water_surfaces(tmp_path / "none", "hazard")
    (tmp_path / "build_manifest.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        frames.manifest_water_surfaces(tmp_path, "hazard")
    for doc in ([], None, {}, {"as_built": None}, {"as_built": []}):
        write_manifest(tmp_path, doc)
        with pytest.raises(ValueError, match="as_built"):
            frames.manifest_water_surfaces(tmp_path, "hazard")


def test_the_job_form_of_a_surface_has_exactly_the_four_keys():
    surfaces = frames.water_surfaces({"hazards": [water()]}, "as_built")
    job = frames.water_job(surfaces)
    assert job == [{"hazard_id": "water:hazard_0", "source": "as_built", "polygon": SQUARE, "y": -0.005}]
    assert list(job[0]) == ["hazard_id", "source", "polygon", "y"] and frames.check_water_surfaces(job) == job
    assert frames.check_water_surfaces([]) == []


@pytest.mark.parametrize("change", [
    lambda s: s.update(surface_y_m=0.0),  # a key the C# parser refuses
    lambda s: s.pop("source"),
    lambda s: s.update(source=""),
    lambda s: s.update(source=None),
    lambda s: s.update(hazard_id=""),
    lambda s: s.update(hazard_id=None),
    lambda s: s.update(polygon=[[0, 0], [1, 1]]),
    lambda s: s.update(polygon=[[0, 0], [1, 1], [float("nan"), 2]]),
    lambda s: s.update(y=None),
    lambda s: s.update(y=float("inf")),
    lambda s: s.update(y="-0.005"),
    lambda s: s.update(y=True),
    lambda s: s.update(y=1e39),
])
def test_the_jobs_water_surfaces_are_checked_by_the_csharp_parsers_rules(change):
    surface = frames.water_job(frames.water_surfaces({"hazards": [water()]}, "as_built"))[0]
    change(surface)
    with pytest.raises(ValueError):
        frames.check_water_surfaces([surface])


def test_the_jobs_water_surfaces_are_a_list_without_a_repeated_id():
    surface = frames.water_job(frames.water_surfaces({"hazards": [water()]}, "as_built"))[0]
    for bad in (None, {}, "x", (surface,), [None], ["x"]):
        with pytest.raises(ValueError):
            frames.check_water_surfaces(bad)
    with pytest.raises(ValueError, match="twice"):
        frames.check_water_surfaces([surface, dict(surface)])


# --- the camera frames report: visual_overlays against the requested surfaces ---

def overlay(surface=None, **changes):
    """What the capture writes per surface into every camera's frames.json (the Task 10 contract), for the
    surface of ``surface`` (default: the rule's output for SQUARE) with ``changes`` applied."""
    surface = surface or frames.water_surfaces({"hazards": [water()]}, "as_built")[0]
    doc = {
        "hazard_id": surface["hazard_id"], "source": surface["source"], "polygon": surface["polygon"], "y": surface["y"],
        "material": "wp10_water_surface_v1", "shader": "Universal Render Pipeline/Lit",
        "color": [0.18000000715255737, 0.4000000059604645, 0.6200000047683716, 1.0],  # float32 of (0.18, 0.40, 0.62, 1)
        "triangles": len(surface["polygon"]) - 2, "collider": False, "in_telemetry": False,
    }  # fmt: skip
    doc.update(changes)
    return doc


def water_capture(tmp_path, overlays, *, top=True, follow=True):
    """A full capture whose frames.json files carry ``overlays`` (None: no key) under visual_overlays."""
    meta = {} if overlays is None else {"visual_overlays": overlays}
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750), changes=meta if top else None)
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7], changes=meta if follow else None)
    return tmp_path


def water_report(root, surfaces):
    return frames.camera_frames_report(root, ["hazard"], ["hazard"], [TOP, FOLLOW], (1280, 720), 25, water_surfaces=surfaces)


def test_the_frames_report_accepts_the_requested_surface_in_every_camera(tmp_path):
    surfaces = frames.water_surfaces({"hazards": [water()]}, "as_built")
    got = water_report(water_capture(tmp_path, [overlay()]), surfaces)
    assert got["ok"] is True and got["problems"] == []
    assert got["episodes"]["hazard"]["top"]["frames_json"]["visual_overlays"][0]["hazard_id"] == "water:hazard_0"  # recorded
    assert frames.water_job(surfaces) and water_report(tmp_path, frames.water_job(surfaces))["ok"] is True  # the job form too


def test_an_empty_request_wants_an_empty_list_and_no_request_wants_no_key(tmp_path):
    assert water_report(water_capture(tmp_path, []), [])["ok"] is True
    assert water_report(tmp_path, None)["problems"] == [
        "hazard/top: visual_overlays is there, but no water surface was requested",
        "hazard/follow: visual_overlays is there, but no water surface was requested",
    ]
    other = tmp_path / "other"
    other.mkdir()
    water_capture(other, None)
    assert water_report(other, None)["ok"] is True and report(other)["ok"] is True  # no option: as it was
    assert water_report(other, [])["problems"] == [
        "hazard/top: no visual_overlays, but the job asked for 0 water surface(s)",
        "hazard/follow: no visual_overlays, but the job asked for 0 water surface(s)",
    ]


def test_a_missing_overlay_in_one_camera_is_a_problem_of_that_camera(tmp_path):
    surfaces = frames.water_surfaces({"hazards": [water()]}, "as_built")
    water_capture(tmp_path, [overlay()], follow=False)
    assert water_report(tmp_path, surfaces)["problems"] == [
        "hazard/follow: no visual_overlays, but the job asked for 1 water surface(s)"
    ]


@pytest.mark.parametrize("overlays, problem", [
    ([], "visual_overlays has 0 entries, the job asked for 1"),
    ([overlay(), overlay(hazard_id="water:hazard_1")], "visual_overlays has 2 entries, the job asked for 1"),
    ("water", "visual_overlays is not a list"),
    ({"hazard_id": "water:hazard_0"}, "visual_overlays is not a list"),
    ([None], "visual_overlays[0] (water:hazard_0) is not an object"),
    ([overlay(hazard_id="water:hazard_1")], "visual_overlays[0] (water:hazard_0): hazard_id 'water:hazard_1', not 'water:hazard_0'"),
    ([overlay(source="control_as_built")], "visual_overlays[0] (water:hazard_0): source 'control_as_built', not 'as_built'"),
    ([overlay(y=0.0)], "visual_overlays[0] (water:hazard_0): y 0.0, not the requested -0.005"),
    ([overlay(y=0.005)], "visual_overlays[0] (water:hazard_0): y 0.005, not the requested -0.005"),  # addendum 4's old height
    ([overlay(y=None)], "visual_overlays[0] (water:hazard_0): y None, not the requested -0.005"),
    ([overlay(y="-0.005")], "visual_overlays[0] (water:hazard_0): y '-0.005', not the requested -0.005"),
    ([overlay(polygon=SQUARE[:3])], "visual_overlays[0] (water:hazard_0): polygon has 3 vertices, not the requested 4"),
    ([overlay(polygon=SQUARE[::-1])], "visual_overlays[0] (water:hazard_0): polygon differs from the requested one"),
    ([overlay(polygon=[[-13.0, 21.0], [13.0, 21.0], [13.0, 27.0], [-13.0, 27.5]])], "polygon differs from the requested one"),
    ([overlay(polygon=[[-13.0, 21.0], [13.0, 21.0], [13.0, 27.0], [-13.0]])], "polygon differs from the requested one"),
    ([overlay(polygon=None)], "polygon differs from the requested one"),
    ([overlay(collider=True)], "collider True, not False"),
    ([overlay(collider=None)], "collider None, not False"),
    ([overlay(collider=0)], "collider 0, not False"),
    ([overlay(in_telemetry=True)], "in_telemetry True, not False"),
    ([overlay(in_telemetry="false")], "in_telemetry 'false', not False"),
    ([overlay(material="other")], "material 'other', not 'wp10_water_surface_v1'"),
    ([overlay(shader="Standard")], "shader 'Standard', not 'Universal Render Pipeline/Lit'"),
    ([overlay(color=[0.18, 0.4, 0.62, 0.5])], "color [0.18, 0.4, 0.62, 0.5], not [0.18, 0.4, 0.62, 1.0]"),
    ([overlay(color=[0.9, 0.1, 0.1, 1.0])], "color [0.9, 0.1, 0.1, 1.0], not [0.18, 0.4, 0.62, 1.0]"),
    ([overlay(color=None)], "color None, not [0.18, 0.4, 0.62, 1.0]"),
    ([overlay(triangles=0)], "triangles 0 is not a positive integer"),
    ([overlay(triangles="2")], "triangles '2' is not a positive integer"),
    ([overlay(triangles=True)], "triangles True is not a positive integer"),
    ([{k: v for k, v in overlay().items() if k != "y"}], "y None, not the requested -0.005"),
])
def test_the_frames_report_refuses_every_overlay_that_is_not_the_requested_surface(tmp_path, overlays, problem):
    surfaces = frames.water_surfaces({"hazards": [water()]}, "as_built")
    got = water_report(water_capture(tmp_path, overlays), surfaces)
    full = problem if problem.startswith("visual_overlays") else f"visual_overlays[0] (water:hazard_0): {problem}"
    assert got["ok"] is False
    assert got["problems"] == [f"hazard/top: {full}", f"hazard/follow: {full}"]
    assert not any(re.search(r"pass|outcome|verdict|match|status|predicate|control_|majority", p, re.I) for p in got["problems"] if "control_as_built" not in p)


def test_overlays_are_compared_to_float32_the_way_the_bounds_are(tmp_path):
    odd = [[0.1, 0.2], [3.3, 0.7], [1.1, 5.9]]
    surfaces = frames.water_surfaces({"hazards": [water(odd, surface=0.1)]}, "as_built")
    f32 = [[frames.float32(x), frames.float32(z)] for x, z in odd]  # what Unity writes back
    got = water_report(water_capture(tmp_path, [overlay(surfaces[0], polygon=f32, y=frames.float32(0.095))]), surfaces)
    assert got["ok"] is True, got["problems"]
    assert f32 != odd  # the float32 values are not the float64 ones
    other = tmp_path / "other"
    other.mkdir()
    near = [[0.1, 0.2], [3.3, 0.7], [1.1, 5.9001]]  # another float32 than 5.9
    same = [[0.1, 0.2], [3.3, 0.7], [1.1, 5.9000001]]  # 5.9000001 rounds to the float32 of 5.9: the same value
    assert water_report(water_capture(other, [overlay(surfaces[0], polygon=near)]), surfaces)["ok"] is False
    third = tmp_path / "third"
    third.mkdir()
    assert water_report(water_capture(third, [overlay(surfaces[0], polygon=same)]), surfaces)["ok"] is True


def test_two_surfaces_are_checked_in_the_requested_order(tmp_path):
    two = frames.water_surfaces({"hazards": [water(), water(SQUARE[:3], hazard_id="water:hazard_5", surface=1.0)]}, "as_built")
    good = [overlay(two[0]), overlay(two[1])]
    assert water_report(water_capture(tmp_path, good), two)["ok"] is True
    swapped = tmp_path / "swapped"
    swapped.mkdir()
    got = water_report(water_capture(swapped, good[::-1]), two)
    assert got["problems"][0].startswith("hazard/top: visual_overlays[0] (water:hazard_0): hazard_id 'water:hazard_5'")


def test_the_overlay_check_never_raises_on_odd_values(tmp_path):
    surfaces = frames.water_surfaces({"hazards": [water()]}, "as_built")
    for n, bad in enumerate((1e999, "x", [[]], [[None, None]], [[[1], [2]]], {"a": 1}, 10**400, [10**400] * 4)):
        directory = tmp_path / str(n)
        directory.mkdir()
        got = water_report(water_capture(directory, [overlay(y=bad, polygon=bad, color=bad, collider=bad)]), surfaces)
        assert got["ok"] is False


# --- WP10 redress layers (Round 7): demo_frames.redress_layers and every camera's frames.json record ---

LAYERS = ["humanoid", "pedestrian", "gear_humanoid", "gear_pedestrian"]
COUNTS = ["deactivated_objects", "reenabled_renderers", "humanoid_avatars", "pedestrian_avatars", "gear_humanoid", "gear_pedestrian"]


def layers_record(**changes):
    """What the capture writes into every camera's frames.json (the final C# contract, ``DemoRedressLayersV3.Result``) for
    the layers kept."""
    doc = {"kept": ["humanoid"], "deactivated_objects": 31, "reenabled_renderers": 4, "humanoid_avatars": 1,
           "pedestrian_avatars": 0, "gear_humanoid": 0, "gear_pedestrian": 0}  # fmt: skip
    doc.update(changes)
    return doc


def test_the_redress_layer_names_are_the_four_layers_the_job_may_keep_in_the_captures_order():
    assert frames.REDRESS_LAYER_NAMES == tuple(LAYERS) and frames.REDRESS_LAYERS_KEY == "redress_layers"
    assert list(frames.REDRESS_LAYER_COUNTS) == COUNTS  # no gear_removed: the final contract
    assert frames.REDRESS_GEAR_NEEDS == {"gear_humanoid": ("humanoid",), "gear_pedestrian": ("pedestrian", "humanoid")}


@pytest.mark.parametrize(
    ("asked", "checked"),
    [
        (["humanoid"], ["humanoid"]),
        (["pedestrian"], ["pedestrian"]),
        (LAYERS, LAYERS),
        (["gear_pedestrian", "humanoid"], ["humanoid", "gear_pedestrian"]),  # normalised to the capture's order
        (list(reversed(LAYERS)), LAYERS),
        (["gear_pedestrian", "pedestrian"], ["pedestrian", "gear_pedestrian"]),
        (["gear_humanoid", "humanoid", "gear_pedestrian"], ["humanoid", "gear_humanoid", "gear_pedestrian"]),
        (("pedestrian", "humanoid"), ["humanoid", "pedestrian"]),
    ],
)
def test_the_job_keeps_distinct_layers_in_the_canonical_order(asked, checked):
    assert frames.check_redress_layers(asked) == checked
    assert frames.canonical_redress_layers(asked) == checked


@pytest.mark.parametrize(
    ("layers", "problem"),
    [
        ([], "non-empty list"),
        (None, "non-empty list"),
        ("humanoid", "non-empty list"),
        ({"humanoid": True}, "non-empty list"),
        (["humanoid", "humanoid"], "['humanoid'] listed twice"),
        (["humanoid", "street"], "['street'] is not one of"),
        (["Humanoid"], "['Humanoid'] is not one of"),
        ([1], "[1] is not one of"),
        ([None], "[None] is not one of"),
        (["humanoid", ""], "[''] is not one of"),
        # the C# dependency rules: the gear is worn by an avatar
        (["gear_humanoid"], "gear_humanoid needs humanoid"),
        (["pedestrian", "gear_humanoid"], "gear_humanoid needs humanoid"),
        (["gear_humanoid", "gear_pedestrian", "pedestrian"], "gear_humanoid needs humanoid"),
        (["gear_pedestrian"], "gear_pedestrian needs pedestrian or humanoid"),
        (["gear_pedestrian", "gear_humanoid"], "gear_humanoid needs humanoid"),
    ],
)
def test_the_job_refuses_other_redress_layers(layers, problem):
    with pytest.raises(ValueError, match=re.escape(problem)):
        frames.check_redress_layers(layers)


def test_gear_needs_an_avatar_of_the_right_kind():
    assert frames.check_redress_layers(["humanoid", "gear_humanoid"]) == ["humanoid", "gear_humanoid"]
    assert frames.check_redress_layers(["pedestrian", "gear_pedestrian"]) == ["pedestrian", "gear_pedestrian"]
    assert frames.check_redress_layers(["humanoid", "gear_pedestrian"]) == ["humanoid", "gear_pedestrian"]  # a protected worker
    with pytest.raises(ValueError, match="gear_humanoid needs humanoid"):
        frames.check_redress_layers(["pedestrian", "gear_humanoid"])


def test_the_checked_layers_are_a_copy():
    asked = ["humanoid", "pedestrian"]
    got = frames.check_redress_layers(asked)
    got.append("x")
    assert asked == ["humanoid", "pedestrian"]


def test_a_cameras_record_must_say_the_layers_kept_and_the_six_counts():
    assert frames.redress_layers_problems({"redress_layers": layers_record()}, ["humanoid"]) == []
    # recorded, not checked: any other key
    assert frames.redress_layers_problems({"redress_layers": layers_record(note="x", extra=2)}, ["humanoid"]) == []
    assert frames.redress_layers_problems({"redress_layers": layers_record(kept=LAYERS)}, LAYERS) == []
    assert frames.redress_layers_problems({"redress_layers": layers_record(gear_humanoid=7, gear_pedestrian=2)}, ["humanoid"]) == []


def test_the_one_rule_for_a_key_outside_the_contract_is_here_and_the_frames_report_does_not_apply_it():
    """Final review 3, m3: the rule that a capture's record has no key the contract does not is one function; the deliverable
    (``wp10_render.redress_record``) and ``wp10_fig2``'s ``--reuse-parent`` both call it. ``redress_layers_problems`` (every
    launch's frames report) leaves it out, so a capture that adds a key is a Defect at delivery, not five retried launches."""
    assert frames.redress_layer_unknown_keys(layers_record()) == []
    assert frames.redress_layer_unknown_keys(layers_record(note="x", extra=2, another=0)) == ["another", "extra", "note"]  # sorted
    assert frames.redress_layer_unknown_keys({k: v for k, v in layers_record().items() if k != "kept"}) == []  # missing is not unknown
    for not_an_object in (None, [], ["kept"], "kept", 0):
        assert frames.redress_layer_unknown_keys(not_an_object) == []  # redress_layers_problems says so
    contract = set(frames.REDRESS_LAYER_KEYS)
    assert set(layers_record()) == contract and contract == {"kept", *frames.REDRESS_LAYER_COUNTS}
    wide = {"redress_layers": layers_record(note="x")}
    assert frames.redress_layers_problems(wide, ["humanoid"]) == []  # lenient: the frames report (replay_v3's check) stays as it was
    from video import wp10_fig2, wp10_render

    assert wp10_render.redress_layer_unknown_keys is frames.redress_layer_unknown_keys
    assert wp10_fig2.redress_layer_unknown_keys is frames.redress_layer_unknown_keys


def test_the_screen_marks_key_is_defined_once():
    wp10_rings = pytest.importorskip("video.wp10_rings")  # numpy and Pillow

    assert frames.SCREEN_MARKS_KEY == "screen_marks" == wp10_rings.SCREEN_MARKS


@pytest.mark.parametrize(
    ("meta", "problem"),
    [
        ({}, "no redress_layers, but the job asked for ['humanoid']"),
        ({"redress_layers": None}, "redress_layers is not an object"),
        ({"redress_layers": ["humanoid"]}, "redress_layers is not an object"),
        ({"redress_layers": layers_record(kept=["pedestrian"])}, "kept ['pedestrian'], not the requested ['humanoid']"),
        ({"redress_layers": layers_record(kept=["humanoid", "gear_humanoid"])}, "not the requested ['humanoid']"),
        ({"redress_layers": layers_record(kept=[])}, "kept [], not the requested"),
        ({"redress_layers": layers_record(kept="humanoid")}, "kept 'humanoid', not the requested"),
        ({"redress_layers": {k: v for k, v in layers_record().items() if k != "kept"}}, "kept None, not the requested"),
        ({"redress_layers": {k: v for k, v in layers_record().items() if k != "gear_pedestrian"}}, "gear_pedestrian None is not a count"),
        ({"redress_layers": {k: v for k, v in layers_record().items() if k != "pedestrian_avatars"}}, "pedestrian_avatars None is not a count"),
        ({"redress_layers": {**layers_record(), "gear_removed": 0, "gear_humanoid": None}}, "gear_humanoid None is not a count"),
        ({"redress_layers": layers_record(humanoid_avatars=True)}, "humanoid_avatars True is not a count"),
        ({"redress_layers": layers_record(deactivated_objects=-1)}, "deactivated_objects -1 is not a count"),
        ({"redress_layers": layers_record(reenabled_renderers=1.0)}, "reenabled_renderers 1.0 is not a count"),
        ({"redress_layers": layers_record(gear_humanoid="0")}, "gear_humanoid '0' is not a count"),
    ],
)
def test_a_cameras_record_that_is_not_the_layers_asked_for_is_a_problem(meta, problem):
    got = frames.redress_layers_problems(meta, ["humanoid"])
    assert got and problem in " | ".join(got)


def test_the_old_contract_with_gear_removed_is_not_the_final_one():
    old = {k: v for k, v in layers_record().items() if k not in ("pedestrian_avatars", "gear_humanoid", "gear_pedestrian")}
    old["gear_removed"] = 0
    got = frames.redress_layers_problems({"redress_layers": old}, ["humanoid"])
    assert [p.split(" ")[0] for p in got] == [f"redress_layers.{k}" for k in ("pedestrian_avatars", "gear_humanoid", "gear_pedestrian")]


def test_the_layers_are_compared_in_the_canonical_order_the_request_is_normalised_to_it():
    asked = ["gear_pedestrian", "pedestrian", "humanoid"]  # any order is the same request
    written = ["humanoid", "pedestrian", "gear_pedestrian"]  # the capture's order
    assert frames.redress_layers_problems({"redress_layers": layers_record(kept=written)}, asked) == []
    assert frames.redress_layers_problems({"redress_layers": layers_record(kept=written)}, written) == []
    # a capture that wrote another order is not what the C# code writes
    assert frames.redress_layers_problems({"redress_layers": layers_record(kept=asked)}, asked) != []
    assert frames.redress_layers_problems({"redress_layers": layers_record(kept=["pedestrian", "humanoid"])}, ["humanoid", "pedestrian"]) != []


def test_without_layers_asked_for_the_key_must_be_absent():
    assert frames.redress_layers_problems({}, None) == []
    assert frames.redress_layers_problems({"redress_layers": layers_record()}, None) == [
        "redress_layers is there, but no redress layer was requested"
    ]


def redress_capture(tmp_path, record, *, top=True, follow=True):
    """A full capture whose frames.json files carry ``record`` (None: no key) under redress_layers."""
    meta = {} if record is None else {"redress_layers": record}
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750), changes=meta if top else None)
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7], changes=meta if follow else None)
    return tmp_path


def redress_report(root, layers):
    return frames.camera_frames_report(root, ["hazard"], ["hazard"], [TOP, FOLLOW], (1280, 720), 25, redress_layers=layers)


def test_the_frames_report_wants_the_layers_in_every_camera(tmp_path):
    good = tmp_path / "good"
    good.mkdir()
    got = redress_report(redress_capture(good, layers_record()), ["humanoid"])
    assert got["ok"] is True and got["episodes"]["hazard"]["top"]["frames_json"]["redress_layers"]["kept"] == ["humanoid"]  # recorded
    wrong = tmp_path / "wrong"
    wrong.mkdir()
    got = redress_report(redress_capture(wrong, layers_record(kept=LAYERS)), ["humanoid"])
    assert got["ok"] is False
    assert got["problems"] == [
        f"hazard/top: redress_layers.kept {LAYERS!r}, not the requested ['humanoid']",
        f"hazard/follow: redress_layers.kept {LAYERS!r}, not the requested ['humanoid']",
    ]
    one = tmp_path / "one"
    one.mkdir()
    redress_capture(one, layers_record(), follow=False)
    assert redress_report(one, ["humanoid"])["problems"] == ["hazard/follow: no redress_layers, but the job asked for ['humanoid']"]
    # the request may come in any order: the report compares with the canonical one
    anyorder = tmp_path / "anyorder"
    anyorder.mkdir()
    record = layers_record(kept=["humanoid", "gear_pedestrian"])
    assert redress_report(redress_capture(anyorder, record), ["gear_pedestrian", "humanoid"])["ok"] is True


def test_the_frames_report_without_layers_wants_none(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert redress_report(redress_capture(plain, None), None)["ok"] is True
    stray = tmp_path / "stray"
    stray.mkdir()
    got = redress_report(redress_capture(stray, layers_record()), None)
    assert got["problems"] == [
        "hazard/top: redress_layers is there, but no redress layer was requested",
        "hazard/follow: redress_layers is there, but no redress layer was requested",
    ]
    # the default of the report is "none asked for"
    default = tmp_path / "default"
    default.mkdir()
    redress_capture(default, layers_record())
    assert frames.camera_frames_report(default, ["hazard"], ["hazard"], [TOP, FOLLOW], (1280, 720), 25)["ok"] is False


def test_the_layers_and_the_water_are_checked_together_and_apart(tmp_path):
    surfaces = frames.water_surfaces({"hazards": [water()]}, "as_built")
    both = {"visual_overlays": [overlay()], "redress_layers": layers_record()}
    camera_tree(tmp_path, "hazard", "top", "top_down_fit", range(750), changes=both)
    camera_tree(tmp_path, "hazard", "follow", "follow", [3, 7], changes=both)
    got = frames.camera_frames_report(
        tmp_path, ["hazard"], ["hazard"], [TOP, FOLLOW], (1280, 720), 25, water_surfaces=surfaces, redress_layers=["humanoid"]
    )
    assert got["ok"] is True, got["problems"]
    got = frames.camera_frames_report(
        tmp_path, ["hazard"], ["hazard"], [TOP, FOLLOW], (1280, 720), 25, water_surfaces=surfaces, redress_layers=["pedestrian"]
    )
    assert [p.split(":")[0] for p in got["problems"]] == ["hazard/top", "hazard/follow"] and "redress_layers.kept" in got["problems"][0]
