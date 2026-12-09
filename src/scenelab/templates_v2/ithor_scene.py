"""iTHOR's FloorPlan1 as a comparison layout for Study 3b's active canary (05 §8.4; DEC-55, 26 Oct 2026).

The operator approved one file: ``unity/Assets/Scenes/FloorPlan1_physics.unity`` of ``allenai/ai2thor`` (Apache-2.0) at
commit 24f79883, stored outside git under ``/data/scenelab-assets/templates/ithor-floorplan1/``.  It is a Unity scene in
Unity's YAML text form, and this module only ever reads it as text: no Unity editor, no import, no mesh or prefab.

:func:`read_scene` splits the file into its YAML documents and reads:

* **the root objects:** the children of the scene's ``Objects`` root, each a GameObject's Transform or a prefab
  instance's (whose name and local pose are its ``m_Modifications``), with its name, AI2-THOR type (the name before
  the first ``_``) and local position and yaw.  ``Objects`` stands at the origin unrotated, so local is world;
* **the lights:** the children of the ``Lighting`` root;
* **the floor:** the ``Ceiling`` box collider's x and z extent under ``Structure``, the room's footprint.

:func:`comparison_layout` maps the root objects to ``apartment_v1``'s catalogue by type, with the ProcTHOR extractor's
own table (:data:`templates_v2.extractor.PROCTHOR_TO_APARTMENT`), and drops what that extractor drops: unmapped types and
objects whose pivot stands higher than their catalogue box (``off_floor``), each counted.  The layout is the asset
multiset and the room area that ``pool.layout_distance`` compares, so a reproduced FloorPlan1 is scored by the same
formula as the near-duplicate rate (:func:`distance`).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import yaml

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.templates_v2.extractor import PROCTHOR_TO_APARTMENT
from scenelab.templates_v2.pool import areas_and_assets, multiset_area_distance

SOURCE: Final[dict[str, Any]] = {
    "repository": "https://github.com/allenai/ai2thor",
    "path": "unity/Assets/Scenes/FloorPlan1_physics.unity",
    "commit": "24f79883b4889e3f0e6f4ae301808b9025872dfc",
    "licence": "Apache-2.0",
    "bytes": 2137586,
    "git_blob": "206d6815003c06efa80effd61ea74510e8dd4021",
    "sha256": "38aef6a53988acb9577e67a6e3886fe969ebd6b92afdb1bb2a5b061ff4391649",
    "approval": "DEC-55 (26 Oct 2026): this one file, read as YAML text only",
}
_DOC: Final = re.compile(r"^--- !u!(\d+) &(-?\d+)( stripped)?\n(.*?)(?=^--- !u!|\Z)", re.S | re.M)
GAME_OBJECT: Final = 1
TRANSFORM: Final = 4
BOX_COLLIDER: Final = 65
PREFAB_INSTANCE: Final = 1001


@dataclass(frozen=True)
class SceneObject:
    name: str
    type: str
    x: float
    y: float
    z: float
    yaw_deg: float


@dataclass(frozen=True)
class SceneReading:
    objects: list[SceneObject]
    lights: list[SceneObject]
    floor_x_m: float
    floor_z_m: float


def _docs(text: str) -> dict[str, tuple[int, bool, dict[str, Any]]]:
    out: dict[str, tuple[int, bool, dict[str, Any]]] = {}
    for m in _DOC.finditer(text):
        body = yaml.safe_load(m.group(4)) or {}
        out[m.group(2)] = (int(m.group(1)), bool(m.group(3)), body)
    return out


def _yaw(rotation: Mapping[str, Any] | None) -> float:
    """The yaw (degrees, about y) of a unit quaternion; 0 without one."""
    if not rotation:
        return 0.0
    x, y, z, w = (float(rotation.get(k, 0.0)) for k in ("x", "y", "z", "w"))
    siny = 2 * (w * y + x * z)
    cosy = 1 - 2 * (y * y + x * x)
    return round(math.degrees(math.atan2(siny, cosy)), 3)


def _type(name: str) -> str:
    return name.split("_", 1)[0].split(" ", 1)[0]


def read_scene(text: str) -> SceneReading:
    """The root objects, lights and floor of a Unity scene's YAML text (see the module docstring)."""
    docs = _docs(text)
    body = {fid: d for fid, (_, _, d) in docs.items()}
    transforms = {
        fid: d["Transform"]
        for fid, (c, _, d) in docs.items()
        if c == TRANSFORM and "Transform" in d
    }
    game_objects = {
        fid: d["GameObject"]
        for fid, (c, _, d) in docs.items()
        if c == GAME_OBJECT and "GameObject" in d
    }

    def name_of(tf: str) -> str | None:
        go = transforms[tf].get("m_GameObject") or {}
        return game_objects.get(str(go.get("fileID")), {}).get("m_Name")

    def stripped_pose(fid: str) -> SceneObject | None:
        """A prefab instance's root Transform: its name and local pose from the instance's modifications."""
        cls, stripped, d = docs[fid]
        inst = (d.get("Transform") or {}).get("m_PrefabInstance") or {}
        prefab = body.get(str(inst.get("fileID")), {}).get("PrefabInstance") or {}
        mods = (prefab.get("m_Modification") or {}).get("m_Modifications") or []
        vals = {m.get("propertyPath"): m.get("value") for m in mods}
        if not stripped or cls != TRANSFORM or "m_Name" not in vals:
            return None
        num = {
            k: float(v) for k, v in vals.items() if k and k.startswith("m_Local") and v is not None
        }
        rot = {
            k[-1]: num.get(f"m_LocalRotation.{k[-1]}", 1.0 if k[-1] == "w" else 0.0)
            for k in ("x", "y", "z", "w")
        }
        name = str(vals["m_Name"])
        return SceneObject(
            name,
            _type(name),
            num.get("m_LocalPosition.x", 0.0),
            num.get("m_LocalPosition.y", 0.0),
            num.get("m_LocalPosition.z", 0.0),
            _yaw(rot),
        )

    def children(root_name: str) -> list[SceneObject]:
        roots = [
            fid
            for fid, t in transforms.items()
            if (t.get("m_Father") or {}).get("fileID") == 0 and name_of(fid) == root_name
        ]
        out: list[SceneObject] = []
        for root in roots:
            for child in transforms[root].get("m_Children") or []:
                fid = str(child.get("fileID"))
                if fid in transforms and name_of(fid):
                    t = transforms[fid]
                    pos = t.get("m_LocalPosition") or {}
                    nm = str(name_of(fid))
                    out.append(
                        SceneObject(
                            nm,
                            _type(nm),
                            float(pos.get("x", 0.0)),
                            float(pos.get("y", 0.0)),
                            float(pos.get("z", 0.0)),
                            _yaw(t.get("m_LocalRotation")),
                        )
                    )
                elif fid in docs and (obj := stripped_pose(fid)) is not None:
                    out.append(obj)
        return sorted(out, key=lambda o: o.name)

    ceiling = [
        body[str(c["component"]["fileID"])]["BoxCollider"]["m_Size"]
        for go in game_objects.values()
        if go.get("m_Name") == "Ceiling"
        for c in go.get("m_Component") or []
        if docs.get(str(c["component"]["fileID"]), (0,))[0] == BOX_COLLIDER
    ]
    if len(ceiling) != 1:
        raise ValueError(f"expected one Ceiling box collider, found {len(ceiling)}")
    return SceneReading(
        objects=children("Objects"),
        lights=children("Lighting"),
        floor_x_m=round(float(ceiling[0]["x"]), 4),
        floor_z_m=round(float(ceiling[0]["z"]), 4),
    )


def comparison_layout(reading: SceneReading, catalogue: Catalogue) -> dict[str, Any]:
    """The layout a reproduction is scored against: the floor area, the mapped asset multiset, and what was dropped."""
    assets: list[str] = []
    kept: list[dict[str, Any]] = []
    dropped: Counter[str] = Counter()
    for obj in reading.objects:
        asset = PROCTHOR_TO_APARTMENT.get(obj.type)
        if asset is None:
            dropped["unmapped_type"] += 1
            continue
        if obj.y > catalogue.assets[asset].size_m.y:
            dropped["off_floor"] += 1
            continue
        assets.append(asset)
        kept.append(
            {
                "name": obj.name,
                "type": obj.type,
                "asset_id": asset,
                "x": obj.x,
                "z": obj.z,
                "yaw_deg": obj.yaw_deg,
            }
        )
    return {
        "schema": "scenelab.canary_reference/v1",
        "scene": "FloorPlan1",
        "source": SOURCE,
        "room_areas_m2": [round(reading.floor_x_m * reading.floor_z_m, 4)],
        "floor_m": {"x": reading.floor_x_m, "z": reading.floor_z_m},
        "assets": sorted(assets),
        "objects": kept,
        "root_objects": [vars(o) for o in reading.objects],
        "lights": [vars(o) for o in reading.lights],
        "dropped": dict(sorted(dropped.items())),
    }


def distance(spec: SceneSpec, layout: Mapping[str, Any]) -> float:
    """``pool.layout_distance``'s formula between a spec and the comparison layout."""
    areas, assets = areas_and_assets(spec)
    return multiset_area_distance(
        areas, assets, list(layout["room_areas_m2"]), list(layout["assets"])
    )
