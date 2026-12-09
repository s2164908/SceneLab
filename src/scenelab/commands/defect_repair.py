"""``scenelab defect-repair``: run the seeded-defect demo and record every outcome (plan T18)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scenelab.agents.visual_gate import visual_gate_note
from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.wiring import (
    add_runtime_arguments,
    announce_run,
    build_live_gateway,
    build_unity_executor,
    check_runtime_arguments,
    database_url,
    export_verified_bundle,
)
from scenelab.eval.mvp import MVP_DEFECTS, run_mvp_demo


def _known_defects() -> tuple[str, ...]:
    """The three MVP classes plus any later versioned defect fixture (for example framing)."""
    fixtures = Path(__file__).resolve().parents[3] / "fixtures" / "defects"
    extra = sorted(path.stem for path in fixtures.glob("*.json") if path.stem not in MVP_DEFECTS)
    return MVP_DEFECTS + tuple(extra)


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--defects",
        default=",".join(MVP_DEFECTS),
        help=(
            "comma-separated defect ids (default: all three MVP cases; "
            f"known: {', '.join(_known_defects())})"
        ),
    )
    parser.add_argument("--condition", default="F", choices=list("ABCDEF"))
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--out", type=Path, default=Path("artifacts/mvp-demo"))
    parser.add_argument(
        "--bundle",
        action="store_true",
        help="keep raw evidence in <out>/store and export a verified bundle per case "
        "to <out>/bundles/<run_id> (always on for --executor unity)",
    )
    add_runtime_arguments(parser)


def _run(args: argparse.Namespace) -> int:
    from scenelab.eval.offline_model import OfflineDefectModel
    from scenelab.eval.pipeline_support import simulation_policy
    from scenelab.storage.database import create_database_engine

    defects = tuple(name.strip() for name in args.defects.split(",") if name.strip())
    known = _known_defects()
    unknown = [name for name in defects if name not in known]
    if not defects:
        emit({"error": "--defects must name at least one defect"})
        return EXIT_INVALID
    if unknown:
        emit({"error": f"unknown defect ids: {unknown}; known: {list(known)}"})
        return EXIT_INVALID
    problem = check_runtime_arguments(args)
    if problem is not None:
        emit({"error": problem})
        return EXIT_INVALID
    url = database_url(args)
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    engine = create_database_engine(url)
    args.out.mkdir(parents=True, exist_ok=True)
    keep_bundles = args.bundle or args.executor == "unity"
    store = None
    if keep_bundles:
        from scenelab.storage.artifacts import LocalArtifactStore

        store = LocalArtifactStore(args.out / "store")
    executor = None
    if args.executor == "unity":
        from scenelab.policy import load_policy

        try:
            executor = build_unity_executor(args)
        except Exception as exc:
            emit({"error": f"unity executor unavailable: {exc}"})
            return EXIT_FAILURE
        policy = load_policy()
    else:
        policy = simulation_policy()
    model = None
    if args.live:
        try:
            model = build_live_gateway(engine)
        except Exception as exc:
            emit({"error": f"live gateway is unavailable: {exc}"})
            return EXIT_FAILURE
    try:
        report = run_mvp_demo(
            engine,
            model or OfflineDefectModel(),
            defects=defects,
            condition=args.condition,
            seed=args.seed,
            policy=policy,
            workspace_root=args.out / "workspaces",
            store=store,
            executor=executor,
            budget_usd=args.budget_usd,
            on_created=announce_run,
        )
    except Exception as exc:  # a failed demo is recorded, not hidden
        engine.dispose()
        emit({"error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAILURE
    try:
        bundles: list[dict[str, object]] = []
        if keep_bundles and store is not None:
            bundles = [
                export_verified_bundle(
                    engine,
                    store,
                    case.run_id,
                    args.out / "bundles" / str(case.run_id),
                    allow_simulated=args.executor == "simulated",
                )
                for case in report.cases
            ]
    finally:
        engine.dispose()
    payload = {
        "schema_version": "1.0",
        "executor": args.executor,
        "live": args.live,
        "condition": args.condition,
        "seed": args.seed,
        "budget_usd": args.budget_usd,
        "v_calibrated": all(case.v_calibrated for case in report.cases),
        "visual_gate_note": visual_gate_note(all(case.v_calibrated for case in report.cases)),
        "note": (
            "simulated evidence: this demo shows the mechanism end to end; it is not a real Unity "
            "result and cannot be an accepted research finding"
            if args.executor == "simulated"
            else "real Unity GPU evidence through the fenced job/commit path"
        ),
        **report.as_dict(),
        "bundles": bundles,
    }
    (args.out / "mvp-demo.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    emit(payload)
    return EXIT_OK if report.ok else EXIT_FAILURE


register(
    Command(
        "defect-repair",
        "Run the seeded geometry/lighting/motion defect demo and record every before/after "
        "outcome (T18).",
        _configure,
        _run,
    )
)
