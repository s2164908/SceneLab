"""A development N = 30 Study 2 instance (dev only: never a reported task and not a base prompt; the manager's go-ahead
of 23 Oct for the N = 30 budget check of D1).

The rule, deterministic and written before any run:

1. Start from the canonical apartment seed (``fixtures/v2/scenes/apartment_canonical.json``: 6 objects, the kitchen-units
   motif, the Jackal, the cart's scripted path and the store door's hinge) and keep its GoalSpec.
2. N counts ``objects`` entries (D6). Add objects until there are 30:
   a. first up to three more mugs on ``table_01`` (support ``instance``), on a 0.25 m grid across the table top;
   b. then floor props, alternating ``planter`` and ``chair``, in the catalogue's default physics, render and nav.
3. Floor candidates are a grid at 0.55 m spacing, starting 0.35 m from each room's walls. Rooms are taken hall, kitchen,
   store; rows run along z, then x. Each object is yaw 0 and belongs to the zone whose box contains it.
4. A candidate is kept only if all of these hold:
   - the shared pre-check (``precheck_errors``) stays empty with it added;
   - its centre is at least 1.0 m from every opening's centre, from the robot's spawn and goal, and from the door
     leaf;
   - its footprint is at least 0.6 m from the robot's straight route (spawn, waypoints, goal) and from every
     segment of a mover's keyframe path.
   Otherwise the next candidate is tried.
5. The result must pass ``validate_root`` with the GoalSpec and the pre-check. If the grid runs out before 30 objects,
   the script says how many fit and stops: "whether N = 30 fits at all" is part of the check.

    uv run --frozen python scripts/study2_dev_instance.py --out artifacts/study2-n30-dev-r1/seed_n30.json
"""

from __future__ import annotations

import argparse
import copy
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import Obb2, segment_obb_distance
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.precheck import precheck_errors
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_root

SEED: Final = Path("fixtures/v2/scenes/apartment_canonical.json")
GOAL: Final = Path("fixtures/v2/goals/apartment_canonical.json")
CATALOGUE: Final = Path("fixtures/v2/catalogues/apartment_dev.json")
TARGET_N: Final = 30
EXTRA_MUGS: Final = 3
FLOOR_ASSETS: Final = ("planter", "chair")
SPACING_M: Final = 0.55
WALL_CLEARANCE_M: Final = 0.35
POINT_CLEARANCE_M: Final = 1.0
ROUTE_CLEARANCE_M: Final = 0.6


def _object(catalogue: dict[str, Any], asset: str, zone: str, x: float, y: float, z: float,
            support: dict[str, Any]) -> dict[str, Any]:  # fmt: skip
    a = catalogue["assets"][asset]
    return {
        "asset_id": asset,
        "zone_id": zone,
        "transform": {"position": {"x": x, "y": y, "z": z}, "yaw_deg": 0.0, "uniform_scale": 1.0},
        "support": support,
        "physics": dict(a["default_physics"]),
        "render": dict(a["default_render"]),
        "nav": dict(a["default_nav"]),
        "motion": {"kind": "none", "keyframes": []},
    }


def _zone_of(doc: dict[str, Any], x: float, z: float) -> str | None:
    for zid, zone in sorted(doc["zones"].items()):
        box = zone["aabb_xz"]
        if box["min_x"] <= x < box["max_x"] and box["min_z"] <= z < box["max_z"]:
            return str(zid)
    return None


def _segments(doc: dict[str, Any]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The robot's straight route and every mover's keyframe path, as floor segments."""
    out = []
    for robot in doc["robots"].values():
        pts = [robot["spawn"]["position"], *robot["waypoints"], robot["goal"]]
        out += [((a["x"], a["z"]), (b["x"], b["z"])) for a, b in itertools.pairwise(pts)]
    for obj in doc["objects"].values():
        keys = [k["position"] for k in obj["motion"]["keyframes"] if k.get("position")]
        start = obj["transform"]["position"]
        pts = [start, *keys] if keys else []
        out += [((a["x"], a["z"]), (b["x"], b["z"])) for a, b in itertools.pairwise(pts)]
    return out


def _points(doc: dict[str, Any], spec: SceneSpec) -> list[tuple[float, float]]:
    """Opening centres, the robot's spawn and goal, and the door leaf."""
    out = []
    for robot in doc["robots"].values():
        out += [(robot["spawn"]["position"]["x"], robot["spawn"]["position"]["z"]),
                (robot["goal"]["x"], robot["goal"]["z"])]  # fmt: skip
    for o in doc["objects"].values():
        if o["asset_id"] == "door_leaf":
            out.append((o["transform"]["position"]["x"], o["transform"]["position"]["z"]))
    for oid in spec.shell.openings:  # type: ignore[union-attr]
        centre = _opening_centre(doc, oid)
        if centre:
            out.append(centre)
    return out


def _opening_centre(doc: dict[str, Any], oid: str) -> tuple[float, float] | None:
    o = doc["shell"]["openings"][oid]
    room = doc["shell"]["rooms"][o["wall_ref"]["room_id"]]["polygon"]
    edge = o["wall_ref"]["edge"]
    a, b = room[edge], room[(edge + 1) % len(room)]
    length = math.hypot(b["x"] - a["x"], b["z"] - a["z"])
    t = o["wall_ref"]["offset_m"] / length if length else 0.0
    return (a["x"] + t * (b["x"] - a["x"]), a["z"] + t * (b["z"] - a["z"]))


def _floor_grid(doc: dict[str, Any]) -> list[tuple[float, float]]:
    out = []
    for room in ("hall", "kitchen", "store"):
        poly = doc["shell"]["rooms"][room]["polygon"]
        xs, zs = [p["x"] for p in poly], [p["z"] for p in poly]
        x = min(xs) + WALL_CLEARANCE_M
        while x <= max(xs) - WALL_CLEARANCE_M + 1e-9:
            z = min(zs) + WALL_CLEARANCE_M
            while z <= max(zs) - WALL_CLEARANCE_M + 1e-9:
                out.append((round(x, 3), round(z, 3)))
                z += SPACING_M
            x += SPACING_M
    return out


def build(seed: dict[str, Any], catalogue_doc: dict[str, Any], catalogue: Catalogue,
          goal: GoalSpec) -> tuple[dict[str, Any], dict[str, Any]]:  # fmt: skip
    doc = copy.deepcopy(seed)
    spec0 = SceneSpec.model_validate(doc)
    points = _points(doc, spec0)
    segments = _segments(doc)
    tried = {"mug": 0, "floor": 0}
    k = 0

    def ok(candidate: dict[str, Any]) -> bool:
        trial = copy.deepcopy(doc)
        trial["objects"][f"dev_{k:02d}"] = candidate
        return not precheck_errors(SceneSpec.model_validate(trial), catalogue)

    table = doc["objects"]["table_01"]["transform"]["position"]
    top = table["y"] + catalogue_doc["assets"]["kitchen_table"]["size_m"]["y"]
    for dx in (-0.4, -0.15, 0.15, 0.4):
        if k >= EXTRA_MUGS or len(doc["objects"]) >= TARGET_N:
            break
        tried["mug"] += 1
        cand = _object(catalogue_doc, "mug", doc["objects"]["table_01"]["zone_id"], table["x"] + dx,
                       top, table["z"] - 0.2, {"kind": "instance", "ref_id": "table_01"})  # fmt: skip
        if ok(cand):
            doc["objects"][f"dev_{k:02d}"] = cand
            k += 1
    for x, z in _floor_grid(doc):
        if len(doc["objects"]) >= TARGET_N:
            break
        tried["floor"] += 1
        asset = FLOOR_ASSETS[(k - EXTRA_MUGS) % len(FLOOR_ASSETS)]
        size = catalogue_doc["assets"][asset]["size_m"]
        box = Obb2(x, z, size["x"] / 2, size["z"] / 2, 0.0)
        if any(math.dist((x, z), p) < POINT_CLEARANCE_M for p in points):
            continue
        if any(segment_obb_distance(a, b, box) < ROUTE_CLEARANCE_M for a, b in segments):
            continue
        zone = _zone_of(doc, x, z)
        if zone is None:
            continue
        cand = _object(catalogue_doc, asset, zone, x, 0.0, z, {"kind": "floor", "ref_id": None})
        if ok(cand):
            doc["objects"][f"dev_{k:02d}"] = cand
            k += 1
    report = {
        "objects": len(doc["objects"]),
        "added": k,
        "target": TARGET_N,
        "fits": len(doc["objects"]) >= TARGET_N,
        "candidates_tried": tried,
        "by_asset": {a: sum(o["asset_id"] == a for o in doc["objects"].values()) for a in sorted({o["asset_id"] for o in doc["objects"].values()})},
        "by_zone": {z: sum(o["zone_id"] == z for o in doc["objects"].values()) for z in sorted(doc["zones"])},
    }  # fmt: skip
    return doc, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    catalogue_doc = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    catalogue = Catalogue.model_validate(catalogue_doc)
    goal = GoalSpec.model_validate_json(GOAL.read_bytes())
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    doc, report = build(seed, catalogue_doc, catalogue, goal)
    if report["fits"]:
        validated = validate_root(doc, catalogue=catalogue, goal=goal)
        report["validate_root"] = "pass"
        report["spec_sha256"] = validated.spec.sha256()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    args.out.with_name("instance_report.json").write_text(
        json.dumps(report, indent=1) + "\n", encoding="utf-8"
    )
    print(json.dumps(report))
    return 0 if report["fits"] else 1


if __name__ == "__main__":
    sys.exit(main())
