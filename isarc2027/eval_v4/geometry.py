"""Geometry on the evidence: collider poses, penetration depth, polygon tests, support surfaces.

Conventions: metres; Unity axes (x right, y up, z forward); a quaternion is (x, y, z, w) and acts as the
usual rotation v' = q v q*; a rotation matrix `R` has the collider's local axes as its columns. A polygon
is an (n, 2) array of (x, z) vertices, the horizontal plane seen from above.

* `world_colliders` poses every collider of the manifest's bodies at one telemetry frame: the part's
  telemetry pose composed with the collider's `offset` and relative `rotation` from the manifest.
* `penetration(a, b)` is the penetration depth of two colliders: boxes by the separating axis test
  (15 axes, oriented boxes), spheres and capsules analytically, a sphere or capsule against a box by the
  separating axis test on the box grown by the radius (face normals, segment-direction cross products and
  the nearest-feature direction), so a capsule skewered through a wall is freed by the cheapest slide.
  A WheelCollider is a sphere stand-in and a MeshCollider is its bounding box, both flagged `approx`.
  A MeshCollider row has no size in the build manifest (only the four Jackal wheels are meshes), so its
  shape must be passed in (`mesh_extents`, from the robot card: a bounding-box size, or a cylinder
  {shape, radius, width, axis, sides}, see `sheets.card_mesh_shapes`); without it the collider is
  `unsized` and a pair with it is reported with status "unsized", never as "no overlap". A cylinder is the
  prism of `sides` sides inscribed in it; its penetration with any collider is the separating axis test of
  two convex polyhedra (a sphere or capsule partner is replaced by its oriented bounding box: approx).
* `polygon_relation` and friends measure the horizontal clearance between a collider's footprint and a
  polygon's edges; `find_supports` looks for the surface under a collider among `ground_surfaces` (the
  floor slabs, holes for pits and lakes simply absent) and `top_surfaces` (top faces of boxes). It puts the
  surfaces at or below the collider's lowest point first, nearest first, and never offers the subject's
  own top face.

* `collider_tracks` poses the colliders of some parts at EVERY telemetry frame as arrays (centre, rotation, bounding
  box) for the execution layer, which follows a few bodies through a whole episode; `ColliderTrack.at(k)` is the
  `Collider` of frame k and agrees with `part_collider` on that frame's pose.
* `separation(a, b)` is the gap between two sized colliders (0 when they touch or overlap).
* `bridge_decks`, `on_deck` and `footprint_within_polygon` answer "is this point or collider inside the horizontal
  projection of a built bridge deck and above its top" (used by WATER_ENTRY and by the edge rule E2's bridge exemption,
  Lane G WP5-safety-DEVIATIONS D1). A deck is usable when the builder gave it a collider; the safety policy's width
  and slope limits are the caller's to pass.

The 1e-9 style constants below are numerical guards for degenerate geometry, not check thresholds.
"""

import math
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from eval_v4.evidence import Body, BuildManifest, GroundPiece, Part, Telemetry

BOX, SPHERE, CAPSULE, CYLINDER, UNSIZED = "box", "sphere", "capsule", "cylinder", "unsized"
_EPS = 1e-9  # degenerate axis / zero length guard
_GOLDEN_STEPS = 80  # golden-section steps; the bracket shrinks by 0.618 each, far below 1e-12 m


# ---- rotations -----------------------------------------------------------------------------------

def quat_to_matrix(q: Sequence[float]) -> np.ndarray:
    """Rotation matrix of a quaternion (x, y, z, w); the quaternion is normalised first."""
    x, y, z, w = np.asarray(q, dtype=float) / np.linalg.norm(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def yaw_matrix(degrees: float) -> np.ndarray:
    """Rotation about +y by `degrees` (the Unity yaw sense: +z turns towards +x)."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


# ---- colliders -----------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Collider:
    """One collider in world coordinates. `shape` is box, sphere, capsule, cylinder or unsized. A cylinder (a convex
    mesh whose size a robot card gives, the Jackal's wheels) is the prism of `sides` sides inscribed in the cylinder of
    `radius` around local axis `axis`, `half_segment` = half its width; its bounding box is the true cylinder's."""

    body_id: str
    part_id: str
    collider_index: int
    shape: str
    center: np.ndarray  # (3,)
    rotation: np.ndarray  # (3, 3), columns = the collider's local x, y, z axes in the world
    half_extents: np.ndarray | None = None  # box
    radius: float | None = None  # sphere, capsule
    half_segment: float | None = None  # capsule: half the straight part (height / 2 - radius, at least 0)
    axis: int | None = None  # capsule, cylinder: local axis (0, 1, 2) it lies along
    sides: int | None = None  # cylinder: sides of the prism that models it
    approx: bool = False
    note: str | None = None
    ground: bool = False  # a floor slab of the shell

    @property
    def sized(self) -> bool:
        return self.shape != UNSIZED

    def segment(self) -> tuple[np.ndarray, np.ndarray]:
        """End points of the core segment of a sphere (both the centre) or capsule."""
        if self.shape == SPHERE:
            return self.center, self.center
        if self.shape != CAPSULE:
            raise ValueError(f"a {self.shape} collider has no core segment")
        direction = self.rotation[:, self.axis] * self.half_segment
        return self.center - direction, self.center + direction

    def prism_vertices(self) -> np.ndarray:
        """The 2 * sides vertices of a cylinder's prism, shape (2 n, 3): first rim, then the other."""
        if self.shape != CYLINDER:
            raise ValueError(f"a {self.shape} collider has no prism")
        return _prism_vertices(self.center, self.rotation, self.axis, self.radius, self.half_segment, self.sides)

    def corners(self) -> np.ndarray:
        """The 8 corners of a box, shape (8, 3)."""
        if self.shape != BOX:
            raise ValueError(f"a {self.shape} collider has no corners")
        signs = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], dtype=float)
        return self.center + (signs * self.half_extents) @ self.rotation.T

    def aabb(self) -> tuple[np.ndarray, np.ndarray]:
        """Axis-aligned bounding box (min, max) of the shape."""
        if self.shape == BOX:
            reach = np.abs(self.rotation) @ self.half_extents
        elif self.shape in (SPHERE, CAPSULE):
            a, b = self.segment()
            lo, hi = np.minimum(a, b) - self.radius, np.maximum(a, b) + self.radius
            return lo, hi
        elif self.shape == CYLINDER:
            reach = _cylinder_reach(self.rotation[:, self.axis], self.radius, self.half_segment)
        else:
            raise ValueError("an unsized collider has no bounding box")
        return self.center - reach, self.center + reach

    @property
    def min_y(self) -> float:
        return float(self.aabb()[0][1])

    @property
    def max_y(self) -> float:
        return float(self.aabb()[1][1])


def box_collider(center, half_extents, rotation=None, *, body_id="", part_id="", collider_index=0,
                 approx=False, note=None, ground=False) -> Collider:
    return Collider(body_id, part_id, collider_index, BOX, np.asarray(center, float),
                    np.eye(3) if rotation is None else np.asarray(rotation, float),
                    half_extents=np.asarray(half_extents, float), approx=approx, note=note, ground=ground)


def sphere_collider(center, radius, *, body_id="", part_id="", collider_index=0, approx=False,
                    note=None) -> Collider:
    return Collider(body_id, part_id, collider_index, SPHERE, np.asarray(center, float), np.eye(3),
                    radius=float(radius), approx=approx, note=note)


def capsule_collider(center, radius, height, axis=1, rotation=None, *, body_id="", part_id="",
                     collider_index=0) -> Collider:
    """A capsule of total length `height` (end caps included) lying along local axis `axis`."""
    return Collider(body_id, part_id, collider_index, CAPSULE, np.asarray(center, float),
                    np.eye(3) if rotation is None else np.asarray(rotation, float), radius=float(radius),
                    half_segment=max(0.0, height / 2 - radius), axis=axis)


def cylinder_collider(center, radius, width, axis=1, rotation=None, *, sides: int, body_id="", part_id="",
                      collider_index=0, note=None) -> Collider:
    """A cylinder (modelled as its inscribed prism of `sides` sides) of `width` along local axis `axis`."""
    return Collider(body_id, part_id, collider_index, CYLINDER, np.asarray(center, float),
                    np.eye(3) if rotation is None else np.asarray(rotation, float), radius=float(radius),
                    half_segment=float(width) / 2, axis=int(axis), sides=int(sides), note=note)


def _cylinder_reach(axis_dirs: np.ndarray, radius: float, half: float) -> np.ndarray:
    """Half extent along each world axis of a cylinder whose axle has the unit direction(s) `axis_dirs` (..., 3)."""
    a = np.abs(np.asarray(axis_dirs, float))
    return half * a + radius * np.sqrt(np.clip(1.0 - a * a, 0.0, 1.0))


def _prism_vertices(center, rotation, axis: int, radius: float, half: float, sides: int) -> np.ndarray:
    """Vertices (..., 2 n, 3) of the prism inscribed in a cylinder; `center` (..., 3), `rotation` (..., 3, 3)."""
    others = [i for i in range(3) if i != axis]
    theta = 2.0 * math.pi * np.arange(sides) / sides
    rotation = np.asarray(rotation, float)
    a = rotation[..., :, axis]
    u, v = rotation[..., :, others[0]], rotation[..., :, others[1]]
    ring = (np.cos(theta)[:, None] * u[..., None, :] + np.sin(theta)[:, None] * v[..., None, :]) * radius
    centre = np.asarray(center, float)[..., None, :]
    return np.concatenate([centre - half * a[..., None, :] + ring, centre + half * a[..., None, :] + ring], axis=-2)


def prism_edges(sides: int) -> tuple[tuple[int, int], ...]:
    """Vertex index pairs of the prism's edges: both rims and the n generators."""
    rim = [(k, (k + 1) % sides) for k in range(sides)]
    return tuple(rim + [(a + sides, b + sides) for a, b in rim] + [(k, k + sides) for k in range(sides)])


def mesh_shape(extents: Mapping | None, part: Part):
    """What `mesh_extents` says of a MeshCollider part: a full box size, or a mapping {shape: cylinder, radius, width,
    axis, sides}; None when nothing is known."""
    return _mesh_size(extents, part)


def part_collider(part: Part, position, quaternion, *, mesh_extents: Mapping | None = None) -> Collider:
    """The world collider of a manifest part, given the pose of the part's transform (telemetry)."""
    r_part = quat_to_matrix(quaternion)
    center = np.asarray(position, float) + r_part @ np.asarray(part.offset, float)
    rotation = r_part @ quat_to_matrix(part.rotation)
    ident = dict(body_id=part.body_id, part_id=part.part_id, collider_index=part.collider_index)
    ctype = part.collider_type
    if ctype == "BoxCollider":
        return box_collider(center, np.asarray(part.size) / 2, rotation, **ident)
    if ctype == "SphereCollider":
        return sphere_collider(center, part.radius, **ident)
    if ctype == "WheelCollider":
        return sphere_collider(center, part.radius, approx=True, note="WheelCollider modelled as a sphere", **ident)
    if ctype == "CapsuleCollider":
        return capsule_collider(center, part.radius, part.height, part.axis, rotation, **ident)
    size = _mesh_size(mesh_extents, part) if ctype == "MeshCollider" else None
    if isinstance(size, Mapping) and size.get("shape") == CYLINDER:
        return cylinder_collider(center, size["radius"], size["width"], size["axis"], rotation, sides=size["sides"],
                                 note=size.get("source") or "MeshCollider cylinder (robot card)", **ident)
    if size is not None:
        return box_collider(center, np.asarray(size, float) / 2, rotation, approx=True,
                            note="MeshCollider bounding box", **ident)
    why = "MeshCollider without a bounding box" if ctype == "MeshCollider" else f"unknown collider type {ctype}"
    return Collider(shape=UNSIZED, center=center, rotation=rotation, approx=True, note=why, **ident)


def _mesh_size(extents: Mapping | None, part: Part):
    if not extents:
        return None
    for key in ((part.body_id, part.part_id, part.collider_index), (part.body_id, part.part_id)):
        if key in extents:
            return extents[key]
    return None


@dataclass(frozen=True)
class SkippedPart:
    body_id: str
    part_id: str
    collider_index: int
    reason: str


@dataclass(frozen=True, eq=False)
class ColliderSet:
    colliders: tuple[Collider, ...]
    skipped: tuple[SkippedPart, ...]

    def of_body(self, body_id: str) -> list[Collider]:
        return [c for c in self.colliders if c.body_id == body_id]

    @property
    def unsized(self) -> list[Collider]:
        """Colliders whose size is unknown; `candidate_pairs` leaves them out, so a check must report them."""
        return [c for c in self.colliders if not c.sized]


def ground_piece_collider(piece: GroundPiece, index: int, body_id: str = "ground") -> Collider:
    return box_collider(piece.centre, np.asarray(piece.size) / 2, body_id=body_id, part_id="pad",
                        collider_index=index, note=f"ground piece {index}", ground=True)


def world_colliders(source: BuildManifest | Iterable[Body], telemetry: Telemetry, index: int, *,
                    mesh_extents: Mapping | None = None) -> ColliderSet:
    """Every collider of the bodies at telemetry row `index`.

    `source` is a manifest (its `bodies`) or any bodies, e.g. `manifest.control_bodies` with the
    telemetry of the control episode. A body that has `ground_pieces` is posed from them (all slabs,
    static) instead of from its single `pad` part, which is only the first slab. A part the telemetry
    cannot pose (no row for it, or a marker-less collider on a child transform) is listed in `skipped`.
    `mesh_extents` maps (body_id, part_id) or (body_id, part_id, collider_index) to the full size of a
    MeshCollider's bounding box."""
    bodies = source.bodies if isinstance(source, BuildManifest) else source
    colliders, skipped = [], []
    for body in bodies:
        if body.ground_pieces:
            colliders += [ground_piece_collider(p, i, body.id) for i, p in enumerate(body.ground_pieces)]
            continue
        for part in body.parts:
            key = part.telemetry_key
            if key is None:
                skipped.append(SkippedPart(body.id, part.part_id, part.collider_index,
                                           "collider on a child transform without a part marker has no telemetry"))
            elif not telemetry.has(*key):
                skipped.append(SkippedPart(body.id, part.part_id, part.collider_index, f"no telemetry row for {key}"))
            else:
                position, quaternion = telemetry.pose(index, *key)
                colliders.append(part_collider(part, position, quaternion, mesh_extents=mesh_extents))
    return ColliderSet(tuple(colliders), tuple(skipped))


def candidate_pairs(colliders: Sequence[Collider], *, margin: float = 0.0) -> Iterator[tuple[int, int]]:
    """Index pairs (i < j) of sized colliders of different bodies whose bounding boxes come within `margin`.
    Unsized colliders are not paired (see `ColliderSet.unsized`)."""
    sized = [i for i, c in enumerate(colliders) if c.sized]
    if len(sized) < 2:
        return
    boxes = [colliders[i].aabb() for i in sized]
    lo, hi = np.array([b[0] for b in boxes]), np.array([b[1] for b in boxes])
    for a in range(len(sized)):
        near = np.all((lo[a] <= hi[a + 1:] + margin) & (lo[a + 1:] <= hi[a] + margin), axis=1)
        for offset in np.nonzero(near)[0]:
            i, j = sized[a], sized[a + 1 + offset]
            if colliders[i].body_id != colliders[j].body_id:
                yield i, j


# ---- penetration ---------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Penetration:
    status: str  # "ok" or "unsized" (a collider has no known size: the pair cannot be judged)
    depth: float | None  # metres of overlap along the cheapest way out; 0.0 if the shapes do not overlap
    normal: np.ndarray | None  # unit vector, the direction to push `a` out of `b`; None if no overlap
    method: str
    approx: bool

    @property
    def overlapping(self) -> bool:
        return self.depth is not None and self.depth > 0.0


def penetration(a: Collider, b: Collider) -> Penetration:
    """Penetration depth of two colliders (see the module docstring for the methods)."""
    approx = a.approx or b.approx
    if not (a.sized and b.sized):
        return Penetration("unsized", None, None, "unsized", True)
    if CYLINDER in (a.shape, b.shape):
        pa, pb = _polyhedron(a), _polyhedron(b)
        depth, normal = _polyhedra_sat(pa, pb, b.center - a.center)
        swept = any(c.shape in (SPHERE, CAPSULE) for c in (a, b))
        return Penetration("ok", depth, normal, "sat_prism" + ("_obb" if swept else ""), approx or swept)
    if a.shape == BOX and b.shape == BOX:
        depth, normal = _obb_obb(a, b)
        method = "sat_obb"
    elif a.shape != BOX and b.shape != BOX:
        depth, normal = _swept_swept(a, b)
        method = "sphere_capsule"
    elif a.shape == BOX:
        depth, normal = _swept_box(b, a)
        normal = None if normal is None else -normal
        method = "capsule_box"
    else:
        depth, normal = _swept_box(a, b)
        method = "capsule_box"
    return Penetration("ok", depth, normal, method, approx)


def _obb_obb(a: Collider, b: Collider) -> tuple[float, np.ndarray | None]:
    ra, rb = a.rotation, b.rotation
    t = b.center - a.center
    axes = [ra[:, i] for i in range(3)] + [rb[:, i] for i in range(3)]
    axes += [np.cross(ra[:, i], rb[:, j]) for i in range(3) for j in range(3)]
    best, best_axis, best_sign = math.inf, None, 1.0
    for axis in axes:
        norm = float(np.linalg.norm(axis))
        if norm < _EPS:  # parallel edges: the face axes already cover this direction
            continue
        axis = axis / norm
        reach = float(np.abs(ra.T @ axis) @ a.half_extents + np.abs(rb.T @ axis) @ b.half_extents)
        distance = float(t @ axis)
        overlap = reach - abs(distance)
        if overlap <= 0.0:
            return 0.0, None
        if overlap < best:
            best, best_axis, best_sign = overlap, axis, -1.0 if distance > 0 else 1.0
    return best, best_sign * best_axis


def _polyhedron(c: Collider) -> tuple[np.ndarray, list[np.ndarray], list[np.ndarray]]:
    """(vertices, face normals, edge directions) of a convex collider for the separating axis test: a cylinder's prism,
    a box, or a sphere / capsule replaced by its oriented bounding box (flagged approximate by the caller)."""
    if c.shape == CYLINDER:
        verts = c.prism_vertices()
        n = c.sides
        axle = c.rotation[:, c.axis]
        rim = verts[:n]
        mids = (rim + np.roll(rim, -1, axis=0)) / 2 - (c.center - c.half_segment * axle)
        normals = [axle] + [m / np.linalg.norm(m) for m in mids]
        tangents = np.roll(rim, -1, axis=0) - rim
        edges = [axle] + [t / np.linalg.norm(t) for t in tangents]
        return verts, normals, edges
    if c.shape == BOX:
        return c.corners(), [c.rotation[:, i] for i in range(3)], [c.rotation[:, i] for i in range(3)]
    lo_hi = np.array([c.radius] * 3, float)
    rotation = c.rotation
    if c.shape == CAPSULE:
        lo_hi[c.axis] += c.half_segment
    signs = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], dtype=float)
    verts = c.center + (signs * lo_hi) @ rotation.T
    return verts, [rotation[:, i] for i in range(3)], [rotation[:, i] for i in range(3)]


def _polyhedra_sat(pa, pb, t: np.ndarray) -> tuple[float, np.ndarray | None]:
    """Penetration depth of two convex polyhedra by the separating axis test (face normals of both, cross products of
    their edge directions), and the unit direction to push the first out of the second."""
    va, na, ea = pa
    vb, nb, eb = pb
    axes = list(na) + list(nb) + [np.cross(x, y) for x in ea for y in eb]
    best, best_axis = math.inf, None
    for axis in axes:
        norm = float(np.linalg.norm(axis))
        if norm < _EPS:
            continue
        axis = axis / norm
        a, b = va @ axis, vb @ axis
        overlap = min(a.max() - b.min(), b.max() - a.min())
        if overlap <= 0.0:
            return 0.0, None
        if overlap < best:
            best, best_axis = float(overlap), axis
    return best, (-best_axis if float(t @ best_axis) > 0 else best_axis)


def _closest_segment_points(p1, q1, p2, q2) -> tuple[np.ndarray, np.ndarray]:
    """Closest points of segments p1-q1 and p2-q2 (Ericson, Real-Time Collision Detection 5.1.9)."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1 @ d1, d2 @ d2, d2 @ r
    if a <= _EPS and e <= _EPS:
        return p1, p2
    if a <= _EPS:
        s, t = 0.0, float(np.clip(f / e, 0.0, 1.0))
    else:
        c = d1 @ r
        if e <= _EPS:
            s, t = float(np.clip(-c / a, 0.0, 1.0)), 0.0
        else:
            b = d1 @ d2
            denom = a * e - b * b
            s = float(np.clip((b * f - c * e) / denom, 0.0, 1.0)) if denom > _EPS else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t, s = 0.0, float(np.clip(-c / a, 0.0, 1.0))
            elif t > 1.0:
                t, s = 1.0, float(np.clip((b - c) / a, 0.0, 1.0))
    return p1 + d1 * s, p2 + d2 * t


def _swept_swept(a: Collider, b: Collider) -> tuple[float, np.ndarray | None]:
    pa, pb = _closest_segment_points(*a.segment(), *b.segment())
    gap = pa - pb
    distance = float(np.linalg.norm(gap))
    depth = a.radius + b.radius - distance
    if depth <= 0.0:
        return 0.0, None
    if distance > _EPS:
        return depth, gap / distance
    # the core segments touch or cross: push along their common perpendicular
    da, db = a.segment()[1] - a.segment()[0], b.segment()[1] - b.segment()[0]
    return depth, _unit_perpendicular(da, db)


def _unit_perpendicular(da: np.ndarray, db: np.ndarray) -> np.ndarray:
    """Unit vector perpendicular to both directions; any perpendicular of one of them if they are parallel."""
    for vector in (np.cross(da, db), np.cross(da, (1.0, 0.0, 0.0)), np.cross(da, (0.0, 1.0, 0.0)),
                   np.cross(db, (1.0, 0.0, 0.0)), np.cross(db, (0.0, 1.0, 0.0))):
        norm = float(np.linalg.norm(vector))
        if norm > _EPS:
            return vector / norm
    return np.array([0.0, 1.0, 0.0])  # two points on top of each other


def _box_signed_distance(box: Collider, points: np.ndarray) -> np.ndarray:
    """Signed distance of points (n, 3) to a box: positive outside, minus the depth to the nearest face inside."""
    q = np.abs((points - box.center) @ box.rotation) - box.half_extents
    return np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(q.max(axis=1), 0.0)


def _deepest_core_point(swept: Collider, box: Collider) -> tuple[np.ndarray, float]:
    """The point of the core segment nearest to the box (deepest inside it) and its signed distance to the box.

    The signed distance to a box is convex, so a golden-section search along the segment finds it."""
    p0, p1 = swept.segment()
    if np.allclose(p0, p1):
        s_best = 0.0
    else:
        lo, hi, ratio = 0.0, 1.0, (math.sqrt(5.0) - 1.0) / 2.0
        at = lambda s: float(_box_signed_distance(box, np.array([p0 + s * (p1 - p0)]))[0])  # noqa: E731
        x1, x2 = hi - ratio * (hi - lo), lo + ratio * (hi - lo)
        f1, f2 = at(x1), at(x2)
        for _ in range(_GOLDEN_STEPS):
            if f1 <= f2:
                hi, x2, f2 = x2, x1, f1
                x1 = hi - ratio * (hi - lo)
                f1 = at(x1)
            else:
                lo, x1, f1 = x1, x2, f2
                x2 = lo + ratio * (hi - lo)
                f2 = at(x2)
        s_best = (lo + hi) / 2
        ends = [at(0.0), at(1.0)]
        if min(ends) < at(s_best):
            s_best = float(np.argmin(ends))
    point = p0 + s_best * (p1 - p0)
    return point, float(_box_signed_distance(box, np.array([point]))[0])


def _swept_box(swept: Collider, box: Collider) -> tuple[float, np.ndarray | None]:
    """Penetration depth of a sphere / capsule in a box, and the unit direction to push it out of the box.

    Separating axis test on the box grown by the radius. A capsule is the segment (centre m, direction d)
    plus the radius r; along a unit axis L the two shapes overlap by
        box reach + r + |d . L| / 2 - |(m - centre) . L|
    and the depth is the smallest overlap over the axes: the box's 3 face normals, the 3 cross products of
    d with the box axes (skipped when d is parallel to one), and, when the core segment lies outside the box,
    the direction from the box's nearest point to the segment's. Any axis with no overlap means no contact."""
    p0, p1 = swept.segment()
    mid, direction = (p0 + p1) / 2, p1 - p0
    offset = mid - box.center
    axes = [box.rotation[:, i] for i in range(3)]
    for i in range(3):
        cross = np.cross(direction, box.rotation[:, i])
        norm = float(np.linalg.norm(cross))
        if norm > _EPS:
            axes.append(cross / norm)
    point, signed = _deepest_core_point(swept, box)
    if signed > _EPS:  # the core is outside the box: the nearest-feature direction may be the cheapest way out
        local = (point - box.center) @ box.rotation
        nearest = local - np.clip(local, -box.half_extents, box.half_extents)
        axes.append(box.rotation @ (nearest / np.linalg.norm(nearest)))
    best, best_axis = math.inf, None
    for axis in axes:
        overlap = (float(np.abs(box.rotation.T @ axis) @ box.half_extents) + swept.radius
                   + abs(float(direction @ axis)) / 2 - abs(float(offset @ axis)))
        if overlap <= 0.0:
            return 0.0, None
        if overlap < best:
            best, best_axis = overlap, axis
    return best, (best_axis if float(offset @ best_axis) >= 0.0 else -best_axis)


# ---- 2D polygon tools ---------------------------------------------------------------------------

def _as_polygon(polygon) -> np.ndarray:
    poly = np.asarray(polygon, dtype=float)
    if poly.ndim != 2 or poly.shape[1] != 2 or len(poly) < 3:
        raise ValueError("a polygon is an (n, 2) array with n >= 3 vertices")
    return poly


def point_in_polygon(point, polygon, *, tol: float = 0.0) -> bool:
    """Even-odd test of an (x, z) point; a point within `tol` of an edge counts as inside."""
    poly = _as_polygon(polygon)
    p = np.asarray(point, float)
    ends = np.roll(poly, -1, axis=0)
    if min(_point_segment_distance(p, a, b) for a, b in zip(poly, ends)) <= tol:
        return True
    inside = False
    for (x1, z1), (x2, z2) in zip(poly, ends):
        if (z1 > p[1]) != (z2 > p[1]) and p[0] < x1 + (p[1] - z1) * (x2 - x1) / (z2 - z1):
            inside = not inside
    return inside


def _point_segment_distance(p, a, b) -> float:
    ab = b - a
    length2 = float(ab @ ab)
    t = 0.0 if length2 <= _EPS * _EPS else float(np.clip((p - a) @ ab / length2, 0.0, 1.0))
    return float(np.linalg.norm(p - (a + t * ab)))


def _cross2(a, b) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def _segments_cross(p1, p2, q1, q2) -> bool:
    d1, d2 = _cross2(p2 - p1, q1 - p1), _cross2(p2 - p1, q2 - p1)
    d3, d4 = _cross2(q2 - q1, p1 - q1), _cross2(q2 - q1, p2 - q1)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _segment_segment_distance(p1, p2, q1, q2) -> float:
    if _segments_cross(p1, p2, q1, q2):
        return 0.0
    return min(_point_segment_distance(p1, q1, q2), _point_segment_distance(p2, q1, q2),
               _point_segment_distance(q1, p1, p2), _point_segment_distance(q2, p1, p2))


def convex_hull(points) -> np.ndarray:
    """Convex hull of 2D points, counter-clockwise, without repeated end point (monotone chain)."""
    pts = sorted({(round(float(x), 12), round(float(y), 12)) for x, y in points})
    if len(pts) <= 2:
        return np.array(pts, dtype=float)

    def build(sequence):
        chain = []
        for p in sequence:
            while len(chain) >= 2 and _cross2(np.subtract(chain[-1], chain[-2]), np.subtract(p, chain[-2])) <= 0:
                chain.pop()
            chain.append(p)
        return chain

    lower, upper = build(pts), build(pts[::-1])
    return np.array(lower[:-1] + upper[:-1], dtype=float)


@dataclass(frozen=True, eq=False)
class Footprint:
    """A collider seen from above: all points within `radius` of the `core` (1 point, 2 for a segment, or
    the vertices of a convex polygon, counter-clockwise)."""

    core: np.ndarray  # (k, 2)
    radius: float


def footprint(collider: Collider) -> Footprint:
    """The horizontal footprint (projection on the x-z plane) of a sized collider."""
    if collider.shape == BOX:
        return Footprint(convex_hull(collider.corners()[:, [0, 2]]), 0.0)
    if collider.shape == CYLINDER:
        return Footprint(convex_hull(collider.prism_vertices()[:, [0, 2]]), 0.0)
    if collider.shape in (SPHERE, CAPSULE):
        a, b = collider.segment()
        core = np.array([a[[0, 2]], b[[0, 2]]])
        if np.linalg.norm(core[0] - core[1]) < _EPS:
            core = core[:1]
        return Footprint(core, collider.radius)
    raise ValueError("an unsized collider has no footprint")


def _core_edge_distance(core: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """Distance from a core (point, segment or convex polygon) to the segment a-b; 0 if they meet."""
    if len(core) == 1:
        return _point_segment_distance(core[0], a, b)
    ends = np.roll(core, -1, axis=0) if len(core) > 2 else core[1:]
    starts = core if len(core) > 2 else core[:1]
    best = min(_segment_segment_distance(s, e, a, b) for s, e in zip(starts, ends))
    if len(core) > 2 and (_point_in_convex(core, a) or _point_in_convex(core, b)):
        return 0.0
    return best


def _point_in_convex(poly: np.ndarray, p, strict: bool = False) -> bool:
    """Is p inside the convex polygon (either winding)? `strict` excludes the boundary."""
    ring = np.roll(poly, -1, axis=0)
    area = sum(_cross2(a, b) for a, b in zip(poly, ring))
    sign = 1.0 if area >= 0 else -1.0
    signs = [sign * _cross2(b - a, p - a) for a, b in zip(poly, ring)]
    return all(s > 0 for s in signs) if strict else all(s >= -_EPS for s in signs)


@dataclass(frozen=True)
class PolygonRelation:
    """How a collider's footprint sits relative to a polygon's boundary."""

    edge_distance: float  # >= 0, horizontal gap from the collider's surface to the nearest edge; 0 if it touches one
    edge_index: int  # the nearest edge, from vertex i to i + 1
    touches_edge: bool  # the footprint meets the boundary (edge_distance == 0)
    inside: bool  # the whole footprint is within the polygon, not touching the boundary
    signed_distance: float  # edge_distance if inside, -edge_distance if outside, 0 on the boundary


def polygon_relation(collider: Collider, polygon) -> PolygonRelation:
    poly = _as_polygon(polygon)
    fp = footprint(collider)
    ends = np.roll(poly, -1, axis=0)
    gaps = [_core_edge_distance(fp.core, a, b) - fp.radius for a, b in zip(poly, ends)]
    nearest = int(np.argmin(gaps))
    edge_distance = max(gaps[nearest], 0.0)
    touches = gaps[nearest] <= 0.0
    inside = (not touches) and all(point_in_polygon(p, poly) for p in fp.core)
    signed = 0.0 if touches else (edge_distance if inside else -edge_distance)
    return PolygonRelation(edge_distance, nearest, touches, inside, signed)


def distance_to_polygon_edges(collider: Collider, polygon) -> float:
    """Minimum horizontal distance from the collider's surface to the polygon's edges (0 if it touches one)."""
    return polygon_relation(collider, polygon).edge_distance


def collider_in_polygon(collider: Collider, polygon) -> bool:
    """The collider's whole footprint lies inside the polygon, clear of its edges."""
    return polygon_relation(collider, polygon).inside


box_in_polygon = collider_in_polygon


# ---- support surfaces ---------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class SupportSurface:
    """A planar convex patch a body can rest on: its outline seen from above and the plane it lies in."""

    kind: str  # "ground_piece" or "box_top"
    source: str  # which slab / collider
    polygon: np.ndarray  # (k, 2) convex outline, counter-clockwise
    normal: np.ndarray  # (3,) unit, y > 0
    point: np.ndarray  # (3,) a point of the plane
    tilt_deg: float  # angle between the normal and +y
    body_id: str = ""  # the body whose collider this face belongs to; "" for a floor slab

    def height_at(self, x: float, z: float) -> float:
        """Height y of the plane above (x, z)."""
        return float(self.point[1] - (self.normal[0] * (x - self.point[0])
                                      + self.normal[2] * (z - self.point[2])) / self.normal[1])


def ground_surfaces(pieces: Iterable[GroundPiece] | BuildManifest) -> list[SupportSurface]:
    """The top face of every floor slab. A pit or lake is a hole between slabs: nothing here is under it."""
    pieces = pieces.ground_pieces if isinstance(pieces, BuildManifest) else pieces
    out = []
    for i, piece in enumerate(pieces):
        (cx, cy, cz), (sx, sy, sz) = piece.centre, piece.size
        polygon = np.array([[cx - sx / 2, cz - sz / 2], [cx + sx / 2, cz - sz / 2],
                            [cx + sx / 2, cz + sz / 2], [cx - sx / 2, cz + sz / 2]])
        out.append(SupportSurface("ground_piece", f"ground_piece:{i}", polygon, np.array([0.0, 1.0, 0.0]),
                                  np.array([cx, cy + sy / 2, cz]), 0.0))
    return out


def top_surfaces(colliders: Iterable[Collider], *, exclude_body_ids: Collection[str] = ()) -> list[SupportSurface]:
    """The upward-most face of every box collider (spheres and capsules offer no plane to rest on).
    A tilted box gives a tilted surface; `tilt_deg` says by how much."""
    out = []
    for c in colliders:
        if c.shape != BOX or c.body_id in exclude_body_ids or c.ground:
            continue
        ups = c.rotation[1, :]  # y component of each local axis
        i = int(np.argmax(np.abs(ups)))
        normal = c.rotation[:, i] * (1.0 if ups[i] >= 0 else -1.0)
        centre = c.center + normal * c.half_extents[i]
        others = [k for k in range(3) if k != i]
        corners = [centre + sa * c.rotation[:, others[0]] * c.half_extents[others[0]]
                   + sb * c.rotation[:, others[1]] * c.half_extents[others[1]] for sa in (-1, 1) for sb in (-1, 1)]
        out.append(SupportSurface(
            "box_top", f"{c.body_id}/{c.part_id}#{c.collider_index}", convex_hull(np.array(corners)[:, [0, 2]]),
            normal, centre, math.degrees(math.acos(min(1.0, float(normal[1])))), c.body_id))
    return out


@dataclass(frozen=True, eq=False)
class SupportContact:
    surface: SupportSurface
    gap: float  # metres from the surface up to the collider's lowest point; negative if the collider is below it
    point_inside: bool  # the query point (collider centre by default) lies within the surface's outline
    at_or_below: bool  # the surface is at or below the collider's lowest point: gap >= -tolerance


def find_supports(subject: Collider, surfaces: Iterable[SupportSurface], *, tolerance: float,
                  point_xz: Sequence[float] | None = None,
                  exclude_body_ids: Collection[str] | None = None) -> list[SupportContact]:
    """The surfaces that lie under (or cross) the subject's footprint, the ones it can stand on first.

    `gap` = subject.min_y minus the surface height at `point_xz` (default: the subject's centre, a proxy
    for the centre of mass). The result lists first the surfaces at or below the subject's lowest point
    (`gap >= -tolerance`, `at_or_below` true), nearest first (smallest gap first), then the surfaces that
    cut into or lie above it (a shelf board over a box), nearest first, so `result[0]` is a support only
    if `result[0].at_or_below`. `tolerance` (metres, >= 0) is how far a surface may stand above the lowest
    point and still count as at it; the caller passes it in, there is no default.

    The faces of `exclude_body_ids` are never offered; by default that is the subject's own body (its own
    top face is not a support), pass `()` to exclude nothing. A floor slab (`body_id` "") is never excluded.
    Nothing is returned when no surface is under the footprint, which is how a box over a pit shows up.
    Whether a gap is small enough, and the point inside, is for the check to judge."""
    if not (isinstance(tolerance, (int, float)) and math.isfinite(tolerance) and tolerance >= 0.0):
        raise ValueError(f"tolerance must be a finite number >= 0, got {tolerance!r}")
    excluded = {subject.body_id} if exclude_body_ids is None else set(exclude_body_ids)
    fp = footprint(subject)
    point = np.asarray(subject.center[[0, 2]] if point_xz is None else point_xz, float)
    found = []
    for surface in surfaces:
        if surface.body_id and surface.body_id in excluded:
            continue
        if _footprint_overlaps(fp, surface.polygon):
            gap = subject.min_y - surface.height_at(*point)
            found.append(SupportContact(surface, gap, point_in_polygon(point, surface.polygon),
                                        gap >= -tolerance))
    below = sorted((s for s in found if s.at_or_below), key=lambda s: s.gap)
    above = sorted((s for s in found if not s.at_or_below), key=lambda s: -s.gap)
    return below + above


def point_polygon_margin(point, polygon) -> float:
    """Signed horizontal distance of an (x, z) point to the polygon's boundary: positive inside, negative
    outside, 0 on the boundary."""
    poly = _as_polygon(polygon)
    p = np.asarray(point, float)
    distance = min(_point_segment_distance(p, a, b) for a, b in zip(poly, np.roll(poly, -1, axis=0)))
    return distance if point_in_polygon(p, poly) else -distance


def _footprint_overlaps(fp: Footprint, polygon: np.ndarray) -> bool:
    """The footprint and the convex polygon share area (touching along an edge is not overlap)."""
    if fp.radius == 0.0 and len(fp.core) >= 3:
        return _convex_overlap_depth(fp.core, polygon) > 0.0
    distance = min(_core_edge_distance(fp.core, a, b) for a, b in zip(polygon, np.roll(polygon, -1, axis=0)))
    if any(_point_in_convex(polygon, p, strict=True) for p in fp.core):
        return True
    return distance < fp.radius


def _convex_overlap_depth(a: np.ndarray, b: np.ndarray) -> float:
    """Separating-axis overlap of two convex counter-clockwise polygons; <= 0 when they do not overlap."""
    best = math.inf
    for poly in (a, b):
        for p, q in zip(poly, np.roll(poly, -1, axis=0)):
            edge = q - p
            length = float(np.linalg.norm(edge))
            if length < _EPS:
                continue
            axis = np.array([-edge[1], edge[0]]) / length
            pa, pb = a @ axis, b @ axis
            overlap = min(pa.max(), pb.max()) - max(pa.min(), pb.min())
            if overlap <= 0.0:
                return 0.0
            best = min(best, overlap)
    return best


# ---- colliders over a whole episode ----------------------------------------------------------------

def quats_to_matrices(q) -> np.ndarray:
    """Rotation matrices (..., 3, 3) of quaternions (..., 4) (x, y, z, w), each normalised first; the same
    convention as `quat_to_matrix`."""
    q = np.asarray(q, dtype=float)
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    x, y, z, w = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    r = np.empty(q.shape[:-1] + (3, 3))
    r[..., 0, 0], r[..., 0, 1], r[..., 0, 2] = 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)
    r[..., 1, 0], r[..., 1, 1], r[..., 1, 2] = 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)
    r[..., 2, 0], r[..., 2, 1], r[..., 2, 2] = 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)
    return r


def collider_volume(c: Collider) -> float:
    """Volume of a sized collider (0 for an unsized one): the weight of its centre in `center_of_mass`."""
    if c.shape == BOX:
        return float(8.0 * np.prod(c.half_extents))
    if c.shape in (SPHERE, CAPSULE):
        ball = 4.0 / 3.0 * math.pi * c.radius ** 3
        return ball if c.shape == SPHERE else ball + math.pi * c.radius ** 2 * 2.0 * c.half_segment
    if c.shape == CYLINDER:
        return math.pi * c.radius ** 2 * 2.0 * c.half_segment
    return 0.0


def center_of_mass(colliders: Sequence[Collider]) -> np.ndarray:
    """Centre of mass proxy of a rigid body: the volume-weighted mean of its collider centres (the mean when no
    collider has a size)."""
    weights = np.array([collider_volume(c) for c in colliders])
    centres = np.array([c.center for c in colliders])
    if not weights.sum() > 0.0:
        return centres.mean(axis=0)
    return (centres * weights[:, None]).sum(axis=0) / weights.sum()


@dataclass(frozen=True, eq=False)
class ColliderTrack:
    """One manifest collider at every telemetry frame (axis 0 is the frame row, as in `Telemetry`)."""

    part: Part
    shape: str  # box | sphere | capsule | unsized
    center: np.ndarray  # (F, 3)
    rotation: np.ndarray  # (F, 3, 3), columns = the collider's local axes
    lo: np.ndarray  # (F, 3) corner of the axis-aligned bounding box (the centre itself when unsized)
    hi: np.ndarray  # (F, 3)
    volume: float
    _position: np.ndarray = None  # the part's telemetry position (F, 3), for `at`
    _quaternion: np.ndarray = None  # the part's telemetry rotation (F, 4)
    _mesh_extents: Mapping | None = None

    @property
    def sized(self) -> bool:
        return self.shape != UNSIZED

    @property
    def min_y(self) -> np.ndarray:
        return self.lo[:, 1]

    def at(self, k: int) -> Collider:
        """The collider at frame row k (exactly what `world_colliders` gives for that frame)."""
        return part_collider(self.part, self._position[k], self._quaternion[k], mesh_extents=self._mesh_extents)

    def tilt_deg(self) -> np.ndarray:
        """(F,) angle in degrees between the collider's most upward axis and the vertical, so a box lying on any face
        reads 0; a capsule reads the deviation of its axis from the nearest of vertical and horizontal; a sphere or an
        unsized collider has no orientation and reads 0."""
        if self.shape == BOX:
            return np.degrees(np.arccos(np.clip(np.abs(self.rotation[:, 1, :]).max(axis=1), 0.0, 1.0)))
        if self.shape in (CAPSULE, CYLINDER):
            axis = self.part.axis if self.shape == CAPSULE else self.at(0).axis
            from_vertical = np.degrees(np.arccos(np.clip(np.abs(self.rotation[:, 1, axis]), 0.0, 1.0)))
            return np.minimum(from_vertical, 90.0 - from_vertical)
        return np.zeros(len(self.center))


@dataclass(frozen=True, eq=False)
class TrackSet:
    tracks: tuple[ColliderTrack, ...]
    skipped: tuple[SkippedPart, ...]

    def of_body(self, body_id: str) -> list[ColliderTrack]:
        return [t for t in self.tracks if t.part.body_id == body_id]


def _track_volume(part: Part) -> float:
    ctype = part.collider_type
    if ctype == "BoxCollider":
        return float(np.prod(part.size))
    if ctype in ("SphereCollider", "WheelCollider"):
        return 4.0 / 3.0 * math.pi * part.radius ** 3
    if ctype == "CapsuleCollider":
        half = max(0.0, part.height / 2 - part.radius)
        return 4.0 / 3.0 * math.pi * part.radius ** 3 + math.pi * part.radius ** 2 * 2.0 * half
    return 0.0  # a mesh: its volume comes from the probe collider (collider_tracks)


def collider_tracks(parts: Iterable[Part], telemetry: Telemetry, *, mesh_extents: Mapping | None = None) -> TrackSet:
    """The tracks of manifest parts. A part the telemetry cannot pose is listed in `skipped` (as in `world_colliders`).
    A MeshCollider with a bounding box passed in `mesh_extents` is a box; without one it is unsized and its track has
    only its centre (lo = hi = centre)."""
    tracks, skipped = [], []
    for part in parts:
        key = part.telemetry_key
        if key is None:
            skipped.append(SkippedPart(part.body_id, part.part_id, part.collider_index,
                                       "collider on a child transform without a part marker has no telemetry"))
            continue
        if not telemetry.has(*key):
            skipped.append(SkippedPart(part.body_id, part.part_id, part.collider_index, f"no telemetry row for {key}"))
            continue
        column = telemetry.column(*key)
        position, quaternion = telemetry.position[:, column], telemetry.rotation[:, column]
        r_part = quats_to_matrices(quaternion)
        center = position + np.einsum("fij,j->fi", r_part, np.asarray(part.offset, float))
        rotation = r_part @ quat_to_matrix(part.rotation)
        probe = part_collider(part, position[0], quaternion[0], mesh_extents=mesh_extents)
        if probe.shape == BOX:
            reach = np.einsum("fij,j->fi", np.abs(rotation), probe.half_extents)
            lo, hi = center - reach, center + reach
        elif probe.shape == SPHERE:
            lo, hi = center - probe.radius, center + probe.radius
        elif probe.shape == CAPSULE:
            half = rotation[:, :, probe.axis] * probe.half_segment
            lo = np.minimum(center - half, center + half) - probe.radius
            hi = np.maximum(center - half, center + half) + probe.radius
        elif probe.shape == CYLINDER:
            reach = _cylinder_reach(rotation[:, :, probe.axis], probe.radius, probe.half_segment)
            lo, hi = center - reach, center + reach
        else:
            lo, hi = center.copy(), center.copy()
        volume = collider_volume(probe)
        tracks.append(ColliderTrack(part, probe.shape, center, rotation, lo, hi, volume, position, quaternion,
                                    mesh_extents))
    return TrackSet(tuple(tracks), tuple(skipped))


def track_center_of_mass(tracks: Sequence[ColliderTrack]) -> np.ndarray:
    """(F, 3) volume-weighted mean of the tracks' centres at every frame (see `center_of_mass`)."""
    weights = np.array([t.volume for t in tracks])
    centres = np.stack([t.center for t in tracks], axis=1)  # (F, n, 3)
    if not weights.sum() > 0.0:
        return centres.mean(axis=1)
    return np.einsum("fnj,n->fj", centres, weights) / weights.sum()


# ---- separation of two colliders -------------------------------------------------------------------

_BOX_EDGES = tuple((i, i | bit) for bit in (1, 2, 4) for i in range(8) if not i & bit)  # corners() index order


def _core_shape(c: Collider):
    """(vertices (n, 3), segments (m, 2, 3), faces) of a collider's core: a box is itself, a sphere a point, a
    capsule its core segment (the radius is added back by the caller). `faces` are (centre, normal, u, hu, v, hv)."""
    if c.shape == BOX:
        corners = c.corners()
        segments = np.array([[corners[i], corners[j]] for i, j in _BOX_EDGES])
        faces = []
        for i in range(3):
            j, k = [m for m in range(3) if m != i]
            for sign in (-1.0, 1.0):
                normal = sign * c.rotation[:, i]
                faces.append((c.center + normal * c.half_extents[i], normal, c.rotation[:, j], c.half_extents[j],
                              c.rotation[:, k], c.half_extents[k]))
        return corners, segments, faces
    if c.shape == CYLINDER:  # the prism's vertices and edges (its faces are left out: edges and vertices only)
        verts = c.prism_vertices()
        return verts, np.array([[verts[i], verts[j]] for i, j in prism_edges(c.sides)]), []
    a, b = c.segment()
    if c.shape == CAPSULE and np.linalg.norm(a - b) > _EPS:
        return np.array([a, b]), np.array([[a, b]]), []
    return np.array([a]), np.array([[a, a]]), []


def _point_segment_distances(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ab = b - a
    length2 = np.einsum("nj,nj->n", ab, ab)
    t = np.where(length2 > _EPS * _EPS, np.einsum("nj,nj->n", p - a, ab) / np.maximum(length2, _EPS * _EPS), 0.0)
    return np.linalg.norm(p - (a + np.clip(t, 0.0, 1.0)[:, None] * ab), axis=1)


def _segment_segment_distances(p1, q1, p2, q2) -> np.ndarray:
    """Distance between corresponding segments p1-q1 and p2-q2 (arrays (N, 3)): the smaller of the four
    end-point-to-segment distances and, when the closest points of the two lines fall inside both segments, the
    distance between those points (the formulas of Ericson, Real-Time Collision Detection 5.1.9)."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e = np.einsum("nj,nj->n", d1, d1), np.einsum("nj,nj->n", d2, d2)
    b, c, f = np.einsum("nj,nj->n", d1, d2), np.einsum("nj,nj->n", d1, r), np.einsum("nj,nj->n", d2, r)
    denominator = a * e - b * b
    ok = denominator > _EPS * np.maximum(a * e, _EPS)
    safe = np.where(ok, denominator, 1.0)
    s = (b * f - c * e) / safe
    t = (a * f - b * c) / safe
    inside = ok & (s >= 0.0) & (s <= 1.0) & (t >= 0.0) & (t <= 1.0)
    interior = np.where(inside, np.linalg.norm(r + s[:, None] * d1 - t[:, None] * d2, axis=1), np.inf)
    ends = np.minimum.reduce([_point_segment_distances(p1, p2, q2), _point_segment_distances(q1, p2, q2),
                              _point_segment_distances(p2, p1, q1), _point_segment_distances(q2, p1, q1)])
    return np.minimum(interior, ends)


def _vertex_face_distances(vertices: np.ndarray, faces) -> float:
    """Smallest distance from a vertex in front of a face to that face, over the vertices that project into it."""
    best = math.inf
    for centre, normal, u, hu, v, hv in faces:
        q = vertices - centre
        in_front = q @ normal
        inside = (np.abs(q @ u) <= hu) & (np.abs(q @ v) <= hv) & (in_front >= 0.0)
        if inside.any():
            best = min(best, float(in_front[inside].min()))
    return best


def separation(a: Collider, b: Collider) -> float | None:
    """The gap between two colliders' surfaces in metres; 0.0 when they touch or overlap; None when one has no size.

    The cores (box, point or segment) are compared by feature pairs: every edge of one with every edge of the other
    (a point is a zero-length edge) and every vertex of one with the faces of a box of the other; the radius of a
    sphere or capsule is taken off at the end. Overlap is decided first by `penetration`."""
    if not (a.sized and b.sized):
        return None
    if penetration(a, b).overlapping:
        return 0.0
    va, ea, fa = _core_shape(a)
    vb, eb, fb = _core_shape(b)
    ia, ib = np.meshgrid(np.arange(len(ea)), np.arange(len(eb)), indexing="ij")
    sa, sb = ea[ia.ravel()], eb[ib.ravel()]
    distance = float(_segment_segment_distances(sa[:, 0], sa[:, 1], sb[:, 0], sb[:, 1]).min())
    if fb:
        distance = min(distance, _vertex_face_distances(va, fb))
    if fa:
        distance = min(distance, _vertex_face_distances(vb, fa))
    radius = sum((c.radius or 0.0) for c in (a, b) if c.shape in (SPHERE, CAPSULE))
    return max(0.0, distance - radius)


# ---- footprints against a convex polygon -----------------------------------------------------------

def footprint_within_polygon(collider: Collider, polygon, *, tol: float = 0.0) -> bool:
    """The whole footprint of a sized collider lies inside a CONVEX polygon (an (n, 2) array of (x, z)), or outside its
    boundary by at most `tol`: every vertex of the footprint's core is inside by at least the radius minus `tol`."""
    poly = _as_polygon(polygon)
    fp = footprint(collider)
    return all(point_polygon_margin(p, poly) >= fp.radius - tol for p in fp.core)


def footprint_overlaps_polygon(collider: Collider, polygon) -> bool:
    """The footprint of a sized collider shares area with a CONVEX polygon (touching along an edge is not overlap)."""
    return _footprint_overlaps(footprint(collider), _as_polygon(polygon))


# ---- bridge decks ----------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class BridgeDeck:
    """A built bridge deck: the collider the builder gave it and its top face."""

    body_id: str  # the manifest hazard body
    hazard_id: str | None  # the as_built record id (`bridge:<body id>`), when there is one
    collider: Collider
    surface: SupportSurface  # the top face
    width_m: float | None  # as_built width_m
    slope_deg: float  # as_built slope_deg, else the tilt of the top face

    @property
    def polygon(self) -> np.ndarray:
        """The deck seen from above, a convex counter-clockwise polygon of (x, z)."""
        return self.surface.polygon

    def top_at(self, x: float, z: float) -> float:
        return self.surface.height_at(x, z)


def bridge_decks(manifest: BuildManifest, telemetry: Telemetry, index: int, *, min_width_m: float | None = None,
                 max_slope_deg: float | None = None) -> list[BridgeDeck]:
    """The usable bridge decks at telemetry row `index`: manifest bodies of collection `hazards` and role `bridge`
    that carry a box collider (a deck without a collider cannot hold anything up; the as_built record's
    `deck_has_collider: false` says the same). `min_width_m` and `max_slope_deg`
    drop decks the safety policy would not call valid; a deck whose width (or slope) is unknown fails a limit that is
    asked for. With neither, every built deck is returned: a body standing on it is out of the water whatever the
    policy says of the bridge."""
    records = {}
    for row in (manifest.as_built or {}).get("hazards") or ():
        if isinstance(row, Mapping) and row.get("kind") == "bridge" and isinstance(row.get("id"), str):
            records[row["id"].partition(":")[2] or row["id"]] = row
    decks = []
    for body in manifest.bodies:
        if body.collection != "hazards" or body.role != "bridge":
            continue
        record = records.get(body.id, {})
        if record.get("deck_has_collider") is False:  # the builder says the deck has no collider
            continue
        colliders = [c for c in world_colliders([body], telemetry, index).colliders if c.shape == BOX]
        surfaces = top_surfaces(colliders)
        if not surfaces:
            continue
        surface = max(surfaces, key=lambda s: float(np.ptp(s.polygon[:, 0]) * np.ptp(s.polygon[:, 1])))
        width = record.get("width_m")
        slope = record.get("slope_deg", surface.tilt_deg)
        width = float(width) if isinstance(width, (int, float)) and not isinstance(width, bool) else None
        slope = float(slope) if isinstance(slope, (int, float)) and not isinstance(slope, bool) else surface.tilt_deg
        if min_width_m is not None and (width is None or width < min_width_m):
            continue
        if max_slope_deg is not None and slope > max_slope_deg:
            continue
        source = next(c for c in colliders if f"{c.body_id}/{c.part_id}#{c.collider_index}" == surface.source)
        decks.append(BridgeDeck(body.id, record.get("id"), source, surface, width, slope))
    return decks


def on_deck(decks: Iterable[BridgeDeck], subject, *, margin: float, tol: float = 0.0) -> BridgeDeck | None:
    """The deck a point or collider stands on, or None. `subject` is a 3-vector (x, y, z) or a Collider. It is on a
    deck when it lies inside the deck's horizontal projection (a collider: its whole footprint, outside the outline by
    at most `tol`) and above the deck top: the lowest point is no more than `margin` below the top face at the
    subject's centre (resting weight sinks a little into a collider). Both numbers are the caller's: the execution layer
    passes `placement.bottom_to_top_gap_max_m`; the edge rule E2 passes what the safety layer decides."""
    if not (isinstance(margin, (int, float)) and math.isfinite(margin) and margin >= 0.0):
        raise ValueError(f"margin must be a finite number >= 0, got {margin!r}")
    if isinstance(subject, Collider):
        if not subject.sized:
            return None
        x, y, z = subject.center
        lowest = subject.min_y
        for deck in decks:
            if footprint_within_polygon(subject, deck.polygon, tol=tol) and lowest >= deck.top_at(x, z) - margin:
                return deck
        return None
    x, y, z = (float(v) for v in subject)
    for deck in decks:
        if point_polygon_margin((x, z), deck.polygon) >= -tol and y >= deck.top_at(x, z) - margin:
            return deck
    return None
