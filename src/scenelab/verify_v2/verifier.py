"""The v2 verifier: every gate of one execution recomputed from its bytes (05 §10 and §11; S3-B12).

Inputs are the built spec, the frozen GoalSpec, the catalogue, the episode traces
(``objects.jsonl``, ``navtrace.jsonl``, ``lights.jsonl``), telemetry v2 and the builder's own facts
(compiled, EditMode tests, required-view masks, frames complete).  The output is a
:class:`GateReport` with the full DVC set; cells see only their part of it
(:mod:`scenelab.runs_v2.visibility`).  No model is consulted, ever.

The rendered-shadow gates DM1a and DM1b come from the episode's shadow probes when the caller passes their verdict
(:func:`scenelab.verify_v2.shadows.evaluate_shadows`, S3-B30); they stay soft until promoted.  Without a capture,
and for the exposure window (soft until calibrated on CAL4), the entries are reported with ``passed: null``.

``thresholds`` (default None: nothing changes) replaces gates' registry thresholds for 06 §6.3's threshold
sensitivity; DM1a then reads its probes' minimum presence against the given value instead of ``PRESENCE_MIN``.
"""

from __future__ import annotations

import dataclasses
import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Final
from uuid import UUID

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import SUN
from scenelab.contracts.v2.episode import EpisodeInputsV2
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.geometry import (
    segment_obb_distance,
)
from scenelab.contracts.v2.goal import ArrivalRequirement, GoalSpec, LightFixedRequirement, ObLight
from scenelab.contracts.v2.precheck import deepest_overlap
from scenelab.contracts.v2.scene import SceneSpec, shell_features
from scenelab.verify_v2.obligations import (
    ObligationResult,
    angle_deg,
    evaluate_obligations,
    forward,
    required_entities_present,
)
from scenelab.verify_v2.registry import STATIC, GateDef, gates_for
from scenelab.verify_v2.relations import evaluate_relations
from scenelab.verify_v2.shadows import ShadowVerdict
from scenelab.verify_v2.telemetry import EPISODE_ROWS, PRE_ROLL_ROWS, STEP_S, Telemetry
from scenelab.verify_v2.traces import EpisodeTrace

FLOOR_Y = 0.0


@dataclass(frozen=True)
class BuildFacts:
    """What the builder and its EditMode tests report for one job (S3-B23, S3-B31)."""

    compiled: bool
    editmode_passed: bool
    required_views_ok: bool
    frames_complete: bool


def _margin(value: float | None, threshold: float | None) -> float | None:
    if value is None or threshold is None or threshold == 0:
        return None
    return max(-1.0, min(1.0, (threshold - value) / threshold))


_ROBOT_CHECKS: Final = {
    "type": "prefab_id",
    "start_region": "spawn",
    "goal_region": "goal",
    "payload": "payload",
}


def _obligation_evidence(
    ob: ObligationResult, spec: SceneSpec
) -> tuple[float | None, float | None, list[str]]:
    """What a failed obligation measured and where a repair would write: the worst failing
    subject's distance and the limit it missed (OB-MOVE; OB-PROX's nearest miss), and pointer hints
    to the failing subjects (dev run r7b: an OB-MOVE failure that named nothing went unrepaired)."""
    if ob.verdict != "fail":
        return None, None, []
    kind = ob.obligation.split("#")[0]
    failing = {k: v for k, v in ob.subjects.items() if isinstance(v, dict) and v.get("ok") is False}
    hints: list[str] = []
    distances = [float(v["min_distance_m"]) for v in failing.values() if "min_distance_m" in v]
    value: float | None = None
    limit: float | None = None
    if kind == "OB-MOVE":
        hints = [f"/objects/{oid}/motion" for oid in failing if oid in spec.objects]
        limits = [float(v["limit_m"]) for v in failing.values() if "limit_m" in v]
        value = max(distances) if distances else None
        limit = max(limits) if limits else None
    elif kind == "OB-PROX":
        features = shell_features(spec)
        for sid in failing:
            if sid in features:
                hints.append(f"/shell/features/{sid}")
            elif sid in spec.objects:
                hints.append(f"/objects/{sid}/transform")
        value = min(distances) if distances else None
    elif kind == "OB-LIGHT":
        hints = [
            "/lighting/sun" if sid == SUN else f"/lighting/lights/{sid}/pose" for sid in failing
        ]
    elif kind == "OB-ROBOT":
        for rid, checks in ob.subjects.items():
            if isinstance(checks, dict):
                hints += [
                    f"/robots/{rid}/{_ROBOT_CHECKS[c]}"
                    for c, passed in checks.items()
                    if passed is False and c in _ROBOT_CHECKS
                ]
    return value, limit, hints


def _floats(values: Sequence[float | None]) -> list[float]:
    return [v for v in values if v is not None]


def _result(
    d: GateDef,
    passed: bool | None,
    *,
    value: float | None = None,
    t_first: float | None = None,
    subjects: Sequence[str] = (),
    soft: bool = False,
    hints: Sequence[str] = (),
) -> GateResult:
    return GateResult(
        gate=d.gate,
        kind=d.kind,
        hard=d.hard and not soft,
        passed=passed,
        value=None if value is None else round(value, 6),
        threshold=d.threshold,
        unit=d.unit,
        t_first_s=t_first,
        subject_ids=list(subjects)[:8],
        pointer_hints=list(hints)[:8],
        soft_margin=_margin(value, d.threshold) if passed is not None else None,
    )


def _first_run(
    flags: Sequence[bool], times: Sequence[float], min_len: int
) -> tuple[float | None, int]:
    """The start time of the first run of at least ``min_len`` consecutive True flags, and the
    longest run."""
    best = run = 0
    first: float | None = None
    for i, f in enumerate(flags):
        run = run + 1 if f else 0
        best = max(best, run)
        if first is None and run >= min_len:
            first = times[i - min_len + 1]
    return first, best


def _t(row: dict[str, float | str | None]) -> float:
    value = row["t"]
    if not isinstance(value, float):
        raise ValueError("a telemetry row without a time")
    return value


def _pairs(pair: object) -> list[str]:
    return [p for p in str(pair).split("|") if p] if pair else []


# --- the gates -------------------------------------------------------------------------------------
def _dm2a(d: GateDef, tel: Telemetry) -> GateResult:
    rows = tel.episode()
    pen = tel.column("robot_max_pen_m", rows)
    contacts = tel.column("contact_count", rows)
    values = _floats(pen) or [0.0]
    for r, p, c in zip(rows, pen, contacts, strict=True):
        if (p or 0.0) > (d.threshold or 0.0) or (c or 0.0) > 0:
            return _result(
                d,
                False,
                value=max(values),
                t_first=_t(r),
                subjects=_pairs(r.get("worst_pair_id")),
            )
    return _result(d, True, value=max(values))


def _dm2b(d: GateDef, tel: Telemetry) -> GateResult:
    rows = [r for r in tel.episode() if _t(r) >= d.params.get("after_s", 0.5)]
    pen = tel.column("limb_max_pen_m", rows)
    values = _floats(pen) or [0.0]
    for r, p in zip(rows, pen, strict=True):
        if (p or 0.0) > (d.threshold or 0.0):
            return _result(
                d,
                False,
                value=max(values),
                t_first=_t(r),
                subjects=_pairs(r.get("worst_pair_id")),
            )
    return _result(d, True, value=max(values))


def _robot_track(tel: Telemetry) -> list[tuple[float, float, float, float | None]]:
    out = []
    for r in tel.episode():
        x, z = r.get("robot_x"), r.get("robot_z")
        if isinstance(x, float) and isinstance(z, float):
            s = r.get("speed_m_s")
            out.append((_t(r), x, z, s if isinstance(s, float) else None))
    return out


def _agent(d: GateDef, spec: SceneSpec, rid: str) -> tuple[float, float]:
    """The navigation agent of a robot: (clearance the NavMesh keeps from an obstacle it baked, agent
    height).  Clearance = agent radius less the voxel size (05 section 11.2); the template's numbers
    are the gate's params (the humanoid's radius is the placeholder until G1b fixes ``r_h``).  A legacy
    ``inflate_m`` param fixes the clearance for every robot."""
    robot = "jackal" if spec.robots[rid].prefab_id == "jackal_ab_v1" else "humanoid"
    if "inflate_m" in d.params:
        clearance = d.params["inflate_m"]
    else:
        clearance = max(0.0, d.params.get(f"radius_{robot}_m", 0.0) - d.params.get("voxel_m", 0.0))
    return clearance, d.params.get(f"height_{robot}_m", math.inf)


def _blocked_at_start(
    d: GateDef, spec: SceneSpec, trace: EpisodeTrace, catalogue: Catalogue
) -> GateResult:
    """DM3 blocked(0): the navigation path at t = 0 is invalid, or comes closer to an object than the
    NavMesh keeps from what it baked (05 §11.2: the agent radius less the voxel size), which is how an
    obstacle missing from the bake shows (D5).  The clearance is a distance from the path to the
    object's footprint (rounded corners, like the eroded mesh), not a grown box.  An object the agent
    passes under (its underside at or above the agent height) or over (its top at or below the agent's
    climb height, a rug) cannot block it and is skipped.

    Pointer hints say what was measured, never a repair: a path that is not complete hints every shell
    opening narrower than the robot's NavMesh diameter (twice the agent radius: no baked path fits
    through it), narrowest first; an object closer than the clearance hints that object."""
    climb = d.params.get("climb_m", 0.0)
    for rid in sorted(spec.robots):
        nav = trace.robot_at(rid, 0.0)
        if nav is None or nav.path_status not in ("complete",):
            return _result(
                d,
                False,
                value=1.0,
                t_first=0.0,
                subjects=[rid],
                hints=_narrow_openings(d, spec, rid),
            )
        clearance, agent_height = _agent(d, spec, rid)
        path = [(nav.position.x, nav.position.z), *((c.x, c.z) for c in nav.corners)]
        boxes = [s for s in trace.objects if abs(s.t) < 1e-9]
        nearest: tuple[float, str] | None = None  # the closest offender, ties by id
        for a, b in pairwise(path):
            for s in boxes:
                low, high = s.center.y - s.half_extents.y, s.center.y + s.half_extents.y
                if low >= agent_height or (climb > 0 and high <= climb):
                    continue
                distance = segment_obb_distance(a, b, s.footprint())
                if distance < max(clearance, 1e-6) and (
                    nearest is None or (distance, s.id) < nearest
                ):
                    nearest = (distance, s.id)
        if nearest is not None:
            return _result(
                d,
                False,
                value=1.0,
                t_first=0.0,
                subjects=[rid, nearest[1]],
                hints=[f"/objects/{nearest[1]}"] if nearest[1] in spec.objects else [],
            )
    del catalogue
    return _result(d, True, value=0.0)


def _narrow_openings(d: GateDef, spec: SceneSpec, rid: str) -> list[str]:
    """``/shell/openings/<id>/width_m`` for every opening narrower than the robot's NavMesh diameter."""
    openings = getattr(spec.shell, "openings", None) or {}
    clearance, _ = _agent(d, spec, rid)
    diameter = 2.0 * (clearance + d.params.get("voxel_m", 0.0))
    narrow = sorted((o.width_m, oid) for oid, o in openings.items() if o.width_m < diameter)
    return [f"/shell/openings/{oid}/width_m" for _, oid in narrow]


def _stuck(d: GateDef, spec: SceneSpec, rid: str, tel: Telemetry) -> GateResult:
    track = _robot_track(tel)
    goal = spec.robots[rid].goal
    radius = d.params.get("goal_radius_m", 0.25)
    threshold = d.threshold or 3.0
    flags = [
        (s is not None and s < d.params.get("speed_m_s", 0.05))
        and math.hypot(x - goal.x, z - goal.z) > radius
        for _, x, z, s in track
    ]
    times = [t for t, *_ in track]
    min_len = round(threshold / STEP_S) + 1
    first, longest = _first_run(flags, times, min_len)
    return _result(d, first is None, value=longest * STEP_S, t_first=first, subjects=[rid])


def arrival_deadlines(goal: GoalSpec) -> dict[str, float]:
    """``H.dyn_arrival``'s deadline per robot: the GoalSpec's ``dynamic_requirements`` of kind
    ``arrival`` (the strictest when a robot has several).  A robot without one keeps the registry's
    threshold (30 s, 05 section 10.1)."""
    out: dict[str, float] = {}
    for req in goal.dynamic_requirements:
        if isinstance(req, ArrivalRequirement):
            out[req.robot_id] = min(req.within_s, out.get(req.robot_id, math.inf))
    return out


def _arrival(
    d: GateDef, spec: SceneSpec, rid: str, tel: Telemetry, deadline_s: float | None = None
) -> GateResult:
    """DM3 arrival: the robot's root within the goal radius by ``deadline_s`` (the GoalSpec's
    ``within_s`` for this robot), else by the registry's threshold."""
    if deadline_s is not None:
        d = dataclasses.replace(d, threshold=deadline_s)
    goal = spec.robots[rid].goal
    radius = d.params.get("goal_radius_m", 0.25)
    for t, x, z, _ in _robot_track(tel):
        if math.hypot(x - goal.x, z - goal.z) <= radius:
            return _result(d, t <= (d.threshold or 30.0), value=t, subjects=[rid])
    return _result(d, False, value=None, subjects=[rid])


def _foot_penetration(d: GateDef, tel: Telemetry) -> GateResult:
    """DM4b: a sole more than 0.02 m below the floor for more than 10 consecutive steps; the pre-roll
    counts (D9 sinks the feet before t = 0)."""
    depths, times = [], []
    for r in tel.rows:
        parts = []
        for side in ("l", "r"):
            foot, floor = r.get(f"foot_{side}_y"), r.get(f"floor_{side}_y")
            if isinstance(foot, float) and isinstance(floor, float):
                parts.append(floor - foot)
        depths.append(max(parts) if parts else 0.0)
        times.append(_t(r))
    flags = [x > (d.threshold or 0.02) for x in depths]
    first, _ = _first_run(flags, times, int(d.params.get("min_steps", 11)))
    return _result(d, first is None, value=max(depths, default=0.0), t_first=first)


def _foot_skating(d: GateDef, tel: Telemetry) -> GateResult:
    """DM4a, the T9 reading (05 section 10; soft in the humanoid profile): over the steady episode steps
    (speed at least ``steady_fraction`` of the drive speed, the median speed of the middle half of the
    steps that move), the share of steps in which a toe bone moves horizontally faster than
    ``speed_m_s`` while its height above the floor under the toe is within ``height_m`` of that foot's
    lowest such height over the steady steps (its rest height).  A step counts once however many feet
    skate.  Not evaluated (``passed`` None) when the toe columns are absent or no step is steady."""
    rows = [r for r in tel.episode() if isinstance(r.get("speed_m_s"), float)]
    speeds = [float(r["speed_m_s"]) for r in rows]  # type: ignore[arg-type]
    moving = sorted(v for v in speeds if v > d.params.get("moving_m_s", 0.1))
    if len(rows) < 2 or not moving:
        return _result(d, None, soft=True)
    quarter = len(moving) // 4
    middle = moving[quarter : max(len(moving) * 3 // 4, quarter + 1)]
    drive = statistics.median(middle)
    steady_min = d.params.get("steady_fraction", 0.9) * drive
    feet = []
    for side in ("l", "r"):
        cols = [tel.column(f"toe_{side}_{axis}", rows) for axis in ("x", "z", "y")]
        floor = tel.column(f"toe_floor_{side}_y", rows)
        if any(v is None for col in (*cols, floor) for v in col):
            floor = tel.column(f"floor_{side}_y", rows)
        if any(v is None for col in (*cols, floor) for v in col):
            return _result(d, None, soft=True)
        x, z, y = cols
        height = [yy - ff for yy, ff in zip(y, floor, strict=True)]  # type: ignore[operator]
        steady = [h for h, sp in zip(height, speeds, strict=True) if sp >= steady_min]
        if not steady:
            return _result(d, None, soft=True)
        feet.append((x, z, height, min(steady)))
    steps = skating = 0
    first: float | None = None
    for i in range(1, len(rows)):
        if speeds[i] < steady_min:
            continue
        steps += 1
        hit = False
        for x, z, height, rest in feet:
            horizontal = math.hypot(x[i] - x[i - 1], z[i] - z[i - 1]) / STEP_S  # type: ignore[operator]
            if horizontal > d.params.get("speed_m_s", 0.5) and height[i] - rest < d.params.get(
                "height_m", 0.05
            ):
                hit = True
        if hit:
            skating += 1
            if first is None:
                first = _t(rows[i])
    if not steps:
        return _result(d, None, soft=True)
    ratio = skating / steps
    return _result(d, ratio <= (d.threshold or 0.10), value=ratio, t_first=first, soft=True)


def _tipover(d: GateDef, tel: Telemetry) -> GateResult:
    rows = tel.episode()
    tilts, flags, times = [], [], []
    for r in rows:
        up = r.get("up_y")
        tilt = math.degrees(math.acos(max(-1.0, min(1.0, up)))) if isinstance(up, float) else 0.0
        support = r.get("support_tilt_deg")
        tilt = max(0.0, tilt - (support if isinstance(support, float) else 0.0))
        grounded = sum(1 for w in ("fl", "fr", "rl", "rr") if r.get(f"wheel_grounded_{w}") == 1.0)
        tilts.append(tilt)
        flags.append(tilt > (d.threshold or 45.0) or grounded < d.params.get("min_grounded", 2))
        times.append(_t(r))
    min_len = round(d.params.get("min_s", 0.5) / STEP_S) + 1
    first, _ = _first_run(flags, times, min_len)
    return _result(d, first is None, value=max(tilts, default=0.0), t_first=first)


def _fixed_lights(goal: GoalSpec) -> set[str]:
    out: set[str] = set()
    for ob in goal.obligations:
        if isinstance(ob, ObLight):
            out.update(ob.subject_ids)
    for req in goal.dynamic_requirements:
        if isinstance(req, LightFixedRequirement):
            out.update(req.light_ids)
    return out


def _light_motion(trace: EpisodeTrace, lid: str) -> list[tuple[float, float, float]] | None:
    """(t, moved m, turned degrees) of every episode sample of a light after its first, against that
    first sample; the sun's position does not count (a directional light has none).  None when the
    light has no episode sample."""
    samples = sorted((s for s in trace.lights if s.light_id == lid and s.t >= 0), key=lambda s: s.t)
    if not samples:
        return None
    p0 = samples[0]
    f0 = forward(p0.yaw_deg, p0.pitch_deg)
    out = []
    for s in samples[1:]:
        moved = (
            0.0
            if lid == SUN
            else math.dist(
                (s.position.x, s.position.y, s.position.z),
                (p0.position.x, p0.position.y, p0.position.z),
            )
        )
        out.append((s.t, moved, angle_deg(f0, forward(s.yaw_deg, s.pitch_deg))))
    return out


def light_pose_extent(goal: GoalSpec, trace: EpisodeTrace) -> dict[str, tuple[float, float] | None]:
    """LPI's two components per light the GoalSpec fixes: the worst displacement (m) and turn
    (degrees) over the episode, None for a light with no episode sample.  The gate's value folds
    them into one ratio; validation tables record both beside it."""
    out: dict[str, tuple[float, float] | None] = {}
    for lid in sorted(_fixed_lights(goal)):
        motion = _light_motion(trace, lid)
        out[lid] = (
            None
            if motion is None
            else (
                max((m for _, m, _ in motion), default=0.0),
                max((a for *_, a in motion), default=0.0),
            )
        )
    return out


def _light_pose(d: GateDef, goal: GoalSpec, trace: EpisodeTrace) -> GateResult:
    """LPI: every light the GoalSpec fixes moves less than 0.01 m and 0.5 degrees over the episode,
    whatever its ``attach_to`` says (05 §11.2).

    The value is the worst normalised excess, max(moved / 0.01 m, turned / 0.5 degrees) over the
    fixed lights, reported against 1.0 as a ratio (since 22 Oct; it was the worst displacement in
    metres, which is 0 for the sun by design, so a sun that turned with a robot read inside the
    clean control's band).  The verdict is the same rule as before, never derived from the ratio.
    The registry entry keeps 0.01 m and ``max_deg`` 0.5: the C# lighting test and the lint suite
    read them."""
    max_m, max_deg = d.threshold or 0.01, d.params.get("max_deg", 0.5)
    ratio = dataclasses.replace(d, threshold=1.0, unit="ratio")
    worst_m = worst_deg = 0.0
    first: float | None = None
    subject: list[str] = []
    for lid in sorted(_fixed_lights(goal)):
        motion = _light_motion(trace, lid)
        if motion is None:
            return _result(ratio, False, value=None, subjects=[lid])
        for t, moved, turned in motion:
            worst_m, worst_deg = max(worst_m, moved), max(worst_deg, turned)
            if first is None and (moved >= max_m or turned >= max_deg):
                first, subject = t, [lid]
    value = max(worst_m / max_m, worst_deg / max_deg)
    return _result(ratio, first is None, value=value, t_first=first, subjects=subject)


def _prop_displacement(d: GateDef, spec: SceneSpec, trace: EpisodeTrace) -> GateResult:
    """No unscripted prop (an object without motion, motif members included) moves more than 0.1 m."""
    scripted = {oid for oid, o in spec.objects.items() if o.motion.kind != "none"}
    worst, first, who = 0.0, None, []
    starts: dict[str, tuple[float, float]] = {}
    for s in sorted(trace.objects, key=lambda s: s.t):
        if s.id in scripted or s.t < 0:
            continue
        if s.id not in starts:
            starts[s.id] = (s.center.x, s.center.z)
            continue
        moved = math.dist(starts[s.id], (s.center.x, s.center.z))
        worst = max(worst, moved)
        if first is None and moved > (d.threshold or 0.1):
            first, who = s.t, [s.id]
    return _result(d, first is None, value=worst, t_first=first, subjects=who)


def _measured_static_penetration(tel: Telemetry) -> float:
    """The deepest robot or prop penetration the contact probe measured in the pre-roll.  Every
    pre-roll row follows a physics step (contract §8), so a body built inside another may already be
    pushed out by the first row (CAL3 on perturbed seeds: 17.6 mm left of a 0.26 m overlap)."""
    pre = [r for r in tel.rows if _t(r) < 0]
    values = _floats(tel.column("robot_max_pen_m", pre)) + _floats(
        tel.column("prop_max_pen_m", pre)
    )
    return max(values, default=0.0)


def _static_penetration(
    d: GateDef,
    spec: SceneSpec,
    catalogue: Catalogue,
    telemetry: Mapping[str, Telemetry],
    episode_inputs: EpisodeInputsV2 | None,
) -> GateResult:
    """Static penetration ≤ 0.01 m (05 §10.2, t = 0 and the 2 s pre-roll), since 22 Oct the larger of
    (a) the built scene before any physics step: the pre-check's box overlap (rule (1)) with each
    robot at the episode's ``effective_spawn`` (the spec's spawn without episode inputs), the rule
    the EditMode spawn-penetration test applies; walls stay with that test; and (b) the pre-roll's
    measured depth, which still catches a prop that settles into something.  Until then it read (b)
    alone, which physics had already reduced."""
    if not telemetry:
        return _result(d, False, value=None)  # no robot's telemetry: nothing can pass
    spawns = (
        {rid: p.effective_spawn for rid, p in episode_inputs.robots.items()}
        if episode_inputs is not None
        else None
    )
    built, _ = deepest_overlap(spec, catalogue, spawns)
    measured = max(_measured_static_penetration(tel) for tel in telemetry.values())
    worst = max(built, measured)
    return _result(d, worst <= (d.threshold or 0.01), value=worst)


def _support(d: GateDef, spec: SceneSpec, trace: EpisodeTrace) -> GateResult:
    """Support after the settle: each object's bottom within 1 cm of the floor or of its supporter's
    top at t = 0 (05 §10.2)."""
    at0 = {s.id: s for s in trace.objects if abs(s.t) < 1e-9}
    worst, who = 0.0, []
    for oid, obj in spec.objects.items():
        s = at0.get(oid)
        if s is None:
            continue
        bottom = s.center.y - s.half_extents.y
        if obj.support.kind == "floor":
            gap = abs(bottom - FLOOR_Y)
        elif obj.support.kind == "instance" and obj.support.ref_id in at0:
            under = at0[obj.support.ref_id]
            gap = abs(bottom - (under.center.y + under.half_extents.y))
        else:
            continue
        if gap > worst:
            worst, who = gap, [oid]
    return _result(
        d,
        worst <= (d.threshold or 0.01),
        value=worst,
        subjects=who if worst > (d.threshold or 0.01) else [],
    )


_SUPPORT_TOL_M: Final = float(next(g.threshold for g in STATIC if g.gate == "H.support") or 0.0)


def _goal_relations(
    d: GateDef, goal: GoalSpec, spec: SceneSpec, trace: EpisodeTrace, catalogue: Catalogue
) -> GateResult:
    """Every GoalSpec relation holds on the built scene at t = 0 (``relations.py``); the value is the
    number that fail, the subjects and hints are theirs (``a`` first: the body a repair would move)."""
    verdicts = evaluate_relations(goal, spec, trace, catalogue, support_tol_m=_SUPPORT_TOL_M)
    failed = [v for v in verdicts if not v.passed]
    subjects = list(dict.fromkeys(s for v in failed for s in v.subjects))
    features = shell_features(spec)
    hints = []
    for v in failed:
        a = v.subjects[0]
        if a in spec.objects:
            hints.append(f"/objects/{a}/transform")
        elif a in spec.robots:
            hints.append(f"/robots/{a}/spawn")
        elif a in features:
            hints.append(f"/shell/features/{a}")
    return _result(
        d, not failed, value=float(len(failed)), subjects=subjects, hints=list(dict.fromkeys(hints))
    )


def _foot_floor_contact(d: GateDef, tel: Telemetry) -> GateResult:
    pre = [r for r in tel.rows if _t(r) < 0]
    if not pre:
        return _result(d, False, value=None)
    last = pre[-1]
    gaps = []
    for side in ("l", "r"):
        foot, floor = last.get(f"foot_{side}_y"), last.get(f"floor_{side}_y")
        if isinstance(foot, float) and isinstance(floor, float):
            gaps.append(abs(foot - floor))
    worst = min(gaps) if gaps else math.inf
    return _result(d, worst <= (d.threshold or 0.02), value=None if math.isinf(worst) else worst)


RobotGate = Callable[[GateDef, SceneSpec, str, Telemetry], GateResult]
# The gates read from telemetry, run per robot (``telemetry/<robot_id>.csv``).  H.dyn_arrival's entry
# uses the registry's deadline; verify_episode gives each robot its GoalSpec deadline (arrival_deadlines).
TELEMETRY_GATES: dict[str, RobotGate] = {
    "H.foot_floor_contact": lambda d, spec, rid, tel: _foot_floor_contact(d, tel),
    "H.dyn_robot_penetration": lambda d, spec, rid, tel: _dm2a(d, tel),
    "H.dyn_limb_penetration": lambda d, spec, rid, tel: _dm2b(d, tel),
    "H.dyn_stuck": _stuck,
    "H.dyn_arrival": _arrival,
    "H.dyn_foot_penetration": lambda d, spec, rid, tel: _foot_penetration(d, tel),
    "H.dyn_foot_skating": lambda d, spec, rid, tel: _foot_skating(d, tel),
    "H.dyn_tipover": lambda d, spec, rid, tel: _tipover(d, tel),
}


def _per_robot(
    d: GateDef, spec: SceneSpec, telemetry: Mapping[str, Telemetry], gate: RobotGate
) -> GateResult:
    """A telemetry gate over every robot's file (``telemetry/<robot_id>.csv``): it fails if any
    robot fails, reporting the earliest failure (robot id order breaks ties) with that robot among
    the subjects; otherwise it reports the worst value (every telemetry gate's value grows worse)."""
    results = {rid: gate(d, spec, rid, tel) for rid, tel in sorted(telemetry.items())}
    if not results:
        return _result(d, False, value=None)  # no robot's telemetry: nothing can pass
    failed = [(rid, r) for rid, r in results.items() if r.passed is False]
    if failed:
        rid, r = min(
            failed, key=lambda x: (x[1].t_first_s if x[1].t_first_s is not None else math.inf, x[0])
        )
        subjects = list(dict.fromkeys([*r.subject_ids, rid]))[:8]
        return r.model_copy(update={"subject_ids": subjects})
    valued = [r for r in results.values() if r.value is not None]
    if valued:
        return max(valued, key=lambda r: r.value or 0.0)
    return next(iter(results.values()))


# --- the report -------------------------------------------------------------------------------------
def verify_episode(
    *,
    profile: str,
    spec: SceneSpec,
    goal: GoalSpec,
    catalogue: Catalogue,
    trace: EpisodeTrace,
    telemetry: Mapping[str, Telemetry],
    build: BuildFacts,
    candidate_id: UUID,
    episode_seed: int,
    worker_seconds: float,
    dm1a_promoted: bool = False,
    shadows: ShadowVerdict | None = None,
    episode_inputs: EpisodeInputsV2 | None = None,
    thresholds: Mapping[str, float] | None = None,
) -> GateReport:
    """``episode_inputs`` is the EpisodeInputsV2 the episode ran with (its robots' effective spawns
    place them for ``H.static_penetration``); None for a nominal episode.  ``thresholds`` overrides the
    registry's threshold of the gates it names (the threshold sensitivity, 06 §6.3); None for the study."""
    if not build.compiled:
        return GateReport(
            candidate_id=candidate_id,
            spec_sha256=spec.sha256(),
            episode_seed=episode_seed,
            built=False,
            compile_errors=["the scene did not build"],
            worker_seconds=worker_seconds,
        )
    results: list[GateResult] = []
    rows_ok = set(telemetry) == set(spec.robots) and all(
        sum(1 for r in tel.rows if _t(r) < 0) == PRE_ROLL_ROWS
        and len(tel.episode()) == EPISODE_ROWS
        for tel in telemetry.values()
    )
    if not rows_ok:
        # Gates cannot be recomputed for a robot whose file is missing: evidence is incomplete.
        telemetry = {rid: tel for rid, tel in telemetry.items() if rid in spec.robots}
    deadlines = arrival_deadlines(goal)
    for d in gates_for(profile):
        if thresholds is not None and d.gate in thresholds:
            d = dataclasses.replace(d, threshold=thresholds[d.gate])
        if d.gate == "H.compiles":
            results.append(_result(d, True))
        elif d.gate == "H.editmode_tests":
            results.append(_result(d, build.editmode_passed))
        elif d.gate == "H.required_entities":
            missing = required_entities_present(goal, spec)
            results.append(_result(d, not missing, value=float(len(missing)), subjects=missing))
        elif d.gate == "H.support":
            results.append(_support(d, spec, trace))
        elif d.gate == "H.static_penetration":
            results.append(_static_penetration(d, spec, catalogue, telemetry, episode_inputs))
        elif d.gate == "H.goal_relations":
            results.append(_goal_relations(d, goal, spec, trace, catalogue))
        elif d.gate == "H.required_views":
            results.append(_result(d, build.required_views_ok))
        elif d.gate == "H.evidence_complete":
            complete = build.frames_complete and rows_ok and bool(trace.objects) and bool(trace.nav)
            results.append(_result(d, complete))
        elif d.gate == "H.dyn_arrival":
            results.append(
                _per_robot(
                    d,
                    spec,
                    telemetry,
                    lambda d, spec, rid, tel: _arrival(d, spec, rid, tel, deadlines.get(rid)),
                )
            )
        elif d.gate in TELEMETRY_GATES:
            results.append(_per_robot(d, spec, telemetry, TELEMETRY_GATES[d.gate]))
        elif d.gate == "H.dyn_blocked_at_start":
            results.append(_blocked_at_start(d, spec, trace, catalogue))
        elif d.gate == "H.dyn_light_pose":
            results.append(_light_pose(d, goal, trace))
        elif d.gate == "H.dyn_prop_displacement":
            results.append(_prop_displacement(d, spec, trace))
        elif (
            d.gate == "H.dyn_shadow_presence"
            and shadows is not None
            and thresholds is not None
            and d.gate in thresholds
        ):
            # DM1a at an overridden presence minimum (the threshold sensitivity): the probes' minimum against it
            low = d.threshold or 0.0
            value = shadows.dm1a_value
            failing = sorted(
                {
                    c.caster
                    for c in shadows.measured()
                    if c.presence is not None and c.presence < low
                }
            )
            results.append(
                _result(
                    d,
                    None if value is None else value >= low,
                    value=value,
                    soft=True,
                    subjects=failing or shadows.unmeasured(),
                )
            )
        elif d.gate == "H.dyn_shadow_presence" and shadows is not None:
            # DM1a from the shadow probes (S3-B30): soft until promoted (05 §9.6)
            results.append(
                _result(
                    d,
                    shadows.dm1a_passed,
                    value=shadows.dm1a_value,
                    soft=True,
                    subjects=shadows.dm1a_failing() or shadows.unmeasured(),
                )
            )
        elif d.gate == "H.dyn_shadow_ghost" and shadows is not None:
            results.append(_result(d, shadows.dm1b_passed, value=shadows.dm1b_value, soft=True))
        else:  # promotable gates not measured on this episode: DM1a and DM1b without a capture, the exposure window
            results.append(_result(d, None, soft=True))
    for ob in evaluate_obligations(goal, spec, trace, catalogue, dm1a_promoted=dm1a_promoted):
        name = ob.obligation.split("#")[0] + (
            "" if ob.obligation.endswith("#0") else "_" + ob.obligation.split("#")[1]
        )
        kind = (
            "obligation_t0" if name.startswith(("OB-ROBOT", "OB-LIGHT")) else "obligation_dynamic"
        )
        value, limit, hints = _obligation_evidence(ob, spec)
        results.append(
            GateResult(
                gate=name,
                kind=kind,
                hard=ob.hard,
                passed=None if ob.verdict == "soft" else ob.verdict == "pass",
                value=value,
                threshold=limit,
                unit="m" if value is not None else None,
                subject_ids=[k for k in ob.subjects if isinstance(k, str)][:8],
                pointer_hints=hints[:8],
            )
        )
    return GateReport(
        candidate_id=candidate_id,
        spec_sha256=spec.sha256(),
        episode_seed=episode_seed,
        built=True,
        results=results,
        worker_seconds=worker_seconds,
    )
