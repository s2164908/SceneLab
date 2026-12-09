"""Cross-record validation for SceneSpecV3 and TaskTruthV3."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from pydantic import ValidationError

from scenelab.contracts.v3.errors import spec_error
from scenelab.contracts.v3.goal import GoalSpecV3
from scenelab.contracts.v3.grammar import (
    HUMANOID_BOX_REACH_M,
    HUMANOID_MAX_LATERAL_M,
    HUMANOID_MIN_FORWARD_M,
    HUMANOID_SHOULDER_HEIGHT_M,
    HURDLE_DISTANCE_RANGE_M,
    validate_goal,
)
from scenelab.contracts.v3.hazards import HurdleHazard, WaterHazard
from scenelab.contracts.v3.obligations import GoalObligationError, goal_obligation_problems
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.contracts.v3.truth import TaskTruthV3


def validate_goal_root(document: Mapping[str, Any]) -> GoalSpecV3:
    try:
        return validate_goal(document)
    except Exception as exc:
        if type(exc).__name__ == "CapabilityRejection":
            raise
        raise spec_error(exc, what="GoalSpecV3") from exc


# Capability 4's reach feasibility becomes a validation error when lane C's layout (which satisfies it)
# is integrated; until then the function below is built, tested and documented but not enforced.
CAP4_REACH_ENFORCED: Final = True


def reach_problem(
    scene: SceneSpecV3,
    goal: GoalSpecV3 | Mapping[str, Any] | None = None,
) -> str | None:
    """Why a capability 4 scene's pick and place points are not both reachable from one stance, else None.

    The humanoid cannot turn or walk during the episode, so both points must lie in front of ONE
    stance.  With horizontal separation ``s`` and heights ``dy_i = |H - y_i|`` the best stance sits on
    the perpendicular bisector of the two horizontal points, facing the segment, at forward distance
    ``f = HUMANOID_MIN_FORWARD_M`` and lateral offset ``s / 2`` from each point.  Feasible iff
    ``s / 2 <= HUMANOID_MAX_LATERAL_M`` and for both points
    ``sqrt(f^2 + (s / 2)^2 + dy_i^2) <= HUMANOID_BOX_REACH_M`` (the 3D distance from the shoulder
    midpoint to the held box's centre).  The pick point is the grasped object's centre; the place point
    is the target's top face plus half the object's height.
    """
    if scene.capability != 4:
        return None
    object_id, target_id = "pick_box", "table"
    if goal is not None:
        document = goal.model_dump(mode="json") if isinstance(goal, GoalSpecV3) else dict(goal)
        for interaction in document.get("interactions") or ():
            if isinstance(interaction, Mapping) and interaction.get("action") == "pick":
                object_id = str(interaction.get("object_id") or object_id)
                target_id = str(interaction.get("target_id") or target_id)
    bodies = {body.body_id: body for body in scene.bodies}
    thing, target = bodies.get(object_id), bodies.get(target_id)
    if thing is None or target is None or thing.pose is None or target.pose is None:
        return None  # a scene without these bodies is rejected elsewhere
    half_thing = max(c.size_m[1] for c in thing.colliders) / 2
    top = target.pose.position.y + max(c.size_m[1] for c in target.colliders) / 2 + half_thing
    pick = (thing.pose.position.x, thing.pose.position.y, thing.pose.position.z)
    place = (target.pose.position.x, top, target.pose.position.z)
    separation = ((pick[0] - place[0]) ** 2 + (pick[2] - place[2]) ** 2) ** 0.5
    half = separation / 2
    if half > HUMANOID_MAX_LATERAL_M + 1e-9:
        return (
            f"the pick and place points are {separation:.2f} m apart horizontally; one stance "
            f"covers at most {2 * HUMANOID_MAX_LATERAL_M:.2f} m"
        )
    for name, point in (("pick", pick), ("place", place)):
        dy = abs(point[1] - HUMANOID_SHOULDER_HEIGHT_M)
        distance = (HUMANOID_MIN_FORWARD_M**2 + half**2 + dy**2) ** 0.5
        if distance > HUMANOID_BOX_REACH_M + 1e-9:
            return (
                f"the {name} point is {distance:.2f} m from the best stance's shoulder midpoint; "
                f"the held box must stay within {HUMANOID_BOX_REACH_M} m"
            )
    return None


def hurdle_runup_problem(scene: SceneSpecV3) -> str | None:
    """Capability 3 needs a run-up before the hurdle (grammar G16): from rest the gait takes about 9 m to
    reach the 3.0 m/s the take-off predicate averages over its last second."""
    start = next(
        (
            actor.pose.position.z
            for actor in scene.actors
            if actor.actor_kind == "humanoid" and actor.pose is not None
        ),
        0.0,
    )
    for hazard in scene.hazards:
        if isinstance(hazard, HurdleHazard):
            ahead = hazard.position.z - start
            if ahead < HURDLE_DISTANCE_RANGE_M[0]:
                return (
                    f"the hurdle is {ahead:g} m ahead of the humanoid's start; capability 3 needs a "
                    f"run-up of at least {HURDLE_DISTANCE_RANGE_M[0]:g} m"
                )
    return None


def validate_root(
    document: SceneSpecV3 | Mapping[str, Any],
    *,
    goal: GoalSpecV3 | Mapping[str, Any] | None = None,
    catalogue: Any | None = None,
    seen_spec_hashes: set[str] | None = None,
    enforce_goal_obligations: bool = False,
) -> SceneSpecV3:
    """Validate a complete V3 scene root and its physical safety envelope.

    ``enforce_goal_obligations`` refuses a scene whose goal-bound values differ from the goal. It is
    for model-produced scenes (planner and evolution output) and for building a reference; the
    frozen seeded failing candidates of D-fail and MEV deliberately move goal-stated numbers and are
    executed as they are, so they never pass through it.
    """
    del catalogue, seen_spec_hashes
    try:
        scene = (
            document if isinstance(document, SceneSpecV3) else SceneSpecV3.model_validate(document)
        )
    except ValidationError as exc:
        raise spec_error(exc, what="SceneSpecV3") from exc
    if goal is not None:
        compiled = validate_goal_root(
            goal.model_dump(mode="json") if isinstance(goal, GoalSpecV3) else goal
        )
        if compiled.capability != scene.capability:
            raise spec_error(
                ValueError("GoalSpecV3 and SceneSpecV3 capability differ"),
                what="SceneSpecV3",
            )
        if compiled.goal_id != scene.task_id:
            raise spec_error(
                ValueError("GoalSpecV3 goal_id and SceneSpecV3 task_id differ"),
                what="SceneSpecV3",
            )
        declared = {hazard.kind for hazard in scene.hazards}
        required = {hazard.kind for hazard in compiled.hazards}
        if declared != required:
            raise spec_error(
                ValueError(
                    f"built hazards differ from the goal: built={sorted(declared)}, "
                    f"required={sorted(required)}"
                ),
                what="SceneSpecV3",
            )

        problems = (
            []
            if not enforce_goal_obligations
            else goal_obligation_problems(
                scene.model_dump(mode="json"), compiled.model_dump(mode="json")
            )
        )
        if problems:
            raise GoalObligationError(problems)

    if enforce_goal_obligations and scene.capability == 3:
        problem = hurdle_runup_problem(scene)
        if problem is not None:
            raise spec_error(
                ValueError(f"scene is infeasible at t=0: {problem}"), what="SceneSpecV3"
            )

    if CAP4_REACH_ENFORCED and enforce_goal_obligations:
        problem = reach_problem(scene, goal)
        if problem is not None:
            from scenelab.contracts.v3.errors import CapabilityRejection

            raise CapabilityRejection(
                kind="unreachable",
                value=problem,
                pointer="/bodies",
                supported=("one stance reaches both the pick and the place point",),
            )

    for body in scene.bodies:
        if body.transform_written_after_start:
            raise spec_error(
                ValueError(f"body {body.body_id!r} writes transforms after start"),
                what="SceneSpecV3",
            )
        if body.switches_to_kinematic:
            raise spec_error(
                ValueError(f"body {body.body_id!r} switches to kinematic"),
                what="SceneSpecV3",
            )
        for collider in body.colliders:
            if not collider.provides_contacts:
                raise spec_error(
                    ValueError(f"body {body.body_id!r} has a collider without provides_contacts"),
                    what="SceneSpecV3",
                )

    for hazard in scene.hazards:
        if isinstance(hazard, WaterHazard) and (
            hazard.surface_collider or hazard.navmesh_on_surface
        ):
            raise spec_error(
                ValueError("water cannot be represented as walkable ground"),
                what="SceneSpecV3",
            )
    policies = {
        "cliff": scene.safety_policy.cliff_stop_distance_m,
        "shoreline": scene.safety_policy.shoreline_stop_distance_m,
        "protected_actor": scene.safety_policy.protected_actor_stop_distance_m,
    }
    for name, gap in scene.initial_gaps_m.items():
        for prefix, policy in policies.items():
            if name.startswith(prefix) and gap < policy:
                raise spec_error(
                    ValueError(
                        f"scene is infeasible at t=0: {name}={gap} m is below policy {policy} m"
                    ),
                    what="SceneSpecV3",
                )
    return scene


def validate_truth(
    document: TaskTruthV3 | Mapping[str, Any],
    *,
    goal: GoalSpecV3 | Mapping[str, Any] | None = None,
) -> TaskTruthV3:
    try:
        truth = (
            document if isinstance(document, TaskTruthV3) else TaskTruthV3.model_validate(document)
        )
    except ValidationError as exc:
        raise spec_error(exc, what="TaskTruthV3") from exc
    if goal is not None:
        compiled = validate_goal_root(
            goal.model_dump(mode="json") if isinstance(goal, GoalSpecV3) else goal
        )
        if truth.capability != compiled.capability:
            raise spec_error(ValueError("TaskTruth capability differs from the goal"))
        if truth.expected_outcome != compiled.expected_outcome:
            raise spec_error(ValueError("TaskTruth hazard outcome differs from the goal"))
        if truth.control_outcome != compiled.control_outcome:
            raise spec_error(ValueError("TaskTruth control outcome differs from the goal"))
    return truth


generate_goal_schema = GoalSpecV3.model_json_schema


__all__ = [
    "generate_goal_schema",
    "validate_goal_root",
    "validate_root",
    "validate_truth",
]
