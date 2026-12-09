"""The two pipe clips (task V6, tier 1, RQ1): ``pipe_a_vs_d`` and ``pipe_d_lineage``.

Both are made of real Unity recordings of the pilot's held-out pipe scene (heldout-01, block 2) at
seed 33, chase camera, 25 fps, 750 frames (the whole 30 s episode, real time), every frame drawn
by Unity through ``video.replay_pipe``. Nothing is rendered here.

* ``pipe_a_vs_d``: the A condition's final candidate (left) next to the D condition's winner
  (right). A's run FAILED, so its "final" is the candidate the run ended on.
* ``pipe_d_lineage``: D's root candidate (left) next to its accepted descendant, the D winner
  (right), preceded by a title card with the descendant's mutation reason.

The three recordings (``replay.json`` + ``frames/chase`` + ``frames.sha256`` each) are read from
``VIDEO_ROOT/raw``: A final and D root were recorded for this task; the D winner is V3's smoke
recording, reused for both clips (controller ruling R20). Each recording is refused unless its
``replay.json`` says exit 0, ``h_matches`` true, no mismatch, no problem, and its frames on disk
are the 750 frames its ``frames.sha256`` lists. Warnings in a replay.json do not stop the build;
they are carried into the provenance and printed.

On-screen text (R21: only literal record values with fixed field labels; the full list goes into
the provenance and the report):

* ``pipe_a_vs_d``: above each tile its condition (``record.run.condition``); under each tile
  ``condition: <run condition>``, ``H: pass|fail`` (the STORED hard gate of that candidate at seed
  33, ``stored_gate.passed`` of its replay.json: the record, not the replay) and ``V: <status>``
  (the ``status`` of that candidate's ``visual_gate_reports`` row at seed 33, as the replay's
  ``record.visual_gates`` quotes it: V is never re-checked).
* ``pipe_d_lineage``: above the tiles ``root`` and ``descendant``; before them a title card
  with the heading ``mutation reason`` and the descendant's ``mutation_json["reason"]`` word for
  word (wrapped at spaces, nothing shortened), because it is too long for a caption; it stays up
  the longer of 4 s and one second per 20 characters (U16: 325 characters, 16.25 s). After the
  chase side-by-side come the ``interior_fixed`` evidence stills at t = 0 s, t = 10 s and
  t = 20 s (U18 added t = 0 s in front), 3 s each, root on the left and descendant on the right,
  each from its own recording's evidence and shown as it is (U15: no brightness, contrast or
  tone change, only scaled into the 640x360 tiles), with the caption line
  ``<camera_id>, t = <sim_time_s> s`` from that evidence's ``frames.json`` under each tile.

The clips: ``<out-root>/<id>.mp4`` (1280x720, 25 fps, H.264, no audio), ``<out-root>/<id>.json``
(the provenance, ``isarc27-video-clip/v1``) and ``<out-root>/<id>/`` (stills, ``contact-sheet.png``
and the intermediate clips in ``work/``); ``--out-root`` defaults to ``VIDEO_ROOT/clips``, so a
rebuild elsewhere never touches the intermediates a delivered clip's provenance points at. What the
clip scripts share is in ``video.clip_common``, ``video.compose`` and ``video.overlay``.

Run (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_pipe_clips --threads 4

``--plan-only`` checks the recordings and prints the burned lines, writing nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video import clip_common as cc
from video import frames, manifest, preflight
from video.clip_common import dig
from video.compose import (
    CARD_PX,
    burn_overlay,
    concat,
    contact_sheet,
    seconds_to_frames,
    side_by_side,
    still_clip,
    title_card,
)
from video.encode import OUT_FPS, extract_frame
from video.overlay import overlay_lines, wrap_text

CLIP_A_VS_D = "pipe_a_vs_d"
CLIP_LINEAGE = "pipe_d_lineage"
CLIPS = (CLIP_A_VS_D, CLIP_LINEAGE)

SEED = 33
EPISODE_FRAMES = 750  # 30 s at 25 fps: the whole episode, frames 0..749
FRAME_SIZE = (1280, 720)
CAMERA = "chase"
REPLAY_SCHEMA = "isarc27-video-replay-pipe/v1"
FRAMES_PREFIX = f"frames/{CAMERA}"  # the paths in a recording's frames.sha256

# role -> (directory below VIDEO_ROOT/raw, run key in clips.yaml, replay_pipe --which)
ROLES: dict[str, tuple[str, str, str]] = {
    "a_final": ("pipe_a_vs_d/a-final-s33", "a", "final"),
    # V3's smoke recording of the D winner, reused for both clips (ruling R20)
    "d_winner": ("pipe_a_vs_d/smoke-20261103", "d", "winner"),
    "d_root": ("pipe_d_lineage/d-root-s33", "d", "root"),
}
REUSED_ROLE = "d_winner"  # the recording R20 reuses
R20_NOTE = (
    "ruling R20 (controller, 2026-11-03): V3's smoke recording of the D winner at seed 33 is a real"
    " replay_pipe recording (exit 0, h_matches true, telemetry identical to the counted run) made"
    " with the same worktree and runtime lock as the two recordings made for V6, so it is reused"
    " for both clips and not re-recorded; its replay.json names the tool commit it ran at."
    " The premises (same template, runtime lock and worktree commit as the other recording of the"
    " clip, telemetry identical to the counted run) are checked when the clips are built:"
    " sources.runtime_premises"
)

CARD_HEADING = "mutation reason"
CARD_TEXT_WIDTH = 1080  # px; the wrapped reason, narrower than the 1252 px the card allows
MUTATION_KEY = "reason"  # the key of the candidate's mutation_json that holds the reason
LINEAGE_LABELS = ("root", "descendant")  # fixed field labels, not record values
INTERIOR_CAMERA = "interior_fixed"  # U15: the stills after the chase side-by-side
# seconds into the episode, as the evidence's frames.json says (U18: t = 0 s comes first)
INTERIOR_TIMES = (0, 10, 20)
INTERIOR_SECONDS = 3.0  # each still is shown this long
STILL_COUNT = 8  # the contact sheet shows this many evenly spaced frames of the episode

DEFAULT_MANIFEST = Path(__file__).with_name("clips.yaml")
PIPE_WORKTREE = cc.WORKTREES_ROOT / "pipe"


class ReplayRefused(ValueError):
    """A recording that must not be used for a clip, with what is wrong with it."""


# =============================================================================================
# the recordings
# =============================================================================================


@dataclass(frozen=True)
class Recording:
    role: str
    directory: Path
    replay: Mapping[str, Any]
    frames_dir: Path
    # (name, sha256) of every frame of the episode, verified against the recording's frames.sha256
    frame_entries: list[tuple[str, str]]
    frames_meta: Mapping[str, Any]


def check_replay(
    replay: Mapping[str, Any], *, run_id: str, which: str, seed: int = SEED
) -> list[str]:
    """What is wrong with a recording's ``replay.json`` for use in a clip (empty: nothing).

    It must be the replay_pipe document of this run and ``--which`` at this seed that exited 0 with
    H matching, without an infra error or a post-run problem, whose frames, tests, episode and
    stored-versus-replayed checks all agree. Warnings are not problems (see ``warnings_of``).
    """
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    need(
        replay.get("schema") == REPLAY_SCHEMA,
        f"schema {replay.get('schema')!r}, not {REPLAY_SCHEMA}",
    )
    need(replay.get("exit_code") == 0, f"exit_code {replay.get('exit_code')!r}, not 0")
    need(replay.get("h_matches") is True, f"h_matches {replay.get('h_matches')!r}, not true")
    need(replay.get("mismatch_kind") is None, f"mismatch_kind {replay.get('mismatch_kind')!r}")
    need(replay.get("infra_error") is None, f"infra_error {replay.get('infra_error')!r}")
    need(
        not replay.get("post_run_problems"),
        f"post_run_problems {replay.get('post_run_problems')!r}",
    )
    need(replay.get("seed") == seed, f"seed {replay.get('seed')!r}, not {seed}")
    need(
        dig(replay, "record", "run", "id") == run_id,
        f"run {dig(replay, 'record', 'run', 'id')!r}",
    )
    need(dig(replay, "record", "which") == which, f"--which {dig(replay, 'record', 'which')!r}")
    candidate = dig(replay, "record", "candidate", "id")
    need(bool(candidate), "no candidate id")
    need(
        candidate == dig(replay, "job", "candidate_id"), "the job's candidate is not the record's"
    )
    lineage = dig(replay, "record", "lineage")
    need(
        isinstance(lineage, list) and lineage[-1:] == [candidate],
        "the lineage does not end at the candidate",
    )
    need(
        dig(replay, "record", "query", "transaction_read_only") == "on",
        "the database read was not read-only",
    )
    need(dig(replay, "frames", "ok") is True, f"frames: {dig(replay, 'frames', 'problems')!r}")
    capture = replay.get("frames_capture") or {}
    need(
        capture.get("expected_frames") == EPISODE_FRAMES,
        f"expected_frames {capture.get('expected_frames')!r}",
    )
    need(capture.get("fps") == OUT_FPS, f"capture fps {capture.get('fps')!r}")
    need(capture.get("camera") == CAMERA, f"capture camera {capture.get('camera')!r}")
    need(capture.get("size") == list(FRAME_SIZE), f"capture size {capture.get('size')!r}")
    need(capture.get("upscale_to") is None, f"upscale_to {capture.get('upscale_to')!r}")
    need(
        dig(capture, "staging", "verified") is True,
        "the frames were not sha256-verified on the move",
    )
    stored, replayed = replay.get("stored_gate") or {}, replay.get("replay_gate") or {}
    need(isinstance(stored.get("passed"), bool), f"stored passed {stored.get('passed')!r}")
    need(replayed.get("passed") == stored.get("passed"), "the replay's H differs from the stored H")
    need(
        bool(stored.get("checks")) and stored.get("checks") == replayed.get("checks"),
        "per-check H differs",
    )
    need(
        replayed.get("valid") is True and replayed.get("verified") is True,
        "the replay's gate is not valid",
    )
    need(
        dig(replay, "playmode_tests", "same_as_counted") is True,
        "the PlayMode tests differ from the counted",
    )
    need(replay.get("episode_matches_stored") is True, "the episode inputs differ from the stored")
    need(
        dig(replay, "executor", "error_code") is None,
        f"executor error {dig(replay, 'executor', 'error_code')!r}",
    )
    need(dig(replay, "executor", "capture_valid") is True, "the executor's capture was not valid")
    stages = dig(replay, "executor", "stages") or []
    need(bool(stages) and all(s.get("exit_code") == 0 for s in stages), f"stages {stages!r}")
    return problems


def warnings_of(replay: Mapping[str, Any]) -> list[str]:
    """The replay's own warnings, as listed, plus one derived from ``telemetry`` when the replay.json
    does not already warn about it: a recording from before the ``warnings`` field existed (V3's
    smoke run) still gets its telemetry comparison checked, so a difference from the counted run
    cannot pass unseen."""
    warnings = [str(w) for w in replay.get("warnings") or []]
    identical = dig(replay, "telemetry", "identical_without_frame_ms")
    if identical is not True and not any("telemetry" in w.lower() for w in warnings):
        warnings.append(
            "telemetry without frame_ms is not recorded as identical to the counted run"
            f" (telemetry.identical_without_frame_ms is {identical!r})"
        )
    return warnings


def check_recordings_together(recordings: Sequence[Recording]) -> dict[str, Any]:
    """R20's premises, as checks: the recordings of one clip (one of them is V3's reused smoke
    recording) were made with the same template, runtime lock and pilot worktree commit, against
    the same counted manifest, and the reused recording's telemetry is the counted run's.

    Raises ``ReplayRefused`` naming every premise that fails; returns what was compared (the
    provenance's ``sources.runtime_premises``). A telemetry difference of any other recording is
    a warning (``warnings_of``), not a refusal.
    """
    problems: list[str] = []
    shared: dict[str, Any] = {}
    for key, label, path in (
        ("template_sha256", "the replay's template sha256", ("template", "sha256")),
        (
            "runtime_lock_sha256",
            "the replay's runtime lock sha256",
            ("template", "runtime_lock_sha256"),
        ),
        (
            "counted_template_sha256",
            "the counted manifest's template sha256",
            ("template", "stored_manifest_template_sha256"),
        ),
        (
            "counted_runtime_lock_sha256",
            "the counted manifest's runtime lock sha256",
            ("template", "stored_manifest_runtime_lock_sha256"),
        ),
        ("worktree_commit", "the pilot worktree commit", ("worktree", "commit")),
    ):
        values = {rec.role: dig(rec.replay, *path) for rec in recordings}
        if any(not value for value in values.values()) or len(set(values.values())) != 1:
            problems.append(f"{label} is not the same, or is missing, in the recordings: {values}")
        else:
            shared[key] = next(iter(values.values()))
    telemetry = {
        rec.role: dig(rec.replay, "telemetry", "identical_without_frame_ms") for rec in recordings
    }
    for rec in recordings:
        if rec.role == REUSED_ROLE and telemetry[rec.role] is not True:
            problems.append(
                f"R20's premise fails: the reused {rec.role} recording's telemetry (without"
                f" frame_ms) is not recorded as identical to the counted run:"
                f" {telemetry[rec.role]!r}"
            )
    if problems:
        raise ReplayRefused("; ".join(problems))
    return {
        "checked": True,
        "roles": [rec.role for rec in recordings],
        **shared,
        "telemetry_identical_without_frame_ms": telemetry,
        "text": "every recording of the clip: same replay template and runtime lock, same counted"
        " manifest template and runtime lock, same pilot worktree commit; the reused recording's"
        " telemetry equal to the counted run's",
    }


def load_recording(
    role: str, directory: Path, *, run_id: str, which: str, seed: int = SEED
) -> Recording:
    """Read and verify one recording: its replay.json (``check_replay``) and its frames, which must
    be exactly the ``EPISODE_FRAMES`` frames that ``frames.sha256`` lists, every sha256 equal."""
    directory = Path(directory)
    replay_path = directory / "replay.json"
    try:
        replay = json.loads(replay_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReplayRefused(f"{role}: cannot read {replay_path}: {exc}") from exc
    if not isinstance(replay, dict):
        raise ReplayRefused(f"{role}: {replay_path} is not a JSON object")
    problems = check_replay(replay, run_id=run_id, which=which, seed=seed)
    if problems:
        raise ReplayRefused(f"{role}: {replay_path}: " + "; ".join(problems))

    frames_dir = directory / FRAMES_PREFIX
    sums_path = directory / "frames.sha256"
    try:
        listed = frames.parse_sha256sum(sums_path.read_text(encoding="utf-8"))
        verified = cc.verify_episode_frames(
            frames_dir, listed, FRAMES_PREFIX, count=EPISODE_FRAMES, camera=CAMERA
        )
        if verified.size != FRAME_SIZE:
            raise ValueError(f"frames are {verified.size}, not {FRAME_SIZE}")
        cc.check_listed_exactly(listed, verified.keys)
        entries, meta = verified.entries, verified.meta
    except (OSError, ValueError) as exc:
        raise ReplayRefused(f"{role}: the frames of {directory} do not check out: {exc}") from exc
    return Recording(role, directory, replay, frames_dir, entries, meta)


# =============================================================================================
# what the record says (and so what goes on screen)
# =============================================================================================


def condition_of(replay: Mapping[str, Any]) -> str:
    value = dig(replay, "record", "run", "condition")
    if not isinstance(value, str) or not value.strip():
        raise ReplayRefused(f"the record has no run condition: {value!r}")
    return value


def stored_h_word(replay: Mapping[str, Any]) -> str:
    """``pass`` or ``fail``: the STORED hard gate of the candidate at the replay's seed
    (``stored_gate.passed``), checked against the database's own word for it where the stored gate
    has one (``reference_hard_gate_status``)."""
    gate = replay["stored_gate"]
    word = "pass" if gate["passed"] is True else "fail"
    reference = gate.get("reference_hard_gate_status")
    if reference is not None and reference != word:
        raise ReplayRefused(
            f"stored H {word!r} contradicts reference_hard_gate_status {reference!r}"
        )
    return word


def visual_row(replay: Mapping[str, Any]) -> Mapping[str, Any]:
    """The candidate's ``visual_gate_reports`` row at the replay's seed, as the record quotes it.

    Exactly one row must exist for the seed; for a final-replay H its job is the row's job (the
    pilot judges V on the evidence of the same job as H)."""
    rows = [
        r for r in dig(replay, "record", "visual_gates") or [] if r.get("seed") == replay["seed"]
    ]
    if len(rows) != 1:
        raise ReplayRefused(f"{len(rows)} visual_gate_reports rows at seed {replay['seed']}, not 1")
    row = rows[0]
    status = row.get("status")
    if not isinstance(status, str) or not status.strip():
        raise ReplayRefused(f"the V row has no status: {row!r}")
    gate = replay["stored_gate"]
    if gate.get("source") == "final_replay" and row.get("job_id") != gate.get("job_id"):
        raise ReplayRefused("the V row and the stored H come from different jobs")
    return row


def mutation_reason(replay: Mapping[str, Any]) -> str:
    """``mutation_json["reason"]`` of the recorded candidate, as stored."""
    mutation = dig(replay, "record", "candidate", "mutation_json")
    reason = mutation.get(MUTATION_KEY) if isinstance(mutation, Mapping) else None
    if not isinstance(reason, str) or not reason.strip():
        raise ReplayRefused(
            f"the candidate's mutation_json has no {MUTATION_KEY!r} text: {mutation!r}"
        )
    return reason


def side_lines(replay: Mapping[str, Any]) -> list[str]:
    """The three lines under one tile of ``pipe_a_vs_d``, built from the record's fields."""
    fields = {
        "condition": condition_of(replay),
        "H": stored_h_word(replay),
        "V": visual_row(replay)["status"],
    }
    return overlay_lines(fields, ["condition", "H", "V"])


def a_vs_d_text(a: Recording, d: Recording) -> dict[str, Any]:
    """Everything burned into ``pipe_a_vs_d``: the two tile labels and the two caption columns."""
    labels = [condition_of(a.replay), condition_of(d.replay)]
    columns = [side_lines(a.replay), side_lines(d.replay)]
    return {
        "labels": labels,
        "columns": columns,
        "burned_lines": [*labels, *columns[0], *columns[1]],
    }


def check_lineage(root: Recording, descendant: Recording) -> None:
    """The root is the descendant's root and the descendant is the accepted one (D's winner)."""
    problems = []
    lineage = dig(descendant.replay, "record", "lineage")
    root_id = dig(root.replay, "record", "candidate", "id")
    winner = dig(descendant.replay, "record", "candidate")
    if lineage != [root_id, winner["id"]]:
        problems.append(
            f"lineage {lineage!r} is not [root, descendant] = [{root_id}, {winner['id']}]"
        )
    if winner.get("parent_id") != root_id or winner.get("root_id") != root_id:
        problems.append("the descendant's parent and root are not the root candidate")
    if dig(root.replay, "record", "candidate", "parent_id") is not None:
        problems.append("the root candidate has a parent")
    if dig(root.replay, "record", "run", "id") != dig(descendant.replay, "record", "run", "id"):
        problems.append("root and descendant are from different runs")
    if dig(descendant.replay, "record", "run", "winner_id") != winner["id"]:
        problems.append("the descendant is not the run's winner")
    if dig(descendant.replay, "record", "run", "status") != "ACCEPTED":
        problems.append("the descendant's run is not ACCEPTED")
    if problems:
        raise ReplayRefused("; ".join(problems))


def card_lines(reason: str) -> list[str]:
    """The title card: the heading, a blank line, the reason wrapped at spaces (every word kept)."""
    lines = wrap_text(reason, CARD_TEXT_WIDTH, CARD_PX)
    if " ".join(lines) != reason:
        raise ReplayRefused("the wrapped reason is not the reason word for word")
    return [CARD_HEADING, "", *lines]


@dataclass(frozen=True)
class InteriorStill:
    """One ``interior_fixed`` evidence still of a recording (U15) and what says what it is."""

    role: str
    t_s: int  # the time asked for: 10 or 20 s into the episode
    camera: str  # the evidence's camera_id
    sim_time_s: float  # the evidence's sim_time_s
    path: Path
    caption: str  # "<camera_id>, t = <sim_time_s> s", from the evidence's frames.json
    file: Mapping[str, Any]  # path, sha256, bytes of the still
    frames_json: Mapping[str, Any]  # path, sha256, bytes of the frames.json that names it


def _seconds_text(seconds: float) -> str:
    """``10.0`` as ``10``; any other time as it is (a caption never rounds a time)."""
    return str(int(seconds)) if float(seconds).is_integer() else str(seconds)


def interior_stills(rec: Recording) -> list[InteriorStill]:
    """The ``interior_fixed`` stills at t = 0 s, 10 s and 20 s of this recording's own replay
    evidence (``evidence/frames``), each named by exactly one entry of that directory's
    ``frames.json`` (camera and time) whose file exists and has the size the entry says."""
    folder = rec.directory / "evidence" / "frames"
    index = folder / "frames.json"
    try:
        document = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReplayRefused(f"{rec.role}: cannot read {index}: {exc}") from exc
    entries = document.get("frames") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        raise ReplayRefused(f"{rec.role}: {index} has no list of frames")
    stills = []
    for t in INTERIOR_TIMES:
        found = [
            e
            for e in entries
            if isinstance(e, Mapping)
            and e.get("camera_id") == INTERIOR_CAMERA
            and e.get("sim_time_s") == t
        ]
        if len(found) != 1:
            raise ReplayRefused(
                f"{rec.role}: {len(found)} entries for {INTERIOR_CAMERA} at t = {t} s in {index}"
            )
        entry = found[0]
        name = entry.get("rgb")
        if not isinstance(name, str) or Path(name).name != name or not name:
            raise ReplayRefused(f"{rec.role}: {index}: bad file name {name!r} for t = {t} s")
        path = folder / name
        try:
            size = frames.png_size(path)
        except (OSError, ValueError) as exc:
            raise ReplayRefused(f"{rec.role}: cannot read the still {path}: {exc}") from exc
        if size != (entry.get("width"), entry.get("height")):
            raise ReplayRefused(
                f"{rec.role}: {path} is {size[0]}x{size[1]} but {index} says size"
                f" {entry.get('width')}x{entry.get('height')}"
            )
        camera, sim_time = entry["camera_id"], entry["sim_time_s"]
        stills.append(
            InteriorStill(
                role=rec.role,
                t_s=t,
                camera=camera,
                sim_time_s=sim_time,
                path=path,
                caption=f"{camera}, t = {_seconds_text(sim_time)} s",
                file=cc.file_record(path),
                frames_json=cc.file_record(index),
            )
        )
    return stills


def lineage_text(root: Recording, descendant: Recording) -> dict[str, Any]:
    """Everything burned into ``pipe_d_lineage``: the tile labels, the card's lines and how long
    the card stays up (U16), and the caption line under each tile of each interior still."""
    check_lineage(root, descendant)
    reason = mutation_reason(descendant.replay)
    lines = card_lines(reason)
    left, right = interior_stills(root), interior_stills(descendant)
    captions = [
        {"t_s": a.t_s, "left": a.caption, "right": b.caption}
        for a, b in zip(left, right, strict=True)
    ]
    return {
        "labels": list(LINEAGE_LABELS),
        "reason": reason,
        "card_lines": lines,
        "card_seconds": cc.verbatim_card_seconds(reason),
        "card_frames": cc.verbatim_card_frames(reason),
        "still_captions": captions,
        "burned_lines": [
            *LINEAGE_LABELS,
            *[line for line in lines if line],
            *[caption[side] for caption in captions for side in ("left", "right")],
        ],
    }


# =============================================================================================
# provenance
# =============================================================================================


def recording_provenance(rec: Recording, *, reuse_note: str | None = None) -> dict[str, Any]:
    """What a clip says about one recording: which candidate of which run, the verdict comparison
    (stored H, replayed H, h_matches, mismatch kind, warnings), the V row(s) quoted, the template
    and runtime-lock hashes of the replay against the counted run's, the frames' hashes."""
    r = rec.replay
    stored, replayed = r["stored_gate"], r["replay_gate"]
    candidate = r["record"]["candidate"]
    run = r["record"]["run"]
    telemetry = r.get("telemetry") or {}
    template = r.get("template") or {}
    capture = r["frames_capture"]
    sums = rec.directory / "frames.sha256"
    document: dict[str, Any] = {
        "role": rec.role,
        "directory": str(rec.directory),
        "replay_json": cc.file_record(rec.directory / "replay.json"),
        "run_id": run["id"],
        "which": r["record"]["which"],
        "condition": run["condition"],
        "run_status": run["status"],
        "run_terminal_reason": run.get("terminal_reason"),
        "candidate": {
            "id": candidate["id"],
            "kind": candidate["kind"],
            "round": candidate["round"],
            "parent_id": candidate["parent_id"],
            "root_id": candidate["root_id"],
            "spec_sha256": r["spec_sha256"],
            "lineage": r["record"]["lineage"],
            "mutation_json": candidate.get("mutation_json"),
        },
        "seed": r["seed"],
        "verdict_comparison": {
            "exit_code": r["exit_code"],
            "h_matches": r["h_matches"],
            "mismatch_kind": r.get("mismatch_kind"),
            "warnings": warnings_of(r),
            # replay_pipe added these two fields after V3's smoke run (tool eb132ed): when one is
            # absent the empty value above was not recorded, it is only the absence of a record
            "not_recorded_in_replay_json": [k for k in ("warnings", "mismatch_kind") if k not in r],
            "stored_h": {
                key: stored.get(key)
                for key in (
                    "passed",
                    "source",
                    "basis",
                    "job_id",
                    "job_status",
                    "manifest_sha256",
                    "reference_hard_gate_status",
                )
            },
            "replay_h": {
                key: replayed.get(key) for key in ("passed", "valid", "verified", "manifest_sha256")
            },
            "checks_compared": len(stored["checks"]),
            "checks_equal": stored["checks"] == replayed["checks"],
            "observed": replayed.get("observed"),
            "playmode_tests": {
                "same_as_counted": r["playmode_tests"]["same_as_counted"],
                "results": r["playmode_tests"]["results"],
            },
            "telemetry": {
                "identical_without_frame_ms": telemetry.get("identical_without_frame_ms"),
                "sha256_without_frame_ms": dig(telemetry, "replayed", "sha256_without_frame_ms"),
                "stored_sha256_without_frame_ms": dig(
                    telemetry, "stored", "sha256_without_frame_ms"
                ),
                "frame_ms_mean": {
                    "stored": dig(telemetry, "stored", "frame_ms_mean"),
                    "replayed": dig(telemetry, "replayed", "frame_ms_mean"),
                },
            },
            "visual_gate": r.get("visual_gate"),
        },
        "v_rows_quoted": r["record"]["visual_gates"],
        "template": {
            "replay_template_sha256": template.get("sha256"),
            "replay_runtime_lock_sha256": template.get("runtime_lock_sha256"),
            "counted_template_sha256": template.get("stored_manifest_template_sha256"),
            "counted_runtime_lock_sha256": template.get("stored_manifest_runtime_lock_sha256"),
            "changes_since_pilot_v1": template.get("changes_since_pilot_v1"),
        },
        "replay_tool": r["tool"],
        "replay_worktree": r["worktree"],
        "executor": {
            key: r["executor"].get(key)
            for key in (
                "queued_at",
                "acquired_at",
                "ended_at",
                "lock_lane",
                "lock_purpose",
                "lock_waited_s",
                "seconds",
                "stages",
            )
        },
        "calendar_row": dig(r, "calendar", "video_row"),
        "frames": {
            **cc.frames_block(rec.frame_entries, sums_name=str(sums)),
            "dir": str(rec.frames_dir),
            "size": list(FRAME_SIZE),
            "fps": OUT_FPS,
            "frames_json": dict(rec.frames_meta),
            "sha256_list_file": cc.file_record(sums),
            "replay_manifest_sha256": dig(capture, "staging", "manifest_sha256"),
        },
    }
    if reuse_note:
        document["reuse_note"] = reuse_note
    return document


def pilot_worktree_info(root: Path, recordings: Sequence[Recording]) -> dict[str, Any]:
    """The old repository's worktree the replays ran in: remote, branch, commit now, and whether it
    is the commit each replay.json recorded. ``cc.git_identity`` fails closed (no commit, branch or
    remote url, or a failing ``git status``)."""
    identity = cc.git_identity(Path(root))
    commits = {rec.role: rec.replay["worktree"]["commit"] for rec in recordings}
    return {
        "repo": identity["remote_url"],
        "path": identity["repo"],
        "branch": identity["branch"],
        "commit": identity["commit"],
        "describe": identity["describe"],
        "dirty": identity["dirty"],
        "replay_commits": commits,
        "same_commit_as_every_replay": set(commits.values()) == {identity["commit"]},
    }


# =============================================================================================
# rendering
# =============================================================================================


def _stills(
    clip: Path, picks: Sequence[tuple[int, str]], directory: Path
) -> tuple[list[Path], list[str]]:
    """Stills cut from the finished clip at ``(frame, label)`` picks, as full-size PNGs."""
    paths = [
        extract_frame(clip, index, directory / f"still-f{index:04d}.png") for index, _label in picks
    ]
    return paths, [label for _index, label in picks]


def still_frames(count: int, stills: int = STILL_COUNT) -> list[int]:
    """``stills`` evenly spaced frame numbers of an episode of ``count`` frames, the first and last
    included (750 frames: 0, 107, 214, ... 749)."""
    return cc.evenly_spaced_frames(count, stills)


def _grid_picks(offset: int) -> list[tuple[int, str]]:
    """Stills of the side-by-side part of the clip, which starts ``offset`` frames in."""
    return [
        (offset + n, f"frame {offset + n} (episode frame {n}, t = {n / OUT_FPS:.2f} s)")
        for n in still_frames(EPISODE_FRAMES)
    ]


def _encode_side(rec: Recording, work: Path, threads: int | None) -> Path:
    """One recording's whole episode as a contract clip (1280x720, 750 frames, real time). Frame 0
    is shown as recorded: these are the pinned U29 pictures (V11d leaves them unchanged)."""
    return cc.encode_episode(
        rec.frames_dir,
        work / f"{rec.role.replace('_', '-')}.mp4",
        EPISODE_FRAMES,
        threads=threads,
    )


def _window_rule(clip_id: str) -> dict[str, Any]:
    return {
        "window": None,
        "frames": EPISODE_FRAMES,
        "speed": 1.0,
        "text": f"{clip_id} shows the whole 30 s episode of both recordings: frames 0 to"
        f" {EPISODE_FRAMES - 1} (frame n is at episode t = n / 25 s), 1:1 with output frames, real"
        " time; no window was cut",
    }


def _common_sources(recordings: Sequence[Recording], notes: Mapping[str, str]) -> dict[str, Any]:
    return {
        "recordings": {
            rec.role: recording_provenance(rec, reuse_note=notes.get(rec.role))
            for rec in recordings
        },
        "runtime_premises": check_recordings_together(recordings),
        "pilot_worktree": pilot_worktree_info(PIPE_WORKTREE, recordings),
        "manifest": str(DEFAULT_MANIFEST),
    }


def render_a_vs_d(
    a: Recording,
    d: Recording,
    *,
    out_root: Path,
    threads: int | None = None,
    tool: Mapping[str, Any],
    manifest_entry: Mapping[str, Any],
) -> dict[str, Any]:
    """``pipe_a_vs_d``: A final left, D winner right, labels above, caption columns below."""
    check_recordings_together([a, d])
    text = a_vs_d_text(a, d)
    work = cc.work_dir(out_root, CLIP_A_VS_D)
    sheet_dir = out_root / CLIP_A_VS_D
    final = out_root / f"{CLIP_A_VS_D}.mp4"
    caption = cc.render_columns_caption(text["columns"], work / "captions.png")  # raises first

    left, right = _encode_side(a, work, threads), _encode_side(d, work, threads)
    sbs = side_by_side(left, right, work / "side-by-side.mp4", text["labels"], threads=threads)
    burn_overlay(sbs, caption, final, threads=threads)

    stills, labels = _stills(final, _grid_picks(0), sheet_dir)
    sheet = contact_sheet(stills, labels, sheet_dir / "contact-sheet.png")
    document = cc.provenance_document(
        clip_id=CLIP_A_VS_D,
        tier=1,
        rq="RQ1",
        tool=tool,
        output=cc.output_block(
            final, EPISODE_FRAMES, contact_sheet=str(sheet), stills=[str(p) for p in stills]
        ),
        on_screen_text={
            "decision": "controller notes V6 / R21: literal record values with fixed field labels",
            "tile_labels": {
                "left": text["labels"][0],
                "right": text["labels"][1],
                "field": "record.run.condition",
            },
            "captions": {"left": text["columns"][0], "right": text["columns"][1]},
            "fields": {
                "condition": "replay.json record.run.condition",
                "H": "replay.json stored_gate.passed, the stored H of the candidate at seed 33"
                " (pass/fail; checked against stored_gate.reference_hard_gate_status); the record,"
                " not the replay",
                "V": "status of the replay.json record.visual_gates row at seed 33 (the"
                " visual_gate_reports row of the candidate, quoted, never re-checked); U17: A's"
                " abstain is shown exactly as stored",
            },
            "burned_lines": text["burned_lines"],
        },
        window_rule=_window_rule(CLIP_A_VS_D),
        sources={
            **_common_sources([a, d], {REUSED_ROLE: R20_NOTE}),
            "manifest_entry": manifest_entry,
        },
        segments=[
            {"side": "left", "role": a.role, "clip": cc.clip_facts(left, EPISODE_FRAMES)},
            {"side": "right", "role": d.role, "clip": cc.clip_facts(right, EPISODE_FRAMES)},
            {"side_by_side": cc.clip_facts(sbs, EPISODE_FRAMES)},
        ],
    )
    provenance = cc.write_provenance(out_root / f"{CLIP_A_VS_D}.json", document)
    return {"clip": final, "provenance": provenance, "contact_sheet": sheet, "document": document}


def render_lineage(
    root_rec: Recording,
    d: Recording,
    *,
    out_root: Path,
    threads: int | None = None,
    tool: Mapping[str, Any],
    manifest_entry: Mapping[str, Any],
) -> dict[str, Any]:
    """``pipe_d_lineage``: the card with the mutation reason (U16 length), then D root left and D
    winner right in the chase view, then their ``interior_fixed`` stills at t = 0 s, 10 s and 20 s
    (U18)."""
    check_recordings_together([root_rec, d])
    text = lineage_text(root_rec, d)
    left_stills, right_stills = interior_stills(root_rec), interior_stills(d)
    work = cc.work_dir(out_root, CLIP_LINEAGE)
    sheet_dir = out_root / CLIP_LINEAGE
    final = out_root / f"{CLIP_LINEAGE}.mp4"
    still_frames_each = seconds_to_frames(INTERIOR_SECONDS)
    captions = {  # drawn first: text that does not fit stops the build before any encode
        a.t_s: cc.render_columns_caption(
            [[a.caption], [b.caption]], work / f"interior-t{a.t_s}-captions.png"
        )
        for a, b in zip(left_stills, right_stills, strict=True)
    }

    card = title_card(text["card_lines"], work / "card.mp4", text["card_seconds"], threads=threads)
    card_frames = text["card_frames"]
    cc.clip_facts(card, card_frames)  # the card has the frames its length rule says
    left, right = _encode_side(root_rec, work, threads), _encode_side(d, work, threads)
    sbs = side_by_side(left, right, work / "side-by-side.mp4", text["labels"], threads=threads)
    parts, interior_segments = [card, sbs], []
    for a, b in zip(left_stills, right_stills, strict=True):
        t = a.t_s
        still_left = still_clip(
            a.path, work / f"d-root-interior-t{t}.mp4", INTERIOR_SECONDS, threads=threads
        )
        still_right = still_clip(
            b.path, work / f"d-winner-interior-t{t}.mp4", INTERIOR_SECONDS, threads=threads
        )
        both = side_by_side(
            still_left,
            still_right,
            work / f"interior-t{t}-side-by-side.mp4",
            text["labels"],
            threads=threads,
        )
        captioned = burn_overlay(both, captions[t], work / f"interior-t{t}.mp4", threads=threads)
        parts.append(captioned)
        interior_segments.append(
            {
                "part": f"{INTERIOR_CAMERA} t = {t} s",
                "clip": cc.clip_facts(captioned, still_frames_each),
                "left_still_clip": cc.clip_facts(still_left, still_frames_each),
                "right_still_clip": cc.clip_facts(still_right, still_frames_each),
                "side_by_side": cc.clip_facts(both, still_frames_each),
            }
        )
    concat(parts, final, threads=threads)
    total = card_frames + EPISODE_FRAMES + len(INTERIOR_TIMES) * still_frames_each

    interior_start = card_frames + EPISODE_FRAMES
    picks = [(card_frames // 2, f"title card (frame {card_frames // 2})")]
    picks += _grid_picks(card_frames)
    for i, t in enumerate(INTERIOR_TIMES):
        middle = interior_start + i * still_frames_each + still_frames_each // 2
        picks.append((middle, f"{INTERIOR_CAMERA}, t = {t} s stills (frame {middle})"))
    stills, labels = _stills(final, picks, sheet_dir)
    sheet = contact_sheet(stills, labels, sheet_dir / "contact-sheet.png")
    document = cc.provenance_document(
        clip_id=CLIP_LINEAGE,
        tier=1,
        rq="RQ1",
        tool=tool,
        output=cc.output_block(
            final, total, contact_sheet=str(sheet), stills=[str(p) for p in stills]
        ),
        on_screen_text={
            "decision": "controller notes V6 / R21: literal record values with fixed field labels;"
            " U15 (interior stills), U16 (card length) and U18 (the t = 0 s pair added before"
            " t = 10 s and t = 20 s, all three shown as they are)",
            "tile_labels": {
                "left": text["labels"][0],
                "right": text["labels"][1],
                "field": "fixed labels, not record values",
            },
            "card": {
                "seconds": card_frames / OUT_FPS,
                "seconds_by_rule": text["card_seconds"],
                "frames": card_frames,
                "characters": len(text["reason"]),
                "length_rule": "U16: the longer of 4 s and characters / 20 s",
                "heading": CARD_HEADING,
                "mutation_json_key": MUTATION_KEY,
                "record_path": "replay.json record.candidate.mutation_json.reason (the descendant)",
                "verbatim_reason": text["reason"],
                "lines": text["card_lines"],
                "wrapped_at_px": CARD_TEXT_WIDTH,
                "why_a_card": "too long for a caption under a tile; shown before the side-by-side"
                " (controller notes V6), wrapped at spaces only, every word kept",
            },
            "interior_stills": {
                "decision": "U15 (user, 2026-11-03); U18 (user, 2026-11-03, Q21): the"
                " interior_fixed t = 0 s root|descendant pair is shown before t = 10 s and"
                " t = 20 s, all three as they are (no brightness change); re-encode only, nothing"
                " re-recorded",
                "seconds_each": INTERIOR_SECONDS,
                "frames_each": still_frames_each,
                "source": "each recording's own replay evidence: evidence/frames/"
                f"{INTERIOR_CAMERA}_t<t>.png, named by that directory's frames.json",
                "treatment": "shown as they are: no brightness, contrast or tone change; they are"
                " scaled into the 640x360 tiles and converted to the contract's yuv420p like every"
                " frame of every clip",
                "caption_rule": "one line under each tile: the camera_id and sim_time_s of that"
                " recording's frames.json entry, as '<camera_id>, t = <sim_time_s> s'",
                "items": [
                    {
                        "t_s": a.t_s,
                        **{
                            side: {
                                "role": still.role,
                                "camera": still.camera,
                                "sim_time_s": still.sim_time_s,
                                "caption": still.caption,
                                "file": dict(still.file),
                                "frames_json": dict(still.frames_json),
                            }
                            for side, still in (("left", a), ("right", b))
                        },
                    }
                    for a, b in zip(left_stills, right_stills, strict=True)
                ],
            },
            "burned_lines": text["burned_lines"],
        },
        window_rule={
            **_window_rule(CLIP_LINEAGE),
            "parts": {
                "title_card_frames": card_frames,
                "side_by_side_frames": EPISODE_FRAMES,
                "interior_still_frames_each": still_frames_each,
            },
        },
        sources={
            **_common_sources([root_rec, d], {REUSED_ROLE: R20_NOTE}),
            "manifest_entry": manifest_entry,
        },
        segments=[
            {"part": "title card", "clip": cc.clip_facts(card, card_frames)},
            {"side": "left", "role": root_rec.role, "clip": cc.clip_facts(left, EPISODE_FRAMES)},
            {"side": "right", "role": d.role, "clip": cc.clip_facts(right, EPISODE_FRAMES)},
            {"side_by_side": cc.clip_facts(sbs, EPISODE_FRAMES)},
            *interior_segments,
        ],
    )
    provenance = cc.write_provenance(out_root / f"{CLIP_LINEAGE}.json", document)
    return {"clip": final, "provenance": provenance, "contact_sheet": sheet, "document": document}


# =============================================================================================
# command line
# =============================================================================================


def manifest_entries(path: Path) -> dict[str, dict[str, Any]]:
    """The two clips' entries of ``clips.yaml`` (source and layout), as plain dicts."""
    clips = {clip.id: clip for clip in manifest.load_clips(path)}
    missing = [c for c in CLIPS if c not in clips]
    if missing:
        raise ValueError(f"{path} has no entry for {missing}")

    def plain(value: Any) -> Any:
        if isinstance(value, Mapping):
            return {k: plain(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [plain(v) for v in value]
        return value

    return {c: {"source": plain(clips[c].source), "layout": plain(clips[c].layout)} for c in CLIPS}


def manifest_run_ids(entries: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """``{"a": A run id, "d": D run id}`` from clips.yaml; the lineage clip's run must be D's."""
    a = entries[CLIP_A_VS_D]["source"]["a"]["run_id"]
    d = entries[CLIP_A_VS_D]["source"]["d"]["run_id"]
    if entries[CLIP_LINEAGE]["source"]["run_id"] != d:
        raise ValueError("clips.yaml: pipe_d_lineage is not from the D run of pipe_a_vs_d")
    if entries[CLIP_A_VS_D]["source"].get("seed") != SEED:
        raise ValueError(f"clips.yaml: the seed is not {SEED}")
    return {"a": a, "d": d}


def load_all(
    args: argparse.Namespace, entries: Mapping[str, Mapping[str, Any]]
) -> dict[str, Recording]:
    runs = manifest_run_ids(entries)
    raw = Path(preflight.VIDEO_ROOT) / "raw"
    override = {"a_final": args.a_dir, "d_winner": args.d_winner_dir, "d_root": args.d_root_dir}
    wanted = {
        CLIP_A_VS_D: ("a_final", "d_winner"),
        CLIP_LINEAGE: ("d_root", "d_winner"),
    }
    needed = sorted({role for clip in args.clips for role in wanted[clip]})
    loaded = {}
    for role in needed:
        directory, run_key, which = ROLES[role]
        path = Path(override[role]) if override[role] else raw / directory
        loaded[role] = load_recording(role, path, run_id=runs[run_key], which=which)
    return loaded


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video.make_pipe_clips", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument(
        "--clip", dest="clip", choices=("both", *CLIPS), default="both", help="which clip to make"
    )
    parser.add_argument("--a-dir", default=None, help="A final recording (default under raw/)")
    parser.add_argument("--d-winner-dir", default=None, help="D winner recording (R20: V3's smoke)")
    parser.add_argument("--d-root-dir", default=None, help="D root recording (default under raw/)")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="clips.yaml")
    parser.add_argument("--out-root", default=None, help="default VIDEO_ROOT/clips")
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    parser.add_argument("--plan-only", action="store_true", help="print the plan, write nothing")
    args = parser.parse_args(argv)
    args.clips = CLIPS if args.clip == "both" else (args.clip,)
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    clone = Path(__file__).resolve().parents[1]
    entries = manifest_entries(Path(args.manifest))
    recordings = load_all(args, entries)
    for rec in recordings.values():
        for warning in warnings_of(rec.replay):
            print(f"WARNING {rec.role}: {warning}", file=sys.stderr)
    texts: dict[str, dict[str, Any]] = {}
    if CLIP_A_VS_D in args.clips:
        check_recordings_together([recordings["a_final"], recordings["d_winner"]])
        texts[CLIP_A_VS_D] = a_vs_d_text(recordings["a_final"], recordings["d_winner"])
    if CLIP_LINEAGE in args.clips:
        check_recordings_together([recordings["d_root"], recordings["d_winner"]])
        texts[CLIP_LINEAGE] = lineage_text(recordings["d_root"], recordings["d_winner"])
    if args.plan_only:
        print(json.dumps(texts, indent=2, ensure_ascii=False))
        return 0

    out_root = (
        Path(preflight.VIDEO_ROOT) / "clips" if args.out_root is None else Path(args.out_root)
    )
    preflight.check_output_path(out_root)
    tool = cc.tool_info(
        clone, sys.argv, "video/make_pipe_clips.py"
    )  # fails closed without a commit
    if CLIP_A_VS_D in args.clips:
        result = render_a_vs_d(
            recordings["a_final"],
            recordings["d_winner"],
            out_root=out_root,
            threads=args.threads,
            tool=tool,
            manifest_entry=entries[CLIP_A_VS_D],
        )
        _report(result)
    if CLIP_LINEAGE in args.clips:
        result = render_lineage(
            recordings["d_root"],
            recordings["d_winner"],
            out_root=out_root,
            threads=args.threads,
            tool=tool,
            manifest_entry=entries[CLIP_LINEAGE],
        )
        _report(result)
    return 0


def _report(result: Mapping[str, Any]) -> None:
    output = result["document"]["output"]
    print(f"clip: {result['clip']}")
    print(f"  {output['frames']} frames, {output['duration_s']} s, {output['bytes']} bytes")
    print(f"provenance: {result['provenance']}")
    print(f"contact sheet: {result['contact_sheet']}")


if __name__ == "__main__":
    raise SystemExit(main())
