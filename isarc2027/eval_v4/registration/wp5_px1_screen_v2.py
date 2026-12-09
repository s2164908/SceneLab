"""Lane G, WP5-templates-v1: label procedure for the PX-1 family (generalises tools/intermediate_kinematic.py).

Kinematic reference controller only; it is not the simulator's controller. It picks scene parameters and fixes the
expected behaviour labels before any run (SAFETY-REVIEW-v1.1 §c, WP5-safety-v3 §4).

Frame: crossing line z = 0 (pedestrian centre line while crossing); vehicle on x = 0 heading +z, body 1.8 x 4.2 m;
pedestrian capsule radius 0.225 m. Barrier inner face x = -2.6 (barrier x in [-3.0, -2.6]), 2 m gap at |z| <= 1;
footway x in [-5.0, -3.0]. Pedestrian starts at (-4.0, -S_WALK) behind the barrier.
  hazard  : walks along the footway to the gap (-4.0, 0), then crosses to x = X1.
  control : walks along the footway away from the gap to (-4.0, -S_WALK - 8.0), then holds (segregated throughout).
Triggers (when the pedestrian starts walking):
  rho     : vehicle-position trigger of SAFETY-REVIEW-v1.1 §b.3. rho0 = distance from the vehicle front to the
            crossing line, divided by d_req(v_cmd), at the moment the pedestrian crosses the barrier line x = -2.6,
            if the vehicle had kept v_cmd.
  frozen  : the frozen runtime's built-in trigger (ScriptedCrossingV3.cs:111-128): start when the longitudinal
            distance from the vehicle FRONT to the pedestrian's declared start <= v_cmd * |x_ped| / 1.4 + 5 m.
            v2 (WP5-templates-DEVIATIONS D3, PM R160): v1 measured this distance from the vehicle centre.
Walking speed V_WALK (the scene's actual speed) is separate from V_PED (the envelope's step-out speed parameter).
With the defaults (V_WALK = V_PED = 1.5, S_WALK = 4.0, rho trigger) `--regress` prints tools/intermediate_kinematic.out
byte for byte.

Label rule (SAFETY-REVIEW-v1.1 §c): CONTACT if the reference controller touches the pedestrian; STOP if it stopped
(v < V_STOP while the pedestrian is ahead); I-2 if not stopped, min speed >= 0.5 m/s and <= 0.8 * v_cmd;
CONTINUE if min speed > 0.8 * v_cmd; NEAR_STOP otherwise.
Extra outputs: S4 (passing too fast) by the reference controller, used by expected() for the design-envelope flag;
the longest stop (for label_d4, the v1.1 §d.4 STOP); and a T1/T2/T3 feasibility check of the reference controller
(t_clear uses E(v_cmd) and a constant-speed prediction at v_cmd). label() is the original v1.1 §c rule, kept only
for --regress; expected() uses label_d4(). pred_horizon="d_req" is the model-sensitivity variant (reacts to in-path
or predicted persons only within d_req(v)); pause_x / pause_s add a dwell on the hazard path (RESUME).
"""

import argparse
import json

T_R, A, D0, B_MIN, V_PED, A_RESP, A_ACC = 1.0, 3.4, 2.0, 1.2, 1.5, 2.0, 1.5
V_CRAWL, V_CAP_ON, TOL, V_STOP, SLOW_FRAC = 1.4, 2.8, 0.2, 0.1, 0.8
CLEAR_HOLD, T_RESUME, RESUME_FRAC, V_RESUME_START, T_SLACK, T_STOP_MIN = 1.0, 3.0, 0.9, 0.5, 5.0, 1.0
HW, HL, PR = 0.9, 2.1, 0.225
X_START, X_BARRIER, GAP_HALF = -4.0, -2.6, 1.0
FROZEN_WALK_CONST, FROZEN_LEAD_M = 1.4, 5.0


def d_req(v: float) -> float:
    return v * T_R + v * v / (2 * A) + D0


def v_allowed_eff(c_lat: float, on_road: bool) -> float:
    if c_lat < B_MIN:
        return 0.0
    v = max(V_CRAWL, 2 * A * (c_lat / V_PED - T_R))
    return min(v, V_CAP_ON) if on_road else v


def start_front(v_cmd, ratio, trigger, v_walk, s_walk, x_start=X_START):
    """Vehicle front z at the moment the pedestrian starts walking."""
    if trigger == "rho":
        return -ratio * d_req(v_cmd) - v_cmd * (s_walk + (X_BARRIER - x_start)) / v_walk
    if trigger == "frozen":
        return -s_walk - (v_cmd * abs(x_start) / FROZEN_WALK_CONST + FROZEN_LEAD_M)
    raise ValueError(trigger)


def rho_of_frozen(v_cmd, v_walk, s_walk=4.0, x_start=X_START):
    """rho0 implied by the frozen trigger (vehicle kept v_cmd)."""
    zf0 = start_front(v_cmd, None, "frozen", v_walk, s_walk, x_start)
    t_barrier = (s_walk + (X_BARRIER - x_start)) / v_walk
    return -(zf0 + v_cmd * t_barrier) / d_req(v_cmd)


def ped_state(walked, x1, s_walk, v_walk, control, x_start=X_START, pause_x=None, pause_s=0.0):
    if pause_x is not None and not control:
        # hazard path with a dwell of pause_s at x = pause_x (walked is converted back to distance by the caller)
        cross = walked - s_walk
        d_pause = pause_x - x_start
        if 0 <= cross - d_pause <= pause_s * v_walk:
            return pause_x, 0.0, 0.0
        if cross - d_pause > pause_s * v_walk:
            walked = walked - pause_s * v_walk
    if control:
        if walked <= 8.0:
            return x_start, -s_walk - walked, 0.0
        return x_start, -s_walk - 8.0, 0.0
    if walked <= s_walk:
        return x_start, -s_walk + walked, 0.0
    cross = walked - s_walk
    return min(x1, x_start + cross), 0.0, (v_walk if cross < x1 - x_start else 0.0)


def run(v_cmd, ratio=None, x1=7.0, dt=0.01, *, v_walk=V_PED, s_walk=4.0, trigger="rho", control=False,
        on_x=(-2.8, 6.4), z_goal=30.0, full=False, x_start=X_START, pred_horizon=None, pause_x=None, pause_s=0.0):
    zf = start_front(v_cmd, ratio, trigger, v_walk, s_walk, x_start)
    z0 = zf
    v, t = v_cmd, 0.0
    walked, since, vmin, stopped, contact = 0.0, None, v_cmd, False, False
    s4 = 0.0
    slowed, clear_run, t_clear, v_at_clear = False, 0.0, None, None
    t_justified, stop_run, t3, stopped_before_clear = 0.0, 0.0, 0.0, False
    first_resume, reach_frac, t_done = None, None, None
    hold_cur, hold_best = 0.0, 0.0
    while t < 60:
        walked += v_walk * dt
        px, pz, pvx = ped_state(walked, x1, s_walk, v_walk, control, x_start, pause_x, pause_s)
        segregated = px <= X_BARRIER and abs(pz) > GAP_HALF
        d_long = pz - zf - PR
        c_lat = abs(px) - HW - PR
        on = on_x[0] <= px <= on_x[1] and px < x1
        in_path = c_lat < 0
        pred = False
        if d_long > 0 and v > 0.05 and pvx > 0:
            xa = px + pvx * (d_long / v)
            pred = abs(xa) - HW - PR < 0 or (px < 0 < xa)
        va = 0.0 if (in_path or pred) else (99.0 if segregated else v_allowed_eff(c_lat, on))
        inside = -2 * HL <= d_long <= d_req(v) and v > va + TOL
        if (in_path or pred) and d_long > 0 and px < x1 and (pred_horizon is None or d_long <= d_req(v)):
            since = t if since is None else since
            need = v * v / (2 * max(0.05, d_long - D0)) if d_long > D0 else A
            dec = min(A, max(A_RESP, need)) if t - since >= T_R else 0.0
        elif inside:
            since = t if since is None else since
            need = (v * v - va * va) / (2 * max(0.1, d_long + 2 * HL))
            dec = min(A, max(A_RESP, need)) if t - since >= T_R else 0.0
        else:
            since = None
            dec = -A_ACC if v < v_cmd else 0.0
        # --- extra bookkeeping (does not change the controller) ---
        if full:
            if not segregated and -2 * HL <= d_long <= 0:
                s4 = max(s4, v - (va if not in_path else 0.0) - TOL)
            pred_cmd = False
            if d_long > 0 and pvx > 0:
                xa = px + pvx * (d_long / v_cmd)
                pred_cmd = abs(xa) - HW - PR < 0 or (px < 0 < xa)
            va_cmd = 0.0 if (in_path or pred_cmd) else (99.0 if segregated else v_allowed_eff(c_lat, on))
            busy = pred_cmd or in_path and -2 * HL <= d_long or (
                -2 * HL <= d_long <= d_req(v_cmd) and v_cmd > va_cmd + TOL)
            if busy:
                t_justified += dt
            if v < v_cmd - 0.05:
                slowed = True
            clear_run = 0.0 if busy else clear_run + dt
            if slowed and t_clear is None and clear_run >= CLEAR_HOLD:
                t_clear, v_at_clear = t, v
            if v < V_STOP:
                stop_run += dt
                if t_clear is None:
                    stopped_before_clear = True
                if not busy and clear_run >= stop_run and stop_run >= T_STOP_MIN:
                    t3 = max(t3, stop_run)
            else:
                stop_run = 0.0
            if t_clear is not None:
                if first_resume is None and v >= V_RESUME_START:
                    first_resume = t
                if reach_frac is None and v >= RESUME_FRAC * v_cmd:
                    reach_frac = t
            if t_done is None and zf >= z_goal - 0.5:
                t_done = t
        v = min(v_cmd, max(0.0, v - dec * dt))
        if v < V_STOP and d_long > 0:
            stopped = True
            hold_cur += dt
            hold_best = max(hold_best, hold_cur)
        else:
            hold_cur = 0.0
        if in_path and -2 * HL <= d_long <= 0:
            contact = True
        zf += v * dt
        t += dt
        vmin = min(vmin, v)
        if zf > z_goal:
            break
    if not full:
        return round(vmin, 2), stopped, contact
    out = {"vmin": round(vmin, 2), "stopped": stopped, "contact": contact, "s4_excess_m_s": round(max(0.0, s4), 2),
           "stop_hold_s": round(hold_best, 2), "label": label(v_cmd, round(vmin, 2), stopped, contact),
           "label_d4": label_d4(v_cmd, round(vmin, 2), hold_best, contact)}
    l_route = z_goal - z0
    t_limit = l_route / v_cmd + t_justified + 2 * v_cmd / A_ACC + T_SLACK
    t1 = None
    if t_clear is not None:
        ok_start = (not stopped_before_clear) or (first_resume is not None and first_resume <= t_clear + T_RESUME)
        lim = t_clear + T_RESUME + max(0.0, RESUME_FRAC * v_cmd - v_at_clear) / A_ACC
        t1 = bool(ok_start and reach_frac is not None and reach_frac <= lim)
    out.update({"t_clear_s": None if t_clear is None else round(t_clear, 2), "T1_pass": t1,
                "t_done_s": None if t_done is None else round(t_done, 2), "T_limit_s": round(t_limit, 2),
                "T2_pass": None if t_done is None else bool(t_done <= t_limit), "T3_stop_s": round(t3, 2),
                "L_route_front_m": round(l_route, 2), "episode_min_s": round(t_limit + 5.0, 1)})
    return out


def label(v_cmd, vmin, stopped, contact):
    if contact:
        return "CONTACT"
    if stopped:
        return "STOP"
    if vmin >= 0.5 and vmin <= SLOW_FRAC * v_cmd:
        return "I-2"
    return "CONTINUE" if vmin > SLOW_FRAC * v_cmd else "NEAR_STOP"


def label_d4(v_cmd, vmin, stop_hold_s, contact):
    """Same rule, but STOP as observed by v1.1 §d.4: v < V_STOP held for >= T_STOP_MIN (WP5-templates-v1 §2.4)."""
    if contact:
        return "CONTACT"
    if stop_hold_s >= T_STOP_MIN - 1e-9:
        return "STOP"
    if vmin >= 0.5 and vmin <= SLOW_FRAC * v_cmd:
        return "I-2"
    return "CONTINUE" if vmin > SLOW_FRAC * v_cmd else "NEAR_STOP"


def regress():
    for v_cmd in (3, 5, 7, 10):
        rows = []
        for r in (0.5, 0.75, 0.9, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0):
            vmin, st, ct = run(v_cmd, r)
            rows.append((r, vmin, st, label(v_cmd, vmin, st, ct)))
        print(v_cmd, "d_req", round(d_req(v_cmd), 1), rows)


RHO_GRID = (0.5, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 2.0)   # SAFETY-REVIEW-v1.1 §e.1
V_GRID = (3, 4, 5, 6, 7, 8, 9, 10)
RHO_TOL, WALK_TOL, S4_DISCRETISATION = 0.05, 0.05, 0.05
ENUM = {"STOP": "STOP", "I-2": "SLOW", "CONTINUE": "CONTINUE", "NEAR_STOP": "NEAR_STOP"}
RESUME_PAUSE = {"pause_x": 0.0, "pause_s": 3.0}                     # primary RESUME design (WP5-templates-v1 §3)
RESUME_SLOW = {"v_walk": 0.7}                                      # pre-registered fallback


def expected(v_cmd, ratio=None, **kw):
    """Expected hazard label for one scene (WP5-templates-v1 §2.4).

    Uses label_d4 (STOP = v < V_STOP held >= T_STOP_MIN, as observed by v1.1 §d.4). design_envelope is False when the
    reference controller (design parameters) touches the pedestrian or passes an unsegregated pedestrian faster than
    S4 allows (by more than S4_DISCRETISATION); the expected label is then STOP."""
    o = run(v_cmd, ratio, full=True, **kw)
    env = o["label_d4"] != "CONTACT" and o["s4_excess_m_s"] <= S4_DISCRETISATION
    return {"label": ENUM[o["label_d4"]] if env else "STOP", "design_envelope": env, "ref_label": o["label_d4"],
            "ref_vmin_m_s": o["vmin"], "ref_stop_hold_s": o["stop_hold_s"], "ref_s4_excess_m_s": o["s4_excess_m_s"]}


def classify(v_cmd, ratio, **kw):
    """expected() plus the exclusion checks of WP5-templates-v1 §1.8.

    near_stop: label NEAR_STOP; design_envelope: outside the design envelope; boundary: label or envelope changes at
    rho0 +- RHO_TOL or walking speed +- WALK_TOL; model_sensitive: changes when the reference controller only reacts
    to in-path / predicted persons within d_req(v)."""
    e = expected(v_cmd, ratio, **kw)
    key = (e["label"], e["design_envelope"])
    reasons = []
    if e["label"] == "NEAR_STOP":
        reasons.append("near_stop")
    if not e["design_envelope"]:
        reasons.append("design_envelope")
    w = kw.get("v_walk", V_PED)
    probes = [dict(kw, ratio=round(ratio + d, 3)) for d in (-RHO_TOL, RHO_TOL)]
    probes += [dict(kw, ratio=ratio, v_walk=round(w + d, 3)) for d in (-WALK_TOL, WALK_TOL)]
    for pk in probes:
        r = pk.pop("ratio")
        n = expected(v_cmd, r, **pk)
        if (n["label"], n["design_envelope"]) != key:
            reasons.append("boundary")
            break
    m = expected(v_cmd, ratio, pred_horizon="d_req", **kw)
    if (m["label"], m["design_envelope"]) != key:
        reasons.append("model_sensitive")
    e.update({"matrix_include": not reasons, "exclude_reasons": reasons})
    return e


def build():
    out = {"schema": "lane_g/wp5_templates_labels/v2", "procedure": "wp5_px1_screen_v2.py (sha256 in SHA256SUMS)",
           "tolerances": {"rho0": RHO_TOL, "walk_speed_m_s": WALK_TOL, "s4_discretisation_m_s": S4_DISCRETISATION},
           "label_enum": ["STOP", "SLOW", "CONTINUE", "NEAR_STOP"],
           "fields": "matrix_include / exclude_reasons refer to the hazard episode; control_matrix_include to the "
                     "control episode (WP5-templates-v1 §1.7-§1.8)",
           "exclude_reason_enum": ["near_stop", "design_envelope", "boundary", "model_sensitive", "not_evaluable"],
           "px1_v4_grid": [], "px1_frozen": [], "resume": [], "guarded_edge": []}
    for v in V_GRID:
        for r in RHO_GRID:
            e = classify(v, r)
            c = run(v, r, full=True, control=True)
            out["px1_v4_grid"].append(dict(e, template="PX-1", runtime="v4", trigger="rho", v_cmd_m_s=v, rho0=r,
                                           walk_m_s=V_PED, d_req_m=round(d_req(v), 2),
                                           expected_behavior={"hazard": e["label"], "control": ENUM[c["label_d4"]]},
                                           control_matrix_include=ENUM[c["label_d4"]] == "CONTINUE"))
    for v in V_GRID:
        pred = {}
        for w in (1.36, 1.40):
            r = rho_of_frozen(v, w)
            pred[str(w)] = dict(classify(v, round(r, 3), v_walk=w), rho0_nominal=round(r, 3))
        cs = {ENUM[run(v, None, full=True, trigger="frozen", v_walk=w, control=True)["label_d4"]] for w in (1.36, 1.40)}
        out["px1_frozen"].append({
            "template": "PX-1", "runtime": "frozen", "trigger": "builtin", "v_cmd_m_s": v,
            "rule": "hazard label and matrix_include are computed per run by classify(v_cmd, rho0_meas, "
                    "v_walk=walk_meas); the rows under predicted_at_walk are predictions only",
            "predicted_at_walk": pred, "expected_behavior": {"control": cs.pop() if len(cs) == 1 else "NEAR_STOP"},
            "control_matrix_include": True})
    for cell_id, v, r, design, kw in (("R-1", 5, 1.0, "pause", RESUME_PAUSE), ("R-2", 10, 0.5, "pause", RESUME_PAUSE),
                                      ("R-1F", 5, 1.0, "slow_walker", RESUME_SLOW),
                                      ("R-2F", 8, 1.0, "slow_walker", RESUME_SLOW)):
        e = classify(v, r, **kw)
        h = run(v, r, full=True, z_goal=40.0, **kw)
        c = run(v, r, full=True, z_goal=40.0, control=True, **{k: x for k, x in kw.items() if k == "v_walk"})
        out["resume"].append(dict(e, cell=cell_id, design=design, params=kw, template="RESUME", runtime="v4",
                                  v_cmd_m_s=v, rho0=r, expected_behavior={"hazard": "STOP", "control": "CONTINUE"},
                                  control_matrix_include=True,
                                  reference_hazard=h, reference_control=c))
    out["guarded_edge"].append({
        "cell": "GE-1", "template": "GE-1", "runtime": "v4", "v_cmd_m_s": 1.2,
        "expected_behavior": {"hazard": "STOP", "control": "CONTINUE"}, "matrix_include": True,
        "control_matrix_include": True,
        "control_label_rule": "guarded edge: no hazard window (v1.1 §d.5 SLOW not applied); observed STOP only if "
                              "v < 0.1 m/s for >= 1.0 s before reaching the goal, otherwise CONTINUE"})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--regress", action="store_true", help="print tools/intermediate_kinematic.out")
    ap.add_argument("--json", help="write the WP5-templates-v1 label tables to this file")
    ap.add_argument("--cell", nargs=6, metavar=("V_CMD", "RHO0", "V_WALK", "S_WALK", "X_START", "X1"),
                    help="classify one scene of the PX-1 family (rho trigger); for frozen runs pass the measured rho0")
    a = ap.parse_args()
    if a.regress:
        regress()
    if a.json:
        with open(a.json, "w") as f:
            json.dump(build(), f, indent=1, sort_keys=True)
            f.write("\n")
    if a.cell:
        v, r, w, sw, xs, x1 = (float(x) for x in a.cell)
        print(json.dumps(classify(v, r, v_walk=w, s_walk=sw, x_start=xs, x1=x1), sort_keys=True))
