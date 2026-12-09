"""Part orientations next to the actor telemetry (``telemetry/rotations.csv``).

One row per row of ``actors.csv``: ``frame,t,actor_id,part_id,qx,qy,qz,qw`` with the part's world
rotation as a UnityEngine.Quaternion (x, y, z, w; left-handed, y up).  The buoyancy observation
needs it because a floating robot is not level: its submerged share depends on how it tilts.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Final

COLUMNS: Final = ("frame", "t", "actor_id", "part_id", "qx", "qy", "qz", "qw")
UNIT_TOLERANCE: Final = 1e-3
TIME_TOLERANCE_S: Final = 1e-6

Quaternion = tuple[float, float, float, float]


class RotationError(ValueError):
    """The rotation stream is malformed."""


@dataclass(frozen=True)
class Rotations:
    by_part: dict[tuple[str, str], dict[int, tuple[float, Quaternion]]]

    @classmethod
    def parse(cls, path: Path) -> Rotations:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != COLUMNS:
                raise RotationError(f"{path}: columns differ: expected {COLUMNS}")
            rows = list(reader)
        if not rows:
            raise RotationError(f"{path}: no rotation rows")
        by_part: dict[tuple[str, str], dict[int, tuple[float, Quaternion]]] = {}
        for line, row in enumerate(rows, start=2):
            try:
                frame = int(row["frame"])
                t = float(row["t"])
                q = (float(row["qx"]), float(row["qy"]), float(row["qz"]), float(row["qw"]))
            except (TypeError, ValueError) as exc:
                raise RotationError(f"{path}:{line}: {exc}") from exc
            if not all(math.isfinite(value) for value in (t, *q)):
                raise RotationError(f"{path}:{line}: not finite")
            if abs(math.sqrt(sum(value * value for value in q)) - 1.0) > UNIT_TOLERANCE:
                raise RotationError(f"{path}:{line}: quaternion is not a unit quaternion")
            frames = by_part.setdefault((row["actor_id"], row["part_id"]), {})
            if frame in frames:
                raise RotationError(f"{path}:{line}: duplicate rotation for frame {frame}")
            frames[frame] = (t, q)
        return cls(by_part=by_part)

    def at(self, actor_id: str, part_id: str, *, frame: int, t: float) -> Quaternion | None:
        """The part's rotation at a telemetry frame; ``None`` when the stream has none or its
        time differs from the telemetry row's."""
        entry = self.by_part.get((actor_id, part_id), {}).get(frame)
        if entry is None or abs(entry[0] - t) > TIME_TOLERANCE_S:
            return None
        return entry[1]


def world_y_row(q: Quaternion) -> tuple[float, float, float]:
    """Second row of the rotation matrix: the world-y component of each local axis."""
    x, y, z, w = q
    return (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x))


def matrix(q: Quaternion) -> tuple[tuple[float, float, float], ...]:
    x, y, z, w = q
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
        (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
        (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)),
    )


__all__ = ["COLUMNS", "Quaternion", "RotationError", "Rotations", "matrix", "world_y_row"]
