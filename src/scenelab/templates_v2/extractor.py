"""The owned ``TemplateExtractor``: sources in, typed SceneSpec v2 fragments out (03 §12; S3-B37).

Three extractors, each pure Python over bytes the operator downloaded and hashed (nothing is executed and
no source mesh is imported; 05 §7):

- :func:`procthor_fragment`: one ProcTHOR-10K house (Apache-2.0, JSONL; ProcTHOR 2022) becomes an
  ``apartment_v1`` layout.  ProcTHOR stores Unity coordinates (y up, metres), so a room's
  ``floorPolygon`` is translated to the origin and rounded to the 0.1 m shell grid (ProcTHOR's cells are
  2.136 m, so a vertex moves by at most 0.05 m); doors and windows become openings on the room edge
  their (rounded) wall lies on; top-level objects map to admitted catalogue ids
  by type (:data:`PROCTHOR_TO_APARTMENT`, category and the catalogue's typical size: ProcTHOR's houses
  carry no object sizes); point lights become the fragment's light rig.  Child objects (things placed on
  receptacles), unmapped types, objects whose centre stands higher than their catalogue box (wall-mounted
  or on another object: ``off_floor``), directional lights (the sun is the GoalSpec's), any object whose
  catalogue box leaves its room even after a nudge of at most 0.3 m per axis (``nudged`` counts the
  moved ones) and any that fails the shared pre-check are dropped and counted;
  ``mapped_coverage`` is the share of the house's objects kept.
- :func:`owned_yard_fragment`: an owned, seeded TileGrid layout on ``street_yard_v1`` (05 §4.3: no
  licensed pool of outdoor layouts exists): a road pattern, pavements and grass on the catalogue's tiles,
  buildings, vegetation, parked vehicles and street props from the admitted catalogue, and Row motifs of
  street lights or bollards.  No curb or ramp: those are the GoalSpec's hazards, never an exemplar's.
- :func:`sdf_light_rig`: the AWS RoboMaker Small House world (SDF, MIT-0) has no room polygons, so it
  yields a light rig only (point and spot lights converted from SDF's z-up right-handed frame to Unity's).

Every layout fragment is checked by embedding it in its family's reference scene (the *carrier*: the
reference's template hashes, sun and robot, the robot moved to a free spot) and running the shared
validator on it, pre-check included (:func:`validate_root`).  Ids are renamed with letters only, so no
source name and no digit reaches a planner; the leakage audit is ``templates_v2.audit``.
"""

from __future__ import annotations

import math
import random
import re
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError
from scenelab.contracts.v2.geometry import (
    Obb2,
    point_in_polygon,
    point_segment_distance,
    polygon_area,
    segment_obb_distance,
)
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.precheck import precheck_errors, wall_pieces
from scenelab.contracts.v2.scene import RoomShellSpec, SceneSpec, YardShellSpec
from scenelab.contracts.v2.study3 import ExemplarFragment, ExtractorRef, RoomType
from scenelab.contracts.v2.validate import parse_spec, validate_root

PROCTHOR_EXTRACTOR: Final = ExtractorRef(name="scenelab.procthor_house", version="1.0")
YARD_EXTRACTOR: Final = ExtractorRef(name="scenelab.owned_yard", version="1.0")
SDF_EXTRACTOR: Final = ExtractorRef(name="scenelab.sdf_light_rig", version="1.0")

ROOMS_MIN: Final = 2  # apartment_v1 is a two- or three-room flat (05 §4.2)
ROOMS_MAX: Final = 3
MIN_OBJECTS: Final = 3  # a layout with fewer kept objects says little (design judgment)
GRID: Final = 0.1
# ProcTHOR lays houses out on cells of 2.136 m, so its vertices are off SceneSpec v2's 0.1 m shell grid;
# each is rounded to the grid (at most 0.05 m), the same coordinate always to the same value, so rooms
# that share a wall still share it.
GRID_TOL: Final = 0.05 + 1e-9
OFF_SHELL: Final = (-50.0, -50.0)  # the carrier robot's parking spot while objects settle
ROBOT_STEP_M: Final = 0.25
# The carrier's robot keeps this far from walls and boxes: above the Jackal's NavMesh radius, 0.455 m
# (DEC-46), so its spawn lies on the baked NavMesh (design judgment).
CARRIER_CLEARANCE_M: Final = 0.6
# ProcTHOR's point-light intensities are tuned to AI2-THOR's built-in pipeline; one factor maps them to
# the range of the family's reference lights (URP), a design judgment the smoke builds check by eye.
PROCTHOR_INTENSITY_SCALE: Final = 5.0
PROCTHOR_ROOM_TYPES: Final[dict[str, RoomType]] = {
    "LivingRoom": "living",
    "Kitchen": "kitchen",
    "Bedroom": "bedroom",
    "Bathroom": "bathroom",
}
# ProcTHOR object type -> admitted apartment_v1 id, by category (design judgment; fixed in Prereg-2).
# Types absent here (toilets, baths, paintings, small objects ...) are dropped and counted.
PROCTHOR_TO_APARTMENT: Final[dict[str, str]] = {
    "Sofa": "lounge_sofa",
    "ArmChair": "armchair_01",
    "Chair": "chair",
    "Stool": "chair",
    "Ottoman": "lounge_chair",
    "DiningTable": "table",
    "CoffeeTable": "table_coffee",
    "SideTable": "side_table",
    "Desk": "desk",
    "Bed": "bed_double",
    "Dresser": "kitchen_cabinet_drawer",
    "TVStand": "cabinet_television",
    "FloorLamp": "lamp_round_floor",
    "HousePlant": "potted_plant",
    "Fridge": "kitchen_fridge_large",
    "CounterTop": "kitchen_cabinet",
    "Sink": "kitchen_sink",
    "GarbageCan": "trashcan",
    "ShelvingUnit": "bookcase_open",
    "Shelf": "bookcase_open_low",
    "Bookcase": "wooden_bookshelf_worn",
    "Safe": "cardboard_box_closed",
    "Box": "cardboard_box_closed",
}
_LETTERS: Final = "abcdefghijklmnopqrstuvwxyz"


def letters(i: int) -> str:
    """0 -> ``a``, 25 -> ``z``, 26 -> ``ba`` ...: ids with no digit."""
    out = _LETTERS[i % 26]
    i //= 26
    while i:
        out = _LETTERS[i % 26] + out
        i //= 26
    return out


def _r(value: float, step: float = 0.01) -> float:
    return round(round(value / step) * step, 6)


def _snap(value: float) -> float | None:
    snapped = round(value / GRID) * GRID
    return round(snapped, 6) if abs(snapped - value) <= GRID_TOL else None


@dataclass
class Extraction:
    """One source item's outcome: a fragment with its carrier, or the reason it was refused."""

    fragment: ExemplarFragment | None
    reason: str | None
    mapped_coverage: float = 0.0
    dropped: dict[str, int] = field(default_factory=dict)
    carrier: SceneSpec | None = None
    spot: tuple[float, float] | None = None


def _object_doc(
    asset_id: str, zone: str, x: float, z: float, yaw: float, room: str | None, catalogue: Catalogue
) -> dict[str, Any]:
    a = catalogue.assets[asset_id]
    return {
        "asset_id": asset_id,
        "zone_id": zone,
        "transform": {
            "position": {"x": _r(x), "y": 0.0, "z": _r(z)},
            "yaw_deg": _r(yaw % 360.0, 1.0),
            "uniform_scale": 1.0,
        },
        "support": {"kind": "floor", "ref_id": room},
        "physics": a.default_physics.model_dump(mode="json"),
        "render": a.default_render.model_dump(mode="json"),
        "nav": a.default_nav.model_dump(mode="json"),
        "motion": {"kind": "none", "keyframes": []},
    }


def _box(asset_id: str, x: float, z: float, yaw: float, catalogue: Catalogue) -> Obb2:
    size = catalogue.assets[asset_id].size_m
    return Obb2(x, z, size.x / 2, size.z / 2, yaw)


# --- the carrier ---------------------------------------------------------------------------------- #
def carrier_doc(
    fragment: Mapping[str, Any], reference: SceneSpec, robot_xz: tuple[float, float]
) -> dict[str, Any]:
    """The family's reference scene with the fragment's shell, zones, objects and lights, no motifs
    but the fragment's, and the reference robot parked at ``robot_xz`` (spawn = goal)."""
    doc = reference.model_dump(mode="json")
    doc["scene_id"] = "exemplar_carrier"
    doc["shell"] = fragment["shell"]
    doc["zones"] = fragment.get("zones", {})
    doc["objects"] = fragment.get("objects", {})
    doc["motifs"] = fragment.get("motifs", {})
    doc["lighting"]["lights"] = fragment.get("lights", {})
    doc["provenance"] = {"exemplar_ids": [], "asset_ids": []}
    rid = sorted(doc["robots"])[0]
    robot = doc["robots"][rid]
    doc["robots"] = {rid: robot}
    x, z = robot_xz
    robot["spawn"]["position"] = {"x": _r(x), "y": 0.0, "z": _r(z)}
    robot["goal"] = {"x": _r(x), "y": 0.0, "z": _r(z)}
    robot["waypoints"] = []
    return doc


def _object_errors(doc: Mapping[str, Any], catalogue: Catalogue) -> set[str]:
    spec = parse_spec(doc)
    out = set()
    for err in precheck_errors(spec, catalogue):
        m = re.match(r"^/objects/([^/]+)", err.pointer)
        if m:
            out.add(m.group(1))
    return out


def settle(fragment: dict[str, Any], reference: SceneSpec, catalogue: Catalogue) -> int:
    """Drop objects the shared pre-check refuses (overlap, out of bounds, support) until none is
    left; return how many were dropped.  The robot is parked off the shell meanwhile."""
    dropped = 0
    for _ in range(len(fragment.get("objects", {})) + 1):
        bad = _object_errors(carrier_doc(fragment, reference, OFF_SHELL), catalogue)
        if not bad:
            break
        for oid in sorted(bad):
            fragment["objects"].pop(oid, None)
            dropped += 1
    return dropped


def robot_spot(
    fragment: Mapping[str, Any],
    reference: SceneSpec,
    catalogue: Catalogue,
    areas: Sequence[Sequence[tuple[float, float]]],
) -> tuple[float, float] | None:
    """The first point, scanning each area (largest first) on a 0.25 m grid from its centre outwards,
    at least :data:`CARRIER_CLEARANCE_M` from every wall, yard edge, object and motif member, where the
    carrier passes the pre-check with the robot parked there.  The pre-check alone does not test the
    robot against walls, and Unity's named tests need the spawn on the robot's NavMesh (the first
    apartment smoke builds put it 0.08 m from a wall corner)."""
    obstacles = _carrier_obstacles(fragment, reference, catalogue)
    for poly in sorted(areas, key=lambda p: -abs(polygon_area(p))):
        xs, zs = [p[0] for p in poly], [p[1] for p in poly]
        cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
        pts = []
        nx = int((max(xs) - min(xs)) / ROBOT_STEP_M) + 1
        nz = int((max(zs) - min(zs)) / ROBOT_STEP_M) + 1
        for i in range(nx):
            for j in range(nz):
                p = (min(xs) + (i + 0.5) * ROBOT_STEP_M, min(zs) + (j + 0.5) * ROBOT_STEP_M)
                if point_in_polygon(p, poly):
                    pts.append(p)
        pts.sort(key=lambda p: ((p[0] - cx) ** 2 + (p[1] - cz) ** 2, p))
        for p in pts[:400]:
            if _clearance(p, obstacles) < CARRIER_CLEARANCE_M:
                continue
            spec = parse_spec(carrier_doc(fragment, reference, p))
            if not precheck_errors(spec, catalogue):
                return p
    return None


def _carrier_obstacles(
    fragment: Mapping[str, Any], reference: SceneSpec, catalogue: Catalogue
) -> tuple[list[tuple[tuple[float, float], tuple[float, float]]], list[Obb2]]:
    """The walls (room edges with doorways cut, or the yard's extent) and the boxes of the objects and
    motif members, from the carrier with the robot parked off the shell."""
    spec = parse_spec(carrier_doc(fragment, reference, OFF_SHELL))
    shell = spec.shell
    walls: list[tuple[tuple[float, float], tuple[float, float]]] = []
    if isinstance(shell, RoomShellSpec):
        walls = list(wall_pieces(shell))
    elif isinstance(shell, YardShellSpec):
        x, z = shell.extent_m.x_m, shell.extent_m.z_m
        corners = [(0.0, 0.0), (x, 0.0), (x, z), (0.0, z)]
        walls = [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    boxes = []
    for obj in spec.objects.values():
        size = catalogue.assets[obj.asset_id].size_m
        s, p = obj.transform.uniform_scale, obj.transform.position
        boxes.append(Obb2(p.x, p.z, size.x * s / 2, size.z * s / 2, obj.transform.yaw_deg))
    for m in expand_all(spec, catalogue):
        size = catalogue.assets[m.asset_id].size_m
        boxes.append(Obb2(m.x, m.z, size.x / 2, size.z / 2, m.yaw_deg))
    return walls, boxes


def _clearance(
    p: tuple[float, float],
    obstacles: tuple[list[tuple[tuple[float, float], tuple[float, float]]], list[Obb2]],
) -> float:
    walls, boxes = obstacles
    gaps = [point_segment_distance(p, a, b) for a, b in walls]
    gaps += [segment_obb_distance(p, p, box) for box in boxes]
    return min(gaps, default=math.inf)


def validate_carrier(
    fragment: Mapping[str, Any],
    reference: SceneSpec,
    catalogue: Catalogue,
    spot: tuple[float, float],
) -> tuple[SceneSpec | None, str | None]:
    """The carrier with the robot at ``spot`` through the shared validator, pre-check included."""
    try:
        valid = validate_root(carrier_doc(fragment, reference, spot), catalogue=catalogue)
    except PatchRejectedError as exc:
        return None, f"validator_{str(exc.code).lower()}"
    return valid.spec, None


def check_fragment(
    fragment: dict[str, Any],
    reference: SceneSpec,
    catalogue: Catalogue,
    areas: Sequence[Sequence[tuple[float, float]]],
) -> tuple[SceneSpec | None, str | None, tuple[float, float] | None]:
    """The carrier through the shared validator: its spec or the refusal's reason, and the spot."""
    spot = robot_spot(fragment, reference, catalogue, areas)
    if spot is None:
        return None, "no_robot_spot", None
    spec, reason = validate_carrier(fragment, reference, catalogue, spot)
    return spec, reason, spot


def _finish(
    exemplar_id: str,
    family: str,
    doc: dict[str, Any],
    reference: SceneSpec,
    catalogue: Catalogue,
    areas: Sequence[Sequence[tuple[float, float]]],
    total: int,
    dropped: Counter[str],
) -> Extraction:
    dropped["precheck"] += settle(doc, reference, catalogue)
    kept = len(doc.get("objects", {}))
    coverage = round(kept / total, 4) if total else 0.0
    if kept < MIN_OBJECTS:
        return Extraction(None, "too_few_objects", coverage, dict(dropped))
    carrier, reason, spot = check_fragment(doc, reference, catalogue, areas)
    if carrier is None:
        return Extraction(None, reason, coverage, dict(dropped))
    fragment = ExemplarFragment.model_validate(
        {"exemplar_id": exemplar_id, "family": family, **doc}
    )
    return Extraction(fragment, None, coverage, dict(dropped), carrier, spot)


# --- ProcTHOR-10K houses -------------------------------------------------------------------------- #
def object_type(obj: Mapping[str, Any]) -> str:
    """ProcTHOR's object type: ``objectType`` when present, else the id's or asset id's prefix
    (``Sofa|2|1``, ``Sofa_204_1``)."""
    if isinstance(obj.get("objectType"), str):
        return str(obj["objectType"])
    for key in ("id", "assetId"):
        value = obj.get(key)
        if isinstance(value, str) and value:
            return re.split(r"[|_]", value, maxsplit=1)[0]
    return ""


def _count_objects(objs: Iterable[Mapping[str, Any]]) -> int:
    return sum(1 + _count_objects(o.get("children") or []) for o in objs)


def _wall_segment(
    wall: Mapping[str, Any],
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    pts: list[tuple[float, float]] = []
    for p in wall.get("polygon") or []:
        q = (float(p["x"]), float(p["z"]))
        if q not in pts:
            pts.append(q)
    return (pts[0], pts[1]) if len(pts) >= 2 else None


def _room_containing(
    rooms: Mapping[str, Sequence[tuple[float, float]]], pt: tuple[float, float]
) -> str | None:
    for rid, poly in rooms.items():
        if point_in_polygon(pt, poly):
            return rid
    return None


NUDGE_STEP_M: Final = 0.05
NUDGE_MAX_M: Final = 0.3
_NUDGES: Final = sorted(
    (
        (i * NUDGE_STEP_M, j * NUDGE_STEP_M)
        for i in range(-6, 7)
        for j in range(-6, 7)
        if (i, j) != (0, 0)
    ),
    key=lambda d: (d[0] ** 2 + d[1] ** 2, d),
)


def _nudge(box: Obb2, room: Sequence[tuple[float, float]]) -> tuple[float, float] | None:
    """The nearest centre, at most 0.3 m away along each axis, at which the catalogue box lies inside
    its room: catalogue boxes are often larger than the source's, and a sofa set against a wall would
    otherwise cross it (design judgment; counted as ``nudged``)."""
    for dx, dz in _NUDGES:
        moved = Obb2(box.cx + dx, box.cz + dz, box.hx, box.hz, box.yaw_deg)
        if all(point_in_polygon(c, room) for c in moved.corners()):
            return moved.cx, moved.cz
    return None


def procthor_fragment(
    house: Mapping[str, Any], *, exemplar_id: str, catalogue: Catalogue, reference: SceneSpec
) -> Extraction:
    rooms_src = list(house.get("rooms") or [])
    total = _count_objects(house.get("objects") or [])
    dropped: Counter[str] = Counter()
    if not ROOMS_MIN <= len(rooms_src) <= ROOMS_MAX:
        return Extraction(None, "room_count")
    raw = {
        str(r["id"]): [(float(p["x"]), float(p["z"])) for p in r["floorPolygon"]] for r in rooms_src
    }
    ox = min(x for poly in raw.values() for x, _ in poly)
    oz = min(z for poly in raw.values() for _, z in poly)
    room_id = {src: f"room_{letters(i)}" for i, src in enumerate(raw)}
    polys: dict[str, list[tuple[float, float]]] = {}
    for src, poly in raw.items():
        snapped: list[tuple[float, float]] = []
        for x, z in poly:
            sx, sz = _snap(x - ox), _snap(z - oz)
            if sx is None or sz is None:
                return Extraction(None, "off_grid")
            if not snapped or snapped[-1] != (sx, sz):
                snapped.append((sx, sz))
        if len(snapped) > 1 and snapped[0] == snapped[-1]:
            snapped.pop()
        polys[room_id[src]] = snapped
    types: list[RoomType] = []
    for r in rooms_src:
        t = PROCTHOR_ROOM_TYPES.get(str(r.get("roomType")))
        if t is None:
            return Extraction(None, "room_type")
        types.append(t)
    walls = {str(w["id"]): w for w in house.get("walls") or []}
    heights: dict[str, float] = {}
    for w in walls.values():
        rid = room_id.get(str(w.get("roomId")))
        if rid is not None:
            top = max(float(p["y"]) for p in w["polygon"])
            heights[rid] = max(heights.get(rid, 0.0), top)
    rooms: dict[str, dict[str, Any]] = {
        rid: {
            "polygon": [{"x": x, "z": z} for x, z in poly],
            "height_m": min(4.0, max(2.2, _r(heights.get(rid, 2.5), GRID))),
        }
        for rid, poly in polys.items()
    }
    openings: dict[str, Any] = {}
    for kind, prefix in (("doors", "door"), ("windows", "win")):
        n = 0
        for d in house.get(kind) or []:
            placed = _opening(d, walls, room_id, polys, ox, oz, rooms)
            if placed is None:
                dropped[f"{prefix}_unplaced"] += 1
                continue
            openings[f"{prefix}_{letters(n)}"] = placed
            n += 1
    objects: dict[str, Any] = {}
    shifted = {rid: list(poly) for rid, poly in polys.items()}
    for obj in house.get("objects") or []:
        dropped["child"] += _count_objects(obj.get("children") or [])
        asset = PROCTHOR_TO_APARTMENT.get(object_type(obj))
        if asset is None or asset not in catalogue.assets:
            dropped["unmapped"] += 1
            continue
        pos, rot = obj.get("position") or {}, obj.get("rotation") or {}
        if float(pos.get("y", 0.0)) > catalogue.assets[asset].size_m.y:
            dropped["off_floor"] += 1
            continue
        x, z = float(pos.get("x", 0.0)) - ox, float(pos.get("z", 0.0)) - oz
        yaw = float(rot.get("y", 0.0))
        rid = _room_containing(shifted, (x, z))
        box = _box(asset, x, z, yaw, catalogue)
        if rid is None:
            dropped["outside_room"] += 1
            continue
        if not all(point_in_polygon(c, shifted[rid]) for c in box.corners()):
            moved = _nudge(box, shifted[rid])
            if moved is None:
                dropped["outside_room"] += 1
                continue
            x, z = moved
            dropped["nudged"] += 1
        oid = f"obj_{letters(len(objects))}"
        objects[oid] = _object_doc(asset, f"zone_{rid[5:]}", x, z, yaw, rid, catalogue)
    lights: dict[str, Any] = {}
    for light in (house.get("proceduralParameters") or {}).get("lights") or []:
        if str(light.get("type", "")).lower() != "point":
            dropped["sun" if str(light.get("type", "")).lower() == "directional" else "light"] += 1
            continue
        if len(lights) >= 8:
            dropped["light"] += 1
            continue
        p = light.get("position") or {}
        x, z = float(p.get("x", 0.0)) - ox, float(p.get("z", 0.0)) - oz
        rid = _room_containing(shifted, (x, z))
        if rid is None:
            dropped["light"] += 1
            continue
        y = min(float(p.get("y", 2.0)), float(rooms[rid]["height_m"]) - 0.05)
        shadow = str((light.get("shadow") or {}).get("type", "None")).lower()
        lights[f"lamp_{letters(len(lights))}"] = {
            "type": "point",
            "pose": {
                "position": {"x": _r(x), "y": _r(y), "z": _r(z)},
                "yaw_deg": 0.0,
                "pitch_deg": 0.0,
                "roll_deg": 0.0,
            },
            "attach_to": "world",
            "range_m": min(50.0, max(0.1, _r(float(light.get("range", 5.0)), 0.1))),
            "intensity": min(
                5000.0,
                max(0.0, _r(float(light.get("intensity", 1.0)) * PROCTHOR_INTENSITY_SCALE)),
            ),
            "spot_angle_deg": None,
            "shadows": shadow if shadow in ("hard", "soft") else "none",
        }
    zones = {}
    for rid, poly in polys.items():
        xs, zs = [p[0] for p in poly], [p[1] for p in poly]
        zones[f"zone_{rid[5:]}"] = {
            "aabb_xz": {"min_x": min(xs), "min_z": min(zs), "max_x": max(xs), "max_z": max(zs)},
            "owner_role": f"zone_owner_{rid[5:]}",
        }
    doc = {
        "kind": "layout",
        "room_types": types,
        "floor_area_m2": _r(sum(abs(polygon_area(p)) for p in polys.values())),
        "shell": {"kind": "room", "rooms": rooms, "openings": openings, "features": {}},
        "zones": zones,
        "objects": objects,
        "lights": lights,
    }
    return _finish(
        exemplar_id, "apartment_v1", doc, reference, catalogue, list(polys.values()), total, dropped
    )


def _opening(
    d: Mapping[str, Any],
    walls: Mapping[str, Any],
    room_id: Mapping[str, str],
    polys: Mapping[str, Sequence[tuple[float, float]]],
    ox: float,
    oz: float,
    rooms: Mapping[str, Any],
) -> dict[str, Any] | None:
    """A door or window on the edge of the room its wall bounds, or None when it does not fit."""
    wall = walls.get(str(d.get("wall0")))
    hole = d.get("holePolygon") or []
    if wall is None or len(hole) < 2:
        return None
    rid = room_id.get(str(wall.get("roomId")))
    seg = _wall_segment(wall)
    if rid is None or seg is None:
        return None
    (ax, az), (bx, bz) = seg
    snapped = [_snap(v) for v in (ax - ox, az - oz, bx - ox, bz - oz)]
    if any(v is None for v in snapped):
        return None
    ax, az, bx, bz = (float(v) for v in snapped)  # type: ignore[arg-type]
    length = math.hypot(bx - ax, bz - az)
    if length < 1e-6:
        return None
    ux, uz = (bx - ax) / length, (bz - az) / length
    h0, h1 = sorted((float(hole[0]["x"]), float(hole[1]["x"])))
    y0, y1 = sorted((float(hole[0]["y"]), float(hole[1]["y"])))
    mid = (h0 + h1) / 2
    cx, cz = ax + mid * ux, az + mid * uz
    width, height, sill = _r(h1 - h0), _r(y1 - y0), _r(max(0.0, y0))
    poly = polys[rid]
    for i in range(len(poly)):
        (px, pz), (qx, qz) = poly[i], poly[(i + 1) % len(poly)]
        elen = math.hypot(qx - px, qz - pz)
        ex, ez = (qx - px) / elen, (qz - pz) / elen
        if abs((cx - px) * ez - (cz - pz) * ex) > 0.02:
            continue
        offset = _r((cx - px) * ex + (cz - pz) * ez)
        if offset - width / 2 < -1e-6 or offset + width / 2 > elen + 1e-6:
            continue
        if not (0.3 <= width <= 4.0 and 0.3 <= height <= 3.0 and sill <= 2.0):
            return None
        if sill + height > rooms[rid]["height_m"]:
            return None
        return {
            "wall_ref": {"room_id": rid, "edge": i, "offset_m": offset},
            "width_m": width,
            "height_m": height,
            "sill_m": sill,
        }
    return None


# --- owned yard layouts --------------------------------------------------------------------------- #
YARD_COLS: Final = (3, 4, 5, 6)
YARD_ROWS: Final = (4, 5, 6, 7, 8)
YARD_PATTERNS: Final = ("road_z", "road_x", "corner", "plaza")
BUILDINGS: Final = (
    "building_a",
    "building_b",
    "building_c",
    "building_d",
    "building_e",
    "building_f",
)
GREENERY: Final = (
    "tree_default",
    "tree_oak",
    "tree_simple",
    "tree_small",
    "tree_cone",
    "tree_large",
    "bush",
    "bush_large",
    "rock_small",
    "rock_large",
    "stump",
)
VEHICLES: Final = ("sedan", "suv", "hatchback", "van", "taxi", "delivery_van")
STREET_PROPS: Final = (
    "dumpster",
    "planter_box",
    "planter_suburban",
    "sign_stop",
    "sign_warning",
    "traffic_cone",
    "construction_barrier",
    "crate",
    "fence_low",
    "fence_simple",
)


def _cell(i: int, j: int) -> str:
    return f"c{i:02d}_{j:02d}"


def owned_yard_fragment(
    seed: int, *, exemplar_id: str, catalogue: Catalogue, reference: SceneSpec
) -> Extraction:
    """One seeded owned layout (design judgment: the patterns, counts and spacing are ours)."""
    if catalogue.tile_size_m is None:
        raise ValueError("the yard catalogue has no tile size")
    t = catalogue.tile_size_m
    rng = random.Random(seed)
    cols, rows = rng.choice(YARD_COLS), rng.choice(YARD_ROWS)
    pattern = rng.choice(YARD_PATTERNS)
    road_c, road_r = rng.randrange(1, cols - 1), rng.randrange(1, rows - 1)
    kind: dict[tuple[int, int], str] = {}
    for i in range(cols):
        for j in range(rows):
            on_road = (pattern in ("road_z", "corner") and i == road_c) or (
                pattern in ("road_x", "corner") and j == road_r
            )
            near = (pattern in ("road_z", "corner") and abs(i - road_c) == 1) or (
                pattern in ("road_x", "corner") and abs(j - road_r) == 1
            )
            plaza = pattern == "plaza" and 0 < i < cols - 1 and 0 < j < rows - 1
            kind[(i, j)] = "road" if on_road else ("pavement" if near or plaza else "grass")
    grid = {
        _cell(i, j): {"tile_id": k, "rot_deg": 90 if (k == "road" and pattern == "road_x") else 0}
        for (i, j), k in sorted(kind.items())
    }
    ex, ez = cols * t, rows * t
    objects: dict[str, Any] = {}
    boxes: list[Obb2] = []
    dropped: Counter[str] = Counter()

    def cells(k: str) -> list[tuple[int, int]]:
        return sorted(c for c, v in kind.items() if v == k)

    def place(
        asset: str, where: list[tuple[int, int]], yaws: Sequence[float], margin: float
    ) -> bool:
        if asset not in catalogue.assets or not where:
            dropped["unplaced"] += 1
            return False
        for _ in range(60):
            i, j = rng.choice(where)
            x = _r(i * t + rng.uniform(margin, t - margin), 0.05)
            z = _r(j * t + rng.uniform(margin, t - margin), 0.05)
            yaw = rng.choice(list(yaws))
            box = _box(asset, x, z, yaw, catalogue)
            if not all(
                0.05 <= cx <= ex - 0.05 and 0.05 <= cz <= ez - 0.05 for cx, cz in box.corners()
            ):
                continue
            grown = Obb2(box.cx, box.cz, box.hx + 0.3, box.hz + 0.3, box.yaw_deg)
            if any(_overlap(grown, b) for b in boxes):
                continue
            boxes.append(box)
            objects[f"obj_{letters(len(objects))}"] = _object_doc(
                asset, "zone_a", x, z, yaw, None, catalogue
            )
            return True
        dropped["unplaced"] += 1
        return False

    right = (0.0, 90.0, 180.0, 270.0)
    edge_grass = [c for c in cells("grass") if c[0] in (0, cols - 1) or c[1] in (0, rows - 1)]
    for _ in range(rng.randint(1, 3)):
        place(rng.choice(BUILDINGS), edge_grass or cells("grass"), right, 0.2)
    for _ in range(rng.randint(2, 6)):
        place(rng.choice(GREENERY), cells("grass"), (0.0, 45.0, 90.0, 135.0), 0.4)
    along = 90.0 if pattern == "road_x" else 0.0
    for _ in range(rng.randint(0, 2)):
        place(rng.choice(VEHICLES), cells("road"), (along, along + 180.0), 0.4)
    for _ in range(rng.randint(2, 5)):
        place(rng.choice(STREET_PROPS), cells("pavement") or cells("grass"), right, 0.3)
    motifs: dict[str, Any] = {}
    pave = cells("pavement")
    if pave and rng.random() < 0.6:
        asset = rng.choice(("street_light", "bollard"))
        i, j = rng.choice(pave)
        spacing = 4.0 if asset == "street_light" else 1.5
        count = rng.randint(2, 3)
        start_x, start_z = _r(i * t + 0.5, 0.05), _r(j * t + 0.5, 0.05)
        heading_deg = 0.0
        size = catalogue.assets[asset].size_m
        members = [
            Obb2(start_x, start_z + k * spacing, size.x / 2, size.z / 2, 0.0) for k in range(count)
        ]
        inside = all(0.05 <= m.cz + m.hz <= ez - 0.05 for m in members)
        if inside and not any(
            _overlap(Obb2(m.cx, m.cz, m.hx + 0.3, m.hz + 0.3, 0.0), b)
            for m in members
            for b in boxes
        ):
            motifs["row_a"] = {
                "motif": "Row",
                "anchor_ref": "zone_a",
                "params": {
                    "asset_id": asset,
                    "count": count,
                    "start": {"x": start_x, "y": 0.0, "z": start_z},
                    "direction_yaw_deg": heading_deg,
                    "spacing_m": spacing,
                    "member_yaw_deg": 0.0,
                },
            }
            boxes.extend(members)
    total = len(
        objects
    )  # owned: every placed object is a catalogue id; unplaced tries are counted apart
    doc = {
        "kind": "layout",
        "room_types": [],
        "floor_area_m2": _r(ex * ez),
        "shell": {
            "kind": "yard",
            "extent_m": {"x_m": ex, "z_m": ez},
            "tile_grid": grid,
            "features": {},
        },
        "zones": {
            "zone_a": {
                "aabb_xz": {"min_x": 0.0, "min_z": 0.0, "max_x": ex, "max_z": ez},
                "owner_role": "zone_owner_a",
            }
        },
        "objects": objects,
        "lights": {},
    }
    if motifs:
        doc["motifs"] = motifs
    area = [(0.0, 0.0), (ex, 0.0), (ex, ez), (0.0, ez)]
    return _finish(exemplar_id, "street_yard_v1", doc, reference, catalogue, [area], total, dropped)


def _overlap(a: Obb2, b: Obb2) -> bool:
    from scenelab.contracts.v2.geometry import obb_overlap_depth

    return obb_overlap_depth(a, b) > 0.0


# --- the SDF light rig ---------------------------------------------------------------------------- #
def ros_to_unity(x: float, y: float, z: float) -> tuple[float, float, float]:
    """SDF (z up, right-handed: x forward, y left) to Unity (y up, left-handed: z forward, x right)."""
    return -y, z, x


def sdf_light_rig(xml: bytes) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The world's point and spot lights as SceneSpec v2 light dicts (positions translated so the
    lights' bounding box starts at the origin), and what was dropped.  A document with a DOCTYPE or
    an entity declaration is refused (untrusted XML)."""
    head = xml[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in xml.lower():
        raise ValueError("the SDF document declares a DOCTYPE or entities; refused")
    root = ET.fromstring(xml)
    out: list[dict[str, Any]] = []
    dropped: Counter[str] = Counter()
    for light in root.iter("light"):
        kind = light.get("type", "")
        if kind not in ("point", "spot"):
            dropped[kind or "unknown"] += 1
            continue
        pose = [float(v) for v in (light.findtext("pose") or "0 0 0 0 0 0").split()[:6]]
        pose += [0.0] * (6 - len(pose))
        ux, uy, uz = ros_to_unity(*pose[:3])
        rng_m = float(light.findtext("attenuation/range") or 5.0)
        shadows = (light.findtext("cast_shadows") or "false").strip().lower() in ("true", "1")
        spot = light.find("spot")
        angle = float(spot.findtext("outer_angle") or 1.0) if spot is not None else None
        out.append(
            {
                "type": kind,
                "position": (ux, uy, uz),
                "pitch_deg": 90.0 if kind == "spot" else 0.0,
                "range_m": min(50.0, max(0.1, rng_m)),
                "spot_angle_deg": None
                if angle is None
                else min(179.0, max(1.0, math.degrees(2 * angle))),
                "shadows": "hard" if shadows else "none",
            }
        )
    if out:
        mx = min(p["position"][0] for p in out)
        mz = min(p["position"][2] for p in out)
    lights = []
    for k, p in enumerate(out):
        x, y, z = p.pop("position")
        lights.append(
            {"id": f"lamp_{letters(k)}", "x": _r(x - mx), "y": _r(y), "z": _r(z - mz), **p}
        )
    return lights, dict(dropped)
