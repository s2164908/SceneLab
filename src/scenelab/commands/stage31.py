"""``scenelab stage31``: demo, benchmark, rehearsal, references and calibration."""

from __future__ import annotations

import argparse
import importlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


# Worker-usage log lane for this branch's site runs (the BenchmarkRunner default is "stage31").
SITE_LANE = "isarc27-lane-c"


def _file_sha256(path: Path) -> str:
    from scenelab.contracts.common import sha256_hex

    return sha256_hex(path.read_bytes())


def _read_memory_block(path: Path | None) -> str:
    if path is None:
        return ""
    raw = path.read_bytes()
    from scenelab.memory.inject import MAX_BLOCK_BYTES

    if len(raw) > MAX_BLOCK_BYTES:
        raise ValueError(
            f"the rendered memory block is {len(raw)} UTF-8 bytes; "
            f"the frozen maximum is {MAX_BLOCK_BYTES}"
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("the rendered memory block is not valid UTF-8") from exc


def _load_verifier(spec: str) -> Any:
    module_name, separator, function_name = spec.partition(":")
    if not separator:
        raise ValueError("--verifier-factory must be MODULE:FUNCTION")
    function = getattr(importlib.import_module(module_name), function_name, None)
    if not callable(function):
        raise ValueError(f"{spec}: no callable verifier factory")
    return function()


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--tasks",
        type=Path,
        action="append",
        required=True,
        help="a Stage 3.1 task-set JSON; repeat for C and the variant sets",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="raw run directory (the resumable ledger and run records)",
    )
    parser.add_argument(
        "--budget-usd",
        type=float,
        required=True,
        help="hard per-evaluation worst-case cap; it cannot exceed the model configuration's cap",
    )
    parser.add_argument("--max-evaluations", type=int, default=None)
    parser.add_argument(
        "--verifier-factory",
        default="scenelab.stage31.verifier:make_verifier",
        help="MODULE:FUNCTION returning the V3 evidence verifier",
    )
    parser.add_argument(
        "--memory-block",
        type=Path,
        default=None,
        help="the frozen rendered memory block (empty or absent means memory-off)",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="validate inputs, matrix coverage and the model lock; call no model and launch no Unity",
    )


def _demo_media(args: argparse.Namespace) -> Path | None:
    from scenelab.stage31.demo_media import demo_media_directory

    return demo_media_directory(
        args.out, getattr(args, "media_dir", None), disabled=getattr(args, "no_media", False)
    )


_PHYSICS_LOCK_HELP = (
    "WP7 rerun: evolution may not change physics parameters; they are put back to the parent's values "
    "and every deviation is logged to <run>/evidence/pipeline/physics_lock.jsonl"
)


def _configure(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="action", required=True)
    benchmark = sub.add_parser("benchmark", help="run the official 81-cell matrix")
    _common(benchmark)
    benchmark.add_argument("--config", default="haiku-benchmark-v1")
    benchmark.add_argument("--physics-lock", action="store_true", help=_PHYSICS_LOCK_HELP)
    site = sub.add_parser("site", help="run the ISARC 2027 construction-site matrix (27 cells)")
    _common(site)
    site.add_argument("--config", default="haiku-benchmark-v1")
    site.add_argument("--physics-lock", action="store_true", help=_PHYSICS_LOCK_HELP)
    site.add_argument(
        "--dev",
        action="store_true",
        help="run the three-cell development matrix (WD tasks, seed 11) instead of the 27 counted cells",
    )
    site.add_argument(
        "--kinds",
        nargs="+",
        default=None,
        metavar="KIND",
        help="site task kinds to run (default: W1 W2 W3), e.g. W4 W5 ... W10; not with --dev",
    )
    site.add_argument(
        "--capabilities",
        nargs="+",
        type=int,
        default=None,
        metavar="N",
        help="capabilities to run (default: 2 5 8)",
    )
    rehearse = sub.add_parser("rehearse", help="run the sealed rehearsal matrix")
    _common(rehearse)
    rehearse.add_argument("--config", default="haiku-benchmark-v1")
    reference = sub.add_parser("reference", help="run the Opus reference tasks")
    _common(reference)
    reference.add_argument("--config", default="opus-reference-v1")
    reference.add_argument("--capability", type=int, action="append", default=[])
    reference.add_argument("--attempts", type=int, choices=(1, 2), default=2)
    reference.add_argument(
        "--attempt-guard-usd",
        type=float,
        default=None,
        help="stop spending on one attempt (its three seed evaluations together) at this much; "
        "each evaluation is also bounded by --budget-usd",
    )
    calibrate = sub.add_parser("calibrate", help="run calibration under both configurations")
    _common(calibrate)
    demo = sub.add_parser("demo", help="run the feature-complete demo")
    _common(demo)
    demo.add_argument("--config", default="haiku-benchmark-v1")
    demo.add_argument(
        "--media-dir",
        type=Path,
        default=None,
        help="DEC-114: where the demo episodes' frames and playable GIFs go (default /data/scenelab-tmp/demo-media/<out name>)",
    )
    demo.add_argument(
        "--no-media",
        action="store_true",
        help="DEC-114: do not ask Unity for episode frames",
    )
    demo.add_argument(
        "--supporting-only",
        action="store_true",
        help="run only the two scripted Unity items (humanoid fall, crate collision): no model calls",
    )
    mev = sub.add_parser("mev", help="run the paired memory-evaluation comparison")
    _common(mev)
    mev.add_argument("--config", default="haiku-benchmark-v1")
    mev.add_argument("--seed", type=int, default=11)
    mev.add_argument(
        "--memory-ledger",
        type=Path,
        default=None,
        help="a frozen, audited Stage 3.1 memory ledger for per-task retrieval",
    )
    mev.add_argument("--retrieval-threshold", type=float, default=0.45)
    mev.add_argument(
        "--memory-bound",
        choices=("tokens", "bytes"),
        default="tokens",
        help=(
            "bound the memory block at 600 tokens of the model's own tokenizer (default; a failed count falls back to"
            " the 600-byte bound and is recorded) or at 600 bytes (offline)"
        ),
    )
    mev.add_argument(
        "--require-complete",
        action="store_true",
        help="require the frozen 18-task comparison before reporting a pass",
    )


def _load_common(args: argparse.Namespace) -> tuple[Any, Any, dict[str, Any]]:
    from scenelab.stage31.infra_policy import InfraPolicy
    from scenelab.stage31.model_lock import check_model_lock, load_model_lock
    from scenelab.stage31.prompts import prompt_hashes
    from scenelab.stage31.task_sets import load_task_set

    task_sets = [load_task_set(path, validate_truth=not args.validate_only) for path in args.tasks]
    problems = check_model_lock()
    if problems:
        raise ValueError("; ".join(problems))
    lock = load_model_lock()
    policy = InfraPolicy.load()
    # The two scripted supporting demo items make no model call and no benchmark claim; they may run
    # before the K2 watchdog is derived (the suite then runs under its own 2700 s outer timeout).
    if not args.validate_only and not getattr(args, "supporting_only", False):
        policy.require_calibrated()
    current_prompts = prompt_hashes()
    if lock.prompt_hashes != current_prompts:
        raise ValueError("the Stage 3.1 prompt hashes differ from the model lock")
    task_digest = __import__("scenelab.contracts.common", fromlist=["hash_json"]).hash_json(
        [task_set.sha256() for task_set in task_sets]
    )
    return (
        policy,
        lock,
        {
            "task_sets": task_sets,
            "model_lock": lock,
            "prompt_hashes": current_prompts,
            "task_set_sha256": task_digest,
        },
    )


def _load_inputs(args: argparse.Namespace) -> tuple[Any, Any, Any, dict[str, Any]]:
    from scenelab.stage31.matrix import official_matrix, rehearsal_matrix, site_matrix
    from scenelab.stage31.task_sets import resolver_for

    if args.action == "site":
        if args.kinds is not None and args.dev:
            raise ValueError("--kinds cannot be combined with --dev")
        matrix = site_matrix(dev=args.dev, kinds=args.kinds, capabilities=args.capabilities)
    else:
        matrix = official_matrix() if args.action == "benchmark" else rehearsal_matrix()
    if not args.validate_only:
        from scenelab.verify_v3.strictness import require_strict

        # S1 loophole review H4: no official or rehearsal run on a lenient verifier.
        require_strict(f"the {args.action} run")
    policy, lock, loaded = _load_common(args)
    resolver = resolver_for(loaded["task_sets"], matrix)
    lock.configuration(args.config)
    return matrix, resolver, policy, loaded


def _order_by_capability(tasks: list[Any], capabilities: list[int]) -> list[Any]:
    """The tasks in the order the --capability flags name them; with none given, the task set's order."""
    if not capabilities:
        return list(tasks)
    rank = {capability: index for index, capability in enumerate(capabilities)}
    return sorted(tasks, key=lambda task: rank.get(task.capability, len(rank)))


def _evaluation_budget(budget_usd: float, guard_usd: float | None, spent: Decimal) -> float:
    """What one evaluation may spend: its own cap, or what is left of the attempt guard if that is less."""
    if guard_usd is None:
        return budget_usd
    return max(0.0, min(budget_usd, guard_usd - float(spent)))


def _reference_run(
    args: argparse.Namespace,
    *,
    lock: Any,
    loaded: dict[str, Any],
    policy: Any,
) -> int:
    from scenelab.contracts.common import hash_json
    from scenelab.paths import repo_root
    from scenelab.stage31.factory import build_pipeline
    from scenelab.stage31.model_lock import MODEL_LOCK_PATH
    from scenelab.stage31.pool_guard import PooledSpendGuard
    from scenelab.stage31.records import run_record, write_once
    from scenelab.stage31.reference import REFERENCE_SEEDS, validate_reference

    tasks = [
        task for task_set in loaded["task_sets"] for task in task_set.tasks if task.task_kind == "C"
    ]
    if args.capability:
        wanted = set(args.capability)
        tasks = _order_by_capability(
            [task for task in tasks if task.capability in wanted], args.capability
        )
    if not tasks:
        emit({"error": "no canonical reference tasks matched"})
        return EXIT_INVALID
    if len({task.capability for task in tasks}) != len(tasks):
        emit({"error": "reference input contains more than one canonical task per capability"})
        return EXIT_INVALID

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    ledger_path = out / "ledger.jsonl"
    header = {
        "type": "header",
        "schema_version": "stage31-reference-ledger/v1",
        "frozen": {
            "configuration": args.config,
            "task_set_sha256": loaded["task_set_sha256"],
            "model_lock_sha256": _file_sha256(repo_root() / MODEL_LOCK_PATH),
            "infra_policy_sha256": policy.sha256(),
            "seeds": list(REFERENCE_SEEDS),
            "attempts": args.attempts,
            **(
                {"attempt_guard_usd": args.attempt_guard_usd}
                if args.attempt_guard_usd is not None
                else {}
            ),
        },
    }
    if ledger_path.exists():
        existing = json.loads(ledger_path.read_text(encoding="utf-8").splitlines()[0])
        if existing.get("frozen") != header["frozen"]:
            emit({"error": "reference ledger inputs differ; use a new --out directory"})
            return EXIT_INVALID
    else:
        ledger_path.write_text(json.dumps(header, sort_keys=True) + "\n", encoding="utf-8")

    guard = PooledSpendGuard.from_env()
    completed = 0
    valid: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    for task in tasks:
        accepted: dict[str, Any] | None = None
        for attempt in range(1, args.attempts + 1):
            attempt_dir = out / "references" / task.task_id / f"attempt-{attempt}"
            evaluations: dict[int, Any] = {}
            executor: Any = None
            attention: Any = None
            spent = Decimal("0")
            guard_hit = False
            for seed in REFERENCE_SEEDS:
                if args.attempt_guard_usd is not None and float(spent) >= args.attempt_guard_usd:
                    guard_hit = True
                    break
                run_id = f"{task.task_id}-{seed}-attempt-{attempt}"
                seed_dir = attempt_dir / f"seed-{seed}"
                bundle = build_pipeline(
                    run_dir=seed_dir / "pipeline",
                    verifier=_load_verifier(args.verifier_factory),
                    configuration_id=args.config,
                    budget_usd=_evaluation_budget(args.budget_usd, args.attempt_guard_usd, spent),
                    policy=policy,
                    memory_block="",
                    monthly_guard=guard,
                )
                result = bundle.runner.evaluate(
                    task.to_task(),
                    seed,
                    evidence_root=str(seed_dir / "evidence"),
                    run_id=run_id,
                )
                evaluations[seed] = result
                spent += Decimal(str(result.cost.usd))
                if seed == REFERENCE_SEEDS[0]:
                    executor = bundle.runner.executor
                record = run_record(
                    result,
                    run_id=run_id,
                    matrix="reference",
                    model_configuration=args.config,
                    memory_enabled=False,
                    code_sha256=None,
                    template_sha256=None,
                )
                record_sha = write_once(seed_dir / "record.json", record)
                with ledger_path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "type": "attempt",
                                "kind": "seed_evaluation",
                                "task_id": task.task_id,
                                "capability": task.capability,
                                "seed": seed,
                                "attempt": attempt,
                                "status": result.status,
                                "run_id": run_id,
                                "record": str(seed_dir / "record.json"),
                                "record_sha256": record_sha,
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                completed += 1
                if args.max_evaluations is not None and completed >= args.max_evaluations:
                    emit(
                        {
                            "action": "reference",
                            "completed": completed,
                            "valid": valid,
                            "invalid": invalid,
                            "stopped_at": "max-evaluations",
                            "out": str(out),
                        }
                    )
                    return EXIT_FAILURE
                if result.status == "attention":
                    attention = result.reason
                    break
            if attention is not None:
                emit({"attention": attention, "task_id": task.task_id, "out": str(out)})
                return EXIT_FAILURE
            if guard_hit:
                with ledger_path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "type": "attempt",
                                "kind": "reference",
                                "task_id": task.task_id,
                                "capability": task.capability,
                                "attempt": attempt,
                                "status": "failed",
                                "reason": "attempt_guard_exceeded",
                                "spent_usd": str(spent),
                                "attempt_guard_usd": args.attempt_guard_usd,
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                continue
            if executor is None:
                emit({"attention": "seed 11 produced no executor", "out": str(out)})
                return EXIT_FAILURE
            validation = validate_reference(
                task=task.to_task(),
                evaluations=evaluations,
                executor=executor,
                evidence_root=attempt_dir / "fresh",
            )
            reference_row = {
                "task_id": task.task_id,
                "capability": task.capability,
                "attempt": attempt,
                **validation.as_json(),
            }
            reference_path = attempt_dir / "reference.json"
            reference_bytes = (
                json.dumps(reference_row, indent=2, sort_keys=True, allow_nan=False) + "\n"
            ).encode()
            if reference_path.is_file():
                if reference_path.read_bytes() != reference_bytes:
                    emit({"error": f"{reference_path} already has different bytes"})
                    return EXIT_INVALID
            else:
                reference_path.parent.mkdir(parents=True, exist_ok=True)
                reference_path.write_bytes(reference_bytes)
            with ledger_path.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "type": "attempt",
                            "kind": "reference",
                            "task_id": task.task_id,
                            "capability": task.capability,
                            "attempt": attempt,
                            "status": "passed" if validation.passed else "failed",
                            "reference": str(reference_path),
                            "reference_sha256": hash_json(reference_row),
                        },
                        sort_keys=True,
                    )
                    + "\n"
                )
            if validation.passed:
                accepted = {
                    "task_id": task.task_id,
                    "capability": task.capability,
                    "attempt": attempt,
                    "tau": validation.tau,
                    "reference": str(reference_path),
                }
                break
        if accepted is None:
            invalid.append(
                {
                    "task_id": task.task_id,
                    "capability": task.capability,
                    "attempts": args.attempts,
                }
            )
        else:
            valid.append(accepted)
    emit(
        {
            "action": "reference",
            "completed": completed,
            "valid": valid,
            "invalid": invalid,
            "out": str(out),
        }
    )
    return EXIT_OK if not invalid else EXIT_FAILURE


def _single_run(args: argparse.Namespace) -> int:
    from scenelab.contracts.common import hash_json, loads_strict
    from scenelab.paths import repo_root
    from scenelab.stage31.demo import (
        ALL_DEMO_ITEMS,
        DemoOutcome,
        build_demo_report,
        outcomes_from_capability_records,
        unsupported_prompt_suite,
    )
    from scenelab.stage31.factory import build_pipeline
    from scenelab.stage31.model_lock import MODEL_LOCK_PATH
    from scenelab.stage31.records import run_record, write_once

    try:
        policy, lock, loaded = _load_common(args)
    except (OSError, ValueError, KeyError, ImportError) as exc:
        emit({"error": f"Stage 3.1 inputs are invalid: {exc}"})
        return EXIT_INVALID
    if args.action == "demo" or args.action == "reference":
        configs = [args.config]
    else:
        configs = ["opus-reference-v1", "haiku-benchmark-v1"]
    try:
        for configuration_id in configs:
            lock.require_operator_verified(configuration_id)
    except (KeyError, ValueError) as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    if args.action == "demo" and args.supporting_only:
        if args.validate_only:
            emit(
                {
                    "action": "demo",
                    "supporting_only": True,
                    "task_set_sha256": loaded["task_set_sha256"],
                    "watchdog": policy.watchdog.status,
                }
            )
            return EXIT_OK
        from scenelab.stage31.demo_support import run_supporting_demos

        support = run_supporting_demos(
            args.out.resolve() / "supporting",
            policy,
            media_dir=_demo_media(args),
        )
        emit(
            {
                "action": "demo",
                "supporting": {k: v.model_dump(mode="json") for k, v in support.items()},
            }
        )
        return EXIT_OK if all(v.status == "passed" for v in support.values()) else EXIT_FAILURE

    tasks = [task for task_set in loaded["task_sets"] for task in task_set.tasks]
    if args.action in {"reference", "calibrate"}:
        tasks = [task for task in tasks if task.task_kind == "C"]
    if args.action == "demo":
        tasks = [task for task in tasks if task.task_kind == "C"]
    if args.action == "reference" and args.capability:
        wanted = set(args.capability)
        tasks = [task for task in tasks if task.capability in wanted]
    if not tasks:
        emit({"error": "no matching tasks"})
        return EXIT_INVALID
    if args.action in {"reference", "calibrate"}:
        duplicates = sorted(
            task.capability
            for task in tasks
            if sum(t.capability == task.capability for t in tasks) > 1
        )
        if set(duplicates):
            emit(
                {
                    "error": f"more than one canonical task for capabilities {sorted(set(duplicates))}"
                }
            )
            return EXIT_INVALID
    if args.validate_only:
        emit(
            {
                "action": args.action,
                "tasks": len(tasks),
                "configurations": configs,
                "task_set_sha256": loaded["task_set_sha256"],
                "watchdog": policy.watchdog.status,
                **({"demo_items": len(ALL_DEMO_ITEMS)} if args.action == "demo" else {}),
            }
        )
        return EXIT_OK
    if args.action == "reference":
        return _reference_run(args, lock=lock, loaded=loaded, policy=policy)

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    ledger_path = out / "ledger.jsonl"
    header = {
        "type": "header",
        "schema_version": "stage31-single-ledger/v1",
        "frozen": {
            "action": args.action,
            "task_set_sha256": loaded["task_set_sha256"],
            "configurations": configs,
            "model_lock_sha256": _file_sha256(repo_root() / MODEL_LOCK_PATH),
            "infra_policy_sha256": policy.sha256(),
        },
    }
    if ledger_path.exists():
        existing = loads_strict(ledger_path.read_text().splitlines()[0])
        if existing.get("frozen") != header["frozen"]:
            emit({"error": "single-run ledger inputs differ; use a new --out directory"})
            return EXIT_INVALID
    else:
        ledger_path.write_text(json.dumps(header, sort_keys=True) + "\n", encoding="utf-8")
    try:
        memory_block = _read_memory_block(args.memory_block)
    except (OSError, ValueError) as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    completed = 0
    passed = 0
    demo_records: dict[int, dict[str, Any]] = {}
    for configuration_id in configs:
        for task in tasks:
            attempts = args.attempts if args.action == "reference" else 1
            for attempt in range(1, attempts + 1):
                run_id = f"s31-{hash_json({'action': args.action, 'task': task.task_id, 'config': configuration_id, 'attempt': attempt})[:20]}"
                run_dir = out / "runs" / run_id
                record_path = run_dir / "record.json"
                if record_path.is_file():
                    record = loads_strict(record_path.read_bytes())
                    if args.action == "demo":
                        demo_records[task.capability] = {
                            **record,
                            "record_path": str(record_path),
                        }
                    if record.get("status") == "passed":
                        passed += 1
                        completed += 1
                        break
                    continue
                evidence = run_dir / "evidence"
                bundle = build_pipeline(
                    run_dir=evidence / "pipeline",
                    verifier=_load_verifier(args.verifier_factory),
                    configuration_id=configuration_id,
                    budget_usd=args.budget_usd,
                    policy=policy,
                    memory_block="" if args.action == "calibrate" else memory_block,
                    capture=args.action == "demo",
                    demo_media_dir=_demo_media(args) if args.action == "demo" else None,
                )
                eval_task = task.to_task()
                result = bundle.runner.evaluate(
                    eval_task,
                    seed=11,
                    evidence_root=str(evidence),
                    run_id=run_id,
                )
                record = run_record(
                    result,
                    run_id=run_id,
                    matrix="demo" if args.action == "demo" else "calibration",
                    model_configuration=configuration_id,
                    memory_enabled=bool(memory_block) and args.action != "calibrate",
                    memory_sha256=(
                        _file_sha256(args.memory_block)
                        if args.memory_block and args.action != "calibrate"
                        else None
                    ),
                )
                record_sha = write_once(record_path, record)
                if args.action == "demo":
                    demo_records[task.capability] = {
                        **record.model_dump(mode="json"),
                        "record_path": str(record_path),
                    }
                with ledger_path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "type": "attempt",
                                "run_id": run_id,
                                "task_id": task.task_id,
                                "capability": task.capability,
                                "configuration": configuration_id,
                                "attempt": attempt,
                                "status": result.status,
                                "outcome_code": result.outcome_code,
                                "record": str(record_path),
                                "record_sha256": record_sha,
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                    handle.flush()
                completed += 1
                if result.status == "passed":
                    passed += 1
                    break
                if result.status == "attention":
                    emit(
                        {
                            "attention": result.reason,
                            "run_id": run_id,
                            "out": str(out),
                        }
                    )
                    return EXIT_FAILURE
                if args.max_evaluations is not None and completed >= args.max_evaluations:
                    break
            if args.max_evaluations is not None and completed >= args.max_evaluations:
                break
        if args.max_evaluations is not None and completed >= args.max_evaluations:
            break
    output: dict[str, Any] = {
        "action": args.action,
        "completed": completed,
        "passed": passed,
        "out": str(out),
    }
    complete = completed == passed
    if args.action == "demo":
        from scenelab.stage31.demo_support import run_supporting_demos

        support = run_supporting_demos(out / "supporting", policy, media_dir=_demo_media(args))
        unsupported = unsupported_prompt_suite()
        report = build_demo_report(
            outcomes_from_capability_records(
                demo_records,
                supporting_reason=("the supporting Unity demo has not been executed in this run"),
                supporting_outcomes={
                    **support,
                    "unsupported-prompt-suite": DemoOutcome(
                        item_id="unsupported-prompt-suite",
                        status="passed" if unsupported["passed"] else "failed",
                        reason=(
                            None
                            if unsupported["passed"]
                            else "one or more unsupported requests did not receive a typed rejection"
                        ),
                        details={"suite": unsupported},
                    ),
                },
            )
        )
        report_sha = write_once(out / "demo-report.json", report)
        output.update(
            {
                "demo_complete": report.complete,
                "demo_report": str(out / "demo-report.json"),
                "demo_report_sha256": report_sha,
            }
        )
        complete = complete and report.complete
    emit(output)
    return EXIT_OK if complete else EXIT_FAILURE


def _run_action(args: argparse.Namespace) -> int:
    if args.action == "mev":
        return _mev_run(args)
    if args.action not in {"benchmark", "rehearse", "site"}:
        return _single_run(args)
    try:
        matrix, resolver, policy, loaded = _load_inputs(args)
    except (OSError, ValueError, KeyError, ImportError) as exc:
        emit({"error": f"Stage 3.1 inputs are invalid: {exc}"})
        return EXIT_INVALID
    if args.validate_only:
        emit(
            {
                "matrix": matrix.name,
                "cells": len(matrix.cells),
                "order_sha256": matrix.order_sha256,
                "tasks": sum(len(s.tasks) for s in loaded["task_sets"]),
                "task_set_sha256": loaded["task_set_sha256"],
                "model_configuration": args.config,
                "infra_policy_sha256": policy.sha256(),
                "watchdog": policy.watchdog.status,
            }
        )
        return EXIT_OK

    from scenelab.paths import repo_root
    from scenelab.stage31.benchmark import Attention, BenchmarkRunner
    from scenelab.stage31.factory import build_pipeline
    from scenelab.stage31.model_lock import MODEL_LOCK_PATH

    out = args.out.resolve()
    if args.action in {"benchmark", "site"}:
        # one condition per out dir: --physics-lock leaves a marker, and a dir with a marker needs the flag
        from scenelab.isarc27_v4.physics_lock import PhysicsLockMarkerError, claim_out_dir

        try:
            claim_out_dir(out, bool(getattr(args, "physics_lock", False)))
        except (PhysicsLockMarkerError, OSError) as exc:
            emit({"error": str(exc), "out": str(out)})
            return EXIT_INVALID
    try:
        memory_block = _read_memory_block(args.memory_block)
    except (OSError, ValueError) as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID

    def verifier_factory() -> Any:
        return _load_verifier(args.verifier_factory)

    def evaluator(task: Any, seed: int, evidence_root: str):
        evidence = Path(evidence_root)
        bundle = build_pipeline(
            run_dir=evidence / "pipeline",
            verifier=verifier_factory(),
            configuration_id=args.config,
            budget_usd=args.budget_usd,
            policy=policy,
            memory_block=memory_block,
            # only passed when asked for, so a run without the flag calls build_pipeline exactly as before
            **({"physics_lock": True} if getattr(args, "physics_lock", False) else {}),
        )
        return bundle.runner.evaluate(
            task,
            seed,
            evidence_root=evidence_root,
            run_id=f"{task.task_id}-{seed}",
        )

    runner = BenchmarkRunner(
        matrix=matrix,
        resolver=resolver,
        evaluator=evaluator,
        model_configuration=args.config,
        ledger_path=out / "ledger.jsonl",
        runs_dir=out / "runs",
        model_lock_sha256=_file_sha256(repo_root() / MODEL_LOCK_PATH),
        task_set_sha256=loaded["task_set_sha256"],
        prompt_hashes=loaded["prompt_hashes"],
        memory_enabled=bool(memory_block),
        memory_sha256=_file_sha256(args.memory_block) if args.memory_block else None,
        policy=policy,
        **({"lane": SITE_LANE} if args.action == "site" else {}),
    )
    try:
        summary = runner.run(max_evaluations=args.max_evaluations)
    except Attention as exc:
        emit({"attention": str(exc), "out": str(out)})
        return EXIT_FAILURE
    except (OSError, ValueError) as exc:
        emit({"error": str(exc), "out": str(out)})
        return EXIT_INVALID
    emit(summary.as_json())
    return EXIT_OK if summary.pending == 0 else EXIT_FAILURE


def _mev_run(args: argparse.Namespace) -> int:
    from scenelab.memory.ledger import MemoryLedger
    from scenelab.memory.records import MemoryRecordV1
    from scenelab.stage31.factory import build_pipeline
    from scenelab.stage31.mev_cli import MEVCliError, run_mev_comparison
    from scenelab.stage31.pool_guard import PooledSpendGuard

    try:
        policy, lock, loaded = _load_common(args)
        tasks = [
            task
            for task_set in loaded["task_sets"]
            for task in task_set.tasks
            if task.task_kind in {"MEV-dev", "MEV"}
        ]
        if not tasks:
            raise ValueError("no MEV-dev or MEV tasks matched")
        if len({task.task_id for task in tasks}) != len(tasks):
            raise ValueError("MEV task ids must be unique")
        lock.configuration(args.config)
        memory_block = _read_memory_block(args.memory_block)
        if bool(memory_block.strip()) == bool(args.memory_ledger):
            raise ValueError(
                "the MEV comparison needs exactly one of --memory-block or --memory-ledger"
            )
        memory_records: tuple[MemoryRecordV1, ...] = ()
        memory_sha256 = None
        if args.memory_ledger is not None:
            ledger = MemoryLedger.load(args.memory_ledger)
            audit = ledger.audit()
            if not audit.valid:
                raise ValueError(
                    "the MEV memory ledger is not frozen and clean: "
                    + (", ".join(audit.problems) or "audit failed")
                )
            memory_records = ledger.records
            memory_sha256 = audit.ledger_sha256
        elif memory_block.strip():
            from scenelab.contracts.common import sha256_hex

            memory_sha256 = sha256_hex(memory_block.encode())
        if not 0 <= args.retrieval_threshold <= 1:
            raise ValueError("--retrieval-threshold must be in [0, 1]")
    except (OSError, ValueError, KeyError, ImportError) as exc:
        emit({"error": f"Stage 3.1 MEV inputs are invalid: {exc}"})
        return EXIT_INVALID

    if args.validate_only:
        emit(
            {
                "action": "mev",
                "tasks": len(tasks),
                "seed": args.seed,
                "configuration": args.config,
                "task_set_sha256": loaded["task_set_sha256"],
                "memory_bytes": len(memory_block.encode()),
                "memory_records": len(memory_records),
                "retrieval_threshold": args.retrieval_threshold,
                "watchdog": policy.watchdog.status,
            }
        )
        return EXIT_OK
    token_counter = None
    if memory_records and args.memory_bound == "tokens":
        # memory_v1: the block is bounded at 600 TOKENS of the MEV model's own tokenizer (count_tokens, free, cached and
        # logged in <out>/memory-token-counts.jsonl); a count that fails falls back to the 600-byte bound (recorded).
        from scenelab.memory.tokens import AnthropicTokenCounter

        args.out.mkdir(parents=True, exist_ok=True)
        token_counter = AnthropicTokenCounter(
            lock.configuration(args.config).model_id,
            cache_path=args.out / "memory-token-counts.jsonl",
        )
    try:
        lock.require_operator_verified(args.config)
        result = run_mev_comparison(
            tasks=[task.to_task() for task in tasks],
            seeds=(args.seed,),
            out=args.out.resolve(),
            configuration_id=args.config,
            budget_usd=args.budget_usd,
            memory_block=memory_block,
            policy=policy,
            task_set_sha256=loaded["task_set_sha256"],
            verifier_factory=lambda: _load_verifier(args.verifier_factory),
            pipeline_factory=build_pipeline,
            memory_records=memory_records,
            memory_sha256=memory_sha256,
            retrieval_threshold=args.retrieval_threshold,
            monthly_guard=PooledSpendGuard.from_env(),
            max_evaluations=args.max_evaluations,
            require_complete=args.require_complete,
            token_counter=token_counter,
        )
    except (MEVCliError, OSError, ValueError, KeyError) as exc:
        emit({"error": str(exc), "out": str(args.out)})
        return EXIT_INVALID
    comparison = result["comparison"]
    emit(
        {
            "action": "mev",
            "tasks": len(result["tasks"]),
            "expected": result["expected"],
            "pending": result["pending"],
            "comparison": comparison,
            "sha256": result["sha256"],
            "out": str(args.out),
        }
    )
    return EXIT_OK if result["pending"] == 0 and comparison["passed"] is True else EXIT_FAILURE


register(
    Command(
        "stage31",
        "Stage 3.1 demo, official benchmark, rehearsal, references and calibration.",
        _configure,
        _run_action,
    )
)
