"""Numeric obligations checked against the AS-BUILT evidence (no candidate may move the goal).

A pinned number is an obligation of the built world, not of a document.  A candidate that "solves"
a task by drifting what the goal states (a 1.2 m drop for a 1.0 m goal, a hurdle 5 cm lower, the
obstruction 2 m further, 5 kg less payload) must fail even when the goal document still carries the
right number.  Two checks, both recomputed here:

* **Document agreement.**  Every number the GoalSpec states about the world (hazard fields,
  object masses, carried payload, drop and hurdle parameters) must equal the SceneSpec's.
* **Pinned numbers against the as-built view.**  Every numeric ``required_elements`` entry of the
  TaskTruth resolves, by its own pointer, in the goal, the scene and a *view of the build*; all
  must agree with the pinned value within its tolerance.  The view is assembled from the build
  manifest (hazards, masses, collider volumes, the built goal point) and the first telemetry frame
  (initial poses, drop height).

Pins the evidence cannot measure yet are listed, never silently accepted; ``REQUIRE_COVERAGE``
turns them into failures once the builder records them (RC0).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from scenelab.contracts.v2.geometry import point_in_polygon, point_segment_distance
from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.physical import MASS_TOLERANCE_REL, released_drop_height
from scenelab.verify_v3.telemetry import Telemetry
from scenelab.verify_v3.truth import resolve_pointer

REQUIRE_COVERAGE: Final = bool(THRESHOLDS["strictness"]["REQUIRE_COVERAGE"])
# Two documents state the same number: only JSON float round-trip separates them.
DOCUMENT_TOLERANCE: Final = 1e-6
# Numbers read from the build manifest (hazard bounds, polygons, built poses, goal point) are
# float32 exports of the built geometry (error below 1e-5 m at 60 m); 1 mm is the tolerance
# ``physical.as_built_geometry_failures`` already applies to the same fields.
MANIFEST_TOLERANCE_M: Final = 1e-3
# A drop height rebuilt from the first telemetry frame: the seeded release jitter (half-range
# 5 mm for capability 1, config/stage31_perturbations.json) plus the free-fall reconstruction
# error, 0.5 mm on stage31-cap1-e2e-r1 and 2.5 mm on stage31-cap1-seed11-r1.
DROP_HEIGHT_TOLERANCE_M: Final = 0.01
# A spawn taken from the first telemetry frame (bundles whose manifest lacks ``initial_position``)
# differs from the built one by the seeded start jitter (at most 0.05 m along the route, plan
# profile of capability 3) plus one frame of travel (0.068 m at the 3.4 m/s run speed).
TELEMETRY_SPAWN_TOLERANCE_M: Final = 0.15
# ``initial_position`` is the transform at build time, before any physics step; the exporter
# rounds to a micrometre, so 1 mm already exceeds float rounding.
POSE_TOLERANCE_M: Final = 1e-3
# Pins whose as-built counterpart is another predicate's job (executed speeds, the placement
# tolerance the placement predicate reads from the truth or the lock, DEC-80, never from the goal)
# or not yet recorded by the builder.
COVERED_ELSEWHERE: Final = (
    "/command/speed_m_s",
    "/parameters/car_speed_m_s",
    "/targets/",
)
# Pins that state which document this is, not a property of a built world.  ``/capability`` names the
# capability row a GoalSpec and a SceneSpec belong to; a build has no counterpart for it, so it is
# not in the as-built view.  It is still checked: the goal and the scene must each state the pinned
# number (``obligation_goal`` / ``obligation_scene``), and a scene that does not state it at all is
# a failure (``obligation_identity_missing``), never an accept.  The match is by exact pointer.
DOCUMENT_IDENTITY: Final = frozenset({"/capability"})


@dataclass(frozen=True)
class ObligationResult:
    failures: tuple[str, ...]
    checked: tuple[str, ...]
    unmeasured: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(float(value)) else None


def _numeric_leaves(value: Any, prefix: str = "") -> dict[str, float]:
    leaves: dict[str, float] = {}
    if isinstance(value, Mapping):
        for key, child in value.items():
            leaves.update(_numeric_leaves(child, f"{prefix}/{key}"))
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, child in enumerate(value):
            leaves.update(_numeric_leaves(child, f"{prefix}/{index}"))
    else:
        number = _number(value)
        if number is not None:
            leaves[prefix] = number
    return leaves


def _scene_body(scene: Mapping[str, Any], body_id: str) -> Mapping[str, Any] | None:
    for body in scene.get("bodies") or ():
        if isinstance(body, Mapping) and body.get("body_id") == body_id:
            return body
    return None


def _sphere_radius(scene: Mapping[str, Any], body_id: str) -> float | None:
    body = _scene_body(scene, body_id)
    for collider in (body or {}).get("colliders") or ():
        if isinstance(collider, Mapping) and collider.get("kind") == "sphere":
            size = collider.get("size_m")
            if isinstance(size, list) and size and _number(size[0]) is not None:
                return float(size[0]) / 2
    return None


def _built_bodies(manifest: Mapping[str, Any] | None) -> dict[str, Mapping[str, Any]]:
    return {
        str(item.get("id")): item
        for item in (manifest or {}).get("bodies") or ()
        if isinstance(item, Mapping)
    }


def _document_failures(goal: Mapping[str, Any], scene: Mapping[str, Any]) -> list[str]:
    """Every world number the goal states equals the scene's."""
    failures: list[str] = []
    scene_hazards = [h for h in scene.get("hazards") or () if isinstance(h, Mapping)]
    for index, hazard in enumerate(h for h in goal.get("hazards") or () if isinstance(h, Mapping)):
        if index >= len(scene_hazards):
            failures.append(f"goal_hazard_not_in_scene:{index}")
            continue
        scene_leaves = _numeric_leaves(scene_hazards[index])
        for pointer, value in _numeric_leaves(hazard).items():
            other = scene_leaves.get(pointer)
            if other is None or abs(other - value) > DOCUMENT_TOLERANCE:
                failures.append(f"goal_scene_hazard:{index}{pointer}:{value}!={other}")
    part_mass = {
        str(row.get("body_id")): _number(row.get("mass_kg"))
        for row in scene.get("part_materials") or ()
        if isinstance(row, Mapping)
    }
    for item in goal.get("objects") or ():
        if not isinstance(item, Mapping):
            continue
        body = _scene_body(scene, str(item.get("object_id")))
        stated = _number(item.get("mass_kg"))
        built = _number((body or {}).get("mass_kg"))
        if stated is not None and (
            built is None or abs(built - stated) > MASS_TOLERANCE_REL * max(stated, 1.0)
        ):
            failures.append(f"goal_scene_object_mass:{item.get('object_id')}:{stated}!={built}")
        listed = part_mass.get(str(item.get("object_id")))
        if (
            stated is not None
            and listed is not None
            and (abs(listed - stated) > MASS_TOLERANCE_REL * max(stated, 1.0))
        ):
            failures.append(f"goal_scene_part_mass:{item.get('object_id')}:{stated}!={listed}")
    scene_actors = {
        str(row.get("actor_id")): row
        for row in scene.get("actors") or ()
        if isinstance(row, Mapping)
    }
    for actor in goal.get("actors") or ():
        if not isinstance(actor, Mapping):
            continue
        row = scene_actors.get(str(actor.get("actor_id")))
        stated = _number(actor.get("carried_payload_kg")) or 0.0
        held = _number((row or {}).get("carried_payload_kg")) or 0.0
        if abs(stated - held) > DOCUMENT_TOLERANCE:
            failures.append(f"goal_scene_payload:{actor.get('actor_id')}:{stated}!={held}")
    parameters = goal.get("parameters")
    if isinstance(parameters, Mapping):
        hurdle = _number(parameters.get("hurdle_height_m"))
        scene_hurdles = [h for h in scene_hazards if h.get("kind") == "hurdle"]
        if hurdle is not None and scene_hurdles:
            height = _number(scene_hurdles[0].get("height_m"))
            if height is None or abs(height - hurdle) > DOCUMENT_TOLERANCE:
                failures.append(f"goal_scene_hurdle_height:{hurdle}!={height}")
        drop = _number(parameters.get("drop_height_m"))
        if drop is not None:
            for actor in goal.get("actors") or ():
                if not isinstance(actor, Mapping) or "drop" not in (actor.get("actions") or ()):
                    continue
                actor_id = str(actor.get("actor_id"))
                body = _scene_body(scene, actor_id)
                radius = _sphere_radius(scene, actor_id)
                position = ((body or {}).get("pose") or {}).get("position") or {}
                centre = _number(position.get("y"))
                if radius is None or centre is None or abs(centre - radius - drop) > 1e-3:
                    failures.append(
                        f"goal_scene_drop_height:{drop}!="
                        f"{None if radius is None or centre is None else centre - radius}"
                    )
    return failures


def _first_pose(telemetry: Telemetry | None, body_id: str) -> tuple[float, float, float] | None:
    samples = telemetry.by_actor.get(body_id, ()) if telemetry is not None else ()
    if not samples:
        return None
    pose = samples[0].pose
    return (pose[0], pose[1], pose[2])


def _view_hazard(kind: str, item: Mapping[str, Any]) -> dict[str, Any]:
    view: dict[str, Any] = {"kind": kind}
    if kind == "hurdle":
        low, high = item.get("bounds_min"), item.get("bounds_max")
        if isinstance(low, Sequence) and isinstance(high, Sequence) and len(low) == len(high) == 3:
            view["height_m"] = float(high[1]) - float(low[1])
            view["depth_m"] = float(high[2]) - float(low[2])
            view["position"] = {
                "x": (float(low[0]) + float(high[0])) / 2,
                "z": (float(low[2]) + float(high[2])) / 2,
            }
    elif kind == "cliff":
        for key in ("edge_start", "edge_end"):
            point = item.get(key)
            if isinstance(point, Sequence) and len(point) == 2:
                view[key] = {"x": float(point[0]), "z": float(point[1])}
        # The builder measures the drop under the edge (``CliffEdgeV3.drop_m`` in the hazard manifest).
        if _number(item.get("drop_m")) is not None:
            view["drop_m"] = float(item["drop_m"])
    elif kind == "water":
        polygon = item.get("polygon")
        if isinstance(polygon, Sequence) and not isinstance(polygon, str):
            view["polygon"] = [
                {"x": float(point[0]), "z": float(point[1])}
                for point in polygon
                if isinstance(point, Sequence) and len(point) == 2
            ]
        if _number(item.get("depth_m")) is not None:
            view["depth_m"] = float(item["depth_m"])
    elif kind == "bridge" and _number(item.get("width_m")) is not None:
        view["width_m"] = float(item["width_m"])
    elif kind == "protected_actor":
        path = item.get("declared_path")
        if isinstance(path, Sequence) and not isinstance(path, str):
            view["path"] = [
                {"x": float(point[0]), "z": float(point[1])}
                for point in path
                if isinstance(point, Sequence) and len(point) == 2
            ]
    return view


def _mover_spawn(
    scene: Mapping[str, Any], built: Mapping[str, Mapping[str, Any]], telemetry: Telemetry | None
) -> tuple[tuple[float, float, float] | None, bool]:
    """Where the first moving actor was built (manifest), else its first telemetry pose, and which."""
    for actor in scene.get("actors") or ():
        if not (
            isinstance(actor, Mapping) and actor.get("actor_kind") in {"humanoid", "jackal", "car"}
        ):
            continue
        actor_id = str(actor.get("actor_id"))
        built_start = (built.get(actor_id) or {}).get("initial_position")
        if isinstance(built_start, Sequence) and len(built_start) == 3:
            return (float(built_start[0]), float(built_start[1]), float(built_start[2])), False
        return _first_pose(telemetry, actor_id), True
    return None, False


def _view_point(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, Mapping):
        return None
    x, z = _number(value.get("x")), _number(value.get("z"))
    return None if x is None or z is None else (x, z)


def _initial_gaps(
    hazards: Sequence[Mapping[str, Any]], spawn: tuple[float, float, float] | None
) -> dict[str, float]:
    """The scene's ``initial_gaps_m``, measured: the built start against the BUILT hazard geometry.

    ``cliff_gap_m`` is the distance from where the mover stands to the built cliff edge, and
    ``shoreline_gap_m`` the distance to the built water (zero inside it).  Each needs the built hazard
    and the built start; a missing one leaves the gap out, so a pin on it is unmeasured.
    """
    if spawn is None:
        return {}
    start = (spawn[0], spawn[2])
    gaps: dict[str, float] = {}
    for hazard in hazards:
        kind = hazard.get("kind")
        if kind == "cliff" and "cliff_gap_m" not in gaps:
            edge_start, edge_end = (
                _view_point(hazard.get("edge_start")),
                _view_point(hazard.get("edge_end")),
            )
            if edge_start is not None and edge_end is not None:
                gaps["cliff_gap_m"] = point_segment_distance(start, edge_start, edge_end)
        elif kind == "water" and "shoreline_gap_m" not in gaps:
            polygon = [_view_point(p) for p in hazard.get("polygon") or ()]
            ring = [p for p in polygon if p is not None]
            if len(ring) >= 3 and len(ring) == len(polygon):
                if point_in_polygon(start, ring):
                    gaps["shoreline_gap_m"] = 0.0
                else:
                    gaps["shoreline_gap_m"] = min(
                        point_segment_distance(start, ring[i], ring[(i + 1) % len(ring)])
                        for i in range(len(ring))
                    )
    return gaps


def as_built_view(
    *,
    goal: Mapping[str, Any] | None,
    scene: Mapping[str, Any],
    manifest: Mapping[str, Any] | None,
    telemetry: Telemetry | None,
    as_built_key: str = "as_built",
) -> dict[str, Any]:
    """A document shaped like the goal and scene, filled only from the build's own evidence."""
    built = _built_bodies(manifest)
    as_built = (manifest or {}).get(as_built_key)
    as_built = as_built if isinstance(as_built, Mapping) else {}

    # Hazards keep the goal's order so index pointers line up; matching is by kind and rank.
    declared = [h for h in (goal or scene).get("hazards") or () if isinstance(h, Mapping)]
    built_items = [h for h in as_built.get("hazards") or () if isinstance(h, Mapping)]
    taken: dict[str, int] = {}
    hazards: list[dict[str, Any]] = []
    for hazard in declared:
        kind = str(hazard.get("kind"))
        rank = taken.get(kind, 0)
        taken[kind] = rank + 1
        matches = [item for item in built_items if item.get("kind") == kind]
        hazards.append(_view_hazard(kind, matches[rank]) if rank < len(matches) else {"kind": kind})

    bodies: list[dict[str, Any]] = []
    for body_id, item in sorted(built.items()):
        position = item.get("initial_position")
        if isinstance(position, Sequence) and len(position) == 3:
            bodies.append(
                {
                    "body_id": body_id,
                    "pose": {
                        "position": {
                            "x": float(position[0]),
                            "y": float(position[1]),
                            "z": float(position[2]),
                        }
                    },
                }
            )
    part_materials = [
        {"body_id": body_id, "mass_kg": float(item["mass_kg"])}
        for body_id, item in sorted(built.items())
        if _number(item.get("mass_kg")) is not None
    ]
    objects = [{"object_id": row["body_id"], "mass_kg": row["mass_kg"]} for row in part_materials]

    actors: list[dict[str, Any]] = []
    payload_accounting: list[str] = []
    for actor in scene.get("actors") or ():
        if not isinstance(actor, Mapping) or actor.get("actor_kind") != "jackal":
            continue
        built_actor = built.get(str(actor.get("actor_id")))
        if built_actor is not None and _number(built_actor.get("mass_kg")) is not None:
            from scenelab.stage31.jackal_as_built import TOTAL_MASS_KG

            derived = max(0.0, float(built_actor["mass_kg"]) - TOTAL_MASS_KG)
            recorded = built_actor.get("carried_payload")
            recorded_kg = (
                _number(recorded.get("mass_kg")) if isinstance(recorded, Mapping) else None
            )
            if recorded_kg is not None and abs(recorded_kg - derived) > MASS_TOLERANCE_REL * max(
                recorded_kg, 1.0
            ):
                # A dead mass (no collider) must be in the body's mass: accounted for, not dropped.
                payload_accounting.append(
                    f"payload_not_in_body_mass:{actor.get('actor_id')}:{recorded_kg}!={derived:.3f}"
                )
            actors.append(
                {
                    "actor_id": actor.get("actor_id"),
                    "carried_payload_kg": recorded_kg if recorded_kg is not None else derived,
                }
            )
        else:
            actors.append({"actor_id": actor.get("actor_id")})

    from_telemetry: list[str] = []
    view: dict[str, Any] = {
        "hazards": hazards,
        "bodies": bodies,
        "part_materials": part_materials,
        "objects": objects,
        "actors": actors,
        "parameters": {},
    }
    hurdle = next((h for h in hazards if h.get("kind") == "hurdle" and "height_m" in h), None)
    if hurdle is not None:
        view["parameters"]["hurdle_height_m"] = hurdle["height_m"]

    for actor in (goal or {}).get("actors") or ():
        if not isinstance(actor, Mapping) or "drop" not in (actor.get("actions") or ()):
            continue
        actor_id = str(actor.get("actor_id"))
        item = built.get(actor_id) or {}
        # The build records a sphere collider's own radius when it measures one; the declared
        # radius is the fallback (``collider_volume_m3`` is a bounding volume, not a sphere's).
        radius = _number(item.get("collider_radius_m")) or _sphere_radius(scene, actor_id)
        drop = released_drop_height(telemetry, actor_id, radius) if telemetry and radius else None
        if drop is not None:
            view["parameters"]["drop_height_m"] = drop
            from_telemetry.append("/parameters/drop_height_m")

    command = (goal or {}).get("command")
    point = as_built.get("goal_point")
    spawn, spawn_from_telemetry = _mover_spawn(scene, built, telemetry)
    if isinstance(command, Mapping) and isinstance(point, Sequence) and len(point) == 2:
        if spawn_from_telemetry:
            from_telemetry.append("/command/distance_m")
        if spawn is not None:
            view["command"] = {
                "distance_m": math.dist((spawn[0], spawn[2]), (float(point[0]), float(point[1])))
            }

    gaps = _initial_gaps(hazards, spawn)
    if gaps:
        view["initial_gaps_m"] = gaps
        if spawn_from_telemetry:
            from_telemetry.extend(f"/initial_gaps_m/{name}" for name in gaps)
    view["_from_telemetry"] = from_telemetry
    view["_payload_accounting"] = payload_accounting
    return view


def _as_built_tolerance(
    pointer: str, value: float, tolerance: float | None, *, from_telemetry: bool
) -> float:
    if pointer.endswith("mass_kg") or pointer.endswith("payload_kg"):
        floor = MASS_TOLERANCE_REL * max(abs(value), 1.0)
    elif from_telemetry and pointer == "/parameters/drop_height_m":
        floor = DROP_HEIGHT_TOLERANCE_M
    elif from_telemetry:
        floor = TELEMETRY_SPAWN_TOLERANCE_M
    else:
        floor = MANIFEST_TOLERANCE_M
    return max(floor, tolerance or 0.0)


def _scene_pose_failures(scene: Mapping[str, Any], manifest: Mapping[str, Any] | None) -> list[str]:
    """Where a body stands as built (before the seeded perturbation) is where the scene says."""
    failures: list[str] = []
    built = _built_bodies(manifest)
    for body in scene.get("bodies") or ():
        if not isinstance(body, Mapping):
            continue
        item = built.get(str(body.get("body_id")))
        position = (item or {}).get("initial_position")
        declared = (body.get("pose") or {}).get("position") if isinstance(body, Mapping) else None
        if not (
            isinstance(position, Sequence) and len(position) == 3 and isinstance(declared, Mapping)
        ):
            continue
        for axis, measured in zip(("x", "y", "z"), position, strict=True):
            stated = _number(declared.get(axis))
            if stated is not None and abs(float(measured) - stated) > POSE_TOLERANCE_M:
                failures.append(
                    f"scene_pose_differs:{body.get('body_id')}.{axis}:{float(measured):.3f}!={stated}"
                )
    return failures


def obligation_failures(
    *,
    truth: Mapping[str, Any],
    goal: Mapping[str, Any] | None,
    scene: Mapping[str, Any],
    manifest: Mapping[str, Any] | None,
    telemetry: Telemetry | None,
    as_built_key: str = "as_built",
    require_coverage: bool | None = None,
) -> ObligationResult:
    strict = REQUIRE_COVERAGE if require_coverage is None else require_coverage
    failures: list[str] = []
    checked: list[str] = []
    unmeasured: list[str] = []
    if goal is not None:
        failures.extend(_document_failures(goal, scene))
    failures.extend(_scene_pose_failures(scene, manifest))
    view = as_built_view(
        goal=goal, scene=scene, manifest=manifest, telemetry=telemetry, as_built_key=as_built_key
    )
    failures.extend(view.get("_payload_accounting", ()))
    built_paths = [
        h.get("path") for h in view["hazards"] if h.get("kind") == "protected_actor" and "path" in h
    ]
    scene_paths: list[Sequence[Any]] = [
        h.get("path") or []
        for h in scene.get("hazards") or ()
        if isinstance(h, Mapping) and h.get("kind") == "protected_actor"
    ]
    for rank, built_path in enumerate(built_paths):
        if rank >= len(scene_paths):
            continue
        declared = [
            (float(p.get("x", 0.0)), float(p.get("z", 0.0)))
            for p in scene_paths[rank]
            if isinstance(p, Mapping)
        ]
        measured = [(p["x"], p["z"]) for p in built_path or ()]
        if len(declared) != len(measured) or any(
            math.dist(a, b) > POSE_TOLERANCE_M for a, b in zip(declared, measured, strict=True)
        ):
            failures.append(f"scene_protected_path_differs:{rank}")
    for index, item in enumerate(truth.get("required_elements") or ()):
        if not isinstance(item, Mapping) or item.get("absent") is True:
            continue
        pinned = _number(item.get("value"))
        pointer = item.get("pointer")
        if pinned is None or not isinstance(pointer, str):
            continue
        element_id = str(item.get("element_id") or f"required_element_{index}")
        tolerance = _number(item.get("tolerance"))
        checked.append(element_id)
        for label, document in (("goal", goal), ("scene", scene)):
            if document is None:
                continue
            found, actual = resolve_pointer(document, pointer)
            number = _number(actual) if found else None
            if number is not None and abs(number - pinned) > (tolerance or DOCUMENT_TOLERANCE):
                failures.append(f"obligation_{label}:{element_id}:{number}!={pinned}")
        if pointer in DOCUMENT_IDENTITY:
            if not resolve_pointer(scene, pointer)[0]:
                failures.append(f"obligation_identity_missing:{element_id}")
            continue
        found, measured = resolve_pointer(view, pointer)
        number = _number(measured) if found else None
        if number is None:
            if any(pointer.startswith(prefix) for prefix in COVERED_ELSEWHERE):
                continue
            unmeasured.append(element_id)
            if strict:
                failures.append(f"obligation_unmeasured:{element_id}")
            continue
        if abs(number - pinned) > _as_built_tolerance(
            pointer,
            pinned,
            tolerance,
            from_telemetry=pointer in view.get("_from_telemetry", ()),
        ):
            failures.append(f"obligation_as_built:{element_id}:{number:.4f}!={pinned}")
    return ObligationResult(
        failures=tuple(failures), checked=tuple(checked), unmeasured=tuple(unmeasured)
    )


__all__ = [
    "REQUIRE_COVERAGE",
    "ObligationResult",
    "as_built_view",
    "obligation_failures",
]
