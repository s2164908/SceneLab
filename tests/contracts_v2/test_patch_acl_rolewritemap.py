"""S3-B08 acceptance: the patch access check against every organisation's ``RoleWriteMap``
(``test_patch_acl_rolewritemap``; 03 §7.4 and §7.6 steps 1 and 1b)."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scenelab.contracts.v2.errors import PatchRejectedError, V2ErrorCode
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.writemap import (
    OBJECT_CLASSES,
    WRITE_MAPS,
    PointerDenied,
    RoleWriteMap,
    WriteClass,
    classify_pointer,
)
from tests.contracts_v2.conftest import Apply

W = WriteClass


def replace(path: str, value: Any) -> dict[str, Any]:
    return {"op": "replace", "path": path, "value": value}


def leaf_pointers(node: Any, prefix: str = "") -> list[str]:
    """Every pointer into a spec's JSON form (containers and leaves)."""
    out = [prefix] if prefix else []
    if isinstance(node, dict):
        for k, v in node.items():
            out += leaf_pointers(v, f"{prefix}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out += leaf_pointers(v, f"{prefix}/{i}")
    return out


# --- the write maps themselves -----------------------------------------------------------------
def test_each_decomposition_assigns_every_class_exactly_once() -> None:
    for org, wm in WRITE_MAPS.items():
        holders: dict[WriteClass, list[str]] = {c: [] for c in WriteClass}
        for role, classes in wm.roles.items():
            for c in classes:
                holders[c].append(role)
        for c in wm.scoped_classes:
            holders[c].append(f"<{wm.scope} owners>")
        if org == "all":
            assert all(h == ["all"] for h in holders.values())
        else:
            assert all(len(h) == 1 for h in holders.values()), (org, holders)


def test_every_decomposition_has_six_agents_in_the_reference_partitions() -> None:
    """Spine v2 S3.5: Fn has 6 roles; Hi and Hy have 3 fixed roles + 3 zone owners; Hi-obj has a
    Supervisor + 5 object owners (N = 5)."""
    assert len(WRITE_MAPS["Fn"].roles) == 6
    assert len(WRITE_MAPS["Hi"].roles) == 3 and WRITE_MAPS["Hi"].scope == "zone"
    assert len(WRITE_MAPS["Hy"].roles) == 3 and WRITE_MAPS["Hy"].scope == "zone"
    assert len(WRITE_MAPS["Hi-obj"].roles) == 1 and WRITE_MAPS["Hi-obj"].scope == "object"
    assert WRITE_MAPS["Hy-inv"].roles == WRITE_MAPS["Hy"].roles


def test_a_map_that_gives_a_class_twice_is_refused() -> None:
    with pytest.raises(ValueError, match="assigned to both"):
        RoleWriteMap(
            organisation="Fn",
            roles={"a": list(WriteClass), "b": [W.CAMERA]},
            scope="none",
        )
    with pytest.raises(ValueError, match="without a writer"):
        RoleWriteMap(organisation="Fn", roles={"a": [W.CAMERA]}, scope="none")


@pytest.mark.parametrize(
    ("pointer", "classes"),
    [
        ("/shell/openings/door_kitchen/width_m", {W.LAYOUT}),
        ("/zones/z_hall/aabb_xz", {W.LAYOUT}),
        ("/objects/cart_01/zone_id", {W.LAYOUT}),
        ("/motifs/kitchen_units/params/gap_m", {W.LAYOUT}),
        ("/presentation_camera/fov_deg", {W.CAMERA}),
        ("/objects/cart_01/transform/position/x", {W.OBJECT_PLACEMENT}),
        ("/objects/cart_01/asset_id", {W.OBJECT_PLACEMENT}),
        ("/objects/cart_01/render/material_variant", {W.OBJECT_PLACEMENT}),
        ("/objects/cart_01/render/cast_shadows", {W.OBJECT_SHADOW_FLAGS}),
        ("/objects/cart_01/render", {W.OBJECT_PLACEMENT, W.OBJECT_SHADOW_FLAGS}),
        ("/objects/cart_01/physics/material", {W.OBJECT_PHYSICS}),
        ("/objects/cart_01/motion/keyframes/0/t_s", {W.OBJECT_MOTION}),
        ("/objects/cart_01/nav/role", {W.OBJECT_NAV}),
        ("/navigation/include_layers", {W.NAVIGATION}),
        ("/robots/jackal_0/render/cast_shadows", {W.ROBOT_RENDER}),
        ("/robots/jackal_0/params/wheel_friction", {W.ROBOT_PHYSICS}),
        ("/robots/jackal_0/payload", {W.ROBOT_PHYSICS}),
        ("/robots/jackal_0/waypoints/0", {W.ROBOT_MOTION}),
        ("/robots/jackal_0/max_speed_m_s", {W.ROBOT_MOTION}),
        ("/lighting/urp/shadow_distance_m", {W.LIGHTING}),
        ("/lighting/sun/attach_to", {W.LIGHTING}),
    ],
)
def test_pointer_classes_follow_the_03_table(pointer: str, classes: set[WriteClass]) -> None:
    assert classify_pointer(pointer.split("/")[1:]) == classes


@pytest.mark.parametrize(
    "pointer",
    [
        "/seed",
        "/scene_id",
        "/family",
        "/template_ref/catalogue_sha256",
        "/shell/kind",
        "/lighting/mode",
        "/robots/jackal_0/prefab_id",
        "/robots/jackal_0/driver",
        "/robots/jackal_0",
        "/objects/cart_01",
        "/objects/cart_01/hierarchy",
        "/time/fixed_delta",
    ],
)
def test_immutable_and_template_owned_pointers_are_denied(pointer: str, apply_apt: Apply) -> None:
    with pytest.raises(PointerDenied):
        classify_pointer(pointer.split("/")[1:])
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(replace(pointer, 1))
    assert info.value.v2_code is V2ErrorCode.ACCESS_DENIED and info.value.step == "1"


@settings(max_examples=150, deadline=None)
@given(tokens=st.lists(st.text(alphabet="abcz_01/-~*", min_size=0, max_size=12), max_size=6))
def test_property_classification_never_crashes(tokens: list[str]) -> None:
    try:
        classes = classify_pointer(tokens)
    except PointerDenied:
        return
    assert classes and classes <= set(WriteClass)


def test_property_every_spec_pointer_has_one_writer_per_class(apt: SceneSpec) -> None:
    """Over every pointer of the canonical spec: a writable pointer needs one or two classes, and in
    each decomposition each class has exactly one holder (fixed role or scoped owners)."""
    for pointer in leaf_pointers(apt.model_dump(mode="json")):
        try:
            classes = classify_pointer(pointer.split("/")[1:])
        except PointerDenied:
            continue
        assert 1 <= len(classes) <= 2, pointer
        for org, wm in WRITE_MAPS.items():
            if org == "all":
                continue
            for cls in classes:
                fixed = [r for r, cs in wm.roles.items() if cls in cs]
                scoped = cls in wm.scoped_classes
                assert len(fixed) + int(scoped) == 1, (org, pointer, cls)
                if scoped:
                    assert cls in OBJECT_CLASSES


# --- organisations end to end ------------------------------------------------------------------
ALLOWED = [
    # (org, role, op, object_owners)
    ("all", "all", replace("/objects/cart_01/nav/role", "obstacle_carving"), None),
    ("all", "all", replace("/lighting/urp/shadow_distance_m", 30.0), None),
    ("Fn", "lighting", replace("/objects/cart_01/render/cast_shadows", "off"), None),
    ("Fn", "lighting", replace("/robots/jackal_0/render/cast_shadows", "off"), None),
    ("Fn", "motion", replace("/objects/cart_01/nav/role", "obstacle_carving"), None),
    ("Fn", "motion", replace("/robots/jackal_0/max_speed_m_s", 0.6), None),
    ("Fn", "physics", replace("/robots/jackal_0/params/wheel_friction", 0.8), None),
    ("Fn", "physics", replace("/objects/chair_01/physics/mass_kg", 6.0), None),
    ("Fn", "placement", replace("/objects/chair_01/transform/yaw_deg", 90.0), None),
    ("Fn", "camera", replace("/presentation_camera/fov_deg", 55.0), None),
    ("Fn", "layout", replace("/shell/openings/door_kitchen/width_m", 1.1), None),
    ("Hi", "zone_owner_2", replace("/objects/chair_01/render/cast_shadows", "off"), None),
    ("Hi", "zone_owner_2", replace("/objects/chair_01/physics/mass_kg", 6.0), None),
    ("Hi", "supervisor", replace("/objects/chair_01/nav/role", "obstacle_carving"), None),
    ("Hi", "lights_owner", replace("/lighting/exposure/fixed_ev", 0.5), None),
    ("Hi", "robot_owner", replace("/robots/jackal_0/render/cast_shadows", "off"), None),
    ("Hy", "zone_owner_1", replace("/objects/cart_01/physics/mass_kg", 30.0), None),
    ("Hy", "composition", replace("/objects/cart_01/nav/role", "obstacle_carving"), None),
    ("Hy", "lighting_service", replace("/objects/cart_01/render/cast_shadows", "off"), None),
    ("Hy", "robot_owner", replace("/robots/jackal_0/payload/mass_kg", 3.0), None),
    ("Hy-inv", "zone_owner_2", replace("/objects/chair_01/physics/mass_kg", 6.0), None),
    (
        "Hi-obj",
        "owner_chair",
        replace("/objects/chair_01/physics/mass_kg", 6.0),
        {"chair_01": "owner_chair"},
    ),
    ("Hi-obj", "supervisor", replace("/lighting/exposure/fixed_ev", 0.5), None),
]


@pytest.mark.parametrize(("org", "role", "op", "owners"), ALLOWED)
def test_patch_acl_rolewritemap_allows(
    apply_apt: Apply, org: str, role: str, op: dict[str, Any], owners: dict[str, str] | None
) -> None:
    child = apply_apt(op, org=org, role=role, object_owners=owners)
    assert child.parent_id is not None


DENIED = [
    # (org, role, op, object_owners, step)
    ("Fn", "lighting", replace("/objects/cart_01/nav/role", "obstacle_carving"), None, "1"),
    ("Fn", "placement", replace("/objects/cart_01/render/cast_shadows", "off"), None, "1"),
    ("Fn", "motion", replace("/robots/jackal_0/params/wheel_friction", 0.8), None, "1"),
    ("Fn", "layout", replace("/presentation_camera/fov_deg", 55.0), None, "1"),
    ("Fn", "nobody", replace("/presentation_camera/fov_deg", 55.0), None, "1"),
    ("Hi", "zone_owner_2", replace("/objects/chair_01/nav/role", "obstacle_carving"), None, "1"),
    ("Hi", "zone_owner_1", replace("/objects/chair_01/physics/mass_kg", 6.0), None, "1b"),
    ("Hi", "supervisor", replace("/lighting/exposure/fixed_ev", 0.5), None, "1"),
    ("Hy", "zone_owner_1", replace("/objects/cart_01/render/cast_shadows", "off"), None, "1"),
    ("Hy", "zone_owner_1", replace("/objects/chair_01/physics/mass_kg", 6.0), None, "1b"),
    ("Hy", "zone_owner_1", replace("/objects/cart_01/zone_id", "z_kitchen"), None, "1"),
    ("Hy", "robot_owner", replace("/robots/jackal_0/render/cast_shadows", "off"), None, "1"),
    ("Hy", "composition", replace("/objects/cart_01/physics/mass_kg", 30.0), None, "1"),
    (
        "Hi-obj",
        "owner_chair",
        replace("/objects/table_01/physics/mass_kg", 31.0),
        {"chair_01": "owner_chair"},
        "1b",
    ),
    (
        "Hi-obj",
        "supervisor",
        replace("/objects/table_01/physics/mass_kg", 31.0),
        {"chair_01": "owner_chair"},
        "1",
    ),
]


@pytest.mark.parametrize(("org", "role", "op", "owners", "step"), DENIED)
def test_patch_acl_rolewritemap_denies(
    apply_apt: Apply,
    org: str,
    role: str,
    op: dict[str, Any],
    owners: dict[str, str] | None,
    step: str,
) -> None:
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(op, org=org, role=role, object_owners=owners)
    assert info.value.v2_code is V2ErrorCode.ACCESS_DENIED
    assert info.value.step == step


def _chair(**kw: Any) -> dict[str, Any]:
    op = {
        "op": "add_object",
        "id": "chair_02",
        "asset_id": "chair",
        "zone_id": "z_kitchen",
        "transform": {
            "position": {"x": 4.5, "y": 0.0, "z": 3.3},
            "yaw_deg": 0.0,
            "uniform_scale": 1.0,
        },
        "support": {"kind": "floor", "ref_id": None},
    }
    op.update(kw)
    return op


def test_zone_owner_adds_only_in_its_own_zone(apply_apt: Apply) -> None:
    child = apply_apt(_chair(), org="Hy", role="zone_owner_2")
    assert child.spec.objects["chair_02"].physics.role == "dynamic_prop"  # catalogue default
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(_chair(zone_id="z_hall"), org="Hy", role="zone_owner_2")
    assert (info.value.v2_code, info.value.step) == (V2ErrorCode.ACCESS_DENIED, "1b")


def test_zone_owner_may_not_set_sections_it_does_not_own(apply_apt: Apply) -> None:
    """add_object with an explicit nav section needs Composition's class in Hy."""
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(_chair(nav={"role": "ignored"}), org="Hy", role="zone_owner_2")
    assert (info.value.v2_code, info.value.step) == (V2ErrorCode.ACCESS_DENIED, "1")


def test_zone_containment_is_checked_after_application(apply_apt: Apply) -> None:
    """Moving the chair across the kitchen wall into the hall leaves zone z_kitchen."""
    move = {
        "op": "move_object",
        "id": "chair_01",
        "transform": {
            "position": {"x": 2.0, "y": 0.0, "z": 3.3},
            "yaw_deg": 0.0,
            "uniform_scale": 1.0,
        },
    }
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(move, org="Hy", role="zone_owner_2")
    assert (info.value.v2_code, info.value.step) == (V2ErrorCode.ACCESS_DENIED, "1b")
    assert info.value.field_errors[0].code == "zone_containment"
    # The same move by the single-context role is not zone-scoped (and then fails nothing else).
    assert apply_apt(move).spec.objects["chair_01"].transform.position.x == 2.0


def test_a_fixed_role_cannot_become_a_zone_owner(apt: SceneSpec, apply_apt: Apply) -> None:
    """Composition naming itself a zone's owner gains no object writes."""
    doc = apt.model_dump(mode="json")
    doc["zones"]["z_kitchen"]["owner_role"] = "composition"
    parent = SceneSpec.model_validate(doc)
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(
            replace("/objects/chair_01/physics/mass_kg", 6.0),
            org="Hy",
            role="composition",
            parent=parent,
        )
    assert info.value.step == "1"


@pytest.mark.parametrize(
    ("op", "message"),
    [
        ({"op": "add", "path": "/objects/cup_02", "value": {}}, "typed ops"),
        ({"op": "remove", "path": "/objects/mug_01"}, "typed ops"),
        ({"op": "add", "path": "/motifs/row_2", "value": {}}, "apply_motif"),
        ({"op": "remove", "path": "/robots/jackal_0"}, "OB-ROBOT"),
        ({"op": "add", "path": "/lighting/sun/shadows_extra", "value": 1}, "use replace"),
    ],
)
def test_generic_ops_are_confined(apply_apt: Apply, op: dict[str, Any], message: str) -> None:
    with pytest.raises(PatchRejectedError) as info:
        apply_apt(op)
    assert info.value.v2_code is V2ErrorCode.ACCESS_DENIED
    assert message in info.value.field_errors[0].message
