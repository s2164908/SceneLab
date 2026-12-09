"""The MA family's model roles behind the run scheduler (03 §6; backlog item S3-B14).

Three planners (motif-grounded, constraint-decomposition, coverage-expansion) write round-0 roots;
the functional critic and the vision critic critique every executed candidate at the cell's
visibility; evolution writes one child patch at a time from the live findings; the ranker judges
pairs of visible-valid candidates in both orders on a fixed frame set and metric vectors, and a BTL
fit orders them.  Each role is a
separate context: every call carries only that role's inputs (03 §10.1).  The model is injected as
a callable, so the adapter never reaches a provider itself and every test runs offline.

The system does the rest: drafts are parsed strictly, a finding that cites no evidence is demoted to
advisory, findings get their ``depends_on`` fragment hashes from the spec they were judged on, stale
findings never reach evolution, and every patch goes through the shared validator in the scheduler.
"""

from __future__ import annotations

import base64
import json
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ValidationError

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.agents import (
    CritiqueDraftV2,
    EvolutionDraft,
    PairwiseDraftV2,
    PlannerDraft,
    PlannerReply,
    Strategy,
)
from scenelab.contracts.v2.capture import RULE
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import CAMERAS_OF_FAMILY, GoalSpec
from scenelab.contracts.v2.ledger import LedgerFinding, dependencies, live_findings
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.writemap import WRITE_MAPS, pointer_allowlist
from scenelab.models.gateway import extract_json_object
from scenelab.paths import prompts_dir
from scenelab.runs_v2.btl import Judgement, order, plan_pairs
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.scheduler import Candidate, ChildKind, Cost
from scenelab.runs_v2.single_agent import (
    Evidence,
    critic_bundle,
    violation_frames,
    violation_times,
)
from scenelab.runs_v2.visibility import (
    VISIBILITY_OF_CELL,
    CellId,
    FrameStream,
    frame_visible,
    passed_gates,
    q_det,
    visible_report,
    visible_valid,
)

STRATEGIES: Final[tuple[Strategy, ...]] = ("motif", "constraint", "coverage")
# Per-role effort and output caps, identical in every cell (03 §6.1): the live pipeline lock's
# settings (config/models.v2.lock.json, DEC-43).  Stage 2's DeepSeek caps (ranker at max with 1,024
# tokens) would truncate Claude Haiku 5.5, whose adaptive thinking counts toward the cap.  A planner
# writes a whole scene after thinking it through: at 16,384 all three of dev run r7's planners were
# cut off, so planners get 32,768 (and so does every S* and S*-struct turn, which may write a root).
ROLE_LIMITS: Final[dict[str, tuple[str, int]]] = {
    "planner": ("high", 32768),
    "functional_critic": ("high", 16384),
    "vision_critic": ("high", 16384),
    "evolution": ("high", 16384),
    "ranker": ("high", 16384),
}
PAIRS_PER_ROUND: Final = 3
# The vision critic's images per call: the nine canonical frames (the fixed set, 05 §12.1) plus at
# most four violation-time frames, the earliest violations' brackets (two frames each for the two
# earliest).  The cap keeps every call's image count and price bounded and the same whatever a
# candidate breaks: 13 images, under the live lock's 18 per call (config/models.v2.lock.json), the
# four stream-A frames at 640 x 360 a quarter of a canonical frame's image tokens each.
VISION_CANONICAL_FRAMES: Final = 9
VISION_VIOLATION_FRAMES: Final = 4
# 03 §6 role table: planners get the motif schemas and write a SceneSpec v2 root; evolution gets the
# constrained values (schema bounds and the catalogue, 03 §7.4).  SceneSpec v2's schema carries both:
# every field rule and bound, and the three motif schemas.  S* and S*-struct get it in their pinned facts.
SCENE_SCHEMA: Final = json.dumps(SceneSpec.model_json_schema(), sort_keys=True)
SCENE_SCHEMA_HEADING: Final = (
    "\nJSON schema of a scene (SceneSpec v2); every value a patch writes must fit it:\n"
)
# The reply schema each role is shown, and the roles shown SceneSpec v2's schema beside it (planners
# see it inside PlannerReply).  The L-gate v2 scans exactly these texts (S3-B17).
SHOWN_REPLY: Final[dict[str, type[BaseModel]]] = {
    "planner": PlannerReply,
    "functional_critic": CritiqueDraftV2,
    "vision_critic": CritiqueDraftV2,
    "evolution": EvolutionDraft,
    "ranker": PairwiseDraftV2,
}
SHOWN_SCENE_SCHEMA: Final = frozenset({"evolution"})


def system_text(role: str, prompt: str) -> tuple[str, str]:
    """A role's system text as sent (its prompt, its reply's schema, and SceneSpec v2's schema for
    the roles that write scene values) and the prompt's sha256."""
    system, digest = load_prompt(prompt)
    system += "\nJSON schema of the reply:\n" + json.dumps(
        SHOWN_REPLY[role].model_json_schema(), sort_keys=True
    )
    if role in SHOWN_SCENE_SCHEMA:
        system += SCENE_SCHEMA_HEADING + SCENE_SCHEMA
    return system, digest


def load_prompt(name: str) -> tuple[str, str]:
    """A v2 role prompt (the shared preamble, then the role's text) and its sha256."""
    base = prompts_dir() / "v2"
    text = (
        (base / "_shared.md").read_text(encoding="utf-8")
        + "\n"
        + (base / f"{name}.md").read_text(encoding="utf-8")
    )
    return text, sha256_hex(text.encode())


@dataclass(frozen=True)
class RoleCall:
    role: str
    prompt_sha256: str
    system: str
    blocks: list[dict[str, Any]]
    effort: str
    max_output_tokens: int


ModelCall = Callable[[RoleCall], tuple[str, Cost]]


def total_cost(costs: Sequence[Cost]) -> Cost:
    return Cost(
        calls=sum(c.calls for c in costs),
        usd=sum((c.usd for c in costs), Decimal("0")),
        turns=sum(c.turns for c in costs),
        input_tokens=sum(c.input_tokens for c in costs),
        output_tokens=sum(c.output_tokens for c in costs),
    )


def _text(value: Any) -> dict[str, Any]:
    return {
        "type": "text",
        "text": value if isinstance(value, str) else json.dumps(value, sort_keys=True),
    }


@dataclass
class MARoles:
    call: ModelCall
    task_prompt: str
    goal: GoalSpec
    catalogue: Catalogue
    cell: CellId
    budget: Budget
    evidence: Evidence | None = None
    vision: bool = True
    findings: dict[UUID, list[LedgerFinding]] = field(default_factory=dict)
    judgements: list[Judgement[UUID]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    parent_of: dict[UUID, UUID | None] = field(default_factory=dict)
    # What each filed finding claimed and cited: the ledger keeps the structured part (gate, hints,
    # dependencies), and evolution is shown this too, as it was in Stage 2.
    claims: dict[str, dict[str, Any]] = field(default_factory=dict)
    # The gate the last evolution draft predicted its patch fixes (the conformance check; ScenePatch has no field).
    last_predicted_gate: str | None = None
    # Why the last reply did not parse as its draft (the prevalence arm shows a root proposal's parse error to the
    # next proposal); None after a reply that parsed.
    last_parse_error: str | None = None
    _pending: int = 0

    # -- calling -----------------------------------------------------------------------------
    def _can_call(self) -> bool:
        cap = self.budget.caps.model_calls
        return cap is None or self.budget.model_calls + self._pending + 1 <= cap

    def _ask(
        self, role: str, prompt: str, blocks: list[dict[str, Any]], schema: type[BaseModel]
    ) -> tuple[Any, Cost] | None:
        """One role call, shown ``system_text``; the reply is parsed as ``schema`` (a planner's as
        ``PlannerDraft``, so a scene the validator refuses is recorded as a rejection)."""
        if not self._can_call():
            return None
        system, digest = system_text(role, prompt)
        effort, max_out = ROLE_LIMITS[role]
        call = RoleCall(role, digest, system, blocks, effort, max_out)
        self._pending += 1
        raw, cost = self.call(call)
        try:
            # Parsed as Stage 2's gateway does: code fences and surrounding prose are tolerated.
            draft = schema.model_validate(extract_json_object(raw))
        except (ValueError, ValidationError) as exc:
            self.failures.append(f"{role}: {type(exc).__name__}")
            self.last_parse_error = f"{type(exc).__name__}: {exc}"[:1500]
            return None, cost
        self.last_parse_error = None
        return draft, cost

    def _done(self, costs: Sequence[Cost]) -> Cost:
        self._pending = 0
        return total_cost(costs)

    def lineage(self, cid: UUID) -> list[LedgerFinding]:
        """Findings filed on a candidate and its ancestors (never on another root's line)."""
        out: list[LedgerFinding] = []
        seen: set[UUID] = set()
        cur: UUID | None = cid
        while cur is not None and cur not in seen:
            seen.add(cur)
            out.extend(self.findings.get(cur, []))
            cur = self.parent_of.get(cur)
        return out

    def _task(self) -> list[dict[str, Any]]:
        return [
            _text({"task": self.task_prompt}),
            _text({"goal_spec": self.goal.model_dump(mode="json")}),
        ]

    # -- the roles ---------------------------------------------------------------------------
    def roots(
        self, n: int, refusals: Sequence[dict[str, Any]] = ()
    ) -> tuple[list[dict[str, Any]], Cost]:
        """``n`` roots, one per planner strategy.  ``refusals`` (the prevalence arm's re-proposal, the manager's ruling
        of 23 Oct) are the validator's or pre-check's rejections of earlier root proposals, shown so the next can avoid
        them: plan-time feedback only."""
        catalogue = {
            "assets": {
                k: {"size_m": a.size_m.model_dump(), "material_variants": a.material_variants}
                for k, a in self.catalogue.assets.items()
            },
            "physics_materials": sorted(self.catalogue.physics_materials),
            "tiles": self.catalogue.tiles,
            "catalogue_sha256": self.catalogue.sha256(),
        }
        blocks = [*self._task(), _text({"catalogue": catalogue})]
        if refusals:
            blocks.append(_text({"refused_proposals": list(refusals)}))
        specs: list[dict[str, Any]] = []
        costs: list[Cost] = []
        for strategy in STRATEGIES[:n]:
            got = self._ask("planner", f"planner_{strategy}", blocks, PlannerDraft)
            if got is None:
                break
            draft, cost = got
            costs.append(cost)
            if draft is not None:
                specs.append(draft.scene)  # the scheduler's validate_root types a refused scene
        return specs, self._done(costs)

    def critique(self, candidates: Sequence[Candidate]) -> Cost:
        costs: list[Cost] = []
        for cand in candidates:
            if cand.report is None:
                continue
            self.parent_of[cand.candidate_id] = cand.parent_id
            earlier = self.lineage(cand.parent_id) if cand.parent_id is not None else []
            # 03 §6: the functional critic is not called when every gate the cell sees passes.
            if not visible_valid(visible_report(cand.report, self.cell)):
                bundle = critic_bundle(cand, self.cell, findings=earlier, evidence=self.evidence)
                got = self._ask(
                    "functional_critic",
                    "functional_critic",
                    [*self._task(), *bundle],
                    CritiqueDraftV2,
                )
                if got is None:
                    break
                draft, cost = got
                costs.append(cost)
                if draft is not None:
                    if draft.candidate_id == cand.candidate_id:
                        self._store(cand, draft, "fc")
                    else:
                        self.failures.append("functional_critic: reply names another candidate")
            if self.vision and self.evidence is not None:
                frames = [
                    f
                    for f in self.evidence.frames(cand.candidate_id, None, None)
                    if _frame_allowed(self.cell, f[0])
                ][:VISION_CANONICAL_FRAMES]
                # 03 §6.1, §6.2: in MA the vision critic also sees the frames around each visible
                # violation's t_first, earliest first; a frame it already has is not sent twice, so
                # MA-static and MA-verdict (t = 0 only) get nothing more.
                seen = {f[0] for f in frames}
                around, _ = violation_frames(
                    self.evidence,
                    cand.candidate_id,
                    self.cell,
                    violation_times(visible_report(cand.report, self.cell), self.cell),
                )
                frames += [
                    f for f in around if f[0] not in seen and _frame_allowed(self.cell, f[0])
                ][:VISION_VIOLATION_FRAMES]
                if frames:
                    blocks: list[dict[str, Any]] = [
                        *self._task(),
                        _text({"candidate_id": str(cand.candidate_id)}),
                    ]
                    for label, png, metrics in frames:
                        blocks.append(
                            _text(f"Image: {label} {json.dumps(metrics, sort_keys=True)}")
                        )
                        blocks.append(
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": base64.standard_b64encode(png).decode("ascii"),
                                },
                            }
                        )
                    got = self._ask("vision_critic", "vision_critic", blocks, CritiqueDraftV2)
                    if got is None:
                        break
                    vdraft, vcost = got
                    costs.append(vcost)
                    if vdraft is not None:
                        if vdraft.candidate_id == cand.candidate_id:
                            self._store(cand, vdraft, "vc")
                        else:
                            self.failures.append("vision_critic: reply names another candidate")
        return self._done(costs)

    def _store(self, cand: Candidate, draft: CritiqueDraftV2, tag: str) -> None:
        out = self.findings.setdefault(cand.candidate_id, [])
        for f in draft.findings:
            # A finding without evidence is advisory (Stage 2 rule, 03 §10.2): it never blocks.
            severity = f.severity if f.evidence_ids else "advisory"
            # The critic's own ids ("f1") repeat across the two critics: the role tag keeps the
            # ledger's ids (and the stale map and AC keyed on them) unique.
            finding_id = f"{str(cand.candidate_id)[:8]}-{tag}-{f.finding_id}"[:128]
            self.claims[finding_id] = {
                "claim": f.claim,
                "evidence_ids": list(f.evidence_ids),
                "role": tag,
            }
            out.append(
                LedgerFinding(
                    finding_id=finding_id,
                    candidate_id=cand.candidate_id,
                    gate=f.gate[:32],
                    severity=severity,
                    subject_ids=[],
                    t_first_s=f.t_first_s,
                    pointer_hints=f.pointer_hints,
                    depends_on=dependencies(cand.spec, f.depends_on),
                )
            )

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        return self.child_after_refusals(parent, kind, ())

    def child_after_refusals(
        self, parent: Candidate, kind: ChildKind, refusals: Sequence[dict[str, Any]]
    ) -> tuple[ScenePatch | None, Cost]:
        """One child patch from evolution.  ``refusals`` (the Track R baselines' re-ask, runs_v2.baselines) are the
        validator's rejections of this parent's earlier proposals, shown so the next proposal can avoid them."""
        self.parent_of.setdefault(parent.candidate_id, parent.parent_id)
        self.last_predicted_gate = None
        blocks = [*self._evolution_blocks(parent, kind)]
        if refusals:
            blocks.append(_text({"refused_proposals": list(refusals)}))
        return self._evolve(parent, kind, blocks)

    def _constrained(self) -> dict[str, Any]:
        return {
            "protected_ids": self.goal.protected_ids,
            "protected_feature_ranges": {
                k: v.model_dump() for k, v in self.goal.protected_feature_ranges.items()
            },
            "robot_regions": self.goal.robot_obligation().params.model_dump(mode="json"),
        }

    def _evidence_block(self, parent: Candidate) -> dict[str, Any]:
        """What evolution is told about the parent's failures: its live findings (stale ones removed, and blocking
        ones whose gate passes on the parent as this cell sees it: resolved, ``ledger.resolved``) with what each
        finding claimed and cited.  Cell A replaces this with the gate names it sees (runs_v2.baselines)."""
        view = visible_report(parent.report, self.cell) if parent.report is not None else None
        live = live_findings(self.lineage(parent.candidate_id), parent.spec, passed_gates(view))
        return _text(
            {
                "live_findings": [
                    {**f.model_dump(mode="json"), **self.claims.get(f.finding_id, {})} for f in live
                ]
            }
        )

    def _evolution_blocks(self, parent: Candidate, kind: ChildKind) -> list[dict[str, Any]]:
        return [
            *self._task(),
            _text(
                {
                    "parent_id": str(parent.candidate_id),
                    "kind": kind,
                    "parent_spec": parent.spec.model_dump(mode="json"),
                }
            ),
            self._evidence_block(parent),
            _text({"constrained_values": self._constrained()}),
            # 03 §7.4: evolution, S* and S*-struct receive the same pointer allowlist (Study 1: "all").
            _text({"pointer_allowlist": pointer_allowlist(WRITE_MAPS["all"].roles["all"])}),
        ]

    def _evolve(
        self, parent: Candidate, kind: ChildKind, blocks: list[dict[str, Any]]
    ) -> tuple[ScenePatch | None, Cost]:
        got = self._ask("evolution", "evolution", blocks, EvolutionDraft)
        if got is None:
            return None, self._done([])
        draft, cost = got
        total = self._done([cost])
        if draft is None:
            return None, total
        if draft.parent_id != parent.candidate_id or draft.kind != kind:
            self.failures.append("evolution: reply names another parent or kind")
            return None, total
        try:
            patch = ScenePatch.model_validate(
                {
                    "parent_id": str(parent.candidate_id),
                    "ops": draft.ops,
                    "declared_events": [e.value for e in draft.declared_events],
                }
            )
        except ValidationError:
            self.failures.append("evolution: ops do not match ScenePatch v2")
            return None, total
        self.last_predicted_gate = draft.predicted_gate  # read by the scheduler's conformance stamp
        return patch, total

    def _calls_left(self) -> int | None:
        cap = self.budget.caps.model_calls
        return None if cap is None else cap - self.budget.model_calls - self._pending

    def _ranker_frames(self, cid: UUID) -> list[tuple[str, bytes, Any]]:
        """The fixed frame set (03 §6): every canonical camera of the family at every canonical time
        the cell's roles may see (03 §10.1: MA-static and MA-verdict see t = 0 only), in time then
        camera order as the vision critic sees them.  Nothing is cut to a count: the store lists
        frames time first, so a cut to three kept the t = 0 cameras and dropped every motion-time
        frame (Study 2 dry run sc-r5)."""
        if self.evidence is None:
            return []
        times = [
            t for t in canonical_times() if frame_visible(self.cell, t_s=t, stream="canonical")
        ]
        if not times:
            return []
        cameras = list(CAMERAS_OF_FAMILY[self.goal.family])
        frames = [
            f for f in self.evidence.frames(cid, cameras, times) if _frame_allowed(self.cell, f[0])
        ]

        def place(frame: tuple[str, bytes, Any]) -> tuple[float, str]:
            t_s, _ = _frame_meta(frame[0])
            return (math.inf if t_s is None else t_s, frame[0])

        return sorted(frames, key=place)

    def rank(self, eligible: Sequence[Candidate]) -> tuple[list[UUID], Cost]:
        ids = [c.candidate_id for c in eligible]
        # A pair is judged only once it was asked in both orders: a lone verdict leaves the position
        # bias uncancelled, so the pair must be asked again rather than skipped for good.
        asked = {(j.first, j.second) for j in self.judgements}
        judged = {frozenset(pair) for pair in asked if (pair[1], pair[0]) in asked}
        costs: list[Cost] = []
        by_id = {c.candidate_id: c for c in eligible}
        for a, b in plan_pairs(ids, judged, PAIRS_PER_ROUND):
            left = self._calls_left()
            if left is not None and left < 2:
                break  # both orders or neither
            for first, second in ((a, b), (b, a)):
                blocks = [*self._task()]
                for label, cid in (("first", first), ("second", second)):
                    blocks.append(_text({label: str(cid)}))
                    report = by_id[cid].report
                    if report is not None:
                        blocks.append(_text({"metric_vector": metric_vector(report, self.cell)}))
                    for flabel, png, _ in self._ranker_frames(cid):
                        blocks.append(_text(f"Image: {label} {flabel}"))
                        blocks.append(
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": base64.standard_b64encode(png).decode("ascii"),
                                },
                            }
                        )
                got = self._ask("ranker", "ranker", blocks, PairwiseDraftV2)
                if got is None:
                    break
                draft, cost = got
                costs.append(cost)
                if draft is not None and first in by_id and second in by_id:
                    self.judgements.append(Judgement(first, second, draft.winner))
        return order(
            ids, [j for j in self.judgements if j.first in by_id and j.second in by_id]
        ), self._done(costs)


_FRAME_TIME = re.compile(r"(?:^|_)t(\d+(?:\.\d+)?)(?=_|$)")


def _frame_meta(label: str) -> tuple[float | None, FrameStream]:
    """``chase_t10`` -> (10.0, "canonical"); ``kitchen_top_t12_probe_b`` -> (12.0, "probe_b");
    a label with no ``_t<seconds>`` has no known time (None)."""
    stream: FrameStream = (
        "probe_a" if "probe_a" in label else "probe_b" if "probe_b" in label else "canonical"
    )
    match = _FRAME_TIME.search(label)
    return (float(match.group(1)) if match else None), stream


def canonical_times() -> tuple[float, ...]:
    """The capture's canonical frame times (05 §12.1; ``contracts.v2.capture.RULE``)."""
    rule = RULE["canonical"]
    assert isinstance(rule, dict)
    return tuple(float(t) for t in rule["times_s"])


def _sig(x: float) -> float:
    return float(f"{x:.4g}")


def metric_vector(report: GateReport, cell: CellId) -> dict[str, Any]:
    """A candidate's metric vector as the ranker is shown it (03 §6): ``Q_det``'s two components
    (03 §9.2) and, for every gate the cell may see (03 §10.1, cut by ``visible_report``), its kind,
    hardness, pass or fail and the numbers the cell sees of it: value, unit, normalised soft margin
    and ``t_first``.  MA-verdict's dynamic gates therefore carry their verdict only and MA-static
    has none.  Never the candidate id, spec hash, cell, subjects, pointer hints or evidence ids
    (which name other candidates' frames), and no thresholds (the margin is the normalised
    distance to one).  Gates in name order and numbers to four significant figures, so the vector
    is compact and deterministic."""
    view = visible_report(report, cell)
    hard_passed, margin = q_det(view)
    gates: list[dict[str, Any]] = []
    for g in sorted(view.gates, key=lambda g: g.gate):
        row: dict[str, Any] = {"gate": g.gate, "kind": g.kind, "hard": g.hard, "passed": g.passed}
        if g.value is not None:
            row["value"] = _sig(g.value)
        if g.unit is not None and g.value is not None:
            row["unit"] = g.unit
        if g.soft_margin is not None:
            row["soft_margin"] = _sig(g.soft_margin)
        if g.t_first_s is not None:
            row["t_first_s"] = _sig(g.t_first_s)
        gates.append(row)
    return {
        "q_det": {"hard_gates_passed": hard_passed, "mean_soft_margin": _sig(margin)},
        "gates": gates,
    }


def _frame_allowed(cell: CellId, label: str) -> bool:
    """Whether a cell's roles may be shown this frame.  It fails closed: a frame whose time cannot
    be read from its label is hidden from every restricted cell (frame labels carry ``_t<s>``)."""
    if VISIBILITY_OF_CELL[cell] == "full":
        return True
    t_s, stream = _frame_meta(label)
    return t_s is not None and frame_visible(cell, t_s=t_s, stream=stream)
