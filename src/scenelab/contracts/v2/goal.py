"""``GoalSpec`` v2 (03 §7.1 to 7.2; 05 §10.3): the frozen task, with relations, protected ids,
dynamic requirements and scenario obligations.

A GoalSpec is compiled once per task, reviewed and frozen for every cell.  Its entity ids are binding
names: a GoalSpec that names ``cart_01`` requires the scene's object ``cart_01``.  The obligations are
checked from telemetry by the verifier (backlog item S3-B10); this module only fixes their fields.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictBool
from scenelab.contracts.v2.common import (
    EPISODE_S,
    SUN,
    AabbXZ,
    CatalogueId,
    EntityId,
    Pose,
    SchemaVersionV2,
)
from scenelab.contracts.v2.scene import Family, RobotPrefab

TestProfile = Literal["room/jackal", "room/humanoid", "yard/jackal", "yard/humanoid", "pipe_v1"]
FAMILY_OF_PROFILE: Final[dict[str, str]] = {
    "room/jackal": "apartment_v1",
    "room/humanoid": "apartment_v1",
    "yard/jackal": "street_yard_v1",
    "yard/humanoid": "street_yard_v1",
    "pipe_v1": "pipe_v1",
}
PREFAB_OF_PROFILE: Final[dict[str, str | None]] = {
    "room/jackal": "jackal_ab_v1",
    "room/humanoid": "humanoid_kin_v1",
    "yard/jackal": "jackal_ab_v1",
    "yard/humanoid": "humanoid_kin_v1",
    "pipe_v1": None,
}

# Template-owned measurement cameras per family (05 §4.2 to 4.4, §12.1).
CameraName = Literal[
    "room_fixed",
    "doorway_fixed",
    "yard_fixed",
    "gate_fixed",
    "chase",
    "interior_fixed",
    "exterior_fixed",
]
CAMERAS_OF_FAMILY: Final[dict[str, tuple[str, ...]]] = {
    "apartment_v1": ("room_fixed", "doorway_fixed", "chase"),
    "street_yard_v1": ("yard_fixed", "gate_fixed", "chase"),
    "pipe_v1": ("chase", "interior_fixed", "exterior_fixed"),
}
# The family's shadow-reference camera (probe stream B).
SHADOW_CAMERA_OF_FAMILY: Final[dict[str, str]] = {
    "apartment_v1": "doorway_fixed",
    "street_yard_v1": "yard_fixed",
}

EntityCollection = Literal[
    "objects", "robots", "lights", "rooms", "openings", "features", "zones", "motifs"
]
SubjectId = EntityId  # an entity id, or ``sun`` where a light is meant


class RequiredEntity(ContractModel):
    """``H.required_entities``: the scene must keep this id in this collection (no repair by
    deletion).  An empty ``asset_ids`` accepts any admitted asset."""

    kind: Literal["required_entity"]
    id: EntityId
    collection: EntityCollection
    asset_ids: Annotated[list[CatalogueId], Field(max_length=16)] = Field(default_factory=list)


HardConstraint = Annotated[RequiredEntity, Field(discriminator="kind")]


class RelationParams(ContractModel):
    max_distance_m: Annotated[FiniteFloat, Field(ge=0, le=50)] | None = None
    max_angle_deg: Annotated[FiniteFloat, Field(ge=0, le=180)] | None = None
    min_clearance_m: Annotated[FiniteFloat, Field(ge=0, le=5)] | None = None


# The collections each subject of a relation may come from (a, b and, for ``between``, c): H.goal_relations
# measures objects, robots and shell features at t = 0 (verify_v2/relations.py); a relation naming a light,
# room, opening, zone or motif has no geometry rule and is refused at validation (the manager, 22 Oct,
# design judgment: a GoalSpec is authored, so the fault belongs to it, not to every candidate's gate).
RELATION_SUBJECTS: Final[dict[str, tuple[tuple[str, ...], ...]]] = {
    "on": (("objects",), ("objects", "features")),
    "near": (("objects", "robots", "features"), ("objects", "robots", "features")),
    "facing": (("objects", "robots"), ("objects", "robots", "features")),
    "between": (
        ("objects", "robots"),
        ("objects", "robots", "features"),
        ("objects", "robots", "features"),
    ),
    "clear_path": (("objects", "robots", "features"), ("objects", "robots", "features")),
}


class Relation(ContractModel):
    """``on``: a rests on b; ``near``: within ``max_distance_m``; ``facing``: a's forward axis
    points at b within ``max_angle_deg``; ``between``: a lies between b and c;
    ``clear_path``: a robot route from a to b keeps ``min_clearance_m``."""

    kind: Literal["on", "near", "facing", "between", "clear_path"]
    a: EntityId
    b: EntityId
    c: EntityId | None = None
    params: RelationParams = Field(default_factory=RelationParams)

    @model_validator(mode="after")
    def _params_for_kind(self) -> Relation:
        need = {
            "near": "max_distance_m",
            "facing": "max_angle_deg",
            "clear_path": "min_clearance_m",
        }.get(self.kind)
        if need is not None and getattr(self.params, need) is None:
            raise ValueError(f"relation {self.kind!r} needs params.{need}")
        if (self.kind == "between") != (self.c is not None):
            raise ValueError("c is set for 'between' relations only")
        return self


class ArrivalRequirement(ContractModel):
    kind: Literal["arrival"]
    robot_id: EntityId
    within_s: Annotated[FiniteFloat, Field(gt=0, le=EPISODE_S)]


class LightFixedRequirement(ContractModel):
    kind: Literal["light_fixed"]
    light_ids: Annotated[list[SubjectId], Field(min_length=1, max_length=9)]


class ShadowVisibleRequirement(ContractModel):
    kind: Literal["shadow_visible"]
    subject_ids: Annotated[list[EntityId], Field(min_length=1, max_length=8)]
    camera: CameraName


DynamicRequirement = Annotated[
    ArrivalRequirement | LightFixedRequirement | ShadowVisibleRequirement,
    Field(discriminator="kind"),
]


# --- scenario obligations (hard gates inside DVC; 03 §7.2, 05 §10.3) ----------------------------
class ObMoveParams(ContractModel):
    robot_id: EntityId


class ObMove(ContractModel):
    """Each requested mover keeps ``motion.kind != none`` and its swept box comes within the
    robot-corridor half-width of the executed robot path at some time."""

    id: Literal["OB-MOVE"]
    subject_ids: Annotated[list[EntityId], Field(min_length=1, max_length=8)]
    params: ObMoveParams


class ObProxParams(ContractModel):
    robot_id: EntityId
    max_distance_m: Annotated[FiniteFloat, Field(ge=0, le=5)]
    min_count: Annotated[int, Field(strict=True, ge=1, le=16)]


class ObProx(ContractModel):
    """The executed path comes within ``max_distance_m`` of at least ``min_count`` subjects.
    A requested shell feature is a subject with distance 0 (the path crosses its footprint)."""

    id: Literal["OB-PROX"]
    subject_ids: Annotated[list[EntityId], Field(min_length=1, max_length=16)]
    params: ObProxParams

    @model_validator(mode="after")
    def _count(self) -> ObProx:
        if self.params.min_count > len(self.subject_ids):
            raise ValueError("min_count exceeds the number of subjects")
        return self


class SunPose(ContractModel):
    azimuth_deg: Annotated[FiniteFloat, Field(ge=0, lt=360)]
    elevation_deg: Annotated[FiniteFloat, Field(ge=0, le=90)]


class ObLightParams(ContractModel):
    light_poses: Annotated[dict[EntityId, Pose], Field(max_length=8)] = Field(default_factory=dict)
    sun: SunPose | None = None


class ObLight(ContractModel):
    """Prompt-placed lights stay within the tolerances of their GoalSpec pose at t = 0 (the
    tolerances are the ``test_profile`` registry's; 0.05 m and 2 degrees in the plan).  Subjects
    are light ids and ``sun``; each has a pose in ``params``."""

    id: Literal["OB-LIGHT"]
    subject_ids: Annotated[list[SubjectId], Field(min_length=1, max_length=9)]
    params: ObLightParams

    @model_validator(mode="after")
    def _poses_for_subjects(self) -> ObLight:
        lights = {s for s in self.subject_ids if s != SUN}
        if lights != set(self.params.light_poses):
            raise ValueError("params.light_poses must give a pose for exactly the light subjects")
        if (SUN in self.subject_ids) != (self.params.sun is not None):
            raise ValueError("params.sun is set exactly when 'sun' is a subject")
        return self


class ObShadowParams(ContractModel):
    camera: CameraName


class ObShadow(ContractModel):
    """Requested sun shadows of the subjects are visible in ``camera`` (the family's stream-B
    camera or ``chase``); hard only if DM1a is promoted, otherwise soft and outside DVC."""

    id: Literal["OB-SHADOW"]
    subject_ids: Annotated[list[EntityId], Field(min_length=1, max_length=8)]
    params: ObShadowParams


class ObRobotParams(ContractModel):
    prefab_id: RobotPrefab
    start_region: AabbXZ
    goal_region: AabbXZ
    payload_required: StrictBool  # proposed extension (05 §10.3): a requested payload stays > 0 kg


class ObRobot(ContractModel):
    """Robot type, start region and goal region unchanged."""

    id: Literal["OB-ROBOT"]
    subject_ids: Annotated[list[EntityId], Field(min_length=1, max_length=1)]
    params: ObRobotParams


Obligation = Annotated[ObMove | ObProx | ObLight | ObShadow | ObRobot, Field(discriminator="id")]


class FeatureRange(ContractModel):
    """The writable range of a protected shell feature's height or slope (05 §10.3: lowering a
    0.12 m curb stays a legitimate repair; deleting it does not)."""

    min: FiniteFloat
    max: FiniteFloat

    @model_validator(mode="after")
    def _ordered(self) -> FeatureRange:
        if self.max < self.min:
            raise ValueError("max must be >= min")
        return self


class GoalSpec(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    goal_id: uuid.UUID
    family: Family
    prompt_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    hard_constraints: Annotated[list[HardConstraint], Field(max_length=32)] = Field(
        default_factory=list
    )
    relations: Annotated[list[Relation], Field(max_length=32)] = Field(default_factory=list)
    protected_ids: Annotated[list[EntityId], Field(max_length=32)] = Field(default_factory=list)
    # Height (threshold, curb) or slope (ramp) range of each protected feature.
    protected_feature_ranges: Annotated[dict[EntityId, FeatureRange], Field(max_length=16)] = Field(
        default_factory=dict
    )
    dynamic_requirements: Annotated[list[DynamicRequirement], Field(max_length=16)] = Field(
        default_factory=list
    )
    obligations: Annotated[list[Obligation], Field(min_length=1, max_length=16)]
    test_profile: TestProfile
    required_views: Annotated[list[CameraName], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def _consistent(self) -> GoalSpec:
        if FAMILY_OF_PROFILE[self.test_profile] != self.family:
            raise ValueError(
                f"test_profile {self.test_profile!r} is not for family {self.family!r}"
            )
        cameras = CAMERAS_OF_FAMILY[self.family]
        for cam in self.required_views:
            if cam not in cameras:
                raise ValueError(f"camera {cam!r} is not a {self.family} camera")
        if len(set(self.required_views)) != len(self.required_views):
            raise ValueError("required_views must not repeat a camera")
        if len(set(self.protected_ids)) != len(self.protected_ids):
            raise ValueError("protected_ids must not repeat an id")
        for fid in self.protected_feature_ranges:
            if fid not in self.protected_ids:
                raise ValueError(f"feature {fid!r} has a range but is not protected")
        robots = [o for o in self.obligations if isinstance(o, ObRobot)]
        if len(robots) != 1:
            raise ValueError("a GoalSpec has exactly one OB-ROBOT obligation")
        prefab = PREFAB_OF_PROFILE[self.test_profile]
        if prefab is not None and robots[0].params.prefab_id != prefab:
            raise ValueError(
                f"OB-ROBOT prefab {robots[0].params.prefab_id!r} does not match test_profile "
                f"{self.test_profile!r}"
            )
        for ob in self.obligations:
            if isinstance(ob, ObShadow) and ob.params.camera not in (
                SHADOW_CAMERA_OF_FAMILY.get(self.family),
                "chase",
            ):
                raise ValueError("OB-SHADOW names the family's stream-B camera or 'chase'")
        return self

    def robot_obligation(self) -> ObRobot:
        return next(o for o in self.obligations if isinstance(o, ObRobot))
