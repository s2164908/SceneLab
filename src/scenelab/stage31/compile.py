"""Deterministic three-sample GoalSpecV3 compilation.

Each sample gets one schema-repair turn, exactly as the plan requires.  The three valid samples are
merged field by field: dictionaries recurse, while scalars and lists are compared as complete
values.  Every field needs a strict majority.  A tie or a three-way split is a compile failure,
never a random, lexical or last-sample choice.  The merged document must then pass the same V3
validator.

DEC-101: a capability rejection in ONE sample (an action or kind the grammar does not list) is an
invalid sample like any other: it gets its repair turn, with feedback naming the rejected value and
the supported values.  The compile is UNSUPPORTED_CAPABILITY only when at least two of the three
samples still reject after their repair; the first rejecting sample's {kind, value, pointer,
supported} is reported and every rejecting sample is recorded.  Otherwise three valid samples merge
and anything else is a CompileError, as before.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from scenelab.contracts.common import canonical_json_bytes, hash_json
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.models.reply_parse import parse_first_object
from scenelab.runs_v2.ma_roles import ModelCall, RoleCall, _text
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.contracts import validate_goal_with_grammar
from scenelab.stage31.core import (
    CompileError,
    ModelRefusal,
    Task,
    combine_cost,
    jsonable,
)
from scenelab.stage31.prompts import load_prompt

COMPILE_SAMPLES: Final = 3
REPAIR_TURNS: Final = 1
REJECTION_QUORUM: Final = 2  # DEC-101: samples that must still reject after repair
PLACEHOLDER_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": True,
}

type JsonValue = Any
type Validator = Callable[[Mapping[str, Any]], Mapping[str, Any]]


class SampleRejections(CapabilityRejection):
    """The compile's UNSUPPORTED_CAPABILITY (DEC-101): at least two samples rejected after repair.

    It carries the first rejecting sample's kind, value, pointer and supported set as a plain
    ``CapabilityRejection`` would, and records every rejecting sample in ``rejections``."""

    def __init__(self, rejections: Sequence[tuple[int, CapabilityRejection]]) -> None:
        first = rejections[0][1]
        super().__init__(first.kind, first.value, first.pointer, list(first.supported))
        self.rejections = tuple(
            {"sample": sample, **rejection.to_jsonable()} for sample, rejection in rejections
        )

    def __str__(self) -> str:
        return (
            f"{super().__str__()}; {len(self.rejections)} of {COMPILE_SAMPLES} samples rejected "
            f"after repair: {json.dumps(self.rejections, sort_keys=True, default=str)}"
        )


def _rejection_feedback(rejection: CapabilityRejection) -> str:
    return (
        f"CapabilityRejection: {rejection.kind} {rejection.value!r} at {rejection.pointer} is not "
        f"supported; the supported values there are {list(rejection.supported)}. Reply again with "
        "one corrected object."
    )


@dataclass(frozen=True)
class CompileSample:
    sample: int
    attempts: int
    valid: bool
    reply_sha256: str | None
    goal: Mapping[str, Any] | None
    error: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "sample": self.sample,
            "attempts": self.attempts,
            "valid": self.valid,
            "reply_sha256": self.reply_sha256,
            "error": self.error,
            "goal_sha256": hash_json(self.goal) if self.goal is not None else None,
        }


@dataclass(frozen=True)
class CompileResult:
    goal: Mapping[str, Any]
    samples: tuple[CompileSample, ...]
    cost: Cost
    tie_points: tuple[str, ...] = ()

    def as_json(self) -> dict[str, Any]:
        return {
            "goal": jsonable(self.goal),
            "goal_sha256": hash_json(self.goal),
            "samples": [sample.as_json() for sample in self.samples],
            "tie_points": list(self.tie_points),
            "cost": {
                "calls": self.cost.calls,
                "usd": str(self.cost.usd),
                "input_tokens": self.cost.input_tokens,
                "output_tokens": self.cost.output_tokens,
            },
        }


HAZARD_ORDER: Final = ("cliff", "water", "bridge", "hurdle", "obstruction", "protected_actor")


def _list_key(*names: str) -> Callable[[Any], tuple[str, ...]]:
    return lambda row: tuple(str(row.get(name) or "") for name in names)


def _hazard_key(row: Any) -> tuple[int, str]:
    kind = row.get("kind") if isinstance(row, dict) else None
    index = HAZARD_ORDER.index(kind) if kind in HAZARD_ORDER else len(HAZARD_ORDER)
    return index, json.dumps(row, sort_keys=True)


def normalise_goal(reply: dict[str, Any]) -> dict[str, Any]:
    """Put the order-free lists of a reply into one canonical order.

    Actors, objects, targets, interactions, hazards and actions are sets: the model's ordering
    carries no meaning, but a field-wise vote treats a list as one atomic value and TaskTruth
    pointers such as ``/hazards/0/kind`` are positional.  Canonical order is: actors, objects and
    targets by id; interactions by actor, action, object, target; hazards in the grammar's
    declared order (``HAZARD_ORDER``); actions and protected-actor ids alphabetically.  Malformed
    rows are left as they are for the validator to reject.
    """

    def ordered(name: str, key: Callable[[Any], Any]) -> None:
        rows = reply.get(name)
        if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
            reply[name] = sorted(rows, key=key)

    ordered("actors", _list_key("actor_id"))
    ordered("objects", _list_key("object_id"))
    ordered("targets", _list_key("target_id"))
    ordered("interactions", _list_key("actor_id", "action", "object_id", "target_id"))
    ordered("hazards", _hazard_key)
    for actor in reply.get("actors") or ():
        actions = actor.get("actions") if isinstance(actor, dict) else None
        if isinstance(actions, list) and all(isinstance(action, str) for action in actions):
            actor["actions"] = sorted(set(actions))
    protected = reply.get("protected_actor_ids")
    if isinstance(protected, list) and all(isinstance(item, str) for item in protected):
        reply["protected_actor_ids"] = sorted(set(protected))
    return reply


def _canonical(value: JsonValue) -> bytes:
    return canonical_json_bytes(value)


_MISSING: Final = object()


def _identity(value: JsonValue) -> bytes:
    return b"<missing>" if value is _MISSING else _canonical(value)


def _majority(values: Sequence[JsonValue], path: str) -> JsonValue:
    counts = Counter(_identity(value) for value in values)
    raw, count = counts.most_common(1)[0]
    if count * 2 <= len(values):
        raise CompileError(f"{path or '/'}: no strict majority")
    return next(value for value in values if _identity(value) == raw)


def _merge_node(values: Sequence[JsonValue], path: str) -> JsonValue:
    """Merge one JSON pointer across samples.

    A key absent from one sample counts as absent, so two samples that include it win over one that
    omits it.  Nested dictionaries recurse.  Arrays, strings, numbers, booleans and null are atomic
    fields by design: merging half a required-object list from different samples would fabricate a
    structure no model proposed.
    """
    if not values:
        return _MISSING
    if all(isinstance(value, dict) for value in values):
        present = [value for value in values if isinstance(value, dict)]
        keys = sorted({key for value in present for key in value})
        merged: dict[str, JsonValue] = {}
        for key in keys:
            child = _merge_node(
                [value.get(key, _MISSING) for value in present],
                f"{path}/{key}",
            )
            if child is not _MISSING:
                merged[key] = child
        return merged
    chosen = _majority(values, path)
    if chosen is _MISSING:
        return _MISSING
    if isinstance(chosen, dict):
        present = [value for value in values if _identity(value) == _identity(chosen)]
        return _merge_node(present, path)
    return chosen


def field_wise_majority(
    samples: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Merge complete JSON objects by field-wise majority."""
    if not samples:
        raise ValueError("at least one sample is required")
    merged = _merge_node(list(samples), "")
    if not isinstance(merged, dict):
        raise ValueError("compile samples must be JSON objects")
    return merged, ()


def _system(schema: Mapping[str, Any]) -> tuple[str, str]:
    body, digest = load_prompt("compiler")
    return (
        body
        + "\nJSON schema of the reply:\n"
        + json.dumps(jsonable(schema), sort_keys=True, separators=(",", ":")),
        digest,
    )


def _call(
    *,
    call: ModelCall,
    task: Task,
    schema: Mapping[str, Any],
    max_output_tokens: int,
    effort: str,
    feedback: str | None = None,
) -> tuple[str, Cost]:
    system, digest = _system(schema)
    blocks = [
        _text({"task_prompt": task.prompt}),
        _text(
            {
                "task_id": task.task_id,
                "capability": task.capability,
                "task_kind": task.task_kind,
                "system_fields": ["goal_id", "prompt_sha256", "source_wordings"],
            }
        ),
    ]
    if feedback is not None:
        blocks.append(_text({"validation_error": feedback}))
    role = RoleCall(
        role="compiler",
        prompt_sha256=digest,
        system=system,
        blocks=blocks,
        effort=effort,
        max_output_tokens=max_output_tokens,
    )
    return call(role)


@dataclass
class GoalCompiler:
    """The Stage 3.1 compiler over an injected ModelCall."""

    call: ModelCall
    validator: Validator = validate_goal_with_grammar
    reply_schema: Mapping[str, Any] = field(default_factory=lambda: dict(PLACEHOLDER_SCHEMA))
    effort: str = "high"
    max_output_tokens: int = 16384

    def compile(self, task: Task) -> CompileResult:
        samples: list[CompileSample] = []
        goals: list[Mapping[str, Any]] = []
        costs: list[Cost] = []
        rejections: list[tuple[int, CapabilityRejection]] = []
        for sample_index in range(COMPILE_SAMPLES):
            feedback: str | None = None
            last_error: str | None = None
            rejected: CapabilityRejection | None = None
            for attempt in range(REPAIR_TURNS + 1):
                raw, cost = _call(
                    call=self.call,
                    task=task,
                    schema=self.reply_schema,
                    max_output_tokens=self.max_output_tokens,
                    effort=self.effort,
                    feedback=feedback,
                )
                costs.append(cost)
                if not raw.strip():
                    samples.append(
                        CompileSample(
                            sample=sample_index,
                            attempts=attempt + 1,
                            valid=False,
                            reply_sha256=None,
                            goal=None,
                            error="MODEL_REFUSAL",
                        )
                    )
                    raise ModelRefusal("MODEL_REFUSAL: compiler returned no structured object")
                try:
                    reply = parse_first_object(raw).obj
                    reply["goal_id"] = task.task_id
                    reply["prompt_sha256"] = task.prompt_sha256
                    reply["source_wordings"] = {"task": task.prompt}
                    normalise_goal(reply)
                    goal = dict(self.validator(reply))
                except CapabilityRejection as exc:
                    # DEC-101: one rejecting sample is an invalid sample with its repair turn
                    rejected = exc
                    last_error = _rejection_feedback(exc)
                    feedback = last_error
                    continue
                except Exception as exc:
                    rejected = None
                    last_error = f"{type(exc).__name__}: {str(exc)[:500]}"
                    feedback = last_error
                    continue
                goals.append(goal)
                samples.append(
                    CompileSample(
                        sample=sample_index,
                        attempts=attempt + 1,
                        valid=True,
                        reply_sha256=hash_json(
                            {
                                "task_id": task.task_id,
                                "prompt_sha256": task.prompt_sha256,
                                "reply": reply,
                            }
                        ),
                        goal=goal,
                    )
                )
                break
            else:
                if rejected is not None:
                    rejections.append((sample_index, rejected))
                samples.append(
                    CompileSample(
                        sample=sample_index,
                        attempts=REPAIR_TURNS + 1,
                        valid=False,
                        reply_sha256=None,
                        goal=None,
                        error=last_error,
                    )
                )
        if len(rejections) >= REJECTION_QUORUM:
            raise SampleRejections(rejections)
        if len(goals) != COMPILE_SAMPLES:
            errors = [sample.error for sample in samples if sample.error]
            raise CompileError(
                f"only {len(goals)}/{COMPILE_SAMPLES} compile samples were valid: {errors}"
            )
        merged, ties = field_wise_majority(goals)
        try:
            merged = dict(self.validator(merged))
        except Exception as exc:
            raise CompileError(f"field-wise majority is not a valid GoalSpecV3: {exc}") from exc
        return CompileResult(
            goal=merged,
            samples=tuple(samples),
            cost=combine_cost(costs),
            tie_points=ties,
        )


__all__ = [
    "COMPILE_SAMPLES",
    "HAZARD_ORDER",
    "CompileResult",
    "CompileSample",
    "GoalCompiler",
    "field_wise_majority",
    "normalise_goal",
]
