"""The memory-evaluation (MEV) input of ``replay_v3``: one execution of the Stage 3.1 MEV run.

    uv run --project <rc3 worktree> --frozen python video/replay_v3.py \\
        --mev <task_id> --arm memory_off|memory_on --round <n> --seed <job seed> --out ... [--dry-run]

The MEV run has no Stage 3.1 record. Its per-execution results are in the new repository's
``data/stage31/mev_comparison.json`` (read at ``origin/main`` with ``git show``): per task, per arm,
``executions[]`` with the candidate, the ``evidence_dir`` (``.../evidence/<arm>/round-<n>``), the
``predicates``, ``outcome_code``, ``safety_violation`` and the job ``seed``. This module turns one of
them into what ``replay_v3`` reads from a record, so the replay is the same code path:

* the job is the execution's stored ``job.json`` (identical but for ``demo_frames`` and the output
  path, R5); the task set it was counted from is rc3's ``benchmarks/stage31/MEV.json`` (the run's
  ledger header holds the task-set digest of that file; ``MEV.json`` is in rc3 tag stage31-rc3);
* the stored verdict is the execution's own fields (no ``compile_fidelity`` / control fields are
  stored for MEV, so only the fields stored are compared, control fields when present; where nothing is
  stored the replay must be clean: compile_fidelity True, control_passed not False, no error, R-V40);
* the pseudo-record carries ``unrecorded``: the two cross-checks a record can make that this
  source cannot (capability, the candidate's scene hash), and ``check_job`` adds what it can:
  the job seed is ``derived_seed(task seed, round, "hazard")``, the candidate id is recomputed from
  the scene and its parent (the round before, the baseline for round 1), and the goal is the one of
  the task's baseline job.

Only the stdlib is imported at module level; rc3's helpers are imported inside the functions that
need them, so the pure parts also import in the video venv.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from video import replay_common
from video.replay_common import Refused

MEV_PATH: Final = "data/stage31/mev_comparison.json"
MEV_REF: Final = "origin/main"
MEV_SCHEMA: Final = "stage31-memory-comparison/v1"
ARMS: Final = ("memory_off", "memory_on")
TASK_KIND: Final = "MEV"
PURPOSE: Final = "hazard"  # MemoryComparisonRunner._execute
SOURCE_KIND: Final = "mev"
# The verdict fields a stored MEV execution may carry beyond the always-present ones; each counts
# in the comparison only when the execution stores it.
OPTIONAL_FIELDS: Final = ("compile_fidelity", "control_passed", "control_outcome_code", "error")
# What a record can cross-check that an MEV execution cannot (replay_v3._cross_check).
UNRECORDED: Final = ("capability", "candidate_scene_sha256")


@dataclass(frozen=True)
class MevExecution:
    """One execution of the MEV run, located in mev_comparison.json."""

    task_id: str
    arm: str
    round: int
    task_seed: int  # the comparison's base seed (derived_seed's input)
    execution: Mapping[str, Any]
    parent_id: str  # the candidate this one was evolved from (the baseline for round 1)
    baseline: Mapping[str, Any]
    discordant: str | None

    @property
    def run_id(self) -> str:
        return f"mev-{self.task_id}-{self.arm}-round-{self.round}"

    @property
    def evidence_dir(self) -> Path:
        return Path(str(self.execution["evidence_dir"]))


def read_comparison(
    root: Path, ref: str = MEV_REF, path: str = MEV_PATH
) -> tuple[dict[str, Any], dict[str, Any]]:
    """mev_comparison.json as it is at ``ref`` in the clone ``root`` and where it came from:
    ref, commit, path, git blob sha, sha256 of the bytes. A git failure raises ``Refused``."""
    try:
        raw = replay_common.run_git(Path(root), "show", f"{ref}:{path}", binary=True)
        info = {
            "ref": ref,
            "commit": replay_common.run_git(Path(root), "rev-parse", ref),
            "path": path,
            "blob_sha": replay_common.run_git(Path(root), "rev-parse", f"{ref}:{path}"),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        document = json.loads(raw)
    except (replay_common.GitError, ValueError) as exc:
        raise Refused(f"cannot read {path} at {ref}: {exc}") from exc
    if not isinstance(document, dict) or document.get("schema_version") != MEV_SCHEMA:
        raise Refused(f"{path} at {ref} is not a {MEV_SCHEMA} document")
    return document, info


def find_execution(document: Mapping[str, Any], task_id: str, arm: str, round_: int) -> MevExecution:
    """The execution of ``task_id`` / ``arm`` whose evidence directory is ``round-<round_>``.

    Refuses (``Refused``) an unknown task, arm or round, and an execution whose own fields
    disagree with where it was found (the candidate list, the evidence path)."""
    if arm not in ARMS:
        raise Refused(f"--arm must be one of {list(ARMS)}, not {arm!r}")
    tasks = [t for t in document.get("tasks") or [] if t.get("task_id") == task_id]
    if len(tasks) != 1:
        known = sorted(str(t.get("task_id")) for t in document.get("tasks") or [])
        raise Refused(f"{len(tasks)} MEV tasks with id {task_id!r} (known: {known})")
    task = tasks[0]
    arm_row = (task.get("arms") or {}).get(arm)
    if not isinstance(arm_row, Mapping):
        raise Refused(f"task {task_id} has no {arm} arm")
    executions = arm_row.get("executions") or []
    wanted = f"round-{round_}"
    found = [e for e in executions if Path(str(e.get("evidence_dir"))).name == wanted]
    if len(found) != 1:
        rounds = [Path(str(e.get("evidence_dir"))).name for e in executions]
        raise Refused(f"task {task_id} {arm} has no unique {wanted} execution (stored: {rounds})")
    execution = found[0]
    candidates = list(arm_row.get("candidate_ids") or [])
    baseline = task.get("baseline")
    if not isinstance(baseline, Mapping) or not baseline.get("candidate_id"):
        raise Refused(f"task {task_id} has no baseline candidate")
    if not 1 <= round_ <= len(candidates) or candidates[round_ - 1] != execution.get("candidate_id"):
        raise Refused(
            f"task {task_id} {arm} {wanted}: candidate {execution.get('candidate_id')!r} is not "
            f"candidate_ids[{round_ - 1}] of {candidates}"
        )
    parts = Path(str(execution["evidence_dir"])).parts
    if parts[-3:] != ("evidence", arm, wanted) or task_id not in parts:
        raise Refused(f"evidence_dir {execution['evidence_dir']} is not of {task_id} {arm} {wanted}")
    seed = task.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise Refused(f"task {task_id} has no integer seed")
    pairs = [p for p in (document.get("comparison") or {}).get("pairs") or [] if p.get("task_id") == task_id]
    return MevExecution(
        task_id=task_id,
        arm=arm,
        round=round_,
        task_seed=seed,
        execution=execution,
        parent_id=str(baseline["candidate_id"]) if round_ == 1 else str(candidates[round_ - 2]),
        baseline=baseline,
        discordant=pairs[0].get("discordant") if len(pairs) == 1 else None,
    )


def stored_verification(execution: Mapping[str, Any]) -> dict[str, Any]:
    """The stored verification of an MEV execution, from its stored fields; fail closed.

    ``predicates`` must be a non-empty mapping of booleans (a missing, null or non-bool value
    refuses: nothing is guessed), ``outcome_code`` (string or null) and ``safety_violation``
    (string or null) must be stored. ``compile_fidelity``, ``control_passed``,
    ``control_outcome_code`` and ``error`` are carried when the execution stores them."""
    predicates = execution.get("predicates")
    if not isinstance(predicates, Mapping) or not predicates:
        raise Refused("the stored execution has no predicates")
    bad = sorted(str(k) for k, v in predicates.items() if not isinstance(v, bool))
    if bad:
        raise Refused(f"stored predicates that are not true/false: {bad}")
    out: dict[str, Any] = {"predicates": {str(k): v for k, v in predicates.items()}}
    for name in ("outcome_code", "safety_violation"):
        if name not in execution or not isinstance(execution[name], (str, type(None))):
            raise Refused(f"the stored execution has no usable {name}: {execution.get(name)!r}")
        out[name] = execution[name]
    for name in OPTIONAL_FIELDS:
        if name in execution:
            out[name] = copy.deepcopy(execution[name])
    return out


def mev_verdict(verification: Mapping[str, Any], fields: frozenset[str] | None = None) -> dict[str, Any]:
    """The verdict of a stored or replayed verification: ``passed`` is every predicate true (any
    false: failed) and no safety violation (as ``replay_v3.verdict``); ``predicates``,
    ``outcome_code``, ``safety_violation``; and of the optional fields the ones stored. With
    ``fields``, the replayed side is cut to the stored side's fields."""
    predicates = {str(k): bool(v) for k, v in dict(verification.get("predicates") or {}).items()}
    full: dict[str, Any] = {
        "passed": bool(predicates)
        and all(predicates.values())
        and verification.get("safety_violation") is None,
        "predicates": predicates,
        "outcome_code": verification.get("outcome_code"),
        "safety_violation": verification.get("safety_violation"),
        "compile_fidelity": bool(verification.get("compile_fidelity")),
        "control_passed": verification.get("control_passed"),
        "control_outcome_code": verification.get("control_outcome_code"),
        "error_present": verification.get("error") is not None,
    }
    if fields is not None:
        return {k: v for k, v in full.items() if k in fields}
    keep = {"passed", "predicates", "outcome_code", "safety_violation"}
    keep |= {"error_present" if n == "error" else n for n in OPTIONAL_FIELDS if n in verification}
    return {k: v for k, v in full.items() if k in keep}


def mev_verdicts_match(stored: Mapping[str, Any], replayed: Mapping[str, Any]) -> bool:
    """True when the replay keeps every field the MEV execution stores (a replay's suite-failure
    predicates never equal a real execution's, whose stored predicates are refused otherwise).

    What the execution does not store cannot be compared, so the replay must be clean there
    (R-V40): ``compile_fidelity`` True, ``control_passed`` not False, no ``error``."""
    wanted = mev_verdict(stored)
    if wanted != mev_verdict(replayed, frozenset(wanted)):
        return False
    if "compile_fidelity" not in stored and replayed.get("compile_fidelity") is not True:
        return False
    if "control_passed" not in stored and replayed.get("control_passed") is False:
        return False
    return not ("error" not in stored and replayed.get("error") is not None)


def build_record(found: MevExecution, *, goal_sha256: str | None = None) -> dict[str, Any]:
    """The record-shaped view ``replay_v3`` reads (one execution at index 0)."""
    execution = found.execution
    return {
        "run_id": found.run_id,
        "matrix": None,
        "task_id": found.task_id,
        "task_kind": TASK_KIND,
        "capability": None,
        "seed": found.task_seed,
        "status": None,
        "outcome_code": None,
        "goal_sha256": goal_sha256,
        "unrecorded": list(UNRECORDED),
        "candidates": [
            {
                "candidate_id": execution["candidate_id"],
                "parent_id": found.parent_id,
                "round": found.round,
                "scene_sha256": None,
            }
        ],
        "executions": [
            {
                "candidate_id": execution["candidate_id"],
                "purpose": PURPOSE,
                "seed": execution.get("seed"),
                "evidence_dir": str(execution["evidence_dir"]),
                "verification": stored_verification(execution),
            }
        ],
    }


def provenance(found: MevExecution, info: Mapping[str, Any]) -> dict[str, Any]:
    """What replay.json says the source was: MEV, which execution, and the exact file read."""
    return {
        "kind": SOURCE_KIND,
        "task_id": found.task_id,
        "arm": found.arm,
        "round": found.round,
        "candidate_id": found.execution["candidate_id"],
        "parent_id": found.parent_id,
        "evidence_dir": str(found.execution["evidence_dir"]),
        "task_seed": found.task_seed,
        "pair_discordant": found.discordant,
        "mev_comparison": dict(info),
    }


def baseline_goal_sha256(found: MevExecution) -> str:
    """The goal hash of the task's baseline job (every job of a task has the compiled goal)."""
    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.core import document_sha256

    path = Path(str(found.baseline.get("evidence_dir"))) / "job.json"
    try:
        job = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise Refused(f"the task's baseline job {path} is unreadable: {exc}") from exc
    if not isinstance(job, dict) or "goal" not in job:
        raise Refused(f"the baseline job {path} has no goal")
    return document_sha256(job["goal"])


def check_job(found: MevExecution, job: Mapping[str, Any]) -> None:
    """The stored job against the MEV run's own rules; ValueError lists every disagreement."""
    from scenelab.stage31.core import derived_seed
    from scenelab.stage31.plan import candidate_id

    failures = []

    def same(name: str, a: Any, b: Any) -> None:
        if a != b:
            failures.append(f"{name}: {a!r} != {b!r}")

    same("seed (derived_seed(task seed, round, hazard))", job.get("seed"), derived_seed(
        found.task_seed, found.round, PURPOSE
    ))
    same("purpose", job.get("purpose"), PURPOSE)
    same("task_id", job.get("task_id"), found.task_id)
    same("capture", job.get("capture"), False)
    same(
        "summary_path",
        job.get("summary_path"),
        str(found.evidence_dir / "summary.json"),
    )

    class Parent:  # candidate_id() reads only the parent's id
        candidate_id = found.parent_id

    same(
        "candidate_id (recomputed from the scene and its parent)",
        job.get("candidate_id"),
        candidate_id(job.get("scene"), Parent),  # type: ignore[arg-type]
    )
    if failures:
        raise ValueError("MEV execution and stored job disagree: " + "; ".join(failures))
