"""Goal-bound obligations: values a built scene must keep equal to the GoalSpecV3 that asked for them.

A scene realises numbers the goal states (a drop height, a hurdle's size, a cliff edge, a commanded
speed, a payload, a protected actor's path).  The planner and the evolution step may change anything
else, but not these: a repair that "fixes" a failing check by moving a goal-bound value answers a
different question.  ``goal_obligation_problems`` lists every such difference beyond tolerance, so
validation can refuse the candidate before a Unity run and hand the list back as feedback.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from scenelab.contracts.errors import FieldError, SpecInvalidError

TOLERANCE_M: Final = 0.05
FINE_TOLERANCE_M: Final = 0.01  # sizes: a hurdle's height, depth and width
FINE_KEYS: Final = frozenset({"height_m", "depth_m", "width_m"})
MASS_TOLERANCE_KG: Final = 0.01
MAX_LISTED: Final = 6
_MOVING = frozenset({"drive", "run", "walk"})


class GoalObligationError(SpecInvalidError):
    """The scene differs from a value the goal states; ``problems`` names each difference."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        listed = list(self.problems[:MAX_LISTED])
        if len(self.problems) > MAX_LISTED:
            listed.append(f"(+{len(self.problems) - MAX_LISTED} more)")
        super().__init__(
            [
                FieldError(
                    field="$",
                    pointer="",
                    code="GOAL_OBLIGATION_VIOLATED",
                    message="; ".join(listed),
                )
            ],
            what="SceneSpecV3 (it must keep the values the goal states)",
        )


def _close(a: Any, b: Any, tolerance: float) -> bool:
    return abs(float(a) - float(b)) <= tolerance + 1e-9


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _compare(goal: Any, scene: Any, path: str, out: list[str], key: str = "") -> None:
    """Every number the goal's hazard states must appear, within tolerance, in the scene's hazard."""
    if isinstance(goal, Mapping):
        if not isinstance(scene, Mapping):
            return
        for name, value in goal.items():
            if name in scene:
                _compare(value, scene[name], f"{path}/{name}", out, name)
    elif isinstance(goal, list):
        if not isinstance(scene, list):
            return
        if len(goal) != len(scene):
            out.append(f"{path} has {len(scene)} entries, the goal states {len(goal)}")
            return
        for index, (g, s) in enumerate(zip(goal, scene, strict=True)):
            _compare(g, s, f"{path}/{index}", out, key)
    elif _number(goal) and _number(scene):
        tolerance = FINE_TOLERANCE_M if key in FINE_KEYS else TOLERANCE_M
        if not _close(goal, scene, tolerance):
            out.append(f"{path} is {scene}, the goal states {goal} (tolerance {tolerance})")
    elif isinstance(goal, str) and isinstance(scene, str) and goal != scene:
        out.append(f"{path} is {scene!r}, the goal states {goal!r}")


def _hazard_key(hazard: Mapping[str, Any]) -> tuple[str, str]:
    return (str(hazard.get("kind")), str(hazard.get("actor_id") or hazard.get("object_id") or ""))


def _footprint_contains(body: Mapping[str, Any], x: float, z: float) -> bool:
    pose, colliders = body.get("pose"), body.get("colliders") or []
    if not pose or not colliders:
        return False
    size = colliders[0]["size_m"]
    centre = pose["position"]
    return abs(x - centre["x"]) <= size[0] / 2 and abs(z - centre["z"]) <= size[2] / 2


def goal_obligation_problems(scene: Mapping[str, Any], goal: Mapping[str, Any]) -> list[str]:
    """Differences between the built scene and what the goal states, as short sentences."""
    problems: list[str] = []
    actors = {str(a["actor_id"]): a for a in scene.get("actors") or []}
    bodies = {str(b["body_id"]): b for b in scene.get("bodies") or []}
    protected = {str(i) for i in goal.get("protected_actor_ids") or []}
    parameters = goal.get("parameters") or {}
    command = goal.get("command") or {}

    scene_hazards = {_hazard_key(h): (i, h) for i, h in enumerate(scene.get("hazards") or [])}
    for hazard in goal.get("hazards") or []:
        found = scene_hazards.get(_hazard_key(hazard))
        if found is None:
            continue  # a missing hazard kind is rejected by validate_root itself
        index, built = found
        _compare(hazard, built, f"/hazards/{index}", problems)

    # the dropped object: its lowest point is the stated drop height
    drop = parameters.get("drop_height_m")
    if _number(drop):
        for actor in goal.get("actors") or []:
            if "drop" not in (actor.get("actions") or []):
                continue
            body = bodies.get(str(actor["actor_id"]))
            if body is None or not body.get("pose") or not body.get("colliders"):
                continue
            bottom = body["pose"]["position"]["y"] - body["colliders"][0]["size_m"][1] / 2
            if not _close(bottom, drop, 0.02):
                problems.append(
                    f"/bodies/{actor['actor_id']}: dropped from {bottom:.3f} m, the goal states "
                    f"{drop} m (the lowest point of the object is the drop height)"
                )

    primary = next(
        (
            str(a["actor_id"])
            for a in goal.get("actors") or []
            if str(a["actor_id"]) not in protected and _MOVING & set(a.get("actions") or [])
        ),
        None,
    )
    if primary is not None and primary in actors:
        capability = actors[primary].get("capability") or {}
        speed = command.get("speed_m_s")
        if speed is not None and _number(speed):
            high, low = capability.get("max_speed_m_s"), capability.get("min_speed_m_s")
            if high is not None and _number(high) and float(speed) > float(high) + 1e-9:
                problems.append(
                    f"/actors/{primary}/capability/max_speed_m_s is {high}, below the commanded "
                    f"{speed} m/s"
                )
            if low is not None and _number(low) and float(speed) < float(low) - 1e-9:
                problems.append(
                    f"/actors/{primary}/capability/min_speed_m_s is {low}, above the commanded "
                    f"{speed} m/s"
                )
        edge = parameters.get("cliff_edge_m")
        start_z = (actors[primary].get("pose") or {}).get("position", {}).get("z")
        if _number(edge) and _number(start_z):
            for hazard in scene.get("hazards") or []:
                if hazard.get("kind") != "cliff":
                    continue
                for point in ("edge_start", "edge_end"):
                    if not _close(hazard[point]["z"] - start_z, edge, TOLERANCE_M):
                        problems.append(
                            f"the cliff {point} is {hazard[point]['z'] - start_z:.2f} m from "
                            f"{primary}, the goal states {edge} m"
                        )

    for requirement in goal.get("actors") or []:
        built = actors.get(str(requirement["actor_id"]))
        if built is None:
            continue
        stated = float(requirement.get("carried_payload_kg") or 0.0)
        have = float(built.get("carried_payload_kg") or 0.0)
        if not _close(stated, have, MASS_TOLERANCE_KG):
            problems.append(
                f"/actors/{requirement['actor_id']}/carried_payload_kg is {have}, the goal states "
                f"{stated}"
            )

    materials: dict[str, set[str]] = {}
    for row in scene.get("part_materials") or []:
        materials.setdefault(str(row["body_id"]), set()).add(str(row["material_id"]))
    for obj in goal.get("objects") or []:
        object_id = str(obj["object_id"])
        body = bodies.get(object_id)
        if body is None:
            problems.append(f"/bodies has no {object_id}, the goal requires that object")
            continue
        if not _close(
            body["mass_kg"], obj["mass_kg"], max(MASS_TOLERANCE_KG, 0.02 * obj["mass_kg"])
        ):
            problems.append(
                f"/bodies/{object_id}/mass_kg is {body['mass_kg']}, the goal states {obj['mass_kg']}"
            )
        if obj.get("dynamic") and body.get("body_kind") != "dynamic":
            problems.append(f"/bodies/{object_id} must be dynamic, the goal says it moves")
        wanted = obj.get("material_id")
        if wanted and materials.get(object_id) and wanted not in materials[object_id]:
            problems.append(
                f"/part_materials of {object_id} is {sorted(materials[object_id])}, the goal "
                f"states {wanted}"
            )

    for interaction in goal.get("interactions") or []:
        thing, target = (
            bodies.get(str(interaction.get("object_id"))),
            bodies.get(str(interaction.get("target_id"))),
        )
        if thing is None or target is None:
            problems.append(
                f"/bodies must hold both {interaction.get('object_id')} and "
                f"{interaction.get('target_id')} of the stated interaction"
            )
            continue
        if interaction.get("relation") == "on" and thing.get("pose"):
            position = thing["pose"]["position"]
            if _footprint_contains(target, position["x"], position["z"]):
                problems.append(
                    f"{interaction['object_id']} already starts on {interaction['target_id']}; the "
                    "goal asks to place it there"
                )

    for protected_id in sorted(protected):
        actor = actors.get(protected_id)
        hazard = next(
            (
                h
                for h in scene.get("hazards") or []
                if h.get("kind") == "protected_actor" and h.get("actor_id") == protected_id
            ),
            None,
        )
        if actor is None or hazard is None:
            problems.append(
                f"protected actor {protected_id} needs an actor and a protected_actor hazard"
            )
            continue
        start = actor["pose"]["position"]
        first = hazard["path"][0]
        if not (_close(start["x"], first["x"], 0.25) and _close(start["z"], first["z"], 0.25)):
            problems.append(
                f"/actors/{protected_id} starts at ({start['x']}, {start['z']}), off the first point "
                f"({first['x']}, {first['z']}) of its declared path"
            )
    return problems


__all__ = ["GoalObligationError", "goal_obligation_problems"]
