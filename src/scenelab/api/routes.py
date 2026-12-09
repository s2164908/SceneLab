"""Run creation/inspection and asynchronous cancellation requests (plan T02)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field, ValidationError
from starlette.concurrency import run_in_threadpool

from scenelab.api.auth import current_caller
from scenelab.contracts.common import ContractModel, loads_strict
from scenelab.contracts.errors import ApiErrorCode, ErrorCode, SceneLabError
from scenelab.contracts.events import EventView
from scenelab.contracts.evidence import EvidenceManifest
from scenelab.contracts.runs import (
    Caller,
    CallerRole,
    CandidateView,
    JobLease,
    JobView,
    RunRequest,
    RunResult,
    RunView,
    UploadPermit,
    UploadRequest,
)
from scenelab.orchestration.leases import JobRepository
from scenelab.orchestration.recovery import IsolationReport, RecoverySummary, WorkerCapabilities
from scenelab.storage.repository import RunRepository, require_key

router = APIRouter(prefix="/v1")
Authenticated = Annotated[Caller, Depends(current_caller)]


class CancelRequest(ContractModel):
    reason: str = Field(min_length=1, max_length=1000, strict=True)


class WorkerClaim(ContractModel):
    worker_id: str = Field(min_length=1, max_length=128, strict=True)
    claim_id: str = Field(min_length=1, max_length=128, strict=True)


class WorkerLeaseRef(ContractModel):
    worker_id: str = Field(min_length=1, max_length=128, strict=True)
    attempt: int = Field(ge=1, strict=True)
    fencing_token: int = Field(ge=1, strict=True)


class WorkerCommit(WorkerLeaseRef):
    manifest: EvidenceManifest


class WorkerFail(WorkerLeaseRef):
    error_code: ErrorCode
    timed_out: bool = False


class WorkerUploadRequest(ContractModel):
    worker_id: str = Field(min_length=1, max_length=128, strict=True)
    request: UploadRequest


def repository(request: Request) -> RunRepository:
    return request.app.state.repository


def job_repository(request: Request) -> JobRepository:
    return request.app.state.jobs


def worker_caller(caller: Caller) -> None:
    if caller.role not in {CallerRole.WORKER, CallerRole.OPERATOR}:
        raise SceneLabError("Caller role cannot operate jobs", code=ApiErrorCode.FORBIDDEN)


async def parse_body(request: Request, model):
    try:
        return model.model_validate(loads_strict(await request.body()))
    except ValidationError as exc:
        # Only the field is returned; raw input might contain secrets.
        field = ".".join(str(part) for part in exc.errors(include_input=False)[0]["loc"])
        raise SceneLabError(
            "Invalid request field", code=ApiErrorCode.VALIDATION_ERROR, field=field
        ) from None
    except (ValueError, TypeError, UnicodeError):
        raise SceneLabError(
            "Body must be strict JSON without duplicate keys or nonfinite values",
            code=ApiErrorCode.VALIDATION_ERROR,
            field="body",
        ) from None


def mutating_caller(caller: Caller):
    if caller.role not in {CallerRole.N8N, CallerRole.OPERATOR}:
        raise SceneLabError("Caller role cannot modify runs", code=ApiErrorCode.FORBIDDEN)


def operator_caller(caller: Caller) -> None:
    if caller.role != CallerRole.OPERATOR:
        raise SceneLabError("Operator role required", code=ApiErrorCode.FORBIDDEN)


@router.post("/runs/{run_id}/recover", response_model=RecoverySummary)
def recover_run(run_id: UUID, request: Request, caller: Authenticated):
    operator_caller(caller)
    repository(request).authorize_read(run_id, caller)
    return request.app.state.recovery.recover_run(run_id)


@router.get("/workers/isolation", response_model=IsolationReport)
def worker_isolation(
    request: Request,
    caller: Authenticated,
    workers: str = Query(min_length=1, max_length=1024),
):
    operator_caller(caller)
    identities = [worker.strip() for worker in workers.split(",")]
    if len(identities) > 16 or any(not worker or len(worker) > 128 for worker in identities):
        raise SceneLabError(
            "Invalid worker list", code=ApiErrorCode.VALIDATION_ERROR, field="workers"
        )
    return request.app.state.recovery.check_worker_isolation(identities)


@router.get("/workers/{worker_id}/capabilities", response_model=WorkerCapabilities)
def worker_capabilities(worker_id: str, request: Request, caller: Authenticated):
    operator_caller(caller)
    return request.app.state.recovery.worker_capabilities(worker_id)


@router.post("/runs", status_code=202, response_model=RunView)
async def create_run(request: Request, caller: Authenticated, body: RunRequest):
    mutating_caller(caller)
    key = require_key(request.headers.get("Idempotency-Key", ""))
    body = await parse_body(request, RunRequest)
    return await run_in_threadpool(repository(request).create_run, body, caller, key)


@router.get("/runs/{run_id}", response_model=RunView)
def get_run(run_id: UUID, request: Request, caller: Authenticated):
    repo = repository(request)
    repo.authorize_read(run_id, caller)
    return repo.get_run(run_id)


@router.get("/runs/{run_id}/candidates", response_model=list[CandidateView])
def candidates(run_id: UUID, request: Request, caller: Authenticated):
    repo = repository(request)
    repo.authorize_read(run_id, caller)
    return repo.list_candidates(run_id)


@router.get("/runs/{run_id}/events", response_model=list[EventView])
def events(
    run_id: UUID,
    request: Request,
    caller: Authenticated,
    after_revision: int = Query(default=0, ge=0),
):
    repo = repository(request)
    repo.authorize_read(run_id, caller)
    return repo.list_events(run_id, after_revision)


@router.get("/runs/{run_id}/result", response_model=RunResult)
def run_result(run_id: UUID, request: Request, caller: Authenticated):
    repo = repository(request)
    repo.authorize_read(run_id, caller)
    from scenelab.storage.models import RunRow

    with repo.sessions() as tx:
        row = tx.get(RunRow, run_id)
    if row is None:
        raise SceneLabError("Run not found", code=ApiErrorCode.NOT_FOUND, run_id=run_id)
    if row.result_json is None:
        raise SceneLabError(
            "The run has no authoritative result yet",
            code=ApiErrorCode.RESULT_NOT_READY,
            run_id=run_id,
        )
    return RunResult.model_validate(row.result_json)


@router.post("/runs/{run_id}/cancel", status_code=202, response_model=RunView)
async def cancel(run_id: UUID, request: Request, caller: Authenticated, body: CancelRequest):
    mutating_caller(caller)
    key = require_key(request.headers.get("Idempotency-Key", ""))
    body = await parse_body(request, CancelRequest)
    return await run_in_threadpool(
        repository(request).request_cancel, run_id, caller, key, body.reason
    )


@router.post("/jobs/{job_id}/claim", response_model=JobLease)
async def claim_job(job_id: UUID, request: Request, caller: Authenticated):
    worker_caller(caller)
    body = await parse_body(request, WorkerClaim)
    return await run_in_threadpool(
        job_repository(request).claim_job, job_id, body.worker_id, body.claim_id
    )


@router.post("/jobs/{job_id}/heartbeat", response_model=JobLease)
async def heartbeat_job(job_id: UUID, request: Request, caller: Authenticated):
    worker_caller(caller)
    body = await parse_body(request, WorkerLeaseRef)
    return await run_in_threadpool(
        job_repository(request).heartbeat_job,
        job_id,
        body.worker_id,
        body.attempt,
        body.fencing_token,
    )


@router.post("/jobs/{job_id}/commit", response_model=JobView)
async def commit_job(job_id: UUID, request: Request, caller: Authenticated):
    worker_caller(caller)
    body = await parse_body(request, WorkerCommit)
    reader = request.app.state.artifact_reader
    return await run_in_threadpool(
        job_repository(request).commit_result,
        job_id,
        body.worker_id,
        body.attempt,
        body.fencing_token,
        body.manifest,
        reader,
    )


@router.post("/jobs/{job_id}/fail", response_model=JobView)
async def fail_job(job_id: UUID, request: Request, caller: Authenticated):
    worker_caller(caller)
    body = await parse_body(request, WorkerFail)
    return await run_in_threadpool(
        job_repository(request).fail_job,
        job_id,
        body.worker_id,
        body.attempt,
        body.fencing_token,
        error_code=body.error_code,
        timed_out=body.timed_out,
    )


@router.post("/jobs/{job_id}/uploads/permit", response_model=UploadPermit)
async def issue_permit(job_id: UUID, request: Request, caller: Authenticated):
    worker_caller(caller)
    body = await parse_body(request, WorkerUploadRequest)
    from scenelab.workers.upload import issue_upload_permit

    job = await run_in_threadpool(job_repository(request).get_job, job_id)
    if job.status.value not in {"RUNNING", "LEASED"}:
        raise SceneLabError(
            "Upload permits are only issued while the job is leased",
            code=ApiErrorCode.JOB_NOT_READY,
        )
    return await run_in_threadpool(issue_upload_permit, job_id, body.request)
