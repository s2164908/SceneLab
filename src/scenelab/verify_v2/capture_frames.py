"""Readers of the episode's canonical triplets and the measurements built on them (S3-B30; 05 §11.3, §12.1).

The Unity capture (``EpisodeCapture.cs``) writes, per canonical frame, ``canonical/<camera>_t<tt>.png``, the linear EXR
(``.exr``: half float, ZIP compression, the scene's fixed exposure 2^EV applied) and the label mask (``_mask.png``: one
8-bit value per pixel, the capture profile's ``mask_labels``, ``MASK_LABELS``), and lists them in ``capture/frames.json``
(``kind`` ``canonical``, keys ``file``, ``exr``, ``mask``, ``exposure_ev``, the camera matrices). Every image's pixel
origin is its top-left corner.

What is read here:

* ``read_exr`` and ``read_mask``: the arrays (rows from the top);
* ``mask_stats``: per-label pixel counts, shares and bounding boxes of one frame, and the robot's visibility (the S*
  tool ``read_mask_stats`` and MA's evidence);
* ``view_regions``: the required-view proposal's measurements (``docs/stage3/capture_label_masks.md``), REPORT ONLY:
  for each required view at each canonical time, the floor region the camera is aimed at (a fixed camera's target
  region, the start or goal region whose centre it looks at; the chase rig's 2 x 2 m square around its aim point),
  projected into the frame with the logged matrices, and what the mask shows there; with the EXR's median luminance
  over the region's floor pixels (05 §11.3's exposure statistic). ``H.required_views`` and ``H.exposure_window`` stay
  as the registry has them (the rule is the operator's decision at G1c); nothing here feeds a gate;
* ``required_views_verdict``: the required-view rule, DEC-57 (26 Oct; operator bundle item 5,
  ``docs/stage3/required_view_gate_proposal.md``): a fixed view must see its aimed-at region at t = 0, the chase rig
  must show the robot in enough canonical frames. ``required_views_ok`` gives ``H.required_views`` its value, with
  the thresholds of its registry entry.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import OpenEXR
from PIL import Image, ImageDraw

from scenelab.contracts.v2.capture import MASK_LABELS
from scenelab.contracts.v2.common import AabbXZ
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.verify_v2.registry import STATIC

LABEL_NAMES: Final[dict[int, str]] = {v: k for k, v in MASK_LABELS.items()}
# Labels that count as seeing the aimed-at floor region: the floor itself, or what stands on it and belongs there.
SEEN_LABELS: Final = ("floor", "feature", "robot", "mover", "prop")
CHASE_SQUARE_M: Final = 2.0


@dataclass(frozen=True)
class CanonicalFrame:
    camera: str
    t: float
    png: Path
    exr: Path | None
    mask: Path | None
    width: int
    height: int
    view: np.ndarray
    proj: np.ndarray
    exposure_ev: float | None

    @property
    def label(self) -> str:
        """``<camera>_t<seconds>``: the label the cells' frames carry."""
        return f"{self.camera}_t{self.t:g}"


def load_index(capture: Path) -> dict[str, Any]:
    index: dict[str, Any] = json.loads((capture / "frames.json").read_text(encoding="utf-8"))
    return index


def index_problems(index: dict[str, Any]) -> list[str]:
    """What makes the index's masks unreadable with this module's label table."""
    labels = index.get("mask_labels")
    if labels is None:
        return ["frames.json lists no mask_labels (a capture before the label masks)"]
    if labels != MASK_LABELS:
        return [f"frames.json's mask_labels {labels} differ from the profile's {MASK_LABELS}"]
    return []


def canonical_frames(capture: Path, index: dict[str, Any] | None = None) -> list[CanonicalFrame]:
    """The capture's canonical frames, in time then camera order."""
    index = load_index(capture) if index is None else index
    out: list[CanonicalFrame] = []
    for s in index.get("samples", []):
        if s.get("kind") != "canonical":
            continue
        out.append(
            CanonicalFrame(
                camera=str(s["camera"]),
                t=float(s["t"]),
                png=capture / s["file"],
                exr=capture / s["exr"] if s.get("exr") else None,
                mask=capture / s["mask"] if s.get("mask") else None,
                width=int(s["width"]),
                height=int(s["height"]),
                view=np.array(s["world_to_camera"], dtype=float).reshape(4, 4),
                proj=np.array(s["projection"], dtype=float).reshape(4, 4),
                exposure_ev=None if s.get("exposure_ev") is None else float(s["exposure_ev"]),
            )
        )
    out.sort(key=lambda f: (f.t, f.camera))
    return out


def read_exr(path: Path) -> np.ndarray:
    """The EXR's linear RGB as float32, shape (height, width, 3), rows from the top."""
    with OpenEXR.File(str(path), separate_channels=True) as frame:
        channels = frame.channels()
        rgb = [np.asarray(channels[c].pixels, dtype=np.float32) for c in ("R", "G", "B")]
    return np.stack(rgb, axis=-1)


def read_mask(path: Path) -> np.ndarray:
    """The label mask as uint8, shape (height, width), rows from the top."""
    with Image.open(path) as image:
        if image.mode in ("L", "P", "I;16", "I"):
            return np.asarray(image).astype(np.uint8)
        return np.asarray(image.convert("L")).astype(np.uint8)


def luminance(rgb: np.ndarray) -> np.ndarray:
    """Rec. 709 linear luminance (05 §11.3)."""
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _bbox(selected: np.ndarray) -> list[int] | None:
    rows, cols = np.nonzero(selected)
    if rows.size == 0:
        return None
    return [int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())]


def label_stats(mask: np.ndarray) -> dict[str, dict[str, Any]]:
    """Per label: pixel count, share of the frame and bounding box [x0, y0, x1, y1] (labels with no pixel omitted)."""
    total = mask.size
    out: dict[str, dict[str, Any]] = {}
    values, counts = np.unique(mask, return_counts=True)
    for value, count in zip(values.tolist(), counts.tolist(), strict=True):
        name = LABEL_NAMES.get(int(value), f"unknown_{value}")
        out[name] = {
            "pixels": int(count),
            "share": round(count / total, 6),
            "bbox": _bbox(mask == value),
        }
    return out


def mask_stats(capture: Path, frame: str) -> dict[str, Any]:
    """Per-label pixel counts, shares and bounding boxes of one canonical frame (``<camera>_t<seconds>``) and the
    robot's visibility: its pixel count and whether its pixels touch the frame's border (a cropped robot)."""
    if not (capture / "frames.json").is_file():
        return {"error": "no capture/frames.json: the candidate recorded no frames"}
    index = load_index(capture)
    problems = index_problems(index)
    frames = {f.label: f for f in canonical_frames(capture, index)}
    if frame not in frames:
        return {"error": f"no canonical frame {frame!r}; frames: {sorted(frames)}"}
    f = frames[frame]
    if problems or f.mask is None or not f.mask.is_file():
        return {"error": "; ".join(problems) or f"{frame}: no label mask"}
    mask = read_mask(f.mask)
    robot = mask == MASK_LABELS["robot"]
    border = np.zeros_like(robot)
    border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
    return {
        "frame": frame,
        "width": int(mask.shape[1]),
        "height": int(mask.shape[0]),
        "labels": label_stats(mask),
        "robot": {
            "visible": bool(robot.any()),
            "pixels": int(robot.sum()),
            "touches_border": bool((robot & border).any()),
        },
    }


# --- the required-view proposal (report only) --------------------------------------------------------------------
def _project(points_xz: list[tuple[float, float]], f: CanonicalFrame) -> np.ndarray | None:
    """A floor polygon (y = 0) in the frame's pixels, clipped at the near plane (``shadows._to_pixels``)."""
    from scenelab.verify_v2.shadows import _to_pixels

    return _to_pixels(np.array(points_xz, dtype=float), f.view, f.proj, f.width, f.height, 0.05)


def _polygon_mask(poly: np.ndarray | None, width: int, height: int) -> np.ndarray:
    from scenelab.verify_v2.shadows import _clip_rect

    image = Image.new("1", (width, height), 0)
    if poly is not None and len(poly) >= 3:
        clipped = _clip_rect(poly, -width, -height, 2 * width, 2 * height)
        if len(clipped) >= 3:
            ImageDraw.Draw(image).polygon([(float(u), float(v)) for u, v in clipped], fill=1)
    return np.asarray(image, dtype=bool)


def _aim_point(f: CanonicalFrame) -> tuple[float, float] | None:
    """Where the camera's optical axis meets the floor plane y = 0."""
    rot = f.view[:3, :3]
    eye = -rot.T @ f.view[:3, 3]
    forward = -rot[2, :]  # the camera looks down its -z axis
    if forward[1] >= -1e-6:
        return None
    s = -eye[1] / forward[1]
    if s <= 0:
        return None  # the camera is below the floor plane (a robot that fell through it, with the chase rig following)
    hit = eye + s * forward
    return float(hit[0]), float(hit[2])


def _corners(r: AabbXZ) -> list[tuple[float, float]]:
    return [(r.min_x, r.min_z), (r.max_x, r.min_z), (r.max_x, r.max_z), (r.min_x, r.max_z)]


def aimed_region(f: CanonicalFrame, goal: GoalSpec) -> tuple[str, list[tuple[float, float]]] | None:
    """The floor region a camera is aimed at: the chase rig's square around its aim point; for a fixed camera the
    start or goal region whose centre is nearer its aim point (the profile aims each fixed camera at one of them)."""
    aim = _aim_point(f)
    if aim is None:
        return None
    if f.camera == "chase":
        h = CHASE_SQUARE_M / 2
        x, z = aim
        return "chase_square", [(x - h, z - h), (x + h, z - h), (x + h, z + h), (x - h, z + h)]
    robot = goal.robot_obligation().params
    regions = {"start_region": robot.start_region, "goal_region": robot.goal_region}

    def gap(r: AabbXZ) -> float:
        return float(np.hypot((r.min_x + r.max_x) / 2 - aim[0], (r.min_z + r.max_z) / 2 - aim[1]))

    name = min(regions, key=lambda k: (gap(regions[k]), k))
    return name, _corners(regions[name])


def view_regions(capture: Path, goal: GoalSpec) -> list[dict[str, Any]]:
    """For every required view at every canonical time: the aimed-at region's pixels in the frame, the share the
    mask shows as floor or an occupant (``SEEN_LABELS``), the share hidden by walls, the robot's pixels in the whole
    frame, and the EXR's median luminance over the region's floor pixels. Report only."""
    index = load_index(capture)
    if index_problems(index):
        return []
    out: list[dict[str, Any]] = []
    for f in canonical_frames(capture, index):
        if f.camera not in goal.required_views or f.mask is None or not f.mask.is_file():
            continue
        mask = read_mask(f.mask)
        entry: dict[str, Any] = {
            "frame": f.label,
            "camera": f.camera,
            "t": f.t,
            "robot_px": int((mask == MASK_LABELS["robot"]).sum()),
        }
        region = _region_measures(f, mask, goal)
        if region is not None:
            floor = region.pop("_floor")
            region.pop("_surface")
            entry.update(region)
            if f.exr is not None and f.exr.is_file() and floor.any():
                entry["floor_median_luminance"] = round(
                    float(np.median(luminance(read_exr(f.exr))[floor])), 6
                )
        out.append(entry)
    return out


def _region_measures(f: CanonicalFrame, mask: np.ndarray, goal: GoalSpec) -> dict[str, Any] | None:
    """The aimed-at region of one frame and what its mask shows there (``_floor`` and ``_surface``: the region's
    floor pixels, and its floor and feature pixels, for the exposure statistic)."""
    region = aimed_region(f, goal)
    if region is None:
        return None
    name, corners = region
    inside = _polygon_mask(_project(corners, f), f.width, f.height)
    n = int(inside.sum())
    seen = np.isin(mask, [MASK_LABELS[k] for k in SEEN_LABELS]) & inside
    walls = (mask == MASK_LABELS["wall"]) & inside
    return {
        "region": name,
        "region_px": n,
        "seen_share": round(int(seen.sum()) / n, 6) if n else None,
        "wall_share": round(int(walls.sum()) / n, 6) if n else None,
        "_floor": (mask == MASK_LABELS["floor"]) & inside,
        "_surface": np.isin(mask, [MASK_LABELS["floor"], MASK_LABELS["feature"]]) & inside,
    }


# --- the required-view rule (DEC-57, operator bundle item 5) ------------------------------------------------------------
@dataclass(frozen=True)
class RequiredViewRule:
    """The rule's thresholds (calibration r1, the proposal's): a fixed view's aimed-at region must project to
    ``min_region_px`` pixels and the mask must show ``min_seen_share`` of it as floor or an occupant at t = 0; the
    chase rig must show ``chase_min_robot_px`` robot pixels in ``chase_min_frames`` of its canonical frames."""

    min_region_px: int = 200
    min_seen_share: float = 0.25
    chase_min_robot_px: int = 1000
    chase_min_frames: int = 2


def _registry_rule() -> RequiredViewRule:
    gate = next(g for g in STATIC if g.gate == "H.required_views")
    assert gate.threshold is not None
    return RequiredViewRule(
        min_region_px=int(gate.params["min_region_px"]),
        min_seen_share=gate.threshold,
        chase_min_robot_px=int(gate.params["chase_min_robot_px"]),
        chase_min_frames=int(gate.params["chase_min_frames"]),
    )


REQUIRED_VIEW_RULE_V1: Final = _registry_rule()
"""The enforced rule: ``H.required_views``'s registry entry (DEC-57)."""


def _fixed_view(f: CanonicalFrame | None, goal: GoalSpec, rule: RequiredViewRule) -> dict[str, Any]:
    if f is None or f.mask is None or not f.mask.is_file():
        return {"passed": False, "reason": "no t = 0 frame with a label mask"}
    measured = _region_measures(f, read_mask(f.mask), goal)
    if measured is None:
        return {"passed": False, "reason": "the camera's optical axis does not meet the floor"}
    surface = measured.pop("_surface")
    measured.pop("_floor")
    if f.exr is not None and f.exr.is_file() and surface.any():
        measured["surface_median_luminance"] = round(
            float(np.median(luminance(read_exr(f.exr))[surface])), 6
        )
    seen = measured["seen_share"] or 0.0
    ok = measured["region_px"] >= rule.min_region_px and seen >= rule.min_seen_share
    reason = None
    if measured["region_px"] < rule.min_region_px:
        reason = (
            f"the aimed-at region projects to {measured['region_px']} px (< {rule.min_region_px})"
        )
    elif seen < rule.min_seen_share:
        reason = f"{seen:.3f} of the aimed-at region is seen (< {rule.min_seen_share}); walls hide {measured['wall_share']}"
    return {**measured, "passed": ok, **({"reason": reason} if reason else {})}


def _chase_view(frames: list[CanonicalFrame], rule: RequiredViewRule) -> dict[str, Any]:
    counts = [
        int((read_mask(f.mask) == MASK_LABELS["robot"]).sum())
        if f.mask is not None and f.mask.is_file()
        else 0
        for f in frames
    ]
    shown = sum(1 for c in counts if c >= rule.chase_min_robot_px)
    ok = shown >= rule.chase_min_frames
    out: dict[str, Any] = {"robot_px": counts, "frames_showing_robot": shown, "passed": ok}
    if not ok:
        out["reason"] = (
            f"the robot shows {rule.chase_min_robot_px} px in {shown} of {len(counts)} frames "
            f"(< {rule.chase_min_frames})"
        )
    return out


def required_views_verdict(
    capture: Path, goal: GoalSpec, rule: RequiredViewRule = REQUIRED_VIEW_RULE_V1
) -> dict[str, Any]:
    """``H.required_views`` (DEC-57): every required fixed camera sees its aimed-at region at t = 0, and
    a required chase rig shows the robot in enough canonical frames. A missing frame or mask fails its view."""
    if not (capture / "frames.json").is_file():
        return {
            "passed": False,
            "rule": asdict(rule),
            "views": {},
            "reasons": ["no capture/frames.json"],
        }
    index = load_index(capture)
    problems = index_problems(index)
    if problems:
        return {"passed": False, "rule": asdict(rule), "views": {}, "reasons": problems}
    frames = canonical_frames(capture, index)
    views: dict[str, Any] = {}
    for camera in goal.required_views:
        mine = [f for f in frames if f.camera == camera]
        if camera == "chase":
            views[camera] = _chase_view(mine, rule)
        else:
            views[camera] = _fixed_view(next((f for f in mine if f.t == 0.0), None), goal, rule)
    reasons = [f"{c}: {v['reason']}" for c, v in views.items() if not v["passed"]]
    return {"passed": not reasons, "rule": asdict(rule), "views": views, "reasons": reasons}


def required_views_ok(capture: Path, goal: GoalSpec) -> bool:
    """``H.required_views``'s value: the rule's verdict (DEC-57)."""
    return bool(required_views_verdict(capture, goal)["passed"])
