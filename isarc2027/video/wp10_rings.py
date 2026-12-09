"""WP10 top-view rings: a ring around every moving actor in the top views and the clip, drawn afterwards.

Video lane, PM R292 (Lane D addendum 6, section 2, sha256 ``ADDENDUM_SHA256``; binding) and, from Task 20, Lane D addendum 6a
(sha256 ``ADDENDUM_6A_SHA256``; binding, it replaces the radius rule of addendum 6 section 2.2 and leaves the rest as it
was); plan ``2026-11-12-wp10-frames`` Tasks 16 and 20. Run from this clone's root in the video venv:

    uv run python -m video.wp10_rings ring --run-id RUN_ID --unringed DIR --out DIR [--plan plan.json] [--redress]
    uv run python -m video.wp10_rings batch (--only RUN_ID ... | --all) [--plan plan.json] [--deliver-root DIR]
        [--unringed-root DIR] [--staging-root DIR] [--redress]

A post-processing step on the finished frames: no Unity, no physics, no camera change. The unringed deliverable
(``renders-raw`` layout: ``top_first.png``, ``top_tstar.png``, ``follow_tstar.png``, ``clip/frame_0000.png`` ..,
``frames.json``, ``replay_check.json``) plus the run's plan entry (``raw/wp10/plan.json``: ``evidence_dir`` and the
frame indices) and the archived ``build_manifest.json`` and ``telemetry/actors.csv`` of its evidence directory (read
only; no verdict file of the evidence directory is ever opened) give the ringed deliverable.

Whom (addendum 6, 2.1; one rule, read from ``build_manifest.json`` ``bodies`` only): every body with
``collection == "actors"`` and ``role == "dynamic_actor"``. Never the displacement, the verdict or the category.

Centre. At capture index k the mean (x, y, z) of ALL telemetry parts of the actor (``actor_id`` == the body id) at the
row whose ``t`` equals t_k = (k + 1) x 0.04 s exactly (``wp10_render.read_samples``: decimal equality, no
interpolation). A part without that row, a repeated row, a body without any part: ``RingError``, no deliverable.

Projection (the pinhole camera as rendered). ``frames.json`` ``top_camera`` holds the camera position P and rotation
q = (x, y, z, w) (Unity: the camera looks along its local +z, image right is local +x, image up is local +y; a static
camera, the same for every frame). The vertical field of view is 40 degrees (C#
``DemoFramingV3.VerticalFovDeg``), W x H = frames.json ``size`` (1280 x 720), square pixels:

    f = (H / 2) / tan(20 degrees) = 360 / tan(20 degrees) = 989.0918710036641 px
    c = q^-1 (X - P)                  (R(q) is the rotation matrix of the unit q; q^-1 = R(q)^T)
    u = W / 2 + f c.x / c.z           v = H / 2 - f c.y / c.z

(u, v) are continuous image coordinates, origin at the top-left corner of the image, u to the right, v downwards:
pixel (i, j) covers [i, i + 1) x [j, j + 1) and its CENTRE is (i + 0.5, j + 0.5) (the image centre (640, 360) is the
corner shared by four pixels). For the top camera q = (0.5, -0.5, 0.5, 0.5): R(q) maps local +x to world +z, local
+y to world -x, local +z to world -y, so image right is +z, image up is -x and the camera looks down: exactly the
recorded ``image_right_axis`` "+z" and ``image_up_axis`` "-x", which ``camera_from_record`` checks for every run (a
camera whose recorded axes are not the ones q gives is refused). A centre at c.z <= 0 (behind the camera) is a
``RingError``.

Radius, once per run per actor (the same in every frame; addendum 6a 2, rule ``RULE`` "wp10-rings/v2"). R = 0.5 x
max(x, z) of ``collider_size_m`` when the body has one (``R_source`` "collider_size_m"; ``R_frame_k`` null), else, for
a body without one (``R_source`` "telemetry"): the spread of the actor's parts at capture index k is the largest
horizontal (x, z) distance of any of its telemetry parts from the mean (x, z) of all its parts at t_k; R is the largest
spread over ALL 750 capture times (k = 0..749, t_k = 0.04 .. 30.00 s) plus 0.15 m. ``R_frame_k`` is the k where that
largest spread was reached (the first k when several frames reach exactly the same float), recorded in ``screen_marks``
(it stays the argmax when the 0.3 m floor below makes R larger than spread + 0.15). The rule looks at the actor's own
parts only, never at a verdict. Then R = max(R, 0.3 m); r_m = R + 0.4 m. Pixels per metre on the ground:
f / (P.y - 0) (the ground plane is y = 0, ``GROUND_Y``; an actor above the ground is a little nearer the camera, which
the rule ignores); r_px = max(14, round_half_up(r_m x that)). (Addendum 6 sized a telemetry actor from k = 0 alone; Video
measured parts outside the ring in 9 of the 44 humanoid runs, up to 0.12 m.) For such an actor a part without a
telemetry row at some t_k of the 750, a row listed twice, or no part at all is a ``RingError`` for the run (no
deliverable): all 750 rows are needed now, not only the ones of the pictures. A collider-sized actor still needs the
rows of the pictures only.

Drawing (``draw_ring``; plain numpy on the decoded pixels, no anti-aliasing, nothing else drawn): for the pixel
centre at distance d from the ring centre, white (255, 255, 255) where |d - r_px| <= 1.5 and black (0, 0, 0) where
1.5 < |d - r_px| <= 2.5: a 3 px white line with a 1 px black outline on each side, 5 px in all. The ring of several
actors are drawn in body-id order (code point order of the ids; a later ring paints over an earlier one). Parts off the
image are clipped; an actor whose whole ring (outline included) has no pixel inside the image is not drawn and is
recorded ``off_frame`` (its centre is still recorded). An RGBA frame keeps its alpha channel (255 on the ring pixels). The centre of a ring is the
exact float the projection gave, and ``screen_marks`` records that exact float.

(Off-frame reading, addendum 6a 3 = addendum 6 2.4 as implemented: only when not one pixel of the ring, outline
included, falls on the image is the ring not drawn and the actor recorded ``off_frame``; a ring that is partly on the
image is drawn, its outside part clipped.)

PNG: written by Pillow from the pixel array, ``compress_level`` 3, no ``optimize``, no chunk but IHDR, IDAT and IEND:
the same pixels give the same bytes.

Delivery (addendum 6, 2.3 and 2.4): A (``top_first.png``), B (``top_tstar.png``) and the clip frames are ringed;
``follow_tstar.png`` and ``replay_check.json`` are copied byte for byte. ``frames.json`` is the unringed one (keys
sorted, as the driver wrote it) with the sha256 of every file of ``files`` that changed updated and one new key
``screen_marks``:

    rule "wp10-rings/v2", addendum_sha256 (addendum 6), addendum_6a_sha256, color [255, 255, 255], outline [0, 0, 0],
    line_px 3, outline_px 1, ground_y 0, f_px, actors [{body_id, R_m, R_source, R_frame_k, r_m, r_px}],
    frames [{file, k, t, marks: [{body_id, center_px [u, v]} | {body_id, center_px [u, v], off_frame: true}]}]

(one ``frames`` entry per ringed file, in the order of ``files``; ``marks`` in body-id order). The text of the new
``frames.json`` is scanned for ``wp10_render.SEALED_WORDS`` before it is written; a hit refuses the delivery.

``ring`` writes the ringed deliverable into ``--out`` (a new directory, below ``VIDEO_ROOT`` like every output; built
in ``<out>.partial`` and renamed). ``batch`` does it for delivered runs in place: per run, the unringed deliverable is
copied to ``<unringed-root>/<run_id>`` (verified: every file's sha256 compared; an existing unringed copy is never
overwritten, it is the source and must equal what is being replaced), the ringed deliverable is built in
``<staging-root>/<run_id>/`` and then replaces ``<deliver-root>/<run_id>`` by renames (all three trees on one
filesystem); a run whose deliverable already carries ``screen_marks`` of this ``RULE`` is skipped, so a second ``batch``
changes nothing. One ringed under another rule is not skipped (idempotence is by rule, not by the key): it is a ``RingError``
("ringed under rule X; re-ring from the unringed copy"), left as it was. A run that cannot be ringed is reported and left
exactly as it was; the batch goes on and exits 4. Exit: 0 all done or skipped; 2 refused to start; 4 a run could not be ringed.

``--redress`` (Task 17 fix round 1, PM R304; ``ring`` and ``batch``): the redress renders (``wp10_render plan|run --redress``) instead of the
delivered runs: the plan defaults to ``wp10_render.REDRESS_RAW_ROOT/plan.json``, ``batch``'s deliver root to
``wp10_render.REDRESS_DELIVER_ROOT`` (``v4/wp10/renders-redress``), its unringed root to the sibling
``renders-redress-unringed`` and its staging root to ``VIDEO_ROOT/wp10/rings-staging-redress`` (the run ids are the delivered
runs', so one staging directory would be shared). Everything else is the same: the frames.json of a redress run carries its
``redress_layers`` and ``redress_template`` through unchanged beside the new ``screen_marks``. Explicit ``--plan``,
``--deliver-root``, ``--unringed-root`` and ``--staging-root`` win over the defaults.

Sealing (Global Constraint 1): of an evidence directory only ``build_manifest.json`` and ``telemetry/actors.csv`` are
opened; ``frames.json`` is scanned for the sealed words; log lines carry run ids and counts only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import shutil
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final

import numpy as np
from PIL import Image

from video import preflight
from video.frames import SCREEN_MARKS_KEY, file_sha256, png_size
from video.replay_common import EXIT_INCOMPLETE, EXIT_REFUSED, Refused, write_json
from video.wp10_render import (
    CAPTURE_COUNT, DELIVER_ROOT, RAW_ROOT, REDRESS_DELIVER_ROOT, REDRESS_RAW_ROOT, SEALED_WORDS, capture_time, copy_verified,
    deliverable_images, deliverable_names, delivered_frames, read_samples,
)  # fmt: skip

RULE: Final = "wp10-rings/v2"  # v1: the telemetry radius from k = 0 alone (Task 16); v2: from all 750 frames (addendum 6a)
ADDENDUM_SHA256: Final = "d4f474a3f337714641e1b569f6304d533e30bdc572a8d02453aa6ce6001d2d95"  # addendum 6 (Lane D)
ADDENDUM_6A_SHA256: Final = "fec661241bc40e2b595902c4b0e245b89af1f49e29428dbf56c7c06af3de2d77"  # addendum 6a (Lane D)
VERTICAL_FOV_DEG: Final = 40.0  # C# DemoFramingV3.VerticalFovDeg
GROUND_Y: Final = 0  # the ground plane's height, m
WHITE: Final = (255, 255, 255)
BLACK: Final = (0, 0, 0)
LINE_PX: Final = 3
OUTLINE_PX: Final = 1
WHITE_REACH: Final = LINE_PX / 2  # |d - r_px| <= 1.5 is white
BLACK_REACH: Final = WHITE_REACH + OUTLINE_PX  # 1.5 < |d - r_px| <= 2.5 is black
MIN_RING_PX: Final = 14
MIN_R_M: Final = 0.3
MARGIN_M: Final = 0.4  # r_m = R + 0.4
TELEMETRY_MARGIN_M: Final = 0.15
ACTOR_COLLECTION: Final = "actors"
ACTOR_ROLE: Final = "dynamic_actor"
R_COLLIDER: Final = "collider_size_m"
R_TELEMETRY: Final = "telemetry"
PNG_COMPRESS_LEVEL: Final = 3  # 0.11 s a 1280 x 720 frame (level 6: 0.36 s, 10% smaller files)
POSE_COLUMNS: Final = ("pose_x", "pose_y", "pose_z")
MANIFEST: Final = "build_manifest.json"
ACTORS_CSV: Final = "telemetry/actors.csv"
SCREEN_MARKS: Final = SCREEN_MARKS_KEY  # "screen_marks", defined in video.frames
UNRINGED_NAME: Final = "renders-raw-unringed"
STAGING_SUBDIR: Final = ("wp10", "rings-staging")
REDRESS_UNRINGED_NAME: Final = "renders-redress-unringed"  # the sibling of REDRESS_DELIVER_ROOT
REDRESS_STAGING_SUBDIR: Final = ("wp10", "rings-staging-redress")
RING_FILES: Final = ("top",)  # the cameras whose files are ringed (not follow)


class RingError(Exception):
    """A run cannot be ringed (nothing is written for it); the message names the file, part or frame."""


# --- the camera ---------------------------------------------------------------------------------------
def _finite(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise RingError(f"{where}: {value!r} is not a finite number")
    return float(value)


def axis_label(vector: Sequence[float]) -> str | None:
    """``+z`` / ``-x`` ...: the world axis ``vector`` lies along (within 0.001), else None."""
    index = max(range(3), key=lambda i: abs(vector[i]))
    if abs(vector[index]) < 0.999:
        return None
    return ("+" if vector[index] > 0 else "-") + "xyz"[index]


def rotation_matrix(q: Sequence[float]) -> tuple[tuple[float, float, float], ...]:
    """The rotation matrix R of the unit quaternion q = (x, y, z, w) (it maps a local vector to the world)."""
    x, y, z, w = q
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
        (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
        (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)),
    )


@dataclass(frozen=True)
class Camera:
    """The pinhole top camera: position, unit rotation (x, y, z, w), image size, vertical field of view."""

    position: tuple[float, float, float]
    rotation: tuple[float, float, float, float]
    width: int
    height: int
    fov_deg: float = VERTICAL_FOV_DEG

    @property
    def f_px(self) -> float:
        """f = (H / 2) / tan(fov / 2), pixels."""
        return (self.height / 2) / math.tan(math.radians(self.fov_deg / 2))

    @property
    def matrix(self) -> tuple[tuple[float, float, float], ...]:
        return rotation_matrix(self.rotation)

    @property
    def right(self) -> str | None:
        """The world axis of image right (local +x), as the frames.json label (``+z``), None when oblique."""
        r = self.matrix
        return axis_label([r[0][0], r[1][0], r[2][0]])

    @property
    def up(self) -> str | None:
        """The world axis of image up (local +y)."""
        r = self.matrix
        return axis_label([r[0][1], r[1][1], r[2][1]])

    @property
    def ground_px_per_m(self) -> float:
        """Pixels per metre on the ground plane y = ``GROUND_Y`` straight below the camera: f / (P.y - 0)."""
        height = self.position[1] - GROUND_Y
        if height <= 0:
            raise RingError(f"the top camera is at y = {self.position[1]}, not above the ground y = {GROUND_Y}")
        return self.f_px / height

    def project(self, point: Sequence[float]) -> tuple[float, float]:
        """(u, v) of the world point: c = R^T (X - P); u = W/2 + f c.x/c.z, v = H/2 - f c.y/c.z."""
        r = self.matrix
        d = [point[i] - self.position[i] for i in range(3)]
        c = [r[0][i] * d[0] + r[1][i] * d[1] + r[2][i] * d[2] for i in range(3)]  # R^T d
        if not c[2] > 0:
            raise RingError(f"the point {tuple(point)} is not in front of the top camera (depth {c[2]})")
        f = self.f_px
        return self.width / 2 + f * c[0] / c[2], self.height / 2 - f * c[1] / c[2]


def camera_from_record(top_camera: Mapping[str, Any], size: Sequence[Any]) -> Camera:
    """The camera of a deliverable's frames.json (``top_camera`` position and rotation, ``size``). The recorded image
    axes must be the ones the rotation gives."""
    try:
        position = tuple(_finite(v, "top_camera.position") for v in top_camera["position"])
        rotation = [_finite(v, "top_camera.rotation") for v in top_camera["rotation"]]
        width, height = size
        recorded = (top_camera["image_right_axis"], top_camera["image_up_axis"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RingError(f"frames.json top_camera / size cannot be read: {exc!r}") from None
    if len(position) != 3 or len(rotation) != 4:
        raise RingError("frames.json top_camera position / rotation have the wrong length")
    if isinstance(width, bool) or isinstance(height, bool) or not (
        isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0
    ):
        raise RingError(f"frames.json size {list(size)!r} is not two positive integers")
    norm = math.sqrt(sum(v * v for v in rotation))
    if not norm > 0:
        raise RingError("frames.json top_camera rotation is the zero quaternion")
    camera = Camera(position, tuple(v / norm for v in rotation), width, height)  # type: ignore[arg-type]
    if (camera.right, camera.up) != tuple(recorded):
        raise RingError(
            f"the rotation gives image right {camera.right}, up {camera.up}; frames.json records "
            f"{recorded[0]}, {recorded[1]}"
        )
    return camera


# --- who gets a ring, and how big ---------------------------------------------------------------------
@dataclass(frozen=True)
class Actor:
    """A body of the build manifest that gets a ring; ``collider_size_m`` is None when the body has none."""

    body_id: str
    collider_size_m: tuple[float, float, float] | None


def manifest_actors(manifest: Mapping[str, Any]) -> list[Actor]:
    """Every body of ``bodies`` with ``collection == "actors"`` and ``role == "dynamic_actor"`` (these two keys alone
    decide), in body-id order. RingError for a manifest without a ``bodies`` list, an id that is not text or is
    used twice, a ``collider_size_m`` that is not three finite numbers."""
    bodies = manifest.get("bodies")
    if not isinstance(bodies, list):
        raise RingError(f"{MANIFEST} has no bodies list")
    actors: dict[str, Actor] = {}
    for body in bodies:
        if not isinstance(body, dict) or body.get("collection") != ACTOR_COLLECTION or body.get("role") != ACTOR_ROLE:
            continue
        body_id = body.get("id")
        if not isinstance(body_id, str) or not body_id:
            raise RingError(f"{MANIFEST}: an actor body has no id")
        if body_id in actors:
            raise RingError(f"{MANIFEST}: the actor id {body_id!r} is used twice")
        size = body.get("collider_size_m")
        if size is not None:
            if not isinstance(size, list) or len(size) != 3:
                raise RingError(f"{MANIFEST}: {body_id} collider_size_m is not three numbers")
            size = tuple(_finite(v, f"{body_id} collider_size_m") for v in size)
        actors[body_id] = Actor(body_id, size)
    return [actors[i] for i in sorted(actors)]


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


@dataclass(frozen=True)
class Ring:
    """One actor's ring of a run: R (m), where it came from (and, for a telemetry radius, the capture index k at which
    the largest spread was reached; None for a collider radius), r (m), r (px)."""

    body_id: str
    R_m: float
    R_source: str
    r_m: float
    r_px: int
    R_frame_k: int | None = None

    def record(self) -> dict[str, Any]:
        return {
            "body_id": self.body_id, "R_m": self.R_m, "R_source": self.R_source, "R_frame_k": self.R_frame_k,
            "r_m": self.r_m, "r_px": self.r_px,
        }  # fmt: skip


def parts_spread(parts_xz: Sequence[tuple[float, float]]) -> float:
    """The largest horizontal (x, z) distance of any part from the mean (x, z) of all the parts (one frame)."""
    mx = math.fsum(p[0] for p in parts_xz) / len(parts_xz)
    mz = math.fsum(p[1] for p in parts_xz) / len(parts_xz)
    return max(math.hypot(x - mx, z - mz) for x, z in parts_xz)


def largest_spread(parts_xz_by_k: Mapping[int, Sequence[tuple[float, float]]]) -> tuple[float, int]:
    """(the largest ``parts_spread`` over the frames, the k where it was reached: the lowest k when several frames
    reach exactly the same float). The frames are taken in k order."""
    best, best_k = -1.0, -1
    for k in sorted(parts_xz_by_k):
        if not parts_xz_by_k[k]:
            raise RingError(f"no telemetry part at capture index {k}")
        spread = parts_spread(parts_xz_by_k[k])
        if spread > best:
            best, best_k = spread, k
    if best_k < 0:
        raise RingError("no frame to size the ring")
    return best, best_k


def ring_radius(
    actor: Actor, parts_xz_by_k: Mapping[int, Sequence[tuple[float, float]]] | None, ground_px_per_m: float
) -> Ring:
    """The ring of ``actor``. ``parts_xz_by_k``: for every capture index k (0..749 for a real run) the horizontal
    (x, z) of each of its telemetry parts (only read when the body has no collider size). R = 0.5 max(x, z) of the
    collider, else the largest spread over all the frames (``largest_spread``) + 0.15 m, with ``R_frame_k`` the k of
    that spread; R = max(R, 0.3); r_m = R + 0.4; r_px = max(14, round(r_m x pixels per metre))."""
    frame_k = None
    if actor.collider_size_m is not None:
        R, source = 0.5 * max(actor.collider_size_m[0], actor.collider_size_m[2]), R_COLLIDER
    else:
        if not parts_xz_by_k:
            raise RingError(f"{actor.body_id}: no telemetry frame to size the ring")
        try:
            spread, frame_k = largest_spread(parts_xz_by_k)
        except RingError as exc:
            raise RingError(f"{actor.body_id}: {exc}") from None
        R, source = spread + TELEMETRY_MARGIN_M, R_TELEMETRY
    R = max(R, MIN_R_M)
    r_m = R + MARGIN_M
    return Ring(actor.body_id, R, source, r_m, max(MIN_RING_PX, round_half_up(r_m * ground_px_per_m)), frame_k)


# --- the archived telemetry ---------------------------------------------------------------------------
def _decimal(cell: str, where: str) -> Decimal:
    try:
        value = Decimal(cell)
    except InvalidOperation:
        raise RingError(f"{where}: {cell!r} is not a number") from None
    if not value.is_finite():
        raise RingError(f"{where}: {cell!r} is not finite")
    return value


class Telemetry:
    """The pose rows of ``telemetry/actors.csv`` at the capture times, for the ring actors."""

    def __init__(self, actors_csv: Path, actor_ids: Iterable[str]) -> None:
        self.path = Path(actors_csv)
        self.ids = set(actor_ids)
        try:
            self.samples = read_samples(self.path, POSE_COLUMNS)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise RingError(f"{self.path}: cannot be read ({type(exc).__name__}: {exc})") from None
        self.repeated = {(a, p, t) for a, p, t in self.samples.duplicates if a in self.ids}

    def parts(self, body_id: str) -> list[str]:
        return sorted(part for actor, part in self.samples.parts if actor == body_id)

    def points(self, body_id: str, k: int) -> list[tuple[Decimal, Decimal, Decimal]]:
        """(x, y, z) of every part of ``body_id`` at t_k, in part-id order. RingError: no part, a part without the
        row, a row listed twice."""
        t = capture_time(k)
        parts = self.parts(body_id)
        if not parts:
            raise RingError(f"{ACTORS_CSV} has no part of {body_id}")
        out = []
        for part in parts:
            if (body_id, part, t) in self.repeated:
                raise RingError(f"{body_id}/{part} has two rows at t = {t} s (capture index {k}) in {ACTORS_CSV}")
            row = self.samples.rows.get((body_id, part), {}).get(t)
            if row is None:
                raise RingError(f"{body_id}/{part} has no row at t = {t} s (capture index {k}) in {ACTORS_CSV}")
            out.append(tuple(_decimal(c, f"{body_id}/{part} at t = {t} s") for c in row))
        return out

    def centre(self, body_id: str, k: int) -> tuple[float, float, float]:
        """The mean (x, y, z) of all parts of ``body_id`` at t_k (decimal sums, one rounding to float)."""
        points = self.points(body_id, k)
        n = len(points)
        return tuple(float(sum(p[i] for p in points) / n) for i in range(3))  # type: ignore[return-value]

    def all_xz(self, body_id: str) -> dict[int, list[tuple[float, float]]]:
        """The horizontal (x, z) of each part of ``body_id`` at every capture index k = 0..749 (part-id order). RingError
        for the first part without a row (or with two) at some t_k."""
        return {
            k: [(float(x), float(z)) for x, _, z in self.points(body_id, k)] for k in range(CAPTURE_COUNT)
        }


# --- drawing ------------------------------------------------------------------------------------------
def draw_ring(image: np.ndarray, u: float, v: float, r_px: int) -> bool:
    """Draw one ring on ``image`` (H x W x 3 or 4, uint8; changed in place): white where |d - r_px| <= 1.5, black
    where 1.5 < |d - r_px| <= 2.5, d = the distance of the pixel centre (i + 0.5, j + 0.5) from (u, v). An alpha channel
    is 255 on the ring pixels. Returns False (and draws nothing) when no pixel of the ring is inside the image."""
    height, width, channels = image.shape
    reach = r_px + BLACK_REACH
    i0, i1 = max(0, math.floor(u - reach) - 1), min(width - 1, math.ceil(u + reach) + 1)
    j0, j1 = max(0, math.floor(v - reach) - 1), min(height - 1, math.ceil(v + reach) + 1)
    if i0 > i1 or j0 > j1:
        return False
    dx = (np.arange(i0, i1 + 1, dtype=np.float64) + 0.5 - u)[None, :]
    dy = (np.arange(j0, j1 + 1, dtype=np.float64) + 0.5 - v)[:, None]
    off = np.abs(np.sqrt(dx * dx + dy * dy) - r_px)
    white = off <= WHITE_REACH
    black = (off > WHITE_REACH) & (off <= BLACK_REACH)
    if not (white.any() or black.any()):
        return False
    region = image[j0 : j1 + 1, i0 : i1 + 1]
    alpha = (255,) * (channels - 3)
    region[black] = BLACK + alpha
    region[white] = WHITE + alpha
    return True


def draw_rings(image: np.ndarray, rings: Sequence[tuple[float, float, int]]) -> list[bool]:
    """``draw_ring`` for each (u, v, r_px) in the order given (body-id order); True where the ring was drawn."""
    return [draw_ring(image, u, v, r) for u, v, r in rings]


# --- PNG ----------------------------------------------------------------------------------------------
def read_png(path: Path) -> np.ndarray:
    """The pixels of a PNG as an H x W x 3 (RGB) or H x W x 4 (RGBA) uint8 array (a copy, writable)."""
    try:
        with Image.open(path) as handle:
            handle.load()
            if handle.mode not in ("RGB", "RGBA"):
                raise RingError(f"{path} is a {handle.mode} PNG, not RGB or RGBA")
            return np.array(handle, dtype=np.uint8)
    except (OSError, ValueError) as exc:
        raise RingError(f"{path} cannot be read as a PNG ({type(exc).__name__}: {exc})") from None


def png_bytes(pixels: np.ndarray) -> bytes:
    """The PNG of ``pixels``: no metadata, ``PNG_COMPRESS_LEVEL``; the same pixels always give the same bytes."""
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG", compress_level=PNG_COMPRESS_LEVEL, optimize=False)
    return buffer.getvalue()


# --- the ringed deliverable ---------------------------------------------------------------------------
@contextmanager
def _ring_errors() -> Iterator[None]:
    """OSError (a copy, rename or hash that failed) and ValueError (an unreadable PNG header) of one run are that
    run's RingError: reported, the run left as it was, the batch goes on."""
    try:
        yield
    except (OSError, ValueError) as exc:
        raise RingError(f"{type(exc).__name__}: {exc}") from None


def _below_video_root(path: Path) -> None:
    """Every output is below ``VIDEO_ROOT`` (``preflight.check_output_path``); Refused otherwise."""
    try:
        preflight.check_output_path(path)
    except ValueError as exc:
        raise Refused(str(exc)) from None


def _listing(directory: Path) -> set[str]:
    return {p.relative_to(directory).as_posix() for p in directory.rglob("*") if not p.is_dir()}


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RingError(f"{path} cannot be read ({type(exc).__name__}: {exc})") from None


def check_unringed(entry: Mapping[str, Any], unringed: Path) -> dict[str, Any]:
    """The frames.json of ``unringed`` when it is this entry's complete, unringed deliverable (exactly its files, the
    ``files`` list naming the planned pictures, each file the size and sha256 frames.json says). RingError otherwise."""
    if not unringed.is_dir():
        raise RingError(f"{unringed} is not a directory")
    if _listing(unringed) != deliverable_names(entry):
        raise RingError(f"{unringed} does not hold exactly the deliverable's files")
    if {p.relative_to(unringed).as_posix() for p in unringed.rglob("*") if p.is_dir()} != {"clip"}:
        raise RingError(f"{unringed} has a directory other than clip")
    frames = _json(unringed / "frames.json")
    if not isinstance(frames, dict) or not isinstance(frames.get("files"), list):
        raise RingError(f"{unringed}/frames.json has no files list")
    if SCREEN_MARKS in frames:
        raise RingError(f"{unringed}/frames.json already has {SCREEN_MARKS}: it is a ringed deliverable")
    if frames.get("run_id") != entry["run_id"]:
        raise RingError(f"{unringed}/frames.json is not the run {entry['run_id']}")
    try:
        listed = {f["path"]: (f["camera"], f["capture_index"]) for f in frames["files"]}
        sha = {f["path"]: f["sha256"] for f in frames["files"]}
    except (KeyError, TypeError):
        raise RingError(f"{unringed}/frames.json: a files entry lacks path, camera, capture_index or sha256") from None
    if listed != {path: (camera, k) for path, camera, k in deliverable_images(entry)} or len(listed) != len(frames["files"]):
        raise RingError(f"{unringed}/frames.json files are not this plan's pictures")
    size = frames.get("size")
    for path in listed:
        if file_sha256(unringed / path) != sha[path]:
            raise RingError(f"{unringed / path} is not the file frames.json lists (sha256)")
        if list(png_size(unringed / path)) != size:
            raise RingError(f"{unringed / path} is not {size}")
    return frames


def read_actors(evidence_dir: Path) -> list[Actor]:
    return manifest_actors(_json(Path(evidence_dir) / MANIFEST))


def build_marks(camera: Camera, actors: Sequence[Actor], telemetry: Telemetry, k: int) -> list[dict[str, Any]]:
    """The centres of frame k: [{body_id, center_px: [u, v]}] in body-id order (not yet known to be on the image)."""
    marks = []
    for actor in actors:
        u, v = camera.project(telemetry.centre(actor.body_id, k))
        marks.append({"body_id": actor.body_id, "center_px": [u, v]})
    return marks


def ring_frame(pixels: np.ndarray, marks: Sequence[Mapping[str, Any]], rings: Mapping[str, Ring]) -> list[dict[str, Any]]:
    """Draw the rings of ``marks`` on ``pixels`` (in order) and return the marks as recorded: an actor whose ring is
    not drawn (no pixel inside the image) keeps its centre and gets ``off_frame: true``."""
    drawn = draw_rings(pixels, [(*m["center_px"], rings[m["body_id"]].r_px) for m in marks])
    return [m if ok else {**m, "off_frame": True} for m, ok in zip(marks, drawn, strict=True)]


def ring_deliverable(entry: Mapping[str, Any], unringed: Path, out: Path) -> dict[str, Any]:
    """Write the ringed deliverable of ``entry`` from the unringed one into ``out`` (a new directory below
    ``VIDEO_ROOT``, written directly: ``ring_run`` is the staged call) and return its ``screen_marks``. RingError
    (nothing of ``out`` is meant to be kept) for anything the rules refuse: the layout, a camera whose axes do not
    match, a missing telemetry row, a sealed word in the new frames.json."""
    _below_video_root(out)
    frames = check_unringed(entry, unringed)
    camera = camera_from_record(frames.get("top_camera") or {}, frames.get("size") or [])
    evidence = Path(entry["evidence_dir"])
    actors = read_actors(evidence)
    telemetry = Telemetry(evidence / ACTORS_CSV, (a.body_id for a in actors))
    scale = camera.ground_px_per_m
    rings = {
        a.body_id: ring_radius(a, telemetry.all_xz(a.body_id) if a.collider_size_m is None else None, scale)
        for a in actors
    }
    images = deliverable_images(entry)
    out.mkdir(parents=True)
    (out / "clip").mkdir()
    sha: dict[str, str] = {}
    marks_by_k: dict[int, list[dict[str, Any]]] = {}
    recorded = []
    for path, cam, k in images:
        if cam not in RING_FILES:
            sha[path] = copy_verified(unringed / path, out / path)
            continue
        if k not in marks_by_k:
            marks_by_k[k] = build_marks(camera, actors, telemetry, k)
        pixels = read_png(unringed / path)
        marks = ring_frame(pixels, marks_by_k[k], rings)
        data = png_bytes(pixels)
        (out / path).write_bytes(data)
        sha[path] = hashlib.sha256(data).hexdigest()
        recorded.append({"file": path, "k": k, "t": float(capture_time(k)), "marks": marks})
    shutil.copyfile(unringed / "replay_check.json", out / "replay_check.json")
    screen_marks = {
        "rule": RULE, "addendum_sha256": ADDENDUM_SHA256, "addendum_6a_sha256": ADDENDUM_6A_SHA256,
        "color": list(WHITE), "outline": list(BLACK), "line_px": LINE_PX, "outline_px": OUTLINE_PX,
        "ground_y": GROUND_Y, "f_px": camera.f_px,
        "actors": [rings[a.body_id].record() for a in actors], "frames": recorded,
    }  # fmt: skip
    new = {**frames, "files": [{**f, "sha256": sha[f["path"]]} for f in frames["files"]], SCREEN_MARKS: screen_marks}
    text = json.dumps(new, indent=2, sort_keys=True) + "\n"
    hit = SEALED_WORDS.search(text)
    if hit:
        raise RingError(f"the new frames.json holds the sealed word {hit.group(0)!r}; nothing is delivered")
    write_json(out / "frames.json", new)
    if _listing(out) != deliverable_names(entry):
        raise RingError(f"{out}: the files are not the deliverable's")
    return screen_marks


def ring_run(entry: Mapping[str, Any], unringed: Path, out: Path) -> dict[str, Any]:
    """``ring_deliverable`` into a new ``out`` via ``<out>.partial`` and a rename. Refused when ``out`` exists."""
    out = Path(out)
    _below_video_root(out)
    if out.exists() or out.is_symlink():
        raise Refused(f"{out} exists; it is never overwritten")
    partial = out.with_name(out.name + ".partial")
    if partial.exists():
        shutil.rmtree(partial)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _ring_errors():
            marks = ring_deliverable(entry, Path(unringed), partial)
            os.rename(partial, out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return marks


# --- batch: the delivered runs, in place --------------------------------------------------------------
def has_screen_marks(deliver: Path) -> bool:
    """Whether ``deliver/frames.json`` exists and carries ``screen_marks`` (an unreadable one is not ringed), under whatever rule."""
    try:
        return SCREEN_MARKS in json.loads((deliver / "frames.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False


def ringed_rule(deliver: Path) -> Any:
    """The ``rule`` of ``deliver/frames.json``'s ``screen_marks`` (``None``: no frames.json, no ``screen_marks`` or no rule in it)."""
    frames = delivered_frames(deliver)
    marks = None if frames is None else frames.get(SCREEN_MARKS)
    return marks.get("rule") if isinstance(marks, dict) else None


def _same_tree(a: Path, b: Path) -> bool:
    """Both directories hold the same files with the same sha256."""
    la, lb = _listing(a), _listing(b)
    return la == lb and all(file_sha256(a / p) == file_sha256(b / p) for p in sorted(la))


def copy_tree_verified(src: Path, dst: Path) -> None:
    """Copy the files of ``src`` into the new directory ``dst``, each one's sha256 compared before and after."""
    for rel in sorted(_listing(src)):
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        copy_verified(src / rel, dst / rel)


def ring_in_place(
    entry: Mapping[str, Any], deliver_root: Path, unringed_root: Path, staging_root: Path
) -> str:
    """Ring ``deliver_root/<run_id>`` in place. The unringed copy goes to ``unringed_root/<run_id>`` (verified copy;
    one that already exists is the source and must equal the deliverable it replaces), the ringed deliverable is built
    in ``staging_root/<run_id>`` and swapped in by renames. Returns "ringed" or "skipped (already ringed)": only when the
    deliverable's ``screen_marks`` are of this ``RULE``. RingError (also for an OSError or ValueError of this run, and for a
    deliverable ringed under another rule) leaves the deliverable as it was; an unringed copy already made stays (it is
    verified, and the next call starts from it)."""
    with _ring_errors():
        return _ring_in_place(entry, Path(deliver_root), Path(unringed_root), Path(staging_root))


def _ring_in_place(entry: Mapping[str, Any], deliver_root: Path, unringed_root: Path, staging_root: Path) -> str:
    run_id = entry["run_id"]
    deliver, unringed, stage = Path(deliver_root) / run_id, Path(unringed_root) / run_id, Path(staging_root) / run_id
    if deliver.is_dir() and has_screen_marks(deliver):
        if (rule := ringed_rule(deliver)) != RULE:  # idempotence by rule: a rule change is not hidden by the key being there
            raise RingError(f"{deliver} is ringed under rule {rule!r}, not {RULE!r}; re-ring from the unringed copy")
        return "skipped (already ringed)"
    source = unringed if unringed.exists() else deliver
    if not source.is_dir() or not (source / "frames.json").is_file():
        raise RingError(f"{source} is not a delivered run")
    for tree in (deliver_root, unringed_root):
        Path(tree).mkdir(parents=True, exist_ok=True)
    _below_video_root(stage)
    stage.parent.mkdir(parents=True, exist_ok=True)
    if len({os.stat(p).st_dev for p in (deliver_root, unringed_root, stage.parent)}) != 1:
        raise RingError("the delivery, unringed and staging trees must be on one filesystem")
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    try:
        ring_deliverable(entry, source, stage / "ringed")
        if not unringed.exists():
            copy_tree_verified(deliver, stage / "unringed")
            os.rename(stage / "unringed", unringed)
        if deliver.exists():
            if not _same_tree(deliver, unringed):
                raise RingError(f"{deliver} differs from {unringed}; nothing is replaced")
            os.rename(deliver, stage / "replaced")
        os.rename(stage / "ringed", deliver)
    except BaseException:
        if not deliver.exists() and (stage / "replaced").exists():
            os.rename(stage / "replaced", deliver)  # the swap stopped half way: put the deliverable back
        shutil.rmtree(stage, ignore_errors=True)
        raise
    shutil.rmtree(stage, ignore_errors=True)  # the run is ringed; a leftover staging dir does not undo that
    return "ringed"


# --- command line -------------------------------------------------------------------------------------
def read_plan(path: Path) -> list[dict[str, Any]]:
    try:
        doc = _json(Path(path))
    except RingError as exc:
        raise Refused(str(exc)) from None
    entries = doc.get("entries") if isinstance(doc, dict) else None
    if not isinstance(entries, list):
        raise Refused(f"{path} has no entries list")
    return entries


def plan_entry(entries: Sequence[Mapping[str, Any]], run_id: str) -> Mapping[str, Any]:
    found = [e for e in entries if e.get("run_id") == run_id]
    if len(found) != 1:
        raise Refused(f"the plan has {len(found)} entries for {run_id!r}")
    return found[0]


def _say(line: str) -> None:
    print(line if not SEALED_WORDS.search(line) else "(line withheld)", flush=True)


def _redress(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "redress", False))


def _plan_path(args: argparse.Namespace) -> Path:
    """``--plan``, else the plan of the mode: ``RAW_ROOT/plan.json`` (the delivered runs) or, with ``--redress``,
    ``REDRESS_RAW_ROOT/plan.json``."""
    return Path(args.plan) if args.plan else Path(REDRESS_RAW_ROOT if _redress(args) else RAW_ROOT) / "plan.json"


def _deliver_root(args: argparse.Namespace) -> Path:
    return Path(args.deliver_root) if args.deliver_root else Path(REDRESS_DELIVER_ROOT if _redress(args) else DELIVER_ROOT)


def _unringed_root(args: argparse.Namespace) -> Path:
    if args.unringed_root:
        return Path(args.unringed_root)
    return _deliver_root(args).parent / (REDRESS_UNRINGED_NAME if _redress(args) else UNRINGED_NAME)


def _staging_root(args: argparse.Namespace) -> Path:
    if args.staging_root:
        return Path(args.staging_root)
    return Path(preflight.VIDEO_ROOT, *(REDRESS_STAGING_SUBDIR if _redress(args) else STAGING_SUBDIR))


def cmd_ring(args: argparse.Namespace) -> int:
    entry = plan_entry(read_plan(_plan_path(args)), args.run_id)
    try:
        marks = ring_run(entry, Path(args.unringed), Path(args.out))
    except RingError as exc:
        _say(f"wp10_rings: {args.run_id}: not ringed: {exc}")
        return EXIT_INCOMPLETE
    off = sum(1 for f in marks["frames"] for m in f["marks"] if m.get("off_frame"))
    _say(
        f"wp10_rings: {args.run_id}: ringed, {len(marks['actors'])} actors, {len(marks['frames'])} frames, "
        f"{off} off_frame: {args.out}"
    )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    entries = read_plan(_plan_path(args))
    ids = [e["run_id"] for e in entries] if args.all else list(dict.fromkeys(args.only))
    wanted = [plan_entry(entries, run_id) for run_id in ids]
    unringed_root, staging_root = _unringed_root(args), _staging_root(args)
    deliver_root = _deliver_root(args)
    failed = 0
    for entry in wanted:
        run_id = entry["run_id"]
        if args.all and not (deliver_root / run_id / "frames.json").is_file() and not (unringed_root / run_id).exists():
            _say(f"wp10_rings: {run_id}: no delivered frames, skipped")
            continue
        try:
            status = ring_in_place(entry, deliver_root, unringed_root, staging_root)
        except RingError as exc:
            failed += 1
            _say(f"wp10_rings: {run_id}: not ringed, left as it was: {exc}")
            continue
        _say(f"wp10_rings: {run_id}: {status}")
    _say(f"wp10_rings: batch: {len(wanted)} runs, {failed} not ringed")
    return EXIT_INCOMPLETE if failed else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="video.wp10_rings", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    plan = {"type": Path, "default": None,
            "help": "the plan (default: RAW_ROOT/plan.json; with --redress REDRESS_RAW_ROOT/plan.json)"}  # fmt: skip
    redress = {"action": "store_true",
               "help": "the redress renders: the redress plan, deliver, unringed and staging roots (see the module text)"}  # fmt: skip
    ring = sub.add_parser("ring", help="write the ringed deliverable of one run into a new directory")
    ring.add_argument("--run-id", required=True)
    ring.add_argument("--unringed", required=True, type=Path, help="the unringed deliverable directory")
    ring.add_argument("--out", required=True, type=Path, help="the new directory (below VIDEO_ROOT)")
    ring.add_argument("--plan", **plan)
    ring.add_argument("--redress", **redress)
    batch = sub.add_parser("batch", help="ring delivered runs in place, keeping the unringed ones aside")
    which = batch.add_mutually_exclusive_group(required=True)
    which.add_argument("--only", nargs="+", metavar="RUN_ID")
    which.add_argument("--all", action="store_true")
    batch.add_argument("--plan", **plan)
    batch.add_argument("--redress", **redress)
    batch.add_argument("--deliver-root", type=Path, default=None, help="default: DELIVER_ROOT; with --redress REDRESS_DELIVER_ROOT")
    batch.add_argument("--unringed-root", type=Path, default=None,
                       help="default: <deliver-root>/../renders-raw-unringed; with --redress renders-redress-unringed")  # fmt: skip
    batch.add_argument("--staging-root", type=Path, default=None,
                       help="default: VIDEO_ROOT/wp10/rings-staging; with --redress rings-staging-redress")  # fmt: skip
    return parser


COMMANDS: Final = {"ring": cmd_ring, "batch": cmd_batch}


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except Refused as exc:
        print(f"wp10_rings: refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    raise SystemExit(main())
