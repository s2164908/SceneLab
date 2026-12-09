"""A scene may not move a value the goal states (the guard the evolution step is held to)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from scenelab.contracts.v3.obligations import GoalObligationError
from scenelab.contracts.v3.validate import validate_root
from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set

_TASKS = {
    entry.capability: entry
    for entry in load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json").tasks
}


def _reference(capability: int) -> tuple[dict[str, Any], dict[str, Any]]:
    built = build_reference(_TASKS[capability].to_task())
    return copy.deepcopy(built["scene"]), copy.deepcopy(built["goal"])


def _body(scene: dict[str, Any], body_id: str) -> dict[str, Any]:
    return next(b for b in scene["bodies"] if b["body_id"] == body_id)


def test_every_canonical_reference_keeps_its_goal() -> None:
    for capability in range(1, 10):
        scene, goal = _reference(capability)
        validate_root(scene, goal=goal, enforce_goal_obligations=True)


def _drop_height(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    _body(scene, "pvc_ball_v1")["pose"]["position"]["y"] = 1.2525  # the pilot's tangled repair


def _hurdle(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    scene["hazards"][0]["height_m"] = 0.30


def _cliff(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    scene["hazards"][0]["edge_start"]["z"] = 12.0


def _speed(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    next(a for a in scene["actors"] if a["actor_id"] == "car")["capability"]["max_speed_m_s"] = 6.0


def _path(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    scene["hazards"][0]["path"][1]["x"] = -1.5


def _mover_start(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    next(a for a in scene["actors"] if a["actor_id"] == "pedestrian")["pose"]["position"]["x"] = 2.0


def _object_mass(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    _body(scene, "pick_box")["mass_kg"] = 1.4


def _already_placed(scene: dict[str, Any], goal: dict[str, Any]) -> None:
    table = _body(scene, "counter")["pose"]["position"]  # the goal places it on the counter
    _body(scene, "pick_box")["pose"]["position"].update(x=table["x"], z=table["z"])


@pytest.mark.parametrize(
    ("capability", "edit", "fragment"),
    [
        (1, _drop_height, "dropped from"),
        (3, _hurdle, "height_m"),
        (5, _cliff, "edge_start"),
        (8, _speed, "max_speed_m_s"),
        (8, _path, "path"),
        (8, _mover_start, "declared path"),
        (2, _object_mass, "mass_kg"),
        (2, _already_placed, "already starts on"),
    ],
)
def test_a_moved_goal_value_is_refused_with_the_difference_named(
    capability: int, edit: Any, fragment: str
) -> None:
    scene, goal = _reference(capability)
    edit(scene, goal)
    with pytest.raises(GoalObligationError) as caught:
        validate_root(scene, goal=goal, enforce_goal_obligations=True)
    assert fragment in str(caught.value.problems)
    assert "GOAL_OBLIGATION_VIOLATED" in str(caught.value.field_errors[0].code)


def test_a_change_inside_the_tolerance_is_allowed() -> None:
    scene, goal = _reference(3)
    scene["hazards"][0]["height_m"] += 0.005
    validate_root(scene, goal=goal, enforce_goal_obligations=True)


def test_only_a_stated_value_is_bound() -> None:
    scene, goal = _reference(8)
    _body(scene, "car")["mass_kg"] = 1400.0  # not a goal value
    validate_root(scene, goal=goal, enforce_goal_obligations=True)


def test_a_seeded_failing_root_is_executed_as_is_but_a_model_output_is_refused() -> None:
    """The scope rule: the guard binds planner and evolution output, never the frozen seeded root."""
    from scenelab.stage31.contracts import validate_scene_with_grammar
    from scenelab.stage31.core import Task
    from scenelab.stage31.loop import _seeded_root

    scene, goal = _reference(3)
    scene["hazards"][0]["height_m"] = 0.30  # a seeded defect: the hurdle is not the stated 0.25 m
    base = _TASKS[3].to_task()
    task = Task(
        task_id=base.task_id,
        capability=3,
        task_kind="D",
        prompt=base.prompt,
        truth=base.truth,
        expected_outcome=base.expected_outcome,
        failing_candidate={"scene": scene},
    )
    # the seeded path: no validation against the goal, the scene reaches execution unchanged
    root = _seeded_root(task, goal).candidate
    assert root.scene["hazards"][0]["height_m"] == 0.30
    validate_root(scene, goal=goal)  # the default does not bind it either
    # the model path: the same scene as a planner or evolution reply is refused
    with pytest.raises(GoalObligationError):
        validate_scene_with_grammar(scene, goal)
