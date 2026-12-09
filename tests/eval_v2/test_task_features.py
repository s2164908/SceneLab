"""The task features, the easy-block rule (H-C) and H-K's moderator: PROPOSED, operator decision at G3 (gap 6)
(``eval_v2.task_features``, ``scripts/task_features.py``, ``secondary.h_c`` and ``h_k``)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.goal import GoalSpec
from scenelab.eval_v2.task_features import RULE_STATUS, features, rule, task_features
from scenelab.runs_v2.record import RunRecordV2
from tests.contracts_v2.conftest import load
from tests.eval_v2.test_analyze import G
from tests.eval_v2.test_sensitivities import analysis
from tests.eval_v2.test_threshold_sensitivity import _run, campaign
from tests.runs_v2.test_record import edit

APARTMENT = load("goals/apartment_canonical.json")


def goal(**change: Any) -> GoalSpec:
    """The apartment GoalSpec with ``hard_constraints`` and ``obligations`` extended."""
    doc = json.loads(json.dumps(APARTMENT))
    doc["hard_constraints"] += change.get("entities", [])
    for ob in doc["obligations"]:
        if ob["id"] == "OB-MOVE":
            ob["subject_ids"] += change.get("movers", [])
    doc["obligations"] += change.get("obligations", [])
    return GoalSpec.model_validate(doc)


def entity(eid: str, collection: str) -> dict[str, Any]:
    return {"kind": "required_entity", "id": eid, "collection": collection}


def test_the_axes_come_from_the_frozen_goalspec_and_three_lowest_bins_make_a_block_easy() -> None:
    base = features(goal())
    assert (
        base["movers"] == 1 and base["shadow_requirement"] is True
    )  # the apartment needs a shadow
    assert base["lowest_bin"] == {
        "movers": True,
        "objects": True,
        "shadow_requirement": False,
        "curb_or_ramp": True,
    }
    assert base["easy"] is True  # three of four
    many = [entity(f"obj_{i:02d}", "objects") for i in range(14)]
    hard = features(goal(entities=[*many, entity("ramp_1", "features")]))
    assert hard["objects"] >= 14 and hard["curb_or_ramp"] == ["ramp_1"] and hard["easy"] is False
    thresholds = features(
        goal(entities=[entity("thr_kitchen", "features"), entity("step_2", "features")])
    )
    assert thresholds["curb_or_ramp"] == [] and thresholds["features_unclassified"] == ["step_2"]
    assert features(goal(movers=["mover_b"]))["lowest_bin"]["movers"] is False


def test_the_rule_is_marked_proposed_and_hashed() -> None:
    r = rule()
    assert r["status"] == RULE_STATUS == "PROPOSED, operator decision at G3 (gap 6)"
    assert len(r["sha256"]) == 64 and r["h_k_threshold"] == 0.45 and r["easy_axes"] == 3
    out = task_features({"g-1": (goal(), "apartment_v1", "jackal")})
    assert out["rule"] == r and out["tasks"]["g-1"]["family"] == "apartment_v1"


def test_the_script_writes_the_features_of_the_track_g_tasks(tmp_path: Path) -> None:
    import runpy
    import sys

    tasks = {
        "schema_version": "1.0",
        "tasks": [
            {
                "task_id": "g-apt",
                "track": "G",
                "family": "apartment_v1",
                "robot": "jackal",
                "goal": "fixtures/v2/goals/apartment_canonical.json",
                "catalogue": "fixtures/v2/catalogues/apartment_dev.json",
                "prompt": "p",
            },
            {
                "task_id": "g-dev",
                "track": "G",
                "family": "apartment_v1",
                "robot": "jackal",
                "dev": True,
                "goal": "fixtures/v2/goals/apartment_canonical.json",
                "catalogue": "fixtures/v2/catalogues/apartment_dev.json",
                "prompt": "p",
            },
        ],
    }
    (tmp_path / "tasks.json").write_text(json.dumps(tasks), encoding="utf-8")
    script = str(Path(__file__).resolve().parents[2] / "scripts" / "task_features.py")
    sys.argv = [
        script,
        "--task-set",
        str(tmp_path / "tasks.json"),
        "--out",
        str(tmp_path / "f.json"),
    ]
    with pytest.raises(SystemExit) as done:
        runpy.run_path(script, run_name="__main__")
    assert done.value.code == 0
    out = json.loads((tmp_path / "f.json").read_text(encoding="utf-8"))
    assert set(out["tasks"]) == {"g-apt"}  # dev tasks never enter the reported tables


def _features(easy: set[str], strata: dict[str, str]) -> dict[str, Any]:
    return {
        "rule": rule(),
        "tasks": {
            b: {
                "easy": b in easy,
                "family": strata[b].split("/")[0],
                "robot": strata[b].split("/")[1],
            }
            for b in G
        },
    }


def _calls(rec: RunRecordV2, tokens: int) -> RunRecordV2:
    calls = [{"seq": i, "input_tokens": tokens, "output_tokens": 0, "usd": "0"} for i in range(2)]
    return edit(rec, calls=calls)


def test_h_c_reads_cost_ratios_and_the_dvc_difference_on_easy_blocks() -> None:
    strata = {b: "apartment_v1/jackal" for b in G}
    feats = _features({G[0], G[1], G[2]}, strata)
    runs = [
        _calls(r, 300 if r.cell == "MA" else 100) if r.cell in ("MA", "S*-struct") else r
        for r in campaign()
    ]
    out = analysis(runs, task_features=feats)["secondary"]["h_c"]
    assert out["easy_blocks"] == 3 and out["rule_status"].startswith("PROPOSED")
    assert out["ratio_ma_over_s_struct"]["tokens"]["pooled"] == pytest.approx(3.0)
    assert out["ratio_ma_over_s_struct"]["worker_minutes"]["pooled"] == pytest.approx(1.0)
    assert out["delta_dvc_ma_minus_s_struct"]["delta"] == 1.0
    assert out["coordination_tax"] is False  # MA gains on DVC there
    level = [
        _calls(_run("S*-struct", r.task_id, True), 100)
        if r.cell == "S*-struct" and r.task_id in G
        else r
        for r in runs
    ]
    taxed = analysis(level, task_features=feats)["secondary"]["h_c"]
    assert (
        taxed["delta_dvc_ma_minus_s_struct"]["delta"] == 0.0 and taxed["coordination_tax"] is True
    )
    assert "not_run" in analysis(runs)["secondary"]["h_c"]


def test_h_k_splits_ma_minus_s_struct_by_the_first_candidates_rate_per_stratum() -> None:
    strata = {b: ("apartment_v1/jackal" if b in G[:3] else "street_yard_v1/humanoid") for b in G}

    def first_valid(rec: RunRecordV2) -> RunRecordV2:
        doc: dict[str, Any] = rec.model_dump(mode="json")
        next(c for c in doc["candidates"] if c["exec_index"] == 0)["eligible"] = True
        return RunRecordV2.model_validate(doc)

    runs = [
        first_valid(r) if r.cell == "S*-struct" and r.task_id in G[:3] else r for r in campaign()
    ]
    out = analysis(runs, task_features=_features(set(), strata))["secondary"]["h_k"]
    assert out["strata"]["apartment_v1/jackal"]["group"] == "above"
    assert out["strata"]["street_yard_v1/humanoid"]["group"] == "below"
    assert out["ma_minus_s_struct_above"]["n"] == 3 and out["ma_minus_s_struct_below"]["n"] == 3
    assert out["threshold"] == 0.45 and "exploratory" in out["reading"]
    from_specs = analysis(runs)["secondary"][
        "h_k"
    ]  # without the features: the strata from the stored specs
    assert set(from_specs["strata"]) == {"apartment_v1/jackal"}
