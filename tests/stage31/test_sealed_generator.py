from __future__ import annotations

import importlib.util
import json
import os
import stat
import sys
from pathlib import Path

import pytest

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
from scenelab.paths import repo_root
from scenelab.stage31.sealed import SealedSet, SealedTaskError, validate_sealed_directory
from scenelab.stage31.task_sets import TaskSet, TaskSpec

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_stage31_sealed.py"
SPEC = importlib.util.spec_from_file_location("make_stage31_sealed", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

SETS: tuple[SealedSet, ...] = ("R1", "R2", "O1", "O2")


def _synthetic_set(set_name: SealedSet, *, tag: str) -> TaskSet:
    """A schema-valid placeholder set; it says nothing about any real sealed task."""
    tasks = []
    for capability in range(1, 10):
        task_id = f"{set_name.lower()}-c{capability}-{tag}"
        prompt = f"Synthetic fixture prompt {set_name} {capability} {tag}."
        row = ROW_BY_NUMBER[capability]
        expected = sorted(row.hazard_outcomes)[0]
        tasks.append(
            TaskSpec(
                task_id=task_id,
                capability=capability,
                task_kind=set_name,
                prompt=prompt,
                truth=TaskTruthV3(
                    truth_id=f"truth-{task_id}",
                    task_id=task_id,
                    set_id=set_name,
                    capability=capability,
                    prompt_sha256=sha256_hex(prompt.encode()),
                    required_elements=[
                        {
                            "element_id": "capability",
                            "kind": "capability",
                            "value": capability,
                            "pointer": "/capability",
                        }
                    ],
                    expected_outcome=expected,
                    control_outcome=expected_control_outcome(capability, expected),
                    hazard_outcomes=sorted(row.hazard_outcomes),
                    sealed=True,
                ),
            )
        )
    return TaskSet(set_id=set_name, tasks=tasks, sealed=True)


def _write_fixture(directory: Path) -> None:
    directory.mkdir(mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    for set_name in SETS:
        for suffix, tag in (("json", "n"), ("spare.json", "s")):
            path = directory / f"{set_name}.{suffix}"
            path.write_text(
                json.dumps(_synthetic_set(set_name, tag=tag).model_dump(mode="json")),
                encoding="utf-8",
            )
            os.chmod(path, 0o600)


def test_module_carries_no_task_content() -> None:
    assert not hasattr(MODULE, "PROFILES")
    assert not hasattr(MODULE, "build_sealed_sets")
    assert not hasattr(MODULE, "BASE_REQUIRED")


def test_index_covers_four_sets_and_four_spares(tmp_path: Path) -> None:
    directory = tmp_path / "sealed"
    _write_fixture(directory)
    committed = tmp_path / "index.json"

    index = MODULE.write_index(directory, committed=committed)

    assert sorted(index) == [
        "O1.json",
        "O1.spare.json",
        "O2.json",
        "O2.spare.json",
        "R1.json",
        "R1.spare.json",
        "R2.json",
        "R2.spare.json",
    ]
    assert validate_sealed_directory(directory) == index
    assert json.loads(committed.read_text(encoding="utf-8")) == index
    assert json.loads((directory / "sealed_index.json").read_text(encoding="utf-8")) == index
    assert stat.S_IMODE((directory / "sealed_index.json").stat().st_mode) == 0o600
    assert "Synthetic" not in committed.read_text(encoding="utf-8")


def test_console_surface_contains_only_hashes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = tmp_path / "sealed"
    _write_fixture(directory)
    assert MODULE.main(["--directory", str(directory), "--write-index"]) == 0
    output = capsys.readouterr().out
    payload = json.loads(output)

    assert payload["ok"] is True
    assert "Synthetic" not in output
    assert len(payload["files"]) == 8
    assert len(payload["index_sha256"]) == 64


def test_check_detects_a_changed_sealed_byte(tmp_path: Path) -> None:
    directory = tmp_path / "sealed"
    _write_fixture(directory)
    index_path = tmp_path / "index.json"
    MODULE.write_index(directory, committed=index_path)
    assert MODULE.check_index(directory, index_path)

    path = directory / "O2.spare.json"
    path.write_text(path.read_text(encoding="utf-8").replace("fixture", "fixtures", 1))

    with pytest.raises(SealedTaskError):
        MODULE.check_index(directory, index_path)


def test_a_missing_spare_fails_the_blind_check(tmp_path: Path) -> None:
    directory = tmp_path / "sealed"
    _write_fixture(directory)
    (directory / "R2.spare.json").unlink()

    with pytest.raises(SealedTaskError):
        MODULE.build_index(directory)


def test_loose_permissions_are_refused(tmp_path: Path) -> None:
    directory = tmp_path / "sealed"
    _write_fixture(directory)
    os.chmod(directory / "O1.json", 0o644)
    with pytest.raises(SealedTaskError, match="0600"):
        MODULE.build_index(directory)
    os.chmod(directory / "O1.json", 0o600)
    os.chmod(directory, 0o755)
    with pytest.raises(SealedTaskError, match="0700"):
        MODULE.build_index(directory)


def test_main_refuses_to_seal_inside_git(tmp_path: Path) -> None:
    inside = repo_root() / "sealed-must-not-land-here"
    assert MODULE._is_within(inside, repo_root()) is True
    assert MODULE.main(["--directory", str(inside), "--write-index"]) == 2
    assert not inside.exists()
