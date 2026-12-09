"""Study 3b's campaign record (06 §11, 03 §12): one prompt through one exemplar arm, its two root builds with their
gate reports, and its recompute.

``runs_v2.study3b.run_instance`` gives each root build as a ``BuildRecord`` (the validator's verdict, static and
dynamic validity, the contamination canary and the distance to the nearest pool fragment); the campaign's 3b runner
keeps the gate report of every execution and the validated specs beside them, so the flags recompute from the
record's own bytes, as Study 1's run records do. The contamination canary was taken on the planner's raw reply,
which the record does not keep (``io.jsonl`` does), so recompute leaves it as written.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import Field

from scenelab.contracts.common import ContractModel
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.study3b import ROOTS, ArmRun, static_valid
from scenelab.templates_v2.pool import NEAR_DUPLICATE, Arm, Pool, nearest

STUDY3B_RECORD: Final = (
    "study3b_record.json"  # not run_record.json: Study 1's loaders read only that name
)


class Study3bBuild(ContractModel):
    root_index: Annotated[int, Field(ge=0)]
    exemplar_ids: list[str]
    validator: str  # "pass", the validator's rejection code, or "no_root" (the planner gave none)
    candidate_id: UUID | None = None
    spec_sha256: str | None = None
    executed: bool = False
    built: bool = False
    static_valid: bool = False
    dynamic_valid: bool = False
    hard_failures: list[str] = Field(default_factory=list)
    contamination: list[str] = Field(default_factory=list)
    nearest_exemplar: str | None = None
    nearest_distance: float | None = None
    near_duplicate: bool | None = None
    worker_seconds: float = 0.0
    report: GateReport | None = None


class Study3bBudget(ContractModel):
    executions: int
    model_calls: int
    usd: str
    input_tokens: int
    output_tokens: int


class Study3bRecordV2(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    run_id: UUID
    task_id: str
    family: str
    arm: Arm
    pool_sha256: str | None  # the pool file the retrieval read
    retrieval: dict[str, Any]
    builds: list[Study3bBuild]
    specs: dict[str, dict[str, Any]]  # each validated root by its spec hash
    planner_failures: list[str]
    calls: list[dict[str, Any]]
    budget: Study3bBudget


def study3b_record(
    *,
    run_id: UUID,
    task_id: str,
    family: str,
    pool_sha256: str | None,
    arm_run: ArmRun,
    reports: Mapping[UUID, GateReport],
    calls: Sequence[Mapping[str, Any]],
    budget: Budget,
    specs: Mapping[str, SceneSpec] | None = None,
) -> Study3bRecordV2:
    """The arm's record: each build with its gate report (by candidate id) and its validated spec."""
    builds: list[Study3bBuild] = []
    stored: dict[str, dict[str, Any]] = {}
    for b in arm_run.builds:
        cid = UUID(b.candidate_id) if b.candidate_id else None
        report = reports.get(cid) if cid is not None else None
        if report is not None and b.spec_sha256 is not None:
            spec = (specs or {}).get(b.spec_sha256)
            if spec is not None:
                stored[b.spec_sha256] = spec.model_dump(mode="json")
        fields = {k: v for k, v in b.as_json().items() if k in Study3bBuild.model_fields}
        builds.append(
            Study3bBuild.model_validate({**fields, "candidate_id": cid, "report": report})
        )
    return Study3bRecordV2(
        run_id=run_id,
        task_id=task_id,
        family=family,
        arm=arm_run.arm,
        pool_sha256=pool_sha256,
        retrieval=dict(arm_run.retrieval),
        builds=builds,
        specs=stored,
        planner_failures=list(arm_run.planner_failures),
        calls=[dict(c) for c in calls],
        budget=Study3bBudget(
            executions=budget.executions,
            model_calls=budget.model_calls,
            usd=str(budget.usd),
            input_tokens=arm_run.input_tokens,
            output_tokens=arm_run.output_tokens,
        ),
    )


def recompute_study3b(record: Study3bRecordV2, *, pool: Pool | None = None) -> list[str]:
    """Every disagreement between the record and what its bytes give; empty when they agree.  With ``pool`` (the one
    ``pool_sha256`` names) the nearest fragment and its distance are recomputed too."""
    problems: list[str] = []
    if [b.root_index for b in record.builds] != list(range(ROOTS)):
        problems.append(f"the builds are not roots 0..{ROOTS - 1}")
    shown = [str(e["exemplar_id"]) for e in record.retrieval.get("exemplars", [])]
    if record.retrieval.get("arm") != record.arm:
        problems.append("the retrieval is another arm's")
    for b in record.builds:
        where = f"root {b.root_index}"
        if b.exemplar_ids != shown:
            problems.append(f"{where}: its exemplar ids are not the retrieval's")
        if b.validator != "pass":
            if b.executed or b.report is not None or b.spec_sha256 is not None:
                problems.append(f"{where}: refused ({b.validator}) but recorded as built")
            continue
        doc = record.specs.get(str(b.spec_sha256))
        if doc is None or SceneSpec.model_validate(doc).sha256() != b.spec_sha256:
            problems.append(f"{where}: its spec is not stored under its hash")
            continue
        report = b.report
        if not b.executed or report is None:
            problems.append(f"{where}: a valid root is executed once")
            continue
        if report.candidate_id != b.candidate_id or report.spec_sha256 != b.spec_sha256:
            problems.append(f"{where}: the gate report belongs to another candidate or spec")
        if b.built != report.built:
            problems.append(f"{where}: built recomputes to {report.built}")
        if b.static_valid != static_valid(report):
            problems.append(f"{where}: static validity recomputes to {static_valid(report)}")
        if b.dynamic_valid != report.dvc_valid():
            problems.append(f"{where}: dynamic validity recomputes to {report.dvc_valid()}")
        failures = sorted(r.gate for r in report.hard_failures())
        if b.hard_failures != failures:
            problems.append(f"{where}: hard failures recompute to {failures}")
        if b.nearest_distance is not None and b.near_duplicate != (
            b.nearest_distance <= NEAR_DUPLICATE
        ):
            problems.append(f"{where}: the near-duplicate flag disagrees with the distance")
        if pool is not None:
            eid, dist = nearest(SceneSpec.model_validate(doc), pool)
            if (eid, round(dist, 9)) != (b.nearest_exemplar, round(b.nearest_distance or 0.0, 9)):
                problems.append(f"{where}: the nearest fragment recomputes to {eid} at {dist}")
    executed = sum(b.executed for b in record.builds)
    if executed != record.budget.executions:
        problems.append(f"{executed} executions recorded, budget says {record.budget.executions}")
    if len(record.calls) != record.budget.model_calls:
        problems.append(
            f"{len(record.calls)} calls logged, budget says {record.budget.model_calls}"
        )
    spent = sum((Decimal(str(c.get("usd") or "0")) for c in record.calls), Decimal("0"))
    if record.calls and spent != Decimal(record.budget.usd):
        problems.append(f"the calls' spend {spent} is not the budget's {record.budget.usd}")
    return problems
