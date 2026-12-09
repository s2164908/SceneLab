"""A9: the cold review's offline checks -- the mutation sample's parents and composition, where the misses fall, the
seed-by-seed agreement, the dates, the census sensitivity, the guardrail control episodes, Enhanced Determinism and
what a seed changes (analysis/sample_checks.py, analysis/fault_census.py ``sensitivity``, Table 1's outcome marks in
analysis/taxonomy.py, the runtime facts of analysis/export_runtime_facts.py) and their macros."""

import copy
import json
import re
from pathlib import Path

import pytest

import analysis.export_runtime_facts as rf
from analysis.fault_census import _off_lane_hit, fault_census, load_census_inputs
from analysis.paper_numbers import A9_NUMBERS, NUMBERS, numbers_tex
from analysis.review_v1 import ReviewError
from analysis.sample_checks import NOTE, PARENT_WORDS, load_sample_inputs, note_md, sample_checks
from analysis.taxonomy import operator_outcome

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def inputs():
    return load_sample_inputs(REPO)


@pytest.fixture(scope="module")
def checks(review):
    return review["sample_checks"]


@pytest.fixture(scope="module")
def macros(review):
    tex = numbers_tex({"review_v1.json": review}, A9_NUMBERS)
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


A9_MACROS = {
    "SampleParents": "8", "SampleParentsSite": "3", "SampleParentsBenchmark": "5", "SampleParentsHumanoid": "3",
    "SampleParentsVehicle": "2", "SampleParentsManipulator": "2", "SampleParentsWheeled": "1",
    "SampleParentsKnownError": "2", "SampleParentsNoKnownFault": "6", "SampleParentsHumanoidNoKnownFault": "3",
    "SampleXOpsBothPlacements": "1", "SampleEquivParentsWith": "4", "SampleEquivParentsWithout": "2",
    "SampleEquivOpsKnownError": "5",
    "OpsOutcomeFBlocked": "6", "OpsOutcomeFAllMatched": "5", "OpsOutcomeFSomeMatched": "1",
    "OpsOutcomeFNoneMatched": "3", "OpsOutcomeXBlocked": "1", "OpsOutcomeXAllMatched": "0",
    "OpsOutcomeXSomeMatched": "0", "OpsOutcomeXNoneMatched": "4",
    "MissFHumanoidExecuted": "2", "MissFHumanoidMatched": "1", "MissFHumanoidNotMatched": "1",
    "MissFOtherExecuted": "16", "MissFOtherMatched": "9", "MissFOtherNotMatched": "7",
    "MissXHumanoidExecuted": "0", "MissXHumanoidMatched": "0", "MissXHumanoidNotMatched": "0",
    "MissXOtherExecuted": "8", "MissXOtherMatched": "0", "MissXOtherNotMatched": "8",
    "SplitFHumanoidFailedUnanimous": "2", "SplitFHumanoidFailedFourOne": "0", "SplitFHumanoidFailedThreeTwo": "0",
    "SplitFHumanoidMatchedUnanimous": "2", "SplitFHumanoidMatchedFourOne": "0", "SplitFHumanoidMatchedThreeTwo": "0",
    "SplitFOtherFailedUnanimous": "16", "SplitFOtherFailedFourOne": "0", "SplitFOtherFailedThreeTwo": "0",
    "SplitFOtherMatchedUnanimous": "16", "SplitFOtherMatchedFourOne": "0", "SplitFOtherMatchedThreeTwo": "0",
    "SplitXHumanoidFailedUnanimous": "0", "SplitXHumanoidFailedFourOne": "0", "SplitXHumanoidFailedThreeTwo": "0",
    "SplitXHumanoidMatchedUnanimous": "0", "SplitXHumanoidMatchedFourOne": "0", "SplitXHumanoidMatchedThreeTwo": "0",
    "SplitXOtherFailedUnanimous": "6", "SplitXOtherFailedFourOne": "1", "SplitXOtherFailedThreeTwo": "1",
    "SplitXOtherMatchedUnanimous": "8", "SplitXOtherMatchedFourOne": "0", "SplitXOtherMatchedThreeTwo": "0",
    "SplitXFailedSplitK": "2",
    "EquivRunsHumanoidK": "7", "EquivRunsOtherK": "0",
    "FixFirstCommitDate": "2026-11-08", "FixFirstLaunchDate": "2026-11-08", "BatchFirstDate": "2026-11-06",
    "BatchLastDate": "2026-11-07",
    "CensusOffLaneHalfWidthLowM": "0.8", "CensusOffLaneHalfWidthLowK": "17", "CensusOffLaneHalfWidthLowRegenK": "4",
    "CensusOffLaneHalfWidthHighM": "1.0", "CensusOffLaneHalfWidthHighK": "18",
    "CensusOffLaneHalfWidthHighRegenK": "5", "CensusOffLaneSameAboveM": "0.8", "CensusOffLaneSameUpToM": "1.8",
    "CensusSizeHitTableTopM": "0.08", "CensusSizeHitDeckOut": "25", "CensusSizeLowerBoundMaxM": "0.75",
    "GeOneControlStopN": "4", "GeOneControlStopCheckerPassK": "0", "GeOneRuns": "5", "GeOneRunsCheckerPassK": "0",
    "EnhancedDeterminismRefs": "16", "EnhancedDeterminismValue": "0",
    "SeedActorLateralMaxM": "0.1", "SeedActorAlongMaxM": "0.2", "SeedActorYawMaxDeg": "2.0", "SeedPropMaxM": "0.005",
    "SeedPropYawMaxDeg": "2.0", "SeedStartDelayMaxS": "0.2", "SeedHumanoidLateralM": "0.05", "SeedHumanoidAlongM": "0.1",
    "SeedHumanoidYawDeg": "2.0", "SeedHumanoidDelayS": "0.1", "SeedVehicleLateralM": "0.1",
    "SeedVehicleAlongM": "0.2", "SeedVehicleYawDeg": "0.5", "SeedVehicleDelayS": "0.2",
}


def test_the_a9_macros_are_pinned_registered_once_and_add_only(macros):
    names = [n.name for n in A9_NUMBERS]
    assert len(names) == len(set(names)) and set(names) == set(A9_MACROS)
    assert macros == A9_MACROS
    every = [n.name for n in NUMBERS]
    assert len(every) == len(set(every))
    older = {(n.source, n.path) for n in NUMBERS if n.name not in set(names)}
    assert not [n.name for n in A9_NUMBERS if (n.source, n.path) in older]  # no older macro read anew
    assert all(n.meaning and n.source == "review_v1.json" for n in A9_NUMBERS)
    assert all(n.path[0] in ("sample_checks", "taxonomy", "census") for n in A9_NUMBERS)


def test_the_committed_json_and_note_are_what_the_functions_compute(review, inputs, checks):
    assert sample_checks(review, inputs) == checks
    assert (REPO / NOTE).read_text(encoding="utf-8") == note_md(checks, review["census"])
    assert fault_census(load_census_inputs(REPO))["sensitivity"] == review["census"]["sensitivity"]


# ---------- 1. the parents and the sample ----------

def test_the_eight_parents(checks):
    parents = {p["parent"]: p for p in checks["parents"]}
    assert set(parents) == set(PARENT_WORDS)
    assert {p for p, v in parents.items() if v["known_error"]} == {"i27-s2-w1", "s31-c2"}
    assert {p for p, v in parents.items() if v["humanoid"]} == {"i27-s5-w1", "s31-c5", "s31-c6"}
    assert {p: v["robot"] for p, v in parents.items() if v["robot"] in ("vehicle", "wheeled robot")} == {
        "i27-s8-w1": "vehicle", "s31-c8": "vehicle", "s31-c7": "wheeled robot"}
    assert {p for p, v in parents.items() if v["set"] == "site"} == {"i27-s2-w1", "i27-s5-w1", "i27-s8-w1"}
    for p in parents.values():  # the wording is the census's own for the task id; the paper names no id
        assert PARENT_WORDS[p["parent"]][3] in p["wording"]


def test_the_combinations_add_up_to_the_reconciliation(checks, review):
    rec = review["rq1_detection"]["reconciliation"]
    combos = [c for p in checks["parents"] for c in p["combinations"]]
    assert len(combos) == rec["combos"] == 116
    assert sum(c["kind"] == "not applicable" for c in combos) == rec["not_applicable"] == 18
    assert sum(c["state"] == "blocked" for c in combos) == rec["blocked"] == 38
    assert sum(c["state"] == "executed" for c in combos) == rec["executed"] == 60
    assert sum(c["kind"] == "defect" and c["state"] != "not generated" for c in combos) == rec["defect"] == 64
    assert sum(c["kind"] == "equivalent" for c in combos) == 34
    # every executed equivalent mutant was passed by the checker by majority
    assert {c["checker"] for c in combos if c["kind"] == "equivalent"} == {"pass"}


def test_how_x_and_the_equivalent_mutants_arise(checks):
    x = checks["composition"]["x"]
    assert x["mutants"] == 12 and x["operators_scored"] == 5 and x["blocked"] == 4
    assert {op: v["mutants"] for op, v in x["operators"].items()} == {
        "load_oversized": 2, "target_sunk": 2, "target_too_small": 2, "truck_featherweight": 2, "view_occluded": 4}
    assert x["operators"]["view_occluded"]["blocked"] == 4  # the 4 X mutants matched, all before the engine
    eq = checks["composition"]["equivalent"]
    assert (eq["no_known_fault"], eq["known_error"]) == (24, 10)
    assert eq["parents_no_known_fault_with_equivalents"] == ["i27-s5-w1", "i27-s8-w1", "s31-c5", "s31-c8"]
    assert eq["parents_no_known_fault_without"] == ["s31-c6", "s31-c7"]
    assert eq["operators"]["eq_decor_no_shadow"]["parents_known_error"] == []
    assert eq["operators_on_known_error_parents"] == 5


@pytest.mark.parametrize(("tally", "outcome"), [
    ({"n": 4, "a": 4, "a_matched": 4, "no_verdict": 0, "matched": {"no_parse": {"k": 4}}}, "blocked"),
    ({"n": 4, "a": 2, "a_matched": 2, "no_verdict": 0, "matched": {"no_parse": {"k": 4}}}, "all"),
    ({"n": 2, "a": 0, "a_matched": 0, "no_verdict": 0, "matched": {"no_parse": {"k": 2}}}, "all"),
    ({"n": 4, "a": 2, "a_matched": 2, "no_verdict": 0, "matched": {"no_parse": {"k": 2}}}, "some"),
    ({"n": 2, "a": 0, "a_matched": 0, "no_verdict": 0, "matched": {"no_parse": {"k": 0}}}, "none"),
])
def test_operator_outcome(tally, outcome):
    assert operator_outcome("op", tally) == outcome


@pytest.mark.parametrize("bad", [{"a_matched": 1}, {"no_verdict": 1}, {"n": 0, "a": 0, "a_matched": 0}])
def test_operator_outcome_refuses_an_unmatched_block_or_a_missing_verdict(bad):
    tally = {"n": 2, "a": 2, "a_matched": 2, "no_verdict": 0, "matched": {"no_parse": {"k": 2}}} | bad
    with pytest.raises(ReviewError):
        operator_outcome("op", tally)


def test_the_outcome_marks_agree_with_the_per_operator_tallies(checks, review):
    by_op = review["wp1_batch1"]["by_operator"]
    for op, outcome in checks["operator_outcomes"].items():
        t = by_op[op]["tally"]["mutant"]
        assert outcome == operator_outcome(op, t)
    all_matched = review["rq1_detection"]["operators"]["all_matched_ids"]["verify_v3"]
    f_ops = [op for op in all_matched if not by_op[op]["x_class"]]
    assert sorted(op for op, o in checks["operator_outcomes"].items()
                  if o in ("blocked", "all") and not by_op[op]["x_class"]) == sorted(f_ops)  # the text's 11 of 15


# ---------- 2. misses, seeds, equivalent runs, dates ----------

def test_where_the_misses_fall(checks):
    rows = checks["misses"]["mutants"]
    humanoid = [r for r in rows if r["humanoid"]]
    assert {r["mutant"] for r in humanoid} == {"shoreline_moved_closer__s31-c6__goal_and_scene",
                                              "water_off_route__s31-c6__goal_and_scene"}
    splits = {r["mutant"]: r["failed_split"] for r in rows if r["failed_split"] != "5-0"}
    assert splits == {"target_too_small__i27-s2-w1__scene_only": "4-1", "target_too_small__s31-c2__scene_only": "3-2"}
    assert {r["matched_split"] for r in rows} == {"5-0"}
    x = checks["misses"]["groups"]["X"]
    assert x["all"]["failed_split"] == 2 == sum(x[part]["failed_minority"][key] for part in ("humanoid", "not_humanoid")
                                                for key in ("one_off", "two_off"))


def test_the_equivalent_runs_are_named_with_their_seed_and_parent(checks):
    eq = checks["equivalent_runs"]
    runs = eq["judges"]["augmented"]["runs"]
    assert eq["same_runs"] and eq["checker"] == 0 and eq["counted_runs"] == 119
    assert {r["parent"] for r in runs} == {"i27-s5-w1", "s31-c5"} and all(r["humanoid"] for r in runs)
    assert [(r["mutant"].split("__")[0], r["parent"], r["seed"]) for r in runs] == [
        ("eq_hard_shadows", "i27-s5-w1", 55), ("eq_shadow_distance", "i27-s5-w1", 33),
        ("eq_shadow_distance", "s31-c5", 44), ("eq_sun_dimmer", "i27-s5-w1", 55), ("eq_sun_dimmer", "s31-c5", 22),
        ("eq_sun_dimmer", "s31-c5", 44), ("eq_sun_elevation", "i27-s5-w1", 11)]
    assert all(r["failed"] for j in ("augmented", "eval_v4") for r in eq["judges"][j]["runs"])


def test_the_dates(checks):
    d = checks["dates"]
    assert (d["batch"]["first"], d["batch"]["last"]) == ("2026-11-06T17:28:26+11:00", "2026-11-07T03:23:33+11:00")
    assert d["batch"]["parents_launches"] + d["batch"]["mutants_launches"] == 340
    assert d["fix_first_commit"] == "2026-11-08T14:58:50+11:00" and not d["fix_in_batch_code"]
    # A11 (PM): the fix was first used on 2026-11-08, earlier that day than the first counted rebuild (archive only)
    assert d["fix_first_counted_launch"] == "2026-11-08T21:47:22+11:00" and d["fix_first_launch_date"] == "2026-11-08"
    assert [e["started_at"] for e in d["fix_earlier_launches_archived"]] == ["2026-11-08T15:58:21+11:00",
                                                                           "2026-11-08T20:11:43+11:00"]
    assert d["batch"]["last"] < d["fix_first_commit"] < d["fix_earlier_launches_archived"][0]["started_at"]
    assert "first rebuild after it (the only committed runs that name the fix)" not in d["what"]


def test_a_parent_whose_census_wording_lacks_its_robot_is_refused(review, inputs):
    bad = copy.deepcopy(inputs)
    bad["prompts"]["s31-c7"] = ["Drive the humanoid somewhere."]
    with pytest.raises(ReviewError, match="s31-c7"):
        sample_checks(review, bad)


def test_a_fix_commit_in_the_batch_s_code_is_refused(review, inputs):
    bad = copy.deepcopy(inputs)
    bad["runtime_facts"]["object_order_fix"]["commits"][0]["ancestor_of_batch_head"] = True
    with pytest.raises(ReviewError, match="fix commit"):
        sample_checks(review, bad)


def test_a_dirty_batch_checkout_is_refused(review, inputs):
    bad = copy.deepcopy(inputs)
    bad["batch_provenance"]["mutants"]["dirty"] = True
    with pytest.raises(ReviewError, match="dirty"):
        sample_checks(review, bad)


def test_dates_are_compared_as_instants_not_strings():
    from analysis.sample_checks import _started
    rows = [{"started_at": "2026-11-07T00:30:00+11:00"}, {"started_at": "2026-11-06T14:00:00+00:00"}]
    # as strings the +00:00 stamp sorts first; as instants 14:00Z is 01:00 on the 7th at +11:00, after 00:30 there
    assert _started(rows) == {"first": "2026-11-07T00:30:00+11:00", "last": "2026-11-06T14:00:00+00:00",
                              "launches": 2}


def test_one_prop_macro_needs_equal_prop_ranges(review, inputs):
    bad = copy.deepcopy(inputs)
    bad["runtime_facts"]["seed"]["profile"]["capabilities"]["2"]["prop_along_m"] = 0.01
    with pytest.raises(ReviewError, match="sideways and along"):
        sample_checks(review, bad)


# ---------- 3. census sensitivity ----------

@pytest.mark.parametrize(("x", "w", "hit"), [(-1.0, 0.8, False), (-1.0, 0.9, True), (-1.5, 0.3, False),
                                             (-1.5, 0.31, True), (0.0, 1.8, False), (0.0, 1.81, True),
                                             (4.5, 0.9, False), (4.6, 0.9, True)])
def test_rule_4_with_another_half_width(x, w, hit):
    row = {"rule4": {"vehicles": [{"x": x}]}}
    assert _off_lane_hit(row, (-1.8, 5.4), w, 1e-9) is hit


def test_the_census_sensitivity(review):
    s = review["census"]["sensitivity"]
    assert [(h["half_width_m"], h["pooled"]["k"], h["pooled"]["n"]) for h in s["off_lane"]["half_widths"]] == [
        (0.8, 17, 71), (0.9, 18, 71), (1.0, 18, 71)]
    assert s["off_lane"]["same_count"] | {"what": None} == {"above_m": 0.8, "up_to_m": 1.8, "what": None}
    assert s["size"]["hit_table_tops_m"] == [0.08] and s["size"]["hits"] == 25
    assert s["size"]["hits_with_the_deck_out_of_range"] == 25 and s["size"]["other_table_tops_m"] == [0.75]
    # fix round 1: unchanged for any lower bound up to the other runs' table top, not for any bound above 0.08 m
    assert (s["size"]["hits_table_top_m"], s["size"]["lower_bound_unchanged_up_to_m"]) == (0.08, 0.75)


# ---------- 4. guardrail control episodes, Enhanced Determinism; 5. the seed ----------

def test_the_guardrail_control_episodes(checks):
    g = checks["guardrail_control"]
    assert (g["control_stops"], g["checker_passed"], g["seeds"]) == (4, 0, [22, 33, 44, 55])
    assert g["reading"] == ["not a reading"] and g["registered_pass"] == 0


def test_enhanced_determinism_is_off_at_every_ref(checks):
    ed = checks["enhanced_determinism"]
    assert ed["values"] == [0] and not ed["on"] and not ed["wp4_after_patches_touch_it"]
    assert {r["ref"][:8] for r in ed["refs"]} == {
        "561a38b2", "aacb7a96", "ad5085f5", "d08475c6", "e0e747b9",  # A9
        "6efbcb5e", "14df0713", "1fd38966", "9208dc00", "1884a777", "685ae30a", "b312e27d", "9e8e340e", "002a0e58",
        "96462b16",  # fix round 1
        "89a2ff5e"}  # fix round 2: the site figure's head
    assert ed["refs_n"] == 16 and ed["named_commits_read"] == 80 and ed["named_commits_pilot"] == 3
    assert ed["named_commits_roles"] == {"runtime ref": 16, "harness code": 1, "pilot": 3, "other named commit": 77}
    assert {a["commit"][:8] for a in ed["named_commits_not_in_repository"]} == {
        "0572d6ee", "05ce386c", "0be49dcd", "14f9c707", "3be2f884", "3e05b01e", "5d531e74", "6784aa8e", "6d2b36ca",
        "862f2cc2", "c850df38", "d749c309", "d8e0234c", "d9140b02", "dcd578c5", "efe7c1af", "fe59f33b"}
    assert ed["named_commits_other"] == 0


def test_the_seed(checks):
    seed = checks["seed"]
    assert seed["ref"].startswith("ad5085f5") and len(seed["lines"]) == len(rf.SEED_LINES)
    assert seed["by_robot"]["vehicle"] == {"actor_along_m": 0.2, "actor_lateral_m": 0.1, "actor_yaw_deg": 0.5,
                                           "start_delay_s": 0.2}
    assert seed["max"]["prop_lateral_m"] == seed["max"]["prop_along_m"]  # SeedPropMaxM is both


# ---------- the runtime facts export ----------

class FakeRepo:
    def __init__(self, files, commits=()):
        self.files, self.commits = files, set(commits)

    def blob(self, ref, path):
        return f"blob-{path}" if (ref, path) in self.files else None

    def text(self, ref, path):
        return self.files[(ref, path)]

    def log_path(self, path):
        return [("c1", "2026-10-27T20:58:15+11:00")]

    def is_ancestor(self, ancestor, ref):
        return False

    def date(self, ref):
        if ref not in self.commits:
            raise rf.ExportError("no such commit")
        return "2026-11-08T14:58:50+11:00"


def test_determinism_line_is_read_and_must_be_one():
    asset = "PhysicsManager:\n  m_EnableEnhancedDeterminism: 0\n  m_SolverType: 0\n"
    assert rf.determinism_at(FakeRepo({("r", rf.DYNAMICS): asset}), "r") == {"blob": f"blob-{rf.DYNAMICS}",
                                                                           "line": 2, "value": 0}
    with pytest.raises(rf.ExportError):
        rf.determinism_at(FakeRepo({("r", rf.DYNAMICS): asset + "  m_EnableEnhancedDeterminism: 1\n"}), "r")
    with pytest.raises(rf.ExportError):
        rf.determinism_at(FakeRepo({}), "r")


def test_the_refs_come_from_committed_files():
    refs = rf.ref_sources(REPO)
    assert all(re.fullmatch(r"[0-9a-f]{40}", r["ref"]) and r["sources"] for r in refs)
    assert any("mutants_results.json provenance.git_head" in s for r in refs for s in r["sources"])


def test_the_committed_runtime_facts_have_no_absolute_path():
    text = (REPO / rf.OUTPUT_DIR / rf.OUTPUT_NAME).read_text(encoding="utf-8")
    assert "/mnt/" not in text and "/home/" not in text and "/data/" not in text
    assert json.loads(text)["schema"] == rf.SCHEMA


@pytest.mark.skipif(not (rf.OLD_REPO_DEFAULT / ".git").exists(), reason="the old repository is not here")
def test_the_export_reproduces_the_committed_file():
    assert rf.main(["--check"]) == 0


def test_the_audit_finds_commits_under_every_commit_like_key(tmp_path):
    """Fix round 2: keys ending in _head, _commit or _ref count too (site_head, harness_commit, code_ref)."""
    sha = [f"{i:040x}" for i in range(1, 7)]
    (tmp_path / "data/v4/x").mkdir(parents=True)
    (tmp_path / "data/derived").mkdir()
    doc = {"site_head": sha[0], "code": {"harness_commit": sha[1]}, "code_ref": sha[2], "git_head": sha[3],
           "scene_sha256": "ab" * 32, "blob_sha": sha[4], "notes": sha[5]}
    (tmp_path / "data/v4/x/a.json").write_text(json.dumps(doc), encoding="utf-8")
    (tmp_path / "data/derived/b.json").write_text(json.dumps({"git_head": sha[5]}), encoding="utf-8")
    found = rf.named_commits(tmp_path)
    assert set(found) == set(sha[:4])
    assert found[sha[1]] == ["data/v4/x/a.json code.harness_commit"]
