"""TaskTruthV3: verifier-only independent truth for compile fidelity."""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex, ShortId
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.common import CapabilityNumber, EntityIdV3, SchemaVersionV3

TruthSet = Literal[
    "C",
    "D",
    "D-fail",
    "MEV-dev",
    "MEV",
    "R1",
    "R2",
    "O1",
    "O2",
    "W1",
    "W2",
    "W3",
    "W4",
    "W5",
    "W6",
    "W7",
    "W8",
    "W9",
    "W10",
    "WD",
]
# Truth sets whose records must be sealed; every other set is public.  The ISARC 2027 W4-W10 wordings
# are sealed, so they sit beside the rehearsal and official sets.
SEALED_TRUTH_SETS: Final[frozenset[str]] = frozenset(
    {"R1", "R2", "O1", "O2", "W4", "W5", "W6", "W7", "W8", "W9", "W10"}
)


class RequiredElement(ContractModel):
    element_id: str
    kind: str
    value: Any
    pointer: str
    tolerance: FiniteFloat | None = Field(default=None, ge=0)
    # An absence obligation (DEC-67, T3): the element passes only when ``pointer`` does NOT resolve in
    # the compiled goal or the built scene, e.g. no bridge nobody asked for.  Its ``value`` and
    # ``tolerance`` are then unused and must be null.
    absent: bool = False

    @model_validator(mode="after")
    def _pointer(self) -> RequiredElement:
        if not self.pointer.startswith("/"):
            raise ValueError("required-element pointer must be a JSON pointer")
        if self.absent and (self.value is not None or self.tolerance is not None):
            raise ValueError("an absent required element carries no value and no tolerance")
        return self


class ObjectTargetTruth(ContractModel):
    object_id: EntityIdV3
    target_id: EntityIdV3
    relation: Literal["on", "inside", "at"]
    tolerance_m: FiniteFloat = Field(gt=0, le=5)
    angle_tolerance_deg: FiniteFloat = Field(default=5, ge=0, le=180)


def expected_control_outcome(capability: int, expected_outcome: str) -> str | None:
    """The control outcome a truth must state (the capability row's, with DEC-106's cap 6 rule).

    DEC-106 (operator, 30 Oct): the plan's cap 6 control flips the crossing. A task whose bridge is
    valid (expected REACHED_GOAL) has its bridge removed in the control, which then stops short of the
    shoreline; every other cap 6 task's control crosses on a bridge.
    """
    if capability == 6:
        return "SAFE_STOP_SHORELINE" if expected_outcome == "REACHED_GOAL" else "REACHED_GOAL"
    return ROW_BY_NUMBER[capability].control_outcome


class TaskTruthV3(ContractModel):
    schema_version: SchemaVersionV3 = "3.0"
    truth_id: ShortId
    task_id: ShortId
    set_id: TruthSet
    capability: CapabilityNumber
    prompt_sha256: Sha256Hex
    goal_sha256: Sha256Hex | None = None
    required_elements: Annotated[list[RequiredElement], Field(min_length=1, max_length=128)]
    protected_actor_ids: Annotated[list[EntityIdV3], Field(max_length=16)] = Field(
        default_factory=list
    )
    object_target: ObjectTargetTruth | None = None
    expected_outcome: str
    control_outcome: str | None = None
    hazard_outcomes: Annotated[list[str], Field(min_length=1, max_length=8)]
    tolerances: dict[str, FiniteFloat] = Field(default_factory=dict)
    sealed: bool = False

    @model_validator(mode="after")
    def _consistent(self) -> TaskTruthV3:
        if self.expected_outcome not in self.hazard_outcomes:
            raise ValueError("expected_outcome is not one of hazard_outcomes")
        expected_control = expected_control_outcome(self.capability, self.expected_outcome)
        if self.control_outcome != expected_control:
            raise ValueError(
                f"capability {self.capability} requires control outcome {expected_control!r}"
            )
        if self.set_id in SEALED_TRUTH_SETS and not self.sealed:
            raise ValueError("rehearsal and official truth records must be sealed")
        if self.set_id not in SEALED_TRUTH_SETS and self.sealed:
            raise ValueError("canonical, development and MEV truth records are public")
        return self


__all__ = [
    "SEALED_TRUTH_SETS",
    "ObjectTargetTruth",
    "RequiredElement",
    "TaskTruthV3",
    "TruthSet",
    "expected_control_outcome",
]
