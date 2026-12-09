"""V12 renderer (V12b-2; U32, U33, U38, R41, R46, R-V51): the on-screen text layer of the V12 rules
and the narration mix, one entry for each of the eight videos (the overall demo and the 7 singles).

Inputs, all read only:

* the timeline (``<timeline root>/<video>/timeline.json``, written by ``video.narrate timeline``;
  ``--timeline-root`` (old alias ``--narration-root``), default ``VIDEO_ROOT/raw/narration/v2b``:
  the R62 timelines over the pinned v2 wavs; ``.../v2`` holds the timelines review cut v2 was
  rendered from, and a site_tasks or adversarial timeline without ``rule_r62`` is refused) is the
  one source of timing: every part's start and length, the window
  in its recording, every narration's start, and the subtitle cues (the ``.srt`` beside it) that
  on-screen items are timed to. Nothing is re-timed here: frame boundaries are the timeline's
  seconds rounded once (``compose.seconds_to_frames``).
* the on-screen items, ``video/narration/v2-onscreen.json``: per video and segment the kind and text
  of every item of ``video/narration/v2.json``'s ``on_screen`` (the approved data), in the same
  order, each citing its V12 draft id, with its anchor (``at``) and when it shows (``show``).
  ``check_items`` is the burn guard: the items must equal the approved data line for line
  (``clip_common.require_approved_lines``), every title must be 6 words or fewer and no full-screen
  paragraph may remain (U32, ``paragraph_problems``); texts that come from a record (the pipe
  clips' conditions, H and V words, still captions) must equal what the record says
  (``check_record_texts``). Nothing is drawn before all of this passes.
* the number labels (demo results card, adversarial end card) are re-derived at burn time from the
  new repository's ``data/derived`` with the builders' own derivations and approved-value checks
  (``check_number_labels``, U23 / U19) and must equal the approved text.
* the pinned narration wavs (sha256 in the timeline's ``audio.wavs_used``), mixed at the
  timeline's audio starts (sample exact) into one mono track, loudness normalised to
  ``LOUDNESS_TARGET`` (ffmpeg ``loudnorm``, two passes, measured values recorded), AAC in the mp4.
  No music. The ``.srt`` is shipped beside the mp4, not burned.
* the picture sources, every one verified from its recording chain (``video.render_sources``):
  the three pipe videos' pictures are the delivered pinned clips' own recordings (U29: the clip
  against its pin and provenance, the recordings re-verified and equal to the ones it names). The
  montage, site, physics_fix and adversarial pictures (and the demo's) are V11b's redressed
  recordings, which do not exist yet. A recordings index names their directories only
  (``--recordings``), and each one is verified by its clip builder's own loader:
  * R42 launches;
  * ``check_replay_run``, which refuses diagnostic and no-frames runs;
  * the verdict against the formal record;
  * the redress;
  * every frame.

  Their decisive moments come from their own evidence. Every label of a record kind is built from
  the record (or the replay verdict / forgery) and must equal the item (``check_record_texts``,
  mandatory). Without the recordings these videos are refused.

Render-time checks (``render_checks``, recorded in the provenance, every one reported, a failure
refuses the render before anything is encoded): R46 (each window holds its decisive moment with
1 s after it, re-measured on the frames actually cut and, for a planned part, on its real
recording's moments; each narration, measured from its wav, has 0.5 s before the next narration or
the end of its unit), R-V51 (each group lasts max(Σ(audio_i + 0.5 s), Σwindows); the literal
per-segment figure is recorded), R41-N21 (the demo's adversarial stop inside its window: flagged
until the adversarial recording exists), U26 (no lineage still pairs in the demo), the 300 s cap of
the demo, and the total length equal to the timeline's (within half a frame). After the render:
the frame count, the audio length and the loudness of the written file.

Recorded, never refused (R-V56, ``shared_frames``): in a cut that holds both montage c4 and
physics_fix's execution 3 (one recording, R-V55, its links resolved to the real directory), the
recording frames both show, with R41's fallback as the reason.

Commands::

    video/.venv/bin/python -m video.render_narrated plan [--video V ...] [--out-root DIR]
    video/.venv/bin/python -m video.render_narrated render --video V [--video V ...] --out-root DIR \\
        [--recordings INDEX] [--threads N]
    video/.venv/bin/python -m video.render_narrated compare --first DIR --second DIR --video V ...

``plan`` checks everything that does not need a picture (data, guard, timing, checks) for every
video and draws every overlay state to find text that does not fit (with ``--recordings``, the
index's recordings are verified too); it writes only below ``--out-root/_plan``.
``render`` writes ``<out-root>/<video>/<video>.mp4``, ``<video>.json``
(provenance), ``<video>.srt``, ``contact-sheet.png`` and ``work/``. ``compare`` records whether two
renders are byte-identical and, if not, whether their decoded video and audio are. Heavy: run
``render`` inside ``systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import wave
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageDraw

from video import clip_common as cc
from video import narrate, preflight, replay_common
from video.compose import TILE_HEIGHT, TILE_TOP, contact_sheet, seconds_to_frames
from video.encode import (
    FINISH_FILTER,
    OUT_FPS,
    OUT_HEIGHT,
    OUT_WIDTH,
    RGB_TO_CONTRACT,
    extract_frame,
    ffmpeg_exe,
    probe,
    run_ffmpeg,
)
from video.overlay import (
    CARD_BACKGROUND,
    caption_box,
    _box_style,
    _check_lines,
    _draw_box,
    load_font,
    stroke_for,
    wrap_text,
)
from video.render_sources import (
    FULL,
    PIPE_SOURCES,
    RECORD_KINDS,
    SOURCE_LAYOUT,
    TILES,
    Source,
    SourceRefused,
    grid_clip,
    index_sources,
    pipe_sources,
)

REPO: Final = Path(__file__).resolve().parents[1]
ONSCREEN_PATH: Final = Path(__file__).with_name("narration") / "v2-onscreen.json"
ONSCREEN_SCHEMA: Final = "scenelab.video.onscreen/v1"
SCHEMA: Final = "scenelab.video.narrated-render/v1"
VIDEOS: Final = narrate.VIDEOS
DEMO: Final = narrate.DEMO
DECISIONS: Final = ("U32", "U33", "U38", "R41", "R46", "R-V51", "U26", "U29", "U30", "U17")
APPROVAL: Final = "V12 on-screen items as approved data (video/narration/v2.json on_screen; U38)"

# The narration track: one mono track, loudness normalised (EBU R128) to this target.
# TP is aimed at -2.0 dBTP so that the written AAC (its overshoot measured: +0.8 dB on the
# lineage mix aimed at -1.5) stays at or under TRUE_PEAK_LIMIT_DBTP.
LOUDNESS_TARGET: Final = {"I": -16.0, "TP": -2.0, "LRA": 11.0}
LOUDNESS_TOLERANCE_LU: Final = 1.0  # the written file's integrated loudness is within this of I
TRUE_PEAK_LIMIT_DBTP: Final = -1.0  # ... and its true peak at or under this
AUDIO_RATE: Final = 48000
AUDIO_BITRATE: Final = "128k"
WAV_RATE: Final = 24000  # the narration wavs (Kokoro: 24 kHz, mono, 16 bit)
SAMPLES_PER_FRAME: Final = WAV_RATE // OUT_FPS
HALF_FRAME_S: Final = 0.5 / OUT_FPS

GRID, CARD = "grid", "card"  # the other layouts: TILES and FULL come with the sources
# Demo N1 (Q3 a): a 2x2 grid of four approved moving windows (notes N1: pipe A vs D, montage c2,
# site s5 hazard, site s8 hazard), each from its source's start (montage: its demo window's start).
GRID_TILES: Final = ("pipe_a_vs_d", "montage c2", "site_tasks s5 hazard", "site_tasks s8 hazard")

# Anchors an item may use, per kind (the layout code below draws each).
ANCHORS: Final = {
    "title": ("card_title", "grid_title"),
    "source": ("card_source", "footer"),
    "tile_labels": ("tile_strip",),
    "result_labels": ("under_tiles",),
    "result_label": ("bottom_centre", "bottom_left", "under_left", "under_right"),
    "label": ("top_centre",),
    "still_captions": ("under_tiles",),
    "caption": ("caption_top_left", "caption_bottom_left", "caption_off_actor"),
    "d1_label": ("top_right",),
    "d2_label": ("top_right",),
    "header_label": ("top_left",),
    "lower_third_prompt": ("lower_third",),
    "number_labels": ("card_lines",),
    "footer": ("card_footer",),
    "end_card": ("end_card",),
}
SHOW_KEYS: Final = {"part", "first_s", "last_s", "segment", "from_cue", "to_cue", "after_cue",
                    "not_before_moment", "with_item", "s", "reveal", "stills_s"}  # fmt: skip
# U32 / V12 §0: full-screen cards carry only these kinds; a title is at most this many words.
TITLE_MAX_WORDS: Final = 6
CARD_KINDS: Final = ("title", "source", "number_labels", "footer", "end_card")
LINE_MAX_CHARS: Final = 60  # a number label / result label is a label, not a sentence
# §2 keeps these two sentences on full-screen cards (K): the results footer (OD-5d) and the end
# notice (OD-6), as (segment, kind, text). Nothing else on a card may be a sentence.
KEPT_SENTENCES: Final = frozenset({
    ("N22", "footer", "All results are from simulation and descriptive."),
    ("N23", "end_card", "Internal review copy, not for public release before the ISARC 2027 results."),
})
# Full-screen anchors: only CARD_KINDS may use them (U32).
CARD_ANCHORS: Final = ("card_title", "card_source", "card_lines", "card_footer", "end_card", "grid_title")
EXIT_CHECK_FAILED: Final = 6

# Text sizes (px at 720 p).
PX_LABEL, PX_SMALL, PX_CAPTION, PX_TITLE, PX_SOURCE, PX_LINES, PX_GRID = 28, 24, 30, 52, 26, 34, 80
MARGIN: Final = 16


class RenderRefused(ValueError):
    """Data, an input or a check that must not be rendered from, with what is wrong."""


# =============================================================================================
# data: the on-screen items, the timeline, the cues
# =============================================================================================


def load_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RenderRefused(f"cannot read {path}: {exc}") from exc


def load_onscreen(path: Path = ONSCREEN_PATH) -> dict[str, Any]:
    doc = load_json(path)
    if not isinstance(doc, dict) or doc.get("schema") != ONSCREEN_SCHEMA:
        raise RenderRefused(f"{path}: not a {ONSCREEN_SCHEMA} document")
    return doc


def _lines(text: Any) -> list[str]:
    return list(text) if isinstance(text, list) else [text]


def item_lines(items: Sequence[Mapping[str, Any]]) -> list[str]:
    """Every burned line, as ``<segment> <kind>: <text>``, in order (what the guard compares)."""
    return [f"{it['segment']} {it['kind']}: {line}" for it in items for line in _lines(it["text"])]


def approved_lines(data: Mapping[str, Any], video: str) -> list[str]:
    """The approved data's on-screen lines for ``video`` (v2.json ``on_screen``), same form."""
    rows = [
        {"segment": seg["id"], "kind": item["kind"], "text": item["text"]}
        for seg in narrate.segments(data, video)
        for item in seg.get("on_screen", [])
    ]
    return item_lines(rows)


def paragraph_problems(items: Sequence[Mapping[str, Any]]) -> list[str]:
    """U32 / V12 §0 rule 1: no paragraph on screen. Full-screen anchors carry only ``CARD_KINDS``; a
    title is at most 6 words; card lines and labels are single lines of at most ``LINE_MAX_CHARS``
    characters with no second sentence; the only sentences kept on a card are ``KEPT_SENTENCES``
    (by segment, kind and text); the verbatim site prompts are the one longer text, small in the
    lower third (V12 §2.4, U14)."""
    problems = []
    for it in items:
        tag = f"{it['segment']} {it['kind']} ({'/'.join(it['draft'])})"
        lines = _lines(it["text"])
        if it["at"] in CARD_ANCHORS and it["kind"] not in CARD_KINDS:
            problems.append(f"{tag}: a {it['kind']} on the full-screen anchor {it['at']}")
        if it["kind"] == "title" and len(lines[0].split()) > TITLE_MAX_WORDS:
            problems.append(f"{tag}: a title of {len(lines[0].split())} words (at most {TITLE_MAX_WORDS})")
        if it["kind"] == "lower_third_prompt":
            if it["at"] != "lower_third":
                problems.append(f"{tag}: a prompt must be small in the lower third")
            continue
        if isinstance(it["text"], str) and (it["segment"], it["kind"], it["text"]) in KEPT_SENTENCES:
            continue
        for line in lines:
            if len(line) > LINE_MAX_CHARS:
                problems.append(f"{tag}: {line!r} is {len(line)} characters, a paragraph, not a label")
            if re.search(r"[.!?]\s+\S", line) or (it["at"] in CARD_ANCHORS and line.endswith(".")):
                problems.append(f"{tag}: {line!r} holds a sentence")
    return problems


def check_items(onscreen: Mapping[str, Any], data: Mapping[str, Any], video: str) -> list[dict[str, Any]]:
    """The burn guard on the data: ``video``'s items, line for line, are the approved on-screen
    data (raises ``cc.UnapprovedText``), every item cites a draft id and uses an anchor and show
    rule this renderer knows, and no paragraph remains (U32). Returns the items."""
    try:
        items = list(onscreen["videos"][video]["items"])
    except (KeyError, TypeError) as exc:
        raise RenderRefused(f"no on-screen items for {video}") from exc
    cc.require_approved_lines(item_lines(items), approved_lines(data, video), APPROVAL)
    problems = []
    seg_ids = [s["id"] for s in narrate.segments(data, video)]
    for it in items:
        tag = f"{video} {it.get('segment')} {it.get('kind')}"
        if not it.get("draft") or not all(isinstance(d, str) and d for d in it["draft"]):
            problems.append(f"{tag}: no V12 draft id")
        if it.get("at") not in ANCHORS.get(it.get("kind"), ()):
            problems.append(f"{tag}: anchor {it.get('at')!r} is not one of {ANCHORS.get(it.get('kind'))}")
        show = it.get("show")
        if not isinstance(show, Mapping) or not show or set(show) - SHOW_KEYS:
            problems.append(f"{tag}: bad show rule {show!r}")
        if it.get("segment") not in seg_ids:
            problems.append(f"{tag}: no such segment")
    problems += paragraph_problems(items)
    if problems:
        raise RenderRefused(f"{video}: " + "; ".join(problems))
    return items


@dataclass(frozen=True)
class Cue:
    start_s: float
    end_s: float
    text: str


_SRT_TIME = re.compile(r"(\d+):(\d{2}):(\d{2}),(\d{3})")


def _srt_seconds(text: str) -> float:
    m = _SRT_TIME.fullmatch(text.strip())
    if not m:
        raise RenderRefused(f"bad srt time {text!r}")
    h, mi, s, ms = (int(g) for g in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def parse_srt(text: str) -> list[Cue]:
    """The cues of an srt (display text, lines joined by a space)."""
    cues = []
    for block in text.strip().split("\n\n"):
        lines = block.strip().splitlines()
        if len(lines) < 3 or "-->" not in lines[1]:
            raise RenderRefused(f"bad srt cue {block!r}")
        a, b = lines[1].split("-->")
        cues.append(Cue(_srt_seconds(a), _srt_seconds(b), " ".join(x.strip() for x in lines[2:])))
    return cues


def find_cue(cues: Sequence[Cue], phrase: str, lo_s: float, hi_s: float) -> Cue:
    """The one cue inside [lo_s, hi_s] whose text holds ``phrase``."""
    found = [c for c in cues if phrase in c.text and c.start_s >= lo_s - 1e-6 and c.end_s <= hi_s + 1e-3]
    if len(found) != 1:
        raise RenderRefused(f"{len(found)} subtitle cues hold {phrase!r} between {lo_s} and {hi_s} s")
    return found[0]


@dataclass
class Timeline:
    video: str
    path: Path
    doc: Mapping[str, Any]
    srt_path: Path
    cues: list[Cue]

    @property
    def rows(self) -> list[Mapping[str, Any]]:
        return self.doc["timeline"]["segments"]

    @property
    def total_s(self) -> float:
        return float(self.doc["timeline"]["total_s"])


def load_timeline(video: str, narration_root: Path) -> Timeline:
    """``timeline.json`` and its ``.srt`` for ``video`` below the timeline root (``--timeline-root``);
    refused unless the timeline's own checks all passed, it is this video's, its subtitles file
    exists, and a ``narrate.MOMENT_TAIL_VIDEOS`` video's timeline carries ``rule_r62`` (R62: a
    timeline written before it, e.g. review cut v2's, or without moments, is refused)."""
    path = Path(narration_root) / video / "timeline.json"
    doc = load_json(path)
    tl = doc.get("timeline") if isinstance(doc, dict) else None
    if not isinstance(tl, Mapping) or doc.get("video") != video:
        raise RenderRefused(f"{path} is not {video}'s timeline")
    if video in narrate.MOMENT_TAIL_VIDEOS and not doc.get("rule_r62"):
        raise RenderRefused(f"{path} has no rule_r62: {video}'s windows end 2 s after the moment (R62);"
                            " render from the R62 timelines (--timeline-root, raw/narration/v2b)")  # fmt: skip
    if not tl.get("checks", {}).get("all_pass"):
        raise RenderRefused(f"{path}: the timeline's own checks failed: {tl.get('checks', {}).get('failures')}")
    srt_path = Path(doc["subtitles"]["path"])
    try:
        cues = parse_srt(srt_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RenderRefused(f"cannot read the subtitles {srt_path}: {exc}") from exc
    return Timeline(video, path, doc, srt_path, cues)


# =============================================================================================
# picture sources
# =============================================================================================


def part_key(part: Mapping[str, Any]) -> str | None:
    """The source a timeline part is cut from (None for a card)."""
    if part["kind"] == "clip":
        return part["clip"]
    if part["kind"] == "montage":
        return f"montage c{part['capability']}"
    return None


def render_inputs(tl: Timeline) -> dict[str, Any]:
    """The ``inputs`` block of a render's ``<video>.json``: the timeline, narration, subtitles, data
    and on-screen files (path, sha256), the timeline's rule and, for a trimmed single, its R62 rule."""
    return {
        "timeline": cc.file_record(tl.path),
        "narration": cc.file_record(Path(tl.doc["narration"]["path"])),
        "subtitles": cc.file_record(tl.srt_path),
        "data": cc.file_record(narrate.DATA_PATH),
        "onscreen": cc.file_record(ONSCREEN_PATH),
        "timeline_rule": tl.doc["rule"],
        **timeline_r62(tl),
        "timeline_tool": tl.doc["tool"],
    }


def timeline_r62(tl: Timeline) -> dict[str, Any]:
    """``timeline_rule_r62``: the R62 rule a trimmed single's timeline was laid out by (R62 changes
    R-V52 / U23 for it), for its render and plan documents; {} for any other video."""
    return {"timeline_rule_r62": tl.doc["rule_r62"]} if tl.doc.get("rule_r62") else {}


def needed_sources(tl: Timeline) -> list[str]:
    keys = []
    for row in tl.rows:
        for part in row["parts"]:
            if part["kind"] == "grid":
                keys += list(GRID_TILES)
            elif part_key(part):
                keys.append(part_key(part))
    return list(dict.fromkeys(keys))


# =============================================================================================
# the plan: parts and items in frames
# =============================================================================================


def fr(seconds: float) -> int:
    """A timeline time as a frame boundary (the one rounding, ``compose.seconds_to_frames``)."""
    return seconds_to_frames(max(seconds, 0.0))


def shown_first_frame(src: Source | None, source_start: int) -> dict[str, Any]:
    """V11d, per shown window: the source's first-frame rule (``first_frame_shown_as``,
    ``first_frame_reason``) when the window starts at the source's position 0, else {}."""
    return dict(src.first_frame_rule) if src is not None and source_start == 0 else {}


def grid_tiles(tl: Timeline, sources: Mapping[str, Source] | None) -> list[dict[str, Any]]:
    """The demo grid's four tiles (``GRID_TILES``): each source's start frame (a montage tile from
    its demo window's start, every other from position 0) and, per tile, the first-frame rule when
    that window starts at position 0 (``shown_first_frame``)."""
    tiles = []
    for key in GRID_TILES:
        src = (sources or {}).get(key)
        start = 0
        if key.startswith("montage"):
            w = tl.doc["montage_windows"]["demo"][key.removeprefix("montage c")]
            start = int(w["start_frame"]) - (src.first_frame if src else 0)
        tiles.append({"source": key, "source_start": start, **shown_first_frame(src, start)})
    return tiles


def plan_parts(tl: Timeline, sources: Mapping[str, Source] | None) -> list[dict[str, Any]]:
    """Every picture part with its frames: ``start`` / ``end`` in the video, and for a source part
    the ``source_start`` frame in its source (the timeline's window in the recording; a montage
    window from its planned start frame). Refuses a part that runs past its source. A part whose
    window starts at its source's position 0 records the first-frame rule (V11d), and so does each
    grid tile (``tiles``) whose window does."""
    parts = []
    for row in tl.rows:
        for pi, part in enumerate(row["parts"]):
            a, b = fr(part["start_s"]), fr(part["start_s"] + part["shown_s"])
            entry: dict[str, Any] = {"segment": row["id"], "index": pi, "kind": part["kind"], "start": a, "end": b,
                                     "frames": b - a, "start_s": part["start_s"], "shown_s": part["shown_s"],
                                     "status": part.get("status", "card"), "key": part_key(part)}  # fmt: skip
            key = entry["key"]
            if part["kind"] in ("title", "card", "end_card"):
                entry["layout"] = CARD
            elif part["kind"] == "grid":
                entry["layout"] = GRID
                entry["tiles"] = grid_tiles(tl, sources)
            else:
                entry["layout"] = SOURCE_LAYOUT[key]
                window = part["moment_check"].get("window_in_recording_s") or [0.0, part["shown_s"]]
                if part["kind"] == "montage":
                    w = tl.doc["montage_windows"][part["which"]][str(part["capability"])]
                    first = sources[key].first_frame if sources and key in sources else 0
                    entry["source_start"] = int(w["start_frame"]) - first + fr(window[0])
                    entry["montage_window"] = {k: w[k] for k in ("start_frame", "end_frame", "event_frame", "run_id", "execution_index", "status") if k in w}
                    if sources and key in sources:
                        cell = sources[key].provenance
                        if (cell.get("run_id"), cell.get("execution_index")) != (w.get("run_id"), w.get("execution_index")):
                            raise RenderRefused(f"{row['id']} {key}: the timeline placed run {w.get('run_id')} execution"
                                                f" {w.get('execution_index')}, the verified recording is of {cell.get('run_id')}"
                                                f" execution {cell.get('execution_index')}")  # fmt: skip
                else:
                    entry["source_start"] = fr(window[0])
                if sources is not None and key in sources:
                    src = sources[key]
                    if entry["source_start"] < 0 or entry["source_start"] + entry["frames"] > src.frames:
                        raise RenderRefused(f"{row['id']} {key}: frames {entry['source_start']}..{entry['source_start'] + entry['frames'] - 1}"
                                            f" are outside its source's {src.frames}")  # fmt: skip
                    entry.update(shown_first_frame(src, entry["source_start"]))
            parts.append(entry)
    for prev, nxt in zip(parts, parts[1:], strict=False):
        if prev["end"] != nxt["start"]:
            raise RenderRefused(f"parts {prev['segment']}/{prev['index']} and {nxt['segment']}/{nxt['index']} do not meet")
    if parts and parts[0]["start"] != 0:
        raise RenderRefused("the first part does not start at frame 0")
    return parts


def _moment_frame(row: Mapping[str, Any], part_index: int, plan_part: Mapping[str, Any],
                  sources: Mapping[str, Source] | None) -> int:  # fmt: skip
    """The video frame of a part's (last) decisive moment: the real one when its source gives it
    (``offset_s`` from the source's frame 0), else the timeline's."""
    part = row["parts"][part_index]
    key = part_key(part)
    if sources and key in sources and sources[key].moments:
        offset = max(m["offset_s"] for m in sources[key].moments)
        return plan_part["start"] + round(offset * OUT_FPS) - plan_part["source_start"]
    mc = part["moment_check"]
    if "events" not in mc:
        raise RenderRefused(f"{row['id']}: no decisive moment to wait for")
    last = max(e["offset_s"] for e in mc["events"])
    return fr(part["start_s"] + last - mc["window_in_recording_s"][0])


def plan_items(tl: Timeline, items: Sequence[Mapping[str, Any]], parts: Sequence[Mapping[str, Any]],
               sources: Mapping[str, Source] | None = None) -> list[dict[str, Any]]:  # fmt: skip
    """Every item as one or more pieces with a frame range ``[a, b)`` (a number label and a still
    caption are one piece per line). Times come only from the timeline and its cues."""
    rows = {r["id"]: r for r in tl.rows}
    by_seg: dict[str, list[Mapping[str, Any]]] = {}
    for p in parts:
        by_seg.setdefault(p["segment"], []).append(p)
    pieces: list[dict[str, Any]] = []
    starts: dict[tuple[str, str], int] = {}
    for n, it in enumerate(items):
        seg, show = it["segment"], it["show"]
        sp = by_seg[seg]
        part = sp[show.get("part", 0)]
        lo, hi = part["start"], part["end"]
        if show.get("segment"):
            lo, hi = sp[0]["start"], sp[-1]["end"]
        base = {"item": n, "segment": seg, "kind": it["kind"], "at": it["at"], "draft": list(it["draft"]),
                "layout": part["layout"], "part": show.get("part", 0)}  # fmt: skip

        def add(a: int, b: int, text: Any, **extra: Any) -> None:
            a, b = max(a, lo), min(b, hi)
            if b <= a:
                raise RenderRefused(f"{seg} {it['kind']} {text!r}: an empty range ({a}..{b}) inside its part")
            pieces.append({**base, "text": text, "a": a, "b": b, **extra})
            starts.setdefault((seg, it["kind"]), a)

        seg_lo, seg_hi = rows[seg]["start_s"], rows[seg]["end_s"]
        if "reveal" in show:
            lines = _lines(it["text"])
            if len(show["reveal"]) != len(lines):
                raise RenderRefused(f"{seg} {it['kind']}: one reveal phrase per line")
            for k, (line, phrase) in enumerate(zip(lines, show["reveal"], strict=True)):
                add(fr(find_cue(tl.cues, phrase, seg_lo, seg_hi).start_s), hi, line, line=k, of=len(lines))
        elif "stills_s" in show:
            each = fr(show["stills_s"])
            lines = _lines(it["text"])
            if each * len(lines) != hi - lo:
                raise RenderRefused(f"{seg}: {len(lines)} still captions of {each} frames do not fill the part's {hi - lo}")
            for k, line in enumerate(lines):
                add(lo + k * each, lo + (k + 1) * each, line, line=k, of=len(lines))
        elif "from_cue" in show:
            a = fr(find_cue(tl.cues, show["from_cue"], seg_lo, seg_hi).start_s)
            b = fr(find_cue(tl.cues, show["to_cue"], seg_lo, seg_hi).end_s)
            add(a, b, it["text"])
        elif "after_cue" in show:
            a = fr(find_cue(tl.cues, show["after_cue"], seg_lo, seg_hi).end_s)
            if show.get("not_before_moment"):
                a = max(a, _moment_frame(rows[seg], show.get("part", 0), part, sources))
            add(a, hi, it["text"])
        elif it["at"] == "card_lines":  # without a reveal: every line together, the whole part (R62 (c))
            lines = _lines(it["text"])
            for k, line in enumerate(lines):
                add(lo, hi, line, line=k, of=len(lines))
        elif "with_item" in show:
            if (seg, show["with_item"]) not in starts:
                raise RenderRefused(f"{seg}: {it['kind']} waits for a {show['with_item']} that is not placed before it")
            a = starts[(seg, show["with_item"])]
            add(a, a + fr(show["s"]), it["text"])
        elif "first_s" in show:
            add(lo, lo + fr(show["first_s"]), it["text"])
        elif "last_s" in show:
            add(hi - fr(show["last_s"]), hi, it["text"])
        else:
            add(lo, hi, it["text"])
    return pieces


def plan_states(pieces: Sequence[Mapping[str, Any]], parts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Frame ranges in which the same pieces show (one overlay image each), split at part edges."""
    cuts = sorted({0, *(p["start"] for p in parts), *(p["end"] for p in parts),
                   *(x["a"] for x in pieces), *(x["b"] for x in pieces)})  # fmt: skip
    edges = {p["start"] for p in parts}
    states = []
    for a, b in zip(cuts, cuts[1:], strict=False):
        visible = [i for i, x in enumerate(pieces) if x["a"] <= a and b <= x["b"]]
        if not visible:
            continue
        if states and states[-1]["pieces"] == visible and states[-1]["b"] == a and a not in edges:
            states[-1]["b"] = b
        else:
            states.append({"a": a, "b": b, "pieces": visible})
    return states


# =============================================================================================
# drawing: one RGBA 1280x720 image per state
# =============================================================================================


def _text_width(draw: ImageDraw.ImageDraw, line: str, px: int) -> int:
    left, _t, right, _b = draw.textbbox((0, 0), line, font=load_font(px), stroke_width=stroke_for(px))
    return int(right - min(left, 0))


def _overlaps(a: Sequence[int], b: Sequence[int]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _box(draw: ImageDraw.ImageDraw, lines: Sequence[str], px: int, *, x: int, y: int, align: str = "left",
         max_width: int = OUT_WIDTH - 2 * MARGIN, bottom: bool = False,
         drawn: list[tuple[int, int, int, int]] | None = None, slide: int = 0) -> tuple[int, int, int, int]:  # fmt: skip
    """A caption box (overlay's style at ``px``) with its left (or centre, ``align="centre"``, or right)
    at ``x`` and top (or bottom) at ``y``; ValueError when it is wider than ``max_width`` or leaves
    the picture. ``drawn`` holds the boxes already on the image: a box that would cover one moves by
    ``slide`` (+1 down, -1 up) past it, or, with ``slide`` 0, raises (no label covers another)."""
    _check_lines(lines)
    style = _box_style(OUT_HEIGHT, px)
    width = max(_text_width(draw, line, px) for line in lines) + 2 * style.pad
    height = len(lines) * style.line_height + 2 * style.pad
    if width > max_width:
        raise ValueError(f"text does not fit: {list(lines)!r} needs {width} px, {max_width} px available")
    left = {"left": x, "centre": x - width // 2, "right": x - width}[align]
    top = y - height if bottom else y
    rect = (left, top, left + width, top + height)
    for _ in range(50):
        hit = next((r for r in drawn or [] if _overlaps(rect, r)), None)
        if hit is None:
            break
        if not slide:
            raise ValueError(f"text does not fit: {list(lines)!r} would cover another label")
        top = hit[3] + 8 if slide > 0 else hit[1] - 8 - height
        rect = (left, top, left + width, top + height)
    if left < 0 or left + width > OUT_WIDTH or top < 0 or top + height > OUT_HEIGHT:
        raise ValueError(f"text does not fit: {list(lines)!r} would leave the picture")
    _draw_box(draw, lines, left, top, style)
    if drawn is not None:
        drawn.append(rect)
    return rect


def _plain(draw: ImageDraw.ImageDraw, line: str, px: int, x: float, y: float, anchor: str = "mm",
           max_width: int = OUT_WIDTH - 2 * MARGIN) -> None:  # fmt: skip
    """One line of white outlined text without a box (labels in the black strips, cards)."""
    _check_lines([line])
    if _text_width(draw, line, px) > max_width:
        raise ValueError(f"text does not fit: {line!r} at {px} px is wider than {max_width} px")
    draw.text((x, y), line, font=load_font(px), fill=(255, 255, 255, 255), stroke_width=stroke_for(px),
              stroke_fill=(0, 0, 0, 255), anchor=anchor)  # fmt: skip


def _wrapped(text: str, width: int, px: int) -> list[str]:
    lines = wrap_text(text, width, px)
    if " ".join(lines) != text:
        raise ValueError(f"wrapping changed the text: {text!r}")
    return lines


def draw_state(pieces: Sequence[Mapping[str, Any]], out: Path, *, all_pieces: Sequence[Mapping[str, Any]] = ()) -> Path:
    """Draw the visible ``pieces`` on one transparent 1280x720 PNG. ``all_pieces`` (the whole video's)
    fixes where a revealed card line sits, so lines never move as more appear."""
    preflight.check_output_path(out)
    image = Image.new("RGBA", (OUT_WIDTH, OUT_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    half = OUT_WIDTH // 2
    strip = TILE_TOP + TILE_HEIGHT  # the black strip under side-by-side tiles starts here
    footer = any(p["at"] in ("footer", "card_footer") for p in pieces)
    footer_band = 44 if footer else 0
    stacks = {"top_left": MARGIN, "top_right": MARGIN}
    drawn: list[tuple[int, int, int, int]] = []
    bottom_left_y = OUT_HEIGHT - MARGIN - footer_band
    for p in pieces:
        at, layout, lines = p["at"], p["layout"], _lines(p["text"])
        if at == "card_title":
            src = [q for q in pieces if q["at"] == "card_source"]
            _plain(draw, lines[0], PX_TITLE, OUT_WIDTH / 2, OUT_HEIGHT / 2 - (24 if src else 0))
        elif at == "card_source":
            _plain(draw, lines[0], PX_SOURCE, OUT_WIDTH / 2, OUT_HEIGHT / 2 + 40)
        elif at == "grid_title":
            _box(draw, lines, PX_GRID, x=OUT_WIDTH // 2, y=OUT_HEIGHT // 2 - 60, align="centre", drawn=drawn)
        elif at == "end_card":  # R62 (d): wrapped at the card lines' width, so no word sits alone on a line
            wrapped = [w for line in lines for w in _wrapped(line, OUT_WIDTH - 4 * MARGIN, PX_CAPTION)]
            for k, w in enumerate(wrapped):
                _plain(draw, w, PX_CAPTION, OUT_WIDTH / 2, OUT_HEIGHT / 2 + (k - (len(wrapped) - 1) / 2) * 40)
        elif at == "card_lines":
            same = [q for q in all_pieces if q["item"] == p["item"]] or [p]
            widest = max(_text_width(draw, q["text"], PX_LINES) for q in same)
            if widest > OUT_WIDTH - 4 * MARGIN:
                raise ValueError(f"text does not fit: a card line is {widest} px wide")
            top = (OUT_HEIGHT - footer_band - len(same) * 64) / 2
            _plain(draw, lines[0], PX_LINES, (OUT_WIDTH - widest) / 2, top + p["line"] * 64 + 32, anchor="lm")
        elif at == "footer" and layout == FULL:  # R62 (d): bottom right, clear of the s2 counter's front edge
            _plain(draw, lines[0], 22, OUT_WIDTH - MARGIN, OUT_HEIGHT - 22, anchor="rm")
        elif at in ("footer", "card_footer"):
            _plain(draw, lines[0], PX_SMALL if at == "card_footer" else 22, OUT_WIDTH / 2, OUT_HEIGHT - 22)
        elif at == "tile_strip":
            if len(lines) == 2 and layout == TILES:
                for k, line in enumerate(lines):
                    _plain(draw, line, PX_LABEL, k * half + half / 2, TILE_TOP - 30, max_width=half - 2 * MARGIN)
            elif len(lines) == 1:
                box = _box(draw, lines, PX_SMALL, x=MARGIN, y=stacks["top_left"], drawn=drawn, slide=1)
                stacks["top_left"] = box[3] + 8
            else:
                raise ValueError(f"tile labels {lines!r} on a {layout} part")
        elif at == "under_tiles":
            columns = [[x] for x in lines] if len(lines) == 2 else [[lines[0]], [lines[0]]]
            for k, col in enumerate(columns):
                wrapped = [w for line in col for w in _wrapped(line, half - 2 * MARGIN - 24, PX_CAPTION)]
                _box(draw, wrapped, PX_CAPTION, x=k * half + MARGIN, y=strip + 12 if layout == TILES else OUT_HEIGHT - MARGIN - footer_band,
                     bottom=layout != TILES, max_width=half - 2 * MARGIN, drawn=drawn)  # fmt: skip
        elif at in ("under_left", "under_right"):
            k = 0 if at == "under_left" else 1
            if layout != TILES:
                raise ValueError(f"{at} on a {layout} part")
            wrapped = [w for line in lines for w in _wrapped(line, half - 2 * MARGIN - 24, PX_CAPTION)]
            _box(draw, wrapped, PX_CAPTION, x=k * half + MARGIN, y=strip + 12, max_width=half - 2 * MARGIN, drawn=drawn)
        elif at == "bottom_centre":
            y = strip + 12 if layout == TILES else OUT_HEIGHT - MARGIN - footer_band
            _box(draw, lines, PX_CAPTION, x=OUT_WIDTH // 2, y=y, align="centre", bottom=layout != TILES, drawn=drawn)
        elif at == "bottom_left":
            box = _box(draw, lines, PX_CAPTION, x=MARGIN, y=bottom_left_y, bottom=True, drawn=drawn, slide=-1)
            bottom_left_y = box[1] - 8
        elif at == "top_centre":
            y = TILE_TOP - 60 - 50 if layout == TILES else MARGIN
            _box(draw, lines, PX_SMALL, x=OUT_WIDTH // 2, y=y, align="centre", drawn=drawn)
        elif at == "top_left":
            box = _box(draw, lines, PX_SMALL, x=MARGIN, y=stacks["top_left"], drawn=drawn, slide=1)
            stacks["top_left"] = box[3] + 8
        elif at == "top_right":
            box = _box(draw, lines, PX_SMALL, x=OUT_WIDTH - MARGIN, y=stacks["top_right"], align="right", drawn=drawn, slide=1)
            stacks["top_right"] = box[3] + 8
        elif at == "lower_third":
            wrapped = _wrapped(lines[0], OUT_WIDTH - 2 * MARGIN - 40, PX_SMALL)
            if len(wrapped) > 3:
                raise ValueError(f"text does not fit: the prompt needs {len(wrapped)} lines in the lower third")
            _box(draw, wrapped, PX_SMALL, x=OUT_WIDTH // 2, y=OUT_HEIGHT - MARGIN - footer_band, align="centre", bottom=True, drawn=drawn, slide=-1)
        elif at in ("caption_top_left", "caption_bottom_left", "caption_off_actor"):
            # where the montage builder puts it (make_caption: c1 top, c8 off the pedestrian, U30),
            # drawn exactly in the box overlay.caption_box gives for that position
            where = p.get("position")
            fixed = {"caption_top_left": "top", "caption_bottom_left": "bottom"}.get(at)
            if where is None or (fixed and where != fixed):
                raise ValueError(f"{at}: the caption position is {where!r} (U30: chosen from the recording)")
            left, top, right, bottom = caption_box(list(lines), (OUT_WIDTH, OUT_HEIGHT), where)
            rect = (left, top, right, bottom)
            if any(_overlaps(rect, r) for r in drawn):
                raise ValueError(f"text does not fit: the caption {lines!r} would cover another label")
            _draw_box(draw, lines, left, top, _box_style(OUT_HEIGHT))
            drawn.append(rect)
            if where == "top":
                stacks["top_left"] = bottom + 8
        else:
            raise ValueError(f"unknown anchor {at!r}")
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out, format="PNG")
    return out


# =============================================================================================
# checks (R46, R-V51, R41-N21, U26, cap, total) and the record guard
# =============================================================================================


def check_record_texts(items: Sequence[Mapping[str, Any]], tl: Timeline, sources: Mapping[str, Source]) -> list[dict[str, Any]]:
    """I2: every item of a record kind (``RECORD_KINDS``) on a part cut from a source must equal
    what that source's verified record says: the k-th item of that kind on the part equals the
    source's k-th record text of that kind. A source that gives no record text for the kind, or
    fewer than the items, refuses. Returns what was compared."""
    keys = {r["id"]: [part_key(p) for p in r["parts"]] for r in tl.rows}
    seen: dict[tuple[str, int, str], int] = {}
    compared = []
    for it in items:
        if it["kind"] not in RECORD_KINDS or it["show"].get("segment"):
            continue
        index = it["show"].get("part", 0)
        k = keys[it["segment"]][index]
        if k is None:
            continue  # a card part: its texts are titles and approved data, not record values
        src = sources.get(k)
        if src is None:
            raise RenderRefused(f"{it['segment']} {it['kind']}: no verified source {k!r} for its record text")
        n = seen.get((it["segment"], index, it["kind"]), 0)
        seen[(it["segment"], index, it["kind"])] = n + 1
        expected = src.record_texts.get(it["kind"]) or []
        if n >= len(expected):
            raise RenderRefused(f"{it['segment']} {it['kind']}: the source {k!r} gives no record text for it (I2: required)")
        if expected[n] != it["text"]:
            raise RenderRefused(f"{it['segment']} {it['kind']}: {it['text']!r} is not what the record says, {expected[n]!r}")
        compared.append({"segment": it["segment"], "kind": it["kind"], "text": it["text"], "source": k, "equal": True})
    return compared


DERIVED_REF: Final = "origin/main"  # U23: the numbers on screen are the new repository's data/derived


def load_derived(ref: str = DERIVED_REF) -> tuple[dict[str, Any], dict[str, Any]]:
    """The derived files the results card reads (``make_overall_demo.DERIVED``) as they are at
    ``ref``, with ref, commit, path and sha256 of each."""
    from video import make_overall_demo as od

    derived, info = {}, {}
    for name, path in od.DERIVED.items():
        try:
            derived[name], info[name] = cc.read_git_json(REPO, ref, path)
        except (ValueError, OSError, replay_common.GitError) as exc:  # N2: a missing ref or path refuses
            raise RenderRefused(f"cannot read {ref}:{path}: {exc}") from exc
    return derived, info


def paper_numbers_registry() -> list[Any]:
    """The paper's macro registry (``analysis.paper_numbers.NUMBERS``) the results card is rendered from."""
    from analysis import paper_numbers

    return list(paper_numbers.NUMBERS)


def derived_number_labels(video: str, derived: Mapping[str, Any]) -> dict[str, list[str]]:
    """The number labels re-derived at burn time, per segment, with the builders' own derivations
    and approved-value checks (U23, U19):

    * demo N22: ``make_overall_demo.results_values`` (the paper's formatter,
      ``analysis.paper_numbers.format_value``, on each macro's derived value, plus its consistency
      checks) and its guard (the values equal ``EXPECTED_VALUES``);
    * adversarial AD-N2: ``make_adversarial.check_derived`` and ``filled_values`` on the derived
      ``adversarial`` block, the values equal its ``APPROVED_VALUES`` (the shift ``dx`` is not on
      these labels). "47 / 47" writes the forgeries count twice: ``check_derived`` has required
      every class to be detected.

    Raises ``RenderRefused`` on any problem or difference."""
    if video == DEMO:
        from video import make_overall_demo as od

        values, _facts, problems = od.results_values(derived)
        if problems:
            raise RenderRefused(f"results card: data/derived does not add up: {problems}")
        if dict(values) != od.EXPECTED_VALUES:
            diff = {k: values.get(k) for k in set(values) | set(od.EXPECTED_VALUES) if values.get(k) != od.EXPECTED_VALUES.get(k)}
            raise RenderRefused(f"results card: the values derived now differ from the approved ones (U23): {diff}")
        v = values
        return {"N22": [
            f"Pipe pilot, phase 1: A {v['A1']} · D {v['D1']}",
            f"Phase 2: A {v['A2']} · D {v['D2']}",
            f"Phase 1, A retried at equal spend (expected): {v['D1_matched']}",
            f"Stage 3.1: {v['exec_pass']} / {v['exec_cells']} passed",
            f"Site tasks: {v['site_pass']} / {v['site_runs']} passed",
            f"Forgeries detected: {v['forgeries']} / {v['forgeries']} · case classes: {v['required']} / {v['required']}",
        ]}  # fmt: skip
    if video == "adversarial":
        from video import make_adversarial as mad

        adversarial = (derived.get("stage31.json") or {}).get("adversarial")
        if not isinstance(adversarial, Mapping):
            raise RenderRefused("AD-N2: data/derived/stage31.json has no adversarial block")
        problems = mad.check_derived(adversarial)
        if problems:
            raise RenderRefused(f"AD-N2: the derived adversarial block: {problems}")
        values = mad.filled_values(adversarial, mad.APPROVED_VALUES["dx"])
        approved = {k: x for k, x in mad.APPROVED_VALUES.items() if k != "dx"}
        mine = {k: x for k, x in values.items() if k != "dx"}
        if mine != approved:
            diff = {k: mine.get(k) for k in set(mine) | set(approved) if mine.get(k) != approved.get(k)}
            raise RenderRefused(f"AD-N2: the values derived now differ from the approved ones (U19): {diff}")
        caps = ", ".join(str(c) for c in adversarial["real_bytes_capabilities"])
        return {"AD-N2": [
            f"{values['forgeries']} / {values['forgeries']} forgeries detected ({values['real_bytes']} real-bytes, {values['synthetic']} synthetic)",
            f"{values['real_bytes_classes']} classes real-bytes (caps {caps}) · {values['synthetic_only_classes']} synthetic only",
            f"{values['required']} / {values['required']} required case classes",
        ]}  # fmt: skip
    return {}


def check_number_labels(items: Sequence[Mapping[str, Any]], video: str, derived: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every number-label item equals the labels re-derived from data/derived now
    (``derived_number_labels``); a difference, a missing or an extra item refuses."""
    expected = derived_number_labels(video, derived)
    have = {it["segment"]: list(it["text"]) for it in items if it["kind"] == "number_labels"}
    if set(have) != set(expected):
        raise RenderRefused(f"{video}: number labels on {sorted(have)}, derived for {sorted(expected)}")
    for seg, labels in have.items():
        if labels != expected[seg]:
            raise RenderRefused(f"{video} {seg}: the number labels {labels!r} are not the ones derived now, {expected[seg]!r}")
    return [{"segment": seg, "labels": labels, "equal": True} for seg, labels in have.items()]


def _real_moment_check(part: Mapping[str, Any], plan_part: Mapping[str, Any], src: Source,
                       kinds: Sequence[str] | None = None) -> dict[str, Any]:  # fmt: skip
    """R46 on the verified recording: every decisive event its own evidence gives (or those of
    ``kinds``) inside the frames cut, with 1 s after the last."""
    cut0 = plan_part["source_start"] / OUT_FPS
    cut1 = (plan_part["source_start"] + plan_part["frames"]) / OUT_FPS
    events = [m for m in src.moments or [] if kinds is None or m["kind"] in kinds]
    offsets = [m["offset_s"] for m in events]
    after = cut1 - max(offsets) if offsets else float("nan")
    ok = bool(offsets) and min(offsets) >= cut0 - 1e-9 and after >= narrate.MOMENT_AFTER_S - 1e-9
    return {"status": "pass" if ok else "FAIL", "on": "the verified recording's own evidence", "events": events,
            "cut_in_source_s": [round(cut0, 6), round(cut1, 6)], "after_last_moment_s": round(after, 6) if offsets else None,
            "needs_after_s": narrate.MOMENT_AFTER_S, **({"kinds": list(kinds)} if kinds else {})}  # fmt: skip


def _frame_moment_check(part: Mapping[str, Any], plan_part: Mapping[str, Any]) -> dict[str, Any]:
    """R46 re-measured on the frames actually cut, with the timeline's events (a recorded clip
    part: its events count from its recording's first frame)."""
    mc = part["moment_check"]
    cut0 = plan_part["source_start"] / OUT_FPS
    cut1 = cut0 + plan_part["frames"] / OUT_FPS
    offsets = [e["offset_s"] for e in mc["events"]]
    after = cut1 - max(offsets)
    ok = min(offsets) >= cut0 - 1e-9 and after >= narrate.MOMENT_AFTER_S - 1e-9
    return {"status": "pass" if ok else "FAIL", "on": "the frames cut (timeline events)", "events": mc["events"],
            "cut_s": [round(cut0, 6), round(cut1, 6)], "after_last_moment_s": round(after, 6),
            "needs_after_s": narrate.MOMENT_AFTER_S}  # fmt: skip


def wav_seconds(path: Path) -> tuple[float, int]:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate(), w.getnframes()


def render_checks(tl: Timeline, parts: Sequence[Mapping[str, Any]], pieces: Sequence[Mapping[str, Any]],
                  items: Sequence[Mapping[str, Any]], sources: Mapping[str, Source] | None) -> dict[str, Any]:  # fmt: skip
    """Every render-time check, each recorded with its status; ``all_pass`` is false on any FAIL
    (``flagged`` and ``to run at render`` are not failures but are reported)."""
    plan_by = {(p["segment"], p["index"]): p for p in parts}
    wavs = tl.doc["audio"]["wavs_used"]
    out: dict[str, Any] = {}

    # R46 (1): moments
    moments = []
    for row in tl.rows:
        for pi, part in enumerate(row["parts"]):
            mc = part["moment_check"]
            key, plan_part = part_key(part), plan_by[(row["id"], pi)]
            entry = {"segment": row["id"], "part": pi, "kind": part["kind"], "source": key, "timeline": mc.get("status")}
            if mc.get("status") == "not applicable":
                entry.update(status="not applicable", reason=mc.get("reason"))
            elif sources is not None and key in sources and sources[key].moments:
                entry.update(_real_moment_check(part, plan_part, sources[key]))
            elif mc.get("source_status") == "planned" or mc.get("recheck_at_render"):
                entry.update(status="to run at render", reason="planned: the real recording (V11b) is not given; "
                             "the timeline's planned check " + str(mc.get("status")))  # fmt: skip
            elif "events" in mc:
                entry.update(_frame_moment_check(part, plan_part))
            else:
                entry.update(status=mc.get("status", "skipped"), reason=mc.get("reason"))
            moments.append(entry)
    out["R46_moments"] = {"rule": "R46: each window holds its decisive moment with at least 1 s after it", "parts": moments}

    # R46 (2): narration, measured from the wav files at the laid-out starts, per unit
    units: list[list[Mapping[str, Any]]] = []
    for row in tl.rows:
        if units and row.get("group") and units[-1][-1].get("group") == row.get("group"):
            units[-1].append(row)
        else:
            units.append([row])
    narr = []
    for unit in units:
        voiced = [r for r in unit if r.get("audio_s") is not None]
        unit_end = unit[-1]["end_s"]
        for k, r in enumerate(voiced):
            seconds, _n = wav_seconds(Path(wavs[r["id"]]["wav"]))
            limit = voiced[k + 1]["audio_start_s"] if k + 1 < len(voiced) else unit_end
            has = limit - r["audio_start_s"]
            narr.append({"segment": r["id"], "audio_measured_s": round(seconds, 6), "audio_start_s": r["audio_start_s"],
                         "needs_s": round(seconds + narrate.PAD_S, 6), "has_s": round(has, 6),
                         "status": "pass" if has + 1e-6 >= seconds + narrate.PAD_S else "FAIL"})  # fmt: skip
    out["R46_narration"] = {"rule": "R46: each window is at least its narration + 0.5 s (a group as one unit, R-V51)", "segments": narr}

    # R-V51 groups
    groups = []
    for g in tl.doc["timeline"]["groups"]:
        members = [r for r in tl.rows if r["id"] in g["members"]]
        audio = sum(wav_seconds(Path(wavs[r["id"]]["wav"]))[0] + narrate.PAD_S for r in members if r["id"] in wavs)
        windows = sum(p["window_s"] for r in members for p in r["parts"])
        expected = max(audio, windows)
        groups.append({"group": g["group"], "members": g["members"], "duration_s": g["duration_s"],
                       "sum_audio_plus_pad_s": round(audio, 6), "sum_windows_s": round(windows, 6),
                       "literal_per_segment_s": g["literal_per_segment_s"],
                       "status": "pass" if g["duration_s"] + 1e-6 >= expected else "FAIL"})  # fmt: skip
    out["R-V51_groups"] = {"rule": "R-V51 (amended): a group is one unit, max(Σ(audio_i + 0.5 s), Σwindows); the literal per-segment figure is recorded",
                           "groups": groups, "literal_per_segment_total_s": tl.doc["timeline"]["literal_per_segment_total_s"]}  # fmt: skip

    # R41-N21: the demo's adversarial stop in its window
    if tl.video == DEMO:
        rc = [c for r in tl.rows for c in r.get("render_checks", [])]
        n21 = next((r for r in tl.rows if r["id"] == "N21"), None)
        entry = {"id": "R41-N21", "check": rc[0]["check"] if rc else None, "timeline_planned_check": rc[0]["planned_check"] if rc else None}
        src = (sources or {}).get("adversarial side by side")
        if n21 is None:
            entry["status"] = "FAIL"
            entry["reason"] = "no N21 segment"
        elif src is None or not src.moments:
            entry["status"] = "flagged"
            entry["reason"] = "the adversarial recording (V11b) does not exist yet: the stop is checked only on the plan"
        else:
            pi = next(i for i, p in enumerate(n21["parts"]) if p["kind"] == "clip")
            check = _real_moment_check(n21["parts"][pi], plan_by[("N21", pi)], src, kinds=("stop",))
            verdict = [x for x in pieces if x["segment"] == "N21" and x["kind"] == "result_labels"]
            whole = bool(verdict) and verdict[0]["a"] == plan_by[("N21", pi)]["start"] and verdict[0]["b"] == plan_by[("N21", pi)]["end"]
            entry.update(stop=check, verdict_label_whole_window=whole, status="pass" if check["status"] == "pass" and whole else "FAIL")
        out["R41-N21"] = entry
        # U26: no lineage still pairs in the demo
        stills = [p for r in tl.rows for p in r["parts"] if p.get("clip") == "pipe_d_lineage interior stills"]
        captions = [it for it in items if it["kind"] == "still_captions"]
        out["U26"] = {"rule": "U26: the demo's lineage window is one pure chase; no still pairs",
                      "still_parts": len(stills), "still_captions": len(captions),
                      "status": "pass" if not stills and not captions else "FAIL"}  # fmt: skip
        out["cap"] = {**narrate.cap_check(tl.total_s), "status": "pass" if tl.total_s <= narrate.DEMO_CAP_S + 1e-9 else "FAIL"}

    total_frames = fr(tl.total_s)
    out["total"] = {"timeline_total_s": tl.total_s, "frames": total_frames, "video_s": total_frames / OUT_FPS,
                    "difference_s": round(total_frames / OUT_FPS - tl.total_s, 6),
                    "status": "pass" if abs(total_frames / OUT_FPS - tl.total_s) <= HALF_FRAME_S + 1e-9 and parts[-1]["end"] == total_frames else "FAIL"}  # fmt: skip

    # R-V56: recorded, never a failure
    out["shared_frames"] = shared_frames(parts, sources)

    statuses = ([m["status"] for m in moments] + [n["status"] for n in narr] + [g["status"] for g in groups]
                + [out[k]["status"] for k in ("R41-N21", "U26", "cap", "total") if k in out])  # fmt: skip
    out["failures"] = _failures(out)
    out["all_pass"] = "FAIL" not in statuses
    out["pending"] = sorted({s for s in statuses if s in ("flagged", "to run at render")})
    return out


# R-V56: montage c4 and physics_fix's execution 3 are one recording (R-V55). At the narration's
# lengths the demo's N10 and N19 cannot be kept apart, so the frames they share are recorded (R41's
# fallback), never refused. Only this pair: N14/N21 and the pipe reuse are approved designs.
SHARED_MONTAGE: Final = "montage c4"
SHARED_FIX: Final = "physics_fix side by side"
SHARED_RULE: Final = ("R-V56: montage c4 and physics_fix execution 3 are one recording (R-V55); the recording frames"
                      " both show in one cut are recorded, not refused")  # fmt: skip
SHARED_SEGMENTS: Final = ("N10", "N19")  # the one pair the ruling's reason was computed for
SHARED_REASON: Final = (
    "R41 fallback (R-V56): at the narration's lengths no N10 cut holding the lift with R46's 1 s is clear of N19"
)
SHARED_RECORDED: Final = "recorded (R-V56)"  # any other pair of segments: no reason was computed for it


def shared_fix_tile() -> str:
    """physics_fix's execution 3 tile, the builder's own label (``make_physics_fix.RIGHT.label``)."""
    from video import make_physics_fix as mpf

    return mpf.RIGHT.label


def _real_launch_dir(src: Source, tile: str | None = None) -> str | None:
    """The real directory (links resolved, R-V55) of a verified source's accepted launch: the
    montage's ``recording``, or one tile of physics_fix's ``launches``; None when the provenance
    names none."""
    block = src.provenance.get("recording") if tile is None else (src.provenance.get("launches") or {}).get(tile)
    launch_dir = (block or {}).get("launch_dir")
    return os.path.realpath(launch_dir) if launch_dir else None


def shared_frames(parts: Sequence[Mapping[str, Any]], sources: Mapping[str, Source] | None) -> dict[str, Any]:
    """R-V56: for each pair of parts of this cut, one showing montage c4 and one physics_fix (whose
    execution 3 tile is the same execution), the real recording directory of each, the recording
    frames each shows (``first_frame`` + ``source_start`` on), and those both show: first and last,
    count and seconds, with the reason (the ruling's for N10/N19, ``SHARED_RECORDED`` for any other
    pair). Without the verified recordings, or when a source's provenance names no accepted launch
    directory, nothing is resolved or counted and the status says why. A cut without the pair
    records no pairs."""
    pairs = []
    for m in (p for p in parts if p.get("key") == SHARED_MONTAGE):
        for f in (p for p in parts if p.get("key") == SHARED_FIX):
            entry: dict[str, Any] = {"segments": [m["segment"], f["segment"]],
                                     "parts": [[m["segment"], m["index"]], [f["segment"], f["index"]]]}  # fmt: skip
            src_m, src_f = (sources or {}).get(SHARED_MONTAGE), (sources or {}).get(SHARED_FIX)
            if src_m is None or src_f is None:
                entry.update(recording=None, shared_frames=None, count=None, seconds=None,
                             status="not resolved: the recordings (V11b) are not given")  # fmt: skip
                pairs.append(entry)
                continue
            tile = shared_fix_tile()
            dirs = {SHARED_MONTAGE: _real_launch_dir(src_m), f"{SHARED_FIX} {tile}": _real_launch_dir(src_f, tile)}
            missing = [k for k, d in dirs.items() if d is None]
            if missing:
                entry.update(real_directories=dirs, recording=None, shared_frames=None, count=None, seconds=None,
                             status=f"not resolved: {', '.join(missing)} names no launch_dir")  # fmt: skip
                pairs.append(entry)
                continue
            spans = {SHARED_MONTAGE: [src_m.first_frame + m["source_start"], src_m.first_frame + m["source_start"] + m["frames"] - 1],
                     f"{SHARED_FIX} {tile}": [src_f.first_frame + f["source_start"],
                                              src_f.first_frame + f["source_start"] + f["frames"] - 1]}  # fmt: skip
            (a0, a1), (b0, b1) = spans.values()
            one = len(set(dirs.values())) == 1
            lo, hi = max(a0, b0), min(a1, b1)
            count = hi - lo + 1 if one and lo <= hi else 0
            entry.update(real_directories=dirs, same_recording=one, recording=next(iter(dirs.values())) if one else None,
                         recording_frames=spans, shared_frames=[lo, hi] if count else None, count=count,
                         seconds=round(count / OUT_FPS, 6), status="recorded")  # fmt: skip
            if count:
                entry["reason"] = SHARED_REASON if tuple(entry["segments"]) == SHARED_SEGMENTS else SHARED_RECORDED
            pairs.append(entry)
    return {"rule": SHARED_RULE, "pairs": pairs}


def _failures(checks: Mapping[str, Any]) -> list[str]:
    fails = []
    for m in checks["R46_moments"]["parts"]:
        if m["status"] == "FAIL":
            fails.append(f"R46 moment {m['segment']} part {m['part']}")
    for n in checks["R46_narration"]["segments"]:
        if n["status"] == "FAIL":
            fails.append(f"R46 narration {n['segment']}")
    for g in checks["R-V51_groups"]["groups"]:
        if g["status"] == "FAIL":
            fails.append(f"R-V51 group {g['group']}")
    for k in ("R41-N21", "U26", "cap", "total"):
        if k in checks and checks[k]["status"] == "FAIL":
            fails.append(k)
    return fails


# =============================================================================================
# audio: the narration mix and its loudness
# =============================================================================================


def mix_narration(tl: Timeline, total_frames: int, out_wav: Path) -> dict[str, Any]:
    """The pinned wavs (each checked against its sha256 and format) placed at the timeline's audio
    starts, sample exact, into one mono 24 kHz 16-bit track exactly the video's length; nothing
    overlaps and nothing runs past the end."""
    preflight.check_output_path(out_wav)
    total = total_frames * SAMPLES_PER_FRAME
    track = bytearray(total * 2)
    placed = []
    wavs = tl.doc["audio"]["wavs_used"]
    taken: list[tuple[int, int, str]] = []
    for row in tl.rows:
        if row.get("audio_s") is None:
            continue
        pin = wavs[row["id"]]
        path = Path(pin["wav"])
        actual = cc.file_sha256(path)
        if actual != pin["sha256"]:
            raise RenderRefused(f"{row['id']}: {path} has sha256 {actual}, not the pinned {pin['sha256']}")
        with wave.open(str(path), "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, WAV_RATE):
                raise RenderRefused(f"{path}: not mono 16-bit {WAV_RATE} Hz")
            n = w.getnframes()
            pcm = w.readframes(n)
        start = round(row["audio_start_s"] * WAV_RATE)
        if start + n > total:
            raise RenderRefused(f"{row['id']}: the narration runs past the end ({start + n} > {total} samples)")
        for a, b, other in taken:
            if start < b and a < start + n:
                raise RenderRefused(f"{row['id']} overlaps {other}")
        taken.append((start, start + n, row["id"]))
        track[start * 2:(start + n) * 2] = pcm
        placed.append({"segment": row["id"], "wav": str(path), "sha256": actual, "samples": n,
                       "duration_s": round(n / WAV_RATE, 6), "timeline_audio_start_s": row["audio_start_s"],
                       "start_sample": start, "offset_s": round(start / WAV_RATE, 6),
                       "end_s": round((start + n) / WAV_RATE, 6), "video_frame": round(start / SAMPLES_PER_FRAME, 3)})  # fmt: skip
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(WAV_RATE)
        w.writeframes(bytes(track))
    return {"wav": str(out_wav), "sha256": cc.file_sha256(out_wav), "samples": total, "rate": WAV_RATE,
            "seconds": total / WAV_RATE, "segments": placed,
            "rule": "each pinned wav at round(audio_start_s x 24000), silence elsewhere; one mono track, no music"}  # fmt: skip


def _ffmpeg(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    run = subprocess.run([ffmpeg_exe(), "-nostdin", "-hide_banner", *args], capture_output=True, text=True,
                         errors="replace", stdin=subprocess.DEVNULL, check=False)  # fmt: skip
    if run.returncode != 0:
        raise RuntimeError(f"ffmpeg failed (exit {run.returncode}): {run.stderr.strip()[-2000:]}")
    return run


def _loudnorm_args(measured: Mapping[str, Any] | None = None) -> str:
    t = LOUDNESS_TARGET
    base = f"loudnorm=I={t['I']}:TP={t['TP']}:LRA={t['LRA']}"
    if measured is None:
        return base + ":print_format=json"
    return (base + f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
            f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
            f":offset={measured['target_offset']}:linear=true:print_format=json")  # fmt: skip


def _last_json(text: str) -> dict[str, Any]:
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise RuntimeError("loudnorm printed no measurement")
    return json.loads(text[start:end + 1])


def loudnorm_measure(wav: Path) -> dict[str, Any]:
    """Pass 1 of ffmpeg's loudnorm on the mix: its measured input loudness."""
    run = _ffmpeg(["-i", str(wav), "-af", _loudnorm_args(), "-f", "null", "-"])
    return _last_json(run.stderr)


_EBU_I = re.compile(r"Integrated loudness:\s*\n\s*I:\s*(-?[\d.]+|-inf) LUFS")
_EBU_LRA = re.compile(r"Loudness range:\s*\n\s*LRA:\s*(-?[\d.]+) LU")
_EBU_TP = re.compile(r"True peak:\s*\n\s*Peak:\s*(-?[\d.]+|-inf) dBFS")


def measure_loudness(path: Path) -> dict[str, Any]:
    """EBU R128 (ffmpeg ebur128, true peak) of a file's audio: integrated LUFS, LRA, true peak dBTP."""
    run = _ffmpeg(["-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    text = run.stderr[run.stderr.rfind("Summary:"):]
    i, lra, tp = _EBU_I.search(text), _EBU_LRA.search(text), _EBU_TP.search(text)
    if not (i and lra and tp):
        raise RuntimeError(f"no ebur128 summary for {path}")
    return {"integrated_lufs": float(i.group(1)), "lra_lu": float(lra.group(1)), "true_peak_dbtp": float(tp.group(1)),
            "method": "ffmpeg ebur128=peak=true (EBU R128, true peak)"}  # fmt: skip


def mux(picture: Path, wav: Path, measured: Mapping[str, Any], out: Path, frames: int) -> tuple[Path, dict[str, Any]]:
    """The narration track first (loudnorm pass 2 with the measured values, resampled to 48 kHz,
    padded and cut by sample count to exactly the picture's length (a cut by time, ``-t``, lands
    80 ms short after loudnorm), AAC mono) as its own file next to ``out``, then the
    picture and that track copied into ``out`` (no re-encode; written atomically below
    ``VIDEO_ROOT``). Two steps because a single one with the picture copied ends the audio early.
    Returns the file and loudnorm's pass-2 report (its normalisation type: linear or dynamic)."""
    preflight.check_output_path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(picture).parent
    audio = work / "narration.m4a"
    preflight.check_output_path(audio)
    part = out.with_name(f".{out.name}.{os.getpid()}.part")
    apart = audio.with_name(f".{audio.name}.{os.getpid()}.part")
    samples = frames * AUDIO_RATE // OUT_FPS
    try:
        run = _ffmpeg(["-loglevel", "info", "-y", "-i", str(Path(wav).absolute()),
                       "-af", f"{_loudnorm_args(measured)},aresample={AUDIO_RATE},apad=whole_len={samples},"
                       f"atrim=end_sample={samples},asetpts=N/SR/TB",
                       "-c:a", "aac", "-b:a", AUDIO_BITRATE, "-ac", "1", "-ar", str(AUDIO_RATE),
                       "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", "-f", "mp4", str(apart)])  # fmt: skip
        report = _last_json(run.stderr)
        os.replace(apart, audio)
        _ffmpeg(["-loglevel", "error", "-y", "-i", str(Path(picture).absolute()), "-i", str(audio.absolute()),
                 "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-map_metadata", "-1", "-fflags", "+bitexact",
                 "-movflags", "+faststart", "-f", "mp4", str(part)])  # fmt: skip
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
        apart.unlink(missing_ok=True)
    return out, report


_AUDIO = re.compile(r"Audio: (?P<codec>\w+)[^\n]*?, (?P<rate>\d+) Hz, (?P<layout>[\w.()]+)")


def decoded_hash(path: Path, stream: str) -> str:
    """sha256 of the decoded ``v`` (raw video frames) or ``a`` (PCM s16) stream (ffmpeg hash muxer)."""
    extra = ["-c:a", "pcm_s16le"] if stream == "a" else []
    run = _ffmpeg(["-i", str(path), "-map", f"0:{stream}:0", *extra, "-f", "hash", "-hash", "sha256", "-"])
    m = re.search(r"SHA256=([0-9a-f]{64})", run.stdout)
    if not m:
        raise RuntimeError(f"no hash for {path} {stream}")
    return m.group(1)


def decoded_audio_samples(path: Path) -> int:
    run = subprocess.run([ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path),
                          "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-ar", str(AUDIO_RATE), "-"],
                         capture_output=True, stdin=subprocess.DEVNULL, check=True)  # fmt: skip
    return len(run.stdout) // 2


def final_facts(path: Path, frames: int) -> dict[str, Any]:
    """The written file: one contract video stream of ``frames`` frames (decoded and counted) and
    one AAC mono 48 kHz audio stream exactly as long as the picture (decoded samples)."""
    info = probe(path)
    text = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path)], capture_output=True,
                          text=True, errors="replace", check=False).stderr  # fmt: skip
    audio = _AUDIO.search(text)
    problems = []
    if info.streams != ("Video", "Audio"):
        problems.append(f"streams {list(info.streams)}")
    if (info.codec, info.pix_fmt, info.width, info.height, info.fps) != ("h264", "yuv420p", OUT_WIDTH, OUT_HEIGHT, OUT_FPS):
        problems.append(f"video {info}")
    if not audio or audio["codec"] != "aac" or int(audio["rate"]) != AUDIO_RATE or audio["layout"] != "mono":
        problems.append(f"audio {audio.groupdict() if audio else None}")
    cc.verify_by_decoding(path, frames)
    samples = decoded_audio_samples(path)
    if samples != frames * AUDIO_RATE // OUT_FPS:
        problems.append(f"audio {samples} samples for {frames} frames")
    if problems:
        raise RuntimeError(f"{path}: " + "; ".join(problems))
    return {"path": str(path), "sha256": cc.file_sha256(path), "bytes": path.stat().st_size, "frames": frames,
            "duration_s": frames / OUT_FPS, "size": [info.width, info.height], "fps": info.fps, "codec": info.codec,
            "pix_fmt": info.pix_fmt, "streams": list(info.streams), "audio": {**audio.groupdict(), "samples": samples,
            "seconds": samples / AUDIO_RATE, "bitrate": AUDIO_BITRATE},
            "contract": "1280x720, 25 fps constant, H.264 yuv420p (BT.709, limited range), real time (speed 1.0);"
            " one AAC mono 48 kHz narration track (no music), loudness normalised (EBU R128)"}  # fmt: skip


# =============================================================================================
# the picture
# =============================================================================================


def render_picture(parts: Sequence[Mapping[str, Any]], sources: Mapping[str, Source], states: Sequence[Mapping[str, Any]],
                   pngs: Sequence[Path], card_png: Path, grid: Path | None, out: Path, *, threads: int | None) -> Path:  # fmt: skip
    """Every part cut from its source (cards from the card background) and joined, and every overlay
    state laid on for exactly its frames, in one encode."""
    inputs: list[str] = []
    chains: list[str] = []
    for i, p in enumerate(parts):
        if p["layout"] == CARD:
            inputs += ["-loop", "1", "-framerate", str(OUT_FPS), "-i", str(card_png.absolute())]
            chains.append(f"[{i}:v]trim=end_frame={p['frames']},setpts=PTS-STARTPTS,{RGB_TO_CONTRACT}[p{i}]")
        elif p["layout"] == GRID:
            if grid is None:
                raise RenderRefused("a grid part without its grid clip")
            inputs += ["-i", str(grid.absolute())]
            chains.append(f"[{i}:v]trim=end_frame={p['frames']},setpts=PTS-STARTPTS,{FINISH_FILTER}[p{i}]")
        else:
            src = sources[p["key"]]
            if src.path is None:
                raise RenderRefused(f"{p['key']}: the source was not built")
            inputs += ["-i", str(src.path.absolute())]
            s = p["source_start"]
            chains.append(f"[{i}:v]trim=start_frame={s}:end_frame={s + p['frames']},setpts=PTS-STARTPTS,{FINISH_FILTER}[p{i}]")
    graph = ";".join(chains) + ";" + "".join(f"[p{i}]" for i in range(len(parts)))
    graph += f"concat=n={len(parts)}:v=1:a=0,setsar=1[b0]"
    n = len(parts)
    for j, (st, png) in enumerate(zip(states, pngs, strict=True)):
        inputs += ["-i", str(Path(png).absolute())]
        graph += f";[b{j}][{n + j}:v]overlay=0:0:enable='between(n,{st['a']},{st['b'] - 1})'[b{j + 1}]"
    graph += f";[b{len(states)}]{FINISH_FILTER}[v]"
    total = sum(p["frames"] for p in parts)
    return run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]", "-frames:v", str(total)], out,
                      frames=total, threads=threads)  # fmt: skip


def card_background(out: Path) -> Path:
    preflight.check_output_path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (OUT_WIDTH, OUT_HEIGHT), CARD_BACKGROUND[:3]).save(out, format="PNG")
    return out


# =============================================================================================
# one video
# =============================================================================================


@dataclass
class Plan:
    video: str
    timeline: Timeline
    items: list[dict[str, Any]]
    parts: list[dict[str, Any]]
    pieces: list[dict[str, Any]]
    states: list[dict[str, Any]]
    checks: dict[str, Any]
    captions: list[dict[str, Any]] | None = None  # montage caption positions (make_caption), with the recordings


def plan_video(video: str, *, data: Mapping[str, Any], onscreen: Mapping[str, Any], narration_root: Path,
               sources: Mapping[str, Source] | None) -> Plan:  # fmt: skip
    """Everything that needs no picture: the guard on the data, the parts and pieces in frames, the
    states, and the render checks."""
    items = check_items(onscreen, data, video)
    tl = load_timeline(video, narration_root)
    narration = load_json(Path(tl.doc["narration"]["path"]))
    if narration.get("data", {}).get("sha256") != narrate.sha256_file(narrate.DATA_PATH):
        raise RenderRefused(f"{video}: v2.json changed since the narration was synthesized")
    if narrate.sha256_file(Path(tl.doc["narration"]["path"])) != tl.doc["narration"]["sha256"]:
        raise RenderRefused(f"{video}: narration.json changed since the timeline was written")
    parts = plan_parts(tl, sources)
    pieces = plan_items(tl, items, parts, sources)
    states = plan_states(pieces, parts)
    checks = render_checks(tl, parts, pieces, items, sources)
    plan = Plan(video, tl, items, parts, pieces, states, checks)
    if sources:
        plan.captions = place_captions(plan, sources)
    return plan


def place_captions(plan: Plan, sources: Mapping[str, Source] | None) -> list[dict[str, Any]]:
    """Every montage caption piece's position from the montage builder (``make_caption`` on the V12
    lines, over the frames actually cut, with the verified recording's evidence: c1 top, c8 off the
    pedestrian (U30), the others bottom). Without the recordings the positions stay unset (the
    render refuses; the plan checks the fit at the anchor's default and says so)."""
    from video import make_physics_montage as mpm

    placed = []
    by = {(p["segment"], p["index"]): p for p in plan.parts}
    for piece in plan.pieces:
        if piece["kind"] != "caption":
            continue
        part = by[(piece["segment"], piece["part"])]
        src = (sources or {}).get(part["key"])
        if src is None or not src.caption:
            continue
        info = src.caption
        first = src.first_frame + part["source_start"]
        t0 = cc.frame_to_time(first, info["first_frame_t_s"])
        t1 = cc.frame_to_time(first + part["frames"] - 1, info["first_frame_t_s"])
        try:
            caption = mpm.make_caption(info["capability"], list(piece["text"]), Path(info["evidence"]), t_start=t0, t_end=t1)
        except ValueError as exc:
            raise RenderRefused(f"{piece['segment']} caption: {exc}") from exc
        piece["position"] = caption.position
        piece["position_rule"] = {**caption.position_rule, "window_s": [t0, t1], "builder": "make_physics_montage.make_caption"}
        placed.append({"segment": piece["segment"], "position": caption.position})
    return placed


def draw_states(plan: Plan, directory: Path, *, fit_only: bool = False) -> tuple[list[Path], list[str]]:
    """Every state's PNG; the problems of text that does not fit are returned, not raised. With
    ``fit_only`` (the plan, without the recordings) a caption whose position is not yet chosen is
    drawn at its anchor's default (c8: bottom) to check that it fits."""
    pngs, problems = [], []
    defaults = {"caption_top_left": "top", "caption_bottom_left": "bottom", "caption_off_actor": "bottom"}
    for j, st in enumerate(plan.states):
        visible = [plan.pieces[i] for i in st["pieces"]]
        if fit_only:
            visible = [{**p, "position": p.get("position") or defaults[p["at"]]} if p["kind"] == "caption" else p for p in visible]
        try:
            pngs.append(draw_state(visible, directory / f"state-{j:03d}.png", all_pieces=plan.pieces))
        except ValueError as exc:
            problems.append(f"state {j} (frames {st['a']}..{st['b'] - 1}, {[p['segment'] + ' ' + p['kind'] for p in visible]}): {exc}")
    return pngs, problems


def build_grid(plan: Plan, sources: Mapping[str, Source], work: Path, *, threads: int | None) -> Path | None:
    grid_parts = [p for p in plan.parts if p["layout"] == GRID]
    if not grid_parts:
        return None
    tiles = [(sources[t["source"]].ensure(work, threads), t["source_start"]) for t in grid_tiles(plan.timeline, sources)]
    return grid_clip(tiles, work / "grid.mp4", grid_parts[0]["frames"], threads=threads)


def _picks(plan: Plan, limit: int = 16, spread: int = 6) -> list[tuple[int, str]]:
    """Contact-sheet frames: the middle of every overlay state (each text state once) and
    ``spread`` evenly spaced frames, at most ``limit`` in all, in order."""
    total = plan.parts[-1]["end"]
    picks: dict[int, str] = {}
    for st in plan.states:
        mid = (st["a"] + st["b"]) // 2
        kinds = ", ".join(sorted({plan.pieces[i]["kind"] for i in st["pieces"]}))
        picks[mid] = f"{plan.pieces[st['pieces'][0]]['segment']}: {kinds}"
    for f in cc.evenly_spaced_frames(total, spread):
        seg = next(p["segment"] for p in plan.parts if p["start"] <= f < p["end"])
        picks.setdefault(f, f"{seg}")
    chosen = sorted(picks)
    if len(chosen) > limit:
        step = len(chosen) / limit
        chosen = [chosen[int(k * step)] for k in range(limit)]
    return [(f, f"frame {f} (t = {f / OUT_FPS:.2f} s) {picks[f]}") for f in chosen]


def render_video(plan: Plan, sources: Mapping[str, Source], out_root: Path, *, threads: int | None,
                 tool: Mapping[str, Any], sources_provenance: Mapping[str, Any],
                 derived: tuple[Mapping[str, Any], Mapping[str, Any]] | None = None) -> dict[str, Any]:  # fmt: skip
    """Render one planned video: refuses unless the checks passed and every source is here; draws the
    states, encodes the picture, mixes and normalises the narration, muxes, checks the file, writes
    the contact sheet, the srt (copied, not burned) and the provenance."""
    video = plan.video
    if not plan.checks["all_pass"]:
        raise RenderRefused(f"{video}: render checks failed: {plan.checks['failures']}")
    if plan.checks["pending"]:
        raise RenderRefused(f"{video}: checks not run ({plan.checks['pending']}): the real recordings are needed")
    missing = [k for k in needed_sources(plan.timeline) if k not in sources]
    if missing:
        raise RenderRefused(f"{video}: no verified picture source for {missing} (planned: V11b's recordings)")
    record = check_record_texts(plan.items, plan.timeline, sources)
    numbers: dict[str, Any] = {"checked": False, "why": "no number labels"}
    if any(it["kind"] == "number_labels" for it in plan.items):
        files, info = derived if derived is not None else load_derived()
        numbers = {"checked": True, "labels": check_number_labels(plan.items, video, files), "derived": dict(info),
                   "rule": "U23 / U19: re-derived at burn time from data/derived (make_overall_demo.results_values,"
                   " make_adversarial.check_derived / filled_values) and equal to the approved text"}  # fmt: skip
    unplaced = [p["segment"] for p in plan.pieces if p["kind"] == "caption" and "position" not in p]
    if unplaced:
        raise RenderRefused(f"{video}: caption positions not chosen from the recordings for {sorted(set(unplaced))}")
    out_dir = Path(out_root) / video
    preflight.check_output_path(out_dir)
    work = out_dir / "work"
    pngs, problems = draw_states(plan, work / "overlays")
    if problems:
        raise RenderRefused(f"{video}: text that does not fit: {problems}")
    source_work = Path(out_root) / "_sources"
    for key in needed_sources(plan.timeline):
        sources[key].ensure(source_work, threads)
    card = card_background(work / "card-background.png")
    grid = build_grid(plan, sources, work, threads=threads)
    total = plan.parts[-1]["end"]
    picture = render_picture(plan.parts, sources, plan.states, pngs, card, grid, work / "picture.mp4", threads=threads)
    mix = mix_narration(plan.timeline, total, work / "narration-mix.wav")
    measured = loudnorm_measure(Path(mix["wav"]))
    final, pass2 = mux(picture, Path(mix["wav"]), measured, out_dir / f"{video}.mp4", total)
    facts = final_facts(final, total)
    loudness = measure_loudness(final)
    loud_ok = (abs(loudness["integrated_lufs"] - LOUDNESS_TARGET["I"]) <= LOUDNESS_TOLERANCE_LU
               and loudness["true_peak_dbtp"] <= TRUE_PEAK_LIMIT_DBTP)  # fmt: skip
    srt_out = out_dir / f"{video}.srt"
    srt_bytes = plan.timeline.srt_path.read_bytes()
    srt_out.write_bytes(srt_bytes)
    picks = _picks(plan)
    stills = [extract_frame(final, f, out_dir / "stills" / f"still-f{f:05d}.png") for f, _ in picks]
    sheet = contact_sheet(stills, [label for _, label in picks], out_dir / "contact-sheet.png")
    after = {
        "frames": {"status": "pass", "frames": facts["frames"], "expected": total},
        "audio_length": {"status": "pass", "audio_s": facts["audio"]["seconds"], "video_s": facts["duration_s"]},
        "loudness": {"status": "pass" if loud_ok else "FAIL", "target": dict(LOUDNESS_TARGET),
                     "tolerance_lu": LOUDNESS_TOLERANCE_LU, "true_peak_limit_dbtp": TRUE_PEAK_LIMIT_DBTP, **loudness},
    }  # fmt: skip
    doc = {
        "schema": SCHEMA,
        "video": video,
        "decisions": list(DECISIONS),
        "tool": dict(tool),
        "inputs": render_inputs(plan.timeline),
        "output": {**facts, "contact_sheet": str(sheet), "stills": [str(s) for s in stills]},
        "subtitles": {"path": str(srt_out), "sha256": cc.file_sha256(srt_out), "burned": False,
                      "same_bytes_as": str(plan.timeline.srt_path), "cues": len(plan.timeline.cues)},
        "picture": {
            "parts": plan.parts,
            "sources": {k: {"path": str(v.path), "frames": v.frames, "layout": v.layout, "status": v.status,
                            "first_frame": v.first_frame, "moments": v.moments, "record_texts": v.record_texts, **v.provenance,
                            # V11d: what the source clip holds at its position 0; whether a video shows it is
                            # recorded per part (picture.parts: first_frame_shown_as)
                            **({"source_clip_first_frame_rule": {"position_0_holds_recording_frame": v.first_frame_rule["first_frame_shown_as"],
                                                                 "reason": v.first_frame_rule["first_frame_reason"]}}
                               if v.first_frame_rule else {})}
                        for k, v in sources.items() if k in needed_sources(plan.timeline)},
            "sources_provenance": dict(sources_provenance),
            "generations": {
                "rule": "lossy encodes (libx264 crf 14) each frame goes through, R18",
                "per_source": {k: sources[k].generations + 1 for k in needed_sources(plan.timeline) if k in sources},
                "grid": "a grid tile: its source's encode, the grid's, then the final picture's (3)" if any(p["layout"] == GRID for p in plan.parts) else None,
                "cards": "1 (the final picture's encode, from the card background PNG)",
                "text": "every source is encoded once from its verified PNG frames (the interior still pairs in one encode"
                " with their join); the final picture is one more encode (cuts, joins and every overlay in one pass)",
            },
            "caption_positions": plan.captions,
            "card_background": list(CARD_BACKGROUND[:3]),
        },  # fmt: skip
        "on_screen_text": {
            "rules": "V12 §0 (U32, U38): titles of 6 words or fewer, labels, one source line, verbatim prompts"
            " only while narrated, D1 / D2 labels 4 s; every item equals the approved data",
            "items": plan.items,
            "pieces": [{k: v for k, v in p.items()} | {"frames": [p["a"], p["b"] - 1], "seconds": [p["a"] / OUT_FPS, p["b"] / OUT_FPS]}
                       for p in plan.pieces],
            "states": [{**st, "png": str(png), "png_sha256": cc.file_sha256(png)} for st, png in zip(plan.states, pngs, strict=True)],
            "burned_lines": item_lines(plan.items),
            "guard": {"approved_equal": True, "approval": APPROVAL, "paragraphs": "none (U32)",
                      "record_texts": record, "derived_numbers": numbers},
        },  # fmt: skip
        "audio": {
            "mix": mix,
            "loudness_pass_1": measured,
            "normalisation": {"filter": _loudnorm_args(measured), "target": dict(LOUDNESS_TARGET),
                              "pass_2": pass2, "type": pass2.get("normalization_type"),
                              "encoder": f"aac {AUDIO_BITRATE} mono {AUDIO_RATE} Hz"},
            "written_file": loudness,
            "kokoro": {k: plan.timeline.doc["audio"][k] for k in ("byte_reproducible", "statement", "run")},
        },  # fmt: skip
        "checks": {**plan.checks, "after_render": after,
                   "all_pass": plan.checks["all_pass"] and all(v["status"] == "pass" for v in after.values())},
    }
    path = cc.write_provenance(out_dir / f"{video}.json", doc)
    return {"video": video, "mp4": final, "provenance": path, "contact_sheet": sheet, "document": doc}


# =============================================================================================
# determinism
# =============================================================================================


def compare_renders(first: Path, second: Path) -> dict[str, Any]:
    """Two renders of one video: byte-identical files, else decoded video and audio compared."""
    same = cc.file_sha256(first) == cc.file_sha256(second)
    out: dict[str, Any] = {"first": str(first), "second": str(second), "first_sha256": cc.file_sha256(first),
                           "second_sha256": cc.file_sha256(second), "mp4_byte_identical": same}  # fmt: skip
    for stream, name in (("v", "video"), ("a", "audio")):
        a, b = decoded_hash(first, stream), decoded_hash(second, stream)
        out[f"decoded_{name}_sha256"] = [a, b]
        out[f"decoded_{name}_identical"] = a == b
    return out


# =============================================================================================
# command line
# =============================================================================================


def _check_out_root(path: Path) -> None:
    """``--out-root`` must be below VIDEO_ROOT (``preflight.check_output_path``); outside it is a
    refusal (exit 6), not a traceback."""
    try:
        preflight.check_output_path(path)
    except ValueError as exc:
        raise RenderRefused(f"--out-root: {exc}") from exc


def _plan_command(args: argparse.Namespace) -> int:
    data = narrate.load_data()
    onscreen = load_onscreen()
    root = Path(args.out_root) / "_plan"
    _check_out_root(root)
    sources = index_sources(Path(args.recordings))[0] if args.recordings else None
    worst = 0
    summary = {}
    for video in args.videos:
        plan = plan_video(video, data=data, onscreen=onscreen, narration_root=Path(args.timeline_root), sources=sources)
        _pngs, problems = draw_states(plan, root / video, fit_only=True)
        needed = needed_sources(plan.timeline)
        numbers = None
        if any(it["kind"] == "number_labels" for it in plan.items):
            numbers = check_number_labels(plan.items, video, load_derived()[0])
        summary[video] = {"frames": plan.parts[-1]["end"], "seconds": plan.parts[-1]["end"] / OUT_FPS,
                          "timeline_total_s": plan.timeline.total_s, "parts": len(plan.parts), "items": len(plan.items),
                          "states": len(plan.states), "checks_all_pass": plan.checks["all_pass"],
                          "failures": plan.checks["failures"], "pending": plan.checks["pending"],
                          "text_not_fitting": problems, "sources_needed": needed,
                          "sources_missing": [k for k in needed if k not in PIPE_SOURCES and not (sources and k in sources)],
                          "record_texts": "checked at render, against the verified recordings (I2)",
                          "number_labels": numbers or "none", "shared_frames": plan.checks["shared_frames"]["pairs"]}  # fmt: skip
        if not plan.checks["all_pass"] or problems:
            worst = EXIT_CHECK_FAILED
        (root / video).mkdir(parents=True, exist_ok=True)
        timeline = {"path": str(plan.timeline.path), "rule": plan.timeline.doc["rule"],
                    **({"rule_r62": plan.timeline.doc["rule_r62"]} if timeline_r62(plan.timeline) else {})}  # fmt: skip
        (root / video / "plan.json").write_text(json.dumps({"timeline": timeline, "parts": plan.parts, "pieces": plan.pieces,
                                                            "states": plan.states, "checks": plan.checks},
                                                           indent=1, ensure_ascii=False) + "\n", encoding="utf-8")  # fmt: skip
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return worst


def _render_command(args: argparse.Namespace) -> int:
    """Plan every video first (checks, pending), then verify the sources it needs (the pipe chain;
    the index's recordings), then render. Nothing is written for a video that is refused."""
    data = narrate.load_data()
    onscreen = load_onscreen()
    out_root = Path(args.out_root)
    _check_out_root(out_root)
    sources: dict[str, Source] = {}
    prov: dict[str, Any] = {}
    if args.recordings:
        planned, prov["recordings_index"] = index_sources(Path(args.recordings))
        sources.update(planned)
    plans = {v: plan_video(v, data=data, onscreen=onscreen, narration_root=Path(args.timeline_root), sources=sources)
             for v in args.videos}  # fmt: skip
    bad = {v: (p.checks["failures"], p.checks["pending"]) for v, p in plans.items() if not p.checks["all_pass"] or p.checks["pending"]}
    if bad:
        print(json.dumps(bad, indent=1), file=sys.stderr)
        return EXIT_CHECK_FAILED
    if any(k in PIPE_SOURCES for p in plans.values() for k in needed_sources(p.timeline)):
        pipe, prov["pipe"] = pipe_sources()
        sources.update(pipe)
    tool = cc.tool_info(REPO, sys.argv, "video/render_narrated.py")
    worst = 0
    for video in plans:
        plan = plan_video(video, data=data, onscreen=onscreen, narration_root=Path(args.timeline_root), sources=sources)
        result = render_video(plan, sources, out_root, threads=args.threads, tool=tool, sources_provenance=prov)
        doc = result["document"]
        print(f"{video}: {result['mp4']} {doc['output']['frames']} frames {doc['output']['duration_s']} s"
              f" sha256 {doc['output']['sha256']} I {doc['audio']['written_file']['integrated_lufs']} LUFS"
              f" TP {doc['audio']['written_file']['true_peak_dbtp']} dBTP checks {doc['checks']['all_pass']}")
        if not doc["checks"]["all_pass"]:
            worst = EXIT_CHECK_FAILED
    return worst


def _compare_command(args: argparse.Namespace) -> int:
    """Compare two renders of each video and print the result. By default (V11c's determinism
    check: two renders of the same inputs and code) the result is recorded as ``determinism`` in
    the ``--first`` video's json; ``--no-record`` writes nothing into either root (for comparing
    renders of different versions, e.g. a delivered cut against a check render)."""
    for video in args.videos:
        first = Path(args.first) / video / f"{video}.mp4"
        second = Path(args.second) / video / f"{video}.mp4"
        result = compare_renders(first, second)
        if args.no_record:
            print(json.dumps({video: result}, indent=1))
            continue
        prov = Path(args.first) / video / f"{video}.json"
        doc = load_json(prov)
        doc["determinism"] = {**result, "rule": "rendered twice from the same inputs and code; when the mp4 bytes"
                              " differ, the decoded video frames and audio samples are compared by sha256"}  # fmt: skip
        cc.write_provenance(prov, doc)
        print(json.dumps({video: result}, indent=1))
    return 0


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="video.render_narrated", description=(__doc__ or "").split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "render", "compare"):
        p = sub.add_parser(name)
        p.add_argument("--video", dest="videos", action="append", choices=VIDEOS)
        if name != "compare":
            p.add_argument("--out-root", required=name == "render", default=str(Path(preflight.VIDEO_ROOT) / "raw" / "v12b2-check"))
            p.add_argument("--timeline-root", "--narration-root", dest="timeline_root", default=str(narrate.out_root(narrate.TIMELINE_DIR)),
                           help="where <video>/timeline.json and the .srt are (default: the R62 timelines, raw/narration/v2b;"
                           " --narration-root is an old alias)")  # fmt: skip
            p.add_argument("--recordings", default=None, help="a scenelab.video.render-recordings/v1 index (V11b's recordings: directories only)")
            p.add_argument("--threads", type=int, default=None)
        else:
            p.add_argument("--first", required=True)
            p.add_argument("--second", required=True)
            p.add_argument("--no-record", action="store_true",
                           help="write nothing into either root (default: the result goes into --first's json as determinism)")  # fmt: skip
    args = parser.parse_args(argv)
    if not args.videos:
        args.videos = list(VIDEOS) if args.command == "plan" else parser.error("--video is required")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Exit 6 (``EXIT_CHECK_FAILED``) for every refusal, never a traceback: the render's own (an
    ``--out-root`` outside VIDEO_ROOT among them), a source's, the burn guard's, the narration
    data's, and (N1, N2) a bad redress apply record (``video.redress.RedressRefused``), a missing key
    in one, or a git read that failed (``replay_common.GitError``)."""
    from video.redress import RedressRefused

    args = parse_args(argv)
    try:
        return {"plan": _plan_command, "render": _render_command, "compare": _compare_command}[args.command](args)
    except (RenderRefused, SourceRefused, cc.UnapprovedText, narrate.DataError, RedressRefused, KeyError,
            replay_common.GitError) as exc:  # fmt: skip
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_CHECK_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
