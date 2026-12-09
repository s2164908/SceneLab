"""WP5 figures (registration ``WP5-safety-v3`` section 2 outputs 1 and 3, section 3) as deterministic SVG.

``wp5_figures(wp)`` turns the ``wp5`` section of ``review_v1.json`` into ``{path: svg text}`` for ``make_all``
(standard library only, via ``analysis.svg``; no timestamps, so the bytes are the same on every run):

* ``param_<parameter>.svg`` (one per registered parameter): stacked bars of the SAFE / SAFE_MARGINAL / UNSAFE counts
  at every tested value, the baseline value marked, one small panel per group whose counts change at some value and
  a note naming the groups that never change; N (arm rows) is on every panel.
* ``grid_<group>.svg``: the reaction_time_s x decel_m_s2 grid as a heat map, the counts in the cells.
* ``dist_<quantity>.svg`` (section 3): per quantity all points of each group with a box (quartiles), the median, the
  min and max, the threshold lines of ``safety_params.json`` that apply, and N.

The three grades have one fixed colour-blind-safe palette and every bar, cell and legend also carries the letters
S / M / U and the counts, so the figures read without colour.  Descriptive only.
"""

from __future__ import annotations

import math
import textwrap
from collections.abc import Mapping, Sequence
from typing import Final

from analysis.svg import CHAR_EM, GRID, INK, MUTED, Svg, text_width
from analysis.wp5 import grouping_caption, shown_value

FIGURE_DIR: Final = "data/derived/figures/wp5"
GRADE_FILL: Final = {"SAFE": "#1b9e77", "SAFE_MARGINAL": "#d95f02", "UNSAFE": "#7570b3"}
GRADE_LETTER: Final = {"SAFE": "S", "SAFE_MARGINAL": "M", "UNSAFE": "U"}
NO_MAJORITY_FILL: Final = "#bdbdbd"
MARGIN: Final = 16
PANEL_W: Final = 250
PANEL_H: Final = 176
BAR_MAX_W: Final = 34
MIN_LABEL_H: Final = 11  # a bar segment this tall or taller carries its label

# SVG dash patterns of the threshold lines: pass lines dashed, unsafe lines dotted.
DASH_PASS: Final = "6 3"
DASH_UNSAFE: Final = "1.5 3"


def _slash(counts: Mapping[str, int], grades: Sequence[str]) -> str:
    return "/".join(str(counts[g]) for g in grades)


def _wrap(text: str, width: float, size: float = 10) -> list[str]:
    """``text`` broken into lines that fit a figure ``width`` wide (the margins left out) at font size ``size``."""
    chars = max(20, int((width - 2 * MARGIN) / (size * CHAR_EM)))
    return textwrap.wrap(text, width=chars, break_long_words=False, break_on_hyphens=False)


def _file_stem(name: str) -> str:
    return name.replace("/", "_")


def _legend(svg: Svg, x: float, y: float, grades: Sequence[str], baseline_note: bool) -> float:
    """The grade swatches in stacking order (bottom to top) and the baseline mark; returns the x it ended at."""
    for grade in grades:
        svg.rect(x, y - 9, 11, 11, fill=GRADE_FILL[grade], stroke=INK, stroke_width=0.5)
        label = f"{GRADE_LETTER[grade]} = {grade}"
        svg.text(x + 15, y, label, size=10)
        x += 15 + text_width(label, 10) + 14
    if baseline_note:
        svg.rect(x, y - 9, 11, 11, fill="#ffffff", stroke=INK, stroke_width=1.8)
        svg.text(x + 15, y, "* = baseline value", size=10)
        x += 15 + text_width("* = baseline value", 10) + 14
    return x


# ---------- one stacked-bar figure per parameter ----------


def param_figure(wp: Mapping, parameter: Mapping) -> str:
    """The stacked bars of one parameter: a panel per group whose counts change at some tested value."""
    grades = wp["grades"]
    groups = list(wp["groups"])
    counts = wp["counts"][parameter["id"]]
    labels = parameter["values"]
    base = parameter["baseline"]
    changing = [g for g in groups if any(counts[v][g] != counts[base][g] for v in labels)]
    still = [g for g in groups if g not in changing]
    columns = min(3, max(1, len(changing)))
    rows = math.ceil(len(changing) / columns) if changing else 0
    note = "No change at any tested value: " + ", ".join(f"{g} (N = {wp['groups'][g]['n']})" for g in still) + "."
    width = max(620, columns * PANEL_W + 2 * MARGIN)
    note_lines = _wrap(note, width) if still else []
    keys = "; ".join(parameter["key_paths"]) or "no parameter file key (E1 measure)"
    sub = _wrap(f"{parameter['registered_as']}; key: {keys}. One parameter at a time, the others at baseline. "
                "N = arm rows of the group. Descriptive; no test.", width)
    head = 44 + 13 * len(sub) + 24
    height = head + rows * PANEL_H + (len(note_lines) * 13 + 22 if note_lines else 0) + MARGIN
    svg = Svg(
        width, height, f"WP5: {parameter['id']}, grade counts per group at each tested value",
        f"Stacked bars of the SAFE, SAFE_MARGINAL and UNSAFE counts of each group at every tested value of "
        f"{parameter['id']}; panels only for the groups whose counts change; baseline value {base}.",
    )
    svg.text(MARGIN, 22, f"{parameter['id']}: grade counts per group at each tested value", size=14, weight="bold")
    for k, line in enumerate(sub):
        svg.text(MARGIN, 38 + 13 * k, line, size=10, fill=MUTED)
    _legend(svg, MARGIN, 44 + 13 * len(sub) + 12, grades, baseline_note=True)
    for index, group in enumerate(changing):
        px = MARGIN + (index % columns) * PANEL_W
        py = head + (index // columns) * PANEL_H
        _param_panel(svg, px, py, group, wp["groups"][group]["n"], labels, base, counts, grades)
    if note_lines:
        y = head + rows * PANEL_H + 14
        for line in note_lines:
            svg.text(MARGIN, y, line, size=10, fill=MUTED)
            y += 13
    return svg.to_string()


def _param_panel(
    svg: Svg, px: float, py: float, group: str, n: int, labels: Sequence[str], base: str,
    counts: Mapping[str, Mapping[str, Mapping[str, int]]], grades: Sequence[str],
) -> None:
    left, top, plot_w, plot_h = px + 30, py + 38, PANEL_W - 44, 92
    svg.text(px + 8, py + 14, group, size=9.5, weight="bold")
    svg.text(px + 8, py + 27, f"N = {n} arm rows", size=9, fill=MUTED)
    for tick in (0, n):
        y = top + plot_h - plot_h * tick / n
        svg.line(left, y, left + plot_w, y, stroke=GRID, stroke_width=0.7)
        svg.text(left - 4, y + 3, str(tick), size=8.5, anchor="end", fill=MUTED)
    slot = plot_w / len(labels)
    bar_w = min(slot * 0.62, BAR_MAX_W)
    for i, label in enumerate(labels):
        cx = left + slot * (i + 0.5)
        c = counts[label][group]
        y = top + plot_h
        for grade in grades:
            h = plot_h * c[grade] / n
            if h <= 0:
                continue
            y -= h
            svg.rect(cx - bar_w / 2, y, bar_w, h, fill=GRADE_FILL[grade], stroke=INK, stroke_width=0.4)
            if h >= MIN_LABEL_H:
                svg.text(cx, y + h / 2 + 3, f"{GRADE_LETTER[grade]}{c[grade]}", size=8.5, anchor="middle")
        if label == base:
            svg.rect(cx - bar_w / 2 - 1.5, top - 1.5, bar_w + 3, plot_h + 3, fill="none", stroke=INK, stroke_width=1.8)
        tick = shown_value(label) + ("*" if label == base else "")  # "none (no cap)" for the passing speed
        svg.text(cx, top + plot_h + 12, tick, size=9 if text_width(tick, 9) <= slot else 8,
                 anchor="middle", weight="bold" if label == base else None)
        svg.text(cx, top + plot_h + 23, _slash(c, grades), size=8, anchor="middle", fill=MUTED)
    svg.line(left, top + plot_h, left + plot_w, top + plot_h, stroke=INK, stroke_width=0.8)


# ---------- heat map of the grid ----------


def _majority_fill(counts: Mapping[str, int], grades: Sequence[str]) -> tuple[str, float]:
    top = max(counts[g] for g in grades)
    winners = [g for g in grades if counts[g] == top]
    n = sum(counts[g] for g in grades)
    if len(winners) != 1:
        return NO_MAJORITY_FILL, 0.5
    return GRADE_FILL[winners[0]], 0.3 + 0.5 * top / n


def grid_figure(wp: Mapping, group: str) -> str:
    """The reaction_time_s x decel_m_s2 grid of one group as a heat map with the counts as the cell text."""
    grades, grid = wp["grades"], wp["grid"]
    ts, accels = grid["reaction_time_s"], grid["decel_m_s2"]
    n = wp["groups"][group]["n"]
    cell_w, cell_h, left = 74, 42, 112
    width = max(640, left + cell_w * len(accels) + 2 * MARGIN)
    registered = group in grid["registered_groups"]
    sub = _wrap(
        f"{grid['axes'][0]} (rows) x {grid['axes'][1]} (columns); the other parameters at baseline. Cell text = "
        "SAFE/SAFE_MARGINAL/UNSAFE counts. "
        + ("Group named by the registration for the grid. " if registered else
           "Not named by the registration for the grid; shown because its counts change. ")
        + "Fill = majority grade, lighter when the majority is smaller; grey = no majority.", width)
    top = 44 + 13 * len(sub) + 62
    height = top + cell_h * len(ts) + 64
    svg = Svg(
        width, height, f"WP5: {group}, grades over the reaction_time_s x decel_m_s2 grid",
        f"Heat map of the 5 x 5 grid for {group}: each cell shows the SAFE/SAFE_MARGINAL/UNSAFE counts, the fill is "
        "the majority grade; the baseline cell is outlined.",
    )
    svg.text(MARGIN, 22, f"{group}: grades over the grid (N = {n})", size=14, weight="bold")
    for k, line in enumerate(sub):
        svg.text(MARGIN, 38 + 13 * k, line, size=10, fill=MUTED)
    legend_y = 44 + 13 * len(sub) + 12
    end = _legend(svg, MARGIN, legend_y, grades, baseline_note=False)
    svg.rect(end, legend_y - 9, 11, 11, fill=NO_MAJORITY_FILL, stroke=INK, stroke_width=0.5)
    svg.text(end + 15, legend_y, "no majority", size=10)
    svg.text(left + cell_w * len(accels) / 2, top - 22, grid["axes"][1], size=10, anchor="middle", weight="bold")
    svg.text(MARGIN, top - 8, grid["axes"][0], size=10, weight="bold")
    bi, bj = grid["baseline_cell"]
    for j, a in enumerate(accels):
        svg.text(left + cell_w * (j + 0.5), top - 8, str(a) + ("*" if j == bj else ""), size=10, anchor="middle")
    for i, t in enumerate(ts):
        svg.text(left - 8, top + cell_h * (i + 0.5) + 4, str(t) + ("*" if i == bi else ""), size=10, anchor="end")
        for j in range(len(accels)):
            counts = grid["cells"][group][i][j]
            fill, opacity = _majority_fill(counts, grades)
            x, y = left + cell_w * j, top + cell_h * i
            svg.rect(x, y, cell_w, cell_h, fill=fill, fill_opacity=opacity, stroke="#ffffff", stroke_width=1)
            svg.text(x + cell_w / 2, y + cell_h / 2 + 4, _slash(counts, grades) + ("*" if (i, j) == (bi, bj) else ""),
                     size=11, anchor="middle", weight="bold" if (i, j) == (bi, bj) else None)
    bx, by = left + cell_w * bj, top + cell_h * bi
    svg.rect(bx, by, cell_w, cell_h, fill="none", stroke=INK, stroke_width=2.2)
    svg.text(MARGIN, top + cell_h * len(ts) + 22,
             "* = baseline value (the outlined cell). Descriptive; no test; N = arm rows of the group.",
             size=10, fill=MUTED)
    return svg.to_string()


# ---------- section 3: one distribution figure per quantity ----------


def nice_ticks(lo: float, hi: float, target: int = 5) -> list[float]:
    """Round tick values (steps of 1, 2, 2.5 or 5 times a power of ten) inside [lo, hi]."""
    if not hi > lo:
        return [lo]
    raw = (hi - lo) / target
    mag = 10 ** math.floor(math.log10(raw))
    step = next((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), 10 * mag)
    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)
    return [round(k * step, 10) for k in range(first, last + 1)]


def dist_figure(wp: Mapping, quantity: Mapping) -> str:
    """All points, a box (quartiles), the median and the min / max of one section 3 quantity per group, with the
    threshold lines that apply and N."""
    groups = [(g, quantity["groups"][g]) for g in quantity["group_order"] if quantity["groups"][g]["n"]]
    plotted = {g for g, _d in groups}
    thresholds = [t for t in quantity["thresholds"] if plotted & set(t["groups"])]  # only lines a plotted group has
    values = [v for _g, d in groups for v in d["values"]] + [t["value"] for t in thresholds]
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.04 or 0.5
    lo, hi = lo - pad, hi + pad
    row_h, left, plot_w = 40, 196, 420
    legend = [(t["name"], t["value"], t["role"]) for t in thresholds]
    unique_legend = list(dict.fromkeys(legend))
    width = left + plot_w + 2 * MARGIN
    caption = f"{quantity['definition']}. Field: {quantity['field']} ({quantity['source']})."
    if quantity.get("distinct_from"):
        caption += f" This is {quantity['distinct_from']}."
    caption += " " + grouping_caption(wp["distributions"], [g for g, _d in groups])
    sub = _wrap(caption, width, 9.5)
    head = 58 + 13 * len(sub)
    plot_top = head + 8 + 14 * len(unique_legend)
    height = plot_top + row_h * len(groups) + 56
    unit = quantity["unit"]

    def x_of(v: float) -> float:
        return left + plot_w * (v - lo) / (hi - lo)

    svg = Svg(
        width, height, f"WP5 section 3: {quantity['name']} per group",
        f"All points, quartile box, median and min/max of {quantity['name']} ({unit}) for each group, with the "
        "threshold lines of safety_params.json that apply and N per group.",
    )
    svg.text(MARGIN, 22, f"{quantity['name']} ({unit}): distribution per group", size=14, weight="bold")
    svg.text(MARGIN, 38, "Every point is one run; box = quartiles, bar = median, whiskers = min and max. "
             "Descriptive; no interval.", size=10, fill=MUTED)
    y = 52
    for line in sub:
        svg.text(MARGIN, y, line, size=9.5, fill=MUTED)
        y += 13
    y = head + 8
    for name, value, role in unique_legend:
        dash = DASH_UNSAFE if "unsafe" in role else DASH_PASS
        svg.line(MARGIN, y - 3, MARGIN + 30, y - 3, stroke=INK, stroke_width=1.3, stroke_dasharray=dash)
        svg.text(MARGIN + 38, y, f"{name} = {value:g} {unit} ({role})", size=9.5)
        y += 14
    for tick in nice_ticks(lo, hi):
        svg.line(x_of(tick), plot_top, x_of(tick), plot_top + row_h * len(groups), stroke=GRID, stroke_width=0.6)
        svg.text(x_of(tick), plot_top + row_h * len(groups) + 14, f"{tick:g}", size=9, anchor="middle", fill=MUTED)
    svg.text(left + plot_w / 2, plot_top + row_h * len(groups) + 32, f"{quantity['name']} ({unit})", size=10,
             anchor="middle")
    for index, (group, d) in enumerate(groups):
        y0 = plot_top + row_h * index
        mid = y0 + row_h / 2 + 2
        svg.text(left - 8, mid - 3, group, size=9.5, anchor="end", weight="bold")
        n_text = f"N = {d['n']}" + (f" of {d['runs']} runs" if d["n"] != d["runs"] else "")
        svg.text(left - 8, mid + 9, n_text, size=8.5, anchor="end", fill=MUTED)
        for t in thresholds:
            if group in t["groups"]:
                dash = DASH_UNSAFE if "unsafe" in t["role"] else DASH_PASS
                svg.line(x_of(t["value"]), y0 + 1, x_of(t["value"]), y0 + row_h - 1, stroke=INK, stroke_width=1.3,
                         stroke_dasharray=dash)
                svg.text(x_of(t["value"]) + 3, y0 + 8, f"{t['value']:g}", size=8, fill=MUTED)
        svg.line(x_of(d["min"]), mid, x_of(d["max"]), mid, stroke="#555555", stroke_width=1)
        for end in (d["min"], d["max"]):
            svg.line(x_of(end), mid - 5, x_of(end), mid + 5, stroke="#555555", stroke_width=1)
        box_w = max(x_of(d["q3"]) - x_of(d["q1"]), 1)
        svg.rect(x_of(d["q1"]), mid - 8, box_w, 16, fill="#f0f0f0", stroke="#555555", stroke_width=1)
        svg.line(x_of(d["median"]), mid - 8, x_of(d["median"]), mid + 8, stroke=INK, stroke_width=2.2)
        for k, v in enumerate(d["values"]):
            svg.circle(x_of(v), mid + ((k % 3) - 1) * 4.5, 2.4, fill=INK, fill_opacity=0.65)
    return svg.to_string()


# ---------- all figures ----------


def wp5_figures(wp: Mapping) -> dict[str, str]:
    """``{path relative to the repository root: svg text}`` of every WP5 figure."""
    out: dict[str, str] = {}
    for parameter in wp["parameters"]:
        out[f"{FIGURE_DIR}/param_{parameter['id']}.svg"] = param_figure(wp, parameter)
    grid = wp["grid"]
    for group in grid["registered_groups"] + grid["also_changes"]:
        out[f"{FIGURE_DIR}/grid_{_file_stem(group)}.svg"] = grid_figure(wp, group)
    for quantity in wp["distributions"]["quantities"]:
        out[f"{FIGURE_DIR}/dist_{quantity['name']}.svg"] = dist_figure(wp, quantity)
    return out
