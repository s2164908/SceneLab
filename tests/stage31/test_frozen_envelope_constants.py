"""The Unity constants the safety stream logs equal the frozen envelope (config/stage31_vehicle_envelope.json)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from scenelab.paths import repo_root

ROOT = Path(repo_root())
CONFIG = ROOT / "config" / "stage31_vehicle_envelope.json"
CAR = ROOT / "UnityProjectV3/Assets/SceneLabV3/Runtime/Vehicle/CarControllerV3.cs"
HUMANOID = ROOT / "UnityProjectV3/Assets/SceneLabV3/Runtime/Humanoid/PhysHumanoidV3.cs"
JACKAL = ROOT / "UnityProjectV3/Assets/SceneLabV3/Runtime/Arm/JackalDriveV3.cs"
BUILDER = ROOT / "UnityProjectV3/Assets/SceneLabV3/Editor/Build/SceneBuilderV3.cs"


def _constant(source: str, name: str) -> float:
    match = re.search(rf"const float {name}\s*=\s*([0-9.]+)f", source)
    assert match is not None, f"{name} not found"
    return float(match.group(1))


def test_the_car_constants_the_safety_stream_logs_are_the_frozen_car_envelope() -> None:
    envelope = json.loads(CONFIG.read_text(encoding="utf-8"))
    source = CAR.read_text(encoding="utf-8")
    assert _constant(source, "FrozenLatencyS") == envelope["t_lat_s"]
    assert _constant(source, "FrozenDecelMps2") == envelope["a_cal_m_s2"]


def test_the_humanoid_constants_the_stop_policy_plans_with_are_the_frozen_humanoid_envelope() -> (
    None
):
    """DecisionLatencyS and BrakeDecelMps2 (the stop policy of caps 5 and 6) equal actors.humanoid_phys_v1."""
    envelope = json.loads(CONFIG.read_text(encoding="utf-8"))["actors"]["humanoid_phys_v1"]
    source = HUMANOID.read_text(encoding="utf-8")
    assert _constant(source, "DecisionLatencyS") == envelope["t_lat_s"]
    assert _constant(source, "BrakeDecelMps2") == envelope["a_cal_m_s2"]


def test_the_jackal_constants_the_safety_stream_logs_are_the_frozen_jackal_envelope() -> None:
    """S-JACKAL: JackalDriveV3's frozen constants equal actors.jackal_arm_v1, and the builder hands them to the Jackal's
    safety step controller (the verifier checks every logged row against the frozen entry)."""
    envelope = json.loads(CONFIG.read_text(encoding="utf-8"))["actors"]["jackal_arm_v1"]
    assert envelope["pending"] is False
    source = JACKAL.read_text(encoding="utf-8")
    assert _constant(source, "FrozenLatencyS") == envelope["t_lat_s"]
    assert _constant(source, "FrozenDecelMps2") == envelope["a_cal_m_s2"]
    builder = BUILDER.read_text(encoding="utf-8")
    assert "stepController.latencyS = JackalDriveV3.FrozenLatencyS;" in builder
    assert "stepController.calibratedDecelMps2 = JackalDriveV3.FrozenDecelMps2;" in builder
    assert "jackal_arm_v1 pending" not in builder
