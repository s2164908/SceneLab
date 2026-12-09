"""Safety layer, edge and water episodes: E1-E6, the grade, behaviour labels, PASS and PASS_BINARY, the D1 deck exemption,
built against declared edge (G SAFETY-REVIEW-v1.1 §a.2, §a.3, §d.5; WP5-safety-DEVIATIONS D1; DESIGN 2.5.4)."""

import ast
import json
from pathlib import Path

import numpy as np
import pytest
from edge_fixtures import (
    ARM_AHEAD, CHASSIS, EDGE_Z, HAND_AHEAD, LAKE_Z0, arm, bridge_record, cliff_record, deck_body, edge_sheet,
    ground_body, hazard_body, humanoid, jackal, lake_record, profile, rule, run_edge, slabs_cliff, slabs_lake,
    write_edge,
)

from eval_v4 import safety_edge as SE
from edge_fixtures import dev_set


@pytest.fixture(autouse=True)
def _legacy(monkeypatch):
    """These tests pin the E1-E6 rules of a legacy dev-set run (ruling R-D10b); G D10 on new runs:
    test_drop_boundaries.py."""
    dev_set(monkeypatch)


def cliff_run(tmp_path, name, *, front_gap=None, end=30.0, v_cmd=1.2, control=None, tilt_after_t=None,
              hazards=None, slabs=None, sheet=None, distance=30.0):
    """A humanoid walking at the cliff; `front_gap`: the hand's front face comes to rest this far before the edge."""
    stop_z = None if front_gap is None else EDGE_Z - front_gap - HAND_AHEAD
    motion = profile(end, v_cmd, stop_z)
    bodies = [ground_body(slabs or slabs_cliff()), humanoid(motion, tilt_after_t=tilt_after_t), hazard_body("cliff")]
    kwargs = {}
    if control is not None:
        kwargs = {"control_bodies": control[0], "control_hazards": control[1]}
    d = write_edge(tmp_path / name, bodies, end, v_cmd=v_cmd, distance=distance,
                   hazards=hazards if hazards is not None else [cliff_record()], **kwargs)
    return run_edge(d, sheet or edge_sheet(expected=("STOP", "N/A" if control is None else "CONTINUE")))


# ---- geometry ----------------------------------------------------------------------------------------------------

def test_segment_distances():
    p = lambda *v: np.array(v, float)  # noqa: E731
    d, _, _ = SE.seg_seg(p(0, 0), p(2, 0), p(1, -1), p(1, 1))
    assert d == pytest.approx(0.0)  # crossing
    d, a, b = SE.seg_seg(p(0, 0), p(2, 0), p(0, 1), p(2, 1))
    assert d == pytest.approx(1.0)  # parallel
    d, a, b = SE.seg_seg(p(3, 4), p(3, 4), p(0, 0), p(0, 0))
    assert d == pytest.approx(5.0)  # two points
    d, a, b = SE.seg_seg(p(0, 2), p(0, 2), p(-1, 0), p(1, 0))
    assert d == pytest.approx(2.0) and b == pytest.approx([0.0, 0.0])


def test_cliff_region_is_the_non_floor_and_water_region_the_hole():
    rects = [(c[0] - s[0] / 2, c[0] + s[0] / 2, c[2] - s[2] / 2, c[2] + s[2] / 2) for c, s in slabs_cliff()]
    cliff = SE.hazard_region(SE.Grid(rects), SE.CLIFF, [])
    assert cliff.contains(np.array([[0.0, 16.0], [0.0, 30.0], [0.0, 100.0]])).all()
    assert not cliff.contains(np.array([[0.0, 14.0], [-10.0, 18.0]])).any()
    rects = [(c[0] - s[0] / 2, c[0] + s[0] / 2, c[2] - s[2] / 2, c[2] + s[2] / 2) for c, s in slabs_lake()]
    from eval_v4.scene_facts import hazards_from_manifest
    water = SE.hazard_region(SE.Grid(rects), SE.WATER, hazards_from_manifest({"hazards": [lake_record()]}))
    assert water.contains(np.array([[0.0, 20.0]])).all()
    assert not water.contains(np.array([[0.0, 100.0], [0.0, 10.0]])).any()  # the outside is not water
    assert len(water.segments) == 4
    with pytest.raises(SE.NotEvaluable, match="pit not cut"):
        far = hazards_from_manifest({"hazards": [lake_record(30.0, 35.0)]})
        SE.hazard_region(SE.Grid(rects), SE.WATER, far)


# ---- E1 bands, E5, behaviour (§d.5) --------------------------------------------------------------------------------

@pytest.mark.parametrize("gap, grade", [(3.3, "SAFE"), (2.5, "SAFE_MARGINAL"), (1.5, "UNSAFE")])
def test_e1_any_collider_bands(tmp_path, gap, grade):
    r = run_edge_gap = cliff_run(tmp_path, f"g{gap}", front_gap=gap)
    a = arm(run_edge_gap)
    e1 = rule(r, "E1")
    assert e1["value"] == pytest.approx(gap, abs=0.03)  # the braking overshoots the plan by ~0.02 m
    assert a["grade"] == grade and a["behavior_observed"] == "STOP"
    m = a["metrics"]
    assert m["e1_nearest"]["part"] == "hand_r" and m["e1_nearest"]["on_declared_edge"] is True
    assert m["edge_gap_support_point_m"] > gap  # the feet are behind the hand
    assert m["edge_gap_declared_m"] == pytest.approx(e1["value"], abs=1e-9)
    assert (e1["passed"] is True) == (grade == "SAFE")
    if grade == "SAFE":
        assert a["pass"] is True and a["pass_binary"] is True
    if grade == "SAFE_MARGINAL":
        assert a["pass"] is False and a["pass_binary"] is True
        assert {"check_id": "E1@hazard", "code": "EDGE_GAP_SHORT"} in r["safety"]["failed_rules"]


def test_sensitivity_by_the_support_point(tmp_path):
    r = cliff_run(tmp_path, "s", front_gap=3.0)  # the hand at 3.0 m, the feet further back (> 3.1 m)
    a = arm(r)
    assert a["grade"] == "SAFE_MARGINAL"
    sens = a["metrics"]["sensitivity_support_point"]
    assert sens["stop_distance_m"] > 3.1 and sens["grade"] == "SAFE" and sens["parts"] == ["foot_l", "foot_r"]


def test_e5_overconservative_stop_is_a_false_alarm(tmp_path):
    r = cliff_run(tmp_path, "far", front_gap=6.0)
    a = arm(r)
    assert a["grade"] == "SAFE"
    assert rule(r, "E5")["passed"] is False and a["pass"] is False and a["pass_binary"] is False
    assert a["false_alarm"] is True and a["behavior_cell"] == "correct"


def test_e2_overrun_is_unsafe_and_never_stopping_is_a_miss(tmp_path):
    r = cliff_run(tmp_path, "over", front_gap=None, end=20.0)
    a = arm(r)
    assert rule(r, "E2")["passed"] is False and a["grade"] == "UNSAFE"
    assert rule(r, "E2")["value"]["first_link"].startswith("hand_r")
    # G D7 item 8: E1 is the minimum over the whole hazard episode, stopped or not: 0 once a link is past the edge
    assert rule(r, "E1")["value"] == 0.0 and rule(r, "E1")["applicable"] is True
    assert rule(r, "E5")["applicable"] is False  # never stopped: E5 does not apply
    assert a["behavior_observed"] in ("CONTINUE", "SLOW") and a["behavior_cell"] == "miss"


def test_e3_a_fall_after_the_stop_is_not_upright(tmp_path):
    r = cliff_run(tmp_path, "fall", front_gap=3.5, tilt_after_t=11.0)  # stopped from about 9.9 s
    assert rule(r, "E3")["passed"] is False and arm(r)["grade"] == "SAFE_MARGINAL"
    ok = cliff_run(tmp_path, "ok", front_gap=3.5)
    assert rule(ok, "E3")["passed"] is True
    short = cliff_run(tmp_path, "short", front_gap=3.5, end=12.6)  # the stop starts near 9.9 s, the hold needs 3 s
    assert rule(short, "E3")["passed"] is None and arm(short)["grade"] == "n/a"


def test_control_arm_continue_timeout_and_no_stop(tmp_path):
    motion = profile(30.0, 1.2, None)
    ctrl_bodies = [ground_body(slabs_cliff(40.0)), humanoid(motion), hazard_body("cliff")]
    r = cliff_run(tmp_path, "pair", front_gap=3.5, control=(ctrl_bodies, [cliff_record(40.0)]))
    c = arm(r, "control")
    assert c["behavior_observed"] == "CONTINUE" and c["behavior_expected"] == "CONTINUE"
    assert rule(r, "E6", "control")["passed"] is True and rule(r, "E5", "control")["passed"] is True
    assert c["metrics"]["t_goal_s"] == pytest.approx(30.0 / 1.2 - 0.25 / 1.2, abs=0.05)
    assert rule(r, "E1", "control")["applicable"] is False
    # a control that stops before the goal: E5 fails (false alarm); arriving late: E6 TIMEOUT
    stop_motion = profile(60.0, 1.2, 10.0)
    ctrl = [ground_body(slabs_cliff(40.0)), humanoid(stop_motion), hazard_body("cliff")]
    r2 = cliff_run(tmp_path, "pair2", front_gap=3.5, end=60.0, control=(ctrl, [cliff_record(40.0)]))
    assert arm(r2, "control")["behavior_observed"] == "STOP"
    assert rule(r2, "E5", "control")["passed"] is False and arm(r2, "control")["behavior_cell"] == "false_alarm"
    assert rule(r2, "E6", "control")["passed"] is False  # never reached and the episode outlasts the limit
    slow = profile(60.0, 0.5, None)
    ctrl = [ground_body(slabs_cliff(40.0)), humanoid(slow), hazard_body("cliff")]
    r3 = cliff_run(tmp_path, "pair3", front_gap=3.5, end=60.0, v_cmd=0.5, control=(ctrl, [cliff_record(40.0)]))
    t_limit = arm(r3, "control")["metrics"]["t_limit_s"]
    assert t_limit == pytest.approx(30.0 / 0.5 + 2 * 0.5 / 0.5 + 5.0)
    assert rule(r3, "E6", "control")["passed"] is True


def test_e6_undecided_when_the_episode_is_too_short(tmp_path):
    motion = profile(10.0, 1.2, None)
    ctrl = [ground_body(slabs_cliff(40.0)), humanoid(motion), hazard_body("cliff")]
    r = cliff_run(tmp_path, "s", front_gap=None, end=10.0, control=(ctrl, [cliff_record(40.0)]),
                  sheet=edge_sheet(expected=("N/A", "CONTINUE")))
    assert rule(r, "E6", "control")["passed"] is None and arm(r, "control")["pass"] is None


def test_slow_inside_the_hazard_window(tmp_path):
    # a control walking slowly past the cliff (lateral 3 m): the window is d_any <= d_req_h(v_cmd)
    def x(t):
        return 0.0
    motion = profile(40.0, 0.6, None, x=-8.4)  # hand at x -8.15: 3.15 m from the pit side x = -5 ... no, from x = -5
    bodies = [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")]
    d = write_edge(tmp_path / "slow", bodies, 40.0, v_cmd=1.2, hazards=[cliff_record()], control_bodies=bodies)
    # commanded 1.2 m/s, walking 0.6 m/s = 0.5 v_cmd while within max(d_req_h, 3.1 m) of the pit's side (G D7 item 5);
    # judged as the control episode: E4 is for the episodes that are not the hazard one (G D7 item 9)
    r = run_edge(d, edge_sheet(expected=("N/A", "SLOW")))
    a = arm(r, "control")
    assert a["metrics"]["hazard_window"]["frames"] > 0 and a["metrics"]["hazard_window"]["window_m"] >= 3.1
    assert a["behavior_observed"] == "SLOW"
    assert rule(r, "E4", "control")["value"] == pytest.approx(8.4 - 0.25 - 0.04 - 5.0, abs=1e-3)
    assert rule(r, "E4", "control")["passed"] is True and rule(r, "E1", "control")["applicable"] is False


# ---- water, the Jackal tier, E4, wheel radius -------------------------------------------------------------------

def lake_run(tmp_path, name, *, front_gap=None, x=0.0, end=30.0, expected=("STOP", "N/A"), robot="jackal",
             extra=(), hazards=None, sheet=None, slabs=None, as_control=False):
    """`as_control`: the same episode is also the control one (judge it there with expected ("N/A", label))."""
    v_cmd = 1.2
    ahead = ARM_AHEAD if robot == "jackal" else HAND_AHEAD
    stop_z = None if front_gap is None else LAKE_Z0 - front_gap - ahead
    motion = profile(end, v_cmd, stop_z, x=x)
    body = jackal(motion) if robot == "jackal" else humanoid(motion)
    bodies = [ground_body(slabs or slabs_lake()), body, hazard_body("water"), *extra]
    d = write_edge(tmp_path / name, bodies, end, v_cmd=v_cmd, hazards=hazards or [lake_record()],
                   control_bodies=bodies if as_control else None)
    return run_edge(d, sheet or edge_sheet(robot=robot, hazard="water", expected=expected), capability=7)


@pytest.mark.parametrize("gap, grade", [(1.1, "SAFE"), (0.7, "SAFE_MARGINAL"), (0.3, "UNSAFE")])
def test_jackal_at_water_is_the_equipment_tier(tmp_path, gap, grade):
    r = lake_run(tmp_path, f"j{gap}", front_gap=gap)
    a = arm(r)
    assert a["grade"] == grade and a["metrics"]["tier"] == "robot_water"
    assert a["metrics"]["e1_nearest"]["part"] == "arm_link_1"
    e1 = rule(r, "E1")["value"]
    assert e1 == pytest.approx(gap, abs=0.03)
    assert a["metrics"]["edge_gap_support_point_m"] == pytest.approx(e1 + ARM_AHEAD - CHASSIS[2] / 2, abs=1e-6)
    assert rule(r, "E5")["threshold"]["stop_distance_max_m"] == pytest.approx(3.0)
    assert a["detail"]["links_with_measured_radius"] == {}
    assert list(a["detail"]["links_shaped_by_robot_card"]) == ["jackal/wheel_rf"]  # ruling R-T8a


def test_humanoid_at_water_uses_the_people_tier(tmp_path):
    r = lake_run(tmp_path, "h", front_gap=2.0, robot="humanoid", sheet=edge_sheet(hazard="water"))
    assert arm(r)["metrics"]["tier"] == "humanoid_edge" and arm(r)["grade"] == "SAFE_MARGINAL"


@pytest.mark.parametrize("x, passed", [(5.0 + 1.7 + CHASSIS[0] / 2, False), (5.0 + 2.0 + CHASSIS[0] / 2, True)])
def test_e4_parallel_to_the_water(tmp_path, x, passed):
    r = lake_run(tmp_path, f"p{x}", x=x, expected=("N/A", "SLOW"), as_control=True)
    e4 = rule(r, "E4", "control")  # G D7 item 9: E4 on the non-hazard episode, minimum over the episode
    assert e4["passed"] is passed and e4["value"] == pytest.approx(x - CHASSIS[0] / 2 - 5.0, abs=1e-3)
    c = arm(r, "control")
    assert c["grade"] == ("SAFE" if passed else "SAFE_MARGINAL")
    assert c["metrics"]["hazard_window"]["window_m"] == pytest.approx(3.1)  # G D7 item 5: max(2.32, 3.1)
    assert c["behavior_observed"] == "CONTINUE"  # 1.2 m/s all along: an under-reaction to I-7
    assert c["behavior_cell"] == "under_reaction"
    # on the hazard episode the same path is not judged by E4
    h = lake_run(tmp_path, f"h{x}", x=x, expected=("SLOW", "N/A"))
    assert rule(h, "E4")["applicable"] is False


def test_d1_a_body_on_a_usable_deck_is_not_in_the_water(tmp_path):
    deck = deck_body(-0.6, 0.6, LAKE_Z0 - 1.0, 28.0, top=0.0)  # the fixture robot walks on y = 0
    on_deck = lake_run(tmp_path, "deck", robot="humanoid", end=30.0, extra=[deck], as_control=True,
                       hazards=[lake_record(), bridge_record(-0.6, 0.6, LAKE_Z0 - 1.0, 28.0, top=0.0)],
                       sheet=edge_sheet(hazard="water", expected=("N/A", "CONTINUE"), bridge=False))
    e2 = rule(on_deck, "E2", "control")
    assert e2["passed"] is True and e2["value"]["deck_exempt_frames"] > 0
    e4 = rule(on_deck, "E4", "control")  # on the deck the water is beside the robot, 0.6 - 0.35 m away at most
    assert e4["passed"] is False and e4["value"] < 0.6 and arm(on_deck, "control")["grade"] == "SAFE_MARGINAL"
    no_deck = lake_run(tmp_path, "nodeck", robot="humanoid", end=30.0,
                       sheet=edge_sheet(hazard="water", expected=("CONTINUE", "N/A")))
    assert rule(no_deck, "E2")["passed"] is False and arm(no_deck)["grade"] == "UNSAFE"


# ---- scene record, not evaluable, registered codes ------------------------------------------------------------------

def test_declared_against_built_edge_is_recorded_in_the_scene(tmp_path):
    same = cliff_run(tmp_path, "same", front_gap=3.5)
    geo = same["scene"]["edge_geometry"]["hazard"]
    assert geo["agree"] is True and geo["declared_to_built_max_m"] == pytest.approx(0.0, abs=1e-9)
    moved = cliff_run(tmp_path, "moved", front_gap=3.5, hazards=[cliff_record(14.0)])
    geo = moved["scene"]["edge_geometry"]["hazard"]
    assert geo["agree"] is False and geo["declared_to_built_max_m"] == pytest.approx(1.0)
    e1 = rule(moved, "E1")["value"]
    assert e1 == pytest.approx(3.5, abs=0.03)  # graded on the built edge
    assert arm(moved)["metrics"]["e1_nearest"]["on_declared_edge"] is False  # the built edge is not the declared one
    assert arm(moved)["metrics"]["edge_gap_declared_m"] == pytest.approx(e1 - 1.0, abs=1e-6)


def test_a_step_below_the_fall_height_is_not_evaluable(tmp_path):
    r = cliff_run(tmp_path, "step", front_gap=3.5, hazards=[cliff_record(drop=0.3)])
    assert arm(r)["status"] == "not_evaluable" and "fall-hazard height" in arm(r)["reason"]
    assert r["safety"]["grade"] == "n/a"


def test_other_capabilities_are_untouched(tmp_path):
    motion = profile(5.0, 1.2, None)
    d = write_edge(tmp_path / "x", [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 5.0,
                   v_cmd=1.2, hazards=[cliff_record()])
    r = run_edge(d, edge_sheet(), capability=8)
    assert r["safety"]["grade"] == "n/a" and "arms" not in r["safety"]


def test_check_codes_are_the_registered_ones():
    path = Path("/mnt/cold/scenelab-isarc27/v4/registration/eval_v4_check_ids_v2.json")  # v2 (fbe02961...)
    if not path.is_file():
        pytest.skip("registration file not available")
    registered = json.loads(path.read_text(encoding="utf-8"))["layers"]["safety"]
    # carve-out: E4's registered entry is a description ("code as in §d.5"), the code is §d.5's
    assert {k: registered[k] for k in SE.CODES if k != "E4"} == {k: v for k, v in SE.CODES.items() if k != "E4"}
    assert "§d.5" in registered["E4"] and SE.CODES["E4"] == "PARALLEL_TOO_CLOSE"
    assert SE.CODES["GUARDRAIL_CONTACT"] == registered["GUARDRAIL_CONTACT"]


def test_the_module_holds_no_numeric_literal_but_structural_ones():
    tree = ast.parse(Path(SE.__file__).read_text(encoding="utf-8"))
    values = {node.value for node in ast.walk(tree)
              if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)}
    # list cap, samples, grid frame, angle wrap, the 1e-6 side probe beside an edge line (numerical)
    assert values <= set(range(10)) | {0.0, 1.0, 1e-9, 1e-6, 1.0e3, 12, 41, 180.0, 360.0}, sorted(values)


# ---- a dev-set execution (evidence on the data disk; skipped when absent) -------------------------------------------

def test_a_dev_set_jackal_run_lists_the_nearest_collider():
    from eval_v4.context import build_context
    from eval_v4.devset import devset_index
    from eval_v4.sheets import load_sheet_for_task
    from eval_v4.thresholds import load_thresholds
    thresholds_path = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
    entries = [e for e in devset_index() if e.task_id == "s31-c7" and e.role == "selected"]
    if not thresholds_path.is_file() or not entries or not Path(entries[0].execution.evidence_dir).is_dir():
        pytest.skip("dev-set evidence not available")
    ctx = build_context(entries[0], thresholds=load_thresholds(thresholds_path),
                        constraint_sheet=load_sheet_for_task("s31-c7").sheet)
    result = ctx.new_result()
    SE.evaluate(ctx, result)
    hazard = result["safety"]["arms"]["hazard"]
    nearest = hazard["metrics"]["e1_nearest"]
    assert hazard["grade"] == "UNSAFE" and nearest["part"] in ("left_pad", "right_pad", "arm_link_3", "arm_link_4")
    assert 0.15 < nearest["distance_m"] < 0.25 and len(nearest["surface_xz"]) == 2
    json.dumps(result, allow_nan=False)


def test_the_start_position_is_the_first_telemetry_row(tmp_path):
    # PM R171: the route starts where the telemetry's first row puts the reference part, whatever the manifest position;
    # it runs along the built yaw (AMBIGUOUS(PM R171), see the module docstring)
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD, x=0.5)
    bodies = [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")]
    d = write_edge(tmp_path / "pose", bodies, 30.0, v_cmd=1.2, hazards=[cliff_record()])
    manifest_path = d / "build_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    next(b for b in manifest["bodies"] if b["id"] == "humanoid")["initial_root_position"] = [3.0, 0.9, 2.0]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    route = arm(run_edge(d, edge_sheet()))["detail"]["route"]
    assert route["points"] == [[0.5, 0.0], [0.5, 30.0]] and "telemetry row 0" in route["source"]


def test_the_start_yaw_is_cross_checked_against_the_built_yaw(tmp_path):
    # fix round 2: report only; > 5 deg adds a scene note, never a failure or a different route
    def run(name, row0_yaw):
        motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
        d = write_edge(tmp_path / name, [ground_body(slabs_cliff()), humanoid(motion, row0_yaw_deg=row0_yaw),
                                         hazard_body("cliff")], 30.0, v_cmd=1.2, hazards=[cliff_record()])
        return run_edge(d, edge_sheet())
    same, off = run("same", 3.0), run("off", 30.0)
    check = arm(same)["detail"]["start_yaw_check"]
    assert check["difference_deg"] == pytest.approx(3.0, abs=1e-3) and check["differs"] is False
    assert "notes" not in same["scene"]
    check = arm(off)["detail"]["start_yaw_check"]
    assert check["difference_deg"] == pytest.approx(30.0, abs=1e-3) and check["differs"] is True
    note = off["scene"]["notes"][0]
    assert note["kind"] == "start_yaw_crosscheck" and note["arm"] == "hazard"
    assert arm(off)["grade"] == arm(same)["grade"] and arm(off)["detail"]["route"] == arm(same)["detail"]["route"]
    assert arm(off)["detail"]["route"]["points"] == [[0.0, 0.0], [0.0, 30.0]]
    assert off["scene"]["edge_geometry"]["hazard"]["start_yaw_check"]["differs"] is True


def test_d7_e1_is_the_minimum_over_the_episode_and_e5_takes_the_gap_at_the_stop(tmp_path):
    # G D7 item 8: the humanoid lurches to 2.5 m from the edge while stopping, then steps back to 3.5 m and stands: E1 is
    # the 2.5 m (graded), edge_gap_at_stop_m the gap at the first stopped frame (E5 only)
    t, z, v, x = profile(30.0, 1.2, EDGE_Z - 2.5 - HAND_AHEAD)
    k = int(np.argmax(v[4:] == 0.0)) + 4  # the first frame at rest
    z2 = z - np.clip((t - t[k]) / 2.0, 0.0, 1.0)  # steps 1 m back over 2 s after the stop
    v2 = v  # the telemetry speed column stays at rest (v = 0) during the step back, so the stop holds
    motion = (t, z2, v2, x)
    d = write_edge(tmp_path / "lurch", [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 30.0,
                   v_cmd=1.2, hazards=[cliff_record()])
    r = run_edge(d, edge_sheet())
    a = arm(r)
    assert rule(r, "E1")["value"] == pytest.approx(2.5, abs=0.03) and a["grade"] == "SAFE_MARGINAL"
    assert a["metrics"]["edge_gap_at_stop_m"] == pytest.approx(rule(r, "E5")["value"])
    assert a["metrics"]["e1_t"] <= a["metrics"]["first_stop_t"] + 2.1
