"""Content-addressed upload permits and bounded uploads (plan T05)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid5

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import ArtifactKind, ArtifactRef, content_storage_key
from scenelab.contracts.runs import UploadPermit, UploadRequest
from scenelab.evidence.manifest import MANIFEST_NAMESPACE
from scenelab.storage.artifacts import ArtifactStore

PERMIT_TTL_S = 300


def artifact_id_for(job_id: UUID, logical_name: str, content_sha256: str) -> UUID:
    return uuid5(MANIFEST_NAMESPACE, f"{job_id}:{logical_name}:{content_sha256}")


def issue_upload_permit(
    job_id: UUID,
    request: UploadRequest,
    *,
    now: datetime | None = None,
    allowed_kinds: tuple[ArtifactKind, ...] | None = None,
) -> UploadPermit:
    """Authorize exactly one content-addressed object for one job."""
    allowed = allowed_kinds or tuple(
        kind for kind in ArtifactKind if kind is not ArtifactKind.BUNDLE
    )
    if request.kind not in allowed:
        raise SceneLabError(
            f"artifact kind {request.kind.value} is not permitted",
            code=ErrorCode.POLICY_DENIED,
            field="kind",
        )
    issued = now or datetime.now(UTC)
    return UploadPermit(
        artifact_id=artifact_id_for(job_id, request.logical_name, request.content_sha256),
        logical_name=request.logical_name,
        storage_key=content_storage_key(request.content_sha256),
        max_bytes=request.size_bytes,
        expires_at=issued + timedelta(seconds=PERMIT_TTL_S),
        method="PUT",
        upload_url=None,
        headers={},
    )


def accept_upload(
    store: ArtifactStore,
    permit: UploadPermit,
    payload: bytes,
    *,
    kind: ArtifactKind,
    content_sha256: str,
    mime_type: str,
    now: datetime | None = None,
) -> ArtifactRef:
    """Validate a completed upload against its permit and store it content-addressed."""
    moment = now or datetime.now(UTC)
    if moment > permit.expires_at:
        raise SceneLabError("Upload permit has expired", code=ErrorCode.STALE_LEASE)
    if len(payload) != permit.max_bytes:
        raise SceneLabError(
            f"upload has {len(payload)} bytes, permit allows {permit.max_bytes}",
            code=ErrorCode.ARTIFACT_INVALID,
            field="size_bytes",
        )
    digest = sha256_hex(payload)
    if digest != content_sha256 or permit.storage_key != content_storage_key(digest):
        raise SceneLabError(
            "upload content does not match its declared hash",
            code=ErrorCode.ARTIFACT_INVALID,
            field="content_sha256",
        )
    try:
        store.put(permit.storage_key, payload)
    except Exception as exc:  # store outage is a retryable infrastructure failure
        raise SceneLabError(
            f"artifact store is unavailable: {exc}",
            code=ErrorCode.ARTIFACT_STORE_UNAVAILABLE,
        ) from exc
    return ArtifactRef(
        artifact_id=permit.artifact_id,
        kind=kind,
        content_sha256=digest,
        size_bytes=len(payload),
        mime_type=mime_type,
        storage_key=permit.storage_key,
        created_at=moment,
    )
