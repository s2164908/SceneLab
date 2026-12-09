"""Immutable, canonical Stage 3.1 run and gate records.

Run records contain hashes and structured evidence; they contain no raw model text and no memory
block text.  Files are written once.  Rewriting a path is allowed only when the canonical bytes are
identical, so a completed record cannot silently change.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictBool, StrictInt
from scenelab.stage31.checkpoint import RetryEvent


class CostRecord(ContractModel):
    calls: StrictInt = 0
    usd: Annotated[str, StringConstraints(pattern=r"^\d+(\.\d+)?$")] = "0"
    turns: StrictInt = 0
    input_tokens: StrictInt = 0
    output_tokens: StrictInt = 0


class CompileRecord(ContractModel):
    goal_sha256: str
    samples: list[dict[str, Any]]
    tie_points: list[str]
    cost: CostRecord


class CandidateRecord(ContractModel):
    candidate_id: str
    parent_id: str | None
    round: StrictInt
    scene_sha256: str


class VerificationRecord(ContractModel):
    predicates: dict[str, StrictBool]
    compile_fidelity: StrictBool
    safety_violation: str | None
    control_passed: StrictBool | None
    metrics: dict[str, FiniteFloat]
    outcome_code: str | None
    control_outcome_code: str | None
    error: str | None


class ExecutionRecord(ContractModel):
    candidate_id: str
    seed: StrictInt
    purpose: Literal["hazard", "control", "replay", "demo"]
    verification: VerificationRecord
    worker_seconds: FiniteFloat
    worker_wait_seconds: FiniteFloat = 0.0
    evidence_dir: str
    receipt_sha256: str | None
    perturbations: dict[str, Any]


class SelectionRecord(ContractModel):
    candidate_id: str
    execution_index: StrictInt
    replay_index: StrictInt
    # DEC-69: the replay and the selected execution share one perturbation draw (one derived seed).
    replay_shares_selection_draw: StrictBool = True
    passed: StrictBool
    failure: str | None


class RunRecord(ContractModel):
    schema_version: Literal["stage31-run/v1"] = "stage31-run/v1"
    run_id: str
    matrix: Literal[
        "calibration",
        "reference",
        "rehearsal",
        "official",
        "memory-eval",
        "demo",
        "development",
        "site",
    ]
    task_id: str
    capability: StrictInt
    task_kind: str
    seed: StrictInt
    model_configuration: str
    memory_enabled: StrictBool
    memory_sha256: str | None
    status: Literal["passed", "failed", "attention"]
    outcome_code: str | None
    reason: str
    goal_sha256: str | None
    compile: CompileRecord | None
    candidates: list[CandidateRecord]
    executions: list[ExecutionRecord]
    selection: SelectionRecord | None
    cost: CostRecord
    wall_s: FiniteFloat
    worker_wait_s: FiniteFloat = 0.0
    retries: list[RetryEvent] = Field(default_factory=list)
    checkpoint_sha256: str | None = None
    code_sha256: str | None
    template_sha256: str | None


class GateCheck(ContractModel):
    check_id: str
    passed: StrictBool
    detail: dict[str, Any] = Field(default_factory=dict)


class GateRecord(ContractModel):
    schema_version: Literal["stage31-gate/v1"] = "stage31-gate/v1"
    gate_id: str
    matrix_order_sha256: str
    official_runs: StrictInt
    official_passes: StrictInt
    checks: list[GateCheck]
    complete: StrictBool
    signed: StrictBool = False
    deviations: list[dict[str, Any]] = Field(default_factory=list)
    lock_sha256: str | None = None


def _cost(result: Any) -> CostRecord:
    return CostRecord(
        calls=result.calls,
        usd=str(result.usd),
        turns=result.turns,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
    )


def run_record(
    result: Any,
    *,
    run_id: str,
    matrix: str,
    model_configuration: str,
    memory_enabled: bool,
    memory_sha256: str | None = None,
    code_sha256: str | None = None,
    template_sha256: str | None = None,
) -> RunRecord:
    """Build a Stage 3.1 run record from one evaluation result."""
    compile_record: CompileRecord | None = None
    goal_sha256: str | None = None
    if result.compile is not None:
        goal_sha256 = result.compile.as_json()["goal_sha256"]
        compile_record = CompileRecord(
            goal_sha256=goal_sha256,
            samples=[sample.as_json() for sample in result.compile.samples],
            tie_points=list(result.compile.tie_points),
            cost=_cost(result.compile.cost),
        )
    candidates = [
        CandidateRecord(
            candidate_id=candidate.candidate_id,
            parent_id=candidate.parent_id,
            round=candidate.round,
            scene_sha256=candidate.scene_sha256,
        )
        for candidate in result.candidates
    ]
    executions = [
        ExecutionRecord(
            candidate_id=execution.candidate_id,
            seed=execution.seed,
            purpose=execution.purpose,
            verification=VerificationRecord(
                predicates=dict(execution.verification.predicates),
                compile_fidelity=execution.verification.compile_fidelity,
                safety_violation=execution.verification.safety_violation,
                control_passed=execution.verification.control_passed,
                metrics=dict(execution.verification.metrics),
                outcome_code=execution.verification.outcome_code,
                control_outcome_code=execution.verification.control_outcome_code,
                error=execution.verification.error,
            ),
            worker_seconds=execution.worker_seconds,
            worker_wait_seconds=execution.worker_wait_seconds,
            evidence_dir=execution.evidence_dir,
            receipt_sha256=execution.receipt_sha256,
            perturbations=dict(execution.perturbations),
        )
        for execution in result.executions
    ]
    selection: SelectionRecord | None = None
    if result.selection is not None:
        ids = [execution.candidate_id for execution in result.executions]
        execution_index = ids.index(result.selection.execution.candidate_id)
        replay_index = next(
            index
            for index, execution in enumerate(result.executions)
            if execution.purpose == "replay"
            and execution.candidate_id == result.selection.candidate.candidate_id
        )
        selection = SelectionRecord(
            candidate_id=result.selection.candidate.candidate_id,
            execution_index=execution_index,
            replay_index=replay_index,
            replay_shares_selection_draw=(
                result.executions[replay_index].seed == result.executions[execution_index].seed
            ),
            passed=result.selection.passed,
            failure=result.selection.failure,
        )
    return RunRecord(
        run_id=run_id,
        matrix=matrix,
        task_id=result.task.task_id,
        capability=result.task.capability,
        task_kind=result.task.task_kind,
        seed=result.seed,
        model_configuration=model_configuration,
        memory_enabled=memory_enabled,
        memory_sha256=memory_sha256,
        status=result.status,
        outcome_code=result.outcome_code,
        reason=result.reason,
        goal_sha256=goal_sha256,
        compile=compile_record,
        candidates=candidates,
        executions=executions,
        selection=selection,
        cost=_cost(result.cost),
        wall_s=result.wall_s,
        worker_wait_s=getattr(result, "worker_wait_s", 0.0),
        retries=list(getattr(result, "retries", ())),
        checkpoint_sha256=getattr(result, "checkpoint_sha256", None),
        code_sha256=code_sha256,
        template_sha256=template_sha256,
    )


def gate_record(
    *,
    gate_id: str,
    matrix_order_sha256: str,
    official_runs: int,
    official_passes: int,
    checks: Sequence[GateCheck],
    complete: bool,
    deviations: Sequence[Mapping[str, Any]] = (),
    lock_sha256: str | None = None,
) -> GateRecord:
    return GateRecord(
        gate_id=gate_id,
        matrix_order_sha256=matrix_order_sha256,
        official_runs=official_runs,
        official_passes=official_passes,
        checks=list(checks),
        complete=complete,
        deviations=[dict(item) for item in deviations],
        lock_sha256=lock_sha256,
    )


def write_once(path: Path, model: ContractModel) -> str:
    """Write one immutable canonical model, fsync it and return its SHA-256."""
    data = model.canonical_json() + b"\n"
    digest = model.sha256()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        current = path.read_bytes()
        if current in (data, model.canonical_json()):
            return digest
        raise FileExistsError(f"{path}: record exists with different bytes")
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp_name, path)
        except FileExistsError:
            if path.read_bytes() not in (data, model.canonical_json()):
                raise
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return digest


__all__ = [
    "CandidateRecord",
    "CompileRecord",
    "CostRecord",
    "ExecutionRecord",
    "GateCheck",
    "GateRecord",
    "RunRecord",
    "SelectionRecord",
    "VerificationRecord",
    "gate_record",
    "run_record",
    "write_once",
]
