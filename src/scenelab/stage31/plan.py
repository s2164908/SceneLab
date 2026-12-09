"""Structured planning and evolution roles for the Stage 3.1 loop.

The model returns a complete SceneSpecV3, validated before it can execute.  Candidate identity is
assigned by deterministic code from the scene hash and lineage, never trusted from the reply.
Memory is inserted after the planner's catalogue block and after evolution's evidence block, as the
plan requires.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.contracts.v3.obligations import GoalObligationError
from scenelab.models.reply_parse import parse_first_object
from scenelab.runs_v2.ma_roles import ModelCall, RoleCall, _text
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.contracts import validate_scene_with_grammar
from scenelab.stage31.core import (
    Candidate,
    Execution,
    ModelRefusal,
    PlanError,
    RoleOutput,
    Task,
    jsonable,
)
from scenelab.stage31.prompts import load_prompt

REPAIR_TURNS: Final = 1
PLACEHOLDER_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": True,
}
type SceneValidator = Callable[..., Mapping[str, Any]]
type CatalogueSource = Mapping[str, Any] | Callable[[Task, Mapping[str, Any]], Mapping[str, Any]]


def resolve_catalogue(
    source: CatalogueSource, task: Task, goal: Mapping[str, Any]
) -> Mapping[str, Any]:
    """A fixed catalogue, or one built from the task and its compiled goal (the scene template)."""
    return source(task, goal) if callable(source) else source


def candidate_id(scene: Mapping[str, Any], parent: Candidate | None = None) -> str:
    prefix = "root" if parent is None else f"{parent.candidate_id}:child"
    return f"cand-{hash_json({'lineage': prefix, 'scene': jsonable(scene)})[:20]}"


def _system(role: str, schema: Mapping[str, Any]) -> tuple[str, str]:
    body, digest = load_prompt(role)
    return (
        body
        + "\nJSON schema of the reply:\n"
        + json.dumps(jsonable(schema), sort_keys=True, separators=(",", ":")),
        digest,
    )


def _call(
    *,
    call: ModelCall,
    role: str,
    task: Task,
    goal: Mapping[str, Any],
    schema: Mapping[str, Any],
    max_output_tokens: int,
    effort: str,
    catalogue: Mapping[str, Any],
    memory_block: str,
    extra: Mapping[str, Any] | None = None,
    feedback: str | None = None,
) -> tuple[str, Cost]:
    system, digest = _system(role, schema)
    blocks = [
        _text({"task_prompt": task.prompt}),
        _text({"goal_spec": jsonable(goal)}),
        _text({"catalogue": jsonable(catalogue)}),
    ]
    if extra is not None:
        blocks.append(_text(extra))
    # The memory block is a separate final context item after the catalogue/evidence block.  With
    # memory off it is the same empty string and produces the same scaffold.
    blocks.append(_text({"memory": memory_block}))
    if feedback is not None:
        blocks.append(_text({"validation_error": feedback}))
    return call(
        RoleCall(
            role=role,
            prompt_sha256=digest,
            system=system,
            blocks=blocks,
            effort=effort,
            max_output_tokens=max_output_tokens,
        )
    )


def _parse_scene(raw: str, validator: SceneValidator, goal: Mapping[str, Any]) -> Mapping[str, Any]:
    if not raw.strip():
        raise ModelRefusal("MODEL_REFUSAL: model returned no structured scene")
    try:
        document = parse_first_object(raw).obj
        document["goal_sha256"] = hash_json(goal)
        return validator(document, goal)
    except (CapabilityRejection, ModelRefusal):
        raise
    except GoalObligationError as exc:
        # the whole list is the feedback: each difference is a value to put back
        raise ValueError(f"GoalObligationError: {str(exc)[:1500]}") from exc
    except Exception as exc:
        raise ValueError(f"{type(exc).__name__}: {str(exc)[:500]}") from exc


@dataclass
class ScenePlanner:
    call: ModelCall
    catalogue: CatalogueSource = field(default_factory=dict)
    validator: SceneValidator = validate_scene_with_grammar
    reply_schema: Mapping[str, Any] = field(default_factory=lambda: dict(PLACEHOLDER_SCHEMA))
    effort: str = "high"
    max_output_tokens: int = 32768

    def plan(self, task: Task, goal: Mapping[str, Any], *, memory_block: str = "") -> RoleOutput:
        costs: list[Cost] = []
        feedback: str | None = None
        for _ in range(REPAIR_TURNS + 1):
            raw, cost = _call(
                call=self.call,
                role="planner",
                task=task,
                goal=goal,
                schema=self.reply_schema,
                max_output_tokens=self.max_output_tokens,
                effort=self.effort,
                catalogue=resolve_catalogue(self.catalogue, task, goal),
                memory_block=memory_block,
                feedback=feedback,
            )
            costs.append(cost)
            try:
                scene = _parse_scene(raw, self.validator, goal)
            except (CapabilityRejection, ModelRefusal) as refusal:
                # the usage of the calls made so far travels with the error (the run cost counts it)
                vars(refusal)["cost"] = _combined(costs)
                raise
            except ValueError as exc:
                feedback = str(exc)
                continue
            return RoleOutput(
                candidate=Candidate(
                    candidate_id=candidate_id(scene),
                    scene=scene,
                    parent_id=None,
                    round=0,
                ),
                cost=_combined(costs),
            )
        raise PlanError(f"planner reply was invalid twice: {feedback}", cost=_combined(costs))


@dataclass
class SceneEvolver:
    call: ModelCall
    catalogue: CatalogueSource = field(default_factory=dict)
    validator: SceneValidator = validate_scene_with_grammar
    reply_schema: Mapping[str, Any] = field(default_factory=lambda: dict(PLACEHOLDER_SCHEMA))
    effort: str = "high"
    max_output_tokens: int = 16384

    def evolve(
        self,
        task: Task,
        goal: Mapping[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        failures = list(execution.verification.failed)
        if execution.verification.safety_violation:
            failures.append(execution.verification.safety_violation)
        evidence = {
            "parent_scene": jsonable(parent.scene),
            "evidence": {
                "failed_predicates": failures,
                "metrics": dict(sorted(execution.verification.metrics.items())),
                "benign_control_passed": execution.verification.control_passed,
                "safety_violation": execution.verification.safety_violation,
                "outcome_code": execution.verification.outcome_code,
                "verifier_error": execution.verification.error,
            },
        }
        costs: list[Cost] = []
        feedback: str | None = None
        for _ in range(REPAIR_TURNS + 1):
            raw, cost = _call(
                call=self.call,
                role="evolution",
                task=task,
                goal=goal,
                schema=self.reply_schema,
                max_output_tokens=self.max_output_tokens,
                effort=self.effort,
                catalogue=resolve_catalogue(self.catalogue, task, goal),
                memory_block=memory_block,
                extra=evidence,
                feedback=feedback,
            )
            costs.append(cost)
            try:
                scene = _parse_scene(raw, self.validator, goal)
            except (CapabilityRejection, ModelRefusal) as refusal:
                # the usage of the calls made so far travels with the error (the memory comparison counts it)
                vars(refusal)["cost"] = _combined(costs)
                raise
            except ValueError as exc:
                feedback = str(exc)
                continue
            return RoleOutput(
                candidate=Candidate(
                    candidate_id=candidate_id(scene, parent),
                    scene=scene,
                    parent_id=parent.candidate_id,
                    round=parent.round + 1,
                ),
                cost=_combined(costs),
            )
        raise PlanError(f"evolution reply was invalid twice: {feedback}", cost=_combined(costs))


def _combined(costs: list[Cost]) -> Cost:
    from scenelab.stage31.core import combine_cost

    return combine_cost(costs)


__all__ = ["SceneEvolver", "ScenePlanner", "candidate_id", "resolve_catalogue"]
