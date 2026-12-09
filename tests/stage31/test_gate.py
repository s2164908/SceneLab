from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from scenelab.commands.verify_stage31 import (
    _audit_memory_comparison,
    _audit_model_calls,
    _audit_monthly_spend,
    _completed_run_records,
    _record_cell,
    _retry_policy_ok,
    _run,
    _selection_ok,
)
from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.infra_policy import InfraPolicy, WatchdogCalibration
from scenelab.stage31.lock import (
    LOCK_PATH,
    check_lock,
    lock_document,
    public_task_set_paths,
    write_lock,
)
from scenelab.stage31.model_lock import load_model_lock


def _policy() -> InfraPolicy:
    return InfraPolicy(
        retryable_reasons=frozenset({"unity_crash", "suite_timeout", "worker_fault"}),
        attention_reasons=frozenset({"harness_defect"}),
        functional_policy="everything_else_is_functional_and_final",
        max_retries=2,
        resume_from_last_completed_step=True,
        watchdog=WatchdogCalibration("frozen", "p99.9 x 1.5", 10.0, 20.0, 30.0, ("fake",)),
        canonical={},
    )


def _verification(*, control: bool = True) -> dict:
    return {
        "predicates": {"safe_stop": True},
        "compile_fidelity": True,
        "safety_violation": None,
        "control_passed": control,
        "metrics": {},
        "outcome_code": "SAFE_STOP_CLIFF",
        "control_outcome_code": "REACHED_GOAL",
        "error": None,
    }


def _record(*, control: bool = True) -> dict:
    return {
        "run_id": "run",
        "status": "passed",
        "capability": 5,
        "task_kind": "C",
        "seed": 11,
        "executions": [
            {
                "candidate_id": "candidate",
                "purpose": "hazard",
                "verification": _verification(control=control),
            },
            {
                "candidate_id": "candidate",
                "purpose": "replay",
                "verification": _verification(control=control),
            },
        ],
        "selection": {
            "candidate_id": "candidate",
            "execution_index": 0,
            "replay_index": 1,
            "passed": True,
            "failure": None,
        },
    }


def test_gate_requires_the_benign_control_for_a_safety_capability() -> None:
    assert _selection_ok(_record())
    assert not _selection_ok(_record(control=False))
    record = _record()
    record["executions"][1]["verification"]["predicates"]["safe_stop"] = False
    assert not _selection_ok(record)


def test_gate_counts_retries_per_evaluation_not_only_per_reason() -> None:
    first = {"run_id": "a", "retries": [{"reason": "unity_crash"}] * 3}
    ok, detail = _retry_policy_ok([first], _policy())
    assert not ok
    assert detail["over_two_in_one_evaluation"] == ["a"]
    unknown = {"run_id": "b", "retries": [{"reason": "model_timeout"}]}
    ok, detail = _retry_policy_ok([unknown], _policy())
    assert not ok
    assert detail["not_in_frozen_policy"] == ["model_timeout"]


def test_record_cell_is_derived_from_record_identity() -> None:
    assert _record_cell(_record()) == "c05/C/11"
    assert _record_cell({"run_id": "missing identity"}) is None


def test_completed_run_loader_retains_repeated_cells_for_the_gate(
    tmp_path,
) -> None:
    records = tmp_path / "runs"
    records.mkdir()
    ledger_rows = [{"type": "header"}]
    for index in (1, 2):
        run = {
            **_record(),
            "schema_version": "stage31-run/v1",
            "run_id": f"run-{index}",
            "executions": [],
        }
        path = records / f"run-{index}.json"
        path.write_text(json.dumps(run))
        ledger_rows.append(
            {
                "type": "attempt",
                "status": "passed",
                "cell": "c05/C/11",
                "run_record": str(path),
            }
        )
    (tmp_path / "ledger.jsonl").write_text("\n".join(json.dumps(row) for row in ledger_rows) + "\n")

    loaded = _completed_run_records(tmp_path)

    assert [row["run_id"] for row in loaded] == ["run-1", "run-2"]
    assert [row["_cell"] for row in loaded] == ["c05/C/11", "c05/C/11"]


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_gate_defaults_to_public_tasks_for_the_lock_check(tmp_path, capsys) -> None:
    # A draft lock built from the public sets. The committed lock is frozen from RC1 on, and it pins the sealed sets and
    # the memory freeze, which only the real gate run supplies (the next test).
    out = tmp_path / "raw"
    out.mkdir()
    lock = tmp_path / "stage31.lock.json"
    write_lock(lock, lock_document(task_sets=public_task_set_paths(repo_root())))
    args = SimpleNamespace(
        out=out,
        write=None,
        tasks=[],
        lock=lock,
        memory_ledger=None,
        adversarial_report=None,
        memory_comparison=None,
        clean_replay_report=None,
        spend_ledger=None,
        require_complete=False,
    )
    assert _run(args) == 0
    result = json.loads(capsys.readouterr().out)
    freeze = next(check for check in result["checks"] if check["check_id"] == "freeze")
    assert freeze["detail"]["problems"] == []
    controls = next(check for check in result["checks"] if check["check_id"] == "benign_controls")
    assert not controls["passed"]
    assert controls["detail"] == {"episodes": 0}


def test_a_frozen_lock_is_never_checked_from_the_public_sets_alone() -> None:
    """A frozen lock pins the sealed sets and the memory freeze. Without them its check cannot run, so the gate must be
    given all nine task sets and the frozen ledger."""
    committed = repo_root() / LOCK_PATH
    if json.loads(committed.read_text(encoding="utf-8"))["status"] not in {
        "frozen_rc1",
        "frozen_rc2",
    }:
        pytest.skip("the committed lock is a draft")
    with pytest.raises(ValueError, match="cannot have pending fields"):
        check_lock(committed, task_sets=public_task_set_paths(repo_root()))


def _pipeline_rows(lock, roles=("compiler", "planner")):
    """The three per-run logs as the pipeline writes them.

    The cache hashes the role call (``model_io.request_sha256``: role, prompt hash, system, blocks,
    effort, token limit); the provider call log and the I/O log hash the provider request
    (``provider.request_sha256``: model id, system, blocks, effort, token limit).  The two digests
    of one call differ by construction, so the fixture computes both with the real functions.
    """
    from scenelab.runs_v2.ma_roles import RoleCall
    from scenelab.runs_v2.provider import request_sha256 as provider_request_sha256
    from scenelab.stage31.model_io import request_sha256 as cache_request_sha256

    cache, calls, io = [], [], []
    for index, role in enumerate(roles):
        call = RoleCall(
            role=role,
            prompt_sha256=lock.prompt_hashes[role],
            system=f"system for {role}",
            blocks=[{"type": "text", "text": f"request {index}"}],
            effort="high",
            max_output_tokens=4096,
        )
        cost = {
            "calls": 1,
            "usd": "0.005",
            "turns": 0,
            "input_tokens": 100 + index,
            "output_tokens": 10 + index,
        }
        provider_digest = provider_request_sha256(
            {
                "model_id": "claude-haiku-5-5",
                "system": call.system,
                "blocks": call.blocks,
                "effort": call.effort,
                "max_output_tokens": call.max_output_tokens,
            }
        )
        cache_digest = cache_request_sha256(call)
        assert cache_digest != provider_digest
        cache.append(
            {
                "seq": index,
                "role": role,
                "prompt_sha256": call.prompt_sha256,
                "request_sha256": cache_digest,
                "raw": "{}",
                "cost": cost,
            }
        )
        calls.append(
            {
                "model_id": "claude-haiku-5-5",
                "served_model": "claude-haiku-5-5",
                "seq": index,
                "role": role,
                "prompt_sha256": call.prompt_sha256,
                "request_sha256": provider_digest,
                "input_tokens": cost["input_tokens"],
                "output_tokens": cost["output_tokens"],
                "usd": cost["usd"],
            }
        )
        io.append(
            {
                "seq": index,
                "role": role,
                "request_sha256": provider_digest,
                "system_sha256": hash_json(call.system),
                "blocks": call.blocks,
                "output": "{}",
            }
        )
    return cache, calls, io


def _write_pipeline(pipeline: Path, cache, calls, io, cap_state=None) -> None:
    """The run's logs; ``cap_state`` defaults to what the budget guard would hold for the cache rows."""
    for name, rows in (
        ("model-io-cache.jsonl", cache),
        ("calls.jsonl", calls),
        ("io.jsonl", io),
    ):
        (pipeline / name).write_text("".join(json.dumps(row) + "\n" for row in rows))
    if cap_state is None:
        cap_state = {
            "calls": sum(row["cost"]["calls"] for row in cache),
            "cap_usd": "2.0",
            "reserved_usd": "0.04",
            "spent_usd": str(sum(Decimal(row["cost"]["usd"]) for row in cache)),
        }
    if cap_state is not False:
        (pipeline / "cap-state.json").write_text(json.dumps(cap_state))


def test_model_call_audit_ties_roles_prompts_model_and_cost(tmp_path) -> None:
    lock = load_model_lock()
    pipeline = tmp_path / "runs" / "run-1" / "evidence" / "pipeline"
    pipeline.mkdir(parents=True)
    cache, calls, io = _pipeline_rows(lock)
    _write_pipeline(pipeline, cache, calls, io)
    record = {
        "run_id": "run-1",
        "_record_path": str(tmp_path / "runs" / "run-1" / "record.json"),
        "cost": {"calls": 2, "usd": "0.010000"},
    }
    ok, detail = _audit_model_calls([record], out=tmp_path, model_lock=lock)
    assert ok and detail["checked_calls"] == 2 and detail["problems"] == []
    cache[1]["prompt_sha256"] = "f" * 64
    _write_pipeline(pipeline, cache, calls, io)
    ok, detail = _audit_model_calls([record], out=tmp_path, model_lock=lock)
    assert not ok and "prompt hash" in detail["problems"][0]["reason"]


def test_model_call_audit_checks_the_provider_hash_against_the_io_log(tmp_path: Path) -> None:
    lock = load_model_lock()
    pipeline = tmp_path / "runs" / "run-1" / "evidence" / "pipeline"
    pipeline.mkdir(parents=True)
    cache, calls, io = _pipeline_rows(lock)
    io[1]["request_sha256"] = "e" * 64
    _write_pipeline(pipeline, cache, calls, io)
    record = {
        "run_id": "run-1",
        "_record_path": str(tmp_path / "runs" / "run-1" / "record.json"),
        "cost": {"calls": 2, "usd": "0.010000"},
    }
    ok, detail = _audit_model_calls([record], out=tmp_path, model_lock=lock)
    assert not ok
    assert [p["reason"] for p in detail["problems"]] == [
        "provider request_sha256 differs from the provider I/O record"
    ]


def test_model_call_audit_rejects_a_cache_hash_that_is_not_a_digest(tmp_path: Path) -> None:
    lock = load_model_lock()
    pipeline = tmp_path / "runs" / "run-1" / "evidence" / "pipeline"
    pipeline.mkdir(parents=True)
    cache, calls, io = _pipeline_rows(lock)
    cache[0]["request_sha256"] = "short"
    _write_pipeline(pipeline, cache, calls, io)
    record = {
        "run_id": "run-1",
        "_record_path": str(tmp_path / "runs" / "run-1" / "record.json"),
        "cost": {"calls": 2, "usd": "0.010000"},
    }
    ok, detail = _audit_model_calls([record], out=tmp_path, model_lock=lock)
    assert not ok and detail["problems"][0]["reason"] == "request hash missing"


def _two_call_run(tmp_path: Path, **write):
    lock = load_model_lock()
    pipeline = tmp_path / "runs" / "run-1" / "evidence" / "pipeline"
    pipeline.mkdir(parents=True)
    cache, calls, io = _pipeline_rows(lock)
    _write_pipeline(pipeline, cache, calls, io, **write)
    return lock, pipeline


def _run_record(tmp_path: Path, *, calls: int = 2, usd: str = "0.010000") -> dict:
    return {
        "run_id": "run-1",
        "_record_path": str(tmp_path / "runs" / "run-1" / "record.json"),
        "cost": {"calls": calls, "usd": usd},
    }


def test_a_record_cost_that_disagrees_with_agreeing_logs_is_reported_not_failed(
    tmp_path: Path,
) -> None:
    """The spend is what the guard and the provider produced. A record written by the pre-fix
    ``costs()`` counted the initial plan twice (3 calls, 0.015); the logs agree on 2 calls, 0.010."""
    lock, _pipeline = _two_call_run(tmp_path)
    ok, detail = _audit_model_calls(
        [_run_record(tmp_path, calls=3, usd="0.015000")], out=tmp_path, model_lock=lock
    )
    assert ok and detail["problems"] == []
    mismatches = detail["record_cost_mismatches"]
    assert mismatches["count"] == 1 and mismatches["first_run_ids"] == ["run-1"]
    assert "pre-fix costs()" in mismatches["cause"]
    assert detail["total_usd"] == 0.01


def test_a_record_cost_that_agrees_reports_no_mismatch(tmp_path: Path) -> None:
    lock, _pipeline = _two_call_run(tmp_path)
    ok, detail = _audit_model_calls([_run_record(tmp_path)], out=tmp_path, model_lock=lock)
    assert ok and detail["record_cost_mismatches"]["count"] == 0


def test_cap_state_calls_that_disagree_with_the_call_log_fail(tmp_path: Path) -> None:
    lock, _pipeline = _two_call_run(
        tmp_path,
        cap_state={"calls": 3, "cap_usd": "2.0", "reserved_usd": "0.04", "spent_usd": "0.010"},
    )
    ok, detail = _audit_model_calls([_run_record(tmp_path)], out=tmp_path, model_lock=lock)
    assert not ok
    assert [p["reason"] for p in detail["problems"]] == ["cap-state calls differ from the call log"]


def test_cap_state_spend_that_disagrees_with_the_call_log_fails(tmp_path: Path) -> None:
    lock, _pipeline = _two_call_run(
        tmp_path,
        cap_state={"calls": 2, "cap_usd": "2.0", "reserved_usd": "0.04", "spent_usd": "0.020"},
    )
    ok, detail = _audit_model_calls([_run_record(tmp_path)], out=tmp_path, model_lock=lock)
    assert not ok
    assert [p["reason"] for p in detail["problems"]] == [
        "cap-state spent differs from the call log"
    ]


def test_a_missing_cap_state_fails(tmp_path: Path) -> None:
    lock, _pipeline = _two_call_run(tmp_path, cap_state=False)
    ok, detail = _audit_model_calls([_run_record(tmp_path)], out=tmp_path, model_lock=lock)
    assert not ok and detail["problems"][0]["reason"] == "cap-state.json missing"


def test_model_call_audit_requires_matching_provider_call_rows(tmp_path: Path) -> None:
    lock = load_model_lock()
    pipeline = tmp_path / "runs" / "run-1" / "evidence" / "pipeline"
    pipeline.mkdir(parents=True)
    cache, _calls, io = _pipeline_rows(lock, roles=("compiler",))
    _write_pipeline(pipeline, cache, [], io)
    record = {
        "run_id": "run-1",
        "_record_path": str(tmp_path / "runs" / "run-1" / "record.json"),
        "cost": {"calls": 1, "usd": "0.005"},
    }

    ok, detail = _audit_model_calls([record], out=tmp_path, model_lock=lock)

    assert not ok
    assert any(
        problem["reason"] == "cache and provider call counts differ"
        for problem in detail["problems"]
    )


def test_monthly_spend_audit_uses_settled_values_and_external_spend(
    tmp_path,
) -> None:
    path = tmp_path / "spend.jsonl"
    rows = [
        {"kind": "reserve", "id": "a", "month": "2026-11", "usd": "8.0"},
        {"kind": "settle", "id": "a", "month": "2026-11", "usd": "3.0"},
        {"kind": "reserve", "id": "b", "month": "2026-11", "usd": "2.0"},
        {"kind": "external", "id": "c", "month": "2026-11", "usd": "4.0"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    ok, detail = _audit_monthly_spend(path)
    assert ok
    assert detail["month_totals_usd"] == {"2026-11-17": 9.0}
    rows.append({"kind": "external", "id": "d", "month": "2026-11", "usd": "92.0"})
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    ok, detail = _audit_monthly_spend(path)
    assert not ok and detail["over_cap"] == {"2026-11-17": 101.0}


def test_learning_audit_recomputes_pairs_instead_of_trusting_passed(
    tmp_path,
) -> None:
    document = {
        "pairs": [
            {
                "task_id": "m1",
                "on": {
                    "task_id": "m1",
                    "repaired": True,
                    "safety_violations": [],
                    "total_tokens": 10,
                },
                "off": {
                    "task_id": "m1",
                    "repaired": False,
                    "safety_violations": [],
                    "total_tokens": 11,
                },
                "discordant": "on_only",
            }
        ],
        "repairs_on": 1,
        "repairs_off": 0,
        "safety_regressions": [],
        "tokens_on": 10,
        "tokens_off": 11,
        "pass_repairs": True,
        "pass_safety": True,
        "pass_tokens": True,
        "passed": True,
    }
    path = tmp_path / "comparison.json"
    path.write_text(json.dumps(document))
    ok, detail = _audit_memory_comparison(path)
    assert ok and detail["pairs"] == 1

    document["repairs_on"] = 99
    path.write_text(json.dumps(document))
    ok, detail = _audit_memory_comparison(path)
    assert not ok
    assert "recomputed" in detail["error"]


def test_learning_audit_accepts_the_hashed_summary_written_by_the_mev_runner(
    tmp_path,
) -> None:
    on = {
        "arm": "memory_on",
        "repaired": True,
        "safety_violations": [],
        "total_tokens": 10,
    }
    off = {
        "arm": "memory_off",
        "repaired": False,
        "safety_violations": [],
        "total_tokens": 11,
    }
    task = {
        "task_id": "m1",
        "arms": {"memory_on": on, "memory_off": off},
    }
    payload: dict = {
        "schema_version": "stage31-memory-comparison/v1",
        "tasks": [task],
        "comparison": {
            "pairs": [],
            "repairs_on": 1,
            "repairs_off": 0,
            "safety_regressions": [],
            "tokens_on": 10,
            "tokens_off": 11,
            "pass_repairs": True,
            "pass_safety": True,
            "pass_tokens": True,
            "passed": True,
        },
    }
    from scenelab.memory.evaluate import ArmObservation, evaluate_comparison

    comparison = evaluate_comparison(
        (ArmObservation(task_id="m1", repaired=True, total_tokens=10),),
        (ArmObservation(task_id="m1", repaired=False, total_tokens=11),),
    )
    payload["comparison"] = comparison.model_dump(mode="json")
    payload["sha256"] = hash_json(payload)
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(payload))

    ok, detail = _audit_memory_comparison(path)
    assert ok and detail["pairs"] == 1

    payload["tasks"][0]["arms"]["memory_on"]["total_tokens"] = 12
    payload["sha256"] = hash_json({key: value for key, value in payload.items() if key != "sha256"})
    path.write_text(json.dumps(payload))
    ok, detail = _audit_memory_comparison(path)
    assert not ok and "recomputed" in detail["error"]

    payload["sha256"] = "0" * 64
    path.write_text(json.dumps(payload))
    ok, detail = _audit_memory_comparison(path)
    assert not ok and "digest" in detail["error"]
