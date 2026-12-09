"""The ``system_walkthrough`` clip (task V8c, tier 2, all RQs): three cards of verbatim text built
from a read-only query of the pilot database, interleaved with two delivered pipe clips (user
decision U21, Q25).

Parts, in order:

1. a card (three paragraphs): condition D on the pipe task (pilot block 2, seed 33), how a run
   proposes, refines and ranks, and when it is accepted;
2. a card: how many candidates the D run made, how many initial and refinements, the rounds, and
   that all passed gate H;
3. the delivered clip ``pipe_a_vs_d``, whole;
4. a card: the selected candidate's round and kind, and the replay seeds that passed H and V;
5. the delivered clip ``pipe_d_lineage`` without its own reason card: the chase side by side and
   the t = 0, 10 and 20 s interior still pairs (U18). The frame range is read from the clip's
   provenance (its card is the first ``title_card_frames`` frames), never typed here.

Every card is U16: up the longer of 4 s and one second per 20 characters of its text.

Data (U21): pilot run ``c73196cc-35a0-4df6-97d1-6a5a1f98dc2d``, queried read only at build time by
``video.pilot_stats`` (in the pipe worktree's environment, which has psycopg) and stored as JSON
below ``VIDEO_ROOT/raw/system_walkthrough/`` with the query text and the proof that the connection
was read only. The render (in the video venv, which has no psycopg and no database access)
re-checks that file, and the pilot block and seed against ``pipe_a_vs_d``'s provenance.

Burn guard (U21): nothing is drawn unless the filled numbers are exactly 12 candidates, 3 initial,
9 refinements, last round 3, 12 passing gate H, winner round 1 (a refinement), the run ACCEPTED,
replay seeds 11, 22 and 33 with all_h_passed and all_v_passed true, block 2 and seed 33 as in
``pipe_a_vs_d``'s provenance; and then unless the composed paragraphs are exactly
``APPROVED_LINES`` (``clip_common.require_approved_lines``). Both source clips are checked against
their pinned sha256 and their provenance first.

Query first: see ``video.pilot_stats``.

Render (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_system_walkthrough --threads 4

Outputs: ``<out-root>/system_walkthrough.mp4``, ``system_walkthrough.json`` (provenance,
``isarc27-video-clip/v1``) and ``<out-root>/system_walkthrough/`` (stills, ``contact-sheet.png``,
intermediates in ``work/``). ``--plan-only`` checks everything and prints the burned lines,
writing nothing.

The two source clips are cut and joined in one re-encode (``compose.concat`` with a ``Cut``):
every part is one more lossy generation at crf 14 (ruling R18); the provenance says so.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageChops, ImageStat

from video import clip_common as cc
from video import manifest, preflight
from video.clip_common import dig
from video.compose import Cut, concat, contact_sheet, title_card
from video.encode import extract_frame
from video.pilot_stats import RUN_ID, RUN_STATUS, check_stats, seeds_text, stats_path, stats_values

CLIP_ID: Final = "system_walkthrough"
DECISION: Final = "U21"
DECISIONS: Final = {
    "U21": "Q25, approved by the user 11/03: the five parts and the exact text of the three cards,"
    " burned only after the code checks (numbers 12/3/9/3/12, winner round 1, run ACCEPTED, replay"
    " seeds 11/22/33 passed H and V, block 2 and seed 33 as in pipe_a_vs_d)",
    "U16": "a card of verbatim text stays up the longer of 4 s and one second per 20 characters",
    "U18": "the pipe_d_lineage part keeps the t = 0 s, 10 s and 20 s interior_fixed pairs",
    "R18": "one more lossy generation at crf 14 is accepted practice",
}
DEFAULT_MANIFEST: Final = Path(__file__).with_name("clips.yaml")

PIPE_A_VS_D: Final = "pipe_a_vs_d"
PIPE_D_LINEAGE: Final = "pipe_d_lineage"
# The delivered clips this one is made from (sha256 of the mp4 and of its provenance's output).
SOURCE_SHA256: Final = {
    PIPE_A_VS_D: "8f07c0d5da6677f7a34a68d7abec8a16cbf0c84d04e3e5cd9aed2c1133097287",
    PIPE_D_LINEAGE: "2fa58020c548a89ce9712249528ae2e742c450b5d34a6c1359d9e5370051ed35",
}
# the delivered pilot pair (pipe_a_vs_d's provenance): block 2 of the held-out scene, seed 33
EXPECTED_BLOCK: Final = 2
EXPECTED_SEED: Final = 33
CUT_TOLERANCE: Final = 4.0  # mean abs pixel difference (0..255) of a cut frame from its source frame

# What the user approved (U21). The burn guard compares the values read from the database and from
# the delivered provenance with these and refuses on any difference.
APPROVED_VALUES: Final = {
    "block": "2",
    "seed": "33",
    "n": "12",
    "initial": "3",
    "refine": "9",
    "max_round": "3",
    "h_pass": "12",
    "winner_round": "1",
    "replay_seeds": "11, 22 and 33",
}
# Every paragraph burned by this script, in order, exactly as the user approved it (U21): the
# first card's three, the second card's one, the fourth card's one. (The clips carry their own.)
APPROVED_LINES: Final = (
    "Condition D on the pipe task (pilot block 2, seed 33).",
    "Candidates are proposed and run in Unity; evolution adds refinement children; ranking"
    " compares those that pass gate H.",
    "The run is accepted only if gates H and V hold on every replay of the selected candidate.",
    "This run produced 12 candidates (3 initial, 9 refinements) over rounds 0-3. All 12 passed"
    " gate H.",
    "The selected candidate is a round-1 refinement. Its replays at seeds 11, 22 and 33 passed H"
    " and V, so the run was accepted.",
)


class WalkthroughRefused(ValueError):
    """An input, a database result or a source clip that must not be used for the clip, with what
    is wrong."""


# =============================================================================================
# the delivered clips
# =============================================================================================


@dataclass(frozen=True)
class SourceClip:
    clip_id: str
    path: Path
    provenance_path: Path
    provenance: Mapping[str, Any]
    frames: int  # of the whole mp4
    sha256: str


def load_source(
    clip_id: str, clips_root: Path, pinned: Mapping[str, str] | None = None
) -> SourceClip:
    """A delivered clip checked against its pin and its provenance: the mp4's sha256 equals the
    pinned one (``pinned``, default this clip's ``SOURCE_SHA256``) and the provenance's
    ``output.sha256``, the contract holds, and the frame count is the provenance's."""
    pins = SOURCE_SHA256 if pinned is None else pinned
    path = Path(clips_root) / f"{clip_id}.mp4"
    provenance_path = Path(clips_root) / f"{clip_id}.json"
    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        actual = cc.file_sha256(path)
        info = cc.clip_facts(path, int(provenance["output"]["frames"]))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        raise WalkthroughRefused(f"cannot use {path}: {exc}") from exc
    problems = []
    if actual != pins.get(clip_id):
        problems.append(f"sha256 {actual}, pinned {pins.get(clip_id)}")
    if dig(provenance, "output", "sha256") != actual:
        problems.append(f"its provenance says sha256 {dig(provenance, 'output', 'sha256')!r}")
    if provenance.get("clip_id") != clip_id:
        problems.append(f"its provenance is of clip {provenance.get('clip_id')!r}")
    if provenance.get("schema") != cc.SCHEMA:
        problems.append(f"its provenance schema is {provenance.get('schema')!r}")
    if problems:
        raise WalkthroughRefused(f"{path}: " + "; ".join(problems))
    return SourceClip(clip_id, path, provenance_path, provenance, info["frames"], actual)


def lineage_range(source: SourceClip) -> tuple[int, int]:
    """``(start, count)``: the frames of ``pipe_d_lineage`` after its own reason card (its first
    ``title_card_frames`` frames), read from its provenance, which must say the same card length in
    three places and break the clip into exactly card, one side by side and three interior pairs."""
    doc = source.provenance
    parts = dig(doc, "window_rule", "parts")
    if not isinstance(parts, Mapping):
        raise WalkthroughRefused(f"{source.provenance_path} has no window_rule.parts")
    segments = doc.get("segments")
    first = segments[0] if isinstance(segments, list) and segments else {}
    if first.get("part") != "title card":
        raise WalkthroughRefused(f"{source.provenance_path}: its first segment is not the title card")
    card = [
        parts.get("title_card_frames"),
        dig(doc, "on_screen_text", "card", "frames"),
        dig(first, "clip", "frames"),
    ]
    still = parts.get("interior_still_frames_each")
    chase = parts.get("side_by_side_frames")
    pairs = [s for s in segments if str(s.get("part", "")).startswith("interior_fixed t = ")]
    problems = []
    if len({*card}) != 1 or not all(type(c) is int and c > 0 for c in card):
        problems.append(f"its card length is {card} in three places, not one number")
    if not (type(still) is int and type(chase) is int):
        problems.append("it does not say its side-by-side and still lengths")
    elif card[0] + chase + 3 * still != source.frames or len(pairs) != 3:
        problems.append(
            f"card {card[0]} + side by side {chase} + 3 x {still} (pairs found: {len(pairs)}) is"
            f" not its {source.frames} frames"
        )
    elif [dig(s, "clip", "frames") for s in pairs] != [still] * 3:
        problems.append("its interior pairs are not all the same length")
    if problems:
        raise WalkthroughRefused(f"{source.provenance_path}: " + "; ".join(problems))
    return card[0], source.frames - card[0]


def check_pilot_pair(a_vs_d: Mapping[str, Any], lineage: Mapping[str, Any], stats: Mapping[str, Any]) -> dict[str, Any]:
    """Block, seed and run of the delivered pair (``pipe_a_vs_d``'s provenance) and the winner both
    clips' provenance name, against the database result. Returns the block and seed and a list of
    problems under ``problems``."""
    source = dig(a_vs_d, "sources", "manifest_entry", "source") or {}
    winner = dig(a_vs_d, "sources", "recordings", "d_winner") or {}
    lineage_winner = dig(lineage, "sources", "recordings", "d_winner") or {}
    problems = []
    for name, got, want in (
        ("pipe_a_vs_d block", source.get("block"), EXPECTED_BLOCK),
        ("pipe_a_vs_d seed", source.get("seed"), EXPECTED_SEED),
        ("pipe_a_vs_d D run", dig(source, "d", "run_id"), RUN_ID),
        ("pipe_a_vs_d D winner seed", winner.get("seed"), EXPECTED_SEED),
        ("pipe_a_vs_d D winner run", winner.get("run_id"), RUN_ID),
        ("pipe_a_vs_d D winner run status", winner.get("run_status"), RUN_STATUS),
        ("pipe_d_lineage D run", dig(lineage, "sources", "manifest_entry", "source", "run_id"), RUN_ID),
        ("pipe_d_lineage winner seed", lineage_winner.get("seed"), EXPECTED_SEED),
    ):  # fmt: skip
        if got != want or type(got) is not type(want):
            problems.append(f"{name} is {got!r}, expected {want!r}")
    values = stats_values(stats)
    for name, candidate in (("pipe_a_vs_d", winner), ("pipe_d_lineage", lineage_winner)):
        node = candidate.get("candidate") or {}
        for key, want in (
            ("id", values["winner_id"]),
            ("round", values["winner_round"]),
            ("kind", values["winner_kind"]),
        ):
            if node.get(key) != want:
                problems.append(
                    f"{name}'s D winner {key} is {node.get(key)!r}, the database's {want!r}"
                )
    return {"block": source.get("block"), "seed": source.get("seed"), "problems": problems}


# =============================================================================================
# what is burned on screen (U21) and the burn guard
# =============================================================================================


def filled_values(stats: Mapping[str, Any], pair: Mapping[str, Any]) -> dict[str, str]:
    """The ``{}`` values of U21 as they are written on screen."""
    v = stats_values(stats)
    return {
        "block": str(pair["block"]),
        "seed": str(pair["seed"]),
        "n": str(v["n"]),
        "initial": str(v["initial"]),
        "refine": str(v["refine"]),
        "max_round": str(v["max_round"]),
        "h_pass": str(v["h_pass"]),
        "winner_round": str(v["winner_round"]),
        "replay_seeds": seeds_text(v["replay_seeds"]),
    }


def card_paragraphs(values: Mapping[str, str]) -> dict[str, list[str]]:
    """The paragraphs of the three cards (``intro``, ``counts``, ``selected``)."""
    return {
        "intro": [
            f"Condition D on the pipe task (pilot block {values['block']}, seed {values['seed']}).",
            "Candidates are proposed and run in Unity; evolution adds refinement children; ranking"
            " compares those that pass gate H.",
            "The run is accepted only if gates H and V hold on every replay of the selected"
            " candidate.",
        ],
        "counts": [
            f"This run produced {values['n']} candidates ({values['initial']} initial,"
            f" {values['refine']} refinements) over rounds 0-{values['max_round']}. All"
            f" {values['h_pass']} passed gate H."
        ],
        "selected": [
            f"The selected candidate is a round-{values['winner_round']} refinement. Its replays at"
            f" seeds {values['replay_seeds']} passed H and V, so the run was accepted."
        ],
    }


def burn_guard(
    values: Mapping[str, str], stats: Mapping[str, Any], pair: Mapping[str, Any]
) -> list[str]:
    """U21: what stops the burn (empty: nothing). (a) the filled values are exactly the approved
    ones (12, 3, 9, 3, 12, winner round 1, seeds 11, 22 and 33, block 2, seed 33); (b) block 2 and
    seed 33 are those of ``pipe_a_vs_d``'s provenance (and its D run and winner are this run and
    the database's); (c) the database result is the run ACCEPTED with a refinement winner and
    every replay seed passing H and V (``check_stats``)."""
    problems = []
    if dict(values) != APPROVED_VALUES:
        diff = {
            k: values.get(k)
            for k in set(values) | set(APPROVED_VALUES)
            if values.get(k) != APPROVED_VALUES.get(k)
        }
        problems.append(f"(a) filled values differ from the approved ones: {diff}")
    problems += [f"(b) {p}" for p in pair["problems"]]
    problems += [f"(c) {p}" for p in check_stats(stats)]
    return problems


def plan_text(
    values: Mapping[str, str], stats: Mapping[str, Any], pair: Mapping[str, Any]
) -> dict[str, Any]:
    """Every paragraph to burn, after the burn guard (``WalkthroughRefused``) and checked against
    ``APPROVED_LINES`` (``cc.UnapprovedText``), with each card's lines and length (U16)."""
    problems = burn_guard(values, stats, pair)
    if problems:
        raise WalkthroughRefused("burn guard: " + "; ".join(problems))
    paragraphs = card_paragraphs(values)
    burned = [p for key in ("intro", "counts", "selected") for p in paragraphs[key]]
    cc.require_approved_lines(burned, APPROVED_LINES, DECISION)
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
    return {"cards": cards, "burned_lines": burned}


# =============================================================================================
# rendering
# =============================================================================================


def mean_abs_diff(a: Path, b: Path) -> float:
    """The mean absolute difference (0..255, over RGB) of two same-size images."""
    with Image.open(a) as first, Image.open(b) as second:
        diff = ImageChops.difference(first.convert("RGB"), second.convert("RGB"))
    return float(sum(ImageStat.Stat(diff).mean) / 3)


def check_alignment(
    final: Path, placed: Sequence[Mapping[str, Any]], scratch: Path
) -> list[dict[str, Any]]:
    """Look at the finished clip: for each source part, its first, middle and last frame must be
    its source frame (a small decode difference; one generation of crf 14), and the first frame
    must be nearer to its source frame than to the one before it (an off-by-one cut). Raises
    ``RuntimeError`` otherwise; returns what was measured."""
    measured = []
    for part in placed:
        count = part["count"]
        for offset in sorted({0, count // 2, count - 1}):
            out_png = extract_frame(
                final, part["final_start"] + offset, scratch / f"{part['id']}-out-{offset}.png"
            )
            src_png = extract_frame(
                part["source"], part["source_start"] + offset, scratch / f"{part['id']}-src-{offset}.png"
            )
            diff = mean_abs_diff(out_png, src_png)
            entry = {
                "part": part["id"],
                "output_frame": part["final_start"] + offset,
                "source_frame": part["source_start"] + offset,
                "mean_abs_diff": round(diff, 3),
            }
            if diff > CUT_TOLERANCE:
                raise RuntimeError(f"{entry}: the clip's frame is not its source frame")
            if offset == 0 and part["source_start"] > 0:
                before = mean_abs_diff(
                    out_png,
                    extract_frame(
                        part["source"], part["source_start"] - 1, scratch / f"{part['id']}-before.png"
                    ),
                )
                entry["mean_abs_diff_to_the_frame_before"] = round(before, 3)
                if not diff < before:
                    raise RuntimeError(f"{entry}: the cut starts a frame off")
            measured.append(entry)
    return measured


def source_provenance(source: SourceClip, *, used: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "clip_id": source.clip_id,
        "mp4": {**cc.file_record(source.path), "frames": source.frames, "pinned_sha256": SOURCE_SHA256[source.clip_id]},
        "provenance_json": cc.file_record(source.provenance_path),
        "provenance_tool": source.provenance.get("tool"),
        "provenance_on_screen_burned_lines": dig(source.provenance, "on_screen_text", "burned_lines"),
        "used": dict(used),
    }


def render(
    a_vs_d: SourceClip,
    lineage: SourceClip,
    stats: Mapping[str, Any],
    stats_info: Mapping[str, Any],
    pair: Mapping[str, Any],
    values: Mapping[str, str],
    *,
    out_root: Path,
    threads: int | None,
    tool: Mapping[str, Any],
    manifest_entry: Mapping[str, Any],
) -> dict[str, Any]:
    """Make the clip: three cards and two delivered clips (one re-encode for the joins and the
    cut), the alignment check, stills, contact sheet and provenance."""
    out_root = Path(out_root)
    preflight.check_output_path(out_root)
    text = plan_text(values, stats, pair)  # the burn guard, before any drawing
    start, count = lineage_range(lineage)
    work, sheet_dir = cc.work_dir(out_root, CLIP_ID), out_root / CLIP_ID
    final = out_root / f"{CLIP_ID}.mp4"
    cards = text["cards"]
    card_files = {
        key: title_card(card["lines"], work / f"card-{key}.mp4", card["seconds"], threads=threads)
        for key, card in cards.items()
    }
    card_clips = {key: cc.clip_facts(card_files[key], cards[key]["frames"]) for key in cards}
    parts = [
        ("card_intro", card_files["intro"], cards["intro"]["frames"], 0),
        ("card_counts", card_files["counts"], cards["counts"]["frames"], 0),
        (PIPE_A_VS_D, a_vs_d.path, a_vs_d.frames, 0),
        ("card_selected", card_files["selected"], cards["selected"]["frames"], 0),
        (PIPE_D_LINEAGE, lineage.path, count, start),
    ]
    items = [Cut(p, s, n) if s else p for _id, p, n, s in parts]
    concat(items, final, threads=threads)
    frame_counts = [n for _id, _p, n, _s in parts]
    starts = cc.part_offsets(frame_counts)
    total = sum(frame_counts)
    placed = [
        {"id": pid, "source": path, "source_start": s, "count": n, "final_start": starts[i]}
        for i, (pid, path, n, s) in enumerate(parts)
        if pid in (PIPE_A_VS_D, PIPE_D_LINEAGE)
    ]
    alignment = check_alignment(final, placed, work / "alignment")

    lineage_parts = lineage.provenance["window_rule"]["parts"]
    chase_frames, still_frames = lineage_parts["side_by_side_frames"], lineage_parts["interior_still_frames_each"]
    lineage_start = starts[4]
    picks: list[tuple[int, str]] = [
        (starts[0] + cards["intro"]["frames"] // 2, "card 1: condition D"),
        (starts[1] + cards["counts"]["frames"] // 2, "card 2: the run's candidates"),
        *[
            (starts[2] + n, f"pipe_a_vs_d, frame {n}")
            for n in cc.evenly_spaced_frames(a_vs_d.frames, 3, first=1)
        ],
        (starts[3] + cards["selected"]["frames"] // 2, "card 4: the selected candidate"),
        *[
            (lineage_start + n, f"pipe_d_lineage chase, frame {start + n} of the source")
            for n in cc.evenly_spaced_frames(chase_frames, 3, first=1)
        ],
        *[
            (lineage_start + chase_frames + i * still_frames + still_frames // 2, f"interior pair t = {t} s")
            for i, t in enumerate((0, 10, 20))
        ],
    ]  # fmt: skip
    stills = [extract_frame(final, i, sheet_dir / f"still-f{i:05d}.png") for i, _ in picks]
    sheet = contact_sheet(stills, [label for _, label in picks], sheet_dir / "contact-sheet.png")

    segments = [
        {"part": "card 1: condition D on the pipe task", "clip": card_clips["intro"]},
        {"part": "card 2: the run's candidates", "clip": card_clips["counts"]},
        {
            "part": "clip pipe_a_vs_d, whole",
            "source_frames": [0, a_vs_d.frames - 1],
            "source_sha256": a_vs_d.sha256,
        },
        {"part": "card 4: the selected candidate", "clip": card_clips["selected"]},
        {
            "part": "clip pipe_d_lineage without its reason card: chase side by side and the"
            " t = 0, 10, 20 s interior pairs",
            "source_frames": [start, start + count - 1],
            "source_sha256": lineage.sha256,
        },
    ]
    for segment, first, number in zip(segments, starts, frame_counts, strict=True):
        segment["clip_frames"] = [first, first + number - 1]
    total_seconds = total / 25
    document = cc.provenance_document(
        clip_id=CLIP_ID,
        tier=2,
        rq="all",
        tool=tool,
        output=cc.output_block(
            final,
            total,
            contact_sheet=str(sheet),
            stills=[str(p) for p in stills],
            target_duration_s={"plan": "60-90 s", "actual": total_seconds, "within": 60 <= total_seconds <= 90},
        ),
        on_screen_text={
            "decision": "U21 (user-approved): exactly these paragraphs on the three cards, nothing"
            " else; the clips carry their own text",
            "cards": cards,
            "card_length_rule": "U16: the longer of 4 s and one second per 20 characters of the"
            " card's text (its paragraphs joined by newlines)",
            "values": dict(values),
            "approved_values": dict(APPROVED_VALUES),
            "fields": {
                "block, seed": "pipe_a_vs_d.json sources.manifest_entry.source",
                "n, initial, refine, max_round, h_pass": "pilot database candidates of run"
                f" {RUN_ID} (stats file counts query)",
                "winner_round": "pilot database: the round of runs.winner_id's candidate",
                "replay_seeds": "pilot database: runs.replay_json.seeds",
            },
            "burned_lines": text["burned_lines"],
            "burn_guard": {
                "checks": [
                    "(a) the filled values equal APPROVED_VALUES (12, 3, 9, 3, 12, round 1,"
                    " seeds 11, 22 and 33, block 2, seed 33)",
                    "(b) block 2 and seed 33 (and the D run and winner) are those of pipe_a_vs_d's"
                    " provenance, and the winner is the one pipe_d_lineage's provenance names",
                    "(c) the database result: run ACCEPTED, winner a refinement of round 1,"
                    " replay seeds 11/22/33 with all_h_passed and all_v_passed true, read-only"
                    " transaction",
                    "the burned paragraphs equal APPROVED_LINES (clip_common.require_approved_lines)",
                ],
                "passed": True,
            },
            "source_footer": None,
        },
        window_rule={
            "window": None,
            "speed": 1.0,
            "frames": total,
            "text": "real time throughout: both delivered clips are used 1:1 with their frames,"
            " pipe_a_vs_d whole, pipe_d_lineage from the frame after its reason card to its last"
            " frame; no speed change, no window cut inside them",
        },
        sources={
            "pilot_stats": {
                **cc.file_record(Path(stats_info["path"])),
                "run_id": stats["run_id"],
                "queried_at": stats["queried_at"],
                "queries": stats["queries"],
                "results": stats["results"],
                "read_only_proof": stats["read_only_proof"],
                "values": stats_values(stats),
            },
            "pipe_a_vs_d": source_provenance(
                a_vs_d, used={"frames": [0, a_vs_d.frames - 1], "part": "whole clip"}
            ),
            "pipe_d_lineage": source_provenance(
                lineage,
                used={
                    "frames": [start, start + count - 1],
                    "skipped_frames": [0, start - 1],
                    "skipped": "the clip's own reason card (title_card_frames of its provenance)",
                    "chase_side_by_side_frames": [start, start + chase_frames - 1],
                    "interior_pairs_frames": [start + chase_frames, start + count - 1],
                    "interior_pairs": "t = 0, 10, 20 s, 75 frames each (U18)",
                },
            ),
            "pilot_pair": {"block": pair["block"], "seed": pair["seed"]},
            "cut": {
                "how": "compose.concat with Cut: ffmpeg trim by decoded frame number inside the"
                " join's single re-encode (libx264 crf 14, the contract's settings), so the cut is"
                " exact to the frame and costs no generation of its own; the join re-encodes every"
                " part, one more lossy generation of each delivered clip (ruling R18)",
                "alignment_checked": alignment,
                "tolerance_mean_abs_diff": CUT_TOLERANCE,
            },
            "decisions": dict(DECISIONS),
            "manifest_entry": dict(manifest_entry),
        },
        segments=segments,
    )
    document["decision"] = {"id": DECISION, "related": ["U16", "U18", "R18"]}
    document["clip_frames"] = {
        "starts": dict(zip([p[0] for p in parts], starts, strict=True)),
        "frames": dict(zip([p[0] for p in parts], frame_counts, strict=True)),
        "total": total,
    }
    provenance = cc.write_provenance(out_root / f"{CLIP_ID}.json", document)
    return {"clip": final, "provenance": provenance, "contact_sheet": sheet, "document": document}


# =============================================================================================
# command line
# =============================================================================================


def manifest_entry(path: Path) -> dict[str, Any]:
    clips = {clip.id: clip for clip in manifest.load_clips(path)}
    if CLIP_ID not in clips:
        raise ValueError(f"{path} has no entry for {CLIP_ID}")
    clip = clips[CLIP_ID]
    return json.loads(json.dumps({"source": clip.source, "layout": clip.layout}, default=dict))


@dataclass(frozen=True)
class Inputs:
    a_vs_d: SourceClip
    lineage: SourceClip
    stats: Mapping[str, Any]
    stats_info: Mapping[str, Any]
    pair: Mapping[str, Any]
    values: Mapping[str, str]


def load_all(args: argparse.Namespace) -> Inputs:
    """Everything the clip is made from, checked: both delivered clips, the stored database result
    and the pilot pair."""
    clips_root = Path(args.clips_root) if args.clips_root else Path(preflight.VIDEO_ROOT) / "clips"
    a_vs_d, lineage = load_source(PIPE_A_VS_D, clips_root), load_source(PIPE_D_LINEAGE, clips_root)
    path = stats_path(args.raw_root)
    try:
        stats = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WalkthroughRefused(
            f"cannot read the stored query result {path}: {exc} (run with --query first)"
        ) from exc
    if not isinstance(stats, dict):
        raise WalkthroughRefused(f"{path} is not a JSON object")
    try:
        pair = check_pilot_pair(a_vs_d.provenance, lineage.provenance, stats)
    except ValueError as exc:
        raise WalkthroughRefused(f"{path}: {exc}") from exc
    try:
        values = filled_values(stats, pair)
    except (ValueError, TypeError) as exc:
        raise WalkthroughRefused(f"{path}: {exc}") from exc
    return Inputs(a_vs_d, lineage, stats, cc.file_record(path), pair, values)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video.make_system_walkthrough", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument(
        "--raw-root", default=None, help="where the stored query result is (VIDEO_ROOT/raw/system_walkthrough)"
    )
    parser.add_argument("--clips-root", default=None, help="the delivered clips (VIDEO_ROOT/clips)")
    parser.add_argument("--out-root", default=None, help="default VIDEO_ROOT/clips")
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="check everything, print the burned lines, write nothing",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, root: Path | None = None) -> int:
    """``root`` is this tool's clone (for the provenance's tool block)."""
    args = parse_args(argv)
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    inputs = load_all(args)
    text = plan_text(inputs.values, inputs.stats, inputs.pair)
    start, count = lineage_range(inputs.lineage)
    if args.plan_only:
        print(
            json.dumps(
                {
                    "burned_lines": text["burned_lines"],
                    "values": dict(inputs.values),
                    "cards": {
                        k: {"characters": c["characters"], "seconds": c["seconds"], "frames": c["frames"], "lines": c["lines"]}
                        for k, c in text["cards"].items()
                    },
                    "pipe_a_vs_d_frames": inputs.a_vs_d.frames,
                    "pipe_d_lineage_cut": {"start": start, "count": count},
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    out_root = Path(args.out_root) if args.out_root else Path(preflight.VIDEO_ROOT) / "clips"
    result = render(
        inputs.a_vs_d,
        inputs.lineage,
        inputs.stats,
        inputs.stats_info,
        inputs.pair,
        inputs.values,
        out_root=out_root,
        threads=args.threads,
        tool=cc.tool_info(root, sys.argv, "video/make_system_walkthrough.py"),
        manifest_entry=manifest_entry(DEFAULT_MANIFEST),
    )
    output = result["document"]["output"]
    print(f"clip: {result['clip']}")
    print(f"  {output['frames']} frames, {output['duration_s']} s, {output['bytes']} bytes")
    print(f"provenance: {result['provenance']}")
    print(f"contact sheet: {result['contact_sheet']}")
    print(f"decision: {DECISION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
