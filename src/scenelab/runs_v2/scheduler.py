"""The run scheduler for the MA family and S*-struct (03 §9.1 to §9.3; backlog item S3-B14).

Deterministic code, not a model (03 principle 7).  Each round: execute, verify, critique, rank the
visible-valid candidates, and propose at most three children from the top two parents (the ranker's
top two visible-valid candidates, the remaining slots filled by the highest ``Q_det``).  A child of a
parent that failed a visible gate is a debug child, otherwise a refine child; at most two debug
descendants per root.  The run stops at the first of: 8 in-loop executions, any cap, or a
visible-valid candidate existing while the last round produced no higher ``Q_det``.  Selection
applies also when a cap binds: the ranker's winner among visible-valid candidates, else the highest
``Q_det``.  S*-struct runs the same rounds in one context; its "ranker" is its own choice and an
accepted ``submit_final`` wins.

The roles (planners, critics, evolution, ranker) and the executor are supplied as callables, so this
module never calls a model or Unity itself; every proposal passes the shared validator of 03 §7.6
before it can be executed.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.diffengine import Diff
from scenelab.contracts.v2.errors import PatchRejectedError, PatchRejection
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_patch, validate_root
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.runs_v2.btl import Judgement
from scenelab.runs_v2.caps import Budget, CapName
from scenelab.runs_v2.visibility import CellId, VisibleReport, q_det, visible_report, visible_valid

ChildKind = Literal["root", "debug", "refine"]
CHILDREN_PER_ROUND = 3
PARENTS_PER_ROUND = 2
ROOTS_TRACK_G = 3


@dataclass(frozen=True)
class Cost:
    calls: int = 0
    usd: Decimal = Decimal("0")
    turns: int = 0
    input_tokens: int = 0  # Study 2 caps construction tokens (03 §4.5)
    output_tokens: int = 0


def stamp_conformance(cand: Candidate, diff: Diff | None, roles: object) -> None:
    """The patch's declared events (from the validated child's diff) and the gate the roles last predicted (the MA
    family keeps its evolution draft's ``predicted_gate``; other roles keep none)."""
    if diff is not None:
        cand.declared_events = sorted(e.value for e in diff.declared)
    predicted = getattr(roles, "last_predicted_gate", None)
    cand.predicted_gate = predicted if isinstance(predicted, str) else None


@dataclass(frozen=True)
class AskedJudgement:
    """One pairwise verdict of the MA ranker as the run asked it: the in-loop executions completed by then and the
    index in ``rankings`` of the ranking call that asked it.  Stored so BTL can be refit on any subset of candidates
    (C1's execution-matched sensitivity, ``runs_v2.derived``)."""

    judgement: Judgement[UUID]
    executions: int
    ranking: int


@dataclass
class Candidate:
    candidate_id: UUID
    spec: SceneSpec
    spec_sha256: str
    root_id: UUID
    parent_id: UUID | None
    kind: ChildKind
    round: int
    report: GateReport | None = None
    view: VisibleReport | None = None
    shared_root: bool = False  # the Track R seeded root: precomputed, shared, uncounted
    exec_index: int | None = None  # 0-based order of in-loop executions (None: not run in-loop)
    chain: int | None = None  # the Track R baselines' chain (A: 1; Bx3: 1 to 3); None elsewhere
    # model calls charged before its in-loop execution (the token axis)
    calls_before: int | None = None
    # The conformance check (06 §4.3, 03 §7.3): the patch's declared events and, for the MA family, the gate its
    # evolution predicted; None for roots and for cells that do not state them.
    declared_events: list[str] | None = None
    predicted_gate: str | None = None

    @property
    def executed(self) -> bool:
        return self.report is not None

    def eligible(self) -> bool:
        return self.view is not None and visible_valid(self.view)

    def score(self) -> tuple[int, float]:
        return q_det(self.view) if self.view is not None else (-1, 0.0)


class Roles(Protocol):
    """The cell's model roles.  Each returns its result and what it cost."""

    def roots(self, n: int) -> tuple[Sequence[SceneSpec | Mapping[str, Any]], Cost]:
        """Round-0 roots as proposed: a scene that fails the schema is refused by the shared
        validator here, typed ``SPEC_INVALID`` (FM4's spec-invalid rate), not dropped by the role."""
        ...

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]: ...

    def critique(self, candidates: Sequence[Candidate]) -> Cost: ...

    def rank(self, eligible: Sequence[Candidate]) -> tuple[list[UUID], Cost]: ...


Executor = Callable[[SceneSpec, UUID], GateReport]


@dataclass
class RunResult:
    cell: CellId
    candidates: list[Candidate]
    rejections: list[PatchRejection]
    selected: Candidate | None
    selection_rule: str
    binding_cap: CapName | None
    stop_reason: str
    budget: Budget
    rounds: int
    events: list[str] = field(default_factory=list)
    rankings: list[list[UUID]] = field(default_factory=list)
    first_rank: list[UUID] | None = None
    # The MA ranker's pairwise verdicts (None for cells whose roles keep none).
    judgements: list[AskedJudgement] | None = None
    # The GoalSpec's protected ids (IDR, 06 §4.3); every producer of a result fills it.
    protected_ids: list[str] | None = None
    # The Track R baselines (runs_v2.baselines): each chain's representative and what it spent.
    chain_selected: dict[int, UUID] = field(default_factory=dict)
    chain_spend: dict[int, dict[str, Any]] = field(default_factory=dict)


@dataclass
class RunScheduler:
    cell: CellId
    roles: Roles
    execute: Executor
    budget: Budget
    catalogue: Catalogue
    goal: GoalSpec
    role_name: str = "all"  # Study 1 planners and evolution write every class
    roots: int = ROOTS_TRACK_G  # Study 2: two roots per run (proposed; fixed in Prereg-2)
    candidates: list[Candidate] = field(default_factory=list)
    rejections: list[PatchRejection] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    _debug_count: dict[UUID, int] = field(default_factory=dict)
    _improved: bool = True
    _last_rank: list[UUID] = field(default_factory=list)
    rankings: list[list[UUID]] = field(default_factory=list)  # every ranking, in order
    first_rank: list[UUID] | None = None  # the ranking of the round-0 roots (MA-1shot)
    judgements: list[AskedJudgement] | None = (
        None  # the ranker's pairwise verdicts, when its roles keep them
    )
    # S*-struct: the candidate its context submitted and the recomputed gates accepted, if any; it
    # ends the run and is selected (06 §3).  The MA family has no submit_final.
    accepted_final: Callable[[], Candidate | None] | None = None

    def _final(self) -> Candidate | None:
        return self.accepted_final() if self.accepted_final is not None else None

    # -- helpers -----------------------------------------------------------------------------
    def _charge(self, cost: Cost) -> None:
        self.budget.record_calls(cost.calls, cost.usd, turns=cost.turns)

    def _seen(self) -> set[str]:
        return {c.spec_sha256 for c in self.candidates}

    def _run_job(self, cand: Candidate) -> bool:
        if self.budget.execution_blocked() is not None:
            return False
        cand.calls_before = self.budget.model_calls
        report = self.execute(cand.spec, cand.candidate_id)
        cand.exec_index = self.budget.executions
        self.budget.record_execution(report.worker_seconds)
        cand.report = report
        cand.view = visible_report(report, self.cell)
        return True

    def _rank(self, eligible: Sequence[Candidate]) -> list[UUID]:
        """Ask the ranker, charge it, record the ranking and the pairwise verdicts the call added (the MA
        roles keep them in ``judgements``; other cells' roles keep none)."""
        kept = getattr(self.roles, "judgements", None)
        before = len(kept) if isinstance(kept, list) else 0
        order, cost = self.roles.rank(eligible)
        self._charge(cost)
        self.rankings.append(list(order))
        if isinstance(kept, list):
            if self.judgements is None:
                self.judgements = []
            self.judgements.extend(
                AskedJudgement(j, self.budget.executions, len(self.rankings) - 1)
                for j in kept[before:]
            )
        return list(order)

    def _best(self, pool: Sequence[Candidate]) -> Candidate | None:
        """Highest Q_det; ties go to the earlier candidate (deterministic)."""
        best: Candidate | None = None
        for c in pool:
            if best is None or c.score() > best.score():
                best = c
        return best

    # -- round 0 -----------------------------------------------------------------------------
    def start(self, *, seeded_root: Candidate | None = None) -> None:
        """Track R passes its precomputed seeded root (already executed, uncounted); Track G asks
        the planners for three roots (Study 2: the organisation for ``roots`` roots)."""
        if seeded_root is not None:
            seeded_root.shared_root = True
            if seeded_root.report is not None:
                seeded_root.view = visible_report(seeded_root.report, self.cell)
            self.candidates.append(seeded_root)
            self.log.append("round 0: shared seeded root")
            self._critique_round(0)
            return
        if self.budget.call_blocked(self.roots) is not None:
            return
        specs, cost = self.roles.roots(self.roots)
        self._charge(cost)
        for spec in specs:
            try:
                child = validate_root(
                    spec, catalogue=self.catalogue, goal=self.goal, seen_spec_hashes=self._seen()
                )
            except PatchRejectedError as exc:
                self.rejections.append(exc.to_rejection())
                continue
            cid = uuid4()
            cand = Candidate(cid, child.spec, child.spec_sha256, cid, None, "root", 0)
            self.candidates.append(cand)
            self._run_job(cand)
        self.log.append(f"round 0: {len(specs)} roots proposed")
        self._critique_round(0)

    def _critique_round(self, n: int) -> list[Candidate]:
        """Critique the candidates executed in round ``n`` (MA: two critics at concurrency 2;
        S*-struct: its own critique of the pushed bundle) before anything ranks or extends them."""
        executed = [c for c in self.candidates if c.executed and c.round == n]
        if executed and self.budget.call_blocked(1) is None:
            self._charge(self.roles.critique(executed))
        return executed

    # -- later rounds ------------------------------------------------------------------------
    def _parents(self) -> list[Candidate]:
        executed = [c for c in self.candidates if c.executed]
        eligible = [c for c in executed if c.eligible()]
        chosen: list[Candidate] = []
        if eligible and self.budget.call_blocked(1) is None:
            order = self._rank(eligible)
            self._last_rank = order
            by_id = {c.candidate_id: c for c in eligible}
            chosen = [by_id[i] for i in order if i in by_id][:PARENTS_PER_ROUND]
        if self.first_rank is None:
            self.first_rank = list(self._last_rank) if eligible else []
        rest = [c for c in executed if c not in chosen]
        while len(chosen) < PARENTS_PER_ROUND and rest:
            best = self._best(rest)
            assert best is not None
            chosen.append(best)
            rest.remove(best)
        return chosen

    def round(self, n: int) -> bool:
        """Run one refinement round; False when nothing could be proposed or executed."""
        parents = self._parents()
        if not parents:
            return False
        before = self._best([c for c in self.candidates if c.executed])
        best_before = before.score() if before is not None else None
        executed_any = False
        for slot in range(CHILDREN_PER_ROUND):
            parent = parents[slot % len(parents)]
            assert parent.view is not None
            kind: ChildKind = "debug" if not visible_valid(parent.view) else "refine"
            if (
                kind == "debug"
                and self._debug_count.get(parent.root_id, 0)
                >= self.budget.caps.debug_descendants_per_root
            ):
                self.log.append(f"round {n}: debug cap reached for root {parent.root_id}")
                continue
            if (
                self.budget.call_blocked(1) is not None
                or self.budget.execution_blocked() is not None
                or self._final() is not None
            ):
                break
            patch, cost = self.roles.child(parent, kind)
            self._charge(cost)
            if patch is None:
                continue
            try:
                child = validate_patch(
                    parent.spec,
                    patch,
                    catalogue=self.catalogue,
                    write_map=WRITE_MAPS["all"],
                    role=self.role_name,
                    root_id=parent.root_id,
                    goal=self.goal,
                    seen_spec_hashes=self._seen(),
                )
            except PatchRejectedError as exc:
                self.rejections.append(exc.to_rejection())
                continue
            cand = Candidate(
                uuid4(), child.spec, child.spec_sha256, parent.root_id, parent.candidate_id, kind, n
            )
            stamp_conformance(cand, child.diff, self.roles)
            self.candidates.append(cand)
            if kind == "debug":
                self._debug_count[parent.root_id] = self._debug_count.get(parent.root_id, 0) + 1
            executed_any = self._run_job(cand) or executed_any
        executed = self._critique_round(n)
        best_round = self._best(executed)
        self._improved = best_round is not None and (
            best_before is None or best_round.score() > best_before
        )
        return executed_any

    # -- the whole run -----------------------------------------------------------------------
    def run(self, *, seeded_root: Candidate | None = None, max_rounds: int = 16) -> RunResult:
        if isinstance(getattr(self.roles, "judgements", None), list):
            self.judgements = []
        self.start(seeded_root=seeded_root)
        stop = "no candidate"
        rounds = 0
        for n in range(1, max_rounds + 1):
            if self._final() is not None:
                stop = "accepted submit_final"
                break
            if self.budget.binding is not None:
                stop = f"cap: {self.budget.binding}"
                break
            if self.budget.execution_blocked() is not None:
                stop = f"cap: {self.budget.binding}"
                break
            eligible = [c for c in self.candidates if c.executed and c.eligible()]
            if eligible and n > 1 and not self._improved:
                stop = "visible-valid and no higher Q_det in the last round"
                break
            rounds = n
            if not self.round(n):
                stop = (
                    f"cap: {self.budget.binding}" if self.budget.binding else "nothing executable"
                )
                break
        else:
            stop = "round limit"
        if self._final() is not None:
            stop = "accepted submit_final"
        selected, rule = self.select()
        return RunResult(
            cell=self.cell,
            candidates=self.candidates,
            rejections=self.rejections,
            selected=selected,
            selection_rule=rule,
            binding_cap=self.budget.binding,
            stop_reason=stop,
            budget=self.budget,
            rounds=rounds,
            events=self.log,
            rankings=self.rankings,
            first_rank=self.first_rank,
            judgements=self.judgements,
            protected_ids=list(self.goal.protected_ids),
        )

    def select(self) -> tuple[Candidate | None, str]:
        """03 §9.3: the ranker's winner among visible-valid candidates, else the highest Q_det.
        Selection applies when a cap has bound too: the ranker is asked once more if a call still
        fits, otherwise its last ranking decides."""
        final = self._final()
        if final is not None:
            return final, "accepted submit_final"
        executed = [c for c in self.candidates if c.executed]
        eligible = [c for c in executed if c.eligible()]
        if eligible:
            order = self._last_rank
            if self.budget.call_blocked(1) is None:
                order = self._rank(eligible)
            by_id = {c.candidate_id: c for c in eligible}
            for cid in order:
                if cid in by_id:
                    return by_id[cid], "ranker winner among visible-valid"
            best = self._best(eligible)
            return best, "highest Q_det among visible-valid (no ranking covers them)"
        best = self._best(executed)
        return best, "highest Q_det" if best is not None else "nothing built"
