"""Write (or ``--check``) the SceneSpec v2 development fixtures under ``fixtures/v2/``.

The canonical scenes are the contract fixtures the C# DTO round-trips (S3-B23,
``SceneSpecV2Dto_RoundTrips_CanonicalFixture``).  Together they use every shell kind the v2
builder builds (room, yard), every feature kind, every motif, every motion kind, both robots and
every support kind.  The catalogues are development placeholders (``placeholder: true``): asset and
robot sizes are estimates until the catalogue is frozen at W4, and the template and snapshot hashes
are all-zero until E2's v2 template exists.  This script is the fixtures' source: edit it, not the
JSON, then run it and commit both.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import fixtures_dir

PLACEHOLDER_SHA = "0" * 64
APARTMENT_PROMPT = (
    "The Jackal carries a parcel from the hall to the kitchen in late-afternoon light through the "
    "west window; a cleaning cart crosses the hallway on its way to the store room; the robot's "
    "shadow should be visible from the doorway camera."
)
YARD_PROMPT = (
    "A walking figure crosses the yard from the south gate to the far corner, stepping over the "
    "low curb, while a pedestrian walks across the yard and the north gate swings open."
)


def v3(x: float, y: float, z: float) -> dict[str, float]:
    return {"x": x, "y": y, "z": z}


def pose(
    x: float, y: float, z: float, yaw: float, pitch: float = 0.0, roll: float = 0.0
) -> dict[str, Any]:
    return {"position": v3(x, y, z), "yaw_deg": yaw, "pitch_deg": pitch, "roll_deg": roll}


def planar(x: float, y: float, z: float, yaw: float) -> dict[str, Any]:
    return {"position": v3(x, y, z), "yaw_deg": yaw}


def asset(
    size: tuple[float, float, float],
    variants: list[str],
    role: str,
    mass: float,
    material: str,
    nav: str,
    tier: str = "tier1",
    hinge: float | None = None,
) -> dict[str, Any]:
    return {
        "hinge_offset_x_m": hinge,
        "size_m": {"x": size[0], "y": size[1], "z": size[2]},
        "material_variants": variants,
        "default_physics": {"role": role, "mass_kg": mass, "material": material},
        "default_render": {
            "cast_shadows": "on",
            "receive_shadows": True,
            "material_variant": variants[0],
        },
        "default_nav": {"role": nav},
        "licence_tier": tier,
    }


PHYSICS_MATERIALS = {
    "wood_v1": {"dynamic_friction": 0.5, "static_friction": 0.6, "bounciness": 0.0},
    "metal_v1": {"dynamic_friction": 0.4, "static_friction": 0.5, "bounciness": 0.0},
    "ceramic_v1": {"dynamic_friction": 0.5, "static_friction": 0.6, "bounciness": 0.1},
    "rubber_v1": {"dynamic_friction": 0.9, "static_friction": 1.0, "bounciness": 0.2},
}
ROBOT_PREFABS = {
    # Jackal: 0.42 m wide with wheels (05 §5.1), so the straight corridor is 0.21 + 0.05 = 0.26 m.
    "jackal_ab_v1": {
        "half_width_m": 0.21,
        "length_m": 0.51,
        "height_m": 0.25,
        "drivers": ["jackal_skid_steer_v1", "jackal_wheelcollider_v1", "jackal_kinematic_v1"],
    },
    # Humanoid avatar: the body half-width is a placeholder until smoke test T9 measures r_h.
    "humanoid_kin_v1": {
        "half_width_m": 0.25,
        "length_m": 0.3,
        "height_m": 1.8,
        "drivers": ["humanoid_navmesh_cc_v1"],
    },
}


def apartment_catalogue() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "catalogue_id": "apartment_dev_v0",
        "family": "apartment_v1",
        "placeholder": True,
        "assets": {
            "kitchen_table": asset(
                (1.2, 0.75, 0.8), ["oak", "white"], "static", 30.0, "wood_v1", "obstacle_static"
            ),
            "chair": asset(
                (0.45, 0.9, 0.45),
                ["oak", "black"],
                "dynamic_prop",
                5.0,
                "wood_v1",
                "obstacle_static",
            ),
            "mug": asset(
                (0.1, 0.12, 0.1), ["white", "blue"], "dynamic_prop", 0.3, "ceramic_v1", "ignored"
            ),
            "cleaning_cart": asset(
                (0.6, 0.9, 1.0), ["grey"], "kinematic_mover", 25.0, "metal_v1", "obstacle_static"
            ),
            "kitchen_counter": asset(
                (1.0, 0.9, 0.6), ["white", "oak"], "static", 60.0, "wood_v1", "obstacle_static"
            ),
            "fridge": asset(
                (0.7, 1.8, 0.65), ["white", "steel"], "static", 70.0, "metal_v1", "obstacle_static"
            ),
            "wall_shelf": asset((0.8, 0.3, 0.25), ["oak"], "static", 4.0, "wood_v1", "ignored"),
            "door_leaf": asset(
                (0.9, 2.0, 0.05),
                ["white"],
                "kinematic_mover",
                15.0,
                "wood_v1",
                "obstacle_carving",
                hinge=-0.45,
            ),
            "planter": asset(
                (0.5, 0.8, 0.5), ["terracotta"], "static", 20.0, "ceramic_v1", "obstacle_static"
            ),
        },
        "physics_materials": PHYSICS_MATERIALS,
        "tiles": [],
        "tile_size_m": None,
        "pipe_materials": [],
        "robot_prefabs": ROBOT_PREFABS,
        "layers": ["shell", "floor", "furniture"],
    }


def yard_catalogue() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "catalogue_id": "street_yard_dev_v0",
        "family": "street_yard_v1",
        "placeholder": True,
        "assets": {
            "parked_car": asset(
                (1.8, 1.5, 4.2), ["red", "blue"], "static", 1200.0, "metal_v1", "obstacle_static"
            ),
            "pedestrian": asset(
                (0.5, 1.8, 0.4),
                ["casual"],
                "kinematic_mover",
                70.0,
                "rubber_v1",
                "obstacle_carving",
                "ucl",
            ),
            "bollard": asset(
                (0.2, 1.0, 0.2), ["grey"], "static", 40.0, "metal_v1", "obstacle_static"
            ),
            "gate_leaf": asset(
                (1.5, 1.2, 0.05),
                ["green"],
                "kinematic_mover",
                30.0,
                "metal_v1",
                "obstacle_carving",
                hinge=-0.75,
            ),
            "crate": asset(
                (0.6, 0.6, 0.6), ["wood"], "dynamic_prop", 8.0, "wood_v1", "obstacle_static"
            ),
        },
        "physics_materials": PHYSICS_MATERIALS,
        "tiles": ["pavement", "road_straight", "road_corner", "grass"],
        "tile_size_m": 2.0,
        "pipe_materials": [],
        "robot_prefabs": ROBOT_PREFABS,
        "layers": ["shell", "floor", "furniture"],
    }


def _obj(
    asset_id: str,
    zone: str,
    x: float,
    y: float,
    z: float,
    yaw: float,
    support: dict[str, Any],
    cat: dict[str, Any],
    *,
    motion: dict[str, Any] | None = None,
    nav: str | None = None,
) -> dict[str, Any]:
    a = cat["assets"][asset_id]
    return {
        "asset_id": asset_id,
        "zone_id": zone,
        "transform": {"position": v3(x, y, z), "yaw_deg": yaw, "uniform_scale": 1.0},
        "support": support,
        "physics": dict(a["default_physics"]),
        "render": dict(a["default_render"]),
        "nav": {"role": nav or a["default_nav"]["role"]},
        "motion": motion or {"kind": "none", "keyframes": []},
    }


def apartment_scene(cat_sha: str) -> dict[str, Any]:
    cat = apartment_catalogue()
    floor = {"kind": "floor", "ref_id": None}
    return {
        "schema_version": "2.0",
        "scene_id": "apartment_canonical",
        "family": "apartment_v1",
        "units": "m",
        "render_pipeline": "URP",
        "seed": 0,
        "template_ref": {
            "template_sha256": PLACEHOLDER_SHA,
            "library_snapshot_sha256": PLACEHOLDER_SHA,
            "catalogue_sha256": cat_sha,
        },
        "shell": {
            "kind": "room",
            "rooms": {
                "hall": {
                    "polygon": [
                        {"x": 0, "z": 0},
                        {"x": 3, "z": 0},
                        {"x": 3, "z": 4},
                        {"x": 0, "z": 4},
                    ],
                    "height_m": 2.6,
                },
                "kitchen": {
                    "polygon": [
                        {"x": 3, "z": 0},
                        {"x": 7, "z": 0},
                        {"x": 7, "z": 4},
                        {"x": 3, "z": 4},
                    ],
                    "height_m": 2.6,
                },
                "store": {
                    "polygon": [
                        {"x": 0, "z": 4},
                        {"x": 3, "z": 4},
                        {"x": 3, "z": 6},
                        {"x": 0, "z": 6},
                    ],
                    "height_m": 2.6,
                },
            },
            "openings": {
                "door_kitchen": {  # the Jackal's route: 1.2 m since DEC-49 (1.0 m before)
                    "wall_ref": {"room_id": "hall", "edge": 1, "offset_m": 2.0},
                    "width_m": 1.2,
                    "height_m": 2.1,
                    "sill_m": 0.0,
                },
                "door_store": {  # 1.2 m since DEC-49, as every door of the reference apartment
                    "wall_ref": {"room_id": "hall", "edge": 2, "offset_m": 1.5},
                    "width_m": 1.2,
                    "height_m": 2.1,
                    "sill_m": 0.0,
                },
                "west_window": {
                    "wall_ref": {"room_id": "hall", "edge": 3, "offset_m": 2.0},
                    "width_m": 1.2,
                    "height_m": 1.2,
                    "sill_m": 0.9,
                },
            },
            "features": {
                "thr_kitchen": {
                    "kind": "threshold",
                    "pose": planar(3.0, 0.0, 2.0, 90.0),
                    "width_m": 1.2,  # the doorway's width (DEC-49)
                    "depth_m": 0.1,
                    "height_m": 0.03,
                },
            },
        },
        "zones": {
            "z_hall": {
                "aabb_xz": {"min_x": 0, "min_z": 0, "max_x": 3, "max_z": 4},
                "owner_role": "zone_owner_1",
            },
            "z_kitchen": {
                "aabb_xz": {"min_x": 3, "min_z": 0, "max_x": 7, "max_z": 4},
                "owner_role": "zone_owner_2",
            },
            "z_store": {
                "aabb_xz": {"min_x": 0, "min_z": 4, "max_x": 3, "max_z": 6},
                "owner_role": "zone_owner_3",
            },
        },
        "objects": {
            "table_01": _obj(
                "kitchen_table",
                "z_kitchen",
                5.5,
                0.0,
                3.2,
                0.0,
                {"kind": "floor", "ref_id": "kitchen"},
                cat,
            ),
            "chair_01": _obj("chair", "z_kitchen", 5.5, 0.0, 2.55, 180.0, floor, cat),
            "mug_01": _obj(
                "mug",
                "z_kitchen",
                5.5,
                0.75,
                3.2,
                0.0,
                {"kind": "instance", "ref_id": "table_01"},
                cat,
            ),
            "shelf_01": _obj(
                "wall_shelf",
                "z_hall",
                0.13,
                1.4,
                1.0,
                90.0,
                {"kind": "wall", "ref_id": "hall"},
                cat,
            ),
            "cart_01": _obj(
                "cleaning_cart",
                "z_hall",
                2.2,
                0.0,
                0.7,
                0.0,
                floor,
                cat,
                motion={
                    "kind": "scripted_path",
                    "keyframes": [
                        {"t_s": 2.0, "position": v3(2.2, 0.0, 0.7), "yaw_deg": 0.0},
                        {"t_s": 10.0, "position": v3(2.2, 0.0, 3.0), "yaw_deg": 0.0},
                        {"t_s": 14.0, "position": v3(1.5, 0.0, 5.0), "yaw_deg": -20.0},
                    ],
                },
            ),
            "door_01": _obj(
                "door_leaf",
                "z_store",
                1.5,
                0.0,
                4.05,
                0.0,
                floor,
                cat,
                motion={
                    "kind": "hinge",
                    "keyframes": [
                        {"t_s": 0.0, "position": None, "yaw_deg": 0.0},
                        {"t_s": 3.0, "position": None, "yaw_deg": 90.0},
                    ],
                },
            ),
        },
        "robots": {
            "jackal_0": {
                "prefab_id": "jackal_ab_v1",
                "driver": "jackal_skid_steer_v1",
                "spawn": planar(1.0, 0.0, 1.5, 70.0),
                "goal": v3(6.0, 0.0, 1.5),
                "waypoints": [v3(2.5, 0.0, 2.0), v3(3.5, 0.0, 2.0)],
                "max_speed_m_s": 0.8,
                "payload": {"mass_kg": 2.0, "com_height_m": 0.3},
                "params": {"base_offset_m": None, "wheel_friction": 1.0},
                "render": {"cast_shadows": "on"},
            }
        },
        "lighting": {
            "mode": "realtime_only",
            "sun": {
                "azimuth_deg": 250.0,
                "elevation_deg": 30.0,
                "intensity": 1.2,
                "shadows": "soft",
                "attach_to": "world",
            },
            "lights": {
                "lamp_hall": {
                    "type": "point",
                    "pose": pose(1.5, 2.4, 2.0, 0.0),
                    "attach_to": "world",
                    "range_m": 6.0,
                    "intensity": 3.0,
                    "spot_angle_deg": None,
                    "shadows": "hard",
                },
                "lamp_kitchen": {
                    "type": "spot",
                    "pose": pose(5.0, 2.5, 2.0, 0.0, 90.0),
                    "attach_to": "world",
                    "range_m": 8.0,
                    "intensity": 5.0,
                    "spot_angle_deg": 60.0,
                    "shadows": "soft",
                },
            },
            "urp": {"shadow_distance_m": 25.0, "cascade_count": 2},
            "exposure": {"fixed_ev": 0.0},
        },
        "navigation": {"include_layers": ["shell", "floor", "furniture"]},
        "motifs": {
            "kitchen_units": {
                "motif": "AgainstWall",
                "anchor_ref": "kitchen",
                "params": {
                    "asset_ids": ["kitchen_counter", "kitchen_counter", "fridge"],
                    "edge": 0,
                    "start_offset_m": 1.0,
                    "gap_m": 0.0,
                    "wall_clearance_m": 0.02,
                },
            }
        },
        "presentation_camera": {"pose": pose(-1.0, 3.0, -1.0, 45.0, 30.0), "fov_deg": 60.0},
        "provenance": {"exemplar_ids": [], "asset_ids": []},
    }


def apartment_headlamp_scene(cat_sha: str) -> dict[str, Any]:
    """The canonical apartment with one more light, a spot attached to the Jackal: the lights of a robot's body follow it
    (``Episode_LightsAttachedToARobotMoveWithIt``; every other fixture attaches lights to the world only)."""
    doc = apartment_scene(cat_sha)
    doc["scene_id"] = "apartment_headlamp"
    doc["lighting"]["lights"]["lamp_jackal"] = {
        "type": "spot",
        "pose": pose(1.0, 0.6, 1.5, 70.0, 20.0),
        "attach_to": "jackal_0",
        "range_m": 4.0,
        "intensity": 2.0,
        "spot_angle_deg": 60.0,
        "shadows": "soft",
    }
    return doc


def apartment_goal() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "goal_id": "5a7f4c1e-3d2b-4c9a-9e61-0b2d3c4e5f60",
        "family": "apartment_v1",
        "prompt_sha256": hashlib.sha256(APARTMENT_PROMPT.encode()).hexdigest(),
        "hard_constraints": [
            {"kind": "required_entity", "id": "jackal_0", "collection": "robots", "asset_ids": []},
            {
                "kind": "required_entity",
                "id": "cart_01",
                "collection": "objects",
                "asset_ids": ["cleaning_cart"],
            },
            {"kind": "required_entity", "id": "hall", "collection": "rooms", "asset_ids": []},
            {"kind": "required_entity", "id": "kitchen", "collection": "rooms", "asset_ids": []},
            {"kind": "required_entity", "id": "store", "collection": "rooms", "asset_ids": []},
            {
                "kind": "required_entity",
                "id": "west_window",
                "collection": "openings",
                "asset_ids": [],
            },
        ],
        "relations": [
            {"kind": "on", "a": "mug_01", "b": "table_01", "c": None, "params": {}},
            {
                "kind": "near",
                "a": "chair_01",
                "b": "table_01",
                "c": None,
                "params": {"max_distance_m": 1.0},
            },
        ],
        "protected_ids": ["jackal_0", "cart_01", "thr_kitchen"],
        "protected_feature_ranges": {"thr_kitchen": {"min": 0.0, "max": 0.05}},
        "dynamic_requirements": [
            {"kind": "arrival", "robot_id": "jackal_0", "within_s": 30.0},
            {"kind": "light_fixed", "light_ids": ["sun"]},
        ],
        "obligations": [
            {"id": "OB-MOVE", "subject_ids": ["cart_01"], "params": {"robot_id": "jackal_0"}},
            {
                "id": "OB-LIGHT",
                "subject_ids": ["sun"],
                "params": {"light_poses": {}, "sun": {"azimuth_deg": 250.0, "elevation_deg": 30.0}},
            },
            {"id": "OB-SHADOW", "subject_ids": ["jackal_0"], "params": {"camera": "doorway_fixed"}},
            {
                "id": "OB-PROX",
                "subject_ids": ["thr_kitchen"],
                "params": {"robot_id": "jackal_0", "max_distance_m": 0.0, "min_count": 1},
            },
            {
                "id": "OB-ROBOT",
                "subject_ids": ["jackal_0"],
                "params": {
                    "prefab_id": "jackal_ab_v1",
                    "start_region": {"min_x": 0.5, "min_z": 0.5, "max_x": 2.0, "max_z": 3.0},
                    "goal_region": {"min_x": 5.5, "min_z": 1.0, "max_x": 6.5, "max_z": 2.0},
                    "payload_required": True,
                },
            },
        ],
        "test_profile": "room/jackal",
        "required_views": ["room_fixed", "doorway_fixed", "chase"],
    }


def yard_scene(cat_sha: str) -> dict[str, Any]:
    cat = yard_catalogue()
    floor = {"kind": "floor", "ref_id": None}
    tiles = {}
    for i in range(4):
        for j in range(6):
            tiles[f"c{i:02d}_{j:02d}"] = {
                "tile_id": "road_straight" if i == 1 else "pavement",
                "rot_deg": 90 if i == 1 else 0,
            }
    return {
        "schema_version": "2.0",
        "scene_id": "street_yard_canonical",
        "family": "street_yard_v1",
        "units": "m",
        "render_pipeline": "URP",
        "seed": 0,
        "template_ref": {
            "template_sha256": PLACEHOLDER_SHA,
            "library_snapshot_sha256": PLACEHOLDER_SHA,
            "catalogue_sha256": cat_sha,
        },
        "shell": {
            "kind": "yard",
            "extent_m": {"x_m": 8.0, "z_m": 12.0},
            "tile_grid": tiles,
            "features": {
                "curb_1": {
                    "kind": "curb",
                    "pose": planar(2.0, 0.0, 5.0, 0.0),
                    "width_m": 4.0,
                    "depth_m": 0.3,
                    "height_m": 0.05,
                },
                "ramp_1": {
                    "kind": "ramp",
                    "pose": planar(6.5, 0.0, 6.0, 0.0),
                    "width_m": 1.5,
                    "depth_m": 2.0,
                    "slope_deg": 10.0,
                },
            },
        },
        "zones": {
            "z_yard": {
                "aabb_xz": {"min_x": 0, "min_z": 0, "max_x": 8, "max_z": 12},
                "owner_role": "zone_owner_1",
            }
        },
        "objects": {
            "car_01": _obj("parked_car", "z_yard", 6.5, 0.0, 2.5, 0.0, floor, cat),
            "pedestrian_01": _obj(
                "pedestrian",
                "z_yard",
                6.5,
                0.0,
                9.0,
                270.0,
                floor,
                cat,
                motion={
                    "kind": "scripted_path",
                    "keyframes": [
                        {"t_s": 3.0, "position": v3(6.5, 0.0, 9.0), "yaw_deg": 270.0},
                        {"t_s": 15.0, "position": v3(2.0, 0.0, 9.0), "yaw_deg": 270.0},
                    ],
                },
            ),
            "gate_01": _obj(
                "gate_leaf",
                "z_yard",
                4.0,
                0.0,
                11.0,
                90.0,
                floor,
                cat,
                motion={
                    "kind": "hinge",
                    "keyframes": [
                        {"t_s": 0.0, "position": None, "yaw_deg": 90.0},
                        {"t_s": 5.0, "position": None, "yaw_deg": 0.0},
                    ],
                },
            ),
        },
        "robots": {
            "hum_0": {
                "prefab_id": "humanoid_kin_v1",
                "driver": "humanoid_navmesh_cc_v1",
                "spawn": planar(1.0, 0.0, 1.0, 0.0),
                "goal": v3(6.0, 0.0, 10.0),
                "waypoints": [v3(1.0, 0.0, 6.0)],
                "max_speed_m_s": 1.2,
                "payload": {"mass_kg": 0.0, "com_height_m": 0.0},
                "params": {"base_offset_m": 0.0, "wheel_friction": None},
                "render": {"cast_shadows": "on"},
            }
        },
        "lighting": {
            "mode": "realtime_only",
            "sun": {
                "azimuth_deg": 120.0,
                "elevation_deg": 45.0,
                "intensity": 1.5,
                "shadows": "soft",
                "attach_to": "world",
            },
            "lights": {},
            "urp": {"shadow_distance_m": 40.0, "cascade_count": 4},
            "exposure": {"fixed_ev": 0.5},
        },
        "navigation": {"include_layers": ["shell", "floor", "furniture"]},
        "motifs": {
            "bollards": {
                "motif": "Row",
                "anchor_ref": "z_yard",
                "params": {
                    "asset_id": "bollard",
                    "count": 3,
                    "start": v3(3.0, 0.0, 1.0),
                    "direction_yaw_deg": 0.0,
                    "spacing_m": 1.0,
                    "member_yaw_deg": 0.0,
                },
            },
            "crates": {
                "motif": "TileGrid",
                "anchor_ref": "z_yard",
                "params": {
                    "asset_id": "crate",
                    "origin": v3(2.5, 0.0, 10.5),
                    "rows": 2,
                    "cols": 2,
                    "spacing_x_m": 0.8,
                    "spacing_z_m": 0.8,
                    "yaw_deg": 0.0,
                },
            },
        },
        "presentation_camera": {"pose": pose(4.0, 8.0, -4.0, 0.0, 40.0), "fov_deg": 50.0},
        "provenance": {"exemplar_ids": [], "asset_ids": []},
    }


def yard_goal() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "goal_id": "8c1d2e3f-4a5b-4c6d-8e7f-901a2b3c4d5e",
        "family": "street_yard_v1",
        "prompt_sha256": hashlib.sha256(YARD_PROMPT.encode()).hexdigest(),
        "hard_constraints": [
            {"kind": "required_entity", "id": "hum_0", "collection": "robots", "asset_ids": []},
            {
                "kind": "required_entity",
                "id": "pedestrian_01",
                "collection": "objects",
                "asset_ids": ["pedestrian"],
            },
            {"kind": "required_entity", "id": "curb_1", "collection": "features", "asset_ids": []},
        ],
        "relations": [],
        "protected_ids": ["hum_0", "pedestrian_01", "gate_01", "curb_1"],
        "protected_feature_ranges": {"curb_1": {"min": 0.0, "max": 0.12}},
        "dynamic_requirements": [{"kind": "arrival", "robot_id": "hum_0", "within_s": 30.0}],
        "obligations": [
            {
                "id": "OB-MOVE",
                "subject_ids": ["pedestrian_01"],
                "params": {"robot_id": "hum_0"},
            },
            {
                "id": "OB-PROX",
                "subject_ids": ["curb_1"],
                "params": {"robot_id": "hum_0", "max_distance_m": 0.0, "min_count": 1},
            },
            {
                "id": "OB-ROBOT",
                "subject_ids": ["hum_0"],
                "params": {
                    "prefab_id": "humanoid_kin_v1",
                    "start_region": {"min_x": 0.5, "min_z": 0.5, "max_x": 1.5, "max_z": 1.5},
                    "goal_region": {"min_x": 5.5, "min_z": 9.5, "max_x": 6.5, "max_z": 10.5},
                    "payload_required": False,
                },
            },
        ],
        "test_profile": "yard/humanoid",
        "required_views": ["yard_fixed", "gate_fixed", "chase"],
    }


def carving_patch() -> dict[str, Any]:
    """The worked repair of 03 §5.2 step 6: make the protected cart carve the NavMesh."""
    return {
        "schema_version": "2.0",
        "parent_id": "0f1e2d3c-4b5a-4968-8776-655443322110",
        "declared_events": ["NAV_ROLE_CHANGED"],
        "ops": [
            {"op": "replace", "path": "/objects/cart_01/nav/role", "value": "obstacle_carving"}
        ],
    }


def _render(data: Any) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def build() -> dict[Path, bytes]:
    root = fixtures_dir() / "v2"
    apt_cat = Catalogue.model_validate(apartment_catalogue())
    yard_cat = Catalogue.model_validate(yard_catalogue())
    files: dict[Path, Any] = {
        root / "catalogues" / "apartment_dev.json": apt_cat,
        root / "catalogues" / "street_yard_dev.json": yard_cat,
        root / "scenes" / "apartment_canonical.json": SceneSpec.model_validate(
            apartment_scene(apt_cat.sha256())
        ),
        root / "scenes" / "apartment_headlamp.json": SceneSpec.model_validate(
            apartment_headlamp_scene(apt_cat.sha256())
        ),
        root / "scenes" / "street_yard_canonical.json": SceneSpec.model_validate(
            yard_scene(yard_cat.sha256())
        ),
        root / "goals" / "apartment_canonical.json": GoalSpec.model_validate(apartment_goal()),
        root / "goals" / "street_yard_canonical.json": GoalSpec.model_validate(yard_goal()),
        root / "patches" / "apartment_carving.json": ScenePatch.model_validate(carving_patch()),
    }
    return {path: _render(model.model_dump(mode="json")) for path, model in files.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a fixture is stale")
    args = parser.parse_args(argv)
    stale = []
    for path, data in build().items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(str(path))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if stale:
        print("stale fixtures:\n  " + "\n  ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
