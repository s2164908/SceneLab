"""Frames to MP4, and the ffmpeg plumbing ``video.compose`` shares.

Output contract, for every clip this lane writes (here and in ``video.compose``): 1280x720, 25 fps
constant frame rate, H.264 (libx264) in an MP4 with ``+faststart``, yuv420p tagged limited-range
BT.709, square pixels, one video stream (no audio, no metadata). ``require_contract`` checks a
clip against it; ``run_ffmpeg`` checks every file it writes.

* ``encode_frames``: a ``frame_<6 digits>.png`` sequence (as Unity writes it) to a contract clip,
  scaled to 1280x720 when smaller (3.1 demo frames are 960x540), with an optional frame window.
* ``frames_input`` / ``unity_window``: the first-frame rule (V11d), applied only where the
  caller states the frames are a Unity capture (``unity_window`` gives the encode's opt-in and the
  provenance's ``first_frame_rule`` from one statement): a window from the episode's first frame shows
  frame 1 in its place (Unity's first captured frame is not rendered), same length and timing.
* ``probe``: what ``ffmpeg -i`` reports about a file (imageio-ffmpeg bundles no ffprobe).
* ``run_ffmpeg``: one ffmpeg run that writes a clip atomically (see its docstring).

No function here changes the playing speed: frames are 1:1 with output frames, so a clip cannot be
sped up (or slowed down) without the picture saying so. A speed option, if one is ever added, must
require the on-screen speed label in the same call.
"""

import json
import os
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NamedTuple

import imageio_ffmpeg

from video.frames import FRAME_FPS, FRAME_SIZE, frame_numbers, png_size
from video.preflight import check_output_path

OUT_WIDTH, OUT_HEIGHT = FRAME_SIZE
OUT_FPS: Final = FRAME_FPS
DEFAULT_CRF: Final = 14

# Filter fragments (see run_ffmpeg). The scaler converts RGB to limited-range BT.709 itself
# (``format=yuv420p`` right behind it makes it the converting filter); ``setparams`` writes the
# tags into the frames, which is what the encoder and muxer read in this ffmpeg.
CONTRACT_TAGS: Final = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
FINISH_FILTER: Final = f"format=yuv420p,{CONTRACT_TAGS},setsar=1"
RGB_TO_CONTRACT: Final = (
    f"scale={OUT_WIDTH}:{OUT_HEIGHT}:flags=lanczos:out_color_matrix=bt709:out_range=tv,"
    f"{FINISH_FILTER}"
)

_DURATION = re.compile(r"Duration: (\d+):(\d{2}):(\d{2}(?:\.\d+)?),")
_STREAM = re.compile(r"^\s*Stream #\d+:\d+.*?: (Video|Audio|Subtitle|Data|Attachment): ", re.M)
_VIDEO = re.compile(
    r"Video: (?P<codec>\w+)[^\n]*?, (?P<pix_fmt>[a-z][a-z0-9]*)(?:\((?P<tags>[^)]*)\))?,"
    r" (?P<width>\d+)x(?P<height>\d+)[^\n]*?, (?P<fps>[\d.]+) fps, (?P<tbr>[\d.]+k?) tbr"
)


@dataclass(frozen=True)
class VideoInfo:
    """What ``ffmpeg -i`` says about a file. ``duration`` has the centisecond precision it prints."""

    codec: str
    pix_fmt: str
    tags: tuple[str, ...]  # the parenthesis behind the pixel format: range, matrix, scan
    width: int
    height: int
    fps: float
    tbr: float  # equal to fps for a constant-frame-rate file
    duration: float
    streams: tuple[str, ...]  # the kind of every stream, e.g. ("Video",)

    @property
    def frames(self) -> int:
        """The duration in frames of the contract's 25 fps (exact for a contract clip)."""
        return round(self.duration * OUT_FPS)


def ffmpeg_exe() -> str:
    """The bundled ffmpeg (n9.0.2 with libx264 in this lane's venv)."""
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe(path: "str | os.PathLike[str]") -> VideoInfo:
    """Read a video file's properties from ``ffmpeg -i``. Raises ValueError if it is not a video."""
    run = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(Path(path).absolute())],
        capture_output=True,
        text=True,
        errors="replace",
        stdin=subprocess.DEVNULL,
        check=False,  # without an output file ffmpeg always exits 1 after printing what it read
    )
    text = run.stderr
    duration, video = _DURATION.search(text), _VIDEO.search(text)
    if duration is None or video is None:
        last = text.strip().splitlines()[-1] if text.strip() else "no output"
        raise ValueError(f"cannot read video info from {path}: {last}")
    hours, minutes, seconds = duration.groups()
    tbr = video["tbr"]
    return VideoInfo(
        codec=video["codec"],
        pix_fmt=video["pix_fmt"],
        tags=tuple(part.strip() for part in (video["tags"] or "").split(",") if part.strip()),
        width=int(video["width"]),
        height=int(video["height"]),
        fps=float(video["fps"]),
        tbr=float(tbr[:-1]) * 1000 if tbr.endswith("k") else float(tbr),
        duration=int(hours) * 3600 + int(minutes) * 60 + float(seconds),
        streams=tuple(_STREAM.findall(text)),
    )


def require_contract(path: "str | os.PathLike[str]") -> VideoInfo:
    """``probe`` a clip and raise ValueError naming everything that breaks the output contract."""
    info = probe(path)
    problems = []
    if info.codec != "h264":
        problems.append(f"codec {info.codec}, not h264")
    if info.pix_fmt != "yuv420p":
        problems.append(f"pixel format {info.pix_fmt}, not yuv420p")
    if (info.width, info.height) != (OUT_WIDTH, OUT_HEIGHT):
        problems.append(f"size {info.width}x{info.height}, not {OUT_WIDTH}x{OUT_HEIGHT}")
    if info.fps != OUT_FPS or info.tbr != OUT_FPS:
        problems.append(f"fps {info.fps} (tbr {info.tbr}), not constant {OUT_FPS}")
    if info.streams != ("Video",):
        problems.append(f"streams {list(info.streams)}, not one video stream")
    if problems:
        raise ValueError(f"{path} breaks the output contract: " + "; ".join(problems))
    return info


def _check_threads(threads: object) -> None:
    if threads is not None and (
        isinstance(threads, bool) or not isinstance(threads, int) or threads < 1
    ):
        raise ValueError(f"threads must be a positive integer or None: {threads!r}")


def _check_crf(crf: object) -> None:
    if isinstance(crf, bool) or not isinstance(crf, int) or not 0 <= crf <= 51:
        raise ValueError(f"crf must be an integer from 0 to 51: {crf!r}")


def run_ffmpeg(
    args: Sequence[str],
    out: "str | os.PathLike[str]",
    *,
    frames: int,
    crf: int = DEFAULT_CRF,
    threads: "int | None" = None,
) -> Path:
    """Run ffmpeg on ``args`` (inputs, filters, mapping) and write the contract clip ``out``.

    The output options are fixed here: libx264 at ``crf``, yuv420p, 25 fps constant, no audio, no
    metadata, bit-exact flags, ``+faststart``. ``-xerror`` makes a frame that cannot be decoded fail
    the run (otherwise ffmpeg carries on and, at constant frame rate, quietly repeats the previous
    frame in its place).

    ffmpeg writes a temporary file next to ``out``. That file must hold exactly ``frames`` frames
    and satisfy the contract before it replaces ``out``; on any failure ``out`` is untouched and
    the temporary file is gone. Argv list, no shell. ``threads`` caps ffmpeg's threads (encoder and
    filters) for runs under a memory limit. Raises ValueError for ``out`` outside ``VIDEO_ROOT`` or
    a bad ``crf`` / ``threads``, RuntimeError (with ffmpeg's message) if ffmpeg fails or writes
    something else.
    """
    check_output_path(out)
    _check_crf(crf)
    _check_threads(threads)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(f".{out.name}.{os.getpid()}.part")
    limit = [] if threads is None else ["-filter_threads", str(threads)]
    limit_complex = [] if threads is None else ["-filter_complex_threads", str(threads)]
    encoder_threads = [] if threads is None else ["-threads", str(threads)]
    command = [
        ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-xerror",
        *limit, *limit_complex,
        *args,
        "-an", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
        "-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p", *encoder_threads,
        "-r", str(OUT_FPS), "-fps_mode", "cfr", "-movflags", "+faststart",
        "-f", "mp4", str(part),
    ]
    try:
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                errors="replace",  # ffmpeg echoes file names: bytes that are not UTF-8 must not hide its message
                stdin=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or "").strip()[-2000:] or "no message"
            raise RuntimeError(f"ffmpeg failed (exit {exc.returncode}) writing {out}: {detail}") from exc
        try:
            info = require_contract(part)
        except ValueError as exc:
            raise RuntimeError(f"ffmpeg wrote an unusable file for {out}: {exc}") from exc
        if info.frames != frames:
            raise RuntimeError(
                f"ffmpeg wrote {info.frames} frames ({info.duration} s) for {out}, expected {frames}"
            )
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out


def _check_window(name: str, value: "int | None") -> "int | None":
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
        raise ValueError(f"{name} must be a non-negative integer or None: {value!r}")
    return value


def _frames_index(frames_dir: Path) -> "dict[str, object]":
    """The ``frames.json`` Unity wrote next to the frames ({} if there is none; anything that is
    not a JSON object is an error)."""
    index = frames_dir / "frames.json"
    if not index.is_file():
        return {}
    try:
        meta = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read {index}: {exc}") from exc
    if not isinstance(meta, dict):  # valid JSON, but then the fps and count checks would be skipped
        raise ValueError(f"{index} is not a JSON object: {type(meta).__name__}")
    return meta


def _check_recorded_count(frames_dir: Path, meta: "dict[str, object]", on_disk: int) -> None:
    """Refuse a sequence whose number of files differs from the ``count`` in its ``frames.json``.

    A capture that was cut short (or has stray frames in it) must not pass just because the
    requested window lies inside what survived. No ``count`` key means no check; a ``count`` that
    is not an integer is refused (``True`` and ``"5"`` would only compare equal by accident).
    """
    if "count" not in meta:
        return
    count = meta["count"]
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError(f"{frames_dir}/frames.json: count must be an integer: {count!r}")
    if count != on_disk:
        raise ValueError(
            f"{frames_dir}/frames.json records count {count}, but {on_disk} frame files are on"
            " disk: the capture is incomplete or has extra frames"
        )


# V11d: Unity's first captured frame of an episode is not rendered yet (white, or unlit and dark).
UNITY_FIRST_FRAME_REASON: Final = "Unity's first captured frame is not rendered (V11c (c)1)"


def first_frame_rule(start_frame: int, episode_first: int = 0) -> "dict[str, object]":
    """What a clip's provenance records next to a window of a Unity capture encoded with
    ``unity_capture=True``: ``first_frame_shown_as`` (the recording frame shown in the window's
    first position) and ``first_frame_reason`` when the window starts at the episode's own first
    frame ``episode_first``; ``{}`` for a window that starts later (shown as recorded). Callers
    take it through ``unity_window``, which reads ``episode_first`` from the frames on disk."""
    if start_frame != episode_first:
        return {}
    return {"first_frame_shown_as": episode_first + 1, "first_frame_reason": UNITY_FIRST_FRAME_REASON}


class UnityWindow(NamedTuple):
    """One statement that a window of a frames directory is a Unity capture: what its encode is
    passed (``unity_capture``) and what its provenance records (``first_frame_rule`` against the
    episode's own first frame on disk), so the two cannot drift apart."""

    unity_capture: bool
    provenance: "dict[str, object]"


def unity_window(frames_dir: "str | os.PathLike[str]", start_frame: int) -> UnityWindow:
    """The opt-in and the provenance of a window of the Unity capture in ``frames_dir`` that starts
    at ``start_frame`` (V11d): ``unity_capture`` is True, and the provenance holds
    ``first_frame_shown_as`` / ``first_frame_reason`` exactly when the window starts at the lowest
    frame number on disk, which is the test ``frames_input`` applies. Raises ValueError when there
    are no frames."""
    numbers = frame_numbers(Path(frames_dir).absolute())
    if not numbers:
        raise ValueError(f"no frame_<6 digits>.png files in {Path(frames_dir).absolute()}")
    return UnityWindow(True, first_frame_rule(start_frame, numbers[0]))


def frames_input(
    frames_dir: "str | os.PathLike[str]", start_frame: int, *, unity_capture: bool = False
) -> "tuple[list[str], str]":
    """The ffmpeg input options that read the ``frame_%06d.png`` sequence of ``frames_dir`` from
    frame ``start_frame``, and the filter that must open that input's chain ("" or ending in ",").

    The first-frame rule (V11d), the one place it is applied: when the caller states that the
    frames are a Unity capture (``unity_capture=True``) and the window starts at the episode's own
    first frame (the lowest number on disk), the input starts one frame later and ``tpad`` clones
    that frame into the first position. The window keeps its length and every other frame; only
    the unrendered first frame is never shown. ``unity_window`` gives a caller the opt-in and what
    the provenance records from one statement.
    Anything else (tests, cards, the pinned pipe clips' recordings) is read as recorded. Raises
    ValueError when there are no frames, or the frame shown in place of the first is missing.
    """
    directory = Path(frames_dir).absolute()
    shown, opening = start_frame, ""
    if unity_capture:
        numbers = frame_numbers(directory)
        if not numbers:
            raise ValueError(f"no frame_<6 digits>.png files in {directory}")
        if first_frame_rule(start_frame, numbers[0]):
            shown, opening = start_frame + 1, "tpad=start=1:start_mode=clone,"
            if not (directory / f"frame_{shown:06d}.png").is_file():
                raise ValueError(
                    f"frame {shown} is missing in {directory}: it is shown in place of the"
                    f" unrendered first frame {start_frame}"
                )
    pattern = str(directory / "frame_%06d.png")
    return ["-framerate", str(OUT_FPS), "-start_number", str(shown), "-i", pattern], opening


def encode_frames(
    frames_dir: "str | os.PathLike[str]",
    out_mp4: "str | os.PathLike[str]",
    fps: int = OUT_FPS,
    crf: int = DEFAULT_CRF,
    *,
    start_frame: "int | None" = None,
    end_frame: "int | None" = None,
    threads: "int | None" = None,
    unity_capture: bool = False,
) -> Path:
    """Encode the ``frame_<6 digits>.png`` sequence in ``frames_dir`` as the contract clip ``out_mp4``.

    Frames are 1:1 with output frames, so N frames are exactly N / 25 s (50 frames: 2.0 s). They
    are scaled to 1280x720 with lanczos when the source is another 16:9 size (3.1 demo frames:
    960x540, scaled up); anything that is not 16:9 is refused instead of distorted, and so are
    frames of mixed sizes.

    ``fps`` is the capture rate of the frames and must be 25: any other value would change the
    playing speed (or drop frames), so it is refused, as is a ``frames.json`` in ``frames_dir``
    that records another rate. So is a ``frames.json`` whose ``count`` differs from the number of
    frame files on disk (a cut-off capture), whatever the window. ``start_frame`` / ``end_frame``
    cut a window by frame number (the number in the file name; ``end_frame`` is exclusive; frame
    125 starts at 5.0 s). The window defaults to the first and last frame found, and every frame in
    it must exist: a gap is an error.

    ``unity_capture=True`` is the caller's statement that the frames are a Unity replay capture:
    a window that starts at the episode's first frame then shows frame 1 in its place (the
    first-frame rule, ``frames_input``), with the same frame count and timing; callers take the
    flag and the provenance they record from ``unity_window``. The default reads every frame as it
    is.

    ``crf`` is x264's quality (14: visually lossless); ``threads`` caps ffmpeg's threads. Returns
    ``out_mp4`` as a Path. Raises ValueError for bad input (or ``out_mp4`` outside ``VIDEO_ROOT``,
    checked first), RuntimeError if ffmpeg fails.
    """
    check_output_path(out_mp4)
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or fps != OUT_FPS:
        raise ValueError(
            f"fps must be {OUT_FPS} (the output rate, so the speed stays real time): {fps!r}"
        )
    directory = Path(frames_dir).absolute()
    if "%" in str(directory):
        raise ValueError(f"the frames directory name must not contain '%' (ffmpeg pattern): {directory}")
    numbers = frame_numbers(directory)
    if not numbers:
        raise ValueError(f"no frame_<6 digits>.png files in {directory}")
    first = _check_window("start_frame", start_frame)
    stop = _check_window("end_frame", end_frame)
    first = numbers[0] if first is None else first
    stop = numbers[-1] + 1 if stop is None else stop
    if first >= stop:
        raise ValueError(f"empty frame window: start_frame {first}, end_frame {stop}")
    present = set(numbers)
    missing = next((n for n in range(first, stop) if n not in present), None)
    if missing is not None:
        raise ValueError(f"frame {missing} is missing in {directory} (window {first}..{stop})")

    meta = _frames_index(directory)
    recorded = meta.get("fps")
    if recorded is not None and recorded != fps:
        raise ValueError(
            f"{directory}/frames.json records {recorded} fps, not {fps}: encoding it would change"
            " the playing speed"
        )
    _check_recorded_count(directory, meta, len(numbers))
    inputs, opening = frames_input(directory, first, unity_capture=unity_capture)
    read = range(first, stop) if not opening else {*range(first, stop), first + 1}
    sizes = {png_size(directory / f"frame_{n:06d}.png") for n in read}
    if len(sizes) != 1:
        raise ValueError(f"frames of different sizes in {directory}: {sorted(sizes)}")
    ((width, height),) = sizes
    if width * 9 != height * 16:
        raise ValueError(f"frames are {width}x{height}, not 16:9; refusing to distort them")

    return run_ffmpeg(
        [*inputs, "-frames:v", str(stop - first), "-vf", opening + RGB_TO_CONTRACT],
        out_mp4,
        frames=stop - first,
        crf=crf,
        threads=threads,
    )


def extract_frame(
    clip: "str | os.PathLike[str]", frame_index: int, out_png: "str | os.PathLike[str]"
) -> Path:
    """Frame number ``frame_index`` (from 0) of the video ``clip``, decoded, as a PNG at its size.

    Written atomically (``out_png`` is replaced only by a complete file); ``out_png`` must be below
    ``VIDEO_ROOT``. Raises ValueError for a bad index or path, RuntimeError if ffmpeg fails or the
    clip has no such frame.
    """
    check_output_path(out_png)
    if isinstance(frame_index, bool) or not isinstance(frame_index, int) or frame_index < 0:
        raise ValueError(f"frame index must be a non-negative integer: {frame_index!r}")
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(f".{out.name}.{os.getpid()}.part.png")
    try:
        try:
            subprocess.run(
                [
                    ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(Path(clip).absolute()), "-vf", f"select=eq(n\\,{frame_index})",
                    "-frames:v", "1", "-fps_mode", "passthrough", str(part),
                ],
                check=True, capture_output=True, text=True, errors="replace",
                stdin=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or "").strip()[-2000:] or "no message"
            raise RuntimeError(f"ffmpeg failed (exit {exc.returncode}) on {clip}: {detail}") from exc
        if not part.is_file():
            raise RuntimeError(f"{clip} has no frame {frame_index}")
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out
