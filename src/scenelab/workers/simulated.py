"""Spec-aware simulated executor (plan T04/B1).

Writes the complete ``docs/unity_io_contract.md`` layout for a lease without Unity, so T05/T06/T16
tests have realistic bytes. Everything it produces carries ``hardware_profile.simulated=true`` and
production policy rejects it: it is never Unity evidence.
"""

from __future__ import annotations

import csv
import hashlib
import io
import itertools
import json
import math
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import OpenEXR
from PIL import Image

from scenelab.contracts.episode import EpisodeInputs
from scenelab.contracts.evidence import (
    CAPTURE_TIMES_S,
    EXPECTED_ROBOT_VISIBLE,
    FIXED_TIMESTEP_S,
    FRAME_HEIGHT,
    FRAME_WIDTH,
    TELEMETRY_COLUMNS,
    TELEMETRY_ROWS,
    ExecutionJob,
    HardwareProfile,
    MaskLabel,
)
from scenelab.contracts.scene import CAMERA_IDS, SceneSpec, Vec3

SIMULATED_WORKER_ID = "simulated-01"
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


def _polyline_length(points: list[Vec3]) -> float:
    return sum(math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) for a, b in itertools.pairwise(points))


def _distance_to_circle(
    point: tuple[float, float, float],
    centre: tuple[float, float, float],
    tangent: tuple[float, float, float],
    radius: float,
) -> float:
    offset = tuple(point[i] - centre[i] for i in range(3))
    height = sum(offset[i] * tangent[i] for i in range(3))
    planar = math.sqrt(max(0.0, sum(value * value for value in offset) - height * height))
    return math.sqrt(height * height + (planar - radius) ** 2)


def _clearance(position: tuple[float, float, float], spec: SceneSpec) -> float:
    """Conservative envelope clearance against the tube wall (interior projections + end rims)."""
    centres = [(p.x, p.y, p.z) for p in spec.pipe.centreline]
    best = float("inf")
    for a, b in itertools.pairwise(centres):
        ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        length_squared = sum(value * value for value in ab)
        if length_squared <= 1e-12:
            continue
        t = sum((position[i] - a[i]) * ab[i] for i in range(3)) / length_squared
        if t <= 0.0 or t >= 1.0:
            continue  # endpoints are owned by the rim circles below
        radial = math.dist(position, tuple(a[i] + ab[i] * t for i in range(3)))
        best = min(best, abs(radial - spec.pipe.inner_radius_m))

    def tangent_at(index: int) -> tuple[float, float, float]:
        if index == 0:
            raw = (
                centres[1][0] - centres[0][0],
                centres[1][1] - centres[0][1],
                centres[1][2] - centres[0][2],
            )
        else:
            raw = (
                centres[index][0] - centres[index - 1][0],
                centres[index][1] - centres[index - 1][1],
                centres[index][2] - centres[index - 1][2],
            )
        norm = math.sqrt(raw[0] ** 2 + raw[1] ** 2 + raw[2] ** 2) or 1.0
        return (raw[0] / norm, raw[1] / norm, raw[2] / norm)

    best = min(
        best,
        _distance_to_circle(position, centres[0], tangent_at(0), spec.pipe.inner_radius_m),
        _distance_to_circle(
            position, centres[-1], tangent_at(len(centres) - 1), spec.pipe.inner_radius_m
        ),
    )
    return best - spec.robot.envelope_radius_m


def _robot_path(spec: SceneSpec, episode: EpisodeInputs) -> list[dict[str, float]]:
    """Analytic waypoint motion: one row per fixed step through 30 s."""
    spawn = episode.effective_robot_pose
    waypoints = [(p.x, p.y, p.z) for p in spec.robot.waypoints]
    position = (spawn.x, spawn.y, spawn.z)
    index = 1 if len(waypoints) > 1 else 0
    rows: list[dict[str, float]] = []
    contact_count = 0
    was_clear = True
    goal_step = None
    for step in range(TELEMETRY_ROWS):
        sim_time = step * FIXED_TIMESTEP_S
        velocity = 0.0
        if index < len(waypoints):
            target = waypoints[index]
            delta = tuple(target[i] - position[i] for i in range(3))
            distance = math.dist(position, target)
            if distance <= 1e-6:
                index += 1
            else:
                move = min(spec.robot.max_speed_m_s * FIXED_TIMESTEP_S, distance)
                direction = (delta[0] / distance, delta[1] / distance, delta[2] / distance)
                proposed = (
                    position[0] + direction[0] * move,
                    position[1] + direction[1] * move,
                    position[2] + direction[2] * move,
                )
                if _clearance(proposed, spec) >= 0.05:
                    position = proposed
                    velocity = spec.robot.max_speed_m_s
                else:
                    velocity = 0.0
        clearance = _clearance(position, spec)
        penetration = max(0.0, -clearance)
        clear = clearance > 0.0
        if not clear and was_clear:
            contact_count += 1
        was_clear = clear
        reached = 1.0 if position[2] >= 20.5 else 0.0
        if reached and goal_step is None:
            goal_step = step
        rows.append(
            {
                "step": float(step),
                "sim_time_s": sim_time,
                "robot_x": position[0],
                "robot_y": position[1],
                "robot_z": position[2],
                "robot_v_m_s": velocity,
                "envelope_clearance_m": clearance,
                "wall_penetration_m": penetration,
                "wall_contact_count": float(contact_count),
                "goal_reached": reached,
                "frame_ms": 0.5,
            }
        )
    return rows


def _xml(names: tuple[str, ...], failures: set[str]) -> str:
    cases = []
    for name in names:
        short = name.split(".")[-1]
        failed = short in failures
        cases.append(
            f'<test-case fullname="SceneLab.{name}" result="{"Failed" if failed else "Passed"}" />'
        )
    failed_count = sum(1 for case in cases if 'result="Failed"' in case)
    return (
        f'<test-run total="{len(cases)}" passed="{len(cases) - failed_count}" '
        f'failed="{failed_count}" skipped="0" '
        f'result="{"Failed(Child)" if failed_count else "Passed"}">'
        + "".join(cases)
        + "</test-run>"
    )


def _luminance_for(spec: SceneSpec, camera_id: str, time_s: float) -> tuple[float, float, float]:
    """(mid, opening, exit) luminance; a disabled entry proxy leaves the interior dark."""
    entry = spec.lighting.entry_proxy_intensity if spec.lighting.entry_proxy_enabled else 0.0
    headlight = spec.robot.headlight_intensity * 0.001
    mid = 0.01 + headlight * 0.2
    if camera_id == "interior_fixed":
        opening = 0.01 + entry / 5000.0 + headlight * 0.1 * max(0.0, 1.0 - time_s / 30.0)
        exit_value = 0.02 + entry / 2500.0
    else:
        opening = 0.05 + entry / 5000.0
        exit_value = 0.4 + spec.environment.outside_sun_intensity * 0.2
    return mid, max(mid, opening), max(mid, exit_value)


def _camera_basis(pose: Any) -> tuple[tuple[float, float, float], ...]:
    """(right, up, forward) for a Unity-style yaw/pitch camera (pitch positive looks down)."""
    yaw = math.radians(pose.yaw_deg)
    pitch = math.radians(pose.pitch_deg)
    forward = (
        math.sin(yaw) * math.cos(pitch),
        -math.sin(pitch),
        math.cos(yaw) * math.cos(pitch),
    )
    right = (math.cos(yaw), 0.0, -math.sin(yaw))
    up = (
        forward[1] * right[2] - forward[2] * right[1],
        forward[2] * right[0] - forward[0] * right[2],
        forward[0] * right[1] - forward[1] * right[0],
    )
    return right, up, forward


def _project_point(
    pose: Any, fov_deg: float, point: tuple[float, float, float]
) -> tuple[float, float, float] | None:
    """Pixel coordinates and camera distance of a world point, or ``None`` behind the camera.

    A deliberately simple pinhole model: it exists so the simulator's masks react to camera
    framing the way the real renderer does (a camera that looks away or sits too close crops the
    subject), not to predict photometry.
    """
    right, up, forward = _camera_basis(pose)
    delta = (point[0] - pose.x, point[1] - pose.y, point[2] - pose.z)
    distance = delta[0] * forward[0] + delta[1] * forward[1] + delta[2] * forward[2]
    if distance <= 1e-6:
        return None
    tan_y = math.tan(math.radians(fov_deg) / 2.0)
    tan_x = tan_y * (FRAME_WIDTH / FRAME_HEIGHT)
    x_ndc = (delta[0] * right[0] + delta[1] * right[1] + delta[2] * right[2]) / (distance * tan_x)
    y_ndc = (delta[0] * up[0] + delta[1] * up[1] + delta[2] * up[2]) / (distance * tan_y)
    return (x_ndc + 1.0) * 0.5 * FRAME_WIDTH, (1.0 - y_ndc) * 0.5 * FRAME_HEIGHT, distance


def _pixel_radius(radius_m: float, distance_m: float, fov_deg: float) -> float:
    tan_y = math.tan(math.radians(fov_deg) / 2.0)
    return radius_m / distance_m / tan_y * (FRAME_HEIGHT / 2.0)


ROBOT_HALF_WIDTH_M = 0.22
ROBOT_HALF_HEIGHT_M = 0.27


def _draw_robot(
    labels: np.ndarray, u: float, v: float, *, half_w: int = 34, half_h: int = 26
) -> None:
    """A small labelled robot rectangle, clipped by the frame edges like a real capture."""
    u0, u1 = max(0, round(u) - half_w), min(FRAME_WIDTH, round(u) + half_w)
    v0, v1 = max(0, round(v) - half_h), min(FRAME_HEIGHT, round(v) + half_h)
    if u1 > u0 and v1 > v0:
        labels[v0:v1, u0:u1] = int(MaskLabel.ROBOT)


def _draw_disc(labels: np.ndarray, u: float, v: float, radius: float, label: MaskLabel) -> None:
    """A filled circle at a projected position, clipped by the frame edges like a real capture."""
    rows, columns = np.ogrid[:FRAME_HEIGHT, :FRAME_WIDTH]
    inside = (columns + 0.5 - u) ** 2 + (rows + 0.5 - v) ** 2 <= radius * radius
    labels[inside] = int(label)


def _draw_projected_robot(
    labels: np.ndarray, camera: Any, point: tuple[float, float, float]
) -> None:
    """Draw the robot at its projected position, sized by the same pinhole model."""
    projected = _project_point(camera.pose, camera.fov_deg, point)
    if projected is None:
        return
    half_w = max(2, round(_pixel_radius(ROBOT_HALF_WIDTH_M, projected[2], camera.fov_deg)))
    half_h = max(2, round(_pixel_radius(ROBOT_HALF_HEIGHT_M, projected[2], camera.fov_deg)))
    _draw_robot(labels, projected[0], projected[1], half_w=half_w, half_h=half_h)


def _robot_at(path: list[dict[str, float]], time_s: float) -> tuple[float, float, float]:
    row = min(path, key=lambda item: abs(item["sim_time_s"] - time_s))
    return row["robot_x"], row["robot_y"], row["robot_z"]


# Encoded frame files by the digest of their pixels: replays and sibling candidates render many
# identical frames, and encoding them (ZIP EXR, two PNGs) is most of a simulated job's time.  The
# encoders are deterministic, so a cached frame is byte-identical to a fresh encoding.
_ENCODED: OrderedDict[bytes, tuple[bytes, bytes, bytes]] = OrderedDict()
_ENCODED_MAX = 256


def _encode_frame(
    luminance: np.ndarray, labels: np.ndarray, scratch: Path
) -> tuple[bytes, bytes, bytes]:
    channels = {"R": luminance, "G": luminance, "B": luminance}
    OpenEXR.File(
        {"type": OpenEXR.scanlineimage, "compression": OpenEXR.ZIP_COMPRESSION},
        channels,
    ).write(str(scratch))
    exr = scratch.read_bytes()
    scratch.unlink()
    display = np.clip(luminance * 255.0, 0, 255).astype(np.uint8)
    rgb, mask = io.BytesIO(), io.BytesIO()
    Image.fromarray(np.stack([display] * 3, axis=-1), mode="RGB").save(rgb, format="PNG")
    Image.fromarray(labels, mode="L").save(mask, format="PNG")
    return exr, rgb.getvalue(), mask.getvalue()


def _write_frame_files(
    frames_dir: Path, stem: str, luminance: np.ndarray, labels: np.ndarray
) -> None:
    key = hashlib.blake2b(luminance.tobytes() + b"|" + labels.tobytes()).digest()
    encoded = _ENCODED.get(key)
    if encoded is None:
        encoded = _encode_frame(luminance, labels, frames_dir / f".{stem}.encoding.exr")
        _ENCODED[key] = encoded
        if len(_ENCODED) > _ENCODED_MAX:
            _ENCODED.popitem(last=False)
    else:
        _ENCODED.move_to_end(key)
    exr, rgb, mask = encoded
    (frames_dir / f"{stem}.exr").write_bytes(exr)
    (frames_dir / f"{stem}.png").write_bytes(rgb)
    (frames_dir / f"{stem}_mask.png").write_bytes(mask)


def _write_frames(out_dir: Path, spec: SceneSpec, episode: EpisodeInputs) -> None:
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    path = _robot_path(spec, episode)
    cameras: dict[str, Any] = {camera.camera_id: camera for camera in spec.cameras}
    exit_centre = spec.pipe.centreline[-1]
    for camera_id in CAMERA_IDS:
        for time_s in CAPTURE_TIMES_S:
            stem = f"{camera_id}_t{int(time_s)}"
            mid, opening, exit_value = _luminance_for(spec, camera_id, time_s)
            luminance = np.full((FRAME_HEIGHT, FRAME_WIDTH), mid, dtype=np.float32)
            labels = np.full((FRAME_HEIGHT, FRAME_WIDTH), int(MaskLabel.PIPE_MID), dtype=np.uint8)
            robot_here = _robot_at(path, time_s)
            camera = cameras[camera_id]
            if camera_id == "interior_fixed":
                labels[:240, :] = int(MaskLabel.PIPE_MID)
                labels[240:480, :] = int(MaskLabel.PIPE_OPENING)
                labels[480:, :] = int(MaskLabel.OUTDOOR_GROUND)
                luminance[:240, :] = mid
                luminance[240:480, :] = opening
                luminance[480:, :] = exit_value
                _draw_projected_robot(labels, camera, robot_here)
            else:
                if camera_id == "chase":
                    # A follow camera keeps the robot framed; also the layout the reference capture
                    # produces (a dark pipe ahead, the daylit exit beyond).
                    labels[:120, :] = int(MaskLabel.PIPE_OTHER)
                    labels[600:, :] = int(MaskLabel.OUTDOOR_GROUND)
                    luminance[600:, :] = exit_value
                    _draw_robot(labels, FRAME_WIDTH / 2.0, FRAME_HEIGHT * 0.53)
                else:
                    # The fixed exterior camera: the mouth is a disc whose position and size come
                    # from the spec's own pose, so a too-high, too-close, sideways or badly aimed
                    # camera crops the mouth at that edge or loses it entirely, as the real
                    # renderer does.
                    projected = _project_point(
                        camera.pose,
                        camera.fov_deg,
                        (exit_centre.x, exit_centre.y, exit_centre.z),
                    )
                    labels[:, :] = int(MaskLabel.PIPE_OTHER)
                    if projected is not None:
                        u_mouth, v_mouth, distance = projected
                        radius_px = _pixel_radius(
                            spec.pipe.inner_radius_m, distance, camera.fov_deg
                        )
                        bottom = min(FRAME_HEIGHT, round(v_mouth + radius_px))
                        if bottom < FRAME_HEIGHT:
                            labels[bottom:, :] = int(MaskLabel.OUTDOOR_GROUND)
                            luminance[bottom:, :] = exit_value
                        _draw_disc(labels, u_mouth, v_mouth, radius_px, MaskLabel.PIPE_OPENING)
                    if f"{camera_id}@t{int(time_s)}" in EXPECTED_ROBOT_VISIBLE:
                        _draw_projected_robot(labels, camera, robot_here)
            _write_frame_files(frames_dir, stem, luminance, labels)
            entries.append(
                {
                    "camera_id": camera_id,
                    "sim_time_s": float(time_s),
                    "rgb": f"{stem}.png",
                    "linear_hdr": f"{stem}.exr",
                    "mask": f"{stem}_mask.png",
                    "camera_matrix": [0.0] * 16,
                    "projection_matrix": [0.0] * 16,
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
                        "z": 1.0 + time_s,
                        "yaw_deg": 0.0,
                        "pitch_deg": 0.0,
                        "roll_deg": 0.0,
                    },
                    "fixed_exposure_ev": spec.lighting.fixed_exposure_ev,
                    "width": FRAME_WIDTH,
                    "height": FRAME_HEIGHT,
                }
            )
    (frames_dir / "frames.json").write_text(
        json.dumps({"schema_version": "1.0", "frames": entries}), encoding="utf-8"
    )


def _hierarchy(spec: SceneSpec) -> dict[str, Any]:
    names = [
        "SceneLabRoot",
        "Pipe",
        "SupportDeck",
        "ExitZone",
        "Robot",
        "Headlight",
        "EntryProxyLight",
        "Sun",
        "Ground",
        "chase",
        "interior_fixed",
        "exterior_fixed",
    ]
    objects = [
        {
            "path": "SceneLabRoot" if name == "SceneLabRoot" else f"SceneLabRoot/{name}",
            "name": name,
            "position": {"x": 0.0, "y": 0.0, "z": 0.0},
        }
        for name in names
    ]
    return {
        "schema_version": "1.0",
        "scene_id": spec.scene_id,
        "unity_version": "simulated",
        "fixed_timestep_s": FIXED_TIMESTEP_S,
        "objects": objects,
        "tag_counts": {},
        "missing_script_count": 0,
        "camera_ids": list(CAMERA_IDS),
        "pipe": {
            "ring_count": spec.pipe.axial_segments + 1,
            "ring_centres": [
                {"x": p.x, "y": p.y, "z": p.z}
                for p in _sampled_centres(spec.pipe.centreline, spec.pipe.axial_segments)
            ],
            "measured_length_m": _polyline_length(spec.pipe.centreline),
            "collider_segment_count": spec.pipe.axial_segments,
            "null_collider_count": 0,
            "inward_normals_ok": True,
        },
    }


def _sampled_centres(points: list[Vec3], segments: int) -> list[Vec3]:
    total = _polyline_length(points)
    centres: list[Vec3] = []
    for index in range(segments + 1):
        target = total * index / segments
        travelled = 0.0
        for a, b in itertools.pairwise(points):
            segment = math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))
            if segment <= 0.0:
                continue
            if travelled + segment >= target:
                ratio = max(0.0, min(1.0, (target - travelled) / segment))
                centres.append(
                    Vec3(
                        x=a.x + (b.x - a.x) * ratio,
                        y=a.y + (b.y - a.y) * ratio,
                        z=a.z + (b.z - a.z) * ratio,
                    )
                )
                break
            travelled += segment
        else:
            centres.append(points[-1])
    return centres


def run_simulated(
    job: ExecutionJob,
    spec: SceneSpec,
    episode: EpisodeInputs,
    out_dir: Path,
    *,
    store: Any,
    worker_id: str = SIMULATED_WORKER_ID,
    template_sha256: str = "0" * 64,
    runtime_lock_sha256: str = "0" * 64,
) -> Any:
    """Write the simulated layout and return its manifest (``simulated=true``)."""
    from scenelab.evidence.manifest import build_manifest

    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _robot_path(spec, episode)
    with (out_dir / "telemetry.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(TELEMETRY_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
    hierarchy = _hierarchy(spec)
    (out_dir / "hierarchy.json").write_text(json.dumps(hierarchy), encoding="utf-8")
    length = hierarchy["pipe"]["measured_length_m"]
    reached = any(row["goal_reached"] == 1.0 for row in rows)
    contacts = int(rows[-1]["wall_contact_count"])
    penetration = max(row["wall_penetration_m"] for row in rows)
    clearance = min(row["envelope_clearance_m"] for row in rows)
    editmode_failures: set[str] = set()
    if abs(length - 20.0) > 0.05:
        editmode_failures.add("CentrelineLength_Is20m_Within5cm")
    playmode_failures: set[str] = set()
    if not reached:
        playmode_failures.add("ReachesGoalWithin30s")
    if contacts:
        playmode_failures.add("NoPipeWallContacts")
    if penetration > 0.01:
        playmode_failures.add("PenetrationAtMost1cm")
    if clearance < 0.05:
        playmode_failures.add("ClearanceAtLeast5cm")
    (out_dir / "editmode.xml").write_text(
        _xml(REQUIRED_EDITMODE, editmode_failures), encoding="utf-8"
    )
    (out_dir / "playmode.xml").write_text(
        _xml(REQUIRED_PLAYMODE, playmode_failures), encoding="utf-8"
    )
    (out_dir / "editor.log").write_text("simulated executor (no Unity)\n", encoding="utf-8")
    (out_dir / "build_receipt.json").write_text(
        json.dumps({"schema_version": "1.0", "success": True}), encoding="utf-8"
    )
    (out_dir / "gate_report.json").write_text(
        json.dumps(
            {
                "passed": not editmode_failures and not playmode_failures,
                "checks": {"simulated": True},
            }
        ),
        encoding="utf-8",
    )
    _write_frames(out_dir, spec, episode)
    now = datetime.now(UTC)
    hardware = HardwareProfile(
        os="simulated",
        cpu="simulated",
        gpu_name="simulated-gpu",
        gpu_driver="simulated",
        graphics_api="simulated",
        unity_version="simulated",
        simulated=True,
    )
    return build_manifest(
        out_dir,
        spec=spec,
        episode=episode,
        job=job,
        worker_id=worker_id,
        template_sha256=template_sha256,
        runtime_lock_sha256=runtime_lock_sha256,
        hardware=hardware,
        started_at=now,
        finished_at=now + timedelta(seconds=1),
        store=store,
    )
