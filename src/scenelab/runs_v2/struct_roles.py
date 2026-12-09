"""S*-struct: MA's workflow imposed on one context (03 §6.2; backlog item S3-B15; KD3).

The run scheduler drives S*-struct exactly as it drives MA (:class:`RunScheduler`: three strategy
roots on Track G, rounds of at most two parents and three children, the debug cap per root, MA's
stop rule and caps); this adapter plays every role in one tool-using context instead of separate
ones, so the cells differ in context separation only.  Each role call is a phase: the harness
appends an instruction naming the role's section of the single-agent prompt, and the context takes
turns with S*'s nine tools until it delivers that phase's output:

* a root (Track G, one per strategy): its first ``validate_patch`` with a scene and no parent;
* a child: its first ``validate_patch`` on the parent the scheduler chose;
* a critique: a turn that ends without a tool call (the critique stays in the context, where the
  later phases read it, as MA's evolution reads its critics' findings);
* a ranking: one JSON reply ``{"order": [...]}`` (no tool matches it).

The functional critic's input bundle is pushed after every round's executions, built by the
function that builds MA's critic input.  As for MA, the scheduler validates and executes:
``validate_patch`` answers with the shared validator's verdict but proposes only in its phase, and
``submit_job`` is refused.  An accepted ``submit_final`` ends the run and is selected
(``RunScheduler.accepted_final``).  Turns are charged as model calls with ``turns`` set, so the
60-turn cap binds through the scheduler's budget.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final, Literal
from uuid import UUID

from pydantic import ValidationError

from scenelab.contracts.v2.errors import PatchRejectedError
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.validate import validate_patch, validate_root
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.models.gateway import extract_json_object
from scenelab.runs_v2.context import ContextManager, ContextOverflow
from scenelab.runs_v2.scheduler import Candidate, ChildKind, Cost
from scenelab.runs_v2.single_agent import (
    MAX_FAILED_TURNS,
    TurnFailed,
    TurnModel,
    Workspace,
    critic_bundle,
)
from scenelab.runs_v2.visibility import visible_valid

# The single-agent prompt's section for each role (scripts/build_single_agent_prompt.py SECTIONS).
STRATEGY_SECTIONS: Final[dict[str, tuple[str, str]]] = {
    "motif": ("motif-grounded", "Proposing a root: MA's motif-grounded planner"),
    "constraint": (
        "constraint-decomposition",
        "Proposing a root: MA's constraint-decomposition planner",
    ),
    "coverage": ("coverage-expansion", "Proposing a root: MA's coverage-expansion planner"),
}
CRITIC_SECTION: Final = "Reading an executed candidate: MA's functional critic"
VISION_SECTION: Final = "Reading frames: MA's vision critic"
EVOLUTION_SECTION: Final = "Changing a candidate: MA's evolution role"
RANKER_SECTION: Final = "Choosing between candidates: MA's ranker"
STRATEGIES: Final = ("motif", "constraint", "coverage")
# The harness's instructions, one per phase (the L-gate v2 scans them, S3-B17).
ROOT_ASK: Final = (
    "Round 0, root {k} of {n}: propose one root with the {label} strategy (the section "
    '"{section}"). Call validate_patch once, with the whole scene and no parent_id; the harness '
    "validates and runs the round's roots together."
)
CHILD_ASK: Final = (
    "Propose one {kind} child of candidate {parent} as MA's evolution role would (the section "
    f'"{EVOLUTION_SECTION}"). Call validate_patch once, with parent_id {{parent}}; the harness '
    "validates and runs the round's children."
)
CRITIQUE_ASK: Final = (
    "The bundles above are this round's executed candidates ({ids}). Critique each one that fails "
    f'a visible gate as MA\'s functional critic would (the section "{CRITIC_SECTION}"){{look}}: '
    "which gates failed, the evidence, and where in the scene. Read more with the tools if you need "
    "to; end your turn with the critique as text."
)
VISION_LOOK: Final = (
    f' and read their frames as its vision critic would (the section "{VISION_SECTION}")'
)
RANK_ASK: Final = (
    "Rank these candidates, each passing every visible gate, as MA's ranker would (the section "
    f'"{RANKER_SECTION}"): {{ids}}. Reply with one JSON object {{{{"order": [candidate ids, '
    "best first]}} and no tool call."
)
NOT_NOW: Final = (
    "S*-struct follows MA's workflow: a proposal is made when the harness asks for one, and the "
    "harness validates and runs each round's proposals."
)

Phase = Literal["root", "child", "critique", "rank"]


def _text(value: Any) -> dict[str, Any]:
    return {"type": "text", "text": json.dumps(value, sort_keys=True)}


@dataclass
class StructRoles:
    """MA's roles (``scheduler.Roles``) played by one context.  ``ws`` holds the tools, the
    evidence and the scheduler's budget; its candidates mirror the scheduler's."""

    ws: Workspace
    ctx: ContextManager
    model: TurnModel
    vision: bool = False
    halted: str | None = None  # why the context can take no more turns (provider, context cap)
    _phase: Phase | None = None
    _parent: Candidate | None = None
    _proposal: dict[str, Any] | None = None
    _proposed_hashes: set[str] = field(default_factory=set)
    _last_text: str = ""
    _failures: int = 0
    _turns: int = 0  # turns of the current role call, charged when it returns
    _usd: Decimal = Decimal("0")

    def accepted_final(self) -> Candidate | None:
        return self.ws.final

    # -- the roles ---------------------------------------------------------------------------
    def roots(self, n: int) -> tuple[list[dict[str, Any]], Cost]:
        self._begin()
        self._proposed_hashes = set()
        scenes: list[dict[str, Any]] = []
        for k, strategy in enumerate(STRATEGIES[:n], start=1):
            label, section = STRATEGY_SECTIONS[strategy]
            self._proposal = None
            self._run("root", ROOT_ASK.format(k=k, n=n, label=label, section=section))
            if self._proposal is not None:
                scenes.append(self._proposal["scene"])
        return scenes, self._cost()

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        self._begin()
        self._register(parent)
        self._parent, self._proposal = parent, None
        self._run("child", CHILD_ASK.format(kind=kind, parent=parent.candidate_id))
        patch = None
        if self._proposal is not None:
            try:
                patch = ScenePatch.model_validate(self._patch_doc(parent, self._proposal))
            except ValidationError:
                patch = None
        self._parent = None
        return patch, self._cost()

    def critique(self, candidates: Sequence[Candidate]) -> Cost:
        """Push every executed candidate's bundle; critique when one fails a visible gate (MA's
        functional critic is not called when every gate passes) or frames are read (vision)."""
        self._begin()
        executed = [c for c in candidates if c.report is not None]
        for cand in executed:
            self._register(cand)
            self.ctx.push(
                critic_bundle(cand, self.ws.cell, evidence=self.ws.evidence),
                candidate_id=str(cand.candidate_id),
            )
        failing = [c for c in executed if c.view is None or not visible_valid(c.view)]
        if failing or (self.vision and executed):
            ids = ", ".join(str(c.candidate_id) for c in executed)
            look = VISION_LOOK if self.vision else ""
            self._run("critique", CRITIQUE_ASK.format(ids=ids, look=look))
        return self._cost()

    def rank(self, eligible: Sequence[Candidate]) -> tuple[list[UUID], Cost]:
        self._begin()
        for cand in eligible:
            self._register(cand)
        ids = [str(c.candidate_id) for c in eligible]
        self._last_text = ""
        self._run("rank", RANK_ASK.format(ids=", ".join(ids)))
        order: list[UUID] = []
        try:
            raw = extract_json_object(self._last_text).get("order", [])
            known = {c.candidate_id for c in eligible}
            for item in raw if isinstance(raw, list) else []:
                cid = UUID(str(item))
                if cid in known and cid not in order:
                    order.append(cid)
        except (ValueError, AttributeError):
            order = []  # the scheduler falls back to the highest Q_det
        return order, self._cost()

    # -- the context -------------------------------------------------------------------------
    def _begin(self) -> None:
        self._turns, self._usd = 0, Decimal("0")

    def _cost(self) -> Cost:
        return Cost(calls=self._turns, usd=self._usd, turns=self._turns)

    def _register(self, cand: Candidate) -> None:
        self.ws.candidates.setdefault(cand.candidate_id, cand)

    def _can_turn(self) -> bool:
        b = self.ws.budget
        if b.caps.turns is not None and b.turns + self._turns >= b.caps.turns:
            return False
        return b.usd + self._usd < b.caps.usd and b.call_blocked(1) is None

    def _done(self) -> bool:
        if self._phase in ("root", "child"):
            return self._proposal is not None
        return False  # a critique or a ranking ends with a turn without a tool call

    def _run(self, phase: Phase, instruction: str) -> None:
        if self.halted is not None or self.ws.final is not None:
            return
        self._phase = phase
        self.ctx.user(instruction)
        while not self._done() and self.ws.final is None and self._can_turn():
            try:
                request = self.ctx.prepare()
            except ContextOverflow:
                self.halted = "cap: context"
                break
            try:
                resp = self.model(request)
            except TurnFailed as exc:
                self._turns += 1
                self._usd += exc.usd
                self._failures += 1
                if self._failures >= MAX_FAILED_TURNS:
                    self.halted = f"provider failure: {exc.outcome}"
                    break
                continue
            self._failures = 0
            self._turns += 1
            self._usd += resp.usd
            self.ctx.record_usage(resp.input_tokens_total)
            self.ctx.assistant(resp.content)
            uses = [b for b in resp.content if b.get("type") == "tool_use"]
            if not uses:
                self._last_text = "\n".join(
                    str(b.get("text", "")) for b in resp.content if b.get("type") == "text"
                )
                break
            results: list[dict[str, Any]] = []
            last_cid: str | None = None
            for use in uses:
                blocks, cid = self._dispatch(use["name"], dict(use.get("input") or {}))
                results.append({"type": "tool_result", "tool_use_id": use["id"], "content": blocks})
                last_cid = cid or last_cid
            self.ctx.tool_results(results, candidate_id=last_cid, tool=uses[-1]["name"])
        self._phase = None

    # -- the tools under the imposed workflow ------------------------------------------------
    def _dispatch(self, name: str, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        if name == "submit_job":
            return [_text({"error": NOT_NOW})], None
        if name != "validate_patch":
            return self.ws.dispatch(name, args)
        if self._proposal is not None or self._phase not in ("root", "child"):
            return [_text({"error": NOT_NOW})], None
        try:
            verdict = self._verdict(args)
        except (KeyError, ValueError, TypeError) as exc:
            return [_text({"error": str(exc)})], None
        self._proposal = args
        return [_text(verdict)], None

    def _verdict(self, args: dict[str, Any]) -> dict[str, Any]:
        """The shared validator's verdict on the phase's proposal, as the scheduler will reach it
        (it validates again, records any rejection and runs what passes)."""
        seen = {c.spec_sha256 for c in self.ws.candidates.values()} | self._proposed_hashes
        if self._phase == "root":
            if "scene" not in args or args.get("parent_id") is not None or args.get("ops"):
                raise ValueError("this phase asks for a root: the scene, no parent_id or ops")
            try:
                child = validate_root(
                    args["scene"],
                    catalogue=self.ws.catalogue,
                    goal=self.ws.goal,
                    seen_spec_hashes=seen,
                )
            except PatchRejectedError as exc:
                return {"rejected": exc.to_rejection().model_dump(mode="json")}
            self._proposed_hashes.add(child.spec_sha256)
            return {"valid": True, "note": "the harness runs it with the round's other roots"}
        parent = self._parent
        assert parent is not None
        if "scene" in args or str(args.get("parent_id")) != str(parent.candidate_id):
            raise ValueError(f"this phase asks for a patch with parent_id {parent.candidate_id}")
        patch = ScenePatch.model_validate(self._patch_doc(parent, args))
        try:
            child = validate_patch(
                parent.spec,
                patch,
                catalogue=self.ws.catalogue,
                write_map=WRITE_MAPS["all"],
                role="all",
                root_id=parent.root_id,
                goal=self.ws.goal,
                seen_spec_hashes=seen,
            )
        except PatchRejectedError as exc:
            return {"rejected": exc.to_rejection().model_dump(mode="json")}
        events = sorted(e.value for e in child.diff.events) if child.diff is not None else []
        return {"valid": True, "events": events, "note": "the harness runs it in this round"}

    @staticmethod
    def _patch_doc(parent: Candidate, args: dict[str, Any]) -> dict[str, Any]:
        return {
            "parent_id": str(parent.candidate_id),
            "ops": args["ops"],
            "declared_events": args.get("declared_events", []),
        }
