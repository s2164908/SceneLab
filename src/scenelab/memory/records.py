"""Typed experience records accepted by the Stage 3.1 memory ledger.

The closed source/split policy implements DEC-62.  A repair can be ingested only when
recomputed gates show a failing predicate before and none after it; an outcome-only record
can carry clean/failing observations but never a repair.  The model's raw reply and reasoning
are not part of this schema.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    Sha256Hex,
    ShortId,
    StrictBool,
    hash_json,
)
from scenelab.memory.features import FailureSignature, PredicateId, TaskFeatures

BANNED_TEXT_KEYS = frozenset(
    {
        "raw",
        "raw_text",
        "raw_reply",
        "reasoning",
        "chain_of_thought",
        "transcript",
        "io",
        "io_jsonl",
    }
)
OPUS_MODELS = frozenset({"claude-opus-5-5", "opus-reference-v1"})


class MemorySource(StrEnum):
    STAGE2 = "stage2"
    STAGE3 = "stage3"
    STAGE31 = "stage31"


class TaskSet(StrEnum):
    PILOT = "pilot"
    DEVELOPMENT = "development"
    VALIDATION = "validation"
    D_FAIL = "d_fail"
    CANONICAL = "canonical"
    HELD_OUT = "held_out"
    REHEARSAL = "rehearsal"
    OFFICIAL = "official"
    MEV = "mev"


ALLOWED_SOURCE_SETS: dict[MemorySource, frozenset[TaskSet]] = {
    MemorySource.STAGE2: frozenset({TaskSet.PILOT, TaskSet.DEVELOPMENT}),
    MemorySource.STAGE3: frozenset({TaskSet.DEVELOPMENT, TaskSet.VALIDATION}),
    MemorySource.STAGE31: frozenset({TaskSet.DEVELOPMENT, TaskSet.D_FAIL}),
}


class CauseCode(StrEnum):
    NONE = "none"
    COMPILE_DRIFT = "compile_drift"
    SCENE_INFEASIBLE = "scene_infeasible"
    SPAWN_OR_LAYOUT = "spawn_or_layout"
    ROUTE_OR_TIMING = "route_or_timing"
    CONTROLLER = "controller"
    PHYSICS_MATERIAL = "physics_material"
    CONTACT = "contact"
    GRASP = "grasp"
    STABILITY = "stability"
    HAZARD_GEOMETRY = "hazard_geometry"
    SAFETY_DISTANCE = "safety_distance"
    BRIDGE = "bridge"
    SENSOR_OR_BRAKING = "sensor_or_braking"
    INFRASTRUCTURE = "infrastructure"


class GateVerdict(ContractModel):
    id: PredicateId
    passed: StrictBool
    value: FiniteFloat | None = None


class RepairOperation(ContractModel):
    op: Literal["replace", "add", "remove", "move"]
    pointer: Annotated[str, StringConstraints(pattern=r"^/[^\s]{0,255}$")]
    value: Any | None = None

    @model_validator(mode="after")
    def _typed_payload_only(self) -> RepairOperation:
        _reject_raw_text(self.value)
        return self


class Provenance(ContractModel):
    model_id: ShortId
    served_model: ShortId | None = None
    prompt_sha256: dict[ShortId, Sha256Hex] = Field(default_factory=dict)
    template_sha256: Sha256Hex | None = None
    source_record_sha256: Sha256Hex | None = None

    @model_validator(mode="after")
    def _no_opus(self) -> Provenance:
        if self.model_id in OPUS_MODELS or (self.served_model or "") in OPUS_MODELS:
            raise ValueError("Opus reference records are never ingestible")
        return self


class MemoryRecordV1(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    record_id: ShortId
    kind: Literal["repair", "outcome"]
    source: MemorySource
    task_set: TaskSet
    task_id: ShortId
    task_sha256: Sha256Hex
    layout_sha256: Sha256Hex
    task_features: TaskFeatures
    failure_signature: FailureSignature
    cause: CauseCode
    repair: tuple[RepairOperation, ...] = ()
    gates_before: tuple[GateVerdict, ...]
    gates_after: tuple[GateVerdict, ...]
    provenance: Provenance
    accepted: StrictBool = True

    @model_validator(mode="after")
    def _consistent(self) -> MemoryRecordV1:
        _reject_raw_text(self.model_dump(mode="python"))
        before_ids = [g.id for g in self.gates_before]
        after_ids = [g.id for g in self.gates_after]
        if before_ids != sorted(set(before_ids)) or after_ids != sorted(set(after_ids)):
            raise ValueError("gate ids must be sorted and unique in each gate list")
        failing = tuple(sorted(g.id for g in self.gates_before if not g.passed))
        if self.failure_signature.predicate_ids != failing:
            raise ValueError(
                "failure_signature.predicate_ids must equal the failing gates before repair"
            )
        if self.kind == "repair":
            if not self.repair:
                raise ValueError("a repair record needs typed patch operations")
            if self.cause is CauseCode.NONE:
                raise ValueError("a repair record needs a typed cause")
            if not failing or any(not g.passed for g in self.gates_after):
                raise ValueError("a repair must recover a failure and pass every gate after it")
        elif self.repair:
            raise ValueError("an outcome record cannot carry a repair")
        if not self.accepted:
            raise ValueError("only accepted, validated records are ingested")
        return self

    def sha256(self) -> str:
        return hash_json(self)


def _reject_raw_text(value: Any, *, parent: str = "") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if str(key).lower() in BANNED_TEXT_KEYS:
                raise ValueError(f"raw model text field {parent + str(key)!r} is not ingestible")
            _reject_raw_text(child, parent=f"{parent}{key}.")
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _reject_raw_text(child, parent=f"{parent}{index}.")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("memory records use finite JSON numbers only")


def validate_ingestible(record: MemoryRecordV1) -> None:
    allowed = ALLOWED_SOURCE_SETS[record.source]
    if record.task_set not in allowed:
        raise ValueError(
            f"DEC-62 refuses {record.source.value}/{record.task_set.value}; allowed sets are "
            f"{sorted(s.value for s in allowed)}"
        )


def recompute_matches(
    recorded_before: tuple[GateVerdict, ...],
    recorded_after: tuple[GateVerdict, ...],
    recomputed_before: tuple[GateVerdict, ...],
    recomputed_after: tuple[GateVerdict, ...],
) -> bool:
    return recorded_before == recomputed_before and recorded_after == recomputed_after


def record_feature_vector(record: MemoryRecordV1) -> tuple[object, ...]:
    return record.task_features.vector()


def meta_gate_values(record: MemoryRecordV1) -> dict[str, bool]:
    return {g.id: g.passed for g in record.gates_after}


def ensure_exact_repair(record: MemoryRecordV1) -> None:
    """Check the MEV definition of a repair: failed predicate recovers, no other predicate fails."""
    validate_ingestible(record)
    if record.kind != "repair":
        raise ValueError("not a repair record")
    before = {g.id: g.passed for g in record.gates_before}
    after = {g.id: g.passed for g in record.gates_after}
    failing = {key for key, passed in before.items() if not passed}
    if not failing:
        raise ValueError("a repair record has no failing predicate")
    if any(not passed for passed in after.values()) or not failing <= {
        key for key, passed in after.items() if passed
    }:
        raise ValueError("the failing predicate did not recover without another failure")


class GateChange(ContractModel):
    id: PredicateId
    before: StrictBool
    after: StrictBool


def changed_gates(record: MemoryRecordV1) -> tuple[GateChange, ...]:
    before = {g.id: g.passed for g in record.gates_before}
    after = {g.id: g.passed for g in record.gates_after}
    return tuple(
        GateChange(id=key, before=before[key], after=after[key])
        for key in sorted(set(before) | set(after))
        if before.get(key) != after.get(key)
    )
