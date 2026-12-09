"""S3-B22: the 17 Study 2 construction-role prompts exist for every role an orchestrator calls, load
with the shared preamble, and carry no defect or gate constants (03 §4.5, §10)."""

from __future__ import annotations

import re

import pytest

from scenelab.paths import prompts_dir
from scenelab.runs_v2.study2 import FN_ORDER, ORGS, TOP_ROLE, load_study2_prompt, prompt_name

FOLDER = prompts_dir() / "v2" / "study2"


def _roles(org: str) -> list[str]:
    """Every role name the orchestrator can call in an organisation (zone and object owners by
    example: they share one prompt)."""
    if org == "SC":
        return ["all"]
    if org == "Fn":
        return list(FN_ORDER)
    if org == "Hi":
        return ["supervisor", "zone_owner_1", "zone_owner_3", "robot_owner", "lights_owner"]
    if org == "Hi-obj":
        return ["supervisor", "object_owner_1", "object_owner_5"]
    return ["composition", "zone_owner_1", "robot_owner", "lighting_service"]


NAMES = sorted({prompt_name(org, role) for org in ORGS for role in _roles(org)})


def test_every_called_role_has_its_prompt_and_no_prompt_is_orphaned() -> None:
    assert len(NAMES) == 17
    on_disk = {p.stem for p in FOLDER.glob("*.md") if p.name != "README.md"}
    assert on_disk == set(NAMES)
    for org in ORGS:
        assert prompt_name(org, TOP_ROLE[org]) in NAMES


@pytest.mark.parametrize("name", NAMES)
def test_a_study2_prompt_loads_and_carries_no_defect_or_gate_constant(name: str) -> None:
    text, digest = load_study2_prompt(name)
    assert len(digest) == 64 and "SceneSpec" in text
    body = " ".join((FOLDER / f"{name}.md").read_text(encoding="utf-8").split())
    assert not re.search(r"\d", body.replace("SceneSpec v2", "")), "no number at all"
    assert not re.search(r"\bD\d{1,2}[ab]?\b|defect|seeded|hypothes|threshold", body, re.IGNORECASE)
    assert "Reply with operations on your own prefixes only" in body
