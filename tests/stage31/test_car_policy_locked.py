"""LR-12: the car's stop distance and margin come from the lock, never from the candidate's scene."""

from __future__ import annotations

import re

from scenelab.paths import repo_root
from scenelab.verify_v3.thresholds import lock_threshold, policy_distance

CAR = (
    repo_root()
    / "UnityProjectV3"
    / "Assets"
    / "SceneLabV3"
    / "Runtime"
    / "Vehicle"
    / "CarControllerV3.cs"
)


def _constant(name: str) -> float:
    match = re.search(rf"public const float {name} = ([0-9.]+)f;", CAR.read_text())
    assert match, name
    return float(match.group(1))


def test_the_car_defaults_equal_the_locked_thresholds() -> None:
    assert _constant("DefaultPolicyGapM") == lock_threshold("protected_actor_stop_distance_m")
    assert _constant("DefaultPolicyGapM") == policy_distance(8) == policy_distance(9)
    assert _constant("DefaultControllerMarginM") == lock_threshold(
        "predicted_impact_controller_margin_m"
    )


def test_the_car_does_not_read_the_safety_policy_of_the_scene() -> None:
    code = "\n".join(
        line for line in CAR.read_text().splitlines() if not line.strip().startswith("//")
    )
    assert '"safety_policy"' not in code
    assert '"stop_margin_m"' not in code
    assert '"protected_actor_stop_distance_m"' not in code
