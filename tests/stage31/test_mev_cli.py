from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.compile import CompileResult
from scenelab.stage31.core import Candidate, Execution, RoleOutput, Verification
from scenelab.stage31.mev_cli import MEVCliError, run_mev_comparison
from scenelab.stage31.task_sets import load_task_set


@dataclass
class Compiler:
    def compile(self, task: Any) -> CompileResult:
        return CompileResult(
            goal={
                "goal_id": task.task_id,
                "capability": task.capability,
                "prompt_sha256": task.prompt_sha256,
                "expected_outcome": task.expected_outcome,
            },
            samples=(),
            cost=Cost(),
        )


@dataclass
class Evolver:
    calls: list[tuple[str, bool]] = field(default_factory=list)

    def evolve(
        self,
        task: Any,
        goal: dict[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        has_memory = "typed memory" in memory_block
        self.calls.append((task.task_id, has_memory))
        return RoleOutput(
            candidate=Candidate(
                candidate_id=f"cand-{task.task_id}-{parent.round + 1}-{has_memory}",
                scene=parent.scene,
                parent_id=parent.candidate_id,
                round=parent.round + 1,
            ),
            cost=Cost(calls=1, input_tokens=10, output_tokens=5),
        )


@dataclass
class Executor:
    calls: list[str] = field(default_factory=list)

    def execute(
        self,
        *,
        task: Any,
        candidate: Candidate,
        seed: int,
        purpose: str,
        evidence_dir: str,
        goal: dict[str, Any] | None = None,
    ) -> Execution:
        self.calls.append(candidate.candidate_id)
        baseline = candidate.parent_id is None
        repaired = not baseline and "-True" in candidate.candidate_id
        return Execution(
            candidate_id=candidate.candidate_id,
            seed=seed,
            purpose="hazard",
            verification=Verification(
                predicates={"repair": repaired},
                compile_fidelity=True,
                metrics={"repair": float(repaired)},
                outcome_code=task.expected_outcome if repaired else None,
            ),
            worker_seconds=1.0,
            evidence_dir=evidence_dir,
        )


@dataclass
class Policy:
    def sha256(self) -> str:
        return "1" * 64


def _task():
    task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "MEV.json")
    return next(task for task in task_set.tasks if task.capability == 1).to_task()


def _factory(compiler: Compiler, evolver: Evolver, executor: Executor):
    def build(**_: Any) -> Any:
        return SimpleNamespace(
            runner=SimpleNamespace(
                compiler=compiler,
                evolver=evolver,
                executor=executor,
            )
        )

    return build


def _run(tmp_path: Path, *, memory_block: str = "typed memory", factory=None) -> dict[str, Any]:
    compiler = Compiler()
    evolver = Evolver()
    executor = Executor()
    return run_mev_comparison(
        tasks=[_task()],
        seeds=[11],
        out=tmp_path,
        configuration_id="haiku-benchmark-v1",
        budget_usd=2,
        memory_block=memory_block,
        policy=Policy(),
        task_set_sha256="2" * 64,
        verifier_factory=lambda: None,
        pipeline_factory=factory or _factory(compiler, evolver, executor),
        require_complete=False,
    )


def test_mev_cli_reuses_one_baseline_and_resumes_finished_tasks(tmp_path: Path) -> None:
    result = _run(tmp_path)

    assert result["pending"] == 0
    assert result["comparison"]["passed"]
    assert len(result["tasks"]) == 1
    assert result["tasks"][0]["arms"]["memory_on"]["repaired"] is True
    assert result["tasks"][0]["arms"]["memory_off"]["repaired"] is False
    assert (tmp_path / "comparison.json").is_file()
    ledger_before = (tmp_path / "ledger.jsonl").read_bytes()

    resumed = run_mev_comparison(
        tasks=[_task()],
        seeds=[11],
        out=tmp_path,
        configuration_id="haiku-benchmark-v1",
        budget_usd=2,
        memory_block="typed memory",
        policy=Policy(),
        task_set_sha256="2" * 64,
        verifier_factory=lambda: None,
        pipeline_factory=lambda **_: pytest.fail("a completed task must not call the pipeline"),
        require_complete=False,
    )

    assert resumed == result
    assert (tmp_path / "ledger.jsonl").read_bytes() == ledger_before


def test_mev_cli_ledger_refuses_changed_memory_or_tasks(tmp_path: Path) -> None:
    _run(tmp_path)

    with pytest.raises(MEVCliError, match="header differs"):
        _run(tmp_path, memory_block="different memory")


def test_mev_cli_rejects_a_tampered_retained_result(tmp_path: Path) -> None:
    _run(tmp_path)
    path = tmp_path / "tasks" / _task().task_id / "seed-11" / "result.json"
    value = json.loads(path.read_text())
    value["arms"]["memory_on"]["total_tokens"] += 1
    path.write_text(json.dumps(value))

    with pytest.raises(MEVCliError, match="observation hash"):
        _run(tmp_path)


def test_a_task_whose_baseline_does_not_fail_is_reported_void_not_dropped() -> None:
    from scenelab.memory.evaluate import ArmObservation, evaluate_comparison

    observation = ArmObservation(task_id="m1", repaired=True, safety_violations=(), total_tokens=5)
    worse = ArmObservation(task_id="m1", repaired=False, safety_violations=(), total_tokens=9)
    comparison = evaluate_comparison((observation,), (worse,), void_task_ids=("m2",))
    assert comparison.void_tasks == ("m2",)
    assert comparison.repairs_on == 1 and comparison.repairs_off == 0
    # The final comparison must account for all 18 tasks, observed or void.
    with pytest.raises(ValueError, match="observed or void"):
        evaluate_comparison((observation,), (worse,), void_task_ids=("m2",), require_all_tasks=True)
    with pytest.raises(ValueError, match="listed twice or also observed"):
        evaluate_comparison((observation,), (worse,), void_task_ids=("m1",))
