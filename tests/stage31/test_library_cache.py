"""The warm Library: a primed, hash-checked Library seeded into the workspace, or a cold open with the reason."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import pytest
from scripts.unity_v3_suite import _library_key, _seed_library

from scenelab.contracts.v2.runtime_lock import WarmLibraryPin
from scenelab.workers import library_cache
from scenelab.workers.library_cache import LibraryKey
from tests.stage31.test_v3_suite_shader_cache import _project, _selection


@pytest.fixture(autouse=True)
def _leave_the_tmp_path_deletable(tmp_path: Path):  # type: ignore[no-untyped-def]
    yield
    for directory, _dirs, _files in os.walk(tmp_path):
        os.chmod(directory, 0o755)


def _library(root: Path) -> Path:
    for relative, data in (
        ("ScriptAssemblies/SceneLab.V3.dll", b"compiled"),
        ("Artifacts/ab/abcdef", b"imported"),
        ("ShaderCache/shader.bin", b"never stored"),
        ("ShaderCache.db", b"never stored"),
    ):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


def _key(workspace: Path) -> LibraryKey:
    return LibraryKey("6000.3.25f1", "Vulkan", "a" * 64, "b" * 64, str(workspace))


def test_an_entry_holds_the_library_without_the_shader_caches(tmp_path: Path) -> None:
    store, key = tmp_path / "store", _key(tmp_path / "ws" / "UnityProjectV3")
    entry, reason = library_cache.publish(_library(tmp_path / "primed"), key, store)
    assert entry is not None and reason == "hit"
    assert entry.files == 2
    assert not (entry.library / "ShaderCache").exists()
    again, why = library_cache.publish(_library(tmp_path / "other"), key, store)
    assert again is not None and why == "the key already has an entry"
    found, status = library_cache.lookup(key, store, verify="full")
    assert found is not None and found.snapshot_sha256 == entry.snapshot_sha256 and status == "hit"


def test_a_key_for_another_path_tree_or_editor_misses(tmp_path: Path) -> None:
    store, key = tmp_path / "store", _key(tmp_path / "ws" / "UnityProjectV3")
    library_cache.publish(_library(tmp_path / "primed"), key, store)
    for other in (
        _key(
            tmp_path / "elsewhere" / "UnityProjectV3"
        ),  # the Library is bound to its absolute path
        LibraryKey("6000.3.25f1", "Vulkan", "c" * 64, "b" * 64, key.workspace_path),
        LibraryKey("6000.3.26f1", "Vulkan", "a" * 64, "b" * 64, key.workspace_path),
    ):
        entry, reason = library_cache.lookup(other, store)
        assert entry is None and reason == "no entry for the key"


def test_stat_catches_a_missing_or_resized_file_and_full_catches_a_flipped_byte(
    tmp_path: Path,
) -> None:
    store, key = tmp_path / "store", _key(tmp_path / "ws" / "UnityProjectV3")
    entry, _ = library_cache.publish(_library(tmp_path / "primed"), key, store)
    assert entry is not None
    dll = entry.library / "ScriptAssemblies" / "SceneLab.V3.dll"
    os.chmod(dll.parent, 0o755)
    os.chmod(dll, 0o644)
    dll.write_bytes(b"COMPILED")  # same size, other bytes
    assert library_cache.lookup(key, store, verify="stat")[0] is not None
    assert library_cache.lookup(key, store, verify="full")[0] is None
    dll.write_bytes(b"short")
    assert "stat" in library_cache.lookup(key, store, verify="stat")[1]
    dll.unlink()
    assert library_cache.lookup(key, store, verify="stat")[0] is None


def test_seeding_copies_once_and_writable(tmp_path: Path) -> None:
    store, key = tmp_path / "store", _key(tmp_path / "ws" / "UnityProjectV3")
    entry, _ = library_cache.publish(_library(tmp_path / "primed"), key, store)
    assert entry is not None
    project = tmp_path / "ws" / "UnityProjectV3"
    project.mkdir(parents=True)
    library_cache.seed(entry, project)
    target = project / "Library" / "ScriptAssemblies" / "SceneLab.V3.dll"
    assert target.read_bytes() == b"compiled" and os.access(target, os.W_OK)
    with pytest.raises(FileExistsError):
        library_cache.seed(entry, project)


def test_a_symlink_never_enters_an_entry(tmp_path: Path) -> None:
    primed = _library(tmp_path / "primed")
    (primed / "link").symlink_to(primed / "ScriptAssemblies")
    with pytest.raises((ValueError, OSError)):
        library_cache.publish(primed, _key(tmp_path / "ws"), tmp_path / "store")


def _args(store: Path, mode: str = "auto", verify: str = "stat") -> argparse.Namespace:
    return argparse.Namespace(library_cache=mode, library_cache_store=store, library_verify=verify)


def test_the_suite_seeds_on_a_hit_and_opens_cold_with_a_reason_on_a_miss(tmp_path: Path) -> None:
    source = _project(tmp_path / "src" / "UnityProjectV3")
    selection = _selection(source)
    workspace = _project(tmp_path / "ws" / "UnityProjectV3")  # the copy the editor will open
    store = tmp_path / "store"
    assert _seed_library(_args(store, "off"), selection, workspace) == {"mode": "off", "hit": False}
    miss = _seed_library(_args(store), selection, workspace)
    assert miss["hit"] is False and miss["reason"] == "no entry for the key"
    assert not (workspace / "Library").exists()

    library_cache.publish(_library(tmp_path / "primed"), _library_key(selection, workspace), store)
    hit = _seed_library(_args(store), selection, workspace)
    assert hit["hit"] is True and len(hit["snapshot_sha256"]) == 64 and hit["files"] == 2
    assert (workspace / "Library" / "Artifacts" / "ab" / "abcdef").read_bytes() == b"imported"


def test_locked_mode_refuses_an_entry_the_runtime_lock_does_not_pin(tmp_path: Path) -> None:
    source = _project(tmp_path / "src" / "UnityProjectV3")
    selection = _selection(source)
    workspace = _project(tmp_path / "ws" / "UnityProjectV3")
    store = tmp_path / "store"
    key = _library_key(selection, workspace)
    entry, _ = library_cache.publish(_library(tmp_path / "primed"), key, store)
    assert entry is not None
    # no V3 lock at all: nothing is pinned, the job opens cold
    cold = _seed_library(_args(store, "locked"), selection, workspace)
    assert cold["hit"] is False and "not pinned" in cold["reason"]
    assert not (workspace / "Library").exists()

    class Lock:
        def __init__(self, digest: str) -> None:
            self.warm_library_snapshots = [
                WarmLibraryPin(key_id=key.key_id(), key=key.pin_key(), snapshot_sha256=digest)  # type: ignore[arg-type]
            ]

    from dataclasses import replace

    wrong = replace(selection, v3_lock=Lock("0" * 64))  # type: ignore[arg-type]
    assert _seed_library(_args(store, "locked"), wrong, workspace)["hit"] is False
    pinned = replace(selection, v3_lock=Lock(entry.snapshot_sha256))  # type: ignore[arg-type]
    result = _seed_library(_args(store, "locked"), pinned, workspace)
    assert result["hit"] is True and result["snapshot_sha256"] == entry.snapshot_sha256


def test_pins_list_only_valid_entries_in_the_runtime_lock_shape(tmp_path: Path) -> None:
    store, key = tmp_path / "store", _key(tmp_path / "ws" / "UnityProjectV3")
    entry, _ = library_cache.publish(_library(tmp_path / "primed"), key, store)
    assert entry is not None
    found = library_cache.pins(
        store, unity_version="6000.3.25f1", graphics_api="Vulkan", template_sha256="a" * 64
    )
    assert [p["key_id"] for p in found] == [key.key_id()]
    pin = WarmLibraryPin.model_validate(found[0])
    assert pin.snapshot_sha256 == entry.snapshot_sha256
    assert not library_cache.pins(
        store, unity_version="6000.3.25f1", graphics_api="Vulkan", template_sha256="f" * 64
    )


def test_the_executor_passes_the_library_mode_only_when_it_is_on(tmp_path: Path) -> None:
    import json
    import subprocess

    from scenelab.stage31.core import Candidate, Task, Verification
    from scenelab.stage31.execute import UnityV3Executor

    commands: list[list[str]] = []

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        commands.append(list(command))
        summary = Path(command[command.index("--out") + 1]) / "summary.json"
        summary.parent.mkdir(parents=True, exist_ok=True)
        summary.write_text(json.dumps({"worker_seconds": 1.0}))
        return subprocess.CompletedProcess(command, 0, "", "")

    task = Task(
        task_id="t",
        capability=3,
        task_kind="C",
        prompt="p",
        truth={},
        expected_outcome="REACHED_GOAL",
    )
    for mode in ("off", "auto"):
        UnityV3Executor(
            verifier=lambda **_: Verification(predicates={"x": True}, compile_fidelity=True),
            runner=runner,
            lock_mode="none",
            library_cache=mode,  # type: ignore[arg-type]
        ).execute(
            task=task,
            candidate=Candidate(candidate_id="c", scene={}),
            seed=1,
            purpose="hazard",
            evidence_dir=str(tmp_path / mode),
        )
    assert "--library-cache" not in commands[0]
    assert commands[1][commands[1].index("--library-cache") + 1] == "auto"


def test_the_key_follows_the_copied_tree_not_the_selection_made_before_the_lock(
    tmp_path: Path,
) -> None:
    """A job can wait a long time for the worker lock; the tree may change meanwhile (found 28 Oct: a prime
    keyed by the stale pre-lock hash labelled a Library with a tree it was not made from)."""
    source = _project(tmp_path / "src" / "UnityProjectV3")
    selection = _selection(source)  # hashed now
    workspace = _project(tmp_path / "ws" / "UnityProjectV3")
    before = _library_key(selection, workspace)
    (workspace / "Assets" / "SceneLabV3" / "placeholder.txt").write_text("changed while waiting\n")
    after = _library_key(selection, workspace)
    assert before.template_sha256 != after.template_sha256 and before.key_id() != after.key_id()
    assert before.packages_lock_sha256 == after.packages_lock_sha256


def test_the_pipeline_opens_cold_unless_the_caller_asks_for_the_warm_library() -> None:
    import inspect

    from scenelab.stage31.factory import build_pipeline

    default = inspect.signature(build_pipeline).parameters["library_cache"].default
    assert default == "off"
