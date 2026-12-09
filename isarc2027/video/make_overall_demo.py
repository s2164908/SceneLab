"""The ``overall_demo`` (tasks V10a, V10b): the 3-5 min demo assembled from the delivered,
record-checked single clips and six new text cards, in the order of Q29 (PM-revised; approved by
the user unchanged as U23):

1. the need card;
2. the RQ1 card, then ``system_walkthrough`` rebuilt: its three U21 cards unchanged, the
   ``pipe_a_vs_d`` chase cut to a 20 s window, and ``pipe_d_lineage`` (without its reason card)
   cut to one 20 s side-by-side chase window by the same evidence rule (U26, the user's review of
   cut 1: no interior still pairs anywhere in the demo; the window lies inside the clip's
   side-by-side frames only);
3. the RQ2 card, then ``physics_montage`` (its U11 opening card redrawn at its U16 length, 4 s,
   since the clip's own is 3 s; then a 5 s window of each of its nine segments; the U11 captions
   are burned in the frames, so a cut keeps them), ``site_tasks``
   (prompt cards and end card whole, an 8 s window of each episode) and ``physics_fix`` (its card
   whole, a 10 s window);
4. the RQ3 card, then ``adversarial`` (opening and end cards whole, a 10 s window);
5. the results card and 6. the end card.

Every card is U16 (up the longer of 4 s and one second per 20 characters; U23: no exceptions):
the new ones by construction, a redrawn one likewise, and every card cut whole from a delivered
clip is checked against its own text (``check_card_lengths``). Shortening comes only from the
windows. Every frame range of a delivered clip is read from that clip's provenance,
never typed here; every delivered mp4 is checked against its pinned sha256 and its provenance
first. Each window is placed around the decisive moment read from the recording's stored
evidence (``window_*`` below, one small function per source kind); where the evidence is missing
the window falls back to the centre of the episode, and the plan says so.

Results card: values from new-repo ``origin/main`` ``data/derived/pilot.json``, ``stage31.json``
and ``site.json`` (``git show``, commit recorded), rendered by the paper's own macro formatter
(``analysis.paper_numbers.format_value`` with the registry entry of the macro: ``\\PilotAOneRate``
etc.), the LaTeX percent sign then written as ``%``. The guard refuses unless the rendered values
are exactly ``EXPECTED_VALUES`` (the notes' 55% / 91% / 0% / 68% / 81%, 49/81, 21/27, 47/30), the
derived files agree with themselves (rates = k/n, 3.1 task sets sum to the totals, every required
adversarial class detected), and the composed card paragraphs are exactly ``APPROVED_LINES``.

Approval: the card text was approved unchanged by the user as U23 (Q29, 11/04);
``APPROVED_LINES`` is that text, and ``render`` refuses unless ``APPROVED_DECISION`` names it.
``--plan-only`` runs every check and writes the plan (parts, windows with their evidence, card
texts and lengths, values) as JSON below ``VIDEO_ROOT/raw/overall_demo/``; no picture.

The demo is ``TOTAL_FRAMES`` long (7045 frames, 281.8 s, as review cut 1: U26 changes only what
the lineage's 20 s show); a plan of any other length is refused.

Render the review cut to ``VIDEO_ROOT/final/review/`` (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_overall_demo --threads 2

or, with ``--final``, the final cut and the delivery (``video.final_delivery``): every source of
the delivery is checked against its pin first (``final_delivery.check_sources``; a refusal leaves
``final/`` untouched), then the demo is rendered as ``VIDEO_ROOT/final/overall_demo.mp4`` and
``overall_demo.json`` (only its stills and contact sheet in ``final/overall_demo/``; the
intermediates in ``FINAL_WORK``, outside ``final/``), the delivered single clips byte-copied,
sha-checked, to ``final/clips/`` and ``final/README.md`` generated from the provenance files.
``--out-dir`` puts all of it in another folder below ``VIDEO_ROOT`` instead of ``final/``,
``--work-dir`` the intermediates elsewhere.

All parts are joined in one re-encode (``compose.concat`` with ``Cut`` parts): one more lossy
generation of each delivered clip at crf 14 (ruling R18).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final

from analysis import paper_numbers
from video import clip_common as cc
from video import final_delivery, manifest, preflight, replay_common
from video.clip_common import dig
from video.compose import Cut, concat, contact_sheet, title_card
from video.encode import OUT_FPS, extract_frame
from video.make_adversarial import check_derived as check_adversarial_derived
from video.make_physics_montage import find_event
from video.make_system_walkthrough import (
    SourceClip,
    check_alignment,
    lineage_range,
    load_source,
)

CLIP_ID: Final = "overall_demo"
# U23: the review cut goes to VIDEO_ROOT/final/review/ (not final/overall_demo.mp4, which waits for
# the user's review comments).
REVIEW_DIR: Final = ("final", "review")
REVIEW_NAME: Final = "overall_demo-review1"
# The final cut (after the user's review of cut 1, U26): VIDEO_ROOT/final/overall_demo.mp4.
FINAL_DIR: Final = ("final",)
FINAL_NAME: Final = CLIP_ID
# The final cut's intermediates (card clips, alignment frames): outside final/ (R-V45).
FINAL_WORK: Final = ("raw", CLIP_ID, "final-work")
DECISION: Final = "Q29"
# The user's decision approving the Q29 text (11/04 ~00:40, unchanged). Nothing with the card text
# is rendered unless this is set.
APPROVED_DECISION: str | None = "U23"
DEFAULT_MANIFEST: Final = Path(__file__).with_name("clips.yaml")
DEFAULT_REF: Final = "origin/main"

WALKTHROUGH, A_VS_D, LINEAGE = "system_walkthrough", "pipe_a_vs_d", "pipe_d_lineage"
MONTAGE, SITE, FIX, ADVERSARIAL = "physics_montage", "site_tasks", "physics_fix", "adversarial"
# The delivered clips this one is made from: the sha256 of each mp4 as delivered (and as its
# provenance's output.sha256 says).
SOURCE_SHA256: Final = {
    WALKTHROUGH: "76f544f511cbb80a3b7528bf7c0bbb8308d35ce56ab0c13e250e2790f2026886",
    A_VS_D: "8f07c0d5da6677f7a34a68d7abec8a16cbf0c84d04e3e5cd9aed2c1133097287",
    LINEAGE: "2fa58020c548a89ce9712249528ae2e742c450b5d34a6c1359d9e5370051ed35",
    MONTAGE: "17eff3bb81338b090d3897fe2cb323af9568df9ee4d4cd6094ab68f4c9912e92",
    SITE: "fb6394b32fb12ccfde2648ca164f37ab2836778eb7b5b0e9ed676541bea7861d",
    FIX: "a2dc00cecd8c2094963f43304c0e593cecb032ccde386dd5998b4fc67388931a",
    ADVERSARIAL: "8c622e495d97d540a98087acfe95cf0825fffe9ec3b54a05a589790d3823331a",
}

# Q29's windows, in frames (25 fps).
WALKTHROUGH_CLIP_FRAMES: Final = 20 * OUT_FPS  # each of the walkthrough's two clips
MONTAGE_FRAMES: Final = 5 * OUT_FPS  # per capability
SITE_FRAMES: Final = 8 * OUT_FPS  # per episode
FIX_FRAMES: Final = 10 * OUT_FPS
ADVERSARIAL_FRAMES: Final = 10 * OUT_FPS
PIPE_AFTER_FRAMES: Final = 4 * OUT_FPS  # a pipe window ends 4 s after the robot reaches the goal
MONTAGE_LEAD_FRAMES: Final = 3 * OUT_FPS  # the event 3 s into the 5 s (the 7 s segment's centre)
STAGE31_FIRST_FRAME: Final = 1  # frame 0 of a Stage 3.1 capture is the dark render warm-up
# The demo's length: review cut 1's (U26 keeps everything else of it, length included).
TOTAL_FRAMES: Final = 7045

# The results values as the notes give them (Q29); the guard compares the rendered ones with these.
EXPECTED_VALUES: Final = {
    "A1": "55%",
    "D1": "91%",
    "A2": "0%",
    "D2": "68%",
    "D1_matched": "81%",
    "exec_pass": "49",
    "exec_cells": "81",
    "site_pass": "21",
    "site_runs": "27",
    "forgeries": "47",
    "required": "30",
}
# Each value and the paper macro (analysis.paper_numbers.NUMBERS) it is rendered as.
MACROS: Final = {
    "A1": "PilotAOneRate",
    "D1": "PilotDOneRate",
    "A2": "PilotATwoRate",
    "D2": "PilotDTwoRate",
    "D1_matched": "PilotDOneMatchedV",
    "exec_pass": "ExecPass",
    "exec_cells": "ExecCells",
    "site_pass": "SitePassTotal",
    "site_runs": "SiteRunsTotal",
    "forgeries": "AdversarialForgeries",
    "required": "AdversarialCaseCount",
}
DERIVED: Final = {
    "pilot.json": "data/derived/pilot.json",
    "stage31.json": "data/derived/stage31.json",
    "site.json": "data/derived/site.json",
}

# The six new cards (Q29 text, PM-revised, approved as U23), in order of appearance; {} from EXPECTED_VALUES.
CARD_TEMPLATES: dict[str, tuple[str, ...]] = {
    "need": (
        "Construction uses VR and simulation for hazard-recognition training, planning and"
        " inspection, but scenes are mostly hand-built.",
        "SceneLab has LLM agents write scenes, builds and runs them in Unity, and recomputes"
        " verdicts from rendered images and telemetry.",
    ),
    "rq1": ("RQ1: What do several agents gain over one, and at what cost?",),
    "rq2": (
        "RQ2: How can physics be brought into generation so that falls, braking and"
        " pick-and-place behave credibly?",
    ),
    "rq3": ("RQ3: How is a plausible but wrong scene caught?",),
    "results": (
        "Pipe-task pilot, share of runs the gates accepted: single agent A {A1} vs multi-agent D"
        " {D1} in phase 1, {A2} vs {D2} in phase 2; in phase 1, retrying A at equal spend would be"
        " expected to reach {D1_matched}.",
        "Stage 3.1 physics benchmark: {exec_pass} of {exec_cells} runs passed; construction-site"
        " tasks: {site_pass} of {site_runs} runs passed.",
        "Forged evidence: all {forgeries} forgeries were detected, covering all {required}"
        " required case classes.",
        "All results are from simulation and descriptive.",
    ),
    "end": ("Internal review copy, not for public release before the ISARC 2027 results.",),
}
# Every paragraph of the new cards, filled, in order: typed from task-V10-notes.md (Q29).
# A delivered card redrawn at its U16 length (R-V42): its lines as the clip's provenance gives
# them, which must be exactly the text approved under the decision named here.
REDRAWN_CARDS: Final = {
    # physics_montage's opening card (U11, approved 11/03); delivered at 3 s, U16 asks 4 s
    "montage_opening": (("Stage 3.1 physics capabilities", "Real Unity recordings, real time"), "U11"),
}

# U23: approved by the user unchanged (11/04).
APPROVED_LINES: tuple[str, ...] = (
    "Construction uses VR and simulation for hazard-recognition training, planning and"
    " inspection, but scenes are mostly hand-built.",
    "SceneLab has LLM agents write scenes, builds and runs them in Unity, and recomputes verdicts"
    " from rendered images and telemetry.",
    "RQ1: What do several agents gain over one, and at what cost?",
    "RQ2: How can physics be brought into generation so that falls, braking and pick-and-place"
    " behave credibly?",
    "RQ3: How is a plausible but wrong scene caught?",
    "Pipe-task pilot, share of runs the gates accepted: single agent A 55% vs multi-agent D 91% in"
    " phase 1, 0% vs 68% in phase 2; in phase 1, retrying A at equal spend would be expected to"
    " reach 81%.",
    "Stage 3.1 physics benchmark: 49 of 81 runs passed; construction-site tasks: 21 of 27 runs"
    " passed.",
    "Forged evidence: all 47 forgeries were detected, covering all 30 required case classes.",
    "All results are from simulation and descriptive.",
    "Internal review copy, not for public release before the ISARC 2027 results.",
)


class OverallRefused(ValueError):
    """A source, a value or a window the overall demo must not be built from, with what is wrong."""


class ApprovalPending(RuntimeError):
    """The card text is not approved yet: nothing with it may be rendered."""


# =============================================================================================
# windows: one small function per source kind
# =============================================================================================


def window_pipe(goal_frames: Sequence[int], count: int, window_frames: int) -> tuple[int, int]:
    """A pipe chase (both sides of a side by side): the window ends ``PIPE_AFTER_FRAMES`` after the
    later of the two sides reaches the goal, so it shows the travel through the pipe that gate H
    judges and the arrival; clamped inside the episode."""
    anchor = max(goal_frames)
    return cc.choose_window(anchor, count, window_frames, window_frames - PIPE_AFTER_FRAMES)


def window_montage(event_offset: int, segment_frames: int, window_frames: int) -> tuple[int, int]:
    """Inside one delivered montage segment (offsets from the segment's first frame): the event
    ``MONTAGE_LEAD_FRAMES`` in, clamped to the segment. A segment whose event is 4 s in (the
    montage's own lead) gets exactly its centre."""
    return cc.choose_window(event_offset, segment_frames, window_frames, MONTAGE_LEAD_FRAMES)


def window_centred(
    event_frame: int, count: int, window_frames: int, first_frame: int = STAGE31_FIRST_FRAME
) -> tuple[int, int]:
    """A Stage 3.1 / site episode: the decisive event (stop, release) at the window's centre,
    clamped to the usable frames (frame 0, the warm-up, is never the first)."""
    return cc.choose_window(event_frame, count, window_frames, window_frames // 2, first_frame)


def window_two_events(
    frames: Sequence[int], count: int, window_frames: int, first_frame: int = STAGE31_FIRST_FRAME
) -> tuple[int, int]:
    """A side by side of two executions (physics_fix): centred on the midpoint of both sides'
    events, so the failed and the successful placement are both in; ValueError if they cannot be
    (then the caller centres on one)."""
    low, high = min(frames), max(frames)
    if high - low >= window_frames:
        raise ValueError(f"events at frames {low} and {high} do not fit in {window_frames} frames")
    start, end = window_centred((low + high) // 2, count, window_frames, first_frame)
    if not (start <= low and high < end):
        raise ValueError(f"events at frames {low} and {high} are not both in [{start}, {end})")
    return start, end


def window_fallback(count: int, window_frames: int, first_frame: int = 0) -> tuple[int, int]:
    """When the evidence for the moment is unavailable: the centre of the usable frames."""
    start = first_frame + (count - first_frame - window_frames) // 2
    if start < first_frame:
        raise ValueError(f"{count} frames are shorter than the window ({window_frames})")
    return start, start + window_frames


# --- evidence ---------------------------------------------------------------------------------


def pipe_goal(evidence_dir: Path) -> dict[str, Any]:
    """The first row of a pipe episode's ``telemetry.csv`` with ``goal_reached`` 1: step, time."""
    path = Path(evidence_dir) / "telemetry.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("goal_reached") == "1":
                return {
                    "kind": "goal_reached",
                    "t_s": float(row["sim_time_s"]),
                    "detail": f"step {row['step']}, robot_z {row['robot_z']}",
                    "file": cc.file_record(path),
                }
    raise ValueError(f"{path}: the robot never reaches the goal")


def stage31_event(capability: int, evidence_dir: Path) -> dict[str, Any]:
    """The montage's decisive event of ``capability`` (``EVENT_RULES``) in a recording's evidence."""
    event = find_event(capability, Path(evidence_dir))
    return {
        "kind": event.kind,
        "t_s": event.t,
        "detail": event.detail,
        "file": cc.file_record(Path(evidence_dir) / event.source),
    }


def event_frame(event: Mapping[str, Any], first_frame_t_s: float) -> int:
    return cc.time_to_frame(float(event["t_s"]), first_frame_t_s)


# =============================================================================================
# the parts
# =============================================================================================


@dataclass(frozen=True)
class Part:
    """One part of the demo: a new card (``card`` is its key) or ``count`` frames of the delivered
    clip ``source`` from frame ``start``."""

    id: str
    count: int
    source: str | None = None
    start: int = 0
    card: str | None = None
    what: str = ""
    window: Mapping[str, Any] | None = None
    u16_text: str | None = None  # a card cut whole from a clip: the text its U16 length is of

    @property
    def end(self) -> int:
        return self.start + self.count


def _need(ok: bool, problem: str) -> None:
    if not ok:
        raise OverallRefused(problem)


def _int(value: Any, what: str) -> int:
    _need(type(value) is int and value >= 0, f"{what} is {value!r}, not a frame number")
    return value


def window_record(
    *, source: str, start: int, end: int, rule: str, events: Mapping[str, Any], fallback: str | None = None
) -> dict[str, Any]:
    """What the provenance says of a window: source frames, seconds, the rule and its evidence."""
    return {
        "source_clip": source,
        "source_frames": [start, end - 1],
        "frames": end - start,
        "seconds": (end - start) / OUT_FPS,
        "rule": rule,
        "evidence": dict(events),
        "fallback": fallback,
    }


def _pipe_evidence(doc: Mapping[str, Any], roles: Sequence[str]) -> tuple[dict[str, Any], list[int], str | None]:
    events, frames_, missing = {}, [], []
    for role in roles:
        rec = dig(doc, "sources", "recordings", role) or {}
        t0 = dig(rec, "frames", "frames_json", "first_frame_t_s")
        try:
            event = pipe_goal(Path(rec["directory"]) / "evidence")
            frame = event_frame(event, float(t0))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            missing.append(f"{role}: {exc}")
            continue
        events[role] = {**event, "frame": frame, "first_frame_t_s": t0}
        frames_.append(frame)
    return events, frames_, ("; ".join(missing) or None)


def walkthrough_parts(walk: Mapping[str, Any], a_vs_d: SourceClip, lineage: SourceClip) -> list[Part]:
    """The rebuilt walkthrough: its three cards (frame ranges from its ``clip_frames``), the
    pipe_a_vs_d window and (U26) one pipe_d_lineage chase window of the same 20 s, placed by the
    same evidence rule inside the lineage clip's side-by-side frames only: none of its interior
    still pairs is in the demo."""
    starts, counts = dig(walk, "clip_frames", "starts") or {}, dig(walk, "clip_frames", "frames") or {}
    order = ["card_intro", "card_counts", A_VS_D, "card_selected", LINEAGE]
    _need(
        sorted(starts) == sorted(order) and sorted(counts) == sorted(order),
        f"{WALKTHROUGH}'s clip_frames do not name its five parts: {sorted(starts)}",
    )
    _need(
        cc.part_offsets([_int(counts[k], f"{WALKTHROUGH} {k} frames") for k in order])
        == [starts[k] for k in order]
        and sum(counts.values()) == dig(walk, "output", "frames"),
        f"{WALKTHROUGH}'s parts do not add up to its frames",
    )
    sources = {s.get("part", ""): s.get("source_sha256") for s in walk.get("segments") or []}
    _need(
        {a_vs_d.sha256, lineage.sha256} <= set(sources.values()),
        f"{WALKTHROUGH} was not made from these pipe clips",
    )
    card_start, rest = lineage_range(lineage)
    _need(counts[A_VS_D] == a_vs_d.frames and counts[LINEAGE] == rest, f"{WALKTHROUGH}'s pipe parts are not these clips")
    # lineage_range has checked card + side by side + 3 still pairs = the clip; the side by side is
    # the frames right after the card, the still pairs follow it
    chase = _int(dig(lineage.provenance, "window_rule", "parts", "side_by_side_frames"), f"{LINEAGE} side by side")
    _need(
        WALKTHROUGH_CLIP_FRAMES <= chase,
        f"{LINEAGE}'s side by side ({chase} frames) is shorter than the {WALKTHROUGH_CLIP_FRAMES}-frame window",
    )

    def pipe_window(doc, roles, count, frames_wanted, source, share=""):
        events, goal_frames, missing = _pipe_evidence(doc, roles)
        if missing is None:
            start, end = window_pipe(goal_frames, count, frames_wanted)
            rule = (
                f"pipe{share}: ends 4 s after the later goal_reached (telemetry.csv) of the two"
                " sides, showing the travel gate H judges and the arrival"
            )
            return start, end, window_record(source=source, start=start, end=end, rule=rule, events=events)
        start, end = window_fallback(count, frames_wanted)
        return start, end, window_record(
            source=source, start=start, end=end, rule="fallback: centre", events=events, fallback=missing
        )

    a_start, a_end, a_window = pipe_window(a_vs_d.provenance, ["a_final", "d_winner"], a_vs_d.frames, WALKTHROUGH_CLIP_FRAMES, A_VS_D)
    share = (
        f" (U26: the lineage clip's whole {WALKTHROUGH_CLIP_FRAMES / OUT_FPS:g} s are this one"
        " side-by-side chase window, inside its side-by-side frames only; none of its interior"
        " still pairs)"
    )
    c_start, c_end, c_window = pipe_window(
        lineage.provenance, ["d_root", "d_winner"], chase, WALKTHROUGH_CLIP_FRAMES, LINEAGE, share
    )
    _need(
        0 <= c_start and c_end <= chase and c_end - c_start == WALKTHROUGH_CLIP_FRAMES,
        f"{LINEAGE}'s window [{c_start}, {c_end}) is not {WALKTHROUGH_CLIP_FRAMES} frames of its side by side",
    )
    texts = {
        key: "\n".join(dig(walk, "on_screen_text", "cards", key, "paragraphs") or [])
        for key in ("intro", "counts", "selected")
    }
    w = WALKTHROUGH
    return [
        Part("walkthrough.card_intro", counts["card_intro"], w, starts["card_intro"], what="U21 card 1, whole", u16_text=texts["intro"]),
        Part("walkthrough.card_counts", counts["card_counts"], w, starts["card_counts"], what="U21 card 2, whole", u16_text=texts["counts"]),
        Part("walkthrough.pipe_a_vs_d", a_end - a_start, A_VS_D, a_start, what="pipe_a_vs_d, 20 s window", window=a_window),
        Part("walkthrough.card_selected", counts["card_selected"], w, starts["card_selected"], what="U21 card 4, whole", u16_text=texts["selected"]),
        Part(
            "walkthrough.lineage_chase", c_end - c_start, LINEAGE, card_start + c_start,
            what=f"pipe_d_lineage chase, {WALKTHROUGH_CLIP_FRAMES / OUT_FPS:g} s window (U26: no still pairs)",
            window={**c_window, "source_frames": [card_start + c_start, card_start + c_end - 1],
                    "episode_frames": [c_start, c_end - 1],
                    "side_by_side_frames": [card_start, card_start + chase - 1]},
        ),
    ]  # fmt: skip


def montage_opening_lines(doc: Mapping[str, Any]) -> list[str]:
    """The montage's opening card lines as its provenance gives them."""
    lines = dig(doc, "on_screen_text", "opening_card", "lines")
    _need(isinstance(lines, list) and all(isinstance(x, str) for x in lines), f"{MONTAGE}: no opening card lines")
    return list(lines)


def redrawn_card(key: str, lines: Sequence[str]) -> dict[str, Any]:
    """A delivered card drawn again at its U16 length: ``lines`` must be exactly the text approved
    under the decision ``REDRAWN_CARDS`` names (``cc.UnapprovedText`` otherwise); one line per
    entry, as the clip showed it."""
    approved, decision = REDRAWN_CARDS[key]
    cc.require_approved_lines(lines, approved, decision)
    joined = "\n".join(lines)
    return {
        "lines": list(lines),
        "decision": decision,
        "characters": len(joined),
        "seconds": cc.verbatim_card_seconds(joined),
        "frames": cc.verbatim_card_frames(joined),
    }


def check_card_lengths(parts: Sequence[Part]) -> list[dict[str, Any]]:
    """U16/U23 for every card cut whole from a delivered clip: its frames must be at least
    ``cc.verbatim_card_frames`` of its text. Refuses otherwise; returns what was checked."""
    checked, short = [], []
    for part in parts:
        if part.source is None or part.u16_text is None:
            continue
        _need(bool(part.u16_text.strip()), f"{part.id}: no text to measure its U16 length")
        need = cc.verbatim_card_frames(part.u16_text)
        checked.append({"part": part.id, "frames": part.count, "u16_frames": need, "characters": len(part.u16_text)})
        if part.count < need:
            short.append(f"{part.id} is {part.count} frames, U16 asks {need}")
    _need(not short, "cards shorter than U16: " + "; ".join(short))
    return checked


def montage_parts(doc: Mapping[str, Any]) -> list[Part]:
    """The montage's opening card (redrawn at its U16 length: ``montage_opening``) and a 5 s window
    of each of its nine segments (capabilities 1-9, in that order after the card in the clip), the
    event offset read from each segment's own window."""
    card = _int(dig(doc, "on_screen_text", "opening_card", "clip", "frames"), f"{MONTAGE} card")
    opening = redrawn_card("montage_opening", montage_opening_lines(doc))
    segments = doc.get("segments") or []
    _need([s.get("capability") for s in segments] == list(range(1, 10)), f"{MONTAGE}: not capabilities 1-9 in order")
    lengths = [_int(dig(s, "clip", "frames"), f"{MONTAGE} segment") for s in segments]
    _need(card + sum(lengths) == dig(doc, "output", "frames"), f"{MONTAGE}: card + segments are not its frames")
    parts = [
        Part(
            "montage.card", opening["frames"], card="montage_opening",
            what=f"U11 opening card, redrawn at its U16 length (the clip's own is {card} frames)",
        )
    ]  # fmt: skip
    for segment, first in zip(segments, cc.part_offsets([card, *lengths])[1:], strict=True):
        w = segment.get("window") or {}
        offset = _int(w.get("event_frame"), "event frame") - _int(w.get("start_frame"), "start frame")
        _need(w.get("frames") == segment["clip"]["frames"], f"{MONTAGE} c{segment['capability']}: window is not the segment")
        start, end = window_montage(offset, segment["clip"]["frames"], MONTAGE_FRAMES)
        record = window_record(
            source=MONTAGE, start=first + start, end=first + end,
            rule="montage: the recorded event 3 s into the 5 s, clamped to the segment (= the 7 s"
            " segment's centre when its event is 4 s in)",
            events={"segment": {"kind": dig(segment, "event", "kind"), "t_s": w.get("event_t_s"),
                    "detail": dig(segment, "event", "detail"), "offset_in_segment": offset,
                    "recording_frame": w.get("event_frame"), "source": dig(segment, "event", "source")}},
        )  # fmt: skip
        record["segment_frames"] = [start, end - 1]
        parts.append(Part(f"montage.c{segment['capability']}", end - start, MONTAGE, first + start,
                          what=f"capability {segment['capability']}, 5 s window", window=record))  # fmt: skip
    return parts


def _stage31_window(
    *, source: str, base: int, count: int, frames_wanted: int, capability: int,
    evidence_dirs: Mapping[str, Path], first_frame_t_s: float, two: bool = False,
) -> tuple[int, int, dict[str, Any]]:  # fmt: skip
    events, frames_, missing = {}, [], []
    for name, directory in evidence_dirs.items():
        try:
            event = stage31_event(capability, directory)
        except (OSError, ValueError, KeyError) as exc:
            missing.append(f"{name}: {exc}")
            continue
        events[name] = {**event, "frame": event_frame(event, first_frame_t_s), "first_frame_t_s": first_frame_t_s}
        frames_.append(events[name]["frame"])
    rule, fallback = "", None
    if not missing and two:
        try:
            start, end = window_two_events(frames_, count, frames_wanted)
            rule = "two executions: centred on the midpoint of both sides' events (both inside)"
        except ValueError as exc:
            fallback = str(exc)
            selected = [n for n in events if "(selected)" in n]
            _need(len(selected) == 1, f"{source}: not one side is named '(selected)': {list(events)}")
            start, end = window_centred(events[selected[0]]["frame"], count, frames_wanted)
            rule = "two executions: the events do not fit together; centred on the selected side's"
    elif not missing:
        start, end = window_centred(frames_[0], count, frames_wanted)
        rule = f"centred on the decisive event ({events[next(iter(events))]['kind']})"
    else:
        fallback = "; ".join(missing)
        start, end = window_fallback(count, frames_wanted, STAGE31_FIRST_FRAME)
        rule = "fallback: centre of the usable frames (evidence unavailable)"
    record = window_record(
        source=source, start=base + start, end=base + end, rule=rule, events=events, fallback=fallback
    )
    record["episode_frames"] = [start, end - 1]
    return start, end, record


def site_parts(doc: Mapping[str, Any]) -> list[Part]:
    """Each task's prompt card whole and an 8 s window of its episode, then the end card whole."""
    cells = dig(doc, "sources", "cells") or {}
    texts = dig(doc, "on_screen_text", "cells") or {}
    _need(len(cells) == 3, f"{SITE}: {len(cells)} cells, not 3")
    parts, at = [], 0
    for name, cell in sorted(cells.items(), key=lambda kv: dig(kv[1], "clip_frames", "card_start")):
        layout = cell.get("clip_frames") or {}
        card = _int(dig(texts, name, "card_frames"), f"{SITE} {name} card")
        start_ = _int(layout.get("card_start"), "card start")
        episode = _int(layout.get("episode_start"), "episode start")
        count = _int(layout.get("episode_frames"), "episode frames")
        _need(start_ == at and episode == start_ + card, f"{SITE} {name}: its parts are not contiguous")
        t0 = dig(cell, "episodes", "hazard", "frames_json", "first_frame_t_s")
        s, e, record = _stage31_window(
            source=SITE, base=episode, count=count, frames_wanted=SITE_FRAMES,
            capability=_int(cell.get("capability"), "capability"),
            evidence_dirs={"hazard": Path(cell["directory"]) / "evidence"}, first_frame_t_s=float(t0),
        )  # fmt: skip
        parts += [
            Part(f"site.{name}.card", card, SITE, start_, what="U14/U16 prompt card, whole",
                 u16_text=cell.get("prompt")),  # fmt: skip
            Part(f"site.{name}.episode", e - s, SITE, episode + s, what="8 s window", window=record),
        ]
        at = episode + count
    end_card = _int(dig(doc, "on_screen_text", "end_card", "frames"), f"{SITE} end card")
    _need(at + end_card == dig(doc, "output", "frames"), f"{SITE}: parts and end card are not its frames")
    end_text = "\n".join(dig(doc, "on_screen_text", "end_card", "lines") or [])
    return [*parts, Part("site.end_card", end_card, SITE, at, what="U14 end card, whole", u16_text=end_text)]


def fix_parts(doc: Mapping[str, Any]) -> list[Part]:
    """physics_fix's card whole and a 10 s window of execution 0 | execution 3."""
    layout = doc.get("clip_frames") or {}
    segments = doc.get("segments") or [{}]
    _need(segments[0].get("part") == "opening card", f"{FIX}: its first segment is not its card")
    card = _int(dig(segments[0], "clip", "frames"), f"{FIX} card")
    episode, count = _int(layout.get("episode_start"), "episode start"), _int(layout.get("episode_frames"), "frames")
    _need(layout.get("card_start") == 0 and episode == card and episode + count == dig(doc, "output", "frames"),
          f"{FIX}: card + episode are not its frames")  # fmt: skip
    recordings = dig(doc, "sources", "recordings") or {}
    _need(len(recordings) == 2, f"{FIX}: {len(recordings)} recordings, not 2")
    t0s = {dig(r, "episode", "frames_json", "first_frame_t_s") for r in recordings.values()}
    _need(len(t0s) == 1, f"{FIX}: the two recordings start at different times {t0s}")
    s, e, record = _stage31_window(
        source=FIX, base=episode, count=count, frames_wanted=FIX_FRAMES,
        capability=_int(dig(doc, "sources", "record", "capability"), "capability"),
        evidence_dirs={k: Path(r["directory"]) / "evidence" for k, r in sorted(recordings.items())},
        first_frame_t_s=float(t0s.pop()), two=True,
    )  # fmt: skip
    return [
        Part("physics_fix.card", card, FIX, 0, what="U20 card, whole",
             u16_text="\n".join(dig(doc, "on_screen_text", "card_paragraphs") or [])),  # fmt: skip
        Part("physics_fix.episode", e - s, FIX, episode + s, what="10 s window", window=record),
    ]


def adversarial_parts(doc: Mapping[str, Any]) -> list[Part]:
    """adversarial's opening card whole, a 10 s window of the episode, its end card whole."""
    layout = doc.get("clip_frames") or {}
    opening, episode = _int(layout.get("opening_start"), "opening"), _int(layout.get("episode_start"), "episode")
    count, end_start = _int(layout.get("episode_frames"), "frames"), _int(layout.get("end_start"), "end card")
    total = dig(doc, "output", "frames")
    _need(opening == 0 and end_start == episode + count and end_start < total, f"{ADVERSARIAL}: parts are not contiguous")
    rec = dig(doc, "sources", "recording") or {}
    s, e, record = _stage31_window(
        source=ADVERSARIAL, base=episode, count=count, frames_wanted=ADVERSARIAL_FRAMES,
        capability=_int(dig(doc, "sources", "record", "capability"), "capability"),
        evidence_dirs={"hazard": Path(rec.get("directory", "")) / "evidence"},
        first_frame_t_s=float(dig(rec, "episode", "frames_json", "first_frame_t_s")),
    )  # fmt: skip
    return [
        Part("adversarial.opening_card", episode, ADVERSARIAL, 0, what="U19 opening card, whole",
             u16_text="\n".join(dig(doc, "on_screen_text", "opening_paragraphs") or [])),  # fmt: skip
        Part("adversarial.episode", e - s, ADVERSARIAL, episode + s, what="10 s window", window=record),
        Part("adversarial.end_card", total - end_start, ADVERSARIAL, end_start, what="U19 end card, whole",
             u16_text="\n".join(dig(doc, "on_screen_text", "end_paragraphs") or [])),  # fmt: skip
    ]


# =============================================================================================
# the results values and the text
# =============================================================================================


def screen_text(latex: str) -> str:
    """A macro's LaTeX rendering as on-screen text: the escaped percent sign becomes ``%``; any
    other LaTeX (grouping, math minus) is refused."""
    text = latex.replace("\\%", "%")
    if "\\" in text or "$" in text:
        raise OverallRefused(f"{latex!r} is not plain text after the percent sign")
    return text


def results_values(derived: Mapping[str, Mapping[str, Any]]) -> tuple[dict[str, str], dict[str, Any], list[str]]:
    """``(values, facts, problems)``: the results card's values rendered by the paper's formatter
    from the macro registry, the raw numbers behind them, and what does not add up."""
    registry = {n.name: n for n in paper_numbers.NUMBERS}
    values, facts, problems = {}, {}, []
    for key, macro in MACROS.items():
        number = registry[macro]
        raw = dig(derived.get(number.source), *[str(p) for p in number.path])
        facts[key] = {"macro": macro, "file": number.source, "path": list(number.path), "value": raw}
        try:
            values[key] = screen_text(paper_numbers.format_value(raw, number.fmt, number.decimals))
        except (paper_numbers.PaperNumberError, OverallRefused) as exc:
            problems.append(f"{key} ({macro}): {exc}")
    stage31 = derived.get("stage31.json") or {}
    adversarial = stage31.get("adversarial") or {}
    pilot = derived.get("pilot.json") or {}
    for key, (c, phase) in {"A1": ("A", "1"), "D1": ("D", "1"), "A2": ("A", "2"), "D2": ("D", "2")}.items():
        cell = dig(pilot, "conditions", c, phase) or {}
        k, n, rate = cell.get("k"), cell.get("n"), cell.get("rate")
        facts[key].update(k=k, n=n)
        if not (type(k) is int and type(n) is int and n > 0 and isinstance(rate, (int, float))
                and abs(rate - k / n) < 1e-6):  # fmt: skip
            problems.append(f"{key}: rate {rate!r} is not k/n = {k!r}/{n!r}")
    sets = stage31.get("by_task_set") or {}
    sums = (sum(s.get("pass", 0) for s in sets.values()), sum(s.get("total", 0) for s in sets.values()))
    facts["by_task_set_sum"] = {"pass": sums[0], "total": sums[1], "sets": sorted(sets)}
    if sums != (dig(stage31, "totals", "pass"), dig(stage31, "totals", "cells")):
        problems.append(f"3.1 task sets sum to {sums[0]}/{sums[1]}, the totals say otherwise")
    if adversarial.get("n") != adversarial.get("required"):
        problems.append(
            f"adversarial: n (AdversarialCaseCount) {adversarial.get('n')!r} is not required"
            f" {adversarial.get('required')!r}"
        )
    try:
        problems += [f"adversarial: {p}" for p in check_adversarial_derived(adversarial)]
    except (KeyError, TypeError) as exc:
        problems.append(f"adversarial: {exc}")
    return values, facts, problems


def card_paragraphs(values: Mapping[str, str]) -> dict[str, list[str]]:
    return {key: [p.format(**values) for p in texts] for key, texts in CARD_TEMPLATES.items()}


def plan_text(
    values: Mapping[str, str], problems: Sequence[str], redrawn: Mapping[str, Sequence[str]] | None = None
) -> dict[str, Any]:
    """The burn guard (``OverallRefused`` / ``cc.UnapprovedText``) and every new card's paragraphs,
    lines and U16 length; and each redrawn delivered card (``redrawn``: key -> its lines from the
    clip's provenance, checked against ``REDRAWN_CARDS``)."""
    guard = list(problems)
    if dict(values) != EXPECTED_VALUES:
        diff = {k: values.get(k) for k in set(values) | set(EXPECTED_VALUES) if values.get(k) != EXPECTED_VALUES.get(k)}
        guard.append(f"rendered values differ from the expected ones: {diff}")
    if guard:
        raise OverallRefused("data guard: " + "; ".join(guard))
    paragraphs = card_paragraphs(values)
    burned = [p for texts in paragraphs.values() for p in texts]
    cc.require_approved_lines(burned, APPROVED_LINES, APPROVED_DECISION or f"{DECISION} (pending)")
    cards = {}
    for key, texts in paragraphs.items():
        joined = "\n".join(texts)
        cards[key] = {
            "paragraphs": texts,
            "lines": cc.spaced_card_lines(texts),
            "characters": len(joined),
            "seconds": cc.verbatim_card_seconds(joined),
            "frames": cc.verbatim_card_frames(joined),
        }
    redrawn_lines = {}
    for key, lines in (redrawn or {}).items():
        cards[key] = redrawn_card(key, lines)
        redrawn_lines[key] = list(lines)
    return {"cards": cards, "burned_lines": burned, "redrawn_lines": redrawn_lines}


# =============================================================================================
# the plan
# =============================================================================================


def assemble(cards: Mapping[str, Mapping[str, Any]], sections: Mapping[str, Sequence[Part]]) -> list[Part]:
    """Q29's order: need, RQ1, walkthrough, RQ2, montage, site, physics_fix, RQ3, adversarial,
    results, end. Refuses a card part that is not its U16 length (``check_card_lengths`` for the
    cards cut from a clip, the card's own frames for a drawn one)."""

    def card(key: str) -> Part:
        return Part(f"card.{key}", cards[key]["frames"], card=key, what=f"new card ({key}), U16")

    parts = [
        card("need"), card("rq1"), *sections[WALKTHROUGH], card("rq2"), *sections[MONTAGE],
        *sections[SITE], *sections[FIX], card("rq3"), *sections[ADVERSARIAL], card("results"), card("end"),
    ]  # fmt: skip
    check_card_lengths(parts)
    for part in parts:
        if part.card is not None:
            _need(part.card in cards and part.count == cards[part.card]["frames"],
                  f"{part.id}: not the U16 length of card {part.card!r}")  # fmt: skip
    return parts


def plan_document(parts: Sequence[Part], text: Mapping[str, Any]) -> dict[str, Any]:
    """Parts with their place in the demo, per-section durations, every window, the total."""
    starts = cc.part_offsets([p.count for p in parts])
    rows = []
    for part, first in zip(parts, starts, strict=True):
        row = {k: v for k, v in asdict(part).items() if v not in (None, "")}
        row.update(demo_frames=[first, first + part.count - 1], seconds=part.count / OUT_FPS)
        if part.source:
            row["source_frames"] = [part.start, part.end - 1]
        rows.append(row)
    sections: dict[str, int] = {}
    for part in parts:
        key = part.id if part.id.startswith("card.") else part.id.split(".")[0]
        sections[key] = sections.get(key, 0) + part.count
    total = sum(p.count for p in parts)
    return {
        "parts": rows,
        "sections_seconds": {k: v / OUT_FPS for k, v in sections.items()},
        "windows": [dict(p.window, part=p.id) for p in parts if p.window],
        "fallbacks": [p.id for p in parts if p.window and p.window.get("fallback")],
        "total_frames": total,
        "total_seconds": total / OUT_FPS,
        "total_minutes": round(total / OUT_FPS / 60, 3),
        "within_3_to_5_min": 180 <= total / OUT_FPS <= 300,
        "cards": text["cards"],
        "card_length_check": check_card_lengths(parts),
    }


@dataclass(frozen=True)
class Inputs:
    sources: Mapping[str, SourceClip]
    derived: Mapping[str, Mapping[str, Any]]
    derived_info: Mapping[str, Any]
    values: Mapping[str, str]
    facts: Mapping[str, Any]
    problems: Sequence[str]
    sections: Mapping[str, Sequence[Part]]  # clip id -> its parts, in order
    redrawn: Mapping[str, Sequence[str]]  # a delivered card drawn again: key -> its lines


def load_all(clips_root: Path, repo: Path, ref: str = DEFAULT_REF) -> Inputs:
    """Every delivered clip (pinned, against its provenance), the derived JSON at ``ref``, the
    values; and the parts (``OverallRefused`` on anything that does not add up)."""
    sources = {}
    for clip_id in SOURCE_SHA256:
        try:
            sources[clip_id] = load_source(clip_id, Path(clips_root), SOURCE_SHA256)
        except ValueError as exc:
            raise OverallRefused(str(exc)) from exc
    derived, info = {}, {}
    for name, path in DERIVED.items():
        try:
            derived[name], info[name] = cc.read_git_json(Path(repo), ref, path)
        except (replay_common.GitError, ValueError) as exc:
            raise OverallRefused(f"cannot read {ref}:{path}: {exc}") from exc
    values, facts, problems = results_values(derived)
    p = {k: s.provenance for k, s in sources.items()}
    sections = {
        WALKTHROUGH: walkthrough_parts(p[WALKTHROUGH], sources[A_VS_D], sources[LINEAGE]),
        MONTAGE: montage_parts(p[MONTAGE]),
        SITE: site_parts(p[SITE]),
        FIX: fix_parts(p[FIX]),
        ADVERSARIAL: adversarial_parts(p[ADVERSARIAL]),
    }
    redrawn = {"montage_opening": montage_opening_lines(p[MONTAGE])}
    return Inputs(sources, derived, info, values, facts, problems, sections, redrawn)


# =============================================================================================
# rendering (refused without the approval)
# =============================================================================================


def require_approval() -> str:
    if not APPROVED_DECISION:
        raise ApprovalPending(
            f"the card text of {DECISION} is not approved: nothing with it is rendered until the"
            " approval's decision id is set in APPROVED_DECISION"
        )
    return APPROVED_DECISION


def render(
    parts: Sequence[Part],
    text: Mapping[str, Any],
    source_paths: Mapping[str, Path],
    *,
    out_dir: Path,
    name: str,
    threads: int | None,
    work_dir: Path | None = None,
) -> dict[str, Any]:
    """The cards, one join of every part (cuts exact to the frame), the alignment check of every
    cut part, stills and a contact sheet (in ``out_dir/name/``). The intermediates go to
    ``work_dir`` (default ``out_dir/name/work``). Returns where things are and what was measured."""
    decision = require_approval()
    cc.require_approved_lines(text["burned_lines"], APPROVED_LINES, decision)
    for key, lines in text.get("redrawn_lines", {}).items():
        cc.require_approved_lines(lines, REDRAWN_CARDS[key][0], REDRAWN_CARDS[key][1])
    out_dir = Path(out_dir)
    preflight.check_output_path(out_dir)
    own = out_dir / name  # stills, contact sheet (and the intermediates unless work_dir is given)
    work = own / "work" if work_dir is None else Path(work_dir)
    preflight.check_output_path(work)
    cards = text["cards"]
    card_files = {
        key: title_card(card["lines"], work / f"card-{key}.mp4", card["seconds"], threads=threads)
        for key, card in cards.items()
    }
    for key, path in card_files.items():
        cc.clip_facts(path, cards[key]["frames"])
    items = [
        card_files[p.card] if p.card else Cut(source_paths[p.source], p.start, p.count)  # type: ignore[index]
        for p in parts
    ]
    final = out_dir / f"{name}.mp4"
    concat(items, final, threads=threads)
    starts = cc.part_offsets([p.count for p in parts])
    placed = [
        {"id": p.id, "source": source_paths[p.source], "source_start": p.start, "count": p.count, "final_start": s}
        for p, s in zip(parts, starts, strict=True)
        if p.source
    ]
    alignment = check_alignment(final, placed, work / "alignment")
    picks = [(s + p.count // 2, p.id) for p, s in zip(parts, starts, strict=True)]
    stills = [extract_frame(final, i, own / f"still-f{i:05d}.png") for i, _ in picks]
    sheet = contact_sheet(stills, [label for _, label in picks], own / "contact-sheet.png")
    return {
        "clip": final,
        "frames": sum(p.count for p in parts),
        "card_clips": {k: cc.clip_facts(v, cards[k]["frames"]) for k, v in card_files.items()},
        "alignment": alignment,
        "stills": [str(p) for p in stills],
        "contact_sheet": sheet,
        "decision": decision,
    }


# =============================================================================================
# command line
# =============================================================================================


def sources_block(inputs: Inputs) -> dict[str, Any]:
    return {
        clip_id: {
            "mp4": {**cc.file_record(s.path), "frames": s.frames, "pinned_sha256": SOURCE_SHA256[clip_id]},
            "provenance_json": cc.file_record(s.provenance_path),
            "provenance_tool_commit": dig(s.provenance, "tool", "commit"),
        }
        for clip_id, s in inputs.sources.items()
    }


def data_block(inputs: Inputs) -> dict[str, Any]:
    return {
        "derived": dict(inputs.derived_info),
        "values": dict(inputs.values),
        "expected_values": dict(EXPECTED_VALUES),
        "facts": dict(inputs.facts),
        "formatter": "analysis.paper_numbers.format_value with each macro's registry entry; '\\%' -> '%'",
        "guard": {
            "checks": [
                "rendered values equal EXPECTED_VALUES (55% / 91% / 0% / 68% / 81%, 49/81, 21/27, 47/30)",
                "pilot rates equal k/n for A and D in phases 1 and 2",
                "stage31 by_task_set pass/total sum to totals.pass/totals.cells",
                "stage31 adversarial adds up and every required class is detected (make_adversarial.check_derived),"
                " and n (AdversarialCaseCount, the card's 'required case classes') equals required",
                "the burned card paragraphs equal APPROVED_LINES (U23, clip_common.require_approved_lines)",
            ],
            "problems": list(inputs.problems),
        },
    }


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="video.make_overall_demo", description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--clips-root", default=None, help="the delivered clips (VIDEO_ROOT/clips)")
    parser.add_argument("--ref", default=DEFAULT_REF, help="where data/derived is read (git show)")
    parser.add_argument("--plan-out", default=None, help="the plan JSON (VIDEO_ROOT/raw/overall_demo/plan.json)")
    parser.add_argument("--out-dir", default=None, help="the render's folder (VIDEO_ROOT/final/review; with --final, VIDEO_ROOT/final)")
    parser.add_argument(
        "--work-dir", default=None,
        help="the intermediates (with --final: VIDEO_ROOT/raw/overall_demo/final-work; else <out-dir>/<name>/work)",
    )  # fmt: skip
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    parser.add_argument("--plan-only", action="store_true", help="check everything, write the plan JSON, no picture")
    parser.add_argument(
        "--final", action="store_true",
        help="the final cut (VIDEO_ROOT/final/overall_demo.mp4) and the delivery: clips/ and README.md",
    )  # fmt: skip
    return parser.parse_args(argv)


def check_total(plan: Mapping[str, Any]) -> None:
    """The demo is ``TOTAL_FRAMES`` long (review cut 1's length; U26 keeps it)."""
    _need(
        plan["total_frames"] == TOTAL_FRAMES,
        f"the plan is {plan['total_frames']} frames, not the {TOTAL_FRAMES} of review cut 1 (U26 keeps the length)",
    )


def output_target(final: bool, out_dir: str | None) -> tuple[Path, str]:
    """``(folder, name)`` of the render: the final cut (``final/overall_demo``) or the review cut
    (``final/review/overall_demo-review1``); ``out_dir`` replaces the folder."""
    folder = FINAL_DIR if final else REVIEW_DIR
    path = Path(out_dir) if out_dir else Path(preflight.VIDEO_ROOT).joinpath(*folder)
    return path, FINAL_NAME if final else REVIEW_NAME


def main(argv: Sequence[str] | None = None, root: Path | None = None) -> int:
    args = parse_args(argv)
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    clips_root = Path(args.clips_root) if args.clips_root else Path(preflight.VIDEO_ROOT) / "clips"
    inputs = load_all(clips_root, root, args.ref)
    text = plan_text(inputs.values, inputs.problems, inputs.redrawn)
    parts = assemble(text["cards"], inputs.sections)
    plan = plan_document(parts, text)
    check_total(plan)
    tool = cc.tool_info(root, sys.argv if argv is None else ["video.make_overall_demo", *argv], "video/make_overall_demo.py")
    document = {
        "schema": "isarc27-video-plan/v1",
        "clip_id": CLIP_ID,
        "approval": {"decision": DECISION, "status": "approved" if APPROVED_DECISION else "pending",
                     "approved_decision": APPROVED_DECISION},  # fmt: skip
        "tool": tool,
        "plan": plan,
        "data": data_block(inputs),
        "sources": sources_block(inputs),
        "burned_lines": text["burned_lines"],
    }
    if args.plan_only:
        out = Path(args.plan_out) if args.plan_out else Path(preflight.VIDEO_ROOT) / "raw" / CLIP_ID / "plan.json"
        replay_common.write_json(out, document)
        print(f"plan: {out}")
        print(f"  {plan['total_frames']} frames, {plan['total_seconds']} s ({plan['total_minutes']} min)")
        for key, seconds in plan["sections_seconds"].items():
            print(f"  {key}: {seconds} s")
        return 0
    out_dir, name = output_target(args.final, args.out_dir)
    memory_summary = Path(preflight.VIDEO_ROOT).joinpath(*final_delivery.MEMORY_SUMMARY)
    work_dir = Path(args.work_dir) if args.work_dir else None
    if args.final:
        # every pin of the delivery first: a refused delivery leaves final/ untouched
        final_delivery.check_sources(clips_root, SOURCE_SHA256, memory_summary)
        work_dir = work_dir or Path(preflight.VIDEO_ROOT).joinpath(*FINAL_WORK)
    result = render(
        parts, text, {k: s.path for k, s in inputs.sources.items()},
        out_dir=out_dir, name=name, threads=args.threads, work_dir=work_dir,
    )  # fmt: skip
    output = cc.output_block(
        result["clip"], result["frames"], contact_sheet=str(result["contact_sheet"]), stills=result["stills"],
        target_duration_s={"plan": "180-300 s", "actual": plan["total_seconds"], "within": plan["within_3_to_5_min"]},
    )  # fmt: skip
    _need(output["frames"] == TOTAL_FRAMES, f"the render is {output['frames']} frames, not {TOTAL_FRAMES}")
    document = provenance(document, output, result, text, cut="final" if args.final else "review")
    replay_common.write_json(out_dir / f"{name}.json", document)
    print(f"clip: {result['clip']} ({output['frames']} frames, {output['duration_s']} s, sha256 {output['sha256']})")
    if args.final:
        delivered = final_delivery.deliver(out_dir, clips_root, SOURCE_SHA256, document, memory_summary)
        for clip_id, copy in delivered["copies"].items():
            print(f"  {clip_id}: {copy['mp4']['copy']['path']} sha256 {copy['mp4']['copy']['sha256']}")
        print(f"readme: {delivered['readme']['path']} sha256 {delivered['readme']['sha256']}")
    return 0


def provenance(
    plan_doc: Mapping[str, Any],
    output: Mapping[str, Any],
    result: Mapping[str, Any],
    text: Mapping[str, Any],
    *,
    cut: str = "review",
) -> dict[str, Any]:
    """The render's provenance (``isarc27-video-clip/v1``): the plan document's parts, windows,
    data and sources, the output, the burned text and the alignment of every cut part; ``cut``
    says which cut it is (``review`` or ``final``)."""
    plan = plan_doc["plan"]
    document = cc.provenance_document(
        clip_id=CLIP_ID, tier=0, rq="all", tool=plan_doc["tool"], output=output,
        on_screen_text={
            "decision": f"{DECISION}: approved as {result['decision']}",
            "cards": text["cards"],
            "card_length_rule": "U16: the longer of 4 s and one second per 20 characters of the card's"
            " text (its paragraphs joined by newlines)",
            "burned_lines": text["burned_lines"],
            "redrawn_cards": {
                key: {"lines": lines, "decision": REDRAWN_CARDS[key][1], "frames": text["cards"][key]["frames"]}
                for key, lines in text["redrawn_lines"].items()
            },
            "card_length_check": plan["card_length_check"],
            "delivered_clips": "carry their own (approved) text, cut but not changed",
            "data": plan_doc["data"],
        },
        window_rule={"speed": 1.0, "frames": plan["total_frames"], "windows": plan["windows"],
                     "fallbacks": plan["fallbacks"]},
        sources={**plan_doc["sources"], "manifest_entry": manifest_entry(DEFAULT_MANIFEST),
                 "cut": {"how": "compose.concat with Cut: frame-exact trim inside the join's single"
                         " re-encode (crf 14): one more lossy generation of each delivered clip (R18)",
                         "alignment_checked": result["alignment"]},
                 "card_clips": result["card_clips"]},
        segments=plan["parts"],
    )  # fmt: skip
    document["decision"] = {
        "id": result["decision"],
        # U26 replaces U18 here (R-V45): the demo shows no interior still pairs
        "related": ["U16", "U11", "U14", "U19", "U20", "U21", "R18", "U26"],
    }
    document["cut"] = cut
    document["approval"] = plan_doc["approval"]
    document["total_duration_s"] = plan["total_seconds"]
    document["sections_seconds"] = plan["sections_seconds"]
    return document


def manifest_entry(path: Path) -> dict[str, Any]:
    clips = {clip.id: clip for clip in manifest.load_clips(path)}
    clip = clips.get(CLIP_ID)
    return {} if clip is None else json.loads(json.dumps({"source": clip.source, "layout": clip.layout}, default=dict))


if __name__ == "__main__":
    raise SystemExit(main())
