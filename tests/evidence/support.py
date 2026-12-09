"""Synthetic capture directories for evidence-layer tests (no Unity run)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import OpenEXR
from PIL import Image

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.evidence import (
    CAPTURE_TIMES_S,
    TELEMETRY_COLUMNS,
    TELEMETRY_ROWS,
    ExecutionJob,
    JobKind,
    JobStatus,
)
from scenelab.contracts.scene import CAMERA_IDS, validate_scene
from scenelab.paths import fixtures_dir

REQUIRED_EDITMODE = (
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
)
REQUIRED_PLAYMODE = (
    "RobotNavigationTests.ReachesGoalWithin30s",
    "RobotNavigationTests.NoPipeWallContacts",
    "RobotNavigationTests.PenetrationAtMost1cm",
    "RobotNavigationTests.ClearanceAtLeast5cm",
    "RobotNavigationTests.TelemetryHas1501Rows",
    "EvidenceCaptureTests.CaptureNineFrames",
    "RuntimeSmokeTests.PlayMode_Smoke",
)


def spec_and_episode(seed: int = 11):  # type: ignore[no-untyped-def]
    spec = validate_scene(
        json.loads((fixtures_dir() / "scenes" / "pipe20.json").read_text(encoding="utf-8"))
    )
    episode = make_episode_inputs(spec, EPISODE_V1, seed)
    return spec, episode


def reference_job(spec, *, seed: int = 11) -> ExecutionJob:  # type: ignore[no-untyped-def]
    import uuid

    return ExecutionJob(
        job_id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        run_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
        candidate_id=uuid.UUID("33333333-3333-4333-8333-333333333333"),
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=seed,
        attempt=1,
        status=JobStatus.RUNNING,
        lease_owner="test-worker",
        fencing_token=1,
    )


def _xml(names: tuple[str, ...], *, result: str = "Passed", executed: int | None = None) -> str:
    cases = executed if executed is not None else len(names)
    chosen = names[:cases]
    body = "".join(f'<test-case fullname="SceneLab.{name}" result="Passed" />' for name in chosen)
    passed = len(chosen) if result == "Passed" else 0
    failed = 0 if result == "Passed" else 1
    return (
        f'<test-run total="{len(chosen)}" passed="{passed}" failed="{failed}" skipped="0" '
        f'result="{result}">{body}</test-run>'
    )


def write_capture(
    root: Path,
    *,
    seed: int = 11,
    mid_luminance: float = 0.05,
    opening_luminance: float = 0.20,
    exit_luminance: float = 0.60,
    rows: int = TELEMETRY_ROWS,
    telemetry_mutator=None,  # type: ignore[no-untyped-def]
    playmode_result: str = "Passed",
    playmode_cases: int | None = None,
    mask_value: int = 2,
    interior_regions: bool = True,
) -> Path:
    """Write a capture directory shaped like the Unity output (contract-compatible)."""
    frames_dir = root / "frames"
    frames_dir.mkdir(parents=True)
    entries: list[dict[str, Any]] = []
    for camera_id in CAMERA_IDS:
        for time_s in CAPTURE_TIMES_S:
            stem = f"{camera_id}_t{int(time_s)}"
            Image.new("RGB", (1280, 720), (12, 24, 36)).save(frames_dir / f"{stem}.png")
            luminance = np.full((720, 1280), mid_luminance, dtype=np.float32)
            labels = np.full((720, 1280), mask_value, dtype=np.uint8)
            if camera_id == "interior_fixed" and interior_regions:
                labels[:240, :] = 2
                labels[240:480, :] = 3
                labels[480:, :] = 4
                luminance[:240, :] = mid_luminance
                luminance[240:480, :] = opening_luminance
                luminance[480:, :] = exit_luminance
            channels = {
                "R": luminance,
                "G": luminance,
                "B": luminance,
            }
            OpenEXR.File(
                {"type": OpenEXR.scanlineimage, "compression": OpenEXR.ZIP_COMPRESSION},
                channels,
            ).write(str(frames_dir / f"{stem}.exr"))
            Image.fromarray(labels, mode="L").save(frames_dir / f"{stem}_mask.png")
            entries.append(
                {
                    "camera_id": camera_id,
                    "sim_time_s": time_s,
                    "rgb": f"{stem}.png",
                    "linear_hdr": f"{stem}.exr",
                    "mask": f"{stem}_mask.png",
                    "camera_matrix": [0.0] * 15 + [1.0],
                    "projection_matrix": [0.0] * 15 + [1.0],
                    "camera_pose": {
                        "x": 0.0,
                        "y": 0.0,
                        "z": 0.0,
                        "yaw_deg": 0.0,
                        "pitch_deg": 0.0,
                        "roll_deg": 0.0,
                    },
                    "robot_pose": {
                        "x": 0.0,
                        "y": 0.0,
                        "z": float(min(21.0, 1.0 + time_s)),
                        "yaw_deg": 0.0,
                        "pitch_deg": 0.0,
                        "roll_deg": 0.0,
                    },
                    "fixed_exposure_ev": 0.0,
                    "width": 1280,
                    "height": 720,
                }
            )
    (frames_dir / "frames.json").write_text(
        json.dumps({"schema_version": "1.0", "frames": entries}), encoding="utf-8"
    )
    rows_data: list[list[float]] = []
    for step in range(rows):
        sim_time = step * 0.02
        reached = 1.0 if sim_time >= 20.5 else 0.0
        z = min(21.0, 1.0 + max(0.0, sim_time))
        velocity = 1.0 if reached == 0.0 else 0.0
        rows_data.append(
            [
                step,
                sim_time,
                0.0,
                0.0,
                z,
                velocity,
                0.75,
                0.0,
                0.0,
                reached,
                0.5,
            ]
        )
    if telemetry_mutator is not None:
        telemetry_mutator(rows_data)
    with (root / "telemetry.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(TELEMETRY_COLUMNS)
        writer.writerows(rows_data)
    (root / "editmode.xml").write_text(_xml(REQUIRED_EDITMODE), encoding="utf-8")
    (root / "playmode.xml").write_text(
        _xml(REQUIRED_PLAYMODE, result=playmode_result, executed=playmode_cases),
        encoding="utf-8",
    )
    (root / "editor.log").write_text("test fixture execution only\n", encoding="utf-8")
    (root / "build_receipt.json").write_text(
        json.dumps({"schema_version": "1.0", "success": True}), encoding="utf-8"
    )
    (root / "gate_report.json").write_text(
        json.dumps({"passed": True, "checks": {}}), encoding="utf-8"
    )
    (root / "hierarchy.json").write_text(json.dumps(_hierarchy_payload()), encoding="utf-8")
    return root


def _hierarchy_payload() -> dict[str, Any]:
    objects = [
        {"path": "SceneLabRoot", "name": "SceneLabRoot", "position": {"x": 0, "y": 0, "z": 0}},
        {"path": "SceneLabRoot/Pipe", "name": "Pipe", "position": {"x": 0, "y": 0, "z": 0}},
        {
            "path": "SceneLabRoot/SupportDeck",
            "name": "SupportDeck",
            "position": {"x": 0, "y": -0.3, "z": 10.5},
        },
        {
            "path": "SceneLabRoot/ExitZone",
            "name": "ExitZone",
            "position": {"x": 0, "y": 0, "z": 20.5},
        },
        {"path": "SceneLabRoot/Robot", "name": "Robot", "position": {"x": 0, "y": 0, "z": 1}},
        {
            "path": "SceneLabRoot/Robot/Headlight",
            "name": "Headlight",
            "position": {"x": 0, "y": 0, "z": 0},
        },
        {
            "path": "SceneLabRoot/EntryProxyLight",
            "name": "EntryProxyLight",
            "position": {"x": 0, "y": 0.1, "z": 0.25},
        },
        {"path": "SceneLabRoot/Sun", "name": "Sun", "position": {"x": 0, "y": 0, "z": 0}},
        {"path": "SceneLabRoot/Ground", "name": "Ground", "position": {"x": 0, "y": -1.1, "z": 26}},
        {"path": "SceneLabRoot/chase", "name": "chase", "position": {"x": 0, "y": 0.45, "z": 0}},
        {
            "path": "SceneLabRoot/interior_fixed",
            "name": "interior_fixed",
            "position": {"x": 0, "y": 0.35, "z": 2},
        },
        {
            "path": "SceneLabRoot/exterior_fixed",
            "name": "exterior_fixed",
            "position": {"x": 0.5, "y": 0.4, "z": 23},
        },
    ]
    ring_centres = [{"x": 0.0, "y": 0.0, "z": i * 0.25} for i in range(81)]
    return {
        "schema_version": "1.0",
        "scene_id": "pipe20_reference",
        "unity_version": "6000.3.25f1",
        "fixed_timestep_s": 0.02,
        "objects": objects,
        "tag_counts": {},
        "missing_script_count": 0,
        "camera_ids": ["chase", "interior_fixed", "exterior_fixed"],
        "pipe": {
            "ring_count": 81,
            "ring_centres": ring_centres,
            "measured_length_m": 20.0,
            "collider_segment_count": 80,
            "null_collider_count": 0,
            "inward_normals_ok": True,
        },
    }
