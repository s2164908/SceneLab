"""`runtime_physics_settings_as_intended`: the receipt's read-back equals the lock's table (S1, 29 Oct)."""

from __future__ import annotations

import copy

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3 import runtime_physics
from scenelab.verify_v3.runtime_physics import (
    runtime_physics_findings,
    runtime_physics_passes,
)

SCENE = {
    "actors": [
        {"actor_id": "humanoid", "actor_kind": "humanoid"},
        {"actor_id": "jackal", "actor_kind": "jackal"},
        {"actor_id": "car", "actor_kind": "car"},
    ],
    "bodies": [
        {"body_id": "pick_box", "body_kind": "dynamic"},
        {"body_id": "table", "body_kind": "static"},
    ],
}


def _flat(row: dict) -> dict:
    return {key: value for key, value in row.items() if key != "grasp"}


def _record() -> dict:
    table = THRESHOLDS["runtime_physics_settings"]
    return {
        "applied": True,
        "articulations": [
            {
                "actor_id": "humanoid",
                "body": "pelvis",
                "kind": "humanoid",
                **_flat(table["humanoid"]),
            },
            {
                "actor_id": "jackal",
                "body": "base",
                "kind": "jackal_articulation",
                **_flat(table["jackal_articulation"]),
            },
        ],
        "bodies": [{"body_id": "pick_box", "kind": "dynamic_body", **_flat(table["dynamic_body"])}],
        "vehicles": [{"actor_id": "car", "kind": "car", "applied": True, **table["car"]}],
    }


def _check(
    record: dict | None,
    scene: dict | None = SCENE,
    grasped: tuple[str, ...] = (),
    placeholders: tuple[str, ...] = (),
) -> tuple[bool, list[str]]:
    receipt = None if record is None else {"runtime_physics_settings": record}
    recorded, failures, _missing = runtime_physics_findings(receipt, scene, grasped, placeholders)
    return recorded, failures


def test_the_lock_pins_the_builders_values() -> None:
    table = THRESHOLDS["runtime_physics_settings"]
    assert _flat(table["humanoid"]) == {
        "solver_iterations": 32,
        "solver_velocity_iterations": 8,
        "sleep_threshold": 0.0,
    }
    # manager 29 Oct, from lane D's measured log
    assert _flat(table["jackal_articulation"]) == {
        "solver_iterations": 150,
        "solver_velocity_iterations": 150,
    }
    assert _flat(table["dynamic_body"])["solver_iterations"] == 8
    assert table["dynamic_body"]["grasp"] == {
        "solver_iterations": 60,
        "solver_velocity_iterations": 20,
    }
    assert table["car"] == {"speed_threshold": 5.0, "steps_below": 4, "steps_above": 8}


def test_a_record_as_intended_passes() -> None:
    assert _check(_record()) == (True, [])


def test_a_humanoid_at_the_default_iterations_fails() -> None:
    record = _record()
    record["articulations"][0]["solver_iterations"] = 6
    record["articulations"][0]["solver_velocity_iterations"] = 1
    recorded, failures = _check(record)
    assert recorded and any("solver_iterations:6!=32" in f for f in failures)
    assert any("solver_velocity_iterations:1!=8" in f for f in failures)


def test_the_car_without_its_substeps_applied_fails() -> None:
    record = _record()
    record["vehicles"][0]["applied"] = False
    assert any("not_applied" in f for f in _check(record)[1])
    record = _record()
    record["vehicles"][0]["steps_above"] = 1
    assert any("steps_above:1!=8" in f for f in _check(record)[1])


def test_a_component_that_did_not_apply_fails() -> None:
    record = _record()
    record["applied"] = False
    assert "not_applied" in _check(record)[1]


def test_a_missing_actor_or_dynamic_body_entry_fails() -> None:
    record = _record()
    del record["articulations"][0]
    assert "articulation[humanoid]:no_entry" in _check(record)[1]
    record = _record()
    record["bodies"] = []
    assert "body[pick_box]:no_entry" in _check(record)[1]
    record = _record()
    record["vehicles"] = []
    assert "vehicle[car]:no_entry" in _check(record)[1]


def test_a_labelled_placeholder_humanoid_is_a_dynamic_body_entry() -> None:
    """Lane A's scripted pedestrian is a rigid capsule: a body entry, not an articulation."""
    record = _record()
    del record["articulations"][0]
    record["bodies"].append(
        {
            "body_id": "humanoid",
            "kind": "dynamic_body",
            **_flat(THRESHOLDS["runtime_physics_settings"]["dynamic_body"]),
        }
    )
    assert _check(record)[1] == ["articulation[humanoid]:no_entry"]
    assert _check(record, placeholders=("humanoid",))[1] == []
    record["bodies"] = [b for b in record["bodies"] if b["body_id"] != "humanoid"]
    assert _check(record, placeholders=("humanoid",))[1] == ["body[humanoid]:no_entry"]
    wrong = _record()
    del wrong["articulations"][0]
    wrong["bodies"].append({"body_id": "humanoid", "kind": "dynamic_body", "solver_iterations": 6})
    assert any(
        f.startswith("body[humanoid]:") for f in _check(wrong, placeholders=("humanoid",))[1]
    )
    assert runtime_physics.placeholder_body_ids(
        [
            {"id": "humanoid", "placeholder": True, "articulation_links": 0},
            {"id": "linked", "placeholder": True, "articulation_links": 15},
            {"id": "unlabelled", "articulation_links": 0},
            {"id": "x", "placeholder": "yes", "articulation_links": 0},
        ]
    ) == {"humanoid"}


def test_an_articulated_actor_listed_as_a_dynamic_body_is_checked_once() -> None:
    """Cap 7 lists the Jackal in scene.bodies (dynamic) and as the actor (D's int 118 smoke)."""
    scene = copy.deepcopy(SCENE)
    scene["bodies"].append({"body_id": "jackal", "body_kind": "dynamic"})
    assert _check(_record(), scene)[1] == []
    record = _record()
    del record["articulations"][1]
    assert _check(record, scene)[1] == ["articulation[jackal]:no_entry"]
    # a rigid placeholder keeps its body entry
    scene["bodies"].append({"body_id": "humanoid", "body_kind": "dynamic"})
    placeholder = _record()
    del placeholder["articulations"][0]
    assert "body[humanoid]:no_entry" in _check(placeholder, scene, placeholders=("humanoid",))[1]


def test_an_unpinned_kind_and_a_missing_field_fail() -> None:
    record = _record()
    record["bodies"][0]["kind"] = "mystery"
    assert any("unpinned_kind" in f for f in _check(record)[1])
    record = _record()
    del record["articulations"][0]["sleep_threshold"]
    assert any("sleep_threshold:missing" in f for f in _check(record)[1])


def test_a_bool_or_nan_is_not_a_number() -> None:
    record = copy.deepcopy(_record())
    record["articulations"][0]["solver_iterations"] = True
    record["articulations"][1]["solver_iterations"] = float("nan")
    failures = _check(record)[1]
    assert sum("solver_iterations:missing" in f for f in failures) == 2


def test_no_record_is_reported_until_the_flag_flips() -> None:
    recorded, failures = _check(None)
    assert (recorded, failures) == (False, [])
    assert runtime_physics_passes(recorded, failures, required=False) is True
    assert runtime_physics_passes(recorded, failures, required=True) is False
    assert (
        THRESHOLDS["strictness"]["REQUIRE_RUNTIME_PHYSICS_SETTINGS"]
        == runtime_physics.REQUIRE_RUNTIME_PHYSICS_SETTINGS
    )


def test_a_wrong_record_fails_even_before_the_flag() -> None:
    record = _record()
    record["articulations"][0]["solver_iterations"] = 6
    recorded, failures = _check(record)
    assert runtime_physics_passes(recorded, failures, required=False) is False


def _grasp_record(box: dict | None = None, jackal: dict | None = None) -> dict:
    record = _record()
    record["bodies"][0]["grasp"] = box or {
        "solver_iterations": 60,
        "solver_velocity_iterations": 20,
    }
    record["articulations"][1]["grasp"] = jackal or {
        "solver_iterations": 150,
        "solver_velocity_iterations": 150,
    }
    record["articulations"][0]["grasp"] = {
        "solver_iterations": 60,
        "solver_velocity_iterations": 20,
    }
    return record


def test_the_grasp_phase_values_are_pinned() -> None:
    assert _check(_grasp_record(), grasped=("pick_box",)) == (True, [])
    bad_box = _grasp_record(box={"solver_iterations": 8, "solver_velocity_iterations": 2})
    failures = _check(bad_box, grasped=("pick_box",))[1]
    assert any("body[pick_box].grasp:solver_iterations:8!=60" in f for f in failures)
    # the holder root must keep its 150: dropping to 60 during a grasp is a mismatch
    bad_root = _grasp_record(jackal={"solver_iterations": 60, "solver_velocity_iterations": 20})
    assert any("jackal].grasp:solver_iterations:60!=150" in f for f in _check(bad_root)[1])


def test_a_grasp_without_its_read_back_is_reported_and_required_after_the_flag() -> None:
    record = _record()
    receipt = {"runtime_physics_settings": record}
    recorded, failures, missing = runtime_physics_findings(receipt, SCENE, {"pick_box"})
    assert recorded and failures == []
    assert "body[pick_box]:grasp_not_recorded" in missing
    assert runtime_physics_passes(recorded, failures, missing, required=False) is True
    assert runtime_physics_passes(recorded, failures, missing, required=True) is False
    # no grasp in the joint log: nothing to record
    assert runtime_physics_findings(receipt, SCENE, ())[2] == []
