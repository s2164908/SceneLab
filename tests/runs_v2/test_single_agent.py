"""S3-B15: the S*/S*-struct harness (tools, pushed critic bundle, overflow-only masking, 256k cap),
with a scripted model and the fake executor (no provider, no Unity)."""

from __future__ import annotations

import io
import json
import uuid
from decimal import Decimal
from itertools import count
from typing import Any
from uuid import UUID

import pytest
from PIL import Image

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.models.registry import load_models_lock
from scenelab.models.stage3_lock import load_stage3_lock
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.context import ContextManager, ContextOverflow
from scenelab.runs_v2.scheduler import Candidate
from scenelab.runs_v2.single_agent import (
    TOOL_NAMES,
    TOOLS,
    TurnResponse,
    Workspace,
    critic_bundle,
    run_single_agent,
)
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import fake_report

BASE = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
CAT = Catalogue.model_validate(load("catalogues/apartment_dev.json"))
GOAL = GoalSpec.model_validate(load("goals/apartment_canonical.json"))


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), (30, 60, 200)).save(buf, format="PNG")
    return buf.getvalue()


class FakeEvidence:
    def telemetry_summary(
        self, cid: UUID, columns: Any, window: Any, raw_rows: int
    ) -> dict[str, Any]:
        return {"robot_speed_m_s": {"min": 0.0, "max": 0.8}, "raw_rows": raw_rows}

    def frames(
        self, cid: UUID, cameras: Any, times: Any
    ) -> list[tuple[str, bytes, dict[str, Any]]]:
        return [(f"chase_t{t}", _png(), {"luminance": 0.4}) for t in (times or [0.0, 10.0, 20.0])]

    def mask_stats(self, cid: UUID, frame: str) -> dict[str, Any]:
        return {"frame": frame, "robot_pixels": 1234}

    def logs(self, cid: UUID, kind: str) -> str:
        return "x" * 100_000


def workspace(cell: str = "S*", **kw: Any) -> Workspace:
    ticks = count()
    ws = Workspace(
        cell=cell,  # type: ignore[arg-type]
        budget=Budget(caps_for(cell), clock=lambda: float(next(ticks))),  # type: ignore[arg-type]
        execute=lambda spec, cid: fake_report(spec, cid),
        catalogue=CAT,
        goal=GOAL,
        evidence=FakeEvidence(),
        **kw,
    )
    cid = uuid.uuid4()
    root = Candidate(cid, BASE, BASE.sha256(), cid, None, "root", 0, report=fake_report(BASE, cid))
    from scenelab.runs_v2.visibility import visible_report

    root.view = visible_report(root.report, cell)  # type: ignore[arg-type]
    ws.add_root(root)
    return ws


def root_id(ws: Workspace) -> str:
    return str(next(iter(ws.candidates)))


CARVE = [{"op": "replace", "path": "/objects/cart_01/nav/role", "value": "obstacle_carving"}]


# --- tools -----------------------------------------------------------------------------------------
def test_nine_tools_as_the_plan_names_them() -> None:
    assert TOOL_NAMES == (
        "list_candidates",
        "validate_patch",
        "submit_job",
        "read_gate_report",
        "read_telemetry_summary",
        "view_frames",
        "read_mask_stats",
        "read_logs",
        "submit_final",
    )
    assert all(t["input_schema"]["additionalProperties"] is False for t in TOOLS)


def test_the_workspace_validates_executes_and_accepts_only_passing_finals() -> None:
    ws = workspace()
    rid = root_id(ws)
    out, _ = ws.dispatch("submit_final", {"candidate_id": rid})
    assert json.loads(out[0]["text"])["accepted"] is False  # the root fails the dynamic gate
    out, cid = ws.dispatch("validate_patch", {"parent_id": rid, "ops": CARVE})
    child = json.loads(out[0]["text"])
    assert child["events"] == ["NAV_ROLE_CHANGED"] and cid == child["candidate_id"]
    out, _ = ws.dispatch("submit_job", {"candidate_id": cid})
    assert json.loads(out[0]["text"])["visible_valid"] is True
    out, _ = ws.dispatch("submit_job", {"candidate_id": cid})
    assert (
        "pending" in json.loads(out[0]["text"])["error"]
    )  # no second execution of the same candidate
    out, _ = ws.dispatch("submit_final", {"candidate_id": cid})
    assert json.loads(out[0]["text"])["accepted"] is True
    assert ws.final is not None and ws.budget.executions == 1


def test_rejections_are_typed_and_counted() -> None:
    ws = workspace()
    out, _ = ws.dispatch(
        "validate_patch",
        {"parent_id": root_id(ws), "ops": [{"op": "replace", "path": "/seed", "value": 3}]},
    )
    assert json.loads(out[0]["text"])["rejected"]["code"] == "ACCESS_DENIED"
    assert ws.rejections == 1


def test_on_track_g_a_root_is_a_scene_with_no_parent() -> None:
    """S* has no planner: on Track G it proposes roots through validate_patch's root form, checked
    as MA's planners' roots are (validate_root), so the nine tools stay nine."""
    ws = workspace(track="G")
    scene = BASE.model_dump(mode="json")
    scene["lighting"]["exposure"]["fixed_ev"] = 1.25
    blocks, cid = ws.dispatch("validate_patch", {"scene": scene})
    out = json.loads(blocks[0]["text"])
    root = ws.candidates[UUID(out["candidate_id"])]
    assert out["kind"] == "root" and cid == out["candidate_id"]
    assert root.parent_id is None and root.root_id == root.candidate_id
    assert root.candidate_id in ws.pending
    blocks, _ = ws.dispatch("validate_patch", {"scene": scene})
    assert json.loads(blocks[0]["text"])["rejected"]["code"] == "REPEAT"
    del scene["shell"]
    blocks, _ = ws.dispatch("validate_patch", {"scene": scene})
    assert json.loads(blocks[0]["text"])["rejected"]["code"] == "SPEC_INVALID"
    assert ws.rejections == 2 and [str(r.code) for r in ws.rejected] == ["REPEAT", "SPEC_INVALID"]


def test_on_track_r_there_are_no_roots_from_nothing() -> None:
    ws = workspace()
    scene = BASE.model_dump(mode="json")
    blocks, _ = ws.dispatch("validate_patch", {"scene": scene})
    assert "Track R" in json.loads(blocks[0]["text"])["error"]
    blocks, _ = ws.dispatch("validate_patch", {"scene": scene, "parent_id": root_id(ws)})
    assert "no parent_id" in json.loads(blocks[0]["text"])["error"]
    blocks, _ = ws.dispatch("validate_patch", {"ops": CARVE})
    assert "parent_id and ops" in json.loads(blocks[0]["text"])["error"]
    assert ws.rejections == 0 and len(ws.candidates) == 1


def test_frames_come_back_inside_the_tool_result_and_logs_are_truncated() -> None:
    ws = workspace()
    blocks, _ = ws.dispatch("view_frames", {"candidate_id": root_id(ws)})
    assert [b["type"] for b in blocks] == ["text", "image"] * 3
    logs, _ = ws.dispatch("read_logs", {"candidate_id": root_id(ws), "kind": "editor"})
    assert len(logs[0]["text"]) <= 4 * 1024 * 3
    bad, _ = ws.dispatch("teleport", {})
    assert "unknown tool" in bad[0]["text"]


# --- the pushed bundle -----------------------------------------------------------------------------
def test_s_star_struct_gets_the_bundle_ma_critics_get() -> None:
    """KD3: MA and S*-struct differ in context separation, not in evidence."""
    pushed: list[Candidate] = []
    ws = workspace("S*-struct", pushed=pushed.append)
    _, cid = ws.dispatch("validate_patch", {"parent_id": root_id(ws), "ops": CARVE})
    ws.dispatch("submit_job", {"candidate_id": cid})
    assert len(pushed) == 1
    root = ws.candidates[UUID(root_id(ws))]
    ma = critic_bundle(root, "MA", evidence=FakeEvidence())
    struct = critic_bundle(root, "S*-struct", evidence=FakeEvidence())

    def strip(blocks: list[dict[str, Any]]) -> list[Any]:
        return [
            json.loads(b["text"]) if b["type"] == "text" and b["text"].startswith("{") else b
            for b in blocks
        ]

    a, b = strip(ma), strip(struct)
    a[0]["gate_report"].pop("cell"), b[0]["gate_report"].pop("cell")
    assert a == b
    assert any(blk["type"] == "image" for blk in ma)  # violation-time frames (t_first 6.2 s)


# --- the context policy ----------------------------------------------------------------------------
def _ctx(**kw: Any) -> ContextManager:
    ctx = ContextManager(system="S" * 300, tools=TOOLS, **kw)
    ctx.pin({"role": "user", "content": "GoalSpec: " + "g" * 300})
    return ctx


def test_masking_happens_only_on_overflow_oldest_first_and_is_logged() -> None:
    ctx = _ctx(mask_above_tokens=4_000, hard_input_tokens=50_000)
    for i in range(6):
        ctx.assistant(
            [
                {"type": "thinking", "thinking": "t" * 300},
                {"type": "tool_use", "id": f"u{i}", "name": "read_gate_report", "input": {}},
            ]
        )
        ctx.tool_results(
            [{"type": "tool_result", "tool_use_id": f"u{i}", "content": "r" * 3_000}],
            candidate_id=f"c{i}",
            tool="read_gate_report",
        )
        ctx.prepare()
    events = ctx.events
    assert events, "the request grew past the threshold"
    assert [e.candidate_id for e in events] == [f"c{i}" for i in range(len(events))]  # oldest first
    assert all(e.tokens_after < e.tokens_before for e in events)
    assert ctx.estimate_tokens() <= 4_000
    kinds = {e.kind for e in ctx.entries if e.masked}
    assert kinds == {"tool_result"}  # never the pinned prefix or the model's own turns
    assert all("t" * 300 in json.dumps(e.message) for e in ctx.entries if e.kind == "assistant")
    log = [json.loads(line) for line in ctx.masking_log().splitlines()]
    assert len(log) == len(events) and log[0]["reason"] == "tokens"
    # The cleared block keeps its tool_use_id, so the conversation stays well formed.
    cleared = next(e for e in ctx.entries if e.masked).message["content"][0]
    assert cleared["tool_use_id"] == "u0" and cleared["content"].startswith(
        "[cleared: call read_gate_report(c0)"
    )


def test_no_masking_below_the_threshold() -> None:
    ctx = _ctx()
    ctx.tool_results(
        [{"type": "tool_result", "tool_use_id": "u", "content": "r" * 3_000}],
        candidate_id="c",
        tool="read_gate_report",
    )
    ctx.prepare()
    assert ctx.events == []


def test_byte_threshold_masks_images() -> None:
    ctx = _ctx(mask_above_bytes=200_000)
    big = {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": "A" * 150_000},
    }
    for i in range(3):
        ctx.tool_results(
            [{"type": "tool_result", "tool_use_id": f"u{i}", "content": [big]}],
            candidate_id=f"c{i}",
            tool="view_frames",
        )
    ctx.prepare()
    assert ctx.events and ctx.events[0].reason == "bytes"
    assert ctx.estimate_bytes() <= 200_000


def test_the_hard_cap_refuses_a_request_that_cannot_fit() -> None:
    ctx = ContextManager(system="S", tools=[], mask_above_tokens=1_000, hard_input_tokens=2_000)
    ctx.pin({"role": "user", "content": "p" * 30_000})  # 10k tokens nobody may mask
    with pytest.raises(ContextOverflow):
        ctx.prepare()


def test_calibration_only_raises_estimates() -> None:
    ctx = _ctx()
    ctx.prepare()
    est = ctx.estimate_tokens()
    ctx.record_usage(est * 2)
    assert ctx.estimate_tokens() >= 2 * est - 2
    ctx.record_usage(1)
    assert ctx.calibration >= 1.0


# --- the loop ----------------------------------------------------------------------------------------
class Script:
    """A scripted S*: list, repair the cart, run it, submit it."""

    def __init__(self, ws: Workspace) -> None:
        self.ws = ws
        self.n = 0
        self.child: str | None = None

    def __call__(self, request: dict[str, Any]) -> TurnResponse:
        self.n += 1
        rid = root_id(self.ws)
        step = {
            1: ("list_candidates", {}),
            2: (
                "validate_patch",
                {"parent_id": rid, "ops": CARVE, "declared_events": ["NAV_ROLE_CHANGED"]},
            ),
            3: ("submit_job", {"candidate_id": self._child()}),
            4: ("submit_final", {"candidate_id": self._child()}),
        }[self.n]
        content = [
            {"type": "thinking", "thinking": "plan"},
            {"type": "tool_use", "id": f"t{self.n}", "name": step[0], "input": step[1]},
        ]
        return TurnResponse(
            content=content,
            input_tokens_total=2_000 + 500 * self.n,
            usd=Decimal("0.001"),
            stop_reason="tool_use",
        )

    def _child(self) -> str:
        pending = [c for c in self.ws.candidates.values() if c.parent_id is not None]
        return str(pending[0].candidate_id) if pending else "none"


def test_a_scripted_s_star_run_repairs_and_submits() -> None:
    ws = workspace()
    ctx = _ctx()
    result = run_single_agent(ws, ctx, Script(ws))
    assert result.stop_reason == "accepted submit_final"
    assert (
        result.selected is not None
        and result.selected.spec.objects["cart_01"].nav.role == "obstacle_carving"
    )
    assert result.turns == 4 and ws.budget.usd == Decimal("0.004") and ws.budget.executions == 1
    # the execution carries the calls charged before it, the turn that submitted it included (smoke 3's S* had none)
    executed = [c for c in ws.candidates.values() if c.exec_index is not None]
    assert [c.calls_before for c in executed] == [3]


def _unanswered_tool_calls(messages: list[dict[str, Any]]) -> list[str]:
    """The provider's rule: every tool call is answered at the start of the very next message."""
    bad = []
    for i, m in enumerate(messages):
        if m["role"] != "assistant":
            continue
        ids = [b["id"] for b in m["content"] if b.get("type") == "tool_use"]
        nxt = messages[i + 1]["content"] if i + 1 < len(messages) else []
        lead = [b.get("tool_use_id") for b in nxt[: len(ids)] if isinstance(b, dict)]
        if ids and lead != ids:
            bad.extend(ids)
    return bad


def test_s_star_struct_bundles_follow_the_tool_results() -> None:
    """Dev run r6: the bundle pushed when ``submit_job`` executed landed between the tool call and
    its result, and the provider refused every later request.  It now waits for the results."""
    ctx = _ctx()
    ws = workspace("S*-struct")
    ws.pushed = lambda cand: ctx.push(
        critic_bundle(cand, "S*-struct", evidence=FakeEvidence()),
        candidate_id=str(cand.candidate_id),
    )
    script = Script(ws)
    seen: list[list[dict[str, Any]]] = []

    def model(request: dict[str, Any]) -> TurnResponse:
        seen.append(request["messages"])
        return script(request)

    run_single_agent(ws, ctx, model)
    assert len(seen) >= 4 and all(not _unanswered_tool_calls(m) for m in seen)
    kinds = [e.kind for e in ctx.entries]
    after_execution = [
        i for i, k in enumerate(kinds) if k == "pushed_bundle" and i > kinds.index("assistant")
    ]
    assert after_execution and all(kinds[i - 1] == "tool_result" for i in after_execution)


def test_the_turn_cap_ends_a_run_that_never_finishes() -> None:
    ws = workspace()

    def idle(request: dict[str, Any]) -> TurnResponse:
        return TurnResponse(
            content=[{"type": "text", "text": "thinking aloud"}],
            input_tokens_total=100,
            usd=Decimal("0"),
            stop_reason="end_turn",
        )

    result = run_single_agent(ws, _ctx(), idle)
    assert result.stop_reason == "cap: turns" and result.turns == 60
    assert result.selected is not None and result.selection_rule == "highest Q_det"


def test_the_single_agent_lock_entry() -> None:
    """DEC-32 / OD-17: a single_agent entry at 256k input tokens, on Claude Haiku 5.5 (DEC-43)."""
    lock = load_stage3_lock()
    for name in ("single_agent", "single_agent_struct"):
        role = lock.roles[name]
        assert (role.model_id, role.max_input_tokens, role.effort) == (
            "claude-haiku-5-5",
            256_000,
            "high",
        )
    policy = lock.context_policy
    assert policy is not None and (
        policy.mask_above_tokens,
        policy.mask_above_bytes,
        policy.hard_input_tokens,
    ) == (
        200_000,
        40 * 1024 * 1024,
        256_000,
    )
    v1 = next(m for m in load_models_lock().models if m.model_id == "deepseek-flash")
    tier = lock.model("deepseek-flash").tiers[0]
    assert (tier.input, tier.cache_read, tier.output) == (
        v1.input_usd_per_mtok,
        v1.cache_read_usd_per_mtok,
        v1.output_usd_per_mtok,
    )
    ctx = ContextManager(system="", tools=[])
    assert (ctx.mask_above_tokens, ctx.mask_above_bytes, ctx.hard_input_tokens) == (
        policy.mask_above_tokens,
        policy.mask_above_bytes,
        policy.hard_input_tokens,
    )
    caps = lock.caps
    assert (
        caps is not None and caps_for("S*").turns == caps.turns and caps_for("MA").usd == caps.usd
    )
