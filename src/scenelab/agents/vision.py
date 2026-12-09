"""Ordinal vision critic and the frozen visual predicate helpers (plan T11)."""

from __future__ import annotations

import math
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    CritiqueDraft,
    Finding,
    InvocationContext,
    ModelPort,
    VerifiedFrame,
    validate_agent_output,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import (
    EXPECTED_ROBOT_VISIBLE,
    FRAME_IDS,
    MIN_ROI_PIXELS,
    EvidenceManifest,
    FramingMetrics,
    GateStatus,
    NumericMetrics,
    VisualGateReport,
)
from scenelab.contracts.goals import GoalSpec

VISION_TEMPLATE = "vision_critic"
CRITIC_ID = "vision-1"
EXIT_MID_MIN = 4.0
NEAR_MID_MIN = 1.5
MIN_ORDINAL = 3
# Contract bounds: a critique holds 32 findings and 16 uncertainties, a V report 16 disagreements.
MAX_FINDINGS = 32
MAX_NOTES = 16


def _bounded(others: Sequence[str], own: Sequence[str], surplus: Callable[[int], str]) -> list[str]:
    """Others' entries (the model's, or disagreements between assessments), then the verifier's
    own, within the 16-entry contract bound.

    The verifier's entries are never dropped: when both do not fit, the tail of ``others`` is
    replaced by one line, ``surplus(count)``, saying how many were left out.  The verifier adds at
    most six entries of its own, so they always fit beside that line; ``room`` is clamped anyway.
    """
    if len(others) + len(own) <= MAX_NOTES:
        return [*others, *own]
    room = max(0, MAX_NOTES - len(own) - 1)
    return [*others[:room], surplus(len(others) - room), *own]


def _dropped_disagreements(count: int, caveats: int) -> str:
    """Name what a full V report left out: the critic's caveats go first, then disagreements
    between assessments."""
    from_caveats = min(count, caveats)
    parts = []
    if count > from_caveats:
        parts.append(f"{count - from_caveats} more acceptance disagreements are not listed")
    if from_caveats:
        parts.append(
            f"{from_caveats} more of the critic's uncertainties are recorded in its critique"
        )
    return "; ".join(parts)


@dataclass(frozen=True)
class AbsoluteExposureWindow:
    """Optional calibration diagnostic bounds on scene-referred exit/mid radiance.

    The class has no numeric defaults; DEC-8's bounds are ``FROZEN_EXPOSURE_WINDOW`` and apply
    only once V is frozen. Preparing or evaluating a window never freezes calibration.
    """

    exit_min: float
    exit_max: float
    mid_min: float
    mid_max: float

    def __post_init__(self) -> None:
        for lower, upper in ((self.exit_min, self.exit_max), (self.mid_min, self.mid_max)):
            if not (math.isfinite(lower) and math.isfinite(upper) and 0 <= lower <= upper):
                raise ValueError(
                    "absolute exposure window requires finite, ordered nonnegative bounds"
                )


# DEC-8 (decided 2026-10-13): the frozen V's absolute exposure window, +/-2 EV (a factor of 4)
# around the unmodified reference's measured medians (exit 0.2412, mid 0.00235), inclusive.
FROZEN_EXPOSURE_WINDOW = AbsoluteExposureWindow(
    exit_min=0.060, exit_max=0.965, mid_min=0.00059, mid_max=0.0094
)


def frozen_visual_gate_options() -> dict[str, Any]:
    """The options the frozen V adds to the interim predicate (DEC-7 amendment 2, DEC-8).

    The critic's other caveats stay in its critique and do not block, and the absolute exposure
    window applies. Only a pipeline whose rubric and calibration hashes are real, so after X1,
    applies them; until then V keeps the recorded interim rule.
    """
    return {"diagnostic_caveats_not_blocking": True, "exposure_window": FROZEN_EXPOSURE_WINDOW}


@dataclass(frozen=True)
class CalibrationItem:
    """One blinded bundle rated by a human; the pilot's calibration input."""

    bundle_id: str
    rater_a: dict[str, int]
    rater_b: dict[str, int]


def calibrate_rubric(items: Sequence[CalibrationItem]) -> dict[str, Any]:
    """Ordinal agreement over two blinded raters' ratings; an empty input cannot freeze V."""
    if not items:
        raise ValueError("rater input is required to calibrate the rubric")
    keys = sorted(
        {key for item in items for key in item.rater_a}
        | {key for item in items for key in item.rater_b}
    )
    agreement = {
        key: sum(abs(item.rater_a.get(key, 0) - item.rater_b.get(key, 0)) for item in items)
        / len(items)
        for key in keys
    }
    systematic = [key for key, mean_abs in agreement.items() if mean_abs >= 1.0]
    return {"items": len(items), "mean_absolute_disagreement": agreement, "systematic": systematic}


class VisionCritic:
    def __init__(
        self,
        model: ModelPort,
        *,
        template: PromptTemplate | None = None,
        expected_visible: frozenset[str] = EXPECTED_ROBOT_VISIBLE,
    ) -> None:
        self._model = model
        self._template = template or load_prompt_template(VISION_TEMPLATE)
        self.expected_visible = expected_visible

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def inspect(
        self,
        goal: GoalSpec,
        frames: list[VerifiedFrame],
        metrics: NumericMetrics,
        context: InvocationContext,
        *,
        manifest_sha256: str,
        prompt: str | None = None,
    ) -> Critique:
        ids = [frame.frame_id for frame in frames]
        if ids != list(FRAME_IDS):
            raise SceneLabError(
                "vision criticism requires the canonical nine frames in order",
                code=ErrorCode.ARTIFACT_INVALID,
                field="frames",
                observed=ids,
            )
        model_input: dict[str, Any] = {
            "goal_id": str(goal.goal_id),
            "manifest_sha256": manifest_sha256,
            "expected_visible": sorted(self.expected_visible),
            # The same nine frames the images carry, in order, so no mapping has to be guessed.
            "frames": [
                {
                    "image": position,
                    "frame_id": frame.frame_id,
                    "camera": frame.camera_id,
                    "simulated_time_s": frame.sim_time_s,
                    "robot_expected_visible": frame.frame_id in self.expected_visible,
                }
                for position, frame in enumerate(frames, start=1)
            ],
            "luminance": metrics.luminance.model_dump(mode="json") if metrics.luminance else None,
            "framing": metrics.framing.model_dump(mode="json") if metrics.framing else None,
        }
        if prompt:
            # prompt_adherence is meaningless without the request itself; the goal object only
            # carries its hash.
            model_input["goal"] = {
                "prompt": prompt,
                "preferences": [preference.description for preference in goal.soft_preferences],
            }
        payload: dict[str, Any] = {"system": self._template.text, "input": model_input}
        response = self._model.generate_vision(AgentRole.VISION_CRITIC, payload, frames, context)
        draft = validate_agent_output(AgentRole.VISION_CRITIC, response.output)
        assert isinstance(draft, CritiqueDraft)
        if draft.evidence_manifest_sha256 != manifest_sha256:
            raise SceneLabError(
                "critique references a different evidence manifest",
                code=ErrorCode.ARTIFACT_INVALID,
                field="evidence_manifest_sha256",
            )
        decision = draft.decision
        # The measurable half of V is decided by the verifier, not the model (as with the hard gates):
        # a luminance ratio below its frozen minimum, or a robot or pipe mouth that the masks show
        # cropped or missing, is a cited finding that drives refinement and fails the critic's
        # decision whatever the model decided (the AI engineering review's rule: a visible defect
        # blocks, a mere caveat does not).
        measured = luminance_gate_findings(metrics) + framing_gate_findings(metrics)
        if measured:
            decision = "fail"
        room = MAX_FINDINGS - len(measured)
        findings = [*draft.findings[:room], *measured]
        notes: list[str] = []
        if len(draft.findings) > room:
            notes.append(
                f"{len(draft.findings) - room} more findings from the model are not listed "
                f"(a critique holds at most {MAX_FINDINGS})"
            )
        if metrics.framing is not None and not metrics.framing.measurable:
            notes.append("framing regions are not measurable")
            if decision == "pass":
                decision = "abstain"
        if metrics.luminance is not None and not metrics.luminance.measurable:
            notes.append("luminance regions are not measurable")
            if decision == "pass":
                decision = "abstain"
        if metrics.luminance is not None:
            luminance = metrics.luminance
            if luminance.mid_pixels < MIN_ROI_PIXELS and decision == "pass":
                notes.append("mid-pipe ROI is too small to score")
                decision = "abstain"
        uncertainties = _bounded(
            draft.uncertainties,
            notes,
            lambda count: (
                f"{count} more uncertainties from the model are not listed "
                f"(a critique holds at most {MAX_NOTES})"
            ),
        )
        return Critique(
            critic_id=CRITIC_ID,
            candidate_id=uuid_for(manifest_sha256),
            evidence_manifest_sha256=manifest_sha256,
            model_id=response.model_id,
            prompt_template_sha256=self._template.sha256,
            findings=findings,
            scores=draft.scores,
            evidence_sufficiency=draft.evidence_sufficiency,
            decision=decision,
            uncertainties=uncertainties,
            recommended_mutations=draft.recommended_mutations,
        )


def luminance_gate_findings(metrics: NumericMetrics) -> list[Finding]:
    """One cited finding per measured luminance ratio that is below the frozen minimum.

    An unmeasurable region yields none: that is an abstention, never a favourable or an unfavourable
    number.
    """
    luminance = metrics.luminance
    if luminance is None or not luminance.measurable:
        return []
    findings: list[Finding] = []
    for name, observed, minimum, where in (
        (
            "exit_mid_ratio",
            luminance.exit_mid_ratio,
            EXIT_MID_MIN,
            "the outdoor ground beyond the exit",
        ),
        ("near_mid_ratio", luminance.near_mid_ratio, NEAR_MID_MIN, "the opening zone"),
    ):
        if observed is None or observed >= minimum:
            continue
        findings.append(
            Finding(
                finding_id=f"v-{name.replace('_', '-')}",
                severity="major",
                claim=(
                    f"the measured {name.replace('_', ' ')} is {observed:.2f}, below the frozen "
                    f"minimum {minimum}: {where} is not clearly brighter than the pipe interior"
                ),
                evidence_refs=[f"metric:{name}"],
                metric="lighting_contrast",
                observed=round(float(observed), 4),
                expected=f">= {minimum}",
                confidence="high",
            )
        )
    return findings


def _framing_finding_id(prefix: str, frame_id: str) -> str:
    return f"v-framing-{prefix}-{frame_id.replace('@', '-').replace('_', '-')}"


def framing_gate_findings(metrics: NumericMetrics) -> list[Finding]:
    """One cited finding per measured framing defect; unmeasurable input yields none.

    The robot must be present and fully inside every expected-visible frame, and the exterior view
    at t=20 s must show the whole pipe mouth.  These are measurements from the label masks, not
    opinions, so they carry the same authority as the luminance ratios.
    """
    framing: FramingMetrics | None = metrics.framing
    if framing is None or not framing.measurable:
        return []
    findings: list[Finding] = []
    for frame_id, count in sorted(framing.robot_pixels.items()):
        if count > 0:
            continue
        findings.append(
            Finding(
                finding_id=_framing_finding_id("robot-missing", frame_id),
                severity="blocking",
                claim=(
                    f"the robot is not visible in {frame_id} although the capture profile expects "
                    "it there: the camera does not show the subject it must show"
                ),
                evidence_refs=[f"frame:{frame_id}", "metric:framing_robot_pixels"],
                metric="expected_view_robot_visibility",
                observed=0,
                expected="> 0",
                confidence="high",
            )
        )
    for frame_id, count in sorted(framing.robot_border_pixels.items()):
        if count == 0:
            continue
        findings.append(
            Finding(
                finding_id=_framing_finding_id("robot-clipped", frame_id),
                severity="major",
                claim=(
                    f"the frame {frame_id} crops the robot: {count} robot pixels lie on the image "
                    "border, so part of the subject is outside the picture"
                ),
                evidence_refs=[f"frame:{frame_id}", "metric:framing_robot_border_pixels"],
                metric="composition",
                observed=count,
                expected="0",
                confidence="high",
            )
        )
    opening_count = framing.opening_pixels.get("exterior_fixed@t20")
    if opening_count is not None and opening_count <= 0:
        findings.append(
            Finding(
                finding_id=_framing_finding_id("mouth-missing", "exterior_fixed@t20"),
                severity="blocking",
                claim=(
                    "the exterior view at t=20 s does not show the far pipe mouth, so the view does "
                    "not demonstrate the robot leaving the pipe"
                ),
                evidence_refs=["frame:exterior_fixed@t20", "metric:framing_opening_pixels"],
                metric="composition",
                observed=0,
                expected="> 0",
                confidence="high",
            )
        )
    opening_border = framing.opening_border_pixels.get("exterior_fixed@t20", 0)
    if opening_border > 0:
        findings.append(
            Finding(
                finding_id=_framing_finding_id("mouth-clipped", "exterior_fixed@t20"),
                severity="major",
                claim=(
                    f"the pipe mouth is cut off at the edge of the frame: {opening_border} "
                    "opening pixels lie on the image border"
                ),
                evidence_refs=["frame:exterior_fixed@t20", "metric:framing_opening_border_pixels"],
                metric="composition",
                observed=opening_border,
                expected="0",
                confidence="high",
            )
        )
    return findings


def uuid_for(manifest_sha256: str) -> UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, manifest_sha256)


def vision_unavailable(manifest_sha256: str, *, template_sha256: str, reason: str) -> Critique:
    """The critic gave no usable answer: an abstention at low sufficiency, never a pass or a fail.

    A model that returned no parsable reply (after the gateway's one repair) must not abort a run: the
    visual gate treats the abstention as it treats any other and the reason stays on the record.
    """
    return Critique(
        critic_id=CRITIC_ID,
        candidate_id=uuid_for(manifest_sha256),
        evidence_manifest_sha256=manifest_sha256,
        model_id="unavailable",
        prompt_template_sha256=template_sha256,
        findings=[],
        scores={},
        evidence_sufficiency="low",
        decision="abstain",
        uncertainties=[reason],
        recommended_mutations=[],
    )


def evaluate_visual_gates(
    manifest: EvidenceManifest,
    assessment: Critique,
    metrics: NumericMetrics,
    *,
    rubric_sha256: str,
    calibration_sha256: str,
    diagnostic_caveats_not_blocking: bool = False,
    acceptance_disagreements: Sequence[str] = (),
    exposure_window: AbsoluteExposureWindow | None = None,
) -> VisualGateReport:
    """The interim V predicate with opt-in calibration diagnostics.

    The order of the verdicts is part of the predicate.  V fails on a measured violation (a
    luminance ratio below its frozen minimum, or a robot or pipe mouth that the masks show cropped
    or missing) whatever the critic decided, and on the critic's own ``fail``.  Otherwise the
    critic's ``not_applicable`` stands.  Otherwise V abstains on anything it cannot establish:
    unmeasurable luminance or framing, an abstention, evidence below medium sufficiency, no cited
    assessment or any other unresolved disagreement.  Only then does it pass, when the ratios and
    the ordinal floors hold, and fail when they do not.

    The default is the recorded interim rule. Calibration diagnostics may keep the critic's
    caveats only in its unchanged critique while separately supplying actual disagreement
    between assessments. An optional absolute exposure window adds measured failures and
    abstains when its inputs are unavailable. These options cannot mark a report calibrated:
    the pipeline applies ``frozen_visual_gate_options()`` only when its rubric and calibration
    hashes are real, and supplies the placeholder hashes until X1.
    """
    luminance = metrics.luminance
    luminance_measured = False
    ratios_ok = False
    if (
        luminance is not None
        and luminance.measurable
        and luminance.exit_mid_ratio is not None
        and luminance.near_mid_ratio is not None
    ):
        luminance_measured = True
        ratios_ok = (
            luminance.exit_mid_ratio >= EXIT_MID_MIN and luminance.near_mid_ratio >= NEAR_MID_MIN
        )
    exposure_violations: list[str] = []
    exposure_measured = exposure_window is None
    if exposure_window is not None:
        exposure_measured = bool(
            luminance is not None
            and luminance.measurable
            and luminance.exit_median is not None
            and luminance.mid_median is not None
        )
        if luminance is not None and luminance.measurable:
            for name, value, lower, upper in (
                (
                    "exit_median",
                    luminance.exit_median,
                    exposure_window.exit_min,
                    exposure_window.exit_max,
                ),
                (
                    "mid_median",
                    luminance.mid_median,
                    exposure_window.mid_min,
                    exposure_window.mid_max,
                ),
            ):
                if value is not None and not lower <= value <= upper:
                    exposure_violations.append(
                        f"{name} is outside the supplied absolute exposure window"
                    )
    adherence = assessment.scores.get("prompt_adherence")
    visibility = assessment.scores.get("expected_view_robot_visibility")
    ordinals_ok = (
        adherence is not None
        and visibility is not None
        and adherence >= MIN_ORDINAL
        and visibility >= MIN_ORDINAL
    )
    framing = metrics.framing
    framing_measured = framing is not None and framing.measurable
    framing_violated = framing is not None and framing.measurable and not framing.clean
    own: list[str] = list(exposure_violations)
    if not exposure_measured:
        own.append("absolute exposure measurements are not available")
    if not luminance_measured:
        own.append("luminance measurements are not available")
    if not framing_measured:
        own.append("framing measurements are not available")
    elif framing_violated:
        own.append("the measured framing crops or omits a required subject")
    if assessment.evidence_sufficiency not in {"medium", "high"}:
        own.append("evidence sufficiency below medium")
    if not (assessment.findings or adherence is not None or visibility is not None):
        own.append("no cited assessment")
    caveats = [] if diagnostic_caveats_not_blocking else assessment.uncertainties
    # Disagreement between assessments outranks a caveat: a full list drops the caveats first.
    disagreements = [*acceptance_disagreements, *caveats]
    status: GateStatus
    if (
        framing_violated
        or luminance_gate_findings(metrics)
        or exposure_violations
        or assessment.decision == "fail"
    ):
        status = "fail"
    elif assessment.decision == "not_applicable":
        status = "not_applicable"
    elif assessment.decision == "abstain" or disagreements or own:
        status = "abstain"
    elif ratios_ok and ordinals_ok:
        status = "pass"
    else:
        status = "fail"
    disagreements = _bounded(
        disagreements, own, lambda count: _dropped_disagreements(count, len(caveats))
    )
    return VisualGateReport(
        report_id=uuid_for(manifest.sha256() + ":v"),
        manifest_sha256=manifest.sha256(),
        rubric_sha256=rubric_sha256,
        calibration_sha256=calibration_sha256,
        complete=status == "pass",
        exit_mid_ratio=None if luminance is None else luminance.exit_mid_ratio,
        near_mid_ratio=None if luminance is None else luminance.near_mid_ratio,
        prompt_adherence=adherence,
        expected_view_robot_visibility=visibility,
        evidence_sufficiency=assessment.evidence_sufficiency,
        status=status,
        cited_frame_ids=[
            ref.split(":")[-1]
            for finding in assessment.findings
            for ref in finding.evidence_refs
            if ref.startswith("frame:") and ref.split(":")[-1] in FRAME_IDS
        ][:9],
        unresolved_disagreements=disagreements,
    )


def visual_not_applicable(
    manifest_sha256: str, *, rubric_sha256: str, calibration_sha256: str
) -> VisualGateReport:
    """Compiler/import failures carry no frames: V is not applicable, never silently passed."""
    return VisualGateReport(
        report_id=uuid_for(manifest_sha256 + ":v-na"),
        manifest_sha256=manifest_sha256,
        rubric_sha256=rubric_sha256,
        calibration_sha256=calibration_sha256,
        complete=False,
        evidence_sufficiency="low",
        status="not_applicable",
    )
