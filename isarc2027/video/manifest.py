"""Clip manifest: ``video/clips.yaml`` -> validated, immutable ``Clip`` objects.

The top-level ``clips:`` list holds the single clips (tier 1..3, in the plan's table order).
The ``final:`` block (the overall demo) is a separate section and is not returned here.
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

CLIPS_PATH = Path(__file__).with_name("clips.yaml")
RQS = ("RQ1", "RQ2", "RQ3", "all")

_REQUIRED = ("id", "tier", "rq", "source", "layout")
_OPTIONAL = ("window", "speed", "overlays")


def _freeze(value: Any) -> Any:
    """Mappings become read-only views and lists become tuples, recursively."""
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


@dataclass(frozen=True)
class Clip:
    """One clip of the manifest.

    ``window``: ``(start, end)`` seconds into the replay, or None (decided at production).
    ``speed``: playback speed, 1.0 = real time. ``overlays``: field specs for
    ``video.overlay.overlay_lines`` (a dotted path, or a ``(label, path)`` pair).
    """

    id: str
    tier: int
    rq: str
    source: Mapping[str, Any]
    layout: Mapping[str, Any]
    window: "tuple[float, float] | None" = None
    speed: float = 1.0
    overlays: "tuple[Any, ...]" = ()

    def __hash__(self) -> int:
        return hash(self.id)  # the generated hash would fail on the read-only mappings

    def __post_init__(self) -> None:
        # Frozen means frozen: containers handed to the constructor are copied into immutable ones.
        object.__setattr__(self, "source", _freeze(self.source))
        object.__setattr__(self, "layout", _freeze(self.layout))
        if self.window is not None:
            object.__setattr__(self, "window", tuple(float(v) for v in self.window))
        object.__setattr__(self, "speed", float(self.speed))
        object.__setattr__(self, "overlays", _freeze(self.overlays))


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_overlay(spec: Any) -> bool:
    if isinstance(spec, str):
        return True
    return isinstance(spec, (list, tuple)) and len(spec) == 2 and all(isinstance(x, str) for x in spec)


def _build(raw: Any, index: int) -> Clip:
    if not isinstance(raw, Mapping):
        raise ValueError(f"clips[{index}]: expected a mapping, got {type(raw).__name__}")
    cid = raw.get("id")
    if not isinstance(cid, str) or not cid:
        raise ValueError(f"clips[{index}]: missing or invalid id")

    def bad(why: str) -> ValueError:
        return ValueError(f"clip {cid!r}: {why}")

    missing = [k for k in _REQUIRED if k not in raw]
    if missing:
        raise bad(f"missing {', '.join(missing)}")
    unknown = sorted(set(raw) - set(_REQUIRED) - set(_OPTIONAL))
    if unknown:
        raise bad(f"unknown keys {', '.join(map(str, unknown))}")

    tier = raw["tier"]
    if not isinstance(tier, int) or isinstance(tier, bool) or not 1 <= tier <= 3:
        raise bad(f"tier must be 1, 2 or 3, got {tier!r}")
    if raw["rq"] not in RQS:
        raise bad(f"rq must be one of {', '.join(RQS)}, got {raw['rq']!r}")
    for key in ("source", "layout"):
        if not isinstance(raw[key], Mapping):
            raise bad(f"{key} must be a mapping")

    speed = raw.get("speed", 1.0)
    if not _number(speed) or speed <= 0:
        raise bad(f"speed must be a positive number, got {speed!r}")

    window = raw.get("window")
    if window is not None:
        ok = isinstance(window, (list, tuple)) and len(window) == 2 and all(_number(v) for v in window)
        if not ok or not 0 <= window[0] < window[1]:
            raise bad(f"window must be null or [start, end] with 0 <= start < end, got {window!r}")

    overlays = raw.get("overlays", [])
    if not isinstance(overlays, (list, tuple)) or not all(_check_overlay(s) for s in overlays):
        raise bad(f"overlays must be a list of dotted paths or [label, path] pairs, got {overlays!r}")

    return Clip(cid, tier, raw["rq"], raw["source"], raw["layout"], window, speed, overlays)


def load_clips(path: "str | Path") -> list[Clip]:
    """Read and validate the ``clips:`` list of a manifest; ValueError names the offending clip."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, Mapping) or not isinstance(data.get("clips"), list):
        raise ValueError(f"{path}: expected a top-level 'clips:' list")
    clips = [_build(raw, i) for i, raw in enumerate(data["clips"])]
    seen: set[str] = set()
    for clip in clips:
        if clip.id in seen:
            raise ValueError(f"duplicate clip id {clip.id!r}")
        seen.add(clip.id)
    return clips


def production_order(clips: Iterable[Clip]) -> list[Clip]:
    """Tier 1 first, then 2, then 3; manifest order within a tier."""
    return sorted(clips, key=lambda c: c.tier)


def cut_list(clips: Iterable[Clip], done: Iterable[str]) -> list[Clip]:
    """Clips not yet done, in the order to cut them if time runs out: tier 3 first."""
    finished = set(done)
    return sorted((c for c in clips if c.id not in finished), key=lambda c: -c.tier)
