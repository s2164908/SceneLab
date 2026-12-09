"""A small deterministic SVG writer (standard library only) for the generated figures.

``Svg`` collects elements as text and returns one string: the same calls give the same bytes on every run (no
timestamps, no random ids, attributes in the order they were given, every number through ``num``). The text is
ASCII only, so it needs no encoding declaration, and it is well-formed XML (``tests/test_svg.py`` parses it).
Only the elements the WP5 figures use are here: rect, line, circle, polyline, text, group.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final
from xml.sax.saxutils import escape, quoteattr

DECIMALS: Final = 2
FONT: Final = "Helvetica, Arial, sans-serif"
INK: Final = "#222222"
MUTED: Final = "#666666"
GRID: Final = "#d9d9d9"
# Text width of the font above, in em, for laying out labels (a rough average of Helvetica, not a measurement).
CHAR_EM: Final = 0.56


class SvgError(ValueError):
    """An element that cannot be written (non-finite number, non-ASCII text)."""


def num(value: float) -> str:
    """Fixed-point text with at most ``DECIMALS`` places, trailing zeros dropped, never ``-0``."""
    if isinstance(value, bool) or value != value or value in (float("inf"), float("-inf")):
        raise SvgError(f"not a finite number: {value!r}")
    text = f"{float(value):.{DECIMALS}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def text_width(text: str, size: float) -> float:
    """Approximate width of ``text`` at font size ``size``."""
    return len(text) * size * CHAR_EM


def _attr(name: str, value: object) -> str:
    text = num(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)
    return f" {name.replace('_', '-')}={quoteattr(text)}"


def _attrs(attrs: Mapping[str, object]) -> str:
    return "".join(_attr(k, v) for k, v in attrs.items() if v is not None)


def _ascii(text: str) -> str:
    if not text.isascii():
        raise SvgError(f"non-ASCII text: {text!r}")
    return text


def char_refs(text: str) -> str:
    """``text`` escaped for XML with every non-ASCII character written as a numeric character reference, so the
    file stays ASCII while a viewer shows the characters (e.g. Chinese labels)."""
    return "".join(c if c.isascii() else f"&#x{ord(c):X};" for c in escape(text))


class Svg:
    """One figure: ``width`` x ``height`` user units, a white background, a title and a description."""

    def __init__(self, width: float, height: float, title: str, description: str) -> None:
        self.width, self.height = width, height
        self.title, self.description = _ascii(title), _ascii(description)
        self._parts: list[str] = []

    def _add(self, element: str) -> None:
        self._parts.append(element)

    def rect(self, x: float, y: float, w: float, h: float, **attrs: object) -> None:
        self._add(f"<rect{_attrs({'x': x, 'y': y, 'width': w, 'height': h, **attrs})}/>")

    def line(self, x1: float, y1: float, x2: float, y2: float, **attrs: object) -> None:
        self._add(f"<line{_attrs({'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, **attrs})}/>")

    def circle(self, cx: float, cy: float, r: float, **attrs: object) -> None:
        self._add(f"<circle{_attrs({'cx': cx, 'cy': cy, 'r': r, **attrs})}/>")

    def polyline(self, points: Sequence[tuple[float, float]], **attrs: object) -> None:
        pts = " ".join(f"{num(x)},{num(y)}" for x, y in points)
        self._add(f"<polyline{_attrs({'points': pts, **attrs})}/>")

    def text(
        self, x: float, y: float, content: str, size: float = 10, anchor: str = "start", fill: str = INK,
        weight: str | None = None, rotate: float | None = None, unicode: bool = False,
    ) -> None:
        """Text with its baseline at ``y``; ``rotate`` turns it around (x, y), in degrees.  Non-ASCII text is refused
        unless ``unicode``, which writes it as numeric character references (the file stays ASCII)."""
        attrs: dict[str, object] = {
            "x": x, "y": y, "font_size": size, "text_anchor": anchor if anchor != "start" else None,
            "fill": fill, "font_weight": weight,
            "transform": None if rotate is None else f"rotate({num(rotate)} {num(x)} {num(y)})",
        }
        body = char_refs(content) if unicode else escape(_ascii(content))
        self._add(f"<text{_attrs(attrs)}>{body}</text>")

    def open_group(self, **attrs: object) -> None:
        self._add(f"<g{_attrs(attrs)}>")

    def close_group(self) -> None:
        self._add("</g>")

    def to_string(self) -> str:
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{num(self.width)}" height="{num(self.height)}" '
            f'viewBox="0 0 {num(self.width)} {num(self.height)}" role="img" font-family="{FONT}">'
        )
        meta = f"<title>{escape(self.title)}</title><desc>{escape(self.description)}</desc>"
        background = f'<rect x="0" y="0" width="{num(self.width)}" height="{num(self.height)}" fill="#ffffff"/>'
        return "\n".join([head, meta, background, *self._parts, "</svg>"]) + "\n"
