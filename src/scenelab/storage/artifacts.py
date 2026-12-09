"""Content-addressed artifact storage (plan §2.3, ``artifacts``; T05 verification reads through it).

Keys are ``cas/sha256/<aa>/<sha256>``: the object key *is* the content hash, so a write whose
bytes do not hash to the key is refused and a read can always be re-verified.  Backends:

* :class:`InMemoryArtifactStore` — tests; supports a simulated outage.
* :class:`LocalArtifactStore` — single-machine dev; atomic writes under a root directory.
* :class:`S3ArtifactStore` — any S3-compatible endpoint (MinIO, AWS) through boto3.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from scenelab.contracts.errors import ArtifactInvalidError, ArtifactStoreUnavailableError
from scenelab.contracts.evidence import ArtifactRef

_CAS_KEY = re.compile(r"^cas/sha256/([0-9a-f]{2})/([0-9a-f]{64})$")


def key_hash(key: str) -> str | None:
    """Return the SHA-256 embedded in a content-addressed key, or ``None`` for other keys."""
    m = _CAS_KEY.match(key)
    return m.group(2) if m and m.group(2).startswith(m.group(1)) else None


def validate_key(key: str) -> str:
    if (
        not key
        or key.startswith("/")
        or "\\" in key
        or "\x00" in key
        or any(part in ("", ".", "..") for part in key.split("/"))
        or len(key) > 400
    ):
        raise ArtifactInvalidError(f"unsafe storage key {key!r}", field="storage_key")
    return key


@runtime_checkable
class ArtifactStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def size(self, key: str) -> int: ...

    def delete(self, key: str) -> None: ...


class _CasChecks:
    @staticmethod
    def check_write(key: str, data: bytes) -> None:
        validate_key(key)
        expected = key_hash(key)
        if expected is not None and hashlib.sha256(data).hexdigest() != expected:
            raise ArtifactInvalidError(
                "content does not match its content-addressed key", field="storage_key"
            )


class InMemoryArtifactStore(_CasChecks):
    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}
        self._lock = threading.Lock()
        self.outage = False
        self.reads = 0
        self.writes = 0

    def _check(self) -> None:
        if self.outage:
            raise ArtifactStoreUnavailableError("artifact store outage (simulated)")

    def put(self, key: str, data: bytes) -> None:
        self._check()
        self.check_write(key, data)
        with self._lock:
            self._objects[key] = bytes(data)
            self.writes += 1

    def get(self, key: str) -> bytes:
        self._check()
        validate_key(key)
        with self._lock:
            self.reads += 1
            try:
                return self._objects[key]
            except KeyError:
                raise ArtifactInvalidError(
                    f"artifact {key} is missing", field="storage_key"
                ) from None

    def exists(self, key: str) -> bool:
        self._check()
        validate_key(key)
        return key in self._objects

    def size(self, key: str) -> int:
        return len(self.get(key))

    def delete(self, key: str) -> None:
        self._check()
        self._objects.pop(validate_key(key), None)

    def corrupt(self, key: str, data: bytes) -> None:
        """Test hook: overwrite an object bypassing the content-address check."""
        self._objects[key] = data

    def keys(self) -> list[str]:
        return sorted(self._objects)


class LocalArtifactStore(_CasChecks):
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / validate_key(key)).resolve()
        if self.root not in path.parents:
            raise ArtifactInvalidError(f"unsafe storage key {key!r}", field="storage_key")
        return path

    def put(self, key: str, data: bytes) -> None:
        self.check_write(key, data)
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".part-")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, path)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
        except OSError as exc:
            raise ArtifactStoreUnavailableError(f"cannot write artifact: {exc}") from exc

    def get(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            raise ArtifactInvalidError(f"artifact {key} is missing", field="storage_key") from None
        except OSError as exc:
            raise ArtifactStoreUnavailableError(f"cannot read artifact: {exc}") from exc

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def size(self, key: str) -> int:
        try:
            return self._path(key).stat().st_size
        except FileNotFoundError:
            raise ArtifactInvalidError(f"artifact {key} is missing", field="storage_key") from None

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class S3ArtifactStore(_CasChecks):
    """S3-compatible backend (MinIO in compose).  ``client`` is a boto3 S3 client."""

    def __init__(self, client: Any, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def _wrap(self, exc: Exception) -> Exception:
        from botocore.exceptions import BotoCoreError, ClientError

        if isinstance(exc, ClientError):
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return ArtifactInvalidError("artifact is missing", field="storage_key")
        if isinstance(exc, (ClientError, BotoCoreError)):
            return ArtifactStoreUnavailableError(f"object store error: {type(exc).__name__}")
        return exc

    def put(self, key: str, data: bytes) -> None:
        self.check_write(key, data)
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        except Exception as exc:
            raise self._wrap(exc) from exc

    def get(self, key: str) -> bytes:
        validate_key(key)
        try:
            return bytes(self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read())
        except Exception as exc:
            raise self._wrap(exc) from exc

    def exists(self, key: str) -> bool:
        validate_key(key)
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception as exc:
            wrapped = self._wrap(exc)
            if isinstance(wrapped, ArtifactInvalidError):
                return False
            raise wrapped from exc

    def size(self, key: str) -> int:
        validate_key(key)
        try:
            return int(self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"])
        except Exception as exc:
            raise self._wrap(exc) from exc

    def delete(self, key: str) -> None:
        validate_key(key)
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise self._wrap(exc) from exc


@runtime_checkable
class ArtifactReader(Protocol):
    """Read an artifact by its manifest reference (``calculate_metrics`` consumes this)."""

    def read(self, ref: ArtifactRef) -> bytes: ...


class StoreReader:
    """Reads through a store and re-verifies size and SHA-256 against the manifest reference."""

    def __init__(self, store: ArtifactStore, *, verify: bool = True) -> None:
        self.store = store
        self.verify = verify

    def read(self, ref: ArtifactRef) -> bytes:
        data = self.store.get(ref.storage_key)
        if self.verify:
            if len(data) != ref.size_bytes:
                raise ArtifactInvalidError(
                    f"artifact {ref.artifact_id} has {len(data)} bytes, manifest says {ref.size_bytes}",
                    field=str(ref.artifact_id),
                )
            if hashlib.sha256(data).hexdigest() != ref.content_sha256:
                raise ArtifactInvalidError(
                    f"artifact {ref.artifact_id} content hash does not match its manifest entry",
                    field=str(ref.artifact_id),
                )
        return data
