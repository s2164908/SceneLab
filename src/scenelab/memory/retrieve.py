"""Deterministic, capability-filtered retrieval with abstention and top-four bounds."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from scenelab.memory.features import FailureSignature, TaskFeatures, feature_distance
from scenelab.memory.records import MemoryRecordV1

K: Final = 4
MIN_SIMILARITY: Final = 0.45


@dataclass(frozen=True)
class RetrievedRecord:
    record: MemoryRecordV1
    score: float


@dataclass(frozen=True)
class Retrieval:
    query_capability: int
    records: tuple[RetrievedRecord, ...]
    abstain: bool

    @property
    def top1_similarity(self) -> float:
        return self.records[0].score if self.records else 0.0


def score(query: TaskFeatures, signature: FailureSignature, record: MemoryRecordV1) -> float:
    """Combined Jaccard-over-signatures and normalised feature distance."""
    if query.capability != record.task_features.capability:
        raise ValueError("retrieval filters by capability")
    jaccard = signature.jaccard(record.failure_signature)
    distance = feature_distance(query, record.task_features)
    return round(0.7 * jaccard + 0.3 * (1.0 - distance), 6)


def retrieve(
    records: tuple[MemoryRecordV1, ...],
    *,
    features: TaskFeatures,
    signature: FailureSignature,
    k: int = K,
    threshold: float = MIN_SIMILARITY,
) -> Retrieval:
    if not 0 <= k <= K:
        raise ValueError(f"k must be between 0 and {K}")
    ranked = [
        RetrievedRecord(
            record=record,
            score=score(features, signature, record),
        )
        for record in records
        if record.kind == "repair" and record.task_features.capability == features.capability
    ]
    ranked.sort(key=lambda item: (-item.score, item.record.sha256()))
    accepted = tuple(item for item in ranked if item.score >= threshold)[:k]
    return Retrieval(
        query_capability=features.capability,
        records=accepted,
        abstain=not accepted,
    )
