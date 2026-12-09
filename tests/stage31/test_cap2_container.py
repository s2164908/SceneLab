"""Capability 2's `inside` relation has a real interior: an open bin on the counter (DEC-83)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.scene_factory import (
    CONTAINER_INNER_M,
    COUNTER_TOP_Y,
    build_scene,
    container_bodies,
)
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.predicates import verify_predicates
from scenelab.verify_v3.synthetic import manipulation_inputs

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks" / "stage31"
PUBLIC_SETS = ("C", "D", "D-fail", "MEV-dev", "MEV")


def _cap2_tasks():
    for name in PUBLIC_SETS:
        for spec in load_task_set(BENCHMARKS / f"{name}.json", validate_truth=True).tasks:
            if spec.capability == 2:
                yield name, spec


TASKS = list(_cap2_tasks())
IDS = [f"{n}/{s.task_id}" for n, s in TASKS]


def _body(scene: dict, body_id: str) -> dict:
    return next(row for row in scene["bodies"] if row["body_id"] == body_id)


def test_the_default_capability_2_scene_has_no_container() -> None:
    scene = build_scene(2, task_id="s31-c2")
    assert not any(str(row["body_id"]).startswith("container") for row in scene["bodies"])


def test_the_bin_stands_on_the_counter_with_walls_around_its_interior() -> None:
    scene = build_scene(2, task_id="s31-d2-1", container=True)
    plate = _body(scene, "container")
    assert plate["colliders"][0]["size_m"][0] == pytest.approx(CONTAINER_INNER_M)
    assert plate["colliders"][0]["size_m"][2] == pytest.approx(CONTAINER_INNER_M)
    counter = _body(scene, "counter")
    # The floor plate lies on the counter top, centred on it.
    assert plate["pose"]["position"]["y"] - 0.005 == pytest.approx(COUNTER_TOP_Y)
    assert plate["pose"]["position"]["x"] == counter["pose"]["position"]["x"]
    ids = {row["body_id"] for row in scene["bodies"]}
    assert {"container_wall_n", "container_wall_s", "container_wall_e", "container_wall_w"} <= ids
    # No wall intrudes into the interior.
    half = CONTAINER_INNER_M / 2
    for body_id, size, x, _y, z in container_bodies():
        if body_id == "container":
            continue
        lo_x, hi_x = x - size[0] / 2, x + size[0] / 2
        lo_z, hi_z = z - size[2] / 2, z + size[2] / 2
        cx, cz = plate["pose"]["position"]["x"], plate["pose"]["position"]["z"]
        overlaps = lo_x < cx + half and hi_x > cx - half and lo_z < cz + half and hi_z > cz - half
        assert not overlaps, body_id


@pytest.mark.parametrize(("name", "spec"), TASKS, ids=IDS)
def test_an_inside_truth_targets_the_container_and_the_others_the_counter(name: str, spec) -> None:
    relation = spec.truth.object_target.relation
    expected = "container" if relation == "inside" else "counter"
    assert spec.truth.object_target.target_id == expected
    # The prompt names the target noun the truth uses.
    noun = "container" if relation == "inside" else "counter"
    assert noun in spec.prompt, spec.prompt


@pytest.mark.parametrize(("name", "spec"), TASKS, ids=IDS)
def test_the_reference_realises_the_target(name: str, spec) -> None:
    reference = build_reference(spec.to_task())
    target_id = spec.truth.object_target.target_id
    assert any(row["body_id"] == target_id for row in reference["scene"]["bodies"])
    interaction = reference["goal"]["interactions"][0]
    assert interaction["target_id"] == target_id
    assert reference["goal"]["targets"][0]["target_id"] == target_id
    has_bin = any(row["body_id"] == "container" for row in reference["scene"]["bodies"])
    assert has_bin == (spec.truth.object_target.relation == "inside")


# ---- the verifier: `inside` allows nothing outside the interior ---------------------------------

PLATE = (0.50, 0.01, 0.50)


def _inside(tmp_path: Path, *, overflow_m: float, relation: str = "inside"):
    """The 0.35 m box ends at the middle of an x-offset plate; `overflow_m` of it hangs over."""
    inputs = manipulation_inputs(
        tmp_path, target_id="container", target_size=PLATE, relation=relation
    )
    # Flush: |offset| + half box = half plate  =>  offset = 0.25 - 0.175 = 0.075.
    offset = (PLATE[0] / 2 - 0.35 / 2) + overflow_m
    scene = json.loads(json.dumps(inputs.scene))
    for body in scene["bodies"]:
        if body["body_id"] == "container":
            body["pose"]["position"]["x"] -= offset
    truth = {
        **inputs.truth,
        "object_target": {"object_id": "pick_box", "target_id": "container"},
    }
    return verify_predicates(replace(inputs, scene=scene, truth=truth))


def test_a_box_inside_the_interior_passes(tmp_path: Path) -> None:
    centred = manipulation_inputs(
        tmp_path / "centred", target_id="container", target_size=PLATE, relation="inside"
    )
    result = verify_predicates(centred)
    assert result.metrics["placement_error_m"] == pytest.approx(0.0, abs=1e-9)
    assert result.predicates["placement_holds"] is True


def test_a_box_flush_with_the_wall_line_passes_and_one_centimetre_over_fails(
    tmp_path: Path,
) -> None:
    flush = _inside(tmp_path / "flush", overflow_m=0.0)
    over = _inside(tmp_path / "over", overflow_m=0.04)
    assert flush.metrics["placement_error_m"] == pytest.approx(0.0, abs=1e-6)
    assert flush.predicates["placement_holds"] is True
    assert over.metrics["placement_error_m"] == pytest.approx(0.04, abs=1e-6)
    assert over.predicates["placement_holds"] is False
    assert not over.passed
