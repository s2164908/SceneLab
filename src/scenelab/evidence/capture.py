"""Independent verification of a captured evidence directory (plan T04, prepares T05).

Nothing here trusts Unity's own gate report: telemetry values, frame dimensions, EXR finiteness and
mask labels are recomputed from the bytes on disk. This is the capture-shape check; the full
manifest/hard-gate verifier is T05.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import OpenEXR
from PIL import Image
from pydantic import Field

from scenelab.contracts.common import ContractModel, SchemaVersion
from scenelab.contracts.evidence import (
    CAPTURE_TIMES_S,
    TELEMETRY_COLUMNS,
    TELEMETRY_ROWS,
    MaskLabel,
)
from scenelab.contracts.scene import CAMERA_IDS

EXPECTED_FRAME_IDS: frozenset[tuple[str, float]] = frozenset(
    (camera_id, time_s) for camera_id in CAMERA_IDS for time_s in CAPTURE_TIMES_S
)


class CaptureIssue(ContractModel):
    check: str
    message: str


class CaptureVerification(ContractModel):
    schema_version: SchemaVersion = "1.0"
    valid: bool
    frames: int
    telemetry_rows: int
    label_counts: dict[str, int] = Field(default_factory=dict)
    issues: list[CaptureIssue] = Field(default_factory=list)


def _issue(issues: list[CaptureIssue], check: str, message: str) -> None:
    issues.append(CaptureIssue(check=check, message=message))


def _verify_telemetry(out_dir: Path, issues: list[CaptureIssue]) -> int:
    path = out_dir / "telemetry.csv"
    if not path.is_file():
        _issue(issues, "telemetry", "telemetry.csv is missing")
        return 0
    try:
        with path.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
    except (OSError, UnicodeError) as exc:
        _issue(issues, "telemetry", f"telemetry.csv is unreadable: {exc}")
        return 0
    if not rows:
        _issue(issues, "telemetry", "telemetry.csv is empty")
        return 0
    header = rows[0]
    if tuple(header) != TELEMETRY_COLUMNS:
        _issue(
            issues,
            "telemetry_header",
            f"telemetry header is {header!r}, expected {list(TELEMETRY_COLUMNS)!r}",
        )
    data = rows[1:]
    if len(data) != TELEMETRY_ROWS:
        _issue(
            issues,
            "telemetry_rows",
            f"telemetry has {len(data)} rows, expected {TELEMETRY_ROWS}",
        )
    for index, row in enumerate(data):
        if len(row) != len(TELEMETRY_COLUMNS):
            _issue(issues, "telemetry_shape", f"row {index} has {len(row)} columns")
            break
        try:
            values = [float(value) for value in row[1:]]
        except ValueError:
            _issue(issues, "telemetry_finite", f"row {index} has a non-numeric value")
            break
        if not all(math.isfinite(value) for value in values):
            _issue(issues, "telemetry_finite", f"row {index} has a non-finite value")
            break
    return len(data)


def _verify_frames(out_dir: Path, issues: list[CaptureIssue]) -> tuple[int, dict[str, int]]:
    frames_dir = out_dir / "frames"
    index_path = frames_dir / "frames.json"
    if not index_path.is_file():
        _issue(issues, "frames_index", "frames/frames.json is missing")
        return 0, {}
    try:
        payload: Any = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        _issue(issues, "frames_index", f"frames.json is unreadable: {exc}")
        return 0, {}
    entries = payload.get("frames", []) if isinstance(payload, dict) else []
    ids = {(entry.get("camera_id"), float(entry.get("sim_time_s", -1))) for entry in entries}
    if ids != EXPECTED_FRAME_IDS:
        _issue(issues, "frame_ids", f"frame ids {sorted(ids)!r} do not match the profile")
    counts: dict[str, int] = {}
    for entry in entries:
        stem = f"{entry.get('camera_id')}_t{int(float(entry.get('sim_time_s', -1)))}"
        for key in ("camera_matrix", "projection_matrix"):
            if not isinstance(entry.get(key), list) or len(entry[key]) != 16:
                _issue(issues, "frame_matrices", f"{stem} has a malformed {key}")
        for kind, suffix, mode in (
            ("rgb", ".png", "RGB"),
            ("linear_hdr", ".exr", None),
            ("mask", "_mask.png", None),
        ):
            name = entry.get(kind)
            if not isinstance(name, str) or not name.endswith(suffix):
                _issue(issues, "frame_names", f"{stem} has a malformed {kind} name")
                continue
            path = frames_dir / name
            if not path.is_file():
                _issue(issues, "frame_missing", f"{stem} {kind} file is missing")
                continue
            try:
                if kind == "linear_hdr":
                    _verify_exr(path, stem, issues)
                elif kind == "mask":
                    _verify_mask(path, stem, counts, issues)
                else:
                    _verify_png(path, stem, mode, issues)
            except Exception as exc:  # decode failures are evidence failures
                _issue(issues, "frame_decode", f"{stem} {kind} failed to decode: {exc}")
    return len(entries), counts


def _verify_png(path: Path, stem: str, mode: str | None, issues: list[CaptureIssue]) -> None:
    with Image.open(path) as frame:
        frame.load()
        if frame.format != "PNG" or frame.size != (1280, 720):
            _issue(issues, "frame_png", f"{stem} must be a 1280x720 PNG")
        elif mode is not None and frame.mode != mode:
            _issue(issues, "frame_png", f"{stem} must be mode {mode}, got {frame.mode}")
        elif not np.any(np.asarray(frame) > 0):
            _issue(issues, "frame_png", f"{stem} is completely black")


def _verify_exr(path: Path, stem: str, issues: list[CaptureIssue]) -> None:
    with OpenEXR.File(str(path), separate_channels=True) as frame:
        channels = frame.channels()
        if not {"R", "G", "B"} <= set(channels):
            _issue(issues, "frame_exr", f"{stem} lacks RGB channels")
            return
        for channel in ("R", "G", "B"):
            pixels = channels[channel].pixels
            if pixels.shape != (720, 1280) or pixels.dtype.kind != "f":
                _issue(issues, "frame_exr", f"{stem} {channel} must be float 1280x720")
                return
            if not np.isfinite(pixels).all() or np.any(pixels < 0):
                _issue(issues, "frame_exr", f"{stem} {channel} has invalid radiance")
                return


def _verify_mask(path: Path, stem: str, counts: dict[str, int], issues: list[CaptureIssue]) -> None:
    with Image.open(path) as frame:
        frame.load()
        if frame.size != (1280, 720):
            _issue(issues, "frame_mask", f"{stem} mask must be 1280x720")
            return
        array = np.asarray(frame)
    unique, frequencies = np.unique(array, return_counts=True)
    # The contract owns the label set: a label the capture shader may legitimately emit (for example
    # SUPPORT_DECK) must never be rejected here because a copy of the list drifted.
    allowed = {int(label) for label in MaskLabel}
    unknown = sorted(set(int(value) for value in unique) - allowed)
    if unknown:
        _issue(issues, "frame_mask", f"{stem} mask has unknown labels {unknown!r}")
    for value, frequency in zip(unique, frequencies, strict=True):
        key = str(int(value))
        counts[key] = counts.get(key, 0) + int(frequency)


def verify_capture_outputs(out_dir: Path) -> CaptureVerification:
    issues: list[CaptureIssue] = []
    rows = _verify_telemetry(out_dir, issues)
    frames, label_counts = _verify_frames(out_dir, issues)
    if frames != len(EXPECTED_FRAME_IDS):
        _issue(issues, "frame_count", f"frames.json has {frames} entries, expected nine")
    return CaptureVerification(
        valid=not issues,
        frames=frames,
        telemetry_rows=rows,
        label_counts=label_counts,
        issues=issues,
    )
