"""The stage 3 model lock (``config/models.stage3.lock.json``): models and rates added in stage 3.

``config/models.lock.json`` is pinned, byte for byte, by the held-out pilot's lock and the release
manifest, so stage 3 never edits it (lanes runbook rule 2; DEC-32).  Stage 3's additions live here
instead: the stage 3 roles (the offline judge, failure-mode annotation, the single-agent cells and
their input cap, OD-17) and the caps of KD7.

DEC-36 had chosen Claude Haiku 5.5 as a second model family and DEC-38 withdrew it; DEC-43
(2026-10-21: the operator replaced the DeepSeek key with an Anthropic key) approves it again and
makes it every stage 3 role's model.  ``deepseek-flash`` stays in the lock, not approved, as the
record of the rates the held-out pilot and the DEC-9 re-run ran at; a role may only name an
approved model.  Rates can be tiered by prompt length: a request whose prompt (input, cache reads
and cache writes together) is over a tier's threshold pays the next tier's rates for every token.
Every live call still carries a budget and passes the monthly spend guard
(``scenelab.models.monthly_budget``); ``verified_by_operator`` is false for a price source until
the operator confirms the rates.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_UP, Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    ShortId,
    StrictBool,
    StrictInt,
    loads_strict,
    sha256_hex,
)
from scenelab.paths import config_dir

Effort = Literal["low", "medium", "high", "xhigh", "max"]
MICRO = Decimal("0.000001")
Rate = Annotated[FiniteFloat, Field(ge=0)]


def stage3_lock_path() -> Path:
    return config_dir() / "models.stage3.lock.json"


class PriceSource(ContractModel):
    url: Annotated[str, StringConstraints(min_length=8, max_length=300)]
    retrieved_at: date
    provenance: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    verified_by_operator: StrictBool


class PriceTier(ContractModel):
    """Rates in US$ per million tokens for prompts up to ``max_prompt_tokens`` (null: no limit)."""

    max_prompt_tokens: Annotated[StrictInt, Field(gt=0)] | None
    input: Rate
    cache_write_5m: Rate
    cache_write_1h: Rate
    cache_read: Rate
    output: Rate


class ImageTokens(ContractModel):
    """Visual tokens: ``ceil(w / patch) * ceil(h / patch)``, after downscaling to the model's
    limits (Anthropic's high-resolution tier for Claude 4.7 and later models)."""

    rule: Literal["patch_grid"]
    patch_px: StrictInt
    max_long_edge_px: StrictInt
    max_visual_tokens: StrictInt


class Stage3Model(ContractModel):
    model_id: ShortId
    provider: Literal["anthropic", "deepseek"]
    approved: StrictBool
    price_source: Literal["anthropic", "deepseek"]
    tiers: Annotated[list[PriceTier], Field(min_length=1, max_length=4)]
    context_tokens: StrictInt
    max_output_tokens: StrictInt
    vision: StrictBool
    image_tokens: ImageTokens | None = None
    sampling_params_settable: StrictBool
    default_effort: Effort | None

    @model_validator(mode="after")
    def _tiers_ordered(self) -> Stage3Model:
        limits = [t.max_prompt_tokens for t in self.tiers]
        if limits[-1] is not None or any(x is None for x in limits[:-1]):
            raise ValueError("only the last tier is unbounded")
        bounded = [x for x in limits if x is not None]
        if bounded != sorted(bounded) or len(set(bounded)) != len(bounded):
            raise ValueError("tier thresholds must increase")
        return self


class Stage3Role(ContractModel):
    purpose: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    model_id: ShortId
    effort: Effort | None
    max_input_tokens: Annotated[StrictInt, Field(gt=0)]
    max_output_tokens: Annotated[StrictInt, Field(gt=0)]


class ContextPolicy(ContractModel):
    """The single-agent cells' deterministic context policy (03 §6.2; OD-17)."""

    mask_above_tokens: Annotated[StrictInt, Field(gt=0)]
    mask_above_bytes: Annotated[StrictInt, Field(gt=0)]
    hard_input_tokens: Annotated[StrictInt, Field(gt=0)]
    rule: Annotated[str, StringConstraints(min_length=1, max_length=600)]


class Stage3Caps(ContractModel):
    """KD7's caps and the worker-seconds scaling rule (06 §3; DEC-32)."""

    in_loop_executions: StrictInt
    replay_executions: StrictInt
    job_overhead_s: StrictInt
    planning_job_timeout_s: StrictInt
    worker_seconds_rule: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    min_in_loop_wall_s: StrictInt
    usd: StrictInt
    turns: StrictInt


class Stage3Lock(ContractModel):
    schema_version: Literal["2.0"] = "2.0"
    table_id: ShortId
    decisions: Annotated[list[ShortId], Field(max_length=16)]
    price_sources: dict[Literal["anthropic", "deepseek"], PriceSource]
    models: Annotated[list[Stage3Model], Field(min_length=1)]
    roles: dict[ShortId, Stage3Role]
    context_policy: ContextPolicy | None = None
    caps: Stage3Caps | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Stage3Lock:
        ids = [m.model_id for m in self.models]
        if len(set(ids)) != len(ids):
            raise ValueError("model ids must be unique")
        for m in self.models:
            if m.price_source not in self.price_sources:
                raise ValueError(f"{m.model_id}: no price source {m.price_source!r}")
        for name, role in self.roles.items():
            if role.model_id not in ids:
                raise ValueError(f"role {name!r} names an unknown model")
            model = self.model(role.model_id)
            if not model.approved:
                raise ValueError(f"role {name!r} names an unapproved model")
            if role.max_output_tokens > model.max_output_tokens:
                raise ValueError(f"role {name!r} exceeds its model's output limit")
        return self

    def model(self, model_id: str) -> Stage3Model:
        return next(m for m in self.models if m.model_id == model_id)

    def sha256(self) -> str:
        return sha256_hex(self.canonical_json())


def load_stage3_lock(path: Path | None = None) -> Stage3Lock:
    return Stage3Lock.model_validate(loads_strict((path or stage3_lock_path()).read_bytes()))


def _usd(value: Decimal) -> Decimal:
    return value.quantize(MICRO, rounding=ROUND_UP)


def tier_for(model: Stage3Model, prompt_tokens: int) -> PriceTier:
    for tier in model.tiers:
        if tier.max_prompt_tokens is None or prompt_tokens <= tier.max_prompt_tokens:
            return tier
    raise AssertionError("the last tier is unbounded")


def call_cost_usd(
    model: Stage3Model,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_5m_tokens: int = 0,
    cache_write_1h_tokens: int = 0,
) -> Decimal:
    """The cost of one processed call from its usage, rounded up to a micro-dollar.  The tier is
    chosen by the whole prompt: input, cache reads and cache writes."""
    prompt = input_tokens + cache_read_tokens + cache_write_5m_tokens + cache_write_1h_tokens
    t = tier_for(model, prompt)
    total = (
        Decimal(input_tokens) * Decimal(str(t.input))
        + Decimal(cache_read_tokens) * Decimal(str(t.cache_read))
        + Decimal(cache_write_5m_tokens) * Decimal(str(t.cache_write_5m))
        + Decimal(cache_write_1h_tokens) * Decimal(str(t.cache_write_1h))
        + Decimal(output_tokens) * Decimal(str(t.output))
    ) / Decimal(1_000_000)
    return _usd(total)


def worst_case_usd(model: Stage3Model, *, prompt_tokens: int, max_output_tokens: int) -> Decimal:
    """A reservation bound: the whole prompt at its tier's dearer rate of an uncached input and a
    5-minute cache write (the single-agent turns cache their prefix, DEC-43), plus the output cap."""
    t = tier_for(model, prompt_tokens)
    prompt_rate = max(Decimal(str(t.input)), Decimal(str(t.cache_write_5m)))
    total = (
        Decimal(prompt_tokens) * prompt_rate + Decimal(max_output_tokens) * Decimal(str(t.output))
    ) / Decimal(1_000_000)
    return _usd(total)


def image_tokens(model: Stage3Model, width: int, height: int) -> int:
    """Visual tokens of one image after the model's downscaling (an upper bound when the provider
    pads after resizing)."""
    rule = model.image_tokens
    if rule is None:
        raise ValueError(f"{model.model_id} has no image rule")
    if width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive")
    p = rule.patch_px
    scale = min(1.0, rule.max_long_edge_px / max(width, height))
    w, h = width * scale, height * scale
    tokens = math.ceil(w / p) * math.ceil(h / p)
    while tokens > rule.max_visual_tokens:
        scale *= 0.99
        w, h = width * scale, height * scale
        tokens = math.ceil(w / p) * math.ceil(h / p)
    return tokens
