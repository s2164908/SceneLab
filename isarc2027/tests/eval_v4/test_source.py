import shutil
from pathlib import Path

import eval_v4
from eval_v4.source import source_sha256

PACKAGE = Path(eval_v4.__file__).resolve().parent


def copy_package(tmp_path) -> Path:
    dest = tmp_path / "eval_v4"
    shutil.copytree(PACKAGE, dest, ignore=shutil.ignore_patterns("__pycache__"))
    return dest


def test_copy_hashes_like_original(tmp_path):
    assert source_sha256(copy_package(tmp_path)) == source_sha256()


def test_stable(tmp_path):
    root = copy_package(tmp_path)
    assert source_sha256(root) == source_sha256(root)


def test_changes_when_a_file_changes(tmp_path):
    root = copy_package(tmp_path)
    before = source_sha256(root)
    with (root / "output.py").open("a", encoding="utf-8") as handle:
        handle.write("# edit\n")
    assert source_sha256(root) != before


def test_changes_when_a_file_is_added_or_renamed(tmp_path):
    root = copy_package(tmp_path)
    before = source_sha256(root)
    (root / "extra.py").write_text("x = 1\n", encoding="utf-8")
    added = source_sha256(root)
    assert added != before
    (root / "extra.py").rename(root / "extra2.py")
    assert source_sha256(root) not in (before, added)


def test_ignores_pycache_and_non_python(tmp_path):
    root = copy_package(tmp_path)
    before = source_sha256(root)
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "x.py").write_text("junk", encoding="utf-8")
    (root / "notes.md").write_text("hello", encoding="utf-8")
    assert source_sha256(root) == before


def test_recursive(tmp_path):
    root = copy_package(tmp_path)
    before = source_sha256(root)
    (root / "sub").mkdir()
    (root / "sub" / "mod.py").write_text("y = 2\n", encoding="utf-8")
    assert source_sha256(root) != before
