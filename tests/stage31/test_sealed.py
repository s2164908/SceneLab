from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts import check_stage31_sealed

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
from scenelab.paths import repo_root
from scenelab.stage31.sealed import (
    check_sealed_readiness,
    validate_sealed_directory,
    validate_sealed_set,
)
from scenelab.stage31.task_sets import TaskSet, TaskSpec

SEALED_ROOT = Path("/data/scenelab-stage31/sealed")


def _sealed_set() -> TaskSet:
    tasks = []
    for capability in range(1, 10):
        task_id = f"r1-c{capability}"
        prompt = f"Sealed rehearsal prompt {capability}."
        row = ROW_BY_NUMBER[capability]
        expected = sorted(row.hazard_outcomes)[0]
        tasks.append(
            TaskSpec(
                task_id=task_id,
                capability=capability,
                task_kind="R1",
                prompt=prompt,
                truth=TaskTruthV3(
                    truth_id=f"truth-{task_id}",
                    task_id=task_id,
                    set_id="R1",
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
    return TaskSet(set_id="R1", tasks=tasks, sealed=True)


def test_sealed_r1_and_its_spare_produce_only_hash_facts(tmp_path: Path) -> None:
    task_set = _sealed_set()
    for name in ("R1.json", "R1.spare.json"):
        (tmp_path / name).write_text(
            json.dumps(task_set.model_dump(mode="json")),
            encoding="utf-8",
        )
    index = validate_sealed_directory(tmp_path, sets=("R1",))
    assert set(index) == {"R1.json", "R1.spare.json"}
    assert all(len(item["set_sha256"]) == 64 for item in index.values())
    assert "prompt" not in json.dumps(index)
    assert validate_sealed_set(tmp_path / "R1.json", set_name="R1") == task_set


def test_public_set_cannot_be_used_as_a_sealed_variant(tmp_path: Path) -> None:
    task_set = _sealed_set().model_copy(update={"sealed": False})
    path = tmp_path / "R1.json"
    path.write_text(json.dumps(task_set.model_dump(mode="json")), encoding="utf-8")
    try:
        validate_sealed_set(path, set_name="R1")
    except ValueError:
        pass
    else:
        raise AssertionError("an unsealed R1 set was accepted")


@pytest.mark.skipif(
    not (SEALED_ROOT / "R1.json").is_file(),
    reason="sealed sets are not mounted on this host",
)
def test_all_seventy_two_sealed_tasks_have_compile_faithful_references(
    capsys: pytest.CaptureFixture[str],
) -> None:
    report = check_sealed_readiness(SEALED_ROOT)
    assert report["passed"] is True
    assert report["files"] == 8
    assert report["tasks"] == 72
    assert report["failures"] == []
    assert set(report) == {
        "schema_version",
        "passed",
        "files",
        "tasks",
        "counts_by_file",
        "index_sha256",
        "failures",
    }

    index = repo_root() / "artifacts" / "stage31-sealed" / "index.json"
    if index.is_file():
        assert (
            check_stage31_sealed.main(
                [
                    "--directory",
                    str(SEALED_ROOT),
                    "--index",
                    str(index),
                ]
            )
            == 0
        )
        output = capsys.readouterr().out
        assert json.loads(output)["index_matches"] is True
        assert "prompt" not in output.lower()
