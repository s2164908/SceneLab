"""GoalSpecV3: the compiled Stage 3.1 task and its closed physical requirements."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex, ShortId
from scenelab.contracts.v3.actors import InteractionRequirement
from scenelab.contracts.v3.capability import CAPABILITY_ROWS, ROW_BY_NUMBER
from scenelab.contracts.v3.common import (
    CapabilityNumber,
    EntityIdV3,
    SchemaVersionV3,
    Vec2,
)
from scenelab.contracts.v3.hazards import HazardSpec
from scenelab.contracts.v3.materials import MaterialId
from scenelab.contracts.v3.safety import SafetyPolicy

# The three site shells (ISARC 2027) widen the grammar: each has the collision geometry of the Stage 3.1
# shell it names (site_slab_v1 = cliff_v1, site_road_v1 = street_v1, site_laydown_v1 = apartment_v1).
ShellId = Literal[
    "test_pad_v1",
    "apartment_v1",
    "street_v1",
    "lakeside_v1",
    "cliff_v1",
    "site_slab_v1",
    "site_road_v1",
    "site_laydown_v1",
]
SHELLS = (
    "test_pad_v1",
    "apartment_v1",
    "street_v1",
    "lakeside_v1",
    "cliff_v1",
    "site_slab_v1",
    "site_road_v1",
    "site_laydown_v1",
)
ActorGrammarId = Literal["jackal_arm_v1", "humanoid_phys_v1", "car_v1", "pvc_ball_v1"]
TargetRelationKind = Literal["on", "inside", "at"]
CommandKind = Literal["straight", "waypoints", "drop", "grasp", "place", "stop", "lane_change"]


class ObjectRequirement(ContractModel):
    object_id: EntityIdV3
    asset_id: str
    mass_kg: FiniteFloat = Field(gt=0, le=3000)
    material_id: MaterialId
    graspable: bool = False
    dynamic: bool = False


class ActorRequirement(ContractModel):
    actor_id: EntityIdV3
    actor_type: ActorGrammarId
    actions: Annotated[list[str], Field(min_length=1, max_length=12)]
    payload_kg: FiniteFloat = Field(default=0, ge=0, le=0.5)
    # Dead mass the Jackal carries on its chassis (DEC-68), 0-20 kg; not the graspable object above.
    carried_payload_kg: FiniteFloat = Field(default=0, ge=0, le=20)

    @model_serializer(mode="wrap")
    def _omit_the_default_payload(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if not data.get("carried_payload_kg"):
            data.pop("carried_payload_kg", None)
        return data


class TargetRequirement(ContractModel):
    target_id: EntityIdV3
    relation: TargetRelationKind
    tolerance_m: FiniteFloat | None = Field(default=None, ge=0, le=5)


class MotionCommand(ContractModel):
    kind: CommandKind
    speed_m_s: FiniteFloat | None = Field(default=None, ge=0, le=12)
    distance_m: FiniteFloat | None = Field(default=None, gt=0, le=100)
    waypoints: Annotated[list[Vec2], Field(max_length=64)] = Field(default_factory=list)
    straight: bool = False

    @model_validator(mode="after")
    def _route_shape(self) -> MotionCommand:
        if self.kind == "waypoints" and len(self.waypoints) < 2:
            raise ValueError("waypoint command needs at least two waypoints")
        if self.kind == "straight" and self.waypoints:
            raise ValueError("straight command carries no waypoints")
        if self.kind == "straight" and not self.straight:
            raise ValueError("straight command must set straight=true")
        return self


class GoalSpecV3(ContractModel):
    schema_version: SchemaVersionV3 = "3.0"
    goal_id: ShortId
    prompt_sha256: Sha256Hex
    capability: CapabilityNumber
    shell_id: ShellId
    actors: Annotated[list[ActorRequirement], Field(min_length=1, max_length=8)]
    objects: Annotated[list[ObjectRequirement], Field(max_length=64)] = Field(default_factory=list)
    interactions: Annotated[list[InteractionRequirement], Field(max_length=32)] = Field(
        default_factory=list
    )
    targets: Annotated[list[TargetRequirement], Field(max_length=16)] = Field(default_factory=list)
    command: MotionCommand | None = None
    hazards: Annotated[list[HazardSpec], Field(max_length=32)] = Field(default_factory=list)
    protected_actor_ids: Annotated[list[EntityIdV3], Field(max_length=16)] = Field(
        default_factory=list
    )
    parameters: dict[str, float] = Field(default_factory=dict)
    safety_policy: SafetyPolicy = Field(default_factory=SafetyPolicy)
    expected_outcome: str
    control_outcome: str | None = None
    source_wordings: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _closed_and_consistent(self) -> GoalSpecV3:
        row = ROW_BY_NUMBER[self.capability]
        if self.expected_outcome not in row.hazard_outcomes:
            raise ValueError(
                f"capability {self.capability} cannot have hazard outcome {self.expected_outcome!r}"
            )
        expected_control = row.control_outcome
        # DEC-106: a cap 6 goal may state either control outcome; the truth fixes the right one and the
        # verifier recomputes the control from its bytes, so the goal's field is advisory there.
        allowed_control = (
            {expected_control, "SAFE_STOP_SHORELINE"}
            if self.capability == 6
            else {expected_control}
        )
        if self.control_outcome not in allowed_control:
            raise ValueError(
                f"capability {self.capability} requires control outcome {expected_control!r}"
            )
        actor_ids = [actor.actor_id for actor in self.actors]
        object_ids = [obj.object_id for obj in self.objects]
        all_ids = actor_ids + object_ids + [target.target_id for target in self.targets]
        if len(all_ids) != len(set(all_ids)):
            raise ValueError("actor, object and target ids share one unique namespace")
        protected = set(self.protected_actor_ids)
        if not protected <= set(all_ids):
            raise ValueError("protected actors must name declared actors or objects")
        for actor in self.actors:
            if actor.carried_payload_kg > 0 and actor.actor_type != "jackal_arm_v1":
                raise ValueError("only the Jackal carries a chassis payload")
            if actor.payload_kg > 0 and actor.actor_type not in {
                "jackal_arm_v1",
                "humanoid_phys_v1",
            }:
                raise ValueError("only a manipulation actor can carry a payload")
        return self


def capability_row(number: int) -> Any:
    return ROW_BY_NUMBER[number]


__all__ = [
    "CAPABILITY_ROWS",
    "SHELLS",
    "ActorGrammarId",
    "ActorRequirement",
    "CommandKind",
    "GoalSpecV3",
    "MotionCommand",
    "ObjectRequirement",
    "ShellId",
    "TargetRelationKind",
    "TargetRequirement",
    "capability_row",
]
