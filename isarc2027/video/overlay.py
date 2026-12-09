"""On-screen text for the demo clips.

``overlay_lines`` turns fields of a record (run record, gate record, readout, derived json) into
text lines: the wording of values comes from the record, never typed here, and numbers are
never rounded or reformatted. ``render_overlay_png`` draws such lines as a transparent PNG to
be laid over the video (so ffmpeg's drawtext is not needed); ``render_overlay_columns`` draws one
such box per column (a caption under each half of a side-by-side clip); ``render_text_png`` draws
centred text in the same style, for title cards and the labels of a side-by-side clip.
``wrap_text`` breaks a text into lines that fit a width without changing a word (for a record's
sentence on a title card, or a long value in a column).
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final, NamedTuple

from PIL import Image, ImageDraw, ImageFont

from video.preflight import check_output_path

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
CARD_BACKGROUND: Final = (16, 18, 24, 255)  # a title card's opaque dark background (RGBA)

_INDEX = re.compile(r"[0-9]+")


def _lookup(record: Any, path: str) -> Any:
    """Walk a dotted path: names index mappings, non-negative integers index lists."""
    value = record
    for segment in path.split("."):
        if isinstance(value, Mapping) and segment in value:
            value = value[segment]
        elif (
            isinstance(value, Sequence)
            and not isinstance(value, (str, bytes))
            and _INDEX.fullmatch(segment)
            and int(segment) < len(value)
        ):
            value = value[int(segment)]
        else:
            raise KeyError(path)
    return value


def _text(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _label_and_path(field: Any) -> tuple[str, str]:
    if isinstance(field, str):
        return field, field  # a plain path is its own label
    if isinstance(field, Sequence) and len(field) == 2 and all(isinstance(x, str) for x in field):
        return field[0], field[1]
    raise ValueError(f"overlay field must be a dotted path or a (label, path) pair: {field!r}")


def overlay_lines(record: Mapping[str, Any], fields: Iterable[Any]) -> list[str]:
    """One line per field: ``"<label>: <value>"``, or just the value when the label is empty.

    A field is a dotted path (its own label) or a ``(label, path)`` pair. A missing key or
    index raises KeyError naming the path.
    """
    lines = []
    for field in fields:
        label, path = _label_and_path(field)
        value = _text(_lookup(record, path))
        lines.append(f"{label}: {value}" if label else value)
    return lines


def load_font(px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """The overlay font at ``px`` pixels: DejaVu Sans, or Pillow's default when it is missing."""
    try:
        return ImageFont.truetype(FONT_PATH, px)
    except OSError:
        return ImageFont.load_default(size=px)


def stroke_for(px: int) -> int:
    """The width of the dark outline of text drawn at ``px`` pixels: the one formula every
    drawing and every measuring of text in this module uses."""
    return max(1, round(px / 14))


def _check_size(size: Any) -> tuple[int, int]:
    try:
        width, height = size
    except (TypeError, ValueError):
        raise ValueError(f"size must be (width, height): {size!r}") from None
    for v in (width, height):
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
            raise ValueError(f"size must be two positive integers: {size!r}")
    return width, height


def _check_lines(lines: Sequence[str]) -> None:
    if any("\n" in line or "\r" in line for line in lines):
        raise ValueError("each overlay line must be a single line of text")


def _positive_int(name: str, value: Any) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{name} must be a positive integer: {value!r}")
    return value


def wrap_text(text: str, max_width: int, px: int) -> list[str]:
    """Break ``text`` into lines at spaces, each at most ``max_width`` pixels wide in the overlay's
    font at ``px`` pixels (stroke included), as many words per line as fit.

    The words are the text's own, in order: ``" ".join(wrap_text(t, w, p)) == t``. For that to
    hold the text must be single-spaced (no tabs, newlines, doubled or leading/trailing spaces:
    ValueError "whitespace"), and a word is never broken, so one that is wider than ``max_width``
    raises ValueError ("does not fit"). The empty text is one empty line.
    """
    if not isinstance(text, str):
        raise ValueError(f"text must be a string: {text!r}")
    _positive_int("max_width", max_width)
    _positive_int("px", px)
    words = text.split()
    if " ".join(words) != text:
        raise ValueError(
            f"wrapping would change the whitespace of the text (it must be single-spaced): {text!r}"
        )
    if not words:
        return [""]
    font = load_font(px)
    stroke = stroke_for(px)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    def width(line: str) -> int:
        left, _top, right, _bottom = draw.textbbox((0, 0), line, font=font, stroke_width=stroke)
        return int(right - min(left, 0))

    lines: list[str] = []
    current = ""
    for word in words:
        if width(word) > max_width:
            raise ValueError(
                f"the word {word!r} does not fit in {max_width} px at {px} px text; words are"
                " never broken"
            )
        if current and width(f"{current} {word}") > max_width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}" if current else word
    lines.append(current)
    return lines


def _save_png(image: Image.Image, out: "str | Path") -> Path:
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return path


POSITIONS: Final = ("bottom", "top")  # where ``render_overlay_png`` puts its box, on the left


class _BoxStyle(NamedTuple):
    """The caption box's measures, all derived from the image height."""

    px: int
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont
    stroke: int
    pad: int
    margin: int
    line_height: int


def _box_style(height: int, px: int | None = None) -> _BoxStyle:
    """The caption style at ``px`` (default: height / 24). The same style draws the boxes and the
    footer (``_draw_footer``), so ``px`` sizes the footer too."""
    px = max(8, round(height / 24)) if px is None else _positive_int("px", px)
    return _BoxStyle(
        px=px,
        font=load_font(px),
        stroke=stroke_for(px),
        pad=round(px * 0.4),
        margin=round(px * 0.8),
        line_height=round(px * 1.25),
    )


def _box_width(draw: ImageDraw.ImageDraw, lines: Sequence[str], style: _BoxStyle) -> int:
    text_width = max(
        draw.textbbox((0, 0), line, font=style.font, stroke_width=style.stroke)[2] for line in lines
    )
    return text_width + 2 * style.pad


def _box_height(lines: Sequence[str], style: _BoxStyle) -> int:
    return len(lines) * style.line_height + 2 * style.pad


def _draw_box(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    left: int,
    top: int,
    style: _BoxStyle,
) -> None:
    """The semi-transparent dark box with the white outlined lines, its corner at (left, top)."""
    width, height = _box_width(draw, lines, style), _box_height(lines, style)
    draw.rounded_rectangle(
        (left, top, left + width - 1, top + height - 1), radius=style.pad, fill=(0, 0, 0, 160)
    )
    for i, line in enumerate(lines):
        draw.text(
            (left + style.pad, top + style.pad + i * style.line_height),
            line,
            font=style.font,
            fill=(255, 255, 255, 255),
            stroke_width=style.stroke,
            stroke_fill=(0, 0, 0, 255),
        )


def _fit_box(
    draw: ImageDraw.ImageDraw, lines: Sequence[str], style: _BoxStyle, width: int, height: int
) -> int:
    """The height of the caption box for ``lines``; ValueError when the box, with its margins, does
    not fit an image of ``width`` x ``height``."""
    box_width, box_height = _box_width(draw, lines, style), _box_height(lines, style)
    if box_width + 2 * style.margin > width or box_height + 2 * style.margin > height:
        raise ValueError(
            f"overlay text does not fit: needs {box_width + 2 * style.margin}x"
            f"{box_height + 2 * style.margin} px with margins, image is {width}x{height}"
        )
    return box_height


def _footer_band(style: _BoxStyle) -> int:
    """The height of the strip at the very bottom that a footer line is centred in."""
    return style.line_height + style.pad


def _draw_footer(
    draw: ImageDraw.ImageDraw, text: str, width: int, height: int, style: _BoxStyle
) -> None:
    """One line, centred across the image in the bottom strip: white with the dark outline, no box
    (like the labels above the tiles of a side-by-side clip)."""
    _check_lines([text])
    if not text.strip():
        raise ValueError(f"a footer needs text: {text!r}")
    left, _top, right, _bottom = draw.textbbox(
        (0, 0), text, font=style.font, stroke_width=style.stroke
    )
    if right - left + 2 * style.margin > width:
        raise ValueError(f"the footer {text!r} does not fit a {width} px wide image")
    draw.text(
        (width / 2, height - _footer_band(style) / 2),
        text,
        font=style.font,
        fill=(255, 255, 255, 255),
        stroke_width=style.stroke,
        stroke_fill=(0, 0, 0, 255),
        anchor="mm",
    )


def _check_position(position: Any) -> None:
    if position not in POSITIONS:
        raise ValueError(f"position must be one of {POSITIONS}, not {position!r}")


def render_overlay_png(
    lines: Sequence[str],
    size: tuple[int, int],
    out: "str | Path",
    *,
    position: str = "bottom",
) -> Path:
    """Draw ``lines`` on a transparent RGBA PNG of exactly ``size`` and save it: bottom-left, or
    top-left for ``position="top"`` (the same box with the same margin from the top edge).

    White text with a dark outline sits on a semi-transparent dark box. The font size is about
    height / 24. Raises ValueError (and writes nothing) if the text does not fit, if ``position``
    is not one of ``POSITIONS``, or if ``out`` is outside ``VIDEO_ROOT``.
    """
    check_output_path(out)
    width, height = _check_size(size)
    _check_lines(lines)
    _check_position(position)

    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if lines:
        style = _box_style(height)
        draw = ImageDraw.Draw(image)
        box_height = _fit_box(draw, lines, style, width, height)
        top = style.margin if position == "top" else height - style.margin - box_height
        _draw_box(draw, lines, style.margin, top, style)

    return _save_png(image, out)


def caption_box(
    lines: Sequence[str], size: tuple[int, int], position: str = "bottom"
) -> tuple[int, int, int, int]:
    """Where ``render_overlay_png`` puts the box of ``lines`` in an image of ``size``:
    ``(left, top, right, bottom)`` in pixels, right and bottom exclusive. Writes nothing; raises
    ValueError as ``render_overlay_png`` would (text that does not fit, a bad position)."""
    width, height = _check_size(size)
    _check_lines(lines)
    _check_position(position)
    if not lines:
        raise ValueError("a caption box needs lines")
    style = _box_style(height)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    box_height = _fit_box(draw, lines, style, width, height)
    box_width = _box_width(draw, lines, style)
    top = style.margin if position == "top" else height - style.margin - box_height
    return style.margin, top, style.margin + box_width, top + box_height


def render_overlay_pair(
    top_lines: Sequence[str],
    bottom_lines: Sequence[str],
    size: tuple[int, int],
    out: "str | Path",
    *,
    footer: str | None = None,
) -> Path:
    """Draw ``top_lines`` in a box at the top left and ``bottom_lines`` in a box at the bottom left
    of one transparent RGBA PNG of exactly ``size`` (for a full-width clip: a label above, a
    caption below). Each box is the one ``render_overlay_png`` draws, in the same place, except
    that with a ``footer`` the bottom box sits above the footer line (centred in the strip at the
    very bottom, ``_draw_footer``).

    Raises ValueError (and writes nothing) if either list is empty, if a box does not fit, if the
    boxes would overlap, or if ``out`` is outside ``VIDEO_ROOT``.
    """
    check_output_path(out)
    width, height = _check_size(size)
    _check_lines(top_lines)
    _check_lines(bottom_lines)
    if not top_lines or not bottom_lines:
        raise ValueError("an overlay pair needs lines for both boxes: top and bottom")

    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    style = _box_style(height)
    draw = ImageDraw.Draw(image)
    heights = [_fit_box(draw, lines, style, width, height) for lines in (top_lines, bottom_lines)]
    lift = 0 if footer is None else _footer_band(style) + style.pad - style.margin
    top, bottom = style.margin, height - style.margin - lift - heights[1]
    if top + heights[0] > bottom:
        raise ValueError("the top and the bottom box would overlap")
    _draw_box(draw, top_lines, style.margin, top, style)
    _draw_box(draw, bottom_lines, style.margin, bottom, style)
    if footer is not None:
        _draw_footer(draw, footer, width, height, style)
    return _save_png(image, out)


def _check_columns(columns: Any) -> list[list[str]]:
    if (
        isinstance(columns, (str, bytes))
        or not isinstance(columns, Sequence)
        or not columns
        or any(
            isinstance(column, (str, bytes))
            or not isinstance(column, Sequence)
            or not column
            or not all(isinstance(line, str) for line in column)
            for column in columns
        )
    ):
        raise ValueError(f"columns must be a non-empty list of non-empty lists of lines: {columns!r}")
    for column in columns:
        _check_lines(column)
    return [list(column) for column in columns]


def render_overlay_columns(
    columns: Sequence[Sequence[str]],
    size: tuple[int, int],
    out: "str | Path",
    *,
    position: str = "bottom",
    footer: str | None = None,
    px: int | None = None,
) -> Path:
    """Draw one caption box per column on a transparent RGBA PNG of exactly ``size`` and save it.

    The image is cut into ``len(columns)`` equal vertical strips and each column's lines go in
    their own box at the strip's left (the box style, font size and margins of
    ``render_overlay_png``; a single column is exactly that PNG). A line wider than its strip is
    wrapped at spaces (``wrap_text``: words are never broken, shortened or dropped). All boxes
    start at the same height: at the bottom, as the tallest one fits (default), or at the top.
    A ``footer`` (bottom position only) is one line centred across the whole image in the strip at
    the very bottom (``_draw_footer``), with the boxes above it. ``px`` sets the text size (default:
    the image height / 24, 30 px at 720) for a caption of more lines than the default fits; it
    sizes the footer too (one box style for boxes and footer: a footer drawn with ``px=22`` is
    22 px, not the default 30 px).
    Raises ValueError (and writes nothing) for malformed columns, a word or a box that does not fit,
    a bad ``position``, or an ``out`` outside ``VIDEO_ROOT``.
    """
    check_output_path(out)
    width, height = _check_size(size)
    boxes = _check_columns(columns)
    _check_position(position)
    if footer is not None and position != "bottom":
        raise ValueError("a footer goes with the bottom position")

    style = _box_style(height, px)
    strip = width // len(boxes)
    available = strip - 2 * style.margin - 2 * style.pad
    wrapped = [
        [part for line in box for part in wrap_text(line, available, style.px)]
        for box in boxes
    ]
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    tallest = max(_box_height(box, style) for box in wrapped)
    for box in wrapped:
        if _box_width(draw, box, style) + 2 * style.margin > strip:
            raise ValueError(
                f"overlay text does not fit: a line needs {_box_width(draw, box, style)} px plus"
                f" margins in a column {strip} px wide"
            )
    if tallest + 2 * style.margin > height:
        raise ValueError(
            f"overlay text does not fit: needs {tallest + 2 * style.margin} px of height with"
            f" margins, image is {height}"
        )
    lift = 0 if footer is None else _footer_band(style) + style.pad - style.margin
    if tallest + 2 * style.margin + lift > height:
        raise ValueError("overlay text does not fit: the boxes and the footer need more height")
    top = style.margin if position == "top" else height - style.margin - lift - tallest
    for i, box in enumerate(wrapped):
        _draw_box(draw, box, i * strip + style.margin, top, style)
    if footer is not None:
        _draw_footer(draw, footer, width, height, style)
    return _save_png(image, out)


def render_text_png(
    lines: Sequence[str],
    size: tuple[int, int],
    out: "str | Path",
    *,
    px: int,
    background: "tuple[int, int, int, int] | None" = None,
) -> Path:
    """Draw ``lines`` centred (both ways) on an RGBA PNG of exactly ``size`` and save it.

    The style is the overlay's: white text, dark outline, the same font, at ``px`` pixels. The
    image is transparent, or filled with ``background`` (RGBA; ``CARD_BACKGROUND`` for a title
    card). Raises ValueError (and writes nothing) if the text block does not fit with a margin of
    0.4 * ``px`` on every side, or if ``out`` is outside ``VIDEO_ROOT``.
    """
    check_output_path(out)
    width, height = _check_size(size)
    _check_lines(lines)
    if not isinstance(px, int) or isinstance(px, bool) or px <= 0:
        raise ValueError(f"px must be a positive integer: {px!r}")

    image = Image.new("RGBA", (width, height), background or (0, 0, 0, 0))
    if lines:
        font = load_font(px)
        stroke = stroke_for(px)
        margin = round(px * 0.4)
        line_height = round(px * 1.25)

        draw = ImageDraw.Draw(image)
        boxes = [
            draw.textbbox((0, 0), line, font=font, stroke_width=stroke, anchor="mm") for line in lines
        ]
        text_width = max(right - left for left, _top, right, _bottom in boxes)
        block_height = len(lines) * line_height
        if text_width + 2 * margin > width or block_height + 2 * margin > height:
            raise ValueError(
                f"text does not fit: needs {text_width + 2 * margin}x{block_height + 2 * margin}"
                f" px with margins, image is {width}x{height}"
            )

        top = (height - block_height) / 2
        for i, line in enumerate(lines):
            draw.text(
                (width / 2, top + (i + 0.5) * line_height),
                line,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=stroke,
                stroke_fill=(0, 0, 0, 255),
                anchor="mm",
            )
    return _save_png(image, out)
