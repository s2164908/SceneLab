"""``scripts/unity_v2_snapshot_check.py``: the cold option and the slowest-copy verdict (S3-B03, E2's half)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from scenelab.paths import repo_root


def _load() -> ModuleType:
    path = repo_root() / "scripts" / "unity_v2_snapshot_check.py"
    spec = importlib.util.spec_from_file_location("unity_v2_snapshot_check", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _library(root: Path) -> Path:
    library = root / "ws" / "Library"
    (library / "a" / "b").mkdir(parents=True)
    (library / "a" / "b" / "x.bin").write_bytes(b"x" * 4096)
    (library / "y.txt").write_text("hi\n", encoding="utf-8")
    (library / "link").symlink_to("y.txt")
    return library.parent


def test_evicting_the_page_cache_leaves_the_tree_unchanged(tmp_path: Path) -> None:
    module = _load()
    workspace = _library(tmp_path)
    before = module.tree_sha256(workspace / "Library")
    advised = module.evict_page_cache(workspace / "Library")
    assert advised in (0, 2)  # two regular files; 0 where posix_fadvise does not exist
    assert module.tree_sha256(workspace / "Library") == before


@pytest.mark.parametrize("cold", [False, True])
def test_the_verdict_is_judged_on_the_slowest_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cold: bool
) -> None:
    module = _load()
    workspace = _library(tmp_path)
    monkeypatch.setattr(module, "var_dir", lambda: tmp_path / "var")
    out = tmp_path / "out"
    argv = ["--workspace", str(workspace), "--out", str(out), "--repeats", "3"]
    code = module.main([*argv, "--cold"] if cold else argv)
    assert code == 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    seconds = [copy["seconds"] for copy in summary["copies"]]
    assert len(seconds) == 3
    assert summary["slowest_copy_seconds"] == max(seconds)
    assert summary["best_copy_seconds"] == min(seconds)
    assert summary["within_target"] is (max(seconds) <= 10.0)
    assert summary["copy_matches_source"] is True
    assert summary["cache"].startswith("cold" if cold else "warm")
