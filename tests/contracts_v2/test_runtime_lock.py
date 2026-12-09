"""The stage 3 runtime lock's contract (S3-B32): extra keys refused, pins keyed by their key's id, one per key, built for
the lock's own editor and graphics API; the store and the lock share one key-id formula."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

from scenelab.contracts.v2.runtime_lock import RuntimeLockV2, shader_cache_key_id
from scenelab.workers.shader_cache import CacheKey


def _key(catalogue: str = "b") -> dict[str, str]:
    return {
        "unity_version": "6000.3.25f1",
        "graphics_api": "Vulkan",
        "template_sha256": "a" * 64,
        "catalogue_sha256": catalogue * 64,
    }


def _pin(catalogue: str = "b") -> dict[str, Any]:
    key = _key(catalogue)
    return {"key_id": shader_cache_key_id(key), "key": key, "cache_sha256": "c" * 64}


def _lock(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "editor_version": "6000.3.25f1",
        "editor_path": "/home/worker/Unity/Editor/Unity",
        "editor_sha256": "e" * 64,
        "host_os": "Linux",
        "gpu_name": "NVIDIA GeForce RTX 3060 Laptop GPU",
        "gpu_driver_version": "595.99.02",
        "graphics_api": "Vulkan",
        "urp_version": "17.3.0",
        "test_framework_version": "1.6.0",
        "packages_lock_sha256": "f" * 64,
        "render_mode": "gpu",
        "licence_mode": "personal",
        "concurrent_worker_allowance": 1,
        "template_sha256": "a" * 64,
        "shader_caches": sorted([_pin("b"), _pin("d")], key=lambda p: p["key_id"]),
    }
    data.update(overrides)
    return data


def test_a_lock_round_trips_and_finds_its_pins() -> None:
    lock = RuntimeLockV2.model_validate(_lock())
    assert lock.template_dir == "UnityProjectV2" and lock.warm_library_snapshots == []
    again = RuntimeLockV2.model_validate(json.loads(lock.canonical_json()))
    assert again == lock and again.sha256() == lock.sha256()
    pin = lock.pin_for(shader_cache_key_id(_key("d")))
    assert pin is not None and pin.key.catalogue_sha256 == "d" * 64
    assert lock.pin_for("0" * 32) is None


def test_the_store_and_the_lock_share_one_key_id() -> None:
    assert CacheKey(**_key()).key_id() == shader_cache_key_id(_key())


@pytest.mark.parametrize(
    "change",
    [
        {"licence_key": "secret"},  # extra fields are refused
        {"shader_caches": [{**_pin(), "key_id": "0" * 32}]},  # a pin under another key's id
        {"shader_caches": [_pin("b"), _pin("b")]},  # one pin per key
        {"shader_caches": sorted([_pin("b"), _pin("d")], key=lambda p: p["key_id"], reverse=True)},
        {"graphics_api": "OpenGLCore"},  # the pins were built for Vulkan
        {"editor_version": "6000.3.26f1"},
        {"template_dir": "UnityProject"},  # the stage 2 template is runtime.lock.json's
    ],
)
def test_a_lock_that_cannot_pin_what_it_says_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RuntimeLockV2.model_validate(_lock(**change))
