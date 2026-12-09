"""The single-agent cells' model turn over the provider (wiring for S3-B15).

S* and S*-struct run one tool-using context: each turn sends the context manager's request (system,
the nine tools, the messages so far) and appends the assistant's blocks as returned, thinking blocks
included (the API takes them back unchanged).  This module makes that request with the official SDK,
SDK retries off, at the locked role's effort and output cap, to the locked model's provider: since
DEC-43 Anthropic's own API for ``claude-haiku-5-5`` (DeepSeek's Anthropic-compatible endpoint for the
retired ``deepseek-flash``).  On Anthropic the request asks for automatic prompt caching, so each
turn re-reads the previous turns' prefix at the cache-read rate, as DeepSeek cached it on its own;
the usage is priced at the stage 3 lock's rates (cache writes and reads at their own rates).  The
retry rule is the role call's (``provider.py``): a capacity rejection (429, 529) is retried at most
twice; anything that may have been processed is never resent and is charged its worst case.  A turn
that yields no usable reply raises :class:`TurnFailed`, so the harness counts it and appends nothing
to the context.  With a spend guard each turn first reserves its worst case against the month's API
budget (DEC-43).  Credentials come from the provider's environment variable (``ANTHROPIC_API_KEY``);
nothing here reads ``.env``.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final, NoReturn

from scenelab.contracts.common import sha256_hex
from scenelab.models.monthly_budget import MonthlyBudgetExhausted, MonthlySpendGuard
from scenelab.models.redact import redact
from scenelab.models.stage3_lock import (
    Stage3Model,
    Stage3Role,
    call_cost_usd,
    load_stage3_lock,
    worst_case_usd,
)
from scenelab.runs_v2.provider import (
    AUTH_STATUSES,
    BACKOFF_S,
    MAX_RETRIES,
    CallRecord,
    Outcome,
    ProviderAborted,
    request_sha256,
    write_io,
)
from scenelab.runs_v2.single_agent import TurnFailed, TurnResponse

DEEPSEEK_ANTHROPIC_URL: Final = "https://api.deepseek.com/anthropic"
# (credential variable, base URL) per provider; None is the SDK's default, Anthropic's own API.
ENDPOINTS: Final[dict[str, tuple[str, str | None]]] = {
    "anthropic": ("ANTHROPIC_API_KEY", None),
    "deepseek": ("DEEPSEEK_API_KEY", DEEPSEEK_ANTHROPIC_URL),
}
DEFAULT_TIMEOUT_S: Final = 600.0


def request_bytes_bound(request: Mapping[str, Any], *, max_input_tokens: int) -> int:
    """A token bound for a request that may have been processed without usage: its UTF-8 JSON
    bytes (a token covers at least one byte), never above the role's input cap.

    Images are base64 in the JSON, so their bytes run to hundreds of times their tokens (Claude
    Haiku 5.5: 1,196 tokens for a 1280x720 frame); the context manager already refuses a request over
    ``max_input_tokens``, so no request that was sent can have had more prompt tokens than that."""
    size = len(json.dumps(request, sort_keys=True, default=str).encode())
    return min(size, max_input_tokens)


def _retry_after(exc: Any) -> float | None:
    try:
        raw = exc.response.headers.get("retry-after")
        return float(raw) if raw is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def _block(block: Any) -> dict[str, Any]:
    if isinstance(block, dict):
        return dict(block)
    dumped: dict[str, Any] = block.model_dump(mode="json", exclude_none=True)
    return dumped


@dataclass
class ProviderTurnModel:
    """A ``TurnModel`` for S* and S*-struct over the Messages API of the model's provider."""

    model: Stage3Model
    role_name: str
    role: Stage3Role
    client: Any | None = None
    timeout_s: float = DEFAULT_TIMEOUT_S
    sleep: Callable[[float], None] = time.sleep
    sink: Callable[[CallRecord], None] | None = None
    guard: MonthlySpendGuard | None = None
    records: list[CallRecord] = field(default_factory=list)
    sink_failures: list[str] = field(default_factory=list)
    io_sink: Callable[[dict[str, Any]], None] | None = None  # per-turn model I/O (06 §14)
    _logged: int = 0  # messages already in the I/O log

    @property
    def credential_env(self) -> str:
        return ENDPOINTS[self.model.provider][0]

    def _client(self) -> Any:
        if self.client is None:
            import anthropic

            base_url = ENDPOINTS[self.model.provider][1]
            kwargs: dict[str, Any] = {"max_retries": 0}
            if base_url is not None:
                kwargs["base_url"] = base_url
            key = os.environ.get(self.credential_env)
            if not key:
                # Without an explicit key the SDK would fall back to ANTHROPIC_API_KEY (and send it
                # to another provider's endpoint) or to a login profile: neither is the run's key.
                raise ProviderAborted(f"no {self.credential_env} in the environment")
            kwargs["api_key"] = key
            self.client = anthropic.Anthropic(**kwargs)
        return self.client

    def _secrets(self) -> list[str]:
        value = os.environ.get(self.credential_env)
        return [value] if value else []

    def __call__(self, request: dict[str, Any]) -> TurnResponse:
        if self.guard is None:
            return self._turn(request)
        bound = request_bytes_bound(request, max_input_tokens=self.role.max_input_tokens)
        worst = worst_case_usd(
            self.model, prompt_tokens=bound, max_output_tokens=self.role.max_output_tokens
        )
        try:
            held = self.guard.reserve(worst, source=f"stage3:{self.role_name}")
        except MonthlyBudgetExhausted as exc:
            raise ProviderAborted(exc.message) from exc
        spent = worst  # an unexpected failure keeps the worst case charged
        try:
            response = self._turn(request)
            spent = response.usd
            return response
        except TurnFailed as exc:
            spent = exc.usd
            raise
        except ProviderAborted:
            spent = Decimal("0")  # raised only after a definite rejection, which costs nothing
            raise
        finally:
            self.guard.settle(held, spent)

    def _turn(self, request: dict[str, Any]) -> TurnResponse:
        import anthropic

        kwargs: dict[str, Any] = {
            "model": self.model.model_id,
            "max_tokens": self.role.max_output_tokens,
            "system": request["system"],
            "tools": request["tools"],
            "messages": request["messages"],
            "timeout": self.timeout_s,
        }
        if self.role.effort:
            kwargs["output_config"] = {"effort": self.role.effort}
        if self.model.provider == "anthropic":
            kwargs["cache_control"] = {"type": "ephemeral"}  # cache the prefix up to the last block
        attempts = 0
        while True:
            attempts += 1
            try:
                message = self._client().messages.create(**kwargs)
            except (anthropic.RateLimitError, anthropic.OverloadedError) as exc:
                if attempts <= MAX_RETRIES:
                    wait = _retry_after(exc)
                    self.sleep(min(wait if wait is not None else BACKOFF_S**attempts, 60.0))
                    continue
                self._fail(request, "rejected", attempts, exc, Decimal("0"))
            except (anthropic.APITimeoutError, anthropic.APIConnectionError) as exc:
                self._indeterminate(request, attempts, exc)
            except anthropic.APIStatusError as exc:
                status = int(getattr(exc, "status_code", 0) or 0)
                if status >= 500:
                    self._indeterminate(request, attempts, exc)
                if status in AUTH_STATUSES:
                    self._record(request, "rejected", attempts, 0, 0, Decimal("0"), True)
                    raise ProviderAborted(
                        f"provider refused the credential or account ({status})"
                    ) from exc
                self._fail(request, "rejected", attempts, exc, Decimal("0"))
            return self._processed(request, message, attempts)

    def _processed(self, request: Mapping[str, Any], message: Any, attempts: int) -> TurnResponse:
        usage = getattr(message, "usage", None)
        in_tokens: Any = getattr(usage, "input_tokens", None)
        out_tokens: Any = getattr(usage, "output_tokens", None)
        known = in_tokens is not None and out_tokens is not None
        if known:
            written = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
            fresh = int(in_tokens) + written
            cached = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
            out = int(out_tokens)
            usd = call_cost_usd(
                self.model,
                input_tokens=int(in_tokens),
                cache_write_5m_tokens=written,
                cache_read_tokens=cached,
                output_tokens=out,
            )
        else:
            # Processed without usage: charge the worst case, as for an indeterminate request.
            fresh = request_bytes_bound(request, max_input_tokens=self.role.max_input_tokens)
            cached, out = 0, self.role.max_output_tokens
            usd = worst_case_usd(self.model, prompt_tokens=fresh, max_output_tokens=out)
        stop = str(message.stop_reason or "")
        content = [_block(b) for b in (message.content or [])]
        usable = any(
            b.get("type") == "tool_use"
            or (b.get("type") == "text" and str(b.get("text", "")).strip())
            for b in content
        )
        outcome: Outcome = "refused" if stop == "refusal" else ("ok" if usable else "empty")
        self._record(
            request,
            outcome,
            attempts,
            fresh + cached,
            out,
            usd,
            known,
            served=getattr(message, "model", None),
            request_id=getattr(message, "id", None),
            stop=stop,
        )
        rec = self.records[-1]
        messages = list(request.get("messages", []))
        io = {
            "seq": rec.seq,
            "role": self.role_name,
            "request_sha256": rec.request_sha256,
            "system_sha256": sha256_hex(str(request.get("system", "")).encode()),
            "new_messages": messages[self._logged :],  # since the last logged turn
            "content": content,
        }
        write_io(self.io_sink, io, self.sink_failures)
        self._logged = len(messages) + 1  # the reply comes back as the next assistant message
        if not usable:
            # Billed, but nothing to append: an empty assistant turn would be rejected by the next
            # request and a refusal gives the agent nothing to act on.
            raise TurnFailed(
                f"the reply was {outcome} (stop reason {stop!r})", usd=usd, outcome=outcome
            )
        return TurnResponse(
            content=content, input_tokens_total=fresh + cached, usd=usd, stop_reason=stop
        )

    def _indeterminate(self, request: Mapping[str, Any], attempts: int, exc: Exception) -> NoReturn:
        bound = request_bytes_bound(request, max_input_tokens=self.role.max_input_tokens)
        usd = worst_case_usd(
            self.model, prompt_tokens=bound, max_output_tokens=self.role.max_output_tokens
        )
        self._fail(request, "indeterminate", attempts, exc, usd, tokens=bound)

    def _fail(
        self,
        request: Mapping[str, Any],
        outcome: Outcome,
        attempts: int,
        exc: Exception,
        usd: Decimal,
        *,
        tokens: int = 0,
    ) -> NoReturn:
        message = redact(f"{type(exc).__name__}: {exc}", secrets=self._secrets(), limit=500)
        out = self.role.max_output_tokens if outcome == "indeterminate" else 0
        self._record(request, outcome, attempts, tokens, out, usd, False, error=message)
        raise TurnFailed(message, usd=usd, outcome=outcome) from exc

    def _record(
        self,
        request: Mapping[str, Any],
        outcome: Outcome,
        attempts: int,
        tin: int,
        tout: int,
        usd: Decimal,
        known: bool,
        *,
        served: str | None = None,
        request_id: str | None = None,
        stop: str | None = None,
        error: str | None = None,
    ) -> None:
        rec = CallRecord(
            seq=len(self.records),
            role=self.role_name,
            prompt_sha256=sha256_hex(str(request.get("system", "")).encode()),
            request_sha256=request_sha256(request),
            model_id=self.model.model_id,
            effort=self.role.effort,
            outcome=outcome,
            attempts=attempts,
            input_tokens=tin,
            output_tokens=tout,
            usd=str(usd),
            usage_known=known,
            served_model=served,
            request_id=request_id,
            stop_reason=stop,
            error=error,
        )
        self.records.append(rec)
        if self.sink is not None:
            try:
                self.sink(rec)
            except OSError as exc:
                # The call is spent: its cost still reaches the budget, and the missing log row
                # shows in the record's recompute (call log against budget).
                self.sink_failures.append(redact(str(exc), limit=200))


def locked_turn_model(
    cell: str,
    *,
    sink: Callable[[CallRecord], None] | None = None,
    guard: MonthlySpendGuard | None = None,
    io_sink: Callable[[dict[str, Any]], None] | None = None,
) -> ProviderTurnModel:
    """S* (``single_agent``) or S*-struct (``single_agent_struct``) at the locked settings, behind
    the monthly spend guard configured by the environment unless ``guard`` is given."""
    lock = load_stage3_lock()
    role_name = {"S*": "single_agent", "S*-struct": "single_agent_struct"}[cell]
    role = lock.roles[role_name]
    return ProviderTurnModel(
        lock.model(role.model_id),
        role_name,
        role,
        sink=sink,
        guard=guard or MonthlySpendGuard.from_env(),
        io_sink=io_sink,
    )
