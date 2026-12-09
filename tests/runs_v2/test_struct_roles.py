"""S3-B15: S*-struct is MA's workflow imposed on one context (03 §6.2; KD3).

The scheduler that drives MA drives S*-struct; ``StructRoles`` plays the roles in one context.  A
scripted context answers each phase from the harness's instruction.
"""

from __future__ import annotations

import json
import re
import uuid
from decimal import Decimal
from itertools import count
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.context import ContextManager
from scenelab.runs_v2.scheduler import Candidate, RunScheduler
from scenelab.runs_v2.single_agent import TOOLS, TurnResponse, Workspace
from scenelab.runs_v2.struct_roles import (
    CRITIC_SECTION,
    EVOLUTION_SECTION,
    RANKER_SECTION,
    STRATEGY_SECTIONS,
    VISION_SECTION,
    StructRoles,
)
from scenelab.runs_v2.visibility import visible_report
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import fake_report
from tests.runs_v2.test_single_agent import FakeEvidence, _unanswered_tool_calls

BASE = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
CAT = Catalogue.model_validate(load("catalogues/apartment_dev.json"))
GOAL = GoalSpec.model_validate(load("goals/apartment_canonical.json"))
CARVE = [{"op": "replace", "path": "/objects/cart_01/nav/role", "value": "obstacle_carving"}]
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "v2" / "single_agent.md"


def _instruction(request: dict[str, Any]) -> str:
    return next(
        m["content"]
        for m in reversed(request["messages"])
        if m["role"] == "user" and isinstance(m["content"], str)
    )


class Context:
    """A scripted S*-struct: roots at three exposures, the cart carved in a debug child, one
    refusal tried on the way (``submit_job``), and ``submit_final`` once a candidate passes."""

    def __init__(self) -> None:
        self.n = 0
        self.requests: list[list[dict[str, Any]]] = []
        self.phases: list[str] = []
        self.tried_submit_job = False

    def _use(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        self.n += 1
        return [{"type": "tool_use", "id": f"t{self.n}", "name": name, "input": args}]

    def __call__(self, request: dict[str, Any]) -> TurnResponse:
        self.requests.append(json.loads(json.dumps(request["messages"])))
        text = _instruction(request)
        last = request["messages"][-1]
        answered = last["role"] == "user" and isinstance(last["content"], list)
        answered = answered and any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in last["content"]
        )
        content: list[dict[str, Any]]
        if text.startswith("Round 0, root"):
            self.phases.append("root")
            k = int(text.split()[3])
            scene = BASE.model_dump(mode="json")
            scene["lighting"]["exposure"]["fixed_ev"] = {1: 1.5, 2: 1.0, 3: 2.0}[k]
            content = self._use("validate_patch", {"scene": scene})
        elif text.startswith("Propose one"):
            self.phases.append("child")
            if not self.tried_submit_job:
                self.tried_submit_job = True
                content = self._use("submit_job", {"candidate_id": UUID_RE.findall(text)[0]})
            else:
                parent = UUID_RE.findall(text)[0]
                content = self._use(
                    "validate_patch",
                    {"parent_id": parent, "ops": CARVE, "declared_events": ["NAV_ROLE_CHANGED"]},
                )
        elif text.startswith("Rank these"):
            self.phases.append("rank")
            ids = UUID_RE.findall(text)
            if not answered:
                content = self._use("submit_final", {"candidate_id": ids[0]})
            else:
                content = [{"type": "text", "text": json.dumps({"order": ids})}]
        else:
            self.phases.append("critique")
            content = [{"type": "text", "text": "The cart parks across the hall."}]
        return TurnResponse(
            content=[{"type": "thinking", "thinking": "plan"}, *content],
            input_tokens_total=3_000,
            usd=Decimal("0.001"),
            stop_reason="tool_use" if content[0]["type"] == "tool_use" else "end_turn",
        )


def _cell(track: str, model: Any) -> tuple[RunScheduler, StructRoles, ContextManager]:
    ticks = count()
    budget = Budget(caps_for("S*-struct"), clock=lambda: float(next(ticks)))  # type: ignore[arg-type]
    ctx = ContextManager(system=PROMPT.read_text(encoding="utf-8"), tools=TOOLS)
    ctx.pin({"role": "user", "content": "facts"})
    ws = Workspace(
        cell="S*-struct",
        budget=budget,
        execute=lambda spec, cid: fake_report(spec, cid),
        catalogue=CAT,
        goal=GOAL,
        evidence=FakeEvidence(),
        track=track,  # type: ignore[arg-type]
    )
    roles = StructRoles(ws, ctx, model)
    s = RunScheduler(
        cell="S*-struct",
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
        accepted_final=roles.accepted_final,
    )
    return s, roles, ctx


def _seeded() -> Candidate:
    cid = uuid.uuid4()
    return Candidate(cid, BASE, BASE.sha256(), cid, None, "root", 0, report=fake_report(BASE, cid))


def test_every_section_an_instruction_names_is_in_the_single_agent_prompt() -> None:
    text = PROMPT.read_text(encoding="utf-8")
    headings = [h for _, h in STRATEGY_SECTIONS.values()]
    headings += [CRITIC_SECTION, VISION_SECTION, EVOLUTION_SECTION, RANKER_SECTION]
    for heading in headings:
        assert f"## {heading}\n" in text, heading


def test_the_instructions_render_as_sent() -> None:
    from scenelab.runs_v2.struct_roles import CHILD_ASK, CRITIQUE_ASK, RANK_ASK, ROOT_ASK

    rank = RANK_ASK.format(ids="a, b")
    assert rank.endswith('{"order": [candidate ids, best first]} and no tool call.')
    assert "{" not in ROOT_ASK.format(k=1, n=3, label="x", section="y")
    assert "{" not in CHILD_ASK.format(kind="debug", parent="p")
    assert "{" not in CRITIQUE_ASK.format(ids="a", look="")


def test_track_r_runs_ma_s_rounds_in_one_context() -> None:
    model = Context()
    s, _, ctx = _cell("R", model)
    result = s.run(seeded_root=_seeded())
    # The seeded root is critiqued; round 1 debugs it (one refused submit_job on the way); the
    # carved child passes and is submitted when the harness asks for a ranking.
    assert model.phases[0] == "critique" and "root" not in model.phases
    assert model.tried_submit_job and "child" in model.phases and "rank" in model.phases
    assert result.stop_reason == "accepted submit_final"
    assert result.selection_rule == "accepted submit_final"
    assert result.selected is not None and result.selected.parent_id is not None
    assert result.selected.spec.objects["cart_01"].nav.role == "obstacle_carving"
    # Every turn is charged through the scheduler's budget, and every request is well formed.
    assert (
        s.budget.turns == len(model.requests) and s.budget.usd == Decimal("0.001") * s.budget.turns
    )
    assert all(not _unanswered_tool_calls(m) for m in model.requests)
    kinds = [e.kind for e in ctx.entries]
    assert kinds.count("pushed_bundle") == sum(c.executed for c in result.candidates)
    # The scheduler stayed in charge: round 1's other two debug slots repeat the carve; refused.
    assert [r.code for r in result.rejections] == ["REPEAT", "REPEAT"]
    assert [c.kind for c in result.candidates] == ["root", "debug"]


def test_track_g_asks_for_the_three_strategy_roots_in_order() -> None:
    model = Context()
    s, _, _ = _cell("G", model)
    result = s.run()
    roots = [c for c in result.candidates if c.kind == "root"]
    assert model.phases[:3] == ["root", "root", "root"] and len(roots) == 3
    assert [c.spec.lighting.exposure.fixed_ev for c in roots] == [1.5, 1.0, 2.0]
    asked = [
        m["content"]
        for m in model.requests[2]
        if m["role"] == "user" and isinstance(m["content"], str) and "Round 0" in m["content"]
    ]
    for (label, heading), text in zip(STRATEGY_SECTIONS.values(), asked, strict=True):
        assert label in text and heading in text
    assert result.stop_reason == "accepted submit_final" and result.selected is not None
    assert all(not _unanswered_tool_calls(m) for m in model.requests)


def test_proposals_outside_their_phase_and_jobs_are_refused() -> None:
    _, roles, _ = _cell("R", Context())
    seeded = _seeded()
    seeded.view = visible_report(seeded.report, "S*-struct")  # type: ignore[arg-type]
    roles._register(seeded)
    roles._phase = "critique"
    blocks, _ = roles._dispatch(
        "validate_patch", {"parent_id": str(seeded.candidate_id), "ops": CARVE}
    )
    assert "follows MA's workflow" in blocks[0]["text"]
    blocks, _ = roles._dispatch("submit_job", {"candidate_id": str(seeded.candidate_id)})
    assert "follows MA's workflow" in blocks[0]["text"]
    roles._phase, roles._parent = "child", seeded
    blocks, _ = roles._dispatch("validate_patch", {"parent_id": str(uuid.uuid4()), "ops": CARVE})
    assert "parent_id" in json.loads(blocks[0]["text"])["error"]
    assert roles._proposal is None


def test_the_turn_cap_binds_through_the_scheduler() -> None:
    def busy(request: dict[str, Any]) -> TurnResponse:
        return TurnResponse(
            content=[
                {
                    "type": "tool_use",
                    "id": f"b{len(request['messages'])}",
                    "name": "list_candidates",
                    "input": {},
                }
            ],
            input_tokens_total=1_000,
            usd=Decimal("0"),
            stop_reason="tool_use",
        )

    s, _, _ = _cell("R", busy)
    result = s.run(seeded_root=_seeded())
    assert s.budget.turns == 60 and result.binding_cap == "turns"
    assert result.selected is not None and result.selection_rule == "highest Q_det"
