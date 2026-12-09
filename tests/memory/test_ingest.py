from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.memory.ingest import (
    IngestError,
    json_patch_operations,
    stage2_outcome_records,
    stage3_v2_records,
    stage31_patch_operations,
    stage31_repair_records,
)
from scenelab.memory.records import TaskSet, validate_ingestible
from scenelab.paths import repo_root
from scenelab.stage31.core import Task

REPO = repo_root()


def test_stage2_admits_the_21_validated_development_repairs_as_outcomes() -> None:
    records = stage2_outcome_records(
        [REPO / "artifacts/engineering-v1-df-r2/ledger.jsonl"],
        task_set=TaskSet.DEVELOPMENT,
    )
    assert len(records) == 21
    assert all(record.kind == "outcome" and not record.repair for record in records)
    assert all(record.gates_before[0].passed is False for record in records)
    assert all(record.gates_after[0].passed for record in records)
    for record in records:
        validate_ingestible(record)


def test_stage2_never_reads_raw_io_and_refuses_a_disallowed_split(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="pilot and development"):
        stage2_outcome_records([], task_set=TaskSet.OFFICIAL)
    path = tmp_path / "ledger.jsonl"
    path.write_text(
        '{"type":"slot","result":{"accepted":true,"case_id":"x","defect_id":"d",'
        '"defect_class":"motion","status":"ACCEPTED","io":"raw text"}}\n'
    )
    records = stage2_outcome_records([path], task_set=TaskSet.DEVELOPMENT)
    assert len(records) == 1
    assert "raw text" not in records[0].model_dump_json()


def test_a_recomputed_stage3_v2_child_becomes_a_typed_repair() -> None:
    path = REPO / "artifacts/stage3-dev-runs-r1/ma-d15-r2/run_record.json"
    records = stage3_v2_records([path], task_set=TaskSet.DEVELOPMENT)
    assert len(records) == 1
    record = records[0]
    assert record.kind == "repair" and record.repair
    assert record.source.value == "stage3"
    assert record.failure_signature.predicate_ids
    assert all(gate.passed for gate in record.gates_after)
    validate_ingestible(record)


def test_stage3_refuses_canonical_and_sealed_splits() -> None:
    path = REPO / "artifacts/stage3-dev-runs-r1/ma-d15-r2/run_record.json"
    for split in (TaskSet.CANONICAL, TaskSet.REHEARSAL, TaskSet.OFFICIAL, TaskSet.MEV):
        with pytest.raises(IngestError, match="development and validation"):
            stage3_v2_records([path], task_set=split)


def test_scene_diff_is_deterministic_json_pointer_operations() -> None:
    before = {"a": {"b": 1, "gone": True}, "items": [1, 2], "same": 3}
    after = {"a": {"b": 2, "added": "x"}, "items": [1, 3], "same": 3}
    operations = json_patch_operations(before, after)
    assert [(op.op, op.pointer, op.value) for op in operations] == [
        ("add", "/a/added", "x"),
        ("replace", "/a/b", 2),
        ("remove", "/a/gone", None),
        ("replace", "/items", [1, 3]),
    ]
    assert operations == json_patch_operations(before, after)


def test_stage31_development_run_becomes_a_typed_repair(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    directory.mkdir()
    before_scene = {
        "capability": 5,
        "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
        "bodies": [{"body_id": "humanoid"}],
        "ground": [],
        "hazards": [{"kind": "cliff"}],
        "initial_gaps_m": {"cliff": 0.4},
    }
    after_scene = {
        **before_scene,
        "actors": [
            {
                "actor_id": "humanoid",
                "actor_kind": "humanoid",
                "capability": {"max_speed_m_s": 1.0},
            }
        ],
        "initial_gaps_m": {"cliff": 1.2},
    }
    checkpoint = {
        "candidates": [
            {"candidate_id": "parent", "round": 0, "scene": before_scene},
            {"candidate_id": "child", "parent_id": "parent", "round": 1, "scene": after_scene},
        ],
        "executions": [
            {
                "candidate_id": "parent",
                "purpose": "hazard",
                "verification": {
                    "predicates": {"safe_stop_distance": False},
                    "compile_fidelity": True,
                    "control_passed": True,
                    "safety_violation": None,
                    "metrics": {"safe_stop_distance": 0.4},
                    "error": None,
                },
            },
            {
                "candidate_id": "child",
                "purpose": "hazard",
                "verification": {
                    "predicates": {"safe_stop_distance": True},
                    "compile_fidelity": True,
                    "control_passed": True,
                    "safety_violation": None,
                    "metrics": {"safe_stop_distance": 1.2},
                    "error": None,
                },
            },
        ],
    }
    (directory / "checkpoint.json").write_text(json.dumps(checkpoint))
    (directory / "record.json").write_text(
        json.dumps(
            {
                "task_id": "dev-cliff",
                "task_kind": "D",
                "model_configuration": "claude-haiku-5-5",
            }
        )
    )
    task = Task(
        task_id="dev-cliff",
        capability=5,
        task_kind="D",
        prompt="Stop before the cliff.",
        truth={"capability": 5},
        expected_outcome="SAFE_STOP_CLIFF",
        control_outcome="REACHED_GOAL",
    )
    records = stage31_repair_records(
        [directory],
        tasks={task.task_id: task},
        task_set=TaskSet.DEVELOPMENT,
    )
    assert len(records) == 1
    assert records[0].kind == "repair"
    assert records[0].task_features.capability == 5
    assert {op.pointer for op in records[0].repair} == {
        "/actors/0/capability",
        "/initial_gaps_m/cliff",
    }


def test_stage31_diff_emits_the_changed_leaf_not_the_whole_list() -> None:
    before = {"actors": [{"id": "a", "payload_kg": 1.0, "speed": 2.0}, {"id": "b"}], "same": 1}
    after = {"actors": [{"id": "a", "payload_kg": 1.5, "speed": 2.0}, {"id": "b"}], "same": 1}
    assert [(op.op, op.pointer, op.value) for op in stage31_patch_operations(before, after)] == [
        ("replace", "/actors/0/payload_kg", 1.5)
    ]


def test_stage31_diff_replaces_a_list_of_scalars_as_one_value() -> None:
    before = {"actor": {"actions": ["drop", "push", "carry"]}}
    after = {"actor": {"actions": ["drop", "pull", "carry"]}}
    assert [(op.op, op.pointer, op.value) for op in stage31_patch_operations(before, after)] == [
        ("replace", "/actor/actions", ["drop", "pull", "carry"])
    ]


def test_stage31_diff_replaces_a_list_whose_length_changed() -> None:
    before = {"hazards": [{"kind": "cliff"}]}
    after = {"hazards": [{"kind": "cliff"}, {"kind": "water"}]}
    assert [(op.op, op.pointer) for op in stage31_patch_operations(before, after)] == [
        ("replace", "/hazards")
    ]


def test_stage31_diff_never_emits_the_candidates_own_identity() -> None:
    before = {
        "scene_id": "s31-d5-3_scene_c0",
        "candidate_id": "c0",
        "stabiliser": {"bound_nm": 50.0},
    }
    after = {
        "scene_id": "s31-d5-3_scene_c1",
        "candidate_id": "c1",
        "stabiliser": {"bound_nm": 70.0},
    }
    assert [(op.op, op.pointer, op.value) for op in stage31_patch_operations(before, after)] == [
        ("replace", "/stabiliser/bound_nm", 70.0)
    ]


def test_stage31_diff_that_only_renames_the_scene_is_no_repair() -> None:
    assert stage31_patch_operations({"scene_id": "a"}, {"scene_id": "b"}) == ()


def test_the_generic_scene_diff_is_unchanged_for_other_sources() -> None:
    # Stage 2/3 ingestion keeps whole-list replacements (the frozen draft ledger was built with them)
    assert [op.pointer for op in json_patch_operations({"items": [1, 2]}, {"items": [1, 3]})] == [
        "/items"
    ]


def test_stage31_diff_never_emits_the_templates_own_scene_id_either() -> None:
    before = {"base_scene": {"scene_id": "street_yard_v1_draft", "seed": 1}, "scene_id": "a"}
    after = {"base_scene": {"scene_id": "street_yard_v1_draft_2", "seed": 2}, "scene_id": "b"}
    assert [(op.pointer, op.value) for op in stage31_patch_operations(before, after)] == [
        ("/base_scene/seed", 2)
    ]
