"""``scenelab verify-stage31``: recompute Stage 3.1 gate evidence from recorded bytes."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any, cast

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.contracts.common import hash_json, loads_strict
from scenelab.verify_v3.strictness import strictness_problems

EXPECTED_OFFICIAL = 81


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, required=True, help="the benchmark raw directory")
    parser.add_argument(
        "--write",
        type=Path,
        default=None,
        help="write a stage31-gate/v1 record once (default: print only)",
    )
    parser.add_argument(
        "--tasks",
        type=Path,
        action="append",
        default=[],
        help="task sets pinned by the Stage 3.1 lock",
    )
    parser.add_argument("--lock", type=Path, default=None)
    parser.add_argument("--memory-ledger", type=Path, default=None)
    parser.add_argument("--adversarial-report", type=Path, default=None)
    parser.add_argument("--memory-comparison", type=Path, default=None)
    parser.add_argument("--clean-replay-report", type=Path, default=None)
    parser.add_argument(
        "--spend-ledger",
        type=Path,
        default=None,
        help="the monthly API spend JSONL guarded by scenelab.models.monthly_budget",
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="fail unless all 81 official rows and every gate input are complete",
    )


def _ledger_attempts(out: Path) -> list[dict[str, Any]]:
    path = out / "ledger.jsonl"
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        value = loads_strict(raw)
        if isinstance(value, dict) and value.get("type") == "attempt":
            rows.append(value)
    return rows


def _ledger_header(out: Path) -> dict[str, Any]:
    path = out / "ledger.jsonl"
    if not path.is_file():
        return {}
    first = next(
        (line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()),
        None,
    )
    if first is None:
        return {}
    value = loads_strict(first)
    return value if isinstance(value, dict) and value.get("type") == "header" else {}


def _load_run(path_value: Any, out: Path) -> dict[str, Any] | None:
    if not isinstance(path_value, str):
        return None
    path = Path(path_value)
    if not path.is_absolute():
        path = out / path
    try:
        value = loads_strict(path.read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(value, dict) or value.get("schema_version") != "stage31-run/v1":
        return None
    return value


def _completed_run_records(out: Path) -> list[dict[str, Any]]:
    """Load every completed run record, retaining repeated cells for the gate."""
    completed: list[dict[str, Any]] = []
    for attempt in _ledger_attempts(out):
        if attempt.get("status") not in {"passed", "failed"}:
            continue
        cell = attempt.get("cell")
        if not isinstance(cell, str):
            continue
        record = _load_run(attempt.get("run_record"), out)
        if record is not None:
            raw_path = Path(str(attempt.get("run_record")))
            record = {
                **record,
                "_record_path": str(raw_path if raw_path.is_absolute() else out / raw_path),
                "_cell": cell,
            }
            completed.append(record)
    return completed


def _selection_ok(record: dict[str, Any]) -> bool:
    if record.get("status") != "passed":
        return False
    selection = record.get("selection")
    if not isinstance(selection, dict) or selection.get("passed") is not True:
        return False
    executions = record.get("executions") or []
    capability = int(record.get("capability") or 0)
    execution_index = selection.get("execution_index")
    replay_index = selection.get("replay_index")
    if not isinstance(execution_index, int) or not 0 <= execution_index < len(executions):
        return False
    if not isinstance(replay_index, int) or not 0 <= replay_index < len(executions):
        return False
    selected = selection.get("candidate_id")
    hazard = executions[execution_index]
    replay = executions[replay_index]
    return (
        hazard.get("candidate_id") == selected
        and replay.get("candidate_id") == selected
        and replay.get("purpose") == "replay"
        and _verification_ok(hazard.get("verification") or {}, capability)
        and _verification_ok(replay.get("verification") or {}, capability)
    )


def _verification_ok(verification: dict[str, Any], capability: int) -> bool:
    predicates = verification.get("predicates")
    if (
        not isinstance(predicates, dict)
        or not predicates
        or any(value is not True for value in predicates.values())
    ):
        return False
    if verification.get("compile_fidelity") is not True:
        return False
    if verification.get("safety_violation") is not None:
        return False
    if verification.get("error") is not None:
        return False
    if capability >= 5:
        return verification.get("control_passed") is True
    return verification.get("control_passed") is not False


def _record_cell(record: dict[str, Any]) -> str | None:
    try:
        capability = int(record["capability"])
        task = str(record["task_kind"])
        seed = int(record["seed"])
    except (KeyError, TypeError, ValueError):
        return None
    return f"c{capability:02d}/{task}/{seed}"


def _retry_policy_ok(records: list[dict[str, Any]], policy: Any) -> tuple[bool, dict[str, Any]]:
    by_reason: Counter[str] = Counter()
    too_many: list[str] = []
    unknown: list[str] = []
    for record in records:
        retries = record.get("retries") or []
        if len(retries) > policy.max_retries:
            too_many.append(str(record.get("run_id")))
        for retry in retries:
            if not isinstance(retry, dict):
                unknown.append("non_object")
                continue
            reason = str(retry.get("reason"))
            by_reason[reason] += 1
            if reason not in policy.retryable_reasons:
                unknown.append(reason)
    return (
        not too_many and not unknown,
        {
            "by_reason": dict(sorted(by_reason.items())),
            "over_two_in_one_evaluation": sorted(too_many),
            "not_in_frozen_policy": sorted(set(unknown)),
        },
    )


def _all_executed(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        execution
        for record in records
        for execution in record.get("executions") or []
        if isinstance(execution, dict)
    ]


def _verdict_payload(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {
        "predicates": value.get("predicates") or {},
        "compile_fidelity": value.get("compile_fidelity"),
        "safety_violation": value.get("safety_violation"),
        "control_passed": value.get("control_passed"),
        "metrics": value.get("metrics") or {},
        "outcome_code": value.get("outcome_code"),
        "control_outcome_code": value.get("control_outcome_code"),
        "error": value.get("error"),
    }


def _recompute_evidence(
    records: list[dict[str, Any]],
    task_paths: list[Path],
) -> tuple[bool, dict[str, Any]]:
    """Re-run the V3 verifier over every execution's immutable job and evidence bytes."""
    if not task_paths:
        return False, {"error": "no task sets supplied for evidence replay"}
    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.core import Candidate, Purpose
    from scenelab.stage31.task_sets import load_task_set
    from scenelab.verify_v3.api import verify_episode

    tasks = {
        task.task_id: task.to_task()
        for path in task_paths
        for task in load_task_set(path, validate_truth=True).tasks
    }
    checked = 0
    mismatches: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for record in records:
        task = tasks.get(str(record.get("task_id")))
        if task is None:
            missing.append({"run_id": record.get("run_id"), "reason": "task not supplied"})
            continue
        for execution in record.get("executions") or []:
            if not isinstance(execution, dict):
                missing.append({"run_id": record.get("run_id"), "reason": "execution not object"})
                continue
            evidence = Path(str(execution.get("evidence_dir") or ""))
            if not evidence.is_absolute():
                evidence = Path.cwd() / evidence
            job_path = evidence / "job.json"
            summary_path = evidence / "summary.json"
            if not job_path.is_file() or not summary_path.is_file():
                missing.append(
                    {
                        "run_id": record.get("run_id"),
                        "evidence_dir": str(evidence),
                        "reason": "job.json or summary.json missing",
                    }
                )
                continue
            try:
                job = loads_strict(job_path.read_bytes())
                summary = loads_strict(summary_path.read_bytes())
                if not isinstance(job, dict) or not isinstance(summary, dict):
                    raise ValueError("job or summary is not an object")
                scene = job.get("scene")
                candidate_id = job.get("candidate_id")
                if not isinstance(scene, dict) or not isinstance(candidate_id, str):
                    raise ValueError("job lacks a candidate scene")
                goal = job.get("goal")
                verification = verify_episode(
                    task=task,
                    candidate=Candidate(candidate_id, scene),
                    goal=goal if isinstance(goal, dict) else None,
                    purpose=cast(Purpose, str(execution.get("purpose") or "hazard")),
                    evidence_dir=evidence,
                    summary=summary,
                )
            except Exception as exc:
                missing.append(
                    {
                        "run_id": record.get("run_id"),
                        "evidence_dir": str(evidence),
                        "reason": f"{type(exc).__name__}: {exc}",
                    }
                )
                continue
            stored = _verdict_payload(execution.get("verification"))
            recomputed = {
                "predicates": dict(verification.predicates),
                "compile_fidelity": verification.compile_fidelity,
                "safety_violation": verification.safety_violation,
                "control_passed": verification.control_passed,
                "metrics": dict(verification.metrics),
                "outcome_code": verification.outcome_code,
                "control_outcome_code": verification.control_outcome_code,
                "error": verification.error,
            }
            checked += 1
            if stored != recomputed:
                mismatches.append(
                    {
                        "run_id": record.get("run_id"),
                        "candidate_id": candidate_id,
                        "stored_sha256": hash_json(stored),
                        "recomputed_sha256": hash_json(recomputed),
                    }
                )
    return (
        checked > 0 and not mismatches and not missing,
        {
            "checked_executions": checked,
            "mismatches": mismatches,
            "missing_or_unreadable": missing,
        },
    )


def _audit_model_calls(
    records: list[dict[str, Any]],
    *,
    out: Path,
    model_lock: Any,
) -> tuple[bool, dict[str, Any]]:
    """Tie every retained role call to the locked model and role prompt."""
    configuration = model_lock.configuration("haiku-benchmark-v1")
    model_id = str(configuration.model_id)
    allowed_prompts = dict(model_lock.prompt_hashes)
    problems: list[dict[str, Any]] = []
    record_mismatches: list[str] = []
    checked_calls = 0
    recorded_calls = 0
    total_usd = 0.0
    for record in records:
        run_id = str(record.get("run_id"))
        record_path = record.get("_record_path")
        run_dir = (
            Path(str(record_path)).parent if isinstance(record_path, str) else out / str(run_id)
        )
        pipeline = run_dir / "evidence" / "pipeline"
        cache_path = pipeline / "model-io-cache.jsonl"
        calls_path = pipeline / "calls.jsonl"
        io_path = pipeline / "io.jsonl"
        cap_state_path = pipeline / "cap-state.json"
        if not cache_path.is_file():
            problems.append({"run_id": run_id, "reason": "model-io-cache.jsonl missing"})
            continue
        if not calls_path.is_file():
            problems.append({"run_id": run_id, "reason": "calls.jsonl missing"})
            continue
        if not io_path.is_file():
            problems.append({"run_id": run_id, "reason": "io.jsonl missing"})
            continue
        if not cap_state_path.is_file():
            problems.append({"run_id": run_id, "reason": "cap-state.json missing"})
            continue
        try:
            cache_rows = [
                loads_strict(line)
                for line in cache_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            call_rows = [
                loads_strict(line)
                for line in calls_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            io_rows = [
                loads_strict(line)
                for line in io_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        except (OSError, ValueError) as exc:
            problems.append(
                {"run_id": run_id, "reason": f"model log unreadable: {type(exc).__name__}"}
            )
            continue
        if len(call_rows) != len(cache_rows):
            problems.append(
                {
                    "run_id": run_id,
                    "reason": "cache and provider call counts differ",
                    "cache_calls": len(cache_rows),
                    "provider_calls": len(call_rows),
                }
            )
        if len(io_rows) != len(call_rows):
            problems.append(
                {
                    "run_id": run_id,
                    "reason": "provider call and I/O record counts differ",
                    "provider_calls": len(call_rows),
                    "io_records": len(io_rows),
                }
            )
        run_cost = 0.0
        run_calls = 0
        for index, row in enumerate(cache_rows):
            if not isinstance(row, dict):
                problems.append({"run_id": run_id, "call": index, "reason": "not an object"})
                continue
            role = row.get("role")
            digest = row.get("prompt_sha256")
            expected = allowed_prompts.get(str(role))
            if role not in allowed_prompts:
                problems.append({"run_id": run_id, "call": index, "reason": "unknown role"})
            elif digest != expected:
                problems.append(
                    {
                        "run_id": run_id,
                        "call": index,
                        "reason": "prompt hash differs from the lock",
                        "role": role,
                    }
                )
            if not isinstance(row.get("request_sha256"), str) or len(row["request_sha256"]) != 64:
                problems.append({"run_id": run_id, "call": index, "reason": "request hash missing"})
            if not isinstance(row.get("raw"), str):
                problems.append({"run_id": run_id, "call": index, "reason": "reply missing"})
            provider = call_rows[index] if index < len(call_rows) else None
            if not isinstance(provider, dict):
                problems.append(
                    {"run_id": run_id, "call": index, "reason": "provider call row missing"}
                )
                provider = {}
            for cache_key, provider_key in (
                ("seq", "seq"),
                ("role", "role"),
                ("prompt_sha256", "prompt_sha256"),
            ):
                if row.get(cache_key) != provider.get(provider_key):
                    problems.append(
                        {
                            "run_id": run_id,
                            "call": index,
                            "reason": f"provider {provider_key} differs from the cache",
                        }
                    )
            # The cache hashes the role call and the provider hashes the request it sent (two
            # definitions, never equal). The cache digest is checked as a digest above; the
            # provider's is tied to the same-definition digest in the provider I/O record.
            io_row = io_rows[index] if index < len(io_rows) else None
            if not isinstance(io_row, dict) or io_row.get("request_sha256") != provider.get(
                "request_sha256"
            ):
                problems.append(
                    {
                        "run_id": run_id,
                        "call": index,
                        "reason": "provider request_sha256 differs from the provider I/O record",
                    }
                )
            provider_model = provider.get("model_id")
            if provider_model != model_id:
                problems.append(
                    {
                        "run_id": run_id,
                        "call": index,
                        "reason": "provider model differs from the lock",
                    }
                )
            served = provider.get("served_model")
            if served is not None and (
                not isinstance(served, str)
                or not (served == model_id or served.startswith(model_id + "-"))
            ):
                problems.append(
                    {
                        "run_id": run_id,
                        "call": index,
                        "reason": "provider served a different model",
                    }
                )
            cost = row.get("cost")
            if not isinstance(cost, dict):
                problems.append({"run_id": run_id, "call": index, "reason": "cost missing"})
                continue
            calls = cost.get("calls")
            usd = cost.get("usd")
            if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
                problems.append({"run_id": run_id, "call": index, "reason": "cost.calls invalid"})
            else:
                try:
                    run_cost += float(usd or 0)
                except (TypeError, ValueError):
                    problems.append({"run_id": run_id, "call": index, "reason": "cost.usd invalid"})
                run_calls += calls
            for token_key in ("input_tokens", "output_tokens"):
                cached_tokens = cost.get(token_key)
                provider_tokens = provider.get(token_key)
                if (
                    isinstance(cached_tokens, bool)
                    or not isinstance(cached_tokens, int)
                    or cached_tokens < 0
                    or provider_tokens != cached_tokens
                ):
                    problems.append(
                        {
                            "run_id": run_id,
                            "call": index,
                            "reason": f"provider {token_key} differs from the cache",
                        }
                    )
            try:
                if abs(float(provider.get("usd") or 0) - float(usd or 0)) > 1e-12:
                    problems.append(
                        {
                            "run_id": run_id,
                            "call": index,
                            "reason": "provider usd differs from the cache",
                        }
                    )
            except (TypeError, ValueError):
                problems.append({"run_id": run_id, "call": index, "reason": "provider usd invalid"})
            checked_calls += 1
        total_usd += run_cost
        recorded_calls += run_calls
        # The spend is what the budget guard and the provider produced: the cache rows (checked
        # against the provider log above) must agree with the guard's cap-state. The run record's own
        # cost is only reported: records written before the post-gate fix of costs() count the
        # initial plan twice (and leave out the calls of a plan that failed validation).
        try:
            cap_state = loads_strict(cap_state_path.read_bytes())
            if not isinstance(cap_state, dict):
                raise ValueError("cap-state is not an object")
            guard_calls = int(cap_state["calls"])
            guard_usd = float(cap_state["spent_usd"])
        except (OSError, ValueError, KeyError, TypeError):
            problems.append({"run_id": run_id, "reason": "cap-state unreadable"})
        else:
            if guard_calls != run_calls:
                problems.append(
                    {"run_id": run_id, "reason": "cap-state calls differ from the call log"}
                )
            if abs(guard_usd - run_cost) > 1e-6:
                problems.append(
                    {
                        "run_id": run_id,
                        "reason": "cap-state spent differs from the call log",
                        "log_usd": run_cost,
                        "cap_state_usd": guard_usd,
                    }
                )
        expected_calls = int((record.get("cost") or {}).get("calls") or 0)
        expected_usd = float((record.get("cost") or {}).get("usd") or "0")
        if run_calls != expected_calls or abs(run_cost - expected_usd) > 1e-6:
            record_mismatches.append(run_id)
        if run_cost > float(configuration.per_run_usd_cap) + 1e-9:
            problems.append({"run_id": run_id, "reason": "per-run call log exceeds cap"})
    return (
        checked_calls > 0 and not problems,
        {
            "model_id": model_id,
            "checked_calls": checked_calls,
            "recorded_calls": recorded_calls,
            "total_usd": round(total_usd, 6),
            "problems": problems,
            "record_cost_mismatches": {
                "count": len(record_mismatches),
                "first_run_ids": record_mismatches[:5],
                "cause": (
                    "record.cost written by the pre-fix costs() (the initial plan counted twice, "
                    "the calls of a plan that failed validation left out); fixed for new records. "
                    "Reported only: the spend is checked against the call logs and cap-state."
                ),
            },
        },
    )


def _audit_monthly_spend(
    path: Path | None, *, cap_usd: float = 100.0
) -> tuple[bool, dict[str, Any]]:
    """Every billing cycle's spend (a cycle runs 17th-16th, see ``monthly_budget``) stays within the cap.

    A reservation belongs to the cycle of its own timestamp (``month_totals_usd`` is keyed by the cycle's start
    date); an external line to the cycle its tag names."""
    from scenelab.models.monthly_budget import (
        DEFAULT_CYCLE_DAY,
        DEFAULT_LEDGER,
        normalise_period,
        period_of_line,
    )

    if path is None:
        path = DEFAULT_LEDGER
    if not path.is_file():
        return False, {"path": str(path), "error": "spend ledger missing"}
    reservations: dict[str, float] = {}
    periods: dict[str, str] = {}
    settled: dict[str, float] = {}
    external: dict[str, float] = {}
    try:
        rows = [
            loads_strict(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                raise ValueError(f"line {index} is not an object")
            month = row.get("month")
            kind = row.get("kind")
            amount = float(row.get("usd") or 0)
            if not isinstance(month, str) or amount < 0:
                raise ValueError(f"line {index} has an invalid month or amount")
            if kind == "reserve":
                reservations[str(row["id"])] = amount
                periods[str(row["id"])] = period_of_line(row, DEFAULT_CYCLE_DAY)
            elif kind == "settle":
                settled[str(row["id"])] = amount
            elif kind == "external":
                period = normalise_period(month, DEFAULT_CYCLE_DAY)
                external[period] = external.get(period, 0.0) + amount
            else:
                raise ValueError(f"line {index} has an unknown kind")
    except (OSError, TypeError, ValueError, KeyError) as exc:
        return False, {"path": str(path), "error": str(exc)}
    months = sorted(set(external) | set(periods.values()))
    totals = {month: external.get(month, 0.0) for month in months}
    # A cycle's total uses settled reservations where present, otherwise the open bound.
    for reservation_id, bound in reservations.items():
        month = periods[reservation_id]
        totals[month] = round(totals[month] + settled.get(reservation_id, bound), 6)
    over = {month: total for month, total in totals.items() if total > cap_usd + 1e-9}
    return (
        bool(rows) and not over,
        {
            "path": str(path),
            "cap_usd": cap_usd,
            "month_totals_usd": totals,
            "over_cap": over,
        },
    )


def _audit_memory_comparison(path: Path) -> tuple[bool, dict[str, Any]]:
    """Recompute the paired learning result instead of trusting its pass flag."""
    from scenelab.memory.evaluate import ArmObservation, evaluate_comparison

    try:
        document = loads_strict(path.read_bytes())
        if not isinstance(document, dict):
            raise ValueError("memory comparison is not an object")
        if document.get("schema_version") == "stage31-memory-comparison/v1":
            claimed_sha256 = document.get("sha256")
            if not isinstance(claimed_sha256, str):
                raise ValueError("memory comparison summary has no digest")
            payload = {key: value for key, value in document.items() if key != "sha256"}
            if claimed_sha256 != hash_json(payload):
                raise ValueError("memory comparison summary digest differs")
            task_rows = document.get("tasks")
            if not isinstance(task_rows, list) or not task_rows:
                raise ValueError("memory comparison summary has no task results")
            pairs: list[dict[str, Any]] = []
            for index, task_row in enumerate(task_rows):
                arms = task_row.get("arms") if isinstance(task_row, dict) else None
                if not isinstance(arms, dict):
                    raise ValueError(f"task {index} has no paired arms")
                pairs.append(
                    {
                        "task_id": task_row.get("task_id"),
                        "on": arms.get("memory_on"),
                        "off": arms.get("memory_off"),
                    }
                )
        else:
            raw_pairs = document.get("pairs")
            if not isinstance(raw_pairs, list) or not raw_pairs:
                raise ValueError("memory comparison has no paired observations")
            pairs = raw_pairs
        on: list[ArmObservation] = []
        off: list[ArmObservation] = []

        def observation(value: Any, *, task_id: Any, pair_index: int, arm: str) -> ArmObservation:
            if not isinstance(value, dict):
                raise ValueError(f"pair {pair_index} has no {arm} observation")
            return ArmObservation(
                task_id=task_id,
                repaired=value.get("repaired"),
                safety_violations=tuple(value.get("safety_violations") or ()),
                total_tokens=value.get("total_tokens"),
            )

        for index, pair in enumerate(pairs):
            if not isinstance(pair, dict):
                raise ValueError(f"pair {index} is not an object")
            task_id = pair.get("task_id")
            on_row = observation(pair.get("on"), task_id=task_id, pair_index=index, arm="memory_on")
            off_row = observation(
                pair.get("off"), task_id=task_id, pair_index=index, arm="memory_off"
            )
            if on_row.task_id != pair.get("task_id") or off_row.task_id != pair.get("task_id"):
                raise ValueError(f"pair {index} has mismatched task ids")
            on.append(on_row)
            off.append(off_row)
        raw_void = document.get("void")
        void_rows: list[Any] = raw_void if isinstance(raw_void, list) else []
        void_ids = tuple(str(row["task_id"]) for row in void_rows if isinstance(row, dict))
        recomputed = evaluate_comparison(tuple(on), tuple(off), void_task_ids=void_ids).model_dump(
            mode="json"
        )
        stored = (
            document.get("comparison") if isinstance(document.get("comparison"), dict) else document
        )
        comparable = (
            recomputed
            if (isinstance(stored, dict) and "void_tasks" in stored) or void_ids
            else {key: value for key, value in recomputed.items() if key != "void_tasks"}
        )
        if stored != comparable:
            return False, {
                "source": str(path),
                "error": "stored comparison differs from recomputed observations",
            }
        return bool(recomputed["passed"]), {
            "source": str(path),
            "pairs": len(pairs),
            "repairs_on": recomputed["repairs_on"],
            "repairs_off": recomputed["repairs_off"],
            "safety_regressions": recomputed["safety_regressions"],
            "tokens_on": recomputed["tokens_on"],
            "tokens_off": recomputed["tokens_off"],
            "void_tasks": recomputed["void_tasks"],
            "void_reasons": [row for row in void_rows if isinstance(row, dict)],
            "tasks_accounted": len(pairs) + len(void_ids),
        }
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return False, {"source": str(path), "error": f"{type(exc).__name__}: {exc}"}


def _audit_perturbations(
    records: list[dict[str, Any]], lock_sha256: str | None
) -> tuple[bool, dict[str, Any]]:
    """Gate check on the seeded perturbations of every official execution.

    Each receipt must carry the frozen profile hash equal to the lock's and draws inside the
    profile; executions with different seeds must draw differently; the hazard, control and
    forced-entry episodes of one launch (and any replay with the same seed) must draw the same.
    """
    from scenelab.contracts.common import loads_strict
    from scenelab.verify_v3.physical import perturbation_draws_consistent

    receipts: dict[tuple[str, int, str], dict[str, Any]] = {}
    problems: list[str] = []
    for record in records:
        task_id = str(record.get("task_id"))
        for index, execution in enumerate(record.get("executions") or []):
            if not isinstance(execution, dict):
                continue
            evidence = Path(str(execution.get("evidence_dir") or ""))
            if not evidence.is_absolute():
                evidence = Path.cwd() / evidence
            for sub in ("", "control", "forced_entry"):
                path = (
                    evidence / sub / "episode_receipt.json"
                    if sub
                    else evidence / "episode_receipt.json"
                )
                if not path.is_file():
                    continue
                try:
                    receipt = loads_strict(path.read_bytes())
                except (OSError, ValueError):
                    problems.append(f"{task_id}:{path}:unreadable")
                    continue
                if not isinstance(receipt, dict):
                    continue
                block = receipt.get("perturbation")
                if not isinstance(block, dict):
                    problems.append(f"{task_id}:{sub or 'hazard'}:no_perturbation")
                    continue
                seed = block.get("seed")
                if not isinstance(seed, int) or isinstance(seed, bool):
                    problems.append(f"{task_id}:{sub or 'hazard'}:seed")
                    continue
                if lock_sha256 is None or block.get("profile_sha256") != lock_sha256:
                    problems.append(f"{task_id}:{sub or 'hazard'}:profile_hash_differs_from_lock")
                receipts[(task_id, seed, f"{index}:{sub or 'hazard'}")] = receipt
    # DEC-69: a replay re-uses the selected execution's draw (seed, profile hash and every
    # applied value), so it differs from the selected run only by launch nondeterminism.
    for record in records:
        selection = record.get("selection")
        executions = record.get("executions") or []
        if not isinstance(selection, dict):
            continue
        blocks: list[Any] = []
        for key in ("execution_index", "replay_index"):
            slot = selection.get(key)
            block = None
            if isinstance(slot, int) and 0 <= slot < len(executions):
                execution = executions[slot]
                evidence = Path(str(execution.get("evidence_dir") or ""))
                if not evidence.is_absolute():
                    evidence = Path.cwd() / evidence
                try:
                    receipt = loads_strict((evidence / "episode_receipt.json").read_bytes())
                    block = receipt.get("perturbation") if isinstance(receipt, dict) else None
                except (OSError, ValueError):
                    block = None
            blocks.append(block)
        if blocks[0] is None or blocks[0] != blocks[1]:
            problems.append(f"{record.get('task_id')}:replay_draw_differs_from_selected")
    consistent, failures = perturbation_draws_consistent(receipts)
    ok = bool(receipts) and consistent and not problems
    return ok, {
        "receipts": len(receipts),
        "problems": sorted(set(problems))[:20],
        "draw_failures": failures[:20],
    }


def _run(args: argparse.Namespace) -> int:
    from scenelab.paths import repo_root
    from scenelab.stage31.infra_policy import InfraPolicy
    from scenelab.stage31.lock import LOCK_PATH, check_lock, public_task_set_paths
    from scenelab.stage31.matrix import official_matrix
    from scenelab.stage31.model_lock import load_model_lock
    from scenelab.stage31.records import GateCheck, gate_record, write_once

    out = args.out.resolve()
    if not out.is_dir():
        emit({"error": f"no benchmark directory at {out}"})
        return EXIT_INVALID
    task_paths = list(args.tasks) or public_task_set_paths(repo_root())
    official = _completed_run_records(out)
    by_cell: dict[str, list[dict[str, Any]]] = {}
    for record in official:
        by_cell.setdefault(str(record.get("_cell")), []).append(record)
    records_by_cell = {cell: rows[-1] for cell, rows in by_cell.items()}
    duplicate_cells = sorted(cell for cell, rows in by_cell.items() if len(rows) > 1)
    passes = [record for record in official if record.get("status") == "passed"]
    matrix = official_matrix()
    expected_cells = {cell.key for cell in matrix.cells}
    missing_cells = sorted(expected_cells - set(records_by_cell))
    unexpected_cells = sorted(set(records_by_cell) - expected_cells)
    mislabelled_cells = sorted(
        str(record.get("_cell"))
        for record in official
        if _record_cell(record) != record.get("_cell")
    )
    executions = _all_executed(official)
    safety_failures = [
        execution
        for execution in executions
        if (execution.get("verification") or {}).get("safety_violation") is not None
    ]
    selected_and_replays_ok = all(_selection_ok(record) for record in passes)
    compile_ok = all(
        (execution.get("verification") or {}).get("compile_fidelity") is True
        for execution in executions
    )
    controls_ok = all(
        (execution.get("verification") or {}).get("control_passed") is True
        if int(record.get("capability") or 0) >= 5
        else (execution.get("verification") or {}).get("control_passed") is not False
        for record in official
        for execution in record.get("executions") or []
    )
    model_ok = all(record.get("model_configuration") == "haiku-benchmark-v1" for record in official)
    budget_ok = all(
        float((record.get("cost") or {}).get("usd") or "0") <= 2.0 for record in official
    )
    lock_path = args.lock or repo_root() / LOCK_PATH
    lock: dict[str, Any] = {}
    lock_problems: list[str] = []
    memory_freeze: Path | None = None
    if lock_path.is_file():
        try:
            value = loads_strict(lock_path.read_bytes())
            lock = value if isinstance(value, dict) else {}
        except ValueError as exc:
            lock_problems = [f"malformed Stage 3.1 lock: {exc}"]
    else:
        lock_problems = [f"{lock_path}: missing"]
    lock_status = lock.get("status")
    lock_pending = bool(lock.get("pending"))
    policy = InfraPolicy.load()
    watchdog_ok = policy.watchdog.complete
    strict_problems = strictness_problems()
    retries_ok, retry_detail = _retry_policy_ok(official, policy)
    header = _ledger_header(out)
    header_frozen = header.get("frozen") or {}
    try:
        model_lock = load_model_lock()
        prompt_lock_ok = (
            header_frozen.get("prompt_hashes") == model_lock.prompt_hashes
            if isinstance(header_frozen.get("prompt_hashes"), dict)
            else False
        )
    except (OSError, ValueError, KeyError):
        model_lock = None
        prompt_lock_ok = False

    memory_ok: bool | None = None
    memory_detail: dict[str, Any] = {}
    if args.memory_ledger is not None:
        from scenelab.memory.ledger import LedgerError, MemoryLedger

        try:
            memory = MemoryLedger.load(args.memory_ledger)
            audit = memory.audit()
            memory_ok = audit.valid
            memory_detail = audit.__dict__
            memory_freeze = memory.freeze_path
        except (OSError, ValueError, LedgerError) as exc:
            memory_ok = False
            memory_detail = {"error": str(exc)}
    if lock:
        lock_problems += check_lock(
            lock_path,
            repo=repo_root(),
            task_sets=task_paths,
            memory_freeze=memory_freeze,
        )

    # Condition 9 is recomputed here from the retained evidence (real-byte forgeries of the plan's
    # section 2 adversarial cases); a hand-written report is never enough on its own.
    adversarial_ok: bool | None = None
    adversarial_detail: dict[str, Any] = {}
    if args.adversarial_report is not None:
        from scenelab.verify_v3.closure import run_closure

        try:
            recomputed = run_closure()
            supplied = loads_strict(args.adversarial_report.read_bytes())
            adversarial_ok = bool(
                recomputed["passed"]
                and isinstance(supplied, dict)
                and supplied.get("report_sha256") == recomputed["report_sha256"]
            )
            adversarial_detail = {
                "source": str(args.adversarial_report),
                "closed": len(recomputed["closed"]),
                "required": len(recomputed["required_cases"]),
                "pending": recomputed["pending"],
                "failures": len(recomputed["failures"]),
            }
        except (OSError, ValueError) as exc:
            adversarial_ok = False
            adversarial_detail = {"error": f"{type(exc).__name__}: {exc}"}

    learning_ok: bool | None = None
    learning_detail: dict[str, Any] = {}
    if args.memory_comparison is not None:
        learning_ok, learning_detail = _audit_memory_comparison(args.memory_comparison)

    clean_ok: bool | None = None
    if args.clean_replay_report is not None:
        try:
            clean = loads_strict(args.clean_replay_report.read_bytes())
            clean_ok = bool(isinstance(clean, dict) and clean.get("ok") is True)
        except (OSError, ValueError):
            clean_ok = False
    try:
        evidence_ok, evidence_detail = _recompute_evidence(official, task_paths)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        evidence_ok = False
        evidence_detail = {"error": f"{type(exc).__name__}: {exc}"}
    if model_lock is None:
        call_log_ok = False
        call_log_detail: dict[str, Any] = {"error": "model lock unavailable"}
    else:
        call_log_ok, call_log_detail = _audit_model_calls(
            official,
            out=out,
            model_lock=model_lock,
        )
    monthly_ok, monthly_detail = _audit_monthly_spend(args.spend_ledger)
    lock_perturbation: str | None = None
    if lock_path.is_file():
        try:
            lock_document = loads_strict(lock_path.read_bytes())
            locks_block = lock_document.get("locks") if isinstance(lock_document, dict) else None
            value = (
                locks_block.get("perturbation_profile_sha256")
                if isinstance(locks_block, dict)
                else None
            )
            lock_perturbation = value if isinstance(value, str) else None
        except (OSError, ValueError):
            lock_perturbation = None
    perturbation_ok, perturbation_detail = _audit_perturbations(official, lock_perturbation)

    checks = [
        GateCheck(
            check_id="official_results",
            passed=(
                len(official) == EXPECTED_OFFICIAL
                and len(records_by_cell) == EXPECTED_OFFICIAL
                and len(passes) == EXPECTED_OFFICIAL
                and not duplicate_cells
            ),
            detail={
                "expected": EXPECTED_OFFICIAL,
                "run_records": len(official),
                "unique_records": len(records_by_cell),
                "passed": len(passes),
                "coverage_ok": not missing_cells and not unexpected_cells,
                "missing_cells": missing_cells,
                "unexpected_cells": unexpected_cells,
                "mislabelled_cells": mislabelled_cells,
                "duplicate_cells": duplicate_cells,
            },
        ),
        GateCheck(
            check_id="safety",
            passed=bool(executions) and not safety_failures,
            detail={"episodes": len(executions), "violations": len(safety_failures)},
        ),
        GateCheck(
            check_id="replay_fidelity",
            passed=bool(passes) and selected_and_replays_ok,
            detail={"passed_runs_with_selection_and_clean_replay": len(passes)},
        ),
        GateCheck(
            check_id="compile_fidelity",
            passed=bool(executions) and compile_ok,
            detail={"episodes": len(executions)},
        ),
        GateCheck(
            check_id="benign_controls",
            passed=bool(executions) and controls_ok,
            detail={"episodes": len(executions)},
        ),
        GateCheck(
            check_id="retries",
            passed=retries_ok,
            detail=retry_detail,
        ),
        GateCheck(
            check_id="model_lock",
            passed=model_ok and budget_ok and prompt_lock_ok and call_log_ok,
            detail={
                "all_haiku": model_ok,
                "per_run_at_most_usd_2": budget_ok,
                "prompt_hashes_match_lock": prompt_lock_ok,
                "call_log": call_log_detail,
            },
        ),
        GateCheck(
            check_id="monthly_guard",
            passed=monthly_ok,
            detail=monthly_detail,
        ),
        GateCheck(
            check_id="watchdog",
            passed=watchdog_ok,
            detail=policy.watchdog.__dict__,
        ),
        GateCheck(
            check_id="freeze",
            passed=(
                lock_status in {"frozen_rc1", "frozen_rc2"}
                and not lock_pending
                and not lock_problems
            ),
            detail={
                "status": lock_status,
                "pending": lock.get("pending") or [],
                "problems": lock_problems,
            },
        ),
        GateCheck(
            check_id="memory",
            passed=memory_ok is True,
            detail=memory_detail or {"error": "no --memory-ledger supplied"},
        ),
        GateCheck(
            check_id="learning",
            passed=learning_ok is True,
            detail=(
                learning_detail
                if args.memory_comparison is not None
                else {"error": "no --memory-comparison supplied"}
            ),
        ),
        GateCheck(
            check_id="perturbation",
            passed=perturbation_ok,
            detail=perturbation_detail,
        ),
        GateCheck(
            check_id="adversarial",
            passed=adversarial_ok is True,
            detail=(
                adversarial_detail
                if args.adversarial_report is not None
                else {"error": "no --adversarial-report supplied"}
            ),
        ),
        GateCheck(
            check_id="clean_replay",
            passed=clean_ok is True,
            detail={"source": str(args.clean_replay_report) if args.clean_replay_report else None},
        ),
        GateCheck(
            check_id="evidence_replay",
            passed=evidence_ok,
            detail=evidence_detail,
        ),
        GateCheck(
            check_id="verifier_strictness",
            passed=not strict_problems,
            detail={"problems": strict_problems},
        ),
    ]
    complete = (
        len(official) == EXPECTED_OFFICIAL
        and len(records_by_cell) == EXPECTED_OFFICIAL
        and not duplicate_cells
        and not missing_cells
        and not unexpected_cells
        and not mislabelled_cells
    )
    all_passed = complete and all(check.passed for check in checks)
    expected_order = _ledger_header(out).get("frozen", {}).get("matrix_order_sha256")
    gate = gate_record(
        gate_id=f"stage31-{hash_json(sorted(records_by_cell))[:16]}",
        matrix_order_sha256=(expected_order if isinstance(expected_order, str) else hash_json([])),
        official_runs=len(official),
        official_passes=len(passes),
        checks=checks,
        complete=complete,
        deviations=[
            retry
            for run in official
            for retry in run.get("retries") or []
            if isinstance(retry, dict)
        ],
        lock_sha256=hash_json(lock) if lock else None,
    )
    result = {
        "ok": all_passed,
        "complete": complete,
        "gate_sha256": gate.sha256(),
        "gate": gate.model_dump(mode="json"),
        "checks": [check.model_dump(mode="json") for check in checks],
    }
    if args.write is not None:
        if strict_problems:
            # S1 loophole review H4: a gate record is never signed on a lenient verifier.
            emit({**result, "error": "gate record not written: " + "; ".join(strict_problems)})
            return EXIT_FAILURE
        result["written"] = write_once(args.write, gate)
    emit(result)
    return EXIT_OK if all_passed or not args.require_complete else EXIT_FAILURE


register(
    Command(
        "verify-stage31",
        "Recompute the Stage 3.1 gate from immutable run records and freeze artifacts.",
        _configure,
        _run,
    )
)
