"""The Stage 3.1 runtime lock (``config/runtime.v3.lock.json``).

The v3 lock repeats the worker facts, exact editor, template and shader-cache pins of the v2 runtime
lock for ``UnityProjectV3``. It is a separate file because the v2 template and lock remain frozen.
The lock is written only at RC0 (and RC2 after an allowed amendment), never during development.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel, Sha256Hex, loads_strict
from scenelab.contracts.v2.runtime_lock import ShaderCacheKey, ShaderCachePin, WarmLibraryPin
from scenelab.workers import library_cache
from scenelab.workers.runtime import (
    ExactEditorVersion,
    ExactPackageVersion,
    GraphicsApi,
    Identity,
    RuntimeLock,
    RuntimeVerification,
    template_sha256,
    verify_runtime,
)
from scenelab.workers.runtime_v2 import shader_cache_pins

LOCK_PATH: Final = Path("config") / "runtime.v3.lock.json"
TEMPLATE_DIR: Final = "UnityProjectV3"
SHADER_CATALOGUE_ID: Final = "procedural-v3-scenes-v1"


class RuntimeLockV3(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    gate: Literal["RC0", "RC2"] | None = None
    editor_version: ExactEditorVersion
    editor_path: str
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
    template_dir: Literal["UnityProjectV3"] = "UnityProjectV3"
    template_sha256: Sha256Hex
    shader_caches: list[ShaderCachePin] = Field(default_factory=list)
    warm_library_snapshots: list[WarmLibraryPin] = Field(default_factory=list)

    @model_validator(mode="after")
    def _pins_match_runtime(self) -> RuntimeLockV3:
        ids = [pin.key_id for pin in self.shader_caches]
        if ids != sorted(ids) or len(ids) != len(set(ids)):
            raise ValueError("shader_caches must be sorted, with one pin per key")
        keys: list[tuple[str, ShaderCacheKey]] = [
            (pin.key_id, pin.key) for pin in self.shader_caches
        ]
        keys += [(pin.key_id, pin.key) for pin in self.warm_library_snapshots]
        for key_id, key in keys:
            if (key.unity_version, key.graphics_api) != (
                self.editor_version,
                self.graphics_api,
            ):
                raise ValueError(f"pin {key_id} was built for another editor or graphics API")
        return self


def load_runtime_v3_lock(path: Path) -> RuntimeLockV3:
    """Load the V3 lock, rejecting duplicate keys, non-finite JSON and extra fields."""
    return RuntimeLockV3.model_validate(loads_strict(path.read_bytes()))


def as_runtime_lock(lock: RuntimeLockV3, repo: Path) -> RuntimeLock:
    """Project the V3 lock onto the worker verifier's common runtime shape."""
    return RuntimeLock(
        editor_version=lock.editor_version,
        editor_path=Path(lock.editor_path),
        editor_sha256=lock.editor_sha256,
        host_os=lock.host_os,
        gpu_name=lock.gpu_name,
        gpu_driver_version=lock.gpu_driver_version,
        urp_version=lock.urp_version,
        test_framework_version=lock.test_framework_version,
        packages_lock_sha256=lock.packages_lock_sha256,
        template_path=(repo / lock.template_dir).resolve(),
        template_sha256=lock.template_sha256,
        render_mode=lock.render_mode,
        licence_mode=lock.licence_mode,
        concurrent_worker_allowance=lock.concurrent_worker_allowance,
        graphics_api=lock.graphics_api,
    )


def verify_runtime_v3(lock: RuntimeLockV3, repo: Path) -> RuntimeVerification:
    """Verify the live worker and V3 template against the frozen runtime lock."""
    return verify_runtime(as_runtime_lock(lock, repo))


def build_runtime_v3_lock(
    runtime: RuntimeLock,
    repo: Path,
    store: Path,
    *,
    gate: Literal["RC0", "RC2"] | None = None,
    library_store: Path | None = None,
) -> RuntimeLockV3:
    if runtime.graphics_api is None:
        raise ValueError("the worker runtime lock pins no graphics API")
    template = repo / TEMPLATE_DIR
    if not template.is_dir():
        raise FileNotFoundError(f"{template} does not exist")
    digest = template_sha256(template)
    packages = hashlib.sha256(
        (template / "Packages" / "packages-lock.json").read_bytes()
    ).hexdigest()
    return RuntimeLockV3.model_validate(
        {
            "gate": gate,
            "editor_version": runtime.editor_version,
            "editor_path": str(runtime.editor_path),
            "editor_sha256": runtime.editor_sha256,
            "host_os": runtime.host_os,
            "gpu_name": runtime.gpu_name,
            "gpu_driver_version": runtime.gpu_driver_version,
            "graphics_api": runtime.graphics_api,
            "urp_version": runtime.urp_version,
            "test_framework_version": runtime.test_framework_version,
            "packages_lock_sha256": packages,
            "render_mode": runtime.render_mode,
            "licence_mode": runtime.licence_mode,
            "concurrent_worker_allowance": runtime.concurrent_worker_allowance,
            "template_dir": TEMPLATE_DIR,
            "template_sha256": digest,
            "shader_caches": [
                pin.model_dump(mode="json")
                for pin in shader_cache_pins(
                    store,
                    unity_version=runtime.editor_version,
                    graphics_api=runtime.graphics_api,
                    template_hash=digest,
                )
            ],
            # the primed warm Libraries of this tree (workers.library_cache), pinned by snapshot hash
            "warm_library_snapshots": (
                library_cache.pins(
                    library_store,
                    unity_version=runtime.editor_version,
                    graphics_api=runtime.graphics_api,
                    template_sha256=digest,
                )
                if library_store is not None
                else []
            ),
        }
    )


__all__ = [
    "LOCK_PATH",
    "SHADER_CATALOGUE_ID",
    "TEMPLATE_DIR",
    "RuntimeLockV3",
    "as_runtime_lock",
    "build_runtime_v3_lock",
    "load_runtime_v3_lock",
    "verify_runtime_v3",
]
