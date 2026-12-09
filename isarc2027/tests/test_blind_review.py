import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from analysis.blind_review import (
    RatingsError,
    analyse,
    consensus,
    item_labels,
    read_long,
    write_items_csv,
)
from analysis.stats import pabak

QUESTIONS = json.loads(
    (Path(__file__).resolve().parents[1] / "study/blind/rubric/questions.json").read_text())
Q3_SUBS = ("interpenetration", "floating", "implausible_motion", "other")


def test_pabak():
    assert pabak(1.0) == 1.0 and pabak(0.5) == 0.0
    with pytest.raises(ValueError):
        pabak(1.2)


@pytest.mark.parametrize("answers,expected", [
    ({"R1": "yes", "R2": "yes"}, ("yes", False)),
    ({"R1": "yes", "R2": "no", "R3": "no"}, ("no", True)),
    ({"R1": "yes", "R2": "no", "R3": "cannot_tell"}, (None, True)),
    ({"R1": "cannot_tell", "R2": "cannot_tell"}, ("cannot_tell", False)),
])
def test_consensus_rule(answers, expected):
    assert consensus(answers) == expected


@pytest.mark.parametrize("answers", [
    {"R1": "yes"}, {"R1": "yes", "R2": "no"}, {"R1": "yes", "R2": "yes", "R3": "no"}])
def test_consensus_rejects_incomplete_or_stray_r3(answers):
    with pytest.raises(RatingsError):
        consensus(answers)


def test_item_labels_three_valued():
    labels = {("a", "Q1", "main"): "yes", ("a", "Q2", "main"): "matches",
              **{("a", "Q3", s): "absent" for s in Q3_SUBS}, ("a", "Q4", "safe"): "cannot_tell"}
    assert item_labels("a", ["Q1", "Q2", "Q3", "Q4"], labels, Q3_SUBS)["T2"] is None
    labels[("a", "Q2", "main")] = "partly"
    out = item_labels("a", ["Q1", "Q2", "Q3", "Q4"], labels, Q3_SUBS)
    assert out["T1"] is True and out["T2"] is False


def _unit(uid, family, stratum, verdict=None, v=None):
    return {"unit_id": uid, "family": family, "stratum": stratum, "run_id": uid, "task_id": "t",
            "capability": "2" if family != "pipe" else "pipe", "exec_index": 0 if family != "pipe" else None,
            "replay_seed": None if family != "pipe" else 11,
            "verdicts": {"verify_v3_execution": verdict} if verdict else {"V": v}}


def _rows(item, done, raters=("R1", "R2"), q1_r2=None, r3=None):
    rows = []
    for r in raters:
        q1 = "yes" if done else "no"
        if r == "R2" and q1_r2:
            q1 = q1_r2
        rows.append((item, r, "Q1", "main", q1))
        rows.append((item, r, "Q2", "main", "matches"))
        rows += [(item, r, "Q2", s, "yes") for s in ("objects", "sizes", "layout", "hazard")]
        rows += [(item, r, "Q3", s, "absent") for s in Q3_SUBS]
    if r3:
        rows.append((item, "R3", "Q1", "main", r3))
    return [dict(zip(("item_id", "rater", "question", "sub_item", "answer"), x),
                 confidence="2", frames="overview_k7.png", reason="") for x in rows]


@pytest.fixture
def study():
    units = {
        "i1": _unit("u1", "stage31", "pass", "pass"), "i2": _unit("u2", "stage31", "pass", "pass"),
        "i3": _unit("u3", "stage31", "fail", "fail"), "i4": _unit("u4", "stage31", "fail", "fail"),
        "p1": _unit("p1", "pipe", "abstain", v="abstain"), "p2": _unit("p2", "pipe", "pass", v="pass"),
    }
    key = {"order": list(units), "items": {i: {"unit": u, "applicable_questions": ["Q1", "Q2", "Q3"]}
                                           for i, u in units.items()}}
    sample = {"population": {"stage31": {"pass": 40, "fail": 20}, "pipe": {"pass": 300, "abstain": 100}},
              "weights": {"stage31/pass": {"weight": 20.0}, "stage31/fail": {"weight": 10.0},
                          "pipe/pass": {"weight": 300.0}, "pipe/abstain": {"weight": 100.0}}}
    rows = (_rows("i1", True) + _rows("i2", False, q1_r2="yes", r3="no") + _rows("i3", True)
            + _rows("i4", False) + _rows("p1", True) + _rows("p2", True))
    return rows, key, sample


def test_analyse_end_to_end(study):
    rows, key, sample = study
    table, summary = analyse(rows, key, QUESTIONS, sample)
    by_id = {r["item_id"]: r for r in table}
    assert by_id["i2"]["T1"] is False and by_id["i2"]["adjudicated"] == ["Q1.main"]
    assert summary["adjudicated_cells"] == 1 and summary["no_consensus_cells"] == 0
    v3 = summary["verify_v3"]
    assert v3["agreement_T1"]["n"] == 4 and v3["agreement_T1"]["agreement"] == 0.5
    # precision: pass stratum 1/2 OK; recall: 40*0.5 / (40*0.5 + 20*0.5) = 2/3
    assert v3["rates_T1"]["precision"] == 0.5
    assert v3["rates_T1"]["recall"] == pytest.approx(2 / 3)
    assert summary["pipe_V"]["T1_by_V"]["abstain"]["ok"] == 1
    assert summary["kappa_r1_r2"]["Q1"]["n"] == 6
    assert "not human raters" in summary["raters"]


def test_unknown_answer_or_item_is_rejected(study):
    rows, key, sample = study
    bad = [dict(rows[0], answer="maybe")] + rows[1:]
    with pytest.raises(RatingsError, match="not allowed"):
        analyse(bad, key, QUESTIONS, sample)
    with pytest.raises(RatingsError, match="unknown item"):
        analyse(rows + [dict(rows[0], item_id="zz")], key, QUESTIONS, sample)
    with pytest.raises(RatingsError, match="not applicable"):
        analyse(rows + [dict(rows[0], question="Q4", sub_item="safe", answer="safe")], key,
                QUESTIONS, sample)


def test_items_without_ratings_are_an_error(study):
    rows, key, sample = study
    with pytest.raises(RatingsError, match="missing answers"):
        analyse([r for r in rows if r["item_id"] != "p2"], key, QUESTIONS, sample)


def test_a_sub_item_skipped_by_both_raters_is_an_error(study):
    rows, key, sample = study
    rows = [r for r in rows if not (r["item_id"] == "i1" and r["sub_item"] == "other")]
    with pytest.raises(RatingsError, match="i1 Q3.other R1"):
        analyse(rows, key, QUESTIONS, sample)


def test_weighting_across_two_pass_strata(study):
    rows, key, sample = study
    key["items"]["i5"] = {"unit": _unit("u5", "site", "pass", "pass"),
                          "applicable_questions": ["Q1", "Q2", "Q3"]}
    key["order"].append("i5")
    sample["population"]["site"] = {"pass": 20}
    sample["weights"]["site/pass"] = {"weight": 20.0}
    _, summary = analyse(rows + _rows("i5", True), key, QUESTIONS, sample)
    rates = summary["verify_v3"]["rates_T1"]
    # precision = (40*0.5 + 20*1) / 60; recall = 40 / (40 + 20*0.5)
    assert rates["precision"] == pytest.approx(40 / 60)
    assert rates["recall"] == pytest.approx(40 / 50)
    assert rates["precision_ci"][0] <= rates["precision"] <= rates["precision_ci"][1]
    assert rates["unlabelled_strata"] == []


def test_bootstrap_does_not_depend_on_the_hash_seed(study, tmp_path):
    rows, key, sample = study
    (tmp_path / "in.json").write_text(json.dumps({"rows": rows, "key": key, "sample": sample}))
    code = ("import json,sys; from analysis.blind_review import analyse; from tests.test_blind_review "
            "import QUESTIONS; d=json.load(open(sys.argv[1])); "
            "print(json.dumps(analyse(d['rows'], d['key'], QUESTIONS, d['sample'])[1]['verify_v3']))")
    outs = {subprocess.run([sys.executable, "-c", code, str(tmp_path / "in.json")],
                           env={**os.environ, "PYTHONHASHSEED": str(h)}, capture_output=True,
                           text=True, check=True, cwd=Path(__file__).resolve().parents[1]).stdout
            for h in (1, 2, 3)}
    assert len(outs) == 1


def test_csv_round_trip(tmp_path, study):
    rows, key, sample = study
    path = tmp_path / "long.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["item_id", "rater", "question", "sub_item", "answer",
                                          "confidence", "frames", "reason"])
        w.writeheader()
        w.writerows(rows)
    assert len(read_long(path)) == len(rows)
    table, _ = analyse(read_long(path), key, QUESTIONS, sample)
    write_items_csv(table, tmp_path / "items.csv")
    assert (tmp_path / "items.csv").read_text().splitlines()[0].startswith("item_id,family")


def test_a_stratum_with_members_but_no_sampled_item_makes_recall_unknown(study):
    rows, key, sample = study
    for item in ("i3", "i4"):  # stage31/fail keeps its 20 members but loses every sampled item
        del key["items"][item]
        key["order"].remove(item)
    rows = [r for r in rows if r["item_id"] not in ("i3", "i4")]
    _, summary = analyse(rows, key, QUESTIONS, sample)
    rates = summary["verify_v3"]["rates_T1"]
    assert rates["recall"] is None and rates["precision"] == 0.5
    assert rates["unlabelled_strata"] == ["stage31/fail"]
