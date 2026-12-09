"""S3-B37: the owned TemplateExtractor on a synthetic ProcTHOR-format house, the owned yard layouts and
the SDF light rig; the fragment leakage audit and its sanitiser; admission into records."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import Vec2
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.study3 import ExemplarFragment, TemplateLicence, TemplateSource
from scenelab.contracts.v2.validate import validate_root
from scenelab.eval.lgate import Constant
from scenelab.paths import repo_root
from scenelab.templates_v2.audit import (
    audit,
    canary_hits,
    family_constants,
    pattern_of,
    sanitise_lights,
    shown_view,
)
from scenelab.templates_v2.build import admit
from scenelab.templates_v2.extractor import (
    PROCTHOR_EXTRACTOR,
    letters,
    object_type,
    owned_yard_fragment,
    procthor_fragment,
    ros_to_unity,
    sdf_light_rig,
)
from tests.templates_v2.procthor_house import house

REPO = repo_root()


def _family(family: str) -> tuple[Catalogue, SceneSpec]:
    base = REPO / "catalogue" / family
    return (
        Catalogue.model_validate_json((base / "catalogue.json").read_bytes()),
        SceneSpec.model_validate_json((base / "reference" / "scene.json").read_bytes()),
    )


APT_CAT, APT_REF = _family("apartment_v1")
YARD_CAT, YARD_REF = _family("street_yard_v1")


def test_letters_ids_have_no_digits() -> None:
    assert [letters(i) for i in (0, 1, 25, 26, 27, 701)] == ["a", "b", "z", "ba", "bb", "baz"]
    assert all(not re.search(r"\d", letters(i)) for i in range(2000))


def test_object_type_reads_procthor_ids() -> None:
    assert object_type({"objectType": "Sofa", "id": "x"}) == "Sofa"
    assert object_type({"id": "ArmChair|3|2"}) == "ArmChair"
    assert object_type({"assetId": "Fridge_7"}) == "Fridge"
    assert object_type({}) == ""


def test_a_procthor_house_becomes_a_valid_apartment_fragment() -> None:
    ex = procthor_fragment(house(), exemplar_id="ex-t", catalogue=APT_CAT, reference=APT_REF)
    assert ex.reason is None and ex.fragment is not None and ex.carrier is not None
    frag = ex.fragment
    # Translated to the origin, on the grid, renamed with letters.
    assert frag.shell.kind == "room"
    rooms = frag.shell.rooms
    assert sorted(rooms) == ["room_a", "room_b"]
    assert [(v.x, v.z) for v in rooms["room_a"].polygon] == [
        (0.0, 0.0),
        (0.0, 4.0),
        (5.0, 4.0),
        (5.0, 0.0),
    ]
    assert frag.room_types == ["living", "kitchen"] and frag.floor_area_m2 == 32.0
    door, win = frag.shell.openings["door_a"], frag.shell.openings["win_a"]
    assert (door.wall_ref.room_id, door.wall_ref.edge, door.wall_ref.offset_m) == ("room_a", 2, 1.9)
    assert (door.width_m, door.height_m, door.sill_m) == (1.3, 2.1, 0.0)
    assert (win.wall_ref.edge, win.sill_m, win.height_m) == (0, 0.9, 1.1)
    assets = sorted(o.asset_id for o in frag.objects.values())
    assert assets == ["armchair_01", "chair", "kitchen_fridge_large", "lounge_sofa", "table"]
    # 7 source objects (6 top-level, 1 child): the toilet is unmapped, the pillow a child.
    assert ex.dropped == {"child": 1, "unmapped": 1, "sun": 1, "precheck": 0}
    assert ex.mapped_coverage == round(5 / 7, 4)
    assert list(frag.lights) == ["lamp_a"] and frag.lights["lamp_a"].shadows == "soft"
    assert sorted(frag.zones) == ["zone_a", "zone_b"]
    assert all(
        o.zone_id == f"zone_{o.support.ref_id[5:]}"
        for o in frag.objects.values()
        if o.support.ref_id
    )
    # The carrier is the reference scene with the fragment and the robot at a free spot.
    assert validate_root(ex.carrier, catalogue=APT_CAT).spec_sha256 == ex.carrier.sha256()
    assert ex.carrier.template_ref == APT_REF.template_ref
    view = json.dumps(shown_view(frag))
    assert "ex-t" not in view and "Sofa" not in view and "room|" not in view


def test_off_grid_vertices_are_rounded_and_a_house_of_the_wrong_size_is_refused() -> None:
    # ProcTHOR's cells are 2.136 m: every vertex is rounded to the 0.1 m grid, the same value the same way.
    off = house(offset=0.0)
    for room in off["rooms"]:
        for p in room["floorPolygon"]:
            p["x"] = {5.0: 5.04, 8.0: 7.956}.get(p["x"], p["x"])
    for wall in off["walls"]:
        for p in wall["polygon"]:
            p["x"] = {5.0: 5.04}.get(p["x"], p["x"])
    ex = procthor_fragment(off, exemplar_id="e", catalogue=APT_CAT, reference=APT_REF)
    assert ex.fragment is not None
    a, b = ex.fragment.shell.rooms["room_a"], ex.fragment.shell.rooms["room_b"]
    assert {v.x for v in a.polygon} == {0.0, 5.0} and {v.x for v in b.polygon} == {5.0, 8.0}
    assert ex.fragment.shell.openings["door_a"].wall_ref.edge == 2  # on the shared, rounded wall
    one = house()
    one["rooms"] = one["rooms"][:1]
    assert (
        procthor_fragment(one, exemplar_id="e", catalogue=APT_CAT, reference=APT_REF).reason
        == "room_count"
    )
    odd = house()
    odd["rooms"][1]["roomType"] = "Garage"
    assert (
        procthor_fragment(odd, exemplar_id="e", catalogue=APT_CAT, reference=APT_REF).reason
        == "room_type"
    )
    bare = house()
    bare["objects"] = bare["objects"][:1]
    assert (
        procthor_fragment(bare, exemplar_id="e", catalogue=APT_CAT, reference=APT_REF).reason
        == "too_few_objects"
    )


def test_overlapping_and_escaping_objects_are_dropped_and_counted() -> None:
    h = house()
    h["objects"].append(
        {"id": "Chair|4|9", "position": {"x": 7.5, "y": 0.4, "z": 1.6}, "rotation": {"y": 0}}
    )
    h["objects"].append(
        {"id": "Sofa|3|9", "position": {"x": 1.2, "y": 0.4, "z": 4.6}, "rotation": {"y": 0}}
    )
    ex = procthor_fragment(h, exemplar_id="e", catalogue=APT_CAT, reference=APT_REF)
    assert ex.fragment is not None
    assert ex.dropped["outside_room"] == 1  # the sofa across the north wall
    assert ex.dropped["precheck"] == 1  # the chair inside the dining table


def test_owned_yard_layouts_are_seeded_valid_and_hazard_free() -> None:
    a = owned_yard_fragment(5, exemplar_id="y", catalogue=YARD_CAT, reference=YARD_REF)
    b = owned_yard_fragment(5, exemplar_id="y", catalogue=YARD_CAT, reference=YARD_REF)
    c = owned_yard_fragment(6, exemplar_id="y", catalogue=YARD_CAT, reference=YARD_REF)
    assert a.fragment is not None and a.fragment == b.fragment and a.fragment != c.fragment
    frag = a.fragment
    assert frag.shell.kind == "yard" and not frag.shell.features and not frag.lights
    assert (
        frag.room_types == []
        and frag.floor_area_m2 == frag.shell.extent_m.x_m * frag.shell.extent_m.z_m
    )
    assert {t.tile_id for t in frag.shell.tile_grid.values()} <= set(YARD_CAT.tiles)
    assert a.carrier is not None and validate_root(a.carrier, catalogue=YARD_CAT)


def test_sdf_light_rig_converts_frames_and_refuses_entities() -> None:
    assert ros_to_unity(1.0, 2.0, 3.0) == (-2.0, 3.0, 1.0)
    world = b"""<?xml version="1.0"?><sdf version="1.6"><world name="w">
      <light name="a" type="point"><pose>2 1 2.5 0 0 0</pose><cast_shadows>true</cast_shadows>
        <attenuation><range>6</range></attenuation></light>
      <light name="b" type="spot"><pose>4 -1 2.4 0 0 0</pose>
        <spot><outer_angle>0.6</outer_angle></spot></light>
      <light name="sun" type="directional"><pose>0 0 10 0 0 0</pose></light>
    </world></sdf>"""
    lights, dropped = sdf_light_rig(world)
    assert dropped == {"directional": 1}
    assert [(lt["id"], lt["type"], lt["shadows"]) for lt in lights] == [
        ("lamp_a", "point", "hard"),
        ("lamp_b", "spot", "none"),
    ]
    a, b = lights
    assert (a["x"], a["y"], a["z"]) == (0.0, 2.5, 0.0) and (b["x"], b["z"]) == (2.0, 2.0)
    assert a["range_m"] == 6.0 and round(b["spot_angle_deg"], 2) == 68.75
    with pytest.raises(ValueError):
        sdf_light_rig(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><sdf/>')


# --- the audit ------------------------------------------------------------------------------------ #
def _fragment() -> ExemplarFragment:
    ex = procthor_fragment(house(), exemplar_id="ex-t", catalogue=APT_CAT, reference=APT_REF)
    assert ex.fragment is not None
    return ex.fragment


def test_pointer_patterns_hide_ids() -> None:
    assert pattern_of(("shell", "openings", "door_a", "width_m")) == "/shell/openings/*/width_m"
    assert (
        pattern_of(("shell", "rooms", "room_a", "polygon", "3", "x"))
        == "/shell/rooms/*/polygon/*/x"
    )
    assert pattern_of(("lights", "lamp_b", "intensity")) == "/lights/*/intensity"


def test_geometry_is_listed_and_a_door_at_a_constant_width_is_a_hit() -> None:
    constants = [
        Constant("apartment_v1", "defect", "Dx=defect", 1.3, "test"),
        Constant("apartment_v1", "threshold", "T", 4.0, "test"),
    ]
    result = audit(_fragment(), constants)
    assert not result["passed"] and {h["matched"] for h in result["hits"]} == {
        "1.3"
    }  # door and window
    assert result["listed"]["exemplar_geometry:T"] > 0  # the 4.0 m walls are listed, not hits
    clean = audit(_fragment(), [Constant("apartment_v1", "threshold", "T", 4.0, "test")])
    assert clean["passed"] and not clean["hits"]


def test_the_audit_refuses_hazards_and_source_names() -> None:
    frag = _fragment()
    doc = frag.model_dump(mode="json")
    doc["shell"]["features"] = {
        "thr_a": {
            "kind": "threshold",
            "pose": {"position": {"x": 5.0, "y": 0.0, "z": 2.0}, "yaw_deg": 90.0},
            "width_m": 1.2,
            "depth_m": 0.1,
            "height_m": 0.02,
        }
    }
    assert audit(ExemplarFragment.model_validate(doc), [])["structure"]
    assert (
        canary_hits('{"note": "FloorPlan1_physics"}')
        and canary_hits("small house")
        and canary_hits("ProcTHOR")
    )
    assert not canary_hits('{"objects": {"obj_a": {"asset_id": "lounge_sofa"}}}')


def test_the_sanitiser_drops_only_lights_at_a_constant() -> None:
    frag = _fragment()
    assert frag.lights["lamp_a"].intensity == 3.0
    out, removed = sanitise_lights(frag, [Constant("apartment_v1", "threshold", "T", 3.0, "test")])
    assert removed == 1 and out.lights == {} and out.objects == frag.objects
    same, none = sanitise_lights(frag, [Constant("apartment_v1", "threshold", "T", 9.9, "test")])
    assert none == 0 and same is frag


def test_admission_records_provenance_audit_and_carrier() -> None:
    ex = procthor_fragment(house(), exemplar_id="ex-t", catalogue=APT_CAT, reference=APT_REF)
    got = admit(
        ex,
        source=TemplateSource(
            url="https://github.com/allenai/procthor-10k",
            commit="4391935",
            archive_sha256="a" * 64,
            retrieved_at="2026-10-22",
            item="val.jsonl.gz:0",
        ),
        licence=TemplateLicence(spdx="Apache-2.0", tier="tier1", text_sha256="b" * 64),
        extractor=PROCTHOR_EXTRACTOR,
        catalogue=APT_CAT,
        reference=APT_REF,
        constants=family_constants("apartment_v1"),
    )
    assert not isinstance(got, str)
    frag, rec = got
    assert (
        rec.exemplar_id == "ex-t"
        and rec.kind == "layout"
        and rec.catalogue_sha256 == APT_CAT.sha256()
    )
    assert rec.carrier_spot == Vec2(x=ex.spot[0], z=ex.spot[1])  # type: ignore[index]
    # The family's constants include 3.0, so the lamp is sanitised away.
    assert rec.dropped.get("light_constant") == 1 and frag.lights == {}
    refused = copy.deepcopy(ex)
    refused.fragment = None
    refused.reason = "room_count"
    assert (
        admit(
            refused,
            source=rec.source,
            licence=rec.licence,
            extractor=rec.extractor,
            catalogue=APT_CAT,
            reference=APT_REF,
            constants=[],
        )
        == "room_count"
    )


def test_the_extractor_reads_no_name_into_a_fragment() -> None:
    blob = json.dumps(shown_view(_fragment()))
    for name in ("Sofa", "Fridge", "Toilet", "LivingRoom", "Doorway", "wall|", "|"):
        assert name not in blob


def test_pool_files_live_where_the_l_gates_scan_them() -> None:
    cfg = json.loads((REPO / "config" / "lgate_v1.json").read_text())
    assert "exemplars/**/*.json" in cfg["surfaces"]["exemplar"]
    for path in sorted((REPO / "exemplars").rglob("*")):
        if path.is_file():
            assert path.suffix == ".json" and path.parent == REPO / "exemplars" / "study3b", path
    assert Path("exemplars/study3b").as_posix() in str((REPO / "exemplars" / "study3b").as_posix())


def test_a_light_rig_is_admitted_with_lights_at_a_constant_removed() -> None:
    from scenelab.templates_v2.build import admit_light_rig
    from scenelab.templates_v2.extractor import SDF_EXTRACTOR

    world = b"""<?xml version="1.0"?><sdf version="1.6"><world name="w">
      <light name="ceiling" type="point"><pose>2 1 2.5 0 0 0</pose><attenuation><range>20</range></attenuation></light>
      <light name="tv" type="point"><pose>4 -1 1.1 0 0 0</pose><attenuation><range>3</range></attenuation></light>
    </world></sdf>"""
    lights, dropped = sdf_light_rig(world)
    kept, rec = admit_light_rig(
        lights,
        exemplar_id="rig",
        family="apartment_v1",
        dropped=dropped,
        source=TemplateSource(
            url="https://github.com/aws-robotics/aws-robomaker-small-house-world",
            commit="dd44be6",
            archive_sha256="c" * 64,
            retrieved_at="2026-10-22",
            item="worlds/w",
        ),
        licence=TemplateLicence(spdx="MIT-0", tier="tier1", text_sha256="d" * 64),
        extractor=SDF_EXTRACTOR,
        catalogue=APT_CAT,
        constants=[Constant("apartment_v1", "threshold", "T", 3.0, "test")],
    )
    assert [lt["id"] for lt in kept] == ["lamp_a"] and rec.kind == "light_rig"
    assert (
        rec.dropped == {"light_constant": 1}
        and rec.mapped_coverage == 0.5
        and rec.carrier_spot is None
    )
    assert "ceiling" not in json.dumps(kept) and "tv" not in json.dumps(kept)


def test_the_committed_indoor_pool_records_its_approved_sources() -> None:
    prov = json.loads((REPO / "exemplars" / "study3b" / "apartment_v1.provenance.json").read_text())
    procthor, house_ = prov["downloads"]
    assert procthor["bytes"] == 5094681 and procthor["sha256"].startswith("d8085405")
    assert house_["bytes"]["small_house.world"] == 29365 and house_["licence"]["spdx"] == "MIT-0"
    assert prov["approval"]["words"] == "Approve (a) and (b) (Recommended)"
    pool = json.loads((REPO / "exemplars" / "study3b" / "apartment_v1.json").read_text())
    assert {s["archive_sha256"] for s in pool["sources"]} == {procthor["sha256"]}
    assert all(r["source"]["archive_sha256"] == procthor["sha256"] for r in pool["records"])
    assert list(pool["light_rigs"]) == ["ex-apt-rig-small-house"]
