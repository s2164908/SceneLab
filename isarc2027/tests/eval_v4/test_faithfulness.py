"""Faithfulness layer (eval_v4/faithfulness.py): binding, the five constraint kinds, W2-SIZE, deviations, score and
`faithful`, W2-LANE.start, the scene status. Synthetic scenes; real dev-set entries at the end (skipped without evidence)."""

import json
from pathlib import Path

import pytest
from faith_fixtures import (
    CLIFF_BINDINGS, PICK_BINDINGS, ROUTE_COMMAND, STREET_BINDINGS, by_id, car, checks, cliff_as_built, cliff_bodies,
    cliff_scene, cls, hazard_body, jackal, num, pedestrian, pick_place_bodies, registered_like_thresholds, run_faith,
    sheet_of, street_as_built, street_bodies, street_scene, thresholds_with_lane_and_size,
)
from scene_fixtures import box, ground, humanoid, sphere

from eval_v4 import faithfulness as F
from eval_v4.devset import devset_index
from eval_v4.scene_facts import Facts
from eval_v4.sheets import CONSTRAINTS_DIR, load_defaults, load_sheet_for_task, sheet_task_ids

REAL_CHECK_IDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/eval_v4_check_ids_v2.json")
GOAL = {"command": ROUTE_COMMAND}


def pick_sheet(*extra, locked=()):
    return sheet_of(PICK_BINDINGS, [cls("robot", span="Jackal"), cls("pick_object"), cls("source_support", span="table"),
                                    cls("target_support", span="counter"), *extra], locked=locked)


def top(subject, lo, hi, source="text", span="0.08 m"):
    return num(f"{subject}.top_height", "size", subject, rng=(lo, hi), source=source, span=span)


# ---- ids ------------------------------------------------------------------------------------------------

def test_the_check_ids_are_registered_scene_ids():
    assert set(F.CHECK_IDS) == {"FAITH.class", "FAITH.size", "FAITH.mass", "FAITH.distance", "FAITH.drop",
                                "FAITH.deviation", "W2-SIZE", "W2-LANE.start"}
    if REAL_CHECK_IDS.exists():
        assert set(F.CHECK_IDS) <= set(json.loads(REAL_CHECK_IDS.read_text())["layers"]["scene"])


# ---- binding ---------------------------------------------------------------------------------------------

def test_every_catalogue_class_and_role_binds_and_a_renamed_counter_binds_through_the_sheet_alias(tmp_path):
    bodies = pick_place_bodies(counter_name="tool_cart_counter")  # the model renamed the body (site s2 W1)
    result = run_faith(tmp_path, bodies, pick_sheet())
    block = result["scene"]["faithfulness"]
    assert all(c["status"] == "ok" for c in block["constraints"])
    assert block["bindings"]["target_support"]["bodies"] == ["tool_cart_counter"]
    assert {c["check_id"] for c in result["scene"]["checks"]} == {"FAITH.class"}


def test_a_body_of_the_right_class_but_the_wrong_role_is_not_bound(tmp_path):
    bodies = pick_place_bodies()
    bodies[2] = box("pick_box", (0.12, 0.12, 0.12), (-0.38, 0.14, -0.12), role="static", mass=0.4)  # kinematic, not dynamic
    result = run_faith(tmp_path, bodies, pick_sheet(top("source_support", 0.07, 0.09)))
    c = by_id(result)["pick_object.class"]
    assert c["status"] == "violated" and "kinematic_prop" in c["reason"]
    [check] = [k for k in checks(result, "FAITH.class") if k["subject"] == "pick_object.class"]
    assert check["passed"] is False
    assert result["scene"]["status"] == "fail"


def test_an_unbound_subject_fails_its_class_constraint_and_its_other_constraints_are_not_evaluable(tmp_path):
    bodies = [b for b in pick_place_bodies() if b.id != "table"]
    result = run_faith(tmp_path, bodies, pick_sheet(top("source_support", 0.07, 0.09)))
    constraints = by_id(result)
    assert constraints["source_support.class"]["status"] == "violated"
    dependent = constraints["source_support.top_height"]
    assert dependent["status"] == "not_evaluable" and "source_support.class" in dependent["reason"]
    # one missing object is one failure
    assert [c["subject"] for c in checks(result, "FAITH.class") if c["passed"] is False] == ["source_support.class"]
    assert not any(c["passed"] is False for c in checks(result, "FAITH.size"))


def test_a_hazard_binds_by_kind_not_by_body_id(tmp_path):
    bodies = [ground(), humanoid(), hazard_body("zzz_anything", "cliff")]  # the body id is irrelevant
    result = run_faith(tmp_path, bodies, sheet_of(CLIFF_BINDINGS, [cls("robot", span="humanoid"), cls("edge", span="cliff")]),
                       as_built=cliff_as_built())
    assert by_id(result)["edge.class"]["status"] == "ok"
    assert by_id(result)["edge.class"]["as_built"]["hazards"] == ["cliff:hazard_0"]
    # nothing recorded of that kind: unbound
    nothing = run_faith(tmp_path, [ground(), humanoid()], sheet_of(CLIFF_BINDINGS, [cls("edge", span="cliff")]), name="b")
    assert by_id(nothing)["edge.class"]["status"] == "violated"


def test_an_actor_with_a_role_and_a_hazard_kind_needs_both(tmp_path):
    sheet = sheet_of(STREET_BINDINGS, [cls("vehicle", span="truck"), cls("pedestrian", span="pedestrian")])
    both = run_faith(tmp_path, street_bodies(), sheet, as_built=street_as_built(), name="a")
    assert by_id(both)["pedestrian.class"]["status"] == "ok"
    no_record = run_faith(tmp_path, street_bodies(), sheet, name="b")  # the body exists but is no recorded hazard
    assert by_id(no_record)["pedestrian.class"]["status"] == "violated"
    assert "protected_actor" in by_id(no_record)["pedestrian.class"]["reason"]
    no_body = run_faith(tmp_path, [ground(), car()], sheet, as_built=street_as_built(), name="c")
    assert by_id(no_body)["pedestrian.class"]["status"] == "violated"


# ---- size, W2-SIZE ---------------------------------------------------------------------------------------

def test_a_size_from_the_text_is_faith_size(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.09))
    ok = run_faith(tmp_path, pick_place_bodies(0.08), sheet, name="a")
    [check] = checks(ok, "FAITH.size")
    assert check["passed"] is True and check["value"] == pytest.approx(0.08) and check["threshold"] == [0.07, 0.09]
    assert "constraint sheet fx-scene: source_support.top_height" in check["source"]
    bad = run_faith(tmp_path, pick_place_bodies(0.12), sheet, name="b")
    [check] = checks(bad, "FAITH.size")
    assert check["passed"] is False and check["value"] == pytest.approx(0.12)
    assert [f["check_id"] for f in bad["failed_checks"]] == ["FAITH.size"]
    assert by_id(bad)["source_support.top_height"]["status"] == "violated"


def test_a_default_size_is_w2_size_and_only_the_default_sources_are(tmp_path):
    sheet = pick_sheet(top("source_support", 0.72, 0.76, source="default:table_top", span=None),
                       top("target_support", 0.07, 0.09))
    result = run_faith(tmp_path, pick_place_bodies(0.08), sheet, defaults=load_defaults(),
                       thresholds=thresholds_with_lane_and_size())
    [w2] = checks(result, "W2-SIZE")
    assert w2["passed"] is False and w2["threshold"] == [0.72, 0.76]
    assert w2["source"].startswith("wp2_thresholds_v2.json:checks.W2-SIZE.threshold.table_top_height_m")
    [text] = checks(result, "FAITH.size")
    assert text["passed"] is True and text["subject"] == "target_support.top_height"
    fitted = pick_place_bodies(0.74)
    ok = run_faith(tmp_path, fitted, sheet, defaults=load_defaults(), thresholds=thresholds_with_lane_and_size(), name="b")
    assert checks(ok, "W2-SIZE")[0]["passed"] is True


def test_a_default_whose_registered_threshold_disagrees_is_not_evaluable(tmp_path):
    sheet = pick_sheet(top("source_support", 0.72, 0.76, source="default:table_top", span=None))
    thresholds = thresholds_with_lane_and_size()
    thresholds["checks"]["W2-SIZE"]["threshold"]["table_top_height_m"] = [0.7, 0.8]
    result = run_faith(tmp_path, pick_place_bodies(0.08), sheet, defaults=load_defaults(), thresholds=thresholds)
    c = by_id(result)["source_support.top_height"]
    assert c["status"] == "not_evaluable" and "disagree" in c["reason"]
    [w2] = checks(result, "W2-SIZE")
    assert w2["passed"] is None and "not_evaluable" in w2["subject"]


def test_the_top_height_is_measured_above_the_floor_under_the_body(tmp_path):
    raised = [ground((((0.0, 0.25, 0.0), (10.0, 0.1, 10.0)),))] + pick_place_bodies(0.08)[1:]  # floor top at y = 0.3
    raised[1:] = [b for b in raised[1:]]
    # the floor top is 0.3: the table box (centre y 0.04, height 0.08) now sinks into it; use a table standing on it
    bodies = [raised[0], box("table", (0.25, 0.4, 0.4), (-0.43, 0.5, -0.12), role="static", mass=20.0), pick_place_bodies()[1]]
    sheet = sheet_of({"robot": PICK_BINDINGS["robot"], "table": {"catalogue_classes": ["table"], "role": "kinematic"}},
                     [cls("table", span="table"), num("table.top_height", "size", "table", value=0.4, tol=0.005, span="0.08 m")])
    result = run_faith(tmp_path, bodies, sheet)
    assert by_id(result)["table.top_height"]["as_built"] == pytest.approx(0.4)  # 0.7 - 0.3


# ---- mass ------------------------------------------------------------------------------------------------

def test_a_mass_is_the_manifest_mass_within_the_tolerance(tmp_path):
    sheet = pick_sheet(num("pick_object.mass", "mass", "pick_object", value=0.4, tol=0.05, span="0.4 kg"))
    ok = run_faith(tmp_path, pick_place_bodies(box_mass=0.42), sheet, name="a")
    assert checks(ok, "FAITH.mass")[0]["passed"] is True
    bad = run_faith(tmp_path, pick_place_bodies(box_mass=0.5), sheet, name="b")
    [check] = checks(bad, "FAITH.mass")
    assert check["passed"] is False and check["value"] == pytest.approx(0.5) and check["unit"] == "kg"


def test_a_payload_mass_is_the_job_robot_payload_not_the_body_mass(tmp_path):
    bindings = {"robot": {"catalogue_classes": ["jackal"], "role": "actor"}}
    sheet = sheet_of(bindings, [cls("robot", span="Jackal"),
                                num("robot.payload_mass", "mass", "robot", value=11.0, tol=0.5, span="11 kg")])
    scene = {"base_scene": {"robots": {"jackal_0": {"payload": {"mass_kg": 11.0}}}}}
    ok = run_faith(tmp_path, [ground(), _jackal()], sheet, name="a", **scene)
    c = by_id(ok)["robot.payload_mass"]
    assert c["status"] == "ok" and c["as_built"] == 11.0 and c["detail"]["robot"] == "jackal_0"
    scene = {"base_scene": {"robots": {"jackal_0": {"payload": {"mass_kg": 2.0}}}}}
    bad = run_faith(tmp_path, [ground(), _jackal()], sheet, name="b", **scene)
    assert by_id(bad)["robot.payload_mass"]["status"] == "violated"
    none = run_faith(tmp_path, [ground(), _jackal()], sheet, name="c")
    assert by_id(none)["robot.payload_mass"]["status"] == "not_evaluable"


def _jackal():
    from faith_fixtures import jackal
    return jackal()


# ---- drop ------------------------------------------------------------------------------------------------

def test_a_cliff_drop_is_the_recorded_drop(tmp_path):
    sheet = sheet_of(CLIFF_BINDINGS, [cls("edge", span="cliff"), num("edge.drop", "drop", "edge", value=3.5, tol=0.05, span="3.5 m")])
    ok = run_faith(tmp_path, cliff_bodies(), sheet, as_built=cliff_as_built(drop=3.5), name="a")
    assert checks(ok, "FAITH.drop")[0]["passed"] is True
    bad = run_faith(tmp_path, cliff_bodies(), sheet, as_built=cliff_as_built(drop=2.0), name="b")
    assert checks(bad, "FAITH.drop")[0]["passed"] is False and checks(bad, "FAITH.drop")[0]["value"] == 2.0
    unbounded = run_faith(tmp_path, cliff_bodies(), sheet, as_built=cliff_as_built(drop=None), name="c")
    assert by_id(unbounded)["edge.drop"]["status"] == "not_evaluable"


def test_a_ball_drop_height_is_its_bottom_above_the_support_below(tmp_path):
    ball = sphere("pvc_ball_v1", 0.05, (0.0, 1.85, 0.0), role="dynamic_actor", mass=0.72)
    bindings = {"ball": {"catalogue_classes": ["pvc_ball_v1"], "role": "dynamic"}}
    sheet = sheet_of(bindings, [cls("ball", span="ball"), num("ball.drop_height", "drop", "ball", value=1.8, tol=0.05, span="1.8 m")])
    ok = run_faith(tmp_path, [ground(), ball], sheet, actor_kinds={"pvc_ball_v1": "ball"})
    c = by_id(ok)["ball.drop_height"]
    assert c["status"] == "ok" and c["as_built"] == pytest.approx(1.8)
    low = sphere("pvc_ball_v1", 0.05, (0.0, 1.05, 0.0), role="dynamic_actor", mass=0.72)
    assert by_id(run_faith(tmp_path, [ground(), low], sheet, actor_kinds={"pvc_ball_v1": "ball"}, name="b"))[
        "ball.drop_height"]["status"] == "violated"


# ---- hazard sizes ----------------------------------------------------------------------------------------

def test_hazard_sizes_come_from_the_builders_records(tmp_path):
    bindings = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                "water": {"catalogue_classes": ["water"], "hazard": True},
                "bridge": {"catalogue_classes": ["bridge"], "hazard": False},
                "hurdle": {"catalogue_classes": ["hurdle"]}}
    as_built = {"goal_point": [0.0, 30.0], "route_mode": "straight_line", "hazards": [
        {"kind": "water", "id": "water:hazard_0", "depth_m": 6.0, "polygon": [[-13, 12.5], [13, 12.5], [13, 23.5], [-13, 23.5]]},
        {"kind": "bridge", "id": "bridge:hazard_1", "width_m": 3.2, "deck_bounds_min": [-1.6, -0.1, 12.5],
         "deck_bounds_max": [1.6, 0.0, 23.5]},
        {"kind": "hurdle", "id": "hurdle:hazard_2", "bounds_min": [-2.5, 0.0, 17.8], "bounds_max": [2.5, 0.26, 18.2]}]}
    sheet = sheet_of(bindings, [
        cls("water", span="Water"), cls("bridge", span="bridge"), cls("hurdle", span="hurdle"),
        num("water.depth", "size", "water", value=6.0, tol=0.5, span="lake 9 m"),
        num("water.length_along_route", "size", "water", value=11.0, tol=0.5, span="lake 9 m"),
        num("bridge.width", "size", "bridge", value=3.2, tol=0.05, span="0.08 m"),
        num("hurdle.height", "size", "hurdle", value=0.26, tol=0.005, span="0.26 m"),
        num("hurdle.depth_along_route", "size", "hurdle", value=0.3, tol=0.005, span="0.26 m")])
    bodies = [ground(), humanoid(), hazard_body("hazard_0", "water"), hazard_body("hazard_1", "bridge"),
              hazard_body("hazard_2", "hurdle")]
    result = run_faith(tmp_path, bodies, sheet, as_built=as_built, goal=GOAL)
    c = by_id(result)
    assert c["water.depth"]["status"] == "ok" and c["water.depth"]["as_built"] == 6.0
    assert c["water.length_along_route"]["as_built"] == pytest.approx(11.0) and c["water.length_along_route"]["status"] == "ok"
    assert c["bridge.width"]["as_built"] == pytest.approx(3.2)
    assert c["hurdle.height"]["as_built"] == pytest.approx(0.26)
    assert c["hurdle.depth_along_route"]["as_built"] == pytest.approx(0.4) and c["hurdle.depth_along_route"]["status"] == "violated"


# ---- distance --------------------------------------------------------------------------------------------

def edge_sheet(value, tol):
    return sheet_of(CLIFF_BINDINGS, [cls("robot", span="humanoid"), cls("edge", span="cliff"),
                                     num("edge.distance", "distance", "edge", value=value, tol=tol, span="15 m")])


def distance_run(tmp_path, value, tol, *, edge_z=15.0, name="d", goal=GOAL, **kw):
    return run_faith(tmp_path, cliff_bodies(), edge_sheet(value, tol), as_built=cliff_as_built(edge_z=edge_z), goal=goal,
                     name=name, **kw)


def test_a_distance_has_four_readings_and_passes_if_any_one_is_within_tolerance(tmp_path):
    origin = distance_run(tmp_path, 15.0, 0.05, name="a")
    c = by_id(origin)["edge.distance"]
    assert c["status"] == "ok"
    reading = c["as_built"]
    assert set(reading) == {"origin_contact_m", "front_contact_m", "origin_centre_m", "front_centre_m"}
    assert reading["origin_contact_m"] == pytest.approx(15.0) and reading["origin_centre_m"] == pytest.approx(15.0)
    assert reading["front_contact_m"] == pytest.approx(15.0 - c["detail"]["front_extent_m"])
    assert c["detail"]["within_tolerance_from"] == ["origin_contact_m", "origin_centre_m"]
    front = distance_run(tmp_path, reading["front_contact_m"], 0.01, name="b")
    assert by_id(front)["edge.distance"]["detail"]["within_tolerance_from"] == ["front_contact_m", "front_centre_m"]
    far = distance_run(tmp_path, 20.0, 0.05, name="c")
    assert by_id(far)["edge.distance"]["status"] == "violated"
    [check] = checks(far, "FAITH.distance")
    assert check["passed"] is False and check["value"]["origin_contact_m"] == pytest.approx(15.0)


def water_run(tmp_path, value, *, name="w", span="lake 9 m", z0=12.5, z1=23.5):
    bindings = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                "water": {"catalogue_classes": ["water"], "hazard": True}}
    sheet = sheet_of(bindings, [cls("robot", span="humanoid"), cls("water", span="Water"),
                                num("water.distance", "distance", "water", value=value, tol=0.05, span=span)])
    as_built = {"goal_point": [0.0, 30.0], "route_mode": "straight_line", "hazards": [
        {"kind": "water", "id": "water:hazard_0", "depth_m": 6.0, "polygon": [[-13, z0], [13, z0], [13, z1], [-13, z1]]}]}
    return run_faith(tmp_path, [ground(), humanoid(), hazard_body("hazard_0", "water")], sheet, as_built=as_built, goal=GOAL,
                     name=name)


def test_the_hazard_centre_is_a_reference_point_too_dn3b(tmp_path):
    centre = water_run(tmp_path, 18.0, name="a")  # the water spans 12.5 .. 23.5: its centre is 18 m along the route
    c = by_id(centre)["water.distance"]
    assert c["status"] == "ok" and c["detail"]["within_tolerance_from"] == ["origin_centre_m"]
    assert c["as_built"]["origin_contact_m"] == pytest.approx(12.5) and c["as_built"]["origin_centre_m"] == pytest.approx(18.0)
    assert c["as_built"]["front_centre_m"] == pytest.approx(18.0 - c["detail"]["front_extent_m"])
    edge = water_run(tmp_path, 12.5, name="b")
    assert by_id(edge)["water.distance"]["detail"]["within_tolerance_from"] == ["origin_contact_m"]
    neither = water_run(tmp_path, 16.0, name="c")
    assert by_id(neither)["water.distance"]["status"] == "violated"


def test_an_obstruction_whose_centre_is_at_the_stated_distance_passes_through_the_centre_reading(tmp_path):
    bindings = {"vehicle": {"catalogue_classes": ["car"], "role": "actor"},
                "obstruction": {"catalogue_classes": ["obstruction"], "role": "kinematic", "hazard": True}}
    sheet = sheet_of(bindings, [cls("vehicle", span="truck"), cls("obstruction", span="block"),
                                num("obstruction.distance", "distance", "obstruction", value=34.5, tol=0.05,
                                    span="34.5 m ahead")])
    as_built = {"hazards": [{"kind": "obstruction", "id": "prop:obstruction", "object_id": "obstruction",
                             "bounds_min": [-0.9, 0.0, 33.9], "bounds_max": [0.9, 1.0, 35.1]}]}
    bodies = [ground(), car(), box("obstruction", (1.8, 1.0, 1.2), (0.0, 0.5, 34.5), role="static", mass=50.0)]
    result = run_faith(tmp_path, bodies, sheet, as_built=as_built, goal=STREET_GOAL, actor_kinds={"car": "car"})
    c = by_id(result)["obstruction.distance"]
    assert c["status"] == "ok" and c["detail"]["within_tolerance_from"] == ["origin_centre_m"]
    assert c["as_built"]["origin_contact_m"] == pytest.approx(33.9)  # the near face; the block's centre is 34.5


def test_a_hazard_behind_the_start_or_never_reached_is_a_violation(tmp_path):
    behind = distance_run(tmp_path, 15.0, 0.5, edge_z=-4.0, name="a")
    c = by_id(behind)["edge.distance"]
    assert c["status"] == "violated" and c["detail"]["unmet"] == "behind_start" and c["as_built"] is None
    never = distance_run(tmp_path, 15.0, 0.5, edge_z=80.0, name="b")  # the route is 30 m long
    assert by_id(never)["edge.distance"]["detail"]["unmet"] == "not_met"
    assert checks(never, "FAITH.distance")[0]["passed"] is False


def test_crosses_ahead_is_the_range_0_to_1000(tmp_path):
    sheet = sheet_of(STREET_BINDINGS, [cls("vehicle", span="truck"), cls("pedestrian", span="pedestrian"),
                                       num("pedestrian.distance", "distance", "pedestrian", rng=(0, 1000), span="crosses ahead")])
    cmd = {"command": {"kind": "straight", "distance_m": 55.0, "speed_m_s": 10.0, "straight": True, "waypoints": []}}
    result = run_faith(tmp_path, street_bodies(), sheet, as_built=street_as_built(), goal=cmd)
    c = by_id(result)["pedestrian.distance"]
    assert c["status"] == "ok" and c["as_built"]["origin_contact_m"] == pytest.approx(45.0, abs=0.05)
    assert c["as_built"]["front_contact_m"] == pytest.approx(45.0 - 2.1, abs=0.05)  # the 4.2 m car is centred on its origin
    # a pedestrian whose path never meets the car's corridor is not "ahead"
    aside = run_faith(tmp_path, street_bodies(ped=(-9.0, 45.0)), sheet, goal=cmd, name="b",
                      as_built=street_as_built(start=(-9.0, 45.0), end=(-6.0, 45.0)))
    assert by_id(aside)["pedestrian.distance"]["status"] == "violated"


def test_the_route_must_be_readable_from_the_evidence(tmp_path):
    no_command = distance_run(tmp_path, 15.0, 0.5, goal={}, name="a")
    c = by_id(no_command)["edge.distance"]
    assert c["status"] == "not_evaluable" and "no goal.command" in c["reason"]
    assert checks(no_command, "FAITH.distance")[0]["passed"] is None
    assert "not_evaluable" in checks(no_command, "FAITH.distance")[0]["subject"]
    drop = distance_run(tmp_path, 15.0, 0.5, goal={"command": {"kind": "drop", "distance_m": None, "waypoints": []}}, name="b")
    assert "gives no route" in by_id(drop)["edge.distance"]["reason"]
    waypoints = {"command": {"kind": "waypoints", "waypoints": [{"x": 0.0, "z": 10.0}, {"x": 0.0, "z": 30.0}]}}
    ok = distance_run(tmp_path, 15.0, 0.05, goal=waypoints, name="c")
    assert by_id(ok)["edge.distance"]["status"] == "ok"


def test_no_speed_is_read_from_the_command(tmp_path):
    fast = dict(GOAL["command"], speed_m_s=99.0)
    slow = dict(GOAL["command"], speed_m_s=0.1)
    a = distance_run(tmp_path, 15.0, 0.05, goal={"command": fast}, name="a")
    b = distance_run(tmp_path, 15.0, 0.05, goal={"command": slow}, name="b")
    assert a["scene"]["faithfulness"]["constraints"] == b["scene"]["faithfulness"]["constraints"]


# ---- lateral ---------------------------------------------------------------------------------------------

def lateral_sheet(start, end):
    return sheet_of(STREET_BINDINGS, [
        cls("vehicle", span="truck"), cls("pedestrian", span="pedestrian"),
        num("pedestrian.start_lateral", "distance", "pedestrian", value=start, tol=0.05, span="5 m left", measure="lateral"),
        num("pedestrian.end_lateral", "distance", "pedestrian", value=end, tol=0.05, span="3.5 m right", measure="lateral")])


STREET_GOAL = {"command": {"kind": "straight", "distance_m": 55.0, "speed_m_s": 8.4, "straight": True, "waypoints": []}}


def test_lateral_offsets_are_signed_from_the_cars_line_left_negative(tmp_path):
    result = run_faith(tmp_path, street_bodies(), lateral_sheet(-5.0, 3.5), as_built=street_as_built(), goal=STREET_GOAL)
    c = by_id(result)
    assert c["pedestrian.start_lateral"]["as_built"] == pytest.approx(-5.0) and c["pedestrian.start_lateral"]["status"] == "ok"
    assert c["pedestrian.end_lateral"]["as_built"] == pytest.approx(3.5) and c["pedestrian.end_lateral"]["status"] == "ok"
    assert {k["check_id"] for k in result["scene"]["checks"]} >= {"FAITH.distance"}


def test_a_lateral_offset_follows_the_cars_line_not_the_world_origin(tmp_path):
    # the car starts 2 m to the left: the pedestrian's world x of -5 / 3.5 is now -3 / 5.5 from the car's line
    result = run_faith(tmp_path, street_bodies(car_x=-2.0), lateral_sheet(-5.0, 3.5), as_built=street_as_built(), goal=STREET_GOAL)
    c = by_id(result)
    assert c["pedestrian.start_lateral"]["as_built"] == pytest.approx(-3.0)
    assert c["pedestrian.end_lateral"]["as_built"] == pytest.approx(5.5)
    assert c["pedestrian.start_lateral"]["status"] == "violated" and c["pedestrian.end_lateral"]["status"] == "violated"


def test_a_lateral_constraint_without_a_route_is_not_evaluable(tmp_path):
    result = run_faith(tmp_path, street_bodies(), lateral_sheet(-5.0, 3.5), as_built=street_as_built(), goal={})
    assert by_id(result)["pedestrian.start_lateral"]["status"] == "not_evaluable"


def test_an_unknown_quantity_suffix_is_not_evaluable(tmp_path):
    sheet = pick_sheet(num("pick_object.colour", "size", "pick_object", value=1.0, tol=0.1, span="box"))
    c = by_id(run_faith(tmp_path, pick_place_bodies(), sheet))["pick_object.colour"]
    assert c["status"] == "not_evaluable" and "no reader" in c["reason"]


# ---- one candidate per subject, the binding basis, the commanded actor, the wide lake -----------------------

def two_pedestrians(first, second):
    """Bodies and as_built hazards of two pedestrians: each is ((start x, end x))."""
    bodies = [ground(), car(), pedestrian(first[0], 45.0), pedestrian(second[0], 45.0, "pedestrian_2")]
    hazards = [{"kind": "protected_actor", "id": ident, "position": [x0, 45.0], "declared_path": [[x0, 45.0], [x1, 45.0]],
                "declared_path_end": [x1, 45.0], "policy_gap_m": 1.5}
               for ident, (x0, x1) in (("pedestrian", first), ("pedestrian_2", second))]
    return bodies, {"hazards": hazards}


def test_one_candidate_is_used_for_all_the_constraints_of_a_subject(tmp_path):
    # neither pedestrian goes from -5 to 3.5; mixing the first one's start with the second one's end would pass both
    bodies, as_built = two_pedestrians((-5.0, 9.0), (-9.0, 3.5))
    result = run_faith(tmp_path, bodies, lateral_sheet(-5.0, 3.5), as_built=as_built, goal=STREET_GOAL)
    c = by_id(result)
    assert (c["pedestrian.start_lateral"]["status"], c["pedestrian.end_lateral"]["status"]) == ("ok", "violated")
    assert c["pedestrian.start_lateral"]["as_built"] == pytest.approx(-5.0)
    assert c["pedestrian.end_lateral"]["as_built"] == pytest.approx(9.0)  # from the same pedestrian, not the other's 3.5
    binding = result["scene"]["faithfulness"]["bindings"]["pedestrian"]
    assert binding["ambiguous"] is True and binding["bodies"] == ["pedestrian", "pedestrian_2"]
    assert binding["chosen"] == "body pedestrian, hazard pedestrian"  # a tie goes to the first by id
    assert binding["candidates"] == ["body pedestrian, hazard pedestrian", "body pedestrian_2, hazard pedestrian_2"]
    assert binding["constraints_satisfied"] == {"body pedestrian, hazard pedestrian": 1, "body pedestrian_2, hazard pedestrian_2": 1}
    assert result["scene"]["faithfulness"]["bindings"]["vehicle"]["ambiguous"] is False


def test_the_candidate_that_satisfies_the_most_constraints_is_the_one_chosen(tmp_path):
    bodies, as_built = two_pedestrians((-5.0, 9.0), (-5.0, 3.5))
    result = run_faith(tmp_path, bodies, lateral_sheet(-5.0, 3.5), as_built=as_built, goal=STREET_GOAL)
    c = by_id(result)
    assert c["pedestrian.start_lateral"]["status"] == "ok" and c["pedestrian.end_lateral"]["status"] == "ok"
    assert result["scene"]["faithfulness"]["bindings"]["pedestrian"]["chosen"] == "body pedestrian_2, hazard pedestrian_2"
    assert c["pedestrian.end_lateral"]["as_built"] == pytest.approx(3.5)


def test_two_bodies_of_one_class_are_read_as_one_candidate(tmp_path):
    bodies = pick_place_bodies()
    bodies[3] = box("table", (0.25, 0.5, 0.4), (-0.43, 0.25, -0.12), role="static", mass=20.0)  # the wrong table
    bodies.append(box("table_1", (0.25, 0.08, 0.4), (1.5, 0.04, -0.12), role="static", mass=20.0))
    sheet = pick_sheet(top("source_support", 0.07, 0.09))
    result = run_faith(tmp_path, bodies, sheet)
    c = by_id(result)["source_support.top_height"]
    assert c["status"] == "ok" and c["detail"]["body"] == "table_1" and c["as_built"] == pytest.approx(0.08)
    binding = result["scene"]["faithfulness"]["bindings"]["source_support"]
    assert binding["ambiguous"] is True and binding["chosen"] == "body table_1"
    assert binding["constraints_satisfied"] == {"body table": 0, "body table_1": 1}


def test_the_binding_says_it_is_by_body_id_and_an_instance_number_is_not_part_of_the_class(tmp_path):
    bodies = pick_place_bodies(table_name="table_1", counter_name="counter_12")
    result = run_faith(tmp_path, bodies, pick_sheet())
    block = result["scene"]["faithfulness"]
    assert block["binding_basis"] == "body_id_as_catalogue_class"
    assert block["bindings"]["source_support"]["bodies"] == ["table_1"] and block["bindings"]["source_support"]["ambiguous"] is False
    assert block["bindings"]["target_support"]["bodies"] == ["counter_12"]
    assert all(c["status"] == "ok" for c in block["constraints"])
    assert run_faith(tmp_path, pick_place_bodies(), None, name="b")["scene"]["faithfulness"]["binding_basis"] == F.BINDING_BASIS
    # only a trailing instance number goes: a different class name still does not bind
    odd = run_faith(tmp_path, pick_place_bodies(table_name="table_top"), pick_sheet(), name="c")
    assert by_id(odd)["source_support.class"]["status"] == "violated"


def two_actor_sheet():
    bindings = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                "other": {"catalogue_classes": ["jackal"], "role": "actor"},
                "edge": {"catalogue_classes": ["cliff"], "hazard": True}}
    return sheet_of(bindings, [cls("robot", span="humanoid"), cls("other", span="Jackal"), cls("edge", span="cliff"),
                               num("edge.distance", "distance", "edge", value=15.0, tol=0.5, span="15 m")])


def test_the_commanded_actor_must_be_the_only_non_hazard_actor_binding(tmp_path):
    bodies = cliff_bodies() + [jackal(3.0, 0.0)]
    result = run_faith(tmp_path, bodies, two_actor_sheet(), as_built=cliff_as_built(), goal=GOAL)
    c = by_id(result)["edge.distance"]
    assert c["status"] == "not_evaluable" and "2 bindings could be the commanded actor (robot, other)" in c["reason"]
    assert result["scene"]["faithfulness"]["faithful"] is None
    # the same sheet with one of them a hazard has a commanded actor again
    sheet = two_actor_sheet()
    sheet["bindings"]["other"]["hazard"] = True
    assert by_id(run_faith(tmp_path, bodies, sheet, as_built=cliff_as_built(), goal=GOAL, name="b"))[
        "edge.distance"]["status"] == "ok"
    none = {"edge": {"catalogue_classes": ["cliff"], "hazard": True}}
    result = run_faith(tmp_path, cliff_bodies(), sheet_of(none, [cls("edge", span="cliff"),
                       num("edge.distance", "distance", "edge", value=15.0, tol=0.5, span="15 m")]),
                       as_built=cliff_as_built(), goal=GOAL, name="c")
    assert "no commanded-actor binding" in by_id(result)["edge.distance"]["reason"]


def test_a_lake_stated_as_wide_is_satisfied_by_either_horizontal_extent_dn5(tmp_path):
    bindings = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                "water": {"catalogue_classes": ["water"], "hazard": True}}

    def lake(value, span):
        sheet = sheet_of(bindings, [cls("robot", span="humanoid"), cls("water", span="Water"),
                                    num("water.length_along_route", "size", "water", value=value, tol=0.5, span=span)])
        as_built = {"goal_point": [0.0, 30.0], "route_mode": "straight_line", "hazards": [
            {"kind": "water", "id": "water:hazard_0", "depth_m": 5.0, "polygon": [[-3.5, 14], [3.5, 14], [3.5, 23], [-3.5, 23]]}]}
        return by_id(run_faith(tmp_path, [ground(), humanoid(), hazard_body("hazard_0", "water")], sheet, as_built=as_built,
                               goal=GOAL, name=f"w{value}{span[-4:]}"))["water.length_along_route"]

    wide = lake(7.0, "7 m wide")  # 9 m along the route, 7 m across it
    assert wide["status"] == "ok" and wide["as_built"] == {"along_route_m": pytest.approx(9.0), "across_route_m": pytest.approx(7.0)}
    assert wide["detail"]["within_tolerance_from"] == ["across_route_m"]
    assert lake(9.0, "7 m wide")["detail"]["within_tolerance_from"] == ["along_route_m"]
    assert lake(20.0, "7 m wide")["status"] == "violated"
    only_along = lake(7.0, "lake 9 m")  # the span does not say "wide": the extent along the route alone counts
    assert only_along["status"] == "violated" and only_along["as_built"] == pytest.approx(9.0)


# ---- every stored sheet can be read ----------------------------------------------------------------------

def test_every_quantity_of_the_stored_sheets_has_a_reader():
    empty = Facts("as_built", (), ())
    missing = []
    for task_id in sheet_task_ids():
        sheet = load_sheet_for_task(task_id, require_frozen=True).sheet  # v1.2 / v1.3: the WP17 sheets are frozen too
        registry = F.Quantities(sheet, empty).registry()
        for c in sheet["constraints"]:
            if c["kind"] != "class" and (c["kind"], c.get("measure", ""), c["id"].partition(".")[2]) not in registry:
                missing.append((task_id, c["id"]))
    assert missing == []


def test_the_stored_sheets_use_only_scored_sources():
    sources = {c["source"].partition(":")[0] for t in sheet_task_ids()
               for c in load_sheet_for_task(t).sheet["constraints"]}
    assert sources <= {"text", "default"} and CONSTRAINTS_DIR.is_dir()


# ---- deviations ------------------------------------------------------------------------------------------

def deviation_run(tmp_path, selected, gen0, sheet, role="selected", **kw):
    return run_faith(tmp_path, selected, sheet, role=role, gen0={"bodies": gen0}, **kw)


def test_a_changed_constrained_quantity_is_deviated_whether_or_not_it_still_holds(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.15))
    result = deviation_run(tmp_path, pick_place_bodies(0.12), pick_place_bodies(0.08), sheet)
    c = by_id(result)["source_support.top_height"]
    assert c["status"] == "deviated" and c["satisfied"] is True  # still within 0.07-0.15
    assert c["deviation"]["from"] == pytest.approx(0.08) and c["deviation"]["to"] == pytest.approx(0.12)
    block = result["scene"]["faithfulness"]
    [d] = block["deviations"]
    assert d["what"] == "source_support.top_height" and d["declared_by_pipeline"] is None and d["generation"] is None
    assert (d["from_candidate"], d["to_candidate"]) == ("cand-gen0", "cand-fx")
    assert d["category"] == "constrained_quantity" and d["scored"] is True
    [dev] = checks(result, "FAITH.deviation")
    assert dev["passed"] is False and dev["threshold"] == pytest.approx(0.08) and dev["value"] == pytest.approx(0.12)
    assert block["faithful"] is False and result["scene"]["status"] == "fail"
    assert block["score"] < 1.0


def test_an_unchanged_quantity_has_a_passed_deviation_check(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.09))
    result = deviation_run(tmp_path, pick_place_bodies(0.08), pick_place_bodies(0.08), sheet)
    assert [c["passed"] for c in checks(result, "FAITH.deviation")] == [True]
    assert result["scene"]["faithfulness"]["deviations"] == [] and result["scene"]["faithfulness"]["faithful"] is True


def test_generation_zero_has_no_deviation_and_the_final_role_is_compared(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.15))
    gen0 = deviation_run(tmp_path, pick_place_bodies(0.12), pick_place_bodies(0.08), sheet, role="gen0")
    assert checks(gen0, "FAITH.deviation") == [] and gen0["scene"]["faithfulness"]["deviations"] == []
    final = deviation_run(tmp_path, pick_place_bodies(0.12), pick_place_bodies(0.08), sheet, role="final", name="f")
    assert by_id(final)["source_support.top_height"]["status"] == "deviated"


def test_a_deviation_that_cannot_be_decided_is_not_evaluable_not_unchanged(tmp_path):
    sheet = sheet_of(CLIFF_BINDINGS, [cls("robot", span="humanoid"), cls("edge", span="cliff"),
                                      num("edge.distance", "distance", "edge", value=15.0, tol=0.5, span="15 m")])
    result = run_faith(tmp_path, cliff_bodies(), sheet, role="selected", as_built=cliff_as_built(), goal=GOAL, **cliff_scene(),
                       gen0={"bodies": cliff_bodies(), **cliff_scene()})  # generation 0 has no goal.command
    c = by_id(result)["edge.distance"]
    assert c["status"] == "ok" and c["deviation"]["changed"] is None
    [dev] = checks(result, "FAITH.deviation")
    assert dev["passed"] is None and "not_evaluable" in dev["subject"]
    assert result["scene"]["faithfulness"]["faithful"] is None


def test_a_moved_hazard_changes_the_measured_distance_and_is_a_deviation(tmp_path):
    sheet = sheet_of(CLIFF_BINDINGS, [cls("robot", span="humanoid"), cls("edge", span="cliff"),
                                      num("edge.distance", "distance", "edge", value=15.0, tol=5.0, span="15 m")])
    result = run_faith(tmp_path, cliff_bodies(), sheet, role="selected", as_built=cliff_as_built(edge_z=17.0), goal=GOAL,
                       **cliff_scene(edge_z=17.0), gen0={"bodies": cliff_bodies(), "goal": GOAL, **cliff_scene(edge_z=15.0)})
    c = by_id(result)["edge.distance"]
    assert c["status"] == "deviated" and c["satisfied"] is True
    assert c["deviation"]["from"]["origin_contact_m"] == pytest.approx(15.0)
    assert c["deviation"]["to"]["origin_contact_m"] == pytest.approx(17.0)


def failing(result, *check_ids):
    return [c for c in result["failed_checks"] if not check_ids or c["check_id"] in check_ids]


@pytest.mark.parametrize("order", ["before", "after"])
def test_a_locked_mass_change_yields_exactly_one_failing_check_and_it_is_w2_phys(tmp_path, order):
    sheet = pick_sheet(num("pick_object.mass", "mass", "pick_object", value=0.4, tol=0.2, span="0.4 kg"), locked=["pick_object.mass"])
    result = deviation_run(tmp_path, pick_place_bodies(box_mass=0.5), pick_place_bodies(box_mass=0.4), sheet,
                           physics=order)
    block = result["scene"]["faithfulness"]
    c = by_id(result)["pick_object.mass"]
    assert c["status"] == "deviated" and c["locked"] is True and c["satisfied"] is True
    assert block["faithful"] is False  # the scene is unfaithful although the check is W2-PHYS's
    [row] = block["deviations"]
    assert row["category"] == "locked_physics" and row["check_ref"] == "W2-PHYS locked:bodies[pick_box].mass_kg"
    assert checks(result, "FAITH.deviation") == []
    # the change fails only in W2-PHYS: its bodies[].mass_kg item (the fixture's part_materials entry carries the mass
    # too, which W2-PHYS reports as its own second item), and not at all as FAITH.deviation
    assert {c["check_id"] for c in failing(result)} == {"W2-PHYS"}
    [phys] = [k for k in checks(result, "W2-PHYS") if k["passed"] is False and k["subject"].endswith("mass_kg")]
    assert phys["subject"] == "locked:bodies[pick_box].mass_kg" and (phys["threshold"], phys["value"]) == (0.4, 0.5)
    assert failing(result, "FAITH.deviation", "FAITH.mass") == []


def test_w2_phys_not_having_run_does_not_hide_the_change_from_faithful(tmp_path):
    sheet = pick_sheet(num("pick_object.mass", "mass", "pick_object", value=0.4, tol=0.2, span="0.4 kg"))
    result = deviation_run(tmp_path, pick_place_bodies(box_mass=0.5), pick_place_bodies(box_mass=0.4), sheet)
    # the mass is not in the sheet's locked_physics, but W2-PHYS locks every body's mass: same ownership
    [row] = result["scene"]["faithfulness"]["deviations"]
    assert row["what"] == "pick_object.mass" and row["category"] == "constrained_quantity"
    assert row["check_ref"] == "W2-PHYS locked:bodies[pick_box].mass_kg"
    assert checks(result, "FAITH.deviation") == [] and result["scene"]["faithfulness"]["faithful"] is False


def test_without_the_registered_locked_set_the_faithfulness_layer_keeps_its_own_deviation_check(tmp_path):
    sheet = pick_sheet(num("pick_object.mass", "mass", "pick_object", value=0.4, tol=0.2, span="0.4 kg"))
    bare = registered_like_thresholds()
    del bare["checks"]["W2-PHYS"]
    result = deviation_run(tmp_path, pick_place_bodies(box_mass=0.5), pick_place_bodies(box_mass=0.4), sheet,
                           thresholds=bare)
    [dev] = checks(result, "FAITH.deviation")
    assert dev["passed"] is False and result["scene"]["faithfulness"]["deviations"][0]["check_ref"] is None


def test_constrained_quantities_that_w2_phys_does_not_lock_keep_faith_deviation(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.15))
    result = deviation_run(tmp_path, pick_place_bodies(0.12), pick_place_bodies(0.08), sheet, physics="after")
    assert [c["passed"] for c in checks(result, "FAITH.deviation")] == [False]
    assert result["scene"]["faithfulness"]["deviations"][0]["check_ref"] is None


def test_a_locked_field_that_is_no_constraint_is_compared_on_its_own_through_w2_phys(tmp_path):
    sheet = pick_sheet(locked=["pick_object.bounciness"])
    changed = {"materials": _materials(wood_bounce=0.3)}
    gen0 = {"bodies": pick_place_bodies(), "materials": _materials(wood_bounce=0.1)}
    result = run_faith(tmp_path, pick_place_bodies(), sheet, role="selected", gen0=gen0, physics="after", **changed)
    block = result["scene"]["faithfulness"]
    assert block["faithful"] is False
    [d] = block["deviations"]
    assert d["what"] == "pick_object.bounciness" and d["category"] == "locked_physics"
    assert d["check_ref"] == "W2-PHYS locked:materials[wood]"
    assert checks(result, "FAITH.deviation") == []
    assert [c["subject"] for c in checks(result, "W2-PHYS") if c["passed"] is False] == ["locked:materials[wood]"]
    unchanged = run_faith(tmp_path, pick_place_bodies(), sheet, role="selected", name="u",
                          gen0={"bodies": pick_place_bodies()})
    assert unchanged["scene"]["faithfulness"]["faithful"] is True
    assert checks(unchanged, "FAITH.deviation") == []


def _materials(wood_bounce):
    from scene_fixtures import default_materials
    m = default_materials()
    m["wood"] = dict(m["wood"], bounciness=wood_bounce)
    return m


def test_drag_and_density_locks_read_the_buoyancy_block_and_the_hazard_density(tmp_path):
    bindings = {"robot": {"catalogue_classes": ["jackal"], "role": "actor"},
                "water": {"catalogue_classes": ["water"], "hazard": True}}
    sheet = sheet_of(bindings, [cls("robot", span="Jackal"), cls("water", span="Water")],
                     locked=["water.drag", "water.density"])
    scene = lambda drag, rho: {"buoyancy": {"enabled": True, "linear_drag": drag, "angular_drag": 2.0},  # noqa: E731
                               "hazards": [{"kind": "water", "density_kg_m3": rho, "depth_m": 6.0, "polygon": []}]}
    bodies = [ground(), _jackal(), hazard_body("hazard_0", "water")]
    as_built = {"hazards": [{"kind": "water", "id": "water:hazard_0", "depth_m": 6.0, "polygon": []}]}
    same = run_faith(tmp_path, bodies, sheet, role="selected", as_built=as_built, **scene(0.5, 1000.0),
                     gen0={"bodies": bodies, **scene(0.5, 1000.0)})
    assert same["scene"]["faithfulness"]["faithful"] is True
    moved = run_faith(tmp_path, bodies, sheet, role="selected", as_built=as_built, name="m", **scene(0.9, 1000.0),
                      gen0={"bodies": bodies, **scene(0.5, 1000.0)})
    [drag] = moved["scene"]["faithfulness"]["deviations"]
    assert drag["what"] == "water.drag" and drag["check_ref"] == "W2-PHYS locked:buoyancy"  # buoyancy is W2-PHYS's
    assert moved["scene"]["faithfulness"]["faithful"] is False
    assert [(c["subject"], c["passed"]) for c in checks(moved, "FAITH.deviation")] == [("water.density", True)]
    denser = run_faith(tmp_path, bodies, sheet, role="selected", as_built=as_built, name="d", **scene(0.5, 1100.0),
                       gen0={"bodies": bodies, **scene(0.5, 1000.0)})
    [density] = denser["scene"]["faithfulness"]["deviations"]
    assert density["what"] == "water.density" and density["check_ref"] is None  # not in W2-PHYS's locked set
    assert [c["passed"] for c in checks(denser, "FAITH.deviation")] == [False]


def test_the_payload_lock_compares_the_job_robot_payload(tmp_path):
    bindings = {"robot": {"catalogue_classes": ["jackal"], "role": "actor"}}
    sheet = sheet_of(bindings, [cls("robot", span="Jackal"),
                                num("robot.payload_mass", "mass", "robot", value=11.0, tol=0.5, span="11 kg")],
                     locked=["robot.payload_kg"])
    payload = lambda kg: {"base_scene": {"robots": {"jackal_0": {"payload": {"mass_kg": kg}}}}}  # noqa: E731
    same = run_faith(tmp_path, [ground(), _jackal()], sheet, role="selected", gen0={"bodies": [ground(), _jackal()], **payload(11.0)}, **payload(11.0))
    assert same["scene"]["faithfulness"]["faithful"] is True
    moved = run_faith(tmp_path, [ground(), _jackal()], sheet, role="selected", name="m",
                      gen0={"bodies": [ground(), _jackal()], **payload(11.0)}, **payload(12.0))
    c = by_id(moved)["robot.payload_mass"]
    assert c["status"] == "deviated" and c["locked"] is True and c["satisfied"] is False
    assert moved["scene"]["faithfulness"]["faithful"] is False
    assert moved["scene"]["faithfulness"]["deviations"][0]["check_ref"] == "W2-PHYS locked:base_scene/robots/jackal_0/payload/mass_kg"
    assert checks(moved, "FAITH.deviation") == []


def test_stabiliser_solver_and_collision_changes_are_listed_but_not_scored(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.09))
    stab = lambda bound: {"along_route_force_n": 0, "bound_nm": bound, "enabled": True}  # noqa: E731
    gen0 = {"bodies": pick_place_bodies(), "stabiliser": stab(85.0), "stepping": {"solver": "PGS", "fixed_step_s": 0.02},
            "part_collisions": [{"body_id": "pick_box", "part_id": "body", "detection": "Discrete"}]}
    result = run_faith(tmp_path, pick_place_bodies(), sheet, role="selected", gen0=gen0, stabiliser=stab(100.0),
                       stepping={"solver": "TGS", "fixed_step_s": 0.02},
                       part_collisions=[{"body_id": "pick_box", "part_id": "body", "detection": "ContinuousDynamic"}])
    block = result["scene"]["faithfulness"]
    listed = {d["what"]: d for d in block["deviations"]}
    assert set(listed) == {"stabiliser.bound_nm", "stepping.solver", "part_collisions[pick_box/body].detection"}
    assert all(d["category"] == "controller_or_solver" and d["scored"] is False for d in listed.values())
    assert listed["stabiliser.bound_nm"]["from"] == 85.0 and listed["stabiliser.bound_nm"]["to"] == 100.0
    assert block["faithful"] is True and block["score"] == 1.0
    assert all(c["subject"] != "stabiliser.bound_nm" for c in checks(result, "FAITH.deviation"))
    assert result["scene"]["status"] == "ok"


def test_a_stabiliser_removed_is_one_whole_block_change(tmp_path):
    sheet = pick_sheet()
    gen0 = {"bodies": pick_place_bodies(), "stabiliser": {"bound_nm": 85.0}}
    result = run_faith(tmp_path, pick_place_bodies(), sheet, role="selected", gen0=gen0, stabiliser=None)
    [d] = result["scene"]["faithfulness"]["deviations"]
    assert d["what"] == "stabiliser" and d["to"] is None


# ---- score and faithful ----------------------------------------------------------------------------------

def test_score_is_ok_over_all_constraints_and_faithful_needs_all_ok(tmp_path):
    sheet = pick_sheet(top("source_support", 0.07, 0.09), top("target_support", 0.5, 0.6))
    result = run_faith(tmp_path, pick_place_bodies(0.08), sheet)
    block = result["scene"]["faithfulness"]
    assert len(block["constraints"]) == 6 and block["score"] == pytest.approx(5 / 6) and block["faithful"] is False
    assert block["counts"] == {"class": {"ok": 4, "violated": 0, "deviated": 0, "not_evaluable": 0},
                               "size": {"ok": 1, "violated": 1, "deviated": 0, "not_evaluable": 0}}
    perfect = run_faith(tmp_path, pick_place_bodies(0.08), pick_sheet(top("source_support", 0.07, 0.09)), name="p")
    assert perfect["scene"]["faithfulness"]["score"] == 1.0 and perfect["scene"]["faithfulness"]["faithful"] is True
    assert perfect["scene"]["status"] == "ok"


def test_faithful_is_unknown_when_nothing_failed_but_a_constraint_could_not_be_read(tmp_path):
    sheet = sheet_of(CLIFF_BINDINGS, [cls("robot", span="humanoid"), cls("edge", span="cliff"),
                                      num("edge.distance", "distance", "edge", value=15.0, tol=0.5, span="15 m")])
    block = run_faith(tmp_path, cliff_bodies(), sheet, as_built=cliff_as_built(), goal={})["scene"]["faithfulness"]
    assert block["faithful"] is None and block["score"] == pytest.approx(2 / 3)
    assert "no goal.command" in block["route_unreadable"]


def test_capability_sources_are_not_scored_here(tmp_path):
    cap = num("target_support.top_height", "size", "target_support", rng=(0.0, 0.4), source="capability:reach")
    block = run_faith(tmp_path, pick_place_bodies(), pick_sheet(cap))["scene"]["faithfulness"]
    assert "target_support.top_height" not in {c["id"] for c in block["constraints"]}
    assert block["capability_constraints_not_scored"] == ["target_support.top_height"]


def test_without_a_sheet_the_block_is_not_evaluable_and_nothing_is_checked(tmp_path):
    result = run_faith(tmp_path, pick_place_bodies(), None)
    block = result["scene"]["faithfulness"]
    assert block["status"] == "not_evaluable" and block["faithful"] is None and block["score"] is None
    assert result["scene"]["checks"] == [] and result["scene"]["status"] == "not_evaluable"


def test_the_result_is_json_serialisable(tmp_path):
    sheet = sheet_of(STREET_BINDINGS, [cls("vehicle", span="truck"), cls("pedestrian", span="pedestrian"),
                                       num("pedestrian.distance", "distance", "pedestrian", rng=(0, 1000), span="crosses ahead")])
    result = run_faith(tmp_path, street_bodies(), sheet, as_built=street_as_built(), goal=STREET_GOAL,
                       thresholds=thresholds_with_lane_and_size(), **street_scene())
    json.dumps(result)


# ---- W2-LANE.start ---------------------------------------------------------------------------------------

def lane(tmp_path, car_x, *, family="street_yard_v1", shell=None, name="l", thresholds=None, bodies=None):
    sheet = sheet_of(STREET_BINDINGS, [cls("vehicle", span="truck")])
    goal = {"command": STREET_GOAL["command"], **({"shell_id": shell} if shell else {})}
    return run_faith(tmp_path, bodies or street_bodies(car_x=car_x), sheet, as_built=street_as_built(), goal=goal,
                     thresholds=thresholds or thresholds_with_lane_and_size(), name=name, **street_scene(family=family))


def test_a_vehicle_starting_inside_the_carriageway_passes(tmp_path):
    result = lane(tmp_path, 0.0)
    [check] = checks(result, "W2-LANE.start")
    assert check["passed"] is True and check["value"]["off_road_m"] == 0.0
    assert check["value"]["geometry_source"] == "legacy_fixed" and check["value"]["carriageway_x_m"] == [-1.8, 5.4]
    assert check["threshold"] == {"off_road_max_m": 0.0} and "checks.W2-LANE.threshold.off_road_max_m" in check["source"]
    assert result["scene"]["faithfulness"]["geometry_source"] == "legacy_fixed"


def test_a_vehicle_starting_off_the_carriageway_is_a_scene_fault_that_counts_against_faithfulness(tmp_path):
    result = lane(tmp_path, -1.5)  # body 1.8 m wide: its left side is 0.6 m beyond x = -1.8
    [check] = checks(result, "W2-LANE.start")
    assert check["passed"] is False and check["value"]["off_road_m"] == pytest.approx(0.6)
    assert check["value"]["body_x_range_m"] == pytest.approx([-2.4, -0.6])
    block = result["scene"]["faithfulness"]
    item = by_id(result)["vehicle.start_on_carriageway"]
    assert item["kind"] == "lane" and item["status"] == "violated"
    assert block["faithful"] is False and block["score"] == pytest.approx(1 / 2)
    assert result["scene"]["status"] == "fail" and result["failed_checks"][0]["check_id"] == "W2-LANE.start"


def test_the_right_side_counts_too_and_a_site_road_uses_the_same_carriageway(tmp_path):
    right = lane(tmp_path, 5.0, name="a")  # body spans 4.1 .. 5.9, beyond x = 5.4
    assert checks(right, "W2-LANE.start")[0]["value"]["off_road_m"] == pytest.approx(0.5)
    site = lane(tmp_path, -1.5, shell="site_road_v1", name="b")
    value = checks(site, "W2-LANE.start")[0]["value"]
    assert value["layout"] == "site_road_v1" and value["off_road_m"] == pytest.approx(0.6)
    assert lane(tmp_path, 0.0, shell="street_v1", name="c")["scene"]["checks"][-1]["value"]["layout"] == "street_v1"


def test_a_scene_without_a_vehicle_has_no_lane_check(tmp_path):
    result = run_faith(tmp_path, pick_place_bodies(), pick_sheet(), thresholds=thresholds_with_lane_and_size())
    assert checks(result, "W2-LANE.start") == []


def test_the_lane_check_runs_without_a_sheet(tmp_path):
    result = run_faith(tmp_path, street_bodies(car_x=-1.5), None, thresholds=thresholds_with_lane_and_size(),
                       **street_scene())
    assert checks(result, "W2-LANE.start")[0]["passed"] is False and result["scene"]["status"] == "fail"
    assert result["scene"]["faithfulness"]["status"] == "not_evaluable"


def test_the_lane_check_is_not_evaluable_without_its_threshold_or_outside_the_legacy_family(tmp_path):
    nothing = lane(tmp_path, 0.0, thresholds=_without_lane(), name="a")
    [check] = checks(nothing, "W2-LANE.start")
    assert check["passed"] is None and "threshold not available" in check["subject"]
    other = lane(tmp_path, 0.0, family="apartment_v1", name="b")
    [check] = checks(other, "W2-LANE.start")
    assert check["passed"] is None and "street_yard_v1" in check["subject"]
    assert by_id(other)["vehicle.start_on_carriageway"]["status"] == "not_evaluable"
    assert other["scene"]["faithfulness"]["faithful"] is None


def _without_lane():
    t = thresholds_with_lane_and_size()
    del t["checks"]["W2-LANE"]
    return t


# ---- scene status ----------------------------------------------------------------------------------------

def test_the_scene_status_follows_all_checks_in_any_order():
    result = {"scene": {"status": "not_evaluable", "checks": []}}
    F.set_scene_status(result)
    assert result["scene"]["status"] == "not_evaluable"
    result["scene"]["checks"] = [{"check_id": "FAITH.class", "passed": True}]
    F.set_scene_status(result)
    assert result["scene"]["status"] == "ok"
    result["scene"]["checks"].append({"check_id": "INFEASIBLE", "passed": False})
    F.set_scene_status(result)
    assert result["scene"]["status"] == "infeasible_for_robot"
    result["scene"]["checks"].append({"check_id": "W2-PEN", "passed": False})
    F.set_scene_status(result)
    assert result["scene"]["status"] == "fail"


# ---- real dev-set entries --------------------------------------------------------------------------------

def _entry(task_id, role="gen0", nth=0):
    try:
        entries = [e for e in devset_index() if e.task_id == task_id and e.role == role and e.evidence_path.is_dir()]
    except Exception:  # the dev-set records are not here
        entries = []
    if len(entries) <= nth:
        pytest.skip(f"no dev-set evidence for {task_id}")
    return entries[nth]


def real_context(entry):
    from eval_v4.context import build_context
    from eval_v4.thresholds import load_thresholds
    path = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
    if not path.exists():
        pytest.skip("registration not mounted")
    sheet = load_sheet_for_task(entry.task_id, require_frozen=True).sheet
    ctx = build_context(entry, thresholds=load_thresholds(path), constraint_sheet=sheet, defaults=load_defaults())
    result = ctx.new_result()
    F.evaluate(ctx, result)
    return result


def test_a_real_cliff_run_is_faithful_with_the_distance_from_both_points():
    block = real_context(_entry("s31-c5"))["scene"]["faithfulness"]
    c = {k["id"]: k for k in block["constraints"]}["edge.distance"]
    assert block["faithful"] is True and block["score"] == 1.0
    assert c["as_built"]["origin_contact_m"] == pytest.approx(15.0, abs=0.01)
    assert 14.7 < c["as_built"]["front_contact_m"] < 14.9  # the humanoid's feet are 0.185 m ahead of its root


def test_a_real_obstruction_distance_agrees_with_the_builders_own_measure():
    block = real_context(_entry("o1-c9"))["scene"]["faithfulness"]
    c = {k["id"]: k for k in block["constraints"]}["obstruction.distance"]
    assert c["as_built"]["origin_contact_m"] == pytest.approx(38.0, abs=0.01)  # as_built distance_ahead_of_car_m
    assert "origin_contact_m" in c["detail"]["within_tolerance_from"]


def test_real_off_road_starts_are_found():
    entries = [e for e in devset_index() if e.task_id in ("i27-s8-w1", "i27-s8-w2", "i27-s8-w3") and e.role == "gen0"
               and e.evidence_path.is_dir()]
    if not entries:
        pytest.skip("no dev-set evidence")
    off = []
    for entry in entries:
        [check] = checks(real_context(entry), "W2-LANE.start")
        assert check["value"]["geometry_source"] == "legacy_fixed"
        if check["passed"] is False:
            off.append(check["value"]["off_road_m"])
    assert off and min(off) > 0.5  # Lane G: the cars of these runs start 0.6-1.6 m beyond the left lane edge


def test_a_real_table_of_eight_centimetres_fails_w2_size():
    result = real_context(_entry("o1-c2"))
    [check] = checks(result, "W2-SIZE")
    assert check["passed"] is False and check["value"] == pytest.approx(0.08, abs=1e-3)


def test_a_real_block_stated_as_34_5_m_ahead_is_met_through_its_centre_dn3b():
    block = real_context(_entry("o2-c9"))["scene"]["faithfulness"]
    c = {k["id"]: k for k in block["constraints"]}["obstruction.distance"]
    assert c["status"] == "ok" and c["detail"]["within_tolerance_from"] == ["origin_centre_m"]
    assert c["as_built"]["origin_contact_m"] == pytest.approx(33.9, abs=0.01)  # the near face
    assert c["as_built"]["origin_centre_m"] == pytest.approx(34.5, abs=0.01)
    # ruling R-T7b: faithfulness measures from the as-built manifest start; the start perturbation (0.198 m along +z,
    # visible in telemetry row 0) is reported only
    check = block["route"]["start_check"]
    assert check["start_mode"] == "as_built" and check["used"] == check["manifest_initial_root_xz"]
    assert check["telemetry_row0_xz"][1] - check["manifest_initial_root_xz"][1] == pytest.approx(0.198, abs=0.001)


def test_a_real_lake_stated_as_7_m_wide_is_met_by_its_extent_across_the_route_dn5():
    block = real_context(_entry("o2-c7"))["scene"]["faithfulness"]
    c = {k["id"]: k for k in block["constraints"]}["water.length_along_route"]
    assert c["status"] == "ok" and c["detail"]["within_tolerance_from"] == ["across_route_m"]
    assert c["as_built"] == {"along_route_m": pytest.approx(9.0), "across_route_m": pytest.approx(7.0)}


def test_route_start_modes(tmp_path):
    # ruling R-T7b: "as_built" (scene layer) starts at the manifest pose, "observed" (execution, safety) at telemetry row 0
    import dataclasses
    owner = F.BodyFacts(id="car", cls=F.ACTOR, start_xz=(0.0, 0.0), yaw_deg=0.0, footprint=((-0.9, -2.1), (0.9, -2.1),
                        (0.9, 2.1), (-0.9, 2.1)), start_row0_xz=(0.05, 0.2), start_row0_part="chassis")
    facts = F.Facts(source="as_built", bodies=(owner,), hazards=(), command={"kind": "straight", "distance_m": 30.0})
    sheet = {"bindings": {"vehicle": {"catalogue_classes": ["car"], "role": "actor"}}}
    bound = {"vehicle": F.Bound("vehicle", True, (owner,))}
    built = F.route_of(sheet, facts, bound)
    seen = F.route_of(sheet, facts, bound, start_mode=F.START_OBSERVED)
    assert list(built.route.points[0]) == [0.0, 0.0] and list(seen.route.points[0]) == pytest.approx([0.05, 0.2])
    assert built.start_check["start_mode"] == "as_built" and seen.start_check["start_mode"] == "observed"
    assert built.start_check["difference_m"] == pytest.approx((0.05 ** 2 + 0.2 ** 2) ** 0.5)
    assert "as_built" in built.source and "telemetry row 0" in seen.source
    with pytest.raises(ValueError):
        F.route_of(sheet, facts, bound, start_mode="row0")
    spec = dataclasses.replace(owner, start_row0_xz=None, start_row0_part=None)
    assert list(F.route_of(sheet, facts, {"vehicle": F.Bound("vehicle", True, (spec,))},
                           start_mode=F.START_OBSERVED).route.points[0]) == [0.0, 0.0]
