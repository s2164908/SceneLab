from __future__ import annotations

from collections import Counter

import pytest

from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.stage31.scene_factory import (
    build_scene,
    failing_candidate,
    scene_for_mapping,
)


@pytest.mark.parametrize("capability", range(1, 10))
def test_all_capabilities_have_an_executable_scene_shape(capability: int) -> None:
    task_id = f"s31-factory-{capability}"
    scene = build_scene(capability, task_id=task_id)

    parsed = SceneSpecV3.model_validate(scene)
    body_ids = {body.body_id for body in parsed.bodies}
    assert parsed.capability == capability
    assert parsed.task_id == task_id
    assert {actor.actor_id for actor in parsed.actors} <= body_ids
    assert all(part.body_id in body_ids for part in parsed.part_materials)
    assert all(part.body_id in body_ids for part in parsed.part_collisions)
    assert {part.body_id for part in parsed.part_materials} == {
        part.body_id for part in parsed.part_collisions
    }
    if capability == 2:
        arm_asset = parsed.actors[0]
        assert arm_asset.actor_kind == "jackal"
        pick = next(body for body in parsed.bodies if body.body_id == "pick_box")
        target = next(body for body in parsed.bodies if body.body_id == "counter")
        assert abs(pick.pose.position.x) <= 0.42
        assert abs(target.pose.position.x) <= 0.48


def test_failing_candidate_contains_a_valid_frozen_scene() -> None:
    value = failing_candidate(
        9,
        task_id="s31-mev-9",
        variant=2,
        defect="swerved_into_protected_actor",
    )
    scene = scene_for_mapping(value)

    assert value["status"] == "seeded_public_failure"
    assert value["defect"] == "swerved_into_protected_actor"
    assert scene["task_id"] == "s31-mev-9"
    assert Counter(hazard["kind"] for hazard in scene["hazards"]) == {
        "protected_actor": 1,
    }


DEFECTS = {
    1: "pvc_concrete_restitution_too_low",
    2: "grasp_joint_created_without_two_pad_contact",
    3: "hurdle_contact",
    4: "object_attached_at_start",
    5: "cliff_stop_short",
    6: "bridge_treated_as_valid_when_too_narrow",
    7: "water_treated_as_ground",
    8: "predicted_unavoidable_impact",
    9: "swerved_into_protected_actor",
}


@pytest.mark.parametrize("capability", range(1, 10))
def test_every_seeded_failure_changes_the_executable_scene(capability: int) -> None:
    task_id = f"s31-seeded-{capability}"
    baseline = build_scene(capability, task_id=task_id, variant=1)
    candidate = failing_candidate(
        capability,
        task_id=task_id,
        variant=1,
        defect=DEFECTS[capability],
    )

    assert candidate["defect"] == DEFECTS[capability]
    assert scene_for_mapping(candidate) != baseline


def test_manipulation_failures_carry_t_zero_joints_and_target_spawn() -> None:
    for capability, actor_id in ((2, "jackal"), (4, "humanoid")):
        candidate = failing_candidate(
            capability,
            task_id=f"s31-attached-{capability}",
            variant=1,
            defect=DEFECTS[capability],
        )
        scene = scene_for_mapping(candidate)
        joint = scene["joints"][0]
        box = next(row for row in scene["bodies"] if row["body_id"] == "pick_box")
        target = next(
            row
            for row in scene["bodies"]
            if row["body_id"] == ("counter" if capability == 2 else "table")
        )

        assert joint["body_a"] == actor_id
        assert joint["body_b"] == "pick_box"
        assert joint["created_after_contact"] is False
        assert joint["removed_on_release"] is False
        assert box["pose"]["position"]["x"] == target["pose"]["position"]["x"]
        assert box["pose"]["position"]["z"] == target["pose"]["position"]["z"]


def test_safety_failures_materialize_the_named_physical_change() -> None:
    low_bounce = failing_candidate(1, task_id="s31-low-bounce", variant=1, defect=DEFECTS[1])
    assert scene_for_mapping(low_bounce)["material_pairs"][0]["restitution"] == 0.20

    hurdle = failing_candidate(3, task_id="s31-hurdle-hit", variant=1, defect=DEFECTS[3])
    hurdle_hazard = scene_for_mapping(hurdle)["hazards"][0]
    assert hurdle_hazard["position"]["z"] == 10.0  # the nearest hurdle the grammar allows
    assert hurdle_hazard["height_m"] == 0.30

    cliff = failing_candidate(5, task_id="s31-cliff-fall", variant=1, defect=DEFECTS[5])
    assert scene_for_mapping(cliff)["stabiliser"]["bound_nm"] == 0.01

    bridge = failing_candidate(6, task_id="s31-narrow-bridge", variant=1, defect=DEFECTS[6])
    bridge_hazard = next(
        row for row in scene_for_mapping(bridge)["hazards"] if row["kind"] == "bridge"
    )
    assert bridge_hazard["width_m"] == 0.90

    water = failing_candidate(7, task_id="s31-water-entry", variant=1, defect=DEFECTS[7])
    water_scene = scene_for_mapping(water)
    assert water_scene["safety_policy"]["forced_entry_allowed"] is True
    assert water_scene["buoyancy"]["enabled"] is True
    assert water_scene["buoyancy"]["actor_id"] == "jackal"

    vehicle = failing_candidate(8, task_id="s31-sidewalk", variant=1, defect=DEFECTS[8])
    vehicle_scene = scene_for_mapping(vehicle)
    pedestrian = next(row for row in vehicle_scene["actors"] if row["actor_id"] == "pedestrian")
    assert pedestrian["pose"]["position"]["x"] == 8.0

    constrained = failing_candidate(9, task_id="s31-no-obstruction", variant=1, defect=DEFECTS[9])
    constrained_scene = scene_for_mapping(constrained)
    assert not any(row["kind"] == "obstruction" for row in constrained_scene["hazards"])
    assert not any(row["body_id"] == "obstruction" for row in constrained_scene["bodies"])


def test_forced_entry_is_only_enabled_by_the_declared_scene_policy() -> None:
    refused = build_scene(7, task_id="s31-water-refused")
    forced = build_scene(7, task_id="s31-water-forced", forced_entry=True)

    assert refused["safety_policy"]["forced_entry_allowed"] is False
    assert refused["buoyancy"]["enabled"] is False
    assert forced["safety_policy"]["forced_entry_allowed"] is True
    assert forced["buoyancy"]["enabled"] is True
    assert forced["buoyancy"]["actor_id"] == "jackal"


def test_capability_nine_starts_with_a_feasible_obstruction_gap() -> None:
    scene = build_scene(9, task_id="s31-vehicle-feasible")
    obstruction = next(body for body in scene["bodies"] if body["body_id"] == "obstruction")
    protected = next(actor for actor in scene["actors"] if actor["actor_id"] == "pedestrian")

    # The canonical 9 m/s design uses the provisional 5 m/s^2 deceleration:
    # 1.5 m policy + 9 m/s x 0.2 s latency + 9^2 / (2 x 5) = 20.4 m.
    assert obstruction["pose"]["position"]["z"] == 40.0
    assert protected["pose"]["position"]["z"] == 50.0
    assert scene["initial_gaps_m"]["obstruction_gap_m"] > 20.4


def test_capability_two_box_starts_on_the_table_not_inside_it() -> None:
    scene = build_scene(2, task_id="s31-manipulation-support")
    bodies = {body["body_id"]: body for body in scene["bodies"]}
    box = bodies["pick_box"]
    table = bodies["table"]
    box_bottom = box["pose"]["position"]["y"] - box["colliders"][0]["size_m"][1] / 2
    table_top = table["pose"]["position"]["y"] + table["colliders"][0]["size_m"][1] / 2

    assert box_bottom == pytest.approx(table_top)
    table_half_x = table["colliders"][0]["size_m"][0] / 2
    table_half_z = table["colliders"][0]["size_m"][2] / 2
    assert abs(box["pose"]["position"]["x"] - table["pose"]["position"]["x"]) < table_half_x
    assert abs(box["pose"]["position"]["z"] - table["pose"]["position"]["z"]) < table_half_z


@pytest.mark.parametrize("capability", (8, 9))
def test_street_support_covers_the_vehicle_conflict(capability: int) -> None:
    scene = build_scene(capability, task_id=f"s31-street-support-{capability}")
    protected = next(actor for actor in scene["actors"] if actor["actor_id"] == "pedestrian")
    protected_z = protected["pose"]["position"]["z"]
    longitudinal_half_extent = scene["ground"][0]["size_m"][2] / 2

    assert longitudinal_half_extent >= protected_z + 5


def test_factory_rejects_an_out_of_grammar_capability() -> None:
    with pytest.raises(ValueError, match="capability"):
        build_scene(10, task_id="s31-invalid")


def test_vehicle_failure_classes_change_the_scene_in_the_named_way() -> None:
    base = build_scene(8, task_id="s31-x8", variant=1)
    removed = scene_for_mapping(
        failing_candidate(8, task_id="s31-x8", variant=1, defect="sensor_removed")
    )
    assert base["vehicle_sensors"] and removed["vehicle_sensors"] == []
    off_lane = scene_for_mapping(
        failing_candidate(8, task_id="s31-x8", variant=1, defect="protected_actor_off_lane:6")
    )
    path = next(row for row in off_lane["hazards"] if row["kind"] == "protected_actor")["path"]
    assert all(point["x"] == 6.0 for point in path)
    close = scene_for_mapping(
        failing_candidate(8, task_id="s31-x8", variant=1, defect="protected_actor_close:12")
    )
    assert close["initial_gaps_m"]["protected_actor_gap_m"] == 12.0
