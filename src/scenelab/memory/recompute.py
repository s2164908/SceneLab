"""Independent recomputation adapters for imported Stage 2 development evidence.

A Stage 2 outcome row predates the Stage 3.1 memory schema.  Its source ledger is therefore
re-opened here, located by the provenance hash stored in the memory record, and its gates are
rebuilt from the accepted result.  This prevents a hand-written memory record from claiming a
repair that the frozen Stage 2 evidence does not contain.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.memory.records import GateVerdict, MemoryRecordV1, MemorySource, TaskSet
from scenelab.paths import repo_root

STAGE2_DEVELOPMENT_LEDGERS: Final = (
    Path("artifacts/engineering-v1-df-r2/ledger.jsonl"),
    Path("artifacts/engineering-v1-ab-dec9-r1/ledger.jsonl"),
)


class RecomputeError(ValueError):
    """The source evidence cannot independently reproduce the recorded gates."""


def _rows(path: Path) -> Iterator[dict[str, Any]]:
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = loads_strict(raw)
        except ValueError as exc:
            raise RecomputeError(f"{path}:{line_number}: malformed JSON") from exc
        if not isinstance(row, dict):
            raise RecomputeError(f"{path}:{line_number}: row is not an object")
        yield row


def stage2_development(record: MemoryRecordV1) -> tuple[GateVerdict, ...]:
    """Rebuild a record's after-gate from the exact allow-listed Stage 2 row."""
    if record.source is not MemorySource.STAGE2 or record.task_set is not TaskSet.DEVELOPMENT:
        raise RecomputeError("only Stage 2 development outcomes have a Stage 2 recompute adapter")
    expected_hash = record.provenance.source_record_sha256
    if expected_hash is None:
        raise RecomputeError("the record carries no Stage 2 source hash")
    matches: list[dict[str, Any]] = []
    root = repo_root()
    for relative in STAGE2_DEVELOPMENT_LEDGERS:
        path = root / relative
        if not path.is_file():
            raise RecomputeError(f"missing allow-listed Stage 2 ledger: {relative}")
        matches.extend(row for row in _rows(path) if hash_json(row) == expected_hash)
    if len(matches) != 1:
        raise RecomputeError(f"expected exactly one Stage 2 source row, found {len(matches)}")
    row = matches[0]
    result = row.get("result")
    if not isinstance(result, dict):
        raise RecomputeError("the Stage 2 source row has no result object")
    accepted = result.get("accepted") is True
    status = result.get("status")
    case_id = result.get("case_id") or result.get("defect_id")
    defect_id = result.get("defect_id")
    if (
        not accepted
        or status != "ACCEPTED"
        or case_id != record.task_id
        or not isinstance(defect_id, str)
    ):
        raise RecomputeError("the Stage 2 row is not the accepted repair named by the record")
    gate_id = record.gates_after[0].id
    if len(record.gates_after) != 1:
        raise RecomputeError("a Stage 2 outcome carries exactly one gate")
    reconstructed = (GateVerdict(id=gate_id, passed=True, value=None),)
    if reconstructed != record.gates_after:
        raise RecomputeError("recomputed Stage 2 gate differs from the memory record")
    return reconstructed


def stage2_development_recompute(
    record: MemoryRecordV1,
) -> tuple[tuple[GateVerdict, ...], tuple[GateVerdict, ...]]:
    """CLI callback: return both recorded sides only after the source row reproduces."""
    after = stage2_development(record)
    return record.gates_before, after


__all__ = [
    "STAGE2_DEVELOPMENT_LEDGERS",
    "RecomputeError",
    "stage2_development",
    "stage2_development_recompute",
]
