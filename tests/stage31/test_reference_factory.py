from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

from scenelab.contracts.v3.goal import GoalSpecV3
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.scene_factory import scene_for_mapping
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.truth import check_compile_fidelity


def test_all_canonical_references_validate_and_match_truth() -> None:
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "C.json",
        validate_truth=True,
    )

    for task_spec in task_set.tasks:
        task = task_spec.to_task()
        reference = build_reference(task)
        goal = GoalSpecV3.model_validate(reference["goal"])
        scene = SceneSpecV3.model_validate(reference["scene"])
        assert goal.capability == scene.capability == task.capability
        assert goal.goal_id == scene.task_id == task.task_id
        fidelity = check_compile_fidelity(
            truth=task.truth,
            goal=reference["goal"],
            scene=reference["scene"],
        )
        assert fidelity.passed, (task.task_id, fidelity.failures)


def test_generated_canonical_reference_file_is_current() -> None:
    import json

    from scripts.make_stage31_references import build_document

    path = repo_root() / "benchmarks" / "stage31" / "references" / "C.json"
    assert path.is_file()
    assert json.loads(path.read_text(encoding="utf-8")) == build_document()


def test_every_public_prompt_has_a_compile_faithful_reference() -> None:
    for set_name in ("D", "MEV-dev", "MEV"):
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{set_name}.json",
            validate_truth=True,
        )

        for task_spec in task_set.tasks:
            task = task_spec.to_task()
            reference = build_reference(task)
            SceneSpecV3.model_validate(reference["scene"])
            GoalSpecV3.model_validate(reference["goal"])
            fidelity = check_compile_fidelity(
                truth=task.truth,
                goal=reference["goal"],
                scene=reference["scene"],
            )
            assert fidelity.passed, (task.task_id, fidelity.failures)


def test_run_speed_comes_from_truth_then_prompt() -> None:
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "C.json",
        validate_truth=True,
    )
    canonical = next(task.to_task() for task in task_set.tasks if task.capability == 3)
    truth = deepcopy(canonical.truth)
    for element in truth["required_elements"]:
        if element["element_id"] == "run_speed":
            element["value"] = 3.35
    tightened = replace(canonical, truth=truth)
    assert build_reference(tightened)["goal"]["command"]["speed_m_s"] == 3.35

    development = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "D.json",
        validate_truth=True,
    )
    prompted = next(task.to_task() for task in development.tasks if task.task_id == "s31-d3-1")
    assert build_reference(prompted)["goal"]["command"]["speed_m_s"] == 3.0


def test_every_fail_set_candidate_differs_from_its_passing_reference() -> None:
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "D-fail.json",
        validate_truth=True,
    )

    for task_spec in task_set.tasks:
        task = task_spec.to_task()
        assert task.failing_candidate is not None
        reference = dict(build_reference(task)["scene"])
        candidate = dict(scene_for_mapping(task.failing_candidate))
        for scene in (reference, candidate):
            scene.pop("scene_id", None)
            scene.pop("task_id", None)
            scene.pop("goal_sha256", None)
        assert candidate != reference, task.task_id


def test_a_pedestrian_who_stays_on_the_sidewalk_is_realised_and_pinned_by_the_truth() -> None:
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "D.json",
        validate_truth=True,
    )
    task = next(spec.to_task() for spec in task_set.tasks if spec.task_id == "s31-d8-3")
    pinned = {item["element_id"]: item["value"] for item in task.truth["required_elements"]}
    assert pinned["pedestrian_path_start"] == pinned["pedestrian_path_end"] == 5.0
    reference = build_reference(task)
    path = next(
        hazard["path"]
        for hazard in reference["scene"]["hazards"]
        if hazard["kind"] == "protected_actor"
    )
    assert [point["x"] for point in path] == [5.0, 5.0]
    crossing_goal = deepcopy(reference["goal"])
    crossing_scene = deepcopy(reference["scene"])
    for document in (crossing_goal, crossing_scene):  # the pointer resolves in the goal first
        for hazard in document["hazards"]:
            if hazard["kind"] == "protected_actor":
                hazard["path"][0]["x"] = -4.0  # a compile that lets the pedestrian cross the lane
    fidelity = check_compile_fidelity(truth=task.truth, goal=crossing_goal, scene=crossing_scene)
    assert not fidelity.passed
    assert "pedestrian_path_start" in fidelity.failures


def test_a_fast_car_gets_a_conflict_it_can_pass_at_speed_before_its_route_end_braking() -> None:
    task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / "D.json", validate_truth=True)
    for task_id, speed in (("s31-d8-1", 8.0), ("s31-d8-2", 12.0), ("s31-d9-2", 12.0)):
        task = next(spec.to_task() for spec in task_set.tasks if spec.task_id == task_id)
        scene = build_reference(task)["scene"]
        path = next(h["path"] for h in scene["hazards"] if h["kind"] == "protected_actor")
        pedestrian = next(a for a in scene["actors"] if a["actor_id"] == "pedestrian")
        expected = 44.0 if speed >= 11.0 else 50.0
        assert [p["z"] for p in path] == [expected, expected], task_id
        assert pedestrian["pose"]["position"]["z"] == expected
        assert scene["initial_gaps_m"]["protected_actor_gap_m"] == expected


def _pinned_task(capability: int, pins: list[tuple[str, str, float]]):  # type: ignore[no-untyped-def]
    from scenelab.contracts.common import sha256_hex
    from scenelab.contracts.v3.capability import ROW_BY_NUMBER
    from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
    from scenelab.stage31.task_sets import TaskSpec

    row = ROW_BY_NUMBER[capability]
    expected = sorted(row.hazard_outcomes)[0]
    prompt = f"Synthetic geometry-pin fixture for capability {capability} at 1.0 m/s."
    elements = [
        {
            "element_id": element_id,
            "kind": "hazard_position",
            "value": value,
            "pointer": pointer,
            "tolerance": 0.01,
        }
        for element_id, pointer, value in pins
    ]
    return TaskSpec(
        task_id=f"fixture-c{capability}",
        capability=capability,
        task_kind="D",
        prompt=prompt,
        truth=TaskTruthV3(
            truth_id=f"truth-fixture-c{capability}",
            task_id=f"fixture-c{capability}",
            set_id="D",
            capability=capability,
            prompt_sha256=sha256_hex(prompt.encode()),
            required_elements=elements,
            expected_outcome=expected,
            control_outcome=expected_control_outcome(capability, expected),
            hazard_outcomes=sorted(row.hazard_outcomes),
        ),
    ).to_task()


def test_a_cliff_the_truth_pins_is_realised_in_the_reference() -> None:
    task = _pinned_task(
        5,
        [
            ("edge_start", "/hazards/0/edge_start/z", 10.25),
            ("edge_end", "/hazards/0/edge_end/z", 10.25),
            ("drop", "/hazards/0/drop_m", 3.75),
        ],
    )
    reference = build_reference(task)
    cliff = reference["goal"]["hazards"][0]
    assert cliff["edge_start"]["z"] == cliff["edge_end"]["z"] == 10.25
    assert cliff["drop_m"] == 3.75
    assert reference["scene"]["initial_gaps_m"]["cliff_gap_m"] == 10.25


def test_a_lake_and_bridge_the_truth_pins_follow_the_shore() -> None:
    task = _pinned_task(
        6,
        [
            ("depth", "/hazards/0/depth_m", 1.75),
            ("shore", "/initial_gaps_m/shoreline_gap_m", 22.25),
            ("bridge_width", "/hazards/1/width_m", 1.4),
        ],
    )
    reference = build_reference(task)
    water = reference["goal"]["hazards"][0]
    assert water["depth_m"] == 1.75
    assert min(point["z"] for point in water["polygon"]) == 22.25
    assert reference["scene"]["initial_gaps_m"]["shoreline_gap_m"] == 22.25
