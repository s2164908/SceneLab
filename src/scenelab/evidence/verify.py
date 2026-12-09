"""Independent manifest verification and hard-gate evaluation (plan T05).

The verifier reads only stored artifacts: XML executed-test counts, CSV telemetry, hierarchy and
frame bytes are recomputed here and compared against the job the manifest claims to describe.
Unity's own gate report is never trusted.
"""

from __future__ import annotations

import io
import json
import math
import uuid

import numpy as np
from defusedxml import ElementTree
from PIL import Image

from scenelab.contracts.evidence import (
    FRAME_IDS,
    REQUIRED_SCENE_OBJECTS,
    ArtifactKind,
    EvidenceManifest,
    ExecutionJob,
    GateCheck,
    HardGateReport,
    MaskLabel,
    VerificationFailure,
    VerificationReport,
)
from scenelab.contracts.goals import HARD_GATES, HardGateMetric
from scenelab.evidence.metrics import calculate_metrics
from scenelab.storage.artifacts import ArtifactReader

REQUIRED_TEST_NAMES: dict[str, tuple[str, ...]] = {
    "editmode_tests_passed": (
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
    "playmode_tests_passed": (
        "RobotNavigationTests.ReachesGoalWithin30s",
        "RobotNavigationTests.NoPipeWallContacts",
        "RobotNavigationTests.PenetrationAtMost1cm",
        "RobotNavigationTests.ClearanceAtLeast5cm",
        "RobotNavigationTests.TelemetryHas1501Rows",
        "EvidenceCaptureTests.CaptureNineFrames",
        "RuntimeSmokeTests.PlayMode_Smoke",
    ),
}


def _failure(
    failures: list[VerificationFailure],
    code: str,
    message: str,
    artifact_id: uuid.UUID | None = None,
) -> None:
    failures.append(VerificationFailure(code=code, message=message[:500], artifact_id=artifact_id))


def _xml_suite(payload: bytes, gate: str, failures: list[VerificationFailure]) -> None:
    try:
        root = ElementTree.fromstring(payload)
    except ElementTree.ParseError as exc:
        _failure(failures, "xml_unreadable", f"{gate}: {exc}")
        return
    if root.tag != "test-run" or root.get("result") != "Passed":
        _failure(failures, "xml_not_passed", f"{gate}: test-run result {root.get('result')!r}")
    if int(root.get("failed", "0")) or int(root.get("skipped", "0")):
        _failure(
            failures,
            "xml_failed_or_skipped",
            f"{gate}: failed={root.get('failed')} skipped={root.get('skipped')}",
        )
    cases = list(root.iter("test-case"))
    if not cases:
        _failure(failures, "xml_no_tests", f"{gate}: no test cases executed")
        return
    if int(root.get("total", "0")) != len(cases):
        _failure(failures, "xml_totals", f"{gate}: total does not match executed cases")
    names = {case.get("fullname", "") for case in cases}
    missing = [
        name for name in REQUIRED_TEST_NAMES[gate] if not any(full.endswith(name) for full in names)
    ]
    if missing:
        _failure(failures, "xml_missing_tests", f"{gate}: missing {missing!r}")


def verify_manifest(
    manifest: EvidenceManifest,
    expected: ExecutionJob,
    reader: ArtifactReader,
    *,
    allow_simulated: bool = False,
) -> VerificationReport:
    failures: list[VerificationFailure] = []
    if manifest.hardware_profile.simulated and not allow_simulated:
        _failure(
            failures,
            "simulated_evidence_rejected",
            "hardware_profile.simulated=true: simulated evidence can never satisfy H",
        )
    if manifest.run_id != expected.run_id or manifest.candidate_id != expected.candidate_id:
        _failure(failures, "wrong_job_identity", "manifest does not describe the expected job")
    if manifest.job_id != expected.job_id or manifest.attempt != expected.attempt:
        _failure(failures, "wrong_attempt", "manifest job/attempt does not match")
    if manifest.fencing_token != max(1, expected.fencing_token):
        _failure(
            failures,
            "stale_fencing_token",
            f"manifest token {manifest.fencing_token} != expected {expected.fencing_token}",
        )
    if manifest.spec_sha256 != expected.candidate_snapshot_sha256:
        _failure(failures, "wrong_spec_hash", "manifest spec hash does not match the candidate")
    if manifest.seed != expected.seed:
        _failure(
            failures, "wrong_seed", f"manifest seed {manifest.seed} != job seed {expected.seed}"
        )
    if [frame.frame_id for frame in manifest.frames] != list(FRAME_IDS):
        _failure(failures, "frame_set", "frames are not the canonical nine in order")
    payloads: dict = {}
    for ref in manifest.artifacts:
        try:
            payloads[ref.artifact_id] = reader.read(ref)
        except Exception as exc:  # unreadable or corrupt content is a verification failure
            _failure(failures, "artifact_unreadable", f"{ref.kind.value}: {exc}", ref.artifact_id)
    for frame in manifest.frames:
        rgb = manifest.artifact(frame.rgb_artifact_id)
        exr = manifest.artifact(frame.linear_hdr_artifact_id)
        mask = manifest.artifact(frame.mask_artifact_id)
        if rgb is None or exr is None or mask is None:
            _failure(failures, "frame_artifact_missing", f"{frame.frame_id} lacks artifacts")
            continue
        for ref, kind, expected_mode in (
            (rgb, ArtifactKind.RGB, "RGB"),
            (mask, ArtifactKind.MASK, None),
        ):
            payload = payloads.get(ref.artifact_id)
            if payload is None:
                continue
            try:
                with Image.open(io.BytesIO(payload)) as image:
                    image.load()
                    if image.size != (1280, 720):
                        _failure(
                            failures,
                            "frame_dimensions",
                            f"{frame.frame_id} {kind.value} is {image.size}",
                            ref.artifact_id,
                        )
                    if kind is ArtifactKind.RGB and image.mode != expected_mode:
                        _failure(
                            failures,
                            "frame_mode",
                            f"{frame.frame_id} RGB mode {image.mode}",
                            ref.artifact_id,
                        )
                    if kind is ArtifactKind.MASK:
                        array = np.asarray(image)
                        # The contract owns the label set (SUPPORT_DECK is 6), not a copy of it here.
                        allowed = {int(label) for label in MaskLabel}
                        unknown = sorted(set(int(v) for v in np.unique(array)) - allowed)
                        if unknown:
                            _failure(
                                failures,
                                "mask_labels",
                                f"{frame.frame_id} mask labels {unknown!r}",
                                ref.artifact_id,
                            )
            except OSError as exc:
                _failure(failures, "frame_decode", f"{frame.frame_id}: {exc}", ref.artifact_id)
        if frame.rgb_artifact_id == frame.mask_artifact_id:
            _failure(failures, "frame_alignment", f"{frame.frame_id} reuses one artifact")
    for gate in ("editmode_tests_passed", "playmode_tests_passed"):
        ref_id = (
            manifest.editmode_xml_artifact_id
            if gate.startswith("editmode")
            else manifest.playmode_xml_artifact_id
        )
        payload = payloads.get(ref_id)
        if payload is None:
            _failure(failures, "xml_unreadable", f"{gate}: artifact not readable", ref_id)
            continue
        _xml_suite(payload, gate, failures)
    try:
        metrics = calculate_metrics(manifest, reader)
    except Exception as exc:
        _failure(failures, "metrics_unavailable", f"metrics could not be computed: {exc}")
        return VerificationReport(ok=False, failures=failures)
    if metrics.telemetry_rows != 1501:
        _failure(failures, "telemetry_rows", f"{metrics.telemetry_rows} rows")
    if not metrics.telemetry_finite:
        _failure(failures, "telemetry_finite", "telemetry contains non-finite values")
    return VerificationReport(ok=not failures, failures=failures)


def _check(
    metric: HardGateMetric,
    passed: bool,
    observed: float | int | bool | str | None,
    evidence_ref: str | None,
) -> GateCheck:
    spec = HARD_GATES[metric]
    return GateCheck(
        check_id=metric,
        passed=passed,
        observed=observed,
        expected=f"{spec.operator} {spec.target}",
        unit=spec.unit,
        evidence_ref=evidence_ref,
    )


def _passes(metric: HardGateMetric, observed: float | int | None) -> bool:
    """Apply the frozen GateSpec operator/tolerance to an observed number."""
    if observed is None:
        return False
    spec = HARD_GATES[metric]
    target = float(spec.target)
    tolerance = float(spec.tolerance)
    value = float(observed)
    if not math.isfinite(value):
        return False
    if spec.operator == "eq":
        return math.isclose(value, target, abs_tol=max(tolerance, 1e-6))
    if spec.operator == "gte":
        return value >= target - tolerance
    if spec.operator == "lte":
        return value <= target + tolerance
    return math.isclose(value, target, abs_tol=max(tolerance, 1e-9))


def evaluate_hard_gates(manifest: EvidenceManifest, reader: ArtifactReader) -> HardGateReport:
    metrics = calculate_metrics(manifest, reader)
    hierarchy_ref = manifest.artifact(manifest.hierarchy_artifact_id)
    if hierarchy_ref is None:
        raise ValueError("hierarchy artifact is not indexed by the manifest")
    hierarchy = json.loads(reader.read(hierarchy_ref).decode("utf-8"))
    checks: list[GateCheck] = []
    checks.append(
        _check(
            HardGateMetric.COMPILE_OK,
            manifest.compile_ok,
            1 if manifest.compile_ok else 0,
            "build_receipt",
        )
    )
    missing = int(hierarchy.get("missing_script_count", 999))
    checks.append(_check(HardGateMetric.MISSING_SCRIPT_COUNT, missing == 0, missing, "hierarchy"))
    object_names = {obj.get("name") for obj in hierarchy.get("objects", [])}
    required_ok = all(required.name in object_names for required in REQUIRED_SCENE_OBJECTS) and set(
        hierarchy.get("camera_ids", [])
    ) == {
        "chase",
        "interior_fixed",
        "exterior_fixed",
    }
    checks.append(
        _check(
            HardGateMetric.REQUIRED_OBJECTS_PRESENT,
            required_ok,
            1 if required_ok else 0,
            "hierarchy",
        )
    )
    checks.append(
        _check(
            HardGateMetric.PIPE_LENGTH_M,
            _passes(HardGateMetric.PIPE_LENGTH_M, metrics.pipe_length_m),
            metrics.pipe_length_m,
            "hierarchy",
        )
    )
    checks.append(
        _check(
            HardGateMetric.ROBOT_MAX_Z_M,
            _passes(HardGateMetric.ROBOT_MAX_Z_M, metrics.robot_max_z_m),
            metrics.robot_max_z_m,
            "telemetry",
        )
    )
    checks.append(
        _check(
            HardGateMetric.GOAL_REACHED_TIME_S,
            _passes(HardGateMetric.GOAL_REACHED_TIME_S, metrics.goal_reached_time_s),
            metrics.goal_reached_time_s,
            "telemetry",
        )
    )
    checks.append(
        _check(
            HardGateMetric.WALL_CONTACT_COUNT,
            metrics.wall_contact_count == 0,
            metrics.wall_contact_count,
            "telemetry",
        )
    )
    checks.append(
        _check(
            HardGateMetric.MAX_WALL_PENETRATION_M,
            _passes(HardGateMetric.MAX_WALL_PENETRATION_M, metrics.max_wall_penetration_m),
            metrics.max_wall_penetration_m,
            "telemetry",
        )
    )
    checks.append(
        _check(
            HardGateMetric.MIN_ENVELOPE_CLEARANCE_M,
            _passes(HardGateMetric.MIN_ENVELOPE_CLEARANCE_M, metrics.min_envelope_clearance_m),
            metrics.min_envelope_clearance_m,
            "telemetry",
        )
    )
    unhandled = _unhandled_exception_count(manifest, reader)
    checks.append(
        _check(
            HardGateMetric.UNHANDLED_EXCEPTION_COUNT,
            unhandled == 0,
            unhandled,
            "editor.log",
        )
    )
    fixed = float(hierarchy.get("fixed_timestep_s", -1.0))
    checks.append(
        _check(
            HardGateMetric.FIXED_TIMESTEP_S,
            _passes(HardGateMetric.FIXED_TIMESTEP_S, fixed),
            fixed,
            "hierarchy",
        )
    )
    complete = (
        len(manifest.frames) == len(FRAME_IDS)
        and all(
            manifest.artifact(frame.rgb_artifact_id) is not None
            and manifest.artifact(frame.linear_hdr_artifact_id) is not None
            and manifest.artifact(frame.mask_artifact_id) is not None
            for frame in manifest.frames
        )
        and metrics.telemetry_rows == 1501
        and metrics.telemetry_finite
    )
    checks.append(
        _check(HardGateMetric.EVIDENCE_COMPLETE, complete, 1 if complete else 0, "manifest")
    )
    # Test-gate observations come from the XML payloads; the verifier's XML check API is reused.
    for gate, metric in (
        ("editmode_tests_passed", HardGateMetric.EDITMODE_TESTS_PASSED),
        ("playmode_tests_passed", HardGateMetric.PLAYMODE_TESTS_PASSED),
    ):
        ref_id = (
            manifest.editmode_xml_artifact_id
            if gate.startswith("editmode")
            else manifest.playmode_xml_artifact_id
        )
        failures: list[VerificationFailure] = []
        ref = manifest.artifact(ref_id)
        if ref is None:
            _failure(failures, "xml_unreadable", f"{gate}: artifact not indexed")
        else:
            _xml_suite(reader.read(ref), gate, failures)
        checks.append(_check(metric, not failures, 1 if not failures else 0, gate))
    return HardGateReport(
        report_id=uuid.uuid5(uuid.NAMESPACE_URL, f"{manifest.manifest_id}:gates"),
        manifest_sha256=manifest.sha256(),
        valid=len(checks) == len(HARD_GATES) and all(check.passed for check in checks),
        checks=checks,
    )


def _unhandled_exception_count(manifest: EvidenceManifest, reader: ArtifactReader) -> int:
    for ref in manifest.artifacts:
        if ref.kind is not ArtifactKind.EDITOR_LOG:
            continue
        text = reader.read(ref).decode("utf-8", errors="replace")
        count = 0
        for line in text.splitlines():
            lowered = line.lower()
            if "unhandled exception" in lowered or "fatal error" in lowered:
                count += 1
        return count
    return 1
