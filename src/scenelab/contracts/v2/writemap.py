"""``RoleWriteMap`` (03 §7.4; spine v2 S3.5): which role may write which pointer prefix.

Every writable pointer belongs to one *write class* (a row of the 03 §7.4 table, split where an
organisation splits it).  An organisation's write map assigns each class to exactly one role, or to
the scoped owners (zone owners in Hi and Hy, object owners in Hi-obj).  The Study 1 planner and
evolution, SC, S\\* and S\\*-struct use the ``all`` map: every role writes every class.

Validation step 1 checks every op against the caller's classes; step 1b (Study 2 zone
organisations) resolves ``/objects/{id}/...`` to the owner of the object's zone in the *parent*
spec (Hi, Hy) or to the object's own owner (Hi-obj), requires a zone owner's ``add_object`` to use
its own zone, and (after application) rejects a zone owner's placement whose footprint leaves its
zone.  Zone-scoped access is frozen in Prereg-2 (03 §16 open item 9).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Annotated, Any, Final, Literal

from pydantic import Field, model_validator

from scenelab.contracts.common import ContractModel
from scenelab.contracts.errors import FieldError
from scenelab.contracts.v2.common import EntityId, RoleName, SchemaVersionV2
from scenelab.contracts.v2.errors import field_error
from scenelab.contracts.v2.patch import (
    AddObjectOp,
    AddOp,
    ApplyMotifOp,
    MoveObjectOp,
    RemoveObjectOp,
    RemoveOp,
    ReplaceOp,
    split_pointer,
)


class WriteClass(StrEnum):
    LAYOUT = "layout"  # /shell, /zones, object zone membership, /motifs, /provenance
    CAMERA = "camera"  # /presentation_camera
    OBJECT_PLACEMENT = "object_placement"  # asset_id, transform, support, render/material_variant
    OBJECT_PHYSICS = "object_physics"  # /objects/*/physics
    OBJECT_MOTION = "object_motion"  # /objects/*/motion
    OBJECT_SHADOW_FLAGS = "object_shadow_flags"  # /objects/*/render/{cast,receive}_shadows
    ROBOT_RENDER = "robot_render"  # /robots/*/render
    LIGHTING = "lighting"  # /lighting/*
    OBJECT_NAV = "object_nav"  # /objects/*/nav
    NAVIGATION = "navigation"  # /navigation
    ROBOT_PHYSICS = "robot_physics"  # /robots/*/{params, payload}
    ROBOT_MOTION = "robot_motion"  # /robots/*/{spawn, goal, waypoints, max_speed_m_s}


# The pointer prefixes each class may write, as the roles are told them (the "pointer allowlist" of
# 03 §7.4: evolution, S* and S*-struct receive the same list).  ``classify_pointer`` decides; a test keeps
# every prefix here classified to its own class.
ALLOWLIST: Final[dict[WriteClass, tuple[str, ...]]] = {
    WriteClass.LAYOUT: ("/shell/rooms", "/shell/openings", "/shell/features", "/zones", "/motifs"),
    WriteClass.CAMERA: ("/presentation_camera",),
    WriteClass.OBJECT_PLACEMENT: (
        "/objects/{id}/asset_id",
        "/objects/{id}/transform",
        "/objects/{id}/support",
        "/objects/{id}/render/material_variant",
    ),
    WriteClass.OBJECT_PHYSICS: ("/objects/{id}/physics",),
    WriteClass.OBJECT_MOTION: ("/objects/{id}/motion",),
    WriteClass.OBJECT_SHADOW_FLAGS: (
        "/objects/{id}/render/cast_shadows",
        "/objects/{id}/render/receive_shadows",
    ),
    WriteClass.ROBOT_RENDER: ("/robots/{id}/render",),
    WriteClass.LIGHTING: ("/lighting/sun", "/lighting/lights"),
    WriteClass.OBJECT_NAV: ("/objects/{id}/nav",),
    WriteClass.NAVIGATION: ("/navigation",),
    WriteClass.ROBOT_PHYSICS: ("/robots/{id}/params", "/robots/{id}/payload"),
    WriteClass.ROBOT_MOTION: (
        "/robots/{id}/spawn",
        "/robots/{id}/goal",
        "/robots/{id}/waypoints",
        "/robots/{id}/max_speed_m_s",
    ),
}


def pointer_allowlist(classes: Iterable[WriteClass]) -> list[str]:
    """The pointer prefixes a role holding ``classes`` may write, in class order."""
    held = set(classes)
    return [prefix for cls in WriteClass if cls in held for prefix in ALLOWLIST[cls]]


# Classes whose pointers name one object (``/objects/{id}/...``): scoped in Hi, Hi-obj and Hy.
OBJECT_CLASSES: Final[frozenset[WriteClass]] = frozenset(
    {
        WriteClass.OBJECT_PLACEMENT,
        WriteClass.OBJECT_PHYSICS,
        WriteClass.OBJECT_MOTION,
        WriteClass.OBJECT_SHADOW_FLAGS,
        WriteClass.OBJECT_NAV,
    }
)

Organisation = Literal["all", "Fn", "Hi", "Hi-obj", "Hy", "Hy-inv"]


class RoleWriteMap(ContractModel):
    """One organisation's write map.  ``roles`` holds the fixed roles; ``scoped_classes`` are held
    by the zone owners (``scope = zone``: every ``owner_role`` named in ``/zones``) or the object
    owners (``scope = object``: given by the orchestrator's frozen partition)."""

    schema_version: SchemaVersionV2 = "2.0"
    organisation: Organisation
    roles: Annotated[dict[RoleName, list[WriteClass]], Field(min_length=1, max_length=8)]
    scope: Literal["none", "zone", "object"]
    scoped_classes: list[WriteClass] = Field(default_factory=list)

    @model_validator(mode="after")
    def _each_class_once(self) -> RoleWriteMap:
        if self.organisation == "all":
            if self.scope != "none" or self.scoped_classes:
                raise ValueError("the 'all' map has no scoped owners")
            for role, classes in self.roles.items():
                if set(classes) != set(WriteClass):
                    raise ValueError(f"in the 'all' map role {role!r} writes every class")
            return self
        seen: dict[WriteClass, str] = {}
        holders = [*self.roles.items(), ("<scoped>", self.scoped_classes)]
        for role, classes in holders:
            for cls in classes:
                if cls in seen:
                    raise ValueError(f"{cls.value} is assigned to both {seen[cls]} and {role}")
                seen[cls] = role
        missing = set(WriteClass) - set(seen)
        if missing:
            raise ValueError(f"write classes without a writer: {sorted(c.value for c in missing)}")
        if (self.scope == "none") != (not self.scoped_classes):
            raise ValueError("scoped_classes are given exactly when scope is zone or object")
        if self.scoped_classes and not set(self.scoped_classes) <= OBJECT_CLASSES:
            raise ValueError("only per-object classes can be held by scoped owners")
        return self


_W = WriteClass

WRITE_MAPS: Final[dict[str, RoleWriteMap]] = {
    m.organisation: m
    for m in (
        RoleWriteMap(organisation="all", roles={"all": list(WriteClass)}, scope="none"),
        # By function (Fn): Layout / Camera, Placement, Physics, Motion, Lighting (03 §4.2).
        RoleWriteMap(
            organisation="Fn",
            roles={
                "layout": [_W.LAYOUT],
                "camera": [_W.CAMERA],
                "placement": [_W.OBJECT_PLACEMENT],
                "physics": [_W.OBJECT_PHYSICS, _W.ROBOT_PHYSICS],
                "motion": [_W.OBJECT_MOTION, _W.OBJECT_NAV, _W.NAVIGATION, _W.ROBOT_MOTION],
                "lighting": [_W.OBJECT_SHADOW_FLAGS, _W.ROBOT_RENDER, _W.LIGHTING],
            },
            scope="none",
        ),
        # By object group (Hi): Supervisor, zone owners, lights owner, robot owner.
        RoleWriteMap(
            organisation="Hi",
            roles={
                "supervisor": [_W.LAYOUT, _W.CAMERA, _W.OBJECT_NAV, _W.NAVIGATION],
                "lights_owner": [_W.LIGHTING],
                "robot_owner": [_W.ROBOT_RENDER, _W.ROBOT_PHYSICS, _W.ROBOT_MOTION],
            },
            scope="zone",
            scoped_classes=[
                _W.OBJECT_PLACEMENT,
                _W.OBJECT_PHYSICS,
                _W.OBJECT_MOTION,
                _W.OBJECT_SHADOW_FLAGS,
            ],
        ),
        # One owner per object (Hi-obj, N = 5): Supervisor and the object owners.
        RoleWriteMap(
            organisation="Hi-obj",
            roles={
                "supervisor": [
                    _W.LAYOUT,
                    _W.CAMERA,
                    _W.ROBOT_RENDER,
                    _W.LIGHTING,
                    _W.OBJECT_NAV,
                    _W.NAVIGATION,
                    _W.ROBOT_PHYSICS,
                    _W.ROBOT_MOTION,
                ],
            },
            scope="object",
            scoped_classes=[
                _W.OBJECT_PLACEMENT,
                _W.OBJECT_PHYSICS,
                _W.OBJECT_MOTION,
                _W.OBJECT_SHADOW_FLAGS,
            ],
        ),
        *(
            # Hybrid along Unity's state ownership (Hy), and Hy without notifications (Hy-inv),
            # which differs only in the event router, not in who may write what (03 §8.4).
            RoleWriteMap(
                organisation=org,
                roles={
                    "composition": [_W.LAYOUT, _W.CAMERA, _W.OBJECT_NAV, _W.NAVIGATION],
                    "lighting_service": [_W.OBJECT_SHADOW_FLAGS, _W.ROBOT_RENDER, _W.LIGHTING],
                    "robot_owner": [_W.ROBOT_PHYSICS, _W.ROBOT_MOTION],
                },
                scope="zone",
                scoped_classes=[_W.OBJECT_PLACEMENT, _W.OBJECT_PHYSICS, _W.OBJECT_MOTION],
            )
            for org in ("Hy", "Hy-inv")
        ),
    )
}

# --- pointer classification --------------------------------------------------------------------
IMMUTABLE_TOP: Final[frozenset[str]] = frozenset(
    {"schema_version", "scene_id", "family", "units", "render_pipeline", "seed", "template_ref"}
)
# Containers whose members a generic add/remove may create or delete (token patterns; "*" = any
# key).  Objects and robots are not here: objects move only through typed ops, robots never.
_ADD_REMOVE_MAPS: Final[tuple[tuple[str, ...], ...]] = (
    ("shell", "rooms"),
    ("shell", "openings"),
    ("shell", "features"),
    ("shell", "tile_grid"),
    ("zones",),
    ("lighting", "lights"),
)
_REMOVE_ONLY_MAPS: Final[tuple[tuple[str, ...], ...]] = (("motifs",),)
_LISTS: Final[tuple[tuple[str, ...], ...]] = (
    ("shell", "rooms", "*", "polygon"),
    ("shell", "centreline"),
    ("robots", "*", "waypoints"),
    ("objects", "*", "motion", "keyframes"),
    ("navigation", "include_layers"),
    ("provenance", "exemplar_ids"),
    ("provenance", "asset_ids"),
    ("motifs", "*", "params", "asset_ids"),
)


def _matches(tokens: list[str], pattern: tuple[str, ...]) -> bool:
    return len(tokens) == len(pattern) and all(
        p == "*" or p == t for p, t in zip(pattern, tokens, strict=True)
    )


class PointerDenied(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def classify_pointer(tokens: list[str]) -> frozenset[WriteClass]:
    """The write classes a write at this pointer needs; :class:`PointerDenied` when no role may
    write it (immutable, template-owned or unknown)."""
    if not tokens:
        raise PointerDenied("the whole scene cannot be patched")
    head = tokens[0]
    if head in IMMUTABLE_TOP:
        raise PointerDenied(f"{head!r} is immutable")
    if head == "shell":
        if len(tokens) >= 2 and tokens[1] == "kind":
            raise PointerDenied("the shell kind is fixed by the family")
        return frozenset({WriteClass.LAYOUT})
    if head in ("zones", "motifs", "provenance"):
        return frozenset({WriteClass.LAYOUT})
    if head == "presentation_camera":
        return frozenset({WriteClass.CAMERA})
    if head == "navigation":
        return frozenset({WriteClass.NAVIGATION})
    if head == "lighting":
        if len(tokens) >= 2 and tokens[1] == "mode":
            raise PointerDenied("lighting is realtime-only")
        return frozenset({WriteClass.LIGHTING})
    if head == "objects":
        if len(tokens) < 3:
            raise PointerDenied("objects are added, removed and replaced with typed ops")
        section = tokens[2]
        if section == "zone_id":
            return frozenset({WriteClass.LAYOUT})
        if section in ("asset_id", "transform", "support"):
            return frozenset({WriteClass.OBJECT_PLACEMENT})
        if section == "physics":
            return frozenset({WriteClass.OBJECT_PHYSICS})
        if section == "motion":
            return frozenset({WriteClass.OBJECT_MOTION})
        if section == "nav":
            return frozenset({WriteClass.OBJECT_NAV})
        if section == "render":
            if len(tokens) == 3:
                return frozenset({WriteClass.OBJECT_PLACEMENT, WriteClass.OBJECT_SHADOW_FLAGS})
            if tokens[3] == "material_variant":
                return frozenset({WriteClass.OBJECT_PLACEMENT})
            if tokens[3] in ("cast_shadows", "receive_shadows"):
                return frozenset({WriteClass.OBJECT_SHADOW_FLAGS})
        raise PointerDenied(f"/objects/*/{'/'.join(tokens[2:])} is not writable")
    if head == "robots":
        if len(tokens) < 3:
            raise PointerDenied("robots are fixed by the GoalSpec (OB-ROBOT)")
        section = tokens[2]
        if section in ("prefab_id", "driver"):
            raise PointerDenied(f"robot {section} is template-owned")
        if section == "render":
            return frozenset({WriteClass.ROBOT_RENDER})
        if section in ("params", "payload"):
            return frozenset({WriteClass.ROBOT_PHYSICS})
        if section in ("spawn", "goal", "waypoints", "max_speed_m_s"):
            return frozenset({WriteClass.ROBOT_MOTION})
        raise PointerDenied(f"/robots/*/{section} is not writable")
    raise PointerDenied(f"{head!r} is not a writable field")


def check_generic_shape(op: ReplaceOp | AddOp | RemoveOp, tokens: list[str]) -> None:
    """Generic add/remove only on allowlisted containers; replace anywhere writable."""
    if op.op == "replace":
        return
    parent = tuple(tokens[:-1])
    if any(_matches(list(parent), p) for p in _LISTS):
        return
    if any(_matches(list(parent), p) for p in _ADD_REMOVE_MAPS):
        return
    if op.op == "remove" and any(_matches(list(parent), p) for p in _REMOVE_ONLY_MAPS):
        return
    if op.op == "add" and parent == ("motifs",):
        raise PointerDenied("motifs are added with apply_motif")
    raise PointerDenied(f"{op.op} is not allowed at {'/' + '/'.join(tokens)}; use replace")


# --- the access check (steps 1 and 1b) -----------------------------------------------------------
def _zone_owner_roles(parent: Mapping[str, Any]) -> dict[str, str]:
    """``{zone_id: owner_role}`` from a parent spec's JSON form."""
    zones = parent.get("zones") or {}
    return {zid: str(z.get("owner_role")) for zid, z in zones.items() if isinstance(z, dict)}


def _object_zone(parent: Mapping[str, Any], obj_id: str) -> str | None:
    obj = (parent.get("objects") or {}).get(obj_id)
    return obj.get("zone_id") if isinstance(obj, dict) else None


def _op_requirements(op: Any) -> list[tuple[str, frozenset[WriteClass], str | None]]:
    """``[(pointer, classes, object_id_or_None)]`` an op needs, or :class:`PointerDenied`."""
    if isinstance(op, ReplaceOp | AddOp | RemoveOp):
        tokens = split_pointer(op.path)
        classes = classify_pointer(tokens)
        check_generic_shape(op, tokens)
        obj = tokens[1] if tokens[0] == "objects" else None
        return [(op.path, classes, obj)]
    if isinstance(op, AddObjectOp):
        needed = {WriteClass.OBJECT_PLACEMENT}
        for section, cls in (
            ("physics", WriteClass.OBJECT_PHYSICS),
            ("motion", WriteClass.OBJECT_MOTION),
            ("nav", WriteClass.OBJECT_NAV),
        ):
            if getattr(op, section) is not None:
                needed.add(cls)
        if op.render is not None:
            needed.add(WriteClass.OBJECT_SHADOW_FLAGS)
        return [(f"/objects/{op.id}", frozenset(needed), op.id)]
    if isinstance(op, RemoveObjectOp | MoveObjectOp):
        return [(f"/objects/{op.id}", frozenset({WriteClass.OBJECT_PLACEMENT}), op.id)]
    if isinstance(op, ApplyMotifOp):
        return [(f"/motifs/{op.id}", frozenset({WriteClass.LAYOUT}), None)]
    raise PointerDenied(f"unknown op {op!r}")


def access_errors(
    ops: list[Any],
    *,
    write_map: RoleWriteMap,
    role: str,
    parent: Mapping[str, Any],
    object_owners: Mapping[str, str] | None = None,
) -> tuple[list[FieldError], list[FieldError]]:
    """Steps 1 and 1b before application: ``(step1_errors, step1b_errors)``."""
    step1: list[FieldError] = []
    step1b: list[FieldError] = []
    fixed = set(write_map.roles.get(role, []))
    zone_roles = _zone_owner_roles(parent)
    if write_map.scope == "zone":
        own_zones = {z for z, r in zone_roles.items() if r == role}
    else:
        own_zones = set()
    owned_objects = (
        {o for o, r in (object_owners or {}).items() if r == role}
        if write_map.scope == "object"
        else set()
    )
    # A fixed role is never also a scoped owner (a Composition that names itself a zone's owner
    # gains nothing).
    is_scoped = (bool(own_zones) or bool(owned_objects)) and role not in write_map.roles
    scoped = set(write_map.scoped_classes) if is_scoped else set()
    if not fixed and not is_scoped:
        step1.append(
            field_error(
                "", "unknown_role", f"role {role!r} has no writes in {write_map.organisation}"
            )
        )
        return step1, step1b
    for op in ops:
        try:
            reqs = _op_requirements(op)
        except PointerDenied as exc:
            pointer = getattr(op, "path", "") or ""
            step1.append(field_error(pointer, "access_denied", exc.message))
            continue
        for pointer, classes, obj in reqs:
            need_fixed = classes - fixed
            if not need_fixed:
                continue
            if not need_fixed <= scoped or obj is None:
                missing = sorted(c.value for c in need_fixed)
                step1.append(
                    field_error(pointer, "access_denied", f"role {role!r} may not write {missing}")
                )
                continue
            # Scoped write: the object must belong to the caller (step 1b).
            if write_map.scope == "zone":
                if isinstance(op, AddObjectOp):
                    if op.zone_id not in own_zones:
                        step1b.append(
                            field_error(
                                pointer + "/zone_id",
                                "zone_scope",
                                f"a zone owner adds objects to its own zone {sorted(own_zones)}",
                            )
                        )
                    continue
                zone = _object_zone(parent, obj)
                if zone not in own_zones:
                    step1b.append(
                        field_error(
                            pointer,
                            "zone_scope",
                            f"object {obj!r} is in zone {zone!r}, not owned by {role!r}",
                        )
                    )
            elif obj not in owned_objects:
                step1b.append(
                    field_error(pointer, "object_scope", f"object {obj!r} is not owned by {role!r}")
                )
    return step1, step1b


def scoped_zone_of(write_map: RoleWriteMap, role: str, parent: Mapping[str, Any]) -> set[str]:
    """The zones a role owns in the parent (empty unless the map is zone-scoped)."""
    if write_map.scope != "zone":
        return set()
    return {z for z, r in _zone_owner_roles(parent).items() if r == role}


def objects_touched(ops: list[Any]) -> set[EntityId]:
    """Object ids whose placement an op may change (for the zone-containment check)."""
    out: set[str] = set()
    for op in ops:
        if isinstance(op, AddObjectOp | MoveObjectOp):
            out.add(op.id)
        elif isinstance(op, ReplaceOp | AddOp | RemoveOp):
            tokens = split_pointer(op.path)
            if (
                len(tokens) >= 3
                and tokens[0] == "objects"
                and tokens[2]
                in (
                    "transform",
                    "asset_id",
                    "zone_id",
                )
            ):
                out.add(tokens[1])
    return out
