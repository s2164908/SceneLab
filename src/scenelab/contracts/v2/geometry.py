"""Plane geometry for the v2 shell checks and the shared pre-check (03 §7.6).

Everything here works in the floor plane (x, z) with yaw-only boxes, which is all the minimal
pre-check needs: oriented-box overlap, containment and straight corridors.  Pure functions on
floats; no Unity and no model.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Point = tuple[float, float]

EPS = 1e-9


def heading(yaw_deg: float) -> Point:
    """Unit forward vector of a body with this yaw (Unity: +z rotated clockwise seen from above)."""
    r = math.radians(yaw_deg)
    return (math.sin(r), math.cos(r))


def right_of(yaw_deg: float) -> Point:
    """Unit local +x of a body with this yaw."""
    r = math.radians(yaw_deg)
    return (math.cos(r), -math.sin(r))


@dataclass(frozen=True)
class Obb2:
    """A yaw-only box in the x-z plane: centre, half extents along local x and z, and yaw."""

    cx: float
    cz: float
    hx: float
    hz: float
    yaw_deg: float

    def axes(self) -> tuple[Point, Point]:
        return right_of(self.yaw_deg), heading(self.yaw_deg)

    def corners(self) -> list[Point]:
        (ax, az), (fx, fz) = self.axes()
        out = []
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            out.append(
                (
                    self.cx + sx * self.hx * ax + sz * self.hz * fx,
                    self.cz + sx * self.hx * az + sz * self.hz * fz,
                )
            )
        return out


def _project(points: Sequence[Point], axis: Point) -> tuple[float, float]:
    vals = [p[0] * axis[0] + p[1] * axis[1] for p in points]
    return min(vals), max(vals)


def obb_overlap_depth(a: Obb2, b: Obb2) -> float:
    """Smallest separating-axis overlap of two boxes (<= 0 when they are apart or touching)."""
    ca, cb = a.corners(), b.corners()
    depth = math.inf
    for axis in (*a.axes(), *b.axes()):
        amin, amax = _project(ca, axis)
        bmin, bmax = _project(cb, axis)
        depth = min(depth, min(amax, bmax) - max(amin, bmin))
    return depth


def interval_overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return min(a1, b1) - max(a0, b0)


def segment_rect(p: Point, q: Point, half_width: float) -> Obb2 | None:
    """The straight corridor of a route segment: a box from p to q, ``half_width`` either side."""
    dx, dz = q[0] - p[0], q[1] - p[1]
    length = math.hypot(dx, dz)
    if length < EPS:
        return None
    yaw = math.degrees(math.atan2(dx, dz))
    return Obb2((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, half_width, length / 2, yaw)


def segment_hits_obb(p: Point, q: Point, box: Obb2, tol: float = 1e-6) -> bool:
    """True when segment pq passes through the interior of ``box`` (touching is not a hit)."""
    if math.hypot(q[0] - p[0], q[1] - p[1]) < EPS:
        return False
    # Work in the box frame, then clip the segment against the slab of each axis.
    ax, fz = box.axes()

    def local(pt: Point) -> Point:
        dx, dz = pt[0] - box.cx, pt[1] - box.cz
        return (dx * ax[0] + dz * ax[1], dx * fz[0] + dz * fz[1])

    lp, lq = local(p), local(q)
    t0, t1 = 0.0, 1.0
    for i, half in ((0, box.hx - tol), (1, box.hz - tol)):
        if half <= 0:
            return False
        d = lq[i] - lp[i]
        if abs(d) < EPS:
            if not -half < lp[i] < half:
                return False
            continue
        ta, tb = (-half - lp[i]) / d, (half - lp[i]) / d
        if ta > tb:
            ta, tb = tb, ta
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 >= t1:
            return False
    return True


def point_in_polygon(pt: Point, poly: Sequence[Point], tol: float = 1e-6) -> bool:
    """Inside or on the boundary (within ``tol``)."""
    for i in range(len(poly)):
        if point_segment_distance(pt, poly[i], poly[(i + 1) % len(poly)]) <= tol:
            return True
    inside = False
    x, z = pt
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, zi = poly[i]
        xj, zj = poly[j]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi:
            inside = not inside
        j = i
    return inside


def point_segment_distance(pt: Point, a: Point, b: Point) -> float:
    dx, dz = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dz * dz
    if length2 < EPS:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    t = max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dz) / length2))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dz))


def segment_obb_distance(a: Point, b: Point, box: Obb2) -> float:
    """Distance between a segment and a box (0 when they touch or cross)."""
    if segment_hits_obb(a, b, box, tol=0.0):
        return 0.0
    corners = box.corners()
    dists = [point_segment_distance(c, a, b) for c in corners]
    for i in range(4):
        c0, c1 = corners[i], corners[(i + 1) % 4]
        dists.append(point_segment_distance(a, c0, c1))
        dists.append(point_segment_distance(b, c0, c1))
    return min(dists)


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    """True when segments ab and cd share any point (including touching and collinear overlap)."""
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)

    def on(p: Point, q: Point, r: Point) -> bool:
        return (
            min(p[0], r[0]) - EPS <= q[0] <= max(p[0], r[0]) + EPS
            and min(p[1], r[1]) - EPS <= q[1] <= max(p[1], r[1]) + EPS
        )

    if ((o1 > EPS and o2 < -EPS) or (o1 < -EPS and o2 > EPS)) and (
        (o3 > EPS and o4 < -EPS) or (o3 < -EPS and o4 > EPS)
    ):
        return True
    return (
        (abs(o1) <= EPS and on(a, c, b))
        or (abs(o2) <= EPS and on(a, d, b))
        or (abs(o3) <= EPS and on(c, a, d))
        or (abs(o4) <= EPS and on(c, b, d))
    )


def polygon_area(poly: Sequence[Point]) -> float:
    """Signed area (positive when the vertices run anticlockwise in the x-z plane)."""
    s = 0.0
    for i in range(len(poly)):
        x0, z0 = poly[i]
        x1, z1 = poly[(i + 1) % len(poly)]
        s += x0 * z1 - x1 * z0
    return s / 2


def polygon_is_simple(poly: Sequence[Point]) -> bool:
    """No repeated vertex and no two non-adjacent edges touching."""
    n = len(poly)
    if len({(round(p[0], 9), round(p[1], 9)) for p in poly}) != n:
        return False
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or j == (i + 1) % n:
                continue
            if segments_cross(a, b, poly[j], poly[(j + 1) % n]):
                return False
    return True


def polygons_overlap(p: Sequence[Point], q: Sequence[Point]) -> bool:
    """True when two simple polygons share interior area (shared edges and corners are allowed)."""

    # Interior intersection exists when an edge of one properly crosses an edge of the other, or a
    # vertex of one lies strictly inside the other, or one polygon's centroid lies inside the other.
    def strictly_inside(pt: Point, poly: Sequence[Point]) -> bool:
        if any(
            point_segment_distance(pt, poly[i], poly[(i + 1) % len(poly)]) <= 1e-6
            for i in range(len(poly))
        ):
            return False
        return point_in_polygon(pt, poly)

    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        for j in range(len(q)):
            c, d = q[j], q[(j + 1) % len(q)]
            o1, o2 = _orient(a, b, c), _orient(a, b, d)
            o3, o4 = _orient(c, d, a), _orient(c, d, b)
            if o1 * o2 < -EPS and o3 * o4 < -EPS:
                return True
    if any(strictly_inside(v, q) for v in p) or any(strictly_inside(v, p) for v in q):
        return True
    # Identical polygons share every vertex and edge; test edge midpoints' inward offsets.
    for poly, other in ((p, q), (q, p)):
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            n = inward_normal(poly, i)
            probe = (mid[0] + 1e-4 * n[0], mid[1] + 1e-4 * n[1])
            if strictly_inside(probe, other):
                return True
    return False


def inward_normal(poly: Sequence[Point], edge: int) -> Point:
    """Unit normal of edge ``edge`` (from vertex ``edge`` to ``edge + 1``) pointing into ``poly``."""
    a, b = poly[edge], poly[(edge + 1) % len(poly)]
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    # For an anticlockwise polygon (positive signed area) the interior is to the left of each edge.
    left = (-dz / length, dx / length)
    return left if polygon_area(poly) > 0 else (-left[0], -left[1])


def edge_length(poly: Sequence[Point], edge: int) -> float:
    a, b = poly[edge], poly[(edge + 1) % len(poly)]
    return math.hypot(b[0] - a[0], b[1] - a[1])
