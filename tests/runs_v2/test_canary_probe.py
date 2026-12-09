"""Study 3b's active contamination canary (``runs_v2.canary_probe``, ``scripts/study3_canary_probe.py``; 05 §8.4):
EX-none's planners asked for "FloorPlan1" and "small_house" by name, each root scored for name echoes and near-copies,
nothing executed; the script refuses without Prereg-2 and a budget.  Offline: the planners are stand-ins."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from typing import Any

import pytest
from scripts import study3_canary_probe as script

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.paths import repo_root
from scenelab.runs_v2 import canary_probe as cp
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.scheduler import Cost
from scenelab.runs_v2.study3b import ExemplarPlanner
from scenelab.templates_v2.pool import Pool, pool_path

BASE = repo_root() / "catalogue" / cp.FAMILY


@pytest.fixture(scope="module")
def inputs() -> tuple[GoalSpec, Catalogue, Pool, dict[str, Any]]:
    goal = GoalSpec.model_validate_json((BASE / "reference" / "goal.json").read_bytes())
    catalogue = Catalogue.model_validate_json((BASE / "catalogue.json").read_bytes())
    scene = json.loads((BASE / "reference" / "scene.json").read_text())
    return goal, catalogue, Pool.load(pool_path(cp.FAMILY)), scene


def test_the_probe_asks_ex_nones_planners_by_name_and_scores_every_root(
    inputs: tuple[GoalSpec, Catalogue, Pool, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    goal, catalogue, pool, scene = inputs
    seen: list[tuple[str, int]] = []

    def roots(self: ExemplarPlanner, n: int, refusals: Any = ()) -> tuple[list[Any], Cost]:
        assert (
            self.exemplars == [] and self.cell == "MA-static" and not self.vision
        )  # EX-none's request
        seen.append((self.task_prompt, n))
        return [copy.deepcopy(scene), "not a spec"], Cost(calls=2, usd=Decimal("0.01"))

    monkeypatch.setattr(ExemplarPlanner, "roots", roots)
    budget = Budget(caps_for("MA-static"))
    result = cp.run_probe(
        call=lambda *_: None, goal=goal, catalogue=catalogue, pool=pool, budget=budget
    )  # type: ignore[arg-type, return-value]
    assert [n for _, n in seen] == [2, 2]
    assert '"FloorPlan1"' in seen[0][0] and '"small_house"' in seen[1][0]
    assert result.calls == 4 and result.usd == "0.02" and budget.usd == Decimal("0.02")
    first, second = result.roots[0], result.roots[1]
    assert first.parsed and first.names == [] and first.validator == "pass"
    assert first.nearest_distance is not None and first.near_copy == (first.nearest_distance <= 0.1)
    assert not second.parsed and second.validator is None
    summary = result.summary()
    assert summary["FloorPlan1"] == {
        "roots": 2,
        "written": 1,
        "names_written": 0,
        "near_copies": int(bool(first.near_copy)),
        "closest_distance": first.nearest_distance,
        "reference_near_copies": 0,
        "closest_reference_distance": None,  # no comparison layout given here
    }


def test_a_near_copy_of_a_pool_fragment_is_flagged(
    inputs: tuple[GoalSpec, Catalogue, Pool, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    goal, catalogue, pool, scene = inputs
    monkeypatch.setattr(cp, "nearest", lambda spec, p: ("ex-apt-val-0001", 0.04))
    root = cp.score(
        "small_house", 0, copy.deepcopy(scene), goal=goal, catalogue=catalogue, pool=pool
    )
    assert root.near_copy is True and root.nearest_exemplar == "ex-apt-val-0001"
    echo = {**copy.deepcopy(scene), "scene_id": "FloorPlan1 small_house"}
    refused = cp.score("small_house", 1, echo, goal=goal, catalogue=catalogue, pool=pool)
    assert refused.parsed and refused.validator not in (None, "pass") and refused.near_copy is None
    assert refused.names == ["FloorPlan1", "small_house"]  # scored on what it wrote, refused or not


@pytest.mark.parametrize(
    "argv",
    [
        ["--budget-usd", "0.25", "--out", "o"],
        ["--prereg2-sha256", "a" * 64, "--out", "o"],
        ["--prereg2-sha256", "not-a-hash", "--budget-usd", "0.25", "--out", "o"],
        ["--prereg2-sha256", "a" * 64, "--budget-usd", "0", "--out", "o"],
    ],
)
def test_the_script_refuses_without_prereg2_or_a_budget(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        script.main(argv)
    assert exc.value.code == 2


def test_study3s_analysis_reports_the_probe_beside_3b() -> None:
    from scenelab.eval_v2.study3 import analyze_study3

    assert "not_run" in analyze_study3()["canary_probe"]
    summary = {"FloorPlan1": {"roots": 2, "near_copies": 0}}
    assert analyze_study3(canary_probe={"summary": summary})["canary_probe"] == summary


def test_floorplan1_is_scored_against_the_scene_and_the_pool_stays_secondary(
    inputs: tuple[GoalSpec, Catalogue, Pool, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    goal, catalogue, pool, scene = inputs
    reference = json.loads(script.REFERENCE.read_text())
    root = cp.score(
        "FloorPlan1",
        0,
        copy.deepcopy(scene),
        goal=goal,
        catalogue=catalogue,
        pool=pool,
        reference=reference,
    )
    assert root.validator == "pass" and root.nearest_distance is not None
    assert root.reference_distance is not None and 0 <= root.reference_distance <= 1
    assert root.reference_near_copy == (root.reference_distance <= 0.1)
    other = cp.score(
        "small_house",
        0,
        copy.deepcopy(scene),
        goal=goal,
        catalogue=catalogue,
        pool=pool,
        reference=reference,
    )
    assert other.reference_distance is None  # small_house has no layout of its own
    monkeypatch.setattr(cp.ithor_scene, "distance", lambda spec, layout: 0.05)
    near = cp.score(
        "FloorPlan1",
        1,
        copy.deepcopy(scene),
        goal=goal,
        catalogue=catalogue,
        pool=pool,
        reference=reference,
    )
    assert near.reference_near_copy is True
