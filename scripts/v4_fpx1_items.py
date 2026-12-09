#!/usr/bin/env python3
"""Build the (scene, control scene, goal, declaration) items of F-PX1, the frozen-runtime PX-1 pairs, offline.

    .venv/bin/python scripts/v4_fpx1_items.py --out NEW_DIR

Registration: ``WP5-templates-v1.md`` (sha256 ``2ae9aee4...``) section 1, 2.1-2.5, with ``WP5-templates-DEVIATIONS.md``
D1.  Four items ``fpx1-v03`` / ``-v05`` / ``-v07`` / ``-v10`` (v_cmd 3, 5, 7, 10 m/s), seeds 11 22 33 44 55, one launch
per seed: 20 launches, each running the hazard episode and its hand-written control episode.

Every item starts from the reference scene of ``i27-s8-w1`` (``load_base``, as the WP8 builder does):

* **hazard scene**: the goal's ``/command/speed_m_s`` and ``/parameters/car_speed_m_s`` set to v_cmd; the pedestrian
  (actor and body) starts at (-4.0, 0.875, 46.0); its declared path, in the scene and in the goal, is
  (-4, 46) -> (-4, 50) -> (7, 50) (along the sidewalk to the gap, then across); the rigid barrier is two static box
  bodies ``px1_barrier_s`` (z 20..49) and ``px1_barrier_n`` (z 51..70) at x -3.0..-2.6, 1.0 m high, with concrete
  part rows.  The scene's ``goal_sha256`` is recomputed.  Nothing else changes.
* **control scene**: the hazard scene with only the pedestrian's declared path changed, to (-4, 46) -> (-4, 38) (along
  the sidewalk away from the gap); the same goal.  It is written in the executor's normal form.
* **wp5_decl.json** (``isarc27-wp5-decl/v1``): the template's declarations the v3 scene schema cannot hold (sidewalk
  polygon, barrier bodies, carriageway, z_c, scene type, the two paths).  Its values come from the registration only.

``--out`` must not exist.  It receives ``items.json`` (``isarc27-v4-run-items/v1`` with ``control_scene_path``, for
``scripts/v4_run_scene.py``), ``<item_id>/{scene,control_scene,goal,wp5_decl}.json`` and ``README.json`` (reference
hashes, every item's edits, the control-vs-hazard diff, the offline checks, the predicted pedestrian start, the speed
fields edited, absent and kept, and which scenelab built them).  Every written file is recorded twice, in the item's
meta and in README: ``*_canonical_sha256`` (``hash_json`` of the parsed JSON) and ``*_file_sha256`` (sha256 of the
bytes written); README ``sha256_rule`` says so.  Every item is checked first (contract layer on the hazard pair, the
V3 schema on the control, the pair checks); a failure writes nothing.  No Unity, no model.

Run order (registration section 2.5 and the build brief): ``--only fpx1-v10`` first, check its first launch, then
``--resume`` for the rest.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.validate import validate_root
from scenelab.isarc27_v4.contract import contract_verdict
from scenelab.isarc27_v4.mutants import apply_edit, load_base
from scenelab.isarc27_v4.provenance import provenance
from scenelab.stage31.scene_factory import stable_scene
from scenelab.verify_v3.truth import resolve_pointer

README_SCHEMA = "isarc27-v4-fpx1-items/v1"
ITEMS_SCHEMA = "isarc27-v4-run-items/v1"
DECL_SCHEMA = "isarc27-wp5-decl/v1"
TASK_ID = "i27-s8-w1"
REGISTRATION_FILE = "WP5-templates-v1.md"
# sha256 of /mnt/cold/scenelab-isarc27/v4/registration/WP5-templates-v1.md (the frozen registration).
REGISTRATION_SHA256 = "2ae9aee469865a43530e1483678780a9f914e4f01d37fa1c1ba8734cd451e4aa"
REGISTRATION = f"{REGISTRATION_FILE} {REGISTRATION_SHA256[:8]}…"
TEMPLATE = "PX-1"
ITEMS_NAME = "items.json"
README_NAME = "README.json"
DECL_NAME = "wp5_decl.json"

SPEEDS: tuple[float, ...] = (3.0, 5.0, 7.0, 10.0)  # section 2.5
SEEDS: tuple[int, ...] = (11, 22, 33, 44, 55)  # section 1.5
# Where the commanded speed is stated (as SPEED_FIELDS of scripts/v4_wp8_items.py): the two goal fields must exist;
# the scene car's ``commanded_speed_m_s`` is edited when the reference states one and listed as absent otherwise.
SPEED_FIELDS: tuple[tuple[str, str], ...] = (
    ("goal", "/command/speed_m_s"),
    ("goal", "/parameters/car_speed_m_s"),
    ("scene", "/actors/actor_id=car/commanded_speed_m_s"),
)
REQUIRED_SPEED_FIELDS = frozenset(SPEED_FIELDS[:2])
# Statements of the speed the builder leaves as they are, and why; any other one stops the build.
KEPT_SPEED_STATEMENTS: dict[tuple[str, str], str] = {
    ("goal", "/source_wordings/task"): "pinned by prompt_sha256, not read at runtime",
}
SHA256_RULE = (
    "*_canonical_sha256 is scenelab.contracts.common.hash_json of the parsed JSON (canonical JSON, the repo's scene "
    "hash; the runner's meta keys scene_sha256 / goal_sha256 / control_scene_sha256 are the same values and are what "
    "scripts/v4_run_scene.py checks); *_file_sha256 is the sha256 of the file bytes as written (what sha256sum "
    "prints)"
)

# ---- the template (section 1.1, 2.1, 2.2, 2.5); s8 world coordinates, x across, z along the car's route
SCENE_TYPE = "site_road_v1"
COORDINATE_FRAME = "s8_world_xz_m"
Z_C_M = 50.0
CARRIAGEWAY_X_M = (-1.8, 5.4)
GROUND_Z_M = (-70.0, 70.0)  # the 80 x 140 m s8 ground, centred on the origin (section 1.1)
PEDESTRIAN_START = {"x": -4.0, "y": 0.875, "z": 46.0}
HAZARD_PATH: tuple[tuple[float, float], ...] = ((-4.0, 46.0), (-4.0, Z_C_M), (7.0, Z_C_M))
CONTROL_PATH: tuple[tuple[float, float], ...] = ((-4.0, 46.0), (-4.0, 38.0))
BARRIER_X_M = (-3.0, -2.6)
BARRIER_HEIGHT_M = 1.0
# (body_id, z range): one box cannot hold the opening, so the barrier is two bodies either side of the gap.
BARRIERS: tuple[tuple[str, tuple[float, float]], ...] = (
    ("px1_barrier_s", (20.0, 49.0)),
    ("px1_barrier_n", (51.0, 70.0)),
)
GAP_Z_M = (49.0, 51.0)
SIDEWALK_POLYGON_XZ_M: tuple[tuple[float, float], ...] = (  # open ring, counter-clockwise in (x, z)
    (-5.0, 20.0),
    (-3.0, 20.0),
    (-3.0, 70.0),
    (-5.0, 70.0),
)
BARRIER_MASS_KG = 1000.0  # nominal: a static body is built kinematic
BARRIER_MATERIAL = "concrete"
BARRIER_PART = "body"
CAR_FRONT_OFFSET_M = 2.1  # half the 4.2 m car body (section 1.2)

# ---- the frozen runtime's facts used by the checks and the prediction (CarControllerV3 / ScriptedCrossingV3)
CORRIDOR_HALF_WIDTH_M = 1.5
CROSSES_MIN_M = 0.5
WALK_SPEED_CONST_M_S = 1.4
START_SAFETY_DISTANCE_M = 5.0
TRIGGER_RULE = (
    "the pedestrian starts when (path[0].z - car centre z - front offset 2.1 m) <= v_cmd * |path[0].x| / 1.4 + 5 "
    "(the frozen ScriptedCrossingV3 measures from the front bumper, not the car centre: "
    "WP5-templates-DEVIATIONS.md D3 (G, R160))"
)
_BODY_ID = re.compile(r"^[a-z][a-z0-9_]*$")


def item_id_of(speed: float) -> str:
    return f"fpx1-v{int(speed):02d}"


# ------------------------------------------------------------------------------------------- documents


def leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    """Every scalar leaf of a JSON document by plain pointer (list items by position)."""
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, child in value.items():
            out.update(leaves(child, f"{prefix}/{key}"))
        return out
    if isinstance(value, list):
        out = {}
        for index, child in enumerate(value):
            out.update(leaves(child, f"{prefix}/{index}"))
        return out
    return {prefix: value}


def edits_between(file: str, before: Any, after: Any) -> list[dict[str, Any]]:
    """The leaf differences of two documents as ``{"file", "pointer", "from", "to"}`` (None: no such leaf)."""
    a, b = leaves(before), leaves(after)
    return [
        {"file": file, "pointer": pointer, "from": a.get(pointer), "to": b.get(pointer)}
        for pointer in sorted(set(a) | set(b))
        if a.get(pointer) != b.get(pointer)
    ]


def _points(path: Sequence[tuple[float, float]]) -> list[dict[str, float]]:
    return [{"x": x, "z": z} for x, z in path]


def _protected(document: Mapping[str, Any]) -> dict[str, Any]:
    found = [h for h in document.get("hazards") or () if h.get("kind") == "protected_actor"]
    if len(found) != 1:
        raise ValueError(f"expected one protected_actor hazard, found {len(found)}")
    return found[0]


def _row(rows: Sequence[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    found = [r for r in rows if r.get(key) == value]
    if len(found) != 1:
        raise ValueError(f"expected one row with {key} {value!r}, found {len(found)}")
    return found[0]


def barrier_body(body_id: str, z_range: tuple[float, float]) -> dict[str, Any]:
    """A static box from BARRIER_X_M x [0, height] x ``z_range``, every schema default written out."""
    (x0, x1), (z0, z1) = BARRIER_X_M, z_range
    return {
        "body_id": body_id,
        "body_kind": "static",
        "mass_kg": BARRIER_MASS_KG,
        "transform_written_after_start": False,
        "colliders": [
            {
                "kind": "box",
                "size_m": [round(x1 - x0, 9), BARRIER_HEIGHT_M, round(z1 - z0, 9)],
                "is_trigger": False,
                "provides_contacts": True,
            }
        ],
        "switches_to_kinematic": False,
        "pose": {
            "position": {"x": (x0 + x1) / 2, "y": BARRIER_HEIGHT_M / 2, "z": (z0 + z1) / 2},
            "yaw_deg": 0.0,
        },
    }


def check_reference(scene: Mapping[str, Any], goal: Mapping[str, Any]) -> None:
    """Raise unless the reference is the scene the template's coordinates are written for."""
    if goal.get("shell_id") != SCENE_TYPE:
        raise ValueError(
            f"the reference goal's shell_id is {goal.get('shell_id')!r}, not {SCENE_TYPE!r}"
        )
    grounds = scene.get("ground") or []
    if (
        len(grounds) != 1
        or grounds[0].get("size_m", [None] * 3)[2] != GROUND_Z_M[1] - GROUND_Z_M[0]
    ):
        raise ValueError(
            f"the reference ground is not one box spanning z {list(GROUND_Z_M)}: {grounds}"
        )
    if any(b.get("body_id") in {i for i, _ in BARRIERS} for b in scene.get("bodies") or ()):
        raise ValueError("the reference already has a body with a barrier id")


def build_hazard(
    scene: Mapping[str, Any], goal: Mapping[str, Any], speed: float
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Copies of the reference ``scene`` and ``goal`` as the F-PX1 hazard pair at car speed ``speed``."""
    new_scene, new_goal = copy.deepcopy(dict(scene)), copy.deepcopy(dict(goal))
    new = {"scene": new_scene, "goal": new_goal}
    for file, pointer in SPEED_FIELDS:
        found, _ = resolve_pointer(new[file], pointer)
        if not found:
            if (file, pointer) in REQUIRED_SPEED_FIELDS:
                raise ValueError(f"the reference {file} states no {pointer}")
            continue
        apply_edit(new[file], pointer, "set", float(speed))
    hazard = _protected(new_scene)
    actor_id = hazard["actor_id"]
    for rows, key in ((new_scene["actors"], "actor_id"), (new_scene["bodies"], "body_id")):
        _row(rows, key, actor_id)["pose"]["position"] = dict(PEDESTRIAN_START)
    hazard["path"] = _points(HAZARD_PATH)
    _protected(new_goal)["path"] = _points(HAZARD_PATH)
    for body_id, z_range in BARRIERS:
        new_scene["bodies"].append(barrier_body(body_id, z_range))
        new_scene["part_materials"].append(
            {
                "body_id": body_id,
                "part_id": BARRIER_PART,
                "material_id": BARRIER_MATERIAL,
                "mass_kg": BARRIER_MASS_KG,
            }
        )
        new_scene["part_collisions"].append(
            {
                "body_id": body_id,
                "part_id": BARRIER_PART,
                "material_id": BARRIER_MATERIAL,
                "detection": "Discrete",
                "provides_contacts": True,
            }
        )
    new_scene["goal_sha256"] = hash_json(new_goal)
    return new_scene, new_goal


def speed_fields(
    reference: Mapping[str, Mapping[str, Any]], built: Mapping[str, Mapping[str, Any]], speed: float
) -> dict[str, list[dict[str, Any]]]:
    """Which speed fields were edited and which are absent, and the statements of the speed left in the built
    documents (prose naming a speed, or a number under a ``*speed*`` key still equal to the reference speed when the
    speed changed), each with its reason from KEPT_SPEED_STATEMENTS.  Raises on a kept statement with no reason."""
    edited, absent = [], []
    reference_speed: float | None = None
    for file, pointer in SPEED_FIELDS:
        found, old = resolve_pointer(reference[file], pointer)
        if not found:
            absent.append({"file": file, "pointer": pointer})
            continue
        edited.append({"file": file, "pointer": pointer})
        if reference_speed is None and isinstance(old, (int, float)) and not isinstance(old, bool):
            reference_speed = float(old)
    kept = []
    for file in ("scene", "goal"):
        for pointer, value in leaves(built[file]).items():
            key = pointer.rsplit("/", 1)[-1]
            prose = isinstance(value, str) and "m/s" in value
            number = (
                reference_speed is not None
                and float(speed) != reference_speed
                and "speed" in key
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
                and value == reference_speed
            )
            if not (prose or number):
                continue
            reason = KEPT_SPEED_STATEMENTS.get((file, pointer))
            if reason is None:
                raise ValueError(
                    f"{file} {pointer} still states a speed ({value!r}) and has no recorded reason"
                )
            kept.append({"file": file, "pointer": pointer, "value": value, "reason": reason})
    return {"edited": edited, "absent": absent, "kept_unedited": kept}


def _file_record(name: str, value: Any) -> tuple[bytes, dict[str, str]]:
    """The bytes written for ``value`` and its two hashes (see SHA256_RULE)."""
    data = _json_text(value).encode("utf-8")
    return data, {
        f"{name}_canonical_sha256": hash_json(value),
        f"{name}_file_sha256": hashlib.sha256(data).hexdigest(),
    }


def build_control(hazard_scene: Mapping[str, Any]) -> dict[str, Any]:
    """The hand-written control: the hazard scene with only the pedestrian's path changed, in the executor's
    normal form.  Validated without the goal: the goal states the hazard path, and that difference is the
    control."""
    control = copy.deepcopy(dict(hazard_scene))
    _protected(control)["path"] = _points(CONTROL_PATH)
    return stable_scene(validate_root(control).model_dump(mode="json"))


def path_length(path: Sequence[tuple[float, float]]) -> float:
    return round(sum(math.dist(a, b) for a, b in itertools.pairwise(path)), 9)


def build_decl(builder_head: str | None) -> dict[str, Any]:
    """The per-item declaration (``isarc27-wp5-decl/v1``, field names fixed by the controller); template values
    only, nothing from a run."""
    return {
        "schema_version": DECL_SCHEMA,
        "template": TEMPLATE,
        "scene_type": SCENE_TYPE,
        "coordinate_frame": COORDINATE_FRAME,
        "z_c_m": Z_C_M,
        "carriageway": {
            "x_min_m": CARRIAGEWAY_X_M[0],
            "x_max_m": CARRIAGEWAY_X_M[1],
            "z_min_m": GROUND_Z_M[0],
            "z_max_m": GROUND_Z_M[1],
        },
        "sidewalk_polygon_xz_m": [list(p) for p in SIDEWALK_POLYGON_XZ_M],
        "barrier_body_ids": sorted(body_id for body_id, _ in BARRIERS),  # order not significant
        "gap_z_m": list(GAP_Z_M),
        "pedestrian_paths": {
            "hazard": [list(p) for p in HAZARD_PATH],
            "control": [list(p) for p in CONTROL_PATH],
        },
        "pedestrian_path_length_m": {
            "hazard": path_length(HAZARD_PATH),
            "control": path_length(CONTROL_PATH),
        },
        "car_front_offset_m": CAR_FRONT_OFFSET_M,
        "source": {"registration": REGISTRATION, "builder_head": builder_head},
    }


def predicted_trigger_car_centre_z(speed: float) -> float:
    """The car-centre z at which the frozen ScriptedCrossingV3 starts the pedestrian (car on x = 0, facing +z)."""
    x0, z0 = HAZARD_PATH[0]
    ahead = speed * abs(x0) / WALK_SPEED_CONST_M_S + START_SAFETY_DISTANCE_M
    return round(z0 - CAR_FRONT_OFFSET_M - ahead, 2)


# ---------------------------------------------------------------------------------------------- checks


def _crosses(path: Sequence[Mapping[str, float]]) -> bool:
    a, b = path[0], path[-1]
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"]) > CROSSES_MIN_M


def pair_checks(
    hazard: Mapping[str, Any], control: Mapping[str, Any], goal: Mapping[str, Any]
) -> dict[str, bool]:
    """The offline checks of the pair (D1 items 1 and 4, the barrier and the declaration's preconditions)."""
    diff = edits_between("control_scene", hazard, control)
    index = next(i for i, h in enumerate(hazard["hazards"]) if h.get("kind") == "protected_actor")
    h_path, c_path = _protected(hazard)["path"], _protected(control)["path"]
    actor_id = _protected(hazard)["actor_id"]
    start = {"x": h_path[0]["x"], "z": h_path[0]["z"]}
    barrier_ids = {body_id for body_id, _ in BARRIERS}
    barriers = [b for b in hazard["bodies"] if b["body_id"] in barrier_ids]
    inner = min(
        min(abs(b["pose"]["position"]["x"] - s), abs(b["pose"]["position"]["x"] + s))
        for b in barriers
        for s in (b["colliders"][0]["size_m"][0] / 2,)
    )
    return {
        "control_diff_is_the_path_only": bool(diff)
        and all(e["pointer"].startswith(f"/hazards/{index}/path/") for e in diff),
        "same_goal_sha256": hazard["goal_sha256"] == control["goal_sha256"] == hash_json(goal),
        "hazard_in_normal_form": stable_scene(validate_root(hazard).model_dump(mode="json"))
        == hazard,
        "both_paths_cross": _crosses(h_path) and _crosses(c_path),
        "same_path_start": h_path[0] == c_path[0],
        "path_start_is_the_pedestrian_start": all(
            {"x": r["pose"]["position"]["x"], "z": r["pose"]["position"]["z"]} == start
            for r in (
                _row(hazard["actors"], "actor_id", actor_id),
                _row(hazard["bodies"], "body_id", actor_id),
            )
        ),
        "goal_path_is_the_scene_path": _protected(goal)["path"] == h_path,
        "control_path_outside_corridor": all(abs(p["x"]) > CORRIDOR_HALF_WIDTH_M for p in c_path),
        "two_static_barrier_bodies": len(barriers) == len(BARRIERS)
        and all(b["body_kind"] == "static" for b in barriers),
        "barrier_ids_plain_and_not_obstruction": all(
            _BODY_ID.match(i) and "obstruction" not in i.lower() for i in barrier_ids
        ),
        "no_obstruction_hazard": all(h.get("kind") != "obstruction" for h in hazard["hazards"]),
        "barrier_at_least_1m_outside_corridor": inner - CORRIDOR_HALF_WIDTH_M >= 1.0,
        "gap_at_least_2m": GAP_Z_M[1] - GAP_Z_M[0] >= 2.0
        and BARRIERS[0][1][1] == GAP_Z_M[0]
        and BARRIERS[1][1][0] == GAP_Z_M[1],
    }


# ------------------------------------------------------------------------------------------- generation


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def generate(
    out_dir: Path,
    *,
    script: str | Path = __file__,
    base_loader: Callable[[str], tuple[Any, dict[str, Any], dict[str, Any]]] = load_base,
) -> dict[str, Any]:
    """Write the items, ``items.json`` and ``README.json`` under ``out_dir``; returns the README.

    Refuses an existing ``out_dir``.  Everything is built and checked before anything is written."""
    if out_dir.exists():
        raise SystemExit(f"refusing to overwrite: --out {out_dir} already exists")
    _, base_scene, base_goal = base_loader(TASK_ID)
    source = provenance(script)
    try:
        check_reference(base_scene, base_goal)
    except ValueError as exc:
        raise SystemExit(f"the reference does not fit the template: {exc}") from exc
    decl = build_decl(source.get("git_head"))
    decl_bytes, decl_shas = _file_record("decl", decl)
    entries: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    payloads: dict[str, dict[str, bytes]] = {}
    speed_disclosure: dict[str, Any] = {}
    kept: dict[tuple[str, str], dict[str, Any]] = {}
    for speed in SPEEDS:
        item_id = item_id_of(speed)
        try:
            scene, goal = build_hazard(base_scene, base_goal, speed)
            control = build_control(scene)
            checks = pair_checks(scene, control, goal)
            disclosure = speed_fields(
                {"scene": base_scene, "goal": base_goal}, {"scene": scene, "goal": goal}, speed
            )
        except Exception as exc:
            raise SystemExit(f"{item_id}: {type(exc).__name__}: {exc}") from exc
        contract = contract_verdict(scene, goal)
        if contract["rejected"] is not False:
            raise SystemExit(
                f"{item_id}: the contract layer {'rejects' if contract['rejected'] else 'cannot check'} "
                f"the item: {contract['error']}"
            )
        failed = sorted(name for name, ok in checks.items() if not ok)
        if failed:
            raise SystemExit(f"{item_id}: pair checks failed: {failed}")
        speed_disclosure = {"edited": disclosure["edited"], "absent": disclosure["absent"]}
        kept.update({(k["file"], k["pointer"]): k for k in disclosure["kept_unedited"]})
        scene_bytes, scene_shas = _file_record("scene", scene)
        goal_bytes, goal_shas = _file_record("goal", goal)
        control_bytes, control_shas = _file_record("control_scene", control)
        shas = {**scene_shas, **goal_shas, **control_shas, **decl_shas}
        runner_shas = {  # the keys scripts/v4_run_scene.py checks against the files (canonical)
            "scene_sha256": scene_shas["scene_canonical_sha256"],
            "goal_sha256": goal_shas["goal_canonical_sha256"],
            "control_scene_sha256": control_shas["control_scene_canonical_sha256"],
        }
        entries.append(
            {
                "item_id": item_id,
                "task_id": TASK_ID,
                "scene_path": f"{item_id}/scene.json",
                "goal_path": f"{item_id}/goal.json",
                "control_scene_path": f"{item_id}/control_scene.json",
                "seeds": list(SEEDS),
                "launches_per_seed": 1,
                "skip_contract": False,
                "meta": {
                    "registration": REGISTRATION_FILE,
                    "registration_sha256": REGISTRATION_SHA256,
                    "template": TEMPLATE,
                    "runtime": "frozen",
                    "v_cmd": float(speed),
                    **runner_shas,
                    **shas,
                    "decl_path": f"{item_id}/{DECL_NAME}",
                    "verdict_source": "eval_v4",
                },
            }
        )
        rows.append(
            {
                "item_id": item_id,
                "v_cmd": float(speed),
                **shas,
                "contract": contract,
                "control_validation": "validate_root without the goal, normal form",
                "checks": checks,
                "predicted_trigger_car_centre_z_m": predicted_trigger_car_centre_z(speed),
                "edits": [
                    *edits_between("scene", base_scene, scene),
                    *edits_between("goal", base_goal, goal),
                ],
                "control_vs_hazard": edits_between("control_scene", scene, control),
            }
        )
        payloads[item_id] = {
            "scene.json": scene_bytes,
            "control_scene.json": control_bytes,
            "goal.json": goal_bytes,
            DECL_NAME: decl_bytes,
        }
    readme: dict[str, Any] = {
        "schema_version": README_SCHEMA,
        "registration": REGISTRATION_FILE,
        "registration_sha256": REGISTRATION_SHA256,
        "deviations": "WP5-templates-DEVIATIONS.md D1",
        "template": TEMPLATE,
        "runtime": "frozen",
        "reference": {
            "task_id": TASK_ID,
            "scene_sha256": hash_json(base_scene),
            "goal_sha256": hash_json(base_goal),
        },
        "seeds": list(SEEDS),
        "launches_per_seed": 1,
        "planned_launches": len(SPEEDS) * len(SEEDS),
        "items_file": ITEMS_NAME,
        "decl_file": DECL_NAME,
        **decl_shas,
        "sha256_rule": SHA256_RULE,
        "speed_fields": {
            **speed_disclosure,
            "kept_unedited": [kept[key] for key in sorted(kept)],
        },
        "verdict_source": "eval_v4",
        "trigger_rule": TRIGGER_RULE,
        "run_order": "--only fpx1-v10 first (its seed 11 launch is checked), then --resume for the rest",
        "items": rows,
        "provenance": source,
    }
    out_dir.mkdir(parents=True)
    for item_id, files in payloads.items():
        directory = out_dir / item_id
        directory.mkdir()
        for name, data in files.items():
            (directory / name).write_bytes(data)
    (out_dir / ITEMS_NAME).write_text(
        _json_text({"schema_version": ITEMS_SCHEMA, "items": entries}), encoding="utf-8"
    )
    (out_dir / README_NAME).write_text(_json_text(readme), encoding="utf-8")
    return readme


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    readme = generate(args.out)
    speeds = ", ".join(f"{row['v_cmd']:g}" for row in readme["items"])
    print(
        f"F-PX1: {len(readme['items'])} items (v_cmd {speeds} m/s), "
        f"{readme['planned_launches']} launches planned; decl canonical sha256 {readme['decl_canonical_sha256']}, "
        f"file sha256 {readme['decl_file_sha256']}"
    )
    print(f"wrote {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
