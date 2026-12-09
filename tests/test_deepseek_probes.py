"""Offline tests of the S3-B04 probe script: the budget guard, the cost arithmetic, the request
sizes and the result shape.  No network call is made."""

from __future__ import annotations

import io
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image
from scripts.deepseek_probes import (
    BODY_LIMIT_BYTES,
    Budget,
    BudgetExceeded,
    Prices,
    Prober,
    load_prices,
    noise_png,
    reference_frames,
    run,
)

PRICES = Prices(0.30, 0.006, 1.20, "0" * 64)


def test_prices_come_from_the_pinned_models_lock() -> None:
    p = load_prices()
    assert (p.input_usd_per_mtok, p.cache_read_usd_per_mtok, p.output_usd_per_mtok) == (
        0.3,
        0.006,
        1.2,
    )


def test_budget_refuses_a_reservation_over_the_cap() -> None:
    b = Budget(0.01, PRICES)
    b.reserve(0.006)
    with pytest.raises(BudgetExceeded):
        b.reserve(0.005)
    b.settle(0.006, {"input_tokens": 1000, "output_tokens": 100})
    assert b.reserved_usd == pytest.approx(0.0)
    assert b.spent_usd == pytest.approx((1000 * 0.30 + 100 * 1.20) / 1e6)
    b.reserve(0.009)  # fits now that the settled call cost less than its reservation


def test_cache_hits_are_billed_at_the_cache_rate_and_bounded_at_the_miss_rate() -> None:
    b = Budget(1.0, PRICES)
    b.reserve(0.1)
    actual, upper = b.settle(
        0.1, {"input_tokens": 200, "cache_read_input_tokens": 10_000, "output_tokens": 50}
    )
    assert actual == pytest.approx((200 * 0.30 + 10_000 * 0.006 + 50 * 1.20) / 1e6)
    assert upper == pytest.approx((10_200 * 0.30 + 50 * 1.20) / 1e6)


def test_an_indeterminate_call_books_its_whole_reservation() -> None:
    b = Budget(1.0, PRICES)
    b.reserve(0.02)
    assert b.settle(0.02, None) == (0.02, 0.02)
    assert b.spent_upper_usd == pytest.approx(0.02)


def test_noise_frames_bracket_the_body_limit() -> None:
    size = len(noise_png(0))
    assert Image.open(io.BytesIO(noise_png(0))).size == (1280, 720)
    b64 = size * 4 / 3
    assert 12 * b64 < BODY_LIMIT_BYTES < 14 * b64


@pytest.mark.slow  # builds the 33 MB and 52 MB request bodies of DP4 (about 15 s)
def test_dry_run_builds_every_request_within_a_small_budget() -> None:
    prober = Prober(None, Budget(0.5, PRICES), dry_run=True)
    report = run(prober, frames=reference_frames())
    assert {r["status"] for r in report["records"]} == {"dry_run"}
    assert {r["probe"] for r in report["records"]} == {"DP1", "DP2", "DP3", "DP4", "DP5", "DP6"}
    assert sum(r["reserved_usd"] for r in report["records"]) < 0.5
    sizes = {r["label"]: r["body_bytes"] for r in report["records"]}
    assert sizes["12 noise frames"] < BODY_LIMIT_BYTES < sizes["14 noise frames"]
    assert report["spent_usd"] == 0


class _FakeRaw:
    def __init__(self, message: Any) -> None:
        self._message = message
        self.http_response = SimpleNamespace(status_code=200, headers={"x-request-id": "req-1"})

    def parse(self) -> Any:
        return self._message


class _FakeClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(with_raw_response=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> _FakeRaw:
        self.calls.append(kwargs)
        usage = SimpleNamespace(
            input_tokens=100,
            output_tokens=10,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        )
        content = [SimpleNamespace(type="text", text="OK")]
        return _FakeRaw(
            SimpleNamespace(
                usage=usage,
                content=content,
                model="deepseek-v4.1-flash",
                id="m1",
                stop_reason="end_turn",
            )
        )


def test_a_call_records_usage_cost_and_served_model() -> None:
    client = _FakeClient()
    prober = Prober(client, Budget(0.1, PRICES))
    rec, msg = prober.call("DP1", "text only", messages=[{"role": "user", "content": "hi"}])
    assert rec["status"] == "ok" and msg is not None
    assert rec["served_model"] == "deepseek-v4.1-flash"
    assert rec["cost_usd"] == pytest.approx((100 * 0.30 + 10 * 1.20) / 1e6)
    assert client.calls[0]["output_config"] == {"effort": "low"}
    assert "timeout" in client.calls[0]


def test_a_call_over_budget_is_never_sent() -> None:
    client = _FakeClient()
    prober = Prober(client, Budget(1e-6, PRICES))
    rec, msg = prober.call("DP1", "text only", messages=[{"role": "user", "content": "hi"}])
    assert rec["status"] == "skipped_budget" and msg is None
    assert client.calls == []
