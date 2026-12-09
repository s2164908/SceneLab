"""The single-agent cells' context, managed by deterministic code only (03 §6.2; S3-B15).

S* and S*-struct keep one growing conversation.  Before each request this manager estimates its size;
only when the next request would exceed 200k input tokens or 40 MiB does it mask the oldest tool
outputs and images, oldest first, until the request fits, replacing each with a pointer back to the
tool that re-reads it.  The pinned prefix (system prompt, tool schemas, the GoalSpec and caps) and the
model's own turns, reasoning included, are never masked.  Every masking event is logged
(``masking_events.jsonl``); nothing is ever summarised by a model.  A request still above the hard
256k cap after masking everything maskable is refused, and the run ends on that cap.

Token estimates are conservative (text at three characters per token, each image at 1,600 tokens,
above the 1,196 that Claude Haiku 5.5's 28-pixel patch rule gives a 1280x720 frame) and are
calibrated upwards by the last request's measured ``usage``.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Final, Literal

IMAGE_TOKENS: Final = 1600  # a 1280x720 frame is 46 x 26 = 1,196 patches on Claude Haiku 5.5
CHARS_PER_TOKEN: Final = 3
MaskKind = Literal["tool_result", "pushed_bundle", "user_images"]


class ContextOverflow(Exception):
    """The next request exceeds the hard input cap even with everything maskable masked."""


@dataclass
class Entry:
    message: dict[str, Any]
    maskable: bool
    kind: str
    candidate_id: str | None = None
    tool: str | None = None
    masked: bool = False


@dataclass(frozen=True)
class MaskingEvent:
    turn: int
    entry_index: int
    kind: str
    candidate_id: str | None
    tokens_before: int
    tokens_after: int
    bytes_before: int
    bytes_after: int
    reason: str

    def to_json(self) -> str:
        return json.dumps(self.__dict__, sort_keys=True)


def _block_tokens(block: Any) -> int:
    if isinstance(block, str):
        return len(block) // CHARS_PER_TOKEN + 1
    if not isinstance(block, dict):
        return 0
    kind = block.get("type")
    if kind == "image":
        return IMAGE_TOKENS
    if kind == "tool_result":
        content = block.get("content", "")
        if isinstance(content, list):
            return sum(_block_tokens(b) for b in content) + 8
        return _block_tokens(content) + 8
    total = 0
    for key in ("text", "thinking"):
        if isinstance(block.get(key), str):
            total += len(block[key]) // CHARS_PER_TOKEN + 1
    if kind == "tool_use":
        total += len(json.dumps(block.get("input", {}))) // CHARS_PER_TOKEN + 8
    return total


def message_tokens(message: dict[str, Any]) -> int:
    content = message.get("content", "")
    if isinstance(content, str):
        return _block_tokens(content) + 4
    return sum(_block_tokens(b) for b in content) + 4


def _cleared(entry: Entry) -> str:
    tool = entry.tool or "read_gate_report"
    target = f"({entry.candidate_id})" if entry.candidate_id else "()"
    return f"[cleared: call {tool}{target} to read this again]"


def _mask_message(entry: Entry) -> dict[str, Any]:
    msg = copy.deepcopy(entry.message)
    content = msg.get("content")
    if isinstance(content, str):
        msg["content"] = _cleared(entry)
        return msg
    out = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "tool_result":
            out.append(
                {**{k: v for k, v in block.items() if k != "content"}, "content": _cleared(entry)}
            )
        elif isinstance(block, dict) and block.get("type") in ("image", "text"):
            if not any(b.get("type") == "text" and b.get("text") == _cleared(entry) for b in out):
                out.append({"type": "text", "text": _cleared(entry)})
        else:
            out.append(block)
    msg["content"] = out
    return msg


@dataclass
class ContextManager:
    system: str
    tools: list[dict[str, Any]]
    mask_above_tokens: int = 200_000
    mask_above_bytes: int = 40 * 1024 * 1024
    hard_input_tokens: int = 256_000
    entries: list[Entry] = field(default_factory=list)
    events: list[MaskingEvent] = field(default_factory=list)
    turn: int = 0
    calibration: float = 1.0
    _last_estimate: int = 0
    # tool_use ids of the last assistant turn still without a result, and pushes held until then
    _open_tool_ids: set[str] = field(default_factory=set)
    _held: list[Entry] = field(default_factory=list)

    # -- building the conversation ----------------------------------------------------------
    def pin(self, message: dict[str, Any]) -> None:
        """A prefix message that is never masked (the GoalSpec, the caps, the task)."""
        self.entries.append(Entry(message, maskable=False, kind="pinned"))

    def assistant(self, content: list[dict[str, Any]]) -> None:
        """The model's turn exactly as returned (thinking, text, tool calls): never masked."""
        self.entries.append(
            Entry({"role": "assistant", "content": content}, maskable=False, kind="assistant")
        )
        self._open_tool_ids = {
            str(b["id"]) for b in content if isinstance(b, dict) and b.get("type") == "tool_use"
        }

    def tool_results(
        self, blocks: list[dict[str, Any]], *, candidate_id: str | None, tool: str
    ) -> None:
        self.entries.append(
            Entry(
                {"role": "user", "content": blocks},
                maskable=True,
                kind="tool_result",
                candidate_id=candidate_id,
                tool=tool,
            )
        )
        self._open_tool_ids -= {
            str(b.get("tool_use_id")) for b in blocks if b.get("type") == "tool_result"
        }
        if not self._open_tool_ids:
            self.entries.extend(self._held)
            self._held.clear()

    def push(
        self, blocks: list[dict[str, Any]], *, candidate_id: str, tool: str = "read_gate_report"
    ) -> None:
        """S*-struct: the harness appends the functional critic's input bundle and the violation-time
        frames after every execution.  An execution ends inside a ``submit_job`` call, so the bundle
        is held until that turn's tool results are in: a provider refuses a request whose tool call
        is not answered in the very next message (dev run r6)."""
        entry = Entry(
            {"role": "user", "content": blocks},
            maskable=True,
            kind="pushed_bundle",
            candidate_id=candidate_id,
            tool=tool,
        )
        (self._held if self._open_tool_ids else self.entries).append(entry)

    def user(self, text: str) -> None:
        self.entries.append(Entry({"role": "user", "content": text}, maskable=False, kind="user"))

    # -- sizing ------------------------------------------------------------------------------
    def messages(self) -> list[dict[str, Any]]:
        return [e.message for e in self.entries]

    def estimate_tokens(self) -> int:
        raw = (
            len(self.system) // CHARS_PER_TOKEN
            + len(json.dumps(self.tools)) // CHARS_PER_TOKEN
            + sum(message_tokens(m) for m in self.messages())
        )
        return int(raw * self.calibration) + 1

    def estimate_bytes(self) -> int:
        return len(
            json.dumps(
                {"system": self.system, "tools": self.tools, "messages": self.messages()}
            ).encode()
        )

    def record_usage(self, input_tokens_total: int) -> None:
        """Calibrate upwards from the last request's measured input (input + cache reads/writes)."""
        if self._last_estimate > 0 and input_tokens_total > 0:
            raw = self._last_estimate / self.calibration
            self.calibration = max(1.0, input_tokens_total / raw)

    # -- the request -------------------------------------------------------------------------
    def prepare(self) -> dict[str, Any]:
        """The next request's ``system``, ``tools`` and ``messages``, masked as the policy demands."""
        self.turn += 1
        tokens, size = self.estimate_tokens(), self.estimate_bytes()
        if tokens > self.mask_above_tokens or size > self.mask_above_bytes:
            reason = "tokens" if tokens > self.mask_above_tokens else "bytes"
            for i, entry in enumerate(self.entries):
                if tokens <= self.mask_above_tokens and size <= self.mask_above_bytes:
                    break
                if not entry.maskable or entry.masked:
                    continue
                entry.message = _mask_message(entry)
                entry.masked = True
                new_tokens, new_size = self.estimate_tokens(), self.estimate_bytes()
                self.events.append(
                    MaskingEvent(
                        self.turn,
                        i,
                        entry.kind,
                        entry.candidate_id,
                        tokens,
                        new_tokens,
                        size,
                        new_size,
                        reason,
                    )
                )
                tokens, size = new_tokens, new_size
        if tokens > self.hard_input_tokens:
            raise ContextOverflow(
                f"the next request needs about {tokens} input tokens; the cap is {self.hard_input_tokens}"
            )
        self._last_estimate = tokens
        return {"system": self.system, "tools": self.tools, "messages": self.messages()}

    def masking_log(self) -> str:
        return "".join(e.to_json() + "\n" for e in self.events)
