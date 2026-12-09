"""``scenelab benchmark``: schedule, run (resumably) and report the A-F evaluation harness (plan T19).

The engineering comparison is a baseline sanity check, not an A-F result. The held-out suite is the
preregistered A-F pilot (WS8): this command always schedules it (``--schedule-only``) but executes it
only through the opt-in gate of ``scenelab.eval.heldout``: the operator's DEC-24 opt-in recorded for
the committed held-out lock, that lock still matching the repository (``freeze_heldout.py --check``),
and an admission record that fixes the full schedule or its frozen fallback before any held-out
outcome exists. The pilot then runs all six conditions, three seeds, targeted search for E and F, and
a per-run cap no higher than the opt-in's, all frozen into the ledger header.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.wiring import (
    add_runtime_arguments,
    build_live_gateway,
    build_unity_executor,
    check_runtime_arguments,
    database_url,
)
from scenelab.eval.harness import (
    CONDITIONS,
    ENGINEERING_SUITE,
    EVALUATION_SEED,
    GENERATION_SEEDS,
    HELDOUT_MAX_STEPS,
    HELDOUT_SEARCH_CACHE,
    HELDOUT_SUITE,
    BenchmarkSuite,
    LedgerMismatch,
    PipelineRunner,
    SuiteError,
    build_schedule,
    frozen_inputs,
    load_suite,
    run_benchmark,
)
from scenelab.eval.report import write_report


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--suite", type=Path, default=ENGINEERING_SUITE)
    parser.add_argument("--conditions", default="A,B", help="comma-separated, from A-F")
    parser.add_argument(
        "--replicates", type=int, default=len(GENERATION_SEEDS), help="generation seeds 11,22,33"
    )
    parser.add_argument("--cases", default=None, help="comma-separated case ids (default: all)")
    parser.add_argument("--out", type=Path, default=Path("artifacts/engineering-v1"))
    parser.add_argument("--evaluation-seed", type=int, default=EVALUATION_SEED)
    parser.add_argument("--max-runs", type=int, default=None, help="stop after N new runs")
    parser.add_argument(
        "--search",
        action="store_true",
        help="retrieve bounded cited primary sources for E/F clarification questions; sends query "
        "text to a public search engine, restricted to config/search_domains.yaml",
    )
    parser.add_argument(
        "--schedule-only", action="store_true", help="write schedule.json and run nothing"
    )
    parser.add_argument(
        "--pilot-admission",
        type=Path,
        default=None,
        help="the held-out pilot's admission record (scripts/admit_pilot.py); needed to execute "
        "benchmarks/heldout_v1.jsonl, together with the DEC-24 opt-in in config/pilot_v1.json",
    )
    parser.add_argument(
        "--keep-evidence",
        action="store_true",
        help="keep every run's evidence store on disk in <out>/store, so it can be re-verified or "
        "exported later (always on for the held-out pilot; the daemon's integrity report needs it)",
    )
    add_runtime_arguments(parser)


def _pilot(
    args: argparse.Namespace, suite: BenchmarkSuite, conditions: list[str]
) -> tuple[BenchmarkSuite, Any, dict[str, Any]]:
    """The admitted held-out schedule, the passed gate and the ledger's frozen pilot block.

    Raises ``PilotGateError`` with the reason the pilot may not run as asked.
    """
    from scenelab.eval.heldout import PilotGateError, check_pilot_gate, load_admission

    if args.cases:
        raise PilotGateError("the admission chooses the pilot's prompts; do not pass --cases")
    if suite.sha256 != load_suite(HELDOUT_SUITE).sha256:
        raise PilotGateError("only the frozen benchmarks/heldout_v1.jsonl is the held-out pilot")
    if sorted(conditions) != sorted(CONDITIONS):
        raise PilotGateError("the pilot runs all six conditions A-F; it never drops a condition")
    if args.replicates != len(GENERATION_SEEDS) or args.evaluation_seed != EVALUATION_SEED:
        raise PilotGateError("the pilot runs the preregistered seeds and evaluation seed")
    if not args.search:
        raise PilotGateError(
            "conditions E and F include targeted search (plan section 6): pass --search"
        )
    if args.pilot_admission is None:
        raise PilotGateError(
            "pass --pilot-admission: the admission record (scripts/admit_pilot.py) fixes the "
            "schedule before any held-out outcome exists"
        )
    gate = check_pilot_gate()
    if args.budget_usd is None or args.budget_usd > gate.budget_usd_per_run:
        raise PilotGateError(
            f"every pilot run carries --budget-usd, at most the opt-in's US${gate.budget_usd_per_run:g}"
        )
    admission = load_admission(args.pilot_admission, gate, suite)
    frozen = {
        "pilot_id": "pilot-v1",
        "opt_in_sha256": gate.opt_in_sha256,
        "heldout_lock_sha256": gate.lock_sha256,
        "admission_sha256": admission.sha256,
        "decision": admission.decision,
        "budget_usd": args.budget_usd,
        "max_steps": HELDOUT_MAX_STEPS,
        "search_cache": HELDOUT_SEARCH_CACHE,
    }
    return admission.suite, gate, frozen


def _run(args: argparse.Namespace) -> int:
    conditions = [name.strip() for name in args.conditions.split(",") if name.strip()]
    if (
        not conditions
        or not set(conditions) <= CONDITIONS
        or len(set(conditions)) != len(conditions)
    ):
        emit({"error": f"--conditions must be distinct members of A-F, got {args.conditions!r}"})
        return EXIT_INVALID
    try:
        suite = load_suite(args.suite)
        if args.cases:
            suite = suite.select([name.strip() for name in args.cases.split(",") if name.strip()])
        schedule = build_schedule(
            suite,
            conditions,
            replicates=args.replicates,
            evaluation_seed=args.evaluation_seed,
        )
    except (SuiteError, ValueError, OSError) as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    if args.schedule_only:
        args.out.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "1.0",
            "suite": suite.name,
            "suite_sha256": suite.sha256,
            "evaluation_seed": args.evaluation_seed,
            "conditions": sorted(conditions),
            "replicates": args.replicates,
            "slots": [slot.as_dict() for slot in schedule],
        }
        (args.out / "schedule.json").write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        emit({"schedule": str(args.out / "schedule.json"), "slots": len(schedule)})
        return EXIT_OK
    problem = check_runtime_arguments(args)
    if problem is not None:
        emit({"error": problem})
        return EXIT_INVALID
    gate: Any = None
    pilot: dict[str, Any] | None = None
    heldout = any(case.split == "heldout" for case in suite.cases)
    if heldout:
        from scenelab.eval.heldout import PilotGateError

        try:
            suite, gate, pilot = _pilot(args, suite, conditions)
        except PilotGateError as exc:
            emit({"error": f"the held-out pilot may not run: {exc}"})
            return EXIT_INVALID
    args.out.mkdir(parents=True, exist_ok=True)
    url = database_url(args)
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID

    from scenelab.eval.offline_model import OfflineDefectModel
    from scenelab.eval.pipeline_support import simulation_policy
    from scenelab.storage.database import create_database_engine

    engine = create_database_engine(url)
    executor = None
    policy = simulation_policy()
    if args.executor == "unity":
        from scenelab.policy import load_policy

        try:
            executor = build_unity_executor(args)
        except Exception as exc:
            emit({"error": f"unity executor unavailable: {exc}"})
            engine.dispose()
            return EXIT_FAILURE
        policy = load_policy()
    model: Any = OfflineDefectModel()
    if args.live:
        try:
            model = build_live_gateway(engine)
        except Exception as exc:
            emit({"error": f"live gateway is unavailable: {exc}"})
            engine.dispose()
            return EXIT_FAILURE
    search = None
    if args.search:
        from scenelab.agents.search import HttpSearchFetcher, SearchAgent

        search = SearchAgent(model if args.live else None, HttpSearchFetcher())
    store = None
    if heldout or args.keep_evidence:
        from scenelab.storage.artifacts import LocalArtifactStore

        # Kept on disk, so a run can be re-verified, and an accepted pilot run exported and
        # published as a bundle. Otherwise the evidence lives in memory for the run only.
        store = LocalArtifactStore(args.out / "store")
    runner = PipelineRunner(
        engine,
        model,
        executor=executor,
        policy=policy,
        store=store,
        workspace_root=args.out / "workspaces",
        budget_usd=args.budget_usd,
        search=search,
        live=args.live,
        pilot=gate,
    )
    try:
        outcome = run_benchmark(
            suite,
            conditions,
            args.replicates,
            runner=runner,
            ledger_path=args.out / "ledger.jsonl",
            evaluation_seed=args.evaluation_seed,
            executor=args.executor,
            live=args.live,
            frozen=frozen_inputs(args.runtime_lock, policy=policy),
            search=None if search is None else search.frozen_inputs(),
            pilot=pilot,
            max_runs=args.max_runs,
            detail=runner.detail,
        )
    except LedgerMismatch as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    finally:
        engine.dispose()
    summary = write_report(args.out, outcome, suite=suite)
    emit(
        {
            "out": str(args.out),
            "scheduled": summary["scheduled"],
            "runs": summary["runs"],
            "remaining": summary["remaining"],
            "simulated": summary["simulated"],
            "note": summary["note"],
        }
    )
    return EXIT_OK if outcome.complete else EXIT_FAILURE


register(
    Command(
        "benchmark",
        "Schedule, run (resumably) and report the A-F evaluation harness; the engineering "
        "comparison is a sanity check, not an A-F result (T19).",
        _configure,
        _run,
    )
)
