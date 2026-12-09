"""Upload permit and bounded content-addressed upload tests (plan T05)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.evidence import ArtifactKind, content_storage_key
from scenelab.contracts.runs import UploadRequest
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.workers.upload import accept_upload, issue_upload_permit


def _request(payload: bytes) -> UploadRequest:
    return UploadRequest(
        kind=ArtifactKind.MASK,
        logical_name="frames/chase_t0_mask.png",
        size_bytes=len(payload),
        content_sha256=sha256_hex(payload),
        mime_type="image/png",
    )


def test_permit_and_upload_round_trip():
    payload = b"mask-bytes"
    job_id = uuid.uuid4()
    permit = issue_upload_permit(job_id, _request(payload))
    assert permit.storage_key == content_storage_key(sha256_hex(payload))
    store = InMemoryArtifactStore()
    ref = accept_upload(
        store,
        permit,
        payload,
        kind=ArtifactKind.MASK,
        content_sha256=sha256_hex(payload),
        mime_type="image/png",
    )
    assert ref.artifact_id == permit.artifact_id
    assert store.get(ref.storage_key) == payload


def test_permit_rejects_disallowed_kind_and_expiry_and_mismatch():
    payload = b"mask-bytes"
    job_id = uuid.uuid4()
    with pytest.raises(Exception) as denied:
        issue_upload_permit(job_id, _request(payload), allowed_kinds=(ArtifactKind.RGB,))
    assert denied.value.code == ErrorCode.POLICY_DENIED
    permit = issue_upload_permit(job_id, _request(payload))
    with pytest.raises(Exception) as expired:
        accept_upload(
            InMemoryArtifactStore(),
            permit,
            payload,
            kind=ArtifactKind.MASK,
            content_sha256=sha256_hex(payload),
            mime_type="image/png",
            now=datetime.now(UTC) + timedelta(seconds=400),
        )
    assert expired.value.code == ErrorCode.STALE_LEASE
    with pytest.raises(Exception) as tampered:
        accept_upload(
            InMemoryArtifactStore(),
            permit,
            payload + b"!",
            kind=ArtifactKind.MASK,
            content_sha256=sha256_hex(payload + b"!"),
            mime_type="image/png",
        )
    assert tampered.value.code == ErrorCode.ARTIFACT_INVALID


def test_upload_reports_store_outage():
    payload = b"mask-bytes"
    permit = issue_upload_permit(uuid.uuid4(), _request(payload))

    class BrokenStore(InMemoryArtifactStore):
        def put(self, key: str, data: bytes) -> None:
            raise OSError("store is down")

    with pytest.raises(Exception) as outage:
        accept_upload(
            BrokenStore(),
            permit,
            payload,
            kind=ArtifactKind.MASK,
            content_sha256=sha256_hex(payload),
            mime_type="image/png",
        )
    assert outage.value.code == ErrorCode.ARTIFACT_STORE_UNAVAILABLE
