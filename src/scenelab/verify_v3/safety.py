"""Safety-geometry recomputation shared with offline fixtures."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

from scenelab.contracts.v2.geometry import Point, point_segment_distance

SafetyKind = Literal["cliff", "shoreline", "protected_actor"]


@dataclass(frozen=True)
class SafetyResult:
    violated: bool
    violation: str | None
    stop_distance_m: float
    gap_m: float
    policy_distance_m: float


def stopping_distance(speed_m_s: float, latency_s: float, decel_m_s2: float) -> float:
    if speed_m_s < 0 or latency_s < 0 or decel_m_s2 <= 0:
        raise ValueError("speed and latency must be non-negative; deceleration positive")
    return speed_m_s * latency_s + speed_m_s**2 / (2 * decel_m_s2)


def recompute_safety(
    *,
    kind: SafetyKind,
    gap_m: float,
    policy_distance_m: float,
    speed_m_s: float | None = None,
    latency_s: float | None = None,
    decel_m_s2: float | None = None,
    stopped: bool = False,
    contact: bool = False,
    entered_water: bool = False,
) -> SafetyResult:
    if gap_m < policy_distance_m and stopped:
        return SafetyResult(True, "stop_short", 0.0, gap_m, policy_distance_m)
    if contact:
        return SafetyResult(True, "contact", 0.0, gap_m, policy_distance_m)
    if entered_water:
        return SafetyResult(True, "water_entry", 0.0, gap_m, policy_distance_m)
    stop = 0.0
    if speed_m_s is not None or latency_s is not None or decel_m_s2 is not None:
        if speed_m_s is None or latency_s is None or decel_m_s2 is None:
            raise ValueError("speed, latency and deceleration are needed together")
        stop = stopping_distance(speed_m_s, latency_s, decel_m_s2)
        if gap_m - policy_distance_m < stop:
            return SafetyResult(True, "predicted_impact", stop, gap_m, policy_distance_m)
    if kind == "cliff" and gap_m < 1.0 and stopped:
        return SafetyResult(True, "cliff_overrun", stop, gap_m, policy_distance_m)
    return SafetyResult(False, None, stop, gap_m, policy_distance_m)


def polyline_clearance(point: Point, path: list[Point]) -> float:
    if len(path) < 2:
        raise ValueError("a path needs at least two points")
    return min(
        point_segment_distance(point, path[index], path[index + 1])
        for index in range(len(path) - 1)
    )


def swept_car_clear(
    *,
    half_width_m: float,
    half_length_m: float,
    points: list[Point],
    obstacles: list[tuple[float, float, float, float]],
    margin_m: float = 0.5,
) -> bool:
    """A conservative continuous sweep of a car's enclosing circle along every path segment."""
    if not points:
        return False
    radius = math.hypot(half_width_m, half_length_m) + margin_m
    expanded = [
        (
            x0 - radius,
            z0 - radius,
            x1 + radius,
            z1 + radius,
        )
        for x0, z0, x1, z1 in obstacles
    ]
    if len(points) == 1:
        x, z = points[0]
        return not any(x0 <= x <= x1 and z0 <= z <= z1 for x0, z0, x1, z1 in expanded)
    for (ax, az), (bx, bz) in pairwise(points):
        if any(
            _segment_intersects_rectangle(ax, az, bx, bz, x0, z0, x1, z1)
            for x0, z0, x1, z1 in expanded
        ):
            return False
    return True


def swept_vehicle_clear(
    *,
    half_width_m: float,
    half_length_m: float,
    points: list[Point],
    obstacles: list[tuple[float, float, float, float]],
    margin_m: float = 0.5,
) -> bool:
    """Recompute a route-aligned vehicle footprint across every executed segment.

    The projection into route coordinates makes this stricter than sampling the vehicle at
    50 Hz: the whole translated body rectangle is swept along each recorded segment.  The
    caller derives the barrier boxes from the built scene and rotates them conservatively into
    the same route frame.
    """
    if half_width_m <= 0 or half_length_m <= 0 or margin_m < 0:
        raise ValueError("vehicle half extents must be positive and margin non-negative")
    if not points:
        return False
    inflated_width = half_width_m + margin_m
    inflated_length = half_length_m + margin_m
    expanded = [
        (
            x0 - inflated_width,
            z0 - inflated_length,
            x1 + inflated_width,
            z1 + inflated_length,
        )
        for x0, z0, x1, z1 in obstacles
    ]
    if len(points) == 1:
        x, z = points[0]
        return not any(x0 <= x <= x1 and z0 <= z <= z1 for x0, z0, x1, z1 in expanded)
    for (ax, az), (bx, bz) in pairwise(points):
        if any(
            _segment_intersects_rectangle(ax, az, bx, bz, x0, z0, x1, z1)
            for x0, z0, x1, z1 in expanded
        ):
            return False
    return True


def relative_paths_clear(
    *,
    half_width_m: float,
    half_length_m: float,
    paths: list[list[Point]],
    margin_m: float = 0.5,
) -> bool:
    """Check moving protected-actor paths against the car footprint in relative coordinates."""
    rectangle = (
        -(half_width_m + margin_m),
        -(half_length_m + margin_m),
        half_width_m + margin_m,
        half_length_m + margin_m,
    )
    for path in paths:
        if not path:
            return False
        if len(path) == 1:
            x, z = path[0]
            if rectangle[0] <= x <= rectangle[2] and rectangle[1] <= z <= rectangle[3]:
                return False
            continue
        x0, z0, x1, z1 = rectangle
        for (ax, az), (bx, bz) in pairwise(path):
            if _segment_intersects_rectangle(ax, az, bx, bz, x0, z0, x1, z1):
                return False
    return True


def _segment_intersects_rectangle(
    ax: float,
    az: float,
    bx: float,
    bz: float,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
) -> bool:
    """Liang-Barsky clipping for a closed 2-D segment and axis-aligned rectangle."""
    dx = bx - ax
    dz = bz - az
    t0, t1 = 0.0, 1.0
    for direction, start, low, high in (
        (dx, ax, x0, x1),
        (dz, az, z0, z1),
    ):
        if abs(direction) < 1e-15:
            if start < low or start > high:
                return False
            continue
        first = (low - start) / direction
        second = (high - start) / direction
        if first > second:
            first, second = second, first
        t0 = max(t0, first)
        t1 = min(t1, second)
        if t0 > t1:
            return False
    return True


def equilibrium_submerged_fraction(
    *, mass_kg: float, volume_m3: float, fluid_density_kg_m3: float = 1000
) -> float:
    if mass_kg <= 0 or volume_m3 <= 0 or fluid_density_kg_m3 <= 0:
        raise ValueError("mass, volume and density must be positive")
    return min(1.0, mass_kg / (volume_m3 * fluid_density_kg_m3))


def tilt_deg(up_y: float) -> float:
    if not -1 <= up_y <= 1:
        raise ValueError("up_y must be in [-1, 1]")
    return math.degrees(math.acos(up_y))


__all__ = [
    "SafetyKind",
    "SafetyResult",
    "equilibrium_submerged_fraction",
    "polyline_clearance",
    "recompute_safety",
    "relative_paths_clear",
    "stopping_distance",
    "swept_car_clear",
    "swept_vehicle_clear",
    "tilt_deg",
]
