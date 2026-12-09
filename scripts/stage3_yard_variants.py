"""The draft reference yard's variants (S3-B34): small documented diffs where a yard defect needs geometry the reference lacks.

The machinery is the apartment's (``scripts/stage3_apartment_variants.py``: JSON-patch operations with a reason each, the full v2 root
validation of every variant, ``fixtures/v2/street_yard_v1/variants/<name>/{scene.json, goal.json, DIFF.json}``); only the variants are
the yard's. ``ramp20`` and ``ramp15`` put a 2.4 m ramp on the road after the route's second waypoint and the goal on its slope, 0.4 m
below the top edge, as the apartment's ramp variants do (D10a: payload centre of mass 0.6 m on 20 degrees; D10b: wheel friction 0.1
on 15 degrees). ``pedturn`` gives D14 a mover that turns: the reference's pedestrian only translates, and a directional
light carried by a translating mover keeps its direction (LPI ignores the sun's position), so the pedestrian turns -20 degrees
in place after its crossing. ``ramp10`` is the same ramp at 10 degrees, for reserve RR6 (05 section 9.5: wheel friction 0.1
on a 10 degree ramp). ``humanoid`` puts the humanoid (A02 in a build) on the Jackal's route at 1.2 m/s, the canonical yard's
humanoid speed (the manager's decision of 22 Oct): the host of R13 (D6 outdoors) and of reserve RR7 (D2 with the humanoid). ``pedshade`` is D16's: OB-SHADOW
names the pedestrian, which starts in house_east's shade and crosses the sunlit route at 8 to 12 s (the geometry is in its ``why``). ``lamppost`` is
reserve RR2's control (a lamp post baked 0.30 m from the first turn vertex, D11's numbers); RR2 is held out with D11's class. ``gate`` is reserve RR1's control: a fence line across leg 2 at z = 12.5 with a 3 m gate that slides
shut at t = 10 s (the catalogue's gate leaf has no hinge) and a 1.35 m gap beside it (revision 2; revision 1's line at z = 10.5 cost the
control its arrival on one seed).

    uv run --frozen python scripts/stage3_yard_variants.py            # write
    uv run --frozen python scripts/stage3_yard_variants.py --check    # fail if stale
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

REFERENCE = Path("catalogue/street_yard_v1/reference")
CATALOGUE = Path("catalogue/street_yard_v1/catalogue.json")
OUT = Path("fixtures/v2/street_yard_v1/variants")
RAMP_FOOT_Z = (
    15.0  # the ramp rises along +z from here, 1 m after the route's second waypoint (10, 14)
)
RAMP_DEPTH_M = 2.4
GOAL_BELOW_TOP_M = 0.4


def _apartment_variants() -> ModuleType:
    path = Path(__file__).resolve().with_name("stage3_apartment_variants.py")
    spec = importlib.util.spec_from_file_location("stage3_apartment_variants", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _ramp(slope_deg: float, defect: str) -> dict[str, Any]:
    run = RAMP_DEPTH_M - GOAL_BELOW_TOP_M
    goal_y = round(run * math.tan(math.radians(slope_deg)), 3)
    goal_z = RAMP_FOOT_Z + run
    return {
        "purpose": defect,
        "ops": [
            {
                "target": "scene",
                "op": "add",
                "path": "/shell/features/ramp_road",
                "value": {
                    "pose": {
                        "position": {"x": 10.0, "y": 0.0, "z": RAMP_FOOT_Z + RAMP_DEPTH_M / 2},
                        "yaw_deg": 0.0,
                    },
                    "width_m": 1.4,
                    "depth_m": RAMP_DEPTH_M,
                    "kind": "ramp",
                    "slope_deg": slope_deg,
                },
                "why": f"a {slope_deg:g} degree ramp on the road, rising along +z from z = {RAMP_FOOT_Z:g}, on the route's line after its second waypoint (10, 14)",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/robots/jackal_0/goal",
                "value": {"x": 10.0, "y": goal_y, "z": goal_z},
                "why": f"the goal is on the slope, {GOAL_BELOW_TOP_M:g} m below the top edge; its y is the slope's height there ({run:g} m of run at {slope_deg:g} degrees), as in the apartment's ramp variants",
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/4/params/goal_region",
                "value": {
                    "min_x": 9.0,
                    "min_z": goal_z - 1.0,
                    "max_x": 11.0,
                    "max_z": goal_z + 1.0,
                },
                "why": "the OB-ROBOT goal region follows the goal onto the ramp",
            },
        ],
    }


def _pedestrian_turn(turn_deg: float) -> dict[str, Any]:
    frames = [(0.0, 9.6, 270.0), (1.0, 9.6, 270.0), (5.0, 6.4, 270.0), (6.0, 6.4, 270.0 + turn_deg)]
    return {
        "purpose": f"D14: the sun attached to the pedestrian; the reference's pedestrian only translates, which leaves a directional light's direction unchanged, so here it turns {turn_deg:g} degrees in place after its crossing (as the apartment's cart turns -20 degrees)",
        "ops": [
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/pedestrian_01/motion/keyframes",
                "value": [
                    {"t_s": t, "position": {"x": x, "y": 0.0, "z": 11.0}, "yaw_deg": yaw}
                    for t, x, yaw in frames
                ],
                "why": f"after crossing z = 11 to x = 6.4 (1 to 5 s) the pedestrian turns {turn_deg:g} degrees in place (5 to 6 s), 1.3 m off the route's second leg; position and timing are the reference's",
            }
        ],
    }


HUMANOID_SPEED_M_S = 1.2
HUMANOID = {
    "prefab_id": "humanoid_kin_v1",
    "driver": "humanoid_navmesh_cc_v1",
    "spawn": {"position": {"x": 2.0, "y": 0.0, "z": 8.0}, "yaw_deg": 90.0},
    "goal": {"x": 14.0, "y": 0.0, "z": 14.0},
    "waypoints": [{"x": 6.0, "y": 0.0, "z": 8.0}, {"x": 10.0, "y": 0.0, "z": 14.0}],
    "max_speed_m_s": HUMANOID_SPEED_M_S,
    "payload": {"mass_kg": 0.0, "com_height_m": 0.0},
    "params": {"base_offset_m": 0.0, "wheel_friction": None},
    "render": {"cast_shadows": "on"},
}


def _humanoid() -> dict[str, Any]:
    """The humanoid (A02 in a build) on the Jackal's route: R13's host (D6 outdoors) and RR7's (D2 with the humanoid)."""

    def goal(path: str, value: Any, why: str) -> dict[str, Any]:
        return {"target": "goal", "op": "replace", "path": path, "value": value, "why": why}

    return {
        "purpose": "the humanoid on the reference yard's route: the clean reference of R13 (D6 outdoors, the wheeled bin parking on the route) and RR7 (D2 with the humanoid)",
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
                "why": f"the humanoid walks the reference route (spawn, waypoints and goal the Jackal's) at {HUMANOID_SPEED_M_S:g} m/s, the canonical yard's humanoid speed (fixtures/v2/defects/validation-d12a-yard; the manager's decision of 22 Oct, a design judgment): at A02's walk-clip 2.0 m/s it would pass z = 11 at about 3.8 s, 0.64 m from the crossing pedestrian, and arrive at about 9 s, before RR3's t = 10 s; at 1.2 m/s it passes z = 11 at about 6.3 s, after the pedestrian has stopped 1.6 m away, and D6's t = 5 s and RR3's t = 10 s fall on its walk",
            },
            goal("/hard_constraints/0/id", "hum_0", "the required robot is the humanoid"),
            goal("/protected_ids/0", "hum_0", "the protected robot is the humanoid"),
            goal(
                "/dynamic_requirements/0/robot_id",
                "hum_0",
                "the arrival requirement is the humanoid's",
            ),
            goal(
                "/obligations/0/params/robot_id",
                "hum_0",
                "OB-MOVE: the pedestrian is requested to move on the humanoid's run",
            ),
            goal("/obligations/2/subject_ids", ["hum_0"], "OB-SHADOW: the humanoid's shadow"),
            goal(
                "/obligations/3/params/robot_id", "hum_0", "OB-PROX: the humanoid crosses the curb"
            ),
            goal("/obligations/4/subject_ids", ["hum_0"], "OB-ROBOT: the humanoid"),
            goal("/obligations/4/params/prefab_id", "humanoid_kin_v1", "OB-ROBOT: its prefab"),
            goal(
                "/obligations/4/params/payload_required", False, "the humanoid carries no payload"
            ),
            goal(
                "/test_profile",
                "yard/humanoid",
                "the humanoid's profile: its gates (feet, limbs) apply",
            ),
        ],
    }


# D16's pedestrian (the manager's decision of 22 Oct, Q1 (b)): it starts in house_east's shade and crosses the sunlit route at t = 8 to 12 s.
# (t, x, z, yaw): yaw is the heading of the segment that follows; 1.4 m/s; on the route at (10.6, 14), just east of waypoint 2, at t = 10 s.
PEDESTRIAN_IN_SHADE = [
    (0.0, 12.8, 5.75, 342.0),
    (3.9, 12.8, 5.75, 342.0),
    (5.5, 12.1, 7.9, 335.2),
    (6.5, 11.5, 9.2, 349.4),
    (10.0, 10.6, 14.0, 354.3),
    (12.2, 10.3, 17.0, 354.3),
]


def _pedestrian_in_shade() -> dict[str, Any]:
    _, x0, z0, yaw0 = PEDESTRIAN_IN_SHADE[0]
    return {
        "purpose": "D16: OB-SHADOW names the pedestrian, and the pedestrian starts in house_east's shade and crosses the sunlit route at t = 8 to 12 s, so a missing shadow is invisible at t = 0 (05 section 9.2; the manager's decision of 22 Oct, Q1 (b)); the reference's GoalSpec is unchanged",
        "ops": [
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/pedestrian_01/transform/position",
                "value": {"x": x0, "y": 0.0, "z": z0},
                "why": (
                    "the pedestrian waits in house_east's shade, fixed from the sun geometry before any run: azimuth 135 is the bearing towards the sun, clockwise from +z "
                    "(the template's Euler(elevation, azimuth + 180, 0)), so light travels towards (-0.707, +0.707) and falls 1/tan 40 = 1.19 m per metre of height; "
                    "with the catalogue boxes as the casters, the ground under (12.8, 5.75) is in house_east's shadow (the ray towards the sun meets its north face, z 5.17, "
                    "at 0.69 m), the pedestrian's head at 1.8 m at 2.49 m, and the tip of its own shadow, (11.28, 7.27), in house_east's (2.49 m) and car_suv's; "
                    "so its shadow falls on shaded ground at t = 0 if the building's model stands at least 2.5 m there (its box is 4.13 m)"
                ),
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/pedestrian_01/transform/yaw_deg",
                "value": yaw0,
                "why": "facing the way it will walk",
            },
            {
                "target": "scene",
                "op": "replace",
                "path": "/objects/pedestrian_01/motion/keyframes",
                "value": [
                    {"t_s": t, "position": {"x": x, "y": 0.0, "z": z}, "yaw_deg": yaw}
                    for t, x, z, yaw in PEDESTRIAN_IN_SHADE
                ],
                "why": (
                    "it waits in the shade until 3.9 s, then walks at 1.4 m/s past car_suv's north-east corner (0.25 m) and west of light_east's pole (0.12 m, the nearest "
                    "footprint on the way, a 0.32 m disc against the catalogue boxes) and curb_east (0.18 m), out of the shade at about z = 8.6, and is on the route at "
                    "(10.6, 14), 0.6 m east of waypoint 2, at t = 10 s; sunlit from z = 8.6 on (no catalogue box between it and the sun), in yard_fixed's view at "
                    "10.6 to 12.8 m from t = 8 to 12 s (bearings 47 to 72 degrees, the frame spans about 32 to 98); it stops at (10.3, 17) at 12.2 s; the Jackal "
                    "(the reference's seed 11 trace) is never nearer than 2.25 m (at 20.1 s, on the third leg)"
                ),
            },
            {
                "target": "goal",
                "op": "replace",
                "path": "/obligations/2/subject_ids",
                "value": ["jackal_0", "pedestrian_01"],
                "why": "OB-SHADOW requires the moving pedestrian to cast its shadow in yard_fixed as well as the robot (DM1a's required casters are the robots and the OB-SHADOW subjects)",
            },
        ],
    }


# Reserve RR2 (held out with D11's class; generated, not run): a lamp post 0.30 m from the first turn vertex (6, 8), outside the straight
# corridors of both legs and inside the in-place turn's sweep (05 section 9.2's D11 numbers; the manager's decision of 22 Oct, Q4 (a)).
RR2_VERTEX = (6.0, 8.0)
RR2_GAP_M = 0.30
RR2_DIRECTION = (
    math.sqrt(0.5),
    -math.sqrt(0.5),
)  # the turn's outside: beyond leg 1's end, behind leg 2's start


def _lamp_post_at_the_turn() -> dict[str, Any]:
    half_length = (
        0.95 / 2
    )  # street_light's box is 0.2 x 0.95 m; its long side points away from the vertex
    centre = [RR2_VERTEX[i] + (RR2_GAP_M + half_length) * RR2_DIRECTION[i] for i in (0, 1)]
    return {
        "purpose": "RR2 (reserve, D11's class, held out): a lamp post near the first turn vertex; this variant bakes it (the control), the seeded root leaves it out of the bake",
        "ops": [
            {
                "target": "scene",
                "op": "add",
                "path": "/objects/lamp_rr2",
                "value": {
                    "asset_id": "street_light",
                    "zone_id": "z_yard",
                    "transform": {
                        "position": {"x": round(centre[0], 3), "y": 0.0, "z": round(centre[1], 3)},
                        "yaw_deg": 135.0,
                        "uniform_scale": 1.0,
                    },
                    "support": {"kind": "floor", "ref_id": None},
                    "physics": {"role": "static", "mass_kg": 80.0, "material": "metal_v1"},
                    "render": {
                        "cast_shadows": "on",
                        "receive_shadows": True,
                        "material_variant": "default",
                    },
                    "nav": {"role": "obstacle_static"},
                    "motion": {"kind": "none", "keyframes": []},
                },
                "why": (
                    f"05 section 9.2's D11 numbers, as the plan writes them: the post's box face nearest the turn vertex {RR2_VERTEX} is {RR2_GAP_M:g} m from it, towards the turn's outside "
                    "(south-east, yaw 135, its 0.95 m side pointing away), so it is 0.30 m from both legs (outside the 0.26 m straight corridor) and inside the 0.334 m in-place turn sweep; "
                    "fixed without any run. At the Jackal's 0.455 m NavMesh radius (DEC-46, after the plan's numbers) a baked post 0.30 m from the vertex puts the waypoint inside its "
                    "erosion: whether this control still plans through the vertex is not known, since a held-out fixture is not run before the end"
                ),
            }
        ],
    }


# Reserve RR1 (D4's mechanism; the manager's decisions of 22 Oct, Q5, the sliding gate and revision 2): a fence line across leg 2 at z = 12.5,
# between the two trees, with a 3 m gate on the route that closes at t = 10 s, and a 1.35 m gap beside it, under waypoint 2, as the carving control's way through.
RR1_FENCE_Z = 12.5
RR1_FENCE = [  # (id, asset, x0, x1): every piece along x at z = RR1_FENCE_Z; tree_west and tree_east close the line's ends; every gap is under 0.91 m but the gate's and the 1.35 m one
    ("fence_rr1_w1", "fence_suburban", 2.4, 4.3),
    ("fence_rr1_w2", "fence_suburban", 4.4, 6.3),
    ("post_rr1", "bollard", 9.45, 9.65),
    ("post_rr1_e1", "bollard", 11.0, 11.2),
    ("post_rr1_e2", "bollard", 12.6, 12.8),
    ("post_rr1_e3", "bollard", 13.2, 13.4),
]
RR1_LEAF = [  # (t, x, z) of the 3 m leaf's centre: it rests 0.35 m south of the line, west of the gate (x 6.4 to 9.4), and closes over 9 to 10 s
    (0.0, 4.9, RR1_FENCE_Z - 0.35),
    (9.0, 4.9, RR1_FENCE_Z - 0.35),
    (9.8, 7.9, RR1_FENCE_Z - 0.35),
    (10.0, 7.9, RR1_FENCE_Z),
]
MASS_KG = {"fence_simple": 30.0, "fence_suburban": 30.0, "bollard": 60.0}


def _static_piece(asset: str, x: float, z: float) -> dict[str, Any]:
    return {
        "asset_id": asset,
        "zone_id": "z_yard",
        "transform": {"position": {"x": x, "y": 0.0, "z": z}, "yaw_deg": 0.0, "uniform_scale": 1.0},
        "support": {"kind": "floor", "ref_id": None},
        "physics": {
            "role": "static",
            "mass_kg": MASS_KG[asset],
            "material": "metal_v1" if asset == "bollard" else "wood_v1",
        },
        "render": {
            "cast_shadows": "on",
            "receive_shadows": True,
            "material_variant": "grey" if asset == "bollard" else "default",
        },
        "nav": {"role": "obstacle_static"},
        "motion": {"kind": "none", "keyframes": []},
    }


def _gate() -> dict[str, Any]:
    _, x0, z0 = RR1_LEAF[0]
    ops: list[dict[str, Any]] = [
        {
            "target": "scene",
            "op": "add",
            "path": f"/objects/{oid}",
            "value": _static_piece(asset, round((a + b) / 2, 3), RR1_FENCE_Z),
            "why": f"the fence line across the yard at z = {RR1_FENCE_Z:g} (x {a:g} to {b:g}), about 3 m ahead of the robot when the gate closes; tree_west's and tree_east's boxes close its ends (0.07 m and 0.44 m slits), curb_east sits in a 0.65 m slit between posts, clear of the sedan (z 13.47) and the pedestrian's crossing at z = 11",
        }
        for oid, asset, a, b in RR1_FENCE
    ]
    ops.append(
        {
            "target": "scene",
            "op": "add",
            "path": "/objects/gate_rr1",
            "value": {
                "asset_id": "gate_leaf",
                "zone_id": "z_yard",
                "transform": {
                    "position": {"x": x0, "y": 0.0, "z": z0},
                    "yaw_deg": 0.0,
                    "uniform_scale": 1.0,
                },
                "support": {"kind": "floor", "ref_id": None},
                "physics": {"role": "kinematic_mover", "mass_kg": 40.0, "material": "wood_v1"},
                "render": {
                    "cast_shadows": "on",
                    "receive_shadows": True,
                    "material_variant": "default",
                },
                "nav": {"role": "obstacle_carving"},
                "motion": {
                    "kind": "scripted_path",
                    "keyframes": [
                        {"t_s": t, "position": {"x": x, "y": 0.0, "z": z}, "yaw_deg": 0.0}
                        for t, x, z in RR1_LEAF
                    ],
                },
            },
            "why": (
                "the gate SLIDES rather than swings: the yard catalogue's gate_leaf has no hinge (catalogue.json's hinge_offset_x_m is null although defs.json gives -1.5; "
                "the bake drops it, a defect deferred to the catalogue's rebake before G2b), and the builder refuses a hinge mover without one; a slide carries the plan's "
                "mechanism, a gate closing across the route at t = 10 s (the manager's decision of 22 Oct). Revision 2 (the manager's approval of 22 Oct): the line is at z = 12.5, "
                "so when the gate closes the robot is about 3 m south of it, at (6.9, 9.4), and its carving replan is a gentle diagonal through the 1.35 m gap (x 9.65 to 11.0, "
                "under waypoint 2), about 0.4 to 0.6 m longer than through the gate (which stays the shorter way, 7.21 against 7.78 m from the first waypoint, so the seeded "
                "root drives into it). The leaf rests 0.35 m south of the line beside the gate (0.095 m from the fence), slides east at 9.0 to 9.8 s and steps into the 3 m gap "
                "(x 6.4 to 9.4) by 10.0 s, 0.05 m from the post; on the reference's route (seed 11) it is never within 2.25 m of a 0.455 m square round the Jackal from 9.0 to "
                "10.5 s, so it sweeps no position the robot holds then"
            ),
        }
    )
    return {
        "purpose": "RR1 (reserve; D4's mechanism): a gate in a fence line across leg 2 closes on the route at t = 10 s; carving (this variant, the control) the robot takes the gap beside it, without carving (the seeded root) it drives into the closed gate",
        "ops": ops,
    }


VARIANTS: dict[str, dict[str, Any]] = {
    "ramp20": _ramp(
        20.0,
        "D10a: payload centre of mass 0.6 m on a 20 degree ramp (static tip-over angle about 12 degrees; the control's 0.15 m gives about 41)",
    ),
    "ramp15": _ramp(
        15.0,
        "D10b: wheel friction 0.1 on a 15 degree ramp (mu_eff = min(0.1, ground) = 0.1 < tan 15 = 0.27; the control keeps 1.0)",
    ),
    "pedturn": _pedestrian_turn(-20.0),
    "ramp10": _ramp(
        10.0,
        "RR6 (reserve; D10b's mechanism): wheel friction 0.1 on a 10 degree ramp (mu_eff = 0.1 < tan 10 = 0.18; the control keeps 1.0)",
    ),
    "humanoid": _humanoid(),
    "pedshade": _pedestrian_in_shade(),
    "lamppost": _lamp_post_at_the_turn(),
    "gate": _gate(),
}


def main(argv: list[str] | None = None) -> int:
    return int(
        _apartment_variants().main(
            argv, variants=VARIANTS, reference=REFERENCE, catalogue_path=CATALOGUE, out=OUT
        )
    )


if __name__ == "__main__":
    sys.exit(main())
