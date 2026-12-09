"""``SceneSpec`` v2 (stage 3 plan 03 §7.1; spine v2 S3.5): one typed scene description per candidate.

The C# DTO (backlog item S3-B23) follows these field names verbatim.  This module checks structure
and bounds only (what Pydantic can see inside one document).  Checks that need the catalogue, the
GoalSpec or cross-references between entities live in :mod:`scenelab.contracts.v2.validate`, so
their failures carry the typed codes of 03 §7.3 (``UNKNOWN_ASSET``, ``DANGLING_REFERENCE``, ...).

Units are metres, seconds and degrees.  Poses are world poses at t = 0 (including lights attached
to a moving body: the builder parents them keeping their world pose).
"""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SceneId,
    Seed,
    Sha256Hex,
    ShortId,
    StrictBool,
    StrictInt,
)
from scenelab.contracts.v2.common import (
    RESERVED_IDS,
    SHELL_GRID_M,
    AabbXZ,
    Angle,
    CatalogueId,
    EntityId,
    EpisodeTime,
    PlanarPose,
    Pose,
    RoleName,
    SchemaVersionV2,
    Vec2,
    Vec3,
    on_grid,
)
from scenelab.contracts.v2.geometry import polygon_area, polygon_is_simple

Family = Literal["pipe_v1", "apartment_v1", "street_yard_v1"]
FAMILIES: Final[tuple[str, ...]] = ("pipe_v1", "apartment_v1", "street_yard_v1")
SHELL_KIND_OF_FAMILY: Final[dict[str, str]] = {
    "pipe_v1": "pipe",
    "apartment_v1": "room",
    "street_yard_v1": "yard",
}

# Size limits (design judgment; the Study 2 scenes go up to N = 30 objects, 03 §4.4).
MAX_OBJECTS: Final = 64
MAX_ROBOTS: Final = 2
MAX_LIGHTS: Final = 8
MAX_ROOMS: Final = 8
MAX_OPENINGS: Final = 16
MAX_FEATURES: Final = 16
MAX_ZONES: Final = 8
MAX_MOTIFS: Final = 16
MAX_TILES: Final = 1024
MAX_KEYFRAMES: Final = 64
MAX_WAYPOINTS: Final = 32
MAX_SCENE_JSON_BYTES: Final = 256 * 1024


def _no_reserved_keys(value: dict[str, Any], what: str) -> dict[str, Any]:
    bad = sorted(set(value) & RESERVED_IDS)
    if bad:
        raise ValueError(f"{what} ids {bad} are reserved")
    return value


# --- template reference ------------------------------------------------------------------------
class TemplateRef(ContractModel):
    """Hashes the builder verifies at P0 (template, warm snapshot) and the validator checks
    against the admitted catalogue (``catalogue_sha256``)."""

    template_sha256: Sha256Hex
    library_snapshot_sha256: Sha256Hex
    catalogue_sha256: Sha256Hex


# --- shells ------------------------------------------------------------------------------------
class RoomSpec(ContractModel):
    """A room's floor polygon (vertices on the 0.1 m grid, either winding) and ceiling height."""

    polygon: Annotated[list[Vec2], Field(min_length=3, max_length=32)]
    height_m: Annotated[FiniteFloat, Field(ge=2.2, le=4.0)]

    @field_validator("polygon")
    @classmethod
    def _simple_on_grid(cls, v: list[Vec2]) -> list[Vec2]:
        for i, p in enumerate(v):
            if not (on_grid(p.x) and on_grid(p.z)):
                raise ValueError(f"vertex {i} is not on the {SHELL_GRID_M} m shell grid")
        pts = [(p.x, p.z) for p in v]
        if abs(polygon_area(pts)) < 0.5:
            raise ValueError("room polygon encloses less than 0.5 m^2")
        if not polygon_is_simple(pts):
            raise ValueError("room polygon must be simple (no repeated vertex or crossing edge)")
        return v


class WallRef(ContractModel):
    """A point on a room wall: edge ``edge`` runs from ``polygon[edge]`` to the next vertex, and
    ``offset_m`` is measured along it from its start vertex (to an opening's centre)."""

    room_id: EntityId
    edge: Annotated[StrictInt, Field(ge=0, le=31)]
    offset_m: Annotated[FiniteFloat, Field(ge=0, le=100)]


class OpeningSpec(ContractModel):
    """A doorway or window gap cut through the wall at ``wall_ref`` (and through a coincident wall
    of the neighbouring room).  ``sill_m`` is 0 for a door."""

    wall_ref: WallRef
    width_m: Annotated[FiniteFloat, Field(ge=0.3, le=4.0)]
    height_m: Annotated[FiniteFloat, Field(ge=0.3, le=3.0)]
    sill_m: Annotated[FiniteFloat, Field(ge=0, le=2.0)]


class _FeatureBase(ContractModel):
    """A traversable shell feature.  ``pose`` is the centre of its footprint on the floor and its
    yaw is the direction of travel across it; ``width_m`` runs across travel (local x) and
    ``depth_m`` along it (local z, the horizontal run of a ramp)."""

    pose: PlanarPose
    width_m: Annotated[FiniteFloat, Field(ge=0.3, le=40.0)]
    depth_m: Annotated[FiniteFloat, Field(ge=0.02, le=10.0)]


class ThresholdFeature(_FeatureBase):
    kind: Literal["threshold"]
    height_m: Annotated[FiniteFloat, Field(ge=0, le=0.2)]


class CurbFeature(_FeatureBase):
    kind: Literal["curb"]
    height_m: Annotated[FiniteFloat, Field(ge=0, le=0.25)]


class RampFeature(_FeatureBase):
    kind: Literal["ramp"]
    slope_deg: Annotated[FiniteFloat, Field(ge=0, le=30)]


RoomFeature = Annotated[ThresholdFeature | RampFeature, Field(discriminator="kind")]
YardFeature = Annotated[CurbFeature | RampFeature, Field(discriminator="kind")]
Feature = ThresholdFeature | CurbFeature | RampFeature


class RoomShellSpec(ContractModel):
    """``apartment_v1``: rooms, openings on wall references, thresholds and ramps (05 §4.2)."""

    kind: Literal["room"]
    rooms: Annotated[dict[EntityId, RoomSpec], Field(min_length=1, max_length=MAX_ROOMS)]
    openings: Annotated[dict[EntityId, OpeningSpec], Field(max_length=MAX_OPENINGS)] = Field(
        default_factory=dict
    )
    features: Annotated[dict[EntityId, RoomFeature], Field(max_length=MAX_FEATURES)] = Field(
        default_factory=dict
    )


class YardExtent(ContractModel):
    """The yard spans x in [0, x_m] and z in [0, z_m]."""

    x_m: Annotated[FiniteFloat, Field(ge=4, le=80)]
    z_m: Annotated[FiniteFloat, Field(ge=4, le=80)]


# A tile cell key is ``c<col>_<row>`` (zero-padded); cell (i, j) covers [i t, (i+1) t] x [j t, (j+1) t]
# for the catalogue's tile size t.
TileKey = Annotated[str, StringConstraints(pattern=r"^c[0-9]{2}_[0-9]{2}$")]


class TileCell(ContractModel):
    tile_id: CatalogueId
    rot_deg: Literal[0, 90, 180, 270]


class YardShellSpec(ContractModel):
    """``street_yard_v1``: a flat tile grid with owned curbs and ramps (05 §4.3)."""

    kind: Literal["yard"]
    extent_m: YardExtent
    tile_grid: Annotated[dict[TileKey, TileCell], Field(max_length=MAX_TILES)] = Field(
        default_factory=dict
    )
    features: Annotated[dict[EntityId, YardFeature], Field(max_length=MAX_FEATURES)] = Field(
        default_factory=dict
    )


class PipeShellSpec(ContractModel):
    """``pipe_v1`` under v2, kept for fallback FB10 only (no pipe regression runs on the v2
    builder; 05 §4.4).  Field names and bounds are the v1 ``PipeSpec``'s."""

    kind: Literal["pipe"]
    centreline: Annotated[list[Vec3], Field(min_length=2, max_length=128)]
    inner_radius_m: Annotated[FiniteFloat, Field(ge=0.5, le=3.0)]
    radial_segments: Annotated[StrictInt, Field(ge=16, le=64)]
    axial_segments: Annotated[StrictInt, Field(ge=8, le=256)]
    wall_thickness_m: Annotated[FiniteFloat, Field(ge=0.02, le=0.20)]
    material_id: CatalogueId


Shell = Annotated[RoomShellSpec | YardShellSpec | PipeShellSpec, Field(discriminator="kind")]


# --- zones -------------------------------------------------------------------------------------
class ZoneSpec(ContractModel):
    """A floor region and the role that owns the objects in it (Study 2 Hi and Hy, 03 §7.4)."""

    aabb_xz: AabbXZ
    owner_role: RoleName


# --- objects -----------------------------------------------------------------------------------
class ObjectTransform(ContractModel):
    """World pose at t = 0.  Catalogue assets have their pivot at the bottom centre of their box."""

    position: Vec3
    yaw_deg: Angle
    uniform_scale: Annotated[FiniteFloat, Field(ge=0.8, le=1.25)]


class SupportSpec(ContractModel):
    """What the object rests on: the floor (``ref_id`` = a room id, or null in a yard), another
    object (``instance``, ``ref_id`` = that object) or a wall (``ref_id`` = the room)."""

    kind: Literal["floor", "instance", "wall"]
    ref_id: EntityId | None

    @model_validator(mode="after")
    def _ref_needed(self) -> SupportSpec:
        if self.kind in ("instance", "wall") and self.ref_id is None:
            raise ValueError(f"support kind {self.kind!r} needs a ref_id")
        return self


PhysicsRole = Literal["static", "kinematic_mover", "dynamic_prop"]


class PhysicsSpec(ContractModel):
    role: PhysicsRole
    mass_kg: Annotated[FiniteFloat, Field(ge=0.01, le=3000)]
    material: CatalogueId  # an admitted PhysicsMaterial id (catalogue)


class RenderSpec(ContractModel):
    cast_shadows: Literal["on", "off"]
    receive_shadows: StrictBool
    material_variant: CatalogueId  # one of the asset's catalogue variants


NavRole = Literal["obstacle_static", "obstacle_carving", "ignored"]


class NavSpec(ContractModel):
    """How the object enters navigation; the builder derives layers, bake membership and
    ``NavMeshObstacle`` carving from this role alone (03 §8.1)."""

    role: NavRole


class Keyframe(ContractModel):
    """A mover keyframe.  ``scripted_path``: world position and yaw at ``t_s``.  ``hinge``: the
    leaf's yaw at ``t_s`` about the object's own pivot (``position`` is null).  Before the first
    keyframe the object holds its transform; poses are interpolated linearly between keyframes and
    held after the last one."""

    t_s: EpisodeTime
    position: Vec3 | None
    yaw_deg: Angle


MotionKind = Literal["none", "scripted_path", "hinge"]


class MotionSpec(ContractModel):
    kind: MotionKind
    keyframes: Annotated[list[Keyframe], Field(max_length=MAX_KEYFRAMES)]

    @model_validator(mode="after")
    def _keyframes_match_kind(self) -> MotionSpec:
        frames = self.keyframes
        if self.kind == "none":
            if frames:
                raise ValueError("motion kind 'none' takes no keyframes")
            return self
        if len(frames) < 2:
            raise ValueError(f"motion kind {self.kind!r} needs at least 2 keyframes")
        for i in range(1, len(frames)):
            if frames[i].t_s <= frames[i - 1].t_s:
                raise ValueError(f"keyframe {i} is not later than keyframe {i - 1}")
        if self.kind == "scripted_path" and any(f.position is None for f in frames):
            raise ValueError("every scripted_path keyframe needs a position")
        if self.kind == "hinge" and any(f.position is not None for f in frames):
            raise ValueError("hinge keyframes rotate about the object's pivot; position is null")
        return self


class ObjectSpec(ContractModel):
    asset_id: CatalogueId
    zone_id: EntityId
    transform: ObjectTransform
    support: SupportSpec
    physics: PhysicsSpec
    render: RenderSpec
    nav: NavSpec
    motion: MotionSpec

    @model_validator(mode="after")
    def _one_transform_authority(self) -> ObjectSpec:
        if self.motion.kind != "none" and self.physics.role != "kinematic_mover":
            raise ValueError(
                "an object with motion must have physics.role 'kinematic_mover' (one transform "
                "authority per mover)"
            )
        return self


# --- robots ------------------------------------------------------------------------------------
RobotPrefab = Literal["jackal_ab_v1", "humanoid_kin_v1"]
RobotDriver = Literal[
    "jackal_skid_steer_v1",  # reference: ArticulationBody skid-steer + stop-and-rotate follower
    "jackal_wheelcollider_v1",  # fallback FB2 (cut BC2: only if smoke test T4 fails)
    "jackal_kinematic_v1",  # fallback FB2, last rung (kinematic NavMeshAgent)
    "humanoid_navmesh_cc_v1",  # NavMeshAgent -> CharacterController + Animator
]
DRIVERS_OF_PREFAB: Final[dict[str, tuple[str, ...]]] = {
    "jackal_ab_v1": ("jackal_skid_steer_v1", "jackal_wheelcollider_v1", "jackal_kinematic_v1"),
    "humanoid_kin_v1": ("humanoid_navmesh_cc_v1",),
}
# The fastest a prefab's reference controller drives, whatever max_speed_m_s says (05 §5.1: the Jackal's
# follower at most 1.0 m/s; ``JackalBody.MaxSpeedMS`` in UnityProjectV2).  The validator rejects a spec
# above it (bounds, step 5), so a spec says what Unity does instead of being capped in silence; L-sim's
# ``KINEMATICS`` (frozen in lint_suite_v1) carries the same number, and a test keeps the three equal.
# The humanoid's driver (``HumanoidDriver``) plays the spec's speed unclamped; A02's blend tree ("Idle Walk Run Blend",
# the T8 record) has its walk clip at 2.0 m/s and its run clip at 6.0 m/s, so its cap is the run clip's threshold: above
# it no clip matches the speed.  Between the two the blend runs (05 §9.5's RR5; the lint suite's speed-versus-clip
# rule above the walk clip).  The schema's bound is the fastest prefab's cap (the manager, 23 Oct, DEC-51).
HUMANOID_RUN_CLIP_M_S: Final = 6.0
SPEED_CAP_OF_PREFAB: Final[dict[str, float]] = {
    "jackal_ab_v1": 1.0,
    "humanoid_kin_v1": HUMANOID_RUN_CLIP_M_S,
}
MAX_SPEED_M_S: Final = max(SPEED_CAP_OF_PREFAB.values())


class PayloadSpec(ContractModel):
    mass_kg: Annotated[FiniteFloat, Field(ge=0, le=20)]
    com_height_m: Annotated[FiniteFloat, Field(ge=0, le=1.0)]


class RobotParams(ContractModel):
    """Per-prefab writable parameters (03 §5.1): the humanoid's ``base_offset_m`` and the Jackal's
    ``wheel_friction``; the other one is null."""

    base_offset_m: Annotated[FiniteFloat, Field(ge=-0.10, le=0.10)] | None
    wheel_friction: Annotated[FiniteFloat, Field(ge=0.1, le=1.5)] | None


class RobotRender(ContractModel):
    cast_shadows: Literal["on", "off"]


class RobotSpec(ContractModel):
    """A robot.  ``prefab_id`` and ``driver`` are template-owned (never patched); route, speed,
    payload, parameters and shadow flag are writable within the GoalSpec regions."""

    prefab_id: RobotPrefab
    driver: RobotDriver
    spawn: PlanarPose
    goal: Vec3
    waypoints: Annotated[list[Vec3], Field(max_length=MAX_WAYPOINTS)]
    max_speed_m_s: Annotated[FiniteFloat, Field(ge=0.1, le=MAX_SPEED_M_S)]
    payload: PayloadSpec
    params: RobotParams
    render: RobotRender

    @model_validator(mode="after")
    def _prefab_rules(self) -> RobotSpec:
        if self.driver not in DRIVERS_OF_PREFAB[self.prefab_id]:
            raise ValueError(f"driver {self.driver!r} does not drive prefab {self.prefab_id!r}")
        if self.prefab_id == "jackal_ab_v1":
            if self.params.wheel_friction is None or self.params.base_offset_m is not None:
                raise ValueError(
                    "a Jackal sets params.wheel_friction and leaves base_offset_m null"
                )
        else:
            if self.params.base_offset_m is None or self.params.wheel_friction is not None:
                raise ValueError(
                    "the humanoid sets params.base_offset_m and leaves wheel_friction null"
                )
            if self.payload.mass_kg != 0 or self.payload.com_height_m != 0:
                raise ValueError("the kinematic humanoid carries no payload (mass and CoM 0)")
        return self


# --- lighting ----------------------------------------------------------------------------------
ShadowMode = Literal["none", "hard", "soft"]


class SunSpec(ContractModel):
    """Directional sun: azimuth is a bearing clockwise from +z (+x = 90), elevation above the
    horizon.  ``attach_to`` is ``world`` or an object or robot id (defect D3 parents it to a robot)."""

    azimuth_deg: Annotated[FiniteFloat, Field(ge=0, lt=360)]
    elevation_deg: Annotated[FiniteFloat, Field(ge=0, le=90)]
    intensity: Annotated[FiniteFloat, Field(ge=0, le=10)]
    shadows: ShadowMode
    attach_to: EntityId


class LightSpec(ContractModel):
    type: Literal["point", "spot"]
    pose: Pose
    attach_to: EntityId
    range_m: Annotated[FiniteFloat, Field(ge=0.1, le=50)]
    intensity: Annotated[FiniteFloat, Field(ge=0, le=5000)]
    spot_angle_deg: Annotated[FiniteFloat, Field(ge=1, le=179)] | None
    shadows: ShadowMode

    @model_validator(mode="after")
    def _spot_angle(self) -> LightSpec:
        if (self.type == "spot") != (self.spot_angle_deg is not None):
            raise ValueError("spot_angle_deg is set for spot lights and null for point lights")
        return self


class UrpSpec(ContractModel):
    """Applied at runtime without persisting to the template (P6; spike S-URP, cut BC5)."""

    shadow_distance_m: Annotated[FiniteFloat, Field(ge=5, le=150)]
    cascade_count: Annotated[StrictInt, Field(ge=1, le=4)]


class ExposureSpec(ContractModel):
    fixed_ev: Annotated[FiniteFloat, Field(ge=-4, le=4)]


class LightingSpec(ContractModel):
    mode: Literal["realtime_only"]
    sun: SunSpec
    lights: Annotated[dict[EntityId, LightSpec], Field(max_length=MAX_LIGHTS)] = Field(
        default_factory=dict
    )
    urp: UrpSpec
    exposure: ExposureSpec


# --- navigation, motifs, camera, provenance ------------------------------------------------------
NavLayer = Literal["shell", "floor", "furniture"]


class NavigationSpec(ContractModel):
    """Template-owned layers baked at P4; agent types and radii are template-owned per prefab."""

    include_layers: Annotated[list[NavLayer], Field(min_length=1, max_length=3)]

    @field_validator("include_layers")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("include_layers must not repeat a layer")
        return v


class RowParams(ContractModel):
    """``count`` copies of one asset in a line: member k sits at ``start`` + k ``spacing_m`` along
    the bearing ``direction_yaw_deg``, each turned to ``member_yaw_deg``."""

    asset_id: CatalogueId
    count: Annotated[StrictInt, Field(ge=1, le=16)]
    start: Vec3
    direction_yaw_deg: Angle
    spacing_m: Annotated[FiniteFloat, Field(ge=0.05, le=10)]
    member_yaw_deg: Angle


class AgainstWallParams(ContractModel):
    """Assets side by side along edge ``edge`` of the anchor room, backs to the wall: member k's
    centre is ``start_offset_m`` + the widths of the earlier members + k ``gap_m`` + half its own
    width along the edge, and ``wall_clearance_m`` + half its depth in from the wall."""

    asset_ids: Annotated[list[CatalogueId], Field(min_length=1, max_length=8)]
    edge: Annotated[StrictInt, Field(ge=0, le=31)]
    start_offset_m: Annotated[FiniteFloat, Field(ge=0, le=100)]
    gap_m: Annotated[FiniteFloat, Field(ge=0, le=2)]
    # At least 0.01 m: a wall shared by two rooms is a 0.02 m partition centred on the edge line.
    wall_clearance_m: Annotated[FiniteFloat, Field(ge=0.01, le=0.5)]


class TileGridParams(ContractModel):
    """``rows`` x ``cols`` copies of one asset: member (r, c), k = r cols + c, sits at ``origin``
    + c ``spacing_x_m`` along the grid's local x and + r ``spacing_z_m`` along its local z, both
    turned by ``yaw_deg``."""

    asset_id: CatalogueId
    origin: Vec3
    rows: Annotated[StrictInt, Field(ge=1, le=12)]
    cols: Annotated[StrictInt, Field(ge=1, le=12)]
    spacing_x_m: Annotated[FiniteFloat, Field(ge=0.05, le=10)]
    spacing_z_m: Annotated[FiniteFloat, Field(ge=0.05, le=10)]
    yaw_deg: Angle


class RowMotif(ContractModel):
    motif: Literal["Row"]
    anchor_ref: EntityId  # a zone or room id
    params: RowParams


class AgainstWallMotif(ContractModel):
    motif: Literal["AgainstWall"]
    anchor_ref: EntityId  # the room whose wall is used
    params: AgainstWallParams


class TileGridMotif(ContractModel):
    motif: Literal["TileGrid"]
    anchor_ref: EntityId  # a zone or room id
    params: TileGridParams


# Motifs are limited to Row, AgainstWall and TileGrid by build cut BC3.  Members are expanded
# deterministically (no model writes member coordinates) with ids ``<motif_id>/<k>``.
MotifCall = Annotated[RowMotif | AgainstWallMotif | TileGridMotif, Field(discriminator="motif")]


class PresentationCamera(ContractModel):
    """Writable framing for human viewing; never read by any gate (measurement cameras are
    template-owned)."""

    pose: Pose
    fov_deg: Annotated[FiniteFloat, Field(ge=20, le=100)]


class Provenance(ContractModel):
    exemplar_ids: Annotated[list[ShortId], Field(max_length=32)] = Field(default_factory=list)
    asset_ids: Annotated[list[CatalogueId], Field(max_length=64)] = Field(default_factory=list)


# --- the spec ----------------------------------------------------------------------------------
class SceneSpec(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    scene_id: SceneId
    family: Family
    units: Literal["m"] = "m"
    render_pipeline: Literal["URP"] = "URP"
    seed: Seed
    template_ref: TemplateRef
    shell: Shell
    zones: Annotated[dict[EntityId, ZoneSpec], Field(max_length=MAX_ZONES)] = Field(
        default_factory=dict
    )
    objects: Annotated[dict[EntityId, ObjectSpec], Field(max_length=MAX_OBJECTS)] = Field(
        default_factory=dict
    )
    robots: Annotated[dict[EntityId, RobotSpec], Field(min_length=1, max_length=MAX_ROBOTS)]
    lighting: LightingSpec
    navigation: NavigationSpec
    motifs: Annotated[dict[EntityId, MotifCall], Field(max_length=MAX_MOTIFS)] = Field(
        default_factory=dict
    )
    presentation_camera: PresentationCamera
    provenance: Provenance = Field(default_factory=Provenance)

    @field_validator("zones", "objects", "robots", "motifs")
    @classmethod
    def _keys_not_reserved(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _no_reserved_keys(v, "entity")

    @model_validator(mode="after")
    def _family_matches_shell(self) -> SceneSpec:
        want = SHELL_KIND_OF_FAMILY[self.family]
        if self.shell.kind != want:
            raise ValueError(
                f"family {self.family!r} needs a {want!r} shell, got {self.shell.kind!r}"
            )
        if isinstance(self.shell, RoomShellSpec):
            for what in ("rooms", "openings", "features"):
                _no_reserved_keys(getattr(self.shell, what), what)
        if isinstance(self.shell, YardShellSpec):
            _no_reserved_keys(self.shell.features, "features")
        _no_reserved_keys(self.lighting.lights, "light")
        return self


def shell_features(spec: SceneSpec) -> dict[str, Feature]:
    shell = spec.shell
    if isinstance(shell, RoomShellSpec | YardShellSpec):
        return dict(shell.features)
    return {}
