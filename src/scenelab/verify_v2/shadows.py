"""DM1a shadow presence and DM1b ghost shadows from the episode's shadow probes (S3-B30; 05 §11.1).

The Unity capture (``EpisodeCapture.cs``) writes ``capture/frames.json`` and, per sample, a probe PNG whose pixels are
R = the main light's realtime shadow (0 shadowed), G = the shadow-distance fade (1 fully faded), B = the cascade
index / 4 and A = 1 on the Support layer. A support pixel is shadowed when R' = lerp(R, 1, G) < 0.5, which applies
the distance fade as the beauty render does (fading is the defect D2 exercises, so a faded sample never abstains).

Footprints. A caster's box (an object's trace OBB, a robot's catalogue box at its navtrace pose, a shell wall's box)
is projected along the sun's direction onto the floor plane y = 0; the convex hull of its eight projected corners is
its full footprint, and that hull shrunk 30% about its centroid is its core footprint. Footprints are drawn into the
probe image with the sample's camera matrices (clipped at the near plane first).

A robot's shadow proxy (S3-B30, 22 Oct). When ``frames.json`` logs the robot's parts for the sample (``casters``: the box of
every mesh the robot renders, or an avatar's limb, torso and head capsules; ``EpisodeCapture.cs``), DM1a's core
footprint is the union of the parts' footprints, each shrunk 30% about its own centroid, and the robot's full
footprint (step 1 for the other casters, DM1b's excused set) is the union of its catalogue box's and its parts'
footprints. The catalogue box over-covers what a robot draws: the Jackal's chassis stands 6 cm above the floor between
its wheels, and a walking body's legs and arms leave gaps. On clean captures the box read 0.47 to 0.53 and the parts
0.90 (Jackal, its visuals fixed) and 0.72 (A02) at the lowest (``artifacts/s3b30-capture-rest-r1/``). Without logged
parts (captures before r1) the catalogue box is the proxy. A part's corners below the floor are lifted onto it before
the projection.

* **DM1a presence** of a required caster (every robot and every OB-SHADOW subject, whatever its ``cast_shadows``
  says: that is how a shadow switched off is caught) = the share of its core footprint's support pixels that are
  shadowed, after removing pixels inside any other caster's full footprint. A sample abstains when fewer than 200
  support pixels remain, or when less than half of the remaining footprint is visible as support (the caster or
  something else hides it). DM1a fails when any measured sample of any required caster is below 0.6.
* **DM1b ghost share** of a sample = shadowed support pixels outside every 10 px-dilated full footprint of the
  footprint set (objects and robots whose ``cast_shadows`` is not off, and the shell walls), over all support pixels.
  DM1b fails when any sample's share exceeds 2%.
* **DM1b's occluder** (OC1's party for a ghost, D4; ``study2_design_proposals.md`` §1.4) of a sample with ghost pixels =
  the body outside DM1b's footprint set (an object, motif member or robot whose ``cast_shadows`` is off) whose
  10 px-dilated full footprint covers more than half of the sample's ghost pixels: where ``Physics.Linecast`` toward
  the sun from a ghost pixel's floor point would hit first, projected onto the floor.  None covers a majority (a tie
  included): the ghost is unattributed, as is one nothing in the spec casts (D17's shadows-only proxy).  The gate's
  occluder is the one of the sample that sets DM1b's value (the worst share, the first such sample).  Same
  approximations as DM1a (boxes, the floor plane); no Unity change.

Approximations, stated: a robot's catalogue box stands on the floor plane (a robot on a ramp casts from a box at
y = 0 to its height; its logged parts carry their real heights); the floor plane is y = 0 for every footprint (a ramp's
or a raised floor's receiving surface is not modelled).
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Literal, Protocol

import numpy as np
from PIL import Image, ImageDraw

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec, ObShadow
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.traces import EpisodeTrace

MEASURABLE_FLOOR_PX: Final = 200
CORE_SHRINK: Final = 0.30
VISIBLE_SHARE_MIN: Final = 0.5
GHOST_DILATION_PX: Final = 10
PRESENCE_MIN: Final = 0.6
GHOST_MAX: Final = 0.02
_DISK: Final = [(math.cos(2 * math.pi * k / 16), math.sin(2 * math.pi * k / 16)) for k in range(16)]

# off_image: the core footprint is not in the frame; overlapped: it is, but inside other casters' footprints entirely
# (step 1); below_floor: fewer than 200 support pixels remain; occluded: under half of what remains shows as support.
Status = Literal["measured", "below_floor", "occluded", "overlapped", "off_image"]


@dataclass(frozen=True)
class Box:
    """A caster's box: centre, half extents and yaw (Unity: local +x is (cos θ, 0, -sin θ) in the world)."""

    id: str
    cx: float
    cy: float
    cz: float
    hx: float
    hy: float
    hz: float
    yaw_deg: float

    def corners(self) -> np.ndarray:
        th = math.radians(self.yaw_deg)
        ax = np.array([math.cos(th), 0.0, -math.sin(th)])
        az = np.array([math.sin(th), 0.0, math.cos(th)])
        ay = np.array([0.0, 1.0, 0.0])
        c = np.array([self.cx, self.cy, self.cz])
        out = [
            c + sx * self.hx * ax + sy * self.hy * ay + sz * self.hz * az
            for sx in (-1, 1)
            for sy in (-1, 1)
            for sz in (-1, 1)
        ]
        return np.array(out)


@dataclass(frozen=True)
class Obb:
    """A shadow-proxy part as Unity logs it: a centre and three half-axis vectors in the world (any orientation)."""

    id: str
    center: tuple[float, float, float]
    axes: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]

    def corners(self) -> np.ndarray:
        c = np.asarray(self.center, dtype=float)
        a, b, d = (np.asarray(v, dtype=float) for v in self.axes)
        return np.array(
            [c + sa * a + sb * b + sd * d for sa in (-1, 1) for sb in (-1, 1) for sd in (-1, 1)]
        )


class HasCorners(Protocol):
    def corners(self) -> np.ndarray: ...


@dataclass(frozen=True)
class Caster:
    """One caster at one sample: the parts its core footprint is made of and the parts of its full footprint."""

    core: list[HasCorners]
    full: list[HasCorners]
    proxy: Literal["box", "parts"]


@dataclass(frozen=True)
class CasterSample:
    file: str
    camera: str
    t: float
    caster: str
    status: Status
    support_px: int
    footprint_px: int
    presence: float | None


@dataclass(frozen=True)
class GhostSample:
    file: str
    camera: str
    t: float
    support_px: int
    ghost_px: int
    share: float | None
    occluder: str | None = (
        None  # the body outside DM1b's set covering most of the ghost pixels, if one does
    )
    occluder_px: int = 0  # the ghost pixels its footprint covers


@dataclass
class ShadowVerdict:
    casters: list[CasterSample] = field(default_factory=list)
    ghosts: list[GhostSample] = field(default_factory=list)
    required: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # each required robot's DM1a proxy over the capture: "parts" where every sample logged its parts, else "box"
    proxies: dict[str, str] = field(default_factory=dict)

    def measured(self) -> list[CasterSample]:
        return [c for c in self.casters if c.status == "measured"]

    @property
    def dm1a_value(self) -> float | None:
        values = [c.presence for c in self.measured() if c.presence is not None]
        return min(values) if values else None

    @property
    def dm1a_passed(self) -> bool | None:
        value = self.dm1a_value
        return None if value is None else value >= PRESENCE_MIN

    def dm1a_failing(self) -> list[str]:
        return sorted(
            {
                c.caster
                for c in self.measured()
                if c.presence is not None and c.presence < PRESENCE_MIN
            }
        )

    def unmeasured(self) -> list[str]:
        """Required casters with no measured sample on this episode (05 §11.1: "unmeasured")."""
        seen = {c.caster for c in self.measured()}
        return [r for r in self.required if r not in seen]

    @property
    def dm1b_value(self) -> float | None:
        values = [g.share for g in self.ghosts if g.share is not None]
        return max(values) if values else None

    @property
    def dm1b_passed(self) -> bool | None:
        value = self.dm1b_value
        return None if value is None else value <= GHOST_MAX

    def dm1b_occluder(self) -> str | None:
        """The occluder of the sample that sets DM1b's value (the first sample with the worst share); None when that
        sample has no ghost pixel or no body outside DM1b's set covers most of them."""
        value = self.dm1b_value
        worst = next((g for g in self.ghosts if g.share is not None and g.share == value), None)
        return None if worst is None or worst.ghost_px == 0 else worst.occluder

    def summary(self) -> dict[str, object]:
        return {
            "dm1a_value": self.dm1a_value,
            "dm1a_passed": self.dm1a_passed,
            "dm1a_failing": self.dm1a_failing(),
            "unmeasured": self.unmeasured(),
            "dm1b_value": self.dm1b_value,
            "dm1b_passed": self.dm1b_passed,
            "samples": len({c.file for c in self.casters} | {g.file for g in self.ghosts}),
            "measured_caster_samples": len(self.measured()),
            "proxies": dict(sorted(self.proxies.items())),
            "problems": self.problems,
        }


# --- geometry ---------------------------------------------------------------------------------------------------
def _hull(points: np.ndarray) -> np.ndarray:
    """Convex hull of 2D points (Andrew's monotone chain), counter-clockwise, no repeated end point."""
    pts = sorted({(round(float(p[0]), 9), round(float(p[1]), 9)) for p in points})
    if len(pts) <= 2:
        return np.array(pts)

    def cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return np.array(lower[:-1] + upper[:-1])


def shadow_footprint(box: HasCorners, sun_forward: Sequence[float]) -> np.ndarray:
    """The box's shadow on y = 0 along ``sun_forward`` (pointing from the sun into the scene): an (n, 2) x-z hull.
    Corners below the floor are lifted onto it first (the part under the floor casts nothing onto it)."""
    d = np.asarray(sun_forward, dtype=float)
    if d[1] >= -1e-6:
        raise ValueError("the sun is at or below the horizon: no floor shadow")
    corners = box.corners().copy()
    corners[:, 1] = np.maximum(corners[:, 1], 0.0)
    s = -corners[:, 1] / d[1]
    projected = corners + s[:, None] * d[None, :]
    return _hull(projected[:, [0, 2]])


def shrink(polygon: np.ndarray, by: float = CORE_SHRINK) -> np.ndarray:
    """``polygon`` scaled by ``1 - by`` about its area centroid."""
    if len(polygon) < 3:
        return polygon
    x, z = polygon[:, 0], polygon[:, 1]
    xs, zs = np.roll(x, -1), np.roll(z, -1)
    a = x * zs - xs * z
    area = a.sum() / 2.0
    if abs(area) < 1e-12:
        centre = polygon.mean(axis=0)
    else:
        centre = np.array([((x + xs) * a).sum(), ((z + zs) * a).sum()]) / (6.0 * area)
    return centre + (polygon - centre) * (1.0 - by)


def _to_pixels(
    ground: np.ndarray, view: np.ndarray, proj: np.ndarray, width: int, height: int, near: float
) -> np.ndarray | None:
    """An x-z ground polygon (y = 0) in the image's pixels (origin top-left), clipped at the near plane."""
    pts = np.c_[ground[:, 0], np.zeros(len(ground)), ground[:, 1], np.ones(len(ground))]
    cam = (view @ pts.T).T  # camera space: the camera looks down -z
    clipped: list[np.ndarray] = []
    n = len(cam)
    for i in range(n):
        a, b = cam[i], cam[(i + 1) % n]
        a_in, b_in = a[2] <= -near, b[2] <= -near
        if a_in:
            clipped.append(a)
        if a_in != b_in:
            s = (-near - a[2]) / (b[2] - a[2])
            clipped.append(a + s * (b - a))
    if len(clipped) < 3:
        return None
    clip = (proj @ np.array(clipped).T).T
    w = clip[:, 3]
    u = (clip[:, 0] / w + 1.0) / 2.0 * width
    v = (1.0 - (clip[:, 1] / w + 1.0) / 2.0) * height
    return np.c_[u, v]


def _parts_to_pixels(
    parts: Sequence[HasCorners],
    sun: Sequence[float],
    view: np.ndarray,
    proj: np.ndarray,
    size: tuple[int, int],
    near: float,
    core: bool,
) -> list[np.ndarray]:
    """Each part's footprint (its core, shrunk about its own centroid, when ``core``) in the image's pixels."""
    out: list[np.ndarray] = []
    for part in parts:
        ground = shadow_footprint(part, sun)
        poly = _to_pixels(shrink(ground) if core else ground, view, proj, size[0], size[1], near)
        if poly is not None:
            out.append(poly)
    return out


def _dilate(poly_px: np.ndarray, px: float) -> np.ndarray:
    pts = np.array([p + px * np.array(d) for p in poly_px for d in _DISK])
    return _hull(pts)


def _clip_rect(poly: np.ndarray, x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """``poly`` clipped to the rectangle (Sutherland-Hodgman): a vertex far off-screen keeps its edges' directions,
    which clamping each coordinate would not (a footprint that runs behind the camera projects very far out)."""
    out = [np.asarray(v, dtype=float) for v in poly]
    for axis, bound, keep_below in ((0, x0, False), (0, x1, True), (1, y0, False), (1, y1, True)):
        if not out:
            break
        src, out = out, []
        for i, a in enumerate(src):
            b = src[(i + 1) % len(src)]
            a_in = a[axis] <= bound if keep_below else a[axis] >= bound
            b_in = b[axis] <= bound if keep_below else b[axis] >= bound
            if a_in:
                out.append(a)
            if a_in != b_in:
                s = (bound - a[axis]) / (b[axis] - a[axis])
                out.append(a + s * (b - a))
    return np.array(out)


def _occluder(
    ghost: np.ndarray, candidates: dict[str, list[np.ndarray]], width: int, height: int
) -> tuple[str | None, int]:
    """The candidate whose 10 px-dilated footprint covers more than half of the ``ghost`` pixels, with the pixels it
    covers; (None, 0) when none does."""
    n = int(ghost.sum())
    covered = sorted(
        (
            (
                int(
                    (
                        ghost & _mask([_dilate(p, GHOST_DILATION_PX) for p in polys], width, height)
                    ).sum()
                ),
                k,
            )
            for k, polys in candidates.items()
            if polys
        ),
        key=lambda c: (-c[0], c[1]),
    )
    if not covered or 2 * covered[0][0] <= n:
        return None, 0
    return covered[0][1], covered[0][0]


def _mask(polygons: Iterable[np.ndarray], width: int, height: int) -> np.ndarray:
    image = Image.new("1", (width, height), 0)
    draw = ImageDraw.Draw(image)
    for poly in polygons:
        if poly is None or len(poly) < 3:
            continue
        clipped = _clip_rect(poly, -width, -height, 2 * width, 2 * height)
        if len(clipped) >= 3:
            draw.polygon([(float(u), float(v)) for u, v in clipped], fill=1)
    return np.asarray(image, dtype=bool)


# --- casters ----------------------------------------------------------------------------------------------------
def _cast_mode(spec: SceneSpec, catalogue: Catalogue, entity: str) -> str:
    if entity in spec.objects:
        return spec.objects[entity].render.cast_shadows
    if entity in spec.robots:
        return spec.robots[entity].render.cast_shadows
    motif_id = entity.split("/")[0]
    motif = spec.motifs.get(motif_id)
    if motif is not None:
        params = motif.params.model_dump()
        asset = params.get("asset_id") or (params.get("asset_ids") or [None])[0]
        if asset in catalogue.assets:
            return catalogue.assets[asset].default_render.cast_shadows
    return "on"


def _robot_box(
    rid: str, x: float, z: float, yaw: float, spec: SceneSpec, catalogue: Catalogue
) -> Box:
    info = catalogue.robot_prefabs[spec.robots[rid].prefab_id]
    return Box(
        rid, x, info.height_m / 2, z, info.half_width_m, info.height_m / 2, info.length_m / 2, yaw
    )


def _boxes_at(
    t: float, spec: SceneSpec, catalogue: Catalogue, trace: EpisodeTrace
) -> dict[str, Box]:
    out: dict[str, Box] = {}
    for o in trace.objects:
        if abs(o.t - t) < 1e-6:
            out[o.id] = Box(
                o.id,
                o.center.x,
                o.center.y,
                o.center.z,
                o.half_extents.x,
                o.half_extents.y,
                o.half_extents.z,
                o.yaw_deg,
            )
    for n in trace.nav:
        if abs(n.t - t) < 1e-6 and n.robot_id in spec.robots:
            out[n.robot_id] = _robot_box(
                n.robot_id, n.position.x, n.position.z, n.yaw_deg, spec, catalogue
            )
    return out


def logged_parts(sample: dict[str, object], robot_id: str) -> list[Obb]:
    """The robot's shadow-proxy parts the capture logged for ``sample`` (empty when it logged none)."""
    casters = sample.get("casters")
    if not isinstance(casters, dict):
        return []
    out: list[Obb] = []
    for k, part in enumerate(casters.get(robot_id) or []):
        c, axes = part["center"], part["axes"]
        out.append(
            Obb(
                f"{robot_id}/{part.get('part', k)}",
                (float(c[0]), float(c[1]), float(c[2])),
                (
                    (float(axes[0][0]), float(axes[0][1]), float(axes[0][2])),
                    (float(axes[1][0]), float(axes[1][1]), float(axes[1][2])),
                    (float(axes[2][0]), float(axes[2][1]), float(axes[2][2])),
                ),
            )
        )
    return out


def casters_at(
    sample: dict[str, object], spec: SceneSpec, catalogue: Catalogue, trace: EpisodeTrace
) -> dict[str, Caster]:
    """Every object and robot caster at the sample's time: objects by their trace box; robots by their logged parts
    (core) with the catalogue box added to the full footprint, or by the catalogue box alone."""
    out: dict[str, Caster] = {}
    for key, box in _boxes_at(float(sample["t"]), spec, catalogue, trace).items():  # type: ignore[arg-type]
        parts = logged_parts(sample, key) if key in spec.robots else []
        if parts:
            out[key] = Caster(core=list(parts), full=[box, *parts], proxy="parts")
        else:
            out[key] = Caster(core=[box], full=[box], proxy="box")
    return out


def _feature_boxes(spec: SceneSpec) -> list[Box]:
    """The shell's features (thresholds, curbs, ramps) as boxes: a ramp's box is as high as its top edge
    (``depth_m * tan(slope_deg)``), so its footprint covers its wedge's shadow."""
    out: list[Box] = []
    for fid, f in getattr(spec.shell, "features", {}).items():
        height = (
            f.depth_m * math.tan(math.radians(f.slope_deg))
            if f.kind == "ramp"
            else float(f.height_m)
        )
        if height <= 0:
            continue
        p = f.pose.position
        out.append(
            Box(
                f"feature:{fid}",
                p.x,
                height / 2,
                p.z,
                f.width_m / 2,
                height / 2,
                f.depth_m / 2,
                f.pose.yaw_deg,
            )
        )
    return out


def _wall_box(w: dict[str, object]) -> Box:
    c, h = w["center"], w["half_extents"]
    assert isinstance(c, list) and isinstance(h, list)
    return Box(
        str(w["name"]),
        float(c[0]),
        float(c[1]),
        float(c[2]),
        float(h[0]),
        float(h[1]),
        float(h[2]),
        float(w["yaw_deg"]),  # type: ignore[arg-type]
    )


def required_casters(spec: SceneSpec, goal: GoalSpec) -> list[str]:
    ids = list(spec.robots)
    for ob in goal.obligations:
        if isinstance(ob, ObShadow):
            ids.extend(s for s in ob.subject_ids if s not in ids)
    return ids


# --- the verdict ------------------------------------------------------------------------------------------------
def _probe(path: Path) -> tuple[np.ndarray, np.ndarray]:
    rgba = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32) / 255.0
    r, g, a = rgba[..., 0], rgba[..., 1], rgba[..., 3]
    shadowed = (r + (1.0 - r) * g) < 0.5
    support = a >= 0.5
    return shadowed, support


def evaluate_shadows(
    capture: Path,
    *,
    spec: SceneSpec,
    goal: GoalSpec | None,
    catalogue: Catalogue,
    trace: EpisodeTrace,
    near_clip_m: float = 0.05,
) -> ShadowVerdict:
    """DM1a and DM1b over every probe sample in ``capture`` (``frames.json`` and its PNGs).  Without a goal, DM1b and
    its occluders alone (DM1a's required set is empty)."""
    verdict = ShadowVerdict(required=required_casters(spec, goal) if goal is not None else [])
    index = capture / "frames.json"
    if not index.is_file():
        verdict.problems.append("no capture/frames.json")
        return verdict
    frames = json.loads(index.read_text(encoding="utf-8"))
    # the shell: the wall boxes Unity logged and the spec's features
    shell = [(f"wall:{w['name']}", _wall_box(w)) for w in frames.get("walls", [])] + [
        (b.id, b) for b in _feature_boxes(spec)
    ]
    proxy_seen: dict[str, set[str]] = {}
    for sample in frames.get("samples", []):
        if not str(sample["kind"]).endswith("probe") and not str(sample["kind"]).startswith(
            "probe_"
        ):
            continue  # beauty frames carry no probe channels
        sun = sample.get("sun_forward")
        path = capture / sample["file"]
        if sun is None or not path.is_file():
            verdict.problems.append(f"{sample['file']}: no sun direction or no image")
            continue
        width, height, t = int(sample["width"]), int(sample["height"]), float(sample["t"])
        view = np.array(sample["world_to_camera"], dtype=float).reshape(4, 4)
        proj = np.array(sample["projection"], dtype=float).reshape(4, 4)
        shadowed, support = _probe(path)
        casters = casters_at(sample, spec, catalogue, trace)
        casters.update({key: Caster(core=[box], full=[box], proxy="box") for key, box in shell})
        for rid in verdict.required:
            if rid in spec.robots and rid in casters:
                seen = proxy_seen.setdefault(rid, set())
                seen.add(casters[rid].proxy)
        frame = (sun, view, proj, (width, height), near_clip_m)
        full = {key: _parts_to_pixels(c.full, *frame, core=False) for key, c in casters.items()}
        footprint_set = [
            k
            for k in full
            if k.startswith(("wall:", "feature:")) or _cast_mode(spec, catalogue, k) != "off"
        ]
        for caster in verdict.required:
            base = dict(file=sample["file"], camera=sample["camera"], t=t, caster=caster)
            polys = (
                _parts_to_pixels(casters[caster].core, *frame, core=True)
                if caster in casters
                else []
            )
            if not polys:
                verdict.casters.append(
                    CasterSample(
                        **base, status="off_image", support_px=0, footprint_px=0, presence=None
                    )
                )
                continue
            mine = _mask(polys, width, height)
            # step (1): pixels inside another caster's footprint are removed; the footprints carry the same 10 px
            # margin as DM1b's, so a shadow edge a few pixels off the geometric one does not count (design judgment)
            others = _mask(
                [
                    _dilate(poly_k, GHOST_DILATION_PX)
                    for k, polys_k in full.items()
                    if k != caster
                    for poly_k in polys_k
                ],
                width,
                height,
            )
            region = mine & ~others
            n_region = int(region.sum())
            n_support = int((region & support).sum())
            if not mine.any():
                status: Status = "off_image"
            elif n_region == 0:
                status = "overlapped"
            elif n_support < MEASURABLE_FLOOR_PX:
                status = "below_floor"
            elif n_support / n_region < VISIBLE_SHARE_MIN:
                status = "occluded"
            else:
                status = "measured"
            presence = (
                round(float((region & support & shadowed).sum()) / n_support, 6)
                if status == "measured"
                else None
            )
            verdict.casters.append(
                CasterSample(
                    **base,
                    status=status,
                    support_px=n_support,
                    footprint_px=n_region,
                    presence=presence,
                )
            )
        excused = _mask(
            [_dilate(poly_k, GHOST_DILATION_PX) for k in footprint_set for poly_k in full[k]],
            width,
            height,
        )
        n_support = int(support.sum())
        ghosted = support & shadowed & ~excused
        ghost = int(ghosted.sum())
        occluder, occluder_px = (
            _occluder(ghosted, {k: full[k] for k in full if k not in footprint_set}, width, height)
            if ghost
            else (None, 0)
        )
        verdict.ghosts.append(
            GhostSample(
                file=sample["file"],
                camera=sample["camera"],
                t=t,
                support_px=n_support,
                ghost_px=ghost,
                share=round(ghost / n_support, 6) if n_support else None,
                occluder=occluder,
                occluder_px=occluder_px,
            )
        )
    verdict.proxies = {
        rid: "parts" if seen == {"parts"} else "box" for rid, seen in proxy_seen.items()
    }
    return verdict


def ghost_occluder(
    capture: Path,
    *,
    spec: SceneSpec,
    catalogue: Catalogue,
    trace: EpisodeTrace,
    near_clip_m: float = 0.05,
) -> str | None:
    """DM1b's occluder on a stored capture (OC1's party for a failing DM1b, D4): ``ShadowVerdict.dm1b_occluder``."""
    return evaluate_shadows(
        capture, spec=spec, goal=None, catalogue=catalogue, trace=trace, near_clip_m=near_clip_m
    ).dm1b_occluder()
