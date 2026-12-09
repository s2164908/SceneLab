from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.memory.ingest import stage2_outcome_records
from scenelab.memory.recompute import (
    RecomputeError,
    stage2_development,
    stage2_development_recompute,
)
from scenelab.memory.records import TaskSet
from scenelab.paths import repo_root


def _records():
    return stage2_outcome_records(
        [repo_root() / "artifacts/engineering-v1-df-r2/ledger.jsonl"],
        task_set=TaskSet.DEVELOPMENT,
    )


def test_all_twenty_one_stage2_rows_recompute_from_their_exact_source() -> None:
    records = _records()

    assert len(records) == 21
    for record in records:
        assert stage2_development(record) == record.gates_after
        before, after = stage2_development_recompute(record)
        assert before == record.gates_before
        assert after == record.gates_after


def test_a_forged_source_hash_is_refused() -> None:
    record = _records()[0]
    forged = record.model_copy(
        update={
            "provenance": record.provenance.model_copy(update={"source_record_sha256": "0" * 64})
        }
    )

    with pytest.raises(RecomputeError, match="exactly one"):
        stage2_development(forged)


def test_the_recompute_refuses_a_non_stage2_record() -> None:
    record = _records()[0]
    forged = record.model_copy(update={"task_set": TaskSet.VALIDATION})

    with pytest.raises(RecomputeError, match="only Stage 2 development"):
        stage2_development(forged)


def test_cli_bulk_ingests_stage2_outcomes_with_the_independent_adapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from scenelab.cli import main

    ledger = tmp_path / "stage2-memory.jsonl"
    command = [
        "memory",
        "ingest",
        "--ledger",
        str(ledger),
        "--stage2-ledger",
        str(repo_root() / "artifacts/engineering-v1-df-r2/ledger.jsonl"),
        "--task-set",
        "development",
        "--recompute",
        "scenelab.memory.recompute:stage2_development_recompute",
        "--policy-sha256",
        "c" * 64,
        "--root-sha256",
        "d" * 64,
    ]

    assert main(command) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["ingested"] == 21
