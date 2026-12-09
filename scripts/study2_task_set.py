"""Study 2's task set, DRAFT (DEC-53, P2-a; 06 §2.1, §8.1): the root seeds and the instance manifest built from the
records, and the check the operator's signature rests on.

    uv run --frozen python scripts/study2_task_set.py build     # write seeds/ and instances_draft.json
    uv run --frozen python scripts/study2_task_set.py check     # exit 1 on any problem

The records (``docs/stage3/tasks/study2/records_draft.json``) hold three base prompts at N = 5 and 30, each with its
reference partition Z1 to Z3, its inventory, movers, lights and route, plus the development prompt of the four burn-in
configurations.  Everything else is derived here, by a rule written before any run:

**The root seed** of an instance is the reference apartment (``catalogue/apartment_v1/reference/scene.json``) with:

1. its shell, navigation, presentation camera and the fitted kitchen units (the ``kitchen_units`` motif); no other
   motif (motif members are not objects, and N counts objects, D6);
2. the partition as its zones: each group Zk is one zone per room (or half room) it lists, owned by ``zone_owner_k``;
3. the robot at the record's start, facing its yaw, with its goal and a waypoint at the centre of each door on its
   way, either side of it (the pre-check's straight corridor needs them); the reference sun; no lights;
4. the instance's N objects (the record's first N), staged in their own rooms, none moving, at yaw 0:
   - a door leaf stands closed in its doorway, as the reference's;
   - an object "on" another stands on its top, side by side along x;
   - a floor object takes the first point of a 0.1 m grid over its room (its footprint 0.05 m or more off the walls;
     rows along x, then along z) whose footprint lies inside its zone, 0.1 m or more from every object already
     staged, whose centre is 0.8 m or more from every opening's centre and from the robot's start and goal, whose
     footprint is 0.5 m or more from the robot's straight route through its waypoints (start, the doors' waypoints,
     goal; the Jackal's NavMesh radius is 0.455 m), and that leaves the shared pre-check clean.
   The rule stages an inventory; it never arranges a prompt's scene.  If an object finds no point, the build fails
   and says which: whether the instance fits is part of the check.

**The manifest** (``instances_draft.json``) gives each task its base prompt, N and seed in ``eval_v2.study2``'s
format, with its root seed, the hashes and the organisations that run it: all six at N = 5, all but Hi-obj at N = 30,
and Hi, Hy and Hy-inv on seeds 1 and 2 at N = 30 (51 runs), and the four burn-in configurations apart.

``check`` rebuilds everything and compares it with the committed files, then applies the Track G checker's text and
catalogue rules (``scripts/check_track_g_constants.py``) to every prompt and inventory, and the counts the design
fixes (N, five objects at N = 5 for Hi-obj, ten per zone group at N = 30).  Record numbers near a family constant
are listed for review, as there.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
import sys
import tempfile
import uuid
from collections import Counter, deque
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import Obb2, segment_obb_distance
from scenelab.contracts.v2.precheck import precheck_errors
from scenelab.contracts.v2.scene import SceneSpec

REPO: Final = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts import check_track_g_constants as tg  # noqa: E402

HERE: Final = REPO / "docs" / "stage3" / "tasks" / "study2"
RECORDS: Final = HERE / "records_draft.json"
MANIFEST: Final = HERE / "instances_draft.json"
PROMPTS: Final = HERE / "prompts"
TASK_SET: Final = HERE / "task_set_draft.json"
GOALS: Final = HERE / "goals"
COMPILED: Final = HERE / "compiled"
README: Final = HERE / "README.md"
SEEDS: Final = HERE / "seeds"
REFERENCE: Final = REPO / "catalogue" / "apartment_v1" / "reference" / "scene.json"
CATALOGUE: Final = REPO / "catalogue" / "apartment_v1" / "catalogue.json"
STEP_M: Final = 0.1
WALL_CLEARANCE_M: Final = 0.05
OBJECT_GAP_M: Final = 0.1
POINT_CLEARANCE_M: Final = 0.8
ROUTE_CLEARANCE_M: Final = 0.5
DOOR_APPROACH_M: Final = 0.6
KEPT_MOTIFS: Final = ("kitchen_units",)
ON_OFFSETS_M: Final = (0.0, -0.3, 0.3)
ROOM_HALVES: Final = {"living_west": ("living", 3.0, 5.5), "living_east": ("living", 5.5, 8.0)}
ALL_ORGS: Final = ("Q2-SC", "Q2-Fn", "Q2-Hi", "Q2-Hi-obj", "Q2-Hy", "Q2-Hy-inv")
N_VALUES: Final = (5, 30)
PER_GROUP_AT_30: Final = 10


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(doc: Any) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode()


def _rect(room: dict[str, Any]) -> tuple[float, float, float, float]:
    xs = [p["x"] for p in room["polygon"]]
    zs = [p["z"] for p in room["polygon"]]
    return min(xs), min(zs), max(xs), max(zs)


def zone_rects(ref: dict[str, Any], name: str) -> tuple[str, tuple[float, float, float, float]]:
    """A partition entry's room and floor rectangle: a room, or a half of one."""
    if name in ROOM_HALVES:
        room, x0, x1 = ROOM_HALVES[name]
        _, z0, _, z1 = _rect(ref["shell"]["rooms"][room])
        return room, (x0, z0, x1, z1)
    return name, _rect(ref["shell"]["rooms"][name])


def opening_centre(ref: dict[str, Any], oid: str) -> tuple[float, float]:
    o = ref["shell"]["openings"][oid]
    poly = ref["shell"]["rooms"][o["wall_ref"]["room_id"]]["polygon"]
    edge = o["wall_ref"]["edge"]
    a, b = poly[edge], poly[(edge + 1) % len(poly)]
    length = math.hypot(b["x"] - a["x"], b["z"] - a["z"])
    t = o["wall_ref"]["offset_m"] / length if length else 0.0
    return (round(a["x"] + t * (b["x"] - a["x"]), 4), round(a["z"] + t * (b["z"] - a["z"]), 4))


def door_points(
    ref: dict[str, Any], oid: str, before: tuple[float, float]
) -> list[tuple[float, float]]:
    """A door's two waypoints, ``DOOR_APPROACH_M`` either side of its centre along its wall's normal, the one nearer
    ``before`` first: the robot passes the doorway square-on."""
    o = ref["shell"]["openings"][oid]
    poly = ref["shell"]["rooms"][o["wall_ref"]["room_id"]]["polygon"]
    edge = o["wall_ref"]["edge"]
    a, b = poly[edge], poly[(edge + 1) % len(poly)]
    length = math.hypot(b["x"] - a["x"], b["z"] - a["z"])
    nx, nz = -(b["z"] - a["z"]) / length, (b["x"] - a["x"]) / length
    cx, cz = opening_centre(ref, oid)
    pts = [
        (round(cx + s * DOOR_APPROACH_M * nx, 4), round(cz + s * DOOR_APPROACH_M * nz, 4))
        for s in (-1, 1)
    ]
    return sorted(pts, key=lambda p: math.dist(p, before))


def _door_rooms(ref: dict[str, Any], oid: str) -> set[str]:
    """The two rooms a door joins: its wall's room and the room on the far side of its centre."""
    x, z = opening_centre(ref, oid)
    rooms = set()
    for rid, room in ref["shell"]["rooms"].items():
        x0, z0, x1, z1 = _rect(room)
        if x0 - 1e-6 <= x <= x1 + 1e-6 and z0 - 1e-6 <= z <= z1 + 1e-6:
            rooms.add(rid)
    return rooms


def door_path(ref: dict[str, Any], start: str, goal: str) -> list[str]:
    """The doors (not windows) from the start room to the goal room, fewest first (breadth-first, by door id)."""
    doors = {
        oid: _door_rooms(ref, oid)
        for oid in sorted(ref["shell"]["openings"])
        if oid.startswith("door_")
    }
    queue: deque[tuple[str, list[str]]] = deque([(start, [])])
    seen = {start}
    while queue:
        room, path = queue.popleft()
        if room == goal:
            return path
        for oid, rooms in doors.items():
            if room in rooms:
                for nxt in sorted(rooms - {room}):
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append((nxt, [*path, oid]))
    raise ValueError(f"no door path from {start} to {goal}")


def _object(asset: dict[str, Any], aid: str, zone: str, x: float, y: float, z: float,
            support: dict[str, Any]) -> dict[str, Any]:  # fmt: skip
    return {
        "asset_id": aid,
        "zone_id": zone,
        "transform": {"position": {"x": x, "y": y, "z": z}, "yaw_deg": 0.0, "uniform_scale": 1.0},
        "support": support,
        "physics": dict(asset["default_physics"]),
        "render": dict(asset["default_render"]),
        "nav": dict(asset["default_nav"]),
        "motion": {"kind": "none", "keyframes": []},
    }


def _steps(lo: float, hi: float) -> list[float]:
    """Grid coordinates from ``lo`` to ``hi``, ``STEP_M`` apart (none when the span is negative)."""
    n = math.floor((hi - lo) / STEP_M + 1e-9)
    return [round(lo + k * STEP_M, 3) for k in range(n + 1)] if hi >= lo - 1e-9 else []


def _gap(a: Obb2, b: Obb2) -> float:
    """The clear distance between two axis-aligned boxes (yaw 0), negative when they overlap."""
    return max(abs(a.cx - b.cx) - a.hx - b.hx, abs(a.cz - b.cz) - a.hz - b.hz)


def _inside(box: Obb2, rect: tuple[float, float, float, float]) -> bool:
    x0, z0, x1, z1 = rect
    return (
        box.cx - box.hx >= x0 - 1e-9
        and box.cx + box.hx <= x1 + 1e-9
        and box.cz - box.hz >= z0 - 1e-9
        and box.cz + box.hz <= z1 + 1e-9
    )


def build_seed(
    record: dict[str, Any], n: int, ref: dict[str, Any], cat: dict[str, Any], catalogue: Catalogue
) -> tuple[dict[str, Any], list[str]]:
    """The instance's root seed by the module's rule, and the objects that found no point (empty when it fits)."""
    doc = copy.deepcopy(ref)
    doc["scene_id"] = f"study2_{record['id'].lower().replace('-', '_')}_n{n}"
    doc["seed"] = 0
    doc["motifs"] = {k: v for k, v in ref["motifs"].items() if k in KEPT_MOTIFS}
    zones: dict[str, Any] = {}
    entries: list[
        tuple[str, str, str, tuple[float, float, float, float]]
    ] = []  # group, room, zone, rect
    for group, names in sorted(record["partition"].items()):
        k = int(group[1:])
        for name in names:
            room, rect = zone_rects(ref, name)
            zid = f"z{k}_{name}"
            zones[zid] = {
                "aabb_xz": {"min_x": rect[0], "min_z": rect[1], "max_x": rect[2], "max_z": rect[3]},
                "owner_role": f"zone_owner_{k}",
            }
            entries.append((group, room, zid, rect))
    doc["zones"] = zones
    robot = doc["robots"]["jackal_0"]
    robot["spawn"] = {
        "position": {"x": record["spawn"]["x"], "y": 0.0, "z": record["spawn"]["z"]},
        "yaw_deg": record["spawn"]["yaw_deg"],
    }
    robot["goal"] = {"x": record["goal"]["x"], "y": 0.0, "z": record["goal"]["z"]}
    doors: list[tuple[float, float]] = []
    for d in door_path(ref, record["route"]["start_room"], record["route"]["goal_room"]):
        doors += door_points(
            ref, d, doors[-1] if doors else (record["spawn"]["x"], record["spawn"]["z"])
        )
    robot["waypoints"] = [{"x": x, "y": 0.0, "z": z} for x, z in doors]
    doc["lighting"]["lights"] = {}
    doc["objects"] = {}
    path = [
        (record["spawn"]["x"], record["spawn"]["z"]),
        *doors,
        (record["goal"]["x"], record["goal"]["z"]),
    ]
    segments = list(itertools.pairwise(path))
    points = [path[0], path[-1], *(opening_centre(ref, o) for o in ref["shell"]["openings"])]
    failed: list[str] = []
    stacked: Counter[str] = Counter()
    floor_boxes: list[Obb2] = []
    for spec in record["objects"][:n]:
        asset = cat["assets"][spec["asset"]]
        group, room = spec["zone"], spec["room"]
        rects = [(zid, r) for g, rm, zid, r in entries if g == group and rm == room]
        if not rects:
            failed.append(f"{spec['id']}: group {group} holds no part of the {room}")
            continue
        if "door" in spec:
            leaf = next(
                o for o in ref["objects"].values() if o["asset_id"] == spec["asset"]
            )  # the reference's leaf, closed
            obj = copy.deepcopy(leaf)
            obj["zone_id"] = rects[0][0]
            obj["motion"] = {"kind": "none", "keyframes": []}
            doc["objects"][spec["id"]] = obj
            continue
        if "on" in spec:
            base = doc["objects"].get(spec["on"])
            if base is None:
                failed.append(f"{spec['id']}: its support {spec['on']} is not in the instance")
                continue
            top = (
                base["transform"]["position"]["y"] + cat["assets"][base["asset_id"]]["size_m"]["y"]
            )
            dx = ON_OFFSETS_M[stacked[spec["on"]] % len(ON_OFFSETS_M)]
            stacked[spec["on"]] += 1
            pos = base["transform"]["position"]
            doc["objects"][spec["id"]] = _object(
                asset, spec["asset"], base["zone_id"], round(pos["x"] + dx, 3), round(top, 4),
                pos["z"], {"kind": "instance", "ref_id": spec["on"]},
            )  # fmt: skip
            continue
        size = asset["size_m"]
        placed = False
        hx, hz = size["x"] / 2, size["z"] / 2
        x0, z0, x1, z1 = _rect(ref["shell"]["rooms"][room])
        xs = _steps(x0 + hx + WALL_CLEARANCE_M, x1 - hx - WALL_CLEARANCE_M)
        zs = _steps(z0 + hz + WALL_CLEARANCE_M, z1 - hz - WALL_CLEARANCE_M)
        for px, pz in ((x, z) for z in zs for x in xs):
            box = Obb2(px, pz, hx, hz, 0.0)
            zone = next(((zid, r) for zid, r in rects if _inside(box, r)), None)
            if zone is None:
                continue
            if any(_gap(box, other) < OBJECT_GAP_M for other in floor_boxes):
                continue
            if any(math.dist((px, pz), p) < POINT_CLEARANCE_M for p in points):
                continue
            if any(segment_obb_distance(a, b, box) < ROUTE_CLEARANCE_M for a, b in segments):
                continue
            cand = _object(
                asset, spec["asset"], zone[0], px, 0.0, pz, {"kind": "floor", "ref_id": None}
            )
            trial = copy.deepcopy(doc)
            trial["objects"][spec["id"]] = cand
            if precheck_errors(SceneSpec.model_validate(trial), catalogue):
                continue
            doc["objects"][spec["id"]] = cand
            floor_boxes.append(box)
            placed = True
            break
        if not placed:
            failed.append(f"{spec['id']}: no free point in its zone of the {room}")
    return doc, failed


def _prompt_records(records: dict[str, Any]) -> list[dict[str, Any]]:
    return [*records["base_prompts"], records["burn_in"]["dev_prompt"]]


def task_id(prompt_id: str, n: int, seed: int = 0) -> str:
    base = prompt_id.lower().replace("s2-dev-", "dev-s2-")
    return f"{base}-n{n}" + (f"-s{seed}" if seed else "")


def build(
    records: dict[str, Any],
) -> tuple[dict[str, bytes], dict[str, Any], dict[str, list[str]]]:
    """Every seed's bytes by path, the manifest, and the objects that did not fit (by task)."""
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    cat = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    catalogue = Catalogue.model_validate(cat)
    goals, goals_pending = final_goals(records)
    seeds: dict[str, bytes] = dict(goals)
    unfit: dict[str, list[str]] = {}
    instances: dict[str, Any] = {}
    for record in _prompt_records(records):
        for key, text in sorted(record["prompts"].items(), key=lambda kv: int(kv[0])):
            n = int(key)
            tid = task_id(record["id"], n)
            doc, failed = build_seed(record, n, ref, cat, catalogue)
            if failed:
                unfit[tid] = failed
            rel = f"{SEEDS.relative_to(REPO).as_posix()}/{tid}.json"
            seeds[rel] = _dump(doc)
            prompt_rel = f"{PROMPTS.relative_to(REPO).as_posix()}/{tid}.txt"
            seeds[prompt_rel] = text.encode()
            entry = {
                "prompt": record["id"],
                "n": n,
                "seed": 0,
                "prompt_text_sha256": _sha(text.encode()),
                "root_seed": rel,
                "root_seed_sha256": _sha(seeds[rel]),
                "prompt_file": prompt_rel,
                "partition": record["partition"],
                **_goal_entry(tid, goals),
            }
            if record["id"] == records["burn_in"]["dev_prompt"]["id"]:
                continue  # the burn-in's configurations are listed apart
            entry["organisations"] = [
                o for o in ALL_ORGS if n == 5 or o != "Q2-Hi-obj"
            ]  # Hi-obj at N = 5 only (06 §2.1)
            instances[tid] = entry
            if n == 30:
                extra = records["extra_seeds"]
                for s in extra["seeds"]:
                    instances[task_id(record["id"], n, s)] = {
                        **entry,
                        "seed": s,
                        "organisations": list(extra["organisations"]),
                    }
    dev = records["burn_in"]["dev_prompt"]
    burn_in = [
        {
            **c,
            "prompt_text_sha256": _sha(dev["prompts"][str(c["n"])].encode()),
            "root_seed": f"{SEEDS.relative_to(REPO).as_posix()}/{c['task_id']}.json",
            "root_seed_sha256": _sha(
                seeds[f"{SEEDS.relative_to(REPO).as_posix()}/{c['task_id']}.json"]
            ),
            **_goal_entry(c["task_id"], goals),
        }
        for c in records["burn_in"]["configurations"]
    ]
    manifest = {
        "schema": "scenelab.study2_instances/draft-1",
        "status": "DRAFT",
        "status_note": records["status_note"],
        "signed": False,
        "records_sha256": _sha(RECORDS.read_bytes()),
        "reference_scene_sha256": _sha(REFERENCE.read_bytes()),
        "catalogue_sha256": _sha(CATALOGUE.read_bytes()),
        "instances": instances,
        "runs": sum(len(v["organisations"]) for v in instances.values()),
        "burn_in": burn_in,
        "goals_pending": goals_pending,
    }
    task_set = campaign_tasks(manifest, records, goals)
    if task_set is not None:
        seeds[TASK_SET.relative_to(REPO).as_posix()] = _dump(task_set)
    return seeds, manifest, unfit


def campaign_tasks(
    manifest: dict[str, Any], records: dict[str, Any], goals: dict[str, bytes]
) -> dict[str, Any] | None:
    """The draft campaign task set (``contracts.v2.campaign.TaskSet``): every instance a Track G task with its prompt
    file, GoalSpec, root seed and N, the burn-in's development task marked ``dev``; None until every GoalSpec exists."""
    entries = dict(manifest["instances"])
    for c in manifest["burn_in"]:
        dev = records["burn_in"]["dev_prompt"]
        entries.setdefault(
            c["task_id"],
            {
                "n": c["n"],
                "root_seed": c["root_seed"],
                "prompt_file": f"{PROMPTS.relative_to(REPO).as_posix()}/{c['task_id']}.txt",
                **_goal_entry(task_id(dev["id"], c["n"]), goals),
            },
        )
    if any("goal" not in e for e in entries.values()):
        return None
    return {
        "schema_version": "1.0",
        "tasks": [
            {
                "task_id": tid,
                "track": "G",
                "family": records["family"],
                "robot": records["robot"],
                "dev": tid.startswith("dev-"),
                "goal": e["goal"],
                "catalogue": CATALOGUE.relative_to(REPO).as_posix(),
                "prompt": e["prompt_file"],
                "root_seed": e["root_seed"],
                "n_objects": e["n"],
            }
            for tid, e in sorted(entries.items())
        ],
    }


def schedule_problems(seeds: dict[str, bytes], manifest: dict[str, Any]) -> list[str]:
    """Whether the campaign harness takes the draft task set: ``build_schedule`` on the 12 instances in campaign mode
    (the organisations of the manifest, a placeholder Prereg-2 hash, tag and wall) and on the burn-in's 4
    configurations in burn-in mode.  Nothing runs."""
    from scenelab.contracts.v2.campaign import CampaignConfig, CampaignOrder, TaskSet
    from scenelab.runs_v2.campaign import build_schedule, study2_blocks

    raw = seeds.get(TASK_SET.relative_to(REPO).as_posix())
    if raw is None:
        return ["no campaign task set: compile the GoalSpecs first"]
    out: list[str] = []
    try:
        task_set = TaskSet.model_validate_json(raw)
    except ValueError as exc:
        return [f"the task set does not validate: {exc}"]
    common = {
        "task_set": "task_set_draft.json",
        "order": "order.json",
        "study2_from": "2027-01-11",
        "prereg2_sha256": "0" * 64,
    }
    caps = {"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0, "study2_wall_s": 6000.0}
    runs = [
        (
            CampaignConfig.model_validate(
                {
                    **common,
                    "campaign_id": "s2-draft",
                    "mode": "campaign",
                    "design_size": "S-full",
                    "caps": caps,
                    "build_tag": "draft",
                }
            ),
            [(tid, v["organisations"]) for tid, v in sorted(manifest["instances"].items())],
            manifest["runs"],
        ),
        (
            CampaignConfig.model_validate(
                {
                    **common,
                    "campaign_id": "s2-burn-in",
                    "mode": "burn-in",
                    "design_size": "burn-in",
                    "caps": caps,
                }
            ),
            [(c["task_id"], c["organisations"]) for c in manifest["burn_in"]],
            len(manifest["burn_in"]),
        ),
    ]
    for config, configurations, expected in runs:
        order = CampaignOrder(seed=20261004, blocks=study2_blocks(configurations))
        try:
            slots = build_schedule(config, order, task_set)
        except ValueError as exc:
            out.append(f"{config.mode}: the campaign harness refuses the task set: {exc}")
            continue
        if len(slots) != expected:
            out.append(f"{config.mode}: {len(slots)} slots, not {expected}")
    return out


def _goal_entry(tid: str, goals: dict[str, bytes]) -> dict[str, Any]:
    """The task's GoalSpec in the manifest, once its compile record exists (``final_goals``)."""
    rel = f"{GOALS.relative_to(REPO).as_posix()}/{tid}.json"
    if rel not in goals:
        return {}
    return {"goal": rel, "goal_sha256": _sha(goals[rel])}


def structure_problems(
    records: dict[str, Any], seeds: dict[str, bytes], manifest: dict[str, Any]
) -> list[str]:
    """The counts and rules the design fixes, on the built seeds and manifest."""
    from scenelab.eval_v2.study2 import load_instances

    out: list[str] = []
    if records.get("status") != "DRAFT" or manifest.get("signed") is not False:
        out.append("the task set must stay DRAFT and unsigned until the operator signs it")
    bases = records["base_prompts"]
    if len(bases) != 3:
        out.append(f"{len(bases)} base prompts, not 3 (06 §2.1)")
    for record in _prompt_records(records):
        groups = sorted(record["partition"])
        if groups != ["Z1", "Z2", "Z3"]:
            out.append(f"{record['id']}: the partition is {groups}, not Z1 to Z3")
        ids = [o["id"] for o in record["objects"]]
        if len(set(ids)) != len(ids):
            out.append(f"{record['id']}: an object id twice")
        is_dev = record is records["burn_in"]["dev_prompt"]
        if not is_dev and sorted(record["prompts"], key=int) != [str(n) for n in N_VALUES]:
            out.append(f"{record['id']}: prompts for N = {sorted(record['prompts'])}, not 5 and 30")
        for key in record["prompts"]:
            n = int(key)
            tid = task_id(record["id"], n)
            doc = json.loads(seeds[f"{SEEDS.relative_to(REPO).as_posix()}/{tid}.json"])
            objects = doc["objects"]
            if len(objects) != n:
                out.append(f"{tid}: {len(objects)} objects entries, not N = {n} (D6)")
            if len(record["objects"]) < n:
                out.append(f"{tid}: the inventory has fewer than {n} objects")
            owners = {z["owner_role"] for z in doc["zones"].values()}
            if owners != {"zone_owner_1", "zone_owner_2", "zone_owner_3"}:
                out.append(f"{tid}: zone owners {sorted(owners)}")
            spec_of = {o["id"]: o for o in record["objects"]}
            by_group: Counter[str] = Counter()
            for oid, obj in objects.items():
                group = spec_of[oid]["zone"]
                zone = doc["zones"][obj["zone_id"]]
                by_group[group] += 1
                if zone["owner_role"] != f"zone_owner_{group[1:]}":
                    out.append(f"{tid}: {oid} is in {obj['zone_id']}, not in its group {group}")
                p, box = obj["transform"]["position"], zone["aabb_xz"]
                if not (
                    box["min_x"] <= p["x"] <= box["max_x"]
                    and box["min_z"] <= p["z"] <= box["max_z"]
                ):
                    out.append(f"{tid}: {oid} stands outside its zone {obj['zone_id']}")
                if obj["motion"]["kind"] != "none":
                    out.append(f"{tid}: {oid} moves in the seed")
            if n == 30 and any(by_group[g] != PER_GROUP_AT_30 for g in groups):
                out.append(
                    f"{tid}: zone groups hold {dict(sorted(by_group.items()))}, not ten each"
                )
            if n == 5 and (len(objects) != 5 or any(by_group[g] == 0 for g in groups)):
                out.append(
                    f"{tid}: an N = 5 instance gives Hi-obj five owners and every zone owner an object"
                )
            if doc["lighting"]["lights"]:
                out.append(f"{tid}: the seed has prompt-placed lights")
            movers = {m["id"] for m in record["movers"]}
            if not movers & set(objects):
                out.append(f"{tid}: no mover of the prompt is in the instance")
            if not set(record["route"]["close_to"]) <= set(objects):
                out.append(f"{tid}: a route subject is not in the instance")
    for record in bases:
        if any("on" in o for o in record["objects"][:5]):
            out.append(f"{record['id']}: an N = 5 object stands on another")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "instances.json"
        path.write_bytes(_dump(manifest))
        loaded = load_instances(path)
    if set(loaded) != set(manifest["instances"]):
        out.append("eval_v2.study2.load_instances does not read every instance")
    if manifest["runs"] != 51:
        out.append(f"{manifest['runs']} runs, not 06 §2.1's 51")
    base_ids = {r["id"] for r in bases}
    for c in manifest["burn_in"]:
        if not c["task_id"].startswith("dev-") or c["prompt_id"] in base_ids:
            out.append(
                f"{c['task_id']}: a burn-in configuration must be a development task outside the base prompts"
            )
        if any(o not in ALL_ORGS for o in c["organisations"]):
            out.append(f"{c['task_id']}: an unknown organisation")
    if len(manifest["burn_in"]) != 4:
        out.append(f"{len(manifest['burn_in'])} burn-in configurations, not 4 (06 §8.4)")
    return out


def text_and_catalogue(records: dict[str, Any]) -> tuple[list[tg.Finding], list[tg.Finding]]:
    """The Track G checker's rules on every prompt text and inventory: failures, and number findings for review."""
    cat = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    assets = set(cat["assets"])
    consts = tg.constants()
    fails: list[tg.Finding] = []
    review: list[tg.Finding] = []
    for record in _prompt_records(records):
        ids = {o["id"] for o in record["objects"]} | {light["id"] for light in record["lights"]}
        for key, text in sorted(record["prompts"].items()):
            row = {"id": f"{record['id']}/N={key}", "prompt": text, "family": records["family"]}
            fails += tg.text_findings(row, ids, assets)
        row = {
            "id": record["id"],
            "family": records["family"],
            "objects": [{"id": o["id"], "asset": o["asset"]} for o in record["objects"]],
            "movers": [
                {
                    "id": m["id"],
                    "physics_role": cat["assets"][_asset(record, m["id"])]["default_physics"][
                        "role"
                    ],
                }
                for m in record["movers"]
            ],
        }
        fails += [f for f in tg.catalogue_findings(row, cat) if f.severity == "fail"]
        numbers = {
            "id": record["id"],
            "family": records["family"],
            "spawn": record["spawn"],
            "goal": record["goal"],
        }
        review += tg.record_numbers(numbers, consts)
    return fails, review


def _asset(record: dict[str, Any], oid: str) -> str:
    return str(next(o["asset"] for o in record["objects"] if o["id"] == oid))


def write(seeds: dict[str, bytes], manifest: dict[str, Any]) -> None:
    SEEDS.mkdir(parents=True, exist_ok=True)
    for old in [*SEEDS.glob("*.json"), *GOALS.glob("*.json")]:
        if old.relative_to(REPO).as_posix() not in seeds:
            old.unlink()
    for rel, data in seeds.items():
        (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
        (REPO / rel).write_bytes(data)
    MANIFEST.write_bytes(_dump(manifest))


def check(records: dict[str, Any]) -> dict[str, Any]:
    seeds, manifest, unfit = build(records)
    problems = [f"{t}: {why}" for t, whys in sorted(unfit.items()) for why in whys]
    for rel, data in seeds.items():
        path = REPO / rel
        if not path.is_file() or path.read_bytes() != data:
            problems.append(f"{rel} is stale: run scripts/study2_task_set.py build")
    committed = {
        p.relative_to(REPO).as_posix() for p in [*SEEDS.glob("*.json"), *GOALS.glob("*.json")]
    }
    problems += [
        f"{t}: no compile record for its prompt as it stands: run scripts/study2_task_set.py compile"
        for t in manifest["goals_pending"]
    ]
    problems += [f"{rel} is not built from the records" for rel in sorted(committed - set(seeds))]
    if not MANIFEST.is_file() or MANIFEST.read_bytes() != _dump(manifest):
        problems.append(
            f"{MANIFEST.relative_to(REPO).as_posix()} is stale: run scripts/study2_task_set.py build"
        )
    problems += structure_problems(records, seeds, manifest)
    problems += goal_problems(records)
    problems += schedule_problems(seeds, manifest)
    fails, review = text_and_catalogue(records)
    problems += [f"{f.prompt_id} {f.kind} {f.where}: {f.detail}" for f in fails]
    page = README.read_text(encoding="utf-8") if README.is_file() else ""
    problems += [
        f"{README.relative_to(REPO).as_posix()} does not list {row.split(' | ')[0][2:]}'s required objects as its GoalSpec holds them"
        for row in required_rows(seeds)
        if row not in page
    ]
    problems += [
        f"{README.relative_to(REPO).as_posix()} does not quote {r['id']} at N = {key} as the records hold it"
        for r in _prompt_records(records)
        for key, text in sorted(r["prompts"].items())
        if text not in page
    ]
    return {
        "instances": len(manifest["instances"]),
        "runs": manifest["runs"],
        "burn_in": len(manifest["burn_in"]),
        "problems": problems,
        "review": [f"{f.prompt_id} {f.where}: {f.detail}" for f in review],
    }


# --- the GoalSpecs (``compile``) ---------------------------------------------------------------------
def index_scene(record: dict[str, Any], seed: dict[str, Any]) -> dict[str, Any]:
    """What the goal compiler's entity index is built from: the seed, with the record's prompt-placed lights as named
    slots (ids only reach the compiler; the seed itself has none), so the GoalSpec can fix the lights by id."""
    doc = copy.deepcopy(seed)
    doc["lighting"]["lights"] = {
        light["id"]: {} for light in record["lights"] if light["type"] != "sun"
    }
    return doc


def bind_study2(
    goal: Any, record: dict[str, Any], ref: dict[str, Any]
) -> tuple[Any, list[dict[str, Any]]]:
    """Study 2's binding (the draft's convention): OB-ROBOT's start and goal regions are the prompt's start and goal
    rooms' floor rectangles.  Nothing else is touched; each bound field is ``bound_from: study2_room``."""
    from scenelab.contracts.v2.goal import GoalSpec, ObRobot

    doc = goal.model_dump(mode="json")
    bound: list[dict[str, Any]] = []
    for i, ob in enumerate(goal.obligations):
        if not isinstance(ob, ObRobot):
            continue
        for key, room in (
            ("start_region", record["route"]["start_room"]),
            ("goal_region", record["route"]["goal_room"]),
        ):
            x0, z0, x1, z1 = _rect(ref["shell"]["rooms"][room])
            doc["obligations"][i]["params"][key] = {
                "min_x": x0,
                "min_z": z0,
                "max_x": x1,
                "max_z": z1,
            }
            bound.append(
                {
                    "path": f"/obligations/{i}/params/{key}",
                    "value": doc["obligations"][i]["params"][key],
                    "bound_from": "study2_room",
                    "room": room,
                }
            )
    return GoalSpec.model_validate(doc), bound


def _spent(path: Path) -> Decimal:
    if not path.is_file():
        return Decimal("0")
    return sum(
        (Decimal(str(json.loads(line)["usd"])) for line in path.read_text().splitlines() if line),
        Decimal("0"),
    )


COMPILED_N: Final = (
    "30"  # the density compiled; N = 5 is derived from it (the manager's ruling (a), 26 Oct)
)


def compile_goals(
    records: dict[str, Any], budget_usd: Decimal, io_dir: Path, call: Any = None
) -> dict[str, Any]:
    """The N = 30 GoalSpec of each base prompt (and the development prompt), compiled by the v2 goal compiler with the
    seed's entity index; each compile record (the compiler's GoalSpec, before any binding) under ``compiled/<task>/``.
    A record whose prompt still matches is kept; one whose prompt changed is kept as ``compile_record.superseded.json``
    (``.2``, ``.3`` ... after the first) and the prompt compiled again.  ``build`` derives ``goals/`` from these records.  The run's US$ cap is checked before
    each compile (the calls so far in ``compiled/calls.jsonl``).  ``call`` replaces the locked model (tests)."""
    from scenelab.runs_v2.goal_compiler import GoalCompileError, GoalCompiler
    from scenelab.runs_v2.provider import jsonl_io_sink, jsonl_sink, locked_model_call

    catalogue = Catalogue.model_validate_json(CATALOGUE.read_bytes())
    COMPILED.mkdir(parents=True, exist_ok=True)
    calls = COMPILED / "calls.jsonl"
    if call is None:
        call = locked_model_call(sink=jsonl_sink(calls), io_sink=jsonl_io_sink(io_dir / "io.jsonl"))
    compiled, failed, kept, stopped = [], [], [], None
    for record in _prompt_records(records):
        text = record["prompts"][COMPILED_N]
        tid = task_id(record["id"], int(COMPILED_N))
        out = COMPILED / tid
        current = out / "compile_record.json"
        if current.is_file():
            old = json.loads(current.read_text(encoding="utf-8"))
            if old.get("goal") and old.get("task_prompt_sha256") == _sha(text.encode()):
                kept.append(tid)
                continue
            k = 1
            while (out / f"compile_record.superseded{'' if k == 1 else f'.{k}'}.json").exists():
                k += 1
            current.rename(out / f"compile_record.superseded{'' if k == 1 else f'.{k}'}.json")
        spent = _spent(calls)
        if spent >= budget_usd:
            stopped = f"the US$ cap binds: US${spent} spent of US${budget_usd}"
            break
        seed = json.loads((SEEDS / f"{tid}.json").read_text(encoding="utf-8"))
        compiler = GoalCompiler(
            call,
            catalogue,
            model_id=str(getattr(getattr(call, "model", None), "model_id", "stand-in")),
        )
        out.mkdir(parents=True, exist_ok=True)
        scene = index_scene(record, seed)
        try:
            rec = compiler.compile(text, family=records["family"], scene=scene, label=tid).record
            compiled.append(tid)
        except GoalCompileError as exc:
            rec = compiler.failed_record(tid, text, scene) | {"error": str(exc)}
            failed.append(tid)
        current.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "compiled": compiled,
        "kept": kept,
        "failed": failed,
        "stopped": stopped,
        "budget_usd": str(budget_usd),
        "spent_usd": str(_spent(calls)),
        "status": "DRAFTS for the operator's signature (S1)",
    }
    (COMPILED / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def required_rows(files: dict[str, bytes]) -> list[str]:
    """The README's table rows: per GoalSpec, how many of the seed's objects it requires (``H.required_entities``) and
    which it leaves out.  The inventory is held by Study2Roles' rule (the manager's ruling (A) of 26 Oct), not by this
    list, so the rows only say what the GoalSpec names."""
    goals = GOALS.relative_to(REPO).as_posix()
    seeds = SEEDS.relative_to(REPO).as_posix()
    rows = []
    for rel in sorted(p for p in files if p.startswith(f"{goals}/")):
        tid = rel.rsplit("/", 1)[1][: -len(".json")]
        goal = json.loads(files[rel])
        seed = json.loads(files[f"{seeds}/{tid}.json"])
        req = {h["id"] for h in goal["hard_constraints"] if h.get("collection") == "objects"}
        left = sorted(set(seed["objects"]) - req)
        rows.append(
            f"| `{tid}` | {len(req & set(seed['objects']))} of {len(seed['objects'])} | "
            + (", ".join(f"`{o}`" for o in left) or "none")
            + " |"
        )
    return rows


def align_to_record(goal: Any, record: dict[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
    """The GoalSpec says what its record and prompt say (the manager's ruling (b), 26 Oct): an OB-SHADOW, and its
    ``shadow_visible`` requirement, stay only where the record asks that the robot's shadow be seen; a light that
    shadows the route is OB-LIGHT's (05 §8.2).  Returns the aligned GoalSpec and what was removed."""
    from scenelab.contracts.v2.goal import GoalSpec

    doc = goal.model_dump(mode="json")
    removed: list[dict[str, Any]] = []
    if not record["shadow_visible"]:
        for key, kind_key, kind in (
            ("obligations", "id", "OB-SHADOW"),
            ("dynamic_requirements", "kind", "shadow_visible"),
        ):
            keep = []
            for i, item in enumerate(doc[key]):
                if item.get(kind_key) == kind:
                    removed.append({"path": f"/{key}/{i}", "value": item, "removed_by": "record"})
                else:
                    keep.append(item)
            doc[key] = keep
    return GoalSpec.model_validate(doc), removed


def derive_small(goal30: Any, record: dict[str, Any], prompt5: str, tid5: str) -> Any:
    """The N = 5 GoalSpec from the N = 30 one (the manager's ruling (a), 26 Oct): the same robot, mover, lights, route and
    shadow obligations and requirements; every constraint, relation, protection and subject that names one of the 25
    objects N = 5 does not hold is dropped (an obligation or requirement left with no subject goes); the prompt hash is
    N = 5's and the goal id a name-based UUID of the task and the N = 30 goal."""
    from scenelab.contracts.v2.goal import GoalSpec

    small = {o["id"] for o in record["objects"][:5]}
    gone = {o["id"] for o in record["objects"]} - small
    doc = goal30.model_dump(mode="json")
    doc["goal_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"scenelab/study2/{tid5}/{doc['goal_id']}"))
    doc["prompt_sha256"] = _sha(prompt5.encode())
    doc["hard_constraints"] = [h for h in doc["hard_constraints"] if h.get("id") not in gone]
    doc["relations"] = [r for r in doc["relations"] if not ({r["a"], r["b"], r.get("c")} & gone)]
    doc["protected_ids"] = [i for i in doc["protected_ids"] if i not in gone]
    for key in ("dynamic_requirements", "obligations"):
        kept = []
        for item in doc[key]:
            if "subject_ids" in item:
                item["subject_ids"] = [i for i in item["subject_ids"] if i not in gone]
                if not item["subject_ids"]:
                    continue
            kept.append(item)
        doc[key] = kept
    return GoalSpec.model_validate(doc)


def final_goals(records: dict[str, Any]) -> tuple[dict[str, bytes], list[str]]:
    """Every instance's GoalSpec, derived from the compile records: N = 30 bound (``bind_study2``) and aligned to its
    record (``align_to_record``); N = 5 derived from it (``derive_small``).  Returns the files by path and the
    tasks whose compile record is missing or stale."""
    from scenelab.contracts.common import canonical_json_bytes
    from scenelab.contracts.v2.goal import GoalSpec

    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    files: dict[str, bytes] = {}
    missing: list[str] = []
    for record in _prompt_records(records):
        tid = task_id(record["id"], int(COMPILED_N))
        path = COMPILED / tid / "compile_record.json"
        rec = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        text = record["prompts"][COMPILED_N]
        if not rec.get("goal") or rec.get("task_prompt_sha256") != _sha(text.encode()):
            missing.append(tid)
            continue
        goal, _ = bind_study2(GoalSpec.model_validate(rec["goal"]), record, ref)
        goal, _ = align_to_record(goal, record)
        rel = GOALS.relative_to(REPO).as_posix()
        files[f"{rel}/{tid}.json"] = canonical_json_bytes(goal.model_dump(mode="json"))
        if "5" in record["prompts"]:
            tid5 = task_id(record["id"], 5)
            small = derive_small(goal, record, record["prompts"]["5"], tid5)
            files[f"{rel}/{tid5}.json"] = canonical_json_bytes(small.model_dump(mode="json"))
    return files, missing


def goal_problems(records: dict[str, Any]) -> list[str]:
    """Each compiled GoalSpec against its seed: it validates, its prompt hash is the prompt's, every id it names
    is the seed's (or a prompt-placed light's slot), the robot starts and ends in the bound rooms, and its required
    entities are the seed's apart from the prompt's lights, which construction adds."""
    from scenelab.contracts.v2.goal import GoalSpec, ObRobot
    from scenelab.runs_v2.goal_compiler import entity_index, index_ids, named_ids

    out: list[str] = []
    for record in _prompt_records(records):
        for key, text in sorted(record["prompts"].items()):
            tid = task_id(record["id"], int(key))
            path = GOALS / f"{tid}.json"
            if not path.is_file():
                out.append(f"{tid}: no GoalSpec compiled")
                continue
            try:
                goal = GoalSpec.model_validate_json(path.read_bytes())
                seed = json.loads((SEEDS / f"{tid}.json").read_text(encoding="utf-8"))
                SceneSpec.model_validate(seed)
            except (OSError, ValueError) as exc:
                out.append(f"{tid}: the GoalSpec or the seed does not load: {str(exc)[:200]}")
                continue
            if goal.prompt_sha256 != _sha(text.encode()):
                out.append(f"{tid}: the GoalSpec is not the prompt's (prompt_sha256)")
            unknown = named_ids(goal) - index_ids(entity_index(index_scene(record, seed)))
            if unknown:
                out.append(
                    f"{tid}: the GoalSpec names ids the seed does not hold: {sorted(unknown)}"
                )
            for hc in goal.hard_constraints:
                if (
                    hc.kind == "required_entity"
                    and hc.collection == "objects"
                    and hc.id not in seed["objects"]
                ):
                    out.append(f"{tid}: required object {hc.id} is not in the seed")
            for ob in goal.obligations:
                if isinstance(ob, ObRobot):
                    robot = seed["robots"][ob.subject_ids[0]]
                    for name, (x, z) in (
                        (
                            "start",
                            (robot["spawn"]["position"]["x"], robot["spawn"]["position"]["z"]),
                        ),
                        ("goal", (robot["goal"]["x"], robot["goal"]["z"])),
                    ):
                        box = getattr(ob.params, f"{name}_region")
                        if not (box.min_x <= x <= box.max_x and box.min_z <= z <= box.max_z):
                            out.append(
                                f"{tid}: the seed's {name} is outside the GoalSpec's {name} region"
                            )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("build", "check", "compile"))
    parser.add_argument(
        "--budget-usd", type=Decimal, default=None, help="compile: the run's US$ cap"
    )
    parser.add_argument(
        "--io",
        type=Path,
        default=REPO / "var" / "study2-goal-compile",
        help="compile: model I/O (not committed)",
    )
    args = parser.parse_args(argv)
    records = json.loads(RECORDS.read_text(encoding="utf-8"))
    if args.action == "compile":
        if args.budget_usd is None or args.budget_usd <= 0:
            parser.error("compile needs a positive --budget-usd")
        args.io.mkdir(parents=True, exist_ok=True)
        summary = compile_goals(records, args.budget_usd, args.io)
        print(json.dumps(summary, indent=1))
        return 1 if summary["failed"] or summary["stopped"] else 0
    if args.action == "build":
        seeds, manifest, unfit = build(records)
        if unfit:
            print(json.dumps({"unfit": unfit}, indent=1))
            return 1
        write(seeds, manifest)
        print(
            json.dumps(
                {
                    "files": len(seeds),
                    "instances": len(manifest["instances"]),
                    "runs": manifest["runs"],
                }
            )
        )
        return 0
    result = check(records)
    print(json.dumps(result, indent=1))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
