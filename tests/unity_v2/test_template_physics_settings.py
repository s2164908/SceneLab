"""DEC-47: the v2 template keeps improved patch friction on (``UnityProjectV2/ProjectSettings/DynamicsManager.asset``).

On the worker the EditMode test ``PhysicsMaterialTests.Template_RunsImprovedPatchFriction_DEC47`` asserts the setting as Unity loaded it, in every
job's EditMode pass. This reads the asset in CI, where Unity does not run, so a revert fails before it reaches a job. Under plain patch friction a
Jackal wheel's four-point contact carried about 2.1 to 2.9 times its friction coefficient (``artifacts/jackal-traction-r1/``).
"""

from __future__ import annotations

import re
from pathlib import Path

ASSET = (
    Path(__file__).resolve().parents[2]
    / "UnityProjectV2"
    / "ProjectSettings"
    / "DynamicsManager.asset"
)


def _setting(name: str) -> str | None:
    match = re.search(rf"^\s*{name}:\s*(\S+)\s*$", ASSET.read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else None


def test_improved_patch_friction_is_on() -> None:
    assert _setting("m_ImprovedPatchFriction") == "1"


def test_the_friction_type_and_the_solver_are_unchanged() -> None:
    # improved patch friction acts only with the patch friction type (0); DEC-47 changes nothing else
    assert _setting("m_FrictionType") == "0"
    assert _setting("m_SolverType") == "0"
