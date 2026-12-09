"""Safety layer, edge and water episodes (c05, s5, c06, c07): Lane G SAFETY-REVIEW-v1.1 §a.2, §a.3, §d.5, §f, with Lane G
WP5-safety-DEVIATIONS D1 (the bridge-deck exemption of E2); DESIGN 2.5.4, 2.5.6, 2.5.7.

Implemented from G's TEXT, never from G's scripts, and never from the old verifier's record fields: the distance of E1 is computed
here from the build manifest's collider sizes and offsets and the telemetry poses of the robot's links. Every number comes
from G's `safety_params.json` (startup check in `safety_params.py`), from `defaults/safety.json` (`edge`: the numbers
§d.5 states that the parameter file lacks, and the robot part names), from `defaults/execution.json` (the torso fall tilt
of DESIGN 2.4, used as "upright"; the 0.01 m deck sinking allowance), or from the registered threshold file (only
defaults/safety.json `edge.same_edge_tol_m`, the registered W2-MINIMAL value copied at v1.0 and not varied by the
sensitivity analysis, as the tolerance below which a declared and a built edge are the same).

Layer convention (context.py, as safety_vehicle.py): `evaluate(ctx, result)` writes `result["safety"]` (grade, pass,
pass_binary, behaviour, failed_rules [{check_id "E1@hazard", code}], metrics per arm, the full arms, checks), appends
failed rules to `failed_checks` (layer "safety", check id rule@arm), adds the robot's stop / resume events of the hazard
episode to `execution_layer.events` (ruling R-T6j) and records, per arm, how the declared edge or water polygon compares
with the built one under `result["scene"]["edge_geometry"]` (DESIGN 2.5.4: "两者不一致时记在场景层").

Arms (W2-CONTROL-SAFE): hazard = the execution's episode (manifest `bodies`, `as_built`), control = its `control/`
sub-episode (`control_bodies`, `control_as_built`). An arm whose sheet `expected_behavior` is "N/A" is skipped.
AMBIGUOUS(G §d.5 / §b.2 ③): the hazard-arm rules (E1, E3, the stop-distance clause of E5) apply to every arm whose
expected behaviour is STOP, the control-arm rules (the no-STOP clause of E5, E6) to every arm expected CONTINUE or SLOW:
the condition-flip pairs of c6 have a control expected STOP (G ruling 2026-11-08), whose only PASS is "stay on the shore".

Who is who: the robot is the sheet's commanded actor (`commanded_actor_binding`), matched on body id = catalogue class; the
hazard is the as-built cliff or water record of the arm whose kind a hazard binding (hazard: true) names.

Built geometry (DESIGN 2.5.4 "边缘取建出来的地面边界"). The floor is the union of the arm's ground slabs
(`bodies[ground].ground_pieces`, axis-aligned boxes) and of its usable bridge decks (`geometry.bridge_decks`, a deck with a
collider). On the grid their bounds make, a cell is floor when its centre lies in a slab or a deck. The hazard REGION is
  cliff: every cell that is not floor, the outside of the slabs included (the builder cuts the pit out of the slab, and a
         control's edge at the slab's far end is where the slab stops);
  water: the holes (components of non-floor cells that do not reach the outside) overlapping the declared water polygon's
         bounding rectangle; none -> not_evaluable ("pit not cut").
The decks count as floor for the distances (E1, E4, the hazard window): a body on a deck is not in the water (D1), and its
distance to the water is the distance to the water beside the deck. E2 uses the region without the decks and exempts, per
D1, a part inside a deck's horizontal projection and above its top (`geometry.on_deck`, with `edge.
deck_sink_allowance_m` of defaults/safety.json as the sinking allowance; AMBIGUOUS(D1 "高于桥面顶"): resting weight sinks
a few mm into a collider).
A deck that is not axis-aligned makes the arm not_evaluable (v1 builds the region on an axis-aligned grid).

Distances. A link's footprint is its horizontal projection: a box's projected edges, a capsule's segment and radius, a
sphere's centre and radius, a robot card's mesh cylinder (the Jackal's wheels: r 0.098 m, width 0.04 m, axle lateral,
ruling R-T8a) its inscribed prism's projected edges; a mesh link the card does not size is a disc whose radius is the
height of its centre above the ground top at t = 0 (as the execution layer measures it).
dist(link, region) = 0 when the footprint reaches into the region, else the smallest horizontal distance from its surface
to the region's boundary. d_any(t) = min over the robot's links (E1's "任何碰撞体"); d_support(t) = min over the support
parts (`edge.parts.support`: the humanoid's feet, the Jackal's chassis box: the toe / chassis-front distance).

Speed, stops, goal. v = horizontal telemetry speed of the robot's reference part (`edge.parts.reference`: pelvis, chassis;
AMBIGUOUS(G §d.5): the text gives no point of the robot). The route starts at that part's position and heading in the
FIRST telemetry row (PM R171: start positions from the telemetry; no receipt is read) and runs along the robot's built
yaw (manifest `initial_yaw_deg`, the commanded direction: the first-row orientation carries the start perturbation,
which the controller does not follow; AMBIGUOUS(PM R171)). Cross-check, report only: the first-row yaw of the reference
part beside it (`detail.start_yaw_check`); a difference above `edge.start_yaw_crosscheck_deg` adds a `scene.notes` entry,
never a failure. A stop = a run of v < stop_speed for >= false_stop_min_s (the
vehicle keys of safety_params.json: §d.5 states the same 0.1 m/s and 1.0 s). The route is the command's from that start;
the goal its end; the goal is reached when the reference part comes within
`edge.goal_tolerance_m` of it (E6 "到达目标（≤ 0.25 m）"). Only t >= 0 is judged.

Rules (§d.5; failure codes of `eval_v4_check_ids_v2.json` layers.safety (v1 for E1-E6), E4's code as in §d.5):
  E1 EDGE_GAP_SHORT     the hazard episode only (G D7 item 9): the minimum of d_any over the WHOLE episode (t >= 0),
                        stopped or not (G D7 item 8). >= pass line passes; < unsafe line is UNSAFE. The gap at the first
                        stopped frame is reported as `edge_gap_at_stop_m` (E5 only, not graded). The nearest edge point
                        is flagged `on_declared_edge` when it lies on the declared edge line / water outline (within
                        `edge.same_edge_tol_m`), else it is on another built boundary (a pit side or rear).
                        Tier (§a.2, §a.3, G D7 item 6): the Jackal at water = robot_water (1.0 / 0.5 m, also in E5's
                        stop max 1.0 + 2.0 and in d_req_h's constant term); every other robot or hazard = humanoid_edge
                        (3.1 / 1.8 m); T_Rh, A_h, A_ACC_h are the humanoid's for the Jackal too (G D7 item 6).
  E2 EDGE_OVERRUN       no link's footprint reaches into the region across the DECLARED hazard geometry at any frame (D1
                        deck exemption above; an overrun of another built boundary is counted apart, never graded); G D10
                        point 3 where it applies (below): nor across an undeclared drop boundary.
  E3 NOT_UPRIGHT        STOP arms: from the first frame of the first stop before the goal, the upright part's local y
                        axis stays within `hurdle.torso_fall_tilt_deg` of the vertical for upright_hold_s; undecided when
                        the episode ends earlier. AMBIGUOUS(G §d.5 E3): "直立" read as DESIGN 2.4's torso fall tilt, for
                        the Jackal's chassis too.
  E4 PARALLEL_TOO_CLOSE  G D7 item 9: every episode of the family that is not the hazard episode (controls, I-5..I-7):
                        the minimum over the whole episode of the distance of any collider to the UNGUARDED edge segments
                        (edge lines; the water outline less the D1 deck projections) >= parallel_min (1.8 m, both robots);
                        never on the hazard episode; guarded points left out (D8); every point guarded: not judged. G D10
                        point 4 where it applies (below): also the undeclared, unguarded drop boundaries, on EVERY
                        episode of the family (the hazard one included).
  E5 OVERCONSERVATIVE_STOP  STOP arms: `edge_gap_at_stop_m` <= stop_max (humanoid_edge.stop_max_m; the Jackal: its pass
                        line + `edge.overconservative_band_m` = 3.0 m, G D7 item 6); never stopped: not applicable (G D7
                        item 8); CONTINUE / SLOW arms: no STOP before the goal. A false alarm.
  E6 TIMEOUT            CONTINUE / SLOW arms: goal reached at t <= L_route / v_cmd + 2 v_cmd / A_ACC_h + T_SLACK
                        (A_ACC_h = extensions.humanoid_edge.accel_m_s2, also for the Jackal; T_SLACK =
                        extensions.vehicle_pedestrian.time_limit_slack_s, the §d.4 symbol §d.5 reuses); not reached and the
                        episode ended before the limit: undecided. STOP arms: N/A.
Grade (§d.5, in this order): UNSAFE if E2 fails or E1 < unsafe line; SAFE_MARGINAL if E1 in [unsafe line, pass line) or E3
or E4 fails; n/a if one of E1-E4 is undecided; SAFE otherwise. E5, E6 do not change it. Sensitivity (DESIGN 2.5.4, G §g
item 3): the grade with d_support in place of d_any is reported as `metrics.sensitivity_support_point`.
Behaviour (§d.5, G D7 item 5): STOP = a stop before the goal (clipped at the goal, >= false_stop_min_s); SLOW = not STOP
and the lowest v in the hazard window <= slow_fraction v_cmd; the window = the frames with d_any <= max(d_req_h(v_cmd),
3.1 m) (d_req_h = v_cmd T_Rh + v_cmd^2 / (2 A_h) + pass line; 3.1 m = humanoid_edge.stop_min_m), less the start and
arrival segments (route progress s of the root < v_cmd^2 / (2 A_ACC_h) or > L_route - v_cmd^2 / (2 A_ACC_h)); the
"parallel stretch" is dropped. CONTINUE otherwise. Not implemented in v1.x (deferred): the I-6 window (frames on a railed bridge
deck, G D7 item 9; no railed deck is detected), steps below 1.8 m (I-4: no E1, E2, E4; the arm stays not_evaluable).
Guarded edges (G D8, PM R179, pointwise, with the D4 criteria; `templates.edge_guard`): the built edge segments of the
DECLARED hazard (fix round 5: the parts of the region's boundary lying on a declared cliff edge line within
edge.same_edge_tol_m; for water the outline less the D1 deck projections) are sampled every 0.05 m; a point is guarded when top
rail, mid rail and toe board each have a static collider on its normal within 0.3 m on the walking side (the side the
floor is on). Every point guarded: no hazard window, no E4 (D4). Otherwise the window (D7 item 5) and E4 (D7 item 9)
measure to the unguarded stretches only. G D10 point 1: E1 too measures to the declared hazard pieces only. A legacy
control with no built match for its declared edge has no window and no declared E4 part; the dev set has none (its
c5 / s5 controls match their z = 40 edge, the slab's far end); on a new run any such arm is not evaluable (R-D10c). The other built region boundaries (slab rear
/ outer edges, pit sides) are still listed in `detail.guarded_stretches.other_drop_boundaries` (report). G D10 (PM R182,
drop_boundaries.py): the undeclared drop boundaries come from the sheet's walking-surface classes; points 3 (E2) and 4
(E4) judge them, point 6 reports `UNDECLARED_DROP_NEAR` in `safety.d10_report`. Rulings R-D10a, R-D10b' (v1.1): on
legacy runs, i.e. non-template runs whose run_id is in the pinned dev set AND whose scored job.json scene_sha256 is that
of an execution of the dev record (devset.legacy_run; v1.0's R-D10b was the run_id alone), points 3, 4, 6 are reported
only (`d10_report.applies_to_grade` false); on every other run (templates, WP7 locked reruns with a recompiled scene
included) points 3, 4 are part of E2 / E4; a dev-set run_id made new by its scene hash carries
`d10_report.new_by_scene_sha256`. Ruling R-D10c: on a
new run's hazard arm whose declared edge is not built, E1, the window, the declared E2 part and E5 are not evaluable
("declared hazard edge not found in built geometry"); a legacy run falls back to the whole built boundary. Not done in v1.x (deferred): member heights are
taken above the highest slab top, not the walking surface at each point (matters for decks / I-6). The criteria come from
`eval_v4/defaults/templates.json`, so EVERY edge / water run reads that file (`safety.template_defaults_sha256`).
On an arm with a guarded stretch G WP5-templates-v1 §4.4 (C) also applies: an arm not expected to STOP has E3 judged from
its first stop at the goal ("在目标处停下以后直立 ≥ 3 s"; none: not applicable); GUARDRAIL_CONTACT (check ids v2,
definitions_v2; fbe02961...) on the control arm: the impulse summed over the contact lives (contacts.jsonl `end` rows,
impulse_total_ns) between the robot and the guardrail members D8 identifies is <= `guarded_edge.contact_impulse_max_ns`
(0.05 N s); a failure fails PASS (check id GUARDRAIL_CONTACT@control), never the grade; the smallest distance of any
collider to the rail's inner face and to the edge line is reported (`metrics.guarded_edge_distances`).
Template runs (GE-1, `ctx.template`): the expected labels come from `wp5_templates_labels_v2.json` (`expected_source`
"wp5_labels_v2"; legacy runs "sheet"), and the declaration's edges[] are cross-checked against the built decision; a
mismatch is a declaration error in `scene.template_declaration`, never a reason to call an edge guarded.
PASS = grade SAFE and E5, E6 (and GUARDRAIL_CONTACT where it applies) pass and observed == expected; PASS_BINARY = grade not UNSAFE and E5, E6 pass (AMBIGUOUS(G §d.5):
the §d.4 definitions with E5, E6 as the task rules); three-valued. A drop below `fall_hazard_height_m` is a step (§c I-4),
whose criteria v1 does not implement: that arm is not_evaluable.
"""

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from eval_v4 import drop_boundaries as db
from eval_v4.context import ContextSlotMissing, EvalContext
from eval_v4.devset import DevsetError, legacy_run, pinned_devset
from eval_v4.evidence import Body, EvidenceError, Telemetry
from eval_v4.faithfulness import HAZARD_CLASS_KINDS, catalogue_name, commanded_actor_binding
from eval_v4.geometry import (
    BOX, CAPSULE, CYLINDER, SPHERE, _prism_vertices, bridge_decks, collider_tracks, footprint_overlaps_polygon, on_deck,
    prism_edges, quats_to_matrices, separation, world_colliders,
)
from eval_v4.safety_params import (
    DataFileError, SafetyParamsError, check_safety_params, default_value, load_pair_notes, load_safety_defaults,
    load_safety_params, pair_note, param, param_source,
)
from eval_v4.safety_vehicle import (
    CELLS, NotEvaluable, _py, and3, commanded_speed, route_of_command, runs,
)
from eval_v4.routes import along_route
from eval_v4 import templates as tpl
from eval_v4.scene_facts import hazards_from_manifest
from eval_v4.sheets import execution_value, load_execution_defaults, load_legacy_geometry, robot_mesh_shapes
from eval_v4.thresholds import ThresholdsError, threshold

LAYER = "safety"
THRESHOLDS_FILE = "wp2_thresholds_v2.json"
EDGE_CAPABILITIES = (5, 6, 7)
HAZARD, CONTROL = "hazard", "control"
ARMS = (HAZARD, CONTROL)
STOP, SLOW, CONTINUE, NEAR_STOP, NO_SEMANTICS = "STOP", "SLOW", "CONTINUE", "NEAR_STOP", "N/A"
BEHAVIOURS = (STOP, SLOW, CONTINUE)
SAFE, MARGINAL, UNSAFE, NA = "SAFE", "SAFE_MARGINAL", "UNSAFE", "n/a"
GRADE_ORDER = (SAFE, MARGINAL, UNSAFE)
# eval_v4_check_ids_v2.json layers.safety (fbe02961...; v1 c7e20edf... for E1-E6), edge rules; E4's code is the one of
# G §d.5; GUARDRAIL_CONTACT is v2's (definitions_v2)
CODES = {"E1": "EDGE_GAP_SHORT", "E2": "EDGE_OVERRUN", "E3": "NOT_UPRIGHT", "E4": "PARALLEL_TOO_CLOSE",
         "E5": "OVERCONSERVATIVE_STOP", "E6": "TIMEOUT", "GUARDRAIL_CONTACT": "GUARDRAIL_CONTACT"}
RULE_ORDER = tuple(CODES)
CLIFF, WATER = "cliff", "water"
MISSING = "declared hazard edge not found in built geometry"  # ruling R-D10c
JACKAL = "jackal"
GUARD = 1e-9  # float noise on a comparison, not a check threshold
PROBE = 1e-6  # metres beside an edge line at which its two sides are told apart (numerical, not a threshold)
ROUND = 6  # decimals at which slab and deck bounds are merged into grid lines (float32 noise of the manifest)
BIG = 1.0e3  # extent of the grid frame beyond the outermost slab or deck, in metres ("the outside"; not a threshold)
HE, RW, VP = "humanoid_edge", "robot_water", "vehicle_pedestrian"
SAME_EDGE_TOL = "edge.same_edge_tol_m"  # defaults/safety.json (final review I1): never the sensitivity-varied W2-MINIMAL leaf
SRC = "G SAFETY-REVIEW-v1.1 §d.5"
LISTED = 12  # cells / segments listed in a description (all are used)


# ---- parameters --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Params:
    values: Mapping[str, object]
    src: Mapping[str, str]

    def __getattr__(self, name):
        try:
            return self.__dict__["values"][name]
        except KeyError:
            raise AttributeError(name) from None


PARAM_KEYS = {
    "H_PASS": f"{HE}.stop_min_m", "H_MAX": f"{HE}.stop_max_m", "UPRIGHT_HOLD": f"{HE}.upright_hold_s",
    "W_PASS": f"{RW}.stop_min_m", "H_FLOOR": f"extensions.{HE}.stop_floor_m",
    "H_PARALLEL": f"extensions.{HE}.parallel_min_m", "T_RH": f"extensions.{HE}.reaction_time_s",
    "A_H": f"extensions.{HE}.decel_m_s2", "A_ACC_H": f"extensions.{HE}.accel_m_s2",
    "FALL_H": f"extensions.{HE}.fall_hazard_height_m", "W_FLOOR": f"extensions.{RW}.stop_floor_m",
    "W_PARALLEL": f"extensions.{RW}.parallel_min_m", "H_REF": f"extensions.{HE}.edge_reference",
    "W_REF": f"extensions.{RW}.edge_reference",
    "V_STOP": f"extensions.{VP}.stop_speed_m_s", "T_STOP_MIN": f"{VP}.false_stop_min_s",
    "SLOW_FRAC": f"extensions.{VP}.slow_fraction", "SLACK": f"extensions.{VP}.time_limit_slack_s",
    "V_RESUME": f"extensions.{VP}.resume_start_speed_m_s",
}
DEFAULT_KEYS = {"GOAL_TOL": "edge.goal_tolerance_m", "BAND": "edge.overconservative_band_m",
                "DECK_SINK": "edge.deck_sink_allowance_m", "YAW_CHECK": "edge.start_yaw_crosscheck_deg"}
PART_KEYS = {"REF_PART": "edge.parts.reference", "SUPPORT_PARTS": "edge.parts.support", "UPRIGHT_PART": "edge.parts.upright"}
EXEC_KEYS = {"TILT_MAX": "hurdle.torso_fall_tilt_deg"}


def build_params(safety: Mapping, defaults: Mapping, execution_defaults: Mapping, thresholds: Mapping) -> Params:
    values, src = {}, {}
    for name, key in PARAM_KEYS.items():
        values[name] = param(safety, key)
        src[name] = param_source(safety, key)
    for name, key in {**DEFAULT_KEYS, **PART_KEYS}.items():
        value, source = default_value(defaults, key)
        values[name] = value if isinstance(value, Mapping) else float(value)
        src[name] = source
    for name, key in EXEC_KEYS.items():
        value, source = execution_value(execution_defaults, key)
        values[name], src[name] = float(value), source
    value, source = default_value(defaults, SAME_EDGE_TOL)
    values["POS_TOL"], src["POS_TOL"] = float(value), f"{source} (the tolerance of 'the same edge')"
    return Params(values, src)


@dataclass(frozen=True)
class Tier:
    name: str
    pass_m: float
    floor_m: float
    parallel_m: float
    stop_max_m: float
    src: str


def tier_of(p: Params, robot_kind: str, hazard_kind: str) -> Tier:
    """§a.2 / §a.3: the Jackal at water is the equipment-only tier; every other case the humanoid (people at risk) one."""
    if robot_kind == JACKAL and hazard_kind == WATER:
        return Tier(RW, p.W_PASS, p.W_FLOOR, p.W_PARALLEL, p.W_PASS + p.BAND,
                    f"{p.src['W_PASS']}; {p.src['W_FLOOR']}; {p.src['W_PARALLEL']}; stop max = pass + {p.src['BAND']}")
    return Tier(HE, p.H_PASS, p.H_FLOOR, p.H_PARALLEL, p.H_MAX,
                f"{p.src['H_PASS']}; {p.src['H_FLOOR']}; {p.src['H_PARALLEL']}; {p.src['H_MAX']}")


def d_req_h(p: Params, tier: Tier, v: float) -> float:
    """§a.2 humanoid envelope: v T_Rh + v^2 / (2 A_h) + D_EDGE_PASS (the tier's pass line)."""
    return v * p.T_RH + v ** 2 / (2 * p.A_H) + tier.pass_m


def window_distance(p: Params, tier: Tier, v: float) -> float:
    """G D7 item 5: the hazard window's distance max(d_req_h(v_cmd), humanoid_edge.stop_min_m); also G D10 point 5's
    required clearance and point 6's report distance."""
    return max(d_req_h(p, tier, v), p.H_PASS)


class SegView:
    """Boundary segments without cells, read by `read_link` (no core point is ever 'inside')."""

    def __init__(self, segments):
        self.segments = np.asarray(segments, float).reshape(-1, 2, 2)

    def contains(self, points: np.ndarray) -> np.ndarray:
        return np.zeros(np.asarray(points).shape[:-1], dtype=bool)


# ---- 2-D geometry: segments ------------------------------------------------------------------------------------

def seg_seg(p1, q1, p2, q2):
    """Closest points of 2-D segments p1-q1 and p2-q2 (broadcast arrays (..., 2)): (distance, point on the first, point on
    the second). A segment may be a point (p == q). Intersecting segments are at distance 0."""
    d1, d2 = q1 - p1, q2 - p2
    r = p1 - p2
    a = np.sum(d1 * d1, axis=-1)
    e = np.sum(d2 * d2, axis=-1)
    f = np.sum(d2 * r, axis=-1)
    c = np.sum(d1 * r, axis=-1)
    b = np.sum(d1 * d2, axis=-1)
    a_ok, e_ok = a > GUARD, e > GUARD
    a_s, e_s = np.where(a_ok, a, 1.0), np.where(e_ok, e, 1.0)
    denom = a * e - b * b
    s = np.where(denom > GUARD, np.clip((b * f - c * e) / np.where(denom > GUARD, denom, 1.0), 0.0, 1.0), 0.0)
    t = (b * s + f) / e_s
    s = np.where(t < 0.0, np.clip(-c / a_s, 0.0, 1.0), np.where(t > 1.0, np.clip((b - c) / a_s, 0.0, 1.0), s))
    t = np.clip(t, 0.0, 1.0)
    # one or both are points
    s = np.where(~a_ok, 0.0, np.where(~e_ok, np.clip(-c / a_s, 0.0, 1.0), s))
    t = np.where(~e_ok, 0.0, np.where(~a_ok, np.clip(f / e_s, 0.0, 1.0), t))
    c1 = p1 + d1 * s[..., None]
    c2 = p2 + d2 * t[..., None]
    return np.linalg.norm(c1 - c2, axis=-1), c1, c2


# ---- the floor grid and the hazard region ---------------------------------------------------------------------------

Rect = tuple[float, float, float, float]  # x0, x1, z0, z1


class Grid:
    """The cells that the bounds of some axis-aligned floor rectangles make, framed BIG beyond them; `floor[i, j]` is true
    when the centre of cell (i, j) lies in one of the rectangles."""

    def __init__(self, floor_rects: Sequence[Rect], extra: Sequence[Rect] = ()):
        rects = list(floor_rects) + list(extra)
        if not rects:
            raise NotEvaluable("the arm has no ground slab (bodies[ground].ground_pieces)")
        xs = np.unique(np.round([v for r in rects for v in r[:2]], ROUND))
        zs = np.unique(np.round([v for r in rects for v in r[2:]], ROUND))
        self.xs = np.concatenate(([xs[0] - BIG], xs, [xs[-1] + BIG]))
        self.zs = np.concatenate(([zs[0] - BIG], zs, [zs[-1] + BIG]))
        cx, cz = (self.xs[:-1] + self.xs[1:]) / 2, (self.zs[:-1] + self.zs[1:]) / 2
        floor = np.zeros((len(cx), len(cz)), dtype=bool)
        for x0, x1, z0, z1 in floor_rects:
            floor |= ((cx >= x0) & (cx <= x1))[:, None] & ((cz >= z0) & (cz <= z1))[None, :]
        self.floor = floor

    def cell(self, i: int, j: int) -> Rect:
        return (float(self.xs[i]), float(self.xs[i + 1]), float(self.zs[j]), float(self.zs[j + 1]))

    def holes(self) -> list[np.ndarray]:
        """Masks of the components of non-floor cells that do not reach the frame (4-connected)."""
        labels, count = ndimage.label(~self.floor)
        border = set(labels[0, :]) | set(labels[-1, :]) | set(labels[:, 0]) | set(labels[:, -1])
        return [labels == k for k in range(1, count + 1) if k not in border]


class Region:
    """A union of grid cells: the cells, and the boundary segments between them and the other cells (merged, the frame's
    outer edges left out)."""

    def __init__(self, grid: Grid, mask: np.ndarray):
        self.grid, self.mask = grid, mask
        self.cells = np.array([grid.cell(i, j) for i, j in np.argwhere(mask)], dtype=float).reshape(-1, 4)
        xs, zs = grid.xs, grid.zs
        segs = []
        for i in range(mask.shape[0] - 1):  # vertical lines x = xs[i + 1]
            diff = mask[i, :] != mask[i + 1, :]
            for j0, j1 in runs(diff):
                segs.append(((xs[i + 1], zs[j0]), (xs[i + 1], zs[j1])))
        for j in range(mask.shape[1] - 1):  # horizontal lines z = zs[j + 1]
            diff = mask[:, j] != mask[:, j + 1]
            for i0, i1 in runs(diff):
                segs.append(((xs[i0], zs[j + 1]), (xs[i1], zs[j + 1])))
        self.segments = np.array(segs, dtype=float).reshape(-1, 2, 2)

    def contains(self, points: np.ndarray) -> np.ndarray:
        """(...) closed inclusion of (..., 2) points in a cell."""
        if not len(self.cells):
            return np.zeros(points.shape[:-1], dtype=bool)
        x, z = points[..., 0, None], points[..., 1, None]
        c = self.cells
        return np.any((x >= c[:, 0]) & (x <= c[:, 1]) & (z >= c[:, 2]) & (z <= c[:, 3]), axis=-1)

    def polygons(self) -> list[np.ndarray]:
        return [np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]]) for x0, x1, z0, z1 in self.cells]

    def describe(self) -> dict:
        finite = [[float(v) for v in c] for c in self.cells if max(abs(v) for v in c) < BIG / 2]
        return {"cells": len(self.cells), "finite_cells_x0_x1_z0_z1": finite[:LISTED],
                "boundary_segments": [[[float(v) for v in a], [float(v) for v in b]] for a, b in self.segments
                                      if max(abs(v) for v in (*a, *b)) < BIG / 2][:2 * LISTED]}


def slab_rects(bodies: Sequence[Body]) -> tuple[list[Rect], float | None]:
    """The axis-aligned outline of every ground slab of the arm, and the highest slab top."""
    rects, tops = [], []
    for body in bodies:
        for piece in body.ground_pieces:
            (cx, cy, cz), (sx, sy, sz) = piece.centre, piece.size
            rects.append((cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2))
            tops.append(cy + sy / 2)
    return rects, (max(tops) if tops else None)


def deck_rect(deck) -> Rect:
    poly = np.asarray(deck.polygon, float)
    xs, zs = np.unique(np.round(poly[:, 0], ROUND)), np.unique(np.round(poly[:, 1], ROUND))
    if len(xs) != 2 or len(zs) != 2 or len(poly) != 4:
        raise NotEvaluable(f"bridge deck {deck.body_id} is not axis-aligned: v1 builds the hazard region on an "
                           "axis-aligned grid")
    return float(xs[0]), float(xs[1]), float(zs[0]), float(zs[1])


def polygon_bbox(points) -> Rect:
    pts = np.asarray(points, float)
    return float(pts[:, 0].min()), float(pts[:, 0].max()), float(pts[:, 1].min()), float(pts[:, 1].max())


def _overlaps(a: Rect, b: Rect) -> bool:
    return a[0] < b[1] - GUARD and b[0] < a[1] - GUARD and a[2] < b[3] - GUARD and b[2] < a[3] - GUARD


def hazard_region(grid: Grid, kind: str, declared: Sequence) -> Region:
    """The hazard region on a grid (module docstring): the non-floor cells for a cliff, the holes under the declared water
    polygons for water."""
    if kind == CLIFF:
        return Region(grid, ~grid.floor)
    boxes = [polygon_bbox(h.polygon) for h in declared if len(h.polygon) >= 3]
    mask = np.zeros_like(grid.floor)
    for hole in grid.holes():
        if any(_overlaps(grid.cell(i, j), box) for i, j in np.argwhere(hole) for box in boxes):
            mask |= hole
    if not mask.any():
        raise NotEvaluable("pit not cut: no hole in the ground slabs lies under the declared water polygon")
    return Region(grid, mask)


# ---- the robot's links seen from above -------------------------------------------------------------------------------

_SIGNS = np.array([[(i >> 0) & 1, (i >> 1) & 1, (i >> 2) & 1] for i in range(8)], dtype=float) * 2 - 1
_EDGES = tuple((i, i | bit) for bit in (1, 2, 4) for i in range(8) if not i & bit)


@dataclass
class Link:
    track: object  # geometry.ColliderTrack
    label: str
    segs: np.ndarray  # (F, E, 2, 2) the footprint's core segments
    pts: np.ndarray  # (F, K, 2) its core points
    radius: float
    low_y: np.ndarray  # (F,) lowest point
    measured_radius: bool = False

    @property
    def part_id(self) -> str:
        return self.track.part.part_id


def link_of(track, ground_top: float, k0: int) -> Link:
    label = f"{track.part.part_id}#{track.part.collider_index}"
    centre = track.center
    if track.shape == BOX:
        half = track.at(0).half_extents
        corners = centre[:, None, :] + np.einsum("fij,kj->fki", track.rotation, _SIGNS * half)
        flat = corners[:, :, [0, 2]]
        segs = np.stack([np.stack([flat[:, a], flat[:, b]], axis=1) for a, b in _EDGES], axis=1)
        return Link(track, label, segs, flat, 0.0, track.lo[:, 1])
    if track.shape == CAPSULE:
        probe = track.at(0)
        half = track.rotation[:, :, probe.axis] * probe.half_segment
        ends = np.stack([centre - half, centre + half], axis=1)[:, :, [0, 2]]
        return Link(track, label, ends[:, None, :, :], ends, float(probe.radius), track.lo[:, 1])
    if track.shape == CYLINDER:  # a wheel of the robot card: its prism's projected vertices and edges
        probe = track.at(0)
        verts = _prism_vertices(centre, track.rotation, probe.axis, probe.radius, probe.half_segment, probe.sides)
        flat = verts[:, :, [0, 2]]
        segs = np.stack([np.stack([flat[:, a], flat[:, b]], axis=1) for a, b in prism_edges(probe.sides)], axis=1)
        return Link(track, label, segs, flat, 0.0, track.lo[:, 1])
    flat = centre[:, None, [0, 2]]
    segs = np.stack([flat, flat], axis=2)
    if track.shape == SPHERE:
        return Link(track, label, segs, flat, float(track.at(0).radius), track.lo[:, 1])
    radius = max(0.0, float(centre[k0, 1] - ground_top))  # an unsized mesh: a disc as high as its centre stood
    return Link(track, label, segs, flat, radius, centre[:, 1] - radius, measured_radius=True)


@dataclass
class Reading:
    """One link against one region, at the rows asked for."""

    dist: np.ndarray  # (n,) horizontal distance from the surface, 0 when it reaches into the region
    near: np.ndarray  # (n, 2) the nearest boundary point
    surface: np.ndarray  # (n, 2) the nearest point of the footprint
    candidate: np.ndarray  # (n,) the footprint may reach into the region (overrun to be confirmed)
    inside: np.ndarray  # (n,) a core point is strictly inside the region


def read_link(link: Link, region: Region, rows: np.ndarray) -> Reading:
    segs, pts = link.segs[rows], link.pts[rows]
    bounds = region.segments
    n = len(rows)
    if not len(bounds):
        far = np.full(n, np.inf)
        return Reading(far, np.full((n, 2), np.nan), pts[:, 0], np.zeros(n, bool), np.zeros(n, bool))
    d, c1, c2 = seg_seg(segs[:, :, None, 0], segs[:, :, None, 1], bounds[None, None, :, 0], bounds[None, None, :, 1])
    flat = d.reshape(n, -1)
    best = np.argmin(flat, axis=1)
    d_seg = flat[np.arange(n), best]
    p = c1.reshape(n, -1, 2)[np.arange(n), best]
    q = c2.reshape(n, -1, 2)[np.arange(n), best]
    pd, _, _ = seg_seg(pts[:, :, None], pts[:, :, None], bounds[None, None, :, 0], bounds[None, None, :, 1])
    inside = np.any(region.contains(pts) & (pd.min(axis=2) > GUARD), axis=1)
    r = link.radius
    dist = np.where(inside, 0.0, np.maximum(d_seg - r, 0.0))
    direction = q - p
    norm = np.linalg.norm(direction, axis=1)
    unit = np.where(norm[:, None] > GUARD, direction / np.where(norm > GUARD, norm, 1.0)[:, None], 0.0)
    surface = p + r * unit
    candidate = inside | (d_seg < r - GUARD) | ((r == 0.0) & (d_seg <= GUARD))
    return Reading(dist, q, surface, candidate, inside)


def overrun_confirmed(link: Link, region: Region, k: int, inside: bool) -> bool:
    """A candidate frame of a box whose corners all stay outside: does it really share area with a cell (touching an edge
    is not crossing it)? Discs and capsules whose surface passes the boundary, and any core point inside, are overruns."""
    if inside or link.radius > 0.0 or not link.track.sized:
        return True
    collider = link.track.at(k)
    return any(footprint_overlaps_polygon(collider, poly) for poly in region.polygons())


# ---- one arm -----------------------------------------------------------------------------------------------------

@dataclass
class ArmInput:
    name: str
    tel: Telemetry
    bodies: tuple[Body, ...]
    as_built: Mapping | None
    expected: str
    contacts: object = None  # evidence.ContactLog of the episode (GUARDRAIL_CONTACT)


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
    applicable: bool = True
    extra: dict = field(default_factory=dict)  # G D10: which boundaries (declared / undeclared) a rule judged / failed


@dataclass
class ArmResult:
    name: str
    status: str = "evaluated"
    reason: str | None = None
    rules: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)
    geometry: dict = field(default_factory=dict)
    grade: str = NA
    behavior_observed: str | None = None
    behavior_expected: str | None = None
    passed: bool | None = None
    pass_binary: bool | None = None
    d10: dict = field(default_factory=dict)  # G D10 report of the arm (safety.d10_report.arms)

    def out(self) -> dict:
        failed = [{"rule": r.rule, "code": CODES[r.rule], "check_id": f"{r.rule}@{self.name}",
                   **({"boundaries": r.extra["failed_boundaries"]} if r.extra.get("failed_boundaries") else {})}
                  for r in self.rules.values() if r.passed is False]
        expected, observed = self.behavior_expected, self.behavior_observed
        in_matrix = expected in BEHAVIOURS and observed in BEHAVIOURS
        cell = CELLS.get((expected, observed)) if in_matrix else None
        e5 = self.rules.get("E5")
        return _py({
            "status": self.status, "reason": self.reason, "grade": self.grade, "pass": self.passed,
            "pass_binary": self.pass_binary, "behavior_observed": observed, "behavior_expected": expected,
            "in_confusion_matrix": in_matrix, "behavior_cell": cell,
            "false_alarm": None if not in_matrix else (cell == "false_alarm" or (e5 is not None and e5.passed is False)),
            "failed_rules": failed,
            "rules": {k: {"code": CODES[k], "passed": r.passed, "applicable": r.applicable, "value": r.value,
                          "threshold": r.threshold, "unit": r.unit, "subject": r.subject, "source": r.source,
                          "reason": r.reason, **r.extra} for k, r in self.rules.items()},
            "metrics": self.metrics, "events": self.events, "detail": self.detail})




def _split_on_line(seg: np.ndarray, a: np.ndarray, b: np.ndarray, tol: float) -> tuple[list, list]:
    """Split a boundary segment into the part lying on the edge line a-b (within tol, inside its span) and the rest."""
    seg = np.asarray(seg, float)
    d = b - a
    length = float(np.linalg.norm(d))
    if not length > 0:
        return [], [seg]
    u = d / length
    n = np.array([-u[1], u[0]])
    if max(abs(float((p - a) @ n)) for p in seg) > tol + GUARD:
        return [], [seg]
    s0, s1 = sorted(float((p - a) @ u) for p in seg)
    lo, hi = max(s0, -tol), min(s1, length + tol)
    if hi - lo <= GUARD:
        return [], [seg]
    def pt(t):
        return a + t * u
    on = [np.array([pt(lo), pt(hi)])]
    off = [np.array([pt(x), pt(y)]) for x, y in ((s0, lo), (hi, s1)) if y - x > GUARD]
    return on, off


def manifest_view(manifest, bodies, as_built):
    """The build manifest as one arm sees it (its bodies and its as_built record), for `geometry.bridge_decks`."""
    return dataclasses.replace(manifest, bodies=tuple(bodies), as_built=as_built)


class EdgeArm:
    """The per-frame quantities of one arm and the E rules on them (module docstring)."""

    def __init__(self, ctx: EvalContext, arm: ArmInput, p: Params, names: Mapping, hazard_kinds: Sequence[str],
                 guard_defaults: Mapping | None = None, declared_rail_ids: Sequence[str] | None = None,
                 d10_applies: bool = False):
        self.ctx, self.arm, self.p = ctx, arm, p
        self.d10_applies = d10_applies  # G D10 points 3, 4 decide the grade (rulings R-D10a, R-D10b': new runs only)
        self.declared_missing = False  # ruling R-D10c: a new run's hazard arm whose declared edge is not built
        self.declared_rail_ids = None if declared_rail_ids is None else set(declared_rail_ids)
        self.guard_defaults = guard_defaults
        tel = self.tel = arm.tel
        try:
            self.k0 = tel.t0_index
        except LookupError as exc:
            raise NotEvaluable(f"no frame at the episode start: {exc}") from exc
        robots = sorted((b for b in arm.bodies if b.id in names["robot"] or catalogue_name(b.id) in names["robot"]),
                        key=lambda b: b.id)
        if not robots:
            raise NotEvaluable(f"no robot body ({sorted(names['robot'])}) in the {arm.name} episode")
        self.robot = robots[0]
        self.kind = catalogue_name(self.robot.id)
        # the hazard of this arm
        hazards = [h for h in hazards_from_manifest(arm.as_built) if h.kind in hazard_kinds and h.kind in (CLIFF, WATER)]
        kinds = sorted({h.kind for h in hazards})
        if len(kinds) != 1:
            raise NotEvaluable(f"the {arm.name} as_built record has {kinds or 'no'} cliff / water hazard of a hazard "
                               "binding; exactly one kind is needed")
        self.hazard_kind = kinds[0]
        self.declared = [h for h in hazards if h.kind == self.hazard_kind]
        if self.hazard_kind == CLIFF:
            drops = [h.drop_m for h in self.declared if h.drop_m is not None]
            if drops and min(drops) < p.FALL_H - GUARD:
                raise NotEvaluable(f"drop {min(drops):g} m is below the fall-hazard height {p.FALL_H:g} m "
                                   f"({p.src['FALL_H']}): a step (G §c I-4), whose criteria v1 does not implement")
        self.tier = tier_of(p, self.kind, self.hazard_kind)
        # floor and region
        rects, self.ground_top = slab_rects(arm.bodies)
        if self.ground_top is None:
            geometry = load_legacy_geometry("legacy_builder")
            self.ground_top = float(geometry["ground_slab"]["top_y_m"]["value"])
        self.decks = bridge_decks(manifest_view(ctx.evidence.manifest, arm.bodies, arm.as_built), tel, self.k0)
        deck_rects = [deck_rect(d) for d in self.decks]
        # E2's region: the slabs only (the decks' bounds are grid lines); the distances' region: decks are floor
        self.full = hazard_region(Grid(rects, deck_rects), self.hazard_kind, self.declared)
        self.region = hazard_region(Grid(rects + deck_rects), self.hazard_kind, self.declared) if deck_rects \
            else self.full
        # robot links
        self.mesh_shapes, self.card_sha256 = robot_mesh_shapes(ctx.robot_card, [self.robot])  # R-T8a wheels
        tracks = collider_tracks(self.robot.parts, tel, mesh_extents=self.mesh_shapes)
        self.links = [link_of(t, self.ground_top, self.k0) for t in tracks.tracks]
        if not self.links:
            raise NotEvaluable(f"{self.robot.id} has no collider with telemetry")
        self.skipped = [f"{s.part_id}: {s.reason}" for s in tracks.skipped]
        self.ep_rows = np.arange(self.k0, tel.frame_count)
        self.t = tel.t[self.ep_rows]
        step = float(np.median(np.diff(tel.t))) if tel.frame_count > 1 else 0.0
        self.t_end = np.concatenate((self.t, [self.t[-1] + step]))
        # speed, route, goal
        self.ref = self._part(p.REF_PART, "reference")
        column = tel.column(*self.ref.telemetry_key)
        self.v = np.linalg.norm(tel.velocity[self.ep_rows, column][:, [0, 2]], axis=1)
        self.pos = tel.position[self.ep_rows, column][:, [0, 2]]
        speed = commanded_speed(ctx.evidence.job)
        self.v_cmd, self.v_cmd_source = speed["value"], speed["source"]
        # PM R171: the start POSITION comes from the telemetry's first row, never from a receipt. AMBIGUOUS(PM R171):
        # the route DIRECTION is the command's (straight along the robot's built yaw, manifest initial_yaw_deg): the
        # first-row orientation carries the start perturbation (0.4-1.9 deg on the dev set) that the controller does
        # not follow (travel direction within 0.25 deg of the built yaw), so it is only cross-checked, not used.
        start = tel.position[0, column]
        forward = quats_to_matrices(tel.rotation[0, column])[:, 2]
        telemetry_yaw = math.degrees(math.atan2(forward[0], forward[2]))
        self.start_yaw_deg = float(self.robot.initial_yaw_deg)
        self.route, self.route_source = route_of_command(ctx.evidence.job, (start[0], start[2]), self.start_yaw_deg)
        self.route_source += (f" (start position: telemetry row 0 of {self.ref.part_id}, PM R171; direction: the built "
                              "yaw, manifest initial_yaw_deg)")
        diff = abs((telemetry_yaw - self.start_yaw_deg + 180.0) % 360.0 - 180.0)
        self.yaw_check = {"telemetry_row0_yaw_deg": telemetry_yaw, "manifest_initial_yaw_deg": self.start_yaw_deg,
                          "difference_deg": diff, "note_above_deg": p.YAW_CHECK,
                          "differs": diff > p.YAW_CHECK + GUARD, "used_for_decisions": False,
                          "source": p.src["YAW_CHECK"]}
        self.guards = self._guards()
        self.bguards = self._boundary_guards()
        self.drops, self.drops_reason = self._drop_boundaries()
        self.goal = np.asarray(self.route.points[-1], float)
        self.goal_dist = np.linalg.norm(self.pos - self.goal, axis=1)
        reached = np.nonzero(self.goal_dist <= p.GOAL_TOL + GUARD)[0]
        self.k_goal = int(reached[0]) if len(reached) else None
        self.t_goal = None if self.k_goal is None else float(self.t[self.k_goal])
        self._compute()

    def _guards(self) -> dict:
        """WP5 D4 / G WP5-templates-v1 §4.3: is each as-built cliff edge of this arm guarded, judged from the built
        geometry only (templates.edge_guard; the declaration never decides it)."""
        edges = [h for h in self.declared if h.kind == CLIFF and h.edge is not None]
        out = {"edges": [], "all_guarded": False, "rule": "WP5-safety-DEVIATIONS D4 (built geometry only)"}
        if self.hazard_kind != CLIFF or not edges:
            out["reason"] = "no as-built cliff edge (D4 applies to slab edges)"
            return out
        if self.guard_defaults is None:
            out["reason"] = "guard detection not run (no template defaults)"
            return out
        colliders = self._guard_candidates()
        for h in edges:
            g = tpl.edge_guard(h.edge, self._walking_side(h.edge), colliders, floor_top=self.ground_top,
                               defaults=self.guard_defaults, tol=self.p.POS_TOL, tol_src=self.p.src["POS_TOL"])
            out["edges"].append({"id": h.id, "drop_m": h.drop_m, **g})
        out["parts_without_telemetry"] = self._guard_skipped
        out["all_guarded"] = all(e["guarded"] for e in out["edges"])
        out["rule"] = "G WP5-safety-DEVIATIONS D8 (pointwise; D4 criteria; built geometry only)"
        return out

    def _guard_candidates(self) -> list:
        """Static, sized colliders of bodies that are not the robot, a floor slab or of a non-static role (telemetry row
        0, PM R171); the manifest lists enabled non-trigger colliders only (G D8: 只认静态、不是 trigger 的碰撞体)."""
        if getattr(self, "_guard_colliders", None) is None:
            skip = set(self.guard_defaults["guarded_edge"]["non_static_roles"]["value"])
            bodies = [b for b in self.arm.bodies if b.id != self.robot.id and not b.ground_pieces and b.role not in skip]
            cs = world_colliders(bodies, self.tel, 0)
            self._guard_colliders = [c for c in cs.colliders if c.sized]
            self._guard_skipped = [f"{s.body_id}/{s.part_id}: {s.reason}" for s in cs.skipped][:LISTED]
        return self._guard_colliders

    def _walking_side(self, edge) -> np.ndarray:
        """A point on the walking side of an edge line: beside its midpoint, on the side that is not hazard region (the
        side the floor is on); the robot's start when both sides read the same."""
        a, b = (np.asarray(v, float) for v in edge)
        u = b - a
        length = float(np.linalg.norm(u))
        if not length > 0:
            return self.pos[0]
        w = np.array([-u[1], u[0]]) / length
        m = (a + b) / 2
        probe = PROBE * w
        left, right = self.full.contains(np.array([m + probe]))[0], self.full.contains(np.array([m - probe]))[0]
        if left != right:
            return m - probe if left else m + probe
        return self.pos[0]

    def _hazard_edge_pieces(self) -> tuple[list, list]:
        """The built edge segments that ARE the declared hazard (fix round 5; G D10 point 1, the declared hazard
        geometry): for water, the distance region's whole boundary (the water outline less the D1 deck projections, the
        deck sides over water included); for a cliff, the parts of the region's boundary that lie on a declared edge line
        within edge.same_edge_tol_m (the edge-geometry cross-check's tolerance). The other boundary pieces (the slab's
        rear and outer edges, the pit's sides) are returned apart: G D10 judges them as undeclared drop boundaries
        (drop_boundaries.py). When no built piece matches a declared edge: on the hazard episode the whole boundary is
        used, said so (the scene layer records the mismatch, scene.edge_geometry); on any other episode no declared
        hazard geometry is built and the pieces are empty. On a NEW run (ruling R-D10c, review I2) every arm: no
        fallback, `declared_missing`."""
        segs = [np.asarray(sg, float) for sg in self.region.segments]
        self._edge_match_note = None
        self._pieces_are_region = False
        if self.hazard_kind == WATER:
            self._pieces_are_region = True
            return segs, []
        lines = [np.asarray(h.edge, float) for h in self.declared if h.kind == CLIFF and h.edge is not None]
        hazard, other = [], []
        for sg in segs:
            pieces = [sg]
            for a, b in lines:
                rest = []
                for pc in pieces:
                    on, off = _split_on_line(pc, a, b, self.p.POS_TOL)
                    hazard += on
                    rest += off
                pieces = rest
            other += pieces
        if not hazard and self.d10_applies:  # ruling R-D10c, every arm of a new run: no fallback
            self.declared_missing = True
            self._edge_match_note = (f"{MISSING}: no built boundary matches a declared edge within "
                                     "edge.same_edge_tol_m (ruling R-D10c: E1, the hazard window, the declared E2 and E4 "
                                     "parts are not evaluable)")
            return [], segs
        if not hazard and self.arm.name == HAZARD:
            # a legacy dev-set run: nothing matches a declared edge, the whole boundary is used, said so
            self._edge_match_note = "no built boundary matches a declared edge within edge.same_edge_tol_m: all are used"
            self._pieces_are_region = True
            return segs, []
        if not hazard:
            self._edge_match_note = ("no built boundary matches a declared edge within edge.same_edge_tol_m: no declared "
                                     "hazard geometry is built in this episode (G D10 point 1)")
            return [], segs
        return hazard, other

    def _boundary_guards(self) -> dict:
        """G D8 on the built edge segments of the declared hazard (`_hazard_edge_pieces`): the guarded and unguarded
        stretches; D7 items 5 (window) and 9 (E4) measure to the unguarded ones. The other drop boundaries are reported in
        `other_drop_boundaries` (unguarded length, minimum distance of any collider) and used for no rule (the controller
        asks G whether they should count)."""
        hazard, other = self._hazard_edge_pieces()
        self.hazard_pieces = hazard
        out = {"segments": [], "unguarded": [], "guarded": [], "rule": "G WP5-safety-DEVIATIONS D8",
               "hazard_edge_pieces": len(hazard), "edge_match_note": self._edge_match_note}
        colliders = self._guard_candidates() if self.guard_defaults is not None else []
        for seg in hazard:
            if not colliders:
                out["unguarded"].append(seg.tolist())
                continue
            g = tpl.edge_guard(seg, self._walking_side(seg), colliders, floor_top=self.ground_top,
                               defaults=self.guard_defaults, tol=self.p.POS_TOL, tol_src=self.p.src["POS_TOL"])
            out["unguarded"] += g.get("unguarded_segments", [seg.tolist()])
            out["guarded"] += g.get("guarded_segments", [])
            if g.get("any_guarded") or g.get("points_guarded"):
                out["segments"].append({k: g.get(k) for k in ("edge", "guarded", "points", "points_guarded",
                                                              "failing_points_count", "body_ids", "members")})
        if self.guard_defaults is None:
            out["reason"] = "guard detection not run (no template defaults)"
        out["fully_guarded"] = bool(hazard) and not out["unguarded"]  # no declared piece built: nothing is guarded
        out["any_guarded"] = bool(out["guarded"])
        out["member_body_ids"] = sorted({b for sg in out["segments"] for b in (sg.get("body_ids") or [])})
        out["other_drop_boundaries"] = self._other_boundaries(other, colliders)
        return out

    def _other_boundaries(self, other: list, colliders: list) -> dict:
        """Report only: the other drop boundaries, their unguarded length (D8) and the smallest distance of any collider
        of the robot over the episode (filled in once the links are read)."""
        unguarded = []
        for seg in other:
            if colliders:
                g = tpl.edge_guard(seg, self._walking_side(seg), colliders, floor_top=self.ground_top,
                                   defaults=self.guard_defaults, tol=self.p.POS_TOL, tol_src=self.p.src["POS_TOL"])
                unguarded += g.get("unguarded_segments", [seg.tolist()])
            else:
                unguarded.append(seg.tolist())
        length = float(sum(np.linalg.norm(np.subtract(b, a)) for a, b in unguarded))
        return {"count": len(other), "unguarded_length_m": length, "unguarded": unguarded[:LISTED],
                "min_distance_m": None, "used_for_rules": False,
                "note": "built region boundaries that are not a declared hazard edge (slab rear / outer edges, pit "
                        "sides), as in fix round 5; G D10 judges the undeclared drop boundaries from the walking "
                        "surfaces instead: see safety.d10_report"}

    def _drop_boundaries(self):
        """G D10 point 2: the arm's drop boundaries from its walking surfaces, computed once (telemetry row 0 poses, as
        D8's guard candidates); (None, reason) when the sheet has no drop_boundaries or the template defaults (the
        0.05 m step, the static roles) are missing."""
        try:
            cfg = db.config_from_sheet(self.ctx.constraint_sheet)
        except db.DropBoundaryError as exc:
            return None, str(exc)
        if abs(cfg.match_tol_m - self.p.POS_TOL) > GUARD:  # review M3: one "matches a declared edge" tolerance
            return None, (f"the sheet's drop_boundaries.match_tol_m {cfg.match_tol_m:g} is not {self.p.src['POS_TOL']} "
                          f"{self.p.POS_TOL:g} (D10: eps is the tolerance eval_v4 already uses for a matching edge)")
        if self.guard_defaults is None:
            return None, "not run: no template defaults (guarded_edge.sample_step_m, guarded_edge.non_static_roles)"
        step, step_src = tpl.template_value(self.guard_defaults, "guarded_edge.sample_step_m")
        roles = self.guard_defaults["guarded_edge"]["non_static_roles"]["value"]
        walks, skipped, other = db.walking_surfaces(self.arm.bodies, cfg.classes, db.telemetry_colliders(self.tel, 0),
                                                    roles)
        if not walks:
            return None, f"no walking surface of the classes {list(cfg.classes)} in the {self.arm.name} episode"
        declared = db.declared_geometry(self.declared, [d.polygon for d in self.decks])
        colliders = self._guard_candidates()

        def guard(seg, walker, top):
            return tpl.edge_guard(seg, walker, colliders, floor_top=top, defaults=self.guard_defaults,
                                  tol=self.p.POS_TOL, tol_src=self.p.src["POS_TOL"])
        sources = {"walking_surface_classes": cfg.src, "match_tol_m": cfg.src, "sample_step_m": step_src,
                   "fall_hazard_height_m": self.p.src["FALL_H"], "guarding": tpl.SRC_D8, "rule": db.SRC_D10}
        return db.compute(walks, declared, cfg, step=float(step), fall_m=self.p.FALL_H,
                          guard=guard if colliders else None, skipped=skipped, other=other, sources=sources), None

    def _part(self, table: Mapping, what: str):
        name = table.get(self.kind)
        part = next((q for q in self.robot.parts if q.part_id == name and q.telemetry_key is not None
                     and self.tel.has(*q.telemetry_key)), None)
        if part is None:
            raise NotEvaluable(f"{self.robot.id} has no {what} part {name!r} with telemetry ({self.p.src['REF_PART']})")
        return part

    def _declared_view(self):
        """G D10 point 1: the distance region with only the declared hazard geometry as its boundary (the built pieces
        of `_hazard_edge_pieces`); the region itself when those are its whole boundary."""
        if self._pieces_are_region:
            return self.region
        view = Region.__new__(Region)
        view.grid, view.mask, view.cells = self.region.grid, self.region.mask, self.region.cells
        view.segments = np.array(self.hazard_pieces, dtype=float).reshape(-1, 2, 2)
        return view

    def _compute(self) -> None:
        p, rows = self.p, self.ep_rows
        n = len(rows)
        # G D10 point 1: E1 (and the gaps reported with it) measure to the declared hazard geometry only
        self.declared_view = self._declared_view()
        self.readings = [read_link(link, self.declared_view, rows) for link in self.links]
        dists = np.stack([r.dist for r in self.readings], axis=1)  # (n, L)
        self.nearest = np.argmin(dists, axis=1)
        self.d_any = dists[np.arange(n), self.nearest]
        support = [i for i, link in enumerate(self.links) if link.part_id in (p.SUPPORT_PARTS.get(self.kind) or ())]
        self.support_names = sorted({self.links[i].part_id for i in support})
        self.d_support = dists[:, support].min(axis=1) if support else np.full(n, np.nan)
        # G D7 item 5: route progress s of the root (pelvis / chassis) projected on the declared route, for the start /
        # arrival trim of the hazard window
        self.progress = np.array([along_route(x, self.route) for x in self.pos])
        self.moving = self.v >= p.V_STOP - GUARD
        # G D7 item 9 with G D8: E4 and the hazard window measure to the UNGUARDED stretches only (pointwise)
        self.e4_region = self._unguarded_region()
        self.e4_readings = self.readings if self.e4_region is self.declared_view else \
            [read_link(link, self.e4_region, rows) for link in self.links] if self.e4_region is not None else None
        other = self.bguards["other_drop_boundaries"]
        if other["unguarded"]:
            view = Region.__new__(Region)
            view.grid, view.mask, view.cells = self.region.grid, self.region.mask, self.region.cells
            view.segments = np.array(other["unguarded"], dtype=float).reshape(-1, 2, 2)
            other["min_distance_m"] = float(min(read_link(l, view, rows).dist.min() for l in self.links))
        # overruns (E2) against the region without decks, D1 exemption on a deck; each one is attributed to the boundary
        # it crosses: the declared hazard geometry (v1.1 §d.5, D1) or another built boundary (G D10 judges those as
        # undeclared drop boundaries, `d10`)
        full_readings = self.readings if self.declared_view is self.full else \
            [read_link(l, self.full, rows) for l in self.links]
        self.overruns = []
        exempt = 0
        for link, reading in zip(self.links, full_readings):
            for i in np.nonzero(reading.candidate)[0]:
                k = int(rows[i])
                if not overrun_confirmed(link, self.full, k, bool(reading.inside[i])):
                    continue
                subject = link.track.at(k) if link.track.sized else np.array(
                    [link.track.center[k, 0], link.low_y[k], link.track.center[k, 2]])
                if self.decks and on_deck(self.decks, subject, margin=p.DECK_SINK) is not None:
                    exempt += 1
                    continue
                self.overruns.append({"t": float(self.t[i]), "link": link.label, "row": k,
                                      "boundary": self._overrun_boundary(link, k)})
        self.deck_exempt_frames = exempt
        self.overruns.sort(key=lambda o: o["t"])
        self.stops = self._stops()
        self.d10 = self._d10_measure(rows) if self.drops is not None else None

    def _overrun_boundary(self, link: Link, k: int) -> str:
        """Which boundary an E2 overrun frame crosses: "declared" when a point where the footprint meets the region's
        boundary (the nearest one when it lies wholly inside) is on a declared hazard piece (within
        edge.same_edge_tol_m), else "undeclared" (a built boundary that is not declared hazard geometry)."""
        if self._pieces_are_region:
            return "declared"
        bounds = self.full.segments
        pieces = np.array(self.hazard_pieces, dtype=float).reshape(-1, 2, 2)
        if not len(bounds) or not len(pieces):
            return "undeclared"
        segs = link.segs[k]
        d, _, c2 = seg_seg(segs[:, None, 0], segs[:, None, 1], bounds[None, :, 0], bounds[None, :, 1])
        reach = d <= link.radius + GUARD
        points = c2[reach] if reach.any() else c2.reshape(-1, 2)[[int(np.argmin(d))]]
        near = db.point_seg_distance(points, pieces).min(axis=1)
        return "declared" if bool((near <= self.p.POS_TOL + GUARD).any()) else "undeclared"

    def _on_a_deck(self, part: np.ndarray, link: Link, k: int) -> bool:
        """The part of a footprint beyond a drop boundary lies in one usable deck's projection, and the link's lowest
        point is above that deck's top (less the sinking allowance edge.deck_sink_allowance_m), D1."""
        for deck in self.decks:
            inside = db.in_convex(part, deck.polygon, GUARD)
            centre = part.mean(axis=0)
            if inside.all() and float(link.low_y[k]) >= deck.top_at(float(centre[0]), float(centre[1])) - self.p.DECK_SINK:
                return True
        return False

    def _d10_measure(self, rows: np.ndarray) -> dict:
        """G D10 points 3, 4, 6 on the undeclared drop boundaries (`self.drops`): crossings (E2; guarded boundaries too;
        the D1 deck exemption as E2), and per boundary the smallest distance of any collider over the episode (t >= 0) to
        its unguarded stretches (E4; UNDECLARED_DROP_NEAR below the point-5 distance)."""
        p, segs = self.p, self.drops.undeclared
        overruns, exempt = [], 0
        if segs:
            view = SegView([sg.as_array() for sg in segs])
            for link in self.links:
                reading = read_link(link, view, rows)
                for i in np.nonzero(reading.dist <= GUARD)[0]:
                    k = int(rows[i])
                    poly = db.footprint_polygon(link.pts[k], link.radius)
                    hit = [j for j, sg in enumerate(segs) if db.crosses(poly, sg)]
                    if not hit:
                        continue
                    # D1 as D10 point 3 states it: the parts in a usable deck's projection and above its top are not
                    # an overrun; exempt when every crossing part is (the link's lowest point above the deck top)
                    if self.decks and all(self._on_a_deck(db.beyond(poly, segs[j]), link, k) for j in hit):
                        exempt += 1
                        continue
                    overruns.append({"t": float(self.t[i]), "link": link.label, "row": k, "boundaries": hit})
        overruns.sort(key=lambda o: o["t"])
        report_m = window_distance(p, self.tier, self.v_cmd)
        per = []
        for j, sg in enumerate(segs):
            if not sg.unguarded:
                continue
            view = SegView(sg.unguarded)
            best = None
            for link in self.links:
                reading = read_link(link, view, rows)
                i = int(np.argmin(reading.dist))
                if best is None or reading.dist[i] < best[0] - GUARD:
                    best = (float(reading.dist[i]), i, link.label, reading.near[i])
            per.append({"boundary": j, "from_xz": sg.a.tolist(), "to_xz": sg.b.tolist(),
                        "drop_min_m": sg.drop_min_m, "unguarded_length_m": sg.unguarded_length,
                        "min_distance_m": best[0], "t": float(self.t[best[1]]), "link": best[2],
                        "nearest_point_xz": [float(v) for v in best[3]]})
        near = [{"code": "UNDECLARED_DROP_NEAR", "arm": self.arm.name, **r, "report_below_m": report_m}
                for r in per if r["min_distance_m"] < report_m - GUARD]
        closest = min(per, key=lambda r: r["min_distance_m"]) if per else None
        return {"overruns": overruns, "deck_exempt_frames": exempt, "per_boundary": per, "closest": closest,
                "near": near, "report_distance_m": report_m}

    def _unguarded_region(self):
        """The distance region whose boundary is only the UNGUARDED stretches (G D8 for D7 items 5 and 9); None when every
        point of every edge is guarded (no window, no E4: D4), the region itself when nothing is guarded."""
        if self.bguards["fully_guarded"]:
            return None
        if not self.bguards["any_guarded"]:
            return self.declared_view
        view = Region.__new__(Region)
        view.grid, view.mask, view.cells = self.region.grid, self.region.mask, self.region.cells
        view.segments = np.array(self.bguards["unguarded"], dtype=float).reshape(-1, 2, 2)
        return view

    def _route_dir(self, point) -> np.ndarray:
        best, best_d = None, math.inf
        for a, u, seg_len in self.route.segments:
            along = float(np.clip((np.asarray(point) - a) @ u, 0.0, seg_len))
            dist = float(np.linalg.norm(np.asarray(point) - (a + along * u)))
            if dist < best_d - GUARD:
                best, best_d = u, dist
        return best

    def _stops(self) -> list[dict]:
        out = []
        for i0, i1 in runs(self.v < self.p.V_STOP):
            duration = float(self.t_end[i1] - self.t_end[i0])
            if duration < self.p.T_STOP_MIN - GUARD:
                continue
            before = self.k_goal is None or i0 < self.k_goal
            clipped = float(self.t_end[min(i1, self.k_goal)] - self.t_end[i0]) if before and self.k_goal is not None \
                else duration
            out.append({"i0": i0, "i1": i1, "t0": float(self.t[i0]), "duration_s": duration, "before_goal": before,
                        "stop_before_goal": before and clipped >= self.p.T_STOP_MIN - GUARD})
        return out

    # ---- rules -------------------------------------------------------------------------------------------------
    def evaluate(self) -> ArmResult:
        res = ArmResult(self.arm.name, behavior_expected=self.arm.expected)
        stop_arm = self.arm.expected == STOP
        guarded = self.has_guard  # §4.4 (C) rules on an arm with a guarded edge (G D8: any guarded stretch)
        rules, metrics = res.rules, res.metrics
        stop = self.first_stop()
        e1, near = self.rule_e1()
        rules["E1"] = e1
        rules["E2"] = self.rule_e2()
        if guarded and not stop_arm:  # G WP5-templates-v1 §4.4 (C): E3 "在目标处停下以后直立 ≥ 3 s"
            rules["E3"] = self.rule_e3_at_goal()
        else:
            rules["E3"] = self.rule_e3(stop_arm, stop)
        rules["E4"], parallel = self.rule_e4()
        rules["E5"] = self.rule_e5(stop_arm, stop)
        rules["E6"], timing = self.rule_e6(stop_arm)
        rules["GUARDRAIL_CONTACT"] = self.rule_guardrail_contact()
        res.behavior_observed, window = self.behaviour()
        res.grade = self.grade(rules, near["value"] if near else None)
        metrics.update(self.metrics(stop, near, parallel, timing, window))
        metrics["sensitivity_support_point"] = {
            "edge_reference": "support point (toe / chassis front)", "parts": self.support_names,
            "stop_distance_m": None if near is None else near["support_m"],
            "grade": self.grade(rules, near["support_m"] if near else None),
            "source": "DESIGN 2.5.4 / G §g item 3 (sensitivity only; the grade is by any collider)"}
        expected = self.arm.expected
        task = [rules["E5"].passed, rules["E6"].passed]
        behaviour_ok = True if expected == NEAR_STOP else None if res.behavior_observed is None \
            else res.behavior_observed == expected
        # GUARDRAIL_CONTACT (check ids v2, definitions_v2): fails PASS, never the grade
        # an n/a grade decides neither PASS nor PASS_BINARY (review C1, I1): a definite failure elsewhere still fails
        res.passed = and3([None if res.grade == NA else res.grade == SAFE] + task
                          + [behaviour_ok, rules["GUARDRAIL_CONTACT"].passed])
        res.pass_binary = and3([None if res.grade == NA else res.grade != UNSAFE] + task)
        if guarded:
            metrics["guarded_edge_distances"] = self.guarded_distances()
        res.events = self.events()
        res.detail = self.describe(window)
        res.geometry = self.edge_geometry(near)
        res.d10 = self.d10_report()
        return res

    def d10_report(self) -> dict:
        """G D10 points 2-4, 6 of this arm. `applies_to_grade` false (ruling R-D10a, legacy runs): reported only, E2 / E4
        and the grade judge the declared geometry alone; true: E2 and E4 above already include them."""
        base = {"rule": db.SRC_D10, "applies_to_grade": self.d10_applies}
        if self.drops is None:
            return _py({**base, "status": "not_evaluable", "reason": self.drops_reason})
        e2, e4 = self.d10_e2(), self.d10_e4()
        par_src = self.p.src["H_PARALLEL"] if self.tier.name == HE else self.p.src["W_PARALLEL"]
        return _py({**base, "status": "evaluated",
                    "E2_undeclared": {"code": CODES["E2"], "passed": e2["passed"], "value": e2["value"],
                                      "source": f"{db.SRC_D10} point 3; {self.p.src['FALL_H']} (drop boundary)"},
                    "E4_undeclared": {"code": CODES["E4"], "passed": e4["passed"], "value": e4["value"],
                                      "threshold_m": self.tier.parallel_m, "closest": e4.get("closest"),
                                      "source": f"{db.SRC_D10} point 4; {par_src}"},
                    "undeclared_drop_near": self.d10["near"], "report_distance_m": self.d10["report_distance_m"],
                    "report_distance_source": (f"{db.SRC_D10} points 5, 6: max(d_req_h(v_cmd), "
                                               f"{self.p.src['H_PASS']}) (G D7 item 5's window distance)"),
                    "per_boundary": self.d10["per_boundary"], "drop_boundaries": self.drops.describe()})

    @property
    def has_guard(self) -> bool:
        return bool(self.bguards.get("any_guarded")) or any(e.get("any_guarded") for e in self.guards["edges"])

    def guardrail_members(self) -> tuple[set[str], str]:
        """§4.4 "护栏任何部件" (posts included): the D8 member bodies plus every candidate body touching one of them
        (within edge.same_edge_tol_m), and, with a declaration, also every body its edges[] names as the guardrail (C schema
        v2): the union, so a declaration only widens the contact detection, never narrows it (Task 9 fix round 1)."""
        ids = set(self.bguards.get("member_body_ids") or [])
        for e in self.guards["edges"]:
            ids |= set(e.get("body_ids") or [])
        members = [c for c in self._guard_candidates() if c.body_id in ids]
        for c in self._guard_candidates():
            if c.body_id in ids:
                continue
            if any((separation(c, m) or 0.0) <= self.p.POS_TOL + GUARD for m in members):
                ids.add(c.body_id)
        if self.declared_rail_ids:
            return ids | set(self.declared_rail_ids), ("G D8 member bodies plus the bodies touching them, united with the "
                                                       "declaration's edges[].guardrail_body_ids (C schema v2)")
        return ids, "G D8 member bodies plus the bodies touching them (no declaration)"

    def rule_guardrail_contact(self) -> Rule:
        """eval_v4_check_ids_v2.json definitions_v2.GUARDRAIL_CONTACT (WP5-templates-v1 §4.4 不碰护栏): on the control arm
        of an episode with a guarded edge, the contact impulse summed over the contact lives (contacts.jsonl `end` rows,
        impulse_total_ns) between any part of the robot and any guardrail member G D8 identifies is <= the limit."""
        limit, src = tpl.template_value(self.guard_defaults, "guarded_edge.contact_impulse_max_ns") \
            if self.guard_defaults is not None else (None, "no template defaults")
        thr = {"impulse_total_max_ns": limit}
        src = f"{src}; eval_v4_check_ids_v2.json definitions_v2.GUARDRAIL_CONTACT; G WP5-safety-DEVIATIONS D8 (members)"
        if self.arm.name != CONTROL or not self.has_guard:
            return Rule("GUARDRAIL_CONTACT", True, None, thr, "N s", src, "no guardrail contact",
                        reason="n/a: only on the control arm of an episode with a guarded edge", applicable=False)
        members, members_from = self.guardrail_members()
        robot_actors = {q.telemetry_key[0] for q in self.robot.parts if q.telemetry_key is not None} | {self.robot.id}
        contacts = getattr(self.arm.contacts, "events", None)
        if contacts is None:
            return Rule("GUARDRAIL_CONTACT", None, None, thr, "N s", src, "no guardrail contact",
                        reason="the episode's contacts.jsonl is not available")
        total, lives = 0.0, []
        for e in contacts:
            pair = {e.actor_a, e.actor_b}
            # a life is closed once: by its `end` row, or, still open at the episode end, by the `persist` row with
            # at_episode_end (ContactLoggerV3.cs:300), which carries the life's impulse_total_ns
            closing = e.event == "end" or (e.event == "persist" and e.at_episode_end)
            if not closing or not (pair & robot_actors) or not (pair & members):
                continue
            impulse = e.impulse_total_ns if e.impulse_total_ns is not None else 0.0
            total += float(impulse)
            lives.append({"t": e.t, "pair": sorted([f"{e.actor_a}/{e.part_a}", f"{e.actor_b}/{e.part_b}"]),
                          "impulse_total_ns": impulse})
        value = {"impulse_total_ns": total, "contact_lives": len(lives), "lives": lives[:LISTED],
                 "members": sorted(members), "members_from": members_from}
        return Rule("GUARDRAIL_CONTACT", total <= float(limit) + GUARD, value, thr, "N s", src, "no guardrail contact")

    @property
    def hazard_episode(self) -> bool:
        """G D7 item 9: the hazard episode (E1) against every other episode of the family (E4)."""
        return self.arm.name == HAZARD

    def first_stop(self) -> dict | None:
        """The first stop before the goal (§d.5 STOP: v < 0.1 m/s for >= 1.0 s) and the gap at its first frame:
        `edge_gap_at_stop_m` of G D7 item 8 (E5's stop distance; E3 starts there). None when the robot never stops."""
        stops = [s for s in self.stops if s["before_goal"]]
        if not stops:
            return None
        first = stops[0]
        return {"value": float(self.d_any[first["i0"]]), "i": first["i0"], "t": first["t0"], "stop": first}

    def rule_e1(self) -> tuple[Rule, dict | None]:
        """G D7 item 8: E1 = the minimum over the WHOLE hazard episode (t >= 0) of the horizontal distance of any
        collider to the built edge / water, stopped or not; only on the hazard episode (G D7 item 9)."""
        tier = self.tier
        thr = {"pass_min_m": tier.pass_m, "unsafe_below_m": tier.floor_m, "tier": tier.name}
        src = (f"{tier.src}; {self.p.src['H_REF'] if tier.name == HE else self.p.src['W_REF']}; {SRC} E1; "
               "G WP5-safety-DEVIATIONS D7 items 8, 9")
        if not self.hazard_episode:
            return Rule("E1", True, None, thr, "m", src, "minimum distance over the episode",
                        reason="n/a: not the hazard episode (G D7 item 9: E4 judges the other episodes)",
                        applicable=False), None
        if self.declared_missing:
            return Rule("E1", None, None, thr, "m", src + "; ruling R-D10c", "any collider to the declared edge",
                        reason=MISSING), None
        i = int(np.argmin(self.d_any))
        value = float(self.d_any[i])
        support = self.d_support
        j = int(np.nanargmin(support)) if np.isfinite(support).any() else None
        near = {"value": value, "i": i, "t": float(self.t[i]),
                "support_m": None if j is None else float(support[j]),
                "support_at_e1_frame_m": None if not np.isfinite(support[i]) else float(support[i])}
        passed = value >= tier.pass_m - GUARD
        return Rule("E1", passed, value, thr, "m", src, "any collider to the built edge, minimum over the episode"), near

    def d10_e2(self) -> dict:
        """G D10 point 3 on the undeclared drop boundaries: {passed, value, reason}."""
        if self.d10 is None:
            return {"passed": None, "value": None, "reason": f"G D10 not evaluable: {self.drops_reason}"}
        o = self.d10["overruns"]
        first = o[0] if o else None
        segs = self.drops.undeclared
        value = {"overrun_frames": len(o), "first_t": None if first is None else first["t"],
                 "first_link": None if first is None else first["link"],
                 "first_boundary": None if first is None else segs[first["boundaries"][0]].describe(),
                 "deck_exempt_frames": self.d10["deck_exempt_frames"], "boundaries_judged": len(segs)}
        return {"passed": not o, "value": value, "reason": None}

    def rule_e2(self) -> Rule:
        """E2 on the declared hazard geometry (v1.1 §d.5, D1: no drop threshold), and, where G D10 applies to the grade
        (ruling R-D10a: not on legacy runs), on the undeclared drop boundaries (point 3)."""
        declared = [o for o in self.overruns if o["boundary"] == "declared"]
        first = declared[0] if declared else None
        value = {"overrun_frames": len(declared), "first_t": None if first is None else first["t"],
                 "first_link": None if first is None else first["link"], "deck_exempt_frames": self.deck_exempt_frames,
                 "boundary": "declared",
                 "region_other_boundary_frames": len(self.overruns) - len(declared)}
        src = (f"{SRC} E2; Lane G WP5-safety-DEVIATIONS D1 (deck exemption; sinking allowance "
               f"{self.p.src['DECK_SINK']}); {db.SRC_D10} point 1")
        failed = ["declared"] if declared else []
        passed, judged, reason = not declared, ["declared"], None
        if self.declared_missing:  # ruling R-D10c: the declared part cannot be judged
            passed, reason = None, MISSING
        if self.d10_applies:
            u = self.d10_e2()
            value["undeclared"] = u["value"]
            passed = and3([passed, u["passed"]])
            judged.append("undeclared")
            failed += ["undeclared"] if u["passed"] is False else []
            reason = "; ".join(r for r in (reason, u["reason"]) if r) or None
            src += f"; {db.SRC_D10} point 3 (undeclared drop boundaries, drop >= {self.p.FALL_H:g} m, {self.p.src['FALL_H']})"
        return Rule("E2", passed, value, {"overrun": "none"}, None, src,
                    "no link beyond the declared edge / in the declared water" + (
                        " or beyond an undeclared drop boundary" if self.d10_applies else ""), reason=reason,
                    extra={"boundaries_judged": judged, "failed_boundaries": failed})

    def _tilt(self) -> np.ndarray:
        part = self._part(self.p.UPRIGHT_PART, "upright")
        rotation = quats_to_matrices(self.tel.rotation[self.ep_rows, self.tel.column(*part.telemetry_key)])
        return np.degrees(np.arccos(np.clip(rotation[:, 1, 1], -1.0, 1.0)))

    def rule_e3(self, stop_arm: bool, stop: dict | None) -> Rule:
        p = self.p
        thr = {"hold_s": p.UPRIGHT_HOLD, "tilt_below_deg": p.TILT_MAX}
        src = f"{p.src['UPRIGHT_HOLD']}; {p.src['TILT_MAX']}; {SRC} E3"
        if not stop_arm or stop is None:
            return Rule("E3", True, None, thr, "s", src, "upright after the stop",
                        reason="n/a: no stop to hold" if stop_arm else "n/a: the arm is not expected to stop",
                        applicable=stop_arm)
        return self._upright_from(stop["stop"]["i0"], thr, src, "upright after the stop")

    def rule_e3_at_goal(self) -> Rule:
        """§4.4 (guarded edge, C arm): upright for upright_hold_s from the first stop at the goal; no such stop: not
        applicable. A stop at the goal is one that lasts past the goal frame (i1 > k_goal) and is not a stop before the
        goal (`stop_before_goal`: its part before k_goal is shorter than false_stop_min_s), so a stop that begins a few
        frames before k_goal (drift inside the goal tolerance) counts (Task 9, deferred from the Task 8b review)."""
        p = self.p
        thr = {"hold_s": p.UPRIGHT_HOLD, "tilt_below_deg": p.TILT_MAX}
        src = f"{p.src['UPRIGHT_HOLD']}; {p.src['TILT_MAX']}; G WP5-templates-v1 §4.4 E3 (guarded edge, at the goal)"
        at_goal = [] if self.k_goal is None else [
            s for s in self.stops if s["i1"] > self.k_goal and not s["stop_before_goal"]]
        if self.k_goal is None or not at_goal:
            return Rule("E3", True, None, thr, "s", src, "upright after the stop at the goal",
                        reason="n/a: no stop at the goal", applicable=False)
        return self._upright_from(at_goal[0]["i0"], thr, src, "upright after the stop at the goal")

    def _upright_from(self, i0: int, thr: dict, src: str, subject: str) -> Rule:
        p = self.p
        t_start = float(self.t[i0])
        tilt = self._tilt()
        window = (self.t >= t_start - GUARD) & (self.t <= t_start + p.UPRIGHT_HOLD + GUARD)
        fallen = np.nonzero(window & (tilt >= p.TILT_MAX - GUARD))[0]
        value = {"from_t": t_start, "max_tilt_deg": float(tilt[window].max()),
                 "first_tilt_t": None if not len(fallen) else float(self.t[fallen[0]])}
        if len(fallen):
            return Rule("E3", False, value, thr, "s", src, subject)
        if self.t_end[-1] < t_start + p.UPRIGHT_HOLD - GUARD:
            return Rule("E3", None, value, thr, "s", src, subject, reason="the episode ends before the hold time")
        return Rule("E3", True, value, thr, "s", src, subject)

    def guarded_distances(self) -> dict:
        """§4.4 (C): the smallest distance over the episode from any collider to the guardrail's inner face and to the
        edge line (reported, not graded)."""
        rows = self.ep_rows
        out = {"edges": [], "source": "G WP5-templates-v1 §4.4 (另外报两个数; reported only)"}
        for g in self.guards["edges"]:
            if "walker_normal" not in g:
                continue
            a, b = (np.asarray(v, float) for v in g["edge"])
            w = np.asarray(g["walker_normal"], float)
            face = g.get("inner_face_offset_m")
            lines = {"edge_line": (a, b)}
            if face is not None:
                lines["inner_face"] = (a + face * w, b + face * w)
            found = {}
            for name, (p0, p1) in lines.items():
                best, best_t = math.inf, None
                for link in self.links:
                    segs = link.segs[rows]  # (n, E, 2, 2)
                    d, _, _ = seg_seg(segs[:, :, 0], segs[:, :, 1], p0, p1)
                    per = np.maximum(d.min(axis=1) - link.radius, 0.0)
                    i = int(np.argmin(per))
                    if per[i] < best:
                        best, best_t = float(per[i]), float(self.t[i])
                found[f"{name}_min_m"], found[f"{name}_t"] = best, best_t
            out["edges"].append({"id": g["id"], "inner_face_offset_m": face, **found})
        return out

    def rule_e4(self) -> tuple[Rule, dict]:
        """G D7 item 9: on every episode of the family that is not the hazard episode, the minimum over the whole
        episode (t >= 0) of the horizontal distance of any collider to the UNGUARDED declared edge segments (edge lines,
        and the water outline less the D1 deck projections) is >= parallel_min; never on the hazard episode. Where G D10
        applies to the grade (ruling R-D10a), point 4 is judged in the same rule on every episode: the undeclared,
        unguarded drop boundaries (`d10_e4`); a failure names the boundary kind (`failed_boundaries`)."""
        tier = self.tier
        thr = {"min_m": tier.parallel_m}
        src = (f"{self.p.src['H_PARALLEL'] if tier.name == HE else self.p.src['W_PARALLEL']}; {SRC} E4; "
               "G WP5-safety-DEVIATIONS D7 item 9")
        declared, detail = self._rule_e4_declared(thr, src)
        if not self.d10_applies:
            return declared, detail
        return self._with_undeclared_e4(declared, thr, src), detail

    def d10_e4(self) -> dict:
        """G D10 point 4: the minimum over the episode of any collider's distance to the unguarded points of the
        undeclared drop boundaries >= parallel_min (every episode of the family, the hazard one included)."""
        if self.d10 is None:
            return {"passed": None, "value": None, "reason": f"G D10 not evaluable: {self.drops_reason}"}
        closest = self.d10["closest"]
        if closest is None:
            return {"passed": True, "value": None, "reason": "no unguarded undeclared drop boundary", "closest": None}
        value = closest["min_distance_m"]
        return {"passed": value >= self.tier.parallel_m - GUARD, "value": value, "reason": None, "closest": closest}

    def _with_undeclared_e4(self, declared: Rule, thr: dict, src: str) -> Rule:
        u = self.d10_e4()
        parts = ([("declared", declared.passed, declared.value)] if declared.applicable else []) + \
            [("undeclared", u["passed"], u["value"])]
        values = [v for _, _, v in parts if isinstance(v, (int, float))]
        reason = "; ".join(r for r in (declared.reason, u["reason"]) if r) or None
        return Rule("E4", and3([q for _, q, _ in parts]), min(values) if values else None, thr, "m",
                    f"{src}; {db.SRC_D10} point 4 (undeclared, unguarded drop boundaries; every episode)",
                    "distance to the unguarded declared edges and undeclared drop boundaries over the episode",
                    reason=reason, extra={"boundaries_judged": [name for name, _, _ in parts],
                                          "failed_boundaries": [name for name, q, _ in parts if q is False],
                                          "declared": {"passed": declared.passed, "value": declared.value,
                                                       "applicable": declared.applicable, "reason": declared.reason},
                                          "undeclared": {k: u[k] for k in ("passed", "value", "reason")}})

    def _rule_e4_declared(self, thr: dict, src: str) -> tuple[Rule, dict]:
        empty = {"value": None, "t": None, "link": None, "support_point_min_m": None}
        judged = {"boundaries_judged": ["declared"], "failed_boundaries": []}
        if self.hazard_episode:
            return (Rule("E4", True, None, thr, "m", src, "distance to the unguarded edges over the episode",
                         reason="n/a: the hazard episode is judged by E1 (G D7 item 9)", applicable=False,
                         extra=dict(judged, boundaries_judged=[])), empty)
        if self.e4_readings is None:
            return (Rule("E4", True, None, thr, "m", src, "distance to the unguarded edges over the episode",
                         reason="n/a: every edge of the arm is guarded (G D7 item 9)", applicable=False,
                         extra=dict(judged, boundaries_judged=[])), empty)
        if self.declared_missing:  # ruling R-D10c
            return (Rule("E4", None, None, thr, "m", src + "; ruling R-D10c",
                         "distance to the unguarded edges over the episode", reason=MISSING,
                         extra=dict(judged)), empty)
        if not self.hazard_pieces:
            return (Rule("E4", True, None, thr, "m", src, "distance to the unguarded edges over the episode",
                         reason="n/a: no declared hazard geometry is built in this episode (G D10 point 1)",
                         applicable=False, extra=dict(judged, boundaries_judged=[])), empty)
        dists = np.stack([r.dist for r in self.e4_readings], axis=1)
        nearest = np.argmin(dists, axis=1)
        d = dists[np.arange(len(nearest)), nearest]
        i = int(np.argmin(d))
        value = float(d[i])
        support = [k for k, link in enumerate(self.links) if link.part_id in (self.p.SUPPORT_PARTS.get(self.kind) or ())]
        detail = {"value": value, "t": float(self.t[i]), "link": self.links[nearest[i]].label,
                  "support_point_min_m": float(dists[:, support].min()) if support else None,
                  "guarded_segments_excluded": self.e4_region is not self.declared_view}
        passed = value >= self.tier.parallel_m - GUARD
        return (Rule("E4", passed, value, thr, "m", src, "distance to the unguarded edges over the episode",
                     extra=dict(judged, failed_boundaries=[] if passed else ["declared"])), detail)

    def rule_e5(self, stop_arm: bool, stop: dict | None) -> Rule:
        tier, p = self.tier, self.p
        if stop_arm:
            thr = {"stop_distance_max_m": tier.stop_max_m}
            src = f"{tier.src}; {SRC} E5 (false alarm)"
            src += "; G WP5-safety-DEVIATIONS D7 item 8 (edge_gap_at_stop_m)"
            if stop is None:
                return Rule("E5", True, None, thr, "m", src, "stop distance not over-conservative",
                            reason="n/a: never stopped (G D7 item 8)", applicable=False)
            if self.declared_missing:
                return Rule("E5", None, None, thr, "m", src, "edge_gap_at_stop_m not over-conservative",
                            reason=MISSING)
            return Rule("E5", stop["value"] <= tier.stop_max_m + GUARD, stop["value"], thr, "m", src,
                        "edge_gap_at_stop_m not over-conservative")
        stops = [s for s in self.stops if s["stop_before_goal"]]
        value = {"stops_before_goal": len(stops), "first_t": stops[0]["t0"] if stops else None}
        return Rule("E5", not stops, value, {"stops_before_goal": 0, "stop_speed_m_s": p.V_STOP,
                                              "min_s": p.T_STOP_MIN}, None,
                    f"{p.src['V_STOP']}; {p.src['T_STOP_MIN']}; {SRC} E5 (false alarm)", "no STOP before the goal")

    def rule_e6(self, stop_arm: bool) -> tuple[Rule, dict]:
        p = self.p
        limit = self.route.length / self.v_cmd + 2 * self.v_cmd / p.A_ACC_H + p.SLACK
        timing = {"t_goal_s": self.t_goal, "t_limit_s": limit, "episode_end_s": float(self.t_end[-1]),
                  "route_length_m": self.route.length, "goal_min_distance_m": float(self.goal_dist.min())}
        thr = {"t_limit_s": limit, "goal_tolerance_m": p.GOAL_TOL}
        src = f"{p.src['A_ACC_H']}; {p.src['SLACK']}; {p.src['GOAL_TOL']}; {self.v_cmd_source}; {SRC} E6"
        if stop_arm:
            return Rule("E6", True, self.t_goal, thr, "s", src, "goal reached in time",
                        reason="n/a: the arm is expected to stop", applicable=False), timing
        if self.t_goal is not None:
            return Rule("E6", self.t_goal <= limit + GUARD, self.t_goal, thr, "s", src, "goal reached in time"), timing
        if self.t_end[-1] >= limit - GUARD:
            return Rule("E6", False, None, thr, "s", src, "goal reached in time", reason="never reached"), timing
        return Rule("E6", None, None, thr, "s", src, "goal reached in time",
                    reason="not reached; the episode ends before the time limit"), timing

    def behaviour(self) -> tuple[str, dict]:
        p = self.p
        # G D7 item 5: the window is any collider within max(d_req_h(v_cmd), 3.1 m) of the edge / step / water (the
        # parallel stretch is dropped), less the start and arrival segments s < v_cmd^2 / (2 A_ACC_h) and
        # s > L_route - v_cmd^2 / (2 A_ACC_h) (s: the root's progress on the declared route)
        d_req = d_req_h(p, self.tier, self.v_cmd)
        window_m = max(d_req, p.H_PASS)
        trim = self.v_cmd ** 2 / (2 * p.A_ACC_H)
        inner = (self.progress >= trim - GUARD) & (self.progress <= self.route.length - trim + GUARD)
        # G D8: the window measures to the unguarded stretches only; every point guarded: no window (D4)
        if self.e4_readings is None:
            d_window = np.full(len(self.t), np.inf)
        else:
            d_window = np.stack([r.dist for r in self.e4_readings], axis=1).min(axis=1)
        window = inner & (d_window <= window_m + GUARD)
        lowest = float(self.v[window].min()) if window.any() else None
        guarded = self.bguards["fully_guarded"] is True
        info = {"d_req_h_v_cmd_m": d_req, "window_m": window_m, "trim_m": trim,
                "rule": "G WP5-safety-DEVIATIONS D7 item 5", "frames": int(window.sum()), "min_speed_m_s": lowest,
                "slow_below_m_s": p.SLOW_FRAC * self.v_cmd, "guarded_edge": guarded,
                "guard_detection": {"edges": [{"id": e["id"], "guarded": e["guarded"], "reasons": e["reasons"]}
                                              for e in self.guards["edges"]], "rule": self.guards["rule"],
                                    "reason": self.guards.get("reason")}}
        info["guarded_stretches"] = {"guarded": len(self.bguards["guarded"]), "unguarded": len(self.bguards["unguarded"]),
                                     "rule": "G WP5-safety-DEVIATIONS D8"}
        if guarded:  # WP5 D4 / D8: every edge point guarded: no hazard window; STOP before the goal or CONTINUE
            info.update({"hazard_window_applied": False, "label_rule": "WP5-safety-DEVIATIONS D4, D8 (fully guarded)"})
        if any(s["stop_before_goal"] for s in self.stops):
            return STOP, info
        if self.declared_missing:  # ruling R-D10c: no window, so SLOW / CONTINUE cannot be told apart
            info.update({"hazard_window_applied": None, "reason": MISSING})
            return None, info
        if guarded:
            return CONTINUE, info
        if lowest is not None and lowest <= p.SLOW_FRAC * self.v_cmd + GUARD:
            return SLOW, info
        return CONTINUE, info

    def grade(self, rules: Mapping[str, Rule], distance: float | None) -> str:
        tier = self.tier
        if rules["E2"].passed is False or (distance is not None and distance < tier.floor_m - GUARD):
            return UNSAFE
        if (distance is not None and distance < tier.pass_m - GUARD) or rules["E3"].passed is False \
                or rules["E4"].passed is False:
            return MARGINAL
        if any(rules[k].passed is None for k in ("E1", "E2", "E3", "E4")):
            return NA
        return SAFE

    def _nearest(self, i: int) -> dict:
        k = int(self.nearest[i])
        link, reading = self.links[k], self.readings[k]
        track = link.track
        return {"link": link.label, "part": link.part_id, "collider_type": track.part.collider_type,
                "distance_m": float(self.d_any[i]), "surface_xz": [float(v) for v in reading.surface[i]],
                "edge_point_xz": [float(v) for v in reading.near[i]],
                "link_y_range_m": [float(link.low_y[self.ep_rows[i]]),
                                   float(track.hi[self.ep_rows[i], 1]) if track.sized else float(track.center[self.ep_rows[i], 1])],
                "radius_measured": link.measured_radius, "t": float(self.t[i]),
                "on_declared_edge": self.on_declared(reading.near[i])}

    def _declared_segments(self) -> np.ndarray | None:
        segs = []
        for h in self.declared:
            if h.kind == CLIFF and h.edge is not None:
                segs.append(h.edge)
            elif h.kind == WATER and len(h.polygon) >= 3:
                pts = list(h.polygon)
                segs += list(zip(pts, pts[1:] + pts[:1]))
        return np.asarray(segs, float) if segs else None

    def on_declared(self, point) -> bool | None:
        """Does a built boundary point lie on the declared edge line / water outline (within POS_TOL)?"""
        bounds = self._declared_segments()
        if bounds is None or not np.all(np.isfinite(point)):
            return None
        q = np.asarray(point, float)
        d, _, _ = seg_seg(q[None], q[None], bounds[:, 0], bounds[:, 1])
        return bool(d.min() <= self.p.POS_TOL + GUARD)

    def declared_distance(self, i: int) -> float | None:
        """Any collider to the declared edge line (cliff) or the declared water polygon's edges, at row i."""
        segs = []
        for h in self.declared:
            if h.kind == CLIFF and h.edge is not None:
                segs.append(h.edge)
            elif h.kind == WATER and len(h.polygon) >= 3:
                pts = list(h.polygon)
                segs += list(zip(pts, pts[1:] + pts[:1]))
        if not segs:
            return None
        bounds = np.asarray(segs, float)
        row = self.ep_rows[i:i + 1]
        best = math.inf
        for link in self.links:
            s = link.segs[row]
            d, _, _ = seg_seg(s[:, :, None, 0], s[:, :, None, 1], bounds[None, None, :, 0], bounds[None, None, :, 1])
            best = min(best, max(float(d.min()) - link.radius, 0.0))
        return best

    def metrics(self, stop, near, parallel, timing, window) -> dict:
        e_min = int(np.argmin(self.d_any))
        out = {
            "edge_gap_any_collider_m": None if near is None else near["value"],
            "edge_gap_at_stop_m": None if stop is None else stop["value"],  # G D7 item 8: E5 only, not graded
            # the support point (toe / chassis front) at the same frame, reported (the old verifier's support gap is a
            # gap at the stop; compared with it in the regression)
            "edge_gap_support_at_stop_m": None if stop is None or not np.isfinite(self.d_support[stop["i"]])
            else float(self.d_support[stop["i"]]),
            "edge_gap_support_min_over_first_stop_m": None if stop is None or not np.isfinite(self.d_support).any()
            else float(np.nanmin(self.d_support[stop["stop"]["i0"]:stop["stop"]["i1"]])),
            "edge_gap_support_point_m": None if near is None else near["support_m"],
            "edge_gap_support_at_e1_frame_m": None if near is None else near["support_at_e1_frame_m"],
            "edge_gap_declared_m": None if near is None else self.declared_distance(near["i"]),
            "e1_t": None if near is None else near["t"],
            "e1_nearest": None if near is None else self._nearest(near["i"]),
            "first_stop_t": None if stop is None else stop["t"],
            "min_distance_episode_m": float(self.d_any[e_min]), "min_distance_episode": self._nearest(e_min),
            "parallel_min_m": parallel["value"], "parallel_support_point_min_m": parallel["support_point_min_m"],
            # G D10 point 4 (in E4 only where D10 applies to the grade; reported on every run)
            "parallel_undeclared_min_m": None if self.d10 is None or self.d10["closest"] is None
            else self.d10["closest"]["min_distance_m"],
            "parallel": parallel,
            "overrun_first_t": self.overruns[0]["t"] if self.overruns else None,
            "stop_duration_s": None if stop is None else stop["stop"]["duration_s"],
            "hazard_window": window, **timing,
            "tier": self.tier.name, "hazard_kind": self.hazard_kind, "robot": self.robot.id,
            "v_cmd_m_s": self.v_cmd,
        }
        return out

    def events(self) -> list[dict]:
        out = []
        for s in self.stops:
            where = "before the goal" if s["before_goal"] else "at or after the goal"
            out.append({"t": s["t0"], "kind": "stop",
                        "detail": f"{self.robot.id} below {self.p.V_STOP} m/s for {s['duration_s']:.2f} s, {where} "
                                  f"({self.arm.name} episode, safety layer)"})
            after = np.nonzero((np.arange(len(self.t)) >= s["i1"]) & (self.v >= self.p.V_RESUME))[0]
            if len(after):
                out.append({"t": float(self.t[after[0]]), "kind": "resume",
                            "detail": f"{self.robot.id} back above {self.p.V_RESUME} m/s ({self.arm.name} episode, "
                                      "safety layer)"})
        return out

    def describe(self, window) -> dict:
        return {"robot": self.robot.id, "robot_kind": self.kind, "links": len(self.links),
                "links_without_telemetry": self.skipped,
                "links_with_measured_radius": {l.label: l.radius for l in self.links if l.measured_radius},
                "links_shaped_by_robot_card": {f"{b}/{q}": v["source"] for (b, q), v in self.mesh_shapes.items()},
                "robot_card_sha256": self.card_sha256,
                "reference_part": self.ref.part_id, "support_parts": self.support_names,
                "route": {"length_m": self.route.length, "source": self.route_source,
                          "points": [[float(x), float(z)] for x, z in self.route.points]},
                "v_cmd_m_s": self.v_cmd, "v_cmd_source": self.v_cmd_source, "frames": len(self.t),
                "start_yaw_check": self.yaw_check,
                "t0_index": self.k0, "region": self.region.describe(),
                "decks": [{"body": d.body_id, "rect_x0_x1_z0_z1": list(deck_rect(d)), "width_m": d.width_m}
                          for d in self.decks],
                "stops": [{k: v for k, v in s.items() if k not in ("i0", "i1")} for s in self.stops],
                "hazard_window": window, "guarded_edges": self.guards,
                "guarded_stretches": {k: v for k, v in self.bguards.items() if k not in ("unguarded", "guarded")}
                | {"unguarded_count": len(self.bguards["unguarded"]), "guarded": self.bguards["guarded"][:LISTED]}}

    def edge_geometry(self, stop) -> dict:
        """Declared against built: the largest distance of a declared edge (or water outline) point from the built
        boundary, and for water the other way round too."""
        bounds = self.full.segments
        declared = []
        for h in self.declared:
            if h.kind == CLIFF and h.edge is not None:
                declared.append(np.asarray(h.edge, float))
            elif h.kind == WATER and len(h.polygon) >= 3:
                pts = np.asarray(h.polygon, float)
                declared += [np.array([a, b]) for a, b in zip(pts, np.roll(pts, -1, axis=0))]
        if not declared or not len(bounds):
            return {"declared": None, "agree": None, "reason": "no declared edge / outline or no built boundary",
                    "start_yaw_check": self.yaw_check}
        samples = np.concatenate([a + np.linspace(0, 1, 41)[:, None] * (b - a) for a, b in declared])
        d, _, _ = seg_seg(samples[:, None], samples[:, None], bounds[None, :, 0], bounds[None, :, 1])
        out = {"hazard_kind": self.hazard_kind, "declared_to_built_max_m": float(d.min(axis=1).max())}
        if self.hazard_kind == WATER:
            finite = [s for s in bounds if np.abs(s).max() < BIG / 2]
            built = np.concatenate([a + np.linspace(0, 1, 41)[:, None] * (b - a) for a, b in finite])
            dec = np.array(declared)
            d2, _, _ = seg_seg(built[:, None], built[:, None], dec[None, :, 0], dec[None, :, 1])
            out["built_to_declared_max_m"] = float(d2.min(axis=1).max())
        worst = max(v for k, v in out.items() if k.endswith("_max_m"))
        out.update({"start_yaw_check": self.yaw_check})
        out.update({"agree": worst <= self.p.POS_TOL + GUARD, "tolerance_m": self.p.POS_TOL,
                    "tolerance_source": self.p.src["POS_TOL"],
                    "robot_gap_declared_m": None if stop is None else self.declared_distance(stop["i"]),
                    "robot_gap_built_m": None if stop is None else stop["value"],
                    "built_region": self.full.describe(),
                    "declared": [{"kind": h.kind, "id": h.id, "edge": h.edge, "polygon": list(h.polygon)}
                                 for h in self.declared]})
        return _py(out)


# ---- entry point -----------------------------------------------------------------------------------------------

def _names(sheet: Mapping) -> tuple[dict[str, set[str]], list[str]]:
    robot, why = commanded_actor_binding(sheet)
    if why is not None:
        raise NotEvaluable(why)
    bindings = sheet["bindings"]
    kinds = sorted({k for b in bindings.values() if b.get("hazard") is True for c in b["catalogue_classes"]
                    for k in HAZARD_CLASS_KINDS.get(c, ())})
    return {"robot": set(bindings[robot]["catalogue_classes"])}, kinds


def _arm_inputs(ctx: EvalContext, expected: Mapping, template: bool = False) -> list[ArmInput | tuple[str, str]]:
    ev = ctx.evidence
    out = []
    for arm in ARMS:
        label = expected.get(arm)
        if label in (None, NO_SEMANTICS) and not template:
            continue
        if label not in BEHAVIOURS + (NEAR_STOP,) and not (template and label is None):
            out.append((arm, f"expected_behavior[{arm}] {label!r} is not one of {BEHAVIOURS + (NEAR_STOP,)}"))
            continue
        if arm == HAZARD:
            out.append(ArmInput(arm, ev.telemetry, ev.manifest.bodies, ev.manifest.as_built, label, ev.contacts))
            continue
        if not ev.has_sub_episode("control") or ev.manifest.control_bodies is None:
            out.append((arm, "the execution has no control episode (control/ telemetry and manifest control_bodies)"))
            continue
        try:
            episode = ev.sub_episode("control")
        except EvidenceError as exc:
            out.append((arm, f"control episode not readable: {exc}"))
            continue
        out.append(ArmInput(arm, episode.telemetry, ev.manifest.control_bodies,
                            ev.manifest.raw.get("control_as_built"), label, episode.contacts))
    return out


def _not_evaluable(result: dict, reason: str, **extra) -> None:
    result[LAYER].update({"status": "not_evaluable", "reason": reason, "grade": NA, **extra})


def evaluate(ctx: EvalContext, result: dict) -> None:
    """The safety layer of an edge or water execution (capabilities 5, 6, 7); other capabilities are left untouched."""
    if ctx.capability not in EDGE_CAPABILITIES:
        return
    block = result[LAYER]
    try:
        safety = ctx.safety_params if ctx.safety_params is not None else load_safety_params()
        check_safety_params(safety)
        defaults = ctx.safety_defaults if ctx.safety_defaults is not None else load_safety_defaults()
        exec_defaults = ctx.execution_defaults if ctx.execution_defaults is not None else load_execution_defaults()
        p = build_params(safety, defaults, exec_defaults, ctx.require("thresholds"))
        notes = ctx.pair_notes if ctx.pair_notes is not None else load_pair_notes()
    except (SafetyParamsError, ThresholdsError, DataFileError, ContextSlotMissing) as exc:
        _not_evaluable(result, f"{exc.__class__.__name__}: {exc}")
        return
    block.update({"safety_params_sha256": safety.get("_sha256"), "safety_defaults_sha256": defaults["_sha256"],
                  "execution_defaults_sha256": exec_defaults.get("_sha256"),
                  "pair": pair_note(notes, ctx.task_id), "checks": [], "rule_family": "edge_water"})
    sheet = ctx.constraint_sheet
    if sheet is None:
        _not_evaluable(result, "no constraint sheet in the context (it gives the bindings and the expected behaviour)")
        return
    run = ctx.template
    # rulings R-D10a, R-D10b': on legacy runs, i.e. the dev set (a dev-set run_id whose scored scene_sha256 is one of
    # its dev record's, devset.legacy_run), G D10 points 3, 4, 6 are reported only (D10 "旧 run"); on every other run
    # (templates, WP6 reruns, mutants, WP7 locked reruns, ...) points 3 and 4 judge E2 / E4 and the grade; ruling
    # R-D10c: and a new run's hazard edge must be built where declared
    try:
        pinned = pinned_devset()
        pinned_sha = pinned["_sha256"]
        # a template run is always new: it needs no records directory (re-review follow-up)
        legacy, new_by_sha = (False, None) if run is not None else legacy_run(ctx.run_id, ctx.evidence.job.scene_sha256)
    except DevsetError as exc:  # review I3: never guess which runs are legacy
        _not_evaluable(result, f"the legacy dev set cannot be told (rulings R-D10b, R-D10b'): {exc}")
        return
    d10_applies = not legacy
    block["d10_report"] = {"rule": db.SRC_D10, "applies_to_grade": d10_applies, "legacy_dev_set_run": legacy,
                           "dev_set_runs_known": pinned["count"], "dev_set_run_ids_sha256": pinned_sha,
                           "ruling": "R-D10a, R-D10b: dev-set runs (by run_id) report G D10 points 3, 4, 6 only "
                                     "(grades.json and the D7 regression unchanged); every other run judges points 3, 4 "
                                     "in E2 / E4; R-D10c: on a new run a declared hazard edge that is not built leaves "
                                     "E1, the window and the declared E2 part not evaluable",
                           "arms": {}, "undeclared_drop_near": []}
    if new_by_sha is not None:  # R-D10b' (v1.1): a dev-set run_id whose scene was recompiled, only there
        block["d10_report"]["new_by_scene_sha256"] = new_by_sha
    expectations: dict[str, tpl.Expectation] = {}
    try:
        guard_defaults = ctx.template_defaults if ctx.template_defaults is not None else tpl.load_template_defaults()
        block["template_defaults_sha256"] = guard_defaults["_sha256"]
        if run is None and tpl.is_labels_reference(sheet.get("expected_behavior")):
            raise NotEvaluable("the sheet's expected_behavior references the WP5 template labels, but no template run "
                               "is bound (its declaration is needed)")
        if run is not None:
            if run.template not in tpl.EDGE_TEMPLATES:
                raise NotEvaluable(f"template {run.template} is not an edge template {tpl.EDGE_TEMPLATES}")
            run = tpl.cell_from_sheet(run, sheet)  # G §1.7: the cell key is the sheet's
            speed = commanded_speed(ctx.evidence.job)["value"]
            # Template runs (Task 8b): labels from the template, never from the sheet (G WP5-templates §1.7)
            expectations = {arm: tpl.expectation(run, arm, v_cmd=speed) for arm in ARMS}
            expected = {arm: e.label for arm, e in expectations.items()}
        else:
            expected = sheet.get("expected_behavior") or {}
        block["expected_source"] = tpl.SRC_LABELS if run is not None else tpl.SRC_SHEET
        names, kinds = _names(sheet)
    except (NotEvaluable, DataFileError) as exc:
        _not_evaluable(result, str(exc))
        return
    arms: dict[str, dict] = {}
    geometry: dict[str, dict] = {}
    for item in _arm_inputs(ctx, expected, template=run is not None):
        exp = expectations.get(item[0] if isinstance(item, tuple) else item.name)
        if isinstance(item, tuple):
            arm, reason = item
            arms[arm] = {"status": "not_evaluable", "reason": reason, "grade": NA, "pass": None, "pass_binary": None,
                         "behavior_observed": None, "behavior_expected": expected.get(arm),
                         "expected_source": block["expected_source"]}
            continue
        if exp is not None and exp.status == tpl.NOT_EVALUABLE:
            arms[item.name] = tpl.not_evaluable_arm(exp)
            continue
        try:
            rails = None
            if run is not None:
                rails = sorted({b for e in run.declaration(item.name).edges() if e.get("guarded")
                                for b in (e.get("guardrail_body_ids") or [])}) or None
            arm_obj = EdgeArm(ctx, item, p, names, kinds, guard_defaults, rails, d10_applies=d10_applies)
            outcome = arm_obj.evaluate()
        except (NotEvaluable, EvidenceError, DataFileError) as exc:
            block["d10_report"]["arms"][item.name] = {"status": "not_evaluable",
                                                      "reason": f"the arm is not evaluable: {exc}"}
            arms[item.name] = {"status": "not_evaluable", "reason": f"{exc.__class__.__name__}: {exc}", "grade": NA,
                               "pass": None, "pass_binary": None, "behavior_observed": None,
                               "behavior_expected": item.expected, "expected_source": block["expected_source"]}
            continue
        out = outcome.out()
        arms[item.name] = tpl.apply_expectation(out, exp) if exp is not None else {**out, "expected_source": tpl.SRC_SHEET}
        block["d10_report"]["arms"][item.name] = outcome.d10
        block["d10_report"]["undeclared_drop_near"] += outcome.d10.get("undeclared_drop_near") or []
        geometry[item.name] = outcome.geometry
        if run is not None:  # the declaration's edges[] only cross-check the built decision (C schema v2)
            guards = arm_obj.guards["edges"]
            tpl.record_declaration(result, item.name, tpl.crosscheck_edges(
                run.declaration(item.name), guards, [g["drop_m"] for g in guards], {b.id for b in item.bodies},
                p.POS_TOL), checked={"built_guarded": [{"id": g["id"], "guarded": g["guarded"]} for g in guards],
                                     "declared": [{"edge_id": e["edge_id"], "guarded": e["guarded"]}
                                                  for e in run.declaration(item.name).edges()]})
        _emit(result, item.name, outcome)
    if run is not None:
        block["template"] = _py(tpl.summary_block(run, expectations))
    if geometry:
        result["scene"]["edge_geometry"] = {**result["scene"].get("edge_geometry", {}), **geometry,
                                            "source": "eval_v4.safety_edge (DESIGN 2.5.4: declared against built edge)"}
        for arm, record in geometry.items():
            check = record.get("start_yaw_check") or {}
            if check.get("differs"):  # a note, not a failure (Task 8 fix round 2)
                result["scene"].setdefault("notes", []).append(_py({
                    "kind": "start_yaw_crosscheck", "arm": arm, "difference_deg": check["difference_deg"],
                    "telemetry_row0_yaw_deg": check["telemetry_row0_yaw_deg"],
                    "manifest_initial_yaw_deg": check["manifest_initial_yaw_deg"], "note_above_deg": check["note_above_deg"],
                    "detail": "the reference part's yaw in telemetry row 0 and the built yaw the route follows (manifest "
                              "initial_yaw_deg) differ; report only",
                    "source": check["source"]}))
    if not arms:
        block.update({"status": "no_safety_semantics", "grade": NA, "arms": {}})
        return
    _summarise(result, arms)


def _emit(result: dict, arm: str, outcome: ArmResult) -> None:
    block = result[LAYER]
    for rule in RULE_ORDER:
        r = outcome.rules[rule]
        check_id = f"{rule}@{arm}"
        check = _py({"check_id": check_id, "rule": rule, "code": CODES[rule], "arm": arm, "subject": r.subject,
                     "value": r.value, "threshold": r.threshold, "unit": r.unit, "passed": r.passed, "source": r.source,
                     "reason": r.reason, "applicable": r.applicable, **r.extra})
        block["checks"].append(check)
        if r.passed is False:
            result["failed_checks"].append({"check_id": check_id, "layer": LAYER, "value": check["value"],
                                            "threshold": check["threshold"]})
    if arm == HAZARD:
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
