"""The frozen lint suite of offline study O7 (06 §10; S3-B36; Prereg-1 item 11).

O7 asks whether a cheap competitor would have caught what MA catches in motion (H-L: "a frozen lint
suite plus the kinematic simulator L-sim catch fewer than 80% of Track G dynamic failures"; 01).  06
§10 fixes the competitor: "a frozen lint suite (spec, geometry, static physics) plus L-sim", used in
no cell, run by no model, "written by E2 from class descriptions (not fixtures) in a fixed 2
person-day budget", and hashed in Prereg-1.  This module is that suite; :mod:`scenelab.eval_v2.lsim`
is L-sim.

**Written from descriptions.**  The rules come from the lintability classes of 05 §9.1 (LINT-spec: "a
spec-structure lint would catch it (e.g. a light attached to a moving body)"; LINT-geom: "a geometric
or kinematic forward lint would catch it (routes, schedules, camera distance, turn sweep)"), from 06
§10's "spec, geometry, static physics", and from what the template states about itself (03 §8.1's
navigation roles, 05 §5's robots, the ``UnityProjectV2`` constants and the capture rule).  No rule
reads the defect library or a fixture, no threshold is a seeded value, and rule names are generic
(like gate names, never a defect's).  The thresholds are the template's constants and the gate
registry's tolerances (``TEMPLATE`` below names the source of each).

**Layers.**  Each rule belongs to one layer, reported as its class:

* ``VIS-0``: the shared t = 0 pre-check itself (``contracts.v2.precheck``), so what is visible at t = 0
  shows as such;
* ``LINT-spec``: spec structure (light parenting, shadow flags, the humanoid's offsets and speed);
* ``LINT-geom``: geometry and kinematics through L-sim (contacts with what the planner does not see,
  the turn sweep, mover schedules, attached lights that move, shadows beyond the shadow distance);
* ``static-physics``: steps above a robot's climb, slopes past its tip-over angle or its traction, and
  tipping under the controller's braking (06 §10's third part; outside 05 §9.1's four classes, so a
  hit on an EMERGENT task shows as static physics, not as a relabelling).

**Severity.**  An ``error`` predicts a failure of a named registry gate; a ``warning`` marks a
structure that no gate measures as such (an unfixed light on a moving body, a mover the planner does
not see crossing the route at some time).  The preregistered reading of "caught" is *any error*
(``LintReport.caught``); :func:`o7_scores` also gives the gate-matched and the any-finding readings.

The suite's hash (:func:`suite_sha256`) covers this file and L-sim's; ``config/lint_suite_v1.lock.json``
records it at the freeze, and a change to either file after the freeze is a new suite version, not an
edit of the lock.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, Literal

from scenelab.contracts.common import ContractModel, canonical_json_bytes, sha256_hex
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import SUN, WORLD
from scenelab.contracts.v2.geometry import (
    Obb2,
    Point,
    heading,
    interval_overlap,
    point_segment_distance,
    right_of,
    segment_hits_obb,
    segments_cross,
)
from scenelab.contracts.v2.goal import (
    GoalSpec,
    LightFixedRequirement,
    ObLight,
    ObShadow,
    ShadowVisibleRequirement,
)
from scenelab.contracts.v2.precheck import (
    OVERLAP_TOL_M,
    SUPPORT_TOL_M,
    precheck_errors,
    wall_pieces,
)
from scenelab.contracts.v2.scene import (
    RampFeature,
    RoomShellSpec,
    SceneSpec,
    YardShellSpec,
    shell_features,
)
from scenelab.eval_v2 import lsim
from scenelab.eval_v2.stats import wilson
from scenelab.verify_v2.registry import DYNAMIC, STATIC

SUITE_ID: Final = "lint_suite_v1"
LOCK_PATH: Final = Path("config") / "lint_suite_v1.lock.json"
# The files the suite hash covers, relative to this package (and as the repository names them).
SUITE_FILES: Final[tuple[str, ...]] = ("lint.py", "lsim.py")
REPO_PREFIX: Final = "src/scenelab/eval_v2/"

LintClass = Literal["VIS-0", "LINT-spec", "LINT-geom", "static-physics"]
Severity = Literal["error", "warning"]

_STATIC = {g.gate: g for g in STATIC}
G_PENETRATION: Final = "H.static_penetration"
G_SUPPORT: Final = "H.support"
G_FEET: Final = "H.foot_floor_contact"
G_DM2A: Final = "H.dyn_robot_penetration"
G_BLOCKED: Final = "H.dyn_blocked_at_start"
G_STUCK: Final = "H.dyn_stuck"
G_ARRIVAL: Final = "H.dyn_arrival"
G_SKATING: Final = "H.dyn_foot_skating"
G_TIPOVER: Final = "H.dyn_tipover"
G_LPI: Final = "H.dyn_light_pose"
G_SHADOW: Final = "H.dyn_shadow_presence"
G_NOT_THERE: Final = (G_STUCK, G_ARRIVAL)

# Template-owned numbers the rules read, each from where the template states it (none is a seeded
# value).  Robot footprints come from the catalogue; LPI's and the foot-floor tolerances from the
# registry.
TEMPLATE: Final[dict[str, dict[str, float]]] = {
    # JackalBody.cs (A01's URDF dimensions; the NavMesh agent's step climb and slope limit; the
    # reference controller's braking) and TemplatePhysics.cs (every floor, curb and ramp; friction
    # combined by the minimum, 05 §5.1).
    "jackal_ab_v1": {
        "wheelbase_m": 0.262,
        "track_m": 0.37559,
        "step_climb_m": 0.06,
        "slope_limit_deg": 30.0,
        "decel_m_s2": 2.0,
        "floor_friction": 0.8,
    },
    # HumanoidBody.cs (CharacterController step offset and slope limit) and the T8 record's walk
    # threshold of Starter Assets' blend tree (docs/stage3/assets/t8_starter_assets_licence_record.md).
    "humanoid_kin_v1": {
        "step_climb_m": 0.20,
        "slope_limit_deg": 45.0,
        "walk_clip_m_s": 2.0,
    },
}
GRAVITY_M_S2: Final = 9.81


@dataclass(frozen=True)
class Rule:
    rule_id: str
    lint_class: LintClass
    gates: tuple[str, ...]  # the registry gates a hit predicts (the first is the main one)
    description: str


RULES: Final[tuple[Rule, ...]] = (
    Rule(
        "L0.precheck",
        "VIS-0",
        (G_PENETRATION, G_SUPPORT, G_BLOCKED),
        "The shared t = 0 pre-check fails: box overlap, out of bounds, support, or a body or wall in "
        "the straight route corridor (05 §9.1); what fails here is visible at t = 0.",
    ),
    Rule(
        "LS.light_on_moving_body",
        "LINT-spec",
        (G_LPI,),
        "The sun or a light is attached to a body that moves (a robot, a mover, a dynamic prop): its "
        "pose changes with the body's.  Error for the sun and for a light the GoalSpec fixes.",
    ),
    Rule(
        "LS.shadow_caster_off",
        "LINT-spec",
        (G_SHADOW,),
        "A required shadow caster (every robot, every OB-SHADOW or shadow_visible subject) has "
        "cast_shadows off.",
    ),
    Rule(
        "LS.sun_without_shadows",
        "LINT-spec",
        (G_SHADOW,),
        "Shadows are required (every robot is a required caster) but the sun casts none: shadow mode "
        "none, zero intensity or the sun on the horizon.",
    ),
    Rule(
        "LS.base_offset_off_floor",
        "LINT-spec",
        (G_FEET,),
        "The humanoid's base offset puts its feet further from the floor than the foot-floor "
        "contact tolerance.",
    ),
    Rule(
        "LS.speed_above_walk_clip",
        "LINT-spec",
        (G_SKATING,),
        "The humanoid's speed is above its walk clip's natural speed, so the blend leaves the walk.",
    ),
    Rule(
        "LG.opening_below_nav_width",
        "LINT-geom",
        (G_BLOCKED,),
        "The route passes a doorway no wider than twice the robot's navigation radius: the bake erodes "
        "it shut, so no t = 0 path goes through it.",
    ),
    Rule(
        "LG.goal_inside_nav_margin",
        "LINT-geom",
        (G_ARRIVAL,),
        "The goal lies closer to a wall, the yard's edge or a body the planner avoids than the "
        "navigation radius less the arrival radius: the nearest point the NavMesh reaches is outside "
        "the arrival radius.",
    ),
    Rule(
        "LG.sim_contact",
        "LINT-geom",
        (G_DM2A, G_STUCK, G_ARRIVAL),
        "L-sim: driving along the t = 0 path at its nominal timing, the robot's footprint (plus the "
        "pre-check's corridor margin) meets a body its planner does not see (an ignored or unbaked "
        "object, a non-carving mover where its schedule puts it then, a dynamic prop, the other robot).",
    ),
    Rule(
        "LG.sim_turn_sweep",
        "LINT-geom",
        (G_DM2A,),
        "L-sim: an in-place turn of the stop-and-rotate follower sweeps the footprint's corners into "
        "a body its planner does not see.",
    ),
    Rule(
        "LG.unplanned_mover_crosses_route",
        "LINT-geom",
        (G_DM2A, G_STUCK, G_ARRIVAL),
        "A mover the planner does not see (not carving) enters the route corridor at some time, "
        "whether or not the robot is there then (warning; the timed answer is LG.sim_contact).",
    ),
    Rule(
        "LG.sim_light_moves",
        "LINT-geom",
        (G_LPI,),
        "L-sim: a light the GoalSpec fixes (or the sun) is attached to a body whose motion moves or "
        "turns it past the light-pose tolerance.",
    ),
    Rule(
        "LG.shadow_beyond_distance",
        "LINT-geom",
        (G_SHADOW,),
        "L-sim: a required caster's shadow is in view of the family's shadow-reference camera but "
        "farther from it than the URP shadow distance, so it fades.",
    ),
    Rule(
        "LP.step_above_climb",
        "static-physics",
        (*G_NOT_THERE, G_DM2A),
        "The route crosses a threshold or curb higher than the robot's step climb.",
    ),
    Rule(
        "LP.slope_above_limit",
        "static-physics",
        G_NOT_THERE,
        "The route climbs a ramp steeper, along its travel, than the robot's slope limit.",
    ),
    Rule(
        "LP.static_tip_over",
        "static-physics",
        (G_TIPOVER,),
        "The Jackal crosses a ramp whose slope, along or across its travel, reaches its static "
        "tip-over angle for the centre-of-mass height it carries.",
    ),
    Rule(
        "LP.traction_below_slope",
        "static-physics",
        G_NOT_THERE,
        "The Jackal's effective wheel friction (the lesser of its wheels' and the floor's) is below "
        "the tangent of a ramp it climbs, so it slides back.",
    ),
    Rule(
        "LP.brake_tip_over",
        "static-physics",
        (G_TIPOVER,),
        "Under the reference controller's braking the Jackal's centre of mass is high enough to tip "
        "it forward (deceleration over g above half the wheelbase over the height).",
    ),
)
RULE_BY_ID: Final[dict[str, Rule]] = {r.rule_id: r for r in RULES}


class Finding(ContractModel):
    rule: str
    lint_class: str
    gates: list[str]
    severity: Severity
    pointer: str
    message: str
    observed: float | None = None
    limit: float | None = None
    t_s: float | None = None


class LintReport(ContractModel):
    suite: str
    suite_sha256: str
    spec_sha256: str
    goal_id: str | None
    path_source: dict[str, Literal["spec_route", "given"]]
    findings: list[Finding]
    classes: list[str]  # the classes with at least one error, in RULES order
    caught: bool  # any error: the preregistered reading


def _finding(
    rule_id: str,
    severity: Severity,
    pointer: str,
    message: str,
    *,
    observed: float | None = None,
    limit: float | None = None,
    t_s: float | None = None,
) -> Finding:
    rule = RULE_BY_ID[rule_id]
    return Finding(
        rule=rule_id,
        lint_class=rule.lint_class,
        gates=list(rule.gates),
        severity=severity,
        pointer=pointer,
        message=message,
        observed=None if observed is None else round(observed, 4),
        limit=None if limit is None else round(limit, 4),
        t_s=t_s,
    )


# --- the suite's identity --------------------------------------------------------------------------
def suite_files() -> dict[str, str]:
    """SHA-256 of each suite file (line endings normalised to LF), keyed by its repository path."""
    here = Path(__file__).resolve().parent
    return {
        REPO_PREFIX + name: hashlib.sha256(
            (here / name).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for name in SUITE_FILES
    }


def suite_sha256() -> str:
    return sha256_hex(canonical_json_bytes({"suite": SUITE_ID, "files": suite_files()}))


# --- VIS-0: the shared pre-check -------------------------------------------------------------------
_PRECHECK_GATE: Final = {
    "overlap": G_PENETRATION,
    "out_of_bounds": G_PENETRATION,
    "support": G_SUPPORT,
    "corridor": G_BLOCKED,
}


def _precheck(spec: SceneSpec, catalogue: Catalogue) -> list[Finding]:
    out = []
    for err in precheck_errors(spec, catalogue):
        f = _finding(
            "L0.precheck",
            "error",
            err.pointer or "",
            f"pre-check {err.code}: {err.message}",
            observed=err.observed if isinstance(err.observed, int | float) else None,
            limit=err.limit if isinstance(err.limit, int | float) else None,
        )
        gate = _PRECHECK_GATE.get(err.code)
        out.append(f.model_copy(update={"gates": [gate] if gate else f.gates}))
    return out


# --- LINT-spec --------------------------------------------------------------------------------------
def _fixed_lights(goal: GoalSpec | None) -> set[str]:
    """The lights LPI checks: OB-LIGHT subjects and light_fixed requirements (``sun`` for the sun)."""
    out: set[str] = set()
    if goal is None:
        return out
    for ob in goal.obligations:
        if isinstance(ob, ObLight):
            out.update(ob.subject_ids)
    for req in goal.dynamic_requirements:
        if isinstance(req, LightFixedRequirement):
            out.update(req.light_ids)
    return out


def _moving_bodies(spec: SceneSpec) -> dict[str, str]:
    out = {rid: "a robot" for rid in spec.robots}
    for oid, obj in spec.objects.items():
        if obj.motion.kind != "none":
            out[oid] = f"a {obj.motion.kind} mover"
        elif obj.physics.role == "dynamic_prop":
            out[oid] = "a dynamic prop"
    return out


def _required_casters(spec: SceneSpec, goal: GoalSpec | None) -> dict[str, str]:
    """Caster id -> why it must cast: DM1a measures every robot and every OB-SHADOW subject, and a
    shadow_visible requirement names its subjects."""
    out = {rid: "a robot (DM1a measures every robot)" for rid in spec.robots}
    if goal is not None:
        for ob in goal.obligations:
            if isinstance(ob, ObShadow):
                out.update({s: "an OB-SHADOW subject" for s in ob.subject_ids})
        for req in goal.dynamic_requirements:
            if isinstance(req, ShadowVisibleRequirement):
                out.update({s: "a shadow_visible subject" for s in req.subject_ids})
    return out


def _spec_rules(spec: SceneSpec, goal: GoalSpec | None) -> list[Finding]:
    out: list[Finding] = []
    moving = _moving_bodies(spec)
    fixed = _fixed_lights(goal)
    sun = spec.lighting.sun
    attached = [(SUN, "/lighting/sun/attach_to", sun.attach_to)] + [
        (lid, f"/lighting/lights/{lid}/attach_to", light.attach_to)
        for lid, light in sorted(spec.lighting.lights.items())
    ]
    for lid, pointer, target in attached:
        if target == WORLD or target not in moving:
            continue
        severity: Severity = "error" if lid == SUN or lid in fixed else "warning"
        name = "the sun" if lid == SUN else f"light {lid}"
        out.append(
            _finding(
                "LS.light_on_moving_body",
                severity,
                pointer,
                f"{name} is attached to {target}, {moving[target]}",
            )
        )
    casters = _required_casters(spec, goal)
    for cid, why in sorted(casters.items()):
        if cid in spec.robots:
            flag, pointer = (
                spec.robots[cid].render.cast_shadows,
                f"/robots/{cid}/render/cast_shadows",
            )
        elif cid in spec.objects:
            flag, pointer = (
                spec.objects[cid].render.cast_shadows,
                f"/objects/{cid}/render/cast_shadows",
            )
        else:
            continue
        if flag == "off":
            out.append(
                _finding("LS.shadow_caster_off", "error", pointer, f"{cid}, {why}, casts no shadow")
            )
    reasons = []
    if sun.shadows == "none":
        reasons.append("its shadow mode is none")
    if sun.intensity <= 0.0:
        reasons.append("its intensity is 0")
    if sun.elevation_deg <= 0.0:
        reasons.append("it is on the horizon")
    if reasons:
        out.append(
            _finding(
                "LS.sun_without_shadows",
                "error",
                "/lighting/sun",
                "required casters need the sun's shadows, but " + " and ".join(reasons),
            )
        )
    feet = float(_STATIC[G_FEET].threshold or 0.0)
    walk = TEMPLATE["humanoid_kin_v1"]["walk_clip_m_s"]
    for rid, robot in sorted(spec.robots.items()):
        if robot.prefab_id != "humanoid_kin_v1":
            continue
        offset = robot.params.base_offset_m or 0.0
        if abs(offset) > feet:
            out.append(
                _finding(
                    "LS.base_offset_off_floor",
                    "error",
                    f"/robots/{rid}/params/base_offset_m",
                    f"{rid}'s base offset moves its feet {offset:+.3f} m off the floor",
                    observed=offset,
                    limit=feet,
                )
            )
        if robot.max_speed_m_s > walk:
            out.append(
                _finding(
                    "LS.speed_above_walk_clip",
                    "warning",
                    f"/robots/{rid}/max_speed_m_s",
                    f"{rid} walks at up to {robot.max_speed_m_s:.2f} m/s, above the walk clip's "
                    f"{walk:.2f} m/s",
                    observed=robot.max_speed_m_s,
                    limit=walk,
                )
            )
    return out


# --- LINT-geom: routes against the navigation radius -----------------------------------------------
_NAV = next(g for g in DYNAMIC if g.gate == G_BLOCKED).params
NAV_RADIUS_M: Final[dict[str, float]] = {
    "jackal_ab_v1": _NAV["radius_jackal_m"],
    "humanoid_kin_v1": _NAV["radius_humanoid_m"],
}
ARRIVAL_RADIUS_M: Final = next(g for g in DYNAMIC if g.gate == G_ARRIVAL).params["goal_radius_m"]


def _doorways(shell: RoomShellSpec) -> list[tuple[str, Point, Point, float]]:
    """Each doorway (an opening with no sill) as its gap on the wall line: id, ends, width."""
    out = []
    for oid, opening in sorted(shell.openings.items()):
        if opening.sill_m > SUPPORT_TOL_M:
            continue
        ref = opening.wall_ref
        room = shell.rooms.get(ref.room_id)
        if room is None or ref.edge >= len(room.polygon):
            continue
        va, vb = room.polygon[ref.edge], room.polygon[(ref.edge + 1) % len(room.polygon)]
        span = math.hypot(vb.x - va.x, vb.z - va.z)
        dx, dz = (vb.x - va.x) / span, (vb.z - va.z) / span
        s0, s1 = ref.offset_m - opening.width_m / 2, ref.offset_m + opening.width_m / 2
        out.append(
            (
                oid,
                (va.x + s0 * dx, va.z + s0 * dz),
                (va.x + s1 * dx, va.z + s1 * dz),
                opening.width_m,
            )
        )
    return out


def _point_box_distance(p: Point, box: Obb2) -> float:
    rx, rz = right_of(box.yaw_deg)
    fx, fz = heading(box.yaw_deg)
    dx, dz = p[0] - box.cx, p[1] - box.cz
    lx, lz = dx * rx + dz * rz, dx * fx + dz * fz
    return math.hypot(max(abs(lx) - box.hx, 0.0), max(abs(lz) - box.hz, 0.0))


def _edges(spec: SceneSpec) -> list[tuple[Point, Point]]:
    shell = spec.shell
    if isinstance(shell, RoomShellSpec):
        return wall_pieces(shell)
    if isinstance(shell, YardShellSpec):
        x, z = shell.extent_m.x_m, shell.extent_m.z_m
        c = [(0.0, 0.0), (x, 0.0), (x, z), (0.0, z)]
        return [(c[i], c[(i + 1) % 4]) for i in range(4)]
    return []


def _route_rules(
    spec: SceneSpec, catalogue: Catalogue, paths: Mapping[str, Sequence[Point]]
) -> list[Finding]:
    out: list[Finding] = []
    doors = _doorways(spec.shell) if isinstance(spec.shell, RoomShellSpec) else []
    edges = _edges(spec)
    seen = [b for b in lsim.scene_bodies(spec, catalogue) if b.planner_sees and not b.moves]
    edge_name = "a wall" if isinstance(spec.shell, RoomShellSpec) else "the yard's edge"
    for rid, robot in sorted(spec.robots.items()):
        radius = NAV_RADIUS_M[robot.prefab_id]
        crossed: set[str] = set()
        for a, b in pairwise(lsim.clean_path(paths[rid])):
            for oid, c0, c1, width in doors:
                if oid not in crossed and width <= 2 * radius and segments_cross(a, b, c0, c1):
                    crossed.add(oid)
                    out.append(
                        _finding(
                            "LG.opening_below_nav_width",
                            "error",
                            f"/shell/openings/{oid}/width_m",
                            f"{rid}'s route passes {oid}, {width:.2f} m wide, no wider than twice its "
                            f"{radius:.3f} m navigation radius",
                            observed=width,
                            limit=2 * radius,
                        )
                    )
        info = catalogue.robot_prefabs[robot.prefab_id]
        band = (robot.spawn.position.y, robot.spawn.position.y + info.height_m)
        g = (robot.goal.x, robot.goal.z)
        near: list[tuple[float, str]] = [
            (point_segment_distance(g, p, q), edge_name) for p, q in edges
        ]
        near += [
            (_point_box_distance(g, body.box_at(0.0)), body.ident)
            for body in seen
            if interval_overlap(band[0], band[1], body.y0, body.y1) > OVERLAP_TOL_M
        ]
        if not near:
            continue
        dist, what = min(near)
        margin = radius - ARRIVAL_RADIUS_M
        if dist < margin:
            out.append(
                _finding(
                    "LG.goal_inside_nav_margin",
                    "error",
                    f"/robots/{rid}/goal",
                    f"{rid}'s goal is {dist:.3f} m from {what}; the NavMesh keeps {radius:.3f} m "
                    f"from it, so the robot stops outside the {ARRIVAL_RADIUS_M:.2f} m arrival radius",
                    observed=dist,
                    limit=margin,
                )
            )
    return out


# --- LINT-geom: L-sim ----------------------------------------------------------------------------------
def _geom_rules(
    spec: SceneSpec,
    goal: GoalSpec | None,
    catalogue: Catalogue,
    paths: Mapping[str, Sequence[Point]],
    timelines: Mapping[str, Sequence[lsim.RobotPose]],
) -> list[Finding]:
    out: list[Finding] = []
    for c in lsim.contacts(spec, catalogue, timelines):
        rule = "LG.sim_turn_sweep" if c.phase == "turn" else "LG.sim_contact"
        how = "while turning in place" if c.phase == "turn" else "while driving"
        what = "moving " if c.body_moving else ""
        out.append(
            _finding(
                rule,
                "error",
                c.pointer,
                f"{c.robot_id} meets {what}{c.body_id}, which its planner does not see, {how} at "
                f"t = {c.t:.2f} s (gap {c.clearance_m:+.3f} m)",
                observed=c.clearance_m,
                limit=0.0,
                t_s=c.t,
            )
        )
    for rid in sorted(spec.robots):
        for oid, pointer, t in lsim.mover_sweeps_corridor(spec, catalogue, rid, paths[rid]):
            out.append(
                _finding(
                    "LG.unplanned_mover_crosses_route",
                    "warning",
                    pointer,
                    f"{oid} moves into {rid}'s route corridor from t = {t:.1f} s and is not carving",
                    t_s=t,
                )
            )
    fixed = _fixed_lights(goal)
    for d in lsim.light_drifts(spec, catalogue, timelines):
        if d.t_first is None or not (d.light_id == SUN or d.light_id in fixed):
            continue
        out.append(
            _finding(
                "LG.sim_light_moves",
                "error",
                d.pointer,
                f"{'the sun' if d.light_id == SUN else d.light_id} rides on {d.attach_to}: moved "
                f"{d.moved_m:.3f} m and turned {d.turned_deg:.2f} degrees, first past the tolerance "
                f"at t = {d.t_first:.2f} s",
                observed=d.turned_deg,
                limit=lsim.LPI_TURN_DEG,
                t_s=d.t_first,
            )
        )
    if goal is not None:
        for s in lsim.shadow_fades(spec, goal, catalogue, timelines):
            out.append(
                _finding(
                    "LG.shadow_beyond_distance",
                    "error",
                    "/lighting/urp/shadow_distance_m",
                    f"{s.caster_id}'s shadow is {s.distance_m:.1f} m from {s.camera} at "
                    f"t = {s.t_first:.1f} s, beyond the {s.shadow_distance_m:.1f} m shadow distance",
                    observed=s.distance_m,
                    limit=s.shadow_distance_m,
                    t_s=s.t_first,
                )
            )
    return out


# --- static physics ---------------------------------------------------------------------------------------
def _feature_box(feature: Any) -> Obb2:
    p = feature.pose
    return Obb2(p.position.x, p.position.z, feature.width_m / 2, feature.depth_m / 2, p.yaw_deg)


def _slopes(slope_deg: float, rel_deg: float) -> tuple[float, float]:
    """A ramp's slope along and across a travel direction ``rel_deg`` off the ramp's own."""
    g = math.tan(math.radians(slope_deg))
    r = math.radians(rel_deg)
    return (
        math.degrees(math.atan(g * abs(math.cos(r)))),
        math.degrees(math.atan(g * abs(math.sin(r)))),
    )


def _physics_rules(
    spec: SceneSpec, catalogue: Catalogue, paths: Mapping[str, Sequence[Point]]
) -> list[Finding]:
    out: list[Finding] = []
    features = shell_features(spec)
    for rid, robot in sorted(spec.robots.items()):
        const = TEMPLATE[robot.prefab_id]
        jackal = robot.prefab_id == "jackal_ab_v1"
        com = robot.payload.com_height_m
        if jackal and com <= 0.0:
            # A zero height keeps the chassis's own centre of mass (JackalDrive.ApplyPayload); half
            # the robot's height bounds it from above.
            com = catalogue.robot_prefabs[robot.prefab_id].height_m / 2
        tip_long = math.degrees(math.atan(const.get("wheelbase_m", 0.0) / 2 / com)) if jackal else 0
        tip_lat = math.degrees(math.atan(const.get("track_m", 0.0) / 2 / com)) if jackal else 0
        if jackal:
            need = const["decel_m_s2"] / GRAVITY_M_S2
            have = const["wheelbase_m"] / 2 / com
            if need >= have:
                out.append(
                    _finding(
                        "LP.brake_tip_over",
                        "error",
                        f"/robots/{rid}/payload/com_height_m",
                        f"{rid}'s centre of mass {com:.2f} m high tips it forward under the "
                        f"controller's {const['decel_m_s2']:.1f} m/s^2 braking",
                        observed=need,
                        limit=have,
                    )
                )
        mu = min(robot.params.wheel_friction or 0.0, const.get("floor_friction", 0.0))
        seen: set[tuple[str, str]] = set()
        for a, b in pairwise(lsim.clean_path(paths[rid])):
            heading = lsim.bearing_deg(a, b)
            for fid, feature in sorted(features.items()):
                if not segment_hits_obb(a, b, _feature_box(feature)):
                    continue
                pointer = f"/shell/features/{fid}"
                if not isinstance(feature, RampFeature):
                    if feature.height_m > const["step_climb_m"] and (fid, "step") not in seen:
                        seen.add((fid, "step"))
                        out.append(
                            _finding(
                                "LP.step_above_climb",
                                "error",
                                pointer + "/height_m",
                                f"{rid}'s route crosses {fid}, {feature.height_m:.3f} m high, above "
                                f"its {const['step_climb_m']:.2f} m step climb",
                                observed=feature.height_m,
                                limit=const["step_climb_m"],
                            )
                        )
                    continue
                along, across = _slopes(feature.slope_deg, heading - feature.pose.yaw_deg)
                checks: list[tuple[str, bool, str, float, float]] = [
                    (
                        "LP.slope_above_limit",
                        along > const["slope_limit_deg"],
                        f"climbs {fid} at {along:.1f} degrees, past its "
                        f"{const['slope_limit_deg']:.0f} degree slope limit",
                        along,
                        const["slope_limit_deg"],
                    )
                ]
                if jackal:
                    tip = min(tip_long - along, tip_lat - across)
                    checks.append(
                        (
                            "LP.static_tip_over",
                            tip <= 0.0,
                            f"crosses {fid} ({along:.1f} degrees along, {across:.1f} across) with "
                            f"tip-over angles {tip_long:.1f} and {tip_lat:.1f} degrees at a centre "
                            f"of mass {com:.2f} m high",
                            along,
                            tip_long,
                        )
                    )
                    slope_tan = math.tan(math.radians(along))
                    checks.append(
                        (
                            "LP.traction_below_slope",
                            mu < slope_tan,
                            f"climbs {fid} (tan {slope_tan:.2f}) with an effective friction of "
                            f"{mu:.2f}",
                            mu,
                            slope_tan,
                        )
                    )
                for rule, hit, text, observed, limit in checks:
                    if hit and (fid, rule) not in seen:
                        seen.add((fid, rule))
                        out.append(
                            _finding(
                                rule,
                                "error",
                                pointer + "/slope_deg",
                                f"{rid} {text}",
                                observed=observed,
                                limit=limit,
                            )
                        )
    return out


# --- the suite ----------------------------------------------------------------------------------------------
def lint_scene(
    spec: SceneSpec,
    catalogue: Catalogue,
    goal: GoalSpec | None = None,
    *,
    paths: Mapping[str, Sequence[Point]] | None = None,
) -> LintReport:
    """Run the frozen suite on one SceneSpec v2 (and its GoalSpec, when there is one).

    ``paths`` may give a robot's t = 0 path (for example the corners of its t = 0 navtrace sample);
    otherwise its spec route is used.  Rules that need the GoalSpec (fixed lights, OB-SHADOW
    subjects, the shadow-reference camera) are skipped without one."""
    given = dict(paths or {})
    route = {rid: list(given.get(rid) or lsim.route_points(spec, rid)) for rid in spec.robots}
    timelines = {rid: lsim.robot_timeline(spec, rid, route[rid]) for rid in spec.robots}
    findings = [
        *_precheck(spec, catalogue),
        *_spec_rules(spec, goal),
        *_route_rules(spec, catalogue, route),
        *_geom_rules(spec, goal, catalogue, route, timelines),
        *_physics_rules(spec, catalogue, route),
    ]
    order = {r.rule_id: i for i, r in enumerate(RULES)}
    findings.sort(key=lambda f: (order[f.rule], f.pointer, f.t_s or 0.0, f.message))
    erring = {f.lint_class for f in findings if f.severity == "error"}
    classes = [c for c in ("VIS-0", "LINT-spec", "LINT-geom", "static-physics") if c in erring]
    return LintReport(
        suite=SUITE_ID,
        suite_sha256=suite_sha256(),
        spec_sha256=spec.sha256(),
        goal_id=None if goal is None else str(goal.goal_id),
        path_source={
            rid: "given" if given.get(rid) else "spec_route" for rid in sorted(spec.robots)
        },
        findings=findings,
        classes=classes,
        caught=bool(erring),
    )


# --- O7's scoring ----------------------------------------------------------------------------------------------
DYNAMIC_GATES: Final[frozenset[str]] = frozenset(g.gate for g in DYNAMIC)


@dataclass(frozen=True)
class O7Item:
    """One O7 item: a scene's report and the gates that failed when it ran in Unity."""

    item_id: str
    failed_gates: tuple[str, ...]
    report: LintReport


def _rate(k: int, n: int) -> dict[str, Any]:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": None if n == 0 else round(k / n, 4), "wilson95": [lo, hi]}


def o7_scores(items: Sequence[O7Item]) -> dict[str, Any]:
    """H-L's recall on dynamic failures (items with a failed dynamic gate), with Wilson intervals, in
    three readings: any error (preregistered), an error predicting a gate that failed, any finding;
    and the share of passing items the suite flags (any error), for context."""
    failures = [i for i in items if DYNAMIC_GATES & set(i.failed_gates)]
    passes = [i for i in items if not i.failed_gates]

    def matched(i: O7Item) -> bool:
        failed = set(i.failed_gates)
        return any(f.severity == "error" and failed & set(f.gates) for f in i.report.findings)

    return {
        "suite": SUITE_ID,
        "suite_sha256": suite_sha256(),
        "dynamic_failures": len(failures),
        "passes": len(passes),
        "other_failures": len(items) - len(failures) - len(passes),
        "recall_any_error": _rate(sum(i.report.caught for i in failures), len(failures)),
        "recall_gate_matched": _rate(sum(matched(i) for i in failures), len(failures)),
        "recall_any_finding": _rate(sum(bool(i.report.findings) for i in failures), len(failures)),
        "flagged_passes": _rate(sum(i.report.caught for i in passes), len(passes)),
        "by_class": {
            c: sum(c in i.report.classes for i in failures)
            for c in ("VIS-0", "LINT-spec", "LINT-geom", "static-physics")
        },
    }
