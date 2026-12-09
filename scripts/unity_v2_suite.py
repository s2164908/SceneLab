"""Build a SceneSpec v2 in the v2 Unity template and run its EditMode suite on the worker (S3-B23).

The stage 3 counterpart of ``scenelab unity-tests`` for ``UnityProjectV2/``, until the v2 job runner
(E1) exists. It copies the template into a disposable workspace, writes the spec (with
``template_ref.template_sha256`` filled from the template it copies) and the catalogue as canonical
bytes, then runs two launches under the pinned editor of ``config/runtime.lock.json``:

1. Build: ``SceneLab.V2.Editor.BuildEntryV2.Build`` writes ``build_receipt.json``,
   ``build_phases.json`` and ``hierarchy.json``;
2. EditMode: the ``SceneLab.V2.EditModeTests`` assembly, including
   ``SceneSpecV2Dto_RoundTrips_CanonicalFixture``, which writes ``dto_roundtrip.json``.
3. With ``--playmode``: the ``SceneLab.V2.PlayModeTests`` assembly, which loads the scene the build saved and
   runs the 2 s pre-roll and the 30 s episode (``EpisodeTelemetryTests``, S3-B27); its telemetry v2 files, traces
   and ``episode_receipt.json`` are copied to ``<out>/episode/``.

It passes only when both launches exit 0, every named test executed and passed with nothing
skipped, and ``dto_roundtrip.json`` is byte-identical to the spec. The lock pins the editor, GPU and
packages; the v2 template is a different project, so its own hash is recorded rather than checked
against the lock (whose template is the stage 2 one). Run it under the worker lock (runbook rule 3).

    DISPLAY=:2 uv run --frozen python scripts/unity_v2_suite.py \\
        --spec fixtures/v2/scenes/apartment_canonical.json \\
        --catalogue fixtures/v2/catalogues/apartment_dev.json --out var/unity-v2/apartment-001
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from scenelab.cli import emit
from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.v2.campaign import LOAD_WATCHDOG_S
from scenelab.contracts.v2.capture import capture_profile
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import make_episode_inputs_v2, seed_set
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root, var_dir
from scenelab.workers import shader_cache, unity_cli
from scenelab.workers.runtime import load_runtime_lock, template_sha256, verify_runtime
from scenelab.workers.runtime_v2 import as_runtime_lock, load_runtime_v2_lock

# A campaign job that must not run as it stands (--shader-cache locked: no usable stage 3 runtime lock, a worker that
# does not match it, or a missing or damaged pinned shader cache): it stops before any launch, writes its summary with
# "attention", and the campaign runner raises ATTENTION (S3-B32).
EXIT_ATTENTION = 3


class ShaderCacheAttention(Exception):
    def __init__(self, reason: str, record: dict[str, Any]) -> None:
        super().__init__(reason)
        self.record = record


def _attention(out: Path, reason: str, shader_cache_record: dict[str, Any] | None = None) -> int:
    summary = {
        "passed": False,
        "attention": reason,
        "shader_cache": shader_cache_record or {"mode": "locked"},
    }
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    emit(summary)
    return EXIT_ATTENTION


BUILD_METHOD = "SceneLab.V2.Editor.BuildEntryV2.Build"
TEST_ASSEMBLY = "SceneLab.V2.EditModeTests"
REQUIRED_TESTS = (
    "SceneSpecV2DtoTests.SceneSpecV2Dto_RoundTrips_CanonicalFixture",
    "SceneSpecV2DtoTests.SceneSpecV2Dto_CanonicalBytes_EqualTheSpecBytes",
    "SceneSpecV2DtoTests.SceneSpecV2Dto_RejectsAnUnknownKey",
    "SceneBuilderV2Tests.Builder_LogsPhasesP0ToP9_InOrder",
    "SceneBuilderV2Tests.EveryEntity_IsNamedByItsId_AndCarriesItsPointer",
    "SceneBuilderV2Tests.RebuildTwice_GivesOneRootAndAnIdenticalHierarchy",
    "SceneBuilderV2Tests.NavRole_DerivesLayerBakeAndObstacle",
    "SceneBuilderV2Tests.NoMissingScripts",
    "HumanoidBindingTests.Binding_HangsOneCapsuleOnEachArmAndLegSegment",
    "HumanoidBindingTests.Envelope_ReadsTheBoundAvatar",
    "HumanoidBindingTests.NavAgentType_Humanoid_MatchesTheBodyAndTheBake",
    "JackalTests.NavAgentType_Jackal_MatchesTheBodyAndTheBake",
    "JackalTests.Prefab_IsAnArticulationChainOfBuiltInComponentsOnly",
    "JackalTests.Drive_FindsItsLinksByName_AndWorksOutWhichWayIsForward",
    "JackalTests.WheelSpeeds_AreTheSkidSteerKinematics",
    "JackalTests.Payload_PutsTheLoadedRobotsCentreOfMassAtComHeight",
    "SceneBuilderV2Tests.Sun_PointsAwayFromItsCompassBearing",
    "SceneBuilderV2Tests.MotifMembers_AreNamedObjMotifSlashK",
    "SceneBuilderV2Tests.FeatureSolids_FaceOutward",
    "SceneBuilderV2Tests.Floor_TriangulatesAConcaveRoom",
    "SceneSpecV2DtoTests.Json_RejectsDuplicateKeysAndNonFiniteNumbers",
    "SceneSpecV2DtoTests.Json_CanonicalForm_SortsKeysByCodePointAndEscapesLikePython",
    "SceneBuilderV2Tests.HingedMover_CarvesWithItsLeaf",
    "SceneBuilderV2Tests.LightAttachedToAJackal_FollowsItsChassis",
    "CatalogueBakeTests.BakedModels_MeasureAsTheSidecarSays_WithABottomCentrePivot",
    "CatalogueBakeTests.VariantColours_AreDistinct_AndLeaveTheDefaultToTheModel",
    "CatalogueBakeTests.ABuiltBakedObject_IsALookOverTheCataloguesBox",
    "StaticGatesTests.BuiltBodies_AreTheSpecsBodies_AndFindTheSameProblems",
    "StaticGatesTests.ASeededLiftAndAShove_AreFoundInTheBuiltScene_AsTheSpecFindsThem",
    "PhysicsMaterialTests.FloorsWallsRampsAndGround_CarryTheTemplateFloorMaterial",
    "PhysicsMaterialTests.ObjectColliders_CarryTheirCataloguePhysicsMaterial",
    "PhysicsMaterialTests.MaterialVariants_PaintTheObject_InTheTemplatesColourOfTheVariant",
    "PhysicsMaterialTests.JackalWheels_CarryTheSpecsWheelFriction",
    "PhysicsMaterialTests.Template_RunsImprovedPatchFriction_DEC47",
    "PhysicsMaterialTests.HumanoidBaseOffset_IsTheSpecsAndMovesTheBodyNotTheHolder",
    "NamedGateTests.Catalogue_CoversEverythingTheSpecNames",
    "NamedGateTests.NoMagentaMaterials_EveryRendererHasMaterialsWithASupportedShader",
    "NamedGateTests.RobotSpawns_DoNotPenetrateAnything_BeyondTheStaticPenetrationThreshold",
    "NamedGateTests.Support_EveryObjectRestsWithinTheSupportThreshold_OnWhatItSupportIsDeclaredToBe",
    "NamedGateTests.RobotPath_ExistsFromSpawnThroughTheWaypointsToTheGoal_AtT0",
    "NamedGateTests.SpecifiedLights_ArePresentAtTheirSpecPoses_WithinTheLightPoseThresholds",
    "NamedGateTests.OneTransformAuthority_PerObjectAndRobot",
    "CaptureLabelTests.EveryRendererOfTheBuiltScene_GetsALabelClass_AndRobotsAreLabelledRobot",
    # the spec read back from the built scene (the spec-apply audit, contract section 17); they count
    # toward H.editmode_tests like the builder tests above
    "SpecApplicationTests.Shell_FloorsWallsAndOpenings_AreTheSpecs",
    "SpecApplicationTests.Shell_FeaturesGroundAndTiles_AreTheSpecs",
    "SpecApplicationTests.Objects_PoseBodyShadowsAndPlayback_AreTheSpecs",
    "SpecApplicationTests.Robots_BodyDriverRouteSpeedPayloadAndShadows_AreTheSpecs",
    "SpecApplicationTests.Lights_TypeIntensityShadowsPoseAndAttachment_AreTheSpecs",
    "SpecApplicationTests.Navigation_EverySurfaceBakesTheSpecsLayers",
    "SpecApplicationTests.PresentationCamera_IsTheSpecs",
)
PLAYMODE_ASSEMBLY = "SceneLab.V2.PlayModeTests"
PLAYMODE_REQUIRED_TESTS = (
    "HumanoidPlaceholderTests.Placeholder_HandsHangOutsideTheShoulders",
    "HumanoidPlaceholderTests.Placeholder_SwingEnvelope_StraightAndTurnsUpTo90Deg",
    "HumanoidPlaceholderTests.Placeholder_WalksThroughADoorwaySizedByTheRule",
    "HumanoidPlaceholderTests.Placeholder_ReplaysAreIdentical",
    "JackalDriveTests.WheelDriveUnits_AreSettledByAFreeSpin",
    "JackalDriveTests.T4_Drives5m_At0_5MPerSecond_ThenTurns90Degrees_AndReplaysAreIdentical",
    "JackalDriveTests.T5_Curb5cm_IsClimbed_Curb12cm_IsNot_RampTipsOnlyWithAHighCentreOfMass",
    "JackalDriveTests.T7_NavMesh_FlagsA040mDoor_PassesA100mDoor_AndReplaysAreIdentical",
    "JackalDriveTests.Follower_WalksADoorway_StopsToRotate_KeepsTheMargin_AndReplaysAreIdentical",
    "EpisodeTelemetryTests.Episode_WritesTelemetryV2_ForEveryRobot",
    "EpisodeTelemetryTests.Episode_MoversFollowTheirKeyframes",
    "EpisodeTelemetryTests.Episode_ReplaysAreIdentical",
    "EpisodeTelemetryTests.Episode_HingedMoversCarveWhereTheirLeafIs",
    "EpisodeTelemetryTests.Episode_LightsAttachedToARobotMoveWithIt",
    "EpisodeTelemetryTests.SavedScene_KeepsTheFloorAndObjectPhysicsMaterials",
    "JackalDriveTests.Friction_OnTheTemplateFloor_DecidesWhetherA15DegreeRampIsClimbed",
    "EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies",
    "HumanoidPlaceholderTests.Placeholder_PassesAThresholdedDoorUnderA2p1mLintel_WithoutAContact",
    "HumanoidPlaceholderTests.Placeholder_ClimbsAThresholdACurbAndARamp_WithoutAContactOrADetour",
    "EpisodeTelemetryTests.Episode_ToeColumns_AreFilledExactlyForAHumanoidWithToeBones",
    "EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs",
    "JackalDriveTests.HeldOutSwap_KeepsTheSpecsSpeedLimit_AndArrives",
    "JackalDriveTests.StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst",  # DEC-50
)
EVIDENCE = (
    "build_receipt.json",
    "build_phases.json",
    "hierarchy.json",
    "dto_roundtrip_report.json",
    "editmode.xml",
    "playmode.xml",
    "humanoid_placeholder.json",
    "replays.json",
    "unity_gates.json",
    "jackal_drive.json",
    "movers.json",
    "injection.json",
    "episode_inputs_applied.json",
)
EVIDENCE_DIRECTORIES = (
    "episode",
    "first_in_session",
    "replay_first",
    "replay_second",
    "replay_dump",  # Episode_ReplaysAreIdentical's three runs, written only with SCENELAB_REPLAY_DUMP=1 (a diagnosis switch)
    "validation_feet",
)  # telemetry v2 and the traces of the PlayMode episode (S3-B27); the validation's feet side file (ValidationHooks.cs, S3-B33)


def _load_stage_assets() -> Any:
    """``stage_assets`` of ``unity_v2_playmode.py`` (one implementation of the staging and its hash record for every launcher)."""
    path = Path(__file__).resolve().with_name("unity_v2_playmode.py")
    spec = importlib.util.spec_from_file_location("unity_v2_playmode_staging", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.stage_assets


def _project_settings_hashes(root: Path) -> dict[str, str]:
    """SHA-256 of every ProjectSettings file: a job must not rewrite the template's settings."""
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "ProjectSettings").rglob("*"))
        if path.is_file()
    }


SEED_EVIDENCE = (
    "playmode.xml",
    "playmode.log",
    "unity_gates.json",
    "replays.json",
    "jackal_drive.json",
    "movers.json",
    "humanoid_placeholder.json",
    "injection.json",  # the Unity-side fault a validation run applied (ValidationHooks.cs, S3-B33)
    "episode_inputs_applied.json",  # what the episode applied of in/episode.json (S3-B35)
)


# A test launch's editor has loaded the project, and the candidate's work can begin, once its log says this.
LOAD_MARKER = "[Project] Loading completed"
_STARTUP_UNLOAD = re.compile(r"Unloading \d+ Unused Serialized files")
_SHUTDOWN_NOISE = (
    "Application is shutting down",
    "ALC ILPP context",
    "IPCStream",
    "Microsoft.Hosting.Lifetime",
    "Unity.ILPP.Runner",
)
# The load watchdog (23 Oct, the manager's approvals): a test launch that has not loaded by its bound is an editor
# hang, stopped and re-run as infrastructure; a build launch prints no load marker, so past its bound a build whose log
# still ends on its start-up unload (hung_before_load's build rule, read live) is one. The bounds live in the frozen
# infrastructure policy (p99.9 x 1.5 of the measured load times and, for builds, of the healthy build launches' times).
# Why a launch was stopped: the job's time ran out (the candidate's outcome), the editor hung before it loaded the
# project (infrastructure), or the launch passed the suite's per-launch backstop (infrastructure, suite_timeout).
STOPPED = {
    "job_timeout": "job_timeouts",
    "editor_hang": "editor_hangs",
    "suite_timeout": "suite_timeouts",
}


def _log_of(stage_args: list[str]) -> Path | None:
    if "-logFile" in stage_args:
        i = stage_args.index("-logFile")
        return Path(stage_args[i + 1]) if i + 1 < len(stage_args) else None
    return None


def hung_before_load(log: Path | None, stage: str) -> bool:
    """Whether a stopped launch never got past the editor's start-up, read from that launch's own log only: a test
    launch never logged LOAD_MARKER; a build launch (no marker) stalled at its start-up "Unloading N Unused Serialized
    files" with nothing logged after it but the kill's shutdown.  False when the log cannot be read: the launch is
    then read as before (a job timeout is the candidate's outcome)."""
    if log is None:
        return False
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if stage != "build":
        return LOAD_MARKER not in text
    last = None
    for match in _STARTUP_UNLOAD.finditer(text):
        last = match
    if last is None:
        return False
    after = text[last.end() :].splitlines()[1:]
    return not [
        line for line in after if line.strip() and not any(n in line for n in _SHUTDOWN_NOISE)
    ]


def _launch(
    lock: Any,
    workspace: Any,
    stage: str,
    stage_args: list[str],
    *,
    backstop_s: float,
    budget_s: float | None,
    job_started: float,
) -> tuple[int | None, str | None]:
    """One Unity launch: ``(exit code, None)``, or ``(None, why it was stopped)`` (a key of STOPPED).

    The launch's timeout is the per-launch backstop or, when lower, what is left of the job's budget (``--job-timeout-s``)
    counted from ``job_started``; every launch also has the load watchdog (a build its start-up-stall form).
    ``run_owned_process`` stops the launch's process tree when one of them fires.  A stopped launch whose own log shows it never loaded the project is an editor
    hang (infrastructure); otherwise the job's budget is a job timeout (the candidate's outcome) and the backstop a
    suite timeout (infrastructure).  A job with nothing left launches nothing.  A process tree that would not stop
    raises as before (a worker fault)."""
    remaining = backstop_s if budget_s is None else budget_s - (time.monotonic() - job_started)
    if remaining <= 0:
        return None, "job_timeout"
    by_job = budget_s is not None and remaining < backstop_s
    log = _log_of(stage_args)
    bound = LOAD_WATCHDOG_S.get(stage)
    launched = time.monotonic()
    loaded = False

    def watchdog() -> bool:
        nonlocal loaded
        if bound is None or loaded or log is None or time.monotonic() - launched < bound:
            return False
        if stage == "build":
            # past the bound a healthy build has exited; one still stalled at its start-up unload has hung (an
            # unreadable log, or a build that got past that line, runs on to its job timeout or backstop)
            return hung_before_load(log, stage)
        try:
            loaded = LOAD_MARKER in log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False  # an unreadable log never stops a launch
        return not loaded

    try:
        return int(
            unity_cli.run_stage(
                lock,
                workspace,
                stage,
                stage_args,
                timeout_s=min(remaining, backstop_s),
                cancel_check=watchdog if bound is not None else None,
            ).exit_code
        ), None
    except SceneLabError as exc:
        if exc.code != ErrorCode.CANCELLED:
            raise
        return (
            None,
            "editor_hang",
        )  # the watchdog: past its bound without the load marker, or a build stalled
    except subprocess.TimeoutExpired as exc:
        if exc.stderr:  # the cleanup's "did not disappear": a worker fault
            raise
        if hung_before_load(log, stage):
            return None, "editor_hang"
        return None, "job_timeout" if by_job else "suite_timeout"


def _collect_seed_evidence(workspace_out: Path, destination: Path) -> None:
    """Move one PlayMode launch's evidence to ``destination`` and clear it from the workspace, so that the next seed's launch starts from nothing."""
    for name in SEED_EVIDENCE:
        source = workspace_out / name
        if source.is_file():
            shutil.copy2(source, destination / name)
            source.unlink()
    for directory in EVIDENCE_DIRECTORIES:
        source_dir = workspace_out / directory
        if source_dir.is_dir():
            shutil.copytree(source_dir, destination / directory)
            shutil.rmtree(source_dir)


def _seed_shader_cache(
    args: argparse.Namespace,
    lock: Any,
    workspace_root: Path,
    catalogue_bytes: bytes,
    library_seeded: bool,
    lock_v2: Any = None,
) -> tuple[dict[str, Any], shader_cache.CacheKey | None]:
    """Seed the workspace from the keyed shader-cache store before its first launch (S3-B32). In auto mode whatever goes
    wrong is recorded and the job runs unseeded, as before the store existed; in locked mode it is ATTENTION."""
    record: dict[str, Any] = {"mode": args.shader_cache, "seeded": False}
    if args.shader_cache == "off":
        return record, None
    if args.shader_cache == "locked":
        return _seed_locked(args, lock, lock_v2, workspace_root, catalogue_bytes, record)
    if library_seeded:
        record["reason"] = "--library-seed given: the store is not used"
        return record, None
    try:
        key = shader_cache.CacheKey(
            unity_version=lock.editor_version,
            graphics_api=lock.graphics_api or "default",
            template_sha256=template_sha256(workspace_root),
            catalogue_sha256=hashlib.sha256(catalogue_bytes).hexdigest(),
        )
        store = args.shader_cache_store or shader_cache.store_root()
        record.update({"store": str(store), "key": key.as_json(), "key_id": key.key_id()})
        entry, reason = shader_cache.lookup(key, store)
        record["reason"] = reason
        if entry is not None:
            record["seeded_paths"] = shader_cache.seed(entry, workspace_root)
            record.update(
                {"seeded": True, "cache_sha256": entry.cache_sha256, "files": entry.files}
            )
        return record, key
    except Exception as exc:  # the store must never fail a job
        record["reason"] = f"store not used: {type(exc).__name__}: {exc}"
        return record, None


def _seed_locked(
    args: argparse.Namespace,
    lock: Any,
    lock_v2: Any,
    workspace_root: Path,
    catalogue_bytes: bytes,
    record: dict[str, Any],
) -> tuple[dict[str, Any], shader_cache.CacheKey | None]:
    """A campaign job: seed only from the cache the stage 3 runtime lock pins for the job's key; anything else is
    ATTENTION, never a silent compile (an unseeded job costs about 8 s more and would unbalance KD7's per-cell
    worker-seconds)."""
    try:
        key = shader_cache.CacheKey(
            unity_version=lock.editor_version,
            graphics_api=lock.graphics_api or "default",
            template_sha256=template_sha256(workspace_root),
            catalogue_sha256=hashlib.sha256(catalogue_bytes).hexdigest(),
        )
        store = args.shader_cache_store or shader_cache.store_root()
        record.update({"store": str(store), "key": key.as_json(), "key_id": key.key_id()})
        pin = lock_v2.pin_for(key.key_id())
        if pin is None:
            raise ShaderCacheAttention(
                f"the stage 3 runtime lock pins no shader cache for key {key.key_id()}", record
            )
        record["pinned_cache_sha256"] = pin.cache_sha256
        entry, reason = shader_cache.lookup(key, store)
        if entry is None or entry.cache_sha256 != pin.cache_sha256:
            observed = entry.cache_sha256 if entry is not None else None
            raise ShaderCacheAttention(
                f"the pinned shader cache {pin.cache_sha256} is not usable: {reason}"
                + (f" (the store holds {observed})" if observed else ""),
                {**record, "reason": reason},
            )
        record["seeded_paths"] = shader_cache.seed(entry, workspace_root)
        record.update(
            {
                "seeded": True,
                "reason": "pinned hit",
                "cache_sha256": entry.cache_sha256,
                "files": entry.files,
            }
        )
        return record, key
    except ShaderCacheAttention:
        raise
    except Exception as exc:  # in a locked job a store error is a stop, not a compile
        raise ShaderCacheAttention(
            f"shader-cache store error: {type(exc).__name__}: {exc}", record
        ) from exc


def _publish_shader_cache(
    args: argparse.Namespace,
    record: dict[str, Any],
    key: shader_cache.CacheKey | None,
    workspace_root: Path,
    summary: dict[str, Any],
    source: dict[str, Any],
) -> dict[str, Any]:
    """Publish this job's cache when its key had no entry and the job passed (a complete cache, built once per key).
    Only in auto mode: a locked campaign job never publishes."""
    if args.shader_cache != "auto":
        return record
    if key is None or record.get("seeded") or record.get("reason") != "no entry for the key":
        return record
    if not summary.get("passed"):
        return {**record, "published": False, "publish_reason": "the job did not pass"}
    try:
        entry, reason = shader_cache.publish(
            workspace_root,
            key,
            args.shader_cache_store or shader_cache.store_root(),
            source=source,
        )
    except Exception as exc:  # the store must never fail a job
        return {**record, "published": False, "publish_reason": f"{type(exc).__name__}: {exc}"}
    published = {"published": entry is not None, "publish_reason": reason}
    if entry is not None:
        published.update({"cache_sha256": entry.cache_sha256, "files": entry.files})
    return {**record, **published}


def check_suite(xml_path: Path, required: tuple[str, ...]) -> dict[str, Any]:
    """Every named test executed and passed, nothing failed or skipped, totals self-consistent."""
    try:
        root = ElementTree.fromstring(xml_path.read_bytes())
    except (OSError, ElementTree.ParseError) as exc:
        return {"passed": False, "error": f"unreadable {xml_path.name}: {exc}"}
    cases = list(root.iter("test-case"))
    names = [case.get("fullname", "") for case in cases]
    missing = [name for name in required if not any(full.endswith(name) for full in names)]
    failed = [case.get("fullname") for case in cases if case.get("result") != "Passed"]
    passed = (
        root.tag == "test-run"
        and root.get("result") == "Passed"
        and int(root.get("failed", "0")) == 0
        and int(root.get("skipped", "0")) == 0
        and not missing
        and not failed
    )
    return {
        "passed": passed,
        "total": int(root.get("total", "0")),
        "executed": len(cases),
        "missing": missing,
        "failed": failed,
        "names": sorted(names),
    }


def main(argv: list[str] | None = None) -> int:
    # a campaign job's clock (--job-timeout-s) counts its staging too
    job_started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--spec", type=Path, required=True, help="a SceneSpec v2 (any JSON layout)")
    parser.add_argument("--catalogue", type=Path, required=True, help="its Catalogue v2")
    parser.add_argument(
        "--goal",
        type=Path,
        default=None,
        help="the task's GoalSpec v2: stages its capture profile as in/capture_profile.json, so the first episode records the canonical frames and the probe streams (S3-B30); without it no camera frames are captured",
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--template", type=Path, default=None, help="default: UnityProjectV2/")
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=900.0,
        help="per launch (a backstop under --job-timeout-s)",
    )
    parser.add_argument(
        "--job-timeout-s",
        type=float,
        default=None,
        help=(
            "a campaign's job timeout (06 section 3: burn-in p99 x 1.15): a job's staging, build, EditMode and PlayMode "
            "together, counted from the suite's start, and each replay seed a job of its own (the shared part before the "
            "seeds plus its own PlayMode). The launch that passes it is stopped with its process tree and recorded with "
            "job_timeout; the job's later launches do not run. The candidate's outcome, not an error"
        ),
    )
    parser.add_argument(
        "--job-worker-count",
        type=int,
        default=None,
        help="pass -job-worker-count N to the PlayMode launch (a trial: one worker makes PhysX's island solving single-threaded)",
    )
    parser.add_argument("--keep-workspace", action="store_true")
    parser.add_argument(
        "--stage",
        action="append",
        default=[],
        metavar="SRC=DEST",
        help=(
            "copy the tree SRC into the workspace at DEST (a path under Assets/) before anything runs: bytes that stay outside git (Tier 2: A02, Unity Starter Assets). "
            "The editor then imports them once (a launch of its own) and the spec's template hash is the staged workspace's; the template itself is untouched"
        ),
    )
    parser.add_argument(
        "--stage-hashes",
        type=Path,
        default=None,
        help="JSON {path relative to SRC: sha256} that every staged file must match (the operator's record) and that no staged file may lack",
    )
    parser.add_argument(
        "--playmode", action="store_true", help="also run the SceneLab.V2.PlayModeTests assembly"
    )
    parser.add_argument(
        "--seeds",
        default=None,
        help=(
            "comma-separated episode seeds (implies --playmode): Build and EditMode run once, then one fresh PlayMode launch per seed "
            "with in/episode.json carrying that seed; each launch's evidence goes to <out>/seed_<n>/ (S3-B33 validation runs)"
        ),
    )
    parser.add_argument(
        "--episode-inputs",
        choices=("seed", "v2"),
        default="seed",
        help=(
            "what each seed's in/episode.json carries: 'seed' (the default) only the seed and the spec's hash, a nominal episode; 'v2' the whole "
            "EpisodeInputsV2 of make_episode_inputs_v2 (S3-B35: the seed set's spawn, light and mover perturbations, seed 66's controller swap, "
            "the held-out camera with --dm1a-promoted), which the episode applies; a copy goes to <out>/seed_<n>/episode_inputs.json"
        ),
    )
    parser.add_argument(
        "--dm1a-promoted",
        action="store_true",
        help="with --episode-inputs v2: DM1a counts as promoted, so a held-out seed's inputs ask for the held-out camera (05 section 12.1)",
    )
    parser.add_argument(
        "--shader-cache",
        choices=("auto", "off", "locked"),
        default="auto",
        help=(
            "auto (the default): seed the workspace's Library/ShaderCache from the keyed store before the first launch "
            "(workers.shader_cache: Unity version, graphics API, the workspace's template hash, the catalogue's hash), "
            "and publish this job's cache when the key has none and the job passed; a missing or broken entry just "
            "compiles, never fails the job. off: neither. locked (campaigns): the worker is verified against the stage 3 "
            "runtime lock (--runtime-v2-lock), the workspace is seeded only from the cache it pins for the job's key, "
            "nothing is published, and anything missing, damaged or mismatched stops the job before any launch with "
            "ATTENTION (exit 3) (S3-B32)"
        ),
    )
    parser.add_argument(
        "--runtime-v2-lock",
        type=Path,
        default=None,
        help="with --shader-cache locked: the stage 3 runtime lock (default config/runtime.v2.lock.json)",
    )
    parser.add_argument(
        "--shader-cache-store",
        type=Path,
        default=None,
        help="the store's directory (default SCENELAB_SHADER_CACHE_STORE or /data/scenelab-assets/shader-cache)",
    )
    parser.add_argument(
        "--library-seed",
        action="append",
        default=[],
        metavar="SRC=REL",
        help=(
            "copy the directory or file SRC to the workspace's Library/REL before the first launch (a trial of S3-B32's warm "
            "snapshot, e.g. a ShaderCache another job's workspace left); the template and its hash are untouched"
        ),
    )
    parser.add_argument(
        "--playmode-filter",
        default=None,
        help="a full NUnit test name: the PlayMode launches run only that test, which must then be executed and passed (the episode and its mirrors come from one test)",
    )
    args = parser.parse_args(argv)
    seeds = [int(part) for part in args.seeds.split(",")] if args.seeds else []
    if seeds:
        args.playmode = True
    if args.episode_inputs == "v2":
        try:
            for seed in seeds:
                seed_set(seed)
        except ValueError as exc:
            emit({"error": f"--episode-inputs v2: {exc}"})
            return 2

    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        emit({"error": f"{out} is not empty"})
        return 2
    out.mkdir(parents=True, exist_ok=True)
    template = (args.template or repo_root() / "UnityProjectV2").resolve()

    lock_v2 = None
    if args.shader_cache == "locked":
        if args.library_seed:
            emit(
                {
                    "error": "--library-seed is a trial option; a locked campaign job seeds only from its lock"
                }
            )
            return 2
        lock_v2_path = args.runtime_v2_lock or repo_root() / "config" / "runtime.v2.lock.json"
        try:
            lock_v2 = load_runtime_v2_lock(lock_v2_path)
        except (OSError, ValueError) as exc:
            return _attention(out, f"no usable stage 3 runtime lock at {lock_v2_path}: {exc}")
        lock = as_runtime_lock(lock_v2, repo_root())
    else:
        lock = load_runtime_lock(args.runtime_lock)
    verification = verify_runtime(lock)
    if not verification.valid and lock_v2 is not None:
        failed = [c.name for c in verification.checks if not c.passed]
        return _attention(out, f"the worker does not match the stage 3 runtime lock: {failed}")
    if not verification.valid:
        emit(
            {
                "error": "runtime verification failed",
                "failed": [c.name for c in verification.checks if not c.passed],
            }
        )
        return 1
    packages_lock = hashlib.sha256(
        (template / "Packages" / "packages-lock.json").read_bytes()
    ).hexdigest()
    if packages_lock != lock.packages_lock_sha256:
        emit(
            {
                "error": "the v2 template's packages differ from the pinned ones",
                "observed": packages_lock,
            }
        )
        return 1

    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    spec = SceneSpec.model_validate_json(args.spec.read_bytes())
    template_hash = template_sha256(template)
    base_template_hash = template_hash  # before any staging: the template a staged key was built on
    spec = spec.model_copy(
        update={
            "template_ref": spec.template_ref.model_copy(update={"template_sha256": template_hash})
        }
    )
    spec = SceneSpec.model_validate(spec.to_jsonable())
    spec_bytes = spec.canonical_json()
    catalogue_bytes = catalogue.canonical_json()

    workspace = unity_cli.prepare_workspace(
        template, spec_bytes=spec_bytes, episode_bytes=canonical_json_bytes({}), var_root=var_dir()
    )
    library_seeded: list[str] = []
    for seed in args.library_seed:
        source, _, rel = seed.partition("=")
        target = workspace.root / "Library" / rel
        if not rel or ".." in Path(rel).parts or not Path(source).exists():
            emit(
                {
                    "error": f"--library-seed wants SRC=REL with SRC an existing path and REL under Library/, got {seed!r}"
                }
            )
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        if Path(source).is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
        library_seeded.append(f"Library/{rel}")
    staged: dict[str, Any] = {}
    if args.stage:
        hashes = (
            json.loads(args.stage_hashes.read_text(encoding="utf-8")) if args.stage_hashes else None
        )
        try:
            staged = _load_stage_assets()(workspace.root, args.stage, hashes)
        except ValueError as exc:
            emit({"error": f"staging failed: {exc}"})
            return 2
    try:
        cache_record, cache_key = _seed_shader_cache(
            args, lock, workspace.root, catalogue_bytes, bool(library_seeded), lock_v2
        )
    except ShaderCacheAttention as exc:
        if not args.keep_workspace:
            shutil.rmtree(workspace.root, ignore_errors=True)
        return _attention(out, str(exc), exc.record)
    if args.stage:
        import_result = unity_cli.run_stage(
            lock,
            workspace,
            "import",
            [
                "-batchmode",
                "-quit",
                "-projectPath",
                str(workspace.root),
                "-logFile",
                str(workspace.out / "import.log"),
            ],
            timeout_s=args.timeout_s,
        )
        if import_result.exit_code != 0:
            emit({"error": "the editor's import of the staged assets failed", "log": "import.log"})
            return 1
        # The spec pins the hash of the workspace the build sees: the template plus the staged bytes as the editor left them after importing.
        template_hash = template_sha256(workspace.root)
        spec = spec.model_copy(
            update={
                "template_ref": spec.template_ref.model_copy(
                    update={"template_sha256": template_hash}
                )
            }
        )
        spec = SceneSpec.model_validate(spec.to_jsonable())
        spec_bytes = spec.canonical_json()
        workspace.spec_path.write_bytes(spec_bytes)
    settings_before = _project_settings_hashes(workspace.root)
    catalogue_path = workspace.root / "in" / "catalogue.json"
    catalogue_path.write_bytes(catalogue_bytes)
    profile_sha: str | None = None
    if args.goal is not None:
        profile = capture_profile(GoalSpec.model_validate_json(args.goal.read_bytes()))
        (workspace.root / "in" / "capture_profile.json").write_bytes(profile.canonical_json())
        profile_sha = profile.sha256()
    project, results = str(workspace.root), str(workspace.out)
    stages = [
        (
            "build",
            [
                "-batchmode",
                "-quit",
                "-projectPath",
                project,
                "-executeMethod",
                BUILD_METHOD,
                "-sceneLabSpec",
                str(workspace.spec_path),
                "-sceneLabCatalogue",
                str(catalogue_path),
                "-sceneLabOut",
                results,
                "-logFile",
                str(workspace.out / "editor.log"),
            ],
        ),
        (
            "editmode",
            [
                "-batchmode",
                "-runTests",
                "-projectPath",
                project,
                "-testPlatform",
                "EditMode",
                "-assemblyNames",
                TEST_ASSEMBLY,
                "-testResults",
                str(workspace.out / "editmode.xml"),
                "-sceneLabOut",
                results,
                "-logFile",
                str(workspace.out / "editmode.log"),
            ],
        ),
    ]
    playmode_args = [
        "-batchmode",
        "-runTests",
        "-projectPath",
        project,
        "-testPlatform",
        "PlayMode",
        "-assemblyNames",
        PLAYMODE_ASSEMBLY,
        "-testResults",
        str(workspace.out / "playmode.xml"),
        "-sceneLabOut",
        results,
        "-logFile",
        str(workspace.out / "playmode.log"),
        *(["-testFilter", args.playmode_filter] if args.playmode_filter else []),
        *(
            ["-job-worker-count", str(args.job_worker_count)]
            if args.job_worker_count is not None
            else []
        ),
    ]
    playmode_required = (
        (args.playmode_filter.rsplit(".", 2)[-2] + "." + args.playmode_filter.rsplit(".", 1)[-1],)
        if args.playmode_filter
        else PLAYMODE_REQUIRED_TESTS
    )
    if args.playmode and not seeds:
        stages.append(("playmode", playmode_args))
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "spec": str(args.spec),
        "spec_file_sha256": hashlib.sha256(args.spec.read_bytes()).hexdigest(),
        "spec_sha256": spec.sha256(),
        "catalogue": str(args.catalogue),
        "catalogue_sha256": catalogue.sha256(),
        "goal": str(args.goal) if args.goal is not None else None,
        "capture_profile_sha256": profile_sha,
        "template": template.name,
        "template_sha256": template_hash,
        "runtime_lock_sha256": verification.runtime_lock_sha256,
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "graphics_api": lock.graphics_api,
        "workspace": str(workspace.root),
        "library_seeded": library_seeded,
        "job_worker_count": args.job_worker_count,
        "staged": staged,
        "stages": [],
        "job_timeout_s": args.job_timeout_s,
        **{key: [] for key in STOPPED.values()},
    }
    ok = True
    for stage, stage_args in stages:
        started = time.monotonic()
        exit_code, stopped = _launch(
            lock,
            workspace,
            stage,
            stage_args,
            backstop_s=args.timeout_s,
            budget_s=args.job_timeout_s,
            job_started=job_started,
        )
        summary["stages"].append(
            {
                "stage": stage,
                "exit_code": exit_code,
                "seconds": round(time.monotonic() - started, 1),
                **({"stopped": stopped} if stopped else {}),
                **({"job_timeout": True} if stopped == "job_timeout" else {}),
            }
        )
        if stopped is not None:  # none of the job's later launches runs
            ok = False
            summary[STOPPED[stopped]].append(stage)
            break
        if exit_code != 0:
            ok = False
            if stage == "build":
                break  # the test launches need the built scene; a failed suite still lets the next run

    seed_results: dict[str, Any] = {}
    if seeds and summary["stages"][0]["exit_code"] == 0:
        spec_sha = hashlib.sha256(spec_bytes).hexdigest()
        # every seed's job shares the staging, build and EditMode (the ledger's replay jobs count it too)
        before_seeds = time.monotonic() - job_started
        summary["seeds_shared_s"] = round(before_seeds, 1)
        for seed in seeds:
            if args.episode_inputs == "v2":
                episode_bytes = make_episode_inputs_v2(
                    spec, seed, dm1a_promoted=args.dm1a_promoted
                ).canonical_json()
            else:
                episode_bytes = canonical_json_bytes(
                    {"seed": seed, "seed_set": "replay", "spec_sha256": spec_sha}
                )
            workspace.episode_path.write_bytes(episode_bytes)
            started = time.monotonic()
            exit_code, stopped = _launch(
                lock,
                workspace,
                "playmode",
                playmode_args,
                backstop_s=args.timeout_s,
                budget_s=args.job_timeout_s,
                job_started=started - before_seeds,
            )
            seconds = round(time.monotonic() - started, 1)
            timed_out = {"job_timeout": True} if stopped == "job_timeout" else {}
            summary["stages"].append(
                {
                    "stage": f"playmode_seed_{seed}",
                    "exit_code": exit_code,
                    "seconds": seconds,
                    **({"stopped": stopped} if stopped else {}),
                    **timed_out,
                }
            )
            if stopped is not None:
                summary[STOPPED[stopped]].append(f"playmode_seed_{seed}")
            suite_of_seed = check_suite(workspace.out / "playmode.xml", playmode_required)
            seed_dir = out / f"seed_{seed}"
            seed_dir.mkdir()
            _collect_seed_evidence(workspace.out, seed_dir)
            (seed_dir / "episode_inputs.json").write_bytes(episode_bytes)
            receipt_of_seed = seed_dir / "episode" / "episode_receipt.json"
            seed_results[str(seed)] = {
                "exit_code": exit_code,
                "seconds": seconds,
                "suite": suite_of_seed,
                "episode_receipt": json.loads(receipt_of_seed.read_text(encoding="utf-8"))
                if receipt_of_seed.is_file()
                else None,
                **timed_out,
            }
            ok = ok and exit_code == 0
            if stopped in ("editor_hang", "suite_timeout"):
                break  # infrastructure: the whole replay call runs again, so no later seed is launched

    receipt_path = workspace.out / "build_receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
    suite = check_suite(workspace.out / "editmode.xml", REQUIRED_TESTS)
    dto = workspace.out / "dto_roundtrip.json"
    dto_identical = dto.is_file() and dto.read_bytes() == spec_bytes
    settings_after = _project_settings_hashes(workspace.root)
    summary["project_settings_changed"] = sorted(
        name
        for name in set(settings_before) | set(settings_after)
        if settings_before.get(name) != settings_after.get(name)
    )
    summary["build_success"] = bool(receipt.get("success"))
    summary["editmode"] = suite
    summary["dto_roundtrip_byte_identical"] = dto_identical
    summary["passed"] = ok and summary["build_success"] and suite["passed"] and dto_identical
    if seeds:
        summary["episode_inputs"] = {
            "form": args.episode_inputs,
            "dm1a_promoted": args.dm1a_promoted if args.episode_inputs == "v2" else None,
        }
        summary["playmode_seeds"] = seed_results
        summary["playmode"] = {
            "passed": len(seed_results) == len(seeds)
            and all(item["suite"]["passed"] for item in seed_results.values()),
            "seeds": seeds,
        }
        summary["passed"] = summary["passed"] and summary["playmode"]["passed"]
    elif args.playmode:
        playmode = check_suite(workspace.out / "playmode.xml", playmode_required)
        summary["playmode"] = playmode
        summary["passed"] = summary["passed"] and playmode["passed"]

    for name in EVIDENCE:
        source = workspace.out / name
        if source.is_file():
            shutil.copy2(source, out / name)
    for directory in EVIDENCE_DIRECTORIES:
        source_dir = workspace.out / directory
        if source_dir.is_dir():
            shutil.copytree(source_dir, out / directory)
    receipt_file = out / "episode" / "episode_receipt.json"
    if receipt_file.is_file():
        summary["episode"] = json.loads(receipt_file.read_text(encoding="utf-8"))
    for log in ("editor.log", "editmode.log", "playmode.log"):
        source = workspace.out / log
        if source.is_file():
            shutil.copy2(source, out / log)
    summary["shader_cache"] = _publish_shader_cache(
        args,
        cache_record,
        cache_key,
        workspace.root,
        summary,
        {
            "spec_sha256": spec.sha256(),
            "out": str(out),
            "template_sha256": base_template_hash,
            "staged": sorted(staged) if isinstance(staged, dict) else [],
        },
    )
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(summary)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
