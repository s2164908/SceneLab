"""Load and resolve the frozen Stage 3.1 task sets.

Task sets are JSON documents.  Public development and evaluation tasks can be committed; the
rehearsal and official sets live outside git and are supplied by path.  The resolver checks that
the official and rehearsal matrices have exactly one task for every capability/kind pair before
any evaluation starts.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, Final, Literal

from pydantic import Field, StringConstraints, ValidationError, model_validator

from scenelab.contracts.common import ContractModel, ShortId, hash_json, loads_strict, sha256_hex
from scenelab.contracts.v3.truth import SEALED_TRUTH_SETS, TaskTruthV3
from scenelab.stage31.core import OUTCOME_CODES, SAFETY_PREFIX, Task, document_sha256
from scenelab.stage31.matrix import CAPABILITIES, Matrix, MatrixCell

TASK_SET_SCHEMA: Final[Literal["scenelab.stage31-tasks/v1"]] = "scenelab.stage31-tasks/v1"
TaskSetName = Literal[
    "C",
    "D",
    "D-fail",
    "MEV-dev",
    "MEV",
    "R1",
    "R2",
    "O1",
    "O2",
    "W1",
    "W2",
    "W3",
    "W4",
    "W5",
    "W6",
    "W7",
    "W8",
    "W9",
    "W10",
    "WD",
]
# The ISARC 2027 site sets hold several task kinds (the set id is not a task kind): the counted set one
# task per capability and kind, the development set one WD task per capability.
SITE_SET_KINDS: Final[dict[str, tuple[str, ...]]] = {
    "isarc27-site": ("W1", "W2", "W3"),
    "isarc27-site-dev": ("WD",),
    "isarc27-site-wp17-v2": ("W4", "W5", "W6", "W7", "W8", "W9", "W10"),
}
# Site sets that are sealed (their prompts and truth stay outside git); every other site set is public.
SEALED_SITE_SETS: Final = frozenset({"isarc27-site-wp17-v2"})
SITE_CAPABILITIES_IN_SET: Final = (2, 5, 8)


class TaskSpec(ContractModel):
    task_id: ShortId
    capability: Annotated[int, Field(strict=True, ge=1, le=9)]
    task_kind: TaskSetName
    prompt: Annotated[str, StringConstraints(min_length=1, max_length=20_000)]
    truth: TaskTruthV3
    failing_candidate: dict[str, Any] | None = None
    source: Annotated[str, StringConstraints(max_length=300)] | None = None

    @model_validator(mode="after")
    def _consistent(self) -> TaskSpec:
        for value in (self.expected_outcome, self.control_outcome):
            if value is None:
                continue
            if value not in OUTCOME_CODES and not value.startswith(SAFETY_PREFIX):
                raise ValueError(f"unknown outcome code {value!r}")
        if self.truth.task_id != self.task_id:
            raise ValueError("task_id differs from TaskTruthV3")
        if self.truth.capability != self.capability:
            raise ValueError("capability differs from TaskTruthV3")
        if self.truth.set_id != self.task_kind:
            raise ValueError("task_kind differs from TaskTruthV3.set_id")
        if self.truth.prompt_sha256 != sha256_hex(self.prompt.encode("utf-8")):
            raise ValueError("TaskTruthV3.prompt_sha256 does not hash this prompt")
        if self.task_kind in {"D-fail", "MEV-dev", "MEV"} and self.failing_candidate is None:
            raise ValueError(f"a {self.task_kind} task carries its frozen failing candidate")
        if self.task_kind in {"D-fail", "MEV-dev", "MEV"}:
            self._validate_failing_candidate()
        return self

    def _validate_failing_candidate(self) -> None:
        from scenelab.contracts.v3.validate import validate_root

        candidate = self.failing_candidate
        if candidate is None:
            raise ValueError("failing candidate is missing")
        if candidate.get("schema_version") != "stage31-seeded-candidate/v1":
            raise ValueError("failing candidate has the wrong schema version")
        if candidate.get("status") != "seeded_public_failure":
            raise ValueError("failing candidate does not declare a seeded public failure")
        if candidate.get("capability") != self.capability:
            raise ValueError("failing candidate capability differs from the task")
        if not isinstance(candidate.get("variant"), int) or isinstance(
            candidate.get("variant"), bool
        ):
            raise ValueError("failing candidate variant must be an integer")
        if not isinstance(candidate.get("seed"), int) or isinstance(candidate.get("seed"), bool):
            raise ValueError("failing candidate seed must be an integer")
        defect = candidate.get("defect")
        if not isinstance(defect, str) or not defect:
            raise ValueError("failing candidate defect must be a non-empty string")
        scene = candidate.get("scene")
        if not isinstance(scene, Mapping):
            raise ValueError("failing candidate has no executable SceneSpecV3 payload")
        parsed = validate_root(scene)
        if parsed.task_id != self.task_id or parsed.capability != self.capability:
            raise ValueError("failing candidate scene identity differs from its task")

    @property
    def expected_outcome(self) -> str:
        return self.truth.expected_outcome

    @property
    def control_outcome(self) -> str | None:
        return self.truth.control_outcome

    @property
    def truth_sha256(self) -> str:
        return document_sha256(self.truth.model_dump(mode="json"))

    def to_task(self) -> Task:
        return Task(
            task_id=self.task_id,
            capability=self.capability,
            task_kind=self.task_kind,
            prompt=self.prompt,
            truth=self.truth.model_dump(mode="json"),
            expected_outcome=self.truth.expected_outcome,
            control_outcome=self.truth.control_outcome,
            source=self.source,
            failing_candidate=self.failing_candidate,
        )


class TaskSet(ContractModel):
    schema_version: Literal["scenelab.stage31-tasks/v1"] = TASK_SET_SCHEMA
    set_id: ShortId
    tasks: Annotated[list[TaskSpec], Field(min_length=1)]
    sealed: bool = False

    @model_validator(mode="after")
    def _consistent(self) -> TaskSet:
        ids = [task.task_id for task in self.tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("task ids must be unique within a set")
        kinds = {task.task_kind for task in self.tasks}
        if self.set_id in SITE_SET_KINDS:
            self._validate_site_set()
            return self
        if kinds != {self.set_id}:
            raise ValueError(
                f"set {self.set_id!r} must hold only {self.set_id!r} tasks, got {sorted(kinds)}"
            )
        counts = Counter(task.capability for task in self.tasks)
        if self.set_id in {"C", "R1", "R2", "O1", "O2"} and counts != Counter(
            {capability: 1 for capability in CAPABILITIES}
        ):
            raise ValueError(f"{self.set_id}: exactly one task per capability is required")
        if self.set_id == "MEV" and len(self.tasks) != 18:
            raise ValueError("MEV must hold exactly 18 tasks")
        if self.set_id == "MEV-dev" and counts != Counter(
            {capability: 2 for capability in CAPABILITIES}
        ):
            raise ValueError("MEV-dev must hold exactly two tasks per capability")
        if self.set_id == "D" and any(counts[c] < 3 for c in CAPABILITIES):
            raise ValueError("D must hold at least three variants per capability")
        if self.set_id == "D-fail" and counts != Counter(
            {capability: 5 for capability in CAPABILITIES}
        ):
            raise ValueError("D-fail must hold exactly five failing-candidate tasks per capability")
        if self.sealed and self.set_id in {"C", "D", "D-fail", "MEV-dev", "MEV"}:
            raise ValueError(f"{self.set_id} is public and cannot be marked sealed")
        if any(task.truth.sealed != self.sealed for task in self.tasks):
            raise ValueError("TaskTruthV3.sealed must match its task set")
        return self

    def _validate_site_set(self) -> None:
        expected = Counter(
            (capability, kind)
            for capability in SITE_CAPABILITIES_IN_SET
            for kind in SITE_SET_KINDS[self.set_id]
        )
        if Counter((task.capability, task.task_kind) for task in self.tasks) != expected:
            raise ValueError(
                f"{self.set_id}: exactly one task per capability "
                f"{list(SITE_CAPABILITIES_IN_SET)} and kind {list(SITE_SET_KINDS[self.set_id])} "
                "is required"
            )
        if self.set_id in SEALED_SITE_SETS:
            if not self.sealed:
                raise ValueError(f"{self.set_id} is sealed and must be marked sealed")
            if not all(task.truth.sealed for task in self.tasks):
                raise ValueError("TaskTruthV3.sealed must match its task set")
            return
        if self.sealed:
            raise ValueError(f"{self.set_id} is public and cannot be marked sealed")
        if any(task.truth.sealed for task in self.tasks):
            raise ValueError("TaskTruthV3.sealed must match its task set")

    def sha256(self) -> str:
        return hash_json(self.model_dump(mode="json"))


class TaskSetError(ValueError):
    """A set cannot satisfy a matrix."""


def _names_a_sealed_set(value: Any) -> bool:
    return isinstance(value, str) and (value in SEALED_TRUTH_SETS or value in SEALED_SITE_SETS)


def _declares_sealed(raw: Any) -> bool:
    """Whether a raw (not yet validated) task-set document is, or holds, sealed content.

    It looks at what the document says about itself: its ``sealed`` flag, its set id, and each task's kind and
    truth record.  A document that fails validation may be wrong about any one of these, so any of them is
    enough, and the check never raises on a malformed document."""
    if not isinstance(raw, Mapping):
        return False
    if raw.get("sealed") is True or _names_a_sealed_set(raw.get("set_id")):
        return True
    tasks = raw.get("tasks")
    if not isinstance(tasks, list):
        return False
    for task in tasks:
        if not isinstance(task, Mapping):
            continue
        if _names_a_sealed_set(task.get("task_kind")):
            return True
        truth = task.get("truth")
        if isinstance(truth, Mapping) and (
            truth.get("sealed") is True or _names_a_sealed_set(truth.get("set_id"))
        ):
            return True
    return False


def _error_locations(exc: ValueError) -> str:
    """Where in the document a validation error is, as ``tasks.0.truth``: at most three path parts, each an
    index or the name of a field the task-set models define.  Deeper parts are dict keys (a tolerance's name)
    or list positions of sealed values, and a key the models do not define is the document's own text."""
    if not isinstance(exc, ValidationError):
        return "not available"
    known = frozenset(TaskSet.model_fields) | frozenset(TaskSpec.model_fields)
    known |= frozenset(TaskTruthV3.model_fields)
    places = set()
    for error in exc.errors(include_input=False, include_url=False, include_context=False):
        parts = [
            str(part) if isinstance(part, int) or (isinstance(part, str) and part in known) else "?"
            for part in error["loc"][:3]
        ]
        places.add(".".join(parts) or "set level")
    return ", ".join(sorted(places)) or "set level"


def load_task_set(path: Path, *, validate_truth: bool = False) -> TaskSet:
    raw = loads_strict(path.read_bytes())
    try:
        task_set = TaskSet.model_validate(raw)
        if validate_truth:
            for task in task_set.tasks:
                from scenelab.contracts.v3.validate import validate_truth as validate_task_truth

                validate_task_truth(task.truth)
    except ValueError as exc:  # pydantic's ValidationError is a ValueError
        if not _declares_sealed(raw):
            raise
        # The text of a validation error quotes the offending values (up to ~50 characters of a leaf, a
        # truncated repr of an object), which for a sealed set are prompts and truth.  Name the file and the
        # place only, like ``stage31.sealed.validate_sealed_set``.
        raise ValueError(
            f"sealed task set {path} does not validate "
            f"({type(exc).__name__} at {_error_locations(exc)}; details withheld)"
        ) from None
    return task_set


class TaskResolver:
    """Resolve a matrix cell to the unique matching task."""

    def __init__(self, tasks: Sequence[TaskSpec]) -> None:
        by_key: dict[tuple[int, str], list[TaskSpec]] = {}
        for task in tasks:
            by_key.setdefault((task.capability, task.task_kind), []).append(task)
        self._by_key = by_key

    def missing(self, matrix: Matrix) -> list[str]:
        keys = sorted({(cell.capability, cell.task) for cell in matrix.cells})
        return [
            f"capability {capability} has no {kind} task"
            for capability, kind in keys
            if len(self._by_key.get((capability, kind), ())) != 1
        ]

    def require(self, matrix: Matrix) -> TaskResolver:
        missing = self.missing(matrix)
        if missing:
            raise TaskSetError("; ".join(missing))
        return self

    def __call__(self, cell: MatrixCell) -> Task:
        rows = self._by_key.get((cell.capability, cell.task), ())
        if len(rows) != 1:
            raise TaskSetError(
                f"{cell.key}: expected one {cell.task} task for capability "
                f"{cell.capability}, found {len(rows)}"
            )
        return rows[0].to_task()


def resolver_for(task_sets: Sequence[TaskSet], matrix: Matrix) -> TaskResolver:
    tasks = [task for task_set in task_sets for task in task_set.tasks]
    return TaskResolver(tasks).require(matrix)


def task_set_from_mapping(value: Mapping[str, Any]) -> TaskSet:
    return TaskSet.model_validate(value)


__all__ = [
    "SEALED_SITE_SETS",
    "SITE_SET_KINDS",
    "TASK_SET_SCHEMA",
    "TaskResolver",
    "TaskSet",
    "TaskSetError",
    "TaskSetName",
    "TaskSpec",
    "load_task_set",
    "resolver_for",
    "task_set_from_mapping",
]
