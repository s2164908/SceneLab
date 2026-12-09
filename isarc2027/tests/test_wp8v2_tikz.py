"""A27: the paper's WP8-v2 boundary figure (registration section 4.6 item 2) as plain TikZ from review_v1.json wp8v2.

The picture is the committed derived file, regenerated identically; the plotted cells are the coarse-grid runs of the
review (count per panel and coordinates); wet and mud are two columns with no line between them; no pgfplots."""

import copy
import json
import re
from pathlib import Path

import pytest

from analysis import wp8v2_tikz as t

REPO = Path(__file__).resolve().parent.parent


def _doc() -> dict:
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))["wp8v2"]


def _layout(data):
    return t._Layout({f: [c["v_cmd"] for c in data["panels"][f]] for f in t.FRICTIONS}, data["y_top_s"])


def test_the_picture_is_deterministic_and_is_the_committed_file():
    doc = _doc()
    first = t.boundary_tikz(doc)
    assert first == t.boundary_tikz(copy.deepcopy(doc))
    assert first == (REPO / t.PAPER_FIGURE).read_text(encoding="utf-8")
    assert first.endswith("\\end{tikzpicture}\n") and first.count("\\begin{tikzpicture}") == 1
    assert "pgfplots" not in first and "\\input" not in first and "\\include" not in first
    # every line is a comment or TikZ; none starts like a generated-block marker of tex_blocks
    assert not any(line.startswith(("% >>>", "% <<<")) for line in first.splitlines())
    # fixed formatting: every coordinate has three decimals
    coords = re.findall(r"\((-?[0-9.]+),(-?[0-9.]+)\)", first)
    assert coords and all(re.fullmatch(r"-?\d+\.\d{3}", v) for pair in coords for v in pair)
    # \definecolor inside the picture (no stray space in horizontal mode, colours local to the picture)
    head, body = first.split("\\begin{tikzpicture}", 1)
    assert "\\definecolor" not in head and body.count("\\definecolor") == len(t.COLORS)


def test_the_plotted_cells_are_the_coarse_runs_of_the_review():
    doc = _doc()
    runs = doc["analysis"]["runs"]
    data = t.figure_data(doc)
    for friction, n in (("dry", 50), ("wet", 13), ("mud", 13)):
        want = sorted((r["v_cmd"], r["m"]["ttc0_s"], r["run_id"]) for r in runs
                      if r["set"] == "coarse" and r["friction"] == friction and r.get("m") is not None)
        got = sorted((c["v_cmd"], cell["ttc0_s"], cell["run_id"]) for c in data["panels"][friction] for cell in c["cells"])
        assert got == want and len(got) == n
    assert [c["v_cmd"] for c in data["panels"]["dry"]] == [3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    assert [c["v_cmd"] for c in data["panels"]["wet"]] == [c["v_cmd"] for c in data["panels"]["mud"]] == [5.0, 10.0]
    assert sum(1 for r in runs if r["set"] == "coarse") == 76
    assert data["y_top_s"] == 7.0  # the highest measured window end is 6.51 s (dry 6 m/s)


def test_a_few_markers_sit_at_the_measured_ttc0_of_their_column():
    doc = _doc()
    data = t.figure_data(doc)
    lay = _layout(data)
    text = t.boundary_tikz(doc)
    runs = {r["run_id"]: r for r in doc["analysis"]["runs"]}
    for rid in ("wp8v2-coarse-dry-v05-t2680-s22-l1", "wp8v2-coarse-dry-v05-t1490-s22-l1"):
        r = runs[rid]
        x, y = lay.centre[(r["friction"], r["v_cmd"])], lay.y(r["m"]["ttc0_s"])
        assert r["m"]["ttc0_s"] in (2.67927, 1.488951)
        if r["grade"] == "UNSAFE":  # triangle: apex above the centre
            assert f"{t._pt(x, y + t.MARK_R * 1.2)} -- {t._pt(x + t.MARK_R * 1.05, y - t.MARK_R * 0.75)}" in text
        else:  # SAFE_MARGINAL square: lower-left corner
            q = t.MARK_R * 0.85
            assert f"{t._pt(x - q, y - q)} rectangle {t._pt(x + q, y + q)}" in text
        corners = (t._pt(x, y), t._pt(x, y + t.MARK_R * 1.2), t._pt(x - t.MARK_R * 0.85, y - t.MARK_R * 0.85))
        marker = [line for line in text.splitlines() if line.startswith("\\path[") and any(c in line for c in corners)]
        colour = t.GRADE_STYLE[r["grade"]][1]
        assert len(marker) == 1 and f"draw={colour}" in marker[0]  # the boundary line through it is a \\draw
        assert (f"fill={colour}" if r["contact"] else "fill=white") in marker[0]
    # dry 5 m/s: the column centre and the scale
    assert lay.centre[("dry", 5.0)] == pytest.approx(t.X0_CM + t.COL_CM * 2.5)
    assert lay.y(7.0) == pytest.approx(t.PLOT_H_CM)


def test_dry_lines_join_the_columns_and_wet_and_mud_are_not_interpolated():
    doc = _doc()
    data = t.figure_data(doc)
    lay = _layout(data)
    text = t.boundary_tikz(doc)
    phys = [line for line in text.splitlines() if line.startswith(f"\\draw[{t.LINE_STYLE['phys']}]")]
    joins = sorted(line.count(" -- ") for line in phys)
    assert joins == [1, 1, 1, 1, 1, 7]  # dry: one line through 8 columns; wet, mud: 2 segments each; the legend: 1
    for friction in ("wet", "mud"):
        x0, x1 = lay.panels[friction]
        for line in text.splitlines():
            xs = [float(a) for a, _ in re.findall(r"\((-?[0-9.]+),(-?[0-9.]+)\)", line)]
            inside = [x for x in xs if x0 <= x <= x1]
            if len(inside) > 1 and not line.startswith(("\\draw[line width=0.4pt]", "\\draw[wpEightGrid")):
                # nothing but the frame and the grid spans the two speed columns of wet or mud
                assert max(inside) - min(inside) <= 2 * t.SEGMENT_HALF + 0.002, line  # 3-decimal rounding
    s = {c["key"]: c for f in t.FRICTIONS for c in data["panels"][f]}
    assert s["rays_only/mud/10"]["contact"]["above"] and s["rays_only/mud/10"]["prior"] == {"above": True, "y_s": 3.63}
    assert s["rays_only/wet/5"]["prior"] == {"above": False, "y_s": 2.51}
    assert s["rays_only/dry/5"]["contact"]["lower_s"] == 2.28914 and s["rays_only/dry/5"]["contact"]["upper_s"] == 2.67927


def test_the_size_and_the_greyscale_encoding():
    data = t.figure_data(_doc())
    lay = _layout(data)
    assert lay.right <= t.WIDTH_CM <= 8.07  # the paper's column width is 229.7 pt = 8.07 cm
    shapes = {shape for shape, _ in t.GRADE_STYLE.values()}
    assert len(shapes) == len(t.GRADE_STYLE)  # grade by shape too, not by colour only
    dashes = [re.search(r"dash pattern=[^,\]]+", s) for s in t.LINE_STYLE.values()]
    widths = [re.search(r"line width=([0-9.]+)pt", s).group(1) for s in t.LINE_STYLE.values()]
    assert len({(d.group(0) if d else None, wdt) for d, wdt in zip(dashes, widths)}) == len(t.LINE_STYLE)
    grades = sorted({cell["grade"] for f in t.FRICTIONS for c in data["panels"][f] for cell in c["cells"]})
    assert grades == ["SAFE_MARGINAL", "UNSAFE"]  # no coarse cell is graded SAFE, so the legend has no SAFE entry
    assert len(t.legend_items(grades)) <= 3 * len(t.LEGEND_COLS_CM)


def test_the_figure_stops_on_a_series_it_cannot_draw():
    doc = _doc()
    broken = copy.deepcopy(doc)
    broken["analysis"]["series"]["rays_only/wet/5"]["status"] = "calibration_failed"
    with pytest.raises(t.Wp8v2TikzError, match="not analysed"):
        t.boundary_tikz(broken)
    broken = copy.deepcopy(doc)
    rid = broken["analysis"]["series"]["rays_only/mud/5"]["run_ids"][0]
    for r in broken["analysis"]["runs"]:
        if r["run_id"] == rid and r["set"] == "coarse":
            r["grade"] = "n/a"
    if any(r["run_id"] == rid and r["set"] == "coarse" for r in broken["analysis"]["runs"]):
        with pytest.raises(t.Wp8v2TikzError, match="no marker"):
            t.boundary_tikz(broken)
    pending = copy.deepcopy(doc)
    pending["analysis"]["series"]["rays_only/dry/3"]["boundaries"]["primary"]["safe"] = {"pending": "grades"}
    assert t.figure_data(pending)["panels"]["dry"][0]["safe"] is None  # a pending boundary is left out, not drawn
    assert t.boundary_tikz(pending) != t.boundary_tikz(doc)
