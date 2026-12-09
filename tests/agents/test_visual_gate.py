"""The frozen visual gate V (T11, X1): the committed rule, its hashes and which runs it judges."""

from __future__ import annotations

import json

import pytest

from scenelab.agents import vision, visual_gate
from scenelab.eval.pipeline_support import build_pipeline, simulation_policy
from scenelab.orchestration.pipeline import (
    UNCALIBRATED_CALIBRATION_SHA256,
    UNCALIBRATED_RUBRIC_SHA256,
)
from scenelab.policy import load_policy

_REFREEZE = (
    "the frozen V changed: a different V is a new freeze (an operator decision with a new "
    "calibration and rule version), not an edit of config/visual_gate_v1.json"
)


def test_the_committed_rule_is_the_rule_the_code_defines():
    assert visual_gate.RULE_FILE.read_bytes() == visual_gate.rule_bytes(), _REFREEZE


def test_the_frozen_hashes_are_the_committed_files():
    assert visual_gate.file_sha256(visual_gate.RULE_FILE) == visual_gate.FROZEN_RUBRIC_SHA256
    assert (
        visual_gate.file_sha256(visual_gate.CALIBRATION_REPORT)
        == visual_gate.FROZEN_CALIBRATION_SHA256
    )
    for value in (visual_gate.FROZEN_RUBRIC_SHA256, visual_gate.FROZEN_CALIBRATION_SHA256):
        assert value not in {UNCALIBRATED_RUBRIC_SHA256, UNCALIBRATED_CALIBRATION_SHA256}


def test_v2_is_the_same_rule_on_the_haiku_critic_and_its_files_are_pinned():
    """DEC-44: visual-gate-v2 differs from V1 only in its critic, its id and the decision that froze it."""
    assert visual_gate.RULE_FILE_V2.read_bytes() == visual_gate.rule_bytes(version="v2"), _REFREEZE
    assert visual_gate.file_sha256(visual_gate.RULE_FILE_V2) == visual_gate.FROZEN_V2_RUBRIC_SHA256
    assert (
        visual_gate.file_sha256(visual_gate.CALIBRATION_REPORT_V2)
        == visual_gate.FROZEN_V2_CALIBRATION_SHA256
    )
    v1 = json.loads(visual_gate.RULE_FILE.read_text(encoding="utf-8"))
    v2 = json.loads(visual_gate.RULE_FILE_V2.read_text(encoding="utf-8"))
    assert v2["critic"]["model"] == {"model_id": "claude-haiku-5-5", "provider": "anthropic"}
    assert v2["rule_id"] == "visual-gate-v2" and "DEC-44" in v2["decisions"]
    for key in ("luminance", "ordinal_floor", "framing", "options", "predicate_source_sha256"):
        assert v1[key] == v2[key], key
    report = json.loads(visual_gate.CALIBRATION_REPORT_V2.read_text(encoding="utf-8"))
    assert report["critic"]["model_ids"] == ["claude-haiku-5-5"] and report["simulated"] is False
    assert report["raters"]["kind"] == "agent"


def test_v_was_frozen_against_an_agent_rated_live_calibration():
    """DEC-17: the calibration the hash pins was rated by two AI agents, and says so."""
    report = json.loads(visual_gate.CALIBRATION_REPORT.read_text(encoding="utf-8"))
    assert report["simulated"] is False
    assert report["raters"]["kind"] == "agent"
    assert len(report["raters"]["raters"]) == 2
    assert len(report["critic"]["scenes"]) == 12
    assert not any(scene["error"] for scene in report["critic"]["scenes"])
    window = vision.FROZEN_EXPOSURE_WINDOW
    assert report["exposure_window"] == {
        "exit_min": window.exit_min,
        "exit_max": window.exit_max,
        "mid_min": window.mid_min,
        "mid_max": window.mid_max,
    }
    rule = json.loads(visual_gate.RULE_FILE.read_text(encoding="utf-8"))
    assert report["critic"]["prompt_template_sha256"] == rule["critic"]["prompt_template_sha256"]


@pytest.mark.parametrize(
    "change",
    [
        ("EXIT_MID_MIN", 3.5),
        ("MIN_ORDINAL", 2),
        (
            "FROZEN_EXPOSURE_WINDOW",
            vision.AbsoluteExposureWindow(
                exit_min=0.03, exit_max=0.965, mid_min=0.00059, mid_max=0.0094
            ),
        ),
    ],
    ids=["ratio", "ordinal-floor", "exposure-window"],
)
def test_changing_what_v_depends_on_changes_the_rule(monkeypatch, change):
    """Each frozen input is in the rule, so changing it fails the committed-rule test above."""
    name, value = change
    before = visual_gate.rule_bytes()
    monkeypatch.setattr(vision, name, value)
    assert visual_gate.rule_bytes() != before


def test_changing_the_predicate_code_changes_the_rule(monkeypatch):
    before = visual_gate.rule_bytes()
    monkeypatch.setattr(visual_gate, "_source_sha256", lambda function: "1" * 64)
    assert visual_gate.rule_bytes() != before


def test_real_runs_get_the_frozen_v_and_simulated_rehearsals_the_interim_rule(
    db_engine, monkeypatch
):
    """A policy that refuses simulated evidence is a real run: with V's own critic, frozen hashes,
    frozen options and ``v_calibrated``; a simulation policy keeps the placeholders and the interim
    rule."""
    monkeypatch.setattr(visual_gate, "critic_is_vs", lambda: True)
    production = load_policy()
    assert not production.security.allow_simulated_evidence
    assert visual_gate.visual_gate_hashes(production) == (
        visual_gate.FROZEN_RUBRIC_SHA256,
        visual_gate.FROZEN_CALIBRATION_SHA256,
    )
    real = build_pipeline(db_engine, None, policy=production)
    assert real.visual_calibrated
    assert real.visual_gate_options() == vision.frozen_visual_gate_options()

    rehearsal = build_pipeline(db_engine, None, policy=simulation_policy())
    assert visual_gate.visual_gate_hashes(simulation_policy()) == (
        UNCALIBRATED_RUBRIC_SHA256,
        UNCALIBRATED_CALIBRATION_SHA256,
    )
    assert not rehearsal.visual_calibrated
    assert rehearsal.visual_gate_options() == {}


def test_a_real_run_is_judged_by_the_v_of_its_critic(db_engine, monkeypatch):
    """DEC-43 and DEC-44: the live Haiku critic gets V2 and is calibrated; the pinned DeepSeek critic
    gets V1; any other critic gets the placeholders and its acceptances are not calibrated ones."""
    from scenelab.models import registry

    production = load_policy()
    assert visual_gate.critic_is_v2s() and not visual_gate.critic_is_vs()
    assert visual_gate.visual_gate_hashes(production) == (
        visual_gate.FROZEN_V2_RUBRIC_SHA256,
        visual_gate.FROZEN_V2_CALIBRATION_SHA256,
    )
    real = build_pipeline(db_engine, None, policy=production)
    assert (
        real.visual_calibrated and real.visual_gate_options() == vision.frozen_visual_gate_options()
    )
    # With the pinned lock live again the critic is V1's, so the comparison itself is what decides.
    monkeypatch.setattr(registry, "models_lock_path", registry.pinned_models_lock_path)
    assert visual_gate.critic_is_vs() and not visual_gate.critic_is_v2s()
    assert visual_gate.visual_gate_hashes(production)[0] == visual_gate.FROZEN_RUBRIC_SHA256
    # A critic neither V was calibrated with: placeholders, not calibrated.
    monkeypatch.setattr(visual_gate, "critic_is_vs", lambda: False)
    monkeypatch.setattr(visual_gate, "critic_is_v2s", lambda: False)
    assert visual_gate.visual_gate_hashes(production) == (
        UNCALIBRATED_RUBRIC_SHA256,
        UNCALIBRATED_CALIBRATION_SHA256,
    )
    assert not build_pipeline(db_engine, None, policy=production).visual_calibrated


def test_a_caller_can_still_pass_its_own_hashes(db_engine):
    pipeline = build_pipeline(
        db_engine,
        None,
        policy=load_policy(),
        rubric_sha256=UNCALIBRATED_RUBRIC_SHA256,
        calibration_sha256=UNCALIBRATED_CALIBRATION_SHA256,
    )
    assert not pipeline.visual_calibrated
