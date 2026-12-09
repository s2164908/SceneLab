"""encode_frames and the shared ffmpeg plumbing, on tiny synthetic frames and the real ffmpeg.

Every property is read back from the produced file: ``count_frames_and_secs`` decodes it, and
``ffmpeg -i`` is read independently of the module's own ``probe``.
"""

import hashlib
import json
import os
from pathlib import Path

import pytest

pytest.importorskip("PIL")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from video.encode import (  # noqa: E402
    UNITY_FIRST_FRAME_REASON,
    VideoInfo,
    encode_frames,
    extract_frame,
    first_frame_rule,
    frames_input,
    probe,
    require_contract,
    run_ffmpeg,
    unity_window,
)


def secs_and_frames(path):
    frames, secs = imageio_ffmpeg.count_frames_and_secs(path)
    return frames, secs


def red_by_frame(n):
    return (8 * n, 80, 160)  # frame n is recognisable by its red channel (n < 30)


def near(pixel, rgb, tolerance=8):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, rgb, strict=True))


# --- the headline: 50 frames are exactly 2.0 s ---------------------------------------------


def test_encode_duration(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 50)
    out = video_root / "clips" / "fifty.mp4"
    got = encode_frames(frames, out)
    assert got == out
    assert secs_and_frames(out) == (50, 2.0)


def test_encode_returns_a_path_for_str_arguments(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    out = video_root / "str.mp4"
    assert encode_frames(str(frames), str(out)) == out


# --- the output contract -------------------------------------------------------------------


def test_encode_output_contract(video_root, tmp_path, write_frames, ffmpeg_info):
    out = encode_frames(write_frames(tmp_path / "frames", 10), video_root / "c.mp4")
    text = ffmpeg_info(out)
    assert text.count("Stream #") == 1  # one stream, and
    assert "Audio:" not in text  # ... no audio
    assert "Video: h264" in text
    assert "yuv420p(tv, bt709, progressive)" in text  # limited range, BT.709, fully tagged
    assert "1280x720" in text
    assert "SAR 1:1" in text
    assert "25 fps, 25 tbr" in text  # constant frame rate
    assert "Lavf" not in text  # no muxer version stamp (bitexact)
    head = out.read_bytes()[:4096]
    assert 0 <= head.find(b"moov") < head.find(b"mdat")  # +faststart: the index comes first


def test_encode_frame_timestamps_are_evenly_spaced_at_25_fps(video_root, tmp_path, write_frames):
    import re
    import subprocess

    out = encode_frames(write_frames(tmp_path / "frames", 30), video_root / "cfr.mp4")
    shown = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(out),
         "-vf", "showinfo", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    times = [float(t) for t in re.findall(r"pts_time:([0-9.]+)", shown)]
    assert len(times) == 30
    assert times == pytest.approx([n * 0.04 for n in range(30)], abs=1e-6)


def test_encode_scales_960x540_demo_frames_up_to_1280x720(
    video_root, tmp_path, write_frames, ffmpeg_info
):
    frames = write_frames(tmp_path / "demo", 10, size=(960, 540))  # the 3.1 demo frame size
    out = encode_frames(frames, video_root / "up.mp4")
    assert "1280x720" in ffmpeg_info(out)
    assert secs_and_frames(out) == (10, 0.4)


def test_encode_keeps_1280x720_frames_as_they_are(video_root, tmp_path, write_frames, ffmpeg_info):
    frames = write_frames(tmp_path / "native", 5, size=(1280, 720))
    out = encode_frames(frames, video_root / "native.mp4")
    assert "1280x720" in ffmpeg_info(out)
    assert secs_and_frames(out) == (5, 0.2)


def test_encode_colours_survive_the_round_trip(video_root, tmp_path, write_frames, decode_frame):
    # A saturated mid-tone moves a lot if the encode and the BT.709 tag disagree on the matrix.
    colour = (200, 80, 40)
    frames = write_frames(tmp_path / "frames", 5, color=lambda n: colour)
    image = decode_frame(encode_frames(frames, video_root / "col.mp4"), 2)
    assert image.size == (1280, 720)
    assert near(image.getpixel((640, 360)), colour, 10)


# --- frame window --------------------------------------------------------------------------


def test_encode_window_cuts_frames_by_their_numbers(
    video_root, tmp_path, write_frames, decode_frame
):
    frames = write_frames(tmp_path / "frames", 30, color=red_by_frame)
    out = encode_frames(frames, video_root / "win.mp4", start_frame=10, end_frame=20)
    assert secs_and_frames(out) == (10, 0.4)  # frames 10..19, end exclusive
    assert near(decode_frame(out, 0).getpixel((640, 360)), red_by_frame(10), 5)
    assert near(decode_frame(out, 9).getpixel((640, 360)), red_by_frame(19), 5)


def test_encode_window_with_only_a_start_runs_to_the_last_frame(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 30)
    out = encode_frames(frames, video_root / "tail.mp4", start_frame=25)
    assert secs_and_frames(out) == (5, 0.2)


def test_encode_window_with_only_an_end_starts_at_the_first_frame(
    video_root, tmp_path, write_frames
):
    frames = write_frames(tmp_path / "frames", 30)
    out = encode_frames(frames, video_root / "head.mp4", end_frame=5)
    assert secs_and_frames(out) == (5, 0.2)


def test_encode_sequence_need_not_start_at_zero(video_root, tmp_path, write_frames, decode_frame):
    frames = write_frames(tmp_path / "frames", 5, start=100, color=lambda n: (n, 90, 90))
    out = encode_frames(frames, video_root / "late.mp4")
    assert secs_and_frames(out) == (5, 0.2)
    assert near(decode_frame(out, 0).getpixel((640, 360)), (100, 90, 90), 6)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (10, 10),  # empty
        (10, 5),  # backwards
        (-1, 5),
        (0, 31),  # beyond the last frame: frame 30 does not exist
        (31, 40),
        (0.5, 5),
        (True, 5),
    ],
)
def test_encode_bad_window_is_refused(video_root, tmp_path, write_frames, start, end):
    frames = write_frames(tmp_path / "frames", 30)
    out = video_root / "bad.mp4"
    with pytest.raises(ValueError):
        encode_frames(frames, out, start_frame=start, end_frame=end)
    assert not out.exists()


# --- input checks --------------------------------------------------------------------------


def test_encode_refuses_a_gap_in_the_sequence(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 10)
    (frames / "frame_000005.png").unlink()
    out = video_root / "gap.mp4"
    with pytest.raises(ValueError, match="frame 5 is missing"):
        encode_frames(frames, out)  # ffmpeg alone would stop at the gap and call it done
    assert not out.exists()
    assert secs_and_frames(encode_frames(frames, out, start_frame=6)) == (4, 0.16)  # past the gap


def test_encode_refuses_an_empty_or_missing_frames_dir(video_root, tmp_path):
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty" / "frames.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="no frame_"):
        encode_frames(tmp_path / "empty", video_root / "e.mp4")
    with pytest.raises(ValueError, match="not a directory"):
        encode_frames(tmp_path / "missing", video_root / "m.mp4")


def test_encode_refuses_non_16_9_frames_instead_of_distorting_them(
    video_root, tmp_path, write_frames
):
    frames = write_frames(tmp_path / "square", 5, size=(100, 100))
    out = video_root / "sq.mp4"
    with pytest.raises(ValueError, match="16:9"):
        encode_frames(frames, out)
    assert not out.exists()


def test_encode_refuses_frames_of_mixed_sizes(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5, size=(96, 54))
    write_frames(tmp_path / "other", 1, size=(192, 108))
    (tmp_path / "other" / "frame_000000.png").replace(frames / "frame_000002.png")
    with pytest.raises(ValueError, match="sizes"):
        encode_frames(frames, video_root / "mixed.mp4")


def test_encode_refuses_a_file_that_is_not_a_png(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    (frames / "frame_000003.png").write_bytes(b"not a png at all, just text bytes")
    with pytest.raises(ValueError, match="not a PNG"):
        encode_frames(frames, video_root / "x.mp4")


def test_encode_refuses_a_directory_name_with_a_percent_sign(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "100%done", 5)  # ffmpeg would read it as a pattern
    with pytest.raises(ValueError, match="%"):
        encode_frames(frames, video_root / "p.mp4")


def test_encode_ignores_files_that_are_not_frames(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    (frames / "frames.json").write_text(json.dumps({"fps": 25, "count": 5}), encoding="utf-8")
    (frames / "notes.txt").write_text("hi", encoding="utf-8")
    (frames / "frame_1.png").write_bytes(b"x")  # not frame_<6 digits>.png
    assert secs_and_frames(encode_frames(frames, video_root / "ok.mp4")) == (5, 0.2)


# --- fps: no hidden change of playing speed ------------------------------------------------


@pytest.mark.parametrize("fps", [30, 50, 12.5, 0, -25, True, "25"])
def test_encode_refuses_an_fps_other_than_25(video_root, tmp_path, write_frames, fps):
    frames = write_frames(tmp_path / "frames", 5)
    out = video_root / "fps.mp4"
    with pytest.raises(ValueError, match="fps"):
        encode_frames(frames, out, fps=fps)
    assert not out.exists()


def test_encode_accepts_25_as_an_int_or_a_float(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    assert secs_and_frames(encode_frames(frames, video_root / "a.mp4", fps=25)) == (5, 0.2)
    assert secs_and_frames(encode_frames(frames, video_root / "b.mp4", fps=25.0)) == (5, 0.2)


def test_encode_refuses_frames_that_were_captured_at_another_rate(
    video_root, tmp_path, write_frames
):
    # 50 fps frames written out at 25 fps would play at half speed with nothing on screen saying so.
    frames = write_frames(tmp_path / "frames", 5)
    (frames / "frames.json").write_text(json.dumps({"fps": 50, "count": 5}), encoding="utf-8")
    out = video_root / "slow.mp4"
    with pytest.raises(ValueError, match="50"):
        encode_frames(frames, out)
    assert not out.exists()


def test_encode_refuses_an_unreadable_frames_json(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    (frames / "frames.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="frames.json"):
        encode_frames(frames, video_root / "j.mp4")


@pytest.mark.parametrize("text", ["[]", "null", "5", '"count"', "[25]", "true"])
def test_encode_refuses_a_frames_json_that_is_not_an_object(video_root, tmp_path, write_frames, text):
    # valid JSON, but not what Unity writes: it must not switch the fps and count checks off
    frames = write_frames(tmp_path / "frames", 5)
    (frames / "frames.json").write_text(text, encoding="utf-8")
    out = video_root / "list.mp4"
    with pytest.raises(ValueError, match="not a JSON object"):
        encode_frames(frames, out)
    assert not out.exists()


# R19: Unity writes the frame count into frames.json; a sequence that is shorter (or longer) than it
# says was cut off or has strays in it, and a window that happens to lie inside the surviving part
# must not hide that.


def test_encode_refuses_a_sequence_shorter_than_frames_json_says(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 8)
    (frames / "frames.json").write_text(json.dumps({"fps": 25, "count": 10}), encoding="utf-8")
    out = video_root / "short.mp4"
    # The window 0..5 lies inside the 8 frames that exist: without the cross-check it would encode.
    with pytest.raises(ValueError, match=r"frames\.json.*count 10.*8"):
        encode_frames(frames, out, start_frame=0, end_frame=5)
    assert list(video_root.iterdir()) == []


def test_encode_refuses_a_sequence_longer_than_frames_json_says(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 8)
    (frames / "frames.json").write_text(json.dumps({"fps": 25, "count": 6}), encoding="utf-8")
    with pytest.raises(ValueError, match=r"count 6.*8"):
        encode_frames(frames, video_root / "long.mp4", start_frame=0, end_frame=5)


def test_encode_accepts_a_sequence_that_matches_frames_json(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 8)
    (frames / "frames.json").write_text(json.dumps({"fps": 25, "count": 8}), encoding="utf-8")
    assert secs_and_frames(encode_frames(frames, video_root / "ok.mp4")) == (8, 0.32)
    # ... also for a window that is only part of it, and for a sequence that does not start at 0
    assert secs_and_frames(
        encode_frames(frames, video_root / "win.mp4", start_frame=2, end_frame=5)
    ) == (3, 0.12)


def test_encode_count_check_does_not_need_the_sequence_to_start_at_zero(
    video_root, tmp_path, write_frames
):
    frames = write_frames(tmp_path / "frames", 6, start=100)
    (frames / "frames.json").write_text(json.dumps({"fps": 25, "count": 6}), encoding="utf-8")
    assert secs_and_frames(encode_frames(frames, video_root / "late.mp4"))[0] == 6


def test_encode_without_a_count_in_frames_json_is_unchanged(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    (frames / "frames.json").write_text(json.dumps({"fps": 25}), encoding="utf-8")
    assert secs_and_frames(encode_frames(frames, video_root / "nocount.mp4")) == (5, 0.2)


@pytest.mark.parametrize("count", ["5", 5.0, True, None, [5]])
def test_encode_refuses_a_count_that_is_not_an_integer(video_root, tmp_path, write_frames, count):
    # 5 frames and a "5" or True that merely compares equal: the type is part of the check
    frames = write_frames(tmp_path / "frames", 1 if count is True else 5)
    (frames / "frames.json").write_text(json.dumps({"fps": 25, "count": count}), encoding="utf-8")
    with pytest.raises(ValueError, match="count"):
        encode_frames(frames, video_root / "odd.mp4")


# --- V11d: the first-frame rule (Unity's first captured frame is not rendered) ------------------


def white_then_red(n):
    """Frame 0 white (Unity's unrendered first frame), every other frame told apart by its red."""
    return (255, 255, 255) if n == 0 else (8 * n, 80, 160)


def centre(image):
    return image.getpixel((640, 360))


def test_a_unity_capture_shows_frame_1_in_place_of_frame_0(video_root, tmp_path, write_frames, decode_frame):
    frames = write_frames(tmp_path / "frames", 12, color=white_then_red)
    out = encode_frames(frames, video_root / "unity.mp4", unity_capture=True)
    assert secs_and_frames(out) == (12, 0.48)  # the count and the timing are unchanged
    assert near(centre(decode_frame(out, 0)), white_then_red(1), 5)  # frame 1's content, not white
    for k in (1, 2, 5, 11):  # every other position is its own recorded frame
        assert near(centre(decode_frame(out, k)), white_then_red(k), 5), k
    # the frames on disk are untouched: frame 0 is still the white one
    from PIL import Image

    assert Image.open(frames / "frame_000000.png").getpixel((0, 0)) == (255, 255, 255)


def test_a_unity_window_that_starts_later_is_unchanged(video_root, tmp_path, write_frames, decode_frame):
    frames = write_frames(tmp_path / "frames", 12, color=white_then_red)
    out = encode_frames(frames, video_root / "late.mp4", start_frame=5, end_frame=10, unity_capture=True)
    assert secs_and_frames(out) == (5, 0.2)
    assert near(centre(decode_frame(out, 0)), white_then_red(5), 5)
    assert near(centre(decode_frame(out, 4)), white_then_red(9), 5)
    assert first_frame_rule(5) == {}


def test_a_call_that_is_not_a_unity_capture_is_never_altered(video_root, tmp_path, write_frames, decode_frame):
    frames = write_frames(tmp_path / "frames", 12, color=white_then_red)
    out = encode_frames(frames, video_root / "plain.mp4")  # tests, cards: the default
    assert secs_and_frames(out) == (12, 0.48)
    assert near(centre(decode_frame(out, 0)), (255, 255, 255), 5)
    assert near(centre(decode_frame(out, 1)), white_then_red(1), 5)


def test_the_rule_is_the_episodes_own_first_frame(video_root, tmp_path, write_frames, decode_frame):
    # an episode numbered from 100: its frame 100 is the first captured one, 101 is shown instead
    colour = lambda n: (255, 255, 255) if n == 100 else (8 * (n - 100), 80, 160)  # noqa: E731
    frames = write_frames(tmp_path / "frames", 6, start=100, color=colour)
    out = encode_frames(frames, video_root / "late-numbers.mp4", unity_capture=True)
    assert secs_and_frames(out) == (6, 0.24)
    assert near(centre(decode_frame(out, 0)), colour(101), 5)
    assert first_frame_rule(100, 100) == {"first_frame_shown_as": 101, "first_frame_reason": UNITY_FIRST_FRAME_REASON}


def test_a_one_frame_window_from_frame_0_shows_frame_1_and_needs_it(video_root, tmp_path, write_frames, decode_frame):
    frames = write_frames(tmp_path / "frames", 3, color=white_then_red)
    out = encode_frames(frames, video_root / "one.mp4", end_frame=1, unity_capture=True)
    assert secs_and_frames(out) == (1, 0.04)
    assert near(centre(decode_frame(out, 0)), white_then_red(1), 5)
    lone = write_frames(tmp_path / "lone", 1, color=white_then_red)
    with pytest.raises(ValueError, match="frame 1 is missing"):
        encode_frames(lone, video_root / "lone.mp4", unity_capture=True)


def test_first_frame_rule_and_frames_input():
    assert first_frame_rule(0) == {"first_frame_shown_as": 1, "first_frame_reason": UNITY_FIRST_FRAME_REASON}
    assert "not rendered" in UNITY_FIRST_FRAME_REASON and "V11c (c)1" in UNITY_FIRST_FRAME_REASON
    assert first_frame_rule(1) == {}


def test_unity_window_gives_the_opt_in_and_the_provenance_from_the_frames_on_disk(tmp_path, write_frames):
    """One statement for the encode flag and the record (V11d fix round 1): the episode's own first
    frame is read from disk, so an episode numbered from 100 is not taken to start at 0."""
    late = write_frames(tmp_path / "late", 3, start=100)
    assert unity_window(late, 100) == (True, {"first_frame_shown_as": 101, "first_frame_reason": UNITY_FIRST_FRAME_REASON})
    assert unity_window(late, 101) == (True, {})
    assert unity_window(late, 0).provenance == {}  # not this episode's first frame
    assert unity_window(write_frames(tmp_path / "zero", 3), 0).provenance["first_frame_shown_as"] == 1
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="no frame"):
        unity_window(tmp_path / "empty", 0)


def test_frames_input_reads_from_the_next_frame_only_for_a_unity_capture(tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 4)
    args, opening = frames_input(frames, 0)
    assert args[args.index("-start_number") + 1] == "0" and opening == ""
    args, opening = frames_input(frames, 0, unity_capture=True)
    assert args[args.index("-start_number") + 1] == "1" and opening == "tpad=start=1:start_mode=clone,"
    args, opening = frames_input(frames, 2, unity_capture=True)
    assert args[args.index("-start_number") + 1] == "2" and opening == ""
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="no frame"):
        frames_input(tmp_path / "empty", 0, unity_capture=True)


# --- crf, threads --------------------------------------------------------------------------


def test_encode_crf_changes_the_size(video_root, tmp_path, write_frames):
    from PIL import Image

    frames = tmp_path / "noisy"
    frames.mkdir()
    for n in range(10):  # noise, so that the quality setting has something to cost
        image = Image.effect_noise((192, 108), 60).convert("RGB")
        image.save(frames / f"frame_{n:06d}.png")
    fine = encode_frames(frames, video_root / "fine.mp4", crf=10).stat().st_size
    coarse = encode_frames(frames, video_root / "coarse.mp4", crf=36).stat().st_size
    assert fine > 2 * coarse


@pytest.mark.parametrize("crf", [-1, 52, 14.5, "14", True])
def test_encode_bad_crf_is_refused(video_root, tmp_path, write_frames, crf):
    frames = write_frames(tmp_path / "frames", 3)
    with pytest.raises(ValueError, match="crf"):
        encode_frames(frames, video_root / "crf.mp4", crf=crf)


def test_encode_threads_option_limits_ffmpeg_and_changes_nothing_else(
    video_root, tmp_path, write_frames
):
    frames = write_frames(tmp_path / "frames", 10)
    out = encode_frames(frames, video_root / "t1.mp4", threads=1)
    assert secs_and_frames(out) == (10, 0.4)


@pytest.mark.parametrize("threads", [0, -2, 1.5, "2", True])
def test_encode_bad_threads_is_refused(video_root, tmp_path, write_frames, threads):
    frames = write_frames(tmp_path / "frames", 3)
    with pytest.raises(ValueError, match="threads"):
        encode_frames(frames, video_root / "th.mp4", threads=threads)


def test_encode_is_deterministic(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 10, color=red_by_frame)
    first = encode_frames(frames, video_root / "d1.mp4", threads=1)
    second = encode_frames(frames, video_root / "d2.mp4", threads=1)
    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(
        second.read_bytes()
    ).hexdigest()


# --- where it writes -----------------------------------------------------------------------


def test_encode_refuses_a_path_outside_video_root(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    elsewhere = tmp_path / "elsewhere" / "x.mp4"
    with pytest.raises(ValueError, match="outside"):
        encode_frames(frames, elsewhere)
    assert not elsewhere.parent.exists()  # nothing was created, not even the directory


def test_encode_refuses_the_data_dir(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 5)
    target = Path("/data/scenelab-tmp/v4-test-must-not-exist/x.mp4")
    with pytest.raises(ValueError, match="outside"):
        encode_frames(frames, target)
    assert not target.parent.exists()


def test_encode_creates_missing_output_directories(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 3)
    out = encode_frames(frames, video_root / "a" / "b" / "c.mp4")
    assert out.is_file()


def test_encode_replaces_an_existing_file_and_leaves_no_temporary_one(
    video_root, tmp_path, write_frames
):
    out = video_root / "again.mp4"
    out.write_bytes(b"old")
    encode_frames(write_frames(tmp_path / "frames", 5), out)
    assert secs_and_frames(out) == (5, 0.2)
    assert [p.name for p in video_root.iterdir()] == ["again.mp4"]


def test_a_failed_encode_leaves_no_output_and_no_temporary_file(video_root, tmp_path, write_frames):
    frames = write_frames(tmp_path / "frames", 10)
    broken = frames / "frame_000004.png"
    broken.write_bytes(broken.read_bytes()[:40])  # a valid header, then nothing
    out = video_root / "broken.mp4"
    # Without -xerror ffmpeg exits 0 here and repeats frame 3 in place of frame 4: 10 good-looking
    # frames, one of them wrong.
    with pytest.raises(RuntimeError, match="Invalid data"):
        encode_frames(frames, out)
    assert list(video_root.iterdir()) == []


# --- probe / require_contract --------------------------------------------------------------


def test_probe_reads_a_contract_clip(video_root, tmp_path, write_frames):
    out = encode_frames(write_frames(tmp_path / "frames", 50), video_root / "p.mp4")
    info = probe(out)
    assert isinstance(info, VideoInfo)
    assert (info.codec, info.pix_fmt) == ("h264", "yuv420p")
    assert (info.width, info.height) == (1280, 720)
    assert (info.fps, info.tbr) == (25, 25)
    assert info.duration == 2.0
    assert info.frames == 50
    assert info.streams == ("Video",)
    assert info.tags == ("tv", "bt709", "progressive")
    assert require_contract(out) == info


def test_probe_refuses_what_is_not_a_video(tmp_path):
    text = tmp_path / "x.mp4"
    text.write_text("this is not a video", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot read"):
        probe(text)
    with pytest.raises(ValueError, match="cannot read"):
        probe(tmp_path / "missing.mp4")


@pytest.mark.parametrize(
    ("kwargs", "extra", "problem"),
    [
        ({"size": "640x360"}, (), "size"),
        ({"rate": 30}, (), "fps"),
        ({}, ("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-c:a", "aac", "-shortest"), "stream"),
    ],
    ids=["size", "fps", "audio"],
)
def test_require_contract_names_what_is_off(tmp_path, make_video, kwargs, extra, problem):
    clip = make_video(tmp_path / "bad.mp4", *extra, **kwargs)
    with pytest.raises(ValueError, match=problem):
        require_contract(clip)


def test_require_contract_refuses_another_codec(tmp_path, make_video):
    clip = tmp_path / "mpeg4.mp4"
    import subprocess

    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=1",
            "-c:v", "mpeg4", str(clip),
        ],
        check=True,
        capture_output=True,
    )
    with pytest.raises(ValueError, match="codec"):
        require_contract(clip)


# --- run_ffmpeg: what it guarantees about the file it writes -------------------------------

FIVE_FRAMES = ["-f", "lavfi", "-i", "color=c=red:size=1280x720:rate=25:duration=0.2"]


def test_run_ffmpeg_writes_the_contract_clip(video_root):
    out = run_ffmpeg(FIVE_FRAMES, video_root / "five.mp4", frames=5)
    assert secs_and_frames(out) == (5, 0.2)
    assert require_contract(out).frames == 5


def test_run_ffmpeg_refuses_a_file_with_another_frame_count(video_root):
    out = video_root / "five.mp4"
    with pytest.raises(RuntimeError, match="expected 6"):
        run_ffmpeg(FIVE_FRAMES, out, frames=6)
    assert list(video_root.iterdir()) == []


def test_run_ffmpeg_refuses_a_file_that_breaks_the_contract(video_root):
    out = video_root / "small.mp4"  # the output options do not scale: this one comes out 640x360
    small = ["-f", "lavfi", "-i", "color=c=red:size=640x360:rate=25:duration=0.2"]
    with pytest.raises(RuntimeError, match="size 640x360"):
        run_ffmpeg(small, out, frames=5)
    assert list(video_root.iterdir()) == []


def test_run_ffmpeg_failure_keeps_the_old_file(video_root):
    out = video_root / "keep.mp4"
    out.write_bytes(b"old")
    with pytest.raises(RuntimeError, match="ffmpeg failed"):
        run_ffmpeg(["-i", str(video_root / "missing.mp4")], out, frames=1)
    assert out.read_bytes() == b"old"
    assert [p.name for p in video_root.iterdir()] == ["keep.mp4"]


def test_run_ffmpeg_survives_ffmpeg_messages_that_are_not_utf8(video_root):
    # R19: ffmpeg echoes the bytes of a file name in its error message. A name that is not UTF-8
    # used to raise UnicodeDecodeError out of subprocess.run, hiding ffmpeg's own message.
    out = video_root / "bad-name.mp4"
    missing = video_root / os.fsdecode(b"missing-\xff\xfe.mp4")
    with pytest.raises(RuntimeError, match="ffmpeg failed") as caught:
        run_ffmpeg(["-i", str(missing)], out, frames=1)
    assert "No such file" in str(caught.value)
    assert not out.exists()


def test_run_ffmpeg_refuses_a_path_outside_video_root(video_root, tmp_path):
    with pytest.raises(ValueError, match="outside"):
        run_ffmpeg(FIVE_FRAMES, tmp_path / "elsewhere" / "x.mp4", frames=5)
    assert not (tmp_path / "elsewhere").exists()


# --- extract_frame: one frame of a clip as a PNG --------------------------------------------


def test_extract_frame_is_the_decoded_frame_at_that_index(video_root, tmp_path, write_frames):
    from PIL import Image

    frames = write_frames(tmp_path / "frames", 12, color=lambda n: (8 * n, 80, 160))
    clip = encode_frames(frames, video_root / "c.mp4")
    out = extract_frame(clip, 7, video_root / "stills" / "f7.png")
    with Image.open(out) as image:
        assert image.size == (1280, 720)
        assert near(image.convert("RGB").getpixel((640, 360)), (56, 80, 160), tolerance=12)
    other = extract_frame(clip, 2, video_root / "stills" / "f2.png")
    with Image.open(other) as image:
        assert near(image.convert("RGB").getpixel((640, 360)), (16, 80, 160), tolerance=12)
    assert sorted(p.name for p in (video_root / "stills").iterdir()) == ["f2.png", "f7.png"]


def test_extract_frame_past_the_end_is_an_error_and_leaves_nothing(video_root, tmp_path, write_frames):
    clip = encode_frames(write_frames(tmp_path / "frames", 5), video_root / "c.mp4")
    with pytest.raises(RuntimeError, match="no frame 9"):
        extract_frame(clip, 9, video_root / "s.png")
    assert [p.name for p in video_root.iterdir()] == ["c.mp4"]


def test_extract_frame_refuses_a_path_outside_video_root_and_a_bad_index(video_root, tmp_path, write_frames):
    clip = encode_frames(write_frames(tmp_path / "frames", 5), video_root / "c.mp4")
    with pytest.raises(ValueError, match="outside"):
        extract_frame(clip, 1, tmp_path / "elsewhere" / "s.png")
    assert not (tmp_path / "elsewhere").exists()
    for bad in (-1, True, 1.5, "2"):
        with pytest.raises(ValueError, match="index"):
            extract_frame(clip, bad, video_root / "s.png")
