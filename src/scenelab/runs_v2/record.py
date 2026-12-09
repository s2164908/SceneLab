"""The stage 3 run record: one immutable row per run, and its recomputation (06 §13; S3-B20).

A run record holds everything the scheduler decided and everything the decisions rest on: every
candidate (lineage, round, execution order) with its gate report and its spec (stored once, by
hash), the ranker's orderings and (MA family, since 23 Oct) its pairwise verdicts, the selected candidate and the rule that chose it, the stop reason
and the binding cap, the budget spent, patch rejections, ledger findings, the per-call model log and
(Study 2) the construction steps, plus the selected candidate's replay reports.  ``analyze_stage3()``
reads these rows; nothing in them is re-asked of a model.

:func:`recompute` re-derives from the stored bytes what code decided during the run (each spec's
hash, each candidate's visible validity and ``Q_det`` at the cell's visibility, the selection from
the recorded rankings, each ranking as a BTL refit of the verdicts asked by then, the execution count, DVC and DVC-heldout from the replay reports, and each
replay's episode inputs: those of ``make_episode_inputs_v2`` for its seed, and what Unity's receipt
says it applied) and lists every disagreement with what was recorded.  An empty list is the
run-level recompute-equality that must hold before results freeze (06 §13, G7).  Rows are written
canonically and fsynced.
"""

from __future__ import annotations

import math
import os
import tempfile
from collections.abc import Collection, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import Field, StrictBool, StringConstraints

from scenelab.contracts.common import ContractModel, FiniteFloat, ShortId, loads_strict
from scenelab.contracts.v2.campaign import (
    PREVALENCE_ROOT_PROPOSALS,
    PREVALENCE_SELECTION_RULE,
    PREVALENCE_STOP_REASON,
)
from scenelab.contracts.v2.episode import (
    DVC_SEEDS,
    HELDOUT_SEEDS,
    EpisodeInputsV2,
    make_episode_inputs_v2,
)
from scenelab.contracts.v2.errors import PatchRejection
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.ledger import LedgerFinding, resolved
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.btl import Judgement, order
from scenelab.runs_v2.caps import Budget, CapName, caps_for
from scenelab.runs_v2.chains import (
    CHAIN_CELLS,
    CHAIN_EXECUTIONS,
    Step,
    best_chain,
    last_visible_valid,
    representative,
)
from scenelab.runs_v2.replay import dvc, dvc_heldout, replay_seeds
from scenelab.runs_v2.scheduler import ChildKind, RunResult
from scenelab.runs_v2.visibility import CellId, passed_gates, q_det, visible_report, visible_valid

RECORD_SCHEMA: Final = "2.0"
Rule = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# How far the built spawn may stand from the replay's effective spawn (EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs,
# contract §16): 2 mm and 0.1 degrees.
SPAWN_TOL_M: Final = 0.002
SPAWN_TOL_DEG: Final = 0.1


class CandidateRecord(ContractModel):
    candidate_id: UUID
    parent_id: UUID | None
    root_id: UUID
    kind: ChildKind
    round: Annotated[int, Field(strict=True, ge=0)]
    spec_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    shared_root: StrictBool = False
    exec_index: Annotated[int, Field(strict=True, ge=0)] | None = None
    report: GateReport | None = None
    # As recorded during the run (recomputed by ``recompute``).
    eligible: StrictBool = False
    q_det: tuple[int, FiniteFloat] | None = None
    # The Track R baselines' chain (A: 1; Bx3: 1 to 3); None for the shared seeded root and every other cell.
    chain: Annotated[int, Field(strict=True, ge=1, le=3)] | None = None
    # The model calls charged before its in-loop execution (since 23 Oct; the first ``calls_before`` calls of the log
    # place it on the token axis of C2's thinking-token-matched sensitivity).  None for a record written before, the
    # shared Track R root and the cells whose loop does not stamp it.
    calls_before: Annotated[int, Field(strict=True, ge=0)] | None = None
    # The conformance check (since 23 Oct; 06 §4.3): the patch's declared events (the computed ones come from the
    # parent's and its spec) and the gate the MA family's evolution predicted.  None for roots, records written before
    # and cells that state neither.
    declared_events: list[Annotated[str, StringConstraints(max_length=40)]] | None = None
    predicted_gate: Annotated[str, StringConstraints(max_length=64)] | None = None


class JudgementRecord(ContractModel):
    """One pairwise verdict of the MA ranker (``btl.Judgement``): the pair as shown, its winner, the in-loop
    executions completed when it was asked and the index in ``rankings`` of the ranking call that asked it."""

    first: UUID
    second: UUID
    winner: Literal["first", "second", "tie"]
    executions: Annotated[int, Field(strict=True, ge=0)]
    ranking: Annotated[int, Field(strict=True, ge=0)]


class MaskingEventRecord(ContractModel):
    """One context-masking event of a single-context cell (``runs_v2.context.MaskingEvent``): the request (turn) it
    happened before, the masked entry's kind and candidate, and the context's estimated size before and after."""

    turn: Annotated[int, Field(strict=True, ge=0)]
    entry_index: Annotated[int, Field(strict=True, ge=0)]
    kind: Annotated[str, StringConstraints(max_length=40)]
    candidate_id: Annotated[str, StringConstraints(max_length=64)] | None
    tokens_before: Annotated[int, Field(strict=True, ge=0)]
    tokens_after: Annotated[int, Field(strict=True, ge=0)]
    bytes_before: Annotated[int, Field(strict=True, ge=0)]
    bytes_after: Annotated[int, Field(strict=True, ge=0)]
    reason: Annotated[str, StringConstraints(max_length=40)]


class ChainSpendRecord(ContractModel):
    """What one chain of a Track R baseline spent, and why it stopped (the run's budget is their sum)."""

    executions: Annotated[int, Field(strict=True, ge=0)]
    model_calls: Annotated[int, Field(strict=True, ge=0)]
    usd: Annotated[str, StringConstraints(pattern=r"^\d+(\.\d+)?$")]
    stop: Rule


class BudgetRecord(ContractModel):
    executions: Annotated[int, Field(strict=True, ge=0)]
    worker_seconds: Annotated[FiniteFloat, Field(ge=0)]
    wall_s: Annotated[FiniteFloat, Field(ge=0)]
    usd: Annotated[str, StringConstraints(pattern=r"^\d+(\.\d+)?$")]
    model_calls: Annotated[int, Field(strict=True, ge=0)]
    turns: Annotated[int, Field(strict=True, ge=0)]


class ReplayOutcomeRecord(ContractModel):
    valid: StrictBool
    per_seed: dict[str, StrictBool]


class RunRecordV2(ContractModel):
    schema_version: Literal["2.0"] = "2.0"
    run_id: UUID
    cell: CellId
    track: Literal["G", "R"]
    task_id: ShortId
    build_tag: ShortId | None = None
    candidates: list[CandidateRecord]
    specs: dict[str, dict[str, Any]]  # spec sha256 -> SceneSpec v2 JSON
    rankings: list[list[UUID]] = Field(default_factory=list)
    first_rank: list[UUID] | None = None
    # The MA ranker's pairwise verdicts, in the order asked (since 23 Oct: C1's execution-matched sensitivity refits
    # BTL on a subset of them); recompute refits every ranking from them.  None for a record written before, and for
    # cells whose roles keep no verdicts.
    judgements: list[JudgementRecord] | None = None
    selected_id: UUID | None
    selection_rule: Rule
    # S* and S*-struct pick by their own accepted submit_final, S* also by its last declared
    # best_so_far (06 §3); both are stored so the selection recomputes.
    final_id: UUID | None = None
    best_so_far_id: UUID | None = None
    stop_reason: Rule
    binding_cap: CapName | None
    rounds: Annotated[int, Field(strict=True, ge=0)]
    budget: BudgetRecord
    rejections: list[PatchRejection] = Field(default_factory=list)
    findings: list[LedgerFinding] = Field(default_factory=list)
    calls: list[dict[str, Any]] = Field(default_factory=list)
    construction: list[dict[str, Any]] = Field(default_factory=list)
    replays: dict[str, GateReport] = Field(default_factory=dict)  # seed -> report (selected)
    dvc: ReplayOutcomeRecord | None = None
    dvc_heldout: ReplayOutcomeRecord | None = None
    # Each replay's episode inputs (05 §13's perturbations, ``make_episode_inputs_v2``; since 22 Oct) and the
    # ``episode_inputs`` block of its Unity receipt (what was applied).  ``dm1a_promoted`` decides seed 66's camera.
    dm1a_promoted: StrictBool = False
    replay_inputs: dict[str, EpisodeInputsV2] = Field(default_factory=dict)
    replay_receipts: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # The template hash the replays were built with: the suite pins ``template_ref.template_sha256`` before it
    # builds, so each replay's inputs carry the hash of that pinned spec, not of the candidate as recorded.
    replay_template_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = (
        None
    )
    # Which blocking findings of each executed candidate's lineage were resolved for it (``ledger.resolved``: their
    # gate passes on it as the cell sees it; since 23 Oct), derived from the stored findings and reports and checked
    # by recompute, never a separate truth.  None for a record written before the rule.
    resolved_findings: dict[str, list[ShortId]] | None = None
    # The Track R baselines (A, Bx3): each chain's representative (Bx3; B(k = 1) is chain 1's) and each chain's
    # spend, keyed "1" to "3".  Empty for every other cell.
    chain_selected: dict[str, UUID] = Field(default_factory=dict)
    chain_spend: dict[str, ChainSpendRecord] = Field(default_factory=dict)
    # The single-context cells' masking events (since 23 Oct; H-R and H-N read them conditional on masking, 06 §4.3).
    # None for every other cell and for a record written before; an empty list when nothing was masked.
    masking_events: list[MaskingEventRecord] | None = None
    # The GoalSpec's protected ids (since 23 Oct), so IDR (06 §4.3) is computed from the record alone.  None for a
    # record written before.
    protected_ids: list[ShortId] | None = None
    # The prevalence arm (06 §2.1: one MA-static root, one execution, 3 replays of a P task; since 23 Oct): analysis
    # keeps such a record out of every Study 1 computation and reads the prevalence-arm rate from it.  Recompute checks
    # the arm's shape.  None for every Study 1 run.
    arm: Literal["prevalence"] | None = None
    # The prevalence arm's root proposals (1 to 3; the manager's ruling of 23 Oct): a proposal the validator or the
    # pre-check rejected is in ``rejections`` and was followed by another, shown those rejections, until a root passed.
    # None for every Study 1 run and for a prevalence record written before.
    root_proposals: Annotated[int, Field(strict=True, ge=1, le=3)] | None = None


def _budget(b: Budget) -> BudgetRecord:
    return BudgetRecord(
        executions=b.executions,
        worker_seconds=float(b.worker_seconds),
        wall_s=float(b.wall_s()),
        usd=str(b.usd),
        model_calls=b.model_calls,
        turns=b.turns,
    )


def record_of(
    result: RunResult,
    *,
    run_id: UUID,
    track: Literal["G", "R"],
    task_id: str,
    build_tag: str | None = None,
    findings: Sequence[LedgerFinding] = (),
    calls: Sequence[Mapping[str, Any]] = (),
    construction: Sequence[Mapping[str, Any]] = (),
    final_id: UUID | None = None,
    best_so_far_id: UUID | None = None,
    arm: Literal["prevalence"] | None = None,
    masking_events: Sequence[Any] | None = None,
    root_proposals: int | None = None,
) -> RunRecordV2:
    """The in-loop part of a run's record (replays are added with :func:`with_replays`).  The
    single-context cells pass their accepted ``submit_final`` and S*'s last declared best; the prevalence
    arm's runner passes its ``arm`` and ``root_proposals``; the single-context cells' runners pass their context's
    ``masking_events``."""
    candidates: list[CandidateRecord] = []
    specs: dict[str, dict[str, Any]] = {}
    for c in result.candidates:
        specs[c.spec_sha256] = c.spec.model_dump(mode="json")
        candidates.append(
            CandidateRecord(
                candidate_id=c.candidate_id,
                parent_id=c.parent_id,
                root_id=c.root_id,
                kind=c.kind,
                round=c.round,
                spec_sha256=c.spec_sha256,
                shared_root=c.shared_root,
                exec_index=c.exec_index,
                report=c.report,
                eligible=c.eligible(),
                q_det=c.score() if c.view is not None else None,
                chain=c.chain,
                calls_before=c.calls_before,
                declared_events=c.declared_events,
                predicted_gate=c.predicted_gate,
            )
        )
    record = RunRecordV2(
        run_id=run_id,
        cell=result.cell,
        track=track,
        task_id=task_id,
        build_tag=build_tag,
        candidates=candidates,
        specs=specs,
        rankings=[list(r) for r in result.rankings],
        first_rank=list(result.first_rank) if result.first_rank is not None else None,
        judgements=(
            [
                JudgementRecord(
                    first=a.judgement.first,
                    second=a.judgement.second,
                    winner=a.judgement.verdict,
                    executions=a.executions,
                    ranking=a.ranking,
                )
                for a in result.judgements
            ]
            if result.judgements is not None
            else None
        ),
        selected_id=result.selected.candidate_id if result.selected is not None else None,
        selection_rule=result.selection_rule,
        final_id=final_id,
        best_so_far_id=best_so_far_id,
        stop_reason=result.stop_reason,
        binding_cap=result.binding_cap,
        rounds=result.rounds,
        budget=_budget(result.budget),
        rejections=list(result.rejections),
        findings=list(findings),
        calls=[dict(c) for c in calls],
        construction=[dict(s) for s in construction],
        chain_selected={str(k): v for k, v in sorted(result.chain_selected.items())},
        chain_spend={
            str(k): ChainSpendRecord.model_validate(v)
            for k, v in sorted(result.chain_spend.items())
        },
        arm=arm,
        root_proposals=root_proposals,
        protected_ids=list(result.protected_ids) if result.protected_ids is not None else None,
        masking_events=(
            [MaskingEventRecord.model_validate(dict(vars(e))) for e in masking_events]
            if masking_events is not None
            else None
        ),
    )
    return record.model_copy(update={"resolved_findings": resolved_by_candidate(record)})


def resolved_by_candidate(record: RunRecordV2) -> dict[str, list[str]]:
    """For every executed candidate, the blocking findings filed on it or its ancestors that are resolved
    for it (``ledger.resolved``: their gate passes on its report as the cell sees it), the lineage
    ``MARoles.lineage`` gives evolution; candidates with none are left out."""
    parent = {c.candidate_id: c.parent_id for c in record.candidates}
    filed: dict[UUID, list[LedgerFinding]] = {}
    for f in record.findings:
        filed.setdefault(f.candidate_id, []).append(f)
    out: dict[str, list[str]] = {}
    for c in record.candidates:
        if c.report is None:
            continue
        passing = passed_gates(visible_report(c.report, record.cell))
        lineage: list[LedgerFinding] = []
        cur: UUID | None = c.candidate_id
        seen: set[UUID] = set()
        while cur is not None and cur not in seen:
            seen.add(cur)
            lineage.extend(filed.get(cur, []))
            cur = parent.get(cur)
        ids = sorted({f.finding_id for f in lineage if resolved(f, passing)})
        if ids:
            out[str(c.candidate_id)] = ids
    return out


def _outcome_record(valid: bool, per_seed: Mapping[int, bool]) -> ReplayOutcomeRecord:
    return ReplayOutcomeRecord(valid=valid, per_seed={str(s): v for s, v in per_seed.items()})


def with_replays(
    record: RunRecordV2,
    reports: Mapping[int, GateReport],
    *,
    inputs: Mapping[int, EpisodeInputsV2] | None = None,
    receipts: Mapping[int, Mapping[str, Any]] | None = None,
    dm1a_promoted: bool = False,
    seeds: Sequence[int] | None = None,
    template_sha256: str | None = None,
) -> RunRecordV2:
    """The record with the selected candidate's replay reports, the episode inputs each replay was
    given and the receipt block of what it applied, and its DVC outcome; and its DVC-heldout outcome
    when the replay set includes the held-out seeds.  ``seeds`` is the replay set the run was due
    (default: the track's, ``replay_seeds``): DVC-heldout belongs to the selected candidate of each
    Track G cell that carries it (06 §2.3), so a Track G cell without it replays the DVC seeds only."""
    due = tuple(seeds) if seeds is not None else replay_seeds(record.track)
    built = record.selected_id is not None
    d = dvc(reports, built=built)
    update: dict[str, Any] = {
        "replays": {str(s): r for s, r in sorted(reports.items())},
        "dvc": _outcome_record(d.valid, d.per_seed),
        "dm1a_promoted": dm1a_promoted,
        "replay_inputs": {str(s): i for s, i in sorted((inputs or {}).items())},
        "replay_receipts": {str(s): dict(r) for s, r in sorted((receipts or {}).items())},
        "replay_template_sha256": template_sha256,
    }
    if record.track == "G" and set(due) & set(HELDOUT_SEEDS):
        h = dvc_heldout(reports, built=built).overall
        update["dvc_heldout"] = _outcome_record(h.valid, h.per_seed)
    return record.model_copy(update=update)


# --- recomputation ---------------------------------------------------------------------------
def recompute_selection(record: RunRecordV2) -> UUID | None:
    """03 §9.3 from the stored bytes: the last recorded ranking's first visible-valid candidate;
    else the highest ``Q_det`` among visible-valid; else among executed (ties to the earlier)."""
    views = {
        c.candidate_id: visible_report(c.report, record.cell)
        for c in record.candidates
        if c.report is not None
    }
    executed = [c.candidate_id for c in record.candidates if c.candidate_id in views]
    eligible = [cid for cid in executed if visible_valid(views[cid])]

    def best(pool: Sequence[UUID]) -> UUID | None:
        top: UUID | None = None
        for cid in pool:
            if top is None or q_det(views[cid]) > q_det(views[top]):
                top = cid
        return top

    if eligible:
        if record.rankings:
            for cid in record.rankings[-1]:
                if cid in eligible:
                    return cid
        return best(eligible)
    return best(executed)


SINGLE_AGENT_CELLS: Final = frozenset({"S*", "S*-struct"})


def recompute_single_selection(record: RunRecordV2) -> tuple[UUID | None, list[str]]:
    """06 §3 for S* and S*-struct from the stored bytes: an accepted ``submit_final``, which must be
    visible-valid (the gates decide, never the model's claim); else S*'s last declared best so far,
    which must be executed; else S*-struct's scheduler rule (:func:`recompute_selection`) and S*'s
    highest ``Q_det`` of anything built."""
    views = {
        c.candidate_id: visible_report(c.report, record.cell)
        for c in record.candidates
        if c.report is not None
    }
    if record.final_id is not None:
        view = views.get(record.final_id)
        bad = (
            []
            if view is not None and visible_valid(view)
            else [f"the accepted submit_final {record.final_id} is not visible-valid"]
        )
        return record.final_id, bad
    if record.cell == "S*" and record.best_so_far_id is not None:
        bad = (
            []
            if record.best_so_far_id in views
            else [f"the declared best so far {record.best_so_far_id} was never executed"]
        )
        return record.best_so_far_id, bad
    if record.cell == "S*-struct":
        return recompute_selection(record), []
    top: UUID | None = None
    for cid, view in views.items():
        if top is None or q_det(view) > q_det(views[top]):
            top = cid
    return top, []


def recompute_chain_selection(record: RunRecordV2) -> tuple[UUID | None, list[str]]:
    """The Track R baselines from the stored bytes (``runs_v2.chains``): every chain's lineage stays inside the chain
    from the shared seeded root, each chain's executions are within its cap and its spend adds up, each chain's
    representative recomputes, and so does the selection (Bx3: the best chain; A: its last visible-valid candidate,
    else its last candidate)."""
    problems: list[str] = []
    roots = [c for c in record.candidates if c.shared_root]
    if len(roots) != 1:
        return None, [f"a Track R baseline has one shared seeded root, the record has {len(roots)}"]
    root = roots[0]
    chain_of = {c.candidate_id: c.chain for c in record.candidates}
    caps = CHAIN_EXECUTIONS[record.cell]
    steps: dict[int, list[Step]] = {k: [] for k in range(1, len(caps) + 1)}
    for c in record.candidates:
        if c.shared_root:
            if c.chain is not None:
                problems.append(f"{c.candidate_id}: the shared seeded root belongs to no chain")
            continue
        if c.chain is None or c.chain not in steps:
            problems.append(f"{c.candidate_id}: no chain of {record.cell} ({c.chain})")
            continue
        if c.parent_id is None or (
            c.parent_id != root.candidate_id and chain_of.get(c.parent_id) != c.chain
        ):
            problems.append(f"{c.candidate_id}: its parent is outside chain {c.chain}")
        if c.report is not None and c.exec_index is not None:
            steps[c.chain].append(
                Step(c.candidate_id, c.exec_index, visible_report(c.report, record.cell))
            )
    for k, chain_steps in steps.items():
        if len(chain_steps) > caps[k - 1]:
            problems.append(f"chain {k} executed {len(chain_steps)}, its cap is {caps[k - 1]}")
        spend = record.chain_spend.get(str(k))
        if spend is not None and spend.executions != len(chain_steps):
            problems.append(
                f"chain {k}: spend says {spend.executions} executions, {len(chain_steps)} recorded"
            )
    if record.chain_spend:
        calls = sum(s.model_calls for s in record.chain_spend.values())
        usd = sum((Decimal(s.usd) for s in record.chain_spend.values()), Decimal("0"))
        if calls != record.budget.model_calls or usd != Decimal(record.budget.usd):
            problems.append(
                f"the chains spent {calls} calls and {usd} USD, the budget {record.budget.model_calls} and {record.budget.usd}"
            )
    if record.cell == "A":
        selected, _ = last_visible_valid(steps[1], root.candidate_id)
        return selected, problems
    reps = {k: representative(chain_steps, root.candidate_id) for k, chain_steps in steps.items()}
    ran = (
        {k for k, s in record.chain_spend.items()} if record.chain_spend else {str(k) for k in reps}
    )
    for k, rep in reps.items():
        if str(k) in ran and record.chain_selected.get(str(k)) != rep:
            problems.append(
                f"chain {k}'s representative recomputes to {rep}, recorded {record.chain_selected.get(str(k))}"
            )
    views = {
        c.candidate_id: visible_report(c.report, record.cell)
        for c in record.candidates
        if c.report is not None
    }
    candidates = [(k, rep, views[rep]) for k, rep in reps.items() if str(k) in ran and rep in views]
    return best_chain(candidates), problems


def recompute(record: RunRecordV2, *, final: bool = False, heldout: bool = True) -> list[str]:
    """Every disagreement between the record and what its bytes give; empty when they agree.

    ``final`` is for a stored record, which must be complete: the selected candidate's replays and
    outcomes are present, and a run that spent anything has its call log.  An in-loop record (before
    :func:`with_replays`) is checked without those.  ``heldout`` says whether the run's cell carries
    DVC-heldout (06 §2.3: a design-size choice); a final Track G record of a cell that does must have it."""
    problems: list[str] = []
    for digest, doc in record.specs.items():
        actual = SceneSpec.model_validate(doc).sha256()
        if actual != digest:
            problems.append(f"spec {digest[:12]} hashes to {actual[:12]}")
    seen: set[UUID] = set()
    exec_indices: list[int] = []
    for c in record.candidates:
        cid = c.candidate_id
        if c.spec_sha256 not in record.specs:
            problems.append(f"{cid}: spec {c.spec_sha256[:12]} not stored")
        if c.parent_id is not None and c.parent_id not in seen:
            problems.append(f"{cid}: parent {c.parent_id} is not an earlier candidate")
        if c.kind == "root" and (c.parent_id is not None or c.root_id != cid):
            problems.append(f"{cid}: a root has no parent and is its own root")
        seen.add(cid)
        if c.report is None:
            if c.eligible or c.q_det is not None or c.exec_index is not None:
                problems.append(f"{cid}: not executed but recorded as scored")
            continue
        if c.report.candidate_id != cid or c.report.spec_sha256 != c.spec_sha256:
            problems.append(f"{cid}: the gate report belongs to another candidate or spec")
        view = visible_report(c.report, record.cell)
        if visible_valid(view) != c.eligible:
            problems.append(f"{cid}: eligibility recomputes to {visible_valid(view)}")
        score = q_det(view)
        if c.q_det is None or (score[0], round(score[1], 9)) != (c.q_det[0], round(c.q_det[1], 9)):
            problems.append(f"{cid}: Q_det recomputes to {score}")
        if c.exec_index is not None:
            exec_indices.append(c.exec_index)
        elif not c.shared_root:
            problems.append(f"{cid}: executed in-loop without an execution index")
    if sorted(exec_indices) != list(range(len(exec_indices))):
        problems.append(f"execution indices are not 0..n-1: {sorted(exec_indices)}")
    if len(exec_indices) != record.budget.executions:
        problems.append(
            f"{len(exec_indices)} in-loop executions recorded, budget says {record.budget.executions}"
        )
    ids = {c.candidate_id for c in record.candidates}
    for k, ranking in enumerate(record.rankings):
        unknown = [cid for cid in ranking if cid not in ids]
        if unknown:
            problems.append(f"ranking {k} names unknown candidates {unknown}")
    if record.cell in SINGLE_AGENT_CELLS:
        selected, bad = recompute_single_selection(record)
        problems.extend(bad)
    elif record.cell in CHAIN_CELLS:
        selected, bad = recompute_chain_selection(record)
        problems.extend(bad)
    else:
        selected = recompute_selection(record)
    if selected != record.selected_id:
        problems.append(f"selection recomputes to {selected}, recorded {record.selected_id}")
    problems.extend(_recompute_judgements(record))
    problems.extend(_recompute_calls_before(record))
    problems.extend(_recompute_arm(record))
    problems.extend(_recompute_stop(record))
    problems.extend(_recompute_calls(record, final=final))
    problems.extend(_recompute_replays(record, final=final, heldout=heldout))
    if record.resolved_findings is not None:
        derived = resolved_by_candidate(record)
        if record.resolved_findings != derived:
            problems.append(f"the resolved findings recompute to {derived}")
    return problems


def judgements_among(
    record: RunRecordV2, ids: Collection[UUID], *, ranking: int | None = None
) -> list[Judgement[UUID]]:
    """The recorded verdicts between two of ``ids`` (asked by ranking call ``ranking`` or earlier, if given)."""
    return [
        Judgement(j.first, j.second, j.winner)
        for j in record.judgements or []
        if j.first in ids and j.second in ids and (ranking is None or j.ranking <= ranking)
    ]


def _recompute_calls_before(record: RunRecordV2) -> list[str]:
    """Each stamped execution's ``calls_before`` is within the budget's calls and never below an earlier one's."""
    stamped = sorted(
        (c for c in record.candidates if c.calls_before is not None and c.exec_index is not None),
        key=lambda c: c.exec_index or 0,
    )
    counts = [c.calls_before or 0 for c in stamped]
    if any(n > record.budget.model_calls for n in counts) or counts != sorted(counts):
        return [
            f"calls_before {counts} is not non-decreasing within {record.budget.model_calls} calls"
        ]
    return []


def _recompute_judgements(record: RunRecordV2) -> list[str]:
    """Each verdict is between two executed visible-valid candidates, asked after both executed, in call order; and
    each ranking is BTL refit on the verdicts among its candidates asked by then, in the record's candidate order
    (the order the ranker was given them)."""
    if record.judgements is None:
        return []
    problems: list[str] = []
    by_id = {c.candidate_id: c for c in record.candidates}
    previous = (0, 0)
    for n, j in enumerate(record.judgements):
        a, b = by_id.get(j.first), by_id.get(j.second)
        if a is None or b is None or a is b:
            problems.append(f"judgement {n}: not a pair of the run's candidates")
            continue
        if not (a.eligible and b.eligible):
            problems.append(f"judgement {n}: a candidate is not visible-valid")
        if any(c.exec_index is not None and c.exec_index >= j.executions for c in (a, b)):
            problems.append(f"judgement {n}: asked before a candidate of the pair executed")
        if j.ranking >= len(record.rankings) or (j.ranking, j.executions) < previous:
            problems.append(f"judgement {n}: not in the order of the ranking calls")
        previous = max(previous, (j.ranking, j.executions))
    for k, ranking in enumerate(record.rankings):
        members = set(ranking)
        ids = [c.candidate_id for c in record.candidates if c.candidate_id in members]
        if order(ids, judgements_among(record, members, ranking=k)) != list(ranking):
            problems.append(f"ranking {k} is not the BTL refit of its recorded verdicts")
    return problems


def _recompute_arm(record: RunRecordV2) -> list[str]:
    """A prevalence record has the arm's shape (06 §2.1: one MA-static root, one execution; no critic, ranker or
    later round) and its rule and stop reason; a record with that rule or stop reason carries the marker."""
    marked = (record.selection_rule, record.stop_reason) == (
        PREVALENCE_SELECTION_RULE,
        PREVALENCE_STOP_REASON,
    )
    if record.arm is None:
        if (
            record.selection_rule == PREVALENCE_SELECTION_RULE
            or record.stop_reason == PREVALENCE_STOP_REASON
        ):
            return ["the prevalence arm's rule or stop reason without its arm marker"]
        return []
    problems: list[str] = []
    if not marked:
        problems.append("a prevalence record without the arm's selection rule and stop reason")
    if (record.cell, record.track) != ("MA-static", "G"):
        problems.append(
            f"a prevalence record is MA-static on Track G, not {record.cell} on {record.track}"
        )
    if (
        len(record.candidates) > 1
        or any(c.kind != "root" or c.parent_id is not None for c in record.candidates)
        or record.budget.executions > 1
        or record.rounds != 0
    ):
        problems.append(
            "a prevalence record holds one root, executed at most once, and no later round"
        )
    if record.rankings or record.findings or record.judgements:
        problems.append("a prevalence record has no ranking, verdict or finding")
    problems.extend(_recompute_root_proposals(record))
    return problems


def _recompute_root_proposals(record: RunRecordV2) -> list[str]:
    """The prevalence arm's re-proposals (the manager's ruling of 23 Oct): at most ``PREVALENCE_ROOT_PROPOSALS``;
    every proposal before the accepted root was rejected at plan time (it is in ``rejections``, and none was
    executed), so the accepted root is the run's first and only execution; without an accepted root every proposal
    was rejected (a reply that held no scene is a rejection too).  Not checked on a record written before."""
    n = record.root_proposals
    if n is None:
        return []
    if not 1 <= n <= PREVALENCE_ROOT_PROPOSALS:
        return [f"{n} root proposals, outside 1 to {PREVALENCE_ROOT_PROPOSALS}"]
    refused = len(record.rejections)
    if record.candidates:
        root = record.candidates[0]
        if refused != n - 1:
            return [f"{refused} rejected proposals before the accepted root of proposal {n}"]
        if root.report is not None and root.exec_index != 0:
            return [f"the accepted root ran as execution {root.exec_index}, not the run's first"]
        return []
    if refused != n:
        return [f"{refused} rejected proposals of {n}, and no root accepted"]
    return []


def _recompute_stop(record: RunRecordV2) -> list[str]:
    """The first ranking, the stop reason and the binding cap against the budget.  Only the count
    caps are checked against their values: the worker-second, wall and dollar caps depend on the
    burn-in timeout, which the record does not hold."""
    problems: list[str] = []
    if record.first_rank and (not record.rankings or record.first_rank != record.rankings[0]):
        problems.append("first_rank is not the run's first ranking")
    stop = record.stop_reason
    if stop.startswith("cap: ") and stop != "cap: context" and stop[5:] != record.binding_cap:
        problems.append(f"the stop reason {stop!r} names another cap than {record.binding_cap}")
    caps = caps_for(record.cell)
    b = record.budget
    if record.binding_cap == "executions" and b.executions < caps.in_loop_executions:
        problems.append(f"bound by executions after {b.executions} of {caps.in_loop_executions}")
    if record.binding_cap == "turns" and (caps.turns is None or b.turns < caps.turns):
        problems.append(f"bound by turns after {b.turns} of {caps.turns}")
    if record.binding_cap == "model_calls" and caps.model_calls is None:
        problems.append(f"bound by model calls, which {record.cell} does not cap")
    return problems


def _recompute_calls(record: RunRecordV2, *, final: bool) -> list[str]:
    """The per-call log against the budget, both ways: dropped rows or a mispriced row show."""
    problems: list[str] = []
    usd = Decimal(record.budget.usd)
    if not record.calls:
        if final and (record.budget.model_calls > 0 or usd > 0):
            problems.append(
                f"no call log, but the budget spent {record.budget.model_calls} calls and {usd} USD"
            )
        return problems
    priced = sum((Decimal(str(c.get("usd", "0"))) for c in record.calls), Decimal("0"))
    if priced != usd:
        problems.append(f"the call log prices {priced} USD, the budget says {usd}")
    if len(record.calls) != record.budget.model_calls:
        problems.append(
            f"the call log has {len(record.calls)} rows, the budget counts {record.budget.model_calls} calls"
        )
    return problems


def _recompute_replays(record: RunRecordV2, *, final: bool, heldout: bool) -> list[str]:
    problems: list[str] = []
    if final:
        if record.dvc is None:
            problems.append("a final record has no DVC")
        if record.track == "G" and heldout and record.dvc_heldout is None:
            problems.append("a final Track G record has no DVC-heldout")
    reports = {int(s): r for s, r in record.replays.items()}
    for seed, r in reports.items():
        if r.episode_seed != seed:
            problems.append(f"replay {seed}: the report is for seed {r.episode_seed}")
        if record.selected_id is not None and r.candidate_id != record.selected_id:
            problems.append(f"replay {seed}: the report is not the selected candidate's")
    if record.dvc is not None:
        d = dvc(reports, built=record.selected_id is not None)
        if (d.valid, {str(s): v for s, v in d.per_seed.items()}) != (
            record.dvc.valid,
            record.dvc.per_seed,
        ):
            problems.append(f"DVC recomputes to {d.valid} {d.per_seed}")
    if record.dvc_heldout is not None:
        h = dvc_heldout(reports, built=record.selected_id is not None).overall
        if (h.valid, {str(s): v for s, v in h.per_seed.items()}) != (
            record.dvc_heldout.valid,
            record.dvc_heldout.per_seed,
        ):
            problems.append(f"DVC-heldout recomputes to {h.valid} {h.per_seed}")
    expected = set(DVC_SEEDS) | (set(HELDOUT_SEEDS) if record.dvc_heldout is not None else set())
    if record.dvc is not None and record.selected_id is not None and set(reports) != expected:
        problems.append(f"replays cover seeds {sorted(reports)}, expected {sorted(expected)}")
    problems.extend(_recompute_replay_inputs(record, reports))
    return problems


def as_built(spec: SceneSpec, template_sha256: str | None) -> SceneSpec:
    """``spec`` as ``scripts/unity_v2_suite.py`` builds it: ``template_ref.template_sha256`` pinned to the
    template's hash (unchanged when no hash is given)."""
    if template_sha256 is None:
        return spec
    ref = spec.template_ref.model_copy(update={"template_sha256": template_sha256})
    return SceneSpec.model_validate(spec.model_copy(update={"template_ref": ref}).to_jsonable())


def _selected_spec(record: RunRecordV2) -> SceneSpec | None:
    """The selected candidate's spec as its replays built it (pinned to the recorded template hash)."""
    sel = next((c for c in record.candidates if c.candidate_id == record.selected_id), None)
    if sel is None or sel.spec_sha256 not in record.specs:
        return None
    return as_built(
        SceneSpec.model_validate(record.specs[sel.spec_sha256]), record.replay_template_sha256
    )


def _recompute_replay_inputs(record: RunRecordV2, reports: Mapping[int, GateReport]) -> list[str]:
    return replay_input_problems(
        _selected_spec(record) if reports else None,
        reports,
        record.replay_inputs,
        record.replay_receipts,
        dm1a_promoted=record.dm1a_promoted,
        template_recorded=record.replay_template_sha256 is not None,
    )


def replay_input_problems(
    spec: SceneSpec | None,
    reports: Mapping[int, GateReport],
    inputs: Mapping[str, EpisodeInputsV2],
    receipts: Mapping[str, Mapping[str, Any]],
    *,
    dm1a_promoted: bool,
    template_recorded: bool,
) -> list[str]:
    """05 §13: each replay ran with the perturbations ``make_episode_inputs_v2`` gives its seed for the
    spec as built (``spec``; the held-out camera on seed 66 as ``dm1a_promoted`` says), and the episode
    that built applied them, as its receipt's ``episode_inputs`` block records.  A replay without inputs
    is an unperturbed replay and is listed.  Shared by run records and derived records."""
    problems: list[str] = []
    for seed, report in sorted(reports.items()):
        given = inputs.get(str(seed))
        if given is None:
            problems.append(f"replay {seed}: no episode inputs recorded (an unperturbed replay)")
            continue
        if spec is not None:
            try:
                want = make_episode_inputs_v2(spec, seed, dm1a_promoted=dm1a_promoted)
            except ValueError as exc:
                problems.append(f"replay {seed}: {exc}")
            else:
                if given != want:
                    pinned = "" if template_recorded else " (no template hash recorded)"
                    problems.append(
                        f"replay {seed}: the episode inputs are not make_episode_inputs_v2's{pinned}"
                    )
        receipt = receipts.get(str(seed))
        if receipt is None:
            if report.built:
                problems.append(f"replay {seed}: no receipt of the applied episode inputs")
            continue
        problems.extend(f"replay {seed}: {p}" for p in receipt_problems(given, receipt))
    for extra in sorted({*inputs, *receipts} - {str(s) for s in reports}):
        problems.append(f"episode inputs recorded for seed {extra}, which has no replay")
    return problems


def _close(a: Any, b: Any) -> bool:
    return isinstance(a, int | float) and math.isclose(float(a), float(b), abs_tol=1e-9)


def receipt_problems(given: EpisodeInputsV2, receipt: Mapping[str, Any]) -> list[str]:
    """Where an episode receipt's ``episode_inputs`` block (contract §16: what the file asked for and,
    under ``applied``, what the template did) disagrees with the inputs the replay was given."""
    problems: list[str] = []
    if receipt.get("form") != "episode_v2":
        return [f"the episode applied the form {receipt.get('form')!r}, not episode_v2"]
    for key in (
        "seed",
        "seed_set",
        "protocol_sha256",
        "spec_sha256",
        "controller",
        "heldout_camera",
    ):
        if receipt.get(key) != getattr(given, key):
            problems.append(
                f"the receipt's {key} is {receipt.get(key)!r}, given {getattr(given, key)!r}"
            )
    if not _close(receipt.get("light_gain"), given.light_gain):
        problems.append(f"the receipt's light gain is {receipt.get('light_gain')!r}")
    offsets = receipt.get("mover_time_offsets_s") or {}
    if set(offsets) != set(given.mover_time_offsets_s) or not all(
        _close(offsets[k], v) for k, v in given.mover_time_offsets_s.items()
    ):
        problems.append("the receipt's mover time offsets differ from the inputs")
    robots = receipt.get("robots") or {}
    applied = (receipt.get("applied") or {}).get("robots") or {}
    controllers = (receipt.get("applied") or {}).get("controllers") or {}
    for rid, p in sorted(given.robots.items()):
        got = robots.get(rid) or {}
        spawn = got.get("effective_spawn") or {}
        want = p.effective_spawn
        if not (
            _close(got.get("lateral_m"), p.lateral_m)
            and _close(got.get("yaw_deg"), p.yaw_deg)
            and _close(spawn.get("x"), want.position.x)
            and _close(spawn.get("y"), want.position.y)
            and _close(spawn.get("z"), want.position.z)
            and _close(spawn.get("yaw_deg"), want.yaw_deg)
        ):
            problems.append(f"{rid}: the receipt's perturbation differs from the inputs")
        done = applied.get(rid) or {}
        err_m, err_deg = done.get("spawn_error_m"), done.get("spawn_error_deg")
        if not (
            isinstance(err_m, int | float)
            and isinstance(err_deg, int | float)
            and err_m <= SPAWN_TOL_M
            and err_deg <= SPAWN_TOL_DEG
        ):
            problems.append(
                f"{rid}: the built spawn's error {err_m} m, {err_deg} deg is not within "
                f"{SPAWN_TOL_M} m and {SPAWN_TOL_DEG} deg of the effective spawn"
            )
        if not str(controllers.get(rid, "")).endswith("/" + given.controller):
            problems.append(
                f"{rid}: the applied controller is {controllers.get(rid)!r}, given {given.controller}"
            )
    return problems


def replay_summary(record: RunRecordV2) -> dict[str, Any]:
    """What the replays gave: DVC (and DVC-heldout), and per seed whether it built, its hard failures and
    what its receipt says was applied (the perturbation, the built spawn's error, the controller)."""
    seeds: dict[str, Any] = {}
    for seed, report in record.replays.items():
        receipt = record.replay_receipts.get(seed) or {}
        given = record.replay_inputs.get(seed)
        seeds[seed] = {
            "built": report.built,
            "hard_failures": sorted(r.gate for r in report.hard_failures()),
            "seed_set": given.seed_set if given else None,
            "perturbation": {
                rid: {"lateral_m": round(p.lateral_m, 4), "yaw_deg": round(p.yaw_deg, 3)}
                for rid, p in (given.robots.items() if given else ())
            },
            "light_gain": round(given.light_gain, 4) if given else None,
            "controller": given.controller if given else None,
            "receipt_form": receipt.get("form"),
            "applied": receipt.get("applied"),
        }
    return {
        "dvc": record.dvc.model_dump(mode="json") if record.dvc else None,
        "dvc_heldout": record.dvc_heldout.model_dump(mode="json") if record.dvc_heldout else None,
        "seeds": seeds,
    }


# --- storage -----------------------------------------------------------------------------------
def write_record(path: Path, record: RunRecordV2) -> None:
    """Write one record as canonical JSON, atomically and fsynced; never overwrite one."""
    write_once(path, record.canonical_json())


def write_once(path: Path, data: bytes) -> None:
    """``data`` at ``path``, atomically and fsynced, refusing to overwrite (run and derived records)."""
    if path.exists():
        raise FileExistsError(f"{path} exists: a run record is written once")
    path.parent.mkdir(parents=True, exist_ok=True)
    # A private temporary name per writer, published with a hard link: the link fails if the target
    # exists, so two writers racing for one run cannot overwrite each other (os.replace would).
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    if os.name == "posix":  # make the rename durable too (directories cannot be opened on Windows)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)


def load_record(path: Path) -> RunRecordV2:
    return RunRecordV2.model_validate(loads_strict(path.read_bytes()))
