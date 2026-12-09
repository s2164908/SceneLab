"""Transactional run graph: row locks, idempotency, immutable snapshots and event/outbox."""

from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from scenelab.callbacks import CallbackRegistry
from scenelab.contracts.agents import MutationProposal
from scenelab.contracts.common import hash_json, sha256_hex
from scenelab.contracts.errors import ApiErrorCode, ErrorCode, SceneLabError
from scenelab.contracts.events import EventType, EventView
from scenelab.contracts.evidence import TERMINAL_JOB_STATUSES, JobStatus
from scenelab.contracts.runs import (
    RUN_TRANSITIONS,
    TERMINAL_RUN_STATUSES,
    BudgetLimits,
    BudgetUsage,
    Caller,
    CallerRole,
    CandidateKind,
    CandidateView,
    CapUsage,
    ReplaySummary,
    RunRequest,
    RunStatus,
    RunView,
)
from scenelab.contracts.scene import SceneSpec, apply_scene_patch
from scenelab.models.ledger_postgres import invocation_usage
from scenelab.models.redact import redact
from scenelab.policy import Policy, load_policy
from scenelab.storage.models import CandidateRow, EventRow, JobRow, OutboxRow, RunRow

Transaction = Session
# Unity time is charged at each job's timeout: spent once the job ends, held while it waits or runs.
_WORKER_SPENT = frozenset(status.value for status in TERMINAL_JOB_STATUSES)
_WORKER_HELD = frozenset({JobStatus.READY.value, JobStatus.LEASED.value, JobStatus.RUNNING.value})
_KEY = re.compile(r"^[\x21-\x7e]{1,128}$")
_SECRET_FIELD = re.compile(
    r"(?i)(authorization|password|secret|credential|api[_-]?key|(?:access|auth|service)[_-]?token)$"
)


def require_key(key: str) -> str:
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise SceneLabError(
            "A nonempty Idempotency-Key of at most 128 visible ASCII characters is required",
            code=ApiErrorCode.VALIDATION_ERROR,
            field="Idempotency-Key",
        )
    return key


def sanitize_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if _SECRET_FIELD.search(k) else sanitize_payload(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [sanitize_payload(v) for v in value]
    if isinstance(value, str):
        return redact(value, limit=8000)
    return value


def validate_persisted_json(value: Any, field: str = "") -> None:
    """PostgreSQL JSONB requires UTF-8 without NUL, including nested text and keys."""
    if isinstance(value, str):
        try:
            if "\x00" in value:
                raise ValueError("NUL")
            value.encode("utf-8")
        except (ValueError, UnicodeError):
            raise SceneLabError(
                "Text must be valid UTF-8 without NUL characters",
                code=ApiErrorCode.VALIDATION_ERROR,
                field=field or "body",
            ) from None
    elif isinstance(value, dict):
        for key, item in value.items():
            validate_persisted_json(key, field or "body")
            validate_persisted_json(item, f"{field}.{key}" if field else key)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            validate_persisted_json(item, f"{field}[{index}]")


def worker_usage(tx: Session, run_id: UUID) -> tuple[float, float]:
    """A run's spent and held Unity worker-seconds, read from its job rows.

    The run row's ``worker_spent_s`` and ``worker_reserved_s`` columns are never written; the API's
    run view and a result's ``budget_usage`` both come from here, so they report one number.
    """
    rows = tx.execute(select(JobRow.status, JobRow.timeout_s).where(JobRow.run_id == run_id)).all()
    spent = sum(timeout for status, timeout in rows if status in _WORKER_SPENT)
    held = sum(timeout for status, timeout in rows if status in _WORKER_HELD)
    return float(spent), float(held)


class RunRepository:
    def __init__(
        self,
        engine: Engine,
        *,
        policy: Policy | None = None,
        callbacks: CallbackRegistry | None = None,
    ):
        self.engine = engine
        self.sessions = sessionmaker(engine, expire_on_commit=False)
        self.policy = policy or load_policy()
        self.callbacks = callbacks or CallbackRegistry.load()

    @contextmanager
    def transaction(self):
        with self.sessions.begin() as tx:
            yield tx

    @staticmethod
    def _run(tx: Transaction, run_id: UUID, *, lock: bool = False) -> RunRow:
        query = select(RunRow).where(RunRow.id == run_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        row = tx.scalar(query)
        if row is None:
            raise SceneLabError("Run not found", code=ApiErrorCode.NOT_FOUND, run_id=run_id)
        return row

    def authorize_read(self, run_id: UUID, caller: Caller) -> None:
        if caller.role not in {CallerRole.N8N, CallerRole.OPERATOR, CallerRole.SCHEDULER}:
            raise SceneLabError("Caller role cannot read runs", code=ApiErrorCode.FORBIDDEN)
        with self.transaction() as tx:
            row = self._run(tx, run_id)
            if caller.role == CallerRole.N8N and row.caller_id != caller.caller_id:
                raise SceneLabError(
                    "Caller cannot access this run", code=ApiErrorCode.FORBIDDEN, run_id=run_id
                )

    def create_run(self, request: RunRequest, caller: Caller, key: str) -> RunView:
        require_key(key)
        if caller.role not in {CallerRole.N8N, CallerRole.OPERATOR}:
            raise SceneLabError("Caller role cannot create runs", code=ApiErrorCode.FORBIDDEN)
        request = RunRequest.model_validate(request.model_dump(mode="json"))
        validate_persisted_json(request.to_jsonable())
        digest = request.sha256()
        with self.transaction() as tx:
            existing = tx.scalar(
                select(RunRow)
                .where(RunRow.caller_id == caller.caller_id, RunRow.idempotency_key == key)
                .with_for_update()
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise SceneLabError(
                        "Idempotency key was already used for a different request",
                        code=ApiErrorCode.IDEMPOTENCY_CONFLICT,
                        run_id=existing.id,
                    )
                return self._view(tx, existing)
            exceeded = request.budget.exceeded_by(self.policy.budget_ceiling)
            if exceeded:
                raise SceneLabError(
                    "Requested budget exceeds operator policy",
                    code=ErrorCode.POLICY_DENIED,
                    field=f"budget.{exceeded[0]}",
                )
            if request.callback_id:
                self.callbacks.require(request.callback_id)
            now = tx.execute(select(func.clock_timestamp())).scalar_one()
            new_id = uuid4()
            inserted = tx.scalar(
                insert(RunRow)
                .values(
                    id=new_id,
                    caller_id=caller.caller_id,
                    idempotency_key=key,
                    request_hash=digest,
                    request_json=request.to_jsonable(),
                    condition=request.condition,
                    prompt_hash=sha256_hex(request.prompt),
                    budget_json=request.budget.to_jsonable(),
                    created_at=now,
                    deadline_at=now + timedelta(seconds=request.budget.wall_time_s),
                )
                .on_conflict_do_nothing(index_elements=[RunRow.caller_id, RunRow.idempotency_key])
                .returning(RunRow.id)
            )
            row = tx.scalar(
                select(RunRow)
                .where(RunRow.caller_id == caller.caller_id, RunRow.idempotency_key == key)
                .with_for_update()
            )
            assert row is not None
            if row.request_hash != digest:
                raise SceneLabError(
                    "Idempotency key was already used for a different request",
                    code=ApiErrorCode.IDEMPOTENCY_CONFLICT,
                    run_id=row.id,
                )
            if inserted:
                self.append_event(
                    tx,
                    row.id,
                    0,
                    EventType.RUN_CREATED,
                    {"condition": request.condition, "request_hash": digest},
                )
            return self._view(tx, row)

    def get_run(self, run_id: UUID) -> RunView:
        with self.transaction() as tx:
            return self._view(tx, self._run(tx, run_id))

    def _view(self, tx: Transaction, row: RunRow) -> RunView:
        budget = BudgetLimits.model_validate(row.budget_json)
        count = (
            tx.scalar(
                select(func.count()).select_from(CandidateRow).where(CandidateRow.run_id == row.id)
            )
            or 0
        )
        active = (
            tx.scalar(
                select(func.count())
                .select_from(JobRow)
                .where(JobRow.run_id == row.id, JobRow.status.in_(["LEASED", "RUNNING"]))
            )
            or 0
        )
        now = tx.execute(select(func.clock_timestamp())).scalar_one()
        elapsed = max(0.0, min(float(budget.wall_time_s), (now - row.created_at).total_seconds()))
        inference_spent, inference_reserved = invocation_usage(tx, row.id)
        worker_spent, worker_reserved = worker_usage(tx, row.id)
        return RunView(
            run_id=row.id,
            status=row.status,
            revision=row.revision,
            created_at=row.created_at,
            deadline_at=row.deadline_at,
            budget_usage=BudgetUsage(
                candidates=CapUsage(cap=float(budget.candidate_cap), spent=float(count)),
                inference_usd=CapUsage(
                    cap=budget.inference_usd,
                    reserved=float(inference_reserved),
                    spent=float(inference_spent),
                ),
                unity_worker_s=CapUsage(
                    cap=float(budget.unity_worker_s),
                    reserved=worker_reserved,
                    spent=worker_spent,
                ),
                wall_time_s=CapUsage(cap=float(budget.wall_time_s), spent=elapsed),
                exploration_rounds=CapUsage(
                    cap=float(budget.exploration_rounds), spent=float(row.exploration_round)
                ),
                binding_cap=row.binding_cap,
            ),
            candidate_count=count,
            active_job_count=active,
            winner_id=row.winner_id,
            replay_summary=ReplaySummary.model_validate(row.replay_json or {}),
            terminal_reason=row.terminal_reason,
            condition=row.condition,
            cancel_requested=row.cancel_requested,
        )

    def append_event(
        self,
        tx: Transaction,
        run_id: UUID,
        expected_revision: int,
        type: EventType,
        payload: dict[str, Any],
        *,
        aggregate_id: UUID | None = None,
        caller_id: str | None = None,
        idempotency_key: str | None = None,
        request_hash: str | None = None,
    ) -> EventView:
        row = self._run(tx, run_id, lock=True)
        if row.revision != expected_revision:
            raise SceneLabError(
                "Run revision changed",
                code=ApiErrorCode.REVISION_CONFLICT,
                run_id=run_id,
                observed=row.revision,
                limit=expected_revision,
            )
        validate_persisted_json(payload)
        cleaned = sanitize_payload(payload)
        event = EventRow(
            id=uuid4(),
            run_id=run_id,
            revision=row.revision + 1,
            type=EventType(type).value,
            aggregate_id=aggregate_id,
            payload_json=cleaned,
            payload_hash=hash_json(cleaned),
            caller_id=caller_id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
        )
        row.revision += 1
        tx.add(event)
        tx.flush()
        view = self._event_view(event)
        tx.add(
            OutboxRow(event_id=event.id, topic="scenelab.events", payload_json=view.to_jsonable())
        )
        tx.flush()
        return view

    @staticmethod
    def _event_view(row: EventRow) -> EventView:
        return EventView(
            event_id=row.id,
            run_id=row.run_id,
            revision=row.revision,
            type=row.type,
            aggregate_id=row.aggregate_id,
            payload_hash=row.payload_hash,
            payload=row.payload_json,
            created_at=row.created_at,
        )

    def list_events(self, run_id: UUID, after_revision: int = 0) -> list[EventView]:
        if after_revision < 0:
            raise SceneLabError(
                "after_revision must be nonnegative",
                code=ApiErrorCode.VALIDATION_ERROR,
                field="after_revision",
            )
        with self.transaction() as tx:
            self._run(tx, run_id)
            rows = tx.scalars(
                select(EventRow)
                .where(EventRow.run_id == run_id, EventRow.revision > after_revision)
                .order_by(EventRow.revision)
                .limit(100)
            )
            return [self._event_view(row) for row in rows]

    @staticmethod
    def _candidate_view(row: CandidateRow) -> CandidateView:
        return CandidateView(
            candidate_id=row.id,
            run_id=row.run_id,
            parent_id=row.parent_id,
            root_id=row.root_id,
            kind=row.kind,
            round=row.round,
            status=row.status,
            spec_sha256=row.spec_hash,
            hard_gate_status=row.hard_gate_status,
            rank_score=row.rank_score,
            created_at=row.created_at,
        )

    def list_candidates(self, run_id: UUID) -> list[CandidateView]:
        with self.transaction() as tx:
            self._run(tx, run_id)
            rows = tx.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run_id)
                .order_by(CandidateRow.created_at, CandidateRow.id)
            )
            return [self._candidate_view(row) for row in rows]

    def create_candidate(
        self,
        tx: Transaction,
        run_id: UUID,
        parent_id: UUID | None,
        spec: SceneSpec,
        mutation: MutationProposal | None,
        creation_key: str,
    ) -> CandidateView:
        require_key(creation_key)
        run = self._run(tx, run_id, lock=True)
        spec = SceneSpec.model_validate(spec.to_jsonable())
        validate_persisted_json(spec.to_jsonable())
        if mutation is not None:
            mutation = MutationProposal.model_validate(mutation.to_jsonable())
            validate_persisted_json(mutation.to_jsonable(), "mutation")
        digest = hash_json(
            {
                "parent_id": str(parent_id) if parent_id else None,
                "spec": spec.to_jsonable(),
                "mutation": mutation.to_jsonable() if mutation else None,
            }
        )
        existing = tx.scalar(
            select(CandidateRow).where(
                CandidateRow.run_id == run_id, CandidateRow.creation_idempotency_key == creation_key
            )
        )
        if existing:
            if existing.creation_hash != digest:
                raise SceneLabError(
                    "Candidate creation key conflicts",
                    code=ApiErrorCode.IDEMPOTENCY_CONFLICT,
                    run_id=run_id,
                )
            return self._candidate_view(existing)
        if run.status in TERMINAL_RUN_STATUSES or run.cancel_requested:
            raise SceneLabError(
                "Run is terminal or cancellation is pending",
                code=ApiErrorCode.ILLEGAL_TRANSITION,
                run_id=run_id,
            )
        now = tx.execute(select(func.clock_timestamp())).scalar_one()
        if now >= run.deadline_at:
            raise SceneLabError(
                "Run deadline exhausted",
                code=ErrorCode.BUDGET_EXHAUSTED,
                field="wall_time_s",
                run_id=run_id,
            )
        budget = BudgetLimits.model_validate(run.budget_json)
        count = (
            tx.scalar(
                select(func.count()).select_from(CandidateRow).where(CandidateRow.run_id == run_id)
            )
            or 0
        )
        if count >= budget.candidate_cap:
            raise SceneLabError(
                "Candidate cap exhausted",
                code=ErrorCode.BUDGET_EXHAUSTED,
                run_id=run_id,
                field="candidate_cap",
                observed=count + 1,
                limit=budget.candidate_cap,
            )
        if spec.extension and not self.policy.security.extensions_enabled:
            raise SceneLabError(
                "Generated extensions are disabled by operator policy",
                code=ErrorCode.POLICY_DENIED,
                field="extension",
            )
        candidate_id = uuid4()
        root_id, kind, round_number = candidate_id, CandidateKind.INITIAL, 0
        if parent_id is None and mutation is not None:
            raise SceneLabError(
                "An initial candidate cannot carry a child mutation",
                code=ErrorCode.SPEC_INVALID,
                field="mutation",
            )
        if parent_id is not None:
            parent = tx.scalar(
                select(CandidateRow).where(
                    CandidateRow.id == parent_id, CandidateRow.run_id == run_id
                )
            )
            if parent is None or mutation is None or mutation.parent_candidate_id != parent_id:
                raise SceneLabError(
                    "Child mutation must reference a parent in this run",
                    code=ErrorCode.SPEC_INVALID,
                    field="parent_id",
                )
            mutated = apply_scene_patch(
                SceneSpec.model_validate(parent.spec_json), mutation.patches
            )
            if mutation.extension_artifact_id is not None:
                raise SceneLabError(
                    "Extension proposal persistence is not enabled",
                    code=ErrorCode.POLICY_DENIED,
                    field="extension_artifact_id",
                )
            if mutated.sha256() != spec.sha256():
                raise SceneLabError(
                    "Child snapshot differs from its validated mutation",
                    code=ErrorCode.SPEC_INVALID,
                    field="spec",
                )
            root_id, kind = parent.root_id, CandidateKind(mutation.kind)
            round_number = parent.round + (0 if kind == CandidateKind.DEBUG else 1)
            if kind == CandidateKind.DEBUG:
                debug_count = (
                    tx.scalar(
                        select(func.count())
                        .select_from(CandidateRow)
                        .where(CandidateRow.root_id == root_id, CandidateRow.kind == "debug")
                    )
                    or 0
                )
                if debug_count >= budget.debug_descendants_per_root:
                    raise SceneLabError(
                        "Debug descendant cap exhausted",
                        code=ErrorCode.BUDGET_EXHAUSTED,
                        field="debug_descendants_per_root",
                        run_id=run_id,
                    )
            if round_number > budget.exploration_rounds:
                raise SceneLabError(
                    "Exploration round cap exhausted",
                    code=ErrorCode.BUDGET_EXHAUSTED,
                    field="exploration_rounds",
                    run_id=run_id,
                )
        candidate = CandidateRow(
            id=candidate_id,
            run_id=run_id,
            parent_id=parent_id,
            root_id=root_id,
            kind=kind.value,
            round=round_number,
            creation_idempotency_key=creation_key,
            creation_hash=digest,
            spec_json=spec.to_jsonable(),
            spec_hash=spec.sha256(),
            extension_hash=spec.extension.source_sha256 if spec.extension else None,
            mutation_json=mutation.to_jsonable() if mutation else None,
        )
        tx.add(candidate)
        tx.flush()
        self.append_event(
            tx,
            run_id,
            run.revision,
            EventType.CANDIDATE_CREATED,
            {
                "candidate_id": str(candidate.id),
                "spec_hash": candidate.spec_hash,
                "parent_id": str(parent_id) if parent_id else None,
            },
            aggregate_id=candidate.id,
        )
        return self._candidate_view(candidate)

    def request_cancel(self, run_id: UUID, caller: Caller, key: str, reason: str) -> RunView:
        require_key(key)
        self.authorize_read(run_id, caller)
        if caller.role not in {CallerRole.N8N, CallerRole.OPERATOR}:
            raise SceneLabError("Caller role cannot cancel runs", code=ApiErrorCode.FORBIDDEN)
        validate_persisted_json(reason, "reason")
        digest = hash_json({"reason": reason})
        with self.transaction() as tx:
            row = self._run(tx, run_id, lock=True)
            existing = tx.scalar(
                select(EventRow).where(
                    EventRow.run_id == run_id,
                    EventRow.caller_id == caller.caller_id,
                    EventRow.idempotency_key == key,
                )
            )
            if existing:
                if existing.request_hash != digest:
                    raise SceneLabError(
                        "Cancellation key conflicts",
                        code=ApiErrorCode.IDEMPOTENCY_CONFLICT,
                        run_id=run_id,
                    )
                return self._view(tx, row)
            if row.status in TERMINAL_RUN_STATUSES:
                return self._view(tx, row)
            row.cancel_requested = True
            self.append_event(
                tx,
                run_id,
                row.revision,
                EventType.RUN_CANCEL_REQUESTED,
                {"reason": reason, "caller_id": caller.caller_id},
                caller_id=caller.caller_id,
                idempotency_key=key,
                request_hash=digest,
            )
            return self._view(tx, row)

    def transition_run(
        self,
        tx: Transaction,
        run_id: UUID,
        expected_revision: int,
        status: RunStatus,
        *,
        reason: str | None = None,
    ) -> RunView:
        if reason is not None:
            validate_persisted_json(reason, "terminal_reason")
        row = self._run(tx, run_id, lock=True)
        if row.revision != expected_revision:
            raise SceneLabError(
                "Run revision changed", code=ApiErrorCode.REVISION_CONFLICT, run_id=run_id
            )
        if status not in RUN_TRANSITIONS[RunStatus(row.status)]:
            raise SceneLabError(
                "Illegal run state transition", code=ApiErrorCode.ILLEGAL_TRANSITION, run_id=run_id
            )
        if status == RunStatus.ACCEPTED:
            raise SceneLabError(
                "Acceptance requires a verified final replay bundle (T16)",
                code=ErrorCode.POLICY_DENIED,
                run_id=run_id,
            )
        previous = row.status
        row.status = status.value
        row.terminal_reason = redact(reason) if reason else None
        self.append_event(
            tx,
            run_id,
            expected_revision,
            EventType.RUN_STATUS_CHANGED,
            {"previous": previous, "status": status.value, "reason": reason},
        )
        return self._view(tx, row)
