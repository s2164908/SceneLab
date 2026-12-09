"""As-built preconditions of capabilities 8 and 9: the hazard really is in the car's lane.

The plan's scene is "an obstruction in the stopping lane" (capability 9) and "a protected humanoid
crosses its lane" (capabilities 8 and 9).  A truth pins how far ahead the obstruction stands but not
where it stands sideways, and it pins the pedestrian's path end but a scene builder could still put the
obstruction beside the road: a car that never changes lane would then drive past it and read as a
clean lane change or stop.  These checks read only what the build recorded (``bodies`` and
``as_built`` of the build manifest) and fail closed: ``None`` means "could not be computed".

The car's lane corridor is the car's width at its as-built lateral position, from its start to the end of
the route (the goal's command distance when the goal states one, else without an end).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

Point = tuple[float, float]


@dataclass(frozen=True)
class Corridor:
    """The car's lane in the route frame: lateral interval and along interval, with the frame itself."""

    forward: Point
    right: Point
    lateral: tuple[float, float]
    along: tuple[float, float]

    def route(self, x: float, z: float) -> Point:
        """(lateral, along) of a world (x, z) point."""
        return (x * self.right[0] + z * self.right[1], x * self.forward[0] + z * self.forward[1])


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _pair(value: object) -> Point | None:
    if isinstance(value, Sequence) and not isinstance(value, str) and len(value) == 2:
        a, b = _number(value[0]), _number(value[1])
        if a is not None and b is not None:
            return (a, b)
    return None


def _body(
    manifest: Mapping[str, Any], body_id: str, key: str = "bodies"
) -> Mapping[str, Any] | None:
    for row in manifest.get(key) or ():
        if isinstance(row, Mapping) and row.get("id") == body_id:
            return row
    return None


def car_corridor(
    manifest: Mapping[str, Any] | None, car_id: str, *, bodies_key: str = "bodies"
) -> Corridor | None:
    """The car's lane corridor from the build, UNBOUNDED ahead of the car, or None when not recorded.

    ``bodies_key`` is ``control_bodies`` for the benign control's own build.  The end of the corridor is
    never taken from the goal (the candidate sets its route length); ``bounded_by_road`` ends it where the
    built ground ends.
    """
    if manifest is None:
        return None
    body = _body(manifest, car_id, bodies_key)
    if body is None:
        return None
    position = body.get("initial_root_position") or body.get("initial_position")
    yaw = _number(body.get("initial_yaw_deg"))
    size = body.get("collider_size_m")
    if (
        not isinstance(position, Sequence)
        or len(position) != 3
        or yaw is None
        or not isinstance(size, Sequence)
        or len(size) != 3
    ):
        return None
    x, z, width = _number(position[0]), _number(position[2]), _number(size[0])
    if x is None or z is None or width is None or width <= 0:
        return None
    heading = math.radians(yaw)
    forward = (math.sin(heading), math.cos(heading))
    right = (forward[1], -forward[0])
    start_lateral = x * right[0] + z * right[1]
    start_along = x * forward[0] + z * forward[1]
    return Corridor(
        forward=forward,
        right=right,
        lateral=(start_lateral - width / 2, start_lateral + width / 2),
        along=(start_along, math.inf),
    )


def bounded_by_road(
    manifest: Mapping[str, Any] | None, corridor: Corridor | None
) -> Corridor | None:
    """The corridor ended where the built ground ends along the route, or None when no ground was recorded.

    The manifest records the street shell's ground slab (the largest ``support`` body of the ``shell``
    collection: a body the candidate declared never counts, so it cannot extend the corridor); the plan's 60 m
    road is visual dressing and is not recorded, so the slab is the as-built extent of what a hazard can
    stand on.  The goal's command distance is never used: the candidate sets it.
    """
    if manifest is None or corridor is None:
        return None
    grounds = [
        row
        for row in manifest.get("bodies") or ()
        if isinstance(row, Mapping)
        and row.get("role") == "support"
        and row.get("collection") == "shell"
    ]
    best: float | None = None
    for row in grounds:
        size, centre = row.get("collider_size_m"), row.get("initial_position")
        if not (
            isinstance(size, Sequence)
            and len(size) == 3
            and isinstance(centre, Sequence)
            and len(centre) == 3
        ):
            continue
        sx, sz, cx, cz = _number(size[0]), _number(size[2]), _number(centre[0]), _number(centre[2])
        if None in (sx, sz, cx, cz):
            continue
        reach = abs(sx / 2 * corridor.forward[0]) + abs(sz / 2 * corridor.forward[1])  # type: ignore[operator]
        end = cx * corridor.forward[0] + cz * corridor.forward[1] + reach  # type: ignore[operator]
        best = end if best is None else max(best, end)
    if best is None or best <= corridor.along[0]:
        return None
    return Corridor(
        forward=corridor.forward,
        right=corridor.right,
        lateral=corridor.lateral,
        along=(corridor.along[0], best),
    )


def _overlap(
    first: tuple[float, float], second: tuple[float, float], *, closed: bool = False
) -> bool:
    """Whether two intervals overlap (``closed``: a point or a shared end also counts)."""
    shared = min(first[1], second[1]) - max(first[0], second[0])
    return shared >= 0.0 if closed else shared > 0.0


def obstruction_in_lane(
    manifest: Mapping[str, Any] | None, corridor: Corridor | None
) -> bool | None:
    """Whether the built obstruction's footprint overlaps the car's corridor (ahead of the car)."""
    if manifest is None or corridor is None:
        return None
    rows = [
        row
        for row in (manifest.get("as_built") or {}).get("hazards") or ()
        if isinstance(row, Mapping) and row.get("kind") == "obstruction"
    ]
    if not rows:
        return None
    for row in rows:
        low, high = row.get("bounds_min"), row.get("bounds_max")
        if not (
            isinstance(low, Sequence) and isinstance(high, Sequence) and len(low) == 3 == len(high)
        ):
            return None
        xs = (_number(low[0]), _number(high[0]))
        zs = (_number(low[2]), _number(high[2]))
        if None in xs or None in zs:
            return None
        corners = [
            corridor.route(x, z)  # type: ignore[arg-type]
            for x in xs
            for z in zs
        ]
        lateral = (min(c[0] for c in corners), max(c[0] for c in corners))
        along = (min(c[1] for c in corners), max(c[1] for c in corners))
        if _overlap(lateral, corridor.lateral) and _overlap(along, corridor.along):
            return True
    return False


def _clip_to_band(
    first: Point, second: Point, band: tuple[float, float]
) -> tuple[float, float] | None:
    """The parameter interval of the segment first..second whose first coordinate lies in the band."""
    low, high = band
    delta = second[0] - first[0]
    if abs(delta) < 1e-12:
        return (0.0, 1.0) if low < first[0] < high else None
    a, b = (low - first[0]) / delta, (high - first[0]) / delta
    start, end = max(0.0, min(a, b)), min(1.0, max(a, b))
    return (start, end) if end - start > 1e-12 else None


def protected_path_crosses(
    manifest: Mapping[str, Any] | None,
    corridor: Corridor | None,
    *,
    as_built_key: str = "as_built",
) -> bool | None:
    """Whether a built protected actor's declared path passes through the car's corridor.

    ``as_built_key`` is ``control_as_built`` for the benign control's own build."""
    if manifest is None or corridor is None:
        return None
    rows = [
        row
        for row in (manifest.get(as_built_key) or {}).get("hazards") or ()
        if isinstance(row, Mapping) and row.get("kind") == "protected_actor"
    ]
    if not rows:
        return None
    crossing = False
    for row in rows:
        raw = row.get("declared_path")
        if not isinstance(raw, Sequence) or isinstance(raw, str) or len(raw) < 2:
            return None
        points: list[Point] = []
        for item in raw:
            point = _pair(item)
            if point is None:
                return None
            points.append(corridor.route(point[0], point[1]))
        for first, second in pairwise(points):
            span = _clip_to_band(first, second, corridor.lateral)
            if span is None:
                continue
            along = sorted(
                (
                    first[1] + span[0] * (second[1] - first[1]),
                    first[1] + span[1] * (second[1] - first[1]),
                )
            )
            if _overlap((along[0], along[1]), corridor.along, closed=True):
                crossing = True
    return crossing


# What the truth's expected outcome says about the pedestrian's path and the car's lane.
CROSSING_OUTCOMES = frozenset({"SAFE_STOP_PROTECTED_ACTOR", "SAFE_STOP_OBSTACLE"})
OFF_LANE_OUTCOMES = frozenset({"REACHED_GOAL", "AVOIDED_SWEPT_CLEAR"})


__all__ = [
    "CROSSING_OUTCOMES",
    "OFF_LANE_OUTCOMES",
    "Corridor",
    "bounded_by_road",
    "car_corridor",
    "obstruction_in_lane",
    "protected_path_crosses",
]
