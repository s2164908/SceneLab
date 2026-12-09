"""The evolution step sees a goal-obligation refusal as feedback and repairs it before any run."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.core import (
    Candidate,
    Execution,
    ModelRefusal,
    PlanError,
    Task,
    Verification,
)
from scenelab.stage31.plan import SceneEvolver, ScenePlanner
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set


def test_the_evolver_is_told_which_goal_value_it_moved_and_repairs_it() -> None:
    entry = next(
        e
        for e in load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json").tasks
        if e.capability == 1
    )
    task: Task = entry.to_task()
    built = build_reference(task)
    goal, parent_scene = built["goal"], built["scene"]

    tangled = copy.deepcopy(parent_scene)
    for row in (*tangled["actors"], *tangled["bodies"]):
        if row.get("actor_id") == "pvc_ball_v1" or row.get("body_id") == "pvc_ball_v1":
            row["pose"]["position"]["y"] = 1.2525
    replies = [json.dumps(tangled), json.dumps(parent_scene)]
    seen: list[Any] = []

    def call(role_call: Any) -> tuple[str, Cost]:
        seen.append(role_call)
        return replies[len(seen) - 1], Cost(calls=1)

    parent = Candidate(candidate_id="cand-parent", scene=parent_scene)
    failed = Execution(
        candidate_id=parent.candidate_id,
        seed=11,
        purpose="hazard",
        verification=Verification(
            predicates={"rebound_apex_in_band": False}, compile_fidelity=True
        ),
        worker_seconds=1.0,
        evidence_dir="/unused",
    )
    out = SceneEvolver(call=call).evolve(task, goal, parent, failed)

    assert len(seen) == 2  # the refused reply cost one repair turn, not a Unity run
    feedback = json.dumps([b for b in seen[1].blocks])
    assert "GoalObligationError" in feedback
    assert "dropped from 1.202 m" in feedback and "goal states 1.0 m" in feedback
    assert out.candidate.scene["bodies"][0]["pose"]["position"]["y"] != 1.2525


# ---- the calls of a plan that never became a candidate travel with its error -------------------


def _c1() -> tuple[Task, dict, dict]:
    entry = next(
        e
        for e in load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json").tasks
        if e.capability == 1
    )
    task: Task = entry.to_task()
    built = build_reference(task)
    return task, built["goal"], built["scene"]


def _provider(replies: list[str]):
    seen: list[Any] = []

    def call(role_call: Any) -> tuple[str, Cost]:
        seen.append(role_call)
        return replies[len(seen) - 1], Cost(calls=1, usd=Decimal("0.01"))

    return call, seen


def test_a_planner_reply_invalid_twice_carries_both_calls_cost() -> None:
    task, goal, _scene = _c1()
    call, seen = _provider(["{}", '{"scene_id": "x"}'])
    with pytest.raises(PlanError, match="invalid twice") as caught:
        ScenePlanner(call=call).plan(task, goal)
    assert len(seen) == 2
    assert caught.value.cost is not None
    assert caught.value.cost.calls == 2 and caught.value.cost.usd == Decimal("0.02")


def test_a_planner_refusal_after_a_repair_turn_carries_the_calls_made() -> None:
    task, goal, _scene = _c1()
    call, seen = _provider(["{}", ""])
    with pytest.raises(ModelRefusal) as caught:
        ScenePlanner(call=call).plan(task, goal)
    assert len(seen) == 2
    cost = getattr(caught.value, "cost", None)
    assert cost is not None and cost.calls == 2 and cost.usd == Decimal("0.02")


def test_a_valid_planner_reply_still_returns_its_cost_in_the_output() -> None:
    task, goal, scene = _c1()
    call, _seen = _provider([json.dumps(scene)])
    out = ScenePlanner(call=call).plan(task, goal)
    assert out.cost.calls == 1 and out.cost.usd == Decimal("0.01")
