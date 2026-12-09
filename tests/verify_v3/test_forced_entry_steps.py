from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path

from scenelab.verify_v3.predicates import verify_predicates
from scenelab.verify_v3.step_safety import ActorEnvelope
from scenelab.verify_v3.synthetic import forced_entry_inputs

JACKAL = {"jackal_arm_v1": ActorEnvelope(t_lat_s=0.026, a_cal_m_s2=1.926, speed_max_m_s=1.196)}
STEP_PREDICATES = {
    "inside_calibrated_domain",
    "step_decisions_present",
    "controller_uses_frozen_envelope",
    "step_clearance_nonnegative",
    "policy_line_never_crossed",
    "step_rows_match_telemetry",
}


def test_a_declared_forced_entry_run_is_not_judged_by_the_stopping_rule() -> None:
    # The plan allows the forced entry: the Jackal drives straight into the lake by design, so the
    # shoreline stopping clearance (its rows are all marked forced_entry_control) does not apply.
    with tempfile.TemporaryDirectory(prefix="s31-forced-steps-") as workspace:
        inputs = forced_entry_inputs(Path(workspace), final_centre_y=0.1765)
        # In a plan that allows the forced entry the hazard episode is itself the forced entry:
        # the controller writes its decisions with the override flag set.
        decision = {
            "type": "safety_decision",
            "t": 5.0,
            "hazard": "water",
            "gap_m": 12.0,
            "policy_m": 1.0,
            "speed_m_s": 1.2,
            "latency_s": 0.026,
            "calibrated_decel_m_s2": 1.926,
            "forced_entry_control": True,
        }
        truth = {
            **inputs.truth,
            "required_elements": [
                {"pointer": "/safety_policy/forced_entry_allowed", "value": True, "absent": False}
            ],
        }
        inputs = replace(
            inputs,
            episode="hazard",
            truth=truth,
            safety_events=[decision],
            actor_envelopes=JACKAL,
            counted=True,
        )
        result = verify_predicates(inputs)
    assert not STEP_PREDICATES & result.predicates.keys()
    assert result.predicates["forced_entry_declared"] is True
    assert result.outcome_code == "REACHED_GOAL"
    assert result.safety_violation is None
