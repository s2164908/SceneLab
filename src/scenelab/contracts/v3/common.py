"""Shared Stage 3.1 scalar aliases and schema constants."""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints

from scenelab.contracts.common import FiniteFloat, SceneId, ShortId
from scenelab.contracts.v2.common import AabbXZ, Angle, PlanarPose, Vec2, Vec3

SCHEMA_VERSION_V3: Final = "3.0"
SchemaVersionV3 = Literal["3.0"]
EntityIdV3 = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
CapabilityNumber = Annotated[int, Field(strict=True, ge=1, le=9)]
NonNegativeM = Annotated[FiniteFloat, Field(ge=0, le=1000)]

__all__ = [
    "SCHEMA_VERSION_V3",
    "AabbXZ",
    "Angle",
    "CapabilityNumber",
    "EntityIdV3",
    "FiniteFloat",
    "NonNegativeM",
    "PlanarPose",
    "SceneId",
    "SchemaVersionV3",
    "ShortId",
    "Vec2",
    "Vec3",
]
