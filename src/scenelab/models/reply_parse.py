"""Read the one JSON object a role's reply is meant to carry.

A reply is accepted when its FIRST complete top-level JSON object parses, and everything after it is
whitespace, a closing code fence or prose.  A remainder that holds another JSON object, or a code fence
with JSON in it, is ambiguous (two competing answers) and is refused, so the caller spends a repair turn
instead of guessing.  The size and hash of the ignored remainder are returned so the call record can show
what was set aside.

One mechanical heal exists (DEC-98): a reply whose root object closed early (one surplus ``}`` in the
closing run, then ``,"key":`` and the rest of the same object) is accepted when removing exactly that one
``}`` leaves ONE object that consumes the whole reply.  The position and the removed count are returned
and recorded in the call record; anything else stays ``PrematureClose`` / ``AmbiguousReply``.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from scenelab.contracts.common import loads_model_output

_DECODER = json.JSONDecoder()
_NEXT_KEY = re.compile(r'\s*,\s*"([^"\\]{1,60})"\s*:')
_FENCE = re.compile(r"```[A-Za-z0-9_-]*[ \t]*\n(.*?)(?:```|\Z)", re.DOTALL)


class AmbiguousReply(ValueError):
    """The reply holds more than one JSON answer."""


class PrematureClose(AmbiguousReply):
    """One answer whose top-level object closed too early: a surplus closing brace, then more keys.

    The remainder is not a second answer but the rest of the same object (``,"bodies":[...]``), so
    the message says where the object closed and what followed instead of "a second JSON answer".
    Raised only when the one-brace heal (DEC-98) does not give a single whole-reply object.
    """


@dataclass(frozen=True)
class ParsedReply:
    obj: dict[str, Any]
    trailing_text_chars: int
    trailing_text_sha256: str | None
    # DEC-98: the character offset (in the stripped reply) of the one surplus "}" removed, and how many
    # were removed (0 or 1); the object then holds the content the model wrote, nothing else changed.
    healed_at: int | None = None
    healed_braces: int = 0


def _holds_json(remainder: str) -> bool:
    """Another JSON object (or array) anywhere in the remainder, bare or inside a code fence."""
    for match in _FENCE.finditer(remainder):
        inner = match.group(1).strip()
        if inner.startswith(("{", "[")):
            try:
                _DECODER.raw_decode(inner)
            except ValueError:
                continue
            return True
    position = 0
    while True:
        starts = [
            i for i in (remainder.find("{", position), remainder.find("[", position)) if i >= 0
        ]
        if not starts:
            return False
        start = min(starts)
        try:
            value, _ = _DECODER.raw_decode(remainder, start)
        except ValueError:
            position = start + 1
            continue
        if isinstance(value, dict) or (isinstance(value, list) and value):
            return True
        position = start + 1


def _heal_surplus_brace(body: str, start: int, end: int) -> ParsedReply | None:
    """The reply with exactly the one "}" at ``end - 1`` removed, when that leaves ONE object that is
    the whole reply (only whitespace or a closing fence after it); None otherwise."""
    if body[end - 1] != "}":
        return None
    candidate = body[: end - 1] + body[end:]
    try:
        value, stop = _DECODER.raw_decode(candidate, start)
    except ValueError:
        return None
    if not isinstance(value, dict) or candidate[stop:].strip() not in {"", "```"}:
        return None
    obj = loads_model_output(candidate[start:stop])
    if not isinstance(obj, dict):
        return None
    return ParsedReply(obj, 0, None, healed_at=end - 1, healed_braces=1)


def healed_of(text: str) -> tuple[int | None, int | None]:
    """(offset, removed count) of the heal the parser applied to this reply; (None, None) when none."""
    try:
        parsed = parse_first_object(text)
    except ValueError:
        return None, None
    return (parsed.healed_at, parsed.healed_braces) if parsed.healed_braces else (None, None)


def parse_first_object(text: str) -> ParsedReply:
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1] if "\n" in body else ""
    start = body.find("{")
    if start < 0:
        raise ValueError("reply contains no JSON object")
    try:
        _, end = _DECODER.raw_decode(body, start)
    except ValueError as exc:
        raise ValueError(f"reply JSON is not complete: {exc}") from exc
    obj = loads_model_output(body[start:end])
    if not isinstance(obj, dict):
        raise ValueError("reply JSON is not an object")
    remainder = body[end:]
    if remainder.strip() in {"", "```"}:
        return ParsedReply(obj, 0, None)
    key = _NEXT_KEY.match(remainder)
    if key is not None:
        healed = _heal_surplus_brace(body, start, end)
        if healed is not None:
            return healed
        tail = body[max(start, end - 48) : end]
        raise PrematureClose(
            f"the JSON object closed at character {end} (after `{tail}`) but the key "
            f'"{key.group(1)}" follows, so a closing brace there is surplus and "{key.group(1)}" '
            "ended up outside the object. Return the whole object again with the braces balanced."
        )
    if _holds_json(remainder):
        raise AmbiguousReply(
            "the reply holds a second JSON answer after the first object; return exactly one object"
        )
    tail = remainder.strip()
    return ParsedReply(obj, len(tail), hashlib.sha256(tail.encode("utf-8")).hexdigest())


def trailing_of(text: str) -> tuple[int | None, str | None]:
    """(chars, sha256) of the remainder the parser would set aside; (None, None) when it has no object."""
    try:
        parsed = parse_first_object(text)
    except ValueError:
        return None, None
    return parsed.trailing_text_chars, parsed.trailing_text_sha256


__all__ = [
    "AmbiguousReply",
    "ParsedReply",
    "PrematureClose",
    "healed_of",
    "parse_first_object",
    "trailing_of",
]
