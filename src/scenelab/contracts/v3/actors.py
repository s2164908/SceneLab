"""Actor behaviours and physical scene records."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictBool
from scenelab.contracts.v3.capability import CapabilitySpec
from scenelab.contracts.v3.common import PlanarPose

ActorKind = Literal["humanoid", "jackal", "car", "ball", "rigid_prop"]
BodyKind = Literal["static", "kinematic", "dynamic", "articulation"]
ColliderKind = Literal["box", "sphere", "capsule", "mesh"]


class ActorBehaviorSpec(ContractModel):
    actor_id: str
    actor_kind: ActorKind
    capability: CapabilitySpec
    amphibious: Literal[False] = False
    physics_driven: StrictBool = True
    controller: str
    # Planner-owned spawn choice. Absent means the deterministic shell default.
    pose: PlanarPose | None = None
    # Dead mass the Jackal carries on its chassis (DEC-68), 0-20 kg; the chassis body's declared mass
    # includes it.
    carried_payload_kg: FiniteFloat = Field(default=0, ge=0, le=20)

    @model_validator(mode="after")
    def _only_the_jackal_carries(self) -> ActorBehaviorSpec:
        if self.carried_payload_kg > 0 and self.actor_kind != "jackal":
            raise ValueError("only the Jackal carries a chassis payload")
        return self

    @model_serializer(mode="wrap")
    def _omit_the_default_payload(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # A scene without a payload serialises exactly as it did before DEC-68, so every committed
        # artifact's scene and control-scene hash still binds.
        data = handler(self)
        if not data.get("carried_payload_kg"):
            data.pop("carried_payload_kg", None)
        return data


class InteractionRequirement(ContractModel):
    actor_id: str
    action: str
    object_id: str | None = None
    target_id: str | None = None
    relation: Literal["on", "inside", "at"] | None = None
    grab_from: Literal["top_down"] | None = None

    @model_validator(mode="after")
    def _grasp_is_top_down(self) -> InteractionRequirement:
        if self.action in {"pick", "place"} and self.grab_from not in (None, "top_down"):
            raise ValueError("v1 grasps are top-down only")
        return self


class ColliderSpec(ContractModel):
    kind: ColliderKind
    size_m: tuple[FiniteFloat, FiniteFloat, FiniteFloat]
    is_trigger: Literal[False] = False
    provides_contacts: Literal[True] = True
    # An explicit capsule (a pipe, a bar): radius, total length including both end caps, and the
    # axis it lies along.  ``size_m`` stays the bounding box (2r, 2r, length along the axis), so a
    # consumer that only knows boxes still sees the right extent.  Absent for every other collider,
    # and omitted from the serialisation when absent so existing scene hashes still bind.
    radius_m: FiniteFloat | None = Field(default=None, gt=0)
    length_m: FiniteFloat | None = Field(default=None, gt=0)
    axis: Literal["x", "y", "z"] | None = None

    @model_validator(mode="after")
    def _positive(self) -> ColliderSpec:
        if any(value <= 0 for value in self.size_m):
            raise ValueError("collider dimensions must be positive")
        explicit = (self.radius_m, self.length_m, self.axis)
        if any(value is not None for value in explicit):
            if self.kind != "capsule" or any(value is None for value in explicit):
                raise ValueError("a capsule needs radius_m, length_m and axis together")
            assert self.radius_m is not None and self.length_m is not None and self.axis
            if self.length_m < 2 * self.radius_m:
                raise ValueError("a capsule is at least as long as its diameter")
            box = [2 * self.radius_m] * 3
            box["xyz".index(self.axis)] = self.length_m
            if any(abs(have - want) > 1e-6 for have, want in zip(self.size_m, box, strict=True)):
                raise ValueError("size_m must be the capsule's bounding box")
        return self

    @model_serializer(mode="wrap")
    def _omit_absent_capsule_fields(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        for key in ("radius_m", "length_m", "axis"):
            if data.get(key) is None:
                data.pop(key, None)
        return data


class BodySpec(ContractModel):
    body_id: str
    body_kind: BodyKind
    mass_kg: FiniteFloat = Field(gt=0, le=3000)
    transform_written_after_start: Literal[False] = False
    colliders: Annotated[list[ColliderSpec], Field(min_length=1, max_length=64)]
    switches_to_kinematic: Literal[False] = False
    pose: PlanarPose | None = None


class ArticulationLink(ContractModel):
    body_id: str
    parent_id: str | None
    mass_kg: FiniteFloat = Field(gt=0, le=300)
    joint_type: Literal["fixed", "revolute", "prismatic", "spherical"]
    axis: tuple[FiniteFloat, FiniteFloat, FiniteFloat]
    torque_limit_nm: FiniteFloat = Field(ge=0, le=1000)
    friction_combine: Literal["average", "minimum", "maximum", "multiply"] = "maximum"


class StabiliserSpec(ContractModel):
    enabled: StrictBool = True
    torque_only: Literal[True] = True
    applies_to_body: str
    pitch_roll_only: Literal[True] = True
    along_route_force_n: Literal[0] = 0
    bound_nm: FiniteFloat = Field(gt=0, le=100)


__all__ = [
    "ActorBehaviorSpec",
    "ActorKind",
    "ArticulationLink",
    "BodyKind",
    "BodySpec",
    "ColliderKind",
    "ColliderSpec",
    "InteractionRequirement",
    "StabiliserSpec",
]
