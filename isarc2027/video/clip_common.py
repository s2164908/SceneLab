"""What the clip scripts share: ``make_physics_montage`` and the clips after it (the side-by-side
pipe, site-task, physics-fix and adversarial clips).

* time and windows: ``time_to_frame`` / ``frame_to_time`` (frame n is at
  ``first_frame_t_s + n / 25``), ``choose_window`` (a window of whole frames around an event),
  ``window_block``, ``frames_block``, ``check_frames_json`` (what an episode's ``frames.json``
  must say), ``verify_episode_frames`` / ``check_listed_exactly`` (the frames are the recording's,
  by its sha256 list), ``evenly_spaced_frames`` (contact-sheet frames), ``encode_episode``,
  ``work_dir`` and ``dig`` (a nested lookup that gives None where a step is missing);
* captions: ``render_caption`` (a 1280x720 caption PNG, bottom or top left), ``render_columns_caption``
  (one box per half of a side-by-side clip), ``render_labelled_caption`` (a label at the top and a
  caption at the bottom of a full-width clip) and ``captioned_clip`` (a frame window encoded and the
  caption burned in);
* what the finished clip is: ``clip_facts`` / ``verify_by_decoding`` (the output contract, checked
  twice) and ``output_block`` (both plus the contract text, as a provenance's ``output``),
  ``verbatim_card_seconds`` / ``verbatim_card_frames`` (how long a card of verbatim text stays up,
  U16), ``part_offsets`` (where each part of a concatenation starts), ``compare_videos`` (decoded
  pixels of two clips, for "this rebuild reproduces that file");
* provenance, the ``isarc27-video-clip/v1`` document: ``git_identity`` (a worktree's remote,
  branch, commit and cleanliness, every one required), ``tool_info`` (that for this clone, with the
  command and resource limits), ``read_git_json`` (a record as it is at a git ref),
  ``file_record`` (path, sha256, size of an evidence file), ``provenance_document`` and
  ``write_provenance``;
* a replay's recording (``replay.json`` + frames): ``check_replay_run`` / ``check_capture_size``
  (what must hold for the recording to be used, the R25 timeout rule for a small capture),
  ``Episode`` / ``load_episode``, ``earlier_attempts`` / ``playmode_failures``, ``episode_block``
  and ``replay_blocks`` (their provenance); R42's launches: ``check_launches`` (a cell's
  ``launches.json``: at most five, the accepted one the first match) and ``launch_attempts``;
  ``recording_attempts`` (the one source of the attempts the R25 rule reads and the provenance
  records, for a legacy recording or an R42 cell);
* verbatim cards: ``wrap_card_paragraphs`` (paragraphs wrapped at spaces, every word kept),
  ``spaced_card_lines`` (the same with a blank line between paragraphs) and
  ``require_approved_lines`` (the burn guard: the lines equal the approved text, or nothing burns);
* source preservation: ``preserve_frames`` / ``preserve_files`` (a sha256-verified copy of a
  read-only recording below ``VIDEO_ROOT/raw``, which fails loudly when a file does not verify)
  and ``write_sha256_list``.

Text on screen is the clip script's business (U11 for the montage); nothing here writes any.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, NamedTuple

from video import frames, preflight, replay_common, replay_launches
from video.compose import CARD_PX, burn_overlay, seconds_to_frames
from video.encode import OUT_FPS, OUT_HEIGHT, OUT_WIDTH, encode_frames, ffmpeg_exe, require_contract
from video.frames import file_sha256, frame_numbers, png_size, sha256sum_text
from video.overlay import (
    render_overlay_columns,
    render_overlay_pair,
    render_overlay_png,
    wrap_text,
)

SCHEMA: Final = "isarc27-video-clip/v1"
# The old repository's worktrees (pipe, rc3, site) hang off this directory (video/README.md).
WORKTREES_ROOT: Final = Path.home() / "Dev" / "projects" / "SceneLab-video"
# What every finished clip's ``output.contract`` says (the plan's format, checked by ``clip_facts``).
CONTRACT_TEXT: Final = "1280x720, 25 fps constant, H.264 yuv420p, no audio, real time (speed 1.0)"
# U16: a card of verbatim text stays up the longer of this many seconds and characters / rate.
VERBATIM_CARD_MIN_SECONDS: Final = 4.0
VERBATIM_CARD_CHARACTERS_PER_SECOND: Final = 20


# --- time and windows ----------------------------------------------------------------------


def time_to_frame(t: float, first_frame_t_s: float, fps: int = OUT_FPS) -> int:
    """The number of the frame nearest to episode time ``t`` (frame 0 is at ``first_frame_t_s``)."""
    return math.floor((t - first_frame_t_s) * fps + 0.5)


def frame_to_time(frame: int, first_frame_t_s: float, fps: int = OUT_FPS) -> float:
    return first_frame_t_s + frame / fps


def choose_window(
    event_frame: int,
    count: int,
    window_frames: int,
    lead_frames: int,
    first_frame: int = 0,
) -> tuple[int, int]:
    """``(start, end)`` frame numbers (end exclusive) of a window of ``window_frames`` frames with
    the event ``lead_frames`` in, shifted to stay inside the usable frames ``first_frame`` to
    ``count - 1`` (a clip skips the dark warm-up frame 0 of a capture with ``first_frame=1``)."""
    if not first_frame <= event_frame < count:
        raise ValueError(
            f"event frame {event_frame} is outside the usable frames ({first_frame}..{count - 1})"
        )
    if count - first_frame < window_frames:
        raise ValueError(
            f"the usable frames ({count - first_frame}) are shorter than the window"
            f" ({window_frames})"
        )
    start = max(first_frame, min(event_frame - lead_frames, count - window_frames))
    return start, start + window_frames


def window_block(
    *,
    start: int,
    end: int,
    event_frame: int,
    event_t: float,
    first_frame_t_s: float,
    lead_frames: int,
    reason: str,
) -> dict[str, Any]:
    """The ``window`` entry of a segment's provenance: frames, seconds into the recording
    (frame / 25), episode times, the event, and why this window."""
    return {
        "start_frame": start,
        "end_frame": end,
        "frames": end - start,
        "start_s": start / OUT_FPS,
        "end_s": end / OUT_FPS,
        "episode_t_start_s": frame_to_time(start, first_frame_t_s),
        "episode_t_end_s": frame_to_time(end - 1, first_frame_t_s),
        "event_frame": event_frame,
        "event_t_s": event_t,
        "lead_requested_frames": lead_frames,  # the actual lead is smaller where it is clamped
        "speed": 1.0,
        "reason": reason,
    }


def frames_block(entries: Sequence[tuple[str, str]], *, sums_name: str) -> dict[str, Any]:
    """The ``frames_sha256`` entry: count, first and last frame, one hash of all, the list name."""
    return {
        "count": len(entries),
        "first": {"name": entries[0][0], "sha256": entries[0][1]},
        "last": {"name": entries[-1][0], "sha256": entries[-1][1]},
        "manifest_sha256": frames.manifest_sha256(entries),
        "sha256_list": sums_name,
    }


def check_frames_json(
    frames_dir: Path, meta: Mapping[str, Any], **expected: Any
) -> tuple[int, int]:
    """Refuse an episode whose ``frames.json`` does not say what a clip relies on; returns the
    frame size. It must be 25 fps, its ``count`` must be the number of ``frame_<6 digits>.png``
    files on disk, its width and height those of the first frame, and every ``expected`` keyword
    (e.g. ``capability=3, episode="hazard"``) must be equal to its entry."""
    problems = []
    for key, want in expected.items():
        if meta.get(key) != want:
            problems.append(f"{key} {meta.get(key)!r}, not {want!r}")
    if meta.get("fps") != OUT_FPS:
        problems.append(f"fps {meta.get('fps')!r}, not {OUT_FPS}")
    numbers = frame_numbers(frames_dir)
    if meta.get("count") != len(numbers):
        problems.append(f"count {meta.get('count')!r}, but {len(numbers)} frame files on disk")
    size = png_size(Path(frames_dir) / f"frame_{numbers[0]:06d}.png") if numbers else None
    if size is None or (meta.get("width"), meta.get("height")) != size:
        problems.append(
            f"size {meta.get('width')}x{meta.get('height')} in frames.json, {size} on disk"
        )
    if problems:
        raise ValueError(f"{frames_dir}/frames.json: " + "; ".join(problems))
    assert size is not None
    return size


def dig(mapping: Any, *path: str) -> Any:
    """``mapping[path[0]][path[1]]...``; None where a step is missing or is not a mapping."""
    value = mapping
    for key in path:
        if not isinstance(value, Mapping) or key not in value:
            return None
        value = value[key]
    return value


def evenly_spaced_frames(count: int, stills: int, first: int = 0) -> list[int]:
    """``stills`` evenly spaced frame numbers from ``first`` to the last of ``count`` frames, both
    included, without duplicates (750 frames, 8 stills: 0, 107, 214, ... 749; a contact sheet that
    skips the dark warm-up frame passes ``first=1``)."""
    return sorted({round(first + i * (count - 1 - first) / (stills - 1)) for i in range(stills)})


def work_dir(out_root: Path, clip_id: str) -> Path:
    """Where a clip's intermediates go: below its own folder of the out root, so a rebuild into
    another out root never overwrites what a delivered clip's provenance points at."""
    return Path(out_root) / clip_id / "work"


class VerifiedFrames(NamedTuple):
    entries: list[tuple[str, str]]  # (file name, sha256) of every frame, in order
    meta: dict[str, Any]  # the episode's frames.json
    size: tuple[int, int]
    keys: set[str]  # the paths of the sha256 list that cover this episode


def verify_episode_frames(
    frames_dir: Path, listed: Mapping[str, str], prefix: str, *, count: int, **expected: Any
) -> VerifiedFrames:
    """Prove that an episode's frames are the recording's: ``frames.json`` says what a clip relies
    on (``check_frames_json``: ``count`` frames at 25 fps and every ``expected`` keyword), each of
    the ``count`` frames hashes to the sha256 list ``listed`` (``<prefix>/<name>``), and
    ``frames.json`` is the listed one. Raises ValueError naming the first thing that is off. A
    caller with several episodes then checks the whole list with ``check_listed_exactly``."""
    frames_dir = Path(frames_dir)
    meta = json.loads((frames_dir / "frames.json").read_text(encoding="utf-8"))
    size = check_frames_json(frames_dir, meta, count=count, **expected)
    entries = frames.hash_frames(frames_dir, 0, count)
    frames.check_against_sha_list(entries, listed, prefix=prefix)
    index = f"{prefix}/frames.json"
    if listed.get(index) != file_sha256(frames_dir / "frames.json"):
        raise ValueError("frames.json differs from frames.sha256")
    keys = {f"{prefix}/{name}" for name, _ in entries} | {index}
    return VerifiedFrames(entries, meta, size, keys)


def check_listed_exactly(listed: Mapping[str, str], covered: set[str]) -> None:
    """The sha256 list holds exactly the frames and ``frames.json`` files of the verified episodes
    (``covered``, the union of their ``keys``): nothing else is listed."""
    if set(listed) != covered:
        other = sorted(set(listed) ^ covered)[:3]
        raise ValueError(f"frames.sha256 lists other files than the frames: {other}")


def encode_episode(
    frames_dir: Path, out: Path, count: int, *, threads: int | None = None, unity_capture: bool = False
) -> Path:
    """The whole episode (frames 0 to ``count - 1``, real time) as a contract clip at ``out``
    (scaled to 1280x720 if captured smaller: ``encode_frames``). ``unity_capture=True``: the
    frames are a Unity replay capture, so frame 1 is shown in place of the unrendered frame 0
    (``encode_frames``' first-frame rule; the flag and the provenance come from ``video.encode.unity_window``)."""
    return encode_frames(
        frames_dir, out, start_frame=0, end_frame=count, threads=threads, unity_capture=unity_capture
    )


# --- captions and segments -----------------------------------------------------------------


def render_columns_caption(
    columns: Sequence[Sequence[str]],
    out: Path,
    position: str = "bottom",
    footer: str | None = None,
    px: int | None = None,
) -> Path:
    """A 1280x720 caption PNG with one box per column: for a side-by-side clip, the lines of the
    left clip under its tile and those of the right one under its tile
    (``video.overlay.render_overlay_columns``; wraps long lines at spaces, raises when they do not
    fit). A ``footer`` is one line centred under both tiles at the very bottom. ``px`` is the text
    size (default 30 px) for a caption that would otherwise reach up over the tiles; it sizes the
    footer as well."""
    return render_overlay_columns(
        columns, (OUT_WIDTH, OUT_HEIGHT), out, position=position, footer=footer, px=px
    )


def render_labelled_caption(
    label: str, lines: Sequence[str], out: Path, footer: str | None = None
) -> Path:
    """A 1280x720 caption PNG for a full-width clip: ``label`` in a box at the top left and
    ``lines`` in a box at the bottom left, and a ``footer`` line centred at the very bottom
    (``video.overlay.render_overlay_pair``; raises when they do not fit)."""
    return render_overlay_pair([label], list(lines), (OUT_WIDTH, OUT_HEIGHT), out, footer=footer)


def render_caption(lines: Sequence[str], out: Path, position: str = "bottom") -> Path:
    """The caption as a transparent 1280x720 PNG: its box at the bottom left (default) or top left
    (``video.overlay.render_overlay_png``; raises when the text does not fit)."""
    return render_overlay_png(list(lines), (OUT_WIDTH, OUT_HEIGHT), out, position=position)


def captioned_clip(
    frames_dir: Path,
    start_frame: int,
    end_frame: int,
    caption_png: Path,
    plain_out: Path,
    out: Path,
    *,
    threads: int | None = None,
    unity_capture: bool = False,
) -> Path:
    """Frames ``start_frame`` to ``end_frame - 1`` of ``frames_dir`` as ``plain_out`` (scaled to
    1280x720, real time), then the caption PNG burned in as ``out``. ``plain_out`` is the
    uncaptioned intermediate, kept for the caller to place (below ``VIDEO_ROOT/raw``).
    ``unity_capture``: as ``encode_frames`` (the first-frame rule for a window from frame 0)."""
    plain = encode_frames(
        frames_dir, plain_out, start_frame=start_frame, end_frame=end_frame, threads=threads,
        unity_capture=unity_capture,
    )
    return burn_overlay(plain, caption_png, out, threads=threads)


# --- what the finished clip is -------------------------------------------------------------


def clip_facts(path: Path, expected_frames: int) -> dict[str, Any]:
    """The contract facts of a clip (checked, raises if broken or not ``expected_frames`` long)."""
    info = require_contract(path)
    if info.frames != expected_frames:
        raise RuntimeError(f"{path} has {info.frames} frames, expected {expected_frames}")
    return {
        "path": str(path),
        "frames": info.frames,
        "duration_s": info.frames / OUT_FPS,
        "size": [info.width, info.height],
        "fps": info.fps,
        "codec": info.codec,
        "pix_fmt": info.pix_fmt,
        "streams": list(info.streams),
        "bytes": Path(path).stat().st_size,
        "sha256": file_sha256(Path(path)),
    }


def verify_by_decoding(path: Path, expected_frames: int) -> None:
    """Independent of ``probe``: decode the whole file and count its frames."""
    import imageio_ffmpeg

    count, _seconds = imageio_ffmpeg.count_frames_and_secs(str(path))
    if count != expected_frames:
        raise RuntimeError(f"{path} decodes to {count} frames, expected {expected_frames}")


def output_block(clip: Path, expected_frames: int, **extra: Any) -> dict[str, Any]:
    """The ``output`` entry of a clip's provenance: ``clip_facts`` (checked, ``expected_frames``
    long), a full decode that counts the same frames, the contract text, and what the caller adds
    (contact sheet, stills, ...)."""
    verify_by_decoding(clip, expected_frames)
    return {**clip_facts(clip, expected_frames), "contract": CONTRACT_TEXT, **extra}


def verbatim_card_seconds(text: str) -> float:
    """U16: how long a title card of verbatim text stays up: the longer of 4 s and one second per
    20 characters of ``text`` (322 characters: 16.1 s). Whole frames are ``verbatim_card_frames``."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"a verbatim card needs text: {text!r}")
    return max(VERBATIM_CARD_MIN_SECONDS, len(text) / VERBATIM_CARD_CHARACTERS_PER_SECOND)


def verbatim_card_frames(text: str) -> int:
    """The frames of that card, by the rounding ``compose.title_card`` itself uses."""
    return seconds_to_frames(verbatim_card_seconds(text))


def part_offsets(part_frames: Sequence[int]) -> list[int]:
    """Where each part of a concatenation starts: ``[75, 175, 175]`` gives ``[0, 75, 250]``."""
    offsets, total = [], 0
    for count in part_frames:
        offsets.append(total)
        total += count
    return offsets


def _raw_frames(path: Path):
    """The decoded frames of a clip as RGB bytes, one at a time."""
    info = require_contract(path)
    size = info.width * info.height * 3
    command = [
        ffmpeg_exe(),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(Path(path).absolute()),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL) as proc:
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(size)
            if len(chunk) < size:
                break
            yield chunk
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed decoding {path} (exit {proc.returncode})")


def compare_videos(first: Path, second: Path) -> dict[str, Any]:
    """Decode two contract clips and compare them pixel by pixel (RGB, 8 bit).

    ``max_abs_diff`` is the largest difference of any channel of any pixel (0 = every decoded
    frame is identical), ``differing_frames`` how many frames differ at all and
    ``first_differing_frame`` the first of them. Clips of different length are ``comparable:
    false`` (only the common frames are compared).
    """
    from PIL import Image, ImageChops

    info_a, info_b = require_contract(first), require_contract(second)
    size = (info_a.width, info_a.height)
    compared = differing = 0
    first_differing: int | None = None
    max_diff = 0
    frames_a, frames_b = _raw_frames(first), _raw_frames(second)
    for a, b in zip(frames_a, frames_b, strict=False):
        if a != b:
            diff = ImageChops.difference(
                Image.frombytes("RGB", size, a), Image.frombytes("RGB", size, b)
            )
            peak = max(high for _low, high in diff.getextrema())
            max_diff = max(max_diff, peak)
            differing += 1
            first_differing = compared if first_differing is None else first_differing
        compared += 1
    frames_a.close()
    frames_b.close()
    return {
        "comparable": info_a.frames == info_b.frames,
        "frames_first": info_a.frames,
        "frames_second": info_b.frames,
        "compared_frames": compared,
        "differing_frames": differing,
        "first_differing_frame": first_differing,
        "max_abs_diff": max_diff,
        "file_bytes_identical": file_sha256(Path(first)) == file_sha256(Path(second)),
    }


# --- provenance ----------------------------------------------------------------------------


def resource_limits() -> dict[str, Any]:
    """The memory limit of this process's cgroup (``systemd-run -p MemoryMax=...``) and its nice
    value, as far as they can be read; ``None`` for what cannot."""
    limits: dict[str, Any] = {"memory_max": None, "nice": None}
    try:
        limits["nice"] = os.getpriority(os.PRIO_PROCESS, 0)
        for line in Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines():
            _hierarchy, _controllers, path = line.split(":", 2)
            if path and path != "/":
                limits["cgroup"] = path
                limits["memory_max"] = (
                    (Path("/sys/fs/cgroup") / path.lstrip("/") / "memory.max")
                    .read_text(encoding="utf-8")
                    .strip()
                )
                break
    except (OSError, ValueError):
        pass
    return limits


def git_identity(root: Path, *, untracked: bool = True) -> dict[str, Any]:
    """Which code a worktree holds: ``repo`` (its path), ``remote_url`` (``remote.origin.url``),
    ``branch``, ``commit``, ``describe`` and ``dirty`` (tracked files changed; with ``untracked``,
    which counts, also files git does not know).

    Fails closed (R23): ``replay_common.GitError`` when git gives no commit, no branch or no remote
    url, or when it cannot say whether the tree is clean (a failing ``git status`` is not "clean").
    A provenance that names none of these does not say which code made a clip. The message starts
    ``git gave no <what> for <root>`` and then carries git's own words (translated with the
    locale: match on ours).
    """
    root = Path(root)

    def need(what: str, *args: str) -> str:
        try:
            value = replay_common.run_git(root, *args)
        except replay_common.GitError as exc:
            raise replay_common.GitError(f"git gave no {what} for {root}: {exc}") from exc
        if not value:
            raise replay_common.GitError(f"git gave no {what} for {root}")
        return str(value)

    commit = need("commit", "rev-parse", "HEAD")
    branch = need("branch", "rev-parse", "--abbrev-ref", "HEAD")
    remote = need("remote url", "config", "--get", "remote.origin.url")
    describe = need("description", "describe", "--tags", "--always")
    status = replay_common.run_git(
        root, "status", "--porcelain", *([] if untracked else ["--untracked-files=no"])
    )
    return {
        "repo": str(root),
        "remote_url": remote,
        "branch": branch,
        "commit": commit,
        "describe": describe,
        "dirty": bool(status),
    }


def tool_info(root: Path, command: Sequence[str], script: str) -> dict[str, Any]:
    """Which code made a clip: this clone's remote, branch, commit, whether the tree was clean
    (untracked files count), the command line and the resource limits it ran under
    (``git_identity``, so it fails closed)."""
    identity = git_identity(Path(root))
    return {
        "repo": identity["remote_url"],
        "path": identity["repo"],
        "branch": identity["branch"],
        "commit": identity["commit"],
        "dirty": identity["dirty"],
        "script": script,
        "command": list(command),
        "limits": resource_limits(),
    }


def read_git_json(root: Path, ref: str, path: str) -> tuple[Any, dict[str, Any]]:
    """A JSON file as it is at a git ref (``git show ref:path``) and where it came from: ref,
    commit, path, sha256 of the bytes. A missing ref or path raises ``GitError`` with git's
    message."""
    raw = replay_common.run_git(Path(root), "show", f"{ref}:{path}", binary=True)
    info = {
        "ref": ref,
        "commit": replay_common.run_git(Path(root), "rev-parse", ref),
        "path": path,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    return json.loads(raw), info


def file_record(path: Path) -> dict[str, Any]:
    """``path``, ``sha256`` and ``bytes`` of a file (the evidence a window was chosen from, a job,
    a record)."""
    path = Path(path)
    return {"path": str(path), "sha256": file_sha256(path), "bytes": path.stat().st_size}


def provenance_document(
    *,
    clip_id: str,
    tier: int,
    rq: str,
    tool: Mapping[str, Any],
    output: Mapping[str, Any],
    on_screen_text: Mapping[str, Any],
    window_rule: Mapping[str, Any],
    sources: Mapping[str, Any],
    segments: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The provenance document of a clip (``isarc27-video-clip/v1``), with the time it was made."""
    return {
        "schema": SCHEMA,
        "clip_id": clip_id,
        "tier": tier,
        "rq": rq,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool": dict(tool),
        "output": dict(output),
        "on_screen_text": dict(on_screen_text),
        "window_rule": dict(window_rule),
        "sources": dict(sources),
        "segments": [dict(s) for s in segments],
    }


def write_provenance(path: Path, document: Mapping[str, Any]) -> Path:
    """Write the document as JSON (``replay_common.write_json``; below ``VIDEO_ROOT`` only)."""
    replay_common.write_json(Path(path), document)
    return Path(path)


# --- source preservation -------------------------------------------------------------------


def write_sha256_list(path: Path, entries: Sequence[tuple[str, str]], *, prefix: str) -> Path:
    """A ``sha256sum`` list of the frames a segment used (``sha256sum -c`` checks it)."""
    preflight.check_output_path(path)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(sha256sum_text(entries, prefix=prefix), encoding="utf-8")
    return Path(path)


def _require_verified(report: dict[str, Any], what: str) -> dict[str, Any]:
    if not report["verified"]:
        raise RuntimeError(f"the copy of {what} does not verify: {report['problems'][:3]}")
    return report


def preserve_frames(src: Path, dest: Path, sums: Path) -> dict[str, Any]:
    """A sha256-verified copy of a whole episode directory (frames and ``frames.json``) below
    ``VIDEO_ROOT``; the source (read-only, e.g. under ``/data``) is never touched. Raises
    ``RuntimeError`` if any file does not verify."""
    return _require_verified(frames.copy_frames(src, dest, sums), str(src))


def preserve_files(files: Mapping[str, Path], dest: Path, sums: Path) -> dict[str, Any]:
    """The same for named files (the evidence a window was chosen from)."""
    return _require_verified(
        frames.copy_files(files, dest, sums), f"{len(files)} file(s) for {dest}"
    )


# --- a replay's recording ------------------------------------------------------------------

REPLAY_SCHEMA: Final = "isarc27-video-replay/v1"
# the capture size the clips want; a smaller one needs a recorded reason (R25, U6)
CAPTURE_SIZE: Final = (OUT_WIDTH, OUT_HEIGHT)
# px; verbatim card text is wrapped narrower than the 1252 px a title card allows
CARD_TEXT_WIDTH: Final = 1080


def check_capture_size(
    capture: Mapping[str, Any],
    attempts: Sequence[Mapping[str, Any]],
    wanted: tuple[int, int] = CAPTURE_SIZE,
    out_size: tuple[int, int] = (OUT_WIDTH, OUT_HEIGHT),
) -> list[str]:
    """What is wrong with a replay's ``frames_capture`` (empty: nothing). A capture of the wanted
    size needs nothing more. A smaller one (R25) needs a recorded reason, the size to upscale to,
    and exactly one earlier attempt at the wanted size whose PlayMode failures are all Unity Test
    Framework timeouts. ``attempts`` come from ``recording_attempts`` (an R42 cell's launches
    before the accepted one, else the ``<name>.attempt*`` directories), the source the
    provenance's ``earlier_attempts`` records as well."""
    size = tuple(capture.get("size") or ())
    if size == tuple(wanted):
        return []
    problems = []
    if not str(capture.get("size_reason") or "").strip():
        problems.append(f"capture size {size} with no reason")
    if capture.get("upscale_to") != list(out_size):
        problems.append("no upscale recorded for a small capture")
    timed_out = [
        a
        for a in attempts
        if a.get("frames_capture_size") == list(wanted)
        and playmode_timeouts_only(a.get("playmode_failures"))
    ]
    if len(attempts) != 1 or len(timed_out) != 1:
        problems.append(
            f"a capture of {size} needs exactly one earlier {tuple(wanted)} attempt whose PlayMode"
            f" failures are all timeouts (found {len(attempts)} attempt(s), {len(timed_out)} of"
            " that kind)"
        )
    return problems


def refuse_diagnostic(replay: Mapping[str, Any]) -> list[str]:
    """A problem (as a one-item list) when a ``replay.json`` is a diagnostic recording: made with
    ``replay_v3 --no-frames`` (``capture: "none"`` or ``purpose: "diagnostic"``). No clip takes
    its pictures or its verification from such a run; empty for any other replay."""
    if replay.get("capture") == "none" or replay.get("purpose") == "diagnostic":
        return ["a diagnostic replay (--no-frames, no capture) is never a clip's source"]
    return []


def check_replay_run(
    replay: Mapping[str, Any],
    *,
    worktree_commit: str,
    attempts: Sequence[Mapping[str, Any]],
    wanted_size: tuple[int, int] = CAPTURE_SIZE,
    out_size: tuple[int, int] = (OUT_WIDTH, OUT_HEIGHT),
    fps: int = OUT_FPS,
) -> list[str]:
    """What is wrong with a ``replay.json`` as a run to use in a clip, whatever cell it is of
    (empty: nothing): not a diagnostic ``--no-frames`` run (``refuse_diagnostic``), the schema,
    exit 0, matching verdicts, no infrastructure error or post-run
    problem, the worktree at ``worktree_commit`` and clean, passing setup checks, a job that
    differs from the counted one only in ``demo_frames`` and ``summary_path``, frames ok at ``fps``
    and sha256-verified on the move, and the capture size (``check_capture_size``). ``fps`` is the
    clips' 25 unless the caller asks for another capture rate (V3a: the blind-review frames are 10 fps
    and no clip is made from them, so every clip builder keeps the default and refuses such a
    recording). The cell's own checks (which execution, which verdicts) are the caller's."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    problems += refuse_diagnostic(replay)
    need(replay.get("schema") == REPLAY_SCHEMA, f"schema {replay.get('schema')!r}")
    need(replay.get("exit_code") == 0, f"exit_code {replay.get('exit_code')!r}, not 0")
    need(replay.get("match") is True, f"match {replay.get('match')!r}, not true")
    need(replay.get("infra_error") is None, f"infra_error {replay.get('infra_error')!r}")
    need(
        not replay.get("post_run_problems"),
        f"post_run_problems {replay.get('post_run_problems')!r}",
    )
    need(
        dig(replay, "worktree", "commit") == worktree_commit,
        f"worktree {dig(replay, 'worktree', 'commit')!r}",
    )
    need(dig(replay, "worktree", "dirty") is False, "the replay's worktree was not clean")
    need(dig(replay, "setup_checks", "failures") == [], "the worktree's setup checks failed")
    need(
        dig(replay, "setup_checks", "stored_demo_factor") is None,
        "the setup checks scaled a stored demo job's timeout (a no-capture replay of a demo job)",
    )
    need(
        dig(replay, "jobs", "diff_keys") == ["demo_frames", "summary_path"],
        f"the replayed job differs from the counted job in {dig(replay, 'jobs', 'diff_keys')!r}",
    )
    need(dig(replay, "frames", "ok") is True, f"frames: {dig(replay, 'frames', 'problems')!r}")
    capture = replay.get("frames_capture") or {}
    need(capture.get("fps") == fps, f"capture fps {capture.get('fps')!r}")
    need(
        dig(capture, "staging", "verified") is True,
        "the frames were not sha256-verified on the move",
    )
    problems += check_capture_size(capture, attempts, wanted_size, out_size)
    return problems


@dataclass(frozen=True)
class Episode:
    name: str
    directory: Path
    entries: list[tuple[str, str]]  # (name, sha256) of every frame, verified against frames.sha256
    meta: Mapping[str, Any]  # its frames.json
    size: tuple[int, int]


def load_episode(
    name: str,
    directory: Path,
    listed: Mapping[str, str],
    *,
    count: int,
    size: tuple[int, int],
    **expected: Any,
) -> tuple[Episode, set[str]]:
    """One episode of a recording, verified against the recording's ``frames.sha256``
    (``verify_episode_frames``, with the ``expected`` frames.json entries) and as large as the
    replay says; with the list keys it covers."""
    verified = verify_episode_frames(
        directory, listed, f"frames/{name}", count=count, episode=name, **expected
    )
    if verified.size != size:
        raise ValueError(
            f"frames are {verified.size[0]}x{verified.size[1]}, the replay says {size[0]}x{size[1]}"
        )
    return Episode(name, directory, verified.entries, verified.meta, size), verified.keys


def playmode_timeouts_only(failures: Sequence[Mapping[str, Any]] | None) -> bool:
    """Whether a launch's PlayMode failures (``playmode_failures``) are all Unity Test Framework
    per-test timeouts, and there is at least one: the finding R25/U6 needs of the earlier full-size
    launch (``check_capture_size``), and what an attempt's provenance records."""
    return bool(failures) and all("Timeout value" in str(f.get("message", "")) for f in failures or ())


def playmode_failures(evidence: Path) -> list[dict[str, Any]]:
    """The failed test cases of a suite's ``playmode-results.xml`` (name, duration in seconds and
    the failure message, e.g. Unity Test Framework's per-test timeout); empty when there is none
    or the file cannot be read."""
    try:
        root = ET.parse(Path(evidence) / "playmode-results.xml").getroot()
    except (OSError, ET.ParseError):
        return []
    failed = []
    for case in root.iter("test-case"):
        if case.get("result") == "Failed":
            message = case.findtext("failure/message")
            failed.append(
                {
                    "name": case.get("fullname"),
                    "duration_s": float(case.get("duration") or 0),
                    "message": (message or "").strip(),
                }
            )
    return failed


def _attempt_entry(path: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """What an earlier attempt's (or launch's) replay.json said and why it failed."""
    try:
        replay = json.loads((Path(path) / "replay.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {**entry, "unreadable": f"{type(exc).__name__}: {exc}"}
    failures = playmode_failures(Path(path) / "evidence")
    return {
        **entry,
        "replay_json": file_record(Path(path) / "replay.json"),
        "exit_code": replay.get("exit_code"),
        "match": replay.get("match"),
        "replayed_verdict": replay.get("replayed_verdict"),
        "suite_returncode": dig(replay, "suite", "returncode"),
        "suite_seconds": dig(replay, "suite", "seconds"),
        "frames_capture_size": dig(replay, "frames_capture", "size"),
        "frames_problems": dig(replay, "frames", "problems"),
        "frames_per_episode": {
            name: ep.get("files") for name, ep in (dig(replay, "frames", "episodes") or {}).items()
        },
        "playmode_failures": failures,
        "playmode_timeouts_only": playmode_timeouts_only(failures),
    }


def earlier_attempts(directory: Path) -> list[dict[str, Any]]:
    """The recording's own earlier attempts, kept beside it as ``<name>.attempt*`` (a launch that
    exited non-zero is renamed, never deleted): what each one's replay.json said and why it
    failed."""
    return [
        # the attempt's own replay.json still names the original directory in its frames paths
        _attempt_entry(path, {"directory": str(path), "renamed_from": str(directory)})
        for path in sorted(Path(directory).parent.glob(f"{Path(directory).name}.attempt*"))
    ]


# --- R42: up to five launches per execution, the first matching one accepted -----------------

LAUNCHES_SCHEMA: Final = replay_launches.SCHEMA
MAX_LAUNCHES: Final = replay_launches.MAX_LAUNCHES


LAUNCH_TIME_KEYS: Final = ("started_at", "ended_at")


def _launch_times(row: Mapping[str, Any]) -> tuple[dict[str, datetime], list[str]]:
    """The ``started_at`` / ``ended_at`` of a launch row that parse as ISO 8601 with a UTC offset, and
    a problem for each one that is there and does not."""
    problems: list[str] = []
    times: dict[str, datetime] = {}
    for key in LAUNCH_TIME_KEYS:
        if key not in row:
            continue
        try:
            moment = datetime.fromisoformat(row[key])
        except (TypeError, ValueError):
            moment = None
        if moment is None or moment.utcoffset() is None:
            problems.append(f"launch {row.get('launch')!r}: {key} {row[key]!r} is not an ISO 8601 time with an offset")
        else:
            times[key] = moment
    return times, problems


def launch_time_problems(row: Mapping[str, Any]) -> list[str]:
    """What is wrong with a launch row's ``started_at`` / ``ended_at`` (V3a), which are optional: a row
    of an older cell has neither and is fine. A field that is there must be ISO 8601 with a UTC offset
    (a problem: ``check_launches``, so ``read_launches``, refuses the cell). The order of the two is
    only a warning (``launch_time_warnings``): the times are information, and a wall clock stepped back
    during a launch must not make a recording unreadable."""
    return _launch_times(row)[1]


def launch_time_warnings(row: Mapping[str, Any]) -> list[str]:
    """A launch row whose ``ended_at`` is before its ``started_at`` (both parseable): one warning, never a
    problem. ``launches_block`` records it in the provenance as ``launch_time_warnings``."""
    times, _ = _launch_times(row)
    if len(times) == 2 and times["ended_at"] < times["started_at"]:
        return [f"launch {row.get('launch')!r}: ended_at {row['ended_at']} is before started_at {row['started_at']}"]
    return []


def check_launches(summary: Mapping[str, Any]) -> list[str]:
    """What is wrong with a cell's ``launches.json`` (``video.replay_launches``) as the record of
    an accepted recording (empty: nothing): at most ``MAX_LAUNCHES`` launches numbered 1..n, the
    accepted one the last and the first whose verdict matched (exit 0, match true), exit 0; each
    row's ``started_at`` / ``ended_at`` if it has them, in ISO 8601 with an offset
    (``launch_time_problems``: older cells have none; their order is a warning, not a problem)."""
    problems: list[str] = []
    rows = summary.get("launches")
    if summary.get("schema") != LAUNCHES_SCHEMA:
        problems.append(f"launches.json schema {summary.get('schema')!r}")
    if not isinstance(rows, list) or not rows:
        return problems + ["launches.json lists no launch"]
    numbers = [row.get("launch") for row in rows]
    if numbers != list(range(1, len(rows) + 1)):
        problems.append(f"launches numbered {numbers}, not 1..{len(rows)}")
    max_launches = summary.get("max_launches")
    if (
        len(rows) > MAX_LAUNCHES
        or not isinstance(max_launches, int)
        or isinstance(max_launches, bool)
        or not 1 <= max_launches <= MAX_LAUNCHES
    ):
        problems.append(f"{len(rows)} launches of max {summary.get('max_launches')!r}: R42 allows {MAX_LAUNCHES}")
    if summary.get("launches_used") != len(rows):
        problems.append(f"launches_used {summary.get('launches_used')!r}, {len(rows)} listed")
    for row in rows:
        problems += launch_time_problems(row)
    matched = [row.get("launch") for row in rows if row.get("exit") == 0 and row.get("match") is True]
    if summary.get("accepted_launch") != len(rows) or matched != [len(rows)]:
        problems.append(
            f"accepted launch {summary.get('accepted_launch')!r}, matching launches {matched}: the"
            " accepted launch must be the last and the only matching one (first match)"
        )
    if summary.get("exit_code") != 0:
        problems.append(f"launches.json exit_code {summary.get('exit_code')!r}, not 0")
    return problems


def check_launch_files(cell_dir: Path, summary: Mapping[str, Any]) -> list[str]:
    """Every row of launches.json against its ``launch-<k>/replay.json`` on disk: the directories
    are exactly the rows, and each replay.json says the row's exit code and match."""
    cell_dir = Path(cell_dir)
    rows = summary.get("launches") or []
    problems = []
    dirs = sorted(p.name for p in cell_dir.glob("launch-*"))
    if dirs != sorted(f"launch-{row.get('launch')}" for row in rows):
        problems.append(f"the launch directories {dirs} are not the rows of launches.json")
    for row in rows:
        path = cell_dir / f"launch-{row.get('launch')}" / "replay.json"
        try:
            replay = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if row.get("exit") == 0:
                problems.append(f"{path} is missing or unreadable for an accepted launch")
            continue
        if replay.get("match") != row.get("match") or replay.get("exit_code") != row.get("replay_exit_code", replay.get("exit_code")):
            problems.append(f"{path} says exit {replay.get('exit_code')!r} match {replay.get('match')!r}, launches.json another")
        if row.get("exit") == 0 and replay.get("exit_code") != 0:
            problems.append(f"launch {row.get('launch')} exited 0 but its replay.json says {replay.get('exit_code')!r}")
    return problems


def check_redress(replay: Mapping[str, Any], expected: Mapping[str, Any] | None) -> list[str]:
    """The replay ran with the expected redress (``video.redress.provenance_block``: format,
    manifest, base, patches with sha256 and result trees, HEAD, final tree, templates), or with none
    when none is expected (the archived build)."""
    have = replay.get("redress")
    if expected is None:
        return [] if have is None else [f"the replay is redressed ({dig(have, 'version')}), none expected"]
    if have is None:
        return ["the replay has no redress record, one is expected"]
    keys = ("version", "target", "format", "manifest_sha256", "base", "patches", "head", "final_tree", "template_sha256")
    return [f"redress.{k} differs from the apply record's" for k in keys if have.get(k) != expected.get(k)]


def launch_attempts(cell_dir: Path, accepted: int) -> list[dict[str, Any]]:
    """The launches before the accepted one, as ``earlier_attempts`` describes an attempt (for
    ``check_capture_size``: a smaller capture needs one earlier timed-out launch at full size)."""
    return [
        _attempt_entry(Path(cell_dir) / f"launch-{k}", {"directory": str(Path(cell_dir) / f"launch-{k}"), "launch": k})
        for k in range(1, accepted)
    ]  # fmt: skip


def recording_attempts(
    directory: Path, cell_dir: Path | None = None, launches: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """The earlier attempts of a recording: what ``check_capture_size`` reads for R25/U6 and what
    the provenance records (``replay_blocks``' ``earlier_attempts``), from this one function. For
    an R42 cell (``cell_dir`` and its ``launches.json``) the launches before the accepted one
    (``launch_attempts``); for a recording read without launches, the ``<name>.attempt*``
    directories beside ``directory`` (``earlier_attempts``)."""
    if cell_dir is not None and launches is not None:
        return launch_attempts(cell_dir, int(launches["accepted_launch"]))
    return earlier_attempts(directory)


def read_launches(cell_dir: Path) -> tuple[dict[str, Any], Path]:
    """R42: a cell's ``launches.json`` and the directory of its accepted launch. ValueError with
    every problem (``check_launches``, ``check_launch_files``) when the cell is not an accepted
    recording."""
    cell_dir = Path(cell_dir)
    try:
        summary = json.loads((cell_dir / "launches.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"no launches.json in {cell_dir}: {exc}") from exc
    if not isinstance(summary, dict):
        raise ValueError(f"{cell_dir / 'launches.json'} is not a JSON object")
    problems = check_launches(summary)
    if not problems:
        problems = check_launch_files(cell_dir, summary)
    if problems:
        raise ValueError(f"{cell_dir / 'launches.json'}: " + "; ".join(problems))
    return summary, cell_dir / f"launch-{int(summary['accepted_launch'])}"


SHARED_RECORDING_RULE: Final = (
    "R-V55: one recording per execution; a clip that shows an execution another clip shows reads"
    " that clip's accepted launch (same frames) through a link to its cell directory"
)


def shared_recording(cell_dir: Path) -> dict[str, Any]:
    """Where a cell directory really is (R-V55). A cell that is itself a symbolic link to another
    clip's cell is the same recording: ``same_recording_as`` names the real directory (None when
    the cell is its own, also when only a directory above it is a link, e.g. a raw root reached
    through one)."""
    cell_dir = Path(cell_dir)
    real = os.path.realpath(cell_dir)
    shared = cell_dir.is_symlink()
    return {"cell_dir": str(cell_dir), "realpath": real, "same_recording_as": real if shared else None,
            "rule": SHARED_RECORDING_RULE if shared else None}  # fmt: skip


LAUNCHES_ACCEPTANCE: Final = "R42: up to 5 launches, the first whose verdict equals the stored one"


def launches_block(cell_dir: Path, launches: Mapping[str, Any], launch_dir: Path) -> dict[str, Any]:
    """What a clip's provenance says of an R42 cell read with ``read_launches``: where the cell
    really is (``shared_recording``, R-V55), its ``launches.json`` (sha256), every launch's row
    (verdict, differing predicates, telemetry comparison), how many were used, the accepted one and
    its directory, and ``launch_time_warnings`` only when a row's ``ended_at`` is before its
    ``started_at`` (so the block of every older cell is unchanged). One block for every builder and
    ``render_sources``."""
    cell_dir = Path(cell_dir)
    rows = launches.get("launches")
    warnings = [w for row in rows or [] if isinstance(row, Mapping) for w in launch_time_warnings(row)]
    return {**shared_recording(cell_dir), "launches_json": file_record(cell_dir / "launches.json"),
            "launches": rows, "launches_used": launches.get("launches_used"),
            "accepted_launch": launches.get("accepted_launch"), "acceptance": LAUNCHES_ACCEPTANCE,
            "launch_dir": str(launch_dir),
            **({"launch_time_warnings": warnings} if warnings else {})}  # fmt: skip


def redress_expectation(record_path: str | os.PathLike[str] | None, target: str) -> tuple[dict[str, Any] | None, str | None]:
    """What every ``replay.json`` of a clip must say of the redress (``video.redress.provenance_block``
    of the apply record at ``record_path``) and the worktree HEAD the recordings ran at; (None, None)
    without an apply record (the archived build). ValueError (``video.redress.RedressRefused``) for
    an unreadable record, one of another target, one that names no head, or one with a malformed
    field (e.g. ``manifest`` or a patch that is not a mapping: V12b-2 N1, never a traceback)."""
    if record_path is None:
        return None, None
    from video import redress

    path = Path(record_path)
    record = redress.load_record(path)  # a JSON object of the apply schema, or RedressRefused
    if record.get("target") != target:
        raise redress.RedressRefused(f"{path} is an apply record for {record.get('target')!r}, not {target}")
    head = record.get("head")
    if not isinstance(head, str) or not head:
        raise redress.RedressRefused(f"{path} names no head commit")
    return redress.provenance_block(record, path), head  # a malformed field: RedressRefused (its guard)


def episode_block(
    ep: Episode,
    *,
    sums: Path,
    capture: Mapping[str, Any],
    out_size: tuple[int, int] = (OUT_WIDTH, OUT_HEIGHT),
) -> dict[str, Any]:
    """The provenance of one episode's frames: ``frames_block``, directory, size, its
    ``frames.json``, the recording's sha256 list and whether (and why) it was scaled."""
    scaled = ep.size != tuple(out_size)
    return {
        **frames_block(ep.entries, sums_name=str(sums)),
        "dir": str(ep.directory),
        "size": list(ep.size),
        "fps": OUT_FPS,
        "frames_json": dict(ep.meta),
        "sha256_list_file": file_record(sums),
        "size_note": (
            f"captured at {ep.size[0]}x{ep.size[1]}; scaled to {out_size[0]}x{out_size[1]} with"
            f" lanczos by video.encode.encode_frames. Reason for the small capture:"
            f" {capture.get('size_reason')}"
            if scaled
            else f"captured at {ep.size[0]}x{ep.size[1]}, the clip's size: no scaling"
        ),
    }


def replay_blocks(
    replay: Mapping[str, Any],
    directory: Path,
    *,
    cell_dir: Path | None = None,
    launches: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """What a clip's provenance says of one recording's replay, whatever the cell: the verdict
    comparison (exit code, match, stored and replayed verdicts, differing metrics, setup checks),
    earlier attempts (``recording_attempts``: for an R42 cell, given ``cell_dir`` and its
    ``launches``, the launches before the accepted one, each with its capture size, PlayMode
    failures and ``playmode_timeouts_only``: the grounds of an R25/U6 small capture), the replay
    and job files with their sha256, the tool, worktree, suite (timing, lock), calendar row and
    capture."""
    directory = Path(directory)
    return {
        "verdict_comparison": {
            "exit_code": replay["exit_code"],
            "match": replay["match"],
            "stored_verdict": replay["stored_verdict"],
            "replayed_verdict": replay["replayed_verdict"],
            "perturbation_identical": replay.get("perturbation_identical"),
            "metrics_differing": replay.get("metrics_differing"),
            "diff_keys": dig(replay, "jobs", "diff_keys"),
            "setup_checks": replay.get("setup_checks"),
        },
        "earlier_attempts": recording_attempts(directory, cell_dir, launches),
        "replay_json": file_record(directory / "replay.json"),
        "job_json": file_record(directory / "evidence" / "job.json"),
        "replay_tool": replay["tool"],
        "replay_worktree": replay["worktree"],
        "suite": {
            k: replay["suite"].get(k)
            for k in (
                "returncode",
                "seconds",
                "lock_lane",
                "lock_purpose",
                "lock_waited_s",
                "queued_at",
                "acquired_at",
                "ended_at",
            )
        },
        "calendar": replay.get("calendar"),
        "frames_capture": replay["frames_capture"],
    }


# --- verbatim cards ------------------------------------------------------------------------


class UnapprovedText(ValueError):
    """Lines about to be burned on screen that are not, word for word, the approved text."""


def require_approved_lines(
    lines: Sequence[str], approved: Sequence[str], decision: str
) -> list[str]:
    """The burn guard: ``lines`` (every line about to be burned, in order) must equal ``approved``
    exactly, the text the user approved under ``decision`` and typed as a constant in the clip
    script. Raises ``UnapprovedText`` naming the first line that differs; returns the lines."""
    lines, approved = list(lines), list(approved)
    if not approved or not all(isinstance(line, str) for line in approved):
        raise UnapprovedText(f"no approved text for {decision}")
    if lines == approved:
        return lines
    if len(lines) != len(approved):
        detail = f"{len(lines)} lines, {len(approved)} approved"
    else:
        index = next(i for i, (a, b) in enumerate(zip(lines, approved, strict=True)) if a != b)
        detail = f"line {index} is {lines[index]!r}, approved {approved[index]!r}"
    raise UnapprovedText(f"the text to burn is not the text approved as {decision}: {detail}")


def wrap_card_paragraphs(
    paragraphs: Sequence[str], width_px: int = CARD_TEXT_WIDTH
) -> list[str]:
    """The lines of a card of verbatim text: each paragraph wrapped at spaces to ``width_px`` at the
    card's text size (``overlay.wrap_text``), in order. Every word is kept: a paragraph whose
    wrapped lines do not join back to it raises ValueError, as does a word wider than the card."""
    lines: list[str] = []
    for paragraph in paragraphs:
        wrapped = wrap_text(paragraph, width_px, CARD_PX)
        if " ".join(wrapped) != paragraph:
            raise ValueError(f"the wrapped text is not the paragraph word for word: {paragraph!r}")
        lines += wrapped
    return lines


def spaced_card_lines(paragraphs: Sequence[str], width_px: int = CARD_TEXT_WIDTH) -> list[str]:
    """The lines of a card of verbatim paragraphs: each wrapped at spaces
    (``wrap_card_paragraphs``, every word kept), with a blank line between paragraphs."""
    lines: list[str] = []
    for i, paragraph in enumerate(paragraphs):
        if i:
            lines.append("")
        lines += wrap_card_paragraphs([paragraph], width_px)
    return lines
