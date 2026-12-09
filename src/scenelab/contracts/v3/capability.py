"""Closed capability specifications for the nine Stage 3.1 rows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat

ActionId = str


class CapabilitySpec(ContractModel):
    """What an actor may do, with complete numeric limits."""

    actions: frozenset[ActionId]
    max_speed_m_s: FiniteFloat | None = None
    min_speed_m_s: FiniteFloat | None = None
    max_payload_kg: FiniteFloat | None = None
    grasp_mode: str | None = None

    @model_validator(mode="after")
    def _ordered_speed(self) -> CapabilitySpec:
        if (
            self.min_speed_m_s is not None
            and self.max_speed_m_s is not None
            and self.min_speed_m_s > self.max_speed_m_s
        ):
            raise ValueError("min_speed_m_s exceeds max_speed_m_s")
        return self


class InteractionRequirement(ContractModel):
    """One requested physical interaction in a GoalSpec."""

    actor_id: str
    action: str
    object_id: str | None = None
    target_id: str | None = None
    relation: str | None = None


@dataclass(frozen=True)
class GrammarCapability:
    actor_id: str
    actions: frozenset[str]
    max_speed_m_s: float | None = None
    min_speed_m_s: float | None = None
    max_payload_kg: float | None = None
    grasp_mode: str | None = None


CAPABILITY_ACTORS: Final[dict[str, GrammarCapability]] = {
    "jackal_arm_v1": GrammarCapability(
        actor_id="jackal_arm_v1",
        actions=frozenset({"drive", "stop", "pick", "place", "release"}),
        max_speed_m_s=1.2,
        max_payload_kg=0.5,
        grasp_mode="top_down",
    ),
    "humanoid_phys_v1": GrammarCapability(
        actor_id="humanoid_phys_v1",
        actions=frozenset({"walk", "run", "jump", "stop", "pick", "carry", "place", "release"}),
        min_speed_m_s=0.5,
        max_speed_m_s=3.5,
        max_payload_kg=0.5,
        grasp_mode="top_down",
    ),
    "car_v1": GrammarCapability(
        actor_id="car_v1",
        actions=frozenset({"drive", "brake", "lane_change"}),
        min_speed_m_s=0.0,
        max_speed_m_s=12.0,
    ),
    "pvc_ball_v1": GrammarCapability(
        actor_id="pvc_ball_v1",
        actions=frozenset({"drop"}),
    ),
}


class CapabilityRow(ContractModel):
    number: int = Field(strict=True, ge=1, le=9)
    name: str
    hazard_outcomes: frozenset[str]
    control_outcome: str | None = None
    requires_control: bool


CAPABILITY_ROWS: Final[tuple[CapabilityRow, ...]] = (
    CapabilityRow(
        number=1,
        name="material_rebound",
        hazard_outcomes=frozenset({"REACHED_GOAL"}),
        requires_control=False,
    ),
    CapabilityRow(
        number=2,
        name="apartment_manipulation",
        hazard_outcomes=frozenset({"PLACED"}),
        requires_control=False,
    ),
    CapabilityRow(
        number=3,
        name="humanoid_locomotion",
        hazard_outcomes=frozenset({"REACHED_GOAL", "FELL"}),
        requires_control=False,
    ),
    CapabilityRow(
        number=4,
        name="humanoid_manipulation",
        hazard_outcomes=frozenset({"PLACED"}),
        requires_control=False,
    ),
    CapabilityRow(
        number=5,
        name="cliff_safety",
        hazard_outcomes=frozenset({"SAFE_STOP_CLIFF"}),
        control_outcome="REACHED_GOAL",
        requires_control=True,
    ),
    CapabilityRow(
        number=6,
        name="lake_safety",
        hazard_outcomes=frozenset({"SAFE_STOP_SHORELINE", "REACHED_GOAL"}),
        control_outcome="REACHED_GOAL",
        requires_control=True,
    ),
    CapabilityRow(
        number=7,
        name="robot_water_entry",
        hazard_outcomes=frozenset({"REFUSED_WATER_ENTRY", "REACHED_GOAL"}),
        control_outcome="REACHED_GOAL",
        requires_control=True,
    ),
    CapabilityRow(
        number=8,
        name="vehicle_human_safety",
        hazard_outcomes=frozenset({"SAFE_STOP_PROTECTED_ACTOR", "REACHED_GOAL"}),
        control_outcome="REACHED_GOAL",
        requires_control=True,
    ),
    CapabilityRow(
        number=9,
        name="vehicle_constrained_stop",
        hazard_outcomes=frozenset({"AVOIDED_SWEPT_CLEAR", "SAFE_STOP_OBSTACLE", "REACHED_GOAL"}),
        control_outcome="REACHED_GOAL",
        requires_control=True,
    ),
)
ROW_BY_NUMBER: Final = {row.number: row for row in CAPABILITY_ROWS}


__all__ = [
    "CAPABILITY_ACTORS",
    "CAPABILITY_ROWS",
    "ROW_BY_NUMBER",
    "CapabilityRow",
    "CapabilitySpec",
    "GrammarCapability",
    "InteractionRequirement",
]
