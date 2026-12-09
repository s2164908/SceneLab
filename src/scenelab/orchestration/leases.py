"""Fenced worker job leases with evidence-verified commits (plan T05).

Leases are 30 s, renewed every 5 s by the worker, and every claim increments a monotonic fencing
token. A late attempt can never commit: the row is locked, the current attempt/token is compared
against the caller's, and a stale attempt is rejected with ``STALE_LEASE``. Commit is atomic and
only after the independent verifier accepts the manifest for this exact attempt.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import (
    ArtifactKind,
    EvidenceManifest,
    ExecutionJob,
    JobKind,
    JobStatus,
)
from scenelab.contracts.runs import JobLease, JobSnapshot, JobView, UploadPolicy
from scenelab.contracts.scene import validate_scene
from scenelab.evidence.verify import verify_manifest
from scenelab.policy import Policy, load_policy
from scenelab.storage.artifacts import ArtifactReader
from scenelab.storage.models import CandidateRow, JobRow, WorkerRow
from scenelab.storage.repository import validate_persisted_json

INFRA_RETRIES = 1
ALLOWED_UPLOAD_KINDS = tuple(kind for kind in ArtifactKind if kind is not ArtifactKind.BUNDLE)
UPLOAD_POLICY = UploadPolicy(
    allowed_kinds=list(ALLOWED_UPLOAD_KINDS),
    max_files=200,
    max_total_bytes=512 * 1024 * 1024,
    permit_ttl_s=300,
)


@dataclass
class JobLeaseState:
    job: JobRow
    now: datetime


class JobRepository:
    """PostgreSQL-backed job rows, leases and atomic verified commits."""

    def __init__(self, engine: Engine, *, policy: Policy | None = None) -> None:
        self.engine = engine
        self.sessions = sessionmaker(engine, expire_on_commit=False)
        self.write_guard: Callable[[Session, UUID], None] | None = None
        self.policy = policy or load_policy()

    def transaction(self) -> Any:
        return self.sessions.begin()

    @property
    def lease_seconds(self) -> int:
        return self.policy.leases.job_lease_s

    # --- jobs ----------------------------------------------------------------------------------- #
    def create_job(self, tx: Session, job: ExecutionJob) -> JobView:
        if self.write_guard is not None:
            self.write_guard(tx, job.run_id)
        existing = tx.scalar(
            select(JobRow).where(
                JobRow.candidate_id == job.candidate_id,
                JobRow.kind == job.kind.value,
                JobRow.seed == job.seed,
            )
        )
        if existing is not None:
            return self._view(existing)
        row = JobRow(
            id=job.job_id,
            run_id=job.run_id,
            candidate_id=job.candidate_id,
            candidate_snapshot_sha256=job.candidate_snapshot_sha256,
            kind=job.kind.value,
            seed=job.seed,
            required_capture_profile=job.required_capture_profile,
            timeout_s=job.timeout_s,
            attempt=job.attempt,
            status=JobStatus.READY.value,
            fencing_token=job.fencing_token,
        )
        tx.add(row)
        tx.flush()
        return self._view(row)

    def get_job(self, job_id: UUID) -> JobView:
        with self.sessions() as tx:
            return self._view(self._job(tx, job_id))

    def claim_job(self, job_id: UUID, worker_id: str, claim_id: str) -> JobLease:
        del claim_id  # claim_id is accepted for idempotent retries; the token is authoritative
        with self.sessions.begin() as tx:
            self._guard_job(tx, job_id)
            row = self._job(tx, job_id, lock=True)
            worker = tx.get(WorkerRow, worker_id)
            if worker is None or not worker.enabled:
                raise SceneLabError(
                    "Worker is not registered or is disabled",
                    code=ErrorCode.POLICY_DENIED,
                    field="lease_owner",
                )
            now = self._now(tx)
            if row.status in {
                JobStatus.SUCCEEDED.value,
                JobStatus.FAILED.value,
                JobStatus.CANCELLED.value,
            }:
                raise SceneLabError(
                    f"Job is already {row.status}",
                    code=ErrorCode.RESULT_CONFLICT,
                    job_id=job_id,
                )
            active = row.status in {JobStatus.LEASED.value, JobStatus.RUNNING.value}
            if active and row.lease_expires_at is not None and row.lease_expires_at > now:
                raise SceneLabError(
                    "Job is leased by another worker",
                    code=ErrorCode.RESULT_CONFLICT,
                    job_id=job_id,
                )
            if active:
                # Expired attempt: charge the infrastructure retry or fail the job.
                if row.attempt > INFRA_RETRIES:
                    row.status = JobStatus.FAILED.value
                    row.error_code = str(ErrorCode.WORKER_LOST)
                    row.lease_owner = None
                    row.lease_expires_at = None
                    raise SceneLabError(
                        "Lease expired and no infrastructure retry remains",
                        code=ErrorCode.WORKER_LOST,
                        job_id=job_id,
                    )
                row.attempt += 1
            row.status = JobStatus.RUNNING.value
            row.lease_owner = worker_id
            row.fencing_token += 1
            row.lease_expires_at = now + timedelta(seconds=self.lease_seconds)
            tx.flush()
            snapshot = self._snapshot(tx, row)
            return JobLease(
                job_id=row.id,
                attempt=row.attempt,
                fencing_token=row.fencing_token,
                lease_expires_at=row.lease_expires_at,
                workspace_id=f"{worker_id}-{row.id.hex[:8]}-a{row.attempt}",
                snapshot=snapshot,
                upload_policy=UPLOAD_POLICY,
            )

    def heartbeat_job(
        self, job_id: UUID, worker_id: str, attempt: int, fencing_token: int
    ) -> JobLease:
        with self.sessions.begin() as tx:
            self._guard_job(tx, job_id)
            row = self._job(tx, job_id, lock=True)
            self._require_current(row, worker_id, attempt, fencing_token)
            now = self._now(tx)
            if row.lease_expires_at is None or row.lease_expires_at <= now:
                raise SceneLabError(
                    "Lease already expired", code=ErrorCode.STALE_LEASE, job_id=job_id
                )
            row.lease_expires_at = now + timedelta(seconds=self.lease_seconds)
            tx.flush()
            snapshot = self._snapshot(tx, row)
            return JobLease(
                job_id=row.id,
                attempt=row.attempt,
                fencing_token=row.fencing_token,
                lease_expires_at=row.lease_expires_at,
                workspace_id=f"{worker_id}-{row.id.hex[:8]}-a{row.attempt}",
                snapshot=snapshot,
                upload_policy=UPLOAD_POLICY,
            )

    def commit_result(
        self,
        job_id: UUID,
        worker_id: str,
        attempt: int,
        fencing_token: int,
        manifest: EvidenceManifest,
        reader: ArtifactReader,
    ) -> JobView:
        with self.sessions.begin() as tx:
            self._guard_job(tx, job_id)
            row = self._job(tx, job_id, lock=True)
            self._require_current(row, worker_id, attempt, fencing_token)
            now = self._now(tx)
            if row.lease_expires_at is None or row.lease_expires_at <= now:
                raise SceneLabError(
                    "Lease expired before the result was committed",
                    code=ErrorCode.STALE_LEASE,
                    job_id=job_id,
                )
            expected = self._execution_job(row, JobStatus.RUNNING)
            verification = verify_manifest(
                manifest,
                expected,
                reader,
                allow_simulated=self.policy.security.allow_simulated_evidence,
            )
            if not verification.ok:
                summary = "; ".join(f"{f.code}: {f.message}" for f in verification.failures[:5])
                raise SceneLabError(
                    f"Evidence verification failed: {summary}",
                    code=ErrorCode.ARTIFACT_INVALID,
                    job_id=job_id,
                )
            if manifest.attempt != row.attempt or manifest.fencing_token != row.fencing_token:
                raise SceneLabError(
                    "Manifest does not describe the current attempt",
                    code=ErrorCode.STALE_LEASE,
                    job_id=job_id,
                )
            row.manifest_id = manifest.manifest_id
            row.manifest_sha256 = manifest.sha256()
            row.manifest_json = manifest.to_jsonable()
            row.status = JobStatus.SUCCEEDED.value
            row.error_code = None
            row.lease_owner = None
            row.lease_expires_at = None
            tx.flush()
            return self._view(row)

    def fail_job(
        self,
        job_id: UUID,
        worker_id: str,
        attempt: int,
        fencing_token: int,
        *,
        error_code: ErrorCode,
        timed_out: bool = False,
        error_json: dict[str, Any] | None = None,
        diagnostic_manifest: EvidenceManifest | None = None,
    ) -> JobView:
        """Fail an attempt, optionally publishing its verified functional diagnosis atomically.

        The pipeline independently verifies diagnostic bytes before calling this internal path.
        Keeping publication and lease release together lets GC safely protect uploaded evidence.
        """
        with self.sessions.begin() as tx:
            self._guard_job(tx, job_id)
            row = self._job(tx, job_id, lock=True)
            self._require_current(row, worker_id, attempt, fencing_token)
            if diagnostic_manifest is not None:
                now = self._now(tx)
                if row.lease_expires_at is None or row.lease_expires_at <= now:
                    raise SceneLabError(
                        "Lease expired before diagnostic publication",
                        code=ErrorCode.STALE_LEASE,
                        job_id=job_id,
                    )
                manifest = diagnostic_manifest
                if (
                    manifest.attempt != row.attempt
                    or manifest.fencing_token != row.fencing_token
                    or manifest.worker_id != worker_id
                ):
                    raise SceneLabError(
                        "Diagnostic does not describe the current attempt",
                        code=ErrorCode.STALE_LEASE,
                        job_id=job_id,
                    )
                if (
                    row.kind != JobKind.REFERENCE.value
                    or error_code != ErrorCode.UNITY_TEST_FAILURE
                    or timed_out
                    or manifest.job_id != row.id
                    or manifest.run_id != row.run_id
                    or manifest.candidate_id != row.candidate_id
                    or manifest.spec_sha256 != row.candidate_snapshot_sha256
                    or manifest.seed != row.seed
                ):
                    raise SceneLabError(
                        "Diagnostic does not describe the failed reference job",
                        code=ErrorCode.ARTIFACT_INVALID,
                        job_id=job_id,
                    )
                row.manifest_id = manifest.manifest_id
                row.manifest_sha256 = manifest.sha256()
                row.manifest_json = manifest.to_jsonable()
            row.status = (
                JobStatus.CANCELLED.value
                if error_code == ErrorCode.CANCELLED
                else JobStatus.TIMED_OUT.value
                if timed_out
                else JobStatus.FAILED.value
            )
            row.error_code = str(error_code)
            if error_json is not None:
                validate_persisted_json(error_json, "error_json")
                row.error_json = error_json
            row.lease_owner = None
            row.lease_expires_at = None
            tx.flush()
            return self._view(row)

    def reap_expired(self, *, run_id: UUID | None = None) -> list[UUID]:
        """Mark expired attempts; a retry becomes READY, otherwise the job fails."""
        reaped: list[UUID] = []
        with self.sessions.begin() as tx:
            if self.write_guard is not None:
                run_ids = (
                    [run_id]
                    if run_id is not None
                    else sorted(set(tx.scalars(select(JobRow.run_id))), key=str)
                )
                for current_run in run_ids:
                    self.write_guard(tx, current_run)
            now = self._now(tx)
            query = select(JobRow)
            if run_id is not None:
                query = query.where(JobRow.run_id == run_id)
            rows = tx.scalars(
                query.where(
                    JobRow.status.in_([JobStatus.LEASED.value, JobStatus.RUNNING.value]),
                    JobRow.lease_expires_at.is_not(None),
                    JobRow.lease_expires_at <= now,
                ).with_for_update()
            ).all()
            for row in rows:
                reaped.append(row.id)
                if row.attempt > INFRA_RETRIES:
                    row.status = JobStatus.FAILED.value
                    row.error_code = str(ErrorCode.WORKER_LOST)
                else:
                    row.status = JobStatus.READY.value
                    row.attempt += 1
                    row.fencing_token += 1
                row.lease_owner = None
                row.lease_expires_at = None
            tx.flush()
        return reaped

    # --- helpers -------------------------------------------------------------------------------- #
    def _guard_job(self, tx: Session, job_id: UUID) -> None:
        if self.write_guard is not None:
            run_id = tx.scalar(select(JobRow.run_id).where(JobRow.id == job_id))
            if run_id is not None:
                self.write_guard(tx, run_id)

    @staticmethod
    def _now(tx: Session) -> datetime:
        value = tx.execute(select(func.clock_timestamp())).scalar_one()
        return value if isinstance(value, datetime) else datetime.now(UTC)

    @staticmethod
    def _job(tx: Session, job_id: UUID, *, lock: bool = False) -> JobRow:
        query = select(JobRow).where(JobRow.id == job_id)
        if lock:
            query = query.with_for_update()
        row = tx.scalar(query)
        if row is None:
            raise SceneLabError("Job not found", code=ErrorCode.RESULT_CONFLICT, job_id=job_id)
        return row

    @staticmethod
    def _require_current(row: JobRow, worker_id: str, attempt: int, fencing_token: int) -> None:
        if (
            row.lease_owner != worker_id
            or row.attempt != attempt
            or row.fencing_token != fencing_token
        ):
            raise SceneLabError(
                "Lease is stale: another attempt owns this job",
                code=ErrorCode.STALE_LEASE,
                job_id=row.id,
            )

    @staticmethod
    def _execution_job(row: JobRow, status: JobStatus) -> ExecutionJob:
        return ExecutionJob(
            job_id=row.id,
            run_id=row.run_id,
            candidate_id=row.candidate_id,
            candidate_snapshot_sha256=row.candidate_snapshot_sha256,
            kind=JobKind(row.kind),
            seed=row.seed,
            required_capture_profile=row.required_capture_profile,
            timeout_s=row.timeout_s,
            attempt=row.attempt,
            status=status,
            lease_owner=row.lease_owner,
            fencing_token=row.fencing_token,
            lease_expires_at=row.lease_expires_at,
        )

    def _snapshot(self, tx: Session, row: JobRow) -> JobSnapshot:
        candidate = tx.get(CandidateRow, row.candidate_id)
        if candidate is None:
            raise SceneLabError(
                "Candidate not found for job",
                code=ErrorCode.RESULT_CONFLICT,
                job_id=row.id,
            )
        spec = validate_scene(dict(candidate.spec_json))
        episode = make_episode_inputs(spec, EPISODE_V1, row.seed)
        return JobSnapshot(
            candidate_id=row.candidate_id,
            kind=JobKind(row.kind),
            seed=row.seed,
            spec=spec,
            spec_sha256=spec.sha256(),
            episode_inputs=episode,
            timeout_s=row.timeout_s,
            extension_sha256=candidate.extension_hash,
        )

    @staticmethod
    def _view(row: JobRow) -> JobView:
        return JobView(
            job_id=row.id,
            run_id=row.run_id,
            candidate_id=row.candidate_id,
            kind=JobKind(row.kind),
            seed=row.seed,
            attempt=row.attempt,
            status=JobStatus(row.status),
            fencing_token=row.fencing_token,
            lease_expires_at=row.lease_expires_at,
            manifest_id=row.manifest_id,
            manifest_sha256=row.manifest_sha256,
            error_code=row.error_code,
        )
