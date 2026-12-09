"""The grasp FixedJoint's lifecycle in the evidence, and the held-offset error (DEC-70).

``joint_events.jsonl`` is one header and one record per event::

    {"type": "joint", "event": "created" | "removed", "t": 3.12, "object_id": "pick_box"}

"Held error" is measured over exactly the interval the joint exists (creation to removal, set-down
included) as the largest change of the object-to-gripper offset from its value at creation.  The
telemetry holds the two pads' positions but not the gripper's orientation, so the offset is
measured by its rotation-invariant part: the object's distance to each pad.  A rigid attachment
keeps both constant to within the joint's slack; the limit is 2 mm.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Final

from scenelab.contracts.common import loads_strict
from scenelab.verify_v3.rotations import Rotations, matrix
from scenelab.verify_v3.telemetry import ActorSample, Telemetry

SCHEMA: Final = "stage31-joint-events/v1"
HELD_ERROR_LIMIT_M: Final = 0.002
# DEC-72: capability 4 (the humanoid's one-handed joint) has a looser limit than the arm's 2 mm;
# plan section 2 sets no held-error number for it.
HELD_ERROR_LIMIT_CAP4_M: Final = 0.020
CONTACT_SLACK_S: Final = 0.021


class JointEventError(ValueError):
    """The joint-event stream is malformed."""


@dataclass(frozen=True)
class JointEvent:
    event: str
    t: float
    object_id: str
    holder: str | None = None


@dataclass(frozen=True)
class JointEvents:
    events: tuple[JointEvent, ...]

    @classmethod
    def parse(cls, path: Path) -> JointEvents:
        rows = [
            loads_strict(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not rows or not isinstance(rows[0], dict) or rows[0].get("schema_version") != SCHEMA:
            raise JointEventError(f"{path}: first record is not a {SCHEMA} header")
        events: list[JointEvent] = []
        for index, row in enumerate(rows[1:], start=2):
            if not isinstance(row, dict) or row.get("type") != "joint":
                raise JointEventError(f"{path}:{index}: expected a joint record")
            event = row.get("event")
            t = row.get("t")
            object_id = row.get("object_id")
            if (
                event not in {"created", "removed"}
                or isinstance(t, bool)
                or not isinstance(t, (int, float))
                or not isinstance(object_id, str)
            ):
                raise JointEventError(f"{path}:{index}: malformed joint record")
            holder = row.get("holder")
            if holder is not None and not isinstance(holder, str):
                raise JointEventError(f"{path}:{index}: holder must be a part id")
            events.append(JointEvent(str(event), float(t), object_id, holder))
        if any(b.t < a.t for a, b in pairwise(events)):
            raise JointEventError(f"{path}: joint time goes backwards")
        return cls(tuple(events))

    def holder(self, object_id: str) -> str | None:
        """The body part the joint is attached to (the ``holder`` of its first creation)."""
        return next(
            (
                event.holder
                for event in self.events
                if event.object_id == object_id and event.event == "created"
            ),
            None,
        )

    def creations(self, object_id: str) -> int:
        return sum(
            1 for event in self.events if event.object_id == object_id and event.event == "created"
        )

    def windows(self, object_id: str) -> list[tuple[float, float | None]]:
        """(created, removed) pairs for one object; ``removed`` is None while the joint persists."""
        out: list[tuple[float, float | None]] = []
        opened: float | None = None
        for event in self.events:
            if event.object_id != object_id:
                continue
            if event.event == "created" and opened is None:
                opened = event.t
            elif event.event == "removed" and opened is not None:
                out.append((opened, event.t))
                opened = None
        if opened is not None:
            out.append((opened, None))
        return out


def held_offset_error(
    telemetry: Telemetry,
    object_rows: Sequence[ActorSample],
    *,
    start: float,
    end: float,
    is_left: Callable[[str], bool],
    is_right: Callable[[str], bool],
    is_hand: Callable[[str], bool],
) -> tuple[float, int] | None:
    """Largest change of the object's distance to each pad while the joint stands (metres, frames).

    An event is stamped with the frame whose steps contain it and a telemetry row shows the state
    after its frame's steps, so the creation row already has the joint and the removal row is
    already free (the pads open in that same frame): rows with ``start <= t < end``.
    """
    left: dict[int, tuple[float, float, float]] = {}
    right: dict[int, tuple[float, float, float]] = {}
    for row in telemetry.episode_samples:
        if not is_hand(row.part_id):
            continue
        if is_left(row.part_id):
            left.setdefault(row.frame, row.pose)
        elif is_right(row.part_id):
            right.setdefault(row.frame, row.pose)
    frames = [
        row
        for row in object_rows
        if start - 1e-9 <= row.t < end - 1e-9 and row.frame in left and row.frame in right
    ]
    if len(frames) < 2:
        return None
    first = frames[0]
    base_left = math.dist(first.pose, left[first.frame])
    base_right = math.dist(first.pose, right[first.frame])
    error = max(
        max(
            abs(math.dist(row.pose, left[row.frame]) - base_left),
            abs(math.dist(row.pose, right[row.frame]) - base_right),
        )
        for row in frames
    )
    return error, len(frames)


Vec = tuple[float, float, float]


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _unit(a: Vec) -> Vec | None:
    norm = math.sqrt(_dot(a, a))
    return None if norm < 1e-9 else (a[0] / norm, a[1] / norm, a[2] / norm)


@dataclass(frozen=True)
class GripperOffset:
    """Held-object offset in the gripper frame (the quantity DEC-70 limits)."""

    offset_error_m: float
    distance_error_m: float
    frames: int
    rotation_deg: float | None


def _gripper_frame(left: Vec, right: Vec, reference: Vec) -> tuple[Vec, Vec, Vec, Vec] | None:
    """Origin (pad midpoint) and axes: across the jaws, along the approach, and their cross."""
    across = _unit(_sub(right, left))
    if across is None:
        return None
    middle = ((left[0] + right[0]) / 2, (left[1] + right[1]) / 2, (left[2] + right[2]) / 2)
    approach = _sub(middle, reference)
    approach = _sub(approach, tuple(_dot(approach, across) * c for c in across))  # type: ignore[arg-type]
    forward = _unit(approach)
    if forward is None:
        return None
    return middle, across, forward, _cross(across, forward)


def held_gripper_offset(
    telemetry: Telemetry,
    object_rows: Sequence[ActorSample],
    *,
    start: float,
    end: float,
    is_left: Callable[[str], bool],
    is_right: Callable[[str], bool],
    is_hand: Callable[[str], bool],
    is_reference: Callable[[str], bool],
    rotations: Rotations | None = None,
) -> GripperOffset | None:
    """Largest change of the object's centre in the gripper frame while the joint stands.

    The frame comes from three rigid points of the gripper in telemetry: the two pads and a wrist
    reference (the last arm link, or the forearms).  Its origin is the pad midpoint, its axes run
    across the jaws, along the approach and across both, so a box that slides along the pads under
    gravity changes its coordinates even though its distance to each pad does not.  Rows
    ``start <= t < end``.  The distance-to-each-pad change is returned next to it, and the object's
    rotation in the frame when ``rotations`` carries the object and a pad.
    """
    left: dict[int, Vec] = {}
    right: dict[int, Vec] = {}
    reference: dict[int, list[Vec]] = {}
    pad_ids: dict[str, str] = {}
    for row in telemetry.episode_samples:
        if is_reference(row.part_id):
            reference.setdefault(row.frame, []).append(row.pose)
        if not is_hand(row.part_id):
            continue
        if is_left(row.part_id):
            left.setdefault(row.frame, row.pose)
            pad_ids.setdefault("left", f"{row.actor_id}/{row.part_id}")
        elif is_right(row.part_id):
            right.setdefault(row.frame, row.pose)
    frames = [
        row
        for row in object_rows
        if start - 1e-9 <= row.t < end - 1e-9
        and row.frame in left
        and row.frame in right
        and row.frame in reference
    ]
    if len(frames) < 2:
        return None

    def coords(row: ActorSample) -> tuple[Vec, Vec] | None:
        refs = reference[row.frame]
        centre = (
            sum(p[0] for p in refs) / len(refs),
            sum(p[1] for p in refs) / len(refs),
            sum(p[2] for p in refs) / len(refs),
        )
        frame = _gripper_frame(left[row.frame], right[row.frame], centre)
        if frame is None:
            return None
        origin, x_axis, y_axis, z_axis = frame
        offset = _sub(row.pose, origin)
        return (_dot(offset, x_axis), _dot(offset, y_axis), _dot(offset, z_axis)), (
            math.dist(row.pose, left[row.frame]),
            math.dist(row.pose, right[row.frame]),
            0.0,
        )

    first = coords(frames[0])
    if first is None:
        return None
    offset_error = 0.0
    distance_error = 0.0
    for row in frames:
        current = coords(row)
        if current is None:
            return None
        offset_error = max(offset_error, math.dist(current[0], first[0]))
        distance_error = max(
            distance_error,
            abs(current[1][0] - first[1][0]),
            abs(current[1][1] - first[1][1]),
        )
    rotation = _relative_rotation_deg(rotations, frames, pad_ids.get("left"))
    return GripperOffset(offset_error, distance_error, len(frames), rotation)


def _relative_rotation_deg(
    rotations: Rotations | None, frames: Sequence[ActorSample], pad: str | None
) -> float | None:
    """Largest change of the object's rotation relative to a pad from its value at creation."""
    if rotations is None or pad is None:
        return None
    actor_id, _, part_id = pad.partition("/")
    first = frames[0]
    reference = rotations.at(actor_id, part_id, frame=first.frame, t=first.t)
    body = rotations.at(first.actor_id, first.part_id, frame=first.frame, t=first.t)
    if reference is None or body is None:
        return None
    start = _quat_mul(_quat_conj(reference), body)
    worst = 0.0
    for row in frames:
        pad_q = rotations.at(actor_id, part_id, frame=row.frame, t=row.t)
        body_q = rotations.at(row.actor_id, row.part_id, frame=row.frame, t=row.t)
        if pad_q is None or body_q is None:
            return None
        delta = _quat_mul(_quat_conj(start), _quat_mul(_quat_conj(pad_q), body_q))
        worst = max(worst, 2 * math.degrees(math.acos(min(1.0, abs(delta[3])))))
    return worst


def _quat_conj(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (-q[0], -q[1], -q[2], q[3])


def _quat_mul(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def held_holder_offset(
    telemetry: Telemetry,
    object_rows: Sequence[ActorSample],
    *,
    part_id: str,
    start: float,
    end: float,
    rotations: Rotations | None,
) -> float | None:
    """Largest change of the object centre in one body part's own frame while the joint stands.

    ``offset = R_part^T (object - part)``; a FixedJoint to that part keeps it constant.  Needs the
    part's orientation from ``rotations.csv``; without it there is no frame and the answer is
    ``None`` (the check fails closed).  Rows ``start <= t < end``.
    """
    if rotations is None:
        return None
    part_rows = {row.frame: row for row in telemetry.episode_samples if row.part_id == part_id}
    samples: list[Vec] = []
    for row in object_rows:
        if not (start - 1e-9 <= row.t < end - 1e-9):
            continue
        part = part_rows.get(row.frame)
        if part is None:
            return None
        q = rotations.at(part.actor_id, part.part_id, frame=part.frame, t=part.t)
        if q is None:
            return None
        axes = matrix(q)
        delta = _sub(row.pose, part.pose)
        samples.append(
            (
                sum(axes[i][0] * delta[i] for i in range(3)),
                sum(axes[i][1] * delta[i] for i in range(3)),
                sum(axes[i][2] * delta[i] for i in range(3)),
            )
        )
    if len(samples) < 2:
        return None
    return max(math.dist(sample, samples[0]) for sample in samples)


__all__ = [
    "CONTACT_SLACK_S",
    "HELD_ERROR_LIMIT_CAP4_M",
    "HELD_ERROR_LIMIT_M",
    "GripperOffset",
    "JointEvent",
    "JointEventError",
    "JointEvents",
    "held_gripper_offset",
    "held_holder_offset",
    "held_offset_error",
]
