from __future__ import annotations

import json
from pathlib import Path

from scenelab.cli import main
from scenelab.memory.ledger import MemoryLedger
from scenelab.paths import repo_root
from tests.memory.test_memory_core import record


def test_memory_ingest_creates_then_freezes_and_audits_a_new_ledger(tmp_path: Path, capsys) -> None:
    ledger = tmp_path / "ledger.jsonl"
    record_path = tmp_path / "record.json"
    record_path.write_text(record().model_dump_json())
    base = [
        "memory",
        "ingest",
        "--ledger",
        str(ledger),
        "--record",
        str(record_path),
        "--recompute",
        "tests.memory.recompute_support:recorded",
        "--policy-sha256",
        "c" * 64,
        "--root-sha256",
        "d" * 64,
    ]
    assert main(base) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["ingested"] == 1 and output["record_ids"] == ["r1"]
    assert main(base) == 2
    assert "identical record" in capsys.readouterr().out
    assert main(["memory", "freeze", "--ledger", str(ledger)]) == 0
    capsys.readouterr()
    assert main(["memory", "audit", "--ledger", str(ledger)]) == 0
    audit = json.loads(capsys.readouterr().out)
    assert audit["ledger"]["valid"] is True and audit["ledger"]["frozen"] is True


def test_memory_cli_bulk_ingests_recomputed_stage3_v2_records(tmp_path: Path, capsys) -> None:
    ledger = tmp_path / "bulk.jsonl"
    command = [
        "memory",
        "ingest",
        "--ledger",
        str(ledger),
        "--stage3-v2-record",
        str(repo_root() / "artifacts/stage3-dev-runs-r1/ma-d15-r2/run_record.json"),
        "--task-set",
        "development",
        "--policy-sha256",
        "c" * 64,
        "--root-sha256",
        "d" * 64,
    ]
    assert main(command) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["ingested"] == 1
    assert len(MemoryLedger.load(ledger).records) == 1


def test_memory_cli_refuses_stage2_outcomes_without_external_recompute(
    tmp_path: Path, capsys
) -> None:
    command = [
        "memory",
        "ingest",
        "--ledger",
        str(tmp_path / "bulk.jsonl"),
        "--stage2-ledger",
        str(repo_root() / "artifacts/engineering-v1-df-r2/ledger.jsonl"),
        "--task-set",
        "development",
        "--policy-sha256",
        "c" * 64,
        "--root-sha256",
        "d" * 64,
    ]
    assert main(command) == 2
    assert "need --recompute" in capsys.readouterr().out


def test_memory_ingest_reads_stage31_dfail_evaluations(tmp_path: Path, capsys) -> None:
    """The memory sources of the D-fail runs reach the ledger through the CLI (RC1 freeze procedure)."""
    root = tmp_path / "dfail"
    directory = root / "s31-df5-3-s11"
    directory.mkdir(parents=True)
    scene = {
        "capability": 5,
        "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
        "bodies": [{"body_id": "humanoid"}],
        "ground": [],
        "hazards": [{"kind": "cliff"}],
        "initial_gaps_m": {"cliff": 0.4},
    }
    fixed = {**scene, "initial_gaps_m": {"cliff": 15.0}}

    def block(passed: bool) -> dict:
        return {
            "predicates": {"numeric_obligations_as_built": passed},
            "compile_fidelity": True,
            "control_passed": True,
            "safety_violation": None,
            "metrics": {"numeric_obligations_as_built": 15.0 if passed else 6.0},
            "error": None,
        }

    (directory / "checkpoint.json").write_text(
        json.dumps(
            {
                "candidates": [
                    {"candidate_id": "p", "round": 0, "scene": scene},
                    {"candidate_id": "c", "parent_id": "p", "round": 1, "scene": fixed},
                ],
                "executions": [
                    {"candidate_id": "p", "purpose": "hazard", "verification": block(False)},
                    {"candidate_id": "c", "purpose": "hazard", "verification": block(True)},
                ],
            }
        )
    )
    (directory / "record.json").write_text(
        json.dumps({"task_id": "s31-df5-3", "model_configuration": "haiku-benchmark-v1"})
    )
    ledger = tmp_path / "ledger.jsonl"
    code = main(
        [
            "memory",
            "ingest",
            "--ledger",
            str(ledger),
            "--stage31-evaluation",
            str(root),
            "--stage31-tasks",
            str(repo_root() / "benchmarks" / "stage31" / "D-fail.json"),
            "--task-set",
            "d_fail",
            "--policy-sha256",
            "c" * 64,
            "--root-sha256",
            "d" * 64,
        ]
    )
    output = json.loads(capsys.readouterr().out)
    assert code == 0 and output["ingested"] == 1
    assert MemoryLedger.load(ledger).records[0].source.value == "stage31"
