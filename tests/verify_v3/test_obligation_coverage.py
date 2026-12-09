"""Strict coverage (RC1 REQUIRE_COVERAGE) of the pins a sealed truth adds to a public one.

The 30 Oct rehearsal failed every sealed cell on ``obligation_unmeasured:capability``: each sealed
truth carries a ``/capability`` element and capabilities 5, 6 and 7 carry the cliff drop and the
initial shoreline gap, none of which the as-built view held.  No public truth has these elements, so
the tests below take the PUBLIC C truth of the capability and add the one element, which is exactly
the difference between a public and a sealed truth.  Each element has an honest build that passes
strict coverage and a build that drifted from the pinned value that must still fail.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.verify_v3.obligations import obligation_failures

ROOT = Path(__file__).resolve().parents[2]


def _public_truth(task_id: str) -> dict[str, Any]:
    document = json.loads((ROOT / "benchmarks" / "stage31" / "C.json").read_text(encoding="utf-8"))
    tasks = document["tasks"] if isinstance(document, dict) else document
    return next(task["truth"] for task in tasks if task["task_id"] == task_id)


def _with(truth: dict[str, Any], **element: Any) -> dict[str, Any]:
    full = {"absent": False, "kind": "parameter", "tolerance": None, **element}
    return {**truth, "required_elements": [*truth["required_elements"], full]}


def _strict(truth: dict[str, Any], *, goal: Any, scene: Any, manifest: Any) -> Any:
    return obligation_failures(
        truth=truth,
        goal=goal,
        scene=scene,
        manifest=manifest,
        telemetry=None,
        require_coverage=True,
    )


def _failures(result: Any) -> list[str]:
    return list(result.failures)


# ---- capability 5: a cliff 15 m ahead, dropping 15 m ---------------------------------------


def _cliff_hazard(drop: float = 15.0) -> dict[str, Any]:
    return {
        "kind": "cliff",
        "edge_start": {"x": -10.0, "z": 15.0},
        "edge_end": {"x": 10.0, "z": 15.0},
        "drop_m": drop,
    }


def _cliff_documents() -> tuple[dict[str, Any], dict[str, Any]]:
    goal = {
        "capability": 5,
        "hazards": [_cliff_hazard()],
        "command": {"distance_m": 30.0},
        "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
    }
    scene = {
        "capability": 5,
        "hazards": [_cliff_hazard()],
        "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
        "initial_gaps_m": {"cliff_gap_m": 15.0},
    }
    return goal, scene


def _cliff_manifest(*, drop: float = 15.0, spawn_z: float = 0.0) -> dict[str, Any]:
    return {
        "bodies": [{"id": "humanoid", "initial_position": [0.0, 0.9, spawn_z]}],
        "as_built": {
            "hazards": [
                {
                    "kind": "cliff",
                    "edge_start": [-10.0, 15.0],
                    "edge_end": [10.0, 15.0],
                    "drop_m": drop,
                }
            ],
            "goal_point": [0.0, 30.0],
        },
    }


CAPABILITY_5 = {"element_id": "capability", "pointer": "/capability", "value": 5}
CLIFF_DROP = {"element_id": "cliff_drop", "pointer": "/hazards/0/drop_m", "value": 15.0}
CLIFF_GAP = {
    "element_id": "cliff_gap",
    "pointer": "/initial_gaps_m/cliff_gap_m",
    "value": 15.0,
    "tolerance": 1.0,
}


def test_the_public_c5_truth_is_strictly_covered_before_any_sealed_element_is_added() -> None:
    goal, scene = _cliff_documents()
    result = _strict(_public_truth("s31-c5"), goal=goal, scene=scene, manifest=_cliff_manifest())
    assert result.passed, result.failures
    assert result.unmeasured == ()


def test_a_capability_element_is_a_document_identity_and_needs_no_built_counterpart() -> None:
    goal, scene = _cliff_documents()
    truth = _with(_public_truth("s31-c5"), **CAPABILITY_5)
    result = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert result.passed, result.failures
    assert result.unmeasured == ()
    assert "capability" in result.checked


@pytest.mark.parametrize("document", ["goal", "scene"])
def test_a_document_whose_capability_differs_from_the_pin_still_fails(document: str) -> None:
    goal, scene = _cliff_documents()
    {"goal": goal, "scene": scene}[document]["capability"] = 6
    truth = _with(_public_truth("s31-c5"), **CAPABILITY_5)
    result = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert f"obligation_{document}:capability:6.0!=5.0" in _failures(result)


def test_a_scene_that_does_not_state_its_capability_is_not_silently_accepted() -> None:
    goal, scene = _cliff_documents()
    del scene["capability"]
    truth = _with(_public_truth("s31-c5"), **CAPABILITY_5)
    result = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert "obligation_identity_missing:capability" in _failures(result)


def test_only_the_exact_capability_pointer_is_an_identity() -> None:
    goal, scene = _cliff_documents()
    truth = _with(
        _public_truth("s31-c5"),
        element_id="capability_x",
        pointer="/capability_x",
        value=5,
    )
    result = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert "obligation_unmeasured:capability_x" in _failures(result)


def test_a_pinned_cliff_drop_is_measured_from_the_built_cliff() -> None:
    goal, scene = _cliff_documents()
    truth = _with(_public_truth("s31-c5"), **CLIFF_DROP)
    honest = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert honest.passed, honest.failures
    assert honest.unmeasured == ()


@pytest.mark.parametrize("built", [12.0, 18.0])
def test_a_cliff_built_with_another_drop_than_pinned_fails_either_way(built: float) -> None:
    goal, scene = _cliff_documents()
    truth = _with(_public_truth("s31-c5"), **CLIFF_DROP)
    result = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest(drop=built))
    assert f"obligation_as_built:cliff_drop:{built:.4f}!=15.0" in _failures(result)


def test_a_cliff_drop_the_build_did_not_record_is_not_silently_accepted() -> None:
    goal, scene = _cliff_documents()
    manifest = _cliff_manifest()
    del manifest["as_built"]["hazards"][0]["drop_m"]
    truth = _with(_public_truth("s31-c5"), **CLIFF_DROP)
    result = _strict(truth, goal=goal, scene=scene, manifest=manifest)
    assert "obligation_unmeasured:cliff_drop" in _failures(result)


def test_a_cliff_drop_drifted_in_the_scene_alone_fails() -> None:
    goal, scene = _cliff_documents()
    scene["hazards"][0]["drop_m"] = 19.0
    truth = _with(_public_truth("s31-c5"), **CLIFF_DROP)
    result = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert "obligation_scene:cliff_drop:19.0!=15.0" in _failures(result)


def test_the_initial_cliff_gap_is_the_distance_from_the_built_start_to_the_built_edge() -> None:
    goal, scene = _cliff_documents()
    truth = _with(_public_truth("s31-c5"), **CLIFF_GAP)
    honest = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest())
    assert honest.passed, honest.failures
    assert honest.unmeasured == ()
    # Built 6 m nearer the edge than the scene states: the declared 15 m gap is not the built one.
    nearer = _strict(truth, goal=goal, scene=scene, manifest=_cliff_manifest(spawn_z=6.0))
    assert any(f.startswith("obligation_as_built:cliff_gap:9.0000") for f in nearer.failures)


# ---- capabilities 6 and 7: a lake whose near shore is 18 m ahead ----------------------------


def _water(near: float = 18.0) -> dict[str, Any]:
    return {
        "kind": "water",
        "polygon": [
            {"x": -10.0, "z": near},
            {"x": 10.0, "z": near},
            {"x": 10.0, "z": near + 10.0},
            {"x": -10.0, "z": near + 10.0},
        ],
        "depth_m": 4.0,
    }


def _lake_documents(capability: int, kind: str) -> tuple[dict[str, Any], dict[str, Any]]:
    actor = {"actor_id": kind, "actor_kind": kind}
    goal = {
        "capability": capability,
        "hazards": [_water()],
        "command": {"distance_m": 30.0},
        "actors": [actor],
    }
    scene = {
        "capability": capability,
        "hazards": [_water()],
        "actors": [actor],
        "initial_gaps_m": {"shoreline_gap_m": 18.0},
    }
    return goal, scene


def _lake_manifest(
    kind: str, *, near: float = 18.0, spawn: tuple[float, float, float] = (0.0, 0.9, 0.0)
) -> dict[str, Any]:
    return {
        "bodies": [{"id": kind, "initial_position": list(spawn)}],
        "as_built": {
            "hazards": [
                {
                    "kind": "water",
                    "polygon": [
                        [-10.0, near],
                        [10.0, near],
                        [10.0, near + 10.0],
                        [-10.0, near + 10.0],
                    ],
                    "depth_m": 4.0,
                }
            ],
            "goal_point": [0.0, 30.0],
        },
    }


SHORELINE_GAP = {
    "element_id": "shoreline_gap",
    "pointer": "/initial_gaps_m/shoreline_gap_m",
    "value": 18.0,
    "tolerance": 1.0,
}
LAKES = [("s31-c6", 6, "humanoid"), ("s31-c7", 7, "jackal")]


@pytest.mark.parametrize(("task", "capability", "kind"), LAKES)
def test_the_public_lake_truths_are_strictly_covered_without_the_sealed_gap(
    task: str, capability: int, kind: str
) -> None:
    goal, scene = _lake_documents(capability, kind)
    result = _strict(_public_truth(task), goal=goal, scene=scene, manifest=_lake_manifest(kind))
    assert result.passed, result.failures


@pytest.mark.parametrize(("task", "capability", "kind"), LAKES)
def test_the_initial_shoreline_gap_is_measured_from_the_built_start_to_the_built_water(
    task: str, capability: int, kind: str
) -> None:
    goal, scene = _lake_documents(capability, kind)
    truth = _with(_public_truth(task), **SHORELINE_GAP)
    result = _strict(truth, goal=goal, scene=scene, manifest=_lake_manifest(kind))
    assert result.passed, result.failures
    assert result.unmeasured == ()


@pytest.mark.parametrize(("task", "capability", "kind"), LAKES)
def test_an_actor_built_closer_to_the_water_than_the_scene_states_fails(
    task: str, capability: int, kind: str
) -> None:
    goal, scene = _lake_documents(capability, kind)
    truth = _with(_public_truth(task), **SHORELINE_GAP)
    manifest = _lake_manifest(kind, spawn=(0.0, 0.9, 6.0))
    result = _strict(truth, goal=goal, scene=scene, manifest=manifest)
    assert any(f.startswith("obligation_as_built:shoreline_gap:12.0000") for f in result.failures)


@pytest.mark.parametrize(("task", "capability", "kind"), LAKES)
def test_water_built_nearer_than_the_scene_states_fails(
    task: str, capability: int, kind: str
) -> None:
    goal, scene = _lake_documents(capability, kind)
    truth = _with(_public_truth(task), **SHORELINE_GAP)
    result = _strict(truth, goal=goal, scene=scene, manifest=_lake_manifest(kind, near=12.0))
    assert any(f.startswith("obligation_as_built:shoreline_gap:12.0000") for f in result.failures)


@pytest.mark.parametrize(("task", "capability", "kind"), LAKES)
def test_a_start_inside_the_built_water_has_a_zero_gap_and_fails(
    task: str, capability: int, kind: str
) -> None:
    goal, scene = _lake_documents(capability, kind)
    truth = _with(_public_truth(task), **SHORELINE_GAP)
    manifest = _lake_manifest(kind, spawn=(0.0, 0.9, 20.0))
    result = _strict(truth, goal=goal, scene=scene, manifest=manifest)
    assert any(f.startswith("obligation_as_built:shoreline_gap:0.0000") for f in result.failures)


def test_a_shoreline_gap_stated_differently_by_the_scene_fails() -> None:
    goal, scene = _lake_documents(6, "humanoid")
    scene["initial_gaps_m"]["shoreline_gap_m"] = 30.0
    truth = _with(_public_truth("s31-c6"), **SHORELINE_GAP)
    result = _strict(truth, goal=goal, scene=scene, manifest=_lake_manifest("humanoid"))
    assert "obligation_scene:shoreline_gap:30.0!=18.0" in _failures(result)


def test_a_build_with_no_start_pose_leaves_the_gap_unmeasured_and_fails_strictly() -> None:
    goal, scene = _lake_documents(6, "humanoid")
    manifest = _lake_manifest("humanoid")
    manifest["bodies"] = []
    truth = _with(_public_truth("s31-c6"), **SHORELINE_GAP)
    result = _strict(truth, goal=goal, scene=scene, manifest=manifest)
    assert "obligation_unmeasured:shoreline_gap" in _failures(result)


# ---- capability 6 with a bridge: hazard 0 is the lake, hazard 1 the bridge ------------------


def _bridge(width: float = 1.2) -> dict[str, Any]:
    return {"kind": "bridge", "width_m": width, "from_z": 17.0, "to_z": 29.0}


def _bridge_documents(width: float = 1.2) -> tuple[dict[str, Any], dict[str, Any]]:
    goal, scene = _lake_documents(6, "humanoid")
    goal["hazards"] = [_water(), _bridge(width)]
    scene["hazards"] = [_water(), _bridge(width)]
    return goal, scene


def _bridge_manifest(width: float | None = 1.2, *, bridge_first: bool = False) -> dict[str, Any]:
    manifest = _lake_manifest("humanoid")
    if width is not None:
        deck = {"kind": "bridge", "width_m": width}
        hazards = manifest["as_built"]["hazards"]
        manifest["as_built"]["hazards"] = [deck, *hazards] if bridge_first else [*hazards, deck]
    return manifest


BRIDGE_WIDTH = {
    "element_id": "bridge_width",
    "pointer": "/hazards/1/width_m",
    "value": 1.2,
    "tolerance": 0.1,
}


def test_a_bridge_width_pin_at_hazard_index_one_is_measured_from_the_built_deck() -> None:
    goal, scene = _bridge_documents()
    truth = _with(_public_truth("s31-c6"), **BRIDGE_WIDTH)
    result = _strict(truth, goal=goal, scene=scene, manifest=_bridge_manifest())
    assert result.passed, result.failures
    assert result.unmeasured == ()
    assert "bridge_width" in result.checked


def test_the_built_bridge_is_found_by_kind_whatever_order_the_manifest_lists_it() -> None:
    goal, scene = _bridge_documents()
    truth = _with(_public_truth("s31-c6"), **BRIDGE_WIDTH)
    result = _strict(truth, goal=goal, scene=scene, manifest=_bridge_manifest(bridge_first=True))
    assert result.passed, result.failures


def test_a_bridge_built_narrower_than_pinned_fails() -> None:
    goal, scene = _bridge_documents()
    truth = _with(_public_truth("s31-c6"), **BRIDGE_WIDTH)
    result = _strict(truth, goal=goal, scene=scene, manifest=_bridge_manifest(width=0.8))
    assert any(f.startswith("obligation_as_built:bridge_width:0.8000") for f in result.failures)


def test_a_bridge_the_build_does_not_contain_is_not_silently_accepted() -> None:
    goal, scene = _bridge_documents()
    truth = _with(_public_truth("s31-c6"), **BRIDGE_WIDTH)
    result = _strict(truth, goal=goal, scene=scene, manifest=_bridge_manifest(width=None))
    assert "obligation_unmeasured:bridge_width" in _failures(result)


def test_a_scene_bridge_of_another_width_than_the_goal_fails() -> None:
    goal, scene = _bridge_documents()
    scene["hazards"][1]["width_m"] = 0.8
    truth = _with(_public_truth("s31-c6"), **BRIDGE_WIDTH)
    result = _strict(truth, goal=goal, scene=scene, manifest=_bridge_manifest())
    assert any(f.startswith("goal_scene_hazard:1/width_m") for f in result.failures)
    assert any(f.startswith("obligation_scene:bridge_width") for f in result.failures)
