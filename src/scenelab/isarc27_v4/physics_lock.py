"""In-loop physics lock for the WP7 rerun (registered in WP7-v1 section 5): evolution may not change physics.

``PhysicsLockedEvolver`` wraps a Stage 3.1 evolver.  The model replies and repairs as usual; the child scene
it produced is then put back to the parent's physics parameters (``lock_physics``), the candidate id is
recomputed, the scene is validated again with the evolver's own validator, and every deviation is logged.
Nothing is sent back to the model, so calls and spend are those of an unlocked run.

Locked, relative to the parent candidate (the chain is linear, so this is relative to generation 0 too):
materials, material pairs, part materials, part collisions, body masses, stepping, buoyancy, stabiliser and
the robot payload mass.  Geometry, poses, collider sizes and controller parameters stay free.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from scenelab.stage31.contracts import validate_scene_with_grammar
from scenelab.stage31.core import Candidate, Evolver, Execution, ModelRefusal, RoleOutput, Task
from scenelab.stage31.plan import candidate_id

SCHEMA_VERSION: Final = "isarc27-v4-physics-lock/v1"
REFUSAL_PREFIX: Final = "physics_lock:"
ABSENT: Final = "<absent>"
MARKER_NAME: Final = "physics_lock.json"
MARKER_SCHEMA_VERSION: Final = "isarc27-v4-physics-lock-marker/v1"

LOCKED_FIELDS: Final[tuple[str, ...]] = (
    "materials",
    "material_pairs",
    "part_materials",
    "part_collisions",
    "bodies[].mass_kg",
    "stepping",
    "buoyancy",
    "stabiliser",
    "base_scene/robots/*/payload/mass_kg",
)

# Deviation actions.  The first group changes the scene (the evolution tried to change a physics parameter and
# it was put back); the second group is only logged because the scene is left as the child wrote it.
REVERTED: Final = "reverted"
RESTORED_MATERIAL: Final = "restored_material"
REMOVED_NEW_PAIR: Final = "removed_new_pair"
RESTORED_PAIR: Final = "restored_pair"
RESTORED_PART_ENTRY: Final = "restored_part_entry"
KEPT_NEW_MATERIAL: Final = "kept_new_material"
KEPT_NEW_PART_ENTRY: Final = "kept_new_part_entry"
PARENT_ENTRY_FOR_MISSING_PART: Final = "parent_entry_for_missing_part"

LOGGED_ONLY_ACTIONS: Final = frozenset(
    {KEPT_NEW_MATERIAL, KEPT_NEW_PART_ENTRY, PARENT_ENTRY_FOR_MISSING_PART}
)

type SceneValidator = Callable[..., Mapping[str, Any]]


# ------------------------------------------------------------------------------------------------ comparison


def _same(left: Any, right: Any) -> bool:
    """JSON-value equality: 1 equals 1.0, True does not equal 1."""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, Sequence) and isinstance(right, Sequence):
        if isinstance(left, (str, bytes)) or isinstance(right, (str, bytes)):
            return left == right
        return len(left) == len(right) and all(
            _same(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


def _pointer(*parts: Any) -> str:
    return "/" + "/".join(str(part) for part in parts)


def _leaf_diffs(path: tuple[Any, ...], child: Any, locked: Any) -> Iterator[tuple[str, Any, Any]]:
    """The leaves under ``path`` where the child differs from the locked value."""
    if isinstance(child, Mapping) and isinstance(locked, Mapping):
        for key in sorted(set(child) | set(locked), key=str):
            yield from _leaf_diffs((*path, key), child.get(key, ABSENT), locked.get(key, ABSENT))
    elif not _same(child, locked):
        yield _pointer(*path), copy.deepcopy(child), copy.deepcopy(locked)


class _Log:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, path: str, child_value: Any, locked_value: Any, action: str) -> None:
        self.items.append(
            {
                "path": path,
                "child_value": copy.deepcopy(child_value),
                "locked_value": copy.deepcopy(locked_value),
                "action": action,
            }
        )

    def revert(
        self, path: tuple[Any, ...], child: Any, locked: Any, action: str = REVERTED
    ) -> None:
        for leaf_path, child_value, locked_value in _leaf_diffs(path, child, locked):
            self.add(leaf_path, child_value, locked_value, action)


# ------------------------------------------------------------------------------------------------ the rules


def _lock_materials(parent: Mapping[str, Any], child: dict[str, Any], log: _Log) -> None:
    parent_table, child_table = parent.get("materials"), child.get("materials")
    if not isinstance(parent_table, Mapping) or not isinstance(child_table, Mapping):
        return
    locked: dict[str, Any] = {}
    for material_id, entry in child_table.items():
        if material_id in parent_table:
            locked[material_id] = copy.deepcopy(parent_table[material_id])
            log.revert(("materials", material_id), entry, parent_table[material_id])
        else:
            locked[material_id] = entry
            log.add(_pointer("materials", material_id), entry, ABSENT, KEPT_NEW_MATERIAL)
    for material_id, entry in parent_table.items():
        if material_id not in child_table:
            locked[material_id] = copy.deepcopy(entry)
            log.add(_pointer("materials", material_id), ABSENT, entry, RESTORED_MATERIAL)
    child["materials"] = locked


def _pair_key(entry: Mapping[str, Any]) -> frozenset[str]:
    return frozenset({str(entry.get("material_a")), str(entry.get("material_b"))})


def _pair_path(entry: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        "material_pairs",
        "+".join(sorted([str(entry.get("material_a")), str(entry.get("material_b"))])),
    )


def _canonical_pair(entry: Mapping[str, Any]) -> dict[str, Any]:
    ordered = dict(entry)
    if str(entry.get("material_a")) > str(entry.get("material_b")):
        ordered["material_a"], ordered["material_b"] = (
            entry.get("material_b"),
            entry.get("material_a"),
        )
    return ordered


def _lock_pairs(parent: Mapping[str, Any], child: dict[str, Any], log: _Log) -> None:
    parent_list, child_list = parent.get("material_pairs"), child.get("material_pairs")
    if not isinstance(parent_list, list) or not isinstance(child_list, list):
        return
    parent_by_key = {_pair_key(entry): entry for entry in parent_list}
    seen: set[frozenset[str]] = set()
    locked: list[Any] = []
    for entry in child_list:
        key = _pair_key(entry)
        if key not in parent_by_key:
            log.add(_pointer(*_pair_path(entry)), entry, ABSENT, REMOVED_NEW_PAIR)
            continue
        seen.add(key)
        original = parent_by_key[key]
        if _same(_canonical_pair(entry), _canonical_pair(original)):
            locked.append(
                entry
            )  # same pair, same numbers: written the other way round is not a change
            continue
        # reported on the sorted (a, b) form, so writing the pair the other way round is not a deviation
        log.revert(_pair_path(entry), _canonical_pair(entry), _canonical_pair(original))
        locked.append(copy.deepcopy(original))
    for entry in parent_list:
        if _pair_key(entry) not in seen:
            log.add(_pointer(*_pair_path(entry)), ABSENT, entry, RESTORED_PAIR)
            locked.append(copy.deepcopy(entry))
    child["material_pairs"] = locked


def _part_key(entry: Mapping[str, Any]) -> tuple[str, str]:
    return str(entry.get("body_id")), str(entry.get("part_id"))


def _lock_part_table(
    table: str, parent: Mapping[str, Any], child: dict[str, Any], log: _Log
) -> None:
    parent_list, child_list = parent.get(table), child.get(table)
    if not isinstance(parent_list, list) or not isinstance(child_list, list):
        return
    child_bodies = {
        str(body.get("body_id")) for body in child.get("bodies") or () if isinstance(body, Mapping)
    }
    # a part exists in the child while either table still names it
    child_parts = {
        _part_key(entry)
        for name in ("part_materials", "part_collisions")
        for entry in child.get(name) or ()
        if isinstance(entry, Mapping)
    }
    parent_by_key = {_part_key(entry): entry for entry in parent_list}
    seen: set[tuple[str, str]] = set()
    locked: list[Any] = []
    for entry in child_list:
        key = _part_key(entry)
        if key in parent_by_key:
            seen.add(key)
            log.revert((table, *key), entry, parent_by_key[key])
            locked.append(copy.deepcopy(parent_by_key[key]))
        else:
            locked.append(entry)
            log.add(_pointer(table, *key), entry, ABSENT, KEPT_NEW_PART_ENTRY)
    for entry in parent_list:
        key = _part_key(entry)
        if key in seen:
            continue
        if key[0] in child_bodies and key in child_parts:
            locked.append(copy.deepcopy(entry))
            log.add(_pointer(table, *key), ABSENT, entry, RESTORED_PART_ENTRY)
        else:
            log.add(_pointer(table, *key), ABSENT, entry, PARENT_ENTRY_FOR_MISSING_PART)
    child[table] = locked


def _lock_body_mass(parent: Mapping[str, Any], child: dict[str, Any], log: _Log) -> None:
    parent_bodies = {
        str(body.get("body_id")): body
        for body in parent.get("bodies") or ()
        if isinstance(body, Mapping)
    }
    for body in child.get("bodies") or ():
        if not isinstance(body, dict) or str(body.get("body_id")) not in parent_bodies:
            continue
        original = parent_bodies[str(body["body_id"])].get("mass_kg", ABSENT)
        current = body.get("mass_kg", ABSENT)
        if _same(current, original):
            continue
        log.revert(("bodies", body["body_id"], "mass_kg"), current, original)
        if original == ABSENT:
            body.pop("mass_kg", None)
        else:
            body["mass_kg"] = original


def _lock_block(name: str, parent: Mapping[str, Any], child: dict[str, Any], log: _Log) -> None:
    """The whole block is the parent's; if the parent has none the child may not have one either."""
    original = parent.get(name, ABSENT)
    current = child.get(name, ABSENT)
    if _same(current, original):
        return
    log.revert((name,), current, original)
    if original == ABSENT:
        child.pop(name, None)
    else:
        child[name] = copy.deepcopy(original)


def _payload_mass(robot: Any) -> Any:
    payload = robot.get("payload") if isinstance(robot, Mapping) else None
    return payload.get("mass_kg", ABSENT) if isinstance(payload, Mapping) else ABSENT


def _lock_payload_mass(parent: Mapping[str, Any], child: dict[str, Any], log: _Log) -> None:
    parent_robots = (parent.get("base_scene") or {}).get("robots")
    child_base = child.get("base_scene")
    child_robots = child_base.get("robots") if isinstance(child_base, Mapping) else None
    if not isinstance(parent_robots, Mapping) or not isinstance(child_robots, dict):
        return
    for robot_id, robot in child_robots.items():
        if robot_id not in parent_robots or not isinstance(robot, dict):
            continue
        original, current = _payload_mass(parent_robots[robot_id]), _payload_mass(robot)
        if _same(current, original):
            continue
        path = ("base_scene", "robots", robot_id, "payload", "mass_kg")
        log.revert(path, current, original)
        if original == ABSENT:
            robot["payload"].pop("mass_kg", None)
        elif isinstance(robot.get("payload"), dict):
            robot["payload"]["mass_kg"] = original
        else:
            robot["payload"] = {"mass_kg": original}


@dataclass(frozen=True)
class LockResult:
    scene: dict[str, Any]
    deviations: list[dict[str, Any]] = field(default_factory=list)

    @property
    def reverted(self) -> bool:
        """True when the lock changed the scene (a logged-only deviation leaves it as the child wrote it)."""
        return any(d["action"] not in LOGGED_ONLY_ACTIONS for d in self.deviations)


def lock_physics(parent_scene: Mapping[str, Any], child_scene: Mapping[str, Any]) -> LockResult:
    """The child scene with every locked physics parameter put back to the parent's value."""
    scene = copy.deepcopy(dict(child_scene))
    log = _Log()
    _lock_materials(parent_scene, scene, log)
    _lock_pairs(parent_scene, scene, log)
    _lock_part_table("part_materials", parent_scene, scene, log)
    _lock_part_table("part_collisions", parent_scene, scene, log)
    _lock_body_mass(parent_scene, scene, log)
    for block in ("stepping", "buoyancy", "stabiliser"):
        _lock_block(block, parent_scene, scene, log)
    _lock_payload_mass(parent_scene, scene, log)
    return LockResult(scene=scene, deviations=log.items)


# ------------------------------------------------------------------------------------------------ the out-dir marker


class PhysicsLockMarkerError(ValueError):
    """The out directory and the ``--physics-lock`` flag disagree; nothing may run."""


def _holds_results(out: Path) -> bool:
    runs = out / "runs"
    return (out / "ledger.jsonl").exists() or (runs.is_dir() and any(runs.iterdir()))


def claim_out_dir(out: Path, enabled: bool) -> None:
    """Keep one experiment condition per out directory (benchmark and site matrices).

    With ``enabled`` the directory gets ``physics_lock.json`` (new directory) or must already carry a valid one;
    a directory that already holds a ledger or run records but no marker would mix unlocked and locked cells.
    Without ``enabled`` a directory with the marker is refused (it would resume a locked experiment unlocked);
    a directory without one is left alone and nothing is written.
    """
    marker = out / MARKER_NAME
    if not enabled:
        if marker.exists():
            raise PhysicsLockMarkerError(
                f"{out} is a physics-locked experiment ({MARKER_NAME} exists): "
                "resume it with --physics-lock, or use a new --out"
            )
        return
    if marker.exists():
        try:
            document = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PhysicsLockMarkerError(f"{marker} is unreadable: {exc}") from exc
        if (
            not isinstance(document, dict)
            or document.get("schema_version") != MARKER_SCHEMA_VERSION
            or document.get("physics_lock") is not True
        ):
            raise PhysicsLockMarkerError(f"{marker} does not say physics_lock true")
        return
    if _holds_results(out):
        raise PhysicsLockMarkerError(
            f"{out} already holds a ledger or run records but no {MARKER_NAME}: "
            "--physics-lock would mix unlocked and locked cells; use a new --out"
        )
    out.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": MARKER_SCHEMA_VERSION,
        "physics_lock": True,
        "locked_fields": list(LOCKED_FIELDS),
        "written_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    with marker.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(document, indent=2, sort_keys=True) + "\n")


# ------------------------------------------------------------------------------------------------ the wrapper


@dataclass
class PhysicsLockedEvolver:
    """An ``Evolver`` that hands back the inner evolver's child with its physics parameters put back."""

    inner: Evolver
    log_path: Path
    run_label: str
    validator: SceneValidator = validate_scene_with_grammar

    def evolve(
        self,
        task: Task,
        goal: Mapping[str, Any],
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        produced = self.inner.evolve(task, goal, parent, execution, memory_block=memory_block)
        child = produced.candidate
        locked = lock_physics(parent.scene, child.scene)
        if not locked.reverted:
            # nothing was put back: the child is exactly what the evolver returned, already validated
            self._log(parent, child, child.candidate_id, locked, refused=False)
            return produced
        try:
            scene = dict(self.validator(locked.scene, goal))
        except Exception as exc:
            self._log(parent, child, None, locked, refused=True)
            refusal = ModelRefusal(
                f"{REFUSAL_PREFIX} the scene with its physics put back is invalid: "
                f"{type(exc).__name__}: {str(exc)[:500]}"
            )
            vars(refusal)["cost"] = produced.cost  # the calls were made and are paid for
            raise refusal from exc
        after = candidate_id(scene, parent)
        self._log(parent, child, after, locked, refused=False)
        return RoleOutput(
            candidate=Candidate(
                candidate_id=after,
                scene=scene,
                parent_id=child.parent_id,
                round=child.round,
            ),
            cost=produced.cost,
        )

    def _log(
        self,
        parent: Candidate,
        child: Candidate,
        after: str | None,
        locked: LockResult,
        *,
        refused: bool,
    ) -> None:
        line = {
            "schema_version": SCHEMA_VERSION,
            "run_label": self.run_label,
            "parent_id": parent.candidate_id,
            "child_id_before": child.candidate_id,
            "child_id_after": after,
            "round": child.round,
            "locked_fields": list(LOCKED_FIELDS),
            "deviations": locked.deviations,
            "refused": refused,
        }
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")


__all__ = [
    "ABSENT",
    "LOCKED_FIELDS",
    "LOGGED_ONLY_ACTIONS",
    "MARKER_NAME",
    "MARKER_SCHEMA_VERSION",
    "REFUSAL_PREFIX",
    "SCHEMA_VERSION",
    "LockResult",
    "PhysicsLockMarkerError",
    "PhysicsLockedEvolver",
    "claim_out_dir",
    "lock_physics",
]
