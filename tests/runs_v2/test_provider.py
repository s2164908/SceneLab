"""The stage 3 roles' provider call, offline (MockAdapter): request mapping, pricing at the locked
rates, retries only on capacity rejections, worst-case charges for indeterminate requests, the call
log, the monthly spend guard, and an MA critique through it."""

from __future__ import annotations

import base64
import json
import uuid
from decimal import Decimal
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from scenelab.models.adapters import (
    AnthropicAdapter,
    MockAdapter,
    ProviderIndeterminate,
    ProviderRejected,
)
from scenelab.models.monthly_budget import MonthlySpendGuard
from scenelab.models.stage3_lock import call_cost_usd, load_stage3_lock, worst_case_usd
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles, RoleCall
from scenelab.runs_v2.provider import (
    MAX_RETRIES,
    ProviderAborted,
    ProviderModelCall,
    jsonl_sink,
    locked_model_call,
    prompt_token_bound,
    to_request,
)
from scenelab.runs_v2.scheduler import Candidate
from tests.runs_v2.support import fake_report
from tests.runs_v2.test_ma_roles import BASE, CAT, GOAL
from tests.runs_v2.test_single_agent import FakeEvidence

MODEL = load_stage3_lock().model("claude-haiku-5-5")
PNG = b"\x89PNG\r\n\x1a\nfake"


def image_block() -> dict[str, object]:
    data = base64.standard_b64encode(PNG).decode("ascii")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}


def role_call(**kw: object) -> RoleCall:
    blocks = [
        {"type": "text", "text": '{"task": "t"}'},
        {"type": "text", "text": 'Image: chase_t6.2 {"luminance": 0.4}'},
        image_block(),
        {"type": "text", "text": '{"candidate_id": "x"}'},
    ]
    args: dict[str, object] = {
        "role": "functional_critic",
        "prompt_sha256": "a" * 64,
        "system": "sys",
        "blocks": blocks,
        "effort": "high",
        "max_output_tokens": 4096,
    }
    args.update(kw)
    return RoleCall(**args)  # type: ignore[arg-type]


def provider(adapter: MockAdapter, **kw: object) -> tuple[ProviderModelCall, list[float]]:
    waits: list[float] = []
    return ProviderModelCall(adapter, MODEL, sleep=waits.append, **kw), waits  # type: ignore[arg-type]


def test_a_role_call_becomes_one_request_with_labelled_images() -> None:
    req = to_request(role_call(), "claude-haiku-5-5")
    assert req.system == "sys" and req.effort == "high" and req.max_output_tokens == 4096
    assert req.user_text == '{"task": "t"}\n\n{"candidate_id": "x"}'
    assert len(req.images) == 1 and req.images[0].data == PNG
    assert req.images[0].label == 'chase_t6.2 {"luminance": 0.4}'
    # A label with no image after it stays text.
    orphan = role_call(blocks=[{"type": "text", "text": "Image: lost"}])
    assert to_request(orphan, "m").user_text == "Image: lost" and not to_request(orphan, "m").images


def test_a_processed_call_is_priced_at_the_locked_rates() -> None:
    adapter = MockAdapter(served_model="claude-haiku-5-5").default(
        MockAdapter.ok('{"ok": 1}', input_tokens=12_000, output_tokens=900)
    )
    call, waits = provider(adapter)
    text, cost = call(role_call())
    expected = call_cost_usd(MODEL, input_tokens=12_000, output_tokens=900)
    assert text == '{"ok": 1}' and cost.usd == expected and cost.calls == 1
    assert (cost.input_tokens, cost.output_tokens) == (12_000, 900) and not waits
    rec = call.records[0]
    assert rec.outcome == "ok" and rec.served_model == "claude-haiku-5-5" and rec.usage_known
    assert rec.request_id == "mock-request" and rec.usd == str(expected)


def test_capacity_rejections_are_retried_twice_then_cost_nothing() -> None:
    busy = ProviderRejected("busy", status=429, retryable=True, retry_after=3.0)
    adapter = MockAdapter().script(busy, MockAdapter.ok("{}"))
    call, waits = provider(adapter)
    assert call(role_call())[0] == "{}" and waits == [3.0] and call.records[0].attempts == 2
    adapter = MockAdapter().default(ProviderRejected("busy", status=529, retryable=True))
    call, waits = provider(adapter)
    text, cost = call(role_call())
    assert text == "" and cost.calls == 1 and cost.usd == 0
    assert len(adapter.requests) == MAX_RETRIES + 1 and waits == [2.0, 4.0]
    assert call.records[0].outcome == "rejected"


def test_a_definite_rejection_is_not_retried() -> None:
    adapter = MockAdapter().default(ProviderRejected("bad request", status=400))
    call, waits = provider(adapter)
    text, cost = call(role_call())
    assert text == "" and (cost.calls, cost.usd) == (1, 0) and len(adapter.requests) == 1
    assert not waits and call.records[0].attempts == 1


def test_an_indeterminate_request_is_charged_its_worst_case_and_never_resent() -> None:
    adapter = MockAdapter().default(ProviderIndeterminate("timed out", kind="timeout"))
    call, waits = provider(adapter)
    text, cost = call(role_call())
    bound = prompt_token_bound(to_request(role_call(), MODEL.model_id))
    assert text == "" and len(adapter.requests) == 1 and not waits
    assert cost.usd == worst_case_usd(MODEL, prompt_tokens=bound, max_output_tokens=4096) > 0
    assert call.records[0].outcome == "indeterminate" and not call.records[0].usage_known


def test_missing_usage_is_charged_its_worst_case() -> None:
    adapter = MockAdapter().default(MockAdapter.ok("{}", input_tokens=None, output_tokens=None))
    call, _ = provider(adapter)
    _, cost = call(role_call())
    assert cost.usd > call_cost_usd(MODEL, input_tokens=1000, output_tokens=100)
    assert not call.records[0].usage_known


def test_a_refusal_is_processed_and_recorded() -> None:
    adapter = MockAdapter().default(MockAdapter.ok("no", stop_reason="refusal"))
    call, _ = provider(adapter)
    assert call(role_call())[0] == "no" and call.records[0].outcome == "refused"


def test_the_output_cap_must_fit_the_model() -> None:
    call, _ = provider(MockAdapter().default(MockAdapter.ok("{}")))
    with pytest.raises(ValueError, match="output tokens"):
        call(role_call(max_output_tokens=MODEL.max_output_tokens + 1))


def test_every_call_is_logged_as_one_json_line(tmp_path: Path) -> None:
    log = tmp_path / "calls.jsonl"
    adapter = MockAdapter().script(
        MockAdapter.ok("{}"), ProviderRejected("bad", status=400), MockAdapter.ok("{}")
    )
    call, _ = provider(adapter, sink=jsonl_sink(log))
    for _ in range(3):
        call(role_call())
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [r["outcome"] for r in rows] == ["ok", "rejected", "ok"]
    assert [r["seq"] for r in rows] == [0, 1, 2] and all(
        r["role"] == "functional_critic" for r in rows
    )
    assert "bad" in rows[1]["error"]


def test_each_processed_reply_reaches_the_io_log() -> None:
    """06 §14: the run bundle keeps per-call model I/O; the request is pinned by its hash."""
    log: list[dict[str, Any]] = []
    call, _ = provider(MockAdapter().default(MockAdapter.ok('{"x": 1}')))
    call.io_sink = log.append
    call(role_call())
    assert len(log) == 1 and log[0]["output"] == '{"x": 1}'
    assert log[0]["request_sha256"] == call.records[0].request_sha256 and log[0]["blocks"]


def test_a_failing_call_log_keeps_the_spent_calls_cost() -> None:
    """A full disk under the call log must not lose a spent call's cost (HANDOFF section 7): the
    cost still returns, and the failure is kept for the run's summary."""

    def full_disk(record: object) -> None:
        raise OSError(28, "No space left on device")

    call, _ = provider(MockAdapter().default(MockAdapter.ok("{}")), sink=full_disk)
    _, cost = call(role_call())
    assert cost.calls == 1 and cost.usd > 0
    assert len(call.records) == 1 and "No space left" in call.sink_failures[0]


@pytest.mark.parametrize("status", [401, 402, 403])
def test_a_credential_or_balance_rejection_aborts_instead_of_returning_an_empty_reply(
    status: int, tmp_path: Path
) -> None:
    """An empty reply would look like a model failure (no candidates, a DVC of 0); a bad key must
    stop the campaign.  The rejection is still logged."""
    log = tmp_path / "calls.jsonl"
    call, _ = provider(
        MockAdapter().default(ProviderRejected("nope", status=status)), sink=jsonl_sink(log)
    )
    with pytest.raises(ProviderAborted):
        call(role_call())
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [r["outcome"] for r in rows] == ["rejected"] and rows[0]["usd"] == "0"


def test_an_ma_critique_runs_through_the_provider_call() -> None:
    cid = uuid.uuid4()
    reply = {
        "candidate_id": str(cid),
        "findings": [
            {
                "finding_id": "f1",
                "gate": "H.dyn_stuck",
                "claim": "the cart parks across the hall",
                "severity": "blocking",
                "evidence_ids": ["gate:H.dyn_stuck"],
                "pointer_hints": ["/objects/cart_01/nav/role"],
                "depends_on": ["/objects/cart_01/nav"],
            }
        ],
        "evidence_sufficiency": "sufficient",
    }
    adapter = MockAdapter().default(
        MockAdapter.ok(
            "```json\n" + json.dumps(reply) + "\n```", input_tokens=5000, output_tokens=400
        )
    )
    call, _ = provider(adapter)
    ticks = count()
    budget = Budget(caps_for("MA"), clock=lambda: float(next(ticks)))
    roles = MARoles(
        call=call,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell="MA",
        budget=budget,
        evidence=FakeEvidence(),
        vision=False,
    )
    cand = Candidate(cid, BASE, BASE.sha256(), cid, None, "root", 0, report=fake_report(BASE, cid))
    cost = roles.critique([cand])
    assert [f.severity for f in roles.findings[cid]] == ["blocking"]
    assert cost.calls == 1 and cost.usd == call_cost_usd(
        MODEL, input_tokens=5000, output_tokens=400
    )
    sent = adapter.requests[0]
    assert (
        sent.model_id == "claude-haiku-5-5"
        and sent.effort == "high"
        and sent.max_output_tokens == 16384  # ROLE_LIMITS on Claude Haiku 5.5 (DEC-43)
    )
    assert sent.images and all(img.label for img in sent.images)  # violation-time frames, labelled
    assert Decimal(call.records[0].usd) == cost.usd


def test_the_monthly_guard_reserves_each_call_and_settles_its_cost(tmp_path: Path) -> None:
    guard = MonthlySpendGuard(tmp_path / "spend.jsonl", Decimal("100"))
    adapter = MockAdapter().script(
        MockAdapter.ok("{}", input_tokens=12_000, output_tokens=900),
        ProviderIndeterminate("timed out", kind="timeout"),
        ProviderRejected("bad request", status=400),
    )
    call, _ = provider(adapter, guard=guard)
    costs = [call(role_call())[1].usd for _ in range(3)]
    assert costs[2] == 0 and guard.month_to_date() == sum(costs)


def test_a_month_without_room_aborts_before_any_request(tmp_path: Path) -> None:
    guard = MonthlySpendGuard(tmp_path / "spend.jsonl", Decimal("0.001"))
    adapter = MockAdapter().default(MockAdapter.ok("{}"))
    call, _ = provider(adapter, guard=guard)
    with pytest.raises(ProviderAborted, match="monthly API budget"):
        call(role_call())
    assert adapter.requests == [] and guard.month_to_date() == 0


def test_a_credential_rejection_releases_its_monthly_reservation(tmp_path: Path) -> None:
    guard = MonthlySpendGuard(tmp_path / "spend.jsonl", Decimal("100"))
    call, _ = provider(MockAdapter().default(ProviderRejected("nope", status=401)), guard=guard)
    with pytest.raises(ProviderAborted):
        call(role_call())
    assert guard.month_to_date() == 0


def test_the_locked_model_call_is_claude_haiku_behind_the_guard() -> None:
    call = locked_model_call()
    assert call.model.model_id == "claude-haiku-5-5" and isinstance(call.adapter, AnthropicAdapter)
    assert call.guard is not None
    with pytest.raises(ValueError, match="not approved"):
        locked_model_call("deepseek-flash")
