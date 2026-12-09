"""Plane geometry of a commanded route: headings, the footprint swept along the route, the first contact of that
corridor with a hazard, and signed lateral offsets from the route line.

Conventions: metres, the horizontal plane of the Unity axes written (x, z); a yaw of 0 heads along +z and +90 deg
along +x (Unity yaw about +y); the right of a heading (hx, hz) is (hz, -hx), so with the route heading +z the right
is +x. A route is a polyline of (x, z) points.

FAITH.distance (DN-3, DN-3b, DEV-EXPOSURE 2026-11-06): the distance is measured along the commanded route. The
corridor is the robot's footprint (seen from above, in the robot's own frame) carried along the route, turned to the
heading of each segment. `s` is the arc length the robot's origin has covered when the footprint first touches the
hazard, `P` the point where it touches (a vertex of the footprint on a hazard edge, or a hazard vertex on a footprint
edge), `a` the forward coordinate of `P` in the robot's frame at that moment (so `a` is the forward coordinate of the
footprint vertex that touched, or of the touched point) and `f` the front-most extent of the footprint. Four readings,
all along the route:

    origin_contact_m  = s + a = coordinate of P along the route, from the robot origin
    front_contact_m   = s + a - f = the same, from the front-most collider point
    origin_centre_m   = coordinate of the hazard centre along the route, from the robot origin
    front_centre_m    = the same, from the front-most collider point

(`a` is not `f` unless the front-most vertex touched; for a hazard face square to the route the first reading is the
plain distance from the origin to that face.) The hazard centre is the area centroid of a polygon, or the midpoint
along the path of a segment / polyline. A hazard the corridor never reaches within the route is `not_met`; one the
footprint would reach by moving the other way is `behind_start`; both are violations of a distance constraint
whatever the centre says.

First contact of two polygons carried by a translation happens when a vertex of one meets an edge of the other, so
`first_contact` casts every vertex of the moving polygon along the direction at the target's edges and every vertex
of the target backwards at the moving polygon's edges. Any simple polygon, an open polyline or a single segment is a
valid target. `_EPS` is a numerical guard for degenerate geometry, not a check threshold.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from eval_v4.geometry import point_in_polygon

_EPS = 1e-9
MIN_RING = 3  # vertices of a polygon ring


def heading(yaw_deg: float) -> np.ndarray:
    """Unit vector (x, z) of a Unity yaw."""
    angle = math.radians(yaw_deg)
    return np.array([math.sin(angle), math.cos(angle)])


def right_of(direction: Sequence[float]) -> np.ndarray:
    """The right-hand perpendicular of a heading (+x for a heading of +z)."""
    return np.array([direction[1], -direction[0]])


def _cross(a, b) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


# ---- polylines --------------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Polyline:
    points: np.ndarray  # (n, 2), n >= 2, no zero-length segments

    @staticmethod
    def of(points) -> "Polyline":
        pts = np.asarray(points, dtype=float)
        if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 2:
            raise ValueError("a route is a list of at least two (x, z) points")
        keep = [pts[0]]
        for p in pts[1:]:
            if np.linalg.norm(p - keep[-1]) > _EPS:
                keep.append(p)
        if len(keep) < 2:
            raise ValueError("a route needs a start and a different end point")
        return Polyline(np.array(keep))

    @property
    def segments(self) -> list[tuple[np.ndarray, np.ndarray, float]]:
        """(start point, unit direction, length) of every segment."""
        out = []
        for a, b in zip(self.points[:-1], self.points[1:]):
            length = float(np.linalg.norm(b - a))
            out.append((a, (b - a) / length, length))
        return out

    @property
    def length(self) -> float:
        return float(sum(length for _, _, length in self.segments))


def signed_lateral(point: Sequence[float], route: Polyline) -> float:
    """Signed perpendicular offset of a point from the route line (left negative, right positive), measured from
    the line of the segment nearest to the point."""
    p = np.asarray(point, dtype=float)
    best, best_distance = None, math.inf
    for a, u, length in route.segments:
        along = float(np.clip((p - a) @ u, 0.0, length))
        distance = float(np.linalg.norm(p - (a + along * u)))
        if distance < best_distance - _EPS:
            best, best_distance = (a, u), distance
    a, u = best
    return float((p - a) @ right_of(u))


def extent_along(points, direction: Sequence[float]) -> float:
    """Length of the projection of a point set on a direction (max minus min)."""
    projection = np.asarray(points, dtype=float) @ np.asarray(direction, dtype=float)
    return float(projection.max() - projection.min())


# ---- first contact of a translated polygon ---------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Target:
    """A hazard seen from above: a polygon ring (`closed`), or an open polyline / single segment."""

    vertices: np.ndarray  # (n, 2)
    closed: bool

    @staticmethod
    def ring(points) -> "Target":
        return Target(np.asarray(points, dtype=float), True)

    @staticmethod
    def line(points) -> "Target":
        return Target(np.asarray(points, dtype=float), False)

    def edges(self) -> list[tuple[np.ndarray, np.ndarray]]:
        v = self.vertices
        count = len(v) if (self.closed and len(v) >= MIN_RING) else len(v) - 1
        return [(v[i], v[(i + 1) % len(v)]) for i in range(max(count, 0))]


def _ring_edges(points: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    n = len(points)
    if n < 2:
        return []
    if n == 2:
        return [(points[0], points[1])]
    return [(points[i], points[(i + 1) % n]) for i in range(n)]


def _on_segment(a, b, p) -> bool:
    return (min(a[0], b[0]) - _EPS <= p[0] <= max(a[0], b[0]) + _EPS
            and min(a[1], b[1]) - _EPS <= p[1] <= max(a[1], b[1]) + _EPS)


def _meet_points(p1, p2, q1, q2) -> list[np.ndarray]:
    """The point where the closed segments p1-p2 and q1-q2 meet; for overlapping collinear segments the end points
    that lie on the other segment; empty if they do not meet."""
    d, e = p2 - p1, q2 - q1
    denominator = _cross(d, e)
    if abs(denominator) > _EPS:
        t = _cross(q1 - p1, e) / denominator
        s = _cross(q1 - p1, d) / denominator
        if -_EPS <= t <= 1.0 + _EPS and -_EPS <= s <= 1.0 + _EPS:
            return [p1 + t * d]
        return []
    return [p for p, a, b in ((q1, p1, p2), (q2, p1, p2), (p1, q1, q2), (p2, q1, q2))
            if abs(_cross(b - a, p - a)) <= _EPS and _on_segment(a, b, p)]


def _overlap_points(moving: np.ndarray, target: Target) -> list[np.ndarray]:
    """Points of the region the moving polygon and the target share right now (empty: they do not touch): where edges
    meet and the vertices of either that lie inside the other."""
    points: list[np.ndarray] = []
    for a, b in _ring_edges(moving):
        for c, d in target.edges():
            points += _meet_points(a, b, c, d)
    if len(moving) >= MIN_RING:
        points += [v for v in target.vertices if point_in_polygon(v, moving)]
    if target.closed and len(target.vertices) >= MIN_RING:
        points += [v for v in moving if point_in_polygon(v, target.vertices)]
    return points


def _ray_hits(origin, direction, a, b) -> float | None:
    """Smallest t >= 0 with origin + t * direction on the segment a-b (None if the ray misses it or runs along it)."""
    edge = b - a
    denominator = _cross(direction, edge)
    if abs(denominator) <= _EPS:
        return None
    t = _cross(a - origin, edge) / denominator
    s = _cross(a - origin, direction) / denominator
    if t < -_EPS or s < -_EPS or s > 1.0 + _EPS:
        return None
    return max(t, 0.0)


@dataclass(frozen=True, eq=False)
class Contact:
    t: float  # distance the moving polygon was carried
    point: np.ndarray  # (2,) where they touch (world frame, after the carry)


def first_contact_point(moving, direction: Sequence[float], target: Target) -> Contact | None:
    """The first contact of the polygon `moving` (its vertices in order) carried along the unit `direction` with the
    target: the smallest carry t >= 0 and the touching point; t = 0 and the touching point with the smallest
    coordinate along `direction` if they already share a point; None if they never meet."""
    poly = np.asarray(moving, dtype=float)
    u = np.asarray(direction, dtype=float)
    shared = _overlap_points(poly, target)
    if shared:
        return Contact(0.0, min(shared, key=lambda p: float(p @ u)))
    found: list[Contact] = []
    for vertex in poly:
        for a, b in target.edges():
            t = _ray_hits(vertex, u, a, b)
            if t is not None:
                found.append(Contact(t, vertex + t * u))
    for vertex in target.vertices:
        for a, b in _ring_edges(poly):
            t = _ray_hits(vertex, -u, a, b)
            if t is not None:
                found.append(Contact(t, np.asarray(vertex, dtype=float)))
    return min(found, key=lambda c: c.t) if found else None


def first_contact(moving, direction: Sequence[float], target: Target) -> float | None:
    """The smallest distance t >= 0 by which `moving` has to be carried along the unit `direction` to touch the
    target; 0 if they already share a point; None if they never meet."""
    contact = first_contact_point(moving, direction, target)
    return None if contact is None else contact.t


def hazard_centre(target: Target) -> np.ndarray:
    """The centre of a hazard: the area centroid of a polygon ring, else the point half way along the path."""
    v = target.vertices
    if target.closed and len(v) >= MIN_RING:
        x, z = v[:, 0], v[:, 1]
        x2, z2 = np.roll(x, -1), np.roll(z, -1)
        cross = x * z2 - x2 * z
        area = cross.sum() / 2.0
        if abs(area) > _EPS:
            return np.array([((x + x2) * cross).sum(), ((z + z2) * cross).sum()]) / (6.0 * area)
        return v.mean(axis=0)
    if len(v) == 1:
        return np.asarray(v[0], dtype=float)
    lengths = np.linalg.norm(np.diff(v, axis=0), axis=1)
    half = lengths.sum() / 2.0
    for (a, b), length, before in zip(zip(v[:-1], v[1:]), lengths, np.concatenate([[0.0], np.cumsum(lengths)[:-1]])):
        if before + length >= half - _EPS:
            return a + (b - a) * ((half - before) / length if length > _EPS else 0.0)
    return np.asarray(v[-1], dtype=float)


# ---- the swept corridor ----------------------------------------------------------------------------

NOT_MET, BEHIND_START = "not_met", "behind_start"


@dataclass(frozen=True)
class Sweep:
    """First contact of the corridor with a hazard (see the module docstring for the four readings)."""

    arc_m: float | None  # s
    front_m: float  # f
    segment: int | None
    reason: str | None  # None when contact was found; else NOT_MET or BEHIND_START
    contact_along_m: float | None = None  # s + a
    centre_along_m: float | None = None  # coordinate of the hazard centre along the route

    @property
    def origin_contact_m(self) -> float | None:
        return self.contact_along_m

    @property
    def front_contact_m(self) -> float | None:
        return None if self.contact_along_m is None else self.contact_along_m - self.front_m

    @property
    def origin_centre_m(self) -> float | None:
        return self.centre_along_m

    @property
    def front_centre_m(self) -> float | None:
        return None if self.centre_along_m is None else self.centre_along_m - self.front_m

    def readings(self) -> dict[str, float]:
        return {"origin_contact_m": self.origin_contact_m, "front_contact_m": self.front_contact_m,
                "origin_centre_m": self.origin_centre_m, "front_centre_m": self.front_centre_m}


def along_route(point: Sequence[float], route: Polyline) -> float:
    """Coordinate of a point along the route from its start: the projection on the nearest segment (not clamped, so a
    point beyond the end reads longer than the route and one before the start reads negative)."""
    p = np.asarray(point, dtype=float)
    best, best_distance, consumed = None, math.inf, 0.0
    for a, u, length in route.segments:
        clamped = float(np.clip((p - a) @ u, 0.0, length))
        distance = float(np.linalg.norm(p - (a + clamped * u)))
        if distance < best_distance - _EPS:
            best, best_distance = consumed + float((p - a) @ u), distance
        consumed += length
    return best


def to_local(footprint, origin: Sequence[float], yaw_deg: float) -> np.ndarray:
    """A world footprint (n, 2) as (forward, right) coordinates of the robot at `origin` with heading `yaw_deg`."""
    forward = heading(yaw_deg)
    right = right_of(forward)
    rel = np.asarray(footprint, dtype=float) - np.asarray(origin, dtype=float)
    return np.stack([rel @ forward, rel @ right], axis=1)


def sweep_route(local: np.ndarray, route: Polyline, target: Target) -> Sweep:
    """Carry a footprint given in (forward, right) coordinates along the route and report the first contact.

    The footprint is turned to the heading of each segment and starts every segment with its origin on the segment's
    start point. A footprint with no points is the origin alone."""
    if len(local) == 0:
        local = np.zeros((1, 2))
    front = float(local[:, 0].max())
    consumed = 0.0
    segments = route.segments
    for index, (start, u, length) in enumerate(segments):
        r = right_of(u)
        world = start + local[:, :1] * u + local[:, 1:] * r
        contact = first_contact_point(world, u, target)
        if contact is not None and contact.t <= length + _EPS:
            touch = consumed + float((contact.point - start) @ u)  # s + the forward coordinate of the touching point
            return Sweep(consumed + min(contact.t, length), front, index, None, touch,
                         along_route(hazard_centre(target), route))
        consumed += length
    start, u, _ = segments[0]
    world = start + local[:, :1] * u + local[:, 1:] * right_of(u)
    behind = first_contact_point(world, -u, target)
    return Sweep(None, front, None, BEHIND_START if behind is not None else NOT_MET)
