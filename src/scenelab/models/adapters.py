"""Provider adapters (provider-neutral).

An adapter performs exactly **one** provider request: it never retries and never accounts.  The
gateway owns retries, reservations and the ledger.  Errors say what is known about the request:

* :class:`ProviderRejected` — definitely not processed (capacity rejection, bad request, auth).
  ``retryable`` rejections (HTTP 429 / 529) may be retried inside the same reservation.
* :class:`ProviderIndeterminate` — may have been processed (timeout, dropped connection, 5xx).
  Never resent automatically; the reservation is consumed conservatively.

A refusal is *not* an error: it is a processed request whose ``stop_reason`` is ``"refusal"`` and
whose usage is recorded.
"""

from __future__ import annotations

import os
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from scenelab.models.redact import redact


@dataclass(frozen=True)
class ProviderImage:
    media_type: str
    data: bytes
    label: str | None = None  # names the image to the model; sent as text right before it


@dataclass(frozen=True)
class RepairTurn:
    """The single schema-repair follow-up: the model's previous text and the correction request."""

    assistant_text: str
    instruction: str


@dataclass(frozen=True)
class ProviderRequest:
    model_id: str
    system: str
    user_text: str
    images: tuple[ProviderImage, ...] = ()
    max_output_tokens: int = 1024
    effort: str | None = None
    temperature: float | None = None
    timeout_s: float = 120.0
    repair: RepairTurn | None = None
    idempotency_key: str | None = None


@dataclass(frozen=True)
class ProviderResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    request_id: str | None = None
    stop_reason: str | None = None
    served_model: str | None = None
    latency_ms: float = 0.0
    refusal_category: str | None = None


class ProviderError(Exception):
    """Base class for adapter failures."""


class ProviderRejected(ProviderError):
    """The provider definitively did not process the request."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        retryable: bool = False,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after


class ProviderIndeterminate(ProviderError):
    """The request may have been processed (timeout, dropped connection, 5xx)."""

    def __init__(self, message: str, *, kind: str = "indeterminate") -> None:
        super().__init__(message)
        self.kind = kind


@runtime_checkable
class ProviderAdapter(Protocol):
    provider: str

    def complete(self, request: ProviderRequest) -> ProviderResult: ...


# --- deterministic mock ---------------------------------------------------------------------------
Scripted = ProviderResult | ProviderError | Callable[[ProviderRequest], ProviderResult]


class MockAdapter:
    """Scripted provider for tests and the offline demo; makes no network call."""

    provider = "mock"

    def __init__(self, *, served_model: str | None = None) -> None:
        self.requests: list[ProviderRequest] = []
        self._queue: deque[Scripted] = deque()
        self._default: Scripted | None = None
        self._served_model = served_model

    def script(self, *items: Scripted) -> MockAdapter:
        self._queue.extend(items)
        return self

    def default(self, item: Scripted) -> MockAdapter:
        self._default = item
        return self

    def complete(self, request: ProviderRequest) -> ProviderResult:
        self.requests.append(request)
        item = self._queue.popleft() if self._queue else self._default
        if item is None:
            raise AssertionError("MockAdapter has no scripted result")
        if isinstance(item, ProviderError):
            raise item
        result = item(request) if callable(item) else item
        if self._served_model is not None and result.served_model is None:
            result = ProviderResult(**{**result.__dict__, "served_model": self._served_model})
        return result

    @staticmethod
    def ok(
        text: str,
        *,
        input_tokens: int | None = 100,
        output_tokens: int | None = 50,
        served_model: str | None = None,
        stop_reason: str = "end_turn",
    ) -> ProviderResult:
        return ProviderResult(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            request_id="mock-request",
            stop_reason=stop_reason,
            served_model=served_model,
            latency_ms=1.0,
        )


# --- Anthropic ------------------------------------------------------------------------------------
class AnthropicAdapter:
    """Claude through the official SDK.

    The SDK's own retries are disabled (``max_retries=0``): a hidden retry after an uncertain
    request would be an automatic resend.  Credentials come from the environment variable *named*
    in the model lock (never from a file in the repo); when it is unset the SDK's own resolution
    (OAuth profile, workload identity) applies and a missing credential surfaces as a rejection.
    No ``temperature``/``top_p``/``top_k`` is sent unless the role config sets one, and ``thinking``
    is left at the model default (it cannot be disabled on the Claude 5-family models used here).
    """

    provider = "anthropic"

    def __init__(
        self,
        client: Any | None = None,
        *,
        credential_env: str = "ANTHROPIC_API_KEY",
        base_url: str | None = None,
    ) -> None:
        self._client = client
        self._credential_env = credential_env
        self._base_url = base_url

    def _secrets(self) -> list[str]:
        value = os.environ.get(self._credential_env)
        return [value] if value else []

    def _get_client(self) -> Any:
        if self._client is None:
            import anthropic

            kwargs: dict[str, Any] = {"max_retries": 0}
            key = os.environ.get(self._credential_env)
            if key:
                kwargs["api_key"] = key
            elif self._base_url:
                # An endpoint that is not Anthropic's must never be handed another provider's
                # credential: with no explicit key the SDK falls back to ANTHROPIC_API_KEY and
                # would send it to this host (DeepSeek, in stage 3).
                raise ProviderRejected(
                    f"no provider credential available: {self._credential_env} is not set",
                    status=401,
                )
            if self._base_url:
                kwargs["base_url"] = self._base_url
            try:
                self._client = anthropic.Anthropic(**kwargs)
            except Exception as exc:  # no credential could be resolved
                raise ProviderRejected(
                    redact(f"no provider credential available: {exc}", secrets=self._secrets()),
                    status=401,
                ) from exc
        return self._client

    @staticmethod
    def _messages(request: ProviderRequest) -> list[dict[str, Any]]:
        import base64

        content: list[dict[str, Any]] = []
        for img in request.images:
            if img.label:
                content.append({"type": "text", "text": f"Image: {img.label}"})
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": img.media_type,
                        "data": base64.standard_b64encode(img.data).decode("ascii"),
                    },
                }
            )
        content.append({"type": "text", "text": request.user_text})
        messages: list[dict[str, Any]] = [{"role": "user", "content": content}]
        if request.repair is not None:
            messages.append({"role": "assistant", "content": request.repair.assistant_text})
            messages.append({"role": "user", "content": request.repair.instruction})
        return messages

    def complete(self, request: ProviderRequest) -> ProviderResult:
        import anthropic

        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": request.model_id,
            "max_tokens": request.max_output_tokens,
            "system": request.system,
            "messages": self._messages(request),
            "timeout": request.timeout_s,
        }
        if request.effort:
            kwargs["output_config"] = {"effort": request.effort}
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        started = time.monotonic()
        secrets = self._secrets()
        try:
            message = client.messages.create(**kwargs)
        except TypeError as exc:
            # The SDK raises a bare TypeError when no credential can be resolved while building
            # request headers; that is a rejection, not a programming error.
            if "authentication" not in str(exc).lower():
                raise
            raise ProviderRejected(
                redact(f"no provider credential available: {exc}", secrets=secrets), status=401
            ) from exc
        except anthropic.RateLimitError as exc:
            raise ProviderRejected(
                redact(str(exc), secrets=secrets),
                status=429,
                retryable=True,
                retry_after=_retry_after(exc),
            ) from exc
        except anthropic.OverloadedError as exc:
            raise ProviderRejected(
                redact(str(exc), secrets=secrets),
                status=529,
                retryable=True,
                retry_after=_retry_after(exc),
            ) from exc
        except anthropic.APITimeoutError as exc:
            raise ProviderIndeterminate("provider request timed out", kind="timeout") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderIndeterminate(
                redact(f"provider connection failed: {exc}", secrets=secrets), kind="connection"
            ) from exc
        except anthropic.APIStatusError as exc:
            status = int(getattr(exc, "status_code", 0) or 0)
            if status >= 500:
                raise ProviderIndeterminate(
                    redact(f"provider server error {status}: {exc}", secrets=secrets),
                    kind="server_error",
                ) from exc
            raise ProviderRejected(
                redact(f"provider rejected the request ({status}): {exc}", secrets=secrets),
                status=status,
            ) from exc
        return _to_result(message, latency_ms=(time.monotonic() - started) * 1000.0)


# --- DeepSeek (Anthropic-compatible Messages API) -------------------------------------------------
class DeepSeekAdapter(AnthropicAdapter):
    """DeepSeek V4 through its Anthropic-compatible Messages endpoint.

    DeepSeek serves the Anthropic wire shape at ``https://api.deepseek.com/anthropic``, so request
    building and response/error handling are shared with :class:`AnthropicAdapter`.  What differs:

    * the credential is read from ``DEEPSEEK_API_KEY`` (never from a file in the repo);
    * reasoning depth is selected with ``output_config.effort`` (``low``/``high``/``max``; the
      locked roles use ``max``) and thinking blocks are dropped so only the answer text is kept;
    * usage reports ``cache_creation_input_tokens``/``cache_read_input_tokens`` and is summed into
      the billed input count exactly like the Anthropic path.
    """

    provider = "deepseek"

    def __init__(
        self,
        client: Any | None = None,
        *,
        credential_env: str = "DEEPSEEK_API_KEY",
        base_url: str = "https://api.deepseek.com/anthropic",
    ) -> None:
        super().__init__(client, credential_env=credential_env, base_url=base_url)


def _retry_after(exc: Any) -> float | None:
    try:
        raw = exc.response.headers.get("retry-after")
        return float(raw) if raw is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def _to_result(message: Any, *, latency_ms: float) -> ProviderResult:
    text = "".join(
        getattr(block, "text", "") or ""
        for block in (message.content or [])
        if getattr(block, "type", None) == "text"
    )
    usage = getattr(message, "usage", None)
    input_tokens: int | None = None
    output_tokens: int | None = None
    if usage is not None and getattr(usage, "input_tokens", None) is not None:
        # Cache-read/creation tokens are billed too; summing them is the conservative choice.
        input_tokens = (
            int(usage.input_tokens)
            + int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
            + int(getattr(usage, "cache_read_input_tokens", 0) or 0)
        )
    if usage is not None and getattr(usage, "output_tokens", None) is not None:
        output_tokens = int(usage.output_tokens)
    details = getattr(message, "stop_details", None)
    return ProviderResult(
        text=text,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        request_id=getattr(message, "_request_id", None) or getattr(message, "id", None),
        stop_reason=getattr(message, "stop_reason", None),
        served_model=getattr(message, "model", None),
        latency_ms=latency_ms,
        refusal_category=getattr(details, "category", None) if details is not None else None,
    )
