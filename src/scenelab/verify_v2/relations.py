"""``H.goal_relations``: the GoalSpec's spatial relations on the built scene at t = 0.

05 §10.2 and 06 §5 list "GoalSpec relations" among the static hard gates; ``contracts/v2/goal.py``
defines five relations in one line each.  The spec-apply audit (22 Oct) found that nothing evaluated
them (only their references were checked).  The rules below make each one measurable; each is a design
judgment of the manager's (22 Oct) within the contract's definition:

* ``on`` (a rests on b): a's bottom within H.support's tolerance (0.01 m) of b's top under a's centre,
  and a's footprint centre inside b's footprint, on the t = 0 boxes.  a's declared support is not
  consulted (that is H.support's job).
* ``near`` (within ``max_distance_m``): the smallest planar distance between the two footprints, 0 when
  they overlap; a robot's footprint is its catalogue box at its t = 0 pose.
* ``facing`` (a's forward axis points at b within ``max_angle_deg``): the planar angle between a's +z
  at its t = 0 yaw and the direction from a's centre to b's centre.
* ``between`` (a lies between b and c): a's footprint touches the segment joining b's and c's centres,
  and a's centre projects strictly inside that segment.  No new constant.
* ``clear_path`` (a robot route from a to b keeps ``min_clearance_m``): such a route EXISTS on a static
  grid of :data:`CLEAR_PATH_GRID_M` cells, 8-connected, over the scene's floor (the rooms' polygons, or
  the yard's extent).  Obstacles are the walls with their doorways cut out (``precheck.wall_pieces``)
  and every object footprint at t = 0 except a's and b's; a free cell lies at least
  ``min_clearance_m`` from every obstacle and outside every footprint; a step between free cells
  crosses no wall, keeps the clearance from every footprint and, on a diagonal, has both orthogonal
  neighbours free.  The route starts and ends at the free cells nearest a's and b's footprints (a
  robot's at its t = 0 pose, a feature's at its spec pose).  No NavMesh and no robot: deterministic on
  any spec, and an L-shaped layout passes where a straight segment would not.

Subjects are read where H.support reads them: an object's world box at t = 0 from ``objects.jsonl``, a
robot's root and heading at t = 0 from ``navtrace.jsonl`` with its catalogue footprint, a shell feature
from the spec (static).  Which collections each subject may come from is ``goal.RELATION_SUBJECTS``;
validation refuses a GoalSpec that breaks it, and a relation that reaches the gate anyway, or names a
subject with no t = 0 sample, fails as an unsupported subject.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import (
    Obb2,
    Point,
    heading,
    obb_overlap_depth,
    point_in_polygon,
    point_segment_distance,
    segment_hits_obb,
    segment_obb_distance,
    segments_cross,
)
from scenelab.contracts.v2.goal import RELATION_SUBJECTS, GoalSpec, Relation
from scenelab.contracts.v2.precheck import wall_pieces
from scenelab.contracts.v2.scene import (
    Feature,
    RampFeature,
    RoomShellSpec,
    SceneSpec,
    YardShellSpec,
    shell_features,
)
from scenelab.verify_v2.traces import EpisodeTrace

EPS: Final = 1e-9
# The clear_path grid's cell size (the manager, 22 Oct, design judgment): 2 voxels of the NavMesh bake.
CLEAR_PATH_GRID_M: Final = 0.05
_COLLECTION_OF_KIND: Final = {"object": "objects", "robot": "robots", "feature": "features"}


@dataclass(frozen=True)
class Body:
    """A subject at t = 0: its footprint, vertical extent and heading; ``feature`` for a shell feature
    (a ramp's top depends on where along it one stands)."""

    id: str
    kind: str  # "object", "robot", "feature"
    box: Obb2
    bottom: float
    top: float
    feature: Feature | None = None

    @property
    def centre(self) -> Point:
        return (self.box.cx, self.box.cz)

    def top_at(self, pt: Point) -> float:
        """The body's top at ``pt``: its box's top, or a ramp's surface rising along travel."""
        if isinstance(self.feature, RampFeature):
            f = self.feature
            fx, fz = heading(f.pose.yaw_deg)
            along = (pt[0] - self.box.cx) * fx + (pt[1] - self.box.cz) * fz
            share = min(1.0, max(0.0, (along + f.depth_m / 2) / f.depth_m))
            return self.bottom + share * f.depth_m * math.tan(math.radians(f.slope_deg))
        return self.top


@dataclass(frozen=True)
class RelationVerdict:
    """One relation's outcome: what was measured against which limit, and why it failed."""

    index: int
    kind: str
    subjects: tuple[str, ...]
    passed: bool
    value: float | None
    limit: float | None
    reason: str


def bodies_at_t0(spec: SceneSpec, trace: EpisodeTrace, catalogue: Catalogue) -> dict[str, Body]:
    """Every object and motif member (``objects.jsonl`` at t = 0), robot (``navtrace.jsonl`` at t = 0
    and its catalogue footprint) and shell feature (the spec), by id."""
    out: dict[str, Body] = {}
    for s in trace.objects:
        if abs(s.t) < 1e-9:
            out[s.id] = Body(
                s.id,
                "object",
                s.footprint(),
                s.center.y - s.half_extents.y,
                s.center.y + s.half_extents.y,
            )
    for rid, robot in spec.robots.items():
        nav = trace.robot_at(rid, 0.0)
        info = catalogue.robot_prefabs.get(robot.prefab_id)
        if nav is None or abs(nav.t) > 1e-9 or info is None:
            continue
        box = Obb2(
            nav.position.x, nav.position.z, info.half_width_m, info.length_m / 2, nav.yaw_deg
        )
        out[rid] = Body(rid, "robot", box, nav.position.y, nav.position.y + info.height_m)
    for fid, f in shell_features(spec).items():
        p = f.pose.position
        height = (
            f.depth_m * math.tan(math.radians(f.slope_deg))
            if isinstance(f, RampFeature)
            else f.height_m
        )
        box = Obb2(p.x, p.z, f.width_m / 2, f.depth_m / 2, f.pose.yaw_deg)
        out[fid] = Body(fid, "feature", box, p.y, p.y + height, feature=f)
    return out


def _inside(pt: Point, box: Obb2, tol: float = 1e-6) -> bool:
    (ax, az), (fx, fz) = box.axes()
    dx, dz = pt[0] - box.cx, pt[1] - box.cz
    return abs(dx * ax + dz * az) <= box.hx + tol and abs(dx * fx + dz * fz) <= box.hz + tol


def point_box_distance(pt: Point, box: Obb2) -> float:
    """The planar distance from a point to a footprint (0 inside it)."""
    if _inside(pt, box, tol=0.0):
        return 0.0
    c = box.corners()
    return min(point_segment_distance(pt, c[i], c[(i + 1) % 4]) for i in range(4))


def footprint_distance(a: Obb2, b: Obb2) -> float:
    """The smallest planar distance between two footprints (0 when they overlap or touch)."""
    if obb_overlap_depth(a, b) > 0:
        return 0.0
    ca, cb = a.corners(), b.corners()
    return min(
        min(segment_obb_distance(ca[i], ca[(i + 1) % 4], b) for i in range(4)),
        min(segment_obb_distance(cb[i], cb[(i + 1) % 4], a) for i in range(4)),
    )


# --- clear_path: a route on the grid ----------------------------------------------------------------
Wall = tuple[Point, Point]


@dataclass
class _Grid:
    """The scene's floor as square cells of ``g`` metres: cell (i, j) has its centre at
    (x0 + (i + 0.5) g, z0 + (j + 0.5) g).  ``blocked`` is 1 off the floor or near an obstacle;
    ``near`` lists, per cell, the obstacles within two cells (a step from it is checked against them)."""

    x0: float
    z0: float
    nx: int
    nz: int
    g: float
    blocked: bytearray
    near: dict[int, list[Obb2 | Wall]] = field(default_factory=dict)

    def centre(self, k: int) -> Point:
        return (self.x0 + (k % self.nx + 0.5) * self.g, self.z0 + (k // self.nx + 0.5) * self.g)

    def cells_around(self, x_lo: float, x_hi: float, z_lo: float, z_hi: float) -> list[int]:
        i0 = max(0, math.floor((x_lo - self.x0) / self.g))
        i1 = min(self.nx - 1, math.floor((x_hi - self.x0) / self.g))
        j0 = max(0, math.floor((z_lo - self.z0) / self.g))
        j1 = min(self.nz - 1, math.floor((z_hi - self.z0) / self.g))
        return [j * self.nx + i for j in range(j0, j1 + 1) for i in range(i0, i1 + 1)]


def _floor(spec: SceneSpec) -> tuple[float, float, float, float, list[list[Point]] | None]:
    """The floor's bounding box and its room polygons (None for the yard: all of its extent)."""
    shell = spec.shell
    if isinstance(shell, RoomShellSpec):
        polys = [[(v.x, v.z) for v in room.polygon] for room in shell.rooms.values()]
        xs = [p[0] for poly in polys for p in poly]
        zs = [p[1] for poly in polys for p in poly]
        return min(xs), max(xs), min(zs), max(zs), polys
    if isinstance(shell, YardShellSpec):
        return 0.0, shell.extent_m.x_m, 0.0, shell.extent_m.z_m, None
    raise ValueError("clear_path needs a room or yard shell")


def _box_extent(box: Obb2) -> tuple[float, float, float, float]:
    c = box.corners()
    return min(p[0] for p in c), max(p[0] for p in c), min(p[1] for p in c), max(p[1] for p in c)


def _grid(spec: SceneSpec, obstacles: list[Obb2], walls: list[Wall], clearance: float) -> _Grid:
    x_lo, x_hi, z_lo, z_hi, polys = _floor(spec)
    g = CLEAR_PATH_GRID_M
    nx, nz = (
        max(1, math.ceil((x_hi - x_lo) / g - 1e-9)),
        max(1, math.ceil((z_hi - z_lo) / g - 1e-9)),
    )
    grid = _Grid(x_lo, z_lo, nx, nz, g, bytearray(nx * nz))
    if polys is not None:
        for k in range(nx * nz):
            pt = grid.centre(k)
            if not any(point_in_polygon(pt, poly) for poly in polys):
                grid.blocked[k] = 1
    reach = clearance + 2 * g
    for box in obstacles:
        bx0, bx1, bz0, bz1 = _box_extent(box)
        for k in grid.cells_around(bx0 - reach, bx1 + reach, bz0 - reach, bz1 + reach):
            d = point_box_distance(grid.centre(k), box)
            if d <= 0.0 or d < clearance - EPS:
                grid.blocked[k] = 1
            if d < 2 * g:
                grid.near.setdefault(k, []).append(box)
    for w0, w1 in walls:
        cells = grid.cells_around(
            min(w0[0], w1[0]) - reach,
            max(w0[0], w1[0]) + reach,
            min(w0[1], w1[1]) - reach,
            max(w0[1], w1[1]) + reach,
        )
        for k in cells:
            d = point_segment_distance(grid.centre(k), w0, w1)
            if d < clearance - EPS:
                grid.blocked[k] = 1
            if d < 2 * g:
                grid.near.setdefault(k, []).append((w0, w1))
    return grid


def _step_ok(grid: _Grid, k: int, n: int, clearance: float) -> bool:
    """A step between two free cells crosses no wall and keeps the clearance from every footprint."""
    obstacles = grid.near.get(k, []) + grid.near.get(n, [])
    if not obstacles:
        return True
    p, q = grid.centre(k), grid.centre(n)
    for ob in obstacles:
        if isinstance(ob, Obb2):
            if (
                segment_hits_obb(p, q, ob, tol=0.0)
                or segment_obb_distance(p, q, ob) < clearance - EPS
            ):
                return False
        elif segments_cross(p, q, ob[0], ob[1]):
            return False
    return True


def _nearest_free(grid: _Grid, box: Obb2) -> int | None:
    """The free cell nearest a footprint (ties: the lower row, then column), or None."""
    bx0, bx1, bz0, bz1 = _box_extent(box)
    reach = 2 * grid.g
    span = max(grid.nx, grid.nz) * grid.g
    while True:
        best: tuple[float, int] | None = None
        for k in grid.cells_around(bx0 - reach, bx1 + reach, bz0 - reach, bz1 + reach):
            if not grid.blocked[k]:
                cand = (point_box_distance(grid.centre(k), box), k)
                if best is None or cand < best:
                    best = cand
        if best is not None and best[0] <= reach:
            return best[1]
        if reach > span:
            return best[1] if best is not None else None
        reach *= 2


_STEPS: Final = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def route_exists(
    spec: SceneSpec, a: Body, b: Body, others: list[Obb2], clearance: float
) -> tuple[bool, str]:
    """clear_path: whether free cells connect the cells nearest a's and b's footprints (module doc)."""
    walls = wall_pieces(spec.shell) if isinstance(spec.shell, RoomShellSpec) else []
    grid = _grid(spec, others, walls, clearance)
    start, end = _nearest_free(grid, a.box), _nearest_free(grid, b.box)
    if start is None or end is None:
        return False, f"no free cell next to {a.id if start is None else b.id}"
    seen = bytearray(grid.nx * grid.nz)
    seen[start] = 1
    queue = deque([start])
    while queue:
        k = queue.popleft()
        if k == end:
            return True, f"a route of free cells joins {a.id} and {b.id}"
        i, j = k % grid.nx, k // grid.nx
        for di, dj in _STEPS:
            ni, nj = i + di, j + dj
            if not (0 <= ni < grid.nx and 0 <= nj < grid.nz):
                continue
            n = nj * grid.nx + ni
            if seen[n] or grid.blocked[n]:
                continue
            if di and dj and (grid.blocked[j * grid.nx + ni] or grid.blocked[nj * grid.nx + i]):
                continue  # no corner cutting
            if not _step_ok(grid, k, n, clearance):
                continue
            seen[n] = 1
            queue.append(n)
    return False, f"no route keeping {clearance:.2f} m joins {a.id} and {b.id}"


# --- the relations --------------------------------------------------------------------------------
def _evaluate(
    k: int,
    rel: Relation,
    bodies: dict[str, Body],
    spec: SceneSpec,
    support_tol_m: float,
) -> RelationVerdict:
    names = (rel.a, rel.b) + ((rel.c,) if rel.c is not None else ())

    def verdict(
        passed: bool, value: float | None, limit: float | None, why: str
    ) -> RelationVerdict:
        return RelationVerdict(k, rel.kind, names, passed, value, limit, why)

    for name, ref, kinds in zip("abc", names, RELATION_SUBJECTS[rel.kind], strict=False):
        body = bodies.get(ref)
        if body is None:
            return verdict(
                False,
                None,
                None,
                f"{name} = {ref}: no object, robot or shell feature at t = 0 (unsupported subject)",
            )
        if _COLLECTION_OF_KIND[body.kind] not in kinds:
            return verdict(
                False,
                None,
                None,
                f"{name} = {ref}: a {body.kind} cannot be {name} of {rel.kind!r} (unsupported subject)",
            )
    a, b = bodies[rel.a], bodies[rel.b]
    if rel.kind == "on":
        gap = abs(a.bottom - b.top_at(a.centre))
        if not _inside(a.centre, b.box):
            return verdict(False, gap, support_tol_m, f"{a.id}'s centre is not over {b.id}")
        return verdict(
            gap <= support_tol_m + EPS,
            gap,
            support_tol_m,
            f"{a.id} rests {gap:.3f} m from {b.id}'s top",
        )
    if rel.kind == "near":
        limit = float(rel.params.max_distance_m or 0.0)
        d = footprint_distance(a.box, b.box)
        return verdict(d <= limit + EPS, d, limit, f"{a.id} is {d:.3f} m from {b.id}")
    if rel.kind == "facing":
        limit = float(rel.params.max_angle_deg or 0.0)
        dx, dz = b.box.cx - a.box.cx, b.box.cz - a.box.cz
        if math.hypot(dx, dz) < 1e-6:
            return verdict(
                False, None, limit, f"{a.id} and {b.id} share a centre: no direction to face"
            )
        fx, fz = heading(a.box.yaw_deg)
        angle = abs(math.degrees(math.atan2(fx * dz - fz * dx, fx * dx + fz * dz)))
        return verdict(
            angle <= limit + EPS, angle, limit, f"{a.id} faces {angle:.1f} degrees off {b.id}"
        )
    if rel.kind == "between":
        c = bodies[str(rel.c)]
        p, q = b.centre, c.centre
        dx, dz = q[0] - p[0], q[1] - p[1]
        length2 = dx * dx + dz * dz
        if length2 < 1e-12:
            return verdict(
                False, None, 0.0, f"{b.id} and {c.id} share a centre: no segment between them"
            )
        s = ((a.box.cx - p[0]) * dx + (a.box.cz - p[1]) * dz) / length2
        d = segment_obb_distance(p, q, a.box)
        ok = d <= EPS and EPS < s < 1.0 - EPS
        return verdict(
            ok, d, 0.0, f"{a.id} is {d:.3f} m off the segment {b.id}-{c.id} (along it at {s:.2f})"
        )
    limit = float(rel.params.min_clearance_m or 0.0)  # clear_path
    others = [
        body.box
        for body in bodies.values()
        if body.kind == "object" and body.id not in (a.id, b.id)
    ]
    ok, why = route_exists(spec, a, b, others, limit)
    return verdict(ok, None, limit, why)


def evaluate_relations(
    goal: GoalSpec,
    spec: SceneSpec,
    trace: EpisodeTrace,
    catalogue: Catalogue,
    *,
    support_tol_m: float,
) -> list[RelationVerdict]:
    """Every GoalSpec relation's verdict on the built scene at t = 0, in the GoalSpec's order."""
    bodies = bodies_at_t0(spec, trace, catalogue)
    return [_evaluate(k, rel, bodies, spec, support_tol_m) for k, rel in enumerate(goal.relations)]
