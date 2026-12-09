"""Validation of v2 roots and patches, identical in every cell, before any Unity job (03 §7.6).

Order (03 §7.6; the step number is reported with every rejection):

1. write permission against the cell's ``RoleWriteMap`` (``ACCESS_DENIED``);
1b. Study 2 zone organisations: zone- or object-scoped access before application, and zone
   containment after it (``ACCESS_DENIED``);
2. apply to a copy (``SPEC_INVALID`` for a missing target, ``ID_COLLISION``, ``UNKNOWN_ASSET``
   for an ``add_object`` asset);
3. schema (``SPEC_INVALID``);
4. catalogue (``UNKNOWN_ASSET``, including a ``template_ref.catalogue_sha256`` that is not the
   admitted catalogue's);
5. bounds and references: catalogue-dependent bounds, shell geometry, GoalSpec regions
   (``SPEC_INVALID``), references (``DANGLING_REFERENCE``), one id namespace (``ID_COLLISION``);
6. ``protected_ids``: removal and locked-field changes (``PROTECTED_ID``);
7. patch-ledger repeat: the child's canonical hash equals an earlier candidate's (``REPEAT``);
8. the shared pre-check (``PRECHECK_FAIL``);
9. an immutable child carrying ``parent_id`` and ``root_id``.

Validity is computed by this code alone; no model is consulted.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from scenelab.contracts.errors import FieldError, field_errors_from_validation_error
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import WORLD
from scenelab.contracts.v2.diffengine import Diff, diff
from scenelab.contracts.v2.errors import (
    PatchRejectedError,
    V2ErrorCode,
    ValidationStep,
    field_error,
)
from scenelab.contracts.v2.geometry import Obb2, polygons_overlap
from scenelab.contracts.v2.goal import RELATION_SUBJECTS, GoalSpec
from scenelab.contracts.v2.motifs import MotifError, expand_all
from scenelab.contracts.v2.patch import ENTITY_MAPS, ScenePatch, apply_ops
from scenelab.contracts.v2.precheck import precheck_errors
from scenelab.contracts.v2.scene import (
    MAX_SCENE_JSON_BYTES,
    SPEED_CAP_OF_PREFAB,
    AgainstWallMotif,
    PipeShellSpec,
    RampFeature,
    RoomShellSpec,
    SceneSpec,
    YardShellSpec,
    shell_features,
)
from scenelab.contracts.v2.writemap import (
    RoleWriteMap,
    access_errors,
    objects_touched,
    scoped_zone_of,
)


@dataclass(frozen=True)
class ValidatedChild:
    """Step 9: an accepted candidate spec.  ``spec`` is immutable; ``spec_sha256`` is its
    canonical hash (the patch ledger's repeat key).  ``diff`` holds the DiffEngine's true events
    and the conformance of the patch's ``declared_events`` (logged, never a denial; None for a
    root)."""

    spec: SceneSpec
    spec_sha256: str
    parent_id: UUID | None
    root_id: UUID | None
    diff: Diff | None = None


def _fail(code: V2ErrorCode, step: ValidationStep, errors: list[FieldError]) -> None:
    if errors:
        raise PatchRejectedError(code, step, errors)


# --- step 3 ------------------------------------------------------------------------------------
def parse_spec(doc: Mapping[str, Any]) -> SceneSpec:
    """Schema and in-document bounds; ``SPEC_INVALID`` (step 3) naming every offending field."""
    if not isinstance(doc, Mapping):
        _fail(V2ErrorCode.SPEC_INVALID, "3", [field_error("", "type", "a spec is an object")])
    try:
        size = len(json.dumps(dict(doc), separators=(",", ":"), allow_nan=True, default=repr))
    except (TypeError, ValueError, RecursionError) as exc:
        _fail(V2ErrorCode.SPEC_INVALID, "3", [field_error("", "not_json", str(exc))])
        raise AssertionError("unreachable") from exc
    if size > MAX_SCENE_JSON_BYTES:
        _fail(
            V2ErrorCode.SPEC_INVALID,
            "3",
            [
                field_error(
                    "",
                    "too_large",
                    f"spec is {size} bytes, limit {MAX_SCENE_JSON_BYTES}",
                    observed=size,
                    limit=MAX_SCENE_JSON_BYTES,
                )
            ],
        )
    try:
        return SceneSpec.model_validate(doc)
    except ValidationError as exc:
        raise PatchRejectedError(
            V2ErrorCode.SPEC_INVALID, "3", field_errors_from_validation_error(exc)
        ) from None


# --- step 4 ------------------------------------------------------------------------------------
def catalogue_errors(spec: SceneSpec, catalogue: Catalogue) -> list[FieldError]:
    errs: list[FieldError] = []
    if spec.template_ref.catalogue_sha256 != catalogue.sha256():
        errs.append(
            field_error(
                "/template_ref/catalogue_sha256",
                "catalogue_mismatch",
                f"spec targets catalogue {spec.template_ref.catalogue_sha256[:12]}, admitted is "
                f"{catalogue.catalogue_id} ({catalogue.sha256()[:12]})",
            )
        )
    if spec.family != catalogue.family:
        errs.append(field_error("/family", "catalogue_family", "catalogue is for another family"))
    for oid, obj in spec.objects.items():
        asset = catalogue.assets.get(obj.asset_id)
        if asset is None:
            errs.append(
                field_error(
                    f"/objects/{oid}/asset_id", "unknown_asset", f"{obj.asset_id!r} is not admitted"
                )
            )
            continue
        if obj.physics.material not in catalogue.physics_materials:
            errs.append(
                field_error(
                    f"/objects/{oid}/physics/material",
                    "unknown_material",
                    f"{obj.physics.material!r} is not an admitted physics material",
                )
            )
        if obj.render.material_variant not in asset.material_variants:
            errs.append(
                field_error(
                    f"/objects/{oid}/render/material_variant",
                    "unknown_variant",
                    f"{obj.render.material_variant!r} is not a variant of {obj.asset_id!r}",
                )
            )
    shell = spec.shell
    if isinstance(shell, YardShellSpec):
        for key, cell in shell.tile_grid.items():
            if cell.tile_id not in catalogue.tiles:
                errs.append(
                    field_error(
                        f"/shell/tile_grid/{key}/tile_id", "unknown_tile", f"{cell.tile_id!r}"
                    )
                )
    if isinstance(shell, PipeShellSpec) and shell.material_id not in catalogue.pipe_materials:
        errs.append(field_error("/shell/material_id", "unknown_material", shell.material_id))
    for mid, call in spec.motifs.items():
        ids = (
            call.params.asset_ids if isinstance(call, AgainstWallMotif) else [call.params.asset_id]
        )
        for aid in ids:
            if aid not in catalogue.assets:
                errs.append(field_error(f"/motifs/{mid}/params", "unknown_asset", f"{aid!r}"))
    for k, aid in enumerate(spec.provenance.asset_ids):
        if aid not in catalogue.assets:
            errs.append(field_error(f"/provenance/asset_ids/{k}", "unknown_asset", f"{aid!r}"))
    for rid, robot in spec.robots.items():
        info = catalogue.robot_prefabs.get(robot.prefab_id)
        if info is None:
            errs.append(field_error(f"/robots/{rid}/prefab_id", "unknown_prefab", robot.prefab_id))
        elif robot.driver not in info.drivers:
            errs.append(
                field_error(
                    f"/robots/{rid}/driver", "unknown_driver", f"{robot.driver!r} not in template"
                )
            )
    for k, layer in enumerate(spec.navigation.include_layers):
        if layer not in catalogue.layers:
            errs.append(field_error(f"/navigation/include_layers/{k}", "unknown_layer", layer))
    return errs


# --- step 5 ------------------------------------------------------------------------------------
def entity_index(spec: SceneSpec) -> tuple[dict[str, str], list[FieldError]]:
    """``{id: collection}`` over every entity map, and an ``ID_COLLISION`` error per repeat."""
    doc = spec.model_dump(mode="json")
    index: dict[str, str] = {}
    errs: list[FieldError] = []
    for path in ENTITY_MAPS:
        node: Any = doc
        for token in path:
            node = node.get(token) if isinstance(node, dict) else None
        for key in node or {}:
            coll = "/".join(path)
            if key in index:
                errs.append(
                    field_error(
                        f"/{coll}/{key}",
                        "id_collision",
                        f"{key!r} also names an entry of {index[key]}",
                    )
                )
            else:
                index[key] = coll
    return index, errs


def reference_errors(
    spec: SceneSpec, index: Mapping[str, str], goal: GoalSpec | None
) -> list[FieldError]:
    errs: list[FieldError] = []
    rooms = spec.shell.rooms if isinstance(spec.shell, RoomShellSpec) else {}

    def dangling(pointer: str, ref: str, wants: str) -> None:
        errs.append(field_error(pointer, "dangling_reference", f"{ref!r} is not {wants}"))

    for oid, obj in spec.objects.items():
        if obj.zone_id not in spec.zones:
            dangling(f"/objects/{oid}/zone_id", obj.zone_id, "a zone")
        ref = obj.support.ref_id
        if obj.support.kind == "instance" and (ref not in spec.objects or ref == oid):
            dangling(f"/objects/{oid}/support/ref_id", str(ref), "another object")
        elif obj.support.kind in ("wall", "floor") and ref is not None and ref not in rooms:
            dangling(f"/objects/{oid}/support/ref_id", ref, "a room")
    bodies = set(spec.objects) | set(spec.robots)
    sun = spec.lighting.sun.attach_to
    if sun != WORLD and sun not in bodies:
        dangling("/lighting/sun/attach_to", sun, "world, an object or a robot")
    for lid, light in spec.lighting.lights.items():
        if light.attach_to != WORLD and light.attach_to not in bodies:
            dangling(
                f"/lighting/lights/{lid}/attach_to", light.attach_to, "world, an object or a robot"
            )
    for mid, call in spec.motifs.items():
        allowed = (
            set(rooms)
            if isinstance(call, AgainstWallMotif)
            else set(rooms) | set(spec.zones) | set(spec.objects)
        )
        if call.anchor_ref not in allowed:
            dangling(f"/motifs/{mid}/anchor_ref", call.anchor_ref, "a valid anchor")
    if isinstance(spec.shell, RoomShellSpec):
        for opid, opening in spec.shell.openings.items():
            if opening.wall_ref.room_id not in rooms:
                dangling(
                    f"/shell/openings/{opid}/wall_ref/room_id", opening.wall_ref.room_id, "a room"
                )
    if goal is not None:
        for k, rel in enumerate(goal.relations):
            refs = (rel.a, rel.b) + ((rel.c,) if rel.c is not None else ())
            for name, ref, kinds in zip("abc", refs, RELATION_SUBJECTS[rel.kind], strict=False):
                if ref not in index:
                    errs.append(
                        field_error(
                            f"/goal/relations/{k}/{name}",
                            "dangling_reference",
                            f"GoalSpec relation names {ref!r}, which the scene no longer has",
                        )
                    )
                elif index[ref].split("/")[-1] not in kinds:
                    errs.append(
                        field_error(
                            f"/goal/relations/{k}/{name}",
                            "relation_subject_unsupported",
                            f"GoalSpec relation {rel.kind!r} names {ref!r}, an entry of "
                            f"{index[ref]}; its {name} is one of: {', '.join(kinds)}",
                            observed=index[ref],
                        )
                    )
    # Support chains must end on the floor or a wall (no cycles).
    for oid in spec.objects:
        seen = {oid}
        cur = spec.objects[oid]
        while cur.support.kind == "instance" and cur.support.ref_id in spec.objects:
            nxt = cur.support.ref_id
            if nxt in seen:
                errs.append(
                    field_error(f"/objects/{oid}/support/ref_id", "support_cycle", "support cycle")
                )
                break
            seen.add(nxt)
            cur = spec.objects[nxt]
    return errs


def bounds_errors(spec: SceneSpec, catalogue: Catalogue, goal: GoalSpec | None) -> list[FieldError]:
    """Bounds that need more than one field: shell geometry, tile cells, a robot's speed against its
    controller's cap, motif expansion and the GoalSpec regions of robots."""
    errs: list[FieldError] = []
    shell = spec.shell
    if isinstance(shell, RoomShellSpec):
        for opid, opening in shell.openings.items():
            ref = opening.wall_ref
            room = shell.rooms.get(ref.room_id)
            if room is None:
                continue
            if ref.edge >= len(room.polygon):
                errs.append(
                    field_error(
                        f"/shell/openings/{opid}/wall_ref/edge", "edge_range", "no such edge"
                    )
                )
                continue
            a, b = room.polygon[ref.edge], room.polygon[(ref.edge + 1) % len(room.polygon)]
            length = ((b.x - a.x) ** 2 + (b.z - a.z) ** 2) ** 0.5
            if (
                ref.offset_m - opening.width_m / 2 < -1e-9
                or ref.offset_m + opening.width_m / 2 > length + 1e-9
            ):
                errs.append(
                    field_error(
                        f"/shell/openings/{opid}",
                        "opening_range",
                        f"opening does not fit on edge {ref.edge} ({length:.2f} m)",
                    )
                )
            if opening.sill_m + opening.height_m > room.height_m + 1e-9:
                errs.append(
                    field_error(
                        f"/shell/openings/{opid}/height_m", "opening_range", "above the ceiling"
                    )
                )
        ids = sorted(shell.rooms)
        for i, r1 in enumerate(ids):
            p1 = [(v.x, v.z) for v in shell.rooms[r1].polygon]
            for r2 in ids[i + 1 :]:
                p2 = [(v.x, v.z) for v in shell.rooms[r2].polygon]
                if polygons_overlap(p1, p2):
                    errs.append(
                        field_error(f"/shell/rooms/{r2}", "rooms_overlap", f"overlaps {r1}")
                    )
    if isinstance(shell, YardShellSpec) and catalogue.tile_size_m is not None:
        t = catalogue.tile_size_m
        for key in shell.tile_grid:
            i, j = int(key[1:3]), int(key[4:6])
            if (i + 1) * t > shell.extent_m.x_m + 1e-9 or (j + 1) * t > shell.extent_m.z_m + 1e-9:
                errs.append(
                    field_error(
                        f"/shell/tile_grid/{key}", "tile_range", "cell is outside the extent"
                    )
                )
    for rid, rspec in sorted(spec.robots.items()):
        cap = SPEED_CAP_OF_PREFAB.get(rspec.prefab_id)
        if cap is not None and rspec.max_speed_m_s > cap + 1e-9:
            errs.append(
                field_error(
                    f"/robots/{rid}/max_speed_m_s",
                    "speed_above_controller_cap",
                    f"{rspec.prefab_id}'s reference controller drives at most {cap} m/s (05 §5.1); "
                    f"the spec asks {rspec.max_speed_m_s} m/s",
                    observed=rspec.max_speed_m_s,
                    limit=cap,
                )
            )
    try:
        expand_all(spec, catalogue)
    except MotifError as exc:
        errs.append(field_error("/motifs", "motif_expansion", str(exc)))
    if goal is not None:
        if goal.family != spec.family:
            errs.append(field_error("/family", "goal_family", "the GoalSpec is for another family"))
        ob = goal.robot_obligation()
        rid = ob.subject_ids[0]
        robot = spec.robots.get(rid)
        if robot is None:
            errs.append(
                field_error(f"/robots/{rid}", "goal_robot", f"OB-ROBOT robot {rid!r} is missing")
            )
        else:
            if robot.prefab_id != ob.params.prefab_id:
                errs.append(
                    field_error(f"/robots/{rid}/prefab_id", "goal_robot", "wrong robot type")
                )
            s = robot.spawn.position
            if not ob.params.start_region.contains(s.x, s.z):
                errs.append(
                    field_error(
                        f"/robots/{rid}/spawn", "goal_region", "spawn outside the start region"
                    )
                )
            if not ob.params.goal_region.contains(robot.goal.x, robot.goal.z):
                errs.append(
                    field_error(
                        f"/robots/{rid}/goal", "goal_region", "goal outside the goal region"
                    )
                )
    return errs


# --- step 6 ------------------------------------------------------------------------------------
def protected_errors(
    child: SceneSpec, parent: SceneSpec | None, goal: GoalSpec | None, index: Mapping[str, str]
) -> list[FieldError]:
    if goal is None:
        return []
    errs: list[FieldError] = []
    features = shell_features(child)
    parent_features = shell_features(parent) if parent is not None else {}
    for pid in goal.protected_ids:
        if pid not in index:
            errs.append(
                field_error(f"/{pid}", "protected_removed", f"protected id {pid!r} was removed")
            )
            continue
        if pid in child.objects and parent is not None and pid in parent.objects:
            before, after = parent.objects[pid], child.objects[pid]
            if before.motion.kind != "none":  # a protected mover
                ptr = f"/objects/{pid}"
                if after.motion.kind != before.motion.kind:
                    errs.append(
                        field_error(
                            ptr + "/motion/kind", "protected_locked", "motion kind is locked"
                        )
                    )
                if after.physics.role != before.physics.role:
                    errs.append(
                        field_error(
                            ptr + "/physics/role", "protected_locked", "physics role is locked"
                        )
                    )
                if after.nav.role == "ignored" and before.nav.role != "ignored":
                    errs.append(
                        field_error(
                            ptr + "/nav/role",
                            "protected_locked",
                            "a protected mover may not be ignored",
                        )
                    )
        if pid in features:
            feat = features[pid]
            old = parent_features.get(pid)
            if old is not None and old.kind != feat.kind:
                errs.append(
                    field_error(
                        f"/shell/features/{pid}", "protected_locked", "feature kind is locked"
                    )
                )
            rng = goal.protected_feature_ranges.get(pid)
            if rng is not None:
                value = feat.slope_deg if isinstance(feat, RampFeature) else feat.height_m
                if not rng.min - 1e-9 <= value <= rng.max + 1e-9:
                    field = "slope_deg" if isinstance(feat, RampFeature) else "height_m"
                    errs.append(
                        field_error(
                            f"/shell/features/{pid}/{field}",
                            "protected_range",
                            f"{field} {value} is outside the GoalSpec range [{rng.min}, {rng.max}]",
                            observed=value,
                            limit=[rng.min, rng.max],
                        )
                    )
    return errs


# --- step 1b after application ------------------------------------------------------------------
def containment_errors(
    child: SceneSpec, catalogue: Catalogue, own_zones: set[str], touched: set[str]
) -> list[FieldError]:
    errs: list[FieldError] = []
    for oid in sorted(touched):
        obj = child.objects.get(oid)
        if obj is None or obj.zone_id not in own_zones or obj.zone_id not in child.zones:
            continue
        size = catalogue.assets[obj.asset_id].size_m
        s, p = obj.transform.uniform_scale, obj.transform.position
        box = Obb2(p.x, p.z, size.x * s / 2, size.z * s / 2, obj.transform.yaw_deg)
        zone = child.zones[obj.zone_id].aabb_xz
        if not all(zone.contains(x, z, tol=1e-6) for x, z in box.corners()):
            errs.append(
                field_error(
                    f"/objects/{oid}/transform",
                    "zone_containment",
                    f"{oid}'s footprint leaves zone {obj.zone_id!r}",
                )
            )
    return errs


# --- entry points ------------------------------------------------------------------------------
def _semantic_steps(
    spec: SceneSpec,
    *,
    parent: SceneSpec | None,
    catalogue: Catalogue,
    goal: GoalSpec | None,
    seen_spec_hashes: Collection[str],
    after_catalogue: Any = None,
    precheck: bool = True,
) -> str:
    _fail(V2ErrorCode.UNKNOWN_ASSET, "4", catalogue_errors(spec, catalogue))
    if after_catalogue is not None:
        after_catalogue()
    index, collisions = entity_index(spec)
    _fail(V2ErrorCode.ID_COLLISION, "5", collisions)
    _fail(V2ErrorCode.DANGLING_REFERENCE, "5", reference_errors(spec, index, goal))
    _fail(V2ErrorCode.SPEC_INVALID, "5", bounds_errors(spec, catalogue, goal))
    _fail(V2ErrorCode.PROTECTED_ID, "6", protected_errors(spec, parent, goal, index))
    digest = spec.sha256()
    if digest in seen_spec_hashes:
        _fail(
            V2ErrorCode.REPEAT,
            "7",
            [field_error("", "repeat", f"the candidate equals an earlier one ({digest[:12]})")],
        )
    if precheck:
        _fail(V2ErrorCode.PRECHECK_FAIL, "8", precheck_errors(spec, catalogue))
    return digest


def validate_root(
    doc: Mapping[str, Any] | SceneSpec,
    *,
    catalogue: Catalogue,
    goal: GoalSpec | None = None,
    seen_spec_hashes: Collection[str] = (),
    precheck: bool = True,
) -> ValidatedChild:
    """Validate a whole root spec (a planner's round-0 root, or a seeded Track R root).  Write
    permission does not apply: the roles that emit roots write every class.  ``precheck=False``
    skips step 8, for seeded roots and calibration fixtures only: a VIS-0 defect is meant to fail
    the pre-check, and whether it does is its lintability label, not a rejection."""
    spec = doc if isinstance(doc, SceneSpec) else parse_spec(doc)
    if isinstance(doc, SceneSpec):
        spec = parse_spec(doc.model_dump(mode="json"))
    digest = _semantic_steps(
        spec,
        parent=None,
        catalogue=catalogue,
        goal=goal,
        seen_spec_hashes=seen_spec_hashes,
        precheck=precheck,
    )
    return ValidatedChild(spec=spec, spec_sha256=digest, parent_id=None, root_id=None)


def validate_patch(
    parent: SceneSpec,
    patch: ScenePatch,
    *,
    catalogue: Catalogue,
    write_map: RoleWriteMap,
    role: str,
    root_id: UUID,
    goal: GoalSpec | None = None,
    seen_spec_hashes: Collection[str] = (),
    object_owners: Mapping[str, str] | None = None,
) -> ValidatedChild:
    """Run steps 1 to 9 for one patch against its parent; raise :class:`PatchRejectedError`."""
    parent_doc = parent.model_dump(mode="json")
    step1, step1b = access_errors(
        list(patch.ops),
        write_map=write_map,
        role=role,
        parent=parent_doc,
        object_owners=object_owners,
    )
    _fail(V2ErrorCode.ACCESS_DENIED, "1", step1)
    _fail(V2ErrorCode.ACCESS_DENIED, "1b", step1b)
    child_doc = apply_ops(parent_doc, list(patch.ops), catalogue)
    child = parse_spec(child_doc)
    own_zones = (
        scoped_zone_of(write_map, role, parent_doc) if role not in write_map.roles else set()
    )

    def containment() -> None:
        if own_zones:
            _fail(
                V2ErrorCode.ACCESS_DENIED,
                "1b",
                containment_errors(child, catalogue, own_zones, objects_touched(list(patch.ops))),
            )

    digest = _semantic_steps(
        child,
        parent=parent,
        catalogue=catalogue,
        goal=goal,
        seen_spec_hashes={*seen_spec_hashes, parent.sha256()},
        after_catalogue=containment,
    )
    return ValidatedChild(
        spec=child,
        spec_sha256=digest,
        parent_id=patch.parent_id,
        root_id=root_id,
        diff=diff(parent, child, patch.declared_events),
    )


def rejection_of(exc: PatchRejectedError) -> dict[str, Any]:
    return exc.to_rejection().model_dump(mode="json")


__all__ = [
    "ValidatedChild",
    "catalogue_errors",
    "entity_index",
    "parse_spec",
    "precheck_errors",
    "protected_errors",
    "reference_errors",
    "rejection_of",
    "validate_patch",
    "validate_root",
]
