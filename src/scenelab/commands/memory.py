"""``scenelab memory``: ingest, retrieve, evaluate, freeze and audit experience memory."""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="action", required=True)
    ingest = sub.add_parser("ingest", help="validate and append one typed record")
    ingest.add_argument("--ledger", type=Path, required=True)
    ingest.add_argument("--record", type=Path, default=None)
    ingest.add_argument(
        "--stage2-ledger",
        type=Path,
        action="append",
        default=[],
        help="Stage 2 ledger JSONL(s); requires --recompute",
    )
    ingest.add_argument(
        "--stage3-v2-record",
        type=Path,
        action="append",
        default=[],
        help="Stage 3 v2 run_record.json file(s); recomputed by the adapter",
    )
    ingest.add_argument(
        "--stage31-evaluation",
        type=Path,
        action="append",
        default=[],
        help="a Stage 3.1 development or D-fail evaluation directory (record.json + checkpoint.json), "
        "or a root holding several; needs --stage31-tasks and --task-set development or d_fail",
    )
    ingest.add_argument(
        "--stage31-tasks",
        type=Path,
        default=None,
        help="the task-set JSON of the evaluations (benchmarks/stage31/D.json or D-fail.json)",
    )
    ingest.add_argument(
        "--task-set",
        choices=("pilot", "development", "validation", "d_fail"),
        default="development",
    )
    ingest.add_argument(
        "--recompute",
        default=None,
        help="MODULE:FUNCTION that independently recomputes (before_gates, after_gates)",
    )
    ingest.add_argument("--ledger-id", default="stage31-memory-v1")
    ingest.add_argument("--policy-sha256", required=True)
    ingest.add_argument("--root-sha256", required=True)

    retrieve = sub.add_parser("retrieve", help="retrieve top-4 typed repairs")
    retrieve.add_argument("--ledger", type=Path, required=True)
    retrieve.add_argument("--query", type=Path, required=True)
    retrieve.add_argument("--threshold", type=float, default=0.45)

    evaluate = sub.add_parser("evaluate", help="evaluate paired MEV arms")
    evaluate.add_argument("--on", type=Path, required=True)
    evaluate.add_argument("--off", type=Path, required=True)
    evaluate.add_argument("--require-all-tasks", action="store_true")

    freeze = sub.add_parser("freeze", help="freeze a validated memory ledger once")
    freeze.add_argument("--ledger", type=Path, required=True)

    audit = sub.add_parser("audit", help="audit the frozen hash chain and leakage surfaces")
    audit.add_argument("--ledger", type=Path, required=True)
    audit.add_argument("--sealed-fingerprints", type=Path, default=None)
    audit.add_argument(
        "--rendered-memory",
        type=Path,
        default=None,
        help="rendered memory block(s) to scan against sealed task text",
    )
    audit.add_argument(
        "--sealed-texts",
        type=Path,
        default=None,
        help="JSON array of sealed prompt strings",
    )


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _callable(spec: str) -> Any:
    module_name, separator, function_name = spec.partition(":")
    if not separator:
        raise ValueError("--recompute must be MODULE:FUNCTION")
    function = getattr(importlib.import_module(module_name), function_name, None)
    if not callable(function):
        raise ValueError(f"{spec}: no callable recompute function")
    return function


def _run(args: argparse.Namespace) -> int:
    from scenelab.memory.evaluate import ArmObservation, evaluate_comparison
    from scenelab.memory.features import FailureSignature, TaskFeatures
    from scenelab.memory.leakage import SealedFingerprint, audit_ledger
    from scenelab.memory.ledger import LedgerError, MemoryLedger
    from scenelab.memory.records import MemoryRecordV1
    from scenelab.memory.retrieve import retrieve

    try:
        if args.action == "ingest":
            from scenelab.memory.ingest import stage2_outcome_records, stage3_v2_records
            from scenelab.memory.records import TaskSet

            records = []
            if args.record is not None:
                records.append(MemoryRecordV1.model_validate(_load_json(args.record)))
            if args.stage3_v2_record:
                records.extend(
                    stage3_v2_records(
                        args.stage3_v2_record,
                        task_set=TaskSet(args.task_set),
                    )
                )
            if args.stage31_evaluation:
                from scenelab.memory.ingest import stage31_repair_records
                from scenelab.stage31.task_sets import load_task_set

                if args.stage31_tasks is None:
                    raise ValueError("--stage31-evaluation needs --stage31-tasks")
                directories = sorted(
                    {
                        record.parent
                        for root in args.stage31_evaluation
                        for record in (
                            [root / "record.json"]
                            if (root / "record.json").is_file()
                            else root.rglob("record.json")
                        )
                        if (record.parent / "checkpoint.json").is_file()
                    }
                )
                tasks = {
                    spec.task_id: spec.to_task() for spec in load_task_set(args.stage31_tasks).tasks
                }
                records.extend(
                    stage31_repair_records(
                        directories,
                        tasks=tasks,
                        task_set=TaskSet(args.task_set),
                    )
                )
            if args.stage2_ledger:
                records.extend(
                    stage2_outcome_records(
                        args.stage2_ledger,
                        task_set=TaskSet(args.task_set),
                    )
                )
            if not records:
                raise ValueError(
                    "ingest needs --record, --stage2-ledger, --stage3-v2-record or --stage31-evaluation"
                )
            if args.ledger.exists():
                ledger = MemoryLedger.load(args.ledger)
            else:
                ledger = MemoryLedger.create(
                    args.ledger,
                    ledger_id=args.ledger_id,
                    policy_sha256=args.policy_sha256,
                    root_sha256=args.root_sha256,
                )
            recompute = _callable(args.recompute) if args.recompute else None
            if recompute is None:
                if args.record is not None or args.stage2_ledger:
                    raise ValueError("single-record and Stage 2 ingest need --recompute")

                def adapter_recompute(item: MemoryRecordV1) -> tuple[Any, Any]:
                    return item.gates_before, item.gates_after

                recompute = adapter_recompute
            entries = [ledger.append(record, recompute=recompute) for record in records]
            emit(
                {
                    "ingested": len(entries),
                    "record_ids": [record.record_id for record in records],
                    "last_line_sha256": entries[-1]["line_sha256"],
                }
            )
            return EXIT_OK
        ledger = MemoryLedger.load(args.ledger)
        if args.action == "retrieve":
            query = _load_json(args.query)
            features = TaskFeatures.model_validate(query["features"])
            signature = FailureSignature.model_validate(query["signature"])
            retrieval = retrieve(
                ledger.records,
                features=features,
                signature=signature,
                threshold=args.threshold,
            )
            emit(
                {
                    "capability": retrieval.query_capability,
                    "abstain": retrieval.abstain,
                    "top1_similarity": retrieval.top1_similarity,
                    "records": [
                        {
                            "record_id": item.record.record_id,
                            "score": item.score,
                            "cause": item.record.cause.value,
                        }
                        for item in retrieval.records
                    ],
                }
            )
            return EXIT_OK
        if args.action == "evaluate":
            on = tuple(ArmObservation.model_validate(row) for row in _load_json(args.on))
            off = tuple(ArmObservation.model_validate(row) for row in _load_json(args.off))
            comparison = evaluate_comparison(on, off, require_all_tasks=args.require_all_tasks)
            emit(comparison.model_dump(mode="json"))
            return EXIT_OK if comparison.passed else EXIT_FAILURE
        if args.action == "freeze":
            manifest = ledger.freeze()
            emit(manifest)
            return EXIT_OK
        audit = ledger.audit()
        output: dict[str, Any] = {
            "ledger": audit.__dict__,
            "leakage": None,
        }
        if args.sealed_fingerprints is not None:
            sealed = tuple(SealedFingerprint(**row) for row in _load_json(args.sealed_fingerprints))
            rendered = (
                args.rendered_memory.read_text(encoding="utf-8")
                if args.rendered_memory is not None
                else ""
            )
            texts = tuple(_load_json(args.sealed_texts)) if args.sealed_texts else ()
            output["leakage"] = audit_ledger(
                ledger.records,
                sealed,
                rendered_memory=rendered,
                sealed_texts=texts,
            )
        output["surface"] = None
        if args.rendered_memory is not None:
            from scenelab.memory.lgate_surface import audit_surface
            from scenelab.paths import repo_root
            from scenelab.stage31.task_sets import load_task_set

            prompts = [
                spec.prompt
                for name in ("C", "MEV-dev", "MEV")
                for spec in load_task_set(
                    repo_root() / "benchmarks" / "stage31" / f"{name}.json"
                ).tasks
            ]
            rendered_text = args.rendered_memory.read_text(encoding="utf-8")
            output["surface"] = audit_surface([rendered_text], public_prompts=prompts)
        emit(output)
        leakage_ok = output["leakage"] is None or output["leakage"]["pass"]
        surface_ok = output["surface"] is None or output["surface"]["pass"]
        return EXIT_OK if audit.valid and leakage_ok and surface_ok else EXIT_FAILURE
    except (OSError, ValueError, LedgerError, KeyError, TypeError) as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID


register(
    Command(
        "memory",
        "Stage 3.1 experience-memory ingest, retrieval, comparison, freeze and leakage audit.",
        _configure,
        _run,
    )
)
