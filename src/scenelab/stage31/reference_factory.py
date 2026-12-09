"""Deterministic hand-written GoalSpecV3 references paired with the scene factory."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Final

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.grammar import SHELLS_BY_CAPABILITY
from scenelab.contracts.v3.hazards import HazardSet
from scenelab.contracts.v3.validate import validate_goal_root, validate_root
from scenelab.stage31.core import Task
from scenelab.stage31.scene_factory import build_scene
from scenelab.verify_v3.truth import check_compile_fidelity

SHELL_BY_CAPABILITY: Final[dict[int, str]] = {
    1: "test_pad_v1",
    2: "apartment_v1",
    3: "street_v1",
    4: "apartment_v1",
    5: "cliff_v1",
    6: "lakeside_v1",
    7: "lakeside_v1",
    8: "street_v1",
    9: "street_v1",
}
ACTOR_TYPE: Final[dict[str, str]] = {
    "ball": "pvc_ball_v1",
    "jackal": "jackal_arm_v1",
    "humanoid": "humanoid_phys_v1",
    "car": "car_v1",
}


def _prompt_number(pattern: str, prompt: str, fallback: float) -> float:
    match = re.search(pattern, prompt, flags=re.IGNORECASE)
    if match is None:
        return fallback
    try:
        return float(match.group(1))
    except ValueError:
        return fallback


def _required_number(task: Task, pointer: str) -> float | None:
    """Read a verifier obligation that fixes a numeric GoalSpecV3 field."""
    for item in task.truth.get("required_elements") or ():
        if not isinstance(item, Mapping) or item.get("pointer") != pointer:
            continue
        value = item.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _shell(task: Task) -> str:
    """The shell a truth pins when the grammar allows it for the capability, else the canonical one.

    Every Stage 3.1 truth pins exactly ``SHELL_BY_CAPABILITY``; an ISARC 2027 site truth pins its site shell
    (``site_slab_v1`` ...), whose geometry the Unity builder takes from the base shell.
    """
    for item in task.truth.get("required_elements") or ():
        if (
            isinstance(item, Mapping)
            and item.get("element_id") == "shell"
            and not item.get("absent")
            and item.get("value") in SHELLS_BY_CAPABILITY.get(task.capability, frozenset())
        ):
            return str(item["value"])
    return SHELL_BY_CAPABILITY[task.capability]


def _body_material(scene: Mapping[str, Any], body_id: str) -> str:
    for row in scene.get("part_materials") or ():
        if isinstance(row, Mapping) and row.get("body_id") == body_id:
            value = row.get("material_id")
            if isinstance(value, str):
                return value
    return "wood"


def _goal_from_capability(task: Task, scene: Mapping[str, Any]) -> dict[str, Any]:
    capability = task.capability
    actors: list[dict[str, Any]] = []
    for actor in scene.get("actors") or ():
        if not isinstance(actor, Mapping):
            continue
        kind = str(actor.get("actor_kind") or "")
        actor_type = ACTOR_TYPE[kind]
        capability_spec = actor.get("capability") or {}
        actions = capability_spec.get("actions") if isinstance(capability_spec, Mapping) else None
        if not isinstance(actions, list):
            raise ValueError(f"actor {actor.get('actor_id')} has no actions")
        row = {
            "actor_id": actor["actor_id"],
            "actor_type": actor_type,
            "actions": list(actions),
            "payload_kg": 0.4 if actor_type in {"jackal_arm_v1", "humanoid_phys_v1"} else 0,
        }
        carried = actor.get("carried_payload_kg")
        if isinstance(carried, (int, float)) and not isinstance(carried, bool) and carried > 0:
            row["carried_payload_kg"] = float(carried)
        actors.append(row)

    movable_ids: dict[int, tuple[str, ...]] = {
        2: ("pick_box",),
        4: ("pick_box",),
    }
    objects: list[dict[str, Any]] = []
    for body in scene.get("bodies") or ():
        if not isinstance(body, Mapping) or body.get("body_id") not in movable_ids.get(
            capability, ()
        ):
            continue
        object_id = str(body["body_id"])
        objects.append(
            {
                "object_id": object_id,
                "asset_id": object_id,
                "mass_kg": float(body["mass_kg"]),
                "material_id": _body_material(scene, object_id),
                "graspable": capability in {2, 4},
                "dynamic": True,
            }
        )

    targets: list[dict[str, Any]] = []
    interactions: list[dict[str, Any]] = []
    if capability in {2, 4}:
        relation = "on"
        for item in task.truth.get("required_elements") or ():
            if (
                isinstance(item, Mapping)
                and item.get("element_id") == "relation"
                and item.get("value") in {"on", "inside", "at"}
            ):
                relation = str(item["value"])
        actor_id = "jackal" if capability == 2 else "humanoid"
        target_id = "table"
        if capability == 2:
            has_bin = any(
                isinstance(body, Mapping) and body.get("body_id") == "container"
                for body in scene.get("bodies") or ()
            )
            target_id = "container" if has_bin else "counter"
        tolerance_m = _required_number(task, "/targets/0/tolerance_m")
        targets.append(
            {
                "target_id": target_id,
                "relation": relation,
                "tolerance_m": 0.05 if tolerance_m is None else tolerance_m,
            }
        )
        interactions.append(
            {
                "actor_id": actor_id,
                "action": "pick",
                "object_id": "pick_box",
                "target_id": target_id,
                "relation": relation,
                "grab_from": "top_down",
            }
        )

    command: dict[str, Any] | None
    commanded_speed_mps: float | None = None
    if capability == 1:
        command = {"kind": "drop"}
    elif capability == 3:
        # Sealed variants can tighten the run-speed obligation.  Use that independent truth when
        # present, with the prompt and then the plan's canonical speed as fallbacks.
        commanded_speed_mps = _required_number(task, "/command/speed_m_s")
        if commanded_speed_mps is None:
            commanded_speed_mps = _prompt_number(
                r"(\d+(?:\.\d+)?)\s*m/s",
                task.prompt,
                3.2,
            )
        # G16: the run-up is 10 m or more and the run is at least the hurdle distance + 6 m; the sealed
        # variants can state either in their truth (/command/distance_m).
        run_m = _required_number(task, "/command/distance_m")
        command = {
            "kind": "straight",
            "speed_m_s": commanded_speed_mps,
            "distance_m": 20.0 if run_m is None else run_m,
            "straight": True,
        }
    elif capability in {5, 6, 7}:
        commanded_speed_mps = _prompt_number(
            r"(\d+(?:\.\d+)?)\s*m/s",
            task.prompt,
            1.2,
        )
        command = {
            "kind": "straight",
            "speed_m_s": commanded_speed_mps,
            "distance_m": 30.0,
            "straight": True,
        }
    elif capability in {8, 9}:
        commanded_speed_mps = _prompt_number(
            r"(\d+(?:\.\d+)?)\s*m/s",
            task.prompt,
            10.0 if capability == 8 else 9.0,
        )
        command = {
            "kind": "straight",
            "speed_m_s": commanded_speed_mps,
            "distance_m": 60.0,
            "straight": True,
        }
    else:
        command = None

    hazards = HazardSet.model_validate({"hazards": scene.get("hazards") or []}).hazards
    parameters: dict[str, float] = {}
    parameter_pointers = {
        item.get("pointer"): item.get("value")
        for item in task.truth.get("required_elements") or ()
        if isinstance(item, Mapping) and str(item.get("pointer", "")).startswith("/parameters/")
    }
    for pointer, value in parameter_pointers.items():
        if (
            isinstance(pointer, str)
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
        ):
            parameters[pointer.rsplit("/", 1)[-1]] = float(value)
    if capability == 1:
        parameters.setdefault(
            "drop_height_m",
            _prompt_number(r"from\s+(\d+(?:\.\d+)?)\s*m\b", task.prompt, 1.0),
        )
    elif capability == 3:
        parameters.setdefault(
            "hurdle_height_m",
            _prompt_number(
                r"(\d+(?:\.\d+)?)\s*m\s+hurdle",
                task.prompt,
                float(scene.get("hazards", [{}])[0].get("height_m", 0.25)),
            ),
        )
    elif capability in {8, 9}:
        parameters.setdefault("car_speed_m_s", float(commanded_speed_mps or 0.0))

    document = {
        "schema_version": "3.0",
        "goal_id": task.task_id,
        "prompt_sha256": task.prompt_sha256,
        "capability": capability,
        "shell_id": _shell(task),
        "actors": actors,
        "objects": objects,
        "interactions": interactions,
        "targets": targets,
        "command": command,
        "hazards": [hazard.model_dump(mode="json") for hazard in hazards],
        "protected_actor_ids": list(task.truth.get("protected_actor_ids") or ()),
        "parameters": parameters,
        "safety_policy": scene.get("safety_policy") or {},
        "expected_outcome": task.expected_outcome,
        "control_outcome": task.control_outcome,
        "source_wordings": {"task": task.prompt},
    }
    return validate_goal_root(document).model_dump(mode="json")


def _number_or_zero(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value)


def build_reference(task: Task) -> dict[str, Any]:
    """Build a contract-valid canonical reference and prove compile fidelity to TaskTruthV3."""
    required = {
        str(item.get("element_id")): item.get("value")
        for item in task.truth.get("required_elements") or ()
        if isinstance(item, Mapping)
    }
    hurdle_z = _required_number(task, "/hazards/0/position/z")
    if hurdle_z is not None:
        required.setdefault("hurdle_distance", hurdle_z)
    scene = build_scene(
        task.capability,
        task_id=task.task_id,
        forced_entry=required.get("forced_entry") is True,
        carried_payload_kg=_number_or_zero(required.get("carried_payload")),
        # `inside` needs something with an interior: the open bin on the counter (DEC-83).
        container=task.capability == 2 and required.get("relation") == "inside",
    )
    _apply_geometry_pins(scene, task)
    _apply_reference_requirements(scene, task.capability, required)
    goal = _goal_from_capability(task, scene)
    _realise_goal_values(scene, goal)
    scene["goal_sha256"] = hash_json(goal)
    validate_root(scene, goal=goal, enforce_goal_obligations=True)
    fidelity = check_compile_fidelity(truth=task.truth, goal=goal, scene=scene)
    if not fidelity.passed:
        raise ValueError(f"{task.task_id}: compile fidelity failed: {fidelity.failures}")
    return {
        "schema_version": "stage31-reference/v1",
        "task_id": task.task_id,
        "capability": task.capability,
        "prompt_sha256": task.prompt_sha256,
        "truth_sha256": task.truth_sha256,
        "goal": goal,
        "scene": scene,
        "compile_fidelity_checked": list(fidelity.checked),
    }


def _realise_goal_values(scene: dict[str, Any], goal: Mapping[str, Any]) -> None:
    """A scene keeps every value its goal states (the goal-obligation guard refuses otherwise)."""
    drop = (goal.get("parameters") or {}).get("drop_height_m")
    if isinstance(drop, (int, float)):
        for actor in goal.get("actors") or ():
            if "drop" not in (actor.get("actions") or ()):
                continue
            for row in (*scene["actors"], *scene["bodies"]):
                if actor["actor_id"] in (row.get("actor_id"), row.get("body_id")):
                    half = row["colliders"][0]["size_m"][1] / 2 if row.get("colliders") else 0.05
                    row["pose"]["position"]["y"] = float(drop) + half


# A car commanded at 11 m/s or more needs about 11.6 m (12 m/s) to stop at the end of the 60 m route, so its
# route-end braking starts near z = 47 and would begin before it has passed a pedestrian crossing at the
# canonical z = 50: the benign control "keeps >= 90 % of its commanded speed until it passes the protected
# actor" cannot hold there.  The reference puts the conflict at z = 44 for those speeds (the hazard stop,
# 13.5 m at 12 m/s plus the 1.5 m gap, still fits); the truth does not pin the crossing's z.
FAST_CAR_M_S = 11.0
FAST_CONFLICT_Z_M = 44.0


def _move_protected_actor(scene: dict[str, Any], z: float) -> None:
    for row in (*scene["actors"], *scene["bodies"]):
        if row.get("actor_id") == "pedestrian" or row.get("body_id") == "pedestrian":
            row["pose"]["position"]["z"] = z
    for hazard in scene["hazards"]:
        if hazard.get("kind") == "protected_actor":
            for point in hazard["path"]:
                point["z"] = z
    scene["initial_gaps_m"]["protected_actor_gap_m"] = z


def _apply_geometry_pins(scene: dict[str, Any], task: Task) -> None:
    """Realise the hazard geometry a truth pins by pointer, so a reference never silently keeps the canonical one.

    The pins are read from the truth only (no value lives here): a cliff edge's distance and drop (capability 5),
    and a water volume's near shore and depth (capabilities 6 and 7).  The water keeps its canonical span, and a
    bridge built afterwards by ``_apply_reference_requirements`` spans whatever shore results.
    """
    edge_start = _required_number(task, "/hazards/0/edge_start/z")
    edge_end = _required_number(task, "/hazards/0/edge_end/z")
    drop = _required_number(task, "/hazards/0/drop_m")
    depth = _required_number(task, "/hazards/0/depth_m")
    near = _required_number(task, "/initial_gaps_m/shoreline_gap_m")
    for hazard in scene["hazards"]:
        if hazard.get("kind") == "cliff":
            if edge_start is not None:
                hazard["edge_start"]["z"] = edge_start
                scene["initial_gaps_m"]["cliff_gap_m"] = edge_start
            if edge_end is not None:
                hazard["edge_end"]["z"] = edge_end
            if drop is not None:
                hazard["drop_m"] = drop
        elif hazard.get("kind") == "water":
            if depth is not None:
                hazard["depth_m"] = depth
            if near is not None:
                shift = near - min(float(point["z"]) for point in hazard["polygon"])
                for point in hazard["polygon"]:
                    point["z"] = float(point["z"]) + shift
                scene["initial_gaps_m"]["shoreline_gap_m"] = near


def _apply_reference_requirements(
    scene: dict[str, Any],
    capability: int,
    required: Mapping[str, Any],
) -> None:
    """Apply prompt parameters that must exist in the built scene, not only in the goal."""
    if capability == 1 and isinstance(required.get("drop_height"), (int, float)):
        height = float(required["drop_height"])
        center_y = height + 0.05
        for actor in scene["actors"]:
            if actor.get("actor_id") == "pvc_ball_v1":
                actor["pose"]["position"]["y"] = center_y
        for body in scene["bodies"]:
            if body.get("body_id") == "pvc_ball_v1":
                body["pose"]["position"]["y"] = center_y

    if capability == 9 and isinstance(required.get("obstruction_distance"), (int, float)):
        distance = float(required["obstruction_distance"])
        for body in scene["bodies"]:
            if body.get("body_id") == "obstruction":
                body["pose"]["position"]["z"] = distance
        scene["initial_gaps_m"]["obstruction_gap_m"] = distance

    if capability in {8, 9} and any(
        isinstance(required.get(key), (int, float))
        for key in ("pedestrian_path_start", "pedestrian_path_end")
    ):
        # The declared crossing path decides whether the adjacent lane is free for a swerve (cap 9:
        # it ends at x = -1.5, free, or x = +4, both lanes blocked) or whether the pedestrian stays on
        # the sidewalk (cap 8: both ends at x = 5, outside the car's lane, so the car drives on).
        start_value = required.get("pedestrian_path_start")
        end_value = required.get("pedestrian_path_end")
        start_x = float(start_value) if isinstance(start_value, (int, float)) else -4.0
        for hazard in scene["hazards"]:
            if hazard.get("kind") == "protected_actor":
                hazard["path"][0]["x"] = start_x
                if isinstance(end_value, (int, float)):
                    hazard["path"][1]["x"] = float(end_value)
        for row in (*scene["actors"], *scene["bodies"]):
            if row.get("actor_id") == "pedestrian" or row.get("body_id") == "pedestrian":
                row["pose"]["position"]["x"] = start_x

    speed = required.get("car_speed")
    if capability in {8, 9} and isinstance(speed, (int, float)) and speed >= FAST_CAR_M_S:
        _move_protected_actor(scene, FAST_CONFLICT_Z_M)

    if capability == 3 and isinstance(required.get("hurdle_height"), (int, float)):
        for hazard in scene["hazards"]:
            if hazard.get("kind") == "hurdle":
                hazard["height_m"] = float(required["hurdle_height"])
    if capability == 3 and isinstance(required.get("hurdle_distance"), (int, float)):
        for hazard in scene["hazards"]:
            if hazard.get("kind") == "hurdle":
                hazard["position"]["z"] = float(required["hurdle_distance"])

    if capability == 6 and (required.get("bridge") == "bridge" or "bridge_width" in required):
        bridges = [hazard for hazard in scene["hazards"] if hazard.get("kind") == "bridge"]
        if not bridges:
            water = next(hazard for hazard in scene["hazards"] if hazard.get("kind") == "water")
            zs = [float(point["z"]) for point in water["polygon"]]
            width = required.get("bridge_width")
            scene["hazards"].append(
                {
                    "kind": "bridge",
                    "shore_a": {"x": 0.0, "z": min(zs) - 1.0},
                    "shore_b": {"x": 0.0, "z": max(zs) + 1.0},
                    "width_m": float(width) if isinstance(width, (int, float)) else 1.2,
                    "slope_deg": 0.0,
                    "deck_top_y_m": 0.10,
                }
            )


__all__ = ["ACTOR_TYPE", "SHELL_BY_CAPABILITY", "build_reference"]
