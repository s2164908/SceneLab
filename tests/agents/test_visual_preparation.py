"""Opt-in calibration diagnostics; the runtime V stays interim and uncalibrated."""

from __future__ import annotations

import math

import pytest

from scenelab.agents import vision
from scenelab.contracts.evidence import LuminanceMetrics
from scenelab.evidence.metrics import calculate_metrics
from tests.agents.critic_support import clean_spec, defect_spec, manifest_for
from tests.agents.test_vision import _critique_for


@pytest.fixture
def measured(tmp_path):  # type: ignore[no-untyped-def]
    manifest, _gates, reader, _store = manifest_for(tmp_path, clean_spec())
    metrics = calculate_metrics(manifest, reader).model_copy(
        update={
            "luminance": LuminanceMetrics(
                measurable=True,
                exit_mid_ratio=100.0,
                near_mid_ratio=50.0,
                exit_median=0.25,
                mid_median=0.005,
            )
        }
    )
    return manifest, _critique_for(manifest, metrics), metrics


def _evaluate(measured, **options):  # type: ignore[no-untyped-def]
    return vision.evaluate_visual_gates(
        *measured, rubric_sha256="e" * 64, calibration_sha256="f" * 64, **options
    )


def _window():  # type: ignore[no-untyped-def]
    # Synthetic test bounds, not a proposed calibration window.
    return vision.AbsoluteExposureWindow(exit_min=0.1, exit_max=1.0, mid_min=0.001, mid_max=0.01)


def test_prepared_rule_records_caveats_in_the_critique_without_vetoing_v(measured):  # type: ignore[no-untyped-def]
    manifest, assessment, metrics = measured
    assessment = assessment.model_copy(update={"uncertainties": ["a dark mark could be a shadow"]})
    values = manifest, assessment, metrics
    assert _evaluate(values).status == "abstain"
    report = _evaluate(values, diagnostic_caveats_not_blocking=True)
    assert report.status == "pass" and report.complete
    assert report.unresolved_disagreements == []
    assert assessment.uncertainties == ["a dark mark could be a shadow"]
    assert report.rubric_sha256 == "e" * 64 and report.calibration_sha256 == "f" * 64


def test_prepared_rule_still_blocks_disagreement_between_assessments(measured):  # type: ignore[no-untyped-def]
    report = _evaluate(
        measured,
        diagnostic_caveats_not_blocking=True,
        acceptance_disagreements=["the second assessment fails robot visibility"],
    )
    assert report.status == "abstain" and not report.complete
    assert report.unresolved_disagreements == ["the second assessment fails robot visibility"]


@pytest.mark.parametrize(
    ("caveats", "dissent", "dropped"),
    [
        (16, 3, "4 more of the critic's uncertainties are recorded in its critique"),
        (0, 20, "5 more acceptance disagreements are not listed"),
        (
            2,
            18,
            "3 more acceptance disagreements are not listed; "
            "2 more of the critic's uncertainties are recorded in its critique",
        ),
    ],
)
def test_a_full_list_drops_caveats_first_and_names_what_it_dropped(  # type: ignore[no-untyped-def]
    measured, caveats, dissent, dropped
):
    """Review A1-001: disagreements between assessments were dropped before the critic's caveats,
    and the summary line called every dropped entry an acceptance disagreement."""
    manifest, assessment, metrics = measured
    critic = [f"caveat {index}" for index in range(caveats)]
    between = [f"assessment {index} fails robot visibility" for index in range(dissent)]
    values = manifest, assessment.model_copy(update={"uncertainties": critic}), metrics
    report = _evaluate(values, acceptance_disagreements=between)
    assert report.status == "abstain" and len(report.unresolved_disagreements) == 16
    assert report.unresolved_disagreements[: min(dissent, 15)] == between[:15]
    assert report.unresolved_disagreements[-1] == dropped


@pytest.mark.parametrize("decision", ["fail", "abstain", "not_applicable"])
def test_prepared_rule_keeps_nonpassing_critic_decisions(measured, decision):  # type: ignore[no-untyped-def]
    manifest, assessment, metrics = measured
    values = manifest, assessment.model_copy(update={"decision": decision}), metrics
    assert _evaluate(values, diagnostic_caveats_not_blocking=True).status == decision


@pytest.mark.parametrize(
    ("region", "value"),
    [
        ("exit_median", 0.1),
        ("exit_median", 1.0),
        ("mid_median", 0.001),
        ("mid_median", 0.01),
    ],
)
def test_exposure_window_includes_each_boundary(measured, region, value):  # type: ignore[no-untyped-def]
    manifest, assessment, metrics = measured
    lum = metrics.luminance.model_copy(update={region: value})
    assert (
        _evaluate(
            (manifest, assessment, metrics.model_copy(update={"luminance": lum})),
            exposure_window=_window(),
        ).status
        == "pass"
    )


@pytest.mark.parametrize(
    ("region", "value"),
    [
        ("exit_median", 0.09),
        ("exit_median", 1.01),
        ("mid_median", 0.0009),
        ("mid_median", 0.011),
    ],
)
@pytest.mark.parametrize("decision", ["pass", "abstain", "not_applicable"])
def test_exposure_window_fails_measured_violations_before_critic_decision(
    measured, region, value, decision
):  # type: ignore[no-untyped-def]
    manifest, assessment, metrics = measured
    lum = metrics.luminance.model_copy(update={region: value})
    values = (
        manifest,
        assessment.model_copy(update={"decision": decision}),
        metrics.model_copy(update={"luminance": lum}),
    )
    # Ratios are identical: only the explicitly supplied absolute window distinguishes the exposure.
    assert _evaluate(values).status == decision
    report = _evaluate(values, exposure_window=_window())
    assert report.status == "fail" and not report.complete
    assert (
        f"{region} is outside the supplied absolute exposure window"
        in report.unresolved_disagreements
    )


@pytest.mark.parametrize("region", ["exit_median", "mid_median"])
def test_exposure_window_abstains_on_a_missing_absolute_measurement(measured, region):  # type: ignore[no-untyped-def]
    manifest, assessment, metrics = measured
    lum = metrics.luminance.model_copy(update={region: None})
    values = manifest, assessment, metrics.model_copy(update={"luminance": lum})
    assert _evaluate(values).status == "pass"
    report = _evaluate(values, exposure_window=_window(), diagnostic_caveats_not_blocking=True)
    assert report.status == "abstain" and not report.complete
    assert "absolute exposure measurements are not available" in report.unresolved_disagreements


def test_prepared_options_cannot_hide_a_measured_framing_violation(tmp_path):  # type: ignore[no-untyped-def]
    manifest, _gates, reader, _store = manifest_for(tmp_path, defect_spec("camera_framed_out"))
    metrics = calculate_metrics(manifest, reader).model_copy(
        update={"luminance": LuminanceMetrics(measurable=False)}
    )
    assessment = _critique_for(manifest, metrics, "not_applicable")
    report = _evaluate(
        (manifest, assessment, metrics),
        exposure_window=_window(),
        diagnostic_caveats_not_blocking=True,
    )
    assert report.status == "fail" and not report.complete


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("exit_min", -1.0),
        ("mid_min", -0.01),
        ("exit_max", math.inf),
        ("mid_max", math.nan),
        ("exit_min", 1.1),
        ("mid_min", 0.02),
    ],
)
def test_exposure_window_refuses_invalid_bounds(field, value):  # type: ignore[no-untyped-def]
    bounds = {"exit_min": 0.1, "exit_max": 1.0, "mid_min": 0.001, "mid_max": 0.01, field: value}
    with pytest.raises(ValueError, match="exposure window"):
        vision.AbsoluteExposureWindow(**bounds)


def test_the_frozen_window_is_two_stops_either_side_of_the_reference_medians():  # type: ignore[no-untyped-def]
    window = vision.FROZEN_EXPOSURE_WINDOW
    # DEC-8: the unmodified reference's medians (artifacts/vision-calibration/report-repeat.json).
    for median, lower, upper in (
        (0.2412, window.exit_min, window.exit_max),
        (0.00235, window.mid_min, window.mid_max),
    ):
        assert math.isclose(math.log2(median / lower), 2.0, abs_tol=0.02)
        assert math.isclose(math.log2(upper / median), 2.0, abs_tol=0.02)


@pytest.mark.parametrize("stops", [-3.5, 3.5])
def test_the_frozen_options_fail_a_scene_the_ratios_cannot_see_is_misexposed(measured, stops):  # type: ignore[no-untyped-def]
    manifest, assessment, metrics = measured
    gain = 2.0**stops
    reference = LuminanceMetrics(
        measurable=True,
        exit_mid_ratio=100.0,
        near_mid_ratio=50.0,
        exit_median=0.2412,
        mid_median=0.00235,
    )
    shifted = reference.model_copy(
        update={"exit_median": 0.2412 * gain, "mid_median": 0.00235 * gain}
    )
    for lum, interim, frozen in ((reference, "pass", "pass"), (shifted, "pass", "fail")):
        values = manifest, assessment, metrics.model_copy(update={"luminance": lum})
        assert _evaluate(values).status == interim
        assert _evaluate(values, **vision.frozen_visual_gate_options()).status == frozen


def test_the_pipeline_applies_the_frozen_options_only_with_real_hashes(db_engine):  # type: ignore[no-untyped-def]
    from scenelab.orchestration.pipeline import pipeline_for_tests

    interim = pipeline_for_tests(db_engine, None)
    assert not interim.visual_calibrated and interim.visual_gate_options() == {}
    frozen = pipeline_for_tests(
        db_engine, None, rubric_sha256="1" * 64, calibration_sha256="2" * 64
    )
    assert frozen.visual_calibrated
    assert frozen.visual_gate_options() == vision.frozen_visual_gate_options()
