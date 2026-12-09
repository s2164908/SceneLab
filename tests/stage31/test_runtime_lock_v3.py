from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.write_runtime_v3_lock import main as write_runtime_lock_main

from scenelab.stage31.runtime_lock_v3 import (
    RuntimeLockV3,
    as_runtime_lock,
    build_runtime_v3_lock,
    load_runtime_v3_lock,
)
from scenelab.workers.runtime import RuntimeLock, template_sha256


def _runtime() -> RuntimeLock:
    return RuntimeLock(
        editor_version="6000.3.25f1",
        editor_path="/opt/Unity/Editor/Unity",
        editor_sha256="a" * 64,
        host_os="Linux",
        gpu_name="Test GPU",
        gpu_driver_version="1.0",
        urp_version="17.3.0",
        test_framework_version="1.6.0",
        packages_lock_sha256="b" * 64,
        template_path="/opt/UnityProject",
        template_sha256="c" * 64,
        render_mode="gpu",
        licence_mode="personal",
        concurrent_worker_allowance=1,
        graphics_api="Vulkan",
    )


def _repo(tmp_path: Path) -> Path:
    project = tmp_path / "UnityProjectV3"
    for relative in (
        "Assets/SceneLabV3/placeholder.txt",
        "Packages/packages-lock.json",
        "Packages/manifest.json",
        "ProjectSettings/ProjectVersion.txt",
    ):
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{relative}\n", encoding="utf-8")
    return tmp_path


def test_v3_lock_pins_the_v3_template_and_projects_to_the_worker_verifier(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    lock = build_runtime_v3_lock(
        _runtime(),
        repo,
        tmp_path / "missing-shader-store",
        gate="RC0",
    )

    assert lock.template_dir == "UnityProjectV3"
    assert lock.template_sha256 == template_sha256(repo / "UnityProjectV3")
    assert lock.shader_caches == []
    projected = as_runtime_lock(lock, repo)
    assert projected.template_path == (repo / "UnityProjectV3").resolve()
    assert projected.template_sha256 == lock.template_sha256
    assert projected.editor_sha256 == lock.editor_sha256


def test_v3_lock_loader_is_strict(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    lock = build_runtime_v3_lock(_runtime(), repo, tmp_path / "store", gate="RC0")
    path = tmp_path / "runtime.v3.lock.json"
    payload = lock.model_dump(mode="json")
    payload["unexpected"] = True
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError):
        load_runtime_v3_lock(path)


def test_runtime_lock_model_rejects_unpinned_graphics_api(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    runtime = _runtime().model_copy(update={"graphics_api": None})

    with pytest.raises(ValueError, match="graphics API"):
        build_runtime_v3_lock(runtime, repo, tmp_path / "store")


def test_runtime_lock_round_trips(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    lock = build_runtime_v3_lock(_runtime(), repo, tmp_path / "store", gate="RC0")
    path = tmp_path / "runtime.v3.lock.json"
    path.write_text(json.dumps(lock.model_dump(mode="json")), encoding="utf-8")

    assert isinstance(load_runtime_v3_lock(path), RuntimeLockV3)
    assert load_runtime_v3_lock(path) == lock


def test_rc0_writer_refuses_a_lock_without_a_v3_shader_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    (repo / "config").mkdir()
    runtime_path = repo / "config" / "runtime.lock.json"
    runtime_path.write_text(json.dumps(_runtime().model_dump(mode="json")), encoding="utf-8")
    monkeypatch.setenv("SCENELAB_SHADER_CACHE_STORE", str(tmp_path / "empty-store"))

    assert (
        write_runtime_lock_main(
            [
                "--write",
                "--gate",
                "RC0",
                "--repo",
                str(repo),
                "--out",
                "runtime.v3.lock.json",
            ]
        )
        == 1
    )
    assert "needs at least one" in capsys.readouterr().out
    assert not (repo / "runtime.v3.lock.json").exists()


def test_v3_lock_pins_the_warm_library_entries_of_this_tree(tmp_path: Path) -> None:
    from scenelab.workers import library_cache

    repo = _repo(tmp_path)
    runtime = _runtime()
    digest = template_sha256(repo / "UnityProjectV3")
    primed = tmp_path / "primed"
    (primed / "ScriptAssemblies").mkdir(parents=True)
    (primed / "ScriptAssemblies" / "x.dll").write_bytes(b"compiled")
    key = library_cache.LibraryKey(
        runtime.editor_version, str(runtime.graphics_api), digest, "b" * 64, "/ws/UnityProjectV3"
    )
    store = tmp_path / "library-store"
    entry, _ = library_cache.publish(primed, key, store)
    assert entry is not None
    lock = build_runtime_v3_lock(runtime, repo, tmp_path / "shader-store", library_store=store)
    assert [(p.key_id, p.snapshot_sha256) for p in lock.warm_library_snapshots] == [
        (key.key_id(), entry.snapshot_sha256)
    ]
    # an entry for another tree is not pinned
    other = build_runtime_v3_lock(
        runtime, repo, tmp_path / "shader-store", library_store=tmp_path / "none"
    )
    assert other.warm_library_snapshots == []
