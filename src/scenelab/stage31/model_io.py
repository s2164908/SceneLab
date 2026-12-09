"""Append-only model-call cache for a resumable Stage 3.1 evaluation.

The provider may fail after one or two compile samples.  A resume must not sample a completed model
call again.  This wrapper appends each completed reply and its cost before handing it to the role,
then replays completed calls by sequence on a resumed process.  Every cached entry also pins the
canonical request hash, so a changed prompt, goal or effort cannot silently receive an old reply.

The file is raw model I/O evidence.  Run records keep only hashes and costs; the memory ledger never
ingests this file.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.runs_v2.ma_roles import RoleCall
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.core import Stage31Attention, Stage31InfraFailure


class ModelCacheMismatch(Stage31Attention):
    """A resumed call does not match the cached request at the same sequence."""


def request_sha256(call: RoleCall) -> str:
    return hash_json(
        {
            "role": call.role,
            "prompt_sha256": call.prompt_sha256,
            "system": call.system,
            "blocks": call.blocks,
            "effort": call.effort,
            "max_output_tokens": call.max_output_tokens,
        }
    )


def _cost_json(cost: Cost) -> dict[str, Any]:
    return {
        "calls": cost.calls,
        "usd": str(cost.usd),
        "turns": cost.turns,
        "input_tokens": cost.input_tokens,
        "output_tokens": cost.output_tokens,
    }


def _cost_from_json(value: Mapping[str, Any]) -> Cost:
    return Cost(
        calls=int(value.get("calls") or 0),
        usd=Decimal(str(value.get("usd") or "0")),
        turns=int(value.get("turns") or 0),
        input_tokens=int(value.get("input_tokens") or 0),
        output_tokens=int(value.get("output_tokens") or 0),
    )


class ProviderOutcomeCall:
    """Separate a provider outage from a model refusal.

    ``ProviderModelCall`` returns ``("", cost)`` both for a model refusal and for a transport
    failure or a definite rejection.  A Stage 3.1 role treats an empty reply as ``MODEL_REFUSAL``,
    a final functional failure, so an outage must never reach it as one.  An indeterminate or
    rejected call raises the retried infrastructure reason ``provider_outage`` instead, and the
    resume cache never sees it.  A genuine refusal keeps its empty reply.
    """

    def __init__(self, provider: Any) -> None:
        self.provider = provider

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        seen = len(self.provider.records)
        text, cost = self.provider(call)
        record = self.provider.records[-1] if len(self.provider.records) > seen else None
        if record is not None and record.outcome in {"indeterminate", "rejected"}:
            error = getattr(record, "error", None)
            raise Stage31InfraFailure(
                "provider_outage", f"{record.outcome}: {error or 'no detail'}"
            )
        return text, cost


class CachedModelCall:
    """A ``ModelCall`` over one provider with an append-only completed-call cache."""

    def __init__(
        self,
        provider: Callable[[RoleCall], tuple[str, Cost]],
        path: Path,
        *,
        publish: Callable[[], None] | None = None,
    ) -> None:
        self.provider = provider
        self.path = path
        self.publish = publish
        self.entries = self._load()
        self.cursor = 0

    def _load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        entries: list[dict[str, Any]] = []
        for number, raw in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not raw.strip():
                continue
            try:
                entry = loads_strict(raw)
            except ValueError as exc:
                raise ModelCacheMismatch(
                    f"{self.path}:{number}: malformed model cache entry: {exc}"
                ) from exc
            if not isinstance(entry, dict) or entry.get("seq") != len(entries):
                raise ModelCacheMismatch(
                    f"{self.path}:{number}: model cache sequence is not contiguous"
                )
            entries.append(entry)
        return entries

    @property
    def completed(self) -> int:
        return len(self.entries)

    def _append(self, entry: Mapping[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.entries.append(dict(entry))
        self.cursor += 1
        if self.publish is not None:
            self.publish()

    def require_checkpoint_calls(self, count: int) -> None:
        """Refuse to resume if a checkpoint names calls absent from the cache."""
        if self.completed < count:
            raise ModelCacheMismatch(
                f"checkpoint names {count} completed model calls but {self.path} has "
                f"{self.completed}"
            )

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        seq = self.cursor
        digest = request_sha256(call)
        if seq < len(self.entries):
            cached = self.entries[seq]
            if cached.get("request_sha256") != digest:
                raise ModelCacheMismatch(
                    f"{self.path}: call {seq} has a different request on resume"
                )
            self.cursor += 1
            return str(cached["raw"]), _cost_from_json(cached["cost"])
        raw, cost = self.provider(call)
        self._append(
            {
                "seq": seq,
                "role": call.role,
                "request_sha256": digest,
                "prompt_sha256": call.prompt_sha256,
                "raw": raw,
                "cost": _cost_json(cost),
            }
        )
        return raw, cost


__all__ = ["CachedModelCall", "ModelCacheMismatch", "ProviderOutcomeCall", "request_sha256"]
