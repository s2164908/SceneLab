"""The keyed shader-cache store (S3-B32's shader-complete half): key, publish once, lookup with its manifest, seed."""

from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from scenelab.workers import shader_cache as sc

KEY = sc.CacheKey(
    unity_version="6000.3.25f1",
    graphics_api="Vulkan",
    template_sha256="a" * 64,
    catalogue_sha256="b" * 64,
)


def _workspace(root: Path, variant: bytes = b"lit variant") -> Path:
    library = root / "Library"
    (library / "ShaderCache" / "shader" / "Lit9335" / "00").mkdir(parents=True)
    (library / "ShaderCache" / "shader" / "Lit9335" / "00" / "e909.bin").write_bytes(variant)
    (library / "ShaderCache" / "EditorEncounteredVariants").write_bytes(b"seen")
    (library / "ShaderCache.db").write_bytes(b"db")
    return root


def test_the_key_id_is_stable_and_every_field_moves_it() -> None:
    assert KEY.key_id() == sc.CacheKey(**KEY.as_json()).key_id()
    for field, value in (
        ("unity_version", "6000.3.26f1"),
        ("graphics_api", "OpenGLCore"),
        ("template_sha256", "c" * 64),
        ("catalogue_sha256", "d" * 64),
    ):
        assert replace(KEY, **{field: value}).key_id() != KEY.key_id(), field


def test_a_key_is_published_once_and_then_found(tmp_path: Path) -> None:
    store = tmp_path / "store"
    assert sc.lookup(KEY, store) == (None, "no entry for the key")
    entry, reason = sc.publish(
        _workspace(tmp_path / "ws1"), KEY, store, source={"spec_sha256": "s"}
    )
    assert reason == "published" and entry is not None
    assert entry.files == 3 and entry.path == store / KEY.key_id()
    found, why = sc.lookup(KEY, store)
    assert why == "hit" and found is not None and found.cache_sha256 == entry.cache_sha256
    # a second job of the key does not rewrite it, whatever its cache holds
    again, why = sc.publish(_workspace(tmp_path / "ws2", b"other"), KEY, store)
    assert why == "the key already has an entry" and again is not None
    assert again.cache_sha256 == entry.cache_sha256


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_an_entry_is_read_only(tmp_path: Path) -> None:
    entry, _ = sc.publish(_workspace(tmp_path / "ws"), KEY, tmp_path / "store")
    assert entry is not None
    for dirpath, _, filenames in os.walk(entry.path):
        assert not os.stat(dirpath).st_mode & 0o222
        for name in filenames:
            assert not os.stat(Path(dirpath) / name).st_mode & 0o222


def test_an_entry_whose_files_changed_is_not_used(tmp_path: Path) -> None:
    store = tmp_path / "store"
    entry, _ = sc.publish(_workspace(tmp_path / "ws"), KEY, store)
    assert entry is not None
    variant = entry.path / "ShaderCache" / "shader" / "Lit9335" / "00" / "e909.bin"
    os.chmod(variant.parent, 0o755)
    os.chmod(variant, 0o644)
    variant.write_bytes(b"tampered")
    found, why = sc.lookup(KEY, store)
    assert found is None and "do not match its manifest" in why
    # nor is it replaced: the key's directory stays as it is, for a person to look at
    again, why = sc.publish(_workspace(tmp_path / "ws2"), KEY, store)
    assert again is None and "not a valid entry" in why


def test_an_entry_for_another_key_is_not_used(tmp_path: Path) -> None:
    store = tmp_path / "store"
    entry, _ = sc.publish(_workspace(tmp_path / "ws"), KEY, store)
    assert entry is not None
    other = replace(KEY, catalogue_sha256="e" * 64)
    os.chmod(entry.path, 0o755)
    os.rename(entry.path, store / other.key_id())
    assert sc.lookup(other, store)[1] == "the entry was written for another key or schema"


def test_seeding_copies_a_writable_cache_once(tmp_path: Path) -> None:
    entry, _ = sc.publish(_workspace(tmp_path / "ws"), KEY, tmp_path / "store")
    assert entry is not None
    target = tmp_path / "fresh"
    target.mkdir()
    assert sc.seed(entry, target) == ["Library/ShaderCache", "Library/ShaderCache.db"]
    assert sc.manifest(target / "Library") == sc.manifest(entry.path)
    # the editor adds what it compiles next to the seeded variants
    (target / "Library" / "ShaderCache" / "shader" / "Unlit650d").mkdir()
    (target / "Library" / "ShaderCache.db").write_bytes(b"db, updated")
    with pytest.raises(FileExistsError):
        sc.seed(entry, target)


def test_a_workspace_without_a_cache_publishes_nothing(tmp_path: Path) -> None:
    (tmp_path / "ws" / "Library").mkdir(parents=True)
    entry, why = sc.publish(tmp_path / "ws", KEY, tmp_path / "store")
    assert entry is None and why == "the workspace has no Library/ShaderCache"
    assert not (tmp_path / "store" / KEY.key_id()).exists()


def test_the_store_defaults_to_the_assets_disk_unless_overridden(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("SCENELAB_SHADER_CACHE_STORE", raising=False)
    assert sc.store_root() == Path("/data/scenelab-assets/shader-cache")
    monkeypatch.setenv("SCENELAB_SHADER_CACHE_STORE", str(tmp_path))
    assert sc.store_root() == tmp_path


def test_the_store_script_lists_and_verifies_entries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    from scripts import shader_cache_store

    store = tmp_path / "store"
    entry, _ = sc.publish(_workspace(tmp_path / "ws"), KEY, store, source={"spec_sha256": "s"})
    assert entry is not None
    assert shader_cache_store.main(["verify", "--store", str(store)]) == 0
    listed = json.loads(capsys.readouterr().out)["entries"]
    assert [(e["key_id"], e["cache_sha256"], e["files"], e["ok"]) for e in listed] == [
        (KEY.key_id(), entry.cache_sha256, 3, True)
    ]
    os.chmod(entry.path, 0o755)
    os.chmod(entry.path / "ShaderCache.db", 0o644)
    (entry.path / "ShaderCache.db").write_bytes(b"changed")
    assert shader_cache_store.main(["verify", "--store", str(store)]) == 1
    assert (
        shader_cache_store.main(["list", "--store", str(store)]) == 0
    )  # list reports, never fails
