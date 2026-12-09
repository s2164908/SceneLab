"""The paired Stage 3.1 experience-memory evaluation protocol.

MEV evaluates two arms from one frozen failing execution.  The baseline is executed once and the
same evidence is handed to both arms; each arm may evolve for at most three rounds and never
replays.  This module records enough typed data for :mod:`scenelab.memory.evaluate` without
storing model text.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal, Protocol

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.memory.evaluate import (
    ArmObservation,
    MemoryComparison,
    evaluate_comparison,
)
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.compile import CompileResult
from scenelab.stage31.core import (
    Candidate,
    CompileError,
    Evolver,
    Execution,
    Executor,
    ModelRefusal,
    PlanError,
    RoleOutput,
    Stage31Attention,
    Stage31BudgetExhausted,
    Task,
    combine_cost,
    derived_seed,
)
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.scene_factory import scene_for_mapping
from scenelab.stage31.select import candidate_passed, safety_code

MEMORY_ROUNDS: Final = 3
MemoryArm = Literal["memory_on", "memory_off"]


class MemoryCompiler(Protocol):
    def compile(self, task: Task) -> CompileResult: ...


MemoryBlockFactory = Callable[[Task, Execution], str]


@dataclass(frozen=True)
class MemoryArmResult:
    arm: MemoryArm
    repaired: bool
    observation: ArmObservation
    candidates: tuple[Candidate, ...]
    executions: tuple[Execution, ...]
    cost: Cost
    failure: str | None = None
    memory_block: dict[str, Any] | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "arm": self.arm,
            "failure": self.failure,
            "memory_block": self.memory_block,
            "repaired": self.repaired,
            "total_tokens": self.observation.total_tokens,
            "safety_violations": list(self.observation.safety_violations),
            "candidate_ids": [candidate.candidate_id for candidate in self.candidates],
            "executions": [
                {
                    "candidate_id": execution.candidate_id,
                    "seed": execution.seed,
                    "predicates": dict(execution.verification.predicates),
                    "safety_violation": execution.verification.safety_violation,
                    "outcome_code": execution.verification.outcome_code,
                    "evidence_dir": execution.evidence_dir,
                }
                for execution in self.executions
            ],
            "cost": {
                "calls": self.cost.calls,
                "usd": str(self.cost.usd),
                "input_tokens": self.cost.input_tokens,
                "output_tokens": self.cost.output_tokens,
            },
        }


@dataclass(frozen=True)
class MemoryEvaluationResult:
    task_id: str
    seed: int
    baseline_candidate_id: str
    baseline_execution: Execution
    arm_order: tuple[MemoryArm, ...]
    memory_on: MemoryArmResult
    memory_off: MemoryArmResult
    comparison: MemoryComparison
    memory_block: dict[str, Any] | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "schema_version": "stage31-memory-evaluation/v1",
            "task_id": self.task_id,
            "seed": self.seed,
            "baseline": {
                "candidate_id": self.baseline_candidate_id,
                "evidence_dir": self.baseline_execution.evidence_dir,
                "predicates": dict(self.baseline_execution.verification.predicates),
                "safety_violation": self.baseline_execution.verification.safety_violation,
            },
            "arm_order": list(self.arm_order),
            "memory_block": self.memory_block,
            "arms": {
                "memory_on": self.memory_on.as_json(),
                "memory_off": self.memory_off.as_json(),
            },
            "comparison": self.comparison.model_dump(mode="json"),
            "sha256": hash_json(
                {
                    "task_id": self.task_id,
                    "seed": self.seed,
                    "on": self.memory_on.observation.model_dump(mode="json"),
                    "off": self.memory_off.observation.model_dump(mode="json"),
                }
            ),
        }


class VoidMevTask(ValueError):
    """The frozen baseline did not fail when the comparison ran, so the task cannot be compared.

    It is reported as void with this reason and never dropped silently.
    """

    def __init__(self, reason: str, evidence_dir: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.evidence_dir = evidence_dir


@dataclass(frozen=True)
class MemoryEvaluationSummary:
    results: tuple[MemoryEvaluationResult, ...]
    comparison: MemoryComparison

    def as_json(self) -> dict[str, Any]:
        payload = {
            "schema_version": "stage31-memory-comparison/v1",
            "tasks": [result.as_json() for result in self.results],
            "comparison": self.comparison.model_dump(mode="json"),
        }
        payload["sha256"] = hash_json(payload)
        return payload


def summarize_memory_evaluations(
    results: tuple[MemoryEvaluationResult, ...],
    *,
    require_all_tasks: bool = False,
) -> MemoryEvaluationSummary:
    """Combine paired task results into the gate's single comparison record."""
    task_ids = [result.task_id for result in results]
    if len(task_ids) != len(set(task_ids)):
        raise ValueError("memory evaluation results contain duplicate task ids")
    comparison = evaluate_comparison(
        tuple(result.memory_on.observation for result in results),
        tuple(result.memory_off.observation for result in results),
        require_all_tasks=require_all_tasks,
    )
    return MemoryEvaluationSummary(results=results, comparison=comparison)


@dataclass
class MemoryComparisonRunner:
    compiler: MemoryCompiler
    evolver: Evolver
    executor: Executor
    memory_block: str | MemoryBlockFactory
    memory_off_block: str = ""
    rounds: int = MEMORY_ROUNDS

    def __post_init__(self) -> None:
        if not 1 <= self.rounds <= MEMORY_ROUNDS:
            raise ValueError(f"memory evaluation rounds must be in 1..{MEMORY_ROUNDS}")
        if isinstance(self.memory_block, str) and not self.memory_block.strip():
            raise ValueError("memory-on needs a non-empty frozen memory block")

    def run(
        self,
        task: Task,
        *,
        seed: int,
        evidence_root: str | Path,
    ) -> MemoryEvaluationResult:
        try:
            return self._run_task(task, seed=seed, evidence_root=evidence_root)
        except Stage31BudgetExhausted as exc:
            if exc.__cause__ is not None:
                # ModelLockedCall raises the same type, chained from the guard's error, when the process-wide MONTHLY
                # guard refuses: that is not this task's budget and must not void every remaining task with a
                # misleading reason. It stops the run for a person.
                raise Stage31Attention(
                    f"the monthly spend guard refused during {task.task_id}: {exc}"[:500]
                ) from exc
            # The per-task budget is shared by both arms; when it runs out the pair is void, so it stays fair
            # (no per-arm budgets). Stage31InfraFailure is NOT caught here: a known deviation (DEC-144), a resumed
            # task restarts from scratch and any re-sampled calls are reported separately.
            raise VoidMevTask(f"the shared per-task budget ran out: {exc}"[:500]) from exc

    def _run_task(
        self,
        task: Task,
        *,
        seed: int,
        evidence_root: str | Path,
    ) -> MemoryEvaluationResult:
        if task.task_kind not in {"MEV-dev", "MEV"}:
            raise ValueError("the paired comparison accepts MEV-dev or MEV tasks only")
        if task.failing_candidate is None:
            raise ValueError("a MEV task must carry its frozen failing candidate")

        try:
            compiled = self.compiler.compile(task)
        except (CompileError, ModelRefusal, CapabilityRejection) as exc:
            # Neither arm can start without the goal: the task is reported void with this reason, never dropped
            # and never an abort of the counted comparison.
            raise VoidMevTask(
                f"the MEV goal could not be compiled: {type(exc).__name__}: {exc}"[:500]
            ) from exc
        goal = compiled.goal
        baseline_scene = scene_for_mapping(task.failing_candidate)
        baseline_scene["goal_sha256"] = hash_json(goal)
        baseline = Candidate(
            candidate_id=candidate_id(baseline_scene),
            scene=baseline_scene,
            parent_id=None,
            round=0,
        )
        root = Path(evidence_root)
        baseline_execution = self._execute(
            task=task,
            candidate=baseline,
            goal=goal,
            seed=derived_seed(seed, 0, "hazard"),
            evidence_dir=root / "baseline",
        )
        if candidate_passed(task, baseline_execution):
            raise VoidMevTask(
                "the frozen MEV baseline unexpectedly passes", baseline_execution.evidence_dir
            )
        # `Verification.error` also carries the text that DESCRIBES a failing predicate ("built differs
        # from declared: ...", "numeric obligation differs ...", "contact pair table: ..."): the seeded
        # defect itself.  The baseline is void for a verifier error only when no failing capability
        # predicate (or safety violation) explains it, otherwise nearly every built-geometry class
        # (cap 1 pair table, caps 2/4 joints, 5 and 6 numbers, 7 buoyancy) would be void by design.
        explained = baseline_execution.verification.safety_violation is not None or any(
            passed is False and name not in {"compile_fidelity", "evidence_integrity"}
            for name, passed in baseline_execution.verification.predicates.items()
        )
        if (
            baseline_execution.verification.error is not None
            and not explained
            and baseline_execution.verification.compile_fidelity is True
        ):
            raise VoidMevTask(
                f"the frozen MEV baseline has a verifier error: "
                f"{baseline_execution.verification.error}",
                baseline_execution.evidence_dir,
            )
        if baseline_execution.verification.compile_fidelity is not True:
            raise VoidMevTask(
                "the frozen MEV baseline does not pass compile fidelity",
                baseline_execution.evidence_dir,
            )
        baseline_predicates = baseline_execution.verification.predicates
        if baseline_predicates.get("evidence_integrity") is False:
            raise VoidMevTask(
                "the frozen MEV baseline has invalid evidence bytes",
                baseline_execution.evidence_dir,
            )
        if baseline_execution.verification.safety_violation is None and not any(
            passed is False and name not in {"compile_fidelity", "evidence_integrity"}
            for name, passed in baseline_predicates.items()
        ):
            raise VoidMevTask(
                "the frozen MEV baseline has no failing capability predicate",
                baseline_execution.evidence_dir,
            )
        memory_block = (
            self.memory_block
            if isinstance(self.memory_block, str)
            else self.memory_block(task, baseline_execution)
        )
        if not memory_block.strip():
            raise ValueError("memory-on retrieval returned an empty memory block")
        describe = getattr(self.memory_block, "last_info", None)
        block_info: dict[str, Any] | None = (
            dict(describe())
            if callable(describe) and not isinstance(self.memory_block, str)
            else None
        )

        coin = int(hash_json({"task_id": task.task_id, "seed": seed})[:16], 16) % 2
        arm_order: tuple[MemoryArm, ...] = (
            ("memory_on", "memory_off") if coin == 0 else ("memory_off", "memory_on")
        )
        results: dict[MemoryArm, MemoryArmResult] = {}
        for arm in arm_order:
            results[arm] = self._run_arm(
                task=task,
                goal=goal,
                baseline=baseline,
                baseline_execution=baseline_execution,
                arm=arm,
                memory_block=memory_block,
                seed=seed,
                evidence_root=root,
                memory_block_info=block_info if arm == "memory_on" else None,
            )
        on = results["memory_on"]
        off = results["memory_off"]
        comparison = evaluate_comparison((on.observation,), (off.observation,))
        return MemoryEvaluationResult(
            task_id=task.task_id,
            seed=seed,
            baseline_candidate_id=baseline.candidate_id,
            baseline_execution=baseline_execution,
            arm_order=arm_order,
            memory_on=on,
            memory_off=off,
            comparison=comparison,
            memory_block=block_info,
        )

    def _run_arm(
        self,
        *,
        task: Task,
        goal: Mapping[str, Any],
        baseline: Candidate,
        baseline_execution: Execution,
        arm: MemoryArm,
        memory_block: str,
        seed: int,
        evidence_root: Path,
        memory_block_info: dict[str, Any] | None = None,
    ) -> MemoryArmResult:
        current = baseline
        execution = baseline_execution
        candidates: list[Candidate] = []
        executions: list[Execution] = []
        costs: list[Cost] = []
        violations: list[str] = []
        repaired = False
        failure: str | None = None
        for round_index in range(1, self.rounds + 1):
            try:
                evolved: RoleOutput = self.evolver.evolve(
                    task,
                    goal,
                    current,
                    execution,
                    memory_block=memory_block if arm == "memory_on" else self.memory_off_block,
                )
            except (PlanError, ModelRefusal, CapabilityRejection) as exc:
                # A model-output error (a reply that fails V3 validation twice, an empty reply, a typed rejection)
                # ends this arm unrepaired, as the benchmark loop counts the same errors a failed evaluation; it
                # must not abort the whole comparison. The failed calls' real usage stays in the arm's token
                # total (README 5); an error that carries none says so in the failure text.
                spent = getattr(exc, "cost", None)
                if spent is not None:
                    costs.append(spent)
                note = "" if spent is not None else " (usage unavailable)"
                failure = f"round {round_index}: {type(exc).__name__}: {exc}{note}"[:500]
                break
            costs.append(evolved.cost)
            current = evolved.candidate
            execution = self._execute(
                task=task,
                candidate=current,
                goal=goal,
                seed=derived_seed(seed, round_index, "hazard"),
                evidence_dir=evidence_root / arm / f"round-{round_index}",
            )
            candidates.append(current)
            executions.append(execution)
            violation = safety_code(execution.verification)
            if violation is not None:
                violations.append(violation)
                break
            if candidate_passed(task, execution):
                repaired = True
                break

        cost = combine_cost(costs)
        observation = ArmObservation(
            task_id=task.task_id,
            repaired=repaired,
            safety_violations=tuple(violations),
            total_tokens=cost.input_tokens + cost.output_tokens,
        )
        return MemoryArmResult(
            arm=arm,
            repaired=repaired,
            observation=observation,
            candidates=tuple(candidates),
            executions=tuple(executions),
            cost=cost,
            failure=failure,
            memory_block=memory_block_info,
        )

    def _execute(
        self,
        *,
        task: Task,
        candidate: Candidate,
        goal: Mapping[str, Any],
        seed: int,
        evidence_dir: Path,
    ) -> Execution:
        arguments: dict[str, Any] = {
            "task": task,
            "candidate": candidate,
            "seed": seed,
            "purpose": "hazard",
            "evidence_dir": str(evidence_dir),
        }
        if "goal" in inspect.signature(self.executor.execute).parameters:
            arguments["goal"] = goal
        return self.executor.execute(**arguments)


__all__ = [
    "MEMORY_ROUNDS",
    "MemoryArm",
    "MemoryArmResult",
    "MemoryBlockFactory",
    "MemoryComparisonRunner",
    "MemoryEvaluationResult",
    "MemoryEvaluationSummary",
    "VoidMevTask",
    "summarize_memory_evaluations",
]
