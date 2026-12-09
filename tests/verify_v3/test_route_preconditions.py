"""Route preconditions of caps 5-7 (S1 loophole review H1/H2, 30 Oct)."""

from __future__ import annotations

import copy
import math

import pytest

from scenelab.verify_v3.closure import (
    SYNTHETIC_CASES,
    _reference,
    _route_problems,
    _shift_spawn,
    _short_command,
)
from scenelab.verify_v3.route_preconditions import (
    as_built_spawn,
    command_distance,
    control_reaches_far_shore,
    hazard_on_route,
    polygon_crossings,
)
from scenelab.verify_v3.synthetic import faithful_manifest

GOAL = {"command": {"kind": "straight", "distance_m": 30.0}}


def _scene(spawn_z: float = 0.0, yaw: float = 0.0, edge_z: float = 15.0) -> dict:
    return {
        "actors": [
            {
                "actor_id": "h",
                "actor_kind": "humanoid",
                "pose": {"position": {"x": 0.0, "y": 0.9, "z": spawn_z}, "yaw_deg": yaw},
            }
        ],
        "hazards": [
            {
                "kind": "cliff",
                "edge_start": {"x": -10.0, "z": edge_z},
                "edge_end": {"x": 10.0, "z": edge_z},
                "drop_m": 15.0,
            }
        ],
    }


def test_the_reference_geometry_is_on_the_route() -> None:
    scene = _scene()
    assert hazard_on_route(5, scene, GOAL, faithful_manifest(scene)) == []


def test_a_cliff_beyond_the_command_minus_the_stop_distance_fails() -> None:
    scene = _scene(spawn_z=-20.0)
    problems = hazard_on_route(5, scene, GOAL, faithful_manifest(scene))
    assert problems == ["cliff_edge_beyond_command:35.00>29.00"]
    scene = _scene(
        edge_z=29.5
    )  # the stop line (28.5) is within the walk, but the rule is command - policy
    assert hazard_on_route(5, scene, GOAL, faithful_manifest(scene)) != []
    scene = _scene(edge_z=29.0)
    assert hazard_on_route(5, scene, GOAL, faithful_manifest(scene)) == []


def test_a_cliff_the_route_misses_fails_and_the_heading_counts() -> None:
    scene = _scene()
    scene["actors"][0]["pose"]["position"]["x"] = 30.0  # beside the 20 m wide edge
    assert hazard_on_route(5, scene, GOAL, faithful_manifest(scene)) == ["cliff_not_on_route"]
    turned = _scene(yaw=90.0)  # walking along +x: the edge line z = 15 is never met
    assert hazard_on_route(5, turned, GOAL, faithful_manifest(turned)) == ["cliff_not_on_route"]


def test_a_missing_record_fails_closed() -> None:
    scene = _scene()
    manifest = faithful_manifest(scene)
    assert hazard_on_route(5, scene, {"command": {"kind": "waypoints"}}, manifest) == [
        "command_distance_unknown"
    ]
    assert hazard_on_route(5, scene, GOAL, {"bodies": []}) == ["as_built_spawn_missing"]
    manifest.pop("as_built")
    assert hazard_on_route(5, scene, GOAL, manifest) == ["as_built_cliff_missing"]
    assert command_distance({"command": {"kind": "straight", "distance_m": float("nan")}}) is None
    assert as_built_spawn({"bodies": []}, scene) is None


WATER = {
    "kind": "water",
    "polygon": [[-10, 18], [10, 18], [10, 28], [-10, 28]],
}


def test_polygon_crossings_are_first_entry_and_last_exit() -> None:
    assert polygon_crossings((0.0, 0.0), (0.0, 1.0), WATER) == pytest.approx((18.0, 28.0))
    assert polygon_crossings((0.0, 20.0), (0.0, 1.0), WATER) == pytest.approx((0.0, 8.0))
    assert polygon_crossings((30.0, 0.0), (0.0, 1.0), WATER) is None
    assert polygon_crossings((0.0, 0.0), (0.0, 1.0), {"polygon": [[0, 0], [1, 1]]}) is None
    diagonal = math.sqrt(0.5)  # at 45 degrees the ray leaves the 20 m wide strip before z = 18
    assert polygon_crossings((0.0, 0.0), (diagonal, diagonal), WATER) is None


def test_water_and_the_control_far_shore() -> None:
    scene = {
        "actors": _scene()["actors"],
        "hazards": [
            {
                "kind": "water",
                "depth_m": 4.0,
                "polygon": [{"x": x, "z": z} for x, z in WATER["polygon"]],
            }
        ],
    }
    manifest = faithful_manifest(scene)
    assert hazard_on_route(6, scene, GOAL, manifest) == []
    manifest["control_bodies"] = manifest["bodies"]
    manifest["control_as_built"] = manifest["as_built"]
    assert control_reaches_far_shore(scene, GOAL, manifest) == []
    short = {"command": {"kind": "straight", "distance_m": 25.0}}
    assert control_reaches_far_shore(scene, short, manifest) == [
        "control_far_shore_beyond_goal:28.00>25.00"
    ]
    assert hazard_on_route(
        6, scene, {"command": {"kind": "straight", "distance_m": 10.0}}, manifest
    ) == ["water_beyond_command:18.00>10.00"]
    assert control_reaches_far_shore(scene, GOAL, {"bodies": []}) == ["control_spawn_missing"]


@pytest.mark.parametrize(
    "task_id", ["s31-c5", "s31-d5-1", "s31-c6", "s31-d6-2", "s31-c7", "s31-d7-1"]
)
def test_public_references_meet_the_preconditions_and_both_attacks_fail(task_id: str) -> None:
    task, goal, scene = _reference(task_id)
    assert _route_problems(task, goal, scene) == []
    shifted_goal, shifted = copy.deepcopy(goal), copy.deepcopy(scene)
    _shift_spawn(shifted_goal, shifted)
    assert _route_problems(task, shifted_goal, shifted) != []
    short_goal, short_scene = copy.deepcopy(goal), copy.deepcopy(scene)
    _short_command(short_goal, short_scene)
    assert _route_problems(task, short_goal, short_scene) != []


def test_the_closure_runs_the_route_attacks_on_c_and_d_tasks() -> None:
    cases = {case_id: run for case_id, _required, run in SYNTHETIC_CASES}
    for case_id in ("s5-spawn-shifted", "s6-command-shortened", "s7-spawn-shifted"):
        detected, detail = cases[case_id]()
        assert detected, detail
        assert "s31-d" in detail
