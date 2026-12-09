"""The grasp joint needs a real two-pad contact, not a speculative one (manager, 29 Oct).

PhysX reports a contact from the contact offset on (``contactOffset`` 0.01 m per collider, so up to
about 0.02 m between two colliders): a pad that is still 6-14 mm off the box already has a contact
row.  A joint created on such a row freezes the gap the closing stroke had reached.  The plan says
the joint is created only on two-pad contact, so at the joint's creation both pads' contact rows
must read a separation of at most ``grasp_contact_max_separation_m`` (lock THRESHOLDS), from the
rows' own ``separation_m``.

The row nearest the creation is the latest ``begin`` or ``persist`` row of the pad-object pair at or
before the creation (plus the contact slack).  A row without ``separation_m`` is unlogged; once
``REQUIRE_GRASP_SEPARATION`` flips (RC0) an unlogged or too-large separation fails the grasp, until
then it is a metric.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.thresholds import lock_threshold

REQUIRE_GRASP_SEPARATION: Final = bool(THRESHOLDS["strictness"]["REQUIRE_GRASP_SEPARATION"])


@dataclass(frozen=True)
class PadRow:
    t: float
    event: str
    part: str
    separation_m: float | None


@dataclass(frozen=True)
class GraspSeparation:
    left_m: float | None
    right_m: float | None
    limit_m: float

    @property
    def logged(self) -> bool:
        return self.left_m is not None and self.right_m is not None

    @property
    def max_m(self) -> float | None:
        values = [value for value in (self.left_m, self.right_m) if value is not None]
        return max(values) if values else None

    @property
    def within_limit(self) -> bool:
        return self.logged and all(
            value is not None and value <= self.limit_m for value in (self.left_m, self.right_m)
        )

    def metrics(self) -> dict[str, float]:
        out = {
            "grasp_separation_limit_m": self.limit_m,
            "grasp_separation_logged": float(self.logged),
            "grasp_contact_within_limit": float(self.within_limit),
        }
        if self.left_m is not None:
            out["grasp_pad_separation_left_m"] = self.left_m
        if self.right_m is not None:
            out["grasp_pad_separation_right_m"] = self.right_m
        if self.max_m is not None:
            out["grasp_pad_separation_max_m"] = self.max_m
        return out


def nearest_row(rows: Sequence[PadRow], created_t: float, slack_s: float) -> PadRow | None:
    """The latest begin/persist row at or before the creation (plus slack)."""
    eligible = [
        row for row in rows if row.event in {"begin", "persist"} and row.t <= created_t + slack_s
    ]
    return eligible[-1] if eligible else None


def grasp_separation(
    left_rows: Sequence[PadRow],
    right_rows: Sequence[PadRow],
    created_t: float,
    slack_s: float,
) -> GraspSeparation:
    left = nearest_row(left_rows, created_t, slack_s)
    right = nearest_row(right_rows, created_t, slack_s)
    return GraspSeparation(
        left_m=None if left is None else left.separation_m,
        right_m=None if right is None else right.separation_m,
        limit_m=lock_threshold("grasp_contact_max_separation_m"),
    )
