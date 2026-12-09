"""A02 preparation (S3-B26): ``scripts/unity_v2_playmode.py --stage`` copies bytes that stay outside git into the workspace, checked against a hash record."""

from __future__ import annotations

import hashlib
import importlib.util
import stat
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "unity_v2_playmode", REPO / "scripts" / "unity_v2_playmode.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


playmode = _module()


def _package(root: Path) -> dict[str, str]:
    files = {
        "Assets/StarterAssets/Character/Armature.fbx": b"fbx bytes",
        "Assets/StarterAssets/Character/Armature.fbx.meta": b"meta of the fbx",
        "Assets/StarterAssets/Controllers/Idle Walk Run Blend.controller": b"controller",
    }
    hashes = {}
    for relative, data in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        hashes[relative] = hashlib.sha256(data).hexdigest()
    return hashes


def test_stage_copies_the_tree_and_describes_it_without_content(tmp_path: Path) -> None:
    source, workspace = tmp_path / "package", tmp_path / "ws"
    hashes = _package(source)
    workspace.mkdir()
    staged = playmode.stage_assets(workspace, [f"{source}=Assets/SceneLabV2/Catalogue/A02"], hashes)
    target = workspace / "Assets/SceneLabV2/Catalogue/A02"
    assert (target / "Assets/StarterAssets/Character/Armature.fbx").read_bytes() == b"fbx bytes"
    entry = staged["Assets/SceneLabV2/Catalogue/A02"]
    assert entry["files"] == 3 and entry["hash_record_checked"] is True
    assert entry["bytes"] == sum(len(d) for d in (b"fbx bytes", b"meta of the fbx", b"controller"))
    assert "fbx bytes" not in str(staged)


def test_stage_makes_a_read_only_source_removable(tmp_path: Path) -> None:
    source, workspace = tmp_path / "package", tmp_path / "ws"
    _package(source)
    for path in [*source.rglob("*"), source]:
        path.chmod(path.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    workspace.mkdir()
    try:
        playmode.stage_assets(workspace, [f"{source}=Assets/A02"])
        import shutil

        shutil.rmtree(workspace)  # raises when the copy kept the source's read-only directories
        assert not workspace.exists()
    finally:
        for path in [source, *source.rglob("*")]:
            path.chmod(path.stat().st_mode | stat.S_IWUSR | stat.S_IXUSR)


@pytest.mark.parametrize(
    "dest", ["Library/A02", "Assets", "/Assets/A02", "Assets/../ProjectSettings", "A02"]
)
def test_stage_refuses_a_destination_outside_assets(tmp_path: Path, dest: str) -> None:
    source, workspace = tmp_path / "package", tmp_path / "ws"
    _package(source)
    workspace.mkdir()
    with pytest.raises(ValueError, match="under Assets"):
        playmode.stage_assets(workspace, [f"{source}={dest}"])


def test_stage_refuses_a_file_that_differs_from_or_is_missing_in_the_hash_record(
    tmp_path: Path,
) -> None:
    source = tmp_path / "package"
    hashes = _package(source)

    def attempt(record: dict[str, str]) -> str:
        workspace = tmp_path / f"ws{len(list(tmp_path.glob('ws*')))}"
        workspace.mkdir()
        with pytest.raises(ValueError) as caught:
            playmode.stage_assets(workspace, [f"{source}=Assets/A02"], record)
        return str(caught.value)

    changed = dict(hashes)
    changed["Assets/StarterAssets/Character/Armature.fbx"] = "0" * 64
    assert "differs from the hash record" in attempt(changed)
    unlisted = dict(hashes)
    del unlisted["Assets/StarterAssets/Character/Armature.fbx.meta"]
    assert "is not in the hash record" in attempt(unlisted)
    extra = dict(hashes)
    extra["Assets/StarterAssets/Missing.anim"] = "1" * 64
    assert "not staged" in attempt(extra)


def test_stage_refuses_a_link_a_missing_source_and_a_bad_spec(tmp_path: Path) -> None:
    source, workspace = tmp_path / "package", tmp_path / "ws"
    _package(source)
    workspace.mkdir()
    (source / "link.meta").symlink_to(source / "Assets")
    with pytest.raises(ValueError, match="link"):
        playmode.stage_assets(workspace, [f"{source}=Assets/A02"])
    with pytest.raises(ValueError, match="not a directory"):
        playmode.stage_assets(workspace, [f"{tmp_path / 'nothing'}=Assets/A02"])
    with pytest.raises(ValueError, match="SRC=DEST"):
        playmode.stage_assets(workspace, ["just-a-path"])
