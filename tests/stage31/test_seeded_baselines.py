from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from scenelab.paths import repo_root


def _module():
    path = repo_root() / "scripts" / "stage31_seeded_baselines.py"
    spec = importlib.util.spec_from_file_location("stage31_seeded_baselines", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_runner_never_builds_an_mev_job(tmp_path: Path) -> None:
    module = _module()
    assert "MEV" not in module.SETS
    with pytest.raises(SystemExit, match="refusing to touch MEV"):
        module.main(["jobs", "--jobs", str(tmp_path), "--sets", "MEV"])
    assert list(tmp_path.glob("*.json")) == []


def test_the_default_jobs_are_d_fail_and_mev_dev_only(tmp_path: Path) -> None:
    module = _module()
    assert module.main(["jobs", "--jobs", str(tmp_path)]) == 0
    names = {path.stem for path in tmp_path.glob("*.json")}
    assert len(names) == 45 + 18
    assert names.isdisjoint(module.mev_task_ids())


def test_run_refuses_a_directory_that_holds_an_mev_job(tmp_path: Path) -> None:
    module = _module()
    (tmp_path / "s31-m1-1.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="never run before the comparison"):
        module.main(["run", "--jobs", str(tmp_path), "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


def test_run_refuses_an_mev_id_named_with_only(tmp_path: Path) -> None:
    module = _module()
    with pytest.raises(SystemExit, match="never run before the comparison"):
        module.main(
            ["run", "--jobs", str(tmp_path), "--out", str(tmp_path / "out"), "--only", "s31-m9-2"]
        )


def test_analyze_refuses_the_mev_set(tmp_path: Path) -> None:
    module = _module()
    with pytest.raises(SystemExit, match="refusing to touch MEV"):
        module.main(["analyze", "--out", str(tmp_path), "--sets", "MEV"])
