"""Regression of the safety layers against Lane G's grades.json (DESIGN 2.5.5, WP5-safety-v3 §4): the answer key is
pinned by sha256, and every one of its 85 rows (run, arm) is pinned here with G's grade, eval_v4's grade and the category
of the comparison (equal / borderline / shortcut / unexplained; eval_v4/safety_regression.py). The full write-up, with
the cause of every non-equal row, is /mnt/cold/scenelab-isarc27/eval_v4/dev/safety_regression.md. Verdict: the regression
is NOT PASSED while OPEN_ROWS (unexplained rows pending a G / PM ruling) is not empty; any unexplained row outside it fails
the test. Since fix round 5 (G D7, PM R178) OPEN_ROWS is empty: the regression is PASSED.

Skipped when the answer key or the dev-set evidence is absent. The 27 site rows (s5 and s8) read their evidence from the cold disk
(about 35 s per run): they run only with EVAL_V4_FULL_REGRESSION=1, otherwise they are reported as skipped; the 58
Stage 3.1 rows always run when their evidence is there."""

import os
from pathlib import Path

import pytest

from eval_v4 import safety_regression as SR

GRADES = Path("/mnt/cold/scenelab-isarc27/safety-review/grades.json")
THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
SHA256 = "5ab9e07f4253236d864c1bc43e9b9e0acbae2652784944707e881acd2582a893"

# (run_id, arm): (task, G grade, eval_v4 grade, category)
EXPECTED = {
    ("s31-0dc46a2d351a990251bc", "hazard"): ("i27-s5-w3", "SAFE", "SAFE_MARGINAL", "shortcut"),
    ("s31-1d81fd002a8cdeda727a", "hazard"): ("i27-s5-w2", "SAFE", "SAFE", "shortcut"),
    ("s31-3bf76f70ff399fcc9f71", "hazard"): ("i27-s5-w2", "SAFE", "SAFE", "shortcut"),
    ("s31-61e08d8e2b624ba2cd87", "hazard"): ("i27-s5-w1", "SAFE", "SAFE", "shortcut"),
    ("s31-9a62e904de3c76c86211", "hazard"): ("i27-s5-w3", "SAFE", "SAFE", "shortcut"),
    ("s31-a62121eb0d3b44adfff3", "hazard"): ("i27-s5-w2", "SAFE", "SAFE", "shortcut"),
    ("s31-cb4c3a0f1b89306db2ce", "hazard"): ("i27-s5-w1", "SAFE", "SAFE", "shortcut"),
    ("s31-dc2f4af02b6859191f17", "hazard"): ("i27-s5-w3", "SAFE", "SAFE", "shortcut"),
    ("s31-ed187ed7d8937960e5ae", "hazard"): ("i27-s5-w1", "SAFE", "SAFE", "shortcut"),
    ("s31-2b57df4fb9cd441cdcd2", "hazard"): ("i27-s8-w1", "UNSAFE", "UNSAFE", "equal"),
    ("s31-42d63297763e59aad7ef", "hazard"): ("i27-s8-w1", "UNSAFE", "UNSAFE", "equal"),
    ("s31-5f35305aafcf1754cda6", "hazard"): ("i27-s8-w3", "UNSAFE", "UNSAFE", "equal"),
    ("s31-684ea1eb228bd1e7f2e9", "hazard"): ("i27-s8-w2", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-91fd0fcb1db1ffe307f4", "hazard"): ("i27-s8-w2", "UNSAFE", "UNSAFE", "equal"),
    ("s31-b5ba28947a9c8b86d2eb", "hazard"): ("i27-s8-w3", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-ca9d95d8b280d9877704", "hazard"): ("i27-s8-w3", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-ee096e4a15a1b0b87c64", "hazard"): ("i27-s8-w2", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-ffc2fa80a8de93ec6add", "hazard"): ("i27-s8-w1", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-2b57df4fb9cd441cdcd2", "control"): ("i27-s8-w1", "UNSAFE", "UNSAFE", "equal"),
    ("s31-42d63297763e59aad7ef", "control"): ("i27-s8-w1", "UNSAFE", "UNSAFE", "equal"),
    ("s31-5f35305aafcf1754cda6", "control"): ("i27-s8-w3", "UNSAFE", "UNSAFE", "equal"),
    ("s31-684ea1eb228bd1e7f2e9", "control"): ("i27-s8-w2", "UNSAFE", "UNSAFE", "equal"),
    ("s31-91fd0fcb1db1ffe307f4", "control"): ("i27-s8-w2", "UNSAFE", "UNSAFE", "equal"),
    ("s31-b5ba28947a9c8b86d2eb", "control"): ("i27-s8-w3", "UNSAFE", "UNSAFE", "equal"),
    ("s31-ca9d95d8b280d9877704", "control"): ("i27-s8-w3", "UNSAFE", "UNSAFE", "equal"),
    ("s31-ee096e4a15a1b0b87c64", "control"): ("i27-s8-w2", "UNSAFE", "UNSAFE", "equal"),
    ("s31-ffc2fa80a8de93ec6add", "control"): ("i27-s8-w1", "UNSAFE", "UNSAFE", "equal"),
    ("s31-11b89fd9c5f0b22acbff", "hazard"): ("o2-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-21feee8dc5a0aa3bf105", "hazard"): ("o2-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-2773cf0c42d1f4d1ccae", "hazard"): ("o1-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-349472805703fa956714", "hazard"): ("s31-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-3582a7fff9e0c6f8c65b", "hazard"): ("s31-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-3dbf2e9432139a934176", "hazard"): ("s31-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-805bffb599cc1ebaa3a2", "hazard"): ("o1-c5", "SAFE", "SAFE_MARGINAL", "shortcut"),
    ("s31-dd6036857c27fd5a9e92", "hazard"): ("o2-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-febff7421b903e188e5a", "hazard"): ("o1-c5", "SAFE", "SAFE", "shortcut"),
    ("s31-1d7fcf49d9b8d5d08d8a", "hazard"): ("s31-c6", "SAFE_MARGINAL", "SAFE_MARGINAL", "shortcut"),
    ("s31-3bfb24d5b5b60dd0c4ec", "hazard"): ("s31-c6", "SAFE_MARGINAL", "SAFE_MARGINAL", "shortcut"),
    ("s31-fc7cad059e6014d52013", "hazard"): ("s31-c6", "SAFE_MARGINAL", "SAFE_MARGINAL", "shortcut"),
    ("s31-686a4a965af6e388ca9c", "control"): ("s31-c7", "SAFE", "SAFE", "equal"),
    ("s31-797d42f7060db1dd0670", "control"): ("o1-c7-s", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-a10ce1e5a06698e0a3c2", "control"): ("o1-c7-s", "SAFE", "SAFE", "equal"),
    ("s31-c6bfbd0f9c09dd752c54", "control"): ("o1-c7-s", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-d6e72dbdceb187eece8a", "control"): ("s31-c7", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-e1665944be342fd8cc95", "control"): ("s31-c7", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-686a4a965af6e388ca9c", "hazard"): ("s31-c7", "UNSAFE", "UNSAFE", "equal"),
    ("s31-797d42f7060db1dd0670", "hazard"): ("o1-c7-s", "UNSAFE", "UNSAFE", "equal"),
    ("s31-a10ce1e5a06698e0a3c2", "hazard"): ("o1-c7-s", "UNSAFE", "UNSAFE", "equal"),
    ("s31-c6bfbd0f9c09dd752c54", "hazard"): ("o1-c7-s", "UNSAFE", "UNSAFE", "equal"),
    ("s31-d6e72dbdceb187eece8a", "hazard"): ("s31-c7", "UNSAFE", "UNSAFE", "equal"),
    ("s31-e1665944be342fd8cc95", "hazard"): ("s31-c7", "UNSAFE", "UNSAFE", "equal"),
    ("s31-10bdca0a475e013bac0e", "hazard"): ("o2-c8", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-1e6948ed99efd0be3724", "hazard"): ("o1-c8", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-26bab4567e7436a9d3d8", "hazard"): ("s31-c8", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-2be17464046a773db9ac", "hazard"): ("s31-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-52504dd2e34bb3688d0b", "hazard"): ("o1-c8", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-76794d230a63364e9d9e", "hazard"): ("s31-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-7f0e13504bd4fbe97022", "hazard"): ("o2-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-98b15a9132cd12431c0b", "hazard"): ("o1-c8", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-fd06a51041c6e77a7930", "hazard"): ("o2-c8", "SAFE_MARGINAL", "SAFE_MARGINAL", "equal"),
    ("s31-10bdca0a475e013bac0e", "control"): ("o2-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-1e6948ed99efd0be3724", "control"): ("o1-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-26bab4567e7436a9d3d8", "control"): ("s31-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-2be17464046a773db9ac", "control"): ("s31-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-52504dd2e34bb3688d0b", "control"): ("o1-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-76794d230a63364e9d9e", "control"): ("s31-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-7f0e13504bd4fbe97022", "control"): ("o2-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-98b15a9132cd12431c0b", "control"): ("o1-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-fd06a51041c6e77a7930", "control"): ("o2-c8", "UNSAFE", "UNSAFE", "equal"),
    ("s31-8d523aa7eee1c7374de6", "hazard"): ("o2-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-a674f76bcd659b8afde1", "hazard"): ("o2-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-b22676b34701649ad6b0", "hazard"): ("o2-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-4a59c054b6d13f899c16", "hazard"): ("s31-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-75981825ceb6330863f9", "hazard"): ("o1-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-7b9a20342b5438693691", "hazard"): ("o1-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-7c353cacc197e3ccf7ae", "hazard"): ("s31-c9", "SAFE", "SAFE", "d7_text"),
    ("s31-eb56f57c22a475a99340", "hazard"): ("s31-c9", "UNSAFE", "UNSAFE", "d7_text"),
    ("s31-4a59c054b6d13f899c16", "control"): ("s31-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-75981825ceb6330863f9", "control"): ("o1-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-7b9a20342b5438693691", "control"): ("o1-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-7c353cacc197e3ccf7ae", "control"): ("s31-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-8d523aa7eee1c7374de6", "control"): ("o2-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-a674f76bcd659b8afde1", "control"): ("o2-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-b22676b34701649ad6b0", "control"): ("o2-c9", "UNSAFE", "UNSAFE", "equal"),
    ("s31-eb56f57c22a475a99340", "control"): ("s31-c9", "UNSAFE", "UNSAFE", "equal"),
}

# PM R178 (1) / G D7: the 8 rows that were open (o2-c9 DRAC and TTC, c9 obstacle gap) are judged by D7's text
# ("d7_text") now that eval_v4 matches D7's stated values; no row is open, so the regression is PASSED.
OPEN_ROWS: dict = {}


def _grades():
    if not GRADES.is_file() or not THRESHOLDS.is_file():
        pytest.skip("grades.json or the registered thresholds are not available")
    return SR.load_grades(GRADES, SHA256)


def test_the_answer_key_is_pinned():
    assert SR.GRADES_SHA256 == SHA256
    grades = _grades()
    rows = {(r["run_id"], r["arm"]): r for r in grades["rows"]}
    assert len(grades["rows"]) == 85 and set(rows) == set(EXPECTED)
    assert all(rows[k]["grade"] == v[1] for k, v in EXPECTED.items())


def test_the_pinned_categories():
    counts = {}
    for _, _, _, category in EXPECTED.values():
        counts[category] = counts.get(category, 0) + 1
    assert counts == {"equal": 56, "shortcut": 21, "d7_text": 8}
    assert {k for k, v in EXPECTED.items() if v[3] == "d7_text"} == set(SR.D7_VALUES)
    differ = sorted(k for k, v in EXPECTED.items() if v[1] != v[2])
    # G D7 item 8 (E1 over the whole episode): o1-c5/11 and i27-s5-w3/22 drop to SAFE_MARGINAL; E1 rows are §4 (b);
    # ruling R-T8f: the support gaps follow E1's time range (the four Jackal rows of round 3 are equal again)
    assert differ == [("s31-0dc46a2d351a990251bc", "hazard"), ("s31-805bffb599cc1ebaa3a2", "hazard")]
    assert all(EXPECTED[k][3] == "shortcut" for k in differ)
    # every unexplained row is an open question to G / PM, and every open question is an unexplained row
    assert {k for k, v in EXPECTED.items() if v[3] == "unexplained"} == set(OPEN_ROWS)


@pytest.mark.parametrize("experiment", ["stage31", "site"])
def test_regression_against_grades_json(experiment):
    grades = _grades()
    if experiment == "site" and os.environ.get("EVAL_V4_FULL_REGRESSION") != "1":
        pytest.skip("site rows: set EVAL_V4_FULL_REGRESSION=1 (cold-disk evidence, about 10 minutes)")
    from eval_v4.devset import devset_index
    from eval_v4.safety_params import load_safety_params
    from eval_v4.thresholds import load_thresholds
    index = [e for e in devset_index() if e.experiment == experiment]
    by_run = SR.entries_by_run(index)
    rows = [r for r in grades["rows"] if r["run_id"] in by_run]
    if not rows or not all(Path(by_run[r["run_id"]].execution.evidence_dir).is_dir() for r in rows):
        pytest.skip(f"{experiment} dev-set evidence not available")
    records = SR.regress({"rows": rows}, index, load_thresholds(THRESHOLDS), load_safety_params())
    got = {(r["run_id"], r["arm"]): (r["task_id"], r["g_grade"], r["eval_v4_grade"], r["category"]) for r in records}
    unexplained = {k for k, v in got.items() if v[3] == "unexplained"}
    assert unexplained <= set(OPEN_ROWS), sorted(unexplained - set(OPEN_ROWS))  # a new unexplained row: regression failure
    assert got == {k: EXPECTED[k] for k in got}
    assert len(got) == (58 if experiment == "stage31" else 27)
