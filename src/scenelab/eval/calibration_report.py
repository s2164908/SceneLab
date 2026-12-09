"""Run the vision critic over the calibration captures and compare it with two raters (T11).

The report states what the critic does on twelve scenes whose quality is known, how well two blinded
raters agree with each other, and where the critic and the raters part ways.  The raters are human, or
under DEC-17 two independent AI agents; the report names which (``raters.kind``), so agent ratings are
never read as human ones.  It also evaluates the visual predicate V on each scene under the interim
rule, under calibration amendment 2 (a critic's own caveats are recorded but do not block V) and, given
a window, under amendment 2 with DEC-8's absolute exposure window, and compares each rule's verdict
with the raters' decisions scene by scene (``v_vs_raters``), so the operator who freezes V decides on
numbers.  Nothing here freezes anything: that stays an operator decision.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from scenelab.agents.goal_compiler import reference_goal
from scenelab.agents.vision import (
    AbsoluteExposureWindow,
    VisionCritic,
    calibrate_rubric,
    evaluate_visual_gates,
)
from scenelab.contracts.agents import MAX_OUTPUT_TOKENS, AgentRole, InvocationContext
from scenelab.contracts.errors import SceneLabError
from scenelab.eval.calibration import (
    DIMENSIONS,
    CalibrationScene,
    Rating,
    blinded_ids,
    load_manifest,
    pair_ratings,
    read_captures,
)
from scenelab.evidence.frames import verified_frames
from scenelab.evidence.metrics import calculate_metrics
from scenelab.storage.artifacts import ArtifactReader

# The placeholder hashes of an uncalibrated pipeline; a report is explicit that V is not frozen.
RUBRIC_PLACEHOLDER = "e" * 64
CALIBRATION_PLACEHOLDER = "f" * 64
RATER_KINDS = ("human", "agent")


@dataclass
class SceneAssessment:
    scene_id: str
    bundle_id: str
    klass: str
    model_id: str | None = None
    exit_mid_ratio: float | None = None
    near_mid_ratio: float | None = None
    # Absolute linear radiance of the regions: the ratios cancel exposure, these do not.
    exit_median: float | None = None
    mid_median: float | None = None
    scores: dict[str, int] = field(default_factory=dict)
    decision: str | None = None
    evidence_sufficiency: str | None = None
    uncertainties: list[str] = field(default_factory=list)
    cited_frames: list[str] = field(default_factory=list)
    v_interim: str | None = None
    v_amendment_2: str | None = None
    v_amendment_2_exposure_window: str | None = None
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "bundle_id": self.bundle_id,
            "class": self.klass,
            "model_id": self.model_id,
            "exit_mid_ratio": self.exit_mid_ratio,
            "near_mid_ratio": self.near_mid_ratio,
            "exit_median": self.exit_median,
            "mid_median": self.mid_median,
            "scores": self.scores,
            "decision": self.decision,
            "evidence_sufficiency": self.evidence_sufficiency,
            "uncertainties": self.uncertainties,
            "cited_frames": self.cited_frames,
            "v_interim": self.v_interim,
            "v_amendment_2": self.v_amendment_2,
            "v_amendment_2_exposure_window": self.v_amendment_2_exposure_window,
            "error": self.error,
        }


def assess_captures(
    critic: VisionCritic,
    root: Path,
    scenes: Sequence[CalibrationScene],
    *,
    reader: ArtifactReader,
    prompt: str,
    run_id: UUID,
    policy_version: str,
    on_scene: Callable[[SceneAssessment], None] | None = None,
    exposure_window: AbsoluteExposureWindow | None = None,
) -> list[SceneAssessment]:
    """One critic call per captured scene; a failed call is recorded, never dropped."""
    mapping = blinded_ids(scenes)
    captured = read_captures(root)
    goal = reference_goal(
        prompt, "pipe20", reason="calibration set", idempotency_key="calibration"
    ).goal
    assessments: list[SceneAssessment] = []
    for scene in scenes:
        item = SceneAssessment(scene.scene_id, mapping[scene.scene_id], scene.klass)
        record = captured.get(scene.scene_id) or {}
        if not record.get("manifest_sha256"):
            item.error = f"not captured: {record.get('error') or 'no record'}"
            assessments.append(item)
            continue
        try:
            manifest = load_manifest(root, scene.scene_id)
            metrics = calculate_metrics(manifest, reader)
            context = InvocationContext(
                run_id=run_id,
                agent_role=AgentRole.VISION_CRITIC,
                idempotency_key=f"calibration:{scene.scene_id}:{manifest.sha256()[:12]}",
                policy_version=policy_version,
                max_output_tokens=MAX_OUTPUT_TOKENS[AgentRole.VISION_CRITIC],
                deadline_at=datetime.now(UTC) + timedelta(seconds=600),
            )
            critique = critic.inspect(
                goal,
                verified_frames(manifest, reader),
                metrics,
                context,
                manifest_sha256=manifest.sha256(),
                prompt=prompt,
            )
        except SceneLabError as exc:
            item.error = f"{exc.code}: {exc.message[:240]}"
            assessments.append(item)
            if on_scene is not None:
                on_scene(item)
            continue
        item.exit_mid_ratio = metrics.luminance.exit_mid_ratio if metrics.luminance else None
        item.near_mid_ratio = metrics.luminance.near_mid_ratio if metrics.luminance else None
        item.exit_median = metrics.luminance.exit_median if metrics.luminance else None
        item.mid_median = metrics.luminance.mid_median if metrics.luminance else None
        item.model_id = critique.model_id
        item.scores = {key: int(value) for key, value in critique.scores.items()}
        item.decision = critique.decision
        item.evidence_sufficiency = critique.evidence_sufficiency
        item.uncertainties = list(critique.uncertainties)
        item.cited_frames = sorted(
            {
                ref.split(":")[-1]
                for finding in critique.findings
                for ref in finding.evidence_refs
                if ref.startswith("frame:")
            }
        )
        item.v_interim = evaluate_visual_gates(
            manifest,
            critique,
            metrics,
            rubric_sha256=RUBRIC_PLACEHOLDER,
            calibration_sha256=CALIBRATION_PLACEHOLDER,
        ).status
        item.v_amendment_2 = evaluate_visual_gates(
            manifest,
            critique,
            metrics,
            rubric_sha256=RUBRIC_PLACEHOLDER,
            calibration_sha256=CALIBRATION_PLACEHOLDER,
            diagnostic_caveats_not_blocking=True,
        ).status
        if exposure_window is not None:
            item.v_amendment_2_exposure_window = evaluate_visual_gates(
                manifest,
                critique,
                metrics,
                rubric_sha256=RUBRIC_PLACEHOLDER,
                calibration_sha256=CALIBRATION_PLACEHOLDER,
                diagnostic_caveats_not_blocking=True,
                exposure_window=exposure_window,
            ).status
        assessments.append(item)
        if on_scene is not None:
            on_scene(item)
    return assessments


def _mean(values: Sequence[float]) -> float | None:
    return None if not values else round(sum(values) / len(values), 3)


def v_summary(assessments: Sequence[SceneAssessment], field_name: str) -> dict[str, Any]:
    """How often V passes on acceptable scenes and on defective ones, under one rule."""
    scored = [item for item in assessments if getattr(item, field_name) is not None]
    statuses = {item.scene_id: getattr(item, field_name) for item in scored}
    reference = [item for item in scored if item.klass == "reference"]
    defects = [item for item in scored if item.klass != "reference"]
    return {
        "reference_passing": sum(1 for item in reference if statuses[item.scene_id] == "pass"),
        "reference_total": len(reference),
        "defect_passing": sum(1 for item in defects if statuses[item.scene_id] == "pass"),
        "defect_total": len(defects),
        "by_scene": statuses,
    }


def rater_summary(
    first: Sequence[Rating], second: Sequence[Rating], key: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Agreement between the two raters and their consensus per bundle."""
    items = pair_ratings(first, second)
    agreement = calibrate_rubric(items)
    within_one = {
        dimension: round(
            sum(1 for item in items if abs(item.rater_a[dimension] - item.rater_b[dimension]) <= 1)
            / len(items),
            3,
        )
        for dimension in DIMENSIONS
    }
    second_by_bundle = {rating.bundle_id: rating for rating in second}
    consensus: dict[str, dict[str, Any]] = {}
    by_class: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for rating in first:
        other = second_by_bundle[rating.bundle_id]
        means = {
            dimension: (rating.scores[dimension] + other.scores[dimension]) / 2
            for dimension in DIMENSIONS
        }
        decision = rating.decision if rating.decision == other.decision else "disagree"
        consensus[rating.bundle_id] = {"scores": means, "decision": decision}
        klass = str(key[rating.bundle_id]["class"])
        for dimension in DIMENSIONS:
            by_class[klass][dimension].append(means[dimension])
    return {
        "raters": [first[0].rater_id, second[0].rater_id],
        "agreement": agreement,
        "within_one": within_one,
        "consensus": consensus,
        "class_means": {
            klass: {dimension: _mean(values) for dimension, values in dims.items()}
            for klass, dims in by_class.items()
        },
        "decision_disagreements": sorted(
            bundle for bundle, row in consensus.items() if row["decision"] == "disagree"
        ),
    }


def compare_critic(
    assessments: Sequence[SceneAssessment], raters: dict[str, Any]
) -> dict[str, Any]:
    """The critic against the raters' consensus: bias per dimension and the scenes that differ most."""
    consensus = raters["consensus"]
    differences: dict[str, list[float]] = defaultdict(list)
    outliers: list[dict[str, Any]] = []
    decision_matches = 0
    decided = 0
    for item in assessments:
        row = consensus.get(item.bundle_id)
        if row is None or not item.scores:
            continue
        for dimension in DIMENSIONS:
            if dimension not in item.scores:
                continue
            difference = item.scores[dimension] - row["scores"][dimension]
            differences[dimension].append(difference)
            if abs(difference) >= 2:
                outliers.append(
                    {
                        "bundle_id": item.bundle_id,
                        "scene_id": item.scene_id,
                        "dimension": dimension,
                        "critic": item.scores[dimension],
                        "consensus": row["scores"][dimension],
                    }
                )
        if row["decision"] in {"pass", "fail"} and item.decision in {"pass", "fail"}:
            decided += 1
            decision_matches += int(row["decision"] == item.decision)
    return {
        "mean_signed_difference": {
            dimension: _mean(values) for dimension, values in differences.items()
        },
        "mean_absolute_difference": {
            dimension: _mean([abs(value) for value in values])
            for dimension, values in differences.items()
        },
        "systematic_bias": sorted(
            dimension
            for dimension, values in differences.items()
            if abs(sum(values) / len(values)) >= 0.75
        ),
        "outliers": outliers,
        "decision_agreement": {"matching": decision_matches, "decided": decided},
    }


def compare_v(
    assessments: Sequence[SceneAssessment], raters: dict[str, Any], field_name: str
) -> dict[str, Any]:
    """One V rule's verdict against the raters' decision on every scene (the DEC-7 check).

    A scene is *decided* when both raters gave the same accept (``pass``) or reject (``fail``); V
    agrees with them there only on the same verdict, so an abstaining V disagrees with a decided
    scene. Scenes the raters split on, or both called unsure, are listed as undecided.
    """
    consensus = raters["consensus"]
    scenes: dict[str, dict[str, Any]] = {}
    for item in assessments:
        row = consensus.get(item.bundle_id)
        if row is None:
            continue
        verdict = getattr(item, field_name)
        decided = row["decision"] in {"pass", "fail"}
        scenes[item.bundle_id] = {
            "scene_id": item.scene_id,
            "class": item.klass,
            "raters": row["decision"],
            "v": verdict,
            "agrees": (verdict == row["decision"]) if decided else None,
        }
    return {
        "scenes": dict(sorted(scenes.items())),
        "agreeing": sorted(bundle for bundle, row in scenes.items() if row["agrees"] is True),
        "disagreeing": sorted(bundle for bundle, row in scenes.items() if row["agrees"] is False),
        "undecided": sorted(bundle for bundle, row in scenes.items() if row["agrees"] is None),
    }


def build_report(
    assessments: Sequence[SceneAssessment],
    *,
    key: dict[str, dict[str, Any]],
    ratings: tuple[Sequence[Rating], Sequence[Rating]] | None,
    prompt_template_sha256: str | None,
    usd: float | None,
    simulated: bool,
    exposure_window: AbsoluteExposureWindow | None = None,
    rater_kind: str | None = None,
) -> dict[str, Any]:
    if ratings is not None and rater_kind not in RATER_KINDS:
        raise ValueError(f"ratings need a rater kind, one of {RATER_KINDS}")
    raters = None
    if ratings is not None:
        raters = {"kind": rater_kind, **rater_summary(ratings[0], ratings[1], key)}
    predicates = {
        "interim": v_summary(assessments, "v_interim"),
        "amendment_2": v_summary(assessments, "v_amendment_2"),
    }
    if exposure_window is not None:
        predicates["amendment_2_exposure_window"] = v_summary(
            assessments, "v_amendment_2_exposure_window"
        )
    fields = {
        "interim": "v_interim",
        "amendment_2": "v_amendment_2",
        "amendment_2_exposure_window": "v_amendment_2_exposure_window",
    }
    return {
        "schema_version": "1.0",
        "simulated": simulated,
        "frozen": False,
        "note": (
            "a calibration report, not a frozen V: freezing the rubric, the thresholds and the "
            "interim caveat rule is an operator decision recorded as a new calibration version"
        ),
        "critic": {
            "model_ids": sorted({item.model_id for item in assessments if item.model_id}),
            "prompt_template_sha256": prompt_template_sha256,
            "usd": usd,
            "scenes": [item.as_dict() for item in assessments],
        },
        "v_predicate": predicates,
        "exposure_window": None if exposure_window is None else asdict(exposure_window),
        "raters": raters,
        "critic_vs_raters": None if raters is None else compare_critic(assessments, raters),
        "v_vs_raters": None
        if raters is None
        else {rule: compare_v(assessments, raters, fields[rule]) for rule in predicates},
    }
