"""S* / S*-struct turns over the provider, against the SDK's real types (only the network client is
a stub): the request, thinking and tool-use blocks passed back as returned, prompt caching and its
pricing, the retry rule, worst-case charges, the monthly spend guard, and failed turns in the
harness loop."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage

from scenelab.models.monthly_budget import MonthlySpendGuard
from scenelab.models.stage3_lock import call_cost_usd, load_stage3_lock, worst_case_usd
from scenelab.runs_v2.provider import ProviderAborted
from scenelab.runs_v2.single_agent import (
    MAX_FAILED_TURNS,
    TOOLS,
    TurnFailed,
    TurnResponse,
    run_single_agent,
)
from scenelab.runs_v2.turns import ProviderTurnModel, locked_turn_model, request_bytes_bound
from tests.runs_v2.test_single_agent import _ctx, workspace

REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
LOCK = load_stage3_lock()
ROLE = LOCK.roles["single_agent"]
MODEL = LOCK.model(ROLE.model_id)


def message(
    content: list[Any] | None = None, *, usage: Usage | None = None, stop: str = "tool_use"
) -> Message:
    return Message(
        id="msg_01",
        content=content
        or [
            ThinkingBlock(type="thinking", thinking="look first", signature="sig"),
            ToolUseBlock(type="tool_use", id="tu_1", name="list_candidates", input={}),
        ],
        model="claude-haiku-5-5",
        role="assistant",
        stop_reason=stop,  # type: ignore[arg-type]
        stop_sequence=None,
        type="message",
        usage=usage or Usage(input_tokens=1000, output_tokens=300, cache_read_input_tokens=9000),
    )


def status_error(cls: Any, status: int, headers: dict[str, str] | None = None) -> Exception:
    return cls(
        "boom", response=httpx2.Response(status, headers=headers or {}, request=REQ), body=None
    )  # type: ignore[no-any-return]


class StubClient:
    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        out = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(out, Exception):
            raise out
        return out


def turn_model(
    *outcomes: Any, guard: MonthlySpendGuard | None = None
) -> tuple[ProviderTurnModel, StubClient, list[float]]:
    client = StubClient(*outcomes)
    waits: list[float] = []
    return (
        ProviderTurnModel(
            MODEL, "single_agent", ROLE, client=client, sleep=waits.append, guard=guard
        ),
        client,
        waits,
    )


REQUEST = {"system": "sys", "tools": TOOLS, "messages": [{"role": "user", "content": "go"}]}


def test_a_turn_sends_the_context_and_returns_the_blocks_as_given() -> None:
    model, client, _ = turn_model(message())
    resp = model(REQUEST)
    sent = client.calls[0]
    assert sent["model"] == "claude-haiku-5-5" and sent["max_tokens"] == ROLE.max_output_tokens
    assert sent["output_config"] == {"effort": "high"} and sent["tools"] is TOOLS
    assert sent["cache_control"] == {"type": "ephemeral"}  # the prefix is re-read every turn
    assert "temperature" not in sent and sent["messages"] == REQUEST["messages"]
    assert [b["type"] for b in resp.content] == ["thinking", "tool_use"]
    assert resp.content[0]["signature"] == "sig" and resp.content[1]["input"] == {}
    assert resp.input_tokens_total == 10_000 and resp.stop_reason == "tool_use"
    assert resp.usd == call_cost_usd(
        MODEL, input_tokens=1000, cache_read_tokens=9000, output_tokens=300
    )
    rec = model.records[0]
    assert (
        rec.outcome == "ok"
        and rec.served_model == "claude-haiku-5-5"
        and rec.request_id == "msg_01"
    )
    assert rec.role == "single_agent" and len(rec.prompt_sha256) == 64
    # The whole request is pinned, not only the system prompt (06 §14).
    from scenelab.runs_v2.provider import request_sha256

    assert rec.request_sha256 == request_sha256(REQUEST) != rec.prompt_sha256


def test_cache_writes_are_priced_at_the_cache_write_rate() -> None:
    usage = Usage(
        input_tokens=200,
        output_tokens=100,
        cache_creation_input_tokens=50_000,
        cache_read_input_tokens=20_000,
    )
    resp = turn_model(message(usage=usage))[0](REQUEST)
    assert resp.input_tokens_total == 70_200
    assert resp.usd == call_cost_usd(
        MODEL,
        input_tokens=200,
        cache_write_5m_tokens=50_000,
        cache_read_tokens=20_000,
        output_tokens=100,
    )
    # 200 x 0.10 + 50,000 x 0.125 + 20,000 x 0.01 + 100 x 0.50 per million tokens
    assert resp.usd == Decimal("0.006520")


def test_capacity_rejections_are_retried_then_the_turn_fails_free() -> None:
    model, client, waits = turn_model(
        status_error(anthropic.RateLimitError, 429, {"retry-after": "5"}), message()
    )
    assert model(REQUEST).stop_reason == "tool_use" and waits == [5.0] and len(client.calls) == 2
    model, client, waits = turn_model(status_error(anthropic.OverloadedError, 529))
    with pytest.raises(TurnFailed) as err:
        model(REQUEST)
    assert err.value.outcome == "rejected" and err.value.usd == 0 and len(client.calls) == 3
    assert waits == [2.0, 4.0]


def test_a_bad_request_is_rejected_without_retry() -> None:
    model, client, waits = turn_model(status_error(anthropic.BadRequestError, 400))
    with pytest.raises(TurnFailed) as err:
        model(REQUEST)
    assert err.value.outcome == "rejected" and len(client.calls) == 1 and not waits


@pytest.mark.parametrize(
    "exc",
    [
        anthropic.APITimeoutError(request=REQ),
        anthropic.APIConnectionError(request=REQ),
        status_error(anthropic.InternalServerError, 500),
    ],
)
def test_a_possibly_processed_turn_is_charged_its_worst_case_and_not_resent(exc: Exception) -> None:
    model, client, waits = turn_model(exc)
    with pytest.raises(TurnFailed) as err:
        model(REQUEST)
    bound = request_bytes_bound(REQUEST, max_input_tokens=ROLE.max_input_tokens)
    assert err.value.outcome == "indeterminate" and len(client.calls) == 1 and not waits
    assert err.value.usd == worst_case_usd(
        MODEL, prompt_tokens=bound, max_output_tokens=ROLE.max_output_tokens
    )
    assert model.records[0].usd == str(err.value.usd) and not model.records[0].usage_known


def test_the_worst_case_of_an_image_request_is_capped_at_the_input_cap() -> None:
    """Base64 frames are hundreds of times larger in bytes than in tokens (1,196 tokens for a
    1280x720 frame on Claude Haiku 5.5); the bound may not exceed the role's input cap, or one
    timeout would be charged several dollars and end the run on the dollar cap."""
    big = {
        "system": "sys",
        "tools": TOOLS,
        "messages": [{"role": "user", "content": "A" * 33_000_000}],  # DP4's 108-frame body
    }
    assert request_bytes_bound(big, max_input_tokens=ROLE.max_input_tokens) == 256_000
    model, _, _ = turn_model(anthropic.APITimeoutError(request=REQ))
    with pytest.raises(TurnFailed) as err:
        model(big)
    assert err.value.usd == worst_case_usd(
        MODEL, prompt_tokens=ROLE.max_input_tokens, max_output_tokens=ROLE.max_output_tokens
    )
    # 256k at the long tier's cache-write rate plus 16k of output: about US$0.20, not dollars.
    assert err.value.usd < Decimal("0.25")
    assert model.records[0].input_tokens == 256_000


@pytest.mark.parametrize(
    "exc",
    [
        status_error(anthropic.AuthenticationError, 401),
        status_error(anthropic.APIStatusError, 402),
        status_error(anthropic.PermissionDeniedError, 403),
    ],
)
def test_a_credential_or_balance_rejection_aborts_the_run_instead_of_failing_a_turn(
    exc: Exception,
) -> None:
    model, client, waits = turn_model(exc)
    with pytest.raises(ProviderAborted):
        model(REQUEST)
    assert len(client.calls) == 1 and not waits
    assert model.records[0].outcome == "rejected" and model.records[0].usd == "0"


@pytest.mark.parametrize(
    ("model_id", "missing", "present"),
    [
        ("claude-haiku-5-5", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY"),
        ("deepseek-flash", "DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY"),
    ],
)
def test_without_the_providers_key_no_other_credential_is_used(
    monkeypatch: pytest.MonkeyPatch, model_id: str, missing: str, present: str
) -> None:
    """Given no key the SDK falls back to ANTHROPIC_API_KEY or a login profile; a turn must use its
    own provider's key or stop (DEC-43 keeps DeepSeek's entry, so both directions are pinned)."""
    monkeypatch.delenv(missing, raising=False)
    monkeypatch.setenv(present, "sk-not-for-this-provider")

    def boom(**kwargs: Any) -> Any:
        raise AssertionError(f"a client was built without {missing}")

    monkeypatch.setattr(anthropic, "Anthropic", boom)
    with pytest.raises(ProviderAborted, match=missing):
        ProviderTurnModel(LOCK.model(model_id), "single_agent", ROLE)(REQUEST)


def test_the_monthly_guard_reserves_the_worst_case_and_settles_the_cost(tmp_path: Any) -> None:
    guard = MonthlySpendGuard(tmp_path / "spend.jsonl", Decimal("100"))
    model, _, _ = turn_model(message(), guard=guard)
    resp = model(REQUEST)
    assert guard.month_to_date() == resp.usd
    model, _, _ = turn_model(anthropic.APITimeoutError(request=REQ), guard=guard)
    with pytest.raises(TurnFailed) as err:
        model(REQUEST)
    assert guard.month_to_date() == resp.usd + err.value.usd


def test_a_month_without_room_for_the_worst_case_stops_the_run_before_sending(
    tmp_path: Any,
) -> None:
    # The request's worst case is about US$0.005.
    guard = MonthlySpendGuard(tmp_path / "spend.jsonl", Decimal("0.001"))
    model, client, _ = turn_model(message(), guard=guard)
    with pytest.raises(ProviderAborted, match="monthly API budget"):
        model(REQUEST)
    assert client.calls == [] and guard.month_to_date() == 0


def test_a_processed_reply_with_no_usable_content_fails_the_turn_and_is_charged() -> None:
    """An empty assistant turn would be rejected by the next request: the turn fails, nothing is
    appended, and the call that was billed still counts."""
    blank = message([TextBlock(type="text", text="  ")], stop="end_turn")
    model, _, _ = turn_model(blank)
    with pytest.raises(TurnFailed) as err:
        model(REQUEST)
    assert err.value.outcome == "empty" and err.value.usd > 0
    assert model.records[0].outcome == "empty" and model.records[0].usage_known
    refusal = message([TextBlock(type="text", text="")], stop="refusal")
    model, _, _ = turn_model(refusal)
    with pytest.raises(TurnFailed) as err:
        model(REQUEST)
    assert err.value.outcome == "refused"


def test_a_processed_reply_without_usage_is_charged_its_worst_case() -> None:
    reply = SimpleNamespace(
        id="msg_nu",
        content=[ToolUseBlock(type="tool_use", id="tu_1", name="list_candidates", input={})],
        model="claude-haiku-5-5",
        stop_reason="tool_use",
        usage=None,
    )
    model, _, _ = turn_model(reply)
    resp = model(REQUEST)
    bound = request_bytes_bound(REQUEST, max_input_tokens=ROLE.max_input_tokens)
    assert resp.usd == worst_case_usd(
        MODEL, prompt_tokens=bound, max_output_tokens=ROLE.max_output_tokens
    )
    assert (
        not model.records[0].usage_known
        and model.records[0].output_tokens == ROLE.max_output_tokens
    )


def test_the_locked_roles_build_turn_models() -> None:
    assert locked_turn_model("S*").role_name == "single_agent"
    m = locked_turn_model("S*-struct")
    assert m.role.max_input_tokens == 256_000 and m.model.model_id == "claude-haiku-5-5"
    assert m.guard is not None and m.credential_env == "ANTHROPIC_API_KEY"


# --- failed turns in the harness ------------------------------------------------------------------
def test_a_failed_turn_counts_but_adds_nothing_to_the_context() -> None:
    ws = workspace()
    list_call = TurnResponse(
        [{"type": "tool_use", "id": "t1", "name": "list_candidates", "input": {}}],
        1000,
        Decimal("0.001"),
        "tool_use",
    )
    script: list[Any] = [
        TurnFailed("timeout", usd=Decimal("0.01"), outcome="indeterminate"),
        list_call,
    ]
    seen: list[int] = []

    def model(request: dict[str, Any]) -> TurnResponse:
        seen.append(len(request["messages"]))
        item = script.pop(0) if script else TurnFailed("gone", usd=Decimal("0"), outcome="rejected")
        if isinstance(item, Exception):
            raise item
        return item  # type: ignore[no-any-return]

    result = run_single_agent(ws, _ctx(), model)
    assert seen[0] == seen[1]  # the failed turn left the messages unchanged
    assert seen[2] == seen[1] + 2  # the next turn appended its tool use and the tool result
    assert result.stop_reason == "provider failure: rejected"
    assert ws.budget.turns == 2 + MAX_FAILED_TURNS and ws.budget.usd == Decimal("0.011")


def test_repeated_failures_end_the_run() -> None:
    ws = workspace()

    def model(request: dict[str, Any]) -> TurnResponse:
        raise TurnFailed("rejected", usd=Decimal("0"), outcome="rejected")

    result = run_single_agent(ws, _ctx(), model)
    assert (
        result.stop_reason == "provider failure: rejected" and ws.budget.turns == MAX_FAILED_TURNS
    )
    assert result.selected is not None  # the root was built, so selection still applies


def test_each_turn_logs_only_the_messages_new_since_the_last_one() -> None:
    """06 §14's per-call I/O without quadratic growth: a turn logs the messages added since the
    previous turn (the tool results, pushed bundles) and its own reply."""
    model, _, _ = turn_model(message())
    log: list[dict[str, Any]] = []
    model.io_sink = log.append
    first = model(REQUEST)
    second_request = {
        **REQUEST,
        "messages": [
            *REQUEST["messages"],
            {"role": "assistant", "content": first.content},
            {
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": "t", "content": "r"}],
            },
        ],
    }
    model(second_request)
    assert [len(e["new_messages"]) for e in log] == [1, 1]
    assert log[1]["new_messages"][0]["role"] == "user" and log[0]["content"] == first.content
    assert log[1]["request_sha256"] == model.records[1].request_sha256
