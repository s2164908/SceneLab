"""PostgreSQL rows for plan §2.3. JSONB stores validated immutable snapshots."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("caller_id", "idempotency_key"),
        ForeignKeyConstraint(
            ["id", "winner_id"],
            ["candidates.run_id", "candidates.id"],
            use_alter=True,
            name="fk_run_winner",
        ),
        CheckConstraint("revision >= 0"),
        CheckConstraint("condition IN ('A','B','C','D','E','F')"),
        CheckConstraint(
            "status IN ('CREATED','PLANNING','EXPLORING','REPLAYING','ACCEPTED','FAILED','STOPPED_BUDGET','CANCELLED','NEEDS_OPERATOR')"
        ),
        CheckConstraint(
            "inference_reserved_usd >= 0 AND inference_spent_usd >= 0 AND worker_reserved_s >= 0 AND worker_spent_s >= 0"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    caller_id: Mapped[str] = mapped_column(String(128))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    request_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(32), default="CREATED")
    condition: Mapped[str] = mapped_column(String(1))
    prompt_hash: Mapped[str] = mapped_column(String(64))
    goal_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    budget_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(default=0)
    winner_id: Mapped[UUID | None]
    terminal_reason: Mapped[str | None] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    inference_reserved_usd: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=0)
    inference_spent_usd: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=0)
    worker_reserved_s: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    worker_spent_s: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    exploration_round: Mapped[int] = mapped_column(default=0)
    replay_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    binding_cap: Mapped[str | None] = mapped_column(String(64))
    artifact_store_root: Mapped[str | None] = mapped_column(Text)


class CandidateRow(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("run_id", "creation_idempotency_key"),
        UniqueConstraint("run_id", "id"),
        ForeignKeyConstraint(
            ["run_id", "parent_id"],
            ["candidates.run_id", "candidates.id"],
            name="fk_candidate_parent",
        ),
        ForeignKeyConstraint(
            ["run_id", "root_id"], ["candidates.run_id", "candidates.id"], name="fk_candidate_root"
        ),
        CheckConstraint("round >= 0"),
        CheckConstraint("kind IN ('initial','debug','refine','explore')"),
        CheckConstraint(
            "status IN ('PROPOSED','VALIDATED','QUEUED','EXECUTING','EVIDENCE_READY','CRITIQUED','ELIGIBLE','INELIGIBLE','RANKED','SELECTED','DISCARDED')"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    parent_id: Mapped[UUID | None]
    root_id: Mapped[UUID]
    creation_idempotency_key: Mapped[str] = mapped_column(String(128))
    creation_hash: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))
    round: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED")
    spec_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    spec_hash: Mapped[str] = mapped_column(String(64))
    extension_hash: Mapped[str | None] = mapped_column(String(64))
    mutation_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    hard_gate_status: Mapped[str] = mapped_column(String(16), default="unknown")
    rank_score: Mapped[float | None]


class WorkerRow(Base):
    __tablename__ = "workers"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    hardware_profile: Mapped[dict[str, Any]] = mapped_column(JSONB)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    active_job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("jobs.id", use_alter=True, name="fk_worker_active_job"), unique=True
    )
    enabled: Mapped[bool] = mapped_column(default=False)
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class JobRow(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("candidate_id", "kind", "seed"),
        UniqueConstraint("run_id", "candidate_id", "id"),
        ForeignKeyConstraint(
            ["run_id", "candidate_id"],
            ["candidates.run_id", "candidates.id"],
            name="fk_job_candidate",
        ),
        CheckConstraint("attempt >= 1 AND fencing_token >= 0"),
        CheckConstraint(
            "status IN ('READY','LEASED','RUNNING','SUCCEEDED','FAILED','TIMED_OUT','CANCELLED')"
        ),
        CheckConstraint("kind IN ('candidate','reference','final_replay')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    candidate_id: Mapped[UUID]
    candidate_snapshot_sha256: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int]
    required_capture_profile: Mapped[str] = mapped_column(String(32), default="nine_frame_v1")
    timeout_s: Mapped[int] = mapped_column(default=180)
    attempt: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(32), default="READY")
    lease_owner: Mapped[str | None] = mapped_column(ForeignKey("workers.id"))
    fencing_token: Mapped[int] = mapped_column(default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manifest_id: Mapped[UUID | None]
    manifest_sha256: Mapped[str | None] = mapped_column(String(64))
    manifest_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class TaskRow(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "idempotency_key"),
        ForeignKeyConstraint(
            ["run_id", "candidate_id"],
            ["candidates.run_id", "candidates.id"],
            name="fk_task_candidate",
        ),
        CheckConstraint("attempt >= 0 AND fencing_token >= 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    candidate_id: Mapped[UUID | None]
    role: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    input_hash: Mapped[str] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    dependency_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid()), default=list)
    attempt: Mapped[int] = mapped_column(default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    fencing_token: Mapped[int] = mapped_column(default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    output_ref: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class SchedulerLeaseRow(Base):
    __tablename__ = "scheduler_leases"
    __table_args__ = (CheckConstraint("fencing_token >= 1"),)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(128))
    fencing_token: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ArtifactRow(Base):
    __tablename__ = "artifacts"
    __table_args__ = (
        UniqueConstraint("job_id", "attempt", "kind", "logical_name"),
        ForeignKeyConstraint(
            ["run_id", "candidate_id"],
            ["candidates.run_id", "candidates.id"],
            name="fk_artifact_candidate",
        ),
        ForeignKeyConstraint(
            ["run_id", "candidate_id", "job_id"],
            ["jobs.run_id", "jobs.candidate_id", "jobs.id"],
            name="fk_artifact_job",
        ),
        CheckConstraint(
            "job_id IS NULL OR (candidate_id IS NOT NULL AND attempt IS NOT NULL AND attempt >= 1)"
        ),
        CheckConstraint("size >= 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    candidate_id: Mapped[UUID | None]
    job_id: Mapped[UUID | None]
    attempt: Mapped[int | None]
    content_hash: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(32))
    logical_name: Mapped[str] = mapped_column(String(200))
    mime_type: Mapped[str] = mapped_column(String(100))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class InvocationRow(Base):
    __tablename__ = "agent_invocations"
    __table_args__ = (
        UniqueConstraint("run_id", "idempotency_key"),
        UniqueConstraint("run_id", "id"),
        UniqueConstraint("run_id", "candidate_id", "id"),
        ForeignKeyConstraint(
            ["run_id", "candidate_id"],
            ["candidates.run_id", "candidates.id"],
            name="fk_invocation_candidate",
        ),
        CheckConstraint("reserved_usd >= 0 AND actual_usd >= 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    candidate_id: Mapped[UUID | None]
    role: Mapped[str] = mapped_column(String(64))
    input_hash: Mapped[str] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    model_id: Mapped[str] = mapped_column(String(200))
    prompt_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="RESERVED")
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    actual_usd: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=0)
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class CritiqueRow(Base):
    __tablename__ = "critiques"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "candidate_id"],
            ["candidates.run_id", "candidates.id"],
            name="fk_critique_candidate",
        ),
        ForeignKeyConstraint(
            ["run_id", "candidate_id", "invocation_id"],
            ["agent_invocations.run_id", "agent_invocations.candidate_id", "agent_invocations.id"],
            name="fk_critique_invocation",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    candidate_id: Mapped[UUID]
    invocation_id: Mapped[UUID | None]
    output_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    input_hash: Mapped[str] = mapped_column(String(64))
    evidence_hash: Mapped[str] = mapped_column(String(64))
    policy_version: Mapped[str] = mapped_column(String(128))
    model_id: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class RankingRow(Base):
    __tablename__ = "rankings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "invocation_id"],
            ["agent_invocations.run_id", "agent_invocations.id"],
            name="fk_ranking_invocation",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    invocation_id: Mapped[UUID | None]
    output_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    input_hash: Mapped[str] = mapped_column(String(64))
    evidence_hashes: Mapped[list[str]] = mapped_column(JSONB)
    policy_version: Mapped[str] = mapped_column(String(128))
    model_ids: Mapped[list[str]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class EventRow(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("run_id", "revision"),
        UniqueConstraint("run_id", "caller_id", "idempotency_key"),
        CheckConstraint("revision >= 1"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    revision: Mapped[int]
    type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[UUID | None]
    payload_hash: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    caller_id: Mapped[str | None] = mapped_column(String(128))
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    request_hash: Mapped[str | None] = mapped_column(String(64))


class OutboxRow(Base):
    __tablename__ = "outbox"
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"), primary_key=True)
    topic: Mapped[str] = mapped_column(String(128))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(Text)


class ConsumerReceiptRow(Base):
    """One row per (consumer, event) marks that consumer's application of an immutable event."""

    __tablename__ = "consumer_receipts"
    consumer_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"), primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class VisualGateReportRow(Base):
    """The frozen-V assessment attached to one replay manifest (plan T16)."""

    __tablename__ = "visual_gate_reports"
    manifest_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    candidate_id: Mapped[UUID]
    job_id: Mapped[UUID]
    seed: Mapped[int]
    status: Mapped[str] = mapped_column(String(32))
    complete: Mapped[bool]
    rubric_sha256: Mapped[str] = mapped_column(String(64))
    calibration_sha256: Mapped[str] = mapped_column(String(64))
    report_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class CallbackDeliveryRow(Base):
    __tablename__ = "callback_deliveries"
    __table_args__ = (
        UniqueConstraint("run_id", "callback_id", "terminal_revision"),
        CheckConstraint("attempts >= 0 AND terminal_revision >= 1"),
    )
    delivery_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    callback_id: Mapped[str] = mapped_column(String(64))
    terminal_revision: Mapped[int]
    status: Mapped[str] = mapped_column(String(32), default="pending")
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    result_sha256: Mapped[str | None] = mapped_column(String(64))
