"""``FakeModelPort``: scripted, recorded, offline implementation of ``ModelPort``."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from scenelab.contracts.agents import (
    AgentRole,
    InvocationContext,
    ModelQuote,
    ModelResponse,
    VerifiedFrame,
)
from scenelab.contracts.common import sha256_hex

Scripted = (
    dict[str, Any] | Exception | Callable[[dict[str, Any], InvocationContext], dict[str, Any]]
)


@dataclass(frozen=True)
class RecordedCall:
    kind: str  # "text" | "vision" | "quote"
    role: AgentRole
    payload: dict[str, Any]
    context: InvocationContext
    frame_ids: tuple[str, ...] = ()


class FakeModelPort:
    """Returns queued outputs per role.  An unscripted role is a test bug, so it raises."""

    PRICE_TABLE_SHA256 = sha256_hex("fake-price-table-v1")

    def __init__(
        self,
        *,
        model_id: str = "mock-model-v1",
        cost_usd: float = 0.01,
        input_tokens: int = 1000,
        output_tokens: int = 200,
    ) -> None:
        self.model_id = model_id
        self.cost_usd = cost_usd
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self._script: dict[AgentRole, deque[Scripted]] = defaultdict(deque)
        self._sticky: dict[AgentRole, Scripted] = {}
        self.calls: list[RecordedCall] = []

    # --- scripting -----------------------------------------------------------------------
    def script(self, role: AgentRole, *outputs: Scripted) -> FakeModelPort:
        self._script[AgentRole(role)].extend(outputs)
        return self

    def always(self, role: AgentRole, output: Scripted) -> FakeModelPort:
        self._sticky[AgentRole(role)] = output
        return self

    def calls_for(self, role: AgentRole) -> list[RecordedCall]:
        return [c for c in self.calls if c.role == AgentRole(role) and c.kind != "quote"]

    # --- ModelPort ------------------------------------------------------------------------
    def _next(
        self, role: AgentRole, payload: dict[str, Any], context: InvocationContext
    ) -> ModelResponse:
        queue = self._script[role]
        item = queue.popleft() if queue else self._sticky.get(role)
        if item is None:
            raise AssertionError(f"FakeModelPort has no scripted output for role {role.value!r}")
        if isinstance(item, Exception):
            raise item
        output = item(payload, context) if callable(item) else item
        return ModelResponse(
            output=dict(output),
            model_id=self.model_id,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            actual_cost_usd=self.cost_usd,
            provider_request_id=f"fake-{len(self.calls):05d}",
            latency_ms=1.0,
        )

    def generate_text(
        self, role: AgentRole, payload: dict[str, Any], context: InvocationContext
    ) -> ModelResponse:
        role = AgentRole(role)
        self.calls.append(RecordedCall("text", role, payload, context))
        return self._next(role, payload, context)

    def generate_vision(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        frames: list[VerifiedFrame],
        context: InvocationContext,
    ) -> ModelResponse:
        role = AgentRole(role)
        self.calls.append(
            RecordedCall("vision", role, payload, context, tuple(f.frame_id for f in frames))
        )
        return self._next(role, payload, context)

    def quote_call(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        context: InvocationContext,
        frames: list[VerifiedFrame] | None = None,
    ) -> ModelQuote:
        role = AgentRole(role)
        self.calls.append(
            RecordedCall("quote", role, payload, context, tuple(f.frame_id for f in frames or ()))
        )
        return ModelQuote(
            model_id=self.model_id,
            input_tokens_upper_bound=self.input_tokens * 2,
            max_output_tokens=context.max_output_tokens,
            repair_attempts=1,
            cost_upper_bound_usd=self.cost_usd * 2,
            price_table_sha256=self.PRICE_TABLE_SHA256,
            expires_at=context.deadline_at + timedelta(seconds=0),
        )
