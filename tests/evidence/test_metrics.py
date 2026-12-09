"""Luminance ROI and framing measurement tests (plan T04/T11, synthetic bytes)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from PIL import Image

from scenelab.contracts.evidence import (
    EXPECTED_ROBOT_VISIBLE,
    FRAME_HEIGHT,
    FRAME_WIDTH,
    HardwareProfile,
    MaskLabel,
)
from scenelab.evidence.manifest import build_manifest
from scenelab.evidence.metrics import EXTERIOR_OPENING_FRAME, calculate_framing, calculate_luminance
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from tests.evidence.support import reference_job, spec_and_episode, write_capture
from tests.evidence.test_manifest import _build


def test_luminance_ratios_follow_linear_hdr(tmp_path):
    manifest, _, store, _ = _build(
        tmp_path, mid_luminance=0.05, opening_luminance=0.2, exit_luminance=0.6
    )
    metrics = calculate_luminance(manifest, StoreReader(store))
    assert metrics.measurable
    assert metrics.exit_mid_ratio == pytest.approx(12.0, rel=1e-6)
    assert metrics.near_mid_ratio == pytest.approx(4.0, rel=1e-6)
    assert metrics.mid_pixels == 3 * 240 * 1280


def test_luminance_flags_empty_regions_and_denominator(tmp_path):
    manifest, _, store, _ = _build(tmp_path, mid_luminance=1e-6)
    metrics = calculate_luminance(manifest, StoreReader(store))
    assert not metrics.measurable
    assert any("floor" in flag for flag in metrics.flags)

    empty_manifest, _, empty_store, _ = _build(
        tmp_path / "empty", mask_value=0, interior_regions=False
    )
    metrics2 = calculate_luminance(empty_manifest, StoreReader(empty_store))
    assert not metrics2.measurable
    assert any("masked pixels" in flag for flag in metrics2.flags)


# --- framing (calibration amendment 3) --------------------------------------------------------------
OPENING = int(MaskLabel.PIPE_OPENING)
ROBOT = int(MaskLabel.ROBOT)
WALL = int(MaskLabel.PIPE_OTHER)


def _labels() -> np.ndarray:
    return np.full((FRAME_HEIGHT, FRAME_WIDTH), WALL, dtype=np.uint8)


def _clean_masks() -> dict[str, np.ndarray]:
    """A 100x100 robot well inside every expected-visible frame and a whole mouth outside."""
    masks: dict[str, np.ndarray] = {}
    for frame_id in EXPECTED_ROBOT_VISIBLE:
        labels = _labels()
        labels[300:400, 600:700] = ROBOT
        masks[frame_id] = labels
    masks[EXTERIOR_OPENING_FRAME][150:300, 500:800] = OPENING
    return masks


def _without(labels: np.ndarray, label: int) -> np.ndarray:
    labels[labels == label] = WALL
    return labels


def _framing_capture(tmp_path, masks):  # type: ignore[no-untyped-def]
    """A synthetic capture whose label masks are replaced, per frame id, before it is hashed."""
    spec, episode = spec_and_episode()
    capture = write_capture(tmp_path / "capture")
    for frame_id, labels in masks.items():
        camera, _, seconds = frame_id.partition("@t")
        Image.fromarray(labels, mode="L").save(capture / "frames" / f"{camera}_t{seconds}_mask.png")
    store = InMemoryArtifactStore()
    now = datetime(2026, 10, 7, 12, 0, 0, tzinfo=UTC)
    manifest = build_manifest(
        capture,
        spec=spec,
        episode=episode,
        job=reference_job(spec),
        worker_id="test-worker",
        template_sha256="a" * 64,
        runtime_lock_sha256="b" * 64,
        hardware=HardwareProfile(
            os="Windows",
            cpu="test-cpu",
            gpu_name="TEST GPU",
            gpu_driver="1.2.3",
            graphics_api="Direct3D11",
            unity_version="6000.3.25f1",
        ),
        started_at=now,
        finished_at=now + timedelta(minutes=3),
        store=store,
    )
    return manifest, store


def test_framing_measures_every_expected_frame_and_the_whole_mouth(tmp_path):
    manifest, store = _framing_capture(tmp_path, _clean_masks())
    framing = calculate_framing(manifest, StoreReader(store))
    assert framing.measurable and framing.clean and not framing.flags
    assert framing.robot_pixels == {frame_id: 100 * 100 for frame_id in EXPECTED_ROBOT_VISIBLE}
    assert framing.robot_border_pixels == {frame_id: 0 for frame_id in EXPECTED_ROBOT_VISIBLE}
    assert framing.opening_pixels == {EXTERIOR_OPENING_FRAME: 150 * 300}
    assert framing.opening_border_pixels == {EXTERIOR_OPENING_FRAME: 0}


@pytest.mark.parametrize(
    ("edge", "rows", "columns", "on_border"),
    [
        ("top", slice(0, 40), slice(500, 800), 300),
        ("bottom", slice(680, 720), slice(500, 800), 300),
        ("left", slice(150, 300), slice(0, 40), 150),
        ("right", slice(150, 300), slice(1240, 1280), 150),
    ],
)
def test_a_mouth_cut_off_at_any_image_border_is_not_clean(tmp_path, edge, rows, columns, on_border):
    """WS1 #1: only the bottom row (``opening[-1]``) was checked, so three edges counted as clean."""
    masks = _clean_masks()
    exterior = _without(masks[EXTERIOR_OPENING_FRAME], OPENING)
    exterior[rows, columns] = OPENING
    manifest, store = _framing_capture(tmp_path, masks)
    framing = calculate_framing(manifest, StoreReader(store))
    assert framing.measurable, framing.flags
    assert framing.opening_border_pixels[EXTERIOR_OPENING_FRAME] == on_border, edge
    assert not framing.clean, edge


def test_a_corner_pixel_counts_once_on_the_border(tmp_path):
    """WS1 #1: the robot's border count added the four edges, so a corner pixel counted twice."""
    masks = _clean_masks()
    chase = _without(masks["chase@t0"], ROBOT)
    chase[:10, :20] = ROBOT  # 20 pixels on the top row, 10 on the left column, 1 of them shared
    exterior = _without(masks[EXTERIOR_OPENING_FRAME], OPENING)
    exterior[-15:, -25:] = OPENING  # 25 on the bottom row, 15 on the right column, 1 shared
    manifest, store = _framing_capture(tmp_path, masks)
    framing = calculate_framing(manifest, StoreReader(store))
    assert framing.robot_border_pixels["chase@t0"] == 20 + 10 - 1
    assert framing.opening_border_pixels[EXTERIOR_OPENING_FRAME] == 25 + 15 - 1
    assert not framing.clean


@pytest.mark.parametrize("missing", ["robot", "mouth"])
def test_a_missing_robot_or_mouth_is_measured_as_zero_pixels(tmp_path, missing):
    """Absence is a measurement (zero pixels) that fails framing, not an unmeasurable frame."""
    masks = _clean_masks()
    if missing == "robot":
        masks["interior_fixed@t10"] = _labels()
    else:
        _without(masks[EXTERIOR_OPENING_FRAME], OPENING)
    manifest, store = _framing_capture(tmp_path, masks)
    framing = calculate_framing(manifest, StoreReader(store))
    assert framing.measurable and not framing.flags
    assert framing.robot_pixels["interior_fixed@t10"] == (0 if missing == "robot" else 100 * 100)
    assert framing.robot_pixels["interior_fixed@t20"] == 100 * 100
    expected_mouth = 0 if missing == "mouth" else 150 * 300
    assert framing.opening_pixels[EXTERIOR_OPENING_FRAME] == expected_mouth
    assert not framing.clean


def test_a_mask_of_the_wrong_size_makes_framing_unmeasurable(tmp_path):
    masks = _clean_masks()
    masks["chase@t10"] = np.full((360, 640), ROBOT, dtype=np.uint8)
    manifest, store = _framing_capture(tmp_path, masks)
    framing = calculate_framing(manifest, StoreReader(store))
    assert not framing.measurable and not framing.clean
    assert [flag for flag in framing.flags if flag.startswith("chase@t10:")] == [
        "chase@t10: mask shape (360, 640) is not 720x1280"
    ]
    assert "chase@t10" not in framing.robot_pixels


def test_an_unreadable_mask_makes_framing_unmeasurable(tmp_path):
    manifest, store = _framing_capture(tmp_path, _clean_masks())
    frame = next(item for item in manifest.frames if item.frame_id == EXTERIOR_OPENING_FRAME)
    ref = manifest.artifact(frame.mask_artifact_id)
    assert ref is not None
    store.corrupt(ref.storage_key, b"not a png")
    framing = calculate_framing(manifest, StoreReader(store))
    assert not framing.measurable and not framing.clean
    assert any(flag.startswith(f"{EXTERIOR_OPENING_FRAME}: ") for flag in framing.flags)
    assert EXTERIOR_OPENING_FRAME not in framing.opening_pixels
    assert EXTERIOR_OPENING_FRAME not in framing.robot_pixels


def test_a_missing_mask_reference_makes_framing_unmeasurable(tmp_path):
    manifest, store = _framing_capture(tmp_path, _clean_masks())
    frames = [
        item.model_copy(update={"mask_artifact_id": uuid.uuid4()})
        if item.frame_id == "interior_fixed@t20"
        else item
        for item in manifest.frames
    ]
    framing = calculate_framing(manifest.model_copy(update={"frames": frames}), StoreReader(store))
    assert not framing.measurable and not framing.clean
    assert framing.flags == ["interior_fixed@t20: missing artifact reference"]
