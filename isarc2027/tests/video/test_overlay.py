"""overlay_lines (R11: text comes from records only) and render_overlay_png."""

import itertools

import pytest

pytest.importorskip("PIL")

from PIL import Image, ImageChops  # noqa: E402

import video.overlay as overlay  # noqa: E402
import video.preflight as preflight  # noqa: E402
from video.overlay import (  # noqa: E402
    CARD_BACKGROUND,
    overlay_lines,
    render_overlay_png,
    render_text_png,
)

RECORD = {
    "outcome_code": "SAFE_STOP_CLIFF",
    "verdict": "PASS",
    "ok": True,
    "failed": False,
    "note": None,
    "selection": {"execution_index": 2, "candidate": "c-17"},
    "ratio": 0.30000000000000004,  # must never be rounded or reformatted by this module
    "executions": [
        {"outcome_code": "FIRST", "predicates": ["a", "b"]},
        {"outcome_code": "SECOND", "predicates": []},
    ],
}


# --- overlay_lines -------------------------------------------------------------------------


def test_overlay_missing_field_raises():
    with pytest.raises(KeyError):
        overlay_lines({"outcome_code": "SAFE_STOP_CLIFF"}, ["selection.execution_index"])


def test_overlay_missing_key_error_names_the_path():
    with pytest.raises(KeyError, match=r"selection\.nope"):
        overlay_lines(RECORD, ["selection.nope"])
    with pytest.raises(KeyError, match=r"outcome_code\.deeper"):  # through a scalar
        overlay_lines(RECORD, ["outcome_code.deeper"])


def test_overlay_plain_path_line_is_path_colon_value():
    assert overlay_lines(RECORD, ["outcome_code", "selection.execution_index"]) == [
        "outcome_code: SAFE_STOP_CLIFF",
        "selection.execution_index: 2",
    ]


def test_overlay_label_forms():
    lines = overlay_lines(
        RECORD,
        [
            ["Outcome", "outcome_code"],  # list
            ("Execution", "selection.execution_index"),  # tuple
            ("", "verdict"),  # empty label: just the value
        ],
    )
    assert lines == ["Outcome: SAFE_STOP_CLIFF", "Execution: 2", "PASS"]


def test_overlay_indexes_lists_with_integer_segments():
    assert overlay_lines(RECORD, ["executions.1.outcome_code"]) == [
        "executions.1.outcome_code: SECOND"
    ]
    assert overlay_lines(RECORD, [("First predicate", "executions.0.predicates.1")]) == [
        "First predicate: b"
    ]


@pytest.mark.parametrize(
    "path",
    [
        "executions.2.outcome_code",  # index out of range
        "executions.-1.outcome_code",  # negative is not an integer segment here
        "executions.first.outcome_code",  # not an index
        "executions.1.predicates.0",  # empty list
        "executions.outcome_code",
    ],
)
def test_overlay_bad_list_access_raises_keyerror(path):
    with pytest.raises(KeyError):
        overlay_lines(RECORD, [path])


def test_overlay_value_rendering():
    assert overlay_lines(RECORD, ["ok", "failed", "note"]) == [
        "ok: true",
        "failed: false",
        "note: null",
    ]
    # Plain str(): no rounding or reformatting of numbers.
    assert overlay_lines(RECORD, ["ratio"]) == ["ratio: 0.30000000000000004"]


def test_overlay_present_none_is_null_not_missing():
    assert overlay_lines({"a": {"b": None}}, ["a.b"]) == ["a.b: null"]


def test_overlay_empty_fields_gives_no_lines():
    assert overlay_lines(RECORD, []) == []


@pytest.mark.parametrize("bad", [("only-one",), ("a", "b", "c"), (1, "x"), 7, None])
def test_overlay_malformed_field_spec_raises_valueerror(bad):
    with pytest.raises(ValueError):
        overlay_lines(RECORD, [bad])


# --- render_overlay_png --------------------------------------------------------------------


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "video"
    r.mkdir()
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(r))
    return r


def _alpha_bbox(img):
    return img.getchannel("A").getbbox()


def test_render_writes_rgba_png_of_exact_size(root):
    out = root / "clips" / "x" / "overlay.png"
    got = render_overlay_png(["Outcome: SAFE_STOP_CLIFF", "Verdict: PASS"], (1280, 720), out)
    assert got == out
    with Image.open(out) as img:
        assert img.format == "PNG"
        assert img.mode == "RGBA"
        assert img.size == (1280, 720)


def test_render_is_transparent_except_a_bottom_left_block(root):
    out = root / "o.png"
    render_overlay_png(["Outcome: SAFE_STOP_CLIFF", "Verdict: PASS"], (1280, 720), out)
    with Image.open(out) as img:
        x0, y0, x1, y1 = _alpha_bbox(img)
        assert x0 > 0 and y1 < 720  # margin on the left and bottom edges
        assert x0 < 1280 / 4 and y1 > 720 * 3 / 4  # sits in the bottom-left corner
        assert x1 < 1280 / 2 and y0 > 720 / 2  # short text: small block
        assert img.getpixel((1279, 0))[3] == 0  # top-right corner untouched
        assert img.getpixel((640, 360))[3] == 0


def test_render_position_defaults_to_the_bottom_left(root):
    lines = ["Outcome: SAFE_STOP_CLIFF", "Verdict: PASS"]
    render_overlay_png(lines, (1280, 720), root / "default.png")
    render_overlay_png(lines, (1280, 720), root / "bottom.png", position="bottom")
    assert (root / "default.png").read_bytes() == (root / "bottom.png").read_bytes()


def test_render_position_top_is_the_same_block_in_the_top_left_corner(root):
    lines = ["Outcome: SAFE_STOP_CLIFF", "Verdict: PASS", "source: x"]
    render_overlay_png(lines, (1280, 720), root / "b.png")
    render_overlay_png(lines, (1280, 720), root / "t.png", position="top")
    with Image.open(root / "b.png") as bottom, Image.open(root / "t.png") as top:
        bx0, by0, bx1, by1 = _alpha_bbox(bottom)
        tx0, ty0, tx1, ty1 = _alpha_bbox(top)
        assert (tx0, tx1) == (bx0, bx1)  # still in the left corner
        assert ty0 == 720 - by1  # the margin from the top edge is the bottom one's
        assert (ty1 - ty0) == (by1 - by0)  # the same box
        assert bottom.crop((bx0, by0, bx1, by1)).tobytes() == top.crop((tx0, ty0, tx1, ty1)).tobytes()
        assert top.getpixel((1279, 719))[3] == 0 and top.getpixel((640, 700))[3] == 0


def test_render_position_top_reproduces_the_moved_box_of_the_first_montage(root):
    # The delivered physics_montage (2026-11-03) made c1's top caption by drawing the bottom one and
    # moving its alpha bounding box up. The position argument must give the very same PNG.
    lines = ["Capability 1 - Material rebound and contact attribution", "a", "b"]
    render_overlay_png(lines, (1280, 720), root / "b.png")
    with Image.open(root / "b.png") as bottom:
        box = bottom.getchannel("A").getbbox()
        moved = Image.new("RGBA", bottom.size, (0, 0, 0, 0))
        moved.paste(bottom.crop(box), (box[0], 720 - box[3]))
    render_overlay_png(lines, (1280, 720), root / "t.png", position="top")
    with Image.open(root / "t.png") as top:
        assert top.tobytes() == moved.tobytes()


def test_render_position_top_checks_that_the_text_fits_like_the_bottom(root):
    with pytest.raises(ValueError, match="fit"):
        render_overlay_png(["x" * 400], (1280, 720), root / "o.png", position="top")
    assert not (root / "o.png").exists()


@pytest.mark.parametrize("position", ["middle", "", "TOP", None, 1])
def test_render_refuses_an_unknown_position_and_writes_nothing(root, position):
    with pytest.raises(ValueError, match="position"):
        render_overlay_png(["a"], (1280, 720), root / "o.png", position=position)
    assert not (root / "o.png").exists()


def test_render_text_is_legible_white_on_dark_backing(root):
    out = root / "o.png"
    render_overlay_png(["Outcome: SAFE_STOP_CLIFF"], (1280, 720), out)
    with Image.open(out) as img:
        raw = img.tobytes()
    px = [tuple(raw[i : i + 4]) for i in range(0, len(raw), 4)]
    opaque_white = [p for p in px if p[3] > 200 and min(p[:3]) > 220]
    dark_backing = [p for p in px if 0 < p[3] < 255 and max(p[:3]) < 40]
    assert len(opaque_white) > 200  # glyph pixels exist
    assert len(dark_backing) > 1000  # a semi-transparent dark box sits behind them


def test_render_font_size_scales_with_height(root):
    heights = {}
    for h in (360, 720):
        out = root / f"o{h}.png"
        render_overlay_png(["Outcome: SAFE_STOP_CLIFF"], (h * 16 // 9, h), out)
        with Image.open(out) as img:
            x0, y0, x1, y1 = _alpha_bbox(img)
            heights[h] = y1 - y0
    assert heights[720] > 1.7 * heights[360]  # ~2x for 2x height


def test_render_more_lines_make_a_taller_block(root):
    sizes = {}
    for n in (1, 3):
        out = root / f"n{n}.png"
        render_overlay_png(["line"] * n, (1280, 720), out)
        with Image.open(out) as img:
            x0, y0, x1, y1 = _alpha_bbox(img)
            sizes[n] = y1 - y0
    assert sizes[3] > 2 * sizes[1]


def test_render_empty_lines_gives_fully_transparent_png(root):
    out = root / "empty.png"
    render_overlay_png([], (640, 360), out)
    with Image.open(out) as img:
        assert img.size == (640, 360)
        assert _alpha_bbox(img) is None


def test_render_raises_when_a_line_is_too_long(root):
    out = root / "o.png"
    with pytest.raises(ValueError, match="fit"):
        render_overlay_png(["x" * 400], (1280, 720), out)
    assert not out.exists()


def test_render_raises_when_there_are_too_many_lines(root):
    out = root / "o.png"
    with pytest.raises(ValueError, match="fit"):
        render_overlay_png(["line"] * 40, (1280, 720), out)
    assert not out.exists()


def test_render_rejects_newline_in_a_line(root):
    with pytest.raises(ValueError):
        render_overlay_png(["a\nb"], (1280, 720), root / "o.png")


@pytest.mark.parametrize("size", [(0, 720), (1280, 0), (-1, 5), (1280.5, 720), (1280,), "1280x720"])
def test_render_rejects_bad_size(root, size):
    with pytest.raises(ValueError):
        render_overlay_png(["a"], size, root / "o.png")


def test_render_refuses_path_outside_video_root(root, tmp_path):
    out = tmp_path / "elsewhere" / "o.png"
    with pytest.raises(ValueError):
        render_overlay_png(["a"], (640, 360), out)
    assert not out.exists()
    assert not out.parent.exists()  # nothing was created, not even the directory


def test_render_refuses_dotdot_escape_from_video_root(root, tmp_path):
    with pytest.raises(ValueError):
        render_overlay_png(["a"], (640, 360), str(root) + "/../o.png")
    assert not (tmp_path / "o.png").exists()


def test_render_falls_back_when_dejavu_is_missing(root, monkeypatch):
    monkeypatch.setattr(overlay, "FONT_PATH", "/nonexistent/DejaVuSans.ttf")
    out = root / "fallback.png"
    render_overlay_png(["Outcome: PASS"], (1280, 720), out)
    with Image.open(out) as img:
        assert img.size == (1280, 720)
        assert _alpha_bbox(img) is not None


# --- render_text_png (title cards, side-by-side labels) -------------------------------------


def _white_bbox(img):
    r, g, b, a = img.split()
    bright = ImageChops.darker(ImageChops.darker(r, g), ImageChops.darker(b, a))
    return bright.point(lambda v: 255 if v > 230 else 0).getbbox()


def test_text_png_writes_rgba_png_of_exact_size_with_centred_text(root):
    out = root / "t.png"
    assert render_text_png(["Stage 3.1", "Physics"], (1280, 720), out, px=36) == out
    with Image.open(out) as img:
        assert (img.format, img.mode, img.size) == ("PNG", "RGBA", (1280, 720))
        x0, y0, x1, y1 = _white_bbox(img)
        assert abs((x0 + x1) / 2 - 640) < 6
        assert abs((y0 + y1) / 2 - 360) < 10
        assert img.getpixel((5, 5)) == (0, 0, 0, 0)  # transparent by default


def test_text_png_background_fills_the_image(root):
    out = root / "t.png"
    render_text_png(["x"], (640, 360), out, px=28, background=CARD_BACKGROUND)
    with Image.open(out) as img:
        assert img.getpixel((2, 2)) == CARD_BACKGROUND
        assert img.getpixel((637, 357)) == CARD_BACKGROUND


def test_text_png_no_lines_is_just_the_background(root):
    out = root / "t.png"
    render_text_png([], (64, 36), out, px=28, background=(1, 2, 3, 255))
    with Image.open(out) as img:
        assert img.getcolors() == [(64 * 36, (1, 2, 3, 255))]


def test_text_png_font_size_follows_px(root):
    heights = {}
    for px in (20, 40):
        out = root / f"t{px}.png"
        render_text_png(["Hamburg"], (1280, 720), out, px=px)
        with Image.open(out) as img:
            _x0, y0, _x1, y1 = _white_bbox(img)
            heights[px] = y1 - y0
    assert heights[40] > 1.7 * heights[20]


@pytest.mark.parametrize(
    ("lines", "size"),
    [(["x" * 100], (640, 360)), (["a"] * 12, (640, 360)), (["tall"], (640, 30))],
)
def test_text_png_raises_when_the_text_does_not_fit(root, lines, size):
    out = root / "t.png"
    with pytest.raises(ValueError, match="fit"):
        render_text_png(lines, size, out, px=28)
    assert not out.exists()


@pytest.mark.parametrize("px", [0, -3, 12.5, "28", True])
def test_text_png_bad_px_raises(root, px):
    with pytest.raises(ValueError, match="px"):
        render_text_png(["x"], (640, 360), root / "t.png", px=px)


def test_text_png_refuses_multi_line_text_and_a_path_outside_video_root(root, tmp_path):
    with pytest.raises(ValueError, match="single line"):
        render_text_png(["a\nb"], (640, 360), root / "t.png", px=28)
    with pytest.raises(ValueError, match="outside"):
        render_text_png(["x"], (640, 360), tmp_path / "elsewhere" / "t.png", px=28)
    assert not (tmp_path / "elsewhere").exists()


# --- wrap_text and render_overlay_columns (V6: per-side captions, a verbatim paragraph) -----


REASON = (
    "Vision-1 found the robot barely legible from interior_fixed at t10/t20"
    " (metric:framing.robot_pixels) and recommended raising the robot headlight or emissive"
    " intensity. Increasing headlight intensity is a bounded visual refinement that should raise"
    " robot pixel visibility in those views while keeping all hard gates unchanged."
)


def _width(text, px):
    from PIL import ImageDraw

    draw = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    box = draw.textbbox((0, 0), text, font=overlay.load_font(px), stroke_width=max(1, round(px / 14)))
    return box[2] - min(box[0], 0)


def test_wrap_text_keeps_every_word_in_order_and_makes_lines_that_fit():
    lines = overlay.wrap_text(REASON, 1000, 36)
    assert len(lines) > 1
    assert " ".join(lines) == REASON  # nothing dropped, abbreviated, reordered or re-spelled
    assert all(_width(line, 36) <= 1000 for line in lines)
    # greedy: a line is full, the next word would not have fitted
    for line, following in itertools.pairwise(lines):
        assert _width(line + " " + following.split(" ")[0], 36) > 1000


def test_wrap_text_of_a_short_text_is_one_unchanged_line():
    assert overlay.wrap_text("H: pass", 600, 30) == ["H: pass"]
    assert overlay.wrap_text("", 600, 30) == [""]


def test_wrap_text_never_breaks_a_word_so_a_word_that_does_not_fit_raises():
    with pytest.raises(ValueError, match="does not fit"):
        overlay.wrap_text("a metric:framing.robot_pixels b", 150, 36)


@pytest.mark.parametrize("text", ["two  spaces", "a\nb", " lead", "trail ", "tab\tx"])
def test_wrap_text_refuses_whitespace_it_would_have_to_normalise(text):
    # joining the lines with one space must give the text back, or "verbatim" would be a lie
    with pytest.raises(ValueError, match="whitespace"):
        overlay.wrap_text(text, 600, 30)


@pytest.mark.parametrize("width", [0, -5, True, 12.5, None])
def test_wrap_text_checks_its_width_and_px(width):
    with pytest.raises(ValueError):
        overlay.wrap_text("x", width, 30)
    with pytest.raises(ValueError):
        overlay.wrap_text("x", 600, width)


def test_wrapped_text_renders_on_a_title_card_without_raising(root):
    lines = overlay.wrap_text(REASON, 1080, 36)
    out = render_text_png(
        ["mutation reason", "", *lines], (1280, 720), root / "card.png", px=36, background=CARD_BACKGROUND
    )
    assert out.is_file()


def test_columns_draw_one_box_per_half_and_leave_the_rest_transparent(root):
    out = root / "c.png"
    columns = [["condition: A", "H: pass", "V: abstain"], ["condition: D", "H: pass", "V: pass"]]
    assert overlay.render_overlay_columns(columns, (1280, 720), out) == out
    with Image.open(out) as img:
        assert img.mode == "RGBA" and img.size == (1280, 720)
        left = img.crop((0, 0, 640, 720)).getchannel("A").getbbox()
        right = img.crop((640, 0, 1280, 720)).getchannel("A").getbbox()
        assert left and right
        assert left[0] > 0 and right[0] > 0  # each box has a margin from its half's left edge
        assert left[3] == right[3] and left[1] == right[1]  # same top and bottom: same line count
        assert left[3] < 720 and left[1] > 540  # in the strip below the 640x360 tiles
        assert img.crop((0, 0, 1280, 540)).getchannel("A").getbbox() is None  # nothing over the picture


def test_a_one_column_overlay_is_the_ordinary_overlay_png(root):
    lines = ["Outcome: SAFE_STOP_CLIFF", "Verdict: PASS", "source: x"]
    for position in ("bottom", "top"):
        render_overlay_png(lines, (1280, 720), root / "one.png", position=position)
        overlay.render_overlay_columns([lines], (1280, 720), root / "col.png", position=position)
        assert (root / "one.png").read_bytes() == (root / "col.png").read_bytes()


def test_a_long_value_wraps_inside_its_column_instead_of_being_cut(root):
    long_value = "V: " + "verdict-word " * 9 + "end"
    out = root / "w.png"
    overlay.render_overlay_columns([[long_value], ["short"]], (1280, 720), out)
    with Image.open(out) as img:
        left = img.crop((0, 0, 640, 720)).getchannel("A").getbbox()
        assert left[2] <= 640  # the wrapped box stays in its half
        assert left[3] - left[1] > 60  # and is taller than one line


def test_columns_top_position_aligns_the_boxes_at_the_top(root):
    overlay.render_overlay_columns([["a", "b", "c"], ["a"]], (1280, 720), root / "t.png", position="top")
    with Image.open(root / "t.png") as img:
        left = img.crop((0, 0, 640, 720)).getchannel("A").getbbox()
        right = img.crop((640, 0, 1280, 720)).getchannel("A").getbbox()
        assert left[1] == right[1] and left[1] < 60 and right[3] < left[3]


@pytest.mark.parametrize(
    "columns", [[], "ab", [["a"], "b"], [["a"], [1]], [["a\nb"], ["c"]], [[], ["c"]]]
)
def test_columns_refuse_malformed_input_and_write_nothing(root, columns):
    with pytest.raises(ValueError):
        overlay.render_overlay_columns(columns, (1280, 720), root / "x.png")
    assert not (root / "x.png").exists()


def test_columns_raise_when_a_word_does_not_fit_its_column(root):
    with pytest.raises(ValueError, match="fit"):
        overlay.render_overlay_columns([["x" * 100], ["b"]], (1280, 720), root / "x.png")
    assert not (root / "x.png").exists()


def test_columns_raise_when_the_wrapped_text_is_too_tall(root):
    with pytest.raises(ValueError, match="fit"):
        overlay.render_overlay_columns([[" ".join(["word"] * 400)], ["b"]], (1280, 720), root / "x.png")


def test_columns_refuse_a_path_outside_video_root_and_an_unknown_position(root, tmp_path):
    with pytest.raises(ValueError):
        overlay.render_overlay_columns([["a"], ["b"]], (1280, 720), tmp_path / "elsewhere.png")
    with pytest.raises(ValueError, match="position"):
        overlay.render_overlay_columns([["a"], ["b"]], (1280, 720), root / "x.png", position="mid")


# --- one stroke formula, and wrapping at the size the text is drawn at ---------------------


@pytest.mark.parametrize(("px", "stroke"), [(8, 1), (14, 1), (30, 2), (36, 3), (100, 7)])
def test_stroke_for_is_the_one_outline_formula(px, stroke):
    assert overlay.stroke_for(px) == stroke == max(1, round(px / 14))


def test_columns_wrap_at_the_size_they_draw_at_on_a_small_image(root):
    # 120 px high: the text is drawn at 8 px (the minimum) while height / 24 is only 5; wrapped at
    # 5 px the line would be too wide once drawn. It must wrap at what is drawn and then fit.
    line = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron"
    out = root / "small.png"
    overlay.render_overlay_columns([[line], ["b"]], (400, 120), out)
    with Image.open(out) as img:
        left = img.crop((0, 0, 200, 120)).getchannel("A").getbbox()
        assert left is not None and left[2] <= 200 and left[3] - left[1] > 14  # wrapped to 2+ lines
    assert overlay._box_style(120).px == 8


# --- render_overlay_pair (V7: a label above and a caption below a full-width clip) ---------------


def test_overlay_pair_draws_a_box_at_the_top_left_and_one_at_the_bottom_left(root):
    out = root / "pair.png"
    lines = ["status: passed", "source: x"]
    assert overlay.render_overlay_pair(["task scene"], lines, (1280, 720), out) == out
    top = root / "top.png"
    bottom = root / "bottom.png"
    render_overlay_png(["task scene"], (1280, 720), top, position="top")
    render_overlay_png(["status: passed", "source: x"], (1280, 720), bottom, position="bottom")
    with Image.open(out) as img, Image.open(top) as t, Image.open(bottom) as b:
        assert img.mode == "RGBA" and img.size == (1280, 720)
        # exactly the two boxes of render_overlay_png, drawn together; nothing between them
        expected = Image.alpha_composite(t.convert("RGBA"), b.convert("RGBA"))
        assert ImageChops.difference(img, expected).getbbox() is None
        box = img.getchannel("A").getbbox()
        assert box[1] < 100 and box[3] > 620  # a box at each end
        middle = img.crop((0, 120, 1280, 590)).getchannel("A").getbbox()
        assert middle is None


@pytest.mark.parametrize(("top", "bottom"), [([], ["b"]), (["a"], []), ([], [])])
def test_overlay_pair_needs_both_boxes(root, top, bottom):
    with pytest.raises(ValueError, match="both"):
        overlay.render_overlay_pair(top, bottom, (1280, 720), root / "p.png")
    assert not (root / "p.png").exists()


def test_overlay_pair_refuses_boxes_that_would_overlap_and_a_path_outside_video_root(
    root, tmp_path
):
    many = [f"line {i}" for i in range(9)]
    with pytest.raises(ValueError, match="overlap"):
        overlay.render_overlay_pair(many, many, (1280, 720), root / "p.png")
    assert not (root / "p.png").exists()
    with pytest.raises(ValueError):
        overlay.render_overlay_pair(["a"], ["b"], (1280, 720), tmp_path / "outside.png")


# --- a footer: one centred line at the very bottom (V7 fix: "source: site formal run") ---------


def alpha_box(path, region):
    with Image.open(path) as img:
        return img.getchannel("A").crop(region).getbbox()


def test_a_footer_is_one_line_centred_across_the_image_below_the_boxes(root):
    columns = [
        ["status: passed | outcome_code: SAFE_STOP_PROTECTED_ACTOR"],
        ["control_outcome_code: X"],
    ]
    out = overlay.render_overlay_columns(
        columns, (1280, 720), root / "f.png", footer="source: site formal run"
    )
    left, top, right, bottom = alpha_box(out, (0, 670, 1280, 720))  # the footer strip
    assert abs((left + right) / 2 - 640) < 3 and bottom <= 720 - 4  # centred, inside the image
    boxes = alpha_box(out, (0, 0, 1280, 670))
    assert boxes[1] >= 540 and boxes[3] < 670  # under the tiles (y 180..540), above the footer
    with Image.open(out) as img:  # no box behind the footer: only the outlined text is drawn
        assert img.getpixel((20, 700))[3] == 0


def test_a_footer_does_not_change_a_caption_without_one(root):
    a = overlay.render_overlay_columns([["a", "b"], ["c"]], (1280, 720), root / "a.png")
    b = overlay.render_overlay_columns(
        [["a", "b"], ["c"]], (1280, 720), root / "b.png", footer=None
    )
    with Image.open(a) as x, Image.open(b) as y:
        assert ImageChops.difference(x, y).getbbox() is None


def test_the_pair_raises_its_bottom_box_above_a_footer(root):
    args = (["task scene"], ["status: passed"], (1280, 720))
    out = overlay.render_overlay_pair(*args, root / "p.png", footer="source: x")
    plain = overlay.render_overlay_pair(*args, root / "q.png")
    box_with = alpha_box(out, (0, 400, 100, 720))  # the left edge: the box, not the footer text
    box_without = alpha_box(plain, (0, 400, 100, 720))
    assert box_with[3] == box_without[3] - 38  # raised by band + gap - margin
    left, _top, right, bottom = alpha_box(out, (300, 670, 980, 720))  # the footer, centred
    assert abs((left + 300 + right + 300) / 2 - 640) < 3 and bottom <= 716


def test_a_footer_goes_only_with_the_bottom_position_and_must_fit(root):
    with pytest.raises(ValueError, match="bottom"):
        overlay.render_overlay_columns(
            [["a"]], (1280, 720), root / "t.png", position="top", footer="x"
        )
    with pytest.raises(ValueError, match="footer"):
        overlay.render_overlay_columns([["a"]], (1280, 720), root / "t.png", footer="x" * 200)
    with pytest.raises(ValueError, match="needs text"):
        overlay.render_overlay_columns([["a"]], (1280, 720), root / "t.png", footer="  ")
    with pytest.raises(ValueError, match="footer"):
        overlay.render_overlay_columns([["a"] * 17], (1280, 720), root / "t.png", footer="x")
    assert not (root / "t.png").exists()


def test_render_overlay_columns_takes_a_text_size_for_a_caption_of_many_lines(tmp_path, monkeypatch):
    import video.preflight as preflight

    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(tmp_path))
    columns = [["a line", "another line", "a third", "a fourth"], ["one"]]
    default = overlay.render_overlay_columns(columns, (1280, 720), tmp_path / "d.png")
    small = overlay.render_overlay_columns(columns, (1280, 720), tmp_path / "s.png", px=20)
    with Image.open(default) as d, Image.open(small) as s:
        top_default = d.getchannel("A").getbbox()[1]
        top_small = s.getchannel("A").getbbox()[1]
    assert top_small > top_default  # smaller text, a shorter box that starts lower
    for bad in (0, -3, True, 1.5):
        with pytest.raises(ValueError, match="px"):
            overlay.render_overlay_columns(columns, (1280, 720), tmp_path / "x.png", px=bad)
