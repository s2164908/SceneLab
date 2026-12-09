"""The DiffEngine and event router (03 §8.3; spine v2 S3.6): the true invalidation events of a patch.

The DiffEngine compares a parent spec with its child, field by field, and maps every change to the
events of the 03 §8.3 table.  It never reads a patch's ``declared_events``; comparing the two is the
conformance check, logged and never used to deny (03 §7.3).  All cells log events and every child
re-runs every gate; the table's forced re-checks tell the critics what to re-examine and void stale
critiques, and in Hy the router notifies owners and services.  Deterministic; no model.

Changes the 03 §8.3 table does not name (design judgment, frozen at Prereg-1):

* rooms, openings, the tile grid and the yard extent raise ``PLACEMENT_CHANGED``, like shell
  features: they move walls and floor, so the pre-check, DM1 to DM3 and OB-PROX must re-run;
* a motif change raises ``PLACEMENT_CHANGED`` (its members move), and ``ASSET_CHANGED`` too when the
  motif's assets change;
* adding or removing a mover also raises ``MOTION_CHANGED``;
* zone geometry and membership, provenance and the schema constants raise nothing: they change
  ownership or records, not the built scene.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import (
    Obb2,
    obb_overlap_depth,
    point_segment_distance,
    segment_rect,
)
from scenelab.contracts.v2.patch import EventKind
from scenelab.contracts.v2.precheck import CORRIDOR_MARGIN_M
from scenelab.contracts.v2.scene import SceneSpec

E = EventKind


@dataclass(frozen=True)
class EventRule:
    """One row of 03 §8.3: the gates a child must have re-examined, and whom Hy notifies."""

    rechecks: tuple[str, ...]
    hy_notifies: tuple[str, ...]


# Gate names follow the verifier's registry (S3-B12): "PRECHECK", DM1..DM6 with their sub-gates,
# LPI, OB-*, "PROP_DISPLACEMENT", "LUMINANCE", "EXPOSURE", "VISION"; "ALL" means every gate.
# Hy notification targets: "composition", "lighting_service", "robot_owner", "zone_owners",
# "robot_owner_if_near_corridor", "robot_owner_if_in_corridor", "owners_in_new_corridor", "all".
EVENT_TABLE: Final[dict[EventKind, EventRule]] = {
    E.PLACEMENT_CHANGED: EventRule(
        ("PRECHECK", "DM1", "DM2", "DM3", "OB-PROX"),
        ("composition", "lighting_service", "robot_owner_if_near_corridor"),
    ),
    E.SHADOW_FLAGS_CHANGED: EventRule(("DM1", "OB-SHADOW"), ("lighting_service",)),
    E.MATERIAL_CHANGED: EventRule(("LUMINANCE", "EXPOSURE", "VISION"), ("lighting_service",)),
    E.NAV_ROLE_CHANGED: EventRule(("DM2", "DM3"), ("composition", "robot_owner")),
    E.PHYSICS_CHANGED: EventRule(
        ("DM2", "PROP_DISPLACEMENT", "DM3_IF_IN_CORRIDOR"), ("robot_owner_if_in_corridor",)
    ),
    E.ROBOT_PARAMS_CHANGED: EventRule(
        ("DM2a", "DM3", "DM4", "DM5", "DM6"), ("robot_owner", "composition")
    ),
    E.MOTION_CHANGED: EventRule(
        ("DM1", "DM2", "DM3", "DM4", "DM5", "DM6", "OB-MOVE"),
        ("lighting_service", "composition", "owners_in_new_corridor"),
    ),
    E.LIGHT_CHANGED: EventRule(("DM1", "LPI", "OB-LIGHT", "LUMINANCE"), ()),
    E.ASSET_CHANGED: EventRule(("ALL",), ("all",)),
    E.CAMERA_CHANGED: EventRule((), ()),
}

NEAR_CORRIDOR_M: Final = 1.5  # PLACEMENT_CHANGED notifies the robot owner within this distance


# --- flattening and diffing ----------------------------------------------------------------------
def _escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def flatten(node: Any, prefix: str = "") -> dict[str, Any]:
    """Leaf pointers of a JSON value; an empty container is a leaf, so it is never lost."""
    if isinstance(node, dict) and node:
        out: dict[str, Any] = {}
        for key, value in node.items():
            out.update(flatten(value, f"{prefix}/{_escape(str(key))}"))
        return out
    if isinstance(node, list) and node:
        out = {}
        for i, value in enumerate(node):
            out.update(flatten(value, f"{prefix}/{i}"))
        return out
    return {prefix: node}


def changed_pointers(parent: Mapping[str, Any], child: Mapping[str, Any]) -> list[str]:
    """Leaf pointers whose value differs (added, removed or changed), sorted."""
    a, b = flatten(dict(parent)), flatten(dict(child))
    return sorted(p for p in a.keys() | b.keys() if a.get(p, _MISSING) != b.get(p, _MISSING))


class _Missing:
    def __repr__(self) -> str:
        return "<missing>"


_MISSING: Final = _Missing()


def _tokens(pointer: str) -> list[str]:
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer.split("/")[1:]]


def events_of_pointer(pointer: str) -> set[EventKind]:
    """The events a change at one leaf pointer raises (entity additions are handled separately)."""
    t = _tokens(pointer)
    head = t[0] if t else ""
    if head == "objects" and len(t) >= 3:
        section = t[2]
        if section in ("transform", "support"):
            return {E.PLACEMENT_CHANGED}
        if section == "asset_id":
            return {E.ASSET_CHANGED}
        if section == "render":
            if len(t) >= 4 and t[3] == "material_variant":
                return {E.MATERIAL_CHANGED}
            return {E.SHADOW_FLAGS_CHANGED}
        if section == "nav":
            return {E.NAV_ROLE_CHANGED}
        if section == "physics":
            return {E.PHYSICS_CHANGED}
        if section == "motion":
            return {E.MOTION_CHANGED}
        return set()  # zone_id: ownership only
    if head == "robots" and len(t) >= 3:
        section = t[2]
        if section in ("params", "payload"):
            return {E.ROBOT_PARAMS_CHANGED}
        if section in ("spawn", "goal", "waypoints", "max_speed_m_s"):
            return {E.MOTION_CHANGED}
        if section == "render":
            return {E.SHADOW_FLAGS_CHANGED}
        return set()
    if head == "lighting":
        return {E.LIGHT_CHANGED}
    if head == "navigation":
        return {E.NAV_ROLE_CHANGED}
    if head == "presentation_camera":
        return {E.CAMERA_CHANGED}
    if head == "shell":
        return {E.PLACEMENT_CHANGED}
    if head == "motifs":
        if "asset_id" in t or "asset_ids" in t:
            return {E.PLACEMENT_CHANGED, E.ASSET_CHANGED}
        return {E.PLACEMENT_CHANGED}
    return set()  # zones, provenance, constants


@dataclass(frozen=True)
class Diff:
    changed: tuple[str, ...]
    events: frozenset[EventKind]
    pointers_by_event: Mapping[EventKind, tuple[str, ...]]
    added_objects: tuple[str, ...]
    removed_objects: tuple[str, ...]
    rechecks: frozenset[str]
    declared: frozenset[EventKind] = frozenset()
    undeclared: frozenset[EventKind] = field(default_factory=frozenset)  # true, not declared
    overdeclared: frozenset[EventKind] = field(default_factory=frozenset)  # declared, not true

    @property
    def conforms(self) -> bool:
        return not self.undeclared and not self.overdeclared


def diff(parent: SceneSpec, child: SceneSpec, declared: Iterable[EventKind] = ()) -> Diff:
    """The true events of ``parent -> child`` and the conformance of ``declared``."""
    pdoc, cdoc = parent.model_dump(mode="json"), child.model_dump(mode="json")
    added = tuple(sorted(set(child.objects) - set(parent.objects)))
    removed = tuple(sorted(set(parent.objects) - set(child.objects)))
    by_event: dict[EventKind, set[str]] = {}
    changed = changed_pointers(pdoc, cdoc)
    entity_change = set(added) | set(removed)
    for pointer in changed:
        t = _tokens(pointer)
        if t[0] == "objects" and t[1] in entity_change:
            continue  # handled as an addition or removal below
        for ev in events_of_pointer(pointer):
            by_event.setdefault(ev, set()).add(pointer)
    for oid in added + removed:
        ptr = f"/objects/{oid}"
        by_event.setdefault(E.PLACEMENT_CHANGED, set()).add(ptr)
        obj = child.objects.get(oid) or parent.objects[oid]
        if obj.motion.kind != "none":
            by_event.setdefault(E.MOTION_CHANGED, set()).add(ptr)
    events = frozenset(by_event)
    rechecks = frozenset(g for ev in events for g in EVENT_TABLE[ev].rechecks)
    declared_set = frozenset(declared)
    return Diff(
        changed=tuple(changed),
        events=events,
        pointers_by_event={ev: tuple(sorted(ps)) for ev, ps in sorted(by_event.items())},
        added_objects=added,
        removed_objects=removed,
        rechecks=rechecks,
        declared=declared_set,
        undeclared=events - declared_set,
        overdeclared=declared_set - events,
    )


# --- the Hy router ------------------------------------------------------------------------------
def _route_points(spec: SceneSpec) -> list[list[tuple[float, float]]]:
    return [
        [
            (r.spawn.position.x, r.spawn.position.z),
            *((w.x, w.z) for w in r.waypoints),
            (r.goal.x, r.goal.z),
        ]
        for r in spec.robots.values()
    ]


def _footprint(spec: SceneSpec, catalogue: Catalogue, oid: str) -> Obb2 | None:
    obj = spec.objects.get(oid)
    if obj is None:
        return None
    size = catalogue.assets[obj.asset_id].size_m
    s, p = obj.transform.uniform_scale, obj.transform.position
    return Obb2(p.x, p.z, size.x * s / 2, size.z * s / 2, obj.transform.yaw_deg)


def _distance_to_routes(box: Obb2, spec: SceneSpec) -> float:
    best = math.inf
    for route in _route_points(spec):
        for a, b in pairwise(route):
            for corner in box.corners():
                best = min(best, point_segment_distance(corner, a, b))
            best = min(best, point_segment_distance((box.cx, box.cz), a, b))
    return best


def _in_corridor(box: Obb2, spec: SceneSpec, catalogue: Catalogue) -> bool:
    for robot, route in zip(spec.robots.values(), _route_points(spec), strict=True):
        half = catalogue.robot_prefabs[robot.prefab_id].half_width_m + CORRIDOR_MARGIN_M
        for a, b in pairwise(route):
            rect = segment_rect(a, b, half)
            if rect is not None and obb_overlap_depth(rect, box) > 1e-6:
                return True
    return False


def hy_notifications(
    d: Diff, parent: SceneSpec, child: SceneSpec, catalogue: Catalogue
) -> dict[EventKind, tuple[str, ...]]:
    """Whom Hy notifies per event (03 §8.3), resolved to role names of the Hy write map; the
    zone owners are the ``owner_role`` of each zone.  Hy-inv computes the same and sends nothing."""
    zone_roles = sorted({z.owner_role for z in child.zones.values()})
    out: dict[EventKind, tuple[str, ...]] = {}

    def objects_of(ev: EventKind) -> set[str]:
        return {_tokens(p)[1] for p in d.pointers_by_event.get(ev, ()) if p.startswith("/objects/")}

    for ev in sorted(d.events):
        roles: set[str] = set()
        for target in EVENT_TABLE[ev].hy_notifies:
            if target in ("composition", "lighting_service", "robot_owner"):
                roles.add(target)
            elif target == "all":
                roles.update({"composition", "lighting_service", "robot_owner", *zone_roles})
            elif target in ("robot_owner_if_near_corridor", "robot_owner_if_in_corridor"):
                for oid in objects_of(ev):
                    for spec in (parent, child):
                        box = _footprint(spec, catalogue, oid)
                        if box is None:
                            continue
                        near = (
                            _distance_to_routes(box, child) <= NEAR_CORRIDOR_M
                            if target.endswith("near_corridor")
                            else _in_corridor(box, child, catalogue)
                        )
                        if near:
                            roles.add("robot_owner")
            elif target == "owners_in_new_corridor":
                for oid in child.objects:
                    box = _footprint(child, catalogue, oid)
                    if box is not None and _in_corridor(box, child, catalogue):
                        zone = child.zones.get(child.objects[oid].zone_id)
                        if zone is not None:
                            roles.add(zone.owner_role)
        out[ev] = tuple(sorted(roles))
    return out
