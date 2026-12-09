"""Resumable Stage 3.1 matrix runner.

The official and rehearsal matrices hold one deterministic interleaved order.  The runner holds the
worker lock for the whole matrix, writes an outcome-free resumable ledger, and writes each run record
once.  Functional outcomes complete a cell; infrastructure failures leave it open under the frozen
retry policy.
"""

from __future__ import annotations

import json
import os
from collections import deque
from collections.abc import Callable, Mapping
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.contracts.v2.campaign import LOCK_HELD_ENV
from scenelab.ops.worker_lock import fair_worker_lock, held_worker_lock
from scenelab.stage31.core import Task
from scenelab.stage31.execute import InfraExecutionError
from scenelab.stage31.infra_policy import InfraDecision, InfraPolicy
from scenelab.stage31.loop import EvaluationResult, EvaluationRunner
from scenelab.stage31.matrix import Matrix, MatrixCell
from scenelab.stage31.records import run_record, write_once

LEDGER_SCHEMA: Final = "stage31-ledger/v1"
WINDOW: Final = 2
EXIT_ATTENTION: Final = 3


class Attention(RuntimeError):
    """Stop the matrix and wait for the operator."""


class LedgerMismatch(ValueError):
    """The resumed ledger was opened under different frozen inputs."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Stage31Ledger:
    path: Path
    header: dict[str, Any]
    records: list[dict[str, Any]]

    @classmethod
    def open(cls, path: Path, frozen: Mapping[str, Any]) -> Stage31Ledger:
        header = {
            "type": "header",
            "schema_version": LEDGER_SCHEMA,
            "created_at": _now(),
            "frozen": json.loads(json.dumps(dict(frozen), sort_keys=True)),
        }
        if path.is_file():
            lines = [
                loads_strict(line)
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            if not lines or lines[0].get("type") != "header":
                raise LedgerMismatch(f"{path}: first record is not a header")
            existing = lines[0].get("frozen")
            if existing != header["frozen"]:
                raise LedgerMismatch(
                    f"{path}: ledger inputs differ; a change after freeze is a typed deviation"
                )
            return cls(path=path, header=lines[0], records=lines[1:])
        path.parent.mkdir(parents=True, exist_ok=True)
        ledger = cls(path=path, header=header, records=[])
        ledger.append(header)
        ledger.records.clear()  # the header is not an attempt
        return ledger

    def append(self, record: Mapping[str, Any]) -> dict[str, Any]:
        row = {"at": _now(), **dict(record)}
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        if row.get("type") != "header":
            self.records.append(row)
        return row

    def completed(self, cell: MatrixCell) -> bool:
        return any(
            row.get("type") == "attempt"
            and row.get("cell") == cell.key
            and row.get("status") in ("passed", "failed")
            for row in self.records
        )

    def failures(self, cell: MatrixCell) -> int:
        return sum(
            1
            for row in self.records
            if row.get("type") == "attempt"
            and row.get("cell") == cell.key
            and row.get("status") == "infra_failed"
        )

    def attempts(self, cell: MatrixCell) -> list[dict[str, Any]]:
        return [
            row
            for row in self.records
            if row.get("type") == "attempt" and row.get("cell") == cell.key
        ]


Evaluator = Callable[[Task, int, str], EvaluationResult]
TaskResolver = Callable[[MatrixCell], Task]
LockFactory = Callable[[str, str], AbstractContextManager[Any]]


@contextmanager
def _default_lock(lane: str, purpose: str) -> Any:
    # A wrapper that already holds the worker lock says so in LOCK_HELD_ENV; queueing for it again would wait forever.
    take = held_worker_lock if os.environ.get(LOCK_HELD_ENV) else fair_worker_lock
    with take(lane, purpose) as hold:
        yield hold


@dataclass(frozen=True)
class BenchmarkSummary:
    matrix: str
    total: int
    completed: int
    passed: int
    failed: int
    pending: int
    order_sha256: str
    attention: bool = False

    def as_json(self) -> dict[str, Any]:
        return {
            "schema_version": "stage31-benchmark-summary/v1",
            "matrix": self.matrix,
            "total": self.total,
            "completed": self.completed,
            "passed": self.passed,
            "failed": self.failed,
            "pending": self.pending,
            "order_sha256": self.order_sha256,
            "attention": self.attention,
        }


@dataclass
class BenchmarkRunner:
    matrix: Matrix
    resolver: TaskResolver
    evaluator: Evaluator
    model_configuration: str
    ledger_path: Path
    runs_dir: Path
    model_lock_sha256: str | None = None
    task_set_sha256: str | None = None
    prompt_hashes: dict[str, str] | None = None
    memory_enabled: bool = False
    memory_sha256: str | None = None
    code_sha256: str | None = None
    template_sha256: str | None = None
    policy: InfraPolicy | None = None
    lock_factory: LockFactory = _default_lock
    lane: str = "stage31"

    def _header(self) -> dict[str, Any]:
        return {
            "matrix": self.matrix.name,
            "matrix_order_sha256": self.matrix.order_sha256,
            "model_configuration": self.model_configuration,
            "model_lock_sha256": self.model_lock_sha256,
            "task_set_sha256": self.task_set_sha256,
            "prompt_hashes": dict(sorted((self.prompt_hashes or {}).items())),
            "memory_enabled": self.memory_enabled,
            "memory_sha256": self.memory_sha256,
            "code_sha256": self.code_sha256,
            "template_sha256": self.template_sha256,
            "infra_policy_sha256": (self.policy or InfraPolicy.load()).sha256(),
            "prompt_sha256": hash_json(dict(sorted((self.prompt_hashes or {}).items()))),
        }

    def run(self, *, max_evaluations: int | None = None) -> BenchmarkSummary:
        """Run the matrix with a rolling window of two evaluations.

        A free slot is refilled as soon as an evaluation finishes, so the model phase of the next cell
        overlaps the Unity jobs of the other (the Unity jobs themselves are serialised by the
        executor).  Results are *committed* to the ledger strictly in submission order, so the ledger
        keeps the frozen interleaved order whatever the finishing order.
        """
        if max_evaluations is not None and max_evaluations < 0:
            raise ValueError("max_evaluations must be non-negative")
        ledger = Stage31Ledger.open(self.ledger_path, self._header())
        completed_now = 0
        attention = False
        old_holder = os.environ.get(LOCK_HELD_ENV)
        with self.lock_factory(self.lane, f"{self.matrix.name}-matrix"):
            os.environ[LOCK_HELD_ENV] = f"stage31:{os.getpid()}"
            try:
                pending = deque(cell for cell in self.matrix.order if not ledger.completed(cell))
                policy = self.policy or InfraPolicy.load()
                # (future, cell, task, attempt, run_id, run_dir, started), oldest first
                inflight: deque[
                    tuple[Future[EvaluationResult], MatrixCell, Task, int, str, Path, str]
                ] = deque()
                with ThreadPoolExecutor(
                    max_workers=WINDOW, thread_name_prefix="stage31-eval"
                ) as pool:

                    def running() -> int:
                        return sum(1 for item in inflight if not item[0].done())

                    def may_submit() -> bool:
                        if not pending or running() >= WINDOW:
                            return False
                        if max_evaluations is None:
                            return True
                        return completed_now + len(inflight) < max_evaluations

                    def submit() -> None:
                        cell = pending.popleft()
                        task = self.resolver(cell)
                        if task.capability != cell.capability or task.task_kind != cell.task:
                            raise Attention(f"task resolver returned {task.task_id} for {cell.key}")
                        attempt = (
                            len(ledger.attempts(cell))
                            + 1
                            + sum(1 for item in inflight if item[1] == cell)
                        )
                        run_id = self._run_id(cell, attempt)
                        run_dir = self.runs_dir / run_id
                        future = pool.submit(
                            self.evaluator, task, cell.seed, str(run_dir / "evidence")
                        )
                        inflight.append((future, cell, task, attempt, run_id, run_dir, _now()))

                    def settle(
                        future: Future[EvaluationResult],
                        cell: MatrixCell,
                        attempt: int,
                        run_id: str,
                        run_dir: Path,
                        started: str,
                    ) -> bool:
                        """Commit one finished evaluation; True when it counts as completed."""
                        nonlocal attention
                        failure = future.exception()
                        if failure is not None:
                            if not isinstance(failure, InfraExecutionError):
                                ledger.append(
                                    {
                                        "type": "attention",
                                        "cell": cell.key,
                                        "reason": type(failure).__name__,
                                        "detail": str(failure)[:1000],
                                    }
                                )
                                raise Attention(
                                    f"{cell.key}: {type(failure).__name__}: {failure}"
                                ) from failure
                            failures = ledger.failures(cell) + 1
                            decision = policy.decide(
                                failure.reason, failures_including_current=failures
                            )
                            ledger.append(
                                {
                                    "type": "attempt",
                                    "cell": cell.key,
                                    "capability": cell.capability,
                                    "task": cell.task,
                                    "seed": cell.seed,
                                    "attempt": attempt,
                                    "status": "infra_failed",
                                    "reason": failure.reason,
                                    "detail": failure.detail,
                                    "started_at": started,
                                    "ended_at": _now(),
                                }
                            )
                            if decision is InfraDecision.RETRY:
                                pending.appendleft(cell)
                                return False
                            ledger.append(
                                {
                                    "type": "attention",
                                    "cell": cell.key,
                                    "reason": failure.reason,
                                    "detail": "third infrastructure failure or harness defect",
                                }
                            )
                            attention = True
                            raise Attention(str(failure)) from failure
                        result = future.result()
                        record = run_record(
                            result,
                            run_id=run_id,
                            matrix=self.matrix.name,
                            model_configuration=self.model_configuration,
                            memory_enabled=self.memory_enabled,
                            memory_sha256=self.memory_sha256,
                            code_sha256=self.code_sha256,
                            template_sha256=self.template_sha256,
                        )
                        record_path = run_dir / "record.json"
                        record_sha256 = write_once(record_path, record)
                        ledger.append(
                            {
                                "type": "attempt",
                                "cell": cell.key,
                                "capability": cell.capability,
                                "task": cell.task,
                                "seed": cell.seed,
                                "attempt": attempt,
                                "status": result.status,
                                "outcome_code": result.outcome_code,
                                "reason": result.reason,
                                "started_at": started,
                                "ended_at": _now(),
                                "run_record": str(record_path),
                                "run_record_sha256": record_sha256,
                            }
                        )
                        if result.status == "attention":
                            ledger.append(
                                {
                                    "type": "attention",
                                    "cell": cell.key,
                                    "reason": result.reason,
                                    "detail": "the evaluation requires operator attention",
                                }
                            )
                            attention = True
                            raise Attention(result.reason)
                        return True

                    while pending or inflight:
                        while may_submit():
                            submit()
                        if not inflight:
                            break
                        if not inflight[0][0].done():
                            wait(
                                [item[0] for item in inflight if not item[0].done()],
                                return_when=FIRST_COMPLETED,
                            )
                        # commit in submission order, never past an unfinished head
                        while inflight and inflight[0][0].done():
                            future, cell, _task, attempt, run_id, run_dir, started = (
                                inflight.popleft()
                            )
                            if settle(future, cell, attempt, run_id, run_dir, started):
                                completed_now += 1
            finally:
                if old_holder is None:
                    os.environ.pop(LOCK_HELD_ENV, None)
                else:
                    os.environ[LOCK_HELD_ENV] = old_holder
        return self.summary(ledger, attention=attention)

    def _run_id(self, cell: MatrixCell, attempt: int) -> str:
        from scenelab.contracts.common import hash_json

        digest = hash_json(
            {
                "matrix": self.matrix.order_sha256,
                "cell": cell.key,
                "attempt": attempt,
                "configuration": self.model_configuration,
                "memory": self.memory_sha256,
            }
        )
        return f"s31-{digest[:20]}"

    def summary(
        self, ledger: Stage31Ledger | None = None, *, attention: bool = False
    ) -> BenchmarkSummary:
        ledger = ledger or Stage31Ledger.open(self.ledger_path, self._header())
        completed = {
            row["cell"]: row
            for row in ledger.records
            if row.get("type") == "attempt" and row.get("status") in ("passed", "failed")
        }
        relevant = {cell.key for cell in self.matrix.cells}
        done = [row for key, row in completed.items() if key in relevant]
        passed = sum(row["status"] == "passed" for row in done)
        failed = sum(row["status"] == "failed" for row in done)
        return BenchmarkSummary(
            matrix=self.matrix.name,
            total=len(self.matrix.cells),
            completed=len(done),
            passed=passed,
            failed=failed,
            pending=len(self.matrix.cells) - len(done),
            order_sha256=self.matrix.order_sha256,
            attention=attention,
        )


def matrix_runner_for(
    *,
    matrix: Matrix,
    resolver: TaskResolver,
    evaluation: EvaluationRunner,
    model_configuration: str,
    ledger_path: Path,
    runs_dir: Path,
    model_lock_sha256: str | None = None,
    task_set_sha256: str | None = None,
    prompt_hashes: dict[str, str] | None = None,
    memory_enabled: bool = False,
    memory_sha256: str | None = None,
    code_sha256: str | None = None,
    template_sha256: str | None = None,
    lock_factory: LockFactory = _default_lock,
) -> BenchmarkRunner:
    def evaluator(task: Task, seed: int, evidence_root: str) -> EvaluationResult:
        return evaluation.evaluate(task, seed, evidence_root=evidence_root)

    return BenchmarkRunner(
        matrix=matrix,
        resolver=resolver,
        evaluator=evaluator,
        model_configuration=model_configuration,
        model_lock_sha256=model_lock_sha256,
        task_set_sha256=task_set_sha256,
        prompt_hashes=prompt_hashes,
        ledger_path=ledger_path,
        runs_dir=runs_dir,
        memory_enabled=memory_enabled,
        memory_sha256=memory_sha256,
        code_sha256=code_sha256,
        template_sha256=template_sha256,
        lock_factory=lock_factory,
    )


__all__ = [
    "EXIT_ATTENTION",
    "LEDGER_SCHEMA",
    "Attention",
    "BenchmarkRunner",
    "BenchmarkSummary",
    "LedgerMismatch",
    "Stage31Ledger",
    "matrix_runner_for",
]
