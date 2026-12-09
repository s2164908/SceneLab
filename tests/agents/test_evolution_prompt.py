"""DEC-9: the evolution prompt names the fixture pointers but not the seeded defects' targets."""

from __future__ import annotations

import re

import pytest

from scenelab.agents.evolution import EVOLUTION_TEMPLATE
from scenelab.agents.prompts import load_prompt_template

TEXT = load_prompt_template(EVOLUTION_TEMPLATE).text


@pytest.mark.parametrize(
    "target",
    [
        r"=\s*20\.0",  # the centreline end
        r"=\s*21\.0",  # the route end
        r"\b800\b",  # the entry proxy intensity
        r"0\.4\s*m",  # the framing camera's height
        r"\b185\b",  # its yaw
        r"about 8\b",  # its pitch
        r"\b20 m\b",
    ],
)
def test_no_hidden_target_value_is_in_the_prompt(target):  # type: ignore[no-untyped-def]
    assert re.search(target, TEXT) is None


def test_the_pointer_names_and_the_pitch_sign_convention_stay():  # type: ignore[no-untyped-def]
    for pointer in (
        "/pipe/centreline/1/z",
        "/robot/waypoints/1/z",
        "/lighting/entry_proxy_intensity",
        "/lighting/entry_proxy_enabled",
        "/cameras/<index>/pose/x|y|z|yaw_deg|pitch_deg|roll_deg",
    ):
        assert pointer in TEXT
    assert "negative pitch points it up" in TEXT
    assert "input.hard_constraints" in TEXT
