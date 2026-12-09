"""Where a humanoid's feet are relative to static surfaces, per audit step (DEC-110).

The geometric momentum lookahead (``verify_v3/humanoid.py``, lock ``momentum_lookahead_rule``) needs a fact
the audit stream does not carry: whether a foot collider lies within the speculative-contact distance of a
static surface.  It comes from raw bytes: the foot colliders and static boxes from the build manifest, the
link poses from the telemetry and the rotations stream, interpolated linearly (the separation, not the
pose) from the 50 Hz telemetry frames to the 200 Hz audit steps.

Distances use the corners of each box against the other box (exact for a corner touching a face, a small
over-estimate for two crossing edges), so a flag is never raised for a foot that is not within the offset.
A box that overlaps another counts as distance 0.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from scenelab.verify_v3.humanoid import StepProximity
from scenelab.verify_v3.rotations import Quaternion, matrix

Vec = tuple[float, float, float]
Matrix = tuple[Vec, Vec, Vec]

_IDENTITY: Final[Matrix] = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_SIGNS: Final = tuple((sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1))


@dataclass(frozen=True)
class Box:
    """An oriented static box: ``kind`` is ``support`` (floor, shell) or ``deck`` (a bridge)."""

    center: Vec
    half: Vec
    kind: str
    rot: Matrix = field(default=_IDENTITY)
    # sin(theta) of the surface when it is a sloped static surface (DEC-118); 0 for flat ones
    slope_sin: float = 0.0


@dataclass(frozen=True)
class FootCollider:
    """A foot link's box collider in the link frame (identity local rotation)."""

    offset: Vec
    half: Vec


def _apply(rot: Matrix, v: Vec) -> Vec:
    return (
        rot[0][0] * v[0] + rot[0][1] * v[1] + rot[0][2] * v[2],
        rot[1][0] * v[0] + rot[1][1] * v[1] + rot[1][2] * v[2],
        rot[2][0] * v[0] + rot[2][1] * v[1] + rot[2][2] * v[2],
    )


def _apply_transpose(rot: Matrix, v: Vec) -> Vec:
    return (
        rot[0][0] * v[0] + rot[1][0] * v[1] + rot[2][0] * v[2],
        rot[0][1] * v[0] + rot[1][1] * v[1] + rot[2][1] * v[2],
        rot[0][2] * v[0] + rot[1][2] * v[1] + rot[2][2] * v[2],
    )


def _foot_corners(foot: FootCollider, position: Vec, quaternion: Quaternion) -> list[Vec]:
    rot = _matrix(quaternion)
    corners = []
    for sx, sy, sz in _SIGNS:
        local = (
            foot.offset[0] + sx * foot.half[0],
            foot.offset[1] + sy * foot.half[1],
            foot.offset[2] + sz * foot.half[2],
        )
        world = _apply(rot, local)
        corners.append((position[0] + world[0], position[1] + world[1], position[2] + world[2]))
    return corners


def _local(box: Box, point: Vec) -> Vec:
    rel = (point[0] - box.center[0], point[1] - box.center[1], point[2] - box.center[2])
    return _apply_transpose(box.rot, rel)


def _outside(local: Vec, half: Vec) -> Vec:
    return (
        max(abs(local[0]) - half[0], 0.0),
        max(abs(local[1]) - half[1], 0.0),
        max(abs(local[2]) - half[2], 0.0),
    )


def _corner_to_box(point: Vec, box: Box) -> float:
    return math.sqrt(sum(c * c for c in _outside(_local(box, point), box.half)))


def box_gap(foot: FootCollider, position: Vec, quaternion: Quaternion, box: Box) -> float:
    """The separation (m) of the foot's collider from ``box``; 0 when they touch or overlap."""
    gap = min(_corner_to_box(corner, box) for corner in _foot_corners(foot, position, quaternion))
    # the box's corners against the foot's own box
    foot_rot = _matrix(quaternion)
    foot_center_local = _apply(foot_rot, foot.offset)
    centre = (
        position[0] + foot_center_local[0],
        position[1] + foot_center_local[1],
        position[2] + foot_center_local[2],
    )
    foot_box = Box(centre, foot.half, "foot", foot_rot)
    for sx, sy, sz in _SIGNS:
        offset = _apply(box.rot, (sx * box.half[0], sy * box.half[1], sz * box.half[2]))
        corner = (box.center[0] + offset[0], box.center[1] + offset[1], box.center[2] + offset[2])
        gap = min(gap, _corner_to_box(corner, foot_box))
    return gap


def _lerp(a: float, b: float, w: float) -> float:
    return a + (b - a) * w


Track = Sequence[tuple[float, Vec, Quaternion]]


def step_proximity(
    times: Sequence[float],
    tracks: Mapping[str, Track],
    feet: Mapping[str, FootCollider],
    boxes: Sequence[Box],
    offset_m: float,
) -> StepProximity:
    """The ``support`` flag of every audit step time.

    ``tracks`` maps each foot part to its (t, position, quaternion) telemetry samples in time
    order.  The separation is evaluated at the two samples around a step and interpolated
    linearly; a step outside a track's span gets no flag from that foot.
    """
    support = [False] * len(times)
    slope = [0.0] * len(times)
    sloped = [box for box in boxes if box.slope_sin > 0.0]
    for part, track in tracks.items():
        foot = feet.get(part)
        if foot is None or len(track) < 2:
            continue
        gaps = [
            min((box_gap(foot, pos, quat, box) for box in boxes), default=math.inf)
            for _, pos, quat in track
        ]
        slope_gaps = [
            [box_gap(foot, pos, quat, box) for box in sloped] if sloped else []
            for _, pos, quat in track
        ]
        stamps = [sample[0] for sample in track]
        cursor = 0
        for index, t in enumerate(times):
            if t < stamps[0] - 1e-9 or t > stamps[-1] + 1e-9:
                continue
            while cursor + 2 < len(stamps) and stamps[cursor + 1] < t - 1e-9:
                cursor += 1
            span = stamps[cursor + 1] - stamps[cursor]
            w = 0.0 if span <= 0 else min(max((t - stamps[cursor]) / span, 0.0), 1.0)
            if _lerp_gap(gaps[cursor], gaps[cursor + 1], w) <= offset_m + 1e-12:
                support[index] = True
            for position, box in enumerate(sloped):
                near = _lerp_gap(slope_gaps[cursor][position], slope_gaps[cursor + 1][position], w)
                if near <= offset_m + 1e-12:
                    slope[index] = max(slope[index], box.slope_sin)
    return StepProximity(tuple(support), tuple(slope) if sloped else ())


def _lerp_gap(a: float, b: float, w: float) -> float:
    if math.isinf(a) or math.isinf(b):
        return math.inf
    return _lerp(a, b, w)


def _vec3(value: Any) -> Vec | None:
    if (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in value)
    ):
        return (float(value[0]), float(value[1]), float(value[2]))
    return None


def _matrix(quaternion: Quaternion) -> Matrix:
    rows = matrix(quaternion)
    return (rows[0], rows[1], rows[2])


def _yaw_matrix(yaw_deg: float) -> Matrix:
    half = math.radians(yaw_deg) / 2
    return _matrix((0.0, math.sin(half), 0.0, math.cos(half)))


def _deck_box(body: Mapping[str, Any]) -> Box | None:
    """A bridge body's deck as a yawed box; None for anything that is not a plain one."""
    if body.get("role") != "bridge" or body.get("collider_type") != "BoxCollider":
        return None
    centre, size = _vec3(body.get("initial_position")), _vec3(body.get("collider_size_m"))
    yaw = body.get("initial_yaw_deg", 0.0)
    parts = body.get("parts")
    part_ok = isinstance(parts, list) and all(
        isinstance(p, Mapping)
        and list(p.get("rotation_xyzw", (0, 0, 0, 1))) == [0, 0, 0, 1]
        and _vec3(p.get("offset_m", (0, 0, 0))) == (0.0, 0.0, 0.0)
        for p in parts
    )
    if centre is None or size is None or not isinstance(yaw, (int, float)) or not part_ok:
        return None
    return Box(centre, (size[0] / 2, size[1] / 2, size[2] / 2), "deck", _yaw_matrix(float(yaw)))


def static_boxes(build_manifest: Mapping[str, Any]) -> list[Box]:
    """The static box colliders of a built scene: floor pieces (``support``) and bridge decks.

    A body that is not a plain axis-aligned-or-yawed box (a rotated part collider, a missing
    size) is left out, which only removes flags.
    """
    boxes: list[Box] = []
    for body in build_manifest.get("bodies", ()):
        if not isinstance(body, Mapping):
            continue
        pieces = body.get("ground_pieces")
        if isinstance(pieces, list):
            for piece in pieces:
                if not isinstance(piece, Mapping):
                    continue
                centre, size = _vec3(piece.get("centre_m")), _vec3(piece.get("size_m"))
                if centre is not None and size is not None:
                    boxes.append(Box(centre, (size[0] / 2, size[1] / 2, size[2] / 2), "support"))
            continue
        deck = _deck_box(body)
        if deck is not None:
            boxes.append(deck)
    return boxes


def _cross(a: Vec, b: Vec) -> Vec:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


# The builder makes no ramp for a deck end lower than this (SceneBuilderV3.AddBridgeRamp:
# `float rise = end.y; if (rise < 1e-3f) { return; }`); a deck at ground level (``deck_top_y_m`` 0,
# which the contract allows) has none, and the ramp formula would divide by its zero length.
RAMP_MIN_RISE_M: Final = 1e-3


def _ramp(end: Vec, outward: Vec, width: float, slope_deg: float, thickness: float) -> Box:
    """The approach ramp at a deck end, as the scene builder makes it (``AddBridgeRamp``): it rises
    from the ground at ``outward`` to the deck end's top edge ``end`` (y = the rise) at ``slope_deg``."""
    rise = end[1]
    tan = math.tan(math.radians(slope_deg))
    run = rise / tan
    length = math.hypot(run, rise)
    up_slope = (-outward[0] * run / length, rise / length, -outward[2] * run / length)
    normal = (outward[0] * rise / length, run / length, outward[2] * rise / length)
    top_mid = (
        end[0] + outward[0] * run / 2,
        rise / 2,
        end[2] + outward[2] * run / 2,
    )
    centre = (
        top_mid[0] - normal[0] * thickness / 2,
        top_mid[1] - normal[1] * thickness / 2,
        top_mid[2] - normal[2] * thickness / 2,
    )
    right = _cross(normal, up_slope)
    rot: Matrix = (
        (right[0], normal[0], up_slope[0]),
        (right[1], normal[1], up_slope[1]),
        (right[2], normal[2], up_slope[2]),
    )
    return Box(
        centre,
        (width / 2, thickness / 2, length / 2),
        "ramp",
        rot,
        math.sin(math.radians(slope_deg)),
    )


def ramp_boxes(
    build_manifest: Mapping[str, Any], *, slope_deg: float, thickness_m: float
) -> list[Box]:
    """The two approach ramps of every flat bridge of a built scene (DEC-118).

    The builder makes them from the deck's end and its top height with fixed constants (mirrored
    in the lock); the manifest holds the deck only.  A bridge whose declared deck slope is not
    zero, or whose deck is not a plain yawed box, gets no ramp record (which only removes flags).
    """
    declared: dict[str, float] = {}
    as_built = build_manifest.get("as_built")
    for hazard in (as_built.get("hazards") if isinstance(as_built, Mapping) else None) or ():
        if isinstance(hazard, Mapping) and isinstance(hazard.get("id"), str):
            value = hazard.get("slope_deg")
            if isinstance(value, (int, float)):
                declared[hazard["id"].removeprefix("bridge:")] = float(value)
    ramps: list[Box] = []
    for body in build_manifest.get("bodies", ()):
        deck = _deck_box(body) if isinstance(body, Mapping) else None
        if deck is None or abs(declared.get(str(body.get("id")), 0.0)) > 1e-6:
            continue
        along = (deck.rot[0][2], 0.0, deck.rot[2][2])
        top = deck.center[1] + deck.half[1]
        if top < RAMP_MIN_RISE_M:
            continue
        width, length = 2 * deck.half[0], 2 * deck.half[2]
        for sign in (-1.0, 1.0):
            end = (
                deck.center[0] + sign * along[0] * length / 2,
                top,
                deck.center[2] + sign * along[2] * length / 2,
            )
            outward = (sign * along[0], 0.0, sign * along[2])
            ramps.append(_ramp(end, outward, width, slope_deg, thickness_m))
    return ramps


def foot_colliders(build_manifest: Mapping[str, Any], actor_id: str) -> dict[str, FootCollider]:
    """Each ``foot_*`` link's box collider (identity local rotation) of the humanoid body."""
    feet: dict[str, FootCollider] = {}
    for body in build_manifest.get("bodies", ()):
        if not isinstance(body, Mapping) or body.get("id") != actor_id:
            continue
        for part in body.get("parts", ()):
            if not isinstance(part, Mapping):
                continue
            part_id = part.get("part_id")
            offset, size = _vec3(part.get("offset_m")), _vec3(part.get("size_m"))
            if (
                isinstance(part_id, str)
                and part_id.startswith("foot_")
                and part.get("collider_type") == "BoxCollider"
                and offset is not None
                and size is not None
                and list(part.get("rotation_xyzw", (0, 0, 0, 1))) == [0, 0, 0, 1]
            ):
                feet[part_id] = FootCollider(offset, (size[0] / 2, size[1] / 2, size[2] / 2))
    return feet


__all__ = [
    "Box",
    "FootCollider",
    "box_gap",
    "foot_colliders",
    "ramp_boxes",
    "static_boxes",
    "step_proximity",
]
