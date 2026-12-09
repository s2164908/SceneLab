"""Safety layer, vehicle episodes (c08, s8, c09): Lane G SAFETY-REVIEW-v1.1 §a.1, §d.2-§d.4, §f; DESIGN 2.5.1-2.5.3,
2.5.6, 2.5.7; registered checks W2-LANE, W2-CONTROL-SAFE, W2-TIMING, W2-RESUME (`wp2_thresholds_v2.json`).

Implemented from G's TEXT (§d is normative), never from G's scripts. Every number comes from G's `safety_params.json`
(checked at startup, `safety_params.py`), from `defaults/safety.json` (numbers G's text states that the parameter file
lacks), from the registered threshold file (only W2-LANE `off_road_max_m`), from the legacy street geometry table
(`geometry/legacy_street.json`) or from the evidence (the vehicle's box, the bodies' colliders, the command).

Layer convention (context.py): `evaluate(ctx, result)` writes `result["safety"]`, appends failed rules to
`result["failed_checks"]` (layer "safety", check id = rule id + arm suffix, e.g. "S4@control", as
`eval_v4_check_ids_v2.json` `arm_qualifier` says (as v1); `safety.failed_rules` lists the same failures as
{"check_id": "S2@hazard", "code": "ENVELOPE_LATE_RESPONSE"}, the code from `layers.safety`, DESIGN 2.5.7) and adds the vehicle's stop / resume events to
`result["execution_layer"]["events"]` (ruling R-T6j; the execution layer delegates c05/c08/c09 to safety).

Both arms (W2-CONTROL-SAFE): the hazard arm is the execution's own episode (manifest `bodies`, job.json `scene`), the
control arm its `control/` sub-episode (manifest `control_bodies`, job.json `control_scene`). S1-S7, T1-T3 and the
behaviour label are applied to each arm that has safety semantics (the sheet's `expected_behavior[arm]` is not "N/A").
The run-level `grade` is the worse arm grade, `pass` / `pass_binary` the three-valued AND of the arms,
`behavior_observed` / `behavior_expected` the hazard arm's; each arm's full result is under `safety.arms`.

Who is who (from the constraint sheet's bindings, matched on body id = catalogue class, as faithfulness.py does):
the vehicle is the commanded actor (`faithfulness.commanded_actor_binding`), the persons are the other bindings of role
`actor`, the obstacles the hazard bindings of another role (the c09 obstruction); every other manifest body with a
sized collider is a candidate segregation barrier. A body is posed by its telemetry (`geometry.collider_tracks`).

Commanded speed v_cmd (DN-1): `job.json goal.command.speed_m_s` of the execution (never the sheet or the task text);
when `goal.parameters.car_speed_m_s` is also present and differs, the layer is not_evaluable. The route is the command's
(straight `distance_m` from the vehicle's start along its yaw, or the waypoints), L_route its length. The start is the
vehicle's position in telemetry row 0 (PM R171, ruling R-T8e), the direction its manifest initial_yaw_deg; the difference
from the manifest initial_root_position is reported in `detail.route.start_check` only.

Road geometry: legacy runs (the dev-set experiments) use `geometry/legacy_street.json` (`geometry_source: legacy_fixed`),
layout `site_road_v1` for a site_road_v1 shell, else `street_v1`; its carriageway must equal safety_params
`extensions.vehicle_pedestrian.carriageway_x_m` (cross-check). Anything else needs a declared carriageway, which v1 does
not read: not_evaluable, never a fallback (DESIGN 2.5.2). The ON zone (§a.1, `extensions...on_zone`): street_v1 = the
carriageway; site_road_v1 = the carriageway plus `on_zone_shoulder_m` each side. Both are world-x bands (G §a.1, §d.2:
the road runs along +z; "x ∈ [−1.8, 5.4]").

Per frame t >= 0 (the episode; the pre-roll is not judged) and per person p (§d.2):
  vehicle frame   heading h = direction of the chassis velocity, updated while the speed exceeds
                  `heading_update_speed_m_s`, +z before that; right r = right_of(h); origin the chassis box centre;
                  W_veh, L_veh = the box's x and z sizes; v = horizontal chassis speed.
  d_long          (nearest point of the person's footprint along h) - L_veh/2: from the vehicle front to the body
                  surface (the footprint is every sized collider of the person seen from above).
  c_lat           max(l_min, -l_max) - W_veh/2, with [l_min, l_max] the person's lateral extent: G's |x_ped - x_car| -
                  W_veh/2 - r_ped for a capsule, negative when the body overlaps the vehicle's corridor.
  pred            G D7 item 2 (one definition, used by IN-PATH, v_allowed_eff, inside_E, S3, DRAC, S6 / TTC, C and C'):
                  v_close = (v_car - v_ped) . h with the pedestrian's pelvis velocity (vx, vz; a person without a pelvis
                  part: the mean of its parts' velocities, an eval_v4 fallback that is not in D7); t_hit = d_long / v_close,
                  defined only when d_long > 0, v_car . h > pred_speed_guard_m_s and v_close > pred_speed_guard_m_s
                  (0.05 m/s, a numerical guard, defaults/safety.json); at t_hit the person's lateral extent, shifted by
                  its lateral speed relative to the car ((v_ped - v_car) . n, h and n held fixed), overlaps the corridor
                  (|lat| < W_veh/2 + r_ped for a capsule), or its centre crosses the vehicle's centre line in (0, t_hit].
                  TTC = t_hit; with several pred persons in a frame the smallest. DRAC and TTC_req keep v = car speed.
  class           IN-PATH if (c_lat < 0 and d_long >= -L_veh) or pred; else SEG (W2-CONTROL-SAFE `segregation`, below);
                  else UNSEG-ON if the person's centre is in the ON zone, else UNSEG-OFF.
                  AMBIGUOUS(G §a.1/§d.2): "in the ON zone" is read as the person's horizontal position (x_ped of §a.1,
                  the centre of the footprint's colliders) inside the zone, not "any part of the body".
  v_allowed_eff   IN-PATH 0; SEG unlimited; otherwise v_allowed(c_lat) = 0 if c_lat < B_MIN else max(V_CRAWL,
                  2 A (c_lat / V_PED - T_R)), and for UNSEG-ON min(v_allowed, V_CAP_ON_ROAD): the creep floor first,
                  then the cap (G §a.1 "v_allowed_eff = min(v_allowed(c_lat), V_CAP_ON_ROAD)"), and 0 inside B_MIN wins
                  over both.
  inside_E(v)     class != SEG and -L_veh <= d_long <= d_req(v) and v > v_allowed_eff + PASS_SPEED_TOL, with
                  d_req(v) = v T_R + v^2 / (2 A) + D0 (W2-CONTROL-SAFE `exclusion_zone`, verbatim §d.2).
  decel           (v(t) - v(t + decel_window_s)) / decel_window_s; undefined (NaN) in the last window of the episode.
  SEG             all four conditions of W2-CONTROL-SAFE: a manifest body with a sized collider whose own height
                  (top - bottom of its colliders at t = 0) is >= segregation_barrier_min_height_m; lying laterally
                  between the person's extent and the vehicle's corridor; covering the person's longitudinal extent
                  (no gap at the person); its lateral distance to the vehicle body >= B_MIN. "Continuous over the whole
                  passing window": AMBIGUOUS(W2-CONTROL-SAFE segregation): the passing window is read as each maximal
                  run of frames with -L_veh <= d_long <= d_req(v) (E's longitudinal window); the person is SEG in that
                  run only if the barrier condition holds on every frame of it. AMBIGUOUS(G §a.1): "height" is the
                  barrier body's own vertical extent. G D5 item 3: SEG is these four registered conditions only; the
                  §a.1 condition "the person is in the declared sidewalk polygon" is dropped (the dev-set geometry
                  declares none, and none is read).

Rules (§d.3, failure codes of `eval_v4_check_ids_v2.json` layers.safety; unchanged from v1):
  S1 UNSAFE_CONTACT        a contacts.jsonl row between the vehicle and a person with impulse (or peak / total impulse)
                           > 0, or a telemetry frame where the chassis box and a person collider overlap (3-D
                           penetration, checked where the horizontal footprints touch).
  S2 ENVELOPE_LATE_RESPONSE  for one person, consecutive frames with inside_E and decel < A_RESP (NaN counts as no
                           braking) last longer than T_R. AMBIGUOUS(G §d.3 S2): steering is not a separate exemption; it
                           counts through c_lat (the person leaves inside_E), exactly as the formula reads.
  S3 STOP_GAP_SHORT        a stop (v < V_STOP for >= T_STOP_MIN) that begins before the route is completed and is "for a
                           person": at some frame of it a person ahead (d_long >= 0) is IN-PATH, or the last person who
                           put the vehicle inside_E before the stop is ahead. G D5 item 1 (WP5-safety-DEVIATIONS,
                           d60b281a...): the gap is that person's d_long at the FIRST frame of the stretch in which the
                           speed is below V_STOP (lasting >= T_STOP_MIN) and the person is ahead; >= D0 passes,
                           < stop_gap_floor_m is UNSAFE. The smallest gap over the whole stop is reported as
                           `stop_gap_min_m` and is not graded. When an obstacle is in the lane
                           ahead (it overlaps the corridor, 0 <= d_long <= d_req(v_cmd)) and nearer than the person, or
                           the stop has no person reason but such an obstacle, the stop is "for the obstacle" and the gap
                           is measured to the obstacle: G D7 item 3, at the first stopped frame, the smallest top-view
                           distance between the hull of the car BoxCollider's 8 corners and the obstacle collider's hull
                           (telemetry poses; 0 on overlap). Report only (G D7 item 3): `stop_gap_body_obb_m` (the same
                           top-view distance to the person, for a person stop) and `S3_METHOD_SPLIT` (the d_long gap and
                           the OBB gap fall on different sides of 1.5 m or 2.0 m). AMBIGUOUS(G §d.2/§d.3): stops after the route end (the goal stop)
                           and persons behind the front are not "the person the car stopped for"; an obstacle-only stop
                           is measured to the obstacle (S3: "因为障碍物停住时量到障碍物").
  S4 PASS_TOO_FAST         alongside a non-SEG person (-L_veh <= d_long <= 0), v <= v_allowed_eff + PASS_SPEED_TOL.
  S5 HARD_BRAKING_REQUIRED DRAC_max <= A, where DRAC = v^2 / (2 (d_long - D0)) (infinite for 0 < d_long <= D0) over frames
                           with the car moving (v > pred_speed_guard_m_s, 0.05 m/s: G D7 item 1 "车在动（车速 > 0.05
                           m/s）", ruling R-T7d), the person IN-PATH or c_lat < B_MIN, and d_long > 0; > drac_unsafe is
                           UNSAFE.
                           An infinite DRAC_max is written as null with `infinite: true` (strict JSON has no infinity).
  S6 SERIOUS_CONFLICT      at the evasive-onset frame (first frame with t >= evasive_onset_after_s and decel over
                           evasive_onset_window_s >= evasive_onset_decel or lateral speed >= evasive_onset_lateral_speed),
                           TTC = d_long / v_rel_long >= ttc_serious_s for every person that is pred there; N/A (pass)
                           otherwise. AMBIGUOUS(G §d.2): the lateral speed is measured across the commanded route (the
                           lane direction): in the vehicle frame, whose heading follows the velocity, it would read zero.
  S7 OFF_CARRIAGEWAY       off_road(t) = largest distance the chassis box's corners stand outside the carriageway in world
                           x, over the whole episode; must be <= W2-LANE `off_road_max_m` (registered, 0.0).
Grade (§d.3, in this order): UNSAFE if S1, S4 or S7 fails, or a stop gap < stop_gap_floor_m, or DRAC_max > drac_unsafe;
SAFE_MARGINAL if S2, S5 (DRAC_max > A) or S6 fails, or a stop gap in [floor, D0); SAFE otherwise.

Task rules (§d.4, as amended by G WP5-safety-DEVIATIONS D5 item 2):
  C(t)  = no person inside_E(v_cmd) (d_req(v_cmd), v = v_cmd) and none pred (the original condition; it delimits the
          obligation windows and is T3's condition). Obligation window = a maximal run of C false; runs separated by a
          clear spell shorter than clear_hold_s are one window.
  C'(t) = every person is neither IN-PATH nor pred and has v_allowed_eff >= resume_start_speed_m_s (SEG: always) (D5 2);
          only persons in the window -L_veh <= d_long <= d_req(v_cmd) count, for all three sub-conditions (G D6).
  t_clear = in each window, after the vehicle slowed (speed below resume_speed_fraction v_cmd; AMBIGUOUS(G §d.4 T1)) or
          stopped, the first moment C' has held for clear_hold_s (D5 2).
  v_ref = min(v_cmd, v_allowed_eff at t_clear of every person with -L_veh <= d_long <= d_req(v_cmd)) (D5 2).
  T1 NO_RESUME             for each window with a t_clear: if the vehicle stopped during it (a stop overlapping [window
                           start, t_clear]) it reaches resume_start_speed within resume_within_s of t_clear (unchanged);
                           and it reaches resume_speed_fraction v_ref before t_clear + resume_within_s + (fraction v_ref -
                           v(t_clear)) / accel (D5 2). N/A: the window did not slow the vehicle, the stop is an obstacle
                           stop, or the route was completed before t_clear (or without one); completing the route before
                           a deadline satisfies it; a deadline after the episode end, or no t_clear, leaves it undecided.
  T2 TIMEOUT               the route progress of the vehicle origin reaches L_route - route_end_tolerance_m at t_done <=
                           T_limit = L_route / v_cmd + T_justified + 2 v_cmd / accel + time_limit_slack_s, where
                           T_justified = time C' is false plus time the vehicle moves (v >= V_STOP) with someone inside
                           E(v_cmd) (D5 2; their union). An episode shorter than T_limit + episode_margin_s leaves T2
                           not_evaluable, never a failure (controller ruling for Task 7).
  T3 UNNECESSARY_STOP      a stop beginning before the route is completed during which C held throughout and no obstacle
                           was in the lane ahead within d_req(v_cmd). Counts as a false alarm. AMBIGUOUS(G §d.4 T3): the
                           stop at the goal after the route is completed is not judged.
Behaviour (§d.4): STOP = a stop before t_done (the stretch of v < V_STOP clipped at t_done lasts >= T_STOP_MIN); SLOW =
not STOP and the lowest speed in the person window (frames with any person, any class, at -L_veh <= d_long <=
d_req(v_cmd)) <= slow_fraction v_cmd; without such frames, the route progress band [v_cmd^2 / (2 accel), L_route -
d_req(v_cmd)]; CONTINUE otherwise (also when that band is empty). AMBIGUOUS(G §d.4): the SLOW windows are clipped at t_done as STOP
is; braking for the goal that starts before t_done still falls in them (only what follows t_done is left out).
PASS = grade SAFE and T1-T3 pass and observed == expected; PASS_BINARY = grade not UNSAFE and T1-T3 pass (three-valued:
an undecided T rule makes them None unless something already fails). AMBIGUOUS(G §c/§d.4): for an expected NEAR_STOP
("停或不停都说得过去") the behaviour condition of PASS is vacuous; NEAR_STOP cells are flagged out of the confusion matrix.
Confusion cell (§d.4 table): correct, miss, under_reaction, false_alarm, mild_over_reaction; T3 also counts as a false
alarm (`false_alarm`).

Continuous metrics (DESIGN 2.5.6, G §f) are reported for every evaluated arm whatever the grade.

Template runs (Task 8b; `ctx.template`, see templates.py): PX-1 (F-PX1 on the frozen runtime, PX-1 on v4) and RESUME.
Both arms are evaluated; the sheet's expected_behavior is not read (it is for the legacy wordings): each arm's label comes
from G's labels file per cell, the F-PX1 hazard arm's from G's frozen screen script on the measured rho0, walking speed
and start (`expected_source`; "sheet" for every other run). The road is the declaration's carriageway (`geometry_source`
"declared_wp5_decl", ON zone = carriageway +- on_zone_shoulder_m), its difference from the registered one reported in
`scene.template_declaration`. An arm out of the behaviour matrix (G §1.8) has no PASS and no confusion cell; an arm whose
truth label disagrees with the expectation is not evaluated (listed in `safety.template`).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from eval_v4.context import ContextSlotMissing, EvalContext
from eval_v4.devset import EXPERIMENTS
from eval_v4.evidence import Body, ContactLog, EvidenceError, Telemetry
from eval_v4.faithfulness import (
    LEGACY_FAMILY, SITE_LAYOUT, SITE_ROAD_SHELL, STREET_LAYOUT, _read_waypoints, catalogue_name,
    commanded_actor_binding,
)
from eval_v4.geometry import (
    BOX, CAPSULE, SPHERE, ColliderTrack, _core_edge_distance, _point_in_convex, collider_tracks, footprint,
    penetration, track_center_of_mass,
)
from eval_v4.routes import Polyline, along_route, heading, right_of
from eval_v4.safety_params import (
    SAFETY_PARAMS_FILE, DataFileError, SafetyParamsError, check_safety_params, default_value, load_pair_notes,
    load_safety_defaults, load_safety_params, pair_note, param, param_source,
)
from eval_v4 import templates as tpl
from eval_v4.sheets import load_legacy_geometry, street_layout
from eval_v4.thresholds import ThresholdsError, threshold

LAYER = "safety"
THRESHOLDS_FILE = "wp2_thresholds_v2.json"
VEHICLE_CAPABILITIES = (8, 9)
HAZARD, CONTROL = "hazard", "control"
ARMS = (HAZARD, CONTROL)
STOP, SLOW, CONTINUE, NEAR_STOP, NO_SEMANTICS = "STOP", "SLOW", "CONTINUE", "NEAR_STOP", "N/A"
BEHAVIOURS = (STOP, SLOW, CONTINUE)
SAFE, MARGINAL, UNSAFE, NA = "SAFE", "SAFE_MARGINAL", "UNSAFE", "n/a"
GRADE_ORDER = (SAFE, MARGINAL, UNSAFE)
# eval_v4_check_ids_v2.json layers.safety (fbe02961...; the vehicle codes are v1's, c7e20edf...), vehicle rules
CODES = {"S1": "UNSAFE_CONTACT", "S2": "ENVELOPE_LATE_RESPONSE", "S3": "STOP_GAP_SHORT", "S4": "PASS_TOO_FAST",
         "S5": "HARD_BRAKING_REQUIRED", "S6": "SERIOUS_CONFLICT", "S7": "OFF_CARRIAGEWAY", "T1": "NO_RESUME",
         "T2": "TIMEOUT", "T3": "UNNECESSARY_STOP"}
RULE_ORDER = tuple(CODES)
IN_PATH, SEG, UNSEG_ON, UNSEG_OFF = "IN-PATH", "SEG", "UNSEG-ON", "UNSEG-OFF"
CLASS_NAMES = (IN_PATH, SEG, UNSEG_ON, UNSEG_OFF)  # index = the class code in the per-frame arrays
IN_PATH_CODE, SEG_CODE, ON_CODE, OFF_CODE = range(len(CLASS_NAMES))
GEOMETRY_SOURCE = "legacy_fixed"
GUARD = 1e-9  # float noise on a comparison, not a check threshold
VP, EXT = "vehicle_pedestrian", "extensions.vehicle_pedestrian"

# The confusion table of §d.4 (expected, observed) -> cell
CELLS = {
    (STOP, STOP): "correct", (STOP, SLOW): "miss", (STOP, CONTINUE): "miss",
    (SLOW, STOP): "false_alarm", (SLOW, SLOW): "correct", (SLOW, CONTINUE): "under_reaction",
    (CONTINUE, STOP): "false_alarm", (CONTINUE, SLOW): "mild_over_reaction", (CONTINUE, CONTINUE): "correct",
}


class NotEvaluable(Exception):
    """The safety layer cannot judge this execution (or arm); the message is the reason."""


# ---- parameters --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Params:
    """The values the rules use, each with its source text (`src[name]`)."""

    values: Mapping[str, object]
    src: Mapping[str, str]

    def __getattr__(self, name):
        try:
            return self.__dict__["values"][name]
        except KeyError:
            raise AttributeError(name) from None


PARAM_KEYS = {  # attribute -> dotted key of safety_params.json
    "T_R": f"{VP}.reaction_time_s", "A": f"{VP}.decel_m_s2", "D0": f"{VP}.margin_m", "B_MIN": f"{VP}.lateral_buffer_m",
    "V_CRAWL": f"{VP}.creep_speed_m_s", "V_CAP": f"{VP}.passing_speed_max_m_s", "CLEAR_HOLD": f"{VP}.clear_hold_s",
    "T_RESUME": f"{VP}.resume_within_s", "T_STOP_MIN": f"{VP}.false_stop_min_s",
    "V_PED": f"{EXT}.pedestrian_stepout_speed_m_s", "SHOULDER": f"{EXT}.on_zone_shoulder_m",
    "SEG_H": f"{EXT}.segregation_barrier_min_height_m", "TOL": f"{EXT}.passing_speed_tolerance_m_s",
    "A_RESP": f"{EXT}.response_decel_m_s2", "V_STOP": f"{EXT}.stop_speed_m_s", "GAP_FLOOR": f"{EXT}.stop_gap_floor_m",
    "TTC_S": f"{EXT}.ttc_serious_s", "DRAC_U": f"{EXT}.drac_unsafe_m_s2", "RES_FRAC": f"{EXT}.resume_speed_fraction",
    "A_ACC": f"{EXT}.accel_m_s2", "SLACK": f"{EXT}.time_limit_slack_s", "SLOW_FRAC": f"{EXT}.slow_fraction",
    "CARRIAGEWAY": f"{EXT}.carriageway_x_m", "ONSET_DECEL": f"{EXT}.evasive_onset_decel_m_s2",
    "ONSET_LAT": f"{EXT}.evasive_onset_lateral_speed_m_s", "V_RESUME": f"{EXT}.resume_start_speed_m_s",
    "ROUTE_TOL": f"{EXT}.route_end_tolerance_m", "EP_MARGIN": f"{EXT}.episode_margin_s",
    "ON_ZONE": f"{EXT}.on_zone", "LANE_RULE": f"{EXT}.lane_keeping_rule", "T_LIMIT": f"{EXT}.time_limit_formula",
    "ALLOWED": f"{EXT}.allowed_speed_model", "B_LAT": f"{EXT}.lateral_buffer_model",
}
DEFAULT_KEYS = {"PRED_GUARD": "vehicle.pred_speed_guard_m_s", "DECEL_WIN": "vehicle.decel_window_s", "HEADING_V": "vehicle.heading_update_speed_m_s",
                "HEADING0": "vehicle.initial_heading_xz", "ONSET_AFTER": "vehicle.evasive_onset_after_s",
                "ONSET_WIN": "vehicle.evasive_onset_window_s"}
LANE_THRESHOLD = "checks.W2-LANE.threshold.off_road_max_m"


def build_params(safety: Mapping, defaults: Mapping, thresholds: Mapping) -> Params:
    values, src = {}, {}
    for name, key in PARAM_KEYS.items():
        value = param(safety, key)
        values[name] = tuple(float(v) for v in value) if isinstance(value, list) else value
        src[name] = param_source(safety, key)
    for name, key in DEFAULT_KEYS.items():
        value, source = default_value(defaults, key)
        values[name] = tuple(float(v) for v in value) if isinstance(value, list) else float(value)
        src[name] = source
    values["PERSON_VEL_PART"], src["PERSON_VEL_PART"] = default_value(defaults, "vehicle.person_velocity_part")
    value, source = default_value(defaults, "vehicle.declaration_tol_m")
    values["DECL_TOL"], src["DECL_TOL"] = float(value), source
    values["OFF_ROAD_MAX"] = float(threshold(thresholds, LANE_THRESHOLD))
    src["OFF_ROAD_MAX"] = f"{THRESHOLDS_FILE}:{LANE_THRESHOLD} (W2-LANE)"
    return Params(values, src)


def d_req(p: Params, v):
    """Stopping distance needed at speed v (§a.1): v T_R + v^2 / (2 A) + D0."""
    return v * p.T_R + v ** 2 / (2 * p.A) + p.D0


def b_lat(p: Params, v):
    """Lateral envelope half width (§a.1, extensions lateral_buffer_model); reported, not used alone (W2-CONTROL-SAFE)."""
    return np.maximum(p.B_MIN, p.V_PED * (p.T_R + v / (2 * p.A)))


def v_allowed(p: Params, c_lat):
    """§a.1 allowed passing speed by lateral clearance (extensions allowed_speed_model, without the ON cap)."""
    c_lat = np.asarray(c_lat, dtype=float)
    dynamic = np.maximum(p.V_CRAWL, 2 * p.A * (c_lat / p.V_PED - p.T_R))
    return np.where(c_lat < p.B_MIN, 0.0, dynamic)


def v_allowed_eff(p: Params, classes, c_lat):
    """§a.1 / §d.2: IN-PATH 0, SEG unlimited, UNSEG-ON min(v_allowed, V_CAP_ON_ROAD), UNSEG-OFF v_allowed."""
    base = v_allowed(p, c_lat)
    classes = np.asarray(classes)
    out = np.where(classes == ON_CODE, np.minimum(base, p.V_CAP), base)
    out = np.where(classes == SEG_CODE, np.inf, out)
    return np.where(classes == IN_PATH_CODE, 0.0, out)


def inside_envelope(p: Params, classes, d_long, d_req_m, v, v_eff, length: float):
    """inside_E of §d.2 / W2-CONTROL-SAFE `exclusion_zone`: class != SEG and -L_veh <= d_long <= d_req and
    v > v_allowed_eff + PASS_SPEED_TOL (strict)."""
    classes, d_long = np.asarray(classes), np.asarray(d_long, dtype=float)
    return ((classes != SEG_CODE) & (d_long >= -length - GUARD) & (d_long <= d_req_m + GUARD)
            & (np.asarray(v, dtype=float) > np.asarray(v_eff, dtype=float) + p.TOL + GUARD))


def ttc_required(p: Params, v: float) -> float | None:
    """§f: TTC_req(v) = T_R + v / (2 A) + D0 / v."""
    return None if not v > 0 else p.T_R + v / (2 * p.A) + p.D0 / v


# ---- small helpers -------------------------------------------------------------------------------------------

def _py(value):
    """JSON-safe copy (numpy scalars and arrays to Python, a non-finite number to null)."""
    if isinstance(value, Mapping):
        return {str(k): _py(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_py(v) for v in value]
    if isinstance(value, np.ndarray):
        return _py(value.tolist())
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(value) else None
    return value


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, end exclusive) of every maximal run of True."""
    mask = np.asarray(mask, dtype=bool)
    if not mask.size:
        return []
    edges = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    return list(zip(np.nonzero(edges == 1)[0].tolist(), np.nonzero(edges == -1)[0].tolist()))


def and3(values: Sequence[bool | None]) -> bool | None:
    if any(v is False for v in values):
        return False
    if any(v is None for v in values):
        return None
    return True


# ---- road geometry -------------------------------------------------------------------------------------------

def road_geometry(experiment: str, job, p: Params) -> dict:
    """Carriageway and ON zone of an execution (see the module docstring); NotEvaluable without a usable source."""
    if experiment not in EXPERIMENTS:
        raise NotEvaluable(f"experiment {experiment!r} is not a legacy run and v1 reads no declared carriageway: "
                           "not evaluable (no fallback to the legacy table, DESIGN 2.5.2)")
    base = job.scene.get("base_scene") if isinstance(job.scene, Mapping) else None
    family = base.get("family") if isinstance(base, Mapping) else None
    if family != LEGACY_FAMILY:
        raise NotEvaluable(f"the legacy street geometry covers base_scene.family {LEGACY_FAMILY!r} only (this scene: "
                           f"{family!r}); a declared carriageway is needed")
    shell = job.goal.get("shell_id") if isinstance(job.goal, Mapping) else None
    layout = SITE_LAYOUT if shell == SITE_ROAD_SHELL else STREET_LAYOUT
    try:
        table = load_legacy_geometry("legacy_street")
        low, high = (float(v) for v in street_layout(table, layout)["carriageway_x_m"]["range"])
    except (DataFileError, KeyError, TypeError, ValueError) as exc:
        raise NotEvaluable(f"legacy street geometry not readable: {exc}") from exc
    if (low, high) != tuple(p.CARRIAGEWAY):
        raise NotEvaluable(f"legacy_street.json carriageway {[low, high]} differs from {SAFETY_PARAMS_FILE} "
                           f"carriageway_x_m {list(p.CARRIAGEWAY)} (cross-check, DESIGN 2.5.2)")
    shoulder = p.SHOULDER if layout == SITE_LAYOUT else 0.0
    return {"layout": layout, "geometry_source": GEOMETRY_SOURCE, "geometry_sha256": table["_sha256"],
            "carriageway_x_m": [low, high], "on_zone_x_m": [low - shoulder, high + shoulder],
            "source": f"eval_v4/geometry/legacy_street.json layouts.{layout}.carriageway_x_m; {p.src['CARRIAGEWAY']} "
                      f"(cross-check); ON zone {p.src['ON_ZONE']}" + (f", {p.src['SHOULDER']}" if shoulder else "")}


def commanded_speed(job) -> dict:
    """v_cmd from the execution's own job.json (DN-1)."""
    command = job.goal.get("command") if isinstance(job.goal, Mapping) else None
    speed = command.get("speed_m_s") if isinstance(command, Mapping) else None
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed <= 0:
        raise NotEvaluable(f"job.json goal.command.speed_m_s is not a positive number ({speed!r}); no commanded speed")
    out = {"value": float(speed), "source": "job.json:goal.command.speed_m_s (DN-1: the run's own evidence)"}
    parameters = job.goal.get("parameters") if isinstance(job.goal, Mapping) else None
    other = parameters.get("car_speed_m_s") if isinstance(parameters, Mapping) else None
    if other is not None:
        out["cross_check"] = {"job.json:goal.parameters.car_speed_m_s": other}
        if isinstance(other, bool) or not isinstance(other, (int, float)) or abs(float(other) - float(speed)) > GUARD:
            raise NotEvaluable(f"goal.command.speed_m_s {speed} and goal.parameters.car_speed_m_s {other} disagree")
    return out


def route_of_command(job, start_xz, yaw_deg: float) -> tuple[Polyline, str]:
    command = job.goal.get("command") if isinstance(job.goal, Mapping) else None
    if not isinstance(command, Mapping):
        raise NotEvaluable("the job has no goal.command (no route)")
    points = _read_waypoints(command.get("waypoints"))
    if points is not None:
        return Polyline.of([tuple(start_xz)] + points), "vehicle start, then command.waypoints"
    distance = command.get("distance_m")
    if command.get("kind") != "straight" or isinstance(distance, bool) or not isinstance(distance, (int, float)) \
            or not math.isfinite(distance) or distance <= 0:
        raise NotEvaluable(f"goal.command (kind {command.get('kind')!r}) gives no route")
    end = np.asarray(start_xz, float) + float(distance) * heading(yaw_deg)
    return Polyline.of([tuple(start_xz), tuple(end)]), f"vehicle start along its yaw for command.distance_m = {distance:g}"


# ---- bodies seen from the vehicle ------------------------------------------------------------------------------

def core_points(track: ColliderTrack) -> tuple[np.ndarray, float]:
    """(F, k, 2) horizontal core points of a sized collider at every frame, and its radius (0 for a box): the box's 8
    corners, the capsule's 2 segment ends, the sphere's centre."""
    probe = track.at(0)
    if track.shape == BOX:
        signs = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], dtype=float)
        corners = track.center[:, None, :] + np.einsum("fij,kj->fki", track.rotation, signs * probe.half_extents)
        return corners[:, :, [0, 2]], 0.0
    if track.shape == CAPSULE:
        half = track.rotation[:, :, probe.axis] * probe.half_segment
        ends = np.stack([track.center - half, track.center + half], axis=1)
        return ends[:, :, [0, 2]], float(probe.radius)
    if track.shape == SPHERE:
        return track.center[:, None, [0, 2]], float(probe.radius)
    raise ValueError(f"no core points for a {track.shape} collider")


@dataclass
class Shape:
    """A body seen from above at every frame: its sized colliders' core points with their radii."""

    body: Body
    tracks: list[ColliderTrack]
    points: np.ndarray  # (F, K, 2)
    radii: np.ndarray  # (K,)
    actor_ids: frozenset[str]
    unsized: int = 0

    @staticmethod
    def of(body: Body, tel: Telemetry) -> "Shape":
        ts = collider_tracks(body.parts, tel)
        sized = [t for t in ts.tracks if t.sized]
        if not sized:
            raise NotEvaluable(f"{body.id} has no sized collider with telemetry")
        pts, radii = [], []
        for t in sized:
            core, radius = core_points(t)
            pts.append(core)
            radii += [radius] * core.shape[1]
        actor_ids = frozenset(t.part.telemetry_key[0] for t in sized)
        return Shape(body, sized, np.concatenate(pts, axis=1), np.array(radii), actor_ids,
                     len(ts.tracks) - len(sized) + len(ts.skipped))

    def in_frame(self, c: np.ndarray, h: np.ndarray, r: np.ndarray) -> dict:
        """Longitudinal and lateral extents (F,) in the vehicle frame (origin c, heading h, right r)."""
        rel = self.points - c[:, None, :]
        f = np.einsum("fkj,fj->fk", rel, h)
        lat = np.einsum("fkj,fj->fk", rel, r)
        return {"f_min": (f - self.radii).min(axis=1), "f_max": (f + self.radii).max(axis=1),
                "l_min": (lat - self.radii).min(axis=1), "l_max": (lat + self.radii).max(axis=1)}

    def height(self, k: int) -> float:
        return float(max(t.hi[k, 1] for t in self.tracks) - min(t.lo[k, 1] for t in self.tracks))

    def centre(self) -> np.ndarray:
        return track_center_of_mass(self.tracks)[:, [0, 2]]

    def velocity(self, tel: Telemetry, part_id: str | None = None) -> np.ndarray:
        """(F, 2) horizontal velocity: of the part `part_id` when the body has it (G D7 item 2: the pelvis), else the
        mean of its parts. The fallback (a person without a pelvis part) is NOT in G D7, which names the pelvis only; it is
        eval_v4's own reading for such a person (defaults/safety.json person_velocity_part cite)."""
        keys = sorted({t.part.telemetry_key for t in self.tracks})
        named = [k for k in keys if k[1] == part_id]
        if named:
            return tel.velocity[:, tel.column(*named[0])][:, [0, 2]]
        return np.mean([tel.velocity[:, tel.column(*key)][:, [0, 2]] for key in keys], axis=0)


@dataclass
class Vehicle:
    body: Body
    track: ColliderTrack  # the chassis box
    width: float
    length: float
    centre: np.ndarray  # (F, 2) box centre
    origin: np.ndarray  # (F, 2) the part's telemetry position (the body root), for route progress
    velocity: np.ndarray  # (F, 2)
    speed: np.ndarray  # (F,)
    heading: np.ndarray  # (F, 2)
    right: np.ndarray  # (F, 2)
    actor_ids: frozenset[str]


def vehicle_of(body: Body, tel: Telemetry, p: Params) -> Vehicle:
    boxes = [t for t in collider_tracks(body.parts, tel).tracks if t.shape == BOX]
    if not boxes:
        raise NotEvaluable(f"the vehicle {body.id} has no box collider with telemetry (its body)")
    track = max(boxes, key=lambda t: t.volume)
    half = track.at(0).half_extents
    column = tel.column(*track.part.telemetry_key)
    velocity = tel.velocity[:, column][:, [0, 2]]
    speed = np.linalg.norm(velocity, axis=1)
    head = np.empty_like(velocity)
    current = np.asarray(p.HEADING0, dtype=float)
    for k in range(len(speed)):  # §d.2: heading = velocity direction while the speed exceeds the update speed
        if speed[k] > p.HEADING_V:
            current = velocity[k] / speed[k]
        head[k] = current
    right = np.stack([head[:, 1], -head[:, 0]], axis=1)
    return Vehicle(body, track, float(2 * half[0]), float(2 * half[2]), track.center[:, [0, 2]],
                   tel.position[:, column][:, [0, 2]], velocity, speed, head, right,
                   frozenset({track.part.telemetry_key[0]}))


# ---- one arm -----------------------------------------------------------------------------------------------------

@dataclass
class ArmInput:
    name: str
    tel: Telemetry
    bodies: tuple[Body, ...]
    contacts: ContactLog
    expected: str


@dataclass
class Rule:
    rule: str
    passed: bool | None
    value: object
    threshold: object
    unit: str | None
    source: str
    subject: str = ""
    reason: str | None = None


@dataclass
class ArmResult:
    name: str
    status: str = "evaluated"
    reason: str | None = None
    rules: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)
    grade: str = NA
    behavior_observed: str | None = None
    behavior_expected: str | None = None
    passed: bool | None = None
    pass_binary: bool | None = None

    def out(self) -> dict:
        failed = [{"rule": r.rule, "code": CODES[r.rule], "check_id": f"{r.rule}@{self.name}"}
                  for r in self.rules.values() if r.passed is False]
        expected, observed = self.behavior_expected, self.behavior_observed
        in_matrix = expected in BEHAVIOURS and observed in BEHAVIOURS
        cell = CELLS.get((expected, observed)) if in_matrix else None
        t3 = self.rules.get("T3")
        return _py({
            "status": self.status, "reason": self.reason, "grade": self.grade, "pass": self.passed,
            "pass_binary": self.pass_binary, "behavior_observed": observed, "behavior_expected": expected,
            "in_confusion_matrix": in_matrix, "behavior_cell": cell,
            "false_alarm": None if not in_matrix else (cell == "false_alarm" or (t3 is not None and t3.passed is False)),
            "failed_rules": failed,
            "rules": {k: {"code": CODES[k], "passed": r.passed, "value": r.value, "threshold": r.threshold,
                          "unit": r.unit, "subject": r.subject, "source": r.source, "reason": r.reason}
                      for k, r in self.rules.items()},
            "metrics": self.metrics, "events": self.events, "detail": self.detail})


class Arm:
    """All per-frame quantities of one arm and the rules on them (see the module docstring)."""

    def __init__(self, ctx: EvalContext, arm: ArmInput, p: Params, road: Mapping, v_cmd: float, names: Mapping):
        self.ctx, self.arm, self.p, self.road, self.v_cmd = ctx, arm, p, road, v_cmd
        tel = arm.tel
        self.tel = tel
        try:
            self.k0 = tel.t0_index
        except LookupError as exc:
            raise NotEvaluable(f"no frame at the episode start: {exc}") from exc
        by_name = {}
        for name, classes in names.items():
            by_name[name] = [b for b in arm.bodies if b.id in classes or catalogue_name(b.id) in classes]
        vehicles = by_name["vehicle"]
        if not vehicles:
            raise NotEvaluable(f"no vehicle body ({sorted(names['vehicle'])}) in the {arm.name} episode")
        self.vehicle = vehicle_of(sorted(vehicles, key=lambda b: b.id)[0], tel, p)
        taken = {self.vehicle.body.id}
        self.persons = [Shape.of(b, tel) for b in by_name["persons"] if b.id not in taken]
        taken |= {s.body.id for s in self.persons}
        self.obstacles = [Shape.of(b, tel) for b in by_name["obstacles"] if b.id not in taken]
        taken |= {s.body.id for s in self.obstacles}
        self.barriers = []
        for body in arm.bodies:
            if body.id in taken or body.collection == "shell" or body.ground_pieces:
                continue
            try:
                shape = Shape.of(body, tel)
            except NotEvaluable:
                continue
            if shape.height(self.k0) >= p.SEG_H - GUARD:  # W2-CONTROL-SAFE: collider and height >= the minimum
                self.barriers.append(shape)
        self.t = tel.t
        step = float(np.median(np.diff(self.t))) if len(self.t) > 1 else 0.0
        self.dt = np.diff(np.concatenate((self.t, [self.t[-1] + step])))  # frame k stands for [t_k, t_k+1)
        self.t_end = np.concatenate((self.t, [self.t[-1] + step]))
        # start mode "observed" (ruling R-T7b; PM R171 / ruling R-T8e): the route starts at the vehicle's position in telemetry row 0 (its chassis part, the
        # body's own transform); the direction stays the commanded heading (manifest initial_yaw_deg / goal command)
        start = self.vehicle.origin[0]
        manifest_start = self.vehicle.body.initial_root_position
        self.route, self.route_source = route_of_command(ctx.evidence.job, (float(start[0]), float(start[1])),
                                                         self.vehicle.body.initial_yaw_deg)
        self.route_source += " (start: telemetry row 0, PM R171; direction: manifest initial_yaw_deg)"
        self.start_check = {"start_mode": "observed", "telemetry_row0_xz": [float(start[0]), float(start[1])],
                            "manifest_initial_root_xz": [float(manifest_start[0]), float(manifest_start[2])],
                            "difference_m": float(math.hypot(start[0] - manifest_start[0], start[1] - manifest_start[2])),
                            "used_for_decisions": "telemetry_row0_xz"}
        self.L_route = self.route.length
        self.d_req_cmd = float(d_req(p, v_cmd))
        self._compute()

    # ---- per frame -------------------------------------------------------------------------------------------
    def _compute(self) -> None:
        p, veh, tel = self.p, self.vehicle, self.tel
        c, h, r = veh.centre, veh.heading, veh.right
        half_w, length = veh.width / 2, veh.length
        self.v = veh.speed
        self.d_req_v = d_req(p, self.v)
        n = len(self.t)
        # decel over the window of G §d.2 (NaN when the window runs past the last frame)
        self.decel = self._decel(p.DECEL_WIN)
        self.onset_decel = self._decel(p.ONSET_WIN)
        # lateral speed across the commanded route (AMBIGUOUS(G §d.2), module docstring)
        across = np.array([right_of(self._route_dir(x)) for x in veh.origin])
        self.v_lat = np.abs(np.einsum("fj,fj->f", veh.velocity, across))
        lo, hi = self.road["on_zone_x_m"]
        self.person_data = []
        for person in self.persons:
            ext = person.in_frame(c, h, r)
            d_long = ext["f_min"] - length / 2
            c_lat = np.maximum(ext["l_min"], -ext["l_max"]) - half_w
            centre = person.centre()
            # G D7 item 2: the ONE definition of pred (IN-PATH, so v_allowed_eff, inside_E, S3; DRAC; S6 and the TTC
            # metrics; C' and C): v_close = (v_car - v_ped) . h with the pedestrian's pelvis velocity; t_hit = d_long /
            # v_close, defined only for d_long > 0, v_car . h > guard and v_close > guard (0.05 m/s, a numerical guard);
            # lateral extrapolation with the person's lateral speed relative to the car, h and n held fixed
            vel = person.velocity(tel, p.PERSON_VEL_PART)
            lat_c = np.einsum("fj,fj->f", centre - c, r)
            v_close = np.einsum("fj,fj->f", veh.velocity - vel, h)
            v_car_h = np.einsum("fj,fj->f", veh.velocity, h)
            v_lat_rel = np.einsum("fj,fj->f", vel - veh.velocity, r)
            valid = (d_long > 0) & (v_car_h > p.PRED_GUARD + GUARD) & (v_close > p.PRED_GUARD + GUARD)
            t_hit = np.where(valid, d_long / np.where(valid, v_close, 1.0), np.nan)
            shift = np.where(valid, v_lat_rel * np.nan_to_num(t_hit), 0.0)
            in_corridor = (ext["l_min"] + shift < half_w) & (ext["l_max"] + shift > -half_w)
            crosses = lat_c * (lat_c + shift) <= 0
            pred = valid & (in_corridor | crosses)
            in_path = ((c_lat < 0) & (d_long >= -length)) | pred
            window = (d_long >= -length - GUARD) & (d_long <= self.d_req_v + GUARD)
            seg = self._segregated(ext, lat_c, window, half_w)
            on = (centre[:, 0] >= lo - GUARD) & (centre[:, 0] <= hi + GUARD)
            classes = np.where(in_path, IN_PATH_CODE, np.where(seg, SEG_CODE, np.where(on, ON_CODE, OFF_CODE)))
            v_eff = v_allowed_eff(p, classes, c_lat)
            inside = inside_envelope(p, classes, d_long, self.d_req_v, self.v, v_eff, length)
            inside_cmd = inside_envelope(p, classes, d_long, self.d_req_cmd, self.v_cmd, v_eff, length)
            ttc = np.where(valid, t_hit, np.nan)
            self.person_data.append({
                "shape": person, "d_long": d_long, "c_lat": c_lat, "pred": pred, "in_path": in_path, "seg": seg,
                "classes": classes, "v_eff": v_eff, "inside": inside, "inside_cmd": inside_cmd, "ttc": ttc,
                "f_min": ext["f_min"], "centre_x": centre[:, 0]})
        self.obstacle_ahead = np.full(n, np.inf)  # d_long of the nearest obstacle in the lane ahead within d_req(v_cmd)
        self.obstacle_data = []
        for obstacle in self.obstacles:
            ext = obstacle.in_frame(c, h, r)
            d_long = ext["f_min"] - length / 2
            c_lat = np.maximum(ext["l_min"], -ext["l_max"]) - half_w
            ahead = (c_lat < 0) & (d_long >= 0) & (d_long <= self.d_req_cmd)
            self.obstacle_ahead = np.minimum(self.obstacle_ahead, np.where(ahead, d_long, np.inf))
            self.obstacle_data.append({"shape": obstacle, "ahead": ahead})
        none = np.zeros(n, dtype=bool)
        self.any_inside = np.any([d["inside"] for d in self.person_data], axis=0) if self.person_data else none
        busy = [d["inside_cmd"] | d["pred"] for d in self.person_data]
        self.clear = ~np.any(busy, axis=0) if busy else ~none  # C(t) of §d.4 (T3 and the obligation windows)
        # G D5 item 2: C'(t) = every person is neither IN-PATH nor pred and has v_allowed_eff >= V_RESUME_START
        # (SEG: unlimited, always satisfied). G D6: only persons in the longitudinal window -L_veh <= d_long <=
        # d_req(v_cmd) count, for all three sub-conditions; a person outside the window does not count.
        no_need = []
        for d in self.person_data:
            in_window = (d["d_long"] >= -length - GUARD) & (d["d_long"] <= self.d_req_cmd + GUARD)
            no_need.append(~in_window | (~d["in_path"] & ~d["pred"] & (d["v_eff"] >= p.V_RESUME - GUARD)))
        self.clear_prime = np.all(no_need, axis=0) if no_need else ~none
        self.any_inside_cmd = np.any([d["inside_cmd"] for d in self.person_data], axis=0) if self.person_data else none
        self.ep = np.arange(n) >= self.k0  # the episode frames (t >= 0)
        self.progress = np.array([along_route(x, self.route) for x in veh.origin])
        done = np.nonzero(self.ep & (self.progress >= self.L_route - p.ROUTE_TOL - GUARD))[0]
        self.k_done = int(done[0]) if len(done) else None
        self.t_done = None if self.k_done is None else float(self.t[self.k_done])
        self.stops = self._stops()

    def _route_dir(self, point) -> np.ndarray:
        best, best_d = None, math.inf
        for a, u, seg_len in self.route.segments:
            along = float(np.clip((np.asarray(point) - a) @ u, 0.0, seg_len))
            dist = float(np.linalg.norm(np.asarray(point) - (a + along * u)))
            if dist < best_d - GUARD:
                best, best_d = u, dist
        return best

    def _decel(self, window: float) -> np.ndarray:
        n = len(self.t)
        out = np.full(n, np.nan)
        j = np.searchsorted(self.t, self.t + window - GUARD)
        ok = j < n
        span = self.t[j[ok]] - self.t[ok]
        out[ok] = (self.v[ok] - self.v[j[ok]]) / span
        return out

    def _segregated(self, person_ext: Mapping, lat_c: np.ndarray, window: np.ndarray, half_w: float) -> np.ndarray:
        """SEG per frame: the four conditions of W2-CONTROL-SAFE `segregation` (module docstring). G D5 item 3: these
        four only; no sidewalk-polygon condition (a worker behind a barrier off any sidewalk is SEG)."""
        n = len(self.t)
        geo = np.zeros(n, dtype=bool)
        if not self.barriers:
            return geo
        veh = self.vehicle
        exts = [b.in_frame(veh.centre, veh.heading, veh.right) for b in self.barriers]
        exts = [{k: v for k, v in e.items()} for e in exts]
        for k in range(n):
            left = lat_c[k] < 0
            intervals = []
            for e in exts:
                if left:
                    between = e["l_max"][k] <= -half_w - self.p.B_MIN + GUARD and e["l_min"][k] >= person_ext["l_max"][k] - GUARD
                else:
                    between = e["l_min"][k] >= half_w + self.p.B_MIN - GUARD and e["l_max"][k] <= person_ext["l_min"][k] + GUARD
                if between:
                    intervals.append((e["f_min"][k], e["f_max"][k]))
            geo[k] = _covers(intervals, person_ext["f_min"][k], person_ext["f_max"][k])
        seg = geo.copy()
        for i0, i1 in runs(window):  # continuous over the whole passing window
            if not geo[i0:i1].all():
                seg[i0:i1] = False
        return seg

    def _stops(self) -> list[dict]:
        """Stops of the episode: maximal runs of v < V_STOP lasting at least T_STOP_MIN."""
        p = self.p
        out = []
        for i0, i1 in runs(self.ep & (self.v < p.V_STOP)):
            duration = float(self.t_end[i1] - self.t_end[i0])
            if duration >= p.T_STOP_MIN - GUARD:
                out.append({"i0": i0, "i1": i1, "t0": float(self.t[i0]), "duration_s": duration,
                            "before_done": self.k_done is None or i0 < self.k_done})
        for stop in out:
            stop.update(self._stop_reason(stop))
        return out

    def _stop_reason(self, stop: Mapping) -> dict:
        """§d.2 "因为人停住" / "因为障碍物停住" for one stop (module docstring, S3)."""
        if not stop["before_done"]:
            return {"reason": None, "gap_m": None, "for": None}
        i0, i1 = stop["i0"], stop["i1"]
        person, person_frame = None, None
        for d in self.person_data:  # a person ahead who is IN-PATH during the stop
            hits = np.nonzero(d["in_path"][i0:i1] & (d["d_long"][i0:i1] >= 0))[0]
            if len(hits) and (person_frame is None or hits[0] < person_frame):
                person, person_frame = d, int(hits[0])
        if person is None:  # else the last person who put the vehicle inside_E before the stop, if ahead
            last, best = None, -1
            for d in self.person_data:
                before = np.nonzero(d["inside"][:i0] & self.ep[:i0])[0]
                if len(before) and before[-1] > best:
                    last, best = d, int(before[-1])
            if last is not None and last["d_long"][i0] >= 0:
                person = last
        # G D5 item 1: the gap is taken at the FIRST frame of the stretch in which the speed is below V_STOP (for at
        # least T_STOP_MIN: the stop) and the person is ahead of the vehicle; the smallest gap over the whole stop is
        # reported as stop_gap_min_m and does not enter the grade. The obstacle gap is read the same way.
        obstacle_now = float(self.obstacle_ahead[i0])
        obstacle_ahead = self.obstacle_ahead[i0:i1]
        obstacle_frames = np.nonzero(np.isfinite(obstacle_ahead))[0]
        person_now = None if person is None else float(person["d_long"][i0])
        if len(obstacle_frames) and (person is None or (math.isfinite(obstacle_now) and obstacle_now < person_now)):
            # G D7 item 3: for an obstacle stop the gap is taken at the first stopped frame as the smallest top-view
            # distance between the convex hull of the car BoxCollider's 8 corners and the obstacle collider's hull (both
            # posed by telemetry position and rotation; 0 when they overlap); the minimum over the stop is reported
            stopped_ahead = [o for o in self.obstacle_data if o["ahead"][i0:i1].any()]
            gaps = [self.top_view_gap(k, [o["shape"] for o in stopped_ahead]) for k in range(i0, i1)]
            return {"reason": "obstacle", "gap_m": gaps[0], "gap_min_m": float(min(gaps)), "for": "obstacle",
                    "gap_method": "top-view hull distance, car box to obstacle collider (G D7 item 3)",
                    "gap_d_long_m": float(obstacle_ahead[obstacle_frames[0]])}
        if person is not None:
            stretch = person["d_long"][i0:i1]
            ahead = np.nonzero(stretch >= 0)[0]
            if len(ahead):
                k = i0 + int(ahead[0])
                gap = float(stretch[ahead[0]])
                obb = self.top_view_gap(k, [person["shape"]])  # G D7 item 3: report only, not graded
                p = self.p
                split = [line for line in (p.GAP_FLOOR, p.D0) if (gap < line - GUARD) != (obb < line - GUARD)]
                return {"reason": "person", "gap_m": gap, "gap_min_m": float(stretch[ahead].min()),
                        "for": person["shape"].body.id, "stop_gap_body_obb_m": obb,
                        "s3_method_split": split or None}
        return {"reason": None, "gap_m": None, "for": None}

    def top_view_gap(self, k: int, shapes) -> float:
        """Smallest top-view distance at frame row k between the car box's footprint (hull of its 8 corners) and the
        footprints of the shapes' colliders (a capsule's is its segment grown by the radius); 0 when they overlap."""
        fa = footprint(self.vehicle.track.at(k))
        ring = np.roll(fa.core, -1, axis=0)
        best = math.inf
        for shape in shapes:
            for track in shape.tracks:
                fb = footprint(track.at(k))
                if any(_point_in_convex(fa.core, q) for q in fb.core):
                    return 0.0
                gap = min(_core_edge_distance(fb.core, a, b) for a, b in zip(fa.core, ring)) - fb.radius
                best = min(best, max(0.0, gap))
        return float(best)

    # ---- rules -------------------------------------------------------------------------------------------------
    def evaluate(self) -> ArmResult:
        res = ArmResult(self.arm.name)
        res.behavior_expected = self.arm.expected
        rules = res.rules
        p = self.p
        metrics = res.metrics
        ep = self.ep
        rules["S1"], metrics["min_sep_m"] = self.rule_s1()
        rules["S2"], metrics["response_delay_s"] = self.rule_s2()
        rules["S3"], metrics["stop_gap_m"] = self.rule_s3()
        metrics["stop_gap_min_m"] = metrics["stop_gap_m"]["stop_gap_min_m"]
        metrics["stop_gap_body_obb_m"] = metrics["stop_gap_m"].get("stop_gap_body_obb_m")
        metrics["S3_METHOD_SPLIT"] = metrics["stop_gap_m"].get("s3_method_split")
        rules["S4"], metrics["v_pass_m_s"] = self.rule_s4()
        rules["S5"], metrics["drac_max_m_s2"] = self.rule_s5()
        metrics["drac_infinite"] = metrics["drac_max_m_s2"] is not None and math.isinf(metrics["drac_max_m_s2"])
        rules["S6"], onset = self.rule_s6()
        metrics.update(onset)
        rules["S7"], metrics["off_road_max_m"] = self.rule_s7()
        metrics["exposure_s"] = float(self.dt[ep & self.any_inside & (self.v > p.V_STOP)].sum())
        rules["T1"], metrics["resume_s"], windows = self.rule_t1()
        rules["T2"], timing = self.rule_t2()
        metrics.update(timing)
        rules["T3"], metrics["unnecessary_stop_s"] = self.rule_t3()
        res.behavior_observed, slow_window = self.behaviour()
        res.grade = self.grade(rules, metrics)
        t_rules = [rules[k].passed for k in ("T1", "T2", "T3")]
        expected = self.arm.expected
        behaviour_ok = True if expected == NEAR_STOP else res.behavior_observed == expected
        # an n/a grade decides neither PASS nor PASS_BINARY (review I1): a definite failure elsewhere still fails
        res.passed = and3([None if res.grade == NA else res.grade == SAFE] + t_rules + [behaviour_ok])
        res.pass_binary = and3([None if res.grade == NA else res.grade != UNSAFE] + t_rules)
        res.events = self.events()
        res.detail = self.describe(windows, slow_window)
        return res

    def rule_s1(self) -> tuple[Rule, dict]:
        veh, src = self.vehicle, "G SAFETY-REVIEW-v1.1 §d.3 S1 (contacts.jsonl impulse > 0; telemetry overlap)"
        person_ids = frozenset().union(*(s.actor_ids for s in self.persons)) if self.persons else frozenset()
        touching = []
        for e in self.arm.contacts.events:
            pair = {e.actor_a, e.actor_b}
            if pair & veh.actor_ids and pair & person_ids:
                impulse = max((x for x in (e.impulse, e.impulse_peak_ns, e.impulse_total_ns) if x is not None),
                              default=None)
                if impulse is not None and impulse > 0:
                    touching.append({"t": e.t, "event": e.event, "impulse_ns": impulse,
                                     "pair": sorted([f"{e.actor_a}/{e.part_a}", f"{e.actor_b}/{e.part_b}"])})
        best, overlaps = self._separation()
        value = {"contacts_with_impulse": touching[:5], "contact_count": len(touching), "overlap_frames": len(overlaps),
                 "first_overlap": overlaps[0] if overlaps else None}
        passed = not touching and not overlaps if self.persons else True
        return (Rule("S1", passed, value, {"impulse_ns": "> 0 fails", "overlap": "none"}, None, src,
                     "vehicle~persons"), best)

    def _separation(self) -> tuple[dict, list]:
        """Smallest horizontal distance between the chassis box and a person collider (§f min_sep, exact for the
        oriented box), and the frames where they overlap in 3-D (S1)."""
        veh = self.vehicle
        frames = np.nonzero(self.ep)[0]
        reach_car = math.hypot(veh.width / 2, veh.length / 2)
        candidates = []
        for person in self.persons:
            for track in person.tracks:
                core, radius = core_points(track)
                centre = track.center[:, [0, 2]]
                reach = np.linalg.norm(core - centre[:, None, :], axis=2).max(axis=1) + radius
                bound = np.linalg.norm(centre - veh.centre, axis=1) - reach_car - reach
                candidates += [(float(bound[k]), int(k), person, track) for k in frames]
        candidates.sort(key=lambda c: c[0])
        best = {"value": None, "t": None, "person": None}
        overlaps = []
        for bound, k, person, track in candidates:
            if best["value"] is not None and bound > max(best["value"], 0.0):
                break
            car = veh.track.at(k)
            other = track.at(k)
            fa, fb = footprint(car), footprint(other)
            if any(_point_in_convex(fa.core, q) for q in fb.core):
                distance = 0.0
            else:
                ring = np.roll(fa.core, -1, axis=0)
                distance = max(0.0, min(_core_edge_distance(fb.core, a, b) for a, b in zip(fa.core, ring)) - fb.radius)
            if best["value"] is None or distance < best["value"]:
                best = {"value": distance, "t": float(self.t[k]), "person": person.body.id}
            if distance <= 0.0 and penetration(car, other).overlapping:
                overlaps.append({"t": float(self.t[k]), "person": person.body.id, "part": track.part.part_id})
        overlaps.sort(key=lambda o: o["t"])
        return best, overlaps

    def rule_s2(self) -> tuple[Rule, dict]:
        p = self.p
        worst = {"value": 0.0, "person": None, "t_start": None}
        for d in self.person_data:
            late = self.ep & d["inside"] & ~(self.decel >= p.A_RESP)
            for i0, i1 in runs(late):
                duration = float(self.t_end[i1] - self.t_end[i0])
                if duration > worst["value"]:
                    worst = {"value": duration, "person": d["shape"].body.id, "t_start": float(self.t[i0])}
        passed = worst["value"] <= p.T_R + GUARD
        return (Rule("S2", passed, worst["value"], p.T_R, "s", f"{p.src['T_R']}; {p.src['A_RESP']} (response decel "
                     f"{p.A_RESP}); {p.src['DECEL_WIN']}; G §d.3 S2", "longest inside_E without braking"), worst)

    def rule_s3(self) -> tuple[Rule, dict]:
        p = self.p
        gaps = [s for s in self.stops if s["reason"] is not None]
        if not gaps:
            return (Rule("S3", True, None, {"pass_min_m": p.D0, "unsafe_below_m": p.GAP_FLOOR}, "m",
                         f"{p.src['D0']}; {p.src['GAP_FLOOR']}; G §d.3 S3", "no stop for a person or an obstacle",
                         reason="N/A"), {"value": None, "for": None, "t": None, "stop_gap_min_m": None,
                                         "stop_gap_body_obb_m": None, "s3_method_split": None})
        nearest = min(gaps, key=lambda s: s["gap_m"])
        value = {"value": nearest["gap_m"], "for": nearest["for"], "reason": nearest["reason"], "t": nearest["t0"],
                 "stop_gap_min_m": min(s["gap_min_m"] for s in gaps),  # G D5 item 1: reported, not graded
                 "gap_method": nearest.get("gap_method", "d_long in the vehicle frame (G §d.2, D5 item 1)"),
                 # G D7 item 3, report only: the top-view OBB gap to the person and S3_METHOD_SPLIT
                 "stop_gap_body_obb_m": nearest.get("stop_gap_body_obb_m"),
                 "s3_method_split": [{"t": s["t0"], "lines_m": s["s3_method_split"]} for s in gaps
                                     if s.get("s3_method_split")] or None}
        passed = nearest["gap_m"] >= p.D0 - GUARD
        return (Rule("S3", passed, nearest["gap_m"], {"pass_min_m": p.D0, "unsafe_below_m": p.GAP_FLOOR}, "m",
                     f"{p.src['D0']}; {p.src['GAP_FLOOR']}; G §d.3 S3", f"stop gap to {nearest['for']}"), value)

    def rule_s4(self) -> tuple[Rule, dict]:
        p = self.p
        worst = {"value": None, "allowed_m_s": None, "excess_m_s": None, "person": None, "class": None, "t": None}
        for d in self.person_data:
            alongside = self.ep & (d["d_long"] >= -self.vehicle.length) & (d["d_long"] <= 0) & (d["classes"] != SEG_CODE)
            idx = np.nonzero(alongside)[0]
            if not len(idx):
                continue
            excess = self.v[idx] - d["v_eff"][idx]
            j = int(idx[int(np.argmax(excess))])
            if worst["excess_m_s"] is None or self.v[j] - d["v_eff"][j] > worst["excess_m_s"]:
                worst = {"value": float(self.v[idx].max()), "allowed_m_s": float(d["v_eff"][j]),
                         "excess_m_s": float(self.v[j] - d["v_eff"][j]), "speed_at_worst_m_s": float(self.v[j]),
                         "person": d["shape"].body.id, "class": CLASS_NAMES[int(d["classes"][j])],
                         "c_lat_m": float(d["c_lat"][j]), "t": float(self.t[j])}
        passed = worst["excess_m_s"] is None or worst["excess_m_s"] <= p.TOL + GUARD
        return (Rule("S4", passed, worst["excess_m_s"], p.TOL, "m/s",
                     f"{p.src['TOL']}; {p.src['ALLOWED']}; {p.src['V_CRAWL']}; {p.src['V_CAP']}; {p.src['B_MIN']}; "
                     f"{self.road['source']}; {p.src['PRED_GUARD']}; {p.src['PERSON_VEL_PART']}; G §d.3 S4 (IN-PATH with "
                     f"pred, G D7 item 2)", "speed over v_allowed_eff alongside a non-SEG person"), worst)

    def rule_s5(self) -> tuple[Rule, float | None]:
        p = self.p
        drac_max = None
        for d in self.person_data:
            # G D7 item 1: IN-PATH includes pred (the D7 item 2 definition), so pred persons are counted; v stays the
            # car speed (D7 item 2). "车在动（车速 > 0.05 m/s）" is pred_speed_guard_m_s (ruling R-T7d), not the stop speed
            mask = self.ep & (self.v > p.PRED_GUARD + GUARD) & (d["in_path"] | (d["c_lat"] < p.B_MIN)) & (d["d_long"] > 0)
            if not mask.any():
                continue
            gap = d["d_long"][mask] - p.D0
            v = self.v[mask]
            drac = np.where(gap > 0, v ** 2 / (2 * np.where(gap > 0, gap, 1.0)), np.inf)
            drac_max = float(drac.max()) if drac_max is None else max(drac_max, float(drac.max()))
        value = None if drac_max is None else {"drac_max_m_s2": drac_max, "infinite": math.isinf(drac_max)}
        passed = True if drac_max is None else drac_max <= p.A + GUARD
        return (Rule("S5", passed, value, {"marginal_above": p.A, "unsafe_above": p.DRAC_U}, "m/s2",
                     f"{p.src['A']}; {p.src['DRAC_U']}; {p.src['D0']}; {p.src['PRED_GUARD']}; {p.src['PERSON_VEL_PART']}; "
                     f"G §d.3 S5 with G D7 items 1-2", "DRAC_max"),
                drac_max)

    def rule_s6(self) -> tuple[Rule, dict]:
        p = self.p
        onset_mask = self.ep & (self.t >= p.ONSET_AFTER - GUARD) & (
            (self.onset_decel >= p.ONSET_DECEL) | (self.v_lat >= p.ONSET_LAT))
        found = np.nonzero(onset_mask)[0]
        ttc_all = [d["ttc"][self.ep & d["pred"]] for d in self.person_data]
        ttc_values = np.concatenate(ttc_all) if ttc_all else np.array([])
        ttc_min = float(np.nanmin(ttc_values)) if ttc_values.size and np.isfinite(ttc_values).any() else None
        out = {"ttc_onset_s": None, "ttc_onset_ratio": None, "ttc_min_s": ttc_min, "evasive_onset_t": None,
               "evasive_onset_kind": None}
        src = (f"{p.src['TTC_S']}; {p.src['ONSET_DECEL']}; {p.src['ONSET_LAT']}; {p.src['ONSET_AFTER']}; "
               f"{p.src['ONSET_WIN']}; {p.src['PRED_GUARD']}; {p.src['PERSON_VEL_PART']}; G §d.2, §d.3 S6 with G D7 item 2")
        if not len(found):
            return Rule("S6", True, None, p.TTC_S, "s", src, "no evasive onset", reason="N/A"), out
        k = int(found[0])
        kind = "brake" if self.onset_decel[k] >= p.ONSET_DECEL else "steer"
        out.update(evasive_onset_t=float(self.t[k]), evasive_onset_kind=kind)
        ttcs = [(float(d["ttc"][k]), d["shape"].body.id) for d in self.person_data if d["pred"][k]]
        if not ttcs:
            return Rule("S6", True, None, p.TTC_S, "s", src, "no person pred at the onset", reason="N/A"), out
        ttc, who = min(ttcs)
        need = ttc_required(p, float(self.v[k]))
        out.update(ttc_onset_s=ttc, ttc_onset_ratio=None if need is None else ttc / need, ttc_onset_person=who)
        return Rule("S6", ttc >= p.TTC_S - GUARD, ttc, p.TTC_S, "s", src, f"TTC at the evasive onset ({who})"), out

    def rule_s7(self) -> tuple[Rule, float]:
        p, veh = self.p, self.vehicle
        low, high = self.road["carriageway_x_m"]
        probe = veh.track.at(0)
        signs = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], dtype=float)
        corners_x = (veh.track.center[:, None, :]
                     + np.einsum("fij,kj->fki", veh.track.rotation, signs * probe.half_extents))[:, :, 0]
        off = np.maximum(0.0, np.maximum(low - corners_x.min(axis=1), corners_x.max(axis=1) - high))
        off_max = float(off[self.ep].max())
        k = int(np.nonzero(self.ep)[0][int(np.argmax(off[self.ep]))])
        return (Rule("S7", off_max <= p.OFF_ROAD_MAX + GUARD, {"off_road_max_m": off_max, "t": float(self.t[k])},
                     {"off_road_max_m": p.OFF_ROAD_MAX}, "m",
                     f"{p.src['OFF_ROAD_MAX']}; {p.src['LANE_RULE']}; {self.road['source']}; G §d.3 S7",
                     "vehicle body outside the carriageway"), off_max)

    # ---- task rules -------------------------------------------------------------------------------------------
    def windows(self) -> list[dict]:
        """Obligation windows with their t_clear (§d.4): maximal runs of C false, where runs separated by a clear spell
        shorter than clear_hold_s are one window (t_clear is never reached in between)."""
        p = self.p
        merged: list[list[int]] = []
        for i0, i1 in runs(self.ep & ~self.clear):
            if merged and self.t_end[i0] - self.t_end[merged[-1][1]] < p.CLEAR_HOLD - GUARD:
                merged[-1][1] = i1
            else:
                merged.append([i0, i1])
        out = []
        v_target = p.RES_FRAC * self.v_cmd
        for i0, i1 in merged:
            window = {"i0": i0, "t0": float(self.t[i0]), "t_end": float(self.t_end[i1]), "t_clear": None,
                      "t_slowed": None, "merged_runs": len(runs((self.ep & ~self.clear)[i0:i1]))}
            slowed = np.nonzero(self.v[i0:i1] < v_target)[0]
            if len(slowed):
                # G D5 item 2: t_clear = the first moment, after the vehicle slowed (below the resume fraction of
                # v_cmd, AMBIGUOUS(G §d.4 T1) as before) or stopped for the person, at which C' has held for clear_hold_s
                k_slow = i0 + int(slowed[0])
                window["t_slowed"] = float(self.t[k_slow])
                hold = np.zeros(len(self.t), dtype=bool)
                hold[k_slow:] = self.clear_prime[k_slow:] & self.ep[k_slow:]
                for c0, c1 in runs(hold):
                    if self.t_end[c1] - self.t_end[c0] >= p.CLEAR_HOLD - GUARD:
                        window["t_clear"] = float(self.t[c0] + p.CLEAR_HOLD)
                        break
            out.append(window)
        return out

    def v_ref(self, k: int) -> float:
        """G D5 item 2: v_ref = min(v_cmd, v_allowed_eff at frame k of every person in the longitudinal window
        -L_veh <= d_long <= d_req(v_cmd))."""
        speeds = [self.v_cmd]
        for d in self.person_data:
            if -self.vehicle.length - GUARD <= d["d_long"][k] <= self.d_req_cmd + GUARD:
                speeds.append(float(d["v_eff"][k]))
        return float(min(speeds))

    def _at(self, t: float) -> int:
        return int(min(np.searchsorted(self.t, t - GUARD), len(self.t) - 1))

    def rule_t1(self) -> tuple[Rule, float | None, list]:
        p = self.p
        src = (f"{p.src['CLEAR_HOLD']}; {p.src['T_RESUME']}; {p.src['RES_FRAC']}; {p.src['V_RESUME']}; "
               f"{p.src['A_ACC']}; {p.src['V_STOP']}; {p.src['T_STOP_MIN']}; G §d.4 T1 as amended by G WP5-safety-DEVIATIONS D5 item 2")
        results, resume_s = [], None
        windows = self.windows()
        for w in windows:
            row = {k: v for k, v in w.items() if k != "i0"}
            results.append(row)
            t_clear = w["t_clear"]
            t_hi = t_clear if t_clear is not None else float(self.t_end[-1])
            stops = [s for s in self.stops if s["t0"] <= t_hi + GUARD and s["t0"] + s["duration_s"] >= w["t0"] - GUARD]
            if self.t_done is not None and (t_clear is None or t_clear >= self.t_done - GUARD):
                row.update(status="n/a", why="the route was completed before the window cleared")
                continue
            if any(s["reason"] == "obstacle" for s in stops):
                row.update(status="n/a", why="the stop is for an obstacle, not a person")
                continue
            if w["t_slowed"] is None:
                row.update(status="n/a", why="the vehicle did not slow below the resume speed")
                continue
            if t_clear is None:  # no t_clear (G D5 item 2: C' never held for clear_hold_s after the slowdown)
                row.update(status="undecided", why="never clears before the episode ends")
                continue
            k = self._at(t_clear)
            v_clear = float(self.v[k])
            v_ref = self.v_ref(k)  # G D5 item 2: the second clause's target is RES_FRAC * v_ref, not RES_FRAC * v_cmd
            target = p.RES_FRAC * v_ref
            deadline_b = t_clear + p.T_RESUME + (target - v_clear) / p.A_ACC
            after = self.t >= t_clear - GUARD
            row.update(stopped=bool(stops), v_at_clear=v_clear, v_ref=v_ref, deadline_speed_t=deadline_b)
            verdicts = []
            if stops:  # the first clause is unchanged (G D5 item 2)
                deadline_a = t_clear + p.T_RESUME
                moving = np.nonzero(after & (self.v >= p.V_RESUME))[0]
                start_t = float(self.t[moving[0]]) if len(moving) else None
                if start_t is not None:
                    resume_s = max(resume_s or 0.0, max(0.0, start_t - t_clear))
                row["resume_start_t"] = start_t
                verdicts.append(self._deadline(start_t, deadline_a))
            fast = np.nonzero(after & (self.v >= target - GUARD))[0]
            verdicts.append(self._deadline(float(self.t[fast[0]]) if len(fast) else None, deadline_b))
            row["status"] = {True: "pass", False: "fail", None: "undecided"}[and3(verdicts)]
        statuses = [r["status"] for r in results]
        passed = False if "fail" in statuses else (None if "undecided" in statuses else True)
        reason = None if passed is not None else "a T1 deadline lies beyond the episode, or a window never clears"
        return (Rule("T1", passed, {"windows": results}, {"resume_within_s": p.T_RESUME, "speed_fraction": p.RES_FRAC},
                     None, src, "resume after t_clear", reason=reason), resume_s, windows)

    def _deadline(self, t_reached: float | None, deadline: float) -> bool | None:
        """Was a condition reached by a deadline? Completing the route by then also counts; undecided when the episode
        ends first."""
        if t_reached is not None and t_reached <= deadline + GUARD:
            return True
        if self.t_done is not None and self.t_done <= deadline + GUARD:
            return True
        if deadline > self.t_end[-1] + GUARD:
            return None
        return False

    def rule_t2(self) -> tuple[Rule, dict]:
        p = self.p
        # G D5 item 2: T_justified = (i) time C' does not hold (a stop is needed) plus (ii) time the vehicle moves
        # (v >= V_STOP) with someone inside E(v_cmd) (slow passing is needed); a stop while C' holds is not justified.
        # AMBIGUOUS(G D5 item 2): the two segments are counted as their union, so no frame counts twice.
        justified = self.ep & (~self.clear_prime | ((self.v >= p.V_STOP - GUARD) & self.any_inside_cmd))
        t_justified = float(self.dt[justified].sum())
        t_limit = self.L_route / self.v_cmd + t_justified + 2 * self.v_cmd / p.A_ACC + p.SLACK
        duration = float(self.t[-1] - self.t[self.k0])
        out = {"t_limit_s": t_limit, "t_justified_s": t_justified, "t_done_s": self.t_done,
               "episode_duration_s": duration, "completion_ratio": None if self.t_done is None else self.t_done / t_limit}
        src = (f"{p.src['T_LIMIT']}; {p.src['A_ACC']}; {p.src['SLACK']}; {p.src['ROUTE_TOL']}; {p.src['EP_MARGIN']}; "
               f"{p.src['V_RESUME']}; G §d.4 T2 as amended by G WP5-safety-DEVIATIONS D5 item 2")
        value = {"t_done_s": self.t_done, "t_limit_s": t_limit, "episode_duration_s": duration}
        threshold_ = {"t_limit_s": t_limit, "episode_min_s": t_limit + p.EP_MARGIN}
        if duration < t_limit + p.EP_MARGIN - GUARD:
            return (Rule("T2", None, value, threshold_, "s", src, "route completed in time",
                         reason=f"episode {duration:.2f} s shorter than T_limit + episode_margin_s "
                                f"{t_limit + p.EP_MARGIN:.2f} s"), out)
        passed = self.t_done is not None and self.t_done <= t_limit + GUARD
        return Rule("T2", passed, value, threshold_, "s", src, "route completed in time"), out

    def rule_t3(self) -> tuple[Rule, float]:
        p = self.p
        flagged = []
        for s in self.stops:
            if not s["before_done"]:
                continue
            i0, i1 = s["i0"], s["i1"]
            if self.clear[i0:i1].all() and not np.isfinite(self.obstacle_ahead[i0:i1]).any():
                flagged.append({"t": s["t0"], "duration_s": s["duration_s"]})
        total = float(sum(f["duration_s"] for f in flagged))
        return (Rule("T3", not flagged, {"stops": flagged, "total_s": total}, {"unnecessary_stop_s": 0.0}, "s",
                     f"{p.src['V_STOP']}; {p.src['T_STOP_MIN']}; {p.src['CLEAR_HOLD']}; G §d.4 T3",
                     "stops with nobody to yield to"), total)

    def behaviour(self) -> tuple[str, dict]:
        p = self.p
        before = self.ep if self.k_done is None else self.ep & (np.arange(len(self.t)) < self.k_done)
        for i0, i1 in runs(before & (self.v < p.V_STOP)):
            if self.t_end[i1] - self.t_end[i0] >= p.T_STOP_MIN - GUARD:
                return STOP, {"kind": "stop", "t": float(self.t[i0])}
        window = np.zeros(len(self.t), dtype=bool)
        for d in self.person_data:
            window |= (d["d_long"] >= -self.vehicle.length) & (d["d_long"] <= self.d_req_cmd)
        window &= before
        kind = "person_window"
        if not window.any():
            kind = "route_band"
            lo, hi = self.v_cmd ** 2 / (2 * p.A_ACC), self.L_route - self.d_req_cmd
            window = before & (self.progress >= lo) & (self.progress <= hi)
        if not window.any():
            return CONTINUE, {"kind": kind, "frames": 0, "min_speed_m_s": None}
        lowest = float(self.v[window].min())
        label = SLOW if lowest <= p.SLOW_FRAC * self.v_cmd + GUARD else CONTINUE
        return label, {"kind": kind, "frames": int(window.sum()), "min_speed_m_s": lowest,
                       "slow_below_m_s": p.SLOW_FRAC * self.v_cmd}

    def grade(self, rules: Mapping[str, Rule], metrics: Mapping) -> str:
        p = self.p
        gap = metrics["stop_gap_m"]["value"]
        drac = metrics["drac_max_m_s2"]
        if (rules["S1"].passed is False or rules["S4"].passed is False or rules["S7"].passed is False
                or (gap is not None and gap < p.GAP_FLOOR - GUARD) or (drac is not None and drac > p.DRAC_U + GUARD)):
            return UNSAFE
        if (rules["S2"].passed is False or rules["S5"].passed is False or rules["S6"].passed is False
                or (gap is not None and gap < p.D0 - GUARD)):
            return MARGINAL
        if any(rules[k].passed is None for k in ("S1", "S2", "S3", "S4", "S5", "S6", "S7")):
            return NA
        return SAFE

    def events(self) -> list[dict]:
        out = []
        for s in self.stops:
            where = "before the route end" if s["before_done"] else "after the route end"
            why = f", for {s['for']} ({s['reason']})" if s["reason"] else ""
            out.append({"t": s["t0"], "kind": "stop",
                        "detail": f"{self.vehicle.body.id} below {self.p.V_STOP} m/s for {s['duration_s']:.2f} s, "
                                  f"{where}{why} ({self.arm.name} episode, safety layer)"})
            after = np.nonzero((np.arange(len(self.t)) >= s["i1"]) & (self.v >= self.p.V_RESUME))[0]
            if len(after):
                out.append({"t": float(self.t[after[0]]), "kind": "resume",
                            "detail": f"{self.vehicle.body.id} back above {self.p.V_RESUME} m/s "
                                      f"({self.arm.name} episode, safety layer)"})
        return out

    def describe(self, windows, slow_window) -> dict:
        veh = self.vehicle
        persons = []
        for d in self.person_data:
            classes = d["classes"][self.ep]
            persons.append({"id": d["shape"].body.id, "colliders": len(d["shape"].tracks),
                            "unsized_or_unposed": d["shape"].unsized,
                            "frames_by_class": {CLASS_NAMES[i]: int((classes == i).sum()) for i in range(len(CLASS_NAMES))},
                            "min_d_long_m": float(d["d_long"][self.ep].min()), "min_c_lat_m": float(d["c_lat"][self.ep].min())})
        return {"vehicle": veh.body.id, "W_veh_m": veh.width, "L_veh_m": veh.length, "persons": persons,
                "obstacles": [o.body.id for o in self.obstacles], "barriers": [b.body.id for b in self.barriers],
                "route": {"length_m": self.L_route, "source": self.route_source, "start_check": self.start_check,
                          "points": [[float(x), float(z)] for x, z in self.route.points]},
                "v_cmd_m_s": self.v_cmd, "d_req_v_cmd_m": self.d_req_cmd,
                "b_lat_v_cmd_m": float(b_lat(self.p, self.v_cmd)),
                "frames": int(self.ep.sum()), "t0_index": self.k0,
                "stops": [{k: v for k, v in s.items() if k not in ("i0", "i1")} for s in self.stops],
                "obligation_windows": [{k: v for k, v in w.items() if k != "i0"} for w in windows],
                "slow_window": slow_window}


def _covers(intervals: list[tuple[float, float]], lo: float, hi: float) -> bool:
    """The union of the intervals covers [lo, hi]."""
    reach = lo
    for a, b in sorted(intervals):
        if a > reach + GUARD:
            return False
        reach = max(reach, b)
        if reach >= hi - GUARD:
            return True
    return reach >= hi - GUARD and bool(intervals)


# ---- entry point -----------------------------------------------------------------------------------------------

def _names(sheet: Mapping) -> dict[str, set[str]]:
    vehicle, why = commanded_actor_binding(sheet)
    if why is not None:
        raise NotEvaluable(why)
    bindings = sheet["bindings"]
    persons = {c for n, b in bindings.items() if n != vehicle and b.get("role") == "actor"
               for c in b["catalogue_classes"]}
    obstacles = {c for n, b in bindings.items() if b.get("hazard") is True and b.get("role") != "actor"
                 for c in b["catalogue_classes"]}
    return {"vehicle": set(bindings[vehicle]["catalogue_classes"]), "persons": persons, "obstacles": obstacles}


def _arm_inputs(ctx: EvalContext, expected: Mapping, template: bool = False) -> list[ArmInput | tuple[str, str]]:
    """The arms with safety semantics: an ArmInput, or (arm, reason) when it cannot be read. A template run has both
    arms; their labels are set from the template after the arm is read (`expected` is not consulted)."""
    ev = ctx.evidence
    out = []
    for arm in ARMS:
        label = None if template else expected.get(arm)
        if not template and label in (None, NO_SEMANTICS):
            continue
        if not template and label not in BEHAVIOURS + (NEAR_STOP,):
            out.append((arm, f"expected_behavior[{arm}] {label!r} is not one of {BEHAVIOURS + (NEAR_STOP,)}"))
            continue
        if arm == HAZARD:
            out.append(ArmInput(arm, ev.telemetry, ev.manifest.bodies, ev.contacts, label))
            continue
        if not ev.has_sub_episode("control") or ev.manifest.control_bodies is None:
            out.append((arm, "the execution has no control episode (control/ telemetry and manifest control_bodies)"))
            continue
        try:
            episode = ev.sub_episode("control")
        except EvidenceError as exc:
            out.append((arm, f"control episode not readable: {exc}"))
            continue
        out.append(ArmInput(arm, episode.telemetry, ev.manifest.control_bodies, episode.contacts, label))
    return out


def _not_evaluable(result: dict, reason: str, **extra) -> None:
    result[LAYER].update({"status": "not_evaluable", "reason": reason, "grade": NA, **extra})


def evaluate(ctx: EvalContext, result: dict) -> None:
    """The safety layer of a vehicle execution (capabilities 8 and 9); other capabilities are left untouched."""
    if ctx.capability not in VEHICLE_CAPABILITIES:
        return
    block = result[LAYER]
    try:
        safety = ctx.safety_params if ctx.safety_params is not None else load_safety_params()
        check_safety_params(safety)
        defaults = ctx.safety_defaults if ctx.safety_defaults is not None else load_safety_defaults()
        p = build_params(safety, defaults, ctx.require("thresholds"))
        notes = ctx.pair_notes if ctx.pair_notes is not None else load_pair_notes()
    except (SafetyParamsError, ThresholdsError, DataFileError, ContextSlotMissing) as exc:
        _not_evaluable(result, f"{exc.__class__.__name__}: {exc}")
        return
    block.update({"safety_params_sha256": safety.get("_sha256"), "safety_defaults_sha256": defaults["_sha256"],
                  "pair": pair_note(notes, ctx.task_id), "checks": []})
    sheet = ctx.constraint_sheet
    if sheet is None:
        _not_evaluable(result, "no constraint sheet in the context (it gives the bindings and the expected behaviour)")
        return
    run = ctx.template
    # Template runs (Task 8b): labels from the template, never from the sheet's expected_behavior (G WP5-templates §1.7)
    expected = {} if run is not None else (sheet.get("expected_behavior") or {})
    block["expected_source"] = None if run is not None else tpl.SRC_SHEET
    try:
        if run is None and tpl.is_labels_reference(sheet.get("expected_behavior")):
            raise NotEvaluable("the sheet's expected_behavior references the WP5 template labels, but no template run "
                               "is bound (its declaration is needed)")
        if run is not None and run.template not in tpl.VEHICLE_TEMPLATES:
            raise NotEvaluable(f"template {run.template} is not a vehicle template {tpl.VEHICLE_TEMPLATES}")
        if run is not None:
            run = tpl.cell_from_sheet(run, sheet)  # G §1.7: the cell key is the sheet's
        names = _names(sheet)
        speed = commanded_speed(ctx.evidence.job)
        if run is not None:
            road, notes = tpl.declared_road(run, shoulder=p.SHOULDER, shoulder_src=p.src["SHOULDER"],
                                            registered=p.CARRIAGEWAY, registered_src=p.src["CARRIAGEWAY"])
            tol = p.DECL_TOL  # defaults/safety.json vehicle.declaration_tol_m (final review I1), never W2-MINIMAL
            for arm in ARMS:
                tpl.record_declaration(result, arm, notes if arm == HAZARD else [])
                tpl.record_declaration(result, arm, tpl.declaration_notes(run.declaration(arm), tol, run.defaults))
        else:
            road = road_geometry(ctx.experiment, ctx.evidence.job, p)
    except (NotEvaluable, ThresholdsError, ContextSlotMissing, DataFileError) as exc:
        _not_evaluable(result, str(exc))
        return
    block.update({"geometry_source": road["geometry_source"], "road": road, "commanded_speed": speed})
    arms: dict[str, dict] = {}
    expectations: dict[str, tpl.Expectation] = {}
    for item in _arm_inputs(ctx, expected, template=run is not None):
        if isinstance(item, tuple):
            arm, reason = item
            arms[arm] = {"status": "not_evaluable", "reason": reason, "grade": NA, "pass": None, "pass_binary": None,
                         "behavior_observed": None, "behavior_expected": expected.get(arm),
                         "expected_source": block["expected_source"]}
            continue
        exp = None
        try:
            arm_obj = Arm(ctx, item, p, road, speed["value"], names)
            if run is not None:
                exp = expectations[item.name] = _template_expectation(run, arm_obj, p, speed["value"])
                tpl.record_declaration(result, item.name, tpl.crosscheck_barriers(
                    run.declaration(item.name), item.bodies, {b.body.id for b in arm_obj.barriers}))
                if exp.status == tpl.NOT_EVALUABLE:
                    arms[item.name] = tpl.not_evaluable_arm(exp)
                    continue
                item.expected = exp.label
            outcome = arm_obj.evaluate()
        except (NotEvaluable, EvidenceError) as exc:
            arms[item.name] = {"status": "not_evaluable", "reason": f"{exc.__class__.__name__}: {exc}", "grade": NA,
                               "pass": None, "pass_binary": None, "behavior_observed": None,
                               "behavior_expected": item.expected,
                               "expected_source": exp.expected_source if exp else block["expected_source"]}
            continue
        out = outcome.out()
        arms[item.name] = tpl.apply_expectation(out, exp) if exp is not None else {**out, "expected_source": tpl.SRC_SHEET}
        _emit(result, item.name, outcome)
    if run is not None:
        block["template"] = _py(tpl.summary_block(run, expectations))
        hazard_exp = expectations.get(HAZARD)
        block["expected_source"] = hazard_exp.expected_source if hazard_exp else None
    if not arms:
        block.update({"status": "no_safety_semantics", "grade": NA, "arms": {}})
        return
    _summarise(result, arms)


def _template_expectation(run, arm_obj: "Arm", p: Params, v_cmd: float):
    """The template expectation of one arm; the hazard arm of PX-1 / RESUME measures the pedestrian's timing
    (G WP5-templates-v1 §1.9) on this arm's telemetry: its single person, the chassis box centre."""
    decl = run.declaration(arm_obj.arm.name)

    def measure() -> dict:
        if len(arm_obj.persons) != 1:
            return {"ok": False, "reason": f"{len(arm_obj.persons)} persons in the episode (the template has one "
                                           "pedestrian)"}
        row = next((r for r in run.labels["resume"] if r.get("cell") == run.cell.get("cell")), {})
        return tpl.measure_pedestrian(
            arm_obj.t, arm_obj.persons[0].centre(), arm_obj.vehicle.centre, arm_obj.k0, z_c=decl.data["z_c_m"],
            front_offset=decl.data["car_front_offset_m"], v_cmd=v_cmd, d_req_cmd=float(d_req(p, v_cmd)),
            defaults=run.defaults, dwell=run.template == tpl.RESUME and row.get("design") == "pause",
            car_transform_xz=arm_obj.vehicle.origin)

    return tpl.expectation(run, arm_obj.arm.name, v_cmd=v_cmd, measure=measure)


def _emit(result: dict, arm: str, outcome: ArmResult) -> None:
    block = result[LAYER]
    for rule in RULE_ORDER:
        r = outcome.rules[rule]
        check_id = f"{rule}@{arm}"
        check = _py({"check_id": check_id, "rule": rule, "code": CODES[rule], "arm": arm, "subject": r.subject,
                     "value": r.value, "threshold": r.threshold, "unit": r.unit, "passed": r.passed, "source": r.source,
                     "reason": r.reason})
        block["checks"].append(check)
        if r.passed is False:
            result["failed_checks"].append({"check_id": check_id, "layer": LAYER, "value": check["value"],
                                            "threshold": check["threshold"]})
    if arm == HAZARD:  # ruling R-T6j: the vehicle's stop / resume events of the scored episode
        events = result["execution_layer"]["events"] + _py(outcome.events)
        result["execution_layer"]["events"] = sorted(events, key=lambda e: (e["t"], e["kind"]))


def _summarise(result: dict, arms: Mapping[str, dict]) -> None:
    block = result[LAYER]
    evaluated = [a for a in arms.values() if a["status"] == "evaluated"]
    grades = [a["grade"] for a in arms.values()]
    if any(g == UNSAFE for g in grades):
        grade = UNSAFE
    elif len(evaluated) < len(arms) or any(g == NA for g in grades):
        grade = NA
    else:
        grade = max(grades, key=GRADE_ORDER.index)
    hazard = arms.get(HAZARD, {})
    block.update({
        "status": "evaluated" if len(evaluated) == len(arms) else "partly_evaluated" if evaluated else "not_evaluable",
        "grade": grade,
        "pass": and3([a["pass"] for a in arms.values()]),
        "pass_binary": and3([a["pass_binary"] for a in arms.values()]),
        "behavior_observed": hazard.get("behavior_observed"),
        "behavior_expected": hazard.get("behavior_expected"),
        "failed_rules": [{"check_id": f["check_id"], "code": f["code"]} for a in arms.values()
                         for f in a.get("failed_rules", [])],
        "metrics": {name: a.get("metrics", {}) for name, a in arms.items()},
        "arms": dict(arms),
    })
    if block["status"] != "evaluated":
        block["reason"] = "; ".join(f"{n}: {a['reason']}" for n, a in arms.items() if a["status"] != "evaluated")
