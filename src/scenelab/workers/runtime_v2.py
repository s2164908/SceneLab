"""The stage 3 runtime lock at work (``contracts.v2.runtime_lock.RuntimeLockV2``, S3-B32): load it, verify the worker
against it, and build it from the stage 2 lock's worker facts, ``UnityProjectV2`` and the shader-cache store.

Verification reuses ``workers.runtime.verify_runtime``: the v2 lock is projected onto a ``RuntimeLock`` whose template is
``UnityProjectV2`` (``as_runtime_lock``), so the editor's bytes and version, the host, the process containment, the
project's editor pin, the packages and the template hash are checked exactly as stage 2 checks its own.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.runtime_lock import (
    TEMPLATE_DIR,
    RuntimeLockV2,
    ShaderCacheKey,
    ShaderCachePin,
)
from scenelab.workers import shader_cache
from scenelab.workers.runtime import (
    RuntimeLock,
    RuntimeVerification,
    template_sha256,
    verify_runtime,
)


def load_runtime_v2_lock(path: Path) -> RuntimeLockV2:
    """Load the lock; reject duplicate keys, nonfinite JSON and extra fields."""
    return RuntimeLockV2.model_validate(loads_strict(path.read_bytes()))


def as_runtime_lock(lock: RuntimeLockV2, repo: Path) -> RuntimeLock:
    """The v2 lock as a ``RuntimeLock`` whose template is this checkout's ``UnityProjectV2`` (what launches and checks use)."""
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


def verify_runtime_v2(lock: RuntimeLockV2, repo: Path) -> RuntimeVerification:
    return verify_runtime(as_runtime_lock(lock, repo))


def _belongs_to(entry: dict[str, object], key: ShaderCacheKey, template_hash: str) -> bool:
    """An entry built on this template: unstaged (its key's template hash is the template's) or staged on it (the job
    that published it recorded the template it staged onto)."""
    built_from = entry.get("built_from")
    staged_on = built_from.get("template_sha256") if isinstance(built_from, dict) else None
    return key.template_sha256 == template_hash or staged_on == template_hash


def shader_cache_pins(
    store: Path, *, unity_version: str, graphics_api: str, template_hash: str
) -> list[ShaderCachePin]:
    """The store's usable entries for this editor, graphics API and template, sorted by key id."""
    import json

    pins = []
    for directory in sorted(store.iterdir()) if store.is_dir() else []:
        if directory.name.startswith(".") or not (directory / "entry.json").is_file():
            continue
        entry = json.loads((directory / "entry.json").read_text(encoding="utf-8"))
        key = ShaderCacheKey.model_validate(entry["key"])
        if (key.unity_version, key.graphics_api) != (unity_version, graphics_api):
            continue
        if not _belongs_to(entry, key, template_hash):
            continue
        found, _ = shader_cache.lookup(shader_cache.CacheKey(**key.model_dump(mode="json")), store)
        if found is None:
            continue  # a damaged entry is never pinned
        pins.append(
            ShaderCachePin(key_id=found.key.key_id(), key=key, cache_sha256=found.cache_sha256)
        )
    return sorted(pins, key=lambda p: p.key_id)


def build_runtime_v2_lock(
    runtime: RuntimeLock, repo: Path, store: Path, *, gate: str | None = None
) -> RuntimeLockV2:
    """The lock as the worker, the template and the store stand now: the stage 2 lock's worker facts (verified before
    every job), ``UnityProjectV2``'s template and packages-lock hashes, and the store's pins for that template."""
    if runtime.graphics_api is None:
        raise ValueError("the stage 2 lock pins no graphics API; stage 3 runs on a pinned device")
    template = repo / TEMPLATE_DIR
    template_hash = template_sha256(template)
    packages = hashlib.sha256(
        (template / "Packages" / "packages-lock.json").read_bytes()
    ).hexdigest()
    return RuntimeLockV2.model_validate(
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
            "template_sha256": template_hash,
            "shader_caches": [
                p.model_dump(mode="json")
                for p in shader_cache_pins(
                    store,
                    unity_version=runtime.editor_version,
                    graphics_api=runtime.graphics_api,
                    template_hash=template_hash,
                )
            ],
        }
    )
