"""A5 (rewrite v5): the paper's Figure 2 (``fig:lane``, block ``fig_lane``), the vehicle starts across the road, as one
plain-TikZ picture one column wide.

Data: ``review_v1.json`` key ``census`` only (``analysis/fault_census.py``): the carriageway and the half vehicle width
the census reads, the template's start, the two seeded off-lane faults (their start x from the job files of the
mutation batch) and the off-carriageway starts the model wrote (the census rows), each with its batch and the checker's
run verdict.  Standard library only; deterministic (fixed number formatting, data in a fixed order).

What is drawn (x across the road, metres to scale; y has no unit):

* the carriageway as a grey band between its two edges, with an x axis below (ticks every 2 m);
* the vehicle body (start x +- the half width, to scale in x, unfilled and under the carriageway's edges) at the
  template's start (solid box) and at each seeded fault's start (dashed boxes), labelled;
* a dotted line at each edge moved in by the half width: a vehicle centre outside the two lines puts the body (partly)
  off the carriageway;
* one marker per off-carriageway start at its x, above the boxes, stacked where starts coincide (bottom to top in the
  batch order, then by run); shape by batch (circle, square, triangle), fill by the checker's verdict (filled = the
  checker passed the run; every start was passed, so every marker is filled and a failed start raises); a legend below
  the axis: the shapes on one line, the fill (all filled: the checker passed all) on a second, the dotted lines with
  the body's half-width (a macro) on a third (A8 round 2);
* the label "carriageway" inside the band, beside the markers (none lies under it).

A4 (Part 6) compacted the picture vertically (boxes, labels and stack closer together, the legend's shapes on one
line, the dotted lines with the half-width on a second) and the caption to three lines; what is drawn and every number
are unchanged.

``lane_tikz`` returns the picture (also written to ``PAPER_FIGURE``, which the tests read); ``fig_lane_tex`` wraps it
in the figure float with its caption and label.  Every number in the caption is a macro.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from analysis.review_v1 import ReviewError
from analysis.tex_blocks import FLOAT_LINESPREAD as LINESPREAD

PAPER_FIGURE: Final = "data/derived/figures/census/fig_lane.tikz"
BLOCK: Final = "fig_lane"
X_RANGE_M: Final = (-7.0, 7.0)  # drawn x range (m): both seeded boxes fit (|x| + half width < 7)
LEFT_CM: Final = 0.25
CM_PER_M: Final = 0.5  # 14 m -> 7.0 cm, with the axis label the picture stays inside the 8.07 cm column
TICK_STEP_M: Final = 2
BOX_Y_CM: Final = (0.12, 0.40)
LABEL_Y_CM: Final = 0.47
STACK_Y0_CM: Final = 0.86
STACK_STEP_CM: Final = 0.19  # > the marker size (0.136 cm): stacked markers do not touch
MARK_CM: Final = 0.068
BAND_TOP_PAD_CM: Final = 0.10
LEGEND_Y_CM: Final = -0.47
LEGEND_STEP_CM: Final = 0.29  # the legend's next lines (A11: 7 pt type)
THRESHOLD_LABEL: Final = ("dotted: beyond it the body ($\\pm$\\CensusHalfWidthM\\,m) leaves the carriageway")
THRESHOLD_STYLE: Final = "line width=0.45pt, dash pattern=on 0.5pt off 0.9pt"
# A11 (second cold review, section 5: the smallest labels in the paper): 7 pt type, the tables' size
CARRIAGEWAY_LABEL_HALF_CM: Final = 0.76  # half the width of the label "carriageway" (7 pt type), with a margin
LABEL_HALF_M: Final = 1.4  # half the width of the label "seeded fault" in metres of the x axis (7 pt type)
FONT: Final = r"\fontsize{7}{8.4}\selectfont"
BATCH_ORDER: Final = ("original", "regeneration", "new_wordings")
SHAPES: Final = {"original": "circle", "regeneration": "square", "new_wordings": "triangle"}
BATCH_LABEL: Final = {"original": "original", "regeneration": "re-generation", "new_wordings": "new wordings"}
GREY: Final = (225, 225, 225)


def _f(x: float) -> str:
    s = f"{x:.3f}"
    return "0.000" if s == "-0.000" else s


def _pt(x: float, y: float) -> str:
    return f"({_f(x)},{_f(y)})"


def _x(m: float) -> float:
    return LEFT_CM + (m - X_RANGE_M[0]) * CM_PER_M


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"fig_lane: {message}")


def _mark(shape: str, x: float, y: float, filled: bool) -> str:
    style = "draw=black, line width=0.35pt, fill=" + ("black" if filled else "white")
    r = MARK_CM
    if shape == "circle":
        return f"\\draw[{style}] {_pt(x, y)} circle[radius={_f(r)}];"
    if shape == "square":
        s = r * 0.9
        return f"\\draw[{style}] {_pt(x - s, y - s)} rectangle {_pt(x + s, y + s)};"
    if shape == "triangle":
        h = r * 1.15
        return (f"\\draw[{style}] {_pt(x, y + h)} -- {_pt(x - h * 0.95, y - h * 0.65)} -- "
                f"{_pt(x + h * 0.95, y - h * 0.65)} -- cycle;")
    raise ReviewError(f"fig_lane: unknown marker {shape!r}")


def _box(x_m: float, w_m: float, dashed: bool) -> str:
    dash = ", dash pattern=on 1.4pt off 0.9pt" if dashed else ""
    return (f"\\draw[draw=black, line width={'0.45' if dashed else '0.6'}pt{dash}] "
            f"{_pt(_x(x_m - w_m), BOX_Y_CM[0])} rectangle {_pt(_x(x_m + w_m), BOX_Y_CM[1])};")


def stacks(census: Mapping) -> list[tuple[float, int, Mapping]]:
    """(x, level in its stack, hit) per off-carriageway start, in drawing order."""
    hits = census["off_lane"]["hits"]
    _need({h["batch"] for h in hits} <= set(BATCH_ORDER), "a start of a batch the figure has no marker for")
    ordered = sorted(hits, key=lambda h: (h["x"], BATCH_ORDER.index(h["batch"]), h["run_id"]))
    out, level = [], {}
    for h in ordered:
        n = level.get(h["x"], 0)
        level[h["x"]] = n + 1
        out.append((h["x"], n, h))
    return out


def _seeded_label(x: float, lo: float, hi: float) -> str:
    """The label above a seeded fault's box: centred on it, or, where a centred label would cross a carriageway edge,
    beside the edge on the box's side (no fill: nothing of the edge is hidden)."""
    if x > hi and x - LABEL_HALF_M < hi:
        return f"\\node[anchor=south west, inner sep=0pt] at {_pt(_x(hi) + 0.05, LABEL_Y_CM)} {{seeded fault}};"
    if x < lo and x + LABEL_HALF_M > lo:
        return f"\\node[anchor=south east, inner sep=0pt] at {_pt(_x(lo) - 0.05, LABEL_Y_CM)} {{seeded fault}};"
    return f"\\node[anchor=south, inner sep=0pt] at {_pt(_x(x), LABEL_Y_CM)} {{seeded fault}};"


TEMPLATE_LABEL_HALF_CM: Final = 0.5  # half the width of the label "template" (7 pt type), with a margin


def _template_label(x: float, lines: list[float]) -> str:
    """The label above the template's box: centred on it, or, where a centred label would cross a dotted line (A11:
    at 7 pt it reaches the left one), beside that line on the box's side."""
    for m in lines:
        if abs(_x(m) - _x(x)) < TEMPLATE_LABEL_HALF_CM:
            anchor, dx = ("south west", 0.05) if m < x else ("south east", -0.05)
            return f"\\node[anchor={anchor}, inner sep=0pt] at {_pt(_x(m) + dx, LABEL_Y_CM)} {{template}};"
    return f"\\node[anchor=south, inner sep=0pt] at {_pt(_x(x), LABEL_Y_CM)} {{template}};"


def thresholds(census: Mapping) -> list[float]:
    """The vehicle-centre x beyond which the body leaves the carriageway: each edge moved in by the half width."""
    c = census["constants"]
    (lo, hi), w = c["carriageway_x_m"], c["half_width_m"]
    return [lo + w, hi - w]


def lane_tikz(census: Mapping) -> str:
    c = census["constants"]
    (lo, hi), w = c["carriageway_x_m"], c["half_width_m"]
    seeded, off = census["seeded"], census["off_lane"]
    template = off["template_start_x"]
    xs = [template, *(o["start_x"] for o in seeded["operators"]), *(h["x"] for h in off["hits"])]
    _need(all(X_RANGE_M[0] < x - w and x + w < X_RANGE_M[1] for x in xs), "a body outside the drawn x range")
    drawn = stacks(census)
    left, right = thresholds(census)
    _need(all(h["x"] < left or h["x"] > right for h in off["hits"]), "the caption says every marker lies outside the "
          "dotted lines")
    top = STACK_Y0_CM + STACK_STEP_CM * max(n for _, n, _ in drawn) + MARK_CM
    band_top = top + BAND_TOP_PAD_CM
    label_x = (_x(lo) + _x(hi)) / 2  # "carriageway", inside the band at its top: no marker may lie under it
    _need(all(abs(_x(x) - label_x) > CARRIAGEWAY_LABEL_HALF_CM + MARK_CM for x, _, _ in drawn),
          "a marker under the carriageway label")
    x0, x1 = _x(X_RANGE_M[0]), _x(X_RANGE_M[1])
    out = [f"\\begin{{tikzpicture}}[x=1cm, y=1cm, font={FONT}, line cap=butt, line join=miter]",
           f"\\definecolor{{laneBand}}{{RGB}}{{{','.join(str(v) for v in GREY)}}}",
           f"\\fill[laneBand] {_pt(_x(lo), 0)} rectangle {_pt(_x(hi), band_top)};"]
    # the bodies are drawn unfilled and before the carriageway's edges, so an overhang over an edge stays visible
    out.append(_box(template, w, dashed=False))
    for o in sorted(seeded["operators"], key=lambda o: o["start_x"]):
        out.append(_box(o["start_x"], w, dashed=True))
    out += [f"\\draw[line width=0.5pt] {_pt(_x(lo), 0)} -- {_pt(_x(lo), band_top)};",
            f"\\draw[line width=0.5pt] {_pt(_x(hi), 0)} -- {_pt(_x(hi), band_top)};"]
    # a vehicle centre beyond these lines puts the body (centre +- the half width) off the carriageway
    out += [f"\\draw[{THRESHOLD_STYLE}] {_pt(_x(x), 0)} -- {_pt(_x(x), band_top)};" for x in thresholds(census)]
    out += [f"\\node[anchor=north, inner sep=0pt] at {_pt(label_x, band_top - 0.06)} {{carriageway}};",
            f"\\draw[line width=0.4pt] {_pt(x0, 0)} -- {_pt(x1, 0)};"]
    for m in range(int(X_RANGE_M[0]) + 1, int(X_RANGE_M[1])):
        if m % TICK_STEP_M == 0:
            label = f"$-${-m}" if m < 0 else str(m)
            out += [f"\\draw[line width=0.4pt] {_pt(_x(m), 0)} -- {_pt(_x(m), -0.07)};",
                    f"\\node[anchor=north, inner sep=0pt] at {_pt(_x(m), -0.11)} {{{label}}};"]
    out.append(f"\\node[anchor=north west, inner sep=0pt] at {_pt(x1 + 0.06, -0.11)} {{$x$ (m)}};")
    out.append(_template_label(template, thresholds(census)))
    for o in sorted(seeded["operators"], key=lambda o: o["start_x"]):
        out.append(_seeded_label(o["start_x"], lo, hi))
    for x, n, h in drawn:
        out.append(_mark(SHAPES[h["batch"]], _x(x), STACK_Y0_CM + STACK_STEP_CM * n, h["checker"] == "pass"))
    verdicts = sorted({h["checker"] for h in off["hits"]})
    # A8 round 2: the legend says every marker is filled because the checker passed every start; there is no open
    # marker, so a failed start (which would need one) raises
    _need(verdicts == ["pass"], f"the legend says the checker passed every start: verdicts {verdicts}")
    legend = [(SHAPES[b], BATCH_LABEL[b]) for b in BATCH_ORDER if any(h["batch"] == b for h in off["hits"])]
    step = (x1 - x0) / len(legend)  # the shapes on the first line
    for i, (shape, text) in enumerate(legend):
        lx = x0 + 0.1 + step * i
        out.append(_mark(shape, lx, LEGEND_Y_CM, True))
        out.append(f"\\node[anchor=west, inner sep=0pt] at {_pt(lx + 0.12, LEGEND_Y_CM)} {{{text}}};")
    y2 = LEGEND_Y_CM - LEGEND_STEP_CM  # what the fill means, a line of its own (too long beside the shapes)
    out.append(f"\\node[anchor=west, inner sep=0pt] at {_pt(x0, y2)} {{{LEGEND_FILLED}}};")
    y3 = y2 - LEGEND_STEP_CM  # the dotted lines and the body's half-width, which the caption leaves out
    out += [f"\\draw[{THRESHOLD_STYLE}] {_pt(x0 + 0.02, y3)} -- {_pt(x0 + 0.3, y3)};",
            f"\\node[anchor=west, inner sep=0pt] at {_pt(x0 + 0.36, y3)} {{{THRESHOLD_LABEL}}};"]
    out.append("\\end{tikzpicture}")
    return "\n".join(out) + "\n"


LEGEND_FILLED: Final = "all markers filled: the checker passed all"
CAPTION: Final = (
    "Vehicle centres (markers) of the \\CensusOffLaneK{} off-carriageway starts, top view: $x$ as generated (all "
    "multiples of \\CensusOffLaneStartGridM{}\\,m); the vertical position only stacks markers. Grey: the shell's "
    "carriageway."  # A12 (page budget, PM): "not in the specification" is the text's (Section 4)
)


def fig_lane_tex(picture: str, census: Mapping | None = None) -> str:
    """The ``fig_lane`` block: a single-column figure float, label ``fig:lane``, around ``lane_tikz``'s picture.
    With ``census``, the caption's claim that the starts are not rounded and lie on the grid its macro gives is
    checked (the picture draws each start at the x of the census row, which reads the specification's value)."""
    if census is not None:
        hits, grid = census["off_lane"]["hits"], census["off_lane"].get("x_grid_m")
        _need(grid is not None and all(abs(h["x"] / grid - round(h["x"] / grid)) < 1e-9 for h in hits),
              f"the caption says every start is a multiple of {grid} m")
    return "\n".join(["\\begin{figure}[t]", "\\centering", LINESPREAD, picture.rstrip("\n"), f"\\caption{{{CAPTION}}}",
                      "\\label{fig:lane}", "\\end{figure}"]) + "\n"
