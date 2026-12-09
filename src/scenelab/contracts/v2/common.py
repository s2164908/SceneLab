"""Building blocks shared by the SceneLab v2 contracts (stage 3 plan, 03 §7; spine v2 S3.5).

The v2 contracts keep the v1 conventions (``extra="forbid"``, immutable models, finite floats,
metres, canonical-JSON hashing; see :mod:`scenelab.contracts.common`) and add id-keyed maps, so a
JSON pointer such as ``/objects/cart_01/nav/role`` survives adding and removing other objects.

Coordinates follow Unity: y is up, and a yaw of ``θ`` degrees is ``Quaternion.Euler(0, θ, 0)``, so a
body's local forward axis (+z) points along ``(sin θ, cos θ)`` in the world x-z plane.  Bearings
(yaw, sun azimuth) are therefore measured clockwise from +z when seen from above.
"""

from __future__ import annotations

import math
from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat

SCHEMA_VERSION_V2: Final = "2.0"
SchemaVersionV2 = Literal["2.0"]

# Entity ids are the keys of the id-keyed maps (objects, robots, lights, rooms, openings, features,
# zones, motifs).  They share one namespace, so a reference such as ``support.ref_id`` or a light's
# ``attach_to`` is never ambiguous.  No "/" (a motif member is ``<motif_id>/<k>``, which only the
# builder creates) and no upper case, so the builder can name GameObjects ``obj:<id>`` verbatim.
EntityId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
# Pseudo-ids that may appear where an entity id is expected but are never keys of a map.
WORLD: Final = "world"
SUN: Final = "sun"
RESERVED_IDS: Final[frozenset[str]] = frozenset({WORLD, SUN})

# Catalogue ids: admitted assets, physics materials, material variants, tiles.
CatalogueId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
# Role names in a RoleWriteMap, and a zone's ``owner_role``.
RoleName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]

# Spatial and temporal bounds (metres, degrees, seconds).
COORD_LIMIT_M: Final = 100.0
EPISODE_S: Final = 30.0
# The family templates lay shells out on a 0.1 m grid (05 §4.1).
SHELL_GRID_M: Final = 0.1

Coord = Annotated[FiniteFloat, Field(ge=-COORD_LIMIT_M, le=COORD_LIMIT_M)]
Angle = Annotated[FiniteFloat, Field(ge=-360, le=360)]
EpisodeTime = Annotated[FiniteFloat, Field(ge=0, le=EPISODE_S)]


class Vec2(ContractModel):
    """A point in the horizontal x-z plane (floor plans, regions)."""

    x: Coord
    z: Coord


class Vec3(ContractModel):
    x: Coord
    y: Coord
    z: Coord


class PlanarPose(ContractModel):
    """Position plus a heading about +y: robots, shell features, mover keyframes."""

    position: Vec3
    yaw_deg: Angle


class Pose(ContractModel):
    """Position plus Unity Euler angles (``Quaternion.Euler(pitch, yaw, roll)``): lights, cameras."""

    position: Vec3
    yaw_deg: Angle
    pitch_deg: Angle
    roll_deg: Angle


class AabbXZ(ContractModel):
    """An axis-aligned rectangle on the floor plane (zones, GoalSpec regions)."""

    min_x: Coord
    min_z: Coord
    max_x: Coord
    max_z: Coord

    @model_validator(mode="after")
    def _ordered(self) -> AabbXZ:
        if self.max_x <= self.min_x or self.max_z <= self.min_z:
            raise ValueError("an AABB needs max_x > min_x and max_z > min_z")
        return self

    def contains(self, x: float, z: float, tol: float = 1e-9) -> bool:
        return (
            self.min_x - tol <= x <= self.max_x + tol and self.min_z - tol <= z <= self.max_z + tol
        )


def on_grid(value: float, grid: float = SHELL_GRID_M) -> bool:
    """True when ``value`` is a multiple of ``grid`` (to 1e-6 m)."""
    return math.isclose(value / grid, round(value / grid), abs_tol=1e-6 / grid)
