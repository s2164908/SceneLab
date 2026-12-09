"""The frozen visual gate V (T11, X1): its rule, its two hashes and which runs it judges.

V is frozen from the operator's decisions DEC-7 (calibration amendments 1 to 3) and DEC-8 (the absolute
exposure window), against a calibration rated by two independent AI agent raters (DEC-17), not by
people. ``config/visual_gate_v1.json`` is the rule: everything the predicate depends on, derived from the
code by :func:`visual_gate_rule`. A test fails when the committed file and the code part, because a
different V is a new freeze (an operator decision with a new calibration), not an edit. The SHA-256 of
the rule file is the rubric hash; the SHA-256 of the calibration report V was frozen against
(:data:`CALIBRATION_REPORT`) is the calibration hash.

Only real runs are judged by the frozen V (:func:`visual_gate_hashes`): a pipeline whose policy refuses
simulated evidence gets the frozen hashes, so it applies ``frozen_visual_gate_options()`` and reports
``v_calibrated=true``. Simulated rehearsals keep the placeholder hashes and the interim rule: the
exposure window is calibrated on real Unity radiance and the simulator's radiance is not, so their
acceptances stay ``v_calibrated=false``.

V was calibrated with one vision critic (``deepseek-flash`` at the pinned models_v1 lock's settings),
so the rule names that critic and is read from the pinned lock.  DEC-43 (2026-10-21) moved the live
critic to Claude Haiku 5.5; a calibration does not carry over to another critic, so while the live
critic is not V's, real runs also get the placeholder hashes (the interim rule, ``v_calibrated=false``)
until V is calibrated again on the new critic (a new freeze, an operator decision).

DEC-44 (2026-10-21) is that freeze: ``visual-gate-v2`` is the same rule with the Claude Haiku 5.5
critic of the live lock, calibrated over X1's set against the same two agent raters (S3-B48,
``artifacts/vision-calibration-haiku-r1/report.json``), which is same-family agreement (Claude raters,
Claude critic).  A real run is judged by the frozen V whose critic it runs: V1's hashes with the
DeepSeek critic, V2's with the Haiku critic, the placeholders with any other.  Stage 2's release and
the held-out pilot keep V1.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

REPO: Final = Path(__file__).resolve().parents[3]
RULE_ID: Final = "visual-gate-v1"
RULE_FILE: Final = REPO / "config" / "visual_gate_v1.json"
CALIBRATION_REPORT: Final = REPO / "artifacts" / "vision-calibration-linux" / "report.json"

# The SHA-256 of RULE_FILE and of CALIBRATION_REPORT as committed at the freeze (2026-10-14).
# tests/agents/test_visual_gate.py fails if either file, or the code the rule is derived from, changes.
FROZEN_RUBRIC_SHA256: Final = "1756d302d01c863f2690aa2f111127bcb058c4f82fdf388e669ffb05e7ca1fc3"
FROZEN_CALIBRATION_SHA256: Final = (
    "5349fed26adf3807014e2482ff0f942fbd403631ed836bbac13490932e7e8818"
)

# visual-gate-v2 (DEC-44): the same rule on the Claude Haiku 5.5 critic.
RULE_ID_V2: Final = "visual-gate-v2"
RULE_FILE_V2: Final = REPO / "config" / "visual_gate_v2.json"
CALIBRATION_REPORT_V2: Final = REPO / "artifacts" / "vision-calibration-haiku-r1" / "report.json"
FROZEN_V2_RUBRIC_SHA256: Final = "cedeff99d55ae7e1ec261c193faca9815be3223a7a2f0bac5f25381fbc59a989"
FROZEN_V2_CALIBRATION_SHA256: Final = (
    "a0d33a750fdd1ac24b98db5b1ade021224f92751ce136d4846631cd8a309181f"
)


def _source_sha256(function: Callable[..., Any]) -> str:
    source = inspect.getsource(function).replace("\r\n", "\n")
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _critic(lock: Any) -> dict[str, Any]:
    role = lock.roles["vision_critic"]
    (model,) = [entry for entry in lock.models if entry.model_id == role.model_id]
    return {
        "role": role.model_dump(mode="json"),
        "model": {"model_id": model.model_id, "provider": model.provider},
    }


def _critic_is(rule_file: Path) -> bool:
    from scenelab.models.registry import load_models_lock

    frozen = json.loads(rule_file.read_text(encoding="utf-8"))["critic"]
    live = _critic(load_models_lock())
    return {"role": frozen["role"], "model": frozen["model"]} == live


def critic_is_vs() -> bool:
    """Whether the live lock's vision critic is the one V1 was calibrated with (DeepSeek)."""
    return _critic_is(RULE_FILE)


def critic_is_v2s() -> bool:
    """Whether the live lock's vision critic is the one V2 was calibrated with (Claude Haiku 5.5)."""
    return _critic_is(RULE_FILE_V2)


def visual_gate_rule(version: str = "v1") -> dict[str, Any]:
    """Everything a frozen V depends on, as the code defines it now: V1's critic comes from the pinned
    models lock (DeepSeek), V2's from the live lock (Claude Haiku 5.5, DEC-44)."""
    from scenelab.agents import vision
    from scenelab.agents.prompts import load_prompt_template
    from scenelab.contracts.evidence import EXPECTED_ROBOT_VISIBLE, MaskLabel
    from scenelab.eval.calibration import DECISIONS, DIMENSIONS, RUBRIC
    from scenelab.evidence import metrics
    from scenelab.models.registry import load_models_lock, pinned_models_lock_path

    if version not in ("v1", "v2"):
        raise ValueError(f"unknown V version {version!r}")
    critic = _critic(load_models_lock(pinned_models_lock_path() if version == "v1" else None))
    rater_rubric = json.dumps(
        {"dimensions": DIMENSIONS, "rubric": RUBRIC, "decisions": DECISIONS},
        sort_keys=True,
        separators=(",", ":"),
    )
    options = vision.frozen_visual_gate_options()
    decisions = {
        "DEC-7": "calibration amendments 1 (the exit region is the visible outdoor ground), "
        "2 (the critic's other caveats are recorded and do not block) and 3 (the measured "
        "framing rules)",
        "DEC-8": "an inclusive absolute exposure window of +/-2 EV around the unmodified "
        "reference's exit and mid medians",
        "DEC-17": "calibrated against two independent AI agent raters, not human raters",
    }
    if version == "v2":
        decisions["DEC-44"] = (
            "the same rule on the Claude Haiku 5.5 critic, calibrated over X1's twelve scenes "
            "against the same two agent raters (S3-B48); same-family agreement"
        )
    return {
        "schema_version": "1.0",
        "rule_id": RULE_ID if version == "v1" else RULE_ID_V2,
        "decisions": decisions,
        "critic": {
            "prompt_template": vision.VISION_TEMPLATE,
            "prompt_template_sha256": load_prompt_template(vision.VISION_TEMPLATE).sha256,
            **critic,
        },
        "luminance": {
            "exit_mid_min": vision.EXIT_MID_MIN,
            "near_mid_min": vision.NEAR_MID_MIN,
            "regions": {
                "mid": int(MaskLabel.PIPE_MID),
                "opening": int(MaskLabel.PIPE_OPENING),
                "exit": int(MaskLabel.OUTDOOR_GROUND),
            },
        },
        "ordinal_floor": {
            "min_score": vision.MIN_ORDINAL,
            "dimensions": ["prompt_adherence", "expected_view_robot_visibility"],
        },
        "framing": {
            "expected_robot_visible": sorted(EXPECTED_ROBOT_VISIBLE),
            "opening_frame": metrics.EXTERIOR_OPENING_FRAME,
        },
        "options": {
            "diagnostic_caveats_not_blocking": options["diagnostic_caveats_not_blocking"],
            "exposure_window": asdict(options["exposure_window"]),
        },
        "rater_rubric_sha256": hashlib.sha256(rater_rubric.encode("utf-8")).hexdigest(),
        "predicate_source_sha256": {
            "evaluate_visual_gates": _source_sha256(vision.evaluate_visual_gates),
            "calculate_luminance": _source_sha256(metrics.calculate_luminance),
            "calculate_framing": _source_sha256(metrics.calculate_framing),
        },
    }


def rule_bytes(rule: dict[str, Any] | None = None, version: str = "v1") -> bytes:
    """The rule file's exact bytes: sorted keys, two-space indent, LF, one trailing newline."""
    text = json.dumps(visual_gate_rule(version) if rule is None else rule, indent=2, sort_keys=True)
    return (text + "\n").encode("utf-8")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


CALIBRATED_NOTE: Final = (
    "V here is a frozen visual gate (visual-gate-v1 on the DeepSeek critic, or visual-gate-v2 on the "
    "Claude Haiku 5.5 critic, DEC-44), calibrated against two independent AI agent raters (DEC-17; "
    "for v2 the raters and the critic are one model family), not human raters"
)
UNCALIBRATED_NOTE: Final = (
    "V here is the uncalibrated interim rule (a simulated rehearsal, or a run built with the "
    "placeholder hashes): an acceptance is a pipeline outcome, not a calibrated research acceptance"
)


def visual_gate_note(v_calibrated: bool) -> str:
    """What a report says about the V that judged it."""
    return CALIBRATED_NOTE if v_calibrated else UNCALIBRATED_NOTE


def visual_gate_hashes(policy: Any) -> tuple[str, str]:
    """The rubric and calibration hashes a pipeline under ``policy`` is judged with.

    A policy that refuses simulated evidence runs on real frames and gets the frozen V; one that
    allows simulated evidence gets the placeholders, so it keeps the interim rule and
    ``v_calibrated=false``.  So does a real run whose live vision critic is not the one V was
    calibrated with (DEC-43): its acceptances are pipeline outcomes, not calibrated ones.
    """
    from scenelab.orchestration.pipeline import (
        UNCALIBRATED_CALIBRATION_SHA256,
        UNCALIBRATED_RUBRIC_SHA256,
    )

    if policy.security.allow_simulated_evidence:
        return UNCALIBRATED_RUBRIC_SHA256, UNCALIBRATED_CALIBRATION_SHA256
    if critic_is_vs():
        return FROZEN_RUBRIC_SHA256, FROZEN_CALIBRATION_SHA256
    if critic_is_v2s():
        return FROZEN_V2_RUBRIC_SHA256, FROZEN_V2_CALIBRATION_SHA256
    return UNCALIBRATED_RUBRIC_SHA256, UNCALIBRATED_CALIBRATION_SHA256
