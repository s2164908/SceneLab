#!/usr/bin/env python3
"""Run given (scene, goal) items through the production Unity executor and verifier, and record the verdicts.

The runner of the v4-frozen track (WP1 mutants, WP11 mass sweep, Lane F scenes).  It is the scene-file form of
``scripts/stage31_reference_run.py``: the executor is built as ``mass_test.py`` built it (production
``make_verifier()``, shader cache off, episode PlayMode filter, EditMode skipped, infrastructure watchdogs from
``InfraPolicy.load()``).  No model is called.  Run it under the worker lock: it starts Unity.

    .venv/bin/python scripts/v4_run_scene.py --items ITEMS.json --out NEW_DIR \
        --expect-runtime-lock-sha256 SHA [--resume] [--only ITEM_ID ...]
    .venv/bin/python scripts/v4_run_scene.py --mutants MUTANT_DIR --seeds 11 22 33 --launches 1 --out ...

``--items`` is ``isarc27-v4-run-items/v1``: ``{"items": [{"item_id", "task_id", "scene_path", "goal_path",
"seeds", "launches_per_seed" (1), "skip_contract" (false), "meta" ({}), "control_scene_path" (absent)}]}``;
relative paths are taken from the items file's directory.  ``--mutants`` reads the ``manifest.json`` written by
``scripts/v4_mutants.py`` (rows with status ``generated``; a mutant never has a ``control_scene_path``).

``control_scene_path`` names a hand-written control scene for a capability >= 5 task: the executor runs it as the
launch's control episode instead of deriving one.  The item's ``meta.control_scene_sha256`` (when given) must match
it, it must be a valid V3 scene already in the executor's normal form, and every row and item summary records its
sha256 (``--resume`` supersedes rows of another control).  An item without it runs, and is recorded, exactly as
before.

Before any launch it refuses unless ``git status --porcelain -- UnityProjectV3`` is empty and the sha256 of
``config/runtime.v3.lock.json`` equals ``--expect-runtime-lock-sha256``.  It also refuses when the checkout
cannot be identified (a git field of the provenance is missing) or ``src`` / ``scripts`` / ``config`` /
``UnityProjectV3`` have uncommitted changes, and ``--resume`` requires the same git HEAD as the earlier
``results.json``.  Both preconditions on the Unity project and the lock are checked again before EVERY launch; a
change stops the run (results written, exit 4).  ``--resume`` refuses a ``results.json`` without ``verdict_rule`` "v2-predicates" (written under an older
no-verdict rule: start a fresh ``--out``).  ``--resume`` with ``--only`` writes the other items' entries and
rows back unchanged.  Unless an item skips it, the contract
layer judges the (scene, goal) first; a rejected item is recorded (``contract_rejected``) and not executed, and a
contract check that itself fails is recorded (``contract_error``) and not executed either.

Evidence of launch ``l`` of seed ``s`` of an item goes to ``<out>/<item_id>/s<s>-l<l>/``; that directory must not
exist (the run refuses to start if one does, and keeps a failed first attempt beside the retry as
``...-attempt1-<reason>``).  ``<out>/results.json`` (``isarc27-v4-run-results/v1``) is rewritten after every
launch.  Every row records the scene, goal and candidate hashes it launched.  A launch that ended without a verdict
(``errored``: infrastructure failure after the retry, an exception, a suite that exited non-zero, a verification
with no predicate verdicts at all) has ``passed: null`` and is neither a pass nor a failure: an item's ``majority_pass`` is computed over its
verdict launches and is null until every planned launch has one.  ``--resume`` keeps the rows that still count and
skips them; errored rows, rows whose scene/goal/candidate hashes differ from the current item and rows of launches
that are no longer planned move to the item's ``superseded`` list (evidence of a launch that runs again is renamed
``<dir>-errored-<n>`` or ``<dir>-superseded-<n>``, never deleted or reused).  Contract checking is skipped per item
only (``skip_contract`` in the items file); a mutants manifest never skips it.  ``--validate-only`` builds the items,
checks the contract and the preconditions, prints the plan and launches nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.contracts.v3.validate import validate_root
from scenelab.isarc27_v4 import mutants as mutants_lib
from scenelab.isarc27_v4.contract import contract_verdict, describe
from scenelab.isarc27_v4.provenance import provenance
from scenelab.isarc27_v4.verdict import VERDICT_RULE, has_no_verdict
from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate, Task
from scenelab.stage31.execute import InfraExecutionError
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.scene_factory import stable_scene

ITEMS_SCHEMA = "isarc27-v4-run-items/v1"
RESULTS_SCHEMA = "isarc27-v4-run-results/v1"
RESULTS_NAME = "results.json"
PURPOSE = "hazard"
# Infrastructure reasons that get one automatic re-run of the same launch (as execute_with_one_retry in
# stage31_reference_run.py): a Unity editor that hangs while re-opening the project is ~0.2 % of launches.
RETRY_ONCE = ("suite_timeout", "unity_crash")
SATURATION = 0.98
TORQUE_PREFIXES = ("arm_", "finger_")
METRIC_KEYS = ("pick_place_phase", "arm_target_reachable")
STATUS_READY = "ready"
STATUS_CONTRACT_REJECTED = "contract_rejected"
STATUS_CONTRACT_ERROR = "contract_error"
UNITY_PROJECT = "UnityProjectV3"
RUNTIME_LOCK = Path("config") / "runtime.v3.lock.json"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
ITEM_KEYS = frozenset(
    {
        "item_id",
        "task_id",
        "scene_path",
        "goal_path",
        "seeds",
        "launches_per_seed",
        "skip_contract",
        "meta",
        "control_scene_path",
    }
)


class ItemsError(ValueError):
    """The items file (or the mutants manifest) is not what this runner reads."""


# ------------------------------------------------------------------------------------------------ items


@dataclass(frozen=True)
class Item:
    item_id: str
    task_id: str
    scene_path: Path
    goal_path: Path
    seeds: tuple[int, ...]
    launches_per_seed: int = 1
    skip_contract: bool = False
    meta: Mapping[str, Any] = field(default_factory=dict)
    # A hand-written control scene for the launch (capability >= 5); None: the executor derives the control.
    control_scene_path: Path | None = None

    @property
    def planned(self) -> int:
        return len(self.seeds) * self.launches_per_seed

    def launches(self) -> list[tuple[int, int]]:
        return [(s, n) for s in self.seeds for n in range(1, self.launches_per_seed + 1)]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_seeds(seeds: Any, where: str) -> tuple[int, ...]:
    if not isinstance(seeds, list) or not seeds or not all(_is_int(s) for s in seeds):
        raise ItemsError(f"{where}: 'seeds' must be a non-empty list of integers")
    if len(set(seeds)) != len(seeds):
        raise ItemsError(f"{where}: 'seeds' must be distinct")
    return tuple(seeds)


def _check_launches(value: Any, where: str) -> int:
    if not _is_int(value) or value < 1:
        raise ItemsError(f"{where}: 'launches_per_seed' must be an integer >= 1")
    return int(value)


def _check_id(value: Any, key: str, where: str) -> str:
    if not isinstance(value, str) or not _ID.match(value) or value in {".", ".."}:
        raise ItemsError(f"{where}: {key!r} must match {_ID.pattern} (it names a directory)")
    return value


def parse_items(raw: Any, base_dir: Path) -> list[Item]:
    if not isinstance(raw, dict) or set(raw) - {"schema_version", "items"}:
        raise ItemsError(
            "the items file must be an object with 'items' (and optionally 'schema_version')"
        )
    if raw.get("schema_version", ITEMS_SCHEMA) != ITEMS_SCHEMA:
        raise ItemsError(f"schema_version must be {ITEMS_SCHEMA!r}")
    entries = raw.get("items")
    if not isinstance(entries, list) or not entries:
        raise ItemsError("'items' must be a non-empty list")
    items: list[Item] = []
    for index, entry in enumerate(entries):
        where = f"items[{index}]"
        if not isinstance(entry, dict):
            raise ItemsError(f"{where}: must be an object")
        unknown = sorted(set(entry) - ITEM_KEYS)
        missing = [
            k for k in ("item_id", "task_id", "scene_path", "goal_path", "seeds") if k not in entry
        ]
        if unknown or missing:
            raise ItemsError(f"{where}: unknown keys {unknown}, missing keys {missing}")
        for key in ("task_id", "scene_path", "goal_path"):
            if not isinstance(entry[key], str) or not entry[key]:
                raise ItemsError(f"{where}: {key!r} must be a non-empty string")
        skip = entry.get("skip_contract", False)
        meta = entry.get("meta", {})
        if not isinstance(skip, bool):
            raise ItemsError(f"{where}: 'skip_contract' must be a boolean")
        if not isinstance(meta, dict):
            raise ItemsError(f"{where}: 'meta' must be an object")
        control_path = None
        if "control_scene_path" in entry:
            if not isinstance(entry["control_scene_path"], str) or not entry["control_scene_path"]:
                raise ItemsError(f"{where}: 'control_scene_path' must be a non-empty string")
            control_path = base_dir / entry["control_scene_path"]
        items.append(
            Item(
                item_id=_check_id(entry["item_id"], "item_id", where),
                task_id=entry["task_id"],
                scene_path=base_dir / entry["scene_path"],
                goal_path=base_dir / entry["goal_path"],
                seeds=_check_seeds(entry["seeds"], where),
                launches_per_seed=_check_launches(entry.get("launches_per_seed", 1), where),
                skip_contract=skip,
                meta=meta,
                control_scene_path=control_path,
            )
        )
    _check_unique(items)
    return items


def _check_unique(items: Sequence[Item]) -> None:
    ids = [item.item_id for item in items]
    if len(set(ids)) != len(ids):
        raise ItemsError("item_id values must be unique")


def load_items_file(path: Path) -> list[Item]:
    try:
        raw = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ItemsError(f"cannot read items file {path}: {describe(exc)}") from exc
    return parse_items(raw, path.resolve().parent)


MUTANT_META_KEYS = (
    "operator_id",
    "failure_class",
    "base_task_id",
    "capability",
    "placement",
    "ground_truth",
    "scene_sha256",
    "goal_sha256",
)


def load_mutant_items(
    directory: Path, seeds: Sequence[int], launches_per_seed: int
) -> tuple[list[Item], int]:
    """Items of the ``generated`` rows of ``<directory>/manifest.json``; also the number of rows left out."""
    manifest_path = directory / "manifest.json"
    try:
        manifest = loads_strict(manifest_path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ItemsError(f"cannot read {manifest_path}: {describe(exc)}") from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != mutants_lib.MANIFEST_SCHEMA
    ):
        raise ItemsError(f"{manifest_path} is not {mutants_lib.MANIFEST_SCHEMA}")
    rows = manifest.get("rows")
    if not isinstance(rows, list):
        raise ItemsError(f"{manifest_path}: 'rows' must be a list")
    seeds_t = _check_seeds(list(seeds), "--seeds")
    launches = _check_launches(launches_per_seed, "--launches")
    items: list[Item] = []
    skipped = 0
    for row in rows:
        if not isinstance(row, dict) or "mutant_id" not in row:
            raise ItemsError(f"{manifest_path}: every row needs a mutant_id")
        if row.get("status") != mutants_lib.STATUS_GENERATED:
            skipped += 1
            continue
        mutant_id = _check_id(row["mutant_id"], "mutant_id", manifest_path.name)
        meta = {key: row.get(key) for key in MUTANT_META_KEYS}
        meta["manifest_contract"] = row.get("contract")
        items.append(
            Item(
                item_id=mutant_id,
                task_id=str(row.get("base_task_id")),
                scene_path=directory / mutant_id / "scene.json",
                goal_path=directory / mutant_id / "goal.json",
                seeds=seeds_t,
                launches_per_seed=launches,
                meta=meta,
            )
        )
    if not items:
        raise ItemsError(f"{manifest_path} has no generated mutant")
    _check_unique(items)
    return items, skipped


# -------------------------------------------------------------------------------------------- preparation


@dataclass
class Plan:
    """An item with its scene, goal, task and contract verdict loaded (nothing is launched here)."""

    item: Item
    task: Task | None
    scene: dict[str, Any]
    goal: dict[str, Any]
    candidate: Candidate | None
    contract: dict[str, Any]
    status: str
    control_scene: dict[str, Any] | None = None

    @property
    def runnable(self) -> bool:
        return self.status == STATUS_READY

    @property
    def scene_sha256(self) -> str:
        return hash_json(self.scene)

    @property
    def goal_sha256(self) -> str:
        return hash_json(self.goal)

    @property
    def candidate_id(self) -> str | None:
        return self.candidate.candidate_id if self.candidate else None

    @property
    def control_scene_sha256(self) -> str | None:
        return None if self.control_scene is None else hash_json(self.control_scene)


def find_task(task_id: str) -> Task:
    """The public task with this id (the same sets as the mutant generator; an MEV task is refused)."""
    return mutants_lib.find_task(task_id)


def _load_json_file(path: Path, what: str, item_id: str) -> dict[str, Any]:
    try:
        value = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ItemsError(f"{item_id}: cannot read {what} {path}: {describe(exc)}") from exc
    if not isinstance(value, dict):
        raise ItemsError(f"{item_id}: {what} {path} must hold a JSON object")
    return value


def _load_control(item: Item, task: Task) -> dict[str, Any]:
    """The item's hand-written control scene, checked: its sha256 against ``meta.control_scene_sha256`` (when
    given), the task's capability (>= 5) and the V3 contract without the goal, in the executor's normal form."""
    assert item.control_scene_path is not None
    if task.capability < 5:
        raise ItemsError(
            f"{item.item_id}: a control scene is only for capability >= 5; task {item.task_id} "
            f"is capability {task.capability}"
        )
    control = _load_json_file(item.control_scene_path, "control scene", item.item_id)
    if item.meta.get("control_scene_sha256") not in (None, hash_json(control)):
        raise ItemsError(
            f"{item.item_id}: control scene {item.control_scene_path} does not match "
            "meta.control_scene_sha256"
        )
    try:
        normal = stable_scene(validate_root(control).model_dump(mode="json"))
    except Exception as exc:
        raise ItemsError(
            f"{item.item_id}: control scene {item.control_scene_path} is not a valid V3 scene: "
            f"{describe(exc)}"
        ) from exc
    if normal != control:
        raise ItemsError(
            f"{item.item_id}: control scene {item.control_scene_path} is not in the executor's normal form "
            "(stable_scene(validate_root(scene).model_dump(mode='json'))): its recorded sha256 would not be "
            "the control that runs"
        )
    return control


def prepare(items: Sequence[Item]) -> list[Plan]:
    """Load every item and judge it at the contract layer; raises on an unreadable file or unknown task."""
    tasks: dict[str, Task] = {}
    plans: list[Plan] = []
    for item in items:
        if item.task_id not in tasks:
            tasks[item.task_id] = find_task(item.task_id)
        scene = _load_json_file(item.scene_path, "scene", item.item_id)
        goal = _load_json_file(item.goal_path, "goal", item.item_id)
        expected = {k: item.meta.get(k) for k in ("scene_sha256", "goal_sha256")}
        if expected["scene_sha256"] not in (None, hash_json(scene)) or expected[
            "goal_sha256"
        ] not in (
            None,
            hash_json(goal),
        ):
            raise ItemsError(
                f"{item.item_id}: scene/goal on disk do not match the manifest's sha256"
            )
        control = (
            None if item.control_scene_path is None else _load_control(item, tasks[item.task_id])
        )
        if item.skip_contract:
            contract: dict[str, Any] = {"rejected": None, "error": None, "skipped": True}
            status = STATUS_READY
        else:
            contract = {**contract_verdict(scene, goal), "skipped": False}
            if contract["rejected"] is True:
                status = STATUS_CONTRACT_REJECTED
            elif contract["rejected"] is None:
                status = STATUS_CONTRACT_ERROR
            else:
                status = STATUS_READY
        plans.append(
            Plan(
                item=item,
                task=tasks[item.task_id],
                scene=scene,
                goal=goal,
                candidate=Candidate(candidate_id=candidate_id(scene), scene=scene),
                contract=contract,
                status=status,
                control_scene=control,
            )
        )
    return plans


# ------------------------------------------------------------------------------------------ preconditions


def runtime_lock_sha256() -> str:
    return hashlib.sha256((repo_root() / RUNTIME_LOCK).read_bytes()).hexdigest()


def unity_project_status() -> str:
    """``git status --porcelain -- UnityProjectV3`` of the checkout the executor will launch from."""
    done = subprocess.run(
        ["git", "-C", str(repo_root()), "status", "--porcelain", "--", UNITY_PROJECT],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return done.stdout.strip()


def check_preconditions(expected_lock_sha256: str) -> str:
    """Fail fast (SystemExit) unless the Unity project is clean and the runtime lock is the expected one."""
    expected = expected_lock_sha256.strip().lower()
    if not _SHA256.match(expected):
        raise SystemExit("--expect-runtime-lock-sha256 must be a 64-digit hex sha256")
    try:
        dirty = unity_project_status()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"cannot check {UNITY_PROJECT} with git: {describe(exc)}") from exc
    if dirty:
        raise SystemExit(f"refusing to run: {UNITY_PROJECT} has uncommitted changes:\n{dirty}")
    try:
        actual = runtime_lock_sha256()
    except OSError as exc:
        raise SystemExit(f"cannot read {RUNTIME_LOCK}: {describe(exc)}") from exc
    if actual != expected:
        raise SystemExit(
            f"refusing to run: sha256 of {RUNTIME_LOCK} is {actual}, expected {expected}"
        )
    return actual


GIT_FIELDS = ("git_head", "verify_v3_tree", "scenelab_tree", "config_tree", "repo_root")
EXIT_PRECONDITION_CHANGED = 4


def check_provenance(source: Mapping[str, Any]) -> None:
    """Refuse (SystemExit) unless the code that will judge is fully identified: every git field readable and the
    working tree of ``src`` / ``scripts`` / ``config`` / ``UnityProjectV3`` clean.  A counted run must not record
    a verifier it cannot name."""
    missing = [key for key in GIT_FIELDS if not source.get(key)]
    if source.get("dirty") is None:
        missing.append("dirty")
    if missing:
        raise SystemExit(
            f"refusing to run: cannot identify the code (git failed or a field is missing): {missing}"
        )
    if source["dirty"]:
        raise SystemExit(
            "refusing to run: the working tree has uncommitted changes under src, scripts, config or "
            f"{UNITY_PROJECT} (commit or stash them; a counted run needs a clean checkout)"
        )


def precondition_problem(expected_lock_sha256: str) -> str | None:
    """The reason the run must stop now, or None: the Unity project is dirty or unreadable by git, or the runtime
    lock no longer has the sha256 the run started with.  Checked before every launch."""
    try:
        dirty = unity_project_status()
    except (OSError, subprocess.CalledProcessError) as exc:
        return f"cannot check {UNITY_PROJECT} with git: {describe(exc)}"
    if dirty:
        return f"{UNITY_PROJECT} has uncommitted changes:\n{dirty}"
    try:
        actual = runtime_lock_sha256()
    except OSError as exc:
        return f"cannot read {RUNTIME_LOCK}: {describe(exc)}"
    if actual != expected_lock_sha256:
        return f"sha256 of {RUNTIME_LOCK} changed from {expected_lock_sha256} to {actual}"
    return None


# ------------------------------------------------------------------------------------------------ torque


def torque_summary(path: Path) -> dict[str, Any] | None:
    """Per ``arm_*`` / ``finger_*`` channel of ``actuator_steps.jsonl``: its limit, peak, peak fraction of the
    limit and the number of frames at or above 98 % of the limit.  None when the file is absent; ValueError
    when it is malformed."""
    if not path.is_file():
        return None
    limits: dict[str, Any] = {}
    peak: dict[str, float] = {}
    saturated: dict[str, int] = {}
    frames: dict[str, int] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"{path.name} line {number}: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path.name} line {number}: not an object")
        if row.get("type") == "header":
            found = row.get("limits", {})
            if not isinstance(found, dict):
                raise ValueError(f"{path.name} line {number}: 'limits' is not an object")
            limits = found
        elif row.get("type") == "frame":
            values = row.get("max_abs", {})
            if not isinstance(values, dict):
                raise ValueError(f"{path.name} line {number}: 'max_abs' is not an object")
            for channel, value in values.items():
                if not channel.startswith(TORQUE_PREFIXES):
                    continue
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"{path.name} line {number}: {channel} is not a number")
                magnitude = abs(float(value))
                if not math.isfinite(magnitude):
                    raise ValueError(f"{path.name} line {number}: {channel} is not finite")
                peak[channel] = max(peak.get(channel, 0.0), magnitude)
                frames[channel] = frames.get(channel, 0) + 1
                limit = _limit(limits.get(channel))
                if limit is not None and magnitude >= SATURATION * limit:
                    saturated[channel] = saturated.get(channel, 0) + 1
    summary: dict[str, Any] = {}
    for channel in sorted(peak):
        limit = _limit(limits.get(channel))
        summary[channel] = {
            "limit": limits[channel] if limit is not None else None,
            "peak": round(peak[channel], 4),
            "peak_fraction": round(peak[channel] / limit, 4) if limit is not None else None,
            "frames_ge_98pct": saturated.get(channel, 0),
            "frames": frames[channel],
        }
    return summary


def _limit(value: Any) -> float | None:
    """A channel limit as a float; None when the header gave none (or not a positive number)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
        return None
    return float(value)


# ------------------------------------------------------------------------------------------------ launch


def build_executor() -> Any:
    """The production executor, built as ``mass_test.py`` built it.  Tests replace this function."""
    from scenelab.stage31.execute import UnityV3Executor
    from scenelab.stage31.factory import EPISODE_PLAYMODE_FILTER
    from scenelab.stage31.infra_policy import InfraPolicy
    from scenelab.stage31.verifier import make_verifier

    watchdog = InfraPolicy.load().watchdog
    return UnityV3Executor(
        verifier=make_verifier(),
        lock_mode="auto",
        shader_cache="off",
        load_watchdog_s=watchdog.effective_load_s,
        job_timeout_s=watchdog.effective_job_timeout_s,
        suite_timeout_s=watchdog.effective_suite_timeout_s,
        playmode_filter=EPISODE_PLAYMODE_FILTER,
        skip_editmode=True,
    )


def evidence_dir(out: Path, item_id: str, seed: int, launch: int) -> Path:
    return out / item_id / f"s{seed}-l{launch}"


def set_aside(evidence: Path, label: str) -> Path | None:
    """Rename an evidence directory to ``<dir>-<label>-<n>`` (the first free ``n``); never deletes or overwrites."""
    if not evidence.exists():
        return None
    n = 1
    while (target := evidence.with_name(f"{evidence.name}-{label}-{n}")).exists():
        n += 1
    evidence.rename(target)
    return target


def keep_failed_attempt(evidence: Path, attempt: int, reason: str) -> Path | None:
    """Rename a failed attempt's evidence beside the retry, never onto an existing directory."""
    if not evidence.exists():
        return None
    target = evidence.with_name(f"{evidence.name}-attempt{attempt}-{reason}")
    suffix = 1
    while target.exists():
        suffix += 1
        target = evidence.with_name(f"{evidence.name}-attempt{attempt}-{reason}-{suffix}")
    evidence.rename(target)
    return target


def is_errored(v: Any) -> bool:
    """True when the launch produced no verdict: the verification carries no predicate verdicts (or is the
    placeholder of a suite that exited non-zero).  A verification with predicates is a verdict whatever its
    ``error`` or ``outcome_code`` (a not-placed object is a failing verdict); see ``isarc27_v4.verdict``."""
    return has_no_verdict(v)


def _read_metrics(evidence: Path) -> tuple[dict[str, Any], str | None]:
    path = evidence / "metrics.json"
    if not path.is_file():
        return {}, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {}, describe(exc)
    return (data, None) if isinstance(data, dict) else ({}, "metrics.json is not an object")


def run_launch(executor: Any, plan: Plan, seed: int, launch: int, out: Path) -> dict[str, Any]:
    """Execute one launch (one retry on a retryable infrastructure failure) and return its result row."""
    item = plan.item
    evidence = evidence_dir(out, item.item_id, seed, launch)
    if evidence.exists():
        raise SystemExit(f"refusing to reuse an existing evidence directory: {evidence}")
    row: dict[str, Any] = {
        "item_id": item.item_id,
        "task_id": item.task_id,
        "seed": seed,
        "launch": launch,
        "scene_sha256": plan.scene_sha256,
        "goal_sha256": plan.goal_sha256,
        "candidate_id": plan.candidate_id,
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "evidence": str(evidence),
    }
    extra: dict[str, Any] = {}
    if plan.control_scene is not None:
        row["control_scene_sha256"] = plan.control_scene_sha256
        extra["control_scene"] = plan.control_scene
    started = time.monotonic()
    execution: Any = None
    error: str | None = None
    retried: list[str] = []
    kept: list[str] = []
    attempt = 0
    while True:
        attempt += 1
        try:
            execution = executor.execute(
                task=plan.task,
                candidate=plan.candidate,
                seed=seed,
                purpose=PURPOSE,
                evidence_dir=str(evidence),
                goal=plan.goal,
                **extra,
            )
            break
        except InfraExecutionError as exc:
            if attempt == 1 and exc.reason in RETRY_ONCE:
                retried.append(f"{exc.reason}: {str(exc)[:300]}")
                moved = keep_failed_attempt(evidence, attempt, exc.reason)
                if moved is not None:
                    kept.append(str(moved))
                continue
            error = describe(exc)
            break
        except Exception as exc:  # recorded as an errored launch, never swallowed silently
            error = describe(exc)
            break
    row["attempts"] = attempt
    row["infra_retries"] = retried
    row["kept_attempt_dirs"] = kept
    if execution is None:
        row.update(
            outcome=None,
            failed_predicates=None,
            compile_fidelity=None,
            safety_violation=None,
            control_outcome=None,
            error=error,
            worker_s=None,
            errored=True,
            passed=None,
        )
    else:
        v = execution.verification
        row.update(
            outcome=v.outcome_code,
            failed_predicates=sorted(k for k, ok in v.predicates.items() if not ok),
            compile_fidelity=v.compile_fidelity,
            safety_violation=v.safety_violation,
            control_outcome=v.control_outcome_code,
            error=v.error,
            worker_s=round(execution.worker_seconds, 1),
            errored=is_errored(v),
            passed=None if is_errored(v) else bool(v.passed),
        )
        metrics, metrics_error = _read_metrics(evidence)
        for key in METRIC_KEYS:
            row[key] = metrics.get(key)
        if metrics_error:
            row["metrics_error"] = metrics_error
        try:
            row["torques"] = torque_summary(evidence / "actuator_steps.jsonl")
        except (OSError, ValueError) as exc:
            row["torques"] = None
            row["torques_error"] = describe(exc)
    row["wall_s"] = round(time.monotonic() - started, 1)
    return row


# ----------------------------------------------------------------------------------------------- results


def summarize(
    plan: Plan,
    rows: Sequence[Mapping[str, Any]],
    superseded: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """One item's entry of ``results.json``: its plan, contract verdict and launch tally.

    Only rows of planned (seed, launch) pairs count, so ``launches`` never exceeds ``planned_launches``.  A launch
    that ended without a verdict (``errored``) is neither a pass nor a failure: ``majority_pass`` is computed over
    the verdict launches only and is null until every planned launch has a verdict.  ``verdicts_with_error`` counts
    the verdicts that did not pass and still carry an ``error`` (an incomplete-evidence error with predicates, for
    example a not-placed object): under the verdict rule they are failing verdicts, not errored launches, and the
    count lets a reader split them off without reading every row."""
    planned = set(plan.item.launches())
    mine = [
        r for r in rows if r["item_id"] == plan.item.item_id and (r["seed"], r["launch"]) in planned
    ]
    verdicts = [r for r in mine if not r["errored"]]
    passes = sum(1 for r in verdicts if r["passed"] is True)
    verdicts_with_error = sum(
        1 for r in verdicts if r["passed"] is not True and r.get("error") is not None
    )
    complete = plan.runnable and len(verdicts) == plan.item.planned
    if not plan.runnable:
        status = plan.status
    elif complete:
        status = "completed"
    elif len(mine) < plan.item.planned:
        status = "pending"
    else:
        status = "incomplete"
    entry: dict[str, Any] = {
        "item_id": plan.item.item_id,
        "task_id": plan.item.task_id,
        "scene_path": str(plan.item.scene_path),
        "goal_path": str(plan.item.goal_path),
        "scene_sha256": plan.scene_sha256,
        "goal_sha256": plan.goal_sha256,
        "candidate_id": plan.candidate_id,
        "seeds": list(plan.item.seeds),
        "launches_per_seed": plan.item.launches_per_seed,
        "planned_launches": plan.item.planned,
        "meta": dict(plan.item.meta),
        "contract": plan.contract,
        "status": status,
        "launches": len(mine),
        "verdict_launches": len(verdicts),
        "passes": passes,
        "verdicts_with_error": verdicts_with_error,
        "errored": len(mine) - len(verdicts),
        "majority_pass": (passes > len(verdicts) / 2) if complete else None,
        "superseded": [dict(r) for r in superseded],
    }
    if plan.control_scene is not None:
        entry["control_scene_path"] = str(plan.item.control_scene_path)
        entry["control_scene_sha256"] = plan.control_scene_sha256
    return entry


@dataclass
class Carried:
    """Entries and rows of an earlier run that this run does not touch (items outside ``--only``)."""

    items: list[dict[str, Any]] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    order: list[str] = field(default_factory=list)


def build_results(
    source: Mapping[str, Any],
    lock_sha256: str,
    plans: Sequence[Plan],
    rows: Sequence[Mapping[str, Any]],
    superseded: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    carried: Carried | None = None,
) -> dict[str, Any]:
    """``carried`` is what an earlier ``results.json`` held for items outside this run's ``--only``: their item
    entries (superseded history included) and rows, written back unchanged."""
    superseded = superseded or {}
    carried = carried or Carried()
    entries = [summarize(plan, rows, superseded.get(plan.item.item_id, ())) for plan in plans]
    entries += [dict(entry) for entry in carried.items]
    if carried.order:
        position = {item_id: index for index, item_id in enumerate(carried.order)}
        entries.sort(key=lambda entry: position.get(entry["item_id"], len(position)))
    return {
        "schema_version": RESULTS_SCHEMA,
        "verdict_rule": VERDICT_RULE,
        "provenance": dict(source),
        "runtime_lock_sha256": lock_sha256,
        "items": entries,
        "rows": [*(dict(row) for row in carried.rows), *rows],
    }


def write_results(path: Path, results: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def load_resume(
    path: Path,
    plans: Sequence[Plan],
    lock_sha256: str,
    source: Mapping[str, Any],
    all_ids: Sequence[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], Carried]:
    """The rows and per-item superseded rows of an earlier run in ``path`` for the items of ``plans``, and what
    the file holds for the other items of the run (``all_ids``; those left out by ``--only``), to carry through
    unchanged.  Empty when the file does not exist.

    Refuses a results.json written under another ``verdict_rule``, a different runtime, checkout (git HEAD) or item set, or a malformed file."""
    if not path.is_file():
        return [], {}, Carried()
    try:
        earlier = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot resume from {path}: {describe(exc)}") from exc
    if not isinstance(earlier, dict) or earlier.get("schema_version") != RESULTS_SCHEMA:
        raise SystemExit(f"cannot resume: {path} is not {RESULTS_SCHEMA}")
    if earlier.get("verdict_rule") != VERDICT_RULE:
        raise SystemExit(
            f"cannot resume: {path} was written under an older no-verdict rule "
            f"(verdict_rule {earlier.get('verdict_rule')!r}, this runner writes {VERDICT_RULE!r}); "
            "start a fresh --out"
        )
    if earlier.get("runtime_lock_sha256") != lock_sha256:
        raise SystemExit("cannot resume: the earlier run used a different runtime lock")
    old = earlier.get("provenance")
    if (
        not isinstance(old, dict)
        or not old.get("git_head")
        or old["git_head"] != source.get("git_head")
    ):
        raise SystemExit(
            "cannot resume: the earlier run was made at a different git HEAD "
            f"({(old or {}).get('git_head') if isinstance(old, dict) else None} != {source.get('git_head')}); "
            "one results.json must hold verdicts of one checkout"
        )
    if old.get("verify_v3_tree") != source.get("verify_v3_tree"):
        raise SystemExit("cannot resume: the earlier run was judged by a different verify_v3 tree")
    rows = earlier.get("rows")
    entries = earlier.get("items")
    if not isinstance(rows, list) or not isinstance(entries, list):
        raise SystemExit(f"cannot resume: {path} has no rows and items lists")
    for row in rows:
        if not (
            isinstance(row, dict)
            and isinstance(row.get("item_id"), str)
            and _is_int(row.get("seed"))
            and _is_int(row.get("launch"))
            and isinstance(row.get("evidence"), str)
        ):
            raise SystemExit(f"cannot resume: malformed row in {path}: {str(row)[:200]}")
    selected = {plan.item.item_id for plan in plans}
    known = set(all_ids) if all_ids is not None else selected
    stray = sorted({r["item_id"] for r in rows} - known)
    if stray:
        raise SystemExit(f"cannot resume: rows of items not in this run: {stray}")
    superseded: dict[str, list[dict[str, Any]]] = {}
    carried = Carried(order=list(all_ids) if all_ids is not None else [])
    for entry in entries:
        old_rows = entry.get("superseded", []) if isinstance(entry, dict) else None
        if not isinstance(old_rows, list) or not all(isinstance(r, dict) for r in old_rows):
            raise SystemExit(f"cannot resume: malformed items entry in {path}")
        item_id = str(entry.get("item_id"))
        if item_id not in selected:
            if item_id not in known:
                raise SystemExit(f"cannot resume: items entry not in this run: {item_id}")
            carried.items.append(entry)  # outside --only: written back as it was, history included
        elif old_rows:
            superseded[item_id] = old_rows
    carried.rows = [r for r in rows if r["item_id"] not in selected]
    return [r for r in rows if r["item_id"] in selected], superseded, carried


def reconcile(
    plans: Sequence[Plan], rows: Sequence[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], str]]]:
    """Split the rows of an earlier run into those that still count and those to supersede, with the reason.

    A row is superseded when its (seed, launch) is no longer planned (``unplanned``), the item is no longer
    runnable (``not_runnable``), it repeats an earlier row of the same launch (``duplicate``), its scene, goal,
    candidate or hand-written control differs from the current item's (``scene_changed``; a row without a control
    reads None), or it ended without a verdict (``errored``)."""
    by_id = {plan.item.item_id: plan for plan in plans}
    keep: list[dict[str, Any]] = []
    drop: list[tuple[dict[str, Any], str]] = []
    seen: set[tuple[str, int, int]] = set()
    for row in rows:
        plan = by_id[row["item_id"]]
        key = (row["item_id"], row["seed"], row["launch"])
        current = (
            plan.scene_sha256,
            plan.goal_sha256,
            plan.candidate_id,
            plan.control_scene_sha256,
        )
        if (row["seed"], row["launch"]) not in set(plan.item.launches()):
            reason = "unplanned"
        elif not plan.runnable:
            reason = "not_runnable"
        elif key in seen:
            reason = "duplicate"
        elif (
            row.get("scene_sha256"),
            row.get("goal_sha256"),
            row.get("candidate_id"),
            row.get("control_scene_sha256"),
        ) != current:
            reason = "scene_changed"
        elif row.get("errored") is not False:
            reason = "errored"
        else:
            seen.add(key)
            keep.append(row)
            continue
        drop.append((row, reason))
    return keep, drop


def supersede(
    drop: Sequence[tuple[dict[str, Any], str]],
    superseded: dict[str, list[dict[str, Any]]],
    relaunch_dirs: set[Path],
) -> None:
    """Move dropped rows into ``superseded``.  The evidence dir of a row whose launch runs again is renamed
    (``-errored-<n>`` for a verdict-less row, ``-superseded-<n>`` otherwise); other evidence stays where it is."""
    for row, reason in drop:
        evidence = Path(row["evidence"])
        moved = None
        if evidence in relaunch_dirs:
            moved_to = set_aside(evidence, "errored" if reason == "errored" else "superseded")
            moved = str(moved_to) if moved_to is not None else None
        superseded.setdefault(row["item_id"], []).append(
            {**row, "superseded_reason": reason, "evidence_moved_to": moved}
        )


# -------------------------------------------------------------------------------------------------- main


def pending_launches(
    plans: Sequence[Plan], rows: Sequence[Mapping[str, Any]]
) -> list[tuple[Plan, int, int]]:
    done = {(r["item_id"], r["seed"], r["launch"]) for r in rows}
    return [
        (plan, seed, launch)
        for plan in plans
        if plan.runnable
        for seed, launch in plan.item.launches()
        if (plan.item.item_id, seed, launch) not in done
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--items", type=Path, help="an isarc27-v4-run-items/v1 file")
    source.add_argument(
        "--mutants", type=Path, metavar="DIR", help="a v4_mutants.py output directory"
    )
    parser.add_argument(
        "--seeds", type=int, nargs="+", default=[11], help="with --mutants (default 11)"
    )
    parser.add_argument("--launches", type=int, default=1, help="launches per seed with --mutants")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--expect-runtime-lock-sha256", required=True, metavar="SHA256")
    parser.add_argument("--only", nargs="+", default=None, metavar="ITEM_ID")
    parser.add_argument("--resume", action="store_true", help="keep the rows in --out/results.json")
    parser.add_argument(
        "--max-consecutive-errors",
        type=int,
        default=5,
        help="stop after this many launches in a row that ended without a verdict (0: never stop)",
    )
    parser.add_argument(
        "--validate-only", action="store_true", help="plan and check; launch nothing"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out: Path = args.out.resolve()
    results_path = out / RESULTS_NAME
    if results_path.exists() and not args.resume:
        raise SystemExit(f"refusing to overwrite {results_path}; pass --resume to continue it")
    lock_sha256 = check_preconditions(args.expect_runtime_lock_sha256)
    source = provenance(__file__)
    check_provenance(source)
    try:
        if args.items is not None:
            items, left_out = load_items_file(args.items), 0
        else:
            items, left_out = load_mutant_items(args.mutants, args.seeds, args.launches)
        all_ids = [i.item_id for i in items]
        if args.only:
            unknown = sorted(set(args.only) - {i.item_id for i in items})
            if unknown:
                raise ItemsError(f"--only names no item: {unknown}")
            items = [i for i in items if i.item_id in set(args.only)]
        plans = prepare(items)
    except ItemsError as exc:
        raise SystemExit(f"error: {exc}") from exc
    earlier_rows, superseded, carried = (
        load_resume(results_path, plans, lock_sha256, source, all_ids)
        if args.resume
        else ([], {}, Carried())
    )
    rows, drop = reconcile(plans, earlier_rows)
    todo = pending_launches(plans, rows)
    renamed = {Path(row["evidence"]) for row, _ in drop}
    relaunch_dirs = {evidence_dir(out, p.item.item_id, seed, n) for p, seed, n in todo}
    clashes = sorted(str(path) for path in relaunch_dirs if path.exists() and path not in renamed)
    if clashes:
        shown = "\n  ".join(clashes[:10])
        raise SystemExit(
            f"refusing to start: {len(clashes)} evidence directories already exist (move them aside):\n  {shown}"
        )
    counts: dict[str, int] = {}
    for plan in plans:
        counts[plan.status] = counts.get(plan.status, 0) + 1
    print(
        f"{len(plans)} items {dict(sorted(counts.items()))}"
        + (f" ({left_out} manifest rows not generated)" if left_out else "")
        + f"; {len(todo)} launches to run, {len(rows)} rows kept, {len(drop)} superseded",
        flush=True,
    )
    if args.validate_only:
        return 0
    supersede(drop, superseded, relaunch_dirs)

    def save() -> None:
        write_results(
            results_path, build_results(source, lock_sha256, plans, rows, superseded, carried)
        )

    save()
    if not todo:
        return 0
    executor = build_executor()
    streak = 0
    for plan, seed, launch in todo:
        problem = precondition_problem(lock_sha256)
        if problem is not None:
            save()
            print(f"stopping before launch: {problem}", file=sys.stderr)
            return EXIT_PRECONDITION_CHANGED
        row = run_launch(executor, plan, seed, launch, out)
        rows.append(row)
        save()
        print(json.dumps(row, sort_keys=True), flush=True)
        streak = streak + 1 if row["errored"] else 0
        if args.max_consecutive_errors and streak >= args.max_consecutive_errors:
            print(f"stopping: {streak} launches in a row ended without a verdict", file=sys.stderr)
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
