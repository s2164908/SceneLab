import json
import shutil
from pathlib import Path

from analysis.export_adversarial import OUTPUT, RECORD_SHA256, main
from analysis.export_pilot_design import STAGE31_REF
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / OUTPUT


def _root(tmp_path):
    root = tmp_path / "root"
    shutil.copytree(
        REPO / "data/stage31",
        root / "data/stage31",
        ignore=shutil.ignore_patterns(Path(OUTPUT).name, "records"),
    )
    return root


def _source(tmp_path, data: bytes | None = None, commit: str = STAGE31_REF):
    """A copy of the record with its commit.txt, in a directory of its own (never under /data)."""
    directory = tmp_path / "src"
    directory.mkdir()
    (directory / "adversarial.json").write_bytes(COMMITTED.read_bytes() if data is None else data)
    (directory / "commit.txt").write_text(commit + "\n", encoding="utf-8")
    return directory / "adversarial.json"


def _unwritten(root):
    return not (root / OUTPUT).exists() and not (root / "data/MANIFEST.json").exists()


def test_export_copies_and_registers_at_the_stage31_ref(tmp_path):
    root, source = _root(tmp_path), _source(tmp_path)
    assert main(["--source", str(source), "--root", str(root)]) == 0
    assert (root / OUTPUT).read_bytes() == COMMITTED.read_bytes()
    entry = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][OUTPUT]
    assert entry["ref"] == STAGE31_REF
    assert entry["sha256"] == RECORD_SHA256
    assert entry["original_path"] == str(source)


def test_export_refuses_a_record_with_another_sha256_and_writes_nothing(tmp_path, capsys):
    root = _root(tmp_path)
    source = _source(tmp_path, COMMITTED.read_bytes() + b"\n")
    assert main(["--source", str(source), "--root", str(root)]) == 1
    assert "expected " + RECORD_SHA256 in capsys.readouterr().err
    assert _unwritten(root)


def test_export_refuses_a_commit_txt_that_differs_and_writes_nothing(tmp_path, capsys):
    root = _root(tmp_path)
    source = _source(tmp_path, commit="0" * 40)
    assert main(["--source", str(source), "--root", str(root)]) == 1
    assert "commit.txt" in capsys.readouterr().err
    assert _unwritten(root)


def test_export_refuses_a_missing_commit_txt(tmp_path, capsys):
    root, source = _root(tmp_path), _source(tmp_path)
    (source.parent / "commit.txt").unlink()
    assert main(["--source", str(source), "--root", str(root)]) == 1
    assert "FileNotFoundError" in capsys.readouterr().err
    assert _unwritten(root)


def test_export_refuses_a_missing_source(tmp_path, capsys):
    root = _root(tmp_path)
    assert main(["--source", str(tmp_path / "none.json"), "--root", str(root)]) == 1
    assert "FileNotFoundError" in capsys.readouterr().err
    assert _unwritten(root)


def test_export_refuses_a_record_that_fails_the_summary_check_and_writes_nothing(tmp_path, capsys):
    # The record's sha256 is pinned, so the summary is made to fail through the closure export.
    root = _root(tmp_path)
    closure = root / "data/stage31/adversarial_closure.json"
    doc = json.loads(closure.read_text(encoding="utf-8"))
    doc["cases"][0]["row"] = 2
    closure.write_text(json.dumps(doc), encoding="utf-8")
    assert main(["--source", str(_source(tmp_path)), "--root", str(root)]) == 1
    assert "adversarial record: real-bytes cases differ" in capsys.readouterr().err
    assert _unwritten(root)


def test_committed_copy_matches_the_pinned_record():
    assert sha256_file(COMMITTED) == RECORD_SHA256
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][OUTPUT]
    assert entry["sha256"] == RECORD_SHA256
    assert entry["ref"] == STAGE31_REF
    assert entry["original_path"] == "/data/scenelab-tmp/lane-e/final-step-real/adversarial.json"

