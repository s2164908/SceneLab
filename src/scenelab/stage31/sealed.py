"""Blind validation and hashing for rehearsal and official task variants."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Literal, cast

from scenelab.contracts.common import hash_json
from scenelab.stage31.task_sets import TaskSet, load_task_set

SealedSet = Literal["R1", "R2", "O1", "O2"]
SEALED_SETS: tuple[SealedSet, ...] = ("R1", "R2", "O1", "O2")


class SealedTaskError(ValueError):
    """A sealed set is malformed, incomplete, or not sealed."""


def task_set_hashes(task_set: TaskSet) -> dict[str, str]:
    """Return only hashes; prompts and verifier truth never leave this function."""
    return {
        "set_sha256": task_set.sha256(),
        "task_sha256": hash_json(
            {
                task.task_id: {
                    "prompt_sha256": task.truth.prompt_sha256,
                    "truth_sha256": task.truth_sha256,
                }
                for task in task_set.tasks
            }
        ),
    }


def validate_sealed_set(path: Path, *, set_name: SealedSet) -> TaskSet:
    try:
        task_set = load_task_set(path, validate_truth=True)
    except (OSError, ValueError) as exc:
        raise SealedTaskError("sealed set does not satisfy the task schema") from exc
    if task_set.set_id != set_name or not task_set.sealed:
        raise SealedTaskError("set id or sealed flag differs")
    if any(task.task_kind != set_name or not task.truth.sealed for task in task_set.tasks):
        raise SealedTaskError("one or more tasks are not sealed variants")
    if len(task_set.tasks) != 9:
        raise SealedTaskError("a sealed set needs one task per capability")
    if len({task.capability for task in task_set.tasks}) != 9:
        raise SealedTaskError("a sealed set needs all nine capabilities")
    return task_set


def validate_sealed_directory(
    directory: Path,
    *,
    sets: Iterable[SealedSet] = ("R1", "R2", "O1", "O2"),
) -> dict[str, dict[str, str]]:
    """Validate each sealed set plus its spare and return a prompt-free hash index."""
    out: dict[str, dict[str, str]] = {}
    for set_name in sets:
        for suffix in ("json", "spare.json"):
            path = directory / f"{set_name}.{suffix}"
            task_set = validate_sealed_set(path, set_name=set_name)
            out[f"{set_name}.{suffix}"] = task_set_hashes(task_set)
    return out


def check_sealed_readiness(directory: Path) -> dict[str, object]:
    """Prove every sealed task can produce a compile-faithful reference.

    The result deliberately contains only filenames, IDs, counts and hashes. It never returns a
    prompt, verifier truth record, goal, or scene built from sealed data.
    """
    from scenelab.stage31.reference_factory import build_reference

    index = validate_sealed_directory(directory)
    failures: list[dict[str, str]] = []
    counts: dict[str, int] = {}
    total = 0
    for filename in sorted(index):
        task_set = validate_sealed_set(
            directory / filename,
            set_name=cast(SealedSet, filename.split(".", 1)[0]),
        )
        counts[filename] = len(task_set.tasks)
        for task in task_set.tasks:
            total += 1
            try:
                build_reference(task.to_task())
            except (OSError, ValueError, RuntimeError) as exc:
                failures.append(
                    {
                        "file": filename,
                        "task_id": task.task_id,
                        "error": type(exc).__name__,
                    }
                )
    return {
        "schema_version": "stage31-sealed-readiness/v1",
        "passed": not failures,
        "files": len(index),
        "tasks": total,
        "counts_by_file": counts,
        "index_sha256": hash_json(index),
        "failures": failures,
    }


__all__ = [
    "SEALED_SETS",
    "SealedSet",
    "SealedTaskError",
    "check_sealed_readiness",
    "task_set_hashes",
    "validate_sealed_directory",
    "validate_sealed_set",
]
