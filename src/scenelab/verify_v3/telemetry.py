"""Strict actor telemetry parser for the Stage 3.1 CSV stream."""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Final

ACTOR_COLUMNS: Final = (
    "frame",
    "t",
    "actor_id",
    "part_id",
    "role",
    "pose_x",
    "pose_y",
    "pose_z",
    "vx",
    "vy",
    "vz",
    "wx",
    "wy",
    "wz",
    "state",
)
FRAME_SECONDS: Final = 0.02
# A telemetry row is the pose of a link's ORIGIN (its joint) and the velocity of its CENTRE OF MASS
# (``ArticulationBody.linearVelocity``).  A spinning link moves its origin by an extra omega x r, so the
# speed that must explain a link's displacement is |v| + |omega| * r.  r is the distance from the origin
# to the centre of the collider in ``PhysHumanoidV3.Link`` (the shin box centre (0, -0.175, 0), the
# forearm capsule (0, -0.13, 0), the foot box (0, -0.0375, 0.045)); every other humanoid link, and every
# other actor, is centred on its origin and gets no allowance.  Fitted to the honest bundles' own bytes:
# docs/stage31/link_continuity.md.
LINK_COM_OFFSET_M: Final = {
    "shin": 0.175,
    "forearm": 0.13,
    "foot": math.hypot(0.0375, 0.045),
}


class TelemetryError(ValueError):
    """The telemetry stream is malformed or not physically continuous."""


@dataclass(frozen=True)
class ActorSample:
    frame: int
    t: float
    actor_id: str
    part_id: str
    role: str
    pose: tuple[float, float, float]
    velocity: tuple[float, float, float]
    angular_velocity: tuple[float, float, float]
    state: str

    @property
    def planar_speed(self) -> float:
        return math.hypot(self.velocity[0], self.velocity[2])


@dataclass(frozen=True)
class Telemetry:
    samples: tuple[ActorSample, ...]
    by_actor: dict[str, tuple[ActorSample, ...]]
    episode_samples: tuple[ActorSample, ...]

    @classmethod
    def parse(cls, path: Path) -> Telemetry:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != ACTOR_COLUMNS:
                raise TelemetryError(
                    f"{path}: columns differ: expected {ACTOR_COLUMNS}, got {reader.fieldnames}"
                )
            rows = list(reader)
        samples: list[ActorSample] = []
        seen: set[tuple[int, str, str]] = set()
        for line_number, row in enumerate(rows, start=2):
            try:
                frame = int(row["frame"])
                t = _finite(row["t"], "t", path, line_number)
                pose = tuple(
                    _finite(row[key], key, path, line_number)
                    for key in ("pose_x", "pose_y", "pose_z")
                )
                velocity = tuple(
                    _finite(row[key], key, path, line_number) for key in ("vx", "vy", "vz")
                )
                angular = tuple(
                    _finite(row[key], key, path, line_number) for key in ("wx", "wy", "wz")
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise TelemetryError(f"{path}:{line_number}: {exc}") from exc
            key = (frame, row["actor_id"], row["part_id"])
            if key in seen:
                raise TelemetryError(f"{path}:{line_number}: duplicate sample {key}")
            seen.add(key)
            samples.append(
                ActorSample(
                    frame=frame,
                    t=t,
                    actor_id=row["actor_id"],
                    part_id=row["part_id"],
                    role=row["role"],
                    pose=pose,  # type: ignore[arg-type]
                    velocity=velocity,  # type: ignore[arg-type]
                    angular_velocity=angular,  # type: ignore[arg-type]
                    state=row["state"],
                )
            )
        if not samples:
            raise TelemetryError(f"{path}: no telemetry rows")
        grouped: dict[str, list[ActorSample]] = defaultdict(list)
        for sample in samples:
            grouped[sample.actor_id].append(sample)
        by_actor = {
            actor: tuple(sorted(grouped[actor], key=lambda row: (row.t, row.part_id)))
            for actor in sorted(grouped)
        }
        for actor, rows_for_actor in by_actor.items():
            _check_actor(actor, rows_for_actor)
        episode = tuple(
            sample for sample in samples if sample.t > 0 and sample.actor_id in by_actor
        )
        return Telemetry(
            samples=tuple(samples),
            by_actor=by_actor,
            episode_samples=episode,
        )


def _finite(raw: str, key: str, path: Path, line: int) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise TelemetryError(f"{path}:{line}: {key} is not numeric") from exc
    if not math.isfinite(value):
        raise TelemetryError(f"{path}:{line}: {key} is not finite")
    return value


def _com_offset_m(actor: str, part: str) -> float:
    """The origin-to-centre-of-mass distance of a humanoid link (``shin_r`` -> ``shin``), else 0."""
    if actor != "humanoid":
        return 0.0
    return LINK_COM_OFFSET_M.get(part.rsplit("_", 1)[0], 0.0)


def _check_actor(actor: str, rows: tuple[ActorSample, ...]) -> None:
    by_part: dict[str, list[ActorSample]] = defaultdict(list)
    for row in rows:
        by_part[row.part_id].append(row)
    for part, part_rows in by_part.items():
        offset = _com_offset_m(actor, part)
        for previous, current in pairwise(part_rows):
            dt = current.t - previous.t
            if dt < 0:
                raise TelemetryError(f"{actor}/{part}: time goes backwards")
            if current.frame != previous.frame + 1:
                raise TelemetryError(
                    f"{actor}/{part}: frame {previous.frame} is followed by {current.frame}"
                )
            if abs(dt - FRAME_SECONDS) > 1e-6:
                raise TelemetryError(
                    f"{actor}/{part}: telemetry interval {dt} differs from {FRAME_SECONDS}"
                )
            # Scene construction and articulation settling happen during pre-roll. The
            # no-teleport contract starts with the episode at t=0, while time/frame density is
            # checked across the full captured stream.
            if current.t > 0:
                displacement = math.dist(previous.pose, current.pose)
                allowed = math.dist(previous.velocity, current.velocity) * dt + 0.05
                instantaneous = math.dist(previous.pose, current.pose) - dt * (
                    max(
                        math.dist(previous.velocity, (0, 0, 0)),
                        math.dist(current.velocity, (0, 0, 0)),
                    )
                    + offset
                    * max(
                        math.dist(previous.angular_velocity, (0, 0, 0)),
                        math.dist(current.angular_velocity, (0, 0, 0)),
                    )
                )
                if displacement > allowed and instantaneous > 0.05:
                    raise TelemetryError(
                        f"{actor}/{part}: non-continuous pose at t={current.t} "
                        f"(displacement {displacement:.4f} m)"
                    )
    frame_parts: dict[int, set[str]] = defaultdict(set)
    for row in rows:
        frame_parts[row.frame].add(row.part_id)
    part_set = set(by_part)
    for frame, parts in frame_parts.items():
        if parts != part_set:
            missing = sorted(part_set - parts)
            raise TelemetryError(f"{actor}: frame {frame} is missing parts {missing}")


__all__ = [
    "ACTOR_COLUMNS",
    "FRAME_SECONDS",
    "ActorSample",
    "Telemetry",
    "TelemetryError",
]
