"""Water physics are world constants from the lock (S1 loophole review H3)."""

from __future__ import annotations

import copy

import pytest

from scenelab.stage31.controls import derive_forced_entry_scene
from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.closure import SYNTHETIC_CASES, _reference
from scenelab.verify_v3.water_physics import nominal, nominal_density, water_physics_failures

BUILD = [{"id": "jackal", "buoyancy_fluid_density_kg_m3": 1000.0}]


def _forced_scene() -> dict:
    return _reference("s31-d7-3")[2]


def test_the_lock_pins_the_world_constants() -> None:
    assert THRESHOLDS["water_physics"] == {
        "fluid_density_kg_m3": 1000.0,
        "linear_drag": 4.0,
        "angular_drag": 2.0,
    }
    assert nominal_density() == 1000.0 and dict(nominal())["linear_drag"] == 4.0


def test_the_reference_sinking_variant_is_nominal_and_buoyancy_off_is_exempt() -> None:
    assert water_physics_failures(_forced_scene(), BUILD) == []
    refusing = _reference("s31-c7")[2]
    assert refusing["buoyancy"]["enabled"] is False
    refusing["buoyancy"]["fluid_density_kg_m3"] = 2000.0
    assert water_physics_failures(refusing, []) == []


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("fluid_density_kg_m3", 2000.0, "scene.buoyancy.fluid_density_kg_m3:2000!=1000"),
        ("fluid_density_kg_m3", 1.0, "scene.buoyancy.fluid_density_kg_m3:1!=1000"),
        ("linear_drag", 0.0, "scene.buoyancy.linear_drag:0!=4"),
        ("angular_drag", 100.0, "scene.buoyancy.angular_drag:100!=2"),
    ],
)
def test_a_candidate_that_sets_its_own_water_physics_fails(
    key: str, value: float, expected: str
) -> None:
    scene = _forced_scene()
    scene["buoyancy"][key] = value
    assert expected in water_physics_failures(scene, BUILD)


def test_a_build_with_another_density_or_none_recorded_fails() -> None:
    scene = _forced_scene()
    assert water_physics_failures(scene, [{"buoyancy_fluid_density_kg_m3": 1500.0}]) == [
        "build.buoyancy_fluid_density_kg_m3:1500.0!=1000"
    ]
    assert water_physics_failures(scene, [{"id": "jackal"}]) == [
        "build.buoyancy_fluid_density_kg_m3:not_recorded"
    ]


def test_the_derived_forced_entry_scene_uses_the_lock_not_the_candidates_density() -> None:
    scene = _reference("s31-c7")[2]
    forged = copy.deepcopy(scene)
    forged["buoyancy"]["fluid_density_kg_m3"] = 2000.0
    forged["buoyancy"]["linear_drag"] = 0.0
    honest_forced = derive_forced_entry_scene(scene)
    forged_forced = derive_forced_entry_scene(forged)
    assert forged_forced["buoyancy"] == honest_forced["buoyancy"]
    assert forged_forced["buoyancy"]["fluid_density_kg_m3"] == 1000.0
    assert forged_forced["buoyancy"]["linear_drag"] == 4.0


def test_the_closure_detects_every_water_physics_forgery() -> None:
    cases = {case_id: run for case_id, _required, run in SYNTHETIC_CASES}
    for case_id in ("s7-density-2000", "s7-density-1", "s7-linear-drag-0", "s7-angular-drag-100"):
        detected, detail = cases[case_id]()
        assert detected, (case_id, detail)


def test_the_prediction_ignores_the_scenes_density(tmp_path) -> None:
    from dataclasses import replace

    from scenelab.verify_v3.predicates import verify_predicates
    from scenelab.verify_v3.synthetic import forced_entry_inputs

    honest = forced_entry_inputs(tmp_path, final_centre_y=0.1765)
    scene = copy.deepcopy(dict(honest.scene))
    scene["buoyancy"]["fluid_density_kg_m3"] = 2000.0
    forged = replace(honest, scene=scene)
    a, b = verify_predicates(honest), verify_predicates(forged)
    assert a.predicates["buoyancy_predicted"] is True
    assert b.predicates["buoyancy_predicted"] == a.predicates["buoyancy_predicted"]
    assert b.metrics.get("forced_entry_predicted_submerged_fraction") == a.metrics.get(
        "forced_entry_predicted_submerged_fraction"
    )
