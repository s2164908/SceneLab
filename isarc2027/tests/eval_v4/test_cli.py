import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from threshold_fixtures import REAL_THRESHOLDS, write_synthetic

import eval_v4
from eval_v4.__main__ import main
from eval_v4.source import source_sha256
from test_constraints import make_sheet  # noqa: F401  (tests dir is on sys.path under rootdir import mode)


def write(tmp_path, data, name) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_version(capsys):
    assert main(["version"]) == 0
    out = capsys.readouterr().out
    assert eval_v4.__version__ in out and source_sha256() in out


def test_validate_constraints_ok_and_invalid(tmp_path, capsys):
    good = write(tmp_path, make_sheet(), "good.json")
    bad_sheet = make_sheet()
    bad_sheet["typo"] = 1
    bad = write(tmp_path, bad_sheet, "bad.json")
    assert main(["validate-constraints", str(good)]) == 0
    assert capsys.readouterr().out.startswith(f"OK {good} ")
    assert main(["validate-constraints", str(good), str(bad)]) == 1
    out = capsys.readouterr().out
    assert f"OK {good}" in out and "typo" in out


def test_check_thresholds(tmp_path, capsys):
    data = {"schema": "eval_v4/wp2_thresholds/v1", "checks": {"A": {"pending_review": True}}}
    path = write(tmp_path, data, "t.json")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert main(["check-thresholds", str(path), "--sha256", sha]) == 0
    assert sha in capsys.readouterr().out
    assert main(["check-thresholds", str(path), "--strict"]) == 1
    assert main(["check-thresholds", str(path), "--sha256", "0" * 64]) == 1
    assert main(["check-thresholds", str(tmp_path / "missing.json")]) == 1


def test_module_entry_point():
    root = Path(eval_v4.__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-m", "eval_v4", "version"], capture_output=True,
                          text=True, cwd=root)
    assert done.returncode == 0 and eval_v4.__version__ in done.stdout


def test_sensitivity_thresholds_writes_18_files_and_a_manifest(tmp_path, capsys):
    base = write_synthetic(tmp_path)
    sha = hashlib.sha256(base.read_bytes()).hexdigest()
    out = tmp_path / "out"
    assert main(["sensitivity-thresholds", "--base", str(base), "--out", str(out), "--base-sha256", sha]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 19 and all(line.startswith("OK ") for line in lines)
    assert lines[-1].startswith(f"OK {out / 'manifest.json'} ") and lines[-1].endswith("manifest of 18 files")
    assert len(list(out.glob("W2-*.json"))) == 18
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["count"] == 18 and manifest["base"]["sha256"] == sha
    for entry, line in zip(manifest["files"], lines):
        assert line == f"OK {out / entry['file']} {entry['sha256']}"
    # a second run never overwrites
    assert main(["sensitivity-thresholds", "--base", str(base), "--out", str(out), "--base-sha256", sha]) == 1
    assert "refusing to overwrite" in capsys.readouterr().out


def test_sensitivity_thresholds_insists_on_the_registered_base_by_default(tmp_path, capsys):
    base = write_synthetic(tmp_path)
    assert main(["sensitivity-thresholds", "--base", str(base), "--out", str(tmp_path / "out")]) == 1
    assert "differs from expected" in capsys.readouterr().out and not (tmp_path / "out").exists()
    assert main(["sensitivity-thresholds", "--base", str(tmp_path / "missing.json"), "--out", str(tmp_path / "o")]) == 1


def test_sensitivity_thresholds_on_the_real_file(tmp_path, capsys):
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registered wp2_thresholds_v2.json not available")
    assert main(["sensitivity-thresholds", "--base", str(REAL_THRESHOLDS), "--out", str(tmp_path / "out")]) == 0
    assert capsys.readouterr().out.count("\nOK ") == 18
    assert json.loads((tmp_path / "out" / "manifest.json").read_text())["base"]["is_registered"] is True


def test_check_thresholds_sensitivity_flag(tmp_path, capsys):
    base = write_synthetic(tmp_path)
    sha = hashlib.sha256(base.read_bytes()).hexdigest()
    out = tmp_path / "out"
    assert main(["sensitivity-thresholds", "--base", str(base), "--out", str(out), "--base-sha256", sha]) == 0
    derived = out / "W2-PEN.depth_max_m=0.01.json"
    capsys.readouterr()
    assert main(["check-thresholds", str(derived)]) == 1  # the primary path refuses it
    assert "sensitivity" in capsys.readouterr().out
    assert main(["check-thresholds", str(derived), "--sensitivity"]) == 1  # and a sensitivity run needs the base
    capsys.readouterr()
    assert main(["check-thresholds", str(derived), "--sensitivity", "--base", str(base)]) == 1  # not the registered base
    assert "differs from expected" in capsys.readouterr().out
    assert main(["check-thresholds", str(derived), "--sensitivity", "--base", str(base), "--base-sha256", sha]) == 0
    line = capsys.readouterr().out
    assert line.startswith(f"OK {derived} ") and '"check": "W2-PEN"' in line and '"value": 0.01' in line
    assert main(["check-thresholds", str(base), "--sensitivity", "--base", str(base), "--base-sha256", ""]) == 0
    assert "sensitivity_of" not in capsys.readouterr().out
    assert main(["check-thresholds", str(base), "--base", str(base)]) == 2
