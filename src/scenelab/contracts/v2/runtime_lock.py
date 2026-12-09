"""The stage 3 runtime lock, ``config/runtime.v2.lock.json`` (S3-B32; the manager's decision of 23 Oct).

``config/runtime.lock.json`` stays as it is: the held-out pilot pins its sha256 (``benchmarks/heldout_v1.lock.json``), its
``RuntimeLock`` forbids extra keys, and it pins the stage 2 template. The stage 3 lock sits beside it, as
``models.v2.lock.json`` sits beside ``models.lock.json``, and pins what a stage 3 campaign job runs on:

* the facts the v2 suite verifies before any launch (``workers.runtime.verify_runtime`` on ``as_runtime_lock``): the editor
  (version, path, sha256), the host, the GPU and its driver, the graphics API, URP and the test framework, the packages
  lock, licence and render mode;
* ``UnityProjectV2``'s template hash;
* ``shader_caches``: the shader-cache store's entries a campaign may seed from (``workers.shader_cache``), each by its key
  and the sha256 of its manifest. With ``--shader-cache locked`` the suite seeds only from a pinned ``cache_sha256`` and
  never publishes; a missing or damaged pinned entry stops the job before any launch with ATTENTION (exit 3), because an
  unseeded job costs about 8 s more of worker wall and would unbalance KD7's per-cell worker-seconds;
* ``warm_library_snapshots``: reserved for the rest of S3-B32, the full warm-``Library`` snapshot, empty until it exists.

**When it is written.** Not before a freeze: ``scripts/write_runtime_v2_lock.py --write`` writes it at G1c (template and
catalogue hashes frozen) and again at G3 (Prereg-1), from the template and the store as they are then. Until then dev runs
and validations use ``--shader-cache auto`` and no lock file is committed.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, Sha256Hex, canonical_json_bytes, sha256_hex
from scenelab.workers.runtime import (
    ExactEditorVersion,
    ExactPackageVersion,
    GraphicsApi,
    Identity,
)

LOCK_PATH: Final = "config/runtime.v2.lock.json"
TEMPLATE_DIR: Final = "UnityProjectV2"
SHADER_CACHE_SCHEMA: Final = "1.0"  # workers.shader_cache.SCHEMA_VERSION: part of every key id
KeyId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


def shader_cache_key_id(key: dict[str, str]) -> str:
    """A shader-cache key's id: the first 32 hex digits of the sha256 of its canonical JSON with the store's schema."""
    return sha256_hex(canonical_json_bytes({"schema_version": SHADER_CACHE_SCHEMA, **key}))[:32]


class ShaderCacheKey(ContractModel):
    """``workers.shader_cache.CacheKey``: the workspace's template hash is as the first launch sees it (staged bytes in)."""

    unity_version: ExactEditorVersion
    graphics_api: GraphicsApi
    template_sha256: Sha256Hex
    catalogue_sha256: Sha256Hex


class ShaderCachePin(ContractModel):
    key_id: KeyId
    key: ShaderCacheKey
    cache_sha256: Sha256Hex  # the store entry's manifest sha256

    @model_validator(mode="after")
    def _key_id_is_the_keys(self) -> ShaderCachePin:
        if shader_cache_key_id(self.key.model_dump(mode="json")) != self.key_id:
            raise ValueError(f"key_id {self.key_id} is not the id of its key")
        return self


class WarmLibraryPin(ContractModel):
    """Reserved for the rest of S3-B32 (the full warm ``Library`` per template and bundle, 05 §12.2)."""

    key_id: KeyId
    key: ShaderCacheKey
    snapshot_sha256: Sha256Hex


class RuntimeLockV2(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    gate: Literal["G1c", "G2a", "G2b", "G3"] | None = None  # the freeze it was written at
    editor_version: ExactEditorVersion
    editor_path: str  # absolute on the worker; checked by verify_runtime
    editor_sha256: Sha256Hex
    host_os: Literal["Darwin", "Linux", "Windows"]
    gpu_name: Identity
    gpu_driver_version: Identity
    graphics_api: GraphicsApi
    urp_version: ExactPackageVersion
    test_framework_version: ExactPackageVersion
    packages_lock_sha256: Sha256Hex
    render_mode: Literal["gpu"]
    licence_mode: Literal["personal", "pro", "enterprise", "build_server"]
    concurrent_worker_allowance: Annotated[int, Field(strict=True, ge=1, le=2)]
    template_dir: Literal["UnityProjectV2"] = "UnityProjectV2"
    template_sha256: Sha256Hex
    shader_caches: list[ShaderCachePin] = Field(default_factory=list)
    warm_library_snapshots: list[WarmLibraryPin] = Field(default_factory=list)

    @model_validator(mode="after")
    def _pins_match_the_runtime(self) -> RuntimeLockV2:
        ids = [p.key_id for p in self.shader_caches]
        if ids != sorted(ids) or len(set(ids)) != len(ids):
            raise ValueError("shader_caches must be sorted by key_id, one pin per key")
        keys: list[tuple[str, ShaderCacheKey]] = [(p.key_id, p.key) for p in self.shader_caches]
        keys += [(p.key_id, p.key) for p in self.warm_library_snapshots]
        for key_id, key in keys:
            if (key.unity_version, key.graphics_api) != (self.editor_version, self.graphics_api):
                raise ValueError(f"pin {key_id} was built for another editor or graphics API")
        return self

    def canonical_json(self) -> bytes:
        return canonical_json_bytes(self.model_dump(mode="json"))

    def sha256(self) -> str:
        return sha256_hex(self.canonical_json())

    def pin_for(self, key_id: str) -> ShaderCachePin | None:
        return next((p for p in self.shader_caches if p.key_id == key_id), None)
