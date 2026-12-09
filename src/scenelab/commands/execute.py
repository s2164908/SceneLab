"""``scenelab execute-fixture``: execute the reference fixture and verify captured evidence (T04)."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.unity import REQUIRED_TESTS, _check_suite

CAPTURE_TESTS: dict[str, tuple[str, ...]] = {
    "EditMode": REQUIRED_TESTS["EditMode"],
    "PlayMode": (*REQUIRED_TESTS["PlayMode"], "EvidenceCaptureTests.CaptureNineFrames"),
}


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--spec", type=Path, default=Path("fixtures/scenes/pipe20.json"))
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--out", type=Path, default=Path("artifacts/execution-reference"))
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=600.0)
    parser.add_argument("--keep-workspace", action="store_true")


def _check_named_tests(xml_path: Path, suite: str) -> dict[str, Any]:
    return _check_suite(xml_path, suite, CAPTURE_TESTS[suite])


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.scene import validate_scene
    from scenelab.evidence.capture import verify_capture_outputs
    from scenelab.paths import var_dir
    from scenelab.workers import unity_cli
    from scenelab.workers.runtime import (
        load_runtime_lock,
        resolve_template,
        template_sha256,
        verify_runtime,
    )

    try:
        lock = load_runtime_lock(args.runtime_lock)
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid runtime lock: {exc}"})
        return EXIT_INVALID
    verification = verify_runtime(lock)
    if not verification.valid:
        emit(
            {
                "error": "runtime verification failed",
                "failed": [c.name for c in verification.checks if not c.passed],
            }
        )
        return EXIT_FAILURE
    try:
        spec = validate_scene(json.loads(args.spec.read_text(encoding="utf-8")))
        episode = make_episode_inputs(spec, EPISODE_V1, args.seed)
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid spec or episode: {exc}"})
        return EXIT_INVALID
    if args.out.exists() and any(args.out.iterdir()):
        emit({"error": f"{args.out} is not empty; captured evidence is never overwritten"})
        return EXIT_FAILURE

    template = resolve_template(lock)  # once, so the frozen checks compare the copied tree
    workspace = unity_cli.prepare_workspace(
        template,
        spec_bytes=spec.canonical_json(),
        episode_bytes=episode.canonical_json(),
        var_root=var_dir(),
    )
    result = unity_cli.run_build_tests(lock, workspace, timeout_s=args.timeout_s)
    suites: dict[str, Any] = {}
    for stage in result.stages:
        if stage.stage in {"editmode", "playmode"} and stage.exit_code == 0:
            suites[stage.stage] = _check_named_tests(
                workspace.out / f"{stage.stage}.xml",
                "EditMode" if stage.stage == "editmode" else "PlayMode",
            )
    capture = verify_capture_outputs(workspace.out)
    template_ok = template_sha256(template) == lock.template_sha256
    from scenelab.commands.unity import tree_sha256

    settings_ok = tree_sha256(workspace.root, ("Packages", "ProjectSettings")) == tree_sha256(
        template, ("Packages", "ProjectSettings")
    )
    receipt: dict[str, Any] = {
        "schema_version": "1.0",
        "spec_sha256": spec.sha256(),
        "episode_sha256": episode.sha256(),
        "seed": args.seed,
        "template_sha256": lock.template_sha256,
        "runtime_lock_sha256": lock.sha256(),
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "gpu_driver_version": lock.gpu_driver_version,
        "stages": [{"stage": s.stage, "exit_code": s.exit_code} for s in result.stages],
        "tests": list(suites.values()),
        "capture": capture.model_dump(mode="json"),
        "gates": {
            "stages_exit_zero": result.ok,
            "editmode": bool(suites.get("editmode", {}).get("passed")),
            "playmode": bool(suites.get("playmode", {}).get("passed")),
            "capture_valid": capture.valid,
            "template_unchanged": template_ok,
            "workspace_settings_unchanged": settings_ok,
        },
    }
    passed = all(bool(value) for value in receipt["gates"].values())
    receipt["passed"] = passed
    args.out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(workspace.out, args.out)
    (args.out / "execution_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    if passed and not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(
        {
            "out": str(args.out),
            "passed": passed,
            "frames": capture.frames,
            "telemetry_rows": capture.telemetry_rows,
            "gates": receipt["gates"],
            "workspace": str(workspace.root),
        }
    )
    if not passed:
        emit({"issues": [issue.model_dump() for issue in capture.issues]})
    return EXIT_OK if passed else EXIT_FAILURE


register(
    Command(
        "execute-fixture",
        "Execute the reference spec and verify the captured evidence (T04).",
        _configure,
        _run,
    )
)
