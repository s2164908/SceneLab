"""T08: model gateway accounting, idempotency, repair and bounds (mock provider only)."""

from __future__ import annotations

import json
import threading
import time
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from scenelab.contracts.agents import MAX_OUTPUT_TOKENS, AgentRole, ModelPort
from scenelab.contracts.errors import (
    BudgetExhaustedError,
    ErrorCode,
    ModelSchemaInvalidError,
    SceneLabError,
)
from scenelab.contracts.runs import InvocationStatus
from scenelab.models.adapters import MockAdapter, ProviderIndeterminate, ProviderRejected
from scenelab.models.gateway import (
    ModelGateway,
    build_gateway,
    extract_json_object,
    frame_label,
    png_dimensions,
)
from scenelab.models.ledger import InMemoryInvocationLedger
from tests.agents.conftest import NOW, critique_json, make_context, make_frame, png_bytes

ROLE = AgentRole.VISION_CRITIC


def gateway(
    lock, *, limit="10", adapter=None, **kw
) -> tuple[ModelGateway, MockAdapter, InMemoryInvocationLedger]:
    adapter = adapter or MockAdapter()
    ledger = InMemoryInvocationLedger(limit, clock=lambda: NOW)
    gw = ModelGateway(
        lock,
        ledger,
        {"mock": adapter},
        clock=lambda: NOW,
        sleep=kw.pop("sleep", lambda s: None),
        **kw,
    )
    return gw, adapter, ledger


PAYLOAD = {"system": "You are a critic.", "input": {"task": "inspect"}}


def good(adapter_text=None, **kw):
    return MockAdapter.ok(adapter_text or critique_json(uuid4()), **kw)


def test_gateway_is_a_model_port(mock_lock):
    gw, _, _ = gateway(mock_lock)
    assert isinstance(gw, ModelPort)


def test_success_records_usage_cost_and_provenance(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(good(input_tokens=1000, output_tokens=200))
    ctx = make_context(ROLE, "k1")
    resp = gw.generate_text(ROLE, PAYLOAD, ctx)
    assert resp.model_id == "mock-model-v1" and resp.output["decision"] == "pass"
    expected = mock_lock.cost_usd("mock-model-v1", 1000, 200)
    assert resp.actual_cost_usd == pytest.approx(float(expected))
    rec = ledger.lookup(ctx.run_id, "k1")
    assert rec.status == InvocationStatus.SUCCEEDED and rec.actual_usd == expected
    assert ledger.spent == expected and ledger.reserved == 0
    assert rec.input_tokens == 1000 and rec.output_tokens == 200 and len(rec.prompt_hash) == 64
    req = adapter.requests[0]
    assert req.model_id == "mock-model-v1" and req.max_output_tokens == MAX_OUTPUT_TOKENS[ROLE]
    assert "JSON Schema" in req.system and req.system.startswith("You are a critic.")
    assert req.temperature is None and req.effort is None  # nothing is sent that the model rejects


def test_model_outside_the_approved_ids_is_denied_and_nothing_is_called(mock_lock):
    adapter = MockAdapter()
    _gw, _, ledger = gateway(mock_lock, adapter=adapter)
    unapproved = [
        m.model_copy(update={"approved": False}) if m.model_id == "mock-model-v1" else m
        for m in mock_lock.models
    ]
    broken = mock_lock.model_copy(update={"models": unapproved})
    gw2 = ModelGateway(broken, ledger, {"mock": adapter}, clock=lambda: NOW)
    with pytest.raises(SceneLabError) as exc:
        gw2.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    assert exc.value.code == ErrorCode.POLICY_DENIED
    assert adapter.requests == [] and ledger.records() == []
    # a provider that answers with a different model than the locked one is rejected as well
    gw3, ad3, led3 = gateway(mock_lock)
    ad3.script(good(served_model="some-other-model"))
    with pytest.raises(SceneLabError) as exc3:
        gw3.generate_text(ROLE, PAYLOAD, make_context(ROLE, "k"))
    assert exc3.value.code == ErrorCode.POLICY_DENIED
    assert (
        led3.records()[0].status == InvocationStatus.FAILED and led3.spent > 0
    )  # the call happened


def test_served_model_with_a_dated_suffix_of_the_locked_id_is_accepted(mock_lock):
    gw, adapter, _ = gateway(mock_lock)
    adapter.script(good(served_model="mock-model-v1-20261001"))
    assert gw.generate_text(ROLE, PAYLOAD, make_context(ROLE)).model_id == "mock-model-v1"


def test_insufficient_reservation_makes_no_provider_call(mock_lock):
    gw, adapter, ledger = gateway(mock_lock, limit="0.000001")
    with pytest.raises(BudgetExhaustedError) as exc:
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    assert exc.value.cap == "inference_usd" and exc.value.code == ErrorCode.BUDGET_EXHAUSTED
    assert adapter.requests == [] and ledger.spent == 0 and ledger.reserved == 0


def test_two_calls_cannot_both_reserve_the_last_of_the_budget(mock_lock):
    probe, _, _ = gateway(mock_lock)
    quote = probe.quote_call(ROLE, PAYLOAD, make_context(ROLE))
    limit = Decimal(str(quote.cost_upper_bound_usd)) * Decimal(
        "1.5"
    )  # room for one reservation, not two
    gw, adapter, _ledger = gateway(mock_lock, limit=str(limit))
    release, entered = threading.Event(), threading.Event()

    def slow(req):
        entered.set()
        release.wait(5)
        return good()

    adapter.default(slow)
    results: list[object] = []

    def call(key):
        try:
            results.append(gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, key)))
        except BudgetExhaustedError as exc:
            results.append(exc)

    first = threading.Thread(target=call, args=("a",))
    first.start()
    assert entered.wait(5)
    call("b")  # the first reservation is still outstanding
    release.set()
    first.join(5)
    assert sum(isinstance(r, BudgetExhaustedError) for r in results) == 1
    assert len(adapter.requests) == 1


def test_timeout_consumes_the_reservation_conservatively_and_is_never_resent(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(ProviderIndeterminate("timed out", kind="timeout"))
    ctx = make_context(ROLE, "k-timeout")
    with pytest.raises(SceneLabError) as exc:
        gw.generate_text(ROLE, PAYLOAD, ctx)
    assert exc.value.code == ErrorCode.MODEL_PROVIDER_ERROR and exc.value.retryable is False
    rec = ledger.lookup(ctx.run_id, "k-timeout")
    assert rec.status == InvocationStatus.INDETERMINATE
    assert (
        rec.actual_usd == rec.reserved_usd > 0
        and ledger.spent == rec.reserved_usd
        and ledger.reserved == 0
    )
    # the same key is not resent automatically, even though the adapter could now answer
    adapter.script(good())
    with pytest.raises(SceneLabError, match="not resent"):
        gw.generate_text(ROLE, PAYLOAD, ctx)
    assert len(adapter.requests) == 1
    # a deliberately new attempt has its own key and reservation
    resp = gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, "k-new", run_id=ctx.run_id))
    assert resp.output["decision"] == "pass" and len(adapter.requests) == 2


def test_malformed_output_gets_exactly_one_repair(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    ctx = make_context(ROLE, "k-repair")
    adapter.script(
        MockAdapter.ok("this is not json", input_tokens=500, output_tokens=40),
        good(input_tokens=700, output_tokens=80),
    )
    resp = gw.generate_text(ROLE, PAYLOAD, ctx)
    assert len(adapter.requests) == 2
    repair = adapter.requests[1].repair
    assert repair is not None and repair.assistant_text == "this is not json"
    assert "not valid" in repair.instruction and "JSON" in repair.instruction
    assert resp.input_tokens == 1200 and resp.output_tokens == 120
    assert resp.actual_cost_usd == pytest.approx(
        float(
            mock_lock.cost_usd("mock-model-v1", 500, 40)
            + mock_lock.cost_usd("mock-model-v1", 700, 80)
        )
    )
    assert ledger.lookup(ctx.run_id, "k-repair").status == InvocationStatus.SUCCEEDED


def test_second_malformed_output_is_a_structured_failure_that_keeps_the_usage(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(
        MockAdapter.ok(
            json.dumps({"decision": "pass", "scores": {"vibes": 9}}),
            input_tokens=500,
            output_tokens=40,
        ),
        MockAdapter.ok("{still wrong", input_tokens=700, output_tokens=60),
    )
    ctx = make_context(ROLE, "k-bad")
    with pytest.raises(ModelSchemaInvalidError) as exc:
        gw.generate_text(ROLE, PAYLOAD, ctx)
    assert exc.value.code == ErrorCode.MODEL_SCHEMA_INVALID
    assert len(adapter.requests) == 2  # exactly one repair, never a third call
    rec = ledger.lookup(ctx.run_id, "k-bad")
    assert rec.status == InvocationStatus.FAILED and rec.error_code == "MODEL_SCHEMA_INVALID"
    assert rec.actual_usd == mock_lock.cost_usd("mock-model-v1", 500, 40) + mock_lock.cost_usd(
        "mock-model-v1", 700, 60
    )
    assert (
        ledger.reserved == 0 and ledger.spent == rec.actual_usd
    )  # unusable output is never refunded
    with pytest.raises(
        SceneLabError, match="new idempotency key"
    ):  # and the failed key is not retried
        gw.generate_text(ROLE, PAYLOAD, ctx)
    assert len(adapter.requests) == 2


def test_duplicate_idempotency_key_reuses_the_stored_response(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(good())
    ctx = make_context(ROLE, "k-dup")
    first = gw.generate_text(ROLE, PAYLOAD, ctx)
    spent = ledger.spent
    for _ in range(3):
        again = gw.generate_text(ROLE, PAYLOAD, ctx)
        assert again == first
    assert len(adapter.requests) == 1 and ledger.spent == spent  # no second call, no second charge


def test_missing_usage_is_charged_at_the_call_upper_bound(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(good(input_tokens=None, output_tokens=None))
    ctx = make_context(ROLE, "k-nousage")
    quote = gw.quote_call(ROLE, PAYLOAD, ctx)
    resp = gw.generate_text(ROLE, PAYLOAD, ctx)
    upper = mock_lock.cost_usd(
        "mock-model-v1", quote.input_tokens_upper_bound, quote.max_output_tokens
    )
    assert ledger.spent == upper and resp.input_tokens is None and resp.output_tokens is None
    assert (
        upper < ledger.lookup(ctx.run_id, "k-nousage").reserved_usd
    )  # the repair share is not charged


def test_capacity_rejections_are_retried_within_the_same_reservation(mock_lock):
    sleeps: list[float] = []
    gw, adapter, ledger = gateway(mock_lock, sleep=sleeps.append)
    adapter.script(
        ProviderRejected("busy", status=429, retryable=True, retry_after=3),
        ProviderRejected("busy", status=529, retryable=True),
        good(),
    )
    resp = gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, "k-429"))
    assert resp.output["decision"] == "pass" and len(adapter.requests) == 3
    assert sleeps[0] == 3 and len(sleeps) == 2
    assert len(ledger.records()) == 1  # one reservation for all attempts


def test_capacity_retries_are_bounded(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.default(ProviderRejected("busy", status=429, retryable=True))
    with pytest.raises(SceneLabError) as exc:
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, "k-busy"))
    assert exc.value.code == ErrorCode.MODEL_PROVIDER_ERROR and exc.value.retryable is True
    assert len(adapter.requests) == 3 and ledger.spent == 0  # never processed, so never charged


def test_a_rejected_request_is_not_charged_and_not_retried(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(ProviderRejected("401 invalid credential", status=401))
    with pytest.raises(SceneLabError):
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, "k-auth"))
    assert len(adapter.requests) == 1 and ledger.spent == 0 and ledger.reserved == 0


def test_a_refusal_is_a_processed_failure_with_usage(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    adapter.script(MockAdapter.ok("", input_tokens=300, output_tokens=5, stop_reason="refusal"))
    with pytest.raises(SceneLabError, match="declined"):
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, "k-refuse"))
    assert ledger.spent == mock_lock.cost_usd("mock-model-v1", 300, 5)


def test_deadline_in_the_past_makes_no_call(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    with pytest.raises(BudgetExhaustedError) as exc:
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, deadline_s=-10))
    assert exc.value.cap == "wall_time_s" and adapter.requests == [] and ledger.records() == []


def test_request_timeout_is_deadline_aware(mock_lock):
    gw, adapter, _ = gateway(mock_lock)
    adapter.script(good())
    gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, deadline_s=40))
    assert adapter.requests[0].timeout_s == pytest.approx(40.0)
    adapter.script(good())
    gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, deadline_s=3600))
    assert adapter.requests[1].timeout_s == 120.0


def test_concurrency_is_limited_to_two_calls(mock_lock):
    gw, adapter, _ = gateway(mock_lock, max_concurrency=2)
    state = {"now": 0, "max": 0}
    lock = threading.Lock()

    def slow(req):
        with lock:
            state["now"] += 1
            state["max"] = max(state["max"], state["now"])
        time.sleep(0.05)
        with lock:
            state["now"] -= 1
        return good()

    adapter.default(slow)
    threads = [
        threading.Thread(
            target=lambda i=i: gw.generate_text(ROLE, PAYLOAD, make_context(ROLE, f"c{i}"))
        )
        for i in range(6)
    ]
    [t.start() for t in threads]
    [t.join(10) for t in threads]
    assert state["max"] == 2 and len(adapter.requests) == 6


def test_reserved_but_unsent_invocations_resume_without_a_second_reservation(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    ctx = make_context(ROLE, "k-resume")
    quote = gw.quote_call(ROLE, PAYLOAD, ctx)
    ledger.reserve(
        ctx, quote, input_hash="h" * 64, prompt_hash="p" * 64
    )  # process died before sending
    adapter.script(good())
    assert gw.generate_text(ROLE, PAYLOAD, ctx).output["decision"] == "pass"
    assert len(ledger.records()) == 1 and len(adapter.requests) == 1


# --- quotes: bounds, images, repair share -------------------------------------------------------------
def test_quote_includes_the_repair_call_and_is_deterministic(mock_lock):
    gw, _, _ = gateway(mock_lock)
    ctx = make_context(ROLE, "q")
    q1, q2 = gw.quote_call(ROLE, PAYLOAD, ctx), gw.quote_call(ROLE, PAYLOAD, ctx)
    assert q1.cost_upper_bound_usd == q2.cost_upper_bound_usd and q1.repair_attempts == 1
    first = mock_lock.cost_usd("mock-model-v1", q1.input_tokens_upper_bound, q1.max_output_tokens)
    second = mock_lock.cost_usd(
        "mock-model-v1",
        q1.input_tokens_upper_bound + q1.max_output_tokens + mock_lock.repair_instruction_tokens,
        q1.max_output_tokens,
    )
    # the reservation covers the initial call AND the repair call, which re-sends the input plus
    # the previous reply and the repair instruction
    assert Decimal(str(q1.cost_upper_bound_usd)) == first + second > first * 2
    assert q1.price_table_sha256 == mock_lock.table_sha256
    assert q1.expires_at == NOW + timedelta(seconds=300)


def test_images_are_billed_and_unsupported_ones_rejected_before_reservation(mock_lock):
    gw, adapter, ledger = gateway(mock_lock)
    vctx = make_context(AgentRole.VISION_CRITIC)
    base = gw.quote_call(AgentRole.VISION_CRITIC, PAYLOAD, vctx)
    frames = [make_frame(f"chase@t{t}") for t in (0, 10, 20)]
    with_images = gw.quote_call(AgentRole.VISION_CRITIC, PAYLOAD, vctx, frames)
    labels = sum(
        mock_lock.text_tokens_upper_bound(f"Image: {frame_label(frame)}") for frame in frames
    )
    assert with_images.input_tokens_upper_bound - base.input_tokens_upper_bound == 3 * 1659 + labels
    with pytest.raises(SceneLabError) as exc:  # beyond the locked billing rule
        gw.quote_call(AgentRole.VISION_CRITIC, PAYLOAD, vctx, [make_frame(width=4000, height=3000)])
    assert exc.value.code == ErrorCode.POLICY_DENIED
    with pytest.raises(SceneLabError):  # a role that cannot see images
        gw.quote_call(AgentRole.PLANNER, PAYLOAD, make_context(AgentRole.PLANNER), frames)
    with pytest.raises(SceneLabError):  # too many images
        gw.quote_call(AgentRole.VISION_CRITIC, PAYLOAD, vctx, [make_frame()] * 19)
    with pytest.raises(SceneLabError):
        gw.generate_vision(AgentRole.VISION_CRITIC, PAYLOAD, [], vctx)
    assert adapter.requests == [] and ledger.records() == []
    with pytest.raises(SceneLabError):
        png_dimensions(b"not a png at all, definitely")


def test_vision_call_sends_the_frames_in_order(mock_lock):
    gw, adapter, _ = gateway(mock_lock)
    adapter.script(good())
    frames = [make_frame("chase@t0", color=(1, 1, 1)), make_frame("chase@t10", color=(9, 9, 9))]
    gw.generate_vision(
        AgentRole.VISION_CRITIC, PAYLOAD, frames, make_context(AgentRole.VISION_CRITIC)
    )
    assert [i.data for i in adapter.requests[0].images] == [f.rgb_png for f in frames]
    # Every image is named, so the model never has to infer which frame it is looking at.
    assert [i.label for i in adapter.requests[0].images] == [frame_label(f) for f in frames]
    assert adapter.requests[0].images[0].label.startswith("chase@t0 (camera ")


def test_role_output_limits_and_input_limits_are_enforced(mock_lock):
    gw, adapter, _ = gateway(mock_lock)
    # DEC-43: Claude Haiku 5.5's adaptive thinking counts toward the cap, so every role gets 16384
    # (the DeepSeek-calibrated caps of DEC-3, T13 and T18 stay in the pinned models_v1 lock).
    assert set(MAX_OUTPUT_TOKENS.values()) == {16384} and set(MAX_OUTPUT_TOKENS) == set(AgentRole)
    ctx = make_context(AgentRole.RANKER)
    over = ctx.model_copy(update={"max_output_tokens": 16385})
    with pytest.raises(SceneLabError) as exc:
        gw.quote_call(AgentRole.RANKER, PAYLOAD, over)
    assert exc.value.code == ErrorCode.POLICY_DENIED
    with pytest.raises(SceneLabError, match="role"):  # a context minted for another role
        gw.quote_call(AgentRole.PLANNER, PAYLOAD, ctx)
    huge = {"system": "s", "input": {"blob": "x" * 2_000_000}}
    with pytest.raises(SceneLabError) as exc2:  # unbounded input is rejected before reservation
        gw.quote_call(AgentRole.RANKER, huge, ctx)
    assert exc2.value.code == ErrorCode.POLICY_DENIED and adapter.requests == []
    with pytest.raises(SceneLabError):
        gw.quote_call(AgentRole.RANKER, {"input": {}}, ctx)  # no rendered system prompt
    with pytest.raises(SceneLabError):
        gw.quote_call(AgentRole.RANKER, {"system": "s", "input": {"x": float("nan")}}, ctx)


# --- live safety ---------------------------------------------------------------------------------------------
def test_unverified_price_table_blocks_live_providers_before_any_reservation(real_lock):
    unverified = real_lock.model_copy(
        update={
            "price_source": real_lock.price_source.model_copy(
                update={"verified_by_operator": False}
            )
        }
    )
    adapter = MockAdapter()
    adapter.provider = "anthropic"  # stands in for the real adapter; must never be called
    ledger = InMemoryInvocationLedger("10")
    gw = ModelGateway(unverified, ledger, {"anthropic": adapter}, clock=lambda: NOW)
    with pytest.raises(SceneLabError) as exc:
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    assert exc.value.code == ErrorCode.POLICY_DENIED and "verified" in exc.value.message
    assert adapter.requests == [] and ledger.records() == []
    with pytest.raises(SceneLabError):
        build_gateway(unverified, ledger, live=True)
    # once the operator-verified table is in place the same shapes wire up (no network here)
    build_gateway(real_lock, ledger, live=True)


def test_effort_and_temperature_follow_the_locked_role_config(real_lock):
    adapter = MockAdapter()
    adapter.provider = "anthropic"
    adapter.script(good())
    gw = ModelGateway(
        real_lock, InMemoryInvocationLedger("10"), {"anthropic": adapter}, clock=lambda: NOW
    )
    gw.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    req = adapter.requests[0]
    # The locked role table decides: every role runs on Claude Haiku 5.5 at effort=high (DEC-43).
    assert req.model_id == "claude-haiku-5-5" and req.effort == "high" and req.temperature is None


def test_error_text_is_redacted(mock_lock):
    gw, adapter, _ = gateway(mock_lock)
    adapter.script(
        ProviderRejected(
            "auth failed for sk-ant-api03-SECRETSECRETSECRET and Bearer abcdefgh12345678",
            status=401,
        )
    )
    with pytest.raises(SceneLabError) as exc:
        gw.generate_text(ROLE, PAYLOAD, make_context(ROLE))
    assert "SECRET" not in exc.value.message and "abcdefgh12345678" not in exc.value.message


# --- parsing ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        '{"a": 1}',
        '```json\n{"a": 1}\n```',
        'Sure! Here you go:\n{"a": 1}\nHope that helps.',
        '```\n{"a": 1}\n```',
    ],
)
def test_extract_json_object_tolerates_fences_and_prose(text):
    assert extract_json_object(text) == {"a": 1}


@pytest.mark.parametrize(
    "text", ["", "no json", "[1, 2]", '{"a": NaN}', '{"a": 1, "a": 2}', '{"a": ']
)
def test_extract_json_object_rejects_non_objects_nan_and_duplicates(text):
    with pytest.raises(ValueError):
        extract_json_object(text)


def test_png_dimensions_reads_the_header():
    assert png_dimensions(png_bytes(640, 360)) == (640, 360)
