"""The deterministic experience block inserted after ordinary evidence: at most 4 records and 600 tokens."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from scenelab.memory.retrieve import Retrieval

MEMORY_HEADER: Final = (
    "Experience memory (typed, non-authoritative; ignore it when it does not fit the task):"
)
MAX_BLOCK_BYTES: Final = 600
MAX_BLOCK_TOKENS: Final = 600
MAX_BLOCK_RECORDS: Final = 4
# the block is counted as the planner embeds it; concatenation with its neighbours can add a token or two
TOKEN_MARGIN: Final = 8


def _view(item: object) -> dict[str, object]:
    record = item.record  # type: ignore[attr-defined]
    return {
        "cause": record.cause.value,
        "failure": list(record.failure_signature.predicate_ids),
        "metrics": record.failure_signature.metric_bins,
        "repair": [op.model_dump(mode="json", exclude_none=True) for op in record.repair],
    }


@dataclass(frozen=True)
class RenderedBlock:
    """One rendered block and how it was bounded.

    ``method`` is ``bytes`` (no counter: the 600-byte bound), ``tokens`` (the counter's net tokens are within the bound)
    or ``bytes_fallback`` (the counter failed, ``fallback_reason`` says how, and the 600-byte bound was used).
    ``tokens`` is the counted size of the final block when ``method`` is ``tokens``; ``skipped`` lists the records that
    did not fit and were passed over.
    """

    text: str
    bytes: int
    tokens: int | None
    method: str
    fallback_reason: str | None
    records: int
    skipped: tuple[str, ...]
    record_ids: tuple[str, ...]

    def info(self) -> dict[str, object]:
        return {
            "method": self.method,
            "tokens": self.tokens,
            "bytes": self.bytes,
            "records": self.records,
            "record_ids": list(self.record_ids),
            "skipped_over_the_bound": list(self.skipped),
            "fallback_reason": self.fallback_reason,
            "max_tokens": MAX_BLOCK_TOKENS,
            "token_margin": TOKEN_MARGIN,
            "max_bytes": MAX_BLOCK_BYTES,
        }


def _text_of(chosen: list[dict[str, object]]) -> str:
    return f"{MEMORY_HEADER}\n{json.dumps(chosen, sort_keys=True, separators=(',', ':'))}"


def _fill(
    items: Sequence[object], fits: Callable[[str], bool]
) -> tuple[list[dict[str, object]], list[str], list[str]]:
    chosen: list[dict[str, object]] = []
    ids: list[str] = []
    skipped: list[str] = []
    for item in items:
        if len(chosen) >= MAX_BLOCK_RECORDS:
            break
        candidate = [*chosen, _view(item)]
        if fits(_text_of(candidate)):
            chosen = candidate
            ids.append(item.record.record_id)  # type: ignore[attr-defined]
        else:
            skipped.append(item.record.record_id)  # type: ignore[attr-defined]
    return chosen, ids, skipped


def render_block(
    retrieval: Retrieval | None,
    *,
    enabled: bool,
    counter: Callable[[str], int] | None = None,
) -> RenderedBlock:
    """Render the block: at most 4 records and, with a counter, at most 600 tokens (minus a margin).

    Records are added from the most similar downward; one that does not fit is skipped and the next is tried. Without a
    counter, or when the counter raises, the bound is 600 BYTES: a token has at least one UTF-8 byte, so it proves the
    600-token cap without a tokenizer. A failing counter never aborts the render.
    """
    items = list(retrieval.records) if enabled and retrieval is not None else []

    def within_bytes(text: str) -> bool:
        return len(text.encode("utf-8")) <= MAX_BLOCK_BYTES

    method, reason, counted = "bytes", None, None
    chosen: list[dict[str, object]]
    if counter is not None and items:
        try:
            memo: dict[str, int] = {}

            def within_tokens(text: str) -> bool:
                memo[text] = counter(text)
                return memo[text] + TOKEN_MARGIN <= MAX_BLOCK_TOKENS

            chosen, ids, skipped = _fill(items, within_tokens)
            text = _text_of(chosen)
            counted = memo[text] if chosen else None
            method = "tokens"
        except Exception as exc:  # the counter is a network call; the byte bound is the guaranteed-conservative fallback
            method, reason, counted = "bytes_fallback", f"{type(exc).__name__}: {exc}"[:300], None
            chosen, ids, skipped = _fill(items, within_bytes)
    else:
        chosen, ids, skipped = _fill(items, within_bytes)
    text = _text_of(chosen)
    if not chosen and len(text.encode("utf-8")) > MAX_BLOCK_BYTES:
        # The empty scaffold is fixed and far below the bound; this guards an overlong header.
        raise AssertionError("the empty memory scaffold exceeds its byte bound")
    return RenderedBlock(
        text=text,
        bytes=len(text.encode("utf-8")),
        tokens=counted,
        method=method,
        fallback_reason=reason,
        records=len(chosen),
        skipped=tuple(skipped),
        record_ids=tuple(ids),
    )


def memory_block(retrieval: Retrieval | None, *, enabled: bool) -> str:
    """The byte-bounded block (no counter); see :func:`render_block`."""
    return render_block(retrieval, enabled=enabled).text


def insert_after(
    blocks: list[dict[str, object]], after: int, block: str
) -> list[dict[str, object]]:
    """Insert the memory text after an evidence block without changing the shared task text."""
    if not 0 <= after <= len(blocks):
        raise ValueError("insertion index is outside the block list")
    return [*blocks[:after], {"type": "text", "text": block}, *blocks[after:]]
