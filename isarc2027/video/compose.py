"""Compose contract clips: side by side, title cards, caption overlays, concatenation.

Every function takes and writes clips of the output contract (see ``video.encode``: 1280x720,
25 fps constant, H.264, yuv420p, no audio): inputs are checked against it (ValueError naming what
is off) and the written file is checked again. No function re-times a clip, so none can speed one
up: frame counts add up exactly. Text is drawn with Pillow (``video.overlay``), never with ffmpeg's
drawtext. Temporary files (rendered cards, labels) are made in a hidden directory next to the
output, so they are below ``VIDEO_ROOT`` too, and removed afterwards. Each function takes the
keyword ``threads`` (see ``video.encode.run_ffmpeg``).
"""

import math
import os
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final, NamedTuple

from PIL import Image, ImageDraw

from video.encode import (
    FINISH_FILTER,
    OUT_FPS,
    OUT_HEIGHT,
    OUT_WIDTH,
    RGB_TO_CONTRACT,
    require_contract,
    run_ffmpeg,
)
from video.overlay import CARD_BACKGROUND, load_font, render_text_png
from video.preflight import check_output_path

TILE_WIDTH: Final = OUT_WIDTH // 2  # side by side: each clip is scaled to 640x360 ...
TILE_HEIGHT: Final = OUT_HEIGHT // 2
TILE_TOP: Final = (OUT_HEIGHT - TILE_HEIGHT) // 2  # ... and sits vertically centred (y = 180)
LABEL_HEIGHT: Final = 60  # a label is centred in the 640x60 strip just above its tile
LABEL_PX: Final = 28
CARD_PX: Final = 36
SHEET_LABEL_HEIGHT: Final = 28  # contact_sheet: the label strip under each 640x360 tile
SHEET_LABEL_PX: Final = 16


def seconds_to_frames(seconds: float) -> int:
    """The number of 25 fps frames that last ``seconds``: the one rounding rule for every clip
    length given in seconds (cards, stills, anything a caller plans frame offsets from). A half
    frame rounds up (2.5 s is 63 frames, 12.02 s is 301); a hair of tolerance keeps a float such
    as 16.1 * 25 = 402.4999... from landing on the wrong side of a tie. Raises ValueError for
    anything that is not a finite number of seconds >= 0 (0 gives 0 frames: callers that need at
    least one frame say so)."""
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, (int, float))
        or not math.isfinite(seconds)
        or seconds < 0
    ):
        raise ValueError(f"seconds must be a finite number of seconds, 0 or more: {seconds!r}")
    return math.floor(seconds * OUT_FPS + 0.5 + 1e-9)


def _temporary_dir(out: Path) -> tempfile.TemporaryDirectory[str]:
    """A hidden directory next to ``out`` (so below ``VIDEO_ROOT``) for rendered PNGs."""
    out.parent.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=out.parent, prefix=f".{out.name}.")


def _hold(frames: int) -> str:
    """Filter prefix that repeats the last frame ``frames`` more times (nothing for 0)."""
    return f"tpad=stop_mode=clone:stop={frames}," if frames else ""


def _check_label(label: object) -> str:
    if not isinstance(label, str) or not label.strip() or "\n" in label or "\r" in label:
        raise ValueError(f"a label must be one non-empty line of text: {label!r}")
    return label


def side_by_side(
    left: "str | os.PathLike[str]",
    right: "str | os.PathLike[str]",
    out: "str | os.PathLike[str]",
    labels: Sequence[str],
    *,
    threads: "int | None" = None,
) -> Path:
    """Two contract MP4s next to each other on a 1280x720 black canvas, each with its label.

    ``left`` and ``right`` are clips (``encode_frames`` / ``burn_overlay`` output), not frame
    directories: encode and cut each side first, so both sides already carry the same pixels they
    would alone. Each is scaled to 640x360 (lanczos) and placed vertically centred, left at x = 0,
    right at x = 640. ``labels`` = (left label, right label): one short English line each (about 40
    characters fit), drawn with Pillow in white on the black strip just above its tile, centred
    over it, so a label never covers the picture; ValueError if one does not fit. The bottom black
    strip (y 540..720) is free for a caption laid on with ``burn_overlay``.

    Clips of unequal length: the shorter one holds its last frame (``tpad=stop_mode=clone``) until
    the longer one ends, so the result is as long as the longer clip.
    """
    check_output_path(out)
    if isinstance(labels, str) or not isinstance(labels, Sequence) or len(labels) != 2:
        raise ValueError(f"labels must be (left label, right label): {labels!r}")
    label_left, label_right = (_check_label(label) for label in labels)
    info_left, info_right = require_contract(left), require_contract(right)
    total = max(info_left.frames, info_right.frames)

    out = Path(out)
    with _temporary_dir(out) as temporary:
        strips = [
            render_text_png(
                [label], (TILE_WIDTH, LABEL_HEIGHT), Path(temporary) / f"label{i}.png", px=LABEL_PX
            )
            for i, label in enumerate((label_left, label_right))
        ]
        scale = f"scale={TILE_WIDTH}:{TILE_HEIGHT}:flags=lanczos,setsar=1"
        label_top = TILE_TOP - LABEL_HEIGHT
        graph = (
            f"[0:v]{_hold(total - info_left.frames)}{scale}[l];"
            f"[1:v]{_hold(total - info_right.frames)}{scale}[r];"
            f"[l][r]hstack=inputs=2,pad={OUT_WIDTH}:{OUT_HEIGHT}:0:{TILE_TOP}:color=black[canvas];"
            f"[canvas][2:v]overlay=0:{label_top}[with_left];"
            f"[with_left][3:v]overlay={TILE_WIDTH}:{label_top},{FINISH_FILTER}[v]"
        )
        return run_ffmpeg(
            [
                "-i", str(Path(left).absolute()), "-i", str(Path(right).absolute()),
                "-i", str(strips[0]), "-i", str(strips[1]),
                "-filter_complex", graph, "-map", "[v]",
            ],
            out,
            frames=total,
            threads=threads,
        )


def title_card(
    lines: Sequence[str],
    out: "str | os.PathLike[str]",
    seconds: float = 4.0,
    *,
    threads: "int | None" = None,
) -> Path:
    """A 1280x720 card, ``lines`` in white English text centred on a dark background, shown for
    ``seconds``.

    The text is drawn with Pillow (``video.overlay.render_text_png``, 36 px, the overlay's font and
    outline), one line per entry, none wrapped: a line that is too wide (about 65 characters), or
    too many lines, raise ValueError. ``seconds`` is rounded to whole frames by
    ``seconds_to_frames`` (4.0 s is exactly 100 frames, 2.5 s is 63) and must be at least one
    frame.
    """
    check_output_path(out)
    if isinstance(lines, str) or not lines or not all(isinstance(line, str) for line in lines):
        raise ValueError(f"lines must be a non-empty list of strings: {lines!r}")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
        raise ValueError(f"seconds must be a finite number: {seconds!r}")
    frames = seconds_to_frames(max(seconds, 0.0))
    if frames < 1:
        raise ValueError(f"seconds must be at least one frame (about 0.04 s): {seconds!r}")

    out = Path(out)
    with _temporary_dir(out) as temporary:
        card = render_text_png(
            lines,
            (OUT_WIDTH, OUT_HEIGHT),
            Path(temporary) / "card.png",
            px=CARD_PX,
            background=CARD_BACKGROUND,
        )
        return run_ffmpeg(
            [
                "-loop", "1", "-framerate", str(OUT_FPS), "-i", str(card),
                "-frames:v", str(frames), "-vf", RGB_TO_CONTRACT,
            ],
            out,
            frames=frames,
            threads=threads,
        )


def still_clip(
    png: "str | os.PathLike[str]",
    out: "str | os.PathLike[str]",
    seconds: float,
    *,
    threads: "int | None" = None,
) -> Path:
    """A picture held for ``seconds`` as a contract clip (``seconds_to_frames`` frames, at least one).

    The picture is shown as it is: the only changes are the scaling to 1280x720 (lanczos, for a
    16:9 picture of another size; anything else is refused rather than distorted) and the
    conversion to the contract's yuv420p, as for every frame of every clip. No brightness,
    contrast, tone or colour change is made. Raises ValueError for an unreadable or non-16:9
    picture, bad ``seconds`` or an ``out`` outside ``VIDEO_ROOT``.
    """
    check_output_path(out)
    frames = seconds_to_frames(seconds)
    if frames < 1:
        raise ValueError(f"seconds must be at least one frame (about 0.04 s): {seconds!r}")
    try:
        with Image.open(png) as image:
            image.load()
            width, height, kind = image.width, image.height, image.format
    except (OSError, SyntaxError, ValueError) as exc:
        raise ValueError(f"{png} is not a readable PNG: {exc}") from exc
    if kind != "PNG":
        raise ValueError(f"{png} is a {kind}, not a PNG")
    if width * 9 != height * 16:
        raise ValueError(f"{png} is {width}x{height}, not 16:9; refusing to distort it")
    return run_ffmpeg(
        [
            "-loop", "1", "-framerate", str(OUT_FPS), "-i", str(Path(png).absolute()),
            "-frames:v", str(frames), "-vf", RGB_TO_CONTRACT,
        ],
        out,
        frames=frames,
        threads=threads,
    )


def _check_overlay_png(path: "str | os.PathLike[str]") -> Path:
    try:
        with Image.open(path) as image:
            image.load()
            size, mode, kind = image.size, image.mode, image.format
    except (OSError, SyntaxError, ValueError) as exc:  # PIL raises SyntaxError for a broken PNG
        raise ValueError(f"{path} is not a readable PNG: {exc}") from exc
    if kind != "PNG" or mode != "RGBA" or size != (OUT_WIDTH, OUT_HEIGHT):
        raise ValueError(
            f"{path} is a {size[0]}x{size[1]} {mode} {kind}; an overlay must be a"
            f" {OUT_WIDTH}x{OUT_HEIGHT} RGBA PNG"
        )
    return Path(path)


def burn_overlay(
    src: "str | os.PathLike[str]",
    overlay_png: "str | os.PathLike[str]",
    out: "str | os.PathLike[str]",
    *,
    threads: "int | None" = None,
) -> Path:
    """Lay a transparent 1280x720 RGBA PNG over every frame of the contract clip ``src``.

    The PNG sits at (0, 0) (``overlay=0:0``), so it must be exactly 1280x720 with an alpha
    channel (ValueError otherwise; ``video.overlay.render_overlay_png`` makes such PNGs). The clip
    keeps its length. ``out`` may be ``src`` itself: the result replaces it only once complete.
    """
    check_output_path(out)
    info = require_contract(src)
    png = _check_overlay_png(overlay_png)
    return run_ffmpeg(
        [
            "-i", str(Path(src).absolute()), "-i", str(png.absolute()),
            "-filter_complex", f"[0:v][1:v]overlay=0:0,{FINISH_FILTER}[v]", "-map", "[v]",
        ],
        out,
        frames=info.frames,
        threads=threads,
    )


class Cut(NamedTuple):
    """A part of ``concat`` that is ``count`` frames of ``path`` from frame ``start`` (counted from
    0), taken in the same re-encode as the join, so a cut costs no extra generation."""

    path: "str | os.PathLike[str]"
    start: int
    count: int


def _is_whole_number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def concat(
    parts: Iterable["str | os.PathLike[str] | Cut"],
    out: "str | os.PathLike[str]",
    *,
    threads: "int | None" = None,
) -> Path:
    """Join contract clips, in order, into one, re-encoding once with the concat filter.

    Every part is checked against the contract first (ValueError naming the part and what is
    off), so the result has exactly the summed frame count. Decoding and re-encoding, rather
    than copying the streams, is what makes parts from different encoders safe to mix. All
    parts are open at once: a very long list costs memory, so run it under ``threads`` and the
    lane's memory limit, or join in groups.

    A part may be a ``Cut`` (a frame range of a clip, cut by decoded frame number with ``trim``,
    so exact to the frame): the result has its ``count`` frames. A range outside the clip is a
    ValueError. A plain path is joined as it is (the filter graph of earlier clips is unchanged).
    """
    check_output_path(out)
    items = list(parts)
    if not items:
        raise ValueError("concat: no parts")
    paths, ranges = [], []
    for item in items:
        if isinstance(item, Cut):
            path = Path(item.path).absolute()
            frames = require_contract(path).frames
            if not _is_whole_number(item.start) or item.start < 0:
                raise ValueError(f"concat: cut start must be a whole number from 0: {item.start!r}")
            if not _is_whole_number(item.count) or item.count < 1:
                raise ValueError(f"concat: cut count must be a whole number of 1 or more: {item.count!r}")
            if item.start + item.count > frames:
                raise ValueError(
                    f"concat: cut of frames {item.start}..{item.start + item.count - 1} is outside"
                    f" {path}, which has {frames} frames"
                )
            ranges.append((item.start, item.count))
        else:
            path = Path(item).absolute()
            ranges.append(None)
        paths.append(path)
    total = sum(
        r[1] if r else require_contract(path).frames for path, r in zip(paths, ranges, strict=True)
    )
    inputs = [arg for path in paths for arg in ("-i", str(path))]
    cuts = [
        "" if r is None else f"trim=start_frame={r[0]}:end_frame={r[0] + r[1]},setpts=PTS-STARTPTS,"
        for r in ranges
    ]
    graph = (
        "".join(f"[{i}:v]{cut}setsar=1[s{i}];" for i, cut in enumerate(cuts))
        + "".join(f"[s{i}]" for i in range(len(paths)))
        + f"concat=n={len(paths)}:v=1:a=0,{FINISH_FILTER}[v]"
    )
    return run_ffmpeg(
        [*inputs, "-filter_complex", graph, "-map", "[v]"], out, frames=total, threads=threads
    )


def contact_sheet(
    stills: Sequence["str | os.PathLike[str]"],
    labels: Sequence[str],
    out: "str | os.PathLike[str]",
    *,
    columns: int = 2,
) -> Path:
    """The ``stills`` (PNG or any image Pillow reads) in a grid of ``columns`` columns, each scaled
    to a 640x360 tile (lanczos) with its label in white 16 px text in a 28 px black strip below.

    A sheet for a reviewer to look at, not part of any clip: the labels are not video text. One
    label per still (an empty label draws nothing). ``out`` is written atomically, below
    ``VIDEO_ROOT``.
    """
    check_output_path(out)
    if not stills:
        raise ValueError("a contact sheet needs at least one still: no stills")
    if len(labels) != len(stills):
        raise ValueError(f"one label per still: {len(labels)} labels for {len(stills)} stills")
    if isinstance(columns, bool) or not isinstance(columns, int) or columns < 1:
        raise ValueError(f"columns must be a positive integer: {columns!r}")
    tile = (TILE_WIDTH, TILE_HEIGHT)
    cell_height = TILE_HEIGHT + SHEET_LABEL_HEIGHT
    rows = math.ceil(len(stills) / columns)
    sheet = Image.new("RGB", (columns * TILE_WIDTH, rows * cell_height), (0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    font = load_font(SHEET_LABEL_PX)
    for i, (path, label) in enumerate(zip(stills, labels, strict=True)):
        x, y = (i % columns) * TILE_WIDTH, (i // columns) * cell_height
        with Image.open(path) as image:
            sheet.paste(image.convert("RGB").resize(tile, Image.Resampling.LANCZOS), (x, y))
        if label:
            draw.text((x + 8, y + TILE_HEIGHT + 4), label, font=font, fill=(255, 255, 255))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(f".{out.name}.{os.getpid()}.part.png")
    try:
        sheet.save(part, format="PNG")
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out
