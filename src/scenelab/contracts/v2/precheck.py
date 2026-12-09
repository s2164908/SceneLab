"""The shared t = 0 pre-check (03 §7.6 step 8; 05 §9.1), identical in every cell.

Deliberately minimal: box overlap above 0.01 m, out of bounds, support, and **straight**
route-corridor clearance (half-width = robot half-width + 0.05 m).  No turn sweep, no mover
schedule and no lighting lint: passing this check is what makes a seeded defect
"pre-check-invisible" for the lintability classes, and keeping it minimal leaves the frozen lint
suite and the kinematic simulator of offline study O7 a separate competitor.  Boxes are the
catalogue's collision boxes, yaw-only, at their t = 0 poses (movers included).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from scenelab.contracts.errors import FieldError
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import PlanarPose
from scenelab.contracts.v2.errors import field_error
from scenelab.contracts.v2.geometry import (
    Obb2,
    Point,
    interval_overlap,
    obb_overlap_depth,
    point_in_polygon,
    segment_hits_obb,
    segment_obb_distance,
    segment_rect,
)
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.scene import RoomShellSpec, SceneSpec, YardShellSpec

OVERLAP_TOL_M: Final = 0.01  # box overlap above this fails
SUPPORT_TOL_M: Final = 0.01  # resting gap or sink beyond this fails
# A wall-mounted object's footprint must be this close to the wall's edge line.  The builder's walls
# put their inner face on the line (exterior) or 0.01 m into the room (a 0.02 m shared partition).
WALL_SUPPORT_TOL_M: Final = 0.02
BOUNDS_TOL_M: Final = 0.01
CORRIDOR_MARGIN_M: Final = 0.05  # corridor half-width = robot half-width + this
FLOOR_Y_M: Final = 0.0


@dataclass(frozen=True)
class Body:
    pointer: str  # where a finding about this body points (a motif member points at its params)
    ident: str
    box: Obb2
    y0: float
    y1: float
    is_robot: bool = False


def _object_bodies(spec: SceneSpec, catalogue: Catalogue) -> list[Body]:
    out = []
    for oid, obj in sorted(spec.objects.items()):
        size = catalogue.assets[obj.asset_id].size_m
        s = obj.transform.uniform_scale
        p = obj.transform.position
        out.append(
            Body(
                f"/objects/{oid}",
                oid,
                Obb2(p.x, p.z, size.x * s / 2, size.z * s / 2, obj.transform.yaw_deg),
                p.y,
                p.y + size.y * s,
            )
        )
    for m in expand_all(spec, catalogue):
        size = catalogue.assets[m.asset_id].size_m
        out.append(
            Body(
                f"/motifs/{m.motif_id}/params",
                m.id,
                Obb2(m.x, m.z, size.x / 2, size.z / 2, m.yaw_deg),
                m.y,
                m.y + size.y,
            )
        )
    return out


def _robot_bodies(
    spec: SceneSpec, catalogue: Catalogue, spawns: Mapping[str, PlanarPose] | None = None
) -> list[Body]:
    """Each robot's footprint box at its spawn, or at ``spawns[rid]`` when given (an episode's
    ``effective_spawn``)."""
    out = []
    for rid, robot in sorted(spec.robots.items()):
        info = catalogue.robot_prefabs[robot.prefab_id]
        spawn = (spawns or {}).get(rid, robot.spawn)
        p = spawn.position
        out.append(
            Body(
                f"/robots/{rid}/spawn",
                rid,
                Obb2(p.x, p.z, info.half_width_m, info.length_m / 2, spawn.yaw_deg),
                p.y,
                p.y + info.height_m,
                is_robot=True,
            )
        )
    return out


def _overlap_depth(a: Body, b: Body) -> float:
    """Rule (1)'s depth: the planar box overlap, capped by the vertical one."""
    return min(obb_overlap_depth(a.box, b.box), interval_overlap(a.y0, a.y1, b.y0, b.y1))


def deepest_overlap(
    spec: SceneSpec, catalogue: Catalogue, spawns: Mapping[str, PlanarPose] | None = None
) -> tuple[float, tuple[str, str] | None]:
    """Rule (1) as a measure: the deepest box overlap between two bodies at t = 0 (objects, motif
    members and robots, the robots at ``spawns`` when given) and the pair, ``(0.0, None)`` when no
    two bodies overlap.  ``H.static_penetration`` reads it (the built scene before any physics
    step)."""
    bodies = _object_bodies(spec, catalogue) + _robot_bodies(spec, catalogue, spawns)
    deepest: tuple[float, tuple[str, str] | None] = (0.0, None)
    for i, a in enumerate(bodies):
        for b in bodies[i + 1 :]:
            depth = _overlap_depth(a, b)
            if depth > deepest[0]:
                deepest = (depth, (a.ident, b.ident))
    return deepest


def _off_line(pt: Point, a: Point, ux: float, uz: float) -> float:
    """Distance of ``pt`` from the line through ``a`` with unit direction ``(ux, uz)``."""
    return abs((pt[0] - a[0]) * uz - (pt[1] - a[1]) * ux)


def wall_pieces(shell: RoomShellSpec) -> list[tuple[Point, Point]]:
    """Room walls as segments, with every doorway (an opening with no sill) cut out of each wall
    collinear with it, so a shared wall is open from both rooms."""
    cuts: list[tuple[Point, Point]] = []
    for opening in shell.openings.values():
        if opening.sill_m > SUPPORT_TOL_M:
            continue  # a window: the wall below its sill still blocks a robot
        ref = opening.wall_ref
        room = shell.rooms.get(ref.room_id)
        if room is None or ref.edge >= len(room.polygon):
            continue
        va, vb = room.polygon[ref.edge], room.polygon[(ref.edge + 1) % len(room.polygon)]
        span = ((vb.x - va.x) ** 2 + (vb.z - va.z) ** 2) ** 0.5
        dx, dz = (vb.x - va.x) / span, (vb.z - va.z) / span
        s0, s1 = ref.offset_m - opening.width_m / 2, ref.offset_m + opening.width_m / 2
        cuts.append(((va.x + s0 * dx, va.z + s0 * dz), (va.x + s1 * dx, va.z + s1 * dz)))
    pieces: list[tuple[Point, Point]] = []
    for room in shell.rooms.values():
        poly = [(v.x, v.z) for v in room.polygon]
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
            ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            removed: list[tuple[float, float]] = []
            for c0, c1 in cuts:
                # Collinear with this edge?  Both cut ends on the edge's line.
                if _off_line(c0, a, ux, uz) > 1e-6 or _off_line(c1, a, ux, uz) > 1e-6:
                    continue
                t0 = (c0[0] - a[0]) * ux + (c0[1] - a[1]) * uz
                t1 = (c1[0] - a[0]) * ux + (c1[1] - a[1]) * uz
                lo, hi = max(0.0, min(t0, t1)), min(length, max(t0, t1))
                if hi > lo:
                    removed.append((lo, hi))
            t = 0.0
            for lo, hi in sorted(removed):
                if lo > t:
                    pieces.append(
                        ((a[0] + t * ux, a[1] + t * uz), (a[0] + lo * ux, a[1] + lo * uz))
                    )
                t = max(t, hi)
            if t < length:
                pieces.append(((a[0] + t * ux, a[1] + t * uz), b))
    return pieces


def _in_bounds(spec: SceneSpec, pt: Point) -> bool:
    shell = spec.shell
    if isinstance(shell, RoomShellSpec):
        return any(
            point_in_polygon(pt, [(v.x, v.z) for v in room.polygon], tol=BOUNDS_TOL_M)
            for room in shell.rooms.values()
        )
    if isinstance(shell, YardShellSpec):
        e = shell.extent_m
        return (
            -BOUNDS_TOL_M <= pt[0] <= e.x_m + BOUNDS_TOL_M
            and -BOUNDS_TOL_M <= pt[1] <= e.z_m + BOUNDS_TOL_M
        )
    return True  # pipe_v1 (FB10 only): bounds are the pipe gates' business


def precheck_errors(spec: SceneSpec, catalogue: Catalogue) -> list[FieldError]:
    """Every pre-check failure of ``spec`` (empty when it passes).  Assumes the spec already
    passed the catalogue and reference checks."""
    errors: list[FieldError] = []
    objects = _object_bodies(spec, catalogue)
    robots = _robot_bodies(spec, catalogue)
    bodies = objects + robots
    by_id = {b.ident: b for b in bodies}

    # (1) Box overlap above 0.01 m at t = 0.
    for i, a in enumerate(bodies):
        for b in bodies[i + 1 :]:
            depth = _overlap_depth(a, b)
            if depth > OVERLAP_TOL_M:
                errors.append(
                    field_error(
                        a.pointer,
                        "overlap",
                        f"{a.ident} and {b.ident} overlap by {depth:.3f} m at t = 0",
                        observed=round(depth, 4),
                        limit=OVERLAP_TOL_M,
                    )
                )

    # (2) Out of bounds: every footprint corner, and every robot route point.
    for body in bodies:
        if any(not _in_bounds(spec, c) for c in body.box.corners()):
            errors.append(
                field_error(
                    body.pointer, "out_of_bounds", f"{body.ident} leaves the shell at t = 0"
                )
            )
    for rid, robot in sorted(spec.robots.items()):
        for name, pts in (
            ("goal", [robot.goal]),
            ("waypoints", robot.waypoints),
        ):
            for k, p in enumerate(pts):
                if not _in_bounds(spec, (p.x, p.z)):
                    ptr = f"/robots/{rid}/{name}" + (f"/{k}" if name == "waypoints" else "")
                    errors.append(
                        field_error(ptr, "out_of_bounds", f"{rid} {name} is outside the shell")
                    )

    # (3) Support.
    walls = wall_pieces(spec.shell) if isinstance(spec.shell, RoomShellSpec) else []
    for body in objects:
        oid = body.ident
        obj = spec.objects.get(oid)
        kind, ref = ("floor", None) if obj is None else (obj.support.kind, obj.support.ref_id)
        if kind == "floor":
            gap = body.y0 - FLOOR_Y_M
            if abs(gap) > SUPPORT_TOL_M:
                errors.append(
                    field_error(
                        body.pointer,
                        "support",
                        f"{oid} should rest on the floor but is {gap:+.3f} m off it",
                        observed=round(gap, 4),
                        limit=SUPPORT_TOL_M,
                    )
                )
        elif kind == "instance" and ref is not None and ref in by_id:
            under = by_id[ref]
            gap = body.y0 - under.y1
            centre_inside = point_in_polygon((body.box.cx, body.box.cz), under.box.corners(), tol=0)
            if abs(gap) > SUPPORT_TOL_M or not centre_inside:
                errors.append(
                    field_error(
                        body.pointer,
                        "support",
                        f"{oid} does not rest on {ref} (gap {gap:+.3f} m, centre over it: "
                        f"{centre_inside})",
                        observed=round(gap, 4),
                        limit=SUPPORT_TOL_M,
                    )
                )
        elif kind == "wall" and isinstance(spec.shell, RoomShellSpec) and ref in spec.shell.rooms:
            room = spec.shell.rooms[ref]
            poly = [(v.x, v.z) for v in room.polygon]
            edges = [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]
            dist = min(segment_obb_distance(a, b, body.box) for a, b in edges)
            if dist > WALL_SUPPORT_TOL_M:
                errors.append(
                    field_error(
                        body.pointer,
                        "support",
                        f"{oid} is {dist:.3f} m from the nearest wall of {ref}",
                        observed=round(dist, 4),
                        limit=WALL_SUPPORT_TOL_M,
                    )
                )

    # (4) Straight route-corridor clearance at t = 0 (no turn sweep).
    for rid, robot in sorted(spec.robots.items()):
        info = catalogue.robot_prefabs[robot.prefab_id]
        half = info.half_width_m + CORRIDOR_MARGIN_M
        band = (robot.spawn.position.y, robot.spawn.position.y + info.height_m)
        route = [
            (robot.spawn.position.x, robot.spawn.position.z),
            *((w.x, w.z) for w in robot.waypoints),
            (robot.goal.x, robot.goal.z),
        ]
        for k in range(len(route) - 1):
            rect = segment_rect(route[k], route[k + 1], half)
            if rect is None:
                continue
            seg_ptr = f"/robots/{rid}/" + ("waypoints" if robot.waypoints else "goal")
            for body in bodies:
                if body.ident == rid:
                    continue
                if interval_overlap(band[0], band[1], body.y0, body.y1) <= OVERLAP_TOL_M:
                    continue
                if obb_overlap_depth(rect, body.box) > 1e-6:
                    errors.append(
                        field_error(
                            body.pointer,
                            "corridor",
                            f"{body.ident} blocks the straight corridor of {rid} segment {k} "
                            f"(half-width {half:.2f} m)",
                            limit=round(half, 4),
                        )
                    )
            for wa, wb in walls:
                if segment_hits_obb(wa, wb, rect):
                    errors.append(
                        field_error(
                            seg_ptr,
                            "corridor",
                            f"a wall crosses the straight corridor of {rid} segment {k} "
                            f"(half-width {half:.2f} m; doorway too narrow or missing)",
                            limit=round(half, 4),
                        )
                    )
                    break
    return errors
