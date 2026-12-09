"""The frames of a manifest as hash-verified images, ready for the vision critic."""

from __future__ import annotations

from scenelab.contracts.agents import VerifiedFrame
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import EvidenceManifest
from scenelab.storage.artifacts import ArtifactReader


def verified_frames(manifest: EvidenceManifest, reader: ArtifactReader) -> list[VerifiedFrame]:
    """The manifest's RGB frames in canonical order, each re-read through the verifying reader."""
    frames: list[VerifiedFrame] = []
    for frame in manifest.frames:
        ref = manifest.artifact(frame.rgb_artifact_id)
        if ref is None:
            raise SceneLabError(
                "manifest references a missing frame", code=ErrorCode.ARTIFACT_INVALID
            )
        payload = reader.read(ref)
        frames.append(
            VerifiedFrame(
                frame_id=frame.frame_id,
                camera_id=frame.camera_id,
                sim_time_s=frame.sim_time_s,
                rgb_png=payload,
                rgb_sha256=sha256_hex(payload),
            )
        )
    return frames
