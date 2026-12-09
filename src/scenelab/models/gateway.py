"""``ModelGateway``: typed, budgeted, provenance-recording access to text and vision models (plan T08).

Call flow for ``generate_text`` / ``generate_vision``::

    approved model? -> idempotency lookup -> deadline -> quote (bounds) -> reserve (ledger)
        -> concurrency slot -> send (provider) -> validate -> [one repair] -> settle

Accounting rules (plan §2.3, "Budget and termination semantics"):

* Nothing is sent without a reservation sized to include the initial call *and* the one permitted
  schema-repair call; a denied reservation makes no provider call.
* A capacity rejection (HTTP 429/529) is the only thing retried automatically — it was never
  processed, so it costs nothing and stays inside the same reservation.
* A timeout, dropped connection or 5xx is *indeterminate*: the reservation is consumed
  conservatively and the call is never resent automatically.  A deliberate new attempt uses its own
  idempotency key.
* Usage the provider reports is priced at the exact locked rates; missing usage is charged at the
  call's upper bound.  An unusable answer is never refunded.
* A duplicate idempotency key returns the stored response (no second call).

Payload convention: ``payload["system"]`` is the rendered prompt template (the caller records its
hash), ``payload["input"]`` is JSON-compatible task data.  The gateway appends the role's output
JSON Schema to the system prompt and asks for one JSON object (prompted JSON keeps the adapters
provider-neutral); provider-native structured outputs can be added per adapter later.
"""

from __future__ import annotations

import json
import logging
import struct
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any

from scenelab.contracts.agents import (
    AGENT_OUTPUT_MODELS,
    MAX_OUTPUT_TOKENS,
    AgentRole,
    InvocationContext,
    ModelQuote,
    ModelResponse,
    VerifiedFrame,
    validate_agent_output,
)
from scenelab.contracts.common import canonical_json_bytes, loads_model_output, sha256_hex
from scenelab.contracts.errors import (
    BudgetExhaustedError,
    ErrorCode,
    ModelSchemaInvalidError,
    SceneLabError,
    SpecInvalidError,
)
from scenelab.contracts.runs import InvocationStatus
from scenelab.models.adapters import (
    MockAdapter,
    ProviderAdapter,
    ProviderImage,
    ProviderIndeterminate,
    ProviderRejected,
    ProviderRequest,
    ProviderResult,
    RepairTurn,
)
from scenelab.models.ledger import InvocationLedger, InvocationRecord
from scenelab.models.redact import redact
from scenelab.models.registry import ModelsLock, usd

log = logging.getLogger("scenelab.models.gateway")

VISION_ROLES = frozenset({AgentRole.VISION_CRITIC, AgentRole.RANKER})
QUOTE_TTL_S = 300
REQUEST_TIMEOUT_S = 120.0
MIN_REQUEST_BUDGET_S = 5.0
MAX_CAPACITY_RETRIES = 2
MAX_RETRY_SLEEP_S = 30.0

OUTPUT_INSTRUCTIONS = (
    "OUTPUT FORMAT (strict): reply with exactly one JSON object and nothing else - no markdown "
    "fences, no commentary. It must validate against this JSON Schema:"
)


# --- helpers ------------------------------------------------------------------------------------
def frame_label(frame: VerifiedFrame) -> str:
    """The text that names one image to the model, so frame identity never has to be guessed."""
    return f"{frame.frame_id} (camera {frame.camera_id}, simulated time {frame.sim_time_s:g} s)"


def png_dimensions(data: bytes) -> tuple[int, int]:
    """Read (width, height) from a PNG header; raise POLICY_DENIED for anything else."""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise SceneLabError(
            "frame is not a PNG image", code=ErrorCode.POLICY_DENIED, field="frames"
        )
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


@lru_cache(maxsize=16)
def _schema_text(role: AgentRole) -> str:
    schema = AGENT_OUTPUT_MODELS[role].model_json_schema()
    return json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def extract_json_object(text: str) -> dict[str, Any]:
    """Pull the single JSON object out of a model reply (tolerates code fences and prose)."""
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1] if "\n" in body else ""
        body = body.rsplit("```", 1)[0].strip()
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("reply contains no JSON object")
    obj = loads_model_output(body[start : end + 1])
    if not isinstance(obj, dict):
        raise ValueError("reply JSON is not an object")
    return obj


def _summarise_errors(exc: Exception, *, max_bytes: int = 350) -> str:
    fields = getattr(exc, "field_errors", None)
    if fields:
        text = "; ".join(f"{e.field}: {e.message}" for e in fields[:6])
    else:
        text = str(exc)
    return redact(text, limit=max_bytes)


# --- gateway ---------------------------------------------------------------------------------------
class ModelGateway:
    """Implements :class:`scenelab.contracts.agents.ModelPort` on top of provider adapters."""

    def __init__(
        self,
        lock: ModelsLock,
        ledger: InvocationLedger,
        adapters: dict[str, ProviderAdapter],
        *,
        max_concurrency: int = 2,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        require_verified_prices: bool = True,
    ) -> None:
        self.lock = lock
        self.ledger = ledger
        self.adapters = adapters
        self._slots = threading.BoundedSemaphore(max_concurrency)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._sleep = sleep
        self._require_verified = require_verified_prices

    # --- configuration checks --------------------------------------------------------------------
    def _role_model(self, role: AgentRole):
        cfg = self.lock.role(role)
        entry = self.lock.approved_model(cfg.model_id)  # POLICY_DENIED if unknown / not approved
        return cfg, entry

    def _adapter(self, provider: str) -> ProviderAdapter:
        adapter = self.adapters.get(provider)
        if adapter is None:
            raise SceneLabError(
                f"no adapter configured for provider {provider!r}",
                code=ErrorCode.POLICY_DENIED,
                field="provider",
            )
        return adapter

    def _check_live(self, provider: str) -> None:
        if provider != "mock" and self._require_verified:
            self.lock.assert_live_ready()

    # --- composition ------------------------------------------------------------------------------
    def _compose(self, role: AgentRole, payload: dict[str, Any]) -> tuple[str, str]:
        base = payload.get("system")
        if not isinstance(base, str) or not base.strip():
            raise SceneLabError(
                "payload must carry a rendered system prompt",
                code=ErrorCode.POLICY_DENIED,
                field="payload.system",
            )
        system = f"{base}\n\n{OUTPUT_INSTRUCTIONS}\n{_schema_text(role)}"
        try:
            user_text = json.dumps(
                payload.get("input", {}),
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError) as exc:
            raise SceneLabError(
                f"payload input is not finite JSON: {exc}",
                code=ErrorCode.POLICY_DENIED,
                field="payload.input",
            ) from exc
        return system, user_text

    @staticmethod
    def _check_context(
        role: AgentRole,
        context: InvocationContext,
        max_model_output: int,
        locked_output_limit: int | None = None,
    ) -> None:
        if context.agent_role != role:
            raise SceneLabError(
                f"context is for role {context.agent_role.value}, call is for {role.value}",
                code=ErrorCode.POLICY_DENIED,
                field="context.agent_role",
            )
        limit = min(locked_output_limit or MAX_OUTPUT_TOKENS[role], max_model_output)
        if context.max_output_tokens > limit:
            raise SceneLabError(
                f"max_output_tokens {context.max_output_tokens} exceeds the {role.value} limit {limit}",
                code=ErrorCode.POLICY_DENIED,
                field="context.max_output_tokens",
                observed=context.max_output_tokens,
                limit=limit,
            )

    # --- ModelPort ----------------------------------------------------------------------------------
    def quote_call(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        context: InvocationContext,
        frames: list[VerifiedFrame] | None = None,
    ) -> ModelQuote:
        """Upper-bound cost of this call *including* the permitted schema-repair call.

        Unsupported billing rules (oversized images, unknown formats, too many images) and unbounded
        input are rejected here, before any reservation.
        """
        role = AgentRole(role)
        cfg, entry = self._role_model(role)
        self._check_context(role, context, entry.max_output_tokens, cfg.max_output_tokens)
        system, user_text = self._compose(role, payload)
        in_tokens = self.lock.text_tokens_upper_bound(system) + self.lock.text_tokens_upper_bound(
            user_text
        )
        if frames:
            if role not in VISION_ROLES or not entry.vision:
                raise SceneLabError(
                    f"role {role.value} on {entry.model_id} does not accept images",
                    code=ErrorCode.POLICY_DENIED,
                    field="frames",
                )
            if len(frames) > self.lock.image_billing.max_images_per_call:
                raise SceneLabError(
                    f"{len(frames)} images exceed the per-call limit "
                    f"{self.lock.image_billing.max_images_per_call}",
                    code=ErrorCode.POLICY_DENIED,
                    field="frames",
                )
            for frame in frames:
                width, height = png_dimensions(frame.rgb_png)
                in_tokens += self.lock.image_tokens_upper_bound(width, height)
                in_tokens += self.lock.text_tokens_upper_bound(f"Image: {frame_label(frame)}")
        if in_tokens > cfg.max_input_tokens:
            raise SceneLabError(
                f"input of up to {in_tokens} tokens exceeds the {role.value} limit "
                f"{cfg.max_input_tokens}",
                code=ErrorCode.POLICY_DENIED,
                field="payload",
                observed=in_tokens,
                limit=cfg.max_input_tokens,
            )
        out = context.max_output_tokens
        repair_in = in_tokens + out + self.lock.repair_instruction_tokens
        cost = self.lock.cost_usd(entry.model_id, in_tokens, out) + self.lock.cost_usd(
            entry.model_id, repair_in, out
        )
        return ModelQuote(
            model_id=entry.model_id,
            input_tokens_upper_bound=in_tokens,
            max_output_tokens=out,
            repair_attempts=1,
            cost_upper_bound_usd=float(cost),
            price_table_sha256=self.lock.table_sha256,
            expires_at=self._clock() + timedelta(seconds=QUOTE_TTL_S),
        )

    def generate_text(
        self, role: AgentRole, payload: dict[str, Any], context: InvocationContext
    ) -> ModelResponse:
        return self._call(AgentRole(role), payload, None, context)

    def generate_vision(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        frames: list[VerifiedFrame],
        context: InvocationContext,
    ) -> ModelResponse:
        if not frames:
            raise SceneLabError(
                "generate_vision requires at least one verified frame",
                code=ErrorCode.POLICY_DENIED,
                field="frames",
            )
        return self._call(AgentRole(role), payload, frames, context)

    # --- the call ----------------------------------------------------------------------------------------
    def _call(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        frames: list[VerifiedFrame] | None,
        context: InvocationContext,
    ) -> ModelResponse:
        cfg, entry = self._role_model(role)
        self._adapter(
            entry.provider
        )  # fail early, before reserving, if the provider is unavailable
        self._check_live(entry.provider)

        existing = self.ledger.lookup(context.run_id, context.idempotency_key)
        if existing is not None and existing.status != InvocationStatus.RESERVED:
            return self._replay(existing)

        remaining = (context.deadline_at - self._clock()).total_seconds()
        if remaining < MIN_REQUEST_BUDGET_S:
            raise BudgetExhaustedError(
                "the invocation deadline has passed; no model call was made",
                cap="wall_time_s",
                run_id=context.run_id,
            )
        quote = self.quote_call(role, payload, context, frames)
        system, user_text = self._compose(role, payload)
        prompt_hash = sha256_hex(str(payload["system"]))
        input_hash = sha256_hex(
            canonical_json_bytes(
                {
                    "role": role.value,
                    "input_hashes": context.input_hashes,
                    "input": sha256_hex(user_text),
                    "frames": [f.rgb_sha256 for f in (frames or [])],
                }
            )
        )
        record = existing or self.ledger.reserve(
            context, quote, input_hash=input_hash, prompt_hash=prompt_hash
        )
        if record.status != InvocationStatus.RESERVED:  # raced: another worker already settled it
            return self._replay(record)

        if not self._slots.acquire(timeout=max(0.0, remaining - MIN_REQUEST_BUDGET_S)):
            self.ledger.record_failure(
                record.invocation_id, error_code=ErrorCode.BUDGET_EXHAUSTED, spent_usd=Decimal(0)
            )
            raise BudgetExhaustedError(
                "no model concurrency slot became available before the deadline",
                cap="model_concurrency",
                run_id=context.run_id,
            )
        try:
            return self._execute(
                record, quote, role, cfg, entry, system, user_text, frames, context
            )
        finally:
            self._slots.release()

    def _replay(self, record: InvocationRecord) -> ModelResponse:
        """A stored outcome for this idempotency key is reused; an uncertain one is never resent."""
        if record.status == InvocationStatus.SUCCEEDED and record.response is not None:
            return ModelResponse.model_validate(record.response)
        if record.status == InvocationStatus.FAILED:
            raise SceneLabError(
                f"an earlier call with this idempotency key failed ({record.error_code}); "
                "use a new idempotency key for a deliberate retry",
                code=record.error_code or ErrorCode.MODEL_PROVIDER_ERROR,
                retryable=False,
            )
        raise SceneLabError(
            f"an earlier call with this idempotency key is {record.status.value}; "
            "its outcome is uncertain and it is not resent automatically",
            code=ErrorCode.MODEL_PROVIDER_ERROR,
            retryable=False,
        )

    # --- one reserved invocation ------------------------------------------------------------------------
    def _execute(
        self,
        record: InvocationRecord,
        quote: ModelQuote,
        role: AgentRole,
        cfg,
        entry,
        system: str,
        user_text: str,
        frames: list[VerifiedFrame] | None,
        context: InvocationContext,
    ) -> ModelResponse:
        adapter = self._adapter(entry.provider)
        images = tuple(
            ProviderImage("image/png", f.rgb_png, label=frame_label(f)) for f in (frames or [])
        )
        base = ProviderRequest(
            model_id=entry.model_id,
            system=system,
            user_text=user_text,
            images=images,
            max_output_tokens=quote.max_output_tokens,
            effort=cfg.effort if entry.default_effort is not None else None,
            temperature=cfg.temperature,
            idempotency_key=context.idempotency_key,
        )
        call1_ub = self.lock.cost_usd(
            entry.model_id, quote.input_tokens_upper_bound, quote.max_output_tokens
        )
        call2_ub = self.lock.cost_usd(
            entry.model_id,
            quote.input_tokens_upper_bound
            + quote.max_output_tokens
            + self.lock.repair_instruction_tokens,
            quote.max_output_tokens,
        )
        reserved = record.reserved_usd
        self.ledger.mark_sent(record.invocation_id)

        spent = Decimal(0)
        in_total: int | None = 0
        out_total: int | None = 0
        latency = 0.0
        last: ProviderResult | None = None
        attempt_text: str | None = None
        error_summary = ""

        def fail(
            code: str, exc: Exception, *, indeterminate: bool = False, charge: Decimal | None = None
        ) -> None:
            self.ledger.record_failure(
                record.invocation_id,
                error_code=code,
                spent_usd=reserved if indeterminate else (spent if charge is None else charge),
                indeterminate=indeterminate,
                input_tokens=in_total,
                output_tokens=out_total,
            )
            log.warning(
                "model_call_failed %s",
                json.dumps(
                    {
                        "role": role.value,
                        "model": entry.model_id,
                        "code": code,
                        "run_id": str(context.run_id),
                    }
                ),
            )
            raise exc

        for attempt in (1, 2):
            request = base
            upper = call1_ub if attempt == 1 else call2_ub
            if attempt == 2:
                request = ProviderRequest(
                    **{
                        **base.__dict__,
                        "repair": RepairTurn(
                            assistant_text=attempt_text or "",
                            instruction=self._repair_instruction(error_summary),
                        ),
                    }
                )
            try:
                last = self._send(adapter, request, context)
            except ProviderRejected as exc:
                code = (
                    ErrorCode.MODEL_SCHEMA_INVALID
                    if attempt == 2
                    else ErrorCode.MODEL_PROVIDER_ERROR
                )
                fail(code, SceneLabError(redact(str(exc)), code=code, retryable=exc.retryable))
            except ProviderIndeterminate as exc:
                fail(
                    ErrorCode.MODEL_PROVIDER_ERROR,
                    SceneLabError(
                        f"the provider call is indeterminate ({exc.kind}); the reservation stays "
                        "consumed and the call is not resent automatically",
                        code=ErrorCode.MODEL_PROVIDER_ERROR,
                        retryable=False,
                    ),
                    indeterminate=True,
                )
            assert last is not None
            latency += last.latency_ms
            call_cost = (
                self.lock.cost_usd(entry.model_id, last.input_tokens, last.output_tokens)
                if last.input_tokens is not None and last.output_tokens is not None
                else upper  # missing usage stays conservatively charged
            )
            spent += call_cost
            if last.input_tokens is None or in_total is None:
                in_total = None
            else:
                in_total += last.input_tokens
            if last.output_tokens is None or out_total is None:
                out_total = None
            else:
                out_total += last.output_tokens

            served = last.served_model
            if served and not (served == entry.model_id or served.startswith(entry.model_id + "-")):
                fail(
                    ErrorCode.POLICY_DENIED,
                    SceneLabError(
                        f"provider served model {served!r} but {entry.model_id!r} was requested",
                        code=ErrorCode.POLICY_DENIED,
                        field="model_id",
                    ),
                )
            if last.stop_reason == "refusal":
                fail(
                    ErrorCode.MODEL_PROVIDER_ERROR,
                    SceneLabError(
                        "the model declined the request"
                        + (f" ({last.refusal_category})" if last.refusal_category else ""),
                        code=ErrorCode.MODEL_PROVIDER_ERROR,
                        retryable=False,
                    ),
                )
            try:
                parsed = extract_json_object(last.text)
                validate_agent_output(role, parsed)
            except (ValueError, SpecInvalidError, ModelSchemaInvalidError) as exc:
                attempt_text = last.text
                error_summary = _summarise_errors(exc)
                if last.stop_reason == "max_tokens":
                    error_summary = (
                        "the reply was cut off at the output token limit; " + error_summary
                    )
                if attempt == 1:
                    continue
                fail(
                    ErrorCode.MODEL_SCHEMA_INVALID,
                    ModelSchemaInvalidError(
                        f"{role.value} output is invalid after one repair: {error_summary}",
                        getattr(exc, "field_errors", None),
                        run_id=context.run_id,
                    ),
                )
            response = ModelResponse(
                output=parsed,
                model_id=entry.model_id,
                input_tokens=in_total,
                output_tokens=out_total,
                actual_cost_usd=float(usd(spent)),
                provider_request_id=last.request_id,
                latency_ms=latency,
            )
            self.ledger.record_success(record.invocation_id, response, spent)
            log.info(
                "model_call %s",
                json.dumps(
                    {
                        "role": role.value,
                        "model": entry.model_id,
                        "run_id": str(context.run_id),
                        "attempts": attempt,
                        "input_tokens": in_total,
                        "output_tokens": out_total,
                        "cost_usd": float(usd(spent)),
                        "request_id": last.request_id,
                        "price_table": quote.price_table_sha256[:12],
                    }
                ),
            )
            return response
        raise AssertionError("unreachable")  # pragma: no cover

    def _repair_instruction(self, error_summary: str) -> str:
        text = (
            "Your previous reply was not valid. Problems: "
            f"{error_summary or 'unknown'}. Reply again with ONE corrected JSON object only, "
            "validating against the same schema. No commentary."
        )
        while self.lock.text_tokens_upper_bound(text) > self.lock.repair_instruction_tokens:
            error_summary = error_summary[: max(0, len(error_summary) // 2)]
            text = (
                f"Your previous reply was not valid. Problems: {error_summary or 'unknown'}. "
                "Reply again with ONE corrected JSON object only. No commentary."
            )
        return text

    def _send(
        self, adapter: ProviderAdapter, request: ProviderRequest, context: InvocationContext
    ) -> ProviderResult:
        """Send once; retry only capacity rejections (never processed), within the deadline."""
        last_error: ProviderRejected | None = None
        for attempt in range(MAX_CAPACITY_RETRIES + 1):
            remaining = (context.deadline_at - self._clock()).total_seconds()
            if remaining < MIN_REQUEST_BUDGET_S:
                raise last_error or ProviderRejected(
                    "the deadline left no time for the request", retryable=False
                )
            timed = ProviderRequest(
                **{**request.__dict__, "timeout_s": min(REQUEST_TIMEOUT_S, remaining)}
            )
            try:
                return adapter.complete(timed)
            except ProviderRejected as exc:
                last_error = exc
                if not exc.retryable or attempt == MAX_CAPACITY_RETRIES:
                    raise
                delay = min(
                    MAX_RETRY_SLEEP_S, exc.retry_after if exc.retry_after else 2.0 * (attempt + 1)
                )
                if remaining - delay < MIN_REQUEST_BUDGET_S:
                    raise
                self._sleep(delay)
        raise AssertionError("unreachable")  # pragma: no cover


def build_gateway(
    lock: ModelsLock,
    ledger: InvocationLedger,
    *,
    live: bool = False,
    mock: MockAdapter | None = None,
    spend_guard: Any | None = None,
    **kwargs: Any,
) -> ModelGateway:
    """Assemble a gateway.  ``live=True`` adds one adapter per provider used by the locked roles
    (needs operator-verified prices) and passes every reservation through the monthly spend guard
    (DEC-43; ``spend_guard`` overrides the one configured by the environment)."""
    adapters: dict[str, ProviderAdapter] = {"mock": mock or MockAdapter()}
    if live:
        from scenelab.models.adapters import AnthropicAdapter, DeepSeekAdapter
        from scenelab.models.monthly_budget import MonthlyGuardedLedger, MonthlySpendGuard

        lock.assert_live_ready()
        providers = {lock.approved_model(cfg.model_id).provider for cfg in lock.roles.values()}
        if "anthropic" in providers:
            adapters["anthropic"] = AnthropicAdapter()
        if "deepseek" in providers:
            adapters["deepseek"] = DeepSeekAdapter()
        ledger = MonthlyGuardedLedger(ledger, spend_guard or MonthlySpendGuard.from_env())
    return ModelGateway(lock, ledger, adapters, **kwargs)
