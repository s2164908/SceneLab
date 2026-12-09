"""AnthropicAdapter against the SDK's real response/exception types (only the network client is a stub)."""

from __future__ import annotations

import anthropic
import httpx2
import pytest
from anthropic.types import Message, RefusalStopDetails, TextBlock, Usage

from scenelab.models.adapters import (
    AnthropicAdapter,
    DeepSeekAdapter,
    ProviderImage,
    ProviderIndeterminate,
    ProviderRejected,
    ProviderRequest,
    RepairTurn,
)

REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def message(
    text='{"ok": true}',
    *,
    stop_reason="end_turn",
    usage=None,
    model="claude-opus-5-5",
    details=None,
):
    return Message(
        id="msg_123",
        content=[TextBlock(type="text", text=text)],
        model=model,
        role="assistant",
        stop_reason=stop_reason,
        stop_sequence=None,
        stop_details=details,
        type="message",
        usage=usage or Usage(input_tokens=11, output_tokens=7),
    )


def status_error(cls, status, headers=None):
    return cls(
        "boom", response=httpx2.Response(status, headers=headers or {}, request=REQ), body=None
    )


class StubClient:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def request(**over):
    base = dict(
        model_id="claude-opus-5-5",
        system="sys",
        user_text="{}",
        max_output_tokens=1024,
        effort="medium",
        timeout_s=42.0,
    )
    base.update(over)
    return ProviderRequest(**base)


def test_request_shape_matches_the_documented_messages_api():
    client = StubClient(message())
    adapter = AnthropicAdapter(client)
    img = ProviderImage("image/png", b"\x89PNG-bytes")
    result = adapter.complete(request(images=(img,), repair=RepairTurn("prev reply", "fix it")))
    call = client.calls[0]
    assert (
        call["model"] == "claude-opus-5-5"
        and call["max_tokens"] == 1024
        and call["system"] == "sys"
    )
    assert call["timeout"] == 42.0 and call["output_config"] == {"effort": "medium"}
    assert (
        "temperature" not in call and "thinking" not in call
    )  # neither is settable/disable-able on these models
    first, second, third = call["messages"]
    assert [b["type"] for b in first["content"]] == ["image", "text"]  # images before text
    assert first["content"][0]["source"] == {
        "type": "base64",
        "media_type": "image/png",
        "data": "iVBORy1ieXRlcw==",
    }
    assert second == {"role": "assistant", "content": "prev reply"} and third == {
        "role": "user",
        "content": "fix it",
    }
    assert (
        result.text == '{"ok": true}'
        and result.served_model == "claude-opus-5-5"
        and result.request_id
    )


def test_a_labelled_image_is_named_in_a_text_block_right_before_it():
    client = StubClient(message())
    labelled = ProviderImage(
        "image/png", b"one", label="chase@t0 (camera chase, simulated time 0 s)"
    )
    plain = ProviderImage("image/png", b"two")
    AnthropicAdapter(client).complete(request(images=(labelled, plain)))
    content = client.calls[0]["messages"][0]["content"]
    assert [block["type"] for block in content] == ["text", "image", "image", "text"]
    assert content[0]["text"] == "Image: chase@t0 (camera chase, simulated time 0 s)"
    assert content[-1]["text"] == "{}", "the request text still comes last"


def test_effort_and_temperature_are_only_sent_when_configured():
    client = StubClient(message())
    AnthropicAdapter(client).complete(request(effort=None))
    assert "output_config" not in client.calls[0]
    AnthropicAdapter(client).complete(request(effort=None, temperature=0.3))
    assert client.calls[1]["temperature"] == 0.3


def test_usage_includes_cache_tokens_conservatively_and_stop_details():
    usage = Usage(
        input_tokens=100,
        output_tokens=20,
        cache_creation_input_tokens=30,
        cache_read_input_tokens=5,
    )
    result = AnthropicAdapter(StubClient(message(usage=usage))).complete(request())
    assert (result.input_tokens, result.output_tokens) == (135, 20)
    refusal = message(
        "",
        stop_reason="refusal",
        details=RefusalStopDetails(type="refusal", category="cyber", explanation=None),
    )
    r = AnthropicAdapter(StubClient(refusal)).complete(request())
    assert r.stop_reason == "refusal" and r.refusal_category == "cyber"


def test_thinking_blocks_are_not_mistaken_for_the_answer():
    msg = Message(
        id="m",
        content=[
            anthropic.types.ThinkingBlock(type="thinking", thinking="hmm", signature="s"),
            TextBlock(type="text", text="answer"),
        ],
        model="claude-opus-5-5",
        role="assistant",
        stop_reason="end_turn",
        stop_sequence=None,
        type="message",
        usage=Usage(input_tokens=1, output_tokens=1),
    )
    assert AnthropicAdapter(StubClient(msg)).complete(request()).text == "answer"


@pytest.mark.parametrize(
    ("exc", "klass", "status", "retryable"),
    [
        (
            status_error(anthropic.RateLimitError, 429, {"retry-after": "7"}),
            ProviderRejected,
            429,
            True,
        ),
        (status_error(anthropic.OverloadedError, 529), ProviderRejected, 529, True),
        (status_error(anthropic.AuthenticationError, 401), ProviderRejected, 401, False),
        (status_error(anthropic.PermissionDeniedError, 403), ProviderRejected, 403, False),
        (status_error(anthropic.BadRequestError, 400), ProviderRejected, 400, False),
        (status_error(anthropic.NotFoundError, 404), ProviderRejected, 404, False),
    ],
)
def test_definite_rejections_are_not_processed_requests(exc, klass, status, retryable):
    with pytest.raises(klass) as caught:
        AnthropicAdapter(StubClient(exc)).complete(request())
    assert caught.value.status == status and caught.value.retryable is retryable
    if status == 429:
        assert caught.value.retry_after == 7.0


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (anthropic.APITimeoutError(request=REQ), "timeout"),
        (anthropic.APIConnectionError(request=REQ), "connection"),
        (status_error(anthropic.InternalServerError, 500), "server_error"),
        (status_error(anthropic.ServiceUnavailableError, 503), "server_error"),
    ],
)
def test_uncertain_outcomes_are_indeterminate(exc, kind):
    with pytest.raises(ProviderIndeterminate) as caught:
        AnthropicAdapter(StubClient(exc)).complete(request())
    assert caught.value.kind == kind


def test_the_sdk_client_is_built_without_hidden_retries(monkeypatch):
    seen: dict = {}

    class FakeAnthropic:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic)
    monkeypatch.setenv("SCENELAB_TEST_KEY", "sk-ant-test-key-123456")
    AnthropicAdapter(
        credential_env="SCENELAB_TEST_KEY", base_url="https://example.invalid"
    )._get_client()
    assert seen["max_retries"] == 0  # a hidden SDK retry would be an automatic resend
    assert (
        seen["api_key"] == "sk-ant-test-key-123456"
        and seen["base_url"] == "https://example.invalid"
    )


def test_missing_credentials_surface_as_a_redacted_rejection(monkeypatch):
    class Boom:
        def __init__(self, **kwargs):
            raise RuntimeError("no key; tried sk-ant-api03-LEAKYLEAKYLEAKY")

    monkeypatch.setattr(anthropic, "Anthropic", Boom)
    monkeypatch.delenv("SCENELAB_NO_SUCH_KEY", raising=False)
    with pytest.raises(ProviderRejected) as caught:
        AnthropicAdapter(credential_env="SCENELAB_NO_SUCH_KEY").complete(request())
    assert caught.value.status == 401 and "LEAKY" not in str(caught.value)


def test_a_custom_endpoint_is_never_given_another_providers_credential(monkeypatch):
    """With no key of its own the SDK reads ANTHROPIC_API_KEY; sending that to DeepSeek would leak
    a credential to the wrong host, so an adapter with a base_url and no key refuses instead."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-not-for-deepseek")
    monkeypatch.delenv("SCENELAB_NO_SUCH_KEY", raising=False)

    def boom(**kwargs):
        raise AssertionError("a client was built without a key for a custom endpoint")

    monkeypatch.setattr(anthropic, "Anthropic", boom)
    with pytest.raises(ProviderRejected) as caught:
        DeepSeekAdapter(credential_env="SCENELAB_NO_SUCH_KEY").complete(request())
    assert caught.value.status == 401 and "SCENELAB_NO_SUCH_KEY" in str(caught.value)
    assert "sk-ant" not in str(caught.value)


def test_error_messages_never_contain_the_configured_secret(monkeypatch):
    monkeypatch.setenv("SCENELAB_TEST_KEY", "my-very-secret-credential-value")
    exc = status_error(anthropic.AuthenticationError, 401)
    exc.args = ("invalid key my-very-secret-credential-value",)
    adapter = AnthropicAdapter(StubClient(exc), credential_env="SCENELAB_TEST_KEY")
    with pytest.raises(ProviderRejected) as caught:
        adapter.complete(request())
    assert "my-very-secret" not in str(caught.value)
