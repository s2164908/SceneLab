"""A kinematic trace generator for the obligation tests.

It is a test fixture, not a simulator and not evidence: the robot moves along its straight route at
its maximum speed, movers follow their keyframes, hinged leaves turn about their hinge, and nothing
collides.  Its traces carry ``simulated: true``.  Real traces come from the builder (S3-B27).
"""

from __future__ import annotations

import math
from itertools import pairwise

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import right_of
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.scene import ObjectSpec, SceneSpec
from scenelab.verify_v2.telemetry import Telemetry
from scenelab.verify_v2.traces import (
    EpisodeTrace,
    LightSample,
    NavSample,
    ObjectSample,
    TraceHeader,
)

PERIOD_S = 0.5
EPISODE_S = 30.0


def _times() -> list[float]:
    return [round(i * PERIOD_S, 3) for i in range(int(EPISODE_S / PERIOD_S) + 1)]


def _robot_pose(
    points: list[tuple[float, float, float]], speed: float, t: float
) -> tuple[float, float, float, float]:
    """x, y, z and yaw after ``t`` seconds along the polyline."""
    travel = speed * t
    for (x0, y0, z0), (x1, y1, z1) in pairwise(points):
        seg = math.hypot(x1 - x0, z1 - z0)
        yaw = math.degrees(math.atan2(x1 - x0, z1 - z0)) if seg > 0 else 0.0
        if travel <= seg:
            f = travel / seg if seg > 0 else 0.0
            return x0 + f * (x1 - x0), y0 + f * (y1 - y0), z0 + f * (z1 - z0), yaw
        travel -= seg
    (xa, _, za), (xb, yb, zb) = points[-2], points[-1]
    return xb, yb, zb, math.degrees(math.atan2(xb - xa, zb - za))


def _object_pose(
    obj: ObjectSpec, hinge_offset: float | None, t: float
) -> tuple[float, float, float, float]:
    """Hold the transform before the first keyframe, interpolate linearly, hold after the last."""
    p, yaw0 = obj.transform.position, obj.transform.yaw_deg
    frames = obj.motion.keyframes
    if obj.motion.kind == "none" or t < frames[0].t_s:
        return p.x, p.y, p.z, yaw0
    if t >= frames[-1].t_s:
        k0 = k1 = frames[-1]
        f = 0.0
    else:
        i = max(j for j in range(len(frames)) if frames[j].t_s <= t)
        k0, k1 = frames[i], frames[i + 1]
        f = (t - k0.t_s) / (k1.t_s - k0.t_s)
    yaw = k0.yaw_deg + f * (k1.yaw_deg - k0.yaw_deg)
    if obj.motion.kind == "scripted_path":
        a, b = k0.position, k1.position
        assert a is not None and b is not None
        return a.x + f * (b.x - a.x), a.y + f * (b.y - a.y), a.z + f * (b.z - a.z), yaw
    # Hinge: the leaf turns about the axis at local x = hinge_offset from the pivot.
    off = hinge_offset or 0.0
    rx0, rz0 = right_of(yaw0)
    ax, az = p.x + off * rx0, p.z + off * rz0
    rx, rz = right_of(yaw)
    return ax - off * rx, p.y, az - off * rz, yaw


def kinematic_trace(spec: SceneSpec, catalogue: Catalogue) -> EpisodeTrace:
    objects: list[ObjectSample] = []
    nav: list[NavSample] = []
    lights: list[LightSample] = []
    members = expand_all(spec, catalogue)
    robots = {
        rid: (
            [
                (r.spawn.position.x, r.spawn.position.y, r.spawn.position.z),
                *((w.x, w.y, w.z) for w in r.waypoints),
                (r.goal.x, r.goal.y, r.goal.z),
            ],
            r.max_speed_m_s,
            r.spawn.yaw_deg,
        )
        for rid, r in spec.robots.items()
    }
    for t in _times():
        robot_yaw: dict[str, float] = {}
        for rid, (points, speed, _) in robots.items():
            x, y, z, yaw = _robot_pose(points, speed, t)
            robot_yaw[rid] = yaw
            nav.append(
                NavSample.model_validate(
                    {
                        "t": t,
                        "robot_id": rid,
                        "position": {"x": x, "y": y, "z": z},
                        "yaw_deg": yaw,
                        "speed_m_s": speed,
                        "path_status": "complete",
                        "corners": [],
                    }
                )
            )
        for oid, obj in sorted(spec.objects.items()):
            asset = catalogue.assets[obj.asset_id]
            x, y, z, yaw = _object_pose(obj, asset.hinge_offset_x_m, t)
            s = obj.transform.uniform_scale
            objects.append(
                ObjectSample.model_validate(
                    {
                        "t": t,
                        "id": oid,
                        "center": {"x": x, "y": y + asset.size_m.y * s / 2, "z": z},
                        "half_extents": {
                            "x": asset.size_m.x * s / 2,
                            "y": asset.size_m.y * s / 2,
                            "z": asset.size_m.z * s / 2,
                        },
                        "yaw_deg": yaw,
                    }
                )
            )
        for m in members:
            size = catalogue.assets[m.asset_id].size_m
            objects.append(
                ObjectSample.model_validate(
                    {
                        "t": t,
                        "id": m.id,
                        "center": {"x": m.x, "y": m.y + size.y / 2, "z": m.z},
                        "half_extents": {"x": size.x / 2, "y": size.y / 2, "z": size.z / 2},
                        "yaw_deg": m.yaw_deg,
                    }
                )
            )
        sun = spec.lighting.sun
        sun_yaw = sun.azimuth_deg + 180.0
        if sun.attach_to in robot_yaw:
            sun_yaw += robot_yaw[sun.attach_to] - robots[sun.attach_to][2]
        lights.append(
            LightSample.model_validate(
                {
                    "t": t,
                    "light_id": "sun",
                    "position": {"x": 0, "y": 0, "z": 0},
                    "yaw_deg": ((sun_yaw + 180.0) % 360.0) - 180.0,
                    "pitch_deg": sun.elevation_deg,
                    "roll_deg": 0.0,
                }
            )
        )
        for lid, light in sorted(spec.lighting.lights.items()):
            lp = light.pose
            lights.append(
                LightSample.model_validate(
                    {
                        "t": t,
                        "light_id": lid,
                        "position": lp.position.model_dump(),
                        "yaw_deg": lp.yaw_deg,
                        "pitch_deg": lp.pitch_deg,
                        "roll_deg": lp.roll_deg,
                    }
                )
            )
    header = TraceHeader(spec_sha256=spec.sha256(), episode_seed=0, simulated=True)
    return EpisodeTrace(header=header, objects=tuple(objects), nav=tuple(nav), lights=tuple(lights))


def kinematic_telemetry(spec: SceneSpec, catalogue: Catalogue) -> Telemetry:
    """Telemetry rows matching :func:`kinematic_trace`: 100 pre-roll rows and 1,501 episode rows,
    the robot on its straight route at full speed, nothing penetrating, feet on the floor, every
    wheel grounded.  A test fixture, not evidence."""
    rid = sorted(spec.robots)[0]
    robot = spec.robots[rid]
    points = [
        (robot.spawn.position.x, robot.spawn.position.y, robot.spawn.position.z),
        *((w.x, w.y, w.z) for w in robot.waypoints),
        (robot.goal.x, robot.goal.y, robot.goal.z),
    ]
    jackal = robot.prefab_id == "jackal_ab_v1"
    rows: list[dict[str, float | str | None]] = []
    for step in range(-100, 1501):
        t = round(step * 0.02, 4)
        x, y, z, yaw = _robot_pose(points, robot.max_speed_m_s, max(t, 0.0))
        moving = t >= 0 and math.hypot(x - points[-1][0], z - points[-1][2]) > 1e-6
        row: dict[str, float | str | None] = {
            "step": float(step),
            "t": t,
            "physics_steps": 1.0,
            "robot_x": x,
            "robot_y": y,
            "robot_z": z,
            "robot_yaw_deg": yaw,
            "up_y": 1.0,
            "support_tilt_deg": 0.0,
            "speed_m_s": robot.max_speed_m_s if moving else 0.0,
            "path_status": "complete",
            "robot_max_pen_m": 0.0,
            "limb_max_pen_m": 0.0 if not jackal else None,
            "limb_min_margin_m": 0.25 if not jackal else None,
            "prop_max_pen_m": 0.0,
            "contact_count": 0.0,
            "worst_pair_id": None,
        }
        if jackal:
            row.update({f"wheel_grounded_{w}": 1.0 for w in ("fl", "fr", "rl", "rr")})
        else:
            row.update(
                {
                    "foot_l_y": 0.0,
                    "foot_r_y": 0.0,
                    "floor_l_y": 0.0,
                    "floor_r_y": 0.0,
                    "pelvis_y": 0.95,
                }
            )
        rows.append(row)
    return Telemetry(tuple(rows))
