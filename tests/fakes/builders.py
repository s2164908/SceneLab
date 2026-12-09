"""Builders for structurally valid contract objects.

``make_manifest`` produces a manifest whose artifacts are *dummy bytes* (not real images or XML), so
it is only suitable for contract-level and bookkeeping tests.  Real-looking evidence (decodable
PNG/EXR/mask, XML, CSV) comes from the simulated executor in ``scenelab.workers.simulated``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.episode import EPISODE_V1, EPISODE_V1_SHA256, make_episode_inputs
from scenelab.contracts.evidence import (
    EXPECTED_MIME,
    FRAME_IDS,
    ArtifactKind,
    ArtifactRef,
    EvidenceManifest,
    ExecutionJob,
    FrameEvidence,
    HardwareProfile,
    JobKind,
    JobStatus,
    content_storage_key,
)
from scenelab.contracts.runs import JobSnapshot
from scenelab.contracts.scene import Pose, SceneSpec

NS = uuid.UUID("11111111-2222-4333-8444-555555555555")
T0 = datetime(2026, 10, 4, 12, 0, 0, tzinfo=UTC)


def det_uuid(*parts: Any) -> UUID:
    return uuid.uuid5(NS, "/".join(str(p) for p in parts))


def make_artifact(
    kind: ArtifactKind, seed_text: str, *, created_at: datetime = T0
) -> tuple[ArtifactRef, bytes]:
    data = f"dummy-{kind.value}-{seed_text}".encode()
    sha = sha256_hex(data)
    ref = ArtifactRef(
        artifact_id=det_uuid("artifact", kind.value, seed_text),
        kind=kind,
        content_sha256=sha,
        size_bytes=len(data),
        mime_type=EXPECTED_MIME[kind][0],
        storage_key=content_storage_key(sha),
        created_at=created_at,
    )
    return ref, data


def make_job(
    spec: SceneSpec,
    *,
    kind: JobKind = JobKind.CANDIDATE,
    seed: int = 11,
    attempt: int = 1,
    status: JobStatus = JobStatus.READY,
    run_id: UUID | None = None,
    candidate_id: UUID | None = None,
    job_id: UUID | None = None,
) -> ExecutionJob:
    return ExecutionJob(
        job_id=job_id or det_uuid("job", spec.sha256(), seed),
        run_id=run_id or det_uuid("run", "default"),
        candidate_id=candidate_id or det_uuid("candidate", spec.sha256()),
        candidate_snapshot_sha256=spec.sha256(),
        kind=kind,
        seed=seed,
        attempt=attempt,
        status=status,
    )


def make_snapshot(spec: SceneSpec, job: ExecutionJob) -> JobSnapshot:
    return JobSnapshot(
        candidate_id=job.candidate_id,
        kind=job.kind,
        seed=job.seed,
        spec=spec,
        spec_sha256=spec.sha256(),
        episode_inputs=make_episode_inputs(spec, EPISODE_V1, job.seed),
    )


def make_manifest(
    spec: SceneSpec,
    *,
    seed: int = 11,
    attempt: int = 1,
    fencing_token: int = 1,
    job: ExecutionJob | None = None,
    worker_id: str = "unity-01",
) -> tuple[EvidenceManifest, dict[UUID, bytes]]:
    job = job or make_job(spec, seed=seed, attempt=attempt)
    tag = f"{job.job_id}-{attempt}"
    artifacts: list[ArtifactRef] = []
    blobs: dict[UUID, bytes] = {}

    def add(kind: ArtifactKind, name: str) -> UUID:
        ref, data = make_artifact(kind, f"{tag}-{name}")
        artifacts.append(ref)
        blobs[ref.artifact_id] = data
        return ref.artifact_id

    ids = {
        "editmode_xml": add(ArtifactKind.EDITMODE_XML, "editmode"),
        "playmode_xml": add(ArtifactKind.PLAYMODE_XML, "playmode"),
        "editor_log": add(ArtifactKind.EDITOR_LOG, "log"),
        "hierarchy": add(ArtifactKind.HIERARCHY, "hierarchy"),
        "telemetry": add(ArtifactKind.TELEMETRY, "telemetry"),
        "gate_report": add(ArtifactKind.GATE_REPORT, "gates"),
    }
    robot_pose = make_snapshot(spec, job).episode_inputs.effective_robot_pose
    frames = []
    for fid in FRAME_IDS:
        cam, _, t = fid.partition("@t")
        cam_pose = next(c.pose for c in spec.cameras if c.camera_id == cam)
        frames.append(
            FrameEvidence(
                camera_id=cam,  # type: ignore[arg-type]
                sim_time_s=float(t),
                rgb_artifact_id=add(ArtifactKind.RGB, f"{fid}-rgb"),
                linear_hdr_artifact_id=add(ArtifactKind.LINEAR_HDR, f"{fid}-hdr"),
                mask_artifact_id=add(ArtifactKind.MASK, f"{fid}-mask"),
                camera_matrix=[
                    1.0,
                    0,
                    0,
                    0,
                    0,
                    1.0,
                    0,
                    0,
                    0,
                    0,
                    1.0,
                    0,
                    cam_pose.x,
                    cam_pose.y,
                    cam_pose.z,
                    1.0,
                ],
                projection_matrix=[1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, -1.0, -1.0, 0, 0, -0.1, 0],
                camera_pose=Pose(**cam_pose.model_dump()),
                robot_pose=robot_pose,
                fixed_exposure_ev=spec.lighting.fixed_exposure_ev,
                width=1280,
                height=720,
            )
        )
    manifest = EvidenceManifest(
        manifest_id=det_uuid("manifest", tag),
        run_id=job.run_id,
        candidate_id=job.candidate_id,
        job_id=job.job_id,
        attempt=attempt,
        fencing_token=fencing_token,
        spec_sha256=spec.sha256(),
        extension_sha256=None,
        template_sha256=sha256_hex("test-template"),
        runtime_lock_sha256=sha256_hex("test-runtime-lock"),
        worker_id=worker_id,
        hardware_profile=HardwareProfile(
            os="test",
            cpu="test",
            gpu_name="NONE (test fixture)",
            gpu_driver="n/a",
            graphics_api="n/a",
            unity_version="n/a",
            simulated=True,
        ),
        seed=seed,
        episode_protocol_sha256=EPISODE_V1_SHA256,
        episode_inputs=make_episode_inputs(spec, EPISODE_V1, seed),
        started_at=T0,
        finished_at=T0,
        approximation_notes=list(spec.lighting.approximation_notes),
        exit_code=0,
        compile_ok=True,
        editmode_xml_artifact_id=ids["editmode_xml"],
        playmode_xml_artifact_id=ids["playmode_xml"],
        editor_log_artifact_id=ids["editor_log"],
        hierarchy_artifact_id=ids["hierarchy"],
        telemetry_artifact_id=ids["telemetry"],
        gate_report_artifact_id=ids["gate_report"],
        frames=frames,
        artifacts=artifacts,
    )
    return manifest, blobs


_ = EPISODE_V1  # re-exported for tests that build protocols
