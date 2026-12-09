"""Water physics are world constants, not the candidate's choice (S1 loophole review H3, 30 Oct).

The scene contract lets a candidate set ``buoyancy.fluid_density_kg_m3`` (1-2000) and the two drags
(0-100), and the builder, ``derive_forced_entry_scene`` and the verifier's offline prediction all used the
scene's own density: a sinking cap 7 variant declaring a density of 2000 then floated "as predicted", and a
density of 1 sank anything "as predicted".  The lock's ``water_physics`` table holds the nominal values:

* the verifier predicts with the lock's density, never the scene's;
* when buoyancy is enabled, the scene's density and drags must equal the lock's, and the density the build
  recorded for each buoyant body (``buoyancy_fluid_density_kg_m3``) must too; a build that recorded none
  fails (there is nothing to compare).

The drags are not recorded by the build, so for them the scene bytes are the evidence.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from scenelab.stage31.lock import THRESHOLDS

FLOAT_TOLERANCE = 1e-6
KEYS = ("fluid_density_kg_m3", "linear_drag", "angular_drag")


def nominal() -> Mapping[str, float]:
    table = THRESHOLDS["water_physics"]
    assert isinstance(table, Mapping)
    return {key: float(table[key]) for key in KEYS}


def nominal_density() -> float:
    return nominal()["fluid_density_kg_m3"]


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def water_physics_failures(
    scene: Mapping[str, Any] | None,
    bodies: Sequence[Mapping[str, Any]] | None,
) -> list[str]:
    """Differences from the lock's nominal water physics (empty: nominal or buoyancy off)."""
    buoyancy = (scene or {}).get("buoyancy")
    if not isinstance(buoyancy, Mapping) or buoyancy.get("enabled") is not True:
        return []
    failures: list[str] = []
    for key, want in nominal().items():
        got = _number(buoyancy.get(key))
        if got is None:
            failures.append(f"scene.buoyancy.{key}:missing")
        elif abs(got - want) > FLOAT_TOLERANCE:
            failures.append(f"scene.buoyancy.{key}:{got:g}!={want:g}")
    recorded = [
        _number(body.get("buoyancy_fluid_density_kg_m3"))
        for body in bodies or ()
        if isinstance(body, Mapping) and "buoyancy_fluid_density_kg_m3" in body
    ]
    if not recorded:
        failures.append("build.buoyancy_fluid_density_kg_m3:not_recorded")
    for got in recorded:
        if got is None or abs(got - nominal_density()) > FLOAT_TOLERANCE:
            failures.append(f"build.buoyancy_fluid_density_kg_m3:{got}!={nominal_density():g}")
    return failures


__all__ = ["nominal", "nominal_density", "water_physics_failures"]
