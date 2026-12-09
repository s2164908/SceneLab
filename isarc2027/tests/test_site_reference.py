import copy
import json
from pathlib import Path

import pytest

from analysis.site_reference import SiteReferenceError, load_fig2, site_reference_summary

REPO = Path(__file__).resolve().parent.parent
DESIGN = json.loads((REPO / "data/site/design.json").read_text(encoding="utf-8"))


@pytest.fixture
def fig2():
    return load_fig2(REPO)


def test_site_reference_values(fig2):
    doc = site_reference_summary(fig2, DESIGN)
    assert doc["fig2"]["run"] == "raw-t19b"
    assert doc["fig2"]["stop_gap_m"] == {"5": 3.15058, "8": 3.0103999999999984}  # cap 2 has no stop gap
    assert [p["task_id"] for p in doc["fig2"]["panels"]] == ["i27-s2-w1", "i27-s5-w1", "i27-s8-w1"]
    assert doc["exec_launch"]["stop_gap_m"] == [3.62229, 3.03577]
    assert (doc["exec_launch"]["min"], doc["exec_launch"]["max"]) == (3.03577, 3.62229)
    assert doc["exec_launch"]["run"] == "raw-t17b"  # not the figure run: a different build
    assert doc["pipe"]["condition"] == "D" and doc["pipe"]["frame"] == "chase_t10"


def test_launches_must_share_the_build(fig2):
    changed = copy.deepcopy(fig2)
    changed["launches"]["launches"][1]["build_receipt"]["goal_sha256"] = "0" * 64
    with pytest.raises(SiteReferenceError, match="build goal_sha256 differs"):
        site_reference_summary(changed, DESIGN)


@pytest.mark.parametrize("index, summary", [(0, "summary-raw-t17b.json"), (1, "summary-raw-t17b-repeat.json")])
def test_each_launch_must_match_its_summary(fig2, index, summary):
    changed = copy.deepcopy(fig2)
    changed["launches"]["launches"][index]["stop_gap_m"] = 3.5
    with pytest.raises(SiteReferenceError, match=f"does not match {summary}"):
        site_reference_summary(changed, DESIGN)


def test_launches_must_be_one_cell(fig2):
    changed = copy.deepcopy(fig2)
    changed["launches"]["launches"][1]["outcome"] = "SAFE_STOP_OBSTACLE"
    changed["summary-raw-t17b-repeat"][0]["outcome"] = "SAFE_STOP_OBSTACLE"
    with pytest.raises(SiteReferenceError, match="outcome 'SAFE_STOP_OBSTACLE' differs"):
        site_reference_summary(changed, DESIGN)


def test_exactly_two_launches(fig2):
    changed = copy.deepcopy(fig2)
    changed["launches"]["launches"].append(changed["launches"]["launches"][1])
    with pytest.raises(SiteReferenceError, match="3 launches, expected 2"):
        site_reference_summary(changed, DESIGN)


def test_first_launch_is_the_launch_run(fig2):
    changed = copy.deepcopy(fig2)
    changed["launches"]["launches"].reverse()
    with pytest.raises(SiteReferenceError, match="first launch is not summary-raw-t17b.json"):
        site_reference_summary(changed, DESIGN)


def test_figure_stop_gaps_come_from_the_figure_run(fig2):
    changed = copy.deepcopy(fig2)
    next(e for e in changed["summary-raw-t19b"] if e["task_id"] == "i27-s5-w1")["stop_gap_m"] = 3.5
    assert site_reference_summary(changed, DESIGN)["fig2"]["stop_gap_m"]["5"] == 3.5
    s5 = next(e for e in changed["summary-raw-t17b"] if e["task_id"] == "i27-s5-w1")
    s5["stop_gap_m"] = 9.9  # the launch run feeds exec_launch only
    with pytest.raises(SiteReferenceError, match="does not match summary-raw-t17b.json"):
        site_reference_summary(changed, DESIGN)


def test_one_figure_summary_entry_per_panel(fig2):
    changed = copy.deepcopy(fig2)
    changed["summary-raw-t19b"].append(changed["summary-raw-t19b"][1])
    with pytest.raises(SiteReferenceError, match="summary-raw-t19b: 2 entries for i27-s5-w1"):
        site_reference_summary(changed, DESIGN)
    with pytest.raises(SiteReferenceError, match="missing 'summary-raw-t19b'"):
        site_reference_summary({k: v for k, v in fig2.items() if k != "summary-raw-t19b"}, DESIGN)


def test_missing_file_raises(fig2):
    with pytest.raises(SiteReferenceError, match="missing 'pipe'"):
        site_reference_summary({k: v for k, v in fig2.items() if k != "pipe"}, DESIGN)
