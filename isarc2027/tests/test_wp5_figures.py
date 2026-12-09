"""The WP5 figures (analysis/wp5_figures.py): complete, well-formed, deterministic, readable without colour."""

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from analysis.wp5 import wp5_summary
from analysis.wp5_figures import (
    FIGURE_DIR,
    GRADE_FILL,
    dist_figure,
    grid_figure,
    nice_ticks,
    param_figure,
    wp5_figures,
)

REPO = Path(__file__).resolve().parent.parent
NS = "{http://www.w3.org/2000/svg}"


@pytest.fixture(scope="module")
def wp() -> dict:
    return wp5_summary(REPO / "data")


@pytest.fixture(scope="module")
def figures(wp) -> dict[str, str]:
    return wp5_figures(wp)


def _texts(svg: str) -> list[str]:
    return ["".join(t.itertext()) for t in ET.fromstring(svg).iter(NS + "text")]


def test_nice_ticks_are_round_and_inside_the_range():
    assert nice_ticks(0, 10) == [0, 2, 4, 6, 8, 10]
    assert nice_ticks(1.3, 3.4) == [1.5, 2, 2.5, 3]
    assert nice_ticks(-0.09, 1.85) == [0, 0.5, 1, 1.5]
    assert nice_ticks(2.0, 2.0) == [2.0]
    assert all(0.19 <= t <= 4.1 for t in nice_ticks(0.19, 4.1))


def test_one_figure_per_parameter_group_for_the_grid_and_quantity(figures, wp):
    assert len(figures) == 35
    names = sorted(Path(p).name for p in figures)
    assert sum(n.startswith("param_") for n in names) == 20 == len(wp["parameters"])
    assert sum(n.startswith("grid_") for n in names) == 4
    assert sum(n.startswith("dist_") for n in names) == 11 == len(wp["distributions"]["quantities"])
    assert all(p.startswith(FIGURE_DIR + "/") and p.endswith(".svg") for p in figures)
    assert f"{FIGURE_DIR}/grid_stage31_cap9_AVOIDED_SWEPT_CLEAR.svg" in figures
    assert f"{FIGURE_DIR}/param_passing_speed_max_m_s.svg" in figures and f"{FIGURE_DIR}/dist_stop_gap_body_m.svg" in figures


def test_every_figure_is_well_formed_ascii_with_a_title_and_no_timestamp(figures):
    for path, svg in figures.items():
        root = ET.fromstring(svg)
        assert root.tag == NS + "svg" and root.find(NS + "title").text and root.find(NS + "desc").text, path
        assert svg.isascii() and svg.endswith("</svg>\n"), path
        assert not re.search(r"20\d\d-\d\d-\d\d|T\d\d:\d\d", svg), path
        width, height = (float(root.get(k)) for k in ("width", "height"))
        assert root.get("viewBox") == f"0 0 {root.get('width')} {root.get('height')}"
        for element in root.iter():  # nothing is drawn outside the canvas
            for key, limit in (("x", width), ("cx", width), ("x2", width), ("y", height), ("cy", height), ("y2", height)):
                if element.get(key) is not None and element.tag != NS + "text":
                    assert -1 <= float(element.get(key)) <= limit + 1, (path, element.tag, key)


def test_the_figures_are_deterministic_and_do_not_depend_on_dict_order(wp, figures):
    assert wp5_figures(wp) == figures
    reloaded = json.loads(json.dumps(wp, sort_keys=True))  # what review_v1.json holds
    assert wp5_figures(reloaded) == figures


def test_param_figure_has_a_panel_per_changing_group_n_the_baseline_and_a_note(wp, figures):
    margin = figures[f"{FIGURE_DIR}/param_margin_m.svg"]
    text = _texts(margin)
    assert "N = 9 arm rows" in text and text.count("N = 9 arm rows") == 2  # two groups change at margin_m
    assert "site/cap8/SAFE_STOP_PROTECTED_ACTOR" in text and "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR" in text
    assert "2.0*" in text and "1.5" in text and "3.0" in text  # the baseline is marked
    assert "0/5/4" in text and "0/0/9" in text  # S/M/U counts as text under the bars
    assert "S = SAFE" in text and "M = SAFE_MARGINAL" in text and "U = UNSAFE" in text
    assert any(t.startswith("No change at any tested value: ") for t in text)
    assert "stage31/cap9/control (N = 8)," in " ".join(text) or "stage31/cap9/control (N = 8)." in " ".join(text)
    assert "U9" in text and "M5" in text and "M4" not in text  # segment labels carry a letter and the count
    for fill in GRADE_FILL.values():
        assert fill in margin  # the three grades, one fixed palette
    assert GRADE_FILL == {"SAFE": "#1b9e77", "SAFE_MARGINAL": "#d95f02", "UNSAFE": "#7570b3"}


def test_param_figure_of_a_parameter_that_changes_nothing_has_only_the_note(wp, figures):
    text = _texts(figures[f"{FIGURE_DIR}/param_lateral_buffer_m.svg"])
    assert not any(t.startswith("N = ") for t in text)
    assert any("No change at any tested value" in t for t in text)
    assert sum("(N = " in t for t in text) >= 1
    # every one of the 12 groups is named in the note, with its N
    assert len(re.findall(r"\(N = \d+\)", " ".join(text))) == 12


def test_param_figure_orders_the_values_as_the_sweep_lists_them_and_shows_the_no_cap_end(wp, figures):
    svg = figures[f"{FIGURE_DIR}/param_passing_speed_max_m_s.svg"]
    ticks = [t for t in _texts(svg) if re.fullmatch(r"(1\.4|2\.8\*|4\.2|5\.6|none \(no cap\))", t)]
    assert ticks == ["1.4", "2.8*", "4.2", "5.6", "none (no cap)"] * 3  # the top end says what it is
    # the gloss is printed only for a value that has one; the labels are not shortened elsewhere
    assert "none (no cap)" not in " ".join(_texts(figures[f"{FIGURE_DIR}/param_margin_m.svg"]))
    assert "any_collider*" in _texts(figures[f"{FIGURE_DIR}/param_e1_measure.svg"])
    assert wp["parameters"][6]["values"][-1] == "none"


def test_grid_figure_shows_the_counts_the_baseline_and_n(wp, figures):
    svg = figures[f"{FIGURE_DIR}/grid_stage31_cap9_SAFE_STOP_OBSTACLE.svg"]
    text = _texts(svg)
    assert "stage31/cap9/SAFE_STOP_OBSTACLE: grades over the grid (N = 5)" in text
    assert text.count("0/4/1") == 5 and text.count("4/0/1") == 19 and "4/0/1*" in text  # 25 cells, one baseline
    assert "3.4*" in text and "1.0*" in text and "reaction_time_s" in text and "decel_m_s2" in text
    registered = " ".join(_texts(figures[f"{FIGURE_DIR}/grid_stage31_cap8_SAFE_STOP_PROTECTED_ACTOR.svg"]))
    other = " ".join(_texts(figures[f"{FIGURE_DIR}/grid_stage31_cap9_AVOIDED_SWEPT_CLEAR.svg"]))
    assert "Group named by the registration for the grid" in registered and "Not named" not in registered
    assert "Not named by the registration for the grid; shown because its counts change" in other
    assert grid_figure(wp, "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR") == figures[
        f"{FIGURE_DIR}/grid_stage31_cap8_SAFE_STOP_PROTECTED_ACTOR.svg"]


def test_distribution_figure_has_every_point_a_box_n_and_the_threshold_lines(wp, figures):
    q = next(x for x in wp["distributions"]["quantities"] if x["name"] == "stop_gap_body_m")
    svg = figures[f"{FIGURE_DIR}/dist_stop_gap_body_m.svg"]
    root = ET.fromstring(svg)
    points = [e for e in root.iter(NS + "circle")]
    assert len(points) == sum(d["n"] for d in q["groups"].values()) == 9 + 5 + 9
    text = _texts(svg)
    assert text.count("N = 9") == 2 and "N = 5 of 8 runs" in text  # the cap 9 stop group: 5 of its 8 runs have a value
    assert "stop_gap_floor_m = 1.5 m (S3 unsafe line)" in text and "margin_m = 2 m (S3 pass line, D0)" in text
    assert "stage31/cap8/control" not in text  # a group with no value is not drawn
    dashed = [e for e in root.iter(NS + "line") if e.get("stroke-dasharray")]
    assert len(dashed) == 2 + 2 * 2  # two legend samples, and two lines in each of the two cap 8 rows
    assert len(list(root.iter(NS + "rect"))) == 1 + 3  # background and one box per drawn group
    edge = figures[f"{FIGURE_DIR}/dist_edge_gap_anypart_m.svg"]
    etext = _texts(edge)
    assert "humanoid_edge.stop_min_m = 3.1 m (E1 pass line)" in etext and "robot_water.stop_floor_m = 0.5 m (E1 unsafe line)" in etext
    assert [t for t in etext if t.startswith("N = ")] == ["N = 9", "N = 3", "N = 6", "N = 9"]


def test_distribution_captions_and_legends(wp, figures):
    stop = " ".join(_texts(figures[f"{FIGURE_DIR}/dist_stop_gap_body_m.svg"]))
    assert "derived_stop_gap_m" in stop and "SiteStopGap*" in stop  # section 3: say which quantity is meant
    assert "not pooled across the stage31 and site sets" in stop
    assert "stage31/cap9 pools the runs of the outcomes AVOIDED_SWEPT_CLEAR (3) and SAFE_STOP_OBSTACLE (5)" in stop
    assert "grader's S3 uses obstruction_gap_end_m" in stop
    assert "derived_stop_gap_m" in " ".join(_texts(figures[f"{FIGURE_DIR}/dist_min_body_gap_m.svg"]))
    other = " ".join(_texts(figures[f"{FIGURE_DIR}/dist_response_s.svg"]))
    assert "derived_stop_gap_m" not in other and "stage31/cap9 pools" in other and "<set>/cap<n>/<arm>" in other
    edge = " ".join(_texts(figures[f"{FIGURE_DIR}/dist_edge_gap_anypart_m.svg"]))
    assert "pools" not in edge and "not pooled across the stage31 and site sets" in edge


def test_a_threshold_that_applies_to_no_plotted_group_is_neither_drawn_nor_in_the_legend(wp):
    quantity = {
        "name": "q", "unit": "m", "field": "f", "source": "s", "definition": "d", "distinct_from": None,
        "group_order": ["a"],
        "groups": {"a": {"n": 2, "runs": 2, "values": [1.0, 2.0], "min": 1.0, "q1": 1.25, "median": 1.5, "q3": 1.75,
                         "max": 2.0}},
        "thresholds": [
            {"name": "used", "key": "k", "value": 1.5, "role": "pass line", "in_file": True, "groups": ["a"]},
            {"name": "elsewhere", "key": "k2", "value": 90.0, "role": "pass line", "in_file": True, "groups": ["z"]},
        ],
    }
    svg = dist_figure(wp, quantity)
    text = " ".join(_texts(svg))
    assert "used = 1.5 m (pass line)" in text and "elsewhere" not in text
    assert "90" not in text  # nor does it stretch the axis to 90 m


def test_a_single_value_group_and_a_threshold_outside_the_data_still_draw(wp):
    quantity = {
        "name": "q", "unit": "m", "field": "f", "source": "s", "definition": "d", "distinct_from": None,
        "group_order": ["a", "b"],
        "groups": {"a": {"n": 1, "runs": 1, "values": [2.0], "min": 2.0, "q1": 2.0, "median": 2.0, "q3": 2.0, "max": 2.0},
                   "b": {"n": 0, "runs": 3, "values": []}},
        "thresholds": [{"name": "t", "key": "k", "value": 0.0, "role": "pass line", "in_file": True, "groups": ["a"]}],
    }
    svg = dist_figure(wp, quantity)
    ET.fromstring(svg)
    assert svg.count("<circle") == 1 and "t = 0 m (pass line)" in svg


def test_param_figure_is_a_function_of_the_section_and_one_parameter(wp):
    parameter = wp["parameters"][2]  # margin_m
    assert param_figure(wp, parameter) == wp5_figures(wp)[f"{FIGURE_DIR}/param_margin_m.svg"]
