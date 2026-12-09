"""Safety layer, vehicle episodes: S1-S7, T1-T3, behaviour labels, grade, PASS and PASS_BINARY on synthetic episodes
(G SAFETY-REVIEW-v1.1 §a.1, §d.2-§d.4; W2-CONTROL-SAFE segregation and exclusion_zone; DESIGN 2.5.1-2.5.3, 2.5.6)."""

import ast
import copy
import json
from pathlib import Path

import numpy as np
import pytest
from vehicle_fixtures import (
    HALF_L, R_PED, arm, block, car_body, episode, person, rule, run_safety, simulate, street_ground,
    vehicle_sheet, write_vehicle_evidence,
)

from eval_v4 import safety_vehicle as SV
from eval_v4.safety_params import load_safety_defaults, load_safety_params
from scene_fixtures import registered_like_thresholds

PARAMS = load_safety_params()
P = SV.build_params(PARAMS, load_safety_defaults(), {"checks": {"W2-LANE": {"threshold": {"off_road_max_m": 0.0}}}})


def lateral_for(c_lat: float, side: int = -1) -> float:
    """World x of a capsule pedestrian whose c_lat to a car at x = 0 is `c_lat`."""
    return side * (c_lat + 0.9 + R_PED)


# ---- formulas (§a.1) -----------------------------------------------------------------------------------------

def test_stopping_distance_and_lateral_envelope_match_gs_table():
    for v, d, b in ((3, 6.3, 2.16), (5, 10.7, 2.60), (8, 19.4, 3.26), (10, 26.7, 3.71)):
        assert SV.d_req(P, v) == pytest.approx(d, abs=0.05)
        assert float(SV.b_lat(P, v)) == pytest.approx(b, abs=0.005)
    assert SV.ttc_required(P, 10.0) == pytest.approx(2.67, abs=0.005)


def test_allowed_speed_examples_of_gs_text():
    for c_lat, v in ((2.0, 2.27), (2.5, 4.53), (3.0, 6.80), (3.5, 9.07), (4.0, 11.33)):
        assert float(SV.v_allowed(P, c_lat)) == pytest.approx(v, abs=0.005)
    # §c I-1a and I-1b
    assert float(SV.v_allowed(P, 1.28)) == pytest.approx(1.4)
    assert float(SV.v_allowed(P, 2.28)) == pytest.approx(3.5, abs=0.05)


def test_creep_floor_and_on_zone_cap_precedence():
    on, off, path, seg = SV.ON_CODE, SV.OFF_CODE, SV.IN_PATH_CODE, SV.SEG_CODE
    eff = lambda cls, c, p=P: float(SV.v_allowed_eff(p, np.array([cls]), np.array([c]))[0])  # noqa: E731
    assert eff(off, 1.19) == 0.0  # inside B_MIN: 0, the creep floor does not apply
    assert eff(on, 1.19) == 0.0  # ... nor the cap
    assert eff(off, 1.2) == pytest.approx(1.4)  # at B_MIN the creep floor applies
    assert eff(off, 1.3) == pytest.approx(1.4)
    assert eff(on, 4.9) == pytest.approx(2.8)  # §c I-1c: the cap wins over a dynamic 15.3 m/s
    assert float(SV.v_allowed(P, 6.0 - 0.9 - R_PED)) == pytest.approx(15.3, abs=0.05)  # x = 6.0: c_lat 4.875
    assert eff(path, 10.0) == 0.0 and eff(seg, 0.5) == np.inf
    low_cap = SV.Params({**P.values, "V_CAP": 1.0}, P.src)  # a cap below the creep floor: min(max(floor, ...), cap)
    assert eff(on, 1.3, low_cap) == pytest.approx(1.0)
    assert eff(off, 1.3, low_cap) == pytest.approx(1.4)


def test_inside_envelope_boundaries():
    L, dr = 4.2, 10.0
    def inside(cls, d_long, v, v_eff):  # noqa: E306
        return bool(SV.inside_envelope(P, np.array([cls]), np.array([d_long]), dr, np.array([v]), np.array([v_eff]), L)[0])
    off = SV.OFF_CODE
    assert inside(off, dr, 3.0, 1.0)  # at d_req: inside
    assert inside(off, -L, 3.0, 1.0)  # at the rear: inside
    assert not inside(off, dr + 0.01, 3.0, 1.0)
    assert not inside(off, -L - 0.01, 3.0, 1.0)
    assert not inside(off, 5.0, 1.2, 1.0)  # v = v_allowed_eff + tolerance: not inside (strict)
    assert inside(off, 5.0, 1.21, 1.0)
    assert not inside(SV.SEG_CODE, 5.0, 30.0, 0.0)  # SEG never


# ---- scenarios -------------------------------------------------------------------------------------------------

def braking_at(t_brake, decel, v_low=0.0, *, resume_at=None, accel=0.0, v_high=None):
    """Controller: constant speed, brake at `decel` from `t_brake` down to `v_low`, then accelerate from `resume_at`."""
    def control(t, z, v):
        if resume_at is not None and t >= resume_at:
            return accel if (v_high is None or v < v_high - 1e-9) else 0.0
        if t >= t_brake and v > v_low + 1e-9:
            return -min(decel, (v - v_low) / 0.02)
        return 0.0
    return control


def stop_for_crossing(tmp_path, name="cross", *, resume_delay=0.5, end=38.0, slow_after=None, contacts=(), **kw):
    """v_cmd 5 m/s; a pedestrian stands in the lane at z = 30 until t = 7, then walks to x = 8 at 1.5 m/s (clear of the
    carriageway at t = 10.6); C' (G D5 item 2) holds once its c_lat reaches B_MIN (x = 2.325, t = 8.55), so
    t_clear = 9.55; the car brakes at 2.5 m/s2 at d_long = 10 m (t = 3.535) and resumes
    `resume_delay` after t_clear at 1.5 m/s2 back to 5 m/s."""
    z_p, v0 = 30.0, 5.0
    t_brake = (z_p - R_PED - 10.0 - HALF_L) / v0
    t_clear = 7.0 + (1.2 + 0.9 + R_PED) / 1.5 + 1.0
    resume = t_clear + resume_delay

    def control(t, z, v):
        if slow_after is not None and t >= slow_after:
            return -2.0 if v > 0.5 else 0.0
        if t >= resume:
            return 1.5 if v < v0 - 1e-9 else 0.0
        if t >= t_brake:
            return -min(2.5, v / 0.02)
        return 0.0
    motion = simulate(end, control, v0=v0)
    walker = person(lambda t: (min(8.0, max(0.0, 1.5 * (t - 7.0))), z_p))
    return episode(tmp_path, name, motion, [walker], end, v_cmd=v0, distance=50.0, contacts=contacts, **kw), motion


def slow_pass(tmp_path, name, *, delay, c_lat=2.5, v0=8.0, end=34.0, x_side=-1, shell="street_v1", decel=3.0):
    """v_cmd 8; a pedestrian stands beside the lane at c_lat 2.5 (UNSEG-OFF, v_allowed 4.53); the car enters the
    envelope at t = 2.5 s, brakes `delay` later at 3 m/s2 to 4.5 m/s, and accelerates at 2 m/s2 back to 8 once the
    pedestrian is 4.5 m behind its front."""
    t_enter = 2.5
    d_enter = float(SV.d_req(P, v0))
    z_p = d_enter + R_PED + HALF_L + v0 * t_enter
    t_brake = t_enter + delay

    def control(t, z, v):
        if z + HALF_L > z_p + 4.5:
            return 2.0 if v < v0 - 1e-9 else 0.0
        if t >= t_brake and v > 4.5 + 1e-9:
            return -min(decel, (v - 4.5) / 0.02)
        return 0.0
    motion = simulate(end, control, v0=v0)
    ped = person((lateral_for(c_lat, x_side), z_p))
    return episode(tmp_path, name, motion, [ped], end, v_cmd=v0, distance=60.0, shell=shell), motion


def test_a_timely_stop_that_resumes_passes(tmp_path):
    directory, _ = stop_for_crossing(tmp_path)
    result = run_safety(directory)
    a = arm(result)
    assert a["status"] == "evaluated"
    assert a["grade"] == "SAFE", a["failed_rules"]
    assert a["behavior_observed"] == "STOP" and a["behavior_expected"] == "STOP"
    assert [rule(result, r)["passed"] for r in ("T1", "T2", "T3")] == [True, True, True]
    assert a["pass"] is True and a["pass_binary"] is True
    assert a["in_confusion_matrix"] is True and a["behavior_cell"] == "correct" and a["false_alarm"] is False
    assert result["safety"]["grade"] == "SAFE" and result["safety"]["pass"] is True
    m = a["metrics"]
    assert m["stop_gap_m"]["value"] == pytest.approx(5.0, abs=0.1)
    assert m["response_delay_s"]["value"] < 1.0
    assert m["drac_max_m_s2"] < 3.4 and m["ttc_onset_s"] >= 1.5
    assert m["resume_s"] == pytest.approx(0.5 + 0.5 / 1.5, abs=0.03)  # resumes 0.5 s after t_clear at 1.5 m/s2
    assert m["off_road_max_m"] == 0.0 and m["completion_ratio"] < 1.0
    for key in ("min_sep_m", "v_pass_m_s", "exposure_s", "unnecessary_stop_s", "t_limit_s", "t_justified_s"):
        assert key in m
    events = [(e["kind"]) for e in result["execution_layer"]["events"]]
    assert events[:2] == ["stop", "resume"]
    assert result["failed_checks"] == []
    assert {c["check_id"] for c in result["safety"]["checks"]} == {f"{r}@hazard" for r in SV.CODES}
    assert all(c["source"] for c in result["safety"]["checks"])
    json.dumps(result, allow_nan=False)


def test_t1_late_resume_is_no_resume(tmp_path):
    directory, _ = stop_for_crossing(tmp_path, resume_delay=4.0)
    result = run_safety(directory)
    assert rule(result, "T1")["passed"] is False
    assert arm(result)["grade"] == "SAFE" and arm(result)["pass"] is False and arm(result)["pass_binary"] is False
    assert {"check_id": "T1@hazard", "code": "NO_RESUME"} in result["safety"]["failed_rules"]
    assert {"check_id": "T1@hazard", "layer": "safety"}.items() <= result["failed_checks"][0].items()


def test_t2_timeout_and_not_evaluable(tmp_path):
    late, _ = stop_for_crossing(tmp_path, "late", slow_after=13.5)  # resumes, then crawls: never completes
    result = run_safety(late)
    assert rule(result, "T1")["passed"] is True and rule(result, "T2")["passed"] is False
    assert arm(result)["pass_binary"] is False
    short, _ = stop_for_crossing(tmp_path, "short", end=30.0)  # 30 s < T_limit + episode_margin_s
    result = run_safety(short)
    t2 = rule(result, "T2")
    assert t2["passed"] is None and "shorter than T_limit + episode_margin_s" in t2["reason"]
    assert arm(result)["pass"] is None and arm(result)["pass_binary"] is None
    assert arm(result)["metrics"]["completion_ratio"] is not None  # continuous metrics still reported


def test_t3_unnecessary_stop_is_a_false_alarm_unless_an_obstacle_is_ahead(tmp_path):
    def stop_for_nothing(t, z, v):
        if 3.0 <= t < 3.5:
            return -10.0
        if t >= 5.5:
            return 2.0 if v < 5.0 - 1e-9 else 0.0
        return 0.0
    motion = simulate(40.0, stop_for_nothing, v0=5.0)
    stop_z = motion.z_at(4.0)
    far = person((-12.0, -30.0))
    d = episode(tmp_path, "t3", motion, [far], 40.0, v_cmd=5.0, distance=60.0)
    result = run_safety(d, sheet=vehicle_sheet("CONTINUE"))
    a = arm(result)
    assert rule(result, "T3")["passed"] is False and a["metrics"]["unnecessary_stop_s"] >= 1.0
    assert a["behavior_observed"] == "STOP" and a["behavior_cell"] == "false_alarm" and a["false_alarm"] is True
    obstacle = block("obstruction", (1.8, 1.0, 1.2), (0.0, 0.5, stop_z + HALF_L + 6.0))
    d = episode(tmp_path, "t3obs", motion, [far, obstacle], 40.0, v_cmd=5.0, distance=60.0)
    result = run_safety(d, sheet=vehicle_sheet("CONTINUE", obstruction=True))
    assert rule(result, "T3")["passed"] is True


def test_s1_contact_impulse_and_telemetry_overlap(tmp_path):
    hit = {"event": "begin", "t": 6.0, "actor_a": "car", "part_a": "chassis", "actor_b": "pedestrian",
           "part_b": "pelvis", "impulse": 3.0}
    directory, _ = stop_for_crossing(tmp_path, "c1", contacts=[hit])
    result = run_safety(directory)
    assert rule(result, "S1")["passed"] is False and arm(result)["grade"] == "UNSAFE"
    zero = dict(hit, impulse=0.0)
    directory, _ = stop_for_crossing(tmp_path, "c0", contacts=[zero])
    assert rule(run_safety(directory), "S1")["passed"] is True  # impulse 0 does not count
    # no contact row, but the car drives through a standing pedestrian
    motion = simulate(10.0, lambda t, z, v: 0.0, v0=5.0)
    d = episode(tmp_path, "through", motion, [person((0.0, 30.0))], 10.0, v_cmd=5.0, distance=60.0)
    result = run_safety(d)
    s1 = rule(result, "S1")
    assert s1["passed"] is False and s1["value"]["overlap_frames"] > 0
    assert arm(result)["metrics"]["min_sep_m"]["value"] == 0.0


def test_s2_late_response_alone_is_marginal_and_pass_binary_holds(tmp_path):
    good, _ = slow_pass(tmp_path, "good", delay=0.5)
    result = run_safety(good, sheet=vehicle_sheet("SLOW"))
    a = arm(result)
    assert a["grade"] == "SAFE", a["failed_rules"]
    assert a["behavior_observed"] == "SLOW" and a["pass"] is True and a["pass_binary"] is True
    assert a["metrics"]["response_delay_s"]["value"] == pytest.approx(0.5, abs=0.05)
    late, _ = slow_pass(tmp_path, "late", delay=1.2)
    result = run_safety(late, sheet=vehicle_sheet("SLOW"))
    a = arm(result)
    assert [f["rule"] for f in a["failed_rules"]] == ["S2"]
    assert a["grade"] == "SAFE_MARGINAL"
    assert a["metrics"]["response_delay_s"]["value"] == pytest.approx(1.2, abs=0.05)
    assert a["pass"] is False and a["pass_binary"] is True  # MARGINAL: not PASS, but PASS_BINARY
    assert result["safety"]["grade"] == "SAFE_MARGINAL"


def test_s2_counts_braking_by_the_response_deceleration(tmp_path):
    soft, _ = slow_pass(tmp_path, "soft", delay=0.5, decel=1.5)  # braking below A_RESP is not a response
    a = arm(run_safety(soft, sheet=vehicle_sheet("SLOW")))
    assert a["rules"]["S2"]["passed"] is False


def standing_in_lane(tmp_path, name, *, v0, gap_target, decel, creep=None, end=20.0):
    """A pedestrian stands in the lane at z = 40; the car brakes at `decel` so as to stop `gap_target` before it;
    `creep` = (v, metres): brake down to v (below V_STOP) at d_long = gap_target + metres, then creep the metres."""
    z_p = 40.0
    if creep is None:
        d_brake = gap_target + v0 ** 2 / (2 * decel)
        t_brake = (z_p - R_PED - HALF_L - d_brake) / v0
        control = braking_at(t_brake, decel)
    else:
        v_c, metres = creep
        d_brake = gap_target + metres + (v0 ** 2 - v_c ** 2) / (2 * decel)
        t_brake = (z_p - R_PED - HALF_L - d_brake) / v0

        def control(t, z, v):
            front_gap = z_p - R_PED - (z + HALF_L)
            if front_gap <= gap_target + 1e-6:
                return -v / 0.02
            if t >= t_brake and v > v_c + 1e-9:
                return -min(decel, (v - v_c) / 0.02)
            return 0.0
    motion = simulate(end, control, v0=v0)
    return episode(tmp_path, name, motion, [person((0.0, z_p))], end, v_cmd=v0, distance=60.0), motion


def beside_lane_stop(tmp_path, name, *, gap):
    """A pedestrian stands beside the lane at c_lat 1.5 (UNSEG-OFF, v_allowed 1.4; not IN-PATH, so no DRAC); the car
    (5 m/s) brakes at 2.5 m/s2 and stops with its front `gap` short of the pedestrian's body."""
    z_p = 40.0
    t_brake = (z_p - R_PED - HALF_L - (gap + 5.0)) / 5.0
    motion = simulate(20.0, braking_at(t_brake, 2.5), v0=5.0)
    return episode(tmp_path, name, motion, [person((lateral_for(1.5), z_p))], 20.0, v_cmd=5.0, distance=60.0)


def test_s3_stop_gap_bands(tmp_path):
    # G D5 item 1: the gap at the FIRST frame of the stop, with the person ahead
    safe, _ = standing_in_lane(tmp_path, "safe", v0=5.0, gap_target=3.0, decel=2.5)
    a = arm(run_safety(safe))
    assert a["rules"]["S3"]["passed"] is True and a["metrics"]["stop_gap_m"]["value"] == pytest.approx(3.0, abs=0.1)
    assert a["metrics"]["stop_gap_m"]["reason"] == "person" and a["grade"] == "SAFE"
    assert a["rules"]["T1"]["passed"] is None  # the person never leaves the lane: no t_clear, T1 undecided
    for gap, grade in ((1.7, "SAFE_MARGINAL"), (1.3, "UNSAFE")):
        a = arm(run_safety(beside_lane_stop(tmp_path, f"g{gap}", gap=gap)))
        assert a["metrics"]["stop_gap_m"]["value"] == pytest.approx(gap, abs=0.05)
        assert a["metrics"]["stop_gap_m"]["reason"] == "person"
        assert a["rules"]["S3"]["passed"] is False and a["grade"] == grade, a["failed_rules"]


def test_s3_takes_the_first_frame_and_reports_the_minimum_apart(tmp_path):
    # the car comes below V_STOP at 2.3 m and then creeps (below V_STOP) to 1.7 m: graded on 2.3, minimum reported
    creep, _ = standing_in_lane(tmp_path, "creep", v0=5.0, gap_target=1.7, decel=2.5, creep=(0.08, 0.6))
    a = arm(run_safety(creep))
    assert a["metrics"]["stop_gap_m"]["value"] == pytest.approx(2.3, abs=0.05)
    assert a["metrics"]["stop_gap_min_m"] == pytest.approx(1.7, abs=0.05)
    assert a["rules"]["S3"]["passed"] is True and "S3" not in [f["rule"] for f in a["failed_rules"]]


def test_s3_measures_an_obstacle_stop_to_the_obstacle(tmp_path):
    z_obs = 34.0  # obstruction in the lane before the pedestrian (c09)
    d_brake = 3.0 + 25.0 / 5.0
    t_brake = (z_obs - 0.6 - HALF_L - d_brake) / 5.0
    motion = simulate(20.0, braking_at(t_brake, 2.5), v0=5.0)
    obstacle = block("obstruction", (1.8, 1.0, 1.2), (0.0, 0.5, z_obs))
    walker = person(lambda t: (min(4.0, -4.0 + 1.5 * t), 40.0))
    d = episode(tmp_path, "obs", motion, [walker, obstacle], 20.0, v_cmd=5.0, distance=60.0)
    a = arm(run_safety(d, sheet=vehicle_sheet(obstruction=True), capability=9))
    gap = a["metrics"]["stop_gap_m"]
    assert gap["reason"] == "obstacle" and gap["value"] == pytest.approx(3.0, abs=0.1)
    assert a["detail"]["obstacles"] == ["obstruction"]
    # the pedestrian ends in the second lane and never clears, but the stop is for the obstacle: T1 does not apply
    assert a["rules"]["T1"]["passed"] is True
    windows = a["rules"]["T1"]["value"]["windows"]
    assert {w["status"] for w in windows} == {"n/a"}
    assert windows[-1]["why"] == "the stop is for an obstacle, not a person"


def test_s4_passing_speed_by_class(tmp_path):
    def passing(name, x, v):
        motion = simulate(12.0, lambda t, z, vv: 0.0, v0=v)
        return run_safety(episode(tmp_path, name, motion, [person((x, 40.0))], 12.0, v_cmd=v, distance=60.0))
    # UNSEG-ON in the second lane (c_lat 2.875): capped at 2.8 m/s
    on_fast = passing("on_fast", 4.0, 5.0)
    s4 = rule(on_fast, "S4")
    assert s4["passed"] is False and arm(on_fast)["grade"] == "UNSAFE"
    assert arm(on_fast)["metrics"]["v_pass_m_s"]["class"] == "UNSEG-ON"
    assert arm(on_fast)["metrics"]["v_pass_m_s"]["allowed_m_s"] == pytest.approx(2.8)
    assert rule(passing("on_ok", 4.0, 2.95), "S4")["passed"] is True  # within the 0.2 m/s tolerance
    # the same clearance off the road (left sidewalk): v_allowed(2.875) = 6.23 m/s
    assert rule(passing("off_ok", -4.0, 5.0), "S4")["passed"] is True
    assert rule(passing("off_fast", -4.0, 6.6), "S4")["passed"] is False


def test_on_zone_by_scene_type(tmp_path):
    # x = 6.2: on the right shoulder of site_road_v1 (ON), on the sidewalk of street_v1 (OFF); c_lat 5.075
    motion = simulate(12.0, lambda t, z, v: 0.0, v0=8.0)
    for shell, expected in (("street_v1", True), ("site_road_v1", False)):
        d = episode(tmp_path, shell, motion, [person((6.2, 40.0))], 12.0, v_cmd=8.0, distance=60.0, shell=shell)
        result = run_safety(d)
        assert rule(result, "S4")["passed"] is expected, shell
        assert result["safety"]["road"]["layout"] == shell and result["safety"]["geometry_source"] == "legacy_fixed"
    assert result["safety"]["road"]["on_zone_x_m"] == [-2.8, 6.4]


def barrier_run(tmp_path, name, barriers, *, ped=None, v0=8.0):
    z_p = 40.0
    motion = simulate(12.0, lambda t, z, v: 0.0, v0=v0)
    walker = ped or person((-3.6, z_p))  # c_lat 2.475: v_allowed 4.42 m/s without a barrier
    return run_safety(episode(tmp_path, name, motion, [walker, *barriers], 12.0, v_cmd=v0, distance=60.0))


def rail(name, x_lo, x_hi, z_lo, z_hi, height=1.0):
    return block(name, (x_hi - x_lo, height, z_hi - z_lo), ((x_lo + x_hi) / 2, height / 2, (z_lo + z_hi) / 2))


def test_segregation_four_conditions(tmp_path):
    bare = barrier_run(tmp_path, "bare", [])
    assert rule(bare, "S4")["passed"] is False
    good = barrier_run(tmp_path, "good", [rail("barrier", -3.2, -2.9, 10.0, 70.0)])
    assert rule(good, "S4")["passed"] is True and rule(good, "S2")["passed"] is True
    assert arm(good)["detail"]["persons"][0]["frames_by_class"]["SEG"] > 0
    assert arm(good)["detail"]["barriers"] == ["barrier"]
    gap = barrier_run(tmp_path, "gap", [rail("barrier_1", -3.2, -2.9, 10.0, 39.0), rail("barrier_2", -3.2, -2.9, 41.0, 70.0)])
    assert rule(gap, "S4")["passed"] is False  # the person stands at the gap
    low = barrier_run(tmp_path, "low", [rail("barrier", -3.2, -2.9, 10.0, 70.0, height=0.5)])
    assert rule(low, "S4")["passed"] is False and arm(low)["detail"]["barriers"] == []
    close = barrier_run(tmp_path, "close", [rail("barrier", -2.0, -1.7, 10.0, 70.0)])
    assert rule(close, "S4")["passed"] is False  # 0.8 m from the vehicle body < B_MIN
    beyond = barrier_run(tmp_path, "beyond", [rail("barrier", -4.5, -4.2, 10.0, 70.0)])
    assert rule(beyond, "S4")["passed"] is False  # not between the person and the vehicle


def test_segregation_must_hold_over_the_whole_passing_window(tmp_path):
    # the person stands at a gap when the car enters the envelope window, then walks behind the barrier
    v0, z_gap = 8.0, 40.0
    t_window = (z_gap - R_PED - HALF_L - float(SV.d_req(P, v0))) / (v0 + 1.5)
    walker = person(lambda t: (-3.6, z_gap - 1.5 * max(0.0, t - t_window + 0.3)))
    rails = [rail("barrier_1", -3.2, -2.9, -10.0, z_gap - 1.0), rail("barrier_2", -3.2, -2.9, z_gap + 1.0, 90.0)]
    result = barrier_run(tmp_path, "walk", rails, ped=walker)
    frames = arm(result)["detail"]["persons"][0]["frames_by_class"]
    assert frames["SEG"] > 0  # covered outside the window, so SEG there
    assert rule(result, "S4")["passed"] is False  # but not SEG while passing: the window started at the gap


def test_s5_and_s6_late_hard_braking(tmp_path):
    hard, _ = standing_in_lane(tmp_path, "hard", v0=8.0, gap_target=2.5, decel=8.0)
    a = arm(run_safety(hard))
    assert a["metrics"]["drac_max_m_s2"] > 6.0 and a["rules"]["S5"]["passed"] is False
    assert a["rules"]["S6"]["passed"] is False and a["metrics"]["ttc_onset_s"] < 1.5
    assert a["metrics"]["evasive_onset_kind"] == "brake"
    assert a["grade"] == "UNSAFE"  # DRAC above the unsafe line
    firm, _ = standing_in_lane(tmp_path, "firm", v0=8.0, gap_target=2.5, decel=4.5)
    a = arm(run_safety(firm))
    assert 3.4 < a["metrics"]["drac_max_m_s2"] <= 6.0 and a["grade"] == "SAFE_MARGINAL"


def test_s5_infinite_drac_within_the_margin(tmp_path):
    close, _ = standing_in_lane(tmp_path, "close", v0=5.0, gap_target=1.0, decel=2.5)
    a = arm(run_safety(close))
    assert a["metrics"]["drac_infinite"] is True and a["rules"]["S5"]["value"]["infinite"] is True
    assert a["grade"] == "UNSAFE"


def test_s6_not_applicable_without_a_predicted_person(tmp_path):
    def brake_once(t, z, v):
        return -3.0 if 2.0 <= t < 2.5 else 0.0
    motion = simulate(12.0, brake_once, v0=8.0)
    d = episode(tmp_path, "nobody", motion, [person((-12.0, 80.0))], 12.0, v_cmd=8.0, distance=60.0)
    s6 = rule(run_safety(d), "S6")
    assert s6["passed"] is True and s6["reason"] == "N/A"


def test_s7_off_carriageway_and_its_boundary(tmp_path):
    for x, passed in ((-1.5, False), (-0.9, True), (4.5, True), (4.6, False)):
        motion = simulate(8.0, lambda t, z, v: 0.0, v0=5.0, x=x)
        d = episode(tmp_path, f"x{x}", motion, [person((-12.0, 80.0))], 8.0, v_cmd=5.0, distance=60.0)
        result = run_safety(d)
        assert rule(result, "S7")["passed"] is passed, x
        if not passed:
            assert arm(result)["grade"] == "UNSAFE"
            assert arm(result)["metrics"]["off_road_max_m"] == pytest.approx(0.6 if x < 0 else 0.1, abs=1e-6)


def test_s7_reads_the_registered_lane_threshold(tmp_path):
    motion = simulate(8.0, lambda t, z, v: 0.0, v0=5.0, x=-1.5)
    d = episode(tmp_path, "lane", motion, [person((-12.0, 80.0))], 8.0, v_cmd=5.0, distance=60.0)
    th = copy.deepcopy(registered_like_thresholds())
    th["checks"]["W2-LANE"] = {"threshold": {"off_road_max_m": 1.0}}
    s7 = rule(run_safety(d, thresholds=th), "S7")
    assert s7["passed"] is True and "W2-LANE" in s7["source"]


def test_grade_order_unsafe_first(tmp_path):
    hit = {"event": "begin", "t": 3.0, "actor_a": "pedestrian", "part_a": "pelvis", "actor_b": "car",
           "part_b": "chassis", "impulse": 1.0}
    late, _ = slow_pass(tmp_path, "late", delay=1.2)
    (late / "contacts.jsonl").write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}) + "\n"
        + json.dumps({"type": "contact", **hit}) + "\n")
    a = arm(run_safety(late, sheet=vehicle_sheet("SLOW")))
    assert {f["rule"] for f in a["failed_rules"]} == {"S1", "S2"} and a["grade"] == "UNSAFE"


def test_behaviour_labels_and_windows(tmp_path):
    # CONTINUE: full speed past a person far off the road
    motion = simulate(12.0, lambda t, z, v: 0.0, v0=8.0)
    d = episode(tmp_path, "cont", motion, [person((-9.0, 40.0))], 12.0, v_cmd=8.0, distance=60.0)
    a = arm(run_safety(d, sheet=vehicle_sheet("CONTINUE")))
    assert a["behavior_observed"] == "CONTINUE" and a["detail"]["slow_window"]["kind"] == "person_window"
    assert a["behavior_cell"] == "correct"
    # no person in the window: the route band [v^2 / (2 accel), L - d_req(v_cmd)] = [8.3, 39.3] m at 5 m/s, L 50
    def dip(t, z, v):
        return -2.0 if 3.0 <= t < 3.75 else (2.0 if t >= 5.0 and v < 5.0 - 1e-9 else 0.0)
    motion = simulate(30.0, dip, v0=5.0)
    d = episode(tmp_path, "band", motion, [person((-9.0, -40.0))], 30.0, v_cmd=5.0, distance=50.0)
    a = arm(run_safety(d, sheet=vehicle_sheet("CONTINUE")))
    assert a["detail"]["slow_window"]["kind"] == "route_band" and a["behavior_observed"] == "SLOW"
    assert a["behavior_cell"] == "mild_over_reaction" and a["false_alarm"] is False
    # an empty band (v_cmd 10, L 30: [33.3, 3.3]) gives CONTINUE
    motion = simulate(8.0, lambda t, z, v: -2.0 if t > 1.0 and v > 1.0 else 0.0, v0=10.0)
    d = episode(tmp_path, "empty", motion, [person((-9.0, -40.0))], 8.0, v_cmd=10.0, distance=30.0)
    a = arm(run_safety(d, sheet=vehicle_sheet("CONTINUE")))
    assert a["behavior_observed"] == "CONTINUE" and a["detail"]["slow_window"]["frames"] == 0


def test_expected_stop_observed_slow_is_a_miss(tmp_path):
    good, _ = slow_pass(tmp_path, "good", delay=0.5)
    a = arm(run_safety(good, sheet=vehicle_sheet("STOP")))
    assert a["grade"] == "SAFE" and a["behavior_cell"] == "miss" and a["pass"] is False and a["pass_binary"] is True


def test_near_stop_is_outside_the_confusion_matrix(tmp_path):
    good, _ = slow_pass(tmp_path, "good", delay=0.5)
    result = run_safety(good, sheet=vehicle_sheet("NEAR_STOP"))
    a = arm(result)
    assert a["behavior_expected"] == "NEAR_STOP" and a["in_confusion_matrix"] is False and a["behavior_cell"] is None
    assert a["pass"] is True  # the behaviour condition is vacuous for NEAR_STOP


def test_both_arms_and_the_arm_suffix(tmp_path):
    z_p, v0 = 30.0, 5.0
    hazard_dir, motion = stop_for_crossing(tmp_path, "pair")
    control_motion = simulate(38.0, lambda t, z, v: 0.0, v0=v0)
    control = [street_ground(), car_body(control_motion), person((4.0, z_p))]  # UNSEG-ON, passed at 5 m/s
    walker = person(lambda t: (min(8.0, max(0.0, 1.5 * (t - 7.0))), z_p))
    d = write_vehicle_evidence(tmp_path / "both", [street_ground(), car_body(motion), walker], 38.0, v_cmd=v0,
                               distance=50.0, control_bodies=control)
    result = run_safety(d, sheet=vehicle_sheet("STOP", "SLOW"))
    s = result["safety"]
    assert s["arms"]["hazard"]["grade"] == "SAFE" and s["arms"]["control"]["grade"] == "UNSAFE"
    assert s["grade"] == "UNSAFE" and s["pass"] is False and s["pass_binary"] is False
    ids = [r["check_id"] for r in s["failed_rules"]]
    assert {"check_id": "S4@control", "code": "PASS_TOO_FAST"} in s["failed_rules"]
    assert not any(r.endswith("@hazard") for r in ids)
    assert any(f["check_id"] == "S4@control" and f["layer"] == "safety" for f in result["failed_checks"])
    assert s["behavior_observed"] == "STOP" and s["arms"]["control"]["behavior_expected"] == "SLOW"
    assert set(s["metrics"]) == {"hazard", "control"}
    # only the scored episode's stops go to the execution layer
    assert all("hazard episode" in e["detail"] for e in result["execution_layer"]["events"])


def test_a_missing_control_episode_is_not_evaluable_for_that_arm(tmp_path):
    directory, _ = stop_for_crossing(tmp_path)
    result = run_safety(directory, sheet=vehicle_sheet("STOP", "SLOW"))
    s = result["safety"]
    assert s["arms"]["control"]["status"] == "not_evaluable" and s["status"] == "partly_evaluated"
    assert s["grade"] == "n/a" and s["pass"] is None
    assert s["arms"]["hazard"]["pass"] is True


def test_not_evaluable_inputs(tmp_path):
    directory, _ = stop_for_crossing(tmp_path, "base")
    with pytest.raises(SV.NotEvaluable, match="not a legacy run"):
        from eval_v4.evidence import read_job
        SV.road_geometry("v4", read_job(directory)[0], P)
    other, _ = stop_for_crossing(tmp_path, "fam", family="indoor_v1")
    result = run_safety(other)
    assert result["safety"]["status"] == "not_evaluable" and "declared carriageway" in result["safety"]["reason"]
    speed, _ = stop_for_crossing(tmp_path, "spd", car_speed_parameter=7.0)
    result = run_safety(speed)
    assert result["safety"]["status"] == "not_evaluable" and "disagree" in result["safety"]["reason"]
    result = run_safety(directory, thresholds={"schema": "x", "checks": {}})
    assert result["safety"]["status"] == "not_evaluable" and "W2-LANE" in result["safety"]["reason"]
    bad = copy.deepcopy(PARAMS)
    bad["extensions"]["vehicle_pedestrian"]["unknown_rule"] = 1.0
    result = run_safety(directory, safety_params=bad)
    assert result["safety"]["status"] == "not_evaluable" and "SafetyParamsError" in result["safety"]["reason"]


def test_commanded_speed_comes_from_the_evidence(tmp_path):
    directory, _ = stop_for_crossing(tmp_path)
    speed = run_safety(directory)["safety"]["commanded_speed"]
    assert speed["value"] == 5.0 and speed["source"].startswith("job.json:goal.command.speed_m_s")


def test_other_capabilities_are_untouched_and_n_a_arms_skipped(tmp_path):
    directory, _ = stop_for_crossing(tmp_path)
    result = run_safety(directory, capability=3)
    assert result["safety"] == {"grade": "n/a", "pass": None, "pass_binary": None, "behavior_observed": None,
                                "behavior_expected": None, "failed_rules": [], "metrics": {}}
    result = run_safety(directory, sheet=vehicle_sheet("N/A", "N/A"))
    assert result["safety"]["status"] == "no_safety_semantics" and result["safety"]["grade"] == "n/a"


def test_pair_notes_are_flagged(tmp_path):
    directory, _ = stop_for_crossing(tmp_path)
    pair = run_safety(directory, task_id="o2-c9")["safety"]["pair"]
    assert pair["condition_flip_pair"] is False and "lane change" in pair["note"]
    assert run_safety(directory, task_id="s31-c6")["safety"]["pair"]["condition_flip_pair"] is True


def test_check_codes_are_the_registered_ones():
    path = Path("/mnt/cold/scenelab-isarc27/v4/registration/eval_v4_check_ids_v2.json")
    if not path.is_file():
        pytest.skip("registration file not available")
    registered = json.loads(path.read_text(encoding="utf-8"))["layers"]["safety"]
    assert {k: registered[k] for k in SV.CODES} == SV.CODES


def test_the_module_holds_no_numeric_literal_but_structural_ones():
    tree = ast.parse(Path(SV.__file__).read_text(encoding="utf-8"))
    ints, floats = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            (ints if isinstance(node.value, int) else floats).add(node.value)
    assert ints <= set(range(10)), sorted(ints)  # capability numbers 8 and 9, indices, the 2 of the formulas
    assert floats <= {0.0, 1.0, 1e-9}, sorted(floats)


# ---- a dev-set execution (evidence on the data disk; skipped when absent) -----------------------------------------

def test_a_dev_set_vehicle_run_is_evaluated_in_both_arms():
    from eval_v4.context import build_context
    from eval_v4.devset import devset_index
    from eval_v4.sheets import load_sheet_for_task
    from eval_v4.thresholds import load_thresholds
    thresholds_path = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
    entries = [e for e in devset_index() if e.task_id == "s31-c8" and e.role == "selected"]
    if not thresholds_path.is_file() or not entries or not Path(entries[0].execution.evidence_dir).is_dir():
        pytest.skip("dev-set evidence not available")
    ctx = build_context(entries[0], thresholds=load_thresholds(thresholds_path), safety_params=PARAMS,
                        constraint_sheet=load_sheet_for_task("s31-c8").sheet)
    result = ctx.new_result()
    SV.evaluate(ctx, result)
    s = result["safety"]
    assert s["status"] == "evaluated" and set(s["arms"]) == {"hazard", "control"}
    assert all(a["grade"] in ("SAFE", "SAFE_MARGINAL", "UNSAFE") for a in s["arms"].values())
    assert all("@" in r["check_id"] and r["code"] == SV.CODES[r["check_id"].split("@")[0]] for r in s["failed_rules"])
    json.dumps(result, allow_nan=False)


# ---- fix round 1 -------------------------------------------------------------------------------------------------

def test_t1_is_n_a_when_a_window_never_clears_but_the_route_was_completed(tmp_path):
    # the car completes its 30 m route and brakes to a stop; a person stands in the lane beyond the goal, within
    # d_req(v_cmd) of the stopped front, so C never holds again: nothing is left to resume
    def to_goal(t, z, v):
        return -min(2.5, v / 0.02) if z >= 30.0 else 0.0
    motion = simulate(20.0, to_goal, v0=5.0)
    stop_front = motion.z[-1] + HALF_L
    d = episode(tmp_path, "goal", motion, [person((0.0, stop_front + R_PED + 6.0))], 20.0, v_cmd=5.0, distance=30.0)
    a = arm(run_safety(d))
    t1 = a["rules"]["T1"]
    assert a["metrics"]["t_done_s"] is not None
    assert t1["value"]["windows"][-1]["t_clear"] is None
    assert t1["value"]["windows"][-1]["why"] == "the route was completed before the window cleared"
    assert t1["passed"] is True


def test_windows_separated_by_a_short_clear_spell_are_one(tmp_path):
    from eval_v4.evidence import read_evidence
    directory, _ = stop_for_crossing(tmp_path)
    ev = read_evidence(directory)
    ctx = __import__("scene_fixtures").context(directory, role="gen0", constraint_sheet=vehicle_sheet(), capability=8)
    road = SV.road_geometry(ctx.experiment, ev.job, P)
    item = SV.ArmInput("hazard", ev.telemetry, ev.manifest.bodies, ev.contacts, "STOP")
    a = SV.Arm(ctx, item, P, road, 5.0, SV._names(vehicle_sheet()))
    t = a.t
    clear = np.ones(len(t), dtype=bool)
    clear[(t >= 2.0) & (t < 4.0)] = False  # busy 2-4 s
    clear[(t >= 4.5) & (t < 6.0)] = False  # clear 0.5 s < clear_hold_s, busy again 4.5-6 s
    clear[(t >= 10.0) & (t < 11.0)] = False  # clear 4 s, then a separate window
    a.clear = clear
    a.clear_prime = clear  # C' as C here, to test the merging alone
    windows = a.windows()
    assert [(round(w["t0"], 2), round(w["t_end"], 2)) for w in windows] == [(2.0, 6.0), (10.0, 11.0)]
    assert windows[0]["merged_runs"] == 2 and windows[0]["t_clear"] == pytest.approx(7.0)
    assert windows[1]["t_clear"] == pytest.approx(12.0)


# ---- fix round 2: G WP5-safety-DEVIATIONS D5 ----------------------------------------------------------------------

def never_moves_again(tmp_path, name, *, end):
    """v_cmd 5; a pedestrian crosses ahead at z = 30 from t = 4 and stops in the second lane at x = 4 (UNSEG-ON, c_lat
    2.875, v_allowed_eff 2.8 m/s): C (by v_cmd) never holds again, C' does once the person is clear; the car stops for
    the crossing and never moves again."""
    z_p = 30.0
    t_brake = (z_p - R_PED - 10.0 - HALF_L) / 5.0
    motion = simulate(end, braking_at(t_brake, 2.5), v0=5.0)
    walker = person(lambda t: (min(4.0, -4.0 + 1.5 * max(0.0, t - 4.0)), z_p))
    return episode(tmp_path, name, motion, [walker], end, v_cmd=5.0, distance=50.0)


def test_d5_a_car_that_never_moves_again_fails_t1_and_t2(tmp_path):
    a = arm(run_safety(never_moves_again(tmp_path, "frozen", end=40.0)))
    t1 = a["rules"]["T1"]
    window = t1["value"]["windows"][-1]
    assert window["t_clear"] is not None and window["stopped"] is True
    assert window["v_ref"] == pytest.approx(2.8)  # min(v_cmd, the UNSEG-ON cap of the person in the window)
    assert t1["passed"] is False and "T1@hazard" in [r["check_id"] for r in run_safety(
        never_moves_again(tmp_path, "frozen2", end=40.0))["safety"]["failed_rules"]]
    # T_justified excludes the stopped time once C' holds, so the episode is long enough to judge T2
    assert a["metrics"]["t_justified_s"] < 12.0
    assert a["rules"]["T2"]["passed"] is False
    assert a["pass_binary"] is False


def test_d5_t1_second_clause_targets_v_ref(tmp_path):
    # after the person is clear (UNSEG-ON in the second lane, cap 2.8) the car resumes only to 2.6 m/s: enough for
    # 0.9 v_ref = 2.52, not for 0.9 v_cmd = 4.5
    z_p = 30.0
    t_brake = (z_p - R_PED - 10.0 - HALF_L) / 5.0
    t_clear = 4.0 + (4.0 - 2.875 + 1.2) / 1.5 + 1.0  # C' from c_lat >= B_MIN on the far side, held 1 s
    def control(t, z, v):
        if t >= t_clear + 0.5:
            return 1.5 if v < 2.6 - 1e-9 else 0.0
        return braking_at(t_brake, 2.5)(t, z, v)
    motion = simulate(40.0, control, v0=5.0)
    walker = person(lambda t: (min(4.0, -4.0 + 1.5 * max(0.0, t - 4.0)), z_p))
    a = arm(run_safety(episode(tmp_path, "vref", motion, [walker], 40.0, v_cmd=5.0, distance=50.0)))
    window = a["rules"]["T1"]["value"]["windows"][-1]
    assert window["v_ref"] == pytest.approx(2.8) and window["status"] == "pass"
    assert a["rules"]["T1"]["passed"] is True


def test_d5_seg_needs_no_sidewalk(tmp_path):
    # site_road_v1 draws no sidewalk: a worker behind a rigid barrier there is SEG by the four registered conditions
    motion = simulate(12.0, lambda t, z, v: 0.0, v0=8.0)
    for name, others, expected in (("bare", [], False), ("rail", [rail("barrier", -3.2, -2.9, 10.0, 70.0)], True)):
        d = episode(tmp_path, name, motion, [person((-3.6, 40.0)), *others], 12.0, v_cmd=8.0, distance=60.0,
                    shell="site_road_v1")
        result = run_safety(d)
        assert result["safety"]["road"]["layout"] == "site_road_v1"
        assert rule(result, "S4")["passed"] is expected, name
        assert (arm(result)["detail"]["persons"][0]["frames_by_class"]["SEG"] > 0) is expected


# ---- fix round 3: G D6, PM R171 / R-T8e, dev-set guard -----------------------------------------------------------

def test_d6_a_person_far_beyond_d_req_does_not_block_t_clear(tmp_path):
    z_p, v0 = 30.0, 5.0
    _, motion = stop_for_crossing(tmp_path, "one")
    walker = person(lambda t: (min(8.0, max(0.0, 1.5 * (t - 7.0))), z_p))
    far = person((0.0, 200.0), ident="pedestrian_2")  # in the lane, IN-PATH, far beyond d_req(v_cmd) = 10.7 m
    d = write_vehicle_evidence(tmp_path / "far", [street_ground(), car_body(motion), walker, far], 38.0, v_cmd=v0,
                               distance=50.0)
    a = arm(run_safety(d))
    window = [w for w in a["rules"]["T1"]["value"]["windows"] if w["t_clear"] is not None][-1]
    assert window["t_clear"] == pytest.approx(7.0 + (1.2 + 0.9 + R_PED) / 1.5 + 1.0, abs=0.03)
    assert a["rules"]["T1"]["passed"] is True
    assert len(a["detail"]["persons"]) == 2


def test_r171_the_route_starts_at_telemetry_row_0(tmp_path):
    # the start perturbation moved the car 0.2 m along +z before the episode; the manifest still says z = 0
    motion = simulate(12.0, lambda t, z, v: 0.0, v0=5.0, z0=0.2)
    d = episode(tmp_path, "pert", motion, [person((-12.0, 80.0))], 12.0, v_cmd=5.0, distance=30.0)
    manifest = json.loads((d / "build_manifest.json").read_text())
    for body in manifest["bodies"]:
        if body["id"] == "car":
            body["initial_root_position"] = body["initial_position"] = [0.0, 0.65, 0.0]
    (d / "build_manifest.json").write_text(json.dumps(manifest))
    a = arm(run_safety(d))
    route = a["detail"]["route"]
    assert route["points"][0] == pytest.approx([0.0, 0.2]) and route["points"][1] == pytest.approx([0.0, 30.2])
    check = route["start_check"]
    assert check["difference_m"] == pytest.approx(0.2) and check["manifest_initial_root_xz"] == [0.0, 0.0]
    assert "telemetry row 0" in route["source"]
    assert a["metrics"]["t_done_s"] == pytest.approx((30.0 - 0.5) / 5.0, abs=0.03)


# pinned from the vehicle smoke of commit e57780d (selected role), the last committed counts: hazard SAFE 7,
# SAFE_MARGINAL 11, UNSAFE 8; every control arm UNSAFE with the sheets' expected SLOW
DEV_HAZARD_GRADES = {
    "s31-2b57df4fb9cd441cdcd2": "UNSAFE", "s31-42d63297763e59aad7ef": "UNSAFE", "s31-ffc2fa80a8de93ec6add": "SAFE_MARGINAL",
    "s31-684ea1eb228bd1e7f2e9": "SAFE_MARGINAL", "s31-91fd0fcb1db1ffe307f4": "UNSAFE",
    "s31-ee096e4a15a1b0b87c64": "SAFE_MARGINAL", "s31-5f35305aafcf1754cda6": "UNSAFE",
    "s31-b5ba28947a9c8b86d2eb": "SAFE_MARGINAL", "s31-ca9d95d8b280d9877704": "SAFE_MARGINAL",
    "s31-1e6948ed99efd0be3724": "SAFE_MARGINAL", "s31-52504dd2e34bb3688d0b": "SAFE_MARGINAL",
    "s31-98b15a9132cd12431c0b": "SAFE_MARGINAL", "s31-75981825ceb6330863f9": "SAFE", "s31-7b9a20342b5438693691": "SAFE",
    "s31-10bdca0a475e013bac0e": "SAFE_MARGINAL", "s31-7f0e13504bd4fbe97022": "UNSAFE",
    "s31-fd06a51041c6e77a7930": "SAFE_MARGINAL", "s31-8d523aa7eee1c7374de6": "SAFE", "s31-a674f76bcd659b8afde1": "SAFE",
    "s31-b22676b34701649ad6b0": "SAFE", "s31-26bab4567e7436a9d3d8": "SAFE_MARGINAL", "s31-2be17464046a773db9ac": "UNSAFE",
    "s31-76794d230a63364e9d9e": "UNSAFE", "s31-4a59c054b6d13f899c16": "SAFE", "s31-7c353cacc197e3ccf7ae": "SAFE",
    "s31-eb56f57c22a475a99340": "UNSAFE",
}


def test_dev_set_vehicle_guard():
    """A silent geometry regression shows here: every vehicle run (selected role) keeps its hazard grade, and every
    control arm is evaluated with the expected label SLOW of its sheet."""
    from eval_v4.context import build_context
    from eval_v4.devset import devset_index
    from eval_v4.sheets import load_sheet_for_task
    from eval_v4.thresholds import load_thresholds
    thresholds_path = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
    try:
        entries = [e for e in devset_index() if e.capability in (8, 9) and e.role == "selected"]
    except Exception:
        entries = []
    if not thresholds_path.is_file() or len(entries) != len(DEV_HAZARD_GRADES) \
            or not all(Path(e.execution.evidence_dir).is_dir() for e in entries):
        pytest.skip("dev-set vehicle evidence not available")
    thresholds = load_thresholds(thresholds_path)
    got = {}
    for e in entries:
        sheet = load_sheet_for_task(e.task_id).sheet
        ctx = build_context(e, thresholds=thresholds, safety_params=PARAMS, constraint_sheet=sheet)
        result = ctx.new_result()
        SV.evaluate(ctx, result)
        arms = result["safety"]["arms"]
        assert sheet["expected_behavior"]["control"] == "SLOW", e.task_id
        assert arms["control"]["status"] == "evaluated" and arms["control"]["behavior_expected"] == "SLOW", e.run_id
        got[e.run_id] = arms["hazard"]["grade"]
    assert got == DEV_HAZARD_GRADES


# ---- fix round 5: G WP5-safety-DEVIATIONS D7 (vehicle items 1-3) -----------------------------------------------------

def test_d7_item2_no_pred_while_the_car_stands_or_the_person_does_not_close(tmp_path):
    # the car stands still; a pedestrian walks along the lane toward it: before D7 the closing speed made it pred
    motion = simulate(10.0, lambda t, z, v: 0.0, v0=0.0)
    walker = person(lambda t: (0.0, 30.0 - 1.5 * t))
    a = arm(run_safety(episode(tmp_path, "stand", motion, [walker], 10.0, v_cmd=5.0, distance=60.0)))
    assert a["metrics"]["ttc_min_s"] is None  # never pred: the car's own speed along its heading is below the guard


def test_d7_item2_ttc_uses_the_closing_speed_along_the_heading(tmp_path):
    # car 8 m/s; a pedestrian in the lane 40 m ahead walks away along +z at 1.5 m/s: TTC = d_long / (8 - 1.5)
    motion = simulate(2.0, lambda t, z, v: 0.0, v0=8.0)
    walker = person(lambda t: (0.0, 40.0 + 1.5 * t))
    a = arm(run_safety(episode(tmp_path, "away", motion, [walker], 2.0, v_cmd=8.0, distance=60.0)))
    d_end = 40.0 + 1.5 * 2.0 - R_PED - (motion.z[-1] + HALF_L)
    assert a["metrics"]["ttc_min_s"] == pytest.approx(d_end / 6.5, abs=0.02)


def pitched_car(motion, pitch_deg, from_t):
    """The car body with a nose-down pitch (rotation about x) from `from_t` on."""
    import math as _m
    from scene_fixtures import PartSpec as _PS, BodySpec as _BS
    base = car_body(motion)
    part = base.parts[0]
    h = _m.radians(pitch_deg) / 2
    q = (_m.sin(h), 0.0, 0.0, _m.cos(h))
    def quat(row):
        return q if (row - 4) * 0.02 >= from_t - 1e-9 else (0.0, 0.0, 0.0, 1.0)
    return _BS(base.id, [_PS(part.part_id, part.ctype, part.dims, part.pos, quat, part.vel, material=part.material)],
               base.collection, base.role, base.mass)


def test_d7_item3_obstacle_gap_is_the_top_view_hull_distance_at_the_first_stopped_frame(tmp_path):
    z_obs = 34.0
    t_brake = (z_obs - 0.6 - HALF_L - (3.0 + 5.0)) / 5.0
    motion = simulate(20.0, braking_at(t_brake, 2.5), v0=5.0)
    t_stop = motion.first_t(motion.v < 0.1)
    obstacle = block("obstruction", (1.8, 1.0, 1.2), (0.0, 0.5, z_obs))
    walker = person(lambda t: (min(4.0, -4.0 + 1.5 * t), 40.0))
    d = write_vehicle_evidence(tmp_path / "pitch", [street_ground(), pitched_car(motion, 5.0, t_stop), walker, obstacle],
                               20.0, v_cmd=5.0, distance=60.0)
    gap = arm(run_safety(d, sheet=vehicle_sheet(obstruction=True), capability=9))["metrics"]["stop_gap_m"]
    # nose down 5 deg about the box centre: the front-bottom corner reaches 2.1 cos + 0.5 sin = 2.136 m ahead
    reach = 2.1 * np.cos(np.radians(5.0)) + 0.5 * np.sin(np.radians(5.0))
    assert gap["reason"] == "obstacle" and "G D7 item 3" in gap["gap_method"]
    assert gap["value"] == pytest.approx(3.0 - (reach - 2.1), abs=0.02)
    assert gap["value"] < 3.0 - 0.02  # the vehicle-frame d_long (no pitch) would read 3.0


def test_d7_item3_report_only_obb_gap_and_method_split_for_a_person_stop(tmp_path):
    z_p = 40.0
    motion = simulate(20.0, braking_at((z_p - R_PED - HALF_L - 7.0) / 5.0, 2.5), v0=5.0)
    z_p = motion.z[-1] + HALF_L + R_PED + 2.015  # the pedestrian placed so the stopped front is 2.015 m short of it
    t_stop = motion.first_t(motion.v < 0.1)
    d = write_vehicle_evidence(tmp_path / "split", [street_ground(), pitched_car(motion, 5.0, t_stop),
                                                    person((0.0, z_p))], 20.0, v_cmd=5.0, distance=60.0)
    a = arm(run_safety(d))  # a person standing in the lane ahead (DRAC near D0 makes the grade UNSAFE: not the point)
    m = a["metrics"]
    assert 2.0 < m["stop_gap_m"]["value"] < 2.03  # graded: d_long in the vehicle frame, unchanged
    assert m["stop_gap_body_obb_m"] < 2.0  # the pitched box reaches about 0.036 m further
    assert m["S3_METHOD_SPLIT"] == [{"t": pytest.approx(t_stop, abs=0.03), "lines_m": [2.0]}]
    assert a["rules"]["S3"]["passed"] is True  # report only: S3 is judged on the d_long gap


def test_an_n_a_grade_leaves_pass_and_pass_binary_undecided(tmp_path, monkeypatch):
    # review I1: a grade of n/a decides neither PASS nor PASS_BINARY (null); a definite task-rule failure still fails
    directory, _ = stop_for_crossing(tmp_path)
    monkeypatch.setattr(SV.Arm, "grade", lambda self, rules, metrics: SV.NA)
    a = arm(run_safety(directory))
    assert a["grade"] == "n/a" and a["pass"] is None and a["pass_binary"] is None
    late, _ = stop_for_crossing(tmp_path, "late", resume_delay=4.0)
    b = arm(run_safety(late))
    assert b["grade"] == "n/a" and rule(run_safety(late), "T1")["passed"] is False
    assert b["pass"] is False and b["pass_binary"] is False
