"""The memory block is bounded in tokens (memory_v1: at most 4 records and 600 tokens), measured by a counter; the 600-byte bound
is the conservative fallback when the counter fails (31 Oct, DEC-144)."""

from __future__ import annotations

import json

from scenelab.memory.inject import (
    MAX_BLOCK_BYTES,
    MAX_BLOCK_RECORDS,
    MAX_BLOCK_TOKENS,
    TOKEN_MARGIN,
    memory_block,
    render_block,
)
from scenelab.memory.records import RepairOperation
from scenelab.memory.retrieve import Retrieval, RetrievedRecord

from .test_memory_core import record


def _sized(record_id: str, ops: int) -> object:
    return record(record_id=record_id).model_copy(
        update={
            "repair": tuple(
                RepairOperation(op="replace", pointer=f"/actors/{i}/note", value="y" * 40)
                for i in range(ops)
            )
        }
    )


def _retrieval(*records: object) -> Retrieval:
    return Retrieval(
        query_capability=5,
        records=tuple(RetrievedRecord(r, 0.9 - 0.01 * i) for i, r in enumerate(records)),  # type: ignore[arg-type]
        abstain=False,
    )


def _half(text: str) -> int:
    return len(text.encode()) // 2  # a stand-in counter: two bytes per token


def test_without_a_counter_the_block_is_the_byte_bounded_one() -> None:
    retrieval = _retrieval(_sized("a", 3))
    rendered = render_block(retrieval, enabled=True)
    assert rendered.text == memory_block(retrieval, enabled=True)
    assert (rendered.method, rendered.tokens, rendered.fallback_reason) == ("bytes", None, None)
    assert rendered.bytes <= MAX_BLOCK_BYTES


def test_a_block_over_600_bytes_is_shown_when_it_is_under_the_token_bound() -> None:
    retrieval = _retrieval(_sized("a", 8))
    assert memory_block(retrieval, enabled=True).endswith("[]")  # the byte bound hides it
    rendered = render_block(retrieval, enabled=True, counter=_half)
    assert rendered.bytes > MAX_BLOCK_BYTES
    assert rendered.method == "tokens" and rendered.tokens is not None
    assert rendered.tokens + TOKEN_MARGIN <= MAX_BLOCK_TOKENS
    assert rendered.records == 1
    assert json.loads(rendered.text.split("\n", 1)[1])[0]["repair"]


def test_a_record_over_the_token_bound_is_skipped_and_the_next_is_tried() -> None:
    retrieval = _retrieval(_sized("big", 40), _sized("small", 2))
    rendered = render_block(retrieval, enabled=True, counter=_half)
    assert rendered.records == 1
    assert rendered.skipped == ("big",)
    assert rendered.tokens is not None and rendered.tokens + TOKEN_MARGIN <= MAX_BLOCK_TOKENS


def test_the_margin_is_kept_and_a_block_one_token_over_is_refused() -> None:
    retrieval = _retrieval(_sized("a", 2))
    base = render_block(retrieval, enabled=True, counter=_half)
    assert base.records == 1

    limit = MAX_BLOCK_TOKENS - TOKEN_MARGIN
    assert render_block(retrieval, enabled=True, counter=lambda _t: limit).records == 1
    refused = render_block(retrieval, enabled=True, counter=lambda _t: limit + 1)
    assert refused.records == 0 and refused.text == memory_block(None, enabled=False)


def test_at_most_four_records() -> None:
    retrieval = _retrieval(*[_sized(f"r{i}", 1) for i in range(6)])
    rendered = render_block(retrieval, enabled=True, counter=lambda _t: 10)
    assert rendered.records == MAX_BLOCK_RECORDS == 4


def test_a_counter_that_fails_falls_back_to_the_byte_bound_and_says_so() -> None:
    def broken(_text: str) -> int:
        raise TimeoutError("count_tokens timed out")

    retrieval = _retrieval(_sized("a", 3))
    rendered = render_block(retrieval, enabled=True, counter=broken)
    assert rendered.text == memory_block(retrieval, enabled=True)
    assert rendered.method == "bytes_fallback"
    assert "count_tokens timed out" in (rendered.fallback_reason or "")
    assert rendered.bytes <= MAX_BLOCK_BYTES


def test_memory_off_is_the_empty_scaffold_without_a_count() -> None:
    calls: list[str] = []
    rendered = render_block(None, enabled=False, counter=lambda t: calls.append(t) or 1)
    assert rendered.text == memory_block(None, enabled=False) and calls == []
