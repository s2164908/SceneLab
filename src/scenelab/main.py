"""FastAPI factory. Startup validates service configuration; migrations remain explicit."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from scenelab.api.auth import TokenAuth
from scenelab.api.routes import router
from scenelab.contracts.common import loc_to_field
from scenelab.contracts.errors import ApiErrorCode, ErrorCode, SceneLabError
from scenelab.storage.database import create_database_engine
from scenelab.storage.repository import RunRepository

_STATUS: dict[str, int] = {
    ApiErrorCode.UNAUTHENTICATED: 401,
    ApiErrorCode.FORBIDDEN: 403,
    ApiErrorCode.NOT_FOUND: 404,
    ApiErrorCode.IDEMPOTENCY_CONFLICT: 409,
    ApiErrorCode.REVISION_CONFLICT: 409,
    ApiErrorCode.ILLEGAL_TRANSITION: 409,
    ApiErrorCode.JOB_NOT_READY: 409,
    ApiErrorCode.RESULT_NOT_READY: 409,
    ApiErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.POLICY_DENIED: 403,
    ErrorCode.BUDGET_EXHAUSTED: 409,
    ErrorCode.SPEC_INVALID: 422,
    ErrorCode.STALE_LEASE: 409,
    ErrorCode.RESULT_CONFLICT: 409,
    ErrorCode.WORKER_LOST: 409,
    ErrorCode.ARTIFACT_INVALID: 422,
    ErrorCode.ARTIFACT_STORE_UNAVAILABLE: 503,
}


def create_app(
    *,
    repository: RunRepository | None = None,
    auth: TokenAuth | None = None,
    jobs: object | None = None,
    artifact_store: object | None = None,
    artifact_reader: object | None = None,
    recovery: object | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        owned_engine = None
        application.state.auth = auth or TokenAuth.from_environment()
        if repository is None:
            url = os.environ.get("DATABASE_URL")
            if not url:
                raise RuntimeError("DATABASE_URL is required for the SceneLab API")
            owned_engine = create_database_engine(url)
            application.state.repository = RunRepository(owned_engine)
        else:
            application.state.repository = repository
        if jobs is not None:
            application.state.jobs = jobs
        else:
            from scenelab.orchestration.leases import JobRepository

            application.state.jobs = JobRepository(application.state.repository.engine)
        if artifact_store is not None:
            application.state.artifact_store = artifact_store
        else:
            from scenelab.paths import var_dir
            from scenelab.storage.artifacts import LocalArtifactStore

            application.state.artifact_store = LocalArtifactStore(var_dir() / "store")
        if artifact_reader is not None:
            application.state.artifact_reader = artifact_reader
        else:
            from scenelab.storage.artifacts import StoreReader

            application.state.artifact_reader = StoreReader(application.state.artifact_store)
        from scenelab.orchestration.recovery import RecoveryManager
        from scenelab.orchestration.scheduler import Scheduler

        application.state.recovery = recovery or RecoveryManager(
            application.state.repository.engine,
            scheduler=Scheduler(
                application.state.repository.engine, owner_id=f"api-recovery-{uuid4().hex}"
            ),
            jobs=application.state.jobs,
        )
        try:
            yield
        finally:
            if owned_engine is not None:
                owned_engine.dispose()

    application = FastAPI(title="SceneLab", version="0.1.0", lifespan=lifespan)
    application.include_router(router)

    @application.exception_handler(SceneLabError)
    async def domain_error(request: Request, exc: SceneLabError):
        status = _STATUS.get(exc.code, 500)
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
        return JSONResponse(
            exc.to_envelope(uuid4().hex).to_jsonable(), status_code=status, headers=headers
        )

    @application.exception_handler(RequestValidationError)
    async def request_error(request: Request, exc: RequestValidationError):
        loc = tuple(exc.errors()[0]["loc"])
        if loc and loc[0] in {"body", "query", "path"}:
            loc = loc[1:]
        field = loc_to_field(loc).encode("utf-8", errors="backslashreplace").decode("utf-8")
        error = SceneLabError(
            "Invalid request field", code=ApiErrorCode.VALIDATION_ERROR, field=field
        )
        return JSONResponse(error.to_envelope(uuid4().hex).to_jsonable(), status_code=422)

    @application.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        trace_id = uuid4().hex
        # Raw SQL, request values and token-bearing exception text never enter this log.
        logging.getLogger("scenelab.api").error(
            "Unhandled API error trace=%s type=%s sqlstate=%s",
            trace_id,
            type(exc).__name__,
            getattr(getattr(exc, "orig", None), "sqlstate", None),
        )
        error = SceneLabError("Internal service error", code=ErrorCode.INTERNAL_ERROR)
        return JSONResponse(error.to_envelope(trace_id).to_jsonable(), status_code=500)

    return application


app = create_app()
