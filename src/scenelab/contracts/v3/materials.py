"""Per-part physics materials and the normative rebound pair."""

from __future__ import annotations

from typing import Final, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat

MaterialId = Literal[
    "concrete",
    "asphalt",
    "pvc",
    "steel",
    "aluminium",
    "rubber",
    "wood",
    "water",
]
CombineMode = Literal["average", "minimum", "maximum", "multiply"]
MATERIALS: Final[tuple[str, ...]] = (
    "concrete",
    "asphalt",
    "pvc",
    "steel",
    "aluminium",
    "rubber",
    "wood",
    "water",
)
PARTS_OF_MATERIAL: Final = {
    "concrete": frozenset({"test_pad", "street_kerb"}),
    "asphalt": frozenset({"road"}),
    "pvc": frozenset({"ball"}),
    "steel": frozenset({"pipe", "arm_link"}),
    "aluminium": frozenset({"jackal_chassis"}),
    "rubber": frozenset({"wheel", "gripper_pad"}),
    "wood": frozenset({"furniture_top"}),
    "water": frozenset({"water_volume"}),
}


class PhysicsMaterialV3(ContractModel):
    material_id: MaterialId
    dynamic_friction: FiniteFloat = Field(ge=0, le=2)
    static_friction: FiniteFloat = Field(ge=0, le=2)
    bounciness: FiniteFloat = Field(ge=0, le=1)
    friction_combine: CombineMode = "average"
    bounce_combine: CombineMode = "average"

    @model_validator(mode="after")
    def _friction_order(self) -> PhysicsMaterialV3:
        if self.static_friction < self.dynamic_friction:
            raise ValueError("static_friction cannot be below dynamic_friction")
        return self


class PartMaterial(ContractModel):
    body_id: str
    part_id: str
    material_id: MaterialId
    mass_kg: FiniteFloat = Field(gt=0)


class MaterialPair(ContractModel):
    material_a: MaterialId
    material_b: MaterialId
    restitution: FiniteFloat = Field(ge=0, le=1)
    friction: FiniteFloat = Field(ge=0, le=2)


NORMATIVE_PVC_CONCRETE: Final = MaterialPair(
    material_a="pvc",
    material_b="concrete",
    restitution=0.55,
    friction=0.6,
)


__all__ = [
    "MATERIALS",
    "NORMATIVE_PVC_CONCRETE",
    "PARTS_OF_MATERIAL",
    "CombineMode",
    "MaterialId",
    "MaterialPair",
    "PartMaterial",
    "PhysicsMaterialV3",
]
