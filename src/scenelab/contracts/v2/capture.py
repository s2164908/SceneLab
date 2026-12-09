"""The capture profile: where the template's measurement cameras stand and what they record (S3-B30; 05 §12.1).

Camera poses are a deterministic function of the frozen GoalSpec (its OB-ROBOT start and goal regions and its
robot), computed here once per task by template-owned code and never from a candidate, so no candidate can move a
measurement camera closer to its robot (05 §12.1, "Camera placement rule"). The job stages the profile as
``in/capture_profile.json``; the Unity episode places the cameras from it and records:

* the **canonical frames**: every family camera at t = 0, 10 and 20 s (3 x 3 = 9; stage 2's "exactly nine");
* **probe stream A**: the chase camera every 0.5 s (61 samples, 640 x 360), and on the same steps a **beauty frame** of
  the same view (``beauty_a``, an sRGB PNG with the scene's fixed exposure, as the canonical PNGs): the frames the roles
  are shown between the canonical times (03 §6.2's violation-time frames; a probe image is never shown to a model);
* **probe stream B**: the family's shadow-reference camera every 1.0 s (31 samples, 1280 x 720).

Each canonical frame is a triplet (05 §12.1): the PNG, a linear EXR (half float, ZIP compression; the scene's fixed
exposure applied) and a label mask whose values are ``RULE["canonical"]["mask_labels"]`` (``MASK_LABELS``; the classes
are defined in ``docs/stage3/capture_label_masks.md``). The profile also carries the constants of the robots' shadow
proxy (``RULE["shadow_proxy"]``: the avatar's torso capsule and head sphere), which DM1a's footprints use.

Field of view is VERTICAL (Unity's ``Camera.fieldOfView``). The rule's offsets are the plan's proposals, which E2
fixes by G1c (apartment) and G2b (yard); ``RULE`` holds every constant and ``rule_sha256()`` is the hash a frozen
profile cites, so a change of any offset is a new rule hash.

Rules (05 §12.1; the readings marked *reading* are this module's, where the plan's sentence leaves a choice):

=================  ===================================================================================================
``doorway_fixed``  1.6 m high at the point of the start region's boundary nearest the goal-region centre, looking at
                   the goal-region centre on the floor; FOV 60°.
``room_fixed``     2.2 m high above the midpoint of the goal region's edge farthest from the start-region centre
                   (*reading*: an edge midpoint, so the camera looks back along the route rather than across a
                   corner), looking back towards the start-region centre with its frame's lower edge on the floor at
                   its own foot (pitch 90° - FOV/2), FOV 70°: the goal region fills the lower part of the frame and the
                   approach the upper part. (Correction, S3-B30 r3: the plan's "FOV chosen so the goal region fills the
                   frame width", aimed at the goal-region centre, put a 1 m goal region 0.5 m in front of a camera 2.2 m
                   up: a 20° view straight down at an empty patch of floor until the robot arrived.)
``yard_fixed``     6 m above the midpoint of the start region's edge farthest from the goal-region centre, looking at
                   the goal-region centre on the ground; FOV 40°.
``gate_fixed``     the GoalSpec names no gate, so the plan's fallback: 1.6 m high at the midpoint of the goal region's
                   edge nearest the start-region centre, looking at the start-region centre on the ground; FOV 60°.
``chase``          a rigid follow rig on the robot root, high and steep: 0.5 m behind, 3.4 m above, aimed at the
                   floor point 0.5 m ahead of the root (pitch 73.6°), FOV 60°, no smoothing. Decision (operator,
                   22 Oct): chase rig (a), high and steep, GoalSpec-only; §12.1 kept. The plan's 2.5 m behind and
                   1.8 m up stood outside the shell whenever the robot backed onto a wall (the reference apartment's
                   spawn is 1.0 m from one), and a wall-aware pull-in would have let the candidate's walls move a
                   measurement camera. With no ceiling in the render, a rig above the 2.6 m walls looks down past
                   the wall's inner top edge even for a robot at its navigation radius from it.
held-out           the family's stream-B camera mirrored about the start-goal axis (used only in DVC-heldout replays and
                   only if DM1a is promoted).
=================  ===================================================================================================
"""

from __future__ import annotations

import math
from typing import Annotated, Final, Literal

from pydantic import Field

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    StrictBool,
    canonical_json_bytes,
    sha256_hex,
)
from scenelab.contracts.v2.common import AabbXZ, EntityId
from scenelab.contracts.v2.goal import (
    CAMERAS_OF_FAMILY,
    SHADOW_CAMERA_OF_FAMILY,
    CameraName,
    GoalSpec,
)

CAPTURE_SCHEMA_VERSION: Final = "1.0"
PROFILE_OF_FAMILY: Final[dict[str, str]] = {
    "apartment_v1": "room_cap_v1",
    "street_yard_v1": "yard_cap_v1",
}

# Every constant of the placement rule and the recording schedule (05 §12.1); a frozen profile cites rule_sha256().
RULE: Final[dict[str, object]] = {
    "doorway_fixed": {"height_m": 1.6, "vfov_deg": 60.0},
    "room_fixed": {"height_m": 2.2, "vfov_deg": 70.0},
    "yard_fixed": {"height_m": 6.0, "vfov_deg": 40.0},
    "gate_fixed": {"height_m": 1.6, "vfov_deg": 60.0},
    "chase": {"back_m": 0.5, "up_m": 3.4, "ahead_m": 0.5, "vfov_deg": 60.0},
    "canonical": {
        "times_s": [0.0, 10.0, 20.0],
        "width": 1280,
        "height": 720,
        # the label mask's classes and values (docs/stage3/capture_label_masks.md; at most 12 labels, 05 §12.1)
        "mask_labels": {
            "none": 0,
            "robot": 1,
            "floor": 2,
            "wall": 3,
            "feature": 4,
            "mover": 5,
            "prop": 6,
            "object": 7,
            "other": 8,
        },
    },
    # DM1a's caster proxy for a robot with a Mecanim avatar (its skinned mesh has no per-part boxes): the limb capsules
    # plus a torso capsule from the hips bone to the neck bone and a head sphere above the head bone (design judgment)
    "shadow_proxy": {"torso_radius_m": 0.12, "head_radius_m": 0.10, "head_lift_m": 0.10},
    # stream A also renders a beauty frame per sample (beauty_a), on stream A's period, so FB4's "stream A to 1 s" thins both
    "stream_a": {"camera": "chase", "period_s": 0.5, "width": 640, "height": 360, "beauty": True},
    "stream_b": {"period_s": 1.0, "width": 1280, "height": 720},
    "episode_s": 30.0,
    "near_clip_m": 0.05,
    "far_clip_m": 500.0,
}


class Vec3(ContractModel):
    x: FiniteFloat
    y: FiniteFloat
    z: FiniteFloat


class FixedCamera(ContractModel):
    kind: Literal["fixed"] = "fixed"
    position: Vec3
    look_at: Vec3
    vfov_deg: Annotated[FiniteFloat, Field(gt=0, lt=180)]


class ChaseCamera(ContractModel):
    """A rigid rig on ``robot_id``'s root: ``back_m`` behind and ``up_m`` above it, aimed at the floor point
    ``ahead_m`` in front of it (the root's forward, flattened onto the floor plane)."""

    kind: Literal["chase"] = "chase"
    robot_id: EntityId
    back_m: FiniteFloat
    up_m: FiniteFloat
    ahead_m: FiniteFloat
    vfov_deg: Annotated[FiniteFloat, Field(gt=0, lt=180)]


Camera = Annotated[FixedCamera | ChaseCamera, Field(discriminator="kind")]


class Stream(ContractModel):
    name: Literal["A", "B"]
    camera: CameraName
    period_s: FiniteFloat
    samples: int
    width: int
    height: int
    beauty: StrictBool = False  # also a beauty frame on every sample (kind beauty_<name>): the stream's viewable frames


class Canonical(ContractModel):
    times_s: list[FiniteFloat]
    cameras: list[CameraName]
    width: int
    height: int
    mask_labels: dict[str, int]


class ShadowProxy(ContractModel):
    torso_radius_m: FiniteFloat
    head_radius_m: FiniteFloat
    head_lift_m: FiniteFloat


class CaptureProfile(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    profile: str
    family: str
    goal_id: str
    rule_sha256: str
    cameras: dict[CameraName, Camera]
    heldout_camera: FixedCamera
    canonical: Canonical
    streams: list[Stream]
    shadow_proxy: ShadowProxy
    near_clip_m: FiniteFloat
    far_clip_m: FiniteFloat

    def canonical_json(self) -> bytes:
        return canonical_json_bytes(self.model_dump(mode="json"))

    def sha256(self) -> str:
        return sha256_hex(self.canonical_json())


MASK_LABELS: Final[dict[str, int]] = dict(RULE["canonical"]["mask_labels"])  # type: ignore[index]


def rule_sha256() -> str:
    """The hash of the placement rule's constants: what a frozen capture profile cites."""
    return sha256_hex(canonical_json_bytes(RULE))


# --- geometry on the floor plane (x, z) -------------------------------------------------------------------------
Point = tuple[float, float]


def _centre(r: AabbXZ) -> Point:
    return ((r.min_x + r.max_x) / 2.0, (r.min_z + r.max_z) / 2.0)


def _clamp_into(r: AabbXZ, p: Point) -> Point:
    return (min(max(p[0], r.min_x), r.max_x), min(max(p[1], r.min_z), r.max_z))


def _nearest_boundary_point(r: AabbXZ, p: Point) -> Point:
    """The point of the rectangle's boundary nearest ``p`` (for ``p`` inside, the nearest edge's foot)."""
    q = _clamp_into(r, p)
    if q != p:
        return q  # p is outside: the clamp lies on the boundary
    gaps = {
        "min_x": p[0] - r.min_x,
        "max_x": r.max_x - p[0],
        "min_z": p[1] - r.min_z,
        "max_z": r.max_z - p[1],
    }
    side = min(gaps, key=lambda k: (gaps[k], k))
    return {
        "min_x": (r.min_x, p[1]),
        "max_x": (r.max_x, p[1]),
        "min_z": (p[0], r.min_z),
        "max_z": (p[0], r.max_z),
    }[side]


def _edge_midpoints(r: AabbXZ) -> list[Point]:
    cx, cz = _centre(r)
    return [(r.min_x, cz), (r.max_x, cz), (cx, r.min_z), (cx, r.max_z)]


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _farthest_edge_midpoint(r: AabbXZ, p: Point) -> Point:
    # ties go to the first in the fixed edge order, so the rule stays a function
    return max(_edge_midpoints(r), key=lambda m: _dist(m, p))


def _nearest_edge_midpoint(r: AabbXZ, p: Point) -> Point:
    return min(_edge_midpoints(r), key=lambda m: _dist(m, p))


def _fixed(at: Point, height: float, look: Point, vfov: float) -> FixedCamera:
    return FixedCamera(
        position=Vec3(x=at[0], y=height, z=at[1]),
        look_at=Vec3(x=look[0], y=0.0, z=look[1]),
        vfov_deg=vfov,
    )


def _room_look_at(at: Point, height: float, start: AabbXZ, vfov: float) -> Point:
    """The floor point a room camera at ``at`` aims at: back towards the start-region centre, pitched down by
    90° - vfov/2, so the frame's lower edge meets the floor at the camera's own foot."""
    sx, sz = _centre(start)
    dx, dz = sx - at[0], sz - at[1]
    flat = math.hypot(dx, dz)
    ux, uz = (dx / flat, dz / flat) if flat > 1e-9 else (-1.0, 0.0)
    reach = height / math.tan(math.radians(90.0 - vfov / 2.0))
    return (round(at[0] + ux * reach, 9), round(at[1] + uz * reach, 9))


def _mirror(cam: FixedCamera, a: Point, b: Point) -> FixedCamera:
    """``cam`` mirrored about the floor line through ``a`` and ``b``."""
    ax, az = a
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dz)
    if n < 1e-9:
        return cam
    ux, uz = dx / n, dz / n

    def reflect(v: Vec3) -> Vec3:
        px, pz = v.x - ax, v.z - az
        along = px * ux + pz * uz
        fx, fz = along * ux, along * uz
        return Vec3(x=round(ax + 2 * fx - px, 9), y=v.y, z=round(az + 2 * fz - pz, 9))

    return FixedCamera(
        position=reflect(cam.position), look_at=reflect(cam.look_at), vfov_deg=cam.vfov_deg
    )


def capture_profile(goal: GoalSpec) -> CaptureProfile:
    """The task's capture profile, from its frozen GoalSpec alone (05 §12.1)."""
    if goal.family not in PROFILE_OF_FAMILY:
        raise ValueError(f"family {goal.family!r} has no stage 3 capture profile")
    robot = goal.robot_obligation()
    start, end = robot.params.start_region, robot.params.goal_region
    sc, gc = _centre(start), _centre(end)
    canonical_rule = RULE["canonical"]
    stream_a, stream_b = RULE["stream_a"], RULE["stream_b"]
    chase_rule = RULE["chase"]
    assert isinstance(canonical_rule, dict) and isinstance(stream_a, dict)
    assert isinstance(stream_b, dict) and isinstance(chase_rule, dict)

    def rule(name: str, key: str) -> float:
        entry = RULE[name]
        assert isinstance(entry, dict)
        return float(entry[key])

    cameras: dict[str, FixedCamera | ChaseCamera] = {}
    for name in CAMERAS_OF_FAMILY[goal.family]:
        if name == "chase":
            cameras[name] = ChaseCamera(
                robot_id=robot.subject_ids[0],
                back_m=float(chase_rule["back_m"]),
                up_m=float(chase_rule["up_m"]),
                ahead_m=float(chase_rule["ahead_m"]),
                vfov_deg=float(chase_rule["vfov_deg"]),
            )
        elif name == "doorway_fixed":
            at = _nearest_boundary_point(start, gc)
            cameras[name] = _fixed(at, rule(name, "height_m"), gc, rule(name, "vfov_deg"))
        elif name == "room_fixed":
            at = _farthest_edge_midpoint(end, sc)
            h, vfov = rule(name, "height_m"), rule(name, "vfov_deg")
            cameras[name] = _fixed(at, h, _room_look_at(at, h, start, vfov), vfov)
        elif name == "yard_fixed":
            at = _farthest_edge_midpoint(start, gc)
            cameras[name] = _fixed(at, rule(name, "height_m"), gc, rule(name, "vfov_deg"))
        elif name == "gate_fixed":
            at = _nearest_edge_midpoint(end, sc)
            cameras[name] = _fixed(at, rule(name, "height_m"), sc, rule(name, "vfov_deg"))
        else:  # pragma: no cover - CAMERAS_OF_FAMILY lists only the cameras above for the two stage 3 families
            raise ValueError(f"no placement rule for camera {name!r}")
    shadow_name = SHADOW_CAMERA_OF_FAMILY[goal.family]
    shadow_cam = cameras[shadow_name]
    assert isinstance(shadow_cam, FixedCamera)
    period_a, period_b = float(stream_a["period_s"]), float(stream_b["period_s"])
    episode = float(RULE["episode_s"])  # type: ignore[arg-type]
    return CaptureProfile(
        profile=PROFILE_OF_FAMILY[goal.family],
        family=goal.family,
        goal_id=str(goal.goal_id),
        rule_sha256=rule_sha256(),
        cameras=cameras,
        heldout_camera=_mirror(shadow_cam, sc, gc),
        canonical=Canonical(
            times_s=[float(t) for t in canonical_rule["times_s"]],
            cameras=list(CAMERAS_OF_FAMILY[goal.family]),
            width=int(canonical_rule["width"]),
            height=int(canonical_rule["height"]),
            mask_labels=dict(canonical_rule["mask_labels"]),
        ),
        streams=[
            Stream(
                name="A",
                camera=str(stream_a["camera"]),
                period_s=period_a,
                samples=round(episode / period_a) + 1,
                width=int(stream_a["width"]),
                height=int(stream_a["height"]),
                beauty=bool(stream_a.get("beauty", False)),
            ),
            Stream(
                name="B",
                camera=shadow_name,
                period_s=period_b,
                samples=round(episode / period_b) + 1,
                width=int(stream_b["width"]),
                height=int(stream_b["height"]),
            ),
        ],
        shadow_proxy=ShadowProxy.model_validate(RULE["shadow_proxy"]),
        near_clip_m=float(RULE["near_clip_m"]),  # type: ignore[arg-type]
        far_clip_m=float(RULE["far_clip_m"]),  # type: ignore[arg-type]
    )
