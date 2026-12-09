"""Terminal-callback delivery (plan T15): registry, HMAC signing, retrying dispatcher.

A run only ever names a *registered* ``callback_id``; the destination URL and signing secret are
operator configuration (``config/callbacks.yaml`` + an environment variable), never request data.
Delivery is a separate, retryable concern: a callback failure never downgrades an accepted result.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, Literal, Protocol, runtime_checkable
from urllib.parse import urlsplit
from uuid import UUID

import yaml
from pydantic import Field, StringConstraints

from scenelab.contracts.common import (
    ContractModel,
    Sha256Hex,
    StrictInt,
    canonical_json_bytes,
    sha256_hex,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.ports import DeliveryReceipt, ResultPort
from scenelab.contracts.runs import BudgetUsage, RunStatus
from scenelab.paths import config_dir

SIGNATURE_HEADER = "X-SceneLab-Signature"
TIMESTAMP_HEADER = "X-SceneLab-Timestamp"
DELIVERY_HEADER = "X-SceneLab-Delivery"
DEFAULT_RETRY_DELAYS_S = (5, 30, 120)
MAX_SKEW_S = 300
POST_TIMEOUT_S = 10.0


class CallbackTarget(ContractModel):
    callback_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_\-]{1,64}$")]
    url: str
    secret_env: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")]
    description: str = ""


class CallbackRegistry:
    """Operator-registered destinations, keyed by ``callback_id``."""

    def __init__(self, targets: Mapping[str, CallbackTarget]) -> None:
        for target in targets.values():
            _check_url(target.url)
        self._targets = dict(targets)

    @classmethod
    def load(cls, path: Path | None = None) -> CallbackRegistry:
        raw = yaml.safe_load((path or config_dir() / "callbacks.yaml").read_text(encoding="utf-8"))
        targets = {
            cid: CallbackTarget(callback_id=cid, **{k: v for k, v in body.items()})
            for cid, body in (raw.get("callbacks") or {}).items()
        }
        return cls(targets)

    def ids(self) -> list[str]:
        return sorted(self._targets)

    def get(self, callback_id: str) -> CallbackTarget | None:
        return self._targets.get(callback_id)

    def require(self, callback_id: str) -> CallbackTarget:
        target = self.get(callback_id)
        if target is None:
            raise SceneLabError(
                f"callback {callback_id!r} is not registered",
                code=ErrorCode.POLICY_DENIED,
                field="callback_id",
            )
        return target


def _check_url(url: str) -> None:
    parts = urlsplit(url)
    local = parts.hostname in {"127.0.0.1", "localhost", "::1"}
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        raise ValueError(f"callback URL {url!r} must be http(s) without credentials")
    if parts.scheme == "http" and not local:
        raise ValueError(f"callback URL {url!r} must use https unless it targets localhost")


# --- signing ------------------------------------------------------------------------------------
# The signature covers a simple, exactly reproducible *signing string* of identity fields, not a
# re-serialised JSON body (JavaScript and Python format floats differently, so a body hash cannot be
# recomputed reliably by the n8n side).  The callback is a trigger plus status hint: n8n fetches the
# authoritative result over its own authenticated API channel and ignores every unsigned field.
def signing_string(payload: CallbackPayload, timestamp: int) -> str:
    """``<timestamp>.<delivery_id>.<run_id>.<status>.<terminal_revision>.<manifest_sha256 or ''>``."""
    return ".".join(
        (
            str(timestamp),
            str(payload.delivery_id),
            str(payload.run_id),
            payload.status.value,
            str(payload.terminal_revision),
            payload.manifest_sha256 or "",
        )
    )


def sign_message(secret: bytes, message: str) -> str:
    """``sha256=<hex>`` HMAC of ``message``."""
    return f"sha256={hmac.new(secret, message.encode(), hashlib.sha256).hexdigest()}"


def verify_signature(
    secret: bytes, message: str, timestamp: int, signature: str, *, now: float | None = None
) -> bool:
    """Constant-time check, with replay protection through a bounded timestamp skew."""
    current = time.time() if now is None else now
    if abs(current - timestamp) > MAX_SKEW_S:
        return False
    return hmac.compare_digest(sign_message(secret, message), signature)


# --- payload ------------------------------------------------------------------------------------
class CallbackPayload(ContractModel):
    delivery_id: UUID
    run_id: UUID
    status: RunStatus
    terminal_revision: Annotated[StrictInt, Field(ge=1)]
    result_url: Annotated[str, StringConstraints(max_length=500)]
    manifest_sha256: Sha256Hex | None = None
    budget_usage: BudgetUsage
    terminal_reason: Annotated[str, StringConstraints(max_length=500)] | None = None


# --- delivery store -------------------------------------------------------------------------------
@dataclass(frozen=True)
class DeliveryRecord:
    delivery_id: UUID
    run_id: UUID
    callback_id: str
    terminal_revision: int
    status: Literal["pending", "delivered", "failed"] = "pending"
    attempts: int = 0
    last_error: str | None = None
    result_sha256: str | None = None


@runtime_checkable
class DeliveryStore(Protocol):
    def get_or_create(
        self, run_id: UUID, callback_id: str, terminal_revision: int
    ) -> DeliveryRecord:
        """Unique on ``(run_id, callback_id, terminal_revision)``."""

    def save(self, record: DeliveryRecord) -> DeliveryRecord: ...


class InMemoryDeliveryStore:
    def __init__(self) -> None:
        self._by_key: dict[tuple[UUID, str, int], DeliveryRecord] = {}
        self._lock = Lock()

    def get_or_create(
        self, run_id: UUID, callback_id: str, terminal_revision: int
    ) -> DeliveryRecord:
        key = (run_id, callback_id, terminal_revision)
        with self._lock:
            if key not in self._by_key:
                self._by_key[key] = DeliveryRecord(
                    uuid.uuid4(), run_id, callback_id, terminal_revision
                )
            return self._by_key[key]

    def save(self, record: DeliveryRecord) -> DeliveryRecord:
        key = (record.run_id, record.callback_id, record.terminal_revision)
        with self._lock:
            current = self._by_key.get(key)
            if current is not None and current.status == "delivered":
                return current
            self._by_key[key] = record
            return record


class DbDeliveryStore:
    """PostgreSQL-backed delivery store for the callback outbox (plan T15)."""

    def __init__(self, engine: Any) -> None:
        from sqlalchemy.orm import sessionmaker

        self.sessions = sessionmaker(engine, expire_on_commit=False)

    def get_or_create(
        self, run_id: UUID, callback_id: str, terminal_revision: int
    ) -> DeliveryRecord:
        from sqlalchemy import select

        from scenelab.storage.models import CallbackDeliveryRow

        with self.sessions.begin() as tx:
            row = tx.scalar(
                select(CallbackDeliveryRow).where(
                    CallbackDeliveryRow.run_id == run_id,
                    CallbackDeliveryRow.callback_id == callback_id,
                    CallbackDeliveryRow.terminal_revision == terminal_revision,
                )
            )
            if row is None:
                row = CallbackDeliveryRow(
                    delivery_id=uuid.uuid4(),
                    run_id=run_id,
                    callback_id=callback_id,
                    terminal_revision=terminal_revision,
                    status="pending",
                    attempts=0,
                )
                tx.add(row)
                tx.flush()
            return self._record(row)

    def save(self, record: DeliveryRecord) -> DeliveryRecord:
        from scenelab.storage.models import CallbackDeliveryRow

        with self.sessions.begin() as tx:
            row = tx.get(CallbackDeliveryRow, record.delivery_id, with_for_update=True)
            if row is None:
                raise ValueError(f"delivery {record.delivery_id} is not stored")
            # A late failed POST cannot downgrade an overlapping successful retry.
            # Keep the existing HTTP-success contract, with a monotonic terminal delivery state.
            if row.status == "delivered":
                return self._record(row)
            row.status = record.status
            row.attempts = record.attempts
            row.last_error = record.last_error
            row.result_sha256 = record.result_sha256
            tx.flush()
        return record

    @staticmethod
    def _record(row: Any) -> DeliveryRecord:
        return DeliveryRecord(
            delivery_id=row.delivery_id,
            run_id=row.run_id,
            callback_id=row.callback_id,
            terminal_revision=row.terminal_revision,
            status=row.status,
            attempts=row.attempts,
            last_error=row.last_error,
            result_sha256=row.result_sha256,
        )


PostFn = Callable[[str, Mapping[str, str], bytes, float], int]


def http_post(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
    """POST without following redirects (a redirect would leave the registered destination)."""
    import httpx

    with httpx.Client(follow_redirects=False, timeout=timeout) as client:
        return client.post(url, content=body, headers=dict(headers)).status_code


# --- dispatcher --------------------------------------------------------------------------------------
class CallbackDispatcher:
    """Delivers the signed terminal payload; retries at 5/30/120 s, then reports failed delivery."""

    def __init__(
        self,
        registry: CallbackRegistry,
        store: DeliveryStore,
        results: ResultPort,
        *,
        api_base_url: str,
        post: PostFn = http_post,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        retry_delays_s: tuple[int, ...] = DEFAULT_RETRY_DELAYS_S,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.registry = registry
        self.store = store
        self.results = results
        self.api_base_url = api_base_url.rstrip("/")
        self._post, self._sleep, self._clock = post, sleep, clock
        self.retry_delays_s = retry_delays_s
        self._environ = environ if environ is not None else os.environ

    def _receipt(self, record: DeliveryRecord) -> DeliveryReceipt:
        return DeliveryReceipt(
            delivery_id=record.delivery_id,
            run_id=record.run_id,
            callback_id=record.callback_id,
            terminal_revision=record.terminal_revision,
            status=record.status,
            attempts=record.attempts,
            result_sha256=record.result_sha256,
        )

    def build_payload(self, record: DeliveryRecord) -> CallbackPayload:
        result = self.results.finalize_result(record.run_id)
        return CallbackPayload(
            delivery_id=record.delivery_id,
            run_id=record.run_id,
            status=result.status,
            terminal_revision=record.terminal_revision,
            result_url=f"{self.api_base_url}/v1/runs/{record.run_id}/result",
            manifest_sha256=result.accepted_manifest_sha256,
            budget_usage=result.budget_usage,
            terminal_reason=result.terminal_reason,
        )

    def dispatch(self, run_id: UUID, callback_id: str, revision: int) -> DeliveryReceipt:
        """Deliver once per ``(run, callback, terminal revision)``; a delivered record is final."""
        target = self.registry.require(callback_id)
        record = self.store.get_or_create(run_id, callback_id, revision)
        if record.status == "delivered":
            return self._receipt(record)
        secret = self._environ.get(target.secret_env)
        if not secret:
            record = self.store.save(
                replace(
                    record,
                    status="failed",
                    last_error=f"signing secret {target.secret_env} is not set",
                )
            )
            return self._receipt(record)
        payload = self.build_payload(record)
        body = canonical_json_bytes(payload)
        digest = sha256_hex(body)
        attempts = record.attempts
        error: str | None = None
        for delay in (0, *self.retry_delays_s):
            if delay:
                self._sleep(delay)
            attempts += 1
            timestamp = int(self._clock())
            headers = {
                "Content-Type": "application/json",
                SIGNATURE_HEADER: sign_message(secret.encode(), signing_string(payload, timestamp)),
                TIMESTAMP_HEADER: str(timestamp),
                DELIVERY_HEADER: str(record.delivery_id),
            }
            try:
                status = self._post(target.url, headers, body, POST_TIMEOUT_S)
            except Exception as exc:  # network failure: retry on schedule
                error = f"{type(exc).__name__}: {exc}"[:300]
                continue
            if 200 <= status < 300:
                record = self.store.save(
                    replace(
                        record,
                        status="delivered",
                        attempts=attempts,
                        last_error=None,
                        result_sha256=digest,
                    )
                )
                return self._receipt(record)
            error = f"destination answered HTTP {status}"
        record = self.store.save(
            replace(
                record, status="failed", attempts=attempts, last_error=error, result_sha256=digest
            )
        )
        return self._receipt(record)

    def retry_failed(self, run_id: UUID, callback_id: str, revision: int) -> DeliveryReceipt:
        """Explicitly re-run a failed delivery (a separately retryable operation)."""
        record = self.store.get_or_create(run_id, callback_id, revision)
        if record.status == "failed":
            self.store.save(replace(record, status="pending"))
        return self.dispatch(run_id, callback_id, revision)
