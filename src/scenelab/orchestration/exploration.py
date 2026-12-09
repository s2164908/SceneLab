"""Exploration rounds for conditions D, E and F (plan T13/T14, scheduler algorithm in section 3).

A round is the set of candidates whose jobs have all finished. For D-F the pipeline hands a finished
round here instead of replaying the best candidate straight away:

1. **rank** the round's eligible candidates (plus the previous round's winner, so a child is judged
   against the incumbent) with the bounded tournament: at most 6 pairwise comparisons per round and 18
   per run, one reversed repeat, terminal ties and abstains; the decision is persisted.
2. **decide** whether to go on: stop exploring when the round cap is reached, the candidate cap is
   spent, or two completed rounds improved the numeric score by less than 0.02. Condition F also asks
   the meta-reviewer, whose deterministic policy can only be stricter than the model.
3. **branch**: ask the evolution agent for one proposal per top-ranked parent (at most three), keep
   those that apply cleanly and fit the remaining caps, and request them as children of the next
   round. Condition E and F first retrieve cited primary sources for a concrete unresolved question.
4. **replay** the global best once exploring stops (or no child could be created).

Every step re-reads PostgreSQL and is idempotent: a round that already has a ranking is not ranked
again, a round that already requested children does not request them twice, and a model call that
fails is recorded and replaced by the deterministic fallback instead of stopping the run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import select

from scenelab.agents.search import SearchUnavailableError, search_skip_reason
from scenelab.contracts.agents import (
    AgentRole,
    Critique,
    MutationProposal,
    RankingDecision,
    SearchResult,
)
from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.errors import BudgetExhaustedError, ErrorCode, SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.evidence import EvidenceManifest, JobKind, JobStatus
from scenelab.contracts.goals import GoalSpec, Question
from scenelab.contracts.ports import EligibleCandidate
from scenelab.contracts.runs import BudgetLimits, CandidateStatus, CandidateView, RunStatus
from scenelab.contracts.scene import SceneSpec, apply_scene_patch
from scenelab.evidence.verify import evaluate_hard_gates
from scenelab.models.redact import redact
from scenelab.orchestration.ranking import (
    MAX_CHILDREN_PER_ROUND,
    PAIRWISE_PER_ROUND,
    PAIRWISE_PER_RUN,
    order_candidates,
    select_children,
    stalled,
)
from scenelab.orchestration.replay import FINAL_SEEDS
from scenelab.storage.models import (
    CandidateRow,
    CritiqueRow,
    EventRow,
    JobRow,
    RankingRow,
    RunRow,
    TaskRow,
)


@dataclass
class _Snapshot:
    run_id: UUID
    goal: GoalSpec
    condition: str
    budget: BudgetLimits
    candidates: list[CandidateRow]
    eligible: list[CandidateRow]
    current_round: int
    decisions: dict[int, RankingDecision]
    critiques: dict[UUID, list[Critique]]
    manifests: dict[UUID, EvidenceManifest]
    explored_rounds: set[int]
    task_keys: set[str] = field(default_factory=set)


class Exploration:
    """The round-closing logic of the tournament conditions; owned by one :class:`RunPipeline`."""

    def __init__(self, pipeline: Any) -> None:
        self._p = pipeline

    # --- entry ------------------------------------------------------------------------------------
    def close_round(self, run_id: UUID, summary: Any) -> None:
        snapshot = self._snapshot(run_id)
        if snapshot is None or not snapshot.eligible:
            return
        round_index = snapshot.current_round
        decision = snapshot.decisions.get(round_index)
        if decision is None:
            decision = self._rank(run_id, snapshot, summary)
            snapshot.decisions[round_index] = decision
        scores = self._round_scores(snapshot)
        action, reason = self._action(run_id, snapshot, decision, scores, summary)
        if action == "continue" and round_index not in snapshot.explored_rounds:
            requested = self._branch(run_id, snapshot, decision, summary)
            if requested:
                summary.steps.append(f"explore:round{round_index}:{reason}")
                return
            reason = "no child could be created"
        elif action == "continue":
            return  # children for this round were already requested; wait for them to run
        winner = decision.winner_id or self._best_eligible(snapshot)
        self._replay(run_id, winner, reason, summary)

    @staticmethod
    def _best_eligible(snapshot: _Snapshot) -> UUID | None:
        ranked = sorted(snapshot.eligible, key=lambda c: (-(c.rank_score or 0.0), str(c.id)))
        return ranked[0].id if ranked else None

    # --- reading --------------------------------------------------------------------------------------
    def _snapshot(self, run_id: UUID) -> _Snapshot | None:
        with self._p.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None or run.status != RunStatus.EXPLORING.value or run.goal_json is None:
                return None
            candidates = list(
                tx.scalars(
                    select(CandidateRow)
                    .where(CandidateRow.run_id == run_id)
                    .order_by(CandidateRow.created_at)
                )
            )
            rankings = list(
                tx.scalars(
                    select(RankingRow)
                    .where(RankingRow.run_id == run_id)
                    .order_by(RankingRow.created_at)
                )
            )
            critique_rows = list(
                tx.scalars(select(CritiqueRow).where(CritiqueRow.run_id == run_id))
            )
            jobs = list(
                tx.scalars(
                    select(JobRow).where(
                        JobRow.run_id == run_id,
                        JobRow.kind == JobKind.REFERENCE.value,
                        JobRow.status == JobStatus.SUCCEEDED.value,
                        JobRow.manifest_json.is_not(None),
                    )
                )
            )
            events = list(
                tx.scalars(
                    select(EventRow).where(
                        EventRow.run_id == run_id, EventRow.type == EventType.CHILD_REQUESTED.value
                    )
                )
            )
            task_keys = {
                task.idempotency_key
                for task in tx.scalars(select(TaskRow).where(TaskRow.run_id == run_id))
            }
            goal = GoalSpec.model_validate(run.goal_json)
            condition, budget = run.condition, BudgetLimits.model_validate(run.budget_json)
        critiques: dict[UUID, list[Critique]] = {}
        for row in critique_rows:
            critiques.setdefault(row.candidate_id, []).append(
                Critique.model_validate(row.output_json)
            )
        decisions: dict[int, RankingDecision] = {}
        for ranking in rankings:
            decision = RankingDecision.model_validate(ranking.output_json)
            decisions[decision.round] = decision
        return _Snapshot(
            run_id=run_id,
            goal=goal,
            condition=condition,
            budget=budget,
            candidates=candidates,
            eligible=[c for c in candidates if c.status == CandidateStatus.ELIGIBLE.value],
            current_round=max((c.round for c in candidates), default=0),
            decisions=decisions,
            critiques=critiques,
            manifests={
                job.candidate_id: EvidenceManifest.model_validate(job.manifest_json) for job in jobs
            },
            explored_rounds={
                int(event.payload_json["explore_round"])
                for event in events
                if "explore_round" in event.payload_json
            },
            task_keys=task_keys,
        )

    @staticmethod
    def _round_scores(snapshot: _Snapshot) -> list[float]:
        """The best numeric score of each round that has an eligible candidate, in round order."""
        scores: list[float] = []
        for round_index in range(snapshot.current_round + 1):
            values = [
                float(c.rank_score or 0.0) for c in snapshot.eligible if c.round == round_index
            ]
            if values:
                scores.append(max(values))
        return scores

    # --- ranking --------------------------------------------------------------------------------------
    def _view(self, row: CandidateRow, snapshot: _Snapshot) -> EligibleCandidate | None:
        manifest = snapshot.manifests.get(row.id)
        if manifest is None:
            return (
                None  # an eligible candidate always has a committed manifest; skip if it does not
            )
        gates = evaluate_hard_gates(manifest, self._p.reader)
        return EligibleCandidate(
            candidate_id=row.id,
            manifest_sha256=manifest.sha256(),
            hard_gate_report_id=gates.report_id,
            numeric_score=float(row.rank_score or 0.0),
            critiques=tuple(snapshot.critiques.get(row.id, [])),
        )

    def _pool(self, snapshot: _Snapshot) -> list[EligibleCandidate]:
        """This round's eligible candidates plus the previous round's winner (the incumbent)."""
        round_index = snapshot.current_round
        rows = [c for c in snapshot.eligible if c.round == round_index]
        previous = snapshot.decisions.get(round_index - 1)
        if previous is not None and previous.winner_id is not None:
            incumbent = next((c for c in snapshot.eligible if c.id == previous.winner_id), None)
            if incumbent is not None and incumbent not in rows:
                rows.append(incumbent)
        views = [self._view(row, snapshot) for row in rows]
        return [view for view in views if view is not None]

    def _rank(self, run_id: UUID, snapshot: _Snapshot, summary: Any) -> RankingDecision:
        round_index = snapshot.current_round
        pool = self._pool(snapshot)
        prior = sum(len(d.pairwise_comparisons) for d in snapshot.decisions.values())
        note: list[str] = []
        decision: RankingDecision
        if len(pool) >= 2 and self._p.ranker is not None:
            try:
                with self._p._agent_task(
                    run_id, AgentRole.RANKER, f"rank:{run_id}:{round_index}"
                ) as context:
                    decision = self._p.ranker.rank_round(
                        pool,
                        round_index,
                        context,
                        prior_comparisons=prior,
                        per_round=PAIRWISE_PER_ROUND,
                        per_run=PAIRWISE_PER_RUN,
                    )
            except SceneLabError as exc:
                note.append(f"ranking model unavailable ({exc.code}); ordered by numeric score")
                decision = self._by_score(pool, round_index, note)
        else:
            decision = self._by_score(pool, round_index, note)
        self._persist_ranking(run_id, decision, pool)
        summary.steps.append(f"rank:round{round_index}:{len(decision.pairwise_comparisons)}")
        return decision

    @staticmethod
    def _by_score(
        pool: list[EligibleCandidate], round_index: int, notes: list[str]
    ) -> RankingDecision:
        ordering = order_candidates(pool, [])
        return RankingDecision(
            round=round_index,
            eligible_candidate_ids=[c.candidate_id for c in pool],
            hard_gate_report_ids=[c.hard_gate_report_id for c in pool],
            numeric_scores={str(c.candidate_id): c.numeric_score for c in pool},
            pairwise_comparisons=[],
            ordered_candidate_ids=ordering,
            winner_id=ordering[0] if ordering else None,
            uncertainties=notes[:16],
        )

    def _persist_ranking(
        self, run_id: UUID, decision: RankingDecision, pool: list[EligibleCandidate]
    ) -> None:
        with self._p.sessions.begin() as tx:
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None:
                return
            tx.add(
                RankingRow(
                    run_id=run_id,
                    invocation_id=None,
                    output_json=decision.model_dump(mode="json"),
                    input_hash=sha256_hex(
                        canonical_json_bytes(
                            {"round": decision.round, "pool": [c.manifest_sha256 for c in pool]}
                        )
                    ),
                    evidence_hashes=[c.manifest_sha256 for c in pool],
                    policy_version=self._p.policy.policy_version,
                    model_ids=[],
                )
            )
            self._p.repository.append_event(
                tx,
                run_id,
                run.revision,
                EventType.RANKING_RECORDED,
                {
                    "round": decision.round,
                    "winner_id": str(decision.winner_id) if decision.winner_id else None,
                    "comparisons": len(decision.pairwise_comparisons),
                },
            )

    # --- the decision to go on ---------------------------------------------------------------------------
    def _action(
        self,
        run_id: UUID,
        snapshot: _Snapshot,
        decision: RankingDecision,
        scores: list[float],
        summary: Any,
    ) -> tuple[str, str]:
        if snapshot.current_round >= snapshot.budget.exploration_rounds:
            return "replay", "exploration round cap reached"
        if len(snapshot.candidates) >= snapshot.budget.candidate_cap:
            return "replay", "candidate cap reached"
        if stalled(scores):
            return "replay", "no improvement of 0.02 in two completed rounds"
        if self._p.meta is not None and self._p.mechanisms_for(snapshot.condition).ensemble:
            verdict = self._meta_review(run_id, snapshot, decision, scores, summary)
            if verdict in {"replay", "stop"}:
                return "replay", f"meta-review chose {verdict}"
        return "continue", "continue"

    def _meta_review(
        self,
        run_id: UUID,
        snapshot: _Snapshot,
        decision: RankingDecision,
        scores: list[float],
        summary: Any,
    ) -> str:
        round_index = snapshot.current_round
        key = f"meta:{run_id}:{round_index}"
        if key in snapshot.task_keys:
            return self._stored_meta_action(run_id, key)
        leader = decision.winner_id
        critiques = snapshot.critiques.get(leader, []) if leader is not None else []
        with self._p._agent_task(
            run_id, AgentRole.META_REVIEW, key, after=(f"rank:{run_id}:{round_index}",)
        ) as context:
            review = self._p.meta.review(
                run_id=run_id,
                round=round_index,
                goal=snapshot.goal,
                critiques=critiques,
                rankings=[snapshot.decisions[r] for r in sorted(snapshot.decisions)],
                budget=self._p.replay.budget_usage(run_id),
                context=context,
                round_scores=scores,
            )
        payload = review.model_dump(mode="json")
        with self._p.sessions.begin() as tx:
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None:
                return review.action
            tx.add(
                TaskRow(
                    run_id=run_id,
                    candidate_id=None,
                    role="meta_review",
                    kind="decision",
                    status="SUCCEEDED",
                    input_hash=sha256_hex(canonical_json_bytes(payload)),
                    idempotency_key=key,
                    output_ref=json.dumps(payload, sort_keys=True),
                )
            )
            self._p.repository.append_event(
                tx,
                run_id,
                run.revision,
                EventType.TASK_COMPLETED,
                {"role": "meta_review", "round": round_index, "action": review.action},
            )
        summary.steps.append(f"meta-review:round{round_index}:{review.action}")
        return str(review.action)

    def _stored_meta_action(self, run_id: UUID, key: str) -> str:
        with self._p.sessions() as tx:
            task = tx.scalar(
                select(TaskRow).where(TaskRow.run_id == run_id, TaskRow.idempotency_key == key)
            )
            return (
                str(json.loads(task.output_ref or "{}").get("action", "continue"))
                if task
                else "continue"
            )

    # --- branching ---------------------------------------------------------------------------------------
    def _branch(
        self, run_id: UUID, snapshot: _Snapshot, decision: RankingDecision, summary: Any
    ) -> int:
        if self._p.evolution is None:
            return 0
        round_index = snapshot.current_round
        notes = self._search(run_id, snapshot, summary)
        known_ids = {str(getattr(note, "citation_id", note)) for note in notes}
        by_id = {c.id: c for c in snapshot.candidates}
        existing = {c.spec_hash for c in snapshot.candidates}
        proposals: list[MutationProposal] = []
        # Children land in the next round only if their parent is in this one. The incumbent from an
        # earlier round is ranked against them but is not refined again: its child would land in an
        # old round that already has a ranking.
        parent_ids = [
            parent_id
            for parent_id in decision.ordered_candidate_ids
            if parent_id in by_id and by_id[parent_id].round == round_index
        ]
        for parent_id in parent_ids[:MAX_CHILDREN_PER_ROUND]:
            parent = by_id[parent_id]
            proposal = self._propose(run_id, parent, snapshot, notes, known_ids, existing, summary)
            if proposal is not None:
                proposals.append(proposal)
        usage = self._p.replay.budget_usage(run_id)
        selected = select_children(decision, proposals, usage)
        if not selected:
            return 0
        with self._p.sessions.begin() as tx:
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None or run.status != RunStatus.EXPLORING.value:
                return 0
            for proposal in selected:
                self._p.repository.append_event(
                    tx,
                    run_id,
                    run.revision,
                    EventType.CHILD_REQUESTED,
                    {
                        "parent_id": str(proposal.parent_candidate_id),
                        "mutation": proposal.model_dump(mode="json"),
                        "explore_round": round_index,
                    },
                )
            run.exploration_round = max(run.exploration_round, round_index + 1)
        summary.children_created += len(selected)
        summary.steps.extend(f"explore-child-requested:{p.kind}" for p in selected)
        return len(selected)

    def _propose(
        self,
        run_id: UUID,
        parent: CandidateRow,
        snapshot: _Snapshot,
        notes: list[Any],
        known_ids: set[str],
        existing_hashes: set[str],
        summary: Any,
    ) -> MutationProposal | None:
        view = CandidateView(
            candidate_id=parent.id,
            run_id=run_id,
            parent_id=parent.parent_id,
            root_id=parent.root_id,
            kind=parent.kind,
            round=parent.round,
            status=CandidateStatus(parent.status),
            spec_sha256=parent.spec_hash,
            hard_gate_status=parent.hard_gate_status,
            rank_score=parent.rank_score,
            created_at=parent.created_at,
        )
        try:
            with self._p._agent_task(
                run_id,
                AgentRole.EVOLUTION,
                f"explore:{parent.id}:{snapshot.current_round}",
                after=(f"functional:{parent.id}",),
                candidate_id=parent.id,
            ) as context:
                proposal = self._p.evolution.mutate(
                    view,
                    snapshot.critiques.get(parent.id, []),
                    notes,
                    context,
                    **self._p.evolution_inputs(run_id, parent),
                )
        except SceneLabError as exc:
            summary.steps.append(f"explore-denied:{exc.code}:{exc.message[:120]}")
            return None
        if proposal.kind not in {"refine", "explore"}:
            summary.steps.append("explore-rejected:wrong-kind")
            return None
        if any(cited not in known_ids for cited in proposal.search_result_ids):
            summary.steps.append("explore-rejected:unknown-citation")
            return None
        try:
            child = apply_scene_patch(SceneSpec.model_validate(parent.spec_json), proposal.patches)
        except (SceneLabError, ValueError) as exc:
            code = getattr(exc, "code", "SPEC_INVALID")
            message = getattr(exc, "message", None) or str(exc)
            summary.steps.append(f"explore-denied:{code}:{message[:120]}")
            return None
        if child.sha256() in existing_hashes:
            summary.steps.append("explore-rejected:duplicate-spec")
            return None
        existing_hashes.add(child.sha256())
        return proposal

    # --- targeted search (E, F) ------------------------------------------------------------------------------
    def _search(self, run_id: UUID, snapshot: _Snapshot, summary: Any) -> list[SearchResult]:
        """One cited retrieval per concrete clarification question, only where the condition allows.

        Returns every source retrieved so far in this run (at most three), so a later round's children
        can still cite what an earlier round found.
        """
        if not self._p.mechanisms_for(snapshot.condition).targeted_search:
            return []
        notes = self._stored_notes(run_id, summary)
        question = self._open_question(snapshot)
        while question is not None:
            skip_reason = search_skip_reason(question)
            if skip_reason is None:
                break
            self._store_search(run_id, question, [], skip_reason=skip_reason)
            snapshot.task_keys.add(f"search:{run_id}:{question.question_id}")
            summary.steps.append(f"search-skipped:{question.question_id}:{skip_reason}")
            question = self._open_question(snapshot)
        if question is None or len(notes) >= 3:
            return notes
        key = f"search:{run_id}:{question.question_id}"
        error: SceneLabError | None = None
        if self._p.search is None:
            summary.steps.append("search-unavailable:no-search-port")
            error = SceneLabError("no search port is configured", code=ErrorCode.SEARCH_UNAVAILABLE)
            results = []
        else:
            try:
                with self._p._agent_task(run_id, AgentRole.SEARCH, key) as context:
                    results = list(self._p.search.resolve(question, context))
            except BudgetExhaustedError as exc:
                # The run's own cap refused the call that writes the query: a budget outcome, not
                # an unavailable search. It is recorded first, so a resumed run does not ask again,
                # and the pipeline then ends the run for that cap as it does for any other role.
                self._store_search(run_id, question, [], error=exc)
                snapshot.task_keys.add(key)
                summary.steps.append(f"search-denied:{exc.code}:{exc.cap}")
                raise
            except SceneLabError as exc:
                summary.steps.append(f"search-unavailable:{exc.code}")
                error, results = exc, []
        results, _ = self._unique_sources(results, existing=notes)
        results = results[: 3 - len(notes)]
        if not results and error is None:
            error = SceneLabError(
                "no new source evidence was retrieved", code=ErrorCode.SEARCH_UNAVAILABLE
            )
        self._store_search(run_id, question, results, error=error)
        snapshot.task_keys.add(key)
        summary.steps.append(f"search:{question.question_id}:{len(results)}")
        return [*notes, *results]

    def _store_search(
        self,
        run_id: UUID,
        question: Question,
        results: list[SearchResult],
        *,
        error: SceneLabError | None = None,
        skip_reason: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "schema_version": "2",
            "question": question.model_dump(mode="json"),
            "results": [result.model_dump(mode="json") for result in results],
        }
        if error is not None:
            failure: dict[str, Any] = {
                "code": str(error.code),
                "message": redact(" ".join(error.message.split()), limit=499),
            }
            if isinstance(error, SearchUnavailableError) and error.diagnostics:
                # What was sent and what answered, bounded and redacted when the error was built.
                # An additive key: readers of rows written before it existed are unaffected.
                failure["detail"] = error.diagnostics
            elif isinstance(error, BudgetExhaustedError):
                # Which cap refused the call, named as the run's budget stop names it.
                failure["detail"] = {"cap": error.cap} | {
                    name: value
                    for name, value in (("observed", error.observed), ("limit", error.limit))
                    if isinstance(value, int | float)
                }
            payload["error"] = failure
        if skip_reason is not None:
            payload["skip_reason"] = skip_reason
        with self._p.sessions.begin() as tx:
            tx.add(
                TaskRow(
                    run_id=run_id,
                    candidate_id=None,
                    role="search",
                    kind="retrieval",
                    status="SKIPPED" if skip_reason else "SUCCEEDED" if results else "FAILED",
                    input_hash=sha256_hex(question.text),
                    idempotency_key=f"search:{run_id}:{question.question_id}",
                    output_ref=json.dumps(payload, sort_keys=True),
                    error_code=str(error.code) if error else None,
                )
            )

    @staticmethod
    def _open_question(snapshot: _Snapshot) -> Question | None:
        """The first clarification question that has not been searched yet."""
        for question in snapshot.goal.uncertainties:
            if question.kind != "clarification":
                continue
            if f"search:{snapshot.run_id}:{question.question_id}" in snapshot.task_keys:
                continue
            return question
        return None

    def _stored_notes(self, run_id: UUID, summary: Any = None) -> list[SearchResult]:
        """Restore bounded source facts; old id-only receipts stay completed but supply no facts."""
        with self._p.sessions() as tx:
            tasks = list(
                tx.scalars(
                    select(TaskRow)
                    .where(
                        TaskRow.run_id == run_id,
                        TaskRow.role == "search",
                        TaskRow.kind == "retrieval",
                    )
                    .order_by(TaskRow.created_at)
                )
            )
        notes: list[SearchResult] = []
        for task in tasks:
            if task.status != "SUCCEEDED":
                continue
            try:
                payload = json.loads(task.output_ref or "[]")
                items = payload.get("results") if isinstance(payload, dict) else payload
                if not isinstance(items, list):
                    raise ValueError("stored search results are not a list")
                restored, invalid_content = self._unique_sources(items, existing=notes)
                notes.extend(restored[: 3 - len(notes)])
                if invalid_content and summary is not None:
                    reason = (
                        "legacy-content-missing"
                        if isinstance(payload, list)
                        else "invalid-saved-content"
                    )
                    summary.steps.append(f"search-evidence-unavailable:{reason}")
            except (ValueError, TypeError):
                if summary is not None:
                    summary.steps.append("search-evidence-unavailable:invalid-saved-content")
        return notes

    @staticmethod
    def _unique_sources(
        items: list[Any], *, existing: list[SearchResult]
    ) -> tuple[list[SearchResult], bool]:
        """Return valid unique facts and a validation flag, separate from benign deduplication."""
        seen = {note.citation_id for note in existing}
        results: list[SearchResult] = []
        invalid_content = False
        for item in items[:3]:
            try:
                result = SearchResult.model_validate(item)
            except (ValueError, TypeError):
                invalid_content = True
                continue
            if not result.excerpt.strip():
                invalid_content = True
                continue
            if result.citation_id in seen:
                continue
            seen.add(result.citation_id)
            results.append(result)
        return results, invalid_content

    # --- replay ----------------------------------------------------------------------------------------------
    def _replay(self, run_id: UUID, winner: UUID | None, reason: str, summary: Any) -> None:
        if winner is None:
            return
        self._p.replay.schedule_final_replay(run_id, winner, FINAL_SEEDS)
        summary.steps.append(f"replay-scheduled:{reason}")
