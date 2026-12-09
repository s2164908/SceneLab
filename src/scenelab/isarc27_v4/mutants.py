"""Apply registered mutation operators to reference scenes (WP1 mutant generator).

An operator file (``isarc27-wp1-operators/v1``) lists operators; each holds ``edits`` (RFC 6901 pointers with the
``key=value`` list selector of ``scenelab.verify_v3.truth.resolve_pointer``), the ``bases`` it is applied to and
the ``placements`` it is applied in.  An edit may have ``scene_path: null`` (a goal-only edit; then ``goal_path``
is required): under ``goal_and_scene`` it is applied to the goal, under ``scene_only`` it is skipped and counted in
the row's ``skipped_goal_only_edits``.  ``generate`` builds every (operator, base, placement) mutant off the
reference scene of the base task, recomputes the goal hash, runs the contract-layer pre-check and writes the
mutants plus a manifest.  Nothing here starts Unity or calls a model.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.isarc27_v4.contract import contract_verdict
from scenelab.isarc27_v4.provenance import provenance
from scenelab.paths import repo_root
from scenelab.stage31.core import Task
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.truth import resolve_pointer

OPERATORS_SCHEMA = "isarc27-wp1-operators/v1"
MANIFEST_SCHEMA = "isarc27-wp1-mutants/v1"
OPS = ("set", "scale", "delete", "append")
PLACEMENTS = ("scene_only", "goal_and_scene")
GROUND_TRUTHS = ("wrong", "equivalent")
STATUS_GENERATED = "generated"
STATUS_NOT_APPLICABLE = "not_applicable"
# goal_and_scene of an operator none of whose edits touches the goal: the same bytes as its scene_only twin.
STATUS_DUPLICATE = "duplicate_of_scene_only"
# scene_only of an operator all of whose edits are goal-only: there is no scene edit to make, so no files.
STATUS_NO_SCENE_EDIT = "no_scene_edit"
# Task sets a mutant base may come from.  MEV never runs before the comparison.
STAGE31_SETS = ("C", "D", "D-fail", "MEV-dev")
SITE_SETS = ("site", "site-dev")
REFUSED_SETS = frozenset({"MEV"})
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class MevRefused(SystemExit):
    """Raised when asked to build a mutant off an MEV task."""


class OperatorFileError(ValueError):
    """The operator file does not follow ``isarc27-wp1-operators/v1``."""


class NotApplicable(Exception):
    """An edit's path does not resolve (or does not fit the operation) on this document."""


# ---------------------------------------------------------------------------------------------- pointer edits


def _tokens(pointer: str) -> tuple[str, ...]:
    # The token rules of ``verify_v3.truth._pointer_tokens`` (~1 -> "/", ~0 -> "~").
    if pointer == "":
        return ()
    if not pointer.startswith("/"):
        raise NotApplicable(f"not a JSON pointer: {pointer!r}")
    return tuple(token.replace("~1", "/").replace("~0", "~") for token in pointer[1:].split("/"))


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_list(value: Any) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def _slot(document: Any, pointer: str) -> tuple[Any, Any]:
    """The (container, key) a pointer names in ``document``: a dict key or a list index.

    Raises ``NotApplicable`` when the pointer does not resolve; the selector rules are those of
    ``resolve_pointer`` (the first list item whose ``key`` equals ``value``)."""
    tokens = _tokens(pointer)
    if not tokens:
        raise NotApplicable("an edit cannot target the document root")
    found, _ = resolve_pointer(document, pointer)
    if not found:
        raise NotApplicable(f"path does not resolve: {pointer}")
    parent_pointer = "/" + "/".join(pointer[1:].split("/")[:-1]) if len(tokens) > 1 else ""
    _, container = resolve_pointer(document, parent_pointer)
    token = tokens[-1]
    if isinstance(container, Mapping):
        return container, token
    if "=" in token:
        key, _, wanted = token.partition("=")
        for index, item in enumerate(container):
            if isinstance(item, Mapping) and str(item.get(key)) == wanted:
                return container, index
        raise NotApplicable(f"path does not resolve: {pointer}")
    return container, int(token)


def _scaled(current: float, factor: float) -> float:
    scaled = current * factor
    if not math.isfinite(scaled):
        raise NotApplicable(f"scaling {current!r} by {factor!r} is not finite")
    return scaled


def apply_edit(document: Any, pointer: str, op: str, value: Any = None) -> None:
    """Apply one edit to ``document`` in place.  Raises ``NotApplicable`` and leaves it unchanged then."""
    container, key = _slot(document, pointer)
    if op == "set":
        container[key] = copy.deepcopy(value)
    elif op == "scale":
        current = container[key]
        if not _is_number(value):
            raise NotApplicable(f"scale factor is not a number: {value!r}")
        if _is_number(current):
            container[key] = _scaled(current, value)
        elif isinstance(current, list) and current and all(_is_number(x) for x in current):
            # a list of numbers (e.g. size_m [x, y, z]): every element is multiplied; all or nothing
            container[key] = [_scaled(x, value) for x in current]
        else:
            raise NotApplicable(
                f"cannot scale a non-number (or a list with a non-number) at {pointer}"
            )
    elif op == "delete":
        del container[key]
    elif op == "append":
        if not isinstance(container[key], list):
            raise NotApplicable(f"cannot append to a non-list at {pointer}")
        container[key].append(copy.deepcopy(value))
    else:
        raise ValueError(f"unknown op {op!r}")


# ------------------------------------------------------------------------------------------------ operator file


@dataclass(frozen=True)
class Edit:
    scene_path: str | None
    goal_path: str | None
    op: str
    value: Any = None


@dataclass(frozen=True)
class Operator:
    operator_id: str
    failure_class: str
    description: str
    bases: tuple[str, ...]
    placements: tuple[str, ...]
    ground_truth: str
    edits: tuple[Edit, ...]


def _need(mapping: Mapping[str, Any], key: str, kind: type | tuple[type, ...], where: str) -> Any:
    value = mapping.get(key)
    if not isinstance(value, kind) or isinstance(value, bool):
        raise OperatorFileError(f"{where}: {key!r} is missing or has the wrong type")
    return value


def _parse_edit(raw: Any, where: str) -> Edit:
    if not isinstance(raw, Mapping):
        raise OperatorFileError(f"{where}: an edit must be an object")
    if "scene_path" not in raw:
        raise OperatorFileError(f"{where}: 'scene_path' is missing (use null for a goal-only edit)")
    scene_path = raw["scene_path"]
    if scene_path is not None and not isinstance(scene_path, str):
        raise OperatorFileError(f"{where}: 'scene_path' must be a string or null")
    goal_path = raw.get("goal_path")
    if goal_path is not None and not isinstance(goal_path, str):
        raise OperatorFileError(f"{where}: 'goal_path' must be a string or null")
    if scene_path is None and goal_path is None:
        raise OperatorFileError(f"{where}: 'scene_path' and 'goal_path' are both null")
    for pointer in (scene_path, goal_path):
        if pointer is not None and not pointer.startswith("/"):
            raise OperatorFileError(f"{where}: not a JSON pointer: {pointer!r}")
    op = raw.get("op")
    if op not in OPS:
        raise OperatorFileError(f"{where}: 'op' must be one of {list(OPS)}")
    if op in ("set", "scale", "append") and "value" not in raw:
        raise OperatorFileError(f"{where}: op {op!r} needs a 'value'")
    if op == "scale" and not _is_number(raw["value"]):
        raise OperatorFileError(f"{where}: a scale 'value' must be a number")
    return Edit(scene_path, goal_path, op, raw.get("value"))


def _parse_operator(raw: Any, index: int) -> Operator:
    where = f"operators[{index}]"
    if not isinstance(raw, Mapping):
        raise OperatorFileError(f"{where}: an operator must be an object")
    operator_id = _need(raw, "operator_id", str, where)
    if not _ID.match(operator_id) or "__" in operator_id:
        raise OperatorFileError(
            f"{where}: operator_id {operator_id!r} must match [A-Za-z0-9][A-Za-z0-9_-]* and not contain '__'"
        )
    where = f"operator {operator_id}"
    bases = _need(raw, "bases", list, where)
    placements = _need(raw, "placements", list, where)
    edits = _need(raw, "edits", list, where)
    if (
        not bases
        or not all(isinstance(b, str) and b for b in bases)
        or len(set(bases)) != len(bases)
    ):
        raise OperatorFileError(f"{where}: 'bases' must be a non-empty list of distinct task ids")
    if (
        not placements
        or any(p not in PLACEMENTS for p in placements)
        or len(set(placements)) != len(placements)
    ):
        raise OperatorFileError(f"{where}: 'placements' must be distinct, from {list(PLACEMENTS)}")
    ground_truth = raw.get("ground_truth")
    if ground_truth not in GROUND_TRUTHS:
        raise OperatorFileError(f"{where}: 'ground_truth' must be one of {list(GROUND_TRUTHS)}")
    if not edits:
        raise OperatorFileError(f"{where}: 'edits' must not be empty")
    description = raw.get("description", "")
    if not isinstance(description, str):
        raise OperatorFileError(f"{where}: 'description' must be a string")
    return Operator(
        operator_id=operator_id,
        failure_class=_need(raw, "failure_class", str, where),
        description=description,
        bases=tuple(bases),
        placements=tuple(placements),
        ground_truth=ground_truth,
        edits=tuple(_parse_edit(e, f"{where} edits[{i}]") for i, e in enumerate(edits)),
    )


def parse_operators(raw: Any) -> list[Operator]:
    if not isinstance(raw, Mapping) or raw.get("schema_version") != OPERATORS_SCHEMA:
        raise OperatorFileError(f"schema_version must be {OPERATORS_SCHEMA!r}")
    items = raw.get("operators")
    if not isinstance(items, list) or not items:
        raise OperatorFileError("'operators' must be a non-empty list")
    operators = [_parse_operator(item, index) for index, item in enumerate(items)]
    ids = [op.operator_id for op in operators]
    if len(set(ids)) != len(ids):
        raise OperatorFileError("operator_id values must be unique")
    return operators


# ------------------------------------------------------------------------------------------------------ bases


def find_task(base_id: str) -> Task:
    """The public task with this id (C, D, D-fail, MEV-dev, site, site-dev); an MEV task id is refused."""
    root = repo_root()
    paths = [root / "benchmarks" / "stage31" / f"{name}.json" for name in STAGE31_SETS]
    paths += [root / "benchmarks" / "isarc27" / f"{name}.json" for name in SITE_SETS]
    found: Task | None = None
    for path in paths:
        if path.is_file():
            for spec in load_task_set(path).tasks:
                if spec.task_id == base_id:
                    found = spec.to_task()
    if found is not None:
        return found
    mev = root / "benchmarks" / "stage31" / "MEV.json"
    if mev.is_file() and base_id in {s.task_id for s in load_task_set(mev).tasks}:
        raise MevRefused(
            f"refusing to touch MEV: base {base_id!r} never runs before the comparison"
        )
    raise SystemExit(f"no usable base task has id {base_id!r}")


def load_base(base_id: str) -> tuple[Task, dict[str, Any], dict[str, Any]]:
    task = find_task(base_id)
    built = build_reference(task)
    return task, built["scene"], built["goal"]


# -------------------------------------------------------------------------------------------------- generation


def mutant_id_of(operator_id: str, base: str, placement: str) -> str:
    return f"{operator_id}__{base}__{placement}"


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def build_mutant(
    operator: Operator, placement: str, scene: Mapping[str, Any], goal: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply the operator's edits to copies of ``scene`` / ``goal``; raises ``NotApplicable`` (with the reason)."""
    new_scene, new_goal = copy.deepcopy(dict(scene)), copy.deepcopy(dict(goal))
    for index, edit in enumerate(operator.edits):
        try:
            if edit.scene_path is not None:  # a goal-only edit leaves the scene alone
                apply_edit(new_scene, edit.scene_path, edit.op, edit.value)
            if placement == "goal_and_scene" and edit.goal_path is not None:
                apply_edit(new_goal, edit.goal_path, edit.op, edit.value)
        except NotApplicable as exc:
            raise NotApplicable(f"edit {index}: {exc}") from exc
    new_scene["goal_sha256"] = hash_json(new_goal)
    return new_scene, new_goal


def plan_mutants(
    operators: Iterable[Operator], bases: Mapping[str, tuple[Task, dict[str, Any], dict[str, Any]]]
) -> tuple[list[dict[str, Any]], dict[str, tuple[dict[str, Any], dict[str, Any]]]]:
    """Manifest rows (sorted by mutant_id) and the (scene, goal) of each generated mutant."""
    rows: list[dict[str, Any]] = []
    payloads: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for operator in operators:
        goal_only = sum(1 for edit in operator.edits if edit.scene_path is None)
        for base_id in operator.bases:
            task, scene, goal = bases[base_id]
            for placement in operator.placements:
                mutant_id = mutant_id_of(operator.operator_id, base_id, placement)
                row: dict[str, Any] = {
                    "mutant_id": mutant_id,
                    "operator_id": operator.operator_id,
                    "failure_class": operator.failure_class,
                    "base_task_id": base_id,
                    "capability": task.capability,
                    "placement": placement,
                    "ground_truth": operator.ground_truth,
                    "skipped_goal_only_edits": goal_only if placement == "scene_only" else 0,
                }
                if placement == "scene_only" and goal_only == len(operator.edits):
                    row.update(
                        status=STATUS_NO_SCENE_EDIT,
                        reason=(
                            f"no_scene_edit: all {goal_only} edit(s) are goal-only (scene_path null), "
                            "so there is nothing to change in a scene_only mutant"
                        ),
                        scene_sha256=None,
                        goal_sha256=None,
                        candidate_id=None,
                        contract={"rejected": None, "error": None},
                    )
                    rows.append(row)
                    continue
                try:
                    new_scene, new_goal = build_mutant(operator, placement, scene, goal)
                except NotApplicable as exc:
                    row.update(
                        status=STATUS_NOT_APPLICABLE,
                        reason=str(exc),
                        scene_sha256=None,
                        goal_sha256=None,
                        candidate_id=None,
                        contract={"rejected": None, "error": None},
                    )
                else:
                    if placement == "goal_and_scene" and all(
                        edit.goal_path is None for edit in operator.edits
                    ):
                        twin = mutant_id_of(operator.operator_id, base_id, "scene_only")
                        row.update(
                            status=STATUS_DUPLICATE,
                            reason=(
                                f"duplicate_of:{twin}: every edit has goal_path null, so the goal is "
                                "untouched and this equals the scene_only mutant"
                            ),
                            scene_sha256=None,
                            goal_sha256=None,
                            candidate_id=None,
                            contract={"rejected": None, "error": None},
                        )
                        rows.append(row)
                        continue
                    row.update(
                        status=STATUS_GENERATED,
                        reason=None,
                        scene_sha256=hash_json(new_scene),
                        goal_sha256=hash_json(new_goal),
                        candidate_id=candidate_id(new_scene),
                        contract=contract_verdict(new_scene, new_goal),
                    )
                    payloads[mutant_id] = (new_scene, new_goal)
                rows.append(row)
    rows.sort(key=lambda r: r["mutant_id"])
    return rows, payloads


def generate(
    operators_path: Path,
    out_dir: Path,
    only: Sequence[str] | None = None,
    *,
    script: str | Path = __file__,
    base_loader: Any = load_base,
) -> dict[str, Any]:
    """Write ``<out_dir>/<mutant_id>/{scene,goal}.json`` and ``<out_dir>/manifest.json``; returns the manifest.

    Refuses an existing ``out_dir``.  Everything is built before anything is written, so a bad operator file,
    an unknown or MEV base, or an unknown ``--only`` id leaves no output behind."""
    if out_dir.exists():
        raise SystemExit(f"refusing to overwrite: --out {out_dir} already exists")
    data = operators_path.read_bytes()
    try:
        operators = parse_operators(loads_strict(data))
    except OperatorFileError as exc:
        raise SystemExit(f"bad operator file {operators_path}: {exc}") from exc
    if only:
        unknown = sorted(set(only) - {op.operator_id for op in operators})
        if unknown:
            raise SystemExit(f"--only names no operator in the file: {unknown}")
        operators = [op for op in operators if op.operator_id in set(only)]
    wanted = sorted({base for op in operators for base in op.bases})
    for base_id in wanted:  # refuse MEV and unknown ids before building anything
        find_task(base_id)
    bases = {base_id: base_loader(base_id) for base_id in wanted}
    rows, payloads = plan_mutants(operators, bases)
    manifest = {
        "schema_version": MANIFEST_SCHEMA,
        "source": {
            **provenance(script),
            "operators_file": str(operators_path.resolve()),
            "operators_sha256": hashlib.sha256(data).hexdigest(),
            "only": sorted(only) if only else None,
        },
        "rows": rows,
    }
    out_dir.mkdir(parents=True)
    for mutant_id, (scene, goal) in sorted(payloads.items()):
        directory = out_dir / mutant_id
        directory.mkdir()
        (directory / "scene.json").write_text(_json_text(scene), encoding="utf-8")
        (directory / "goal.json").write_text(_json_text(goal), encoding="utf-8")
    (out_dir / "manifest.json").write_text(_json_text(manifest), encoding="utf-8")
    return manifest
