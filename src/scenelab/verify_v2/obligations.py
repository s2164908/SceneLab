"""Scenario obligations OB-MOVE, OB-PROX, OB-LIGHT, OB-SHADOW and OB-ROBOT (03 §7.2; 05 §10.3).

Obligations are compiled from the prompt, frozen with the GoalSpec and checked on every replay from
the built spec and the episode traces, as hard gates inside DVC (OB-SHADOW only once DM1a is
promoted; until then it is reported soft and outside DVC).  They exist so that a requested hazard
cannot be "repaired" by deleting it: stopping the requested mover, steering the route away from the
requested objects, removing a requested curb, moving a prompt-placed light or the goal.

Every verdict is recomputed here from bytes; no model is consulted.  Tolerances are the plan's
design values and move to the ``test_profile`` registry with S3-B31 (frozen at Prereg-1).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Final, Literal

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import SUN
from scenelab.contracts.v2.geometry import Obb2, Point, segment_obb_distance
from scenelab.contracts.v2.goal import GoalSpec, ObLight, ObMove, ObProx, ObRobot, ObShadow
from scenelab.contracts.v2.precheck import CORRIDOR_MARGIN_M
from scenelab.contracts.v2.scene import Pose, SceneSpec, shell_features
from scenelab.verify_v2.traces import EpisodeTrace, LightSample, ObjectSample

OB_LIGHT_POSITION_TOL_M: Final = 0.05
OB_LIGHT_ANGLE_TOL_DEG: Final = 2.0

Verdict = Literal["pass", "fail", "soft"]


@dataclass(frozen=True)
class ObligationResult:
    obligation: str  # "OB-MOVE#0": the id and its position among obligations with that id
    verdict: Verdict
    hard: bool  # counts inside DVC
    reason: str
    subjects: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"


# --- geometry helpers ---------------------------------------------------------------------------
def path_distance(box: Obb2, path: Sequence[Point]) -> float:
    """Minimum distance between a footprint and a polyline (a single point counts as a path)."""
    if not path:
        return math.inf
    if len(path) == 1:
        return segment_obb_distance(path[0], path[0], box)
    return min(segment_obb_distance(a, b, box) for a, b in pairwise(path))


def forward(yaw_deg: float, pitch_deg: float) -> tuple[float, float, float]:
    """Unity forward (+z) of ``Quaternion.Euler(pitch, yaw, roll)`` (roll does not move it)."""
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    return (math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p))


def sun_forward(azimuth_deg: float, elevation_deg: float) -> tuple[float, float, float]:
    """The direction sunlight travels: away from the sun's bearing and elevation (the builder sets
    the sun's rotation to ``Euler(elevation, azimuth + 180, 0)``)."""
    return forward(azimuth_deg + 180.0, elevation_deg)


def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def _robot_half(spec: SceneSpec, catalogue: Catalogue, robot_id: str) -> float:
    robot = spec.robots[robot_id]
    return catalogue.robot_prefabs[robot.prefab_id].half_width_m + CORRIDOR_MARGIN_M


# --- the obligations ----------------------------------------------------------------------------
def episode_samples(trace: EpisodeTrace, oid: str) -> list[ObjectSample]:
    """An object's samples of the executed episode (t >= 0). The pre-roll is set-up, not behaviour: a mover is frozen at its t = 0
    pose and a dynamic prop settles there, taking one of two states at its first sample per launch (contract §8), so no gate reads
    it. Until 22 Oct OB-MOVE and OB-PROX read the pre-roll samples too
    (tests/verify_v2/test_gates_ignore_the_pre_roll_object_samples.py pins the rule)."""
    return [s for s in trace.object_samples(oid) if s.t >= -1e-9]


def ob_move(
    ob: ObMove, spec: SceneSpec, trace: EpisodeTrace, catalogue: Catalogue
) -> tuple[bool, str, dict[str, Any]]:
    """Each requested mover keeps ``motion.kind != none`` and its swept box comes within the
    robot-corridor half-width of the executed robot path at some time."""
    rid = ob.params.robot_id
    if rid not in spec.robots:
        return False, f"robot {rid} is missing", {}
    half = _robot_half(spec, catalogue, rid)
    path = trace.robot_path(rid)
    subjects: dict[str, Any] = {}
    ok = True
    for oid in ob.subject_ids:
        obj = spec.objects.get(oid)
        if obj is None:
            subjects[oid] = {"ok": False, "reason": "removed"}
            ok = False
            continue
        if obj.motion.kind == "none":
            subjects[oid] = {"ok": False, "reason": "motion kind is none"}
            ok = False
            continue
        samples = episode_samples(trace, oid)
        if not samples:
            subjects[oid] = {"ok": False, "reason": "no trace samples"}
            ok = False
            continue
        best = min(samples, key=lambda s: path_distance(s.footprint(), path))
        dist = path_distance(best.footprint(), path)
        hit = dist <= half + 1e-9
        subjects[oid] = {
            "ok": hit,
            "min_distance_m": round(dist, 4),
            "t_s": best.t,
            "limit_m": round(half, 4),
        }
        ok = ok and hit
    return (
        ok,
        "every requested mover crosses the robot corridor" if ok else "a requested mover does not",
        subjects,
    )


def ob_prox(
    ob: ObProx, spec: SceneSpec, trace: EpisodeTrace, catalogue: Catalogue
) -> tuple[bool, str, dict[str, Any]]:
    """The executed path comes within ``max_distance_m`` of at least ``min_count`` subjects; a
    requested shell feature counts only when the path crosses its footprint (distance 0)."""
    del catalogue
    rid = ob.params.robot_id
    path = trace.robot_path(rid)
    features = shell_features(spec)
    subjects: dict[str, Any] = {}
    near = 0
    for sid in ob.subject_ids:
        if sid in features:
            f = features[sid]
            p = f.pose.position
            box = Obb2(p.x, p.z, f.width_m / 2, f.depth_m / 2, f.pose.yaw_deg)
            dist = path_distance(box, path)
            hit = dist <= 1e-9
        elif sid in spec.objects:
            samples = episode_samples(trace, sid)
            if not samples:
                subjects[sid] = {"ok": False, "reason": "no trace samples"}
                continue
            dist = min(path_distance(s.footprint(), path) for s in samples)
            hit = dist <= ob.params.max_distance_m + 1e-9
        else:
            subjects[sid] = {"ok": False, "reason": "removed"}
            continue
        subjects[sid] = {"ok": hit, "min_distance_m": round(dist, 4)}
        near += hit
    ok = near >= ob.params.min_count
    return (
        ok,
        f"{near} of {len(ob.subject_ids)} subjects near the path (need {ob.params.min_count})",
        subjects,
    )


def _goal_light_pose(ob: ObLight, sid: str) -> Pose | None:
    return ob.params.light_poses.get(sid)


def ob_light(
    ob: ObLight, spec: SceneSpec, trace: EpisodeTrace | None
) -> tuple[bool, str, dict[str, Any]]:
    """Prompt-placed lights at t = 0 lie within 0.05 m and 2 degrees of their GoalSpec pose.  The
    observed pose is the trace's at t = 0 when there is one, else the spec's (a static check)."""
    subjects: dict[str, Any] = {}
    ok = True
    for sid in ob.subject_ids:
        observed: LightSample | None = trace.light_at(sid, 0.0) if trace is not None else None
        if sid == SUN:
            want = ob.params.sun
            assert want is not None  # the GoalSpec validator guarantees it
            want_fwd = sun_forward(want.azimuth_deg, want.elevation_deg)
            if observed is not None:
                got_fwd = forward(observed.yaw_deg, observed.pitch_deg)
            else:
                s = spec.lighting.sun
                got_fwd = sun_forward(s.azimuth_deg, s.elevation_deg)
            ang = angle_deg(want_fwd, got_fwd)
            hit = ang <= OB_LIGHT_ANGLE_TOL_DEG + 1e-9
            subjects[sid] = {"ok": hit, "angle_deg": round(ang, 4)}
            ok = ok and hit
            continue
        goal_pose = _goal_light_pose(ob, sid)
        light = spec.lighting.lights.get(sid)
        if goal_pose is None or (light is None and observed is None):
            subjects[sid] = {"ok": False, "reason": "removed"}
            ok = False
            continue
        if observed is not None:
            pos = (observed.position.x, observed.position.y, observed.position.z)
            fwd = forward(observed.yaw_deg, observed.pitch_deg)
        else:
            assert light is not None
            lp = light.pose
            pos = (lp.position.x, lp.position.y, lp.position.z)
            fwd = forward(lp.yaw_deg, lp.pitch_deg)
        gp = goal_pose.position
        dist = math.dist(pos, (gp.x, gp.y, gp.z))
        # A point light has no direction to keep; a spot light's must stay within the tolerance.
        is_spot = light is not None and light.type == "spot"
        ang = angle_deg(forward(goal_pose.yaw_deg, goal_pose.pitch_deg), fwd) if is_spot else 0.0
        hit = dist <= OB_LIGHT_POSITION_TOL_M + 1e-9 and ang <= OB_LIGHT_ANGLE_TOL_DEG + 1e-9
        subjects[sid] = {"ok": hit, "distance_m": round(dist, 4), "angle_deg": round(ang, 4)}
        ok = ok and hit
    return (
        ok,
        "lights at their GoalSpec poses" if ok else "a light left its GoalSpec pose",
        subjects,
    )


def ob_robot(
    ob: ObRobot, spec: SceneSpec, trace: EpisodeTrace | None
) -> tuple[bool, str, dict[str, Any]]:
    """Robot type, start region and goal region unchanged; a requested payload stays present."""
    rid = ob.subject_ids[0]
    robot = spec.robots.get(rid)
    if robot is None:
        return False, f"robot {rid} is missing", {}
    checks: dict[str, Any] = {"type": robot.prefab_id == ob.params.prefab_id}
    start = robot.spawn.position
    observed = trace.robot_at(rid, 0.0) if trace is not None else None
    if observed is not None:
        start = observed.position
    checks["start_region"] = ob.params.start_region.contains(start.x, start.z)
    checks["goal_region"] = ob.params.goal_region.contains(robot.goal.x, robot.goal.z)
    if ob.params.payload_required:
        checks["payload"] = robot.payload.mass_kg > 0
    ok = all(checks.values())
    failed = sorted(k for k, v in checks.items() if not v)
    return ok, "robot unchanged" if ok else f"changed: {', '.join(failed)}", {rid: checks}


def evaluate_obligations(
    goal: GoalSpec,
    spec: SceneSpec,
    trace: EpisodeTrace,
    catalogue: Catalogue,
    *,
    dm1a_promoted: bool = False,
) -> list[ObligationResult]:
    """Every obligation of ``goal`` against one replay of ``spec``."""
    out: list[ObligationResult] = []
    counts: dict[str, int] = {}
    for ob in goal.obligations:
        n = counts.get(ob.id, 0)
        counts[ob.id] = n + 1
        name = f"{ob.id}#{n}"
        if isinstance(ob, ObShadow):
            # Rendered-shadow presence needs the DM1a probe verdict (S3-B12, S3-B30); until DM1a is
            # promoted, OB-SHADOW is soft and outside DVC (05 §9.6).
            out.append(
                ObligationResult(
                    name,
                    "soft",
                    hard=False,
                    reason="OB-SHADOW waits for the DM1a verdict; soft until DM1a is promoted",
                    subjects={"camera": ob.params.camera, "dm1a_promoted": dm1a_promoted},
                )
            )
            continue
        if isinstance(ob, ObMove):
            ok, reason, subjects = ob_move(ob, spec, trace, catalogue)
        elif isinstance(ob, ObProx):
            ok, reason, subjects = ob_prox(ob, spec, trace, catalogue)
        elif isinstance(ob, ObLight):
            ok, reason, subjects = ob_light(ob, spec, trace)
        else:
            ok, reason, subjects = ob_robot(ob, spec, trace)
        out.append(
            ObligationResult(
                name, "pass" if ok else "fail", hard=True, reason=reason, subjects=subjects
            )
        )
    return out


def required_entities_present(goal: GoalSpec, spec: SceneSpec) -> list[str]:
    """``H.required_entities``: the GoalSpec's required ids missing from the scene (empty = pass)."""
    present: dict[str, set[str]] = {
        "objects": set(spec.objects),
        "robots": set(spec.robots),
        "lights": set(spec.lighting.lights),
        "zones": set(spec.zones),
        "motifs": set(spec.motifs),
        "features": set(shell_features(spec)),
        "rooms": set(getattr(spec.shell, "rooms", {})),
        "openings": set(getattr(spec.shell, "openings", {})),
    }
    missing = []
    for req in goal.hard_constraints:
        if req.id not in present[req.collection] or (
            req.asset_ids
            and req.collection == "objects"
            and spec.objects[req.id].asset_id not in req.asset_ids
        ):
            missing.append(req.id)
    return missing
