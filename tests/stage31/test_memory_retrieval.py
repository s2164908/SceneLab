from __future__ import annotations

from scenelab.memory.features import FailureSignature, scene_features
from scenelab.memory.inject import MEMORY_HEADER
from scenelab.memory.records import (
    CauseCode,
    GateVerdict,
    MemoryRecordV1,
    MemorySource,
    Provenance,
    RepairOperation,
    TaskSet,
)
from scenelab.paths import repo_root
from scenelab.stage31.core import Execution, Verification
from scenelab.stage31.memory_retrieval import (
    EMPTY_MEMORY_SCAFFOLD,
    baseline_retrieval,
    rendered_memory_sha256,
    retrieval_block_factory,
)
from scenelab.stage31.scene_factory import scene_for_mapping
from scenelab.stage31.task_sets import load_task_set


def _task():
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "MEV-dev.json",
        validate_truth=True,
    )
    return next(task for task in task_set.tasks if task.capability == 1).to_task()


def _baseline(task) -> Execution:
    return Execution(
        candidate_id="baseline",
        seed=11,
        purpose="hazard",
        verification=Verification(
            predicates={
                "restitution_in_band": False,
                "derived_outcome_available": False,
            },
            compile_fidelity=True,
            metrics={"restitution": 0.20},
        ),
        worker_seconds=1.0,
        evidence_dir="/tmp/baseline",
    )


def _record(task) -> MemoryRecordV1:
    assert task.failing_candidate is not None
    features = scene_features(scene_for_mapping(task.failing_candidate))
    signature = FailureSignature(
        predicate_ids=("derived_outcome_available", "restitution_in_band"),
        metric_bins={"derived_outcome_available": 0, "restitution_in_band": 2},
    )
    return MemoryRecordV1(
        record_id="retrieval-cap-1",
        kind="repair",
        source=MemorySource.STAGE31,
        task_set=TaskSet.D_FAIL,
        task_id="s31-df1-1",
        task_sha256="a" * 64,
        layout_sha256="b" * 64,
        task_features=features,
        failure_signature=signature,
        cause=CauseCode.PHYSICS_MATERIAL,
        repair=(
            RepairOperation(
                op="replace",
                pointer="/material_pairs/0/restitution",
                value=0.55,
            ),
        ),
        gates_before=(
            GateVerdict(id="derived_outcome_available", passed=False, value=None),
            GateVerdict(id="restitution_in_band", passed=False, value=0.20),
        ),
        gates_after=(
            GateVerdict(id="derived_outcome_available", passed=True, value=None),
            GateVerdict(id="restitution_in_band", passed=True, value=0.55),
        ),
        provenance=Provenance(
            model_id="claude-haiku-5-5",
            served_model="claude-haiku-5-5",
        ),
    )


def test_retrieval_uses_the_shared_baseline_failure_and_renders_a_bounded_block() -> None:
    task = _task()
    baseline = _baseline(task)
    record = _record(task)

    retrieval = baseline_retrieval((record,), task=task, execution=baseline)
    block = retrieval_block_factory((record,))(task, baseline)

    assert not retrieval.abstain
    assert retrieval.records[0].record == record
    assert block.startswith(MEMORY_HEADER)
    assert "restitution_in_band" in block
    assert "/material_pairs/0/restitution" in block
    assert len(block.encode()) <= 600
    assert rendered_memory_sha256((record,)) == rendered_memory_sha256((record,))


def test_memory_off_scaffold_is_nonempty_but_has_no_records() -> None:
    assert EMPTY_MEMORY_SCAFFOLD.startswith(MEMORY_HEADER)
    assert EMPTY_MEMORY_SCAFFOLD.rstrip().endswith("[]")


def test_the_factory_with_a_counter_records_how_the_block_was_bounded() -> None:
    task = _task()
    baseline = _baseline(task)
    record = _record(task)
    factory = retrieval_block_factory((record,), counter=lambda _text: 120)
    block = factory(task, baseline)
    info = factory.last_info()
    assert block.startswith(MEMORY_HEADER)
    assert info["method"] == "tokens" and info["tokens"] == 120
    assert info["bytes"] == len(block.encode())
    assert info["retrieved"] and info["retrieved"][0]["record_id"] == record.record_id


def test_the_factory_falls_back_to_bytes_when_the_counter_fails() -> None:
    task = _task()
    baseline = _baseline(task)

    def broken(_text: str) -> int:
        raise ConnectionError("offline")

    factory = retrieval_block_factory((_record(task),), counter=broken)
    block = factory(task, baseline)
    info = factory.last_info()
    assert block.startswith(MEMORY_HEADER)
    assert info["method"] == "bytes_fallback" and "offline" in str(info["fallback_reason"])


def test_the_factory_without_a_counter_is_the_byte_bound() -> None:
    task = _task()
    factory = retrieval_block_factory((_record(task),))
    factory(task, _baseline(task))
    assert factory.last_info()["method"] == "bytes"
