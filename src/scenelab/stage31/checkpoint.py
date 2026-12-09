"""Resumable checkpoint for one Stage 3.1 evaluation.

The checkpoint is mutable during an evaluation (unlike the final run record), but every replacement
is atomic and fsynced.  It records completed logical steps and the exact number of completed model
calls so the append-only model cache can prove that a resumed evaluation is continuing the same
request sequence.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictInt, loads_strict

Step = Literal["compile", "plan", "execute", "evolve", "select", "replay"]


class RetryEvent(ContractModel):
    step: Step
    number: Annotated[StrictInt, Field(ge=1, le=2)]
    reason: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    detail: Annotated[str, StringConstraints(max_length=1000)] = ""
    at: Annotated[str, StringConstraints(min_length=1, max_length=64)]


class EvaluationCheckpoint(ContractModel):
    schema_version: Literal["stage31-checkpoint/v1"] = "stage31-checkpoint/v1"
    run_id: str
    active_seconds: FiniteFloat = 0.0
    worker_wait_seconds: FiniteFloat = 0.0
    model_calls: StrictInt = 0
    compile: dict[str, Any] | None = None
    planned: dict[str, Any] | None = None
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    executions: list[dict[str, Any]] = Field(default_factory=list)
    replay: dict[str, Any] | None = None
    retries: list[RetryEvent] = Field(default_factory=list)
    final_reason: str | None = None

    @model_validator(mode="after")
    def _non_negative(self) -> EvaluationCheckpoint:
        if self.active_seconds < 0 or self.worker_wait_seconds < 0 or self.model_calls < 0:
            raise ValueError("checkpoint counters cannot be negative")
        return self


class CheckpointMismatch(ValueError):
    """A checkpoint belongs to a different run."""


def load_checkpoint(path: Path, run_id: str) -> EvaluationCheckpoint:
    checkpoint = EvaluationCheckpoint.model_validate(loads_strict(path.read_bytes()))
    if checkpoint.run_id != run_id:
        raise CheckpointMismatch(f"{path}: checkpoint run {checkpoint.run_id!r} is not {run_id!r}")
    return checkpoint


def save_checkpoint(path: Path, checkpoint: EvaluationCheckpoint) -> None:
    """Atomically and durably replace the resumable checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = checkpoint.canonical_json() + b"\n"
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        temp.unlink(missing_ok=True)


__all__ = [
    "CheckpointMismatch",
    "EvaluationCheckpoint",
    "RetryEvent",
    "Step",
    "load_checkpoint",
    "save_checkpoint",
]
