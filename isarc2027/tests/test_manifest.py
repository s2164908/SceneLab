import json
from pathlib import Path

from analysis.manifest import add_entry, sha256_file, verify_manifest

import pytest


def _make_repo(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Return (root, manifest, data_file) with one registered file."""
    root = tmp_path
    (root / "data" / "pilot_v1").mkdir(parents=True)
    data_file = root / "data" / "pilot_v1" / "slots.csv"
    data_file.write_bytes(b"a,b\n1,2\n")
    manifest = root / "data" / "MANIFEST.json"
    add_entry(
        manifest,
        data_file,
        repo="owner/repo",
        ref="a" * 40,
        original_path="x/slots.csv",
    )
    return root, manifest, data_file


def test_verify_manifest_passes_on_untouched_files(tmp_path):
    root, manifest, data_file = _make_repo(tmp_path)
    assert verify_manifest(manifest, root) == []
    entry = json.loads(manifest.read_text())["files"]["data/pilot_v1/slots.csv"]
    assert entry == {
        "sha256": sha256_file(data_file),
        "repo": "owner/repo",
        "ref": "a" * 40,
        "original_path": "x/slots.csv",
    }


def test_verify_manifest_detects_sha_mismatch(tmp_path):
    root, manifest, data_file = _make_repo(tmp_path)
    data_file.write_bytes(b"a,b\n1,3\n")
    assert verify_manifest(manifest, root) == [
        "sha256 mismatch: data/pilot_v1/slots.csv"
    ]


def test_verify_manifest_detects_unlisted_file(tmp_path):
    root, manifest, _ = _make_repo(tmp_path)
    (root / "data" / "extra.txt").write_text("x")
    assert verify_manifest(manifest, root) == ["unlisted: data/extra.txt"]


def test_verify_manifest_detects_missing_file(tmp_path):
    root, manifest, data_file = _make_repo(tmp_path)
    data_file.unlink()
    assert verify_manifest(manifest, root) == ["missing: data/pilot_v1/slots.csv"]


def test_verify_manifest_ignores_manifest_and_derived(tmp_path):
    root, manifest, _ = _make_repo(tmp_path)
    (root / "data" / "derived").mkdir()
    (root / "data" / "derived" / "table1.csv").write_text("out")
    (root / "data" / "derived" / "sub").mkdir()
    (root / "data" / "derived" / "sub" / "x.json").write_text("{}")
    assert verify_manifest(manifest, root) == []


def test_add_entry_rejects_file_outside_data(tmp_path):
    root, manifest, _ = _make_repo(tmp_path)
    outside = root / "elsewhere.csv"
    outside.write_text("x")
    with pytest.raises(ValueError):
        add_entry(manifest, outside, repo="r", ref="b" * 40, original_path="p")


def test_add_entry_writes_extra_fields_and_keeps_them_on_re_registering(tmp_path):
    root, manifest, data_file = _make_repo(tmp_path)
    add_entry(manifest, data_file, repo="owner/repo", ref="a" * 40, original_path="x/slots.csv",
              extra={"producer": "Lane X", "generator": {"path": "g.py", "sha256": "c" * 64}})
    data_file.write_bytes(b"a,b\n1,3\n")
    add_entry(manifest, data_file, repo="owner/repo", ref="b" * 40, original_path="y/slots.csv")
    entry = json.loads(manifest.read_text())["files"]["data/pilot_v1/slots.csv"]
    assert entry == {
        "sha256": sha256_file(data_file),
        "repo": "owner/repo",
        "ref": "b" * 40,
        "original_path": "y/slots.csv",
        "producer": "Lane X",
        "generator": {"path": "g.py", "sha256": "c" * 64},
    }
    assert verify_manifest(manifest, root) == []


def test_add_entry_rejects_extra_fields_named_like_standard_ones(tmp_path):
    root, manifest, data_file = _make_repo(tmp_path)
    with pytest.raises(ValueError, match=r"\['sha256'\]"):
        add_entry(manifest, data_file, repo="r", ref="b" * 40, original_path="p", extra={"sha256": "0" * 64})
