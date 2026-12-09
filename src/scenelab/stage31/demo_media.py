"""Demo media (DEC-114): the frames Unity writes for a demo episode become one playable file per episode.

The demo is outside the gate.  Unity renders frames only when the job carries ``demo_frames`` (which only a capturing
demo executor writes); here the PNG sequences are turned into animated GIFs with Pillow (this environment's Pillow has
no animated WebP and there is no ffmpeg).  Layout, agreed with the Unity side::

    <dir>/<episode>/frame_000000.png ...   episode in hazard | control | forced_entry
    <dir>/<episode>/frames.json            {"fps": 25, "count": N, "width": W, "height": H}
    <dir>/<episode>.gif                    written here
    <dir>/media-manifest.json              written here (file, sha256, frames, fps; problems)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

from PIL import Image

from scenelab.contracts.common import sha256_hex

DEFAULT_FRAME_REQUEST: Final[dict[str, int]] = {
    "fps": 25,
    "width": 960,
    "height": 540,
    "max_frames": 1500,
}
MANIFEST_NAME: Final = "media-manifest.json"
DEFAULT_MEDIA_ROOT: Final = Path("/data/scenelab-tmp/demo-media")
GIF_WIDTH: Final = (
    640  # a GIF keeps every frame as a palette image: 640 wide keeps a 30 s episode manageable
)


def demo_media_directory(out: Path, media_dir: Path | None, *, disabled: bool) -> Path | None:
    """Where a demo keeps its frames and playable files: ``--media-dir``, else ``/data/.../<demo out name>``."""
    if disabled:
        return None
    return media_dir if media_dir is not None else DEFAULT_MEDIA_ROOT / out.resolve().name


def demo_frames_request(directory: Path) -> dict[str, Any]:
    """The ``demo_frames`` job key: where Unity writes frames, and at what size and rate."""
    return {"dir": str(directory), **DEFAULT_FRAME_REQUEST}


def _episode_gif(directory: Path, frames: list[Path], fps: int, target: Path) -> None:
    images = []
    for path in frames:
        with Image.open(path) as source:
            image = source.convert("RGB")
        if image.width > GIF_WIDTH:
            image = image.resize((GIF_WIDTH, round(image.height * GIF_WIDTH / image.width)))
        images.append(image.quantize(colors=256, method=Image.Quantize.MEDIANCUT))
    images[0].save(
        target,
        format="GIF",
        save_all=True,
        append_images=images[1:],
        duration=round(1000 / fps),
        loop=0,
        optimize=False,
    )


def build_episode_media(directory: Path) -> dict[str, Any]:
    """Build ``<episode>.gif`` for every episode directory with a complete frame sequence; write the manifest."""
    episodes: list[dict[str, Any]] = []
    problems: list[str] = []
    for episode in (
        sorted(path for path in directory.iterdir() if path.is_dir()) if directory.is_dir() else []
    ):
        index = episode / "frames.json"
        if not index.is_file():
            continue
        try:
            meta = json.loads(index.read_text(encoding="utf-8"))
            fps = int(meta["fps"])
            declared = int(meta["count"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"{episode.name}: unreadable frames.json ({type(exc).__name__})")
            continue
        frames = sorted(episode.glob("frame_*.png"))
        if declared <= 0 or len(frames) != declared or fps <= 0:
            problems.append(
                f"{episode.name}: {len(frames)} frames on disk, {declared} declared at {fps} fps"
            )
            continue
        target = directory / f"{episode.name}.gif"
        _episode_gif(episode, frames, fps, target)
        episodes.append(
            {
                "episode": episode.name,
                "file": target.name,
                "sha256": sha256_hex(target.read_bytes()),
                "frames": declared,
                "fps": fps,
            }
        )
    if not episodes and not problems:
        problems.append("no episode frames under the media directory")
    manifest: dict[str, Any] = {"episodes": episodes, "problems": problems}
    if directory.is_dir():
        (directory / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return manifest


__all__ = [
    "DEFAULT_FRAME_REQUEST",
    "DEFAULT_MEDIA_ROOT",
    "MANIFEST_NAME",
    "build_episode_media",
    "demo_frames_request",
    "demo_media_directory",
]
