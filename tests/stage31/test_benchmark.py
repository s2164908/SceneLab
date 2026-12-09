from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path

from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.benchmark import BenchmarkRunner, Stage31Ledger
from scenelab.stage31.core import Task
from scenelab.stage31.infra_policy import InfraPolicy, WatchdogCalibration
from scenelab.stage31.loop import EvaluationResult
from scenelab.stage31.matrix import MatrixCell, official_matrix


def _policy() -> InfraPolicy:
    return InfraPolicy(
        retryable_reasons=frozenset(
            {
                "unity_crash",
                "suite_timeout",
                "worker_fault",
                "display_unavailable",
                "provider_outage",
            }
        ),
        attention_reasons=frozenset({"harness_defect"}),
        functional_policy="everything_else_is_functional_and_final",
        max_retries=2,
        resume_from_last_completed_step=True,
        watchdog=WatchdogCalibration("frozen", "p99.9 x 1.5", 10.0, 20.0, 30.0, ("fake",)),
        canonical={},
    )


def _task(cell: MatrixCell) -> Task:
    return Task(
        task_id=f"c{cell.capability}-{cell.task}",
        capability=cell.capability,
        task_kind=cell.task,
        prompt=f"Task {cell.key}",
        truth={"capability": cell.capability},
        expected_outcome="REACHED_GOAL",
    )


def test_matrix_ledger_is_frozen_and_max_two_are_in_flight(tmp_path: Path) -> None:
    matrix = official_matrix()
    resolver = _task

    def evaluator(task: Task, seed: int, evidence_root: str) -> EvaluationResult:
        return EvaluationResult(
            task=task,
            seed=seed,
            status="failed",
            outcome_code="BUDGET_EXHAUSTED",
            reason="synthetic",
            cost=Cost(),
            wall_s=0.0,
        )

    runner = BenchmarkRunner(
        matrix=matrix,
        resolver=resolver,
        evaluator=evaluator,
        model_configuration="haiku-benchmark-v1",
        ledger_path=tmp_path / "ledger.jsonl",
        runs_dir=tmp_path / "runs",
        policy=_policy(),
        lock_factory=lambda _lane, _purpose: nullcontext(),
    )
    summary = runner.run(max_evaluations=2)
    assert summary.completed == 2
    assert summary.failed == 2
    assert summary.pending == 79
    ledger = Stage31Ledger.open(tmp_path / "ledger.jsonl", runner._header())
    assert [row["cell"] for row in ledger.records] == [
        matrix.order[0].key,
        matrix.order[1].key,
    ]

    resumed = runner.run(max_evaluations=1)
    assert resumed.completed == 3
    assert resumed.failed == 3


def test_a_finished_slot_is_refilled_while_the_slow_head_runs_and_the_ledger_keeps_order(
    tmp_path: Path,
) -> None:
    import threading
    import time

    matrix = official_matrix()
    first, second, third = matrix.order[0], matrix.order[1], matrix.order[2]
    release_head = threading.Event()
    third_started = threading.Event()

    def evaluator(task: Task, seed: int, evidence_root: str) -> EvaluationResult:
        key = f"c{task.capability:02d}/{task.task_kind}/{seed}"
        if key == first.key:
            assert third_started.wait(timeout=10), "the free slot was not refilled"
            release_head.set()
        elif key == third.key:
            third_started.set()
        return EvaluationResult(
            task=task,
            seed=seed,
            status="failed",
            outcome_code="BUDGET_EXHAUSTED",
            reason="synthetic",
            cost=Cost(),
            wall_s=0.0,
        )

    runner = BenchmarkRunner(
        matrix=matrix,
        resolver=_task,
        evaluator=evaluator,
        model_configuration="haiku-benchmark-v1",
        ledger_path=tmp_path / "ledger.jsonl",
        runs_dir=tmp_path / "runs",
        policy=_policy(),
        lock_factory=lambda _lane, _purpose: nullcontext(),
    )
    started = time.monotonic()
    summary = runner.run(max_evaluations=3)
    assert time.monotonic() - started < 10
    assert summary.completed == 3
    ledger = Stage31Ledger.open(tmp_path / "ledger.jsonl", runner._header())
    assert [row["cell"] for row in ledger.records] == [
        first.key,
        second.key,
        third.key,
    ]
    assert release_head.is_set()
