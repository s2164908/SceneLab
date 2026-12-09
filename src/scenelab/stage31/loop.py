"""A resumable, end-to-end Stage 3.1 evaluation.

Compile -> plan -> at most four executions with evolution between them -> first passing candidate ->
one fresh-launch replay. Safety is cumulative across every executed hazard episode: any violation
ends the evaluation even if a later candidate would pass. Infrastructure failures use the frozen
policy, persist a typed retry event, and continue from the last completed logical step. Completed
provider replies are protected by :mod:`scenelab.stage31.model_io`, so they are never sampled again.
"""

from __future__ import annotations

import inspect
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Literal, cast

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.checkpoint import (
    EvaluationCheckpoint,
    RetryEvent,
    load_checkpoint,
    save_checkpoint,
)
from scenelab.stage31.compile import CompileResult, CompileSample, GoalCompiler
from scenelab.stage31.core import (
    MAX_EXECUTIONS,
    Candidate,
    Clock,
    CompileError,
    Evolver,
    Execution,
    Executor,
    ModelRefusal,
    PlanError,
    Planner,
    RoleOutput,
    Stage31Attention,
    Stage31BudgetExhausted,
    Stage31InfraFailure,
    Task,
    Verification,
    combine_cost,
    derived_seed,
    jsonable,
)
from scenelab.stage31.infra_policy import InfraDecision, InfraPolicy
from scenelab.stage31.model_io import CachedModelCall, ModelCacheMismatch
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.select import (
    Selection,
    candidate_passed,
    safety_code,
    select_first_passing,
)

WALL_BACKSTOP_S: Final = 45 * 60
Status = Literal["passed", "failed", "attention"]


@dataclass(frozen=True)
class EvaluationResult:
    task: Task
    seed: int
    status: Status
    outcome_code: str | None
    reason: str
    compile: CompileResult | None = None
    goal: dict | None = None
    candidates: tuple[Candidate, ...] = ()
    executions: tuple[Execution, ...] = ()
    selection: Selection | None = None
    cost: Cost = field(default_factory=Cost)
    wall_s: float = 0.0
    worker_wait_s: float = 0.0
    retries: tuple[RetryEvent, ...] = ()
    checkpoint_sha256: str | None = None

    @property
    def passed(self) -> bool:
        return self.status == "passed"

    @property
    def selected_candidate_id(self) -> str | None:
        return self.selection.candidate.candidate_id if self.selection is not None else None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _cost_json(cost: Cost) -> dict[str, object]:
    return {
        "calls": cost.calls,
        "usd": str(cost.usd),
        "turns": cost.turns,
        "input_tokens": cost.input_tokens,
        "output_tokens": cost.output_tokens,
    }


def _cost_from_json(value: dict[str, Any]) -> Cost:
    return Cost(
        calls=int(value.get("calls") or 0),
        usd=Decimal(str(value.get("usd") or "0")),
        turns=int(value.get("turns") or 0),
        input_tokens=int(value.get("input_tokens") or 0),
        output_tokens=int(value.get("output_tokens") or 0),
    )


def _candidate_json(candidate: Candidate, cost: Cost | None = None) -> dict[str, object]:
    return {
        "candidate_id": candidate.candidate_id,
        "scene": jsonable(candidate.scene),
        "parent_id": candidate.parent_id,
        "round": candidate.round,
        "role_cost": _cost_json(cost) if cost is not None else None,
    }


def _candidate_from_json(value: dict[str, Any]) -> Candidate:
    return Candidate(
        candidate_id=str(value["candidate_id"]),
        scene=cast(dict, value["scene"]),
        parent_id=cast(str | None, value.get("parent_id")),
        round=int(value.get("round") or 0),
    )


def _verification_json(verification: Verification) -> dict[str, object]:
    return jsonable(
        {
            "predicates": dict(verification.predicates),
            "compile_fidelity": verification.compile_fidelity,
            "safety_violation": verification.safety_violation,
            "control_passed": verification.control_passed,
            "metrics": dict(verification.metrics),
            "outcome_code": verification.outcome_code,
            "control_outcome_code": verification.control_outcome_code,
            "error": verification.error,
        }
    )


def _verification_from_json(value: dict[str, Any]) -> Verification:
    return Verification(
        predicates={str(k): bool(v) for k, v in cast(dict, value["predicates"]).items()},
        compile_fidelity=bool(value["compile_fidelity"]),
        safety_violation=cast(str | None, value.get("safety_violation")),
        control_passed=cast(bool | None, value.get("control_passed")),
        metrics={str(k): float(v) for k, v in cast(dict, value["metrics"]).items()},
        outcome_code=cast(str | None, value.get("outcome_code")),
        control_outcome_code=cast(str | None, value.get("control_outcome_code")),
        error=cast(str | None, value.get("error")),
    )


def _execution_json(execution: Execution) -> dict[str, object]:
    return {
        "candidate_id": execution.candidate_id,
        "seed": execution.seed,
        "purpose": execution.purpose,
        "verification": _verification_json(execution.verification),
        "worker_seconds": execution.worker_seconds,
        "worker_wait_seconds": execution.worker_wait_seconds,
        "evidence_dir": execution.evidence_dir,
        "receipt_sha256": execution.receipt_sha256,
        "perturbations": jsonable(dict(execution.perturbations)),
    }


def _execution_from_json(value: dict[str, Any]) -> Execution:
    return Execution(
        candidate_id=str(value["candidate_id"]),
        seed=int(value["seed"]),
        purpose=cast(Literal["hazard", "control", "replay", "demo"], value["purpose"]),
        verification=_verification_from_json(cast(dict, value["verification"])),
        worker_seconds=float(value["worker_seconds"]),
        worker_wait_seconds=float(value.get("worker_wait_seconds") or 0),
        evidence_dir=str(value["evidence_dir"]),
        receipt_sha256=cast(str | None, value.get("receipt_sha256")),
        perturbations=cast(dict, value.get("perturbations") or {}),
    )


def _compile_json(result: CompileResult) -> dict[str, object]:
    return {
        "goal": jsonable(result.goal),
        "samples": [
            {
                "sample": sample.sample,
                "attempts": sample.attempts,
                "valid": sample.valid,
                "reply_sha256": sample.reply_sha256,
                "goal": jsonable(sample.goal) if sample.goal is not None else None,
                "error": sample.error,
            }
            for sample in result.samples
        ],
        "cost": _cost_json(result.cost),
        "tie_points": list(result.tie_points),
    }


def _compile_from_json(value: dict[str, Any]) -> CompileResult:
    samples = tuple(
        CompileSample(
            sample=int(row["sample"]),
            attempts=int(row["attempts"]),
            valid=bool(row["valid"]),
            reply_sha256=cast(str | None, row.get("reply_sha256")),
            goal=cast(dict | None, row.get("goal")),
            error=cast(str | None, row.get("error")),
        )
        for row in cast(list[dict], value["samples"])
    )
    return CompileResult(
        goal=cast(dict, value["goal"]),
        samples=samples,
        cost=_cost_from_json(cast(dict, value["cost"])),
        tie_points=tuple(cast(list[str], value.get("tie_points") or [])),
    )


def _failure_code(exc: BaseException) -> str:
    message = str(exc)
    if isinstance(exc, CapabilityRejection):
        return "UNSUPPORTED_CAPABILITY"
    if "UNSUPPORTED_CAPABILITY" in message:
        return "UNSUPPORTED_CAPABILITY"
    if isinstance(exc, (ModelRefusal, CompileError, PlanError)) or "MODEL_REFUSAL" in message:
        return "MODEL_REFUSAL"
    if isinstance(exc, Stage31BudgetExhausted) or "BUDGET_EXHAUSTED" in message:
        return "BUDGET_EXHAUSTED"
    return "BUDGET_EXHAUSTED"


def _seeded_root(task: Task, goal: Mapping[str, Any]) -> RoleOutput:
    """The root candidate of a D-fail run: the task's frozen failing scene, bound to the compiled goal."""
    payload = (task.failing_candidate or {}).get("scene")
    if not isinstance(payload, Mapping):
        raise Stage31Attention(f"{task.task_id}: the failing candidate carries no scene")
    scene = dict(payload)
    scene["goal_sha256"] = hash_json(goal)
    candidate = Candidate(candidate_id=candidate_id(scene), scene=scene, parent_id=None, round=0)
    return RoleOutput(candidate=candidate, cost=Cost())


@dataclass
class EvaluationRunner:
    compiler: GoalCompiler
    planner: Planner
    evolver: Evolver
    executor: Executor
    policy: InfraPolicy
    model_calls: CachedModelCall | None = None
    memory_block: str = ""
    clock: Clock = time.monotonic
    wall_backstop_s: float = WALL_BACKSTOP_S
    # D-fail development runs: the root candidate is the task's seeded ``failing_candidate`` scene
    # (executed in Unity like any candidate) instead of a planner output; evolution takes it from there.
    seed_failing_candidate: bool = False

    def evaluate(
        self,
        task: Task,
        seed: int,
        *,
        evidence_root: str,
        run_id: str | None = None,
    ) -> EvaluationResult:
        root = Path(evidence_root)
        run_id = run_id or f"{task.task_id}-{seed}"
        checkpoint_path = root / "checkpoint.json"
        checkpoint = (
            load_checkpoint(checkpoint_path, run_id)
            if checkpoint_path.exists()
            else EvaluationCheckpoint(run_id=run_id)
        )
        if self.model_calls is not None:
            try:
                self.model_calls.require_checkpoint_calls(checkpoint.model_calls)
            except ModelCacheMismatch as exc:
                return EvaluationResult(
                    task=task,
                    seed=seed,
                    status="attention",
                    outcome_code=None,
                    reason=str(exc),
                    retries=tuple(checkpoint.retries),
                )

        started = self.clock()
        active_base = checkpoint.active_seconds
        active_started = started

        def active_seconds() -> float:
            return active_base + max(0.0, self.clock() - active_started)

        def persist() -> None:
            nonlocal checkpoint, active_base, active_started
            checkpoint = checkpoint.model_copy(
                update={
                    "active_seconds": active_seconds(),
                    "model_calls": (
                        self.model_calls.completed
                        if self.model_calls is not None
                        else checkpoint.model_calls
                    ),
                }
            )
            save_checkpoint(checkpoint_path, checkpoint)
            active_base = checkpoint.active_seconds
            active_started = self.clock()

        def remaining() -> float:
            worked = active_seconds() - checkpoint.worker_wait_seconds
            return self.wall_backstop_s - worked

        def result(
            status: Status,
            outcome_code: str | None,
            reason: str,
            *,
            compile_result: CompileResult | None = None,
            candidates: tuple[Candidate, ...] = (),
            executions: tuple[Execution, ...] = (),
            selection: Selection | None = None,
            cost: Cost | None = None,
        ) -> EvaluationResult:
            goal = dict(compile_result.goal) if compile_result is not None else None
            return EvaluationResult(
                task=task,
                seed=seed,
                status=status,
                outcome_code=outcome_code,
                reason=reason,
                compile=compile_result,
                goal=goal,
                candidates=candidates,
                executions=executions,
                selection=selection,
                cost=cost or Cost(),
                wall_s=max(0.0, active_seconds()),
                worker_wait_s=checkpoint.worker_wait_seconds,
                retries=tuple(checkpoint.retries),
                checkpoint_sha256=checkpoint.sha256() if checkpoint_path.exists() else None,
            )

        def restore_candidates() -> tuple[Candidate, ...]:
            return tuple(_candidate_from_json(row) for row in checkpoint.candidates)

        def restore_executions() -> tuple[Execution, ...]:
            return tuple(_execution_from_json(row) for row in checkpoint.executions)

        def costs(failed: BaseException | None = None) -> Cost:
            """The evaluation's model cost: the compile samples, the planner and every evolution.

            The initial plan is stored twice (as ``planned`` and as the round-0 candidate); it is one
            model call and is counted once. A plan or evolution whose reply was invalid twice never
            became a candidate; its calls are counted from the ``cost`` its ``PlanError`` carries
            (``failed``). Not counted, because no cost reaches this loop: the calls of a compile that
            raised, and the calls of a step an infrastructure failure interrupted.
            """
            found: list[Cost] = []
            if checkpoint.compile is not None:
                found.append(_cost_from_json(cast(dict, checkpoint.compile["cost"])))
            candidate_ids = {row.get("candidate_id") for row in checkpoint.candidates}
            planned = checkpoint.planned
            if (
                planned
                and planned.get("role_cost")
                and planned.get("candidate_id") not in candidate_ids
            ):
                found.append(_cost_from_json(cast(dict, planned["role_cost"])))
            for row in checkpoint.candidates:
                if row.get("role_cost"):
                    found.append(_cost_from_json(cast(dict, row["role_cost"])))
            unused = getattr(failed, "cost", None)
            if isinstance(unused, Cost):
                found.append(unused)
            return combine_cost(found)

        def fail(
            exc: BaseException,
            *,
            status: Status = "failed",
            outcome_code: str | None = None,
        ) -> EvaluationResult:
            compile_result = (
                _compile_from_json(checkpoint.compile) if checkpoint.compile is not None else None
            )
            selection = None
            if checkpoint.replay is not None and checkpoint.planned is not None:
                replay = _execution_from_json(checkpoint.replay)
                candidates = restore_candidates()
                hazards = [e for e in restore_executions() if e.purpose == "hazard"]
                selection = select_first_passing(task, list(candidates), hazards, replay)
            return result(
                status,
                outcome_code,
                str(exc),
                compile_result=compile_result,
                candidates=restore_candidates(),
                executions=restore_executions(),
                selection=selection,
                cost=costs(exc),
            )

        def infra_step(exc: Stage31InfraFailure, step: str) -> EvaluationResult | None:
            nonlocal checkpoint
            if self.model_calls is not None:
                checkpoint = checkpoint.model_copy(
                    update={"model_calls": self.model_calls.completed}
                )
            current = len(checkpoint.retries) + 1
            decision = self.policy.decide(exc.reason, failures_including_current=current)
            if decision is InfraDecision.RETRY:
                retry = RetryEvent(
                    step=cast(
                        Literal["compile", "plan", "execute", "evolve", "select", "replay"],
                        step,
                    ),
                    number=current,
                    reason=exc.reason,
                    detail=exc.detail[:1000],
                    at=_now(),
                )
                checkpoint = checkpoint.model_copy(update={"retries": [*checkpoint.retries, retry]})
                persist()
                return None
            return fail(
                exc,
                status="attention" if decision is InfraDecision.ATTENTION else "failed",
                outcome_code=None,
            )

        compile_result = (
            _compile_from_json(checkpoint.compile) if checkpoint.compile is not None else None
        )
        selection: Selection | None = None
        step = "compile"

        while True:
            if remaining() <= 0:
                return fail(
                    RuntimeError("45-minute wall backstop"),
                    outcome_code="BUDGET_EXHAUSTED",
                )

            try:
                if compile_result is None:
                    step = "compile"
                    compile_result = self.compiler.compile(task)
                    checkpoint = checkpoint.model_copy(
                        update={"compile": _compile_json(compile_result)}
                    )
                    persist()
                    continue

                candidates = restore_candidates()
                executions = restore_executions()
                hazards = [execution for execution in executions if execution.purpose == "hazard"]

                if not candidates:
                    step = "plan"
                    if self.seed_failing_candidate and task.failing_candidate is not None:
                        planned_output = _seeded_root(task, compile_result.goal)
                    else:
                        planned_output = self.planner.plan(
                            task, compile_result.goal, memory_block=self.memory_block
                        )
                    checkpoint = checkpoint.model_copy(
                        update={
                            "planned": _candidate_json(
                                planned_output.candidate, planned_output.cost
                            ),
                            "candidates": [
                                _candidate_json(planned_output.candidate, planned_output.cost)
                            ],
                        }
                    )
                    persist()
                    continue

                if checkpoint.planned is None:
                    raise Stage31Attention("candidate state is missing after planning")
                if len(candidates) > len(hazards):
                    step = "execute"
                    candidate = candidates[-1]
                    execution_index = len(hazards)
                    execution_arguments: dict[str, Any] = {
                        "task": task,
                        "candidate": candidate,
                        "seed": derived_seed(seed, execution_index, "hazard"),
                        "purpose": "hazard",
                        "evidence_dir": f"{evidence_root}/execution-{execution_index}",
                    }
                    if "goal" in inspect.signature(self.executor.execute).parameters:
                        execution_arguments["goal"] = compile_result.goal
                    execution = self.executor.execute(**execution_arguments)
                    checkpoint = checkpoint.model_copy(
                        update={
                            "executions": [
                                *checkpoint.executions,
                                _execution_json(execution),
                            ],
                            "worker_wait_seconds": checkpoint.worker_wait_seconds
                            + execution.worker_wait_seconds,
                        }
                    )
                    persist()
                    violation = safety_code(execution.verification)
                    if violation is not None:
                        return fail(
                            RuntimeError(f"any safety violation fails the evaluation: {violation}"),
                            outcome_code=violation,
                        )
                    continue

                if not hazards:
                    raise Stage31Attention("planned candidate was not executed")
                last_execution = hazards[-1]
                last_candidate = candidates[len(hazards) - 1]

                if checkpoint.replay is not None:
                    replay = _execution_from_json(checkpoint.replay)
                    violation = safety_code(replay.verification)
                    if violation is not None:
                        return fail(
                            RuntimeError(f"replay safety violation: {violation}"),
                            outcome_code=violation,
                        )
                    selection = select_first_passing(task, list(candidates), hazards, replay)
                    if selection is not None and selection.passed:
                        return result(
                            "passed",
                            replay.verification.outcome_code or task.expected_outcome,
                            "first candidate passed and replay kept every verdict",
                            compile_result=compile_result,
                            candidates=tuple(candidates),
                            executions=tuple(executions),
                            selection=selection,
                            cost=costs(),
                        )
                    failure = selection.failure if selection is not None else "REPLAY_FIDELITY"
                    return fail(
                        RuntimeError(failure or "replay failed"),
                        outcome_code=replay.verification.outcome_code,
                    )

                if candidate_passed(task, last_execution):
                    if remaining() <= 0:
                        return fail(
                            RuntimeError("45-minute wall backstop"),
                            outcome_code="BUDGET_EXHAUSTED",
                        )
                    step = "replay"
                    replay_arguments: dict[str, Any] = {
                        "task": task,
                        "candidate": last_candidate,
                        # DEC-69: the replay re-uses the selected execution's derived seed, so it draws
                        # the identical perturbation. It checks reproducibility under a fresh launch;
                        # a different draw would conflate perturbation spread with launch nondeterminism.
                        "seed": last_execution.seed,
                        "purpose": "replay",
                        "evidence_dir": f"{evidence_root}/replay",
                    }
                    if "goal" in inspect.signature(self.executor.execute).parameters:
                        replay_arguments["goal"] = compile_result.goal
                    replay = self.executor.execute(**replay_arguments)
                    checkpoint = checkpoint.model_copy(
                        update={
                            "replay": _execution_json(replay),
                            "executions": [
                                *checkpoint.executions,
                                _execution_json(replay),
                            ],
                            "worker_wait_seconds": checkpoint.worker_wait_seconds
                            + replay.worker_wait_seconds,
                        }
                    )
                    persist()
                    continue

                if len(hazards) >= MAX_EXECUTIONS:
                    return fail(
                        RuntimeError(f"no candidate passed within K={MAX_EXECUTIONS} executions"),
                        outcome_code="BUDGET_EXHAUSTED",
                    )
                if remaining() <= 0:
                    return fail(
                        RuntimeError("45-minute wall backstop"),
                        outcome_code="BUDGET_EXHAUSTED",
                    )
                step = "evolve"
                evolved = self.evolver.evolve(
                    task,
                    compile_result.goal,
                    last_candidate,
                    last_execution,
                    memory_block=self.memory_block,
                )
                checkpoint = checkpoint.model_copy(
                    update={
                        "candidates": [
                            *checkpoint.candidates,
                            _candidate_json(evolved.candidate, evolved.cost),
                        ]
                    }
                )
                persist()
            except Stage31InfraFailure as exc:
                blocked = infra_step(exc, step)
                if blocked is not None:
                    return blocked
            except CapabilityRejection as exc:
                return fail(exc, outcome_code="UNSUPPORTED_CAPABILITY")
            except (ModelRefusal, CompileError, PlanError, Stage31BudgetExhausted) as exc:
                return fail(exc, outcome_code=_failure_code(exc))
            except Stage31Attention as exc:
                return fail(exc, status="attention")
            except Exception as exc:
                if "UNSUPPORTED_CAPABILITY" in str(exc):
                    return fail(exc, outcome_code="UNSUPPORTED_CAPABILITY")
                return fail(
                    Stage31Attention(f"harness_defect: {type(exc).__name__}: {str(exc)[:1000]}"),
                    status="attention",
                )


__all__ = ["WALL_BACKSTOP_S", "EvaluationResult", "EvaluationRunner", "Status"]
