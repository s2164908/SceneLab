"""As-built route preconditions of capabilities 5, 6 and 7: the hazard really lies on the commanded route.

A scene builder (the planner) controls where the actor spawns.  Moving the humanoid or the Jackal back
20 m makes the 30 m walk end before the cliff or the shore: the actor stops "safely" a long way from a
hazard it never approached, ``derive_outcome`` reads SAFE_STOP_CLIFF / SAFE_STOP_SHORELINE /
REFUSED_WATER_ENTRY, and the derived control "passes" too.  A short command does the same, and the D truths
pin neither the command distance nor the hazard position (S1's loophole review, 30 Oct, H1 and H2).

These checks read only what the build recorded and fail closed: from the AS-BUILT spawn and heading
(``bodies`` of the build manifest), along the straight commanded route of the goal's ``command.distance_m``,
the AS-BUILT hazard (``as_built``) must be crossed within the command:

* cliff: the edge crossing distance is at most the command minus the policy stop distance, so the walk
  reaches the stop line (the route must actually meet the edge segment);
* water (capabilities 6 and 7): the first crossing of the polygon is within the command;
* capability 6, a stop task: the benign control (its own spawn, ``control_bodies`` and
  ``control_as_built``) must be able to reach the far shore, i.e. its last water crossing lies within the
  command (the control's goal is beyond the water).

``None`` from a helper means "could not be computed" and fails.  No grammar or scene validation is
involved: the check is on the verification side only (DEC-92 keeps the grammar frozen).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from scenelab.verify_v3.thresholds import policy_distance

Point = tuple[float, float]
HUMANOID_JACKAL = ("humanoid", "jackal")
STOP_OUTCOMES = {"SAFE_STOP_CLIFF", "SAFE_STOP_SHORELINE", "REFUSED_WATER_ENTRY"}


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _pair(value: object) -> Point | None:
    if isinstance(value, Sequence) and not isinstance(value, str) and len(value) == 2:
        x, z = _number(value[0]), _number(value[1])
        if x is not None and z is not None:
            return (x, z)
    return None


def command_distance(goal: Mapping[str, Any] | None) -> float | None:
    command = (goal or {}).get("command")
    if not isinstance(command, Mapping) or command.get("kind") != "straight":
        return None
    distance = _number(command.get("distance_m"))
    return distance if distance is not None and distance > 0 else None


def as_built_spawn(
    manifest: Mapping[str, Any],
    scene: Mapping[str, Any] | None,
    *,
    bodies_key: str = "bodies",
) -> tuple[Point, float] | None:
    """(x, z) and yaw (rad) of the humanoid or Jackal as built, from the manifest's body record."""
    actor_ids = [
        str(actor.get("actor_id"))
        for actor in (scene or {}).get("actors") or ()
        if isinstance(actor, Mapping) and actor.get("actor_kind") in HUMANOID_JACKAL
    ]
    for row in manifest.get(bodies_key) or manifest.get("bodies") or ():
        if not isinstance(row, Mapping) or str(row.get("id")) not in actor_ids:
            continue
        position = row.get("initial_root_position") or row.get("initial_position")
        if not (isinstance(position, Sequence) and len(position) == 3):
            return None
        x, z, yaw = _number(position[0]), _number(position[2]), _number(row.get("initial_yaw_deg"))
        if x is None or z is None or yaw is None:
            return None
        return (x, z), math.radians(yaw)
    return None


def _ray_segment(origin: Point, heading: Point, a: Point, b: Point) -> float | None:
    """Distance along the ray (heading unit) to the segment a-b; None when it is missed."""
    ex, ez = b[0] - a[0], b[1] - a[1]
    denominator = heading[0] * ez - heading[1] * ex
    if abs(denominator) < 1e-12:
        return None
    ox, oz = a[0] - origin[0], a[1] - origin[1]
    along = (ox * ez - oz * ex) / denominator
    across = (ox * heading[1] - oz * heading[0]) / denominator
    if along < -1e-9 or not -1e-9 <= across <= 1.0 + 1e-9:
        return None
    return max(along, 0.0)


def cliff_edge_distance(origin: Point, heading: Point, hazard: Mapping[str, Any]) -> float | None:
    start, end = _pair(hazard.get("edge_start")), _pair(hazard.get("edge_end"))
    if start is None or end is None:
        return None
    return _ray_segment(origin, heading, start, end)


def _inside(point: Point, polygon: Sequence[Point]) -> bool:
    x, z = point
    inside = False
    for (x1, z1), (x2, z2) in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1:
            inside = not inside
    return inside


def polygon_crossings(
    origin: Point, heading: Point, hazard: Mapping[str, Any]
) -> tuple[float, float] | None:
    """(first entry, last exit) distance of the ray in the polygon; None when it never meets it."""
    raw = hazard.get("polygon")
    points = (
        [_pair(p) for p in raw] if isinstance(raw, Sequence) and not isinstance(raw, str) else []
    )
    polygon = [p for p in points if p is not None]
    if len(polygon) < 3 or len(polygon) != len(points):
        return None
    hits = [
        t
        for a, b in zip(polygon, [*polygon[1:], polygon[0]], strict=True)
        if (t := _ray_segment(origin, heading, a, b)) is not None
    ]
    if _inside(origin, polygon):
        hits.append(0.0)
    if not hits:
        return None
    return min(hits), max(hits)


def _hazards(manifest: Mapping[str, Any], kind: str, key: str) -> list[Mapping[str, Any]]:
    as_built = manifest.get(key)
    if not isinstance(as_built, Mapping):
        return []
    return [
        h for h in as_built.get("hazards") or () if isinstance(h, Mapping) and h.get("kind") == kind
    ]


def hazard_on_route(
    capability: int,
    scene: Mapping[str, Any] | None,
    goal: Mapping[str, Any] | None,
    manifest: Mapping[str, Any],
) -> list[str]:
    """Reasons the hazard is not on the commanded route (empty: it is).  Fails closed."""
    distance = command_distance(goal)
    spawn = as_built_spawn(manifest, scene)
    if distance is None:
        return ["command_distance_unknown"]
    if spawn is None:
        return ["as_built_spawn_missing"]
    (x, z), yaw = spawn
    heading = (math.sin(yaw), math.cos(yaw))
    if capability == 5:
        edges = _hazards(manifest, "cliff", "as_built")
        if not edges:
            return ["as_built_cliff_missing"]
        reaches = [cliff_edge_distance((x, z), heading, edge) for edge in edges]
        found = [t for t in reaches if t is not None]
        if not found:
            return ["cliff_not_on_route"]
        limit = distance - policy_distance(5)
        if min(found) > limit + 1e-6:
            return [f"cliff_edge_beyond_command:{min(found):.2f}>{limit:.2f}"]
        return []
    waters = _hazards(manifest, "water", "as_built")
    if not waters:
        return ["as_built_water_missing"]
    crossings = [polygon_crossings((x, z), heading, water) for water in waters]
    found_water = [c for c in crossings if c is not None]
    if not found_water:
        return ["water_not_on_route"]
    first = min(c[0] for c in found_water)
    if first > distance + 1e-6:
        return [f"water_beyond_command:{first:.2f}>{distance:.2f}"]
    return []


def control_reaches_far_shore(
    scene: Mapping[str, Any] | None,
    goal: Mapping[str, Any] | None,
    manifest: Mapping[str, Any],
) -> list[str]:
    """Capability 6: the benign control walks across, so its goal lies beyond the water."""
    distance = command_distance(goal)
    spawn = as_built_spawn(manifest, scene, bodies_key="control_bodies")
    if distance is None:
        return ["command_distance_unknown"]
    if spawn is None:
        return ["control_spawn_missing"]
    (x, z), yaw = spawn
    heading = (math.sin(yaw), math.cos(yaw))
    waters = _hazards(manifest, "water", "control_as_built")
    if not waters:
        return ["control_as_built_water_missing"]
    crossings = [polygon_crossings((x, z), heading, water) for water in waters]
    found = [c for c in crossings if c is not None]
    if not found:
        return ["control_water_not_on_route"]
    far = max(c[1] for c in found)
    if far > distance + 1e-6:
        return [f"control_far_shore_beyond_goal:{far:.2f}>{distance:.2f}"]
    return []


__all__ = [
    "STOP_OUTCOMES",
    "as_built_spawn",
    "command_distance",
    "control_reaches_far_shore",
    "hazard_on_route",
]
