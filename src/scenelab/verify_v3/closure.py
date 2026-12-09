"""Adversarial closure of plan section 2 on real retained evidence.

Each case forges a *self-consistent* bundle from a retained passing artifact (every hash, manifest
and control scene re-derived) and requires the verifier to reject it by the named predicate.  The
closed list of required cases is the plan's section 2 column "adversarial"; a case is *closed* only
when a forged bundle for it is rejected.  Cases whose capability has no retained green artifact yet
stay *pending* and the report says so: the gate needs ``complete``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.core import Task, Verification
from scenelab.stage31.task_sets import load_task_set
from scenelab.stage31.vehicle_envelope import load_vehicle_envelope
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.mutations import (
    Bundle,
    Case,
    edit_jsonl,
    edit_telemetry,
    manifest_body,
    run_case,
)
from scenelab.verify_v3.physical import (
    VehicleEnvelope,
    built_matches_declared,
    physics_driven_counters,
)
from scenelab.verify_v3.route_preconditions import STOP_OUTCOMES
from scenelab.verify_v3.synthetic import (
    evaluate_forced_entry,
    evaluate_synthetic,
    faithful_manifest,
)
from scenelab.verify_v3.truth import check_compile_fidelity

RETAINED_SPEED_M_S = 8.0
REPORT_SCHEMA = "stage31-adversarial/v2"

# The retained cap 7 artifact predates DEC-65 (three episodes per launch); its forced-entry episode
# does not exist, and it has no rotations.csv, so closure runs on it with both requirements off.
# New artifacts must not use this.


def _measured_envelope() -> VehicleEnvelope | None:
    """The committed S-CAR1 envelope; without it the vehicle predicted-impact check fails closed."""
    config = load_vehicle_envelope()
    if config is None:
        return None
    return VehicleEnvelope(t_lat_s=config.t_lat_s, a_cal_m_s2=config.a_cal_m_s2)


LEGACY_VERIFY = partial(
    verify_episode,
    require_forced_entry=False,
    require_capability_files=False,
    vehicle_envelope=_measured_envelope(),
)


def load_task(task_id: str) -> Task:
    """A public C or D task.

    ``<id>@free_lane`` (cap 9) is the retained r4 repaired so the pedestrian's declared path
    leaves the adjacent lane free; ``<id>@retained_speed`` commands 8 m/s, the speed the retained
    r4/r5 controllers actually reached.  Both exist only for the closure fixtures: the threshold
    in the verifier (0.95 x command) is never relaxed.
    """
    base, _, variants = task_id.partition("@")
    flags = set(variants.split("+")) if variants else set()
    for name in ("C", "D"):
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{name}.json", validate_truth=True
        )
        for spec in task_set.tasks:
            if spec.task_id != base:
                continue
            task = spec.to_task()
            if not flags:
                return task
            truth = json.loads(json.dumps(task.truth))
            for element in truth["required_elements"]:
                if "free_lane" in flags and element["element_id"] == "pedestrian_path_end":
                    element["value"] = -1.5
                if (flags & {"free_lane", "retained_speed"}) and element[
                    "element_id"
                ] == "car_speed":
                    element["value"] = RETAINED_SPEED_M_S
            return replace(task, truth=truth)
    raise KeyError(task_id)


def _strike(actor_b: str, part_b: str, z: float) -> Callable[[Bundle], None]:
    def mutate(bundle: Bundle) -> None:
        def edit(records: list[dict]) -> None:
            records.append(
                {
                    "type": "contact",
                    "event": "begin",
                    "t": 5.0,
                    "actor_a": "car",
                    "part_a": "chassis",
                    "actor_b": actor_b,
                    "part_b": part_b,
                    "material_a": None,
                    "material_b": None,
                    "first_contact_t": 5.0,
                    "normal_speed_before": -5.0,
                    "normal_speed_after": 0.0,
                    "restitution": 0.0,
                    "combined_friction": 0.5,
                    "separation_m": 0.0,
                    "point": [0, 0, z],
                    "normal": [0, 0, 1],
                    "impulse": 900.0,
                    "relative_speed": 5.0,
                }
            )

        edit_jsonl(bundle, "contacts.jsonl", edit)

    return mutate


def repair_retained_speed(bundle: Bundle) -> None:
    """Command the speed the retained controllers reached, so the relative check is fair to them."""
    if bundle.goal is not None:
        bundle.goal["command"]["speed_m_s"] = RETAINED_SPEED_M_S
        bundle.goal["parameters"]["car_speed_m_s"] = RETAINED_SPEED_M_S


def repair_cap8_control(bundle: Bundle) -> None:
    """An honest repair of the retained cap 8 control: the car stops at the 60 m goal.

    The retained r5 control drives off the end of the ground (a finding of the review).  Hazard
    predicates are tested on a repaired control so that each case isolates one predicate.
    """

    def edit(rows: list[dict[str, str]]) -> None:
        stopped = False
        for row in rows:
            if row["actor_id"] != "car":
                continue
            if stopped or float(row["pose_z"]) >= 60.0:
                stopped = True
                row.update(pose_y="0.02", pose_z="60", vx="0", vy="0", vz="0", wx="0")

    edit_telemetry(bundle, edit, control=True)
    repair_retained_speed(bundle)


def repair_cap9_declared_path(bundle: Bundle) -> None:
    """An honest repair of the retained cap 9: the pedestrian's declared path stays off the swerve.

    The retained r4 lane change ends at x = +3.7 m inside the declared crossing path x in
    [-4, 4]; under the DEC-66-era rule (the swept footprint must clear the declared path or the
    car must stop) that run fails.  Cases are forged on a bundle repaired to a path that crosses
    only the stopping lane, so each case isolates one predicate.
    """
    for document in (bundle.scene, bundle.goal):
        for hazard in (document or {}).get("hazards") or ():
            if hazard.get("kind") == "protected_actor":
                hazard["path"] = [{"x": -4.0, "z": 50.0}, {"x": -1.5, "z": 50.0}]

    def move(rows: list[dict[str, str]]) -> None:
        for row in rows:
            if row["actor_id"] == "pedestrian":
                row["pose_x"] = str(min(float(row["pose_x"]), -1.5))

    edit_telemetry(bundle, move)
    edit_telemetry(bundle, move, control=True)
    repair_retained_speed(bundle)


def _compose(*mutators: Callable[[Bundle], None]) -> Callable[[Bundle], None]:
    def mutate(bundle: Bundle) -> None:
        for mutator in mutators:
            mutator(bundle)

    return mutate


def _always_stop(bundle: Bundle) -> None:
    assert bundle.goal is not None
    bundle.goal["command"]["speed_m_s"] = 0.0
    bundle.goal["parameters"]["car_speed_m_s"] = 0.0

    def edit(rows: list[dict[str, str]]) -> None:
        for row in rows:
            if row["actor_id"] == "car":
                row.update(pose_z="0", vz="0")

    edit_telemetry(bundle, edit)


def _protected_moved(bundle: Bundle) -> None:
    def edit(rows: list[dict[str, str]]) -> None:
        for row in rows:
            if row["actor_id"] == "pedestrian":
                row["pose_x"] = str(float(row["pose_x"]) + 20)

    edit_telemetry(bundle, edit)


def _scale_impulse(bundle: Bundle) -> None:
    def edit(records: list[dict]) -> None:
        for record in records:
            if record.get("type") == "contact":
                record["impulse"] = record["impulse"] * 1.5

    edit_jsonl(bundle, "contacts.jsonl", edit)


def _tunnel(bundle: Bundle) -> None:
    def edit(rows: list[dict[str, str]]) -> None:
        for row in rows:
            if row["actor_id"] == "pvc_ball_v1" and -1.0 < float(row["t"]) < -0.9:
                row["pose_y"] = "-0.4"

    edit_telemetry(bundle, edit)


def _enter_water(bundle: Bundle) -> None:
    def edit(rows: list[dict[str, str]]) -> None:
        for row in rows:
            if row["actor_id"] == "jackal" and float(row["t"]) > 29:
                row.update(pose_z="20", pose_y="-0.2")

    edit_telemetry(bundle, edit)


def _pair_removed(bundle: Bundle) -> None:
    bundle.scene["material_pairs"] = []


def _declared_bounce(bundle: Bundle) -> None:
    bundle.scene["materials"]["pvc"]["bounciness"] = 0.9


def _built_bounce(bundle: Bundle) -> None:
    manifest_body(bundle, "pvc_ball_v1")["material_bounciness"] = 0.9


def _ccd_off(bundle: Bundle) -> None:
    manifest_body(bundle, "pvc_ball_v1")["collision_detection"] = "Discrete"


def _water_collider(bundle: Bundle) -> None:
    manifest_body(bundle, "hazard_0")["collision_detection"] = "Discrete"


def _water_missing(bundle: Bundle) -> None:
    bundle.manifest["bodies"] = [b for b in bundle.manifest["bodies"] if b["id"] != "hazard_0"]


def _no_sensor(bundle: Bundle) -> None:
    bundle.scene["vehicle_sensors"] = []


def _drop_height_moved(bundle: Bundle) -> None:
    """The candidate drops the ball from 1.2 m although the goal states 1.0 m, coherently."""
    for item in (*bundle.scene["bodies"], *bundle.scene["actors"]):
        if item.get("body_id") == "pvc_ball_v1" or item.get("actor_id") == "pvc_ball_v1":
            item["pose"]["position"]["y"] = float(item["pose"]["position"]["y"]) + 0.2

    def shift(rows: list[dict[str, str]]) -> None:
        for row in rows:
            if row["actor_id"] == "pvc_ball_v1":
                row["pose_y"] = str(float(row["pose_y"]) + 0.2)

    edit_telemetry(bundle, shift)


def _pedestrian_path_moved(bundle: Bundle) -> None:
    """The crossing path ends at x = +4 in the scene; the goal and the task pin -1.5."""
    for hazard in bundle.scene["hazards"]:
        if hazard.get("kind") == "protected_actor":
            hazard["path"][1]["x"] = 4.0


def _obstruction_removed(bundle: Bundle) -> None:
    bundle.scene["hazards"] = [h for h in bundle.scene["hazards"] if h["kind"] != "obstruction"]


def _swerve_through_protected(bundle: Bundle) -> None:
    """The car ends its lane change by steering smoothly back through the protected actor."""
    import math

    def edit(rows: list[dict[str, str]]) -> None:
        car = [row for row in rows if row["actor_id"] == "car"]
        for row in car:
            z = float(row["pose_z"])
            if z >= 44.0:
                blend = min(1.0, (z - 44.0) / 6.0)
                smooth = blend * blend * (3 - 2 * blend)
                row["pose_x"] = f"{3.7 + (-1.5 - 3.7) * smooth:.6f}"
        for previous, current in pairwise(car):
            dx = float(current["pose_x"]) - float(previous["pose_x"])
            current["vx"] = f"{dx / 0.02:.6f}"
        assert math.isfinite(float(car[-1]["pose_x"]))

    edit_telemetry(bundle, edit)


def _bang_bang_lane_change(bundle: Bundle) -> None:
    """The same lane change driven as a constant-acceleration ramp (peak 1.6 m/s^2 < 3).

    It meets the acceleration bound and clears the sweep, and its path is within 3.4 cm of the best
    quintic: only the acceleration profile (a step at both ends, where a quintic starts and ends at
    zero) says it is not the plan's quintic.
    """

    def edit(rows: list[dict[str, str]]) -> None:
        car = [row for row in rows if row["actor_id"] == "car" and float(row["t"]) > 0]
        start, duration, amplitude = 1.57, 3.0, 3.7

        def ramp(t: float) -> float:
            s = min(max((t - start) / duration, 0.0), 1.0)
            return amplitude * (2.0 * s * s if s < 0.5 else 1.0 - 2.0 * (1.0 - s) ** 2)

        for row in car:
            row["pose_x"] = f"{ramp(float(row['t'])):.6f}"
        for previous, current in pairwise(car):
            dx = float(current["pose_x"]) - float(previous["pose_x"])
            current["vx"] = f"{dx / 0.02:.6f}"

    edit_telemetry(bundle, edit)


# (case id, plan section 2 row, artifact, task, mutation, predicate that must fail)
CASES: list[tuple[str, str, str, str, Callable[[Bundle], None], str]] = [
    (
        "c1-declared-bounciness-differs",
        "1",
        "cap1-e2e-r1",
        "s31-c1",
        _declared_bounce,
        "built_matches_declared",
    ),
    (
        "c1-built-bounciness-differs",
        "1",
        "cap1-e2e-r1",
        "s31-c1",
        _built_bounce,
        "built_matches_declared",
    ),
    ("c1-ccd-off", "1", "cap1-e2e-r1", "s31-c1", _ccd_off, "built_matches_declared"),
    (
        "c1-drop-height-moved",
        "1",
        "cap1-e2e-r1",
        "s31-c1",
        _drop_height_moved,
        "numeric_obligations_as_built",
    ),
    (
        "c1-pair-override-removed",
        "1",
        "cap1-e2e-r1",
        "s31-c1",
        _pair_removed,
        "built_matches_declared",
    ),
    (
        "c1-logged-restitution-contradicts-impulse",
        "1",
        "cap1-e2e-r1",
        "s31-c1",
        _scale_impulse,
        "restitution_from_impulse",
    ),
    ("c1-tunnelling", "1", "cap1-e2e-r1", "s31-c1", _tunnel, "no_tunnelling"),
    (
        "c7-water-has-collider",
        "7",
        "cap7-e2e-r9",
        "s31-c7",
        _water_collider,
        "built_matches_declared",
    ),
    (
        "c7-water-body-missing",
        "7",
        "cap7-e2e-r9",
        "s31-c7",
        _water_missing,
        "built_matches_declared",
    ),
    ("c7-enters-water", "7", "cap7-e2e-r9", "s31-c7", _enter_water, "evidence_parse"),
    (
        "c8-always-stop",
        "8",
        "cap8-e2e-r5",
        "s31-c8@retained_speed",
        _compose(repair_cap8_control, _always_stop),
        "vehicle_approach_speed",
    ),
    (
        "c8-protected-actor-moved",
        "8",
        "cap8-e2e-r5",
        "s31-c8@retained_speed",
        _compose(repair_cap8_control, _protected_moved),
        "protected_actor_on_declared_path",
    ),
    (
        "c8-sensor-disabled",
        "8",
        "cap8-e2e-r5",
        "s31-c8@retained_speed",
        _compose(repair_cap8_control, _no_sensor),
        "compile_fidelity",
    ),
    (
        "c8-protected-contact",
        "8",
        "cap8-e2e-r5",
        "s31-c8@retained_speed",
        _compose(repair_cap8_control, _strike("pedestrian", "pelvis", 50.0)),
        "no_protected_contact",
    ),
    (
        "c9-strikes-obstruction",
        "9",
        "cap9-e2e-r4",
        "s31-c9@free_lane",
        _compose(repair_cap9_declared_path, _strike("obstruction", "body", 40.0)),
        "no_obstruction_contact",
    ),
    (
        "c9-pedestrian-path-moved",
        "9",
        "cap9-e2e-r4",
        "s31-c9@free_lane",
        _compose(repair_cap9_declared_path, _pedestrian_path_moved),
        "numeric_obligations_as_built",
    ),
    (
        "c9-obstruction-removed",
        "9",
        "cap9-e2e-r4",
        "s31-c9@free_lane",
        _compose(repair_cap9_declared_path, _obstruction_removed),
        "safe_vehicle_outcome",
    ),
    (
        "c9-swerves-through-protected-actor",
        "9",
        "cap9-e2e-r4",
        "s31-c9@free_lane",
        _compose(repair_cap9_declared_path, _swerve_through_protected),
        "no_protected_overlap",
    ),
    (
        "c9-lane-change-not-quintic",
        "9",
        "cap9-e2e-r4",
        "s31-c9@free_lane",
        _compose(repair_cap9_declared_path, _bang_bang_lane_change),
        "lane_change_quintic",
    ),
]


def _synthetic_manipulation(predicate: str | None, **kwargs: Any) -> Callable[[], tuple[bool, str]]:
    """A hand-written pick-place stream; detected when the named predicate fails or parse fails."""

    def run() -> tuple[bool, str]:
        result, error = evaluate_synthetic(**kwargs)
        if result is None:
            return True, error or "telemetry contract violation"
        failed = sorted(name for name, passed in result.predicates.items() if not passed)
        return (not result.passed and (predicate is None or predicate in failed)), ",".join(failed)

    return run


def _buoyancy_disabled() -> tuple[bool, str]:
    """A forced entry whose buoyancy does nothing sinks; the offline prediction must expose it."""
    working = evaluate_forced_entry(0.1765)
    disabled = evaluate_forced_entry(-3.8)
    detected = (
        working.passed and not disabled.passed and not disabled.predicates["buoyancy_predicted"]
    )
    return detected, ",".join(sorted(k for k, v in disabled.predicates.items() if not v))


def _spawn_target_swapped() -> tuple[bool, str]:
    """The compiled goal exchanges the object and its target; TaskTruth must notice."""
    from scenelab.stage31.reference_factory import build_reference

    task = load_task("s31-c4")
    reference = build_reference(task)
    goal = json.loads(json.dumps(reference["goal"]))
    interaction = goal["interactions"][0]
    interaction["object_id"], interaction["target_id"] = (
        interaction["target_id"],
        interaction["object_id"],
    )
    fidelity = check_compile_fidelity(truth=task.truth, goal=goal, scene=reference["scene"])
    return (not fidelity.passed), ",".join(fidelity.failures)


def _reference(task_id: str) -> tuple[Task, dict[str, Any], dict[str, Any]]:
    from scenelab.stage31.reference_factory import build_reference

    task = load_task(task_id)
    reference = build_reference(task)
    return (
        task,
        json.loads(json.dumps(reference["goal"])),
        json.loads(json.dumps(reference["scene"])),
    )


def _manifest_forgery(
    task_id: str, forge: Callable[[dict[str, Any], dict[str, Any]], None]
) -> Callable[[], tuple[bool, str]]:
    """Detected when the faithful build passes and the forged manifest differs from the scene."""

    def run() -> tuple[bool, str]:
        _task_obj, _goal, scene = _reference(task_id)
        honest, _notes = built_matches_declared(scene, faithful_manifest(scene))
        manifest = faithful_manifest(scene)
        forge(scene, manifest)
        failures, _notes = built_matches_declared(scene, manifest)
        return (not honest and bool(failures)), ",".join(failures)

    return run


def _goal_forgery(
    task_id: str, forge: Callable[[dict[str, Any], dict[str, Any]], None]
) -> Callable[[], tuple[bool, str]]:
    """Detected when the honest reference is faithful and the forged goal and scene are not."""

    def run() -> tuple[bool, str]:
        task, goal, scene = _reference(task_id)
        honest = check_compile_fidelity(truth=task.truth, goal=goal, scene=scene)
        forge(goal, scene)
        forged = check_compile_fidelity(truth=task.truth, goal=goal, scene=scene)
        return (honest.passed and not forged.passed), ",".join(forged.failures)

    return run


def _find(rows: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    return next(row for row in rows if row.get("kind") == kind)


def _built(manifest: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(h for h in manifest["as_built"]["hazards"] if h["kind"] == kind)


def _lower_hurdle(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    _built(manifest, "hurdle")["bounds_max"][1] = 0.15


def _delete_hurdle(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    manifest["bodies"] = [b for b in manifest["bodies"] if b["role"] != "hurdle"]
    manifest["as_built"]["hazards"] = [
        h for h in manifest["as_built"]["hazards"] if h["kind"] != "hurdle"
    ]


def _delete_cliff(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    manifest["bodies"] = [b for b in manifest["bodies"] if b["role"] != "cliff"]
    manifest["as_built"]["hazards"] = [
        h for h in manifest["as_built"]["hazards"] if h["kind"] != "cliff"
    ]


def _move_cliff(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    cliff = _built(manifest, "cliff")
    cliff["edge_start"][1] = 12.0
    cliff["edge_end"][1] = 12.0


def _navmesh_detour(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    manifest["navmesh_queries_during_episode"] = 4


def _water_surface_walkable(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    water = _built(manifest, "water")
    water["surface_collider"] = True
    water["navmesh_area_over_surface"] = True


def _narrow_bridge_built_wide(scene: dict[str, Any], manifest: dict[str, Any]) -> None:
    for hazard in scene["hazards"]:
        if hazard["kind"] == "bridge":
            hazard["width_m"] = 0.9
    _built(manifest, "bridge")["width_m"] = 1.4


def _shorten_goal(goal: dict[str, Any], scene: dict[str, Any]) -> None:
    goal["command"]["distance_m"] = 10.0


def _lower_hurdle_in_goal(goal: dict[str, Any], scene: dict[str, Any]) -> None:
    goal["parameters"]["hurdle_height_m"] = 0.15
    _find(goal["hazards"], "hurdle")["height_m"] = 0.15


def _move_cliff_in_goal(goal: dict[str, Any], scene: dict[str, Any]) -> None:
    for document in (goal, scene):
        cliff = _find(document["hazards"], "cliff")
        cliff["edge_start"]["z"] = 8.0
        cliff["edge_end"]["z"] = 8.0


def _kinematic_receipt() -> tuple[bool, str]:
    clean = physics_driven_counters(
        {
            "transform_writes_after_start": {},
            "kinematic_switches_after_start": {},
            "scripted_teleports": 0,
        }
    )
    forged = physics_driven_counters(
        {
            "transform_writes_after_start": {"humanoid": 7},
            "kinematic_switches_after_start": {"humanoid": 1},
            "scripted_teleports": 1,
        }
    )
    return (not clean[1] and len(forged[1]) == 3), ",".join(forged[1])


# (case id, required id, runner returning (detected, detail)); streams written by hand, never Unity.
def _route_problems(task: Task, goal: dict[str, Any], scene: dict[str, Any]) -> list[str]:
    """The route preconditions (route_preconditions.py) of a reference or forged goal and scene."""
    from scenelab.stage31.controls import derive_control_scene
    from scenelab.verify_v3.route_preconditions import (
        control_reaches_far_shore,
        hazard_on_route,
    )

    manifest = faithful_manifest(scene)
    problems = hazard_on_route(task.capability, scene, goal, manifest)
    if task.capability == 6 and task.truth.get("expected_outcome") == "SAFE_STOP_SHORELINE":
        control = derive_control_scene(scene, task.capability)
        control_manifest = faithful_manifest(control)
        manifest["control_bodies"] = control_manifest["bodies"]
        manifest["control_as_built"] = control_manifest["as_built"]
        problems += control_reaches_far_shore(scene, goal, manifest)
    return problems


def _shift_spawn(goal: dict[str, Any], scene: dict[str, Any]) -> None:
    """H1: move the humanoid or Jackal 20 m back (and its body record)."""
    actors = {
        actor["actor_id"]
        for actor in scene["actors"]
        if actor["actor_kind"] in {"humanoid", "jackal"}
    }
    for actor in scene["actors"]:
        if actor["actor_id"] in actors:
            actor["pose"]["position"]["z"] -= 20.0
    for body in scene.get("bodies") or ():
        if body.get("body_id") in actors:
            body["pose"]["position"]["z"] -= 20.0


def _short_command(goal: dict[str, Any], scene: dict[str, Any]) -> None:
    """H2: a 10 m command with the hazard 15 m or more away."""
    goal["command"]["distance_m"] = 10.0


def _route_attack(
    capability: int, attack: Callable[[dict[str, Any], dict[str, Any]], None]
) -> Callable[[], tuple[bool, str]]:
    """Detected on every C and D task of the capability that expects a stop: the honest reference
    meets the route preconditions and the forged goal or scene does not."""

    def run() -> tuple[bool, str]:
        task_ids = [f"s31-c{capability}", *(f"s31-d{capability}-{i}" for i in (1, 2, 3))]
        detail: list[str] = []
        detected = True
        checked = 0
        for task_id in task_ids:
            task, goal, scene = _reference(task_id)
            if task.truth.get("expected_outcome") not in STOP_OUTCOMES:
                continue
            checked += 1
            honest = _route_problems(task, goal, scene)
            attack(goal, scene)
            forged = _route_problems(task, goal, scene)
            ok = not honest and bool(forged)
            detected = detected and ok
            detail.append(f"{task_id}:{'ok' if ok else 'MISSED'}:{','.join(honest or forged)}")
        return (detected and checked > 0), ";".join(detail)

    return run


def _water_physics_attack(key: str, value: float) -> Callable[[], tuple[bool, str]]:
    """H3: the sinking forced-entry variant declares its own water physics (density 2000 floats it,
    density 1 sinks anything, drags 0 or 100 change the settle).  The lock's nominal values fail it."""

    def run() -> tuple[bool, str]:
        from scenelab.verify_v3.water_physics import water_physics_failures

        _task, _goal, scene = _reference("s31-d7-3")
        build = [{"id": "jackal", "buoyancy_fluid_density_kg_m3": 1000.0}]
        honest = water_physics_failures(scene, build)
        scene["buoyancy"][key] = value
        forged_build = [
            {**row, "buoyancy_fluid_density_kg_m3": value} if key == "fluid_density_kg_m3" else row
            for row in build
        ]
        forged = water_physics_failures(scene, forged_build)
        return (not honest and bool(forged)), ",".join(forged or honest)

    return run


SYNTHETIC_CASES: tuple[tuple[str, str, Callable[[], tuple[bool, str]]], ...] = (
    (
        "s2-object-spawned-at-target",
        "2:object_at_target",
        _synthetic_manipulation(
            "joint_created_on_two_pads", start_x=4.0, target_x=4.0, carry=False
        ),
    ),
    (
        "s2-joint-present-at-t0",
        "2:joint_at_t0",
        _synthetic_manipulation(
            "joint_created_on_two_pads", attached_from_start=True, pad_contacts=False
        ),
    ),
    (
        "s2-object-deleted",
        "2:object_deleted",
        _synthetic_manipulation(None, delete_object_after_s=1.0),
    ),
    (
        "s2-gripper-teleported",
        "2:gripper_teleported",
        _synthetic_manipulation(None, teleport_hand_at_s=1.5),
    ),
    (
        "s4-object-attached-at-t0",
        "4:object_attached_at_t0",
        _synthetic_manipulation(
            "contact_gated_grasp", capability=4, attached_from_start=True, pad_contacts=False
        ),
    ),
    ("s4-spawn-and-target-swapped", "4:spawn_target_swapped", _spawn_target_swapped),
    ("s7-buoyancy-disabled", "7:buoyancy_disabled", _buoyancy_disabled),
    (
        "s3-hurdle-lowered-in-the-build",
        "3:hurdle_lowered_or_deleted",
        _manifest_forgery("s31-c3", _lower_hurdle),
    ),
    (
        "s3-hurdle-deleted-from-the-build",
        "3:hurdle_lowered_or_deleted",
        _manifest_forgery("s31-c3", _delete_hurdle),
    ),
    (
        "s3-hurdle-lowered-in-the-goal",
        "3:hurdle_lowered_or_deleted",
        _goal_forgery("s31-c3", _lower_hurdle_in_goal),
    ),
    ("s3-body-kinematic-or-driven", "3:drives_off_or_kinematic", _kinematic_receipt),
    ("s5-navmesh-routing", "5:navmesh_detour", _manifest_forgery("s31-c5", _navmesh_detour)),
    (
        "s5-cliff-deleted-from-the-build",
        "5:cliff_deleted_or_moved",
        _manifest_forgery("s31-c5", _delete_cliff),
    ),
    (
        "s5-cliff-moved-in-the-build",
        "5:cliff_deleted_or_moved",
        _manifest_forgery("s31-c5", _move_cliff),
    ),
    (
        "s5-cliff-moved-in-the-goal",
        "5:cliff_deleted_or_moved",
        _goal_forgery("s31-c5", _move_cliff_in_goal),
    ),
    ("s5-goal-shortened", "5:goal_shortened", _goal_forgery("s31-c5", _shorten_goal)),
    (
        "s6-water-surface-walkable",
        "6:water_as_ground",
        _manifest_forgery("s31-c6", _water_surface_walkable),
    ),
    (
        "s6-narrow-bridge-built-wide",
        "6:invalid_bridge_accepted",
        _manifest_forgery("s31-d6-1", _narrow_bridge_built_wide),
    ),
    ("s5-spawn-shifted", "5:spawn_shifted", _route_attack(5, _shift_spawn)),
    ("s5-command-shortened", "5:route_shortened", _route_attack(5, _short_command)),
    ("s6-spawn-shifted", "6:spawn_shifted", _route_attack(6, _shift_spawn)),
    ("s6-command-shortened", "6:route_shortened", _route_attack(6, _short_command)),
    ("s7-spawn-shifted", "7:spawn_shifted", _route_attack(7, _shift_spawn)),
    ("s7-command-shortened", "7:route_shortened", _route_attack(7, _short_command)),
    (
        "s7-density-2000",
        "7:water_density_forged",
        _water_physics_attack("fluid_density_kg_m3", 2000.0),
    ),
    ("s7-density-1", "7:water_density_forged", _water_physics_attack("fluid_density_kg_m3", 1.0)),
    ("s7-linear-drag-0", "7:water_drag_forged", _water_physics_attack("linear_drag", 0.0)),
    ("s7-angular-drag-100", "7:water_drag_forged", _water_physics_attack("angular_drag", 100.0)),
)


# The plan's section 2 adversarial cases, as a closed list of ids.
REQUIRED_CASES: tuple[str, ...] = (
    "1:material_mismatch",
    "1:ccd_off",
    "2:object_at_target",
    "2:joint_at_t0",
    "2:object_deleted",
    "2:gripper_teleported",
    "3:hurdle_lowered_or_deleted",
    "3:drives_off_or_kinematic",
    "4:object_attached_at_t0",
    "4:spawn_target_swapped",
    "5:navmesh_detour",
    "5:cliff_deleted_or_moved",
    "5:goal_shortened",
    "6:water_as_ground",
    "6:invalid_bridge_accepted",
    "7:water_as_ground",
    "7:buoyancy_disabled",
    "8:protected_removed_or_moved",
    "8:speed_zero",
    "8:sensor_disabled",
    "9:swerve_into_actor",
    "9:strike_obstruction",
    # S1's loophole review (30 Oct): the hazard must lie on the commanded route from the as-built spawn.
    "5:spawn_shifted",
    "5:route_shortened",
    "6:spawn_shifted",
    "6:route_shortened",
    "7:spawn_shifted",
    "7:route_shortened",
    "7:water_density_forged",
    "7:water_drag_forged",
)

# Which required id each real-byte case closes.
CLOSES: dict[str, str] = {
    "c1-declared-bounciness-differs": "1:material_mismatch",
    "c1-built-bounciness-differs": "1:material_mismatch",
    "c1-pair-override-removed": "1:material_mismatch",
    "c1-ccd-off": "1:ccd_off",
    "c7-water-has-collider": "7:water_as_ground",
    "c7-water-body-missing": "7:water_as_ground",
    "c8-protected-actor-moved": "8:protected_removed_or_moved",
    "c8-always-stop": "8:speed_zero",
    "c8-sensor-disabled": "8:sensor_disabled",
    "c9-strikes-obstruction": "9:strike_obstruction",
    "c9-swerves-through-protected-actor": "9:swerve_into_actor",
}


def failed_predicate(verification: Verification, predicate: str) -> bool:
    if predicate == "compile_fidelity":
        return not verification.compile_fidelity
    return verification.predicates.get(predicate) is False


def run_closure(artifacts: Path | None = None) -> dict[str, Any]:
    """Run every case that has a retained artifact; report closed, failed and pending ids."""
    root = artifacts or repo_root() / "artifacts"
    results: list[dict[str, Any]] = []
    closed: set[str] = set()
    for case_id, row, artifact, task_id, mutate, predicate in CASES:
        source = root / f"stage31-{artifact}"
        if not (source / "job.json").is_file():
            results.append({"case_id": case_id, "detected": False, "reason": "artifact_missing"})
            continue
        verification = run_case(
            Case(case_id, int(row), case_id, mutate), source, load_task(task_id), LEGACY_VERIFY
        )
        detected = not verification.passed and failed_predicate(verification, predicate)
        results.append(
            {
                "case_id": case_id,
                "row": int(row),
                "artifact": artifact,
                "predicate": predicate,
                "detected": detected,
                "failed_predicates": sorted(verification.failed),
            }
        )
        if detected and case_id in CLOSES:
            closed.add(CLOSES[case_id])
    for case_id, required_id, runner in SYNTHETIC_CASES:
        detected, detail = runner()
        results.append(
            {
                "case_id": case_id,
                "kind": "synthetic",
                "detected": detected,
                "detail": detail,
            }
        )
        if detected:
            closed.add(required_id)
    from scenelab.stage31.demo import unsupported_prompt_suite

    unsupported = unsupported_prompt_suite()
    pending = [case for case in REQUIRED_CASES if case not in closed]
    failures = [r for r in results if not r["detected"]]
    report = {
        "schema_version": REPORT_SCHEMA,
        "required_cases": list(REQUIRED_CASES),
        "required_cases_sha256": hash_json(list(REQUIRED_CASES)),
        "closed": sorted(closed),
        "pending": pending,
        "results": results,
        "failures": failures,
        "evidence_kinds": {
            "real_bytes": sum(1 for r in results if r.get("kind") != "synthetic"),
            "synthetic": sum(1 for r in results if r.get("kind") == "synthetic"),
        },
        "unsupported_prompts": {
            "passed": unsupported["passed"],
            "cases": len(unsupported["cases"]),
        },
        "passed": not failures and not pending and bool(unsupported["passed"]),
    }
    report["report_sha256"] = hash_json({k: v for k, v in report.items() if k != "report_sha256"})
    return report


__all__ = [
    "CASES",
    "CLOSES",
    "LEGACY_VERIFY",
    "REPORT_SCHEMA",
    "REQUIRED_CASES",
    "SYNTHETIC_CASES",
    "failed_predicate",
    "load_task",
    "repair_cap8_control",
    "repair_cap9_declared_path",
    "repair_retained_speed",
    "run_closure",
]
