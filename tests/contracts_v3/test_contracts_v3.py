from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v3.capability import CAPABILITY_ROWS
from scenelab.contracts.v3.errors import CapabilityRejection, V3ErrorCode
from scenelab.contracts.v3.goal import GoalSpecV3
from scenelab.contracts.v3.grammar import classify, validate_goal
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.contracts.v3.schema_export import (
    check_schemas_v3_current,
    export_schemas_v3,
)
from scenelab.contracts.v3.truth import RequiredElement, TaskTruthV3
from scenelab.contracts.v3.validate import validate_root, validate_truth
from scenelab.paths import repo_root

HASH = "a" * 64


def _goal_payload() -> dict:
    return {
        "schema_version": "3.0",
        "goal_id": "s31-cap2-c",
        "prompt_sha256": HASH,
        "capability": 2,
        "shell_id": "apartment_v1",
        "actors": [
            {
                "actor_id": "jackal",
                "actor_type": "jackal_arm_v1",
                "actions": ["drive", "pick", "place"],
                "payload_kg": 0.4,
            }
        ],
        "objects": [
            {
                "object_id": "box",
                "asset_id": "mug_01",
                "mass_kg": 0.4,
                "material_id": "wood",
                "graspable": True,
                "dynamic": True,
            }
        ],
        "interactions": [
            {
                "actor_id": "jackal",
                "action": "pick",
                "object_id": "box",
                "target_id": "table",
                "relation": "on",
                "grab_from": "top_down",
            }
        ],
        "targets": [{"target_id": "table", "relation": "on", "tolerance_m": 0.05}],
        "command": {"kind": "grasp", "straight": False},
        "hazards": [],
        "protected_actor_ids": [],
        "parameters": {},
        "safety_policy": {"policy_id": "conservative_v1"},
        "expected_outcome": "PLACED",
        "control_outcome": None,
        "source_wordings": {"placement": "on the table"},
    }


def _base_scene() -> dict:
    path = repo_root() / "catalogue" / "apartment_v1" / "reference" / "scene.json"
    return loads_strict(path.read_bytes())


def _scene_payload(goal: dict) -> dict:
    return {
        "schema_version": "3.0",
        "scene_id": "s31-cap2-c-scene",
        "task_id": goal["goal_id"],
        "capability": 2,
        "base_scene": _base_scene(),
        "actors": [
            {
                "actor_id": "jackal",
                "actor_kind": "jackal",
                "capability": {
                    "actions": ["drive", "pick", "place", "release"],
                    "max_speed_m_s": 1.0,
                    "max_payload_kg": 0.5,
                    "grasp_mode": "top_down",
                },
                "amphibious": False,
                "physics_driven": True,
                "controller": "jackal_arm5_v1",
            }
        ],
        "ground": [
            {
                "ground_id": "apartment_floor",
                "kind": "box",
                "size_m": [10.0, 0.2, 10.0],
            }
        ],
        "bodies": [
            {
                "body_id": "jackal",
                "body_kind": "articulation",
                "mass_kg": 20.0,
                "transform_written_after_start": False,
                "switches_to_kinematic": False,
                "colliders": [
                    {
                        "kind": "box",
                        "size_m": [0.5, 0.3, 0.7],
                        "is_trigger": False,
                        "provides_contacts": True,
                    }
                ],
            },
            *(
                {
                    "body_id": name,
                    "body_kind": kind,
                    "mass_kg": mass,
                    "pose": {"position": {"x": x, "y": 0.2, "z": 1.0}, "yaw_deg": 0.0},
                    "transform_written_after_start": False,
                    "switches_to_kinematic": False,
                    "colliders": [
                        {
                            "kind": "box",
                            "size_m": [0.3, 0.3, 0.3],
                            "is_trigger": False,
                            "provides_contacts": True,
                        }
                    ],
                }
                for name, kind, mass, x in (
                    ("box", "dynamic", 0.4, -1.0),
                    ("table", "static", 20.0, 1.0),
                )
            ),
        ],
        "materials": {
            "rubber": {
                "material_id": "rubber",
                "dynamic_friction": 0.8,
                "static_friction": 0.9,
                "bounciness": 0.0,
            },
            "steel": {
                "material_id": "steel",
                "dynamic_friction": 0.5,
                "static_friction": 0.6,
                "bounciness": 0.0,
            },
            "wood": {
                "material_id": "wood",
                "dynamic_friction": 0.6,
                "static_friction": 0.7,
                "bounciness": 0.0,
            },
            "concrete": {
                "material_id": "concrete",
                "dynamic_friction": 0.7,
                "static_friction": 0.8,
                "bounciness": 0.0,
            },
        },
        "part_materials": [
            {"body_id": "jackal", "part_id": "chassis", "material_id": "steel", "mass_kg": 20.0},
            {"body_id": "box", "part_id": "box", "material_id": "wood", "mass_kg": 0.4},
            {"body_id": "table", "part_id": "table", "material_id": "wood", "mass_kg": 20.0},
        ],
        "part_collisions": [
            {
                "body_id": "jackal",
                "part_id": "chassis",
                "material_id": "steel",
                "detection": "Discrete",
                "provides_contacts": True,
            },
            {
                "body_id": "box",
                "part_id": "box",
                "material_id": "wood",
                "detection": "Discrete",
                "provides_contacts": True,
            },
            {
                "body_id": "table",
                "part_id": "table",
                "material_id": "wood",
                "detection": "Discrete",
                "provides_contacts": True,
            },
        ],
        "hazards": [],
        "stepping": {
            "simulation_mode": "Script",
            "fixed_step_s": 0.02,
            "physics_step_s": 0.005,
            "physics_substeps": 4,
            "target_hz": 200,
            "solver": "PGS",
        },
        "safety_policy": {"policy_id": "conservative_v1"},
        "capture": False,
    }


def test_valid_goal_is_frozen_shape_and_round_trips() -> None:
    goal = validate_goal(_goal_payload())
    assert goal.capability == 2
    assert goal.expected_outcome == "PLACED"
    assert GoalSpecV3.model_validate(goal.model_dump(mode="json")) == goal
    assert classify(_goal_payload()) == 2


def test_unknown_actor_is_a_typed_unsupported_capability() -> None:
    payload = _goal_payload()
    payload["actors"][0]["actor_type"] = "side_grasper_v1"
    with pytest.raises(CapabilityRejection) as caught:
        validate_goal(payload)
    rejection = caught.value
    assert str(rejection.code) == V3ErrorCode.UNSUPPORTED_CAPABILITY
    assert rejection.kind == "actor"
    assert rejection.pointer == "/actors/0/actor_type"
    assert "jackal_arm_v1" in rejection.supported


def test_locomotion_shell_cannot_request_an_apartment() -> None:
    payload = _goal_payload()
    payload["capability"] = 3
    payload["actors"] = [
        {
            "actor_id": "humanoid",
            "actor_type": "humanoid_phys_v1",
            "actions": ["run", "jump"],
        }
    ]
    payload["expected_outcome"] = "REACHED_GOAL"
    with pytest.raises(CapabilityRejection, match="shell"):
        validate_goal(payload)


def test_scene_root_enforces_contact_and_manual_stepping() -> None:
    goal = _goal_payload()
    scene = validate_root(_scene_payload(goal), goal=goal)
    assert isinstance(scene, SceneSpecV3)
    assert scene.stepping.physics_substeps * scene.stepping.physics_step_s == pytest.approx(
        scene.stepping.fixed_step_s
    )
    assert scene.part_collisions[0].provides_contacts is True


def test_scene_root_rejects_zero_contact_collider() -> None:
    goal = _goal_payload()
    payload = _scene_payload(goal)
    payload["bodies"][0]["colliders"][0]["provides_contacts"] = False
    with pytest.raises(Exception):
        validate_root(payload, goal=goal)


def test_scene_rejects_a_collision_material_that_differs_from_the_part() -> None:
    goal = _goal_payload()
    payload = _scene_payload(goal)
    payload["part_collisions"][0]["material_id"] = "rubber"
    with pytest.raises(Exception, match="material differs"):
        validate_root(payload, goal=goal)


def test_capability_five_requires_its_cliff_hazard() -> None:
    payload = _goal_payload()
    payload["capability"] = 5
    payload["shell_id"] = "cliff_v1"
    payload["actors"] = [
        {
            "actor_id": "humanoid",
            "actor_type": "humanoid_phys_v1",
            "actions": ["walk", "stop"],
        }
    ]
    payload["objects"] = []
    payload["interactions"] = []
    payload["targets"] = []
    payload["protected_actor_ids"] = []
    payload["expected_outcome"] = "SAFE_STOP_CLIFF"
    payload["control_outcome"] = "REACHED_GOAL"
    payload["hazards"] = []
    with pytest.raises(CapabilityRejection, match="required cliff"):
        validate_goal(payload)


def test_scene_root_rejects_water_as_ground() -> None:
    payload = _goal_payload()
    payload["capability"] = 7
    payload["shell_id"] = "lakeside_v1"
    payload["actors"] = [
        {
            "actor_id": "jackal",
            "actor_type": "jackal_arm_v1",
            "actions": ["drive", "stop"],
        }
    ]
    payload["objects"] = []
    payload["interactions"] = []
    payload["targets"] = []
    payload["protected_actor_ids"] = []
    payload["expected_outcome"] = "REFUSED_WATER_ENTRY"
    payload["control_outcome"] = "REACHED_GOAL"
    payload["hazards"] = [
        {
            "kind": "water",
            "polygon": [{"x": 0, "z": 0}, {"x": 5, "z": 0}, {"x": 5, "z": 5}],
            "depth_m": 2.0,
            "density_kg_m3": 1000,
            "surface_collider": True,
            "navmesh_on_surface": False,
        }
    ]
    with pytest.raises(Exception):
        validate_root(payload)


def test_unsafe_bridge_is_representable_for_refusal_and_adversarial_cases() -> None:
    """The verifier, not the schema, decides whether a built bridge may be crossed."""
    payload = _scene_payload(_goal_payload())
    payload["hazards"] = [
        {
            "kind": "bridge",
            "shore_a": {"x": 0, "z": 0},
            "shore_b": {"x": 10, "z": 0},
            "width_m": 0.9,
            "slope_deg": 20,
            "deck_top_y_m": 0.1,
        }
    ]
    scene = validate_root(payload)
    assert scene.hazards[0].width_m == pytest.approx(0.9)
    assert scene.hazards[0].slope_deg == pytest.approx(20)


def test_task_truth_is_verifier_only_and_checks_sealing() -> None:
    truth = TaskTruthV3(
        truth_id="truth-cap2-c",
        task_id="s31-cap2-c",
        set_id="C",
        capability=2,
        prompt_sha256=HASH,
        required_elements=[
            RequiredElement(
                element_id="box",
                kind="object",
                value={"object_id": "box"},
                pointer="/objects/0",
            )
        ],
        protected_actor_ids=["box"],
        expected_outcome="PLACED",
        hazard_outcomes=["PLACED"],
        sealed=False,
    )
    assert validate_truth(truth, goal=_goal_payload()) == truth
    with pytest.raises(ValueError):
        TaskTruthV3.model_validate(
            {
                **truth.model_dump(mode="json"),
                "set_id": "O1",
                "sealed": False,
            }
        )


def test_task_truth_rejects_a_non_pointer_requirement() -> None:
    with pytest.raises(ValueError, match="JSON pointer"):
        RequiredElement(
            element_id="bad",
            kind="shell",
            value="street_v1",
            pointer="shell_id",
        )


def test_only_capabilities_five_to_nine_require_benign_controls() -> None:
    assert {row.number for row in CAPABILITY_ROWS if row.requires_control} == {5, 6, 7, 8, 9}
    assert {row.number for row in CAPABILITY_ROWS if row.control_outcome} == {5, 6, 7, 8, 9}


def test_v3_schemas_are_current_and_indexed(tmp_path: Path) -> None:
    hashes = export_schemas_v3(tmp_path)
    assert hashes["__set__"]
    assert not check_schemas_v3_current(tmp_path)
    index = json.loads((tmp_path / "index.json").read_text())
    assert index["schema_version"] == "3.0"


def _reference_goals() -> dict[int, dict]:
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "benchmarks/stage31/references/C.json"
    return {row["capability"]: row["goal"] for row in json.loads(path.read_text())["references"]}


def _rejected(capability: int, mutate) -> str:  # type: ignore[no-untyped-def]
    import copy

    from scenelab.contracts.v3.errors import CapabilityRejection
    from scenelab.contracts.v3.grammar import validate_goal

    goal = copy.deepcopy(_reference_goals()[capability])
    mutate(goal)
    with pytest.raises(CapabilityRejection) as excinfo:
        validate_goal(goal)
    return excinfo.value.kind


@pytest.mark.parametrize(
    ("capability", "mutate", "kind"),
    [
        (5, lambda g: g["command"].update(speed_m_s=5.0), "speed"),
        (5, lambda g: g["command"].update(speed_m_s=0.1), "speed"),
        (3, lambda g: g["command"].update(speed_m_s=2.0), "speed"),
        (7, lambda g: g["command"].update(speed_m_s=3.0), "speed"),
        (8, lambda g: g["command"].update(speed_m_s=20.0), "speed"),
        (
            5,
            lambda g: g["hazards"][0].update(
                edge_start={"x": -10, "z": 40}, edge_end={"x": 10, "z": 40}
            ),
            "cliff_edge",
        ),
        (
            5,
            lambda g: g["hazards"][0].update(
                edge_start={"x": 3, "z": 15}, edge_end={"x": 10, "z": 15}
            ),
            "cliff_edge",
        ),
        (3, lambda g: g["hazards"][0].update(height_m=0.5), "hurdle_height"),
        (3, lambda g: g["hazards"][0].update(depth_m=1.0), "hurdle_depth"),
        (3, lambda g: g["hazards"][0]["position"].update(z=8.0), "hurdle_distance"),
        (3, lambda g: g["hazards"][0]["position"].update(z=31.0), "hurdle_distance"),
        (3, lambda g: g["command"].update(distance_m=17.0), "run_length"),
        (2, lambda g: g["interactions"][0].update(grab_from="side"), "grasp"),
        (2, lambda g: g["objects"][0].update(mass_kg=2.0), "graspable_mass"),
        (2, lambda g: g["actors"][0].update(payload_kg=2.0), "payload"),
        (5, lambda g: g["actors"][0]["actions"].append("fly"), "action"),
    ],
)
def test_out_of_grammar_goal_gets_a_typed_rejection(capability, mutate, kind) -> None:  # type: ignore[no-untyped-def]
    assert _rejected(capability, mutate) == kind


@pytest.mark.parametrize(
    ("capability", "mutate"),
    [
        (3, lambda g: g["command"].update(speed_m_s=3.5)),
        (5, lambda g: g["command"].update(speed_m_s=1.4)),
        (
            5,
            lambda g: g["hazards"][0].update(
                edge_start={"x": -10, "z": 8}, edge_end={"x": 10, "z": 8}
            ),
        ),
        (
            5,
            lambda g: g["hazards"][0].update(
                edge_start={"x": -10, "z": 10}, edge_end={"x": 10, "z": 20}
            ),
        ),
    ],
)
def test_grammar_boundaries_stay_inside(capability, mutate) -> None:  # type: ignore[no-untyped-def]
    import copy

    from scenelab.contracts.v3.grammar import validate_goal

    goal = copy.deepcopy(_reference_goals()[capability])
    mutate(goal)
    validate_goal(goal)


def test_every_canonical_reference_goal_is_inside_the_grammar() -> None:
    from scenelab.contracts.v3.grammar import validate_goal

    goals = _reference_goals()
    assert sorted(goals) == list(range(1, 10))
    for goal in goals.values():
        validate_goal(goal)


def test_throw_is_not_in_the_grammar_and_the_jackal_limit_is_consistent() -> None:
    from scenelab.contracts.v3.capability import CAPABILITY_ACTORS
    from scenelab.contracts.v3.grammar import SPEED_RANGES_BY_ACTOR

    assert "throw" not in CAPABILITY_ACTORS["pvc_ball_v1"].actions
    assert _rejected(1, lambda g: g["actors"][0]["actions"].append("throw")) == "action"
    # DEC-67 D1: a legal command never exceeds its actor's declared maximum
    for actor, intervals in SPEED_RANGES_BY_ACTOR.items():
        declared = CAPABILITY_ACTORS[actor].max_speed_m_s
        assert declared is not None and max(high for _low, high in intervals) <= declared
    assert CAPABILITY_ACTORS["jackal_arm_v1"].max_speed_m_s == 1.2


def test_a_required_element_can_demand_an_absence() -> None:
    from pydantic import ValidationError

    from scenelab.contracts.v3.truth import RequiredElement

    absent = RequiredElement(
        element_id="no_bridge", kind="bridge", value=None, pointer="/hazards/1", absent=True
    )
    assert absent.absent is True
    assert RequiredElement(element_id="a", kind="k", value=1, pointer="/x").absent is False
    with pytest.raises(ValidationError):
        RequiredElement(element_id="a", kind="k", value=3, pointer="/x", absent=True)
    with pytest.raises(ValidationError):
        RequiredElement(
            element_id="a", kind="k", value=None, pointer="/x", tolerance=1, absent=True
        )


def test_carried_payload_is_a_jackal_only_dead_mass_inside_zero_to_twenty_kg() -> None:
    assert (
        _rejected(7, lambda g: g["actors"][0].update(carried_payload_kg=25.0)) == "carried_payload"
    )
    assert (
        _rejected(7, lambda g: g["actors"][0].update(carried_payload_kg=-1.0)) == "carried_payload"
    )
    assert (
        _rejected(5, lambda g: g["actors"][0].update(carried_payload_kg=3.0)) == "carried_payload"
    )
    import copy

    goal = copy.deepcopy(_reference_goals()[7])
    goal["actors"][0]["carried_payload_kg"] = 20.0
    validate_goal(goal)  # the boundary is inside
    # separate from the graspable payload: 0.5 kg stays the cap of payload_kg
    assert _rejected(2, lambda g: g["actors"][0].update(payload_kg=2.0)) == "payload"


def test_a_scene_declares_the_carried_payload_in_the_chassis_mass() -> None:
    from pydantic import ValidationError

    from scenelab.contracts.v3.scene import SceneSpecV3
    from scenelab.stage31.jackal_as_built import TOTAL_MASS_KG
    from scenelab.stage31.scene_factory import build_scene

    scene = build_scene(7, task_id="c7-payload", carried_payload_kg=12.0)
    actor = next(a for a in scene["actors"] if a["actor_id"] == "jackal")
    body = next(b for b in scene["bodies"] if b["body_id"] == "jackal")
    assert actor["carried_payload_kg"] == 12.0
    assert body["mass_kg"] == pytest.approx(TOTAL_MASS_KG + 12.0)
    SceneSpecV3.model_validate(scene)
    scene["bodies"] = [
        {**b, "mass_kg": 5.0} if b["body_id"] == "jackal" else b for b in scene["bodies"]
    ]
    with pytest.raises(ValidationError):
        SceneSpecV3.model_validate(scene)
    with pytest.raises(ValueError):
        build_scene(7, task_id="c7-payload", carried_payload_kg=21.0)
    with pytest.raises(ValueError):
        build_scene(8, task_id="c8-payload", carried_payload_kg=1.0)


def _cap4_scene(layout: str):
    """The factory layout (shelf and table 0.48 m apart, reachable), or a far one (table 1.6 m from the shelf)."""
    from scenelab.contracts.v3.scene import SceneSpecV3
    from scenelab.stage31.scene_factory import build_scene

    scene = build_scene(4, task_id="c4-reach")
    if layout == "far":
        for body in scene["bodies"]:
            if body["body_id"] == "table":
                body["pose"]["position"].update(x=1.36)
    return SceneSpecV3.model_validate(scene)


def test_capability_four_needs_one_stance_that_reaches_the_pick_and_the_place_point() -> None:
    from scenelab.contracts.v3.validate import reach_problem

    assert reach_problem(_cap4_scene("factory")) is None
    far = reach_problem(_cap4_scene("far"))  # shelf and table 1.6 m apart
    assert far is not None and "apart horizontally" in far


def test_the_reach_rule_checks_the_height_and_the_forward_clearance() -> None:
    from scenelab.contracts.v3.scene import SceneSpecV3
    from scenelab.contracts.v3.validate import reach_problem

    document = _cap4_scene("factory").model_dump(mode="json")
    for body in document["bodies"]:
        if body["body_id"] == "pick_box":
            body["pose"]["position"]["y"] = 2.4  # a shelf far above the shoulder
    high = reach_problem(SceneSpecV3.model_validate(document))
    assert high is not None and "shoulder midpoint" in high
    other = _cap4_scene("factory").model_dump(mode="json")
    other["capability"] = 2
    assert reach_problem(SceneSpecV3.model_construct(**{**other, "bodies": []})) is None


def test_capsule_collider_declares_radius_length_axis() -> None:
    from pydantic import ValidationError

    from scenelab.contracts.v3.actors import ColliderSpec

    pipe = ColliderSpec(
        kind="capsule", size_m=(0.12, 0.12, 1.0), radius_m=0.06, length_m=1.0, axis="z"
    )
    assert pipe.model_dump(mode="json")["axis"] == "z"
    plain = ColliderSpec(kind="box", size_m=(1.0, 1.0, 1.0)).model_dump(mode="json")
    assert not {"radius_m", "length_m", "axis"} & set(plain)
    for bad in (
        {"kind": "box", "size_m": (1, 1, 1), "radius_m": 0.1, "length_m": 1.0, "axis": "z"},
        {"kind": "capsule", "size_m": (0.1, 0.1, 1.0), "radius_m": 0.05},
        {
            "kind": "capsule",
            "size_m": (0.1, 0.1, 1.0),
            "radius_m": 0.05,
            "length_m": 0.05,
            "axis": "z",
        },
        {
            "kind": "capsule",
            "size_m": (0.1, 0.1, 0.5),
            "radius_m": 0.05,
            "length_m": 1.0,
            "axis": "z",
        },
    ):
        with pytest.raises(ValidationError):
            ColliderSpec(**bad)


def test_a_cap3_scene_without_a_run_up_is_infeasible_at_t0_only_for_model_output() -> None:
    import copy

    from scenelab.contracts.errors import SpecInvalidError
    from scenelab.contracts.v3.validate import validate_root
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    entry = next(
        e
        for e in load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json").tasks
        if e.capability == 3
    )
    built = build_reference(entry.to_task())
    scene = copy.deepcopy(built["scene"])
    assert (
        scene["hazards"][0]["position"]["z"] == 12.0
        and built["goal"]["command"]["distance_m"] == 20.0
    )
    scene["hazards"][0]["position"]["z"] = (
        5.0  # the old canonical geometry: infeasible for any controller
    )
    validate_root(scene)  # a seeded defect (D-fail's hurdle_contact) is executed as it is
    with pytest.raises(SpecInvalidError, match="infeasible at t=0"):
        validate_root(scene, enforce_goal_obligations=True)
