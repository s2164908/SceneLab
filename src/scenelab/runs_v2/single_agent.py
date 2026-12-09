"""The single-context control cells S* and S*-struct (03 §6.2; backlog item S3-B15).

S* is one free context with MA's evidence behind 9 tools (03 §6.2): ``list_candidates``,
``validate_patch``, ``submit_job``, ``read_gate_report``, ``read_telemetry_summary``,
``view_frames``, ``read_mask_stats``, ``read_logs`` and ``submit_final``.  It runs under MA's caps
(06 §3; 60 turns), stops on an accepted ``submit_final`` (accepted only if the candidate is
visible-valid, recomputed here, never the model's claim) or a cap, and otherwise keeps its last
declared best.  S*-struct gets the same tools and caps with MA's workflow imposed; after every
execution the harness appends the functional critic's input bundle and the violation-time frames,
built by :func:`critic_bundle`, the same function that builds MA's critic input (KD3: the cells
differ in context separation, not in evidence).

The context is managed by :class:`scenelab.runs_v2.context.ContextManager` (deterministic masking
on overflow only).  Frames go back inside the ``tool_result``, which DeepSeek accepts and reads
(probe DP2, ``reports/deepseek_probes.md``).  The model is injected, so no test calls a provider.
"""

from __future__ import annotations

import base64
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final, Literal, Protocol
from uuid import UUID, uuid4

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.errors import PatchRejectedError, PatchRejection
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.ledger import LedgerFinding, resolved, stale_prefixes
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.validate import validate_patch, validate_root
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.context import ContextManager, ContextOverflow
from scenelab.runs_v2.scheduler import Candidate, ChildKind, Executor
from scenelab.runs_v2.visibility import (
    FRAMELESS_CELLS,
    VISIBILITY_OF_CELL,
    CellId,
    FrameStream,
    VisibleReport,
    frame_visible,
    passed_gates,
    q_det,
    visible_report,
    visible_valid,
)

MAX_FRAMES: Final = 9
MAX_RAW_ROWS: Final = 100
LOG_CHARS: Final = 4 * 1024 * 3  # about 4k tokens
NUDGE: Final = (
    "No tool was called. Continue with the tools; call submit_final(candidate_id) when a candidate "
    "passes every gate."
)


def _tool(
    name: str, description: str, properties: dict[str, Any], required: list[str]
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


CID = {"type": "string", "description": "a candidate id from list_candidates"}
TOOLS: Final[list[dict[str, Any]]] = [
    _tool(
        "list_candidates",
        "Every candidate so far: lineage, kind, visible validity, score, failed gates, events and stale findings.",
        {},
        [],
    ),
    _tool(
        "validate_patch",
        "Validate a ScenePatch v2 against a parent candidate (write permission, schema, catalogue, bounds, protected ids, repeats, the shared pre-check), or, on Track G, a whole new root: no parent_id and the scene instead of ops (checked as a planner's root is). On success a new pending candidate is created; nothing is executed.",
        {
            "parent_id": CID,
            "ops": {
                "type": "array",
                "items": {"type": "object"},
                "description": "ScenePatch v2 operations",
            },
            "declared_events": {"type": "array", "items": {"type": "string"}},
            "scene": {
                "type": "object",
                "description": "Track G only, without parent_id: a whole SceneSpec v2 (its schema is in the pinned facts)",
            },
        },
        [],
    ),
    _tool(
        "submit_job",
        "Build and run a pending candidate in Unity (one execution against the caps); returns the gate summary.",
        {"candidate_id": CID},
        ["candidate_id"],
    ),
    _tool(
        "read_gate_report",
        "The full gate report of an executed candidate: values, thresholds, t_first, subjects, pointer hints and evidence.",
        {"candidate_id": CID},
        ["candidate_id"],
    ),
    _tool(
        "read_telemetry_summary",
        "The deterministic telemetry summary of an executed candidate (min, max, mean, percentiles, first crossings, contacts), and at most 100 raw rows on request.",
        {
            "candidate_id": CID,
            "columns": {"type": "array", "items": {"type": "string"}},
            "window": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
            "raw_rows": {"type": "integer", "minimum": 0, "maximum": MAX_RAW_ROWS},
        },
        ["candidate_id"],
    ),
    _tool(
        "view_frames",
        "At most 9 frames of an executed candidate with their luminance metrics, labelled as the vision critic sees them.",
        {
            "candidate_id": CID,
            "cameras": {"type": "array", "items": {"type": "string"}},
            "times": {"type": "array", "items": {"type": "number"}},
        },
        ["candidate_id"],
    ),
    _tool(
        "read_mask_stats",
        "Per-label pixel counts, bounding boxes and robot visibility of one frame.",
        {"candidate_id": CID, "frame": {"type": "string"}},
        ["candidate_id", "frame"],
    ),
    _tool(
        "read_logs",
        "Compile, test-XML and editor errors of a candidate, truncated to about 4k tokens.",
        {"candidate_id": CID, "kind": {"type": "string", "enum": ["compile", "tests", "editor"]}},
        ["candidate_id", "kind"],
    ),
    _tool(
        "submit_final",
        "Submit the final candidate. Accepted only if it passes every gate. With declare_only, record it as the best so far and continue.",
        {"candidate_id": CID, "declare_only": {"type": "boolean"}},
        ["candidate_id"],
    ),
]
TOOL_NAMES: Final[tuple[str, ...]] = tuple(t["name"] for t in TOOLS)


class Evidence(Protocol):
    """Read-only evidence of executed candidates, through the same summarisers MA's roles use."""

    def telemetry_summary(
        self, cid: UUID, columns: list[str] | None, window: list[float] | None, raw_rows: int
    ) -> dict[str, Any]: ...

    def frames(
        self, cid: UUID, cameras: list[str] | None, times: list[float] | None
    ) -> list[tuple[str, bytes, dict[str, Any]]]: ...

    def mask_stats(self, cid: UUID, frame: str) -> dict[str, Any]: ...

    def logs(self, cid: UUID, kind: str) -> str: ...


def _text(value: Any) -> dict[str, Any]:
    return {
        "type": "text",
        "text": value if isinstance(value, str) else json.dumps(value, sort_keys=True),
    }


def _image(data: bytes) -> dict[str, Any]:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/png",
            "data": base64.standard_b64encode(data).decode("ascii"),
        },
    }


Frame = tuple[str, bytes, dict[str, Any]]
STREAM_OF_FRAME: Final[dict[str, FrameStream]] = {"A": "probe_a", "B": "probe_b"}


def violation_times(view: VisibleReport, cell: CellId) -> list[float]:
    """The times of the visible violations, earliest first: each failed gate's ``t_first`` the cell sees, where the
    cell may see a frame at all (03 §10.1: MA-static and MA-verdict see t = 0 only)."""
    return sorted(
        {
            g.t_first_s
            for g in view.gates
            if g.t_first_s is not None
            and g.passed is False
            and frame_visible(cell, t_s=g.t_first_s, stream="canonical")
        }
    )


def frame_shown(cell: CellId, meta: dict[str, Any]) -> bool:
    """Whether a cell's roles may be shown a served frame, read from the frame's own time and stream, not the time
    asked for.  It fails closed: a frame without a numeric ``t_s``, or of an unknown stream, is hidden from every
    restricted cell, and from Bx3, which sees no frame at all (``visibility.FRAMELESS_CELLS``)."""
    if cell in FRAMELESS_CELLS:
        return False
    if VISIBILITY_OF_CELL[cell] == "full":
        return True
    t_s = meta.get("t_s")
    stream = STREAM_OF_FRAME.get(meta["stream"]) if "stream" in meta else "canonical"
    if isinstance(t_s, bool) or not isinstance(t_s, (int, float)) or stream is None:
        return False
    return frame_visible(cell, t_s=float(t_s), stream=stream)


def violation_frames(
    evidence: Evidence, cid: UUID, cell: CellId, times: Sequence[float]
) -> tuple[list[Frame], list[float]]:
    """The frames served for ``times`` that the cell may see (``frame_shown``), in time then camera order, and the
    times no such frame was served for."""
    if not times:
        return [], []
    frames = [f for f in evidence.frames(cid, None, list(times)) if frame_shown(cell, f[2])]
    return frames, [t for t in times if not any(_serves(f[2], t) for f in frames)]


def _serves(meta: dict[str, Any], t: float) -> bool:
    """A frame serves ``t`` if it was served for it, or is a canonical frame at it."""
    return t in meta.get("requested_t_s", ()) or (
        "stream" not in meta and abs(float(meta.get("t_s", math.nan)) - t) < 1e-6
    )


def critic_bundle(
    cand: Candidate,
    cell: CellId,
    *,
    findings: Sequence[LedgerFinding] = (),
    evidence: Evidence | None = None,
) -> list[dict[str, Any]]:
    """The functional critic's input for one executed candidate, at the cell's visibility: the gate
    report, stale marks and resolved marks of earlier findings (``ledger.resolved``: blocking, about a gate
    this candidate passes), the telemetry summary and the violation-time frames.  MA's critic and
    S*-struct's pushed bundle are both built here."""
    assert cand.report is not None
    view = visible_report(cand.report, cell)
    stale = {f.finding_id: stale_prefixes(f, cand.spec) for f in findings}
    passing = passed_gates(view)
    blocks = [
        _text(
            {
                "candidate_id": str(cand.candidate_id),
                "parent_id": str(cand.parent_id) if cand.parent_id else None,
                "gate_report": view.model_dump(mode="json"),
                "stale_findings": {k: v for k, v in stale.items() if v},
                "resolved_findings": sorted(f.finding_id for f in findings if resolved(f, passing)),
            }
        )
    ]
    if evidence is not None:
        if VISIBILITY_OF_CELL[cell] == "full":
            # The summary covers the whole episode (min, max, first crossings, contacts): only a
            # cell that sees the time-resolved gates may see it (03 §10.1; MA-static and
            # MA-verdict must not).
            blocks.append(
                _text(
                    {
                        "telemetry_summary": evidence.telemetry_summary(
                            cand.candidate_id, None, None, 0
                        )
                    }
                )
            )
        times = violation_times(view, cell)
        frames, not_captured = violation_frames(evidence, cand.candidate_id, cell, times)
        for label, png, metrics in frames[:MAX_FRAMES]:
            blocks.append(_text(f"Image: {label} {json.dumps(metrics, sort_keys=True)}"))
            blocks.append(_image(png))
        shown = frames[:MAX_FRAMES]
        over_cap = [
            t for t in times if t not in not_captured and not any(_serves(f[2], t) for f in shown)
        ]
        if not_captured or over_cap:
            # say so rather than leave the critic to guess why a violation has no frame
            blocks.append(
                _text(
                    {
                        "violation_frames": {
                            "none_captured_near_t_s": not_captured,
                            "over_the_frame_cap_t_s": over_cap,
                            "frame_cap": MAX_FRAMES,
                        }
                    }
                )
            )
    return blocks


@dataclass
class Workspace:
    """The deterministic side of the single-agent cells: candidates, validation, execution, caps."""

    cell: CellId
    budget: Budget
    execute: Executor
    catalogue: Catalogue
    goal: GoalSpec
    evidence: Evidence | None = None
    candidates: dict[UUID, Candidate] = field(default_factory=dict)
    pending: set[UUID] = field(default_factory=set)
    final: Candidate | None = None
    best_so_far: Candidate | None = None
    rejections: int = 0
    rejected: list[PatchRejection] = field(default_factory=list)
    track: Literal["R", "G"] = "R"  # Track R starts from the shared seeded root, never from nothing
    pushed: Callable[[Candidate], None] | None = None  # S*-struct: push the critic bundle

    def add_root(self, cand: Candidate) -> None:
        self.candidates[cand.candidate_id] = cand

    def _get(self, raw: Any) -> Candidate:
        try:
            return self.candidates[UUID(str(raw))]
        except (KeyError, ValueError):
            raise KeyError(f"no candidate {raw!r}") from None

    def dispatch(self, name: str, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        """Run one tool call; returns the tool_result content and the candidate it concerns."""
        if name not in TOOL_NAMES:
            return [_text({"error": f"unknown tool {name!r}"})], None
        try:
            return getattr(self, f"_t_{name}")(args)
        except (KeyError, ValueError, TypeError) as exc:
            return [_text({"error": str(exc)})], None

    def _t_list_candidates(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        rows = []
        for c in self.candidates.values():
            view = c.view
            rows.append(
                {
                    "candidate_id": str(c.candidate_id),
                    "parent_id": str(c.parent_id) if c.parent_id else None,
                    "kind": c.kind,
                    "executed": c.executed,
                    "pending": c.candidate_id in self.pending,
                    "visible_valid": bool(view and visible_valid(view)),
                    "q_det": list(q_det(view)) if view else None,
                    "failed_gates": sorted(
                        g.gate for g in view.gates if g.hard and g.passed is False
                    )
                    if view
                    else [],
                }
            )
        return [
            _text(
                {
                    "candidates": rows,
                    "executions_left": self.budget.caps.in_loop_executions - self.budget.executions,
                }
            )
        ], None

    def _t_validate_patch(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        if "scene" in args:
            return self._root(args)
        if "parent_id" not in args or "ops" not in args:
            raise ValueError(
                "a patch needs parent_id and ops (a Track G root: scene, no parent_id)"
            )
        parent = self._get(args["parent_id"])
        patch = ScenePatch.model_validate(
            {
                "parent_id": str(parent.candidate_id),
                "ops": args["ops"],
                "declared_events": args.get("declared_events", []),
            }
        )
        try:
            child = validate_patch(
                parent.spec,
                patch,
                catalogue=self.catalogue,
                write_map=WRITE_MAPS["all"],
                role="all",
                root_id=parent.root_id,
                goal=self.goal,
                seen_spec_hashes={c.spec_sha256 for c in self.candidates.values()},
            )
        except PatchRejectedError as exc:
            self.rejections += 1
            self.rejected.append(exc.to_rejection())
            return [_text({"rejected": self.rejected[-1].model_dump(mode="json")})], str(
                parent.candidate_id
            )
        kind: ChildKind = (
            "refine" if parent.view is not None and visible_valid(parent.view) else "debug"
        )
        cand = Candidate(
            uuid4(), child.spec, child.spec_sha256, parent.root_id, parent.candidate_id, kind, 0
        )
        if (
            child.diff is not None
        ):  # the conformance check: S*'s declared events (it states no gate)
            cand.declared_events = sorted(e.value for e in child.diff.declared)
        self.candidates[cand.candidate_id] = cand
        self.pending.add(cand.candidate_id)
        events = sorted(e.value for e in child.diff.events) if child.diff is not None else []
        return [_text({"candidate_id": str(cand.candidate_id), "events": events})], str(
            cand.candidate_id
        )

    def _root(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        """A root from nothing (Track G): the shared validator's root checks, as MA's planners'
        roots get in the scheduler."""
        if args.get("parent_id") is not None or args.get("ops"):
            raise ValueError("a root has a scene and no parent_id or ops")
        if self.track != "G":
            raise ValueError("Track R starts from the shared seeded root: no roots from nothing")
        try:
            child = validate_root(
                args["scene"],
                catalogue=self.catalogue,
                goal=self.goal,
                seen_spec_hashes={c.spec_sha256 for c in self.candidates.values()},
            )
        except PatchRejectedError as exc:
            self.rejections += 1
            self.rejected.append(exc.to_rejection())
            return [_text({"rejected": self.rejected[-1].model_dump(mode="json")})], None
        cid = uuid4()
        cand = Candidate(cid, child.spec, child.spec_sha256, cid, None, "root", 0)
        self.candidates[cid] = cand
        self.pending.add(cid)
        return [_text({"candidate_id": str(cid), "kind": "root"})], str(cid)

    def _t_submit_job(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        if cand.candidate_id not in self.pending:
            return [
                _text(
                    {
                        "error": "only a pending (validated, not yet executed) candidate can be submitted"
                    }
                )
            ], None
        blocked = self.budget.execution_blocked()
        if blocked is not None:
            return [_text({"error": f"cap reached: {blocked}"})], None
        cand.calls_before = (
            self.budget.model_calls
        )  # as the scheduler stamps it (H-R's masking split, C2's token axis)
        report = self.execute(cand.spec, cand.candidate_id)
        cand.exec_index = self.budget.executions
        self.budget.record_execution(report.worker_seconds)
        cand.report = report
        cand.view = visible_report(report, self.cell)
        self.pending.discard(cand.candidate_id)
        if self.pushed is not None:
            self.pushed(cand)
        failed = sorted(g.gate for g in cand.view.gates if g.hard and g.passed is False)
        return [
            _text(
                {
                    "candidate_id": str(cand.candidate_id),
                    "visible_valid": visible_valid(cand.view),
                    "failed_gates": failed,
                }
            )
        ], str(cand.candidate_id)

    def _t_read_gate_report(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        if cand.view is None:
            return [_text({"error": "not executed"})], None
        return [_text(cand.view.model_dump(mode="json"))], str(cand.candidate_id)

    def _need_evidence(self, cand: Candidate) -> Evidence:
        if self.evidence is None or cand.report is None:
            raise ValueError("no evidence for an unexecuted candidate")
        return self.evidence

    def _t_read_telemetry_summary(
        self, args: dict[str, Any]
    ) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        ev = self._need_evidence(cand)
        rows = min(int(args.get("raw_rows", 0)), MAX_RAW_ROWS)
        return [
            _text(
                ev.telemetry_summary(
                    cand.candidate_id, args.get("columns"), args.get("window"), rows
                )
            )
        ], str(cand.candidate_id)

    def _t_view_frames(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        ev = self._need_evidence(cand)
        blocks: list[dict[str, Any]] = []
        for label, png, metrics in ev.frames(
            cand.candidate_id, args.get("cameras"), args.get("times")
        )[:MAX_FRAMES]:
            blocks.append(_text(f"Image: {label} {json.dumps(metrics, sort_keys=True)}"))
            blocks.append(_image(png))
        return blocks or [_text({"frames": []})], str(cand.candidate_id)

    def _t_read_mask_stats(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        return [
            _text(self._need_evidence(cand).mask_stats(cand.candidate_id, str(args["frame"])))
        ], str(cand.candidate_id)

    def _t_read_logs(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        text = self._need_evidence(cand).logs(cand.candidate_id, str(args["kind"]))
        return [_text(text[:LOG_CHARS])], str(cand.candidate_id)

    def _t_submit_final(self, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        cand = self._get(args["candidate_id"])
        if args.get("declare_only"):
            if cand.report is None:
                return [_text({"error": "only an executed candidate can be the best so far"})], None
            self.best_so_far = cand
            return [_text({"best_so_far": str(cand.candidate_id)})], str(cand.candidate_id)
        # Accepted only if the recomputed gates pass: the model's claim decides nothing.
        if cand.view is None or not visible_valid(cand.view):
            return [
                _text({"accepted": False, "reason": "the candidate does not pass every gate"})
            ], str(cand.candidate_id)
        self.final = cand
        return [_text({"accepted": True})], str(cand.candidate_id)


@dataclass(frozen=True)
class TurnResponse:
    content: list[dict[str, Any]]  # the assistant's blocks as returned (thinking, text, tool_use)
    input_tokens_total: int
    usd: Decimal
    stop_reason: str


TurnModel = Callable[[dict[str, Any]], TurnResponse]
MAX_FAILED_TURNS: Final = 3  # consecutive turns without a usable reply end the run


class TurnFailed(Exception):
    """A turn gave no usable reply (the provider rejected it, or it may have been processed but
    returned nothing): nothing is appended to the context; the turn and its charge still count."""

    def __init__(self, message: str, *, usd: Decimal, outcome: str) -> None:
        super().__init__(message)
        self.usd = usd
        self.outcome = outcome


@dataclass
class SingleAgentResult:
    selected: Candidate | None
    selection_rule: str
    stop_reason: str
    turns: int
    masking_events: int


def run_single_agent(ws: Workspace, ctx: ContextManager, model: TurnModel) -> SingleAgentResult:
    """S*'s loop: one request per turn, tool calls dispatched in order, results appended."""
    stop = "turn cap"
    failures = 0
    while True:
        if ws.budget.call_blocked(1) is not None:
            stop = f"cap: {ws.budget.binding}"
            break
        try:
            request = ctx.prepare()
        except ContextOverflow:
            stop = "cap: context"
            break
        try:
            resp = model(request)
        except TurnFailed as exc:
            # No usable reply: the turn and its charge count, nothing enters the context.
            ws.budget.record_calls(1, exc.usd, turns=1)
            failures += 1
            if failures >= MAX_FAILED_TURNS:
                stop = f"provider failure: {exc.outcome}"
                break
            continue
        failures = 0
        ws.budget.record_calls(1, resp.usd, turns=1)
        ctx.record_usage(resp.input_tokens_total)
        ctx.assistant(resp.content)
        uses = [b for b in resp.content if b.get("type") == "tool_use"]
        if not uses:
            ctx.user(NUDGE)
            continue
        results: list[dict[str, Any]] = []
        last_cid: str | None = None
        last_tool = uses[-1]["name"]
        for use in uses:
            blocks, cid = ws.dispatch(use["name"], dict(use.get("input") or {}))
            results.append({"type": "tool_result", "tool_use_id": use["id"], "content": blocks})
            last_cid = cid or last_cid
        ctx.tool_results(results, candidate_id=last_cid, tool=last_tool)
        if ws.final is not None:
            stop = "accepted submit_final"
            break
    return SingleAgentResult(
        *select_single_agent(ws),
        stop_reason=stop,
        turns=ws.budget.turns,
        masking_events=len(ctx.events),
    )


def select_single_agent(ws: Workspace) -> tuple[Candidate | None, str]:
    """06 §3: an accepted submit_final; else S*'s last declared best so far, S*-struct's highest
    Q_det; else the highest Q_det of anything built."""
    if ws.final is not None:
        return ws.final, "accepted submit_final"
    if ws.cell == "S*" and ws.best_so_far is not None:
        return ws.best_so_far, "last declared best_so_far"
    executed = [c for c in ws.candidates.values() if c.view is not None]
    if not executed:
        return None, "nothing built"
    best = max(executed, key=lambda c: q_det(c.view) if c.view else (-1, 0.0))
    return best, "highest Q_det"
