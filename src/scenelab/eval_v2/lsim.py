"""L-sim, the kinematic forward simulator of offline study O7 (06 §10; S3-B36).

06 §10 defines it as "a Python forward simulation of swept robot footprints along the t = 0 path with
mover schedules, light parenting and camera distances", used in no cell and run by no model.  It was
written from the lintability classes' descriptions (05 §9.1: LINT-geom is what "a geometric or
kinematic forward lint would catch (routes, schedules, camera distance, turn sweep)") and from what
the template states about itself, never from a seeded fixture, in a fixed effort budget; it is frozen
with the lint suite (:mod:`scenelab.eval_v2.lint`) and hashed in Prereg-1.

What it simulates, in the floor plane with yaw-only boxes (the shared pre-check's geometry):

* **The robot along the t = 0 path.**  The path is the spec's route (spawn, waypoints, goal) unless a
  recorded t = 0 path is given (a navtrace's t = 0 corners).  The robot follows it with its reference
  controller's kinematics (05 §5.1, §5.2): the Jackal stops and rotates in place at every vertex whose
  heading change exceeds 30 degrees, at 1.5 rad/s, and drives at most 1.0 m/s with 1.0 m/s^2 up and
  2.0 m/s^2 down; the humanoid turns while it walks and accelerates at 8 m/s^2.  Nothing re-plans.
* **What the planner does not see.**  Both controllers have no local avoidance, so a robot avoids only
  what its path planner avoids.  By 03 §8.1's table the planner plans around an object baked as
  unwalkable (``nav.role`` ``obstacle_static`` on a static object, with the furniture layer baked) and
  around a carving obstacle (``obstacle_carving``; the builder carves while moving too), and around
  nothing else: an ``ignored`` object, a mover or dynamic prop whose role is ``obstacle_static`` (a
  non-carving obstacle) and the other robot are invisible to it.  L-sim reports the first time each
  robot's footprint, grown by the pre-check's corridor margin, meets one of those bodies, while driving
  or while rotating in place (the turn sweep).  What the planner sees is left to the planner: whether a
  route remains around a carving mover is the rebuild's question, not L-sim's (03 §5.2).
* **Mover schedules.**  Movers follow their keyframes as the template plays them (``KeyframeMath``):
  the transform before the first keyframe, linear interpolation between keyframes, the last keyframe
  after it; a hinge turns the leaf about the hinge axis ``hinge_offset_x_m`` along the object's local x.
* **Light parenting.**  A light attached to a body moves rigidly with it; L-sim reports how far each
  attached light moves and turns, and when it first passes the light-pose tolerance (LPI's).
* **Camera distances.**  URP fades shadows with distance from the camera; L-sim reports when a required
  shadow caster's shadow, while it is in view of the family's shadow-reference camera, lies farther from
  that camera than the scene's shadow distance.

Approximations, stated: no physics (no slip, no tip-over, no pushing; static physics is the lint
suite's), no NavMesh (the path is given), nominal timing (a robot that is slowed in Unity arrives
later than L-sim says), vertices with a heading change under the stop-and-rotate threshold are taken
with an instantaneous turn, and a dynamic prop stays where it starts.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Final, Literal

from scenelab.contracts.v2.capture import RULE as CAPTURE_RULE
from scenelab.contracts.v2.capture import FixedCamera, capture_profile
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import EPISODE_S, WORLD
from scenelab.contracts.v2.geometry import (
    Obb2,
    Point,
    interval_overlap,
    obb_overlap_depth,
    right_of,
)
from scenelab.contracts.v2.goal import SHADOW_CAMERA_OF_FAMILY, GoalSpec, ObShadow
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.precheck import CORRIDOR_MARGIN_M, OVERLAP_TOL_M
from scenelab.contracts.v2.scene import Keyframe, MotionSpec, SceneSpec
from scenelab.verify_v2.obligations import angle_deg, forward, sun_forward
from scenelab.verify_v2.registry import DYNAMIC

DT_S: Final = 0.05  # simulation step: 5 cm of travel at the Jackal's top speed
LIGHT_SAMPLE_S: Final = 0.1
SHADOW_SAMPLE_S: Final = 0.5  # stream B samples every 1.0 s; half that bounds the first fade


@dataclass(frozen=True)
class Kinematics:
    """A robot's reference controller as the template states it (05 §5.1, §5.2; ``JackalBody`` and
    ``HumanoidDriver`` in ``UnityProjectV2``).  ``stop_and_rotate_above_deg`` is None for a robot that
    turns while it moves."""

    speed_cap_m_s: (
        float | None
    )  # the controller's own cap; the spec's max_speed_m_s applies below it
    accel_m_s2: float
    decel_m_s2: float
    yaw_rate_deg_s: float
    stop_and_rotate_above_deg: float | None


KINEMATICS: Final[dict[str, Kinematics]] = {
    "jackal_ab_v1": Kinematics(1.0, 1.0, 2.0, math.degrees(1.5), 30.0),
    "humanoid_kin_v1": Kinematics(None, 8.0, 8.0, 120.0, None),
}

# LPI's tolerances, read from the registry so L-sim and the verifier cannot drift apart.
_LPI = next(g for g in DYNAMIC if g.gate == "H.dyn_light_pose")
LPI_MOVE_M: Final = float(_LPI.threshold or 0.0)
LPI_TURN_DEG: Final = float(_LPI.params["max_deg"])


# --- the robot along its path -------------------------------------------------------------------
@dataclass(frozen=True)
class RobotPose:
    t: float
    x: float
    z: float
    yaw_deg: float
    phase: Literal["start", "turn", "drive", "arrived"]


def _wrap(deg: float) -> float:
    """An angle in (-180, 180]."""
    d = math.fmod(deg + 180.0, 360.0)
    if d <= 0:
        d += 360.0
    return d - 180.0


def bearing_deg(a: Point, b: Point) -> float:
    """The yaw that points a body from a to b (Unity: +z is 0, +x is 90)."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def route_points(spec: SceneSpec, robot_id: str) -> list[Point]:
    """The spec's route in the floor plane: spawn, waypoints in order, goal."""
    r = spec.robots[robot_id]
    return [
        (r.spawn.position.x, r.spawn.position.z),
        *((w.x, w.z) for w in r.waypoints),
        (r.goal.x, r.goal.z),
    ]


def clean_path(points: Sequence[Point]) -> list[Point]:
    out: list[Point] = []
    for p in points:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-6:
            out.append((float(p[0]), float(p[1])))
    return out


def robot_timeline(
    spec: SceneSpec,
    robot_id: str,
    path: Sequence[Point] | None = None,
    *,
    dt: float = DT_S,
    t_end: float = EPISODE_S,
) -> list[RobotPose]:
    """The robot's nominal poses every ``dt`` along ``path`` (default: the spec's route)."""
    robot = spec.robots[robot_id]
    kin = KINEMATICS[robot.prefab_id]
    vmax = robot.max_speed_m_s
    if kin.speed_cap_m_s is not None:
        vmax = min(vmax, kin.speed_cap_m_s)
    pts = clean_path(path if path is not None else route_points(spec, robot_id))
    t, yaw, v = 0.0, robot.spawn.yaw_deg, 0.0
    x, z = pts[0]
    poses = [RobotPose(0.0, x, z, yaw, "start")]
    heads = [bearing_deg(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
    rotate_step = kin.yaw_rate_deg_s * dt
    for k, h in enumerate(heads):
        if t >= t_end:
            break
        turn = _wrap(h - yaw)
        if kin.stop_and_rotate_above_deg is not None and abs(turn) > kin.stop_and_rotate_above_deg:
            v = 0.0
            while abs(turn) > 1e-9 and t < t_end:
                step = math.copysign(min(rotate_step, abs(turn)), turn)
                yaw, turn, t = yaw + step, turn - step, t + dt
                poses.append(RobotPose(t, x, z, yaw, "turn"))
        else:
            yaw = yaw + turn
        a, b = pts[k], pts[k + 1]
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        last = k == len(heads) - 1
        stop_at_end = last or (
            kin.stop_and_rotate_above_deg is not None
            and abs(_wrap(heads[k + 1] - h)) > kin.stop_and_rotate_above_deg
        )
        s = 0.0
        while s < length - 1e-9 and t < t_end:
            target = vmax
            if stop_at_end:
                target = min(target, math.sqrt(2.0 * kin.decel_m_s2 * (length - s)))
            v = min(target, v + kin.accel_m_s2 * dt) if v < target else target
            s = min(length, s + max(v, 0.05) * dt)  # the last centimetres at a creep
            t += dt
            x, z = a[0] + ux * s, a[1] + uz * s
            poses.append(RobotPose(t, x, z, yaw, "drive"))
    if t < t_end:
        poses.append(RobotPose(t, x, z, yaw, "arrived"))
    return poses


def pose_at(timeline: Sequence[RobotPose], t: float) -> RobotPose:
    """The timeline's pose at ``t`` (the last pose at or before it; held after the end)."""
    lo, hi = 0, len(timeline) - 1
    if t >= timeline[hi].t:
        return timeline[hi]
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if timeline[mid].t <= t + 1e-9:
            lo = mid
        else:
            hi = mid - 1
    return timeline[lo]


# --- bodies and their schedules ----------------------------------------------------------------
def keyframe_pose(
    motion: MotionSpec, base: tuple[float, float, float, float], t: float
) -> tuple[float, float, float, float]:
    """``(x, y, z, yaw)`` at ``t`` as the template plays keyframes (``KeyframeMath.At``); for a hinge
    the position stays the base position and the yaw is the leaf's absolute heading."""
    frames: list[Keyframe] = list(motion.keyframes)
    if motion.kind == "none" or not frames or t < frames[0].t_s:
        return base
    if t >= frames[-1].t_s:
        k0 = k1 = frames[-1]
        f = 0.0
    else:
        i = max(j for j, k in enumerate(frames) if k.t_s <= t)
        k0, k1 = frames[i], frames[i + 1]
        f = (t - k0.t_s) / (k1.t_s - k0.t_s)
    yaw = k0.yaw_deg + f * (k1.yaw_deg - k0.yaw_deg)
    if motion.kind == "scripted_path" and k0.position is not None and k1.position is not None:
        p0, p1 = k0.position, k1.position
        return (
            p0.x + f * (p1.x - p0.x),
            p0.y + f * (p1.y - p0.y),
            p0.z + f * (p1.z - p0.z),
            yaw,
        )
    return (base[0], base[1], base[2], yaw)


@dataclass(frozen=True)
class Body:
    """Something a robot can meet: an object, a motif member or another robot."""

    ident: str
    pointer: str
    kind: Literal["object", "member", "robot"]
    hx: float
    hz: float
    y0: float
    y1: float
    planner_sees: bool
    base: tuple[float, float, float, float]  # x, y, z, yaw at t = 0
    motion: MotionSpec | None = None
    hinge_offset_x_m: float | None = None
    timeline: tuple[RobotPose, ...] = field(default=(), compare=False)

    @property
    def moves(self) -> bool:
        return bool(self.timeline) or (self.motion is not None and self.motion.kind != "none")

    def pose_at(self, t: float) -> tuple[float, float, float]:
        """``(x, z, yaw)`` of the body's box centre at ``t``."""
        if self.timeline:
            p = pose_at(self.timeline, t)
            return p.x, p.z, p.yaw_deg
        if self.motion is None or self.motion.kind == "none":
            return self.base[0], self.base[2], self.base[3]
        x, _, z, yaw = keyframe_pose(self.motion, self.base, t)
        if self.motion.kind == "hinge":
            return hinge_leaf(self.base, self.hinge_offset_x_m or 0.0, yaw)
        return x, z, yaw

    def box_at(self, t: float) -> Obb2:
        x, z, yaw = self.pose_at(t)
        return Obb2(x, z, self.hx, self.hz, yaw)


def hinge_leaf(
    base: tuple[float, float, float, float], offset_x: float, yaw_deg: float
) -> tuple[float, float, float]:
    """A hinged leaf's box centre and yaw when its heading is ``yaw_deg``: the leaf turns by the yaw
    change about the hinge axis, ``offset_x`` along the object's local x at its base pose."""
    bx, _, bz, byaw = base
    rx, rz = right_of(byaw)
    hx, hz = bx + offset_x * rx, bz + offset_x * rz
    d = math.radians(yaw_deg - byaw)
    vx, vz = bx - hx, bz - hz
    # A yaw of d turns (x, z) to (x cos d + z sin d, -x sin d + z cos d) (Unity, seen from above).
    return (
        hx + vx * math.cos(d) + vz * math.sin(d),
        hz - vx * math.sin(d) + vz * math.cos(d),
        yaw_deg,
    )


def planner_sees(nav_role: str, physics_role: str, furniture_baked: bool) -> bool:
    """03 §8.1: the planner plans around a baked static obstacle and around a carving obstacle."""
    if nav_role == "obstacle_carving":
        return True
    return nav_role == "obstacle_static" and physics_role == "static" and furniture_baked


def scene_bodies(spec: SceneSpec, catalogue: Catalogue) -> list[Body]:
    """Every object and motif member of the scene with its schedule and planner visibility."""
    baked = "furniture" in spec.navigation.include_layers
    out: list[Body] = []
    for oid, obj in sorted(spec.objects.items()):
        asset = catalogue.assets[obj.asset_id]
        s = obj.transform.uniform_scale
        p = obj.transform.position
        out.append(
            Body(
                oid,
                f"/objects/{oid}",
                "object",
                asset.size_m.x * s / 2,
                asset.size_m.z * s / 2,
                p.y,
                p.y + asset.size_m.y * s,
                planner_sees(obj.nav.role, obj.physics.role, baked),
                (p.x, p.y, p.z, obj.transform.yaw_deg),
                obj.motion,
                None if asset.hinge_offset_x_m is None else asset.hinge_offset_x_m * s,
            )
        )
    for m in expand_all(spec, catalogue):
        asset = catalogue.assets[m.asset_id]
        out.append(
            Body(
                m.id,
                f"/motifs/{m.motif_id}/params",
                "member",
                asset.size_m.x / 2,
                asset.size_m.z / 2,
                m.y,
                m.y + asset.size_m.y,
                planner_sees(asset.default_nav.role, asset.default_physics.role, baked),
                (m.x, m.y, m.z, m.yaw_deg),
            )
        )
    return out


# --- contacts -----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Contact:
    """The first time a robot's grown footprint meets a body its planner does not see."""

    robot_id: str
    body_id: str
    pointer: str
    t: float
    phase: str  # "turn" (the in-place turn sweep) or "drive"
    body_moving: bool  # the body was moving when they met
    clearance_m: float  # footprint-to-box gap at contact (negative: the bare footprints overlap)


def _robot_body(
    spec: SceneSpec, rid: str, catalogue: Catalogue, timeline: Sequence[RobotPose]
) -> Body:
    robot = spec.robots[rid]
    info = catalogue.robot_prefabs[robot.prefab_id]
    p = robot.spawn.position
    return Body(
        rid,
        f"/robots/{rid}",
        "robot",
        info.half_width_m,
        info.length_m / 2,
        p.y,
        p.y + info.height_m,
        False,
        (p.x, p.y, p.z, robot.spawn.yaw_deg),
        timeline=tuple(timeline),
    )


def _moving_at(body: Body, t: float, dt: float) -> bool:
    if not body.moves:
        return False
    a, b = body.pose_at(max(0.0, t - dt)), body.pose_at(t)
    return math.hypot(a[0] - b[0], a[1] - b[1]) > 1e-6 or abs(a[2] - b[2]) > 1e-6


def contacts(
    spec: SceneSpec,
    catalogue: Catalogue,
    timelines: Mapping[str, Sequence[RobotPose]],
    *,
    dt: float = DT_S,
) -> list[Contact]:
    """Each robot's first meeting with a body its planner does not see (one per robot: after it the
    nominal timeline means nothing)."""
    bodies = scene_bodies(spec, catalogue)
    robots = {rid: _robot_body(spec, rid, catalogue, tl) for rid, tl in timelines.items()}
    out: list[Contact] = []
    for rid, timeline in sorted(timelines.items()):
        me = robots[rid]
        others = [b for b in bodies if not b.planner_sees] + [
            b for o, b in sorted(robots.items()) if o != rid
        ]
        others = [b for b in others if interval_overlap(me.y0, me.y1, b.y0, b.y1) > OVERLAP_TOL_M]
        grown = (me.hx + CORRIDOR_MARGIN_M, me.hz + CORRIDOR_MARGIN_M)
        hit: Contact | None = None
        for pose in timeline[1:]:
            box = Obb2(pose.x, pose.z, grown[0], grown[1], pose.yaw_deg)
            for body in others:
                depth = obb_overlap_depth(box, body.box_at(pose.t))
                if depth > 1e-6:
                    hit = Contact(
                        rid,
                        body.ident,
                        body.pointer,
                        round(pose.t, 3),
                        "turn" if pose.phase == "turn" else "drive",
                        _moving_at(body, pose.t, dt),
                        round(CORRIDOR_MARGIN_M - depth, 4),
                    )
                    break
            if hit is not None:
                out.append(hit)
                break
    return out


def mover_sweeps_corridor(
    spec: SceneSpec,
    catalogue: Catalogue,
    robot_id: str,
    path: Sequence[Point],
    *,
    dt: float = 0.1,
) -> list[tuple[str, str, float]]:
    """Movers the planner does not see whose box enters the route's corridor (robot half-width plus the
    pre-check margin) at any time, whenever the robot is: ``(id, pointer, first t)``.  Time-free; the
    timed answer is :func:`contacts`."""
    robot = spec.robots[robot_id]
    info = catalogue.robot_prefabs[robot.prefab_id]
    half = info.half_width_m + CORRIDOR_MARGIN_M
    band = (robot.spawn.position.y, robot.spawn.position.y + info.height_m)
    pts = clean_path(path)
    rects = []
    for a, b in pairwise(pts):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        yaw = bearing_deg(a, b)
        rects.append(Obb2((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, half, length / 2, yaw))
    out: list[tuple[str, str, float]] = []
    steps = round(EPISODE_S / dt)
    for body in scene_bodies(spec, catalogue):
        if not body.moves or body.planner_sees:
            continue
        if interval_overlap(band[0], band[1], body.y0, body.y1) <= OVERLAP_TOL_M:
            continue
        for i in range(steps + 1):
            t = i * dt
            box = body.box_at(t)
            if any(obb_overlap_depth(r, box) > 1e-6 for r in rects):
                out.append((body.ident, body.pointer, round(t, 3)))
                break
    return out


# --- light parenting ----------------------------------------------------------------------------
@dataclass(frozen=True)
class LightDrift:
    light_id: str  # "sun" for the sun
    pointer: str
    attach_to: str
    moved_m: float  # largest displacement from the t = 0 pose (0 for the sun, as LPI reads it)
    turned_deg: float  # largest turn of the light's forward axis
    t_first: float | None  # first time past LPI's tolerance


def _attach_pose(
    target: str,
    spec: SceneSpec,
    bodies: Mapping[str, Body],
    timelines: Mapping[str, Sequence[RobotPose]],
    t: float,
) -> tuple[float, float, float] | None:
    if target in timelines:
        p = pose_at(timelines[target], t)
        return p.x, p.z, p.yaw_deg
    if target in bodies:
        return bodies[target].pose_at(t)
    return None


def light_drifts(
    spec: SceneSpec,
    catalogue: Catalogue,
    timelines: Mapping[str, Sequence[RobotPose]],
    *,
    dt: float = LIGHT_SAMPLE_S,
) -> list[LightDrift]:
    """How far every light attached to a body moves and turns with it over the episode."""
    bodies = {b.ident: b for b in scene_bodies(spec, catalogue)}
    sun = spec.lighting.sun
    lights: list[tuple[str, str, str, tuple[float, float, float], float, float, bool]] = [
        (
            "sun",
            "/lighting/sun/attach_to",
            sun.attach_to,
            (0.0, 0.0, 0.0),
            sun.azimuth_deg,
            sun.elevation_deg,
            True,
        )
    ]
    for lid, light in sorted(spec.lighting.lights.items()):
        p = light.pose.position
        lights.append(
            (
                lid,
                f"/lighting/lights/{lid}/attach_to",
                light.attach_to,
                (p.x, p.y, p.z),
                light.pose.yaw_deg,
                light.pose.pitch_deg,
                False,
            )
        )
    out: list[LightDrift] = []
    steps = round(EPISODE_S / dt)
    for lid, pointer, target, pos, yaw0, pitch, is_sun in lights:
        if target == WORLD:
            continue
        start = _attach_pose(target, spec, bodies, timelines, 0.0)
        if start is None:
            continue
        f0 = sun_forward(yaw0, pitch) if is_sun else forward(yaw0, pitch)
        moved = turned = 0.0
        first: float | None = None
        for i in range(1, steps + 1):
            t = i * dt
            now = _attach_pose(target, spec, bodies, timelines, t)
            assert now is not None
            d = now[2] - start[2]
            f = sun_forward(yaw0 + d, pitch) if is_sun else forward(yaw0 + d, pitch)
            turn = angle_deg(f0, f)
            shift = 0.0
            if not is_sun:
                # The light rides rigidly on the body: turn its offset by the body's yaw change.
                vx, vz = pos[0] - start[0], pos[2] - start[1]
                r = math.radians(d)
                nx = now[0] + vx * math.cos(r) + vz * math.sin(r)
                nz = now[1] - vx * math.sin(r) + vz * math.cos(r)
                shift = math.hypot(nx - pos[0], nz - pos[2])
            moved, turned = max(moved, shift), max(turned, turn)
            if first is None and (shift >= LPI_MOVE_M or turn >= LPI_TURN_DEG):
                first = round(t, 3)
        out.append(LightDrift(lid, pointer, target, round(moved, 4), round(turned, 3), first))
    return out


# --- camera distances ----------------------------------------------------------------------------
@dataclass(frozen=True)
class ShadowFade:
    """A required caster's shadow in view of a fixed camera, beyond the scene's shadow distance."""

    caster_id: str
    pointer: str
    camera: str
    t_first: float
    distance_m: float  # camera to the shadow's centre at ``t_first``
    shadow_distance_m: float


def in_view(cam: FixedCamera, point: tuple[float, float, float], aspect: float) -> bool:
    """Whether a world point is inside the camera's frustum (vertical FOV, ``aspect`` = w / h)."""
    c = (cam.position.x, cam.position.y, cam.position.z)
    look = (cam.look_at.x - c[0], cam.look_at.y - c[1], cam.look_at.z - c[2])
    n = math.sqrt(sum(v * v for v in look))
    f = tuple(v / n for v in look)
    # right = up x forward (Unity's left-handed frame), up' = forward x right
    r = (f[2], 0.0, -f[0])
    rn = math.hypot(r[0], r[2]) or 1.0
    r = (r[0] / rn, 0.0, r[2] / rn)
    u = (
        f[1] * r[2] - f[2] * r[1],
        f[2] * r[0] - f[0] * r[2],
        f[0] * r[1] - f[1] * r[0],
    )
    v = (point[0] - c[0], point[1] - c[1], point[2] - c[2])
    depth = sum(a * b for a, b in zip(v, f, strict=True))
    near = CAPTURE_RULE["near_clip_m"]
    assert isinstance(near, float)
    if depth <= near:
        return False
    tan_v = math.tan(math.radians(cam.vfov_deg) / 2)
    x = sum(a * b for a, b in zip(v, r, strict=True)) / depth
    y = sum(a * b for a, b in zip(v, u, strict=True)) / depth
    return abs(y) <= tan_v and abs(x) <= tan_v * aspect


def shadow_casters(spec: SceneSpec, goal: GoalSpec | None) -> list[str]:
    """DM1a's required casters (05 §11.1, ``verify_v2.shadows``): every robot and every OB-SHADOW
    subject."""
    ids = set(spec.robots)
    if goal is not None:
        for ob in goal.obligations:
            if isinstance(ob, ObShadow):
                ids.update(ob.subject_ids)
    return sorted(ids)


def shadow_fades(
    spec: SceneSpec,
    goal: GoalSpec,
    catalogue: Catalogue,
    timelines: Mapping[str, Sequence[RobotPose]],
    *,
    dt: float = SHADOW_SAMPLE_S,
) -> list[ShadowFade]:
    """Required casters whose shadow lies beyond the shadow distance while the family's
    shadow-reference camera (probe stream B) sees it."""
    shadow_cam = SHADOW_CAMERA_OF_FAMILY.get(goal.family)
    if shadow_cam is None or goal.family != spec.family:
        return []
    cam = capture_profile(goal).cameras.get(shadow_cam)  # type: ignore[call-overload]
    if not isinstance(cam, FixedCamera):
        return []
    stream_b = CAPTURE_RULE["stream_b"]
    assert isinstance(stream_b, dict)
    aspect = float(stream_b["width"]) / float(stream_b["height"])
    sun = spec.lighting.sun
    if sun.elevation_deg <= 0.0:
        return []
    fwd = sun_forward(sun.azimuth_deg, sun.elevation_deg)
    run = (fwd[0] / -fwd[1], fwd[2] / -fwd[1])  # floor offset per metre of caster height
    limit = spec.lighting.urp.shadow_distance_m
    bodies = {b.ident: b for b in scene_bodies(spec, catalogue)}
    out: list[ShadowFade] = []
    steps = round(EPISODE_S / dt)
    for cid in shadow_casters(spec, goal):
        if cid in spec.robots:
            info = catalogue.robot_prefabs[spec.robots[cid].prefab_id]
            height = info.height_m
            pointer = f"/robots/{cid}"
        elif cid in bodies:
            height = bodies[cid].y1 - bodies[cid].y0
            pointer = bodies[cid].pointer
        else:
            continue
        for i in range(steps + 1):
            t = i * dt
            pose = _attach_pose(cid, spec, bodies, timelines, t)
            if pose is None:
                break
            centre = (pose[0] + run[0] * height / 2, 0.0, pose[1] + run[1] * height / 2)
            if not in_view(cam, centre, aspect):
                continue
            dist = math.dist(centre, (cam.position.x, cam.position.y, cam.position.z))
            if dist > limit:
                out.append(ShadowFade(cid, pointer, shadow_cam, round(t, 3), round(dist, 3), limit))
                break
    return out
