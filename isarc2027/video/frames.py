"""Frame files shared by the replay tools (``replay_v3``, ``replay_pipe``): staging, the verified move,
and the check of what Unity wrote.

* ``frames_staging_dir``: a run-specific directory on the NVMe system disk, where Unity writes
  (U6: writing straight to the ``/mnt/cold`` HDD made a capturing test overrun its timeout).
* ``move_frames``: copy the staged files to their final place below ``VIDEO_ROOT``, compare every
  file's sha256 with its staged copy, and only then remove the staging directory.
* ``copy_frames`` / ``copy_files``: the same verified copy that keeps its source (a read-only
  recording elsewhere, e.g. under ``/data``): nothing is ever removed from the source, and files
  already there with the right sha256 are not copied again.
* ``frame_numbers``: what a frame file is (``frame_<6 digits>.png``), one definition for all tools;
  ``hash_frames``, ``sha256sum_text``, ``manifest_sha256``, ``parse_sha256sum`` and
  ``check_against_sha_list``: the sha256 lists written next to frames, in the ``sha256sum`` format.
* ``frames_report``: each episode's ``frames.json`` and ``frame_*.png`` files (count, size, fps,
  bytes) and what is wrong with them; never raises on bad frames.
* the capture rate: ``FRAME_FPS`` (25, the default and the clips' rate) and ``FRAME_FPS_CHOICES``
  (5, 10, 25, 50: the rates that divide Unity's 50 Hz episode frame, V3a), ``frame_fps`` (the
  argparse type), ``stride_frames`` and ``expected_frame_count`` (the whole 30 s episode: 1500
  steps divided by ``50 / fps``).
* WP10 cameras (the capture-patched ``DemoFrameCaptureV3``): ``check_cameras`` and
  ``check_capture_episodes`` are the rules of the job's ``demo_frames.cameras`` / ``.episodes``
  (those of the C# parser, plus: an index below the whole episode's frame count; ``check_bounds``
  for a top_down_fit camera's optional explicit box); ``camera_indices`` the indices a camera
  captures; ``camera_frames_report`` the check of the nested layout
  ``<episode>/<camera>/frame_<k:06d>.png`` + ``frames.json`` (``CAMERA_FRAMES_SCHEMA``).
* WP10 kinematic playback (Task 8, Lane D addendum 3): with ``playback`` (the stored ``actors.csv`` and
  ``rotations.csv``), ``camera_frames_report`` also requires ``hazard/playback.json``
  (``PLAYBACK_SCHEMA``, ``playback_problems``): its telemetry files' sha256 must be the stored files'.
* WP10 water surfaces (Round 4, PM R236 (b), Lane D addendum 4; the height is Lane D addendum 5's): ``water_surfaces``
  is the ONE selection rule (every ``kind == "water"`` hazard of an ``as_built``, its polygon as given, drawn at
  ``surface_y_m`` + ``WATER_OFFSET_M``, i.e. 0.005 m BELOW the declared surface; nothing else is ever drawn),
  ``manifest_water_surfaces`` reads it from a stored ``build_manifest.json`` for a captured episode
  (``WATER_AS_BUILT``: the ``hazard`` episode builds the job's main scene, whose as_built is ``as_built``; no other
  episode is mapped), ``water_job`` / ``check_water_surfaces`` the job's
  ``demo_frames.water_surfaces``; with ``water_surfaces`` ``camera_frames_report`` requires every camera's frames.json
  ``visual_overlays`` to be exactly those surfaces (``overlay_problems``, float32 for the numbers).
* WP10 redress layers (Round 7, PM R295/R296/R299; Task 18's final contract): ``check_redress_layers`` is the rule of the
  job's ``demo_frames.redress_layers`` (distinct names of ``REDRESS_LAYER_NAMES``, with the C# dependency rules: gear needs
  an avatar; returned in the canonical order); with ``redress_layers`` ``camera_frames_report`` requires every camera's
  frames.json ``redress_layers`` to say ``kept`` exactly that list in the canonical order and the six counts
  (``redress_layers_problems``), and, without, the key to be absent. A key outside the contract is not that report's concern
  (a systematic change of the C# record would otherwise make every launch incomplete): ``redress_layer_unknown_keys`` is the one
  rule for it, applied by what delivers or reuses a capture's record (the driver's deliverable, fig2's ``--reuse-parent``).
* ``SCREEN_MARKS_KEY``: the key ``video.wp10_rings`` adds to a deliverable's frames.json (a ringed deliverable is final).

Standard library only (and ``video.preflight``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import struct
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from video import preflight

FRAME_SIZE: Final = (1280, 720)  # the video's size (Global Constraints); the default capture size
FRAME_FPS: Final = 25  # the default capture rate, and the rate every clip is cut at
# V3a: Unity's episode frame is 20 ms (ManualStepClock.FrameSeconds), so a capture rate must divide
# 50; replay_v3 offers these four (the blind-review frames are 10 fps, review cut v3's are 25).
EPISODE_HZ: Final = 50
FRAME_FPS_CHOICES: Final = (5, 10, 25, 50)
EPISODE_STEPS: Final = 1500  # a whole 30 s episode at 0.02 s (RobotSimulation.TestWindowSeconds)
_PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
FRAME_FILE: Final = re.compile(r"frame_(\d{6})\.png")  # the one definition of a frame file name
# WP10 cameras (Task 1's DemoFrameCaptureV3): the per-camera frames.json, the framings a job may ask
# for and what frames.json may say for each (a follow camera without a subject is the static fit).
CAMERA_FRAMES_SCHEMA: Final = "video-wp10-camera-frames/v1"
CAMERA_FRAMINGS: Final[dict[str, tuple[str, ...]]] = {
    "top_down_fit": ("top_down_fit",),
    "follow": ("follow", "static_fit_no_subject"),
}
CAMERA_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,15}")
CAMERA_KEYS: Final = frozenset({"name", "framing", "frames"})
# Task 4: a top_down_fit camera may name the box it fits, instead of the scene's non-shell entities.
BOUNDS_KEY: Final = "bounds"
BOUNDS_KEYS: Final = frozenset({"center", "size"})
BOUNDS_FRAMING: Final = "top_down_fit"
# Task 4's top-camera frames.json: where the fitted box came from, and how the image lies on the ground
# (the image's long edge along the box's longer horizontal side; ties: +x right).
BOUNDS_EXPLICIT: Final = "explicit"  # bounds_source of a camera that fitted the requested box
BOUNDS_SCENE: Final = "scene_entities"  # bounds_source of a camera that fitted the scene's non-shell entities
TOP_ORIENTATIONS: Final[dict[str, tuple[str, str]]] = {  # orientation: (image_right_axis, image_up_axis)
    "x_right": ("+x", "+z"),
    "z_right": ("+z", "-x"),
}
MAX_CAMERAS: Final = 4
# Task 8 / Task 7: kinematic playback of the archived telemetry. The capture writes
# ``<frames>/hazard/playback.json``; the keys the Python side reads are named once, here.
PLAYBACK_SCHEMA: Final = "video-wp10-playback/v1"
PLAYBACK_FILE: Final = "playback.json"
PLAYBACK_EPISODE: Final = "hazard"  # the telemetry of a stored run is its hazard episode's
PLAYBACK_TELEMETRY: Final = {"actors": "telemetry/actors.csv", "rotations": "telemetry/rotations.csv"}
PLAYBACK_KEYS: Final = {  # playback.json key of each thing the driver reads
    "telemetry": "telemetry",  # {"actors": {"path", "sha256"}, "rotations": {"path", "sha256"}}
    "frames": "frames_played",
    "driven": "parts_driven",  # [{"actor_id", "part_id"}]
    "following": "parts_following_parent",
    "not_drawn": "telemetry_parts_not_in_scene",
    "missing": "missing_samples",
}
# Round 4 (PM R236 (b), Lane D addendum 4): a flat opaque water surface drawn from the as-built water polygon.
# The capture code (Task 10) owns the material; the values below are the contract both sides were given.
WATER_KIND: Final = "water"  # the only hazard kind ever drawn
# Lane D addendum 5 (PM R253; replaces addendum 4's height surface_y_m + 0.005, which hid bridge decks whose top is at
# y = 0.0): the one fixed offset of the drawn water from surface_y_m, for every run, 0.005 m BELOW it:
# y = surface_y_m + WATER_OFFSET_M
WATER_OFFSET_M: Final = -0.005
WATER_KEY: Final = "water_surfaces"  # demo_frames key: [{hazard_id, source, polygon, y}], possibly []
OVERLAYS_KEY: Final = "visual_overlays"  # every camera's frames.json key, one entry per surface
WATER_SURFACE_KEYS: Final = ("hazard_id", "source", "polygon", "y")  # exactly these keys in the job
# captured episode -> the build_manifest.json key of the as_built of the scene that episode builds. The hazard
# episode is the job's main scene (ManualEpisodeTests: -sceneLabV3Scene; replay_v3.EPISODES: no scene key), so
# ``as_built``. The control and forced_entry episodes build ``control_as_built`` / ``forced_entry_as_built``
# scenes, but WP10 captures the hazard episode only: any other episode is refused, never guessed.
WATER_AS_BUILT: Final = {"hazard": "as_built"}
WATER_MATERIAL: Final = "wp10_water_surface_v1"
WATER_SHADER: Final = "Universal Render Pipeline/Lit"
WATER_COLOR: Final = (0.18, 0.40, 0.62, 1.0)  # sRGB, opaque; compared to float32 (Unity's Color is float32)
# Round 7 (PM R295, R296/R299): Lane C's redress layers kept at capture time. Every other layer of the redressed worktree is
# undone by the capture code, so the rest of the picture is the one of the delivered runs. ``demo_frames.redress_layers``
# (Task 18's C# parser, ``DemoRedressLayersV3``) is a list of these names; each camera's frames.json then has
# ``redress_layers``, whose ``kept`` lists them in THIS order (``DemoRedressLayersV3.Layers``), whatever order was asked.
REDRESS_LAYERS_KEY: Final = "redress_layers"
REDRESS_LAYER_NAMES: Final = ("humanoid", "pedestrian", "gear_humanoid", "gear_pedestrian")  # the canonical order
# the other keys of that frames.json record (the final C# contract): what the capture did to the scene, each a count >= 0
REDRESS_LAYER_COUNTS: Final = (
    "deactivated_objects", "reenabled_renderers", "humanoid_avatars", "pedestrian_avatars", "gear_humanoid", "gear_pedestrian",
)  # fmt: skip
# every key of that record the C# code writes (``DemoRedressLayersV3.Result.ToJson``): ``kept`` and the six counts; the driver's
# deliverable copies exactly these (a capture that adds a key is a Defect, not a delivery)
REDRESS_LAYER_KEYS: Final = ("kept", *REDRESS_LAYER_COUNTS)
# the key ``video.wp10_rings`` adds to the frames.json of a deliverable it has ringed (the rings are drawn on the pictures: final)
SCREEN_MARKS_KEY: Final = "screen_marks"
# the C# dependency rules (``DemoRedressLayersV3.Check``): gear is worn by an avatar and cannot be drawn without one
REDRESS_GEAR_NEEDS: Final = {"gear_humanoid": ("humanoid",), "gear_pedestrian": ("pedestrian", "humanoid")}  # any one of


def check_frame_fps(fps: object) -> int:
    """``fps`` if it is one of ``FRAME_FPS_CHOICES`` (an int, not a bool), else ValueError."""
    if isinstance(fps, bool) or not isinstance(fps, int) or fps not in FRAME_FPS_CHOICES:
        raise ValueError(f"frame rate {fps!r} is not one of {list(FRAME_FPS_CHOICES)} fps")
    return fps


def frame_fps(text: str) -> int:
    """``--frames-fps``: one of ``FRAME_FPS_CHOICES`` (every rate that divides the 50 Hz episode frame
    and that the lane records at); anything else is an argparse error."""
    try:
        return check_frame_fps(int(text))
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"--frames-fps must be one of {', '.join(map(str, FRAME_FPS_CHOICES))}, not {text!r}"
        ) from None


def stride_frames(fps: int) -> int:
    """Episode frames (50 Hz) between two captured frames: ``50 / fps`` (frames.json ``stride_frames``)."""
    return EPISODE_HZ // check_frame_fps(fps)


def expected_frame_count(fps: int, episode_steps: int = EPISODE_STEPS) -> int:
    """Frames Unity captures of an episode of ``episode_steps`` steps (the whole 30 s episode is
    1500): one every ``stride_frames(fps)`` steps, as ``DemoFrameConfigV3.FrameCount`` (the job's
    ``max_frames`` 1500 never cuts it: 1500 frames at 50 fps are exactly the cap). 750 at 25 fps,
    300 at 10, 150 at 5, 1500 at 50."""
    return episode_steps // stride_frames(fps)


def png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        head = handle.read(24)
    if len(head) < 24 or head[:8] != _PNG_SIGNATURE or head[12:16] != b"IHDR":
        raise ValueError(f"{path} is not a PNG")
    width, height = struct.unpack(">II", head[16:24])
    return int(width), int(height)


def parse_size(text: str) -> tuple[int, int]:
    """``WxH`` (e.g. ``960x540``); the old repo's own checks decide which sizes it can honour."""
    match = re.fullmatch(r"([1-9][0-9]{0,4})[xX]([1-9][0-9]{0,4})", text.strip())
    if match is None:
        raise argparse.ArgumentTypeError(f"frame size must be WxH, not {text!r}")
    return int(match.group(1)), int(match.group(2))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def frame_numbers(frames_dir: Path) -> list[int]:
    """The numbers of the ``frame_<6 digits>.png`` files in ``frames_dir``, ascending. Other files
    (``frames.json``, ``frame_7.png``, ``.part`` leftovers) are not frames."""
    frames_dir = Path(frames_dir)
    if not frames_dir.is_dir():
        raise ValueError(f"{frames_dir} is not a directory")
    found = (FRAME_FILE.fullmatch(path.name) for path in frames_dir.iterdir())
    return sorted(int(match.group(1)) for match in found if match)


def hash_frames(frames_dir: Path, start: int, end: int) -> list[tuple[str, str]]:
    """``(file name, sha256)`` of frames ``start`` to ``end - 1``; a missing frame is an error."""
    entries = []
    for number in range(start, end):
        path = Path(frames_dir) / f"frame_{number:06d}.png"
        if not path.is_file():
            raise ValueError(f"{path.name} is missing in {frames_dir}")
        entries.append((path.name, file_sha256(path)))
    return entries


def sha256sum_text(entries: Iterable[tuple[str, str]], *, prefix: str) -> str:
    """``(name, sha256)`` entries as the text of a ``sha256sum`` list, paths ``<prefix>/<name>``,
    sorted by name."""
    return "".join(f"{sha}  {prefix}/{name}\n" for name, sha in sorted(entries))


def manifest_sha256(entries: Iterable[tuple[str, str]]) -> str:
    """sha256 of the sorted ``<sha256>  <name>`` lines: one hash for a whole set of frames."""
    return sha256_text("".join(f"{sha}  {name}\n" for name, sha in sorted(entries)))


def parse_sha256sum(text: str) -> dict[str, str]:
    """A ``sha256sum`` list as ``{path: sha256}``."""
    listed: dict[str, str] = {}
    for line in text.splitlines():
        if line.strip():
            sha, _, path = line.partition("  ")
            listed[path] = sha
    return listed


def check_against_sha_list(
    entries: Iterable[tuple[str, str]], listed: Mapping[str, str], *, prefix: str
) -> None:
    """Every ``(name, sha256)`` entry must be in ``listed`` as ``<prefix>/<name>``, same sha256."""
    for name, sha in entries:
        key = f"{prefix}/{name}"
        if key not in listed:
            raise ValueError(f"{name} is not in the sha256 list ({key})")
        if listed[key] != sha:
            raise ValueError(f"{name}: sha256 {sha} differs from the list's {listed[key]}")


def _copy_verified(
    files: Mapping[str, Path], dest: Path, sums: Path, *, reuse_identical: bool
) -> dict[str, Any]:
    """Copy ``files`` (relative name -> source path) into ``dest``, compare every sha256 and write
    the ``sha256sum`` list ``sums``. Nothing is removed from a source. With ``reuse_identical`` a
    file already in ``dest`` with the source's sha256 is not copied again."""
    preflight.check_output_path(dest)
    preflight.check_output_path(sums)
    names = sorted(files)
    source = {name: file_sha256(files[name]) for name in names}
    total_bytes = sum(files[name].stat().st_size for name in names)
    dest.mkdir(parents=True, exist_ok=True)
    known: dict[str, str] = {}
    for name in names:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if reuse_identical and target.is_file() and file_sha256(target) == source[name]:
            known[name] = source[name]
            continue
        shutil.copy2(files[name], target)
    arrived = {
        path.relative_to(dest).as_posix(): known.get(path.relative_to(dest).as_posix())
        or file_sha256(path)
        for path in sorted(dest.rglob("*"))
        if path.is_file()
    }
    problems = sorted(
        f"{name}: source {source.get(name)}, copied {arrived.get(name)}"
        for name in set(source) | set(arrived)
        if source.get(name) != arrived.get(name)
    )
    sums.parent.mkdir(parents=True, exist_ok=True)
    sums.write_text(
        sha256sum_text(arrived.items(), prefix=os.path.relpath(dest, sums.parent)), encoding="utf-8"
    )
    return {
        "dest": str(dest),
        "sha256_list": str(sums),
        "files": len(source),
        "bytes": total_bytes,
        "manifest_sha256": manifest_sha256(source.items()),
        "verified": not problems,
        "reused": len(known),
        "copied": len(source) - len(known),
        "problems": problems,
    }


def copy_files(files: Mapping[str, Path], dest: Path, sums: Path) -> dict[str, Any]:
    """A verified copy of the named files (relative name -> source path), source kept.

    ``dest`` and ``sums`` are final outputs (``check_output_path``). ``problems`` lists every file
    whose copy differs from its source and every file in ``dest`` that is not one of ``files``;
    ``verified`` is true only without problems. Calling it again after a damaged or interrupted
    copy re-copies only what is wrong.
    """
    report = _copy_verified(files, dest, sums, reuse_identical=True)
    report["source_kept"] = True
    return report


def copy_frames(src: Path, dest: Path, sums: Path) -> dict[str, Any]:
    """A verified copy of every file under the directory ``src`` (an episode: frames and its
    ``frames.json``) into ``dest``: ``move_frames`` for a source that must stay where it is, such
    as a read-only recording under ``/data``. ``src`` is never changed or removed."""
    src = Path(src)
    if not src.is_dir():
        raise ValueError(f"{src} is not a directory")
    real_src, real_dest = Path(os.path.realpath(src)), Path(os.path.realpath(dest))
    if real_dest == real_src or real_src in real_dest.parents:
        raise ValueError(f"the destination {dest} is inside the source {src}")
    files = {p.relative_to(src).as_posix(): p for p in sorted(src.rglob("*")) if p.is_file()}
    report = _copy_verified(files, dest, sums, reuse_identical=True)
    report["source_dir"] = str(src)
    report["source_realpath"] = str(real_src)
    report["source_kept"] = True
    return report


def move_frames(staging: Path, dest: Path, sums: Path) -> dict[str, Any]:
    """Copy the staged frames to ``dest``, verify every sha256, then remove the staging directory.

    ``dest`` and ``sums`` (a ``sha256sum``-format list, paths relative to ``sums``' directory) are
    final outputs (``check_output_path``). The staging copy is removed only when every file arrived
    with the same bytes; otherwise it is kept and ``verified`` is false.
    """
    files = (
        {p.relative_to(staging).as_posix(): p for p in sorted(staging.rglob("*")) if p.is_file()}
        if staging.is_dir()
        else {}
    )
    report = _copy_verified(files, dest, sums, reuse_identical=False)
    if report["verified"] and staging.exists():
        shutil.rmtree(staging)
    return {
        "staging_dir": str(staging),
        "staging_realpath": os.path.realpath(staging),
        "dest": report["dest"],
        "sha256_list": report["sha256_list"],
        "files": report["files"],
        "bytes": report["bytes"],
        "manifest_sha256": report["manifest_sha256"],
        "verified": report["verified"],
        "staging_removed": not staging.exists(),
        "problems": report["problems"],
    }


def frames_staging_dir(root: Path, run_id: str, now: datetime) -> Path:
    """A run-specific staging directory under ``<worktree>/var/frames`` (U6)."""
    return Path(root) / f"{run_id}-{now.strftime('%Y%m%dT%H%M%S')}"


def frames_report(
    frames_dir: Path,
    episodes: list[str],
    size: tuple[int, int] = FRAME_SIZE,
    fps: int = FRAME_FPS,
    expected_count: int | None = None,
) -> dict[str, Any]:
    """Each episode's frames.json and frame files: count, size, fps, bytes; and what is wrong.

    ``frames.json`` must say ``fps`` (the capture rate asked for: ``FRAME_FPS`` unless a replay was
    made with ``--frames-fps``). With ``expected_count`` (``expected_frame_count(fps)``, the whole
    episode) every episode must also have exactly that many frame files. Never raises on bad
    frames: an unreadable or malformed frames.json and a truncated or non-PNG frame are problems of
    their episode. A ``fps`` that is not a capture rate is the caller's error (ValueError).
    """
    check_frame_fps(fps)
    report: dict[str, Any] = {"dir": str(frames_dir), "episodes": {}, "problems": []}
    problems: list[str] = report["problems"]
    for episode in episodes:
        directory = frames_dir / episode
        index = directory / "frames.json"
        if not index.is_file():
            problems.append(f"{episode}: no frames.json")
            continue
        try:
            meta = json.loads(index.read_text(encoding="utf-8"))
            if not isinstance(meta, dict):
                raise ValueError("frames.json is not an object")  # noqa: TRY004
            frames = sorted(directory.glob("frame_*.png"))
            sizes = sorted({png_size(path) for path in frames})
        except (OSError, ValueError) as exc:  # JSONDecodeError and a truncated PNG are ValueErrors
            problems.append(f"{episode}: unreadable frames ({type(exc).__name__}: {exc})")
            continue
        entry = {
            "frames_json": meta,
            "files": len(frames),
            "sizes": [list(size) for size in sizes],
            "bytes": sum(path.stat().st_size for path in frames),
        }
        report["episodes"][episode] = entry
        if not frames or meta.get("count") != len(frames):
            problems.append(
                f"{episode}: {len(frames)} frame files, frames.json count {meta.get('count')}"
            )
        if meta.get("fps") != fps:
            problems.append(f"{episode}: fps {meta.get('fps')}, not {fps}")
        if expected_count is not None and len(frames) != expected_count:
            problems.append(
                f"{episode}: {len(frames)} frame files, expected {expected_count}"
                f" (the whole episode at {fps} fps)"
            )
        if (meta.get("width"), meta.get("height")) != tuple(size) or sizes != [tuple(size)]:
            problems.append(
                f"{episode}: frame sizes {sizes} / frames.json {meta.get('width')}x{meta.get('height')}"
            )
    report["ok"] = not problems
    return report


# --- WP10 cameras ------------------------------------------------------------------------------


def _is_index(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_finite_number(value: object) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # an int beyond float64
        return False


def float32(value: float) -> float:
    """``value`` as C#'s ``(float)AsDouble``: to a double first (an int beyond float64 is infinite),
    then rounded to float32 (beyond float32's range, infinite). Never raises for an int or a float."""
    try:
        double = float(value)
    except OverflowError:  # an int beyond float64
        return math.inf if value > 0 else -math.inf
    try:
        return float(struct.unpack("<f", struct.pack("<f", double))[0])
    except OverflowError:  # CPython packs by the C cast and refuses exactly when it gives an infinity
        return math.copysign(math.inf, double)


def check_bounds(bounds: object, where: str = "bounds") -> dict[str, list[Any]]:
    """A top_down_fit camera's ``bounds``, by Task 4's C# (``BoundsMember``, ``Triple``,
    ``CheckBounds``): ``{"center": [x, y, z], "size": [x, y, z]}``, exactly those two keys, each a
    list of three JSON numbers (not bool); every number taken as a C# float (``float32``: a finite
    float64 beyond float32's range is infinite there) must be finite, and size x and z > 0, size y >= 0
    (compared as float32). An explicit null is refused (the key is absent or a box). Returns a copy
    with the numbers as given; ValueError otherwise."""
    if not isinstance(bounds, Mapping):
        raise ValueError(f"{where} must be an object {{center, size}}, not {bounds!r}")
    if set(bounds) != BOUNDS_KEYS:
        raise ValueError(f"{where} has keys {sorted(bounds)}; a box has exactly {sorted(BOUNDS_KEYS)}")
    box: dict[str, list[Any]] = {}
    for key in ("center", "size"):
        value = bounds[key]
        if not isinstance(value, list) or len(value) != 3:
            raise ValueError(f"{where}.{key} must be a list of three numbers, not {value!r}")
        if not all(_is_finite_number(v) and math.isfinite(float32(v)) for v in value):
            raise ValueError(f"{where}.{key} must be three numbers finite as float32, not {value!r}")
        box[key] = list(value)
    size = [float32(v) for v in box["size"]]
    if not (size[0] > 0 and size[2] > 0):
        raise ValueError(f"{where}.size x and z must be > 0 (as float32), not {box['size']!r}")
    if not size[1] >= 0:
        raise ValueError(f"{where}.size y must be >= 0 (as float32), not {box['size']!r}")
    return box


def top_orientation(size: list[Any]) -> str:
    """The orientation Task 4's ``FitTopDown`` picks for a box of this size: ``z_right`` when it is
    longer in z than in x (as float32), else ``x_right`` (``DemoFramingV3.TopDownZRight``)."""
    return "z_right" if float32(size[2]) > float32(size[0]) else "x_right"


def check_cameras(cameras: object, fps: int) -> list[dict[str, Any]]:
    """The job's ``demo_frames.cameras``, checked by Task 1's rules (``DemoFrameConfigV3``): a list of
    1 to ``MAX_CAMERAS`` objects with exactly ``name`` (``CAMERA_NAME``, unique), ``framing`` (a key of
    ``CAMERA_FRAMINGS``) and ``frames`` (``"all"`` or a non-empty, strictly ascending list of capture
    indices >= 0), and for a ``top_down_fit`` camera optionally ``bounds`` (Task 4, ``check_bounds``;
    on any other camera refused). Also every index must be below ``expected_frame_count(fps)``: Unity
    never captures past the whole episode, so a later index could never be written. Returns a
    detached copy; ValueError names what is wrong."""
    count = expected_frame_count(fps)
    if not isinstance(cameras, list) or not 1 <= len(cameras) <= MAX_CAMERAS:
        raise ValueError(f"demo_frames.cameras must be a list of 1 to {MAX_CAMERAS} cameras, not {cameras!r}")
    checked = []
    for i, camera in enumerate(cameras):
        if not isinstance(camera, Mapping):
            raise ValueError(f"camera {i} must be an object, not {camera!r}")
        keys = set(camera)
        if not CAMERA_KEYS <= keys or keys - CAMERA_KEYS - {BOUNDS_KEY}:
            raise ValueError(
                f"camera {i} has keys {sorted(camera)}; a camera has exactly {sorted(CAMERA_KEYS)} "
                f"(and {BOUNDS_KEY!r} on a {BOUNDS_FRAMING} camera)"
            )
        name, framing, wanted = camera["name"], camera["framing"], camera["frames"]
        if not isinstance(name, str) or not CAMERA_NAME.fullmatch(name):
            raise ValueError(f"camera {i}: name {name!r} does not match {CAMERA_NAME.pattern}")
        if not isinstance(framing, str) or framing not in CAMERA_FRAMINGS:
            raise ValueError(f"camera {name!r}: framing {framing!r} is not one of {sorted(CAMERA_FRAMINGS)}")
        if wanted != "all":
            if not isinstance(wanted, list) or not wanted or not all(_is_index(k) for k in wanted):
                raise ValueError(
                    f"camera {name!r}: frames must be \"all\" or a non-empty list of capture indices >= 0, not {wanted!r}"
                )
            if any(b <= a for a, b in zip(wanted, wanted[1:], strict=False)):
                raise ValueError(f"camera {name!r}: frames {wanted} are not strictly ascending")
            if wanted[-1] >= count:
                raise ValueError(
                    f"camera {name!r}: index {wanted[-1]} is past the episode's {count} frames at {fps} fps"
                )
        entry = {"name": name, "framing": framing, "frames": wanted if wanted == "all" else list(wanted)}
        if BOUNDS_KEY in camera:
            if framing != BOUNDS_FRAMING:
                raise ValueError(f"camera {name!r}: {BOUNDS_KEY} go only on a {BOUNDS_FRAMING} camera, not on {framing}")
            entry[BOUNDS_KEY] = check_bounds(camera[BOUNDS_KEY], f"camera {name!r}: {BOUNDS_KEY}")
        checked.append(entry)
    names = [camera["name"] for camera in checked]
    if len(set(names)) != len(names):
        raise ValueError(f"camera names must be unique: {names}")
    return checked


def check_capture_episodes(episodes: object) -> list[str]:
    """The job's ``demo_frames.episodes`` (Task 1's rule): a non-empty list of unique non-empty
    names. Returns a copy; ValueError otherwise."""
    if (
        not isinstance(episodes, list)
        or not episodes
        or not all(isinstance(name, str) and name for name in episodes)
        or len(set(episodes)) != len(episodes)
    ):
        raise ValueError(
            f"demo_frames.episodes must be a non-empty list of unique non-empty episode names, not {episodes!r}"
        )
    return list(episodes)


def camera_indices(camera: Mapping[str, Any], fps: int) -> list[int]:
    """The capture indices a camera writes: ``"all"`` is the whole episode (``expected_frame_count``)."""
    wanted = camera["frames"]
    return list(range(expected_frame_count(fps))) if wanted == "all" else list(wanted)


def _camera_entry(
    directory: Path, episode: str, camera: Mapping[str, Any], size: tuple[int, int], fps: int,
    problems: list[str], water: Iterable[Mapping[str, Any]] | None = None, redress_layers: Sequence[str] | None = None,
) -> dict[str, Any] | None:
    """One camera of one episode: its frames.json and frame files against what was asked for."""
    where = f"{episode}/{camera['name']}"
    index = directory / "frames.json"
    if not index.is_file():
        problems.append(f"{where}: no frames.json")
        return None
    requested = camera_indices(camera, fps)
    try:
        meta = json.loads(index.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise ValueError("frames.json is not an object")  # noqa: TRY004
        files = sorted(path for path in directory.iterdir() if FRAME_FILE.fullmatch(path.name))
        sizes = sorted({png_size(path) for path in files})
    except (OSError, ValueError) as exc:  # JSONDecodeError and a truncated PNG are ValueErrors
        problems.append(f"{where}: unreadable frames ({type(exc).__name__}: {exc})")
        return None
    width, height = size
    allowed = list(CAMERA_FRAMINGS[str(camera["framing"])])
    for key, want in (("schema_version", CAMERA_FRAMES_SCHEMA), ("camera", camera["name"]), ("episode", episode)):
        if meta.get(key) != want:
            problems.append(f"{where}: {key} {meta.get(key)!r}, not {want!r}")
    if meta.get("framing") not in allowed:
        problems.append(f"{where}: framing {meta.get('framing')!r}, not one of {allowed}")
    if meta.get("fps") != fps:
        problems.append(f"{where}: fps {meta.get('fps')}, not {fps}")
    if meta.get("stride_frames") != stride_frames(fps):
        problems.append(f"{where}: stride_frames {meta.get('stride_frames')}, not {stride_frames(fps)}")
    if (meta.get("width"), meta.get("height")) != (width, height):
        problems.append(f"{where}: frames.json size {meta.get('width')}x{meta.get('height')}, not {width}x{height}")
    if meta.get("count") != len(files):
        problems.append(f"{where}: frames.json count {meta.get('count')}, {len(files)} files")
    if meta.get("indices") != requested:
        problems.append(f"{where}: frames.json indices are not the requested ones")
    present = {path.name for path in files}
    missing = [f"frame_{k:06d}.png" for k in requested if f"frame_{k:06d}.png" not in present]
    if missing:
        problems.append(f"{where}: {len(missing)} requested frame(s) missing: {missing[:5]}")
    if sizes and sizes != [(width, height)]:
        problems.append(f"{where}: frame sizes {sizes}, not {width}x{height}")
    if camera["framing"] == BOUNDS_FRAMING:
        problems.extend(f"{where}: {problem}" for problem in _top_problems(meta, camera.get(BOUNDS_KEY)))
    problems.extend(f"{where}: {problem}" for problem in overlay_problems(meta, water))
    problems.extend(f"{where}: {problem}" for problem in redress_layers_problems(meta, redress_layers))
    return {
        "frames_json": {k: v for k, v in meta.items() if k != "indices"},  # "all" is 750 numbers
        "files": len(files),
        "requested": len(requested),
        "sizes": [list(s) for s in sizes],
        "bytes": sum(path.stat().st_size for path in files),
    }


def _top_problems(meta: Mapping[str, Any], bounds: Mapping[str, Any] | None) -> list[str]:
    """A top_down_fit camera's frames.json against Task 4: ``bounds_source`` is what the request
    determines (``explicit`` with ``bounds``, else ``scene_entities``); ``orientation`` and the image
    axes are one of ``TOP_ORIENTATIONS``; with ``bounds`` the orientation is the box's
    (``top_orientation``) and ``bounds_center`` / ``bounds_size`` are the requested box to float32
    rounding (Unity writes the float32 values it used)."""
    problems = []
    want_source = BOUNDS_EXPLICIT if bounds is not None else BOUNDS_SCENE
    if meta.get("bounds_source") != want_source:
        problems.append(f"bounds_source {meta.get('bounds_source')!r}, not {want_source!r}")
    orientation = meta.get("orientation")
    axes = (meta.get("image_right_axis"), meta.get("image_up_axis"))
    if orientation not in TOP_ORIENTATIONS or axes != TOP_ORIENTATIONS[orientation]:
        problems.append(
            f"orientation {orientation!r} with image axes {list(axes)}, not one of "
            f"{ {k: list(v) for k, v in TOP_ORIENTATIONS.items()} }"
        )
    if bounds is None:
        return problems
    if orientation in TOP_ORIENTATIONS and orientation != top_orientation(bounds["size"]):
        problems.append(f"orientation {orientation!r}, not the requested box's {top_orientation(bounds['size'])!r}")
    for key, want in (("bounds_center", bounds["center"]), ("bounds_size", bounds["size"])):
        have = meta.get(key)
        if not (
            isinstance(have, list)
            and len(have) == 3
            and all(_is_finite_number(v) for v in have)
            and [float32(v) for v in have] == [float32(v) for v in want]
        ):
            problems.append(f"{key} {have!r}, not the requested {want!r}")
    return problems


# --- WP10 water surfaces (Round 4) ---------------------------------------------------------------------


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite_f32(value: object) -> bool:
    """A JSON number (not bool) that is finite and finite as a C# float."""
    return _is_finite_number(value) and math.isfinite(float32(value))  # type: ignore[arg-type]


def _signed_area2(vertices: Sequence[tuple[float, float]]) -> float:
    """Twice the signed area of the ring of (x, z) vertices, summed in float64 in the order the C#
    (``DemoPolygonV3.SignedArea2``) does: positive when counter-clockwise with (x, z) as the plane's (X, Y)."""
    total = 0.0
    for i, (ax, az) in enumerate(vertices):
        bx, bz = vertices[(i + 1) % len(vertices)]
        total += ax * bz - bx * az
    return total


def _cross(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    """``DemoPolygonV3.Cross``: > 0 when a -> b -> c turns counter-clockwise (float64 from float32 vertices)."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _dot(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    """``DemoPolygonV3.Dot``: > 0 when b -> c goes on in the direction of a -> b."""
    return (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])


def _within(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> bool:
    """``DemoPolygonV3.Within``: p, in line with a and b, lies on the segment a-b (end points included)."""
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _segments_meet(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> bool:
    """``DemoPolygonV3.SegmentsMeet``: the segments a-b and c-d cross or touch anywhere."""
    abc, abd, cda, cdb = _cross(a, b, c), _cross(a, b, d), _cross(c, d, a), _cross(c, d, b)
    if ((abc > 0.0 and abd < 0.0) or (abc < 0.0 and abd > 0.0)) and ((cda > 0.0 and cdb < 0.0) or (cda < 0.0 and cdb > 0.0)):
        return True
    return (abc == 0.0 and _within(a, b, c)) or (abd == 0.0 and _within(a, b, d)) or (
        cda == 0.0 and _within(c, d, a)
    ) or (cdb == 0.0 and _within(c, d, b))


def _polygon_problem(polygon: Sequence[Sequence[Any]]) -> str | None:
    """Why the C# triangulator (``DemoPolygonV3.Triangulate`` in ``DemoFrameCaptureV3.cs``, called by the job's
    ``CheckWaterSurfaces`` inside Unity) would refuse this polygon, or None. The same tests in the same order, on the
    float32 vertices (so vertices that differ as float64 but are equal as float32 are one vertex), with float64
    arithmetic: no vertex equal to the next one (the last to the first), no edge folding back over its neighbour, no
    two edges that do not share a vertex meeting anywhere (touching included: a vertex used twice, a vertex on another
    edge), and a non-zero area. The ear clipping that follows in the C# always finds an ear of a simple polygon of
    non-zero area, so its own refusals are not mirrored."""
    vertices = [(float32(x), float32(z)) for x, z in polygon]
    n = len(vertices)
    for i in range(n):
        a, b, c = vertices[i], vertices[(i + 1) % n], vertices[(i + 2) % n]
        if a == b:
            return f"vertex {i} repeats the next vertex"
        if _cross(a, b, c) == 0.0 and _dot(a, b, c) < 0.0:
            return f"the polygon folds back at vertex {(i + 1) % n}"
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue  # edges n-1 and 0 share vertex 0
            if _segments_meet(vertices[i], vertices[i + 1], vertices[j], vertices[(j + 1) % n]):
                return f"the polygon intersects itself (edges {i}, {j})"
    if not abs(_signed_area2(vertices)) > 0.0:
        return "the polygon has zero area"
    return None


def _water_polygon(polygon: object, where: str) -> list[list[Any]]:
    """A water polygon: at least three [x, z] pairs of numbers (not bool), each finite as float32, returned as a
    copy with the numbers as given, and one the C# triangulator accepts (``_polygon_problem``: simple, of non-zero
    area, on the float32 vertices); ValueError otherwise (the C# parser's rules)."""
    if not isinstance(polygon, (list, tuple)):
        raise ValueError(f"{where}: polygon must be a list of at least 3 [x, z] pairs, not {polygon!r}")
    if len(polygon) < 3:
        raise ValueError(f"{where}: polygon has {len(polygon)} vertices, at least 3 are needed")
    points: list[list[Any]] = []
    for j, point in enumerate(polygon):
        if not (isinstance(point, (list, tuple)) and len(point) == 2 and all(_is_number(v) for v in point)):
            raise ValueError(f"{where}: polygon[{j}] is not an [x, z] pair of numbers: {point!r}")
        if not all(_finite_f32(v) for v in point):
            raise ValueError(f"{where}: polygon[{j}] {list(point)!r} is not finite as float32")
        points.append(list(point))
    if (problem := _polygon_problem(points)) is not None:
        raise ValueError(f"{where}: {problem}")
    return points


def _offset_y(surface_y_m: object, where: str) -> float:
    """``surface_y_m`` + ``WATER_OFFSET_M`` (0.005 m below the surface; Lane D addendum 5) in decimal arithmetic
    (0.1 - 0.005 is 0.095, not 0.09500000000000001); the surface and the result must be finite as float32."""
    if not _finite_f32(surface_y_m):
        raise ValueError(f"{where}: surface_y_m must be a number finite as float32, not {surface_y_m!r}")
    y = float(Decimal(repr(surface_y_m)) + Decimal(repr(WATER_OFFSET_M)))
    if not math.isfinite(float32(y)):
        raise ValueError(f"{where}: surface_y_m {surface_y_m!r} plus the offset is not finite as float32")
    return y


def water_surfaces(as_built: object, source: str) -> list[dict[str, Any]]:
    """THE water rule (Lane D addendum 4, section 1; its height, addendum 5): one surface for every hazard of
    ``as_built["hazards"]`` whose ``kind`` is ``"water"``, in the manifest's order, and nothing else (no other kind is
    ever returned, whatever its other fields). Each is ``{hazard_id, source, polygon, surface_y_m, y}``: the hazard's
    ``id``, ``source`` (the manifest key ``as_built`` came from), the ``polygon`` exactly as given ([x, z] pairs; no
    widening, smoothing or reordering), ``surface_y_m`` as given and ``y = surface_y_m + WATER_OFFSET_M`` (0.005 m
    below the surface, addendum 5). An as_built without hazards has none. ValueError for anything malformed: an
    as_built or hazards that is not an object or list, a water hazard without a non-empty string id, with fewer than
    3 [x, z] pairs, a number that is not finite as float32, a polygon the C# triangulator would refuse (not simple, or
    of zero area, on the float32 vertices: ``_polygon_problem``), a missing or non-numeric ``surface_y_m``, or an id
    two water hazards share."""
    if not isinstance(as_built, Mapping):
        raise ValueError(f"{source} must be an object, not {type(as_built).__name__}")
    hazards = as_built.get("hazards")
    if hazards is None:
        return []
    if not isinstance(hazards, (list, tuple)):
        raise ValueError(f"{source}.hazards must be a list, not {type(hazards).__name__}")
    surfaces: list[dict[str, Any]] = []
    for i, hazard in enumerate(hazards):
        where = f"{source}.hazards[{i}]"
        if not isinstance(hazard, Mapping):
            raise ValueError(f"{where} is not an object")
        if hazard.get("kind") != WATER_KIND:
            continue
        hazard_id = hazard.get("id")
        if not isinstance(hazard_id, str) or not hazard_id:
            raise ValueError(f"{where}: a water hazard needs an id (a non-empty string), not {hazard_id!r}")
        where = f"{where} ({hazard_id})"
        polygon = _water_polygon(hazard.get("polygon"), where)
        surface = hazard.get("surface_y_m")
        y = _offset_y(surface, where)
        surfaces.append({"hazard_id": hazard_id, "source": source, "polygon": polygon, "surface_y_m": surface, "y": y})
    ids = [s["hazard_id"] for s in surfaces]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise ValueError(f"{source}: water hazard id {repeated} listed twice")
    return surfaces


def manifest_water_surfaces(evidence_dir: Path, episode: object) -> list[dict[str, Any]]:
    """``water_surfaces`` of the scene ``episode`` builds, from ``<evidence_dir>/build_manifest.json`` (read only; the
    only file read): the as_built named by ``WATER_AS_BUILT``. An episode that is not in that table is ValueError
    ("no as_built known"), never guessed; so is a manifest that is not JSON or has no such object; OSError when the
    file cannot be read."""
    key = WATER_AS_BUILT.get(episode) if isinstance(episode, str) else None
    if key is None:
        raise ValueError(f"no as_built known for the {episode!r} episode (only {sorted(WATER_AS_BUILT)} can be drawn)")
    manifest = json.loads((Path(evidence_dir) / "build_manifest.json").read_text(encoding="utf-8"))
    as_built = manifest.get(key) if isinstance(manifest, dict) else None
    if not isinstance(as_built, dict):
        raise ValueError(f"build_manifest.json has no {key} object")
    return water_surfaces(as_built, key)


def water_job(surfaces: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The job's ``demo_frames.water_surfaces`` for ``surfaces`` (``water_surfaces``' output): exactly the keys of
    ``WATER_SURFACE_KEYS`` (the C# parser refuses any other)."""
    return [{key: surface[key] for key in WATER_SURFACE_KEYS} for surface in surfaces]


def check_water_surfaces(surfaces: object) -> list[dict[str, Any]]:
    """``demo_frames.water_surfaces`` by Task 10's C# parser: a list (it may be empty) of objects with exactly the keys
    ``WATER_SURFACE_KEYS`` (a non-empty string ``hazard_id`` and ``source``, a polygon of at least 3 [x, z] pairs, a
    number ``y`` finite as float32), no ``hazard_id`` twice. Returns a copy; ValueError otherwise."""
    if not isinstance(surfaces, list):
        raise ValueError(f"{WATER_KEY} must be a list, not {surfaces!r}")
    checked: list[dict[str, Any]] = []
    for i, surface in enumerate(surfaces):
        where = f"{WATER_KEY}[{i}]"
        if not isinstance(surface, Mapping) or set(surface) != set(WATER_SURFACE_KEYS):
            keys = sorted(surface) if isinstance(surface, Mapping) else surface
            raise ValueError(f"{where} must be an object with exactly the keys {list(WATER_SURFACE_KEYS)}, not {keys!r}")
        for key in ("hazard_id", "source"):
            if not isinstance(surface[key], str) or not surface[key]:
                raise ValueError(f"{where}.{key} must be a non-empty string, not {surface[key]!r}")
        if not _finite_f32(surface["y"]):
            raise ValueError(f"{where}.y must be a number finite as float32, not {surface['y']!r}")
        checked.append({**surface, "polygon": _water_polygon(surface["polygon"], where)})
    ids = [s["hazard_id"] for s in checked]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise ValueError(f"{WATER_KEY}: hazard_id {repeated} listed twice")
    return checked


def _same_float32(have: object, want: object) -> bool:
    return _is_finite_number(have) and float32(have) == float32(want)  # type: ignore[arg-type]


def _overlay_problems(have: object, want: Mapping[str, Any], where: str) -> list[str]:
    """One frames.json ``visual_overlays`` entry against the surface asked for (the keys of ``WATER_SURFACE_KEYS``
    and the fixed material, shader and colour; ``collider`` and ``in_telemetry`` must be false); never raises."""
    if not isinstance(have, Mapping):
        return [f"{where} is not an object"]
    problems = []
    for key in ("hazard_id", "source"):
        if have.get(key) != want[key]:
            problems.append(f"{where}: {key} {have.get(key)!r}, not {want[key]!r}")
    points, wanted = have.get("polygon"), want["polygon"]
    if isinstance(points, list) and len(points) != len(wanted):
        problems.append(f"{where}: polygon has {len(points)} vertices, not the requested {len(wanted)}")
    elif not (
        isinstance(points, list)
        and all(
            isinstance(p, list) and len(p) == 2 and all(_same_float32(a, b) for a, b in zip(p, w, strict=True))
            for p, w in zip(points, wanted, strict=True)
        )
    ):
        problems.append(f"{where}: polygon differs from the requested one")
    if not _same_float32(have.get("y"), want["y"]):
        problems.append(f"{where}: y {have.get('y')!r}, not the requested {want['y']!r}")
    for key, fixed in (("material", WATER_MATERIAL), ("shader", WATER_SHADER)):
        if have.get(key) != fixed:
            problems.append(f"{where}: {key} {have.get(key)!r}, not {fixed!r}")
    color = have.get("color")
    if not (
        isinstance(color, list)
        and len(color) == len(WATER_COLOR)
        and all(_same_float32(a, b) for a, b in zip(color, WATER_COLOR, strict=True))
    ):
        problems.append(f"{where}: color {color!r}, not {list(WATER_COLOR)!r}")
    triangles = have.get("triangles")
    if not (isinstance(triangles, int) and not isinstance(triangles, bool) and triangles >= 1):
        problems.append(f"{where}: triangles {triangles!r} is not a positive integer")
    for key in ("collider", "in_telemetry"):
        if have.get(key) is not False:
            problems.append(f"{where}: {key} {have.get(key)!r}, not False")
    return problems


def overlay_problems(meta: Mapping[str, Any], surfaces: Iterable[Mapping[str, Any]] | None) -> list[str]:
    """What is wrong with one camera's frames.json ``visual_overlays`` against the surfaces asked for
    (``water_surfaces``' output or its job form; only the job keys are read). ``None``: no surface was asked for, so
    the key must be absent. A list (it may be empty): the key must be a list with one entry per surface, in order, each
    with the hazard id, source, polygon (every number to float32, the vertices in the order asked) and y asked for,
    ``WATER_MATERIAL``, ``WATER_SHADER``, ``WATER_COLOR`` (to float32), a positive triangle count and ``collider`` and
    ``in_telemetry`` false. Never raises."""
    present = OVERLAYS_KEY in meta
    if surfaces is None:
        return [f"{OVERLAYS_KEY} is there, but no water surface was requested"] if present else []
    wanted = list(surfaces)
    if not present:
        return [f"no {OVERLAYS_KEY}, but the job asked for {len(wanted)} water surface(s)"]
    have = meta[OVERLAYS_KEY]
    if not isinstance(have, list):
        return [f"{OVERLAYS_KEY} is not a list"]
    if len(have) != len(wanted):
        return [f"{OVERLAYS_KEY} has {len(have)} entries, the job asked for {len(wanted)}"]
    problems: list[str] = []
    for i, (got, want) in enumerate(zip(have, wanted, strict=True)):
        problems += _overlay_problems(got, want, f"{OVERLAYS_KEY}[{i}] ({want['hazard_id']})")
    return problems


def canonical_redress_layers(layers: Iterable[str]) -> list[str]:
    """``layers`` (names of ``REDRESS_LAYER_NAMES``) in the canonical order: the order the capture's ``kept`` is written in."""
    asked = set(layers)
    return [name for name in REDRESS_LAYER_NAMES if name in asked]


def check_redress_layers(layers: object) -> list[str]:
    """``demo_frames.redress_layers`` by the C# parser (``DemoRedressLayersV3.Check``): a non-empty list of distinct names of
    ``REDRESS_LAYER_NAMES``, and the gear needs an avatar (``gear_humanoid`` needs ``humanoid``; ``gear_pedestrian`` needs
    ``pedestrian`` or ``humanoid``). Returns a copy in the CANONICAL order (``canonical_redress_layers``), whatever order
    was given: the capture writes ``kept`` in that order and the job asks in it. ValueError otherwise (an explicit null too)."""
    if not isinstance(layers, (list, tuple)) or not layers:
        raise ValueError(f"{REDRESS_LAYERS_KEY} must be a non-empty list of layer names, not {layers!r}")
    unknown = [name for name in layers if not isinstance(name, str) or name not in REDRESS_LAYER_NAMES]
    if unknown:
        raise ValueError(f"{REDRESS_LAYERS_KEY}: {unknown!r} is not one of {list(REDRESS_LAYER_NAMES)}")
    repeated = sorted({name for name in layers if list(layers).count(name) > 1})
    if repeated:
        raise ValueError(f"{REDRESS_LAYERS_KEY}: {repeated} listed twice")
    for gear, needs in REDRESS_GEAR_NEEDS.items():
        if gear in layers and not any(name in layers for name in needs):
            raise ValueError(
                f"{REDRESS_LAYERS_KEY}: {gear} needs {' or '.join(needs)} (the gear is worn by the avatar)"
            )
    return canonical_redress_layers(layers)


def redress_layer_unknown_keys(record: object) -> list[str]:
    """The keys of a capture's frames.json ``redress_layers`` record that the contract (``REDRESS_LAYER_KEYS``) does not have,
    sorted; ``[]`` for a record without any (and for anything that is not an object: ``redress_layers_problems`` says so).
    The rule behind "nothing a capture adds is delivered unseen": what copies or reuses the record (``video.wp10_render``'s
    deliverable, ``video.wp10_fig2``'s ``--reuse-parent``) makes a non-empty list a Defect / a stop there. It is not part of
    ``redress_layers_problems``, which ``camera_frames_report`` applies to every launch: a capture that adds a key is one
    systematic change, not five retried launches."""
    return sorted(set(record) - set(REDRESS_LAYER_KEYS)) if isinstance(record, Mapping) else []


def redress_layers_problems(meta: Mapping[str, Any], layers: Sequence[str] | None) -> list[str]:
    """What is wrong with one camera's frames.json ``redress_layers`` against the layers asked for. ``None``: no layer was
    asked for, so the key must be absent (Task 18: absent without the job key). A list: the key must be an object whose
    ``kept`` is exactly those layers in the canonical order (``canonical_redress_layers``; the request is normalised to it, as
    the capture does) and whose ``REDRESS_LAYER_COUNTS`` are counts (integers >= 0, not bool); other keys are recorded, not
    checked here (``redress_layer_unknown_keys`` is the rule for them). Never raises."""
    present = REDRESS_LAYERS_KEY in meta
    if layers is None:
        return [f"{REDRESS_LAYERS_KEY} is there, but no redress layer was requested"] if present else []
    wanted = canonical_redress_layers(layers)
    if not present:
        return [f"no {REDRESS_LAYERS_KEY}, but the job asked for {wanted}"]
    have = meta[REDRESS_LAYERS_KEY]
    if not isinstance(have, Mapping):
        return [f"{REDRESS_LAYERS_KEY} is not an object"]
    problems = []
    if have.get("kept") != wanted:
        problems.append(f"{REDRESS_LAYERS_KEY}.kept {have.get('kept')!r}, not the requested {wanted!r}")
    for key in REDRESS_LAYER_COUNTS:
        value = have.get(key)
        if not (isinstance(value, int) and not isinstance(value, bool) and value >= 0):
            problems.append(f"{REDRESS_LAYERS_KEY}.{key} {value!r} is not a count (an integer >= 0)")
    return problems


def read_playback(directory: Path) -> dict[str, Any]:
    """``<directory>/playback.json`` as written by the capture (``PLAYBACK_SCHEMA``). ValueError (also
    for a missing file or bad JSON) when it is unreadable or not an object."""
    try:
        doc = json.loads((Path(directory) / PLAYBACK_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"unreadable ({type(exc).__name__})") from None
    if not isinstance(doc, dict):
        raise ValueError("not a JSON object")
    return doc


def playback_problems(directory: Path, stored: Mapping[str, Path]) -> tuple[list[str], dict[str, Any]]:
    """What is wrong with ``<directory>/playback.json`` against the stored telemetry (``stored``: the
    stored ``actors.csv`` and ``rotations.csv`` by ``PLAYBACK_TELEMETRY`` key): the schema, and for each
    file the sha256 the capture read (``PLAYBACK_KEYS['telemetry']``) must be the stored file's. Returns
    the problems and a small record of the file (its sha256 and the telemetry entries it names)."""
    problems: list[str] = []
    record: dict[str, Any] = {"path": str(Path(directory) / PLAYBACK_FILE), "sha256": None, "telemetry": None}
    try:
        doc = read_playback(directory)
        record["sha256"] = file_sha256(Path(directory) / PLAYBACK_FILE)
    except ValueError as exc:
        return [str(exc)], record
    if doc.get("schema_version") != PLAYBACK_SCHEMA:
        problems.append(f"schema_version {doc.get('schema_version')!r}, not {PLAYBACK_SCHEMA!r}")
    named = doc.get(PLAYBACK_KEYS["telemetry"])
    record["telemetry"] = named
    for key in PLAYBACK_TELEMETRY:
        entry = named.get(key) if isinstance(named, dict) else None
        have = entry.get("sha256") if isinstance(entry, dict) else None
        try:
            want = file_sha256(Path(stored[key]))
        except OSError as exc:
            problems.append(f"the stored {key} file is unreadable ({type(exc).__name__})")
            continue
        if have != want:
            problems.append(f"{key}: the capture read a file with sha256 {have!r}, the stored file has {want}")
    return problems, record


def camera_frames_report(
    frames_dir: Path,
    episodes: list[str],
    captured: list[str],
    cameras: list[Mapping[str, Any]],
    size: tuple[int, int] = FRAME_SIZE,
    fps: int = FRAME_FPS,
    playback: Mapping[str, Path] | None = None,
    water_surfaces: Iterable[Mapping[str, Any]] | None = None,
    redress_layers: Sequence[str] | None = None,
) -> dict[str, Any]:
    """``frames_report`` for the WP10 camera layout: ``<episode>/<camera>/frame_<k:06d>.png`` and
    ``<episode>/<camera>/frames.json`` for every captured episode and camera, nothing else.

    For each episode of ``captured`` and each camera: frames.json (``CAMERA_FRAMES_SCHEMA``, camera,
    episode, a framing allowed for the requested one, fps, ``stride_frames``, size, count = the
    files, indices = the requested ones), the requested frame files (``"all"`` =
    ``expected_frame_count(fps)``) all there, every PNG of the size; for a top_down_fit camera
    Task 4's ``bounds_source``, ``orientation`` and image axes (``_top_problems``: what the request
    determines, and the requested box to float32 rounding). Other frames.json keys (the pose, the
    follow fallback's ``bounds_source``, ...) are recorded, not checked. The other episodes of
    ``episodes`` have no directory, and no other file or directory is under ``frames_dir``. Never
    raises on bad frames; ``ok`` is true only without problems.

    ``playback`` (Task 8; the stored ``actors.csv`` / ``rotations.csv`` by ``PLAYBACK_TELEMETRY`` key):
    the ``hazard`` episode must be captured and carry ``playback.json`` (``playback_problems``); the
    report's ``playback`` says what was read.

    ``water_surfaces`` (Round 4; the surfaces the job asked for, ``water_surfaces``' output or its job form, ``[]``
    allowed): every camera's frames.json must carry ``visual_overlays`` for exactly those surfaces
    (``overlay_problems``); ``None`` (no water asked for): the key must be absent.

    ``redress_layers`` (Round 7; the job's ``demo_frames.redress_layers``): every camera's frames.json must carry
    ``redress_layers`` with ``kept`` exactly those layers (``redress_layers_problems``); ``None``: the key must be absent.
    """
    check_frame_fps(fps)
    frames_dir = Path(frames_dir)
    water = None if water_surfaces is None else list(water_surfaces)
    report: dict[str, Any] = {
        "dir": str(frames_dir),
        "layout": "cameras",
        "episodes": {},
        "not_captured": [e for e in episodes if e not in captured],
        "problems": [],
    }
    problems: list[str] = report["problems"]
    if not frames_dir.is_dir():
        problems.append(f"no frames directory {frames_dir}")
        report["ok"] = False
        return report
    expected_files: set[str] = set()
    expected_dirs: set[str] = set()
    if playback is not None:
        report["playback"] = None
        if PLAYBACK_EPISODE not in captured:
            problems.append(f"playback needs the {PLAYBACK_EPISODE} episode captured")
        else:
            expected_files.add(f"{PLAYBACK_EPISODE}/{PLAYBACK_FILE}")
            found, report["playback"] = playback_problems(frames_dir / PLAYBACK_EPISODE, playback)
            problems.extend(f"{PLAYBACK_EPISODE}/{PLAYBACK_FILE}: {problem}" for problem in found)
    for episode in captured:
        expected_dirs.add(episode)
        report["episodes"][episode] = {}
        for camera in cameras:
            where = f"{episode}/{camera['name']}"
            expected_dirs.add(where)
            expected_files.add(f"{where}/frames.json")
            expected_files.update(f"{where}/frame_{k:06d}.png" for k in camera_indices(camera, fps))
            entry = _camera_entry(
                frames_dir / episode / camera["name"], episode, camera, size, fps, problems, water, redress_layers
            )
            if entry is not None:
                report["episodes"][episode][camera["name"]] = entry
    skip: list[str] = []  # unexpected directories: nothing below one is listed again
    for path in sorted(frames_dir.rglob("*")):
        relative = path.relative_to(frames_dir).as_posix()
        if any(relative.startswith(f"{directory}/") for directory in skip):
            continue
        is_dir = path.is_dir()
        if relative in (expected_dirs if is_dir else expected_files):
            continue
        if is_dir:
            skip.append(relative)
        if is_dir and relative in report["not_captured"]:
            problems.append(f"{relative}: not captured, but has a directory")
            continue
        owner = relative.rpartition("/")[0] or "frames"
        problems.append(f"{owner}: unexpected {'directory' if is_dir else 'file'} {relative}")
    report["ok"] = not problems
    return report
