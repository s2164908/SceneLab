"""The grasp gate's two lengths live in the lock and in Unity; they must be the same numbers."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS

SOURCE = (
    Path(__file__).resolve().parents[2]
    / "UnityProjectV3/Assets/SceneLabV3/Runtime/Grasp/ContactGatedGraspV3.cs"
)


def _constant(name: str) -> float:
    match = re.search(rf"public const float {name}\s*=\s*([0-9.]+)f;", SOURCE.read_text())
    assert match, f"{name} not found in ContactGatedGraspV3.cs"
    return float(match.group(1))


@pytest.mark.parametrize(
    ("unity", "lock_key"),
    [
        ("PadContactSeparationM", "grasp_contact_max_separation_m"),
        ("ArmClearanceM", "grasp_arm_clearance_m"),
    ],
)
def test_the_unity_constant_equals_the_lock_entry(unity: str, lock_key: str) -> None:
    assert _constant(unity) == pytest.approx(THRESHOLDS[lock_key], abs=1e-12)


def test_the_real_contact_gate_is_tighter_than_the_speculative_offset() -> None:
    # PhysX reports contacts out to the contactOffset (default 0.01 m); the gate must sit well inside it.
    assert 0.0 < THRESHOLDS["grasp_contact_max_separation_m"] <= 0.002
    assert THRESHOLDS["grasp_arm_clearance_m"] >= 0.010
