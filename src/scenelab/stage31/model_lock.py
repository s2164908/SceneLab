"""Stage 3.1 model configurations and the hard per-evaluation budget guard.

The two configurations are deliberately distinct from v2's soft caps.  Every call is reserved at
its worst case before it is sent, and a run's cumulative reservations can never exceed the
configuration's per-run cap.  The monthly guard remains a separate outer safety net.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    ShortId,
    StrictBool,
    StrictInt,
    loads_strict,
)
from scenelab.models.stage3_lock import (
    PriceSource,
    Stage3Model,
    worst_case_usd,
)
from scenelab.paths import repo_root
from scenelab.runs_v2.provider import prompt_token_bound, to_request
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.core import Stage31BudgetExhausted

MODEL_LOCK_PATH: Final = Path("config") / "models.stage31.lock.json"
MODEL_LOCK_SCHEMA: Final = "models-stage31/v1"
Effort = Literal["low", "medium", "high", "xhigh", "max"]
MICRO = Decimal("0.000001")


class Stage31Role(ContractModel):
    effort: Effort
    max_output_tokens: Annotated[StrictInt, Field(gt=0)]


class Stage31Configuration(ContractModel):
    configuration_id: ShortId
    model_id: ShortId
    model: Stage3Model
    roles: dict[Literal["compiler", "planner", "evolution"], Stage31Role]
    per_run_usd_cap: Annotated[FiniteFloat, Field(gt=0)]
    operator_verified: StrictBool
    reference_only: StrictBool = False

    @model_validator(mode="after")
    def _model_matches(self) -> Stage31Configuration:
        if self.model.model_id != self.model_id:
            raise ValueError("configuration model_id and embedded model differ")
        for role, spec in self.roles.items():
            if spec.max_output_tokens > self.model.max_output_tokens:
                raise ValueError(f"{role}: output cap exceeds the model limit")
        return self


class Stage31ModelLock(ContractModel):
    schema_version: Literal["models-stage31/v1"] = MODEL_LOCK_SCHEMA
    table_id: ShortId
    price_sources: dict[Literal["anthropic"], PriceSource]
    configurations: list[Stage31Configuration]
    prompt_hashes: dict[
        Literal["compiler", "planner", "evolution"],
        Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")],
    ]
    fallback_allowed: bool = False
    # How a role's reply is read (lane A, 28 Oct): whether the Messages API's structured-output mode is
    # used, and the parser rule that stands in for it.
    reply_format: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _unique(self) -> Stage31ModelLock:
        ids = [configuration.configuration_id for configuration in self.configurations]
        if len(ids) != len(set(ids)):
            raise ValueError("configuration ids must be unique")
        if self.fallback_allowed:
            raise ValueError("Stage 3.1 forbids model fallback")
        return self

    def configuration(self, configuration_id: str) -> Stage31Configuration:
        for configuration in self.configurations:
            if configuration.configuration_id == configuration_id:
                return configuration
        raise KeyError(configuration_id)

    def require_operator_verified(self, configuration_id: str) -> Stage31Configuration:
        configuration = self.configuration(configuration_id)
        if not configuration.operator_verified:
            raise ValueError(
                f"{configuration_id}: model prices are not operator-verified; a live path is blocked"
            )
        return configuration


def load_model_lock(path: Path | None = None) -> Stage31ModelLock:
    resolved = path or repo_root() / MODEL_LOCK_PATH
    return Stage31ModelLock.model_validate(loads_strict(resolved.read_bytes()))


class HardCapModelCall:
    """A ModelCall wrapper that reserves each request's worst case against a per-run cap."""

    def __init__(
        self,
        call: Any,
        configuration: Stage31Configuration,
        *,
        monthly_guard: Any | None = None,
        timeout_s: float = 300.0,
        state_path: Path | None = None,
        cap_usd: float | None = None,
    ) -> None:
        self.call = call
        self.configuration = configuration
        self.monthly_guard = monthly_guard
        self.timeout_s = timeout_s
        self.state_path = state_path
        self.cap_usd = (
            Decimal(str(configuration.per_run_usd_cap))
            if cap_usd is None
            else Decimal(str(cap_usd))
        )
        if self.cap_usd <= 0 or self.cap_usd > Decimal(str(configuration.per_run_usd_cap)):
            raise ValueError(
                f"per-evaluation cap ${self.cap_usd} must be positive and no higher than "
                f"${configuration.per_run_usd_cap}"
            )
        self.reserved_usd = Decimal("0")
        self.spent_usd = Decimal("0")
        self.calls = 0
        self.records: list[dict[str, Any]] = []
        self._load_state()

    def _load_state(self) -> None:
        if self.state_path is None or not self.state_path.exists():
            return
        state = loads_strict(self.state_path.read_bytes())
        if not isinstance(state, dict):
            raise ValueError(f"{self.state_path}: cap state is not an object")
        self.reserved_usd = Decimal(str(state.get("reserved_usd") or "0"))
        self.spent_usd = Decimal(str(state.get("spent_usd") or "0"))
        self.calls = int(state.get("calls") or 0)

    def _persist_state(self) -> None:
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        data = (
            json.dumps(
                {
                    "reserved_usd": str(self.reserved_usd),
                    "spent_usd": str(self.spent_usd),
                    "calls": self.calls,
                    "cap_usd": str(self.cap_usd),
                },
                sort_keys=True,
            )
            + "\n"
        ).encode()
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{self.state_path.name}.", dir=self.state_path.parent
        )
        temp = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.state_path)
        finally:
            temp.unlink(missing_ok=True)

    def _worst(self, role_call: Any) -> Decimal:
        if role_call.role not in self.configuration.roles:
            raise ValueError(f"role {role_call.role!r} is not in this configuration")
        allowed = self.configuration.roles[role_call.role].max_output_tokens
        if role_call.max_output_tokens > allowed:
            raise ValueError(
                f"{role_call.role}: {role_call.max_output_tokens} output tokens exceed cap {allowed}"
            )
        request = to_request(role_call, self.configuration.model_id, timeout_s=self.timeout_s)
        return worst_case_usd(
            self.configuration.model,
            prompt_tokens=prompt_token_bound(request),
            max_output_tokens=role_call.max_output_tokens,
        )

    def __call__(self, role_call: Any) -> tuple[str, Cost]:
        worst = self._worst(role_call)
        if self.reserved_usd + worst > self.cap_usd:
            raise Stage31BudgetExhausted(
                "BUDGET_EXHAUSTED: worst-case reservation "
                f"${self.reserved_usd + worst:.6f} would exceed ${self.cap_usd:.6f}"
            )
        self.reserved_usd += worst
        self._persist_state()
        held_month: Any | None = None
        if self.monthly_guard is not None:
            try:
                held_month = self.monthly_guard.reserve(
                    worst, source=f"stage31:{self.configuration.configuration_id}:{role_call.role}"
                )
            except Exception as exc:
                self.reserved_usd -= worst
                self._persist_state()
                raise Stage31BudgetExhausted(str(exc)) from exc
        spent = worst
        self.calls += 1
        try:
            text, cost = self.call(role_call)
            spent = cost.usd
            self.spent_usd += cost.usd
            self._persist_state()
            self.records.append(
                {
                    "seq": self.calls - 1,
                    "role": role_call.role,
                    "prompt_sha256": role_call.prompt_sha256,
                    "model_id": self.configuration.model_id,
                    "outcome": "ok" if text else "empty",
                    "input_tokens": cost.input_tokens,
                    "output_tokens": cost.output_tokens,
                    "usd": str(cost.usd),
                }
            )
            return text, cost
        except Exception as exc:
            self.spent_usd += worst
            self._persist_state()
            self.records.append(
                {
                    "seq": self.calls - 1,
                    "role": role_call.role,
                    "prompt_sha256": role_call.prompt_sha256,
                    "model_id": self.configuration.model_id,
                    "outcome": "error",
                    "error_type": type(exc).__name__,
                    "usd": str(worst),
                }
            )
            raise
        finally:
            if self.monthly_guard is not None and held_month is not None:
                self.monthly_guard.settle(held_month, spent)


def model_lock_payload(
    *,
    prompt_hashes: Mapping[str, str],
    retrieved_at: str = "2026-10-28",
    opus_verified: bool = True,
) -> dict[str, Any]:
    """The initial Stage 3.1 lock payload, generated from the operator-approved price rows.

    The Haiku row follows the operator-verified rates in ``models.stage3.lock.json``.  The Opus row
    was verified by the operator on 2026-10-28 (see ``provenance``); ``opus_verified=False`` writes
    the unverified form, which live reference paths refuse.
    """
    haiku_rates = {
        "max_prompt_tokens": 100000,
        "input": 0.1,
        "cache_write_5m": 0.125,
        "cache_write_1h": 0.2,
        "cache_read": 0.01,
        "output": 0.5,
    }
    haiku_over = {
        "max_prompt_tokens": None,
        "input": 0.5,
        "cache_write_5m": 0.625,
        "cache_write_1h": 1.0,
        "cache_read": 0.05,
        "output": 2.5,
    }
    opus_rates = {
        "max_prompt_tokens": None,
        "input": 4.0,
        "cache_write_5m": 5.0,
        "cache_write_1h": 8.0,
        "cache_read": 0.2,
        "output": 20.0,
    }
    # DEC-99 (RC1 step 2): the next multiple of 1024 at or above 1.25 x the largest reply observed
    # from Haiku 5.5 in the Stage 3.1 pipeline (compiler 4128 of 5079 calls, planner 26203 of 491
    # uncensored calls, artifacts/stage31-rc1); Opus keeps the
    # larger of its starting cap and the Haiku figure (27 compiler and 10 planner Opus calls are too few
    # to cut it).  Evolution is CENSORED: five replies were cut off at the old 16384 cap, so the maximum
    # is unknown and the starting cap (32768) stands until calls made under the raised cap exist.
    haiku_roles = {
        "compiler": {"effort": "high", "max_output_tokens": 6144},
        "planner": {"effort": "high", "max_output_tokens": 32768},
        "evolution": {"effort": "high", "max_output_tokens": 32768},
    }
    opus_roles = {
        "compiler": {"effort": "high", "max_output_tokens": 16384},
        "planner": {"effort": "high", "max_output_tokens": 32768},
        "evolution": {"effort": "high", "max_output_tokens": 32768},
    }
    return {
        "schema_version": MODEL_LOCK_SCHEMA,
        "table_id": "models_stage31_v1",
        "price_sources": {
            "anthropic": {
                "url": "https://platform.claude.com/docs/en/about-claude/pricing",
                "retrieved_at": retrieved_at,
                "provenance": (
                    "Haiku rates are the operator-verified Stage 3 rows (DEC-36/DEC-43). "
                    "Opus 5.5 (USD per MTok: input 4, 5-minute cache write 5, 1-hour cache write 8, cache read 0.20, "
                    "output 20, no tiers) was drafted by lane A (an AI agent) from this page on 2026-10-28 and "
                    "verified by the operator on 2026-10-28 at about 10:00 AEDT, as relayed by the manager: "
                    "'Verified, matches'."
                ),
                "verified_by_operator": opus_verified,
            }
        },
        "configurations": [
            {
                "configuration_id": "opus-reference-v1",
                "model_id": "claude-opus-5-5",
                "model": {
                    "model_id": "claude-opus-5-5",
                    "provider": "anthropic",
                    "approved": True,
                    "price_source": "anthropic",
                    "tiers": [opus_rates],
                    "context_tokens": 1000000,
                    "max_output_tokens": 128000,
                    "vision": True,
                    "image_tokens": {
                        "rule": "patch_grid",
                        "patch_px": 28,
                        "max_long_edge_px": 2576,
                        "max_visual_tokens": 4784,
                    },
                    "sampling_params_settable": False,
                    "default_effort": "high",
                },
                "roles": opus_roles,
                "per_run_usd_cap": 5.0,
                "operator_verified": opus_verified,
                "reference_only": True,
            },
            {
                "configuration_id": "haiku-benchmark-v1",
                "model_id": "claude-haiku-5-5",
                "model": {
                    "model_id": "claude-haiku-5-5",
                    "provider": "anthropic",
                    "approved": True,
                    "price_source": "anthropic",
                    "tiers": [haiku_rates, haiku_over],
                    "context_tokens": 1000000,
                    "max_output_tokens": 128000,
                    "vision": True,
                    "image_tokens": {
                        "rule": "patch_grid",
                        "patch_px": 28,
                        "max_long_edge_px": 2576,
                        "max_visual_tokens": 4784,
                    },
                    "sampling_params_settable": False,
                    "default_effort": "medium",
                },
                "roles": haiku_roles,
                "per_run_usd_cap": 2.0,
                "operator_verified": True,
                "reference_only": False,
            },
        ],
        "prompt_hashes": dict(prompt_hashes),
        "fallback_allowed": False,
        "reply_format": {
            "structured_outputs": {
                "api_parameter": "output_config.format (json_schema)",
                "accepted_for_models": ["claude-haiku-5-5", "claude-opus-5-5"],
                "used": False,
                "probed_on": "2026-10-28",
                "probe": "artifacts/stage31-structured-probe-r1/probe.jsonl",
                "reason": (
                    "Both models accept the parameter, but the API refused every role schema as a compiled "
                    "grammar that is too large: the GoalSpecV3 reply schema (12 KB after the SDK's "
                    "transform_schema) and the SceneSpecV3 schema (50 KB) both returned 400; only a reduced "
                    "goal schema without safety_policy and hazards (5.7 KB) was accepted. Using it would mean "
                    "a second, hand-reduced schema per role validated again by the contracts, so the parser "
                    "rule below is used instead. Revisit if the grammar limit rises."
                ),
            },
            "reply_parser": {
                "rule": "first_complete_top_level_json_object",
                "module": "scenelab.models.reply_parse",
                "accepts": "whitespace, a closing code fence or prose after the first complete object",
                "refuses": "a second JSON object or a code fence holding JSON after the first object (repair turn)",
                "heals": (
                    "DEC-98: a root object that closed one '}' early (a surplus brace in the closing run, then "
                    "',\"key\":' and the rest of the same object) is accepted when removing exactly that one "
                    "brace leaves ONE object that is the whole reply; the object still goes through the schema "
                    "validator and the grammar. Anything else stays PrematureClose / AmbiguousReply (repair turn)."
                ),
                "recorded_in_call_record": [
                    "trailing_text_chars",
                    "trailing_text_sha256",
                    "reply_healed_at",
                    "reply_healed_braces",
                ],
            },
        },
    }


def write_model_lock(path: Path | None = None) -> Stage31ModelLock:
    from scenelab.stage31.prompts import prompt_hashes

    lock = Stage31ModelLock.model_validate(model_lock_payload(prompt_hashes=prompt_hashes()))
    target = path or repo_root() / MODEL_LOCK_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(lock.to_jsonable(), indent=2, sort_keys=True) + "\n")
    return lock


def check_model_lock(path: Path | None = None) -> list[str]:
    from scenelab.stage31.prompts import prompt_hashes

    expected = Stage31ModelLock.model_validate(
        model_lock_payload(prompt_hashes=prompt_hashes())
    ).to_jsonable()
    target = path or repo_root() / MODEL_LOCK_PATH
    try:
        actual = loads_strict(target.read_bytes())
    except (OSError, ValueError) as exc:
        return [f"cannot read {target}: {exc}"]
    return [] if actual == expected else ["models.stage31.lock.json is stale"]


__all__ = [
    "MODEL_LOCK_PATH",
    "HardCapModelCall",
    "Stage31Configuration",
    "Stage31ModelLock",
    "check_model_lock",
    "load_model_lock",
    "model_lock_payload",
    "write_model_lock",
]
