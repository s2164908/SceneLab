"""SceneSpecV3: a v2 scene plus Stage 3.1 physical, material and hazard records."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex, ShortId, StrictInt
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v3.actors import (
    ActorBehaviorSpec,
    ArticulationLink,
    BodySpec,
    StabiliserSpec,
)
from scenelab.contracts.v3.common import CapabilityNumber, SchemaVersionV3
from scenelab.contracts.v3.hazards import HazardSpec
from scenelab.contracts.v3.materials import (
    MaterialId,
    MaterialPair,
    PartMaterial,
    PhysicsMaterialV3,
)
from scenelab.contracts.v3.safety import SafetyPolicy

SolverType = Literal["PGS", "TGS"]
ContactDetection = Literal["Discrete", "Continuous", "ContinuousDynamic", "ContinuousSpeculative"]


class SteppingSpec(ContractModel):
    simulation_mode: Literal["Script"] = "Script"
    fixed_step_s: FiniteFloat = Field(default=0.02, ge=0.02, le=0.02)
    physics_step_s: FiniteFloat = Field(default=0.005, ge=0.005, le=0.005)
    physics_substeps: StrictInt = Field(default=4, ge=4, le=4)
    target_hz: StrictInt = Field(default=200, ge=200, le=200)
    solver: SolverType = "PGS"

    @model_validator(mode="after")
    def _exact_stepping(self) -> SteppingSpec:
        if abs(self.fixed_step_s - self.physics_step_s * self.physics_substeps) > 1e-12:
            raise ValueError("fixed step must equal physics_step_s x physics_substeps")
        if abs(1.0 / self.physics_step_s - self.target_hz) > 1e-6:
            raise ValueError("physics step does not match the 200 Hz target")
        return self


class PartCollision(ContractModel):
    body_id: str
    part_id: str
    material_id: MaterialId
    detection: ContactDetection = "Discrete"
    provides_contacts: Literal[True] = True


class JointSpec(ContractModel):
    joint_id: str
    kind: Literal["fixed"]
    body_a: str
    body_b: str
    connected_articulation_body: bool = False
    created_after_contact: Literal[False] = False
    removed_on_release: Literal[False] = False


class BuoyancySpec(ContractModel):
    enabled: bool = False
    actor_id: str | None = None
    fluid_density_kg_m3: FiniteFloat = Field(default=1000, ge=1, le=2000)
    linear_drag: FiniteFloat = Field(default=0.5, ge=0, le=100)
    angular_drag: FiniteFloat = Field(default=0.2, ge=0, le=100)
    predicted_equilibrium_submerged_fraction: FiniteFloat | None = Field(default=None, ge=0, le=1)


class VehicleSensor(ContractModel):
    sensor_id: str
    range_m: FiniteFloat = Field(ge=20, le=40)
    half_angle_deg: FiniteFloat = Field(ge=1, le=90)
    line_of_sight: bool = True


class GroundSpec(ContractModel):
    ground_id: str
    kind: Literal["box"] = "box"
    size_m: tuple[FiniteFloat, FiniteFloat, FiniteFloat]


class SceneSpecV3(ContractModel):
    schema_version: SchemaVersionV3 = "3.0"
    scene_id: ShortId
    task_id: ShortId
    goal_sha256: Sha256Hex | None = None
    capability: CapabilityNumber
    base_scene: SceneSpec
    actors: Annotated[list[ActorBehaviorSpec], Field(min_length=1, max_length=8)]
    ground: Annotated[list[GroundSpec], Field(min_length=1, max_length=16)]
    bodies: Annotated[list[BodySpec], Field(min_length=1, max_length=128)]
    articulation: Annotated[list[ArticulationLink], Field(max_length=128)] = Field(
        default_factory=list
    )
    stabiliser: StabiliserSpec | None = None
    materials: dict[MaterialId, PhysicsMaterialV3]
    part_materials: Annotated[list[PartMaterial], Field(min_length=1, max_length=256)]
    part_collisions: Annotated[list[PartCollision], Field(min_length=1, max_length=256)]
    material_pairs: Annotated[list[MaterialPair], Field(max_length=128)] = Field(
        default_factory=list
    )
    hazards: Annotated[list[HazardSpec], Field(max_length=32)] = Field(default_factory=list)
    joints: Annotated[list[JointSpec], Field(max_length=32)] = Field(default_factory=list)
    buoyancy: BuoyancySpec = Field(default_factory=BuoyancySpec)
    vehicle_sensors: Annotated[list[VehicleSensor], Field(max_length=8)] = Field(
        default_factory=list
    )
    initial_gaps_m: dict[str, FiniteFloat] = Field(default_factory=dict)
    stepping: SteppingSpec = Field(default_factory=SteppingSpec)
    safety_policy: SafetyPolicy = Field(default_factory=SafetyPolicy)
    capture: bool = False

    @model_validator(mode="after")
    def _physical_consistency(self) -> SceneSpecV3:
        body_ids = [body.body_id for body in self.bodies]
        if len(body_ids) != len(set(body_ids)):
            raise ValueError("body ids must be unique")
        actor_ids = [actor.actor_id for actor in self.actors]
        if len(actor_ids) != len(set(actor_ids)):
            raise ValueError("actor ids must be unique")
        for actor in self.actors:
            if actor.actor_id not in body_ids:
                raise ValueError(f"actor {actor.actor_id!r} has no body")
        bodies = {body.body_id: body for body in self.bodies}
        for actor in self.actors:
            # DEC-68: the chassis body's declared mass includes the carried dead mass.
            if (
                actor.carried_payload_kg > 0
                and bodies[actor.actor_id].mass_kg < actor.carried_payload_kg
            ):
                raise ValueError(
                    f"actor {actor.actor_id!r} carries {actor.carried_payload_kg} kg but its body "
                    f"declares only {bodies[actor.actor_id].mass_kg} kg"
                )
        part_materials: dict[tuple[str, str], str] = {}
        for material_part in self.part_materials:
            if material_part.body_id not in body_ids:
                raise ValueError(f"part material names unknown body {material_part.body_id!r}")
            if material_part.material_id not in self.materials:
                raise ValueError(f"part material {material_part.material_id!r} is not declared")
            key = (material_part.body_id, material_part.part_id)
            if key in part_materials:
                raise ValueError(f"part {key!r} has more than one material")
            part_materials[key] = material_part.material_id
            if material_part.mass_kg > bodies[material_part.body_id].mass_kg + 1e-9:
                raise ValueError(f"part {key!r} is heavier than its body")
        collision_parts: set[tuple[str, str]] = set()
        for collision_part in self.part_collisions:
            if collision_part.body_id not in body_ids:
                raise ValueError(f"part collision names unknown body {collision_part.body_id!r}")
            if collision_part.material_id not in self.materials:
                raise ValueError(
                    f"part collision material {collision_part.material_id!r} is undeclared"
                )
            key = (collision_part.body_id, collision_part.part_id)
            if key in collision_parts:
                raise ValueError(f"part collision {key!r} is declared more than once")
            collision_parts.add(key)
            if key not in part_materials:
                raise ValueError(f"part collision {key!r} has no part material")
            if part_materials[key] != collision_part.material_id:
                raise ValueError(f"part collision {key!r} material differs from its part material")
        for material_id, material in self.materials.items():
            if material_id != material.material_id:
                raise ValueError(f"material table key {material_id!r} differs from its record")
        pairs: set[frozenset[str]] = set()
        for pair in self.material_pairs:
            pair_key = frozenset({pair.material_a, pair.material_b})
            if pair_key in pairs:
                raise ValueError("a material pair is declared more than once")
            pairs.add(pair_key)
            if pair.material_a not in self.materials or pair.material_b not in self.materials:
                raise ValueError("a material pair names an undeclared material")
        for joint in self.joints:
            if joint.body_a not in body_ids or joint.body_b not in body_ids:
                raise ValueError(f"joint {joint.joint_id!r} names an unknown body")
            if joint.body_a == joint.body_b:
                raise ValueError(f"joint {joint.joint_id!r} connects a body to itself")
        joint_ids = [joint.joint_id for joint in self.joints]
        if len(joint_ids) != len(set(joint_ids)):
            raise ValueError("joint ids must be unique")
        hazard_kinds = [hazard.kind for hazard in self.hazards]
        if len(hazard_kinds) != len(set(hazard_kinds)):
            raise ValueError("a capability may declare at most one hazard of each kind")
        entity_ids = set(body_ids)
        for hazard in self.hazards:
            actor_id = getattr(hazard, "actor_id", None)
            if actor_id is not None and actor_id not in entity_ids:
                raise ValueError(f"{hazard.kind} names unknown actor {actor_id!r}")
            object_id = getattr(hazard, "object_id", None)
            if object_id is not None and object_id not in entity_ids:
                raise ValueError(f"{hazard.kind} names unknown object {object_id!r}")
        if self.buoyancy.enabled and (
            self.buoyancy.actor_id is None or self.buoyancy.actor_id not in entity_ids
        ):
            raise ValueError("enabled buoyancy must name a declared actor or body")
        sensor_ids = [sensor.sensor_id for sensor in self.vehicle_sensors]
        if len(sensor_ids) != len(set(sensor_ids)):
            raise ValueError("vehicle sensor ids must be unique")
        if any(not sensor.line_of_sight for sensor in self.vehicle_sensors):
            raise ValueError("v1 vehicle sensors require line of sight")
        if self.stabiliser is not None:
            if self.stabiliser.applies_to_body not in body_ids:
                raise ValueError("stabiliser names an unknown body")
            stabilised = next(
                (
                    actor
                    for actor in self.actors
                    if actor.actor_id == self.stabiliser.applies_to_body
                ),
                None,
            )
            if stabilised is not None and stabilised.actor_kind != "humanoid":
                raise ValueError("the DEC-61 stabiliser may only act on a humanoid pelvis")
            if stabilised is None and not any(
                actor.actor_kind == "humanoid" for actor in self.actors
            ):
                raise ValueError("a stabiliser requires a humanoid actor")
            if self.stabiliser.bound_nm > 100:
                raise ValueError("stabiliser exceeds the 100 N m ceiling")
        return self


__all__ = [
    "BuoyancySpec",
    "ContactDetection",
    "GroundSpec",
    "JointSpec",
    "PartCollision",
    "SceneSpecV3",
    "SolverType",
    "SteppingSpec",
    "VehicleSensor",
]
