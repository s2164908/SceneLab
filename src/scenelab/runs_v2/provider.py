"""The stage 3 roles' model call over a provider adapter (wiring for S3-B14, S3-B15 and S3-B22).

The MA roles and the Study 2 orchestrators take a ``ModelCall``: one role call in, the reply text
and its cost out.  This module supplies the real one.  A :class:`RoleCall` becomes one
``ProviderRequest`` for the locked model's adapter (``AnthropicAdapter`` for ``claude-haiku-5-5``
since DEC-43): its text blocks become the user text and its images keep the label of the text block
before them.  The
adapter never retries; this module retries only a definite capacity rejection (HTTP 429 or 529, at
most twice) and never an indeterminate request, which may have been processed.

Cost is priced from the request's usage at the stage 3 lock's rates (so time of day cannot change
it).  A request that may have been processed without usage is charged its worst case: the prompt
bounded by its UTF-8 bytes plus a fixed allowance per image, and the whole output cap.  A definite
rejection costs nothing but still counts as a call, so a failing provider cannot loop a run.  Every
call leaves a :class:`CallRecord` (served model string, request id, tokens, dollars, outcome), the
per-call log of 03 §6.  Credentials are the adapter's business; nothing here reads ``.env``.  With a
spend guard, each call first reserves its worst case against the month's API budget (DEC-43) and
settles it with the call's cost; a month that cannot take the worst case stops the run.

A rejection that is the operator's to fix, not the model's (HTTP 401, 402 or 403: a missing, wrong or
unfunded credential), is not an empty reply: it raises :class:`ProviderAborted` past the roles and
the harness, so a bad key stops the campaign instead of filling it with runs that look like model
failures (no candidates, a DVC of 0).
"""

from __future__ import annotations

import base64
import json
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Literal

from scenelab.contracts.common import sha256_hex
from scenelab.models.adapters import (
    AnthropicAdapter,
    DeepSeekAdapter,
    ProviderAdapter,
    ProviderImage,
    ProviderIndeterminate,
    ProviderRejected,
    ProviderRequest,
    ProviderResult,
)
from scenelab.models.monthly_budget import MonthlyBudgetExhausted, MonthlySpendGuard
from scenelab.models.redact import redact
from scenelab.models.reply_parse import healed_of, trailing_of
from scenelab.models.stage3_lock import Stage3Model, call_cost_usd, load_stage3_lock, worst_case_usd
from scenelab.runs_v2.ma_roles import RoleCall
from scenelab.runs_v2.scheduler import Cost

MAX_RETRIES: Final = 2
BACKOFF_S: Final = 2.0
# Claude Haiku 5.5 bills a 1280x720 frame at 1,196 visual tokens (28-pixel patches); the worst-case
# bound allows the per-image ceiling of the stage 3 lock's image rule, 4,784.
IMAGE_TOKEN_BOUND: Final = 4784
DEFAULT_TIMEOUT_S: Final = 300.0

Outcome = Literal["ok", "refused", "rejected", "indeterminate", "empty"]
AUTH_STATUSES: Final = frozenset({401, 402, 403})


class ProviderAborted(Exception):
    """The provider refused for a reason the operator must fix (credential, balance, permission), or
    the month's API budget cannot take the next call (DEC-43).

    Raised past the roles and the harness (nothing in ``runs_v2`` catches it): the run is not a
    model failure and is not recorded as one."""


@dataclass(frozen=True)
class CallRecord:
    seq: int
    role: str
    prompt_sha256: str
    model_id: str
    effort: str | None
    outcome: Outcome
    attempts: int
    input_tokens: int
    output_tokens: int
    usd: str
    usage_known: bool
    served_model: str | None = None
    request_id: str | None = None
    stop_reason: str | None = None
    latency_ms: float = 0.0
    error: str | None = None
    # SHA-256 of the canonical request (system, blocks or messages, tools, settings): with the prompt
    # hash it pins what was asked, for the reproducibility bundle (06 §14).
    request_sha256: str | None = None
    # Stage 3.1: the part of a reply after its first JSON object, set aside (size and SHA-256 of the
    # stripped text); None when the reply had no object or nothing was set aside.
    trailing_text_chars: int | None = None
    trailing_text_sha256: str | None = None
    # DEC-98: the reply's root object closed one "}" too early and the parser removed that one brace
    # (offset in the stripped reply, count removed); None when the reply needed no heal.
    reply_healed_at: int | None = None
    reply_healed_braces: int | None = None

    def as_json(self) -> dict[str, Any]:
        data = asdict(self)
        for key in (
            "trailing_text_chars",
            "trailing_text_sha256",
            "reply_healed_at",
            "reply_healed_braces",
        ):
            if (
                data[key] is None
            ):  # absent when nothing was set aside, so older call logs keep their bytes
                del data[key]
        return data


def request_sha256(request: Mapping[str, Any]) -> str:
    """The SHA-256 of a request as canonical JSON (sorted keys; bytes and other values as text)."""
    return sha256_hex(json.dumps(request, sort_keys=True, default=str).encode())


def to_request(
    call: RoleCall, model_id: str, *, timeout_s: float = DEFAULT_TIMEOUT_S
) -> ProviderRequest:
    """One provider request from a role call.  A text block ``"Image: <label>"`` directly before an
    image becomes that image's label; every other text block joins the user text in order."""
    texts: list[str] = []
    images: list[ProviderImage] = []
    pending_label: str | None = None
    for block in call.blocks:
        kind = block.get("type")
        if kind == "text":
            if pending_label is not None:
                texts.append(f"Image: {pending_label}")
            text = str(block["text"])
            pending_label = text[len("Image: ") :] if text.startswith("Image: ") else None
            if pending_label is None:
                texts.append(text)
        elif kind == "image":
            source = block["source"]
            if source.get("type") != "base64":
                raise ValueError("only base64 images are sent")
            images.append(
                ProviderImage(
                    media_type=str(source["media_type"]),
                    data=base64.standard_b64decode(source["data"]),
                    label=pending_label,
                )
            )
            pending_label = None
        else:
            raise ValueError(f"unknown block type {kind!r}")
    if pending_label is not None:
        texts.append(f"Image: {pending_label}")
    return ProviderRequest(
        model_id=model_id,
        system=call.system,
        user_text="\n\n".join(texts),
        images=tuple(images),
        max_output_tokens=call.max_output_tokens,
        effort=call.effort,
        timeout_s=timeout_s,
    )


def prompt_token_bound(request: ProviderRequest) -> int:
    """An upper bound on the prompt's tokens: a token covers at least one UTF-8 byte."""
    size = len(request.system.encode()) + len(request.user_text.encode())
    labels = sum(len((img.label or "").encode()) + 8 for img in request.images)
    return size + labels + IMAGE_TOKEN_BOUND * len(request.images)


@dataclass
class ProviderModelCall:
    """A ``ModelCall`` (see ``ma_roles``) over one adapter and one locked model."""

    adapter: ProviderAdapter
    model: Stage3Model
    sink: Callable[[CallRecord], None] | None = None
    timeout_s: float = DEFAULT_TIMEOUT_S
    sleep: Callable[[float], None] = time.sleep
    guard: MonthlySpendGuard | None = None
    records: list[CallRecord] = field(default_factory=list)
    sink_failures: list[str] = field(default_factory=list)
    # The per-call model I/O of the run bundle (06 §14): each processed reply with its request.
    io_sink: Callable[[dict[str, Any]], None] | None = None
    # Stage 3.1 only: record the size and hash of the reply text after its first JSON object. Off for
    # every v2 caller, so their call records stay byte-identical.
    record_trailing_text: bool = False

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        if call.max_output_tokens > self.model.max_output_tokens:
            raise ValueError(
                f"{call.role}: {call.max_output_tokens} output tokens exceed "
                f"{self.model.model_id}'s limit"
            )
        request = to_request(call, self.model.model_id, timeout_s=self.timeout_s)
        if self.guard is None:
            return self._send(call, request)
        worst = worst_case_usd(
            self.model,
            prompt_tokens=prompt_token_bound(request),
            max_output_tokens=call.max_output_tokens,
        )
        try:
            held = self.guard.reserve(worst, source=f"stage3:{call.role}")
        except MonthlyBudgetExhausted as exc:
            raise ProviderAborted(exc.message) from exc
        spent = worst  # an unexpected failure keeps the worst case charged
        try:
            text, cost = self._send(call, request)
            spent = cost.usd
            return text, cost
        except ProviderAborted:
            spent = Decimal("0")  # raised only after a definite rejection, which costs nothing
            raise
        finally:
            self.guard.settle(held, spent)

    def _send(self, call: RoleCall, request: ProviderRequest) -> tuple[str, Cost]:
        attempts = 0
        while True:
            attempts += 1
            try:
                result = self.adapter.complete(request)
            except ProviderRejected as exc:
                if exc.retryable and attempts <= MAX_RETRIES:
                    wait = exc.retry_after if exc.retry_after is not None else BACKOFF_S**attempts
                    self.sleep(min(wait, 60.0))
                    continue
                self._record(call, "rejected", attempts, 0, 0, Decimal("0"), True, error=exc)
                if exc.status in AUTH_STATUSES:
                    raise ProviderAborted(
                        redact(
                            f"provider refused the credential or account ({exc.status})", limit=200
                        )
                    ) from exc
                return "", Cost(calls=1)
            except ProviderIndeterminate as exc:
                bound = prompt_token_bound(request)
                usd = worst_case_usd(
                    self.model, prompt_tokens=bound, max_output_tokens=call.max_output_tokens
                )
                self._record(
                    call,
                    "indeterminate",
                    attempts,
                    bound,
                    call.max_output_tokens,
                    usd,
                    False,
                    error=exc,
                )
                return "", Cost(
                    calls=1, usd=usd, input_tokens=bound, output_tokens=call.max_output_tokens
                )
            return self._processed(call, request, result, attempts)

    def _processed(
        self, call: RoleCall, request: ProviderRequest, result: ProviderResult, attempts: int
    ) -> tuple[str, Cost]:
        known = result.input_tokens is not None and result.output_tokens is not None
        if known:
            tin, tout = int(result.input_tokens or 0), int(result.output_tokens or 0)
            usd = call_cost_usd(self.model, input_tokens=tin, output_tokens=tout)
        else:
            tin, tout = prompt_token_bound(request), call.max_output_tokens
            usd = worst_case_usd(self.model, prompt_tokens=tin, max_output_tokens=tout)
        outcome: Outcome = "refused" if result.stop_reason == "refusal" else "ok"
        self._record(call, outcome, attempts, tin, tout, usd, known, result=result)
        rec = self.records[-1]
        io = {
            "seq": rec.seq,
            "role": call.role,
            "request_sha256": rec.request_sha256,
            "system_sha256": sha256_hex(call.system.encode()),
            "blocks": call.blocks,
            "output": result.text,
        }
        write_io(self.io_sink, io, self.sink_failures)
        return result.text, Cost(calls=1, usd=usd, input_tokens=tin, output_tokens=tout)

    def _record(
        self,
        call: RoleCall,
        outcome: Outcome,
        attempts: int,
        tin: int,
        tout: int,
        usd: Decimal,
        known: bool,
        *,
        result: ProviderResult | None = None,
        error: Exception | None = None,
    ) -> None:
        trailing = (
            trailing_of(result.text) if (self.record_trailing_text and result) else (None, None)
        )
        if trailing[0] == 0:
            trailing = (None, None)
        healed = healed_of(result.text) if (self.record_trailing_text and result) else (None, None)
        rec = CallRecord(
            seq=len(self.records),
            role=call.role,
            prompt_sha256=call.prompt_sha256,
            request_sha256=request_sha256(
                {
                    "model_id": self.model.model_id,
                    "system": call.system,
                    "blocks": call.blocks,
                    "effort": call.effort,
                    "max_output_tokens": call.max_output_tokens,
                }
            ),
            model_id=self.model.model_id,
            effort=call.effort,
            outcome=outcome,
            attempts=attempts,
            input_tokens=tin,
            output_tokens=tout,
            usd=str(usd),
            usage_known=known,
            served_model=result.served_model if result else None,
            request_id=result.request_id if result else None,
            stop_reason=result.stop_reason if result else None,
            latency_ms=result.latency_ms if result else 0.0,
            trailing_text_chars=trailing[0],
            trailing_text_sha256=trailing[1],
            reply_healed_at=healed[0],
            reply_healed_braces=healed[1],
            error=redact(f"{type(error).__name__}: {error}", limit=500) if error else None,
        )
        self.records.append(rec)
        if self.sink is not None:
            try:
                self.sink(rec)
            except OSError as exc:
                # The call is spent: its cost still reaches the budget, and the missing log row
                # shows in the record's recompute (call log against budget).
                self.sink_failures.append(redact(str(exc), limit=200))


def write_io(
    sink: Callable[[dict[str, Any]], None] | None, entry: dict[str, Any], failures: list[str]
) -> None:
    """Hand one I/O entry to the run's I/O log; a failing log keeps the call (as the call log)."""
    if sink is None:
        return
    try:
        sink(entry)
    except OSError as exc:
        failures.append(redact(str(exc), limit=200))


def jsonl_io_sink(path: Path) -> Callable[[dict[str, Any]], None]:
    """Append each I/O entry to ``path`` as one JSON line (the run's model I/O log)."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def write(entry: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True, default=str) + "\n")

    return write


def jsonl_sink(path: Path) -> Callable[[CallRecord], None]:
    """Append each record to ``path`` as one JSON line (the run's call log)."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def write(rec: CallRecord) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec.as_json(), sort_keys=True) + "\n")
            fh.flush()
            os.fsync(
                fh.fileno()
            )  # the call log is evidence: a spend must not be lost with the host

    return write


def adapter_for(model: Stage3Model) -> ProviderAdapter:
    """The adapter of a locked model's provider; it reads that provider's key from the environment
    (``ANTHROPIC_API_KEY`` or ``DEEPSEEK_API_KEY``)."""
    return AnthropicAdapter() if model.provider == "anthropic" else DeepSeekAdapter()


def roles_model_id() -> str:
    """The one model every stage 3 role names (``claude-haiku-5-5`` since DEC-43)."""
    ids = {role.model_id for role in load_stage3_lock().roles.values()}
    if len(ids) != 1:
        raise ValueError(f"the stage 3 roles name more than one model: {sorted(ids)}")
    return ids.pop()


def locked_model_call(
    model_id: str | None = None,
    *,
    sink: Callable[[CallRecord], None] | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    guard: MonthlySpendGuard | None = None,
    io_sink: Callable[[dict[str, Any]], None] | None = None,
) -> ProviderModelCall:
    """A locked model (by default the stage 3 roles' model) at the stage 3 lock's rates through its
    provider's adapter (the key comes from the environment, e.g. a run started with ``--env-file``),
    behind the monthly spend guard configured by the environment unless ``guard`` is given."""
    model = load_stage3_lock().model(model_id or roles_model_id())
    if not model.approved:
        raise ValueError(f"{model.model_id} is not approved in the stage 3 lock")
    return ProviderModelCall(
        adapter_for(model),
        model,
        sink=sink,
        timeout_s=timeout_s,
        guard=guard or MonthlySpendGuard.from_env(),
        io_sink=io_sink,
    )
