"""Track R's shared seeded root: executed once per task, shared by every cell, never counted (03 §9.1; 04's
evidence table; 06 §3).

"On Track R the seeded root is precomputed once per task with one seed-0 execution, shared by all cells and not
counted against caps" (03 §9.1), and "each cell sees it only through its own filter" (04).  The store keeps that
one execution: ``<store>/<task_id>/<spec sha256, 12>/seeded_root.json`` holds the candidate id, the spec's hash,
its gate report and the hash of the Unity template it was built from (``workers.runtime.template_sha256`` of
the checkout's ``UnityProjectV2``, before any avatar is staged).  Every cell's run loads the same candidate;
the store refuses it for another spec or another template (a template change, DEC-47's for one, means a new
precompute).  Deterministic; the executor is injected.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import StringConstraints

from scenelab.contracts.common import ContractModel, ShortId, canonical_json_bytes, loads_strict
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.scheduler import Candidate

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class SeededRootRecord(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    task_id: ShortId
    candidate_id: UUID
    spec_sha256: Sha256
    template_sha256: Sha256
    report: GateReport


class SeededRootMismatch(ValueError):
    """The stored seeded root is not this task's spec on this template."""


def seeded_root_path(store: Path, task_id: str, spec: SceneSpec) -> Path:
    return store / task_id / spec.sha256()[:12] / "seeded_root.json"


def _candidate(spec: SceneSpec, rec: SeededRootRecord) -> Candidate:
    cid = rec.candidate_id
    return Candidate(
        cid, spec, rec.spec_sha256, cid, None, "root", 0, report=rec.report, shared_root=True
    )


def load_seeded_root(
    store: Path, task_id: str, spec: SceneSpec, *, template_sha256: str
) -> Candidate | None:
    """The task's stored seeded root, or None when it has not been precomputed; a stored root of another spec or
    template is refused, never reused."""
    path = seeded_root_path(store, task_id, spec)
    if not path.is_file():
        return None
    rec = SeededRootRecord.model_validate(loads_strict(path.read_bytes()))
    if rec.task_id != task_id or rec.spec_sha256 != spec.sha256():
        raise SeededRootMismatch(f"{path}: stored for {rec.task_id} {rec.spec_sha256[:12]}")
    if rec.template_sha256 != template_sha256:
        raise SeededRootMismatch(
            f"{path}: built from template {rec.template_sha256[:12]}, this checkout's is {template_sha256[:12]}"
        )
    if rec.report.candidate_id != rec.candidate_id or rec.report.spec_sha256 != rec.spec_sha256:
        raise SeededRootMismatch(f"{path}: the gate report belongs to another candidate or spec")
    return _candidate(spec, rec)


def precompute_seeded_root(
    store: Path,
    task_id: str,
    spec: SceneSpec,
    execute: Callable[[SceneSpec, UUID], GateReport],
    *,
    template_sha256: str,
) -> tuple[Candidate, bool]:
    """The task's seeded root: loaded when stored, else executed once (the executor's seed-0 episode) and stored.
    Returns the candidate and whether it was executed now."""
    stored = load_seeded_root(store, task_id, spec, template_sha256=template_sha256)
    if stored is not None:
        return stored, False
    cid = uuid4()
    report = execute(spec, cid)
    rec = SeededRootRecord(
        task_id=task_id,
        candidate_id=cid,
        spec_sha256=spec.sha256(),
        template_sha256=template_sha256,
        report=report,
    )
    path = seeded_root_path(store, task_id, spec)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(canonical_json_bytes(rec.model_dump(mode="json")))
    os.replace(tmp, path)
    return _candidate(spec, rec), True
