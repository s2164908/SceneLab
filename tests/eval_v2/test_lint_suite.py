"""S3-B36: the frozen lint suite and L-sim (06 §10, offline study O7).

Every scene here is built in this file from the rule descriptions; no test reads ``fixtures/v2`` (the
suite is written from class descriptions, not fixtures, and its tests must not train it on them).  The
numbers are this file's own, chosen to sit clearly on one side of each rule.
"""

from __future__ import annotations

import ast
import copy
import json
import math
import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval_v2 import lint, lsim
from scenelab.eval_v2.lint import O7Item, lint_scene, o7_scores
from scenelab.verify_v2.registry import DYNAMIC, STATIC

REPO = Path(__file__).resolve().parents[2]
H = "0" * 64


# --- builders ------------------------------------------------------------------------------------
def _asset(x: float, y: float, z: float, hinge: float | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "size_m": {"x": x, "y": y, "z": z},
        "material_variants": ["plain"],
        "default_physics": {"role": "static", "mass_kg": 10.0, "material": "default"},
        "default_render": {
            "cast_shadows": "on",
            "receive_shadows": True,
            "material_variant": "plain",
        },
        "default_nav": {"role": "obstacle_static"},
        "licence_tier": "tier1",
    }
    if hinge is not None:
        out["hinge_offset_x_m"] = hinge
    return out


def catalogue(family: str = "street_yard_v1") -> Catalogue:
    return Catalogue.model_validate(
        {
            "catalogue_id": "lint_test",
            "family": family,
            "placeholder": True,
            "assets": {
                "box": _asset(0.6, 0.8, 0.6),
                "cart": _asset(0.8, 1.2, 1.0),
                "post": _asset(0.08, 1.0, 0.08),
                "leaf": _asset(1.0, 1.5, 0.06, hinge=-0.5),
            },
            "physics_materials": {
                "default": {"dynamic_friction": 0.6, "static_friction": 0.6, "bounciness": 0.0}
            },
            "tile_size_m": 4.0 if family == "street_yard_v1" else None,
            "robot_prefabs": {
                "jackal_ab_v1": {
                    "half_width_m": 0.2,
                    "length_m": 0.5,
                    "height_m": 0.3,
                    "drivers": ["jackal_skid_steer_v1"],
                },
                "humanoid_kin_v1": {
                    "half_width_m": 0.25,
                    "length_m": 0.5,
                    "height_m": 1.8,
                    "drivers": ["humanoid_navmesh_cc_v1"],
                },
            },
            "layers": ["shell", "floor", "furniture"],
        }
    )


def _v(x: float, z: float, y: float = 0.0) -> dict[str, float]:
    return {"x": x, "y": y, "z": z}


def jackal(
    spawn: tuple[float, float],
    goal: tuple[float, float],
    waypoints: tuple[tuple[float, float], ...] = (),
    yaw: float = 0.0,
) -> dict[str, Any]:
    return {
        "prefab_id": "jackal_ab_v1",
        "driver": "jackal_skid_steer_v1",
        "spawn": {"position": _v(*spawn), "yaw_deg": yaw},
        "goal": _v(*goal),
        "waypoints": [_v(*w) for w in waypoints],
        "max_speed_m_s": 1.0,
        "payload": {"mass_kg": 0.0, "com_height_m": 0.0},
        "params": {"base_offset_m": None, "wheel_friction": 1.0},
        "render": {"cast_shadows": "on"},
    }


def humanoid(spawn: tuple[float, float], goal: tuple[float, float]) -> dict[str, Any]:
    r = jackal(spawn, goal)
    r.update(prefab_id="humanoid_kin_v1", driver="humanoid_navmesh_cc_v1", max_speed_m_s=1.2)
    r["params"] = {"base_offset_m": 0.0, "wheel_friction": None}
    return r


def obj(
    asset: str,
    x: float,
    z: float,
    *,
    yaw: float = 0.0,
    nav: str = "obstacle_static",
    role: str = "static",
    motion: dict[str, Any] | None = None,
    cast: str = "on",
) -> dict[str, Any]:
    return {
        "asset_id": asset,
        "zone_id": "all",
        "transform": {"position": _v(x, z), "yaw_deg": yaw, "uniform_scale": 1.0},
        "support": {"kind": "floor", "ref_id": None},
        "physics": {
            "role": "kinematic_mover" if motion else role,
            "mass_kg": 10.0,
            "material": "default",
        },
        "render": {"cast_shadows": cast, "receive_shadows": True, "material_variant": "plain"},
        "nav": {"role": nav},
        "motion": motion or {"kind": "none", "keyframes": []},
    }


def path_motion(*frames: tuple[float, float, float]) -> dict[str, Any]:
    return {
        "kind": "scripted_path",
        "keyframes": [{"t_s": t, "position": _v(x, z), "yaw_deg": 0.0} for t, x, z in frames],
    }


def hinge_motion(*frames: tuple[float, float]) -> dict[str, Any]:
    return {
        "kind": "hinge",
        "keyframes": [{"t_s": t, "position": None, "yaw_deg": yaw} for t, yaw in frames],
    }


def yard(**over: Any) -> dict[str, Any]:
    """A 20 x 20 m yard; by default one Jackal drives straight from (5, 2) to (5, 14)."""
    doc: dict[str, Any] = {
        "scene_id": "lint_test",
        "family": "street_yard_v1",
        "seed": 0,
        "template_ref": {
            "template_sha256": H,
            "library_snapshot_sha256": H,
            "catalogue_sha256": H,
        },
        "shell": {
            "kind": "yard",
            "extent_m": {"x_m": 20.0, "z_m": 20.0},
            "tile_grid": {},
            "features": {},
        },
        "zones": {
            "all": {
                "aabb_xz": {"min_x": 0.0, "min_z": 0.0, "max_x": 20.0, "max_z": 20.0},
                "owner_role": "planner",
            }
        },
        "objects": {},
        "robots": {"jackal": jackal((5.0, 2.0), (5.0, 14.0))},
        "lighting": {
            "mode": "realtime_only",
            "sun": {
                "azimuth_deg": 135.0,
                "elevation_deg": 40.0,
                "intensity": 1.0,
                "shadows": "soft",
                "attach_to": "world",
            },
            "lights": {},
            "urp": {"shadow_distance_m": 60.0, "cascade_count": 4},
            "exposure": {"fixed_ev": 0.0},
        },
        "navigation": {"include_layers": ["shell", "floor", "furniture"]},
        "presentation_camera": {
            "pose": {
                "position": _v(0.0, 0.0, 5.0),
                "yaw_deg": 0.0,
                "pitch_deg": 30.0,
                "roll_deg": 0.0,
            },
            "fov_deg": 60.0,
        },
    }
    doc.update(over)
    return doc


def _region(x0: float, z0: float, x1: float, z1: float) -> dict[str, float]:
    return {"min_x": x0, "min_z": z0, "max_x": x1, "max_z": z1}


def goal(robot: str = "jackal", prefab: str = "jackal_ab_v1", *extra: dict[str, Any]) -> GoalSpec:
    profile = "yard/jackal" if prefab == "jackal_ab_v1" else "yard/humanoid"
    return GoalSpec.model_validate(
        {
            "goal_id": str(uuid.UUID(int=7)),
            "family": "street_yard_v1",
            "prompt_sha256": H,
            "obligations": [
                {
                    "id": "OB-ROBOT",
                    "subject_ids": [robot],
                    "params": {
                        "prefab_id": prefab,
                        "start_region": _region(4.0, 1.0, 6.0, 3.0),
                        "goal_region": _region(4.0, 13.0, 6.0, 15.0),
                        "payload_required": False,
                    },
                },
                *extra,
            ],
            "test_profile": profile,
            "required_views": ["yard_fixed"],
        }
    )


SUN_FIXED = {
    "id": "OB-LIGHT",
    "subject_ids": ["sun"],
    "params": {"light_poses": {}, "sun": {"azimuth_deg": 135.0, "elevation_deg": 40.0}},
}


def run(doc: dict[str, Any], g: GoalSpec | None = None, **kw: Any) -> lint.LintReport:
    return lint_scene(SceneSpec.model_validate(doc), catalogue(doc["family"]), g, **kw)


def rules(report: lint.LintReport, severity: str | None = None) -> set[str]:
    return {f.rule for f in report.findings if severity is None or f.severity == severity}


# --- a clean scene --------------------------------------------------------------------------------
def test_a_clean_scene_has_no_findings() -> None:
    doc = yard(objects={"box_a": obj("box", 8.0, 8.0)})
    report = run(doc, goal("jackal", "jackal_ab_v1", SUN_FIXED))
    assert report.findings == []
    assert not report.caught and report.classes == []
    assert report.path_source == {"jackal": "spec_route"}
    assert report.suite == lint.SUITE_ID and report.suite_sha256 == lint.suite_sha256()


# --- VIS-0: the shared pre-check ------------------------------------------------------------------
def test_a_body_in_the_straight_corridor_is_vis0() -> None:
    report = run(yard(objects={"box_a": obj("box", 5.0, 8.0)}))
    assert report.classes == ["VIS-0"] and report.caught
    (f,) = [f for f in report.findings if f.rule == "L0.precheck"]
    assert f.gates == ["H.dyn_blocked_at_start"] and "corridor" in f.message
    # The planner sees a baked static box, so L-sim leaves it to the planner.
    assert "LG.sim_contact" not in rules(report)


# --- LINT-spec ----------------------------------------------------------------------------------------
def test_the_sun_on_the_robot_is_a_spec_lint_and_turns_when_the_robot_turns() -> None:
    doc = yard()
    doc["lighting"]["sun"]["attach_to"] = "jackal"
    straight = run(doc, goal("jackal", "jackal_ab_v1", SUN_FIXED))
    assert rules(straight, "error") == {"LS.light_on_moving_body"}  # a straight drive turns nothing
    doc["robots"]["jackal"] = jackal((5.0, 2.0), (10.0, 8.0), waypoints=((5.0, 8.0),))
    turning = run(doc, goal("jackal", "jackal_ab_v1", SUN_FIXED))
    assert {"LS.light_on_moving_body", "LG.sim_light_moves"} <= rules(turning, "error")
    (moved,) = [f for f in turning.findings if f.rule == "LG.sim_light_moves"]
    assert moved.t_s is not None and 6.0 < moved.t_s < 9.0  # at the in-place turn at (5, 8)
    assert turning.classes == ["LINT-spec", "LINT-geom"]


def test_a_local_light_on_a_mover_is_an_error_only_when_the_goal_fixes_it() -> None:
    doc = yard(
        objects={
            "cart_a": obj("cart", 12.0, 4.0, motion=path_motion((0.0, 12.0, 4.0), (6.0, 16.0, 4.0)))
        }
    )
    doc["lighting"]["lights"] = {
        "lamp": {
            "type": "point",
            "pose": {
                "position": _v(12.0, 4.0, 2.0),
                "yaw_deg": 0.0,
                "pitch_deg": 90.0,
                "roll_deg": 0.0,
            },
            "attach_to": "cart_a",
            "range_m": 5.0,
            "intensity": 50.0,
            "spot_angle_deg": None,
            "shadows": "none",
        }
    }
    loose = run(doc, goal())
    assert rules(loose) == {"LS.light_on_moving_body"} and not loose.caught
    fixed = {
        "id": "OB-LIGHT",
        "subject_ids": ["lamp"],
        "params": {
            "light_poses": {
                "lamp": {
                    "position": _v(12.0, 4.0, 2.0),
                    "yaw_deg": 0.0,
                    "pitch_deg": 90.0,
                    "roll_deg": 0.0,
                }
            }
        },
    }
    strict = run(doc, goal("jackal", "jackal_ab_v1", fixed))
    assert rules(strict, "error") == {"LS.light_on_moving_body", "LG.sim_light_moves"}


def test_shadow_flags_of_required_casters() -> None:
    doc = yard(objects={"cart_a": obj("cart", 12.0, 8.0, cast="off")})
    assert run(doc, goal()).findings == []  # the cart is not a required caster
    shadow = {"id": "OB-SHADOW", "subject_ids": ["cart_a"], "params": {"camera": "yard_fixed"}}
    report = run(doc, goal("jackal", "jackal_ab_v1", shadow))
    assert rules(report) == {"LS.shadow_caster_off"}
    doc = yard()
    doc["robots"]["jackal"]["render"]["cast_shadows"] = "off"
    assert rules(run(doc)) == {"LS.shadow_caster_off"}  # DM1a measures every robot
    doc = yard()
    doc["lighting"]["sun"]["shadows"] = "none"
    assert rules(run(doc)) == {"LS.sun_without_shadows"}


def test_the_humanoids_base_offset_against_the_foot_floor_tolerance() -> None:
    feet = next(g for g in STATIC if g.gate == "H.foot_floor_contact").threshold
    assert feet is not None
    doc = yard(robots={"walker": humanoid((5.0, 2.0), (5.0, 14.0))})
    g = goal("walker", "humanoid_kin_v1")
    doc["robots"]["walker"]["params"]["base_offset_m"] = round(feet * 0.5, 3)
    assert run(doc, g).findings == []
    doc["robots"]["walker"]["params"]["base_offset_m"] = round(-feet * 2.5, 3)
    report = run(doc, g)
    assert rules(report) == {"LS.base_offset_off_floor"} and report.classes == ["LINT-spec"]


# --- LINT-geom: L-sim -----------------------------------------------------------------------------------
def test_a_non_carving_mover_parked_on_the_route_meets_the_robot() -> None:
    cart = path_motion((0.0, 9.0, 8.0), (4.0, 5.0, 8.0))  # parks across the route at t = 4 s
    doc = yard(objects={"cart_a": obj("cart", 9.0, 8.0, motion=cart)})
    report = run(doc, goal())
    contact = [f for f in report.findings if f.rule == "LG.sim_contact"]
    assert len(contact) == 1 and contact[0].pointer == "/objects/cart_a"
    assert contact[0].t_s is not None and contact[0].t_s > 4.0
    assert "LG.unplanned_mover_crosses_route" in rules(report, "warning")
    assert report.classes == ["LINT-geom"]
    # Carving: the planner sees the cart and re-plans; whether a route remains is not L-sim's call.
    doc["objects"]["cart_a"]["nav"]["role"] = "obstacle_carving"
    assert run(doc, goal()).findings == []


def test_a_mover_that_crosses_after_the_robot_passed_is_only_a_warning() -> None:
    cart = path_motion((20.0, 9.0, 4.0), (24.0, 5.0, 4.0))  # the robot passed z = 4 long before
    report = run(yard(objects={"cart_a": obj("cart", 9.0, 4.0, motion=cart)}), goal())
    assert rules(report) == {"LG.unplanned_mover_crosses_route"} and not report.caught


def test_a_hinged_leaf_that_closes_across_the_route() -> None:
    # Open along the route at x = 5.6 (hinge at (5.6, 8.0)); closed at yaw 180 it spans x 4.6 to 5.6.
    door = obj("leaf", 5.6, 7.5, yaw=90.0, motion=hinge_motion((2.0, 90.0), (4.0, 180.0)))
    doc = yard(objects={"gate_a": door})
    report = run(doc, goal())
    assert "LG.sim_contact" in rules(report, "error")
    doc["objects"]["gate_a"]["nav"]["role"] = "obstacle_carving"
    assert "LG.sim_contact" not in rules(run(doc, goal()))


def test_the_turn_sweep_clips_an_unbaked_post_outside_both_straight_corridors() -> None:
    # The Jackal stops at (5, 8) and turns from +z to +x; the post sits in the quadrant behind its left
    # side, outside both straight corridors (half-width 0.25 m) but inside the rotating footprint.
    doc = yard(
        robots={"jackal": jackal((5.0, 2.0), (10.0, 8.0), waypoints=((5.0, 8.0),))},
        objects={"post_a": obj("post", 5.0 - 0.31, 8.0 + 0.20, nav="ignored")},
    )
    report = run(doc, goal())
    assert "L0.precheck" not in rules(report)
    assert rules(report, "error") == {"LG.sim_turn_sweep"}
    # Baked, the planner keeps the robot its navigation radius away from it.
    doc["objects"]["post_a"]["nav"]["role"] = "obstacle_static"
    assert run(doc, goal()).findings == []


def test_two_robots_whose_routes_cross_at_the_same_time() -> None:
    doc = yard(
        robots={
            "a": jackal((2.0, 8.0), (10.0, 8.0), yaw=90.0),
            "b": jackal((6.0, 4.0), (6.0, 12.0)),
        }
    )
    report = run(doc)
    hits = [f for f in report.findings if f.rule == "LG.sim_contact"]
    assert {f.pointer for f in hits} == {"/robots/a", "/robots/b"}


def test_a_given_t0_path_replaces_the_spec_route() -> None:
    doc = yard(objects={"box_a": obj("box", 7.0, 8.0, nav="ignored")})
    assert run(doc).findings == []
    report = run(doc, paths={"jackal": [(5.0, 2.0), (7.0, 8.0), (5.0, 14.0)]})
    assert report.path_source == {"jackal": "given"}
    assert "LG.sim_contact" in rules(report, "error")


def test_a_shadow_beyond_the_shadow_distance_in_the_reference_camera() -> None:
    doc = yard()
    doc["lighting"]["urp"]["shadow_distance_m"] = 7.0  # yard_fixed stands 6 m up behind the start
    report = run(doc, goal())
    (fade,) = [f for f in report.findings if f.rule == "LG.shadow_beyond_distance"]
    assert fade.observed is not None and fade.observed > 7.0 and fade.t_s is not None
    assert run(doc).findings == []  # without a GoalSpec there is no capture profile


def two_rooms(door_width: float) -> dict[str, Any]:
    """Two 4 x 4 m rooms sharing the wall x = 4 with one doorway at z = 2; the Jackal crosses it."""
    room = lambda x0: {  # noqa: E731
        "polygon": [
            {"x": x0, "z": 0.0},
            {"x": x0 + 4.0, "z": 0.0},
            {"x": x0 + 4.0, "z": 4.0},
            {"x": x0, "z": 4.0},
        ],
        "height_m": 2.6,
    }
    doc = yard(
        family="apartment_v1",
        shell={
            "kind": "room",
            "rooms": {"room_a": room(0.0), "room_b": room(4.0)},
            "openings": {
                "door_ab": {
                    "wall_ref": {"room_id": "room_a", "edge": 1, "offset_m": 2.0},
                    "width_m": door_width,
                    "height_m": 2.1,
                    "sill_m": 0.0,
                }
            },
            "features": {},
        },
        robots={"jackal": jackal((2.0, 2.0), (6.0, 2.0), yaw=90.0)},
    )
    doc["zones"]["all"]["aabb_xz"] = _region(0.0, 0.0, 8.0, 4.0)
    return doc


def test_a_doorway_narrower_than_the_navigation_diameter_closes() -> None:
    radius = next(g for g in DYNAMIC if g.gate == "H.dyn_blocked_at_start").params[
        "radius_jackal_m"
    ]
    wide = two_rooms(round(2 * radius + 0.1, 1))
    assert run(wide).findings == []
    narrow = two_rooms(round(2 * radius - 0.1, 1))
    report = run(narrow)
    assert "L0.precheck" not in rules(report)  # the straight corridor still fits
    assert rules(report) == {"LG.opening_below_nav_width"}


def test_a_goal_inside_the_navmesh_margin_cannot_be_reached() -> None:
    doc = yard(robots={"jackal": jackal((5.0, 2.0), (5.0, 19.9))})
    report = run(doc)
    assert (
        rules(report) == {"LG.goal_inside_nav_margin"}
        and "yard's edge" in report.findings[0].message
    )
    doc["robots"]["jackal"] = jackal((5.0, 2.0), (5.0, 19.0))
    assert run(doc).findings == []


# --- static physics -----------------------------------------------------------------------------------------
def _ramp(slope: float, yaw: float = 0.0) -> dict[str, Any]:
    return {
        "kind": "ramp",
        "pose": {"position": _v(5.0, 8.0), "yaw_deg": yaw},
        "width_m": 3.0,
        "depth_m": 2.0,
        "slope_deg": slope,
    }


def test_traction_on_a_ramp_is_the_lesser_of_wheel_and_floor_friction() -> None:
    doc = yard()
    doc["shell"]["features"] = {"ramp_a": _ramp(25.0)}
    doc["robots"]["jackal"]["params"]["wheel_friction"] = 0.2
    assert rules(run(doc)) == {"LP.traction_below_slope"}
    doc["robots"]["jackal"]["params"]["wheel_friction"] = 1.2  # capped by the floor, still enough
    assert run(doc).findings == []


def test_static_tip_over_along_and_across_a_ramp_and_under_braking() -> None:
    doc = yard()
    doc["shell"]["features"] = {"ramp_a": _ramp(25.0)}
    doc["robots"]["jackal"]["payload"] = {"mass_kg": 5.0, "com_height_m": 0.1}
    assert run(doc).findings == []
    doc["robots"]["jackal"]["payload"]["com_height_m"] = 0.8
    report = run(doc)
    assert {"LP.static_tip_over", "LP.brake_tip_over"} <= rules(report, "error")
    assert report.classes == ["static-physics"]
    # Across the travel: the ramp turned 90 degrees, crossed sideways.
    doc["shell"]["features"] = {"ramp_a": _ramp(25.0, yaw=90.0)}
    doc["robots"]["jackal"]["payload"]["com_height_m"] = 0.45
    report = run(doc)
    assert rules(report) == {"LP.static_tip_over"}


def test_a_curb_above_the_step_climb() -> None:
    doc = yard()
    curb = {
        "kind": "curb",
        "pose": {"position": _v(5.0, 8.0), "yaw_deg": 0.0},
        "width_m": 4.0,
        "depth_m": 0.3,
        "height_m": 0.04,
    }
    doc["shell"]["features"] = {"curb_a": curb}
    assert run(doc).findings == []
    curb["height_m"] = 0.09
    report = run(doc)
    assert rules(report) == {"LP.step_above_climb"}
    walker = yard(robots={"walker": humanoid((5.0, 2.0), (5.0, 14.0))})
    walker["shell"]["features"] = {"curb_a": curb}
    assert run(walker).findings == []  # the humanoid's step offset is higher


# --- L-sim's pieces ---------------------------------------------------------------------------------------------
def test_keyframes_hold_before_the_first_and_after_the_last() -> None:
    spec = SceneSpec.model_validate(
        yard(
            objects={
                "cart_a": obj(
                    "cart", 1.0, 1.0, motion=path_motion((2.0, 3.0, 3.0), (4.0, 5.0, 3.0))
                )
            }
        )
    )
    m = spec.objects["cart_a"].motion
    base = (1.0, 0.0, 1.0, 0.0)
    assert lsim.keyframe_pose(m, base, 1.0) == base
    assert lsim.keyframe_pose(m, base, 3.0)[0] == pytest.approx(4.0)
    assert lsim.keyframe_pose(m, base, 9.0)[0] == pytest.approx(5.0)


def test_a_hinged_leaf_turns_about_its_hinge_axis() -> None:
    # Base yaw 90 (local x points to -z), hinge 0.5 m along -x local, so the hinge is at (5.6, 8.0).
    x, z, yaw = lsim.hinge_leaf((5.6, 0.0, 7.5, 90.0), -0.5, 180.0)
    assert (x, z, yaw) == (pytest.approx(5.1), pytest.approx(8.0), 180.0)
    assert lsim.hinge_leaf((5.6, 0.0, 7.5, 90.0), -0.5, 90.0)[:2] == (
        pytest.approx(5.6),
        pytest.approx(7.5),
    )


def test_the_jackal_stops_and_rotates_but_the_humanoid_turns_on_the_move() -> None:
    doc = yard(robots={"jackal": jackal((5.0, 2.0), (10.0, 8.0), waypoints=((5.0, 8.0),))})
    spec = SceneSpec.model_validate(doc)
    tl = lsim.robot_timeline(spec, "jackal")
    turns = [p for p in tl if p.phase == "turn"]
    assert turns and all((p.x, p.z) == pytest.approx((5.0, 8.0)) for p in turns)
    # 90 degrees at 1.5 rad/s takes about 1.05 s.
    assert turns[-1].t - turns[0].t == pytest.approx(math.radians(90.0) / 1.5, abs=0.06)
    assert tl[-1].phase == "arrived" and (tl[-1].x, tl[-1].z) == pytest.approx((10.0, 8.0))
    doc["robots"] = {"walker": humanoid((5.0, 2.0), (10.0, 8.0))}
    doc["robots"]["walker"]["waypoints"] = [_v(5.0, 8.0)]
    walk = lsim.robot_timeline(SceneSpec.model_validate(doc), "walker")
    assert not [p for p in walk if p.phase == "turn"]
    assert walk[-1].t < tl[-1].t  # faster and no stop


# --- the suite's identity and its independence from the fixtures ---------------------------------------------
def test_the_lock_records_the_suites_hash_and_rules() -> None:
    lock = json.loads((REPO / lint.LOCK_PATH).read_text(encoding="utf-8"))
    assert lock["suite"] == lint.SUITE_ID
    assert lock["sha256"] == lint.suite_sha256(), "the suite changed after its freeze"
    assert lock["files"] == lint.suite_files()
    assert lock["rules"] == [r.rule_id for r in lint.RULES]
    assert lock["effort"]["cap_person_days"] == 2.0


def test_rules_predict_registry_gates_and_name_no_defect() -> None:
    gates = {g.gate for g in (*STATIC, *DYNAMIC)}
    for r in lint.RULES:
        assert r.gates and set(r.gates) <= gates, r.rule_id
        assert not re.search(r"\b(D\d{1,2}[ab]?|CAL\d|RR\d|R\d{2})\b", r.rule_id + r.description)


def test_the_suite_reads_neither_the_defect_library_nor_the_fixtures() -> None:
    from scenelab.eval.lgate_v2 import held_out_check  # noqa: F401  (L4 stays a separate check)
    from scenelab.verify_v2.defects import LIBRARY

    for name in lint.SUITE_FILES:
        source = (REPO / "src" / "scenelab" / "eval_v2" / name).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {
            node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
        } | {a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
        assert not {m for m in imported if "defects" in m or "lgate" in m or "canary" in m}, name
        literals = [
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        ]
        # A path into the fixtures (docstrings may say "not fixtures"; no code may open one).
        assert not [s for s in literals if s == "fixtures" or re.search(r"fixtures[/\\]", s)], name
        # No held-out class appears by id or by its library description.
        for did, entry in LIBRARY.items():
            if did.rstrip("ab") in {"D11", "D12"}:
                assert entry.note.lower() not in source.lower(), (name, did)


def test_no_template_threshold_is_a_seeded_value() -> None:
    from scenelab.eval.lgate_v2 import library_constants

    seeded = {round(abs(c.value), 6) for c in library_constants()}
    for prefab, values in lint.TEMPLATE.items():
        for key, value in values.items():
            assert round(abs(value), 6) not in seeded, (prefab, key, value)


def test_a_report_does_not_change_when_the_input_is_copied() -> None:
    doc = yard(
        objects={
            "cart_a": obj("cart", 9.0, 8.0, motion=path_motion((0.0, 9.0, 8.0), (4.0, 5.0, 8.0)))
        }
    )
    a = run(doc, goal())
    b = run(copy.deepcopy(doc), goal())
    assert a.canonical_json() == b.canonical_json()


# --- the suite's dependencies (warned about, never failed on) ----------------------------------------------
def _lock() -> dict[str, Any]:
    return json.loads((REPO / lint.LOCK_PATH).read_text(encoding="utf-8"))


def test_the_lock_records_the_dependencies_at_the_freeze() -> None:
    from scripts import o7_lint

    deps = _lock()["dependencies"]
    assert deps["recorded_at"].startswith("36257c5")
    assert set(deps["files"]) == {*o7_lint.DEPENDENCIES, *o7_lint.TEMPLATE_SOURCES}
    assert all(re.fullmatch(r"[0-9a-f]{64}", sha) for sha in deps["files"].values())
    assert re.fullmatch(r"[0-9a-f]{64}", deps["capture_rule_sha256"])
    # Every scenelab module the suite imports is a recorded dependency, a suite file or left out on purpose.
    left_out = {"src/scenelab/contracts/common.py", "src/scenelab/eval_v2/stats.py"}
    for name in lint.SUITE_FILES:
        tree = ast.parse((REPO / "src" / "scenelab" / "eval_v2" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            module = (node.module or "") if isinstance(node, ast.ImportFrom) else ""
            if not module.startswith("scenelab.") or module == "scenelab.eval_v2":
                continue  # ``from scenelab.eval_v2 import lsim`` imports a suite file
            rel = "src/" + module.replace(".", "/") + ".py"
            assert rel in o7_lint.DEPENDENCIES or rel in left_out, (name, rel)


def test_dependency_drift_is_a_warning_and_only_the_suite_hash_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts import o7_lint

    recorded = _lock()["dependencies"]
    as_frozen = {"capture_rule_sha256": recorded["capture_rule_sha256"], "files": recorded["files"]}
    monkeypatch.setattr(o7_lint, "dependencies", lambda: copy.deepcopy(as_frozen))
    assert o7_lint.main(["hash"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out)["dependency_drift"] == [] and "WARNING" not in err

    drifted = copy.deepcopy(as_frozen)
    drifted["capture_rule_sha256"] = "1" * 64
    drifted["files"]["src/scenelab/verify_v2/registry.py"] = "2" * 64
    monkeypatch.setattr(o7_lint, "dependencies", lambda: drifted)
    assert o7_lint.main(["hash"]) == 0  # drift alone never fails
    out, err = capsys.readouterr()
    drift = json.loads(out)["dependency_drift"]
    assert len(drift) == 2
    assert any(d.startswith("capture rule_sha256") for d in drift)
    assert any("src/scenelab/verify_v2/registry.py changed" in d for d in drift)
    assert err.count("WARNING: ") == 2 and "registry.py" in err

    monkeypatch.setattr(o7_lint.lint, "suite_sha256", lambda: "0" * 64)
    assert o7_lint.main(["hash"]) == 1  # the suite's own hash is the hard check


# --- O7's scoring --------------------------------------------------------------------------------------------------
def test_o7_scores_read_recall_three_ways_with_wilson_intervals() -> None:
    parked = path_motion((0.0, 9.0, 8.0), (4.0, 5.0, 8.0))
    caught = run(yard(objects={"cart_a": obj("cart", 9.0, 8.0, motion=parked)}), goal())
    missed = run(yard(), goal())
    warned = run(
        yard(
            objects={
                "cart_a": obj(
                    "cart", 9.0, 4.0, motion=path_motion((20.0, 9.0, 4.0), (24.0, 5.0, 4.0))
                )
            }
        ),
        goal(),
    )
    items = [
        O7Item("f1", ("H.dyn_stuck",), caught),
        O7Item("f2", ("H.dyn_tipover",), caught),  # caught, but not by a rule predicting DM5
        O7Item("f3", ("H.dyn_robot_penetration",), missed),
        O7Item("f4", ("H.dyn_stuck",), warned),
        O7Item("p1", (), missed),
        O7Item("p2", (), caught),
        O7Item("s1", ("H.support",), missed),  # a static failure is outside H-L's denominator
    ]
    s = o7_scores(items)
    assert (s["dynamic_failures"], s["passes"], s["other_failures"]) == (4, 2, 1)
    assert s["recall_any_error"]["k"] == 2 and s["recall_any_error"]["n"] == 4
    assert s["recall_gate_matched"]["k"] == 1
    assert s["recall_any_finding"]["k"] == 3
    assert s["flagged_passes"]["k"] == 1
    lo, hi = s["recall_any_error"]["wilson95"]
    assert lo < 0.5 < hi
    assert s["by_class"]["LINT-geom"] == 2
