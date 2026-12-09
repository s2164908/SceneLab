from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.memory.tokens import AnthropicTokenCounter


class FakeClient:
    """messages.count_tokens(model=, messages=) -> object with input_tokens: 1 token per 4 characters of the user text, plus 10."""

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail = fail
        self.messages = SimpleNamespace(count_tokens=self._count)

    def _count(self, *, model: str, messages: list[dict[str, Any]]) -> Any:
        self.calls.append({"model": model, "messages": messages})
        if self.fail:
            raise ConnectionError("no route")
        return SimpleNamespace(input_tokens=10 + len(messages[0]["content"]) // 4)


def test_the_count_is_the_blocks_net_tokens_as_the_planner_embeds_it(tmp_path: Path) -> None:
    client = FakeClient()
    counter = AnthropicTokenCounter(
        "claude-haiku-5-5", client=client, cache_path=tmp_path / "c.jsonl"
    )
    text = "Experience memory\n[]"
    net = counter(text)
    wrapper = json.dumps({"memory": text}, sort_keys=True)
    empty = json.dumps({"memory": ""}, sort_keys=True)
    assert net == (10 + len(wrapper) // 4) - (10 + len(empty) // 4)
    assert {c["model"] for c in client.calls} == {"claude-haiku-5-5"}
    assert client.calls[0]["messages"][0]["content"] in {wrapper, empty}


def test_a_block_text_is_counted_once_and_the_cache_survives_a_restart(tmp_path: Path) -> None:
    client = FakeClient()
    cache = tmp_path / "c.jsonl"
    first = AnthropicTokenCounter("claude-haiku-5-5", client=client, cache_path=cache)
    value = first("abc")
    calls_after_first = len(client.calls)
    assert first("abc") == value and len(client.calls) == calls_after_first

    second_client = FakeClient()
    second = AnthropicTokenCounter("claude-haiku-5-5", client=second_client, cache_path=cache)
    assert second("abc") == value and second_client.calls == []


def test_every_new_count_is_logged(tmp_path: Path) -> None:
    client = FakeClient()
    cache = tmp_path / "c.jsonl"
    AnthropicTokenCounter("claude-haiku-5-5", client=client, cache_path=cache)("abc")
    rows = [json.loads(line) for line in cache.read_text().splitlines()]
    assert any(row.get("block_sha256") and row.get("net_tokens") is not None for row in rows)
    assert all(row["model"] == "claude-haiku-5-5" for row in rows)


def test_a_failing_endpoint_raises_so_the_caller_can_fall_back(tmp_path: Path) -> None:
    counter = AnthropicTokenCounter(
        "claude-haiku-5-5", client=FakeClient(fail=True), cache_path=tmp_path / "c.jsonl"
    )
    with pytest.raises(ConnectionError):
        counter("abc")
