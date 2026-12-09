"""Physics settings that a builder sets but a saved episode scene loses (S1, 29 Oct).

Solver iterations, velocity iterations, the sleep threshold and the car's wheel sub-steps are set
through properties or methods with no serialised field, so a loaded episode ran with Unity's defaults
while a runtime-built test ran with the intended values.  The runtime (``RuntimePhysicsSettingsV3``,
lane D) re-applies them and writes what it read back into the episode receipt:

    runtime_physics_settings = {
        "applied": true,
        "articulations": [{"actor_id", "body", "kind", "solver_iterations",
                           "solver_velocity_iterations", "sleep_threshold"}, ...],
        "bodies":        [{"body_id", "kind", "solver_iterations", "solver_velocity_iterations",
                           "sleep_threshold"}, ...],
        "vehicles":      [{"actor_id", "kind": "car", "applied", "speed_threshold", "steps_below",
                           "steps_above"}, ...],
    }

Each entry's ``kind`` names a row of the lock's ``runtime_physics_settings`` table; every field of
the row must equal the entry's.  An articulation or body entry may carry ``grasp``: the read-back
while a grasp joint exists (``ContactGatedGraspV3`` raises the held object and the holder's root to at
least 60/20 between the joint's creation and its removal, then restores); it must equal the row's
``grasp`` sub-table.  When the bundle's joint log shows a grasp, the held object's entry and the
holder-actor entries must carry ``grasp`` (reported until the flag flips, then required).  Every humanoid, Jackal and car actor and every dynamic body of the
scene must have an entry.  An actor whose manifest body is a labelled ``placeholder`` (lane A's
interim scripted-crossing pedestrian: a rigid capsule, no articulation) is built as a dynamic body,
so it must have a ``bodies`` entry at the ``dynamic_body`` row instead of an articulation entry; the
manifest carries it (``placeholder`` true and ``articulation_links`` 0), never the receipt; a
humanoid that is not labelled, or is built with its links, still needs its articulation entry.  The values are the runtime's own read-back (the verifier cannot read a
Unity body); the lock pins what they must be.  A receipt with no record is reported until
``REQUIRE_RUNTIME_PHYSICS_SETTINGS`` flips (RC0), then fails closed; a record that is present and
wrong fails now.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from typing import Any, Final

from scenelab.stage31.lock import THRESHOLDS

REQUIRE_RUNTIME_PHYSICS_SETTINGS: Final = bool(
    THRESHOLDS["strictness"]["REQUIRE_RUNTIME_PHYSICS_SETTINGS"]
)
FLOAT_TOLERANCE: Final = 1e-6
ACTOR_KIND_TO_ROW: Final = {"humanoid": "humanoid", "jackal": "jackal_articulation"}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def intended() -> Mapping[str, Mapping[str, Any]]:
    table = THRESHOLDS["runtime_physics_settings"]
    assert isinstance(table, Mapping)
    return table


def _entry_failures(label: str, entry: Mapping[str, Any]) -> list[str]:
    kind = entry.get("kind")
    row = intended().get(kind) if isinstance(kind, str) else None
    if row is None:
        return [f"{label}:unpinned_kind:{kind}"]
    failures = _compare(label, entry, row)
    grasp_row = row.get("grasp")
    grasp = entry.get("grasp")
    if grasp is not None:
        if not isinstance(grasp_row, Mapping):
            failures.append(f"{label}:grasp:not_pinned")
        elif not isinstance(grasp, Mapping):
            failures.append(f"{label}:grasp:malformed")
        else:
            failures += _compare(f"{label}.grasp", grasp, grasp_row)
    return failures


def _compare(label: str, entry: Mapping[str, Any], row: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    for field, want in row.items():
        if field == "grasp":
            continue
        got = _number(entry.get(field))
        if got is None:
            failures.append(f"{label}:{field}:missing")
        elif abs(got - float(want)) > FLOAT_TOLERANCE:
            failures.append(f"{label}:{field}:{got:g}!={float(want):g}")
    return failures


def _entries(record: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    value = record.get(key)
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def runtime_physics_findings(
    receipt: Mapping[str, Any] | None,
    scene: Mapping[str, Any] | None,
    grasped: Collection[str] = (),
    placeholders: Collection[str] = (),
) -> tuple[bool, list[str], list[str]]:
    """(record present, failures, grasp phases not recorded).

    ``grasped`` are the objects the joint log shows a grasp joint on.  Failures are empty when the
    record is complete and as pinned; the third list names the entries that lack the ``grasp``
    read-back although a grasp happened (required once the flag flips).  ``placeholders`` are the
    ids of manifest bodies labelled ``placeholder`` (see the module docstring).
    """
    record = (receipt or {}).get("runtime_physics_settings")
    if not isinstance(record, Mapping):
        return False, [], []
    failures: list[str] = []
    missing_grasp: list[str] = []
    if record.get("applied") is not True:
        failures.append("not_applied")
    articulations = _entries(record, "articulations")
    bodies = _entries(record, "bodies")
    vehicles = _entries(record, "vehicles")
    for index, entry in enumerate(articulations):
        failures += _entry_failures(f"articulation[{entry.get('actor_id', index)}]", entry)
    for index, entry in enumerate(bodies):
        failures += _entry_failures(f"body[{entry.get('body_id', index)}]", entry)
    for index, entry in enumerate(vehicles):
        label = f"vehicle[{entry.get('actor_id', index)}]"
        if entry.get("applied") is not True:
            failures.append(f"{label}:not_applied")
        failures += _entry_failures(label, entry)
    if scene is not None:
        have_articulations = {str(entry.get("actor_id")) for entry in articulations}
        have_vehicles = {str(entry.get("actor_id")) for entry in vehicles}
        have_bodies = {str(entry.get("body_id")) for entry in bodies}
        for actor in scene.get("actors") or ():
            if not isinstance(actor, Mapping):
                continue
            actor_id, kind = str(actor.get("actor_id")), actor.get("actor_kind")
            if kind in ACTOR_KIND_TO_ROW and actor_id in placeholders:
                if actor_id not in have_bodies:
                    failures.append(f"body[{actor_id}]:no_entry")
            elif kind in ACTOR_KIND_TO_ROW and actor_id not in have_articulations:
                failures.append(f"articulation[{actor_id}]:no_entry")
            if kind == "car" and actor_id not in have_vehicles:
                failures.append(f"vehicle[{actor_id}]:no_entry")
        # A Jackal or humanoid is listed in ``scene.bodies`` as well as an actor (cap 7 declares
        # the Jackal as a dynamic body); the receipt carries it once, as its articulation entry,
        # which is checked above.  A rigid placeholder humanoid has no articulation and keeps
        # its body entry.
        articulated_actors = {
            str(actor.get("actor_id"))
            for actor in scene.get("actors") or ()
            if isinstance(actor, Mapping)
            and actor.get("actor_kind") in ACTOR_KIND_TO_ROW
            and str(actor.get("actor_id")) not in placeholders
        }
        for body in scene.get("bodies") or ():
            if (
                isinstance(body, Mapping)
                and body.get("body_kind") == "dynamic"
                and str(body.get("body_id")) not in have_bodies
                and str(body.get("body_id")) not in articulated_actors
            ):
                failures.append(f"body[{body.get('body_id')}]:no_entry")
    if grasped:
        for entry in bodies:
            if str(entry.get("body_id")) in grasped and "grasp" not in entry:
                missing_grasp.append(f"body[{entry.get('body_id')}]:grasp_not_recorded")
        for entry in articulations:
            if "grasp" not in entry:
                missing_grasp.append(f"articulation[{entry.get('actor_id')}]:grasp_not_recorded")
    return True, failures, missing_grasp


def runtime_physics_passes(
    recorded: bool,
    failures: list[str],
    missing_grasp: Collection[str] = (),
    *,
    required: bool,
) -> bool:
    if not recorded:
        return not required
    return not failures and not (required and missing_grasp)


def placeholder_body_ids(bodies: Collection[Any] | None) -> set[str]:
    """Ids of the manifest bodies labelled ``placeholder`` and built rigid (no articulation links).

    A labelled stand-in that is still the 15-link humanoid (cap 8/9 control side) is not one.
    """
    return {
        str(body.get("id"))
        for body in bodies or ()
        if isinstance(body, Mapping)
        and body.get("placeholder") is True
        and body.get("articulation_links") == 0
    }


__all__ = [
    "REQUIRE_RUNTIME_PHYSICS_SETTINGS",
    "placeholder_body_ids",
    "runtime_physics_findings",
    "runtime_physics_passes",
]
