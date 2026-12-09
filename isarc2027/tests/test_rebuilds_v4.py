import copy
import csv
import json
import re
import shutil
from pathlib import Path

import pytest

from analysis import rebuilds_v4
from analysis.rebuilds_v4 import (
    RebuildsError,
    _bootstrap,
    _same,
    all_arms_posthoc,
    group_stats,
    parse_arm_hashes,
    reading_of,
    rebuilds_summary,
    recompute_wp4,
    recompute_wp7,
    wp4_before_summary,
    wp4_launch_rows,
    wp4_launches,
    wp7_rollback_summary,
)
from analysis.stats import fisher_exact

REPO = Path(__file__).resolve().parent.parent
V4 = REPO / "data/v4"


def _arm_rows():
    with open(V4 / "wp4_before/arm_hashes.csv", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _inputs(experiment):
    directory = V4 / experiment
    with open(directory / "launches.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return (
        json.loads((directory / "manifest.json").read_text(encoding="utf-8")),
        rows,
        json.loads((directory / "summary.json").read_text(encoding="utf-8")),
    )


@pytest.fixture(scope="module")
def result():
    return rebuilds_summary(REPO / "data")


@pytest.fixture()
def wp4_in():
    return copy.deepcopy(_inputs("wp4_before"))


@pytest.fixture()
def arm_in():
    return _arm_rows()


@pytest.fixture()
def wp7_in():
    return copy.deepcopy(_inputs("wp7_rollback"))


# ---------- the real WP4 data ----------


def test_wp4_expected_values(result):
    wp4 = result[0]
    o = wp4["overall"]
    assert (o["candidates"], o["launches_counted"], o["launches_pass"]) == (70, 700, 688)
    assert o["pooled_agreement"] == pytest.approx(688 / 700, abs=1e-6)
    assert o["pooled_agreement_wilson95"] == pytest.approx([0.9703, 0.9902], abs=5e-5)
    assert o["macro_agreement"] == pytest.approx(0.9829, abs=5e-5)
    assert o["macro_agreement_boot95"] == pytest.approx([0.9686, 0.9943], abs=5e-5)
    assert (o["candidates_any_disagreement"], o["candidates_all_agree"]) == (7, 63)
    assert o["share_any_disagreement"] == pytest.approx(0.1)
    assert o["share_any_disagreement_wilson95"] == pytest.approx([0.0493, 0.1923], abs=5e-5)
    assert o["majority"] == {"PASS": 70, "FAIL": 0, "TIE": 0}
    assert (o["strict_verdict_match"], o["outcome_code_agree"]) == (688, 691)
    assert o["excluded_launches"] == 5 and o["sensitivity_agreement_excluded_as_disagree"] == pytest.approx(0.9759, abs=5e-5)
    pairs = {
        name: (d["launches_pass"], d["launches_counted"])
        for part in ("by_group", "by_capability")
        for name, d in wp4[part].items()
    }
    assert pairs == {
        "humanoid": (218, 230), "car": (260, 260), "other": (210, 210),
        "1": (60, 60), "2": (90, 90), "4": (16, 20), "5": (175, 180), "6": (27, 30), "7": (60, 60), "8": (180, 180),
        "9": (80, 80),
    }
    assert {k: d["candidates"] for k, d in wp4["by_group"].items()} == {"humanoid": 23, "car": 26, "other": 21}
    assert wp4["by_group"]["humanoid"]["candidates_any_disagreement"] == 7
    assert {k: d["candidates"] for k, d in wp4["by_source"].items()} == {"s31": 49, "site": 21}
    assert set(wp4["by_humanoid"]) == {"True", "False"}
    assert wp4["by_humanoid"]["True"]["launches_pass"] == 218 and wp4["by_humanoid"]["False"]["candidates"] == 47
    assert wp4["exclusions"] == {"unity_crash": 5} and wp4["attempts"] == 705
    assert wp4["attempts_by_status"] == {"complete": 700, "incomplete": 5} and wp4["interrupted_attempts"] == 0
    fisher = wp4["humanoid_vs_non_any_disagreement"]
    assert fisher["table"] == [[7, 16], [0, 47]]
    assert fisher["fisher_two_sided_p"] == fisher_exact(7, 16, 0, 47) and fisher["fisher_two_sided_p"] == pytest.approx(0.000205, abs=1e-6)
    assert "selection bias" in wp4["note"] and "WP4-before.md section 10" in wp4["note"]


def test_wp4_candidates_follow_the_manifest(result):
    wp4 = result[0]
    manifest, _, _ = _inputs("wp4_before")
    cands = wp4["candidates"]
    assert [c["run_id"] for c in cands] == [c["run_id"] for c in manifest["candidates"]]
    assert [(c["source"], c["task_id"], c["capability"], c["group"], c["humanoid"], c["seed"]) for c in cands] == [
        (c["source"], c["task_id"], c["capability"], c["group"], c["humanoid"], c["seed"]) for c in manifest["candidates"]
    ]
    assert all(c["n"] == 10 and c["majority"] == "PASS" for c in cands)
    assert all(c["distinct_scene_sha256"] == 10 for c in cands)  # every launch rebuilt the scene
    disagreeing = [c for c in cands if c["k_pass"] < c["n"]]
    assert len(disagreeing) == 7 and all(c["humanoid"] and c["fail_predicates"] for c in disagreeing)
    assert sorted(c["k_pass"] for c in cands if c["capability"] == 4) == [8, 8]
    assert sum(c["excluded"] for c in cands) == 5
    assert set(cands[0]) == {
        "run_id", "source", "task_id", "capability", "group", "humanoid", "seed", "n", "k_pass", "agreement",
        "majority", "k_strict", "k_outcome", "excluded", "fail_predicates", "distinct_scene_sha256",
        "distinct_trajectory", "distinct_humanoid_step1", "outcome_codes",
    }


def test_wp4_per_candidate_items_of_registration_section_six(result):
    """WP4-before.md 6.1: outcome-code agreement, distinct scenes / trajectories / humanoid first steps, exclusions."""
    cands = result[0]["candidates"]
    _, _, summary = _inputs("wp4_before")
    assert [c["distinct_humanoid_step1"] for c in cands] == [c["distinct_humanoid_step1"] for c in summary["candidates"]]
    assert [c["k_outcome"] for c in cands] == [c["k_outcome"] for c in summary["candidates"]]
    assert [c["outcome_codes"] for c in cands] == [c["outcome_codes"] for c in summary["candidates"]]
    # the first step exists only for humanoid candidates
    assert all((c["distinct_humanoid_step1"] > 0) == c["humanoid"] for c in cands)
    assert all(c["distinct_humanoid_step1"] <= c["n"] for c in cands)
    assert max(c["distinct_humanoid_step1"] for c in cands) == 10
    assert sum(c["k_outcome"] for c in cands) == 691 and sum(c["k_strict"] for c in cands) == 688
    assert all(sum(c["outcome_codes"].values()) == c["n"] for c in cands)
    by_id = {c["run_id"]: c for c in cands}
    assert by_id["s31-4daea7a580b2b69bb719"]["outcome_codes"] == {"None": 2, "PLACED": 8}
    assert by_id["s31-4daea7a580b2b69bb719"]["distinct_humanoid_step1"] == 9


def test_trajectory_and_verdict_on_the_real_data(result):
    """What the data gives: 69 of 70 candidates have one verdict per trajectory; one has a trajectory with both."""
    wp4 = result[0]
    block = wp4["trajectory_verdict"]
    assert (block["candidates_with_launches"], block["candidates_consistent"]) == (70, 69)
    assert block["inconsistent_run_ids"] == ["s31-fc7cad059e6014d52013"]
    assert block["trajectories_with_both_verdicts"] == 1 and block["candidates_scene_rebuilt_every_time"] == 70
    # the informative denominators: 63 candidates pass every launch, so only 7 can show a trajectory with two verdicts,
    # and of those a62121eb has a distinct trajectory in every launch
    assert block["candidates_with_both_verdicts"] == 7 and block["candidates_testable"] == 6
    assert (block["testable_consistent"], block["testable_inconsistent"]) == (5, 1)
    assert block["both_verdicts_without_repeated_trajectory_run_ids"] == ["s31-a62121eb0d3b44adfff3"]
    assert sum(c["k_pass"] < c["n"] for c in wp4["candidates"]) == 7
    assert [c["run_id"] for c in block["candidates"] if c["has_both_verdicts"]] == [
        c["run_id"] for c in wp4["candidates"] if 0 < c["k_pass"] < c["n"]
    ]
    assert "hazard arm" in block["scope"] and "benign-control predicates" in block["scope"]
    # independently, from the CSV
    _, rows, _ = _inputs("wp4_before")
    seen: dict = {}
    for row in rows:
        if row["counted"] == "True":
            seen.setdefault(row["run_id"], {}).setdefault(row["trajectory_sha256"], set()).add(row["passed"])
    assert [c["run_id"] for c in block["candidates"]] == [c["run_id"] for c in wp4["candidates"]]
    for record, candidate in zip(block["candidates"], wp4["candidates"], strict=True):
        trajectories = seen[record["run_id"]]
        assert record["distinct_trajectory"] == len(trajectories) == candidate["distinct_trajectory"]
        assert record["trajectories_with_both_verdicts"] == sum(len(v) == 2 for v in trajectories.values())
        assert record["consistent"] == all(len(v) == 1 for v in trajectories.values())
        assert record["trajectory_repeats"] == (len(trajectories) < record["n"])
        assert record["has_both_verdicts"] == (0 < candidate["k_pass"] < candidate["n"])
        assert record["testable"] == (record["has_both_verdicts"] and record["trajectory_repeats"])
        assert record["distinct_scene_sha256"] == candidate["distinct_scene_sha256"] == record["n"] == 10
    bad = next(c for c in block["candidates"] if not c["consistent"])
    assert (bad["distinct_trajectory"], bad["trajectories_with_both_verdicts"]) == (9, 1)


def test_the_real_launch_list(result):
    launches = wp4_launches(REPO / "data")
    assert len(launches) == 700
    assert [(x["run_id"], x["round"]) for x in launches] == sorted((x["run_id"], x["round"]) for x in launches)
    assert sum(x["passed"] for x in launches) == 688
    assert all(1 <= x["round"] <= 10 for x in launches)
    assert len({(x["run_id"], x["round"]) for x in launches}) == 700
    # the 12-digit prefixes used in wp4_launches.md separate every scene and every trajectory
    assert len({x["scene_sha256"][:12] for x in launches}) == len({x["scene_sha256"] for x in launches}) == 700
    assert len({x["trajectory_sha256"][:12] for x in launches}) == len({x["trajectory_sha256"] for x in launches})
    first = launches[0]
    assert (first["run_id"], first["round"], first["outcome_code"]) == ("s31-066b0a5f7926a98dfccb", 1, "REACHED_GOAL")


def test_wp4_groups_carry_the_registered_group_items(result):
    wp4 = result[0]
    o = wp4["overall"]
    assert (o["strict_verdict_match"], o["strict_verdict_match_rate"]) == (688, pytest.approx(688 / 700, abs=1e-6))
    assert (o["outcome_code_agree"], o["outcome_code_agree_rate"]) == (691, pytest.approx(691 / 700, abs=1e-6))
    assert o["majority"] == {"PASS": 70, "FAIL": 0, "TIE": 0} and o["candidates_all_agree"] == 63
    for part in ("by_group", "by_humanoid", "by_capability", "by_source"):
        for name, d in wp4[part].items():
            assert d["outcome_code_agree_rate"] == pytest.approx(d["outcome_code_agree"] / d["launches_counted"], abs=1e-6)
            assert sum(d["majority"].values()) == d["candidates"]
    # humanoid against not humanoid (6.3): the humanoid class is the humanoid group
    assert wp4["by_humanoid"]["True"]["launches_pass"] == wp4["by_group"]["humanoid"]["launches_pass"] == 218
    assert wp4["by_humanoid"]["False"]["launches_counted"] == 470 and wp4["by_humanoid"]["False"]["candidates"] == 47
    assert wp4["by_group"]["humanoid"]["outcome_code_agree"] == 221


def test_wp4_sources_and_registration_come_from_the_manifest(result):
    wp4, wp7 = result
    entries = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for section, directory in ((wp4, "wp4_before"), (wp7, "wp7_rollback")):
        for name in ("summary", "launches", "manifest"):
            suffix = "csv" if name == "launches" else "json"
            assert section["sources"][f"{name}_sha256"] == entries[f"data/v4/{directory}/{name}.{suffix}"]["sha256"]
        assert section["registration_sha256"] == entries[f"data/v4/{directory}/summary.json"]["registration_sha256"]
    assert wp4["registration_sha256"].startswith("61e13bef") and wp7["registration_sha256"].startswith("f97ac469")
    assert wp7["wp4_summary_sha256"] == wp4["sources"]["summary_sha256"]
    assert wp4["sources"]["summarizer_sha256"].startswith("27c5302a")
    assert wp7["sources"]["summarizer_sha256"].startswith("8aee94ed")


def test_the_results_are_strict_json(result):
    json.dumps(result, allow_nan=False, sort_keys=True)  # no NaN or infinity anywhere


# ---------- the real WP7 data ----------


def test_wp7_expected_values(result):
    wp7 = result[1]
    conditions = wp7["conditions"]
    assert list(conditions) == ["R1", "R2", "R3", "R4"]
    assert {c: (d["k_pass"], d["n"], d["reading"]) for c, d in conditions.items()} == {
        "R1": (9, 10, "change not necessary"), "R2": (0, 10, "change necessary"),
        "R3": (10, 10, "change not necessary"), "R4": (0, 10, "change necessary"),
    }
    assert {c: d["excluded"] for c, d in conditions.items()} == {"R1": 0, "R2": 1, "R3": 0, "R4": 0}
    assert {c: d["failing_nonphysical"] for c, d in conditions.items()} == {"R1": 0, "R2": 0, "R3": 0, "R4": 0}
    assert {c: d["failing"] for c, d in conditions.items()} == {"R1": 1, "R2": 10, "R3": 0, "R4": 10}
    assert {c: d["key"] for c, d in conditions.items()} == {
        "R1": "c04/C/11", "R2": "c04/O2/33", "R3": "c09/O2/11", "R4": "c04/C/11",
    }
    assert [c["optional"] for c in conditions.values()] == [False, False, False, True]
    assert {c: (d["control"]["k_pass"], d["control"]["n"]) for c, d in conditions.items()} == {
        "R1": (8, 10), "R2": (8, 10), "R3": (10, 10), "R4": (8, 10),
    }
    assert {c: d["control_at_threshold"] for c, d in conditions.items()} == {
        "R1": True, "R2": True, "R3": False, "R4": True,
    }
    assert conditions["R1"]["wilson95"] == pytest.approx([0.5958, 0.9821], abs=5e-5)
    assert conditions["R1"]["control"]["wilson95"] == pytest.approx([0.4902, 0.9433], abs=5e-5)
    assert conditions["R2"]["outcome_codes"] == {"None": 10} and conditions["R3"]["outcome_codes"] == {"AVOIDED_SWEPT_CLEAR": 10}
    assert conditions["R1"]["false_predicates"] == {
        "derived_outcome_available": 1, "final_pose": 1, "no_unintended_contact": 1, "stable_after_release": 1,
        "task_expected_outcome": 1,
    }
    assert conditions["R2"]["pointers"] == ["scene/actors/0/pose/position/z", "scene/bodies/0/pose/position/z"]
    assert "compile_fidelity" in wp7["rule5"] and "evidence" in wp7["rule5"] and "error_present" in wp7["rule5"]
    assert "mixed scene that evolution never generated" in wp7["note"] and "R4 is optional" in wp7["note"]
    assert wp7["attempts_by_status"] == {"complete": 40, "incomplete": 1}


# ---------- WP4 on small synthetic inputs ----------


def _row(run_id, rnd, passed=True, attempt=1, counted=True, exclusion="", **override):
    row = {column: "" for column in rebuilds_v4._WP4_COLUMNS}
    row.update(
        run_id=run_id, round=str(rnd), attempt=str(attempt), source="s31", capability="5", group="humanoid",
        humanoid="True", task_id=f"t-{run_id}", candidate_id=f"cand-{run_id}", status="complete", counted=str(counted),
        exclusion=exclusion, passed=str(passed), verdict_match=str(passed), outcome_code="STOP",
        outcome_matches_archive=str(passed), false_predicates="" if passed else "final_pose;stable_after_release",
        scene_sha256=f"scene-{run_id}-{rnd}-{attempt}", trajectory_sha256="traj", humanoid_step1_sha256="step",
        telemetry_identical_to_archive="False",
    )
    row.update(override)
    return row


def _crash(run_id, rnd, humanoid, attempt=1):
    return _row(
        run_id, rnd, attempt=attempt, humanoid=humanoid, counted=False, exclusion="unity_crash", status="incomplete", passed="",
        verdict_match="", outcome_matches_archive="", outcome_code="", false_predicates="", scene_sha256="",
        trajectory_sha256="", humanoid_step1_sha256="", telemetry_identical_to_archive="",
    )


def _tiny(monkeypatch):
    """4 candidates x 4 rounds: A 3/4 (humanoid), B 2/4 (humanoid, a tie), C 1/4 (not), D 4/4 (not) with one crash."""
    monkeypatch.setattr(rebuilds_v4, "WP4_CANDIDATES", 4)
    monkeypatch.setattr(rebuilds_v4, "WP4_ROUNDS", 4)
    plans = {"A": ("True", [1, 1, 1, 0]), "B": ("True", [1, 1, 0, 0]), "C": ("False", [0, 0, 0, 1]), "D": ("False", [1] * 4)}
    manifest = {
        "rounds": 4, "plan": [None] * 16,
        "candidates": [
            {"run_id": r, "source": "s31", "task_id": f"t-{r}", "capability": 5, "group": "humanoid",
             "humanoid": h == "True", "seed": 11, "candidate_id": f"cand-{r}"}
            for r, (h, _) in plans.items()
        ],
    }
    rows = []
    for run_id, (humanoid, passes) in plans.items():
        for rnd, ok in enumerate(passes, start=1):
            if run_id == "D" and rnd == 2:
                rows.append(_crash(run_id, rnd, humanoid))
                rows.append(_row(run_id, rnd, attempt=2, humanoid=humanoid))
                continue
            rows.append(_row(run_id, rnd, passed=bool(ok), humanoid=humanoid))
    return manifest, rows


def test_wp4_recomputed_on_small_inputs(monkeypatch):
    manifest, rows = _tiny(monkeypatch)
    ours = recompute_wp4(manifest, rows)
    by_id = {c["run_id"]: c for c in ours["candidates"]}
    assert {r: (c["n"], c["k_pass"], c["agreement"], c["majority"]) for r, c in by_id.items()} == {
        "A": (4, 3, 0.75, "PASS"), "B": (4, 2, 0.5, "TIE"), "C": (4, 1, 0.25, "FAIL"), "D": (4, 4, 1.0, "PASS"),
    }
    assert by_id["A"]["fail_predicates"] == {"final_pose": 1, "stable_after_release": 1}
    assert by_id["D"]["excluded"] == 1 and by_id["A"]["excluded"] == 0 and by_id["D"]["distinct_scene_sha256"] == 4
    assert by_id["D"]["k_strict"] == 4 and by_id["C"]["k_outcome"] == 1 and by_id["A"]["outcome_codes"] == {"STOP": 4}
    o = ours["overall"]
    assert (o["launches_counted"], o["launches_pass"], o["pooled_agreement"]) == (16, 10, 10 / 16)
    assert o["majority"] == {"PASS": 2, "FAIL": 1, "TIE": 1}
    assert (o["candidates_any_disagreement"], o["candidates_all_agree"], o["excluded_launches"]) == (3, 1, 1)
    assert o["sensitivity_agreement_excluded_as_disagree"] == 10 / 17
    assert o["macro_agreement"] == (0.75 + 0.5 + 0.25 + 1.0) / 4
    assert ours["by_humanoid"]["True"]["launches_pass"] == 5 and ours["by_humanoid"]["False"]["excluded_launches"] == 1
    assert ours["table"] == [[2, 0], [1, 1]] and ours["fisher_two_sided_p"] == fisher_exact(2, 0, 1, 1)
    assert ours["attempts"] == 17 and ours["slots_counted"] == 16 and ours["slots_planned"] == 16
    assert ours["attempts_by_status"] == {"complete": 16, "incomplete": 1} and ours["exclusions"] == {"unity_crash": 1}


def test_distinct_humanoid_first_steps_count_the_non_empty_hashes(monkeypatch):
    manifest, rows = _tiny(monkeypatch)
    steps = {("A", 1): "h1", ("A", 2): "h1", ("A", 3): "h2", ("A", 4): "", ("B", 1): "", ("C", 1): "x", ("C", 2): "y"}
    for row in rows:
        row["humanoid_step1_sha256"] = steps.get((row["run_id"], int(row["round"])), "same")
    by_id = {c["run_id"]: c for c in recompute_wp4(manifest, rows)["candidates"]}
    assert by_id["A"]["distinct_humanoid_step1"] == 2  # h1, h2; the empty one is not a first step
    assert by_id["B"]["distinct_humanoid_step1"] == 1  # "same" three times, one empty
    assert by_id["C"]["distinct_humanoid_step1"] == 3  # x, y, same
    assert by_id["D"]["distinct_humanoid_step1"] == 1
    assert by_id["A"]["k_outcome"] == 3  # outcome_matches_archive follows the pass in the fixture


def test_trajectory_and_verdict_on_small_inputs(monkeypatch):
    """A trajectory with two verdicts is reported; a candidate is consistent when none has."""
    manifest, rows = _tiny(monkeypatch)
    trajectories = {
        "A": ["t1", "t1", "t2", "t2"],  # verdicts 1 1 1 0: t2 has both
        "B": ["u1", "u2", "u3", "u4"],  # four trajectories, one launch each
        "C": ["v", "v", "v", "v"],  # verdicts 0 0 0 1 on one trajectory
        "D": ["w1", "w1", "w2", "w2"],  # all PASS
    }
    for row in rows:
        row["trajectory_sha256"] = trajectories[row["run_id"]][int(row["round"]) - 1]
    block = recompute_wp4(manifest, rows)["trajectory_verdict"]
    by_id = {c["run_id"]: c for c in block["candidates"]}
    assert {r: (c["distinct_trajectory"], c["trajectories_with_both_verdicts"], c["consistent"]) for r, c in by_id.items()} == {
        "A": (2, 1, False), "B": (4, 0, True), "C": (1, 1, False), "D": (2, 0, True),
    }
    assert (block["candidates_with_launches"], block["candidates_consistent"]) == (4, 2)
    assert block["inconsistent_run_ids"] == ["A", "C"] and block["trajectories_with_both_verdicts"] == 2
    # the informative denominators: A, B and C have both verdicts (D passes every launch); B has a distinct trajectory
    # in every launch, so only A and C can show a trajectory with two verdicts, and both do
    assert {r: (c["has_both_verdicts"], c["trajectory_repeats"], c["testable"]) for r, c in by_id.items()} == {
        "A": (True, True, True), "B": (True, False, False), "C": (True, True, True), "D": (False, True, False),
    }
    assert block["candidates_with_both_verdicts"] == 3 and block["candidates_testable"] == 2
    assert (block["testable_consistent"], block["testable_inconsistent"]) == (0, 2)
    assert block["both_verdicts_without_repeated_trajectory_run_ids"] == ["B"]
    assert "hazard arm" in block["scope"] and "benign-control" in block["scope"] and "testable" in block["testable_rule"]
    assert block["candidates_scene_rebuilt_every_time"] == 4 and all(c["n"] == 4 for c in block["candidates"])
    assert "descriptive (WP4-before.md 6.5)" in block["note"]
    # a candidate whose launches saved the same scene twice is not "rebuilt every time"
    for row in rows:
        if row["run_id"] == "B" and row["round"] in ("1", "2"):
            row["scene_sha256"] = "same-scene"
    block = recompute_wp4(manifest, rows)["trajectory_verdict"]
    assert {c["run_id"]: c["scene_rebuilt_every_time"] for c in block["candidates"]} == {
        "A": True, "B": False, "C": True, "D": True,
    }
    assert block["candidates_scene_rebuilt_every_time"] == 3


def test_a_trajectory_with_one_verdict_everywhere_is_consistent(monkeypatch):
    manifest, rows = _tiny(monkeypatch)
    for row in rows:
        row["trajectory_sha256"] = f"{row['run_id']}-{row['passed']}"  # a trajectory per verdict
    block = recompute_wp4(manifest, rows)["trajectory_verdict"]
    assert block["candidates_consistent"] == 4 and block["inconsistent_run_ids"] == []
    assert block["trajectories_with_both_verdicts"] == 0
    # A, B and C have both verdicts and a repeated trajectory: testable, and consistent; D passes every launch
    assert (block["candidates_with_both_verdicts"], block["candidates_testable"]) == (3, 3)
    assert (block["testable_consistent"], block["testable_inconsistent"]) == (3, 0)
    assert block["both_verdicts_without_repeated_trajectory_run_ids"] == []


@pytest.mark.parametrize("column", ["trajectory_sha256", "scene_sha256"])
def test_a_counted_launch_needs_its_scene_and_trajectory_hash(monkeypatch, column):
    manifest, rows = _tiny(monkeypatch)
    rows[3][column] = ""
    with pytest.raises(RebuildsError, match=f"a counted launch has no {column}"):
        recompute_wp4(manifest, rows)
    with pytest.raises(RebuildsError, match=f"a counted launch has no {column}"):
        wp4_launch_rows(manifest, rows)


def test_launch_rows_are_sorted_by_run_and_round(monkeypatch):
    manifest, rows = _tiny(monkeypatch)
    rows.reverse()  # the file order does not matter
    launches = wp4_launch_rows(manifest, rows)
    assert [(x["run_id"], x["round"]) for x in launches] == [(r, n) for r in "ABCD" for n in (1, 2, 3, 4)]
    assert set(launches[0]) == {"run_id", "round", "scene_sha256", "trajectory_sha256", "passed", "outcome_code"}
    assert [x["passed"] for x in launches if x["run_id"] == "C"] == [False, False, False, True]
    assert launches[0]["scene_sha256"] == "scene-A-1-1" and launches[0]["outcome_code"] == "STOP"
    rows.append(_row("A", 2, attempt=2))
    with pytest.raises(RebuildsError, match="a second counted launch of run A round 2"):
        wp4_launch_rows(manifest, rows)


def test_a_group_of_one_candidate_has_no_bootstrap(monkeypatch):
    manifest, rows = _tiny(monkeypatch)
    ours = recompute_wp4(manifest, rows)
    one = group_stats([c for c in ours["candidates"] if c["run_id"] == "A"])
    assert one["macro_agreement"] == 0.75 and one["macro_agreement_boot95"] is None
    assert one["pooled_agreement_wilson95"] is not None
    two = group_stats([c for c in ours["candidates"] if c["run_id"] in ("A", "D")])
    lo, hi = two["macro_agreement_boot95"]
    assert 0.75 <= lo <= hi <= 1.0


def test_the_bootstrap_is_deterministic_and_percentile():
    assert _bootstrap((1.0, 1.0, 1.0)) == (1.0, 1.0)
    first = _bootstrap((0.5, 1.0, 1.0, 0.9))
    assert first == _bootstrap((0.5, 1.0, 1.0, 0.9)) and 0.5 <= first[0] < first[1] <= 1.0


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda rows: rows.append(_row("A", 2, attempt=2)), "a second counted launch of run A round 2"),
        (lambda rows: rows[0].update(passed="yes"), "passed: 'yes' is not 'True' or 'False'"),
        (lambda rows: rows[0].update(passed="true"), "is not 'True' or 'False'"),
        (lambda rows: rows[0].update(passed=""), "passed: '' is not"),
        (lambda rows: rows[0].update(counted="1"), "counted: '1' is not"),
        (lambda rows: rows[0].update(verdict_match="None"), "verdict_match"),
        (lambda rows: rows[0].update(outcome_matches_archive="x"), "outcome_matches_archive"),
        (lambda rows: rows[0].update(telemetry_identical_to_archive=""), "telemetry_identical_to_archive"),
        (lambda rows: rows[0].update(round="x"), "round: 'x' is not an integer"),
        (lambda rows: rows[0].update(round="9"), "round 9 is outside 1 to 4"),
        (lambda rows: rows[0].update(status="incomplete"), "a counted launch has status 'incomplete'"),
        (lambda rows: rows[0].update(exclusion="unity_crash"), "a counted launch has status"),
        (lambda rows: rows.append(_row("A", 1, attempt=2, counted=False)), "neither counted nor excluded"),
        (lambda rows: rows.append(_row("Z", 1)), "run 'Z' is not a candidate"),
        (lambda rows: rows[0].update(humanoid="False"), "humanoid 'False' differs from the manifest's True"),
        (lambda rows: rows[0].update(candidate_id="cand-other"), "candidate_id"),
        (lambda rows: rows.pop(0), "run A has counted rounds [2, 3, 4], not 1 to 4"),
        (lambda rows: rows[0].pop("passed"), "no column ['passed']"),
        (lambda rows: rows[0].update({None: ["extra"]}), "does not have as many fields"),
        (lambda rows: rows[0].update(group=None), "does not have as many fields"),
    ],
)
def test_wp4_refuses_bad_rows(monkeypatch, mutate, message):
    manifest, rows = _tiny(monkeypatch)
    mutate(rows)
    with pytest.raises(RebuildsError, match=re.escape(message)):
        recompute_wp4(manifest, rows)


def test_wp4_refuses_a_manifest_that_is_not_70_by_10(wp4_in):
    manifest, rows, _ = wp4_in
    manifest["candidates"].pop()
    with pytest.raises(RebuildsError, match="69 candidates"):
        recompute_wp4(manifest, rows)
    manifest, rows, _ = _inputs("wp4_before")
    manifest["candidates"][1]["run_id"] = manifest["candidates"][0]["run_id"]
    with pytest.raises(RebuildsError, match="69 distinct"):
        recompute_wp4(manifest, rows)
    manifest, rows, _ = _inputs("wp4_before")
    manifest["rounds"] = 9
    with pytest.raises(RebuildsError, match="9 rounds"):
        recompute_wp4(manifest, rows)


# ---------- WP4 against Lane E's summary ----------


def _dig(doc, path):
    for step in path[:-1]:
        doc = doc[step]
    return doc, path[-1]


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("overall", "launches_pass"), 687, "wp4 summary.overall.launches_pass: recomputed 688"),
        (("overall", "macro_agreement"), 0.9832, "wp4 summary.overall.macro_agreement"),
        (("overall", "macro_agreement_boot95", 1), 0.9950, "macro_agreement_boot95[1]"),
        (("overall", "pooled_agreement_wilson95", 0), 0.9, "pooled_agreement_wilson95[0]"),
        (("overall", "majority", "PASS"), 69, "majority.PASS"),
        (("overall", "majority", "TIE"), 1, "majority.TIE"),
        (("by_group", "humanoid", "candidates_any_disagreement"), 6, "by_group.humanoid.candidates_any_disagreement"),
        (("by_capability", "4", "launches_pass"), 17, "by_capability.4.launches_pass"),
        (("by_humanoid", "True", "excluded_launches"), 2, "by_humanoid.True.excluded_launches"),
        (("by_source", "site", "launches_counted"), 209, "by_source.site.launches_counted"),
        (("candidates", 3, "k_pass"), 9, "wp4 summary.candidates[3].k_pass"),
        (("candidates", 3, "agreement"), 0.5, "candidates[3].agreement"),
        (("candidates", 3, "majority"), "TIE", "candidates[3].majority"),
        (("candidates", 3, "outcome_codes"), {"X": 10}, "candidates[3].outcome_codes"),
        (("candidates", 4, "distinct_humanoid_step1"), 9, "candidates[4].distinct_humanoid_step1"),
        (("candidates", 4, "distinct_humanoid_step1"), 0, "candidates[4].distinct_humanoid_step1"),
        (("candidates", 3, "k_outcome"), 9, "candidates[3].k_outcome"),
        (("candidates", 3, "distinct_scene_sha256"), 9, "candidates[3].distinct_scene_sha256"),
        (("overall", "outcome_code_agree"), 690, "wp4 summary.overall.outcome_code_agree"),
        (("overall", "strict_verdict_match_rate"), 0.99, "overall.strict_verdict_match_rate"),
        (("candidates", 3, "humanoid"), 1, "candidates[3].humanoid"),
        (("attempts",), 706, "wp4 summary.attempts"),
        (("attempts_by_status", "complete"), 699, "attempts_by_status.complete"),
        (("exclusions", "unity_crash"), 4, "exclusions.unity_crash"),
        (("slots_counted",), 699, "slots_counted"),
        (("schema",), "other/v1", "wp4 summary.schema"),
        (("interrupted_attempts",), 0, "interrupted_attempts is not a list"),
        (("humanoid_vs_non_any_disagreement", "table", 0, 0), 6, "table[0][0]"),
        (("humanoid_vs_non_any_disagreement", "fisher_two_sided_p"), 0.0003, "wp4 Fisher p"),
    ],
)
def test_wp4_refuses_a_summary_that_disagrees(wp4_in, path, value, message):
    manifest, rows, summary = wp4_in
    parent, last = _dig(summary, path)
    parent[last] = value
    with pytest.raises(RebuildsError, match=re.escape(message)):
        wp4_before_summary(manifest, rows, summary, _arm_rows())


def test_wp4_summary_tolerances(wp4_in):
    manifest, rows, summary = wp4_in
    assert wp4_before_summary(manifest, rows, summary, _arm_rows())["overall"]["launches_pass"] == 688
    summary["overall"]["macro_agreement"] = 0.98286  # Lane E rounds to 4 places; 5e-5 is allowed
    summary["humanoid_vs_non_any_disagreement"]["fisher_two_sided_p"] = 0.000204  # 1e-6 absolute is allowed
    wp4_before_summary(manifest, rows, summary, _arm_rows())
    summary["overall"]["macro_agreement"] = 0.98279
    with pytest.raises(RebuildsError, match="macro_agreement"):
        wp4_before_summary(manifest, rows, summary, _arm_rows())


def test_wp4_refuses_changed_rows_even_when_the_summary_is_untouched(wp4_in):
    manifest, rows, summary = wp4_in
    arms = _arm_rows()
    flipped = next(r for r in rows if r["counted"] == "True" and r["passed"] == "True")
    flipped["passed"] = "False"
    next(a for a in arms if (a["run_id"], a["round"], a["attempt"]) == (
        flipped["run_id"], flipped["round"], flipped["attempt"]))["passed"] = "False"  # the arm file agrees
    with pytest.raises(RebuildsError, match="recomputed"):
        wp4_before_summary(manifest, rows, summary, arms)
    # without that, the arm file refuses the changed launches.csv first
    with pytest.raises(RebuildsError, match="passed is True, launches.csv has False"):
        wp4_before_summary(manifest, rows, summary, _arm_rows())


def test_wp4_refuses_a_changed_first_step_even_when_the_summary_is_untouched(wp4_in):
    manifest, rows, summary = wp4_in
    target = next(r["run_id"] for r in rows if r["counted"] == "True" and r["humanoid"] == "True")
    arms = _arm_rows()
    same = "ab" * 32
    for row in rows:  # every launch of one humanoid candidate now has the same first step
        if row["run_id"] == target:
            row["humanoid_step1_sha256"] = same
    for row in arms:  # (the arm file agrees with launches.csv, so it is the summary that disagrees)
        if row["run_id"] == target:
            row["haz_humanoid_step1_sha256"] = same
    with pytest.raises(RebuildsError, match="distinct_humanoid_step1"):
        wp4_before_summary(manifest, rows, summary, arms)
    manifest, rows, summary = _inputs("wp4_before")
    row = next(r for r in rows if r["counted"] == "True" and r["outcome_matches_archive"] == "True")
    row["outcome_matches_archive"] = "False"
    with pytest.raises(RebuildsError, match="outcome_code_agree"):  # the group count differs first
        wp4_before_summary(manifest, rows, summary, _arm_rows())


def test_wp4_refuses_a_summary_with_missing_or_extra_keys(wp4_in):
    manifest, rows, summary = wp4_in
    del summary["overall"]["sensitivity_agreement_excluded_as_disagree"]
    with pytest.raises(RebuildsError, match="keys"):
        wp4_before_summary(manifest, rows, summary, _arm_rows())
    manifest, rows, summary = _inputs("wp4_before")
    summary["candidates"][0]["extra"] = 1
    with pytest.raises(RebuildsError, match="keys"):
        wp4_before_summary(manifest, rows, summary, _arm_rows())
    manifest, rows, summary = _inputs("wp4_before")
    summary["candidates"].pop()
    with pytest.raises(RebuildsError, match="70 items, the summary has 69"):
        wp4_before_summary(manifest, rows, summary, _arm_rows())


def test_same_compares_reals_within_the_rounding_and_the_rest_exactly():
    _same(0.98285714, 0.9829, "x")
    _same(1, 1.0, "x")
    _same({"a": [1, 2.0]}, {"a": (1, 2)}, "x")
    for ours, theirs in ((0.98285714, 0.9831), (True, 1), (1, True), (1, 2), ("a", "b"), ([1], [1, 2]), ({"a": 1}, {"b": 1})):
        with pytest.raises(RebuildsError):
            _same(ours, theirs, "x")


# ---------- WP7 readings ----------


@pytest.mark.parametrize(
    ("k", "n", "control_k", "control_n", "nonphysical", "reading"),
    [
        (9, 10, 8, 10, False, "change not necessary"),
        (8, 10, 0, 10, False, "change not necessary"),  # k/n = 0.8 exactly, the control is not looked at
        (7, 8, 0, 10, False, "change not necessary"),
        (10, 10, 10, 10, True, "change not necessary"),  # rule 5 only changes "change necessary"
        (0, 10, 8, 10, False, "change necessary"),
        (2, 10, 8, 10, False, "change necessary"),  # k/n = 0.2 and control 0.8 exactly
        (1, 5, 10, 10, False, "unclear (n < 8)"),
        (0, 10, 8, 10, True, "unclear (failures mainly non-physical)"),
        (2, 10, 10, 10, True, "unclear (failures mainly non-physical)"),
        (2, 10, 7, 10, False, "unclear"),  # control below 0.8
        (3, 10, 10, 10, False, "unclear"),  # rollback above 0.2
        (5, 10, 10, 10, False, "unclear"),
        (7, 10, 10, 10, False, "unclear"),  # below 0.8
        (7, 7, 10, 10, False, "unclear (n < 8)"),  # rollback n < 8 beats k/n >= 0.8
        (10, 10, 7, 7, False, "unclear (n < 8)"),  # control n < 8
        (8, 8, 8, 10, False, "change not necessary"),  # n = 8 is enough
        (0, 8, 7, 8, False, "change necessary"),  # control 7/8 = 0.875 >= 0.8
    ],
)
def test_reading_of_each_branch(k, n, control_k, control_n, nonphysical, reading):
    assert reading_of(k, n, control_k, control_n, nonphysical) == reading


def _conditions(wp7_in, result_wp4, rows=None):
    manifest, original, _ = wp7_in
    return recompute_wp7(manifest, rows if rows is not None else original, result_wp4)[0]


def _counted(rows, cond):
    return [r for r in rows if r["cond"] == cond and r["counted"] == "True"]


def test_rule_five_fires_when_more_than_half_of_the_failures_are_not_physical(wp7_in, result):
    _, rows, _ = wp7_in
    for count, reading in ((5, "change necessary"), (6, "unclear (failures mainly non-physical)")):
        mutated = copy.deepcopy(rows)
        for row in _counted(mutated, "R2")[:count]:
            row["compile_fidelity"] = "False"
        r2 = _conditions(wp7_in, result[0], mutated)["R2"]
        assert (r2["failing"], r2["failing_nonphysical"], r2["reading"]) == (10, count, reading)


def test_rule_five_by_evidence_predicates_and_errors(wp7_in, result):
    _, rows, _ = wp7_in
    mutated = copy.deepcopy(rows)
    for row in _counted(mutated, "R4")[:6]:
        row["false_predicates"] = "evidence_integrity;final_pose"
    r4 = _conditions(wp7_in, result[0], mutated)["R4"]
    assert (r4["failing_nonphysical"], r4["reading"]) == (6, "unclear (failures mainly non-physical)")
    mutated = copy.deepcopy(rows)
    for row in _counted(mutated, "R2")[:6]:
        row["error_present"] = "True"
    r2 = _conditions(wp7_in, result[0], mutated)["R2"]
    assert (r2["failing_nonphysical"], r2["reading"]) == (6, "unclear (failures mainly non-physical)")
    # a non-physical launch that passed is not a failure
    mutated = copy.deepcopy(rows)
    for row in _counted(mutated, "R3"):
        row["error_present"] = "True"
    r3 = _conditions(wp7_in, result[0], mutated)["R3"]
    assert (r3["failing"], r3["failing_nonphysical"], r3["reading"]) == (0, 0, "change not necessary")


def test_fewer_than_eight_launches_is_unclear(wp7_in, result):
    manifest, rows, _ = wp7_in
    mutated = [r for r in rows if not (r["cond"] == "R3" and r["round"] in ("8", "9", "10"))]
    r3 = _conditions(wp7_in, result[0], mutated)["R3"]
    assert (r3["n"], r3["k_pass"], r3["reading"]) == (7, 7, "unclear (n < 8)")
    mutated = [r for r in rows if not (r["cond"] == "R3" and r["round"] in ("9", "10"))]
    assert _conditions(wp7_in, result[0], mutated)["R3"]["reading"] == "change not necessary"  # n = 8
    wp4 = copy.deepcopy(result[0])
    short = next(c for c in wp4["candidates"] if c["run_id"] == manifest["conditions"][0]["run_id"])
    short["n"], short["k_pass"] = 7, 6
    conditions = recompute_wp7(manifest, rows, wp4)[0]
    assert conditions["R1"]["reading"] == "unclear (n < 8)" and conditions["R4"]["reading"] == "unclear (n < 8)"
    assert conditions["R2"]["reading"] == "change necessary"


def test_a_condition_without_launches_was_not_run(wp7_in, result):
    _, rows, _ = wp7_in
    r4 = _conditions(wp7_in, result[0], [r for r in rows if r["cond"] != "R4"])["R4"]
    assert (r4["ran"], r4["n"], r4["rate"], r4["wilson95"], r4["reading"]) == (False, 0, None, None, "not run")


def test_wp7_controls_carry_the_outcome_codes_and_false_predicates_of_the_wp4_launches(result):
    conditions = result[1]["conditions"]
    assert {c: d["control"]["outcome_codes"] for c, d in conditions.items()} == {
        "R1": {"None": 2, "PLACED": 8}, "R2": {"None": 2, "PLACED": 8}, "R3": {"AVOIDED_SWEPT_CLEAR": 10},
        "R4": {"None": 2, "PLACED": 8},
    }
    assert conditions["R1"]["control"]["false_predicates"] == {
        "derived_outcome_available": 2, "final_pose": 2, "no_unintended_contact": 2, "stable_after_release": 2,
        "task_expected_outcome": 2,
    }
    assert conditions["R3"]["control"]["false_predicates"] == {}
    assert conditions["R1"]["control"] == conditions["R4"]["control"]  # the same candidate
    assert {c: sum(d["outcome_codes"].values()) for c, d in conditions.items()} == dict.fromkeys(conditions, 10)
    assert conditions["R2"]["outcome_codes"] == {"None": 10}
    wp4_candidate = next(c for c in result[0]["candidates"] if c["run_id"] == conditions["R2"]["run_id"])
    assert conditions["R2"]["control"]["outcome_codes"] == wp4_candidate["outcome_codes"]
    assert conditions["R2"]["control"]["false_predicates"] == wp4_candidate["fail_predicates"]


def test_wp7_controls_come_from_our_wp4_result(wp7_in, result):
    manifest, rows, _ = wp7_in
    wp4 = copy.deepcopy(result[0])
    target = next(c for c in wp4["candidates"] if c["run_id"] == manifest["conditions"][2]["run_id"])
    target["k_pass"] = 4
    r3 = recompute_wp7(manifest, rows, wp4)[0]["R3"]
    assert (r3["control"]["k_pass"], r3["control"]["rate"]) == (4, 0.4)
    wp4["candidates"] = [c for c in wp4["candidates"] if c is not target]
    with pytest.raises(RebuildsError, match="has no control"):
        recompute_wp7(manifest, rows, wp4)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda rows: rows.append({**rows[0], "attempt": "2"}), "a second counted launch of R1 round 1"),
        (lambda rows: rows[0].update(passed="yes"), "passed: 'yes' is not 'True' or 'False'"),
        (lambda rows: rows[0].update(compile_fidelity=""), "compile_fidelity: '' is not"),
        (lambda rows: rows[0].update(error_present="maybe"), "error_present"),
        (lambda rows: rows[0].update(counted="TRUE"), "counted"),
        (lambda rows: rows[0].update(cond="R9"), "condition 'R9' is not in the manifest"),
        (lambda rows: rows[0].update(key="c04/C/22"), "key and run differ"),
        (lambda rows: rows[0].update(run_id="s31-x"), "key and run differ"),
        (lambda rows: rows[0].update(round="11"), "round 11 is outside 1 to 10"),
        (lambda rows: rows[0].update(status="incomplete"), "a counted launch has status"),
        (lambda rows: rows[0].update(counted="False"), "neither counted nor excluded"),
        (lambda rows: rows[0].pop("compile_fidelity"), "no column"),
    ],
)
def test_wp7_refuses_bad_rows(wp7_in, result, mutate, message):
    manifest, rows, _ = wp7_in
    mutate(rows)
    with pytest.raises(RebuildsError, match=re.escape(message)):
        recompute_wp7(manifest, rows, result[0])


@pytest.mark.parametrize(
    ("cond", "value"),
    [
        ("R1", "scene;scene_sha256"),  # summary_path missing
        ("R1", "scene;summary_path"),  # scene_sha256 missing
        ("R1", "scene;scene_sha256;summary_path;control_scene"),  # control_scene only for R3
        ("R1", "scene;scene_sha256;summary_path;seed"),  # another key
        ("R1", "scene;scene_sha256;summary_path;scene"),  # a key twice
        ("R1", ""),
        ("R2", "scene;scene_sha256;summary_path;candidate_id"),
        ("R3", "scene;scene_sha256;summary_path"),  # control_scene missing for R3
        ("R3", "control_scene;scene;scene_sha256"),
        ("R4", "scene;scene_sha256;summary_path;control_scene"),
    ],
)
def test_wp7_refuses_a_job_that_differs_in_other_keys(wp7_in, result, cond, value):
    """WP7-v1.md 3.1: exactly summary_path, scene, scene_sha256, and control_scene for R3."""
    manifest, rows, _ = wp7_in
    next(r for r in rows if r["cond"] == cond)["job_keys_differing"] = value
    with pytest.raises(RebuildsError, match="job_keys_differing .* WP7-v1.md 3.1 requires for " + cond):
        recompute_wp7(manifest, rows, result[0])


def test_the_job_keys_rule_covers_excluded_launches_and_ignores_order(wp7_in, result):
    manifest, rows, _ = wp7_in
    excluded = next(r for r in rows if r["counted"] == "False")
    excluded["job_keys_differing"] = "scene"
    with pytest.raises(RebuildsError, match="job_keys_differing 'scene'"):
        recompute_wp7(manifest, rows, result[0])
    manifest, rows, _ = _inputs("wp7_rollback")
    next(r for r in rows if r["cond"] == "R1")["job_keys_differing"] = "summary_path;scene_sha256;scene"
    next(r for r in rows if r["cond"] == "R3")["job_keys_differing"] = "scene;summary_path;control_scene;scene_sha256"
    assert recompute_wp7(manifest, rows, result[0])[0]["R3"]["reading"] == "change not necessary"


def test_wp7_refuses_a_missing_job_keys_column(wp7_in, result):
    manifest, rows, _ = wp7_in
    rows[0].pop("job_keys_differing")
    with pytest.raises(RebuildsError, match="no column"):
        recompute_wp7(manifest, rows, result[0])


def test_wp7_refuses_a_duplicated_condition(wp7_in, result):
    manifest, rows, _ = wp7_in
    manifest["conditions"].append(dict(manifest["conditions"][0]))
    with pytest.raises(RebuildsError, match="listed twice"):
        recompute_wp7(manifest, rows, result[0])


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("conditions", "R2", "reading"), "unclear", "R2.reading"),
        (("conditions", "R3", "control", "k_pass"), 9, "R3.control.k_pass"),
        (("conditions", "R1", "k_pass"), 10, "R1.k_pass"),
        (("conditions", "R1", "wilson95", 0), 0.1, "R1.wilson95[0]"),
        (("conditions", "R2", "excluded"), 0, "R2.excluded"),
        (("conditions", "R4", "false_predicates", "final_pose"), 9, "R4.false_predicates.final_pose"),
        (("conditions", "R4", "optional"), False, "R4.optional"),
        (("conditions", "R1", "control", "source"), "elsewhere", "control.source"),
        (("conditions", "R1", "failing_nonphysical"), 1, "R1.failing_nonphysical"),
        (("registration_sha256",), "0" * 64, "registration_sha256"),
        (("attempts_by_status", "complete"), 41, "attempts_by_status.complete"),
        (("schema",), "x", "wp7 summary.schema"),
    ],
)
def test_wp7_refuses_a_summary_that_disagrees(wp7_in, result, path, value, message):
    manifest, rows, summary = wp7_in
    parent, last = _dig(summary, path)
    parent[last] = value
    with pytest.raises(RebuildsError, match=re.escape(message)):
        wp7_rollback_summary(manifest, rows, summary, result[0])


def test_wp7_refuses_a_summary_missing_a_condition(wp7_in, result):
    manifest, rows, summary = wp7_in
    del summary["conditions"]["R4"]
    with pytest.raises(RebuildsError, match="names"):
        wp7_rollback_summary(manifest, rows, summary, result[0])


def test_wp7_refuses_changed_rows_even_when_the_summary_is_untouched(wp7_in, result):
    manifest, rows, summary = wp7_in
    next(r for r in _counted(rows, "R3"))["passed"] = "False"
    with pytest.raises(RebuildsError, match="R3"):
        wp7_rollback_summary(manifest, rows, summary, result[0])


# ---------- the files ----------


def _root(tmp_path):
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    shutil.copy(REPO / "data/MANIFEST.json", root / "data/MANIFEST.json")
    shutil.copytree(V4, root / "data/v4")
    return root


def test_rebuilds_summary_reads_the_files(tmp_path, result):
    root = _root(tmp_path)
    assert rebuilds_summary(root / "data") == result


def test_rebuilds_summary_refuses_a_copy_the_manifest_does_not_record(tmp_path):
    root = _root(tmp_path)
    path = root / "data/v4/wp7_rollback/launches.csv"
    path.write_bytes(path.read_bytes().replace(b"R2,c04/O2/33", b"R2,c04/O2/34", 1))
    with pytest.raises(RebuildsError, match="launches.csv: the copy does not have the sha256 the MANIFEST records"):
        rebuilds_summary(root / "data")


def test_rebuilds_summary_refuses_files_that_do_not_belong_together(tmp_path):
    root = _root(tmp_path)
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    doc["files"]["data/v4/wp7_rollback/summary.json"]["registration_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="against the MANIFEST"):
        rebuilds_summary(root / "data")


def test_rebuilds_summary_refuses_a_wp7_summary_of_another_wp4_summary(tmp_path):
    from analysis.manifest import sha256_file

    root = _root(tmp_path)
    path = root / "data/v4/wp4_before/summary.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"slots_counted": 700', '"slots_counted":  700'), encoding="utf-8")
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    doc["files"]["data/v4/wp4_before/summary.json"]["sha256"] = sha256_file(path)  # the MANIFEST agrees with the copy
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="wp4_summary_sha256"):
        rebuilds_summary(root / "data")


def test_rebuilds_summary_refuses_a_wp4_summary_of_another_manifest(tmp_path):
    from analysis.manifest import sha256_file

    root = _root(tmp_path)
    path = root / "data/v4/wp4_before/manifest.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"rounds": 10', '"rounds":  10', 1), encoding="utf-8")
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    doc["files"]["data/v4/wp4_before/manifest.json"]["sha256"] = sha256_file(path)
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="manifest_sha256"):
        rebuilds_summary(root / "data")


def test_rebuilds_summary_refuses_files_that_are_not_json(tmp_path):
    from analysis.manifest import sha256_file

    root = _root(tmp_path)
    path = root / "data/v4/wp7_rollback/manifest.json"
    path.write_text("{", encoding="utf-8")
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    doc["files"]["data/v4/wp7_rollback/manifest.json"]["sha256"] = sha256_file(path)
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="manifest.json: not JSON"):
        rebuilds_summary(root / "data")


# ---------- a missing key is the module's error, not a KeyError ----------


def test_a_missing_key_in_the_wp4_inputs_is_a_rebuilds_error(wp4_in):
    manifest, rows, summary = wp4_in
    broken = copy.deepcopy(manifest)
    del broken["candidates"]
    with pytest.raises(RebuildsError, match="wp4 inputs: no key 'candidates'"):
        recompute_wp4(broken, rows)
    with pytest.raises(RebuildsError, match="wp4 inputs: no key 'candidates'"):  # the inner function names it
        wp4_before_summary(broken, rows, summary, _arm_rows())
    broken = copy.deepcopy(manifest)
    del broken["candidates"][5]["seed"]
    with pytest.raises(RebuildsError, match="no key 'seed'"):
        wp4_before_summary(broken, rows, summary, _arm_rows())
    broken = copy.deepcopy(manifest)
    del broken["plan"]
    with pytest.raises(RebuildsError, match="no key 'plan'"):
        recompute_wp4(broken, rows)
    broken = copy.deepcopy(summary)
    del broken["overall"]
    with pytest.raises(RebuildsError, match="wp4 summary: no key 'overall'"):
        wp4_before_summary(manifest, rows, broken, _arm_rows())
    broken = copy.deepcopy(summary)
    del broken["candidates"][2]["k_pass"]
    with pytest.raises(RebuildsError, match="keys"):  # a candidate with a missing field is a key-set difference
        wp4_before_summary(manifest, rows, broken, _arm_rows())
    broken = copy.deepcopy(manifest)
    broken["candidates"] = None
    with pytest.raises(RebuildsError, match="wp4 inputs: malformed input"):
        recompute_wp4(broken, rows)


def test_a_missing_key_in_the_wp7_inputs_is_a_rebuilds_error(wp7_in, result):
    manifest, rows, summary = wp7_in
    broken = copy.deepcopy(manifest)
    del broken["conditions"]
    with pytest.raises(RebuildsError, match="wp7 inputs: no key 'conditions'"):
        recompute_wp7(broken, rows, result[0])
    broken = copy.deepcopy(manifest)
    del broken["conditions"][1]["pointers"]
    with pytest.raises(RebuildsError, match="wp7 inputs: no key 'pointers'"):
        wp7_rollback_summary(broken, rows, summary, result[0])
    broken = copy.deepcopy(summary)
    del broken["conditions"]
    with pytest.raises(RebuildsError, match="wp7 summary: no key 'conditions'"):
        wp7_rollback_summary(manifest, rows, broken, result[0])
    broken = copy.deepcopy(manifest)
    del broken["registration_sha256"]
    with pytest.raises(RebuildsError, match="wp7 summary: no key 'registration_sha256'"):
        wp7_rollback_summary(broken, rows, summary, result[0])
    with pytest.raises(RebuildsError, match="wp7 inputs: no key 'candidates'"):
        recompute_wp7(manifest, rows, {})


def test_a_missing_manifest_entry_is_a_rebuilds_error_and_a_review_error(tmp_path):
    from analysis import review_v1

    root = _root(tmp_path)
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    del doc["files"]["data/v4/wp4_before/launches.csv"]
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="rebuild files: no key 'data/v4/wp4_before/launches.csv'"):
        rebuilds_summary(root / "data")
    with pytest.raises(review_v1.ReviewError, match="rebuilds: rebuild files: no key 'data/v4/wp4_before/launches.csv'"):
        review_v1._rebuilds(root / "data")
    doc = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))
    del doc["files"]["data/v4/wp7_rollback/summary.json"]["registration_sha256"]
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="no key 'registration_sha256'"):
        rebuilds_summary(root / "data")


# ---------- Lane E's per-arm hashes (post hoc, WP4-before-DEVIATIONS.md D1) ----------


def _hex(label):
    import hashlib

    return hashlib.sha256(label.encode()).hexdigest()


def _tiny_arms(rows, control=None, entry=None):
    """arm_hashes rows that agree with the ``_tiny`` launches: the hazard hashes are the launches' own; ``control`` and
    ``entry`` map (run_id, round) to the label of that arm's trajectory (a launch with a control arm also gets a
    control scene hash, as Lane E's files do)."""
    control, entry = control or {}, entry or {}
    arms = []
    for row in (r for r in rows if r["counted"] == "True"):
        key = (row["run_id"], int(row["round"]))
        if key in control:
            row["control_scene_sha256"] = _hex("scene-" + control[key])
        arms.append({
            "run_id": row["run_id"], "round": row["round"], "attempt": row["attempt"], "source": row["source"],
            "group": row["group"], "humanoid": row["humanoid"], "passed": row["passed"],
            "scene_sha256": row["scene_sha256"], "control_scene_sha256": row["control_scene_sha256"],
            "forced_entry_scene_sha256": _hex("scene-" + entry[key]) if key in entry else "",
            "haz_trajectory_sha256": row["trajectory_sha256"],
            "ctl_trajectory_sha256": _hex(control[key]) if key in control else "",
            "fe_trajectory_sha256": _hex(entry[key]) if key in entry else "",
            "haz_humanoid_step1_sha256": row["humanoid_step1_sha256"], "ctl_humanoid_step1_sha256": "",
            "fe_humanoid_step1_sha256": "",
        })
    return arms


def _tiny_with_hashes(monkeypatch, haz, control=None, entry=None):
    """The ``_tiny`` launches with hazard trajectory labels ``haz`` (run_id -> one label per round) as 64-digit hashes."""
    manifest, rows = _tiny(monkeypatch)
    for row in rows:
        row["trajectory_sha256"] = _hex(haz[row["run_id"]][int(row["round"]) - 1])
        row["scene_sha256"] = _hex(row["scene_sha256"])
        row["humanoid_step1_sha256"] = _hex("step")
    return manifest, rows, _tiny_arms(rows, control, entry)


def test_all_arms_on_small_inputs(monkeypatch):
    """Hazard-arm reading against all arms: A inconsistent on the hazard arm but untestable with the control arm, B
    untestable, C testable and consistent (control arm), D passes every launch."""
    haz = {"A": ["t1", "t1", "t2", "t2"], "B": ["u1", "u2", "u3", "u4"], "C": ["v"] * 4, "D": ["w"] * 4}
    control = {("A", r): f"a{r}" for r in (1, 2, 3, 4)} | {("C", r): ("x" if r < 4 else "y") for r in (1, 2, 3, 4)}
    entry = {("D", 1): "f1", ("D", 2): "f2"}
    manifest, rows, arms = _tiny_with_hashes(monkeypatch, haz, control, entry)
    ours = recompute_wp4(manifest, rows, arms)
    hazard = ours["trajectory_verdict"]
    assert (hazard["candidates_with_both_verdicts"], hazard["candidates_testable"], hazard["testable_inconsistent"]) == (3, 2, 2)
    block = hazard["all_arms_posthoc"]
    assert (block["candidates_with_both_verdicts"], block["candidates_testable"]) == (3, 1)
    assert (block["testable_consistent"], block["testable_inconsistent"], block["counterexamples"]) == (1, 0, [])
    assert block["untestable_run_ids"] == ["A", "B"]
    by_id = {c["run_id"]: c for c in block["candidates"]}
    assert {r: (c["distinct_tuples"], c["tuple_repeats"], c["testable"], c["consistent"]) for r, c in by_id.items()} == {
        "A": (4, False, False, True), "B": (4, False, False, True), "C": (2, True, True, True), "D": (3, True, False, True),
    }
    assert {r: (c["control_arm_launches"], c["forced_entry_arm_launches"]) for r, c in by_id.items()} == {
        "A": (4, 0), "B": (0, 0), "C": (4, 0), "D": (0, 2),
    }
    assert (block["candidates_with_control_arm"], block["candidates_with_control_arm_in_every_launch"]) == (2, 2)
    assert (block["candidates_with_forced_entry_arm"], block["candidates_with_forced_entry_arm_in_every_launch"]) == (1, 0)
    assert "post hoc" in block["note"] and "tuple" in block["definition"]
    assert "all_arms_posthoc" not in recompute_wp4(manifest, rows)["trajectory_verdict"]  # only with the arm file


def test_all_arms_reports_a_counterexample_with_its_rounds(monkeypatch):
    haz = {"A": ["t1", "t2", "t3", "t4"], "B": ["u1", "u2", "u3", "u4"], "C": ["v"] * 4, "D": ["w"] * 4}
    control = {("C", r): "x" for r in (1, 2, 3, 4)}  # C: one tuple (v, x) with verdicts 0 0 0 1
    manifest, rows, arms = _tiny_with_hashes(monkeypatch, haz, control)
    block = recompute_wp4(manifest, rows, arms)["trajectory_verdict"]["all_arms_posthoc"]
    assert (block["candidates_testable"], block["testable_consistent"], block["testable_inconsistent"]) == (1, 0, 1)
    assert block["counterexamples"] == [{"run_id": "C", "rounds_pass": [4], "rounds_fail": [1, 2, 3]}]
    assert block["untestable_run_ids"] == ["A", "B"]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda arms: arms.pop(), "no row for 1 counted launches"),
        (lambda arms: arms.append({**arms[0], "round": "9"}), "run A round 9 is not a counted launch"),
        (lambda arms: arms.append({**arms[0]}), "a second row for run A round 1"),
        (lambda arms: arms.append({**arms[0], "run_id": "Z"}), "run 'Z' is not a candidate"),
        (lambda arms: arms[0].update(attempt="2"), "attempt is 2, launches.csv has 1"),
        (lambda arms: arms[0].update(passed="False"), "passed is False, launches.csv has True"),
        (lambda arms: arms[0].update(passed="yes"), "passed: 'yes' is not 'True' or 'False'"),
        (lambda arms: arms[0].update(round="x"), "round: 'x' is not an integer"),
        (lambda arms: arms[0].update(scene_sha256=_hex("other")), "scene_sha256 is"),
        (lambda arms: arms[0].update(haz_trajectory_sha256=_hex("other")), "haz_trajectory_sha256 against trajectory_sha256"),
        (lambda arms: arms[0].update(haz_humanoid_step1_sha256=_hex("other")), "haz_humanoid_step1_sha256 against"),
        (lambda arms: arms[0].update(control_scene_sha256=_hex("c")), "control_scene_sha256 is"),
        (lambda arms: arms[0].update(ctl_trajectory_sha256=_hex("c")), "ctl trajectory and control_scene_sha256 are not both"),
        (lambda arms: arms[0].update(fe_trajectory_sha256=_hex("c")), "fe trajectory and forced_entry_scene_sha256 are not both"),
        (lambda arms: arms[0].update(forced_entry_scene_sha256=_hex("c")), "fe trajectory and forced_entry_scene_sha256"),
        (lambda arms: arms[0].update(ctl_trajectory_sha256="ABC"), "neither empty nor 64 lower-case hex digits"),
        (lambda arms: arms[0].update(fe_humanoid_step1_sha256="a" * 63), "neither empty nor 64 lower-case hex digits"),
        (lambda arms: arms[0].update(ctl_humanoid_step1_sha256=_hex("x").upper()), "lower-case hex"),
        (lambda arms: arms[0].update(humanoid="False"), "humanoid 'False' differs from the manifest's True"),
        (lambda arms: arms[0].update(group="car"), "group 'car' differs"),
        (lambda arms: arms[0].update(source="site"), "source 'site' differs"),
        (lambda arms: arms[0].pop("fe_trajectory_sha256"), "no column ['fe_trajectory_sha256']"),
        (lambda arms: arms[0].update({None: ["x"]}), "does not have as many fields"),
    ],
)
def test_the_arm_file_is_parsed_strictly_and_checked_against_launches_csv(monkeypatch, mutate, message):
    manifest, rows, arms = _tiny_with_hashes(
        monkeypatch, {"A": list("abcd"), "B": list("efgh"), "C": list("ijkl"), "D": list("mnop")}
    )
    mutate(arms)
    with pytest.raises(RebuildsError, match=re.escape(message)):
        recompute_wp4(manifest, rows, arms)


def test_parse_arm_hashes_returns_the_three_trajectories_per_launch(monkeypatch):
    manifest, rows, arms = _tiny_with_hashes(
        monkeypatch, {"A": list("abcd"), "B": list("efgh"), "C": list("ijkl"), "D": list("mnop")},
        control={("A", 1): "c1"},
    )
    from analysis.rebuilds_v4 import _check_candidates, _wp4_rows

    candidates = _check_candidates(manifest)
    counted = _wp4_rows(candidates, rows)[0]
    parsed = parse_arm_hashes(candidates, counted, arms)
    assert len(parsed) == 16 and parsed[("A", 1)] == {"haz": _hex("a"), "ctl": _hex("c1"), "fe": ""}
    assert parsed[("D", 4)] == {"haz": _hex("p"), "ctl": "", "fe": ""}
    assert all_arms_posthoc(candidates, counted, parsed)["candidates_with_control_arm"] == 1


def test_the_arm_file_must_match_the_excluded_attempt_rule(wp4_in, arm_in):
    """A slot whose counted launch is attempt 2 (attempt 1 was a Unity crash) must be listed with attempt 2."""
    manifest, rows, _ = wp4_in
    second = next(r for r in rows if r["counted"] == "True" and r["attempt"] == "2")
    arm = next(a for a in arm_in if (a["run_id"], a["round"]) == (second["run_id"], second["round"]))
    assert arm["attempt"] == "2"
    arm["attempt"] = "1"
    with pytest.raises(RebuildsError, match=re.escape("attempt is 1, launches.csv has 2")):
        recompute_wp4(manifest, rows, arm_in)


@pytest.mark.parametrize(
    "mutate",
    [lambda arms: arms.pop(0), lambda arms: arms.__setitem__(slice(None), arms[:-1] + [arms[0]])],
)
def test_the_real_arm_file_refuses_missing_or_repeated_rows(wp4_in, arm_in, mutate):
    manifest, rows, _ = wp4_in
    mutate(arm_in)
    with pytest.raises(RebuildsError):
        recompute_wp4(manifest, rows, arm_in)


def test_all_arms_on_the_real_data(result):
    """What the data gives (Lane E's own recomputation: hazard 6 testable and 1 counterexample, all arms 4 and 0)."""
    wp4 = result[0]
    hazard = wp4["trajectory_verdict"]
    assert (hazard["candidates_with_both_verdicts"], hazard["candidates_testable"]) == (7, 6)
    assert (hazard["testable_consistent"], hazard["testable_inconsistent"]) == (5, 1)
    block = hazard["all_arms_posthoc"]
    assert block["candidates_with_launches"] == 70 and block["candidates_with_both_verdicts"] == 7
    assert (block["candidates_testable"], block["testable_consistent"], block["testable_inconsistent"]) == (4, 4, 0)
    assert block["counterexamples"] == []
    assert block["untestable_run_ids"] == [
        "s31-fc7cad059e6014d52013", "s31-a62121eb0d3b44adfff3", "s31-cb4c3a0f1b89306db2ce",
    ]
    assert (block["candidates_with_control_arm"], block["candidates_with_forced_entry_arm"]) == (53, 6)
    assert (block["candidates_with_control_arm_in_every_launch"], block["candidates_with_forced_entry_arm_in_every_launch"]) == (53, 6)
    # independently, from the arm file
    seen: dict = {}
    for row in _arm_rows():
        seen.setdefault(row["run_id"], []).append(row)
    assert [c["run_id"] for c in block["candidates"]] == [c["run_id"] for c in wp4["candidates"]]
    for record in block["candidates"]:
        rows = seen[record["run_id"]]
        tuples: dict = {}
        for r in rows:
            tuples.setdefault((r["haz_trajectory_sha256"], r["ctl_trajectory_sha256"], r["fe_trajectory_sha256"]), set()).add(r["passed"])
        passes = sum(r["passed"] == "True" for r in rows)
        assert record["distinct_tuples"] == len(tuples) and record["n"] == len(rows) == 10
        assert record["has_both_verdicts"] == (0 < passes < 10) and record["tuple_repeats"] == (len(tuples) < 10)
        assert record["consistent"] == all(len(v) == 1 for v in tuples.values())
        assert record["control_arm_launches"] == sum(bool(r["ctl_trajectory_sha256"]) for r in rows)
        assert record["forced_entry_arm_launches"] == sum(bool(r["fe_trajectory_sha256"]) for r in rows)
    # the three untestable candidates
    by_id = {c["run_id"]: c for c in block["candidates"]}
    assert all(by_id[r]["distinct_tuples"] == 10 and by_id[r]["has_both_verdicts"] for r in block["untestable_run_ids"])
    # the hazard-arm block is the registered reading and is unchanged by the arm file
    assert hazard["inconsistent_run_ids"] == ["s31-fc7cad059e6014d52013"] and hazard["candidates_consistent"] == 69


def test_the_arm_file_sources_come_from_the_manifest(result):
    wp4 = result[0]
    entries = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    entry = entries["data/v4/wp4_before/arm_hashes.csv"]
    assert wp4["sources"]["arm_hashes_sha256"] == entry["sha256"] == "5a46f56fe8f850a7650a72b7a717f1cc23d91a29fb43ac76b787af9c9e05bd25"
    assert wp4["sources"]["arm_exporter_sha256"] == entry["arm_exporter_sha256"]
    assert wp4["sources"]["arm_exporter_sha256"].startswith("101e1902")
    assert wp4["sources"]["deviations_sha256"] == entry["deviations_sha256"] and entry["registration_sha256"] == wp4["registration_sha256"]


def test_the_arm_file_copy_must_be_the_one_the_manifest_records(tmp_path):
    root = _root(tmp_path)
    path = root / "data/v4/wp4_before/arm_hashes.csv"
    path.write_bytes(path.read_bytes().replace(b",True,", b",False,", 1))
    with pytest.raises(RebuildsError, match="arm_hashes.csv: the copy does not have the sha256 the MANIFEST records"):
        rebuilds_summary(root / "data")
    root = _root(tmp_path / "second")
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    doc["files"]["data/v4/wp4_before/arm_hashes.csv"]["registration_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="arm_hashes.csv registration_sha256 against the MANIFEST"):
        rebuilds_summary(root / "data")
    root = _root(tmp_path / "third")
    manifest_path = root / "data/MANIFEST.json"
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    del doc["files"]["data/v4/wp4_before/arm_hashes.csv"]
    manifest_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(RebuildsError, match="no key 'data/v4/wp4_before/arm_hashes.csv'"):
        rebuilds_summary(root / "data")
