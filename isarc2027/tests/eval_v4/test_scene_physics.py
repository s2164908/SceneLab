import copy
import dataclasses
import json
import math
from pathlib import Path

import pytest
from scene_fixtures import (
    FRAME_T, T0, BodySpec, PartSpec, box, checks_of, context, default_materials, ground, humanoid, one,
    registered_like_thresholds, run, sphere, write_evidence, yaw_q,
)

from eval_v4 import scene_physics as sp
from eval_v4.context import build_context
from eval_v4.devset import devset_index
from eval_v4.evidence import read_evidence
from eval_v4.thresholds import ThresholdsError, load_thresholds

REAL_THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
REAL_CHECK_IDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/eval_v4_check_ids_v2.json")
GROUND_TOP = 0.0


def evidence(tmp_path, bodies, name="ev", **kw):
    return write_evidence(tmp_path / name, bodies, **kw)


def scene_run(tmp_path, bodies, *, role="gen0", **kw):
    """Write the bodies as evidence and evaluate them as one execution."""
    sheet = kw.pop("constraint_sheet", None)
    thresholds = kw.pop("thresholds", "default")
    return run(context(evidence(tmp_path, bodies, **kw), role=role, constraint_sheet=sheet, thresholds=thresholds))


def ground_with_pit():
    """Slabs x -6..-1 and 1..6 (z -5..5), top at y = 0: the strip -1 < x < 1 is a pit with no floor."""
    return ground((((-3.5, -0.05, 0.0), (5.0, 0.1, 10.0)), ((3.5, -0.05, 0.0), (5.0, 0.1, 10.0))))


# ---- the module is the registered check ids ---------------------------------------------------------------

def test_check_ids_are_registered_scene_ids():
    assert set(sp.CHECK_IDS) == {"W2-PEN", "W2-FLOAT", "W2-REST", "W2-PHYS"}
    if REAL_CHECK_IDS.exists():
        scene_ids = json.loads(REAL_CHECK_IDS.read_text())["layers"]["scene"]
        assert set(sp.CHECK_IDS) <= set(scene_ids)


def test_synthetic_thresholds_equal_the_registered_ones():
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registration not mounted")
    real, fake = load_thresholds(REAL_THRESHOLDS)["checks"], registered_like_thresholds()["checks"]
    for name in ("W2-PEN", "W2-FLOAT", "W2-REST"):
        assert real[name]["threshold"] == fake[name]["threshold"]
    assert real["W2-PHYS"]["locked"] == fake["W2-PHYS"]["locked"]
    assert real["W2-PHYS"]["ranges"] == fake["W2-PHYS"]["ranges"]


def test_the_registered_file_reads_into_limits():
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registration not mounted")
    limits = sp.Limits.read(load_thresholds(REAL_THRESHOLDS))
    assert (limits.depth_max_m, limits.gap_max_m, limits.com_inside_support) == (0.02, 0.02, True)
    assert (limits.displacement_max_m, limits.final_speed_max_m_s, limits.rotation_max_deg) == (0.02, 0.05, 5.0)
    # the nine registered fields, each with a rule in the code
    assert [e["field"] for e in limits.locked] == [
        "materials", "material_pairs", "part_materials", "part_collisions", "bodies[].mass_kg", "stepping",
        "buoyancy", "stabiliser", "base_scene/robots/*/payload/mass_kg"]
    assert {e["field"] for e in limits.locked} == set(sp.LOCKED_RULES)


def test_the_v1_file_with_a_list_of_strings_is_not_read(tmp_path):
    th = registered_like_thresholds()
    th["checks"]["W2-PHYS"]["locked"] = ["collision detection mode", "stabiliser.bound_nm"]
    with pytest.raises(ThresholdsError):
        sp.Limits.read(th)
    r = run(context(evidence(tmp_path, [ground(), resting()]), thresholds=th))
    assert r["scene"]["checks"] == [] and r["scene"]["status"] == "not_evaluable"


# ---- W2-PEN -----------------------------------------------------------------------------------------------

def test_box_resting_on_the_ground_reports_zero_depth_and_passes(tmp_path):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.25, 0))])
    c = one(r, "W2-PEN", "crate~ground")
    assert c["subject"] == "crate~ground" and c["value"] == pytest.approx(0.0, abs=1e-9)
    assert c["threshold"] == 0.02 and c["unit"] == "m" and c["passed"] is True
    assert c["source"] == "wp2_thresholds_v2.json:checks.W2-PEN.threshold.depth_max_m"


def test_box_sunk_into_the_ground_fails_with_its_depth(tmp_path):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.20, 0))])  # 0.05 m into the slab
    c = one(r, "W2-PEN", "crate~ground")
    assert c["value"] == pytest.approx(0.05) and c["passed"] is False
    assert {"check_id": "W2-PEN", "layer": "scene", "value": c["value"], "threshold": 0.02} in r["failed_checks"]
    assert r["scene"]["status"] == "fail"


@pytest.mark.parametrize("depth,passed", [(0.0199, True), (0.02, True), (0.0201, False)])
def test_penetration_threshold_boundary(tmp_path, depth, passed):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.25 - depth, 0))])
    c = one(r, "W2-PEN", "crate~ground")
    assert c["value"] == pytest.approx(depth, abs=1e-6)
    # a value exactly at the threshold passes (the rule is "depth > threshold fails"); float noise may tip it
    if depth != 0.02:
        assert c["passed"] is passed


def test_two_props_overlapping_each_other_fail(tmp_path):
    a = box("table", (1.0, 0.8, 1.0), (0, 0.4, 0), role="static")
    b = box("pick_box", (0.2, 0.2, 0.2), (0.0, 0.85, 0.0))  # bottom at 0.75: 0.05 m into the table top
    r = scene_run(tmp_path, [ground(), a, b])
    c = one(r, "W2-PEN", "pick_box~table")  # subject ids are sorted
    assert c["value"] == pytest.approx(0.05) and c["passed"] is False


def test_the_deepest_collider_pair_is_the_body_pair_value_and_there_is_one_check_per_pair(tmp_path):
    long_body = BodySpec("shelf", [
        PartSpec("a", "BoxCollider", {"size_m": [0.5, 0.5, 0.5]}, (0, 0.25, 0)),
        PartSpec("b", "BoxCollider", {"size_m": [0.5, 0.5, 0.5]}, (0.4, 0.22, 0))], "bodies", "static")  # b: 0.03 deep
    r = scene_run(tmp_path, [ground(), long_body])
    assert len([c for c in checks_of(r, "W2-PEN") if c["subject"] == "ground~shelf"]) == 1
    assert one(r, "W2-PEN", "ground~shelf")["value"] == pytest.approx(0.03)


def test_links_of_one_articulation_are_not_compared(tmp_path):
    robot = humanoid((0, 0.875, 0))
    robot.parts[1].pos = (0.0, 0.9, 0.0)  # the torso box inside the pelvis capsule: same body, so no check
    r = scene_run(tmp_path, [ground(), robot])
    assert not [c for c in checks_of(r, "W2-PEN") if "humanoid~humanoid" in c["subject"]]


def test_unsized_mesh_is_reported_as_unsized_never_as_no_overlap(tmp_path):
    wheel = BodySpec("rover", [  # a mesh no robot card sizes
        PartSpec("chassis", "BoxCollider", {"size_m": [0.4, 0.2, 0.6]}, (0, 0.2, 0)),
        PartSpec("wheel_rr", "MeshCollider", {}, (0.3, 0.1, 0.2))], "actors", "dynamic_actor", 22.0)
    r = scene_run(tmp_path, [ground(), wheel])
    c = one(r, "W2-PEN", "rover/wheel_rr#1")
    assert c["subject"] == "rover/wheel_rr#1 [unsized]"
    assert c["value"] is None and c["passed"] is None and c["threshold"] == 0.02
    assert c not in [f for f in r["failed_checks"]] and r["failed_checks"] == []


@pytest.mark.parametrize("centre_y, depth", [(0.098, 0.0), (0.06, 0.038), (0.04, 0.058)])
def test_the_jackal_wheel_is_the_robot_cards_cylinder(tmp_path, centre_y, depth):
    # ruling R-T8a: r 0.098 m, width 0.04 m, axle lateral (the manifest's rotation_xyzw turns the mesh's y axis to x)
    turn = (0.0, 0.0, -0.7071067811865476, 0.7071067811865476)
    jackal = BodySpec("jackal", [
        PartSpec("chassis", "BoxCollider", {"size_m": [0.31, 0.18, 0.42]}, (0, 0.3, 0)),
        PartSpec("wheel_rr", "MeshCollider", {}, (0.19, centre_y, -0.13), rel_quat=turn)], "actors", "dynamic_actor", 22.0)
    r = scene_run(tmp_path, [ground(), jackal], name=f"w{centre_y}")
    c = one(r, "W2-PEN", "ground~jackal")
    assert c["value"] == pytest.approx(depth, abs=1e-6) and c["passed"] is (depth <= 0.02)
    assert not [x for x in checks_of(r, "W2-PEN") if "[unsized]" in x["subject"]]


def test_wheel_sphere_stand_in_is_flagged_approx(tmp_path):
    car = BodySpec("car", [PartSpec("chassis", "WheelCollider", {"radius_m": 0.3}, (0, 0.27, 0))], "actors",
                   "dynamic_actor", 1350.0)
    r = scene_run(tmp_path, [ground(), car])
    c = one(r, "W2-PEN", "car~ground")
    assert c["subject"] == "car~ground [approx]" and c["value"] == pytest.approx(0.03)  # sphere 0.03 m into the slab


def test_collider_without_telemetry_is_reported_not_evaluable(tmp_path):
    odd = BodySpec("prop", [PartSpec("body", "BoxCollider", {"size_m": [0.2, 0.2, 0.2]}, (0, 0.1, 0)),
                            PartSpec("deco", "BoxCollider", {"size_m": [0.1, 0.1, 0.1]}, (0, 0.1, 0),
                                     attributed=False, path="Child")], "bodies", "static")
    r = scene_run(tmp_path, [ground(), odd])
    c = one(r, "W2-PEN", "prop/deco#1")
    assert "[not_evaluable:" in c["subject"] and c["value"] is None and c["passed"] is None


def test_no_telemetry_frame_at_t0_makes_the_motion_checks_not_evaluable(tmp_path):
    bodies = [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.25, 0))]
    r = scene_run(tmp_path, bodies, frame_t=(-0.1, -0.08, -0.06, -0.04, 0.04, 0.06))
    for check_id in ("W2-PEN", "W2-FLOAT", "W2-REST"):
        (c,) = checks_of(r, check_id)
        assert c["subject"].startswith("scene [not_evaluable:") and c["value"] is None and c["passed"] is None
    assert checks_of(r, "W2-PHYS")  # the job.json part still runs
    assert r["scene"]["status"] == "ok"  # nothing failed; PHYS checks passed


def test_no_check_at_all_evaluated_leaves_the_status_not_evaluable(tmp_path):
    bodies = [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.25, 0))]
    th = registered_like_thresholds()
    r = scene_run(tmp_path, bodies, frame_t=(-0.1, -0.08, -0.06, -0.04, 0.04, 0.06), thresholds=th,
                  materials={}, material_pairs=[], buoyancy=None, part_materials=[])
    assert all(c["passed"] is None for c in r["scene"]["checks"]) and r["scene"]["status"] == "not_evaluable"


def test_penetration_threshold_comes_from_the_threshold_file(tmp_path):
    th = registered_like_thresholds()
    th["checks"]["W2-PEN"]["threshold"]["depth_max_m"] = 0.1
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.20, 0))], thresholds=th)
    c = one(r, "W2-PEN", "crate~ground")
    assert c["threshold"] == 0.1 and c["passed"] is True


# ---- W2-FLOAT ---------------------------------------------------------------------------------------------

def test_box_on_the_ground_is_supported(tmp_path):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.25, 0))])
    c = one(r, "W2-FLOAT", "crate")
    assert c["subject"] == "crate" and c["passed"] is True and c["unit"] == "m"
    assert c["value"]["gap_m"] == pytest.approx(0.0, abs=1e-9) and c["value"]["com_inside_support"] is True
    assert c["value"]["com_margin_m"] == pytest.approx(5.0)  # 5 m of slab to the nearest edge
    assert c["threshold"] == {"gap_max_m": 0.02, "com_inside_support": True}
    assert c["source"] == "wp2_thresholds_v2.json:checks.W2-FLOAT.threshold"


@pytest.mark.parametrize("hover,passed", [(0.01, True), (0.019, True), (0.03, False), (0.5, False)])
def test_hovering_box_gap_against_the_threshold(tmp_path, hover, passed):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.25 + hover, 0))])
    c = one(r, "W2-FLOAT", "crate")
    assert c["value"]["gap_m"] == pytest.approx(hover, abs=1e-9) and c["passed"] is passed


def test_a_box_slightly_sunk_has_a_negative_gap_and_passes_float(tmp_path):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.24, 0))])
    c = one(r, "W2-FLOAT", "crate")
    assert c["value"]["gap_m"] == pytest.approx(-0.01) and c["passed"] is True


def test_a_box_sunk_deeper_than_the_gap_threshold_reports_its_negative_gap_and_is_decided_as_usual(tmp_path):
    r = scene_run(tmp_path, [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.20, 0))])  # 0.05 m into the floor
    c = one(r, "W2-FLOAT", "crate")
    assert c["subject"] == "crate" and c["passed"] is True  # a negative gap passes; the penetration is W2-PEN's job
    assert c["value"]["gap_m"] == pytest.approx(-0.05) and c["value"]["com_inside_support"] is True
    assert c["value"]["com_margin_m"] == pytest.approx(5.0)
    assert one(r, "W2-PEN", "crate~ground")["passed"] is False
    assert r["scene"]["status"] == "fail"


def test_a_sunk_box_is_still_judged_on_its_centre_of_mass(tmp_path):
    table = box("table", (1.0, 0.75, 1.0), (0, 0.375, 0), role="static")
    block = box("block", (0.6, 0.2, 0.2), (0.6, 0.80, 0))  # 0.05 m into a table top it overhangs, centre past the edge
    c = one(scene_run(tmp_path, [ground(), table, block]), "W2-FLOAT", "block")
    assert c["value"]["gap_m"] == pytest.approx(-0.05) and c["value"]["com_inside_support"] is False
    assert c["passed"] is False and c["subject"] == "block"


def test_a_box_sunk_into_a_table_top_reports_the_table_not_the_floor_below_it(tmp_path):
    table = box("table", (1.0, 0.75, 1.0), (0, 0.375, 0), role="static")
    cup = box("cup", (0.1, 0.1, 0.1), (0.1, 0.75, 0.1))  # lowest point 0.70: 0.05 m into the table top
    c = one(scene_run(tmp_path, [ground(), table, cup]), "W2-FLOAT", "cup")
    assert c["value"]["gap_m"] == pytest.approx(-0.05) and c["value"]["com_margin_m"] == pytest.approx(0.4)
    assert c["passed"] is True and c["subject"] == "cup"


def test_a_box_sunk_in_a_pit_edge_slab_keeps_its_gap_and_one_with_no_surface_under_it_stays_null(tmp_path):
    sunk = scene_run(tmp_path, [ground_with_pit(), box("crate", (0.6, 0.4, 0.4), (1.1, 0.15, 0))])
    assert one(sunk, "W2-FLOAT", "crate")["value"]["gap_m"] == pytest.approx(-0.05)
    over = scene_run(tmp_path / "o", [ground_with_pit(), box("crate", (0.4, 0.4, 0.4), (0, 0.2, 0))])
    c = one(over, "W2-FLOAT", "crate")
    assert c["subject"] == "crate [no_support_surface]" and c["value"]["gap_m"] is None


def test_a_surface_that_ends_above_the_boxs_top_is_never_its_support(tmp_path):
    board = box("board", (2.0, 0.05, 2.0), (0, 1.0, 0), role="static")  # top at 1.025, over a pit
    over_pit = scene_run(tmp_path, [ground_with_pit(), board, box("crate", (0.2, 0.2, 0.2), (0, 0.6, 0))])
    assert one(over_pit, "W2-FLOAT", "crate")["subject"] == "crate [no_support_surface]"
    buried = scene_run(tmp_path / "b", [ground(), box("crate", (0.5, 0.5, 0.5), (0, -0.5, 0))])  # wholly below the floor
    assert one(buried, "W2-FLOAT", "crate")["subject"] == "crate [no_support_surface]"


def test_support_is_the_table_top_not_the_floor_below_it(tmp_path):
    table = box("table", (1.0, 0.75, 1.0), (0, 0.375, 0), role="static")
    cup = box("cup", (0.1, 0.1, 0.1), (0.1, 0.80, 0.1))
    r = scene_run(tmp_path, [ground(), table, cup])
    c = one(r, "W2-FLOAT", "cup")
    assert c["passed"] is True and c["value"]["gap_m"] == pytest.approx(0.0, abs=1e-9)
    assert c["value"]["com_margin_m"] == pytest.approx(0.4)  # 0.5 - 0.1 from the table edge
    assert one(r, "W2-FLOAT", "table")["passed"] is True  # the kinematic table stands on the floor


def test_center_of_mass_over_the_edge_of_the_support_fails(tmp_path):
    table = box("table", (1.0, 0.75, 1.0), (0, 0.375, 0), role="static")
    block = box("block", (0.6, 0.2, 0.2), (0.6, 0.85, 0), mass=2.0)  # x 0.3..0.9 over a table that ends at x = 0.5
    r = scene_run(tmp_path, [ground(), table, block])
    c = one(r, "W2-FLOAT", "block")
    assert c["value"]["gap_m"] == pytest.approx(0.0, abs=1e-9)
    assert c["value"]["com_inside_support"] is False and c["value"]["com_margin_m"] == pytest.approx(-0.1)
    assert c["passed"] is False


def test_center_of_mass_inside_with_part_of_the_box_overhanging_passes(tmp_path):
    table = box("table", (1.0, 0.75, 1.0), (0, 0.375, 0), role="static")
    block = box("block", (0.6, 0.2, 0.2), (0.3, 0.85, 0))  # x 0.0..0.6, centre 0.3 on the table
    r = scene_run(tmp_path, [ground(), table, block])
    c = one(r, "W2-FLOAT", "block")
    assert c["passed"] is True and c["value"]["com_margin_m"] == pytest.approx(0.2)


def test_com_requirement_comes_from_the_threshold_file(tmp_path):
    th = registered_like_thresholds()
    th["checks"]["W2-FLOAT"]["threshold"]["com_inside_support"] = False
    table = box("table", (1.0, 0.75, 1.0), (0, 0.375, 0), role="static")
    block = box("block", (0.6, 0.2, 0.2), (0.6, 0.85, 0))
    c = one(scene_run(tmp_path, [ground(), table, block], thresholds=th), "W2-FLOAT", "block")
    assert c["passed"] is True and c["value"]["com_inside_support"] is False
    assert c["threshold"]["com_inside_support"] is False


def test_box_over_a_pit_has_no_support_null_gap_and_fails(tmp_path):
    r = scene_run(tmp_path, [ground_with_pit(), box("crate", (0.4, 0.4, 0.4), (0, 0.2, 0))])
    c = one(r, "W2-FLOAT", "crate")
    assert c["subject"] == "crate [no_support_surface]" and c["passed"] is False
    assert c["value"] == {"gap_m": None, "com_margin_m": None, "com_inside_support": None}
    assert {"check_id": "W2-FLOAT", "layer": "scene", "value": c["value"], "threshold": c["threshold"]} in r["failed_checks"]


def test_box_on_the_lip_of_a_pit_with_its_centre_on_the_slab_passes(tmp_path):
    r = scene_run(tmp_path, [ground_with_pit(), box("crate", (0.6, 0.4, 0.4), (1.1, 0.2, 0))])  # x 0.8..1.4
    c = one(r, "W2-FLOAT", "crate")
    assert c["passed"] is True and c["value"]["com_margin_m"] == pytest.approx(0.1)


def test_box_hanging_over_a_pit_with_its_centre_in_the_pit_fails_on_the_centre_of_mass(tmp_path):
    r = scene_run(tmp_path, [ground_with_pit(), box("crate", (0.6, 0.4, 0.4), (0.8, 0.2, 0))])  # x 0.5..1.1, centre 0.8
    c = one(r, "W2-FLOAT", "crate")
    assert c["value"]["gap_m"] == pytest.approx(0.0, abs=1e-9)
    assert c["value"]["com_inside_support"] is False and c["passed"] is False


def test_a_thin_plate_hovering_is_not_supported_by_its_own_top(tmp_path):
    # the plate's own top face is 0.01 m above its lowest point: it must not count as the surface under it
    plate = box("sign", (0.5, 0.01, 0.5), (0, 0.805, 0), role="static")
    c = one(scene_run(tmp_path, [ground(), plate]), "W2-FLOAT", "sign")
    assert c["value"]["gap_m"] == pytest.approx(0.8) and c["passed"] is False


def test_a_surface_above_the_body_is_not_a_support(tmp_path):
    shelf_board = box("board", (2.0, 0.05, 2.0), (0, 1.0, 0), role="static")  # top at 1.025
    crate = box("crate", (0.2, 0.2, 0.2), (0, 0.6, 0))  # hovering below the board
    r = scene_run(tmp_path, [ground(), shelf_board, crate])
    c = one(r, "W2-FLOAT", "crate")
    assert c["value"]["gap_m"] == pytest.approx(0.5) and c["passed"] is False


def test_kinematic_furniture_floating_fails(tmp_path):
    r = scene_run(tmp_path, [ground(), box("shelf", (1.0, 0.5, 0.4), (0, 1.0, 0), role="static")])
    c = one(r, "W2-FLOAT", "shelf")
    assert c["value"]["gap_m"] == pytest.approx(0.75) and c["passed"] is False


def test_ball_actor_is_a_prop_but_robots_humanoids_and_vehicles_are_not_checked(tmp_path):
    ball = sphere("pvc_ball_v1", 0.05, (0, 1.05, 0))
    bodies = [ground(), ball, humanoid((3, 2.0, 0)),
              box("jackal", (0.4, 0.2, 0.6), (-3, 1.5, 0), role="dynamic_actor", collection="actors"),
              box("car", (1.8, 1.4, 4.0), (2, 3.0, 3), role="dynamic_actor", collection="actors")]
    kinds = {"pvc_ball_v1": "ball", "humanoid": "humanoid", "jackal": "jackal", "car": "car"}
    r = scene_run(tmp_path, bodies, actor_kinds=kinds)
    assert [c["subject"] for c in checks_of(r, "W2-FLOAT")] == ["pvc_ball_v1"]
    assert one(r, "W2-FLOAT", "pvc_ball_v1")["value"]["gap_m"] == pytest.approx(1.0)


def test_an_actor_missing_from_the_job_is_an_actor(tmp_path):
    r = scene_run(tmp_path, [ground(), sphere("mystery", 0.05, (0, 1.05, 0))], actor_kinds={})
    assert checks_of(r, "W2-FLOAT") == []


JACKAL_ROBOTS = {"base_scene": {"robots": {"jackal_0": {"driver": "jackal_skid_steer_v1", "prefab_id": "jackal_ab_v1"}}}}


def jackal_chassis():
    """The ball-drop wordings' Jackal: a static body in the bodies collection, chassis box 0.0635 m above the floor."""
    return box("jackal", (0.31, 0.184, 0.42), (1.2, 0.1555, 1.4), role="static", part="jackal_chassis")


def test_a_body_named_like_a_robot_of_the_job_is_an_actor_whatever_its_collection(tmp_path):
    crate = box("crate", (0.5, 0.5, 0.5), (3, 0.25, 0))
    r = scene_run(tmp_path, [ground(), jackal_chassis(), crate], **JACKAL_ROBOTS)
    assert [c["subject"] for c in checks_of(r, "W2-FLOAT")] == ["crate"]
    assert [c["subject"] for c in checks_of(r, "W2-REST")] == ["crate [held during preroll]"]
    # the same body in a job without that robot is a kinematic prop and floats
    control = scene_run(tmp_path / "c", [ground(), jackal_chassis(), crate])
    jackal = one(control, "W2-FLOAT", "jackal")
    assert jackal["passed"] is False and jackal["value"]["gap_m"] == pytest.approx(0.0635, abs=1e-6)


def test_the_robot_key_itself_and_an_actor_of_a_robot_kind_in_the_bodies_collection_are_actors(tmp_path):
    keyed = BodySpec("jackal_0", jackal_chassis().parts, "bodies", "static")
    r = scene_run(tmp_path, [ground(), keyed], **JACKAL_ROBOTS)
    assert checks_of(r, "W2-FLOAT") == []
    listed = box("rover", (0.3, 0.2, 0.4), (0, 1.0, 0), role="dynamic")  # in scene.actors as a car, built as a body
    r = scene_run(tmp_path / "a", [ground(), listed], actor_kinds={"rover": "car"})
    assert checks_of(r, "W2-FLOAT") == [] and checks_of(r, "W2-REST") == []


def test_a_prop_that_merely_starts_with_a_robot_name_is_still_a_prop(tmp_path):
    cart = box("jackal_cart", (0.3, 0.2, 0.4), (0, 1.0, 0), role="static")
    r = scene_run(tmp_path, [ground(), cart], **JACKAL_ROBOTS)
    assert one(r, "W2-FLOAT", "jackal_cart")["passed"] is False


def test_robot_ids_helper():
    assert sp.robot_ids({"base_scene": {"robots": {"jackal_0": {}, "rover": {}, "arm_12_3": {}}}}) == {
        "jackal_0", "jackal", "rover", "arm_12_3", "arm_12"}
    assert sp.robot_ids({}) == set() and sp.robot_ids({"base_scene": {"robots": []}}) == set()
    assert sp.robot_ids({"base_scene": None}) == set()


def test_ground_hazards_and_visual_only_are_never_checked(tmp_path):
    hazard = box("hazard_0", (1.0, 0.5, 1.0), (4, 3.0, 0), role="hurdle", collection="hazards")
    r = scene_run(tmp_path, [ground(), hazard])
    assert checks_of(r, "W2-FLOAT") == [] and checks_of(r, "W2-REST") == []
    assert [c["subject"] for c in checks_of(r, "W2-PEN")] == []


def hook_scene(tmp_path, sheet):
    hook = box("hook_prop", (0.2, 0.2, 0.2), (0, 1.5, 0), role="static")
    return scene_run(tmp_path, [ground(), hook], constraint_sheet=sheet)


def sheet(allow, bindings=None):
    return {"bindings": bindings or {"hook": {"catalogue_classes": ["hook_prop", "sign"]}},
            "allow_unsupported": allow}


def test_allow_unsupported_exempts_the_binding_s_bodies_but_still_reports_the_values(tmp_path):
    r = hook_scene(tmp_path, sheet(["hook"]))
    c = one(r, "W2-FLOAT", "hook_prop")
    assert c["subject"] == "hook_prop [exempt:hook]" and c["passed"] is True
    assert c["value"]["gap_m"] == pytest.approx(1.4)
    assert [x for x in r["failed_checks"] if x["check_id"] == "W2-FLOAT"] == []


def test_a_body_named_like_the_binding_is_exempt_too(tmp_path):
    c = one(hook_scene(tmp_path, sheet(["hook_prop"], bindings={"hook_prop": {"catalogue_classes": ["x"]}})),
            "W2-FLOAT", "hook_prop")
    assert c["subject"] == "hook_prop [exempt:hook_prop]" and c["passed"] is True


def test_a_sheet_that_does_not_list_the_binding_exempts_nothing(tmp_path):
    c = one(hook_scene(tmp_path, sheet([])), "W2-FLOAT", "hook_prop")
    assert c["passed"] is False and c["subject"] == "hook_prop"


def test_no_sheet_no_exemption(tmp_path):
    c = one(hook_scene(tmp_path, None), "W2-FLOAT", "hook_prop")
    assert c["passed"] is False and c["subject"] == "hook_prop"


def test_exempt_bodies_helper():
    class B:  # only .id is read
        def __init__(self, i):
            self.id = i

    assert sp.exempt_bodies(None, [B("a")]) == {} and sp.exempt_bodies({}, [B("a")]) == {}
    bodies = [B("sign"), B("hook_prop"), B("table")]
    assert sp.exempt_bodies(sheet(["hook"]), bodies) == {"sign": "hook", "hook_prop": "hook"}


def test_prop_with_only_an_unsized_collider_is_not_evaluable_for_float(tmp_path):
    mesh = BodySpec("statue", [PartSpec("body", "MeshCollider", {}, (0, 0.5, 0))], "bodies", "static")
    c = one(scene_run(tmp_path, [ground(), mesh]), "W2-FLOAT", "statue")
    assert "[not_evaluable: no sized collider]" in c["subject"] and c["passed"] is None and c["value"] is None


# ---- W2-REST ----------------------------------------------------------------------------------------------

def resting(ident="crate", **kw):
    return box(ident, (0.5, 0.5, 0.5), kw.pop("pos", (0, 0.25, 0)), **kw)


def settled(ident="crate", **kw):
    """At rest with 10 micrometres of jitter on odd rows (not frozen), back at its place at t = 0."""
    body = resting(ident, **kw)
    body.parts[0].pos = lambda row: (1e-5 * (row % 2), 0.25, 0.0)
    return body


def drifting(dx_total, ident="crate"):
    """Moves in x by dx_total over the rows up to t = 0 (linear), then stays."""
    body = resting(ident)
    body.parts[0].pos = lambda row: (min(row, T0) / T0 * dx_total, 0.25, 0.0)
    return body


def test_body_at_rest_passes_with_continuous_values_and_the_short_window_flag(tmp_path):
    r = scene_run(tmp_path, [ground(), settled()])
    c = one(r, "W2-REST", "crate")
    assert c["subject"] == "crate" and c["passed"] is True and c["unit"] is None
    assert c["value"]["displacement_m"] == pytest.approx(0.0, abs=1e-9) and c["value"]["final_speed_m_s"] == 0.0
    assert c["value"]["max_excursion_m"] == pytest.approx(1e-5)
    assert c["value"]["rotation_deg"] == pytest.approx(0.0, abs=1e-6)
    assert c["value"]["window_s"] == [FRAME_T[0], 0.0]
    assert c["threshold"] == {"displacement_max_m": 0.02, "final_speed_max_m_s": 0.05, "rotation_max_deg": 5.0}
    assert c["source"].startswith("wp2_thresholds_v2.json:checks.W2-REST.threshold") and "short_window" in c["source"]


@pytest.mark.parametrize("dx,passed", [(0.01, True), (0.05, False), (-0.05, False)])
def test_displacement_over_the_window(tmp_path, dx, passed):
    c = one(scene_run(tmp_path, [ground(), drifting(dx)]), "W2-REST", "crate")
    assert c["value"]["displacement_m"] == pytest.approx(abs(dx)) and c["passed"] is passed


@pytest.mark.parametrize("speed,passed", [(0.04, True), (0.1, False)])
def test_final_speed(tmp_path, speed, passed):
    body = settled()  # not frozen
    body.parts[0].vel = lambda row: (speed, 0.0, 0.0) if row == T0 else (9.0, 0.0, 0.0)  # only the t = 0 row counts
    c = one(scene_run(tmp_path, [ground(), body]), "W2-REST", "crate")
    assert c["value"]["final_speed_m_s"] == pytest.approx(speed) and c["passed"] is passed


def test_velocity_noise_on_a_frozen_pose_is_still_held(tmp_path):
    body = resting()  # position and rotation identical in every frame
    body.parts[0].vel = lambda row: (1e-5 * (row % 2), 0.0, 0.0)  # R-T3e: not motion
    c = one(scene_run(tmp_path, [ground(), body]), "W2-REST", "crate")
    assert c["subject"] == "crate [held during preroll]" and c["passed"] is None
    assert c["value"]["final_speed_m_s"] == pytest.approx(0.0)  # T0 is an even row
    loud = resting()
    loud.parts[0].vel = (0.3, 0.0, 0.0)  # even a real speed on a frozen pose cannot be told apart from noise
    c = one(scene_run(tmp_path / "l", [ground(), loud]), "W2-REST", "crate")
    assert c["subject"] == "crate [held during preroll]" and c["value"]["final_speed_m_s"] == pytest.approx(0.3)


@pytest.mark.parametrize("degrees,passed", [(3.0, True), (10.0, False), (-10.0, False)])
def test_rotation_over_the_window(tmp_path, degrees, passed):
    body = resting()
    body.parts[0].quat = lambda row: yaw_q(degrees) if row >= T0 else (0.0, 0.0, 0.0, 1.0)
    c = one(scene_run(tmp_path, [ground(), body]), "W2-REST", "crate")
    assert c["value"]["rotation_deg"] == pytest.approx(abs(degrees), abs=1e-3) and c["passed"] is passed


def test_displacement_is_start_to_end_and_the_excursion_is_reported_beside_it(tmp_path):
    body = resting()
    body.parts[0].pos = lambda row: (0.3 if row == 2 else 0.0, 0.25, 0.0)  # out and back
    c = one(scene_run(tmp_path, [ground(), body]), "W2-REST", "crate")
    assert c["value"]["displacement_m"] == pytest.approx(0.0) and c["value"]["max_excursion_m"] == pytest.approx(0.3)
    assert c["passed"] is True


def test_the_window_ends_at_t0_not_at_the_end_of_the_telemetry(tmp_path):
    body = resting()
    body.parts[0].pos = lambda row: (1e-5 * (row % 2) if row <= T0 else 1.0, 0.25, 0.0)  # moves only after t = 0
    assert one(scene_run(tmp_path, [ground(), body]), "W2-REST", "crate")["passed"] is True


def test_actors_are_never_checked_for_rest_but_static_props_are(tmp_path):
    sway = humanoid()
    for p in sway.parts:
        base = p.pos
        p.pos = lambda row, base=base: (base[0] + 0.5 * row, base[1], base[2])
    table = box("table", (1.0, 0.75, 1.0), (4, 0.375, 0), role="static")
    r = scene_run(tmp_path, [ground(), sway, table], actor_kinds={"humanoid": "humanoid"})
    (c,) = checks_of(r, "W2-REST")  # the table is kinematic and frozen: held, not decided
    assert c["subject"] == "table [held during preroll]" and c["passed"] is None
    moving_table = box("table", (1.0, 0.75, 1.0), (4, 0.375, 0), role="static")
    moving_table.parts[0].pos = lambda row: (4 + 1e-5 * (row % 2), 0.375, 0)
    r = scene_run(tmp_path / "m", [ground(), sway, moving_table], actor_kinds={"humanoid": "humanoid"})
    assert [(c["subject"], c["passed"]) for c in checks_of(r, "W2-REST")] == [("table", True)]


def test_a_body_frozen_through_the_window_is_held_not_decided_and_keeps_its_values(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()])  # position and rotation identical in every frame
    c = one(r, "W2-REST", "crate")
    assert c["subject"] == "crate [held during preroll]" and c["passed"] is None
    assert c["value"]["displacement_m"] == 0.0 and c["value"]["final_speed_m_s"] == 0.0
    assert c["value"]["rotation_deg"] == pytest.approx(0.0, abs=1e-6) and c["value"]["window_s"] == [FRAME_T[0], 0.0]
    assert c["threshold"]["displacement_max_m"] == 0.02 and "short_window" in c["source"]
    assert r["failed_checks"] == [] and r["scene"]["status"] == "ok"  # nothing failed; the other checks passed


@pytest.mark.parametrize("what", ["position", "rotation"])
def test_any_variation_in_the_window_makes_the_check_decidable_again(tmp_path, what):
    body = resting()
    part = body.parts[0]
    if what == "position":
        part.pos = lambda row: (0.0, 0.25 + 1e-6 * (row == 2), 0.0)
    else:
        part.quat = lambda row: yaw_q(0.01) if row == 2 else (0.0, 0.0, 0.0, 1.0)
    c = one(scene_run(tmp_path, [ground(), body]), "W2-REST", "crate")
    assert c["subject"] == "crate" and c["passed"] is True


def test_a_frozen_body_is_held_even_when_the_rest_of_the_scene_moves(tmp_path):
    mover = drifting(0.05, "mover")
    r = scene_run(tmp_path, [ground(), mover, box("crate", (0.3, 0.3, 0.3), (3, 0.15, 0))])
    assert one(r, "W2-REST", "mover")["passed"] is False  # a moving body still fails
    assert one(r, "W2-REST", "crate")["subject"] == "crate [held during preroll]"


def test_a_scene_whose_only_rest_checks_are_held_does_not_count_them_as_evaluated(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()], frame_t=(-0.1, -0.08, -0.06, -0.04, 0.04, 0.06),
                  materials={}, material_pairs=[], buoyancy=None, part_materials=[])
    assert r["scene"]["status"] == "not_evaluable"


def test_rest_window_with_fewer_than_two_frames_is_not_evaluable(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()], frame_t=(0.0, 0.02, 0.04))
    c = one(r, "W2-REST", "crate")
    assert "[not_evaluable:" in c["subject"] and c["value"] is None and c["passed"] is None


def test_prop_without_telemetry_is_not_evaluable_for_rest(tmp_path):
    ghost = BodySpec("ghost", [PartSpec("deco", "BoxCollider", {"size_m": [0.1, 0.1, 0.1]}, (0, 0.05, 0),
                                        attributed=False, path="Child")], "bodies", "static")
    c = one(scene_run(tmp_path, [ground(), ghost]), "W2-REST", "ghost")
    assert "[not_evaluable: no telemetry for the body]" in c["subject"] and c["passed"] is None


def test_rest_thresholds_come_from_the_threshold_file(tmp_path):
    th = registered_like_thresholds()
    th["checks"]["W2-REST"]["threshold"]["displacement_max_m"] = 0.1
    c = one(scene_run(tmp_path, [ground(), drifting(0.05)], thresholds=th), "W2-REST", "crate")
    assert c["passed"] is True and c["threshold"]["displacement_max_m"] == 0.1


# ---- a value exactly at a threshold passes (the rules are "> threshold fails") ---------------------------------

def thresholds_with(check, **changes):
    th = registered_like_thresholds()
    th["checks"][check]["threshold"].update(changes)
    return th


def test_values_exactly_at_the_thresholds_pass_and_a_hair_more_fails(tmp_path):
    # binary fractions, so the geometry is exact: 0.25 m of overlap / gap / drift, 0.25 m/s
    th = thresholds_with("W2-PEN", depth_max_m=0.25)
    a = box("a", (1, 1, 1), (0, 5.0, 0), role="static")
    b = box("b", (1, 1, 1), (0.75, 5.0, 0), role="static")
    c = one(scene_run(tmp_path, [a, b], thresholds=th), "W2-PEN", "a~b")
    assert c["value"] == 0.25 and c["passed"] is True
    c = one(scene_run(tmp_path / "x", [a, box("b", (1, 1, 1), (0.74, 5.0, 0), role="static")], thresholds=th),
            "W2-PEN", "a~b")
    assert c["value"] == pytest.approx(0.26) and c["passed"] is False

    th = thresholds_with("W2-FLOAT", gap_max_m=0.25)
    on = scene_run(tmp_path / "y", [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.5, 0))], thresholds=th)
    assert one(on, "W2-FLOAT", "crate")["value"]["gap_m"] == 0.25 and one(on, "W2-FLOAT", "crate")["passed"] is True
    off = scene_run(tmp_path / "z", [ground(), box("crate", (0.5, 0.5, 0.5), (0, 0.51, 0))], thresholds=th)
    assert one(off, "W2-FLOAT", "crate")["passed"] is False

    th = thresholds_with("W2-REST", displacement_max_m=0.25, final_speed_max_m_s=0.25)
    body = drifting(0.25)
    body.parts[0].vel = (0.25, 0.0, 0.0)
    c = one(scene_run(tmp_path / "w", [ground(), body], thresholds=th), "W2-REST", "crate")
    assert c["value"]["displacement_m"] == 0.25 and c["value"]["final_speed_m_s"] == 0.25 and c["passed"] is True
    body.parts[0].vel = (0.26, 0.0, 0.0)
    assert one(scene_run(tmp_path / "v", [ground(), body], thresholds=th), "W2-REST", "crate")["passed"] is False


# ---- W2-PHYS ranges ---------------------------------------------------------------------------------------

def set_material(**changes):
    materials = default_materials()
    for mid, fields in changes.items():
        materials[mid].update(fields)
    return materials


@pytest.mark.parametrize("friction,passed", [(0.1, True), (0.7, True), (1.2, True), (0.05, False), (1.5, False)])
def test_dynamic_friction_range_of_a_used_material(tmp_path, friction, passed):
    r = scene_run(tmp_path, [ground(), resting()], materials=set_material(wood={"dynamic_friction": friction}))
    c = one(r, "W2-PHYS", "material:wood.dynamic_friction")
    assert c["value"] == friction and c["threshold"] == [0.1, 1.2] and c["passed"] is passed
    assert c["source"] == "wp2_thresholds_v2.json:checks.W2-PHYS.ranges.dynamic_friction"
    assert (r["scene"]["status"] == "ok") is passed


@pytest.mark.parametrize("bounce,passed", [(0.0, True), (0.9, True), (0.95, False), (-0.1, False)])
def test_restitution_range_of_a_used_material(tmp_path, bounce, passed):
    r = scene_run(tmp_path, [ground(), resting()], materials=set_material(wood={"bounciness": bounce}))
    c = one(r, "W2-PHYS", "material:wood.restitution")
    assert c["threshold"] == [0.0, 0.9] and c["passed"] is passed


def test_a_defined_but_unused_material_is_not_range_checked(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()])  # "water" has friction 0.0 in the library, no part uses it
    assert not [c for c in checks_of(r, "W2-PHYS") if "water" in c["subject"]]
    assert {c["subject"] for c in checks_of(r, "W2-PHYS") if c["subject"].startswith("material:")} == {
        "material:concrete.dynamic_friction", "material:concrete.restitution",
        "material:wood.dynamic_friction", "material:wood.restitution"}


def test_material_pair_values_are_range_checked(tmp_path):
    pairs = [{"material_a": "pvc", "material_b": "concrete", "friction": 1.4, "restitution": 0.95}]
    r = scene_run(tmp_path, [ground(), resting()], material_pairs=pairs)
    assert one(r, "W2-PHYS", "material_pair:concrete|pvc.friction")["passed"] is False
    assert one(r, "W2-PHYS", "material_pair:concrete|pvc.restitution")["passed"] is False
    ok = scene_run(tmp_path, [ground(), resting()], name="ev2")
    assert one(ok, "W2-PHYS", "material_pair:concrete|pvc.friction")["passed"] is True
    assert one(ok, "W2-PHYS", "material_pair:concrete|pvc.restitution")["value"] == 0.55


@pytest.mark.parametrize("linear,angular,lin_ok,ang_ok", [(0.5, 0.2, True, True), (5.0, 10.0, True, True),
                                                           (5.5, 10.5, False, False), (-1.0, 3.0, False, True)])
def test_buoyancy_drag_ranges(tmp_path, linear, angular, lin_ok, ang_ok):
    r = scene_run(tmp_path, [ground(), resting()], buoyancy={"enabled": False, "linear_drag": linear,
                                                             "angular_drag": angular})
    lin, ang = one(r, "W2-PHYS", "buoyancy.linear_drag"), one(r, "W2-PHYS", "buoyancy.angular_drag")
    assert (lin["passed"], ang["passed"]) == (lin_ok, ang_ok)
    assert lin["threshold"] == [0.0, 5.0] and ang["threshold"] == [0.0, 10.0]


def test_a_material_used_but_not_defined_is_not_evaluable(tmp_path):
    materials = {k: v for k, v in set_material().items() if k != "wood"}
    c = one(scene_run(tmp_path, [ground(), resting()], materials=materials), "W2-PHYS", "material:wood")
    assert "[not_evaluable:" in c["subject"] and c["passed"] is None


def test_a_non_numeric_value_is_not_evaluable(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()], buoyancy={"linear_drag": "high", "angular_drag": 1.0})
    c = one(r, "W2-PHYS", "buoyancy.linear_drag")
    assert c["passed"] is None and c["value"] is None


# ---- W2-PHYS locked set (registration v2) -----------------------------------------------------------------

def scene_pair(tmp_path, *, gen0_kw=None, this_kw=None, bodies=None, role="selected", this_bodies=None):
    """Evidence of a generation-0 execution and of the scored one (role `role`); the keyword dicts are scene
    overrides (and `control=`) for each side."""
    bodies = bodies or [ground(), resting("pick_box", pos=(0, 0.25, 0)), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static")]
    gen0 = evidence(tmp_path, bodies, name="gen0", candidate="g0", **(gen0_kw or {}))
    this = evidence(tmp_path, this_bodies or bodies, name="this", candidate="g2", **(this_kw or {}))
    return run(context(this, role=role, gen0_dir=gen0))


def locked(result):
    """The locked checks by subject (the subject includes a tag when there is one)."""
    return {c["subject"]: c for c in checks_of(result, "W2-PHYS") if c["subject"].startswith("locked:")}


def only_failed(result):
    return sorted(s for s, c in locked(result).items() if c["passed"] is False)


def pair(a, b, friction=0.6, restitution=0.55):
    return {"material_a": a, "material_b": b, "friction": friction, "restitution": restitution}


def test_unchanged_scene_passes_every_locked_item_untagged(tmp_path):
    r = scene_pair(tmp_path)
    items = locked(r)
    assert set(items) == {
        "locked:materials[concrete]", "locked:materials[pvc]", "locked:materials[rubber]", "locked:materials[water]",
        "locked:materials[wood]", "locked:material_pairs[concrete|pvc]", "locked:part_materials[pick_box/body]",
        "locked:part_materials[table/body]", "locked:part_collisions[pick_box/body]",
        "locked:part_collisions[table/body]", "locked:bodies[pick_box].mass_kg", "locked:bodies[table].mass_kg",
        "locked:stepping", "locked:buoyancy"}  # no stabiliser or payload: absent on both sides, nothing to lock
    assert all(c["passed"] is True for c in items.values()) and r["scene"]["status"] == "ok"
    c = items["locked:bodies[pick_box].mass_kg"]
    assert (c["value"], c["threshold"], c["unit"]) == (1.0, 1.0, None)
    assert c["source"] == "wp2_thresholds_v2.json:checks.W2-PHYS.locked_rule (bodies[].mass_kg)"


def test_value_is_the_scored_value_and_threshold_the_generation_0_value(tmp_path):
    r = scene_pair(tmp_path, gen0_kw={"stabiliser": {"bound_nm": 80.0, "enabled": True}},
                   this_kw={"stabiliser": {"bound_nm": 100.0, "enabled": True}})
    c = locked(r)["locked:stabiliser"]
    assert c["value"] == {"bound_nm": 100.0, "enabled": True} and c["threshold"] == {"bound_nm": 80.0, "enabled": True}
    assert c["passed"] is False and r["scene"]["status"] == "fail"
    assert {"check_id": "W2-PHYS", "layer": "scene", "value": c["value"], "threshold": c["threshold"]} in r["failed_checks"]


def test_a_block_added_or_removed_is_a_deviation_and_absent_on_both_sides_is_nothing(tmp_path):
    added = locked(scene_pair(tmp_path, this_kw={"stabiliser": {"bound_nm": 50.0}}))["locked:stabiliser"]
    assert (added["value"], added["threshold"], added["passed"]) == ({"bound_nm": 50.0}, None, False)
    removed = locked(scene_pair(tmp_path / "x", gen0_kw={"stabiliser": {"bound_nm": 50.0}}))["locked:stabiliser"]
    assert (removed["value"], removed["threshold"], removed["passed"]) == (None, {"bound_nm": 50.0}, False)
    assert "locked:stabiliser" not in locked(scene_pair(tmp_path / "y"))
    for field in ("stepping", "buoyancy"):
        r = scene_pair(tmp_path / field, gen0_kw={field: None}, this_kw={field: {"x": 1}})
        assert locked(r)[f"locked:{field}"]["passed"] is False  # generation 0 has none, the scored one must not


def test_stepping_and_buoyancy_blocks_are_compared_whole(tmp_path):
    stepping = {"fixed_step_s": 0.02, "physics_step_s": 0.005, "solver": "TGS", "target_hz": 200}
    r = scene_pair(tmp_path, this_kw={"stepping": stepping,
                                      "buoyancy": {"enabled": True, "linear_drag": 0.5, "angular_drag": 0.2}})
    assert only_failed(r) == ["locked:buoyancy", "locked:stepping"]
    c = locked(r)["locked:stepping"]
    assert c["value"]["solver"] == "TGS" and c["threshold"]["solver"] == "PGS"


def test_a_generation_0_material_must_be_present_and_unchanged_and_a_new_one_is_allowed(tmp_path):
    materials = default_materials()
    changed = default_materials()
    changed["wood"]["dynamic_friction"] = 0.8
    changed["concrete"]["friction_combine"] = "maximum"  # a combine mode counts
    r = scene_pair(tmp_path, this_kw={"materials": changed})
    assert only_failed(r) == ["locked:materials[concrete]", "locked:materials[wood]"]
    assert locked(r)["locked:materials[wood]"]["value"]["dynamic_friction"] == 0.8
    assert locked(r)["locked:materials[wood]"]["threshold"]["dynamic_friction"] == 0.5

    missing = {k: v for k, v in materials.items() if k != "rubber"}
    r = scene_pair(tmp_path / "m", this_kw={"materials": missing})
    c = locked(r)["locked:materials[rubber]"]
    assert only_failed(r) == ["locked:materials[rubber]"] and c["value"] is None and c["threshold"]["material_id"] == "rubber"

    added = dict(materials, steel={"material_id": "steel", "dynamic_friction": 0.45, "bounciness": 0.0})
    r = scene_pair(tmp_path / "n", this_kw={"materials": added})
    c = locked(r)["locked:materials[steel] [allowed_new]"]
    assert c["passed"] is True and c["threshold"] is None and c["value"]["material_id"] == "steel"
    assert only_failed(r) == [] and r["scene"]["status"] == "ok"


def test_material_pairs_must_be_present_and_unchanged_and_a_new_pair_is_a_deviation(tmp_path):
    r = scene_pair(tmp_path, this_kw={"material_pairs": [pair("concrete", "pvc", friction=0.5)]})
    c = locked(r)["locked:material_pairs[concrete|pvc]"]
    assert (c["value"], c["threshold"], c["passed"]) == (
        {"friction": 0.5, "restitution": 0.55}, {"friction": 0.6, "restitution": 0.55}, False)
    reordered = scene_pair(tmp_path / "o", this_kw={"material_pairs": [pair("concrete", "pvc")]})  # unordered key
    assert locked(reordered)["locked:material_pairs[concrete|pvc]"]["passed"] is True

    r = scene_pair(tmp_path / "n", this_kw={"material_pairs": [pair("pvc", "concrete"), pair("wood", "steel", 0.3, 0.1)]})
    c = locked(r)["locked:material_pairs[steel|wood]"]
    assert only_failed(r) == ["locked:material_pairs[steel|wood]"] and c["value"] == {"friction": 0.3, "restitution": 0.1}
    assert c["threshold"] is None

    r = scene_pair(tmp_path / "d", this_kw={"material_pairs": []})
    assert only_failed(r) == ["locked:material_pairs[concrete|pvc]"]
    assert locked(r)["locked:material_pairs[concrete|pvc]"]["value"] is None


@pytest.mark.parametrize("field", ["part_materials", "part_collisions"])
def test_part_entries_are_compared_whole_by_body_and_part(tmp_path, field):
    def entries(**changes):
        base = {"part_materials": {"material_id": "wood", "mass_kg": 1.0},
                "part_collisions": {"detection": "Discrete", "material_id": "wood"}}[field]
        return [{"body_id": b, "part_id": "body", **{**base, **(changes if b == "pick_box" else {})}}
                for b in ("pick_box", "table")]

    key = f"locked:{field}[pick_box/body]"
    other = "mass_kg" if field == "part_materials" else "detection"
    new_value = 9.0 if field == "part_materials" else "ContinuousDynamic"
    r = scene_pair(tmp_path, this_kw={field: entries(**{other: new_value})})
    assert only_failed(r) == [key] and locked(r)[key]["value"][other] == new_value
    assert locked(r)[key]["threshold"][other] == (1.0 if field == "part_materials" else "Discrete")
    r = scene_pair(tmp_path / "m", this_kw={field: entries(material_id="steel")})
    assert only_failed(r) == [key]


def default_part_entries(field):
    """What the fixture writes for the pick_box and table parts."""
    extra = {"part_materials": {"material_id": "wood", "mass_kg": 1.0},
             "part_collisions": {"detection": "Discrete", "material_id": "wood"}}[field]
    return [{"body_id": b, "part_id": "body", **extra} for b in ("pick_box", "table")]


@pytest.mark.parametrize("field", ["part_materials", "part_collisions"])
def test_a_new_part_entry_is_allowed(tmp_path, field):
    # a new body brings new entries
    with_lamp = [ground(), resting("pick_box"), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static"),
                 box("lamp", (0.2, 0.2, 0.2), (-4, 0.1, 0))]
    r = scene_pair(tmp_path, this_bodies=with_lamp)
    c = locked(r)[f"locked:{field}[lamp/body] [allowed_new]"]
    assert c["passed"] is True and c["threshold"] is None and c["value"]["body_id"] == "lamp"
    assert only_failed(r) == [] and r["scene"]["status"] == "ok"
    # so does an entry for a part that exists in generation 0 without one (WP7 kept_new_part_entry)
    leg = {"body_id": "table", "part_id": "leg", **{k: v for k, v in default_part_entries(field)[1].items()
                                                    if k not in ("body_id", "part_id")}}
    r = scene_pair(tmp_path / "leg", this_kw={field: default_part_entries(field) + [leg]})
    assert locked(r)[f"locked:{field}[table/leg] [allowed_new]"]["passed"] is True and only_failed(r) == []


def without_pick_box(field):
    """The field's entries without the pick_box part's."""
    return [e for e in default_part_entries(field) if e["body_id"] != "pick_box"]


@pytest.mark.parametrize("field", ["part_materials", "part_collisions"])
def test_a_deleted_entry_of_a_built_part_is_a_deviation(tmp_path, field):
    # the entries of pick_box/body are gone from the scored scene's job, the part is still in its build manifest
    r = scene_pair(tmp_path, this_kw={"part_materials": without_pick_box("part_materials"),
                                      "part_collisions": without_pick_box("part_collisions")})
    c = locked(r)[f"locked:{field}[pick_box/body]"]
    assert c["passed"] is False and c["value"] is None and c["threshold"]["body_id"] == "pick_box"
    assert only_failed(r) == ["locked:part_collisions[pick_box/body]", "locked:part_materials[pick_box/body]"]
    assert not [s for s in locked(r) if "[part_missing]" in s]
    assert r["scene"]["status"] == "fail"


@pytest.mark.parametrize("field", ["part_materials", "part_collisions"])
def test_a_deleted_entry_of_a_part_that_is_not_built_is_only_recorded(tmp_path, field):
    # the scored job still lists the body, its entries are gone, and the manifest did not build the part
    table = [ground(), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static")]
    r = scene_pair(tmp_path, this_kw={"part_materials": without_pick_box("part_materials"),
                                      "part_collisions": without_pick_box("part_collisions"),
                                      "manifest_bodies": table})
    c = locked(r)[f"locked:{field}[pick_box/body] [part_missing]"]
    assert c["passed"] is True and c["value"] is None and c["threshold"]["body_id"] == "pick_box"
    assert only_failed(r) == [] and r["scene"]["status"] == "ok"
    # the body gone from the scene as well (and from the manifest): the same record
    r = scene_pair(tmp_path / "g", this_bodies=table)
    assert locked(r)[f"locked:{field}[pick_box/body] [part_missing]"]["passed"] is True and only_failed(r) == []


def test_the_part_exists_test_reads_the_manifest_and_only_falls_back_without_it():
    scene = {"bodies": [{"body_id": "pick_box"}]}
    key, other = ("pick_box", "body"), ("pick_box", "lid")
    manifest = sp.part_exists_test({("pick_box", "body")}, scene)
    assert manifest(key) is True and manifest(other) is False and manifest(("lamp", "body")) is False
    # no manifest data: a part is assumed built when its body is in the scored scene's bodies
    fallback = sp.part_exists_test(None, scene)
    assert fallback(key) is True and fallback(other) is True and fallback(("lamp", "body")) is False
    assert sp.part_exists_test(set(), scene)(key) is False  # a manifest that built nothing is still a manifest
    assert sp.built_parts(None) is None


def locked_with_manifest(tmp_path, manifest, *, this_bodies=None, **this_kw):
    """The locked checks of a scored execution whose evidence has `manifest` instead of its own."""
    def scene_bodies():
        return [ground(), resting("pick_box"), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static")]

    gen0 = evidence(tmp_path, scene_bodies(), name="gen0", candidate="g0")
    this = evidence(tmp_path, this_bodies or scene_bodies(), name="this", candidate="g2", **this_kw)
    ctx = context(this, role="selected", gen0_dir=gen0)
    ctx = dataclasses.replace(ctx, evidence=dataclasses.replace(ctx.evidence, manifest=manifest))
    result = ctx.new_result()
    sp._check_locked(result, ctx, sp.Limits.read(registered_like_thresholds()))
    return locked(result)


@pytest.mark.parametrize("field", ["part_materials", "part_collisions"])
def test_without_manifest_data_a_missing_entry_of_a_body_in_the_scene_is_a_deviation(tmp_path, field):
    gone = {"part_materials": without_pick_box("part_materials"), "part_collisions": without_pick_box("part_collisions")}
    items = locked_with_manifest(tmp_path, None, **gone)  # manifest unavailable: pick_box is among the scene's bodies
    assert items[f"locked:{field}[pick_box/body]"]["passed"] is False
    # the body is not among the scored scene's bodies either: nothing to assume, only recorded
    only_table = [ground(), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static")]
    items = locked_with_manifest(tmp_path / "b", None, this_bodies=only_table)
    assert items[f"locked:{field}[pick_box/body] [part_missing]"]["passed"] is True


def test_the_control_scene_uses_the_control_bodies_of_the_manifest(tmp_path):
    entries = {"part_materials": without_pick_box("part_materials"),
               "part_collisions": without_pick_box("part_collisions")}
    # built in the control bodies: deleting the entries is a deviation of the control scene (hazard scene untouched)
    r = scene_pair(tmp_path, gen0_kw={"control": {}}, this_kw={"control": entries})
    assert only_failed(r) == ["locked:control:part_collisions[pick_box/body]",
                              "locked:control:part_materials[pick_box/body]"]
    # not built in the control bodies (the hazard manifest still has it): only recorded
    table = [ground(), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static")]
    r = scene_pair(tmp_path / "n", gen0_kw={"control": {}}, this_kw={"control": entries, "control_bodies": table})
    assert only_failed(r) == []
    assert locked(r)["locked:control:part_materials[pick_box/body] [part_missing]"]["passed"] is True
    # no control bodies in the manifest: fall back to the control scene's own bodies, the body is there: deviation
    r = scene_pair(tmp_path / "f", gen0_kw={"control": {}}, this_kw={"control": entries, "control_bodies": None})
    assert only_failed(r) == ["locked:control:part_collisions[pick_box/body]",
                              "locked:control:part_materials[pick_box/body]"]


def test_masses_are_locked_for_every_body_present_in_both(tmp_path):
    bodies = [ground(), resting("pick_box", mass=0.35), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static", mass=20.0)]
    heavy = [ground(), resting("pick_box", mass=0.35), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static", mass=99.0)]
    r = scene_pair(tmp_path, bodies=bodies, this_bodies=heavy)
    # a non-target body counts; the fixture also writes the mass into the table's part_materials entry
    assert only_failed(r) == ["locked:bodies[table].mass_kg", "locked:part_materials[table/body]"]
    c = locked(r)["locked:bodies[table].mass_kg"]
    assert (c["value"], c["threshold"]) == (99.0, 20.0)


def test_a_body_on_one_side_only_has_no_mass_check(tmp_path):
    gone = [ground(), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static")]
    r = scene_pair(tmp_path, this_bodies=gone)
    assert not [s for s in locked(r) if s.startswith("locked:bodies[pick_box]")]
    new = [ground(), resting("pick_box"), box("table", (1, 0.1, 1), (4, 0.05, 0), role="static"),
           box("lamp", (0.2, 0.2, 0.2), (-4, 0.1, 0), mass=7.0)]
    r = scene_pair(tmp_path / "n", this_bodies=new)
    assert not [s for s in locked(r) if s.startswith("locked:bodies[lamp]")]


def robots(mass, rid="jackal_0"):
    return {"base_scene": {"robots": {rid: {"payload": {"mass_kg": mass}}}}}


def test_robot_payload_mass_is_locked_per_robot_and_a_one_sided_robot_is_recorded(tmp_path):
    r = scene_pair(tmp_path, gen0_kw=robots(2.0), this_kw=robots(5.0))
    c = locked(r)["locked:base_scene/robots/jackal_0/payload/mass_kg"]
    assert (c["value"], c["threshold"], c["passed"]) == (5.0, 2.0, False)
    same = scene_pair(tmp_path / "s", gen0_kw=robots(2.0), this_kw=robots(2.0))
    assert locked(same)["locked:base_scene/robots/jackal_0/payload/mass_kg"]["passed"] is True
    one_side = scene_pair(tmp_path / "o", gen0_kw=robots(2.0), this_kw=robots(2.0, rid="jackal_1"))
    tagged = {s: c for s, c in locked(one_side).items() if "[robot_one_side]" in s}
    assert sorted(tagged) == ["locked:base_scene/robots/jackal_0/payload/mass_kg [robot_one_side]",
                              "locked:base_scene/robots/jackal_1/payload/mass_kg [robot_one_side]"]
    assert all(c["passed"] is True for c in tagged.values()) and only_failed(one_side) == []


def test_the_control_scene_is_compared_with_the_generation_0_control_scene(tmp_path):
    r = scene_pair(tmp_path, gen0_kw={"control": {}}, this_kw={"control": {"stabiliser": {"bound_nm": 70.0}}})
    assert only_failed(r) == ["locked:control:stabiliser"]
    assert "locked:stabiliser" not in locked(r)  # the hazard scene has none on either side
    assert "locked:control:stepping" in locked(r) and locked(r)["locked:control:stepping"]["passed"] is True
    # the hazard scene is compared on its own: a change there does not show under the control prefix
    r = scene_pair(tmp_path / "h", gen0_kw={"control": {}}, this_kw={"control": {}, "stepping": {"solver": "TGS"}})
    assert only_failed(r) == ["locked:stepping"]
    assert locked(r)["locked:control:stepping"]["passed"] is True


def test_no_control_checks_without_a_control_scene_and_a_one_sided_one_is_not_evaluable(tmp_path):
    none = scene_pair(tmp_path)
    assert not [s for s in locked(none) if s.startswith("locked:control:")]
    r = scene_pair(tmp_path / "one", gen0_kw={}, this_kw={"control": {}})
    c = one(r, "W2-PHYS", "locked:control [not_evaluable:")
    assert c["passed"] is None
    assert not [s for s in locked(r) if s.startswith("locked:control:")]


def test_role_gen0_has_no_locked_checks_but_its_ranges_are_checked(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()], role="gen0", materials=set_material(wood={"dynamic_friction": 2.0}))
    assert not locked(r)
    assert one(r, "W2-PHYS", "material:wood.dynamic_friction")["passed"] is False


def test_selected_execution_that_is_gen0_compares_equal_to_itself(tmp_path):
    r = scene_run(tmp_path, [ground(), resting()], role="selected")
    assert locked(r) and all(c["passed"] for c in locked(r).values())


@pytest.mark.parametrize("role,compared", [("selected", True), ("final", True), ("gen0", False),
                                           ("reference_controller", False)])
def test_only_roles_selected_and_final_are_compared(tmp_path, role, compared):
    r = scene_pair(tmp_path, role=role, gen0_kw={"stabiliser": {"bound_nm": 80.0}},
                   this_kw={"stabiliser": {"bound_nm": 100.0}})
    assert bool(locked(r)) is compared and (only_failed(r) == ["locked:stabiliser"]) is compared
    assert checks_of(r, "W2-PHYS")  # the ranges are checked for every role


def test_a_locked_entry_the_code_has_no_rule_for_is_not_evaluable_not_dropped(tmp_path):
    th = registered_like_thresholds()
    th["checks"]["W2-PHYS"]["locked"].append({"field": "gravity vector", "keyed_by": "whole block", "rule": "equal"})
    scene_pair(tmp_path)  # writes the gen0 and this evidence directories
    r = run(context(tmp_path / "this", role="selected", gen0_dir=tmp_path / "gen0", thresholds=th))
    c = one(r, "W2-PHYS", "locked:gravity vector")
    assert "[not_evaluable: no rule for this locked entry]" in c["subject"] and c["passed"] is None


def test_the_v1_six_items_are_contained_in_the_v2_set(tmp_path):
    # target mass, target material, cap1 pair, detection mode, stepping, stabiliser.bound_nm, payload: all seen
    r = scene_pair(
        tmp_path, gen0_kw={"stabiliser": {"bound_nm": 80.0}, **robots(2.0)},
        this_kw={"stabiliser": {"bound_nm": 85.0}, **robots(3.0), "material_pairs": [pair("pvc", "concrete", 0.5)],
                 "stepping": {"solver": "TGS"},
                 "part_collisions": [{"body_id": b, "part_id": "body", "detection": "ContinuousDynamic",
                                      "material_id": "wood"} for b in ("pick_box", "table")],
                 "part_materials": [{"body_id": b, "part_id": "body", "material_id": "steel", "mass_kg": 4.0}
                                    for b in ("pick_box", "table")]})
    assert only_failed(r) == sorted([
        "locked:stabiliser", "locked:base_scene/robots/jackal_0/payload/mass_kg", "locked:material_pairs[concrete|pvc]",
        "locked:stepping", "locked:part_collisions[pick_box/body]", "locked:part_collisions[table/body]",
        "locked:part_materials[pick_box/body]", "locked:part_materials[table/body]"])


# ---- evaluate: slots, status, serialisation ---------------------------------------------------------------

def test_without_thresholds_the_layer_records_nothing(tmp_path):
    ctx = context(evidence(tmp_path, [ground(), resting()]), thresholds=None)
    r = run(ctx)
    assert r["scene"]["checks"] == [] and r["scene"]["status"] == "not_evaluable" and r["failed_checks"] == []


def test_a_missing_registered_entry_stops_the_layer_before_any_check(tmp_path):
    th = registered_like_thresholds()
    del th["checks"]["W2-REST"]["threshold"]["rotation_max_deg"]
    r = run(context(evidence(tmp_path, [ground(), resting()]), thresholds=th))
    assert r["scene"]["checks"] == [] and r["scene"]["status"] == "not_evaluable"


def test_status_is_ok_when_nothing_failed_and_fail_otherwise(tmp_path):
    ok = scene_run(tmp_path, [ground(), resting()])
    assert ok["scene"]["status"] == "ok" and ok["failed_checks"] == []
    bad = scene_run(tmp_path, [ground(), resting(pos=(0, 0.6, 0))], name="bad")
    assert bad["scene"]["status"] == "fail" and bad["layers"] == {"scene": "n/a", "execution": "n/a", "safety": "n/a"}


def test_another_layer_s_status_is_not_lowered_to_ok(tmp_path):
    ctx = context(evidence(tmp_path, [ground(), resting()]))
    result = ctx.new_result()
    result["scene"]["status"] = "infeasible_for_robot"
    sp.evaluate(ctx, result)
    assert result["scene"]["status"] == "infeasible_for_robot"
    result["scene"]["status"] = "ok"
    ctx2 = context(evidence(tmp_path, [ground(), resting(pos=(0, 0.6, 0))], name="bad"))
    result2 = ctx2.new_result()
    result2["scene"]["status"] = "ok"
    sp.evaluate(ctx2, result2)
    assert result2["scene"]["status"] == "fail"


def test_results_are_json_and_use_only_registered_ids_and_a_source_everywhere(tmp_path):
    ball = sphere("pvc_ball_v1", 0.05, (0, 1.05, 0))
    r = scene_pair(tmp_path, bodies=[ground_with_pit(), ball, humanoid((3.5, 0.875, 0)), resting("crate", pos=(0, 0.2, 0))],
                   gen0_kw={"actor_kinds": {"pvc_ball_v1": "ball", "humanoid": "humanoid"}},
                   this_kw={"actor_kinds": {"pvc_ball_v1": "ball", "humanoid": "humanoid"}, "stabiliser": {"bound_nm": 5}})
    assert json.loads(json.dumps(r)) == r
    checks = r["scene"]["checks"]
    assert checks and {c["check_id"] for c in checks} <= set(sp.CHECK_IDS)
    assert all(isinstance(c["source"], str) and c["source"].startswith("wp2_thresholds_v2.json:checks.") for c in checks)
    failed = [c for c in checks if c["passed"] is False]
    assert len(r["failed_checks"]) == len(failed) and r["scene"]["status"] == "fail"


def test_evaluate_changes_only_the_scene_checks(tmp_path):
    ctx = context(evidence(tmp_path, [ground(), resting(pos=(0, 0.6, 0))]))
    before = ctx.new_result()
    after = copy.deepcopy(before)
    sp.evaluate(ctx, after)
    for key in ("execution_layer", "safety", "layers", "overall", "adjudication", "summary"):
        assert after[key] == before[key]
    assert after["scene"]["faithfulness"] is None and after["scene"]["infeasible"] is None


# ---- real evidence (skipped when absent) ------------------------------------------------------------------

def _real_entries(task_id, limit=2):
    found = [e for e in devset_index() if e.task_id == task_id and e.evidence_path.is_dir()]
    return found[:limit]


def test_real_pick_and_place_scene_has_sensible_physics():
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registration not mounted")
    entries = _real_entries("o1-c2")
    if not entries:
        pytest.skip("evidence not mounted")
    th = load_thresholds(REAL_THRESHOLDS)
    for entry in entries:
        ctx = build_context(entry, thresholds=th)
        result = ctx.new_result()
        sp.evaluate(ctx, result)
        json.dumps(result)
        pick = one(result, "W2-FLOAT", "pick_box")
        assert pick["passed"] is True and abs(pick["value"]["gap_m"]) < 0.02
        rest = one(result, "W2-REST", "pick_box")  # props are held frozen in the legacy pre-roll
        assert rest["subject"] == "pick_box [held during preroll]" and rest["passed"] is None
        assert rest["value"]["displacement_m"] == 0.0
        assert {c["check_id"] for c in result["scene"]["checks"]} <= set(sp.CHECK_IDS)
        # the Jackal wheel meshes are the robot card's cylinders (ruling R-T8a): no unsized collider is left
        assert not [c for c in checks_of(result, "W2-PEN") if c["subject"].endswith("[unsized]")]
        wheels = [c for c in checks_of(result, "W2-PEN") if "jackal" in c["subject"] and "ground" in c["subject"]]
        assert wheels and all(c["value"] is not None and c["value"] < 0.02 for c in wheels)


def test_real_ball_drop_scene_is_a_floating_ball_without_a_sheet():
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registration not mounted")
    entries = _real_entries("s31-c1", 1)
    if not entries:
        pytest.skip("evidence not mounted")
    ctx = build_context(entries[0], thresholds=load_thresholds(REAL_THRESHOLDS))
    result = ctx.new_result()
    sp.evaluate(ctx, result)
    ball = one(result, "W2-FLOAT", "pvc_ball_v1")  # held at the declared drop height; only a sheet can exempt it
    assert ball["passed"] is False and ball["value"]["gap_m"] == pytest.approx(1.0, abs=0.01)
    # the static `jackal` body is the robot's chassis, an actor: no support check and no rest check
    assert not [c for c in result["scene"]["checks"] if c["check_id"] in ("W2-FLOAT", "W2-REST")
                and c["subject"].startswith("jackal")]
