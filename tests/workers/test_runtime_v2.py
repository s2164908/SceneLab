"""Building, checking and projecting the stage 3 runtime lock (S3-B32): the worker facts come from the stage 2 lock, the
template is UnityProjectV2, and only the store's usable entries for that template, editor and graphics API are pinned.
Nothing here writes config/runtime.v2.lock.json: the lock is written at the G1c and G3 freezes."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from scenelab.workers import shader_cache as sc
from scenelab.workers.runtime import load_runtime_lock, template_sha256
from scenelab.workers.runtime_v2 import as_runtime_lock, build_runtime_v2_lock

REPO = Path(__file__).resolve().parents[2]
RUNTIME = load_runtime_lock(REPO / "config" / "runtime.lock.json")
TEMPLATE_HASH = template_sha256(REPO / "UnityProjectV2")


def _publish(store: Path, tmp: Path, key: sc.CacheKey, **source: str) -> sc.CacheEntry:
    ws = tmp / f"ws-{key.key_id()}"
    (ws / "Library" / "ShaderCache" / "shader").mkdir(parents=True)
    (ws / "Library" / "ShaderCache" / "shader" / "v.bin").write_bytes(key.key_id().encode())
    (ws / "Library" / "ShaderCache.db").write_bytes(b"db")
    entry, why = sc.publish(ws, key, store, source=dict(source))
    assert entry is not None, why
    return entry


@pytest.fixture
def keys() -> dict[str, sc.CacheKey]:
    base = sc.CacheKey(
        unity_version=RUNTIME.editor_version,
        graphics_api=RUNTIME.graphics_api or "Vulkan",
        template_sha256=TEMPLATE_HASH,
        catalogue_sha256="1" * 64,
    )
    return {
        "apartment": base,
        "yard": replace(base, catalogue_sha256="2" * 64),
        "yard_staged": replace(base, template_sha256="3" * 64, catalogue_sha256="2" * 64),
        "old_template": replace(base, template_sha256="4" * 64),
        "other_editor": replace(base, unity_version="6000.3.26f1"),
        "damaged": replace(base, catalogue_sha256="5" * 64),
    }


def test_the_lock_pins_the_stores_usable_entries_for_this_template(
    tmp_path: Path, keys: dict[str, sc.CacheKey]
) -> None:
    store = tmp_path / "store"
    expected = {
        _publish(store, tmp_path, keys["apartment"]).key.key_id(),
        _publish(store, tmp_path, keys["yard"]).key.key_id(),
        # a staged key is pinned when the job that published it staged onto this template
        _publish(store, tmp_path, keys["yard_staged"], template_sha256=TEMPLATE_HASH).key.key_id(),
    }
    _publish(store, tmp_path, keys["old_template"])
    _publish(store, tmp_path, keys["other_editor"])
    damaged = _publish(store, tmp_path, keys["damaged"])
    os.chmod(damaged.path, 0o755)
    os.chmod(damaged.path / "ShaderCache.db", 0o644)
    (damaged.path / "ShaderCache.db").write_bytes(b"changed")
    lock = build_runtime_v2_lock(RUNTIME, REPO, store, gate="G1c")
    assert {p.key_id for p in lock.shader_caches} == expected
    assert [p.key_id for p in lock.shader_caches] == sorted(expected)
    assert lock.template_sha256 == TEMPLATE_HASH and lock.gate == "G1c"
    assert (lock.editor_version, lock.editor_sha256) == (
        RUNTIME.editor_version,
        RUNTIME.editor_sha256,
    )
    assert lock.warm_library_snapshots == []


def test_the_projection_verifies_the_v2_template(tmp_path: Path) -> None:
    lock = build_runtime_v2_lock(RUNTIME, REPO, tmp_path / "empty-store")
    projected = as_runtime_lock(lock, REPO)
    assert projected.template_path == (REPO / "UnityProjectV2").resolve()
    assert (
        projected.template_sha256 == TEMPLATE_HASH and projected.graphics_api == lock.graphics_api
    )
    assert projected.editor_sha256 == RUNTIME.editor_sha256


def test_the_writer_writes_only_at_a_gate_and_checks_against_the_store(
    tmp_path: Path, keys: dict[str, sc.CacheKey], capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts import write_runtime_v2_lock as writer

    store, out = tmp_path / "store", tmp_path / "runtime.v2.lock.json"
    _publish(store, tmp_path, keys["apartment"])
    base = ["--store", str(store), "--out", str(out)]
    assert writer.main(["--check", *base]) == 1  # nothing written yet
    assert "written at the G1c and G3 freezes" in json.loads(capsys.readouterr().out)["error"]
    assert writer.main(["--write", *base]) == 2 and not out.exists()  # --write needs --gate
    capsys.readouterr()
    assert writer.main(["--write", "--gate", "G1c", *base]) == 0
    capsys.readouterr()
    assert writer.main(["--check", *base]) == 0
    capsys.readouterr()
    _publish(store, tmp_path, keys["yard"])  # the store gained a key since the freeze
    assert writer.main(["--check", *base]) == 1
    assert json.loads(capsys.readouterr().out)["differs"] == ["shader_caches"]
