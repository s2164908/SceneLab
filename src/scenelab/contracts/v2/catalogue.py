"""The admitted catalogue a SceneSpec v2 is validated against (validation step 4, 03 §7.6).

Objects enter a scene only as admitted catalogue ids; their physics material and material variant
must be admitted too.  The catalogue also carries the template-owned numbers the shared pre-check
needs (asset boxes, robot footprints, the yard tile size).  The real family catalogues are frozen at
W4 (before G2a) after operator admission; ``fixtures/v2/catalogues/`` holds development catalogues
with placeholder sizes until then.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, ShortId
from scenelab.contracts.v2.common import CatalogueId, SchemaVersionV2
from scenelab.contracts.v2.scene import (
    DRIVERS_OF_PREFAB,
    Family,
    NavLayer,
    NavSpec,
    PhysicsSpec,
    RenderSpec,
    RobotDriver,
    RobotPrefab,
)

Size = Annotated[FiniteFloat, Field(gt=0, le=20)]


class AssetBox(ContractModel):
    """Collision-box size at scale 1; the pivot is the bottom centre of the box."""

    x: Size
    y: Size
    z: Size


class CatalogueAsset(ContractModel):
    size_m: AssetBox
    material_variants: Annotated[list[CatalogueId], Field(min_length=1, max_length=16)]
    default_physics: PhysicsSpec
    default_render: RenderSpec
    default_nav: NavSpec
    licence_tier: Literal["tier1", "ucl"]  # KD9: permissive (Tier 1) or Unity Companion (Tier 2)
    # Hinged assets (doors, gates): the hinge axis sits this far along local x from the pivot.
    hinge_offset_x_m: Annotated[FiniteFloat, Field(ge=-5, le=5)] | None = None

    @model_validator(mode="after")
    def _defaults_admitted(self) -> CatalogueAsset:
        if self.default_render.material_variant not in self.material_variants:
            raise ValueError("default_render.material_variant must be one of material_variants")
        return self


class PhysicsMaterialInfo(ContractModel):
    """Template-owned PhysicsMaterial (its friction-combine mode is never writable)."""

    dynamic_friction: Annotated[FiniteFloat, Field(ge=0, le=2)]
    static_friction: Annotated[FiniteFloat, Field(ge=0, le=2)]
    bounciness: Annotated[FiniteFloat, Field(ge=0, le=1)]


class RobotPrefabInfo(ContractModel):
    """Template-owned robot footprint: the straight route corridor of the pre-check has half-width
    ``half_width_m`` + 0.05 m (03 §7.6)."""

    half_width_m: Annotated[FiniteFloat, Field(gt=0, le=1)]
    length_m: Annotated[FiniteFloat, Field(gt=0, le=2)]
    height_m: Annotated[FiniteFloat, Field(gt=0, le=2.5)]
    drivers: Annotated[list[RobotDriver], Field(min_length=1, max_length=4)]


class Catalogue(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    catalogue_id: ShortId
    family: Family
    placeholder: bool  # true for development catalogues whose sizes are not measured yet
    assets: Annotated[dict[CatalogueId, CatalogueAsset], Field(max_length=512)]
    physics_materials: Annotated[dict[CatalogueId, PhysicsMaterialInfo], Field(min_length=1)]
    tiles: Annotated[list[CatalogueId], Field(max_length=256)] = Field(default_factory=list)
    tile_size_m: Annotated[FiniteFloat, Field(gt=0, le=10)] | None = None
    pipe_materials: Annotated[list[CatalogueId], Field(max_length=16)] = Field(default_factory=list)
    robot_prefabs: Annotated[dict[RobotPrefab, RobotPrefabInfo], Field(min_length=1)]
    layers: Annotated[list[NavLayer], Field(min_length=1, max_length=3)]

    @model_validator(mode="after")
    def _consistent(self) -> Catalogue:
        for asset_id, asset in self.assets.items():
            if asset.default_physics.material not in self.physics_materials:
                raise ValueError(f"asset {asset_id!r} defaults to an unadmitted physics material")
        for prefab, info in self.robot_prefabs.items():
            for driver in info.drivers:
                if driver not in DRIVERS_OF_PREFAB[prefab]:
                    raise ValueError(f"driver {driver!r} does not drive prefab {prefab!r}")
        if (self.family == "street_yard_v1") != (self.tile_size_m is not None):
            raise ValueError("tile_size_m is set for the yard family only")
        return self
