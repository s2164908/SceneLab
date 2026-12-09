"""Verifier-only TaskTruthV3 obligation checks.

The compiler, planner and Unity never see the truth record.  This module compares the compiled
GoalSpecV3 that was actually sent to the worker with the required elements in TaskTruthV3.  A
field-wise compile majority may preserve the *shape* of a goal while silently dropping a hazard,
material pair or interaction; only this check can catch that.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CompileFidelity:
    passed: bool
    checked: tuple[str, ...]
    failures: tuple[str, ...]


def _pointer_tokens(pointer: str) -> tuple[str, ...]:
    if pointer == "":
        return ()
    if not pointer.startswith("/"):
        raise ValueError(f"not a JSON pointer: {pointer!r}")
    return tuple(token.replace("~1", "/").replace("~0", "~") for token in pointer[1:].split("/"))


def resolve_pointer(document: Any, pointer: str) -> tuple[bool, Any]:
    """Resolve an RFC 6901 pointer without treating missing keys and null values alike."""
    current = document
    try:
        for token in _pointer_tokens(pointer):
            if isinstance(current, Mapping):
                if token not in current:
                    return False, None
                current = current[token]
            elif isinstance(current, Sequence) and not isinstance(current, (str, bytes, bytearray)):
                if "=" in token:
                    # `key=value` selects the first list item whose `key` equals `value`; it makes
                    # a pointer independent of the order a planner happens to list bodies or hazards.
                    key, _, wanted = token.partition("=")
                    matches = [
                        item
                        for item in current
                        if isinstance(item, Mapping) and str(item.get(key)) == wanted
                    ]
                    if not matches:
                        return False, None
                    current = matches[0]
                    continue
                index = int(token)
                if index < 0:
                    return False, None
                current = current[index]
            else:
                return False, None
    except (IndexError, KeyError, TypeError, ValueError):
        return False, None
    return True, current


def _same_value(actual: Any, expected: Any, tolerance: float | None) -> bool:
    if isinstance(actual, bool) or isinstance(expected, bool):
        return actual is expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if not (math.isfinite(float(actual)) and math.isfinite(float(expected))):
            return False
        return abs(float(actual) - float(expected)) <= (tolerance or 0.0)
    if (
        isinstance(actual, Mapping)
        and isinstance(expected, Sequence)
        and not isinstance(expected, (str, bytes, bytearray))
    ):
        # A material pair is a set of keys in the SceneSpecV3 material table.
        return all(isinstance(item, str) and item in actual for item in expected)
    return actual == expected


def _required_elements(truth: Mapping[str, Any]) -> tuple[Mapping[str, Any], ...]:
    raw = truth.get("required_elements") or ()
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes, bytearray)):
        raise ValueError("TaskTruthV3.required_elements must be a list")
    if any(not isinstance(item, Mapping) for item in raw):
        raise ValueError("TaskTruthV3.required_elements must contain objects only")
    return tuple(raw)


def check_compile_fidelity(
    *,
    truth: Mapping[str, Any],
    goal: Mapping[str, Any] | None,
    scene: Mapping[str, Any],
) -> CompileFidelity:
    """Check all truth obligations that the verifier can recompute from goal and scene bytes."""
    failures: list[str] = []
    checked: list[str] = []

    def require(element_id: str, condition: bool) -> None:
        checked.append(element_id)
        if not condition:
            failures.append(element_id)

    for index, item in enumerate(_required_elements(truth)):
        element_id = str(item.get("element_id") or f"required_element_{index}")
        pointer = item.get("pointer")
        if not isinstance(pointer, str):
            require(f"{element_id}:pointer", False)
            continue
        tolerance = item.get("tolerance")
        tolerance_value = (
            float(tolerance)
            if isinstance(tolerance, (int, float)) and not isinstance(tolerance, bool)
            else None
        )
        found, actual = resolve_pointer(goal, pointer) if goal is not None else (False, None)
        if not found:
            found, actual = resolve_pointer(scene, pointer)
        if item.get("absent") is True:
            # The prompt says the element is not there (no bridge, no obstruction): a compile that
            # adds it is as wrong as one that drops a required hazard.
            require(element_id, not found)
            continue
        require(element_id, found and _same_value(actual, item.get("value"), tolerance_value))

    expected_goal_hash = truth.get("goal_sha256")
    candidate_goal_hash = scene.get("goal_sha256")
    if isinstance(expected_goal_hash, str):
        require(
            "goal_sha256",
            isinstance(candidate_goal_hash, str) and candidate_goal_hash == expected_goal_hash,
        )

    if goal is not None:
        if truth.get("task_id") is not None:
            require("goal_id", goal.get("goal_id") == truth.get("task_id"))
        if truth.get("capability") is not None:
            require("capability", goal.get("capability") == truth.get("capability"))
        require("expected_outcome", goal.get("expected_outcome") == truth.get("expected_outcome"))
        truth_control = truth.get("control_outcome")
        if truth_control is not None:
            if truth.get("capability") == 6:
                # DEC-106: the cap 6 truth fixes the control outcome (flipped crossing) and the verifier
                # recomputes the control from its bytes; the compiled goal may state either value.
                require(
                    "control_outcome",
                    goal.get("control_outcome") in {"REACHED_GOAL", "SAFE_STOP_SHORELINE"},
                )
            else:
                require("control_outcome", goal.get("control_outcome") == truth_control)
        expected_prompt = truth.get("prompt_sha256")
        if isinstance(expected_prompt, str):
            require("prompt_sha256", goal.get("prompt_sha256") == expected_prompt)
        protected = truth.get("protected_actor_ids")
        if isinstance(protected, Sequence) and not isinstance(protected, (str, bytes, bytearray)):
            require(
                "protected_actor_ids",
                set(goal.get("protected_actor_ids") or ()) == set(protected),
            )
        expected_outcomes = truth.get("hazard_outcomes")
        if isinstance(expected_outcomes, Sequence) and not isinstance(
            expected_outcomes, (str, bytes, bytearray)
        ):
            require(
                "expected_outcome_member",
                goal.get("expected_outcome") in expected_outcomes,
            )
        object_target = truth.get("object_target")
        if isinstance(object_target, Mapping):
            object_id = object_target.get("object_id")
            target_id = object_target.get("target_id")
            relation = object_target.get("relation")
            interactions = goal.get("interactions") or ()
            require(
                "object_target",
                isinstance(interactions, Sequence)
                and any(
                    isinstance(row, Mapping)
                    and row.get("object_id") == object_id
                    and row.get("target_id") == target_id
                    and row.get("relation") == relation
                    for row in interactions
                ),
            )
            targets = goal.get("targets") or ()
            require(
                "target_relation",
                isinstance(targets, Sequence)
                and any(
                    isinstance(row, Mapping)
                    and row.get("target_id") == target_id
                    and row.get("relation") == relation
                    for row in targets
                ),
            )

    if truth.get("task_id") is not None:
        require("scene_goal_task", scene.get("task_id") == truth.get("task_id"))
    if "capability" in scene and truth.get("capability") is not None:
        require("scene_goal_capability", scene.get("capability") == truth.get("capability"))
    if goal is not None:
        if goal.get("goal_id") is not None:
            require("goal_scene_task", scene.get("task_id") == goal.get("goal_id"))
        if "capability" in scene:
            require("goal_scene_capability", scene.get("capability") == goal.get("capability"))

    return CompileFidelity(
        passed=not failures,
        checked=tuple(checked),
        failures=tuple(failures),
    )


__all__ = ["CompileFidelity", "check_compile_fidelity", "resolve_pointer"]
