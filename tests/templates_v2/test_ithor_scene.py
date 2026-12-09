"""iTHOR's FloorPlan1 as the canary's comparison layout (``templates_v2.ithor_scene``; DEC-55): a Unity scene's YAML text
read for its root objects (GameObjects and prefab instances), lights and floor, mapped to the catalogue by the ProcTHOR
extractor's table, scored with the pool's own formula; the committed layout's provenance is the approved file."""

from __future__ import annotations

import json

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.paths import repo_root
from scenelab.templates_v2 import ithor_scene as it
from scenelab.templates_v2.pool import multiset_area_distance

REPO = repo_root()
SCENE = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!1 &10
GameObject:
  m_Name: Objects
  m_Component:
  - component: {fileID: 11}
--- !u!4 &11
Transform:
  m_GameObject: {fileID: 10}
  m_LocalPosition: {x: 0, y: 0, z: 0}
  m_Father: {fileID: 0}
  m_Children:
  - {fileID: 21}
  - {fileID: 31}
  - {fileID: 41}
--- !u!1 &20
GameObject:
  m_Name: Fridge_abc
  m_Component:
  - component: {fileID: 21}
--- !u!4 &21
Transform:
  m_GameObject: {fileID: 20}
  m_LocalPosition: {x: -2, y: 0, z: 1}
  m_LocalRotation: {x: 0, y: 0.7071068, z: 0, w: 0.7071068}
  m_Father: {fileID: 11}
--- !u!1001 &30
PrefabInstance:
  m_Modification:
    m_Modifications:
    - target: {fileID: 1}
      propertyPath: m_Name
      value: Stool_def
    - target: {fileID: 1}
      propertyPath: m_LocalPosition.x
      value: 0.5
    - target: {fileID: 1}
      propertyPath: m_LocalPosition.z
      value: -0.5
--- !u!4 &31 stripped
Transform:
  m_PrefabInstance: {fileID: 30}
--- !u!1 &40
GameObject:
  m_Name: Apple_xyz
  m_Component:
  - component: {fileID: 41}
--- !u!4 &41
Transform:
  m_GameObject: {fileID: 40}
  m_LocalPosition: {x: 0, y: 0.9, z: 0}
  m_Father: {fileID: 11}
--- !u!1 &50
GameObject:
  m_Name: Ceiling
  m_Component:
  - component: {fileID: 51}
--- !u!65 &51
BoxCollider:
  m_GameObject: {fileID: 50}
  m_Size: {x: 4, y: 0.1, z: 5}
"""


def test_the_root_objects_lights_and_floor_are_read_from_the_yaml_text() -> None:
    reading = it.read_scene(SCENE)
    assert [(o.name, o.type) for o in reading.objects] == [
        ("Apple_xyz", "Apple"),
        ("Fridge_abc", "Fridge"),
        ("Stool_def", "Stool"),  # a prefab instance: name and pose from its modifications
    ]
    fridge = next(o for o in reading.objects if o.type == "Fridge")
    assert (fridge.x, fridge.z) == (-2.0, 1.0) and round(fridge.yaw_deg) == 90
    assert (reading.floor_x_m, reading.floor_z_m) == (4.0, 5.0) and reading.lights == []


def test_the_layout_maps_by_the_extractors_table_and_drops_what_it_drops() -> None:
    catalogue = Catalogue.model_validate_json(
        (REPO / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    layout = it.comparison_layout(it.read_scene(SCENE), catalogue)
    assert layout["assets"] == ["chair", "kitchen_fridge_large"] and layout["room_areas_m2"] == [
        20.0
    ]
    assert layout["dropped"] == {"unmapped_type": 1}  # the apple
    assert (
        multiset_area_distance([20.0], ["chair", "kitchen_fridge_large"], [20.0], layout["assets"])
        == 0.0
    )


def test_the_committed_layout_is_the_approved_files() -> None:
    layout = json.loads(
        (REPO / "docs" / "stage3" / "study3" / "canary_reference_floorplan1.json").read_text()
    )
    assert layout["source"] == it.SOURCE and layout["scene"] == "FloorPlan1"
    assert (
        layout["source"]["sha256"]
        == "38aef6a53988acb9577e67a6e3886fe969ebd6b92afdb1bb2a5b061ff4391649"
    )
    assert len(layout["root_objects"]) == 72 and layout["room_areas_m2"] == [26.082]
