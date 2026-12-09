"""Verified picture sources for ``video.render_narrated`` (V12b-2; C1, I1, I2 of its review).

Nothing a caller writes is trusted. Every source is verified here from its recording chain with the
clip builders' own functions, and everything burned or checked over it is derived from that chain:

* **Pipe (U29).** ``pipe_sources``: the delivered clips ``pipe_a_vs_d`` and ``pipe_d_lineage``,
  pinned by sha256 (``make_system_walkthrough.load_source``: the mp4 against its pin and its
  provenance). Their recordings are re-verified by ``make_pipe_clips.load_all`` (replay.json checks,
  every frame's sha256), and they must be the ones the pinned provenance names: same directory, same
  replay.json and frames.sha256 bytes, same frame count, and the same interior stills. No index can
  name or replace a pipe source.
* **Planned sources (V11b's redressed recordings).** These come from a recordings index
  (``INDEX_SCHEMA``). The index is strict: known keys only, and each value is only a directory. Per
  family, the builder's own loader verifies each cell:
  * montage: ``make_physics_montage.load_recording``;
  * site: ``make_site_clip.load_cell``;
  * physics_fix: ``make_physics_fix.load_cell``;
  * adversarial: ``make_adversarial.load_cell`` and ``load_forgery``.

  A redressed recording (V11b) is taken as its builder takes it (M10): the replay ran at the HEAD
  of the apply record the index names and carries its redress. An execution two clips show is one
  recording (R-V55): one cell may be a link to the other's, and the provenance names the real
  directory (``same_recording_as``).

  For every family, the verification also covers R42's ``launches.json``:
  * ``cc.read_launches`` (``check_launches``, ``check_launch_files``): at most 5 launches, the
    accepted one the first match, the launches before it the attempts R25/U6 reads;
  * ``check_replay_run``: diagnostic and no-frames runs refused, the verdict equal to the record's;
  * ``check_redress`` against the apply record named in the index;
  * every frame against ``frames.sha256``.
* **Decisive moments** come only from the verified recording's own evidence:
  * ``make_physics_montage.plan_segment``'s event for the montage;
  * ``make_overall_demo.stage31_event`` (release / stop) for site, physics_fix and adversarial.
* **Record texts** (``RECORD_KINDS``) are built with the builders' own text functions from the
  formal record, or from the replay verdict / forgery result where that is the approved source.
  The V12 short forms drop only the field names (V12 §0 rule 3). They are mandatory: an item of a
  record kind on a part whose source does not give it refuses (``render_narrated.check_record_texts``).

A ``Source`` is planned without encoding (frame count, moments, texts). Its picture-only contract
clip is built from the verified frames only when a render asks for it (``Source.ensure``).
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from video import clip_common as cc
from video import preflight
from video.compose import TILE_HEIGHT, TILE_TOP, TILE_WIDTH
from video.encode import (FINISH_FILTER, OUT_FPS, OUT_HEIGHT, OUT_WIDTH, encode_frames, frames_input, require_contract,
                          run_ffmpeg, unity_window)  # fmt: skip
from video.replay_common import GitError

REPO: Final = Path(__file__).resolve().parents[1]
INDEX_SCHEMA: Final = "scenelab.video.render-recordings/v1"
INDEX_FAMILIES: Final = ("montage", "site", "physics_fix", "adversarial")
INDEX_KEYS: Final = frozenset({"schema", "redress_records", *INDEX_FAMILIES})
REDRESS_TARGETS: Final = ("rc3", "site")

TILES, FULL = "tiles", "full"
SOURCE_LAYOUT: Final = {
    "pipe_a_vs_d": TILES,
    "pipe_d_lineage": TILES,
    "pipe_d_lineage interior stills": TILES,
    "site_tasks s2": FULL,
    "site_tasks s5 side by side": TILES,
    "site_tasks s8 side by side": TILES,
    "physics_fix side by side": TILES,
    "adversarial side by side": TILES,
    **{f"montage c{c}": FULL for c in range(1, 10)},
    "site_tasks s5 hazard": FULL,
    "site_tasks s8 hazard": FULL,
}
PIPE_SOURCES: Final = ("pipe_a_vs_d", "pipe_d_lineage", "pipe_d_lineage interior stills")
# Kinds whose text is a record value: each needs the source's record text (I2).
RECORD_KINDS: Final = ("tile_labels", "result_labels", "result_label", "caption", "header_label",
                       "lower_third_prompt", "still_captions", "source")  # fmt: skip
STILL_PAIR_FRAMES: Final = 75  # U18: each interior pair is 3 s


class SourceRefused(ValueError):
    """A picture source whose recording chain does not verify, with what is wrong."""


@dataclass
class Source:
    """A picture source: ``frames`` long, laid out as ``layout``, with what its verified recording
    says. ``record_texts[kind]`` lists, in item order, what the items of that kind on a part of this
    source must say. ``moments`` are the decisive events (``offset_s`` from the source's frame 0),
    read from the recording's evidence."""

    key: str
    layout: str
    frames: int
    build: Callable[[Path, int | None], Path]
    first_frame: int = 0  # the recording's frame number of the source's frame 0
    # V11d: what a part whose window includes this source's position 0 records (the source clip holds
    # recording frame first_frame + 1 there: video.encode.unity_window, the statement its encode
    # uses); {} for the pinned pipe clips' recordings, encoded as recorded
    first_frame_rule: dict[str, Any] = field(default_factory=dict)
    moments: list[dict[str, Any]] | None = None
    record_texts: dict[str, list[Any]] = field(default_factory=dict)
    caption: dict[str, Any] | None = None  # montage: evidence and the builder's U30 rule (make_caption)
    status: str = "recorded"
    provenance: dict[str, Any] = field(default_factory=dict)
    generations: int = 1  # lossy encodes before the final picture
    path: Path | None = None

    def ensure(self, work: Path, threads: int | None) -> Path:
        """The picture-only contract clip, built once from the verified frames."""
        if self.path is None:
            path = self.build(Path(work), threads)
            frames = require_contract(path).frames
            if frames != self.frames:
                raise SourceRefused(f"{self.key}: built {frames} frames, the recording has {self.frames}")
            self.path = path
        return self.path


# =============================================================================================
# encoding from verified frames (one generation each)
# =============================================================================================


def _tiles_graph(left: str, right: str) -> str:
    """Two inputs scaled to 640x360, side by side, vertically centred on a black 1280x720 canvas
    (``compose.side_by_side``'s tile geometry without its label strip: labels are items)."""
    scale = f"scale={TILE_WIDTH}:{TILE_HEIGHT}:flags=lanczos,setsar=1"
    return (
        f"{left}{scale}[l];{right}{scale}[r];"
        f"[l][r]hstack=inputs=2,pad={OUT_WIDTH}:{OUT_HEIGHT}:0:{TILE_TOP}:color=black,"
        f"scale={OUT_WIDTH}:{OUT_HEIGHT}:out_color_matrix=bt709:out_range=tv,{FINISH_FILTER}[v]"
    )


def tiles_from_frames(left_dir: Path, right_dir: Path, out: Path, frames: int, *, threads: int | None,
                      starts: tuple[int, int] = (0, 0), unity_capture: bool = False) -> Path:  # fmt: skip
    """Two verified PNG sequences (``frames`` frames from ``starts``) as one side-by-side contract
    clip, encoded once from the recordings. ``unity_capture``: each tile follows
    ``video.encode.frames_input``'s first-frame rule (frame 1 in place of the unrendered frame 0)."""
    inputs, openings = [], []
    for d, s in zip((left_dir, right_dir), starts, strict=True):
        args, opening = frames_input(d, s, unity_capture=unity_capture)
        inputs += args
        openings.append(opening)
    graph = _tiles_graph(f"[0:v]{openings[0]}", f"[1:v]{openings[1]}")
    return run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]", "-frames:v", str(frames)],
                      out, frames=frames, threads=threads)  # fmt: skip


def tiles_from_still_pairs(pairs: Sequence[tuple[Path, Path]], out: Path, frames_each: int, *, threads: int | None) -> Path:
    """Still pairs shown as they are (U15: scaled only), side by side, ``frames_each`` frames each,
    joined, all in one encode."""
    inputs, chains = [], []
    for i, (a, b) in enumerate(pairs):
        for p in (a, b):
            inputs += ["-loop", "1", "-framerate", str(OUT_FPS), "-i", str(Path(p).absolute())]
        graph = _tiles_graph(f"[{2 * i}:v]trim=end_frame={frames_each},", f"[{2 * i + 1}:v]trim=end_frame={frames_each},")
        chains.append(graph.replace("[l]", f"[l{i}]").replace("[r]", f"[r{i}]").replace("[v]", f"[s{i}]"))
    graph = ";".join(chains) + ";" + "".join(f"[s{i}]" for i in range(len(pairs)))
    graph += f"concat=n={len(pairs)}:v=1:a=0,{FINISH_FILTER}[v]"
    total = frames_each * len(pairs)
    return run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]", "-frames:v", str(total)], out,
                      frames=total, threads=threads)  # fmt: skip


def full_from_frames(directory: Path, out: Path, frames: int, start: int, *, threads: int | None,
                     unity_capture: bool = False) -> Path:  # fmt: skip
    return encode_frames(directory, out, start_frame=start, end_frame=start + frames, threads=threads,
                         unity_capture=unity_capture)  # fmt: skip


def _first_number(episode: cc.Episode) -> int:
    m = re.fullmatch(r"frame_(\d{6})\.png", episode.entries[0][0])
    if not m:
        raise SourceRefused(f"{episode.directory}: the first frame is {episode.entries[0][0]!r}")
    return int(m.group(1))


def _work(work: Path, key: str) -> Path:
    path = Path(work) / f"{key.replace(' ', '-')}.mp4"
    preflight.check_output_path(path)
    return path


def full_source(key: str, episode: cc.Episode, **kw: Any) -> Source:
    """A verified Unity episode, whole, full width (the first-frame rule: V11d)."""
    start, n = _first_number(episode), len(episode.entries)
    window = unity_window(episode.directory, start)
    return Source(key, FULL, n, lambda work, threads: full_from_frames(episode.directory, _work(work, key), n, start, threads=threads,
                  unity_capture=window.unity_capture), first_frame=start, first_frame_rule=window.provenance, **kw)  # fmt: skip


def tiles_source(key: str, left: cc.Episode, right: cc.Episode, **kw: Any) -> Source:
    """Two verified Unity episodes, whole, side by side (the first-frame rule: V11d)."""
    n = min(len(left.entries), len(right.entries))
    starts = (_first_number(left), _first_number(right))
    if starts[0] != starts[1]:
        raise SourceRefused(f"{key}: the two episodes start at frames {starts}")
    window, other = unity_window(left.directory, starts[0]), unity_window(right.directory, starts[1])
    if window != other:
        raise SourceRefused(f"{key}: the two tiles' first-frame rule differs: {window} / {other}")
    return Source(key, TILES, n, lambda work, threads: tiles_from_frames(left.directory, right.directory, _work(work, key), n,
                  threads=threads, starts=starts, unity_capture=window.unity_capture), first_frame=starts[0],
                  first_frame_rule=window.provenance, **kw)  # fmt: skip


# =============================================================================================
# the pipe sources: the delivered pinned clips and their recordings (U29, I1)
# =============================================================================================


def check_pipe_chain(provenance: Mapping[str, Any], role: str, directory: Path, entries: int) -> list[str]:
    """A re-verified recording against the pinned clip's provenance: the same directory, the same
    replay.json and frames.sha256 bytes, the same number of frames."""
    rec = cc.dig(provenance, "sources", "recordings", role) or {}
    problems = []
    if rec.get("directory") != str(directory):
        problems.append(f"{role}: the pinned clip was made from {rec.get('directory')!r}, not {directory}")
    for what, path, want in (("replay.json", directory / "replay.json", cc.dig(rec, "replay_json", "sha256")),
                             ("frames.sha256", directory / "frames.sha256", cc.dig(rec, "frames", "sha256_list_file", "sha256"))):  # fmt: skip
        actual = cc.file_sha256(path) if path.is_file() else None
        if actual is None or actual != want:
            problems.append(f"{role}: {what} sha256 {actual}, the pinned clip's {want}")
    if cc.dig(rec, "frames", "count") != entries:
        problems.append(f"{role}: {entries} frames, the pinned clip's {cc.dig(rec, 'frames', 'count')}")
    return problems


def check_stills_chain(provenance: Mapping[str, Any], stills: Mapping[str, Sequence[Path]]) -> list[str]:
    """The interior stills are the ones the pinned lineage clip shows (path and sha256)."""
    items = cc.dig(provenance, "on_screen_text", "interior_stills", "items") or []
    problems = []
    if len(items) != len(stills["d_root"]):
        return [f"the pinned lineage clip shows {len(items)} still pairs, not {len(stills['d_root'])}"]
    for k, item in enumerate(items):
        for side, role in (("left", "d_root"), ("right", "d_winner")):
            path = Path(stills[role][k])
            want = cc.dig(item, side, "file")
            if not want or want.get("path") != str(path) or want.get("sha256") != cc.file_sha256(path):
                problems.append(f"interior still {k} {side}: {path} is not the pinned clip's {want}")
    return problems


def pipe_sources(clips_root: Path | None = None) -> tuple[dict[str, Source], dict[str, Any]]:
    """The three pipe sources, verified from the pinned delivered clips down to their recordings,
    with every record text: the conditions (A / D), ``H: <stored H> | V: <V row status>`` (U17),
    the fixed lineage labels, ``run <status>`` of the D run (SW-3) and the stills' captions."""
    from video import make_pipe_clips as mpc
    from video import make_system_walkthrough as msw

    root = Path(clips_root) if clips_root else Path(preflight.VIDEO_ROOT) / "clips"
    try:
        pinned = {c: msw.load_source(c, root) for c in (mpc.CLIP_A_VS_D, mpc.CLIP_LINEAGE)}
        args = argparse.Namespace(clips=mpc.CLIPS, a_dir=None, d_winner_dir=None, d_root_dir=None)
        recs = mpc.load_all(args, mpc.manifest_entries(mpc.DEFAULT_MANIFEST))
        mpc.check_recordings_together([recs["a_final"], recs["d_winner"]])
        mpc.check_recordings_together([recs["d_root"], recs["d_winner"]])
        mpc.check_lineage(recs["d_root"], recs["d_winner"])
        stills = {role: mpc.interior_stills(recs[role]) for role in ("d_root", "d_winner")}
    except (ValueError, OSError, KeyError) as exc:
        raise SourceRefused(f"the pipe sources: {exc}") from exc
    problems = []
    for clip, roles in ((mpc.CLIP_A_VS_D, ("a_final", "d_winner")), (mpc.CLIP_LINEAGE, ("d_root", "d_winner"))):
        for role in roles:
            problems += check_pipe_chain(pinned[clip].provenance, role, recs[role].directory, len(recs[role].frame_entries))
    problems += check_stills_chain(pinned[mpc.CLIP_LINEAGE].provenance, {r: [s.path for s in v] for r, v in stills.items()})
    if problems:
        raise SourceRefused("the pipe recordings are not the pinned clips': " + "; ".join(problems))

    def hv(rec: Any) -> str:
        return f"H: {mpc.stored_h_word(rec.replay)} | V: {mpc.visual_row(rec.replay)['status']}"

    captions = []
    for a, b in zip(stills["d_root"], stills["d_winner"], strict=True):
        if a.caption != b.caption:
            raise SourceRefused(f"the interior still captions differ: {a.caption!r} / {b.caption!r}")
        captions.append(a.caption)
    labels = list(mpc.LINEAGE_LABELS)
    status = cc.dig(recs["d_winner"].replay, "record", "run", "status")
    n = mpc.EPISODE_FRAMES
    frames = {role: rec.frames_dir for role, rec in recs.items()}
    pairs = [(a.path, b.path) for a, b in zip(stills["d_root"], stills["d_winner"], strict=True)]
    prov = {
        "rule": "U29: the delivered pinned clips' own recordings, unchanged pictures (not redressed): each clip's mp4"
        " against its pin and provenance (make_system_walkthrough.load_source), the recordings re-verified by"
        " make_pipe_clips.load_all and equal to the ones the provenance names",
        "pinned_clips": {c: {"path": str(s.path), "sha256": s.sha256, "provenance": str(s.provenance_path)} for c, s in pinned.items()},
        "recordings": {role: mpc.recording_provenance(rec) for role, rec in recs.items()},
        "interior_stills": {role: [cc.file_record(s.path) for s in v] for role, v in stills.items()},
    }  # fmt: skip
    # U29: the pinned clips' pictures, so their recordings are encoded as recorded (no first-frame
    # rule, V11d: their frame 0 is only darker; the rule is for the redressed V11b recordings)
    out = {
        "pipe_a_vs_d": Source("pipe_a_vs_d", TILES, n, lambda w, t: tiles_from_frames(frames["a_final"], frames["d_winner"], _work(w, "pipe_a_vs_d"), n, threads=t),
                              record_texts={"tile_labels": [[mpc.condition_of(recs["a_final"].replay), mpc.condition_of(recs["d_winner"].replay)]],
                                            "result_labels": [[hv(recs["a_final"]), hv(recs["d_winner"])]]}),
        "pipe_d_lineage": Source("pipe_d_lineage", TILES, n, lambda w, t: tiles_from_frames(frames["d_root"], frames["d_winner"], _work(w, "pipe_d_lineage"), n, threads=t),
                                 record_texts={"tile_labels": [labels], "result_label": [f"run {str(status).lower()}"]}),
        "pipe_d_lineage interior stills": Source("pipe_d_lineage interior stills", TILES, STILL_PAIR_FRAMES * len(pairs),
                                                 lambda w, t: tiles_from_still_pairs(pairs, _work(w, "pipe_d_lineage interior stills"), STILL_PAIR_FRAMES, threads=t),
                                                 record_texts={"tile_labels": [labels], "still_captions": [captions]}),
    }  # fmt: skip
    for s in out.values():
        s.provenance = {"chain": "pinned delivered clip -> its provenance -> the re-verified recording"}
    return out, prov


# =============================================================================================
# the recordings index (planned sources): paths only
# =============================================================================================


def load_index(path: Path) -> dict[str, Any]:
    """The recordings index: ``schema``, optional ``redress_records`` (``rc3`` / ``site``: an apply
    record path or null) and one directory (or null) per family in ``INDEX_FAMILIES``. Anything else
    (an unknown key, a pipe source, a field that is not a path, a missing directory) is refused."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SourceRefused(f"cannot read the recordings index {path}: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("schema") != INDEX_SCHEMA:
        raise SourceRefused(f"{path}: not a {INDEX_SCHEMA} document")
    unknown = sorted(set(doc) - INDEX_KEYS)
    if unknown:
        raise SourceRefused(f"{path}: unknown keys {unknown} (an index names only directories; the pipe pictures are never indexed, U29)")
    redress = doc.get("redress_records") or {}
    if not isinstance(redress, dict) or set(redress) - set(REDRESS_TARGETS):
        raise SourceRefused(f"{path}: redress_records must map {REDRESS_TARGETS} to a path or null")
    for target, value in redress.items():
        if value is not None and (not isinstance(value, str) or not Path(value).is_file()):
            raise SourceRefused(f"{path}: redress_records.{target} {value!r} is not a file")
    if not any(doc.get(f) for f in INDEX_FAMILIES):
        raise SourceRefused(f"{path}: names no recordings")
    for family in INDEX_FAMILIES:
        value = doc.get(family)
        if value is not None and (not isinstance(value, str) or not Path(value).is_dir()):
            raise SourceRefused(f"{path}: {family} {value!r} is not a directory")
    return doc


def expected_redress(record_path: str | None, target: str) -> tuple[dict[str, Any] | None, str | None]:
    """What every replay.json must say of the redress (``video.redress.provenance_block``), and the
    worktree head it ran at; (None, None) for the archived build. An apply record that cannot be
    read, is of another target or names no head is a ``SourceRefused`` (exit 6), never a traceback."""
    try:
        return cc.redress_expectation(record_path, target)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise SourceRefused(f"the {target} apply record {record_path}: {exc}") from exc


def _launch_block(cell_dir: Path, launch_dir: Path, launches: Mapping[str, Any], replay: Mapping[str, Any]) -> dict[str, Any]:
    """R42's launches of a verified cell and, R-V55, where the cell really is (``cc.launches_block``:
    a cell shared with another clip is read through a link, ``same_recording_as`` names the real
    directory), with the accepted launch's replay.json and redress, and the earlier launches the
    R25/U6 rule read (``cc.recording_attempts``, as the builders' provenance records them)."""
    return {**cc.launches_block(cell_dir, launches, launch_dir), "replay_json": cc.file_record(Path(launch_dir) / "replay.json"),
            "redress": replay.get("redress"), "earlier_attempts": cc.recording_attempts(launch_dir, cell_dir, launches)}  # fmt: skip


def _event(capability: int, evidence: Path, first_frame_t_s: float, *, tile: str) -> dict[str, Any]:
    """The decisive event (release / stop) from a verified recording's own evidence."""
    from video import make_overall_demo as od

    ev = od.stage31_event(int(capability), Path(evidence))
    return {"tile": tile, "kind": ev["kind"], "t_s": ev["t_s"], "offset_s": round(ev["t_s"] - first_frame_t_s, 6),
            "file": ev["file"], "detail": ev["detail"]}  # fmt: skip


_STATUS = re.compile(r"^status: (\S+) \| outcome_code: (\S+)$")


def short_status(line: str) -> str:
    """V12 §0 rule 3: ``status: passed | outcome_code: PLACED`` -> ``passed | PLACED``."""
    m = _STATUS.fullmatch(line)
    if not m:
        raise SourceRefused(f"not a status line: {line!r}")
    return f"{m.group(1)} | {m.group(2)}"


def v12_caption(lines: Sequence[str]) -> list[str]:
    """The montage caption in V12 form (§2): ``Capability N - <title>`` -> ``N · <title>``, the
    status line without field names; the source line as it is. The values are the builder's
    (``make_physics_montage.caption_lines``: the demo report's title, the formal record)."""
    head = re.fullmatch(r"Capability (\d+) - (.+)", lines[0])
    if not head or len(lines) != 3:
        raise SourceRefused(f"not a U11 caption: {list(lines)!r}")
    return [f"{head.group(1)} · {head.group(2)}", short_status(lines[1]), lines[2]]


def _strip(line: str, field_name: str) -> str:
    """``verify_v3: passed | outcome_code: X`` -> ``verify_v3: passed | X`` (the field name only)."""
    left, sep, right = line.partition(" | ")
    prefix = f"{field_name}: "
    if not sep or not right.startswith(prefix):
        raise SourceRefused(f"{line!r} has no {field_name!r} field")
    return f"{left} | {right[len(prefix):]}"


# --- montage -----------------------------------------------------------------------------------


def montage_sources(sources: Any, *, window_frames: int | None = None, lead_frames: int | None = None) -> dict[str, Source]:
    """The nine montage sources, verified by ``make_physics_montage`` (``build_cells`` against U35,
    ``load_recording``: R42, ``check_replay_run``, the cell's verdict, the redress, every frame) and
    placed by its ``plan_segment`` on the recording's own evidence. ``sources`` is the builder's
    ``Sources`` (``load_sources``); the window size only places the builder's own window (its
    provenance), the event is the recording's either way."""
    from video import make_physics_montage as mpm

    window_frames = mpm.WINDOW_FRAMES if window_frames is None else window_frames
    lead_frames = mpm.LEAD_FRAMES if lead_frames is None else lead_frames

    out = {}
    try:
        cells = mpm.build_cells(sources)
        report = mpm.read_json(sources.report_path)
        for capability in mpm.CAPABILITIES:
            cell = cells[capability]
            rec = mpm.load_recording(cell, Path(sources.recordings_root) / f"c{capability}", sources)
            seg = mpm.plan_segment(cell, mpm.item_for_capability(report, capability), rec, sources,
                                   window_frames, lead_frames)  # fmt: skip
            episode = rec.episode
            src = full_source(
                f"montage c{capability}", episode, status="recording (V11b, verified)",
                moments=[{"kind": seg.event.kind, "t_s": seg.event.t, "frame": seg.event_frame,
                          "offset_s": (seg.event_frame - _first_number(episode)) / OUT_FPS, "file": seg.event.source,
                          "detail": seg.event.detail}],
                record_texts={"caption": [v12_caption(seg.caption.lines)]},
                caption={"capability": capability, "evidence": str(rec.launch_dir / "evidence"),
                         "first_frame_t_s": episode.meta["first_frame_t_s"], "u11_position": seg.caption.position},
                provenance={"run_id": cell.record["run_id"], "execution_index": cell.index, "record": dict(cell.record_info),
                            "recording": mpm.recording_block(rec), "builder_window": seg.provenance.get("window")},
            )  # fmt: skip
            out[src.key] = src
    except (ValueError, OSError, KeyError, TypeError, GitError) as exc:
        raise SourceRefused(f"montage: {exc}") from exc
    return out


def montage_index_sources(directory: Path, redress_record: str | None) -> dict[str, Source]:
    from video import make_physics_montage as mpm

    args = ["--recordings-root", str(directory)] + (["--redress-record", redress_record] if redress_record else [])
    try:
        sources = mpm.load_sources(mpm.parse_args(args), REPO)
    except (ValueError, OSError, KeyError, TypeError, GitError) as exc:
        raise SourceRefused(f"montage: {exc}") from exc
    return montage_sources(sources)


# --- site ------------------------------------------------------------------------------------------


def site_sources(root: Path, *, redress_record: str | None = None, records: Mapping[str, tuple[Any, Any]] | None = None,
                 prompts: Mapping[str, str] | None = None) -> dict[str, Source]:  # fmt: skip
    """The site sources, each cell verified by ``make_site_clip.load_cell`` (R42's launches.json, the
    accepted launch with the earlier ones as its attempts, its record, the replay's verdict,
    ``check_replay_run`` at the worktree HEAD and with the redress the apply record names (M10),
    every frame). The prompt comes from the archived site worktree's task set (``task_prompt``).
    ``records`` / ``prompts`` stand in for the git record and the worktree (tests)."""
    from video import make_site_clip as msc

    expected, head = expected_redress(redress_record, "site")
    out: dict[str, Source] = {}
    try:
        for spec in msc.CELLS:
            if records is None:
                record, info = cc.read_git_json(REPO, msc.RECORD_REF, msc.RECORD_PATH.format(run_id=spec.run_id))
            else:
                record, info = records[spec.task_id]
            cell_dir = msc.recording_dir(Path(root), spec)
            rec = msc.load_cell(spec, cell_dir, record, info, worktree_commit=head, redress=expected)
            launch_dir, launches = rec.directory, rec.launches
            if prompts is None:
                prompt, _check = msc.task_prompt(msc.SITE_WORKTREE, rec, clone=REPO, ref=msc.RECORD_REF)
            else:
                prompt = prompts[spec.task_id]
            hazard = rec.episodes[msc.HAZARD]
            moments = [_event(record["capability"], launch_dir / "evidence", hazard.meta["first_frame_t_s"], tile="hazard")]
            header = msc.card_lines(spec.task_id, record["seed"], prompt)[0]
            prov = {"run_id": spec.run_id, "record": dict(info), **_launch_block(cell_dir, launch_dir, launches, rec.replay)}
            short = spec.task_id.split("-")[1]  # s2, s5, s8
            common = {"header_label": [header], "lower_third_prompt": [prompt], "source": [msc.SOURCE_LINE]}
            if rec.has_control:
                texts = {**common, "tile_labels": [[msc.HAZARD_LABEL, msc.CONTROL_LABEL]],
                         "result_label": [short_status(msc.status_line(record)),
                                          "control: " + msc.control_line(record).removeprefix("control_outcome_code: ")]}  # fmt: skip
                key = f"site_tasks {short} side by side"
                out[key] = tiles_source(key, hazard, rec.episodes[msc.CONTROL], moments=moments, record_texts=texts,
                                        status="recording (V11b, verified)", provenance=prov)  # fmt: skip
                out[f"site_tasks {short} hazard"] = full_source(f"site_tasks {short} hazard", hazard, moments=moments,
                                                                status="recording (V11b, verified)", provenance=prov)  # fmt: skip
            else:
                texts = {**common, "tile_labels": [[msc.TASK_LABEL]], "result_label": [short_status(msc.status_line(record))]}
                key = f"site_tasks {short}"
                out[key] = full_source(key, hazard, moments=moments, record_texts=texts,
                                       status="recording (V11b, verified)", provenance=prov)  # fmt: skip
    except SourceRefused:
        raise
    except (ValueError, OSError, KeyError, TypeError, GitError) as exc:
        raise SourceRefused(f"site: {exc}") from exc
    return out


# --- physics_fix -----------------------------------------------------------------------------------


def fix_sources(root: Path, *, redress_record: str | None = None, record: Any = None, info: Any = None,
                wanted_size: tuple[int, int] | None = None) -> dict[str, Source]:  # fmt: skip
    """``physics_fix side by side``: execution 0 (left) and 3 (right), each verified by
    ``make_physics_fix.load_cell`` (R42's launches.json, the accepted launch, the worktree HEAD and
    redress the apply record names, M10), the pair by ``check_pair``, the record by
    ``check_record``. Texts from the builder's captions: the derived verdict and the number of
    false predicates (§2 PF-3: the length of the approved list), the right outcome code."""
    from video import make_physics_fix as mpf

    expected, head = expected_redress(redress_record, "rc3")
    try:
        if record is None:
            record, info = cc.read_git_json(REPO, mpf.RECORD_REF, mpf.RECORD_PATH)
        problems = mpf.check_record(record)
        if problems:
            raise SourceRefused(f"physics_fix record: " + "; ".join(problems))
        recs, blocks, moments = [], {}, []
        for side in mpf.SIDES:
            cell_dir = mpf.recording_dir(Path(root), side)
            rec = mpf.load_cell(side, cell_dir, record, wanted_size=wanted_size, worktree_commit=head, redress=expected)
            launch_dir, launches = rec.directory, rec.launches
            recs.append(rec)
            blocks[side.label] = _launch_block(cell_dir, launch_dir, launches, rec.replay)
            moments.append(_event(mpf.CAPABILITY, launch_dir / "evidence", rec.episode.meta["first_frame_t_s"], tile=side.label))
        problems = mpf.check_pair(recs)
        if problems:
            raise SourceRefused("physics_fix: " + "; ".join(problems))
        left, right = mpf.left_caption(record), mpf.right_caption(record)
        verdict_left = left[0].partition(" | ")[0]
        texts = {"tile_labels": [[mpf.LEFT.label, mpf.RIGHT.label]],
                 "result_labels": [[f"{verdict_left} | {len(left[1].split(', '))} predicates", _strip(right[0], "outcome_code")]],
                 "source": [mpf.SOURCE_LINE]}  # fmt: skip
        src = tiles_source("physics_fix side by side", recs[0].episode, recs[1].episode, moments=moments, record_texts=texts,
                           status="recording (V11b, verified)", provenance={"record": dict(info or {}), "launches": blocks,
                           "false_predicates_left": left[1]})  # fmt: skip
    except SourceRefused:
        raise
    except (ValueError, OSError, KeyError, TypeError, GitError) as exc:
        raise SourceRefused(f"physics_fix: {exc}") from exc
    return {src.key: src}


# --- adversarial -----------------------------------------------------------------------------------


def adversarial_sources(root: Path, *, redress_record: str | None = None, record: Any = None, info: Any = None,
                        wanted_size: tuple[int, int] | None = None) -> dict[str, Source]:  # fmt: skip
    """``adversarial side by side``: the formal c8 run's hazard episode on both tiles (U19: same
    frames), verified by ``make_adversarial.load_cell`` (R42's launches.json, the accepted launch,
    the worktree HEAD and redress the apply record names, M10) and both forgeries by
    ``load_forgery``. Texts: the replayed verdict (left) and the verdict recomputed on the forged
    log (right), from the builder's captions. The moment is the vehicle's stop."""
    from video import make_adversarial as mad

    expected, head = expected_redress(redress_record, "rc3")
    try:
        if record is None:
            record, info = cc.read_git_json(REPO, mad.GIT_REF, mad.RECORD_PATH)
        problems = mad.check_record(record)
        if problems:
            raise SourceRefused("adversarial record: " + "; ".join(problems))
        cell_dir = Path(root) / mad.RECORDING_NAME
        rec = mad.load_cell(cell_dir, record, wanted_size=wanted_size, worktree_commit=head, redress=expected)
        launch_dir, launches = rec.directory, rec.launches
        sources = {"replayed": launch_dir / "evidence", "stored": Path(record["executions"][mad.SELECTED_INDEX]["evidence_dir"])}
        forgeries = [mad.load_forgery(name, Path(root) / mad.FORGERY_NAMES[name], record, sources[name]) for name in mad.FORGERY_NAMES]
        replayed = next(f for f in forgeries if f.name == "replayed")
        texts = {"tile_labels": [[mad.LEFT_LABEL, mad.RIGHT_LABEL]],
                 "result_labels": [[_strip(mad.left_caption(rec.replay)[0], "outcome_code"),
                                    _strip(mad.right_caption(replayed)[0], "failing predicate")]]}  # fmt: skip
        moment = _event(mad.CAPABILITY, launch_dir / "evidence", rec.hazard.meta["first_frame_t_s"], tile="formal run")
        src = tiles_source("adversarial side by side", rec.hazard, rec.hazard, moments=[moment], record_texts=texts,
                           status="recording (V11b, verified)",
                           provenance={"record": dict(info or {}), **_launch_block(cell_dir, launch_dir, launches, rec.replay),
                                       "forgeries": {f.name: str(f.directory) for f in forgeries}})  # fmt: skip
    except SourceRefused:
        raise
    except (ValueError, OSError, KeyError, TypeError, GitError) as exc:
        raise SourceRefused(f"adversarial: {exc}") from exc
    return {src.key: src}


def index_sources(path: Path) -> tuple[dict[str, Source], dict[str, Any]]:
    """Every planned source the index names, each verified from its recording chain."""
    doc = load_index(path)
    redress = doc.get("redress_records") or {}
    out: dict[str, Source] = {}
    if doc.get("montage"):
        out.update(montage_index_sources(Path(doc["montage"]), redress.get("rc3")))
    if doc.get("site"):
        out.update(site_sources(Path(doc["site"]), redress_record=redress.get("site")))
    if doc.get("physics_fix"):
        out.update(fix_sources(Path(doc["physics_fix"]), redress_record=redress.get("rc3")))
    if doc.get("adversarial"):
        out.update(adversarial_sources(Path(doc["adversarial"]), redress_record=redress.get("rc3")))
    return out, {"index": cc.file_record(Path(path)), "families": [f for f in INDEX_FAMILIES if doc.get(f)]}


def grid_clip(tiles: Sequence[tuple[Path, int]], out: Path, frames: int, *, threads: int | None) -> Path:
    """Four (clip, start frame) as a 2x2 grid of 640x360 tiles for ``frames`` frames (Q3 a). One
    more generation on top of each tile's source."""
    if len(tiles) != 4:
        raise SourceRefused(f"a 2x2 grid needs 4 tiles, not {len(tiles)}")
    inputs, chains = [], []
    for i, (path, start) in enumerate(tiles):
        info = require_contract(path)
        if start < 0 or start + frames > info.frames:
            raise SourceRefused(f"grid tile {path}: frames {start}..{start + frames - 1} are outside its {info.frames}")
        inputs += ["-i", str(Path(path).absolute())]
        chains.append(f"[{i}:v]trim=start_frame={start}:end_frame={start + frames},setpts=PTS-STARTPTS,"
                      f"scale={TILE_WIDTH}:{TILE_HEIGHT}:flags=lanczos,setsar=1[t{i}]")  # fmt: skip
    graph = ";".join(chains) + f";[t0][t1][t2][t3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0,{FINISH_FILTER}[v]"
    return run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]"], out, frames=frames, threads=threads)
