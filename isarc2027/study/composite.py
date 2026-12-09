"""Composite 3x3 frame grids (rows = cameras, columns = time) shown to the raters."""

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

from study.sample import Bundle

CAMERAS = ("chase", "interior_fixed", "exterior_fixed")
TIMES = (0, 10, 20)

_PAD = 6
_BOX_FILL = (0, 0, 0, 170)

# The output format follows the file extension; JPEG keeps each form upload small.
_SAVE_OPTIONS = {"JPEG": {"quality": 90}}


def _label_tile(tile: Image.Image, text: str) -> Image.Image:
    font = ImageFont.load_default(size=max(10, tile.height // 18))
    overlay = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    _, _, right, bottom = draw.textbbox((_PAD, _PAD), text, font=font)
    draw.rectangle((0, 0, right + _PAD, bottom + _PAD), fill=_BOX_FILL)
    draw.text((_PAD, _PAD), text, font=font, fill=(255, 255, 255, 255))
    return Image.alpha_composite(tile.convert("RGBA"), overlay).convert("RGB")


def compose_grid(bundle: Bundle, tile: tuple[int, int] = (640, 360)) -> Image.Image:
    """The 3x3 grid as an image; each tile is labelled with camera and time only."""
    width, height = tile
    grid = Image.new("RGB", (width * len(TIMES), height * len(CAMERAS)))
    for row, camera in enumerate(CAMERAS):
        for col, t in enumerate(TIMES):
            with Image.open(bundle.frames[(camera, t)]) as frame:
                resized = frame.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
            grid.paste(_label_tile(resized, f"{camera}  t = {t} s"), (col * width, row * height))
    return grid


def make_grid(bundle: Bundle, out: Path, tile: tuple[int, int] = (640, 360)) -> None:
    """Write the 3x3 grid (format from `out`'s suffix); tiles show camera and time only."""
    grid = compose_grid(bundle, tile)
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt = Image.registered_extensions().get(out.suffix.lower())
    if fmt is None:
        raise ValueError(f"unknown image extension: {out.suffix!r}")
    grid.save(out, format=fmt, **_SAVE_OPTIONS.get(fmt, {}))


# Perceptual distance for the near-duplicate rule (approved, on by default in study.build_items):
# greyscale grids downscaled to 480x270.
THUMB_SIZE = (480, 270)


def grey_thumbnail(grid: Image.Image, size: tuple[int, int] = THUMB_SIZE) -> Image.Image:
    return grid.convert("L").resize(size, Image.Resampling.BOX)


def mean_abs_diff(a: Image.Image, b: Image.Image) -> float:
    """Mean absolute pixel difference (0-255) of two greyscale images of the same size."""
    if a.size != b.size or a.mode != "L" or b.mode != "L":
        raise ValueError(f"need two 'L' images of one size: {a.mode}{a.size}, {b.mode}{b.size}")
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]
