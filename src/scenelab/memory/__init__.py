"""Stage 3.1 cross-run experience memory.

The ledger stores typed evidence, never raw model text.  Retrieval is deterministic and
network-free; the model receives a bounded memory block after its ordinary task evidence.
"""

from __future__ import annotations

from scenelab.memory.evaluate import (
    ArmObservation,
    MemoryComparison,
    evaluate_comparison,
)
from scenelab.memory.ingest import (
    stage2_outcome_records,
    stage3_v2_records,
    stage31_repair_records,
)
from scenelab.memory.inject import memory_block
from scenelab.memory.ledger import MemoryLedger
from scenelab.memory.records import (
    CauseCode,
    FailureSignature,
    MemoryRecordV1,
    MemorySource,
    TaskFeatures,
    TaskSet,
    validate_ingestible,
)
from scenelab.memory.retrieve import Retrieval, retrieve

__all__ = [
    "ArmObservation",
    "CauseCode",
    "FailureSignature",
    "MemoryComparison",
    "MemoryLedger",
    "MemoryRecordV1",
    "MemorySource",
    "Retrieval",
    "TaskFeatures",
    "TaskSet",
    "evaluate_comparison",
    "memory_block",
    "retrieve",
    "stage2_outcome_records",
    "stage3_v2_records",
    "stage31_repair_records",
    "validate_ingestible",
]
