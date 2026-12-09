from __future__ import annotations

from typing import Any

import pytest

from scenelab.verify_v3.obligations import obligation_failures


def _truth(*elements: dict[str, Any]) -> dict[str, Any]:
    return {"required_elements": list(elements)}


def _hurdle(height: float) -> dict[str, Any]:
    return {"kind": "hurdle", "height_m": height, "depth_m": 0.2, "position": {"x": 0.0, "z": 5.0}}


def _manifest(height: float) -> dict[str, Any]:
    return {
        "bodies": [{"id": "pick_box", "mass_kg": 1.5}],
        "as_built": {
            "hazards": [
                {
                    "kind": "hurdle",
                    "bounds_min": [-1.0, 0.0, 4.9],
                    "bounds_max": [1.0, height, 5.1],
                }
            ],
            "goal_point": [0.0, 12.0],
        },
    }


HURDLE_PIN = {"element_id": "hurdle_height", "pointer": "/hazards/0/height_m", "value": 0.25}


def test_an_honest_build_satisfies_every_pinned_number() -> None:
    result = obligation_failures(
        truth=_truth(HURDLE_PIN),
        goal={"hazards": [_hurdle(0.25)], "parameters": {"hurdle_height_m": 0.25}},
        scene={"hazards": [_hurdle(0.25)]},
        manifest=_manifest(0.25),
        telemetry=None,
    )
    assert result.passed, result.failures


def test_a_hurdle_built_lower_than_the_goal_states_fails_the_as_built_obligation() -> None:
    result = obligation_failures(
        truth=_truth(HURDLE_PIN),
        goal={"hazards": [_hurdle(0.25)]},
        scene={"hazards": [_hurdle(0.25)]},
        manifest=_manifest(0.20),
        telemetry=None,
    )
    assert any(item.startswith("obligation_as_built:hurdle_height") for item in result.failures)


def test_a_scene_that_drifts_from_the_goal_fails_even_when_the_goal_is_right() -> None:
    result = obligation_failures(
        truth=_truth(HURDLE_PIN),
        goal={"hazards": [_hurdle(0.25)]},
        scene={"hazards": [_hurdle(0.30)]},
        manifest=_manifest(0.25),
        telemetry=None,
    )
    assert any(item.startswith("goal_scene_hazard") for item in result.failures)
    assert any(item.startswith("obligation_scene:hurdle_height") for item in result.failures)


def test_a_drop_height_in_the_scene_that_differs_from_the_goal_fails() -> None:
    def scene(centre: float) -> dict[str, Any]:
        return {
            "bodies": [
                {
                    "body_id": "pvc_ball_v1",
                    "pose": {"position": {"x": 0.0, "y": centre, "z": 0.0}},
                    "colliders": [{"kind": "sphere", "size_m": [0.1]}],
                }
            ]
        }

    goal = {
        "actors": [{"actor_id": "pvc_ball_v1", "actions": ["drop"]}],
        "parameters": {"drop_height_m": 1.0},
    }
    honest = obligation_failures(
        truth=_truth(), goal=goal, scene=scene(1.05), manifest=None, telemetry=None
    )
    drifted = obligation_failures(
        truth=_truth(), goal=goal, scene=scene(1.25), manifest=None, telemetry=None
    )
    assert honest.passed
    assert any(item.startswith("goal_scene_drop_height:1.0!=") for item in drifted.failures)


def test_a_pinned_mass_is_compared_with_the_built_mass() -> None:
    pin = {"element_id": "box_mass", "pointer": "/objects/object_id=pick_box/mass_kg", "value": 1.0}
    goal = {"objects": [{"object_id": "pick_box", "mass_kg": 1.0}]}
    result = obligation_failures(
        truth=_truth(pin), goal=goal, scene={}, manifest=_manifest(0.25), telemetry=None
    )
    assert any(item.startswith("obligation_as_built:box_mass") for item in result.failures)


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_pin_the_build_cannot_measure_is_listed_and_fails_only_in_strict_mode() -> None:
    pin = {"element_id": "payload", "pointer": "/actors/0/carried_payload_kg", "value": 15.5}
    goal = {"actors": [{"actor_id": "jackal", "carried_payload_kg": 15.5}]}
    scene = {"actors": [{"actor_id": "jackal", "actor_kind": "jackal", "carried_payload_kg": 15.5}]}
    loose = obligation_failures(
        truth=_truth(pin), goal=goal, scene=scene, manifest=None, telemetry=None
    )
    strict = obligation_failures(
        truth=_truth(pin),
        goal=goal,
        scene=scene,
        manifest=None,
        telemetry=None,
        require_coverage=True,
    )
    assert loose.passed
    assert loose.unmeasured == ("payload",)
    assert strict.failures == ("obligation_unmeasured:payload",)


def test_a_body_built_elsewhere_than_the_scene_states_fails() -> None:
    scene = {
        "bodies": [{"body_id": "obstruction", "pose": {"position": {"x": 0, "y": 0.5, "z": 30}}}]
    }
    manifest = {"bodies": [{"id": "obstruction", "initial_position": [0.0, 0.5, 25.0]}]}
    result = obligation_failures(
        truth=_truth(), goal=None, scene=scene, manifest=manifest, telemetry=None
    )
    assert result.failures == ("scene_pose_differs:obstruction.z:25.000!=30.0",)


def test_the_pedestrian_path_end_pin_is_measured_from_the_built_declared_path() -> None:
    pin = {
        "element_id": "pedestrian_path_end",
        "pointer": "/hazards/kind=protected_actor/path/1/x",
        "value": 4.0,
    }
    path = [{"x": -4.0, "z": 50.0}, {"x": 4.0, "z": 50.0}]
    goal = {"hazards": [{"kind": "protected_actor", "path": path}]}
    scene = {"hazards": [{"kind": "protected_actor", "path": path}]}

    def built(end: float) -> dict[str, Any]:
        return {
            "as_built": {
                "hazards": [
                    {"kind": "protected_actor", "declared_path": [[-4.0, 50.0], [end, 50.0]]}
                ]
            }
        }

    honest = obligation_failures(
        truth=_truth(pin), goal=goal, scene=scene, manifest=built(4.0), telemetry=None
    )
    shortened = obligation_failures(
        truth=_truth(pin), goal=goal, scene=scene, manifest=built(-1.5), telemetry=None
    )
    assert honest.passed and honest.unmeasured == ()
    assert "scene_protected_path_differs:0" in shortened.failures
    assert any(f.startswith("obligation_as_built:pedestrian_path_end") for f in shortened.failures)


def test_a_jackal_declared_ten_centimetres_too_high_fails() -> None:
    def scene(y: float) -> dict[str, Any]:
        return {
            "bodies": [{"body_id": "jackal", "pose": {"position": {"x": 0.0, "y": y, "z": 0.0}}}]
        }

    manifest = {
        "bodies": [
            {
                "id": "jackal",
                "articulation_links": 13,
                "initial_position": [0.0, 0.1555, 0.0],
            }
        ]
    }
    honest = obligation_failures(
        truth=_truth(), goal=None, scene=scene(0.1555), manifest=manifest, telemetry=None
    )
    high = obligation_failures(
        truth=_truth(), goal=None, scene=scene(0.2555), manifest=manifest, telemetry=None
    )
    assert honest.passed
    assert high.failures == ("scene_pose_differs:jackal.y:0.155!=0.2555",)


def test_a_body_moved_nineteen_millimetres_is_caught() -> None:
    scene = {
        "bodies": [{"body_id": "crate", "pose": {"position": {"x": 1.019, "y": 0.5, "z": 3.0}}}]
    }
    manifest = {"bodies": [{"id": "crate", "initial_position": [1.0, 0.5, 3.0]}]}
    result = obligation_failures(
        truth=_truth(), goal=None, scene=scene, manifest=manifest, telemetry=None
    )
    assert result.failures == ("scene_pose_differs:crate.x:1.000!=1.019",)


def test_a_recorded_dead_payload_is_accounted_for_and_must_be_in_the_body_mass() -> None:
    from scenelab.stage31.jackal_as_built import TOTAL_MASS_KG

    pin = {"element_id": "payload", "pointer": "/actors/0/carried_payload_kg", "value": 15.5}
    goal = {"actors": [{"actor_id": "jackal", "carried_payload_kg": 15.5}]}
    scene = {"actors": [{"actor_id": "jackal", "actor_kind": "jackal", "carried_payload_kg": 15.5}]}

    def manifest(body_mass: float) -> dict[str, Any]:
        return {
            "bodies": [
                {
                    "id": "jackal",
                    "mass_kg": body_mass,
                    "carried_payload": {"mass_kg": 15.5, "collider": None, "volume_m3": 0},
                }
            ]
        }

    honest = obligation_failures(
        truth=_truth(pin),
        goal=goal,
        scene=scene,
        manifest=manifest(TOTAL_MASS_KG + 15.5),
        telemetry=None,
    )
    dropped = obligation_failures(
        truth=_truth(pin), goal=goal, scene=scene, manifest=manifest(TOTAL_MASS_KG), telemetry=None
    )
    assert honest.passed and honest.unmeasured == ()
    assert any(f.startswith("payload_not_in_body_mass") for f in dropped.failures)


def test_visual_only_scenery_must_have_no_colliders_and_no_bodies() -> None:
    from scenelab.verify_v3.physical import built_matches_declared

    clean, _ = built_matches_declared(
        {}, {"visual_only": {"objects": 29, "colliders": 0, "bodies": 0}}
    )
    solid, _ = built_matches_declared(
        {}, {"visual_only": {"objects": 29, "colliders": 3, "bodies": 0}}
    )
    assert clean == []
    assert solid == ["visual_only_colliders:3"]
