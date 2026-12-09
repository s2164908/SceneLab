import copy
import csv
import json
import shutil
from pathlib import Path

import pytest

from analysis.manifest import add_entry
from analysis.review_v1 import ReviewError, review_tables_md
from analysis.review_v1 import _wp4_after as review_wp4_after
from analysis.stats import exact_mcnemar
from analysis.wp4_after import (
    READINGS,
    SWITCH,
    Wp4AfterError,
    candidate_record,
    decides,
    group_stats,
    paired,
    reading_of,
    readings_that_apply,
    wp4_after_launch_rows,
    wp4_after_launches_md,
    wp4_after_section,
    wp4_after_summary,
    wp4_after_tables_md,
)

REPO = Path(__file__).resolve().parent.parent
AFTER = REPO / "data/v4/wp4_after"
BEFORE = REPO / "data/v4/wp4_before"
NOT_DETERMINISTIC = {  # R184: run id -> (S, T, T_haz, T_ctl, T_fe), from Lane E's DONE-REPORT
    "s31-8d523aa7eee1c7374de6": (1, 10, 10, 1, 0),
    "s31-a674f76bcd659b8afde1": (1, 10, 10, 1, 0),
    "s31-b22676b34701649ad6b0": (1, 10, 10, 1, 0),
    "s31-98b15a9132cd12431c0b": (1, 2, 1, 2, 0),
    "s31-ee096e4a15a1b0b87c64": (1, 2, 2, 1, 0),
}
BEFORE_FLIPS = {  # 6.5: run id -> before k (n = 10)
    "s31-3ba031d84d3ffd909acf": 8, "s31-4daea7a580b2b69bb719": 8, "s31-9a62e904de3c76c86211": 9,
    "s31-a62121eb0d3b44adfff3": 9, "s31-cb4c3a0f1b89306db2ce": 9, "s31-ed187ed7d8937960e5ae": 8,
    "s31-fc7cad059e6014d52013": 7,
}


def _rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path):
    from analysis.manifest import sha256_file

    return sha256_file(path)


@pytest.fixture(scope="module")
def result():
    return wp4_after_summary(REPO / "data")


@pytest.fixture(scope="module")
def _inputs():
    return {
        "before_manifest": _json(BEFORE / "manifest.json"), "before_rows": _rows(BEFORE / "launches.csv"),
        "arm_rows": _rows(BEFORE / "arm_hashes.csv"), "after_manifest": _json(AFTER / "manifest-after.json"),
        "after_rows": _rows(AFTER / "launches.csv"), "summary": _json(AFTER / "summary.json"),
        "compare": _json(AFTER / "compare.json"),
        "inputs": {
            "after_launches_csv": _sha(AFTER / "launches.csv"), "after_manifest": _sha(AFTER / "manifest-after.json"),
            "before_launches_csv": _sha(BEFORE / "launches.csv"), "before_manifest": _sha(BEFORE / "manifest.json"),
        },
    }


@pytest.fixture()
def inputs(_inputs):
    return copy.deepcopy(_inputs)


def _section(i):
    return wp4_after_section(
        i["before_manifest"], i["before_rows"], i["arm_rows"], i["after_manifest"], i["after_rows"], i["summary"],
        i["compare"], i["inputs"],
    )


# ---------- the reported numbers (real import) ----------


def test_mechanism_rebuild_deterministic_over_all_arms(result):
    det = result["deterministic"]
    assert (det["after"], det["candidates"], det["before"], det["not_deterministic"]) == (65, 70, 0, 5)
    assert result["after"]["overall"]["rebuild_deterministic_wilson95"] == pytest.approx([0.8434, 0.9691], abs=5e-5)
    rows = {c["run_id"]: c for c in result["candidates"]}
    assert sorted(det["not_deterministic_run_ids"]) == sorted(NOT_DETERMINISTIC)
    for run_id, expect in NOT_DETERMINISTIC.items():
        c = rows[run_id]
        assert (c["S"], c["T"], c["T_haz"], c["T_ctl"], c["T_fe"]) == expect
        assert c["group"] == "car" and (c["k_pass"], c["n"]) == (10, 10) and not c["rebuild_deterministic"]
    assert det["not_deterministic_all_scene_identical"] is True
    # the hazard arm alone would call 98b15a91 deterministic: it is not (its control arm has 2 trajectories)
    assert rows["s31-98b15a9132cd12431c0b"]["T_haz"] == 1 and not rows["s31-98b15a9132cd12431c0b"]["rebuild_deterministic"]
    # before the fix every launch saved a different scene; 6 candidates had one trajectory tuple (WP4-after.md 6.1)
    assert all(c["before"]["S"] == 10 for c in result["candidates"])
    assert sum(c["before"]["T"] == 1 for c in result["candidates"]) == 6
    assert "this machine and this runtime only" in det["scope"]
    assert "原因没查" in det["cause"] and "byte-identical" in det["cause"] and "loading" in det["cause"]


def test_stability_and_archive_are_reported_apart(result):
    after, before = result["after"]["overall"], result["before"]["overall"]
    assert (after["launches_pass"], after["launches_counted"]) == (700, 700)
    assert after["majority"] == {"PASS": 70, "FAIL": 0, "TIE": 0} and result["majority_fail_after"] == []
    assert (after["candidates_with_flip"], after["candidates_all_agree"]) == (0, 70)
    assert (before["candidates_with_flip"], before["launches_pass"], before["strict_verdict_match"]) == (7, 688, 688)
    assert before["outcome_code_agree"] == 691 and before["excluded_launches"] == 5 and after["excluded_launches"] == 8
    assert result["exclusions"] == {"suite_failure": 1, "unity_crash": 7} and result["attempts"] == 708
    assert result["before_exclusions"] == {"unity_crash": 5} and result["before_attempts"] == 705
    assert "reported apart" in result["separate_note"]
    assert result["flips_by_group"] == {
        "car": {"before": 0, "after": 0}, "humanoid": {"before": 7, "after": 0}, "other": {"before": 0, "after": 0},
    }
    assert result["non_humanoid_after_any_fail"] == []


def test_the_reading_is_partly_effective_in_the_registrations_words(result):
    reading = result["reading"]
    assert reading["reading"] == "partly effective" and reading["label"] == "修复部分有效"
    assert (reading["flips_before"], reading["flips_after"], reading["deterministic"]) == (7, 0, 65)
    assert reading["rule"] == READINGS["partly effective"][1]
    assert reading["check"].startswith("Lane A's check, not registration text") and "for the PM" in reading["check"]


def test_the_seven_before_flips(result):
    rows = {c["run_id"]: c for c in result["candidates"]}
    assert sorted(result["before_flip_run_ids"]) == sorted(BEFORE_FLIPS)
    for run_id, k in BEFORE_FLIPS.items():
        c = rows[run_id]
        assert (c["before"]["k_pass"], c["before"]["n"], c["k_pass"], c["n"], c["T"], c["S"]) == (k, 10, 10, 10, 1, 1)
    assert rows["s31-fc7cad059e6014d52013"]["before"]["T_ctl"] == 7  # WP4-after.md 6.1: 7 control trajectories


def test_trajectory_decides_the_verdict_both_batches(result):
    before, after = result["before"], result["after"]
    assert (before["decides_all_arms"]["testable"], before["decides_all_arms"]["counterexamples"]) == (4, 0)
    assert (before["decides_hazard_only"]["testable"], before["decides_hazard_only"]["counterexamples"]) == (6, 1)
    assert before["decides_hazard_only"]["counterexample_ids"] == ["s31-fc7cad059e6014d52013"]
    assert (after["decides_all_arms"]["testable"], after["decides_all_arms"]["counterexamples"]) == (0, 0)
    assert "never written as \"holds\"" in result["decides_note"]


def test_the_paired_comparison(result):
    p = result["paired"]
    assert p["flip_table"] == {"before_flip_after_flip": 0, "before_flip_after_none": 7, "before_none_after_flip": 0,
                               "before_none_after_none": 63}
    assert p["mcnemar_exact_p"] == 0.015625 == exact_mcnemar(7, 0)
    assert round(p["delta_a"], 4) == round(p["delta_c"], 4) == 0.0171
    assert [round(x, 4) for x in p["delta_a_boot95"]] == [round(x, 4) for x in p["delta_c_boot95"]] == [0.0057, 0.0314]
    assert "descriptive only" in p["note"] and "significant" not in json.dumps(result)


def test_trajectory_among_before_and_provenance(result):
    assert result["after_trajectory_among_before"] == {"same": 7, "different": 58, "not_applicable_T_above_1": 5}
    src = result["sources"]
    assert src["registration_sha256"] == result["registration_sha256"]
    assert result["registration_sha256"].startswith("bf8bffde901874d1")
    assert src["deviations_sha256"].startswith("a697848e5be9c9b1") and src["deviations_through"] == "C3"
    assert src["checkouts"] == {"rc3": "dcd578c58c2f6d096842464d6bca1f01c99eee96",
                                "site": "efe7c1afa85bbf5f4a218fa9e6a1887cd703bec8"}
    assert src["c0_report_sha256"].startswith("2ee62330")
    assert result["fix"]["switch"] == SWITCH


def test_the_wp4_before_section_is_not_touched(result):
    committed = _json(REPO / "data/derived/review_v1.json")
    from analysis.rebuilds_v4 import rebuilds_summary

    wp4_before, _ = rebuilds_summary(REPO / "data")
    assert committed["wp4_before"] == json.loads(json.dumps(wp4_before))
    assert committed["wp4_after"] == json.loads(json.dumps(result))


def test_tables_p(result):
    from analysis.review_v1 import review_summary

    review = review_summary(REPO)
    assert review["wp4_after"] == result
    text = "\n".join(wp4_after_tables_md(result))
    assert (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8") == review_tables_md(review)
    for needle in ("## P. WP4", "## P′.", "## P″.", "## P‴.", "## P⁗.", "**修复部分有效**",
                   "| 6.1 Rebuild-deterministic candidates (all arms: T = 1 and S = 1) [Wilson 95] | 0/70",
                   "65/70 [0.843, 0.969]", "0 / 0 (not testable)", "exact McNemar p = 0.015625",
                   "Delta a = +0.0171 [0.0057, 0.0314]", "this machine and this runtime only",
                   "原因没查", "EXECUTION-NOTE-E-C0.md", "before 6 / 1 (s31-fc7cad059e6014d52013)",
                   "Excluded launches by kind (not counted; WP4-after.md section 5): before unity_crash 5 (705 "
                   "attempts); after suite_failure 1, unity_crash 7 (708 attempts)",
                   "(k/n only): every candidate of the group has the same rate", "Lane A's check, not registration text"):
        assert needle in text, needle
    assert text.count("| not investigated |") == 5
    assert "significant" not in text and "Order of the rules" not in text
    # A2's section H is still there, before P
    tables = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert tables.index('## H. WP4 "before the fix"') < tables.index("## O. WP7") < tables.index("## P. WP4")


def test_the_launch_list():
    rows = wp4_after_launch_rows(REPO / "data")
    assert len(rows) == 700 and [(r["run_id"], r["round"]) for r in rows] == sorted((r["run_id"], r["round"]) for r in rows)
    text = wp4_after_launches_md(REPO / "data")
    assert text == (REPO / "data/derived/wp4_after_launches.md").read_text(encoding="utf-8")
    assert sum(line.startswith("| s31-") for line in text.splitlines()) == 700


# ---------- the rules on small inputs ----------


def _launch(passed=True, haz="h", ctl="", fe="", scene=("s", "", "")):
    return {"passed": passed, "strict": passed, "outcome_match": passed, "scene": scene, "haz": haz, "ctl": ctl,
            "fe": fe, "haz_step1": "", "ctl_step1": "", "outcome_code": "X", "false_predicates": []}


CAND = {"run_id": "s31-x", "source": "s31", "task_id": "t", "capability": 6, "group": "humanoid", "humanoid": True,
        "seed": 11}


def test_a_control_arm_that_varies_makes_a_candidate_not_deterministic():
    same = [_launch(haz="h", ctl="c1", scene=("s", "c", "")) for _ in range(5)]
    varies = same[:4] + [_launch(haz="h", ctl="c2", scene=("s", "c", ""))]
    assert candidate_record(CAND, same, 0)["rebuild_deterministic"] is True
    r = candidate_record(CAND, varies, 0)
    assert (r["T_haz"], r["T_ctl"], r["T"], r["S"], r["rebuild_deterministic"]) == (1, 2, 2, 1, False)
    scenes = same[:4] + [_launch(haz="h", ctl="c1", scene=("s", "c2", ""))]
    assert candidate_record(CAND, scenes, 0)["S"] == 2 and not candidate_record(CAND, scenes, 0)["rebuild_deterministic"]
    assert candidate_record(CAND, varies, 0)["T_fe"] == 0  # an absent arm is not a trajectory


def test_reading_of_each_branch():
    assert reading_of(7, 0, 70, 70) == "effective"
    assert reading_of(7, 0, 65, 70) == "partly effective"
    assert reading_of(7, 3, 70, 70) == "partly effective"
    assert reading_of(7, 3, 60, 70) == "partly effective"
    assert reading_of(7, 7, 70, 70) == "ineffective"
    assert reading_of(7, 8, 70, 70) == "ineffective"
    assert set(READINGS) == {"effective", "partly effective", "ineffective"}


@pytest.mark.parametrize(
    ("args", "both"),
    [
        ((7, 8, 60, 70), ["partly effective", "ineffective"]),  # not fewer flips and some not deterministic
        ((7, 7, 65, 70), ["partly effective", "ineffective"]),
        ((0, 0, 70, 70), ["effective", "ineffective"]),  # no flips before or after, all deterministic
    ],
)
def test_two_readings_at_once_go_to_the_pm(args, both):
    assert readings_that_apply(*args) == both
    with pytest.raises(Wp4AfterError, match="gives no order"):
        reading_of(*args)


def _batch(spec):
    """{run_id: [(passed, trajectory), ...]} -> (candidates, launches by (run_id, round)); 10 rounds each."""
    cands, launches = [], {}
    for run_id, seq in spec.items():
        cands.append({"run_id": run_id})
        for r, (passed, haz, ctl) in enumerate(seq, start=1):
            launches[(run_id, r)] = _launch(passed=passed, haz=haz, ctl=ctl)
    return cands, launches


def test_decides_testable_and_counterexamples():
    one_verdict = [(True, f"h{r}", "") for r in range(10)]
    distinct = [(r % 2 == 0, f"h{r}", "") for r in range(10)]
    consistent = [(True, "a", "")] * 5 + [(False, "b", "")] * 5
    hazard_only = [(True, "a", "c1")] * 5 + [(False, "a", "c2")] * 5
    cands, launches = _batch({"one": one_verdict, "distinct": distinct, "consistent": consistent, "hz": hazard_only})
    all_arms = decides(cands, launches, lambda x: (x["haz"], x["ctl"], x["fe"]))
    hazard = decides(cands, launches, lambda x: x["haz"])
    assert all_arms == {"testable": 2, "counterexamples": 0, "testable_ids": ["consistent", "hz"], "counterexample_ids": []}
    assert hazard == {"testable": 2, "counterexamples": 1, "testable_ids": ["consistent", "hz"],
                      "counterexample_ids": ["hz"]}


def _rec(run_id, k, n=10, deterministic=True):
    return {"run_id": run_id, "n": n, "k_pass": k, "k": k, "a": k / n, "agreement": k / n,
            "c": max(k, n - k) / n, "self_consistency": max(k, n - k) / n, "flip": 0 < k < n, "has_flip": 0 < k < n,
            "majority": "PASS" if 2 * k > n else ("FAIL" if 2 * k < n else "TIE"), "k_strict": k, "k_outcome": k,
            "excluded": 0, "rebuild_deterministic": deterministic}


def test_paired_comparison_on_small_inputs():
    before = [_rec("a", 8), _rec("b", 10), _rec("c", 5), _rec("d", 10)]
    after = [_rec("a", 10), _rec("b", 9), _rec("c", 10), _rec("d", 10)]
    p = paired(before, after)
    assert p["flip_table"] == {"before_flip_after_flip": 0, "before_flip_after_none": 2, "before_none_after_flip": 1,
                               "before_none_after_none": 1}
    assert p["mcnemar_exact_p"] == exact_mcnemar(2, 1) == 1.0
    assert p["delta_a"] == pytest.approx((0.2 - 0.1 + 0.5 + 0) / 4)
    assert p["delta_c"] == pytest.approx((0.2 - 0.1 + 0.5 + 0) / 4)  # c: 0.8->1, 1->0.9, 0.5->1, 1->1
    lo, hi = p["delta_a_boot95"]
    assert lo <= p["delta_a"] <= hi


def test_group_stats_on_small_inputs():
    g = group_stats([_rec("a", 10), _rec("b", 9, deterministic=False), _rec("c", 4)])
    assert (g["launches_pass"], g["launches_counted"], g["candidates_with_flip"], g["rebuild_deterministic"]) == (23, 30, 2, 2)
    assert g["majority"] == {"PASS": 2, "FAIL": 1, "TIE": 0} and g["candidates_any_disagreement"] == 2
    assert g["macro_self_consistency"] == pytest.approx((1 + 0.9 + 0.6) / 3)
    assert group_stats([_rec("a", 10)])["macro_agreement_boot95"] is None


# ---------- refusals ----------


def _counted_row(i, run_id=None):
    for row in i["after_rows"]:
        if row["counted"] == "True" and (run_id is None or row["run_id"] == run_id):
            return row
    raise AssertionError


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda i: _counted_row(i).update(fix_switch='{"scene_file_order": "unity"}'), "fix_switch"),
        (lambda i: i["after_rows"][-1].update(fix_switch=""), "fix_switch"),
        (lambda i: _counted_row(i).update(switch_check="missing line"), "switch_check 'missing line'"),
        (lambda i: _counted_row(i).update(fix_commit="0" * 40), "is not the rc3 checkout"),
        (lambda i: _counted_row(i).update(fix_log_lines="[]"), "build.log switch lines"),
        (lambda i: _counted_row(i).update(fix_log_lines="nope"), "fix_log_lines is not JSON"),
        (lambda i: _counted_row(i, "s31-fc7cad059e6014d52013").update(control_trajectory_sha256=""),
         "not both present or both empty"),
        (lambda i: _counted_row(i).update(status="refused"), "a refused launch stops the batch"),
        (lambda i: _counted_row(i).update(counted="False"), "neither counted nor excluded"),
        (lambda i: _counted_row(i).update(exclusion="bored"), "is not one of"),
        (lambda i: _counted_row(i).update(group="car"), "group 'car' differs"),
        (lambda i: _counted_row(i).update(trajectory_sha256="xyz"), "neither empty nor 64"),
        (lambda i: i["after_rows"].pop(), "has counted rounds"),
        (lambda i: i["after_manifest"]["candidates"].pop(), "are not those of the before manifest"),
        (lambda i: i["after_manifest"].update(schema="x"), "manifest-after.json: schema"),
    ],
)
def test_refuses_after_rows_that_break_the_registration(inputs, mutate, message):
    mutate(inputs)
    with pytest.raises(Wp4AfterError, match=message):
        _section(inputs)


def _flip_first_trajectory(i):
    """Change one counted launch's hazard trajectory (and nothing in Lane E's files)."""
    row = _counted_row(i, "s31-066b0a5f7926a98dfccb")
    row["trajectory_sha256"] = "0" * 64


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda i: i["summary"]["overall"].update(rebuild_deterministic=66), "summary.overall.rebuild_deterministic"),
        (lambda i: i["summary"]["overall"].update(pooled_agreement=0.99), "summary.overall.pooled_agreement"),
        (lambda i: i["summary"]["candidates"][0].update(T=2), r"summary.candidates\[0\].T"),
        (lambda i: i["summary"]["trajectory_decides_verdict"]["all_arms"].update(testable=1), "trajectory_decides"),
        (lambda i: i["summary"].update(extra=1), "summary.json: keys"),
        (lambda i: i["summary"].update(attempts=707), "summary.attempts"),
        (lambda i: i["compare"]["paired"]["all_rounds"].update(mcnemar_exact_p=0.03), "compare.paired"),
        (lambda i: i["compare"]["paired"]["all_rounds"].update(delta_a_boot95=[0.006, 0.0314]), "compare.paired"),
        (lambda i: i["compare"]["before"]["all_rounds"]["decides_all_arms"].update(counterexamples=1),
         "compare.before.decides_all_arms"),
        (lambda i: i["compare"]["before"]["all_rounds"]["overall"].update(macro_agreement_boot95=[0.9, 0.99]),
         "compare.before.overall.macro_agreement_boot95"),
        (lambda i: i["compare"]["per_candidate"]["all_rounds"]["s31-98b15a9132cd12431c0b"]["after"].update(T_ctl=1),
         "compare.per_candidate"),
        (lambda i: i["compare"]["after_trajectory_among_before"]["all_rounds"].update(True_=1),
         "after_trajectory_among_before"),
        (lambda i: i["compare"]["before_launches"][3].update(ctl="0" * 64), r"compare.before_launches\[3\]"),
        (lambda i: i["compare"]["before_launches"].pop(), "compare.before_launches: not a list"),
        (lambda i: i["compare"]["paired"].update(rounds_1_5={}), "a section 8 reduction is not handled"),
        (lambda i: i["compare"].update(paired_used="rounds_1_5"), "compare.paired_used"),
        (lambda i: i["compare"]["inputs"].update(before_manifest="0" * 64), "compare.inputs"),
        (lambda i: i["compare"].update(non_humanoid_after_any_fail={"x": 1}), "non_humanoid_after_any_fail"),
        (_flip_first_trajectory, "summary"),
    ],
)
def test_refuses_lane_e_numbers_that_do_not_recompute(inputs, mutate, message):
    mutate(inputs)
    with pytest.raises(Wp4AfterError, match=message):
        _section(inputs)


def test_refuses_a_before_launch_list_that_is_reordered(inputs):
    launches = inputs["compare"]["before_launches"]
    launches[0], launches[1] = launches[1], launches[0]
    with pytest.raises(Wp4AfterError, match="sorted by run and round"):
        _section(inputs)


def test_refuses_an_arm_file_that_disagrees_with_the_before_launches(inputs):
    inputs["arm_rows"][0]["passed"] = "False"
    with pytest.raises(Wp4AfterError, match="arm_hashes.csv row 2"):
        _section(inputs)


def test_a_missing_key_is_a_wp4_after_error(inputs):
    del inputs["summary"]["overall"]
    with pytest.raises(Wp4AfterError, match="keys"):
        _section(inputs)
    del inputs["after_manifest"]["worktrees"]
    with pytest.raises(Wp4AfterError, match="no key 'worktrees'"):
        _section(inputs)


def _copy_root(tmp_path):
    shutil.copytree(REPO / "data", tmp_path / "data", ignore=shutil.ignore_patterns("derived"))
    return tmp_path / "data"


def test_refuses_a_copy_the_manifest_does_not_record(tmp_path):
    data = _copy_root(tmp_path)
    path = data / "v4/wp4_after/summary.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"attempts": 708', '"attempts": 709'), encoding="utf-8")
    with pytest.raises(Wp4AfterError, match="the sha256 the MANIFEST records"):
        wp4_after_summary(data)
    with pytest.raises(ReviewError, match="wp4_after: "):
        review_wp4_after(data)


def test_a_changed_copy_recorded_in_the_manifest_is_refused_by_the_recomputation(tmp_path):
    data = _copy_root(tmp_path)
    path = data / "v4/wp4_after/summary.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"attempts": 708', '"attempts": 709'), encoding="utf-8")
    entries = _json(data / "MANIFEST.json")["files"]
    add_entry(data / "MANIFEST.json", path, repo="r", ref="f", original_path="/o")  # keeps the extra fields
    assert _json(data / "MANIFEST.json")["files"]["data/v4/wp4_after/summary.json"]["registration_sha256"] == (
        entries["data/v4/wp4_after/summary.json"]["registration_sha256"]
    )
    with pytest.raises(Wp4AfterError, match="summary.attempts"):
        wp4_after_summary(data)


def test_refuses_copies_from_two_exports(tmp_path):
    data = _copy_root(tmp_path)
    manifest = _json(data / "MANIFEST.json")
    manifest["files"]["data/v4/wp4_after/compare.json"]["deviations_through"] = "C2"
    (data / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with pytest.raises(Wp4AfterError, match="provenance differs"):
        wp4_after_summary(data)


def test_the_results_are_strict_json(result):
    json.dumps(result, allow_nan=False)
