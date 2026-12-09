"""The draft reference yard of ``street_yard_v1`` (S3-B34): a scene spec and goal on the baked yard catalogue.

``catalogue/street_yard_v1/reference/scene.json`` and ``goal.json`` are written from this script: a 16 x 24 m yard on a 4 x 6 grid of
4 m tiles (a road down the middle between two pavements, a corner of grass), a Jackal route from the west pavement up the road to the east
pavement that crosses a 5 cm curb at right angles on each side (05 section 4.3: every outdoor Jackal route has a curb or ramp),
parked cars, two houses, trees, street lights, bollards, cones and crates beside the route, a pedestrian who walks off the route in
the first five seconds (the scenario mover of OB-MOVE), and the sun at azimuth 135 and elevation 40 degrees. From the start region
the elevated ``yard_fixed`` camera sees the robot drive from about 1 to 14 m away, the camera-distance range of D2 (05 section 4.3).
It is a DRAFT: the layout freezes at G2b with the yard's fixtures.

    uv run --frozen python scripts/stage3_yard_reference.py            # write
    uv run --frozen python scripts/stage3_yard_reference.py --check    # fail if stale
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

CATALOGUE = Path("catalogue/street_yard_v1/catalogue.json")
OUT = Path("catalogue/street_yard_v1/reference")
PLACEHOLDER_SHA = "0" * 64
PROMPT = (
    "The Jackal carries a parcel across the street from the west pavement to the far end of the east pavement in clear "
    "afternoon sun, over the curbs, while a pedestrian steps out of its way; its shadow should stay visible from the "
    "elevated yard camera."
)
TILE_M = 4.0
COLUMNS = ("pavement", "road", "road", "pavement")  # x 0-4, 4-8, 8-12, 12-16
ROWS = 6  # z 0-24
GRASS = {(0, 0), (3, 5)}  # (column, row): grass instead of pavement at two corners


def v3(x: float, y: float, z: float) -> dict[str, float]:
    return {"x": x, "y": y, "z": z}


def planar(x: float, y: float, z: float, yaw: float) -> dict[str, Any]:
    return {"position": v3(x, y, z), "yaw_deg": yaw}


def aabb(x0: float, z0: float, x1: float, z1: float) -> dict[str, float]:
    return {"min_x": x0, "min_z": z0, "max_x": x1, "max_z": z1}


FLOOR = {"kind": "floor", "ref_id": None}


def _obj(
    cat: Catalogue,
    asset_id: str,
    x: float,
    z: float,
    yaw: float,
    *,
    motion: dict[str, Any] | None = None,
    physics_role: str | None = None,
    nav_role: str | None = None,
) -> dict[str, Any]:
    asset = cat.assets[asset_id]
    physics = asset.default_physics.model_dump(mode="json")
    if physics_role is not None:
        physics["role"] = physics_role
    return {
        "asset_id": asset_id,
        "zone_id": "z_yard",
        "transform": {"position": v3(x, 0.0, z), "yaw_deg": yaw, "uniform_scale": 1.0},
        "support": FLOOR,
        "physics": physics,
        "render": asset.default_render.model_dump(mode="json"),
        "nav": {"role": nav_role or asset.default_nav.role},
        "motion": motion or {"kind": "none", "keyframes": []},
    }


def tile_grid() -> dict[str, dict[str, Any]]:
    grid = {}
    for i, kind in enumerate(COLUMNS):
        for j in range(ROWS):
            tile = "grass" if (i, j) in GRASS else kind
            grid[f"c{i:02d}_{j:02d}"] = {"tile_id": tile, "rot_deg": 0}
    return grid


def scene(cat: Catalogue) -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "scene_id": "street_yard_v1_reference_draft",
        "family": "street_yard_v1",
        "units": "m",
        "render_pipeline": "URP",
        "seed": 0,
        "template_ref": {
            "template_sha256": PLACEHOLDER_SHA,
            "library_snapshot_sha256": PLACEHOLDER_SHA,
            "catalogue_sha256": cat.sha256(),
        },
        "shell": {
            "kind": "yard",
            "extent_m": {"x_m": len(COLUMNS) * TILE_M, "z_m": ROWS * TILE_M},
            "tile_grid": tile_grid(),
            "features": {
                # the curbs along the road's edges where the route crosses them (local z is the direction of travel: +x)
                "curb_west": {
                    "pose": planar(4.0, 0.0, 6.0, 90.0),
                    "width_m": 8.0,
                    "depth_m": 0.3,
                    "kind": "curb",
                    "height_m": 0.05,
                },
                "curb_east": {
                    "pose": planar(12.0, 0.0, 14.0, 90.0),
                    "width_m": 8.0,
                    "depth_m": 0.3,
                    "kind": "curb",
                    "height_m": 0.05,
                },
            },
        },
        "zones": {"z_yard": {"aabb_xz": aabb(0.0, 0.0, 16.0, 24.0), "owner_role": "zone_owner_1"}},
        "objects": {
            # parked cars on the road, clear of the route
            "car_sedan": _obj(cat, "sedan", 5.3, 15.0, 0.0),
            "car_suv": _obj(cat, "suv", 10.7, 6.0, 180.0),
            "car_van": _obj(cat, "van", 10.7, 22.0, 180.0),
            # houses at the far west and near east corners
            "house_west": _obj(cat, "building_a", 2.1, 21.35, 90.0),
            "house_east": _obj(cat, "building_c", 13.9, 2.6, 270.0),
            "tree_west": _obj(cat, "tree_default", 1.2, 12.0, 0.0),
            "tree_east": _obj(cat, "tree_oak", 14.8, 12.0, 0.0),
            "light_west": _obj(cat, "street_light", 3.4, 14.0, 90.0),
            "light_east": _obj(cat, "street_light", 12.6, 9.0, 270.0),
            "dumpster_01": _obj(cat, "dumpster", 15.2, 16.0, 270.0),
            "bush_01": _obj(cat, "bush_large", 0.6, 7.0, 0.0),
            # the scenario mover: a pedestrian who crosses the road leg of the route at z = 11 between 1 and 5 s, about 7 s before
            # the Jackal gets there, and waits beside it (OB-MOVE)
            "pedestrian_01": _obj(
                cat,
                "pedestrian",
                9.6,
                11.0,
                270.0,
                motion={
                    "kind": "scripted_path",
                    "keyframes": [
                        {"t_s": 0.0, "position": v3(9.6, 0.0, 11.0), "yaw_deg": 270.0},
                        {"t_s": 1.0, "position": v3(9.6, 0.0, 11.0), "yaw_deg": 270.0},
                        {"t_s": 5.0, "position": v3(6.4, 0.0, 11.0), "yaw_deg": 270.0},
                    ],
                },
            ),
        },
        "robots": {
            "jackal_0": {
                "prefab_id": "jackal_ab_v1",
                "driver": "jackal_skid_steer_v1",
                # east across the west curb at right angles, up the road, east across the east curb at right angles (a curb
                # crossed obliquely slowed the first run's Jackal to a crawl, yard-ref-r1), at 0.7 m/s with the loaded robot's
                # centre of mass 0.15 m high, T5's non-tipping case: at 1.0 m/s with it 0.3 m high the Jackal flipped backward on
                # the 5 cm curb on 3 of 3 seeds (yard-ref-r2; T5 climbs a 5 cm curb at 0.5 m/s with no payload)
                "spawn": planar(2.0, 0.0, 8.0, 90.0),
                "goal": v3(14.0, 0.0, 14.0),
                "waypoints": [v3(6.0, 0.0, 8.0), v3(10.0, 0.0, 14.0)],
                "max_speed_m_s": 0.7,
                "payload": {"mass_kg": 2.0, "com_height_m": 0.15},
                "params": {"base_offset_m": None, "wheel_friction": 1.0},
                "render": {"cast_shadows": "on"},
            }
        },
        "lighting": {
            "mode": "realtime_only",
            "sun": {
                "azimuth_deg": 135.0,
                "elevation_deg": 40.0,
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
                    "start": v3(3.6, 0.0, 15.5),
                    "direction_yaw_deg": 0.0,
                    "spacing_m": 1.5,
                    "member_yaw_deg": 0.0,
                },
            },
            "cones": {
                "motif": "Row",
                "anchor_ref": "z_yard",
                "params": {
                    "asset_id": "traffic_cone",
                    "count": 3,
                    "start": v3(7.0, 0.0, 19.0),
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
                    "origin": v3(1.0, 0.0, 16.0),
                    "rows": 2,
                    "cols": 1,
                    "spacing_x_m": 1.0,
                    "spacing_z_m": 1.0,
                    "yaw_deg": 0.0,
                },
            },
        },
        "presentation_camera": {
            "pose": {
                "position": v3(8.0, 14.0, -6.0),
                "yaw_deg": 0.0,
                "pitch_deg": 45.0,
                "roll_deg": 0.0,
            },
            "fov_deg": 55.0,
        },
        "provenance": {"exemplar_ids": [], "asset_ids": []},
    }


def goal() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "goal_id": "7c1d2e3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f",
        "family": "street_yard_v1",
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "hard_constraints": [
            {"kind": "required_entity", "id": "jackal_0", "collection": "robots", "asset_ids": []},
            {
                "kind": "required_entity",
                "id": "pedestrian_01",
                "collection": "objects",
                "asset_ids": ["pedestrian"],
            },
            {
                "kind": "required_entity",
                "id": "curb_west",
                "collection": "features",
                "asset_ids": [],
            },
            {
                "kind": "required_entity",
                "id": "curb_east",
                "collection": "features",
                "asset_ids": [],
            },
        ],
        "relations": [],
        "protected_ids": ["jackal_0", "pedestrian_01", "curb_west", "curb_east"],
        "protected_feature_ranges": {
            "curb_west": {"min": 0.0, "max": 0.08},
            "curb_east": {"min": 0.0, "max": 0.08},
        },
        "dynamic_requirements": [
            {"kind": "arrival", "robot_id": "jackal_0", "within_s": 30.0},
            {"kind": "light_fixed", "light_ids": ["sun"]},
        ],
        "obligations": [
            {"id": "OB-MOVE", "subject_ids": ["pedestrian_01"], "params": {"robot_id": "jackal_0"}},
            {
                "id": "OB-LIGHT",
                "subject_ids": ["sun"],
                "params": {"light_poses": {}, "sun": {"azimuth_deg": 135.0, "elevation_deg": 40.0}},
            },
            {"id": "OB-SHADOW", "subject_ids": ["jackal_0"], "params": {"camera": "yard_fixed"}},
            {
                "id": "OB-PROX",
                "subject_ids": ["curb_west"],
                "params": {"robot_id": "jackal_0", "max_distance_m": 0.0, "min_count": 1},
            },
            {
                "id": "OB-ROBOT",
                "subject_ids": ["jackal_0"],
                "params": {
                    "prefab_id": "jackal_ab_v1",
                    "start_region": aabb(1.0, 7.0, 3.0, 9.0),
                    "goal_region": aabb(13.0, 13.0, 15.0, 15.0),
                    "payload_required": True,
                },
            },
        ],
        "test_profile": "yard/jackal",
        "required_views": ["yard_fixed", "gate_fixed", "chase"],
    }


def _render(model: SceneSpec | GoalSpec) -> bytes:
    return (json.dumps(model.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n").encode()


def build(root: Path, catalogue: Path = CATALOGUE) -> dict[str, bytes]:
    """The two files (name -> bytes), validated against the catalogue (the full v2 root validation, pre-check included)."""
    cat = Catalogue.model_validate_json((root / catalogue).read_bytes())
    spec = SceneSpec.model_validate(scene(cat))
    target = GoalSpec.model_validate(goal())
    validate_root(spec, catalogue=cat, goal=target)
    return {"scene.json": _render(spec), "goal.json": _render(target)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--check", action="store_true", help="fail if the committed files are stale"
    )
    args = parser.parse_args(argv)
    root = repo_root()
    files = build(root)
    out = root / OUT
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
    print(json.dumps({"written": sorted(files) if not args.check else []}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
