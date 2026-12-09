"""The v2 validation pipeline (03 §7.3, §7.6): every typed rejection, at its step, without a Unity
job; and the rules for ids, references, motif members and protected ids that S3-B08 fixes."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError, PatchRejection, V2ErrorCode
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.scene import SPEED_CAP_OF_PREFAB, SceneSpec
from scenelab.contracts.v2.validate import validate_root
from tests.contracts_v2.conftest import PARENT_ID, ROOT_ID, Apply


def replace(path: str, value: Any) -> dict[str, Any]:
    return {"op": "replace", "path": path, "value": value}


def rejected(apply: Apply, *ops: dict[str, Any], **kw: Any) -> PatchRejectedError:
    with pytest.raises(PatchRejectedError) as info:
        apply(*ops, **kw)
    return info.value


# --- step 9: an immutable child, the parent untouched --------------------------------------------
def test_child_carries_lineage_and_the_parent_is_unchanged(
    apt: SceneSpec, apply_apt: Apply
) -> None:
    before = apt.sha256()
    child = apply_apt(replace("/objects/cart_01/nav/role", "obstacle_carving"))
    assert (child.parent_id, child.root_id) == (PARENT_ID, ROOT_ID)
    assert child.spec.objects["cart_01"].nav.role == "obstacle_carving"
    assert apt.sha256() == before and apt.objects["cart_01"].nav.role == "obstacle_static"
    assert child.spec_sha256 == child.spec.sha256() != before
    with pytest.raises(ValueError):
        child.spec.objects["cart_01"].nav.role = "ignored"  # type: ignore[misc]


def test_the_worked_carving_repair_is_legal(
    apt: SceneSpec, apt_cat: Catalogue, apt_goal: GoalSpec
) -> None:
    """03 §5.2 step 6: the protected cart may switch to carving (fixtures/v2/patches)."""
    from scenelab.contracts.v2.patch import ScenePatch
    from scenelab.contracts.v2.validate import validate_patch
    from scenelab.contracts.v2.writemap import WRITE_MAPS
    from tests.contracts_v2.conftest import load

    patch = ScenePatch.model_validate(load("patches/apartment_carving.json"))
    child = validate_patch(
        apt,
        patch,
        catalogue=apt_cat,
        write_map=WRITE_MAPS["Hy"],
        role="composition",
        root_id=ROOT_ID,
        goal=apt_goal,
    )
    assert child.spec.objects["cart_01"].nav.role == "obstacle_carving"


# --- step 2: application ------------------------------------------------------------------------
def test_missing_targets_are_spec_invalid(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/objects/nobody/nav/role", "ignored"))
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "2")
    err = rejected(apply_apt, {"op": "remove_object", "id": "nobody"})
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "2")
    err = rejected(apply_apt, {"op": "remove", "path": "/robots/jackal_0/waypoints/7"})
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "2")


@pytest.mark.parametrize(
    "taken", ["table_01", "jackal_0", "hall", "z_hall", "lamp_hall", "thr_kitchen", "kitchen_units"]
)
def test_new_ids_share_one_namespace(apply_apt: Apply, taken: str) -> None:
    op = {
        "op": "add_object",
        "id": taken,
        "asset_id": "planter",
        "zone_id": "z_hall",
        "transform": {
            "position": {"x": 0.5, "y": 0.0, "z": 3.5},
            "yaw_deg": 0.0,
            "uniform_scale": 1.0,
        },
        "support": {"kind": "floor", "ref_id": None},
    }
    err = rejected(apply_apt, op)
    assert (err.v2_code, err.step) == (V2ErrorCode.ID_COLLISION, "2")


def test_apply_motif_and_generic_add_collide_too(apply_apt: Apply, apt: SceneSpec) -> None:
    call = apt.motifs["kitchen_units"].model_dump(mode="json")
    err = rejected(apply_apt, {"op": "apply_motif", "id": "table_01", "call": call})
    assert err.v2_code is V2ErrorCode.ID_COLLISION
    light = apt.lighting.lights["lamp_hall"].model_dump(mode="json")
    err = rejected(apply_apt, {"op": "add", "path": "/lighting/lights/cart_01", "value": light})
    assert err.v2_code is V2ErrorCode.ID_COLLISION


def test_unknown_asset_in_add_object(apply_apt: Apply) -> None:
    op = {
        "op": "add_object",
        "id": "sofa_01",
        "asset_id": "store_sofa_pack",
        "zone_id": "z_hall",
        "transform": {
            "position": {"x": 0.5, "y": 0.0, "z": 3.5},
            "yaw_deg": 0.0,
            "uniform_scale": 1.0,
        },
        "support": {"kind": "floor", "ref_id": None},
    }
    err = rejected(apply_apt, op)
    assert (err.v2_code, err.step) == (V2ErrorCode.UNKNOWN_ASSET, "2")


# --- steps 3 to 5 -------------------------------------------------------------------------------
def test_schema_and_bounds_are_spec_invalid(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/objects/chair_01/transform/uniform_scale", 2.0))
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "3")
    assert err.field_errors[0].pointer == "/objects/chair_01/transform/uniform_scale"
    err = rejected(
        apply_apt, replace("/objects/cart_01/physics/role", "static")
    )  # mover needs kinematic
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "3")


def test_catalogue_step(apply_apt: Apply, apt: SceneSpec, apt_cat: Catalogue) -> None:
    err = rejected(apply_apt, replace("/objects/chair_01/asset_id", "throne"))
    assert (err.v2_code, err.step) == (V2ErrorCode.UNKNOWN_ASSET, "4")
    err = rejected(apply_apt, replace("/objects/chair_01/render/material_variant", "gold"))
    assert (err.v2_code, err.step) == (V2ErrorCode.UNKNOWN_ASSET, "4")
    err = rejected(apply_apt, replace("/objects/chair_01/physics/material", "ice_v1"))
    assert (err.v2_code, err.step) == (V2ErrorCode.UNKNOWN_ASSET, "4")
    # A spec built for another catalogue is refused as a whole.
    other = Catalogue.model_validate(
        {**apt_cat.model_dump(mode="json"), "catalogue_id": "apartment_dev_v1"}
    )
    with pytest.raises(PatchRejectedError) as info:
        validate_root(apt, catalogue=other)
    assert info.value.field_errors[0].pointer == "/template_ref/catalogue_sha256"


def test_dangling_references(apply_apt: Apply) -> None:
    err = rejected(apply_apt, {"op": "remove_object", "id": "table_01"})  # the mug rests on it
    assert (err.v2_code, err.step) == (V2ErrorCode.DANGLING_REFERENCE, "5")
    err = rejected(apply_apt, replace("/lighting/sun/attach_to", "ghost_01"))
    assert err.v2_code is V2ErrorCode.DANGLING_REFERENCE
    err = rejected(apply_apt, replace("/objects/chair_01/zone_id", "z_garage"))
    assert err.v2_code is V2ErrorCode.DANGLING_REFERENCE


def test_removal_is_accepted_when_the_same_patch_removes_the_referrers(apply_apt: Apply) -> None:
    """03 §7.3: denied 'unless the same patch re-points or removes the referrer'.  The GoalSpec's
    relations also name the table, so this check runs without a goal."""
    child = apply_apt(
        {"op": "remove_object", "id": "mug_01"},
        {"op": "remove_object", "id": "table_01"},
        replace("/lighting/sun/attach_to", "world"),
        goal=None,
    )
    assert "table_01" not in child.spec.objects
    # With the GoalSpec, its relation 'on(mug_01, table_01)' still names both.
    err = rejected(
        apply_apt,
        {"op": "remove_object", "id": "mug_01"},
        {"op": "remove_object", "id": "table_01"},
    )
    assert err.v2_code is V2ErrorCode.DANGLING_REFERENCE
    assert err.field_errors[0].pointer.startswith("/goal/relations/")


def test_shell_bounds(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/shell/openings/door_kitchen/wall_ref/offset_m", 3.8))
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "5")
    overlapping = {
        "polygon": [{"x": 2, "z": 1}, {"x": 5, "z": 1}, {"x": 5, "z": 3}, {"x": 2, "z": 3}],
        "height_m": 2.6,
    }
    err = rejected(apply_apt, {"op": "add", "path": "/shell/rooms/annex", "value": overlapping})
    assert err.field_errors[0].code == "rooms_overlap"
    err = rejected(apply_apt, replace("/robots/jackal_0/goal/x", 4.0))  # leaves the GoalSpec region
    assert (err.v2_code, err.field_errors[0].code) == (V2ErrorCode.SPEC_INVALID, "goal_region")


def test_a_jackal_faster_than_its_controller_is_spec_invalid(
    apply_apt: Apply, yard_raw: dict[str, Any], yard_cat: Catalogue, yard_goal: GoalSpec
) -> None:
    """The schema admits 2.0 m/s for any robot, but the Jackal's follower drives at most 1.0 m/s
    (05 §5.1, JackalBody.MaxSpeedMS): a faster Jackal spec is refused at step 5 with the limit, so
    no spec asks Unity for a speed it silently caps."""
    err = rejected(apply_apt, replace("/robots/jackal_0/max_speed_m_s", 1.5))
    assert (err.v2_code, err.step) == (V2ErrorCode.SPEC_INVALID, "5")
    fe = err.field_errors[0]
    assert (fe.pointer, fe.code, fe.observed, fe.limit) == (
        "/robots/jackal_0/max_speed_m_s",
        "speed_above_controller_cap",
        1.5,
        SPEED_CAP_OF_PREFAB["jackal_ab_v1"],
    )
    assert "1.0 m/s" in fe.message
    child = apply_apt(replace("/robots/jackal_0/max_speed_m_s", 1.0))  # the cap itself is allowed
    assert child.spec.robots["jackal_0"].max_speed_m_s == 1.0
    # the humanoid has no controller cap below the schema's 2.0 m/s
    doc = copy.deepcopy(yard_raw)
    hid = next(r for r, robot in doc["robots"].items() if robot["prefab_id"] == "humanoid_kin_v1")
    doc["robots"][hid]["max_speed_m_s"] = 2.0
    assert (
        validate_root(doc, catalogue=yard_cat, goal=yard_goal).spec.robots[hid].max_speed_m_s == 2.0
    )


# --- step 6 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("op", "code"),
    [
        ({"op": "remove_object", "id": "cart_01"}, "protected_removed"),
        (replace("/objects/cart_01/motion", {"kind": "none", "keyframes": []}), "protected_locked"),
        (replace("/objects/cart_01/nav/role", "ignored"), "protected_locked"),
        ({"op": "remove", "path": "/shell/features/thr_kitchen"}, "protected_removed"),
        (replace("/shell/features/thr_kitchen/height_m", 0.12), "protected_range"),
    ],
)
def test_protected_ids(apply_apt: Apply, op: dict[str, Any], code: str) -> None:
    err = rejected(apply_apt, op)
    assert (err.v2_code, err.step) == (V2ErrorCode.PROTECTED_ID, "6")
    assert err.field_errors[0].code == code


def test_protected_feature_kind_is_locked_but_height_is_writable(
    apply_apt: Apply, apt: SceneSpec
) -> None:
    thr = apt.shell.features["thr_kitchen"].model_dump(mode="json")  # type: ignore[union-attr]
    ramp = {k: v for k, v in thr.items() if k not in ("kind", "height_m")} | {
        "kind": "ramp",
        "slope_deg": 5.0,
    }
    err = rejected(apply_apt, replace("/shell/features/thr_kitchen", ramp))
    assert err.field_errors[0].code == "protected_locked"
    child = apply_apt(replace("/shell/features/thr_kitchen/height_m", 0.0))
    assert child.spec.shell.features["thr_kitchen"].height_m == 0.0  # type: ignore[union-attr]


def test_protected_mover_may_change_its_path(apply_apt: Apply) -> None:
    child = apply_apt(replace("/objects/cart_01/motion/keyframes/1/t_s", 9.0))
    assert child.spec.objects["cart_01"].motion.keyframes[1].t_s == 9.0


# --- step 7 -------------------------------------------------------------------------------------
def test_repeats_are_denied(apply_apt: Apply, apt: SceneSpec) -> None:
    err = rejected(apply_apt, replace("/objects/cart_01/nav/role", "obstacle_static"))  # a no-op
    assert (err.v2_code, err.step) == (V2ErrorCode.REPEAT, "7")
    first = apply_apt(replace("/lighting/exposure/fixed_ev", 0.5))
    # Reworded but identical: the same child reached by replacing the parent section.
    exposure = {"fixed_ev": 0.5}
    err = rejected(apply_apt, replace("/lighting/exposure", exposure), seen=(first.spec_sha256,))
    assert err.v2_code is V2ErrorCode.REPEAT


# --- step 8 -------------------------------------------------------------------------------------
def test_precheck_failures_are_typed(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/shell/openings/door_kitchen/width_m", 0.4))
    assert (err.v2_code, err.step) == (V2ErrorCode.PRECHECK_FAIL, "8")


def test_rejection_contract(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/seed", 3))
    rej = err.to_rejection()
    assert PatchRejection.model_validate(rej.model_dump(mode="json")) == rej
    assert (
        rej.code == "ACCESS_DENIED" and rej.step == "1" and rej.field_errors[0].pointer == "/seed"
    )


# --- motifs ------------------------------------------------------------------------------------
def test_motif_members_are_deterministic(
    apt: SceneSpec, apt_cat: Catalogue, yard: SceneSpec, yard_cat: Catalogue
) -> None:
    members = expand_all(apt, apt_cat)
    assert [m.id for m in members] == ["kitchen_units/0", "kitchen_units/1", "kitchen_units/2"]
    assert members == expand_all(apt, apt_cat)
    # Backs to the kitchen's south wall (z = 0), facing +z into the room.
    assert all(abs(m.yaw_deg) < 1e-9 for m in members)
    assert [round(m.x, 3) for m in members] == [4.5, 5.5, 6.35]
    yard_members = expand_all(yard, yard_cat)
    assert [m.id for m in yard_members][:3] == ["bollards/0", "bollards/1", "bollards/2"]
    assert len(yard_members) == 3 + 4
    # A seed change does not move a member.
    reseeded = SceneSpec.model_validate({**apt.model_dump(mode="json"), "seed": 99})
    assert expand_all(reseeded, apt_cat) == members


def test_motif_that_overruns_its_wall_is_spec_invalid(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/motifs/kitchen_units/params/start_offset_m", 2.0))
    assert (err.v2_code, err.field_errors[0].code) == (V2ErrorCode.SPEC_INVALID, "motif_expansion")


def test_motif_members_are_not_patchable(apply_apt: Apply) -> None:
    err = rejected(apply_apt, replace("/objects/kitchen_units~10/transform/yaw_deg", 5.0))
    assert err.v2_code is V2ErrorCode.SPEC_INVALID  # no such object: members live only in expansion


# --- roots --------------------------------------------------------------------------------------
def test_root_rules(apt: SceneSpec, apt_cat: Catalogue, apt_goal: GoalSpec) -> None:
    doc = apt.model_dump(mode="json")
    doc["objects"]["hall"] = copy.deepcopy(
        doc["objects"]["chair_01"]
    )  # an object named like a room
    with pytest.raises(PatchRejectedError) as info:
        validate_root(doc, catalogue=apt_cat, goal=apt_goal)
    assert (info.value.v2_code, info.value.step) == (V2ErrorCode.ID_COLLISION, "5")
    doc = apt.model_dump(mode="json")
    del doc["objects"]["cart_01"]
    with pytest.raises(PatchRejectedError) as info:
        validate_root(doc, catalogue=apt_cat, goal=apt_goal)
    assert info.value.v2_code is V2ErrorCode.PROTECTED_ID
    with pytest.raises(PatchRejectedError) as info:
        validate_root(apt, catalogue=apt_cat, goal=apt_goal, seen_spec_hashes={apt.sha256()})
    assert info.value.v2_code is V2ErrorCode.REPEAT


# --- properties ---------------------------------------------------------------------------------
@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    path=st.sampled_from(
        [
            "/objects/chair_01/transform/yaw_deg",
            "/objects/chair_01/physics/mass_kg",
            "/objects/table_01/transform/position/x",
            "/lighting/sun/elevation_deg",
            "/lighting/urp/shadow_distance_m",
            "/robots/jackal_0/max_speed_m_s",
            "/robots/jackal_0/spawn/position/z",
            "/shell/features/thr_kitchen/height_m",
            "/zones/z_hall/aabb_xz/max_x",
        ]
    ),
    value=st.one_of(
        st.floats(min_value=-200, max_value=200, allow_nan=False),
        st.sampled_from([0, 1, -1, "x", None, True]),
    ),
)
def test_property_validation_is_deterministic_and_never_mutates_the_parent(
    apt: SceneSpec, apply_apt: Apply, path: str, value: Any
) -> None:
    before = apt.sha256()
    outcomes = []
    for _ in range(2):
        try:
            child = apply_apt(replace(path, value))
            outcomes.append(("ok", child.spec_sha256))
            assert SceneSpec.model_validate(child.spec.model_dump(mode="json")) == child.spec
        except PatchRejectedError as exc:
            outcomes.append((exc.v2_code.value, exc.step))
    assert outcomes[0] == outcomes[1]
    assert apt.sha256() == before
