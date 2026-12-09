"""Reference variants of the draft apartment for the defect fixtures that the reference itself cannot express (S3-B33).

The draft reference (``catalogue/apartment_v1/reference``) has one Jackal route (hall to living room through ``door_living``), one threshold and a hinged store door that the Jackal never meets. Three of the defects of 05 section 9.2 need
more than the reference offers: D10a and D10b need a ramp on the Jackal's route (a 20 and a 15 degree slope), D4 needs the Jackal's route through the hinged store door with an alternative route for the clean control. Following the manager's decision
(19 Oct), the draft reference is NOT changed for them: each variant here is derived from the reference by a documented diff (``variants/<name>/DIFF.json``: ordered operations on the scene and on the goal, each with the reason) and
written, validated by the full v2 root validation (pre-check included) as a clean root, to

    fixtures/v2/apartment_v1/variants/<name>/{scene.json, goal.json, DIFF.json}

so that the layout hash and the catalogue hash of the reference stay untouched until the freeze (W4, G1c). Every variant records the reference's hashes it was derived from; regenerating after the freeze rewrites them.

    uv run --frozen python scripts/stage3_apartment_variants.py            # write
    uv run --frozen python scripts/stage3_apartment_variants.py --check    # fail if stale
"""

from __future__ import annotations

import argparse
import copy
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

REFERENCE = Path("catalogue/apartment_v1/reference")
CATALOGUE = Path("catalogue/apartment_v1/catalogue.json")
OUT = Path("fixtures/v2/apartment_v1/variants")


def planar(x: float, z: float, yaw: float) -> dict[str, Any]:
    return {"position": {"x": x, "y": 0.0, "z": z}, "yaw_deg": yaw}


def ramp(slope_deg: float) -> dict[str, Any]:
    """A ramp across the Jackal's run in the living room: its footprint is x 4.4 to 6.8 m, z 1.05 to 2.45 m, travel along +x (yaw 90), 2.4 m of horizontal run."""
    return {
        "pose": planar(5.6, 1.75, 90.0),
        "width_m": 1.4,
        "depth_m": 2.4,
        "kind": "ramp",
        "slope_deg": slope_deg,
    }


def hinge(*frames: tuple[float, float]) -> list[dict[str, Any]]:
    return [{"t_s": t, "position": None, "yaw_deg": yaw} for t, yaw in frames]


HUMANOID = {
    "prefab_id": "humanoid_kin_v1",
    "driver": "humanoid_navmesh_cc_v1",
    "spawn": planar(1.0, 1.5, 70.0),
    "goal": {"x": 6.5, "y": 0.0, "z": 1.5},
    "waypoints": [{"x": 2.5, "y": 0.0, "z": 2.0}, {"x": 3.5, "y": 0.0, "z": 2.0}],
    "max_speed_m_s": 2.0,
    "payload": {"mass_kg": 0.0, "com_height_m": 0.0},
    "params": {"base_offset_m": 0.0, "wheel_friction": None},
    "render": {"cast_shadows": "on"},
}

VARIANTS: dict[str, dict[str, Any]] = {
    "ramp15": {
        "purpose": "D10b: wheel friction 0.1 on a 15 degree ramp (mu_eff = min(0.1, floor) = 0.1 < tan 15 = 0.27; the control keeps the template's 1.0)",
        "ops": [
            {
                "target": "scene",
                "op": "add",
                "path": "/shell/features/ramp_living",
                "value": ramp(15.0),
                "why": "a 15 degree ramp across the Jackal's run through the living room (the Jackal's own slope limit is 30 degrees)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/robots/jackal_0/goal",
                "value": {"x": 6.4, "y": 0.536, "z": 1.75},
                "why": "the goal is on the slope, 0.4 m before its top edge, inside the OB-ROBOT goal region (x 6 to 7, z 1 to 2); its y is the slope's height there (2.0 m of run at 15 degrees: 0.536 m), because the first run of this variant had the goal at y = 0 and the NavMesh query found no walkable point within 0.5 m of it (PathPartial at t = 0)",
            },
        ],
    },
    "ramp20": {
        "purpose": "D10a: payload centre of mass 0.6 m on a 20 degree ramp (static tip-over angle about 12 degrees; the control's 0.15 m gives about 41)",
        "ops": [
            {
                "target": "scene",
                "op": "add",
                "path": "/shell/features/ramp_living",
                "value": ramp(20.0),
                "why": "a 20 degree ramp across the Jackal's run through the living room",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/robots/jackal_0/goal",
                "value": {"x": 6.4, "y": 0.728, "z": 1.75},
                "why": "the goal is on the slope, inside the OB-ROBOT goal region; its y is the slope's height there (2.0 m of run at 20 degrees: 0.728 m), as for the 15 degree ramp",
            },
        ],
    },
    "humanoid": {
        "purpose": "the humanoid on the Jackal's route (hall to living room through door_living at the draft door width of 1.0 m, DEC-40): the clean reference of D9 (humanoid base offset -0.05 m, feet sink), and later D7 and D8; the body in a build is A02",
        "ops": [
            {
                "target": "scene",
                "op": "remove",
                "path": "/robots/jackal_0",
                "why": "the humanoid replaces the Jackal on the same route",
            },
            {
                "target": "scene",
                "op": "add",
                "path": "/robots/hum_0",
                "value": HUMANOID,
                "why": "the humanoid walks the reference route at 2.0 m/s, the walk speed of its A02 clip (the Jackal's was 0.8 m/s)",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/hard_constraints/0/id",
                "value": "hum_0",
                "why": "the required robot is the humanoid",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/protected_ids/0",
                "value": "hum_0",
                "why": "the protected robot is the humanoid",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/dynamic_requirements/0/robot_id",
                "value": "hum_0",
                "why": "the arrival requirement is the humanoid's",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/0/params/robot_id",
                "value": "hum_0",
                "why": "OB-MOVE: the mover is requested to move on the humanoid's run",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/2/subject_ids",
                "value": ["hum_0"],
                "why": "OB-SHADOW: the humanoid's shadow",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/3/params/robot_id",
                "value": "hum_0",
                "why": "OB-PROX: the humanoid passes the threshold",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/4/subject_ids",
                "value": ["hum_0"],
                "why": "OB-ROBOT: the humanoid",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/4/params/prefab_id",
                "value": "humanoid_kin_v1",
                "why": "OB-ROBOT: its prefab",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/4/params/payload_required",
                "value": False,
                "why": "the humanoid carries no payload",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/test_profile",
                "value": "room/humanoid",
                "why": "the humanoid's profile: its gates (feet, limbs) apply",
            },
        ],
    },
    "cart_parks": {
        "purpose": "D6: the cleaning cart parks on the Jackal's run in the living room at t = 4 s; with a carving obstacle the NavMesh routes around it (the clean control), without it the robot drives into it",
        "ops": [
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/cart_01/transform/position",
                "value": {"x": 3.9, "y": 0.0, "z": 1.1},
                "why": "the cart waits in the living room beside the route (north of it, clear of the route's corridor and of the floor lamp and the TV cabinet) instead of crossing the hall",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/cart_01/zone_id",
                "value": "z_living",
                "why": "it now lies in the living room's zone",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/cart_01/motion/keyframes",
                "value": [
                    {"t_s": 0.0, "position": {"x": 3.9, "y": 0.0, "z": 1.1}, "yaw_deg": 0.0},
                    {"t_s": 1.0, "position": {"x": 3.9, "y": 0.0, "z": 1.1}, "yaw_deg": 0.0},
                    {"t_s": 2.0, "position": {"x": 4.7, "y": 0.0, "z": 2.2}, "yaw_deg": 0.0},
                ],
                "why": "the cart waits beside the route and moves onto the Jackal's run between t = 1 s and 2 s, parking at (4.7, 2.2) across the straight run from the hall-living door to the goal (the run passes z 1.76 at x = 4.7, inside the cart's z 1.7 to 2.7), so the seeded root without carving drives into it at about 4.5 s; with carving the clean control has a corridor south of it (z 0.98 to 1.25). Revision 2 (DEC-46, 0.455 m) moved the park position north from (4.7, 1.8), where at 0.455 m no route around the cart remained and the robot flipped at the threshold (val-r7). Revision 3 parks it at 1 to 2 s instead of 3 to 4 s: in revision 2 the cart's carve settled at 3.0 to 3.5 s, while the Jackal was on the living-room doorway's 3 cm threshold, and the replan turned it in place there and flipped it on 3 of 3 seeds (val-d6, the S3-B25 threshold observation); parked by 2 s, the replan happens in the hall and the turn falls at (3.5, 2.0), clear of the threshold. The threshold is unchanged",
            },
        ],
    },
    "chair_route": {
        "purpose": "D5 (Unity-side: the chair is left out of the NavMesh bake): the armchair stands 0.29 m from the Jackal's straight run through the living room, outside the pre-check's 0.26 m corridor and inside the agent's 0.36 m radius; baked, the NavMesh bends the path around it (the clean control), left out of the bake the planned path stays within the chair's footprint inflated by (agent radius - voxel size) = 0.335 m, which DM3's blocked(0) reports",
        "ops": [
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/armchair_01/transform/position",
                "value": {"x": 5.0, "y": 0.0, "z": 2.5},
                "why": "the armchair's box (0.848 x 0.766 m) is 0.292 m from the straight line from the doorway (3.5, 2.0) to the goal (6.5, 1.5): clear of the pre-check's corridor (half-width 0.26 m, so the variant is a valid root) and inside the Jackal agent's erosion (radius 0.36 m, voxel 0.025 m), so baking it moves the path and leaving it out does not",
            },
        ],
    },
    "store_route": {
        "purpose": "D4: the Jackal's route runs through the hinged store door, which closes at t = 1 to 2 s; with carving obstacles the NavMesh replans through the kitchen (the clean control), without it the robot meets a closed door the NavMesh still thinks open",
        "ops": [
            {
                "target": "scene",
                "op": "replace",
                "path": "/robots/jackal_0/spawn",
                "value": planar(1.3, 0.6, 0.0),
                "why": "the Jackal starts in the hall in front of the store door, inside the OB-ROBOT start region; revision 8 moves it 0.2 m west, 0.6 m from the parked cart's west face (1.9), so the t = 0 path keeps DM3's 0.43 m clearance at the Jackal's 0.455 m radius (DEC-46)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/robots/jackal_0/waypoints",
                "value": [],
                "why": "a straight route through the store door",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/robots/jackal_0/goal",
                "value": {"x": 1.55, "y": 0.0, "z": 4.65},
                "why": "revision 8: the goal is inside the store-side swing zone of the closing door (0.85 m from the hinge at (0.95, 4.05), within the 0.9 m leaf's reach), outside the open leaf's NavMesh carve (x 1.43 at the 0.455 m radius) and the closed leaf's (z 4.53), and 0.44 m from the box grid's south face; the clean control's kitchen detour ends there, so the executed route meets the leaf's swing positions and OB-MOVE can hold (revision 7 put it at (1.65, 4.65), 0.92 m from the moved hinge)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/door_store_leaf/transform/position",
                "value": {"x": 0.95, "y": 0.0, "z": 4.5},
                "why": "the leaf's transform is its OPEN pose (the t = 0 pre-check reads the transform): the hinge axis at the widened doorway's west jamb (0.95, 4.05; revision 8, the doorway 1.2 m wide, next op), the leaf swung 90 degrees INTO THE STORE along the jamb (revision 7; revisions 1 to 6 opened it into the hall)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/door_store_leaf/transform/yaw_deg",
                "value": -90.0,
                "why": "the open pose's yaw into the store (keyframe yaws are absolute: 0 is the closed leaf across the doorway; -90 to 0 sweeps the store side)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/door_store_leaf/zone_id",
                "value": "z_store",
                "why": "the open leaf lies in the store's zone",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/door_store_leaf/motion/keyframes",
                "value": hinge((0.0, -90.0), (1.0, -90.0), (2.0, 0.0)),
                "why": "the store door starts open (into the store) and closes between t = 1 s and 2 s, across the straight route through the doorway, while the Jackal (0.8 m/s from (1.5, 0.6)) is still in the hall's south half: with carving the clean control replans through the kitchen; without carving (D4) the planner keeps the straight route and meets the closed leaf",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/cart_01/motion/keyframes",
                "value": [
                    {"t_s": 0.0, "position": {"x": 2.2, "y": 0.0, "z": 0.7}, "yaw_deg": 0.0},
                    {"t_s": 29.0, "position": {"x": 2.2, "y": 0.0, "z": 0.7}, "yaw_deg": 0.0},
                ],
                "why": "the cleaning cart stays where it starts, beside the route's first leg (the reference drives it from (2.2, 0.7) to (2.2, 3.0) between 2 and 10 s and on through the store door at 14 s). Revisions 2 to 4 kept the first two keyframes and removed the third: the cart still swept across the Jackal's detour to the living-room door during the episode, and its carve flipped the Jackal's path between complete and partial (seen in the fourth revision's trace: path status and the cart's position over time), which no speed or door timing could cure",
            },
            {
                "target": "scene",
                "op": "add",
                "path": "/shell/openings/door_store_kitchen",
                "value": {
                    "wall_ref": {"room_id": "store", "edge": 1, "offset_m": 0.7},
                    "width_m": 1.2,
                    "height_m": 2.1,
                    "sill_m": 0.0,
                },
                "why": "an open doorway between the store room and the kitchen, z = 4.1 to 5.3 (revision 8: 1.2 m wide, centred 0.7 m from the corner; it was 1.0 m, centred 0.6 m, which at the 0.455 m radius left 0.09 m of corridor and, against the last kitchen cabinet's front, about 0.07 m: the revision-7 run replanned into the hall, not the kitchen): the alternative route of the clean control",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/shell/openings/door_store/width_m",
                "value": 1.2,
                "why": "revision 8: the store door is 1.2 m wide (x 0.9 to 2.1). At the Jackal's 0.455 m radius (DEC-46) a 1.0 m doorway leaves 0.09 m of corridor and a door leaf hinged at its jamb carves about 0.07 m of it (0.025 m half-thickness, the hinge 0.05 m inside the jamb), open or closed, so the revision-7 run had no path through the door at t = 0 (PathPartial, ending at the door). With 1.2 m the open leaf leaves 0.215 m (x 1.43 to 1.645). The 0.9 m leaf closes the doorway to a 0.25 m gap on the east side, which neither the planner (0.91 m) nor the body (0.42 m) passes",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/shell/openings/door_kitchen/width_m",
                "value": 1.2,
                "why": "revision 9: the living-kitchen door, on the clean control's detour, is 1.2 m wide (x 3.4 to 4.6). Revision 8's run and its closed-door diagnostics (var/diag-r8, not fixtures) showed the NavMesh cut at this 1.0 m doorway at the 0.455 m radius: the plan ended at (3.98, 3.95), and only once the robot had pushed into the doorway was the kitchen side's route complete; the reference's hall-living door, also 1.0 m, stays open. At 0.455 m the bake leaves about two 0.025 m voxels across a 1.0 m doorway, so whether it stays open depends on where its jambs fall on the voxel grid",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/motifs/kitchen_units/params/asset_ids",
                "value": [
                    "kitchen_fridge_large",
                    "kitchen_cabinet",
                    "kitchen_sink",
                    "kitchen_stove",
                ],
                "why": "revision 8: the westmost kitchen cabinet (x 3.22 to 4.08 against the north wall, front at z 5.08) is left out, so the clean control's detour from the kitchen door to the store-kitchen doorway is not squeezed between it and the kitchen's south wall at the 0.455 m radius",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/motifs/store_boxes/params/origin",
                "value": {"x": 2.15, "y": 0.0, "z": 5.3},
                "why": "revision 7: the 2 x 2 box grid moves 0.15 m north, with its rows 0.45 m apart (next op): south face z 5.09, north face 5.96, inside the store's 6.0 m wall, so the detour's last leg along z 4.6 to the goal keeps about 0.5 m from it. The boxes are 2 kg dynamic props the NavMesh does not bake, so the planner does not see them (the box flips of revisions 1 to 5)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/motifs/store_boxes/params/spacing_z_m",
                "value": 0.45,
                "why": "revision 7: the grid's rows 0.45 m apart (0.025 m between the 0.425 m boxes) so the moved grid stays inside the store",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/0/subject_ids",
                "value": ["door_store_leaf"],
                "why": "OB-MOVE asks the requested hazard to move across the executed route: that is the closing door, not the cleaning cart (which no longer crosses the Jackal's route in this variant)",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/3",
                "value": {
                    "id": "OB-PROX",
                    "subject_ids": ["door_store_leaf"],
                    "params": {"robot_id": "jackal_0", "max_distance_m": 0.7, "min_count": 1},
                },
                "why": "OB-PROX asks for the route to pass the hinged door, not the living-room threshold the Jackal no longer crosses",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/4/params/goal_region",
                "value": {"min_x": 1.3, "min_z": 4.35, "max_x": 2.0, "max_z": 4.95},
                "why": "the OB-ROBOT goal region follows the goal in the store's swing zone (revision 7)",
            },
        ],
    },
}


# A DIAGNOSTIC variant, not a fixture of the validation: the store_route control with the living-room doorway's threshold lowered to 2 mm (the protected range is 0.0 to 0.05 m; a convex mesh collider needs a positive height), everything else identical, to ask whether the
# threshold is what flips the Jackal in the store_route control (S3-B25 doorway observation, artifacts/apartment-validation-r1/d4_doorway_flip.json).
VARIANTS["store_route_nothr"] = {
    "purpose": "diagnostic (not a validation fixture): the store_route control with the living-room doorway's threshold lowered to 2 mm (inside the goal's protected range), to see whether the threshold is what makes the Jackal flip at the doorway",
    "ops": [
        *VARIANTS["store_route"]["ops"],
        {
            "target": "scene",
            "op": "replace",
            "path": "/shell/features/thr_living/height_m",
            "value": 0.002,
            "why": "the doorway's 3 cm threshold lowered to 2 mm (inside the protected range 0.0 to 0.05 m): the one difference from the store_route control",
        },
    ],
}


# RR5's reference (DEC-51, 23 Oct: D7 dropped, FB11, R01 -> RR5): the humanoid variant with the armchair moved beside the
# walker's living-room run at r_h + 0.05 m, 05 section 9.5's placement.  r_h is 05 section 5.2's envelope + 0.05 m on A02's
# measured envelope (0.3504 m, T9: a02_hairpin), 0.4004 m, so the armchair's box stands 0.4504 m from the run; the template's
# NavMesh radius (0.45 m, the placeholder until G1b) keeps the planned path at least that far, so the straight run stands.
VARIANTS["humanoid_pass"] = {
    "purpose": "RR5 (DEC-51): the humanoid on the humanoid variant's route walks past the armchair at r_h + 0.05 m (0.4504 m: A02's walk envelope 0.3504 m + 0.05 m = r_h, + 0.05 m), the clean reference of RR5 (the humanoid in the run-blend speed range past furniture at r_h + 0.05 m) and R01's clean scene",
    "ops": [
        *VARIANTS["humanoid"]["ops"],
        {
            "target": "scene",
            "op": "replace",
            "path": "/objects/armchair_01/transform/position",
            "value": {"x": 5.0, "y": 0.0, "z": 2.6603},
            "why": "the armchair's box (0.848 x 0.766 m, yaw 180, 1.065 m tall, so at the hands' height) is 0.4504 m from the walker's straight run from the doorway waypoint (3.5, 2.0) to the goal (6.5, 1.5): r_h + 0.05 m on A02's measured r_h (0.4004 m)",
        },
    ],
}


def _tokens(pointer: str) -> list[str]:
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer.split("/")[1:]]


def apply(doc: dict[str, Any], op: dict[str, Any]) -> None:
    *parents, last = _tokens(op["path"])
    node: Any = doc
    for token in parents:
        node = node[int(token)] if isinstance(node, list) else node[token]
    index: Any = int(last) if isinstance(node, list) else last
    if op["op"] == "add":
        if isinstance(node, list):
            node.insert(index, copy.deepcopy(op["value"]))
        else:
            if last in node:
                raise ValueError(f"{op['path']} exists: use replace")
            node[last] = copy.deepcopy(op["value"])
    elif op["op"] == "replace":
        if (isinstance(node, list) and index >= len(node)) or (
            isinstance(node, dict) and last not in node
        ):
            raise ValueError(f"{op['path']} does not exist: use add")
        node[index] = copy.deepcopy(op["value"])
    elif op["op"] == "remove":
        del node[index]
    else:
        raise ValueError(f"unknown op {op['op']}")


def _render(model: SceneSpec | GoalSpec) -> bytes:
    return (json.dumps(model.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n").encode()


def build(
    root: Path,
    *,
    variants: dict[str, dict[str, Any]] | None = None,
    reference: Path = REFERENCE,
    catalogue_path: Path = CATALOGUE,
    out: Path = OUT,
) -> dict[Path, bytes]:
    """The variants' files; another family (the yard, ``scripts/stage3_yard_variants.py``) passes its own variants and paths."""
    catalogue_bytes = (root / catalogue_path).read_bytes()
    catalogue = Catalogue.model_validate_json(catalogue_bytes)
    scene_bytes = (root / reference / "scene.json").read_bytes()
    goal_bytes = (root / reference / "goal.json").read_bytes()
    files: dict[Path, bytes] = {}
    for name, variant in sorted((VARIANTS if variants is None else variants).items()):
        scene = json.loads(scene_bytes)
        goal = json.loads(goal_bytes)
        for op in variant["ops"]:
            apply(scene if op["target"] == "scene" else goal, op)
        spec = SceneSpec.model_validate(scene)
        target = GoalSpec.model_validate(goal)
        validate_root(
            spec, catalogue=catalogue, goal=target
        )  # a variant is a clean root: the full validation, pre-check included
        diff = {
            "schema_version": "1.0",
            "variant": name,
            "purpose": variant["purpose"],
            "derived_from": {
                "scene": str(reference / "scene.json"),
                "scene_sha256": hashlib.sha256(scene_bytes).hexdigest(),
                "goal": str(reference / "goal.json"),
                "goal_sha256": hashlib.sha256(goal_bytes).hexdigest(),
                "catalogue": str(catalogue_path),
                "catalogue_sha256": catalogue.sha256(),
            },
            "operations": variant["ops"],
            "scene_sha256": hashlib.sha256(_render(spec)).hexdigest(),
            "depends_on_the_freeze": "the layout and catalogue hashes of the reference (W4, G1c); everything else is the reference's",
        }
        base = root / out / name
        files[base / "scene.json"] = _render(spec)
        files[base / "goal.json"] = _render(target)
        files[base / "DIFF.json"] = (json.dumps(diff, indent=2, sort_keys=True) + "\n").encode()
    return files


def main(argv: list[str] | None = None, **family: Any) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if a variant is stale")
    args = parser.parse_args(argv)
    root = repo_root()
    files = build(root, **family)
    stale = []
    for path, data in files.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(str(path.relative_to(root)))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if stale:
        print("stale variants:\n  " + "\n  ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
