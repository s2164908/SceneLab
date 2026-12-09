"""The T11 calibration commands: capture the twelve scenes, build the blinded rating package for the
human raters, and compare the vision critic with their ratings.

Capture needs only the executor (real Unity or the simulated one), the package needs only the captured
evidence, and ``calibrate-vision`` needs the model gateway (offline, or live with a ledger run row that
holds the spend).  Nothing here freezes the visual predicate: ``calibrate-vision`` writes a report and
says so.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.wiring import (
    BUDGET_CEILING_USD,
    build_unity_executor,
    database_url,
    open_spend_run,
)

DEFAULT_DIR = Path("artifacts/vision-calibration")


def _suite_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--suite",
        type=Path,
        default=None,
        help="the calibration suite (default: benchmarks/vision_calibration.jsonl)",
    )


def _load_suite(args: argparse.Namespace) -> tuple[Any, Path] | None:
    from scenelab.eval.calibration import CALIBRATION_SUITE, load_calibration_suite

    path = args.suite or CALIBRATION_SUITE
    try:
        return load_calibration_suite(path), path
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid calibration suite {path}: {exc}"})
        return None


# --- capture-calibration --------------------------------------------------------------------------------
def _configure_capture(parser: argparse.ArgumentParser) -> None:
    _suite_argument(parser)
    parser.add_argument("--out", type=Path, default=DEFAULT_DIR)
    parser.add_argument(
        "--executor",
        default="simulated",
        choices=["simulated", "unity"],
        help="simulated captures are for tests; the raters must rate real captures",
    )
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--keep-workspaces", action="store_true")
    parser.add_argument("--only", default=None, help="comma-separated scene ids (default: all)")


def _run_capture(args: argparse.Namespace) -> int:
    from scenelab.eval.calibration import capture_suite
    from scenelab.orchestration.pipeline import simulated_executor
    from scenelab.storage.artifacts import LocalArtifactStore

    loaded = _load_suite(args)
    if loaded is None:
        return EXIT_INVALID
    scenes, suite = loaded
    if args.only:
        wanted = [name.strip() for name in args.only.split(",") if name.strip()]
        unknown = sorted(set(wanted) - {scene.scene_id for scene in scenes})
        if unknown:
            emit({"error": f"unknown scene ids: {unknown}"})
            return EXIT_INVALID
        scenes = [scene for scene in scenes if scene.scene_id in wanted]
    executor: Any = simulated_executor
    template_sha, lock_sha = "c" * 64, "d" * 64
    if args.executor == "unity":
        try:
            executor = build_unity_executor(args)
        except Exception as exc:
            emit({"error": f"unity executor unavailable: {exc}"})
            return EXIT_FAILURE
        template_sha, lock_sha = executor.lock.template_sha256, executor.lock.sha256()
    args.out.mkdir(parents=True, exist_ok=True)
    records = capture_suite(
        executor,
        scenes,
        store=LocalArtifactStore(args.out / "store"),
        root=args.out,
        suite=suite,
        template_sha256=template_sha,
        runtime_lock_sha256=lock_sha,
        on_record=lambda record: emit(record.as_dict()),
    )
    failed = sorted(
        scene.scene_id
        for scene in scenes
        if not (records.get(scene.scene_id) or {}).get("manifest_sha256")
    )
    emit(
        {
            "out": str(args.out),
            "executor": args.executor,
            "captured": len(scenes) - len(failed),
            "failed": failed,
            "simulated": args.executor == "simulated",
        }
    )
    return EXIT_OK if not failed else EXIT_FAILURE


# --- rating-package -------------------------------------------------------------------------------------
def _configure_package(parser: argparse.ArgumentParser) -> None:
    _suite_argument(parser)
    parser.add_argument("--captures", type=Path, default=DEFAULT_DIR)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="the package for the raters (default: <captures>/rating-package)",
    )
    parser.add_argument(
        "--key",
        type=Path,
        default=None,
        help="where the answer key goes (default: <captures>/answer-key.json); "
        "never give it to a rater",
    )
    parser.add_argument(
        "--allow-simulated",
        action="store_true",
        help="package simulated captures (tests only: raters must rate real renders)",
    )


def _run_package(args: argparse.Namespace) -> int:
    from scenelab.eval.calibration import read_captures, write_rating_package
    from scenelab.eval.pipeline_support import scene_fixture_prompt
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader

    loaded = _load_suite(args)
    if loaded is None:
        return EXIT_INVALID
    scenes, _ = loaded
    captured = read_captures(args.captures)
    if not args.allow_simulated and any(
        bool(record.get("simulated")) for record in captured.values()
    ):
        emit({"error": "the captures include simulated evidence; raters must rate real renders"})
        return EXIT_INVALID
    try:
        summary = write_rating_package(
            args.captures,
            args.out or args.captures / "rating-package",
            args.key or args.captures / "answer-key.json",
            scenes=scenes,
            reader=StoreReader(LocalArtifactStore(args.captures / "store")),
            prompt=scene_fixture_prompt(),
        )
    except (ValueError, FileExistsError, OSError) as exc:
        emit({"error": str(exc)})
        return EXIT_FAILURE
    emit(summary)
    return EXIT_OK


# --- calibrate-vision -----------------------------------------------------------------------------------
def _configure_calibrate(parser: argparse.ArgumentParser) -> None:
    _suite_argument(parser)
    parser.add_argument("--captures", type=Path, default=DEFAULT_DIR)
    parser.add_argument(
        "--ratings",
        type=Path,
        nargs=2,
        metavar=("RATER_1_CSV", "RATER_2_CSV"),
        default=None,
        help="the two raters' CSV files; without them the report covers the critic alone",
    )
    parser.add_argument(
        "--rater-kind",
        choices=("human", "agent"),
        default=None,
        help="who rated (required with --ratings): two people, or two AI agent raters (DEC-17)",
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="report path (default: <captures>/report.json)"
    )
    parser.add_argument(
        "--exposure-window",
        type=float,
        nargs=4,
        metavar=("EXIT_MIN", "EXIT_MAX", "MID_MIN", "MID_MAX"),
        default=None,
        help="optional absolute-radiance window for diagnostics only; never freezes V",
    )
    parser.add_argument("--key", type=Path, default=None, help="the answer key to cross-check")
    parser.add_argument("--live", action="store_true", help="use the locked vision model (spends)")
    parser.add_argument(
        "--budget-usd", type=float, default=1.0, help="cap for the live critic calls"
    )
    parser.add_argument("--database-url", default=None)


def _check_key(path: Path, bundle_to_scene: dict[str, str]) -> str | None:
    """None when the answer key records the same blinded order as the suite, else the problem."""
    try:
        recorded = {
            row["bundle_id"]: row["scene_id"]
            for row in json.loads(path.read_text(encoding="utf-8"))["bundles"]
        }
    except (OSError, KeyError, ValueError) as exc:
        return f"cannot read the answer key: {exc}"
    if recorded != bundle_to_scene:
        return "the answer key does not match the suite's blinded order"
    return None


def _live_ledger(args: argparse.Namespace, policy: Any) -> tuple[Any, UUID, Any]:
    """The live gateway and the never-driven ledger run that holds its spend."""
    return open_spend_run(
        str(database_url(args)),
        budget_usd=args.budget_usd,
        policy=policy,
        condition="B",
        purpose="calibration",
    )


def _run_calibrate(args: argparse.Namespace) -> int:
    from scenelab.agents.vision import AbsoluteExposureWindow, VisionCritic
    from scenelab.eval.calibration import blinded_ids, load_ratings, read_captures
    from scenelab.eval.calibration_report import assess_captures, build_report
    from scenelab.eval.offline_model import OfflineDefectModel
    from scenelab.eval.pipeline_support import scene_fixture_prompt
    from scenelab.eval.usage import model_usage
    from scenelab.policy import load_policy
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader

    exposure_window = None
    if args.exposure_window is not None:
        try:
            exposure_window = AbsoluteExposureWindow(*args.exposure_window)
        except ValueError as exc:
            emit({"error": str(exc)})
            return EXIT_INVALID
    loaded = _load_suite(args)
    if loaded is None:
        return EXIT_INVALID
    scenes, _ = loaded
    if not 0 < args.budget_usd <= BUDGET_CEILING_USD:
        emit({"error": f"--budget-usd must be in (0, {BUDGET_CEILING_USD:g}]"})
        return EXIT_INVALID
    if args.live and not database_url(args):
        emit({"error": "DATABASE_URL is required for --live (or pass --database-url)"})
        return EXIT_INVALID
    scene_to_bundle = blinded_ids(scenes)
    bundle_to_scene = {bundle: scene for scene, bundle in scene_to_bundle.items()}
    if args.key is not None:
        problem = _check_key(args.key, bundle_to_scene)
        if problem is not None:
            emit({"error": problem})
            return EXIT_INVALID
    ratings = None
    if args.ratings is not None and args.rater_kind is None:
        emit({"error": "--ratings needs --rater-kind human or agent, so the report says who rated"})
        return EXIT_INVALID
    if args.ratings is not None:
        try:
            first = load_ratings(args.ratings[0], sorted(bundle_to_scene))
            second = load_ratings(args.ratings[1], sorted(bundle_to_scene))
            if first[0].rater_id == second[0].rater_id:
                raise ValueError("the two rating files come from the same rater")
        except (OSError, ValueError) as exc:
            emit({"error": f"invalid ratings: {exc}"})
            return EXIT_INVALID
        ratings = (first, second)
    policy = load_policy()
    engine = None
    if args.live:
        try:
            model, run_id, engine = _live_ledger(args, policy)
        except Exception as exc:
            emit({"error": f"live gateway is unavailable: {exc}"})
            return EXIT_FAILURE
    else:
        model, run_id = OfflineDefectModel(), uuid4()
    critic = VisionCritic(model)
    try:
        assessments = assess_captures(
            critic,
            args.captures,
            scenes,
            reader=StoreReader(LocalArtifactStore(args.captures / "store")),
            prompt=scene_fixture_prompt(),
            run_id=run_id,
            policy_version=policy.policy_version,
            exposure_window=exposure_window,
            on_scene=lambda item: emit(
                {"scene": item.bundle_id, "decision": item.decision, "error": item.error}
            ),
        )
        usd = None if engine is None else model_usage(engine, run_id).usd
    finally:
        if engine is not None:
            engine.dispose()
    classes = {scene.scene_id: scene.klass for scene in scenes}
    report = build_report(
        assessments,
        key={
            bundle: {"class": classes[scene_id], "scene_id": scene_id}
            for bundle, scene_id in bundle_to_scene.items()
        },
        ratings=ratings,
        prompt_template_sha256=critic.template.sha256,
        usd=usd,
        simulated=any(
            bool(record.get("simulated")) for record in read_captures(args.captures).values()
        )
        or not args.live,
        exposure_window=exposure_window,
        rater_kind=args.rater_kind if ratings is not None else None,
    )
    out = args.out or args.captures / "report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    emit(
        {
            "report": str(out),
            "scenes": len(assessments),
            "errors": [item.scene_id for item in assessments if item.error],
            "v_predicate": {
                rule: {
                    "reference_passing": report["v_predicate"][rule]["reference_passing"],
                    "defect_passing": report["v_predicate"][rule]["defect_passing"],
                }
                for rule in report["v_predicate"]
            },
            "ratings_included": ratings is not None,
            "rater_kind": report["raters"]["kind"] if report["raters"] else None,
            "frozen": False,
        }
    )
    return EXIT_OK if not any(item.error for item in assessments) else EXIT_FAILURE


register(
    Command(
        "capture-calibration",
        "Capture the twelve calibration scenes on the executor, resumably (T11).",
        _configure_capture,
        _run_capture,
    )
)
register(
    Command(
        "rating-package",
        "Build the blinded rating package for the human raters and a separate answer key (T11).",
        _configure_package,
        _run_package,
    )
)
register(
    Command(
        "calibrate-vision",
        "Run the vision critic over the calibration captures and compare it with the raters; "
        "writes a report, never a frozen V (T11).",
        _configure_calibrate,
        _run_calibrate,
    )
)
