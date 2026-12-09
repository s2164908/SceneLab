"""``scenelab unity-tests``: build the reference scene and run the Unity suites (plan T03)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from defusedxml import ElementTree

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.contracts.common import hash_json

REQUIRED_TESTS: dict[str, tuple[str, ...]] = {
    "EditMode": (
        "PipeMeshTests.CentrelineLength_Is20m_Within5cm",
        "PipeMeshTests.RingCount_Is_AxialSegmentsPlusOne",
        "PipeMeshTests.Normals_Point_Inward",
        "PipeMeshTests.ColliderSegments_AreNonNull",
        "SceneBuilderTests.NoMissingScripts",
        "SceneBuilderTests.ExactlyThreeNamedCameras",
        "SceneBuilderTests.RebuildTwice_NoDuplicates",
        "SceneBuilderTests.RequiredObjectsPresent",
        "SceneBuilderTests.SceneSpecDto_RoundTrips_CanonicalFixture",
        "RuntimeSmokeTests.EditMode_Smoke",
    ),
    "PlayMode": (
        "RobotNavigationTests.ReachesGoalWithin30s",
        "RobotNavigationTests.NoPipeWallContacts",
        "RobotNavigationTests.PenetrationAtMost1cm",
        "RobotNavigationTests.ClearanceAtLeast5cm",
        "RobotNavigationTests.TelemetryHas1501Rows",
        "RuntimeSmokeTests.PlayMode_Smoke",
    ),
}

_EVIDENCE_FILES = (
    "build_receipt.json",
    "hierarchy.json",
    "dto_roundtrip.json",
    "editmode.xml",
    "playmode.xml",
    "editmode.log",
    "playmode.log",
    "editor.log",
    "build.process.log",
    "editmode.process.log",
    "playmode.process.log",
)


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--suite", choices=["builder"], default="builder")
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--spec", type=Path, default=Path("fixtures/scenes/pipe20.json"))
    parser.add_argument("--out", type=Path, default=Path("artifacts/reference-build"))
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--timeout-s", type=float, default=300.0)
    parser.add_argument("--keep-workspace", action="store_true")


def _check_suite(
    xml_path: Path, suite: str, required: tuple[str, ...] | None = None
) -> dict[str, Any]:
    """Require every named test executed and passed; the XML totals must be self-consistent."""
    try:
        root = ElementTree.fromstring(xml_path.read_bytes())
    except (OSError, ElementTree.ParseError) as exc:
        return {"suite": suite, "passed": False, "error": f"unreadable {xml_path.name}: {exc}"}
    cases = list(root.iter("test-case"))
    names = {case.get("fullname", "") for case in cases}
    expected = required if required is not None else REQUIRED_TESTS[suite]
    missing = [name for name in expected if not any(full.endswith(name) for full in names)]
    failed = [case.get("fullname") for case in cases if case.get("result") != "Passed"]
    ok = (
        root.tag == "test-run"
        and root.get("result") == "Passed"
        and int(root.get("failed", "0")) == 0
        and int(root.get("skipped", "0")) == 0
        and not missing
        and not failed
    )
    return {
        "suite": suite,
        "passed": ok,
        "total": int(root.get("total", "0")),
        "executed": len(cases),
        "missing": missing,
        "failed": failed,
    }


def _file_records(root: Path, directories: tuple[str, ...]) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for directory in directories:
        base = root / directory
        if not base.is_dir():
            return []
        for path in sorted(candidate for candidate in base.rglob("*") if candidate.is_file()):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            records.append({"path": path.relative_to(root).as_posix(), "sha256": digest})
    return sorted(records, key=lambda record: record["path"])


def tree_sha256(root: Path, directories: tuple[str, ...]) -> str:
    return hash_json(_file_records(root, directories))


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.scene import validate_scene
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
    spec_bytes = spec.canonical_json()
    episode_bytes = episode.canonical_json()
    template = resolve_template(lock)  # once, so the frozen checks compare the copied tree
    workspace = unity_cli.prepare_workspace(
        template,
        spec_bytes=spec_bytes,
        episode_bytes=episode_bytes,
        var_root=var_dir(),
    )
    result = unity_cli.run_build_tests(lock, workspace, timeout_s=args.timeout_s)
    summary: dict[str, Any] = {
        "suite": args.suite,
        "workspace": str(workspace.root),
        "stages": [
            {"stage": s.stage, "exit_code": s.exit_code, "log": str(s.log_path)}
            for s in result.stages
        ],
        "template_sha256": lock.template_sha256,
        "spec_sha256": spec.sha256(),
        "episode_sha256": episode.sha256(),
        "seed": args.seed,
        "tests": [],
        "gates": {},
    }
    suites = {}
    for stage in result.stages:
        if stage.stage in {"editmode", "playmode"} and stage.exit_code == 0:
            suites[stage.stage] = _check_suite(
                workspace.out / f"{stage.stage}.xml",
                "EditMode" if stage.stage == "editmode" else "PlayMode",
            )
            summary["tests"].append(suites[stage.stage])
    dto_ok = False
    dto_path = workspace.out / "dto_roundtrip.json"
    if dto_path.is_file():
        try:
            dto_ok = unity_cli.dto_matches_canonical(
                json.loads(dto_path.read_text(encoding="utf-8")), json.loads(spec_bytes)
            )
        except json.JSONDecodeError:
            dto_ok = False
    # The build stage legitimately adds Assets/SceneLab/Scenes/Pipe20.unity and the prefab, so the
    # frozen check is: the source template still matches its pin, no template asset changed in the
    # workspace, and Packages/ProjectSettings are untouched. extra files in Assets are allowed.
    template_ok = template_sha256(template) == lock.template_sha256
    assets_ok = all(
        (workspace.root / record["path"]).is_file()
        and hashlib.sha256((workspace.root / record["path"]).read_bytes()).hexdigest()
        == record["sha256"]
        for record in _file_records(template, ("Assets",))
    )
    settings_ok = tree_sha256(workspace.root, ("Packages", "ProjectSettings")) == tree_sha256(
        template, ("Packages", "ProjectSettings")
    )
    summary["gates"] = {
        "stages_exit_zero": result.ok,
        "editmode": bool(suites.get("editmode", {}).get("passed")),
        "playmode": bool(suites.get("playmode", {}).get("passed")),
        "dto_roundtrip": dto_ok,
        "template_unchanged": template_ok,
        "workspace_assets_preserved": assets_ok,
        "workspace_settings_unchanged": settings_ok,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name in _EVIDENCE_FILES:
        source = workspace.out / name
        if source.is_file():
            shutil.copyfile(source, args.out / name)
    scene_file = workspace.root / "Assets" / "SceneLab" / "Scenes" / "Pipe20.unity"
    if scene_file.is_file():
        shutil.copyfile(scene_file, args.out / "Pipe20.unity")
    passed = all(bool(value) for value in summary["gates"].values())
    summary["passed"] = passed
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    if passed and not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(summary)
    return EXIT_OK if passed else EXIT_FAILURE


register(
    Command(
        "unity-tests",
        "Build the reference scene in a disposable workspace and run the Unity suites (T03).",
        _configure,
        _run,
    )
)
