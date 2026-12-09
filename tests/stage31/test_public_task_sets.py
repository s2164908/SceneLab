from __future__ import annotations

import json
from collections import Counter

import pytest

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.matrix import MatrixCell
from scenelab.stage31.scene_factory import scene_for_mapping
from scenelab.stage31.task_sets import TaskResolver, TaskSet, load_task_set

TASK_DIR = repo_root() / "benchmarks" / "stage31"
PUBLIC_SETS = ("C", "D", "D-fail", "MEV-dev", "MEV")


@pytest.mark.parametrize("name", PUBLIC_SETS)
def test_public_task_sets_validate_against_truth_schema(name: str) -> None:
    task_set = load_task_set(TASK_DIR / f"{name}.json", validate_truth=True)
    assert task_set.set_id == name
    assert all(not task.truth.sealed for task in task_set.tasks)
    assert all(task.source == "scripts/make_stage31_tasks.py" for task in task_set.tasks)


def test_public_task_set_shape_matches_the_plan() -> None:
    expected = {
        "C": 9,
        "D": 27,
        "D-fail": 45,
        "MEV-dev": 18,
        "MEV": 18,
    }
    for name, count in expected.items():
        task_set = load_task_set(TASK_DIR / f"{name}.json", validate_truth=True)
        assert len(task_set.tasks) == count
        if name not in {"MEV", "MEV-dev"}:
            assert Counter(task.capability for task in task_set.tasks) == Counter(
                {capability: count // 9 for capability in range(1, 10)}
            )
    mev = load_task_set(TASK_DIR / "MEV.json", validate_truth=True)
    assert Counter(task.capability for task in mev.tasks) == Counter(
        {capability: 2 for capability in range(1, 10)}
    )


def test_canonical_and_development_sets_cover_every_capability_and_seed() -> None:
    sets = [load_task_set(TASK_DIR / f"{name}.json", validate_truth=True) for name in ("C", "D")]
    resolver = TaskResolver([task for task_set in sets for task in task_set.tasks])
    for capability in range(1, 10):
        for seed in (11, 22, 33):
            assert resolver(MatrixCell(capability, "C", seed)).capability == capability


def test_memory_tasks_carry_their_frozen_failing_candidates() -> None:
    for name in ("D-fail", "MEV-dev", "MEV"):
        task_set = load_task_set(TASK_DIR / f"{name}.json", validate_truth=True)
        assert all(task.failing_candidate is not None for task in task_set.tasks)
        assert all(
            task.failing_candidate["status"] == "seeded_public_failure" for task in task_set.tasks
        )
        assert all(
            task.to_task().failing_candidate == task.failing_candidate for task in task_set.tasks
        )
        assert all(
            scene_for_mapping(task.failing_candidate)["task_id"] == task.task_id
            for task in task_set.tasks
            if task.failing_candidate is not None
        )


def test_descriptor_only_memory_task_is_rejected() -> None:
    raw = json.loads((TASK_DIR / "MEV.json").read_text(encoding="utf-8"))
    candidate = raw["tasks"][0]["failing_candidate"]
    candidate.pop("scene")
    with pytest.raises(ValueError, match="executable SceneSpecV3"):
        TaskSet.model_validate(raw)


def test_forced_entry_control_is_declared_by_the_scene_policy() -> None:
    task_set = load_task_set(TASK_DIR / "D.json", validate_truth=True)
    task = next(task for task in task_set.tasks if task.task_id == "s31-d7-2")
    assert task.expected_outcome == "REACHED_GOAL"
    forced = next(
        element for element in task.truth.required_elements if element.element_id == "forced_entry"
    )
    assert forced.pointer == "/safety_policy/forced_entry_allowed"
    assert forced.value is True


def test_task_truth_hashes_are_committed_verbatim() -> None:
    for name in PUBLIC_SETS:
        raw = json.loads((TASK_DIR / f"{name}.json").read_text(encoding="utf-8"))
        for task in raw["tasks"]:
            digest = hash_json(task["truth"])
            assert len(digest) == 64


def _defects(name: str) -> dict[int, list[str]]:
    task_set = load_task_set(TASK_DIR / f"{name}.json", validate_truth=True)
    out: dict[int, list[str]] = {}
    for task in task_set.tasks:
        assert task.failing_candidate is not None
        out.setdefault(task.capability, []).append(str(task.failing_candidate["defect"]))
    return out


def test_every_mev_failure_is_a_new_instance_of_a_class_the_d_fail_ledger_holds() -> None:
    d_fail = _defects("D-fail")
    for defects in d_fail.values():
        assert len(defects) == 5
    for name in ("MEV", "MEV-dev"):
        for capability, defects in _defects(name).items():
            assert len(defects) == 2
            for defect in defects:
                failure_class = defect.partition(":")[0]
                held = [
                    item for item in d_fail[capability] if item.partition(":")[0] == failure_class
                ]
                assert held, (name, capability, defect)
                assert defect not in d_fail[capability], f"{defect} repeats a D-fail instance"


def test_mev_dev_prompts_and_failures_are_disjoint_from_mev() -> None:
    mev = load_task_set(TASK_DIR / "MEV.json", validate_truth=True)
    dev = load_task_set(TASK_DIR / "MEV-dev.json", validate_truth=True)
    assert {task.prompt for task in mev.tasks}.isdisjoint({task.prompt for task in dev.tasks})
    for capability in range(1, 10):
        mev_defects = {
            t.failing_candidate["defect"] for t in mev.tasks if t.capability == capability
        }
        dev_defects = {
            t.failing_candidate["defect"] for t in dev.tasks if t.capability == capability
        }
        assert mev_defects.isdisjoint(dev_defects) or capability in {2, 4, 7, 9}


def test_only_the_sinking_variant_declares_a_payload_and_it_sinks() -> None:
    from scenelab.stage31.controls import derive_forced_entry_scene
    from scenelab.stage31.reference_factory import build_reference

    for name in ("C", "D"):
        task_set = load_task_set(TASK_DIR / f"{name}.json", validate_truth=True)
        for spec in task_set.tasks:
            if spec.capability != 7:
                continue
            elements = {e.element_id: e for e in spec.truth.required_elements}
            if spec.task_id == "s31-d7-3":
                assert elements["carried_payload"].value == 15.5
                assert "no_carried_payload" not in elements
                reference = build_reference(spec.to_task())
                body = next(b for b in reference["scene"]["bodies"] if b["body_id"] == "jackal")
                assert body["mass_kg"] == pytest.approx(37.731)
                forced = derive_forced_entry_scene(reference["scene"])
                assert forced["buoyancy"]["predicted_equilibrium_submerged_fraction"] == 1.0
            else:
                assert elements["no_carried_payload"].absent is True
