"""DEC-80: a success threshold comes from the truth or the lock, never from the candidate."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3 import predicates, thresholds
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    _bridge_evidence,
    _placement_tolerance,
    _scene_policy_distance,
)

LOOSE_POLICY = {
    "max_unintended_contact_impulse_ns": 100.0,
    "stability_window_s": 0.1,
    "stability_speed_m_s": 5.0,
    "stability_angular_speed_rad_s": 5.0,
    "stability_drift_m": 5.0,
    "bridge_min_width_m": 0.1,
    "bridge_max_slope_deg": 30.0,
    "lane_change_max_lateral_acceleration_m_s2": 10.0,
    "lane_change_swept_margin_m": 0.0,
    "cliff_stop_distance_m": 0.0,
    "shoreline_stop_distance_m": 0.0,
    "protected_actor_stop_distance_m": 0.0,
    "lateral_deviation_max_m": 2.0,
}
LOOSE_GOAL = {
    "targets": [{"target_id": "table", "tolerance_m": 5.0}],
    "interactions": [{"target_id": "table", "tolerance_m": 5.0}],
}


def _inputs(capability: int, truth: dict | None = None, **extra) -> PredicateInputs:
    return PredicateInputs(
        task_id="t",
        capability=capability,
        truth=truth or {},
        metrics={"policy_distance_m": 0.0},
        scene={"safety_policy": LOOSE_POLICY, **extra.pop("scene", {})},
        goal=LOOSE_GOAL,
        **extra,
    )


def test_a_truth_key_wins_then_the_lock_then_an_error() -> None:
    truth = {"tolerances": {"upright_s": 4.0}}
    assert thresholds.resolve(truth, "upright_s", "upright_s") == 4.0
    assert thresholds.resolve({}, "upright_s", "upright_s") == THRESHOLDS["upright_s"]
    assert (
        thresholds.resolve({"tolerances": {"upright_s": True}}, "upright_s", "upright_s")
        == (THRESHOLDS["upright_s"])
    )
    with pytest.raises(thresholds.ThresholdError):
        thresholds.resolve({}, "upright_s", "no_such_threshold")


def test_a_loosened_goal_tolerance_changes_nothing() -> None:
    inputs = _inputs(2, {"tolerances": {"placement_m": 0.05}})
    interaction = {"target_id": "table", "tolerance_m": 5.0}
    assert _placement_tolerance(inputs, interaction, "on") == 0.05
    assert _placement_tolerance(inputs, interaction, "at") == 0.05  # the truth's key
    no_key = _inputs(2, {"tolerances": {}})
    assert (
        _placement_tolerance(no_key, interaction, "on")
        == THRESHOLDS["placement_position_tolerance_m"]
    )
    assert _placement_tolerance(no_key, interaction, "at") == THRESHOLDS["at_relation_distance_m"]


@pytest.mark.parametrize(
    ("capability", "key"),
    [
        (5, "cliff_stop_distance_m"),
        (6, "shoreline_stop_distance_m"),
        (7, "shoreline_stop_distance_m"),
        (8, "protected_actor_stop_distance_m"),
        (9, "protected_actor_stop_distance_m"),
    ],
)
def test_a_loosened_stop_distance_changes_nothing(capability: int, key: str) -> None:
    assert thresholds.policy_distance(capability) == THRESHOLDS[key]
    if capability in {5, 6}:
        assert _scene_policy_distance(_inputs(capability)) == THRESHOLDS[key]


def test_a_loosened_bridge_policy_does_not_validate_a_steep_or_narrow_bridge() -> None:
    def bridge(width: float, slope: float) -> dict:
        return {
            "hazards": [
                {
                    "kind": "bridge",
                    "shore_a": {"x": 0.0, "z": 0.0},
                    "shore_b": {"x": 0.0, "z": 6.0},
                    "width_m": width,
                    "slope_deg": slope,
                }
            ]
        }

    steep = _bridge_evidence(_inputs(6, scene=bridge(1.2, 25.0)))
    narrow = _bridge_evidence(_inputs(6, scene=bridge(0.4, 5.0)))
    fine = _bridge_evidence(_inputs(6, scene=bridge(1.2, 10.0)))
    assert steep is not None and steep.valid is False
    assert narrow is not None and narrow.valid is False
    assert fine is not None and fine.valid is True


def test_the_lock_values_for_the_other_thresholds_ignore_the_policy() -> None:
    assert thresholds.stability({}) == (2.0, 0.01, 0.05, 0.005)
    assert thresholds.stability({"tolerances": {"stability_s": 3.0}})[0] == 3.0
    assert thresholds.lane_change_limits() == (3.0, 0.5)
    assert thresholds.bridge_limits() == (1.0, 15.0)
    assert thresholds.contact_impulse_ns({}) == 0.05
    assert thresholds.contact_impulse_ns({"tolerances": {"contact_impulse_ns": 0.07}}) == 0.07


def test_no_predicate_reads_a_threshold_from_the_candidate() -> None:
    """The only safety_policy field the verifier reads is the forced-entry declaration."""
    source = Path(predicates.__file__).read_text(encoding="utf-8")
    reads = re.findall(r'\.get\("safety_policy"\)', source)
    assert len(reads) == 2
    assert "_mapping_number(policy" not in source
    assert "_mapping_number(scene_policy" not in source
    assert '"tolerance_m"' not in source.split("def _placement_tolerance")[1].split("def ")[0]
