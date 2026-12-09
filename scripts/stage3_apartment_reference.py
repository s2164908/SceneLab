"""The draft reference apartment of ``apartment_v1`` (S3-B28): a scene spec and goal on the baked catalogue.

``catalogue/apartment_v1/reference/scene.json`` and ``goal.json`` are written from this script: a hall, a living room, a small
kitchen and a store room (8 x 6 m) with the catalogue's furniture, a Jackal route hall -> living room, a cart crossing the hall,
a hinged store door, a sun through the hall window and three shadowed lights. It is a DRAFT: nothing about door sizes or the layout
is frozen before G1a (operator, 6 Nov 2026). **The door width is one number**, ``door.width_m`` in
``catalogue/apartment_v1/defs.json``, 1.2 m since DEC-49 (every doorway a Jackal route uses; 05 section 4.2's humanoid rule
``max(1.0, 2 r_h + 0.10)`` is met with it); the shell's three doorways, the
kitchen-side threshold and the door leaf asset (its size and hinge) all read it, and nothing else in this script depends on it.
The door-dependent parts are listed in ``DOOR_DEPENDENT``.

    uv run --frozen python scripts/stage3_apartment_reference.py            # write
    uv run --frozen python scripts/stage3_apartment_reference.py --check    # fail if stale
    uv run --frozen python scripts/stage3_apartment_reference.py --door-width 1.3 --out var/ref-1p3   # an alternative width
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
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_root
from scenelab.paths import repo_root

DEFS = Path("catalogue/apartment_v1/defs.json")
CATALOGUE = Path("catalogue/apartment_v1/catalogue.json")
OUT = Path("catalogue/apartment_v1/reference")
PLACEHOLDER_SHA = "0" * 64
PROMPT = (
    "The Jackal carries a parcel from the hall into the living room in late-afternoon light through the west window; "
    "a cleaning cart crosses the hallway on its way to the store room; the robot's shadow should be visible from "
    "the doorway camera."
)
DOOR_DEPENDENT = (
    "shell.openings.door_living, door_kitchen and door_store (width_m)",
    "shell.features.thr_living (width_m)",
    "the catalogue's door_leaf asset: size_m.x = door width - 0.10 m and hinge_offset_x_m = -size_m.x / 2 (so the catalogue hash)",
    "objects.door_store_leaf: its position along the doorway (the doorway centre) is fixed, its swing sweeps one leaf width",
    "the reference routes: the Jackal passes door_living (x = 3, z = 2) and the cart passes door_store (x = 1.5, z = 4)",
    "the layout hash (spec_sha256) and the catalogue hash in template_ref",
)


def v3(x: float, y: float, z: float) -> dict[str, float]:
    return {"x": x, "y": y, "z": z}


def pose(
    x: float, y: float, z: float, yaw: float, pitch: float = 0.0, roll: float = 0.0
) -> dict[str, Any]:
    return {"position": v3(x, y, z), "yaw_deg": yaw, "pitch_deg": pitch, "roll_deg": roll}


def planar(x: float, y: float, z: float, yaw: float) -> dict[str, Any]:
    return {"position": v3(x, y, z), "yaw_deg": yaw}


def rect(x0: float, z0: float, x1: float, z1: float) -> list[dict[str, float]]:
    return [{"x": x0, "z": z0}, {"x": x1, "z": z0}, {"x": x1, "z": z1}, {"x": x0, "z": z1}]


def aabb(x0: float, z0: float, x1: float, z1: float) -> dict[str, float]:
    return {"min_x": x0, "min_z": z0, "max_x": x1, "max_z": z1}


def _obj(
    cat: Catalogue,
    asset_id: str,
    zone: str,
    x: float,
    y: float,
    z: float,
    yaw: float,
    support: dict[str, Any],
    *,
    variant: str | None = None,
    motion: dict[str, Any] | None = None,
) -> dict[str, Any]:
    asset = cat.assets[asset_id]
    render = asset.default_render.model_dump(mode="json")
    if variant is not None:
        render["material_variant"] = variant
    return {
        "asset_id": asset_id,
        "zone_id": zone,
        "transform": {"position": v3(x, y, z), "yaw_deg": yaw, "uniform_scale": 1.0},
        "support": support,
        "physics": asset.default_physics.model_dump(mode="json"),
        "render": render,
        "nav": {"role": asset.default_nav.role},
        "motion": motion or {"kind": "none", "keyframes": []},
    }


FLOOR = {"kind": "floor", "ref_id": None}


def scene(cat: Catalogue, door_width_m: float) -> dict[str, Any]:
    d = round(door_width_m, 4)
    table_h = cat.assets["round_wooden_table_02"].size_m.y
    tv_cabinet_h = cat.assets["cabinet_television"].size_m.y
    upper_depth = cat.assets["kitchen_cabinet_upper"].size_m.z
    return {
        "schema_version": "2.0",
        "scene_id": "apartment_v1_reference_draft",
        "family": "apartment_v1",
        "units": "m",
        "render_pipeline": "URP",
        "seed": 0,
        "template_ref": {
            "template_sha256": PLACEHOLDER_SHA,
            "library_snapshot_sha256": PLACEHOLDER_SHA,
            "catalogue_sha256": cat.sha256(),
        },
        "shell": {
            "kind": "room",
            "rooms": {
                "hall": {"polygon": rect(0, 0, 3, 4), "height_m": 2.6},
                "living": {"polygon": rect(3, 0, 8, 4), "height_m": 2.6},
                "kitchen": {"polygon": rect(3, 4, 8, 6), "height_m": 2.6},
                "store": {"polygon": rect(0, 4, 3, 6), "height_m": 2.6},
            },
            "openings": {
                "door_living": {
                    "wall_ref": {"room_id": "hall", "edge": 1, "offset_m": 2.0},
                    "width_m": d,
                    "height_m": 2.1,
                    "sill_m": 0.0,
                },
                "door_store": {
                    "wall_ref": {"room_id": "hall", "edge": 2, "offset_m": 1.5},
                    "width_m": d,
                    "height_m": 2.1,
                    "sill_m": 0.0,
                },
                "door_kitchen": {
                    "wall_ref": {"room_id": "living", "edge": 2, "offset_m": 4.0},
                    "width_m": d,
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
                "thr_living": {
                    "kind": "threshold",
                    "pose": planar(3.0, 0.0, 2.0, 90.0),
                    "width_m": d,
                    "depth_m": 0.1,
                    "height_m": 0.03,
                },
            },
        },
        "zones": {
            "z_hall": {"aabb_xz": aabb(0, 0, 3, 4), "owner_role": "zone_owner_1"},
            "z_living": {"aabb_xz": aabb(3, 0, 8, 4), "owner_role": "zone_owner_2"},
            "z_kitchen": {"aabb_xz": aabb(3, 4, 8, 6), "owner_role": "zone_owner_3"},
            "z_store": {"aabb_xz": aabb(0, 4, 3, 6), "owner_role": "zone_owner_3"},
        },
        "objects": {
            # hall
            "coat_rack_01": _obj(cat, "coat_rack_standing", "z_hall", 0.4, 0.0, 0.4, 0.0, FLOOR),
            "wall_cabinet_01": _obj(
                cat,
                "kitchen_cabinet_upper",
                "z_hall",
                1.4,
                1.4,
                upper_depth / 2,
                0.0,
                {"kind": "wall", "ref_id": "hall"},
                variant="white",
            ),
            "cart_01": _obj(
                cat,
                "cleaning_cart",
                "z_hall",
                2.2,
                0.0,
                0.7,
                0.0,
                FLOOR,
                motion={
                    "kind": "scripted_path",
                    "keyframes": [
                        {"t_s": 2.0, "position": v3(2.2, 0.0, 0.7), "yaw_deg": 0.0},
                        {"t_s": 10.0, "position": v3(2.2, 0.0, 3.0), "yaw_deg": 0.0},
                        {"t_s": 14.0, "position": v3(1.5, 0.0, 5.0), "yaw_deg": -20.0},
                    ],
                },
            ),
            # the store door's leaf swings open at t = 3 s (the doorway the cart uses)
            "door_store_leaf": _obj(
                cat,
                "door_leaf",
                "z_store",
                1.5,
                0.0,
                4.05,
                0.0,
                FLOOR,
                variant="white",
                motion={
                    "kind": "hinge",
                    "keyframes": [
                        {"t_s": 0.0, "position": None, "yaw_deg": 0.0},
                        {"t_s": 3.0, "position": None, "yaw_deg": 90.0},
                    ],
                },
            ),
            # living room: the TV between two bookcases (the motif), a sofa, a coffee table and an armchair
            "tv_cabinet_01": _obj(
                cat, "cabinet_television", "z_living", 5.1, 0.0, 0.27, 0.0, FLOOR, variant="oak"
            ),
            "tv_01": _obj(
                cat,
                "television_modern",
                "z_living",
                5.1,
                tv_cabinet_h,
                0.27,
                0.0,
                {"kind": "instance", "ref_id": "tv_cabinet_01"},
            ),
            "sofa_01": _obj(cat, "lounge_sofa", "z_living", 7.57, 0.0, 3.0, 270.0, FLOOR),
            "coffee_table_01": _obj(
                cat, "table_coffee", "z_living", 6.4, 0.0, 3.2, 0.0, FLOOR, variant="oak"
            ),
            "armchair_01": _obj(cat, "armchair_01", "z_living", 5.1, 0.0, 3.4, 180.0, FLOOR),
            "floor_lamp_01": _obj(cat, "lamp_round_floor", "z_living", 3.3, 0.0, 0.35, 0.0, FLOOR),
            "plant_01": _obj(cat, "potted_plant", "z_living", 7.6, 0.0, 0.5, 0.0, FLOOR),
            # kitchen: the table with a mug, the units are the motif
            "kitchen_table_01": _obj(
                cat, "round_wooden_table_02", "z_kitchen", 6.4, 0.0, 4.6, 0.0, FLOOR
            ),
            "mug_01": _obj(
                cat,
                "mug",
                "z_kitchen",
                6.4,
                table_h,
                4.6,
                0.0,
                {"kind": "instance", "ref_id": "kitchen_table_01"},
                variant="white",
            ),
            "trashcan_01": _obj(cat, "trashcan", "z_kitchen", 7.7, 0.0, 4.4, 0.0, FLOOR),
        },
        "robots": {
            "jackal_0": {
                "prefab_id": "jackal_ab_v1",
                "driver": "jackal_skid_steer_v1",
                "spawn": planar(1.0, 0.0, 1.5, 70.0),
                "goal": v3(6.5, 0.0, 1.5),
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
                "lamp_living": {
                    "type": "spot",
                    "pose": pose(5.5, 2.5, 2.0, 0.0, 90.0),
                    "attach_to": "world",
                    "range_m": 8.0,
                    "intensity": 5.0,
                    "spot_angle_deg": 70.0,
                    "shadows": "soft",
                },
                "lamp_kitchen": {
                    "type": "point",
                    "pose": pose(5.5, 2.4, 5.0, 0.0),
                    "attach_to": "world",
                    "range_m": 5.0,
                    "intensity": 3.0,
                    "spot_angle_deg": None,
                    "shadows": "hard",
                },
            },
            "urp": {"shadow_distance_m": 25.0, "cascade_count": 2},
            "exposure": {"fixed_ev": 0.0},
        },
        "navigation": {"include_layers": ["shell", "floor", "furniture"]},
        "motifs": {
            # two bookcases flanking the TV cabinet on the living room's north wall
            "living_shelves": {
                "motif": "AgainstWall",
                "anchor_ref": "living",
                "params": {
                    "asset_ids": ["bookcase_open", "bookcase_open"],
                    "edge": 0,
                    "start_offset_m": 0.5,
                    "gap_m": 1.6,
                    "wall_clearance_m": 0.02,
                },
            },
            # the kitchen units along its south wall
            "kitchen_units": {
                "motif": "AgainstWall",
                "anchor_ref": "kitchen",
                "params": {
                    "asset_ids": [
                        "kitchen_fridge_large",
                        "kitchen_cabinet",
                        "kitchen_sink",
                        "kitchen_stove",
                        "kitchen_cabinet",
                    ],
                    "edge": 2,
                    "start_offset_m": 0.3,
                    "gap_m": 0.0,
                    "wall_clearance_m": 0.02,
                },
            },
            # two chairs either side of the kitchen table
            "kitchen_chairs": {
                "motif": "Row",
                "anchor_ref": "kitchen",
                "params": {
                    "asset_id": "chair",
                    "count": 2,
                    "start": v3(5.55, 0.0, 4.6),
                    "direction_yaw_deg": 90.0,
                    "spacing_m": 1.7,
                    "member_yaw_deg": 90.0,
                },
            },
            # a 2 x 2 stack of boxes at the back of the store room
            "store_boxes": {
                "motif": "TileGrid",
                "anchor_ref": "store",
                "params": {
                    "asset_id": "cardboard_box_closed",
                    "origin": v3(2.15, 0.0, 5.15),
                    "rows": 2,
                    "cols": 2,
                    "spacing_x_m": 0.5,
                    "spacing_z_m": 0.5,
                    "yaw_deg": 0.0,
                },
            },
        },
        "presentation_camera": {"pose": pose(-1.5, 4.5, -1.5, 45.0, 35.0), "fov_deg": 60.0},
        "provenance": {"exemplar_ids": [], "asset_ids": []},
    }


def goal() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "goal_id": "5a7f4c1e-3d2b-4c9a-9e61-0b2d3c4e5f61",
        "family": "apartment_v1",
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "hard_constraints": [
            {"kind": "required_entity", "id": "jackal_0", "collection": "robots", "asset_ids": []},
            {
                "kind": "required_entity",
                "id": "cart_01",
                "collection": "objects",
                "asset_ids": ["cleaning_cart"],
            },
            {"kind": "required_entity", "id": "hall", "collection": "rooms", "asset_ids": []},
            {"kind": "required_entity", "id": "living", "collection": "rooms", "asset_ids": []},
            {"kind": "required_entity", "id": "store", "collection": "rooms", "asset_ids": []},
            {
                "kind": "required_entity",
                "id": "west_window",
                "collection": "openings",
                "asset_ids": [],
            },
        ],
        "relations": [
            {"kind": "on", "a": "mug_01", "b": "kitchen_table_01", "c": None, "params": {}},
            {"kind": "on", "a": "tv_01", "b": "tv_cabinet_01", "c": None, "params": {}},
        ],
        "protected_ids": ["jackal_0", "cart_01", "thr_living"],
        "protected_feature_ranges": {"thr_living": {"min": 0.0, "max": 0.05}},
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
                "subject_ids": ["thr_living"],
                "params": {"robot_id": "jackal_0", "max_distance_m": 0.0, "min_count": 1},
            },
            {
                "id": "OB-ROBOT",
                "subject_ids": ["jackal_0"],
                "params": {
                    "prefab_id": "jackal_ab_v1",
                    "start_region": aabb(0.5, 0.5, 2.0, 3.0),
                    "goal_region": aabb(6.0, 1.0, 7.0, 2.0),
                    "payload_required": True,
                },
            },
        ],
        "test_profile": "room/jackal",
        "required_views": ["room_fixed", "doorway_fixed", "chase"],
    }


def _render(model: SceneSpec | GoalSpec) -> bytes:
    return (json.dumps(model.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n").encode()


def build(
    root: Path, door_width_m: float | None = None, catalogue: Path = CATALOGUE
) -> dict[str, bytes]:
    """The two files (name -> bytes), validated against the catalogue (the full v2 root validation, pre-check included)."""
    defs = json.loads((root / DEFS).read_text(encoding="utf-8"))
    width = float(defs["door"]["width_m"]) if door_width_m is None else door_width_m
    cat = Catalogue.model_validate_json((root / catalogue).read_bytes())
    spec = SceneSpec.model_validate(scene(cat, width))
    target = GoalSpec.model_validate(goal())
    validate_root(spec, catalogue=cat, goal=target)
    return {"scene.json": _render(spec), "goal.json": _render(target)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--check", action="store_true", help="fail if the committed files are stale"
    )
    parser.add_argument(
        "--door-width", type=float, default=None, help="override door.width_m (an experiment)"
    )
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE)
    parser.add_argument(
        "--out", type=Path, default=None, help="default: catalogue/apartment_v1/reference"
    )
    args = parser.parse_args(argv)
    root = repo_root()
    files = build(root, args.door_width, args.catalogue)
    out = (args.out if args.out is not None else root / OUT).resolve()
    stale = []
    for name, data in files.items():
        path = out / name
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(str(path))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if stale:
        print("stale: " + ", ".join(stale), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"door_width_m": args.door_width, "written": sorted(files) if not args.check else []}
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
