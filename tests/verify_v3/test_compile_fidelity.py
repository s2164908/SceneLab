from __future__ import annotations

from pathlib import Path

from scenelab.contracts.common import hash_json
from scenelab.stage31.core import Candidate, Task
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.truth import check_compile_fidelity, resolve_pointer
from tests.verify_v3.support import write_integrity_bundle


def _truth() -> dict:
    return {
        "capability": 1,
        "control_outcome": None,
        "expected_outcome": "REACHED_GOAL",
        "goal_sha256": None,
        "hazard_outcomes": ["REACHED_GOAL"],
        "object_target": None,
        "prompt_sha256": "a" * 64,
        "protected_actor_ids": [],
        "required_elements": [
            {
                "element_id": "shell",
                "kind": "shell",
                "pointer": "/shell_id",
                "value": "test_pad_v1",
            },
            {
                "element_id": "material_pair",
                "kind": "material_pair",
                "pointer": "/materials",
                "value": ["pvc", "concrete"],
            },
        ],
        "task_id": "s31-c1",
        "tolerances": {},
    }


def _goal() -> dict:
    return {
        "capability": 1,
        "control_outcome": None,
        "expected_outcome": "REACHED_GOAL",
        "goal_id": "s31-c1",
        "hazard_outcomes": ["REACHED_GOAL"],
        "interactions": [],
        "objects": [],
        "prompt_sha256": "a" * 64,
        "protected_actor_ids": [],
        "shell_id": "test_pad_v1",
        "targets": [],
    }


def test_required_elements_are_resolved_across_goal_and_scene() -> None:
    scene = {
        "capability": 1,
        "materials": {"pvc": {}, "concrete": {}},
        "task_id": "s31-c1",
    }
    result = check_compile_fidelity(truth=_truth(), goal=_goal(), scene=scene)
    assert result.passed
    assert result.failures == ()
    assert result.checked == (
        "shell",
        "material_pair",
        "goal_id",
        "capability",
        "expected_outcome",
        "prompt_sha256",
        "protected_actor_ids",
        "expected_outcome_member",
        "scene_goal_task",
        "scene_goal_capability",
        "goal_scene_task",
        "goal_scene_capability",
    )


def test_a_dropped_required_element_fails_compile_fidelity() -> None:
    goal = _goal()
    goal["shell_id"] = "street_v1"
    scene = {
        "capability": 1,
        "materials": {"pvc": {}, "concrete": {}},
        "task_id": "s31-c1",
    }
    result = check_compile_fidelity(truth=_truth(), goal=goal, scene=scene)
    assert not result.passed
    assert "shell" in result.failures


def test_json_pointer_escape_and_numeric_tolerance() -> None:
    found, value = resolve_pointer({"a/b": {"t~x": 1.0}}, "/a~1b/t~0x")
    assert found and value == 1.0


def test_verify_episode_accepts_the_compiled_goal(tmp_path: Path) -> None:
    telemetry = tmp_path / "telemetry"
    telemetry.mkdir()
    (telemetry / "actors.csv").write_text(
        "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"
        "1,0.02,ball,body,actor,0,1,0,0,-1,0,0,0,0,active\n",
        encoding="utf-8",
    )
    (tmp_path / "contacts.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-contacts/v1","seed":11}\n'
        '{"type":"contact","event":"begin","t":0.02,"actor_a":"ball",'
        '"part_a":"sphere","actor_b":"floor","part_b":"pad","point":[0,0,0],'
        '"normal":[0,1,0],"impulse":3.0,"relative_speed":5.0,'
        '"material_a":"pvc","material_b":"concrete","normal_speed_before":-5.0,'
        '"normal_speed_after":2.75,"restitution":0.55}\n',
        encoding="utf-8",
    )
    (tmp_path / "safety_events.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n',
        encoding="utf-8",
    )
    (tmp_path / "metrics.json").write_text(
        """
        {
          "restitution": 0.55,
          "rebound_apex_m": 0.3025,
          "contacts_attributed": true,
          "tunnelling": false,
          "penetration_m": 0.004,
          "outcome_code": "REACHED_GOAL"
        }
        """,
        encoding="utf-8",
    )
    task = Task(
        task_id="s31-c1",
        capability=1,
        task_kind="C",
        prompt="Drop the PVC ball.",
        truth=_truth(),
        expected_outcome="REACHED_GOAL",
        control_outcome=None,
    )
    goal = _goal()
    candidate = Candidate(
        "candidate",
        {
            "capability": 1,
            "materials": {"pvc": {}, "concrete": {}},
            "task_id": "s31-c1",
            "goal_sha256": hash_json(goal),
            "actors": [{"actor_id": "ball"}],
            "bodies": [{"body_id": "ball"}, {"body_id": "floor"}],
        },
    )
    write_integrity_bundle(tmp_path, candidate, goal=goal)
    verification = verify_episode(
        task=task,
        candidate=candidate,
        goal=goal,
        evidence_dir=tmp_path,
        summary={"seed": 11},
    )
    assert verification.compile_fidelity
    # A single telemetry frame is not a drop, so the physical predicates refuse to pass it; the
    # compile-fidelity result and the evidence bindings are what this test is about.
    assert verification.predicates["evidence_integrity"]
    assert verification.predicates["built_matches_declared"]
    assert not verification.passed


def test_key_value_pointer_selects_a_list_item_independent_of_order() -> None:
    document = {
        "bodies": [{"body_id": "pipe", "mass_kg": 2.0}, {"body_id": "ball", "mass_kg": 0.72}]
    }
    found, value = resolve_pointer(document, "/bodies/body_id=ball/mass_kg")
    assert found and value == 0.72
    assert resolve_pointer(document, "/bodies/body_id=missing/mass_kg") == (False, None)


def test_an_absent_element_fails_when_the_compile_adds_it() -> None:
    truth = {
        "required_elements": [
            {
                "element_id": "no_bridge",
                "pointer": "/hazards/kind=bridge",
                "value": None,
                "absent": True,
            }
        ]
    }
    without = check_compile_fidelity(truth=truth, goal={"hazards": [{"kind": "water"}]}, scene={})
    with_bridge = check_compile_fidelity(
        truth=truth, goal={"hazards": [{"kind": "water"}, {"kind": "bridge"}]}, scene={}
    )
    assert without.passed
    assert not with_bridge.passed and with_bridge.failures == ("no_bridge",)


def test_every_public_truth_forbids_the_hazards_a_compile_must_not_add() -> None:
    from scenelab.paths import repo_root
    from scenelab.stage31.task_sets import load_task_set

    for name in ("C", "D"):
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{name}.json", validate_truth=True
        )
        for spec in task_set.tasks:
            absent = {
                element.element_id for element in spec.truth.required_elements if element.absent
            }
            assert absent, spec.task_id
            if spec.capability in {6, 7} and "bridge" not in spec.prompt.lower().replace(
                "no bridge", ""
            ):
                assert "no_protected_actor" in absent
