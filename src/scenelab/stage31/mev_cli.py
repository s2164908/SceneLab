"""Persistent command-layer orchestration for paired Stage 3.1 memory evaluation."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json, loads_strict, sha256_hex
from scenelab.memory.evaluate import ArmObservation, MemoryComparison, evaluate_comparison
from scenelab.memory.records import MemoryRecordV1
from scenelab.memory.retrieve import MIN_SIMILARITY
from scenelab.stage31.core import Task
from scenelab.stage31.memory_evaluation import (
    MEMORY_ROUNDS,
    MemoryComparisonRunner,
    VoidMevTask,
)
from scenelab.stage31.memory_retrieval import (
    EMPTY_MEMORY_SCAFFOLD,
    rendered_memory_sha256,
    retrieval_block_factory,
)

LEDGER_SCHEMA: Final = "stage31-memory-ledger/v1"
RESULT_SCHEMA: Final = "stage31-memory-evaluation/v1"
SUMMARY_SCHEMA: Final = "stage31-memory-comparison/v1"
VOID_SCHEMA: Final = "stage31-memory-void/v1"

PipelineFactory = Callable[..., Any]
VerifierFactory = Callable[[], Any]


class MEVCliError(ValueError):
    """The paired comparison inputs or resume state are inconsistent."""


def _write_once_json(path: Path, value: Mapping[str, Any]) -> str:
    data = (json.dumps(dict(value), indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    digest = sha256_hex(data)
    if path.is_file():
        if path.read_bytes() != data:
            raise MEVCliError(f"{path} already exists with different bytes")
        return digest
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return digest


def _append_ledger(path: Path, record: Mapping[str, Any]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(dict(record), sort_keys=True, allow_nan=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _open_ledger(path: Path, frozen: Mapping[str, Any]) -> list[dict[str, Any]]:
    header = {
        "type": "header",
        "schema_version": LEDGER_SCHEMA,
        "frozen": json.loads(json.dumps(dict(frozen), sort_keys=True)),
    }
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (json.dumps(header, sort_keys=True, allow_nan=False) + "\n").encode()
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        return []
    rows = [
        loads_strict(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if not rows or rows[0] != header:
        raise MEVCliError(f"{path}: ledger header differs from the frozen inputs")
    return [row for row in rows[1:] if isinstance(row, dict)]


def _observation(result: Mapping[str, Any], arm: str) -> ArmObservation:
    current = result.get("arms")
    if not isinstance(current, dict) or not isinstance(current.get(arm), dict):
        raise MEVCliError(f"result has no {arm} arm")
    row = current[arm]
    return ArmObservation(
        task_id=str(result.get("task_id") or ""),
        repaired=row.get("repaired"),
        safety_violations=tuple(row.get("safety_violations") or ()),
        total_tokens=row.get("total_tokens"),
    )


def _load_result(path: Path, *, task_id: str, seed: int) -> dict[str, Any]:
    try:
        result = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise MEVCliError(f"{path}: retained result is unreadable") from exc
    if not isinstance(result, dict) or result.get("schema_version") not in {
        RESULT_SCHEMA,
        VOID_SCHEMA,
    }:
        raise MEVCliError(f"{path}: retained result has the wrong schema")
    if result.get("task_id") != task_id or result.get("seed") != seed:
        raise MEVCliError(f"{path}: retained result belongs to another task or seed")
    if result.get("schema_version") == VOID_SCHEMA:
        void = result.get("void")
        if not isinstance(void, dict) or not isinstance(void.get("reason"), str):
            raise MEVCliError(f"{path}: void result has no reason")
        return result
    on = _observation(result, "memory_on")
    off = _observation(result, "memory_off")
    expected_sha = hash_json(
        {
            "task_id": task_id,
            "seed": seed,
            "on": on.model_dump(mode="json"),
            "off": off.model_dump(mode="json"),
        }
    )
    if result.get("sha256") != expected_sha:
        raise MEVCliError(f"{path}: result observation hash differs")
    return result


def run_mev_comparison(
    *,
    tasks: Sequence[Task],
    seeds: Sequence[int],
    out: Path,
    configuration_id: str,
    budget_usd: float,
    memory_block: str | None,
    policy: Any,
    task_set_sha256: str,
    verifier_factory: VerifierFactory,
    pipeline_factory: PipelineFactory,
    memory_records: Sequence[MemoryRecordV1] = (),
    memory_sha256: str | None = None,
    retrieval_threshold: float = MIN_SIMILARITY,
    monthly_guard: Any = None,
    max_evaluations: int | None = None,
    require_complete: bool = False,
    token_counter: Callable[[str], int] | None = None,
) -> dict[str, Any]:
    """Execute or resume the paired comparison without silently changing its protocol."""
    if not tasks:
        raise MEVCliError("the memory comparison has no tasks")
    if any(task.task_kind not in {"MEV-dev", "MEV"} for task in tasks):
        raise MEVCliError("the memory comparison accepts MEV-dev or MEV tasks only")
    if not seeds or any(isinstance(seed, bool) or seed < 0 for seed in seeds):
        raise MEVCliError("memory-comparison seeds must be non-negative integers")
    if len(set(seeds)) != len(seeds):
        raise MEVCliError("memory-comparison seeds must be unique")
    static_memory = memory_block or ""
    has_static_memory = bool(static_memory.strip())
    has_retrieval_records = bool(memory_records)
    if has_static_memory == has_retrieval_records:
        raise MEVCliError(
            "the MEV comparison needs exactly one frozen memory block or memory ledger"
        )
    if not 0 <= retrieval_threshold <= 1:
        raise MEVCliError("memory retrieval threshold must be in [0, 1]")
    if budget_usd <= 0:
        raise MEVCliError("budget-usd must be positive")

    out = out.resolve()
    memory_input: str | Callable[[Task, Any], str] = (
        static_memory
        if has_static_memory
        else retrieval_block_factory(
            memory_records,
            threshold=retrieval_threshold,
            counter=token_counter,
        )
    )
    resolved_memory_sha256 = memory_sha256 or (
        sha256_hex(static_memory.encode())
        if has_static_memory
        else rendered_memory_sha256(memory_records)
    )
    frozen = {
        "configuration": configuration_id,
        "budget_usd": budget_usd,
        "seeds": list(seeds),
        "task_ids": [task.task_id for task in tasks],
        "task_set_sha256": task_set_sha256,
        "memory_sha256": resolved_memory_sha256,
        "infra_policy_sha256": policy.sha256(),
        "rounds": MEMORY_ROUNDS,
        "one_baseline_per_task": True,
        "replay": False,
        "memory_block_bound": "tokens" if token_counter is not None else "bytes",
    }
    ledger_path = out / "ledger.jsonl"
    ledger_rows = _open_ledger(ledger_path, frozen)
    recorded = {
        (row.get("task_id"), row.get("seed"))
        for row in ledger_rows
        if row.get("type") == "attempt" and row.get("status") == "completed"
    }
    expected = [(task, seed) for task in tasks for seed in seeds]
    payloads: list[dict[str, Any]] = []
    completed_now = 0
    for task, seed in expected:
        result_path = out / "tasks" / task.task_id / f"seed-{seed}" / "result.json"
        if result_path.is_file():
            result = _load_result(result_path, task_id=task.task_id, seed=seed)
            payloads.append(result)
            if (task.task_id, seed) not in recorded:
                result_digest = _write_once_json(result_path, result)
                _append_ledger(
                    ledger_path,
                    {
                        "type": "attempt",
                        "task_id": task.task_id,
                        "capability": task.capability,
                        "seed": seed,
                        "status": "completed",
                        "result": str(result_path),
                        "result_sha256": result_digest,
                        "resumed": True,
                    },
                )
            continue
        if max_evaluations is not None and completed_now >= max_evaluations:
            continue
        bundle = pipeline_factory(
            run_dir=result_path.parent / "pipeline",
            verifier=verifier_factory(),
            configuration_id=configuration_id,
            budget_usd=budget_usd,
            policy=policy,
            memory_block="",
            capture=False,
            monthly_guard=monthly_guard,
        )
        runner = MemoryComparisonRunner(
            compiler=bundle.runner.compiler,
            evolver=bundle.runner.evolver,
            executor=bundle.runner.executor,
            memory_block=memory_input,
            memory_off_block=EMPTY_MEMORY_SCAFFOLD,
        )
        try:
            result = runner.run(
                task, seed=seed, evidence_root=result_path.parent / "evidence"
            ).as_json()
        except VoidMevTask as exc:
            result = {
                "schema_version": VOID_SCHEMA,
                "task_id": task.task_id,
                "seed": seed,
                "void": {"reason": exc.reason, "baseline_evidence_dir": exc.evidence_dir},
            }
        result_digest = _write_once_json(result_path, result)
        payloads.append(result)
        completed_now += 1
        _append_ledger(
            ledger_path,
            {
                "type": "attempt",
                "task_id": task.task_id,
                "capability": task.capability,
                "seed": seed,
                "status": "completed",
                "void": result.get("schema_version") == VOID_SCHEMA,
                "result": str(result_path),
                "result_sha256": result_digest,
                "resumed": False,
            },
        )

    expected_keys = {(task.task_id, seed) for task, seed in expected}
    present_keys = {(str(result["task_id"]), int(result["seed"])) for result in payloads}
    if not present_keys <= expected_keys:
        raise MEVCliError("retained results include an unexpected task or seed")
    payloads.sort(key=lambda result: (str(result["task_id"]), int(result["seed"])))
    voids = [result for result in payloads if result.get("schema_version") == VOID_SCHEMA]
    payloads = [result for result in payloads if result.get("schema_version") != VOID_SCHEMA]
    on = tuple(_observation(result, "memory_on") for result in payloads)
    off = tuple(_observation(result, "memory_off") for result in payloads)
    comparison: MemoryComparison = evaluate_comparison(
        on,
        off,
        require_all_tasks=require_complete,
        void_task_ids=tuple(str(result["task_id"]) for result in voids),
    )
    pending = len(expected_keys - present_keys)
    summary_tasks: list[dict[str, Any]] = []
    for result in payloads:
        task_id = str(result["task_id"])
        arms = result["arms"]
        summary_tasks.append(
            {
                **result,
                "arms": {
                    "memory_on": {"task_id": task_id, **arms["memory_on"]},
                    "memory_off": {"task_id": task_id, **arms["memory_off"]},
                },
            }
        )
    payload: dict[str, Any] = {
        "schema_version": SUMMARY_SCHEMA,
        "tasks": summary_tasks,
        "comparison": comparison.model_dump(mode="json"),
        "void": [
            {"task_id": str(item["task_id"]), "seed": int(item["seed"]), **item["void"]}
            for item in voids
        ],
        "expected": len(expected_keys),
        "memory_sha256": resolved_memory_sha256,
        "pending": pending,
    }
    payload["sha256"] = hash_json(payload)
    if pending == 0:
        _write_once_json(out / "comparison.json", payload)
    return payload


__all__ = [
    "LEDGER_SCHEMA",
    "RESULT_SCHEMA",
    "SUMMARY_SCHEMA",
    "MEVCliError",
    "run_mev_comparison",
]
