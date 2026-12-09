"""Derived replay-only arms: a candidate chosen from an existing run's record, replayed, no model call
(06 §2.3's arm table: "MA-1shot (G), B(k = 1) (R) ... no model calls"; S3-B18, S3-B20).

* **MA-1shot** (01 §67; 03 §247 "MA-1shot replays MA's round-0 leader"; 06 §5.5 "MA-1shot adds 3 replay
  jobs"): from an MA Track G run, the round-0 leader (:func:`ma_1shot_of`, S3-B18's rule in
  ``replay.ma_1shot``) replayed on the DVC seeds 11, 22 and 33; its outcome is DVC (H-I).  It always runs
  its own three fresh replays, also when the leader is MA's selected candidate (the manager's reading of
  06's three jobs, 23 Oct; the record says whether it is, so the analysis can report the overlap).
* **B(k = 1)** (arm id ``B-k1``; 01 §70, §351: "Chain 1 read alone is B(k = 1)"): from a Bx3 run on
  Track R, chain 1's representative (:func:`b_k1_of`: ``chains.representative`` over chain 1's executed
  candidates, the rule the runner and the record's recompute apply; the seeded root if chain 1 executed
  nothing) replayed on the DVC seeds.  Its outcome for H-G (B(k = 1) vs A, matched executions <= 3) is
  Track R repair once the control bands exist, DVC until then.  When chain 1's representative is Bx3's
  selected candidate the record says so (``same_as_parent_selection``).
* **C1 execution-matched** (arm id ``C1-exec-matched``; 06 §3: "MA's ledger truncated at MA-static's execution
  count per block, MA's selection re-applied, post-hoc replays only where the selection changes"; 01, 04): from
  an MA Track G run and the block's MA-static run, :func:`execution_matched_of` keeps MA's first k in-loop
  executions (k: MA-static's ``budget.executions``, build failures included) and re-applies MA's selection to
  them (the manager's design judgments of 23 Oct).  One-sided: where MA-static executed at least as many, MA is
  not truncated.  An unchanged selection reuses MA's own DVC replays (0 jobs); a changed one is replayed on the
  DVC seeds (3 jobs; 06 §2.2's "~1.5 per Track G block" assumes half change).  Not a Table 1 row: the
  sensitivity beside C1 (06 §5.3, §6.3; ``eval_v2.analyze``).

A derived record (:class:`DerivedRecordV2`) is its own write-once file, ``derived_<arm>.json`` beside the
parent's run record, so the parent is never rewritten.  :func:`recompute_derived` re-derives from the
parent and the stored bytes the selection, the candidate's spec, each replay's seed and episode inputs
(and their receipts, as for run records) and DVC; for C1's arm also the matched MA-static run and its count.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import Field, StrictBool, StringConstraints

from scenelab.contracts.common import ContractModel, FiniteFloat, ShortId, loads_strict
from scenelab.contracts.v2.episode import DVC_SEEDS, EpisodeInputsV2
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.btl import order
from scenelab.runs_v2.chains import Step, representative
from scenelab.runs_v2.record import (
    CandidateRecord,
    ReplayOutcomeRecord,
    Rule,
    RunRecordV2,
    as_built,
    judgements_among,
    replay_input_problems,
    write_once,
)
from scenelab.runs_v2.replay import dvc
from scenelab.runs_v2.visibility import CellId, visible_report

DERIVED_PREFIX: Final = "derived_"
# An arm's selection from its parent's record and, for C1's arm, the matched in-loop execution count.
Selection = Callable[[RunRecordV2, int | None], tuple[UUID | None, str]]
C1_EXEC_MATCHED: Final = "C1-exec-matched"


def ma_1shot_of(record: RunRecordV2) -> tuple[UUID | None, str]:
    """MA's round-0 leader from its record (``replay.ma_1shot`` on the stored bytes): the first of the
    round-0 ranking (``first_rank``) among visible-valid executed round-0 roots, else the executed round-0
    root with the highest recorded ``Q_det`` (ties to the earlier)."""
    roots = [
        c
        for c in record.candidates
        if c.kind == "root" and c.round == 0 and not c.shared_root and c.report is not None
    ]
    eligible = {c.candidate_id for c in roots if c.eligible}
    for cid in record.first_rank or []:
        if cid in eligible:
            return cid, "the round-0 ranker's leader among visible-valid roots"
    best = None
    for c in roots:
        if best is None or (
            c.q_det is not None and best.q_det is not None and c.q_det > best.q_det
        ):
            best = c
    if best is None:
        return None, "no executed round-0 root"
    return best.candidate_id, "the highest Q_det round-0 root"


def b_k1_of(record: RunRecordV2) -> tuple[UUID | None, str]:
    """Chain 1 of a Bx3 run read alone: its representative (``chains.representative``: the best executed
    candidate of chain 1 by visible gates, then ``Q_det``, ties to the earlier execution), the seeded root
    when chain 1 executed nothing."""
    roots = [c for c in record.candidates if c.shared_root]
    if len(roots) != 1:
        return None, "no single shared seeded root"
    steps = [
        Step(c.candidate_id, c.exec_index, visible_report(c.report, record.cell))
        for c in record.candidates
        if c.chain == 1 and c.report is not None and c.exec_index is not None
    ]
    cid = representative(steps, roots[0].candidate_id)
    if not steps:
        return cid, "the seeded root (chain 1 executed nothing)"
    return cid, "chain 1's representative (best by visible gates, then Q_det)"


def _highest_q_det(pool: list[CandidateRecord]) -> CandidateRecord | None:
    """The highest recorded ``Q_det``; ties to the earlier execution."""
    best: CandidateRecord | None = None
    for c in pool:
        if best is None or (c.q_det or (-1, 0.0)) > (best.q_det or (-1, 0.0)):
            best = c
    return best


def execution_matched_of(record: RunRecordV2, executions: int) -> tuple[UUID | None, str]:
    """C1's execution-matched selection: MA's ledger truncated at ``executions`` in-loop executions (MA-static's
    count) and MA's selection (03 §9.3: the ranker's winner among visible-valid candidates, else the highest
    ``Q_det``) re-applied to the candidates executed before the cut.

    * Not truncated when MA executed no more than ``executions``: MA's own selection stands.
    * A record with the ranker's verdicts (since 23 Oct): BTL refit on every recorded verdict between two kept
      visible-valid candidates, whenever it was asked (a comparison of two kept candidates rests only on their own
      evidence); with no verdict among them, their highest ``Q_det``.
    * A record written before: the latest recorded ranking restricted to the kept visible-valid candidates, walking
      back through earlier rankings, else their highest ``Q_det``.  An approximation: a recorded order is BTL fitted
      over every candidate ranked then, kept or not.
    * Nothing visible-valid kept: the highest ``Q_det`` among the kept executed candidates; nothing kept: none.
    """
    if record.budget.executions <= executions:
        return record.selected_id, "not truncated: MA executed no more than the matched count"
    kept = sorted(
        (
            c
            for c in record.candidates
            if c.report is not None and c.exec_index is not None and c.exec_index < executions
        ),
        key=lambda c: c.exec_index or 0,
    )
    eligible = [c for c in kept if c.eligible]
    if eligible:
        valid = {c.candidate_id for c in eligible}
        ids = [c.candidate_id for c in record.candidates if c.candidate_id in valid]  # as ranked
        if record.judgements is not None:
            among = judgements_among(record, set(ids))
            if among:
                return order(ids, among)[
                    0
                ], "BTL refit on the verdicts among the kept visible-valid"
        else:
            for ranking in reversed(record.rankings):
                hit = next((cid for cid in ranking if cid in ids), None)
                if hit is not None:
                    return (
                        hit,
                        "latest recorded ranking restricted to the kept visible-valid (no verdicts recorded)",
                    )
        top = _highest_q_det(eligible)
        assert top is not None
        return (
            top.candidate_id,
            "highest Q_det among the kept visible-valid (no verdict or ranking among them)",
        )
    top = _highest_q_det(kept)
    if top is None:
        return None, "nothing executed within the matched count"
    return top.candidate_id, "highest Q_det among the kept candidates (none visible-valid)"


def _unmatched(rule: Callable[[RunRecordV2], tuple[UUID | None, str]]) -> Selection:
    return lambda record, _executions: rule(record)


def _matched(record: RunRecordV2, executions: int | None) -> tuple[UUID | None, str]:
    if executions is None:
        raise ValueError(f"{C1_EXEC_MATCHED} needs the matched execution count")
    return execution_matched_of(record, executions)


@dataclass(frozen=True)
class Arm:
    """A derived arm: the parent cell and track it reads, its replay seeds, its selection and its name; for C1's
    arm also the cell it is matched to, whether an unchanged selection reuses the parent's replays, and that it
    is a sensitivity, not a Table 1 row."""

    parent_cell: str
    track: Literal["G", "R"]
    seeds: tuple[int, ...]
    select: Selection
    display: str
    matched_cell: str | None = None
    reuses_parent_replays: bool = False
    table1: bool = True


ARMS: Final[dict[str, Arm]] = {
    "MA-1shot": Arm(
        parent_cell="MA",
        track="G",
        seeds=DVC_SEEDS,
        select=_unmatched(ma_1shot_of),
        display="MA-1shot",
    ),
    "B-k1": Arm(
        parent_cell="B3",
        track="R",
        seeds=DVC_SEEDS,
        select=_unmatched(b_k1_of),
        display="B(k = 1)",
    ),
    C1_EXEC_MATCHED: Arm(
        parent_cell="MA",
        track="G",
        seeds=DVC_SEEDS,
        select=_matched,
        display="MA (execution-matched)",
        matched_cell="MA-static",
        reuses_parent_replays=True,
        table1=False,
    ),
}


class DerivedRecordV2(ContractModel):
    schema_version: Literal["2.0"] = "2.0"
    arm: ShortId
    parent_run_id: UUID
    parent_cell: CellId
    track: Literal["G", "R"]
    task_id: ShortId
    candidate_id: UUID | None
    spec_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None
    selection_rule: Rule
    same_as_parent_selection: StrictBool
    replays: dict[str, GateReport] = Field(default_factory=dict)
    replay_inputs: dict[str, EpisodeInputsV2] = Field(default_factory=dict)
    replay_receipts: dict[str, dict[str, Any]] = Field(default_factory=dict)
    replay_template_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = (
        None
    )
    dm1a_promoted: StrictBool = False
    dvc: ReplayOutcomeRecord
    worker_seconds: Annotated[FiniteFloat, Field(ge=0)]
    # C1's execution-matched arm: the block's MA-static run (None: a synthetic count, dev checks only, which
    # recompute refuses), its in-loop executions (the cut) and the parent's.  None for the other arms.
    matched_run_id: UUID | None = None
    matched_executions: Annotated[int, Field(strict=True, ge=0)] | None = None
    parent_executions: Annotated[int, Field(strict=True, ge=0)] | None = None


def arm_of(name: str) -> Arm:
    if name not in ARMS:
        raise ValueError(f"unknown or not yet derivable arm {name!r}; derivable: {sorted(ARMS)}")
    return ARMS[name]


def matched_count(
    arm: str,
    parent: RunRecordV2,
    matched: RunRecordV2 | None = None,
    synthetic_executions: int | None = None,
) -> int | None:
    """The matched in-loop execution count an arm selects with: the matched run's ``budget.executions`` (checked to
    be the arm's matched cell on the parent's track and task), or a synthetic count for a dev check; None for an
    arm with no match."""
    spec_of = arm_of(arm)
    if spec_of.matched_cell is None:
        if matched is not None or synthetic_executions is not None:
            raise ValueError(f"{arm} is matched to no run")
        return None
    if (matched is None) == (synthetic_executions is None):
        raise ValueError(
            f"{arm} needs its {spec_of.matched_cell} run or, for a dev check, a synthetic count"
        )
    if matched is None:
        return synthetic_executions
    if (matched.cell, matched.track, matched.task_id) != (
        spec_of.matched_cell,
        spec_of.track,
        parent.task_id,
    ):
        raise ValueError(
            f"{arm} is matched to {spec_of.matched_cell} on Track {spec_of.track}, task {parent.task_id}"
        )
    return matched.budget.executions


def reuses_parent_replays(arm: str, parent: RunRecordV2, cid: UUID | None) -> bool:
    """C1's arm: an unchanged selection keeps the parent's own DVC replays (06 §3, "only where the selection
    changes")."""
    return arm_of(arm).reuses_parent_replays and cid is not None and cid == parent.selected_id


def _parent_reports(parent: RunRecordV2) -> dict[int, GateReport]:
    return {int(s): r for s, r in parent.replays.items() if int(s) in DVC_SEEDS}


def derived_record(
    parent: RunRecordV2,
    arm: str,
    reports: Mapping[int, GateReport],
    *,
    matched: RunRecordV2 | None = None,
    synthetic_executions: int | None = None,
    inputs: Mapping[int, EpisodeInputsV2] | None = None,
    receipts: Mapping[int, Mapping[str, Any]] | None = None,
    template_sha256: str | None = None,
    worker_seconds: float = 0.0,
) -> DerivedRecordV2:
    """The derived record of ``arm`` from ``parent`` and its replays (none when nothing was selected, or when C1's
    arm keeps the parent's selection and so its replays)."""
    spec_of = arm_of(arm)
    k = matched_count(arm, parent, matched, synthetic_executions)
    cid, rule = spec_of.select(parent, k)
    sel = next((c for c in parent.candidates if c.candidate_id == cid), None)
    reused = reuses_parent_replays(arm, parent, cid)
    if reused and reports:
        raise ValueError(f"{arm}: an unchanged selection reuses the parent's replays, it runs none")
    d = dvc(_parent_reports(parent) if reused else reports, built=cid is not None)
    return DerivedRecordV2(
        arm=arm,
        parent_run_id=parent.run_id,
        parent_cell=parent.cell,
        track=parent.track,
        task_id=parent.task_id,
        candidate_id=cid,
        spec_sha256=sel.spec_sha256 if sel is not None else None,
        selection_rule=rule,
        same_as_parent_selection=cid is not None and cid == parent.selected_id,
        replays={str(s): r for s, r in sorted(reports.items())},
        replay_inputs={str(s): i for s, i in sorted((inputs or {}).items())},
        replay_receipts={str(s): dict(r) for s, r in sorted((receipts or {}).items())},
        replay_template_sha256=template_sha256,
        dm1a_promoted=parent.dm1a_promoted,
        dvc=ReplayOutcomeRecord(valid=d.valid, per_seed={str(s): v for s, v in d.per_seed.items()}),
        worker_seconds=worker_seconds,
        matched_run_id=matched.run_id if matched is not None else None,
        matched_executions=k,
        parent_executions=parent.budget.executions if spec_of.matched_cell else None,
    )


def recompute_derived(
    derived: DerivedRecordV2, parent: RunRecordV2, matched: RunRecordV2 | None = None
) -> list[str]:
    """Every disagreement between a derived record and what its parent (and, for C1's arm, its matched run) and its
    own bytes give.  A synthetic count (no matched run) is always a problem: such a record is never analysed."""
    problems: list[str] = []
    if derived.arm not in ARMS:
        return [f"unknown or not yet derivable arm {derived.arm!r}"]
    arm = ARMS[derived.arm]
    if (derived.parent_run_id, derived.parent_cell, derived.track, derived.task_id) != (
        parent.run_id,
        parent.cell,
        parent.track,
        parent.task_id,
    ):
        problems.append("the parent run, cell, track or task does not match the parent record")
    if (parent.cell, parent.track) != (arm.parent_cell, arm.track):
        problems.append(f"{derived.arm} derives from {arm.parent_cell} on Track {arm.track}")
    k = derived.matched_executions
    if arm.matched_cell is None:
        if (derived.matched_run_id, k, derived.parent_executions) != (None, None, None):
            problems.append(f"{derived.arm} is matched to no run")
    else:
        if derived.matched_run_id is None:
            problems.append("no matched run: a synthetic count (dev checks only), never analysed")
        elif matched is None or matched.run_id != derived.matched_run_id:
            problems.append(f"the matched run {derived.matched_run_id} is not the record given")
        else:
            try:
                k = matched_count(derived.arm, parent, matched)
            except ValueError as exc:
                problems.append(str(exc))
            if derived.matched_executions != k:
                problems.append(f"the matched count recomputes to {k}")
        if derived.parent_executions != parent.budget.executions:
            problems.append("parent_executions is not the parent's in-loop execution count")
        if k is None:
            return [*problems, "no matched count to select with"]
    cid, rule = arm.select(parent, k)
    if (derived.candidate_id, derived.selection_rule) != (cid, rule):
        problems.append(f"the selection recomputes to {cid} ({rule})")
    sel = next((c for c in parent.candidates if c.candidate_id == derived.candidate_id), None)
    if derived.spec_sha256 != (sel.spec_sha256 if sel is not None else None):
        problems.append("the candidate's spec hash is not the parent's")
    if derived.same_as_parent_selection != (
        derived.candidate_id is not None and derived.candidate_id == parent.selected_id
    ):
        problems.append("same_as_parent_selection does not match the parent's selection")
    if derived.dm1a_promoted != parent.dm1a_promoted:
        problems.append("dm1a_promoted differs from the parent's")
    reports = {int(s): r for s, r in derived.replays.items()}
    reused = reuses_parent_replays(derived.arm, parent, derived.candidate_id)
    expected = () if reused or derived.candidate_id is None else arm.seeds
    if set(reports) != set(expected):
        problems.append(f"replays cover seeds {sorted(reports)}, expected {sorted(expected)}")
    for seed, r in sorted(reports.items()):
        if r.episode_seed != seed or r.candidate_id != derived.candidate_id:
            problems.append(f"replay {seed}: the report is for another seed or candidate")
    spec = (
        as_built(
            SceneSpec.model_validate(parent.specs[sel.spec_sha256]), derived.replay_template_sha256
        )
        if sel is not None and sel.spec_sha256 in parent.specs and reports
        else None
    )
    problems.extend(
        replay_input_problems(
            spec,
            reports,
            derived.replay_inputs,
            derived.replay_receipts,
            dm1a_promoted=derived.dm1a_promoted,
            template_recorded=derived.replay_template_sha256 is not None,
        )
    )
    d = dvc(_parent_reports(parent) if reused else reports, built=derived.candidate_id is not None)
    if (d.valid, {str(s): v for s, v in d.per_seed.items()}) != (
        derived.dvc.valid,
        derived.dvc.per_seed,
    ):
        problems.append(f"DVC recomputes to {d.valid} {d.per_seed}")
    return problems


def derived_path(run_dir: Path, arm: str) -> Path:
    return run_dir / f"{DERIVED_PREFIX}{arm}.json"


def write_derived(path: Path, record: DerivedRecordV2) -> None:
    if not path.name.startswith(DERIVED_PREFIX):
        raise ValueError(f"a derived record's file name starts with {DERIVED_PREFIX!r}")
    write_once(path, record.canonical_json())


def load_derived(directory: Path) -> list[DerivedRecordV2]:
    """Every ``derived_*.json`` under ``directory`` (recursively), in path order."""
    return [
        DerivedRecordV2.model_validate(loads_strict(p.read_bytes()))
        for p in sorted(directory.rglob(f"{DERIVED_PREFIX}*.json"))
    ]
