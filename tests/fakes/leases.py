"""``FakeJobRepository``: in-memory lease fencing used to *prepare* scheduler work before T05.

It models the documented semantics (30 s leases, monotonically increasing fencing tokens, one
infrastructure retry, idempotent commit, stale-token rejection) but is not evidence that the real
PostgreSQL-backed implementation behaves this way; T05's own tests prove that.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from uuid import UUID

from scenelab.contracts.errors import ErrorCode, ResultConflictError, SceneLabError, StaleLeaseError
from scenelab.contracts.evidence import EvidenceManifest, ExecutionJob, JobStatus
from scenelab.contracts.runs import JobLease, JobSnapshot, JobView
from tests.fakes import FakeClock

LEASE_S = 30


@dataclass
class _Job:
    job: ExecutionJob
    snapshot: JobSnapshot
    status: JobStatus = JobStatus.READY
    attempt: int = 1
    token: int = 0
    owner: str | None = None
    claim_id: str | None = None
    expires_at: object = None
    retries_used: int = 0
    manifest_sha: str | None = None
    manifest: EvidenceManifest | None = None
    history: list[str] = field(default_factory=list)


class FakeJobRepository:
    def __init__(self, clock: FakeClock | None = None) -> None:
        self.clock = clock or FakeClock()
        self._jobs: dict[UUID, _Job] = {}

    def add_job(self, job: ExecutionJob, snapshot: JobSnapshot) -> None:
        self._jobs[job.job_id] = _Job(job=job, snapshot=snapshot, attempt=job.attempt)

    def status(self, job_id: UUID) -> JobStatus:
        return self._jobs[job_id].status

    def _lease(self, j: _Job) -> JobLease:
        return JobLease(
            job_id=j.job.job_id,
            attempt=j.attempt,
            fencing_token=j.token,
            lease_expires_at=j.expires_at,
            workspace_id=f"ws-{j.job.job_id.hex[:8]}-{j.attempt}",
            snapshot=j.snapshot,
        )

    def _view(self, j: _Job) -> JobView:
        return JobView(
            job_id=j.job.job_id,
            run_id=j.job.run_id,
            candidate_id=j.job.candidate_id,
            kind=j.job.kind,
            seed=j.job.seed,
            attempt=j.attempt,
            status=j.status,
            fencing_token=j.token,
            lease_expires_at=j.expires_at if j.status == JobStatus.LEASED else None,
            manifest_id=j.manifest.manifest_id if j.manifest else None,
            manifest_sha256=j.manifest_sha,
        )

    def claim_job(self, job_id: UUID, worker_id: str, claim_id: str) -> JobLease:
        j = self._jobs[job_id]
        if j.status == JobStatus.LEASED and j.claim_id == claim_id and j.owner == worker_id:
            return self._lease(j)  # repeating the same successful claim returns the same lease
        if j.status != JobStatus.READY:
            raise SceneLabError("job is not ready", code="JOB_NOT_READY", job_id=job_id)
        j.status, j.token, j.owner, j.claim_id = JobStatus.LEASED, j.token + 1, worker_id, claim_id
        j.expires_at = self.clock.now() + timedelta(seconds=LEASE_S)
        return self._lease(j)

    def heartbeat_job(self, job_id: UUID, attempt: int, fencing_token: int) -> JobLease:
        j = self._jobs[job_id]
        if j.status != JobStatus.LEASED or (attempt, fencing_token) != (j.attempt, j.token):
            raise StaleLeaseError("stale lease", job_id=job_id)
        j.expires_at = self.clock.now() + timedelta(seconds=LEASE_S)
        return self._lease(j)

    def expire_leases(self) -> list[UUID]:
        """Reap expired leases: WORKER_LOST, then one infrastructure retry with a larger token."""
        reaped: list[UUID] = []
        for j in self._jobs.values():
            if j.status == JobStatus.LEASED and j.expires_at <= self.clock.now():
                reaped.append(j.job.job_id)
                j.history.append(ErrorCode.WORKER_LOST.value)
                if j.retries_used < 1:
                    j.retries_used += 1
                    j.attempt += 1
                    j.status, j.owner, j.claim_id, j.expires_at = JobStatus.READY, None, None, None
                else:
                    j.status = JobStatus.FAILED
        return reaped

    def commit_result(
        self, job_id: UUID, attempt: int, fencing_token: int, manifest: EvidenceManifest
    ) -> JobView:
        j = self._jobs[job_id]
        digest = manifest.sha256()
        if j.status == JobStatus.SUCCEEDED:
            if (attempt, fencing_token) == (j.attempt, j.token) and digest == j.manifest_sha:
                return self._view(j)  # same manifest again: same result
            if digest != j.manifest_sha and (attempt, fencing_token) == (j.attempt, j.token):
                raise ResultConflictError(
                    "a different manifest was already committed", job_id=job_id
                )
            raise StaleLeaseError("late result for a finished job", job_id=job_id)
        if j.status != JobStatus.LEASED or (attempt, fencing_token) != (j.attempt, j.token):
            raise StaleLeaseError("late result after the lease was replaced", job_id=job_id)
        j.status, j.manifest, j.manifest_sha = JobStatus.SUCCEEDED, manifest, digest
        return self._view(j)
