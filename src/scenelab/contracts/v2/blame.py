"""The blame map (03 §8.5; spine v2 S3.6): pointer hints for a finding, and who it is routed to.

The map is deterministic.  It supplies ``pointer_hint`` to every cell and routes findings to owners
in every Study 2 organisation by one rule: a finding goes to each role that owns, under that
organisation's ``RoleWriteMap`` (with zone- or object-scoped resolution), a prefix of one of its
pointer hints.  Applied to Hy this reproduces the 03 §8.5 column, including the proposed amendment
that adds Composition to "DM3 stuck caused by a mover" (it owns ``/objects/*/nav``; 03 §16 item 10,
frozen at Prereg-2).  A hint that lands on a motif member is redirected to the motif's params.

Attribution correctness (AC) and the coupling metrics CM1 and CM2 are computed here too.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from scenelab.contracts.v2.patch import EventKind, split_pointer
from scenelab.contracts.v2.writemap import PointerDenied, RoleWriteMap, classify_pointer


class FindingKind(StrEnum):
    """The rows of 03 §8.5."""

    COLLISION = "collision"  # DM2a (robot r vs object k) or DM2b (limb or hand vs k)
    TURN_UNBAKED = "turn_unbaked"  # DM2a during an in-place turn near an unbaked obstacle k
    SHADOW_CASTER_OFF = "shadow_caster_off"  # DM1a fail, caster k has cast_shadows = off
    SHADOW_FADED = "shadow_faded"  # DM1a fail with fade G > 0 over the caster footprint
    LIGHT_POSE = "light_pose"  # LPI fail or DM1c bearing error (light l, or the sun)
    BLOCKED_AT_START = "blocked_at_start"  # DM3 blocked at t = 0 by k
    STUCK_BY_MOVER = "stuck_by_mover"  # DM3 stuck caused by mover k
    STUCK_AT_FEATURE = "stuck_at_feature"  # DM3 stuck at a ramp, curb or threshold; DM5; DM6
    FEET = "feet"  # DM4b
    OBLIGATION = "obligation"  # any OB-* failure (subject pointer)


@dataclass(frozen=True)
class FindingRef:
    kind: FindingKind
    robot_id: str | None = None
    object_id: str | None = None  # k
    light_id: str | None = None  # None with LIGHT_POSE means the sun
    feature_id: str | None = None
    subject_pointer: str | None = None  # OBLIGATION: the subject's pointer, e.g. /objects/cart_01


def _member(object_id: str) -> str | None:
    return object_id.split("/", 1)[0] if "/" in object_id else None


def _obj(k: str, *rest: str) -> str:
    motif = _member(k)
    if motif is not None:  # a motif member: members are read-only, the params are not
        return f"/motifs/{motif}/params"
    return "/".join(["", "objects", k, *rest])


def pointer_hints(f: FindingRef) -> list[str]:
    k, r = f.object_id, f.robot_id
    K = FindingKind
    if f.kind in (K.COLLISION,):
        return _dedupe(
            [_obj(k or "", "transform"), f"/robots/{r}/waypoints", f"/robots/{r}/max_speed_m_s"]
        )
    if f.kind is K.TURN_UNBAKED:
        return _dedupe([_obj(k or "", "nav", "role"), _obj(k or "", "transform")])
    if f.kind is K.SHADOW_CASTER_OFF:
        if k is None and r is not None:
            return [f"/robots/{r}/render/cast_shadows"]
        return [_obj(k or "", "render", "cast_shadows")]
    if f.kind is K.SHADOW_FADED:
        return ["/lighting/urp/shadow_distance_m"]
    if f.kind is K.LIGHT_POSE:
        if f.light_id is None:
            return ["/lighting/sun/attach_to", "/lighting/sun"]
        return [f"/lighting/lights/{f.light_id}/attach_to", f"/lighting/lights/{f.light_id}/pose"]
    if f.kind is K.BLOCKED_AT_START:
        return _dedupe([_obj(k or "", "nav"), "/navigation", "/shell/openings"])
    if f.kind is K.STUCK_BY_MOVER:
        return _dedupe([_obj(k or "", "nav", "role"), _obj(k or "", "motion")])
    if f.kind is K.STUCK_AT_FEATURE:
        hints = [f"/robots/{r}/params", f"/robots/{r}/payload"]
        hints.append(f"/shell/features/{f.feature_id}" if f.feature_id else "/shell/features")
        return hints
    if f.kind is K.FEET:
        return [f"/robots/{r}/params/base_offset_m"]
    if f.subject_pointer is None:
        raise ValueError("an obligation finding needs its subject's pointer")
    return [f.subject_pointer]


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def route(
    hints: Sequence[str],
    *,
    write_map: RoleWriteMap,
    spec_doc: Mapping[str, Any],
    object_owners: Mapping[str, str] | None = None,
) -> list[str]:
    """Roles owning a prefix of a hint under ``write_map`` (zone-scoped by the spec's zones)."""
    roles: set[str] = set()
    zones = spec_doc.get("zones") or {}
    objects = spec_doc.get("objects") or {}
    for hint in hints:
        tokens = split_pointer(hint)
        try:
            classes = classify_pointer(tokens)
        except PointerDenied:
            # A section pointer such as /objects/k (whole object): its writable parts' owners.
            classes = frozenset()
            if tokens and tokens[0] in ("objects", "robots") and len(tokens) == 2:
                continue
        for cls in classes:
            fixed = [role for role, cs in write_map.roles.items() if cls in cs]
            roles.update(fixed)
            if fixed or cls not in write_map.scoped_classes:
                continue
            obj = tokens[1] if tokens[0] == "objects" and len(tokens) > 1 else None
            if obj is None:
                continue
            if write_map.scope == "zone":
                zone = (objects.get(obj) or {}).get("zone_id")
                owner = (zones.get(zone) or {}).get("owner_role")
                if owner:
                    roles.add(owner)
            elif write_map.scope == "object" and object_owners and obj in object_owners:
                roles.add(object_owners[obj])
    return sorted(roles)


# --- attribution correctness --------------------------------------------------------------------
def touched_pointers(patch_ops: Iterable[Any]) -> list[str]:
    out: list[str] = []
    for op in patch_ops:
        path = getattr(op, "path", None)
        if path:
            out.append(path)
        elif getattr(op, "op", None) == "apply_motif":
            out.append(f"/motifs/{op.id}")
        elif getattr(op, "id", None):
            out.append(f"/objects/{op.id}")
    return out


def _prefix_of(a: str, b: str) -> bool:
    return b == a or b.startswith(a + "/") or a.startswith(b + "/")


def attribution_correct(hints: Sequence[str], next_patch_pointers: Sequence[str]) -> bool:
    """AC for one finding: did the first following patch touch the blamed pointer prefix?"""
    return any(_prefix_of(h, p) for h in hints for p in next_patch_pointers)


# --- coupling metrics CM1 and CM2 ----------------------------------------------------------------
EVENT_DOMAIN: Final[dict[EventKind, str]] = {
    EventKind.PLACEMENT_CHANGED: "placement",
    EventKind.SHADOW_FLAGS_CHANGED: "render",
    EventKind.MATERIAL_CHANGED: "material",
    EventKind.NAV_ROLE_CHANGED: "navigation",
    EventKind.PHYSICS_CHANGED: "physics",
    EventKind.ROBOT_PARAMS_CHANGED: "robot",
    EventKind.MOTION_CHANGED: "motion",
    EventKind.LIGHT_CHANGED: "lighting",
    EventKind.ASSET_CHANGED: "placement",
    EventKind.CAMERA_CHANGED: "camera",
}
# Domains no object owner would hold (03 §4.4): CM1 counts patches with an event in one of them.
GLOBAL_DOMAINS: Final[frozenset[str]] = frozenset({"lighting", "render", "navigation"})
# The domains a gate depends on (design judgment, frozen at Prereg-1): CM2 counts patches that flip
# a gate none of whose domains the patch touched.
GATE_DOMAINS: Final[dict[str, frozenset[str]]] = {
    "PRECHECK": frozenset({"placement"}),
    "STATIC": frozenset({"placement", "physics", "robot"}),
    "DM1": frozenset({"lighting", "render", "placement", "motion"}),
    "DM2": frozenset({"placement", "motion", "navigation", "physics", "robot"}),
    "DM3": frozenset({"placement", "motion", "navigation", "physics", "robot"}),
    "DM4": frozenset({"robot", "motion"}),
    "DM5": frozenset({"robot", "placement", "motion"}),
    "DM6": frozenset({"robot", "physics", "motion"}),
    "LPI": frozenset({"lighting"}),
    "PROP_DISPLACEMENT": frozenset({"physics", "placement", "motion"}),
    "EXPOSURE": frozenset({"lighting", "material"}),
    "OB-MOVE": frozenset({"motion", "placement"}),
    "OB-PROX": frozenset({"placement", "motion", "navigation"}),
    "OB-LIGHT": frozenset({"lighting"}),
    "OB-SHADOW": frozenset({"lighting", "render", "placement", "motion"}),
    "OB-ROBOT": frozenset({"robot", "motion"}),
    "VIEWS": frozenset({"placement", "camera", "motion"}),
}
# The verifier's gate names (the test_profile registry, 05 §10.2) by family.  Build and evidence
# gates have no spec domain: a flip there is an infrastructure event, not coupling, so CM2 and OC2
# leave them out.
GATE_NAME_FAMILY: Final[dict[str, str]] = {
    "H.required_entities": "STATIC",
    "H.goal_relations": "STATIC",
    "H.static_penetration": "STATIC",
    "H.support": "STATIC",
    "H.required_views": "VIEWS",
    "H.foot_floor_contact": "DM4",
    "H.exposure_window": "EXPOSURE",
    "H.dyn_robot_penetration": "DM2",
    "H.dyn_limb_penetration": "DM2",
    "H.dyn_blocked_at_start": "DM3",
    "H.dyn_stuck": "DM3",
    "H.dyn_arrival": "DM3",
    "H.dyn_foot_penetration": "DM4",
    "H.dyn_foot_skating": "DM4",
    "H.dyn_tipover": "DM5",
    "H.dyn_light_pose": "LPI",
    "H.dyn_prop_displacement": "PROP_DISPLACEMENT",
    "H.dyn_shadow_presence": "DM1",
    "H.dyn_shadow_ghost": "DM1",
}
NO_DOMAIN_GATES: Final[frozenset[str]] = frozenset(
    {"H.compiles", "H.editmode_tests", "H.evidence_complete"}
)


def gate_family(gate: str) -> str:
    """``H.dyn_stuck`` -> ``DM3`` (registry names); ``DM2a`` -> ``DM2``; ``OB-MOVE`` stays; unknown
    names map to themselves."""
    if gate in GATE_NAME_FAMILY:
        return GATE_NAME_FAMILY[gate]
    if gate.startswith("DM") and len(gate) >= 3:
        return gate[:3]
    if gate.startswith("OB-"):
        # The verifier names the k-th obligation with one id ``OB-MOVE_k`` (k >= 1); it belongs to
        # the same family as ``OB-MOVE``, or it would have no domain and every flip would count as
        # outside the patch's own.
        base, sep, tail = gate.rpartition("_")
        if sep and tail.isdigit():
            return base
    return gate


def gate_domains(gate: str) -> frozenset[str] | None:
    """The spec domains a gate depends on; None for a gate with no spec domain (build, evidence),
    which coupling metrics leave out.  An unknown gate has no known domain (empty set), so any flip
    of it counts as outside the patch's domains."""
    if gate in NO_DOMAIN_GATES:
        return None
    return GATE_DOMAINS.get(gate_family(gate), frozenset())


@dataclass(frozen=True)
class Coupling:
    cm1: bool
    cm2: bool
    domains: frozenset[str]
    flipped_outside: tuple[str, ...]


def coupling(
    events: Iterable[EventKind], parent_gates: Mapping[str, bool], child_gates: Mapping[str, bool]
) -> Coupling:
    """CM1 and CM2 for one accepted patch, from its true events and the gate verdicts of parent
    and child (gate name -> passed)."""
    domains = frozenset(EVENT_DOMAIN[e] for e in events)
    flipped = sorted(
        g
        for g in parent_gates.keys() & child_gates.keys()
        if parent_gates[g] != child_gates[g]
        and (gd := gate_domains(g)) is not None
        and not (gd & domains)
    )
    return Coupling(
        cm1=bool(domains & GLOBAL_DOMAINS),
        cm2=bool(flipped),
        domains=domains,
        flipped_outside=tuple(flipped),
    )


def coupling_shares(records: Sequence[Coupling]) -> dict[str, float | None]:
    if not records:
        return {"cm1": None, "cm2": None, "n": 0}
    n = len(records)
    return {
        "cm1": sum(r.cm1 for r in records) / n,
        "cm2": sum(r.cm2 for r in records) / n,
        "n": n,
    }
