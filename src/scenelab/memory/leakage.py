"""Exact fingerprint and 8-gram leakage checks for sealed task sets."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from scenelab.memory.records import MemoryRecordV1, record_feature_vector

TOKEN = re.compile(r"[A-Za-z0-9_]+")


@dataclass(frozen=True)
class SealedFingerprint:
    set_name: str
    task_sha256: str
    layout_sha256: str
    feature_vector: tuple[object, ...]

    def __post_init__(self) -> None:
        # A vector read back from JSON is nested lists; it must compare equal to the tuples of
        # TaskFeatures.vector(), or the feature check can never fire from a fingerprint file.
        object.__setattr__(self, "feature_vector", _as_tuple(self.feature_vector))


def _as_tuple(value: object) -> Any:
    if isinstance(value, (list, tuple)):
        return tuple(_as_tuple(item) for item in value)
    return value


@dataclass(frozen=True)
class LeakageFinding:
    record_id: str
    kind: str
    sealed_set: str
    detail: str


def fingerprint_leaks(
    records: Sequence[MemoryRecordV1],
    sealed: Sequence[SealedFingerprint],
) -> tuple[LeakageFinding, ...]:
    out: list[LeakageFinding] = []
    for record in records:
        vector = record_feature_vector(record)
        for item in sealed:
            checks = {
                "task_hash": record.task_sha256 == item.task_sha256,
                "layout_hash": record.layout_sha256 == item.layout_sha256,
                "feature_vector": vector == item.feature_vector,
            }
            for kind, hit in checks.items():
                if hit:
                    out.append(
                        LeakageFinding(
                            record_id=record.record_id,
                            kind=kind,
                            sealed_set=item.set_name,
                            detail=f"{kind} equals a sealed fingerprint",
                        )
                    )
    return tuple(sorted(out, key=lambda f: (f.record_id, f.sealed_set, f.kind)))


def ngrams(text: str, n: int = 8) -> frozenset[tuple[str, ...]]:
    tokens = tuple(token.lower() for token in TOKEN.findall(text))
    if len(tokens) < n:
        return frozenset()
    return frozenset(tokens[index : index + n] for index in range(len(tokens) - n + 1))


def ngram_overlap(text: str, sealed: Iterable[str], n: int = 8) -> tuple[str, ...]:
    source = ngrams(text, n)
    hits = {" ".join(gram) for sealed_text in sealed for gram in source & ngrams(sealed_text, n)}
    return tuple(sorted(hits))


def audit_ledger(
    records: Sequence[MemoryRecordV1],
    sealed: Sequence[SealedFingerprint],
    *,
    rendered_memory: str,
    sealed_texts: Iterable[str],
) -> dict[str, object]:
    fingerprints = fingerprint_leaks(records, sealed)
    overlaps = ngram_overlap(rendered_memory, sealed_texts)
    return {
        "pass": not fingerprints and not overlaps,
        "fingerprint_findings": [finding.__dict__ for finding in fingerprints],
        "ngram_overlap": list(overlaps),
    }
