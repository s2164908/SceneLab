"""``SceneSpec`` and its parts (plan §2.1), structural validation and allowlisted patching.

Validation here checks *structural safety* only (bounds, finiteness, catalogues).  A meaningful but
wrong goal, such as an 18 m pipe, is a valid candidate whose mismatch the hard tests detect.
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Mapping
from itertools import pairwise
from typing import Annotated, Any, Final, Literal, get_args
from uuid import UUID

from pydantic import Field, StringConstraints, ValidationError, field_validator, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SceneId,
    SchemaVersion,
    Seed,
    Sha256Hex,
    ShortId,
    StrictBool,
    StrictInt,
    canonical_json_bytes,
)
from scenelab.contracts.errors import (
    FieldError,
    PolicyDeniedError,
    SpecInvalidError,
    field_errors_from_validation_error,
)

# --- catalogues of owned assets (fixed; resolved deterministically by the C# builder) -----------
MaterialId = Literal["dark_steel_v1", "brushed_steel_v1", "weathered_concrete_v1"]
GroundMaterialId = Literal["concrete_v1", "gravel_v1", "packed_earth_v1"]
OwnedAssetId = Literal["yard_crate_v1", "yard_barrel_v1", "yard_barrier_v1"]
MATERIAL_IDS: Final[tuple[str, ...]] = get_args(MaterialId)
GROUND_MATERIAL_IDS: Final[tuple[str, ...]] = get_args(GroundMaterialId)
OWNED_ASSET_IDS: Final[tuple[str, ...]] = get_args(OwnedAssetId)

CameraId = Literal["chase", "interior_fixed", "exterior_fixed"]
CAMERA_IDS: Final[tuple[str, ...]] = get_args(CameraId)

# Structural limits that are not per-field bounds.
MAX_SCENE_JSON_BYTES: Final = 64 * 1024
MIN_SEGMENT_LENGTH_M: Final = 1e-3

Coord = Annotated[FiniteFloat, Field(ge=-100, le=100)]
Angle = Annotated[FiniteFloat, Field(ge=-360, le=360)]


class Vec3(ContractModel):
    x: Coord
    y: Coord
    z: Coord


class Pose(Vec3):
    yaw_deg: Angle
    pitch_deg: Angle
    roll_deg: Angle


def _no_degenerate_segments(points: list[Vec3], what: str) -> list[Vec3]:
    for i in range(1, len(points)):
        a, b = points[i - 1], points[i]
        if math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) < MIN_SEGMENT_LENGTH_M:
            raise ValueError(
                f"{what}[{i}] coincides with {what}[{i - 1}] (segment shorter than "
                f"{MIN_SEGMENT_LENGTH_M} m)"
            )
    return points


class PipeSpec(ContractModel):
    centreline: Annotated[list[Vec3], Field(min_length=2, max_length=128)]
    inner_radius_m: Annotated[FiniteFloat, Field(ge=0.5, le=3.0)]
    radial_segments: Annotated[StrictInt, Field(ge=16, le=64)]
    axial_segments: Annotated[StrictInt, Field(ge=8, le=256)]
    wall_thickness_m: Annotated[FiniteFloat, Field(ge=0.02, le=0.20)]
    material_id: MaterialId
    collider_mode: Literal["segmented_convex"] = "segmented_convex"

    @field_validator("centreline")
    @classmethod
    def _centreline_segments(cls, v: list[Vec3]) -> list[Vec3]:
        return _no_degenerate_segments(v, "centreline")


class RobotSpec(ContractModel):
    prefab_id: Literal["inspection_robot_v1"] = "inspection_robot_v1"
    spawn: Pose
    envelope_radius_m: Literal[0.25] = 0.25  # type: ignore[valid-type]  # float const: pydantic emits {"const": 0.25}
    waypoints: Annotated[list[Vec3], Field(min_length=2, max_length=64)]
    max_speed_m_s: Annotated[FiniteFloat, Field(ge=0.1, le=1.5)]
    controller: Literal["waypoint_v1"] = "waypoint_v1"
    headlight_intensity: Annotated[FiniteFloat, Field(ge=0, le=5000)]
    intensity_unit: Literal["unity_urp_light"] = "unity_urp_light"

    @field_validator("waypoints")
    @classmethod
    def _waypoint_segments(cls, v: list[Vec3]) -> list[Vec3]:
        return _no_degenerate_segments(v, "waypoints")


Note = Annotated[str, StringConstraints(min_length=1, max_length=500)]


class LightingSpec(ContractModel):
    fixed_exposure_ev: Annotated[FiniteFloat, Field(ge=-4, le=4)]
    auto_exposure: Literal[False] = False
    entry_proxy_enabled: StrictBool
    entry_proxy_intensity: Annotated[FiniteFloat, Field(ge=0, le=5000)]
    ambient_intensity: Annotated[FiniteFloat, Field(ge=0, le=2)]
    approximation_notes: Annotated[list[Note], Field(max_length=16)] = Field(default_factory=list)


CAPTURE_TIMES_S: Final[tuple[float, float, float]] = (0.0, 10.0, 20.0)


class CameraSpec(ContractModel):
    camera_id: CameraId
    pose: Pose
    follow_target: Literal["robot"] | None = None
    fov_deg: Annotated[FiniteFloat, Field(ge=30, le=90)]
    near_m: Annotated[FiniteFloat, Field(ge=0.01, le=0.5)]
    far_m: Annotated[FiniteFloat, Field(ge=25, le=200)]
    width: Literal[1280] = 1280
    height: Literal[720] = 720
    capture_times_s: Annotated[list[FiniteFloat], Field(min_length=3, max_length=3)] = Field(
        default_factory=lambda: list(CAPTURE_TIMES_S)
    )

    @field_validator("capture_times_s")
    @classmethod
    def _fixed_capture_times(cls, v: list[float]) -> list[float]:
        if tuple(float(t) for t in v) != CAPTURE_TIMES_S:
            raise ValueError("capture_times_s must be exactly [0, 10, 20]")
        return [float(t) for t in v]


class EnvironmentSpec(ContractModel):
    preset: Literal["maintenance_yard_v1"] = "maintenance_yard_v1"
    ground_material_id: GroundMaterialId
    outside_sun_intensity: Annotated[FiniteFloat, Field(ge=0, le=10)]
    owned_asset_ids: Annotated[list[OwnedAssetId], Field(max_length=32)] = Field(
        default_factory=list
    )


class ExtensionRef(ContractModel):
    source_sha256: Sha256Hex
    artifact_id: UUID
    entry_type: Literal["GeneratedExtension"] = "GeneratedExtension"
    validator_policy_version: ShortId


class SceneSpec(ContractModel):
    schema_version: SchemaVersion = "1.0"
    scene_id: SceneId
    units: Literal["m"] = "m"
    render_pipeline: Literal["URP"] = "URP"
    seed: Seed
    pipe: PipeSpec
    robot: RobotSpec
    lighting: LightingSpec
    cameras: Annotated[list[CameraSpec], Field(min_length=3, max_length=3)]
    environment: EnvironmentSpec
    extension: ExtensionRef | None = None

    @field_validator("cameras", mode="before")
    @classmethod
    def _canonical_camera_order(cls, v: Any) -> Any:
        """Sort cameras into the canonical order so index-based patches are predictable."""
        if not isinstance(v, list):
            return v

        def key(item: Any) -> int:
            cid = (
                item.get("camera_id")
                if isinstance(item, dict)
                else getattr(item, "camera_id", None)
            )
            return CAMERA_IDS.index(cid) if cid in CAMERA_IDS else len(CAMERA_IDS)

        return sorted(v, key=key)

    @field_validator("cameras")
    @classmethod
    def _exactly_three_cameras(cls, v: list[CameraSpec]) -> list[CameraSpec]:
        if [c.camera_id for c in v] != list(CAMERA_IDS):
            raise ValueError(
                f"cameras must contain exactly {list(CAMERA_IDS)} once each, got "
                f"{[c.camera_id for c in v]}"
            )
        return v


# --- validation entry points -----------------------------------------------------------------
def validate_scene(data: Mapping[str, Any]) -> SceneSpec:
    """Validate raw data; raise :class:`SpecInvalidError` naming every offending field."""
    if not isinstance(data, Mapping):
        raise SpecInvalidError(
            [FieldError(field="$", pointer="", code="type", message="scene spec must be an object")]
        )
    try:
        # Measure tolerantly (allow_nan=True) so a NaN is reported by field validation below,
        # with the exact field, rather than as an opaque serialisation failure here.
        size = len(json.dumps(dict(data), separators=(",", ":"), allow_nan=True, default=repr))
    except (TypeError, ValueError, RecursionError) as exc:
        raise SpecInvalidError(
            [
                FieldError(
                    field="$", pointer="", code="not_json", message=f"not JSON-serialisable: {exc}"
                )
            ]
        ) from None
    if size > MAX_SCENE_JSON_BYTES:
        raise SpecInvalidError(
            [
                FieldError(
                    field="$",
                    pointer="",
                    code="too_large",
                    message=f"scene JSON is {size} bytes, limit is {MAX_SCENE_JSON_BYTES}",
                    observed=size,
                    limit=MAX_SCENE_JSON_BYTES,
                )
            ]
        )
    try:
        return SceneSpec.model_validate(data)
    except ValidationError as exc:
        raise SpecInvalidError(field_errors_from_validation_error(exc)) from None


def centreline_length_m(spec: SceneSpec) -> float:
    pts = spec.pipe.centreline
    return sum(math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) for a, b in pairwise(pts))


# --- scene patches ---------------------------------------------------------------------------
PatchOp = Literal["replace", "add", "remove"]
MAX_PATCH_VALUE_BYTES: Final = 16 * 1024


def _finite_json(value: Any, depth: int = 0) -> None:
    if depth > 6:
        raise ValueError("patch value is nested too deeply")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("patch value contains a non-finite number")
    if isinstance(value, list):
        for item in value:
            _finite_json(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("patch value object keys must be strings")
            _finite_json(item, depth + 1)
    elif value is not None and not isinstance(value, (bool, int, float, str)):
        raise ValueError(f"patch value has unsupported type {type(value).__name__}")


class ScenePatch(ContractModel):
    op: PatchOp
    json_pointer: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    value: Any | None = None

    @field_validator("json_pointer")
    @classmethod
    def _pointer_shape(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError("json_pointer must start with '/'")
        return v

    @model_validator(mode="after")
    def _value_rules(self) -> ScenePatch:
        has_value = "value" in self.model_fields_set  # an explicit JSON null is a real value
        if self.op == "remove":
            if has_value and self.value is not None:
                raise ValueError("remove patches must not carry a value")
        else:
            if not has_value:
                raise ValueError(f"{self.op} patches require a value")
            _finite_json(self.value)
            if len(canonical_json_bytes(self.value)) > MAX_PATCH_VALUE_BYTES:
                raise ValueError("patch value is too large")
        return self


_POSE_FIELDS = ("x", "y", "z", "yaw_deg", "pitch_deg", "roll_deg")
_XYZ = ("x", "y", "z")


def _build_allowlist() -> frozenset[str]:
    paths = {
        "/pipe/centreline",
        "/pipe/centreline/*",
        "/pipe/inner_radius_m",
        "/pipe/radial_segments",
        "/pipe/axial_segments",
        "/pipe/wall_thickness_m",
        "/pipe/material_id",
        "/robot/spawn",
        "/robot/waypoints",
        "/robot/waypoints/*",
        "/robot/max_speed_m_s",
        "/robot/headlight_intensity",
        "/lighting/fixed_exposure_ev",
        "/lighting/entry_proxy_enabled",
        "/lighting/entry_proxy_intensity",
        "/lighting/ambient_intensity",
        "/lighting/approximation_notes",
        "/lighting/approximation_notes/*",
        "/cameras/*/pose",
        "/cameras/*/fov_deg",
        "/cameras/*/near_m",
        "/cameras/*/far_m",
        "/cameras/*/follow_target",
        "/environment/ground_material_id",
        "/environment/outside_sun_intensity",
        "/environment/owned_asset_ids",
        "/environment/owned_asset_ids/*",
    }
    paths.update(f"/pipe/centreline/*/{c}" for c in _XYZ)
    paths.update(f"/robot/waypoints/*/{c}" for c in _XYZ)
    paths.update(f"/robot/spawn/{c}" for c in _POSE_FIELDS)
    paths.update(f"/cameras/*/pose/{c}" for c in _POSE_FIELDS)
    return frozenset(paths)


ALLOWED_PATCH_PATHS: Final[frozenset[str]] = _build_allowlist()
# Never mutable by a proposal: identity, units, pipeline, seed, schema version, the extension slot.
IMMUTABLE_SCENE_FIELDS: Final[tuple[str, ...]] = (
    "schema_version",
    "scene_id",
    "units",
    "render_pipeline",
    "seed",
    "extension",
)


def split_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer.split("/")[1:]]


def normalise_pointer(tokens: list[str]) -> str:
    """Replace array indices (and the append token ``-``) with ``*`` for allowlist matching."""
    return "".join("/" + ("*" if t.isdigit() or t == "-" else t) for t in tokens)


def _pointer_error(pointer: str, message: str, code: str = "bad_pointer") -> SpecInvalidError:
    return SpecInvalidError(
        [FieldError(field=pointer, pointer=pointer, code=code, message=message)],
        what="scene patch",
    )


def _index(token: str, length: int, pointer: str, *, allow_end: bool = False) -> int:
    if not token.isdigit() or (len(token) > 1 and token.startswith("0")):
        raise _pointer_error(pointer, f"{token!r} is not a valid array index")
    idx = int(token)
    limit = length if allow_end else length - 1
    if idx > limit:
        raise _pointer_error(pointer, f"array index {idx} is out of range (length {length})")
    return idx


def _apply_one(doc: dict[str, Any], patch: ScenePatch) -> None:
    pointer = patch.json_pointer
    tokens = split_pointer(pointer)
    if not tokens:
        raise PolicyDeniedError("the whole scene document cannot be patched", field=pointer)
    if tokens[0] in IMMUTABLE_SCENE_FIELDS:
        raise PolicyDeniedError(
            f"patching {pointer!r} is denied: {tokens[0]!r} is immutable", field=pointer
        )
    norm = normalise_pointer(tokens)
    if norm not in ALLOWED_PATCH_PATHS:
        raise PolicyDeniedError(
            f"patching {pointer!r} is denied: path is not on the SceneSpec mutation allowlist",
            field=pointer,
        )
    if patch.op in ("add", "remove") and not norm.endswith("/*"):
        raise _pointer_error(pointer, f"{patch.op} is only valid on array elements; use replace")
    if tokens[-1] == "-" and patch.op != "add":
        raise _pointer_error(pointer, "the '-' token is only valid for add")

    node: Any = doc
    for token in tokens[:-1]:
        if isinstance(node, list):
            node = node[_index(token, len(node), pointer)]
        elif isinstance(node, dict) and token in node:
            node = node[token]
        else:
            raise _pointer_error(pointer, f"path segment {token!r} does not exist")
    last = tokens[-1]
    value = copy.deepcopy(patch.value)
    if isinstance(node, list):
        if patch.op == "add":
            at = len(node) if last == "-" else _index(last, len(node), pointer, allow_end=True)
            node.insert(at, value)
        elif patch.op == "replace":
            node[_index(last, len(node), pointer)] = value
        else:
            del node[_index(last, len(node), pointer)]
    elif isinstance(node, dict):
        if patch.op == "replace" and last not in node:
            raise _pointer_error(pointer, f"cannot replace missing member {last!r}")
        node[last] = value
    else:
        raise _pointer_error(pointer, "parent is not a container")


def apply_scene_patch(parent: SceneSpec, patches: list[ScenePatch]) -> SceneSpec:
    """Apply allowlisted patches to a *copy* of ``parent`` and validate the whole result.

    ``parent`` (and therefore its hash) is never modified.  Raises :class:`PolicyDeniedError` for
    a path outside the allowlist or an immutable field, and :class:`SpecInvalidError` when the
    patched document is not a valid spec.
    """
    doc = parent.model_dump(mode="json")
    for patch in patches:
        _apply_one(doc, patch)
    child = validate_scene(doc)
    before = parent.model_dump(mode="json")
    after = child.model_dump(mode="json")
    for name in IMMUTABLE_SCENE_FIELDS:
        if before[name] != after[name]:  # defence in depth; the allowlist already prevents this
            raise PolicyDeniedError(f"immutable field {name!r} changed", field=f"/{name}")
    return child
