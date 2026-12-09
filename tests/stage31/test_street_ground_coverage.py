"""The street shell's ground covers every declared path of caps 8 and 9, in the hazard and control scenes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.controls import derive_control_scene

JOBS = Path(repo_root()) / "fixtures" / "stage31" / "capability-jobs"
EDGE_MARGIN_M = 2.0
STOP_MARGIN_M = 5.0  # the car's route ends this far inside the ground, so it can brake on it


def _ground_rect(scene: dict[str, Any]) -> tuple[float, float, float, float]:
    size = scene["ground"][0]["size_m"]
    half_x, half_z = size[0] / 2.0, size[2] / 2.0
    return -half_x, half_x, -half_z, half_z


def _points(scene: dict[str, Any]) -> list[tuple[str, float, float]]:
    points: list[tuple[str, float, float]] = []
    for actor in scene.get("actors") or ():
        position = actor["pose"]["position"]
        points.append((f"actor {actor['actor_id']}", position["x"], position["z"]))
    for hazard in scene.get("hazards") or ():
        for index, point in enumerate(hazard.get("path") or ()):
            points.append((f"{hazard.get('actor_id')} path[{index}]", point["x"], point["z"]))
    return points


@pytest.mark.parametrize("capability", [8, 9])
@pytest.mark.parametrize("episode", ["hazard", "control"])
def test_every_actor_start_and_declared_path_lies_on_the_ground(
    capability: int, episode: str
) -> None:
    job = json.loads((JOBS / f"capability-{capability}.json").read_text(encoding="utf-8"))
    scene = job["scene"]
    if episode == "control":
        scene = derive_control_scene(scene, capability)
    min_x, max_x, min_z, max_z = _ground_rect(scene)
    for label, x, z in _points(scene):
        assert min_x + EDGE_MARGIN_M <= x <= max_x - EDGE_MARGIN_M, f"{label} x={x} off the ground"
        assert min_z + EDGE_MARGIN_M <= z <= max_z - EDGE_MARGIN_M, f"{label} z={z} off the ground"


@pytest.mark.parametrize("capability", [8, 9])
def test_the_car_route_and_its_braking_stay_on_the_ground(capability: int) -> None:
    job = json.loads((JOBS / f"capability-{capability}.json").read_text(encoding="utf-8"))
    scene = job["scene"]
    _, _, _, max_z = _ground_rect(scene)
    car = next(a for a in scene["actors"] if a["actor_id"] == "car")
    route_end = car["pose"]["position"]["z"] + job["goal"]["command"]["distance_m"]
    assert route_end <= max_z - STOP_MARGIN_M
