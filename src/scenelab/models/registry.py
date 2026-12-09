"""Locked model/price registry (plan T01 + T06/T08).

A models lock holds the approved exact model IDs, the official price-source URL and retrieval date,
input/output unit rates and the billing rules used to bound a call *before* it is reserved.  The
table hash is recorded with every quote, reservation and critique so a result can be traced to the
exact rates in force.  ``verified_by_operator`` stays false until an operator confirms the rates.

Two locks ship.  ``config/models.v2.lock.json`` is the live one (DEC-43, 2026-10-21: every role on
Claude Haiku 5.5 through Anthropic's API) and is what :func:`load_models_lock` reads by default.
``config/models.lock.json`` (the operator's 2026-10-05 DeepSeek V4 Flash table) is pinned byte for
byte by the held-out pilot's lock (DEC-32), so it stays as the record and no new run uses it.

A model may carry a long-context tier: a request whose prompt (input, cache reads and cache writes
together) is over ``long_context.above_prompt_tokens`` pays the tier's rates for every token, as
Anthropic bills Claude Haiku 5.5.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_UP, Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    SchemaVersion,
    ShortId,
    StrictBool,
    StrictInt,
    canonical_json_bytes,
    loads_strict,
    sha256_hex,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.paths import config_dir

Effort = Literal["low", "medium", "high", "xhigh", "max"]
MICRO = Decimal("0.000001")


def usd(value: float | Decimal | str) -> Decimal:
    """Exact USD arithmetic: round *up* to a micro-dollar (reservations never under-count)."""
    return Decimal(str(value)).quantize(MICRO, rounding=ROUND_UP)


class PriceSource(ContractModel):
    url: Annotated[str, StringConstraints(min_length=8, max_length=300)]
    retrieved_at: date
    provenance: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    verified_by_operator: StrictBool = False


class LongContextRates(ContractModel):
    """Rates for every token of a request whose prompt is over ``above_prompt_tokens``."""

    above_prompt_tokens: Annotated[StrictInt, Field(gt=0)]
    input_usd_per_mtok: Annotated[FiniteFloat, Field(ge=0)]
    output_usd_per_mtok: Annotated[FiniteFloat, Field(ge=0)]
    cache_read_usd_per_mtok: Annotated[FiniteFloat, Field(ge=0)] | None = None


class ModelEntry(ContractModel):
    model_id: ShortId
    provider: Literal["anthropic", "deepseek", "mock"]
    approved: StrictBool
    input_usd_per_mtok: Annotated[FiniteFloat, Field(ge=0)]
    output_usd_per_mtok: Annotated[FiniteFloat, Field(ge=0)]
    cache_read_usd_per_mtok: Annotated[FiniteFloat, Field(ge=0)] | None = None
    long_context: LongContextRates | None = None
    context_tokens: StrictInt
    max_output_tokens: StrictInt
    vision: StrictBool
    sampling_params_settable: StrictBool
    default_effort: Effort | None = None


class ImageBilling(ContractModel):
    rule: Literal["pixels_div_750"]
    pixels_per_token: Annotated[FiniteFloat, Field(gt=0)]
    safety_factor: Annotated[FiniteFloat, Field(ge=1)]
    max_long_edge_px: StrictInt
    max_pixels: StrictInt
    max_images_per_call: StrictInt


class RoleConfig(ContractModel):
    model_id: ShortId
    effort: Effort | None = None
    temperature: Annotated[FiniteFloat, Field(ge=0, le=2)] | None = None
    max_input_tokens: Annotated[StrictInt, Field(gt=0)]
    # Optional lock-side output cap; when present it is the role's effective cap and the gateway
    # takes min(lock cap, model cap). A change is a new table hash (plan DEC-3).
    max_output_tokens: Annotated[StrictInt, Field(ge=1, le=16384)] | None = None


class ModelsLock(ContractModel):
    schema_version: SchemaVersion = "1.0"
    table_id: ShortId
    price_source: PriceSource
    models: Annotated[list[ModelEntry], Field(min_length=1, max_length=32)]
    roles: dict[str, RoleConfig]
    image_billing: ImageBilling
    text_bytes_per_token_floor: Annotated[FiniteFloat, Field(gt=0)]
    tokenizer_safety_factor: Annotated[FiniteFloat, Field(ge=1)]
    repair_instruction_tokens: Annotated[StrictInt, Field(ge=0)]
    server_side_fallback: StrictBool = False
    notes: list[str] = Field(default_factory=list, max_length=16)

    @field_validator("roles")
    @classmethod
    def _roles_known(cls, v: dict[str, RoleConfig]) -> dict[str, RoleConfig]:
        known = {r.value for r in AgentRole}
        unknown = set(v) - known
        if unknown:
            raise ValueError(f"unknown agent roles {sorted(unknown)}")
        missing = known - set(v)
        if missing:
            raise ValueError(f"missing role configuration for {sorted(missing)}")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> ModelsLock:
        by_id = {m.model_id: m for m in self.models}
        if len(by_id) != len(self.models):
            raise ValueError("duplicate model_id")
        for role, cfg in self.roles.items():
            model = by_id.get(cfg.model_id)
            if model is None:
                raise ValueError(f"role {role} uses unknown model {cfg.model_id!r}")
            if not model.approved:
                raise ValueError(f"role {role} uses non-approved model {cfg.model_id!r}")
            if cfg.temperature is not None and not model.sampling_params_settable:
                raise ValueError(f"role {role}: {cfg.model_id} does not accept a temperature")
            if role in ("vision_critic", "ranker") and not model.vision:
                raise ValueError(f"role {role} needs a vision-capable model")
            if cfg.max_input_tokens > model.context_tokens:
                raise ValueError(f"role {role}: max_input_tokens exceeds the model context window")
        return self

    # --- lookups ---------------------------------------------------------------------------
    def model(self, model_id: str) -> ModelEntry:
        for m in self.models:
            if m.model_id == model_id:
                return m
        raise SceneLabError(
            f"model {model_id!r} is not in the locked registry",
            code=ErrorCode.POLICY_DENIED,
            field="model_id",
        )

    def approved_model(self, model_id: str) -> ModelEntry:
        entry = self.model(model_id)
        if not entry.approved:
            raise SceneLabError(
                f"model {model_id!r} is not approved",
                code=ErrorCode.POLICY_DENIED,
                field="model_id",
            )
        return entry

    def role(self, role: AgentRole | str) -> RoleConfig:
        return self.roles[AgentRole(role).value]

    @property
    def table_sha256(self) -> str:
        """Hash of everything that influences cost or model choice (not prose notes)."""
        body = self.model_dump(mode="json")
        body.pop("notes", None)
        for model in body["models"]:
            # A table without the tier hashes as it did before the field existed (the pilot's pin).
            if model.get("long_context") is None:
                model.pop("long_context", None)
        return sha256_hex(canonical_json_bytes(body))

    def assert_live_ready(self) -> None:
        """Refuse live provider calls while the price table is unverified."""
        if not self.price_source.verified_by_operator:
            raise SceneLabError(
                "the model price table is not verified by an operator; confirm the rates at "
                f"{self.price_source.url} and set price_source.verified_by_operator=true "
                "in the models lock before enabling live calls",
                code=ErrorCode.POLICY_DENIED,
                field="price_source.verified_by_operator",
            )

    # --- cost bounds -----------------------------------------------------------------------
    def image_tokens_upper_bound(self, width: int, height: int) -> int:
        ib = self.image_billing
        if width <= 0 or height <= 0:
            raise SceneLabError("image dimensions must be positive", code=ErrorCode.POLICY_DENIED)
        if max(width, height) > ib.max_long_edge_px or width * height > ib.max_pixels:
            raise SceneLabError(
                f"image {width}x{height} exceeds the locked billing rule "
                f"(long edge <= {ib.max_long_edge_px}px, <= {ib.max_pixels} pixels)",
                code=ErrorCode.POLICY_DENIED,
                field="frames",
            )
        return math.ceil(width * height / ib.pixels_per_token * ib.safety_factor)

    def text_tokens_upper_bound(self, text: str) -> int:
        nbytes = len(text.encode("utf-8"))
        return math.ceil(nbytes / self.text_bytes_per_token_floor * self.tokenizer_safety_factor)

    def cost_usd(self, model_id: str, input_tokens: int, output_tokens: int) -> Decimal:
        """``input_tokens`` is the whole prompt (cache reads and writes are folded in), so it also
        picks the long-context tier."""
        m = self.model(model_id)
        rate_in, rate_out = m.input_usd_per_mtok, m.output_usd_per_mtok
        if m.long_context is not None and input_tokens > m.long_context.above_prompt_tokens:
            rate_in = m.long_context.input_usd_per_mtok
            rate_out = m.long_context.output_usd_per_mtok
        return usd(
            Decimal(str(rate_in)) * input_tokens / Decimal(1_000_000)
            + Decimal(str(rate_out)) * output_tokens / Decimal(1_000_000)
        )


def models_lock_path() -> Path:
    """The live lock (DEC-43)."""
    return config_dir() / "models.v2.lock.json"


def pinned_models_lock_path() -> Path:
    """The held-out pilot's pinned lock (models_v1, DeepSeek): the record, never a new run's lock."""
    return config_dir() / "models.lock.json"


def load_models_lock(path: Path | None = None) -> ModelsLock:
    raw = loads_strict((path or models_lock_path()).read_text(encoding="utf-8"))
    return ModelsLock.model_validate(raw)
