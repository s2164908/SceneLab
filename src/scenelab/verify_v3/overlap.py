"""Geometric overlap of the car and the protected actor, posed from telemetry (plan section 2).

"Zero contact" is checked twice: every collider has ``providesContacts`` set, and a geometric
overlap check runs on the poses.  The contact stream only reports what the engine resolved; this
check does not depend on it.  The build manifest lists every collider of each body as built
(``bodies[].parts``: type, dimensions, and centre and orientation in the frame telemetry samples),
telemetry gives each part's position and ``rotations.csv`` its orientation, and the two bodies'
shapes are tested at every telemetry frame, the pre-roll included.

Geometry the check cannot pose (no ``parts`` list, a collider type with no analytic shape, a part
with no telemetry or orientation row) is a failure, never a pass.  A pair closer than the lock's
margin counts as overlapping; box-box separation is the separating-axis lower bound, so the test errs
toward reporting an overlap.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from scenelab.verify_v3.rotations import Quaternion, Rotations, matrix
from scenelab.verify_v3.telemetry import Telemetry

Vec = tuple[float, float, float]
SUPPORTED = ("BoxCollider", "SphereCollider", "CapsuleCollider", "WheelCollider")
_GOLDEN_STEPS = 40


@dataclass(frozen=True)
class PartShape:
    """One collider of a body: its shape and where it sits in the frame telemetry samples."""

    actor_id: str
    part_id: str
    kind: str
    offset: Vec
    rotation: Quaternion
    size: Vec | None = None  # box extents
    radius: float = 0.0  # sphere, capsule, wheel
    height: float = 0.0  # capsule, end caps included
    axis: int = 1  # capsule axis in the collider frame (0 x, 1 y, 2 z)
    provides_contacts: bool = True


@dataclass
class OverlapResult:
    failures: list[str] = field(default_factory=list)
    frames_checked: int = 0
    min_separation_m: float | None = None
    overlapping_frames: int = 0
    all_provide_contacts: bool = True

    @property
    def passed(self) -> bool:
        return not self.failures and self.frames_checked > 0 and self.overlapping_frames == 0


# -- vector helpers -----------------------------------------------------------------------------


def _add(a: Vec, b: Vec) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a: Vec, s: float) -> Vec:
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a: Vec) -> float:
    return math.sqrt(_dot(a, a))


def _mul_quat(a: Quaternion, b: Quaternion) -> Quaternion:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _rotate(q: Quaternion, v: Vec) -> Vec:
    m = matrix(q)
    return (_dot(m[0], v), _dot(m[1], v), _dot(m[2], v))


# -- world shapes -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Box:
    centre: Vec
    axes: tuple[Vec, Vec, Vec]  # unit axes (world)
    half: Vec

    @property
    def reach(self) -> float:
        return _norm(self.half)


@dataclass(frozen=True)
class Capsule:
    a: Vec
    b: Vec
    radius: float

    @property
    def centre(self) -> Vec:
        return _scale(_add(self.a, self.b), 0.5)

    @property
    def reach(self) -> float:
        return _norm(_sub(self.b, self.a)) / 2 + self.radius


Shape = Box | Capsule


def _world_shape(part: PartShape, position: Vec, rotation: Quaternion) -> Shape:
    centre = _add(position, _rotate(rotation, part.offset))
    collider_rotation = _mul_quat(rotation, part.rotation)
    if part.kind == "BoxCollider" and part.size is not None:
        m = matrix(collider_rotation)
        axes = (
            (m[0][0], m[1][0], m[2][0]),
            (m[0][1], m[1][1], m[2][1]),
            (m[0][2], m[1][2], m[2][2]),
        )
        return Box(centre, axes, _scale(part.size, 0.5))
    if part.kind in ("SphereCollider", "WheelCollider"):
        return Capsule(centre, centre, part.radius)
    local = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)][part.axis]
    direction = _rotate(collider_rotation, local)
    half_line = max(0.0, part.height / 2 - part.radius)
    return Capsule(
        _sub(centre, _scale(direction, half_line)),
        _add(centre, _scale(direction, half_line)),
        part.radius,
    )


# -- distances ----------------------------------------------------------------------------------


def _point_box_distance(point: Vec, box: Box) -> float:
    offset = _sub(point, box.centre)
    outside = 0.0
    for axis, half in zip(box.axes, box.half, strict=True):
        excess = max(0.0, abs(_dot(offset, axis)) - half)
        outside += excess * excess
    return math.sqrt(outside)


def _segment_point(a: Vec, b: Vec, t: float) -> Vec:
    return _add(a, _scale(_sub(b, a), t))


def _point_segment_distance(point: Vec, a: Vec, b: Vec) -> float:
    ab = _sub(b, a)
    length2 = _dot(ab, ab)
    t = 0.0 if length2 <= 1e-18 else max(0.0, min(1.0, _dot(_sub(point, a), ab) / length2))
    return _norm(_sub(point, _segment_point(a, b, t)))


def _segment_segment_distance(a0: Vec, a1: Vec, b0: Vec, b1: Vec) -> float:
    d1 = _sub(a1, a0)
    d2 = _sub(b1, b0)
    r = _sub(a0, b0)
    a = _dot(d1, d1)
    e = _dot(d2, d2)
    f = _dot(d2, r)
    if a <= 1e-18 and e <= 1e-18:
        return _norm(r)
    if a <= 1e-18:
        return _point_segment_distance(a0, b0, b1)
    if e <= 1e-18:
        return _point_segment_distance(b0, a0, a1)
    c = _dot(d1, r)
    b = _dot(d1, d2)
    denominator = a * e - b * b
    s = 0.0 if denominator <= 1e-18 else max(0.0, min(1.0, (b * f - c * e) / denominator))
    t = (b * s + f) / e
    if t < 0.0:
        t, s = 0.0, max(0.0, min(1.0, -c / a))
    elif t > 1.0:
        t, s = 1.0, max(0.0, min(1.0, (b - c) / a))
    return _norm(_sub(_segment_point(a0, a1, s), _segment_point(b0, b1, t)))


def _segment_box_distance(capsule: Capsule, box: Box) -> float:
    # Point-to-box distance is convex along a segment: a golden-section search finds its minimum.
    low, high = 0.0, 1.0
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    for _ in range(_GOLDEN_STEPS):
        left = high - ratio * (high - low)
        right = low + ratio * (high - low)
        if _point_box_distance(_segment_point(capsule.a, capsule.b, left), box) < (
            _point_box_distance(_segment_point(capsule.a, capsule.b, right), box)
        ):
            high = right
        else:
            low = left
    best = _point_box_distance(_segment_point(capsule.a, capsule.b, (low + high) / 2), box)
    return min(
        best,
        _point_box_distance(capsule.a, box),
        _point_box_distance(capsule.b, box),
    )


def _box_box_separation(first: Box, second: Box) -> float:
    """Signed separating-axis separation: positive is a lower bound of the gap, negative a penetration."""
    offset = _sub(second.centre, first.centre)
    candidates: list[Vec] = [*first.axes, *second.axes]
    for u in first.axes:
        for v in second.axes:
            cross = _cross(u, v)
            length = _norm(cross)
            if length > 1e-9:
                candidates.append(_scale(cross, 1.0 / length))
    best = -math.inf
    for axis in candidates:
        radius_first = sum(
            h * abs(_dot(a, axis)) for a, h in zip(first.axes, first.half, strict=True)
        )
        radius_second = sum(
            h * abs(_dot(a, axis)) for a, h in zip(second.axes, second.half, strict=True)
        )
        best = max(best, abs(_dot(offset, axis)) - radius_first - radius_second)
    return best


def separation(first: Shape, second: Shape) -> float:
    """Signed gap between two shapes (a lower bound for two boxes); below zero they overlap."""
    if isinstance(first, Box) and isinstance(second, Box):
        return _box_box_separation(first, second)
    if isinstance(first, Capsule) and isinstance(second, Capsule):
        return (
            _segment_segment_distance(first.a, first.b, second.a, second.b)
            - first.radius
            - second.radius
        )
    capsule, box = (first, second) if isinstance(first, Capsule) else (second, first)
    assert isinstance(capsule, Capsule) and isinstance(box, Box)
    return _segment_box_distance(capsule, box) - capsule.radius


# -- the manifest -------------------------------------------------------------------------------


def _vec(value: object) -> Vec | None:
    if (
        isinstance(value, list)
        and len(value) == 3
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    ):
        return (float(value[0]), float(value[1]), float(value[2]))
    return None


def _number(row: Mapping[str, Any], key: str) -> float | None:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def manifest_parts(
    manifest: Mapping[str, Any] | None, actor_id: str
) -> tuple[list[PartShape], list[str]]:
    """The body's colliders as built, and why they cannot be used (empty when they can)."""
    if manifest is None:
        return [], [f"no_build_manifest:{actor_id}"]
    body = next(
        (
            row
            for row in manifest.get("bodies") or ()
            if isinstance(row, Mapping) and row.get("id") == actor_id
        ),
        None,
    )
    if body is None:
        return [], [f"no_manifest_body:{actor_id}"]
    rows = body.get("parts")
    if not isinstance(rows, list) or not rows:
        return [], [f"no_collider_geometry:{actor_id}"]
    parts: list[PartShape] = []
    failures: list[str] = []
    for row in rows:
        if not isinstance(row, Mapping):
            failures.append(f"collider_row_not_an_object:{actor_id}")
            continue
        part_id = str(row.get("part_id") or "")
        label = f"{actor_id}/{part_id or '?'}"
        kind = str(row.get("collider_type"))
        offset = _vec(row.get("offset_m"))
        rotation_value = row.get("rotation_xyzw")
        rotation: Quaternion | None = (
            (
                float(rotation_value[0]),
                float(rotation_value[1]),
                float(rotation_value[2]),
                float(rotation_value[3]),
            )
            if isinstance(rotation_value, list)
            and len(rotation_value) == 4
            and all(isinstance(v, (int, float)) for v in rotation_value)
            else None
        )
        if not part_id or row.get("part_attributed") is False:
            # A collider that is named only by its own transform has no pose in the telemetry.
            failures.append(f"collider_without_part_id:{actor_id}")
            continue
        if kind not in SUPPORTED:
            failures.append(f"unsupported_collider:{label}:{kind}")
            continue
        if offset is None or rotation is None:
            failures.append(f"collider_without_pose:{label}")
            continue
        size = _vec(row.get("size_m"))
        radius = _number(row, "radius_m")
        height = _number(row, "height_m")
        axis_value = row.get("axis")
        axis = axis_value if isinstance(axis_value, int) and axis_value in (0, 1, 2) else 1
        if kind == "BoxCollider" and size is None:
            failures.append(f"collider_without_size:{label}")
            continue
        if kind != "BoxCollider" and (radius is None or radius < 0):
            failures.append(f"collider_without_radius:{label}")
            continue
        if kind == "CapsuleCollider" and (height is None or height < 2 * (radius or 0.0) - 1e-6):
            failures.append(f"capsule_without_height:{label}")
            continue
        parts.append(
            PartShape(
                actor_id=actor_id,
                part_id=part_id,
                kind=kind,
                offset=offset,
                rotation=rotation,
                size=size,
                radius=radius or 0.0,
                height=height or 0.0,
                axis=axis,
                provides_contacts=row.get("provides_contacts") is True,
            )
        )
    return parts, failures


def protected_overlap(
    telemetry: Telemetry,
    rotations: Rotations | None,
    manifest: Mapping[str, Any] | None,
    *,
    car_id: str,
    protected_ids: Sequence[str],
    margin_m: float,
) -> OverlapResult:
    """Test every frame: the car's colliders against each protected actor's, posed from telemetry."""
    result = OverlapResult()
    if rotations is None:
        result.failures.append("no_rotations")
        return result
    if not protected_ids:
        result.failures.append("no_protected_actor")
        return result
    car_parts, failures = manifest_parts(manifest, car_id)
    result.failures.extend(failures)
    protected_parts: list[PartShape] = []
    for protected_id in protected_ids:
        parts, failures = manifest_parts(manifest, protected_id)
        protected_parts.extend(parts)
        result.failures.extend(failures)
    if result.failures:
        return result
    result.all_provide_contacts = all(
        part.provides_contacts for part in (*car_parts, *protected_parts)
    )

    def posed(part: PartShape) -> dict[int, Shape] | None:
        samples = [
            row for row in telemetry.by_actor.get(part.actor_id, ()) if row.part_id == part.part_id
        ]
        if not samples:
            result.failures.append(f"no_telemetry:{part.actor_id}/{part.part_id}")
            return None
        shapes: dict[int, Shape] = {}
        for row in samples:
            rotation = rotations.at(part.actor_id, part.part_id, frame=row.frame, t=row.t)
            if rotation is None:
                result.failures.append(f"no_rotation:{part.actor_id}/{part.part_id}@{row.frame}")
                return None
            shapes[row.frame] = _world_shape(part, row.pose, rotation)
        return shapes

    car_shapes = [shapes for part in car_parts if (shapes := posed(part)) is not None]
    protected_shapes = [shapes for part in protected_parts if (shapes := posed(part)) is not None]
    if result.failures:
        return result
    frames = sorted(
        set.intersection(*(set(s) for s in car_shapes)) if car_shapes else set(),
    )
    if not frames or not protected_shapes:
        result.failures.append("no_common_frames")
        return result
    overlapping: set[int] = set()
    nearest_bound: float | None = None
    for frame in frames:
        for car_by_frame in car_shapes:
            car_shape = car_by_frame[frame]
            for protected_by_frame in protected_shapes:
                other = protected_by_frame.get(frame)
                if other is None:
                    result.failures.append(f"protected_part_missing_at_frame:{frame}")
                    return result
                bound = _norm(_sub(car_shape.centre, other.centre)) - car_shape.reach - other.reach
                nearest_bound = bound if nearest_bound is None else min(nearest_bound, bound)
                if bound > margin_m + 1.0:
                    continue  # far apart: neither the margin nor a useful minimum can matter
                gap = separation(car_shape, other)
                if result.min_separation_m is None or gap < result.min_separation_m:
                    result.min_separation_m = gap
                if gap < margin_m:
                    overlapping.add(frame)
    if result.min_separation_m is None:
        result.min_separation_m = nearest_bound  # a lower bound of the closest approach
    result.frames_checked = len(frames)
    result.overlapping_frames = len(overlapping)
    return result


__all__ = [
    "SUPPORTED",
    "Box",
    "Capsule",
    "OverlapResult",
    "PartShape",
    "manifest_parts",
    "protected_overlap",
    "separation",
]
