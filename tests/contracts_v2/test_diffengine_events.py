"""S3-B09 acceptance: the DiffEngine's event table (``test_diffengine_event_table``: one case per
event row of 03 §8.3), the stale-marking of the assumption ledger, and the blame map's routing."""

from __future__ import annotations

import copy
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from scenelab.contracts.v2.blame import (
    FindingKind,
    FindingRef,
    attribution_correct,
    coupling,
    coupling_shares,
    gate_domains,
    gate_family,
    pointer_hints,
    route,
)
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.diffengine import EVENT_TABLE, diff, hy_notifications
from scenelab.contracts.v2.ledger import (
    LedgerFinding,
    dependencies,
    is_stale,
    live_findings,
    stale_prefixes,
)
from scenelab.contracts.v2.patch import EventKind
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.writemap import WRITE_MAPS

E = EventKind


def child_of(spec: SceneSpec, change: Callable[[dict[str, Any]], None]) -> SceneSpec:
    doc = copy.deepcopy(spec.model_dump(mode="json"))
    change(doc)
    return SceneSpec.model_validate(doc)


def _set(path: str, value: Any) -> Callable[[dict[str, Any]], None]:
    keys = path.strip("/").split("/")

    def change(doc: dict[str, Any]) -> None:
        node: Any = doc
        for k in keys[:-1]:
            node = node[int(k)] if isinstance(node, list) else node[k]
        if isinstance(node, list):
            node[int(keys[-1])] = value
        else:
            node[keys[-1]] = value

    return change


def _add_planter(doc: dict[str, Any]) -> None:
    doc["objects"]["planter_01"] = {
        "asset_id": "planter",
        "zone_id": "z_hall",
        "transform": {
            "position": {"x": 0.5, "y": 0.0, "z": 3.5},
            "yaw_deg": 0.0,
            "uniform_scale": 1.0,
        },
        "support": {"kind": "floor", "ref_id": None},
        "physics": {"role": "static", "mass_kg": 20.0, "material": "ceramic_v1"},
        "render": {"cast_shadows": "on", "receive_shadows": True, "material_variant": "terracotta"},
        "nav": {"role": "obstacle_static"},
        "motion": {"kind": "none", "keyframes": []},
    }


# One case per row of the 03 §8.3 table (the spec trigger column).
ROWS: list[tuple[EventKind, str, Callable[[dict[str, Any]], None]]] = [
    (E.PLACEMENT_CHANGED, "transform", _set("/objects/chair_01/transform/yaw_deg", 90.0)),
    (E.PLACEMENT_CHANGED, "support", _set("/objects/mug_01/support/kind", "floor")),
    (E.PLACEMENT_CHANGED, "add", _add_planter),
    (E.PLACEMENT_CHANGED, "remove", lambda d: d["objects"].pop("chair_01")),
    (E.PLACEMENT_CHANGED, "shell feature", _set("/shell/features/thr_kitchen/height_m", 0.05)),
    (
        E.SHADOW_FLAGS_CHANGED,
        "object cast_shadows",
        _set("/objects/cart_01/render/cast_shadows", "off"),
    ),
    (
        E.SHADOW_FLAGS_CHANGED,
        "object receive_shadows",
        _set("/objects/table_01/render/receive_shadows", False),
    ),
    (E.SHADOW_FLAGS_CHANGED, "robot render", _set("/robots/jackal_0/render/cast_shadows", "off")),
    (
        E.MATERIAL_CHANGED,
        "material variant",
        _set("/objects/table_01/render/material_variant", "white"),
    ),
    (E.NAV_ROLE_CHANGED, "object nav", _set("/objects/cart_01/nav/role", "obstacle_carving")),
    (E.NAV_ROLE_CHANGED, "navigation", _set("/navigation/include_layers", ["shell", "floor"])),
    (E.PHYSICS_CHANGED, "physics", _set("/objects/chair_01/physics/mass_kg", 6.0)),
    (E.ROBOT_PARAMS_CHANGED, "params", _set("/robots/jackal_0/params/wheel_friction", 0.5)),
    (E.ROBOT_PARAMS_CHANGED, "payload", _set("/robots/jackal_0/payload/com_height_m", 0.6)),
    (E.MOTION_CHANGED, "robot route", _set("/robots/jackal_0/waypoints/0/z", 2.1)),
    (E.MOTION_CHANGED, "robot speed", _set("/robots/jackal_0/max_speed_m_s", 0.6)),
    (E.MOTION_CHANGED, "object motion", _set("/objects/cart_01/motion/keyframes/1/t_s", 9.0)),
    (E.LIGHT_CHANGED, "lighting", _set("/lighting/sun/attach_to", "jackal_0")),
    (E.LIGHT_CHANGED, "urp", _set("/lighting/urp/shadow_distance_m", 8.0)),
    (E.ASSET_CHANGED, "asset id", _set("/objects/chair_01/asset_id", "planter")),
    (E.CAMERA_CHANGED, "presentation camera", _set("/presentation_camera/fov_deg", 45.0)),
]


@pytest.mark.parametrize(
    ("event", "label", "change"), ROWS, ids=[f"{e.value}-{lbl}" for e, lbl, _ in ROWS]
)
def test_diffengine_event_table(
    apt: SceneSpec, event: EventKind, label: str, change: Callable[[dict[str, Any]], None]
) -> None:
    d = diff(apt, child_of(apt, change))
    assert event in d.events, (label, d.events)
    assert d.rechecks >= set(EVENT_TABLE[event].rechecks)


def test_every_event_row_is_covered() -> None:
    assert {e for e, _, _ in ROWS} == set(EventKind)


def test_single_field_changes_raise_exactly_their_event(apt: SceneSpec) -> None:
    for event, label, change in ROWS:
        if label in ("add", "remove", "support"):
            continue
        assert diff(apt, child_of(apt, change)).events == {event}, label


def test_no_change_and_ownership_only_changes_raise_nothing(apt: SceneSpec) -> None:
    assert diff(apt, apt).events == frozenset()
    zone_move = child_of(apt, _set("/objects/chair_01/zone_id", "z_hall"))
    assert diff(apt, zone_move).events == frozenset()
    owner = child_of(apt, _set("/zones/z_hall/owner_role", "zone_owner_9"))
    assert diff(apt, owner).events == frozenset()


def test_removing_a_mover_also_raises_motion(apt: SceneSpec) -> None:
    d = diff(apt, child_of(apt, lambda doc: doc["objects"].pop("cart_01")))
    assert d.events == {E.PLACEMENT_CHANGED, E.MOTION_CHANGED}
    assert d.removed_objects == ("cart_01",)


def test_conformance_is_logged_not_judged(apt: SceneSpec) -> None:
    child = child_of(apt, _set("/objects/cart_01/nav/role", "obstacle_carving"))
    ok = diff(apt, child, declared=[E.NAV_ROLE_CHANGED])
    assert ok.conforms
    bad = diff(apt, child, declared=[E.MOTION_CHANGED])
    assert not bad.conforms
    assert bad.undeclared == {E.NAV_ROLE_CHANGED} and bad.overdeclared == {E.MOTION_CHANGED}


def test_hy_router(apt: SceneSpec, apt_cat: Catalogue) -> None:
    # The cart's new path: lighting, composition and the owners of objects in the new corridor.
    child = child_of(apt, _set("/objects/cart_01/motion/keyframes/1/t_s", 9.0))
    note = hy_notifications(diff(apt, child), apt, child, apt_cat)
    assert set(note[E.MOTION_CHANGED]) >= {"lighting_service", "composition"}
    # Moving the chair, which stands 0.7 m from the route, notifies the robot owner; the wall
    # shelf in the hall corner is farther than 1.5 m and does not.
    near = child_of(apt, _set("/objects/chair_01/transform/yaw_deg", 90.0))
    assert (
        "robot_owner" in hy_notifications(diff(apt, near), apt, near, apt_cat)[E.PLACEMENT_CHANGED]
    )
    far = child_of(apt, _set("/objects/table_01/render/material_variant", "white"))
    assert hy_notifications(diff(apt, far), apt, far, apt_cat)[E.MATERIAL_CHANGED] == (
        "lighting_service",
    )
    light = child_of(apt, _set("/lighting/urp/shadow_distance_m", 8.0))
    assert hy_notifications(diff(apt, light), apt, light, apt_cat)[E.LIGHT_CHANGED] == ()


# --- the assumption ledger ----------------------------------------------------------------------
def _finding(spec: SceneSpec, prefixes: list[str]) -> LedgerFinding:
    return LedgerFinding(
        finding_id="f-1",
        candidate_id=uuid.uuid4(),
        gate="DM3",
        subject_ids=["jackal_0", "cart_01"],
        t_first_s=6.2,
        pointer_hints=["/objects/cart_01/nav/role", "/objects/cart_01/motion"],
        depends_on=dependencies(spec, prefixes),
    )


def test_stale_marking(apt: SceneSpec) -> None:
    """03 §5.2 step 7: the carving repair stales the DM3 finding that depended on the cart's nav
    role; a finding about the lighting survives it."""
    dm3 = _finding(apt, ["/objects/cart_01/nav", "/objects/cart_01/motion", "/robots/jackal_0"])
    lpi = _finding(apt, ["/lighting/sun"])
    child = child_of(apt, _set("/objects/cart_01/nav/role", "obstacle_carving"))
    assert stale_prefixes(dm3, child) == ["/objects/cart_01/nav"]
    assert not is_stale(lpi, child)
    assert live_findings([dm3, lpi], child) == [lpi]
    assert live_findings([dm3, lpi], apt) == [dm3, lpi]


def test_a_removed_fragment_is_stale(apt: SceneSpec) -> None:
    f = _finding(apt, ["/objects/chair_01"])
    assert is_stale(f, child_of(apt, lambda d: d["objects"].pop("chair_01")))


@settings(
    max_examples=50, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(row=st.sampled_from(range(len(ROWS))))
def test_property_a_finding_is_stale_iff_a_listed_fragment_changed(
    apt: SceneSpec, row: int
) -> None:
    _, _, change = ROWS[row]
    child = child_of(apt, change)
    d = diff(apt, child)
    for prefix in (
        "/objects/cart_01",
        "/lighting",
        "/robots/jackal_0",
        "/shell",
        "/presentation_camera",
    ):
        f = _finding(apt, [prefix])
        touched = any(p == prefix or p.startswith(prefix + "/") for p in d.changed)
        assert is_stale(f, child) == touched, (prefix, d.changed)


# --- the blame map ------------------------------------------------------------------------------
HY_COLUMN = [
    # (finding, Hy owners in 03 §8.5 applied to the canonical apartment)
    (
        FindingRef(FindingKind.COLLISION, robot_id="jackal_0", object_id="chair_01"),
        {"robot_owner", "zone_owner_2"},
    ),
    (
        FindingRef(FindingKind.TURN_UNBAKED, robot_id="jackal_0", object_id="chair_01"),
        {"zone_owner_2", "composition"},
    ),
    (FindingRef(FindingKind.SHADOW_CASTER_OFF, object_id="cart_01"), {"lighting_service"}),
    (FindingRef(FindingKind.SHADOW_FADED, object_id="cart_01"), {"lighting_service"}),
    (FindingRef(FindingKind.LIGHT_POSE), {"lighting_service"}),
    (FindingRef(FindingKind.BLOCKED_AT_START, object_id="table_01"), {"composition"}),
    # The proposed amendment: Composition joins the mover's owner (it owns /objects/*/nav).
    (FindingRef(FindingKind.STUCK_BY_MOVER, object_id="cart_01"), {"zone_owner_1", "composition"}),
    (
        FindingRef(FindingKind.STUCK_AT_FEATURE, robot_id="jackal_0", feature_id="thr_kitchen"),
        {"robot_owner", "composition"},
    ),
    (FindingRef(FindingKind.FEET, robot_id="jackal_0"), {"robot_owner"}),
    (
        FindingRef(FindingKind.OBLIGATION, subject_pointer="/objects/cart_01/motion"),
        {"zone_owner_1"},
    ),
]


@pytest.mark.parametrize(("finding", "owners"), HY_COLUMN, ids=[f.kind.value for f, _ in HY_COLUMN])
def test_blame_routes_the_hy_column(apt: SceneSpec, finding: FindingRef, owners: set[str]) -> None:
    hints = pointer_hints(finding)
    assert (
        set(route(hints, write_map=WRITE_MAPS["Hy"], spec_doc=apt.model_dump(mode="json")))
        == owners
    )


def test_blame_routes_every_organisation_by_the_same_rule(apt: SceneSpec) -> None:
    doc = apt.model_dump(mode="json")
    hints = pointer_hints(FindingRef(FindingKind.STUCK_BY_MOVER, object_id="cart_01"))
    assert route(hints, write_map=WRITE_MAPS["Fn"], spec_doc=doc) == ["motion"]
    assert route(hints, write_map=WRITE_MAPS["Hi"], spec_doc=doc) == ["supervisor", "zone_owner_1"]
    owners = {"cart_01": "owner_cart"}
    assert route(hints, write_map=WRITE_MAPS["Hi-obj"], spec_doc=doc, object_owners=owners) == [
        "owner_cart",
        "supervisor",
    ]
    assert route(hints, write_map=WRITE_MAPS["all"], spec_doc=doc) == ["all"]


def test_a_motif_member_hint_is_redirected_to_the_params() -> None:
    hints = pointer_hints(
        FindingRef(FindingKind.COLLISION, robot_id="jackal_0", object_id="kitchen_units/1")
    )
    assert hints[0] == "/motifs/kitchen_units/params"


def test_attribution_correctness() -> None:
    hints = ["/objects/cart_01/nav/role", "/objects/cart_01/motion"]
    assert attribution_correct(hints, ["/objects/cart_01/nav/role"])
    assert attribution_correct(hints, ["/objects/cart_01/motion/keyframes/1/t_s"])
    assert attribution_correct(hints, ["/objects/cart_01"])  # a typed op on the whole object
    assert not attribution_correct(hints, ["/objects/chair_01/transform"])


def test_coupling_metrics() -> None:
    # A lighting patch that also flips a collision gate: CM1 and CM2.
    lit = coupling([E.LIGHT_CHANGED], {"DM2a": True, "LPI": True}, {"DM2a": False, "LPI": True})
    assert (lit.cm1, lit.cm2, lit.flipped_outside) == (True, True, ("DM2a",))
    # A placement patch that fixes a collision: neither.
    place = coupling([E.PLACEMENT_CHANGED], {"DM2a": False}, {"DM2a": True})
    assert (place.cm1, place.cm2) == (False, False)
    # A placement patch that breaks the light pose gate: CM2 only.
    pose = coupling([E.PLACEMENT_CHANGED], {"LPI": True}, {"LPI": False})
    assert (pose.cm1, pose.cm2) == (False, True)
    assert coupling_shares([lit, place, pose]) == {"cm1": 1 / 3, "cm2": 2 / 3, "n": 3}
    assert coupling_shares([]) == {"cm1": None, "cm2": None, "n": 0}


def test_validated_children_carry_their_events_and_conformance(apply_apt: Any) -> None:
    """A wrong declaration is logged as a conformance failure and never denied (03 §7.3)."""
    child = apply_apt(
        {"op": "replace", "path": "/objects/cart_01/nav/role", "value": "obstacle_carving"}
    )
    assert child.diff is not None
    assert child.diff.events == {E.NAV_ROLE_CHANGED}
    assert child.diff.undeclared == {E.NAV_ROLE_CHANGED}  # the fixture patch declared nothing
    assert not child.diff.conforms


def test_a_repeated_obligation_id_belongs_to_its_family() -> None:
    """The verifier names the k-th obligation with one id ``OB-MOVE_k``; without the family it has
    no domain and every flip of it counted as outside the patch's own."""
    assert gate_family("OB-MOVE_1") == gate_family("OB-MOVE") == "OB-MOVE"
    assert (
        gate_domains("OB-MOVE_2") == gate_domains("OB-MOVE") == frozenset({"motion", "placement"})
    )
    assert gate_family("DM2a") == "DM2" and gate_family("OB-UNKNOWN_x") == "OB-UNKNOWN_x"
    both = {"OB-MOVE": True, "OB-MOVE_1": True}
    flipped = {"OB-MOVE": False, "OB-MOVE_1": False}
    inside = coupling([E.PLACEMENT_CHANGED], both, flipped)
    assert not inside.cm2  # a placement patch flipping movement obligations is within its domain
