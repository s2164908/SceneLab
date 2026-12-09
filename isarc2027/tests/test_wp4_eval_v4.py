import json
from pathlib import Path

import pytest

import analysis.wp4_eval_v4 as w
from analysis.review_v1 import review_summary
from analysis.wp4_eval_v4 import (
    DEV_FIELDS,
    LAUNCH_FIELDS,
    Wp4EvalV4Error,
    crosscheck,
    majority,
    matrix,
    named_run_ids,
    parse_dev,
    parse_launches,
    stability_class,
    tally,
    wp4_eval_v4_tables_md,
)

REPO = Path(__file__).resolve().parent.parent
R1, R2 = "s31-" + "1" * 20, "s31-" + "2" * 20


# ---------- item 1: majority, classes, other values ----------


@pytest.mark.parametrize(("k", "n", "want"), [(10, 10, "PASS"), (6, 10, "PASS"), (5, 10, "TIE"), (4, 10, "FAIL"),
                                              (0, 10, "FAIL"), (1, 2, "TIE"), (0, 0, "none")])
def test_majority_is_wp4_befores_rule_with_ties_and_none(k, n, want):
    assert majority(k, n) == want


def test_classes():
    assert tally(["PASS"] * 10)["class"] == "stable"
    assert tally(["FAIL"] * 10)["class"] == "stable"
    t = tally(["PASS"] * 5 + ["FAIL"] * 5)
    assert (t["k"], t["n"], t["majority"], t["class"]) == (5, 10, "TIE", "flipping")
    assert tally(["PASS"] * 9 + ["FAIL"])["class"] == "flipping"


def test_other_values_are_counted_apart_and_not_in_n():
    t = tally(["PASS"] * 7 + ["unconfirmable"] * 2 + ["not_evaluable"])
    assert (t["k"], t["n"], t["others"], t["majority"]) == (7, 7, {"not_evaluable": 1, "unconfirmable": 2}, "PASS")
    assert t["class"] == "other"  # k = n but other values present
    t = tally(["unconfirmable"] * 10)
    assert (t["k"], t["n"], t["majority"], t["class"]) == (0, 0, "none", "other")  # n = 0
    t = tally(["FAIL"] * 3 + ["PASS"] * 6 + ["n/a"])
    assert (t["others"], t["class"]) == ({"n/a": 1}, "flipping")  # 0 < k < n is flipping


def test_stability_class_edges():
    assert stability_class(0, 0, {}) == "other"
    assert stability_class(3, 3, {"error": 0}) == "stable"
    assert stability_class(0, 3, {"error": 1}) == "other"


# ---------- item 2: matrices ----------


def test_matrix_keeps_the_fixed_rows_and_columns_and_adds_other_values():
    pairs = [("PASS", "PASS"), ("PASS", "FAIL"), ("PASS", "FAIL"), ("FAIL", "unconfirmable"), ("error", "n/a")]
    m = matrix(pairs, w.VERIFY_V3_ROWS, w.EVAL_V4_COLUMNS)
    assert m["rows"] == ["PASS", "FAIL", "error"]
    assert m["columns"] == ["PASS", "FAIL", "unconfirmable", "not_evaluable", "n/a"]
    assert m["cells"] == [[1, 2, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 0, 0, 1]]
    assert m["total"] == 5


def test_candidate_matrix_has_tie_and_none():
    m = matrix([("PASS", "TIE"), ("PASS", "none"), ("PASS", "FAIL")], w.MAJORITIES, w.MAJORITIES)
    assert m["rows"] == m["columns"] == ["PASS", "FAIL", "TIE", "none"]
    assert m["cells"][0] == [0, 1, 1, 1] and sum(map(sum, m["cells"])) == 3


# ---------- the import: one selected result per counted launch ----------


def _launches(rows) -> str:
    lines = [",".join(LAUNCH_FIELDS)]
    for phase, run_id, rnd, overall, status in rows:
        lines.append(f"{phase},{run_id},{rnd},1,stage31,0,{overall},x.json,{'a' * 64},{status},{'b' * 64}")
    return "\n".join(lines) + "\n"


def _full(rounds=2):
    return [(p, r, n, "pass", "passed") for p in w.PHASES for r in (R1, R2) for n in range(1, rounds + 1)]


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(w, "ROUNDS", 2)


def test_parse_launches_reads_a_complete_import(small):
    out = parse_launches(_launches(_full()), [R1, R2])
    assert set(out) == {"before", "after"} and len(out["after"]) == 4
    assert out["before"][(R1, 2)]["overall"] == "pass"


def test_a_missing_selected_row_is_refused(small):
    rows = [r for r in _full() if r[:3] != ("after", R2, 1)]
    with pytest.raises(Wp4EvalV4Error, match=r"after: no selected result for 1 counted launches"):
        parse_launches(_launches(rows), [R1, R2])


def test_a_second_result_for_a_launch_is_refused(small):
    with pytest.raises(Wp4EvalV4Error, match="a second selected result"):
        parse_launches(_launches(_full() + [("before", R1, 1, "fail", "passed")]), [R1, R2])


def test_a_result_for_an_uncounted_launch_is_refused(small):
    with pytest.raises(Wp4EvalV4Error, match="not a counted launch"):
        parse_launches(_launches(_full() + [("before", R1, 3, "fail", "passed")]), [R1, R2])


def test_an_unknown_phase_or_empty_overall_is_refused(small):
    with pytest.raises(Wp4EvalV4Error, match="phase 'gen0'"):
        parse_launches(_launches([("gen0", R1, 1, "pass", "passed")]), [R1, R2])
    with pytest.raises(Wp4EvalV4Error, match="no overall"):
        parse_launches(_launches([("before", R1, 1, "", "passed")]), [R1, R2])


# ---------- cross-checks (listed, not decided) ----------

REGISTERED_HEADER = "run_id,round,attempt,counted,exclusion,passed\n"


def test_crosscheck_lists_every_difference():
    launches = {(R1, 1): {"run_id": R1, "round": 1, "attempt": 1, "verify_v3_status": "passed"},
                (R1, 2): {"run_id": R1, "round": 2, "attempt": 2, "verify_v3_status": "failed"},
                (R2, 1): {"run_id": R2, "round": 1, "attempt": 1, "verify_v3_status": "passed"}}
    registered = REGISTERED_HEADER + (f"{R1},1,1,True,,True\n{R1},2,1,False,unity_crash,\n{R1},2,2,True,,True\n"
                                      f"{R2},1,2,True,,True\n{R2},1,1,False,suite_failure,False\n")
    excluded = [{"run_id": R1, "round": "2", "attempt": "1", "exclusion": "unity_crash"},
                {"run_id": R2, "round": "3", "attempt": "1", "exclusion": "unity_crash"}]
    x = crosscheck(launches, excluded, registered, "reg")
    assert x["verdict_differences"] == [{"run_id": R1, "round": 2, "attempt": 2, "record": "failed",
                                         "registered_passed": True}]
    assert x["verdicts_compared"] == 2
    assert x["counted_only_in_d"] == [[R2, 1, 1]] and x["counted_only_registered"] == [[R2, 1, 2]]
    assert (x["excluded_d"], x["excluded_registered"]) == (2, 2)
    assert x["excluded_only_in_d"] == [[R2, 3, 1, "unity_crash"]]
    assert x["excluded_only_registered"] == [[R2, 1, 1, "suite_failure"]]


def test_a_registered_row_neither_counted_nor_excluded_is_refused():
    registered = REGISTERED_HEADER + f"{R1},1,1,True,,True\n{R2},3,1,False,,\n"
    with pytest.raises(Wp4EvalV4Error, match=f"run {R2} round 3 \\(attempt 1\\) is neither counted nor excluded"):
        crosscheck({}, [], registered, "reg")


def test_crosscheck_clean():
    launches = {(R1, 1): {"run_id": R1, "round": 1, "attempt": 1, "verify_v3_status": "passed"}}
    x = crosscheck(launches, [], REGISTERED_HEADER + f"{R1},1,1,True,,True\n", "reg")
    assert x["verdict_differences"] == x["counted_only_in_d"] == x["counted_only_registered"] == []


# ---------- item 3: named candidates ----------


def test_named_run_ids_resolve_the_r184_prefixes_and_check_the_group():
    car = [f"s31-{p}" + "0" * 12 for p in w.CAR_R184]
    flipped = [f"s31-{i:020d}" for i in range(7)]
    run_ids = car + flipped
    info = {r: {"group": "car" if r in car else "humanoid"} for r in run_ids}
    named = named_run_ids({"before_flip_run_ids": flipped}, run_ids, info)
    assert named == {"flipped_before_fix": flipped, "car_r184": car}
    info[car[2]] = {"group": "other"}
    with pytest.raises(Wp4EvalV4Error, match="is in group 'other'"):
        named_run_ids({"before_flip_run_ids": flipped}, run_ids, info)
    with pytest.raises(Wp4EvalV4Error, match="not 7 of the 70"):
        named_run_ids({"before_flip_run_ids": flipped[:6]}, run_ids, info)


def _dev(rows) -> str:
    return ",".join(DEV_FIELDS) + "\n" + "".join(",".join(r) + "\n" for r in rows)


def test_parse_dev_holds_exactly_the_named_runs():
    out = parse_dev(_dev([[R1, "stage31", "selected", "2", "fail"], [R2, "site", "gen0", "0", "n/a"]]), [R1, R2])
    assert out == {R1: {"overall": "fail", "role": "selected", "exec_index": 2},
                   R2: {"overall": "n/a", "role": "gen0", "exec_index": 0}}
    with pytest.raises(Wp4EvalV4Error, match="are not the named"):
        parse_dev(_dev([[R1, "stage31", "selected", "2", "fail"]]), [R1, R2])
    with pytest.raises(Wp4EvalV4Error, match="twice"):
        parse_dev(_dev([[R1, "stage31", "selected", "2", "fail"], [R1, "stage31", "final", "2", "fail"]]), [R1])
    with pytest.raises(Wp4EvalV4Error, match="role 'replay'"):
        parse_dev(_dev([[R1, "stage31", "replay", "2", "fail"]]), [R1])


# ---------- the real import (in the repo, no /mnt/cold) ----------


@pytest.fixture(scope="module")
def real():
    return review_summary(REPO)["wp4_eval_v4"]


def test_real_summary_pinned_values(real):
    assert real["label"] == "not registered; supplementary"
    assert real["scoring"] == "eval_v4 v1.1 + converter 251f9dd"
    assert real["definitions_fixed_at"] == "2026-11-12 10:23:31 +1100"
    b, a = real["phases"]["before"], real["phases"]["after"]
    assert (b["launches"], b["excluded"], a["launches"], a["excluded"]) == (700, 5, 700, 8)
    assert b["overall_values"] == {"fail": 488, "pass": 212}
    assert a["overall_values"] == {"fail": 460, "pass": 240}
    assert b["classes"] == {"stable": 54, "flipping": 16, "other": 0}
    assert (b["stable_all_pass"], b["stable_all_fail"]) == (8, 46)
    assert a["classes"] == {"stable": 70, "flipping": 0, "other": 0}
    assert (a["stable_all_pass"], a["stable_all_fail"]) == (24, 46)
    assert b["matrix_launch"]["cells"] == [[208, 480, 0, 0], [4, 8, 0, 0]]
    assert a["matrix_launch"]["cells"] == [[240, 460, 0, 0], [0, 0, 0, 0]]
    for p in (b, a):
        assert p["matrix_candidate"]["cells"] == [[24, 46, 0, 0], [0] * 4, [0] * 4, [0] * 4]
        x = p["crosscheck"]
        assert x["verdicts_compared"] == 700
        assert [] == x["verdict_differences"] == x["counted_only_in_d"] == x["counted_only_registered"]
        assert [] == x["excluded_only_in_d"] == x["excluded_only_registered"] == p["registered_majority_differences"]
        assert len(p["named"]) == 12
        assert all(n["eval_v4_v1_0_dev"]["role"] == "selected" for n in p["named"])
    assert [n["eval_v4_v1_0_dev"] for n in b["named"]] == [n["eval_v4_v1_0_dev"] for n in a["named"]]
    assert {n["run_id"]: n["eval_v4_v1_0_dev"]["exec_index"] for n in b["named"]}["s31-4daea7a580b2b69bb719"] == 3
    assert (b["crosscheck"]["excluded_d"], a["crosscheck"]["excluded_d"]) == (5, 8)
    assert real["named_run_ids"]["car_r184"][0] == "s31-8d523aa7eee1c7374de6"
    from analysis.export_wp4_eval_v4 import NAMED_RUN_IDS

    assert list(NAMED_RUN_IDS) == real["named_run_ids"]["flipped_before_fix"] + real["named_run_ids"]["car_r184"]


def test_real_registered_columns_are_the_registered_ones(real):
    doc = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    before = {c["run_id"]: c for c in doc["wp4_before"]["candidates"]}
    after = {c["run_id"]: c for c in doc["wp4_after"]["candidates"]}
    for c in real["phases"]["before"]["candidates"]:
        r = c["run_id"]
        assert c["verify_v3_registered"] == {"k": before[r]["k_pass"], "n": before[r]["n"],
                                             "T": after[r]["before"]["T"]}
    for c in real["phases"]["after"]["candidates"]:
        r = c["run_id"]
        assert c["verify_v3_registered"] == {"k": after[r]["k_pass"], "n": after[r]["n"], "T": after[r]["T"]}


def test_tables_say_what_they_are(real):
    before = "\n".join(wp4_eval_v4_tables_md(real, "before"))
    after = "\n".join(wp4_eval_v4_tables_md(real, "after"))
    assert before.startswith('\n## H‴. WP4 "before the fix" scored by eval_v4 v1.1 (not registered; supplementary)')
    assert '## P⁗′. WP4 "after the fix" scored by eval_v4 v1.1' in after
    for text in (before, after):
        assert "eval_v4 v1.1 + converter 251f9dd" in text and "2026-11-12 10:23:31 +1100" in text
        assert "role selected only" in text and "Gen0 ignored" in text
        assert "pending" not in text and "b9559882338620a5" in text and "all-arm T of WP4-after.md 6.1" in text
        assert sum(line.startswith("| s31-") for line in text.splitlines()) == 70 + 12
