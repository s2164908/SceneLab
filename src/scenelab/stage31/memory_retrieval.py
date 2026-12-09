"""Per-task memory retrieval for the paired Stage 3.1 evaluation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Final

from scenelab.memory.features import failure_signature, scene_features
from scenelab.memory.inject import memory_block, render_block
from scenelab.memory.records import MemoryRecordV1
from scenelab.memory.retrieve import MIN_SIMILARITY, Retrieval, retrieve
from scenelab.stage31.core import Execution, Task
from scenelab.stage31.scene_factory import scene_for_mapping

MemoryBlockFactory = Callable[[Task, Execution], str]
EMPTY_MEMORY_SCAFFOLD: Final = memory_block(None, enabled=False)


def baseline_retrieval(
    records: Sequence[MemoryRecordV1],
    *,
    task: Task,
    execution: Execution,
    threshold: float = MIN_SIMILARITY,
) -> Retrieval:
    """Retrieve from the shared baseline's actual failed gates, once per task."""
    if task.failing_candidate is None:
        raise ValueError("memory retrieval needs a frozen failing candidate")
    if not execution.verification.failed:
        raise ValueError("memory retrieval needs a baseline failure")
    predicates = dict(execution.verification.predicates)
    predicates["compile_fidelity"] = execution.verification.compile_fidelity
    if execution.verification.control_passed is False:
        predicates["benign_control"] = False
    if execution.verification.safety_violation is not None:
        predicates["safety"] = False
    return retrieve(
        tuple(records),
        features=scene_features(scene_for_mapping(task.failing_candidate)),
        signature=failure_signature(predicates, execution.verification.metrics),
        threshold=threshold,
    )


class RetrievalBlockFactory:
    """The per-task memory block: baseline retrieval, then the bounded render. After each call ``last_info()`` says what was
    retrieved and how the block was bounded (tokens, or the byte fallback and why)."""

    def __init__(
        self,
        records: Sequence[MemoryRecordV1],
        *,
        threshold: float = MIN_SIMILARITY,
        counter: Callable[[str], int] | None = None,
    ) -> None:
        self.records = tuple(records)
        self.threshold = threshold
        self.counter = counter
        self._last: dict[str, object] | None = None

    def __call__(self, task: Task, execution: Execution) -> str:
        retrieval = baseline_retrieval(
            self.records, task=task, execution=execution, threshold=self.threshold
        )
        rendered = render_block(retrieval, enabled=True, counter=self.counter)
        self._last = {
            **rendered.info(),
            "retrieved": [
                {"record_id": item.record.record_id, "score": item.score}
                for item in retrieval.records
            ],
            "abstain": retrieval.abstain,
        }
        return rendered.text

    def last_info(self) -> dict[str, object]:
        return dict(self._last or {})


def retrieval_block_factory(
    records: Sequence[MemoryRecordV1],
    *,
    threshold: float = MIN_SIMILARITY,
    counter: Callable[[str], int] | None = None,
) -> RetrievalBlockFactory:
    return RetrievalBlockFactory(records, threshold=threshold, counter=counter)


def rendered_memory_sha256(records: Sequence[MemoryRecordV1]) -> str:
    """Hash the ordered frozen records without materialising task-specific text."""
    from scenelab.contracts.common import hash_json

    return hash_json([record.sha256() for record in records])


__all__ = [
    "EMPTY_MEMORY_SCAFFOLD",
    "MemoryBlockFactory",
    "RetrievalBlockFactory",
    "baseline_retrieval",
    "rendered_memory_sha256",
    "retrieval_block_factory",
]
