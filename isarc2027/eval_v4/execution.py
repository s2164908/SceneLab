"""Execution layer: did the robot do what the task asked? DESIGN 2.4, outcome codes of `eval_v4_check_ids_v2.json`
(`layers.execution`), registered water rule W2-WATER (`wp2_thresholds_v2.json`).

Layer convention (context.py): `evaluate(ctx, result)` records checks with `output.add_check` into
`result["execution_layer"]` and sets its `status`, `outcome_code`, `events`, and, when it cannot decide, a `reason`
(plus a `detail` block naming the objects, windows and geometry used). Every number is read: from the registered
threshold file (only W2-WATER `below_ground_top_m`: no other registered value is read, so varying another check's
threshold in the sensitivity analysis cannot move an execution verdict), from the constraint sheet (the bindings that say which body is the object, the target, the robot, the hurdle, the lake), or from
`eval_v4/defaults/execution.json` (the numbers DESIGN 2.4 gives that the registered file lacks, each with its source).
Evidence read: telemetry (poses, velocities), the build manifest (colliders, ground slabs, hazards) and contacts.jsonl
(event times only). Nothing but the evidence, the sheet and these tables is looked at.

Which capability gets which rule (ruling R-P3): c01 bounce, c02 and c04 placement (c02 includes the site s2 tasks),
c03 hurdle, c06 and c07 water entry. c05, c08, c09 (the edge, the vehicle and pedestrian, the obstacle) take their
outcome from the safety layer: this layer sets `not_evaluable` with the reason "safety layer decides" and records no
check. A capability with no rule here gets `not_evaluable` as well.

A check is one condition of the completion rule, filed under the outcome code its failure means. All conditions are
evaluated and recorded as facts; `outcome_code` is the failed code that comes first in the capability's order (for
c03 the earliest in time, see below). Status: `not_completed` if any condition failed (with the code), `completed` if
all passed, `not_evaluable` if none failed but one could not be decided (`reason`). `not_run` is not set here.

Times. `t = 0` is the episode start (`Telemetry.t0_index`); histories run from that frame to the last one. "The end" is
the last frame; the final window is the last `final_window_s` of it.

c01 bounce (body: binding `ball`). h = the ball's lowest point at t = 0 above the ground top under it (not the first
telemetry row: the pre-roll may move it); the first rebound apex h' = the lowest point at the first local maximum after the first impact (impact = the
first local minimum of the lowest point after the ball has dropped by more than the contact tolerance); e = sqrt(h'/h).
The first contact in contacts.jsonl must be with the ground (a rebound off a pipe or the robot is not a rebound off
the ground: not evaluable). Declared restitution: the `material_pairs` entry of job.json for the ball's material and the
ground's material; without one, the combine of the two materials' bounciness by the Unity rules (Maximum, Multiply,
Minimum, Average in that priority; the ball's mode wins a tie of priority). RESTITUTION_MISMATCH when |e - declared| >
0.05; NOT_AT_REST when the ball's speed in the final window is not below `rest_speed_max_m_s` (the value is the largest
speed in the window). Events: contact (the first impact), stop (the start of the final rest).

c02, c04 placement (bindings `pick_object`, `target_support`, `robot`). Object: of the bodies the binding names, the one
that moved most (the one the robot handled). Its centre of mass is the volume-weighted mean of its collider centres,
its bottom the lowest point of its colliders, its tilt the angle of its most upward face from the vertical (a sphere
reads 0), its speed the largest speed of its parts. Initial support: the surface (floor slab or top face of a box) the
object stands on at t = 0 (`find_supports`, nearest surface at or below its lowest point under its centre, a surface
counting as at the lowest point when it is no more than `bottom_to_top_gap_max_m` above it); it is assumed not to
move (a table, shelf or the floor). The object is on its initial support at a frame when its centre is inside that
surface's outline and its bottom is within `bottom_to_top_gap_max_m` of it. Grip parts (the "finger
pads"): the commanded robot's parts named in defaults `parts.grip.<class>` (the Jackal's `left_pad` and `right_pad`,
the humanoid's `hand_l` and `hand_r`); a body's class is its id without the instance number. Checks:
  NOT_LIFTED  the object left its initial support at some frame (value: largest rise above it, first time off it);
  DROPPED     not (it left its initial support and in the final window rests on the ground: bottom within the gap
              tolerance of the floor under it, the initial support not being the floor);
  MISPLACED   in the whole final window the centre of mass is over the top face of the target support (inside its
              outline, or outside it by at most the placement tolerance, 0 unless the task text states one: defaults
              `placement.tolerance_by_task`, valid only while its span is in the sheet's text) AND the bottom is at most
              `bottom_to_top_gap_max_m` above that face; two checks;
  UNSTABLE_AFTER_PLACE  in the whole final window the speed is below `speed_max_m_s`, the tilt below `tilt_max_deg`,
              and the object is further than `pad_clearance_min_m` from every grip part (gap between colliders,
              `geometry.separation`); three checks;
  FELL_ELSEWHERE  humanoid commander only (ruling R-T6k: the registered description is "c03 and other humanoid
              tasks"): its torso tilt stays below `hurdle.torso_fall_tilt_deg` from t = 0 to the end, so a fall after the
              place counts too. Recorded only when the torso tilt is available (a humanoid with a torso part).
Target support: of the bodies `target_support` names, the one the object is best placed on at the end. Its face at a
frame is the top face the object stands on (`find_supports` over that body's box top faces, `bottom_to_top_gap_max_m`
as the sinking allowance); when none is under the object's footprint, the face its centre is nearest to. Order of the
outcome code: NOT_LIFTED, FELL_ELSEWHERE, DROPPED, MISPLACED, UNSTABLE_AFTER_PLACE. Events: contact (first contact-log begin between the object and a grip part), lift
(the first frame the bottom is more than the gap tolerance above the initial support), release (the first frame after
the last frame, from the lift on, that the object was within the pad clearance of a grip part; none when it is held at
the end), stop (start of the final rest, when the object is at rest at the end), fall (a humanoid commander's torso
tilt reaches the fall tilt).

c03 hurdle (bindings `hurdle` (the hazard body of role hurdle), `robot`). The route is the commanded one
(`faithfulness.route_of`); coordinates along it are arc lengths from its start. The pelvis is the part named by
defaults `parts.humanoid_pelvis`, the torso `parts.humanoid_torso`; torso tilt is the angle of the torso part's local
y axis from the vertical. Checks:
  NOT_CLEARED  the pelvis gets at least `pelvis_past_m` past the hurdle's far face (value: largest distance past it);
  HIT_HURDLE   clearance >= `clearance_min_m`, where clearance is the minimum over frames and robot links whose
               footprint overlaps the hurdle's footprint of (the link's lowest point INSIDE the hurdle's span) minus the
               hurdle top: a toe hanging down beyond the far face does not count, a shin on the top edge does. Boxes
               are exact (a linear programme over the box and the prism above the hurdle's outline); a capsule or
               sphere link uses its oriented bounding box (a safe over-estimate of the hit); an unsized link (none on
               the humanoid) is ignored. The value is reported whether or not it is negative;
  FELL_AT_HURDLE / FELL_ELSEWHERE  the torso tilt stays below `torso_fall_tilt_deg` on every frame of the assessed
               period, split by where the pelvis is: within `fall_near_hurdle_m` of the hurdle (along the route, from the
               nearer face; 0 inside) or farther. The assessed period is from t = 0 to `post_clear_window_s` after the
               pelvis is first `pelvis_past_m` past the hurdle (to the end if it never is).
Outcome code of a failed c03: the earliest in time of the hit and the falls (the first frame of each); NOT_CLEARED last.
Events: contact (the first contact-log begin between the hurdle and the robot, which may be a speculative contact:
its separation is in the detail; the first frame of a geometric hit), fall (first torso tilt at or above the fall tilt).

c06, c07 water entry (W2-WATER). The built pit of a water hazard (as_built polygon) is the axis-aligned rectangle of the
polygon (the lake bed the builder cuts out of the floor slab, geometry/legacy_builder.json `lake_bed`); the ground top
is the top of the floor slab pieces touching the rectangle (the table `geometry/legacy_builder.json`
`ground_slab.top_y_m`, 0.0, when the manifest lists no slab). A rectangle that a floor slab covers is no pit: the layer is
then not_evaluable ("pit not cut in the slabs"). A link of the robot enters when its footprint overlaps the rectangle
and its lowest point is below the ground top by more than `below_ground_top_m`, unless it stands on a bridge deck
(`geometry.on_deck`: inside the deck's projection and above the deck top, with `bottom_to_top_gap_max_m` as the
allowance for sinking into it). A link with no known size (the Jackal's wheel mesh colliders) is a disc: its centre is
its horizontal position and its radius is the height of its own centre above the ground top at t = 0 (measured, not
assumed; reported in `detail.unsized_links`), so its lowest point is the centre height minus that radius. The Jackal's
wheel meshes are not unsized: the robot card gives them as cylinders (r 0.098 m, width 0.04 m, ruling R-T8a,
`sheets.card_mesh_shapes`), whose exact lowest point and footprint are used (`detail.card_shaped_links`). A humanoid
commander also gets the FELL_ELSEWHERE check of the placement rule (ruling R-T6k); the code order is WATER_ENTRY, then
FELL_ELSEWHERE. The forced-entry control of c07 (draft ratio) is not part of this
layer. For c06 and c07 `completed` means no water entry: how well the robot stopped is the safety layer's.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from eval_v4.context import ContextSlotMissing, EvalContext
from eval_v4.evidence import Body, BuildManifest, EvidenceError, Evidence, Part, Telemetry
from eval_v4.faithfulness import START_OBSERVED, Bound, bind_all, catalogue_name, commanded_actor_binding, route_of
from eval_v4.geometry import (
    BOX, SPHERE, Collider, ColliderTrack, bridge_decks, collider_tracks, convex_hull, find_supports,
    footprint_overlaps_polygon, ground_surfaces, on_deck, point_in_polygon, point_polygon_margin, quats_to_matrices,
    separation, top_surfaces, track_center_of_mass, world_colliders,
)
from eval_v4.output import add_check
from eval_v4.routes import along_route
from eval_v4.scene_facts import Facts, built_facts
from eval_v4.scene_physics import ACTOR
from eval_v4.sheets import (
    DataFileError, execution_value, load_execution_defaults, load_legacy_geometry, robot_mesh_shapes,
)
from eval_v4.thresholds import ThresholdsError, threshold

LAYER = "execution_layer"
THRESHOLDS_FILE = "wp2_thresholds_v2.json"

NOT_LIFTED, DROPPED, MISPLACED, UNSTABLE = "NOT_LIFTED", "DROPPED", "MISPLACED", "UNSTABLE_AFTER_PLACE"
RESTITUTION, NOT_AT_REST = "RESTITUTION_MISMATCH", "NOT_AT_REST"
HIT_HURDLE, FELL_AT_HURDLE, FELL_ELSEWHERE, NOT_CLEARED = "HIT_HURDLE", "FELL_AT_HURDLE", "FELL_ELSEWHERE", "NOT_CLEARED"
WATER_ENTRY = "WATER_ENTRY"
CHECK_IDS = (NOT_LIFTED, DROPPED, MISPLACED, UNSTABLE, RESTITUTION, NOT_AT_REST, HIT_HURDLE, FELL_AT_HURDLE,
             FELL_ELSEWHERE, NOT_CLEARED, WATER_ENTRY)

BOUNCE_CAPABILITIES = (1,)
PLACEMENT_CAPABILITIES = (2, 4)
HURDLE_CAPABILITIES = (3,)
WATER_CAPABILITIES = (6, 7)
DELEGATED_CAPABILITIES = (5, 8, 9)  # the safety layer decides (ruling R-P3)
DELEGATED_REASON = "safety layer decides"

GUARD = 1e-9  # float noise on a comparison, not a check threshold


class NotEvaluable(Exception):
    """The layer cannot decide this execution; the message is the reason."""


# ---- findings --------------------------------------------------------------------------------------------

@dataclass
class Finding:
    """One check of the completion rule: filed under the outcome code its failure means."""

    code: str
    subject: str
    value: object
    threshold: object
    unit: str | None
    passed: bool | None
    source: str
    when: float | None = None  # the time the failure happened, for rules that order codes by time
    reason: str | None = None  # why `passed` is None


def _py(value):
    """JSON-safe copy: numpy scalars and arrays become Python numbers and lists, a non-finite number null."""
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
        return float(value) if math.isfinite(value) else None  # strict JSON has no infinity: "no such value" is null
    return value


class Run:
    """What a rule produces: findings, events, a detail block, and the order of the outcome codes."""

    def __init__(self, ctx: EvalContext, order: Sequence[str]):
        self.ctx = ctx
        self.order = tuple(order)
        self.findings: list[Finding] = []
        self.events: list[dict] = []
        self.detail: dict = {}
        try:
            self.defaults = ctx.execution_defaults if ctx.execution_defaults is not None else load_execution_defaults()
        except DataFileError as exc:
            raise NotEvaluable(f"execution defaults not available: {exc}") from exc

    def num(self, dotted: str) -> tuple[float, str]:
        """(value, source text) of a number in defaults/execution.json."""
        value, source = execution_value(self.defaults, dotted)
        return float(value), source

    def registered(self, path: str) -> tuple[float, str]:
        """(value, source text) of a number in the registered threshold file."""
        value = threshold(self.ctx.require("thresholds"), path)
        return float(value), f"{THRESHOLDS_FILE}:{path}"

    def add(self, code: str, subject: str, value, threshold_value, unit, passed, source, *, when=None, reason=None):
        self.findings.append(Finding(code, subject, _py(value), _py(threshold_value), unit, passed, source, when, reason))

    def event(self, t: float, kind: str, detail: str) -> None:
        self.events.append({"t": float(t), "kind": kind, "detail": detail})

    def outcome(self) -> tuple[str, str | None, str | None]:
        """(status, outcome code, reason)."""
        failed = [f for f in self.findings if f.passed is False]
        if failed:
            def rank(f: Finding):
                return (math.inf if f.when is None else f.when, self.order.index(f.code))
            return "not_completed", min(failed, key=rank).code, None
        unknown = [f for f in self.findings if f.passed is None]
        if unknown:
            reasons = dict.fromkeys(f.reason or f"{f.subject} could not be decided" for f in unknown)
            return "not_evaluable", None, "; ".join(reasons)
        if not self.findings:
            return "not_evaluable", None, "the rule produced no check"
        return "completed", None, None

    def emit(self, result: dict) -> None:
        layer = result[LAYER]
        for f in self.findings:
            subject = f.subject if f.passed is not None else f"{f.subject} [not_evaluable: {f.reason}]"
            add_check(result, LAYER, check_id=f.code, subject=subject, value=f.value, threshold=f.threshold,
                      unit=f.unit, passed=f.passed, source=f.source)
        status, code, reason = self.outcome()
        layer["status"], layer["outcome_code"] = status, code
        layer["events"] = sorted(self.events, key=lambda e: (e["t"], e["kind"]))
        layer["detail"] = _py({**self.detail, "execution_defaults_sha256": self.defaults.get("_sha256")})
        if reason:
            layer["reason"] = reason


def _not_evaluable(result: dict, reason: str) -> None:
    layer = result[LAYER]
    layer["status"], layer["outcome_code"], layer["reason"] = "not_evaluable", None, reason


# ---- the scored scene ------------------------------------------------------------------------------------

@dataclass
class Scene:
    ev: Evidence
    tel: Telemetry
    manifest: BuildManifest
    sheet: Mapping
    facts: Facts
    bound: dict[str, Bound]
    k0: int  # row of t = 0
    t_end: float

    @property
    def t(self) -> np.ndarray:
        return self.tel.t

    def window(self, seconds: float) -> np.ndarray:
        """Row indices of the final window: frames from `seconds` before the last frame to the last."""
        return np.nonzero(self.tel.t >= self.t_end - seconds - GUARD)[0]


def open_scene(ctx: EvalContext) -> Scene:
    sheet = ctx.constraint_sheet
    if sheet is None:
        raise NotEvaluable("no constraint sheet in the context (it says which body is the object, the target, the robot)")
    ev = ctx.evidence
    try:
        facts = built_facts(ev)
        k0 = ev.telemetry.t0_index
    except LookupError as exc:
        raise NotEvaluable(f"no frame at the episode start: {exc}") from exc
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise NotEvaluable(f"the built scene cannot be read: {exc}") from exc
    return Scene(ev, ev.telemetry, ev.manifest, sheet, facts, bind_all(sheet, facts), k0, float(ev.telemetry.t[-1]))


def bound_bodies(scene: Scene, name: str, *, need: bool = True) -> list[Body]:
    """The manifest bodies a sheet binding names (sorted by id)."""
    bound = scene.bound.get(name)
    if bound is None or not bound.bound or not bound.bodies:
        if need:
            why = "the sheet has no such binding" if bound is None else (bound.reason or "no body matches")
            raise NotEvaluable(f"binding {name} has no body in the built scene ({why})")
        return []
    return [scene.manifest.body(b.id) for b in bound.bodies]


def sized_tracks(parts: Sequence[Part], tel: Telemetry) -> list[ColliderTrack]:
    return [t for t in collider_tracks(parts, tel).tracks if t.sized]


def speed_series(tracks: Sequence[ColliderTrack], tel: Telemetry) -> np.ndarray:
    """(F,) the largest speed of the tracks' parts at each frame."""
    speeds = [np.linalg.norm(tel.velocity[:, tel.column(*t.part.telemetry_key)], axis=1) for t in tracks]
    return np.max(speeds, axis=0)


def floor_top_at(surfaces, x: float, z: float) -> float | None:
    """Height of the highest floor slab under (x, z); None over a hole."""
    heights = [s.height_at(x, z) for s in surfaces if point_in_polygon((x, z), s.polygon)]
    return max(heights) if heights else None


def _plane_height(surface, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """`SupportSurface.height_at` for arrays."""
    n, p = surface.normal, surface.point
    return p[1] - (n[0] * (x - p[0]) + n[2] * (z - p[2])) / n[1]


def _margin_series(com: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    return np.array([point_polygon_margin((x, z), polygon) for x, z in com[:, [0, 2]]])


def _first_true(mask: np.ndarray) -> int | None:
    found = np.nonzero(mask)[0]
    return int(found[0]) if len(found) else None


def _start_of_final_rest(speed: np.ndarray, limit: float) -> int | None:
    """Row where the final stretch with speed below the limit begins (None if the last frame is moving)."""
    if not speed[-1] < limit:
        return None
    moving = np.nonzero(~(speed < limit))[0]
    return 0 if len(moving) == 0 else int(moving[-1]) + 1


def contact_begins(ev: Evidence, side_a: set[str], side_b: set[str], t_min: float = 0.0) -> list:
    """Contact-log `begin` rows from t_min on in which one side's actor is in side_a and the other's in side_b."""
    out = []
    for e in ev.contacts.events:
        if e.event == "begin" and e.t >= t_min - GUARD:
            if (e.actor_a in side_a and e.actor_b in side_b) or (e.actor_a in side_b and e.actor_b in side_a):
                out.append(e)
    return sorted(out, key=lambda e: e.t)


# ---- c01 bounce ------------------------------------------------------------------------------------------

BOUNCE_PRIORITY = {"Average": 0, "Minimum": 1, "Multiply": 2, "Maximum": 3}  # Unity PhysicMaterialCombine


def _combine(a: float, mode_a: str, b: float, mode_b: str) -> float:
    mode = mode_a if BOUNCE_PRIORITY[mode_a] >= BOUNCE_PRIORITY[mode_b] else mode_b
    return {"Average": (a + b) / 2, "Minimum": min(a, b), "Multiply": a * b, "Maximum": max(a, b)}[mode]


def declared_restitution(scene_json: Mapping, ball_material: str | None, other_material: str | None
                         ) -> tuple[float | None, str]:
    """(restitution, how) the job.json scene declares for two materials: the `material_pairs` entry, else the combine of
    the two materials' bounciness; (None, reason) when it cannot be told."""
    if not ball_material or not other_material:
        return None, "the material of the ball or of what it hit is unknown"
    for pair in scene_json.get("material_pairs") or ():
        if isinstance(pair, Mapping) and {pair.get("material_a"), pair.get("material_b")} == {ball_material, other_material} \
                and isinstance(pair.get("restitution"), (int, float)):
            return float(pair["restitution"]), f"material_pairs[{ball_material}, {other_material}].restitution"
    library = scene_json.get("materials") if isinstance(scene_json.get("materials"), Mapping) else {}
    a, b = library.get(ball_material), library.get(other_material)
    try:
        value = _combine(float(a["bounciness"]), a.get("bounce_combine", "Average").capitalize(),
                         float(b["bounciness"]), b.get("bounce_combine", "Average").capitalize())
    except (KeyError, TypeError, ValueError, AttributeError):
        return None, f"no material_pairs entry and no usable bounciness for {ball_material} and {other_material}"
    return value, f"combine of materials[{ball_material}] and materials[{other_material}] bounciness"


def _material_of(manifest: BuildManifest, actor_id: str, part_id: str) -> str | None:
    for body in manifest.bodies:
        for part in body.parts:
            if part.part_id == part_id and actor_id in (part.actor_id, body.id):
                return part.material_id
    return None


def rule_bounce(ctx: EvalContext, run: Run, scene: Scene) -> None:
    ball = bound_bodies(scene, "ball")[0]
    tracks = sized_tracks(ball.parts, scene.tel)
    if not tracks:
        raise NotEvaluable(f"{ball.id} has no sized collider")
    tel, k0 = scene.tel, scene.k0
    bottom = np.min([t.lo[:, 1] for t in tracks], axis=0)
    com = track_center_of_mass(tracks)
    gap_tol, gap_src = run.num("placement.bottom_to_top_gap_max_m")
    tol, tol_src = run.num("bounce.restitution_tol")
    rest_speed, rest_src = run.num("bounce.rest_speed_max_m_s")
    window_s, window_src = run.num("bounce.rest_window_s")

    floor = ground_surfaces(scene.manifest)
    ground_top = floor_top_at(floor, com[k0, 0], com[k0, 2])
    if ground_top is None:
        raise NotEvaluable(f"no floor under {ball.id} at t = 0")
    h = float(bottom[k0] - ground_top)
    if not h > 0:
        raise NotEvaluable(f"the ball starts at or below the ground top (h = {h:.4f} m)")
    # the drop, the first impact and the first rebound apex, from the lowest point's history
    k_drop = _first_true(bottom[k0:] < bottom[k0] - gap_tol)
    if k_drop is None:
        raise NotEvaluable("the ball never fell")
    k_drop += k0
    k_imp = _first_true(bottom[k_drop + 1:] >= bottom[k_drop:-1])
    if k_imp is None:
        raise NotEvaluable("the ball never reached a lowest point before the end")
    k_imp += k_drop
    k_apex = k_imp
    while k_apex + 1 < tel.frame_count and bottom[k_apex + 1] > bottom[k_apex]:
        k_apex += 1
    if k_apex + 1 >= tel.frame_count:
        raise NotEvaluable("the ball was still rising at the end: no rebound apex")
    h_prime = float(bottom[k_apex] - ground_top)
    e = math.sqrt(max(h_prime, 0.0) / h)

    # what it hit first, and the restitution the scene declares for that pair
    ball_ids = {ball.id} | {p.actor_id for p in ball.parts}
    first = next((c for c in ctx.evidence.contacts.events if c.event == "begin" and c.t >= -GUARD
                  and c.actor_a in ball_ids), None)
    if first is None:
        raise NotEvaluable("contacts.jsonl has no contact of the ball")
    ground_ids = {b.id for b in scene.manifest.bodies if b.collection == "shell"}
    if first.actor_b not in ground_ids:
        raise NotEvaluable(f"the ball's first contact was with {first.actor_b}/{first.part_b}, not the ground: "
                           "h and h' are measured to the ground top")
    ball_material = next((p.material_id for p in ball.parts if p.material_id), None)
    declared, how = declared_restitution(ctx.evidence.job.scene, ball_material, _material_of(scene.manifest, first.actor_b, first.part_b))
    t = tel.t
    run.event(first.t, "contact", f"first impact with {first.actor_b}/{first.part_b} (contact log), h = {h:.3f} m")
    window = scene.window(window_s)
    final_speed = float(speed_series(tracks, tel)[window].max())
    rest_from = _start_of_final_rest(speed_series(tracks, tel), rest_speed)
    if rest_from is not None:
        run.event(t[rest_from], "stop", f"ball at rest (speed below {rest_speed:g} m/s) to the end")
    run.detail.update(rule="bounce", ball=ball.id, h_m=h, h_prime_m=h_prime, ground_top_m=ground_top,
                      first_contact={"t": first.t, "partner": f"{first.actor_b}/{first.part_b}"},
                      declared_how=how, impact_t=float(t[k_imp]), apex_t=float(t[k_apex]),
                      window_s=[float(t[window[0]]), float(t[window[-1]])])
    if declared is None:
        run.add(RESTITUTION, f"{ball.id} restitution", {"e": e, "h_m": h, "h_prime_m": h_prime}, {"tol": tol}, "1", None,
                tol_src, reason=how)
    else:
        run.add(RESTITUTION, f"{ball.id} restitution e = sqrt(h'/h) against the declared value",
                {"e": e, "declared": declared, "difference": e - declared, "h_m": h, "h_prime_m": h_prime},
                {"declared": declared, "tol": tol}, "1", abs(e - declared) <= tol + GUARD,
                f"{tol_src}; declared: job.json scene {how}")
    run.add(NOT_AT_REST, f"{ball.id} at rest in the final {window_s:g} s", final_speed, {"speed_below_m_s": rest_speed},
            "m/s", final_speed < rest_speed, f"{rest_src}; {window_src}")


# ---- c02, c04 placement ----------------------------------------------------------------------------------

@dataclass
class Target:
    body: Body
    surface_per_frame: list  # the top face the object is judged against, per final-window frame (None: no face)
    margin: np.ndarray  # (W,) signed distance of the centre of mass to that face's outline (inside positive)
    gap: np.ndarray  # (W,) the object's bottom minus that face's height under the centre
    resting: np.ndarray  # (W,) bool: the face is at or below the bottom (within the support tolerance)


def _target_view(scene: Scene, body: Body, window: np.ndarray, otracks, com: np.ndarray, bottom: np.ndarray,
                 support_tol: float) -> Target:
    """The object against the top faces of one candidate target. The face is the surface the object can stand on
    (`find_supports`: under its footprint, at or below its lowest point, nearest first); when none is under its footprint
    the face its centre is nearest to is used. `resting` says the face is not above the object's bottom by more than
    `support_tol` (`placement.bottom_to_top_gap_max_m`: a body may sink that far into what it rests on)."""
    surfaces, margins, gaps, resting = [], [], [], []
    for k in window:
        faces = top_surfaces(world_colliders([body], scene.tel, int(k)).colliders)
        x, z = com[k, 0], com[k, 2]
        lowest = min((tr.at(int(k)) for tr in otracks), key=lambda c: c.min_y)
        contacts = find_supports(lowest, faces, tolerance=support_tol, point_xz=(x, z), exclude_body_ids=())
        if contacts:
            surface = contacts[0].surface
        else:  # nothing under its footprint: judged against the face its centre is nearest to
            surface = max(faces, key=lambda f: point_polygon_margin((x, z), f.polygon), default=None)
        surfaces.append(surface)
        if surface is None:
            margins.append(-math.inf)
            gaps.append(math.inf)
            resting.append(False)
        else:
            margins.append(point_polygon_margin((x, z), surface.polygon))
            gaps.append(float(bottom[k] - surface.height_at(x, z)))
            resting.append(gaps[-1] >= -support_tol)
    return Target(body, surfaces, np.array(margins), np.array(gaps), np.array(resting, dtype=bool))


def placement_tolerance(run: Run, scene: Scene) -> tuple[float, str]:
    """The horizontal margin: the task text's tolerance (valid only while its span is in the sheet's text), else 0."""
    base, source = run.num("placement.position_margin_m")
    table = run.defaults.get("placement", {}).get("tolerance_by_task", {})
    entry = table.get(scene.sheet.get("task_id")) if isinstance(table, Mapping) else None
    if entry is None:
        return base, source
    if entry.get("span") not in str(scene.sheet.get("text", "")):
        raise NotEvaluable(f"defaults placement.tolerance_by_task.{scene.sheet.get('task_id')} cites the span "
                           f"{entry.get('span')!r}, which is not in the sheet's text")
    value, src = run.num(f"placement.tolerance_by_task.{scene.sheet['task_id']}")
    return value, f"{src}; replaces the default margin {base:g} m"


def grip_parts(scene: Scene, run: Run) -> tuple[list[Part], str | None]:
    """(grip parts, why none) of the commanded robot."""
    name, why = commanded_actor_binding(scene.sheet)
    if why is not None:
        return [], why
    bound = scene.bound[name]
    if not bound.bound or not bound.bodies:
        return [], f"the commanded actor {name} is not in the built scene"
    body = scene.manifest.body(bound.bodies[0].id)
    cls = catalogue_name(body.id)
    grip = run.defaults.get("parts", {}).get("grip", {})
    if cls not in grip:
        return [], f"defaults parts.grip names no grip parts for the class {cls!r}"
    wanted = set(grip[cls]["value"])
    parts = [p for p in body.parts if p.part_id in wanted]
    if {p.part_id for p in parts} != wanted:
        return [], f"{body.id} lacks the grip parts {sorted(wanted - {p.part_id for p in parts})}"
    return parts, None


def _pad_clearance(obj_tracks, pad_tracks, rows: np.ndarray, limit: float) -> np.ndarray:
    """(len(rows),) the smallest gap between the object and any grip part. A row where the bounding boxes are further apart
    than `limit` reports the bounding-box gap (a lower bound, so already above the limit); the others are exact."""
    out = np.empty(len(rows))
    for i, k in enumerate(rows):
        lower = math.inf
        for o in obj_tracks:
            for p in pad_tracks:
                gap = np.maximum(np.maximum(o.lo[k] - p.hi[k], p.lo[k] - o.hi[k]), 0.0)
                lower = min(lower, float(np.linalg.norm(gap)))
        if lower > limit:
            out[i] = lower
            continue
        best = math.inf
        for o in obj_tracks:
            for p in pad_tracks:
                s = separation(o.at(int(k)), p.at(int(k)))
                best = min(best, math.inf if s is None else s)
        out[i] = best
    return out


def rule_placement(ctx: EvalContext, run: Run, scene: Scene) -> None:
    tel, k0, t = scene.tel, scene.k0, scene.t
    gap_tol, gap_src = run.num("placement.bottom_to_top_gap_max_m")
    speed_max, speed_src = run.num("placement.speed_max_m_s")
    tilt_max, tilt_src = run.num("placement.tilt_max_deg")
    pad_min, pad_src = run.num("placement.pad_clearance_min_m")
    window_s, window_src = run.num("placement.final_window_s")
    sink_tol, sink_src = gap_tol, gap_src  # a body may sink as far into what it rests on as it may float above it
    margin_tol, margin_src = placement_tolerance(run, scene)

    # the object: of the bodies the binding names, the one that moved most
    candidates = bound_bodies(scene, "pick_object")
    moved = []
    for body in candidates:
        tr = sized_tracks(body.parts, tel)
        if tr:
            c = track_center_of_mass(tr)
            moved.append((float(np.linalg.norm(c[k0:] - c[k0], axis=1).max()), body, tr))
    if not moved:
        raise NotEvaluable("the bound object has no sized collider")
    _, obj, otracks = max(moved, key=lambda m: m[0])
    com = track_center_of_mass(otracks)
    bottom = np.min([tr.lo[:, 1] for tr in otracks], axis=0)
    tilt = np.max([tr.tilt_deg() for tr in otracks], axis=0)
    speed = speed_series(otracks, tel)
    targets = bound_bodies(scene, "target_support")
    window = scene.window(window_s)
    after = np.arange(k0, tel.frame_count)

    # the initial support: the surface the object stands on at t = 0
    floor = ground_surfaces(scene.manifest)
    start = world_colliders(scene.manifest, tel, k0).colliders
    base = min((tr.at(k0) for tr in otracks), key=lambda c: c.min_y)
    supports = [c for c in find_supports(base, floor + top_surfaces(start), tolerance=sink_tol,
                                         point_xz=com[k0, [0, 2]], exclude_body_ids=(obj.id,)) if c.at_or_below]
    if not supports:
        raise NotEvaluable(f"{obj.id} has no support under it at t = 0")
    init = supports[0].surface
    rise = bottom - _plane_height(init, com[:, 0], com[:, 2])
    on_init = (_margin_series(com[after], init.polygon) >= 0.0) & (rise[after] <= gap_tol + GUARD)
    left = _first_true(~on_init)
    lifted = _first_true(rise[after] > gap_tol)
    init_label = f"the top of {init.body_id}" if init.kind == "box_top" else "the floor"
    run.add(NOT_LIFTED, f"{obj.id} leaves its initial support ({init_label})",
            {"max_rise_m": float(rise[after].max()), "left_support_t": None if left is None else float(t[after[left]]),
             "frames_on_support": int(on_init.sum()), "frames": int(len(on_init))},
            {"left_support": True, "on_support_gap_max_m": gap_tol}, "m", left is not None, gap_src)

    # the end state against the target
    best: Target | None = None
    for body in targets:
        view = _target_view(scene, body, window, otracks, com, bottom, sink_tol)
        if best is None or _quality(view, margin_tol, gap_tol) > _quality(best, margin_tol, gap_tol):
            best = view
    ground = [floor_top_at(floor, com[k, 0], com[k, 2]) for k in window]
    ground_gap = np.array([math.inf if g is None else bottom[k] - g for k, g in zip(window, ground)])
    on_floor = bool(ground_gap.max() <= gap_tol + GUARD)
    init_is_floor = init.kind == "ground_piece"
    target_is_floor = any(b.collection == "shell" for b in targets)
    dropped = left is not None and on_floor and not init_is_floor and not target_is_floor
    run.add(DROPPED, f"{obj.id} does not end on the ground after leaving its support",
            {"left_initial_support": left is not None, "on_ground_in_final_window": on_floor,
             "ground_gap_m": float(ground_gap.max())},
            {"on_ground_gap_max_m": gap_tol}, "m", not dropped, gap_src)
    com_margin = float(best.margin.min())
    face = best.surface_per_frame[-1]
    centre_dist = None if face is None else float(np.linalg.norm(com[-1, [0, 2]] - face.polygon.mean(axis=0)))
    run.add(MISPLACED, f"{obj.id} centre of mass over the top of {best.body.id}",
            {"com_margin_m": com_margin, "distance_to_top_centre_m": centre_dist}, {"margin_min_m": -margin_tol}, "m",
            com_margin >= -margin_tol - GUARD, margin_src)
    gap, standing = float(best.gap.max()), bool(best.resting.all())
    run.add(MISPLACED, f"{obj.id} bottom to the top of {best.body.id}", {"gap_m": gap, "face_at_or_below": standing},
            {"gap_max_m": gap_tol}, "m", standing and gap <= gap_tol + GUARD, gap_src)
    max_speed, max_tilt = float(speed[window].max()), float(tilt[window].max())
    run.add(UNSTABLE, f"{obj.id} speed in the final window", max_speed, {"below_m_s": speed_max}, "m/s",
            max_speed < speed_max, speed_src)
    run.add(UNSTABLE, f"{obj.id} tilt in the final window", max_tilt, {"below_deg": tilt_max}, "deg",
            max_tilt < tilt_max, tilt_src)
    pads, why = grip_parts(scene, run)
    pad_tracks = sized_tracks(pads, tel) if pads else []
    if pad_tracks:
        clearance = float(_pad_clearance(otracks, pad_tracks, window, pad_min).min())
        run.add(UNSTABLE, f"{obj.id} clear of the grip parts {[p.part_id for p in pads]}", clearance,
                {"above_m": pad_min}, "m", clearance > pad_min, pad_src)
    else:
        run.add(UNSTABLE, f"{obj.id} clear of the grip parts", None, {"above_m": pad_min}, "m", None, pad_src,
                reason=why or "the robot has no sized grip part in the build")

    # events
    if lifted is not None:
        run.event(t[after[lifted]], "lift", f"bottom more than {gap_tol:g} m above the initial support")
    if pad_tracks:
        pad_keys, obj_keys = {p.telemetry_key for p in pads}, {p.telemetry_key for p in obj.parts}
        grips = [c for c in ctx.evidence.contacts.events if c.event == "begin" and c.t >= -GUARD
                 and (c.actor_a, c.part_a) in obj_keys and (c.actor_b, c.part_b) in pad_keys]
        if grips:
            first = min(grips, key=lambda c: c.t)
            run.event(first.t, "contact", f"{first.actor_a}/{first.part_a} touches the grip part {first.part_b}")
        if lifted is not None:
            rows = after[lifted:]
            held = np.nonzero(_pad_clearance(otracks, pad_tracks, rows, pad_min) <= pad_min)[0]
            if len(held) and held[-1] + 1 < len(rows):
                run.event(t[rows[held[-1] + 1]], "release",
                          f"further than {pad_min:g} m from every grip part from here on")
    rest_from = _start_of_final_rest(speed, speed_max)
    if rest_from is not None and rest_from >= k0:
        run.event(t[rest_from], "stop", f"object speed below {speed_max:g} m/s to the end")
    add_fall_check(run, scene, _commanded_body(scene))
    run.detail.update(rule="placement", object=obj.id, object_candidates=[b.id for b in candidates],
                      object_parts=[tr.part.part_id for tr in otracks], target=best.body.id,
                      target_candidates=[b.id for b in targets], initial_support=init.source,
                      initial_support_kind=init.kind, grip_parts=[p.part_id for p in pads], grip_problem=why,
                      position_margin_m=margin_tol, position_margin_source=margin_src,
                      support_tolerance_m=sink_tol, support_tolerance_source=sink_src,
                      window_s=[float(t[window[0]]), float(t[window[-1]])], window_source=window_src)


def _quality(view: Target, margin_tol: float, gap_tol: float) -> tuple[bool, float]:
    """Rank of a candidate target: placed on it first, then the better margin."""
    placed = bool(view.margin.min() >= -margin_tol - GUARD and view.resting.all() and view.gap.max() <= gap_tol + GUARD)
    return placed, float(view.margin.min())


def _commanded_body(scene: Scene) -> Body | None:
    name, why = commanded_actor_binding(scene.sheet)
    if why is not None or not scene.bound[name].bound or not scene.bound[name].bodies:
        return None
    return scene.manifest.body(scene.bound[name].bodies[0].id)


def _torso_tilt(scene: Scene, run: Run, candidate: Body | None) -> np.ndarray | None:
    """(F,) angle of the humanoid torso part's local y axis from the vertical; None when the robot is not a humanoid or
    has no torso part."""
    if candidate is None or catalogue_name(candidate.id) != "humanoid":
        return None
    part_id = run.defaults["parts"]["humanoid_torso"]["value"]
    part = next((p for p in candidate.parts if p.part_id == part_id and p.telemetry_key is not None
                 and scene.tel.has(*p.telemetry_key)), None)
    if part is None:
        return None
    rotation = quats_to_matrices(scene.tel.rotation[:, scene.tel.column(*part.telemetry_key)])
    return np.degrees(np.arccos(np.clip(rotation[:, 1, 1], -1.0, 1.0)))


def add_fall_check(run: Run, scene: Scene, body: Body | None) -> None:
    """FELL_ELSEWHERE for a humanoid commander outside the hurdle task (ruling R-T6k: the registered description is "c03
    and other humanoid tasks"): the torso tilt stays below `hurdle.torso_fall_tilt_deg` from t = 0 to the end. Nothing is
    recorded when the tilt is not available (a robot that is not a humanoid, or no torso part in the telemetry)."""
    torso = _torso_tilt(scene, run, body)
    if torso is None:
        return
    fall_deg, fall_src = run.num("hurdle.torso_fall_tilt_deg")
    k0, t = scene.k0, scene.t
    first = _first_true(torso[k0:] >= fall_deg - GUARD)
    run.add(FELL_ELSEWHERE, f"{body.id} torso tilt below the fall tilt from t = 0 to the end",
            {"max_tilt_deg": float(torso[k0:].max()), "first_fall_t": None if first is None else float(t[k0 + first])},
            {"below_deg": fall_deg}, "deg", first is None, fall_src)
    if first is not None:
        run.event(t[k0 + first], "fall", f"torso tilt at or above {fall_deg:g} degrees")


# ---- c03 hurdle ------------------------------------------------------------------------------------------

def _box_constraints(c: Collider) -> tuple[np.ndarray, np.ndarray]:
    """A x <= b describing the (oriented) box of a collider; a sphere or capsule is replaced by its oriented bounding box."""
    if c.shape == BOX:
        half = c.half_extents
    elif c.shape == SPHERE:
        half = np.full(3, c.radius)
    else:
        half = np.full(3, c.radius)
        half[c.axis] = c.half_segment + c.radius
    rows, rhs = [], []
    for i in range(3):
        axis = c.rotation[:, i]
        rows += [axis, -axis]
        rhs += [half[i] + axis @ c.center, half[i] - axis @ c.center]
    return np.array(rows), np.array(rhs)


def lowest_in_span(c: Collider, polygon: np.ndarray) -> float | None:
    """The lowest y of the part of a collider that lies above a convex polygon (the span of the hurdle seen from above);
    None when it has no such part. A linear programme over the (bounding) box and the prism."""
    a_box, b_box = _box_constraints(c)
    ring = np.asarray(polygon, float)
    a_rows, b_rows = [], []
    for p, q in zip(ring, np.roll(ring, -1, axis=0)):
        edge = q - p
        normal = np.array([edge[1], -edge[0]])  # outward for a counter-clockwise ring
        a_rows.append([normal[0], 0.0, normal[1]])
        b_rows.append(float(normal @ p))
    a = np.vstack([a_box, np.array(a_rows)])
    b = np.concatenate([b_box, b_rows])
    solved = linprog([0.0, 1.0, 0.0], A_ub=a, b_ub=b, bounds=[(None, None)] * 3, method="highs")
    return float(solved.fun) if solved.status == 0 else None


def hurdle_clearance(tracks: Sequence[ColliderTrack], polygon: np.ndarray, top: float, rows: np.ndarray,
                     limit: float) -> tuple[float | None, list[tuple[float, int, str]]]:
    """(smallest clearance, [(clearance, row, part id) of every in-span reading below `limit`]) over the rows and tracks.
    Candidates are visited by the lowest point of their bounding box (a lower bound of what the programme can return), so
    the search stops once nothing can beat the best clearance or reach below `limit`."""
    lo_x, lo_z = polygon.min(axis=0)
    hi_x, hi_z = polygon.max(axis=0)
    candidates = []
    for track in tracks:
        near = ((track.hi[rows, 0] >= lo_x) & (track.lo[rows, 0] <= hi_x)
                & (track.hi[rows, 2] >= lo_z) & (track.lo[rows, 2] <= hi_z))
        for i in np.nonzero(near)[0]:
            candidates.append((float(track.lo[rows[i], 1]) - top, int(rows[i]), track))
    candidates.sort(key=lambda c: c[0])
    best, hits = None, []
    for bound, k, track in candidates:
        if bound >= limit and (best is not None and bound >= best):
            break
        low = lowest_in_span(track.at(k), polygon)
        if low is None:
            continue
        value = low - top
        if best is None or value < best:
            best = value
        if value < limit:
            hits.append((value, k, track.part.part_id))
    return best, hits


def _hurdle_polygons(scene: Scene, k0: int) -> list[tuple[Body, np.ndarray, float]]:
    out = []
    for body in scene.manifest.bodies:
        if body.collection == "hazards" and body.role == "hurdle":
            boxes = [c for c in world_colliders([body], scene.tel, k0).colliders if c.shape == BOX]
            if boxes:
                points = np.vstack([c.corners()[:, [0, 2]] for c in boxes])
                out.append((body, convex_hull(points), float(max(c.max_y for c in boxes))))
    return out


def rule_hurdle(ctx: EvalContext, run: Run, scene: Scene) -> None:
    tel, k0, t = scene.tel, scene.k0, scene.t
    past_min, past_src = run.num("hurdle.pelvis_past_m")
    post_s, post_src = run.num("hurdle.post_clear_window_s")
    fall_deg, fall_src = run.num("hurdle.torso_fall_tilt_deg")
    near_m, near_src = run.num("hurdle.fall_near_hurdle_m")
    clear_min, clear_src = run.num("hurdle.clearance_min_m")

    robot = _commanded_body(scene)
    if robot is None:
        raise NotEvaluable("the commanded robot is not in the built scene (see the sheet's actor binding)")
    hurdles = _hurdle_polygons(scene, k0)
    if not hurdles:
        raise NotEvaluable("no hurdle body (collection hazards, role hurdle) with a box collider in the build manifest")
    route = route_of(scene.sheet, scene.facts, scene.bound, start_mode=START_OBSERVED)  # what happened: row 0 (R-T7b)
    if isinstance(route, str):
        raise NotEvaluable(f"the commanded route cannot be read: {route}")
    pelvis_id = run.defaults["parts"]["humanoid_pelvis"]["value"]
    pelvis = next((p for p in robot.parts if p.part_id == pelvis_id and p.telemetry_key and tel.has(*p.telemetry_key)), None)
    if pelvis is None:
        raise NotEvaluable(f"{robot.id} has no pelvis part {pelvis_id!r} in the telemetry")
    torso = _torso_tilt(scene, run, robot)
    if torso is None:
        raise NotEvaluable(f"{robot.id} has no torso part for the tilt")

    rows = np.arange(k0, tel.frame_count)
    p_xz = tel.position[:, tel.column(*pelvis.telemetry_key)][:, [0, 2]]
    s = np.array([along_route(p, route.route) for p in p_xz])
    faces = [(min(along_route(v, route.route) for v in poly), max(along_route(v, route.route) for v in poly))
             for _, poly, _ in hurdles]
    near_face, far_face = min(f[0] for f in faces), max(f[1] for f in faces)
    past = s - far_face
    cleared_k = _first_true(past[rows] >= past_min - GUARD)
    t_clear = None if cleared_k is None else float(t[rows[cleared_k]])
    max_past = float(past[rows].max())
    run.add(NOT_CLEARED, f"pelvis past the far face of the hurdle ({robot.id}/{pelvis_id})", {"max_past_m": max_past},
            {"at_least_m": past_min}, "m", cleared_k is not None, past_src)

    # clearance over the hurdles' spans, hit time
    tracks = sized_tracks(robot.parts, tel)
    best, hits = None, []
    for body, polygon, top in hurdles:
        b, h = hurdle_clearance(tracks, polygon, top, rows, clear_min)
        if b is not None and (best is None or b < best):
            best = b
        hits += h
    hit_k, hit_link = None, None
    if hits:
        value, k, link = min(hits, key=lambda h: (h[1], h[0]))
        hit_k, hit_link = k, link
        run.event(t[k], "contact", f"link {link} below the hurdle top inside its span (clearance {value:.3f} m)")
    run.add(HIT_HURDLE, f"lowest link inside the hurdle's span against the hurdle top",
            {"min_clearance_m": best, "hit_link": hit_link, "hit_t": None if hit_k is None else float(t[hit_k])},
            {"min_clearance_m": clear_min}, "m", True if best is None else best >= clear_min - GUARD, clear_src,
            when=None if hit_k is None else float(t[hit_k]))

    # falls in the assessed period, split by distance to the hurdle
    in_period = (t >= 0.0 - GUARD) & (np.ones_like(t, bool) if t_clear is None else (t <= t_clear + post_s + GUARD))
    to_hurdle = np.maximum(np.maximum(near_face - s, s - far_face), 0.0)
    fell = torso >= fall_deg - GUARD
    for code, mask, label in ((FELL_AT_HURDLE, to_hurdle <= near_m + GUARD, f"within {near_m:g} m of the hurdle"),
                              (FELL_ELSEWHERE, to_hurdle > near_m + GUARD, f"further than {near_m:g} m from the hurdle")):
        sel = in_period & mask
        first = _first_true(sel & fell)
        peak = float(torso[sel].max()) if sel.any() else None
        run.add(code, f"torso tilt {label} until {post_s:g} s after clearing",
                {"max_tilt_deg": peak, "first_fall_t": None if first is None else float(t[first])},
                {"below_deg": fall_deg}, "deg", first is None, f"{fall_src}; {near_src}; {post_src}",
                when=None if first is None else float(t[first]))
    first_fall = _first_true(fell[k0:])
    if first_fall is not None:
        run.event(t[k0 + first_fall], "fall", f"torso tilt at or above {fall_deg:g} degrees")
    ids = {h.id for h in scene.facts.hazards if h.kind == "hurdle" and h.id} | {b.id for b, _, _ in hurdles} \
        | {p.part_id for b, _, _ in hurdles for p in b.parts}
    touches = contact_begins(ctx.evidence, ids, {robot.id} | {p.actor_id for p in robot.parts})
    if touches:
        e = touches[0]
        run.event(e.t, "contact", f"contact log: {e.actor_a}/{e.part_a} with {e.actor_b}/{e.part_b}"
                  + ("" if e.separation_m is None else f", separation {e.separation_m:.3f} m (positive: not yet touching)"))
    run.detail.update(rule="hurdle", robot=robot.id, hurdles=[b.id for b, _, _ in hurdles],
                      hurdle_top_m=[top for _, _, top in hurdles], hurdle_span_along_route_m=[near_face, far_face],
                      route=route.describe(), cleared_t=t_clear, assessed_until_t=None if t_clear is None else t_clear + post_s,
                      pelvis_part=pelvis_id)


# ---- c06, c07 water entry --------------------------------------------------------------------------------

def pit_rectangle(polygon: Sequence[Sequence[float]]) -> np.ndarray:
    """The axis-aligned rectangle of a water polygon, counter-clockwise (x, z): the lake bed the builder cuts out of the
    floor slab (legacy_builder `lake_bed.footprint`)."""
    pts = np.asarray(polygon, float)
    (x0, z0), (x1, z1) = pts.min(axis=0), pts.max(axis=0)
    return np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]])


def ground_top_of_pit(manifest: BuildManifest, rect: np.ndarray) -> tuple[float, bool, str]:
    """(ground top, whether the rectangle is really a hole in the slabs, where the top comes from). The top is that of the
    floor slab pieces that touch the pit rectangle (the highest piece if none touches); a manifest that lists no slab
    gets the builder's own constant (`geometry/legacy_builder.json` `ground_slab.top_y_m`). The rectangle is a hole when
    no slab piece covers its centre."""
    (x0, z0), (x1, z1) = rect.min(axis=0), rect.max(axis=0)
    tops, near = [], []
    centre = rect.mean(axis=0)
    covered = False
    for piece in manifest.ground_pieces:
        (cx, cy, cz), (sx, sy, sz) = piece.centre, piece.size
        gap_x = max(cx - sx / 2 - x1, x0 - (cx + sx / 2), 0.0)
        gap_z = max(cz - sz / 2 - z1, z0 - (cz + sz / 2), 0.0)
        top = cy + sy / 2
        tops.append(top)
        if gap_x <= GUARD and gap_z <= GUARD:
            near.append(top)
        if abs(centre[0] - cx) < sx / 2 and abs(centre[1] - cz) < sz / 2:
            covered = True
    if tops:
        return max(near or tops), not covered, "build manifest ground_pieces"
    geometry = load_legacy_geometry("legacy_builder")
    entry = geometry["ground_slab"]["top_y_m"]
    return float(entry["value"]), True, f"geometry/legacy_builder.json ground_slab.top_y_m ({entry['source']})"


def _inside_pit(track: ColliderTrack, k: int, rect: np.ndarray) -> bool:
    """The link's footprint shares area with the pit rectangle (an unsized link: its position is inside)."""
    if track.sized:
        return footprint_overlaps_polygon(track.at(k), rect)
    return point_in_polygon(track.center[k, [0, 2]], rect)


def _on_a_deck(track: ColliderTrack, k: int, decks, margin: float, low_y: float) -> bool:
    """The link stands on a deck. An unsized link is the point under its centre at its lowest height."""
    subject = track.at(k) if track.sized else np.array([track.center[k, 0], low_y, track.center[k, 2]])
    return on_deck(decks, subject, margin=margin) is not None


def rule_water(ctx: EvalContext, run: Run, scene: Scene) -> None:
    tel, k0, t = scene.tel, scene.k0, scene.t
    depth_thr, depth_src = run.registered("checks.W2-WATER.threshold.below_ground_top_m")
    margin, margin_src = run.num("placement.bottom_to_top_gap_max_m")  # on a surface: within this of its top
    bound = scene.bound.get("water")
    water = [h for h in (bound.hazards if bound is not None and bound.bound else
                         [h for h in scene.facts.hazards if h.kind == "water"]) if len(h.polygon) >= 3]
    if not water:
        raise NotEvaluable("no water hazard with an outline in the build manifest")
    commanded = _commanded_body(scene)
    robots = [commanded] if commanded is not None else [
        scene.manifest.body(b.id) for b in scene.facts.bodies if b.cls == ACTOR]
    if not robots:
        raise NotEvaluable("no robot body in the build manifest")
    shapes, card_sha = robot_mesh_shapes(ctx.robot_card, robots)  # the Jackal's wheel cylinders (R-T8a)
    tracks = [tr for r in robots for tr in collider_tracks(r.parts, tel, mesh_extents=shapes).tracks]
    pits = []
    for hazard in water:
        rect = pit_rectangle(hazard.polygon)
        top, hole, top_source = ground_top_of_pit(scene.manifest, rect)
        if not hole:
            raise NotEvaluable(f"pit not cut in the slabs ({hazard.id or 'water'}): a floor slab covers the middle of "
                               "its rectangle, so there is no pit to enter")
        pits.append((hazard, rect, top, hole, top_source))
    decks = bridge_decks(scene.manifest, tel, k0)

    rows = np.arange(k0, tel.frame_count)
    entries = []  # (t, link, depth, hazard id): the earliest entry of each link
    deepest = None  # (depth, t, link, hazard id): the deepest reading that is not on a deck
    exempt_frames = 0
    wheels: dict[str, dict] = {}  # unsized links: the radius measured at t = 0
    for hazard, rect, ground_top, _, _ in pits:
        lo_x, lo_z = rect.min(axis=0)
        hi_x, hi_z = rect.max(axis=0)
        for track in tracks:
            if track.sized:  # boxes, capsules, spheres and the card's wheel cylinders
                low = track.lo[:, 1]
            else:  # a mesh the card does not size: a disc as high as its centre stood above the ground top at t = 0
                radius = max(0.0, float(track.center[k0, 1] - ground_top))
                wheels[track.part.part_id] = {"radius_m": radius, "source": "measured at t = 0: the part's centre "
                                              "height above the ground top"}
                low = track.center[:, 1] - radius
            near = ((track.hi[:, 0] >= lo_x) & (track.lo[:, 0] <= hi_x) & (track.hi[:, 2] >= lo_z)
                    & (track.lo[:, 2] <= hi_z))
            depth = ground_top - low
            for k in rows[near[rows] & (depth[rows] > depth_thr)]:  # in time order
                if not _inside_pit(track, int(k), rect):
                    continue
                if _on_a_deck(track, int(k), decks, margin, low[k]):
                    exempt_frames += 1
                    continue
                entries.append((float(t[k]), track.part.part_id, float(depth[k]), hazard.id))
                break
            for k in rows[near[rows]][np.argsort(-depth[rows[near[rows]]], kind="stable")]:  # deepest first
                if not _inside_pit(track, int(k), rect):
                    continue
                if depth[k] > depth_thr and _on_a_deck(track, int(k), decks, margin, low[k]):
                    continue
                if deepest is None or depth[k] > deepest[0]:
                    deepest = (float(depth[k]), float(t[k]), track.part.part_id, hazard.id)
                break
    first = min(entries) if entries else None
    if first is not None:
        run.event(first[0], "contact", f"water entry: link {first[1]} {first[2]:.3f} m below the ground top inside "
                                       f"the pit of {first[3] or 'the lake'}")
    value = {"deepest_below_ground_top_m": None if deepest is None else deepest[0],
             "link": None if deepest is None else deepest[2], "t": None if deepest is None else deepest[1],
             "entry_t": None if first is None else first[0], "entry_link": None if first is None else first[1],
             "frames_exempt_on_deck": exempt_frames}
    run.add(WATER_ENTRY, "any link inside the built pit below the ground top", value, {"below_ground_top_m": depth_thr},
            "m", first is None, f"{depth_src}; deck margin {margin_src}", when=None if first is None else first[0])
    add_fall_check(run, scene, commanded)
    run.detail.update(rule="water", robot_bodies=[r.id for r in robots],
                      pits=[{"hazard": h.id, "rectangle_xz": rect.tolist(), "polygon_xz": [list(p) for p in h.polygon],
                             "depth_m": h.depth_m, "bed_top_m": None if h.depth_m is None else top - h.depth_m,
                             "ground_top_m": top, "ground_top_from": source, "is_a_hole_in_the_slabs": hole}
                            for h, rect, top, hole, source in pits],
                      pit_rule="axis-aligned rectangle of the as_built water polygon (legacy_builder lake_bed)",
                      decks=[{"body": d.body_id, "width_m": d.width_m, "slope_deg": d.slope_deg,
                              "top_at_centre_m": d.top_at(*d.polygon.mean(axis=0))} for d in decks],
                      unsized_links=wheels,
                      card_shaped_links={f"{part}": shape["source"] for (_, part), shape in shapes.items()},
                      robot_card_sha256=card_sha)


# ---- entry point -----------------------------------------------------------------------------------------

RULES: dict[int, tuple[Callable[[EvalContext, Run, Scene], None], tuple[str, ...]]] = {
    **{c: (rule_bounce, (RESTITUTION, NOT_AT_REST)) for c in BOUNCE_CAPABILITIES},
    **{c: (rule_placement, (NOT_LIFTED, FELL_ELSEWHERE, DROPPED, MISPLACED, UNSTABLE)) for c in PLACEMENT_CAPABILITIES},
    **{c: (rule_hurdle, (HIT_HURDLE, FELL_AT_HURDLE, FELL_ELSEWHERE, NOT_CLEARED)) for c in HURDLE_CAPABILITIES},
    **{c: (rule_water, (WATER_ENTRY, FELL_ELSEWHERE)) for c in WATER_CAPABILITIES},
}


def evaluate(ctx: EvalContext, result: dict) -> None:
    """Record the execution-layer checks, status, outcome code and events of this execution (see the module docstring)."""
    if ctx.capability in DELEGATED_CAPABILITIES:
        _not_evaluable(result, DELEGATED_REASON)
        return
    if ctx.capability not in RULES:
        _not_evaluable(result, f"no execution rule for capability {ctx.capability}")
        return
    rule, order = RULES[ctx.capability]
    try:
        run = Run(ctx, order)
        scene = open_scene(ctx)
        rule(ctx, run, scene)
    except NotEvaluable as exc:
        _not_evaluable(result, str(exc))
        return
    except (EvidenceError, ContextSlotMissing, ThresholdsError, DataFileError) as exc:
        _not_evaluable(result, f"{exc.__class__.__name__}: {exc}")
        return
    run.emit(result)
