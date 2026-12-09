"""side_by_side, title_card, burn_overlay and concat, on tiny synthetic clips and the real ffmpeg.

Clips are built with ``encode_frames`` from solid-colour frames; every property is read back from
the produced files (decoded frames, ``count_frames_and_secs``, ``ffmpeg -i``).
"""

from pathlib import Path

import pytest

pytest.importorskip("PIL")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from PIL import Image, ImageChops  # noqa: E402

from video.compose import (  # noqa: E402
    Cut,
    burn_overlay,
    concat,
    contact_sheet,
    seconds_to_frames,
    side_by_side,
    still_clip,
    title_card,
)
from video.encode import encode_frames, probe  # noqa: E402
from video.overlay import render_overlay_png  # noqa: E402

RED = (220, 40, 40)
BLUE = (40, 60, 220)
GREEN = (40, 200, 60)


def secs_and_frames(path):
    frames, secs = imageio_ffmpeg.count_frames_and_secs(path)
    return frames, secs


def near(pixel, rgb, tolerance=14):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, rgb, strict=True))


def _bright(image, region):
    """Mask (255 / 0) of the near-white pixels inside ``region`` (x0, y0, x1, y1)."""
    r, g, b = image.crop(region).split()
    return ImageChops.darker(ImageChops.darker(r, g), b).point(lambda v: 255 if v > 215 else 0)


def white_box(image, region):
    """Bounding box (in image coordinates) of the near-white pixels inside ``region``, else None."""
    box = _bright(image, region).getbbox()
    if box is None:
        return None
    return (box[0] + region[0], box[1] + region[1], box[2] + region[0], box[3] + region[1])


def white_count(image, region):
    return _bright(image, region).histogram()[255]


@pytest.fixture
def clip(video_root, tmp_path, write_frames):
    """Factory: ``clip(name, frames, colour)`` is a contract clip of solid-colour frames."""

    def make(name, frames, colour):
        source = write_frames(tmp_path / f"frames-{name}", frames, color=lambda n: colour)
        return encode_frames(source, video_root / "clips" / f"{name}.mp4")

    return make


# --- side_by_side --------------------------------------------------------------------------


def test_side_by_side_size(video_root, clip, ffmpeg_info):
    out = side_by_side(
        clip("l", 25, RED), clip("r", 25, BLUE), video_root / "final" / "sbs.mp4", ("A", "D")
    )
    assert out == video_root / "final" / "sbs.mp4"
    text = ffmpeg_info(out)
    assert "1280x720" in text
    assert "Video: h264" in text
    assert "yuv420p(tv, bt709, progressive)" in text
    assert "25 fps, 25 tbr" in text
    assert "Audio:" not in text
    assert text.count("Stream #") == 1
    assert secs_and_frames(out) == (25, 1.0)


def test_side_by_side_puts_each_clip_in_its_640x360_tile_on_black(
    video_root, clip, decode_frame
):
    out = side_by_side(clip("l", 10, RED), clip("r", 10, BLUE), video_root / "sbs.mp4", ("A", "D"))
    image = decode_frame(out, 3)
    assert near(image.getpixel((320, 360)), RED)  # left tile centre
    assert near(image.getpixel((960, 360)), BLUE)  # right tile centre
    assert near(image.getpixel((2, 182)), RED)  # left tile starts at (0, 180)
    assert near(image.getpixel((637, 537)), RED)  # ... and ends at (640, 540)
    assert near(image.getpixel((642, 182)), BLUE)  # right tile starts at (640, 180)
    assert near(image.getpixel((1277, 537)), BLUE)
    for point in [(320, 170), (960, 170), (320, 560), (960, 710), (2, 2), (1277, 717), (320, 540)]:
        assert max(image.getpixel(point)) < 40, point  # black above and below the tiles


def test_side_by_side_burns_each_label_above_its_own_tile(video_root, clip, decode_frame):
    out = side_by_side(
        clip("l", 10, RED),
        clip("r", 10, BLUE),
        video_root / "sbs.mp4",
        ("A", "D: iterative refinement (winner)"),
    )
    image = decode_frame(out, 0)
    left = white_box(image, (0, 0, 640, 180))
    right = white_box(image, (640, 0, 1280, 180))
    assert left is not None
    assert right is not None
    assert left[2] < 640  # the left label stays in the left half, the right one in the right half
    assert right[0] >= 640
    assert 100 <= left[1] and left[3] <= 180  # in the strip just above the tiles, not on them
    assert 100 <= right[1] and right[3] <= 180
    assert abs((left[0] + left[2]) / 2 - 320) < 8  # centred over the tile
    assert abs((right[0] + right[2]) / 2 - 960) < 8
    assert (right[2] - right[0]) > 4 * (left[2] - left[0])  # the longer label is wider
    assert white_box(image, (0, 180, 1280, 720)) is None  # nothing white on the picture or below


def test_side_by_side_pads_the_shorter_clip_with_its_last_frame(video_root, clip, decode_frame):
    out = side_by_side(clip("l", 25, RED), clip("r", 50, BLUE), video_root / "sbs.mp4", ("A", "D"))
    assert secs_and_frames(out) == (50, 2.0)  # as long as the longer clip
    last = decode_frame(out, 49)
    assert near(last.getpixel((320, 360)), RED)  # held on its last frame, not black
    assert near(last.getpixel((960, 360)), BLUE)
    assert near(decode_frame(out, 24).getpixel((320, 360)), RED)


def test_side_by_side_pads_when_the_right_clip_is_the_shorter(video_root, clip, decode_frame):
    out = side_by_side(clip("l", 50, RED), clip("r", 10, BLUE), video_root / "sbs.mp4", ("A", "D"))
    assert secs_and_frames(out) == (50, 2.0)
    assert near(decode_frame(out, 49).getpixel((960, 360)), BLUE)


def test_side_by_side_of_unequal_lengths_keeps_the_longer_clip_playing(
    video_root, tmp_path, write_frames, decode_frame
):
    shade = lambda n: (4 * n, 90, 90)  # noqa: E731
    longer = encode_frames(write_frames(tmp_path / "fl", 40, color=shade), video_root / "l.mp4")
    shorter = encode_frames(write_frames(tmp_path / "fs", 20, color=shade), video_root / "s.mp4")
    out = side_by_side(shorter, longer, video_root / "sbs.mp4", ("short", "long"))
    assert near(decode_frame(out, 39).getpixel((960, 360)), shade(39), 10)  # still moving
    assert near(decode_frame(out, 39).getpixel((320, 360)), shade(19), 10)  # held


@pytest.mark.parametrize(
    "labels",
    [("only one",), ("a", "b", "c"), ("", "b"), ("a", ""), ("a", None), "ab", None, ("a\nb", "c")],
)
def test_side_by_side_needs_two_single_line_labels(video_root, clip, labels):
    out = video_root / "sbs.mp4"
    with pytest.raises(ValueError, match="label"):
        side_by_side(clip("l", 5, RED), clip("r", 5, BLUE), out, labels)
    assert not out.exists()


def test_side_by_side_refuses_a_label_that_does_not_fit_its_tile(video_root, clip):
    out = video_root / "sbs.mp4"
    with pytest.raises(ValueError, match="fit"):
        side_by_side(clip("l", 5, RED), clip("r", 5, BLUE), out, ("A", "x" * 80))
    assert not out.exists()
    assert [p.name for p in video_root.iterdir()] == ["clips"]  # no temporary files left behind


def test_side_by_side_refuses_a_path_outside_video_root(video_root, tmp_path, clip):
    elsewhere = tmp_path / "elsewhere" / "sbs.mp4"
    with pytest.raises(ValueError, match="outside"):
        side_by_side(clip("l", 5, RED), clip("r", 5, BLUE), elsewhere, ("A", "D"))
    assert not elsewhere.parent.exists()


def test_side_by_side_threads_option(video_root, clip):
    out = side_by_side(
        clip("l", 5, RED), clip("r", 5, BLUE), video_root / "sbs.mp4", ("A", "D"), threads=1
    )
    assert secs_and_frames(out) == (5, 0.2)


# --- title_card ----------------------------------------------------------------------------


def test_title_card_duration(video_root):
    out = title_card(["SceneLab", "ISARC 2027"], video_root / "clips" / "card.mp4")
    assert secs_and_frames(out) == (100, 4.0)  # 4.0 s is the default


def test_title_card_contract(video_root, ffmpeg_info):
    out = title_card(["SceneLab"], video_root / "card.mp4", seconds=1.0)
    text = ffmpeg_info(out)
    assert "1280x720" in text
    assert "Video: h264" in text
    assert "yuv420p(tv, bt709, progressive)" in text
    assert "25 fps, 25 tbr" in text
    assert "Audio:" not in text
    assert text.count("Stream #") == 1
    assert secs_and_frames(out) == (25, 1.0)


@pytest.mark.parametrize(("seconds", "frames"), [(0.04, 1), (2.0, 50), (2.5, 63), (3.01, 75)])
def test_title_card_seconds_are_rounded_to_whole_frames(video_root, seconds, frames):
    out = title_card(["x"], video_root / f"card-{frames}.mp4", seconds=seconds)
    assert secs_and_frames(out)[0] == frames


def test_title_card_is_white_text_centred_on_a_dark_background(video_root, decode_frame):
    out = title_card(
        ["Stage 3.1 physics", "9 capabilities, real Unity recordings"],
        video_root / "card.mp4",
        seconds=0.2,
    )
    image = decode_frame(out, 2)
    for point in [(5, 5), (1275, 5), (5, 715), (1275, 715), (640, 40)]:
        assert max(image.getpixel(point)) < 60, point  # dark everywhere there is no text
    box = white_box(image, (0, 0, 1280, 720))
    assert box is not None
    assert abs((box[0] + box[2]) / 2 - 640) < 8  # centred, both ways
    assert abs((box[1] + box[3]) / 2 - 360) < 12
    assert white_count(image, (0, 0, 1280, 720)) > 800  # the text is there, not a few specks


def test_title_card_more_lines_make_a_taller_block(video_root, decode_frame):
    heights = {}
    for n in (1, 3):
        out = title_card(["Line"] * n, video_root / f"card{n}.mp4", seconds=0.2)
        box = white_box(decode_frame(out, 1), (0, 0, 1280, 720))
        heights[n] = box[3] - box[1]
    assert heights[3] > 2 * heights[1]


@pytest.mark.parametrize(
    "lines", [[], "a title", ["ok", 3], ["two\nlines"], None, ["x" * 200]]
)
def test_title_card_refuses_bad_lines(video_root, lines):
    out = video_root / "card.mp4"
    with pytest.raises(ValueError):
        title_card(lines, out)
    assert not out.exists()


def test_title_card_accepts_a_long_but_fitting_line(video_root):
    out = title_card(
        ["Stage 3.1 physics capabilities — real Unity recordings"],
        video_root / "card.mp4",
        seconds=0.2,
    )
    assert secs_and_frames(out)[0] == 5


@pytest.mark.parametrize("seconds", [0, -1.0, 0.01, float("nan"), float("inf"), True, "4"])
def test_title_card_refuses_bad_seconds(video_root, seconds):
    out = video_root / "card.mp4"
    with pytest.raises(ValueError, match="seconds"):
        title_card(["x"], out, seconds=seconds)
    assert not out.exists()


def test_title_card_refuses_a_path_outside_video_root(video_root, tmp_path):
    elsewhere = tmp_path / "elsewhere" / "card.mp4"
    with pytest.raises(ValueError, match="outside"):
        title_card(["x"], elsewhere)
    assert not elsewhere.parent.exists()


def test_title_card_leaves_no_temporary_files(video_root):
    title_card(["x"], video_root / "clips" / "card.mp4", seconds=0.2)
    assert [p.name for p in (video_root / "clips").iterdir()] == ["card.mp4"]


# --- burn_overlay --------------------------------------------------------------------------


def test_burn_overlay_lays_the_caption_over_the_whole_clip(video_root, clip, decode_frame):
    src = clip("src", 25, RED)
    png = render_overlay_png(["Outcome: SAFE_STOP_CLIFF", "Verdict: PASS"], (1280, 720), video_root / "o.png")
    out = burn_overlay(src, png, video_root / "clips" / "captioned.mp4")
    assert secs_and_frames(out) == (25, 1.0)  # same length as the source
    for index in (0, 12, 24):  # on every frame
        image = decode_frame(out, index)
        assert white_box(image, (0, 360, 640, 720)) is not None, index  # text, bottom left
        assert near(image.getpixel((1200, 100)), RED)  # the rest of the picture is untouched
    assert white_box(decode_frame(src, 0), (0, 360, 640, 720)) is None  # (it was not there before)


def test_burn_overlay_puts_every_pixel_of_the_png_where_it_is_in_the_png(
    video_root, clip, decode_frame
):
    caption = ["Capability 4", "outcome_code: REPLAY_FIDELITY"]
    png = render_overlay_png(caption, (1280, 720), video_root / "o.png")
    out = burn_overlay(clip("src", 5, RED), png, video_root / "o.mp4")
    with Image.open(png) as overlay:  # the caption alone, on black, is what the text should be
        on_black = Image.alpha_composite(Image.new("RGBA", overlay.size, (0, 0, 0, 255)), overlay)
    wanted = white_box(on_black.convert("RGB"), (0, 0, 1280, 720))
    got = white_box(decode_frame(out, 2), (0, 0, 1280, 720))
    assert wanted is not None
    assert got is not None
    assert all(abs(a - b) <= 2 for a, b in zip(got, wanted, strict=True)), (got, wanted)


def test_burn_overlay_output_contract(video_root, clip, ffmpeg_info):
    png = render_overlay_png(["x"], (1280, 720), video_root / "o.png")
    text = ffmpeg_info(burn_overlay(clip("src", 5, RED), png, video_root / "o.mp4"))
    assert "1280x720" in text
    assert "Video: h264" in text
    assert "yuv420p(tv, bt709, progressive)" in text
    assert "25 fps, 25 tbr" in text
    assert "Audio:" not in text
    assert text.count("Stream #") == 1


def test_burn_overlay_keeps_a_transparent_overlay_transparent(video_root, clip, decode_frame):
    png = render_overlay_png([], (1280, 720), video_root / "empty.png")
    out = burn_overlay(clip("src", 5, GREEN), png, video_root / "o.mp4")
    assert near(decode_frame(out, 2).getpixel((100, 650)), GREEN)


@pytest.mark.parametrize(
    ("size", "mode"),
    [((640, 360), "RGBA"), ((1280, 721), "RGBA"), ((1280, 720), "RGB"), ((1280, 720), "L")],
    ids=["small", "off-by-one", "no-alpha", "gray"],
)
def test_burn_overlay_refuses_a_png_that_is_not_1280x720_rgba(
    video_root, clip, size, mode
):
    png = video_root / "wrong.png"
    Image.new(mode, size).save(png)
    out = video_root / "o.mp4"
    with pytest.raises(ValueError, match="1280x720 RGBA"):
        burn_overlay(clip("src", 5, RED), png, out)
    assert not out.exists()


def test_burn_overlay_refuses_a_file_that_is_not_a_png(video_root, clip):
    junk = video_root / "junk.png"
    junk.write_text("not a png", encoding="utf-8")
    with pytest.raises(ValueError, match="PNG"):
        burn_overlay(clip("src", 5, RED), junk, video_root / "o.mp4")
    with pytest.raises(ValueError, match="PNG"):
        burn_overlay(clip("src", 5, RED), video_root / "missing.png", video_root / "o.mp4")


def test_burn_overlay_refuses_a_source_that_breaks_the_contract(video_root, make_video):
    png = render_overlay_png(["x"], (1280, 720), video_root / "o.png")
    small = make_video(video_root / "small.mp4", size="640x360")
    with pytest.raises(ValueError, match="size"):
        burn_overlay(small, png, video_root / "o.mp4")


def test_burn_overlay_refuses_a_path_outside_video_root(video_root, tmp_path, clip):
    png = render_overlay_png(["x"], (1280, 720), video_root / "o.png")
    elsewhere = tmp_path / "elsewhere" / "o.mp4"
    with pytest.raises(ValueError, match="outside"):
        burn_overlay(clip("src", 5, RED), png, elsewhere)
    assert not elsewhere.parent.exists()


def test_burn_overlay_can_replace_its_own_source(video_root, clip, decode_frame):
    src = clip("src", 10, RED)
    png = render_overlay_png(["Verdict: PASS"], (1280, 720), video_root / "o.png")
    burn_overlay(src, png, src)
    assert white_box(decode_frame(src, 3), (0, 360, 640, 720)) is not None
    assert secs_and_frames(src) == (10, 0.4)


# --- concat --------------------------------------------------------------------------------


def test_concat_duration(video_root, clip):
    parts = [clip("a", 25, RED), clip("b", 50, BLUE), title_card(["end"], video_root / "end.mp4")]
    out = concat(parts, video_root / "final" / "all.mp4")
    assert out == video_root / "final" / "all.mp4"
    assert secs_and_frames(out) == (175, 7.0)  # 1.0 + 2.0 + 4.0 s, not a frame more or less


def test_concat_keeps_the_order_and_every_frame(video_root, clip, decode_frame):
    out = concat(
        [clip("a", 25, RED), clip("b", 10, BLUE), clip("c", 5, GREEN)], video_root / "all.mp4"
    )
    assert secs_and_frames(out) == (40, 1.6)
    expected = {0: RED, 24: RED, 25: BLUE, 34: BLUE, 35: GREEN, 39: GREEN}
    for index, colour in expected.items():
        assert near(decode_frame(out, index).getpixel((640, 360)), colour), index


def test_concat_output_contract(video_root, clip, ffmpeg_info):
    out = concat([clip("a", 5, RED), clip("b", 5, BLUE)], video_root / "all.mp4")
    text = ffmpeg_info(out)
    assert "1280x720" in text
    assert "Video: h264" in text
    assert "yuv420p(tv, bt709, progressive)" in text
    assert "25 fps, 25 tbr" in text
    assert "Audio:" not in text
    assert text.count("Stream #") == 1
    head = out.read_bytes()[:4096]
    assert 0 <= head.find(b"moov") < head.find(b"mdat")


def test_concat_of_one_part_is_a_re_encode_of_it(video_root, clip):
    out = concat([clip("a", 12, RED)], video_root / "one.mp4")
    assert secs_and_frames(out) == (12, 0.48)


def test_concat_accepts_str_paths_and_a_generator(video_root, clip):
    parts = (str(p) for p in [clip("a", 5, RED), clip("b", 5, BLUE)])
    assert secs_and_frames(concat(parts, str(video_root / "all.mp4"))) == (10, 0.4)


def test_concat_makes_the_pixel_aspect_ratio_square(video_root, clip, make_video, ffmpeg_info):
    odd = make_video(video_root / "odd.mp4", "-vf", "setsar=2")  # passes the contract, SAR 2:1
    assert "SAR 2:1" in ffmpeg_info(odd)
    out = concat([clip("a", 5, RED), odd], video_root / "all.mp4")  # the filter needs equal SARs
    assert "SAR 1:1" in ffmpeg_info(out)
    assert secs_and_frames(out) == (5 + 25, 1.2)


def test_concat_refuses_no_parts(video_root):
    out = video_root / "all.mp4"
    with pytest.raises(ValueError, match="no parts"):
        concat([], out)
    assert not out.exists()


@pytest.mark.parametrize(
    ("kwargs", "extra", "problem"),
    [
        ({"size": "640x360"}, (), "size"),
        ({"rate": 30}, (), "fps"),
        ({}, ("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-c:a", "aac", "-shortest"), "stream"),
    ],
    ids=["size", "fps", "audio"],
)
def test_concat_refuses_a_part_that_breaks_the_contract(
    video_root, clip, make_video, kwargs, extra, problem
):
    bad = make_video(video_root / "bad.mp4", *extra, **kwargs)
    out = video_root / "all.mp4"
    with pytest.raises(ValueError, match=problem):
        concat([clip("a", 5, RED), bad], out)
    assert not out.exists()


def test_concat_refuses_a_path_outside_video_root(video_root, tmp_path, clip):
    elsewhere = tmp_path / "elsewhere" / "all.mp4"
    with pytest.raises(ValueError, match="outside"):
        concat([clip("a", 5, RED)], elsewhere)
    assert not elsewhere.parent.exists()


def test_concat_refuses_the_data_dir(video_root, clip):
    target = Path("/data/scenelab-tmp/v4-test-must-not-exist/all.mp4")
    with pytest.raises(ValueError, match="outside"):
        concat([clip("a", 5, RED)], target)
    assert not target.parent.exists()


# --- the V5 / V6 chain end to end ----------------------------------------------------------


def test_demo_frames_to_captioned_clips_to_one_film(video_root, tmp_path, write_frames):
    """960x540 frames -> window -> caption -> side by side -> title card -> concat."""
    demo = write_frames(tmp_path / "demo", 75, size=(960, 540), color=lambda n: (3 * n, 100, 50))
    cut = encode_frames(demo, video_root / "clips" / "cut.mp4", start_frame=25, end_frame=75)
    caption = render_overlay_png(["Capability 1", "outcome_code: X"], (1280, 720), video_root / "c.png")
    captioned = burn_overlay(cut, caption, video_root / "clips" / "captioned.mp4")
    pair = side_by_side(captioned, cut, video_root / "clips" / "pair.mp4", ("A", "D"))
    card = title_card(["Results"], video_root / "clips" / "card.mp4", seconds=1.0)
    film = concat([card, captioned, pair], video_root / "final" / "film.mp4")
    assert secs_and_frames(film) == (25 + 50 + 50, 5.0)
    info = probe(film)
    assert (info.width, info.height, info.fps, info.codec) == (1280, 720, 25, "h264")
    leftovers = [p.name for p in (video_root / "clips").iterdir() if p.name.startswith(".")]
    assert leftovers == []


# --- contact_sheet: stills in a grid, a label under each ------------------------------------


def still(path, colour, size=(1280, 720)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, colour).save(path)
    return path


def test_contact_sheet_is_a_grid_of_640x360_tiles_with_a_label_strip_under_each(video_root):
    colours = [RED, GREEN, BLUE, (200, 200, 40), (40, 200, 200)]
    stills = [still(video_root / "s" / f"{i}.png", c) for i, c in enumerate(colours)]
    out = contact_sheet(stills, [f"tile {i}" for i in range(5)], video_root / "sheet.png")
    with Image.open(out) as sheet:
        assert sheet.size == (1280, 3 * (360 + 28))  # two columns, three rows
        sheet = sheet.convert("RGB")
        for i, colour in enumerate(colours):
            x, y = (i % 2) * 640, (i // 2) * 388
            assert near(sheet.getpixel((x + 320, y + 180)), colour)  # the still, scaled to its tile
            assert near(sheet.getpixel((x + 639, y + 359)), colour)
        assert near(sheet.getpixel((900, 1160)), (0, 0, 0))  # the empty sixth cell is black


def test_contact_sheet_labels_are_drawn_in_the_strip_under_the_tile(video_root):
    stills = [still(video_root / "a.png", RED), still(video_root / "b.png", RED)]
    out = contact_sheet(stills, ["first label", ""], video_root / "sheet.png")
    with Image.open(out) as sheet:
        sheet = sheet.convert("RGB")
        assert white_box(sheet, (0, 360, 640, 388)) is not None  # text in the first strip
        assert white_box(sheet, (640, 360, 1280, 388)) is None  # an empty label draws nothing
        assert white_count(sheet, (0, 0, 640, 360)) == 0  # nothing is drawn on the picture


def test_contact_sheet_columns_option(video_root):
    stills = [still(video_root / f"{i}.png", RED) for i in range(3)]
    out = contact_sheet(stills, ["a", "b", "c"], video_root / "sheet.png", columns=3)
    with Image.open(out) as sheet:
        assert sheet.size == (3 * 640, 360 + 28)


def test_contact_sheet_needs_one_label_per_still_and_at_least_one_still(video_root):
    one = still(video_root / "a.png", RED)
    with pytest.raises(ValueError, match="labels"):
        contact_sheet([one, one], ["only one"], video_root / "sheet.png")
    with pytest.raises(ValueError, match="no stills"):
        contact_sheet([], [], video_root / "sheet.png")
    with pytest.raises(ValueError, match="columns"):
        contact_sheet([one], ["x"], video_root / "sheet.png", columns=0)
    assert not (video_root / "sheet.png").exists()


def test_contact_sheet_refuses_a_path_outside_video_root_and_leaves_no_temporary_file(
    video_root, tmp_path
):
    one = still(video_root / "a.png", RED)
    with pytest.raises(ValueError, match="outside"):
        contact_sheet([one], ["x"], tmp_path / "elsewhere" / "sheet.png")
    assert not (tmp_path / "elsewhere").exists()
    contact_sheet([one], ["x"], video_root / "sheet.png")
    assert sorted(p.name for p in video_root.iterdir()) == ["a.png", "sheet.png"]


# --- seconds_to_frames: the one rounding rule for every clip length in seconds ---------------


@pytest.mark.parametrize(
    ("seconds", "frames"),
    [(0.04, 1), (2.0, 50), (2.5, 63), (3.01, 75), (16.1, 403), (12.02, 301), (0.0, 0)],
)
def test_seconds_to_frames_rounds_half_a_frame_up(seconds, frames):
    assert seconds_to_frames(seconds) == frames


@pytest.mark.parametrize("seconds", [True, "3", None, float("nan"), float("inf"), -1.0])
def test_seconds_to_frames_refuses_what_is_not_a_finite_time(seconds):
    with pytest.raises(ValueError, match="seconds"):
        seconds_to_frames(seconds)


def test_title_card_has_exactly_the_frames_seconds_to_frames_says(video_root):
    # a half frame: 12.02 s is 300.5 frames; the card and the caller must agree on 301
    out = title_card(["x"], video_root / "half.mp4", seconds=12.02)
    assert secs_and_frames(out)[0] == seconds_to_frames(12.02) == 301


# --- still_clip: a picture held for some seconds -------------------------------------------


def test_still_clip_holds_a_picture_for_the_seconds_given_in_the_contract(
    video_root, tmp_path, decode_frame, ffmpeg_info
):
    png = tmp_path / "still.png"
    Image.new("RGB", (1280, 720), (30, 90, 200)).save(png)
    out = still_clip(png, video_root / "clips" / "still.mp4", 3.0)
    assert secs_and_frames(out) == (75, 3.0)
    text = ffmpeg_info(out)
    assert "1280x720" in text and "Video: h264" in text and "Audio:" not in text
    assert near(decode_frame(out, 0).getpixel((640, 360)), (30, 90, 200))
    assert near(decode_frame(out, 74).getpixel((10, 10)), (30, 90, 200))


def test_still_clip_shows_the_picture_as_it_is_up_to_the_encoders_rounding(
    video_root, tmp_path, decode_frame
):
    # a gradient and a dark patch: no brightness, contrast or tone change beyond yuv420p rounding
    image = Image.new("RGB", (1280, 720))
    image.putdata([(x * 255 // 1279, 8, 40) for _y in range(720) for x in range(1280)])
    png = tmp_path / "gradient.png"
    image.save(png)
    out = still_clip(png, video_root / "g.mp4", 0.2)
    decoded = decode_frame(out, 2)
    for x in (0, 320, 640, 960, 1279):
        assert near(decoded.getpixel((x, 100)), image.getpixel((x, 100)), tolerance=6), x


def test_still_clip_scales_another_16_9_size_up_and_refuses_the_rest(video_root, tmp_path):
    ok = tmp_path / "small.png"
    Image.new("RGB", (160, 90), (1, 2, 3)).save(ok)
    assert secs_and_frames(still_clip(ok, video_root / "small.mp4", 0.2))[0] == 5
    odd = tmp_path / "square.png"
    Image.new("RGB", (100, 100)).save(odd)
    with pytest.raises(ValueError, match="16:9"):
        still_clip(odd, video_root / "odd.mp4", 1.0)
    with pytest.raises(ValueError, match="PNG|readable"):
        still_clip(tmp_path / "missing.png", video_root / "m.mp4", 1.0)
    with pytest.raises(ValueError, match="seconds"):
        still_clip(ok, video_root / "z.mp4", 0.0)
    with pytest.raises(ValueError):
        still_clip(ok, tmp_path / "elsewhere.mp4", 1.0)  # outside VIDEO_ROOT


# --- concat of cut parts (a frame range of a clip, taken in the same re-encode) --------------------


@pytest.fixture
def ramp(video_root, tmp_path, write_frames):
    """A 40-frame contract clip whose frame n has a distinct red level (20 + 5 n)."""
    source = write_frames(tmp_path / "frames-ramp", 40, color=lambda n: (20 + 5 * n, 60, 60))
    return encode_frames(source, video_root / "clips" / "ramp.mp4")


def test_a_cut_part_is_exactly_its_frame_range(video_root, ramp, clip, decode_frame):
    out = concat([clip("a", 5, BLUE), Cut(ramp, 12, 20)], video_root / "all.mp4")
    assert secs_and_frames(out) == (25, 1.0)
    for n in (0, 9, 19):  # frames 12, 21, 31 of the ramp, after the 5 frames of the first part
        assert near(decode_frame(out, 5 + n).getpixel((640, 360)), (20 + 5 * (12 + n), 60, 60), 8), n
    assert near(decode_frame(out, 4).getpixel((640, 360)), BLUE)


def test_a_cut_part_is_a_single_re_encode_and_a_plain_part_is_unchanged(video_root, ramp):
    plain = concat([ramp], video_root / "plain.mp4")
    whole = concat([Cut(ramp, 0, 40)], video_root / "whole.mp4")
    assert whole.read_bytes() != b""
    assert secs_and_frames(whole) == (40, 1.6)
    assert secs_and_frames(plain) == (40, 1.6)
    assert plain.read_bytes() == concat([str(ramp)], video_root / "plain2.mp4").read_bytes()


@pytest.mark.parametrize(
    ("start", "count", "problem"),
    [(-1, 5, "start"), (0, 0, "count"), (0, 41, "frames"), (38, 3, "frames"), (1.5, 5, "start")],
)
def test_a_cut_outside_the_clip_is_refused(video_root, ramp, start, count, problem):
    out = video_root / "all.mp4"
    with pytest.raises(ValueError, match=problem):
        concat([Cut(ramp, start, count)], out)
    assert not out.exists()
