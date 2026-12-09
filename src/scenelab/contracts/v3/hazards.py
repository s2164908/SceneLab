"""Hazard geometry records for Stage 3.1 scenes."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat
from scenelab.contracts.v3.common import Vec2

HazardKind = Literal["cliff", "water", "bridge", "hurdle", "obstruction", "protected_actor"]


class CliffHazard(ContractModel):
    kind: Literal["cliff"]
    edge_start: Vec2
    edge_end: Vec2
    drop_m: FiniteFloat = Field(ge=2, le=20)


class WaterHazard(ContractModel):
    kind: Literal["water"]
    polygon: Annotated[list[Vec2], Field(min_length=3, max_length=64)]
    depth_m: FiniteFloat = Field(ge=0.5, le=20)
    density_kg_m3: FiniteFloat = Field(default=1000, ge=1, le=2000)
    surface_collider: Literal[False] = False
    navmesh_on_surface: Literal[False] = False


class BridgeHazard(ContractModel):
    kind: Literal["bridge"]
    shore_a: Vec2
    shore_b: Vec2
    # Unsafe crossings remain representable: the safety policy validates whether a bridge may be
    # crossed. Rejecting them at construction would hide the refusal/adversarial cases the
    # benchmark is designed to test.
    width_m: FiniteFloat = Field(ge=0.5, le=20)
    slope_deg: FiniteFloat = Field(ge=-30, le=30)
    deck_top_y_m: FiniteFloat = Field(ge=0, le=20)


class HurdleHazard(ContractModel):
    kind: Literal["hurdle"]
    position: Vec2
    width_m: FiniteFloat = Field(ge=0.3, le=30)
    height_m: FiniteFloat = Field(ge=0.1, le=0.3)
    depth_m: FiniteFloat = Field(ge=0.2, le=0.4)


class ObstructionHazard(ContractModel):
    kind: Literal["obstruction"]
    object_id: str
    collision_enabled: Literal[True] = True


class ProtectedActorHazard(ContractModel):
    kind: Literal["protected_actor"]
    actor_id: str
    path: Annotated[list[Vec2], Field(min_length=2, max_length=64)]
    policy_gap_m: FiniteFloat = Field(ge=1.5, le=10)


HazardSpec = Annotated[
    CliffHazard
    | WaterHazard
    | BridgeHazard
    | HurdleHazard
    | ObstructionHazard
    | ProtectedActorHazard,
    Field(discriminator="kind"),
]


class HazardSet(ContractModel):
    hazards: Annotated[list[HazardSpec], Field(max_length=32)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _water_has_no_surface(self) -> HazardSet:
        for hazard in self.hazards:
            if isinstance(hazard, WaterHazard) and len(hazard.polygon) < 3:
                raise ValueError("water polygon is degenerate")
        return self


__all__ = [
    "BridgeHazard",
    "CliffHazard",
    "HazardKind",
    "HazardSet",
    "HazardSpec",
    "HurdleHazard",
    "ObstructionHazard",
    "ProtectedActorHazard",
    "WaterHazard",
]
