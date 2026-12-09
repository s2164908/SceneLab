"""Pure tests for the captured-evidence verifier (no Unity run)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import OpenEXR
import pytest
from PIL import Image

from scenelab.contracts.evidence import (
    CAPTURE_TIMES_S,
    TELEMETRY_COLUMNS,
    TELEMETRY_ROWS,
    MaskLabel,
)
from scenelab.contracts.scene import CAMERA_IDS
from scenelab.evidence.capture import verify_capture_outputs


def _write_capture(root: Path, *, mask_value: int = 2, rows: int = TELEMETRY_ROWS) -> Path:
    frames = root / "frames"
    frames.mkdir(parents=True)
    entries = []
    for camera_id in CAMERA_IDS:
        for time_s in CAPTURE_TIMES_S:
            stem = f"{camera_id}_t{int(time_s)}"
            Image.new("RGB", (1280, 720), (10, 20, 30)).save(frames / f"{stem}.png")
            channels = {
                channel: np.full((720, 1280), 0.25, dtype=np.float32) for channel in ("R", "G", "B")
            }
            OpenEXR.File(
                {"type": OpenEXR.scanlineimage, "compression": OpenEXR.ZIP_COMPRESSION},
                channels,
            ).write(str(frames / f"{stem}.exr"))
            Image.fromarray(np.full((720, 1280), mask_value, dtype=np.uint8), mode="L").save(
                frames / f"{stem}_mask.png"
            )
            entries.append(
                {
                    "camera_id": camera_id,
                    "sim_time_s": time_s,
                    "rgb": f"{stem}.png",
                    "linear_hdr": f"{stem}.exr",
                    "mask": f"{stem}_mask.png",
                    "camera_matrix": [0.0] * 16,
                    "projection_matrix": [0.0] * 16,
                }
            )
    (frames / "frames.json").write_text(
        json.dumps({"schema_version": "1.0", "frames": entries}), encoding="utf-8"
    )
    with (root / "telemetry.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(TELEMETRY_COLUMNS)
        for step in range(rows):
            writer.writerow([step, step * 0.02] + [0.0] * 8 + [0])
    return root


def test_capture_verification_accepts_a_complete_bundle(tmp_path):
    report = verify_capture_outputs(_write_capture(tmp_path / "capture"))
    assert report.valid
    assert report.frames == 9
    assert report.telemetry_rows == TELEMETRY_ROWS
    assert report.label_counts.get("2") == 9 * 720 * 1280


@pytest.mark.parametrize("label", [int(value) for value in MaskLabel])
def test_capture_verification_accepts_every_contract_mask_label(tmp_path, label):
    """The verifier's label set is the contract's: SUPPORT_DECK (6) is a legitimate capture label."""
    report = verify_capture_outputs(_write_capture(tmp_path / "capture", mask_value=label))
    assert report.valid, [issue.message for issue in report.issues]


def test_capture_verification_rejects_a_label_outside_the_contract(tmp_path):
    beyond = max(int(value) for value in MaskLabel) + 1
    report = verify_capture_outputs(_write_capture(tmp_path / "capture", mask_value=beyond))
    assert not report.valid
    assert any(issue.check == "frame_mask" for issue in report.issues)


def test_capture_verification_rejects_negative_or_non_finite_radiance(tmp_path):
    """A first-use shader race once produced negative radiance on emissive pixels (builder v2)."""
    for index, bad in enumerate((-2.0, float("nan"), float("inf"))):
        root = _write_capture(tmp_path / f"capture{index}")
        path = root / "frames" / "chase_t0.exr"
        channels = {
            channel: np.full((720, 1280), 0.25, dtype=np.float32) for channel in ("R", "G", "B")
        }
        channels["B"][300:310, 600:610] = bad
        OpenEXR.File(
            {"type": OpenEXR.scanlineimage, "compression": OpenEXR.ZIP_COMPRESSION}, channels
        ).write(str(path))
        report = verify_capture_outputs(root)
        assert not report.valid
        assert any(
            issue.check == "frame_exr" and "invalid radiance" in issue.message
            for issue in report.issues
        ), bad


def test_capture_verification_rejects_missing_and_corrupt_frames(tmp_path):
    root = _write_capture(tmp_path / "capture")
    (root / "frames" / "chase_t10.exr").unlink()
    report = verify_capture_outputs(root)
    assert not report.valid
    assert any(issue.check == "frame_missing" for issue in report.issues)

    root2 = _write_capture(tmp_path / "capture2", mask_value=9)
    report2 = verify_capture_outputs(root2)
    assert not report2.valid
    assert any(issue.check == "frame_mask" for issue in report2.issues)

    root3 = _write_capture(tmp_path / "capture3", rows=10)
    report3 = verify_capture_outputs(root3)
    assert not report3.valid
    assert any(issue.check == "telemetry_rows" for issue in report3.issues)
