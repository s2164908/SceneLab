import json
import shutil
from pathlib import Path

from analysis.export_w1_recompute import OUTPUT, main

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / OUTPUT


def _root(tmp_path):
    root = tmp_path / "root"
    shutil.copytree(REPO / "data/site", root / "data/site", ignore=shutil.ignore_patterns(Path(OUTPUT).name))
    return root


def test_export_copies_and_registers_at_the_git_head(tmp_path):
    root = _root(tmp_path)
    assert main(["--source", str(COMMITTED), "--root", str(root)]) == 0
    assert (root / OUTPUT).read_bytes() == COMMITTED.read_bytes()
    entry = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][OUTPUT]
    assert entry["ref"] == "002a0e581220112ee14cf29c18e9beaf13871b2d"
    assert entry["original_path"] == str(COMMITTED)


def test_export_refuses_a_recompute_that_disagrees_and_writes_nothing(tmp_path, capsys):
    root = _root(tmp_path)
    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    doc["executions"][0]["candidate_id"] = "cand-x"
    source = tmp_path / "bad.json"
    source.write_text(json.dumps(doc), encoding="utf-8")
    assert main(["--source", str(source), "--root", str(root)]) == 1
    assert "differs from the record's execution" in capsys.readouterr().err
    assert not (root / OUTPUT).exists() and not (root / "data/MANIFEST.json").exists()


def test_export_refuses_a_missing_source(tmp_path, capsys):
    root = _root(tmp_path)
    assert main(["--source", str(tmp_path / "none.json"), "--root", str(root)]) == 1
    assert "FileNotFoundError" in capsys.readouterr().err
