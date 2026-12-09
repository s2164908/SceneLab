"""Content-addressed artifact stores: key safety, hash checks, verified reads, outage behaviour."""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from scenelab.contracts.errors import ArtifactInvalidError, ArtifactStoreUnavailableError
from scenelab.contracts.evidence import ArtifactKind, ArtifactRef, content_storage_key
from scenelab.storage.artifacts import (
    InMemoryArtifactStore,
    LocalArtifactStore,
    S3ArtifactStore,
    StoreReader,
    key_hash,
    validate_key,
)
from tests.workers import support


def _ref(data: bytes, **over) -> ArtifactRef:
    sha = hashlib.sha256(data).hexdigest()
    fields = dict(
        artifact_id=uuid4(),
        kind=ArtifactKind.LOG,
        content_sha256=sha,
        size_bytes=len(data),
        mime_type="text/plain",
        storage_key=content_storage_key(sha),
        created_at=datetime.now(UTC),
    )
    fields.update(over)
    return ArtifactRef(**fields)


@pytest.fixture(params=["memory", "local", "s3"])
def store(request, tmp_path):
    if request.param == "memory":
        yield InMemoryArtifactStore()
    elif request.param == "local":
        yield LocalArtifactStore(tmp_path / "store")
    else:
        import boto3
        from moto import mock_aws

        with mock_aws():
            client = boto3.client(
                "s3", region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="y"
            )
            client.create_bucket(Bucket="scenelab-test")
            yield S3ArtifactStore(client, "scenelab-test")


def test_put_get_exists_size_delete(store):
    data = b"hello evidence"
    ref = _ref(data)
    assert not store.exists(ref.storage_key)
    store.put(ref.storage_key, data)
    assert store.exists(ref.storage_key) and store.size(ref.storage_key) == len(data)
    assert store.get(ref.storage_key) == data
    store.put(ref.storage_key, data)  # idempotent
    store.delete(ref.storage_key)
    assert not store.exists(ref.storage_key)
    with pytest.raises(ArtifactInvalidError):
        store.get(ref.storage_key)


def test_content_addressed_keys_refuse_wrong_content(store):
    ref = _ref(b"right")
    with pytest.raises(ArtifactInvalidError):
        store.put(ref.storage_key, b"wrong")
    assert not store.exists(ref.storage_key)


@pytest.mark.parametrize(
    "key", ["", "/abs", "../x", "a/../b", "a//b", "a\\b", "a/./b", "x\x00y", "k" * 401]
)
def test_unsafe_keys_are_rejected(store, key):
    with pytest.raises(ArtifactInvalidError):
        store.put(key, b"x")
    with pytest.raises(ArtifactInvalidError):
        validate_key(key)


def test_key_hash_extraction():
    sha = hashlib.sha256(b"x").hexdigest()
    assert key_hash(content_storage_key(sha)) == sha
    assert key_hash(f"cas/sha256/zz/{sha}") is None
    assert key_hash("runs/1/log.txt") is None


def test_store_reader_verifies_size_and_hash(store):
    data = b"a frame"
    ref = _ref(data)
    store.put(ref.storage_key, data)
    assert StoreReader(store).read(ref) == data
    with pytest.raises(ArtifactInvalidError, match="manifest says"):
        StoreReader(store).read(_ref(data, size_bytes=len(data) + 1, storage_key=ref.storage_key))
    missing = _ref(b"never stored")
    with pytest.raises(ArtifactInvalidError, match="missing"):
        StoreReader(store).read(missing)


def test_corrupt_object_is_caught_by_the_reader():
    store = InMemoryArtifactStore()
    data = b"original bytes"
    ref = _ref(data)
    store.put(ref.storage_key, data)
    store.corrupt(ref.storage_key, b"tampered bytes")  # same length is the nasty case
    store.corrupt(ref.storage_key, b"X" * len(data))
    with pytest.raises(ArtifactInvalidError, match="hash"):
        StoreReader(store).read(ref)
    assert StoreReader(store, verify=False).read(ref) == b"X" * len(data)


def test_outage_is_a_distinct_retryable_error():
    store = InMemoryArtifactStore()
    store.outage = True
    with pytest.raises(ArtifactStoreUnavailableError) as exc:
        store.put(content_storage_key(hashlib.sha256(b"x").hexdigest()), b"x")
    assert exc.value.retryable is True and exc.value.code == "ARTIFACT_STORE_UNAVAILABLE"


@pytest.mark.parametrize("link_kind", ["symlink", "junction"])
def test_local_store_cannot_escape_its_root(tmp_path, link_kind):
    """A key may not leave the store through a link. Symlinks need a privilege on Windows (skipped
    with the reason when it is missing); NTFS junctions need none, so the same escape is exercised
    there without elevation."""
    if link_kind == "symlink" and not support.can_create_symlinks():
        pytest.skip(
            "creating symlinks needs Developer Mode or elevation on Windows (WinError 1314)"
        )
    if link_kind == "junction" and not support.IS_WINDOWS:
        pytest.skip("NTFS junctions exist only on Windows")
    local = LocalArtifactStore(tmp_path / "root")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "secret.txt").write_text("s")
    (tmp_path / "secret.txt").write_text("s")
    with pytest.raises(ArtifactInvalidError):
        local.get("../secret.txt")
    link = tmp_path / "root" / "link"
    if link_kind == "symlink":
        link.symlink_to(elsewhere)
    else:
        support.make_junction(link, elsewhere)
    try:
        with pytest.raises(ArtifactInvalidError):
            local.get("link/secret.txt")
        with pytest.raises(ArtifactInvalidError):
            local.put("link/new.bin", b"must not be written outside the store")
        assert not (elsewhere / "new.bin").exists()
    finally:
        if link_kind == "junction":
            os.unlink(link)  # the link only; its target is untouched
