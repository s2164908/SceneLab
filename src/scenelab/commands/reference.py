"""``scenelab reference``: build, replay and bundle the reference scene through the shared verifier.

Reference construction runs the same pipeline as a generated candidate (plan T16): the spec is the
only initial candidate, three EpisodeProtocol v1 replays follow, and the result is exported as a
bundle that is verified straight away. Exit 0 only when the run was accepted and the bundle verifies.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scenelab.agents.visual_gate import visual_gate_note
from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.wiring import (
    add_runtime_arguments,
    announce_run,
    build_live_gateway,
    build_unity_executor,
    check_runtime_arguments,
    database_url,
)


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--spec", type=Path, default=Path("fixtures/scenes/pipe20.json"))
    parser.add_argument("--seeds", default="11,22,33", help="the locked replay seeds")
    parser.add_argument("--condition", default="B", choices=list("ABCDEF"))
    parser.add_argument("--out", type=Path, default=Path("artifacts/reference-run"))
    add_runtime_arguments(parser)


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.scene import validate_scene
    from scenelab.orchestration.replay import FINAL_SEEDS

    try:
        seeds = tuple(int(part) for part in args.seeds.split(",") if part.strip())
    except ValueError:
        emit({"error": f"--seeds must be integers, got {args.seeds!r}"})
        return EXIT_INVALID
    if seeds != FINAL_SEEDS:
        emit({"error": f"EpisodeProtocol v1 locks the replay seeds to {list(FINAL_SEEDS)}"})
        return EXIT_INVALID
    problem = check_runtime_arguments(args)
    if problem is not None:
        emit({"error": problem})
        return EXIT_INVALID
    try:
        spec = validate_scene(json.loads(args.spec.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid spec {args.spec}: {exc}"})
        return EXIT_INVALID
    url = database_url(args)
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    return _execute(args, spec, url)


def _execute(args: argparse.Namespace, spec: Any, url: str) -> int:
    from scenelab.eval.mvp import CLEAN_CASE_ID, run_defect_case
    from scenelab.eval.offline_model import OfflineDefectModel
    from scenelab.eval.pipeline_support import simulation_policy
    from scenelab.orchestration.bundle import export_bundle, verify_bundle
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader
    from scenelab.storage.database import create_database_engine

    engine = create_database_engine(url)
    executor = None
    policy = simulation_policy()
    model: Any = OfflineDefectModel()
    try:
        if args.executor == "unity":
            from scenelab.policy import load_policy

            try:
                executor = build_unity_executor(args)
            except Exception as exc:
                emit({"error": f"unity executor unavailable: {exc}"})
                return EXIT_FAILURE
            policy = load_policy()
        if args.live:
            try:
                model = build_live_gateway(engine)
            except Exception as exc:
                emit({"error": f"live gateway is unavailable: {exc}"})
                return EXIT_FAILURE
        args.out.mkdir(parents=True, exist_ok=True)
        store = LocalArtifactStore(args.out / "store")
        result = run_defect_case(
            engine,
            model,
            defect_id=CLEAN_CASE_ID,
            condition=args.condition,
            seed=11,
            policy=policy,
            store=store,
            workspace_root=args.out / "workspaces",
            executor=executor,
            budget_usd=args.budget_usd,
            base_spec=spec,
            case_id="reference",
            on_created=announce_run,
        )
        bundle_dir = args.out / "bundle"
        bundle = export_bundle(
            engine, result.run_id, bundle_dir, reader=StoreReader(store), include_evidence=True
        )
        verification = verify_bundle(bundle_dir, allow_simulated=args.executor == "simulated")
    finally:
        engine.dispose()
    payload = {
        "run_id": str(result.run_id),
        "status": result.status,
        "accepted": result.accepted,
        "simulated": result.simulated,
        "v_calibrated": result.v_calibrated,
        "bundle": str(bundle_dir),
        "bundle_sha256": bundle["bundle_sha256"],
        "bundle_ok": verification.ok,
        "bundle_problems": verification.problems,
        "note": (
            "simulated evidence: not a real reference replay"
            if result.simulated
            else f"real executor evidence; {visual_gate_note(result.v_calibrated)}"
        ),
    }
    (args.out / "reference-summary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    emit(payload)
    return EXIT_OK if result.accepted and verification.ok else EXIT_FAILURE


register(
    Command(
        "reference",
        "Run the reference spec through the shared pipeline, replay it on the three locked seeds "
        "and export a verified bundle (T16).",
        _configure,
        _run,
    )
)
