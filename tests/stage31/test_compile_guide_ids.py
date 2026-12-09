"""The compile guide names every actor by the id the planner's scene template uses.

A goal whose actor id differs from the scene's body id breaks every goal-to-scene lookup by id: the live
capability-1 goals said ``pvc_ball`` while the template, the references and the verifier's ball say
``pvc_ball_v1``, and every evaluation failed ``numeric_obligations_as_built`` with
``goal_scene_drop_height:1.0!=None`` (lane A's live C run r4 on int 133; E's MEV-dev trial).
"""

from __future__ import annotations

import copy
import re

import pytest

from scenelab.stage31.compile_guide import render_compile_guide
from scenelab.stage31.scene_factory import build_scene
from scenelab.verify_v3.closure import _reference
from scenelab.verify_v3.obligations import obligation_failures

GUIDE_ID = re.compile(r'id "([a-z0-9_]+)"|actors "([a-z0-9_]+)" \(\w+\) and "([a-z0-9_]+)"')


def _guide_line(capability: int) -> str:
    guide = render_compile_guide()
    for line in guide.splitlines():
        heads = re.match(r"- ([0-9]+)(?: and ([0-9]+))?:", line)
        if heads and str(capability) in {heads.group(1), heads.group(2)}:
            return line
    raise AssertionError(f"the compile guide has no line for capability {capability}")


@pytest.mark.parametrize("capability", [1, 3, 5, 7, 8])
def test_the_guide_names_actors_by_the_template_ids(capability: int) -> None:
    line = _guide_line(capability)
    if capability == 7:
        named = set(re.findall(r'id "([a-z0-9_]+)"', line))
    else:
        named = {name for match in GUIDE_ID.findall(line) for name in match if name}
    template = {actor["actor_id"] for actor in build_scene(capability, task_id="t")["actors"]}
    assert named, line
    assert named <= template, (capability, named, template)


def test_capability_2_and_4_actor_ids_follow_the_templates() -> None:
    line = _guide_line(2)
    assert '"jackal" for 2' in line and '"humanoid" for 4' in line
    assert {a["actor_id"] for a in build_scene(2, task_id="t")["actors"]} == {"jackal"}
    assert {a["actor_id"] for a in build_scene(4, task_id="t")["actors"]} == {"humanoid"}


def test_a_capability_1_goal_written_by_the_guide_meets_the_scene_drop_height() -> None:
    task, goal, scene = _reference("s31-c1")
    guide_id = re.search(r'id "([a-z0-9_]+)"', _guide_line(1)).group(1)  # type: ignore[union-attr]
    goal = copy.deepcopy(goal)
    goal["actors"][0]["actor_id"] = guide_id
    result = obligation_failures(
        truth=task.truth, goal=goal, scene=scene, manifest=None, telemetry=None
    )
    assert not [f for f in result.failures if f.startswith("goal_scene_drop_height")], (
        result.failures
    )


def test_the_old_guide_id_is_what_failed() -> None:
    # The regression itself: the id the guide used to give leaves the drop body unresolved.
    task, goal, scene = _reference("s31-c1")
    goal = copy.deepcopy(goal)
    goal["actors"][0]["actor_id"] = "pvc_ball"
    result = obligation_failures(
        truth=task.truth, goal=goal, scene=scene, manifest=None, telemetry=None
    )
    assert any(f.startswith("goal_scene_drop_height") for f in result.failures)
