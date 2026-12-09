"""WP8-sweep-v2 boundary figure for the paper (A27): registration section 4.6 item 2 as one plain-TikZ picture, three
panels side by side (dry, wet, mud) in one column width.

Data: ``review_v1.json`` key ``wp8v2`` only (``analysis``: the series and the runs), the same input as the SVG
boundary figures ``data/derived/figures/wp8v2/boundary_{dry,wet,mud}.svg`` (``analysis.wp8v2.boundary_figure``).
Standard library, no new dependency, no pgfplots (registration line 666; the paper loads plain ``tikz`` only).
Deterministic: fixed number formatting, data in sorted order, so the same input gives the same bytes.

Placement (A27): the brief puts this picture into a generated block ``fig_wp8v2`` of ``overleaf/main.tex`` inside Lane
B's figure environment of ``fig:wp8``; ``main.tex`` has no such environment yet (only the reference in section 6.3), so
the block is not placed and ``make_all`` writes the picture to ``PAPER_FIGURE`` instead.  Typeset at 6 pt in the
paper's layout it is 228.7 pt wide (column width 229.7 pt) and 123.6 pt tall (0.191 of the text height).

What is drawn, per adhesion panel (x = commanded speed, one column per speed; y = TTC_0 in s, one scale for the three
panels):

* every coarse-grid cell at its measured TTC_0 (the run's ``m.ttc0_s``); grade by shape and colour (SAFE circle,
  SAFE_MARGINAL square, UNSAFE triangle, no grade grey diamond), contact by fill (filled = contact, open = no contact,
  dashed outline = no contact verdict), as the strip figure of item 1 marks contact ("有接触的实心");
* TTC_phys(v) and TTC_env(v) (the series' ``lines``), TTC*_contact(v) and TTC*_safe(v) (version SAFE, the one item 2
  names; main reading, the measured window): a line through the boundary level (``x_s``, measured), the interval
  (lower, upper] as a bar beside the column, a one-sided "> x" as an arrow up from x;
* the first section 2.3 prediction (ray geometry, d6/d7: the registration's 事先推算 that 4.9 C17 keeps) dashed; a
  prediction "> 最高一档" as a dashed arrow up from the series' highest level;
* per speed the range (min-max over the series' runs) of the measured window's lower and upper ends as bands, and the
  nominal window's two ends as thin ticks.

Dry has eight speeds and its lines join the columns; wet and mud have two speeds (5, 10 m/s) and are drawn as two
columns with no line between them (item 2: 照实画两列，不插值).  Left out (they are in the SVG figures and the tables):
the refinement and reference runs, the second section 2.3 prediction (latch-gap rule), TTC*_safe for SAFE or
SAFE_MARGINAL, the nominal-window reading of the boundaries (equal to the main one in every series, checked by
``analysis/paper_batch2.py``), the per-cell N and the calibration sources (the caption's, item 4).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Final

from analysis import wp8v2 as w

FRICTIONS: Final = ("dry", "wet", "mud")
# A27: written by make_all; it becomes the generated block ``fig_wp8v2`` of overleaf/main.tex once the paper has the
# figure environment of ``fig:wp8`` (Lane B's caption and label) to hold it
PAPER_FIGURE: Final = "data/derived/figures/wp8v2/paper_boundary.tikz"
BLOCK: Final = "fig_wp8v2"
# geometry (cm): the picture is at most WIDTH_CM wide, the column width of the paper's two-column layout
WIDTH_CM: Final = 8.0
COL_CM: Final = 0.575  # one speed column
PLOT_H_CM: Final = 2.65
X0_CM: Final = 0.62  # left edge of the dry panel (room for the y ticks and label)
PANEL_GAP_CM: Final = 0.15
# the legend: four columns of three rows under the panels (x of each column's sample, cm); y of the first row
LEGEND_COLS_CM: Final = (0.0, 1.74, 3.52, 5.86)
LEGEND_Y_CM: Final = -0.78
LEGEND_STEP_CM: Final = 0.27
LEGEND_SAMPLE_CM: Final = 0.28
# offsets inside a column (cm from the column centre)
BAND_DX: Final = -0.17
BAND_HALF: Final = 0.028
NOMINAL_DX: Final = (-0.235, -0.105)
CONTACT_BAR_DX: Final = 0.14
SAFE_BAR_DX: Final = 0.21
SEGMENT_HALF: Final = 0.2  # wet / mud: a line value as a short segment across the column
ARROW_CM: Final = 0.2
MARK_R: Final = 0.045
FONT: Final = r"\fontsize{6}{7}\selectfont"

COLORS: Final = {  # name -> RGB 0-255 (colour-blind-safe; every item also differs by shape or dash, for greyscale)
    "wpEightSafe": (27, 158, 119), "wpEightMarginal": (217, 95, 2), "wpEightUnsafe": (117, 112, 179),
    "wpEightNoGrade": (158, 158, 158), "wpEightPhys": (0, 114, 178), "wpEightEnv": (0, 158, 115),
    "wpEightSafeLine": (204, 121, 167), "wpEightBand": (158, 202, 225), "wpEightNominal": (110, 110, 110),
    "wpEightGrid": (225, 225, 225),
}
GRADE_STYLE: Final = {"SAFE": ("circle", "wpEightSafe"), "SAFE_MARGINAL": ("square", "wpEightMarginal"),
                      "UNSAFE": ("triangle", "wpEightUnsafe"), None: ("diamond", "wpEightNoGrade")}
GRADE_LABEL: Final = {"SAFE": "SAFE", "SAFE_MARGINAL": r"SAFE\_MARGINAL", "UNSAFE": "UNSAFE", None: "no grade"}
LINE_STYLE: Final = {
    "phys": "draw=wpEightPhys, line width=0.5pt",
    "env": "draw=wpEightEnv, line width=0.6pt, dash pattern=on 2.4pt off 1pt on 0.6pt off 1pt",
    "contact": "draw=black, line width=0.9pt",
    "safe": "draw=wpEightSafeLine, line width=0.9pt, dash pattern=on 0.9pt off 0.9pt",
    "prior": "draw=black, line width=0.45pt, dash pattern=on 1.8pt off 1.2pt",
}
ARROW: Final = "-{Stealth[length=1.6pt, width=1.6pt]}"


class Wp8v2TikzError(ValueError):
    """The review section does not have what the figure draws."""


def _f(x: float) -> str:
    """Fixed formatting (3 decimals, no negative zero): the same bytes on every run."""
    s = f"{x:.3f}"
    return "0.000" if s == "-0.000" else s


def _pt(x: float, y: float) -> str:
    return f"({_f(x)},{_f(y)})"


class _Layout:
    """Where each panel and speed column sits, and the TTC_0 scale shared by the three panels."""

    def __init__(self, speeds: Mapping[str, Sequence[float]], y_top: float) -> None:
        self.y_top = y_top
        self.panels: dict[str, tuple[float, float]] = {}
        self.centre: dict[tuple[str, float], float] = {}
        x = X0_CM
        for friction in FRICTIONS:
            vs = speeds[friction]
            self.panels[friction] = (x, x + COL_CM * len(vs))
            for k, v in enumerate(vs):
                self.centre[(friction, v)] = x + COL_CM * (k + 0.5)
            x += COL_CM * len(vs) + PANEL_GAP_CM
        self.right = x - PANEL_GAP_CM

    def y(self, ttc: float) -> float:
        return ttc / self.y_top * PLOT_H_CM


def _series_by_friction(analysis: Mapping) -> dict[str, list[Mapping]]:
    out: dict[str, list[Mapping]] = {f: [] for f in FRICTIONS}
    for key in sorted(analysis["series"]):
        s = analysis["series"][key]
        if s["status"] != "analysed":
            raise Wp8v2TikzError(f"{key}: series status {s['status']!r}, not analysed")
        if s["friction"] not in out:
            raise Wp8v2TikzError(f"{key}: friction {s['friction']!r} is not one of {FRICTIONS}")
        out[s["friction"]].append(s)
    for friction, items in out.items():
        if not items:
            raise Wp8v2TikzError(f"no analysed series of {friction}")
        items.sort(key=lambda s: s["v_cmd"])
        if len({s["v_cmd"] for s in items}) != len(items):
            raise Wp8v2TikzError(f"{friction}: two series at one speed")
    return out


def coarse_cells(series: Mapping, runs: Mapping[str, Mapping]) -> list[dict]:
    """The coarse-grid runs of a series that the figure draws (those with a measurement), in set-TTC_0 order."""
    cells = []
    for rid in series["run_ids"]:
        r = runs[rid]
        if r["set"] != w.COARSE or r.get("m") is None:
            continue
        grade = r["grade"] if r["grade_state"] == "graded" else None
        if grade not in GRADE_STYLE:
            raise Wp8v2TikzError(f"{rid}: grade {grade!r} has no marker")
        cells.append({"run_id": rid, "ttc0_s": r["m"]["ttc0_s"], "ttc0_set_s": r["ttc0_set_s"], "grade": grade,
                      "contact": r["contact"]})
    return sorted(cells, key=lambda c: (c["ttc0_set_s"], c["run_id"]))


def _boundary(series: Mapping, condition: str) -> dict | None:
    """The main-reading boundary as the figure draws it: level, interval ends, one-sided or not; None if not drawn."""
    b = series["boundaries"]["primary"][condition]
    if "pending" in b or b["kind"] == "undetermined" or b.get("x_s") is None:
        return None
    return {"kind": b["kind"], "x_s": b["x_s"],
            "lower_s": b.get("lower_s") if b["kind"] == "interval" else None,
            "upper_s": b.get("upper_s") if b["kind"] == "interval" else None,
            "above": b["kind"] == "above_highest"}


def _prior(series: Mapping) -> dict | None:
    p = series["prediction"]["first"]["predicted_s"]
    if p is None:
        return None
    if p == w.ABOVE_HIGHEST:
        return {"above": True, "y_s": max(series["levels"])}
    return {"above": False, "y_s": float(p)}


def _y_top(by: Mapping[str, Sequence[Mapping]], runs: Mapping[str, Mapping]) -> float:
    values = []
    for items in by.values():
        for s in items:
            win = s["windows"]["primary"]
            values += [win[end][k] for end in ("lower", "upper") for k in ("min", "max") if win[end][k] is not None]
            values += list(s["nominal_window_s"]) + [s["lines"]["ttc_phys_s"], s["lines"]["ttc_env_s"]]
            values += [c["ttc0_s"] for c in coarse_cells(s, runs)]
            for cond in ("contact", "safe"):
                b = _boundary(s, cond)
                if b:
                    values += [b["x_s"] + (ARROW_CM if b["above"] else 0.0)]
    return float(max(5, math.ceil(max(values))))


def figure_data(doc: Mapping) -> dict:
    """What the figure draws, per panel: speeds, cells, lines, boundaries, windows (the tests read this too)."""
    analysis = doc["analysis"]
    runs = {r["run_id"]: r for r in analysis["runs"]}
    by = _series_by_friction(analysis)
    panels = {}
    for friction, items in by.items():
        panels[friction] = [{
            "key": s["key"], "v_cmd": s["v_cmd"], "cells": coarse_cells(s, runs),
            "ttc_phys_s": s["lines"]["ttc_phys_s"], "ttc_env_s": s["lines"]["ttc_env_s"],
            "contact": _boundary(s, "contact"), "safe": _boundary(s, "safe"), "prior": _prior(s),
            "window": {end: (s["windows"]["primary"][end]["min"], s["windows"]["primary"][end]["max"])
                       for end in ("lower", "upper")},
            "nominal": tuple(s["nominal_window_s"]),
        } for s in items]
    return {"panels": panels, "y_top_s": _y_top(by, runs)}


# ---------- TikZ ----------


def _marker(out: list[str], x: float, y: float, grade: str | None, contact: bool | None) -> None:
    shape, colour = GRADE_STYLE[grade]
    if contact is None:
        style = f"draw={colour}, fill=white, line width=0.35pt, dash pattern=on 0.6pt off 0.5pt"
    elif contact:
        style = f"draw={colour}, fill={colour}, line width=0.35pt"
    else:
        style = f"draw={colour}, fill=white, line width=0.45pt"
    r = MARK_R
    if shape == "circle":
        out.append(rf"\path[{style}] {_pt(x, y)} circle[radius={_f(r)}];")
    elif shape == "square":
        q = r * 0.85
        out.append(rf"\path[{style}] {_pt(x - q, y - q)} rectangle {_pt(x + q, y + q)};")
    elif shape == "triangle":
        out.append(rf"\path[{style}] {_pt(x, y + r * 1.2)} -- {_pt(x + r * 1.05, y - r * 0.75)} -- "
                   rf"{_pt(x - r * 1.05, y - r * 0.75)} -- cycle;")
    else:
        out.append(rf"\path[{style}] {_pt(x, y + r * 1.1)} -- {_pt(x + r * 1.1, y)} -- {_pt(x, y - r * 1.1)} -- "
                   rf"{_pt(x - r * 1.1, y)} -- cycle;")


def _polyline(out: list[str], style: str, points: Sequence[tuple[float, float] | None]) -> None:
    """Consecutive points joined; a None breaks the line."""
    run: list[tuple[float, float]] = []
    for p in [*points, None]:
        if p is not None:
            run.append(p)
            continue
        if len(run) > 1:
            out.append(rf"\draw[{style}] " + " -- ".join(_pt(*q) for q in run) + ";")
        run = []


def _line_value(out: list[str], lay: _Layout, friction: str, cols: Sequence[Mapping], style: str, value_of) -> None:
    """Dry: one line through the columns; wet and mud: a short segment per column, never joined (no interpolation)."""
    pts = [None if (v := value_of(c)) is None else (lay.centre[(friction, c["v_cmd"])], lay.y(v)) for c in cols]
    if friction == "dry":
        _polyline(out, style, pts)
    else:
        for p in pts:
            if p is not None:
                out.append(rf"\draw[{style}] {_pt(p[0] - SEGMENT_HALF, p[1])} -- {_pt(p[0] + SEGMENT_HALF, p[1])};")


def _boundary_marks(out: list[str], lay: _Layout, friction: str, cols: Sequence[Mapping], cond: str, dx: float) -> None:
    style = LINE_STYLE[cond]
    _line_value(out, lay, friction, cols, style, lambda c: c[cond]["x_s"] if c[cond] else None)
    for c in cols:
        b = c[cond]
        if not b:
            continue
        x = lay.centre[(friction, c["v_cmd"])] + dx
        if b["lower_s"] is not None:
            out.append(rf"\draw[{style}, solid, line width=0.9pt] {_pt(x, lay.y(b['lower_s']))} -- "
                       rf"{_pt(x, lay.y(b['upper_s']))};")
        if b["above"]:
            y0 = lay.y(b["x_s"])
            out.append(rf"\draw[{style}, solid, line width=0.5pt, {ARROW}] {_pt(x, y0)} -- {_pt(x, y0 + ARROW_CM)};")


def legend_items(grades: Sequence[str | None]) -> list[tuple[str, str]]:
    """(sample kind, label) in reading order, column by column (three rows each)."""
    return [
        ("line:phys", r"TTC$_\mathrm{phys}$"), ("line:env", r"TTC$_\mathrm{env}$"), ("line:prior", "prior prediction"),
        ("line:contact", r"TTC$^{*}_\mathrm{contact}$"), ("line:safe", r"TTC$^{*}_\mathrm{safe}$ (SAFE)"),
        ("bar", "bar: interval"),
        ("band", "measured window ends"), ("nominal", "nominal window ends"), ("arrow", "above highest level"),
        *((f"grade:{g}", GRADE_LABEL[g]) for g in grades), ("filled", "filled: contact"),
    ]


def _legend(out: list[str], grades: Sequence[str | None]) -> None:
    items = legend_items(grades)
    rows = 3
    if len(items) > rows * len(LEGEND_COLS_CM):
        raise Wp8v2TikzError("the legend has more entries than places")
    sample = LEGEND_SAMPLE_CM
    for k, (kind, label) in enumerate(items):
        x, yy = LEGEND_COLS_CM[k // rows], LEGEND_Y_CM - LEGEND_STEP_CM * (k % rows)
        if kind.startswith("line:"):
            out.append(rf"\draw[{LINE_STYLE[kind[5:]]}] {_pt(x, yy)} -- {_pt(x + sample, yy)};")
        elif kind == "bar":
            out.append(rf"\draw[black, line width=0.9pt] {_pt(x + sample / 2 - 0.05, yy - 0.09)} -- "
                       rf"{_pt(x + sample / 2 - 0.05, yy + 0.09)};")
            out.append(rf"\draw[{LINE_STYLE['safe']}, solid] {_pt(x + sample / 2 + 0.07, yy - 0.09)} -- "
                       rf"{_pt(x + sample / 2 + 0.07, yy + 0.09)};")
        elif kind == "arrow":
            out.append(rf"\draw[black, line width=0.5pt, {ARROW}] {_pt(x + sample / 2, yy - 0.09)} -- "
                       rf"{_pt(x + sample / 2, yy + 0.09)};")
        elif kind == "band":
            out.append(rf"\fill[wpEightBand] {_pt(x + sample / 2 - BAND_HALF, yy - 0.09)} rectangle "
                       rf"{_pt(x + sample / 2 + BAND_HALF, yy + 0.09)};")
        elif kind == "nominal":
            out.append(rf"\draw[wpEightNominal, line width=0.4pt] {_pt(x + 0.07, yy)} -- {_pt(x + sample - 0.07, yy)};")
        elif kind.startswith("grade:"):
            g = kind[6:]
            _marker(out, x + sample / 2, yy, None if g == "None" else g, False)
        else:  # filled: contact
            _marker(out, x + sample / 2 - 0.07, yy, "UNSAFE", True)
            _marker(out, x + sample / 2 + 0.07, yy, "UNSAFE", False)
        out.append(rf"\node[anchor=west, inner sep=0pt] at {_pt(x + sample + 0.06, yy)} {{{label}}};")


def boundary_tikz(doc: Mapping) -> str:
    """The figure as one ``tikzpicture`` (TikZ code ending in a newline) from ``review_v1.json``'s ``wp8v2``: the
    WP8-sweep-v2 boundary figure (registration section 4.6 item 2), controller rays_only, main reading (each run's
    measured window). It has no LaTeX comment line, as it goes into main.tex as it is (A6b)."""
    data = figure_data(doc)
    panels = data["panels"]
    lay = _Layout({f: [c["v_cmd"] for c in panels[f]] for f in FRICTIONS}, data["y_top_s"])
    if lay.right > WIDTH_CM:
        raise Wp8v2TikzError(f"the panels are {lay.right:.2f} cm wide, more than {WIDTH_CM} cm")
    out = [
        rf"\begin{{tikzpicture}}[x=1cm, y=1cm, font={FONT}, line cap=butt, line join=miter]",
        # inside the picture: local to it, and no stray space in horizontal mode
        *(rf"\definecolor{{{name}}}{{RGB}}{{{r},{g},{b}}}" for name, (r, g, b) in COLORS.items()),
    ]
    top = PLOT_H_CM
    # horizontal grid and the y axis (one TTC_0 scale for the three panels)
    ticks = range(int(data["y_top_s"]) + 1)
    for friction in FRICTIONS:
        x0, x1 = lay.panels[friction]
        for t in ticks[1:-1]:
            out.append(rf"\draw[wpEightGrid, line width=0.3pt] {_pt(x0, lay.y(t))} -- {_pt(x1, lay.y(t))};")
    x_left = lay.panels["dry"][0]
    for t in ticks:
        out.append(rf"\draw[line width=0.3pt] {_pt(x_left - 0.05, lay.y(t))} -- {_pt(x_left, lay.y(t))};")
        out.append(rf"\node[anchor=east, inner sep=0pt] at {_pt(x_left - 0.08, lay.y(t))} {{{t}}};")
    out.append(rf"\node[rotate=90, anchor=south, inner sep=0pt] at {_pt(x_left - 0.36, top / 2)} "
               r"{measured TTC$_0$ (s)};")
    for friction in FRICTIONS:
        cols = panels[friction]
        x0, x1 = lay.panels[friction]
        # window ends: measured range as bands, nominal ends as thin ticks
        for c in cols:
            xc = lay.centre[(friction, c["v_cmd"])]
            for lo, hi in c["window"].values():
                if lo is None:
                    continue
                out.append(rf"\fill[wpEightBand] {_pt(xc + BAND_DX - BAND_HALF, lay.y(lo))} rectangle "
                           rf"{_pt(xc + BAND_DX + BAND_HALF, max(lay.y(hi), lay.y(lo) + 0.02))};")
            for end in c["nominal"]:
                out.append(rf"\draw[wpEightNominal, line width=0.4pt] {_pt(xc + NOMINAL_DX[0], lay.y(end))} -- "
                           rf"{_pt(xc + NOMINAL_DX[1], lay.y(end))};")
        _line_value(out, lay, friction, cols, LINE_STYLE["phys"], lambda c: c["ttc_phys_s"])
        _line_value(out, lay, friction, cols, LINE_STYLE["env"], lambda c: c["ttc_env_s"])
        _line_value(out, lay, friction, cols, LINE_STYLE["prior"],
                    lambda c: c["prior"]["y_s"] if c["prior"] and not c["prior"]["above"] else None)
        for c in cols:
            if c["prior"] and c["prior"]["above"]:
                xc, y0 = lay.centre[(friction, c["v_cmd"])], lay.y(c["prior"]["y_s"])
                out.append(rf"\draw[{LINE_STYLE['prior']}, {ARROW}] {_pt(xc, y0)} -- {_pt(xc, y0 + ARROW_CM)};")
        _boundary_marks(out, lay, friction, cols, "safe", SAFE_BAR_DX)
        _boundary_marks(out, lay, friction, cols, "contact", CONTACT_BAR_DX)
        for c in cols:
            xc = lay.centre[(friction, c["v_cmd"])]
            for cell in c["cells"]:
                _marker(out, xc, lay.y(cell["ttc0_s"]), cell["grade"], cell["contact"])
        # frame, speed ticks, panel title
        out.append(rf"\draw[line width=0.4pt] {_pt(x0, 0)} rectangle {_pt(x1, top)};")
        for c in cols:
            xc = lay.centre[(friction, c["v_cmd"])]
            out.append(rf"\draw[line width=0.3pt] {_pt(xc, 0)} -- {_pt(xc, -0.05)};")
            out.append(rf"\node[anchor=north, inner sep=0pt] at {_pt(xc, -0.08)} {{{c['v_cmd']:g}}};")
        out.append(rf"\node[anchor=south, inner sep=0pt] at {_pt((x0 + x1) / 2, top + 0.07)} {{{friction}}};")
    out.append(rf"\node[anchor=north, inner sep=0pt] at {_pt((lay.panels['dry'][0] + lay.right) / 2, -0.33)} "
               "{commanded speed (m/s)};")
    grades = sorted({cell["grade"] for f in FRICTIONS for c in panels[f] for cell in c["cells"]},
                    key=lambda g: list(GRADE_STYLE).index(g))
    _legend(out, grades)
    out.append(r"\end{tikzpicture}")
    return "\n".join(out) + "\n"
