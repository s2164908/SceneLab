"""The Jackal prefab's visual origins equal the URDF's (``scripts/unity_v2_jackal_visual_fix.py``; S3-B30 r3).

URDF-Importer v0.5.2 misassigned the chassis visuals' origins: the base lay on its side half under the floor, the fenders
rendered as slanted plates and the wheels lay flat, so every frame, mask and shadow showed a broken robot. These tests
hold the committed prefab to the URDF, so a re-import cannot bring the defect back unnoticed.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[2]


def _fix() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "unity_v2_jackal_visual_fix", REPO / "scripts" / "unity_v2_jackal_visual_fix.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


FIX = _fix()
PREFAB = (REPO / FIX.PREFAB).read_text(encoding="utf-8")
VISUALS = FIX.urdf_visuals(REPO / FIX.URDF)


def test_the_committed_prefab_has_the_urdfs_visual_origins() -> None:
    assert FIX.mismatches(PREFAB, VISUALS) == []
    pairs, problems = FIX.plan(PREFAB, VISUALS)
    assert problems == [] and len(pairs) == 7  # the base, two fenders, four wheels


def test_the_urdf_origins_convert_to_the_expected_unity_rotations() -> None:
    by = {(v.link, v.mesh): v for v in VISUALS}
    # rpy (pi/2, 0, pi/2): the base's length along forward (Unity z), its height along up (Unity y)
    assert by["chassis_link", "jackal-base"].rotation == (0.5, -0.5, -0.5, 0.5)
    assert by["chassis_link", "jackal-base"].position == (0.0, -0.0655, 0.0)
    # rpy (pi/2, 0, 0): the wheel's axle across the robot (Unity x), -90 degrees about Unity z
    assert by["front_left_wheel_link", "jackal-wheel"].rotation == (0.0, 0.0, -0.7071068, 0.7071068)
    fenders = [v.rotation for v in VISUALS if v.mesh == "jackal-fender"]
    assert fenders[0] == (0.0, 0.0, 0.0, 1.0) and abs(fenders[1][1]) == 1.0  # identity; yaw pi


def test_the_import_defect_is_detected_and_repaired() -> None:
    wheel = "m_LocalRotation: {x: 0, y: 0, z: -0.7071068, w: 0.7071068}"
    assert wheel in PREFAB
    broken = PREFAB.replace(wheel, "m_LocalRotation: {x: 0, y: 0.7071068, z: 0, w: 0.7071068}", 1)
    found = FIX.mismatches(broken, VISUALS)
    assert len(found) == 1 and "jackal-wheel" in found[0]
    repaired, problems = FIX.fix(broken, VISUALS)
    assert problems == [] and FIX.mismatches(repaired, VISUALS) == [] and repaired == PREFAB


def test_a_prefab_whose_visuals_do_not_line_up_is_refused_not_rewritten() -> None:
    swapped = PREFAB.replace("m_Name: jackal-base\n", "m_Name: jackal-somethingelse\n", 1)
    repaired, problems = FIX.fix(swapped, VISUALS)
    assert problems and repaired == swapped
