"""Fenced per-run scheduler: leases, exactly-once event application, job reconciliation (T06)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from scenelab.contracts.agents import AgentRole, MutationProposal
from scenelab.contracts.common import hash_json
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.evidence import ExecutionJob, JobKind
from scenelab.contracts.evidence import JobStatus as EvidenceJobStatus
from scenelab.contracts.runs import CandidateStatus, RunStatus, TaskStatus, TaskView
from scenelab.contracts.scene import SceneSpec, apply_scene_patch
from scenelab.models.ledger_postgres import PostgresInvocationLedger
from scenelab.orchestration.leases import JobRepository
from scenelab.policy import Policy, load_policy
from scenelab.storage.models import (
    CandidateRow,
    EventRow,
    InvocationRow,
    JobRow,
    RunRow,
    SchedulerLeaseRow,
    TaskRow,
)
from scenelab.storage.outbox import OutboxConsumer
from scenelab.storage.repository import RunRepository, require_key

TERMINAL_RUNS = {
    RunStatus.ACCEPTED.value,
    RunStatus.FAILED.value,
    RunStatus.STOPPED_BUDGET.value,
    RunStatus.CANCELLED.value,
    RunStatus.NEEDS_OPERATOR.value,
}

EventHandler = Callable[["Scheduler", Session, EventRow], None]


@dataclass(frozen=True)
class RunLease:
    """One acquisition of a run's scheduler lease; its fencing token tells it from any later one."""

    run_id: UUID
    owner_id: str
    fencing_token: int


# The frozen TaskView contract carries at most this many dependencies.
MAX_TASK_DEPENDENCIES = 32


def task_invocation_key(task_id: UUID) -> str:
    """Use this key on the invocation ledger so recovery can reuse a saved response."""
    return f"task:{task_id}"


TaskLease = TaskView


@dataclass
class TickSummary:
    leased_runs: int = 0
    events_applied: int = 0
    jobs_reconciled: int = 0
    hints_published: int = 0
    cancelled: int = 0
    stopped_budget: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "leased_runs": self.leased_runs,
            "events_applied": self.events_applied,
            "jobs_reconciled": self.jobs_reconciled,
            "hints_published": self.hints_published,
            "cancelled": self.cancelled,
            "stopped_budget": self.stopped_budget,
        }


class Scheduler:
    """One tick per call: lease each nonterminal run, apply its events once, publish hints."""

    consumer_id = "scheduler-v1"

    def __init__(
        self,
        engine: Any,
        *,
        policy: Policy | None = None,
        redis: Any = None,
        owner_id: str = "scheduler-1",
        clock: Callable[[], datetime] | None = None,
        handlers: dict[str, EventHandler] | None = None,
        repository: RunRepository | None = None,
        jobs: JobRepository | None = None,
    ) -> None:
        self.engine = engine
        self.sessions = sessionmaker(engine, expire_on_commit=False)
        self.write_guard: Callable[[Session, UUID], None] | None = None
        self._native_leases = threading.local()
        self.policy = policy or load_policy()
        self.redis = redis
        self.owner_id = owner_id
        self.repository = repository or RunRepository(engine, policy=self.policy)
        self.jobs = jobs or JobRepository(engine, policy=self.policy)
        self.consumer = OutboxConsumer(self.sessions)
        self.ledger = PostgresInvocationLedger(engine)
        self.ledger.write_guard = self._guard
        self.jobs.write_guard = self._guard
        self.handlers: dict[str, EventHandler] = dict(handlers or DEFAULT_HANDLERS)
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def lease_seconds(self) -> int:
        return self.policy.leases.scheduler_lease_s

    def create_task(
        self,
        tx: Session,
        run_id: UUID,
        role: AgentRole,
        dependencies: list[UUID],
        key: str,
        *,
        candidate_id: UUID | None = None,
    ) -> TaskView:
        require_key(key)
        self._guard(tx, run_id)
        run = tx.get(RunRow, run_id, with_for_update=True)
        self._task_run_open(run, tx)
        role = AgentRole(role)
        deps = sorted(set(dependencies), key=str)
        if len(deps) > MAX_TASK_DEPENDENCIES:
            raise SceneLabError(
                f"a task may depend on at most {MAX_TASK_DEPENDENCIES} tasks",
                code=ErrorCode.POLICY_DENIED,
            )
        identity: dict[str, Any] = {
            "role": role.value,
            "dependencies": [str(dep) for dep in deps],
        }
        if candidate_id is not None:
            identity["candidate_id"] = str(candidate_id)
        digest = hash_json(identity)
        existing = tx.scalar(
            select(TaskRow).where(TaskRow.run_id == run_id, TaskRow.idempotency_key == key)
        )
        if existing is not None:
            if existing.input_hash != digest:
                raise SceneLabError("task creation key conflicts", code=ErrorCode.RESULT_CONFLICT)
            return self._task_view(existing)
        if deps:
            found = set(
                tx.scalars(select(TaskRow.id).where(TaskRow.run_id == run_id, TaskRow.id.in_(deps)))
            )
            if found != set(deps):
                raise SceneLabError(
                    "task dependencies must exist in the same run", code=ErrorCode.POLICY_DENIED
                )
        row = TaskRow(
            id=uuid4(),
            run_id=run_id,
            candidate_id=candidate_id,
            role=role.value,
            kind="agent",
            status="PENDING",
            input_hash=digest,
            idempotency_key=key,
            dependency_ids=deps,
        )
        tx.add(row)
        tx.flush()
        self._task_event(tx, row, EventType.TASK_CREATED)
        return self._task_view(row)

    def claim_task(self, task_id: UUID, owner_id: str) -> TaskLease:
        if not owner_id or len(owner_id) > 128:
            raise SceneLabError("invalid task owner", code=ErrorCode.POLICY_DENIED)
        with self.sessions.begin() as tx:
            row = self._locked_task(tx, task_id)
            now = JobRepository._now(tx)
            if row.status in {"SUCCEEDED", "FAILED", "CANCELLED"}:
                return self._task_view(row)
            if row.lease_expires_at is not None and row.lease_expires_at > now:
                raise SceneLabError("task is already leased", code=ErrorCode.RESULT_CONFLICT)
            if row.dependency_ids:
                done = set(
                    tx.scalars(
                        select(TaskRow.id).where(
                            TaskRow.id.in_(row.dependency_ids), TaskRow.status == "SUCCEEDED"
                        )
                    )
                )
                if done != set(row.dependency_ids):
                    raise SceneLabError(
                        "task dependencies are not complete", code=ErrorCode.RESULT_CONFLICT
                    )
            invocation = tx.scalar(
                select(InvocationRow)
                .where(
                    InvocationRow.run_id == row.run_id,
                    InvocationRow.idempotency_key == task_invocation_key(row.id),
                )
                .with_for_update()
            )
            if invocation is not None and invocation.status != "RESERVED":
                if invocation.status == "SUCCEEDED" and invocation.output_json is not None:
                    row.status, row.output_ref = "SUCCEEDED", f"invocation:{invocation.id}"
                else:
                    if invocation.status in {"SENT", "INDETERMINATE"}:
                        invocation.status = "INDETERMINATE"
                        invocation.actual_usd = max(invocation.actual_usd, invocation.reserved_usd)
                        invocation.ended_at = now
                        invocation.output_json = {
                            "error_code": "MODEL_PROVIDER_ERROR",
                            "indeterminate": True,
                        }
                    row.status, row.error_code = "FAILED", ErrorCode.MODEL_PROVIDER_ERROR.value
                row.lease_owner = row.lease_expires_at = None
                self._task_event(
                    tx,
                    row,
                    EventType.TASK_COMPLETED
                    if row.status == "SUCCEEDED"
                    else EventType.TASK_FAILED,
                )
                return self._task_view(row)
            if row.attempt >= 2:
                row.status, row.error_code = "FAILED", ErrorCode.WORKER_LOST.value
                row.lease_owner = row.lease_expires_at = None
                self._task_event(
                    tx,
                    row,
                    EventType.TASK_COMPLETED
                    if row.status == "SUCCEEDED"
                    else EventType.TASK_FAILED,
                )
                return self._task_view(row)
            row.status, row.lease_owner = "LEASED", owner_id
            row.attempt += 1
            row.fencing_token += 1
            row.lease_expires_at = now + timedelta(seconds=self.policy.leases.job_lease_s)
            return self._task_view(row)

    def heartbeat_task(self, task_id: UUID, owner_id: str, token: int) -> TaskLease:
        with self.sessions.begin() as tx:
            row = self._locked_task(tx, task_id)
            self._require_task_lease(row, tx, token)
            if row.lease_owner != owner_id:
                raise SceneLabError("task owner is stale", code=ErrorCode.STALE_LEASE)
            row.lease_expires_at = JobRepository._now(tx) + timedelta(
                seconds=self.policy.leases.job_lease_s
            )
            return self._task_view(row)

    def complete_task(self, task_id: UUID, token: int, output_ref: str) -> TaskView:
        if not output_ref:
            raise SceneLabError(
                "task output reference is required", code=ErrorCode.ARTIFACT_INVALID
            )
        with self.sessions.begin() as tx:
            row = self._locked_task(tx, task_id)
            if (
                row.status == "SUCCEEDED"
                and row.fencing_token == token
                and row.output_ref == output_ref
            ):
                return self._task_view(row)
            self._require_task_lease(row, tx, token)
            row.status, row.output_ref = "SUCCEEDED", output_ref
            row.lease_owner = row.lease_expires_at = None
            self._task_event(tx, row, EventType.TASK_COMPLETED)
            return self._task_view(row)

    def fail_task(self, task_id: UUID, token: int, error_code: str) -> TaskView:
        """End a leased task whose call raised; a failed task is never claimed again."""
        if not error_code:
            raise SceneLabError("task error code is required", code=ErrorCode.POLICY_DENIED)
        with self.sessions.begin() as tx:
            row = self._locked_task(tx, task_id)
            if row.status == "FAILED" and row.fencing_token == token:
                return self._task_view(row)
            self._require_task_lease(row, tx, token)
            row.status, row.error_code = "FAILED", error_code[:64]
            row.lease_owner = row.lease_expires_at = None
            self._task_event(tx, row, EventType.TASK_FAILED)
            return self._task_view(row)

    def _task_event(self, tx: Session, row: TaskRow, event: EventType) -> None:
        run = tx.get(RunRow, row.run_id, with_for_update=True)
        assert run is not None
        self.repository.append_event(
            tx,
            row.run_id,
            run.revision,
            event,
            {
                "task_id": str(row.id),
                "role": row.role,
                "status": row.status,
                "dependencies": [str(dep) for dep in row.dependency_ids],
                "output_ref": row.output_ref,
                "error_code": row.error_code,
            },
            aggregate_id=row.id,
        )

    def _guard(self, tx: Session, run_id: UUID) -> None:
        held = getattr(self._native_leases, "leases", {}).get(run_id)
        if held is not None:
            row = tx.get(SchedulerLeaseRow, run_id, with_for_update=True)
            if (
                row is None
                or (row.owner_id, row.fencing_token) != (held.owner_id, held.fencing_token)
                or row.expires_at <= JobRepository._now(tx)
            ):
                raise SceneLabError(
                    "scheduler no longer owns its run", code=ErrorCode.STALE_LEASE, run_id=run_id
                )
        if self.write_guard is not None:
            self.write_guard(tx, run_id)

    def _locked_task(self, tx: Session, task_id: UUID) -> TaskRow:
        run_id = tx.scalar(select(TaskRow.run_id).where(TaskRow.id == task_id))
        if run_id is not None:
            self._guard(tx, run_id)
        run = tx.get(RunRow, run_id, with_for_update=True) if run_id is not None else None
        self._task_run_open(run, tx)
        row = tx.get(TaskRow, task_id, with_for_update=True)
        if row is None:
            raise SceneLabError("task not found", code=ErrorCode.RESULT_CONFLICT)
        return row

    @staticmethod
    def _task_run_open(run: RunRow | None, tx: Session) -> None:
        if (
            run is None
            or run.status in TERMINAL_RUNS
            or run.cancel_requested
            or run.deadline_at <= JobRepository._now(tx)
        ):
            raise SceneLabError(
                "task run is terminal, cancelled or expired", code=ErrorCode.CANCELLED
            )

    @staticmethod
    def _require_task_lease(row: TaskRow, tx: Session, token: int) -> None:
        if (
            row.status != "LEASED"
            or row.fencing_token != token
            or row.lease_expires_at is None
            or row.lease_expires_at <= JobRepository._now(tx)
        ):
            raise SceneLabError("task lease is stale", code=ErrorCode.STALE_LEASE)

    @staticmethod
    def _task_view(row: TaskRow) -> TaskView:
        # The row counts claims (0 until the first); the frozen contract numbers the attempt a task
        # is on, so a task that was never claimed is on its first.
        return TaskView(
            task_id=row.id,
            run_id=row.run_id,
            candidate_id=row.candidate_id,
            role=AgentRole(row.role).value,
            kind=row.kind,
            status=TaskStatus(row.status),
            dependencies=list(row.dependency_ids),
            attempt=max(row.attempt, 1),
            fencing_token=row.fencing_token,
            owner_id=row.lease_owner,
            lease_expires_at=row.lease_expires_at,
            output_ref=row.output_ref,
            error_code=row.error_code,
        )

    # --- tick --------------------------------------------------------------------------------- #
    def tick(self, now: datetime | None = None) -> TickSummary:
        moment = now or self._clock()
        summary = TickSummary()
        with self.sessions() as tx:
            run_ids = list(tx.scalars(select(RunRow.id).where(RunRow.status.notin_(TERMINAL_RUNS))))
        for run_id in run_ids:
            if not self._acquire_lease(run_id, moment):
                continue
            summary.leased_runs += 1
            self.recover_invocations(moment, run_id=run_id)
            lifecycle = self._lifecycle(run_id, moment)
            if lifecycle == RunStatus.CANCELLED.value:
                summary.cancelled += 1
                continue
            if lifecycle == RunStatus.STOPPED_BUDGET.value:
                summary.stopped_budget += 1
                continue
            summary.events_applied += self.apply_events(run_id)
            summary.jobs_reconciled += self.reconcile_jobs(run_id)
            summary.hints_published += self.publish_hints(run_id)
        return summary

    def recover_invocations(
        self, now: datetime, *, older_than_s: int = 300, run_id: UUID | None = None
    ) -> int:
        """SENT calls with no stored result older than the threshold become INDETERMINATE."""
        return self.ledger.recover_stale_sent(now - timedelta(seconds=older_than_s), run_id=run_id)

    def _acquire_lease(self, run_id: UUID, now: datetime) -> bool:
        lease = self.acquire_run_lease(run_id, now)
        if lease is None:
            return False
        if not hasattr(self._native_leases, "leases"):
            self._native_leases.leases = {}
        self._native_leases.leases[run_id] = lease
        return True

    def acquire_run_lease(self, run_id: UUID, now: datetime) -> RunLease | None:
        """Lease the run under a new fencing token, or None while another owner's lease is live.

        This owner may lease the run again at any time, and anyone may take an expired lease. Two
        owners leasing a run that has no lease row yet meet at the row lock; neither fails on the
        insert.
        """
        expires = max(now, datetime.now(UTC)) + timedelta(seconds=self.lease_seconds)
        with self.sessions.begin() as tx:
            created = tx.scalar(
                insert(SchedulerLeaseRow)
                .values(run_id=run_id, owner_id=self.owner_id, fencing_token=1, expires_at=expires)
                .on_conflict_do_nothing(index_elements=[SchedulerLeaseRow.run_id])
                .returning(SchedulerLeaseRow.fencing_token)
            )
            if created is not None:
                return self._refresh_native(RunLease(run_id, self.owner_id, created))
            lease = tx.get(SchedulerLeaseRow, run_id, with_for_update=True)
            if lease is None or (lease.owner_id != self.owner_id and lease.expires_at > now):
                return None
            lease.owner_id = self.owner_id
            lease.fencing_token += 1
            lease.expires_at = expires
            return self._refresh_native(RunLease(run_id, self.owner_id, lease.fencing_token))

    def _refresh_native(self, lease: RunLease) -> RunLease:
        cached = getattr(self._native_leases, "leases", {})
        if lease.run_id in cached:
            cached[lease.run_id] = lease
        return lease

    def renew_run_lease(self, lease: RunLease, now: datetime) -> bool:
        """Extend ``lease`` while it is still the run's current lease; False once it was taken over.

        Every owner leases a run before acting on it, so a lease that lapsed while nobody took the
        run over is still the holder's, and it is extended rather than lost.
        """
        with self.sessions.begin() as tx:
            row = tx.get(SchedulerLeaseRow, lease.run_id, with_for_update=True)
            if row is None or (row.owner_id, row.fencing_token) != (
                lease.owner_id,
                lease.fencing_token,
            ):
                return False
            row.expires_at = max(row.expires_at, now + timedelta(seconds=self.lease_seconds))
            return True

    def release_run_lease(self, lease: RunLease, now: datetime) -> bool:
        """End ``lease`` at once if it is still the current one; a successor's lease is untouched.

        As in :meth:`_release_lease`, the row and its token stay, and the lease ends at the earlier
        of ``now`` and the wall clock.
        """
        with self.sessions.begin() as tx:
            row = tx.get(SchedulerLeaseRow, lease.run_id, with_for_update=True)
            if row is None or (row.owner_id, row.fencing_token) != (
                lease.owner_id,
                lease.fencing_token,
            ):
                return False
            row.expires_at = min(row.expires_at, now, datetime.now(UTC))
            return True

    def _release_lease(self, run_id: UUID, now: datetime) -> bool:
        """Expire this owner's lease so that any owner can lease the run at once.

        The row and its fencing token stay, so the next acquisition still increments the token
        and no token is ever reused. Another owner's lease is left untouched. The lease ends at the
        earlier of ``now`` and the wall clock, so an injected clock cannot keep it alive.
        """
        held = getattr(self._native_leases, "leases", {}).get(run_id)
        if held is None:
            return False
        try:
            return self.release_run_lease(held, now)
        finally:
            self._native_leases.leases.pop(run_id, None)

    def _lifecycle(self, run_id: UUID, now: datetime) -> str | None:
        with self.sessions.begin() as tx:
            self._guard(tx, run_id)
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None or run.status in TERMINAL_RUNS:
                return run.status if run else None
            if run.cancel_requested:
                run.status = RunStatus.CANCELLED.value
                run.terminal_reason = "cancellation requested"
                self.repository.append_event(
                    tx,
                    run_id,
                    run.revision,
                    EventType.RUN_STATUS_CHANGED,
                    {"status": run.status, "reason": run.terminal_reason},
                )
                return run.status
            if run.deadline_at <= now:
                run.status = RunStatus.STOPPED_BUDGET.value
                run.terminal_reason = "wall-time cap reached"
                self.repository.append_event(
                    tx,
                    run_id,
                    run.revision,
                    EventType.RUN_STATUS_CHANGED,
                    {"status": run.status, "reason": run.terminal_reason, "cap": "wall_time_s"},
                )
                return run.status
            return None

    def apply_events(self, run_id: UUID) -> int:
        def apply(tx: Session, event: EventRow) -> None:
            self._guard(tx, event.run_id)
            handler = self.handlers.get(event.type)
            if handler is None:
                return  # informational events are receipted without a graph mutation
            handler(self, tx, event)

        return self.consumer.consume(self.consumer_id, apply, run_id=run_id)

    def reconcile_jobs(self, run_id: UUID) -> int:
        """Advance candidates whose jobs finished; never invent evidence."""
        reconciled = 0
        with self.sessions.begin() as tx:
            self._guard(tx, run_id)
            rows = tx.execute(
                select(JobRow, CandidateRow)
                .join(CandidateRow, CandidateRow.id == JobRow.candidate_id)
                .where(JobRow.run_id == run_id)
            ).all()
            for job, candidate in rows:
                if job.status == EvidenceJobStatus.SUCCEEDED.value and candidate.status in {
                    CandidateStatus.QUEUED.value,
                    CandidateStatus.EXECUTING.value,
                }:
                    candidate.status = CandidateStatus.EVIDENCE_READY.value
                    reconciled += 1
                elif job.status in {
                    EvidenceJobStatus.FAILED.value,
                    EvidenceJobStatus.TIMED_OUT.value,
                } and candidate.status in {
                    CandidateStatus.QUEUED.value,
                    CandidateStatus.EXECUTING.value,
                }:
                    candidate.status = CandidateStatus.INELIGIBLE.value
                    reconciled += 1
            tx.flush()
        return reconciled

    def publish_hints(self, run_id: UUID) -> int:
        """Publish best-effort transport hints; the database stays authoritative."""
        if self.redis is None:
            return 0
        published = 0
        with self.sessions() as tx:
            jobs = list(
                tx.scalars(
                    select(JobRow).where(
                        JobRow.run_id == run_id, JobRow.status == EvidenceJobStatus.READY.value
                    )
                )
            )
        for job in jobs:
            self.redis.rpush(
                f"scenelab:hints:{run_id}",
                f'{{"kind":"job","job_id":"{job.id}"}}',
            )
            published += 1
        return published

    def rebuild_transport(self, run_id: UUID | None = None) -> int:
        """Re-emit hints from PostgreSQL after a Redis loss; consumers stay idempotent."""
        published = 0
        with self.sessions() as tx:
            query = select(RunRow.id).where(RunRow.status.notin_(TERMINAL_RUNS))
            if run_id is not None:
                query = query.where(RunRow.id == run_id)
            run_ids = list(tx.scalars(query))
        for found in run_ids:
            published += self.publish_hints(found)
        return published

    # --- default handlers ---------------------------------------------------------------------- #
    def handle_child_requested(self, tx: Session, event: EventRow) -> None:
        """Apply a validated child proposal exactly once (the event id is the creation key)."""
        payload = event.payload_json
        parent_id = UUID(str(payload["parent_id"]))
        mutation = MutationProposal.model_validate(payload["mutation"])
        parent = tx.get(CandidateRow, parent_id)
        if parent is None or parent.run_id != event.run_id:
            raise SceneLabError("child proposal references an unknown parent", code="SPEC_INVALID")
        spec = apply_scene_patch(SceneSpec.model_validate(parent.spec_json), mutation.patches)
        self.repository.create_candidate(
            tx,
            event.run_id,
            parent_id,
            spec,
            mutation,
            creation_key=f"event:{event.id}",
        )

    def handle_job_requested(self, tx: Session, event: EventRow) -> None:
        payload = event.payload_json
        candidate_id = UUID(str(payload["candidate_id"]))
        job = ExecutionJob(
            job_id=UUID(str(payload["job_id"])),
            run_id=event.run_id,
            candidate_id=candidate_id,
            candidate_snapshot_sha256=str(payload["candidate_snapshot_sha256"]),
            kind=JobKind(str(payload.get("kind", "reference"))),
            seed=int(payload["seed"]),
            attempt=1,
            status=EvidenceJobStatus.READY,
        )
        self.jobs.create_job(tx, job)


DEFAULT_HANDLERS: dict[str, EventHandler] = {
    EventType.CHILD_REQUESTED.value: Scheduler.handle_child_requested,
    EventType.JOB_CREATED.value: Scheduler.handle_job_requested,
}


class RunOwnership:
    """A driver's hold on its run's scheduler lease for as long as it drives the run (X4).

    Recovery, the watchdog and every other driver lease a run before they act on it, so while this
    lease is live they are refused with ``STALE_LEASE``. A background thread renews the lease every
    ``leases.scheduler_renew_s`` while the driver waits on Unity or a model. Another owner can take
    the run over only after the lease lapsed (a suspended host, a database outage); :meth:`check`
    then raises ``STALE_LEASE``, so the driver stops before its next write. :meth:`release` ends the
    lease, but only while it is still this one.
    """

    def __init__(self, scheduler: Scheduler, lease: RunLease) -> None:
        self.scheduler = scheduler
        self.lease = lease
        self._lock = threading.Lock()  # no renewal can follow the release
        self._lost = threading.Event()
        self._stop = threading.Event()
        self._renewer = threading.Thread(
            target=self._renew, name=f"run-lease-{lease.run_id}", daemon=True
        )
        self._renewer.start()

    @classmethod
    def take(cls, scheduler: Scheduler, run_id: UUID, *, wait_s: float = 0.0) -> RunOwnership:
        """Lease the run, waiting up to ``wait_s`` for an owner that holds it only briefly.

        A recovery or watchdog pass releases the run as soon as it ends; a live driver keeps
        renewing its lease, so it is still refused when the wait is over.
        """
        deadline = time.monotonic() + wait_s
        while True:
            lease = scheduler.acquire_run_lease(run_id, datetime.now(UTC))
            if lease is not None:
                return cls(scheduler, lease)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SceneLabError(
                    "run is owned by another scheduler", code=ErrorCode.STALE_LEASE, run_id=run_id
                )
            time.sleep(min(0.2, remaining))

    def _renew(self) -> None:
        interval = self.scheduler.policy.leases.scheduler_renew_s
        while not self._stop.wait(interval):
            with self._lock:
                if self._stop.is_set():
                    return
                try:
                    held = self.scheduler.renew_run_lease(self.lease, datetime.now(UTC))
                except Exception:  # a passing database fault; the next renewal tries again
                    continue
            if not held:
                self._lost.set()
                return

    def check(self) -> None:
        """Renew the lease now; raise ``STALE_LEASE`` once another owner has taken the run."""
        with self._lock:
            if not self._lost.is_set() and not self.scheduler.renew_run_lease(
                self.lease, datetime.now(UTC)
            ):
                self._lost.set()
        if self._lost.is_set():
            raise SceneLabError(
                "another scheduler took the run over; this driver stops",
                code=ErrorCode.STALE_LEASE,
                run_id=self.lease.run_id,
            )

    def release(self) -> bool:
        """Stop renewing and end the lease if it is still this one."""
        self._stop.set()
        with self._lock:  # waits for a renewal in flight
            released = self.scheduler.release_run_lease(self.lease, datetime.now(UTC))
        self._renewer.join(timeout=10.0)
        return released
