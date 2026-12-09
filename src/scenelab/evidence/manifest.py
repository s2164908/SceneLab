"""Build a typed EvidenceManifest from a captured directory (plan T04/T05).

Every byte that enters the manifest is content-addressed into the artifact store, so the manifest
is a verifiable index rather than a copy of a directory listing.
"""

from __future__ import annotations

import json
import platform
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.episode import EpisodeInputs
from scenelab.contracts.evidence import (
    ArtifactKind,
    ArtifactRef,
    EvidenceManifest,
    ExecutionJob,
    FrameEvidence,
    HardwareProfile,
    content_storage_key,
)
from scenelab.contracts.scene import Pose, SceneSpec
from scenelab.storage.artifacts import ArtifactStore
from scenelab.workers.runtime import RuntimeLock

_NAMESPACE = uuid.UUID("6f6f9a4e-6c4e-4d1a-9f4c-51c0f0a2a001")
# Public alias: upload permits must derive the same artifact ids as the manifest builder.
MANIFEST_NAMESPACE = _NAMESPACE
_MIME = {
    ".png": "image/png",
    ".exr": "image/x-exr",
    ".json": "application/json",
    ".csv": "text/csv",
    ".xml": "application/xml",
    ".log": "text/plain",
}


def _store(
    store: ArtifactStore,
    job_id: uuid.UUID,
    relative: str,
    kind: ArtifactKind,
    payload: bytes,
    created_at: datetime,
) -> ArtifactRef:
    digest = sha256_hex(payload)
    store.put(content_storage_key(digest), payload)
    suffix = Path(relative).suffix.lower()
    return ArtifactRef(
        artifact_id=uuid.uuid5(_NAMESPACE, f"{job_id}:{relative}:{digest}"),
        kind=kind,
        content_sha256=digest,
        size_bytes=len(payload),
        mime_type=_MIME.get(suffix, "application/octet-stream"),
        storage_key=content_storage_key(digest),
        created_at=created_at,
    )


def _file(
    store: ArtifactStore,
    job_id: uuid.UUID,
    capture_dir: Path,
    relative: str,
    kind: ArtifactKind,
    created_at: datetime,
) -> ArtifactRef:
    return _store(store, job_id, relative, kind, (capture_dir / relative).read_bytes(), created_at)


def store_artifact(
    store: ArtifactStore,
    job_id: uuid.UUID,
    logical_name: str,
    kind: ArtifactKind,
    payload: bytes,
    created_at: datetime,
) -> ArtifactRef:
    """Public wrapper used by the error-evidence path to content-address logs and XML results."""
    return _store(store, job_id, logical_name, kind, payload, created_at)


def _pose(payload: dict[str, Any]) -> Pose:
    return Pose(
        x=float(payload["x"]),
        y=float(payload["y"]),
        z=float(payload["z"]),
        yaw_deg=float(payload["yaw_deg"]),
        pitch_deg=float(payload["pitch_deg"]),
        roll_deg=float(payload["roll_deg"]),
    )


def hardware_profile(
    lock: RuntimeLock, *, graphics_api: str, hardware_os: str | None = None
) -> HardwareProfile:
    return HardwareProfile(
        os=hardware_os or platform.system(),
        cpu=platform.processor() or platform.machine() or "unknown",
        gpu_name=lock.gpu_name,
        gpu_driver=lock.gpu_driver_version,
        graphics_api=graphics_api,
        unity_version=lock.editor_version,
        simulated=False,
    )


def build_manifest(
    capture_dir: Path,
    *,
    spec: SceneSpec,
    episode: EpisodeInputs,
    job: ExecutionJob,
    worker_id: str,
    template_sha256: str,
    runtime_lock_sha256: str,
    hardware: HardwareProfile,
    started_at: datetime,
    finished_at: datetime,
    store: ArtifactStore,
    approximation_notes: list[str] | None = None,
) -> EvidenceManifest:
    """Index a capture directory. Raises if the directory does not match the contract shape."""
    if spec.sha256() != job.candidate_snapshot_sha256:
        raise ValueError("the spec does not match the job's candidate snapshot hash")
    created = finished_at
    frames_payload = json.loads(
        (capture_dir / "frames" / "frames.json").read_text(encoding="utf-8")
    )
    frames: list[FrameEvidence] = []
    for entry in frames_payload.get("frames", []):
        rgb = _file(
            store, job.job_id, capture_dir, f"frames/{entry['rgb']}", ArtifactKind.RGB, created
        )
        linear = _file(
            store,
            job.job_id,
            capture_dir,
            f"frames/{entry['linear_hdr']}",
            ArtifactKind.LINEAR_HDR,
            created,
        )
        mask = _file(
            store, job.job_id, capture_dir, f"frames/{entry['mask']}", ArtifactKind.MASK, created
        )
        frames.append(
            FrameEvidence(
                camera_id=entry["camera_id"],
                sim_time_s=float(entry["sim_time_s"]),
                rgb_artifact_id=rgb.artifact_id,
                linear_hdr_artifact_id=linear.artifact_id,
                mask_artifact_id=mask.artifact_id,
                camera_matrix=[float(v) for v in entry["camera_matrix"]],
                projection_matrix=[float(v) for v in entry["projection_matrix"]],
                camera_pose=_pose(entry["camera_pose"]),
                robot_pose=_pose(entry["robot_pose"]),
                fixed_exposure_ev=float(entry["fixed_exposure_ev"]),
                width=int(entry["width"]),
                height=int(entry["height"]),
            )
        )
    editmode = _file(
        store, job.job_id, capture_dir, "editmode.xml", ArtifactKind.EDITMODE_XML, created
    )
    playmode = _file(
        store, job.job_id, capture_dir, "playmode.xml", ArtifactKind.PLAYMODE_XML, created
    )
    editor_log = _file(
        store, job.job_id, capture_dir, "editor.log", ArtifactKind.EDITOR_LOG, created
    )
    hierarchy = _file(
        store, job.job_id, capture_dir, "hierarchy.json", ArtifactKind.HIERARCHY, created
    )
    telemetry = _file(
        store, job.job_id, capture_dir, "telemetry.csv", ArtifactKind.TELEMETRY, created
    )
    gate_report = _file(
        store, job.job_id, capture_dir, "gate_report.json", ArtifactKind.GATE_REPORT, created
    )
    receipt_payload = json.loads((capture_dir / "build_receipt.json").read_text(encoding="utf-8"))
    compile_ok = bool(receipt_payload.get("success"))
    artifacts: list[ArtifactRef] = [
        editmode,
        playmode,
        editor_log,
        hierarchy,
        telemetry,
        gate_report,
    ]
    for entry in frames_payload.get("frames", []):
        for relative, kind in (
            (f"frames/{entry['rgb']}", ArtifactKind.RGB),
            (f"frames/{entry['linear_hdr']}", ArtifactKind.LINEAR_HDR),
            (f"frames/{entry['mask']}", ArtifactKind.MASK),
        ):
            artifacts.append(_file(store, job.job_id, capture_dir, relative, kind, created))
    manifest = EvidenceManifest(
        manifest_id=uuid.uuid5(_NAMESPACE, f"{job.job_id}:manifest"),
        run_id=job.run_id,
        candidate_id=job.candidate_id,
        job_id=job.job_id,
        attempt=job.attempt,
        fencing_token=max(1, job.fencing_token),
        spec_sha256=job.candidate_snapshot_sha256,
        template_sha256=template_sha256,
        runtime_lock_sha256=runtime_lock_sha256,
        worker_id=worker_id,
        hardware_profile=hardware,
        seed=episode.seed,
        episode_protocol_sha256=episode.protocol_sha256,
        episode_inputs=episode,
        started_at=started_at,
        finished_at=finished_at,
        approximation_notes=approximation_notes or [],
        exit_code=0 if compile_ok else 1,
        compile_ok=compile_ok,
        editmode_xml_artifact_id=editmode.artifact_id,
        playmode_xml_artifact_id=playmode.artifact_id,
        editor_log_artifact_id=editor_log.artifact_id,
        hierarchy_artifact_id=hierarchy.artifact_id,
        telemetry_artifact_id=telemetry.artifact_id,
        gate_report_artifact_id=gate_report.artifact_id,
        frames=frames,
        artifacts=artifacts,
    )
    return manifest
