"""Properties of the committed real captures (builder v2; no Unity run, no EXRs needed).

The luminance numbers come from the small ``numeric_metrics.json`` that ``scenelab verify-evidence``
writes next to each capture (the EXRs behind them are not kept in git); the mask properties are checked
directly on the committed mask PNGs. These pin what the amendment in ``docs/unity_io_contract.md``
claims, so a regression in the capture code or the photometric model shows up as a failing test the
next time the evidence is regenerated.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from scenelab.contracts.evidence import (
    DENOMINATOR_FLOOR,
    EXPECTED_ROBOT_VISIBLE,
    MIN_ROI_PIXELS,
    HardGateReport,
    MaskLabel,
    NumericMetrics,
)

REPO = Path(__file__).resolve().parents[2]
REFERENCE = REPO / "artifacts" / "execution-reference-r2"
DEFECT = REPO / "artifacts" / "execution-lighting-defect"
PRE_FIX = REPO / "artifacts" / "execution-reference"
EXIT_MID_MIN, NEAR_MID_MIN = 4.0, 1.5  # the frozen V thresholds (plan Global Constraints)

pytestmark = pytest.mark.skipif(
    not (REFERENCE / "numeric_metrics.json").is_file(),
    reason="the real reference capture is not in this checkout",
)


def _metrics(capture: Path) -> NumericMetrics:
    return NumericMetrics.model_validate_json((capture / "numeric_metrics.json").read_text("utf-8"))


def _mask(capture: Path, camera: str, seconds: int) -> np.ndarray:
    with Image.open(capture / "frames" / f"{camera}_t{seconds}_mask.png") as image:
        return np.asarray(image)


def test_reference_meets_the_frozen_visual_numbers_with_margin():
    luminance = _metrics(REFERENCE).luminance
    assert luminance is not None and luminance.measurable and not luminance.flags
    assert luminance.exit_mid_ratio is not None and luminance.near_mid_ratio is not None
    assert luminance.exit_mid_ratio >= EXIT_MID_MIN * 5, "need real margin, not a threshold graze"
    assert luminance.near_mid_ratio >= NEAR_MID_MIN * 5
    for pixels in (luminance.mid_pixels, luminance.opening_pixels, luminance.exit_pixels):
        assert pixels >= MIN_ROI_PIXELS


def test_the_interior_is_dark_but_measurable_and_the_exterior_is_brightest():
    """The denominator is a measurement, not a floor clip, and the spill is dimmer than its source."""
    luminance = _metrics(REFERENCE).luminance
    assert luminance is not None
    assert luminance.mid_median is not None and luminance.opening_median is not None
    assert luminance.exit_median is not None
    assert luminance.mid_median >= 10 * DENOMINATOR_FLOOR
    assert luminance.mid_median < luminance.opening_median < luminance.exit_median


def test_the_lighting_defect_is_visual_only_and_fails_near_mid():
    """Entry proxy 0: every physical hard gate still passes, but the opening is no brighter than mid."""
    gates = HardGateReport.model_validate_json((DEFECT / "hard_gates.json").read_text("utf-8"))
    assert gates.valid, [check for check in gates.checks if not check.passed]
    luminance = _metrics(DEFECT).luminance
    assert luminance is not None and luminance.measurable and not luminance.flags
    assert luminance.near_mid_ratio is not None and luminance.near_mid_ratio < NEAR_MID_MIN
    # Only the opening light changed: the sunlit exterior is identical to the reference.
    reference = _metrics(REFERENCE).luminance
    assert reference is not None and reference.exit_median == pytest.approx(luminance.exit_median)
    assert luminance.exit_mid_ratio is not None and luminance.exit_mid_ratio >= EXIT_MID_MIN


def test_ground_label_marks_only_the_ground_seen_through_the_opening():
    """Occlusion-aware masks: the ground is a small patch at the exit disc, not a band over the wall."""
    for seconds in (0, 10, 20):
        labels = _mask(REFERENCE, "interior_fixed", seconds)
        ys, xs = np.where(labels == int(MaskLabel.OUTDOOR_GROUND))
        assert MIN_ROI_PIXELS <= xs.size <= 2000, f"t{seconds}: {xs.size} ground pixels"
        # The 1 m-radius opening 18 m away is about 35 px in radius around (640, 372).
        assert xs.min() >= 590 and xs.max() <= 690, (
            f"t{seconds}: ground spans x {xs.min()}..{xs.max()}"
        )
        assert ys.min() >= 370 and ys.max() <= 420, (
            f"t{seconds}: ground spans y {ys.min()}..{ys.max()}"
        )


def test_pre_fix_capture_painted_the_ground_label_over_the_pipe_wall():
    """The evidence behind amendment 1: the v1 silhouette mask labelled thousands of wall pixels as ground."""
    if not (PRE_FIX / "frames" / "interior_fixed_t0_mask.png").is_file():
        pytest.skip("the pre-fix capture is not in this checkout")
    labels = _mask(PRE_FIX, "interior_fixed", 0)
    _, xs = np.where(labels == int(MaskLabel.OUTDOOR_GROUND))
    assert xs.size > 5000, "the v1 mask overwrote interior wall pixels with the ground label"
    assert xs.max() - xs.min() > 400, "a band far wider than the ~70 px opening"


@pytest.mark.parametrize("frame_id", sorted(EXPECTED_ROBOT_VISIBLE))
def test_the_robot_is_in_the_mask_of_every_expected_visible_frame(frame_id):
    camera, _, time_part = frame_id.partition("@t")
    labels = _mask(REFERENCE, camera, int(time_part))
    assert int((labels == int(MaskLabel.ROBOT)).sum()) > 0, f"no ROBOT pixels in {frame_id}"


def test_the_deck_is_labelled_and_every_label_belongs_to_the_contract():
    allowed = {int(label) for label in MaskLabel}
    for camera in ("chase", "interior_fixed", "exterior_fixed"):
        for seconds in (0, 10, 20):
            labels = _mask(REFERENCE, camera, seconds)
            assert set(int(v) for v in np.unique(labels)) <= allowed
    # Seen from the interior camera the deck is a large trapezoid; without a deck proxy it would
    # be mislabelled as the wall it hides.
    assert int((_mask(REFERENCE, "interior_fixed", 0) == int(MaskLabel.SUPPORT_DECK)).sum()) > 10000


def test_exposure_is_applied_identically_to_the_exr_and_the_png():
    evidence = json.loads((REFERENCE / "exposure_check.json").read_text("utf-8"))
    assert evidence["expected_gain"] == pytest.approx(2.0 ** evidence["ev"])
    for stem, frame in evidence["frames"].items():
        assert frame["exr_ratio_min"] == pytest.approx(evidence["expected_gain"]), stem
        assert frame["exr_ratio_max"] == pytest.approx(evidence["expected_gain"]), stem
        assert frame["png_vs_scaled_exr_max_abs_err_8bit"] <= 1.0, stem


def test_both_captures_were_executed_by_builder_v2_on_a_passing_receipt():
    for capture in (REFERENCE, DEFECT):
        receipt = json.loads((capture / "execution_receipt.json").read_text("utf-8"))
        build = json.loads((capture / "build_receipt.json").read_text("utf-8"))
        assert receipt["passed"] is True and all(receipt["gates"].values()), capture.name
        assert build["builder_version"] == "scenelab.builder.v2", capture.name
        assert build["success"] is True
