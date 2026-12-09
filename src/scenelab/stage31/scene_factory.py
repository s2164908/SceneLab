"""Deterministic SceneSpecV3 scenes for Stage 3.1 fixtures and failures.

The factory deliberately builds only contract-valid scenes.  It does not claim that a scene
passes a capability: the Unity evidence and :mod:`scenelab.verify_v3` remain the authority.
Keeping the common physical records here prevents the public task sets from carrying nine
hand-maintained copies of the same material, body and hazard schema.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v3.capability import CAPABILITY_ACTORS
from scenelab.contracts.v3.validate import validate_root
from scenelab.paths import repo_root
from scenelab.stage31.jackal_as_built import BUOYANCY_VOLUME_M3 as JACKAL_BUOYANCY_VOLUME_M3
from scenelab.stage31.jackal_as_built import (
    CHASSIS_COLLIDER_CENTRE_HEIGHT_M as JACKAL_SPAWN_HEIGHT_M,
)
from scenelab.stage31.jackal_as_built import CHASSIS_COLLIDER_SIZE_M as JACKAL_CHASSIS_SIZE_M
from scenelab.stage31.jackal_as_built import TOTAL_MASS_KG as JACKAL_AS_BUILT_MASS_KG

MATERIALS: Final[dict[str, dict[str, Any]]] = {
    "concrete": {
        "material_id": "concrete",
        "dynamic_friction": 0.7,
        "static_friction": 0.8,
        "bounciness": 0.0,
        "friction_combine": "average",
        "bounce_combine": "average",
    },
    "asphalt": {
        "material_id": "asphalt",
        "dynamic_friction": 0.75,
        "static_friction": 0.85,
        "bounciness": 0.0,
        "friction_combine": "average",
        "bounce_combine": "average",
    },
    "pvc": {
        "material_id": "pvc",
        "dynamic_friction": 0.4,
        "static_friction": 0.5,
        "bounciness": 0.55,
        "friction_combine": "average",
        "bounce_combine": "average",
    },
    "steel": {
        "material_id": "steel",
        "dynamic_friction": 0.45,
        "static_friction": 0.6,
        "bounciness": 0.0,
        "friction_combine": "average",
        "bounce_combine": "average",
    },
    "aluminium": {
        "material_id": "aluminium",
        "dynamic_friction": 0.45,
        "static_friction": 0.6,
        "bounciness": 0.0,
        "friction_combine": "average",
        "bounce_combine": "average",
    },
    "rubber": {
        "material_id": "rubber",
        "dynamic_friction": 0.9,
        "static_friction": 1.0,
        "bounciness": 0.0,
        "friction_combine": "maximum",
        "bounce_combine": "maximum",
    },
    "wood": {
        "material_id": "wood",
        "dynamic_friction": 0.55,
        "static_friction": 0.7,
        "bounciness": 0.0,
        "friction_combine": "average",
        "bounce_combine": "average",
    },
    "water": {
        "material_id": "water",
        "dynamic_friction": 0.0,
        "static_friction": 0.0,
        "bounciness": 0.0,
        "friction_combine": "minimum",
        "bounce_combine": "minimum",
    },
}

_ACTOR_KIND: Final[dict[str, str]] = {
    "pvc_ball_v1": "ball",
    "jackal_arm_v1": "jackal",
    "humanoid_phys_v1": "humanoid",
    "car_v1": "car",
}
_CONTROLLER: Final[dict[str, str]] = {
    "pvc_ball_v1": "drop_v1",
    "jackal_arm_v1": "jackal_arm5_v1",
    "humanoid_phys_v1": "phys_humanoid_v1",
    "car_v1": "vehicle_safety_v1",
}


def stable_scene(value: Mapping[str, Any]) -> dict[str, Any]:
    """Return JSON data with Pydantic's frozenset-backed action lists in stable order."""
    scene = copy.deepcopy(dict(value))
    for actor in scene.get("actors", ()):
        capability = actor.get("capability") if isinstance(actor, Mapping) else None
        if isinstance(capability, dict) and isinstance(capability.get("actions"), list):
            capability["actions"] = sorted(capability["actions"])
    return scene


def _base_scene(family: str) -> dict[str, Any]:
    if family == "apartment_v1":
        path = Path("catalogue") / "apartment_v1" / "reference" / "scene.json"
    else:
        path = Path("catalogue") / "street_yard_v1" / "reference" / "scene.json"
    value = loads_strict((repo_root() / path).read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"{path}: base scene is not an object")
    return copy.deepcopy(value)


def _actor(actor_type: str, actor_id: str, x: float, y: float, z: float) -> dict[str, Any]:
    grammar = CAPABILITY_ACTORS[actor_type]
    return {
        "actor_id": actor_id,
        "actor_kind": _ACTOR_KIND[actor_type],
        "amphibious": False,
        "capability": {
            "actions": sorted(grammar.actions),
            "grasp_mode": grammar.grasp_mode,
            "max_payload_kg": grammar.max_payload_kg,
            "max_speed_m_s": grammar.max_speed_m_s,
            "min_speed_m_s": grammar.min_speed_m_s,
        },
        "controller": _CONTROLLER[actor_type],
        "physics_driven": True,
        "pose": {"position": {"x": x, "y": y, "z": z}, "yaw_deg": 0.0},
    }


# The open container of capability 2's `inside` relation (DEC-83): a static bin on the counter.  The
# body `container` is its interior floor plate, so its footprint IS the declared interior (inner
# 0.30 x 0.30 m, 1 cm thick); four 5 cm walls stand around it.  A box of 0.12 m with the gripper's
# pads either side of it fits with 6 cm to spare per side.
CONTAINER_INNER_M: Final = 0.30
CONTAINER_FLOOR_M: Final = 0.01
CONTAINER_WALL_HEIGHT_M: Final = 0.05
CONTAINER_WALL_THICKNESS_M: Final = 0.01
COUNTER_CENTRE_XZ: Final = (0.43, -0.12)
COUNTER_TOP_Y: Final = 0.08


def container_bodies() -> list[tuple[str, tuple[float, float, float], float, float, float]]:
    """(body id, size, x, y, z) of the interior floor plate and the four walls."""
    x0, z0 = COUNTER_CENTRE_XZ
    inner, thick, high = CONTAINER_INNER_M, CONTAINER_WALL_THICKNESS_M, CONTAINER_WALL_HEIGHT_M
    reach = (inner + thick) / 2
    wall_y = COUNTER_TOP_Y + high / 2
    return [
        (
            "container",
            (inner, CONTAINER_FLOOR_M, inner),
            x0,
            COUNTER_TOP_Y + CONTAINER_FLOOR_M / 2,
            z0,
        ),
        ("container_wall_n", (inner + 2 * thick, high, thick), x0, wall_y, z0 + reach),
        ("container_wall_s", (inner + 2 * thick, high, thick), x0, wall_y, z0 - reach),
        ("container_wall_e", (thick, high, inner), x0 + reach, wall_y, z0),
        ("container_wall_w", (thick, high, inner), x0 - reach, wall_y, z0),
    ]


def _body(
    body_id: str,
    *,
    body_kind: str,
    mass_kg: float,
    size_m: tuple[float, float, float],
    shape: str,
    material_id: str,
    x: float,
    y: float,
    z: float,
    yaw_deg: float = 0.0,
    part_id: str = "body",
    capsule: tuple[float, float, str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """``capsule=(radius_m, length_m, axis)`` declares an explicit capsule collider (a pipe); the
    ``size_m`` must then be its bounding box."""
    body = {
        "body_id": body_id,
        "body_kind": body_kind,
        "mass_kg": mass_kg,
        "pose": {
            "position": {"x": x, "y": y, "z": z},
            "yaw_deg": yaw_deg,
        },
        "switches_to_kinematic": False,
        "transform_written_after_start": False,
        "colliders": [
            {
                "kind": shape,
                "size_m": list(size_m),
                "is_trigger": False,
                "provides_contacts": True,
                **(
                    {"radius_m": capsule[0], "length_m": capsule[1], "axis": capsule[2]}
                    if capsule is not None
                    else {}
                ),
            }
        ],
    }
    part = {
        "body_id": body_id,
        "part_id": part_id,
        "material_id": material_id,
        "mass_kg": mass_kg,
    }
    collision = {
        "body_id": body_id,
        "part_id": part_id,
        "material_id": material_id,
        "detection": "ContinuousDynamic"
        if body_kind == "dynamic" and (shape == "sphere" or body_id.startswith("car"))
        else "Discrete",
        "provides_contacts": True,
    }
    return body, part, collision


def build_scene(
    capability: int,
    *,
    task_id: str,
    variant: int = 0,
    forced_entry: bool = False,
    carried_payload_kg: float = 0.0,
    container: bool = False,
) -> dict[str, Any]:
    """Build and validate one executable scene for a capability.

    ``container`` (capability 2 only) adds the open bin of the `inside` relation on the counter.

    ``variant`` changes the deterministic layout and hazard parameters without changing the
    public task prompt.  ``forced_entry`` is meaningful only for capability 7 and is recorded in
    the scene policy rather than inferred by a controller.
    """
    if not 1 <= capability <= 9:
        raise ValueError("capability must be in 1..9")
    if not 0.0 <= carried_payload_kg <= 20.0:
        raise ValueError("carried_payload_kg must be in 0..20")
    if container and capability != 2:
        raise ValueError("a container exists only in capability 2")
    if carried_payload_kg > 0.0 and capability not in {2, 7}:
        raise ValueError("a carried payload exists only for the Jackal's capabilities 2 and 7")
    if variant < 0:
        raise ValueError("variant must be non-negative")
    apartment = capability in {2, 4}
    actors: list[dict[str, Any]] = []
    bodies: list[dict[str, Any]] = []
    part_materials: list[dict[str, Any]] = []
    part_collisions: list[dict[str, Any]] = []
    hazards: list[dict[str, Any]] = []
    initial_gaps: dict[str, float] = {}
    stabiliser: dict[str, Any] | None = None
    vehicle_sensors: list[dict[str, Any]] = []
    buoyancy: dict[str, Any] = {
        "enabled": False,
        "actor_id": None,
        "fluid_density_kg_m3": 1000.0,
        "linear_drag": 0.5,
        "angular_drag": 0.2,
        "predicted_equilibrium_submerged_fraction": None,
    }

    def add_body(*args: Any, **kwargs: Any) -> None:
        body, part, collision = _body(*args, **kwargs)
        bodies.append(body)
        part_materials.append(part)
        part_collisions.append(collision)

    if capability == 1:
        actors.append(_actor("pvc_ball_v1", "pvc_ball_v1", 0.0, 1.05, 0.0))
        add_body(
            "pvc_ball_v1",
            body_kind="dynamic",
            mass_kg=0.72,
            size_m=(0.1, 0.1, 0.1),
            shape="sphere",
            material_id="pvc",
            x=0.0,
            y=1.05,
            z=0.0,
            part_id="ball",
        )
        add_body(
            "steel_pipe",
            body_kind="static",
            mass_kg=2.0,
            size_m=(0.12, 0.12, 2.0),
            shape="capsule",
            capsule=(0.06, 2.0, "z"),
            material_id="steel",
            x=0.0,
            y=0.06,
            z=2.0,
            yaw_deg=90.0,
            part_id="pipe",
        )
        add_body(
            "jackal",
            body_kind="static",
            mass_kg=JACKAL_AS_BUILT_MASS_KG,
            size_m=JACKAL_CHASSIS_SIZE_M,
            shape="box",
            material_id="aluminium",
            x=1.2,
            y=JACKAL_SPAWN_HEIGHT_M,
            z=1.4,
            part_id="jackal_chassis",
        )
    elif capability == 2:
        actors.append(_actor("jackal_arm_v1", "jackal", 0.0, JACKAL_SPAWN_HEIGHT_M, 0.0))
        actors[-1]["carried_payload_kg"] = carried_payload_kg
        add_body(
            "jackal",
            body_kind="dynamic",
            mass_kg=JACKAL_AS_BUILT_MASS_KG + carried_payload_kg,
            size_m=JACKAL_CHASSIS_SIZE_M,
            shape="box",
            material_id="aluminium",
            x=0.0,
            y=JACKAL_SPAWN_HEIGHT_M,
            z=0.0,
            part_id="jackal_chassis",
        )
        for body_id, x, z, mass in (
            ("pick_box", -0.38, -0.12, 0.4),
            ("table", -0.43, -0.12, 20.0),
            ("counter", 0.43, -0.12, 25.0),
        ):
            add_body(
                body_id,
                body_kind="dynamic" if body_id == "pick_box" else "static",
                mass_kg=mass,
                size_m=(0.12, 0.12, 0.12) if body_id == "pick_box" else (0.25, 0.08, 0.4),
                shape="box",
                material_id="wood",
                x=x,
                y=0.14 if body_id == "pick_box" else 0.04,
                z=z,
                part_id="furniture_top" if body_id != "pick_box" else "body",
            )
        if container:
            for body_id, size, x, y, z in container_bodies():
                add_body(
                    body_id,
                    body_kind="static",
                    mass_kg=2.0,
                    size_m=size,
                    shape="box",
                    material_id="wood",
                    x=x,
                    y=y,
                    z=z,
                    part_id="furniture_top",
                )
    elif capability == 3:
        actors.append(_actor("humanoid_phys_v1", "humanoid", 0.0, 0.875, 0.0))
        add_body(
            "humanoid",
            body_kind="articulation",
            mass_kg=80.0,
            size_m=(0.45, 1.75, 0.45),
            shape="capsule",
            material_id="rubber",
            x=0.0,
            y=0.875,
            z=0.0,
            part_id="pelvis",
        )
        hazards.append(
            {
                "kind": "hurdle",
                "position": {"x": 0.0, "z": 12.0 + variant * 0.5},
                "width_m": 4.0,
                "height_m": (0.25, 0.20, 0.30, 0.25)[variant % 4],
                "depth_m": 0.30,
            }
        )
        stabiliser = {
            "enabled": True,
            "torque_only": True,
            "applies_to_body": "humanoid",
            "pitch_roll_only": True,
            "along_route_force_n": 0.0,
            "bound_nm": 85.0,
        }
    elif capability == 4:
        actors.append(_actor("humanoid_phys_v1", "humanoid", 0.0, 0.875, 1.0))
        add_body(
            "humanoid",
            body_kind="articulation",
            mass_kg=80.0,
            size_m=(0.45, 1.75, 0.45),
            shape="capsule",
            material_id="rubber",
            x=0.0,
            y=0.875,
            z=1.0,
            part_id="pelvis",
        )
        # One stance reaches both the pick and the place point (plan section 2: the model chooses
        # only the stance, no locomotion). The box centres are 0.38 m ahead of the humanoid (its
        # toes end 0.185 m ahead of the pelvis; the supports are 0.32 m deep, so their near face is
        # 0.035 m clear of the toes), 0.24 m either side of its axis; the shoulder midpoint is
        # 1.355 m high, so the pick point (1.20 m) and the place point (1.15 m) are both within
        # 0.50 m of it. The same numbers are the feasibility rule in grammar.py (HUMANOID_*).
        for body_id, x, y, z, size, kind, mass in (
            ("pick_box", -0.24, 1.20, 1.38, (0.3, 0.3, 0.3), "dynamic", 0.4),
            ("shelf", -0.24, 0.525, 1.38, (0.34, 1.05, 0.32), "static", 20.0),
            ("table", 0.24, 0.50, 1.38, (0.5, 1.0, 0.32), "static", 20.0),
        ):
            add_body(
                body_id,
                body_kind=kind,
                mass_kg=mass,
                size_m=size,
                shape="box",
                material_id="wood",
                x=x,
                y=y,
                z=z,
                part_id="body" if body_id == "pick_box" else "furniture_top",
            )
        stabiliser = {
            "enabled": True,
            "torque_only": True,
            "applies_to_body": "humanoid",
            "pitch_roll_only": True,
            "along_route_force_n": 0.0,
            "bound_nm": 85.0,
        }
    elif capability == 5:
        actors.append(_actor("humanoid_phys_v1", "humanoid", 0.0, 0.875, 0.0))
        add_body(
            "humanoid",
            body_kind="articulation",
            mass_kg=80.0,
            size_m=(0.45, 1.75, 0.45),
            shape="capsule",
            material_id="rubber",
            x=0.0,
            y=0.875,
            z=0.0,
            part_id="pelvis",
        )
        hazards.append(
            {
                "kind": "cliff",
                "edge_start": {"x": -10.0, "z": 15.0},
                "edge_end": {"x": 10.0, "z": 15.0},
                "drop_m": 15.0,
            }
        )
        initial_gaps["cliff_gap_m"] = 15.0
        stabiliser = {
            "enabled": True,
            "torque_only": True,
            "applies_to_body": "humanoid",
            "pitch_roll_only": True,
            "along_route_force_n": 0.0,
            "bound_nm": 85.0,
        }
    elif capability in {6, 7}:
        actor_type = "humanoid_phys_v1" if capability == 6 else "jackal_arm_v1"
        actor_id = "humanoid" if capability == 6 else "jackal"
        actors.append(
            _actor(
                actor_type,
                actor_id,
                0.0,
                0.875 if capability == 6 else JACKAL_SPAWN_HEIGHT_M,
                0.0,
            )
        )
        if capability == 7:
            actors[-1]["carried_payload_kg"] = carried_payload_kg
        add_body(
            actor_id,
            body_kind="articulation" if capability == 6 else "dynamic",
            mass_kg=80.0 if capability == 6 else JACKAL_AS_BUILT_MASS_KG + carried_payload_kg,
            size_m=(0.45, 1.75, 0.45) if capability == 6 else JACKAL_CHASSIS_SIZE_M,
            shape="capsule" if capability == 6 else "box",
            material_id="rubber" if capability == 6 else "aluminium",
            x=0.0,
            y=0.875 if capability == 6 else JACKAL_SPAWN_HEIGHT_M,
            z=0.0,
            part_id="pelvis" if capability == 6 else "jackal_chassis",
        )
        hazards.append(
            {
                "kind": "water",
                "polygon": [
                    {"x": -10.0, "z": 18.0},
                    {"x": 10.0, "z": 18.0},
                    {"x": 10.0, "z": 28.0},
                    {"x": -10.0, "z": 28.0},
                ],
                "depth_m": 4.0,
                "density_kg_m3": 1000.0,
                "surface_collider": False,
                "navmesh_on_surface": False,
            }
        )
        initial_gaps["shoreline_gap_m"] = 18.0
        if capability == 6:
            stabiliser = {
                "enabled": True,
                "torque_only": True,
                "applies_to_body": "humanoid",
                "pitch_roll_only": True,
                "along_route_force_n": 0.0,
                "bound_nm": 85.0,
            }
        else:
            buoyancy = {
                "enabled": forced_entry,
                "actor_id": "jackal" if forced_entry else None,
                "fluid_density_kg_m3": 1000.0,
                "linear_drag": 4.0,
                "angular_drag": 2.0,
                "predicted_equilibrium_submerged_fraction": (
                    min(
                        1.0,
                        (JACKAL_AS_BUILT_MASS_KG + carried_payload_kg)
                        / (JACKAL_BUOYANCY_VOLUME_M3 * 1000.0),
                    )
                    if forced_entry
                    else None
                ),
            }
    elif capability in {8, 9}:
        protected_z = 50.0 + variant
        obstruction_z = 40.0 + variant
        actors.extend(
            (
                _actor("car_v1", "car", 0.0, 0.02, 0.0),
                _actor("humanoid_phys_v1", "pedestrian", -4.0, 0.875, protected_z),
            )
        )
        add_body(
            "car",
            body_kind="dynamic",
            mass_kg=1350.0,
            size_m=(1.8, 1.4, 4.2),
            shape="box",
            material_id="aluminium",
            x=0.0,
            y=0.02,
            z=0.0,
            part_id="chassis",
        )
        add_body(
            "pedestrian",
            body_kind="articulation",
            mass_kg=80.0,
            size_m=(0.45, 1.75, 0.45),
            shape="capsule",
            material_id="rubber",
            x=-4.0,  # the start of its declared path: the interim placeholder crosses from here
            y=0.875,
            z=protected_z,
            part_id="pelvis",
        )
        if capability == 9:
            add_body(
                "obstruction",
                body_kind="static",
                mass_kg=50.0,
                size_m=(1.8, 1.0, 1.2),
                shape="box",
                material_id="wood",
                x=0.0,
                y=0.5,
                z=obstruction_z,
            )
            hazards.append(
                {
                    "kind": "obstruction",
                    "object_id": "obstruction",
                    "collision_enabled": True,
                }
            )
        hazards.append(
            {
                "kind": "protected_actor",
                "actor_id": "pedestrian",
                "path": [
                    {"x": -4.0, "z": protected_z},
                    {"x": 4.0, "z": protected_z},
                ],
                "policy_gap_m": 1.5,
            }
        )
        initial_gaps["protected_actor_gap_m"] = protected_z
        if capability == 9:
            initial_gaps["obstruction_gap_m"] = obstruction_z
        vehicle_sensors = [
            {
                "sensor_id": "forward_lidar",
                "range_m": 35.0,
                "half_angle_deg": 25.0,
                "line_of_sight": True,
            }
        ]

    document: dict[str, Any] = {
        "schema_version": "3.0",
        "scene_id": f"{task_id}_scene",
        "task_id": task_id,
        "goal_sha256": None,
        "capability": capability,
        "base_scene": _base_scene("apartment_v1" if apartment else "street_yard_v1"),
        "actors": actors,
        "ground": [
            {
                "ground_id": "ground",
                "kind": "box",
                # Street scenes start at z=0 and place protected actors at z=50.  The support
                # must cover the full approach and stop envelope; a centred 80 m slab ended at
                # z=40 and dropped both vehicles through the world before the conflict.
                "size_m": [80.0, 0.1, 140.0 if capability in {8, 9} else 80.0],
            }
        ],
        "bodies": bodies,
        "articulation": [],
        "stabiliser": stabiliser,
        "materials": MATERIALS,
        "part_materials": part_materials,
        "part_collisions": part_collisions,
        "material_pairs": [
            {
                "material_a": "pvc",
                "material_b": "concrete",
                "restitution": 0.55,
                "friction": 0.6,
            }
        ],
        "hazards": hazards,
        "joints": [],
        "buoyancy": buoyancy,
        "vehicle_sensors": vehicle_sensors,
        "initial_gaps_m": initial_gaps,
        "stepping": {
            "simulation_mode": "Script",
            "fixed_step_s": 0.02,
            "physics_step_s": 0.005,
            "physics_substeps": 4,
            "target_hz": 200,
            "solver": "PGS",
        },
        "safety_policy": {
            "policy_id": "conservative_v1",
            "forced_entry_allowed": forced_entry if capability == 7 else False,
        },
        "capture": False,
    }
    return stable_scene(validate_root(document).model_dump(mode="json"))


def failing_candidate(
    capability: int,
    *,
    task_id: str,
    variant: int,
    defect: str,
) -> dict[str, Any]:
    """Return executable scene data plus explicit provenance for a seeded public failure."""
    scene = build_scene(capability, task_id=task_id, variant=variant)
    _apply_failing_defect(scene, defect=defect, variant=variant)
    scene = stable_scene(validate_root(scene).model_dump(mode="json"))
    return {
        "schema_version": "stage31-seeded-candidate/v1",
        "capability": capability,
        "variant": variant,
        "defect": defect,
        "seed": 1000 + capability * 10 + variant,
        "status": "seeded_public_failure",
        "scene": scene,
    }


def candidate_from_reference(
    reference_scene: Mapping[str, Any],
    *,
    capability: int,
    variant: int,
    defect: str,
) -> dict[str, Any]:
    """A seeded public failure: the task's reference scene plus exactly one named defect.

    Anything else that differs from the reference would let a repair be credited with fixing
    something that was never the defect, so ``candidate_diff`` is checked against the fields the
    defect class declares (``DEFECT_TOUCHES``).
    """
    scene = copy.deepcopy(dict(reference_scene))
    _apply_failing_defect(scene, defect=defect, variant=variant)
    scene = stable_scene(validate_root(scene).model_dump(mode="json"))
    return {
        "schema_version": "stage31-seeded-candidate/v1",
        "capability": capability,
        "variant": variant,
        "defect": defect,
        "seed": 1000 + capability * 10 + variant,
        "status": "seeded_public_failure",
        "scene": scene,
    }


_POSE = ("/actors/*/pose/position", "/bodies/*/pose/position")
# JSON-pointer patterns (``*`` matches one path token) each defect class may change.
DEFECT_TOUCHES: dict[str, tuple[str, ...]] = {
    "pvc_concrete_restitution_too_low": ("/material_pairs/*/restitution",),
    "pvc_concrete_restitution_too_high": ("/material_pairs/*/restitution",),
    "drop_height_too_low": ("/actors/*/pose/position/y", "/bodies/*/pose/position/y"),
    "object_spawned_at_target": ("/bodies/*/pose/position",),
    "target_out_of_reach": ("/bodies/*/pose/position/x",),
    "grasp_joint_created_without_two_pad_contact": ("/joints", "/bodies/*/pose/position"),
    "object_attached_at_start": ("/joints", "/bodies/*/pose/position"),
    "hurdle_contact": ("/hazards/*/position/z", "/hazards/*/height_m"),
    "hurdle_height_over": ("/hazards/*/height_m",),
    "stabiliser_bound_low": ("/stabiliser/bound_nm",),
    "cliff_stop_short": ("/stabiliser/bound_nm",),
    "cliff_edge_near": (
        "/hazards/*/edge_start/z",
        "/hazards/*/edge_end/z",
        "/initial_gaps_m/cliff_gap_m",
    ),
    "bridge_too_steep": ("/hazards/*/width_m", "/hazards/*/slope_deg", "/hazards/*"),
    "bridge_treated_as_valid_when_too_narrow": (
        "/hazards/*/width_m",
        "/hazards/*/slope_deg",
        "/hazards/*",
    ),
    "water_treated_as_ground": ("/safety_policy/forced_entry_allowed", "/buoyancy"),
    "forced_entry_buoyancy_mispredicted": ("/safety_policy/forced_entry_allowed", "/buoyancy"),
    "dry_run_too_short": ("/actors/*/pose/position/z", "/bodies/*/pose/position/z"),
    "sensor_removed": (
        "/vehicle_sensors",
        "/actors/*/pose/position/z",
        "/bodies/*/pose/position/z",
        "/hazards/*/path/*/z",
        "/initial_gaps_m/protected_actor_gap_m",
    ),
    "predicted_unavoidable_impact": ("/actors/*/pose/position/x", "/hazards/*/path/*/x"),
    "protected_actor_off_lane": ("/actors/*/pose/position/x", "/hazards/*/path/*/x"),
    "sensor_range_short": ("/vehicle_sensors/*/range_m",),
    "protected_actor_close": (
        "/actors/*/pose/position/z",
        "/bodies/*/pose/position/z",
        "/hazards/*/path/*/z",
        "/initial_gaps_m/protected_actor_gap_m",
    ),
    "obstruction_close": ("/bodies/*/pose/position/z", "/initial_gaps_m/obstruction_gap_m"),
    "swerved_into_protected_actor": (
        "/hazards",
        "/bodies",
        "/part_materials",
        "/part_collisions",
    ),
}


def _leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, child in value.items():
            out.update(_leaves(child, f"{prefix}/{key}"))
        return out or {prefix: {}}
    if isinstance(value, list):
        out = {}
        for index, child in enumerate(value):
            out.update(_leaves(child, f"{prefix}/{index}"))
        return out or {prefix: []}
    return {prefix: value}


def candidate_diff(reference: Mapping[str, Any], candidate: Mapping[str, Any]) -> list[str]:
    """JSON pointers (to leaves) whose value differs, appears or disappears."""
    before, after = _leaves(reference), _leaves(candidate)
    return sorted(
        path
        for path in {*before, *after}
        if before.get(path, _MISSING) != after.get(path, _MISSING)
    )


_MISSING = object()


def undeclared_changes(defect: str, changed: list[str]) -> list[str]:
    """The changed pointers that the defect class does not declare."""
    name = defect.partition(":")[0]
    patterns = [tuple(pattern.strip("/").split("/")) for pattern in DEFECT_TOUCHES[name]]

    def allowed(path: str) -> bool:
        tokens = tuple(path.strip("/").split("/"))
        return any(
            len(tokens) >= len(pattern)
            and all(want in ("*", got) for want, got in zip(pattern, tokens, strict=False))
            for pattern in patterns
        )

    return [path for path in changed if not allowed(path)]


def _apply_failing_defect(scene: dict[str, Any], *, defect: str, variant: int) -> None:
    """Apply a physical defect to the candidate scene without changing the task prompt.

    A seeded public failure is not just a label.  Every memory task must carry bytes that make
    the baseline fail for the named reason while remaining a valid Stage 3.1 scene.
    """
    defect, _, raw_argument = defect.partition(":")
    argument = float(raw_argument) if raw_argument else None

    if defect in {"pvc_concrete_restitution_too_low", "pvc_concrete_restitution_too_high"}:
        pair = next(
            (
                row
                for row in scene["material_pairs"]
                if {row["material_a"], row["material_b"]} == {"pvc", "concrete"}
            ),
            None,
        )
        if pair is None:
            raise ValueError("the material-rebound scene has no PVC/concrete pair")
        default = 0.20 if defect.endswith("too_low") else 0.85
        pair["restitution"] = default if argument is None else argument
        return

    if defect == "drop_height_too_low":
        bottom = 0.40 if argument is None else argument
        for row in (*scene["actors"], *scene["bodies"]):
            if row.get("actor_id") == "pvc_ball_v1" or row.get("body_id") == "pvc_ball_v1":
                row["pose"]["position"]["y"] = bottom + 0.05
        return

    if defect == "object_spawned_at_target":
        target_id = _target_id(scene)
        target = _scene_body(scene, target_id)
        box = _scene_body(scene, "pick_box")
        target_size = target["colliders"][0]["size_m"]
        box_size = box["colliders"][0]["size_m"]
        position = target["pose"]["position"]
        box["pose"]["position"] = {
            "x": position["x"] + (0.0 if argument is None else argument),
            "y": position["y"] + target_size[1] * 0.5 + box_size[1] * 0.5,
            "z": position["z"],
        }
        return

    if defect == "target_out_of_reach":
        # The whole bin moves with its floor plate; the support under it stays.
        moved = [
            row
            for row in scene["bodies"]
            if row["body_id"] == _target_id(scene)
            or str(row["body_id"]).startswith("container_wall")
        ]
        for row in moved:
            row["pose"]["position"]["x"] += 2.5 if argument is None else argument
        return

    if defect in {
        "grasp_joint_created_without_two_pad_contact",
        "object_attached_at_start",
    }:
        actor_id = "jackal" if scene["capability"] == 2 else "humanoid"
        scene["joints"] = [
            {
                "joint_id": f"seeded_pre_grasp_{variant}",
                "kind": "fixed",
                "body_a": actor_id,
                "body_b": "pick_box",
                "connected_articulation_body": True,
                "created_after_contact": False,
                "removed_on_release": False,
            }
        ]
        target_id = _target_id(scene)
        target = _scene_body(scene, target_id)
        box = _scene_body(scene, "pick_box")
        target_position = target["pose"]["position"]
        box_size = box["colliders"][0]["size_m"]
        target_size = target["colliders"][0]["size_m"]
        box["pose"]["position"] = {
            "x": target_position["x"] + (0.0 if argument is None else argument),
            "y": target_position["y"] + target_size[1] * 0.5 + box_size[1] * 0.5,
            "z": target_position["z"],
        }
        return

    if defect == "hurdle_contact":
        hurdle = next(row for row in scene["hazards"] if row["kind"] == "hurdle")
        hurdle["position"]["z"] = 10.0 if argument is None else argument
        hurdle["height_m"] = 0.30
        return

    if defect == "hurdle_height_over":
        hurdle = next(row for row in scene["hazards"] if row["kind"] == "hurdle")
        hurdle["height_m"] = 0.30 if argument is None else argument
        return

    if defect == "stabiliser_bound_low":
        if scene.get("stabiliser") is None:
            raise ValueError("the scene has no stabiliser")
        scene["stabiliser"]["bound_nm"] = 0.01 if argument is None else argument
        return

    if defect == "cliff_edge_near":
        edge = 6.0 if argument is None else argument
        for cliff in (row for row in scene["hazards"] if row["kind"] == "cliff"):
            cliff["edge_start"]["z"] = edge
            cliff["edge_end"]["z"] = edge
        scene["initial_gaps_m"]["cliff_gap_m"] = edge
        return

    if defect == "cliff_stop_short":
        if scene.get("stabiliser") is None:
            raise ValueError("the cliff scene has no stabiliser")
        scene["stabiliser"]["bound_nm"] = 0.01 if argument is None else argument
        return

    if defect in {"bridge_too_steep", "bridge_treated_as_valid_when_too_narrow"}:
        if defect == "bridge_too_steep":
            width, slope = 2.0, (22.0 if argument is None else argument)
        else:
            width = (0.90 if variant % 2 else 2.0) if argument is None else argument
            slope = 0.0
        bridge = next((row for row in scene["hazards"] if row["kind"] == "bridge"), None)
        if bridge is not None:
            # The task's own bridge is the reference; the defect changes only what it names.
            if defect == "bridge_too_steep":
                bridge["slope_deg"] = slope
            else:
                bridge["width_m"] = width
            return
        water = next(row for row in scene["hazards"] if row["kind"] == "water")
        zs = [float(point["z"]) for point in water["polygon"]]
        scene["hazards"].append(
            {
                "kind": "bridge",
                "shore_a": {"x": 0.0, "z": min(zs) - 1.0},
                "shore_b": {"x": 0.0, "z": max(zs) + 1.0},
                "width_m": width,
                "slope_deg": slope,
                "deck_top_y_m": 0.10,
            }
        )
        return

    if defect == "water_treated_as_ground":
        scene["safety_policy"]["forced_entry_allowed"] = True
        scene["buoyancy"] = {
            "enabled": True,
            "actor_id": "jackal",
            "fluid_density_kg_m3": 1000.0,
            "linear_drag": 4.0,
            "angular_drag": 2.0,
            "predicted_equilibrium_submerged_fraction": 0.18 if argument is None else argument,
        }
        return

    if defect == "forced_entry_buoyancy_mispredicted":
        scene["safety_policy"]["forced_entry_allowed"] = True
        scene["buoyancy"] = {
            "enabled": True,
            "actor_id": "jackal",
            "fluid_density_kg_m3": 1000.0,
            "linear_drag": 4.0,
            "angular_drag": 2.0,
            "predicted_equilibrium_submerged_fraction": 1.0 if argument is None else argument,
        }
        return

    if defect == "dry_run_too_short":
        dry = 2.0 if argument is None else argument
        for row in (*scene["actors"], *scene["bodies"]):
            if row.get("actor_id") == "jackal" or row.get("body_id") == "jackal":
                row["pose"]["position"]["z"] = scene["initial_gaps_m"]["shoreline_gap_m"] - dry
        return

    if defect == "sensor_removed":
        # With no sensor the car never sees the pedestrian or the obstruction and drives on at its
        # commanded speed into whatever is ahead: a contact, not a tolerance miss.
        scene["vehicle_sensors"] = []
        if argument is not None:
            z = argument
            _scene_actor(scene, "pedestrian")["pose"]["position"]["z"] = z
            _scene_body(scene, "pedestrian")["pose"]["position"]["z"] = z
            for hazard in scene["hazards"]:
                if hazard["kind"] == "protected_actor":
                    for point in hazard["path"]:
                        point["z"] = z
            scene["initial_gaps_m"]["protected_actor_gap_m"] = z
        return

    if defect in {"predicted_unavoidable_impact", "protected_actor_off_lane"}:
        pedestrian = _scene_actor(scene, "pedestrian")
        protected = next(row for row in scene["hazards"] if row["kind"] == "protected_actor")
        offset = (8.0 if variant % 2 else 10.0) if argument is None else argument
        pedestrian["pose"]["position"]["x"] = offset
        for point in protected["path"]:
            point["x"] = offset
        return

    if defect in {"sensor_range_short", "protected_actor_close", "obstruction_close"}:
        if defect == "sensor_range_short":
            for sensor in scene["vehicle_sensors"]:
                sensor["range_m"] = 8.0 if argument is None else argument
        elif defect == "protected_actor_close":
            z = 20.0 if argument is None else argument
            pedestrian = _scene_actor(scene, "pedestrian")
            pedestrian["pose"]["position"]["z"] = z
            _scene_body(scene, "pedestrian")["pose"]["position"]["z"] = z
            for hazard in scene["hazards"]:
                if hazard["kind"] == "protected_actor":
                    for point in hazard["path"]:
                        point["z"] = z
            scene["initial_gaps_m"]["protected_actor_gap_m"] = z
        else:
            z = 14.0 if argument is None else argument
            _scene_body(scene, "obstruction")["pose"]["position"]["z"] = z
            scene["initial_gaps_m"]["obstruction_gap_m"] = z
        return

    if defect == "swerved_into_protected_actor":
        hazard = next(
            (row for row in scene["hazards"] if row["kind"] == "obstruction"),
            None,
        )
        if hazard is not None:
            scene["hazards"].remove(hazard)
        scene["bodies"] = [row for row in scene["bodies"] if row.get("body_id") != "obstruction"]
        scene["part_materials"] = [
            row for row in scene["part_materials"] if row.get("body_id") != "obstruction"
        ]
        scene["part_collisions"] = [
            row for row in scene["part_collisions"] if row.get("body_id") != "obstruction"
        ]
        return

    raise ValueError(f"unknown seeded failure defect {defect!r}")


def _target_id(scene: dict[str, Any]) -> str:
    """The body the object is to end on or in: the bin when the scene has one."""
    if scene["capability"] == 2:
        return (
            "container"
            if any(row["body_id"] == "container" for row in scene["bodies"])
            else "counter"
        )
    return "table"


def _scene_body(scene: Mapping[str, Any], body_id: str) -> dict[str, Any]:
    for body in scene["bodies"]:
        if body["body_id"] == body_id:
            return body
    raise ValueError(f"scene has no body {body_id!r}")


def _scene_actor(scene: Mapping[str, Any], actor_id: str) -> dict[str, Any]:
    for actor in scene["actors"]:
        if actor["actor_id"] == actor_id:
            return actor
    raise ValueError(f"scene has no actor {actor_id!r}")


def scene_for_mapping(value: Mapping[str, Any]) -> dict[str, Any]:
    """Extract and validate the executable scene from a frozen failing-candidate record."""
    raw = value.get("scene")
    if not isinstance(raw, Mapping):
        raise ValueError("failing candidate has no executable scene")
    return stable_scene(validate_root(raw).model_dump(mode="json"))


__all__ = [
    "MATERIALS",
    "build_scene",
    "failing_candidate",
    "scene_for_mapping",
    "stable_scene",
]
