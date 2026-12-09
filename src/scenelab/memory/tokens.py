"""Token counts of a memory block, measured by the model's own tokenizer (memory_v1: at most 600 tokens).

The planner and evolver embed the block as ``json.dumps({"memory": block}, sort_keys=True)`` (a text block of the role call),
so the cost of a block is counted on that wrapper: the tokens of the wrapped block minus the tokens of the wrapped empty
string. The official ``messages.count_tokens`` endpoint gives the number; it bills nothing and is deterministic for the same
text. Every new count is cached and logged to a JSONL file that is reloaded on resume, so a resumed run counts a block text
exactly as before.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any


class AnthropicTokenCounter:
    def __init__(
        self,
        model_id: str,
        *,
        client: Any | None = None,
        cache_path: Path | None = None,
    ) -> None:
        self.model_id = model_id
        self._client = client
        self._cache_path = cache_path
        self._net: dict[str, int] = {}
        self._wrapped: dict[str, int] = {}
        if cache_path is not None and cache_path.is_file():
            for line in cache_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("model") == model_id and "block_sha256" in row:
                    self._net[row["block_sha256"]] = int(row["net_tokens"])
                if row.get("model") == model_id and "wrapper_sha256" in row:
                    self._wrapped[row["wrapper_sha256"]] = int(row["tokens"])

    def _get_client(self) -> Any:
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(max_retries=1, timeout=30.0)
        return self._client

    def _log(self, row: dict[str, Any]) -> None:
        if self._cache_path is None:
            return
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        with self._cache_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(
                json.dumps({"model": self.model_id, "at": time.time(), **row}, sort_keys=True)
                + "\n"
            )

    def _wrapper_tokens(self, wrapper: str) -> int:
        key = hashlib.sha256(wrapper.encode("utf-8")).hexdigest()
        if key not in self._wrapped:
            reply = self._get_client().messages.count_tokens(
                model=self.model_id, messages=[{"role": "user", "content": wrapper}]
            )
            self._wrapped[key] = int(reply.input_tokens)
            self._log({"wrapper_sha256": key, "tokens": self._wrapped[key]})
        return self._wrapped[key]

    def __call__(self, block_text: str) -> int:
        key = hashlib.sha256(block_text.encode("utf-8")).hexdigest()
        if key in self._net:
            return self._net[key]
        wrapper = json.dumps({"memory": block_text}, sort_keys=True)
        empty = json.dumps({"memory": ""}, sort_keys=True)
        net = self._wrapper_tokens(wrapper) - self._wrapper_tokens(empty)
        self._net[key] = net
        self._log(
            {"block_sha256": key, "net_tokens": net, "bytes": len(block_text.encode("utf-8"))}
        )
        return net


__all__ = ["AnthropicTokenCounter"]
