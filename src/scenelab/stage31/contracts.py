"""Lazy adapters for the Stage 3.1 Pydantic contracts.

Contract discovery is intentionally explicit.  The orchestration modules can be exercised before a
live provider or Unity exists, while production paths are refused if the expected V3 classes are
missing.  No stage31 command silently falls back to a v2 GoalSpec or SceneSpec.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from typing import Any, Protocol

from scenelab.stage31.core import jsonable


class ContractUnavailable(RuntimeError):
    """The frozen V3 contract module is not installed."""


class GoalContract(Protocol):
    @classmethod
    def model_validate(cls, value: Any) -> Any: ...


def _load(symbols: tuple[tuple[str, str], ...]) -> Any:
    failures: list[str] = []
    for module_name, class_name in symbols:
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            failures.append(f"{module_name}: {exc}")
            continue
        cls = getattr(module, class_name, None)
        if cls is not None:
            return cls
        failures.append(f"{module_name}: no {class_name}")
    raise ContractUnavailable("; ".join(failures))


def goal_model() -> Any:
    return _load(
        (
            ("scenelab.contracts.v3.goal", "GoalSpecV3"),
            ("scenelab.contracts.v3.goal", "GoalSpec"),
        )
    )


def scene_model() -> Any:
    return _load(
        (
            ("scenelab.contracts.v3.scene", "SceneSpecV3"),
            ("scenelab.contracts.v3.scene", "SceneSpec"),
        )
    )


def truth_model() -> Any:
    return _load(
        (
            ("scenelab.contracts.v3.truth", "TaskTruthV3"),
            ("scenelab.contracts.v3.truth", "TaskTruth"),
        )
    )


def _validated(model: Any, value: Mapping[str, Any], label: str) -> Mapping[str, Any]:
    try:
        return jsonable(model.model_validate(value))
    except Exception as exc:
        raise ValueError(f"{label} failed V3 validation: {exc}") from exc


def validate_goal(value: Mapping[str, Any]) -> Mapping[str, Any]:
    return _validated(goal_model(), value, "GoalSpecV3")


def validate_scene(value: Mapping[str, Any]) -> Mapping[str, Any]:
    return _validated(scene_model(), value, "SceneSpecV3")


def validate_truth(value: Mapping[str, Any]) -> Mapping[str, Any]:
    return _validated(truth_model(), value, "TaskTruthV3")


def validate_goal_with_grammar(value: Mapping[str, Any]) -> Mapping[str, Any]:
    """Structural validation followed by the frozen capability grammar and safety envelope."""
    goal = validate_goal(value)
    grammar = importlib.import_module("scenelab.contracts.v3.grammar")
    check = getattr(grammar, "validate_goal", None)
    if callable(check):
        check(goal)
    return goal


def validate_scene_with_grammar(
    value: Mapping[str, Any], goal: Mapping[str, Any] | None = None
) -> Mapping[str, Any]:
    scene = validate_scene(value)
    validate = importlib.import_module("scenelab.contracts.v3.validate")
    check = getattr(validate, "validate_root", None)
    if callable(check):
        result = check(scene, goal=goal, enforce_goal_obligations=goal is not None)
        if hasattr(result, "model_dump"):
            return jsonable(result)
    return scene


__all__ = [
    "ContractUnavailable",
    "validate_goal",
    "validate_goal_with_grammar",
    "validate_scene",
    "validate_scene_with_grammar",
    "validate_truth",
]
