"""Execution and evidence contracts (plan §2.2).

An ``EvidenceManifest`` always carries nine frame triplets (RGB, linear HDR, object mask).  Anything
less — compiler failures, early test failures — is an :class:`ErrorEvidence`, which can drive
functional diagnosis but can never satisfy the hard predicate H or the visual predicate V.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SchemaVersion,
    Seed,
    Sha256Hex,
    ShortId,
    StrictBool,
    StrictInt,
    UtcDatetime,
)
from scenelab.contracts.episode import EpisodeInputs
from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.goals import HARD_GATES, HardGateMetric
from scenelab.contracts.scene import CAMERA_IDS, CameraId, Pose, Vec3

# --- telemetry and capture constants -----------------------------------------------------------
FIXED_TIMESTEP_S: Final = 0.02
TEST_WINDOW_S: Final = 30.0
TELEMETRY_ROWS: Final = 1501  # steps 0..1500 inclusive: one row per 0.02 s from 0 through 30 s
TELEMETRY_COLUMNS: Final[tuple[str, ...]] = (
    "step",
    "sim_time_s",
    "robot_x",
    "robot_y",
    "robot_z",
    "robot_v_m_s",
    "envelope_clearance_m",
    "wall_penetration_m",
    "wall_contact_count",
    "goal_reached",
    "frame_ms",
)
CAPTURE_TIMES_S: Final[tuple[float, float, float]] = (0.0, 10.0, 20.0)
FRAME_WIDTH: Final = 1280
FRAME_HEIGHT: Final = 720
UPLOAD_LIMIT_BYTES: Final = 512 * 1024 * 1024
JOB_TIMEOUT_S: Final = 180
TERMINATION_GRACE_S: Final = 15


def frame_id(camera_id: str, sim_time_s: float) -> str:
    return f"{camera_id}@t{round(sim_time_s)}"


FRAME_IDS: Final[tuple[str, ...]] = tuple(
    frame_id(c, t) for c in CAMERA_IDS for t in CAPTURE_TIMES_S
)
# The robot is expected in these frames only; early fixed-camera absence cannot lower a score.
EXPECTED_ROBOT_VISIBLE: Final[frozenset[str]] = frozenset(
    {
        "chase@t0",
        "chase@t10",
        "chase@t20",
        "interior_fixed@t10",
        "interior_fixed@t20",
        "exterior_fixed@t20",
    }
)


class MaskLabel(IntEnum):
    """Object-mask pixel values (8-bit label image) shared with the C# capture shader."""

    BACKGROUND = 0
    PIPE_OTHER = 1
    PIPE_MID = 2  # pipe inner wall, world z in [8, 12]
    PIPE_OPENING = 3  # pipe inner wall, world z in [17, 20]
    OUTDOOR_GROUND = 4  # visible outdoor ground beyond the exit, world z in [20, 33]
    ROBOT = 5  # body, wheels and lamps
    SUPPORT_DECK = 6
    OTHER = 7


# A label's pixels are the surface the camera sees first (occlusion-aware), never a silhouette.
# Calibration amendment 1 (builder v2): the plan's exit band z 20..24 projects to a ~0.65 degree
# tall band from the interior camera 18 m away through the 1 m-radius opening, so it yielded at
# most 8 pixels per frame (24 pooled, against the 100-pixel minimum) and V was unmeasurable. The
# exit ROI is therefore the whole visible outdoor ground (z 20 to the ground asset's far edge at
# z 33), about 300 pixels per frame. Thresholds are unchanged; see docs/unity_io_contract.md.
REGION_Z_RANGES_M: Final[dict[str, tuple[float, float]]] = {
    "mid": (8.0, 12.0),
    "opening": (17.0, 20.0),
    "exit": (20.0, 33.0),
}
MIN_ROI_PIXELS: Final = 100
DENOMINATOR_FLOOR: Final = 1e-4


class CaptureProfile(ContractModel):
    profile_id: Literal["nine_frame_v1"] = "nine_frame_v1"
    cameras: list[CameraId] = Field(
        default_factory=lambda: list(CAMERA_IDS)  # type: ignore[arg-type]
    )
    times_s: list[FiniteFloat] = Field(default_factory=lambda: list(CAPTURE_TIMES_S))
    width: Literal[1280] = 1280
    height: Literal[720] = 720
    fixed_exposure: Literal[True] = True
    expected_robot_visible: list[str] = Field(
        default_factory=lambda: sorted(EXPECTED_ROBOT_VISIBLE)
    )

    @property
    def frame_ids(self) -> list[str]:
        return [frame_id(c, t) for c in self.cameras for t in self.times_s]

    @model_validator(mode="after")
    def _canonical(self) -> CaptureProfile:
        if self.frame_ids != list(FRAME_IDS):
            raise ValueError("capture profile must be the canonical nine camera/time pairs")
        if set(self.expected_robot_visible) != EXPECTED_ROBOT_VISIBLE:
            raise ValueError("expected-visibility profile is frozen")
        return self


NINE_FRAME_V1: Final[CaptureProfile] = CaptureProfile()
CAPTURE_PROFILES: Final[dict[str, CaptureProfile]] = {"nine_frame_v1": NINE_FRAME_V1}


# --- artifacts --------------------------------------------------------------------------------
class ArtifactKind(StrEnum):
    RGB = "rgb"
    LINEAR_HDR = "linear_hdr"
    MASK = "mask"
    EDITOR_LOG = "editor_log"
    EDITMODE_XML = "editmode_xml"
    PLAYMODE_XML = "playmode_xml"
    HIERARCHY = "hierarchy"
    TELEMETRY = "telemetry"
    GATE_REPORT = "gate_report"
    BUILD_RECEIPT = "build_receipt"
    SCENE_SPEC = "scene_spec"
    EXTENSION_SOURCE = "extension_source"
    ERROR_EVIDENCE = "error_evidence"
    LOG = "log"
    BUNDLE = "bundle"


EXPECTED_MIME: Final[dict[ArtifactKind, tuple[str, ...]]] = {
    ArtifactKind.RGB: ("image/png",),
    ArtifactKind.LINEAR_HDR: ("image/x-exr", "image/aces"),
    ArtifactKind.MASK: ("image/png",),
    ArtifactKind.EDITOR_LOG: ("text/plain",),
    ArtifactKind.EDITMODE_XML: ("application/xml", "text/xml"),
    ArtifactKind.PLAYMODE_XML: ("application/xml", "text/xml"),
    ArtifactKind.HIERARCHY: ("application/json",),
    ArtifactKind.TELEMETRY: ("text/csv",),
    ArtifactKind.GATE_REPORT: ("application/json",),
    ArtifactKind.BUILD_RECEIPT: ("application/json",),
    ArtifactKind.SCENE_SPEC: ("application/json",),
    ArtifactKind.EXTENSION_SOURCE: ("text/plain",),
    ArtifactKind.ERROR_EVIDENCE: ("application/json",),
    ArtifactKind.LOG: ("text/plain",),
    ArtifactKind.BUNDLE: ("application/zip", "application/gzip", "application/x-tar"),
}


class ArtifactRef(ContractModel):
    artifact_id: UUID
    kind: ArtifactKind
    content_sha256: Sha256Hex
    size_bytes: Annotated[StrictInt, Field(ge=0, le=UPLOAD_LIMIT_BYTES)]
    mime_type: Annotated[str, StringConstraints(min_length=3, max_length=100)]
    storage_key: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    created_at: UtcDatetime

    @field_validator("storage_key")
    @classmethod
    def _safe_key(cls, v: str) -> str:
        if v.startswith("/") or ".." in v.split("/") or "\\" in v or "\x00" in v:
            raise ValueError("storage_key must be a relative content-addressed key")
        return v


def content_storage_key(content_sha256: str) -> str:
    """Content-addressed object key: ``cas/sha256/ab/<hash>``."""
    return f"cas/sha256/{content_sha256[:2]}/{content_sha256}"


# --- jobs -------------------------------------------------------------------------------------
class JobKind(StrEnum):
    CANDIDATE = "candidate"
    REFERENCE = "reference"
    FINAL_REPLAY = "final_replay"


class JobStatus(StrEnum):
    READY = "READY"
    LEASED = "LEASED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"


TERMINAL_JOB_STATUSES: Final[frozenset[JobStatus]] = frozenset(
    {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.TIMED_OUT, JobStatus.CANCELLED}
)


class ExecutionJob(ContractModel):
    job_id: UUID
    run_id: UUID
    candidate_id: UUID
    candidate_snapshot_sha256: Sha256Hex
    kind: JobKind
    seed: Seed
    required_capture_profile: Literal["nine_frame_v1"] = "nine_frame_v1"
    timeout_s: Annotated[StrictInt, Field(ge=1, le=JOB_TIMEOUT_S)] = JOB_TIMEOUT_S
    attempt: Annotated[StrictInt, Field(ge=1)]
    status: JobStatus
    lease_owner: str | None = None
    fencing_token: Annotated[StrictInt, Field(ge=0)] = 0
    lease_expires_at: UtcDatetime | None = None


# --- evidence manifest ------------------------------------------------------------------------
Matrix4 = Annotated[list[FiniteFloat], Field(min_length=16, max_length=16)]


class HardwareProfile(ContractModel):
    os: Annotated[str, StringConstraints(max_length=200)]
    cpu: Annotated[str, StringConstraints(max_length=200)]
    gpu_name: Annotated[str, StringConstraints(max_length=200)]
    gpu_driver: Annotated[str, StringConstraints(max_length=100)]
    graphics_api: Annotated[str, StringConstraints(max_length=50)]
    unity_version: Annotated[str, StringConstraints(max_length=50)]
    # True only for test fixtures / the simulated executor.  Production policy rejects it.
    simulated: StrictBool = False


class FrameEvidence(ContractModel):
    camera_id: CameraId
    sim_time_s: FiniteFloat
    rgb_artifact_id: UUID
    linear_hdr_artifact_id: UUID
    mask_artifact_id: UUID
    camera_matrix: Matrix4
    projection_matrix: Matrix4
    camera_pose: Pose
    robot_pose: Pose
    fixed_exposure_ev: Annotated[FiniteFloat, Field(ge=-4, le=4)]
    width: Literal[1280]
    height: Literal[720]

    @field_validator("sim_time_s")
    @classmethod
    def _capture_time(cls, v: float) -> float:
        if v not in CAPTURE_TIMES_S:
            raise ValueError(f"sim_time_s must be one of {list(CAPTURE_TIMES_S)}")
        return float(v)

    @property
    def frame_id(self) -> str:
        return frame_id(self.camera_id, self.sim_time_s)

    @property
    def artifact_ids(self) -> tuple[UUID, UUID, UUID]:
        return (self.rgb_artifact_id, self.linear_hdr_artifact_id, self.mask_artifact_id)


class EvidenceManifest(ContractModel):
    schema_version: SchemaVersion = "1.0"
    manifest_id: UUID
    run_id: UUID
    candidate_id: UUID
    job_id: UUID
    attempt: Annotated[StrictInt, Field(ge=1)]
    fencing_token: Annotated[StrictInt, Field(ge=1)]
    spec_sha256: Sha256Hex
    extension_sha256: Sha256Hex | None = None
    template_sha256: Sha256Hex
    runtime_lock_sha256: Sha256Hex
    worker_id: ShortId
    hardware_profile: HardwareProfile
    seed: Seed
    episode_protocol_sha256: Sha256Hex
    episode_inputs: EpisodeInputs
    started_at: UtcDatetime
    finished_at: UtcDatetime
    approximation_notes: Annotated[
        list[Annotated[str, StringConstraints(max_length=500)]], Field(max_length=16)
    ] = Field(default_factory=list)
    exit_code: StrictInt
    compile_ok: StrictBool
    editmode_xml_artifact_id: UUID
    playmode_xml_artifact_id: UUID
    editor_log_artifact_id: UUID
    hierarchy_artifact_id: UUID
    telemetry_artifact_id: UUID
    gate_report_artifact_id: UUID
    frames: Annotated[list[FrameEvidence], Field(min_length=9, max_length=9)]
    artifacts: Annotated[list[ArtifactRef], Field(min_length=1, max_length=200)]

    @property
    def single_artifact_ids(self) -> dict[str, UUID]:
        return {
            "editmode_xml": self.editmode_xml_artifact_id,
            "playmode_xml": self.playmode_xml_artifact_id,
            "editor_log": self.editor_log_artifact_id,
            "hierarchy": self.hierarchy_artifact_id,
            "telemetry": self.telemetry_artifact_id,
            "gate_report": self.gate_report_artifact_id,
        }

    def artifact(self, artifact_id: UUID) -> ArtifactRef | None:
        return next((a for a in self.artifacts if a.artifact_id == artifact_id), None)

    @model_validator(mode="after")
    def _structure(self) -> EvidenceManifest:
        ids = [f.frame_id for f in self.frames]
        if ids != list(FRAME_IDS):
            raise ValueError(
                f"frames must be exactly {list(FRAME_IDS)} in canonical order, got {ids}"
            )
        if len({f.fixed_exposure_ev for f in self.frames}) != 1:
            raise ValueError("fixed exposure must be identical across frames")
        if self.finished_at < self.started_at:
            raise ValueError("finished_at precedes started_at")
        if self.episode_inputs.protocol_sha256 != self.episode_protocol_sha256:
            raise ValueError(
                "episode_inputs.protocol_sha256 does not match episode_protocol_sha256"
            )
        if self.episode_inputs.seed != self.seed:
            raise ValueError("episode_inputs.seed does not match seed")
        art_ids = [a.artifact_id for a in self.artifacts]
        if len(set(art_ids)) != len(art_ids):
            raise ValueError("duplicate artifact_id in artifacts")
        by_id = {a.artifact_id: a for a in self.artifacts}
        referenced: list[tuple[str, UUID, ArtifactKind]] = [
            ("editmode_xml_artifact_id", self.editmode_xml_artifact_id, ArtifactKind.EDITMODE_XML),
            ("playmode_xml_artifact_id", self.playmode_xml_artifact_id, ArtifactKind.PLAYMODE_XML),
            ("editor_log_artifact_id", self.editor_log_artifact_id, ArtifactKind.EDITOR_LOG),
            ("hierarchy_artifact_id", self.hierarchy_artifact_id, ArtifactKind.HIERARCHY),
            ("telemetry_artifact_id", self.telemetry_artifact_id, ArtifactKind.TELEMETRY),
            ("gate_report_artifact_id", self.gate_report_artifact_id, ArtifactKind.GATE_REPORT),
        ]
        for f in self.frames:
            referenced += [
                (f"{f.frame_id}.rgb", f.rgb_artifact_id, ArtifactKind.RGB),
                (f"{f.frame_id}.linear_hdr", f.linear_hdr_artifact_id, ArtifactKind.LINEAR_HDR),
                (f"{f.frame_id}.mask", f.mask_artifact_id, ArtifactKind.MASK),
            ]
        for label, art_id, kind in referenced:
            ref = by_id.get(art_id)
            if ref is None:
                raise ValueError(f"{label} references artifact {art_id} that is not in artifacts")
            if ref.kind != kind:
                raise ValueError(
                    f"{label} must reference a {kind.value} artifact, got {ref.kind.value}"
                )
        if len({r[1] for r in referenced}) != len(referenced):
            raise ValueError("an artifact is referenced more than once")
        return self


# --- error evidence (compile/import/early test failures) ----------------------------------------
class ErrorStage(StrEnum):
    LICENSE = "license"
    IMPORT = "import"
    COMPILE = "compile"
    BUILD = "build"
    EDITMODE = "editmode"
    PLAYMODE = "playmode"
    CAPTURE = "capture"
    UPLOAD = "upload"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


class ErrorEvidence(ContractModel):
    schema_version: SchemaVersion = "1.0"
    run_id: UUID
    candidate_id: UUID
    job_id: UUID
    attempt: Annotated[StrictInt, Field(ge=1)]
    fencing_token: Annotated[StrictInt, Field(ge=1)]
    spec_sha256: Sha256Hex
    stage: ErrorStage
    error_code: ErrorCode
    logs: list[ArtifactRef] = Field(default_factory=list, max_length=32)
    test_xml_refs: list[ArtifactRef] = Field(default_factory=list, max_length=8)
    failed_tests: Annotated[list[str], Field(max_length=64)] = Field(default_factory=list)
    compile_ok: StrictBool
    frames: Annotated[list[FrameEvidence], Field(max_length=0)] = Field(default_factory=list)


# --- hard-gate report ----------------------------------------------------------------------------
class GateCheck(ContractModel):
    check_id: HardGateMetric
    passed: StrictBool
    observed: float | int | bool | str | None = None
    expected: Annotated[str, StringConstraints(max_length=200)]
    unit: Annotated[str, StringConstraints(max_length=16)]
    evidence_ref: Annotated[str, StringConstraints(max_length=200)] | None = None


class HardGateReport(ContractModel):
    report_id: UUID
    manifest_sha256: Sha256Hex
    valid: StrictBool
    checks: Annotated[list[GateCheck], Field(min_length=1, max_length=64)]

    @model_validator(mode="after")
    def _consistent(self) -> HardGateReport:
        ids = [c.check_id for c in self.checks]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate gate check")
        complete = set(ids) == set(HARD_GATES)
        if self.valid != (complete and all(c.passed for c in self.checks)):
            raise ValueError("valid must equal: every hard gate present and every check passed")
        return self


# --- visual-gate report --------------------------------------------------------------------------
EvidenceSufficiency = Literal["low", "medium", "high"]
GateStatus = Literal["pass", "fail", "abstain", "not_applicable"]
Ordinal = Annotated[StrictInt, Field(ge=1, le=5)]


class VisualGateReport(ContractModel):
    report_id: UUID
    manifest_sha256: Sha256Hex
    rubric_sha256: Sha256Hex
    calibration_sha256: Sha256Hex
    complete: StrictBool
    exit_mid_ratio: FiniteFloat | None = None
    near_mid_ratio: FiniteFloat | None = None
    prompt_adherence: Ordinal | None = None
    expected_view_robot_visibility: Ordinal | None = None
    evidence_sufficiency: EvidenceSufficiency
    status: GateStatus
    cited_frame_ids: list[str] = Field(default_factory=list, max_length=9)
    unresolved_disagreements: list[Annotated[str, StringConstraints(max_length=500)]] = Field(
        default_factory=list, max_length=16
    )

    @field_validator("cited_frame_ids")
    @classmethod
    def _known_frames(cls, v: list[str]) -> list[str]:
        unknown = [f for f in v if f not in FRAME_IDS]
        if unknown:
            raise ValueError(f"unknown frame ids {unknown}")
        return v


# --- measurements --------------------------------------------------------------------------------
class LuminanceMetrics(ContractModel):
    """Masked linear-HDR luminance (0.2126R + 0.7152G + 0.0722B), interior-fixed t0/10/20."""

    measurable: StrictBool
    mid_median: FiniteFloat | None = None
    opening_median: FiniteFloat | None = None
    exit_median: FiniteFloat | None = None
    exit_mid_ratio: FiniteFloat | None = None
    near_mid_ratio: FiniteFloat | None = None
    mid_pixels: StrictInt = 0
    opening_pixels: StrictInt = 0
    exit_pixels: StrictInt = 0
    flags: list[str] = Field(default_factory=list, max_length=32)


class FramingMetrics(ContractModel):
    """Object-mask containment of the robot and the pipe mouth (V's measurable framing half).

    Measured from the exact binary label masks, never from a model: for every frame in which the
    robot is expected, how many ROBOT pixels exist and how many of them lie on the image border
    (a clipped subject), and for the exterior view of the far opening, how many PIPE_OPENING
    pixels exist and how many lie on any of the four image borders (a cut-off mouth); a border
    pixel is counted once, corners included.  A camera that points away
    from the exit, or a frame that shows only part of the emerging robot, is a visible defect the
    verifier can cite deterministically.
    """

    measurable: StrictBool
    robot_pixels: dict[str, StrictInt] = Field(default_factory=dict)
    robot_border_pixels: dict[str, StrictInt] = Field(default_factory=dict)
    opening_pixels: dict[str, StrictInt] = Field(default_factory=dict)
    opening_border_pixels: dict[str, StrictInt] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list, max_length=32)

    @field_validator("robot_pixels", "robot_border_pixels")
    @classmethod
    def _known_robot_frames(cls, v: dict[str, int]) -> dict[str, int]:
        unknown = [key for key in v if key not in EXPECTED_ROBOT_VISIBLE]
        if unknown:
            raise ValueError(f"robot framing keys must be expected-visible frames, got {unknown}")
        return v

    @field_validator("opening_pixels", "opening_border_pixels")
    @classmethod
    def _known_opening_frames(cls, v: dict[str, int]) -> dict[str, int]:
        unknown = [
            key
            for key in v
            if key not in {"exterior_fixed@t0", "exterior_fixed@t10", "exterior_fixed@t20"}
        ]
        if unknown:
            raise ValueError(f"opening framing keys must be exterior_fixed frames, got {unknown}")
        return v

    @property
    def clean(self) -> bool:
        """True only when the measurement ran and showed no clipped or missing subject."""
        if not self.measurable:
            return False
        if self.robot_pixels.keys() != set(EXPECTED_ROBOT_VISIBLE):
            return False
        if any(count <= 0 for count in self.robot_pixels.values()):
            return False
        if any(count != 0 for count in self.robot_border_pixels.values()):
            return False
        if "exterior_fixed@t20" not in self.opening_pixels:
            return False
        if self.opening_pixels["exterior_fixed@t20"] <= 0:
            return False
        return all(count == 0 for count in self.opening_border_pixels.values())


class NumericMetrics(ContractModel):
    """Independent measurements recomputed from XML/CSV/hierarchy/manifest (never from a model)."""

    manifest_sha256: Sha256Hex
    telemetry_rows: StrictInt
    telemetry_finite: StrictBool
    pipe_length_m: FiniteFloat | None = None
    robot_max_z_m: FiniteFloat | None = None
    goal_reached_time_s: FiniteFloat | None = None
    wall_contact_count: StrictInt | None = None
    max_wall_penetration_m: FiniteFloat | None = None
    min_envelope_clearance_m: FiniteFloat | None = None
    moving_velocity_std_m_s: FiniteFloat | None = None
    moving_clearance_std_m: FiniteFloat | None = None
    frame_ms_mean: FiniteFloat | None = None
    frame_ms_p95: FiniteFloat | None = None
    luminance: LuminanceMetrics | None = None
    framing: FramingMetrics | None = None


class VerificationFailure(ContractModel):
    code: Annotated[str, StringConstraints(max_length=64)]
    message: Annotated[str, StringConstraints(max_length=500)]
    artifact_id: UUID | None = None


class VerificationReport(ContractModel):
    ok: StrictBool
    failures: list[VerificationFailure] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def _ok_means_no_failures(self) -> VerificationReport:
        if self.ok != (not self.failures):
            raise ValueError("ok must be true exactly when there are no failures")
        return self


# --- hierarchy (SceneInspection) written by the C# SceneInspector --------------------------------
class InspectedObject(ContractModel):
    path: Annotated[str, StringConstraints(max_length=300)]
    name: Annotated[str, StringConstraints(max_length=120)]
    tag: Annotated[str, StringConstraints(max_length=60)] = "Untagged"
    layer: Annotated[str, StringConstraints(max_length=60)] = "Default"
    active: StrictBool = True
    components: list[Annotated[str, StringConstraints(max_length=100)]] = Field(
        default_factory=list, max_length=64
    )
    missing_script_count: Annotated[StrictInt, Field(ge=0)] = 0
    position: Vec3


class InspectedPipe(ContractModel):
    ring_count: Annotated[StrictInt, Field(ge=0)]
    ring_centres: Annotated[list[Vec3], Field(max_length=300)]
    measured_length_m: FiniteFloat
    collider_segment_count: Annotated[StrictInt, Field(ge=0)]
    null_collider_count: Annotated[StrictInt, Field(ge=0)]
    inward_normals_ok: StrictBool


class SceneInspection(ContractModel):
    schema_version: SchemaVersion = "1.0"
    scene_id: Annotated[str, StringConstraints(max_length=64)]
    unity_version: Annotated[str, StringConstraints(max_length=50)]
    fixed_timestep_s: FiniteFloat
    objects: Annotated[list[InspectedObject], Field(max_length=4000)]
    tag_counts: dict[str, Annotated[int, Field(ge=0)]]
    missing_script_count: Annotated[StrictInt, Field(ge=0)]
    camera_ids: list[str] = Field(max_length=16)
    pipe: InspectedPipe


class RequiredObject(ContractModel):
    name: str
    components: list[str]
    tag: str | None = None


REQUIRED_SCENE_OBJECTS: Final[tuple[RequiredObject, ...]] = (
    RequiredObject(name="Pipe", components=["MeshFilter", "MeshRenderer"]),
    RequiredObject(name="SupportDeck", components=["BoxCollider"], tag="GroundSupport"),
    RequiredObject(name="ExitZone", components=["BoxCollider"], tag="ExitZone"),
    RequiredObject(
        name="Robot",
        components=["Rigidbody", "RobotController", "WallContactRecorder", "TelemetryRecorder"],
        tag="RobotBody",
    ),
    RequiredObject(name="Headlight", components=["Light"]),
    RequiredObject(name="EntryProxyLight", components=["Light"]),
    RequiredObject(name="Sun", components=["Light"]),
    RequiredObject(name="chase", components=["Camera"]),
    RequiredObject(name="interior_fixed", components=["Camera"]),
    RequiredObject(name="exterior_fixed", components=["Camera"]),
)
UNITY_TAGS: Final[tuple[str, ...]] = (
    "PipeWall",
    "GroundSupport",
    "RobotBody",
    "RobotWheel",
    "ExitZone",
)


class FixtureEnvelope(ContractModel):
    """Wrapper that marks a payload as a test fixture; production endpoints reject it."""

    is_test_fixture: Literal[True] = True
    fixture_id: ShortId
    payload: dict[str, Any]


def reject_fixture_wrapper(data: Any) -> None:
    """Raise if ``data`` is a test-fixture envelope (called by production endpoints)."""
    from scenelab.contracts.errors import PolicyDeniedError

    if isinstance(data, dict) and data.get("is_test_fixture") is not None:
        raise PolicyDeniedError(
            "test-fixture envelopes are not accepted by production endpoints",
            field="is_test_fixture",
        )
