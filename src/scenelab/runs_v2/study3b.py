"""Study 3b: exemplar retrieval, first-pass builds (06 §11; 03 §12; backlog item S3-B37).

Q3-H2 asks whether retrieved exemplars raise first-pass static validity over none, whether random ones do
not, and whether dynamic validity is unchanged.  For each Track G prompt and each arm (EX-none, EX-rand,
EX-ret) the MA planners write two roots (the first two strategies, motif-grounded and
constraint-decomposition: 03 §6.1's "2 roots per prompt and arm"), each root goes through the shared
validator and, if valid, one execution; there is no critique and no repair (06 §11: 144 builds, one
execution each).  The planners are Study 1's, prompt for prompt: the only difference between arms is the
exemplar blocks after the GoalSpec (:class:`ExemplarPlanner`).  Exemplars reach the planners only: the
class refuses to critique, rank or write a child, so no critic or evolution context can ever see one
(03 §10.2), and the shown ids are recorded on the candidate by the system (``provenance.exemplar_ids``).

Each root build is one :class:`BuildRecord`: static validity (the validator, then the static and
obligation-t0 hard gates of its execution), dynamic validity (every hard gate on that execution), the
contamination canary on the planner's output and the layout distance to the nearest pool fragment (the
near-duplicate rate vs the pool).  Unit of analysis is the prompt (roots averaged), paired across arms.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_root
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.ma_roles import MARoles, ModelCall
from scenelab.runs_v2.scheduler import Candidate, ChildKind, Cost
from scenelab.templates_v2.pool import (
    ARMS,
    NEAR_DUPLICATE,
    Arm,
    Pool,
    contamination,
    exemplar_blocks,
    heading_text,
    nearest,
    query_of,
    retrieve,
)

ROOTS: Final = 2
STATIC_KINDS: Final = frozenset({"static", "obligation_t0"})
Executor = Callable[[SceneSpec, uuid.UUID], GateReport]


@dataclass
class ExemplarPlanner(MARoles):
    """MA's planners with exemplar blocks after the task and GoalSpec; nothing else of MA."""

    exemplars: list[dict[str, Any]] = field(default_factory=list)

    def _task(self) -> list[dict[str, Any]]:
        return [*super()._task(), *self.exemplars]

    def critique(self, candidates: Sequence[Candidate]) -> Cost:
        raise RuntimeError("Study 3b has no critique: exemplars reach the planners only")

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        raise RuntimeError("Study 3b has no repair: exemplars reach the planners only")

    def rank(self, eligible: Sequence[Candidate]) -> tuple[list[uuid.UUID], Cost]:
        raise RuntimeError("Study 3b has no ranking")


@dataclass
class BuildRecord:
    task_id: str
    arm: Arm
    root_index: int
    exemplar_ids: list[str]
    candidate_id: str | None = None
    spec_sha256: str | None = None
    validator: str = "no_root"  # "pass" or the rejection code; "no_root": the planner gave none
    executed: bool = False
    built: bool = False
    static_valid: bool = False
    dynamic_valid: bool = False
    hard_failures: list[str] = field(default_factory=list)
    contamination: list[str] = field(default_factory=list)
    nearest_exemplar: str | None = None
    nearest_distance: float | None = None
    near_duplicate: bool | None = None
    worker_seconds: float = 0.0

    def as_json(self) -> dict[str, Any]:
        return asdict(self)


def static_valid(report: GateReport) -> bool:
    return report.built and all(
        r.passed is True for r in report.results if r.hard and r.kind in STATIC_KINDS
    )


@dataclass
class ArmRun:
    arm: Arm
    retrieval: dict[str, Any]
    builds: list[BuildRecord]
    planner_failures: list[str]
    calls: int
    usd: str
    input_tokens: int
    output_tokens: int


def run_instance(
    *,
    task_id: str,
    task_prompt: str,
    goal: GoalSpec,
    catalogue: Catalogue,
    pool: Pool,
    call: ModelCall,
    execute: Executor,
    budget: Budget,
    arms: Sequence[Arm] = ARMS,
    roots: int = ROOTS,
    on_build: Callable[[BuildRecord], None] | None = None,
) -> list[ArmRun]:
    """One prompt through the arms: retrieve, plan two roots, validate, execute each valid root once."""
    query = query_of(goal)
    out: list[ArmRun] = []
    for arm in arms:
        seen: set[str] = set()  # a repeat is refused within an arm's roots, never across arms
        retrieval = retrieve(pool, query, arm, seed=task_id)
        shown = [r.exemplar_id for r in retrieval.exemplars]
        planner = ExemplarPlanner(
            call=call,
            task_prompt=task_prompt,
            goal=goal,
            catalogue=catalogue,
            cell="MA-static",
            budget=budget,
            vision=False,
            exemplars=exemplar_blocks(pool, retrieval),
        )
        specs, cost = planner.roots(roots)
        builds: list[BuildRecord] = []
        for i, doc in enumerate(specs):
            rec = BuildRecord(task_id, arm, i, shown)
            rec.contamination = contamination(json.dumps(doc, sort_keys=True))
            try:
                if isinstance(doc, dict) and shown:
                    doc = {
                        **doc,
                        "provenance": {**(doc.get("provenance") or {}), "exemplar_ids": shown},
                    }
                child = validate_root(doc, catalogue=catalogue, goal=goal, seen_spec_hashes=seen)
            except PatchRejectedError as exc:
                rec.validator = str(exc.code)
                builds.append(rec)
                if on_build:
                    on_build(rec)
                continue
            seen.add(child.spec_sha256)
            rec.validator = "pass"
            rec.spec_sha256 = child.spec_sha256
            eid, dist = nearest(child.spec, pool)
            rec.nearest_exemplar, rec.nearest_distance = eid, dist
            rec.near_duplicate = dist <= NEAR_DUPLICATE
            cid = uuid.uuid4()
            rec.candidate_id = str(cid)
            report = execute(child.spec, cid)
            budget.record_execution(report.worker_seconds)
            rec.executed, rec.built = True, report.built
            rec.static_valid = static_valid(report)
            rec.dynamic_valid = report.dvc_valid()
            rec.hard_failures = sorted(r.gate for r in report.hard_failures())
            rec.worker_seconds = report.worker_seconds
            builds.append(rec)
            if on_build:
                on_build(rec)
        for i in range(len(specs), roots):
            rec = BuildRecord(task_id, arm, i, shown)
            builds.append(rec)
            if on_build:
                on_build(rec)
        budget.record_calls(cost.calls, cost.usd)
        out.append(
            ArmRun(
                arm=arm,
                retrieval=retrieval.model_dump(mode="json"),
                builds=builds,
                planner_failures=list(planner.failures),
                calls=cost.calls,
                usd=str(cost.usd),
                input_tokens=cost.input_tokens,
                output_tokens=cost.output_tokens,
            )
        )
    return out


def heading_sha256() -> str:
    return heading_text()[1]
