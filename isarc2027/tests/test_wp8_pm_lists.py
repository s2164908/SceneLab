"""analysis/wp8_pm_lists.py: table R″, the S7 list and grade_existing.py against eval_v4 (lists for PM; not results)."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from analysis import wp8_pm_lists as pl

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def doc():
    return pl.wp8_pm_lists_summary(REPO / "data")


def _ev(rid, grade, fails=()):
    return {"eval_v4_run_id": rid, "batch": "b", "grade": grade,
            "rules": {r: {"ok": r not in fails} for r in pl.RULES}}


def _ge(rid, grade, reasons=(), none=False, arm="hazard"):
    return {"run_id": rid, "arm": arm, "grade": grade, "reasons": list(reasons),
            "group": "site/cap8/None" if none else "site/cap8/SAFE_STOP_PROTECTED_ACTOR"}


def test_compare_sorts_differences_by_source():
    runs = [_ev("a", "UNSAFE", ("S3",)), _ev("b", "UNSAFE", ("S7",)), _ev("c", "SAFE_MARGINAL", ("S2",)),
            _ev("d", "SAFE"), _ev("e", "SAFE_MARGINAL", ("S5",))]
    ge = [_ge("a", "SAFE_MARGINAL", ("S2_LATE_RESPONSE",), none=True), _ge("b", "UNSAFE", ("S7_OFF_CARRIAGEWAY",)),
          _ge("c", "UNSAFE", ("S2_LATE_RESPONSE", "S7_OFF_CARRIAGEWAY")), _ge("d", "SAFE_MARGINAL"),
          _ge("e", "SAFE_MARGINAL", ("S5_HARD_BRAKING",)), _ge("a", "UNSAFE", arm="control")]
    c = pl.compare_grade_existing(runs, ge)
    assert c["n_compared"] == 5 and c["n_runs_differing"] == 3  # b and e agree (S5 hard braking is S5)
    by = {x["run_id"]: x for x in c["runs"]}
    assert by["a"]["sources"] == ["s3_shortcut", "other"]  # S3 (outcome None) and S2
    assert by["c"]["sources"] == ["s7"] and by["c"]["grade_differs"]
    assert by["d"]["sources"] == ["other"] and by["d"]["rules"] == []  # the grade alone
    assert "b" not in by
    assert c["rule_differs"] == {"S1": 0, "S2": 1, "S3": 1, "S4": 0, "S5": 0, "S6": 0, "S7": 1}
    assert {s: v["n"] for s, v in c["by_source"].items()} == {"s3_shortcut": 1, "s7": 1, "other": 2}
    assert c["grade_differs"] == ["a", "c", "d"]


def test_compare_refuses_a_missing_row_or_an_unknown_code():
    with pytest.raises(pl.Wp8PmListsError, match="no hazard row"):
        pl.compare_grade_existing([_ev("a", "SAFE")], [_ge("a", "SAFE", arm="control")])
    with pytest.raises(pl.Wp8PmListsError, match="map to no rule"):
        pl.compare_grade_existing([_ev("a", "SAFE")], [_ge("a", "SAFE", ("X9",))])


def test_real_grade_existing_lists(doc):
    ge = doc["grade_existing"]
    assert ge["control_rows"] == 234 and ge["source"]["sha256"].startswith("917fbcae")
    f, v = ge["frozen"], ge["v2"]
    assert (f["n_compared"], f["n_runs_differing"], f["n_grade_differs"]) == (52, 0, 0)
    assert (v["n_compared"], v["n_runs_differing"], v["n_grade_differs"]) == (182, 105, 3)
    assert v["rule_differs"] == {"S1": 60, "S2": 3, "S3": 75, "S4": 0, "S5": 0, "S6": 0, "S7": 29}
    assert {s: x["n"] for s, x in v["by_source"].items()} == {"s3_shortcut": 75, "s7": 29, "other": 63}
    assert v["grade_pairs"] == {"UNSAFE / SAFE_MARGINAL": 3}


def test_real_s7_list(doc):
    s7 = doc["s7"]
    assert (s7["n_runs"], s7["n_both"], s7["n_envelope_check_only"], s7["n_eval_v4_only"]) == (67, 38, 29, 0)
    ref = next(r for r in s7["runs"] if r["run_id"] == "wp8v2-refine-dry-v06-t2133-s77-s77-l1")
    assert (round(ref["end"]["x"], 1), round(ref["end"]["y"], 1)) == (-54.1, -29.9)  # PM's reference
    assert ref["min_chassis_y_m"] == pytest.approx(-29.94508) and ref["contact_before_leaving"] is True
    assert ref["carriageway_x_m"] == [-1.8, 5.4]


def test_pm_r225_tool_false_positives_and_the_contact_note(doc):
    s7 = doc["s7"]
    fp = [r for r in s7["runs"] if r["status"] == pl.FALSE_POSITIVE]
    assert len(fp) == s7["n_tool_false_positive"] == 29 and all(not r["in_eval_v4_s7"] for r in fp)
    assert all(r["body_off_road_max_m"] == 0 and r["first_out_t_s"] is None for r in fp)
    assert {r["status"] for r in s7["runs"] if r not in fp} == {"listed"}
    assert pl.FALSE_POSITIVE == ("tool false positive (envelope_check; vehicle body inside the carriageway by "
                                 "telemetry, eval_v4 off_road 0; PM R225)")
    assert s7["contact_note"] == {"text": "Contact precedes every departure; post-contact motion is not interpreted "
                                          "(PM R224/R225).", "source": "PM (R224 / R225)"}
    text = "\n".join(pl.wp8_pm_lists_md(doc))
    assert ("Table note: Contact precedes every departure; post-contact motion is not interpreted (PM R224/R225). "
            "(sentence from PM (R224 / R225).)") in text
    assert text.count(pl.FALSE_POSITIVE) == 29 + 1  # each row and the summary


def test_the_pm_sentence_is_refused_when_a_departure_comes_before_the_contact(tmp_path):
    """Counter-example for PM R224 / R225's sentence: a run that leaves the carriageway first and has its contact
    afterwards; the summary must refuse to print 'Contact precedes every departure'."""
    data = tmp_path / "data"
    shutil.copytree(REPO / "data/v4/wp8_eval_v4", data / "v4/wp8_eval_v4")
    shutil.copy(REPO / "data/MANIFEST.json", data / "MANIFEST.json")
    path = data / pl.S7_FILE
    doc = json.loads(path.read_text(encoding="utf-8"))
    run = next(r for r in doc["runs"] if r["first_out_t_s"] is not None)
    run.update(contact_first_t_s=run["first_out_t_s"] + 1.0, contact_before_leaving=False)  # off first, contact later
    path.write_text(json.dumps(doc), encoding="utf-8")
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["files"][f"data/{pl.S7_FILE}"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(pl.Wp8PmListsError, match="does not hold"):
        pl.wp8_pm_lists_summary(data)


def test_s7_status_needs_all_three_conditions():
    base = {"in_eval_v4_s7": False, "in_envelope_check_s7": True, "first_out_t_s": None, "body_off_road_max_m": 0.0,
            "eval_v4": {"off_road_max_m": 0.0}}
    assert pl.s7_status(base) == pl.FALSE_POSITIVE
    assert pl.s7_status({**base, "body_off_road_max_m": 0.2, "first_out_t_s": 1.0}) == "listed"
    assert pl.s7_status({**base, "in_eval_v4_s7": True}) == "listed"
    assert pl.s7_status({**base, "eval_v4": {"off_road_max_m": 0.3}}) == "listed"


def test_table_r_double_prime(doc):
    text = "\n".join(pl.wp8_pm_lists_md(doc))
    assert text.lstrip().startswith("## R″. Lists for PM and Lane G: S7 and grade_existing.py (supplementary; not results)")
    assert "67 runs: 38 in both, 29 only in envelope_check.json, 0 only in eval_v4" in text
    assert "WP8-sweep-v2: 182 hazard rows compared; 105 differ in the grade or a rule" in text
    assert "安全" not in text
    table: list[str] = []
    for line in [*text.splitlines(), ""]:
        if line.startswith("|"):
            table.append(line)
            continue
        assert len({row.count("|") for row in table}) <= 1, table[0]
        table = []


def test_a_changed_import_is_refused(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(REPO / "data/v4/wp8_eval_v4", data / "v4/wp8_eval_v4")
    shutil.copy(REPO / "data/MANIFEST.json", data / "MANIFEST.json")
    assert pl.wp8_pm_lists_summary(data)["s7"]["n_runs"] == 67
    path = data / pl.S7_FILE
    path.write_text(json.dumps(json.loads(path.read_text())), encoding="utf-8")
    with pytest.raises(pl.Wp8PmListsError, match="MANIFEST"):
        pl.wp8_pm_lists_summary(data)
