"""A11 (second external cold review; PM ruling R415 and the paper lane's list): the known-fault parents' row of
Table 2, Table 1's outcome letters, Table 3's note and rerun count, malformed output under census rule 2, the
pedestrian paths of the off-carriageway runs, the fix's first use as a date and the seed's start delay as drawn, and
their macros (add-only)."""

import copy
import json
import re
from pathlib import Path

import pytest

from analysis.fault_census import fault_census, load_census_inputs
from analysis.paper_numbers import A11_NUMBERS, NUMBERS, numbers_tex
from analysis.review_v1 import ReviewError
from analysis.sample_checks import _delay_draw, _delay_frames, load_sample_inputs, sample_checks

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def macros(review):
    tex = numbers_tex({"review_v1.json": review}, A11_NUMBERS)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


A11_MACROS = {
    "WpOneLayerParentsKnownErrorBlocked": "0", "WpOneLayerParentsKnownErrorExecuted": "2",
    "WpOneVThreeParentsKnownErrorFailKLo": "0.00", "WpOneVThreeParentsKnownErrorFailKHi": "0.66",
    "CensusRerunN": "25", "CensusRerunAllRuns": "27",
    "CensusMalformedFencedReplies": "12", "CensusMalformedFencedHitElsewhere": "3",
    "CensusOffLanePathN": "18", "CensusOffLanePathWideMinXM": "\\ensuremath{-}5.0",
    "CensusOffLanePathWideMaxXM": "5.0", "CensusOffLanePathWideK": "15", "CensusOffLaneStartOnPathK": "18",
    "SeedStartDelayActualMaxS": "0.18", "SeedHumanoidDelayActualS": "0.08", "SeedVehicleDelayActualS": "0.18",
    "SeedHumanoidDelayActualFrames": "4", "SeedVehicleDelayActualFrames": "9",
}


def test_the_a11_macros_are_pinned_registered_once_and_add_only(macros):
    names = [n.name for n in A11_NUMBERS]
    assert len(names) == len(set(names)) and set(names) == set(A11_MACROS)
    assert macros == A11_MACROS
    every = [n.name for n in NUMBERS]
    assert len(every) == len(set(every))
    older = {(n.source, n.path) for n in NUMBERS if n.name not in set(names)}
    assert not [n.name for n in A11_NUMBERS if (n.source, n.path) in older]  # no older macro read anew
    assert all(n.meaning and n.source == "review_v1.json" for n in A11_NUMBERS)


def test_the_macros_the_paper_lane_asked_for_exist(review):
    tsv = dict(line.split("\t")[:2] for line in (REPO / "data/derived/macros.tsv").read_text().splitlines())
    # the added checks' flags on the off-carriageway and size runs, and the vetoes on the old runs with no known fault
    assert (tsv["CensusOffLaneAddedFailK"], tsv["CensusOffLaneAddedFailN"]) == ("18", "18")
    assert (tsv["CensusSizeAddedFailK"], tsv["CensusSizeAddedFailN"]) == ("13", "13")
    assert (tsv["TThreePreAFalseAlarmCleanK"], tsv["TThreePreAFalseAlarmCleanN"]) == ("49", "70")
    assert (tsv["TThreePreIFalseAlarmCleanK"], tsv["TThreePreIFalseAlarmCleanN"]) == ("48", "70")
    # the configured bound stays, its description now says so
    assert tsv["SeedStartDelayMaxS"] == "0.2"
    desc = {line.split("\t")[0]: line.split("\t")[2] for line in (REPO / "data/derived/macros.tsv").read_text()
            .splitlines()}
    assert "configured bound" in desc["SeedStartDelayMaxS"] and "one-sided" in desc["SeedStartDelayMaxS"]
    assert "code fence is not a hit" in desc["CensusMalformedK"]
    # fix round 1: the added checks' flags, computed by the second implementation's code (its ids are the added checks)
    for name in ("CensusOffLaneAddedFailK", "CensusSizeAddedFailK"):
        assert "the added check's flags, as computed by the second implementation's code" in desc[name]
        assert "no augmented verdict is tabulated for the census runs" in desc[name]
        assert "was not run" not in desc[name]
    assert "SeedHumanoidDelayActualS" in desc["SeedHumanoidDelayS"]
    assert "SeedVehicleDelayActualS" in desc["SeedVehicleDelayS"]
    assert "SeedStartDelayActualMaxS" in desc["SeedStartDelayMaxS"]
    assert "Table 4" not in desc["CensusRerunN"]
    assert "15:58:21" in desc["FixFirstLaunchDate"] and "first rebuild after it" not in desc["FixFirstLaunchDate"]


# ---------- the seed's start delay ----------

def test_the_delay_draws_reproduce_the_frames_the_episode_receipts_record():
    # the receipts of the batch's launches (archive only) record start_delay_frames: capability 8 (vehicle, 0.2 s)
    # 9, 6, 7, 2, 9 and every other capability (0.1 s) 4, 3, 3, 1, 4 for seeds 11 to 55
    assert [_delay_frames(_delay_draw(s), 0.2) for s in (11, 22, 33, 44, 55)] == [9, 6, 7, 2, 9]
    assert [_delay_frames(_delay_draw(s), 0.1) for s in (11, 22, 33, 44, 55)] == [4, 3, 3, 1, 4]


def test_a_draw_just_below_one_stays_one_frame_under_the_bound():
    assert _delay_frames(0.999, 0.2) == 9 and _delay_frames(0.999, 0.1) == 4
    assert _delay_frames(0.0, 0.2) == 0


def test_the_start_delay_node(review):
    sd = review["sample_checks"]["start_delay"]
    assert sd["max_s"] == 0.18 and sd["configured_max_s"] == 0.2
    assert {r: (n["max_frames"], n["bound_frames"]) for r, n in sd["by_robot"].items()} == {
        "humanoid": (4, 4), "mobile manipulator": (4, 4), "vehicle": (9, 9), "wheeled robot": (4, 4)}
    assert "one-sided" in sd["what"]


def test_other_perturbation_code_is_refused(review):
    inputs = load_sample_inputs(REPO)
    bad = copy.deepcopy(inputs)
    for line in bad["runtime_facts"]["seed"]["lines"]:
        if line["path"].endswith("EpisodePerturbationV3.cs"):
            line["blob"] = "0" * 40
    with pytest.raises(ReviewError, match="perturbation code"):
        sample_checks(review, bad)


# ---------- census: rule 2, the rerun, the pedestrian paths ----------

@pytest.fixture(scope="module")
def census_inputs():
    return load_census_inputs(REPO)


def test_a_fenced_used_reply_counted_as_malformed_is_refused(census_inputs):
    bad = copy.deepcopy(census_inputs)
    row = next(r for r in bad["census"]["rows"] if r["planner_reply_kind"] == "code_fence" and not r["rule2"]["hit"])
    row["rule2"]["hits"].append({"seq": row["planner_seq"], "role": "planner", "shape": "ok", "reasons": [],
                                 "hit": True})
    with pytest.raises(ReviewError, match="rule-2 hit with neither"):
        fault_census(bad)


def test_a_fenced_used_reply_that_is_itself_a_hit_is_refused(census_inputs):
    # the second guard: the hit has text after its object (so the first guard passes), but it is the used planner
    # reply that the census reads as only wrapped in a code fence
    bad = copy.deepcopy(census_inputs)
    row = next(r for r in bad["census"]["rows"] if r["planner_reply_kind"] == "code_fence" and not r["rule2"]["hit"])
    row["rule2"]["hits"].append({"seq": row["planner_seq"], "role": "planner", "shape": "trailing",
                                 "reasons": ["b_trailing"], "hit": True})
    with pytest.raises(ReviewError, match="only wrapped in a code fence counts as malformed"):
        fault_census(bad)


def test_the_pedestrian_paths(review):
    pp = review["census"]["off_lane"]["pedestrian_path"]
    assert pp["n"] == 18 and pp["start_inside"] == 18
    assert pp["spans"] == [{"x_min": -5.0, "x_max": 5.0, "runs": 15}, {"x_min": -4.0, "x_max": 4.0, "runs": 2},
                           {"x_min": -3.5, "x_max": 5.0, "runs": 1}]
    assert "parents" not in json.dumps(pp["spans"])


def test_the_rerun_and_batch_counts(review):
    br = review["census"]["batch_runs"]
    assert br["rerun"] == {"runs": 27, "independent": 25}
    assert sum(b["independent"] for b in br.values()) == review["census"]["independent"]
