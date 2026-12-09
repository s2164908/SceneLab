"""S3-B04: DeepSeek API probes DP1 to DP6 (stage 3 plan 07 §3.1; RK7).

Each probe answers one question the single-agent control S* (S3-B15) depends on, on the endpoint
SceneLab uses (DeepSeek's Anthropic-compatible Messages API, model ``deepseek-flash``):

* DP1 image tokens: billed input tokens of one 1280x720 frame (and 640x360, 1920x1080, two frames).
* DP2 images in ``tool_result``: is an image inside a tool result accepted and seen, versus an image
  in a user block after it?
* DP3 reasoning billing: is passed-back reasoning billed as input, and is reasoning billed as output?
* DP4 body size: 108 real frames in one request; just under and just over the 48 MiB body limit.
* DP5 caching: does a repeated long prefix (text, then text plus frames) hit the cache?
* DP6 concurrency: 2, 4 and 8 requests at once.

Every response's served model string is recorded too (the plan's question of the V4.1 version).

Spend: every call reserves its worst case (estimated input at the locked cache-miss rate plus
``max_tokens`` at the output rate) against ``--budget-usd`` before it is sent, and is refused if the
reservation would exceed the cap.  Actual cost is computed from the response's ``usage`` at the
locked peak rates of ``config/models.lock.json`` (read, never written).  The credential is read from
``DEEPSEEK_API_KEY`` (``uv run --env-file``); it is never printed or stored.  ``--dry-run`` builds
every request and reports its size and reservation without a network call.

    uv run --frozen --env-file <repo>/.env python scripts/deepseek_probes.py --budget-usd 1.0 \\
        --out artifacts/deepseek-probes-r1
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.models.redact import redact
from scenelab.paths import artifacts_dir, config_dir

MODEL = "deepseek-flash"
BASE_URL = "https://api.deepseek.com/anthropic"
FRAMES_DIR = artifacts_dir() / "execution-reference" / "frames"
BODY_LIMIT_BYTES = 48 * 1024 * 1024
IMAGE_TOKENS_GUESS = 1100  # per-image reservation (DeepSeek's documented ceiling is about 1,024)
PROBES = ("DP1", "DP2", "DP3", "DP4", "DP5", "DP6")


# --- prices and budget --------------------------------------------------------------------------
@dataclass(frozen=True)
class Prices:
    input_usd_per_mtok: float
    cache_read_usd_per_mtok: float
    output_usd_per_mtok: float
    table_sha256: str


def load_prices(path: Path | None = None) -> Prices:
    path = path or config_dir() / "models.lock.json"
    lock = json.loads(path.read_text())
    entry = next(m for m in lock["models"] if m["model_id"] == MODEL)
    return Prices(
        float(entry["input_usd_per_mtok"]),
        float(entry["cache_read_usd_per_mtok"]),
        float(entry["output_usd_per_mtok"]),
        sha256_hex(path.read_bytes()),
    )


class BudgetExceeded(Exception):
    pass


@dataclass
class Budget:
    cap_usd: float
    prices: Prices
    reserved_usd: float = 0.0
    spent_usd: float = 0.0  # at the locked rates, cache reads at the cache rate
    spent_upper_usd: float = 0.0  # every input token at the cache-miss rate
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def worst_case(self, est_input_tokens: int, max_tokens: int) -> float:
        p = self.prices
        return (est_input_tokens * p.input_usd_per_mtok + max_tokens * p.output_usd_per_mtok) / 1e6

    def reserve(self, usd: float) -> None:
        with self._lock:
            if self.spent_upper_usd + self.reserved_usd + usd > self.cap_usd + 1e-12:
                raise BudgetExceeded(
                    f"reserving US${usd:.4f} would exceed the US${self.cap_usd:.2f} cap "
                    f"(spent US${self.spent_upper_usd:.4f}, reserved US${self.reserved_usd:.4f})"
                )
            self.reserved_usd += usd

    def settle(self, reserved: float, usage: dict[str, int] | None) -> tuple[float, float]:
        """Release a reservation and book the actual cost; with no usage (an indeterminate request)
        the whole reservation is booked, conservatively."""
        p = self.prices
        if usage is None:
            actual = upper = reserved
        else:
            miss = usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
            hit = usage.get("cache_read_input_tokens", 0)
            out = usage.get("output_tokens", 0)
            actual = (
                miss * p.input_usd_per_mtok
                + hit * p.cache_read_usd_per_mtok
                + out * p.output_usd_per_mtok
            ) / 1e6
            upper = ((miss + hit) * p.input_usd_per_mtok + out * p.output_usd_per_mtok) / 1e6
        with self._lock:
            self.reserved_usd -= reserved
            self.spent_usd += actual
            self.spent_upper_usd += upper
        return actual, upper


# --- images -------------------------------------------------------------------------------------
def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def reference_frames() -> list[bytes]:
    """The nine committed stage 2 reference frames (1280x720 RGB PNG, real Unity captures)."""
    files = sorted(p for p in FRAMES_DIR.glob("*.png") if not p.stem.endswith("_mask"))
    return [p.read_bytes() for p in files]


def resized(frame: bytes, size: tuple[int, int]) -> bytes:
    return png_bytes(Image.open(io.BytesIO(frame)).convert("RGB").resize(size))


def noise_png(seed: int, size: tuple[int, int] = (1280, 720)) -> bytes:
    """Incompressible 1280x720 noise (about 2.8 MB as PNG): fills a request body quickly."""
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    return png_bytes(Image.fromarray(arr, "RGB"))


def solid_png(rgb: tuple[int, int, int], size: tuple[int, int] = (1280, 720)) -> bytes:
    return png_bytes(Image.new("RGB", size, rgb))


def image_block(data: bytes) -> dict[str, Any]:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/png",
            "data": base64.standard_b64encode(data).decode("ascii"),
        },
    }


def text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


# --- the prober ---------------------------------------------------------------------------------
def _usage_dict(usage: Any) -> dict[str, int] | None:
    if usage is None:
        return None
    out: dict[str, int] = {}
    for name in (
        "input_tokens",
        "output_tokens",
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
    ):
        value = getattr(usage, name, None)
        if value is not None:
            out[name] = int(value)
    return out


def _estimate_input_tokens(kwargs: dict[str, Any]) -> int:
    """A generous estimate for the reservation: 1 token per 3 characters of text, a fixed amount
    per image."""
    images = 0
    chars = len(kwargs.get("system", "")) + len(json.dumps(kwargs.get("tools", [])))

    def walk(node: Any) -> None:
        nonlocal images, chars
        if isinstance(node, dict):
            if node.get("type") == "image":
                images += 1
                return
            for key, value in node.items():
                if key in ("text", "thinking", "input", "content"):
                    if isinstance(value, str):
                        chars += len(value)
                    else:
                        walk(value)
                elif isinstance(value, dict | list):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(kwargs.get("messages", []))
    return images * IMAGE_TOKENS_GUESS + chars // 3 + 200


class Prober:
    def __init__(self, client: Any, budget: Budget, *, dry_run: bool = False) -> None:
        self.client = client
        self.budget = budget
        self.dry_run = dry_run
        self.records: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        key = os.environ.get("DEEPSEEK_API_KEY")
        self._secrets = [key] if key else []

    def call(
        self,
        probe: str,
        label: str,
        *,
        messages: list[dict[str, Any]],
        system: str = "You are an API probe. Answer briefly.",
        max_tokens: int = 64,
        effort: str = "low",
        tools: list[dict[str, Any]] | None = None,
    ) -> tuple[dict[str, Any], Any]:
        kwargs: dict[str, Any] = {
            "model": MODEL,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "output_config": {"effort": effort},
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = {"type": "auto"}
        body_bytes = len(json.dumps(kwargs, separators=(",", ":")).encode())
        est = _estimate_input_tokens(kwargs)
        reserve = self.budget.worst_case(est, max_tokens)
        record: dict[str, Any] = {
            "probe": probe,
            "label": label,
            "body_bytes": body_bytes,
            "est_input_tokens": est,
            "reserved_usd": round(reserve, 6),
            "max_tokens": max_tokens,
            "effort": effort,
        }
        message = None
        if self.dry_run:
            record["status"] = "dry_run"
        else:
            try:
                self.budget.reserve(reserve)
            except BudgetExceeded as exc:
                record.update(status="skipped_budget", error=str(exc))
            else:
                message = self._send(kwargs, record, reserve)
        with self._lock:
            self.records.append(record)
        return record, message

    def _send(self, kwargs: dict[str, Any], record: dict[str, Any], reserve: float) -> Any:
        import anthropic

        started = time.monotonic()
        usage: dict[str, int] | None = None
        message = None
        try:
            raw = self.client.messages.with_raw_response.create(**kwargs, timeout=600)
            message = raw.parse()
            usage = _usage_dict(getattr(message, "usage", None))
            record.update(
                status="ok",
                http_status=raw.http_response.status_code,
                served_model=getattr(message, "model", None),
                request_id=raw.http_response.headers.get("x-request-id")
                or getattr(message, "id", None),
                stop_reason=getattr(message, "stop_reason", None),
                content_types=[getattr(b, "type", None) for b in (message.content or [])],
                text=_text(message)[:300],
                thinking_chars=sum(
                    len(getattr(b, "thinking", "") or "")
                    for b in (message.content or [])
                    if getattr(b, "type", None) == "thinking"
                ),
                usage=usage,
            )
        except anthropic.APIStatusError as exc:
            status = int(getattr(exc, "status_code", 0) or 0)
            # 4xx: the provider did not process the request (nothing billed); 5xx: maybe it did.
            usage = {} if status < 500 else None
            record.update(
                status="rejected" if status < 500 else "indeterminate",
                http_status=status,
                error=redact(str(exc), secrets=self._secrets)[:600],
            )
        except (anthropic.APIConnectionError, anthropic.APITimeoutError) as exc:
            record.update(
                status="indeterminate",
                error=redact(f"{type(exc).__name__}: {exc}", secrets=self._secrets)[:600],
            )
        record["latency_s"] = round(time.monotonic() - started, 3)
        actual, upper = self.budget.settle(reserve, usage)
        record["cost_usd"] = round(actual, 6)
        record["cost_upper_usd"] = round(upper, 6)
        return message


def _text(message: Any) -> str:
    return "".join(
        getattr(b, "text", "") or ""
        for b in (message.content or [])
        if getattr(b, "type", None) == "text"
    )


def _input_total(record: dict[str, Any]) -> int | None:
    u = record.get("usage")
    if not u:
        return None
    return (
        u.get("input_tokens", 0)
        + u.get("cache_read_input_tokens", 0)
        + u.get("cache_creation_input_tokens", 0)
    )


def _blocks_as_params(message: Any) -> list[dict[str, Any]]:
    """An assistant message's content as request blocks, thinking included (DeepSeek requires the
    previous reasoning to be passed back in thinking mode)."""
    out = []
    for block in message.content or []:
        kind = getattr(block, "type", None)
        if kind == "thinking":
            out.append(
                {
                    "type": "thinking",
                    "thinking": block.thinking,
                    "signature": getattr(block, "signature", "") or "",
                }
            )
        elif kind == "redacted_thinking":
            out.append({"type": "redacted_thinking", "data": block.data})
        elif kind == "text":
            out.append({"type": "text", "text": block.text})
        elif kind == "tool_use":
            out.append(
                {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
            )
    return out


# --- the probes ---------------------------------------------------------------------------------
QUESTION = "Reply with the single word OK."


def dp1(p: Prober, frames: list[bytes]) -> dict[str, Any]:
    base, _ = p.call("DP1", "text only", messages=[{"role": "user", "content": QUESTION}])
    out: dict[str, Any] = {"baseline_input": _input_total(base)}
    cases = {
        "1280x720": [frames[0]],
        "1280x720 x2": [frames[0], frames[1]],
        "640x360": [resized(frames[0], (640, 360))],
        "1920x1080": [resized(frames[0], (1920, 1080))],
    }
    for label, images in cases.items():
        rec, _ = p.call(
            "DP1",
            label,
            messages=[
                {"role": "user", "content": [*map(image_block, images), text_block(QUESTION)]}
            ],
        )
        total, b = _input_total(rec), out["baseline_input"]
        out[label] = None if total is None or b is None else (total - b) / len(images)
    return out


VIEW_TOOL = {
    "name": "view_frame",
    "description": "Return the rendered frame with the given id as an image.",
    "input_schema": {
        "type": "object",
        "properties": {"frame_id": {"type": "string"}},
        "required": ["frame_id"],
    },
}
COLOUR_Q = (
    "Call view_frame with frame_id 'f1', then answer with one word: the dominant colour of the "
    "frame."
)


def dp2_dp3(p: Prober) -> dict[str, Any]:
    """One real tools + thinking exchange, then variants of its second turn."""
    blue = solid_png((30, 60, 200))
    first_msg = {"role": "user", "content": COLOUR_Q}
    t1, m1 = p.call(
        "DP2", "turn 1 (tool call)", messages=[first_msg], tools=[VIEW_TOOL], max_tokens=1024
    )
    out: dict[str, Any] = {"turn1": {k: t1.get(k) for k in ("status", "content_types", "usage")}}
    if m1 is None or "tool_use" not in (t1.get("content_types") or []):
        out["note"] = "turn 1 made no tool call; the tool_result variants were not sent"
        return out
    assistant = _blocks_as_params(m1)
    tool_id = next(b["id"] for b in assistant if b["type"] == "tool_use")

    def turn2(
        label: str, assistant_blocks: list[dict[str, Any]], user_blocks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        rec, _ = p.call(
            "DP2" if "image" in label else "DP3",
            label,
            messages=[
                first_msg,
                {"role": "assistant", "content": assistant_blocks},
                {"role": "user", "content": user_blocks},
            ],
            tools=[VIEW_TOOL],
            max_tokens=1024,
        )
        rec["saw_blue"] = "blue" in (rec.get("text") or "").lower()
        return rec

    inside = turn2(
        "turn 2: image inside tool_result",
        assistant,
        [
            {
                "type": "tool_result",
                "tool_use_id": tool_id,
                "content": [image_block(blue), text_block("frame f1")],
            }
        ],
    )
    after = turn2(
        "turn 2: image in a user block after tool_result",
        assistant,
        [
            {
                "type": "tool_result",
                "tool_use_id": tool_id,
                "content": "frame f1 is attached below",
            },
            image_block(blue),
        ],
    )
    text_only = turn2(
        "turn 2: text tool_result, reasoning passed back",
        assistant,
        [
            {
                "type": "tool_result",
                "tool_use_id": tool_id,
                "content": "frame f1: a plain blue frame",
            }
        ],
    )
    stripped = turn2(
        "turn 2: text tool_result, reasoning stripped",
        [b for b in assistant if b["type"] not in ("thinking", "redacted_thinking")],
        [
            {
                "type": "tool_result",
                "tool_use_id": tool_id,
                "content": "frame f1: a plain blue frame",
            }
        ],
    )
    with_r, without_r = _input_total(text_only), _input_total(stripped)
    out.update(
        image_inside_tool_result={
            k: inside.get(k) for k in ("status", "http_status", "saw_blue", "error")
        },
        image_after_tool_result={
            k: after.get(k) for k in ("status", "http_status", "saw_blue", "error")
        },
        reasoning_passed_back_input=with_r,
        reasoning_stripped_input=without_r,
        reasoning_stripped_status=stripped.get("status"),
        reasoning_input_tokens=(
            None if with_r is None or without_r is None else with_r - without_r
        ),
        turn1_thinking_chars=t1.get("thinking_chars"),
        turn1_output_tokens=(t1.get("usage") or {}).get("output_tokens"),
        turn2_cache_read=(text_only.get("usage") or {}).get("cache_read_input_tokens"),
    )
    return out


PRIME_Q = (
    "Find the smallest prime number greater than 2000, then call view_frame with frame_id 'f' "
    "followed by that prime (for example 'f1999')."
)


def dp3_passback(p: Prober) -> dict[str, Any]:
    """Passed-back reasoning with a long reasoning turn: the same second turn with the turn-1
    thinking passed back and stripped."""
    first_msg = {"role": "user", "content": PRIME_Q}
    t1, m1 = p.call(
        "DP3",
        "long reasoning: turn 1 (tool call)",
        messages=[first_msg],
        tools=[VIEW_TOOL],
        max_tokens=4096,
        effort="high",
    )
    out: dict[str, Any] = {
        "turn1_output_tokens": (t1.get("usage") or {}).get("output_tokens"),
        "turn1_thinking_chars": t1.get("thinking_chars"),
    }
    if m1 is None or "tool_use" not in (t1.get("content_types") or []):
        out["note"] = "turn 1 made no tool call"
        return out
    assistant = _blocks_as_params(m1)
    tool_id = next(b["id"] for b in assistant if b["type"] == "tool_use")
    result = [{"type": "tool_result", "tool_use_id": tool_id, "content": "frame shows a blue wall"}]
    totals = {}
    for label, blocks in (
        ("passed back", assistant),
        ("stripped", [b for b in assistant if b["type"] not in ("thinking", "redacted_thinking")]),
    ):
        rec, _ = p.call(
            "DP3",
            f"long reasoning: turn 2, reasoning {label}",
            messages=[
                first_msg,
                {"role": "assistant", "content": blocks},
                {"role": "user", "content": result},
            ],
            tools=[VIEW_TOOL],
            max_tokens=256,
        )
        totals[label] = (_input_total(rec), rec.get("status"), rec.get("http_status"))
    out["turn2_input_passed_back"] = totals["passed back"]
    out["turn2_input_stripped"] = totals["stripped"]
    a, b = totals["passed back"][0], totals["stripped"][0]
    out["reasoning_input_tokens"] = None if a is None or b is None else a - b
    return out


def dp3_output(p: Prober) -> dict[str, Any]:
    """Is reasoning billed as output?  A question that needs some thought, a one-word answer."""
    rec, _ = p.call(
        "DP3",
        "reasoning billed as output",
        messages=[
            {
                "role": "user",
                "content": "A robot drives 3 m north, 4 m east, then 3 m south. How far is it from "
                "its start, in metres? Answer with the number only.",
            }
        ],
        max_tokens=2048,
        effort="high",
    )
    return {
        "output_tokens": (rec.get("usage") or {}).get("output_tokens"),
        "answer": rec.get("text"),
        "thinking_chars": rec.get("thinking_chars"),
    }


def dp4(p: Prober, frames: list[bytes]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    many = [frames[i % len(frames)] for i in range(108)]
    rec, _ = p.call(
        "DP4",
        "108 real frames (12 candidates x 9)",
        messages=[{"role": "user", "content": [*map(image_block, many), text_block(QUESTION)]}],
    )
    out["108_frames"] = {
        k: rec.get(k)
        for k in ("status", "http_status", "body_bytes", "latency_s", "usage", "error")
    }
    # Noise frames: about 3.7 MB each once base64-encoded.  12 stay under 48 MiB, 14 go over.
    for n in (12, 14):
        noise = [noise_png(seed) for seed in range(n)]
        rec, _ = p.call(
            "DP4",
            f"{n} noise frames",
            messages=[
                {"role": "user", "content": [*map(image_block, noise), text_block(QUESTION)]}
            ],
        )
        out[f"{n}_noise_frames"] = {
            k: rec.get(k)
            for k in ("status", "http_status", "body_bytes", "latency_s", "usage", "error")
        }
        out[f"{n}_noise_frames"]["over_48MiB"] = rec["body_bytes"] > BODY_LIMIT_BYTES
    return out


def _long_prefix() -> str:
    root = config_dir().parent / "docs" / "stage3"
    text = (root / "03_agent_architecture.md").read_text() + (
        root / "05_environments_assets_and_benchmarks.md"
    ).read_text()
    return "Reference material follows.\n\n" + text


def dp5(p: Prober, frames: list[bytes]) -> dict[str, Any]:
    prefix = _long_prefix()
    out: dict[str, Any] = {}
    for i in range(2):
        rec, _ = p.call(
            "DP5",
            f"long text prefix, call {i + 1}",
            system=prefix,
            messages=[{"role": "user", "content": QUESTION}],
        )
        out[f"text_call_{i + 1}"] = rec.get("usage")
        if i == 0:
            time.sleep(5)
    for i in range(2):
        rec, _ = p.call(
            "DP5",
            f"text prefix + 6 frames, call {i + 1}",
            system=prefix[:20000],
            messages=[
                {
                    "role": "user",
                    "content": [*map(image_block, frames[:6]), text_block(QUESTION)],
                }
            ],
        )
        out[f"image_call_{i + 1}"] = rec.get("usage")
        if i == 0:
            time.sleep(5)
    return out


def dp6(p: Prober) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for n in (2, 4, 8):

        def one(k: int, n: int = n) -> dict[str, Any]:
            rec, _ = p.call(
                "DP6", f"concurrency {n} #{k}", messages=[{"role": "user", "content": QUESTION}]
            )
            return rec

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=n) as pool:
            recs = list(pool.map(one, range(n)))
        out[f"concurrency_{n}"] = {
            "statuses": sorted({r.get("status", "?") for r in recs}),
            "http": sorted({r.get("http_status") for r in recs if r.get("http_status")}),
            "latency_s": [r.get("latency_s") for r in recs],
            "wall_s": round(time.monotonic() - started, 3),
        }
    return out


def run(
    p: Prober, only: Iterable[str] = PROBES, frames: list[bytes] | None = None
) -> dict[str, Any]:
    frames = frames or reference_frames()
    steps: dict[str, Callable[[], dict[str, Any]]] = {
        "DP1": lambda: dp1(p, frames),
        "DP2": lambda: dp2_dp3(p),
        "DP3": lambda: {"output": dp3_output(p), "passback": dp3_passback(p)},
        "DP4": lambda: dp4(p, frames),
        "DP5": lambda: dp5(p, frames),
        "DP6": lambda: dp6(p),
    }
    findings: dict[str, Any] = {}
    for name in PROBES:
        if name in only:
            findings[name] = steps[name]()
    served = sorted({r["served_model"] for r in p.records if r.get("served_model")})
    return {
        "schema_version": "1.0",
        "probe_set": "deepseek-probes-v1",
        "model": MODEL,
        "endpoint": BASE_URL,
        "started_at": None,
        "budget_usd": p.budget.cap_usd,
        "spent_usd": round(p.budget.spent_usd, 6),
        "spent_upper_usd": round(p.budget.spent_upper_usd, 6),
        "price_table_sha256": p.budget.prices.table_sha256,
        "rates_usd_per_mtok": {
            "input_cache_miss": p.budget.prices.input_usd_per_mtok,
            "input_cache_hit": p.budget.prices.cache_read_usd_per_mtok,
            "output": p.budget.prices.output_usd_per_mtok,
        },
        "served_models": served,
        "calls": len(p.records),
        "dry_run": p.dry_run,
        "findings": findings,
        "records": p.records,
    }


def make_client() -> Any:
    import anthropic

    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise SystemExit("DEEPSEEK_API_KEY is not set (run with uv run --env-file <repo>/.env)")
    return anthropic.Anthropic(api_key=key, base_url=BASE_URL, max_retries=0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--budget-usd", type=float, required=True, help="hard spend cap")
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--only", default=",".join(PROBES), help="comma-separated probe ids")
    parser.add_argument("--dry-run", action="store_true", help="build requests, send nothing")
    args = parser.parse_args(argv)
    if args.budget_usd <= 0:
        parser.error("--budget-usd must be positive")
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    unknown = sorted(set(only) - set(PROBES))
    if unknown:
        parser.error(f"unknown probes {unknown}")
    budget = Budget(args.budget_usd, load_prices())
    client = None if args.dry_run else make_client()
    prober = Prober(client, budget, dry_run=args.dry_run)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    report = run(prober, only)
    report["started_at"] = started
    report["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "probes.json").write_bytes(
        json.dumps(json.loads(canonical_json_bytes(report)), indent=2, sort_keys=True).encode()
        + b"\n"
    )
    print(
        json.dumps(
            {
                "calls": report["calls"],
                "spent_usd": report["spent_usd"],
                "spent_upper_usd": report["spent_upper_usd"],
                "served_models": report["served_models"],
                "out": str(args.out / "probes.json"),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
