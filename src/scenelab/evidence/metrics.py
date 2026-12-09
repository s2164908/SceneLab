"""Independent numeric measurements recomputed from evidence bytes (plan T04/T05).

Nothing here trusts Unity: telemetry, hierarchy and linear-HDR luminance come from the stored
artifacts. Luminance uses Rec.709 weights on the masked linear EXR pixels of the interior-fixed
camera pooled over t0/10/20; unmeasurable regions are flagged, never converted into ratios.
"""

from __future__ import annotations

import csv
import hashlib
import io
import itertools
import json
import math
import statistics
from collections import OrderedDict
from typing import Any

import numpy as np
import OpenEXR
from PIL import Image

from scenelab.contracts.evidence import (
    CAPTURE_TIMES_S,
    DENOMINATOR_FLOOR,
    EXPECTED_ROBOT_VISIBLE,
    FRAME_HEIGHT,
    FRAME_WIDTH,
    MIN_ROI_PIXELS,
    TELEMETRY_COLUMNS,
    EvidenceManifest,
    FramingMetrics,
    LuminanceMetrics,
    MaskLabel,
    NumericMetrics,
)
from scenelab.storage.artifacts import ArtifactReader

# Decoded frames by the digest of their bytes: one evidence manifest is measured several times while
# a candidate is verified and gated, and decoding the EXR is most of that cost.  A pure function of
# the bytes, so the cache changes no result; the arrays are read-only so no caller can alter an entry.
_DECODED: OrderedDict[tuple[bytes, bytes], tuple[np.ndarray, np.ndarray]] = OrderedDict()
_DECODED_MAX = 24  # about 8 MB per 1280x720 frame


def _luminance(exr_bytes: bytes, mask_bytes: bytes) -> tuple[np.ndarray, np.ndarray]:
    key = (hashlib.blake2b(exr_bytes).digest(), hashlib.blake2b(mask_bytes).digest())
    hit = _DECODED.get(key)
    if hit is not None:
        _DECODED.move_to_end(key)
        return hit
    luminance, labels = _decode(exr_bytes, mask_bytes)
    luminance.setflags(write=False)
    labels.setflags(write=False)
    _DECODED[key] = (luminance, labels)
    if len(_DECODED) > _DECODED_MAX:
        _DECODED.popitem(last=False)
    return luminance, labels


def _decode(exr_bytes: bytes, mask_bytes: bytes) -> tuple[np.ndarray, np.ndarray]:
    with OpenEXR.File(io.BytesIO(exr_bytes), separate_channels=True) as frame:
        channels = frame.channels()
        red = np.asarray(channels["R"].pixels, dtype=np.float64)
        green = np.asarray(channels["G"].pixels, dtype=np.float64)
        blue = np.asarray(channels["B"].pixels, dtype=np.float64)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    with Image.open(io.BytesIO(mask_bytes)) as mask:
        labels = np.asarray(mask)
    return luminance, labels


def calculate_luminance(manifest: EvidenceManifest, reader: ArtifactReader) -> LuminanceMetrics:
    regions = {
        "mid": int(MaskLabel.PIPE_MID),
        "opening": int(MaskLabel.PIPE_OPENING),
        "exit": int(MaskLabel.OUTDOOR_GROUND),
    }
    pooled: dict[str, list[np.ndarray]] = {name: [] for name in regions}
    flags: list[str] = []
    for frame in manifest.frames:
        if frame.camera_id != "interior_fixed" or frame.sim_time_s not in CAPTURE_TIMES_S:
            continue
        exr_ref = manifest.artifact(frame.linear_hdr_artifact_id)
        mask_ref = manifest.artifact(frame.mask_artifact_id)
        if exr_ref is None or mask_ref is None:
            flags.append(f"{frame.frame_id}: missing artifact reference")
            continue
        try:
            luminance, labels = _luminance(reader.read(exr_ref), reader.read(mask_ref))
        except Exception as exc:  # a corrupt/unreadable artifact makes the region unmeasurable
            flags.append(f"{frame.frame_id}: {exc}")
            continue
        if luminance.shape != labels.shape:
            flags.append(f"{frame.frame_id}: mask and EXR dimensions differ")
            continue
        for name, label in regions.items():
            values = luminance[labels == label]
            if values.size:
                pooled[name].append(values)
    if flags:
        return LuminanceMetrics(measurable=False, flags=flags)
    medians: dict[str, float] = {}
    counts: dict[str, int] = {}
    for name, chunks in pooled.items():
        values = np.concatenate(chunks) if chunks else np.array([])
        counts[name] = int(values.size)
        if values.size < MIN_ROI_PIXELS:
            flags.append(f"{name}: only {values.size} masked pixels (< {MIN_ROI_PIXELS})")
            continue
        if not np.isfinite(values).all():
            flags.append(f"{name}: non-finite luminance")
            continue
        medians[name] = float(np.median(values))
    mid = medians.get("mid")
    floored = False
    if mid is not None and mid < DENOMINATOR_FLOOR:
        flags.append("mid denominator below the floor; ratio clipped")
        mid = DENOMINATOR_FLOOR
        floored = True
    exit_ratio = None
    near_ratio = None
    if mid is not None:
        if "exit" in medians:
            exit_ratio = medians["exit"] / mid
        if "opening" in medians:
            near_ratio = medians["opening"] / mid
    measurable = (
        not flags
        and exit_ratio is not None
        and near_ratio is not None
        and math.isfinite(exit_ratio)
        and math.isfinite(near_ratio)
    )
    return LuminanceMetrics(
        measurable=measurable,
        mid_median=medians.get("mid"),
        opening_median=medians.get("opening"),
        exit_median=medians.get("exit"),
        exit_mid_ratio=exit_ratio,
        near_mid_ratio=near_ratio,
        mid_pixels=counts.get("mid", 0),
        opening_pixels=counts.get("opening", 0),
        exit_pixels=counts.get("exit", 0),
        flags=flags + (["denominator_floored"] if floored else []),
    )


EXTERIOR_OPENING_FRAME = "exterior_fixed@t20"


def _border_pixels(region: np.ndarray) -> int:
    """Pixels of a 2-D boolean region on the image border, each counted once (corners included)."""
    return int(np.count_nonzero(region)) - int(np.count_nonzero(region[1:-1, 1:-1]))


def calculate_framing(manifest: EvidenceManifest, reader: ArtifactReader) -> FramingMetrics:
    """Robot and pipe-mouth containment measured from the label masks (plan T11 framing).

    The robot must be visible and fully inside every frame listed in ``EXPECTED_ROBOT_VISIBLE``:
    mask pixels on an image border mean the camera cropped the subject.  The exterior view at
    t=20 s must show the whole far pipe mouth: opening pixels on any of the four image borders
    mean a too-high, too-close or badly aimed camera cut part of the mouth off.
    """
    robot_pixels: dict[str, int] = {}
    robot_border_pixels: dict[str, int] = {}
    opening_pixels: dict[str, int] = {}
    opening_border_pixels: dict[str, int] = {}
    flags: list[str] = []
    for frame in manifest.frames:
        frame_id = frame.frame_id
        wants_robot = frame_id in EXPECTED_ROBOT_VISIBLE
        wants_opening = frame_id == EXTERIOR_OPENING_FRAME
        if not wants_robot and not wants_opening:
            continue
        mask_ref = manifest.artifact(frame.mask_artifact_id)
        if mask_ref is None:
            flags.append(f"{frame_id}: missing artifact reference")
            continue
        try:
            with Image.open(io.BytesIO(reader.read(mask_ref))) as mask:
                labels = np.asarray(mask)
        except Exception as exc:  # an unreadable mask makes the framing unmeasurable
            flags.append(f"{frame_id}: {exc}")
            continue
        if labels.ndim != 2 or labels.shape != (FRAME_HEIGHT, FRAME_WIDTH):
            flags.append(
                f"{frame_id}: mask shape {labels.shape} is not {FRAME_HEIGHT}x{FRAME_WIDTH}"
            )
            continue
        if wants_robot:
            robot = labels == int(MaskLabel.ROBOT)
            robot_pixels[frame_id] = int(robot.sum())
            robot_border_pixels[frame_id] = _border_pixels(robot)
        if wants_opening:
            opening = labels == int(MaskLabel.PIPE_OPENING)
            opening_pixels[frame_id] = int(opening.sum())
            opening_border_pixels[frame_id] = _border_pixels(opening)
    measurable = (
        not flags
        and set(robot_pixels) == set(EXPECTED_ROBOT_VISIBLE)
        and EXTERIOR_OPENING_FRAME in opening_pixels
    )
    return FramingMetrics(
        measurable=measurable,
        robot_pixels=robot_pixels,
        robot_border_pixels=robot_border_pixels,
        opening_pixels=opening_pixels,
        opening_border_pixels=opening_border_pixels,
        flags=flags,
    )


def _telemetry_rows(reader: ArtifactReader, manifest: EvidenceManifest) -> list[dict[str, float]]:
    ref = manifest.artifact(manifest.telemetry_artifact_id)
    if ref is None:
        raise ValueError("telemetry artifact reference is missing")
    text = reader.read(ref).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("telemetry is empty")
    if tuple(rows[0].keys()) != TELEMETRY_COLUMNS:
        raise ValueError("telemetry header does not match the contract")
    parsed: list[dict[str, float]] = []
    for row in rows:
        parsed.append({key: float(value) for key, value in row.items()})
    return parsed


def _hierarchy(reader: ArtifactReader, manifest: EvidenceManifest) -> dict[str, Any]:
    ref = manifest.artifact(manifest.hierarchy_artifact_id)
    if ref is None:
        raise ValueError("hierarchy artifact reference is missing")
    payload = json.loads(reader.read(ref).decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("hierarchy is not a JSON object")
    return payload


def calculate_metrics(manifest: EvidenceManifest, reader: ArtifactReader) -> NumericMetrics:
    rows = _telemetry_rows(reader, manifest)
    finite = all(math.isfinite(value) for row in rows for value in row.values())
    if not finite:
        # Non-finite telemetry cannot produce gate metrics; report the shape and let the verifier
        # fail the hard gates on the finiteness flag rather than raising out of measurement.
        return NumericMetrics(
            manifest_sha256=manifest.sha256(),
            telemetry_rows=len(rows),
            telemetry_finite=False,
            luminance=calculate_luminance(manifest, reader),
            framing=calculate_framing(manifest, reader),
        )
    robot_z = [row["robot_z"] for row in rows]
    reached = [row["sim_time_s"] for row in rows if row["goal_reached"] == 1.0]
    moving = [row for row in rows if row["goal_reached"] == 0.0 and row["robot_v_m_s"] > 0.0]
    frame_ms = [row["frame_ms"] for row in rows]
    hierarchy = _hierarchy(reader, manifest)
    pipe = hierarchy.get("pipe", {}) if isinstance(hierarchy.get("pipe"), dict) else {}
    centres = pipe.get("ring_centres", [])
    pipe_length = None
    if isinstance(centres, list) and len(centres) >= 2:
        length = 0.0
        for first, second in itertools.pairwise(centres):
            length += math.dist(
                (first["x"], first["y"], first["z"]), (second["x"], second["y"], second["z"])
            )
        pipe_length = length
    return NumericMetrics(
        manifest_sha256=manifest.sha256(),
        telemetry_rows=len(rows),
        telemetry_finite=finite,
        pipe_length_m=pipe_length,
        robot_max_z_m=max(robot_z) if robot_z else None,
        goal_reached_time_s=min(reached) if reached else None,
        wall_contact_count=int(rows[-1]["wall_contact_count"]),
        max_wall_penetration_m=max(row["wall_penetration_m"] for row in rows),
        min_envelope_clearance_m=min(row["envelope_clearance_m"] for row in rows),
        moving_velocity_std_m_s=(
            statistics.pstdev(row["robot_v_m_s"] for row in moving) if len(moving) > 1 else None
        ),
        moving_clearance_std_m=(
            statistics.pstdev(row["envelope_clearance_m"] for row in moving)
            if len(moving) > 1
            else None
        ),
        frame_ms_mean=statistics.fmean(frame_ms) if frame_ms else None,
        frame_ms_p95=float(np.percentile(frame_ms, 95)) if frame_ms else None,
        luminance=calculate_luminance(manifest, reader),
        framing=calculate_framing(manifest, reader),
    )
