"""The Track R baselines A and Bx3 (01's cell table and §15; 03 §4.4, §6.1, §9; 06 §3; backlog item S3-B16).

* **Bx3**: "Three independent chains of Stage 2's condition B (execution feedback with values; no vision, no
  tournament) of at most 3, 3 and 2 executions; best chain selected.  Chain 1 read alone is B(k = 1)" (01).
  Each chain is its own functional critic and evolution contexts (``MARoles`` with vision off, one instance per
  chain, so a chain never sees another chain's findings), at full visibility without frames (04's evidence table).
* **A**: "A UniGen-like sequential role chain that sees only compile/import errors and the *names* of failed
  gates (Stage 2's variant A1)" (01).  On Track R, UniGen's planning, generation and automation stages are
  carried by the shared seeded root and the deterministic builder, so A is its debugging stage: evolution-only
  steps (03 §6.1: "A (debug from gate names)"), MA's evolution prompt with a names block in place of the
  findings, and its own earlier attempts (the manager's design judgment of 23 Oct).  A has no critic.

Both start from the shared seeded root (precomputed once per task, ``runs_v2.track_r``) and grow sequential
chains: each step's parent is the chain's latest executed candidate; a child is a debug child when its parent
fails a visible gate, else a refine child.  Every proposal passes the shared validator, exactly as in the
scheduler; a refused proposal costs its call, not an execution, and the chain re-asks the same parent with the
refusal shown while its call share lasts.  The chains run serially, 1 then 2 then 3, so a run-level cap (wall,
worker-seconds, dollars, calls) truncates only the later chains and chain 1 is never cut by Bx3's caps.

Stop (03 §9.2, read per chain): a chain ends at its execution cap, its call share, any run-level cap, or (Bx3)
when a visible-valid candidate exists in the chain and the last step raised no ``Q_det``; A ends at its first
visible-valid candidate (with names only there is nothing left to debug).  Selection is ``runs_v2.chains``'s.
Deterministic code; the roles and the executor are injected.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID, uuid4

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError, PatchRejection
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.validate import validate_patch
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.chains import (
    CHAIN_CALL_SHARES,
    CHAIN_EXECUTIONS,
    SPARE_CALLS,
    ChainCell,
    Step,
    best_chain,
    last_visible_valid,
    representative,
)
from scenelab.runs_v2.ma_roles import MARoles, _text
from scenelab.runs_v2.scheduler import (
    Candidate,
    ChildKind,
    Cost,
    Executor,
    RunResult,
    stamp_conformance,
)
from scenelab.runs_v2.visibility import q_det, visible_report, visible_valid


class ChainRoles(Protocol):
    """One chain's model roles; each call returns what it cost."""

    def wants_review(self, cand: Candidate) -> bool:
        """Whether ``review`` would call a model for this candidate (Bx3: its functional critic, when a visible gate
        fails; A: never)."""
        ...

    def review(self, cand: Candidate) -> Cost: ...

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]: ...

    def refused(self, parent: Candidate, rejection: PatchRejection) -> None: ...

    def executed(self, cand: Candidate) -> None: ...


def _refusal(rejection: PatchRejection) -> dict[str, Any]:
    return rejection.model_dump(mode="json")


@dataclass
class BChainRoles:
    """One Bx3 chain: Stage 2's condition B as MA's functional critic and evolution, in this chain's contexts only."""

    roles: MARoles
    _refusals: dict[UUID, list[dict[str, Any]]] = field(default_factory=dict)

    def wants_review(self, cand: Candidate) -> bool:
        # 03 §6: the functional critic is not called when every gate the cell sees passes.
        return cand.report is not None and not visible_valid(
            visible_report(cand.report, self.roles.cell)
        )

    def review(self, cand: Candidate) -> Cost:
        return self.roles.critique([cand])

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        return self.roles.child_after_refusals(
            parent, kind, self._refusals.get(parent.candidate_id, ())
        )

    def refused(self, parent: Candidate, rejection: PatchRejection) -> None:
        self._refusals.setdefault(parent.candidate_id, []).append(_refusal(rejection))

    def executed(self, cand: Candidate) -> None:
        return None


@dataclass
class NamesRoles(MARoles):
    """Cell A's role: MA's evolution, shown the parent's compile and import errors and the names of its failed gates
    (``visible_report`` at ``names``) in place of findings, and its own earlier attempts in the chain (each patch's
    operations and the names it produced, or the validator's refusal).  No critic, no value, no frame."""

    attempts: list[dict[str, Any]] = field(default_factory=list)
    _proposed: dict[UUID, dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.cell != "A" or self.vision:
            raise ValueError("NamesRoles is cell A's, without vision")

    def wants_review(self, cand: Candidate) -> bool:
        return False

    def review(self, cand: Candidate) -> Cost:
        return Cost()

    def _evidence_block(self, parent: Candidate) -> dict[str, Any]:
        assert parent.report is not None
        view = visible_report(parent.report, "A")
        return _text(
            {
                "live_findings": [],
                "failed_gates": {
                    "built": view.built,
                    "compile_errors": list(view.compile_errors),
                    "failed_gate_names": list(view.failed_gate_names),
                },
                "earlier_attempts": list(self.attempts),
            }
        )

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        patch, cost = super().child(parent, kind)  # refusals reach A as its earlier attempts
        if patch is not None:
            self._proposed[parent.candidate_id] = {
                "parent_id": str(parent.candidate_id),
                "ops": [op.model_dump(mode="json") for op in patch.ops],
            }
        return patch, cost

    def refused(self, parent: Candidate, rejection: PatchRejection) -> None:
        tried = self._proposed.pop(parent.candidate_id, {"parent_id": str(parent.candidate_id)})
        self.attempts.append({**tried, "refused": _refusal(rejection)})

    def executed(self, cand: Candidate) -> None:
        assert cand.parent_id is not None and cand.report is not None
        tried = self._proposed.pop(cand.parent_id, {"parent_id": str(cand.parent_id)})
        view = visible_report(cand.report, "A")
        self.attempts.append(
            {
                **tried,
                "candidate_id": str(cand.candidate_id),
                "result": {
                    "built": view.built,
                    "compile_errors": list(view.compile_errors),
                    "failed_gate_names": list(view.failed_gate_names),
                },
            }
        )


@dataclass
class _Spend:
    executions: int = 0
    model_calls: int = 0
    usd: Decimal = Decimal("0")
    stop: str = "not started"


@dataclass
class ChainRunner:
    """Runs cell A's one chain or Bx3's three from the shared seeded root (see the module docstring)."""

    cell: ChainCell
    chain_roles: Callable[[int], ChainRoles]
    execute: Executor
    budget: Budget
    catalogue: Catalogue
    goal: GoalSpec
    candidates: list[Candidate] = field(default_factory=list)
    rejections: list[PatchRejection] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    spend: dict[int, _Spend] = field(default_factory=dict)
    _spare_left: int = 0

    def __post_init__(self) -> None:
        self._spare_left = SPARE_CALLS[self.cell]

    def _seen(self, k: int) -> set[str]:
        """The specs a proposal in chain ``k`` may not repeat: the seeded root's and the chain's own.  Another chain's
        are not counted: the chains are independent, so two may well reach the same scene."""
        return {c.spec_sha256 for c in self.candidates if c.shared_root or c.chain == k}

    def _call_fits(self, k: int, calls: int = 1) -> bool:
        """Within chain ``k``'s call share plus whatever spare is left, and under the run's caps."""
        share = CHAIN_CALL_SHARES[self.cell][k - 1]
        used = self.spend[k].model_calls
        extra_spare = max(0, used + calls - share) - max(0, used - share)
        if extra_spare > self._spare_left:
            return False
        return self.budget.call_blocked(calls) is None

    def _charge(self, k: int, cost: Cost) -> None:
        share = CHAIN_CALL_SHARES[self.cell][k - 1]
        before = max(0, self.spend[k].model_calls - share)
        self.spend[k].model_calls += cost.calls
        self.spend[k].usd += cost.usd
        after = max(0, self.spend[k].model_calls - share)
        self._spare_left -= after - before
        self.budget.record_calls(cost.calls, cost.usd, turns=cost.turns)

    def _run_chain(self, k: int, root: Candidate) -> str:
        roles = self.chain_roles(k)
        cap = CHAIN_EXECUTIONS[self.cell][k - 1]
        spent = self.spend.setdefault(k, _Spend())
        parent = root
        steps: list[Candidate] = []
        best = q_det(root.view) if root.view is not None else None
        valid_seen = False
        review_due = True  # the root is reviewed in this chain's own context
        while True:
            if spent.executions >= cap:
                return "chain cap"
            if self.budget.execution_blocked() is not None:
                return f"cap: {self.budget.binding}"
            if review_due and roles.wants_review(parent):
                if not self._call_fits(k, 2):  # the review and the child it is for
                    return self._call_stop()
                self._charge(k, roles.review(parent))
            review_due = False
            if not self._call_fits(k):
                return self._call_stop()
            assert parent.view is not None
            kind: ChildKind = "debug" if not visible_valid(parent.view) else "refine"
            patch, cost = roles.child(parent, kind)
            self._charge(k, cost)
            if patch is None:
                if (
                    cost.calls == 0
                ):  # the role made no call (it refused to), so asking again cannot help
                    return "no proposal"
                self.log.append(f"chain {k}: no proposal for {str(parent.candidate_id)[:8]}")
                continue
            try:
                child = validate_patch(
                    parent.spec,
                    patch,
                    catalogue=self.catalogue,
                    write_map=WRITE_MAPS["all"],
                    role="all",
                    root_id=root.candidate_id,
                    goal=self.goal,
                    seen_spec_hashes=self._seen(k),
                )
            except PatchRejectedError as exc:
                rejection = exc.to_rejection()
                self.rejections.append(rejection)
                roles.refused(parent, rejection)
                self.log.append(f"chain {k}: proposal refused ({rejection.code})")
                continue
            cand = Candidate(
                uuid4(),
                child.spec,
                child.spec_sha256,
                root.candidate_id,
                parent.candidate_id,
                kind,
                len(steps) + 1,
                chain=k,
            )
            stamp_conformance(cand, child.diff, roles)
            self.candidates.append(cand)
            report = self.execute(cand.spec, cand.candidate_id)
            cand.exec_index = self.budget.executions
            self.budget.record_execution(report.worker_seconds)
            cand.report = report
            cand.view = visible_report(report, self.cell)
            spent.executions += 1
            steps.append(cand)
            roles.executed(cand)
            score = q_det(cand.view)
            raised = best is None or score > best
            best = score if raised else best
            if visible_valid(cand.view):
                if self.cell == "A":
                    return "visible-valid"
                if valid_seen and not raised:
                    return "visible-valid and no higher Q_det in the last step"
                valid_seen = True
            elif valid_seen and not raised:
                return "visible-valid and no higher Q_det in the last step"
            parent = cand
            review_due = True

    def _call_stop(self) -> str:
        return f"cap: {self.budget.binding}" if self.budget.binding else "call share"

    def run(self, *, seeded_root: Candidate) -> RunResult:
        seeded_root.shared_root = True
        seeded_root.chain = None
        if seeded_root.report is not None:
            seeded_root.view = visible_report(seeded_root.report, self.cell)
        self.candidates.append(seeded_root)
        stop = "no chain ran"
        for k in range(1, len(CHAIN_EXECUTIONS[self.cell]) + 1):
            if self.budget.binding is not None:
                break
            self.spend.setdefault(k, _Spend())
            stop = self._run_chain(k, seeded_root)
            self.spend[k].stop = stop
            self.log.append(f"chain {k}: {stop}")
        if self.budget.binding is not None:
            stop = f"cap: {self.budget.binding}"
        steps = {
            k: [
                Step(c.candidate_id, c.exec_index, c.view)
                for c in self.candidates
                if c.chain == k and c.exec_index is not None and c.view is not None
            ]
            for k in self.spend
        }
        by_id = {c.candidate_id: c for c in self.candidates}
        chain_selected: dict[int, UUID] = {}
        if self.cell == "A":
            sel_id, rule = last_visible_valid(steps.get(1, []), seeded_root.candidate_id)
        else:
            chain_selected = {
                k: representative(s, seeded_root.candidate_id) for k, s in steps.items()
            }
            reps = [
                (k, rid, by_id[rid].view)
                for k, rid in chain_selected.items()
                if by_id[rid].view is not None
            ]
            sel = best_chain([(k, rid, v) for k, rid, v in reps if v is not None])
            sel_id = sel if sel is not None else seeded_root.candidate_id
            rule = "the best chain by visible gates, then Q_det"
        return RunResult(
            cell=self.cell,
            candidates=self.candidates,
            rejections=self.rejections,
            selected=by_id.get(sel_id),
            selection_rule=rule,
            binding_cap=self.budget.binding,
            stop_reason=stop,
            budget=self.budget,
            rounds=max((len(s) for s in steps.values()), default=0),
            events=self.log,
            protected_ids=list(self.goal.protected_ids),
            chain_selected=chain_selected,
            chain_spend={
                k: {
                    "executions": s.executions,
                    "model_calls": s.model_calls,
                    "usd": str(s.usd),
                    "stop": s.stop,
                }
                for k, s in sorted(self.spend.items())
            },
        )
