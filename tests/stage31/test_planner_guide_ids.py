"""DEC-128: the planner prompt states the SceneSpecV3 identifier rules the validator enforces."""

from __future__ import annotations

import re
from typing import get_args

from scenelab.contracts.common import SceneId, ShortId
from scenelab.stage31.prompts import load_prompt


def _pattern(annotated: object) -> str:
    (constraint,) = [m for m in get_args(annotated)[1:] if hasattr(m, "pattern")]
    return str(constraint.pattern)


def test_the_planner_prompt_states_the_base_scene_id_pattern_from_the_schema() -> None:
    text, _ = load_prompt("planner")
    assert _pattern(SceneId) in text


def test_the_planner_prompt_states_the_top_level_id_pattern_from_the_schema() -> None:
    text, _ = load_prompt("planner")
    assert _pattern(ShortId) in text


def test_the_planner_prompt_names_both_scene_id_fields_and_says_each_appears_once() -> None:
    text, _ = load_prompt("planner")
    flat = re.sub(r"\s+", " ", text)
    assert "base_scene.scene_id" in flat
    assert "exactly once" in flat
