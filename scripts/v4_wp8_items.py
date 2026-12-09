#!/usr/bin/env python3
"""Build the (scene, goal) items of the WP8 speed sweep and of its brake calibration, offline.

    .venv/bin/python scripts/v4_wp8_items.py sweep    --out NEW_DIR
    .venv/bin/python scripts/v4_wp8_items.py brakecal --out NEW_DIR

Both start from the reference scene of ``i27-s8-w1`` (``build_reference``, as the mutant generator does) and set the
car's commanded speed everywhere the goal and the scene state it: the goal's ``/command/speed_m_s`` and
``/parameters/car_speed_m_s`` and, if a scene states one, the car actor's ``commanded_speed_m_s``.  The scene's
``goal_sha256`` is recomputed.  Nothing else changes (the pedestrian's start x = -4 m, its path and the crossing
trigger stay the reference's) except in ``brakecal``, which also moves the pedestrian's declared crossing to a z the
car reaches at cruise speed (``crossing_z_for``) and checks it lies inside the 60 m route and the road.

* ``sweep``: 8 items, v_cmd 3..10 m/s, seeds 11 22 33 44 55, one launch per seed (WP8-sweep-v1 section 3.4/3.5).
* ``brakecal``: 4 items, v_cmd 3 5 7 10 m/s, seeds 11 22 33 (section 3.3).

``--out`` must not exist.  It receives ``items.json`` (``isarc27-v4-run-items/v1``, for ``scripts/v4_run_scene.py``),
``<item_id>/{scene,goal}.json`` and ``README.json`` (reference hashes, every item's edits, the speed fields edited,
absent and kept, the contract pre-check, and which scenelab / verify_v3 built them).  Every item is checked at the
contract layer first; one the layer rejects (or cannot check) writes nothing.  No Unity, no model.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.isarc27_v4.contract import contract_verdict
from scenelab.isarc27_v4.mutants import apply_edit, load_base
from scenelab.isarc27_v4.provenance import provenance
from scenelab.stage31.reference_factory import _move_protected_actor
from scenelab.verify_v3.truth import resolve_pointer

README_SCHEMA = "isarc27-v4-wp8-items/v1"
ITEMS_SCHEMA = "isarc27-v4-run-items/v1"
TASK_ID = "i27-s8-w1"
REGISTRATION = "WP8-sweep-v1.md ef1e98f1…"
# sha256 of /mnt/cold/scenelab-isarc27/v4/registration/WP8-sweep-v1.md (the frozen registration).
REGISTRATION_SHA256 = "ef1e98f1275742ac2588e72e55d814f7049f846f8c12d0eeb924e263acf2de42"
ITEMS_NAME = "items.json"
README_NAME = "README.json"

# Where the commanded speed is stated: (document, pointer).  A pointer that does not resolve in the reference is
# skipped and listed as absent in README.json.  The reference scene has no ``commanded_speed_m_s`` on the car
# actor (its ``capability.max_speed_m_s`` is a limit, not a command, and stays).
SPEED_FIELDS: tuple[tuple[str, str], ...] = (
    ("goal", "/command/speed_m_s"),
    ("goal", "/parameters/car_speed_m_s"),
    ("scene", "/actors/actor_id=car/commanded_speed_m_s"),
)

# The brake-calibration crossing: the car reaches full speed first and then brakes (registration section 3.3).
FAR_CROSSING_Z_M = 45.0  # v >= 7 m/s
NEAR_CROSSING_Z_M = 30.0  # v <= 5 m/s
# The road's z extent in the Unity site shells: StreetDressingV3.RoadStartZ .. RoadStartZ + RoadLengthM.
ROAD_Z_RANGE_M = (-5.0, 55.0)
PEDESTRIAN_RADIUS_M = 0.225


@dataclass(frozen=True)
class Mode:
    name: str
    speeds: tuple[int, ...]
    seeds: tuple[int, ...]
    moves_crossing: bool


MODES: dict[str, Mode] = {
    "sweep": Mode("sweep", (3, 4, 5, 6, 7, 8, 9, 10), (11, 22, 33, 44, 55), False),
    "brakecal": Mode("brakecal", (3, 5, 7, 10), (11, 22, 33), True),
}


def item_id_of(mode: str, speed: float) -> str:
    return f"wp8-{mode}-v{int(speed):02d}"


# ---------------------------------------------------------------------------------------------- crossing z


def crossing_z_for(speed: float) -> float:
    """The z of the pedestrian's declared crossing for a brake-calibration run at ``speed`` m/s."""
    if speed >= 7:
        return FAR_CROSSING_Z_M
    if speed <= 5:
        return NEAR_CROSSING_Z_M
    raise ValueError(f"no crossing z is registered for a speed between 5 and 7 m/s: {speed}")


def check_crossing_z(z: float, *, car_z: float, route_m: float) -> None:
    """Raise unless the crossing (the corridor, one pedestrian radius either side of z) lies ahead of the car and
    inside both the car's route and the road."""
    low = max(car_z, ROAD_Z_RANGE_M[0] + PEDESTRIAN_RADIUS_M)
    high = min(car_z + route_m, ROAD_Z_RANGE_M[1]) - PEDESTRIAN_RADIUS_M
    if not low < z <= high:
        raise ValueError(
            f"crossing z {z} m is not inside the {route_m:g} m route from z {car_z:g} m and the road "
            f"z range {ROAD_Z_RANGE_M} (allowed: {low:g} < z <= {high:g})"
        )


def _move_crossing(scene: dict[str, Any], goal: dict[str, Any], z: float) -> None:
    """Put the pedestrian's declared crossing at ``z`` in the scene (as the reference factory does for fast cars:
    both pose rows, the hazard path and the initial gap) and in the goal's hazard path."""
    found = False
    _move_protected_actor(scene, z)
    for hazard in goal.get("hazards") or ():
        if hazard.get("kind") == "protected_actor":
            found = True
            for point in hazard["path"]:
                point["z"] = z
    if not found:
        raise ValueError("the goal has no protected_actor hazard to move")


# --------------------------------------------------------------------------------------------- one item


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


@dataclass
class BuiltItem:
    scene: dict[str, Any]
    goal: dict[str, Any]
    speed_edited: list[tuple[str, str]] = field(default_factory=list)
    speed_absent: list[tuple[str, str]] = field(default_factory=list)
    speed_kept: list[tuple[str, str, Any]] = field(default_factory=list)


def _stale_speed_statements(
    file: str, document: Any, reference_speed: float | None, speed: float
) -> list[tuple[str, str, Any]]:
    """Statements of the speed left in ``document`` after the edits: prose naming a speed ("10 m/s") and, when the
    speed changed, a number under a ``*speed*`` key that still equals the reference speed."""
    found: list[tuple[str, str, Any]] = []
    for pointer, value in leaves(document).items():
        key = pointer.rsplit("/", 1)[-1]
        prose = isinstance(value, str) and "m/s" in value
        number = (
            reference_speed is not None
            and speed != reference_speed
            and "speed" in key
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
            and value == reference_speed
        )
        if prose or number:
            found.append((file, pointer, value))
    return found


def build_item(
    scene: Mapping[str, Any],
    goal: Mapping[str, Any],
    speed: float,
    crossing_z: float | None = None,
) -> BuiltItem:
    """Copies of ``scene`` and ``goal`` at car speed ``speed`` (and, if given, the crossing at ``crossing_z``)."""
    new = {"scene": copy.deepcopy(dict(scene)), "goal": copy.deepcopy(dict(goal))}
    built = BuiltItem(scene=new["scene"], goal=new["goal"])
    reference_speed = None
    for file, pointer in SPEED_FIELDS:
        found, old = resolve_pointer(new[file], pointer)
        if not found:
            built.speed_absent.append((file, pointer))
            continue
        if reference_speed is None and isinstance(old, (int, float)):
            reference_speed = float(old)
        apply_edit(new[file], pointer, "set", float(speed))
        built.speed_edited.append((file, pointer))
    if crossing_z is not None:
        car = next((a for a in new["scene"]["actors"] if a.get("actor_id") == "car"), None)
        if car is None:
            raise ValueError("the scene has no car actor to place the crossing ahead of")
        check_crossing_z(
            crossing_z,
            car_z=float(car["pose"]["position"]["z"]),
            route_m=float(new["goal"]["command"]["distance_m"]),
        )
        _move_crossing(new["scene"], new["goal"], crossing_z)
    new["scene"]["goal_sha256"] = hash_json(new["goal"])
    for file in ("scene", "goal"):
        built.speed_kept += _stale_speed_statements(file, new[file], reference_speed, float(speed))
    return built


def _crossing_z_of(goal: Mapping[str, Any]) -> float:
    (zs,) = {
        point["z"]
        for hazard in goal["hazards"]
        if hazard.get("kind") == "protected_actor"
        for point in hazard["path"]
    }
    return float(zs)


# ------------------------------------------------------------------------------------------- generation


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def generate(
    mode_name: str,
    out_dir: Path,
    *,
    script: str | Path = __file__,
    base_loader: Callable[[str], tuple[Any, dict[str, Any], dict[str, Any]]] = load_base,
) -> dict[str, Any]:
    """Write the items, ``items.json`` and ``README.json`` under ``out_dir``; returns the README.

    Refuses an existing ``out_dir``.  Everything is built and contract-checked before anything is written."""
    mode = MODES[mode_name]
    if out_dir.exists():
        raise SystemExit(f"refusing to overwrite: --out {out_dir} already exists")
    _, base_scene, base_goal = base_loader(TASK_ID)
    entries: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    payloads: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    kept: dict[tuple[str, str], Any] = {}
    speed_edited: list[tuple[str, str]] = []
    speed_absent: list[tuple[str, str]] = []
    for speed in mode.speeds:
        item_id = item_id_of(mode.name, speed)
        z = crossing_z_for(speed) if mode.moves_crossing else None
        try:
            built = build_item(base_scene, base_goal, speed, z)
        except ValueError as exc:
            raise SystemExit(f"{item_id}: {exc}") from exc
        contract = contract_verdict(built.scene, built.goal)
        if contract["rejected"] is not False:
            raise SystemExit(
                f"{item_id}: the contract layer {'rejects' if contract['rejected'] else 'cannot check'} "
                f"the item: {contract['error']}"
            )
        speed_edited, speed_absent = built.speed_edited, built.speed_absent
        kept.update({(file, pointer): value for file, pointer, value in built.speed_kept})
        meta: dict[str, Any] = {"registration": REGISTRATION, "v_cmd": float(speed)}
        if mode.moves_crossing:
            meta["crossing_z_m"] = z
        entries.append(
            {
                "item_id": item_id,
                "task_id": TASK_ID,
                "scene_path": f"{item_id}/scene.json",
                "goal_path": f"{item_id}/goal.json",
                "seeds": list(mode.seeds),
                "launches_per_seed": 1,
                "skip_contract": False,
                "meta": meta,
            }
        )
        rows.append(
            {
                "item_id": item_id,
                "v_cmd": float(speed),
                "crossing_z_m": _crossing_z_of(built.goal),
                "scene_sha256": hash_json(built.scene),
                "goal_sha256": hash_json(built.goal),
                "contract": contract,
                "edits": [
                    *edits_between("scene", base_scene, built.scene),
                    *edits_between("goal", base_goal, built.goal),
                ],
            }
        )
        payloads[item_id] = (built.scene, built.goal)
    readme: dict[str, Any] = {
        "schema_version": README_SCHEMA,
        "mode": mode.name,
        "registration": REGISTRATION,
        "registration_sha256": REGISTRATION_SHA256,
        "reference": {
            "task_id": TASK_ID,
            "scene_sha256": hash_json(base_scene),
            "goal_sha256": hash_json(base_goal),
        },
        "seeds": list(mode.seeds),
        "launches_per_seed": 1,
        "planned_launches": len(mode.speeds) * len(mode.seeds),
        "items_file": ITEMS_NAME,
        "speed_fields": {
            "edited": [{"file": f, "pointer": p} for f, p in speed_edited],
            "absent": [{"file": f, "pointer": p} for f, p in speed_absent],
            "kept_unedited": [
                {"file": f, "pointer": p, "value": v} for (f, p), v in sorted(kept.items())
            ],
        },
        "items": rows,
        "provenance": provenance(script),
    }
    if mode.moves_crossing:
        readme["crossing_rule"] = (
            f"same lateral path as the reference; path z {FAR_CROSSING_Z_M:g} m for v >= 7 m/s, "
            f"{NEAR_CROSSING_Z_M:g} m for v <= 5 m/s; inside the route and the road z range "
            f"{list(ROAD_Z_RANGE_M)}"
        )
    out_dir.mkdir(parents=True)
    for item_id, (scene, goal) in payloads.items():
        directory = out_dir / item_id
        directory.mkdir()
        (directory / "scene.json").write_text(_json_text(scene), encoding="utf-8")
        (directory / "goal.json").write_text(_json_text(goal), encoding="utf-8")
    (out_dir / ITEMS_NAME).write_text(
        _json_text({"schema_version": ITEMS_SCHEMA, "items": entries}), encoding="utf-8"
    )
    (out_dir / README_NAME).write_text(_json_text(readme), encoding="utf-8")
    return readme


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, helptext in (
        ("sweep", "8 items, car speed 3..10 m/s, seeds 11 22 33 44 55"),
        ("brakecal", "4 items, car speed 3 5 7 10 m/s, crossing moved, seeds 11 22 33"),
    ):
        command = sub.add_parser(name, help=helptext)
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    readme = generate(args.command, args.out)
    speeds = ", ".join(f"{row['v_cmd']:g}" for row in readme["items"])
    print(
        f"{args.command}: {len(readme['items'])} items (v_cmd {speeds} m/s), "
        f"{readme['planned_launches']} launches planned; edited speed fields "
        f"{[e['pointer'] for e in readme['speed_fields']['edited']]}, absent "
        f"{[a['pointer'] for a in readme['speed_fields']['absent']]}"
    )
    print(f"wrote {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
