"""What produced an agent output (plan T07): model path or explicitly recorded fallback.

A provenance record travels beside, never inside, the contract it describes, so the frozen v1
contracts stay untouched.  It is not a wire contract: it is not exported to ``schemas/v1``.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.agents import AgentRole, ModelResponse
from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex, StrictInt


class ModelCallProvenance(ContractModel):
    """The accounting facts of the single model call behind an output."""

    model_id: str
    input_tokens: Annotated[StrictInt, Field(ge=0)] | None = None
    output_tokens: Annotated[StrictInt, Field(ge=0)] | None = None
    actual_cost_usd: Annotated[FiniteFloat, Field(ge=0)] | None = None
    provider_request_id: str | None = None
    latency_ms: Annotated[FiniteFloat, Field(ge=0)] = 0.0

    @classmethod
    def from_response(cls, response: ModelResponse) -> ModelCallProvenance:
        return cls(
            model_id=response.model_id,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            actual_cost_usd=response.actual_cost_usd,
            provider_request_id=response.provider_request_id,
            latency_ms=response.latency_ms,
        )


class AgentProvenance(ContractModel):
    """Provenance of one agent output.

    ``fallback`` is true exactly when the output is the deterministic reference mapping instead of
    a model interpretation; it always carries the reason and the reference fixture, and a fallback
    never has a model call or a prompt template.  ``system_adjustments`` lists what the system added
    or replaced after the model answered; ``warnings`` lists limits a reader must not overlook, such
    as requirements the reference does not implement.
    """

    role: AgentRole
    idempotency_key: str
    output_sha256: Sha256Hex
    fallback: bool
    fallback_reason: Annotated[str, StringConstraints(min_length=1, max_length=1000)] | None = None
    reference_fixture: str | None = None
    prompt_template_sha256: Sha256Hex | None = None
    model: ModelCallProvenance | None = None
    system_adjustments: list[str] = Field(default_factory=list, max_length=64)
    warnings: list[str] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def _fallback_is_explicit(self) -> AgentProvenance:
        if self.fallback:
            if not self.fallback_reason or not self.reference_fixture:
                raise ValueError("a fallback must record its reason and its reference fixture")
            if self.model is not None or self.prompt_template_sha256 is not None:
                raise ValueError("a fallback is not a model interpretation: no model, no prompt")
        else:
            if self.fallback_reason is not None or self.reference_fixture is not None:
                raise ValueError("only a fallback carries a fallback reason or reference fixture")
            if self.model is None or self.prompt_template_sha256 is None:
                raise ValueError("a model output must record its model call and prompt template")
        return self
