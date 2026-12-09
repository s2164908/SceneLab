from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
from scenelab.stage31.matrix import official_matrix
from scenelab.stage31.scene_factory import failing_candidate
from scenelab.stage31.task_sets import TaskResolver, TaskSet, TaskSetError, TaskSpec, load_task_set

DEFECTS = {
    1: "pvc_concrete_restitution_too_low",
    2: "grasp_joint_created_without_two_pad_contact",
    3: "hurdle_contact",
    4: "object_attached_at_start",
    5: "cliff_stop_short",
    6: "bridge_treated_as_valid_when_too_narrow",
    7: "water_treated_as_ground",
    8: "predicted_unavoidable_impact",
    9: "swerved_into_protected_actor",
}


def _task(capability: int, kind: str, *, suffix: str = "") -> TaskSpec:
    task_id = f"c{capability}-{kind}{suffix}"
    prompt = f"Task for capability {capability}."
    row = ROW_BY_NUMBER[capability]
    outcome = sorted(row.hazard_outcomes)[0]
    sealed = kind in {"R1", "R2", "O1", "O2"}
    truth = TaskTruthV3(
        truth_id=f"truth-{task_id}",
        task_id=task_id,
        set_id=kind,  # type: ignore[arg-type]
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
        expected_outcome=outcome,
        control_outcome=expected_control_outcome(capability, outcome),
        hazard_outcomes=sorted(row.hazard_outcomes),
        sealed=sealed,
    )
    return TaskSpec(
        task_id=task_id,
        capability=capability,
        task_kind=kind,  # type: ignore[arg-type]
        prompt=prompt,
        truth=truth,
        failing_candidate=(
            failing_candidate(
                capability,
                task_id=task_id,
                variant=1,
                defect=DEFECTS[capability],
            )
            if kind in {"D-fail", "MEV-dev", "MEV"}
            else None
        ),
    )


def test_public_singletons_require_one_task_per_capability() -> None:
    task_set = TaskSet(
        set_id="C",
        tasks=[_task(capability, "C") for capability in range(1, 10)],
        sealed=False,
    )
    assert len(task_set.tasks) == 9
    with pytest.raises(ValueError, match="one task per capability"):
        TaskSet(set_id="C", tasks=[_task(1, "C")], sealed=False)


def test_official_resolver_requires_c_o1_o2_for_every_capability() -> None:
    tasks = [_task(capability, kind) for capability in range(1, 10) for kind in ("C", "O1", "O2")]
    resolver = TaskResolver(tasks).require(official_matrix())
    assert resolver(official_matrix().cells[0]).capability == 1
    with pytest.raises(TaskSetError, match="O2"):
        TaskResolver(tasks[:-1]).require(official_matrix())


def test_task_set_round_trips_and_rejects_duplicate_ids(tmp_path: Path) -> None:
    task_set = TaskSet(
        set_id="C",
        tasks=[_task(capability, "C") for capability in range(1, 10)],
        sealed=False,
    )
    path = tmp_path / "c.json"
    path.write_text(json.dumps(task_set.model_dump(mode="json")))
    assert load_task_set(path) == task_set
    payload = task_set.model_dump(mode="json")
    payload["tasks"][1]["task_id"] = payload["tasks"][0]["task_id"]
    payload["tasks"][1]["truth"]["task_id"] = payload["tasks"][0]["task_id"]
    with pytest.raises(ValueError, match="unique"):
        TaskSet.model_validate(payload)


def test_mev_has_exactly_eighteen_tasks() -> None:
    tasks = [
        _task(capability, "MEV", suffix=f"-{index}")
        for capability in range(1, 10)
        for index in range(2)
    ]
    assert len(TaskSet(set_id="MEV", tasks=tasks, sealed=False).tasks) == 18
    with pytest.raises(ValueError, match="exactly 18"):
        TaskSet(set_id="MEV", tasks=tasks[:-1], sealed=False)
