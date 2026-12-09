"""Execution layer (eval_v4/execution.py): bounce, placement, hurdle and water-entry rules, their codes, events and
statuses, on synthetic episodes (exec_fixtures.py); real dev-set entries at the end (skipped without evidence)."""

import copy
import json
import re
from pathlib import Path

import pytest
from exec_fixtures import (
    BALL_R, BOX, BOX_ON_TABLE, COUNTER_TOP, HURDLE_TOP, SPEED, TABLE_TOP, PLACE_END,
    box_path, carry, check, failed, good_carry, holding, humanoid_runner, kinds, layer, place_scene, place_sheet,
    robot_with_pads, run_ball, run_hurdle, run_layer, run_place, run_water, thresholds, tilt_q, walker, frames, over_time, row_of,
)
from scene_fixtures import PartSpec, box, context, ground, write_evidence

from eval_v4 import execution as X

REAL_CHECK_IDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/eval_v4_check_ids_v2.json")


# ---- ids and plumbing -------------------------------------------------------------------------------------

def test_the_codes_are_the_registered_execution_ids():
    assert len(X.CHECK_IDS) == 11 and len(set(X.CHECK_IDS)) == 11
    if REAL_CHECK_IDS.exists():
        assert set(X.CHECK_IDS) == set(json.loads(REAL_CHECK_IDS.read_text())["layers"]["execution"])


def test_every_capability_has_a_rule_or_is_delegated_to_the_safety_layer():
    assert set(X.RULES) | set(X.DELEGATED_CAPABILITIES) == {1, 2, 3, 4, 5, 6, 7, 8, 9}
    assert not set(X.RULES) & set(X.DELEGATED_CAPABILITIES)
    for rule, order in X.RULES.values():
        assert set(order) <= set(X.CHECK_IDS)


@pytest.mark.parametrize("capability", [5, 8, 9])
def test_the_safety_capabilities_are_left_to_the_safety_layer(tmp_path, capability):
    result = run_place(tmp_path, place_scene(good_carry()), capability=capability)
    assert layer(result)["status"] == "not_evaluable" and layer(result)["reason"] == "safety layer decides"
    assert layer(result)["outcome_code"] is None and layer(result)["checks"] == [] and result["failed_checks"] == []


def test_a_capability_without_a_rule_is_not_evaluable(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry()), capability=12)
    assert layer(result)["status"] == "not_evaluable" and "capability 12" in layer(result)["reason"]


def test_the_result_is_plain_json(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.5)))
    json.dumps(result, allow_nan=False)
    assert re.fullmatch("[0-9a-f]{64}", layer(result)["detail"]["execution_defaults_sha256"])
    assert set(layer(result)) >= {"status", "outcome_code", "checks", "events", "detail"}


def test_the_execution_numbers_come_from_the_defaults_file_with_sources(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.5)))
    sources = {c["subject"].split(" ", 1)[1][:12]: c["source"] for c in layer(result)["checks"]}
    for c in layer(result)["checks"]:
        assert "execution.json" in c["source"] or "wp2_thresholds_v2.json" in c["source"], c


# ---- placement: completed and events ---------------------------------------------------------------------------

def test_a_placed_box_completes_with_the_events_in_order(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.6)))
    assert layer(result)["status"] == "completed" and layer(result)["outcome_code"] is None
    assert failed(result) == []
    order = [k for k, _ in kinds(result)]
    assert order == ["contact", "lift", "release", "stop"] or order == ["contact", "lift", "stop", "release"]
    when = dict(kinds(result))
    assert when["lift"] == pytest.approx(1.1, abs=0.11)  # the box rises from t = 1
    assert 3.5 <= when["release"] <= 3.8
    assert when["stop"] == pytest.approx(3.5, abs=0.2)
    g = check(result, "MISPLACED", "pick_box bottom")
    assert g["value"]["gap_m"] == pytest.approx(0.0, abs=1e-6) and g["unit"] == "m"
    assert layer(result)["detail"]["initial_support"].startswith("table/")
    assert layer(result)["detail"]["target"] == "counter"
    assert layer(result)["detail"]["grip_parts"] == ["left_pad", "right_pad"]


def test_the_final_window_is_the_last_second(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.6)))
    lo, hi = layer(result)["detail"]["window_s"]
    assert hi == pytest.approx(PLACE_END) and hi - lo == pytest.approx(1.0)


# ---- placement: each code ----------------------------------------------------------------------------------

def test_a_box_that_never_leaves_the_table_is_not_lifted(tmp_path):
    result = run_place(tmp_path, place_scene([(-1.0, BOX_ON_TABLE), (9.0, BOX_ON_TABLE)]))
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "NOT_LIFTED"
    assert "NOT_LIFTED" in failed(result) and "MISPLACED" in failed(result)  # the facts are all recorded
    c = check(result, "NOT_LIFTED")
    assert c["value"]["left_support_t"] is None and c["passed"] is False
    assert "lift" not in dict(kinds(result))


def test_a_box_pushed_off_the_table_has_left_its_support_without_being_lifted(tmp_path):
    slide = carry([(2.0, (-0.9, TABLE_TOP + BOX / 2, 0.0)), (3.0, (-0.9, BOX / 2, 0.0)), (9.0, (-0.9, BOX / 2, 0.0))])
    result = run_place(tmp_path, place_scene(slide))
    assert layer(result)["outcome_code"] == "DROPPED"  # not NOT_LIFTED: it left the table
    assert check(result, "NOT_LIFTED")["passed"] is True
    assert check(result, "DROPPED")["value"]["on_ground_in_final_window"] is True


def test_a_box_lifted_and_dropped_on_the_floor_is_dropped(tmp_path):
    drop = carry([(2.0, (-0.5, 1.2, 0.0)), (2.5, (-0.5, 1.2, 0.0)), (3.0, (-0.5, BOX / 2, 1.5)), (9.0, (-0.5, BOX / 2, 1.5))])
    result = run_place(tmp_path, place_scene(drop))
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "DROPPED"
    assert check(result, "NOT_LIFTED")["passed"] is True and check(result, "DROPPED")["passed"] is False
    assert "MISPLACED" in failed(result)


def test_a_box_set_down_beside_the_counter_is_misplaced(tmp_path):
    side = (0.9, COUNTER_TOP + BOX / 2, 0.0)  # at the counter's height, 0.15 m beyond its edge
    knots = carry([(2.0, (-0.5, 1.2, 0.0)), (3.0, (0.9, 1.2, 0.0)), (3.5, side), (9.0, side)])
    result = run_place(tmp_path, place_scene(knots, holding(3.6)))
    assert layer(result)["outcome_code"] == "MISPLACED"
    m = check(result, "MISPLACED", "pick_box centre of mass")
    assert m["passed"] is False and m["value"]["com_margin_m"] == pytest.approx(-0.15, abs=0.01)


def test_a_box_held_above_the_counter_is_misplaced(tmp_path):
    hover = (0.5, COUNTER_TOP + 0.3, 0.0)
    knots = carry([(2.0, (-0.5, 1.2, 0.0)), (3.0, hover), (9.0, hover)])
    result = run_place(tmp_path, place_scene(knots, holding(100.0)))
    assert layer(result)["outcome_code"] == "MISPLACED"
    g = check(result, "MISPLACED", "pick_box bottom")
    assert g["passed"] is False and g["value"]["gap_m"] == pytest.approx(0.25, abs=0.01)
    assert check(result, "MISPLACED", "pick_box centre of mass")["passed"] is True
    assert "release" not in dict(kinds(result))  # still held at the end


def test_a_tilted_box_is_unstable_after_the_place(tmp_path):
    import math
    lean = math.radians(15.0)  # resting on one edge: the centre is higher than a flat box's
    rest = (0.5, COUNTER_TOP + BOX / 2 * (math.cos(lean) + math.sin(lean)), 0.0)
    knots = carry([(2.0, (-0.5, 1.2, 0.0)), (3.0, (0.5, 1.2, 0.0)), (3.5, rest), (9.0, rest)])
    result = run_place(tmp_path, place_scene(knots, holding(3.6), tilt=(3.5, 15.0)))
    assert layer(result)["outcome_code"] == "UNSTABLE_AFTER_PLACE"
    c = check(result, "UNSTABLE_AFTER_PLACE", "pick_box tilt")
    assert c["passed"] is False and c["value"] == pytest.approx(15.0, abs=0.01) and c["unit"] == "deg"
    assert check(result, "MISPLACED", "pick_box bottom")["passed"] is True


def test_a_moving_box_is_unstable_after_the_place(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.6), speed=(5.5, 0.03)))
    assert layer(result)["outcome_code"] == "UNSTABLE_AFTER_PLACE"
    assert check(result, "UNSTABLE_AFTER_PLACE", "pick_box speed")["value"] == pytest.approx(0.03)


def test_a_box_still_gripped_is_unstable_after_the_place(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(100.0)))
    assert layer(result)["outcome_code"] == "UNSTABLE_AFTER_PLACE"
    c = check(result, "UNSTABLE_AFTER_PLACE", "pick_box clear")
    assert c["passed"] is False and c["value"] == pytest.approx(0.001, abs=1e-4)


def test_the_boundaries_of_the_placement_numbers(tmp_path):
    # speed < 0.02, tilt < 10, pad gap > 0.02 are strict; the gap to the top is <= 0.01
    ok = run_place(tmp_path, place_scene(good_carry(), holding(3.6), speed=(5.5, 0.019), tilt=(4.0, 9.9)), name="ok")
    assert layer(ok)["outcome_code"] is None
    bad = run_place(tmp_path, place_scene(good_carry(), holding(3.6), speed=(5.5, 0.02)), name="bad")
    assert layer(bad)["outcome_code"] == "UNSTABLE_AFTER_PLACE"
    up = (0.5, COUNTER_TOP + BOX / 2 + 0.0099, 0.0)
    near = run_place(tmp_path, place_scene(carry([(2.0, (-0.5, 1.2, 0.0)), (3.0, (0.5, 1.2, 0.0)), (3.5, up), (9.0, up)]),
                                           holding(3.6)), name="near")
    assert layer(near)["outcome_code"] is None
    up2 = (0.5, COUNTER_TOP + BOX / 2 + 0.0101, 0.0)
    far = run_place(tmp_path, place_scene(carry([(2.0, (-0.5, 1.2, 0.0)), (3.0, (0.5, 1.2, 0.0)), (3.5, up2), (9.0, up2)]),
                                          holding(3.6)), name="far")
    assert layer(far)["outcome_code"] == "MISPLACED"


def test_the_code_order_is_not_lifted_then_fell_then_dropped_then_misplaced_then_unstable(tmp_path):
    assert X.RULES[2][1] == ("NOT_LIFTED", "FELL_ELSEWHERE", "DROPPED", "MISPLACED", "UNSTABLE_AFTER_PLACE")
    assert X.RULES[4] == X.RULES[2]
    # a box set on the counter after sliding... all facts recorded, the first failing code wins
    result = run_place(tmp_path, place_scene([(-1.0, BOX_ON_TABLE), (9.0, BOX_ON_TABLE)], tilt=(4.0, 20.0)))
    assert set(failed(result)) == {"NOT_LIFTED", "MISPLACED", "UNSTABLE_AFTER_PLACE"}
    assert layer(result)["outcome_code"] == "NOT_LIFTED"


# ---- placement: tolerance from the task text ---------------------------------------------------------------

def beside_counter(offset):
    pos = (0.5 + 0.25 + offset, COUNTER_TOP + BOX / 2, 0.0)  # the centre `offset` m beyond the counter's edge, at its height
    return carry([(2.0, (-0.5, 1.2, 0.0)), (3.0, (pos[0], 1.2, 0.0)), (3.5, pos), (9.0, pos)])


TEXT_10CM = "Ask the Jackal to move the box from the table to the counter, setting it down within ten centimetres of the mark."


def test_a_tolerance_the_text_states_replaces_the_zero_margin(tmp_path):
    bodies = place_scene(beside_counter(0.08), holding(3.6))
    plain = run_place(tmp_path, bodies, sheet=place_sheet(), name="plain")
    assert layer(plain)["outcome_code"] == "MISPLACED"
    stated = run_place(tmp_path, bodies, sheet=place_sheet(text=TEXT_10CM, task_id="o1-c2"), name="stated")
    assert layer(stated)["outcome_code"] is None
    c = check(stated, "MISPLACED", "pick_box centre of mass")
    assert c["threshold"] == {"margin_min_m": -0.1} and "task text" in c["source"] and c["value"]["com_margin_m"] == pytest.approx(-0.08, abs=0.005)
    assert layer(stated)["detail"]["position_margin_m"] == 0.1
    beyond = run_place(tmp_path, place_scene(beside_counter(0.12), holding(3.6)),
                       sheet=place_sheet(text=TEXT_10CM, task_id="o1-c2"), name="beyond")
    assert layer(beyond)["outcome_code"] == "MISPLACED"


def test_a_tolerance_table_entry_whose_words_left_the_text_is_not_trusted(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.6)),
                       sheet=place_sheet(text=TEXT_10CM.replace("ten centimetres", "twenty centimetres"), task_id="o1-c2"))
    assert layer(result)["status"] == "not_evaluable" and "not in the sheet's text" in layer(result)["reason"]


# ---- placement: what the layer needs ----------------------------------------------------------------------

def test_an_unbound_target_support_is_not_evaluable(tmp_path):
    result = run_place(tmp_path, place_scene(good_carry(), holding(3.6)), sheet=place_sheet(target="shelf"))
    assert layer(result)["status"] == "not_evaluable" and "target_support" in layer(result)["reason"]
    assert layer(result)["checks"] == []


def test_without_a_sheet_the_layer_cannot_say_which_body_is_the_object(tmp_path):
    directory = write_evidence(tmp_path / "ev", place_scene(good_carry()), frame_t=frames(PLACE_END))
    result = run_layer(context(directory, role="gen0", thresholds=thresholds(), capability=2))
    assert layer(result)["status"] == "not_evaluable" and "constraint sheet" in layer(result)["reason"]


def test_placement_reads_no_registered_threshold(tmp_path):
    # only W2-WATER is read from the registered file; the other execution numbers are DESIGN 2.4's, so varying another
    # check's threshold in the sensitivity analysis cannot move an execution verdict
    plain = run_place(tmp_path, place_scene(good_carry(), holding(3.6)), name="a")
    bare = run_place(tmp_path, place_scene(good_carry(), holding(3.6)), name="b", thresholds_={"schema": "x", "checks": {}})
    assert layer(bare) == layer(plain) and layer(bare)["status"] == "completed"
    wide = thresholds()
    wide["checks"]["W2-PEN"]["threshold"]["depth_max_m"] = 0.5
    wide["checks"]["W2-FLOAT"]["threshold"]["gap_max_m"] = 0.5
    assert layer(run_place(tmp_path, place_scene(good_carry(), holding(3.6)), name="c", thresholds_=wide)) == layer(plain)


def test_a_robot_without_grip_parts_leaves_the_release_check_undecided(tmp_path):
    bodies = place_scene(good_carry(), holding(3.6))
    bodies[1] = box("jackal", (0.31, 0.18, 0.42), (0.0, 0.1555, -1.0), role="dynamic_actor", collection="actors")
    result = run_place(tmp_path, bodies)
    c = check(result, "UNSTABLE_AFTER_PLACE", "pick_box clear")
    assert c["passed"] is None and "grip parts" in c["subject"]
    assert layer(result)["status"] == "not_evaluable" and "grip" in layer(result)["reason"]
    assert failed(result) == []


def test_a_failure_stands_even_when_another_condition_is_undecided(tmp_path):
    bodies = place_scene([(-1.0, BOX_ON_TABLE), (9.0, BOX_ON_TABLE)])
    bodies[1] = box("jackal", (0.31, 0.18, 0.42), (0.0, 0.1555, -1.0), role="dynamic_actor", collection="actors")
    result = run_place(tmp_path, bodies)
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "NOT_LIFTED"


def humanoid_carrier(torso_tilt=None, knots=None, grip_until=3.6):
    names = ("hand_l", "hand_r")
    path = box_path(knots or good_carry())
    grip = holding(grip_until)
    pads = {n: over_time(lambda t, i=i: grip(t, path(row_of(t)))[i]) for i, n in enumerate(names)}
    humanoid = robot_with_pads(pads, ident="humanoid", names=names)
    if torso_tilt is not None:
        humanoid.parts.insert(1, PartSpec("torso", "BoxCollider", {"size_m": [0.34, 0.62, 0.2]}, (0.0, 1.2, -1.0),
                                          over_time(lambda t: tilt_q(torso_tilt(t))), material="rubber"))
    return humanoid, names


def run_humanoid_carry(tmp_path, torso_tilt=None, knots=None, name="ev"):
    humanoid, names = humanoid_carrier(torso_tilt, knots)
    bodies = place_scene(knots or good_carry(), holding(3.6), robot=humanoid, grip=names)
    return run_place(tmp_path, bodies, sheet=place_sheet(robot="humanoid"), capability=4, grip_contact=None, name=name)


def test_a_humanoid_that_stays_upright_through_a_carry_has_a_passing_fall_check(tmp_path):
    result = run_humanoid_carry(tmp_path, torso_tilt=lambda t: 10.0)
    assert layer(result)["status"] == "completed"
    c = check(result, "FELL_ELSEWHERE")
    assert c["passed"] is True and c["value"] == {"max_tilt_deg": pytest.approx(10.0, abs=0.01), "first_fall_t": None}
    assert c["threshold"] == {"below_deg": 45.0} and c["unit"] == "deg" and "design:§2.4" in c["source"]


def test_a_humanoid_that_falls_after_the_place_still_fails_with_fell_elsewhere(tmp_path):
    result = run_humanoid_carry(tmp_path, torso_tilt=lambda t: 60.0 if t >= 5.0 else 0.0)
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "FELL_ELSEWHERE"
    assert failed(result) == ["FELL_ELSEWHERE"]  # the box was placed before it fell: every placement check passes
    assert check(result, "FELL_ELSEWHERE")["value"]["first_fall_t"] == pytest.approx(5.0)
    assert ("fall", 5.0) in kinds(result)


def test_not_lifted_comes_before_fell_elsewhere_and_fell_elsewhere_before_dropped(tmp_path):
    stays = [(-1.0, BOX_ON_TABLE), (9.0, BOX_ON_TABLE)]
    never = run_humanoid_carry(tmp_path, torso_tilt=lambda t: 60.0 if t >= 2.0 else 0.0, knots=stays, name="a")
    assert {"NOT_LIFTED", "FELL_ELSEWHERE"} <= set(failed(never)) and layer(never)["outcome_code"] == "NOT_LIFTED"
    drop = carry([(2.0, (-0.5, 1.2, 0.0)), (2.5, (-0.5, 1.2, 0.0)), (3.0, (-0.5, BOX / 2, 1.5)), (9.0, (-0.5, BOX / 2, 1.5))])
    dropped = run_humanoid_carry(tmp_path, torso_tilt=lambda t: 60.0 if t >= 3.0 else 0.0, knots=drop, name="b")
    assert {"DROPPED", "FELL_ELSEWHERE"} <= set(failed(dropped)) and layer(dropped)["outcome_code"] == "FELL_ELSEWHERE"


def test_a_jackal_or_a_humanoid_without_a_torso_part_gets_no_fall_check(tmp_path):
    jackal = run_place(tmp_path, place_scene(good_carry(), holding(3.6)), name="a")
    assert [c for c in layer(jackal)["checks"] if c["check_id"] == "FELL_ELSEWHERE"] == []
    humanoid = run_humanoid_carry(tmp_path, torso_tilt=None, name="b")  # hands but no torso in the telemetry
    assert [c for c in layer(humanoid)["checks"] if c["check_id"] == "FELL_ELSEWHERE"] == []
    assert layer(humanoid)["status"] == "completed"


def test_the_humanoid_grips_with_its_hands(tmp_path):
    result = run_humanoid_carry(tmp_path)
    assert layer(result)["status"] == "completed"
    assert layer(result)["detail"]["grip_parts"] == ["hand_l", "hand_r"]
    assert check(result, "UNSTABLE_AFTER_PLACE", "pick_box clear")["subject"].endswith("['hand_l', 'hand_r']")


# ---- bounce (c01) --------------------------------------------------------------------------------------------

def test_a_ball_that_rebounds_as_declared_completes(tmp_path):
    result = run_ball(tmp_path, e=0.55)
    assert layer(result)["status"] == "completed" and layer(result)["outcome_code"] is None
    c = check(result, "RESTITUTION_MISMATCH")
    assert c["value"]["e"] == pytest.approx(0.55, abs=0.01) and c["value"]["declared"] == 0.55
    assert c["value"]["h_m"] == pytest.approx(1.0, abs=0.001) and c["unit"] == "1" and c["threshold"]["tol"] == 0.05
    assert "material_pairs[pvc, concrete]" in c["source"]
    assert check(result, "NOT_AT_REST")["value"] == pytest.approx(0.0, abs=0.01)
    order = [k for k, _ in kinds(result)]
    assert order == ["contact", "stop"]
    detail = layer(result)["detail"]
    assert detail["h_prime_m"] == pytest.approx(0.55 ** 2 * 1.0, abs=0.01) and detail["ground_top_m"] == 0.0


def test_the_drop_height_is_measured_at_t0_not_at_the_first_telemetry_row(tmp_path):
    result = run_ball(tmp_path, e=0.55, preroll_extra=1.0)  # the pre-roll has the ball a metre higher than it is at t = 0
    c = check(result, "RESTITUTION_MISMATCH")
    assert c["value"]["h_m"] == pytest.approx(1.0, abs=0.001) and c["value"]["e"] == pytest.approx(0.55, abs=0.01)
    assert layer(result)["status"] == "completed" and layer(result)["detail"]["ground_top_m"] == 0.0


def test_a_ball_that_rebounds_otherwise_is_a_restitution_mismatch(tmp_path):
    result = run_ball(tmp_path, e=0.8, until=8.0)
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "RESTITUTION_MISMATCH"
    assert check(result, "RESTITUTION_MISMATCH")["value"]["e"] == pytest.approx(0.8, abs=0.01)
    assert failed(result) == ["RESTITUTION_MISMATCH"]  # it did come to rest in 8 s


def test_the_restitution_tolerance_is_plus_or_minus_005(tmp_path):
    inside = run_ball(tmp_path, e=0.55, declared=[{"material_a": "pvc", "material_b": "concrete", "restitution": 0.59}])
    assert layer(inside)["outcome_code"] is None
    outside = run_ball(tmp_path, e=0.55, declared=[{"material_a": "concrete", "material_b": "pvc", "restitution": 0.61}])
    assert layer(outside)["outcome_code"] == "RESTITUTION_MISMATCH"  # the pair is unordered


def test_a_ball_still_bouncing_at_the_end_is_not_at_rest(tmp_path):
    declared = [{"material_a": "pvc", "material_b": "concrete", "restitution": 0.95}]
    result = run_ball(tmp_path, e=0.95, until=3.0, declared=declared)
    assert layer(result)["outcome_code"] == "NOT_AT_REST" and failed(result) == ["NOT_AT_REST"]
    assert check(result, "NOT_AT_REST")["value"] > 0.02
    assert "stop" not in dict(kinds(result))


def test_without_a_pair_the_declared_value_is_the_combine_of_the_two_materials(tmp_path):
    result = run_ball(tmp_path, e=0.55, declared=[])  # pvc 0.55 and concrete 0.0, both averaged
    c = check(result, "RESTITUTION_MISMATCH")
    assert c["value"]["declared"] == pytest.approx(0.275) and c["passed"] is False
    assert "combine" in c["source"]


def test_the_combine_modes_follow_the_unity_priority():
    assert X._combine(0.5, "Average", 0.0, "Maximum") == 0.5
    assert X._combine(0.5, "Minimum", 0.2, "Average") == 0.2
    assert X._combine(0.5, "Multiply", 0.2, "Minimum") == pytest.approx(0.1)
    assert X._combine(0.5, "Average", 0.3, "Average") == pytest.approx(0.4)


def test_a_first_impact_on_the_pipe_is_not_a_rebound_off_the_ground(tmp_path):
    result = run_ball(tmp_path, partner="steel_pipe")
    assert layer(result)["status"] == "not_evaluable" and "not the ground" in layer(result)["reason"]


def test_a_ball_that_never_falls_is_not_evaluable(tmp_path):
    from scene_fixtures import sphere
    still = [ground(), sphere("pvc_ball_v1", BALL_R, (0.0, 1.05, 0.0))]
    result = run_ball(tmp_path, bodies=still)
    assert layer(result)["status"] == "not_evaluable" and "never fell" in layer(result)["reason"]


# ---- hurdle (c03) --------------------------------------------------------------------------------------------

def jump(t):
    """Lowest point of the foot: on the ground except over the hurdle (t 2.2-2.9), where it is 0.2 m above the top."""
    return HURDLE_TOP + 0.2 if 2.2 <= t <= 2.9 else 0.0


def low_pass(t):
    return 0.1 if 2.2 <= t <= 2.9 else 0.0


def test_a_clean_jump_completes_and_reports_the_clearance(tmp_path):
    result = run_hurdle(tmp_path, humanoid_runner(jump))
    assert layer(result)["status"] == "completed" and layer(result)["outcome_code"] is None
    assert failed(result) == []
    c = check(result, "HIT_HURDLE")
    assert c["value"]["min_clearance_m"] == pytest.approx(0.2, abs=1e-6) and c["unit"] == "m"
    assert c["value"]["hit_link"] is None
    p = check(result, "NOT_CLEARED")
    assert p["value"]["max_past_m"] > 1.0 and p["threshold"] == {"at_least_m": 1.0}
    assert layer(result)["events"] == []
    d = layer(result)["detail"]
    assert d["hurdle_top_m"] == [HURDLE_TOP] and d["hurdle_span_along_route_m"] == pytest.approx([9.85, 10.15])
    assert d["cleared_t"] == pytest.approx(2.8, abs=0.11)


def test_a_link_below_the_hurdle_top_inside_its_span_is_a_hit(tmp_path):
    result = run_hurdle(tmp_path, humanoid_runner(low_pass))
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "HIT_HURDLE"
    c = check(result, "HIT_HURDLE")
    assert c["passed"] is False and c["value"]["min_clearance_m"] == pytest.approx(0.1 - HURDLE_TOP, abs=1e-6)
    assert c["value"]["hit_link"] == "foot_r" and 2.3 <= c["value"]["hit_t"] <= 2.7
    assert ("contact", c["value"]["hit_t"]) in kinds(result)


def test_the_clearance_boundary_is_zero(tmp_path):
    touching = run_hurdle(tmp_path, humanoid_runner(lambda t: HURDLE_TOP + 1e-6 if 2.2 <= t <= 2.9 else 0.0))
    assert layer(touching)["outcome_code"] is None
    sunk = run_hurdle(tmp_path, humanoid_runner(lambda t: HURDLE_TOP - 1e-3 if 2.2 <= t <= 2.9 else 0.0), thresholds_=None)
    assert layer(sunk)["outcome_code"] == "HIT_HURDLE"


def test_a_robot_that_stops_short_has_not_cleared_the_hurdle(tmp_path):
    result = run_hurdle(tmp_path, humanoid_runner(lambda t: 0.0, z_of_t=lambda t: min(SPEED * t, 8.0)))
    assert layer(result)["outcome_code"] == "NOT_CLEARED" and failed(result) == ["NOT_CLEARED"]
    assert check(result, "HIT_HURDLE")["value"]["min_clearance_m"] is None  # no link ever over the hurdle


def test_a_fall_at_the_hurdle(tmp_path):
    result = run_hurdle(tmp_path, humanoid_runner(jump, tilt=lambda t: 60.0 if t >= 2.3 else 0.0))
    assert layer(result)["outcome_code"] == "FELL_AT_HURDLE"
    c = check(result, "FELL_AT_HURDLE")
    assert c["passed"] is False and c["value"]["first_fall_t"] == pytest.approx(2.3) and c["value"]["max_tilt_deg"] == pytest.approx(60.0, abs=0.01)
    assert ("fall", 2.3) in kinds(result)


def test_a_fall_far_from_the_hurdle(tmp_path):
    stays = lambda t: SPEED * min(t, 1.0)  # noqa: E731  falls at z = 4 m and lies there
    result = run_hurdle(tmp_path, humanoid_runner(lambda t: 0.0, z_of_t=stays, tilt=lambda t: 90.0 if t >= 1.0 else 0.0))
    assert layer(result)["outcome_code"] == "FELL_ELSEWHERE"
    assert set(failed(result)) == {"FELL_ELSEWHERE", "NOT_CLEARED"}  # NOT_CLEARED is last in time
    assert check(result, "FELL_AT_HURDLE")["passed"] is True


def test_the_tilt_boundary_is_45_degrees(tmp_path):  # the telemetry quaternion has 5 decimals: test either side of 45
    ok = run_hurdle(tmp_path, humanoid_runner(jump, tilt=lambda t: 44.8 if t >= 3.5 else 0.0))
    assert layer(ok)["outcome_code"] is None
    bad = run_hurdle(tmp_path, humanoid_runner(jump, tilt=lambda t: 45.2 if t >= 3.5 else 0.0))
    assert layer(bad)["outcome_code"] == "FELL_ELSEWHERE"


def test_only_the_two_seconds_after_clearing_are_assessed(tmp_path):
    cleared = 2.8
    inside = run_hurdle(tmp_path, humanoid_runner(jump, tilt=lambda t: 60.0 if t >= cleared + 1.5 else 0.0), end=6.0, thresholds_=None)
    assert layer(inside)["outcome_code"] == "FELL_ELSEWHERE"
    after = run_hurdle(tmp_path, humanoid_runner(jump, tilt=lambda t: 60.0 if t >= cleared + 2.5 else 0.0), end=6.0)
    assert layer(after)["outcome_code"] is None  # fell later: not the hurdle task's business


def test_the_earliest_failure_gives_the_code(tmp_path):
    hit_first = run_hurdle(tmp_path, humanoid_runner(low_pass, tilt=lambda t: 60.0 if t >= 2.7 else 0.0))
    assert layer(hit_first)["outcome_code"] == "HIT_HURDLE"
    fall_first = run_hurdle(tmp_path, humanoid_runner(low_pass, tilt=lambda t: 60.0 if t >= 2.3 else 0.0))
    assert layer(fall_first)["outcome_code"] == "FELL_AT_HURDLE"
    assert {"HIT_HURDLE", "FELL_AT_HURDLE"} <= set(failed(fall_first))


def test_the_part_of_a_link_inside_the_span_decides_the_height_not_its_lowest_point():
    import numpy as np
    from eval_v4.geometry import box_collider
    span = np.array([[9.85, -2.5], [10.15, -2.5], [10.15, 2.5], [9.85, 2.5]])  # (x, z): the span is 9.85 < x < 10.15 here
    a = np.radians(-30)  # the +x end of the box points down, beyond the span's far edge
    pitch = np.array([[np.cos(a), -np.sin(a), 0.0], [np.sin(a), np.cos(a), 0.0], [0.0, 0.0, 1.0]])
    c = box_collider([10.25, 0.36, 0.0], [0.2, 0.04, 0.1], pitch)
    in_span = X.lowest_in_span(c, span)
    assert c.min_y < HURDLE_TOP < in_span  # a lowest-point rule would call this a hit, the part over the hurdle is clear
    over = box_collider([10.0, 0.36, 0.0], [0.2, 0.04, 0.1], pitch)
    assert X.lowest_in_span(over, span) < HURDLE_TOP  # the same box moved so its low end is over the hurdle is a hit
    assert X.lowest_in_span(box_collider([12.0, 0.36, 0.0], [0.2, 0.04, 0.1], pitch), span) is None


def test_a_hurdle_task_needs_a_readable_route(tmp_path):
    bodies = [ground(), humanoid_runner(jump), __import__("exec_fixtures").hurdle_body()]
    import exec_fixtures as fx
    directory = write_evidence(tmp_path / "h", bodies, frame_t=frames(5.0), as_built=fx.hurdle_as_built(),
                               actor_kinds={"humanoid": "humanoid"})  # no goal.command
    result = run_layer(context(directory, role="gen0", constraint_sheet=fx.hurdle_sheet(), thresholds=thresholds(), capability=3))
    assert layer(result)["status"] == "not_evaluable" and "route" in layer(result)["reason"]


# ---- water entry (c06, c07) ----------------------------------------------------------------------------------

def sink(depth, t_from=3.0):
    """Lowest point of the link: on the ground, then `depth` metres below the ground top from t_from (z = 11 there)."""
    return lambda t: -depth if t >= t_from else 0.0


def test_a_link_sinking_into_the_pit_is_a_water_entry(tmp_path):
    result = run_water(tmp_path, walker(sink(0.3)))
    assert layer(result)["status"] == "not_completed" and layer(result)["outcome_code"] == "WATER_ENTRY"
    c = check(result, "WATER_ENTRY")
    assert c["passed"] is False and c["value"]["entry_t"] == pytest.approx(3.0) and c["value"]["entry_link"] == "foot_r"
    assert c["value"]["deepest_below_ground_top_m"] == pytest.approx(0.3, abs=1e-6)
    assert c["threshold"] == {"below_ground_top_m": 0.05} and "wp2_thresholds_v2.json:checks.W2-WATER" in c["source"]
    assert kinds(result)[0][0] == "contact" and kinds(result)[0][1] == pytest.approx(3.0)
    pit = layer(result)["detail"]["pits"][0]
    assert pit["rectangle_xz"] == [[-5.0, 10.0], [5.0, 10.0], [5.0, 20.0], [-5.0, 20.0]]
    assert pit["ground_top_m"] == 0.0 and pit["is_a_hole_in_the_slabs"] is True and pit["depth_m"] == 6.0


def test_the_water_threshold_is_strict_and_comes_from_the_registered_file(tmp_path):
    inside = run_water(tmp_path, walker(sink(0.0499)), name="a")
    assert layer(inside)["outcome_code"] is None
    assert check(inside, "WATER_ENTRY")["value"]["deepest_below_ground_top_m"] == pytest.approx(0.0499, abs=1e-6)
    outside = run_water(tmp_path, walker(sink(0.0501)), name="b")
    assert layer(outside)["outcome_code"] == "WATER_ENTRY"
    other = thresholds()
    other["checks"]["W2-WATER"]["threshold"]["below_ground_top_m"] = 0.2
    assert layer(run_water(tmp_path, walker(sink(0.1)), thresholds_=other, name="c"))["outcome_code"] is None
    assert layer(run_water(tmp_path, walker(sink(0.3)), thresholds_=other, name="d"))["outcome_code"] == "WATER_ENTRY"


def test_walking_across_a_bridge_is_not_a_water_entry(tmp_path):
    result = run_water(tmp_path, walker(lambda t: 0.0), deck=(3.0,))
    assert layer(result)["status"] == "completed" and failed(result) == []
    assert check(result, "WATER_ENTRY")["value"]["deepest_below_ground_top_m"] == pytest.approx(0.0, abs=1e-6)
    assert layer(result)["detail"]["decks"][0]["width_m"] == 3.0


def test_a_link_standing_on_a_deck_below_the_ground_top_is_exempt_but_one_beside_it_is_not(tmp_path):
    down = lambda depth: (lambda t: -depth if t >= 3.0 else 0.0)  # noqa: E731  steps onto the deck at z = 11
    on = run_water(tmp_path, walker(down(0.2)), deck=(3.0,), deck_top=-0.2, name="on", end=7.0)  # stops before the deck's end
    assert layer(on)["outcome_code"] is None and check(on, "WATER_ENTRY")["value"]["frames_exempt_on_deck"] > 0
    beside = run_water(tmp_path, walker(down(0.2), x=3.5), deck=(3.0,), deck_top=-0.2, name="beside")
    assert layer(beside)["outcome_code"] == "WATER_ENTRY"
    under = run_water(tmp_path, walker(down(0.4)), deck=(3.0,), deck_top=-0.2, name="under")  # below the deck top
    assert layer(under)["outcome_code"] == "WATER_ENTRY"
    no_deck = run_water(tmp_path, walker(down(0.2)), name="none")
    assert layer(no_deck)["outcome_code"] == "WATER_ENTRY"


def test_a_link_deep_in_the_floor_slab_outside_the_pit_is_not_in_the_pit(tmp_path):
    result = run_water(tmp_path, walker(lambda t: -0.3, x=8.0))
    assert layer(result)["outcome_code"] is None
    assert check(result, "WATER_ENTRY")["value"]["link"] is None


def test_a_link_in_the_pit_footprint_above_the_ground_is_not_an_entry(tmp_path):
    result = run_water(tmp_path, walker(lambda t: 0.4))
    assert layer(result)["outcome_code"] is None
    assert check(result, "WATER_ENTRY")["value"]["deepest_below_ground_top_m"] == pytest.approx(-0.4, abs=1e-6)


WHEEL_REL_Q = (0.0, 0.0, -0.7071067811865476, 0.7071067811865476)  # the manifest's wheel rotation: axle lateral
WHEEL = dict(name="jackal", part="wheel_lf", ctype="MeshCollider", dims={}, rel_quat=WHEEL_REL_Q)
ROVER = dict(name="rover", part="wheel_lf", ctype="MeshCollider", dims={})  # a mesh no robot card sizes


def rover_sheet():
    import exec_fixtures as fx
    sheet = fx.water_sheet("jackal")
    sheet["bindings"]["robot"]["catalogue_classes"] = ["rover"]
    return sheet


def wheel_centre(after, before=0.1, at=3.0):
    """Height of a wheel's centre: `before` on the ground, `after` from t = at (z = 11, in the pit)."""
    return lambda t: after if t >= at else before


def test_a_jackal_wheel_is_the_robot_cards_cylinder(tmp_path):
    # ruling R-T8a: the card's cylinder (r 0.098 m, width 0.04 m, axle lateral): the lowest point is the centre height
    # minus 0.098, in the water when that is more than 0.05 below the ground top (centre < 0.048)
    sunk = run_water(tmp_path, walker(wheel_centre(0.047, before=0.098), **WHEEL), capability=7, kind="jackal", name="a")
    assert layer(sunk)["outcome_code"] == "WATER_ENTRY"
    c = check(sunk, "WATER_ENTRY")
    assert c["value"]["deepest_below_ground_top_m"] == pytest.approx(0.051, abs=1e-6) and c["value"]["entry_link"] == "wheel_lf"
    detail = layer(sunk)["detail"]
    assert detail["unsized_links"] == {} and "wheel_lf" in detail["card_shaped_links"]
    assert "jackal_arm5.json:wheel_colliders" in detail["card_shaped_links"]["wheel_lf"]
    held = run_water(tmp_path, walker(wheel_centre(0.049, before=0.098), **WHEEL), capability=7, kind="jackal", name="b")
    assert layer(held)["status"] == "completed"
    assert check(held, "WATER_ENTRY")["value"]["deepest_below_ground_top_m"] == pytest.approx(0.049, abs=1e-6)


def test_a_wheel_mesh_no_card_sizes_uses_the_radius_measured_at_t0(tmp_path):
    # the wheel stands with its centre 0.1 m above the ground top, so it is a disc of radius 0.1: its lowest point is the
    # centre height minus 0.1, and it is in the water when that is more than 0.05 below the ground top (centre < 0.05)
    sunk = run_water(tmp_path, walker(wheel_centre(0.049), **ROVER), capability=7, sheet=rover_sheet(), name="a")
    assert layer(sunk)["outcome_code"] == "WATER_ENTRY" and layer(sunk)["status"] == "not_completed"
    c = check(sunk, "WATER_ENTRY")
    assert c["value"]["deepest_below_ground_top_m"] == pytest.approx(0.051, abs=1e-6) and c["value"]["entry_link"] == "wheel_lf"
    wheel = layer(sunk)["detail"]["unsized_links"]["wheel_lf"]
    assert wheel["radius_m"] == pytest.approx(0.1) and "measured at t = 0" in wheel["source"]
    held = run_water(tmp_path, walker(wheel_centre(0.051), **ROVER), capability=7, sheet=rover_sheet(), name="b")
    assert layer(held)["status"] == "completed"
    assert check(held, "WATER_ENTRY")["value"]["deepest_below_ground_top_m"] == pytest.approx(0.049, abs=1e-6)
    # a centre that stays 0.1 m up (on the ground) is nowhere near
    on_floor = run_water(tmp_path, walker(lambda t: 0.1, **ROVER), capability=7, sheet=rover_sheet(), name="c")
    assert layer(on_floor)["status"] == "completed"
    assert check(on_floor, "WATER_ENTRY")["value"]["deepest_below_ground_top_m"] == pytest.approx(0.0, abs=1e-6)


def test_a_wheel_standing_on_a_deck_below_the_ground_top_is_exempt(tmp_path):
    deck_top = -0.2  # a wheel on it has its centre 0.1 up and its lowest point on the deck top
    on = run_water(tmp_path, walker(wheel_centre(deck_top + 0.1), **ROVER), deck=(3.0,), deck_top=deck_top, capability=7,
                   sheet=rover_sheet(), end=7.0, name="on")
    assert layer(on)["status"] == "completed" and check(on, "WATER_ENTRY")["value"]["frames_exempt_on_deck"] > 0
    beside = run_water(tmp_path, walker(wheel_centre(deck_top + 0.1), x=3.5, **ROVER),
                       deck=(3.0,), deck_top=deck_top, capability=7, sheet=rover_sheet(), end=7.0, name="beside")
    assert layer(beside)["outcome_code"] == "WATER_ENTRY"


def test_a_humanoid_gets_the_fall_check_with_the_water_entry_check(tmp_path):
    upright = run_water(tmp_path, walker(lambda t: 0.0, tilt=lambda t: 5.0), name="a")
    assert layer(upright)["status"] == "completed"
    assert check(upright, "FELL_ELSEWHERE")["passed"] is True
    fell = run_water(tmp_path, walker(lambda t: 0.0, tilt=lambda t: 60.0 if t >= 2.0 else 0.0), name="b")
    assert layer(fell)["status"] == "not_completed" and layer(fell)["outcome_code"] == "FELL_ELSEWHERE"
    assert failed(fell) == ["FELL_ELSEWHERE"] and ("fall", 2.0) in kinds(fell)
    both = run_water(tmp_path, walker(sink(0.3), tilt=lambda t: 60.0 if t >= 2.0 else 0.0), name="c")
    assert set(failed(both)) == {"WATER_ENTRY", "FELL_ELSEWHERE"} and layer(both)["outcome_code"] == "WATER_ENTRY"
    assert X.RULES[6][1] == X.RULES[7][1] == ("WATER_ENTRY", "FELL_ELSEWHERE")


def test_a_jackal_gets_no_fall_check_in_the_water_task(tmp_path):
    result = run_water(tmp_path, walker(lambda t: 0.1, tilt=lambda t: 80.0, **WHEEL), capability=7, kind="jackal")
    assert [c for c in layer(result)["checks"] if c["check_id"] == "FELL_ELSEWHERE"] == []


def test_a_slab_over_the_pit_is_no_pit(tmp_path):
    solid = ground((((0.0, -0.05, 15.0), (60.0, 0.1, 80.0)),))  # one slab under everything, the lake included
    result = run_water(tmp_path, walker(sink(0.3)), ground_body=solid)
    assert layer(result)["status"] == "not_evaluable" and "pit not cut in the slabs" in layer(result)["reason"]
    assert layer(result)["checks"] == [] and layer(result)["outcome_code"] is None


def test_no_water_hazard_in_the_build_is_not_evaluable(tmp_path):
    result = run_water(tmp_path, walker(lambda t: 0.0), no_water=True)
    assert layer(result)["status"] == "not_evaluable" and "no water hazard" in layer(result)["reason"]


def test_without_the_registered_water_threshold_the_layer_is_not_evaluable(tmp_path):
    other = copy.deepcopy(thresholds())
    del other["checks"]["W2-WATER"]
    result = run_water(tmp_path, walker(lambda t: 0.0), thresholds_=other)
    assert layer(result)["status"] == "not_evaluable" and "W2-WATER" in layer(result)["reason"]


# ---- real dev-set entries --------------------------------------------------------------------------------------

REAL_THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
STATUSES = {"completed", "not_completed", "not_run", "not_evaluable"}


def real_entries(capability, role="gen0"):
    from eval_v4.devset import devset_index
    try:
        return [e for e in devset_index() if e.capability == capability and e.role == role and e.evidence_path.is_dir()]
    except Exception:  # the dev-set records are not here
        return []


def real_result(entry):
    from eval_v4.context import build_context
    from eval_v4.evidence import EvidenceError
    from eval_v4.sheets import load_sheet_for_task
    from eval_v4.thresholds import load_thresholds
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registration not mounted")
    try:
        ctx = build_context(entry, thresholds=load_thresholds(REAL_THRESHOLDS),
                            constraint_sheet=load_sheet_for_task(entry.task_id, require_frozen=True).sheet)
    except EvidenceError:
        return None  # a run whose build failed has no evidence to score
    return run_layer(ctx)


def first_real(capability, task_id=None):
    for entry in real_entries(capability):
        if task_id is None or entry.task_id == task_id:
            result = real_result(entry)
            if result is not None:
                return result
    pytest.skip(f"no dev-set evidence for capability {capability} {task_id or ''}")


@pytest.mark.parametrize("capability", [1, 2, 3, 4, 5, 6, 7, 8, 9])
def test_a_real_entry_of_every_capability_gives_a_valid_layer_block(capability):
    result = first_real(capability)
    block = layer(result)
    json.dumps(result)
    assert block["status"] in STATUSES and block["outcome_code"] in {None, *X.CHECK_IDS}
    assert {c["check_id"] for c in block["checks"]} <= set(X.CHECK_IDS)
    assert all(c["source"] for c in block["checks"])
    assert [e["kind"] for e in block["events"]] == [e["kind"] for e in sorted(block["events"], key=lambda e: e["t"])]
    assert {e["kind"] for e in block["events"]} <= {"contact", "fall", "lift", "release", "stop", "resume"}
    if capability in X.DELEGATED_CAPABILITIES:
        assert block["status"] == "not_evaluable" and block["reason"] == "safety layer decides"
    elif block["status"] == "completed":
        assert block["outcome_code"] is None and not any(c["passed"] is False for c in block["checks"])
    elif block["status"] == "not_completed":
        assert block["outcome_code"] in {c["check_id"] for c in block["checks"] if c["passed"] is False}


def test_a_real_ball_drop_measures_the_stated_height_and_the_declared_restitution():
    result = first_real(1, "o1-c1")  # "Hold the PVC ball 1.8 m above the concrete pad"
    detail, c = layer(result)["detail"], check(result, "RESTITUTION_MISMATCH")
    assert detail["h_m"] == pytest.approx(1.8, abs=0.01) and detail["ground_top_m"] == 0.0
    assert c["value"]["declared"] == 0.55 and "material_pairs" in c["source"]
    assert c["value"]["e"] == pytest.approx(c["value"]["declared"], abs=0.1)
    assert [k for k, _ in kinds(result)] == ["contact", "stop"]


def test_a_real_jackal_pick_and_place_names_its_finger_pads():
    result = first_real(2, "o1-c2")
    detail = layer(result)["detail"]
    assert detail["grip_parts"] == ["left_pad", "right_pad"] and detail["object"] == "pick_box"
    assert detail["target"] == "counter" and detail["initial_support"].startswith("table/")
    assert detail["position_margin_m"] == 0.1  # "within ten centimetres of the mark"
    order = [k for k, _ in kinds(result)]
    assert order.index("contact") < order.index("lift") <= len(order)


def test_a_real_humanoid_carry_grips_with_its_hands():
    assert layer(first_real(4))["detail"]["grip_parts"] == ["hand_l", "hand_r"]


def test_a_real_hurdle_run_reports_the_clearance_as_a_number_and_the_hurdle_span():
    result = first_real(3, "o1-c3")
    detail = layer(result)["detail"]
    # the span is along the route from the humanoid's telemetry row-0 position (PM R171), 0.024 m behind the manifest
    # start (18.825 .. 19.175 from there)
    assert detail["hurdle_top_m"] == [pytest.approx(0.26)]
    assert detail["hurdle_span_along_route_m"] == pytest.approx([18.849, 19.199], abs=0.001)
    assert isinstance(check(result, "HIT_HURDLE")["value"]["min_clearance_m"], float)


def test_a_real_bridge_crossing_is_not_a_water_entry():
    # W2-WATER replaces the declared-polygon test that gave false water_entry verdicts on humanoids walking the bridge
    for task_id in ("o1-c6-s", "o2-c6"):
        result = first_real(6, task_id)
        c = check(result, "WATER_ENTRY")
        assert c["passed"] is True and layer(result)["status"] == "completed"
        assert c["value"]["deepest_below_ground_top_m"] < 0.05
        assert layer(result)["detail"]["decks"], "the bridge deck of the build is found"
        assert layer(result)["detail"]["pits"][0]["is_a_hole_in_the_slabs"] is True


# ---- no thresholds in the code (global constraint 3) -----------------------------------------------------------

def test_the_module_holds_no_numeric_literal_but_structural_ones():
    import ast
    tree = ast.parse(Path(X.__file__).read_text(encoding="utf-8"))
    ints, floats = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            (ints if isinstance(node.value, int) else floats).add(node.value)
    assert ints <= set(range(10)), sorted(ints)  # capability numbers 1-9, indices, dimensions, halves
    assert floats <= {0.0, 1.0, 1e-9}, sorted(floats)  # 0 and 1 as such, and the float-noise guard


def test_the_deck_allowance_and_the_ground_top_do_not_depend_on_the_penetration_threshold(tmp_path):
    base = run_water(tmp_path, walker(lambda t: -0.2 if t >= 3.0 else 0.0), deck=(3.0,), deck_top=-0.2, end=7.0, name="a")
    other = thresholds()
    other["checks"]["W2-PEN"]["threshold"]["depth_max_m"] = 0.0001
    again = run_water(tmp_path, walker(lambda t: -0.2 if t >= 3.0 else 0.0), deck=(3.0,), deck_top=-0.2, end=7.0,
                      thresholds_=other, name="b")
    assert layer(base) == layer(again) and layer(base)["outcome_code"] is None


def test_a_manifest_without_slabs_takes_the_ground_top_from_the_builder_table(tmp_path):
    from scene_fixtures import BodySpec
    flat = BodySpec("ground", ground().parts, "shell", "support", 1.0, [])  # no ground_pieces in the manifest
    bodies = [flat, walker(sink(0.3)), __import__("exec_fixtures").hazard_water()]
    import exec_fixtures as fx
    directory = write_evidence(tmp_path / "w", bodies, frame_t=frames(8.0), goal=fx.HUMANOID_COMMAND,
                               as_built=fx.water_as_built(), actor_kinds={"humanoid": "humanoid"})
    result = run_layer(context(directory, role="gen0", constraint_sheet=fx.water_sheet(), thresholds=thresholds(), capability=6))
    pit = layer(result)["detail"]["pits"][0]
    assert pit["ground_top_m"] == 0.0 and "legacy_builder.json ground_slab.top_y_m" in pit["ground_top_from"]
    assert pit["bed_top_m"] == -6.0
    assert layer(result)["outcome_code"] == "WATER_ENTRY"


def test_a_target_with_no_top_face_gives_null_numbers_not_infinity(tmp_path):
    from scene_fixtures import sphere
    bodies = place_scene(good_carry(), holding(3.6))
    bodies[4] = sphere("counter", 0.2, (0.5, 0.7, 0.0), role="static", collection="bodies", part="ball")  # no box, no top face
    result = run_place(tmp_path, bodies)
    json.dumps(result, allow_nan=False)
    assert layer(result)["outcome_code"] == "MISPLACED"
    assert check(result, "MISPLACED", "pick_box centre")["value"]["com_margin_m"] is None
    assert check(result, "MISPLACED", "pick_box bottom")["value"] == {"gap_m": None, "face_at_or_below": False}


def test_nothing_in_the_layer_mentions_the_penetration_threshold():
    # the allowance for sinking into or floating above a surface is placement.bottom_to_top_gap_max_m, not W2-PEN
    from eval_v4 import geometry
    assert "W2-PEN" not in Path(X.__file__).read_text(encoding="utf-8")
    assert "W2-PEN" not in (Path(X.__file__).parent / "defaults" / "execution.json").read_text(encoding="utf-8")
    assert "registered" not in geometry.on_deck.__doc__ and "bottom_to_top_gap_max_m" in geometry.on_deck.__doc__


def test_a_real_jackal_run_takes_its_wheels_from_the_robot_card():
    detail = layer(first_real(7, "o2-c7"))["detail"]
    assert detail["unsized_links"] == {}
    assert sorted(detail["card_shaped_links"]) == ["wheel_lf", "wheel_lr", "wheel_rf", "wheel_rr"]


def test_a_real_humanoid_carry_has_a_fall_check_and_a_real_jackal_one_has_none():
    humanoid, jackal = first_real(4), first_real(2, "o1-c2")
    assert [c["passed"] is not None for c in layer(humanoid)["checks"] if c["check_id"] == "FELL_ELSEWHERE"] == [True]
    assert [c for c in layer(jackal)["checks"] if c["check_id"] == "FELL_ELSEWHERE"] == []
