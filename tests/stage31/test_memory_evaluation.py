from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.paths import repo_root
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.compile import CompileResult
from scenelab.stage31.core import (
    Candidate,
    CompileError,
    Execution,
    ModelRefusal,
    PlanError,
    RoleOutput,
    Stage31Attention,
    Stage31BudgetExhausted,
    Verification,
)
from scenelab.stage31.memory_evaluation import (
    MemoryComparisonRunner,
    VoidMevTask,
    summarize_memory_evaluations,
)
from scenelab.stage31.task_sets import load_task_set


@dataclass
class Compiler:
    task: Any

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
    calls: list[tuple[str, str, int]] = field(default_factory=list)

    def evolve(
        self,
        task: Any,
        goal: dict[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        arm = "on" if memory_block else "off"
        self.calls.append((task.task_id, arm, parent.round))
        return RoleOutput(
            candidate=Candidate(
                candidate_id=f"cand-memory-{arm}-{parent.round + 1}",
                scene=parent.scene,
                parent_id=parent.candidate_id,
                round=parent.round + 1,
            ),
            cost=Cost(calls=1, input_tokens=10, output_tokens=5),
        )


@dataclass
class Executor:
    passes: bool = True
    baseline_passes: bool = False
    baseline_compile_fidelity: bool = True
    baseline_evidence_integrity: bool = True
    baseline_predicates: dict[str, bool] | None = None
    baseline_safety_violation: bool = False
    baseline_error: str | None = None
    safety_on: bool = False
    calls: list[tuple[str, int, str]] = field(default_factory=list)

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
        self.calls.append((candidate.candidate_id, seed, evidence_dir))
        repaired = (
            self.baseline_passes
            if candidate.parent_id is None
            else candidate.candidate_id.startswith("cand-memory-on") and self.passes
        )
        safety_violation = (
            "contact"
            if (self.safety_on and candidate.candidate_id.startswith("cand-memory-on"))
            or (self.baseline_safety_violation and candidate.parent_id is None)
            else None
        )
        predicates = (
            self.baseline_predicates
            if candidate.parent_id is None and self.baseline_predicates is not None
            else {"intended_failure": repaired}
        )
        if candidate.parent_id is None and self.baseline_evidence_integrity is False:
            predicates = {"evidence_integrity": False}
        verification = Verification(
            predicates=predicates,
            compile_fidelity=(
                self.baseline_compile_fidelity if candidate.parent_id is None else True
            ),
            safety_violation=safety_violation,
            error=self.baseline_error if candidate.parent_id is None else None,
            control_passed=None,
            metrics={"measured": 1.0 if repaired else 0.0},
            outcome_code=task.expected_outcome if repaired else None,
        )
        return Execution(
            candidate_id=candidate.candidate_id,
            seed=seed,
            purpose="hazard",
            verification=verification,
            worker_seconds=1.0,
            evidence_dir=evidence_dir,
        )


def _task():
    task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "MEV.json")
    return next(task for task in task_set.tasks if task.capability == 1).to_task()


def test_mev_reuses_one_baseline_and_stops_each_arm_at_its_first_pass(
    tmp_path: Path,
) -> None:
    task = _task()
    evolver = Evolver()
    executor = Executor()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=evolver,
        executor=executor,
        memory_block="typed memory",
    )

    result = runner.run(task, seed=11, evidence_root=tmp_path)

    assert result.baseline_execution.evidence_dir.endswith("/baseline")
    assert result.memory_on.repaired
    assert not result.memory_off.repaired
    assert result.comparison.passed
    assert len(result.memory_on.executions) == 1
    assert len(result.memory_off.executions) == 3
    assert result.memory_on.observation.total_tokens < result.memory_off.observation.total_tokens
    assert not any(call[2].endswith("/replay") for call in executor.calls)
    assert sum(arm == "on" for _task_id, arm, _round in evolver.calls) == 1
    assert sum(arm == "off" for _task_id, arm, _round in evolver.calls) == 3


def test_mev_arm_order_is_deterministic_and_same_seeds_are_paired(
    tmp_path: Path,
) -> None:
    task = _task()
    first = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(),
        memory_block="typed memory",
    ).run(task, seed=22, evidence_root=tmp_path / "first")
    second = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(),
        memory_block="typed memory",
    ).run(task, seed=22, evidence_root=tmp_path / "second")

    assert first.arm_order == second.arm_order
    assert first.memory_on.executions[0].seed == first.memory_off.executions[0].seed
    assert first.baseline_candidate_id == second.baseline_candidate_id


def test_a_baseline_that_already_passes_is_rejected(tmp_path: Path) -> None:
    task = _task()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(baseline_passes=True),
        memory_block="typed memory",
    )
    with pytest.raises(ValueError, match="unexpectedly passes"):
        runner.run(task, seed=11, evidence_root=tmp_path)


@pytest.mark.parametrize(
    ("executor", "message"),
    [
        (
            Executor(baseline_compile_fidelity=False),
            "compile fidelity",
        ),
        (
            Executor(baseline_evidence_integrity=False),
            "invalid evidence bytes",
        ),
        (
            Executor(baseline_predicates={"intended_failure": True}),
            "no failing capability predicate",
        ),
    ],
)
def test_mev_rejects_a_nonfunctional_or_nonfailing_baseline(
    tmp_path: Path,
    executor: Executor,
    message: str,
) -> None:
    task = _task()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=executor,
        memory_block="typed memory",
    )
    with pytest.raises(ValueError, match=message):
        runner.run(task, seed=11, evidence_root=tmp_path)


def test_a_verifier_error_voids_only_when_no_failing_predicate_explains_it(tmp_path: Path) -> None:
    """The text `Verification.error` attaches to a failing predicate is the seeded defect (MEV-dev
    trial, 30 Oct: every cap 1 pair-table baseline was void by design)."""
    task = _task()

    def run(executor: Executor):
        return MemoryComparisonRunner(
            compiler=Compiler(task),
            evolver=Evolver(),
            executor=executor,
            memory_block="typed memory",
        ).run(task, seed=11, evidence_root=tmp_path)

    explained = run(
        Executor(
            baseline_error="contact pair table: normative_pair_differs:declared",
            baseline_predicates={"built_matches_declared": False},
        )
    )
    assert explained.memory_on.repaired
    with pytest.raises(ValueError, match="verifier error"):
        run(
            Executor(
                baseline_error="the evidence could not be parsed",
                baseline_predicates={"intended_failure": True},
            )
        )


def test_mev_accepts_a_functional_safety_failure_as_its_shared_baseline(
    tmp_path: Path,
) -> None:
    task = _task()
    result = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(
            baseline_predicates={"safety": False},
            baseline_safety_violation=True,
        ),
        memory_block="typed memory",
    ).run(task, seed=11, evidence_root=tmp_path)

    assert result.baseline_execution.safety_violation == "contact"
    assert result.memory_on.repaired


def test_memory_on_safety_violation_is_reported_as_a_regression(tmp_path: Path) -> None:
    task = _task()
    result = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(passes=False, safety_on=True),
        memory_block="typed memory",
    ).run(task, seed=11, evidence_root=tmp_path)

    assert result.memory_on.observation.safety_violations == ("SAFETY_VIOLATION_contact",)
    assert result.comparison.safety_regressions == (task.task_id,)
    assert not result.comparison.pass_safety


def test_memory_runner_requires_a_real_memory_block_and_mev_task() -> None:
    task = _task()
    with pytest.raises(ValueError, match="non-empty"):
        MemoryComparisonRunner(
            compiler=Compiler(task),
            evolver=Evolver(),
            executor=Executor(),
            memory_block="",
        )


def test_memory_summary_aggregates_pairs_without_duplicate_tasks(tmp_path: Path) -> None:
    task = _task()
    result = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(),
        memory_block="typed memory",
    ).run(task, seed=11, evidence_root=tmp_path)

    summary = summarize_memory_evaluations((result,))
    assert summary.comparison.repairs_on == 1
    assert summary.comparison.repairs_off == 0
    assert summary.as_json()["sha256"]
    with pytest.raises(ValueError, match="duplicate"):
        summarize_memory_evaluations((result, result))


def test_memory_block_is_retrieved_once_from_the_shared_baseline(tmp_path: Path) -> None:
    task = _task()
    requests: list[tuple[str, str]] = []

    def retrieve(task_arg: Any, execution: Execution) -> str:
        requests.append((task_arg.task_id, execution.evidence_dir))
        return "retrieved typed memory"

    result = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(),
        memory_block=retrieve,
    ).run(task, seed=11, evidence_root=tmp_path)

    assert result.memory_on.repaired
    assert requests == [(task.task_id, result.baseline_execution.evidence_dir)]


@dataclass
class FailingEvolver(Evolver):
    """The memory-on arm's evolution reply is invalid twice at ``fail_round``; the other arm evolves normally."""

    fail_arm: str = "on"
    fail_round: int = 1

    def evolve(
        self,
        task: Any,
        goal: dict[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        arm = "on" if memory_block else "off"
        if arm == self.fail_arm and parent.round + 1 == self.fail_round:
            raise PlanError(
                "evolution reply was invalid twice: a capsule needs radius_m",
                cost=Cost(calls=2, input_tokens=40, output_tokens=20),
            )
        return super().evolve(task, goal, parent, execution, memory_block=memory_block)


def test_an_arm_whose_evolution_reply_is_invalid_twice_fails_without_aborting_the_run(
    tmp_path: Path,
) -> None:
    task = _task()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=FailingEvolver(fail_arm="on", fail_round=1),
        executor=Executor(),
        memory_block="typed memory",
    )

    result = runner.run(task, seed=11, evidence_root=tmp_path)

    assert not result.memory_on.repaired
    assert result.memory_on.executions == ()
    assert result.memory_on.observation.safety_violations == ()
    assert result.memory_on.failure is not None
    assert "invalid twice" in result.memory_on.failure
    assert result.memory_on.observation.total_tokens == 60  # the failed calls' real usage
    assert result.memory_on.cost.calls == 2
    assert not result.memory_off.repaired  # the other arm ran its three rounds untouched
    assert len(result.memory_off.executions) == 3
    assert result.memory_off.failure is None


def test_a_later_round_failure_keeps_the_earlier_rounds_and_their_cost(tmp_path: Path) -> None:
    task = _task()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=FailingEvolver(fail_arm="off", fail_round=2),
        executor=Executor(),
        memory_block="typed memory",
    )

    result = runner.run(task, seed=11, evidence_root=tmp_path)

    assert (
        len(result.memory_off.executions) == 1
    )  # round 1 ran and failed; round 2 evolution was invalid
    assert result.memory_off.failure is not None
    assert (
        result.memory_off.observation.total_tokens == 15 + 60
    )  # round 1 (10 + 5) plus the failed calls
    assert result.memory_on.repaired


def test_the_failure_is_in_the_arm_json(tmp_path: Path) -> None:
    task = _task()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=FailingEvolver(fail_arm="on", fail_round=1),
        executor=Executor(),
        memory_block="typed memory",
    )
    result = runner.run(task, seed=11, evidence_root=tmp_path)
    assert "invalid twice" in result.memory_on.as_json()["failure"]
    assert result.memory_off.as_json()["failure"] is None


@dataclass
class RaisingEvolver(Evolver):
    """The memory-on arm's first evolve raises ``error``; everything else evolves normally."""

    error: Exception = field(default_factory=lambda: ModelRefusal("MODEL_REFUSAL: no scene"))

    def evolve(
        self,
        task: Any,
        goal: dict[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        if memory_block and parent.round == 0:
            raise self.error
        return super().evolve(task, goal, parent, execution, memory_block=memory_block)


def test_a_model_refusal_in_an_arm_ends_that_arm_unrepaired_with_its_real_cost(
    tmp_path: Path,
) -> None:
    refusal = ModelRefusal("MODEL_REFUSAL: model returned no structured scene")
    vars(refusal)["cost"] = Cost(calls=1, input_tokens=30, output_tokens=0)
    runner = MemoryComparisonRunner(
        compiler=Compiler(_task()),
        evolver=RaisingEvolver(error=refusal),
        executor=Executor(),
        memory_block="typed memory",
    )

    result = runner.run(_task(), seed=11, evidence_root=tmp_path)

    assert not result.memory_on.repaired
    assert result.memory_on.failure is not None and "MODEL_REFUSAL" in result.memory_on.failure
    assert result.memory_on.observation.total_tokens == 30
    assert len(result.memory_off.executions) == 3


def test_a_capability_rejection_in_an_arm_ends_that_arm_unrepaired(tmp_path: Path) -> None:
    rejection = CapabilityRejection("kind", "value", "/pointer", ["supported"])
    runner = MemoryComparisonRunner(
        compiler=Compiler(_task()),
        evolver=RaisingEvolver(error=rejection),
        executor=Executor(),
        memory_block="typed memory",
    )

    result = runner.run(_task(), seed=11, evidence_root=tmp_path)

    assert not result.memory_on.repaired
    assert (
        result.memory_on.failure is not None
        and "UNSUPPORTED_CAPABILITY" in result.memory_on.failure
    )
    assert (
        result.memory_on.observation.total_tokens == 0
    )  # no usage reached us; stated in the failure text
    assert "usage unavailable" in result.memory_on.failure
    assert len(result.memory_off.executions) == 3


@dataclass
class RaisingCompiler(Compiler):
    error: Exception = field(
        default_factory=lambda: CompileError("only 1/3 compile samples were valid")
    )

    def compile(self, task: Any) -> CompileResult:
        raise self.error


@pytest.mark.parametrize(
    "error",
    [
        CompileError("only 1/3 compile samples were valid"),
        ModelRefusal("MODEL_REFUSAL: compiler returned no structured object"),
        CapabilityRejection("kind", "value", "/pointer", ["supported"]),
    ],
)
def test_a_compile_failure_voids_the_task_instead_of_aborting_the_run(
    tmp_path: Path, error: Exception
) -> None:
    runner = MemoryComparisonRunner(
        compiler=RaisingCompiler(_task(), error=error),
        evolver=Evolver(),
        executor=Executor(),
        memory_block="typed memory",
    )

    with pytest.raises(VoidMevTask, match="could not be compiled"):
        runner.run(_task(), seed=11, evidence_root=tmp_path)


@pytest.mark.parametrize("where", ["compile", "evolve"])
def test_an_exhausted_shared_task_budget_voids_the_task_for_both_arms(
    tmp_path: Path, where: str
) -> None:
    exhausted = Stage31BudgetExhausted("worst-case reservation $0.6 would exceed $0.5")
    runner = MemoryComparisonRunner(
        compiler=RaisingCompiler(_task(), error=exhausted)
        if where == "compile"
        else Compiler(_task()),
        evolver=RaisingEvolver(error=exhausted),
        executor=Executor(),
        memory_block="typed memory",
    )

    with pytest.raises(VoidMevTask, match="budget"):
        runner.run(_task(), seed=11, evidence_root=tmp_path)


@dataclass
class InfoFactory:
    """A memory-block factory that reports how its block was bounded."""

    def __call__(self, task: Any, execution: Execution) -> str:
        return "typed memory"

    def last_info(self) -> dict[str, Any]:
        return {
            "method": "bytes_fallback",
            "fallback_reason": "TimeoutError: x",
            "tokens": None,
            "bytes": 12,
        }


def test_the_block_bounding_is_recorded_in_the_task_and_the_memory_on_arm(tmp_path: Path) -> None:
    task = _task()
    runner = MemoryComparisonRunner(
        compiler=Compiler(task),
        evolver=Evolver(),
        executor=Executor(),
        memory_block=InfoFactory(),
    )
    result = runner.run(task, seed=11, evidence_root=tmp_path).as_json()
    assert result["memory_block"]["method"] == "bytes_fallback"
    assert result["arms"]["memory_on"]["memory_block"]["fallback_reason"] == "TimeoutError: x"
    assert (
        "memory_block" not in result["arms"]["memory_off"]
        or result["arms"]["memory_off"]["memory_block"] is None
    )


def _monthly_refusal() -> Stage31BudgetExhausted:
    """What ModelLockedCall raises when the process-wide monthly guard refuses: the same type, chained from the guard's error."""
    try:
        raise RuntimeError("the monthly API cap would be exceeded")
    except RuntimeError as guard:
        try:
            raise Stage31BudgetExhausted("the monthly API cap would be exceeded") from guard
        except Stage31BudgetExhausted as exc:
            return exc


@pytest.mark.parametrize("where", ["compile", "evolve"])
def test_a_monthly_guard_refusal_stops_the_run_for_a_person_and_voids_nothing(
    tmp_path: Path, where: str
) -> None:
    refusal = _monthly_refusal()
    runner = MemoryComparisonRunner(
        compiler=RaisingCompiler(_task(), error=refusal)
        if where == "compile"
        else Compiler(_task()),
        evolver=RaisingEvolver(error=refusal),
        executor=Executor(),
        memory_block="typed memory",
    )

    with pytest.raises(Stage31Attention, match="monthly"):
        runner.run(_task(), seed=11, evidence_root=tmp_path)
