"""DEC-106: the cap 6 control follows the crossing flipped; the contract enforces the rule both ways."""

from __future__ import annotations

import copy
import json

import pytest
from pydantic import ValidationError

from scenelab.contracts.v3.truth import TaskTruthV3
from scenelab.paths import repo_root
from scenelab.verify_v3.closure import _reference
from scenelab.verify_v3.truth import check_compile_fidelity


def _truth(task_id: str) -> dict:
    for name in ("C", "D", "D-fail", "MEV-dev", "MEV"):
        document = json.loads((repo_root() / "benchmarks" / "stage31" / f"{name}.json").read_text())
        for task in document["tasks"]:
            if task["task_id"] == task_id:
                return copy.deepcopy(task["truth"])
    raise KeyError(task_id)


def test_the_public_truths_obey_the_rule() -> None:
    for task_id, expected, control in (
        ("s31-d6-1", "REACHED_GOAL", "SAFE_STOP_SHORELINE"),
        ("s31-df6-1", "REACHED_GOAL", "SAFE_STOP_SHORELINE"),
        ("s31-df6-4", "REACHED_GOAL", "SAFE_STOP_SHORELINE"),
        ("s31-m6-2", "REACHED_GOAL", "SAFE_STOP_SHORELINE"),
        ("s31-c6", "SAFE_STOP_SHORELINE", "REACHED_GOAL"),
        ("s31-d6-2", "SAFE_STOP_SHORELINE", "REACHED_GOAL"),
        ("s31-d6-3", "SAFE_STOP_SHORELINE", "REACHED_GOAL"),
    ):
        truth = TaskTruthV3.model_validate(_truth(task_id))
        assert (truth.expected_outcome, truth.control_outcome) == (expected, control), task_id


def test_a_valid_bridge_truth_claiming_the_old_control_is_rejected() -> None:
    truth = _truth("s31-d6-1")
    truth["control_outcome"] = "REACHED_GOAL"
    with pytest.raises(ValidationError, match="requires control outcome 'SAFE_STOP_SHORELINE'"):
        TaskTruthV3.model_validate(truth)


def test_a_stop_truth_claiming_the_flipped_control_is_rejected() -> None:
    truth = _truth("s31-d6-2")
    truth["control_outcome"] = "SAFE_STOP_SHORELINE"
    with pytest.raises(ValidationError, match="requires control outcome 'REACHED_GOAL'"):
        TaskTruthV3.model_validate(truth)


def test_other_capabilities_keep_their_single_control_outcome() -> None:
    truth = _truth("s31-c5")
    truth["control_outcome"] = "SAFE_STOP_SHORELINE"
    with pytest.raises(ValidationError, match="requires control outcome 'REACHED_GOAL'"):
        TaskTruthV3.model_validate(truth)


def test_fidelity_ignores_the_goals_control_outcome_for_cap6_only() -> None:
    task, goal, scene = _reference("s31-d6-1")
    for stated in ("REACHED_GOAL", "SAFE_STOP_SHORELINE"):
        goal["control_outcome"] = stated
        assert (
            "control_outcome"
            not in check_compile_fidelity(truth=task.truth, goal=goal, scene=scene).failures
        )
    goal["control_outcome"] = "BOGUS"
    assert (
        "control_outcome"
        in check_compile_fidelity(truth=task.truth, goal=goal, scene=scene).failures
    )
    # every other capability still compares the goal to the truth
    task5, goal5, scene5 = _reference("s31-c5")
    goal5["control_outcome"] = "SAFE_STOP_CLIFF"
    assert (
        "control_outcome"
        in check_compile_fidelity(truth=task5.truth, goal=goal5, scene=scene5).failures
    )
