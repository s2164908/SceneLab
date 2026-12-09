"""Typed failure codes, the API error envelope and the exception hierarchy (plan §3)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import Field, ValidationError

from scenelab.contracts.common import ContractModel, loc_to_field, loc_to_pointer


class ErrorCode(StrEnum):
    SPEC_INVALID = "SPEC_INVALID"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    MODEL_SCHEMA_INVALID = "MODEL_SCHEMA_INVALID"
    MODEL_PROVIDER_ERROR = "MODEL_PROVIDER_ERROR"
    SEARCH_UNAVAILABLE = "SEARCH_UNAVAILABLE"
    POLICY_DENIED = "POLICY_DENIED"
    UNITY_LICENSE_ERROR = "UNITY_LICENSE_ERROR"
    UNITY_IMPORT_ERROR = "UNITY_IMPORT_ERROR"
    UNITY_COMPILE_ERROR = "UNITY_COMPILE_ERROR"
    UNITY_TEST_FAILURE = "UNITY_TEST_FAILURE"
    UNITY_TIMEOUT = "UNITY_TIMEOUT"
    WORKER_LOST = "WORKER_LOST"
    STALE_LEASE = "STALE_LEASE"
    ARTIFACT_INVALID = "ARTIFACT_INVALID"
    ARTIFACT_STORE_UNAVAILABLE = "ARTIFACT_STORE_UNAVAILABLE"
    RESULT_CONFLICT = "RESULT_CONFLICT"
    REPLAY_FAILURE = "REPLAY_FAILURE"
    CANCELLED = "CANCELLED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


# API-level codes used by the endpoint table in plan §3 that are not terminal run failures.
class ApiErrorCode(StrEnum):
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    JOB_NOT_READY = "JOB_NOT_READY"
    RESULT_NOT_READY = "RESULT_NOT_READY"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    REVISION_CONFLICT = "REVISION_CONFLICT"
    ILLEGAL_TRANSITION = "ILLEGAL_TRANSITION"
    VALIDATION_ERROR = "VALIDATION_ERROR"


# Whether a caller may reasonably retry the same request later.
RETRYABLE_CODES: frozenset[str] = frozenset(
    {
        ErrorCode.MODEL_PROVIDER_ERROR,
        ErrorCode.SEARCH_UNAVAILABLE,
        ErrorCode.UNITY_TIMEOUT,
        ErrorCode.WORKER_LOST,
        ErrorCode.ARTIFACT_STORE_UNAVAILABLE,
        ApiErrorCode.JOB_NOT_READY,
        ApiErrorCode.RESULT_NOT_READY,
        ApiErrorCode.REVISION_CONFLICT,
    }
)


class ErrorDetail(ContractModel):
    field: str | None = None
    observed: Any | None = None
    limit: Any | None = None


class ErrorEnvelope(ContractModel):
    """``{code,message,retryable,run_id?,job_id?,detail:{field?,observed?,limit?},trace_id}``."""

    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=2000)
    retryable: bool
    run_id: UUID | None = None
    job_id: UUID | None = None
    detail: ErrorDetail = Field(default_factory=ErrorDetail)
    trace_id: str = Field(min_length=1, max_length=64)


class FieldError(ContractModel):
    """One structural problem inside a validated payload, naming the exact field."""

    field: str
    pointer: str
    code: str
    message: str
    observed: Any | None = None
    limit: Any | None = None


class SceneLabError(Exception):
    """Base class for deliberate, typed failures."""

    code: str = ErrorCode.INTERNAL_ERROR

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        retryable: bool | None = None,
        run_id: UUID | None = None,
        job_id: UUID | None = None,
        field: str | None = None,
        observed: Any | None = None,
        limit: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = str(code)
        self.retryable = self.code in RETRYABLE_CODES if retryable is None else retryable
        self.run_id = run_id
        self.job_id = job_id
        self.field = field
        self.observed = observed
        self.limit = limit

    def to_envelope(self, trace_id: str) -> ErrorEnvelope:
        return ErrorEnvelope(
            code=str(self.code),
            message=self.message[:2000],
            retryable=self.retryable,
            run_id=self.run_id,
            job_id=self.job_id,
            detail=ErrorDetail(
                field=self.field, observed=_jsonable(self.observed), limit=self.limit
            ),
            trace_id=trace_id,
        )

    def __repr__(self) -> str:
        return f"{type(self).__name__}(code={self.code!r}, message={self.message!r})"


def _jsonable(value: Any, depth: int = 0) -> Any:
    """Keep ``observed`` JSON-safe and small (NaN/inf and exotic objects become strings)."""
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, str):
        return value if len(value) <= 200 else value[:200] + "…"
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else repr(value)
    if depth >= 3:
        return repr(value)[:200]
    if isinstance(value, (list, tuple)):
        return [_jsonable(v, depth + 1) for v in value[:20]]
    if isinstance(value, dict):
        return {str(k): _jsonable(v, depth + 1) for k, v in list(value.items())[:20]}
    return repr(value)[:200]


_LIMIT_KEYS = (
    "ge",
    "gt",
    "le",
    "lt",
    "max_length",
    "min_length",
    "multiple_of",
    "expected",
    "pattern",
)


def field_errors_from_validation_error(exc: ValidationError) -> list[FieldError]:
    """Translate a Pydantic error into one :class:`FieldError` per offending field."""
    out: list[FieldError] = []
    for err in exc.errors(include_url=False, include_context=True, include_input=True):
        loc = tuple(err["loc"])
        ctx = err.get("ctx") or {}
        limit = next((ctx[k] for k in _LIMIT_KEYS if k in ctx), None)
        out.append(
            FieldError(
                field=loc_to_field(loc),
                pointer=loc_to_pointer(loc),
                code=str(err["type"]),
                message=str(err["msg"]),
                observed=_jsonable(err.get("input")),
                limit=_jsonable(limit),
            )
        )
    return out


class SpecInvalidError(SceneLabError):
    """A payload failed structural validation; ``field_errors`` pins each offending field."""

    code = ErrorCode.SPEC_INVALID

    def __init__(self, field_errors: list[FieldError], *, what: str = "scene spec") -> None:
        first = field_errors[0]
        summary = f"{what} is invalid: {first.field}: {first.message}"
        if len(field_errors) > 1:
            summary += f" (+{len(field_errors) - 1} more)"
        super().__init__(summary, field=first.field, observed=first.observed, limit=first.limit)
        self.field_errors = field_errors

    @property
    def fields(self) -> list[str]:
        return [e.field for e in self.field_errors]


class PolicyDeniedError(SceneLabError):
    code = ErrorCode.POLICY_DENIED


class ModelSchemaInvalidError(SceneLabError):
    code = ErrorCode.MODEL_SCHEMA_INVALID

    def __init__(self, message: str, field_errors: list[FieldError] | None = None, **kw: Any):
        super().__init__(message, **kw)
        self.field_errors = field_errors or []


class BudgetExhaustedError(SceneLabError):
    code = ErrorCode.BUDGET_EXHAUSTED

    def __init__(self, message: str, *, cap: str, **kw: Any) -> None:
        super().__init__(message, field=cap, **kw)
        self.cap = cap


class StaleLeaseError(SceneLabError):
    code = ErrorCode.STALE_LEASE


class ArtifactInvalidError(SceneLabError):
    code = ErrorCode.ARTIFACT_INVALID


class ArtifactStoreUnavailableError(SceneLabError):
    code = ErrorCode.ARTIFACT_STORE_UNAVAILABLE


class ResultConflictError(SceneLabError):
    code = ErrorCode.RESULT_CONFLICT
