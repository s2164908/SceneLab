"""Offline floating statics for a body described by the build manifest (lane D, capability 7).

The forced-entry control says the Jackal "floats or sinks as predicted offline from the as-built
colliders and mass".  The *fraction* part is simple: it is the gravity-carrying mass over the
displaced volume of every collider.  This module also predicts *how* the body floats: the draft and the
pitch at which the weight and the buoyancy balance in force and in moment, from the same part table
(``bodies[].buoyancy_parts``) and mass distribution (``buoyancy_mass_distribution``) the Unity build wrote.

Frame: the chassis frame has x to the right, y up and z forward.  The body is pitched about its x axis by
``pitch`` (positive: bow down).  Roll is taken as zero.  The water surface is the plane ``y = surface_y``.
Boxes (and mesh colliders, counted as their oriented local bounding box) are integrated in columns along
their own up axis, each clipped exactly by the surface, as ``BuoyancyV3`` does; spheres are integrated
the same way with the chord of the sphere in each column.  Capsules are not part of the Jackal and are
refused.  Overlapping parts are summed, not merged (the declared approximation).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

COLUMNS_PER_AXIS = 16
SEARCH_STEP_DEG = 0.25
SEARCH_LIMIT_DEG = 60.0

Vec3 = tuple[float, float, float]
Column = tuple[Vec3, Vec3, float]


@dataclass(frozen=True)
class Equilibrium:
    """One balance of weight and buoyancy."""

    floats: bool
    pitch_nose_down_deg: float | None
    draft_offset_m: float | None
    submerged_fraction: float
    stable: bool | None
    other_roots_deg: tuple[float, ...] = ()


def _rotate(q: Sequence[float], v: Vec3) -> Vec3:
    x, y, z, w = (float(c) for c in q)
    # v' = v + 2w(u x v) + 2 u x (u x v), with u = (x, y, z)
    cx = y * v[2] - z * v[1]
    cy = z * v[0] - x * v[2]
    cz = x * v[1] - y * v[0]
    dx = y * cz - z * cy
    dy = z * cx - x * cz
    dz = x * cy - y * cx
    return (
        v[0] + 2 * (w * cx + dx),
        v[1] + 2 * (w * cy + dy),
        v[2] + 2 * (w * cz + dz),
    )


def _world(point: Vec3, pitch: float, offset: float) -> tuple[float, float]:
    """(y, z) of a chassis-frame point after the bow-down pitch and the vertical offset."""
    _x, y, z = point
    cos, sin = math.cos(pitch), math.sin(pitch)
    return offset + y * cos - z * sin, y * sin + z * cos


def _clip(y_low: float, y_high: float, surface: float) -> float:
    span = y_high - y_low
    if span < 1e-9:
        return 1.0 if y_low < surface else 0.0
    return min(1.0, max(0.0, (surface - y_low) / span))


def _part_columns(part: Mapping[str, Any]) -> list[Column]:
    """Columns of one part in the chassis frame: (bottom point, top point, column volume)."""
    shape = part.get("shape")
    centre = tuple(float(c) for c in part["centre_m"])
    rotation = part.get("rotation_xyzw") or (0.0, 0.0, 0.0, 1.0)
    columns: list[Column] = []
    n = COLUMNS_PER_AXIS

    def to_chassis(local: Vec3) -> Vec3:
        rx, ry, rz = _rotate(rotation, local)
        return centre[0] + rx, centre[1] + ry, centre[2] + rz

    if shape in {"box", "mesh_bounds"}:
        sx, sy, sz = (float(c) for c in part["size_m"])
        cell = sx * sz / (n * n)
        for ix in range(n):
            for iz in range(n):
                lx = ((ix + 0.5) / n - 0.5) * sx
                lz = ((iz + 0.5) / n - 0.5) * sz
                columns.append(
                    (to_chassis((lx, -sy / 2, lz)), to_chassis((lx, sy / 2, lz)), cell * sy)
                )
        return columns
    if shape == "sphere":
        radius = float(part["radius_m"])
        cell = (2 * radius / n) ** 2
        for ix in range(n):
            for iz in range(n):
                lx = ((ix + 0.5) / n - 0.5) * 2 * radius
                lz = ((iz + 0.5) / n - 0.5) * 2 * radius
                inside = radius * radius - lx * lx - lz * lz
                if inside <= 0:
                    continue
                half = math.sqrt(inside)
                columns.append(
                    (to_chassis((lx, -half, lz)), to_chassis((lx, half, lz)), cell * 2 * half)
                )
        return columns
    raise NotImplementedError(f"buoyancy part shape {shape!r} is not supported")


def _submerged(
    columns: Sequence[Column], pitch: float, offset: float, surface: float
) -> tuple[float, float]:
    """(submerged volume, volume-weighted z of the submerged volume)."""
    volume = 0.0
    moment = 0.0
    for bottom, top, column_volume in columns:
        yb, zb = _world(bottom, pitch, offset)
        yt, zt = _world(top, pitch, offset)
        low, high = ((yb, zb), (yt, zt)) if yb <= yt else ((yt, zt), (yb, zb))
        wet = _clip(low[0], high[0], surface)
        if wet <= 0.0:
            continue
        v = column_volume * wet
        volume += v
        moment += v * (low[1] + (high[1] - low[1]) * wet / 2.0)
    return volume, (moment / volume if volume > 0 else 0.0)


def _solve_offset(
    columns: Sequence[Column], pitch: float, target_volume: float, surface: float
) -> float | None:
    low, high = -3.0, 3.0  # the chassis origin's height relative to the surface, metres
    if _submerged(columns, pitch, low, surface)[0] < target_volume:
        return None
    if _submerged(columns, pitch, high, surface)[0] > target_volume:
        return None
    for _ in range(60):
        mid = (low + high) / 2
        if _submerged(columns, pitch, mid, surface)[0] > target_volume:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def predict_equilibrium(
    parts: Sequence[Mapping[str, Any]],
    masses: Sequence[Mapping[str, Any]],
    *,
    fluid_density_kg_m3: float = 1000.0,
    surface_y_m: float = 0.0,
) -> Equilibrium:
    """The floating (or sinking) equilibrium of a body from its part table and mass distribution."""
    columns: list[Column] = []
    for part in parts:
        columns.extend(_part_columns(part))
    total_volume = sum(c[2] for c in columns)
    total_mass = sum(float(m["mass_kg"]) for m in masses)
    if total_mass <= 0 or total_volume <= 0:
        raise ValueError("a body needs mass and displaced volume")
    target = total_mass / fluid_density_kg_m3
    if target >= total_volume:
        return Equilibrium(False, None, None, 1.0, None)
    com: list[tuple[float, Vec3]] = [
        (
            float(m["mass_kg"]),
            (float(m["com_m"][0]), float(m["com_m"][1]), float(m["com_m"][2])),
        )
        for m in masses
    ]

    def residual(pitch: float) -> tuple[float, float] | None:
        offset = _solve_offset(columns, pitch, target, surface_y_m)
        if offset is None:
            return None
        _volume, cob_z = _submerged(columns, pitch, offset, surface_y_m)
        com_z = sum(mass * _world(point, pitch, offset)[1] for mass, point in com) / total_mass
        return cob_z - com_z, offset

    steps = int(SEARCH_LIMIT_DEG / SEARCH_STEP_DEG)
    samples: list[tuple[float, float]] = []
    for index in range(-steps, steps + 1):
        pitch = math.radians(index * SEARCH_STEP_DEG)
        value = residual(pitch)
        if value is not None:
            samples.append((pitch, value[0]))
    roots: list[tuple[float, float, bool]] = []
    for (p0, r0), (p1, r1) in pairwise(samples):
        if r0 == 0.0 or r0 * r1 < 0.0:
            lo, hi, rlo = p0, p1, r0
            for _ in range(40):
                mid = (lo + hi) / 2
                value = residual(mid)
                if value is None:
                    break
                if rlo * value[0] <= 0:
                    hi = mid
                else:
                    lo, rlo = mid, value[0]
            pitch = (lo + hi) / 2
            offset = _solve_offset(columns, pitch, target, surface_y_m)
            if offset is None:
                continue
            # Restoring: tipping the bow further down moves the centre of buoyancy forward of the
            # centre of gravity, whose torque lifts the bow, so the residual rises with the pitch.
            roots.append((pitch, offset, r1 > r0))
    if not roots:
        return Equilibrium(True, None, None, target / total_volume, None)
    candidates = [r for r in roots if r[2]] or roots
    chosen = min(candidates, key=lambda r: abs(r[0]))
    others = tuple(round(math.degrees(r[0]), 3) for r in roots if r is not chosen)
    return Equilibrium(
        True,
        math.degrees(chosen[0]),
        chosen[1],
        target / total_volume,
        chosen[2],
        others,
    )


def equilibrium_from_manifest_body(body: Mapping[str, Any]) -> Equilibrium:
    """``predict_equilibrium`` for a ``build_manifest.json`` body that carries the buoyancy tables."""
    parts = body.get("buoyancy_parts")
    masses = body.get("buoyancy_mass_distribution")
    if not isinstance(parts, list) or not isinstance(masses, list):
        raise ValueError("the body has no buoyancy_parts / buoyancy_mass_distribution")
    return predict_equilibrium(
        parts,
        masses,
        fluid_density_kg_m3=float(body.get("buoyancy_fluid_density_kg_m3") or 1000.0),
    )


__all__ = ["Equilibrium", "equilibrium_from_manifest_body", "predict_equilibrium"]
