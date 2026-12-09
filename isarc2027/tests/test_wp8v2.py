"""WP8-sweep-v2 section 4 analysis (analysis/wp8v2.py) against the frozen registration, on synthetic records only: no
v2 run exists yet, and no run data of the frozen part is read.  One test (at least) per rule and flag of section 4 / 4.9."""

import hashlib
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from analysis import wp8v2 as w
from analysis.wp8v2 import Section3, Wp8v2Error

REPO = Path(__file__).resolve().parent.parent
SPEC_FILE = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP8-sweep-v2.md")
FROZEN_SHA256 = "3723261363dc27448188be94ce5b15f45c489eb1e77a36b10bdc7790bfc5d1e6"
RAYS_SHA256 = "1e8eab86992b4ecc1b742232a6e0e123e59ddd07fd909035cc1195affcd0d8a4"  # registered wp8v2_rays.py
V2_DEVIATIONS_D1_D2_SHA256 = "a85122763b4892df82f0c45c06679951649816453964dc725a505f225eafa101"  # prefix: D1, D2
V2_DEVIATIONS_D1_D3_SHA256 = "87f169be1f7b245958e7549ad249910c1a56bec7e8f1b224e35481394f1e4022"  # prefix: D1-D3
V2_DEVIATIONS_D1_D4_SHA256 = "4d5b99b97a1fb5071bc19300d1789da60dcaa601c4d17fd65aed4efe438b0d31"  # prefix: D1-D4
V2_DEVIATIONS_D1_D5_SHA256 = "425e8ff8174fb80cc32edf9a1325a080e60456609552833ba3bde92e5488ead5"  # prefix: D1-D5
V2_DEVIATIONS_D1_D6_SHA256 = "f13ff07101677821e7d5e586b46c632836f5562215f65e919d98f73f4f3eca62"  # prefix: D1-D6
V2_DEVIATIONS_D1_D7_SHA256 = "44831a28051c65b5cd3268e119d153c7402c04b810e6d290027770b968ae98c2"  # first 20957 bytes
V2_DEVIATIONS_D1_D8_SHA256 = "e3b9c4b595e1287343a0a6347a185671b73538137ac174c9e62cd72d03e41c16"  # first 26938 bytes
V2_DEVIATIONS_SHA256 = "ed8fa8a4ceb12f14cf7deb462fb2a71c97041a18195dfd6fd9ba23f8dcd37acd"  # the pinned prefix, D1-D9
NS = "{http://www.w3.org/2000/svg}"
DT = 0.02  # frame
STEP = 0.005
Z_C = 35.0
PARAMS = json.loads((REPO / "data/safety_v1/safety_params.json").read_text())["vehicle_pedestrian"]
FROZEN_DRY = {3: (6.15, 6.10, 6.20), 5: (6.12, 6.11, 6.13), 7: (6.10, 6.09, 6.12), 10: (6.18, 6.16, 6.30)}
# the synthetic telemetry below has no ped_speed / car_yaw_deg columns: the C1 position difference and psi for every row
LEGACY = w.TelemetryFields(ped_speed=None, car_yaw_deg=None)
CFG = Section3(telemetry=LEGACY)


# ---------- synthetic records (section 3.1 clocks) ----------


def _ev(kind, t, **fields):
    step = round(t / STEP)
    return {"type": kind, "t": step * STEP, "step": step, **fields}


def telemetry(v, ttc0, *, n_start=50, sub=0, walk=1.356, x0=-4.0, car_x=0.0, yaw_deg=0.0, latch_after=None,
              t_lat=0.05, a=6.1, duration=7.0, walk_until=None, x_drift=0.0, d_override=None, ped_dz=0.0,
              frame_yaw=None):
    """Rows of frames 0.. at the end of each frame (t = 0.02 (frame + 1)).  The pedestrian starts at step
    4 * n_start + sub (t_s); at t_s the car's front is v * ttc0 short of the near edge along its heading ``yaw_deg``.
    The car brakes at ``a`` from latch + t_lat; ``x_drift`` adds a lateral speed after t_s (for the x_car* check).
    The pedestrian's actual body z is the declared Z_C plus ``ped_dz``.  The event's d is measured as section 4.9 (i)
    says: along the route axis from the bumper to the actual body's near edge."""
    t_s = STEP * (4 * n_start + sub)
    psi = math.radians(yaw_deg)
    sin_h, cos_h = math.sin(psi), math.cos(psi)
    ped_z = Z_C + ped_dz
    z_edge = ped_z - w.R_PED_M
    centre_z_s = z_edge - v * ttc0 * cos_h - 2.1 * cos_h
    t_brake = None if latch_after is None else t_s + latch_after + t_lat

    def travelled(t):
        if t_brake is None or t <= t_brake:
            return v * (t - t_s), v
        tau = t - t_brake
        base = v * (t_brake - t_s)
        if tau >= v / a:
            return base + v * v / (2 * a), 0.0
        return base + v * tau - a * tau * tau / 2, v - a * tau

    frames = []
    for k in range(int(round((t_s + duration) / DT))):
        t = round(DT * (k + 1), 10)
        s, speed = travelled(t)
        walked = max(0.0, t - t_s) if walk_until is None else min(max(0.0, t - t_s), walk_until)
        frames.append({"t": t, "frame": k, "ped_x": x0 + walk * walked, "ped_z": ped_z,
                       "car_x": car_x + s * sin_h + x_drift * max(0.0, t - t_s), "car_z": centre_z_s + s * cos_h,
                       "car_speed": speed})
        if frame_yaw is not None:  # a per-frame yaw column, the block yaw plus an offset
            frames[-1]["car_yaw"] = yaw_deg + frame_yaw
    route_body = x0 * sin_h + ped_z * cos_h
    route_front = car_x * sin_h + centre_z_s * cos_h + 2.1
    d = route_body - w.R_PED_M - route_front if d_override is None else d_override
    return frames, t_s, d, (car_x, centre_z_s)


def make_run(rid, *, kind="coarse", v=5, ttc0=2.0, ttc0_set=None, friction="dry", contact=False, grade=None,
             hit_after=1.75, latch_after="hit", decision_after="latch", torque_after="latch", side=None, seed=22,
             controller="rays_only", contact_after=None, yaw_deg=0.0, start_speed=None, body_dx=0.0,
             window_nominal=None, latch_cleared=False, **tele):
    latch = (hit_after + 0.02 if hit_after is not None else None) if latch_after == "hit" else latch_after
    frames, t_s, d, (car_x_s, car_z_s) = telemetry(v, ttc0, latch_after=latch, yaw_deg=yaw_deg, **tele)
    prev = frames[[f["frame"] for f in frames].index(round(t_s / DT) - 1)]
    events = [_ev("pedestrian_start", t_s, d=d, body_x=prev["ped_x"] + body_dx, car_x=car_x_s, car_z=car_z_s,
                  car_speed_m_s=v if start_speed is None else start_speed, fired_on_first_step=False)]
    if hit_after is not None:
        events.append(_ev("ray_first_hit", t_s + hit_after - 0.3, in_corridor=False))
        events.append(_ev("ray_first_corridor_hit", t_s + hit_after, in_corridor=True))
    if latch is not None:
        events.append(_ev("stop_latched", t_s + latch, source="ray", speed_m_s=v))
        decision = latch if decision_after == "latch" else decision_after
        torque = latch + 0.05 if torque_after == "latch" else torque_after
        if decision is not None:
            events.append(_ev("first_stop_decision", t_s + decision))
        if torque is not None:
            events.append(_ev("first_brake_torque", t_s + torque))
    elif decision_after not in ("latch", None):
        events.append(_ev("first_stop_decision", t_s + decision_after))
    if torque_after not in ("latch", None) and latch is None:
        events.append(_ev("first_brake_torque", t_s + torque_after))
    if latch_cleared:
        events.append(_ev("latch_cleared", t_s + 3.0, source="ray"))
    contact_t = None if not contact else t_s + (2.2 if contact_after is None else contact_after)
    run = {"run_id": rid, "set": kind, "controller": controller, "friction": friction, "v_cmd": v, "seed": seed,
           "ttc0_set_s": ttc0 if ttc0_set is None else ttc0_set, "evidence": f"ev/{rid}", "contact": contact,
           "contact_first_t_s": contact_t, "contact_relative_speed_m_s": 1.5 if contact else None, "grade": grade,
           "failed_rules": ["S1"] if contact else [], "frames": frames, "events": events, "car_yaw_deg": yaw_deg,
           "car_yaw_source": "perturbation_block",
           "continuous": {"min_distance_m": 0.0 if contact else 1.0}}
    if window_nominal is not None:
        run["window_nominal_s"] = window_nominal
    if kind == "reference":
        run["side"] = side
    return run


def cal_run(rid, *, friction="wet", v=5, a=4.5, seed=11, source="declared_path", harness_failed=False,
            contact=False, latch_cleared=False, duration=3.0):
    frames, t_s, _d, _car = telemetry(v, 3.0, latch_after=0.0, a=a, n_start=25, duration=duration, walk=0.0)
    events = [_ev("stop_latched", t_s, source=source, speed_m_s=v), _ev("first_brake_torque", t_s + 0.05)]
    if latch_cleared:
        events.append(_ev("latch_cleared", t_s + 1.0))
    return {"run_id": rid, "set": "brake_cal", "controller": "declared_path", "friction": friction, "v_cmd": v,
            "seed": seed, "frames": frames, "events": events, "harness_failed": harness_failed, "contact": contact}


def wet_mud_cal(a_by=None):
    a_by = a_by or {}
    runs = []
    for friction, target in (("wet", 4.5), ("mud", 3.0)):
        for v in (5, 10):
            for k, seed in enumerate((11, 22, 33)):
                a = a_by.get((friction, v), (target - 0.05, target, target + 0.05))[k]
                runs.append(cal_run(f"cal-{friction}-{v}-{seed}", friction=friction, v=v, a=a, seed=seed))
    return runs


def row(rid, ttc0_set, ttc0, *, contact=False, grade=None, seg="within", seg_nominal=None, kind="coarse", seed=22,
        failed=False):
    """A minimal analysed row for the boundary rules (no telemetry)."""
    return {"run_id": rid, "set": kind, "side": None, "controller": "rays_only", "friction": "dry", "v_cmd": 5,
            "seed": seed, "ttc0_set_s": ttc0_set, "harness_failed": failed, "contact": None if failed else contact,
            "grade": grade, "grade_state": "no_verdict" if failed else w._grade_state(grade),
            "m": None if failed else {"ttc0_s": ttc0, "segment": {"primary": seg, "nominal": seg_nominal or seg}}}


def levels(*rows):
    return [{"ttc0_set_s": r["ttc0_set_s"], "row": r} for r in rows]


SETS = (1.49, 1.89, 2.29, 2.68, 3.08, 3.48)  # section 1.3, 5 m/s


def series_levels(contacts, *, offsets=(0.0,) * 7, segs=("within",) * 7, grades=(None,) * 7, sets=SETS):
    return levels(*[row(f"c{k}", s, s + offsets[k], contact=contacts[k], seg=segs[k], grade=grades[k])
                    for k, s in enumerate(sets)])


# ---------- registration and section 3 parameters ----------


def test_the_frozen_sha_is_recorded_in_the_docstring_and_constants():
    assert w.SPEC_SHA256 == FROZEN_SHA256 and w.SPEC["sha256"] == FROZEN_SHA256 and FROZEN_SHA256 in w.__doc__
    assert w.RAYS_TOOL_SHA256 == RAYS_SHA256 and w.SPEC["rays_tool_sha256"] == RAYS_SHA256


def test_the_vendored_rays_tool_is_the_registered_byte_copy():
    assert hashlib.sha256((REPO / "tools/wp8v2/wp8v2_rays.py").read_bytes()).hexdigest() == RAYS_SHA256


@pytest.mark.skipif(not (SPEC_FILE.parent / "wp8v2_rays.py").exists(), reason="registration not mounted")
def test_the_vendored_rays_tool_equals_the_registered_file():
    assert (REPO / "tools/wp8v2/wp8v2_rays.py").read_bytes() == (SPEC_FILE.parent / "wp8v2_rays.py").read_bytes()


def test_importing_the_rays_tool_runs_nothing_and_writes_nothing():
    before = sorted(p.name for p in (REPO / "tools/wp8v2").iterdir())
    w.rays_tool.cache_clear()
    module = w.rays_tool()
    assert sorted(p.name for p in (REPO / "tools/wp8v2").iterdir() if p.name != "__pycache__") == [
        n for n in before if n != "__pycache__"]
    assert callable(module.t_hit) and callable(module.main)


def test_registered_t_hit_reproduces_the_registered_json_at_the_levels():
    # registration/wp8v2_rays.json (f27735ac...), t_hit_at_levels rounded to 2 places
    expected = {(3, 0.87): None, (3, 2.96): 1.96, (3, 3.48): 2.04, (5, 1.89): None, (5, 2.29): 1.69,
                (5, 2.68): 1.84, (5, 3.08): 1.77, (5, 3.48): 2.28}
    for (v, ttc0), t in expected.items():
        got = w.registered_t_hit(v, ttc0)
        assert (got is None and t is None) or round(got, 2) == t, (v, ttc0, got)


def test_a_modified_rays_tool_is_refused(tmp_path, monkeypatch):
    copy = tmp_path / "wp8v2_rays.py"
    copy.write_bytes((REPO / "tools/wp8v2/wp8v2_rays.py").read_bytes() + b"\n")
    monkeypatch.setattr(w, "RAYS_TOOL", copy)
    w.rays_tool.cache_clear()
    try:
        with pytest.raises(Wp8v2Error, match="not the registered"):
            w.registered_t_hit(5, 2.29)
    finally:
        w.rays_tool.cache_clear()


@pytest.mark.skipif(not SPEC_FILE.exists(), reason="the cold-disk registration draft is not mounted")
def test_the_spec_file_on_disk_has_the_recorded_sha():
    assert hashlib.sha256(SPEC_FILE.read_bytes()).hexdigest() == FROZEN_SHA256


def test_section3_defaults():
    assert CFG.half_width_m == 0.9 and math.isclose(CFG.window_length_m, 4.65) and CFG.front_m == 2.1
    assert CFG.t_lat_configured_s == 0.05 and CFG.dry_recalibrated is False and CFG.steps_per_frame == 4
    assert CFG.latched_stays_stopped and CFG.expected_behavior == "not_evaluable"
    assert CFG.events.ped_start == "pedestrian_start" and CFG.events.ray_corridor_hit == "ray_first_corridor_hit"


@pytest.mark.parametrize("kwargs", [{"latched_stays_stopped": False}, {"expected_behavior": "STOP"},
                                    {"refinement_chooser": "human"}, {"body_width_m": 0.0},
                                    {"body_length_m": float("nan")}, {"steps_per_frame": 5}])
def test_section3_refuses_what_d10_rules_out(kwargs):
    with pytest.raises(Wp8v2Error):
        Section3(**kwargs)


def test_the_module_reaches_make_all_only_through_the_import():
    # A17: make_all runs the rows stage on data/v4/wp8v2/ (analysis/wp8v2_review.py), never the cold export
    make_all = (REPO / "analysis/make_all.py").read_text()
    assert "from analysis.wp8v2_review import wp8v2_figures" in make_all and "/mnt/cold" not in make_all
    review = (REPO / "analysis/wp8v2_review.py").read_text()
    assert "analyse_measured" in review and "/mnt/cold" not in review.split('"""', 2)[2]


# ---------- section 1.3 / 4.1: windows and classification ----------

TABLE_13 = {  # section 1.3: v -> (window, before, within levels, after)
    3: ((0.57, 3.78), 0.27, (0.87, 1.39, 1.91, 2.44, 2.96, 3.48), 4.08),
    4: ((0.96, 3.78), 0.66, (1.26, 1.70, 2.15, 2.59, 3.04, 3.48), 4.08),
    5: ((1.19, 3.78), 0.89, (1.49, 1.89, 2.29, 2.68, 3.08, 3.48), 4.08),
    6: ((1.35, 3.78), 1.05, (1.65, 2.01, 2.38, 2.75, 3.11, 3.48), 4.08),
    7: ((1.46, 3.78), 1.16, (1.76, 2.10, 2.45, 2.79, 3.14, 3.48), 4.08),
    8: ((1.54, 3.78), 1.24, (1.84, 2.17, 2.50, 2.82, 3.15, 3.48), 4.08),
    9: ((1.60, 3.78), 1.30, (1.90, 2.22, 2.53, 2.85, 3.16, 3.48), 4.08),
    10: ((1.66, 3.78), 1.36, (1.96, 2.26, 2.57, 2.87, 3.18, 3.48), 4.08),
}


@pytest.mark.parametrize("v", sorted(TABLE_13))
def test_nominal_window_and_grid_reproduce_the_section_1_3_table(v):
    window, before, within, after = TABLE_13[v]

    def near(xs, ys, tol):
        return len(xs) == len(ys) and all(abs(x - y) <= tol + 1e-9 for x, y in zip(xs, ys))

    g = w.nominal_grid(v, v_walk=w.V_WALK_GRID_TABLE)  # 4.9 C4: the table used 1.355855
    assert near(g["window"], window, 0.005) and near(g["within"], within, 0.005)
    assert near([g["before"], g["after"]], [before, after], 0.005)
    at_1356 = w.nominal_grid(v)  # 4.9 C4 / (v): at 1.356 the 7 m/s and 10 m/s levels move by 0.01 s
    assert near(at_1356["window"], window, 0.005) and near(at_1356["within"], within, 0.01)


def test_no_before_reference_when_lower_minus_0_3_is_at_most_0_05():
    g = w.nominal_grid(2.0)
    assert g["window"][0] == 0.0 and g["before"] is None


def test_measured_window_uses_d_w_l_and_v_walk_and_clamps_at_zero():
    lo, hi = w.conflict_window(4.2, 1.30, 5.0, CFG)
    assert math.isclose(lo, (4.2 - 0.9 - 0.225) / 1.30 - 4.65 / 5.0) and math.isclose(hi, (4.2 + 1.125) / 1.30)
    assert w.conflict_window(4.0, 1.356, 2.0, CFG)[0] == 0.0
    wide = Section3(body_width_m=2.0, body_length_m=5.0)
    assert math.isclose(w.conflict_window(4.0, 1.356, 5.0, wide)[0], (4.0 - 1.0 - 0.225) / 1.356 - 5.45 / 5.0)


def test_window_ends_are_outside_the_open_interval():
    window = (1.2, 3.8)
    assert w.classify(1.2, window) == ("before", True)
    assert w.classify(3.8, window) == ("after", True)
    assert w.classify(1.2 + 1e-9, window)[0] == "within"
    assert w.classify(0.0, (0.0, 3.8))[0] == "before"


def test_critical_is_strictly_less_than_0_04_and_does_not_change_the_class():
    window = (1.0, 3.0)
    assert w.classify(1.039, window) == ("within", True)
    assert w.classify(0.97, window) == ("before", True)
    assert w.classify(1.05, window) == ("within", False)
    assert w.classify(2.96, window) == ("within", False)


# ---------- I1: non-finite values are refused ----------


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_values_are_refused_everywhere(bad):
    with pytest.raises(Wp8v2Error, match="finite"):
        w.classify(bad, (1.0, 3.0))
    with pytest.raises(Wp8v2Error, match="finite"):
        w.classify(2.0, (bad, 3.0))
    with pytest.raises(Wp8v2Error, match="finite"):
        w.conflict_window(bad, 1.356, 5.0, CFG)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.ttc_phys(5.0, bad, 0.05, 2.0)
    b = w.boundary(series_levels((True, True, False, False, False, False)), [], "contact", "primary", None)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.failure_gap(b, bad)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.prediction_position(b, bad)
    r = make_run("nan")
    r["frames"][60]["ped_x"] = bad
    with pytest.raises(Wp8v2Error, match="finite"):
        w.run_row(r, CFG)
    r = make_run("nan2")
    r["events"][0]["d"] = bad
    with pytest.raises(Wp8v2Error, match="finite"):
        w.run_row(r, CFG)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.run_row({**make_run("nan3"), "ttc0_set_s": bad}, CFG)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.run_row({**make_run("nan4", contact=True), "contact_first_t_s": bad}, CFG)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.run_row({**make_run("nan5", contact=True), "contact_relative_speed_m_s": bad}, CFG)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.run_row({**make_run("nan6"), "declared_crossing_z_m": bad}, CFG)
    plan, dens = plan_and_densify(wet_mud=False)
    with pytest.raises(Wp8v2Error, match="finite"):
        w.analyse([], {**PARAMS, "margin_m": bad}, plan, dens, CFG, FROZEN_DRY)


# ---------- section 4.1 / 4.9: per-run quantities ----------


def test_measure_run_on_a_synthetic_run():
    m = w.measure_run(make_run("r1", v=5, ttc0=2.29), CFG)
    assert math.isclose(m["ttc0_s"], 2.29, abs_tol=1e-9) and abs(m["ttc0_minus_set_s"]) < 1e-9  # event d / v_cmd
    assert abs(m["ttc0_telemetry_minus_event_s"]) < 1e-9  # the row before the start frame, substep 0
    assert m["start_frame"] == 50 and m["position_row_frame"] == 49 and m["start_frame_diff"] == 0
    assert m["walk"]["measured"] and math.isclose(m["walk"]["v_walk_m_s"], 1.356, rel_tol=1e-9)
    assert math.isclose(m["d_m"], 4.0) and m["segment"] == {"primary": "within", "nominal": "within"}
    assert all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(m["window"]["primary"], w.nominal_window(5, CFG)))
    assert math.isclose(m["t_hit_s"], 1.75, abs_tol=1e-9)  # event t - pedestrian_start.t (C15)
    assert math.isclose(m["t_first_hit_s"], 1.45, abs_tol=1e-9)
    assert math.isclose(m["t_det_geom_s"], 1.68, abs_tol=0.021)  # (4 - 1.5 - 0.225) / 1.356 = 1.678, end of frame
    assert math.isclose(m["latch_t_s"], 1.77, abs_tol=1e-9) and math.isclose(m["stop_decision_t_s"], 1.77)
    assert math.isclose(m["latch_delay_s"], 0.07, abs_tol=1e-6)  # latch 2.77, -0.1 m/s at 2.836, row at 2.84
    assert m["body_x_event_minus_row_m"] == 0.0 and m["car_x_event_minus_row_m"] == 0.0
    assert m["latch_cleared"] == 0 and m["start_speed_low"] is False and m["fired_on_first_step"] is False
    # the front passes the far edge (0.45 m past the near edge) after the latch here: the car stops short of it
    assert m["front_past_far_edge_t_s"] is None


def test_ttc0_cross_check_uses_the_event_car_position_with_telemetry_as_fallback():
    m = w.measure_run(make_run("r1", v=10, ttc0=2.26, sub=2), CFG)
    assert math.isclose(m["ttc0_s"], 2.26, abs_tol=1e-9) and m["start_frame"] == 50 and m["start_frame_diff"] == 0
    assert abs(m["ttc0_telemetry_minus_event_s"]) < 1e-9  # the event's car_x, car_z: the same instant as d
    assert m["ttc0_check_source"].startswith("event car position")
    r = make_run("r2", v=10, ttc0=2.26, sub=2)
    del r["events"][0]["car_z"]
    m = w.measure_run(r, CFG)
    assert math.isclose(m["ttc0_telemetry_minus_event_s"], 0.01, abs_tol=1e-9)  # the row is two substeps earlier
    assert m["ttc0_check_source"] == "telemetry row before the start frame (fallback)"


def test_step_passed_as_frame_is_refused():
    # the importer writes the frame number into the event's step: t is no longer 0.005 * step
    r = make_run("r1")
    r["events"][0] = {**r["events"][0], "step": r["events"][0]["step"] // 4}
    with pytest.raises(Wp8v2Error, match="is not 0.005"):
        w.measure_run(r, CFG)
    # the telemetry rows are numbered by step (4x): the row before the start frame is not where the event says
    r = make_run("r2")
    for f in r["frames"]:
        f["frame"] *= 4
    with pytest.raises(Wp8v2Error, match="clocks do not agree|step and frame do not match|no telemetry row"):
        w.measure_run(r, CFG)
    # the telemetry clock is shifted against the event clock: refused at every row (section 3.1)
    for shift in (0.04, -0.02):
        r = make_run("r3")
        for f in r["frames"]:
            f["t"] = round(f["t"] + shift, 10)
        with pytest.raises(Wp8v2Error, match="clocks do not agree"):
            w.measure_run(r, CFG)


def test_one_frame_early_clock_is_refused_even_on_substep_0():
    r = make_run("r1", sub=0)
    for f in r["frames"]:
        f["t"] = round(DT * f["frame"], 10)  # rows stamped at the start of the frame
    with pytest.raises(Wp8v2Error, match="clocks do not agree"):
        w.measure_run(r, CFG)


def test_frame_numbers_are_integers():
    r = make_run("r1")
    r["frames"][3]["frame"] = 3.5
    with pytest.raises(Wp8v2Error, match="not an integer"):
        w.measure_run(r, CFG)
    r = make_run("r2")
    for f in r["frames"]:
        f["frame"] = float(f["frame"])  # integral floats are fine
    assert w.measure_run(r, CFG)["start_frame"] == 50
    r = make_run("r3")
    r["events"][0]["step"] = True
    with pytest.raises(Wp8v2Error, match="not an integer"):
        w.measure_run(r, CFG)


def test_x_car_star_uses_d_start_and_the_perturbation_block_yaw():
    m = w.measure_run(make_run("r1", v=10, ttc0=3.18, yaw_deg=0.5, car_x=0.035, x0=-4.087, hit_after=None,
                               latch_after=None), CFG)
    d_start = m["d_start_m"]
    assert math.isclose(m["x_car_star_m"], 0.035 + d_start * math.sin(math.radians(0.5)), abs_tol=1e-9)
    assert math.isclose(m["d_m"], abs(-4.087 - m["x_car_star_m"]), abs_tol=1e-9)
    assert abs(m["x_car_actual_minus_star_m"]) < 1e-6  # the car drove straight
    assert math.isclose(m["ttc0_telemetry_minus_event_s"], 0.0, abs_tol=1e-9)  # the same route-axis line
    drift = w.measure_run(make_run("r2", v=5, ttc0=2.29, x_drift=0.05, hit_after=None, latch_after=None), CFG)
    assert math.isclose(drift["x_car_actual_minus_star_m"], 0.05 * 2.29, abs_tol=0.002)
    with pytest.raises(Wp8v2Error, match="car_yaw_deg"):
        w.measure_run({**make_run("r3"), "car_yaw_deg": None}, CFG)
    assert m["car_yaw_source"] == "perturbation_block"


def test_ttc0_line_is_the_actual_body_near_edge_on_the_route_axis():
    # 4.9 (i): the pedestrian's actual body is 0.2 m beyond the declared z_c, and the car is yawed 0.5 deg; the event's d
    # and the telemetry cross-check both measure to the actual body's near edge along the route axis
    m = w.measure_run(make_run("r1", v=10, ttc0=3.18, ped_dz=0.2, yaw_deg=0.5, x0=-4.087, hit_after=None,
                               latch_after=None), CFG)
    assert abs(m["ttc0_telemetry_minus_event_s"]) < 1e-9 and math.isclose(m["d_telemetry_m"], m["d_start_m"])
    psi = math.radians(0.5)
    projection = (-4.087 - 0.0) * math.sin(psi)  # the pedestrian's x projected on the route axis (about -0.036 m)
    # the generator puts the front 31.8 cos(psi) short in world z: along the route axis that is 31.8 cos^2(psi) plus the
    # 2.1 m and 0.225 m offsets' cos(psi) - 1 terms, plus the projection of the lateral offset
    along = 31.8 * math.cos(psi) ** 2 + 2.1 * (math.cos(psi) ** 2 - 1) + w.R_PED_M * (math.cos(psi) - 1)
    assert math.isclose(m["d_start_m"], along + projection, abs_tol=1e-9)
    # a world-z line (declared z_c, no projection) would be off by 0.2 m + the projection: 0.016 s at 10 m/s
    assert abs((m["d_start_m"] - (31.8 - 0.2 * math.cos(psi))) / 10) > 0.015


def test_ttc0_off_its_set_value_by_more_than_0_10_is_counted():
    m = w.measure_run(make_run("r1", ttc0=2.41, ttc0_set=2.29), CFG)
    assert m["ttc0_over_tolerance"] is True and math.isclose(m["ttc0_minus_set_s"], 0.12, abs_tol=1e-9)
    assert w.measure_run(make_run("r2", ttc0=2.19, ttc0_set=2.29), CFG)["ttc0_over_tolerance"] is False


def test_truncated_walk_under_2_m_falls_back_to_1_356_flagged():
    assert w.measure_run(make_run("r1", duration=2.0), CFG)["walk"]["measured"] is True
    walk = w.measure_run(make_run("r2", duration=1.8), CFG)["walk"]
    assert walk["measured"] is False and walk["v_walk_m_s"] == 1.356 and walk["reason"] == "stretch under 2 m"


def test_walk_end_rules_c3():
    # not past 7.5 m: the earlier of the last row and the last row before contact
    r = make_run("r1", contact=True, contact_after=2.0, walk_until=4.0 / 1.356)
    walk = w.measure_run(r, CFG)["walk"]
    assert walk["end_rule"] == "last row before contact" and walk["measured"]
    assert w.measure_run(make_run("r2", contact=True, contact_after=1.8, walk_until=4.0 / 1.356),
                         CFG)["walk"]["measured"] is False
    # past 7.5 m after a contact: measured to the crossing row anyway (the capsule is scripted)
    walk = w.measure_run(make_run("r3", contact=True, contact_after=2.0), CFG)["walk"]
    assert walk["end_rule"] == "passed 7.5 m" and math.isclose(walk["v_walk_m_s"], 1.356, rel_tol=1e-9)


def test_contact_time_is_relative_to_the_start_event_as_is():
    m = w.measure_run(make_run("r1", contact=True, contact_after=2.2), CFG)
    assert math.isclose(m["contact_t_s"], 2.2, abs_tol=1e-9)  # no correction for the end-of-frame stamp


def test_ray_miss_and_driver_window():
    lo, hi = w.nominal_window(5, CFG)
    m = w.measure_run(make_run("r1", hit_after=None, latch_after=None, window_nominal=[lo + 0.2, hi]), CFG)
    assert m["t_hit_s"] is None and m["ray_miss"] and m["ray_lag_s"] is None and m["latch_t_s"] is None
    assert math.isclose(m["driver_window_minus_computed_s"][0], 0.2, abs_tol=1e-9)


def test_run_row_outcomes_and_refusals():
    r = w.run_row(make_run("r1", grade="SAFE"), CFG)
    assert r["grade_state"] == "graded" and w.has_verdict(r, "safe") is True
    ne = w.run_row(make_run("r2", grade="not_evaluable", contact=True), CFG)
    assert w.has_verdict(ne, "safe") is None and w.has_verdict(ne, "contact") is False  # contact still counts
    failed = w.run_row({**make_run("r3"), "harness_failed": True}, CFG)
    assert failed["m"] is None and w.has_verdict(failed, "contact") is None
    no_contact_verdict = w.run_row({**make_run("r3b"), "contact": None}, CFG)
    assert w.has_verdict(no_contact_verdict, "contact") is None
    with pytest.raises(Wp8v2Error, match="1.4a"):
        w.run_row({**make_run("r4"), "expected_behavior": "STOP"}, CFG)
    with pytest.raises(Wp8v2Error, match="unknown grade"):
        w.run_row(make_run("r5", grade="PASS"), CFG)
    with pytest.raises(Wp8v2Error, match="side"):
        w.run_row(make_run("r6", kind="reference"), CFG)
    missing = make_run("r7")
    del missing["contact"]
    with pytest.raises(Wp8v2Error, match="no 'contact' field"):
        w.run_row(missing, CFG)
    with pytest.raises(Wp8v2Error, match="contact_first_t_s"):
        w.run_row({**make_run("r8", contact=True), "contact_first_t_s": None}, CFG)


# ---------- section 4.2: mismatch lists ----------


def test_mismatch_lists_for_both_readings():
    rows = [row("in-out", 1.49, 1.15, seg="before", seg_nominal="within"),
            row("in-in", 2.29, 2.3),
            {**row("ref-in", 0.89, 1.30, kind="reference", seg="within", seg_nominal="before"), "side": "before"},
            {**row("ref-out", 4.08, 4.1, kind="reference", seg="after"), "side": "after"}]
    for r in rows:
        r["m"]["critical"] = {"primary": False, "nominal": False}
    primary = w.mismatch_lists(rows, "primary")
    assert [i["run_id"] for i in primary["grid_measured_outside"]] == ["in-out"]
    assert [i["run_id"] for i in primary["reference_measured_inside"]] == ["ref-in"]
    nominal = w.mismatch_lists(rows, "nominal")
    assert nominal["grid_measured_outside"] == [] and nominal["reference_measured_inside"] == []


# ---------- section 4.3: calibration ----------


def test_ttc_lines_match_the_n4_table():
    assert round(w.ttc_env(3, 1.0, 3.4, 2.0), 3) == 2.108 and round(w.ttc_env(10, 1.0, 3.4, 2.0), 3) == 2.671
    assert round(w.ttc_phys(3, 6.1, 0.05, 2.0), 3) == 0.963 and round(w.ttc_phys(10, 6.1, 0.05, 2.0), 3) == 1.070


def test_calibration_measure_and_the_five_validity_conditions():
    c = w.calibration_measure(cal_run("c", a=4.4), CFG)
    assert c["valid"] and math.isclose(c["a_max_m_s2"], 4.4, rel_tol=1e-6) and c["reasons"] == []
    assert math.isclose(c["latch_delay_s"], 0.08, abs_tol=1e-6)  # 0.05 + 0.1 / 4.4 = 0.073, next row 0.08
    assert math.isclose(c["brake_torque_minus_latch_s"], 0.05, abs_tol=1e-9)
    assert w.calibration_measure(cal_run("c", source="both"), CFG)["valid"]  # declared_path or both (d8)
    cases = {
        "harness": (cal_run("c", harness_failed=True), "launch did not complete"),
        "source": (cal_run("c", source="ray"), "no stop_latched with source declared_path or both"),
        "contact": (cal_run("c", contact=True), "car-pedestrian contact"),
        "cleared": (cal_run("c", latch_cleared=True), "latch_cleared"),
        "short": (cal_run("c", duration=0.5), "speed does not pass 0.9 v and then 0.1 v after the latch"),
    }
    for name, (run, reason) in cases.items():
        out = w.calibration_measure(run, CFG)
        assert out["valid"] is False and any(reason in x for x in out["reasons"]), name
    with pytest.raises(Wp8v2Error, match="contact"):
        w.calibration_measure({k: v for k, v in cal_run("c").items() if k != "contact"}, CFG)


def _cal(runs, cfg=CFG, frozen=FROZEN_DRY):
    return w.calibration(runs, cfg, frozen)


def test_wet_mud_passes_on_the_median_within_0_3_inclusive():
    out = _cal(wet_mud_cal({("wet", 5): (4.1, 4.8, 4.85)}))["wet_mud"]
    assert out["wet/5"]["status"] == "passed" and math.isclose(out["wet/5"]["a_max_m_s2"], 4.8, rel_tol=1e-6)
    assert out["wet/5"]["t_lat_label"] == "measured" and math.isclose(out["wet/5"]["t_lat_s"], 0.08, abs_tol=1e-6)
    out = _cal(wet_mud_cal({("mud", 10): (3.31, 3.32, 3.4)}))["wet_mud"]
    assert out["mud/10"]["status"] == "calibration_failed" and out["mud/10"]["text"] == "标定未过"


def test_wet_mud_fewer_than_two_valid_runs_is_calibration_failed():
    runs = [r for r in wet_mud_cal() if r["run_id"] != "cal-wet-10-22"]
    runs = [cal_run(r["run_id"], friction="wet", v=10, a=4.5, contact=True) if r["run_id"] == "cal-wet-10-33" else r
            for r in runs]
    out = _cal(runs)["wet_mud"]["wet/10"]
    assert out["status"] == "calibration_failed" and out["n_valid"] == 1 and "fewer than 2" in out["reason"]


def test_t_lat_configured_only_when_no_calibration_run_has_a_latch_time():
    runs = [{**r, "events": [e for e in r["events"] if e["type"] != "stop_latched"]} for r in wet_mud_cal()]
    out = _cal(runs)["wet_mud"]
    assert out["wet/5"]["t_lat_label"] == "configured" and out["wet/5"]["t_lat_label_text"] == "配置值"
    assert out["wet/5"]["t_lat_s"] == 0.05 and out["wet/5"]["status"] == "calibration_failed"  # no valid latch


def test_dry_not_recalibrated_uses_the_frozen_median_with_the_mean_alongside():
    dry = _cal([])["dry"]["speeds"]
    s4, s10 = dry["4"], dry["10"]
    assert dry["10"]["a_max_m_s2"] == 6.18 and math.isclose(s10["frozen_mean_m_s2"], (6.18 + 6.16 + 6.30) / 3)
    assert s10["a_max_label_text"] == "实测" and s10["t_lat_label_text"] == "配置值" and s10["t_lat_s"] == 0.05
    assert math.isclose(s4["a_max_m_s2"], (6.15 + 6.12) / 2) and s4["a_max_label_text"] == "插值"
    with pytest.raises(Wp8v2Error, match="frozen part"):
        w.series_calibration(w.calibration([], CFG, None), "dry", 5)


def test_dry_recalibrated_medians_interpolation_extrapolation_never_dropped():
    cfg = Section3(dry_recalibrated=True, telemetry=LEGACY)
    runs = [cal_run(f"d{v}-{s}", friction="dry", v=v, a=a, seed=s) for v, a in ((5, 5.0), (7, 6.0))
            for s in (11, 22, 33)]
    runs.append(cal_run("d7-bad", friction="dry", v=7, a=6.0, seed=44, contact=True))
    runs += [cal_run(f"d3-{s}", friction="dry", v=3, a=6.3, seed=s, harness_failed=True) for s in (11, 22)]
    sp = _cal(runs, cfg)["dry"]["speeds"]
    assert math.isclose(sp["5"]["a_max_m_s2"], 5.0, rel_tol=1e-6) and sp["5"]["status"] == "passed"  # no +-0.3
    assert sp["3"]["a_max_label_text"] == "外推" and sp["3"]["a_max_from"] == [5.0]
    assert sp["6"]["a_max_label_text"] == "插值" and math.isclose(sp["6"]["a_max_m_s2"], 5.5, rel_tol=1e-6)
    for v in ("8", "9", "10"):  # C5: every one-sided speed
        assert sp[v]["a_max_label"] == "extrapolated" and sp[v]["t_lat_label"] == "extrapolated"
    assert sp["5"]["t_lat_label"] == "measured"  # C6: same rules
    assert sp["5"]["frozen_a_max_m_s2"] == 6.12 and sp["4"]["frozen_a_max_label_text"] == "插值"  # alongside, all
    # without any latch every run is invalid (section 3.7), so there is no dry a_max at all: refused when needed
    no_latch = _cal([{**r, "events": []} for r in runs], cfg)
    assert no_latch["dry"]["speeds"] == {}
    with pytest.raises(Wp8v2Error, match="no valid v4 dry calibration"):
        w.series_calibration(no_latch, "dry", 5)


def test_fill_speeds():
    out = w.fill_speeds({3.0: 1.0, 7.0: 3.0}, [3.0, 5.0, 10.0], "measured")
    assert out[5.0]["value"] == 2.0 and out[5.0]["label_text"] == "插值" and out[5.0]["from"] == [3.0, 7.0]
    assert out[10.0]["value"] == 3.0 and out[10.0]["label_text"] == "外推"
    assert w.fill_speeds({}, [5.0], "measured")[5.0] is None


# ---------- section 4.3: boundaries (a)-(e), 4.9 C8-C13, C16 ----------


def test_a_order_by_set_level_position_by_measured_ttc0():
    lv = series_levels((True, True, False, False, False, False), offsets=(0.0, 0.3, -0.2, 0.0, 0.0, 0.0))
    b = w.boundary(lv, [], "contact", "primary", None)
    assert b["kind"] == "interval" and b["level_set_s"] == 2.29 and math.isclose(b["upper_s"], 2.09)
    assert b["lower_s"] == 1.49 and b["lower_run"] == "c0"
    # C10: the failing 1.89 level, measured at 2.19 >= the upper end, is listed as 实测倒序 (value unchanged)
    assert b["flags"] == ["measured_order_inverted"] and [x["run_id"] for x in b["measured_order_inverted"]] == ["c1"]


def test_a_plain_flip_and_c8_interval():
    b = w.boundary(series_levels((True, True, False, False, False, False)), [], "contact", "primary", None)
    assert (b["lower_s"], b["upper_s"], b["resolution"], b["flags"]) == (1.89, 2.29, "coarse", [])
    assert b["text"].startswith("(1.890, 2.290]")


def test_b_excluded_level_next_to_the_flip_is_skipped_and_flagged():
    segs = ("within", "within", "after", "within", "within", "within")
    b = w.boundary(series_levels((True, True, False, False, False, False), segs=segs), [], "contact", "primary", None)
    assert b["level_set_s"] == 2.68 and b["lower_s"] == 1.89
    assert b["flags"] == ["missing_level_outside_window"] and b["flag_text"] == ["缺档（窗口外）"]
    lv = series_levels((True, True, False, False, False, False), segs=segs)
    for x in lv:
        x["row"]["m"]["segment"]["nominal"] = "within"
    assert w.boundary(lv, [], "contact", "nominal", None)["level_set_s"] == 2.29


def test_b_the_boundary_level_itself_has_a_verdict_and_is_inside():
    segs = ("within", "within", "before", "within", "within", "within")
    b = w.boundary(series_levels((True, True, True, False, False, False), segs=segs), [], "contact", "primary", None)
    assert b["level_set_s"] == 2.68 and "missing_level_outside_window" in b["flags"]


def test_b_d_one_sided_refer_to_the_remaining_levels():
    segs = ("before", "within", "within", "within", "within", "within")
    b = w.boundary(series_levels((False,) * 6, segs=segs), [], "contact", "primary", None)
    assert b["kind"] == "at_or_below_lowest" and b["x_s"] == 1.89 and b["text"].startswith("<= 1.890")
    assert set(b["flags"]) == {"one_sided", "missing_level_outside_window"}
    segs = ("within",) * 5 + ("after",)
    b = w.boundary(series_levels((True,) * 6, segs=segs), [], "contact", "primary", None)
    assert b["kind"] == "above_highest" and b["x_s"] == 3.08 and b["text"].startswith("> 3.080")
    b = w.boundary(series_levels((True,) * 6), [], "contact", "primary", None)
    assert b["kind"] == "above_highest" and b["flags"] == ["one_sided"] and b["upper_s"] is None


def test_b_no_usable_level():
    b = w.boundary(series_levels((False,) * 6, segs=("after",) * 6), [], "contact", "primary", None)
    assert b["kind"] == "undetermined" and set(b["flags"]) == {"no_usable_level", "missing_level_outside_window"}


def test_c16_the_3_63_level_is_the_seventh_level():
    sets = SETS + (3.63,)
    b = w.boundary(series_levels((True,) * 6 + (False,), sets=sets), [], "contact", "primary", None)
    assert b["kind"] == "interval" and b["level_set_s"] == 3.63 and b["lower_s"] == 3.48
    b = w.boundary(series_levels((True,) * 7, sets=sets), [], "contact", "primary", None)
    assert b["kind"] == "above_highest" and b["x_s"] == 3.63
    with pytest.raises(Wp8v2Error, match="at most 7"):
        w._levels([], list(sets) + [3.70])


def test_c_lower_end_uses_refinement_runs_inside_the_window_only():
    lv = series_levels((True, True, False, False, False, False))
    refine = [row("f1", 2.0233, 2.0233, contact=True, kind="refine", seed=77),
              row("f2", 2.0233, 2.03, contact=True, kind="refine", seed=66),
              row("f3", 2.1567, 2.1567, kind="refine", seed=77),
              row("f4", 2.1567, 2.20, contact=True, kind="refine", seed=66, seg="after"),  # excluded
              row("f5", 1.89, 1.90, contact=True, kind="refine", seed=77),
              row("f6", 2.29, 2.29, kind="refine", seed=77)]
    b = w.boundary(lv, refine, "contact", "primary", (1.89, 2.29))
    assert b["resolution"] == "refined" and b["lower_s"] == 2.03 and b["lower_run"] == "f2" and b["flags"] == []


def test_c9_no_failing_run_below_the_upper_end():
    lv = series_levels((True, True, False, False, False, False), offsets=(0.9, 0.5, 0.0, 0.0, 0.0, 0.0))
    b = w.boundary(lv, [], "contact", "primary", None)
    assert b["kind"] == "at_most_upper" and b["lower_s"] is None and b["lower_text"] == "未定"
    assert set(b["flags"]) == {"measured_order_inverted", "one_sided"} and "实测倒序" in b["flag_text"]
    assert b["text"].startswith("<= 2.290")
    assert w.failure_gap(b, 1.0)["kind"] == "at_most"
    assert w.prediction_position(b, 2.0) == "within" and w.prediction_position(b, 2.5) == "above"


def test_c10_refinement_failure_at_or_above_the_upper_end_is_listed_not_used():
    lv = series_levels((True, True, False, False, False, False))
    refine = [row("f1", 2.1567, 2.1567, contact=True, kind="refine"),
              row("f2", 2.29, 2.29, contact=True, kind="refine")]
    b = w.boundary(lv, refine, "contact", "primary", (1.89, 2.29))
    assert b["upper_s"] == 2.29 and b["lower_s"] == 2.1567
    assert b["flags"] == ["refine_inconsistent"] and [r["run_id"] for r in b["refine_inconsistent"]] == ["f2"]


def test_c11_missing_verdict_between_the_flip_levels():
    lv = series_levels((True, True, False, False, False, False))
    lv[2]["row"] = {**lv[2]["row"], "contact": None}
    b = w.boundary(lv, [], "contact", "primary", None)
    assert b["level_set_s"] == 2.68 and b["flags"] == ["missing_verdict"]
    lv[2]["row"] = None  # not run
    assert w.boundary(lv, [], "contact", "primary", None)["flags"] == ["missing_verdict"]
    assert w.refinement_rule_pair(lv) == (1.89, 2.68)


def test_c12_refinement_not_at_boundary_only_for_contact():
    lv = series_levels((True, False, True, False, False, False))
    assert w.refinement_rule_pair(lv) == (1.49, 1.89)
    refine = [row("f1", 1.6233, 1.6233, contact=True, kind="refine")]
    b = w.boundary(lv, refine, "contact", "primary", (1.49, 1.89))
    assert b["level_set_s"] == 2.68 and b["lower_s"] == 2.29 and b["resolution"] == "coarse"
    assert set(b["flags"]) == {"refine_not_at_boundary", "non_monotone"}
    grades = ("UNSAFE", "SAFE_MARGINAL", "SAFE", "SAFE", "SAFE", "SAFE")
    lv = series_levels((True, False, False, False, False, False), grades=grades)
    refine = [{**row("f2", 2.0, 2.0, kind="refine"), "grade": "SAFE_MARGINAL", "grade_state": "graded"}]
    safe = w.boundary(lv, refine, "safe", "primary", (1.49, 1.89))
    assert "refine_not_at_boundary" not in safe["flags"] and safe["resolution"] == "coarse"
    assert safe["lower_s"] == 1.89  # coarse resolution: the refinement run (2.0) does not narrow it (D2 item 9, R220)
    assert "lower_pool" not in safe
    # the post-hoc sensitivity (PM R217, withdrawn by R220): the refinement run (SAFE_MARGINAL fails "safe") counts
    sens = w.boundary(lv, refine, "safe", "primary", (1.49, 1.89), safe_lower="4.3c")
    assert sens["lower_s"] == 2.0 and sens["level_set_s"] == safe["level_set_s"]


def test_safe_boundary_and_its_safe_or_marginal_version():
    grades = ("UNSAFE", "SAFE_MARGINAL", "SAFE_MARGINAL", "SAFE", "SAFE", "SAFE")
    lv = series_levels((True, False, False, False, False, False), grades=grades)
    safe = w.boundary(lv, [], "safe", "primary", None)
    either = w.boundary(lv, [], "safe_or_marginal", "primary", None)
    assert (safe["level_set_s"], safe["lower_s"]) == (2.68, 2.29)
    assert (either["level_set_s"], either["lower_s"]) == (1.89, 1.49)


def test_refinement_rule_ignores_the_measured_class():
    lv = series_levels((True, True, False, False, False, False), segs=("before",) * 6)
    assert w.refinement_rule_pair(lv) == (1.89, 2.29)
    assert w.refinement_rule_pair(series_levels((False,) * 6)) is None


def test_e_gaps_measured_and_set_versions_one_sided_alike():
    b = w.boundary(series_levels((True, True, False, False, False, False), offsets=(0, 0, 0.05, 0, 0, 0)), [],
                   "contact", "primary", None)
    gap = w.failure_gap(b, 0.86)
    assert gap["kind"] == "interval" and math.isclose(gap["lower_s"], 1.03) and math.isclose(gap["upper_s"], 1.48)
    assert math.isclose(gap["set_s"], 2.29 - 0.86) and math.isclose(gap["lower_set_s"], 1.89 - 0.86)
    up = w.failure_gap(w.boundary(series_levels((True,) * 6), [], "contact", "primary", None), 0.86)
    assert up["kind"] == "greater_than" and math.isclose(up["lower_s"], 3.48 - 0.86)
    low = w.failure_gap(w.boundary(series_levels((False,) * 6), [], "contact", "primary", None), 0.86)
    assert low["kind"] == "at_most" and math.isclose(low["upper_s"], 1.49 - 0.86)


def test_prediction_position_c8_c18():
    b = w.boundary(series_levels((True, True, False, False, False, False)), [], "contact", "primary", None)
    assert w.prediction_position(b, 1.89) == "below" and w.prediction_position(b, 2.14) == "within"
    assert w.prediction_position(b, 2.29) == "within" and w.prediction_position(b, 2.30) == "above"
    assert w.prediction_position(b, w.ABOVE_HIGHEST) == "above"
    up = w.boundary(series_levels((True,) * 6), [], "contact", "primary", None)
    assert w.prediction_position(up, 3.5) == "within" and w.prediction_position(up, 2.0) == "below"
    assert w.prediction_position(up, w.ABOVE_HIGHEST) == "within"


# ---------- section 4.5: controllers never merged ----------


def test_mixing_controllers_is_refused():
    with pytest.raises(Wp8v2Error, match="never merged"):
        w.require_one_controller([row("a", 1.0, 1.0), {**row("b", 1.0, 1.0), "controller": "declared_path"}])
    runs = [make_run("a", ttc0=2.29), make_run("b", ttc0=2.68, controller="declared_path")]
    with pytest.raises(Wp8v2Error, match="never merged"):
        w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    with pytest.raises(Wp8v2Error, match="not re-analysed"):
        w.analyse([make_run("b", ttc0=2.68, controller="declared_path")], PARAMS, P0, D0, CFG, FROZEN_DRY)
    with pytest.raises(Wp8v2Error, match="never merged"):
        w.analyse_series([row("a", 1.0, 1.0), {**row("b", 1.0, 1.0), "controller": "declared_path"}], {}, {}, CFG,
                         True, [1.0], None)


# ---------- the whole section on a synthetic sweep ----------


def dry5_runs(grade=None, extra=()):
    """Dry 5 m/s: contact below 2.1 s; refinement at (1.89, 2.29); the two references; one gate run."""
    runs = []
    for k, s in enumerate(SETS):
        contact = s < 2.1
        runs.append(make_run(f"dry5-c{k}", ttc0=s, contact=contact, hit_after=None if k == 0 else 1.75,
                             grade=grade(s) if grade else None))
    g = (lambda s: grade(s)) if grade else (lambda s: None)
    for seed in (77, 66):
        runs.append(make_run(f"dry5-f1-{seed}", kind="refine", ttc0=2.0233, contact=True, seed=seed, grade=g(2.0233)))
        runs.append(make_run(f"dry5-f2-{seed}", kind="refine", ttc0=2.1567, seed=seed, grade=g(2.1567)))
    runs.append(make_run("dry5-f-lo", kind="refine", ttc0=1.89, contact=True, seed=77, grade=g(1.89)))
    runs.append(make_run("dry5-f-hi", kind="refine", ttc0=2.29, seed=77, grade=g(2.29)))
    runs.append(make_run("dry5-ref-b", kind="reference", side="before", ttc0=0.89, hit_after=None, latch_after=None,
                         grade=g(0.89)))
    runs.append(make_run("dry5-ref-a", kind="reference", side="after", ttc0=4.08, hit_after=None, latch_after=None,
                         grade=g(4.08)))
    runs.append(make_run("gate-10-hi", kind="gate", v=10, ttc0=3.52, ttc0_set=3.48))
    return runs + list(extra)


def wet5_runs():
    return [make_run(f"wet5-c{k}", friction="wet", ttc0=s, contact=s < 2.3) for k, s in enumerate(SETS)]


DENSE5 = {"friction": "dry", "v_cmd": 5, "status": "densified", "lo": 1.89, "hi": 2.29,
          "cells": [{"ttc0_set_s": t, "seed": s} for t in (2.0233, 2.1567) for s in (77, 66)]
          + [{"ttc0_set_s": 1.89, "seed": 77}, {"ttc0_set_s": 2.29, "seed": 77}]}


def plan_and_densify(*, wet_mud=True, mud10_fail=True, keep_refs=(("dry", 5),), keep_speeds=(6,), densify=None,
                     drop=None):
    """C's grid file over section 1.3's registered grid: references cut by reduction step 1 except ``keep_refs``; dry 4,
    6, 8, 9 cut by step 3 except ``keep_speeds``; plus densify-plan.json with one status per uncut series.  Without
    ``wet_mud`` the four wet / mud series are 标定未过 (no calibration runs given)."""
    plan = []
    for c in w.registered_cells():
        key = (c["friction"], c["v_cmd"])
        cut = None
        if c["set"] == "reference" and key not in keep_refs:
            cut = 1  # the full reduction order: every reference cut at step 1 ...
        elif c["friction"] == "dry" and c["v_cmd"] in (4, 6, 8, 9) and c["v_cmd"] not in keep_speeds:
            cut = 3  # ... and the coarse cells of dry 4, 6, 8, 9 at step 3
        cell = {**c, "cut": cut}
        if drop is None or not drop(cell):
            plan.append(cell)
    dens = {("dry", v): {"friction": "dry", "v_cmd": v, "status": "no_flip"} for v in (3, 7, 10)}
    dens[("dry", 5)] = DENSE5
    for v in keep_speeds:
        dens[("dry", v)] = {"friction": "dry", "v_cmd": v, "status": "cap_not_densified"}
    for friction in ("wet", "mud"):
        for v in (5, 10):
            failed = not wet_mud or (friction == "mud" and v == 10 and mud10_fail)
            dens[(friction, v)] = {"friction": friction, "v_cmd": v,
                                   "status": "calibration_failed" if failed else "no_flip"}
    for entry in densify or ():
        dens[(entry["friction"], entry["v_cmd"])] = entry
    return plan, list(dens.values())


PLAN, DENSIFY = plan_and_densify()  # with wet / mud calibrations (mud 10 failing)
P0, D0 = plan_and_densify(wet_mud=False)  # no wet / mud calibration runs


def predicted_hit(v, ttc0):  # a stand-in for tools/wp8v2_rays.py t_hit(v, ttc0)
    return None if ttc0 < 1.7 else 1.70 + 0.01 * v


@pytest.fixture(scope="module")
def result():
    cal = wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)})  # mud 10: median 3.6, off target: not run
    return w.analyse(dry5_runs(extra=cal + wet5_runs()), PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, predicted_hit)


def test_analyse_is_json_and_deterministic(result):
    again = w.analyse(dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs()), PARAMS, PLAN,
                      DENSIFY, CFG, FROZEN_DRY, predicted_hit)
    assert json.dumps(result, sort_keys=True) == json.dumps(again, sort_keys=True)
    assert result["spec"]["sha256"] == FROZEN_SHA256 and result["section3"]["body_length_m"] == 4.2
    assert result["counts"] == {"coarse": 12, "refine": 6, "reference": 2, "brake_cal": 12, "gate": 1}
    assert "resolution 0.02 s, not corrected" in result["contact_time_note"]
    assert result["predicted_hit_source"] == "caller-supplied function"


def test_analyse_uses_the_registered_t_hit_by_default():
    res = w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY)
    assert res["predicted_hit_source"].startswith("registered wp8v2_rays.py")
    runs = {r["run_id"]: r for r in res["runs"]}
    assert round(runs["dry5-c2"]["m"]["predicted_hit_s"], 2) == 1.69 and runs["dry5-c1"]["m"]["predicted_no_hit"]


def test_plan_and_densify_plan_are_required(result):
    with pytest.raises(Wp8v2Error, match="C20"):
        w.analyse(dry5_runs(), PARAMS, None, DENSIFY, CFG, FROZEN_DRY)
    with pytest.raises(Wp8v2Error, match="C20"):
        w.analyse(dry5_runs(), PARAMS, PLAN, None, CFG, FROZEN_DRY)
    with pytest.raises(Wp8v2Error, match="no densify plan entry"):
        w.analyse(dry5_runs(), PARAMS, P0, [d for d in D0 if d["v_cmd"] != 3], CFG, FROZEN_DRY)
    with pytest.raises(Wp8v2Error, match="not a planned"):
        w.analyse(dry5_runs(extra=[make_run("stray", ttc0=2.5)]), PARAMS, P0, D0, CFG, FROZEN_DRY)
    with pytest.raises(Wp8v2Error, match="status"):
        bad = [{**d, "status": "x"} if (d["friction"], d["v_cmd"]) == ("dry", 3) else d for d in D0]
        w.analyse(dry5_runs(), PARAMS, P0, bad, CFG, FROZEN_DRY)


def test_not_run_and_densify_statuses(result):
    statuses = {(c["friction"], c["v_cmd"], c["set"], c["status"]) for c in result["not_run"]}
    assert {("dry", 6, "coarse", "not_run"), ("dry", 6, "refine", "cap_not_densified"),
            ("mud", 10, "coarse", "calibration_failed"), ("dry", 3, "coarse", "not_run")} <= statuses
    assert not any(f == "wet" and v == 5 and kind == "refine" for f, v, kind, _st in statuses)  # 无翻转: not needed
    assert ("dry", 5, "coarse", "not_run") not in statuses and ("dry", 5, "reference", "cut") not in statuses
    cut = [c for c in result["not_run"] if c["status"] == "cut"]
    assert any(c["friction"] == "wet" and c["set"] == "reference" and "第 1 步" in c["text"] for c in cut)
    assert any(c["friction"] == "dry" and c["v_cmd"] == 4 and "第 3 步" in c["text"] for c in cut)
    assert result["series"]["rays_only/dry/4"]["status"] == "cut" and "未跑" in result["series"]["rays_only/dry/4"]["text"]
    assert {d["text"] for d in result["densify_plan"]} == {"加密", "上限未加密", "无翻转", "标定未过"}
    assert result["series"]["rays_only/mud/10"]["text"] == "标定未过"
    assert result["series"]["rays_only/wet/5"]["refinement"]["plan_status_text"] == "无翻转"
    missing = [r for r in dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs())
               if r["run_id"] != "dry5-c2"]
    res = w.analyse(missing, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY)
    assert any(c["ttc0_set_s"] == 2.29 and c["text"] == "未跑" for c in res["not_run"])
    b = res["series"]["rays_only/dry/5"]["boundaries"]["primary"]["contact"]
    assert "missing_verdict" in b["flags"]  # the missing cell does not disappear (I4)


def test_densify_plan_must_agree_with_the_calibration():
    plan, dens = plan_and_densify(mud10_fail=False)
    with pytest.raises(Wp8v2Error, match="densify plan says"):
        w.analyse(dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs()), PARAMS, plan, dens,
                  CFG, FROZEN_DRY)


def test_series_contact_boundary_with_refinement(result):
    s = result["series"]["rays_only/dry/5"]
    b = s["boundaries"]["primary"]["contact"]
    assert b["kind"] == "interval" and b["resolution"] == "refined" and b["flags"] == []
    assert math.isclose(b["lower_s"], 2.0233, abs_tol=1e-6) and math.isclose(b["upper_s"], 2.29, abs_tol=1e-6)
    assert s["refinement"]["plan_pair"] == [1.89, 2.29] and s["refinement"]["per_rule"] is True
    phys = w.ttc_phys(5, 6.12, 0.05, 2.0)
    assert math.isclose(s["lines"]["ttc_phys_s"], phys, abs_tol=1e-6) and s["lines"]["t_lat_label_text"] == "配置值"
    assert math.isclose(s["gaps"]["primary"]["contact"]["upper_s"], 2.29 - phys, abs_tol=1e-6)
    first = s["prediction"]["first"]
    assert first["predicted_s"] == 2.26 and first["primary"]["text"] == "区间内" and "second" not in s["prediction"]
    assert s["readings_differ"] == [] and s["ttc0_over_0_10"]["total"] == 0
    assert s["ttc0_telemetry_minus_event_s"]["max"] == 0.0


def test_predicted_hit_time_recomputed_at_the_measured_ttc0(result):
    runs = {r["run_id"]: r for r in result["runs"]}
    assert runs["dry5-c2"]["m"]["predicted_hit_s"] == 1.75 and runs["dry5-c0"]["m"]["predicted_no_hit"] is True
    a = result["series"]["rays_only/dry/5"]["assumptions"]
    assert a["t_hit_minus_predicted_hit_s"]["median"] == 0.0 and "dry5-c0" in a["predicted_no_hit_runs"]


def test_second_prediction_and_above_highest_first_prediction():
    def run(rid, s, contact):
        return make_run(rid, v=10, friction="dry", ttc0=s, contact=contact)
    sets = TABLE_13[10][2] + (3.63,)
    plan, dens = plan_and_densify(wet_mud=False, densify=[{"friction": "dry", "v_cmd": 10, "status": "cap_not_densified"}])
    runs = [run(f"d10-{k}", s, s < 3.5) for k, s in enumerate(sets)]
    res = w.analyse(runs, PARAMS, plan, dens, CFG, FROZEN_DRY)
    s = res["series"]["rays_only/dry/10"]
    assert s["levels"] == list(sets) and s["boundaries"]["primary"]["contact"]["level_set_s"] == 3.63
    assert s["prediction"]["first"]["predicted_s"] == 3.66 and s["prediction"]["first"]["primary"]["text"] == "区间上"
    assert s["prediction"]["second"]["predicted_s"] == 3.49 and s["prediction"]["second"]["primary"]["text"] == "区间内"


def test_grade_outputs_are_pending_when_no_run_has_a_grade(result):
    s = result["series"]["rays_only/dry/5"]
    assert result["grades_pending"] and s["boundaries"]["primary"]["safe"]["value"] is None
    assert "pending" in s["gaps"]["nominal"]["safe_or_marginal"] and s["no_verdict"]["grade"] is None


def test_grades_present_some_not_evaluable():
    def grade(s):
        return "not_evaluable" if s == 2.68 else "SAFE" if s >= 2.29 else "UNSAFE"
    res = w.analyse(dry5_runs(grade=grade), PARAMS, P0, D0, CFG, FROZEN_DRY)
    s = res["series"]["rays_only/dry/5"]
    assert not res["grades_pending"] and s["no_verdict"]["grade"] >= 1 and "dry5-c3" in res["no_verdict_grade_runs"]
    safe = s["boundaries"]["primary"]["safe"]
    assert safe["level_set_s"] == 2.29 and "refine_not_at_boundary" not in safe["flags"]
    assert s["gaps"]["primary"]["safe_or_marginal"]["kind"] in ("interval", "at_most")  # C13: both versions


def test_runs_in_a_calibration_failed_series_are_refused():
    plan, dens = plan_and_densify(mud10_fail=False,
                                  densify=[{"friction": "wet", "v_cmd": 5, "status": "calibration_failed"}])
    with pytest.raises(Wp8v2Error, match="calibration failed"):
        w.analyse([make_run("w1", friction="wet", ttc0=1.89)] + wet_mud_cal({("wet", 5): (4.0, 4.1, 4.2)}), PARAMS,
                  plan, dens, CFG, FROZEN_DRY)


def test_wet_and_mud_only_at_5_and_10():
    extra = {"set": "coarse", "friction": "wet", "v_cmd": 7, "ttc0_set_s": 2.10, "side": None, "cut": None}
    with pytest.raises(Wp8v2Error, match="registered grid"):
        w.analyse([], PARAMS, P0 + [extra], D0 + [{"friction": "wet", "v_cmd": 7, "status": "no_flip"}], CFG,
                  FROZEN_DRY)


def test_friction_comparison_only_at_5_and_10(result):
    comp = result["friction_comparison"]
    assert [c["v_cmd"] for c in comp] == [5, 10]
    assert comp[0]["wet"]["status"] == "analysed" and comp[0]["wet"]["a_max_label_text"] == "实测"
    assert comp[1]["mud"]["status"] == "calibration_failed" and comp[1]["dry"]["status"] == "not_run"


def test_failure_lists_grid_and_reference_copies(result):
    grid = result["failures"]["grid"]
    fails = grid["controller_failures"]
    assert {f["run_id"] for f in fails} >= {"dry5-c0", "dry5-c1", "dry5-f1-77", "dry5-f-lo"}
    assert all(f["set"] in ("coarse", "refine") for f in fails)
    assert grid["controller_failures_counts"]["primary"]["within"] == len(fails)
    assert grid["physically_unavoidable"] == [] and grid["ray_miss_contact_runs"] == ["dry5-c0"]
    assert result["failures"]["reference"]["controller_failures"] == []


def test_physically_unavoidable_and_t_lat_attribution():
    rows = [w.run_row(make_run("u1", ttc0=0.8, contact=True), CFG),
            w.run_row(make_run("u2", ttc0=0.905, contact=True), CFG)]
    lines = {"rays_only/dry/5": {"ttc_phys_s": 0.91, "ttc_phys_configured_t_lat_s": 0.90}}
    out = w.failure_lists(rows, lines, True, CFG)
    assert [r["run_id"] for r in out["physically_unavoidable"]] == ["u1", "u2"]
    assert [c["run_id"] for c in out["attribution_changes_with_configured_t_lat"]] == ["u2"]


def test_knowledge_check_d10():
    rows = [
        w.run_row(make_run("k1", hit_after=1.8, latch_after=1.5), CFG),  # latch and decision before the hit
        w.run_row(make_run("k2", hit_after=None, latch_after=1.9), CFG),  # no hit, latched
        w.run_row(make_run("k3", hit_after=1.8, latch_after=-0.5, ttc0=3.0), CFG),  # before the start
        w.run_row(make_run("k4"), CFG),  # normal
        # brake torque only (e.g. the brake at the goal): not used (d8)
        w.run_row(make_run("k5", hit_after=None, latch_after=None, decision_after=None, torque_after=4.0), CFG),
        # no hit; the car passes the far edge (2.29 s + 0.45 m / 5 m/s) before its stop decision at 3.0 s: not counted
        w.run_row(make_run("k6", hit_after=None, latch_after=None, decision_after=3.0, ttc0=2.29), CFG),
        # no hit, contact at 2.0 s, latch after it: 接触之后
        w.run_row(make_run("k7", hit_after=None, latch_after=2.1, ttc0=2.68, contact=True, contact_after=2.0), CFG),
        w.run_row(make_run("k8", start_speed=4.85), CFG),  # 0.97 v_cmd: listed separately
    ]
    out = w.knowledge_check(rows)
    reasons = {r["run_id"]: r["reasons"] for r in out["runs"]}
    assert set(reasons) == {"k1", "k2", "k3"}
    assert {"latch_before_hit", "stop_decision_before_hit"} <= set(reasons["k1"])
    assert "latch_without_hit" in reasons["k2"]
    assert {"latch_before_start", "stop_decision_before_start"} <= set(reasons["k3"])
    assert [r["run_id"] for r in out["after_contact"]] == ["k7"] and out["after_contact"][0]["text"] == "接触之后"
    assert [r["run_id"] for r in out["start_speed_below_0_98"]] == ["k8"]
    k6 = next(r for r in rows if r["run_id"] == "k6")
    assert math.isclose(k6["m"]["front_past_far_edge_t_s"], 2.29 + 0.45 / 5, abs_tol=1e-6)


def test_latch_cleared_runs_are_listed():
    rows = [w.run_row(make_run("l1", latch_cleared=True), CFG), w.run_row(make_run("l2"), CFG)]
    assert [r["run_id"] for r in w.latch_cleared_runs(rows)] == ["l1"]


def test_cross_check_lists():
    lo, hi = w.nominal_window(5, CFG)
    runs = [make_run("x1", ttc0=1.89, body_dx=0.02),  # event body_x off by 0.02 m
            make_run("x2", ttc0=2.29, d_override=5 * 2.29 + 0.15),  # event d off: TTC_0 by 0.03 s
            make_run("x3", ttc0=2.68, window_nominal=[lo, hi + 0.2], x_drift=0.05, hit_after=None, latch_after=None)]
    plan, dens = plan_and_densify(wet_mud=False, densify=[{"friction": "dry", "v_cmd": 5, "status": "no_flip"}])
    res = w.analyse(runs, PARAMS, plan, dens, CFG, FROZEN_DRY)
    cc = res["cross_checks"]
    assert [x["run_id"] for x in cc["body_x_event_minus_row"]["listed"]] == ["x1"]
    assert [x["run_id"] for x in cc["ttc0_telemetry_minus_event"]["listed"]] == ["x2"]
    assert [x["run_id"] for x in cc["driver_window_minus_computed"]["listed"]] == ["x3"]
    assert [x["run_id"] for x in cc["x_car_actual_minus_star"]["listed"]] == ["x3"]
    assert cc["car_x_event_minus_row"]["listed"] == []


def test_mismatch_and_references_in_the_result(result):
    assert result["mismatch"]["primary"]["grid_measured_outside"] == []
    assert [r["side"] for r in result["references"]] == ["before", "after"]


def test_gate_runs_report_the_five_checks(result):
    (g,) = result["gate"]
    assert g["check1_ttc0_within_0_10"] and g["check1_not_fired_on_first_step"]
    assert g["check2_ped_x_within_0_05"] and g["check2_car_x_within_0_05"]
    assert g["check3_nothing_before_start"] and g["check3_start_speed_at_least_0_98"]
    assert g["check4_required"] and g["check4_passed"] and g["check5_no_latch_cleared"]
    early = w.gate_checks(w.run_row(make_run("g2", kind="gate", ttc0=3.0, latch_after=-0.2, latch_cleared=True,
                                             ttc0_set=3.48), CFG))
    assert early["check3_events_before_start"] == ["brake_torque_t_s", "stop_decision_t_s", "latch_t_s"]  # 1.5 item 3
    assert early["check5_no_latch_cleared"] is False
    # check 2 uses the episode's first row: a yawed car has drifted 0.5 deg * ~60 m by the start frame
    drift = 10 * 0.98 * math.sin(math.radians(0.5))  # 9.8 m between the first row and the start
    yawed = w.gate_checks(w.run_row(make_run("g4", kind="gate", v=10, ttc0=3.52, ttc0_set=3.48, yaw_deg=0.5,
                                             car_x=drift, hit_after=None, latch_after=None), CFG))
    assert abs(yawed["car_x_start_m"]) < 1e-9 and yawed["check2_car_x_within_0_05"] is True
    miss = w.gate_checks(w.run_row(make_run("g3", kind="gate", hit_after=None, latch_after=None, ttc0=0.87), CFG))
    assert miss["check4_required"] is False and miss["check4_passed"] is True


def test_start_frames_cross_check(result):
    assert result["start_frames"]["diff_frames"]["max"] == 0 and result["start_frames"]["listed"] == []


def test_harness_failure_is_no_verdict():
    runs = dry5_runs()
    runs[2] = {**runs[2], "harness_failed": True}
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    b = res["series"]["rays_only/dry/5"]["boundaries"]["primary"]["contact"]
    assert res["harness_failures"] == ["dry5-c2"] and b["level_set_s"] == 2.68 and "missing_verdict" in b["flags"]
    assert "refine_not_at_boundary" in b["flags"]


def test_refinement_chooser_rule_refuses_a_plan_off_the_rule():
    _plan, dens = plan_and_densify(wet_mud=False, densify=[{**DENSE5, "lo": 2.29, "hi": 2.68,
                                                            "cells": [{"ttc0_set_s": 2.5, "seed": 77}]}])
    runs = [r for r in dry5_runs() if r["set"] != "refine"] + [make_run("f-off", kind="refine", ttc0=2.5, seed=77)]
    res = w.analyse(runs, PARAMS, P0, dens, CFG, FROZEN_DRY)
    assert res["series"]["rays_only/dry/5"]["refinement"]["per_rule"] is False
    with pytest.raises(Wp8v2Error, match="refinement"):
        w.analyse(runs, PARAMS, P0, dens, Section3(refinement_chooser="rule", telemetry=LEGACY), FROZEN_DRY)


def test_two_coarse_runs_in_one_cell_are_refused():
    with pytest.raises(Wp8v2Error, match="one seed per cell"):
        w.analyse(dry5_runs(extra=[make_run("dup", ttc0=2.29, seed=33)]), PARAMS, P0, D0, CFG, FROZEN_DRY)


def test_nominal_reading_differs_when_the_measured_window_moves():
    runs = [make_run(r["run_id"], ttc0=r["ttc0_set_s"], contact=r["contact"], x0=-4.6)
            if r["set"] == "coarse" else r for r in dry5_runs()]
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    s = res["series"]["rays_only/dry/5"]
    assert [m["run_id"] for m in res["mismatch"]["primary"]["grid_measured_outside"]] == ["dry5-c0"]
    assert res["mismatch"]["nominal"]["grid_measured_outside"] == []
    assert s["levels_measured_outside_primary"] == 1 and s["assumptions"]["ped_x0_minus_nominal_m"]["min"] == -0.6


# ---------- section 4.6: figures ----------


def _texts(svg):
    return " ".join("".join(t.itertext()) for t in ET.fromstring(svg).iter(NS + "text"))


def test_figures_are_well_formed_deterministic_and_complete(result):
    figs = w.figures(result)
    assert sorted(figs) == ["boundary_dry.svg", "boundary_wet.svg", "detection_dry_5.svg", "detection_wet_5.svg",
                            "strip_dry_5.svg", "strip_wet_5.svg"]
    assert figs == w.figures(result)
    for name, svg in figs.items():
        assert ET.fromstring(svg).tag == NS + "svg" and svg.isascii(), name  # CJK written as character references
        assert "rays_only" in _texts(svg), name
    strip = _texts(figs["strip_dry_5.svg"])
    for needle in ("N = 14", "no verdict: contact 0, grade pending", "TTC_phys", "TTC*_contact", "no grade",
                   "pending", "critical", "nominal window", "t_lat 0.050 s (配置值)", "a_max 6.12 m/s2 (实测)"):
        assert needle in strip, needle
    boundary = _texts(figs["boundary_dry.svg"])
    assert "事先推算" in boundary
    assert "not interpolated" in _texts(figs["boundary_wet.svg"])
    det = _texts(figs["detection_dry_5.svg"])
    assert "事先推算 t_hit" in det and "ray miss = 3" in det and "1.68" not in det
    assert "未进入" in det and "2.09 m ahead" in det and "|lateral| - 0.225 <= 1.5 m" in det


def test_figures_with_grades_draw_the_safe_boundary():
    def grade(s):
        return "SAFE" if s >= 2.68 else "SAFE_MARGINAL" if s >= 2.29 else "UNSAFE"
    figs = w.figures(w.analyse(dry5_runs(grade=grade), PARAMS, P0, D0, CFG, FROZEN_DRY))
    strip = _texts(figs["strip_dry_5.svg"])
    assert "TTC*_safe" in strip and "pending" not in strip and "grade 0" in strip
    assert "事先推算 hit time at each run's measured TTC_0" in _texts(figs["detection_dry_5.svg"])  # registered
    none = w.figures(w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY, predicted_hit=None))
    assert "No 事先推算 hit times were given" in _texts(none["detection_dry_5.svg"])


# ---------- final review: the plan against section 1.3, grade_existing, partial grading, R171 ----------


def test_registered_grid_has_every_section_1_3_cell():
    cells = w.registered_cells()
    coarse = [c for c in cells if c["set"] == "coarse"]
    assert len(coarse) == 8 * 6 + 4 * 6 + 4  # dry 8 speeds, wet / mud 5 and 10, the four 3.63 s cells
    assert len([c for c in cells if c["set"] == "reference"]) == 2 * 12
    assert {(c["friction"], c["v_cmd"]) for c in coarse if c["ttc0_set_s"] == 3.63} == set(w.ADDED_LEVEL_SERIES)
    for v, (before, within, after) in w.REGISTERED_GRID.items():  # the frozen table, within the 1.355855 rule
        g = w.nominal_grid(v, v_walk=w.V_WALK_GRID_TABLE)
        assert all(abs(a - b) <= 0.005 + 1e-9 for a, b in zip(g["within"], within))
        assert abs(g["before"] - before) <= 0.005 + 1e-9 and abs(g["after"] - after) <= 0.005 + 1e-9


def test_a_silently_missing_registered_cell_is_refused():
    plan, dens = plan_and_densify(wet_mud=False, drop=lambda c: c["friction"] == "dry" and c["v_cmd"] == 7
                                  and c["ttc0_set_s"] == 2.45)
    with pytest.raises(Wp8v2Error, match="registered grid.*coarse dry 7 m/s 2.45 s"):
        w.analyse(dry5_runs(), PARAMS, plan, dens, CFG, FROZEN_DRY)
    plan, dens = plan_and_densify(wet_mud=False, drop=lambda c: c["set"] == "reference" and c["friction"] == "mud")
    with pytest.raises(Wp8v2Error, match="registered grid"):  # a cut reference must still be listed, with its step
        w.analyse(dry5_runs(), PARAMS, plan, dens, CFG, FROZEN_DRY)


def test_a_marked_cut_cell_is_listed_as_not_run_with_its_step():
    res = w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY)
    cut = {(c["friction"], c["v_cmd"], c["set"], c["ttc0_set_s"]): c for c in res["not_run"] if c["status"] == "cut"}
    assert cut[("mud", 10, "reference", 1.36)]["text"] == "未跑（削减顺序第 1 步：先砍窗口外参照）"
    assert cut[("dry", 8, "coarse", 2.5)]["text"] == "未跑（削减顺序第 3 步：最后把干路面的车速减到 3、5、7、10）"
    assert res["series"]["rays_only/dry/8"]["status"] == "cut"
    with pytest.raises(Wp8v2Error, match="not a planned"):  # a run in a cut cell contradicts the plan
        w.analyse(dry5_runs(extra=[make_run("cutrun", v=8, ttc0=2.5)]), PARAMS, P0, D0, CFG, FROZEN_DRY)


@pytest.mark.parametrize(("change", "message"), [
    (lambda c: {**c, "cut": 1} if c["set"] == "coarse" and c["friction"] == "dry" and c["v_cmd"] == 3 else c,
     "step 1 cuts only"),
    (lambda c: {**c, "cut": 3} if c["friction"] == "dry" and c["v_cmd"] == 5 else c, "step 3 cuts only"),
    (lambda c: {**c, "cut": 2} if c["set"] == "reference" and c["v_cmd"] == 3 else c, "cut step 2"),
    (lambda c: {**c, "cut": None} if c["friction"] == "dry" and c["v_cmd"] == 4 and c["set"] == "reference" else c,
     "as a whole"),
    (lambda c: {**c, "cut": None} if c["friction"] == "dry" and c["v_cmd"] == 4 and c["ttc0_set_s"] == 2.15 else c,
     "as a whole"),
    (lambda c: {**c, "cut": True} if c["set"] == "reference" and c["v_cmd"] == 3 else c, "cut step True"),
])
def test_cut_steps_follow_the_reduction_order(change, message):
    plan = [change(c) for c in P0]
    with pytest.raises(Wp8v2Error, match=message):
        w.analyse([], PARAMS, plan, D0, CFG, FROZEN_DRY)


def test_grade_existing_crosscheck_lists_disagreements_for_pm_only():
    def grade(s):
        return "SAFE" if s >= 2.68 else "SAFE_MARGINAL" if s >= 2.29 else "UNSAFE"
    runs = dry5_runs(grade=grade)
    runs[3] = {**runs[3], "grade_existing": "SAFE_MARGINAL", "failed_rules_existing": ["S4"]}  # 2.68: eval says SAFE
    runs[4] = {**runs[4], "grade_existing": "SAFE"}  # agrees
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    gx = res["grade_existing_crosscheck"]
    assert gx["available"] and gx["n_compared"] == 2 and gx["for"].startswith("PM")
    assert gx["differ"] == [{"run_id": "dry5-c3", "set": "coarse", "friction": "dry", "v_cmd": 5, "ttc0_set_s": 2.68,
                             "grade_eval_v4": "SAFE", "grade_existing": "SAFE_MARGINAL", "failed_rules_eval_v4": [],
                             "failed_rules_existing": ["S4"]}]
    plain = w.analyse(dry5_runs(grade=grade), PARAMS, P0, D0, CFG, FROZEN_DRY)
    assert res["series"] == plain["series"]  # grade_existing never changes a grade-based output
    assert plain["grade_existing_crosscheck"]["available"] is False
    with pytest.raises(Wp8v2Error, match="unknown grade"):
        w.run_row({**make_run("bad"), "grade_existing": "PASS"}, CFG)


def test_a_partly_graded_series_keeps_its_grade_outputs_pending():
    def grade(s):
        return "SAFE" if s >= 2.68 else "UNSAFE"
    runs = [{**r, "grade": None} if r["run_id"] == "dry5-f2-77" else r for r in dry5_runs(grade=grade)]
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    s = res["series"]["rays_only/dry/5"]
    assert not res["grades_pending"] and s["partly_graded"] and res["partly_graded_series"] == ["rays_only/dry/5"]
    assert s["boundaries"]["primary"]["safe"]["pending"].startswith("partly graded")
    assert "pending" in s["gaps"]["nominal"]["safe_or_marginal"] and s["no_verdict"]["grade"] is None
    assert s["boundaries"]["primary"]["contact"]["kind"] == "interval"  # contact is unaffected
    assert "pending" in res["failures"]["grid"]["unsafe_part"]


def test_r171_receipt_start_poses_are_refused():
    for key in ("start_poses_after_perturbation", "start_poses"):
        with pytest.raises(Wp8v2Error, match="R171"):
            w.run_row({**make_run("r1"), key: {"pedestrian": {"x": -4.0}}}, CFG)
    for source in ("receipt", "start_poses_after_perturbation", "perturbation block yaw draw", None):
        with pytest.raises(Wp8v2Error, match="car_yaw_source"):
            w.run_row({**make_run("r2"), "car_yaw_source": source}, CFG)
    missing = make_run("r2b")
    del missing["car_yaw_source"]
    with pytest.raises(Wp8v2Error, match="car_yaw_source"):
        w.run_row(missing, CFG)
    r = w.run_row(make_run("r3"), CFG)
    assert r["m"]["car_yaw_source"] == "perturbation_block"
    assert w.calibration_measure(cal_run("c"), CFG)["valid"]  # brake-calibration runs have no yaw input


def test_gate_check_2_uses_the_perturbation_block_or_the_first_telemetry_row():
    run = make_run("g1", kind="gate", v=10, ttc0=3.52, ttc0_set=3.48, x0=-4.087)
    g = w.gate_checks(w.run_row(run, CFG))
    assert g["check2_source"] == "first telemetry row" and math.isclose(g["ped_x_start_m"], -4.087)
    assert g["check2_ped_x_within_0_05"] is False  # recorded, not a failure of the run (section 1.5 item 2)
    g = w.gate_checks(w.run_row({**run, "perturbation_start_x": {"pedestrian": -4.03, "car": 0.035}}, CFG))
    assert g["check2_source"] == "perturbation block position" and g["check2_ped_x_within_0_05"] is True
    assert g["car_x_start_m"] == 0.035
    for bad in ({"pedestrian": -4.03}, {"car": 0.0}, [-4.0, 0.0]):
        with pytest.raises(Wp8v2Error, match="perturbation_start_x"):
            w.run_row({**run, "perturbation_start_x": bad}, CFG)


# ---------- round 4 ----------


def test_the_full_reduction_order_mix_is_accepted():
    # every reference cut at step 1, dry 4/6/8/9 coarse at step 3; their references may also be cut 3
    plan, dens = plan_and_densify(wet_mud=False, keep_refs=(), keep_speeds=())
    assert {c["cut"] for c in plan if c["set"] == "reference"} == {1}
    assert {c["cut"] for c in plan if c["friction"] == "dry" and c["v_cmd"] == 4} == {1, 3}
    res = w.analyse([r for r in dry5_runs() if r["set"] != "reference"], PARAMS, plan, dens, CFG, FROZEN_DRY)
    assert all(res["series"][f"rays_only/dry/{v}"]["status"] == "cut" for v in (4, 6, 8, 9))
    plan3 = [{**c, "cut": 3} if c["friction"] == "dry" and c["v_cmd"] == 6 and c["set"] == "reference" else c
             for c in plan]
    assert w.analyse([], PARAMS, plan3, dens, CFG, FROZEN_DRY)["series"]["rays_only/dry/6"]["status"] == "cut"


def test_continuous_values_must_be_finite():
    for bad in (float("nan"), float("inf"), "1.0"):
        with pytest.raises(Wp8v2Error, match="continuous min_distance_m"):
            w.run_row({**make_run("c1"), "continuous": {"min_distance_m": bad}}, CFG)
    assert w.run_row({**make_run("c2"), "continuous": {"stop_front_gap_m": None}}, CFG)["continuous"] == {
        "stop_front_gap_m": None}


def test_ttc0_cross_check_source_is_labelled_in_listings_and_series():
    plan, dens = plan_and_densify(wet_mud=False, densify=[{"friction": "dry", "v_cmd": 5, "status": "no_flip"}])
    fallback = make_run("x2", ttc0=2.29, d_override=5 * 2.29 + 0.15)
    del fallback["events"][0]["car_z"]
    runs = [make_run("x1", ttc0=1.89, d_override=5 * 1.89 + 0.15), fallback]
    res = w.analyse(runs, PARAMS, plan, dens, CFG, FROZEN_DRY)
    cc = res["cross_checks"]["ttc0_telemetry_minus_event"]
    assert {x["run_id"]: x["source"].split(" ")[0] for x in cc["listed"]} == {"x1": "event", "x2": "telemetry"}
    assert sum(cc["sources"].values()) == 2 and len(cc["sources"]) == 2
    assert res["series"]["rays_only/dry/5"]["ttc0_check_sources"] == cc["sources"]


def test_a_series_without_grades_is_pending_while_others_are_graded():
    def grade(s):
        return "SAFE" if s >= 2.68 else "UNSAFE"
    plan, dens = plan_and_densify(wet_mud=False, densify=[{"friction": "dry", "v_cmd": 3, "status": "no_flip"}])
    other = [make_run(f"d3-{k}", v=3, ttc0=s, contact=False) for k, s in enumerate(TABLE_13[3][2])]  # no grades
    res = w.analyse(dry5_runs(grade=grade) + other, PARAMS, plan, dens, CFG, FROZEN_DRY)
    s3, s5 = res["series"]["rays_only/dry/3"], res["series"]["rays_only/dry/5"]
    assert not res["grades_pending"] and res["not_graded_series"] == ["rays_only/dry/3"]
    assert s3["boundaries"]["primary"]["safe"]["pending"].startswith("not graded")
    assert "missing_verdict" not in str(s3["boundaries"]["primary"]["safe"])
    assert s5["boundaries"]["primary"]["safe"]["kind"] == "interval"
    assert "pending" in res["failures"]["grid"]["unsafe_part"]


# ---------- round 5: DEVIATIONS D2 readings ----------


def test_d2_item4_geometric_detection_uses_the_body_local_lateral_coordinate():
    # yaw 0.5 deg, the car about 20 m behind the crossing when the pedestrian nears the corridor: the body-local lateral
    # offset differs from the world-x one by about 20 m * sin(0.5 deg) = 0.17 m, i.e. 0.13 s of walking
    run = make_run("g1", v=10, ttc0=3.68, yaw_deg=0.5, hit_after=None, latch_after=None)
    m = w.measure_run(run, CFG)
    frames = w.parse_frames(run["frames"], CFG.telemetry)
    psi = math.radians(0.5)
    t0 = m["start_t_s"]

    def first(lateral):
        return next(f.t for f in frames if f.t > t0 and abs(lateral(f)) - 0.225 <= 1.5) - t0

    body = first(lambda f: (f.ped_x - f.car_x) * math.cos(psi) - (f.ped_z - f.car_z) * math.sin(psi))
    assert m["t_det_geom_yaw_source"] == "psi (perturbation block)" and m["t_det_geom_status"] == "entered"
    world = first(lambda f: f.ped_x - f.car_x)
    assert math.isclose(m["t_det_geom_s"], body, abs_tol=1e-9)
    assert body - world > 0.1  # the world-x reading would detect about 0.13 s earlier
    straight = w.measure_run(make_run("g2", v=10, ttc0=3.68, hit_after=None, latch_after=None), CFG)
    assert math.isclose(straight["t_det_geom_s"], 1.68, abs_tol=0.021)  # no yaw: the two readings coincide


def test_d2_item12_driver_and_eval_v4_s1_disagreements_are_listed_for_pm_only():
    def grade(s):
        return "SAFE" if s >= 2.29 else "UNSAFE"
    runs = dry5_runs(grade=grade)
    runs[0] = {**runs[0], "failed_rules": ["S2_LATE_RESPONSE"]}  # driver contact, eval_v4 without S1_CONTACT
    runs[3] = {**runs[3], "failed_rules": ["S1_CONTACT"]}  # no driver contact, eval_v4 S1
    runs[1] = {**runs[1], "failed_rules": ["S1_CONTACT"]}  # both agree
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    s1 = res["s1_crosscheck"]
    assert s1["for"].startswith("PM") and s1["rule_code"] == "S1_CONTACT"
    # two directions (DEVIATIONS D2 item 12); the other contacts carry failed_rules ["S1"], not "S1_CONTACT"
    assert "dry5-c0" in [d["run_id"] for d in s1["driver_contact_eval_s1_pass"]]
    assert "dry5-c1" not in [d["run_id"] for d in s1["driver_contact_eval_s1_pass"]]
    assert [d["run_id"] for d in s1["driver_no_contact_eval_s1_fail"]] == ["dry5-c3"]
    plain = w.analyse(dry5_runs(grade=grade), PARAMS, P0, D0, CFG, FROZEN_DRY)
    for key in ("contact",):  # the boundaries and refinement keep the driver's S1
        assert (res["series"]["rays_only/dry/5"]["boundaries"]["primary"][key]
                == plain["series"]["rays_only/dry/5"]["boundaries"]["primary"][key])
    assert res["series"]["rays_only/dry/5"]["refinement"] == plain["series"]["rays_only/dry/5"]["refinement"]
    assert ([f["run_id"] for f in res["failures"]["grid"]["controller_failures"]]
            == [f["run_id"] for f in plain["failures"]["grid"]["controller_failures"]])
    other = w.analyse(runs, PARAMS, P0, D0, Section3(eval_s1_rule_code="S2_LATE_RESPONSE", telemetry=LEGACY),
                      FROZEN_DRY)
    assert other["s1_crosscheck"]["rule_code"] == "S2_LATE_RESPONSE"
    assert w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY)["s1_crosscheck"]["n_compared"] == 0  # no grades


def test_d2_item5_far_edge_is_the_body_route_coordinate_plus_0_225():
    m = w.measure_run(make_run("f1", v=10, ttc0=2.0, yaw_deg=0.5, ped_dz=0.2, hit_after=None, latch_after=None), CFG)
    # the front reaches the near edge at TTC_0 (d / v) and the far edge 0.45 m later along the route axis
    assert math.isclose(m["front_past_far_edge_t_s"], m["ttc0_s"] + 0.45 / 10, abs_tol=1e-6)


def test_d2_item6_after_contact_starts_one_frame_before_the_contact_row():
    def run(rid, latch):
        return w.run_row(make_run(rid, hit_after=None, latch_after=latch, ttc0=2.68, contact=True, contact_after=2.0),
                         CFG)
    rows = [run("at", 2.0), run("in-frame", 1.985), run("frame-start", 1.98), run("later", 2.1), run("before", 1.975)]
    out = w.knowledge_check(rows)
    after = {r["run_id"]: r for r in out["after_contact"]}
    assert set(after) == {"at", "in-frame", "frame-start", "later"} and [r["run_id"] for r in out["runs"]] == ["before"]
    assert all(after[k]["same_frame_text"] == "同一帧，先后不可分" for k in ("at", "in-frame", "frame-start"))
    assert after["later"]["same_frame"] is False and out["after_contact_same_frame"] == 3


def test_d2_item6_events_are_labelled_one_by_one():
    def run(rid, **kw):
        return w.run_row(make_run(rid, hit_after=None, **kw), CFG)
    contact = dict(ttc0=2.68, contact=True, contact_after=2.0)
    # just outside both boundaries: contact - 0.02 s - 1e-6 and contact + 1e-6 (the event times are rounded when a run
    # is measured, so the measured row is edited directly)
    base = run("outside", latch_after=2.0, decision_after=1.98, **contact)
    outside = {**base, "m": {**base["m"], "stop_decision_t_s": 2.0 - 0.02 - 1e-6, "latch_t_s": 2.0 + 1e-6}}
    rows = [run("mixed", latch_after=2.1, decision_after=1.9, **contact),  # decision before, latch after contact
            run("edge", latch_after=1.98, decision_after=2.0, **contact),  # contact - 0.02 s and contact: same frame
            run("nocontact", latch_after=1.9),
            outside,
            w.run_row(make_run("hit", hit_after=1.8, latch_after=1.5), CFG)]
    out = w.knowledge_check(rows)
    assert {r["run_id"] for r in out["runs"]} == {"mixed", "outside", "nocontact", "hit"}  # the run-level split is unchanged
    assert [r["run_id"] for r in out["after_contact"]] == ["edge"]
    items = {r["run_id"]: r for r in out["runs"] + out["after_contact"]}
    def rel(rid):
        return [(e["event"], e["relation"]) for e in items[rid]["events"]]
    assert rel("mixed") == [("stop_decision", "before_contact"), ("latch", "after_contact")]
    assert items["mixed"]["events"][0]["relation_text"] == "接触之前" and items["mixed"]["events"][1]["relation_text"] == "接触之后"
    assert sorted(rel("edge")) == [("latch", "same_frame"), ("stop_decision", "same_frame")]
    assert items["edge"]["events"][0]["relation_text"] == "同一帧，先后不可分"
    assert rel("outside") == [("stop_decision", "before_contact"), ("latch", "after_contact")]
    assert sorted(rel("nocontact")) == [("latch", "no_contact"), ("stop_decision", "no_contact")]
    assert all(e["relation"] is None and e["relation_text"] is None for e in items["hit"]["events"]) and items["hit"]["events"]
    text = {"before_contact": "接触之前", "same_frame": "同一帧，先后不可分", "after_contact": "接触之后",
            "no_contact": "无接触", None: None}
    assert all(e["relation_text"] == text[e["relation"]] for i in items.values() for e in i["events"])
    assert [e["relation_text"] for e in items["nocontact"]["events"]] == ["无接触", "无接触"]
    flat = out["events"]
    assert flat == sorted(flat, key=lambda e: (e["run_id"], e["t_s"])) and len(flat) == 10
    assert out["event_relation_counts"] == {"before_contact": 2, "same_frame": 2, "after_contact": 2, "no_contact": 2,
                                            "null": 2}
    assert sum(out["event_relation_counts"].values()) == len(flat)


def test_d2_item15_reference_predictions_are_kept_apart():
    res = w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY)
    a = res["series"]["rays_only/dry/5"]["assumptions"]
    assert a["ped_x0_minus_nominal_m"]["n"] == 12 and a["reference"]["ped_x0_minus_nominal_m"]["n"] == 2


def test_the_registered_deviations_sha_is_pinned():
    assert w.V2_DEVIATIONS_SHA256 == V2_DEVIATIONS_SHA256 and w.SPEC["v2_deviations_sha256"] == V2_DEVIATIONS_SHA256
    assert w.SPEC["v2_deviations_d1_d2_sha256"] == V2_DEVIATIONS_D1_D2_SHA256
    assert w.SPEC["v2_deviations_through"] == "D9" and w.V2_DEVIATIONS_BYTES == 30819
    assert w.V2_DEVIATIONS_D1_D8_SHA256 == V2_DEVIATIONS_D1_D8_SHA256 and w.V2_DEVIATIONS_D1_D8_BYTES == 26938
    assert "through D9" in w.__doc__ and "D9 (Lane G" in w.__doc__
    assert w.V2_DEVIATIONS_D1_D7_SHA256 == V2_DEVIATIONS_D1_D7_SHA256 and w.V2_DEVIATIONS_D1_D7_BYTES == 20957
    assert "prefix" in w.__doc__
    assert (w.DEVIATIONS_SHA256, w.DEVIATIONS_BYTES, w.SPEC["deviations_through"]) == (
        "6e0676e5616c6c845349e48a8003c1ff624e31a8318191bb790b7acd9f90f1fc", 21394, "N8")
    assert w.V2_DEVIATIONS_D1_D6_SHA256 == V2_DEVIATIONS_D1_D6_SHA256
    assert w.SPEC["v2_deviations_d1_d6_sha256"] == V2_DEVIATIONS_D1_D6_SHA256 and V2_DEVIATIONS_D1_D6_SHA256 in w.__doc__
    assert "D7" in w.__doc__ and "PM R201" in w.__doc__
    assert w.V2_DEVIATIONS_D1_D3_SHA256 == V2_DEVIATIONS_D1_D3_SHA256
    assert w.SPEC["v2_deviations_d1_d3_sha256"] == V2_DEVIATIONS_D1_D3_SHA256
    assert w.V2_DEVIATIONS_D1_D4_SHA256 == V2_DEVIATIONS_D1_D4_SHA256
    assert w.SPEC["v2_deviations_d1_d4_sha256"] == V2_DEVIATIONS_D1_D4_SHA256
    assert w.V2_DEVIATIONS_D1_D5_SHA256 == V2_DEVIATIONS_D1_D5_SHA256
    assert w.SPEC["v2_deviations_d1_d5_sha256"] == V2_DEVIATIONS_D1_D5_SHA256
    for sha in (V2_DEVIATIONS_SHA256, V2_DEVIATIONS_D1_D7_SHA256, V2_DEVIATIONS_D1_D5_SHA256, V2_DEVIATIONS_D1_D4_SHA256,
                V2_DEVIATIONS_D1_D3_SHA256, V2_DEVIATIONS_D1_D2_SHA256):
        assert sha in w.__doc__
    assert "D4" in w.__doc__ and "changes no analysis rule" in w.__doc__
    assert "D5" in w.__doc__ and "0.484" in w.__doc__ and "D6" in w.__doc__ and "0.1 m/s" in w.__doc__


@pytest.mark.skipif(not (SPEC_FILE.parent / "WP8-sweep-v2-DEVIATIONS.md").exists(), reason="registration not mounted")
def test_the_registered_deviations_file_has_the_pinned_sha():
    data = (SPEC_FILE.parent / "WP8-sweep-v2-DEVIATIONS.md").read_bytes()
    d3 = data.index("\n## D3，".encode())  # append-only: D1 and D2 are the bytes before the D3 heading
    assert hashlib.sha256(data[:d3]).hexdigest() == V2_DEVIATIONS_D1_D2_SHA256
    d4 = data.index("\n## D4，".encode())  # D1-D3 are the bytes before the D4 heading: an earlier whole-file pin
    assert hashlib.sha256(data[:d4]).hexdigest() == V2_DEVIATIONS_D1_D3_SHA256
    d5 = data.index("\n## D5，".encode())  # D1-D4: the bytes before the D5 heading, the earlier whole-file pin
    assert hashlib.sha256(data[:d5]).hexdigest() == V2_DEVIATIONS_D1_D4_SHA256
    d6 = data.index("\n## D6，".encode())  # D1-D5: the bytes before the D6 heading
    assert hashlib.sha256(data[:d6]).hexdigest() == V2_DEVIATIONS_D1_D5_SHA256
    d7 = data.index("\n## D7，".encode())  # D1-D6: the bytes before the D7 heading, the earlier whole-file pin
    assert hashlib.sha256(data[:d7]).hexdigest() == V2_DEVIATIONS_D1_D6_SHA256 and d7 == 19168
    d8 = data.index("\n## D8，".encode())  # D1-D7: the bytes before the D8 heading, the earlier whole file
    assert hashlib.sha256(data[:d8]).hexdigest() == V2_DEVIATIONS_D1_D7_SHA256 and d8 == 20957
    d9 = data.index("\n## D9，".encode())  # D1-D8: the bytes before the D9 heading
    assert hashlib.sha256(data[:d9]).hexdigest() == V2_DEVIATIONS_D1_D8_SHA256 and d9 == 26938
    # the pin is the prefix through D9: the file starts with it, whatever is appended later (D10, ...)
    assert hashlib.sha256(data[:30819]).hexdigest() == V2_DEVIATIONS_SHA256


@pytest.mark.skipif(not (SPEC_FILE.parent / "WP8-sweep-DEVIATIONS.md").exists(), reason="registration not mounted")
def test_the_frozen_deviations_file_starts_with_the_pinned_prefix():
    data = (SPEC_FILE.parent / "WP8-sweep-DEVIATIONS.md").read_bytes()
    n8 = data.index("\n## N8，".encode())
    assert n8 == 17326 and hashlib.sha256(data[:n8]).hexdigest() == w.DEVIATIONS_N1_N7_SHA256
    assert hashlib.sha256(data[:w.DEVIATIONS_BYTES]).hexdigest() == w.DEVIATIONS_SHA256


def test_d2_item4_needs_the_pedestrian_ahead_of_the_front_and_records_not_entered():
    # the car passes the crossing before the pedestrian reaches the corridor (TTC_0 0.5 s at 10 m/s, no braking): the
    # lateral condition is met only when the pedestrian is behind the front, so the corridor is never entered
    m = w.measure_run(make_run("n1", v=10, ttc0=0.5, hit_after=None, latch_after=None), CFG)
    assert m["t_det_geom_s"] is None and m["t_det_geom_status"] == "未进入"
    res = w.analyse([make_run("n2", v=10, ttc0=1.96, hit_after=None, latch_after=None)], PARAMS,
                    *plan_and_densify(wet_mud=False), CFG, FROZEN_DRY)
    assert res["t_det_geom_not_entered"] == []


def test_d2_item4_uses_the_per_frame_yaw_when_the_telemetry_has_it():
    cfg = Section3(telemetry=w.TelemetryFields(ped_speed=None, car_yaw_deg="car_yaw"))
    base = make_run("y1", v=10, ttc0=3.68, yaw_deg=0.5, hit_after=None, latch_after=None, frame_yaw=0.0)
    m = w.measure_run(base, cfg)
    assert m["t_det_geom_yaw_source"] == "telemetry per-frame yaw"
    assert m["t_det_geom_s"] == w.measure_run(base, CFG)["t_det_geom_s"]  # same yaw: same answer
    turned = w.measure_run(make_run("y2", v=10, ttc0=3.68, yaw_deg=0.5, hit_after=None, latch_after=None,
                                    frame_yaw=1.0), cfg)
    assert turned["t_det_geom_s"] != m["t_det_geom_s"]  # the row's own yaw is used


def test_d1_block_yaw_is_cross_checked_against_the_first_telemetry_row():
    cfg = Section3(telemetry=w.TelemetryFields(ped_speed=None, car_yaw_deg="car_yaw"))
    plan, dens = plan_and_densify(wet_mud=False, densify=[{"friction": "dry", "v_cmd": 5, "status": "no_flip"}])
    runs = [make_run("k1", ttc0=1.89, yaw_deg=0.3, frame_yaw=0.005), make_run("k2", ttc0=2.29, yaw_deg=0.3,
                                                                              frame_yaw=0.02)]
    res = w.analyse(runs, PARAMS, plan, dens, cfg, FROZEN_DRY)
    check = res["cross_checks"]["yaw_first_row_minus_block"]
    assert check["n_checked"] == 2 and [x["run_id"] for x in check["listed"]] == ["k2"]
    assert w.analyse([make_run("k3", ttc0=1.89)], PARAMS, plan, dens, CFG, FROZEN_DRY)["cross_checks"][
        "yaw_first_row_minus_block"]["n_checked"] == 0  # no per-frame yaw column: nothing to check


def test_d1_error_says_the_reader_reads_exporter_output():
    with pytest.raises(Wp8v2Error, match="reads C's exporter output, not receipts"):
        w.run_row({**make_run("r1"), "start_poses": {}}, CFG)


def test_d2_item9_refinement_runs_stay_out_of_the_safe_interval_but_failures_are_listed():
    grades = ("UNSAFE", "SAFE_MARGINAL", "SAFE", "SAFE", "SAFE", "SAFE")
    lv = series_levels((True, False, False, False, False, False), grades=grades)
    refine = [{**row("f1", 2.0, 2.0, kind="refine"), "grade": "UNSAFE", "grade_state": "graded"},  # below: not used
              {**row("f2", 2.4, 2.4, kind="refine"), "grade": "SAFE_MARGINAL", "grade_state": "graded"},  # >= upper
              {**row("f3", 2.5, 2.5, kind="refine", seg="after"), "grade": "UNSAFE", "grade_state": "graded"}]
    safe = w.boundary(lv, refine, "safe", "primary", (1.89, 2.29))
    assert (safe["lower_s"], safe["upper_s"]) == (1.89, 2.29)  # coarse resolution (D2 item 9, the main reading)
    sens = w.boundary(lv, refine, "safe", "primary", (1.89, 2.29), safe_lower="4.3c")
    assert (sens["lower_s"], sens["upper_s"]) == (2.0, 2.29)  # the post-hoc sensitivity: f1 counts (f3 is outside)
    assert [r["run_id"] for r in safe["refine_inconsistent"]] == ["f2"] and "加密不一致" in safe["flag_text"]


# ---------- round 6 ----------


def test_wrap_deg_and_the_yaw_cross_check_across_360():
    assert w.wrap_deg(359.99 - (-0.01)) == pytest.approx(0.0, abs=1e-9)
    assert w.wrap_deg(-180.0) == 180.0 and w.wrap_deg(180.0) == 180.0 and w.wrap_deg(190.0) == pytest.approx(-170.0)
    cfg = Section3(telemetry=w.TelemetryFields(ped_speed=None, car_yaw_deg="car_yaw"))
    run = make_run("y1", ttc0=1.89, yaw_deg=-0.01, frame_yaw=0.0)
    for f in run["frames"]:
        f["car_yaw"] = 359.99  # the same heading written in [0, 360)
    m = w.measure_run(run, cfg)
    assert abs(m["yaw_first_row_minus_block_deg"]) < 1e-9


def test_s1_crosscheck_keeps_eval_v4_no_verdict_apart():
    def grade(s):
        return "not_evaluable" if s == 2.68 else "SAFE" if s >= 2.29 else "UNSAFE"
    runs = dry5_runs(grade=grade)
    runs[1] = {**runs[1], "grade": None}  # 1.89: contact by the driver, eval_v4 grade missing, failed_rules empty
    runs[1]["failed_rules"] = []
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY)
    s1 = res["s1_crosscheck"]
    apart = {d["run_id"]: d["grade_state"] for d in s1["eval_v4_no_verdict"]}
    assert apart["dry5-c1"] == "absent" and apart["dry5-c3"] == "not_evaluable"
    listed = {d["run_id"] for d in s1["driver_contact_eval_s1_pass"] + s1["driver_no_contact_eval_s1_fail"]}
    assert not listed & set(apart)  # an empty failed_rules without a verdict is not read as an S1 pass


def test_reference_report_carries_detection_and_prediction_per_run():
    res = w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY, predicted_hit)
    refs = {r["run_id"]: r for r in res["references"]}
    after = refs["dry5-ref-a"]
    assert after["predicted_hit_s"] == pytest.approx(1.75) and after["t_hit_s"] is None
    assert after["t_hit_minus_predicted_s"] is None and after["t_det_geom_status"] in ("entered", "未进入")
    if after["t_det_geom_s"] is not None:
        assert after["t_det_geom_minus_predicted_s"] == pytest.approx(after["t_det_geom_s"] - 1.75)
    before = refs["dry5-ref-b"]
    assert before["predicted_no_hit"] is True and before["t_det_geom_minus_predicted_s"] is None
    grid_ids = {r["run_id"] for r in res["runs"] if r["set"] in ("coarse", "refine")}
    assert not grid_ids & set(refs)  # apart from the grid rows


def test_detection_figure_marks_not_entered_runs_above_the_plot():
    plan, dens = plan_and_densify(wet_mud=False, keep_refs=(("dry", 10),),
                                  densify=[{"friction": "dry", "v_cmd": 10, "status": "no_flip"}])
    runs = [make_run("n1", v=10, ttc0=1.36, kind="reference", side="before", hit_after=None, latch_after=None),
            make_run("n2", v=10, ttc0=2.26)]
    res = w.analyse(runs, PARAMS, plan, dens, CFG, FROZEN_DRY)
    assert res["t_det_geom_not_entered"] == ["n1"]  # the car passes the crossing before the pedestrian gets there
    det = _texts(w.figures(res)["detection_dry_10.svg"])
    assert "corridor not entered (未进入) = 1" in det and "未进入: the capsule never entered" in det


# ---------- round 7: C's exporter 685ae30a ----------

C_COLUMNS = {"time": "t", "frame": "frame", "ped_x": "ped_x", "ped_z": "ped_z", "car_x": "car_x", "car_z": "car_z",
             "car_speed": "car_speed", "ped_speed": "ped_speed", "car_yaw_deg": "car_yaw_deg"}
LEGACY_COLUMNS = {**C_COLUMNS, "ped_speed": None, "car_yaw_deg": None}  # make_run's frames have neither column
CAL_SERIES = [{"friction": f, "v_cmd": v, "tyre_scale": {"wet": 0.57, "mud": 0.38}[f], "pass": True,
               "median": {"wet": 4.5, "mud": 3.0}[f]} for f in ("wet", "mud") for v in (5, 10)]


def test_telemetry_defaults_are_cs_exporter_table():
    assert asdict_tf(w.TelemetryFields()) == C_COLUMNS
    assert w.Section3().telemetry == w.TelemetryFields(**C_COLUMNS)
    assert w.telemetry_fields_from_header({"telemetry_columns": C_COLUMNS}) == w.TelemetryFields()
    assert "685ae30a" in w.TelemetryFields.__doc__ and "placeholder" not in w.TelemetryFields.__doc__
    # the defaults read C's rows, the per-frame yaw included
    rows = [{"t": 0.02 * (k + 1), "frame": k, "ped_x": -4.0, "ped_z": 35.0, "car_x": 0.0, "car_z": float(k),
             "car_speed": 5.0, "ped_speed": 0.25, "car_yaw_deg": 0.05} for k in range(3)]
    frames = w.parse_frames(rows, w.TelemetryFields(), 0.02)
    assert frames[1].ped_speed == 0.25 and frames[1].car_yaw_deg == 0.05
    with pytest.raises(Wp8v2Error, match="ped_speed"):
        w.parse_frames([{k: v for k, v in rows[0].items() if k != "ped_speed"}], w.TelemetryFields())


def asdict_tf(tf):
    return {f: getattr(tf, f) for f in C_COLUMNS}


def test_telemetry_fields_from_header_refuses_another_key_set():
    for bad in ({k: v for k, v in C_COLUMNS.items() if k != "car_yaw_deg"}, {**C_COLUMNS, "ped_vx": "vx"}):
        with pytest.raises(Wp8v2Error, match="telemetry_columns keys"):
            w.telemetry_fields_from_header({"telemetry_columns": bad})
    with pytest.raises(Wp8v2Error, match="no telemetry_columns"):
        w.telemetry_fields_from_header({})
    with pytest.raises(Wp8v2Error, match="not a column name"):
        w.telemetry_fields_from_header({"telemetry_columns": {**C_COLUMNS, "car_x": None}})
    with pytest.raises(Wp8v2Error, match="not a column name"):
        w.telemetry_fields_from_header({"telemetry_columns": {**C_COLUMNS, "time": 3}})
    legacy = w.telemetry_fields_from_header({"telemetry_columns": LEGACY_COLUMNS})
    assert legacy == LEGACY


def test_old_fallbacks_still_work_when_passed_explicitly():
    rows = [{"t": 0.02 * (k + 1), "frame": k, "ped_x": -4.0 + 0.1 * k, "ped_z": 35.0, "car_x": 0.0, "car_z": 0.0,
             "car_speed": 5.0} for k in range(3)]
    frames = w.parse_frames(rows, LEGACY, 0.02)
    assert frames[0].ped_speed is None and frames[0].car_yaw_deg is None
    assert math.isclose(w.ped_planar_speed(frames, 1), 0.1 / 0.02)
    m = w.measure_run(make_run("fb"), CFG)
    assert m["yaw_first_row_minus_block_deg"] is None and m["t_det_geom_yaw_source"] == "psi (perturbation block)"


def export_docs(runs, plan=PLAN, densify=DENSIFY, cal_series=CAL_SERIES, failed=(("mud", 10),),
                columns=LEGACY_COLUMNS):
    by_set = {}
    for r in runs:
        by_set[r["set"]] = by_set.get(r["set"], 0) + 1
    fs = [{"friction": f, "v_cmd": v} for f, v in failed]
    export = {"schema_version": w.EXPORT_SCHEMA, "registration": FROZEN_SHA256, "telemetry_columns": columns,
              "telemetry_sources": {k: f"source of {k}" for k in columns},
              "counts": {"runs": len(runs), "by_set": by_set, "unmeasurable": 0,
                         "harness_failed": sum(1 for r in runs if r.get("harness_failed"))},
              "harness_failed": [{"run_id": r["run_id"]} for r in runs if r.get("harness_failed")],
              "unmeasurable": [],
              "calibration": {"failed_series": fs, "sha256": "cal"}, "grid": "grid", "densify_plan": "dens",
              "provenance": {"git_head": "685ae30a"}, "runs": runs}
    cells = [{**c, "calibration_failed": (c["friction"], c["v_cmd"]) in set(failed)} for c in plan]
    grid = {"schema_version": w.GRID_SCHEMA, "registration": FROZEN_SHA256, "cells": cells,
            "calibration": {"failed_series": fs, "sha256": "cal"}}
    n = sum(len(s.get("cells") or ()) for s in densify)
    dens = {"schema_version": w.DENSIFY_SCHEMA, "registration_sha256": FROZEN_SHA256, "series": densify,
            "launch_count": {"calibration": 12, "densify": n}, "planned_launches": 12 + n,
            "calibration": {"sha256": "cal"}}
    cal = {"schema_version": w.CALIBRATION_SCHEMA, "registration_sha256": FROZEN_SHA256, "series": cal_series,
           "failed_series": fs}
    return export, grid, dens, cal


SHAS = {"export": "x", "grid": "grid", "densify_plan": "dens", "calibration": "cal"}


def test_read_inputs_builds_analyse_inputs_from_the_files():
    runs = dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs())
    docs = export_docs(runs)
    inputs = w.read_inputs(*docs, shas=SHAS)
    assert inputs["cfg"].telemetry == LEGACY and inputs["plan"] is docs[1]["cells"]
    assert inputs["densify_plan"] is DENSIFY
    assert inputs["runs"] is runs and "runs" not in inputs["header"]
    assert inputs["summary"]["git_head"] == "685ae30a"
    assert inputs["summary"]["calibration_failed_series"] == [["mud", 10.0]]
    res = w.analyse_export(inputs, PARAMS, FROZEN_DRY, None)
    direct = w.analyse(runs, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, None, calibration_file=export_docs(runs)[3])
    assert {k: v for k, v in res.items() if k != "export"} == direct
    assert res["export"]["schema_version"] == w.EXPORT_SCHEMA and res["export"]["files_sha256"] == SHAS


def test_load_inputs_checks_the_files_sha_against_the_header(tmp_path):
    export, grid, dens, cal = export_docs(dry5_runs())
    paths = {}
    for name, doc in (("grid", grid), ("densify", dens), ("cal", cal)):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(doc))
    sha = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    export = {**export, "grid": sha["grid"], "densify_plan": sha["densify"],
              "calibration": {**export["calibration"], "sha256": sha["cal"]}}
    for doc, path in ((grid, paths["grid"]), (dens, paths["densify"])):
        doc["calibration"]["sha256"] = sha["cal"]
        path.write_text(json.dumps(doc))
    sha = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    export = {**export, "grid": sha["grid"], "densify_plan": sha["densify"]}
    (tmp_path / "runs.json").write_text(json.dumps(export))
    inputs = w.load_inputs(tmp_path / "runs.json", paths["grid"], paths["densify"], paths["cal"])
    assert inputs["summary"]["files_sha256"]["grid"] == sha["grid"] and len(inputs["runs"]) == len(export["runs"])
    (tmp_path / "runs.json").write_text(json.dumps({**export, "grid": "0" * 64}))
    with pytest.raises(Wp8v2Error, match="grid.json: sha256"):
        w.load_inputs(tmp_path / "runs.json", paths["grid"], paths["densify"], paths["cal"])


def test_read_inputs_refuses_inconsistent_files():
    runs = dry5_runs()
    base = export_docs(runs)

    def refuses(match, k, doc):
        docs = list(base)
        docs[k] = doc
        with pytest.raises(Wp8v2Error, match=match):
            w.read_inputs(*docs, shas=SHAS)

    export, grid, dens, cal = base
    refuses("schema_version", 0, {**export, "schema_version": "isarc27-v4-wp8v2-runs/v0"})
    refuses("schema_version", 1, {**grid, "schema_version": None})
    refuses("schema_version", 2, {**dens, "schema_version": "x"})
    refuses("schema_version", 3, {**cal, "schema_version": "x"})
    refuses("registration", 0, {**export, "registration": "0" * 64})
    refuses("registration", 2, {**dens, "registration_sha256": "0" * 64})
    refuses("header counts", 0, {**export, "runs": runs[:-1]})
    refuses("harness_failed", 0, {**export, "harness_failed": [{"run_id": runs[0]["run_id"]}]})
    refuses("failed series differ", 3, {**cal, "failed_series": []})
    refuses("launch_count densify", 2, {**dens, "launch_count": {"calibration": 12, "densify": 99}})
    refuses("planned_launches", 2, {**dens, "planned_launches": 1})
    refuses("telemetry_columns keys", 0, {**export, "telemetry_columns": {"time": "t"}})
    with pytest.raises(Wp8v2Error, match="densify-plan.json: sha256"):
        w.read_inputs(*base, shas={**SHAS, "densify_plan": "other"})


def test_unused_event_types_are_listed_per_run_and_counted():
    runs = dry5_runs()
    runs[0] = {**runs[0], "events": runs[0]["events"] + [_ev("ray_debug", 25.0), _ev("ray_debug", 25.5),
                                                         _ev("a_new_event", 26.0)]}
    runs[1] = {**runs[1], "events": runs[1]["events"] + [_ev("ray_debug", 25.0)]}
    out = w.unused_event_types(runs, CFG)
    assert out["per_run"] == {runs[0]["run_id"]: ["a_new_event", "ray_debug"], runs[1]["run_id"]: ["ray_debug"]}
    assert out["counts"] == {"a_new_event": {"runs": 1, "events": 1}, "ray_debug": {"runs": 2, "events": 3}}
    assert out["read_types"] == sorted(["pedestrian_start", "ray_first_hit", "ray_first_corridor_hit", "stop_latched",
                                        "latch_cleared", "first_brake_torque", "first_stop_decision"])
    res = w.analyse(runs, PARAMS, P0, D0, CFG, FROZEN_DRY, None)  # listed, nothing refused
    assert res["unused_event_types"]["per_run"] == out["per_run"]
    assert w.unused_event_types(dry5_runs(), CFG)["per_run"] == {}


def test_tyre_scale_check_lists_and_never_refuses():
    cal = {"series": CAL_SERIES}
    runs = [{"run_id": "d", "friction": "dry", "v_cmd": 5, "tyre_scale": 1.0},
            {"run_id": "d-bad", "friction": "dry", "v_cmd": 5, "tyre_scale": 0.999},
            {"run_id": "w", "friction": "wet", "v_cmd": 10, "tyre_scale": 0.57 + 5e-10},
            {"run_id": "w-bad", "friction": "wet", "v_cmd": 10, "tyre_scale": 0.38},
            {"run_id": "m-none", "friction": "mud", "v_cmd": 5},
            {"run_id": "m-str", "friction": "mud", "v_cmd": 5, "tyre_scale": "0.38"}]
    plan = [{"item_id": "g-ok", "friction": "mud", "v_cmd": 10, "tyre_scale": 0.38},
            {"item_id": "g-skip", "friction": "mud", "v_cmd": 10, "tyre_scale": None},  # failed series: not present
            {"item_id": "g-bad", "friction": "dry", "v_cmd": 3, "tyre_scale": 0.57}]
    dens = [{"friction": "wet", "v_cmd": 5, "tyre_scale": 0.38}, {"friction": "dry", "v_cmd": 3, "tyre_scale": 1.0}]
    out = w.tyre_scale_check(runs, cal, plan, dens)
    assert [(p["kind"], p["id"], p["problem"]) for p in out] == [
        ("run", "d-bad", "dry tyre_scale is not 1.0"), ("run", "w-bad", "tyre_scale differs from calibration.json"),
        ("run", "m-none", "missing tyre_scale"), ("run", "m-str", "tyre_scale is not a finite number"),
        ("grid_cell", "g-bad", "dry tyre_scale is not 1.0"),
        ("densify_series", None, "tyre_scale differs from calibration.json")]
    assert w.tyre_scale_check(runs[:1] + runs[2:3], cal) == []
    no_cal = w.tyre_scale_check(runs[2:3], None)
    assert no_cal[0]["problem"] == "no calibration.json tyre_scale for the series"
    assert "four wheels the same" in w.tyre_scale_check.__doc__ and "list only" in w.tyre_scale_check.__doc__
    # in analyse: listed, nothing refused
    rs = [{**r, "tyre_scale": 1.0} for r in dry5_runs()]
    rs[0]["tyre_scale"] = 0.5
    res = w.analyse(rs, PARAMS, P0, D0, CFG, FROZEN_DRY, None, calibration_file=cal)
    assert [p["id"] for p in res["tyre_scale_problems"]] == [rs[0]["run_id"]]


def test_harness_failed_rows_need_no_car_yaw_source():
    failed = {k: v for k, v in make_run("hf").items() if k != "car_yaw_source"}
    failed = {**failed, "harness_failed": True}
    for k in ("frames", "events", "car_yaw_deg"):
        del failed[k]
    r = w.run_row(failed, CFG)
    assert r["harness_failed"] and r["m"] is None
    with pytest.raises(Wp8v2Error, match="car_yaw_source"):  # one that is there must still be the block
        w.run_row({**failed, "car_yaw_source": "receipt"}, CFG)
    done = {k: v for k, v in make_run("ok").items() if k != "car_yaw_source"}
    with pytest.raises(Wp8v2Error, match="car_yaw_source"):  # a completed sweep row without it: still refused
        w.run_row(done, CFG)
    gate = {k: v for k, v in make_run("g", kind="gate").items() if k != "car_yaw_source"}
    with pytest.raises(Wp8v2Error, match="car_yaw_source"):
        w.run_row(gate, CFG)


def test_new_record_fields_are_carried_into_the_row():
    notes = {"near_edge_route_m": 34.84142, "near_edge_source": "pedestrian_start.s_ref", "brake_onset_t_s": 21.5,
             "stop_t_s": None}
    checks = {"car_yaw_deg": {"block_deg": 0.0, "first_row_deg": 0.0, "first_row_minus_block_deg": 0.0,
                              "over_threshold": False, "threshold_deg": 0.01}}
    r = w.run_row({**make_run("n"), "tyre_scale": 1, "continuous_notes": notes, "cross_checks": checks}, CFG)
    assert r["tyre_scale"] == 1.0 and r["continuous_notes"] == notes and r["cross_checks"] == checks
    assert w.run_row(make_run("n0"), CFG)["continuous_notes"] == {}
    for bad in ({"tyre_scale": "1.0"}, {"tyre_scale": float("nan")},
                {"continuous_notes": {**notes, "brake_onset_t_s": "21.5"}},
                {"continuous_notes": {**notes, "near_edge_source": 3}},
                {"cross_checks": {"car_yaw_deg": {**checks["car_yaw_deg"], "block_deg": float("inf")}}}):
        with pytest.raises(Wp8v2Error):
            w.run_row({**make_run("n"), **bad}, CFG)


def test_cs_yaw_cross_check_is_compared_with_a_d1_value():
    cfg = Section3(telemetry=w.TelemetryFields(ped_speed=None, car_yaw_deg="car_yaw"))

    def run(rid, c_value, frame_yaw=0.004):
        r = make_run(rid, yaw_deg=0.3, frame_yaw=frame_yaw)
        if c_value is not None:
            r["cross_checks"] = {"car_yaw_deg": {"first_row_minus_block_deg": c_value}}
        return w.run_row(r, cfg)

    rows = [run("same", 0.004), run("tiny", 0.004 + 5e-7), run("off", 0.0045), run("c-none", None),
            run("wrapped", 0.004 - 360.0)]
    out = w.car_yaw_c_vs_a(rows)
    assert out["n_compared"] == 4
    assert [(i["run_id"], i["problem"]) for i in out["listed"]] == [("c-none", "only one side has a value"),
                                                                    ("off", "differ by more than 1e-6 deg")]
    assert math.isclose(out["listed"][1]["diff_deg"], 0.0005, abs_tol=1e-9)


def test_calibration_file_crosscheck_lists_disagreements():
    cal = w.calibration(wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}), CFG, FROZEN_DRY)
    good = [{**s, "pass": not (s["friction"] == "mud" and s["v_cmd"] == 10),
             "median": cal["wet_mud"][f"{s['friction']}/{s['v_cmd']}"]["a_max_m_s2"]} for s in CAL_SERIES]
    assert w.calibration_file_crosscheck(cal, {"series": good})["listed"] == []
    bad = [dict(s) for s in good]
    bad[3]["pass"] = True  # mud 10: C says passed
    bad[0]["median"] += 0.01
    listed = w.calibration_file_crosscheck(cal, {"series": bad[:3] + bad[3:]})["listed"]
    assert [(i["series"], i["problem"]) for i in listed] == [("mud/10", "pass differs"), ("wet/5", "median differs")]
    assert w.calibration_file_crosscheck(cal, None) is None
    assert [i["problem"] for i in w.calibration_file_crosscheck(cal, {"series": good[1:]})["listed"]] == [
        "not in calibration.json"]


def test_start_speed_below_0_98_is_listed_apart_and_changes_nothing_else():
    # grid runs at dry 10 m/s 3.63 s and the wet / mud 10 m/s highest level, started at 0.97 v_cmd (section 3.12 item 2,
    # 4.4: listed apart, not a failure); one of them a contact, so the failure lists are exercised too
    plan, dens = plan_and_densify(mud10_fail=False)
    # mud 10 m/s needs 3.3 s to stop at 3 m/s2: its calibration runs get a longer telemetry so that it passes
    cal = [r for r in wet_mud_cal() if not (r["friction"] == "mud" and r["v_cmd"] == 10)]
    cal += [cal_run(f"cal-mud-10-{s}", friction="mud", v=10, a=a, seed=s, duration=5.0)
            for s, a in ((11, 2.95), (22, 3.0), (33, 3.05))]

    def runs(start_speed):
        return dry5_runs(extra=cal + [
            make_run("d10", v=10, ttc0=3.63, contact=True, start_speed=start_speed),
            make_run("w10", v=10, friction="wet", ttc0=3.63, start_speed=start_speed),
            make_run("m10", v=10, friction="mud", ttc0=3.63, start_speed=start_speed)])

    slow = w.analyse(runs(9.7), PARAMS, plan, dens, CFG, FROZEN_DRY, None)
    normal = w.analyse(runs(None), PARAMS, plan, dens, CFG, FROZEN_DRY, None)
    listed = slow["knowledge_check"]["start_speed_below_0_98"]
    assert [(i["run_id"], i["start_speed_m_s"]) for i in listed] == [("d10", 9.7), ("m10", 9.7), ("w10", 9.7)]
    assert normal["knowledge_check"]["start_speed_below_0_98"] == []
    assert slow["failures"]["grid"]["controller_failures"] or slow["failures"]["grid"]["physically_unavoidable"]

    def without(res):
        out = {k: v for k, v in res.items() if k not in ("runs", "knowledge_check")}
        out["knowledge_check"] = {k: v for k, v in res["knowledge_check"].items() if k != "start_speed_below_0_98"}
        out["runs"] = [{**r, "m": None if r.get("m") is None else
                        {k: v for k, v in r["m"].items() if k not in ("start_speed_m_s", "start_speed_low")}}
                       for r in res["runs"]]
        return out

    assert without(slow) == without(normal)  # counts, failure lists, boundaries, series: all unchanged


FORBIDDEN = ("did not know", "didn't know", "not know", "unaware", "not aware", "不知道", "没有察觉", "察觉")


def test_no_text_says_the_car_did_not_know_the_pedestrian(result):
    source = (REPO / "analysis/wp8v2.py").read_text(encoding="utf-8")
    texts = [source, json.dumps(result, ensure_ascii=False)]
    texts += [_texts(svg) for svg in w.figures(result).values()]
    for text in texts:
        lowered = text.lower()
        for word in FORBIDDEN:
            assert word not in lowered, word
    assert "起步之前没有对行人作出反应" in source


# ---------- round 7 fix: C1 uses the position difference; list-only checks list malformed values ----------


def test_c1_start_frame_is_decided_by_the_position_difference_not_the_recorded_column():
    cfg = Section3(telemetry=w.TelemetryFields(car_yaw_deg=None))  # C's ped_speed column read
    run = make_run("c1")
    for f in run["frames"]:  # the recorded pelvis speed rises 5 frames late (and is noisy before it)
        f["ped_speed"] = 1.356 if f["frame"] >= 55 else 0.04
    m = w.measure_run(run, cfg)
    legacy = w.measure_run(make_run("c1"), CFG)
    assert m["start_frame_speed"] == legacy["start_frame_speed"] == 50 and m["start_frame_diff"] == 0
    assert m["start_frame_recorded_speed"] == 55 and m["start_frame_recorded_minus_c1"] == 5
    assert math.isclose(m["ped_speed_c1_m_s"], 1.356) and m["ped_speed_recorded_at_c1_m_s"] == 0.04
    assert legacy["start_frame_recorded_speed"] is None and legacy["ped_speed_recorded_at_c1_m_s"] is None
    # the opposite case: the recorded column jumps early, C1 still decides
    early = make_run("c1e")
    for f in early["frames"]:
        f["ped_speed"] = 1.0 if f["frame"] >= 10 else 0.0
    me = w.measure_run(early, cfg)
    assert me["start_frame_speed"] == 50 and me["start_frame_recorded_speed"] == 49  # from the row before the start
    rows = [w.run_row(run, cfg), w.run_row({**make_run("same"), "frames": [
        {**f, "ped_speed": 1.356 if f["frame"] >= 50 else 0.0} for f in make_run("same")["frames"]]}, cfg)]
    listing = w.recorded_speed_listing(rows)
    assert listing["n_compared"] == 2 and [i["run_id"] for i in listing["listed"]] == ["c1"]
    assert listing["listed"][0]["diff_frames"] == 5 and listing["tolerance_frames"] == 1
    assert math.isclose(w.ped_planar_speed(w.parse_frames(run["frames"], cfg.telemetry, 0.02), 51), 1.356)


def test_list_only_checks_list_malformed_values_instead_of_raising():
    cfg = Section3(telemetry=w.TelemetryFields(ped_speed=None, car_yaw_deg="car_yaw"))
    r = make_run("y", yaw_deg=0.3, frame_yaw=0.004)
    r["cross_checks"] = {"car_yaw_deg": {"first_row_minus_block_deg": "0.004"}}
    r2 = {**make_run("y2", yaw_deg=0.3, frame_yaw=0.004), "cross_checks": {"car_yaw_deg": "x"}}
    out = w.car_yaw_c_vs_a([w.run_row(r, cfg), w.run_row(r2, cfg)])
    assert [(i["run_id"], i["problem"]) for i in out["listed"]] == [
        ("y", "C's value is not a number"), ("y2", "cross_checks.car_yaw_deg is not a mapping")]
    cal = w.calibration(wet_mud_cal(), CFG, FROZEN_DRY)
    series = [dict(s) for s in CAL_SERIES]
    series[0]["median"] = "4.5"
    series[1]["pass"] = "yes"
    series[2] = {"friction": "mud", "tyre_scale": 0.38}  # no v_cmd
    listed = w.calibration_file_crosscheck(cal, {"series": series})["listed"]
    problems = {(i["series"], i["problem"]) for i in listed}
    assert {(2, "malformed series (friction / v_cmd)"), ("wet/5", "median is not a number"),
            ("wet/10", "pass is not a bool"), ("mud/5", "not in calibration.json")} <= problems
    assert w.calibration_file_crosscheck(cal, {"series": "none"})["listed"][0]["problem"] == "no series list"
    tyre = w.tyre_scale_check(
        [{"run_id": "a", "friction": "wet", "tyre_scale": 0.57}, {"run_id": "b", "friction": "ice", "tyre_scale": 1.0},
         "not a run"],
        {"series": [{"friction": "wet", "v_cmd": "5", "tyre_scale": 0.57}, *CAL_SERIES]})
    assert [(p["kind"], p["id"], p["problem"]) for p in tyre] == [
        ("calibration_series", 0, "calibration.json series without a wet / mud friction and a numeric v_cmd"),
        ("run", "a", "v_cmd is not a number"), ("run", "b", "unknown friction 'ice'"), ("run", None, "not a mapping")]
    assert w.tyre_scale_check([], {"series": 3})[0]["problem"] == "calibration.json has no series list"
    ev = w.unused_event_types([{"run_id": "e", "events": [{"type": ["x"]}, "row", {"type": "zz"}]},
                               {"run_id": "f", "events": "bad"}], CFG)
    assert ev["per_run"] == {"e": ["zz"]} and [m["problem"] for m in ev["malformed"]] == [
        "event type ['x'] is not a string", "event is not a mapping", "events is not a list"]


def test_read_inputs_requires_the_header_keys_and_checks_counts_sources_and_grid_flags():
    runs = dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs())
    export, grid, dens, cal = export_docs(runs)

    def refuses(match, export=export, grid=grid):
        with pytest.raises(Wp8v2Error, match=match):
            w.read_inputs(export, grid, dens, cal, shas=SHAS)

    for key in ("counts", "harness_failed", "unmeasurable", "telemetry_columns", "telemetry_sources"):
        refuses("export header without", {k: v for k, v in export.items() if k != key})
    for key in ("runs", "by_set", "harness_failed", "unmeasurable"):
        refuses("counts needs", {**export, "counts": {k: v for k, v in export["counts"].items() if k != key}})
    refuses("harness_failed", {**export, "counts": {**export["counts"], "harness_failed": 1}})
    refuses("unmeasurable", {**export, "counts": {**export["counts"], "unmeasurable": 1}})
    refuses("left out", {**export, "counts": {**export["counts"], "unmeasurable": 1},
                         "unmeasurable": [{"run_id": runs[0]["run_id"], "reason": "x"}]})
    refuses("telemetry_sources keys", {**export, "telemetry_sources": {"time": "t"}})
    cells = [dict(c) for c in grid["cells"]]
    cells[0]["calibration_failed"] = True  # a dry cell flagged failed
    refuses("calibration_failed True", grid={**grid, "cells": cells})
    cells[0]["calibration_failed"] = None
    refuses("not true or false", grid={**grid, "cells": cells})
    ok = {**export, "counts": {**export["counts"], "unmeasurable": 1}, "unmeasurable": [{"run_id": "gone"}]}
    assert w.read_inputs(ok, grid, dens, cal, shas=SHAS)["summary"]["unmeasurable"] == ["gone"]


# ---------- DEVIATIONS D6: the stop gap at 0.1 m/s (main) and 0.05 m/s (C's tool, alongside) ----------


def _frames(speeds, *, car_z0=0.0, ped=(-4.0, 10.225), car_x=0.0, dz=None):
    """Frames 0.. at t = 0.02 (frame + 1); the car advances ``dz`` (default speed * 0.02) per row along +z."""
    out, z = [], car_z0
    for k, v in enumerate(speeds):
        z += v * DT if dz is None else dz[k]
        out.append(w.Frame(round(DT * (k + 1), 10), k, ped[0], ped[1], car_x, z, v, None))
    return out


def _start(step=4, **fields):
    return {"type": "pedestrian_start", "t": step * STEP, "step": step, **fields}


def _latch(t):
    step = round(t / STEP)
    return {"type": "stop_latched", "t": step * STEP, "step": step, "source": "ray", "speed_m_s": 5.0}


def test_d6_constants_and_provenance():
    assert w.STOP_SPEED_M_S == 0.1 and w.C_STOPPED_M_S == 0.05
    assert w.STOP_REPLICATION_TOL_M == 1e-6 and w.STOP_THRESHOLD_LIST_M == 0.01
    src = (REPO / "analysis/wp8v2.py").read_text()
    assert "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b" in src and "V_STOP" in src
    assert "STOPPED_M_S" in src and "685ae30a" in src


def test_d6_stop_row_per_threshold_and_sign():
    speeds = [5.0, 3.0, 1.0, 0.08, 0.04, 0.0, 0.0]
    frames = _frames(speeds)
    start = _start(s_ref=10.0)
    events = [start, _latch(0.03)]
    main = w.stop_front_gap(frames, events, 0.0, start, 0.1, CFG)
    at_c = w.stop_front_gap(frames, events, 0.0, start, 0.05, CFG)
    assert main["stop_row_frame"] == 3 and at_c["stop_row_frame"] == 4
    assert main["gap_m"] == pytest.approx(10.0 - (frames[3].car_z + 2.1))
    assert at_c["gap_m"] == pytest.approx(10.0 - (frames[4].car_z + 2.1))
    assert main["gap_m"] > 0 and main["near_edge_source"] == "pedestrian_start.s_ref"
    assert main["gap_m"] - at_c["gap_m"] == pytest.approx(0.04 * DT)
    # the front past the near edge: negative
    past = w.stop_front_gap(_frames(speeds, car_z0=9.0), events, 0.0, start, 0.1, CFG)
    assert past["gap_m"] < 0
    # yawed: route coordinate x sin(psi) + z cos(psi)
    yawed = w.stop_front_gap(_frames(speeds, car_x=2.0), events, 5.0, start, 0.1, CFG)
    psi = math.radians(5.0)
    assert yawed["gap_m"] == pytest.approx(10.0 - (2.0 * math.sin(psi) + frames[3].car_z * math.cos(psi) + 2.1))


def test_d6_rows_at_or_after_the_first_latch_only():
    speeds = [0.0, 0.0, 5.0, 4.0, 0.09, 0.0]  # stationary before the latch: not a stop
    frames = _frames(speeds)
    start = _start(s_ref=10.0)
    late = w.stop_front_gap(frames, [start, _latch(0.07), _latch(0.11)], 0.0, start, 0.1, CFG)
    assert late["stop_row_frame"] == 4  # the first latch (0.07) counts, rows from t >= 0.07
    same = w.stop_front_gap(frames, [start, _latch(0.1)], 0.0, start, 0.1, CFG)
    assert same["stop_row_frame"] == 4  # the row at t 0.10 (frame 4) is at the latch time: it counts
    early = w.stop_front_gap(frames, [start, _latch(0.02)], 0.0, start, 0.1, CFG)
    assert early["stop_row_frame"] == 0  # a row at the latch's own time counts (end of frame 0 = 0.02)


def test_d6_null_cases():
    frames = _frames([5.0, 3.0, 1.0, 0.08, 0.0])
    start = _start(s_ref=10.0)
    no_latch = w.stop_front_gap(frames, [start], 0.0, start, 0.1, CFG)
    assert no_latch["gap_m"] is None and no_latch["near_edge_route_m"] == 10.0
    never = w.stop_front_gap(_frames([5.0, 3.0, 1.0, 0.5]), [start, _latch(0.03)], 0.0, start, 0.1, CFG)
    assert never["gap_m"] is None and never["stop_row_t_s"] is None and never["restarted"] is None
    none = w.stop_front_gap(frames, [_latch(0.03)], 0.0, None, 0.1, CFG)
    assert none["gap_m"] is None and none["near_edge_source"].startswith("unavailable")
    # no s_ref and no row before the start frame (start step 4 -> frame 1, row before = frame 0: drop it)
    nostart = _start(step=4)
    gone = w.stop_front_gap(frames[1:], [nostart, _latch(0.03)], 0.0, nostart, 0.1, CFG)
    assert gone["gap_m"] is None and gone["near_edge_source"].startswith("unavailable: no s_ref")


def test_d6_s_ref_fallback_is_the_body_route_coordinate_minus_the_radius():
    frames = _frames([5.0, 5.0, 5.0, 1.0, 0.0, 0.0], ped=(-4.0, 12.0))
    start = _start(step=9)  # frame 2; the row before is frame 1
    out = w.stop_front_gap(frames, [start, _latch(0.05)], 0.0, start, 0.1, CFG)
    assert out["near_edge_route_m"] == pytest.approx(12.0 - 0.225)
    assert out["near_edge_source"].startswith("body route coordinate - 0.225")
    assert out["gap_m"] == pytest.approx(12.0 - 0.225 - (frames[4].car_z + 2.1))
    psi = math.radians(-3.0)
    yawed = w.stop_front_gap(frames, [start, _latch(0.05)], -3.0, start, 0.1, CFG)
    assert yawed["near_edge_route_m"] == pytest.approx(-4.0 * math.sin(psi) + 12.0 * math.cos(psi) - 0.225)


def test_d6_restart_after_the_stop_row_is_flagged():
    start = _start(s_ref=10.0)
    moved = w.stop_front_gap(_frames([5.0, 0.05, 0.0, 0.12, 0.0]), [start, _latch(0.02)], 0.0, start, 0.1, CFG)
    assert moved["restarted"] is True and moved["max_speed_after_m_s"] == pytest.approx(0.12)
    still = w.stop_front_gap(_frames([5.0, 0.05, 0.09, 0.0]), [start, _latch(0.02)], 0.0, start, 0.1, CFG)
    assert still["restarted"] is False


def _gap_row(rid, a01, a005, c005, *, restarted=False, stop_t=1.0, c_stop_t=None):
    def g(v, th):
        return {"threshold_m_s": th, "gap_m": v, "stop_row_t_s": None if v is None else stop_t,
                "stop_t_s": None if v is None else stop_t - 0.5, "near_edge_source": "pedestrian_start.s_ref",
                "restarted": restarted if v is not None else None, "max_speed_after_m_s": 0.2 if restarted else 0.0}
    return {"run_id": rid, "set": "coarse", "friction": "dry", "v_cmd": 5, "ttc0_set_s": 2.0,
            "continuous": {"stop_front_gap_m": c005},
            "continuous_notes": {"stop_t_s": (stop_t if c_stop_t is None else c_stop_t) if c005 is not None else None},
            "m": {"stop_gap": {"main": g(a01, 0.1), "c_threshold": g(a005, 0.05)}}}


def test_d6_checks_replication_and_listings():
    rows = [_gap_row("a", 1.002, 1.0, 1.0), _gap_row("b", None, None, None), _gap_row("c", 0.5, 0.48, 0.48),
            _gap_row("d", 0.7, None, None), _gap_row("e", 0.3, 0.3, 0.3, restarted=True),
            {"run_id": "cal", "set": "brake_cal", "friction": "wet", "v_cmd": 5, "ttc0_set_s": None,
             "continuous": {"stop_front_gap_m": None}, "continuous_notes": {}}]
    out = w.stop_gap_checks(rows)
    rep = out["replication"]
    assert rep["clean"] and rep["n_compared"] == 3 and rep["n_both_null"] == 3 and rep["max_abs_diff_m"] == 0.0
    assert out["max_abs_diff_0_1_minus_0_05_m"] == pytest.approx(0.02)
    assert [x["run_id"] for x in out["over_0_01_m"]] == ["c"]
    assert [x["run_id"] for x in out["one_null"]] == ["d"]
    assert [x["run_id"] for x in out["restarted"]] == ["e"]
    assert out["n_runs"] == 5 and out["n_with_value"] == {"0.1": 4, "0.05": 3}


def test_d6_replication_lists_differences_null_mismatches_and_stop_times():
    rows = [_gap_row("a", 1.0, 1.0, 1.0 + 2e-6), _gap_row("b", 1.0, 1.0, 1.0 + 5e-7), _gap_row("c", 1.0, 1.0, None),
            _gap_row("d", None, None, 0.4), _gap_row("e", 1.0, 1.0, 1.0, c_stop_t=1.02)]
    rep = w.stop_gap_checks(rows)["replication"]
    assert [x["run_id"] for x in rep["over_tolerance"]] == ["a"]
    assert [x["run_id"] for x in rep["null_mismatch"]] == ["c", "d"]
    assert "e" in [x["run_id"] for x in rep["stop_time_mismatch"]]
    assert rep["clean"] is False and rep["max_abs_diff_m"] == pytest.approx(2e-6)
    held = w.stop_gap_for_tables(rows[0], rep["clean"])
    assert held["stop_front_gap_m"] is None and held["stop_front_gap_held"].startswith("held")
    assert held["stop_front_gap_0_05_c_m"] == pytest.approx(1.0 + 2e-6)
    shown = w.stop_gap_for_tables(rows[0], True)
    assert shown["stop_front_gap_m"] == 1.0 and shown["stop_front_gap_held"] is None


def test_d6_measure_run_and_analyse_report_both_thresholds():
    res = w.analyse(dry5_runs(), PARAMS, P0, D0, CFG, FROZEN_DRY)
    d6 = res["stop_gap_d6"]
    assert d6["main_threshold_m_s"] == 0.1 and d6["alongside_threshold_m_s"] == 0.05
    assert d6["n_runs"] == sum(1 for r in res["runs"] if r.get("m") is not None)
    some = next(r for r in res["runs"] if r.get("m") and r["m"]["latch_t_s"] is not None)
    g = some["m"]["stop_gap"]
    assert g["main"]["threshold_m_s"] == 0.1 and g["c_threshold"]["threshold_m_s"] == 0.05
    assert g["main"]["gap_m"] is not None and g["main"]["stop_t_s"] == pytest.approx(
        g["main"]["stop_row_t_s"] - some["m"]["start_t_s"])
    # the synthetic runs carry no C stop gap, so every A value is a null mismatch: the 0.1 values are held
    assert d6["replication"]["clean"] is False
    assert all(r["stop_front_gap_m"] is None and r["stop_front_gap_held"] for r in res["references"])


# ---------- the frames stage / rows stage split (A17: the import holds measure_runs output) ----------


def test_the_split_gives_exactly_the_one_shot_analysis():
    runs = dry5_runs(grade=lambda s: "SAFE" if s > 2.2 else "UNSAFE",
                     extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs())
    stage = w.measure_runs(runs, CFG)
    stored = json.loads(json.dumps(stage, sort_keys=True, allow_nan=False))  # the import's round trip
    before = json.dumps(stored, sort_keys=True)
    cal = export_docs(runs)[3]
    for hit in (predicted_hit, None):
        one_shot = w.analyse(runs, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, hit, calibration_file=cal)
        split = w.analyse_measured(stored, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, hit, calibration_file=cal)
        assert split == one_shot
    assert json.dumps(stored, sort_keys=True) == before  # the stage is not changed by the rows stage
    assert w.figures(w.analyse_measured(stored, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, predicted_hit, cal)) == \
        w.figures(w.analyse(runs, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, predicted_hit, calibration_file=cal))
    assert [c["run_id"] for c in stage["calibration_runs"]] == [r["run_id"] for r in runs if r["set"] == "brake_cal"]


def test_the_rows_stage_refuses_a_foreign_or_inconsistent_stage():
    runs = dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs())
    stage = w.measure_runs(runs, CFG)
    with pytest.raises(Wp8v2Error, match="schema_version"):
        w.analyse_measured({**stage, "schema_version": "x"}, PARAMS, PLAN, DENSIFY, CFG, FROZEN_DRY, None)
    with pytest.raises(Wp8v2Error, match="calibration measures"):
        w.analyse_measured({**stage, "calibration_runs": stage["calibration_runs"][1:]}, PARAMS, PLAN, DENSIFY, CFG,
                           FROZEN_DRY, None)


# ---------- A17 round 1 ----------


def test_d6_takes_the_earliest_latch_by_time_not_the_first_in_the_stream():
    speeds = [5.0, 0.08, 4.0, 3.0, 0.09, 0.0]  # below 0.1 at frame 1 and again at frame 4
    frames = _frames(speeds)
    start = _start(s_ref=10.0)
    early, late = _latch(0.02), _latch(0.08)
    for events in ([start, early, late], [start, late, early]):  # stream order differs, the earliest time wins
        out = w.stop_front_gap(frames, events, 0.0, start, 0.1, CFG)
        assert out["stop_row_frame"] == 1, events
    only_late = w.stop_front_gap(frames, [start, late], 0.0, start, 0.1, CFG)
    assert only_late["stop_row_frame"] == 4


def test_boundary_figure_axis_reaches_a_window_end_above_5_s(result):
    series = [s for s in result["series"].values() if s["status"] == "analysed" and s["friction"] == "dry"]
    runs = {r["run_id"]: r for r in result["runs"]}
    tall = json.loads(json.dumps(series))
    tall[0]["windows"]["primary"]["upper"]["max"] = 6.4  # a measured window end above the old fixed 5 s top
    root = ET.fromstring(w.boundary_figure("dry", tall, runs))
    ticks = [float(t.text) for t in root.iter(f"{NS}text") if t.text and t.text.replace(".", "", 1).isdigit()
             and float(t.get("x")) < 80]  # the TTC_0 tick labels, left of the plot
    assert max(ticks) == 7  # ceil(6.4)
    bars = [ln for ln in root.iter(f"{NS}line") if ln.get("stroke") == "#9ecae1"]
    assert bars and all(60 - 1e-6 <= float(ln.get(k)) <= 380 + 1e-6 for ln in bars for k in ("y1", "y2"))
    low = json.loads(json.dumps(series))  # without a tall value the axis stays at 5 s
    for s in low:
        s["windows"]["primary"]["upper"]["max"] = min(s["windows"]["primary"]["upper"]["max"] or 4.0, 4.5)
    ticks_low = [float(t.text) for t in ET.fromstring(w.boundary_figure("dry", low, runs)).iter(f"{NS}text")
                 if t.text and t.text.replace(".", "", 1).isdigit() and float(t.get("x")) < 80]
    assert max(ticks_low) == 5


def test_every_figure_caption_carries_the_wording_limitation(result):
    for name, svg in w.figures(result).items():
        assert w.WORDING_NOTE in _texts(svg), name
    extra = ("In this sweep 1 of 2 runs do not match.",)
    for name, svg in w.figures(result, (w.WORDING_NOTE + ".", *extra)).items():
        assert extra[0] in _texts(svg), name


# ---------- DEVIATIONS D7 (PM R201): contact without an in-corridor ray hit before it ----------


def test_d7_classes_and_the_main_count():
    runs = {
        "miss": make_run("miss", contact=True, hit_after=None, latch_after=None),  # whole episode, no hit
        "after": make_run("after", contact=True, hit_after=2.5, contact_after=2.2),  # first hit 0.3 s after contact
        "frame": make_run("frame", contact=True, hit_after=2.19, contact_after=2.2),  # within the contact's frame
        "edge": make_run("edge", contact=True, hit_after=2.18, contact_after=2.2),  # exactly contact - 0.02: same frame
        "before": make_run("before", contact=True, hit_after=1.75, contact_after=2.2),
        "none": make_run("none", contact=False),
    }
    rows = {k: w.run_row(r, CFG) for k, r in runs.items()}
    assert {k: w.ray_miss_class(r) for k, r in rows.items()} == {
        "miss": "no_hit", "after": "hit_after_contact", "frame": "same_frame", "edge": "same_frame",
        "before": "hit_before_contact", "none": None}
    lines = {w.series_key("rays_only", "dry", 5): {"ttc_phys_s": 0.5, "ttc_phys_configured_t_lat_s": 0.5}}
    f = w.failure_lists(list(rows.values()), lines, True, CFG)
    assert f["ray_miss_contacts"] == 2 and f["ray_miss_contact_runs"] == ["after", "miss"]  # same frame apart
    assert {c: v["n"] for c, v in f["ray_miss_split"].items()} == {
        "no_hit": 1, "hit_after_contact": 1, "same_frame": 2, "hit_before_contact": 1}
    assert f["ray_miss_split"]["same_frame"]["text"] == "同一帧，先后不可分"
    classes = {r["run_id"]: r["ray_miss_class"] for r in f["controller_failures"]}
    assert classes == {"miss": "no_hit", "after": "hit_after_contact", "frame": "same_frame", "edge": "same_frame",
                       "before": "hit_before_contact"}
    assert "D7" in f["ray_miss_rule"]



# ---------- A17b: what the car did after a D6 restart ----------


def test_rebound_motion_definitions():
    speeds = [5.0, 0.05, 0.0, 0.12, 0.15, 0.02, 0.11, 0.0]
    dz = [0.1, 0.002, 0.0, -0.001, -0.002, 0.0, 0.0, 0.0]  # the car moves back along the route after it stopped
    frames = _frames(speeds, dz=dz)
    frames = [w.Frame(f.t, f.frame, f.ped_x, f.ped_z, 0.003 if k == 4 else 0.0, f.car_z, f.car_speed, None)
              for k, f in enumerate(frames)]  # 3 mm aside at frame 4
    m = w.rebound_motion(frames, 1, 0.0)
    assert m["interval"] == {"from_t_s": frames[1].t, "to_t_s": frames[6].t, "rows": 6}
    assert m["above"]["rows"] == 3 and m["above"]["first_t_s"] == frames[3].t and m["above"]["last_t_s"] == frames[6].t
    assert m["above"]["span_s"] == pytest.approx(0.06) and m["above"]["peak_m_s"] == 0.15
    stop = frames[1]
    far = max(math.hypot(f.car_x - stop.car_x, f.car_z - stop.car_z) for f in frames[1:7])
    assert m["max_planar_from_stop_mm"] == pytest.approx(1000 * far)
    base = frames[2]  # the row before the first row at 0.1 m/s or more
    above = max(math.hypot(f.car_x - base.car_x, f.car_z - base.car_z) for f in frames[2:7])
    assert m["max_planar_above_mm"] == pytest.approx(1000 * above)
    assert m["max_route_forward_mm"] == pytest.approx(0.0) and m["max_route_forward_to_end_mm"] == pytest.approx(0.0)
    assert m["max_lateral_from_stop_mm"] == pytest.approx(3.0)  # psi 0: across the route is x
    i_far = max(range(1, 7), key=lambda i: math.hypot(frames[i].car_x - stop.car_x, frames[i].car_z - stop.car_z))
    share = abs(frames[i_far].car_x - stop.car_x) / math.hypot(frames[i_far].car_x - stop.car_x,
                                                              frames[i_far].car_z - stop.car_z)
    assert m["lateral_share_at_max_from_stop"] == pytest.approx(share)
    yawed = w.rebound_motion(frames, 1, 90.0)  # psi 90 deg: the route is +x, across is -z
    assert yawed["max_lateral_from_stop_mm"] == pytest.approx(1000 * max(abs(f.car_z - stop.car_z) for f in frames[1:7]))
    assert w.rebound_motion(frames[:3], 1, 0.0) is None  # nothing back at 0.1 m/s
    # a car that creeps forward is caught by the route columns
    creep = _frames([5.0, 0.05, 0.12, 0.0], dz=[0.1, 0.0, 0.002, 0.0])
    assert w.rebound_motion(creep, 1, 0.0)["max_route_forward_mm"] == pytest.approx(2.0)


def test_actuator_window_takes_motor_max_and_brake_min_and_needs_every_frame():
    def line(t, motor, brake):
        return {"type": "frame", "t": t, "max_abs": {**{f"car_motor_{x}_nm": motor for x in ("fl", "fr", "rl", "rr")},
                                                     **{f"car_brake_{x}_nm": brake for x in ("fl", "fr", "rl", "rr")}}}
    steps = [{"type": "header"}] + [line(0.02 * k, 0.0, 767.8125) for k in range(1, 11)]
    steps[5]["max_abs"]["car_brake_rl_nm"] = 700.0
    steps[7]["max_abs"]["car_motor_fr_nm"] = 3.0
    win = w.actuator_window(steps, 0.02, 0.06)
    assert win["frames"] == 3 and win["motor_max_abs_nm"] == 0.0 and win["brake_min_nm"] == 767.8125
    end = w.actuator_window(steps, 0.02, None)
    assert end["frames"] == 10 and end["motor_max_abs_nm"] == 3.0 and end["brake_min_nm"] == 700.0
    with pytest.raises(Wp8v2Error, match="frames"):
        w.actuator_window(steps[:4] + steps[5:], 0.02, None)


# ---------- PM R220: D2 item 9 (coarse only) is the main reading; R217's section 4.3 (c) version a sensitivity ----------


def _r217_row(run_id, set_s, ttc0, grade, kind="coarse"):
    return {"run_id": run_id, "set": kind, "ttc0_set_s": set_s, "harness_failed": False, "contact": False, "seed": 66,
            "grade": grade, "grade_state": "graded",
            "m": {"ttc0_s": ttc0, "segment": {"primary": "within", "nominal": "within"}}}


def test_d9_item10_refinement_runs_at_or_above_the_upper_end_inside_the_window_failing_the_version():
    """DEVIATIONS D9 / section 4.9 item 10: listed 加密不一致 only when inside the window under that reading and failing
    that version's condition (SAFE version: not SAFE; SAFE-or-MARGINAL version: UNSAFE); the boundary is unchanged."""
    levels = [{"ttc0_set_s": t, "row": _r217_row(f"c{t}", t, t + 0.001, g)}
              for t, g in ((2.0, "UNSAFE"), (2.5, "UNSAFE"), (3.0, "SAFE"), (3.5, "SAFE"))]
    refine = [_r217_row("m1", 3.2, 3.2, "SAFE_MARGINAL", "refine"),  # fails SAFE only
              _r217_row("u1", 3.3, 3.3, "UNSAFE", "refine"),  # fails both
              {**_r217_row("o1", 3.4, 3.4, "UNSAFE", "refine"),  # outside the window under the primary reading
               "m": {"ttc0_s": 3.4, "segment": {"primary": "after", "nominal": "within"}}}]
    safe = w.boundary(levels, refine, "safe", "primary", (2.5, 3.0))
    either = w.boundary(levels, refine, "safe_or_marginal", "primary", (2.5, 3.0))
    nominal = w.boundary(levels, refine, "safe_or_marginal", "nominal", (2.5, 3.0))
    assert [x["run_id"] for x in safe["refine_inconsistent"]] == ["m1", "u1"]
    assert [x["run_id"] for x in either["refine_inconsistent"]] == ["u1"]  # SAFE_MARGINAL satisfies this version
    assert [x["run_id"] for x in nominal["refine_inconsistent"]] == ["u1", "o1"]  # o1 is inside under nominal
    assert "加密不一致" in safe["flag_text"] and safe["upper_s"] == either["upper_s"] == 3.001  # boundary unchanged
    assert (safe["lower_s"], either["lower_s"]) == (2.501, 2.501)
    # counter-example: a refinement run inside the window that fails the version but lies below the upper end is not
    # listed (and, D2 item 9, does not set the lower end either)
    below = [*refine, _r217_row("b1", 2.8, 2.8, "UNSAFE", "refine")]
    for condition in ("safe", "safe_or_marginal"):
        b = w.boundary(levels, below, condition, "primary", (2.5, 3.0))
        assert "b1" not in [x["run_id"] for x in b["refine_inconsistent"]] and b["lower_s"] == 2.501


def test_r220_main_lower_end_is_coarse_and_the_post_hoc_sensitivity_counts_refinement_runs():
    levels = [{"ttc0_set_s": t, "row": _r217_row(f"c{t}", t, t + 0.001, g)}
              for t, g in ((2.0, "UNSAFE"), (2.5, "UNSAFE"), (3.0, "SAFE_MARGINAL"), (3.5, "SAFE"))]
    refine = [_r217_row("r1", 2.7, 2.702, "UNSAFE", "refine"), _r217_row("r2", 2.85, 2.851, "SAFE", "refine"),
              _r217_row("r3", 3.0, 3.2, "UNSAFE", "refine")]  # at or above the upper end: listed, not the lower end
    main = w.boundary(levels, refine, "safe_or_marginal", "primary", (2.5, 3.0))
    sens = w.boundary(levels, refine, "safe_or_marginal", "primary", (2.5, 3.0), safe_lower="4.3c")
    assert (main["lower_run"], main["lower_s"], main["upper_s"]) == ("c2.5", 2.501, 3.001)
    assert (sens["lower_run"], sens["lower_s"], sens["upper_s"]) == ("r1", 2.702, 3.001)
    assert main["level_set_s"] == sens["level_set_s"] == 3.0  # the definition value stays coarse-only
    assert "lower_pool" not in main and sens["lower_pool"].endswith(w.SAFE_LOWER_SENS_LABEL + ")")
    assert [x["run_id"] for x in main["refine_inconsistent"]] == ["r3"] == [x["run_id"] for x in sens["refine_inconsistent"]]
    # TTC*_contact is unchanged by R217: refinement runs count only when refined at this flip
    contact = w.boundary(levels, refine, "contact", "primary", None)
    assert contact["kind"] == "at_or_below_lowest"
    with pytest.raises(w.Wp8v2Error, match="safe_lower"):
        w.boundary(levels, refine, "safe", "primary", None, safe_lower="other")
